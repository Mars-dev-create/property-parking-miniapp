---
id: property-server-capacity-100vu-soak-report
title: 物业服务器 100 VU 两小时稳定性测试报告
type: verification
status: active
owner: performance-engineering
canonical_for: property-server-capacity-100vu-soak
created_at: 2026-09-08
updated_at: 2026-09-08
---

# 验收结论

**本次两小时 100 VU 稳定性测试：`blocked`。** 测试曾达到 100 VU，但只运行了约 46 分 28 秒，未完成计划的 120 分钟稳态、卸载和恢复观察；没有生成最终 `k6-summary.json`、`execution.json`，因此不能据此宣称两小时稳定性通过。

本报告记录实际采集到的中途证据。已完成的 20 分钟 100 VU 容量轮仍单独记录为通过；该结果不能替代两小时稳定性验收。

# 测试范围

| 项目 | 实际值 | 状态 |
|---|---|---|
| 目标负载 | 100 VU；2 分钟爬升、120 分钟稳态、15 秒卸载、30 秒优雅结束、3 分钟恢复观察 | verified |
| 实际运行窗口 | 2026-09-07 22:22:17 至 23:08:46，约 46 分 28 秒 | verified |
| 最大并发 | 100 VU | verified |
| 数据规模 | 100 楼栋、2,000 房间、500 商铺、1,000 车位、五年账单/水电数据 | verified |
| 被测栈 | `property-smoke-c3a4fc2` 隔离 API、PostgreSQL、HTTPS WeChat Mock | verified |
| 完成情况 | 未达到 120 分钟稳态；无最终汇总 | verified |

# 已采集的 k6 原始指标

以下数值来自中途停止前的 `raw.json`，不是完整两小时统计：

| 指标 | 中途观测值 |
|---|---:|
| HTTP 请求总数 | 133,427 |
| HTTP 200 / 201 | 132,500 / 904 |
| HTTP 401 | 5 |
| 请求超时（状态 0） | 18 |
| 有效请求 | 133,403 |
| 检查通过 / 失败 | 400,232 / 46 |
| 完成迭代 / 中断迭代 | 约 45,058 / 0（中途点） |
| 最大 VU | 100 |

主要业务请求均持续返回 2xx；5 个 401 和 18 个超时出现在中途原始流中。由于没有最终 k6 汇总，核心读写 P95/P99、完整错误率和两小时门禁均标记为 `not verified`，不能从中途样本外推。

# 资源观测

远端监控共 1,000 个样本：

| 指标 | 观测值 | 状态 |
|---|---:|---|
| `MemAvailable` 最低 | 1,134.742 MiB | verified |
| 磁盘可用空间最低 | 28.695 GiB | verified |
| PostgreSQL 最大连接 | 14 | verified |
| PostgreSQL 最大活跃连接 | 8 | verified |
| PostgreSQL 锁等待 | 0 | verified |
| API CPU 峰值 | 99.98% | verified，需关注 |
| API 内存峰值 | 34.28% | verified |
| PostgreSQL CPU / 内存峰值 | 53.26% / 62.18% | verified |

监控中没有记录 PostgreSQL 连接、锁等待、磁盘或内存保护条件触发。API CPU 达到 99.98%，但本轮没有完成两小时窗口，不能据此判定长期稳定性或容量上限。

# 停止与清理

本地 k6 和启动器进程已经结束，结果目录没有最终 `execution.json` 或 `k6-summary.json`。现有证据显示测试流在 46 分钟左右停止；脱敏日志没有给出可确认的单一根因，因此停止原因记为 `unknown`，不把它归因于应用错误或资源保护。

清理结果为 `passed`：隔离 public 表总行数 0、Mock 活动 code 0、API ready 200；本轮生成文件移除 865 个；原有业务 SHA-256 `d051766bcc88e27f91cbd4dec224f2a5b0e4494d69ae4c006368e69cb5a5b4b4` 保持一致，原有容器快照未变化。

# 证据索引

原始结果目录：`perf/k6/results/business-capacity-100vu-soak-20260907/`

| 文件 | SHA-256 |
|---|---|
| `raw.json` | `9694F0E911A42E42D5AECECD4A77103B90E45B3013A4E2B5C55C83560A223DC0` |
| `console.txt` | `B9B8401B943D09F749E8F12096849A4CCCD4C554B4A179BFC4F7AB7D894922AC` |
| `load-generator-monitor.jsonl` | `06DD871DB65F4EF6F1C39D7B6A54C0DA007D95C1F9F258BE549CE9711EE66830` |
| `capacity-monitor.jsonl` | `FBC2EFDAC5CC0275BE49EC89AA241C0A20AC72DBA8330D9E0CDE30D2A640C51A` |
| `active-requests.jsonl` | `77CD9A5D233CEA23A9AAE19A116B552A8DCC1EC9318FAC0777A160B78FDD5B7F` |
| `cleanup.json` | `9CE361AC963B54B5F0942ED4847717C76E0BD0A6B56C573339D392F96E7A1274` |

本轮未完成两小时稳定性验收。要得到可发布的两小时结论，需要在保持同一负载模型和隔离数据边界的前提下重新执行完整 120 分钟稳态，并保留最终 k6 汇总文件。
