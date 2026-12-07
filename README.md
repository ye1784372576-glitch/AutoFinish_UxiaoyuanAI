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
.
├── run_week.py            批量推进器（--count / --leaf / --dry-run，断点续跑、熔断、单实例锁）
├── acc.py                 多账号：一套代码 + accounts/<alias>/ 一份数据
├── annotator.py           本地签发 x-annotator-auth-token（HS256）
├── progress_report.py     只读对账：必修完成数 / 教程成绩 / 学习时长 / 总分
├── audit_progress.py      只读全量清点，产出 _audit.json
├── rebuild_state.py       用 _audit.json 重建 state_done.json（远端为唯一真相）
├── doctor.py              体检：依赖、cookie、课程结构、账号目录
├── add_account.py         新增账号（建目录 + 可选注册计划任务）
├── fill_manual.py         给平台没给参考答案的简答补一段文字（只求完成，不求分）
├── dashboard.py           本地看板（可选）
├── browser/               页面流：CDP 注入、cookie 刷新、批量刷页面题
├── accounts/example/      账号配置模板（真实账号目录不入库）
└── LICENSE                PolyForm Noncommercial License 1.0.0
```

## 快速开始（接口流）

### 1. 环境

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

## 页面流（口语 / 简答 / 上传）

```bash
cd browser
node start.mjs        # 起独立 Edge（独立 profile，不碰日常浏览器）+ 注入脚本
```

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

## 常见问题

**登录返回 1506（要滑块验证码）？** 用日常浏览器手动登录一次，再把任一 `ucontent.unipus.cn` 的请求「复制为 cURL」存成文件，走 `bootstrap.py --curl-file`。

**cookie 过期？** 接口流重新走一次 SSO；页面流跑 `browser/refresh_login.py` 或直接 `node start.mjs`。

**能不能拿高分？** 不能靠重复提交。分数取决于第一次作答是否正确，工具做的是「把没做的做完」，不是「把做错的改对」。

## 协议

本项目采用 [PolyForm Noncommercial License 1.0.0](LICENSE)（非商业许可）：

- ✅ 个人学习、研究、实验、兴趣爱好使用
- ✅ 教育机构、公益组织、政府机构使用
- ✅ 修改、分发（须附带本许可与 Required Notice）
- ❌ 任何商业用途（售卖、付费服务、商业产品集成等）

## 致谢

- [Zzj-klwgxdz/UnipusAI](https://github.com/Zzj-klwgxdz/UnipusAI)：`x-annotator-auth-token` 的签发算法与参数最初由该项目公开，本仓库只是重新实现了 Python 版。
- [YSJohnson/UnipusAI-Helper](https://github.com/YSJohnson/UnipusAI-Helper)：AI 版（`uai.unipus.cn`）的另一条路线，与本项目互补。

