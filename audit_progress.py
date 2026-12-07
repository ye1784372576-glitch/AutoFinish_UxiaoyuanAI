#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读审计：全量拉取可自动任务的远端完成状态，重建 state_done.json。"""
import json
import os
import sys
import time

from run_week import Runner, build_leaves, OBJECTIVE_BASES, PURE_BASES, STATE, ADIR

OUT = os.path.join(ADIR, "_audit.json")


def main():
    r = Runner()
    r.login()
    leaves = build_leaves(r.catalog())
    elig = []
    for l in leaves:
        base, tab = l["base"], l["tab_type"]
        if tab == "ut":
            continue
        if base in OBJECTIVE_BASES:
            l["kind"] = "objective"; elig.append(l)
        elif base in PURE_BASES and tab in ("text", "video"):
            l["kind"] = "pure"; elig.append(l)
    print("eligible", len(elig))

    rows = []
    for i, l in enumerate(elig, 1):
        leaf = l["leaf"]
        try:
            st = r.leaf_state(leaf)
        except Exception as e:
            print(f"  ERR {leaf} {e}")
            continue
        s = st.get("state") or {}
        rec = {"leaf": leaf, "base": l["base"], "kind": l["kind"], "name": l["name"],
               "score_pct": s.get("score_pct"), "state": s}
        rows.append(rec)
        if s.get("score_pct"):
            print(f"  DONE {leaf} {l['base']} pct={s.get('score_pct')} keys={list(s.keys())}")
        if i % 40 == 0:
            print(f"  .. {i}/{len(elig)}")
            time.sleep(0.3)
    json.dump(rows, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    done = [x for x in rows if (x["score_pct"] or 0) >= 1]
    print(f"\n已满分 {len(done)} / {len(rows)}")
    for d in done:
        print("   ", d["leaf"], d["base"], d["name"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
