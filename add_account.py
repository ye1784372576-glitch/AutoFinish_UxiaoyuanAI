#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""add_account.py —— 加一个账号（只加数据目录和计划任务，代码全共用）。

用法：
  python add_account.py acc2                          # 只建目录（配置从 student 复制，改账号密码自己填）
  python add_account.py acc2 --user 138xxxxxxxx --pass xxxx
  python add_account.py acc2 --user ... --pass ... --tasks   # 顺便注册计划任务

做三件事：
  1. 建 accounts/<alias>/，生成 配置我运行我.py（从默认账号复制，替换 ACCOUNT_USERNAME/PASSWORD）
  2. 验证登录（SSO），打印 openId
  3. --tasks：注册 <alias> 的周刷课任务（周一 20:xx）和挂时长任务（一/三/五 19:xx）

约定：账号别名纯 ASCII；每个账号在计划任务里错开 10 分钟，避免同时登录互相踩。
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "accounts")
PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")


def template_config():
    src = os.path.join(BASE, "student", "配置我运行我.py")
    if not os.path.exists(src):
        raise SystemExit("找不到模板配置：accounts/student/配置我运行我.py")
    with open(src, encoding="utf-8-sig") as f:
        return f.read()


def write_config(alias, user, pwd):
    txt = template_config()
    if user:
        txt = re.sub(r'ACCOUNT_USERNAME\s*=\s*"[^"]*"', f'ACCOUNT_USERNAME = "{user}"', txt)
    if pwd:
        txt = re.sub(r'ACCOUNT_PASSWORD\s*=\s*"[^"]*"', f'ACCOUNT_PASSWORD = "{pwd}"', txt)
    d = os.path.join(BASE, alias)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "配置我运行我.py")
    with open(p, "w", encoding="utf-8") as f:
        f.write(txt)
    return p


def verify(alias):
    code = ("import acc;acc.take_alias();import run_week as rw;"
            "r=rw.Runner();r._login_with_sso();"
            "tj=r.s.get(f'{rw.UU}/user/data/getToken',timeout=30).json();"
            "print('openId', tj['openId'])")
    p = subprocess.run([PY, "-u", "-X", "utf8", "-c", code], cwd=HERE,
                       env=dict(os.environ, UACC=alias),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    print(out.strip()[-600:] or f"（无输出，退出码 {p.returncode}）")
    return "openId" in out


def offset_minutes(alias):
    """主号占整点，其它账号按字母序错开 10 分钟（10/20/30…），避免同账号时间撞车。"""
    if alias == "student":
        return 0
    names = sorted(n for n in os.listdir(BASE)
                   if os.path.isdir(os.path.join(BASE, n)) and n not in ("student", "example"))
    idx = names.index(alias) if alias in names else len(names)
    return 10 * (idx + 1)


def schtasks(args):
    p = subprocess.run(["schtasks"] + args, capture_output=True, text=True,
                       encoding="gbk", errors="replace")
    print((p.stdout or p.stderr or "").strip()[:400])
    return p.returncode


def register_tasks(alias, minutes=90):
    off = offset_minutes(alias)
    weekly_cmd = os.path.join(HERE, "run_weekly.cmd")
    hang_cmd = os.path.join(HERE, "run_hang.cmd")
    wn = f"Uxiaoyuan_Weekly_{alias}"
    hn = f"Uxiaoyuan_Hang_{alias}"
    schtasks(["/Create", "/TN", wn, "/TR", f'"{weekly_cmd}" {alias}',
              "/SC", "WEEKLY", "/D", "MON", "/ST", f"20:{off:02d}", "/F"])
    schtasks(["/Create", "/TN", hn, "/TR", f'"{hang_cmd}" {alias} {minutes}',
              "/SC", "WEEKLY", "/D", "MON", "/ST", f"15:{off:02d}", "/F"])
    return wn, hn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("alias")
    ap.add_argument("--user", default="")
    ap.add_argument("--pass", dest="pwd", default="")
    ap.add_argument("--tasks", action="store_true")
    ap.add_argument("--minutes", type=int, default=90)
    args = ap.parse_args()

    if not re.fullmatch(r"[a-z0-9_]{2,20}", args.alias):
        raise SystemExit("别名只能是 2-20 位小写字母/数字/下划线")
    if args.alias in ("student", "acc2"):
        print(f"[注意] {args.alias} 已存在，只更新配置/任务")

    existing = os.path.join(BASE, args.alias, "配置我运行我.py")
    if os.path.exists(existing) and not (args.user and args.pwd):
        p = existing
        print("配置已存在，未改动（要换账号密码请带 --user/--pass）：", p)
    else:
        p = write_config(args.alias, args.user, args.pwd)
        print("配置：", p)
    if args.user and args.pwd:
        print("登录验证：", "通过" if verify(args.alias) else "失败（检查账号密码/验证码）")
    else:
        print("没给账号密码，跳过登录验证（记得自己填 ACCOUNT_*）")
    if args.tasks:
        wn, hn = register_tasks(args.alias, args.minutes)
        print(f"计划任务：{wn}（周一 20:xx 刷课）、{hn}（周一 15:xx 挂 {args.minutes} 分钟）")
    print("\n下一步：python run_week.py --account", args.alias, "--dry-run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
