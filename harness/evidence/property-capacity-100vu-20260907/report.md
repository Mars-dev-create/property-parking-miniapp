---
id: property-capacity-100vu-20260907-evidence
title: 100 VU 容量轮脱敏证据索引
type: verification
status: active
owner: performance-engineering
canonical_for: property-capacity-100vu-20260907-evidence
created_at: 2026-09-07
updated_at: 2026-09-07
---

# 结果

`failed`：修复后的容量数据先通过 100 栋详情 API 预检和完整 1 VU 业务 smoke；完整 100 VU 轮达到 100 VU 并完成 20 分钟稳态及恢复观察，但延迟门槛失败。0 个 5xx，4 个超时；核心读取 P95/P99 为 1008.472/1310.602 ms，核心写入 P95 为 1099.929 ms，分别超过 1000 ms 和 800 ms 门槛。

## 脱敏指标

| 项目 | 结果 |
|---|---:|
| HTTP / effective requests | 59,380 / 59,376 |
| 4xx / 5xx / timeout | 0 / 0 / 4 |
| core read P95 / P99 | 1,008.472 / 1,310.602 ms |
| core write P95 / P99 | 1,099.929 / 1,329.786 ms（P95<800 失败；P99<1500 通过） |
| completed / interrupted iterations | 20,076 / 0 |
| remote monitor samples | 1,182 |
| remote MemAvailable minimum | 1,070.129 MiB |
| PostgreSQL max connections / lock waits | 14 / 0 |

## 清理

`cleanup.json`：`passed`；专用 public 表行数 0、Mock 活动 code 0、API ready 200、生成文件移除 371 个；原有业务指纹及原有容器快照未变化。

## 原始文件哈希

原始文件只保留在 Git 忽略的 `perf/k6/results/business-capacity-100vu-20260907-final/`：

| 文件 | SHA-256 |
|---|---|
| `raw.json` | `4622FFA9C99C15A384B4A51E0168570AB32DF13C92DD5507FA0024724EC60243` |
| `k6-summary.json` | `390D209B169ABEA6139F179E54FAB503017267C026B27B64C8119663231E3B29` |
| `console.txt` | `F0ADB54F32CF6A4E0876E0E9A564676B616684629B29C75E1D6742682BE96840` |
| `execution.json` | `36EF1D1F06B151B606C09BC440084A3821CBDA2602910E2FD267892FE1891D1F` |
| `capacity-monitor.jsonl` | `477FFF76E0FEB56FFBA23515F4A3318124304E5A70AF2C7DCA15C5CCED2141EF` |
| `active-requests.jsonl` | `FFB5E188FCF5DD0F20D27A5728A113E6944E927AC2A0468C7A3071D2862AA429` |
| `load-generator-monitor.jsonl` | `75BDFCDC505022CE2C25596FAA851C87B4FB112D327152F08C7189B01F9AB1EE` |
| `cleanup.json` | `BE3AD5E76679EA7C7F95D115DE994E1085A6B66FFF6DFA466F5BDEF5C8B70054` |
