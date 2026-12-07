#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pipeline.py —— 一个账号的「全套任务」流水线（四个号任务完全一样，谁都要跑一遍）。

顺序：等这个号空闲 → run_week（客观/纯内容）→ extra_all（词汇/问卷/简答/写作）
      → extra_magic（复合题）→ fill_manual（平台没给答案的简答，自写补交）

用法：.venv\\Scripts\\python.exe -u -X utf8 pipeline.py <alias> [最多等几小时=6]
日志：accounts/<alias>/pipeline.log
"""
import os
import subprocess
CREATE_NO_WINDOW = 0x08000000
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")

ALIAS = sys.argv[1] if len(sys.argv) > 1 else ""
MAX_WAIT_H = float(sys.argv[2]) if len(sys.argv) > 2 else 6.0
if not ALIAS:
    raise SystemExit("用法：pipeline.py <alias> [最多等几小时]")

LOG = os.path.join(HERE, "accounts", ALIAS, "pipeline.log")


def say(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + chr(10))
    except Exception:
        pass


def busy():
    """这个账号还有 run_week / hang_time 在跑吗？（这两个命令行里带 --account）"""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
             "ForEach-Object { $_.CommandLine }"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, creationflags=CREATE_NO_WINDOW).stdout or ""
    except Exception:
        return False
    for line in out.splitlines():
        if f"--account {ALIAS}" in line and ("run_week.py" in line or "hang_time.py" in line):
            return True
    return False


def run(step, args, timeout=21600):
    """跑一步。超时**不再炸掉整条流水线**——只记一笔、继续下一步。

    2026-11-03 踩坑：timeout 原为 7200（2 小时），而 run_week 按 25–40 秒/题 +
    每 15 题冷却 180 秒跑 300 道，实测要 3.5 小时以上；超时抛 TimeoutExpired
    直接把 pipeline 整个带崩，后面三步一道没跑，白停 1.6 小时。
    现在：默认 6 小时；且超时/异常只记 warn，下一步照常开始（断点续跑靠
    state_done.json，重复跑不会重复提交）。
    """
    say(f"▶ {step} 开始（超时上限 {timeout/3600:.1f} 小时）")
    t0 = time.time()
    env = dict(os.environ, UACC=ALIAS)
    out = ""
    rc = None
    try:
        p = subprocess.run([PY, "-u", "-X", "utf8"] + args, cwd=HERE, env=env,
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        rc = p.returncode
        out = (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or "") + (e.stderr or "") if isinstance(e.stdout, str) else ""
        say(f"⚠ {step} 超过 {timeout/3600:.1f} 小时被中断（进度已存断点，可续跑）")
        rc = -9
    except Exception as e:
        say(f"⚠ {step} 出错：{type(e).__name__}: {str(e)[:200]}")
        rc = -1
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(out[-4000:] + chr(10))
    except Exception:
        pass
    tail = [x for x in out.strip().splitlines() if x.strip()][-3:]
    say(f"✔ {step} 结束（{round((time.time() - t0) / 60)} 分钟，退出码 {rc}）：" + " / ".join(tail))
    return rc


def main():
    say(f"=== {ALIAS} 流水线启动 ===")
    deadline = time.time() + MAX_WAIT_H * 3600
    while time.time() < deadline:
        if not busy():
            break
        say("还有别的进程在跑，2 分钟后再看…")
        time.sleep(120)
    else:
        say("等待超时，退出")
        return 1

    run("刷题 run_week", ["run_week.py", "--account", ALIAS, "--count", "300",
                          "--interval-min", "25", "--interval-max", "40",
                          "--cool-every", "15", "--cool-secs", "180",
                          "--limit-cooldown", "600"], timeout=21600)
    run("补题 extra_all", ["extra_all.py", "--interval-min", "20", "--interval-max", "35",
                          "--cool-every", "15", "--cool-secs", "180"], timeout=14400)
    run("复合题 extra_magic", ["extra_magic.py", "--interval-min", "25", "--interval-max", "40"],
        timeout=14400)
    run("自写简答 fill_manual", ["fill_manual.py"], timeout=7200)
    say(f"=== {ALIAS} 流水线结束 ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
