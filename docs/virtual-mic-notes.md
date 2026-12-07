# 口语题虚拟麦克风方案（2026-12-03 移植）

> 来源：`https://github.com/YSJohnson/UnipusAI-Helper`（AGPL-3.0）。
> 只借鉴**机制思路并重写**，未直接拷贝源码文件。

## 为什么换方案

旧方案（VB-Cable 虚拟声卡 + 外放拾音）**实测失败**：
平台录音控件在虚拟设备上 `audio_time = 0.0`，驰声评分直接 0 分。
根因不在线路（页内 `getUserMedia` 测同一线路 RMS 0.26 正常），而在**平台侧拿到的设备类型**。

## 新方案：页面内伪造 getUserMedia

在页面 JS 上下文里劫持 `navigator.mediaDevices.getUserMedia`，
用 WebAudio 的 `AudioBuffer` + `createMediaStreamDestination()` 返回一条**真正的 MediaStream**。

```
平台调用 getUserMedia({audio:true})
        ↓（被劫持）
window.__ucRec.armed && 有音频 → 返回 AudioContext 生成的 MediaStream
        ↓
平台录音控件收到 readyState=live 的 audio track → 正常采到声音 → 有 audio_time → 有分
```

关键点：**不需要系统虚拟声卡，不需要外放拾音**。

## 三个文件

| 文件 | 作用 |
|---|---|
| `_vm_hook.js` | 注入脚本本体（IIFE，挂 `window.__ucRec`）。必须 document-start 注入 |
| `_oral_vmic.mjs` | 驱动器：CDP 注入 → 取原声/合成 → 喂麦克风 → 点录音 → 等分 |
| `_oral_tts.mjs` + `tts_line.ps1` | 无原声时的 TTS 兜底（Windows SAPI / Zira，离线） |

## 用法

```bash
# 干跑：只看页面状态与注入是否成功，不录音
node _oral_vmic.mjs "<跟读页URL>" --dry

# 正式：逐句录音（有原声用原声，没有则 TTS）
node _oral_vmic.mjs "<跟读页URL>" --account <alias>

# 只做 3 句、从句 2 开始
node _oral_vmic.mjs "<URL>" --from 2 --only 3
```

## 已实测通过的部分（2026-12-03）

- ✅ `_vm_hook.js` 注入成功：`window.__ucRec` 存在
- ✅ WAV 解码：`loadAudioBytes` 返回 `{ok:true, dur:1.8, srcDur:1, sr:48000}`
- ✅ `getUserMedia` 返回真轨：`{tracks:1, label:"MediaStreamAudioDestinationNode", ready:"live"}`
- ✅ 短句 TTS：`tts_line.ps1` 合成 183,896 bytes
- ⬜ **未验证**：真机上点录音 → 平台出分（需要有效 cookie + 未完成的跟读题）

## 坑

1. **必须 document-start 注入**：用 `Page.addScriptToEvaluateOnNewDocument`，
   普通 `Runtime.evaluate` 太晚，平台已经取过 getUserMedia。
2. **`tts_oral.ps1` 不能用于口语题**：它有 `words < 40 → skip` 的门槛，
   而跟读/口语句子基本都在这条线以下。改用 `tts_line.ps1`（不限字数）。
3. **TTS 走 base64 注入**，不要让页面去 fetch 本地文件（CORS 会挡）。
4. **`arm(false)` 必须放在 finally**：不然真实麦克风一直被劫持，后续题目会拿到空流。
5. 平台原声 URL 优先从**当前高亮句**取，取不到才回退到页面第一个 audio。

## 与参考项目的差异

参考项目是**完整重写整个 U 校园流程**（油猴脚本，几十个文件）。
我们只移植**口语录音这一块**，接到现有的 Python/CDP 流程里，
其余（客观题提交、挂时长）仍走原有 `run_week.py` / `hang_time.py`。
## 2026-12-03 追加：老平台实测失败结论（重要，别再试这个方向）

### 一、虚拟麦克风在老平台无效

在真实跟读页（`u2g78`）实测：

| 检查项 | 结果 |
|---|---|
| hook 注入 | ✅ 成功（`window.__ucRec` 存在） |
| 喂音频解码 | ✅ `{ok:true, dur:1.8, srcRate:48000}` |
| `getUserMedia` 返回 | ✅ `{tracks:1, label:"MediaStreamAudioDestinationNode", ready:"live"}` |
| **点录音后** | ❌ 弹「**录音机初始化错误: Could not start audio source**」 |
| `getUserMedia` 实际调用次数 | **0 次**（只构造过 1 次 AudioContext） |

**根因**：老平台跟读页用 **驰声 Chivox SDK v4.0**（`sdk.cloud.chivox.com/chivoxsdk-js/v4.0/load_core.js`），
它**不走标准 getUserMedia**，且在**页面加载阶段就完成录音机初始化**——比我们能在 document-start 之后介入的时机更早。
补「静音流兜底」也没解决。

⇒ **虚拟麦克风方案只适用于走标准 getUserMedia 的页面（如 U 校园 AI 版 ucloud/ipub），老平台（ucontent + Chivox）用不上。**

### 二、参考项目 UnipusAI-Helper 也不能直接用

虽然它的 `@match` 含 `ucontent.unipus.cn`、README 说支持 course-v2，
但把它的选择器逐个拿到老平台上测，**全部 0 命中**：

| 它依赖的选择器 | 老平台命中数 |
|---|---|
| `.p-oral-aloud` | 0 |
| `.p-oral-aloud-button` | 0 |
| `.oral-study-sentence` | 0 |
| `.component-htmlview` | 0 |
| `[class*="record"][class*="btn"]` | 0 |

老平台真实类名是 `sentencesToRead--record-wrap-3HyLd`（带 hash），它一个都不认。

⇒ **它适配的是 U 校园 AI 版那套 DOM，与老平台是两套完全不同的结构。装上只会显示一个找不到题目的悬浮窗。**

### 三、结论与后续

1. 口语题目前**没有可用的自动方案**，先留着（本项目作者的账号已收官，不紧迫）。
2. 要碰它，得先解决 Chivox 的采集初始化（逆向 `load_core.js` 或伪造采集），成本高、不保证成功。
3. 虚拟麦克风三个文件保留（`_vm_hook.js` / `_oral_vmic.mjs` / `_oral_tts.mjs` + `tts_line.ps1`），
   将来若换成 AI 版平台可直接用。
4. 跟读页 DOM 结构备忘：`record-wrap` 里**三个圆按钮**（左▲播放原声 / 中⏺录音 / 右⏸停止），
   点整行中心点不到录音，必须取中间 svg 的坐标。