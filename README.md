# U校园老平台自动刷课工具（AutoFinish_UxiaoyuanAI）

> **免责声明（先读这段）**
> 本项目仅供**个人学习、协议研究与自动化技术交流**使用。使用本工具可能违反 U 校园（Unipus）平台的服务条款，
> 并可能导致**账号被封禁、成绩被清零**。作者不对任何直接或间接后果负责。
> **不要**用它代替真实的英语学习，也**不要**用于任何商业目的（见 [LICENSE](LICENSE)，PolyForm Noncommercial 1.0.0）。

---

## 这是什么

针对 **U 校园老平台**（`u.unipus.cn` / 内容层 `ucontent.unipus.cn`，edX 系）的一套自动化脚本：
登录 → 拉课程结构 → 判断每个 leaf 任务是否已完成 → 取答案 / 解密 → 组装提交体 → 提交 → 复核进度。

它**不是** AI 版（`uai.unipus.cn`）工具，两套平台的接口、题型、提交体完全不同，不要混用。

## 两条技术路线

| 路线 | 入口 | 做什么 | 依赖 |
|---|---|---|---|
| **接口流** | `run_week.py` | 直接打平台 API：客观题（单选/多选/填空/排序/改错/翻译）、纯内容进度上报 | Python + requests + pycryptodomex |
| **页面流** | `browser/start.mjs` | 起一个独立 Edge，用 CDP 把脚本注入真页面，点 DOM 完成口语/简答/上传这类必须在页面里做的题 | Node.js + 本机 Edge |

两条路线互不干扰，可以同时存在：接口流负责能算的题，页面流负责只能在页面里点的题。

## 目录结构

```text
AutoFinish_UxiaoyuanAI/
├── README.md              本文件
├── LICENSE                PolyForm Noncommercial License 1.0.0
├── NOTICE                 Required Notice（协议要求随附）
├── .gitignore             挡账号数据 / cookie / venv
├── accounts/example/      账号配置模板（真实账号目录不入库）
├── browser/          16 个  页面流：CDP 注入 + 注入脚本 + cookie 工具
├── docs/              4 个  逆向技术笔记（探测报告 / 口语方案 / 探测脚本）
├── scripts/           2 个  冒烟测试 + 语法检查
└── *.py              33 个  接口流（根目录平铺）
```

根目录平铺着 **33 个 `.py`**（接口流），全部围绕 `run_week.py` 里的 `Runner` 类工作。按职责分组：

### 核心链路

| 文件 | 职责 |
|---|---|
| `run_week.py` | **唯一执行器**。`Runner` 类 = 登录 → 拉目录 → 判完成 → 取题/答案 → 取判分规则 → 提交 → 报进度 |
| `acc.py` | 账号目录解析（`--account` / `UACC` / 默认），一套代码 + 每号一份数据 |
| `annotator.py` | 本地签发 `x-annotator-auth-token`（HS256），免去手动复制 cURL |
| `alock.py` | 账号级单实例锁，防止两个进程同时刷同一个号 |

### 跑与调度

| 文件 | 职责 |
|---|---|
| `pipeline.py` | 单账号全套流水线：等空闲 → run_week → extra_all → extra_magic → fill_manual |
| `weekly_job.py` | 每周定时轮：跑一轮 → 汇总 → 写报告 + 桌面通知 |
| `run_weekly.cmd` | 启动器：跑一个账号的每周轮（`run_weekly.cmd [别名]`） |
| `run_hang.cmd` | 启动器：挂课程页时长（`run_hang.cmd [别名] [分钟]`） |
| `bootstrap.py` | 一条命令装好环境并体检（建 venv、解析 cURL、从浏览器历史补课程号） |
| `add_account.py` | 新增账号：建目录 + 复制配置 + 可选注册计划任务 |
| `setup_wizard.py` | 不用 AI 的一键安装向导 |
| `一键安装.cmd` | Windows 双击入口：检查 Python → 建 venv → 装依赖 → 跑向导 |
| `register_hang_task.ps1` | 注册挂机计划任务（配合 `run-hidden.vbs` 无窗口运行） |

### 补题（`extra_*`）

| 文件 | 职责 |
|---|---|
| `extra_all.py` | 批量补词汇卡 / 出口问卷 / 简答 / 写作，依赖 `_skiptypes.json` |
| `extra_magic.py` | 批量补复合题（`magic_*`，多个子卡片组合） |
| `extra_text.py` | 文本类题目的提交体构造器，被 `extra_all.py` 调用 |

> 这两个 `extra_*` 读的是**按账号生成**的 `accounts/<alias>/_skiptypes.json`（由 `analyze_skipped.py` 产出）。

