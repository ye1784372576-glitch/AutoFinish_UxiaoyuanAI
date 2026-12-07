#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mark_pending.py —— 把「要真人发声 / 要真文件」的必修题登记为待办并先跳过。

用法：.venv\\Scripts\\python.exe -u -X utf8 mark_pending.py --account student

做三件事：
  1. 从 _required_map.json 里挑出必修、且脚本做不了的（presentation / multimedia_upload）
  2. 写 accounts/<alias>/pending_manual.json（含题目名、类型、已有稿件/音频路径）
  3. 往 state_done.json 的 skip 里登记，避免以后被当成"漏做"
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

import acc

ALIAS = acc.take_alias()
ADIR = acc.acc_dir(ALIAS)

MANUAL_BASES = {"presentation", "multimedia_upload", "roleplay", "roleplay_old",
                "sentencerecord", "scoopforsentencesrecord_course"}
def _load_required_map(path="_required_map.json"):
    """读必修名单。缺失时给出可执行提示，而不是抛 FileNotFoundError。

    这个文件是**按账号**生成的（每人的课程 leaf 和必修口径不同），所以不随仓库发布。
    生成方式：python _probe_required_map.py
    """
    if not os.path.exists(path):
        sys.stderr.write(
            f"缺少 {path}\n"
            "  它是按账号生成的必修名单，不随仓库发布。先生成它：\n"
            "      python _probe_required_map.py\n"
        )
        sys.exit(2)
    return json.load(open(path, encoding="utf-8"))

WHY = "待人工：需真实录音/文件（2026-10-24 决定先跳过，先走时长+其余必修）"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account", default=None)
    args = ap.parse_args()

    req = _load_required_map(os.path.join(HERE, "_required_map.json"))
    sp = os.path.join(ADIR, "state_done.json")
    st = json.load(open(sp, encoding="utf-8"))
    done = st.setdefault("done", {})
    skip = st.setdefault("skip", {})

    oral_dir = os.path.join(ADIR, "oral")
    items = []
    for x in req:
        leaf, base = x["leaf"], (x.get("base") or "")
        if not x.get("required") or base not in MANUAL_BASES or leaf in done:
            continue
        item = {"leaf": leaf, "base": base, "name": x.get("name"),
                "required": True, "状态": "待人工",
                "稿件": (f"oral/{leaf}.md" if os.path.exists(os.path.join(oral_dir, f"{leaf}.md")) else ""),
                "音频": (f"oral/{leaf}.wav" if os.path.exists(os.path.join(oral_dir, f"{leaf}.wav")) else ""),
                "说明": ("需真人录音（照着平台范文念即可，脚本会跳过）"
                         if base == "presentation" else "需上传真实的音频/视频文件")}
        items.append(item)
        skip[leaf] = WHY

    os.makedirs(ADIR, exist_ok=True)
    out = os.path.join(ADIR, "pending_manual.json")
    json.dump(items, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(st, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"[{ALIAS}] 登记待人工 {len(items)} 个 → {out}")
    for it in items:
        print(f"  {it['leaf']:10s} {it['base']:18s} {it['name']}  稿件:{it['稿件'] or '-'} 音频:{it['音频'] or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
