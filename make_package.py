#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_package.py —— 打包给同学（多账号结构）。

做四件事：复制共用代码 → 生成 accounts/example 模板 → 写三份说明 → 自检无凭证后压缩。
用法：python make_package.py
"""
import os
import hashlib
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "_pkg", "UxiaoyuanKit")
ZIP = os.path.join(os.path.dirname(OUT), "UxiaoyuanKit.zip")

SCRIPTS = [
    # 核心
    "acc.py", "run_week.py", "weekly_job.py", "hang_time.py", "add_account.py",
    "_hb_hang.mjs", "run_weekly.cmd", "run_hang.cmd", "register_hang_task.ps1",
    # 补题
    "extra_text.py", "extra_magic.py", "extra_all.py", "fill_manual.py",
    # 对账与修复
    "progress_report.py", "audit_progress.py", "rebuild_state.py", "analyze_skipped.py",
    # 口语素材
    "oral_prep.py", "tts_oral.ps1",
    # 诊断（在 docs/ 下，见 SCRIPTS_DOCS）
    "probe_unipus_old.py",
]

# 可选文件：缺了不算失败（按账号生成的数据，不随仓库发布）
OPTIONAL = ["_skiptypes.json"]

KNOWN_FINGERPRINTS = {
    3: {
        "72f289cae332a6bb956e42a29dc942582e7b54bd24dc375d1857978ac57bfc05",
        "a612a24dab14f0e794df379483aad5cb455fa1a7b0efa737c319588d2ff4c877",
    },
    10: {
        "9837ba0abc030d206037cd4cf88a70b595f60b97fe93ddef73665589f484466a",
    },
    11: {
        "b583016ec50baf0f1088459ef83eb14bdff2b5c5779004638995bc179db2d136",
        "c48cd0f82f19b8d252d0bd3665c457796986573f3392f33e8735f9e1f40ab8a5",
    },
    12: {
        "5e117875de9ac45f830d7dc05a752f0f6b6d30fd1a1552b18b813974b7b53461",
    },
    14: {
        "a8c5b56ada38f51ed800fb592318343f7dbc3476646ae4fdd93b180ce44606c0",
    },
    32: {
        "c375c965e4e769589db03a6359d2a6c259e1ce3c8aae027491746556ae1d10e1",
        "86cf0e6d3f21f635d0338f4a4091b3e81db878a534e61f33e562bdf064079690",
        "fad8f0d938dd84f3599ab71e62f0e2b5484ae329685603950845aa5446f726ce",
        "f7bf46c41f6e59701d0d301d9c47d4deefdfe21850fd0f9c832a24007c64bc59",
    },
    46: {
        "c25aec03c936d5fdd2946510768452b3ca6955f6bfb8ddf99d162b65903715cb",
    },
}


def contains_sensitive_text(text):
    """Check for known sensitive values without storing or printing the originals."""
    for size, fingerprints in KNOWN_FINGERPRINTS.items():
        for i in range(len(text) - size + 1):
            candidate = text[i:i + size].encode("utf-8")
            if hashlib.sha256(candidate).hexdigest() in fingerprints:
                return True
    return False


TEMPLATE_CFG = '''# 账号配置：每个账号一份，放在 accounts/<别名>/配置我运行我.py
ACCOUNT_USERNAME = ""      # U校园账号（手机号）
ACCOUNT_PASSWORD = ""      # 密码

# ---- 可选：只有课程不是「新视野视听说1 / classId=0000000」时才需要填 ----
# COURSE_KEY = "course-v1:Unipus+nhce_3_vls_1_sz+2021_08"
# CLASS_ID = "0000000"

# ---- 可选：平台没给参考答案的简答，要 AI 现写时才填 ----
# AI_API_KEY = ""
# AI_BASE_URL = "https://api.deepseek.com/v1"
# AI_MODEL = "deepseek-chat"
'''

HUMAN_MD = """# 怎么用（最省事：一句话丢给 DSH）

把下面两句发给 DSH（路径和账号换成你自己的）：

```text
帮我装 U校园自动做课工具，压缩包在 <zip 的完整路径>
我的账号：<手机号>   密码：<密码>
```

DSH 会照「给DSH的说明.md」做完：解压 → 建账号目录 → 登录体检 → 跑一轮 → 注册每周任务。

## 你要准备的（分三档）

| 项 | 必需? | 说明 |
|---|---|---|
| zip 路径 | ✅ 必需 | 把 zip 拖进聊天框就有路径 |
| U校园账号 + 密码 | ✅ 必需 | 走 SSO 登录 |
| 课程 key / 班级 id | ⭕ 可选 | **不是**「新视野视听说1 / 0000000」才需要填 |
| AI_API_KEY | ⭕ 可选 | 只有要让 AI 现写"平台没给答案的简答"时才需要 |
| 浏览器 cURL | ⭕ 可选 | 只在 SSO 被验证码（1506）拦住时才需要 |
| 代理 / VPN | ❌ 不需要 | 直连即可 |

