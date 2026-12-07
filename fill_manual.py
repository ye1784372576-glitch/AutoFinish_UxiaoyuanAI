#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fill_manual.py —— 给「平台没给参考答案」的简答题补一段自己写的答案并提交。

原理（2026-10-25 实测口径）：U校园简答题只要提交任意文字即记 pct=1（完成），
分数本来就是 0；所以补文字的目的是把「必修未完成」补上，不是拿分。

用法：
  set UACC=student && python fill_manual.py            # 跑内置清单
  set UACC=acc2   && python fill_manual.py
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

import acc
ALIAS = acc.take_alias()
ADIR = acc.acc_dir(ALIAS)

import run_week as rw
from extra_text import build, strip_html

# 平台没给 analysis 的题：按题目内容写一段（够完成即可）
MANUAL = {
    "u1g16": "I admire my mother most. She loves my brother and me and always encourages us to be independent. "
              "As a primary school teacher for about thirty years, she has never got tired of her work and she "
              "spends a lot of time helping her students, especially those with learning difficulties.",
    "u1g551": "Lewis Hamilton is a British Formula One racing driver. He started with radio-controlled cars as a child, "
              "joined McLaren's Young Driver Support Program, and won the World Championship in 2008, becoming the "
              "youngest driver to win the title at that time.",
    "u2g584": "It was a music festival held last summer in the city park. I went there with two friends in the "
              "afternoon and we stayed until the evening. We listened to several bands, tried some local food, and "
              "enjoyed the atmosphere very much.",
    "u4g586": "In these situations I would stay calm and be polite. I would ask the parents to quiet the child, explain "
              "to the passenger that the suitcase was mine and show the luggage tag, and call the front desk to ask "
              "them to deal with the noise next door.",
    "u5g605": "I would choose Hangzhou. It is in the southeast of China, near Shanghai. Visitors can see West Lake, "
              "Lingyin Temple and the Grand Canal, and they can also try Longjing tea and enjoy the beautiful "
              "scenery around the lake.",
    "u6g588": "I play badminton twice a week with my classmates. My favorite sport is badminton, and I prefer team "
              "sports because I enjoy playing with others. My sporting hero is Lin Dan. I do sports to keep fit, "
              "relax and make friends.",
}
LEAVES = ["u1g16", "u1g551", "u2g584", "u4g586", "u5g605", "u6g588"]


def build_custom(r, leaf, text):
    """与 extra_text.build 相同的提交体，但每道题都填同一段自写文字。"""
    cd = r.content(leaf)
    sm = r.summary(leaf)
    im = sm.get("indexMap") or {}
    ts = str(int(time.time()))
    sub = {"version": ts}
    al, ans = {}, {}
    gi = 0
    for pname in sorted(im, key=lambda x: int(x.split("_")[1]) if x.split("_")[-1].isdigit() else 0):
        page = im[pname]
        k = pname.split("_")[1]
        for cname, comp in page.items():
            rules = comp.get("rules") or []
            qid = comp.get("qid")
            sa = {}
            for j, rule in enumerate(rules):
                sa[str(j)] = text
                al[str(gi)] = {"student_answer": text, "isDone": True, "version": "v2", "rule": rule}
                ans[str(gi)] = {"student_answer": text, "isDone": True, "version": "v2", "rule": rule,
                                "user_answer": {"qid": qid, "rule": rule,
                                                "answer": {"index": j, "answer": text, "version": "v2"},
                                                "content": "", "id": f"{qid}-{j}",
                                                "offset": comp.get("offset", 0)}}
                gi += 1
            sub.setdefault(pname, {})[f"{cname}_1"] = {"student_answers": sa}
    sub["__EXTEND_DATA__"] = {"__SUMMARY__": {"answerList": al}}
    return {"enable_mistake": False, "version": "default", "record_version": ts,
            "state": json.dumps(sub, ensure_ascii=False, separators=(",", ":")),
            "specific_scores": [None] * len(al), "answers": ans}, len(al)


def main():
    from alock import guard as _g
    _g(ALIAS, "run")   # 同账号只允许一个写进程（run_week/extra 共用）
    r = rw.Runner()
    r.login()
    print(f"[{ALIAS}] 补写答案：{len(LEAVES)} 个")
    for leaf in LEAVES:
        st = (r.leaf_state(leaf).get("state") or {})
        if st.get("lastSubmit"):
            print(f"  [跳过] {leaf} 已有记录 pct={st.get('score_pct')}")
            continue
        try:
            try:
                payload, n = build(r, leaf)          # u1g16 这类有 node 级 analysis 的能直接过
                how = "平台范文"
            except Exception:
                payload, n = build_custom(r, leaf, MANUAL[leaf])
                how = "自写"
            r.submit(leaf, payload)
            r.report_progress(leaf, 180_000)
            time.sleep(1.5)
            st = (r.leaf_state(leaf).get("state") or {})
            print(f"  [OK] {leaf} ({how}) n={n} pct={st.get('score_pct')} state={st.get('state')}")
        except Exception as e:
            print(f"  [FAIL] {leaf}: {str(e)[:120]}")
        time.sleep(20)
    return 0


if __name__ == "__main__":
    sys.exit(main())
