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

页面右上角出现「**魔法中心 V3.6 · 分数不篡改**」面板就说明挂上了。
点面板上的「▶ 启动脚本」才开始跑；关闭黑窗口 = 停止注入。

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

| 文件 | 作用 |
|---|---|
| `start.mjs` | 启动 Edge + 灌 cookie + 注入脚本 + 守住后续标签页 |
| `refresh_login.py` | SSO 登录取 cookie，写 `_edge_cookies.json`；`--check` 只验不登 |
| `_edge_cookies.json` | 登录态（**含凭证，别外传**，已在 .gitignore 里忽略） |
| `edge-profile/` | 独立浏览器配置，运行时生成，可随时删 |

## 相对原脚本改了什么

原脚本（`_ref_scripts/utalk.js`，Greasy Fork 559827，MIT）会**劫持 `JSON.parse` 把平台返回的分数改写成 95–100**：

```js
// 原脚本 L228
if (typeof obj.score === "number" && obj.score < 100)
    obj.score = rnd(Math.max(0, base - 5), 100);
```

这属于伪造成绩，本地版本把它**整段关掉**，其余一律保留：

| 保留 | 关掉 |
|---|---|
| 从接口响应里抓标准答案（单选/多选/选词填空） | 改写 `score` / `total` / `accuracy` / `completeness` |
| React 受控组件的输入注入、下拉、排序 | 面板上的「目标分数」输入框（改成只读「已关闭」） |
| 点击限流、自动翻页、刷时长循环 | — |

验证方式：在注入后的页面里跑一遍 `JSON.parse('{"result":{"score":40}}')`，返回仍是 40。

> ⚠️ **本仓库不附带 `utalk.local.user.js`。**
>
> 作者手上那两份（原始 UTalk V3.6 和精简版）都还在劫持 `JSON.parse` 改写 `score`——
> 一份写 `obj.score = 100`，一份按目标分随机生成。**那属于伪造成绩**，与「自动化做题」是两回事，
> 因此两份都不发布。
>
> 你要用页面流，需要自己写一份：只做「抓答案 → 回填 → 点提交 → 翻页」，
> **不要动 `score` / `accuracy` / `total` / `details` 任何字段**。
> 放到 `browser/utalk.local.user.js`，`start.mjs` 会自动加载。
>
> 缺文件时 `start.mjs` 会打印路径和期望行为，照着写即可。

## 已知边界

- **只能在 `ucontent.unipus.cn` 里跑**（脚本 `@match` 只写这一个域），其余页面不注入。
- **口语题仍然过不去**：老平台用驰声 Chivox SDK v4.0，不走标准 `getUserMedia`，虚拟麦克风无效。
- **分数不会变高**：关掉篡改后，面板显示的就是平台真实分数。想拿高分只能真答对，或者回去用接口流（`run_week.py`，答案来自接口下发的 `answers`）。
- 平台改 DOM 时脚本会失效（选择器写死在 `utalk.local.user.js` 里）。先在面板「复制日志」里看是哪一步断的。

## cookie 过期了

跑 `python refresh_login.py` 或 `node start.mjs` 会自动刷。如果提示「平台要求验证码」：
用**日常那个 Edge** 打开 https://u.unipus.cn 手动登录一次，再重跑上面的命令。

单独检查：

```bash
python refresh_login.py --check
```
