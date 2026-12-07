#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_oral_folder.py —— 把「要念的稿子」导出成一个桌面文件夹，一条一文件。

数据来源：
  ① presentation（10 个必修）：accounts/<alias>/oral/*.md（含平台自带范文）
  ② 跟读 sentencesforrecord（20 个必修）：现场从内容接口取原文

用法：python make_oral_folder.py [alias=student] [--out 桌面目录名]
"""
import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

ap = argparse.ArgumentParser()
ap.add_argument("alias", nargs="?", default="student")
ap.add_argument("--out", default=None)
args = ap.parse_args()

ALIAS = args.alias
os.environ["UACC"] = ALIAS          # 必须在 import run_week 之前
import acc  # noqa: E402
import run_week as rw  # noqa: E402

DESK = args.out or os.path.join(os.path.expanduser("~"), "Desktop", "U校园口语稿")
os.makedirs(DESK, exist_ok=True)


def safe(name):
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def _plain(html):
    t = re.sub(r"<[^>]+>", "", html or "")
    import html as _htmlmod
    t = _htmlmod.unescape(t)
    t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
    return re.sub(r"\s+", " ", t).strip()


def parse_leaf(r, leaf):
    """返回 ('record', [(句子, 秒数)], None) 或 ('speak', [题目...], 范文) 或 (None, None, None)。"""
    try:
        c = r.content(leaf)
    except Exception:
        return None, None, None
    if isinstance(c, str):
        try:
            c = json.loads(c)
        except Exception:
            return None, None, None
    if not isinstance(c, dict):
        return None, None, None

    for key, val in c.items():
        if "sentencesforrecord" in key and isinstance(val, dict):
            sents = []
            for a in val.get("audios") or []:
                txt = _plain(a.get("html"))
                if txt:
                    dur = (a.get("audio") or {}).get("duration") or 0
                    sents.append((txt, dur))
            if sents:
                return "record", sents, None

    # 听音跟读（content_N:questions，每段带 audio + script.html）
    for key, val in c.items():
        if "questions" in key and isinstance(val, dict):
            sents = []
            for it in (val.get("content") or []):
                a = (it.get("audio") or {})
                dur = ((a.get("audio") or {}).get("duration")) or 0
                txt = _plain(((a.get("script") or {}).get("html")))
                if txt:
                    sents.append((txt, dur))
            if sents:
                return "record", sents, None

    for key, val in c.items():
        if "individualpresentation" in key and isinstance(val, dict):
            q = _plain((val.get("text") or {}).get("html"))
            essay = _plain(val.get("analysis"))
            if q or essay:
                return "speak", [q] if q else [], essay
    return None, None, None


def main():
    r = rw.Runner()
    r.login()
    req = [x for x in json.load(open("_required_map.json", encoding="utf-8")) if x.get("required")]

    oral_dir = os.path.join("accounts", ALIAS, "oral")
    presentations = []
    if os.path.isdir(oral_dir):
        for f in sorted(os.listdir(oral_dir)):
            if f.endswith(".md") and f != "ALL.md":
                presentations.append(f[:-3])

    magic = [x["leaf"] for x in req if (x.get("base") or "").startswith("magic_")]
    print(f"presentation 稿 {len(presentations)} 个；待探 magic_* {len(magic)} 个")

    readings = []    # (leaf, [(句子, 秒)])
    speaks = []      # (leaf, 题目列表, 范文)
    unknown = []
    for i, leaf in enumerate(magic, 1):
        try:
            kind, data, essay = parse_leaf(r, leaf)
        except Exception as e:
            print(f"  [{i}/{len(magic)}] {leaf}: 取内容出错 {str(e)[:50]}")
            unknown.append(leaf)
            continue
        if kind is None:
            unknown.append(leaf)
        if kind == "record":
            readings.append((leaf, data))
            print(f"  [{i}/{len(magic)}] {leaf}: 跟读 {len(data)} 句")
        elif kind == "speak":
            speaks.append((leaf, data, essay))
            print(f"  [{i}/{len(magic)}] {leaf}: 口语题")
        time.sleep(0.4)
    if unknown:
        print("  没识别出文本的 leaf：", " ".join(unknown))

    # ---------- 写文件 ----------
    idx = []

    # 跟读
    for n, (leaf, sents) in enumerate(readings, 1):
        name = f"跟读-{n:02d}-{leaf}.txt"
        body = [f"【跟读题 {n}】{leaf}", f"共 {len(sents)} 句。一句一句跟着念，念完等它跳下一句。", ""]
        for j, (txt, dur) in enumerate(sents, 1):
            body.append(f"{j}. {txt}   〔{dur:.1f}s〕" if dur else f"{j}. {txt}")
        body += ["", "念的时候：句子短，正常语速、别赶；末尾别看屏幕，等提示音再停。"]
        open(os.path.join(DESK, safe(name)), "w", encoding="utf-8").write("\n".join(body))
        idx.append((name, f"跟读 {len(sents)} 句"))

    # presentation
    for n, leaf in enumerate(presentations, 1):
        src = os.path.join(oral_dir, leaf + ".md")
        txt = open(src, encoding="utf-8").read()
        name = f"口语-{n:02d}-{leaf}.txt"
        open(os.path.join(DESK, safe(name)), "w", encoding="utf-8").write(txt)
        m = re.search(r"词数：(\d+)\s*词（正常语速约 ([\d.]+) 分钟）", txt)
        note = f"范文 {m.group(1)} 词 / 约 {m.group(2)} 分钟" if m else "见文件"
        idx.append((name, note))

    # 探测到的口语题（individualpresentation）
    for n, (leaf, qs, essay) in enumerate(speaks, 1):
        name = f"口语-补-{n:02d}-{leaf}.txt"
        body = [f"【口语题 {leaf}】", ""]
        for q in qs:
            body += ["题目：", q, ""]
        if essay:
            body += ["平台范文（照着念）：", essay, ""]
        else:
            body += ["（这道平台没给范文，用自己的话讲 1 分钟）", ""]
        open(os.path.join(DESK, safe(name)), "w", encoding="utf-8").write(chr(10).join(body))
        idx.append((name, f"口语 {len(qs)} 问" + ("，有范文" if essay else "，无范文")))

    # 目录
    lines = ["U校园 口语/跟读 要念的稿子", "=" * 32, "",
             f"共 {len(idx)} 个文件，一条一文件，按文件名序号念就行。", "",
             "怎么用：",
             "1. 打开平台对应那道题，点录音",
             "2. 按本文件念（跟读题一句一句；口语题整段）",
             "3. 念完提交，看分数；不过关再念一遍", "",
             "-" * 32]
    for name, note in idx:
        lines.append(f"{name}    —— {note}")
    open(os.path.join(DESK, "00-先看这里.txt"), "w", encoding="utf-8").write("\n".join(lines))

    print(f"\n已写入桌面文件夹：{DESK}")
    print(f"共 {len(idx)} 个文件（跟读 {len(readings)} + 口语 {len(presentations)}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
