#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读：把「脚本跳过」的任务按可做性分类（客观可补 / 纯文本 / 需录音 / 特殊交互）。"""
import json
import os
import sys
import time
from collections import Counter, defaultdict

from run_week import Runner, build_leaves, OBJECTIVE_BASES, PURE_BASES, SKIP_REASON

HERE = os.path.dirname(os.path.abspath(__file__))
OBJ_RULES = {"eq", "eq_ig_case", "in", "contain"}


def classify(r, l):
    try:
        cd = r.content(l["leaf"])
    except Exception as e:
        return "content_err", str(e)[:60]
    pages = cd if isinstance(cd, list) else [cd]
    roots = []
    for pg in pages:
        roots.extend(pg.keys())
    try:
        im = (r.summary(l["leaf"]).get("indexMap") or {})
    except Exception:
        im = {}
    rules = []
    for p, comps in im.items():
        for c, comp in comps.items():
            rs = comp.get("rules")
            rules.extend(rs if isinstance(rs, list) else [rs])
    rs = set(rules)
    if not im:
        if any("discussion" in x for x in roots):
            return "special_discussion", roots
        if any("vocabulary" in x for x in roots):
            return "special_vocab", roots
        if any("exitTicket" in x for x in roots) or any("exitticket" in x.lower() for x in roots):
            return "special_exitticket", roots
        return "special_other", roots
    if "subjective_with_score" in rs:
        return "needs_audio", roots
    if "subjective" in rs:
        return "text_possible", roots
    if rs and rs <= OBJ_RULES:
        # 还要确认每题都有标准答案
        has_ans = True
        for pg in pages:
            for root, body in pg.items():
                if "questions" in root and isinstance(body, dict):
                    for q in (body.get("questions") or []):
                        if not (q.get("answers") or q.get("answer")):
                            has_ans = False
        return ("objective_magic" if has_ans else "objective_noanswer"), roots
    return "unknown", list(rs)


def main():
    r = Runner()
    r.login()
    leaves = build_leaves(r.catalog())
    st = json.load(open(os.path.join(HERE, "state_done.json"), encoding="utf-8"))
    done, skip = st["done"], st["skip"]
    buckets = defaultdict(list)
    for l in leaves:
        base, tab = l["base"], l["tab_type"]
        if l["leaf"] in done or l["leaf"] in skip:
            continue
        if base in OBJECTIVE_BASES or (base in PURE_BASES and tab in ("text", "video")):
            continue
        kind, info = classify(r, l)
        buckets[kind].append((l["leaf"], base, l.get("name")))
        time.sleep(0.2)
    print("\n=== 分类结果 ===")
    for k, v in sorted(buckets.items(), key=lambda x: -len(x[1])):
        print(f"{len(v):3d}  {k}")
        for leaf, base, name in v[:6]:
            print(f"      {leaf} {base} {name}")
    json.dump({k: v for k, v in buckets.items()}, open(os.path.join(HERE, "_skiptypes.json"), "w",
              encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
