#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读：按单元列出任务状态（已做/可自动待做/脚本跳过）。"""
import json
import os
import sys
from collections import Counter

from run_week import Runner, build_leaves, OBJECTIVE_BASES, PURE_BASES, SKIP_REASON

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state_done.json")


def main():
    st = json.load(open(STATE, encoding="utf-8"))
    done = st["done"]
    skip = st["skip"]
    r = Runner()
    r.login()
    leaves = build_leaves(r.catalog())
    cats = {}
    for l in leaves:
        u = (l.get("unit") or {}).get("name") or "?"
        base, tab = l["base"], l["tab_type"]
        if l["leaf"] in done:
            k = "done"
        elif tab == "ut":
            k = "skip:单元测试"
        elif base in OBJECTIVE_BASES:
            k = "pending"
        elif base in PURE_BASES and tab in ("text", "video"):
            k = "pending"
        else:
            k = "skip:" + (SKIP_REASON.get(base) or base or tab)
        cats.setdefault(u, Counter())[k] += 1
    for u in sorted(cats):
        c = cats[u]
        pend = c.get("pending", 0)
        print(f"{u}: 总{c.total()} 已做{c.get('done',0)} 待做(可自动){pend}")
        sk = {k[5:]: v for k, v in c.items() if k.startswith("skip:")}
        top = sorted(sk.items(), key=lambda x: -x[1])[:4]
        print("    脚本跳过:", ", ".join(f"{k}×{v}" for k, v in top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
