#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补齐「复合题（magic_*）里全客观」的任务：多页 state 提交。

用法：
  python extra_magic.py --leaf u1g56
  python extra_magic.py --count 9
"""
import argparse
import json
import os
import random
import sys
import time

import acc                      # 多账号：账号靠 UACC/--account 解析
from run_week import Runner

ALIAS = acc.take_alias()        # 必须在模块级定义：main() 里的 _g(ALIAS, ...) 要用

HERE = os.path.dirname(os.path.abspath(__file__))
PICK = acc.path("_skiptypes.json")   # 按账号分类表：由 analyze_skipped.py 生成


def _load_pick(path):
    """读按账号生成的分类表；缺失时提示生成命令，而不是抛 FileNotFoundError。"""
    if not os.path.exists(path):
        sys.stderr.write(
            f"缺少 {path}\n"
            "  它是按账号生成的题型分类表。先生成它：\n"
            "      python analyze_skipped.py\n"
        )
        sys.exit(2)
    return json.load(open(path, encoding="utf-8"))


def load_pick():
    d = _load_pick(PICK)
    return d.get("objective_magic") or []


def build(r, leaf):
    cd = r.content(leaf)
    sm = r.summary(leaf)
    im = sm.get("indexMap") or {}
    ts = str(int(time.time()))
    sub = {"version": ts}
    al, ans = {}, {}
    gi = 0
    for pname in sorted(im, key=lambda x: int(x.split("_")[1])):
        page = im[pname]
        k = pname.split("_")[1]
        root = next((x for x in cd if x.startswith(f"content_{k}:")), None)
        if not root:
            raise RuntimeError(f"找不到 {pname} 对应的 content_{k}")
        qs = cd[root].get("questions") or []
        for cname, comp in page.items():
            rules = comp.get("rules") or []
            qid = comp.get("qid")
            sa = {}
            for j, rule in enumerate(rules):
                if j >= len(qs):
                    break
                a = (qs[j].get("answers") or ([qs[j]["answer"]] if qs[j].get("answer") else []))
                if not a:
                    raise RuntimeError(f"{leaf} 居然有题没答案")
                a = a if rule == "contain" else (a[0] if isinstance(a, list) else a)
                sa[str(j)] = a
                al[str(gi)] = {"student_answer": a, "isDone": True, "version": "v2", "rule": rule}
                ans[str(gi)] = {"student_answer": a, "isDone": True, "version": "v2", "rule": rule,
                                "user_answer": {"qid": qid, "rule": rule,
                                                "answer": {"index": j, "answer": a, "version": "v2"},
                                                "content": "", "id": f"{qid}-{j}",
                                                "offset": comp.get("offset", 0)}}
                gi += 1
            sub.setdefault(pname, {})[f"{cname}_1"] = {"student_answers": sa}
    sub["__EXTEND_DATA__"] = {"__SUMMARY__": {"answerList": al}}
    payload = {"enable_mistake": False, "version": "default", "record_version": ts,
               "state": json.dumps(sub, ensure_ascii=False, separators=(",", ":")),
               "specific_scores": [None] * len(al), "answers": ans}
    return payload, len(al)


def main():
    from alock import guard as _g
    _g(ALIAS, "run")   # 同账号只允许一个写进程（run_week/extra 共用）
    ap = argparse.ArgumentParser()
    ap.add_argument("--leaf", default="")
    ap.add_argument("--count", type=int, default=0)
    ap.add_argument("--interval-min", type=int, default=60)
    ap.add_argument("--interval-max", type=int, default=120)
    args = ap.parse_args()

    r = Runner()
    r.login()
    todo = load_pick()
    if args.leaf:
        want = set(args.leaf.split(","))
        todo = [x for x in todo if x[0] in want]
    if args.count:
        todo = todo[:args.count]
    print(f"待补 {len(todo)} 个：{[x[0] for x in todo]}")
    ok = skipn = 0
    for leaf, base, name in todo:
        st0 = (r.leaf_state(leaf).get("state") or {})
        if (st0.get("score_pct") or 0) >= 1:
            print(f"  [跳过] {leaf} 已满分")
            skipn += 1
            continue
        dur = random.randint(300_000, 480_000)
        try:
            payload, n = build(r, leaf)
            r.submit(leaf, payload)
            r.report_progress(leaf, dur)
            time.sleep(1.5)
            st = (r.leaf_state(leaf).get("state") or {})
            pct = st.get("score_pct") or 0
            print(f"  {leaf} {name}: subtask={n} score={st.get('score')} pct={pct}")
            if pct >= 1:
                ok += 1
        except Exception as e:
            print(f"  [FAIL] {leaf} {name}: {str(e)[:120]}")
        if args.count or len(todo) > 1:
            w = random.uniform(args.interval_min, args.interval_max)
            print(f"  [间隔] {w:.0f}s")
            time.sleep(w)
    print(f"完成 {ok}/{len(todo)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
