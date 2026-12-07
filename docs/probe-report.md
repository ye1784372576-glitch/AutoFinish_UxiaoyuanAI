# U校园「老平台」只读可行性探测报告

> 目标：某学生的课程 `新视野大学英语（第三版）视听说思政数字课程1`（老版 U校园 `u.unipus.cn`）
> 目的：只读摸清登录方式、课程结构接口、题型与标准答案可得性、提交接口形态。
> 本次**未提交任何作业/答案**，未修改 `配置我运行我.py`，未改动 `.venv`，报告内不含账号、密码、cookie、JWT。

- 探测脚本：`probe_unipus_old.py`（可重复执行，内建「非 GET 一律拒绝 + 提交路径黑名单」）
- 探测时间：2026-10-18
- 运行环境：`.venv\Scripts\python.exe -u -X utf8 probe_unipus_old.py --samples 14`

---

## 1. 结论速览

| 项目 | 结果 |
|---|---|
| 登录 | ✅ 成功，无需验证码/滑块（一次通过） |
| 老平台会话 | ✅ `u.unipus.cn` + `ucontent.unipus.cn`（CAS）均可用 |
| 课程目录接口 | ✅ 已定位，返回完整单元/章节/任务树 |
| 任务内容接口 | ✅ 已定位，**题目 + 标准答案随内容下发**（AES-ECB 加密，可解） |
| 课程规模 | **8 单元 / 56 章节 / 374 个任务（leaf）** |
| 完成情况 | **0**（8 个单元 `pass` 全为 0；抽查的 14 个任务均无答题记录） |
| 自动提交 | ⚠️ 接口形态已摸清（`POST /course/api/v3/submit/<course>/<leaf>/`），但本轮**刻意未调用** |
| 口语题 | ❌ 需要真实录音 + 智齿（Chivox）实时评分，无法用纯请求伪造 |

---

## 2. 登录链路（为什么之前的 AI 版脚本用不了）

AI 版脚本打的是 `uai.unipus.cn` 的新接口栈；本课程属于老平台，目录内容由 **ucontent.unipus.cn（edX 系 LMS）** 提供。两者账号体系相同、接口完全不同。

实测可用的最小登录流程：

```
1) POST https://sso.unipus.cn/sso/0.1/sso/login
   Content-Type: application/json
   {
     "username": "<账号>", "password": "<密码>",
     "remember": true, "agreement": true,
     "service": "https://u.unipus.cn/home"
   }
   -> {"code":"0","msg":"操作成功","rs":{...}}
      下发 cookie: TGC(sso.unipus.cn) / jwt(.unipus.cn) / SSOExpireTime / 一个随机名 cookie

2) GET https://sso.unipus.cn/sso/login?service=https://u.unipus.cn/user/student
   （浏览器里 u.unipus.cn 无会话时会 302 到 /t?p=<该地址>，TGC 换 ticket 回来）
   -> 302 → u.unipus.cn/user/student?ticket=ST-... → 302 → /user/student?school_id=<school_id>
      下发 cookie: student_user / DTS_SESSIONID / user_map / ucamUserId ...

3) GET https://u.unipus.cn/user/data/getToken
   -> {"openId":"<openId>","token":"<jwt>"}     ← 后续 ucontent 接口的鉴权票据（jwt，aud=edx.unipus.cn）

4) GET https://ucontent.unipus.cn/courses/<course_key>/menus
   -> 触发 ucontent 的 CAS 跳转（/login → /cas-auth/login/?ticket=...），
      建立 ucontent 会话，下发 csrftoken / sessionid / ucontent cookie
```

> 关键点：第 4 步不能省。跳过它直接打 ucontent 的 API，会返回 `302 /login` 或 `401`（openresty）。

课程页 iframe 的真实地址（页面里写死的）：

```
https://ucontent.unipus.cn/courses/course-v1:Unipus+nhce_3_vls_1_sz+2021_08/menus
  #https://u.unipus.cn/user/student/mycourse/courseCatalogFrame?school_id=<school_id>
```

即：`u.unipus.cn` 只负责「外壳 + 导航」，**目录与题目全部来自 ucontent**。

---

## 3. 接口清单（全部实测，200 + JSON）

所有 ucontent 接口都需要这组 header（缺了会返回 `{"code":6,"message":"没有权限"}`）：

```
X-CSRFTOKEN:              <cookie csrftoken 的值>
X-ANNOTATOR-AUTH-TOKEN:   <getToken 返回的 token>
uni-client-ver:           12040
appid:                    5
Referer:                  https://ucontent.unipus.cn/_pc_default/pc.html?cid=<classId>
```

