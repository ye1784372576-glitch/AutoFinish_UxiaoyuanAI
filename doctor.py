#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""doctor.py —— U校园刷课环境自检（30 秒出结论，专治"看起来在跑其实没干活"）。

检查项都是我们真踩过的坑：
  1. 系统代理       —— 代理开着但端口不通，会让所有 SSO 登录 ProxyError
  2. Python 依赖    —— requests / pycryptodomex / PyJWT 是否可用
  3. node           —— 挂机驱动依赖它
  4. Edge           —— 无头浏览器的宿主
  5. 账号 openid    —— 自签 token 的前提
  6. 自签 token     —— 能否真的读到 course_progress（一次真实请求）
  7. 挂机进程       —— pid 文件与进程是否对得上、日志是否还在更新、有没有 ws 行
  8. 看门狗         —— 是否在跑、日志是否还在写
  9. 看板 8777      —— 端口监听 + HTTP 200
 10. 磁盘           —— C/D 剩余空间

用法：.venv\\Scripts\\python.exe -u -X utf8 doctor.py [--json]
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
SKIP_DIRS = {"example"}      # accounts/example 是配置模板，不是真实账号


def _aliases():
    """扫 accounts/ 下带配置文件的目录 —— 新加的号自动被自检覆盖。"""
    out = []
    try:
        for d in os.listdir(os.path.join(HERE, "accounts")):
            if d in SKIP_DIRS:          # 模板/缓存目录不算账号
                continue
            if os.path.exists(os.path.join(HERE, "accounts", d, "配置我运行我.py")):
                out.append(d)
    except OSError:
        pass
    out.sort(key=lambda a: (a != "student", a))
    return out


ALI = _aliases()
CREATE_NO_WINDOW = 0x08000000
RESULTS = []          # (级别, 名称, 说明, 建议)


def add(level, name, detail, advice=""):
    RESULTS.append({"level": level, "name": name, "detail": detail, "advice": advice})


def ok(name, detail):      add("ok", name, detail)
def warn(name, detail, advice=""): add("warn", name, detail, advice)
def bad(name, detail, advice=""):  add("bad", name, detail, advice)


# ---------- 1. 系统代理 ----------
def check_proxy():
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")
        enable, _ = winreg.QueryValueEx(key, "ProxyEnable")
        try:
            server, _ = winreg.QueryValueEx(key, "ProxyServer")
        except OSError:
            server = ""
    except Exception as e:
        warn("系统代理", f"读不到注册表：{e}")
        return
    if not enable:
        ok("系统代理", "未启用（脚本也设了 trust_env=False，直连）")
        return
    host, port = "", 0
    s = server.split(";")[0].split("=")[-1]
    if ":" in s:
        host, p = s.rsplit(":", 1)
        try:
            port = int(p)
        except ValueError:
            port = 0
    if not host or not port:
        warn("系统代理", f"已开启但格式无法解析：{server}")
        return
    reachable = False
    try:
        with socket.create_connection((host, port), timeout=2):
            reachable = True
    except OSError:
        reachable = False
    if reachable:
        ok("系统代理", f"已开启且可达 {host}:{port}（脚本仍走直连，不受影响）")
    else:
        bad("系统代理", f"已开启但 **{host}:{port} 连不上**",
            "这就是 ProxyError 的源头。关掉系统代理，或换一个活着的端口。")


# ---------- 2. 依赖 ----------
def check_deps():
    missing = []
    for mod in ("requests", "Cryptodome", "jwt"):
        try:
            __import__(mod)
        except Exception:
            missing.append(mod)
    if missing:
        bad("Python 依赖", "缺：" + ", ".join(missing), "运行 .venv\\Scripts\\pip install requests pycryptodomex PyJWT")
    else:
        ok("Python 依赖", f"requests / pycryptodomex / PyJWT 齐全（Python {sys.version.split()[0]}）")


# ---------- 3. node ----------
def _run(cmd, timeout=15):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError:
        return 127, "not found"
    except Exception as e:
        return 1, str(e)


def check_node():
    rc, out = _run(["node", "--version"])
    if rc == 0:
        ok("node", out.strip())
    else:
        bad("node", "跑不起来：" + out.strip()[:60], "装 Node.js，否则挂机驱动起不来")


# ---------- 4. Edge ----------
def check_edge():
    cands = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]
    hit = next((p for p in cands if os.path.exists(p)), "")
    if not hit:
        bad("Edge", "没找到 msedge.exe", "装 Microsoft Edge（挂机要用它跑无头浏览器）")
        return
    ok("Edge", hit)


# ---------- 5. openid ----------
def check_openids():
    miss = [a for a in ALI if not os.path.exists(os.path.join("accounts", a, "openid.txt"))]
    if miss:
        warn("账号 openid", "缺：" + ", ".join(miss),
             "跑一次该账号的 run_week 或 fetch_account 会自动写入；自签 token 需要它")
    else:
        ok("账号 openid", "四个号都有 openid.txt")