### 挂机与看门狗

| 文件 | 职责 |
|---|---|
| `hang_time.py` | 挂课程页时长，`--target-24h` 冲满 24 小时学时 |
| `watch_hang.py` | 看门狗：检测挂机进程还在不在，掉了自动拉起 |
| `_hb_hang.mjs` | 心跳/保活脚本，配合挂机使用 |
| `run-hidden.vbs` | 纯 ASCII 的无窗口启动器（计划任务用，不抢前台） |
| `UxiaoyuanDashboard.vbs` | 开机静默启动本地看板（GBK 编码，wscript 按 ANSI 读） |

### 认证与 cookie

| 文件 | 职责 |
|---|---|
| `grab_edge_cookies.py` | 从 Edge cookie 库直接抽 unipus 会话 |
| `grab_cookies_to_account.py` | 把抽出的会话写成账号的 `cookie_curl.txt` |
| `browser/refresh_login.py` | SSO 登录取 cookie，写 `_edge_cookies.json`；`--check` 只验不登 |
| `browser/make_cookies.py` | 给 `accounts/` 下每个账号生成 `_cookies_<alias>.json` |
| `browser/freeze_cookie.py` | 把当前会话冻结成单个账号的 cookie 文件 |

### 只读核查（不改平台状态）

| 文件 | 职责 |
|---|---|
| `progress_report.py` | **唯一裁判**：必修完成数 / 教程成绩 / 学习时长 / 总分 |
| `audit_progress.py` | 全量清点远端完成状态，产出 `_audit.json` |
| `rebuild_state.py` | 用 `_audit.json` 重建 `state_done.json`（远端是唯一真相） |
| `unit_status.py` | 按单元列出：已做 / 可自动待做 / 脚本跳过 |
| `analyze_skipped.py` | 把跳过项按可做性分类，产出 `_skiptypes.json` |
| `doctor.py` | 环境自检，30 秒出结论，专治「看起来在跑其实没干活」 |
| `fetch_account.py` | 抓单账号真实数据，输出一行 JSON |

### 补漏与调试

| 文件 | 职责 |
|---|---|
| `fill_manual.py` | 给平台没给参考答案的简答补一段文字（只求完成，不求分） |
| `mark_pending.py` | 把「要真人发声 / 要真文件」的必修题登记为待办并先跳过 |
| `probe_submit.py` | 在**已废弃**的 leaf 上试答案编码，反推多选/填空的正确格式 |
| `make_package.py` | 打包给同学（含敏感串检查，缺可选文件不报错） |
| `_probe_required_map.py` | 只读拉取每个 leaf 的 `flowStrategy.required`，产出 `_required_map.json` |
| `_probe_required.py` | 只读探针：判断「必修」口径（口语算不算必修） |

### 口语素材

| 文件 | 职责 |
|---|---|
| `oral_prep.py` | 把口语题整理成 `accounts/<alias>/oral/*.md` 素材 |
| `make_oral_folder.py` | 生成口语练习文件夹（含脚本与音频） |
| `tts_line.ps1` | 单句 TTS，**不限字数**（口语短句用它） |
| `tts_oral.ps1` | 口语整段 TTS，有「<40 词跳过」门槛 |

### 看板（可选，与主线不耦合）

`dashboard.py` / `dashboard_data.py` / `dashboard.html` / `dashboard_server.js`

启动方式：`python dashboard.py`，浏览器开 `http://127.0.0.1:8777`。看板挂了不影响刷课。

### 数据流

```text
accounts/<alias>/配置我运行我.py   ← 唯一输入（手填）
        ↓
    run_week.py                    ← 唯一执行器
        ↓
accounts/<alias>/state_done.json   ← 唯一状态（{done: {}, skip: {}}）
        ↓
   progress_report.py              ← 唯一裁判（只读，从平台拉真实数据）
```

其余脚本都是围绕这四个东西的辅助：装环境、加号、体检、审计、补漏、看板。
`state_done.json` 坏了不用手修——`rebuild_state.py` 从 `_audit.json` 重建，
`audit_progress.py` 再从平台全量重拉。

### 技术笔记（`docs/`）

| 文档 | 内容 |
|---|---|
| [docs/probe-report.md](docs/probe-report.md) | 老平台只读探测报告：登录链路、10 个接口清单、374 个任务的题型分布 |
| [docs/virtual-mic-notes.md](docs/virtual-mic-notes.md) | 口语题虚拟麦克风方案与**失败结论**（Chivox SDK 不走标准 getUserMedia） |
| [docs/probe_unipus_old.py](docs/probe_unipus_old.py) | 探测脚本，内建只读红线：非 GET 一律拒绝 |

