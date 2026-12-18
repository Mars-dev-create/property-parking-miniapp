---
id: property-capacity-business-smoke-20260907-evidence
title: 完整业务 smoke 脱敏指标与证据索引
type: verification
status: active
owner: performance-engineering
canonical_for: property-capacity-business-smoke-20260907-evidence
created_at: 2026-09-07
updated_at: 2026-09-07
---

# 实际结果

业务功能：`passed`，24/24 有效请求，72/72 checks；k6：`failed`，退出码 99，核心读取 P95 656.293 ms 超过 <500 ms。清理：`passed`。完整结论与边界见 [验证报告](../../../docs/verification/property-capacity-business-smoke-report.md)。

# 按接口指标

单位 ms。极小样本的分位数仅用于本次执行记录，不代表稳定性能分布。

| endpoint | 请求数 | P50 | P95 | P99 | max |
|---|---:|---:|---:|---:|---:|
| wechat_login | 1 | 164.962 | 164.962 | 164.962 | 164.962 |
| scope_list | 2 | 352.345 | 611.930 | 635.005 | 640.773 |
| scope_bind | 1 | 66.190 | 66.190 | 66.190 | 66.190 |
| auth_refresh | 1 | 66.251 | 66.251 | 66.251 | 66.251 |
| profile | 1 | 640.773 | 640.773 | 640.773 | 640.773 |
| communities | 1 | 683.226 | 683.226 | 683.226 | 683.226 |
| building_list | 1 | 644.750 | 644.750 | 644.750 | 644.750 |
| building_detail | 2 | 59.838 | 62.766 | 63.026 | 63.092 |
| unit_rooms | 1 | 218.388 | 218.388 | 218.388 | 218.388 |
| building_query | 1 | 58.259 | 58.259 | 58.259 | 58.259 |
| building_cursor | 1 | 59.858 | 59.858 | 59.858 | 59.858 |
| room_detail | 1 | 58.872 | 58.872 | 58.872 | 58.872 |
| statistics_dashboard | 1 | 104.077 | 104.077 | 104.077 | 104.077 |
| statistics_summary | 1 | 174.300 | 174.300 | 174.300 | 174.300 |
| statistics_overview | 1 | 168.238 | 168.238 | 168.238 | 168.238 |
| building_patch | 1 | 79.668 | 79.668 | 79.668 | 79.668 |
| building_write_readback | 1 | 59.344 | 59.344 | 59.344 | 59.344 |
| building_patch_replay | 1 | 58.880 | 58.880 | 58.880 | 58.880 |
| avatar_1mib | 1 | 848.392 | 848.392 | 848.392 | 848.392 |
| avatar_1mib_replay | 1 | 804.450 | 804.450 | 804.450 | 804.450 |
| community_logo_5mib | 1 | 3743.223 | 3743.223 | 3743.223 | 3743.223 |
| community_logo_5mib_replay | 1 | 3721.498 | 3721.498 | 3721.498 | 3721.498 |

# 原始证据哈希

原始文件仅保留在 Git 忽略的 `perf/k6/results/business-smoke-c3a4fc2-02/`；首次失败另存 `business-smoke-c3a4fc2/`。无账号、token、code 或请求响应私密 payload 提交到 Git。原始 `post-run.json` 的挂载列表顺序敏感比较曾产生 false；最终以 `cleanup.json` 的挂载集合规范化复核为准。

| 文件 | SHA-256 |
|---|---|
| raw.json | `dcea9daf36cbc58836173433dc6fc05a02d1186c2302249708f2f48a23b0771f` |
| summary.json | `d5bf5b9d7fc44eab35f121ceade097a9b0ad13532bac5c05a7169b4eff15128f` |
| k6-summary.json | `e947ee38f9ec7788834a66a0c0de32c529758ec45061a8d9262beffc492b8242` |
| execution.json | `888f2db40f9cf9626b872aa400c1ac7b73aa096e3e1fd46d5a84d0a7f272f8df` |
| console.txt | `a6f3a146eaf3de7982d05e868c8df799a9af3e8f1785d4ce74a06765ea84a58e` |
| monitor.jsonl | `11c4b402b1e62cffc0abfaea782a0298ea0dfee79b23cd0bf065b929a4d9c663` |
| active-requests.jsonl | `8994d6c55221b03778300786a0ac4a490caa6c98f91a2754ed190979c632d191` |
| post-run.json | `14b4631cea3b0d66768bd8d70b729d3bf353ccc6c64750459b6dc23b85e312d8` |
| cleanup.json | `56de1d521dc91a6e43ebc8f1336324ff51e88bda2650fd5e123ca44236966786` |
| final-deployment.json | `a1a9b358e4ca7ba368ad95fa382e2e598870a5e17bc9c53691aa252153be6545` |
| repository-full.log | `c91a7f188ae7bf291566acab3c3b6ddfa1139e4a31cf5744a71129af90bae737` |
| knowledge-full.log | `5945e0a115e883131b4b7bc2591629a89d15c848f5325667eca758305760181b` |