# ---------- 6. 自签 token ----------
def check_token():
    try:
        import annotator
        oid_file = os.path.join("accounts", "student", "openid.txt")
        if not os.path.exists(oid_file):
            warn("自签 token", "没有 openid，跳过")
            return
        oid = open(oid_file).read().strip()
        tok = annotator.token(oid)
        p = annotator.payload_of(tok)
        days = round((p.get("exp", 0) / 1000 - time.time()) / 86400)
        url = (f"https://ucontent.unipus.cn/course/api/v2/course_progress/"
               f"course-v1:Unipus+nhce_3_vls_1_sz+2021_08/{oid}/default/")
        req = urllib.request.Request(url, headers={
            "x-annotator-auth-token": tok, "appid": "5", "uni-client-ver": "12040",
            "User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            body = json.loads(r.read().decode())
        if body.get("code") == 0:
            ok("自签 token", f"签发成功（{days} 天有效），真实请求 code:0")
        else:
            warn("自签 token", f"请求返回 {body.get('code')}：{body.get('msg')}")
    except Exception as e:
        bad("自签 token", str(e)[:80], "检查 annotator.py 与网络")


# ---------- 7. 挂机 ----------
def _alive(pid):
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)
        if not h:
            return False
        code = ctypes.c_ulong()
        r = k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return bool(r) and code.value == 259
    except Exception:
        return False


def check_hang():
    for a in ALI:
        pidf = os.path.join("accounts", a, "hang.pid")
        logf = os.path.join("accounts", a, "hang_24h.log")
        has_pid = os.path.exists(pidf)
        running = False
        if has_pid:
            try:
                running = _alive(int(open(pidf).read().strip()))
            except Exception:
                running = False
        age = None
        if os.path.exists(logf):
            age = time.time() - os.path.getmtime(logf)
        ws_recent = False
        if os.path.exists(logf):
            try:
                with open(logf, encoding="utf-8", errors="replace") as f:
                    tail = f.readlines()[-40:]
                ws_recent = any("ws " in ln for ln in tail)
            except OSError:
                pass
        if running and age is not None and age < 300 and ws_recent:
            ok(f"挂机·{a}", f"在跑，日志 {age:.0f}s 前更新，有 ws 心跳")
        elif running:
            bad(f"挂机·{a}", f"进程在，但日志 {age:.0f}s 没更新 / 没有 ws 心跳" if age else "进程在但没日志",
                "疑似假活：杀掉重挂（看门狗应自动处理）")
        else:
            warn(f"挂机·{a}", "没有挂机进程", "未满 24 小时就重挂；看门狗也会自动拉起")


# ---------- 8. 看门狗 ----------
def check_watchdog():
    logf = os.path.join("accounts", "_watchdog.log")
    if not os.path.exists(logf):
        warn("看门狗", "没有 _watchdog.log（可能没启动过）")
        return
    age = time.time() - os.path.getmtime(logf)
    if age < 600:
        ok("看门狗", f"在写日志（{age:.0f}s 前）")
    else:
        bad("看门狗", f"日志已 {age/60:.0f} 分钟没更新", "重启 watch_hang.py")


# ---------- 9. 看板 ----------
def check_dashboard():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8777/", timeout=5) as r:
            code = r.status
        if code == 200:
            ok("看板 8777", "HTTP 200")
        else:
            warn("看板 8777", f"HTTP {code}")
    except Exception as e:
        bad("看板 8777", f"打不开：{str(e)[:50]}", "python dashboard.py（看板是可选的，不影响刷课）")


# ---------- 10. 磁盘 ----------
def check_disk():
    for d in ("C:\\", "D:\\"):
        try:
            import shutil
            free = shutil.disk_usage(d).free / 1024 ** 3
            if free < 5:
                bad(f"磁盘 {d[0]}", f"只剩 {free:.1f} GB", "清一下 D:\\dsh\\_backups 或 %LOCALAPPDATA% 里的更新包")
            else:
                ok(f"磁盘 {d[0]}", f"剩 {free:.1f} GB")
        except Exception:
            pass


def main():
    as_json = "--json" in sys.argv
    RESULTS.clear()
    if not as_json:
        print("U校园刷课 · 环境自检\n" + "=" * 40)
    for fn in (check_proxy, check_deps, check_node, check_edge, check_openids,
               check_token, check_hang, check_watchdog, check_dashboard, check_disk):
        try:
            fn()
        except Exception as e:
            bad(fn.__name__, f"自检本身出错：{e}")

    if as_json:
        print(json.dumps(RESULTS, ensure_ascii=False, indent=1))
        return 0

    icon = {"ok": "✅", "warn": "⚠️ ", "bad": "❌"}
    for r in RESULTS:
        print(f"{icon[r['level']]} {r['name']}：{r['detail']}")
        if r["advice"]:
            print(f"     → {r['advice']}")
    bads = sum(1 for r in RESULTS if r["level"] == "bad")
    warns = sum(1 for r in RESULTS if r["level"] == "warn")
    print("\n" + "-" * 40)
    print(f"结论：{bads} 个必须修，{warns} 个建议看")
    return 1 if bads else 0


if __name__ == "__main__":
    sys.exit(main())
