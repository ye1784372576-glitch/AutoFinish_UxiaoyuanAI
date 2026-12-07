#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""acc.py —— 多账号共用的「账号目录」解析。

一套代码（本目录的 *.py / *.mjs），每个账号一份数据：
    accounts/<alias>/配置我运行我.py    账号密码 / 课程配置
    accounts/<alias>/state_done.json    断点（已做/跳过）
    accounts/<alias>/_cookies.json      挂机用 cookie
    accounts/<alias>/reports/           周报
    accounts/<alias>/rounds.jsonl       轮次账
    accounts/<alias>/hang_log.jsonl     挂机账

用法（三种等价）：
    python run_week.py --account acc2 --count 11
    set UACC=acc2 && python run_week.py --count 11
    （不传 = 默认账号 student，兼容旧计划任务）

账号别名只认 accounts/ 下的目录名，纯 ASCII，别用中文。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _default_alias():
    """默认账号：本机有 student 就用它（不破坏已注册的计划任务）；
    否则：只有唯一一个账号目录就用它，一个都没有就用 me。"""
    base = os.path.join(HERE, "accounts")
    if os.path.isdir(os.path.join(base, "student")):
        return "student"
    try:
        names = [n for n in os.listdir(base)
                 if os.path.isdir(os.path.join(base, n)) and n != "example"]
    except Exception:
        names = []
    if len(names) == 1:
        return names[0]
    return "me"


DEFAULT = _default_alias()


def take_alias():
    """取账号别名：优先 --account xxx / --account=xxx（并从 argv 摘掉），再 UACC，最后默认。"""
    # 无论 UACC 有没有设，都要把 --account 从 argv 里摘掉，否则 argparse 会报未知参数
    a = os.environ.get("UACC", "").strip()
    for i, v in enumerate(list(sys.argv)):
        if v == "--account" and i + 1 < len(sys.argv):
            a = a or sys.argv[i + 1]
            del sys.argv[i:i + 2]
            break
        if v.startswith("--account="):
            a = a or v.split("=", 1)[1]
            del sys.argv[i]
            break
    a = a or DEFAULT
    os.environ["UACC"] = a
    return a


def acc_dir(alias=None):
    """返回并确保账号数据目录存在。"""
    a = alias or os.environ.get("UACC") or take_alias()
    d = os.path.join(HERE, "accounts", a)
    os.makedirs(d, exist_ok=True)
    return d


def path(name, alias=None):
    return os.path.join(acc_dir(alias), name)
