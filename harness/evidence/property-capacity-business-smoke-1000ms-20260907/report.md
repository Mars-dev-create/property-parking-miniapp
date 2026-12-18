---
id: property-capacity-business-smoke-1000ms-20260907
title: 核心读取 1000 ms 门槛完整业务重跑证据
type: verification
status: active
owner: performance-engineering
canonical_for: property-capacity-business-smoke-1000ms-20260907
created_at: 2026-09-07
updated_at: 2026-09-07
---

# 实际验收

`passed`：2026-09-07 11:58:43–11:58:57（Asia/Shanghai，包含进程收尾）重新执行现有 capacity.js 的 MODE=smoke、VUS=1，login/mutations/uploads 均开启且隔离门禁重新核验。唯一标准调整为用户明确要求的核心读 P95 <1000 ms；P99 和其他阈值保持不变。24/24 有效请求、72/72 checks、1/1 完成迭代，k6 exit 0，失败阈值为空。旧运行未覆盖。

登录、绑定/刷新会话、首页批量读取、真实分页、楼栋/房间详情、三个统计接口、楼栋写后读和幂等重放、1 MiB 头像/5 MiB Logo 上传与重放均实际执行。无 4xx、5xx、429、超时或业务失败。核心读 P95 644.555 ms、P99 650.402 ms。100 VU 容量仍未验证。

监控为 10 个样本；API/DB/Mock 最高 CPU 43.11%/0.90%/0.19%；最低可用内存 1310.293 MiB；PG 最大连接 5、锁等待 0。ASGI 在运行窗口记录 24 个请求，峰值在途 4。采样值不代表长期稳定性。

清理 `passed`：专用 public 表总行数 0，2 个上传文件清除，Mock code 数 0，生成的会话文件已删除；隔离服务继续保留、API ready 200。原有 13 张业务表指纹为 d051766bcc88e27f91cbd4dec224f2a5b0e4494d69ae4c006368e69cb5a5b4b4，前后一致；原有容器快照规范化比较一致。准备阶段一次 Mock 重启就绪竞争导致建账号失败，等待 HTTPS 就绪后成功，未在失败准备阶段发送 k6 请求。

# 按接口分位数

单位 ms；极小样本只代表这次执行。

| endpoint | 请求数 | P50 | P95 | P99 | max |
|---|---:|---:|---:|---:|---:|
| wechat_login | 1 | 108.923 | 108.923 | 108.923 | 108.923 |
| scope_list | 2 | 351.996 | 609.123 | 631.978 | 637.692 |
| scope_bind | 1 | 64.292 | 64.292 | 64.292 | 64.292 |
| auth_refresh | 1 | 73.902 | 73.902 | 73.902 | 73.902 |
| profile | 1 | 610.736 | 610.736 | 610.736 | 610.736 |
| communities | 1 | 651.864 | 651.864 | 651.864 | 651.864 |
| building_list | 1 | 641.423 | 641.423 | 641.423 | 641.423 |
| building_detail | 2 | 62.248 | 67.575 | 68.049 | 68.167 |
| unit_rooms | 1 | 223.217 | 223.217 | 223.217 | 223.217 |
| building_query | 1 | 58.910 | 58.910 | 58.910 | 58.910 |
| building_cursor | 1 | 61.065 | 61.065 | 61.065 | 61.065 |
| room_detail | 1 | 62.623 | 62.623 | 62.623 | 62.623 |
| statistics_dashboard | 1 | 181.957 | 181.957 | 181.957 | 181.957 |
| statistics_summary | 1 | 180.391 | 180.391 | 180.391 | 180.391 |
| statistics_overview | 1 | 72.436 | 72.436 | 72.436 | 72.436 |
| building_patch | 1 | 77.510 | 77.510 | 77.510 | 77.510 |
| building_write_readback | 1 | 58.352 | 58.352 | 58.352 | 58.352 |
| building_patch_replay | 1 | 59.533 | 59.533 | 59.533 | 59.533 |
| avatar_1mib | 1 | 981.044 | 981.044 | 981.044 | 981.044 |
| avatar_1mib_replay | 1 | 809.319 | 809.319 | 809.319 | 809.319 |
| community_logo_5mib | 1 | 3840.043 | 3840.043 | 3840.043 | 3840.043 |
| community_logo_5mib_replay | 1 | 3893.860 | 3893.860 | 3893.860 | 3893.860 |

# 证据哈希

原始文件仅在被忽略的 `perf/k6/results/business-smoke-1000ms-20260907/` 保存，不提交账号、code、token 或私密 payload。

| 文件 | SHA-256 |
|---|---|
| raw.json | `c112ebcd56a46232e6ab4f7fb5f3113c1bf5593dbdf5a20b4df079891c2c4452` |
| summary.json | `4461081c0057448028260e17e18ee730dbd25a19222af357ffc5bd98c0bcf72e` |
| k6-summary.json | `10faa17c5f858d4afb4050a6bafb3bd7d5ca4b7e5502d2b30108bb1a3fa96689` |
| execution.json | `52f5f797f17b88fe59e829d50bdf7f3688fb1a013ec82bf85fb6f9baef55cdec` |
| console.txt | `466d3e502be8deedab2b69942d58981946c2456a4d7855fc8e40e02ac392daae` |
| monitor.jsonl | `47c0236870f6c8db9503c855bcf5e5a9bc956dd42e4e424cdc30d79e9a0d1379` |
| active-requests.jsonl | `7af84bc44f9b9fcbc3a49738f2f767d7ab904776c28db5599e5c182308890b7a` |
| cleanup.json | `56de1d521dc91a6e43ebc8f1336324ff51e88bda2650fd5e123ca44236966786` |
| repository-full.log | `611c5b1335f373d4f7c5d0ade9830c3c2c51c7c9a0a6c67450c7065e000af61d` |
| knowledge-full.log | `fe2787d1224156576f0d65f65ac303d4776f911e81a1483b42c9e04fafb845eb` |

# 仓库门禁

本轮 `scripts/verify.sh --full`：quick passed，full failed（exit 1）；Ruff 在已有迁移第 23 行报告 E501，在其他任务的 Gitee 测试第 1/29 行报告 I001/E501，共 3 项；未改动它们。`knowledge_base/verify.sh --full`：10 tests OK，exit 0，passed。记录单一阈值代码差异、完整 k6 实际输出、清理、文档元数据/链接/哈希/敏感模式和 staged whitespace 检查，均 passed。
