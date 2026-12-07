#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""setup_wizard.py —— 不需要 AI 的一键安装向导（双击 一键安装.cmd 即进入）。

流程：问账号密码 → 写 课程配置.py → bootstrap（建环境/登录/认课程/体检）→ 可选跑一轮 → 可选注册每周任务。
"""
import argparse
import getpass
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(HERE, ".venv")
VPY = os.path.join(VENV, "Scripts", "python.exe")
CFG = os.path.join(HERE, "课程配置.py")


def ask(prompt, default=""):
    v = input(prompt).strip()
    return v or default


def write_account(user, pwd):
    # 保留现有课程字段，只改两行账号
    lines = []
    if os.path.exists(CFG):
        lines = open(CFG, encoding="utf-8").read().splitlines()
    out, done_u, done_p = [], False, False
    for ln in lines:
        if ln.startswith("ACCOUNT_USERNAME"):
            out.append(f'ACCOUNT_USERNAME = "{user}"'); done_u = True
        elif ln.startswith("ACCOUNT_PASSWORD"):
            out.append(f'ACCOUNT_PASSWORD = "{pwd}"'); done_p = True
        else:
            out.append(ln)
    if not done_u:
        out.append(f'ACCOUNT_USERNAME = "{user}"')
    if not done_p:
        out.append(f'ACCOUNT_PASSWORD = "{pwd}"')
    open(CFG, "w", encoding="utf-8").write("\n".join(out) + "\n")


def run(cmd, timeout=900):
    print("  > " + " ".join(cmd))
    p = subprocess.run(cmd, cwd=HERE, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true", help="不问，直接按默认跑（测试用）")
    args = ap.parse_args()
    if not os.path.exists(VPY):
        print("没找到 .venv，请先双击「一键安装.cmd」，它会自动建环境。")
        return 1

    print("=" * 56)
    print(" U校园自动做课 · 安装向导")
    print("=" * 56)
    print("先确认：你的课程在【老平台 u.unipus.cn】（不是 uai.unipus.cn）。\n")

    user = ask("U校园账号（手机号/学号）：")
    pwd = getpass.getpass("U校园密码（输入时不显示）：")
    if not user or not pwd:
        print("账号或密码为空，退出。")
        return 1
    write_account(user, pwd)
    print("已把账号写进 课程配置.py（本机保存，别把这个文件发人）。\n")

    print("[1/3] 登录并体检 …")
    rc = run([VPY, "-u", "-X", "utf8", "bootstrap.py"], timeout=600)
    if rc != 0:
        print("\n登录/体检没通过。常见原因：")
        print("  · 被要图片/滑块验证码（1506）→ 这条账号路走不通，改用 cURL：")
        print("     Edge 登录课程页 → F12 → 网络 → 筛 Fetch/XHR → F5 → 右键任意")
        print("     ucontent.unipus.cn 请求 → 复制为 cURL → 粘进 judge_curl.txt → 再双击本向导")
        print("  · 密码错 / 网络不通")
        return 1

    print("\n[2/3] 跑第一轮（11 个，约 40 分钟，可关窗口但别关机）")
    if args.yes or ask("现在跑吗？[Y/n] ", "Y").lower().startswith("y"):
        run([VPY, "-u", "-X", "utf8", "run_week.py", "--count", "11"], timeout=7200)
        print("这一轮结束，报告见 LATEST_REPORT.md")

    print("\n[3/3] 注册每周自动跑（每周一 20:00）")
    if args.yes or ask("注册吗？[Y/n] ", "Y").lower().startswith("y"):
        cmd = ["schtasks", "/create", "/tn", "Uxiaoyuan_Weekly", "/tr",
               f'"{os.path.join(HERE, "run_weekly.cmd")}"', "/sc", "weekly", "/d", "MON",
               "/st", "20:00", "/f"]
        rc = run(cmd)
        if rc == 0:
            print("已注册。以后每周一 20:00 自动跑，跑完弹通知；DSH 不用开着。")
        else:
            print("注册没成功（可能没有权限）。可以右键「命令提示符」以管理员运行本向导再试。")

    print("\n全部完成。平时想看进度：打开 LATEST_REPORT.md；想改设置：改 课程配置.py。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
