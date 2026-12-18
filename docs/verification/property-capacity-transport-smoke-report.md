---
id: property-capacity-transport-smoke-report
title: 容量测试基础链路冒烟记录
type: verification
status: active
owner: performance-engineering
canonical_for: property-capacity-transport-smoke
created_at: 2026-09-06
updated_at: 2026-09-06
---

# 执行结果

基础链路冒烟：`passed`。完整业务 smoke 与 100 用户容量：`not verified`。

用户已确认该服务器的现有 API/数据库仅用于开发测试，无真实用户业务；保留原有数据，清理仅限本次生成的数据。用户已授权 SSH 账密使用。

远端只读核验发现物业栈已运行在 release 目录，此前仅检查固定目录而推断不存在部署栈的结论不成立。Nginx 将 api.joesix.cloud 代理到本机 18000 端口。API APP_VERSION 为 20260906-3765e9b，APP_ENV 为 staging，镜像为 sha256:ba116a6d5dd5f3205a646452c4e2f93f29dd4ba58374eeac18f184d549f26fee；重启次数 0，配额 1 CPU/768 MiB。服务器还有另一个项目运行，采样时可用内存约 1539 MiB。

本机 k6 v2.2.0 执行 perf/k6/transport-smoke.js：1 VU、1 iteration、3 个串行请求，6/6 断言通过，进程退出码 0。

| 请求 | 实际状态 |
|---|---|
| GET /api/v1/health/live | 200 |
| GET /api/v1/health/ready | 200 |
| GET /api/v1/profile（无会话） | 401 |

平均响应 45.64 ms、P50 46.14 ms、P95 46.16 ms。k6 全程原始 RPS 11.326119，仅为极短窗口诊断值。有效业务 RPS unknown；角色比例和操作权重不适用（仅运维健康与鉴权负向检查）；业务数据规模 unknown。客户端请求并发峰值为 1（同步串行执行），服务器全局实际在途请求数未采集。401 是预期鉴权拒绝，不算有效业务成功吞吐。

远端仍使用官方微信 endpoint，最新 Mock 适配器尚未验证部署。此次未调用微信登录、支付、通知或业务写入，未生成或清理业务数据。下一阶段需要为业务 smoke 接入可验证的测试身份与资源，采集业务规模和监控后执行完整 capacity.js smoke。不得把本次基础链路结果当作完整业务流程或 100 用户验收。