### 页面流文件（`browser/`）

| 文件 | 职责 |
|---|---|
| `start.mjs` | 起 Edge + 灌 cookie + 注入脚本（CDP 9631） |
| `start2.mjs` | 并行副本（CDP 9632 + `edge-profile2`），多账号同时刷 |
| `start_visible.mjs` | 同上，但浏览器窗口可见（调试用） |
| `utalk.local.user.js` | 注入脚本本体，**本仓库不附带**（需自备，见下文） |
| `_lib.js` | 页面内工具库：clickReal / setVal / doSubmit / 上传 |
| `_injectPlan.js` | 按 plan 生成满分 state 写 localStorage |
| `_runAll.mjs` | 通用批量刷课，按题型分派 |
| `_one.mjs` | 单节点全流程调试（最好用的复现入口） |
| `_injectSent.js` / `_sents.json` | 跟读题的句子注入片段与语料 |
| `_ch_lib.mjs` / `_ch_paper.mjs` | 单元测试（itest 体系）专用 |
| `README.md` | 页面流的详细说明（含「为什么不用油猴扩展」） |

### 脚本工具（`scripts/`）

| 文件 | 职责 |
|---|---|
| `smoke-test.ps1` | 冒烟测试：五组检查，不登录不提交，不启动浏览器 |
| `check_syntax.py` | 全部 `.py` 编译检查（冒烟测试调用它） |

## 快速开始（接口流）

### 1. 环境

Python 3.10 或更新版本。

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install requests pyjwt pycryptodomex
```

> 注意导入名是 `Cryptodome`（包名 `pycryptodomex`），不是 `Crypto`。

### 2. 账号配置

复制模板并填写自己的账号：

```bash
mkdir accounts\me
copy accounts\example\配置我运行我.py accounts\me\配置我运行我.py
```

`配置我运行我.py` 里至少要填：

```python
ACCOUNT_USERNAME = "你的手机号"
ACCOUNT_PASSWORD = "你的密码"
```

可选：`COURSE_KEY` / `CLASS_ID`（不是默认那门课时才需要）、`AI_API_KEY`（要让 AI 现写简答时才需要）。

### 3. 跑

```bash
set UACC=me
.venv\Scripts\python.exe -u -X utf8 run_week.py --count 25 --dry-run   # 先空跑看要做什么
.venv\Scripts\python.exe -u -X utf8 run_week.py --count 25             # 真跑
.venv\Scripts\python.exe -u -X utf8 progress_report.py                 # 对账
```

已完成的任务写进 `accounts/<alias>/state_done.json`，重跑自动跳过。

## 首次运行要自己生成的 3 个文件

仓库里**没有**这三个文件，它们都跟具体账号/课程绑定，必须自己跑一遍生成：

| 文件 | 生成方式 | 谁需要它 |
|---|---|---|
| `accounts/<alias>/配置我运行我.py` | 复制 `accounts/example/` 后填账号密码 | 所有脚本 |
| `accounts/<alias>/state_done.json` | 首次跑 `run_week.py` 自动创建 | 断点续跑 |
| `_required_map.json` | `python _probe_required_map.py` | `progress_report.py` / `mark_pending.py` / `dashboard_data.py` |

`_required_map.json` 是「这个账号这门课里哪些题算必修」的名单，每个人不一样，所以不随仓库发布。
缺它时相关脚本会直接告诉你该跑哪条命令，不会抛 `FileNotFoundError`。

> 第一次跑 `_probe_required_map.py` 前，它需要 `_course_struct.json`（课程结构快照）。
> 没有的话先跑一次 `run_week.py --dry-run`，它会从平台拉下来。

## 页面流（口语 / 简答 / 上传）

```bash
cd browser
python refresh_login.py   # 先刷 cookie
node start.mjs            # 起独立 Edge（独立 profile，不碰日常浏览器）+ 注入脚本
```

> ⚠️ **注入脚本不随仓库提供。**
>
> 页面流需要一个 `browser/utalk.local.user.js` 把脚本注入页面，这个文件需要你自己准备。
> 原因是它依赖页面的 DOM 类名，而这类名带 webpack 构建 hash（如 `k5WJk`、`2br6U`），
> **平台每次发版都会变**——作者上一版脚本已因此失效（这两个类名在当前 bundle 里已消失）。
>
> 缺文件时 `start.mjs` 会打印它期望的路径和脚本应具备的行为，照着写即可：
> 抓答案 → 回填 → 点提交 → 翻页，**不改 `score` / `accuracy` / `total`**。
>
> 提示：接口流（`run_week.py`）不依赖这个脚本，可独立工作。

细节见 [browser/README.md](browser/README.md)。

## 已打通的链路（技术笔记）

1. **登录**：SSO `POST /sso/0.1/sso/login` 拿 `openid` + `jwt`；被滑块拦住时返回 `1506`，此时改用浏览器导出的 cURL。
2. **课程结构**：`GET /course/api/course/<course_id>/default`，返回的 `course` 字段是字符串，需再 `json.loads`。
3. **完成判定**：`GET /course/api/v2/course_progress/<course>/<unit>/<open_id>/default`，`state.pass==1 && state.pass2==1 && state.perm==1`。
4. **读题/答案**：`GET /course/api/v3/content/<course>/<leaf>/default`、`/v3/answer/...`，返回体 AES-ECB 加密，`key = "1a2b3c4d" + k`，密文前缀 `unipus.` + hex。
5. **判分规则**：`GET /course/api/pc/summary/<course>/<leaf>/default` 的 `rules`——单选/填空/下拉是 `eq`/`in`（字符串），**多选是 `contain`（必须是数组）**。
6. **提交**：`POST /course/api/v3/submit/<course>/<leaf>/`，body 里 `state` 是 JSON **字符串**，`answers[].user_answer.answer` 按上面规则区分字符串/数组。
7. **纯内容**：`POST /api/mobile/user_group/<course>/<leaf>/progress/v2/` 带 `duration`，score 恒空即算完成。

### 踩过的坑

- 多选传字符串 → 回执 `code=0` 但**判 0 分且锁定**；传数组给单选/填空 → `code=130005`，不落记录，安全。
- 平台**只记录第一次作答的分数**，重复提交不会改分——所以任何没吃透的题型，先用废 leaf 试。
- `u.unipus.cn` 与 `ucontent.unipus.cn` 是两套 cookie 域，不能塞进同一个 `requests.Session`。
- Windows 脚本编码：`.ps1` 含中文必须 UTF-8 带 BOM；`.cmd` 含中文要加 `chcp 65001`；`.vbs` 走 GBK。

## 冒烟测试（推荐先跑）

拿到仓库后先跑一遍，确认文件、依赖、语法、入口都没问题：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\smoke-test.ps1 -Install
```

