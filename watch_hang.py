#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""watch_hang.py —— 挂机看门狗：发现"进程活着但没在记时长"就重启。

判据：某账号有 hang_time 进程在跑，但它的日志超过 STALE_SEC 秒没有新内容
（正常运行时 hang_time 每 10 秒写一行含 `ws` 的进度），即判假活 → 杀掉重挂。

用法：pythonw watch_hang.py [--interval 120] [--stale 360]
日志：accounts/_watchdog.log
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
PYW = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")
def _aliases():
    """扫 accounts/ 下带配置文件的目录 —— 新加的号自动纳入看护，不用改代码。"""
    base = os.path.join(HERE, "accounts")
    out = []
    try:
        for d in os.listdir(base):
            if os.path.exists(os.path.join(base, d, "配置我运行我.py")):
                out.append(d)
    except OSError:
        pass
    out.sort(key=lambda a: (a != "student", a))
    return out


ALI = _aliases()
LOG = os.path.join(HERE, "accounts", "_watchdog.log")
CREATE_NO_WINDOW = 0x08000000


def say(msg):
    line = f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}"
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + chr(10))
    except Exception:
        pass
    print(line, flush=True)


def _alive(pid):
    """Windows 上判断 pid 是否活着（不 spawn 任何子进程）。"""
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return bool(ok) and code.value == 259     # STILL_ACTIVE
    except Exception:
        return False


def hang_pids():
    """{alias: [pid]} —— 读 accounts/<alias>/hang.pid，纯本地文件 + API，不起子进程。"""
    res = {}
    for a in ALI:
        path = os.path.join(HERE, "accounts", a, "hang.pid")
        try:
            with open(path) as f:
                pid = int(f.read().strip())
        except (OSError, ValueError):
            continue
        if _alive(pid):
            res[a] = [pid]
        else:
            try:
                os.remove(path)
            except OSError:
                pass
    return res


def newest_log_mtime(alias):
    best = 0.0
    for name in ("hang_24h.log", "hang_smoke.log", "hang_out.log"):
        p = os.path.join(HERE, "accounts", alias, name)
        try:
            m = os.path.getmtime(p)
            if m > best:
                best = m
        except OSError:
            pass
    return best


def kill_alias(alias, pids):
    for pid in pids:
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                           creationflags=CREATE_NO_WINDOW, timeout=30)
        except Exception:
            pass


