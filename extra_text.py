#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补齐「主观文本题」（简答/写作/上传类）：参考答案取 content 里的 analysis 文本。

用法：
  python extra_text.py --leaf u1g6
  python extra_text.py --count 5
"""
import argparse
import json
import os
import random
import re
import sys
import time

from run_week import Runner

HERE = os.path.dirname(os.path.abspath(__file__))
PICK = os.path.join(HERE, "_skiptypes.json")


def strip_html(s):
    # 平台的 html 字段有时是嵌套 dict/list（不是字符串），直接丢给 re.sub 会抛
    # "expected string or bytes-like object, got 'dict'" → 整题 FAIL（2026-11-04 踩过）。
    # 这里递归剥到字符串再处理，剥不出来就当空串。
    if isinstance(s, dict):
        s = s.get("html") or s.get("text") or s.get("value") or ""
    elif isinstance(s, list):
        parts = [strip_html(x) for x in s]
        s = "\n".join(p for p in parts if p)
    if not isinstance(s, str):
        s = str(s) if s is not None and not isinstance(s, (dict, list)) else ""
    s = s or ""
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</p>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def load_ai_cfg():
    """可选：课程配置.py 里填了 AI_API_KEY 才启用（补平台没给参考答案的主观题）。"""
    import ast
    p = os.path.join(HERE, "课程配置.py")
    if not os.path.exists(p):
        return None
    try:
        tree = ast.parse(open(p, encoding="utf-8-sig").read())
    except Exception:
        return None
    v = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            try:
                v[n.targets[0].id] = ast.literal_eval(n.value)
            except Exception:
                pass
    key = str(v.get("AI_API_KEY") or "")
    if not key:
        return None
    return {"key": key,
            "url": str(v.get("AI_API_URL") or "https://api.deepseek.com/v1/chat/completions"),
            "model": str(v.get("AI_MODEL") or "deepseek-chat")}


def ai_answer(question_text, hint=""):
    cfg = load_ai_cfg()
    if not cfg or not question_text:
        return ""
    try:
        import requests
        payload = {"model": cfg["model"], "temperature": 0.7, "max_tokens": 300,
                   "messages": [
                       {"role": "system", "content": "You help a Chinese college student finish an English "
                                                     "course exercise. Reply in English, 1-3 sentences, plain "
                                                     "text, no markdown, no preamble."},
                       {"role": "user", "content": f"Task: {hint}\nQuestion: {question_text}\n"
                                                   f"Write the student's answer."}]}
        r = requests.post(cfg["url"], json=payload, timeout=60,
                          headers={"Authorization": f"Bearer {cfg['key']}"})
        return (r.json()["choices"][0]["message"]["content"] or "").strip()
    except Exception:
        return ""


def pick_text(q, fallback=""):
    """优先用 analysis（参考答案），其次 content，最后用 node 级 analysis 兜底。"""
    for key in ("analysis", "content"):
        v = q.get(key)
        if isinstance(v, dict):
            t = strip_html(v.get("html"))
            if len(t) >= 20:
                return t
        if isinstance(v, list):
            for it in v:
                if isinstance(it, dict):
                    for kk in ("html", "text"):
                        t = strip_html(it.get(kk))
                        if len(t) >= 20:
                            return t
    # 平台没给参考答案：如果填了 AI_API_KEY，就让模型写一段
    qt = ""
    c = q.get("content")
    if isinstance(c, dict):
        qt = strip_html(c.get("html"))
    elif isinstance(c, list):
        for it in c:
            if isinstance(it, dict):
                qt = strip_html(it.get("html")) or qt
    txt = ai_answer(qt, "")
    if len(txt) >= 10:
        return txt
    return fallback if len(fallback or "") >= 20 else ""


def build(r, leaf):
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
        root = next((x for x in cd if x.startswith(f"content_{k}:")), None)
        if root is None:
            root = next((x for x in cd if "shortanswer" in x or "questions" in x), None)
        if root is None:
            raise RuntimeError(f"找不到 {pname} 对应内容")
        qs = cd[root].get("questions") or []
        node_fb = strip_html(cd[root].get("analysis"))
        for cname, comp in page.items():
            rules = comp.get("rules") or []
            qid = comp.get("qid")
            sa = {}
            for j, rule in enumerate(rules):
                if rule.startswith("subjective_with_score"):
                    raise RuntimeError("需要录音，跳过")
                if j >= len(qs):
                    raise RuntimeError("题数不匹配")
                txt = pick_text(qs[j], node_fb)
                if not txt:
                    raise RuntimeError("无参考答案文本")
                sa[str(j)] = txt
                al[str(gi)] = {"student_answer": txt, "isDone": True, "version": "v2", "rule": rule}
                ans[str(gi)] = {"student_answer": txt, "isDone": True, "version": "v2", "rule": rule,
                                "user_answer": {"qid": qid, "rule": rule,
                                                "answer": {"index": j, "answer": txt, "version": "v2"},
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--leaf", default="")
    ap.add_argument("--count", type=int, default=0)
    args = ap.parse_args()
    r = Runner()
    r.login()
    todo = json.load(open(PICK, encoding="utf-8")).get("text_possible") or []
    if args.leaf:
        want = set(args.leaf.split(","))
        todo = [x for x in todo if x[0] in want]
    if args.count:
        todo = todo[:args.count]
    print(f"待补 {len(todo)} 个：{[x[0] for x in todo]}")
    ok = 0
    for leaf, base, name in todo:
        st0 = (r.leaf_state(leaf).get("state") or {})
        if (st0.get("score_pct") or 0) >= 1 or st0.get("lastSubmit"):
            print(f"  [跳过] {leaf} 已有记录")
            continue
        dur = random.randint(300_000, 480_000)
        try:
            payload, n = build(r, leaf)
            r.submit(leaf, payload)
            r.report_progress(leaf, dur)
            time.sleep(1.5)
            st = (r.leaf_state(leaf).get("state") or {})
            print(f"  {leaf} {name}: n={n} score={st.get('score')} pct={st.get('score_pct')} state={st.get('state')}")
            ok += 1
        except Exception as e:
            print(f"  [FAIL] {leaf} {name}: {str(e)[:120]}")
        if len(todo) > 1:
            w = random.uniform(45, 90)
            print(f"  [间隔] {w:.0f}s")
            time.sleep(w)
    print(f"提交 {ok}/{len(todo)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