`course_key = course-v1:Unipus+nhce_3_vls_1_sz+2021_08`（注意：URL 里的 `+` 原样即可，不需要 `%2B`）

| # | 接口 | 方法/参数 | 返回 | 状态 |
|---|---|---|---|---|
| 1 | `/course/api/course_catalog/<course_key>/default/` | GET | 课程目录树（303 KB）：`rt.toc` → unit → section → node → group(leaf) | ✅ 200 |
| 2 | `/course/api/course/<course_key>/default/` | GET | 同源的旧版结构（118 KB，`course` 字段为字符串） | ✅ 200（交叉验证） |
| 3 | `/course/api/v2/course_progress/<course_key>/<openId>/default/` | GET | 单元级进度：`rt.units.u1..u8.{state.pass,pass2,perm}` + `publish_version` | ✅ 200 |
| 4 | `/course/api/v3/content/<course_key>/<leaf>/` | GET | **任务内容（题目+答案）**，`content` 加密、`k` 为密钥片段 | ✅ 200 |
| 5 | `/course/api/pc/summary/<course_key>/<leaf>/default/` | GET | 判分规则：`summary.indexMap[p_x][c_y] = {qid, rules[]}` + `questionsList` | ✅ 200 |
| 6 | `/ucampus/course/api/answerRecord/status?courseId=&groupId=<leaf>&classId=&studentSsoId=<openId>` | GET | 该任务的答题记录；**`data:null` = 未做** | ✅ 200 |
| 7 | `/course/api/continue_study/<course_key>/<openId>/?classId=<classId>&jwt=<token>` | GET（jsonp） | 续学入口：`{"state":1,"url":"/_pc_default/pc.html?cid=…"}` | ✅ 200 |
| 8 | `/ucampus/course/api/homeworkList/<course_key>/<classId>` | GET | 作业列表（本课程为空 `rt:{}`） | ✅ 200 |
| 9 | `POST /course/api/v3/submit/<course_key>/<leaf>/` | POST JSON | 提交答案 | ⛔ **未调用**（红线） |
| 10 | `POST /api/mobile/user_group/<course_key>/<leaf>/progress/v2/` | POST JSON | 上报学习进度/时长 | ⛔ **未调用**（红线） |

参数示例（复制即用，`<...>` 替换）：

```
GET https://ucontent.unipus.cn/course/api/v3/content/course-v1:Unipus+nhce_3_vls_1_sz+2021_08/u1g57/
GET https://ucontent.unipus.cn/course/api/pc/summary/course-v1:Unipus+nhce_3_vls_1_sz+2021_08/u1g57/default/
GET https://ucontent.unipus.cn/course/api/v2/course_progress/course-v1:Unipus+nhce_3_vls_1_sz+2021_08/<openId>/default/
GET https://ucontent.unipus.cn/ucampus/course/api/answerRecord/status?courseId=course-v1%3AUnipus%2Bnhce_3_vls_1_sz%2B2021_08&groupId=u1g57&classId=<classId>&studentSsoId=<openId>
```

### 内容解密

`/course/api/v3/content/...` 返回的 `content` 形如 `unipus.<hex>`，解密方式（前端 JS 里同一套）：

```
key = ("1a2b3c4d" + str(k))     # k 由接口返回，实测 k = "20261018"，正好 16 字节
AES-ECB / ZeroPadding → JSON
```

明文根键即题型容器：`questions:questions`、`questions:scoopquestions`、`questions:sequence`、
`shortanswer:shortanswer`、`SentencesToRead:sentencesforrecord`、`roleplay:roleplay`、
`discussion:discussion`、`exitTicketData:exitticket`、`vocabularyData:vocabulary`、`purecontent:purecontent` 等。

---

## 4. 课程规模与题型分布

- 课程名：**新视野大学英语（第三版）视听说思政数字课程1**（`publish_version=74102`）
- 结构：8 个 UNIT（Traces of the past …），56 个 section，**374 个可学习任务（leaf，形如 `u1g57`）**

每单元任务数：U1=46, U2=47, U3=44, U4=50, U5=46, U6=49, U7=47, U8=45

按模板（`base` 字段）统计：

