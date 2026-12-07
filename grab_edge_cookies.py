import ctypes, ctypes.wintypes as wt, base64, json, os, sqlite3
from Cryptodome.Cipher import AES

LOCAL = os.environ['LOCALAPPDATA']
UD = os.path.join(LOCAL, 'Microsoft', 'Edge', 'User Data')
src = os.path.join(UD, 'Default', 'Network', 'Cookies')
tmp = os.path.join(os.environ.get('TEMP', '.'), 'edge_ck.db')

k32 = ctypes.windll.kernel32
GENERIC_READ, OPEN_EXISTING = 0x80000000, 3
SHARE = 1 | 2 | 4
h = k32.CreateFileW(src, GENERIC_READ, SHARE, None, OPEN_EXISTING, 0x80, None)
if h in (-1, 0xFFFFFFFFFFFFFFFF):
    raise SystemExit(f'CreateFileW failed err={ctypes.GetLastError()}')
data = bytearray()
try:
    buf = ctypes.create_string_buffer(1 << 20)
    n = wt.DWORD(0)
    while True:
        if not k32.ReadFile(h, buf, 1 << 20, ctypes.byref(n), None):
            break
        if n.value == 0:
            break
        data += buf.raw[:n.value]
finally:
    k32.CloseHandle(h)
open(tmp, 'wb').write(bytes(data))
print('db copied bytes =', len(data))

ls = json.load(open(os.path.join(UD, 'Local State'), encoding='utf-8'))
enc = base64.b64decode(ls['os_crypt']['encrypted_key'])[5:]

class BLOB(ctypes.Structure):
    _fields_ = [('cbData', wt.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

buf_in = ctypes.create_string_buffer(enc, len(enc))
bin_ = BLOB(len(enc), ctypes.cast(buf_in, ctypes.POINTER(ctypes.c_char)))
bout = BLOB()
if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(bin_), None, None, None, None, 0, ctypes.byref(bout)):
    raise SystemExit('CryptUnprotectData failed err=%d' % ctypes.GetLastError())
key = ctypes.string_at(bout.pbData, bout.cbData)
print('master key len =', len(key))

con = sqlite3.connect(tmp)
rows = con.execute("select host_key,name,encrypted_value,value from cookies where host_key like '%unipus%'").fetchall()
for host, name, ev, val in rows:
    ev = ev or b''
    tag = ev[:3]
    if tag == b'v10':
        try:
            pt = AES.new(key, AES.MODE_GCM, nonce=ev[3:15]).decrypt_and_verify(ev[15:-16], ev[-16:])
            print(f'{host:28s} {name:22s} v10 len={len(pt)}')
        except Exception as e:
            print(f'{host:28s} {name:22s} v10 DECRYPT-FAIL {type(e).__name__}')
    elif tag == b'v20':
        print(f'{host:28s} {name:22s} v20 APPBOUND(cannot decrypt)')
    else:
        print(f'{host:28s} {name:22s} RAW len={len(ev)}')
