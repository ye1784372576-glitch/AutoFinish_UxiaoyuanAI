# -*- coding: utf-8 -*-
"""把当前账号的会话 cookie 冻结成 _browser/_cookies_<alias>.json，供多实例启动器使用。

用法：python freeze_cookie.py <alias>
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)          # 仓库根目录（接口流的 *.py 都在这）
sys.path.insert(0, PROJ)
os.chdir(PROJ)

alias = sys.argv[1]
os.environ["UACC"] = alias

import run_week as rw               # noqa: E402  （要等 UACC 设好才能导入）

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
