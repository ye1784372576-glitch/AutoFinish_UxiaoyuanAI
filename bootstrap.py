#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bootstrap.py —— 一条命令装好并体检。

两种输入（二选一，DSH 会自动挑）：
  python bootstrap.py --curl-file judge_curl.txt   # 人已经把 cURL 存成文件
  python bootstrap.py --curl "curl --url 'https://ucontent...' -b '...' ..."  # 人直接粘了一整段

它会：建 .venv + 装依赖 → 解析 cURL → 从浏览器历史补课程号 → 写 课程配置.py / judge_curl.txt → 体检（拉目录）。
"""
from contextlib import closing
import argparse
import shutil
import sqlite3
import tempfile
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(HERE, ".venv")
VPY = os.path.join(VENV, "Scripts", "python.exe")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0")


def ensure_env():
    need = []
    try:
        import requests  # noqa
    except Exception:
        need.append("requests")
    try:
        from Cryptodome.Cipher import AES  # noqa
    except Exception:
        need.append("pycryptodomex")
    if not need:
        return
    if not os.path.exists(VPY):
        print("[1/4] 建虚拟环境 .venv …")
        subprocess.run([sys.executable, "-m", "venv", VENV], check=True)
    print(f"[1/4] 装依赖 {need} …")
    subprocess.run([VPY, "-m", "pip", "install", "-q", *need], check=True)
    print("[1/4] 切到 venv 继续")
    os.execv(VPY, [VPY, "-u", "-X", "utf8", os.path.abspath(__file__)] + sys.argv[1:])


def parse_curl(text):
    cookie = None
    for rx in (r"-b\s+'([^']+)'", r'-b\s+"([^"]+)"', r"--cookie\s+['\"]([^'\"]+)"):
        m = re.search(rx, text)
        if m:
            cookie = m.group(1)
            break
    tok = re.search(r"-H\s+'x-annotator-auth-token:\s*([^']+)'", text, re.I) or \
        re.search(r'-H\s+"x-annotator-auth-token:\s*([^"]+)"', text, re.I)
    csrf = re.search(r"-H\s+'x-csrftoken:\s*([^']+)'", text, re.I) or \
        re.search(r'-H\s+"x-csrftoken:\s*([^"]+)"', text, re.I)
    url = re.search(r"--url\s+'([^']+)'", text) or re.search(r'--url\s+"([^"]+)"', text) or \
        re.search(r"curl\s+'([^']+)'", text)
    return {
        "cookie": cookie,
        "token": tok.group(1).strip() if tok else None,
        "csrf": csrf.group(1).strip() if csrf else None,
        "url": url.group(1) if url else "",
    }


def cookie_dict(cookie):
    return dict(p.strip().split("=", 1) for p in cookie.split(";") if "=" in p)


def history_urls():
    URLs = []
    local = os.environ.get("LOCALAPPDATA", "")
    for browser in ("Microsoft\\Edge", "Google\\Chrome"):
        base = os.path.join(local, browser, "User Data")
        if not os.path.isdir(base):
            continue
        for prof in os.listdir(base):
            src = os.path.join(base, prof, "History")
            if not os.path.exists(src):
                continue
            try:
                with tempfile.TemporaryDirectory(prefix="ux-history-") as workspace:
                    tmp = os.path.join(workspace, "History.db")
                    shutil.copy2(src, tmp)
                    with closing(sqlite3.connect(tmp)) as con:
                        rows = con.execute(
                            "select url from urls order by last_visit_time desc limit 3000"
                        ).fetchall()
                    URLs.extend(r[0] for r in rows)
            except (OSError, sqlite3.Error):
                continue
    return URLs


def detect(urls, c):
    cfg = {"COURSE_KEY": None, "CLASS_ID": None, "DB_COURSE_ID": "1202",
           "ECC_ID": None, "SCHOOL_ID": None}
    m = re.search(r"course-v1:[A-Za-z0-9+_:.\-]+", c.get("url") or "")
    if m:
        cfg["COURSE_KEY"] = m.group(0)
    m = re.search(r"[?&#]cid=(\d+)", c.get("url") or "")
    if m:
        cfg["CLASS_ID"] = m.group(1)
    for u in [c.get("url") or ""] + urls:
        if "unipus" not in u:
            continue
        for k, rx in (("COURSE_KEY", r"course-v1:[A-Za-z0-9+_:.\-]+"),
                      ("CLASS_ID", r"[?&#]cid=(\d+)"),
                      ("CLASS_ID", r"classId=(\d+)"),
                      ("DB_COURSE_ID", r"courseId=(\d+)"),
                      ("ECC_ID", r"eccId=(\d+)"),
                      ("SCHOOL_ID", r"school_id=(\d+)")):
            if not cfg.get(k):
                mm = re.search(rx, u)
                if mm:
                    cfg[k] = mm.group(1) if mm.groups() else mm.group(0)
        if cfg["COURSE_KEY"] and cfg["CLASS_ID"]:
            break
    return cfg


def write_cfg(cfg, user="", pwd=""):
    open(os.path.join(HERE, "课程配置.py"), "w", encoding="utf-8").write(
        "# -*- coding: utf-8 -*-\n# 由 bootstrap.py 自动生成；换课就重跑 bootstrap.py\n"
        f'COURSE_KEY = "{cfg.get("COURSE_KEY") or ""}"\n'
        f'DB_COURSE_ID = "{cfg.get("DB_COURSE_ID") or "1202"}"\n'
        f'CLASS_ID = "{cfg.get("CLASS_ID") or ""}"\n'
        f'ECC_ID = "{cfg.get("ECC_ID") or ""}"\n'
        f'SCHOOL_ID = "{cfg.get("SCHOOL_ID") or ""}"\n'
        f'\n# 账号登录（可选；有 judge_curl.txt 时不会用到）\n'
        f'ACCOUNT_USERNAME = "{user}"\nACCOUNT_PASSWORD = "{pwd}"\n')


def sso_login(s, user, pwd):
    r = s.post("https://sso.unipus.cn/sso/0.1/sso/login", timeout=30,
               json={"username": user, "password": pwd, "remember": True,
                     "agreement": True, "service": "https://u.unipus.cn/home"},
               headers={"Origin": "https://sso.unipus.cn", "Referer": "https://sso.unipus.cn/sso/login"})
    try:
        j = r.json()
    except Exception:
        raise SystemExit(f"登录接口返回非 JSON（{r.status_code}）")
    code = str(j.get("code"))
    if code == "1506":
        raise SystemExit("登录被要求图片/滑块验证码（1506）。这条账号登录路走不通，请改用 cURL 方式。")
    if code != "0":
        raise SystemExit(f"账号登录失败：code={code} {j.get('msg') or j.get('error') or ''}")
    s.get("https://sso.unipus.cn/sso/login", timeout=40,
          params={"service": "https://u.unipus.cn/user/student"})
    return f"登录成功（{user[:3]}***）"


def rewrite_curl(cd, token, csrf, url=""):
    leaf = ""
    m = re.search(r"/submit/([^/]+)/([^/]+)/", url or "")
    if m:
        leaf = f"{m.group(1)}/{m.group(2)}"
    jar = "; ".join(f"{k}={v}" for k, v in cd.items())
    open(os.path.join(HERE, "judge_curl.txt"), "w", encoding="utf-8").write(
        f"curl --url 'https://ucontent.unipus.cn/course/api/v3/submit/{leaf or 'COURSE/LEAF'}/' \\\n"
        "  -H 'accept: */*' \\\n  -H 'content-type: application/json' \\\n"
        f"  -H 'user-agent: {UA}' \\\n"
        f"  -H 'x-annotator-auth-token: {token}' \\\n  -H 'x-csrftoken: {csrf}' \\\n"
        f"  -b '{jar}'\n")


def cfg_accounts():
    p = os.path.join(HERE, "课程配置.py")
    if not os.path.exists(p):
        return "", ""
    import ast
    try:
        tree = ast.parse(open(p, encoding="utf-8-sig").read())
    except Exception:
        return "", ""
    v = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            try:
                v[n.targets[0].id] = ast.literal_eval(n.value)
            except Exception:
                pass
    return str(v.get("ACCOUNT_USERNAME") or ""), str(v.get("ACCOUNT_PASSWORD") or "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--curl-file", default=os.path.join(HERE, "judge_curl.txt"))
    ap.add_argument("--curl", default="")
    ap.add_argument("--user", default="")
    ap.add_argument("--password", default="")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args()
    ensure_env()
    import requests

    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
    text = args.curl
    if not text and os.path.exists(args.curl_file):
        text = open(args.curl_file, encoding="utf-8", errors="replace").read()
    if not (args.user and args.password) and not text:
        u, p = cfg_accounts()
        if u and p:
            args.user, args.password = u, p
            print(f"[1/4] 从 课程配置.py 读到账号（{u[:3]}***）")

    c = {"url": ""}
    if args.user and args.password and not text:
        print("[2/4] 账号登录（SSO）…")
        print("      " + sso_login(s, args.user, args.password))
        rr = s.get("https://u.unipus.cn/user/data/getToken", timeout=30)
        if rr.status_code != 200 or "json" not in (rr.headers.get("content-type") or ""):
            raise SystemExit(f"登录后仍拿不到 token（getToken {rr.status_code}）")
        token = rr.json().get("token")
        cd = {ck.name: ck.value for ck in s.cookies}
        csrf = s.cookies.get("csrftoken") or cd.get("csrftoken")
        print(f"      cookie {len(cd)} 个，token {'有' if token else '无'}")
    else:
        if not text:
            raise SystemExit("没有登录信息：请让用户给账号密码（--user/--password），"
                             "或按说明复制一条 cURL（--curl-file）。")
        c = parse_curl(text)
        if not c["cookie"]:
            raise SystemExit("这段 cURL 里没找到 -b 'cookie'，可能复制的是别的请求。")
        cd = cookie_dict(c["cookie"])
        token = c["token"]
        csrf = c["csrf"] or cd.get("csrftoken")
        print(f"[2/4] 解析 cURL：cookie {len(cd)} 个，token {'有' if token else '无'}，csrf {'有' if csrf else '无'}")
        for k, v in cd.items():
            s.cookies.set(k, v, domain=".unipus.cn", path="/")
        if not token:
            print("      没带 token，试着自己换一个 …")
            r = s.get("https://u.unipus.cn/user/data/getToken", timeout=30)
            if r.status_code == 200:
                token = r.json().get("token")

    print("[3/4] 识别课程 …")
    cfg = detect(history_urls(), c)
    # 账号路径：再从学生首页里找 classId / course key
    try:
        html = s.get("https://u.unipus.cn/user/student", timeout=40).text
        if not cfg.get("CLASS_ID"):
            m = re.search(r"classId=(\d+)", html)
            if m:
                cfg["CLASS_ID"] = m.group(1)
        if not cfg.get("COURSE_KEY"):
            m = re.search(r"course-v1:[A-Za-z0-9+_:.\-]+", html)
            if m:
                cfg["COURSE_KEY"] = m.group(0)
    except Exception:
        pass
    print("      " + json.dumps(cfg, ensure_ascii=False))
    if not cfg["COURSE_KEY"] or not cfg["CLASS_ID"]:
        raise SystemExit("认不出 course key 或 classId：请把课程页地址栏的完整链接贴给 DSH。")

    if args.no_write:
        print("（--no-write：不落盘）")
        return 0
    write_cfg(cfg, args.user, args.password)
    if token:
        rewrite_curl(cd, token, csrf or "", c.get("url") or "")
        print("      已写 课程配置.py / judge_curl.txt（下次直接复用会话，不必重新登录）")

    print("[4/4] 体检：拉课程目录 …")
    s.headers.update({"X-CSRFTOKEN": csrf or "", "X-ANNOTATOR-AUTH-TOKEN": token or "",
                      "uni-client-ver": "12040", "appid": "5",
                      "Referer": f"https://ucontent.unipus.cn/_pc_default/pc.html?cid={cfg['CLASS_ID']}"})
    s.get("https://ucontent.unipus.cn/_pc_default/pc.html", params={"cid": cfg["CLASS_ID"]}, timeout=40)
    u = f"https://ucontent.unipus.cn/course/api/course_catalog/{cfg['COURSE_KEY']}/default/"
    rr = s.get(u, headers=s.headers, timeout=60, allow_redirects=False)
    if rr.status_code == 200 and "json" in (rr.headers.get("content-type") or ""):
        toc = ((rr.json().get("rt") or {}).get("toc") or [])
        print(f"      ✅ 目录可读：{len(toc)} 个单元。下一步：")
        print("      .venv\\Scripts\\python.exe -u -X utf8 run_week.py --dry-run --count 3")
    else:
        print(f"      ⚠ 目录请求 {rr.status_code}（cookie 可能过期，或 course key 不对）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
