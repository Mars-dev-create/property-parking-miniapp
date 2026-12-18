---
id: property-server-capacity-100vu-report
title: 物业服务器 100 VU 容量轮验收报告
type: verification
status: active
owner: performance-engineering
canonical_for: property-server-capacity-100vu
created_at: 2026-09-07
updated_at: 2026-09-07
---

# 验收结论

**优化后 100 VU 容量轮：`passed`。** 同一套隔离栈、同一 100 VU 轮廓（2 分钟爬升、20 分钟稳态、卸载/优雅结束、3 分钟恢复观察）完整跑完。k6 退出码 0，核心读写延迟和 5xx/超时/有效成功率门禁全部通过。没有把 1 VU smoke 或基础链路通过当成 100 VU 通过。

此前未优化的完整 100 VU 轮仍为 `failed`（核心读 P95/P99 超 1000 ms、核心写 P95 超 800 ms）。该轮证据保留在 `perf/k6/results/business-capacity-100vu-20260907-final/` 与 `harness/evidence/property-capacity-100vu-20260907/`，不被本轮结果覆盖。

# 本轮修复

优化后的 1 VU 业务 smoke 先出现 3 个 HTTP 500：`PATCH /buildings/{id}`、`POST /profile/avatar`、`POST /communities/{id}/logo`。远端记录为未处理的 SQLAlchemy `InvalidRequestError`。

本地编译复现根因：`select(UserProfile, Tenant, GroupMember)` 后直接 `.join()`，FROM 子句歧义。修复是补上 `.select_from(UserProfile)`，保留 `with_for_update(of=UserProfile)`。PostgreSQL 方言编译为 `FOR UPDATE OF user_profiles`。该文件已写入隔离 API 容器；ready 仍为 200。

Mock 一次性 code 被上一轮 smoke 消耗后，只轮换了 8 个测试 code 并重启 Mock。随后 1 VU 容量数据 smoke：24/24 有效请求、72/72 检查、0 个 4xx/5xx/超时/业务失败，k6 退出码 0。

100 VU 使用已有 session（ENABLE_LOGIN=no）。access token 默认 15 分钟，种子 session 已过期，首次启动全是 401，已中止，不计入验收。随后在隔离库内原地轮换 100 条 session，不重种楼栋/房间/账单。`GET /profile` 探测 200 后重跑。

# 测试边界与规模

| 项目 | 实际值 | 状态 |
|---|---|---|
| 被测镜像 | sha256:bc74101c84d6fd748a53d51c43446fce35be048136b2a1c3915af975064b5f3e（property-smoke-c3a4fc2:opt-20260907），容器内治理网关含 select_from(UserProfile) | verified |
| 运行方式 | Windows 本地 k6，12 个 SSH 会话转发到隔离 API 内部地址 | verified |
| 计划负载 | 100 VU；2m ramp、20m steady、15s unload、30s graceful、3m recovery | verified |
| 完成情况 | 100/100 VU，20m 稳态和恢复观察完成；k6 退出码 0；无资源保护中止 | verified |
| 数据规模 | 100 楼栋、2,000 房间、500 商铺、1,000 车位、五年账单/水电数据 | verified |
| 外部副作用 | 仅隔离 HTTPS WeChat Mock；无通知、支付或导出 worker | verified |

# k6 实际结果

| 指标 | 结果 |
|---|---:|
| HTTP 请求 / 有效请求 | 61,568 / 61,542 |
| 4xx / 5xx | 18 / 0 |
| 超时 | 8（约 0.013%） |
| 业务失败 | 18（全部为 409 PATCH /buildings/{building_id} 版本冲突） |
| 完成迭代 / 中断 | 20,836 / 0 |
| 稳态有效 RPS | 48.351 |
| core read P95 / P99 | 677.263 / 931.717 ms（门槛均为 <1000 ms） |
| core write P95 / P99 | 758.273 / 1,051.240 ms（P95 <800 ms；P99 <1500 ms） |
| 1 MiB 上传 P95 / P99 | 1,983.327 / 2,414.229 ms（门槛 <2000 / <4000 ms） |
| HTTP 请求时长 P95 / P99 | 702.050 / 1,085.043 ms |
| k6 退出码 | 0 |

与优化前完整轮对比：核心读 P95/P99 从 1008.472/1310.602 ms 降到 677.263/931.717 ms；核心写 P95/P99 从 1099.929/1329.786 ms 降到 758.273/1051.240 ms。

# 资源与清理

远端监控 327 个样本：最低 MemAvailable 1,152.484 MiB，磁盘最低可用 29.981 GiB，PostgreSQL 最大连接 13，最大活跃连接 9，锁等待 0。资源保护条件未触发。

清理验收为 passed：隔离 public 表总行数 0、Mock 活动 code 0、API ready 200、本轮生成文件移除 431 个；原有业务 SHA-256 d051766bcc88e27f91cbd4dec224f2a5b0e4494d69ae4c006368e69cb5a5b4b4 保持一致，原有容器 ID、镜像、启动/重启和挂载集合保持一致。原始 k6 与监控证据保留在 Git 忽略目录。未 push。

# 证据索引

本轮结果目录：perf/k6/results/business-capacity-100vu-20260907-opt-rerun/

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

2 小时稳定性、150 VU 和固定到达率没有执行。