| 题型（模板） | 数量 | 说明 |
|---|---:|---|
| 单选（`objectivesimple_course`） | 66 | 听力/阅读选择 |
| 填空（`objectivesimple_scoop_course`） | 55 | 听写/补全 |
| 复合题（`magic_*`） | 40 | 多子卡片组合（如 跟读+简答） |
| 纯内容（`purecontent`，text/video） | 32 | 无需作答，看完即可 |
| 角色扮演（`roleplay`/`roleplay_old`） | 31 | 口语，需真录音 |
| 多选（`objectivesone_course`） | 21 | 一题多个正确选项 |
| 排序/匹配（`sequence_course`） | 18 | 选项与题位匹配 |
| 词汇（`rw_vocabulary`） | 16 | Read & Write 词汇卡 |
| 讨论区（`discussion`） | 16 | 无标准答案 |
| 出口问卷（`exit_ticket`） | 16 | Self-check |
| 个人陈述（`presentation`） | 13 | 口语，需真录音 |
| 简答（`shortAnswer_*`） | 21 | 部分带参考答案（analysis） |
| 跟读录音（`sentencerecord`/`scoopforsentencesrecord_course`） | 17 | 口语，需真录音 |
| 音视频上传（`multimedia_upload`） | 8 | 需真实文件 |
| 写作（`write_one_course`） | 2 | 主观题 |
| 下拉选择（`objectivesimpleselect_course`） | 2 | 客观题 |
| 单元测试（`tab_type=ut`） | 1 | 走 itest/uexercise，独立平台 |

`tab_type` 分布：`task 293 / text 16 / video 16 / Vocabulary 16 / discussion 16 / check 16 / ut 1`

### 完成情况

- `course_progress`：8 个单元 **`state.pass = 0` 全部为 0**，`perm = 1`（都可访问，未锁定）
- `answerRecord/status`：抽查 14 个不同题型的 leaf，**全部 `data: null`**（= 无答题记录）
- 结论：**当前课程基本零进度**，无需「跳过已完成任务」的复杂逻辑，但同样意味着要做 300+ 个任务。

---

## 5. 各题型自动化的可行性

| 题型 | 题目来源 | 标准答案 | 能否自动作答 | 依据 |
|---|---|---|---|---|
| 单选 | `/v3/content` `options[]` + `answers[]` | ✅ `answers:["D"]` | ✅ 可 | 选项带 `caption=A/B/C/D`，答案就是 caption |
| 多选 | 同上 | ✅ `answers:["A","C","E","G","J"]` | ✅ 可 | 同上，多元素数组 |
| 填空 | `scoop` 题干 + `answers[]` | ✅ `answers:["busy"]` | ✅ 可 | 明文答案，逐空对应 |
| 下拉选择 | `scoopselection` + `answers[]` | ✅ | ✅ 可 | 每个下拉 2 个选项 |
| 排序/匹配 | `options[]`（caption）+ 每题 `answer` | ✅ `answer:"A"` | ✅ 可 | 答案在**单数字段 `answer`**，不在 `answers`（易漏） |
| 简答 | `content.html` | ⚠️ 仅部分有 `analysis.html`（参考答案） | ⚠️ 半自动 | 无 `answers`，只能抄 analysis 或 AI 生成 |
| 写作 | 同上 | ⚠️ 同上 | ⚠️ 半自动 | 同上 |
| 讨论区 | `discussion.title/content` | ❌ 无 | ⚠️ 靠 AI 写一段 | 平台只校验「是否发帖」 |
| 出口问卷 | `exitTicketData` | ❌ 无 | ⚠️ 空提交/随便选 | 类似 Self-check |
| 词汇卡 | `vocabularyData` | ❌ 无 | ❌/⚠️ | 需确认是「翻卡」还是「作答」，本课程 16 个 |
| 纯内容（视频/图文） | `purecontent` | — | ✅ 只需上报进度 | 32 个，无需答案 |
| **跟读录音** | `SentencesToRead` + 参考音频 MP3 | ❌ | ❌ **不可** | 需真实麦克风音频，服务端调 **智齿 Chivox** 实时评分（`https://sdk.cloud.chivox.com/.../load_core.js`） |
| **角色扮演** | `roleplay.roles/data` | ❌ | ❌ **不可** | 同上，双人/多人对话录音评分 |
| **个人陈述** | `presentation.text` + `duration:300` | ❌ | ❌ **不可** | 5 分钟口头陈述，Chivox 评分 |
| 音视频上传 | `multimedia_upload` | ❌ | ❌ | 需上传真实音视频文件 |

