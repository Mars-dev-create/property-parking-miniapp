---
id: property-capacity-100vu-20260907-opt-evidence
title: 优化后 100 VU 容量轮脱敏证据索引
type: verification
status: active
owner: performance-engineering
canonical_for: property-capacity-100vu-20260907-opt-evidence
created_at: 2026-09-07
updated_at: 2026-09-07
---

# 结果

passed：治理网关 JOIN 补上 select_from(UserProfile) 后，1 VU 业务 smoke 先通过；完整 100 VU 轮达到 100 VU 并完成 20 分钟稳态及恢复观察。k6 退出码 0。0 个 5xx；核心读 P95/P99 677.263/931.717 ms；核心写 P95/P99 758.273/1051.240 ms。优化前失败轮证据仍保留，未被覆盖。

## 脱敏指标

| 项目 | 结果 |
|---|---:|
| HTTP / effective requests | 61,568 / 61,542 |
| 4xx / 5xx / timeout | 18 / 0 / 8 |
| core read P95 / P99 | 677.263 / 931.717 ms |
| core write P95 / P99 | 758.273 / 1,051.240 ms |
| 1 MiB upload P95 / P99 | 1,983.327 / 2,414.229 ms |
| completed / interrupted iterations | 20,836 / 0 |
| remote monitor samples | 327 |
| remote MemAvailable minimum | 1,152.484 MiB |
| PostgreSQL max connections / lock waits | 13 / 0 |

## 清理

cleanup.json：passed；专用 public 表行数 0、Mock 活动 code 0、API ready 200、生成文件移除 431 个；原有业务指纹及原有容器快照未变化。

## 原始文件哈希

原始文件只保留在 Git 忽略的 perf/k6/results/business-capacity-100vu-20260907-opt-rerun/：

| 文件 | SHA-256 |
|---|---|
| raw.json | 78DF7520144C30DC3239FBEA1737041A2CF90D741873A44154D7D9CFCE70D178 |
| k6-summary.json | 41ED8936F22C5D0E23EE44BA86C01A2EC32789D0E0BED9EC2999B6B316F42F2B |
| console.txt | B4710EF90E0ACC71FB143E07CF898A2CF2DA14414C42923746103104C87117AA |
| execution.json | AB44011CDC55CAB9D890050EA225A1024C492B200ED1F04DD9393EB20129C252 |
| capacity-monitor.jsonl | B9BAC413074F719EFFFB1738D1CDE7CFECA84F6696D1120BE0B46D3E25998D6D |
| active-requests.jsonl | EC545D03C6F4969CBCC4DB8019CAF91644BB974D1F3F4CB9F754F08F8445EE7C |
| load-generator-monitor.jsonl | 61511454BD020AE35810DE6360409B34485FCB568FEB50D46D53B4DD364C34D9 |
| cleanup.json | E3EDB0DBD574BDB97DD62F49790CAB9B9C51BBA8164E4157FEB3E9E238D1FD9D |
