#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""grab_cookies_to_account.py —— 从 Edge 的 cookie 库里抽出 unipus 会话，写成账号的 cookie_curl.txt。

用法：.venv\\Scripts\\python.exe -u -X utf8 grab_cookies_to_account.py <alias>

之后 run_week / hang_time 会优先用这个文件（不再走 SSO，绕过 1506 验证码）。
写完会立刻用它换一次 token，打印 openId，方便核对是哪个账号。
"""
import base64
import ctypes
import ctypes.wintypes as wt
import json
import os
import sqlite3
import sys

from Cryptodome.Cipher import AES

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

ALIAS = sys.argv[1] if len(sys.argv) > 1 else ""
if not ALIAS:
    raise SystemExit("用法：grab_cookies_to_account.py <alias>")

ADIR = os.path.join(HERE, "accounts", ALIAS)
os.makedirs(ADIR, exist_ok=True)

LOCAL = os.environ["LOCALAPPDATA"]
UD = os.path.join(LOCAL, "Microsoft", "Edge", "User Data")
src = os.path.join(UD, "Default", "Network", "Cookies")
tmp = os.path.join(os.environ.get("TEMP", "."), "edge_ck.db")

k32 = ctypes.windll.kernel32
GENERIC_READ, OPEN_EXISTING = 0x80000000, 3
SHARE = 1 | 2 | 4
h = k32.CreateFileW(src, GENERIC_READ, SHARE, None, OPEN_EXISTING, 0x80, None)
if h in (-1, 0xFFFFFFFFFFFFFFFF):
    raise SystemExit(f"CreateFileW 失败 err={ctypes.GetLastError()}")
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
open(tmp, "wb").write(bytes(data))

ls = json.load(open(os.path.join(UD, "Local State"), encoding="utf-8"))
enc = base64.b64decode(ls["os_crypt"]["encrypted_key"])[5:]


class BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


buf_in = ctypes.create_string_buffer(enc, len(enc))
bin_ = BLOB(len(enc), ctypes.cast(buf_in, ctypes.POINTER(ctypes.c_char)))
bout = BLOB()
if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(bin_), None, None, None, None, 0, ctypes.byref(bout)):
    raise SystemExit("CryptUnprotectData 失败 err=%d" % ctypes.GetLastError())
key = ctypes.string_at(bout.pbData, bout.cbData)

con = sqlite3.connect(tmp)
rows = con.execute(
    "select host_key,name,encrypted_value,value from cookies where host_key like '%unipus%'").fetchall()

jar, bad = {}, []
for host, name, ev, val in rows:
    ev = ev or b""
    tag = ev[:3]
    if tag == b"v10":
        try:
            jar[name] = AES.new(key, AES.MODE_GCM, nonce=ev[3:15]).decrypt_and_verify(
                ev[15:-16], ev[-16:]).decode("utf-8", "replace")
        except Exception as e:
            bad.append((name, type(e).__name__))
    elif tag == b"v20":
        bad.append((name, "APPBOUND"))
    elif val:
        jar[name] = val

print(f"解出 {len(jar)} 条 cookie，失败 {len(bad)} 条：{[b[0] for b in bad][:8]}")
if not jar:
    raise SystemExit("没解出任何 unipus cookie：确认 Edge 已登录 U校园")

cookie_str = "; ".join(f"{k}={v}" for k, v in jar.items())
out = os.path.join(ADIR, "cookie_curl.txt")
with open(out, "w", encoding="utf-8") as f:
    f.write("# 由 grab_cookies_to_account.py 从 Edge 导出，供 run_week/hang_time 使用\n")
    f.write("curl 'https://ucontent.unipus.cn/course/api/v3/submit/x/x/' \\\n")
    f.write(f"  -b '{cookie_str}' \\\n")
    f.write("  -H 'user-agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140.0.0.0 Safari/537.36'\n")
print("写出：", out)

# 立刻验证是哪个账号
os.environ["UACC"] = ALIAS
import acc  # noqa: E402
import run_week as rw  # noqa: E402

r = rw.Runner()
try:
    r._login_with_curl()
    tj = r.s.get(f"{rw.UU}/user/data/getToken", timeout=30).json()
    print("openId =", tj.get("openId"))
except Exception as e:
    print("[warn] 用这个 cookie 验证失败：", str(e)[:120])