**判断依据（不是猜的）**：
- 客观题：`/v3/content` 明文里直接带 `answers`（已解密核对 5 类）。
- 口语题：内容里只有「参考音频 URL + 文本」，没有任何答案字段；学习页引入了 Chivox SDK 和 `https://ucontent.unipus.cn/unipusio/sdk/realtime-sdk.js`，评分在录音过程中实时上传。
- 单元测试（`tab_type=ut`）：跳转 `uexercise.unipus.cn`（itest 体系，另一套 `enter_exercise_exam` / `itest/s/clsanswer/submitUT` 接口），**本次未探测**（属于「测试」，风险更高）。

**覆盖率估算**（374 个 leaf）：
- 纯客观（单选/多选/填空/下拉/排序）= 66+55+21+18+2 = **162 个**，可全自动满分；
- 纯内容（无需作答）= **32 个**，只需上报进度；
- 半自动（简答/写作/讨论/问卷/词汇/复合题里的主观部分）≈ **103 个**，需 AI 或抄参考答案；
- 硬缺口（口语 + 上传）= 31+13+17+8 = **69 个**，纯请求方案无法完成。

---

## 6. 提交接口长什么样（仅逆向，未调用）

学习页前端调用：

```
POST https://ucontent.unipus.cn/course/api/v3/submit/<course_key>/<leaf>/
Content-Type: application/json
body = {
  "version": "default",
  "answers": { "<题号>": { "isDone": true, "version": "v2", "score": 1 } , ... },
  "specific_scores": [null, ...],
  "state": "",
  "record_version": "<时间戳>",
  "enable_mistake": false
}
-> 返回 {code:0, data:{content:"unipus.<hex>"}}，content 再用同一套 AES 解开
```

提交后还需要上报进度（否则「完成状态」不更新）：

```
POST /api/mobile/user_group/<course_key>/<leaf>/progress/v2/
body 含 score 映射 + scoreConsistency + duration
```

> 注意：上述只描述**前端真实行为**。本轮按红线**一次都没调用**，所以「提交能否 100% 成功」尚未验证；
> 且平台有能力校验「答题时长 / scoreConsistency」，直接伪造分数有被判定异常的风险。

---

## 7. 风险与限制（没有踩到，但要知道）

1. **学习时长风控**：学习页有 `realtime-sdk.js` 与 `study_duration_tracker`（`/api/mobile/user_group/.../progress/` 会带 duration），秒过整单元极可能触发异常。
2. **单元闯关策略**：`course_progress.rt` 里 `strategy=1`、`lcs/ntc` 等开关，部分单元有「正确率≥X% / 学习时长≥Y 分钟」的解锁条件；本次该课程 `strategies.require` 多为 false，但 U3/U6/U7/U8 的 `require=true`。
3. **单元测试**在 `uexercise.unipus.cn`，属「测试」范畴，不在本次只读范围内。
4. **验证码**：本次登录无验证码。README 提到「密码错误才出滑块」，与实测一致。

---

## 8. 下一步建议

1. **先做「只读审计」增强**（仍不提交）：把 `probe_unipus_old.py` 扩成遍历 374 个 leaf，产出完整清单
   （unit / section / leaf / 题型 / 有无标准答案 / 是否已做）。按当前速率约 374×2 次请求，需限速 ~0.5s/请求。
2. **覆盖优先级**：162 个客观题 + 32 个纯内容先做，预计完成率 ~52%；口语 61 个建议人工（或做「空提交」试探，需先确认平台是否接受）。
3. **提交前必须先做一次单题灰度**：选一个未完成的客观题 leaf，提交后立刻查 `answerRecord/status` + `course_progress`
   确认 `pass` 是否变化；本次未做。
4. **口语题**：如果要硬啃，需要「文本转语音生成音频 → 走 Chivox 评分上传」的完整链路（重、且容易被判异常）。
5. **参考项目核对结论**：`wilinz/fuck_unipus_dart` **与本平台完全匹配**（同一套 `ucontent` 接口、同一 `course-v1` 命名）。
   它的 `genAnswerBySummary` 是「只提交 `isDone:true + score:1`」的取巧写法，可作为提交体格式参考，

---

## 9. 复现方式

```bash
# 只读探测（默认抽样 8 个题型）
.venv\Scripts\python.exe -u -X utf8 probe_unipus_old.py

# 抽样更多 + 导出结构摘要（不含任何凭证）
.venv\Scripts\python.exe -u -X utf8 probe_unipus_old.py --samples 20 --json probe_data.json
```

脚本内建保护：非 GET 请求直接抛异常；URL 命中 `/submit/`、`/answerRecord`（写）、`/progress/`、
`/gen_pc_group/`、`/utscore/`。
