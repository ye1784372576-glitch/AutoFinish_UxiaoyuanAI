#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每周自动轮：跑 run_week.py → 汇总 → 写报告 + 桌面通知。

用法：
  python weekly_job.py            # 正常跑一轮（计划任务用）
  python weekly_job.py --dry      # 不真跑，只用现有状态生成一份报告样例
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
import acc  # 多账号：代码在这，数据在 accounts/<alias>/

ALIAS = acc.take_alias()
ADIR = acc.acc_dir(ALIAS)
PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")
STATE = os.path.join(ADIR, "state_done.json")
LOG = os.path.join(ADIR, "run_week_log.txt")
REPORTS = os.path.join(ADIR, "reports")
TOAST_PS = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$n = $t.GetElementsByTagName("text")
$n.Item(0).AppendChild($t.CreateTextNode($args[0])) | Out-Null
$n.Item(1).AppendChild($t.CreateTextNode($args[1])) | Out-Null
$toast = [Windows.UI.Notifications.ToastNotification]::new($t)
$app = "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show($toast)
"""


def toast(title, body):
    try:
        subprocess.run(["powershell.exe", "-NoProfile", "-Command", TOAST_PS, title, body],
                       capture_output=True, timeout=30)
    except Exception:
        pass


def load_state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {"done": {}, "skip": {}}


CUR = os.environ.get("UCUR", "")   # 本班 curriculaId：从课程页 URL 里抄，或用环境变量 UCUR
FULL_SECS = 86400       # 「教程学习时长」满分线：24 小时


def hms(s):
    s = int(s or 0)
    return f"{s // 3600}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def fetch_grade():
    """只读平台成绩：教程学习时长（秒）/ 时长权重分 / 教程成绩 / 进度 / 总分。

    时长只能由「页面在线」产生，这里只负责读数，不负责刷。
    """
    try:
        import run_week as rw
        r = rw.Runner()
        r._login_with_sso()
        tj = r.s.get(f"{rw.UU}/user/data/getToken", timeout=30).json()
        r.openid, r.jwt = tj["openId"], tj["token"]
        url = (f"https://u.unipus.cn/user/student/myscore/scoreDetailNewV2"
               f"?school_id=&tch_id=&class_id={rw.CLASS_ID}&cur_id={CUR}")
        j = r.s.get(url, headers={"X-Requested-With": "XMLHttpRequest"}, timeout=40).json()
        rs = j.get("rs") or {}
        out = {"total": rs.get("totalGrade"), "secs": None, "dur_grade": None,
               "course_grade": None, "progress": None, "semester": rs.get("semester")}
        for g in rs.get("gradeDetail") or []:
            for m in g.get("moduleDetail") or []:
                if m.get("moduleType") == 1:
                    out["dur_grade"] = m.get("moduleGrade")
                    for t in m.get("moduleDetail") or []:
                        if "tutorialDuration" in t:
                            out["secs"] = t["tutorialDuration"]
                elif m.get("moduleType") == 2:
                    out["course_grade"] = m.get("moduleGrade")
                    for t in m.get("moduleDetail") or []:
                        if t.get("learnProgress") is not None:
                            out["progress"] = t["learnProgress"]
        if out["secs"] is None:
            out["secs"] = 0          # 0 小时时平台不返回 tutorialDuration
        return out
    except Exception as e:
        print("[warn] 读平台成绩失败:", e)
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--count", type=int, default=11)
    args = ap.parse_args()

    started = time.time()
    out = ""
    ok_tasks, fail_tasks = [], []
    ok = fail = dur_min = remain = None

    def run_round():
        p = subprocess.run([PY, "-u", "-X", "utf8", "run_week.py", "--account", ALIAS,
                            "--count", str(args.count)],
                           cwd=HERE, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=7200)
        o = (p.stdout or "") + (p.stderr or "")
        open(LOG, "a", encoding="utf-8").write(o)
        return o

    if args.dry:
        print("dry：不跑任务，只生成报告")
    else:
        out = run_round()
        # 会话过期时自动刷新一次（有账号走账号，有 cURL 就走 cURL），然后重跑一次
        if "提交成功" not in out and ("cookie 已失效" in out or "getToken 302" in out
                                      or "没有可用登录会话" in out):
            print("会话可能过期，尝试 bootstrap 刷新 …")
            try:
                b = subprocess.run([PY, "-u", "-X", "utf8", "bootstrap.py", "--account", ALIAS], cwd=HERE,
                                   capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=300)
                open(LOG, "a", encoding="utf-8").write((b.stdout or "") + (b.stderr or ""))
            except Exception as e:
                print("bootstrap 刷新失败：", e)
            out = run_round()
        m = re.search(r"提交成功：(\d+)\s+失败：(\d+)", out)
        if m:
            ok, fail = int(m.group(1)), int(m.group(2))
        m = re.search(r"本轮累计 duration：([\d.]+) 分钟", out)
        if m:
            dur_min = float(m.group(1))
        m = re.search(r"剩余可自动任务：(\d+)", out)
        if m:
            remain = int(m.group(1))
        fail_tasks = re.findall(r"\[FAIL\] (\S+) (\S+): (.+)", out)

    st = load_state()
    done = st.get("done") or {}
    if not args.dry:
        for leaf, v in done.items():
            if (v.get("ts") or 0) >= int(started) - 5:
                ok_tasks.append((leaf, v.get("name"), v.get("kind"), v.get("score_pct")))
    obj = sum(1 for v in done.values() if v.get("kind") == "objective")
    pure = sum(1 for v in done.values() if v.get("kind") == "pure")
    now = dt.datetime.now()
    title = "U校园自动刷课报告"
    if args.dry:
        headline = "（样例，未真跑）"
    elif ok is None:
        headline = "本轮没跑起来（见日志）"
    else:
        headline = f"成功 {ok} 个 / 失败 {fail} 个"
    grade = fetch_grade()
    dur_txt = "-"
    if grade and grade.get("secs") is not None:
        left = max(0, FULL_SECS - grade["secs"])
        dur_txt = (f"{hms(grade['secs'])} / 24:00:00"
                   f"（权重分 {grade.get('dur_grade')}/30，还差 {left / 3600:.1f} 小时）")
    body = (f"{headline}，累计 {obj + pure} 个（客观 {obj} + 纯内容 {pure}）"
            + (f"；时长 {hms(grade['secs'])}/24h" if grade and grade.get("secs") is not None else ""))

    os.makedirs(REPORTS, exist_ok=True)
    lines = [f"# U校园 · 每周自动轮报告（账号 {ALIAS}）", "",
             f"- 时间：{now:%Y-%m-%d %H:%M}",
             f"- 本轮：{headline}",
             f"- 本轮上报 duration：{dur_min if dur_min is not None else '-'} 分钟"
             f"（平台不按这个记时长，仅参考）",
             f"- 远端累计：{obj + pure} 个（客观满分 {obj} + 纯内容 {pure}）",
             f"- 剩余可自动：{remain if remain is not None else '-'}", ""]
    lines.append("## 平台成绩（实时读取）")
    if grade is None:
        lines.append("- 读取失败（会话可能过期），本次跳过成绩段")
    else:
        lines.append(f"- **教程学习时长**：{dur_txt}")
        lines.append(f"- 教程成绩：进度 {grade.get('progress')}%，"
                     f"权重分 {grade.get('course_grade')}/70")
        lines.append(f"- 总成绩：**{grade.get('total')} / 100**（记分周期 {grade.get('semester')}）")
        if grade.get("secs") is not None:
            left_weeks = max(0, FULL_SECS - grade["secs"]) / 3600 / 1.5
            lines.append(f"- 按 90 分钟/周（Uxiaoyuan_Hang 一/三/五 19:00 各 30 分钟）"
                         f"还需约 {left_weeks:.1f} 周")
    lines.append("")

    if ok_tasks:
        lines.append("## 本轮完成")
        for leaf, name, kind, pct in ok_tasks:
            lines.append(f"- `{leaf}` {name}（{kind}，pct={pct}）")
        lines.append("")
    if fail_tasks:
        lines.append("## 失败")
        for leaf, base, msg in fail_tasks[:20]:
            lines.append(f"- `{leaf}` {base}：{msg.strip()[:120]}")
        lines.append("")
    if not args.dry and ok is None:
        lines.append("## 排错")
        lines.append("日志尾部：")
        lines.append("```")
        lines.extend(out.strip().splitlines()[-15:])
        lines.append("```")
    suffix = "" if ALIAS == "student" else f"_{ALIAS}"
    lines.append(f"下次运行：每周一 {'20:00' if not suffix else '20:10'} 刷课（Uxiaoyuan_Weekly{suffix}）；"
                 f"每周一/三/五 {'19:00' if not suffix else '19:10'} 挂时长 30 分钟（Uxiaoyuan_Hang{suffix}）")
    report = "\n".join(lines) + "\n"
    rp = os.path.join(REPORTS, f"round-{now:%Y%m%d}.md")
    open(rp, "w", encoding="utf-8").write(report)
    open(os.path.join(ADIR, "LATEST_REPORT.md"), "w", encoding="utf-8").write(report)
    print(report)

    if not args.dry:
        with open(os.path.join(ADIR, "rounds.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"date": f"{now:%Y-%m-%d %H:%M}", "ok": ok, "fail": fail,
                                "duration_min": dur_min, "done_total": obj + pure,
                                "remain": remain,
                                "study_secs": (grade or {}).get("secs"),
                                "total_grade": (grade or {}).get("total")},
                               ensure_ascii=False) + "\n")
    toast(title, body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
