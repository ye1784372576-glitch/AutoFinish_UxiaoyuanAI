#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补齐剩余可做的「非口语」任务：主观文本题（简答/写作）+ 自检/词汇（报进度）。

统一节奏：每 80–110 秒一个，duration 2.5–5 分钟。
用法：python extra_all.py [--limit N] [--dry]
"""
import argparse
import json
import os
import random
import re
import sys
import time

import acc                      # 多账号：账号靠 UACC/--account 解析
from run_week import Runner
from extra_text import build as build_text

ALIAS = acc.take_alias()        # 必须在模块级定义：main() 里的 _g(ALIAS, ...) 要用

HERE = os.path.dirname(os.path.abspath(__file__))
PICK = acc.path("_skiptypes.json")   # 按账号分类表：由 analyze_skipped.py 生成


def progress_only(r, leaf):
    return r.report_progress(leaf, random.randint(150_000, 300_000))


def main():
    from alock import guard as _g
    _g(ALIAS, "run")   # 同账号只允许一个写进程（run_week/extra 共用）
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--interval-min", type=int, default=80)
    ap.add_argument("--interval-max", type=int, default=110)
    ap.add_argument("--cool-every", type=int, default=0)
    ap.add_argument("--cool-secs", type=int, default=180)
    args = ap.parse_args()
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

    d = _load_pick(PICK)
    texts = [x for x in (d.get("text_possible") or []) if x[1] != "multimedia_upload"]
    onlyprogress = (d.get("special_vocab") or []) + (d.get("special_exitticket") or [])
    items = [("text", x) for x in texts] + [("prog", x) for x in onlyprogress]
    if args.limit:
        items = items[:args.limit]
    print(f"队列：文本 {len(texts)} 个 / 报进度 {len(onlyprogress)} 个 = {len(items)}")
    if args.dry:
        for k, (leaf, base, name) in items[:40]:
            print(f"  {k} {leaf} {base} {name}")
        return 0

    r = Runner()
    r.login()
    done = fail = skipn = 0
    for kind, (leaf, base, name) in items:
        st = (r.leaf_state(leaf).get("state") or {})
        if (st.get("score_pct") or 0) >= 1 or st.get("lastSubmit"):
            print(f"  [跳过] {leaf} 已有记录")
            skipn += 1
            continue
        try:
            if kind == "text":
                payload, n = build_text(r, leaf)
                r.submit(leaf, payload)
                r.report_progress(leaf, random.randint(150_000, 300_000))
                time.sleep(1.5)
                st = (r.leaf_state(leaf).get("state") or {})
                print(f"  [文本] {leaf} {name}: n={n} score={st.get('score')} pct={st.get('score_pct')}")
            else:
                code, txt = progress_only(r, leaf)
                time.sleep(1.5)
                st = (r.leaf_state(leaf).get("state") or {})
                print(f"  [进度] {leaf} {name}: http={code} state={st.get('state')}")
            done += 1
        except Exception as e:
            fail += 1
            msg = str(e)[:100]
            print(f"  [FAIL] {leaf} {name}: {msg}")
            if "600002" in msg or "600001" in msg:
                print("  限流，等 180s")
                time.sleep(180)
        w = random.uniform(args.interval_min, args.interval_max)
        print(f"  [间隔] {w:.0f}s")
        time.sleep(w)
        if args.cool_every and done and done % args.cool_every == 0:
            print(f"  [冷却] 已 {done} 个，停 {args.cool_secs//60} 分钟…")
            time.sleep(args.cool_secs)
    print(f"合计 成功{done} 失败{fail} 跳过{skipn}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
