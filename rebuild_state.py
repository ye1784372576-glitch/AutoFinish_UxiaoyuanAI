#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 _audit.json 重建 state_done.json（远端为唯一真相）。"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
import acc
ADIR = acc.acc_dir(acc.take_alias())
AUD = os.path.join(ADIR, "_audit.json")
STATE = os.path.join(ADIR, "state_done.json")

# 已锁定分数、不能再提交的 leaf（首次提交已定分）
LOCKED = {
    "u1g37": "首次提交被记 0 分（多选编码试验），平台只认第一次",
}


def main():
    rows = json.load(open(AUD, encoding="utf-8"))
    old_done = {}
    if os.path.exists(STATE):
        try:
            old_done = (json.load(open(STATE, encoding="utf-8")) or {}).get("done") or {}
        except Exception:
            old_done = {}
    done, skip = {}, dict(LOCKED)
    for r in rows:
        pct = r.get("score_pct") or 0
        st = r.get("state") or {}
        leaf = r["leaf"]
        if pct >= 1:
            done[leaf] = {"ts": st.get("lastSubmit") or 0, "score_pct": pct,
                          "kind": r["kind"], "name": r["name"], "note": "remote"}
        elif r["kind"] == "pure" and st.get("lastSubmit"):
            # 纯内容只看访问记录，score 恒为空
            done[leaf] = {"ts": st.get("lastSubmit") or 0, "score_pct": 0,
                          "kind": "pure", "name": r["name"], "note": "pure-reported"}
        if leaf in done and leaf in old_done and old_done[leaf].get("dur_ms"):
            done[leaf]["dur_ms"] = old_done[leaf]["dur_ms"]
    json.dump({"done": done, "skip": skip}, open(STATE, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"重建：done={len(done)}（其中纯内容 {sum(1 for v in done.values() if v['kind']=='pure')}） skip={len(skip)}")
    for k, v in sorted(done.items(), key=lambda x: -x[1]["ts"]):
        print(f"  {k:8s} {v['kind']:9s} {v['note']:14s} {v['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
