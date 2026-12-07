#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dashboard_data.py —— 多账号看板数据采集，输出 dashboard.json（只读）。

用法：
    python dashboard_data.py              # 全部账号
    python dashboard_data.py student   # 只采一个
"""
import json, os, sys, datetime as dt, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

import acc
import run_week as rw

CUR = os.environ.get("UCUR", "")   # 本班 curriculaId：从课程页 URL 里抄，或用环境变量 UCUR
LABEL = {
    "objectivesimple_course": "单选", "objectivesimple_scoop_course": "填空",
    "objectivesone_course": "多选", "objectivesimpleselect_course": "下拉",
    "sequence_course": "排序", "purecontent": "纯内容",
    "rw_vocabulary": "词汇卡", "exit_ticket": "出口问卷",
    "presentation": "口语-presentation", "multimedia_upload": "音视频上传",
    "write_one_course": "写作",
}


def all_aliases():
    base = os.path.join(HERE, "accounts")
    return sorted([n for n in os.listdir(base)
                   if os.path.isdir(os.path.join(base, n))
                   and not n.startswith("_")
                   and n != "example"])      # 模板目录，不是真实账号


def grade(r):
    try:
        r2 = rw.Runner(); r2._login_with_sso()
        tj = r2.s.get(f"{rw.UU}/user/data/getToken", timeout=30).json()
        u = (f"https://u.unipus.cn/user/student/myscore/scoreDetailNewV2"
             f"?school_id=&tch_id=&class_id={rw.CLASS_ID}&cur_id={CUR}")
        resp = r2.s.get(u, headers={"X-Requested-With": "XMLHttpRequest",
                                     "Accept": "application/json, text/plain, */*"}, timeout=40)
        j = resp.json().get("rs") or {}
        out = {"total": j.get("totalGrade"), "dur": None, "course": None,
               "progress": None, "secs": 0, "courseRaw": None}
        for g in j.get("gradeDetail") or []:
            for m in g.get("moduleDetail") or []:
                if m.get("moduleType") == 1:
                    out["dur"] = m.get("moduleGrade")
                    for t in m.get("moduleDetail") or []:
                        out["secs"] = t.get("tutorialDuration", 0)
                elif m.get("moduleType") == 2:
                    out["course"] = m.get("moduleGrade")
                    for t in m.get("moduleDetail") or []:
                        out["progress"] = t.get("learnProgress")
                        out["courseRaw"] = t.get("tutorialGrade")
        return out
    except Exception:
        return {"total": None, "dur": None, "course": None, "progress": None,
                "secs": 0, "courseRaw": None}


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


def collect(alias):
    os.environ["UACC"] = alias
    r = rw.Runner()
    r.login()
    req = [x for x in _load_required_map() if x.get("required")]
    items = []
    for i, x in enumerate(req, 1):
        try:
            st = (r.leaf_state(x["leaf"]).get("state") or {})
        except Exception:
            st = {}
        items.append({
            "leaf": x["leaf"], "name": x.get("name"),
            "kind": LABEL.get(x.get("base") or "", x.get("base") or ""),
            "unit": (x["leaf"].split("g")[0] if "g" in x["leaf"] else ""),
            "avg": st.get("score_avg"), "pct": st.get("score_pct"),
            "last": st.get("lastSubmit"),
        })
        if i % 50 == 0:
            print(f"  [{alias}] ...{i}/{len(req)}", file=sys.stderr, flush=True)
    g = grade(r)
    graded = [x["avg"] for x in items if x["avg"] is not None]
    return {
        "alias": alias,
        "required": len(req),
        "done": sum(1 for x in items if x["last"] or (x["pct"] or 0) >= 1),
        "full": sum(1 for x in items if (x["avg"] or 0) >= 99.5),
        "zero": sum(1 for x in items if x["avg"] == 0),
        "mean": round(sum(graded)/len(graded), 2) if graded else None,
        "grade": g,
        "items": items,
    }


def main():
    want = sys.argv[1:] if len(sys.argv) > 1 else all_aliases()
    accounts = {}
    for a in want:
        print(f"[..] 采集 {a}", file=sys.stderr, flush=True)
        try:
            accounts[a] = collect(a)
        except Exception as e:
            accounts[a] = {"alias": a, "error": str(e)[:160]}
            print(f"[!!] {a} 失败：{str(e)[:120]}", file=sys.stderr, flush=True)
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    data = {"ts": ts, "accounts": accounts}
    with open(os.path.join(HERE, "dashboard.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print(json.dumps({a: {k: accounts[a].get(k) for k in ("done", "full", "zero", "mean")}
                      for a in accounts}, ensure_ascii=False))
    print(json.dumps({a: accounts[a].get("grade", {}).get("total") for a in accounts}, ensure_ascii=False))


if __name__ == "__main__":
    main()