#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dashboard.py —— U校园账号看板：点一下就刷新，抓平台真实数据（学习时长 / 教程成绩 / 进度 / 总分）。

用法：.venv\\Scripts\\python.exe -u -X utf8 dashboard.py [--port 8777]
打开 http://127.0.0.1:8777/ （本机；同一局域网用本机 IP）

数据来源：fetch_account.py 子进程按账号抓取（SSO 优先，被 1506 挡时退回浏览器会话）。
每次刷新约 20–60 秒/账号，结果缓存；页面每 60 秒自动重载，也可点「立即刷新」。
"""
import argparse
import datetime as dt
import html
import json
import os
import subprocess
CREATE_NO_WINDOW = 0x08000000
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
PY = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")   # pythonw：抓取子进程不弹控制台窗口
if not os.path.exists(PY):
    PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")
FETCH = os.path.join(HERE, "fetch_account.py")
CACHE = os.path.join(HERE, "accounts", "_dashboard.json")

NAME_MAP = {}   # 别名 -> 显示名，需要中文名自己在这里加


def _aliases():
    """扫 accounts/ 下带配置文件的目录 —— 新加的号自动进看板，不用改代码。"""
    base = os.path.join(HERE, "accounts")
    out = []
    try:
        for d in os.listdir(base):
            if d == "example":          # 模板目录，不是真实账号
                continue
            if os.path.exists(os.path.join(base, d, "配置我运行我.py")):
                out.append(d)
    except OSError:
        pass
    out.sort(key=lambda a: (a != "student", a))   # 默认账号排最前
    return out


ACCOUNTS = [(a, NAME_MAP.get(a, a)) for a in _aliases()]

STATE = {"data": {}, "updated": 0, "running": False, "log": []}


def procs():
    """正在跑的进程 → 每个账号在做什么。"""
    out = {}
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                            "ForEach-Object { $_.CommandLine }"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60).stdout or ""
    except Exception:
        return out
    for line in p.splitlines():
        for alias, _ in ACCOUNTS:
            if f"--account {alias}" in line:
                if "hang_time" in line:
                    out[alias] = "挂时长"
                elif "run_week" in line:
                    out.setdefault(alias, "刷题")
    return out


def fetch_all():
    STATE["running"] = True
    busy = procs()
    data = {}
    for alias, name in ACCOUNTS:
        t0 = time.time()
        try:
            p = subprocess.run([PY, "-u", "-X", "utf8", FETCH],
                               env=dict(os.environ, UACC=alias),
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=180,
                               creationflags=CREATE_NO_WINDOW)
            line = [x for x in (p.stdout or "").splitlines() if x.strip().startswith("{")]
            rec = json.loads(line[-1]) if line else {"ok": False, "error": "无输出"}
        except Exception as e:
            rec = {"ok": False, "error": str(e)[:120]}
        rec["name"] = name
        rec["took"] = round(time.time() - t0, 1)
        rec["doing"] = busy.get(alias, "")
        data[alias] = rec
        STATE["log"].append(f"{time.strftime('%H:%M:%S')} {alias} {'ok' if rec.get('ok') else 'fail'}")
        STATE["log"][:] = STATE["log"][-40:]
    STATE["data"] = data
    STATE["updated"] = time.time()
    STATE["running"] = False
    try:
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump({"updated": STATE["updated"], "data": data}, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def load_cache():
    try:
        with open(CACHE, encoding="utf-8") as f:
            c = json.load(f)
        STATE["data"] = c.get("data") or {}
        STATE["updated"] = c.get("updated") or 0
    except Exception:
        pass


def samples(alias):
    path = os.path.join(HERE, "accounts", alias, "dur_samples.jsonl")
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except Exception:
                    pass
    except Exception:
        pass
    return out


COURSE_W1 = dt.date(2026, 9, 14)    # 2026-2027 秋季学期 第 1 周的周一（用户口径：10-19 那周 = 第 06 周）
WEEKS = 24                          # 记分周期到 2027-02-28，约第 24 周


def course_week(d):
    """日期 → 课程第几周（1 起；<1 表示开课前，>14 超出课程）。"""
    return (d - COURSE_W1).days // 7 + 1


def week_range(n):
    a = COURSE_W1 + dt.timedelta(days=(n - 1) * 7)
    b = a + dt.timedelta(days=6)
    return a, b


def weekly(alias):
    """按课程周汇总时长增量。

    起算点优先用 week_seed.json 的「最早已知读数」（平台无历史查询），
    没有 seed 时退回该周第一个采样。返回 {周号: {"first","last","n"}}。
    """
    seed = {}
    try:
        with open(os.path.join(HERE, "accounts", alias, "week_seed.json"), encoding="utf-8") as f:
            seed = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    except Exception:
        pass
    rows = {}
    for r in samples(alias):
        ts, secs = r.get("ts") or 0, r.get("secs") or 0
        try:
            wk = course_week(dt.datetime.fromtimestamp(ts).date())
        except Exception:
            continue
        if wk not in rows:
            rows[wk] = {"first": secs, "last": secs, "n": 1}
        else:
            rows[wk]["last"] = secs
            rows[wk]["n"] += 1
    for wk, r in rows.items():
        base = seed.get(f"W{wk}")
        if base is not None:
            r["first"] = min(r["first"], base)
    for k, v in seed.items():
        if k.startswith("W") and k[1:].isdigit():
            n = int(k[1:])
            rows.setdefault(n, {"first": v, "last": v, "n": 0})
    return rows


def _gap24(secs, dur_grade=None):
    """离 24 小时满分线还差多少。

    以**平台给的时长分**为准：平台对 23:57:58 这种差几十秒的号已按满额结算
    （30.0），此时再显示「0.0h」会让人以为没满，和旁边的 30.0 自相矛盾。
    """
    try:
        left = 86400 - int(secs or 0)
    except Exception:
        return "-"
    try:
        dg = float(dur_grade) if dur_grade is not None else None
    except Exception:
        dg = None
    if left <= 0 or (dg is not None and dg >= 30):
        return "满"
    if left < 600:
        return f"差{int(round(left / 60))}分"
    return f"{left / 3600:.1f}h"


def hms(s):
    try:
        s = int(s or 0)
    except Exception:
        return "-"
    return f"{s // 3600}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def page():
    # 「当前动作」按打开页面这一刻的进程算，而不是沿用上次抓取时的快照
    # （之前一个刚起的挂机会在页面上显示「空闲」最多十分钟）
    live = procs()
    rows = []
    for alias, name in ACCOUNTS:
        d = STATE["data"].get(alias) or {}
        if d.get("ok"):
            dur = hms(d.get("secs"))
            dg = d.get("dur_grade")
            cg = d.get("course_grade")
            pr = d.get("progress")
            rows.append(
                f"<tr><td class='n'>{html.escape(name)}<span class='a'>{alias}</span></td>"
                f"<td class='big'>{dur}</td>"
                f"<td>{_gap24(d.get('secs'), d.get('dur_grade'))}</td>"
                f"<td>{dg if dg is not None else '-'}</td>"
                f"<td>{cg if cg is not None else '-'}</td>"
                f"<td>{pr if pr is not None else '-'}%</td>"
                f"<td class='big'>{d.get('total') if d.get('total') is not None else '-'}</td>"
                f"<td>{d.get('done_local', '-')}</td>"
                f"<td>{html.escape(live.get(alias) or d.get('doing') or '空闲')}</td></tr>")
        else:
            rows.append(
                f"<tr><td class='n'>{html.escape(name)}<span class='a'>{alias}</span></td>"
                f"<td colspan='8' class='err'>{html.escape((d.get('error') or '尚未抓取')[:120])}</td></tr>")
    upd = dt.datetime.fromtimestamp(STATE["updated"]).strftime("%H:%M:%S") if STATE["updated"] else "—"
    age_min = int((time.time() - STATE["updated"]) / 60) if STATE["updated"] else -1
    age_txt = "" if age_min < 0 else (f"（{age_min} 分钟前，超 10 分钟自动重抓）" if age_min >= 10 else f"（{age_min} 分钟前）")
    busy = "同步中…（4-6 个号逐个登录，约 1–3 分钟，完成后本页自动刷新）" if STATE["running"] else "就绪"
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>U校园看板</title>
<meta http-equiv="refresh" content="60">
<style>
body{{background:#111418;color:#e6e8ea;font:14px/1.5 -apple-system,'Segoe UI',sans-serif;margin:0;padding:28px}}
h1{{font-size:18px;margin:0 0 4px}}
.sub{{color:#8b93a1;font-size:12px;margin-bottom:18px}}
table{{width:100%;border-collapse:collapse;background:#171b21;border-radius:10px;overflow:hidden}}
th,td{{padding:11px 12px;text-align:left;border-bottom:1px solid #232a33}}
th{{color:#8b93a1;font-weight:500;font-size:12px;background:#1b2027}}
tr:last-child td{{border-bottom:none}}
.big{{font-variant-numeric:tabular-nums;font-weight:600;color:#7ee787}}
.n{{font-weight:600;color:#fff}}
.a{{display:block;color:#5b6472;font-weight:400;font-size:11px}}
.err{{color:#ff7b72}}
button{{background:#1f6feb;color:#fff;border:0;border-radius:8px;padding:9px 16px;font-size:13px;cursor:pointer}}
button:disabled{{background:#30363d;color:#8b93a1;cursor:default}}
.bar{{display:flex;gap:14px;align-items:center;margin-bottom:16px}}
</style></head><body>
<h1>U校园 · 账号看板</h1>
<div class="sub">数据来自平台实时接口 · 上次同步 {upd}{age_txt} · 状态 {busy} · 页面每 60 秒自动重载</div>
<div class="sub" style="margin-top:-10px">总分 = 学习时长(30) + 教程成绩(70)。手机 App 的综合成绩页在「完成全部考核分项」前会显示「尚未完成」，那是 App 的展示条件，后端总分照常计算。</div>
<div class="bar"><form method="get" action="/refresh"><button type="submit">立即刷新</button></form>
<a href="/weekly" style="color:#7ee787;text-decoration:none">📅 每周明细 →</a>
<span class="sub" style="margin:0">刷新约需 1–3 分钟（4 个账号逐个登录抓取）</span></div>
<table><thead><tr>
<th>账号</th><th>学习时长</th><th title="离 24 小时满分线还差多少（以平台给的时长分为准）">距24h</th><th>时长分/30</th><th>教程成绩/70</th><th title="平台返回的 learnProgress（教程学习进度%），不是「已交数/259」">必修进度</th><th>总分</th><th title="本地断点里记的题目数，只含脚本轮次，不含补题批次">已存题数</th><th>当前</th>
</tr></thead><tbody>{''.join(rows)}</tbody></table>
</body></html>"""


