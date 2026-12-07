# 技术笔记（docs/）

这里放的是逆向分析记录，**不含任何账号、密码、cookie、JWT**。

| 文档 | 内容 |
|---|---|
| [probe-report.md](probe-report.md) | 老平台只读探测报告：登录链路、10 个接口清单、课程规模与题型分布、各题型自动化可行性 |
| [virtual-mic-notes.md](virtual-mic-notes.md) | 口语题虚拟麦克风方案与**失败结论**（驰声 Chivox SDK 不走标准 getUserMedia） |
| [probe_unipus_old.py](probe_unipus_old.py) | 上面那份报告的探测脚本（内建只读红线：非 GET 一律拒绝） |

## 为什么值得看

- **probe-report.md** 把老平台的接口一次讲清了：哪 10 个接口、要哪些 header、AES 怎么解、哪类题有标准答案。想自己写一套实现的话，这份比代码更好读。
- **virtual-mic-notes.md** 记录了一次**失败**：虚拟麦克风在 AI 版能用、在老平台不行，根因是 Chivox v4.0 在页面加载阶段就完成录音机初始化，早于任何脚本注入时机。省得别人再试一遍。
