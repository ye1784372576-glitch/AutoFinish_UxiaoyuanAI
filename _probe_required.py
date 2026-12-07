#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读探针：判断「必修内容」的口径——口语题算不算必修。
手段：1) course_progress 全量 JSON 里找 required/compulsory 类字段
      2) 打印每个 leaf 的完成状态，和成绩接口的 learnProgress / 教程成绩 对账
不提交、不写任何状态。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

import run_week as rw

OUT = "_progress_raw.json"


def find_keys(o, acc, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            acc.setdefault(k, []).append(path)
            find_keys(v, acc, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o[:3]):
            find_keys(v, acc, f"{path}[{i}]")


def main():
    r = rw.Runner()
    r.login()
    print("login OK")

    j = r._json(f"{rw.UC}/course/api/v2/course_progress/{rw.COURSE}/{r.openid}/default/", timeout=60)
    json.dump(j, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    rt = j.get("rt") or {}
    print("顶层 keys:", list(j))
    print("rt keys:", list(rt))

    keys = {}
    find_keys(j, keys)
    hit = [k for k in keys if any(w in k.lower() for w in
           ("required", "compuls", "must", "optional", "elective", "select", "score", "progress", "count"))]
    print("\n可疑字段:", hit)
    for k in hit:
        print(f"  {k}  例于 {keys[k][0]}")
    print()

    # 打印第一个 unit 的结构
    units = rt.get("units") or {}
    print("units:", list(units)[:12], "...共", len(units))
    if units:
        k0 = list(units)[0]
        print(f"\n--- units[{k0}] ---")
        print(json.dumps(units[k0], ensure_ascii=False)[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
