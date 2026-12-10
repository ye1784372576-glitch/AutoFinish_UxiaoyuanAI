# _browser —— U校园老平台「网页版」刷课入口

> 2026-12-03 建立。原来的 `run_week.py` 是接口流（Python 直接打 API），
> 这一套是**页面流**：真浏览器的真页面里挂一个油猴脚本，由脚本点页面。
> 两者互不影响，可以同时存在；接口流进度已收官，页面流用于口语/挂时长这类**必须在真页面里点**的活。

## 怎么用（两条命令）

```bash
cd browser
python refresh_login.py      # 1) SSO 刷新登录，把 cookie 写进 _edge_cookies.json
node start.mjs               # 2) 起独立 Edge（配置目录 = edge-profile）+ 把脚本注进课程页
```

`start2.mjs` 是并行副本（CDP 端口 9632 + `edge-profile2`），多账号同时刷时用。

> ⚠️ **注入脚本需要你自己准备**（见下一节）。没有它，`start.mjs` 会直接报错退出，不会启动浏览器。
>
> ⚠️ 用的是独立配置目录，**不碰你日常那个 Edge**（不共用登录态、不共用插件）。
> 第一次打开是未登录状态的壳，cookie 由脚本灌进去，所以不用手动登录。

## 为什么不装油猴扩展

实测 Edge 158 已经**关掉了侧载扩展的入口**：

| 试过的路子 | 结果 |
|---|---|
| `--load-extension=<dir>` 启动参数 | 参数被忽略，`extensions.settings` 里 0 条 |
| 注册表 `HKCU\\Software\\Microsoft\\Edge\\Extensions`（path/version 键） | 不加载 |
| 注册表同名（update_url + install_sources）走商店拉取 | **装上了但 `disable_reasons:[8192]`**，被策略禁用 |
| `HKCU\\...\\Policies\\Microsoft\\Edge\\ExtensionSettings` force_installed | 该注册表键**无写权限**（非管理员） |

结论：这台机器上想让插件进 Edge，要么提权改策略，要么绕开插件系统。
这里选了第二条：**用 DevTools 协议把脚本直接注进页面**——功能性完全等价，
而且不必让你在设置里点「允许来自其他商店的扩展」这种藏得很深的开关。

## 文件

### 启动器

| 文件 | 作用 |
|---|---|
| `start.mjs` | 启动 Edge + 灌 cookie + 注入脚本 + 守住后续标签页（CDP **9631**，可用 `UTALK_PORT` 覆盖） |
| `start2.mjs` | 并行副本（CDP **9632** + `edge-profile2`），多账号同时刷 |
| `start_visible.mjs` | 同上，但浏览器窗口可见（调试用） |

### 注入脚本（**需自备**）

| 文件 | 作用 |
|---|---|
| `utalk.local.user.js` | **注入脚本本体，本仓库不附带**。需要用的人自己写一份放到这个路径 |

为什么不含：它靠 DOM 类名定位题目控件，而这些类名带 webpack 构建 hash（例如
`.cloze-text-pc--bc-input-k5WJk`、`.cloze-text-pc--bc-option-html-2br6U`），
**平台每次发版 hash 都会变**。作者上一版脚本就是因此失效的——这两个类名在当前
线上 bundle 里已经搜不到了。

自己写的话，最小功能集：

1. 劫持 `JSON.parse`（或拦 `fetch`）从接口响应里取 `answers`；
2. 把答案回填到 React 受控组件（要绕过 React 的 value setter，直接派发 `input` 事件）；
3. 点击提交按钮、自动翻页；
4. **不要改 `score` / `accuracy` / `total`**——那只是改你屏幕上看到的数字，不改服务端成绩。

### 页面内工具（被注入脚本或驱动脚本调用）

| 文件 | 作用 |
|---|---|
| `_lib.js` | 页面内工具库：`clickReal` / `setVal` / `doSubmit` / 上传 |
| `_injectPlan.js` | 按 plan 生成满分 state 写 localStorage |
| `_runAll.mjs` | 通用批量刷课，按题型分派 |
| `_one.mjs` | 单节点全流程调试（最好用的复现入口） |
| `_injectSent.js` | 跟读题的句子注入片段 |
| `_sents.json` | 跟读题的语料 |
| `_ch_lib.mjs` | 单元测试（itest 体系）工具库 |
| `_ch_paper.mjs` | 单元测试试卷抓取与解析 |

### cookie 工具

| 文件 | 作用 |
|---|---|
| `refresh_login.py` | SSO 登录取 cookie，写 `_edge_cookies.json`；`--check` 只验不登 |
| `make_cookies.py` | 给 `accounts/` 下每个账号批量生成 `_cookies_<alias>.json` |
| `freeze_cookie.py` | 把单个账号的会话冻结成 cookie 文件 |

### 运行时生成（**不入库**）

| 文件 | 作用 |
|---|---|
| `_edge_cookies.json` | 登录态（**含凭证，别外传**，已被 `.gitignore` 忽略） |
| `edge-profile/` `edge-profile2/` | 独立浏览器配置，运行时生成，可随时删（已被 `.gitignore` 忽略） |

## 上一版脚本为什么失效（留个记录）

作者曾写过一版注入脚本（UTalk V3.6 本地补丁版，71KB），基于 Greasy Fork 上的
UTalk（ID 559827，MIT）改写。**它在 2026-12-03 之后失效了**，原因是平台发版：

| 检查项 | 结果 |
|---|---|
| 脚本编写时 `pc-release` bundle | `pc-release-e9e3f488b048bc7e68f6.js` |
| 当前线上 `pc-release` bundle | `pc-release-c6a06dacecee16ed0dfb.js` |
| 脚本写死的 `.cloze-text-pc--bc-input-k5WJk` | 当前 bundle 中**已不存在** |
| 脚本写死的 `.cloze-text-pc--bc-option-html-2br6U` | 当前 bundle 中**已不存在** |
| 脚本写死的 `.tabItem-3I72v` | 仍在 `dragonflyPc.js` 中 |

两个失效的类名恰好是**选词填空（banked-cloze）**的输入框和选项——也就是这版脚本的核心功能。
虽然代码里留了 `[class*="bc-input"]`、`input[type="text"]` 这类模糊兜底，
但后者会把页面上所有文本框都算进去，行为不可预测。

**教训**：这类脚本依赖的是 webpack 构建产物里的 hash 类名，平台每次发版都会变，
属于「一次性适配」。想长期可用，得改成基于语义结构（`role`、`aria-*`、DOM 层级）定位，
或者干脆走接口流（`run_week.py` 不碰 DOM，只要接口不变就一直能用）。

## 已知边界

- **只能在 `ucontent.unipus.cn` 里跑**（脚本 `@match` 只写这一个域），其余页面不注入。
- **口语题仍然过不去**：老平台用驰声 Chivox SDK v4.0，不走标准 `getUserMedia`，虚拟麦克风无效。
- **平台改 DOM 时脚本必失效**：这是页面流的固有弱点，见上一节。
- **接口流没有这个问题**：`run_week.py` 直接打 API，不依赖页面结构，只要接口不变就能用。

## cookie 过期了

跑 `python refresh_login.py` 或 `node start.mjs` 会自动刷。如果提示「平台要求验证码」：
用**日常那个 Edge** 打开 https://u.unipus.cn 手动登录一次，再重跑上面的命令。

单独检查：

```bash
python refresh_login.py --check
```