## 它会做什么

- **做题**：单选、填空、多选、排序、下拉、纯内容、复合题、简答/写作（抄平台下发的参考文本）、词汇卡、自检
- **挂时长**：无头浏览器开着课程页跑心跳——平台的"学习时长"只认页面在线，**不认提交时上报的时长**
- **每周自动**：周一 20:00 做题、周一 15:00 挂 90 分钟时长
- **不做**：口语（跟读 / 角色扮演 / 个人陈述）、音视频上传 —— 这些必须真人录音，脚本会登记成"待人工"

## 想加第二个账号

一份代码、每个账号一个数据目录。加号：

```bat
.venv\\Scripts\\python.exe add_account.py xiaowang --user 手机号 --pass 密码 --tasks
```

同名任务会自动错开 10 分钟，避免同时登录互相踩。
"""

DSH_MD = """# 给 DSH 的执行手册（多账号版）

## 0. 这套东西的结构

```
UxiaoyuanKit/                 ← 共用代码（不要按账号复制）
├── accounts/<别名>/          ← 每个账号一份数据
│   ├── 配置我运行我.py        账号密码（可选 COURSE_KEY / CLASS_ID / AI_API_KEY）
│   ├── state_done.json      断点：{"done":{...},"skip":{...}}
│   ├── _cookies.json        挂机用 cookie（hang_time.py 自动生成）
│   ├── pending_manual.json  需要真人做的题（口语/跟读/上传）
│   ├── reports/             周报与对账
│   └── oral/                口语范文与音频（可选）
└── .venv/                   共享解释器
```
`acc.py` 解析 `--account <别名>` 或环境变量 `UACC`。

## 1. 装（一次性）

```bat
cd /d <解压目录>
python -m venv .venv
.venv\\Scripts\\python.exe -m pip install requests pyjwt pycryptodomex
node -v            & rem 挂时长要用 Node ≥ 18；没有就先不装挂机任务
```

## 2. 建账号

```bat
.venv\\Scripts\\python.exe add_account.py <别名> --user <账号> --pass <密码>
```
它会建 `accounts/<别名>/配置我运行我.py`。**别名只能是 2-20 位小写字母/数字/下划线。**

## 3. 体检（必须先跑，能登录再往下）

```bat
.venv\\Scripts\\python.exe run_week.py --account <别名> --dry-run --count 2
.venv\\Scripts\\python.exe progress_report.py --account <别名>
```
看两件事：① 能登录、能列出课程；② `progress_report.py` 能读出学习时长/总分。

## 4. 跑一轮

```bat
.venv\\Scripts\\python.exe run_week.py --account <别名> --count 11
```
默认每题间隔 60–120 秒、每 5 题冷却 10 分钟。想快就加：
`--interval-min 20 --interval-max 35 --cool-every 12 --cool-secs 240`（约 1 分钟/题）。
**连续 2 次 600002（操作过于频繁）会自动停**，歇 10 分钟再跑，进度不会丢。

## 5. 补非客观题

```bat
.venv\\Scripts\\python.exe extra_all.py --account <别名>   & rem 词汇卡/自检/简答/写作
.venv\\Scripts\\python.exe extra_magic.py --account <别名> & rem 复合题
```
简答里"平台没给参考答案"的会报 `无参考答案文本`：这些题**交任意文字就记完成**，可照 `fill_manual.py` 的写法补。

## 6. 挂学习时长（30% 的分只认这个）

```bat
.venv\\Scripts\\python.exe hang_time.py --account <别名> --minutes 90 --reload 15
```
- 必须挂 `tab_type=task` 的任务页（脚本自动挑）；纯内容 video 页挂着不记
- 挂完会读平台读数：入账不足 85% 会自动重登再补，最多 3 轮

## 7. 注册每周任务

```bat
.venv\\Scripts\\python.exe add_account.py <别名> --tasks
```
注册 `Uxiaoyuan_Weekly_<别名>`（周一 20:00 做题）和 `Uxiaoyuan_Hang_<别名>`（周一 15:00 挂 90 分钟）。

## 8. 故障对照表

| 现象 | 原因 | 处理 |
|---|---|---|
| `SSO 需要图片/滑块验证码 (code=1506)` | 平台风控 | 浏览器登录后 F12 复制一条 `ucontent.unipus.cn` 的请求存成 `accounts/<别名>/judge_curl.txt` |
| `题目无标准答案` | 该题平台没下发答案 | 写进 skip，忽略 |
| `submit code=130005` | 答案编码不对（数组给了单值题） | 更新脚本，别在同一题重试（只认第一次提交） |
| `600001 / 600002 操作过于频繁` | 同一账号并发或太快 | 等 10 分钟；确认同账号只有一个进程在跑 |
| 挂机入账 < 50% | 会话掉线 / 同一账号另端在学 | 看 `hang_log.jsonl` 的 `wsCount`；重跑（脚本会自愈） |
| `读成绩失败 Expecting value` | 用了 cURL 会话读成绩接口 | 用 `progress_report.py`（它会新建 SSO 会话） |