def weekly_page():
    data = {a: weekly(a) for a, _ in ACCOUNTS}
    cur = course_week(dt.date.today())
    head = "".join(f"<th>{html.escape(n)}<span class='a'>{a}</span></th>" for a, n in ACCOUNTS)

    # 第 1–5 周：人工补录（平台无历史查询；用户口述：默认账号第 5 周开始，前四周 0）
    hist = {}
    for alias, _ in ACCOUNTS:
        try:
            with open(os.path.join(HERE, "accounts", alias, "week_history.json"), encoding="utf-8") as f:
                hist[alias] = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
        except Exception:
            hist[alias] = {}

    body = []
    for n in range(1, WEEKS + 1):
        a, b = week_range(n)
        label = f"第 {n:02d} 周<span class='a'>{a:%m-%d} ~ {b:%m-%d}</span>"
        if n == cur:
            label += "<span class='now'>本周</span>"
        cells = []
        for alias, _ in ACCOUNTS:
            hv = hist.get(alias, {}).get(f"W{n}")
            if hv is not None:
                v = hv / 60
                cls = "ok" if v >= 90 else "dim"
                mark = " ✔" if v >= 90 else ""
                cells.append(f"<td class='{cls}'>{v:.0f} 分钟{mark}</td>")
                continue
            r = data[alias].get(n)
            if not r or r.get("n", 0) == 0:
                cells.append("<td class='dim'>—</td>")
            else:
                gain = max(0, r["last"] - r["first"]) / 60
                mark = " ✔" if gain >= 90 else ""
                cls = "ok" if gain >= 90 else "warn"
                cells.append(f"<td class='{cls}'>{gain:.0f} 分钟{mark}</td>")
        body.append(f"<tr{' class=cur' if n == cur else ''}><td class='n'>{label}</td>{''.join(cells)}</tr>")

    tot = []
    for alias, _ in ACCOUNTS:
        d = STATE["data"].get(alias) or {}
        tot.append(f"<td class='dim'>{hms(d.get('secs'))}</td>" if d.get("ok") else "<td class='dim'>—</td>")
    body.append(f"<tr><td class='n'>累计（平台当前）</td>{''.join(tot)}</tr>")

    upd = dt.datetime.fromtimestamp(STATE["updated"]).strftime("%m-%d %H:%M") if STATE["updated"] else "—"
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>U校园 · 每周明细</title>
<meta http-equiv="refresh" content="120">
<style>
body{{background:#111418;color:#e6e8ea;font:14px/1.5 -apple-system,'Segoe UI',sans-serif;margin:0;padding:28px}}
h1{{font-size:18px;margin:0 0 4px}} .sub{{color:#8b93a1;font-size:12px;margin-bottom:16px}}
table{{width:100%;border-collapse:collapse;background:#171b21;border-radius:10px;overflow:hidden}}
th,td{{padding:10px 12px;text-align:left;border-bottom:1px solid #232a33}}
th{{color:#8b93a1;font-weight:500;font-size:12px;background:#1b2027}}
tr.cur td{{background:#16202b}}
.n{{font-weight:600;color:#fff}} .a{{display:block;color:#5b6472;font-weight:400;font-size:11px}}
.ok{{color:#7ee787;font-weight:600}} .warn{{color:#e3b341}} .dim{{color:#5b6472}}
.now{{color:#58a6ff;font-size:11px;margin-left:6px}} a{{color:#58a6ff;text-decoration:none}}
</style></head><body>
<h1>U校园 · 每周明细</h1>
<div class="sub">按 2026-2027 秋季学期周（第 1 周 = 09-14 起）· 数字=该周新增学习时长（分钟）· **仅供参考，不构成要求**（真正的结算口径是累计 24 小时） · 上次同步 {upd}</div>
<div class="sub"><a href="/">← 回总览</a> &nbsp;|&nbsp; 灰色「—」= 该周没有记录 · 第 1–5 周为补录（默认账号第 5 周开始，前四周 0；第 5 周 = 1:48:50 来自 10-24 实测累计）</div>
<table><thead><tr><th>周</th>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>
</body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/data.json":
            body = json.dumps({"updated": STATE["updated"], "running": STATE["running"],
                               "data": STATE["data"]}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/weekly":
            if (time.time() - STATE["updated"]) > 600 and not STATE["running"]:
                threading.Thread(target=fetch_all, daemon=True).start()
            body = weekly_page().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path in ("/refresh", "/"):
            stale = (time.time() - STATE["updated"]) > 600
            if (u.path == "/refresh" or stale) and not STATE["running"]:
                threading.Thread(target=fetch_all, daemon=True).start()
            body = page().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8777)
    ap.add_argument("--no-warm", action="store_true", help="启动时不立刻抓一次")
    args = ap.parse_args()

    load_cache()
    if not args.no_warm:
        threading.Thread(target=fetch_all, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), H)
    print(f"看板已启动： http://127.0.0.1:{args.port}/  （Ctrl+C 停止）", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
