# -*- coding: utf-8 -*-
"""为每个账号生成 _browser/_cookies_<alias>.json，供多实例启动器使用。

用法：python make_cookies.py [alias ...]   # 不传 = 依次跑 accounts/ 下所有账号
"""
import sys, os, json

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)          # 仓库根目录（接口流的 *.py 都在这）
sys.path.insert(0, PROJ)
os.chdir(PROJ)


def all_aliases():
    base = os.path.join(PROJ, "accounts")
    try:
        return sorted(d for d in os.listdir(base)
                      if os.path.exists(os.path.join(base, d, "配置我运行我.py")))
    except OSError:
        return []


aliases = sys.argv[1:] or all_aliases()
if not aliases:
    raise SystemExit("accounts/ 下没有账号目录，先跑 add_account.py 或手工建一个")

import run_week as rw               # noqa: E402

for alias in aliases:
    os.environ["UACC"] = alias
    try:
        r = rw.Runner()
        r._login_with_sso()
        tj = r.s.get(f"{rw.UU}/user/data/getToken", timeout=30).json()
        r.openid, r.jwt = tj["openId"], tj["token"]
        r.s.get(f"{rw.UC}/courses/{rw.COURSE}/menus", timeout=40)
        r.s.get(f"{rw.UC}/_pc_default/pc.html", params={"cid": rw.CLASS_ID}, timeout=40)
        cookies = [{"name": c.name, "value": c.value,
                    "domain": c.domain or ".unipus.cn", "path": c.path or "/"}
                   for c in r.s.cookies]
        land = f"{rw.UC}/_pc_default/pc.html?cid={rw.CLASS_ID}"
        out = {"cookies": cookies, "land": land, "openid": r.openid, "alias": alias}
        p = os.path.join(HERE, f"_cookies_{alias}.json")
        json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"[OK] {alias}: {len(cookies)} cookies -> {p}")
    except Exception as e:
        print(f"[X] {alias}: {str(e)[:100]}")