`-Install` 会顺带建 `.venv` 并装依赖。它**不登录、不提交、不碰平台数据、不启动浏览器**，只检查能不能启动。
输出形如 `结果：PASS 33 / FAIL 0 / SKIP 0`，有任何 FAIL 会以退出码 1 结束。

## 常见问题

**登录返回 1506（要滑块验证码）？** 用日常浏览器手动登录一次，再把任一 `ucontent.unipus.cn` 的请求「复制为 cURL」存成文件，走 `bootstrap.py --curl-file`。

**cookie 过期？** 接口流重新走一次 SSO；页面流跑 `browser/refresh_login.py` 或直接 `node start.mjs`。

**能不能拿高分？** 不能靠重复提交。分数取决于第一次作答是否正确，工具做的是「把没做的做完」，不是「把做错的改对」。

**跑 progress_report.py 报「缺少 _required_map.json」？** 那不是 bug，这个文件按账号生成，见上文「首次运行要自己生成的 3 个文件」。

**我只有接口流需求，能不装 Node 吗？** 能。Node 只被 `browser/` 页面流用到，接口流纯 Python。

## 协议

本项目采用 [PolyForm Noncommercial License 1.0.0](LICENSE)（非商业许可）：

- ✅ 个人学习、研究、实验、兴趣爱好使用
- ✅ 教育机构、公益组织、政府机构使用
- ✅ 修改、分发（须附带本许可与 Required Notice）
- ❌ 任何商业用途（售卖、付费服务、商业产品集成等）

## 不要做的事

- 不要用于商业目的。
- 不要把别人的账号密码填进来。
- 不要在考试、单元测试（`uexercise.unipus.cn`）里用——那属于作弊，不在本项目目标内。
- 不要用它代替真实的英语学习。工具能刷完进度，但刷不出听力。

## 致谢

- [Zzj-klwgxdz/UnipusAI](https://github.com/Zzj-klwgxdz/UnipusAI)：`x-annotator-auth-token` 的签发算法与参数最初由该项目公开，本仓库只是重新实现了 Python 版。
- [YSJohnson/UnipusAI-Helper](https://github.com/YSJohnson/UnipusAI-Helper)：AI 版（`uai.unipus.cn`）的另一条路线，与本项目互补。


