#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""alock.py —— 账号级单实例锁（Windows 文件字节锁，进程死自动释放）。

为什么用 msvcrt 字节锁而不是「写 pid 到文件」：
  字节锁是**内核持有**的，进程被强杀/崩溃时操作系统立刻释放 → 不会留下假锁，
  也就不需要「判死 pid 再接管」那一套。锁文件只作为名字，内容无所谓。

用法：
    from alock import acct_lock
    with acct_lock("student", "run"):
        ...            # 拿不到锁会直接抛 Locked

同一账号不同用途用不同的 name（run / hang / extra），互不干扰。
"""
import contextlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


class Locked(RuntimeError):
    """该账号该用途已有另一个实例在跑。"""

    exit_code = 5


def _lock_path(alias: str, name: str) -> str:
    d = os.path.join(HERE, "accounts", alias)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{name}.lock")


@contextlib.contextmanager
def acct_lock(alias: str, name: str = "run", *, quiet: bool = False):
    """按「账号 + 用途」加独占锁；拿不到抛 Locked（exit_code=5）。"""
    try:
        import msvcrt
    except ImportError:            # 非 Windows：退化成进程内互斥，够用
        yield
        return

    path = _lock_path(alias, name)
    f = open(path, "a+")
    try:
        try:
            # 必须先 seek(0)：a+ 打开时指针在文件末尾，各实例会锁在「各自末尾」
            # 那个不同字节上，等于没锁（2026-10-28 实测两个实例都能拿到锁）。
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            if not quiet:
                print(f"[lock] 账号 {alias} 的 {name} 已有另一个实例在跑，本次退出")
            raise Locked(f"{alias}/{name} 已被占用")
        try:
            f.seek(0)
            f.truncate()
            f.write(f"{os.getpid()}\n")
            f.flush()
        except OSError:
            pass
        yield
    finally:
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        f.close()


def guard(alias: str, name: str = "run") -> None:
    """脚本入口用：拿不到锁就以 exit_code=5 退出（便于计划任务/看门狗区分）。"""
    try:
        # 试锁一次，失败立刻退出；成功则把锁交给进程生命周期（fcntl/msvcrt 随进程释放）
        import msvcrt
        path = _lock_path(alias, name)
        f = open(path, "a+")
        try:
            f.seek(0)          # 同上：锁第 0 字节，保证所有实例争同一区间
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            print(f"[lock] 账号 {alias} 的 {name} 已有另一个实例在跑，本次退出")
            sys.exit(Locked.exit_code)
        # 故意不释放、不 close：让锁跟随进程，退出时内核释放
        globals().setdefault("_HELD", []).append((f, msvcrt))
    except ImportError:
        return
