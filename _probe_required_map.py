#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读：把每个 leaf 的 flowStrategy.required 全量拉一遍，得出「必修内容」真实名单。
产出 _required_map.json；并用它和成绩接口的 learnProgress / 教程成绩 对账。
不提交、不写任何学习状态。
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

import run_week as rw

OUT = "_required_map.json"


def main():
    r = rw.Runner()
    r.login()

    d = json.load(open("_course_struct.json", encoding="utf-8"))
    c = json.loads(d["course"])
    leaves = []

    def walk(n):
        if isinstance(n, dict):
            if n.get("role") == "group" and n.get("url"):
                leaves.append({"leaf": n["url"], "base": n.get("base") or "",
                               "tab": n.get("tab_type"), "name": n.get("name") or ""})
            for v in n.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(c)
    print("全部 leaf:", len(leaves))

    rows = []
    for i, l in enumerate(leaves, 1):
        try:
            j = r._json(f"{rw.UC}/api/mobile/user_module/{rw.COURSE}/{l['leaf']}/progress/v2/")
            dd = j.get("data") or {}
            fs = dd.get("flowStrategy") or {}
            st = dd.get("state") or {}
            rows.append({**l,
                         "required": fs.get("required"),
                         "state": st.get("state"),
                         "score_avg": st.get("score_avg"),
                         "score_pct": st.get("score_pct")})
        except Exception as e:
            rows.append({**l, "err": f"{type(e).__name__}: {e}"})
            print(f"  ERR {l['leaf']} {e}")
        if i % 50 == 0:
            print(f"  .. {i}/{len(leaves)}")
            time.sleep(0.4)
        time.sleep(0.12)

    json.dump(rows, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    ok = [x for x in rows if "required" in x]
    req = [x for x in ok if x["required"] is True]
    nor = [x for x in ok if x["required"] is False]
    print(f"\n探到 {len(ok)} 个；required=True {len(req)}，required=False {len(nor)}")

    ORAL = ("sentencerecord", "scoopforsentencesrecord", "roleplay", "presentation")
    oral = [x for x in ok if any(o in (x["base"] or "") for o in ORAL)]
    print(f"口语 leaf {len(oral)}：required=True {sum(1 for x in oral if x['required'] is True)}"
          f" / False {sum(1 for x in oral if x['required'] is False)}")

    done_req = [x for x in req if (x.get("state") or 0) >= 1]
    print(f"必修里已完成 {len(done_req)}")
    tot = sum((x.get("score_avg") or 0) for x in req)
    if req:
        print(f"必修平均分（score_avg 均值，未做记0）= {tot/len(req):.1f}")
    done_all = [x for x in ok if (x.get("state") or 0) >= 1]
    print(f"全部已完成 {len(done_all)} / {len(ok)} = {len(done_all)/len(ok)*100:.1f}%")
    if done_req:
        print(f"必修完成率 {len(done_req)}/{len(req)} = {len(done_req)/len(req)*100:.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
