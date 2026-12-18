---
id: property-capacity-100vu-soak-20260907-evidence
title: 100 VU 两小时稳定性测试脱敏证据索引
type: verification
status: active
owner: performance-engineering
canonical_for: property-capacity-100vu-soak-20260907-evidence
created_at: 2026-09-08
updated_at: 2026-09-08
---

# 结果

`blocked`：测试达到 100 VU，但在约 46 分 28 秒时停止，未完成 120 分钟稳态、卸载和恢复观察。没有最终 k6 汇总文件，因此本轮不能判定两小时稳定性通过。

中途原始流记录 133,427 个 HTTP 请求，其中 132,500 个 200、904 个 201、5 个 401、18 个超时（状态 0）；最大 VU 为 100。核心读写最终 P95/P99、完整错误率和稳定性门禁均为 `not verified`。

远端监控 1,000 个样本：MemAvailable 最低 1,134.742 MiB，磁盘最低 28.695 GiB，PostgreSQL 最大连接 14、最大活跃连接 8、锁等待 0，API CPU 峰值 99.98%。

清理 `passed`：隔离 public 表 0 行、Mock 活动 code 0、API ready 200、生成文件移除 865 个；原业务指纹及原有容器快照未变化。

## 原始文件哈希

原始文件保留在 Git 忽略目录 `perf/k6/results/business-capacity-100vu-soak-20260907/`：

| 文件 | SHA-256 |
|---|---|
| `raw.json` | `9694F0E911A42E42D5AECECD4A77103B90E45B3013A4E2B5C55C83560A223DC0` |
| `console.txt` | `B9B8401B943D09F749E8F12096849A4CCCD4C554B4A179BFC4F7AB7D894922AC` |
| `load-generator-monitor.jsonl` | `06DD871DB65F4EF6F1C39D7B6A54C0DA007D95C1F9F258BE549CE9711EE66830` |
| `capacity-monitor.jsonl` | `FBC2EFDAC5CC0275BE49EC89AA241C0A20AC72DBA8330D9E0CDE30D2A640C51A` |
| `active-requests.jsonl` | `77CD9A5D233CEA23A9AAE19A116B552A8DCC1EC9318FAC0777A160B78FDD5B7F` |
| `cleanup.json` | `9CE361AC963B54B5F0942ED4847717C76E0BD0A6B56C573339D392F96E7A1274` |
