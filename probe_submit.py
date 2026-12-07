#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在指定 leaf 上试不同答案编码（仅用于已经被记 0 分/已废弃的 leaf 反推格式）。"""
import json
import sys
import time

from run_week import Runner


def enc(answers, mode):
    if mode == "join":
        return ",".join(answers)
    if mode == "plain":
        return "".join(answers)
    if mode == "space":
        return " ".join(answers)
    if mode == "array":
        return list(answers)
    if mode == "semi":
        return ";".join(answers)
    raise SystemExit("unknown mode")


def main():
    leaf = sys.argv[1]
    modes = sys.argv[2].split(",")
    r = Runner()
    r.login()
    cd = r.content(leaf)
    body = cd[list(cd.keys())[0]]
    qs = body.get("questions") or []
    sm = r.summary(leaf)
    im = sm.get("indexMap") or {}
    comps = []
    for pname, page in im.items():
        for cname, comp in page.items():
            comps.append((pname, cname, comp.get("qid"), comp.get("rules") or []))
    raw = [q.get("answers") or ([q["answer"]] if q.get("answer") else []) for q in qs]
    print("raw answers:", json.dumps(raw, ensure_ascii=False))
    print("rules:", json.dumps([c[3] for c in comps], ensure_ascii=False))

    for mode in modes:
        ts = str(int(time.time()))
        sub = {"version": ts}
        al, ans = {}, {}
        gi = 0
        for pname, cname, qid, rules in comps:
            sa = {}
            for j in range(len(rules)):
                if gi >= len(raw):
                    break
                a = enc(raw[gi], mode) if isinstance(raw[gi], list) else raw[gi]
                sa[str(j)] = a
                al[str(gi)] = {"student_answer": a, "isDone": True, "version": "v2", "rule": rules[j]}
                ans[str(gi)] = {"student_answer": a, "isDone": True, "version": "v2", "rule": rules[j],
                                "user_answer": {"qid": qid, "rule": rules[j],
                                                "answer": {"index": j, "answer": a, "version": "v2"},
                                                "content": "", "id": f"{qid}-{j}", "offset": 0}}
                gi += 1
            sub.setdefault(pname, {})[f"{cname}_1"] = {"student_answers": sa}
            if gi >= len(raw):
                break
        sub["__EXTEND_DATA__"] = {"__SUMMARY__": {"answerList": al}}
        payload = {"enable_mistake": False, "version": "default", "record_version": ts,
                   "state": json.dumps(sub, ensure_ascii=False, separators=(",", ":")),
                   "specific_scores": [None] * len(raw), "answers": ans}
        try:
            j = r.submit(leaf, payload)
            print(f"mode={mode}: submit OK code={j.get('code')}")
        except Exception as e:
            print(f"mode={mode}: submit ERR {e}")
            continue
        time.sleep(2)
        st = (r.leaf_state(leaf).get("state") or {})
        print(f"   -> score={st.get('score')} pct={st.get('score_pct')} lastSubmit={st.get('lastSubmit')}")
        time.sleep(2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