def start_alias(alias):
    """直接 spawn python.exe，输出用文件句柄重定向。

    为什么不再走 `cmd.exe /c "... >> log 2>&1"`（2026-11-03 踩坑）：
    命令以引号开头时 cmd 会把第一个引号当外层引号吃掉，于是报
    「文件名、目录名或卷标语法不正确」，进程秒退、日志一行不写——
    表现成看门狗每 2 分钟「拉起→失败」无限循环，号白停一整夜。
    直接 Popen + stdout=文件 没有这层解析，实测 node/Edge 子进程照常起来。
    """
    if alias == "acc5":
        tail = ["--minutes", "540"]
    else:
        tail = ["--target-24h", "--max-minutes", "600"]
    logp = os.path.join(HERE, "accounts", alias, "hang_24h.log")
    with open(logp, "a", encoding="utf-8") as f:
        f.write(f"{chr(10)}===== watchdog 重启 {time.strftime('%m-%d %H:%M')} ====={chr(10)}")
    py = os.path.join(HERE, ".venv", "Scripts", "python.exe")
    args = [py, "-u", "-X", "utf8", "hang_time.py", "--account", alias] + tail + ["--reload", "15"]
    lf = open(logp, "a", encoding="utf-8", errors="replace")
    try:
        subprocess.Popen(args, cwd=HERE, stdout=lf, stderr=subprocess.STDOUT,
                         creationflags=CREATE_NO_WINDOW)
    finally:
        lf.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=int, default=120)
    ap.add_argument("--stale", type=int, default=360)
    a = ap.parse_args()

    # 单实例：两个看门狗会互相抢挂机（都判假活就互相杀），用内核字节锁兜住。
    # 锁的是第 0 字节（必须先 seek(0)，否则各实例锁在文件末尾的不同位置 → 形同虚设）；
    # 锁随进程死自动释放，不会留假锁；拿不到锁直接安静退出。
    try:
        import msvcrt
        _lockdir = os.path.join(HERE, "accounts", "_shared")
        os.makedirs(_lockdir, exist_ok=True)
        _lockfh = open(os.path.join(_lockdir, "watchdog.lock"), "a+")
        _lockfh.seek(0)
        msvcrt.locking(_lockfh.fileno(), msvcrt.LK_NBLCK, 1)
        _lockfh.seek(0)
        _lockfh.truncate()
        _lockfh.write(str(os.getpid()))
        _lockfh.flush()
    except OSError:
        print("已有看门狗在跑，本次退出", flush=True)
        return 0
    except Exception:
        _lockfh = None

    say(f"看门狗启动（每 {a.interval}s 检查；假活重启 + 无进程自动拉起）")
    last_start = {}      # alias -> 上次拉起的时间戳
    done = set()         # 拉起来很快又退出的号（通常是已满 24h），不再重复拉
    last_beat = 0.0      # 全员满额时的待命心跳（避免日志长时间不更新被误判卡死）

    # 启动时先按「平台实时快照 / 本地时长样本」预填已满名单：否则每次重启都会给
    # 满额号白起一次挂机（一次 SSO 登录，有 1506 风险）。时长只增不减，判过即满。
    def _mark_full():
        try:
            with open(os.path.join(HERE, "accounts", "_dashboard.json"), encoding="utf-8") as f:
                data = (json.load(f) or {}).get("data") or {}
            for alias, v in data.items():
                if not isinstance(v, dict):
                    continue
                if (v.get("secs") or 0) >= 86400 or (v.get("dur_grade") or 0) >= 30:
                    done.add(alias)
        except Exception:
            pass
        for alias in ALI:
            if alias in done:
                continue
            # 平台对 86377 这种差几十秒的号已经按满额结算（时长分 30），挂机自己
            # 也会打印「已经满 24 小时，不用挂了」然后秒退。若只看 dur_samples，
            # 这行永远差几十秒 → 看门狗每 12 分钟白拉一次、白跑一次 SSO 登录
            # （有 1506 风控风险）。所以日志说满了就当满了（2026-11-03 踩过）。
            try:
                p = os.path.join(HERE, "accounts", alias, "hang_24h.log")
                with open(p, "rb") as f:
                    f.seek(0, os.SEEK_END)
                    f.seek(max(0, f.tell() - 20000))
                    tail = f.read().decode("utf-8", "replace")
                if "已经满 24 小时" in tail or "学习时长已满 24 小时" in tail:
                    done.add(alias)
                    continue
            except Exception:
                pass
            try:
                with open(os.path.join(HERE, "accounts", alias, "dur_samples.jsonl"),
                          encoding="utf-8") as f:
                    last = [ln for ln in f if ln.strip()][-1]
                if int(json.loads(last).get("secs") or 0) >= 86400:
                    done.add(alias)
            except Exception:
                pass

    _mark_full()
    if done:
        say(f"预填已满（不再拉挂机）：{sorted(done)}")

    while True:
        try:
            procs = hang_pids()
            for alias in ALI:
                pids = procs.get(alias) or []
                if not pids:
                    if alias in done:
                        continue
                    gap = time.time() - last_start.get(alias, 0)
                    if gap < 600:
                        say(f"{alias}: 没有挂机进程，{int(gap)}s 前刚拉过，等节流")
                        continue
                    say(f"{alias}: 没有挂机进程 → 自动拉起")
                    start_alias(alias)
                    # 必须在拉起之后再取 mtime：start_alias 自己会往日志写一行
                    # 「watchdog 重启」标题，若在拉起前取基线，这行标题会让
                    # 「日志在动」永远成立 → 每轮都判成「启动中」，永不收敛。
                    _mt = newest_log_mtime(alias)
                    last_start[alias] = time.time()
                    # 给足启动时间：要跑 SSO 登录 + 拉课程页 + 开无头 Edge，冷启动
                    # 实测可到 60–90 秒，45 秒会误判成「已满」（2026-11-02 重启后踩过）。
                    time.sleep(120)
                    if not (hang_pids().get(alias) or []):
                        if newest_log_mtime(alias) > _mt or time.time() - last_start[alias] < 60:
                            say(f"{alias}: 还在启动中（日志在动），继续观察")
                            last_start[alias] = time.time()   # 下一轮再判，不拉黑
                            continue
                        say(f"{alias}: 拉起后 120 秒仍无 pid/日志 → 本次不再重试")
                        done.add(alias)
                    continue
                idle = time.time() - newest_log_mtime(alias)
                if idle > a.stale:
                    say(f"{alias}: 假活！日志已 {idle:.0f}s 无更新（pid {pids}）→ 杀掉重挂")
                    kill_alias(alias, pids)
                    time.sleep(3)
                    start_alias(alias)
                    say(f"{alias}: 已重启挂机")
                else:
                    say(f"{alias}: 正常（日志 {idle:.0f}s 前更新过）")
            # 全员都满 / 都判过时，一两小时不写日志是正常的；这里留一条心跳，
            # 让「日志新鲜度」这个判活信号继续有效（否则 doctor 会误报看门狗卡死）。
            if len(done) >= len(ALI) and time.time() - last_beat > 3600:
                say(f"全部账号已满 24 小时，看门狗待命（每 {a.interval}s 查一次）")
                last_beat = time.time()
        except Exception as e:
            say(f"检查出错：{e}")
        time.sleep(a.interval)


if __name__ == "__main__":
    sys.exit(main())
