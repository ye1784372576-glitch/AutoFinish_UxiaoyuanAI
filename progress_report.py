#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""progress_report.py —— 只读对账：必修完成度（按题型）+ 平台成绩 + 学习时长。

用法：set UACC=student && python progress_report.py
输出：accounts/<alias>/reports/progress_<date>.md 并打印摘要
"""
import collections
import datetime as dt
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

CUR = os.environ.get("UCUR", "")   # 本班 curriculaId：从课程页 URL 里抄，或用环境变量 UCUR
LABEL = {
    "objectivesimple_course": "单选", "objectivesimple_scoop_course": "填空",
    "objectivesone_course": "多选", "objectivesimpleselect_course": "下拉",
    "sequence_course": "排序", "purecontent": "纯内容",
    "rw_vocabulary": "词汇卡", "exit_ticket": "出口问卷",
    "presentation": "口语-presentation", "multimedia_upload": "音视频上传",
    "write_one_course": "写作",
}


def grade():
    """成绩/时长用「新建 SSO 会话」读——走 judge_curl.txt 的会话读这个接口会被重定向。"""
    for attempt in range(3):
        try:
            r2 = rw.Runner()
            r2._login_with_sso()
            tj = r2.s.get(f"{rw.UU}/user/data/getToken", timeout=30).json()
            r2.openid, r2.jwt = tj["openId"], tj["token"]
            u = (f"https://u.unipus.cn/user/student/myscore/scoreDetailNewV2"
                 f"?school_id=&tch_id=&class_id={rw.CLASS_ID}&cur_id={CUR}")
            resp = r2.s.get(u, headers={"X-Requested-With": "XMLHttpRequest",
                                        "Accept": "application/json, text/plain, */*"}, timeout=40)
            j = resp.json()["rs"]
            out = {"total": j.get("totalGrade"), "secs": 0, "dur": None, "course": None, "progress": None}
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
            return out
        except Exception as e:
            print(f"[warn] 读成绩失败({attempt+1}/3)：{str(e)[:70]}")
            time.sleep(3)
    return {"total": None, "secs": 0, "dur": None, "course": None, "progress": None}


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
            "  （需要账号已配置好并能在 accounts/<alias>/ 里登录）\n"
        )
        sys.exit(2)
    return json.load(open(path, encoding="utf-8"))


def main():
    req = [x for x in _load_required_map() if x.get("required")]
    r = rw.Runner()
    r.login()
    done = collections.Counter()
    left = collections.Counter()
    for i, x in enumerate(req, 1):
        st = (r.leaf_state(x["leaf"]).get("state") or {})
        ok = bool(st.get("lastSubmit")) or (st.get("score_pct") or 0) >= 1
        key = x.get("base") or ""
        key = "magic_复合题" if key.startswith("magic_") else LABEL.get(key, key)
        (done if ok else left)[key] += 1
        if i % 50 == 0:
            print(f"  ...{i}/{len(req)}", flush=True)
    g = grade()
    total_done = sum(done.values())
    lines = [f"# 必修对账（{ALIAS}）{dt.datetime.now():%Y-%m-%d %H:%M}", "",
             f"- 必修完成：**{total_done}/{len(req)}**",
             f"- 学习时长：{g['secs']} 秒（权重分 {g['dur']}/30）",
             f"- 教程成绩：{g['course']}/70（进度 {g['progress']}%）",
             f"- 总分：{g['total']}/100", "", "## 已完成", ""]
    lines += [f"- {k}: {v}" for k, v in done.most_common()]
    lines += ["", "## 未完成", ""]
    lines += [f"- {k}: {v}" for k, v in left.most_common()] or ["（无）"]
    md = "\n".join(lines)
    os.makedirs(os.path.join(ADIR, "reports"), exist_ok=True)
    fn = os.path.join(ADIR, "reports", f"progress_{dt.date.today():%Y%m%d}.md")
    open(fn, "w", encoding="utf-8").write(md)
    print(md)
    print(f"\n写到 {fn}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
