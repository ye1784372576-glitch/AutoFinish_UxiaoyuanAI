#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""oral_prep.py —— 把必修口语题（presentation）平台自带的参考稿抽出来，供跟读/照念。

用法：
  .venv\\Scripts\\python.exe -u -X utf8 oral_prep.py --account student

产出：accounts/<alias>/oral/<leaf>.md、oral/ALL.md
（参考稿来自 content 的 analysis 字段——平台自己给的范文，不是我们编的。）
"""
import argparse
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

import acc

ALIAS = acc.take_alias()
ADIR = acc.acc_dir(ALIAS)

import run_week as rw

# 必修 presentation（来自 _required_map.json 实测）
REQUIRED_ORAL = ["u2g562", "u3g156", "u3g570", "u4g224", "u4g225",
                 "u4g578", "u5g597", "u6g591", "u7g593", "u8g595"]


def strip_html(s):
    s = s or ""
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</p>|</td>|</tr>|</li>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return "\n".join(x.strip() for x in s.splitlines()).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account", default=None)
    args = ap.parse_args()

    r = rw.Runner()
    r.login()
    name = {l["leaf"]: l.get("name") for l in rw.build_leaves(r.catalog())}

    outdir = os.path.join(ADIR, "oral")
    os.makedirs(outdir, exist_ok=True)
    rows = []
    for leaf in REQUIRED_ORAL:
        try:
            cd = r.content(leaf)
        except Exception as e:
            print(f"[FAIL] {leaf}: {e}")
            continue
        node = next(iter(cd.values()))
        checklist = strip_html((node.get("text") or {}).get("html"))
        script = strip_html(node.get("analysis"))
        dur = node.get("duration")
        words = len(re.findall(r"[A-Za-z']+", script))
        md = (f"# {leaf} · {name.get(leaf) or ''}\n\n"
              f"- 平台要求时长：{dur} 秒\n"
              f"- 参考稿词数：{words} 词（正常语速约 {words / 130:.1f} 分钟）\n\n"
              f"## 题目 / Checklist\n\n{checklist}\n\n"
              f"## 参考稿（平台 analysis 原文）\n\n{script}\n")
        with open(os.path.join(outdir, f"{leaf}.md"), "w", encoding="utf-8") as f:
            f.write(md)
        with open(os.path.join(outdir, f"{leaf}.txt"), "w", encoding="utf-8") as f:
            f.write(script + "\n")
        rows.append((leaf, name.get(leaf), dur, words, script))
        print(f"  {leaf} {name.get(leaf)} | {words} 词 | 参考时长 {dur}s")

    allmd = ["# 必修口语 10 个 · 参考稿汇总（平台自带 analysis）\n"]
    for leaf, nm, dur, words, script in rows:
        allmd.append(f"## {leaf} · {nm}（{words} 词，约 {words/130:.1f} 分钟）\n\n{script}\n")
    with open(os.path.join(outdir, "ALL.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(allmd))
    print(f"\n共 {len(rows)} 个，写到 {outdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
