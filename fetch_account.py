#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_account.py —— 抓单个账号的真实数据（学习时长/教程成绩/进度/总分），输出一行 JSON。

用法：set UACC=<alias> && python fetch_account.py
给 dashboard 用（dashboard 用子进程按账号调用它，避免 run_week 的模块级账号绑定问题）。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

ALIAS = os.environ.get("UACC", "").strip()
if not ALIAS:
    print(json.dumps({"error": "no UACC"}))
    raise SystemExit(0)

CUR = os.environ.get("UCUR", "")   # 本班 curriculaId：从课程页 URL 里抄，或用环境变量 UCUR
out = {"account": ALIAS, "ok": False, "error": ""}

try:
    import acc
    import run_week as rw

    r = rw.Runner()
    used = ""
    try:
        r._login_with_sso()
        used = "sso"
    except Exception as e:
        if "1506" not in str(e) and "验证码" not in str(e):
            raise
        if os.path.exists(rw.CURL):
            r = rw.Runner()
            r._login_with_curl()
            used = "cookie"
        elif os.path.exists(rw.CURL2):
            r = rw.Runner()
            r._login_with_real_curl()
            used = "curl"
        else:
            raise
    if not getattr(r, "jwt", ""):
        tj = r.s.get(f"{rw.UU}/user/data/getToken", timeout=30).json()
        r.openid, r.jwt = tj["openId"], tj["token"]
    out["openid"] = r.openid
    out["login"] = used

    u = (f"https://u.unipus.cn/user/student/myscore/scoreDetailNewV2"
         f"?school_id=&tch_id=&class_id={rw.CLASS_ID}&cur_id={CUR}")
    resp = r.s.get(u, headers={"X-Requested-With": "XMLHttpRequest",
                               "Accept": "application/json, text/plain, */*"}, timeout=40)
    rs = resp.json()["rs"]
    out["total"] = rs.get("totalGrade")
    out["semester"] = rs.get("semester")
    for g in rs.get("gradeDetail") or []:
        for m in g.get("moduleDetail") or []:
            if m.get("moduleType") == 1:
                out["dur_grade"] = m.get("moduleGrade")
                out["secs"] = 0
                for t in m.get("moduleDetail") or []:
                    out["secs"] = t.get("tutorialDuration", 0)
            elif m.get("moduleType") == 2:
                out["course_grade"] = m.get("moduleGrade")
                for t in m.get("moduleDetail") or []:
                    out["progress"] = t.get("learnProgress")

    st_path = os.path.join(HERE, "accounts", ALIAS, "state_done.json")
    with open(st_path, encoding="utf-8") as f:
        st = json.load(f)
    out["done_local"] = len(st.get("done") or {})
    out["skip_local"] = len(st.get("skip") or {})
    ts = [v.get("ts") or 0 for v in (st.get("done") or {}).values()]
    out["last_ts"] = max(ts) if ts else 0
    out["ok"] = True

    # 记一条时长采样，供看板的「每周」页统计（历史无法回填，从现在开始累积）
    try:
        import time as _t
        sp = os.path.join(HERE, "accounts", ALIAS, "dur_samples.jsonl")
        rec = {"ts": int(_t.time()), "secs": int(out.get("secs") or 0)}
        last = None
        if os.path.exists(sp):
            with open(sp, encoding="utf-8") as f:
                lines = [x for x in f.read().splitlines() if x.strip()]
            if lines:
                last = json.loads(lines[-1])
        if not (last and last.get("secs") == rec["secs"] and rec["ts"] - last.get("ts", 0) < 120):
            with open(sp, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + chr(10))
    except Exception:
        pass
except Exception as e:
    out["error"] = str(e)[:180]

print(json.dumps(out, ensure_ascii=False))
