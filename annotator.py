#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""annotator.py —— 在本地签发 ucontent 的 `x-annotator-auth-token`。

思路来源：开源项目 Zzj-klwgxdz/UnipusAI（GPL-3.0）——它发现这个 token 是前端用
HS256 自己签的，密钥/iss/aud/TTL 都能从前端 bundle 里提取。这里只复用「算法与参数」
这一事实，代码是重新写的 Python 实现。

实测（2026-10-28）：只带这个自签 token、**不带任何 cookie**，就能读 course_progress
（200 / code:0）。⇒ 刷题侧以后不再依赖用户复制 cURL。

用法：
    from annotator import token
    t = token("e3a00e68e0a94674a5d19d84ee063601")
"""
import base64
import hashlib
import hmac
import json
import time

# 内置默认参数（来自 ucontent 前端 bundle；密钥轮换时可用 --extract 重新提取）
DEFAULT_KEY = "a824b379f126b8b7aa5e33dee83fb0a05aa7462c"
DEFAULT_ISS = "c4f772063dcfa98e9c50"
DEFAULT_AUD = "edx.unipus.cn"
DEFAULT_TTL_MS = 365 * 24 * 3600 * 1000      # 1 年

EXPLORATION_URL = "https://ucontent.unipus.cn/_explorationpc_default/"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def token(open_id: str, *, key: str = DEFAULT_KEY, iss: str = DEFAULT_ISS,
          aud: str = DEFAULT_AUD, ttl_ms: int = DEFAULT_TTL_MS,
          exp_ms: int | None = None) -> str:
    """签发 x-annotator-auth-token。exp_ms 给定时用于复现抓包向量（调试）。"""
    if not open_id:
        raise ValueError("open_id 不能为空")
    header = _b64(b'{"alg":"HS256","typ":"JWT"}')
    exp = exp_ms if exp_ms is not None else int(time.time() * 1000) + ttl_ms
    payload_obj = {"open_id": open_id, "name": "", "email": "",
                   "administrator": False, "exp": exp, "iss": iss, "aud": aud}
    payload = _b64(json.dumps(payload_obj, separators=(",", ":")).encode())
    signing_input = f"{header}.{payload}"
    sig = _b64(hmac.new(key.encode(), signing_input.encode(), hashlib.sha256).digest())
    return f"{signing_input}.{sig}"


def payload_of(tok: str) -> dict:
    """解出 JWT 的 payload（不验签），用于判断剩余有效期/归属。"""
    try:
        body = tok.split(".")[1]
        body += "=" * (-len(body) % 4)
        return json.loads(base64.urlsafe_b64decode(body))
    except Exception:
        return {}


def fresh_enough(tok: str, min_days: int = 30) -> bool:
    exp_ms = payload_of(tok).get("exp") or 0
    return (exp_ms - int(time.time() * 1000)) > min_days * 24 * 3600 * 1000


def main():
    import argparse
    ap = argparse.ArgumentParser(description="本地签发 x-annotator-auth-token")
    ap.add_argument("open_id")
    ap.add_argument("--days", type=int, default=365, help="有效期天数（默认 365）")
    a = ap.parse_args()
    t = token(a.open_id, ttl_ms=a.days * 24 * 3600 * 1000)
    p = payload_of(t)
    print(t)
    print(f"\n# open_id={p.get('open_id')}  iss={p.get('iss')}  aud={p.get('aud')}")
    print(f"# 到期: {time.strftime('%Y-%m-%d %H:%M', time.localtime(p['exp'] / 1000))}")


if __name__ == "__main__":
    main()
