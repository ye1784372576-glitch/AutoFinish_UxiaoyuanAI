#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hang_time.py —— 用无头 Edge 挂课程页，累计平台「教程学习时长」（唯一有效的时长来源）。

用法：
  .venv\\Scripts\\python.exe -u -X utf8 hang_time.py --minutes 30
  .venv\\Scripts\\python.exe -u -X utf8 hang_time.py --minutes 30 --reload 20 --dry-run

流程：SSO 登录刷新 cookie → 写 _cookies.json（含续学 URL）→ 调 node _hb_hang.mjs 挂机
      → 前后各读一次成绩接口，算出本次实际入账秒数，写 hang_log.jsonl + reports/
"""
import argparse
import json
import os
import subprocess

CREATE_NO_WINDOW = 0x08000000  # Windows：子进程不分配控制台，避免弹 Windows Terminal 窗口
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

import acc
ALIAS = acc.take_alias()
from alock import guard as _acct_guard  # noqa: E402
ADIR = acc.acc_dir(ALIAS)

import run_week as rw

CUR = "000000"          # 本班 curriculaId（classId=0000000）
COOKIES = os.path.join(ADIR, "_cookies.json")
LOG = os.path.join(ADIR, "hang_log.jsonl")
SYNC_SCRIPT = os.path.join(HERE, "_hb_hang.mjs")
CHR_NL = chr(10)


def login_and_dump():
    """登录并导出挂机用的 cookie + 挂机页。

    优先 SSO；SSO 被 1506 挡住时退回浏览器会话（cookie_curl.txt 是 u.unipus.cn 会话，
    挂机必须用它——getToken 要这个域的登录态；judge_curl.txt 是 ucontent 会话，只能刷题）。
    """
    def warm(r):
        r.s.get(f"{rw.UC}/courses/{rw.COURSE}/menus", timeout=40)
        r.s.get(f"{rw.UC}/_pc_default/pc.html", params={"cid": rw.CLASS_ID}, timeout=40)

    r = rw.Runner()
    try:
        r._login_with_sso()
        tj = r.s.get(f"{rw.UU}/user/data/getToken", timeout=30).json()
        r.openid, r.jwt = tj["openId"], tj["token"]
    except Exception as e:
        if "1506" not in str(e) and "验证码" not in str(e):
            raise
        print("[warn] SSO 需要验证码，改用浏览器会话")
        last = None
        for mode in ("curl", "real_curl"):
            if mode == "curl" and not os.path.exists(rw.CURL):
                continue
            if mode == "real_curl" and not os.path.exists(rw.CURL2):
                continue
            rr = rw.Runner()          # 每次用全新会话，避免 1506 那次的 cookie 污染
            try:
                if mode == "curl":
                    rr._login_with_curl()
                else:
                    rr._login_with_real_curl()
                if not rr.jwt or not rr.openid:      # getToken 只调一次，避免二次请求被 302
                    tj = rr.s.get(f"{rw.UU}/user/data/getToken", timeout=30).json()
                    rr.openid, rr.jwt = tj["openId"], tj["token"]
                r = rr
                print(f"   用 {mode} 会话登录成功 openid={rr.openid[:8]}…")
                break
            except Exception as ee:
                last = ee
                print(f"   {mode} 不可用：{str(ee)[:80]}")
        else:
            raise last or RuntimeError("没有可用会话")

    warm(r)
    csrf = r.s.cookies.get("csrftoken", "", domain="ucontent.unipus.cn") or ""
    r.H = {"X-CSRFTOKEN": csrf, "X-ANNOTATOR-AUTH-TOKEN": r.jwt,
           "uni-client-ver": "12040", "appid": "5",
           "Accept": "application/json, text/plain, */*",
           "Referer": f"{rw.UC}/_pc_default/pc.html?cid={rw.CLASS_ID}"}
    # 把两个 cURL 文件里的 cookie 合并：u.unipus（挂机/令牌）+ ucontent（页面会话）缺一不可，
    # 只有 ucontent 会页面起不来、只有 u.unipus 会页面拿不到内容 —— 都会让 ws 连不上。
    import re as _re
    jar = {c.name: c.value for c in r.s.cookies}
    for f in (rw.CURL, rw.CURL2):
        try:
            t = open(f, encoding="utf-8", errors="replace").read()
            m = _re.search(r"-b\s+'([^']+)'", t)
            if m:
                for part in m.group(1).split(";"):
                    if "=" in part:
                        k, v = part.split("=", 1)
                        k, v = k.strip(), v.strip().strip('"')
                        if k and v and k not in jar:
                            jar[k] = v
                            r.s.cookies.set(k, v, domain=".unipus.cn", path="/")
        except Exception:
            pass
    cookies = [{"name": k, "value": v, "domain": ".unipus.cn", "path": "/"}
               for k, v in jar.items()]
    # 平台给的「续学页」优先：新号挂在后面的单元时平台可能不计时（2026-11-02 实测）。
    # 老号 continue_study 本来也指向已完成的 task 页，用它对四号同样无副作用。
    land = ""
    try:
        rp = r.s.get(f"{rw.UC}/course/api/continue_study/{rw.COURSE}/{r.openid}/",
                     params={"classId": rw.CLASS_ID, "jwt": r.jwt}, timeout=40)
        import re
        m = re.search(r'"url"\s*:\s*"([^"]+)"', rp.text)
        if m:
            u = m.group(1)
            land = u if u.startswith("http") else f"https://ucontent.unipus.cn{u}"
            print("平台续学页：", land)
    except Exception as e:
        print("[warn] continue_study:", e)
    if not land:
        land = pick_hang_url(r)
    if land:
        print("挂机页：", land)
    out = {"openid": r.openid, "cookies": cookies, "land": land,
           "pc": f"{rw.UC}/_pc_default/pc.html?cid={rw.CLASS_ID}"}
    with open(COOKIES, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


def pick_hang_url(r):
    """挑一个 tab_type=task 的任务页当挂机页。

    实测（2026-10-24）：纯内容 video 页（u1g38）挂 6 分钟不记时长；
    task 页（u7g593 Present ideas）挂 3 分钟记 183 秒 ⇒ 必须挂 task 页。
    优先选已完成的 leaf（不会触发任何提交）。
    """
    try:
        cat = r.catalog()
        done = set()
        try:
            done = set(json.load(open(os.path.join(ADIR, "state_done.json"),
                                      encoding="utf-8")).get("done") or {})
        except Exception:
            pass
        cands = []

        def walk(n, chain):
            u = n.get("url")
            ch = chain + ([u] if u else [])
            if n.get("role") == "group" and u and n.get("tab_type") == "task":
                cands.append((u, ch))
            for c in n.get("children") or []:
                walk(c, ch)

        for top in (cat.get("rt") or {}).get("toc") or []:
            walk(top, [])
        if not cands:
            return ""
        pref = [c for c in cands if c[0] in done] or cands
        leaf, chain = pref[len(pref) // 2]
        return (f"{rw.UC}/_pc_default/pc.html?cid={rw.CLASS_ID}"
                f"#/{rw.COURSE}/courseware/" + "/".join(chain))
    except Exception as e:
        print("[warn] 选挂机页失败:", e)
        return ""


NET_RETRY_MIN = 360      # 断网后原地等待恢复的上限（分钟），超时才放弃本轮


def _is_net_err(e):
    """判断是不是「网络不通」这类可等待恢复的错误（断网/ DNS 挂 / 代理挂）。"""
    s = f"{type(e).__name__}: {e}".lower()
    keys = ("connectionerror", "maxretryerror", "nameresolution", "getaddrinfo",
            "failed to resolve", "proxyerror", "connecttimeout", "readtimeout",
            "timed out", "timeout", "gaierror", "connection aborted",
            "connection reset", "remotedisconnected", "sslerror", "eof occurred")
    return any(k in s for k in keys)


def retry_net(label, fn, total_min=None):
    """网络失败时**原地等待重试**，不退出进程（断网恢复后自动接着挂）。"""
    total = NET_RETRY_MIN if total_min is None else total_min
    wait, n, start = 30, 0, time.time()
    while True:
        n += 1
        try:
            return fn()
        except Exception as e:
            if not _is_net_err(e):
                raise
            used = (time.time() - start) / 60
            if used > total:
                print(f"[net] {label} 连续 {used:.0f} 分钟连不上平台，放弃本轮")
                raise
            print(f"[net] {label} 失败（第 {n} 次）：{str(e)[:140]}")
            print(f"[net] 网络恢复后自动继续 → {wait} 秒后原地重试（进程不退出）")
            time.sleep(wait)
            wait = min(wait * 2, 300)


def read_duration(strict=False):
    """读平台累计学习时长（秒）。失败返回 None；strict=True 时网络类错误直接抛出。"""
    try:
        r = rw.Runner()
        try:
            r._login_with_sso()
            tj = r.s.get(f"{rw.UU}/user/data/getToken", timeout=30).json()
        except Exception as e:
            if "1506" not in str(e) and "验证码" not in str(e):
                raise
            if os.path.exists(rw.CURL):
                r._login_with_curl()      # 读时长要 u.unipus.cn 的会话
            elif os.path.exists(rw.CURL2):
                r._login_with_real_curl()
            else:
                raise
        u = (f"https://u.unipus.cn/user/student/myscore/scoreDetailNewV2"
             f"?school_id=&tch_id=&class_id={rw.CLASS_ID}&cur_id={CUR}")
        j = r.s.get(u, headers={"X-Requested-With": "XMLHttpRequest"}, timeout=40).json()
        for g in j["rs"]["gradeDetail"]:
            for m in g["moduleDetail"]:
                if m.get("moduleType") == 1:
                    for t in m.get("moduleDetail") or []:
                        if "tutorialDuration" in t:
                            return t["tutorialDuration"]
                    return 0          # 0 小时时平台不返回 tutorialDuration，视为 0
    except Exception as e:
        if strict and _is_net_err(e):
            raise
        print("[warn] 读时长失败:", e)
    return None


def hms(s):
    return f"{s // 3600}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def run_node(minutes, reload, port):
    env = dict(os.environ, UHANG_PORT=str(port))
    t0 = time.time()
    # ⚠️ 这里**不能**加 CREATE_NO_WINDOW：没有控制台会话时 node 起不来 Edge（表现为
    #    日志停在"cookie 刷新完成"后无任何 ws 输出、也不报错）。父进程用隐藏 cmd 即可不弹窗。
    cp = subprocess.run(["node", SYNC_SCRIPT, str(minutes), str(reload)],
                        cwd=ADIR, env=env)
    return cp.returncode, time.time() - t0


def main():
    _acct_guard(ALIAS, "hang")          # 同一账号只允许一个挂机进程
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=int, default=90, help="本次挂机分钟数")
    ap.add_argument("--reload", type=int, default=20, help="每多少分钟刷新一次页面")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--target-24h", action="store_true",
                    help="挂到 24 小时满分线：目标 = 86400 - 当前时长（受 --max-minutes 限制）")
    ap.add_argument("--max-minutes", type=int, default=720,
                    help="单次最多挂多少分钟（默认 720 = 12 小时）")
    ap.add_argument("--weekly", action="store_true",
                    help="按「本周还差多少」挂：目标=本周 90 分钟 - 本周已有，已达标就跳过")
    args = ap.parse_args()

    if not os.path.exists(SYNC_SCRIPT):
        print("缺少 _hb_hang.mjs")
        return 2

    # 读时长遇到断网就原地等恢复（否则进程直接死，只能等看门狗 2 分钟后再拉）
    before = retry_net("读时长", lambda: read_duration(strict=True), total_min=20)
    print(f"挂机前学习时长：{hms(before) if before is not None else '读不到'}"
          f"（{before} 秒）")

    if args.dry_run:
        print("[dry-run] 不做挂机")
        return 0

    # 24 小时封顶：已经满分就没必要再挂。
    # ⚠️ 不能只比 86400：平台对 86377 秒这种差几十秒的号**已经按满额结算**（时长分 30），
    # 若严格比较就会判「没满」→ 起来后立刻退出 → 看门狗每 12 分钟再拉一次，无限刷日志
    # 且每轮多跑一次 SSO 登录（有 1506 风控风险）。所以留 300 秒容差（2026-11-04 修）。
    if before is not None and before >= 86400 - 300:
        print(f"学习时长 {hms(before)}（{before} 秒）已达满分线，不需要再挂")
        return 0

    # 一次挂到 24 小时满分线（用户要的"一次性挂完"）：按缺口算，单次上限 --max-minutes
    if args.target_24h:
        cur = before or 0
        gap_min = max(0, (86400 - cur) / 60)
        print(f"距 24 小时满分线还差 {gap_min/60:.1f} 小时（{int(gap_min)} 分钟）")
        if gap_min < 1:
            print("已经满 24 小时，不用挂了")
            return 0
        args.minutes = int(min(gap_min, args.max_minutes))
        print(f"本次挂机 {args.minutes} 分钟（单次上限 {args.max_minutes} 分钟）")

    # 「每周 90 分钟」是**本周新增**，不是每次 +90：按周初基线算缺口
    if args.weekly:
        import datetime as _dt
        cur = before or 0
        wk = _dt.date.today().isocalendar()[:2]
        wp = os.path.join(ADIR, "week_state.json")
        ws = {}
        try:
            with open(wp, encoding="utf-8") as f:
                ws = json.load(f)
        except Exception:
            pass
        if ws.get("week") != list(wk):
            ws = {"week": list(wk), "baseline": cur, "note": "周初基线"}
            with open(wp, "w", encoding="utf-8") as f:
                json.dump(ws, f, ensure_ascii=False)
            print(f"本周（{wk[0]}-W{wk[1]}）起点已记：{hms(cur)}")
        gap = 90 * 60 - (cur - ws.get("baseline", cur))
        print(f"本周已新增 {hms(max(0, cur - ws.get('baseline', cur)))}，还差 {hms(max(0, gap))}")
        if gap <= 0:
            print("本周 90 分钟已达标，不再挂机")
            return 0
        args.minutes = max(1, round(gap / 60))

    # 写 pid 文件给看门狗用（避免看门狗为了查进程而 spawn powershell → 弹窗）
    try:
        with open(os.path.join(ADIR, "hang.pid"), "w") as f:
            f.write(str(os.getpid()))
        import atexit as _atexit

        def _rm_pid():
            try:
                os.remove(os.path.join(ADIR, "hang.pid"))
            except OSError:
                pass

        _atexit.register(_rm_pid)
    except OSError:
        pass

    target = args.minutes * 60
    import hashlib
    port = 9334 + int(hashlib.md5(ALIAS.encode()).hexdigest()[:2], 16) % 50  # 按账号固定端口，多号可并行
    t_start = time.time()
    gained = 0
    # 读不到时长（会话只能挂不能读）时只跑一轮，避免 3 轮叠加把挂机时长放大三倍
    max_attempts = 1 if before is None else 3
    for attempt in range(1, max_attempts + 1):
        got = gain_now(before)
        gained = got if got is not None else gained
        if gained >= target * 0.85:
            break
        need = max(1, round((target - gained) / 60))
        print(f"—— 第 {attempt} 次挂机：需要 {need} 分钟（已入账 {gained} 秒 / 目标 {target} 秒）")
        info = retry_net("登录", login_and_dump)     # 每次重新登录，救会话过期
        print(f"   cookie 刷新完成（{len(info['cookies'])} 条）")
        rc, el = run_node(need, args.reload, port + attempt * 10)  # 每次重试用不同端口，避免撞上残留浏览器
        if rc != 0:
            print(f"   [warn] 挂机进程退出码 {rc}（2=心跳死了，会重新登录再试）")
            if rc == 3:
                # 3 = 起不来 Edge / 网络断了导致连接失败：等一会儿再试，别原地空转
                time.sleep(20)
    elapsed = time.time() - t_start

    after = read_duration()   # 收尾读时长：网络没恢复也别让整轮报错、丢记录
    print(f"挂机后学习时长：{hms(after) if after is not None else '读不到'}"
          f"（{after} 秒）")
    delta = (after - before) if (before is not None and after is not None) else None
    if delta is not None:
        print(f"本次入账 {delta} 秒（挂机 {elapsed/60:.1f} 分钟，入账率 {delta/max(elapsed,1)*100:.0f}%）")
        if delta < target * 0.85:
            print(f"[warn] 入账不足目标（{delta}/{target} 秒），下次再补 {round((target-delta)/60)} 分钟")

    try:
        sp = os.path.join(ADIR, "dur_samples.jsonl")
        if after is not None:
            with open(sp, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": int(time.time()), "secs": int(after)}) + CHR_NL)
    except Exception:
        pass

    rec = {"ts": int(time.time()), "account": ALIAS, "minutes": args.minutes,
           "elapsed_min": round(elapsed / 60, 1), "before": before, "after": after, "delta": delta}
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + CHR_NL)
    os.makedirs(os.path.join(ADIR, "reports"), exist_ok=True)
    lines = [f"# 挂机记录 {time.strftime('%Y-%m-%d %H:%M')}（账号 {ALIAS}）", "",
             f"- 目标 {args.minutes} 分钟（实际 {elapsed/60:.1f} 分钟）",
             f"- 学习时长：{before} → {after} 秒（入账 {delta} 秒）",
             f"- 距 24 小时满分还差 {86400 - (after or 0)} 秒"
             f"（{(86400 - (after or 0))/3600:.1f} 小时）", ""]
    with open(os.path.join(ADIR, "reports", "hang_latest.md"), "w", encoding="utf-8") as f:
        f.write(CHR_NL.join(lines))
    return 0


def gain_now(before):
    if before is None:
        return None
    cur = read_duration()
    return None if cur is None else cur - before


if __name__ == "__main__":
    sys.exit(main())
