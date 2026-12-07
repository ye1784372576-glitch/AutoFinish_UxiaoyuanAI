# -*- coding: utf-8 -*-
"""Refresh the login cookies used by start.mjs (Edge injection).

    python refresh_login.py           # login and rewrite _edge_cookies.json
    python refresh_login.py --check    # only test whether current cookies work
"""
import sys, os, json, re

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJ, "AutoFinish_UxiaoyuanAI"))
os.chdir(os.path.join(PROJ, "AutoFinish_UxiaoyuanAI"))

OK, WARN, BAD = "[OK]", "[!]", "[X]"


def check_existing():
    p = os.path.join(HERE, "_edge_cookies.json")
    if not os.path.exists(p):
        return False
    try:
        data = json.load(open(p, encoding="utf-8"))
    except Exception:
        return False
    import requests
    s = requests.Session()
    for c in data.get("cookies") or []:
        s.cookies.set(c["name"], c["value"], domain=c.get("domain", ".unipus.cn"), path=c.get("path", "/"))
    try:
        r = s.get("https://u.unipus.cn/user/data/getToken", timeout=20, allow_redirects=False)
        return r.status_code == 200 and "token" in r.text
    except Exception:
        return False


def harvest():
    import run_week as rw
    r = rw.Runner()
    r._login_with_sso()
    tj = r.s.get(f"{rw.UU}/user/data/getToken", timeout=30).json()
    r.openid, r.jwt = tj["openId"], tj["token"]
    r.s.get(f"{rw.UC}/courses/{rw.COURSE}/menus", timeout=40)
    r.s.get(f"{rw.UC}/_pc_default/pc.html", params={"cid": rw.CLASS_ID}, timeout=40)
    cookies = [{"name": c.name, "value": c.value, "domain": c.domain or ".unipus.cn", "path": c.path or "/"}
               for c in r.s.cookies]
    land = ""
    try:
        rp = r.s.get(f"{rw.UC}/course/api/continue_study/{rw.COURSE}/{r.openid}/",
                     params={"classId": rw.CLASS_ID, "jwt": r.jwt}, timeout=40)
        m = re.search(r'"url"\s*:\s*"([^"]+)"', rp.text)
        if m:
            u = m.group(1)
            land = u if u.startswith("http") else f"https://ucontent.unipus.cn{u}"
    except Exception as e:
        print(f"   {WARN} 取续学页失败：{e}")
    if not land:
        land = f"{rw.UC}/_pc_default/pc.html?cid={rw.CLASS_ID}"
    out = {"cookies": cookies, "land": land, "openid": r.openid}
    json.dump(out, open(os.path.join(HERE, "_edge_cookies.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"   {OK} 已写入 {len(cookies)} 条登录 cookie")
    print(f"   {OK} 续学页：{land[:80]}...")
    return True


if __name__ == "__main__":
    if "--check" in sys.argv:
        alive = check_existing()
        print((OK + " 现有 cookie 可用") if alive else (BAD + " 现有 cookie 已失效，需要重新登录"))
        sys.exit(0 if alive else 1)
    try:
        harvest()
    except Exception as e:
        print(f"   {BAD} 登录失败：{type(e).__name__}: {str(e)[:150]}")
        if "1506" in str(e) or "captcha" in str(e).lower():
            print("      平台要求验证码：先用 Edge 打开 u.unipus.cn 手动登录一次，再重跑。")
        sys.exit(2)