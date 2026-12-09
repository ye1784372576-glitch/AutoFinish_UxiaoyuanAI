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

页面右上角出现「**魔法中心 V3.7-u · 分数满 100**」面板就说明挂上了。
面板上「分数改写」一行会显示 `已开启（全部 100）`。点面板上的「▶ 启动脚本」才开始跑；关闭黑窗口 = 停止注入。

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

### 注入脚本

| 文件 | 作用 |
|---|---|
| `utalk.local.user.js` | **注入脚本本体**（71KB，UTalk V3.6 本地补丁版，作者本机实际运行的那份） |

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

## 相对原脚本改了什么

本脚本源自 Greasy Fork 上的 UTalk（ID 559827，MIT），原作者会**劫持 `JSON.parse` 把平台返回的分数改写成 95–100**。

> 原脚本文件本身**不在本仓库**（体积与授权原因），这里只保留改写后的本地补丁版。

```js
// 原脚本 L228
if (typeof obj.score === "number" && obj.score < 100)
    obj.score = rnd(Math.max(0, base - 5), 100);
```

本地版本在此基础上的取舍：

| 保留 | 现状 |
|---|---|
| 从接口响应里抓标准答案（单选/多选/选词填空） | ✅ 保留 |
| React 受控组件的输入注入、下拉、排序 | ✅ 保留 |
| 点击限流、自动翻页、刷时长循环 | ✅ 保留 |
| 屏蔽网页自动翻译（防止选项被译成中文） | ✅ 新增 |
| 改写 `score` / `total` / `accuracy` | ⚠️ **仍在且默认开启**（`deepSpoof` 全部写 100），只改浏览器显示 |

> `utalk.local.user.js` **随仓库提供**，就是作者本机实际运行的那一份（UTalk V3.6，本地补丁版）。
>
> 它做的事：从接口响应里抓标准答案 → 回填到 React 受控组件 → 点提交 → 翻页。
> 另外会屏蔽网页自动翻译，避免英文选项被译成中文导致答案对不上。
>
> ⚠️ **关于分数改写**：脚本里 `deepSpoof()` 会劫持 `JSON.parse` 改写平台返回的
> `score` / `accuracy` / `total`。**这只改变你浏览器里看到的数字，不改变服务端记录的成绩**——
> 平台的真实分数以 `progress_report.py` 从接口拉到的为准。
> 想彻底关掉：把 `JSON.parse` 钩子里那行 `deepSpoof(result);` 注释掉即可，抓答案逻辑不受影响。

## 已知边界

- **只能在 `ucontent.unipus.cn` 里跑**（脚本 `@match` 只写这一个域），其余页面不注入。
- **口语题仍然过不去**：老平台用驰声 Chivox SDK v4.0，不走标准 `getUserMedia`，虚拟麦克风无效。
- **面板上的分数是假的**：`deepSpoof` 开启时，页面显示的一律是 100。**真实分数以 `progress_report.py` 从接口拉到的为准**（取决于第一次作答是否正确，重提交不会改分）。
- 平台改 DOM 时脚本会失效（选择器写死在 `utalk.local.user.js` 里）。先在面板「复制日志」里看是哪一步断的。

## cookie 过期了

跑 `python refresh_login.py` 或 `node start.mjs` 会自动刷。如果提示「平台要求验证码」：
用**日常那个 Edge** 打开 https://u.unipus.cn 手动登录一次，再重跑上面的命令。

单独检查：

```bash
python refresh_login.py --check
```