## 红线

- 只服务账号主人自己的课程，别外借、别传播题库
- `judge_curl.txt` / `配置我运行我.py` / `_cookies.json` 是凭证：**不要贴进聊天、不要打包外发**
- 提交只认第一次，格式没吃透的题**先在一个已废的题上试**
"""

PKG_README = """# U校园老平台 · 自动做课工具（多账号版）

> 适用：**老平台** `u.unipus.cn`（内容在 `ucontent.unipus.cn`）。不是新平台 `uai.unipus.cn`。
> 授权：Apache-2.0（见 LICENSE）。**只用于自己账号的课程学习，别传播、别外借账号。**

## 手动用法（不交给 DSH 也行）

```bat
python -m venv .venv
.venv\\Scripts\\python.exe -m pip install requests pyjwt pycryptodomex

rem 1) 建账号（也会写出 accounts/<别名>/配置我运行我.py）
.venv\\Scripts\\python.exe add_account.py me --user 手机号 --pass 密码

rem 2) 体检：能登录、能读到成绩
.venv\\Scripts\\python.exe run_week.py --account me --dry-run
.venv\\Scripts\\python.exe progress_report.py --account me

rem 3) 做题
.venv\\Scripts\\python.exe run_week.py --account me --count 11

rem 4) 补词汇/自检/简答/写作 + 复合题
.venv\\Scripts\\python.exe extra_all.py --account me
.venv\\Scripts\\python.exe extra_magic.py --account me

rem 5) 挂学习时长（只认页面在线）
.venv\\Scripts\\python.exe hang_time.py --account me --minutes 90

rem 6) 注册每周自动任务
.venv\\Scripts\\python.exe add_account.py me --tasks
```

## 两本账，分开看

| | 影响 | 谁来做 |
|---|---|---|
| 做题 | 教程成绩（70%） | run_week / extra_* |
| 页面在线 | 学习时长（30%，满 24 小时） | hang_time |

提交时上报的 `duration` **平台不收**，所以"刷题多"不等于"时长够"。

## 不做的部分

口语（跟读 / 角色扮演 / 个人陈述）、音视频上传 —— 平台现场录音评分，脚本会登记到 `pending_manual.json`。
有些口语题平台自带范文（在 `content` 的 `analysis` 里），`oral_prep.py` 可以把稿子抽出来、`tts_oral.ps1` 能合成参考音频。
"""


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    missing = []
    for f in SCRIPTS + OPTIONAL:
        src = os.path.join(HERE, f)
        if not os.path.exists(src):
            src = os.path.join(HERE, "docs", f)     # 技术笔记类文件放在 docs/ 下
        if not os.path.exists(src):
            if f in OPTIONAL:
                print("-- 跳过可选文件（按账号生成）：", f)
                continue
            missing.append(f)
            continue
        shutil.copy2(src, os.path.join(OUT, f))
    if missing:
        print("!! 缺文件：", missing)
        return 1

    ex = os.path.join(OUT, "accounts", "example")
    os.makedirs(ex, exist_ok=True)
    open(os.path.join(ex, "配置我运行我.py"), "w", encoding="utf-8").write(TEMPLATE_CFG)
    open(os.path.join(ex, "state_done.json"), "w", encoding="utf-8").write('{\n "done": {},\n "skip": {}\n}\n')
    os.makedirs(os.path.join(ex, "reports"), exist_ok=True)
    open(os.path.join(ex, "reports", ".keep"), "w").write("")

    open(os.path.join(OUT, "一句话说明.md"), "w", encoding="utf-8").write(HUMAN_MD)
    open(os.path.join(OUT, "给DSH的说明.md"), "w", encoding="utf-8").write(DSH_MD)
    open(os.path.join(OUT, "手动版说明.md"), "w", encoding="utf-8").write(PKG_README)
    shutil.copy2(os.path.join(HERE, "LICENSE"), os.path.join(OUT, "LICENSE"))

    bad = []
    for root, _, files in os.walk(OUT):
        for f in files:
            p = os.path.join(root, f)
            try:
                with open(p, encoding="utf-8-sig") as stream:
                    sensitive = contains_sensitive_text(stream.read())
            except (OSError, UnicodeError):
                print("!! 文件无法完整扫描，已中止压缩：", os.path.relpath(p, OUT))
                return 1
            if sensitive:
                bad.append(os.path.relpath(p, OUT))
    if bad:
        print("!! 发现敏感内容，已中止压缩：")
        for filename in bad:
            print("   ", filename)
        return 1

    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(OUT):
            for f in files:
                p = os.path.join(root, f)
                z.write(p, os.path.join("UxiaoyuanKit", os.path.relpath(p, OUT)))
    print(f"打包完成：{ZIP}（{os.path.getsize(ZIP)} 字节，{len(SCRIPTS)} 个脚本）")
    for f in sorted(os.listdir(OUT)):
        print("  ", f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
