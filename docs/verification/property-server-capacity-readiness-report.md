---
id: property-server-capacity-readiness-report
title: 物业服务器容量压测就绪报告
type: verification
status: active
owner: performance-engineering
canonical_for: property-server-capacity-readiness
created_at: 2026-09-06
updated_at: 2026-09-07
---

# 物业服务器容量压测就绪报告

## 结论

**2026-09-07 12:27 当前结论：核心读取 P95 门槛调整为 <1000 ms 后，完整 1 VU 业务 smoke 通过（P95 644.555 ms，退出码 0）；随后按 2 分钟爬升、20 分钟稳态执行完整 100 VU 容量轮，达到 100 VU 后因 5xx 约 16.04% 超过停止门槛而 `failed`。20 分钟稳态、卸载和恢复观察未完成，不能据此声明支持 100 名在线用户。旧 500 ms 失败结果保留。**

已重新核验真实 release 部署，并部署独立测试 API、HTTPS WeChat Mock 与专用数据库，执行完整 1 VU smoke 和一次 100 VU 容量轮。本次两轮生成的数据均已清理，已有业务数据指纹保持一致，现有部署未替换。详见 [完整业务 smoke 报告](property-capacity-business-smoke-report.md) 与 [100 VU 容量报告](property-server-capacity-100vu-report.md)。

以下为 2026-09-06 的历史就绪核验和当时阻塞项，不代表当前尚未访问远端或尚未执行业务请求。

## 历史结论与前置检查

**当时 100 VU：`blocked`，尚不能判定通过。**

本轮已收到用户对开发环境与当前测试窗口的授权，并完成代码库、OpenAPI、静态部署定义、k6 脚本和本地工具的验证；但 API 目标 URL、远端只读访问、独立压测机证据、隔离测试账号/数据/模拟服务，以及主机、容器和 PostgreSQL 实时监控仍未具备。依据安全门禁，没有向任何业务目标发送请求。

## 适用口径

| 项目 | 当前口径 | 状态 |
|---|---|---|
| 被测版本 | 实际远端镜像摘要/发布 ID 未提供；本地 k6 为 v2.2.0 | `not verified` |
| 数据规模 | 计划参考下限：20 楼栋、2,000 户号、1,000 车位、500 商铺、5 年账单/水电；远端实际规模未知 | `not verified` |
| 角色比例 | 由隔离 `accounts.json` 实际记录统计；尚未提供 | `blocked` |
| 工作人员操作权重 | 首页 30%、查询 25%、详情 20%、统计 15%、写入 8%、上传 2% | `inference` |
| 居民操作权重 | 尚未由业务方确认；脚本当前执行 profile + resident dashboard | `not verified` |
| 思考时间 | 闭环 VU 默认 3–8 秒；固定到达率为 0 | `inference` |
| 有效 RPS | 未执行；429、非 2xx 和业务校验失败不计入有效吞吐 | `unknown` |
| 并发请求数 | 未执行；后续同时报告监控实测值与 `RPS × 平均响应秒数` 估算 | `unknown` |

因此“约 100 名在线用户”不能简化为 100 个静默会话，也不能只用 VU 数得出容量结论。最终报告必须同时给出角色比例、活跃模型、每次操作的 HTTP 扇出、有效 RPS、实际 active requests 和数据规模。

## 已验证项

| 检查 | 证据 | 结果 |
|---|---|---|
| OpenAPI 路径与请求体 | `openapi/openapi.json` | `passed` |
| 静态 Compose 资源定义 | `deploy/self-hosted/compose.yaml` | `passed`（仅静态） |
| 静态 API 连接池默认值 | `deploy/self-hosted/.env.example`、`backend/app/core/config.py` | `passed`（仅静态） |
| k6 下载 | 官方 GitHub v2.2.0，SHA-256 `ceb2b1e1cf9dbe1303c6c33ec83ffda86dda5c610b4def92064d3c7ebae8d9f4` | `passed` |
| k6 脚本解析 | v2.2.0 `inspect --execution-requirements` | `passed` |
| 上传文件生成 | 1,048,576 与 5,242,880 字节 PNG | `passed` |
| 账号/角色/写资源门禁 | 参与账号、Token、工作人员楼栋及 mock login code 的占位/重复值会在 HTTP 前阻断；角色只允许 staff/resident | `passed`（离线负向） |
| 测量口径 | 容量/稳定性只以稳态请求数除以稳态秒数；到达率控制项明确为业务操作/秒，HTTP RPS 由实际请求计数得出 | `passed`（离线解析） |
| Python/PowerShell/Bash、JSON、PNG 与 whitespace | 原生 Python、PowerShell、Git Bash 及 Git 离线检查 | `passed` |
| HTTP smoke/阶梯/稳定性/到达率 | 安全门禁未满足，未发送请求 | `blocked` |

静态部署定义为 PostgreSQL 1 CPU/1,024 MiB、API 1 CPU/768 MiB、Outbox 0.5 CPU/512 MiB、Export 1 CPU/768 MiB；API 默认连接池为 5 + 5 overflow、等待 5 秒。这些不是远端生效值，不可替代 `docker compose config` 的脱敏摘要、镜像 digest、cgroup、容器重启和实时资源证据。

## 阻塞项

1. 目标 URL、服务器身份、环境所有者和隔离/获批声明缺失。
2. 独立压测机与被测服务器分离证据缺失。
3. 实际镜像摘要、Compose 生效配置摘要、容器数量/配额/OOM/重启和服务器实时资源缺失。
4. 隔离测试租户/小区、每 VU 独立账号、权限、Token、UUID、可写楼栋、当前 version 和清理方案缺失。
5. 微信模拟 code、支付/通知禁用或模拟证据缺失。
6. 主机/容器/Nginx/API/PostgreSQL/压测机监控与至少 15 秒采样能力缺失。
7. 实际数据规模、角色比例、居民操作模型和固定到达率目标业务操作数/秒未确认。

现有代码库的开发辅助能力不能替代以上远端前置条件：`WECHAT_AUTH_MODE=development_persona` 的开发身份登录仅在 `development` 环境启用，且登录接口拒绝非服务器本机回环来源；`seed_h5_demo.py` 也只接受服务器本机回环 PostgreSQL 上的固定专用演示数据库。因此，独立压测机不能直接借用该开发登录，并且不能在未核验的远端数据库上运行现有重置/造数脚本。测试环境必须以 `WECHAT_AUTH_MODE=test_mock` 指向隔离 HTTPS Mock，并由环境所有者提供专用数据边界及已演练的清理方案。

脚本输出中的 `observed_active_requests` 在缺少外部证据时固定为 `null`。实际并发请求必须从已验证的 Nginx/API OTLP/APM active-request 时间序列导出，不能用 k6 VU、batch 宽度或 Little's Law 估算替代。

## 项目级验证限制

此前在 WSL 运行 `scripts/verify.sh --quick` 时，PATH 命中 Windows `rg.exe` 并以 `Exec format error` 退出；未重复该无效路径。随后使用原生 Git Bash，前置检查通过，但 `knowledge_base.tests.test_store.KnowledgeStoreTest.test_second_sync_does_not_reindex_unchanged_sources` 失败：期望 `changed=0`，实际 `changed=1`（10 个测试，约 82 秒）。该失败不在本容量测试改动范围内，本轮未修改、跳过或降低其断言，因此项目级 quick 验证状态仍为 `failed`。

## 服务器信息补充核验（2026-09-06 22:27 +08:00）

用户提供的服务器信息文件已进行脱敏字段核验。文件存在，大小 81 bytes、5 个非空行，SHA-256 为 `1A972E1804738FB6278952CA4478E4BEDF6CCF1481066AEA1F5FF2B7A4310317`；字段仅识别为 host、port、user 和一个敏感字段，敏感值未输出、复制或写入报告。

| 门禁 | 脱敏观察 | 状态 |
|---|---|---|
| 目标服务器标识 | 存在非本机服务器标识 | `verified` |
| 隔离且非生产环境 | 用户随后明确声明为开发服务器 | `verified`（用户声明） |
| 获批窗口 | 用户明确授权当前直接测试 | `verified`（当前授权） |
| 独立压测机 | 目标标识与本机不同，但缺少双方主机证据/空闲基线 | `not verified` |
| 服务器连通性 | 目标端口可达；不使用密码的 SSH BatchMode 认证不可用 | `verified`（仅传输层） |
| 测试账号与登录 code | `accounts.json`、`login-codes.json` 均不存在 | `blocked` |
| 隔离数据与规模 | 无测试租户/小区、可写资源、数据规模或清理方案 | `blocked` |
| 微信/支付/通知模拟 | 无模拟或禁用证据 | `blocked` |
| 主机/容器/Nginx/API/PostgreSQL 监控 | 无接入与采样证据 | `blocked` |
| 本地工具 | k6 v2.2.0 与两份 PNG fixture 存在 | `passed` |

环境性质和当前执行授权已经满足，但其余硬门禁仍不满足：没有隔离业务账号/login code、模拟依赖、隔离数据规模与清理方案，也没有 Nginx/API/PostgreSQL/压测机监控。已完成一次不使用密码的 SSH BatchMode 只读认证探测，结果为无非交互认证；没有使用敏感字段。不得绕过这些条件执行 1 VU smoke 或业务压测。**截至 2026-09-06 的记录**，100 VU 总体结论为 `blocked`，HTTP 请求数为 0；后续实际执行结果见本报告顶部和 100 VU 容量报告。

## 测试部署打包核验（2026-09-06 23:27 +08:00）

- `deploy/self-hosted/.env.test.example` 的 Docker Compose 静态配置解析已通过；该模板选择 `APP_ENV=test` 和 `WECHAT_AUTH_MODE=test_mock`，不包含真实凭据。
- 后续复核确认 Docker Desktop Linux daemon 已启动；使用 `PROPERTY_APP_ENV_FILE=.env.test.example` 的修正命令完成 Compose 静态解析，并启动了本地应用镜像构建。基础镜像下载仍在进行，尚未产生可传输测试镜像包。
- 用户明确授权后，以严格 known-hosts 主机密钥校验和内存凭据完成了一次只读 SSH 预检。远端为 Linux，Docker/Compose 可用；但 `/opt/property-parking/deploy/self-hosted`、其 `compose.yaml` 与 `.env.test` 均不存在。实际 HTTPS WeChat Mock 地址、证书和测试机密尚未提供或验证，不能用模板占位值启动认证链路。未传输文件、未修改远端部署。

## 后续验收

门禁补齐后按以下顺序执行，任何一级失败或资源未恢复都不能升级：

- 1 VU smoke。
- 登录与上传限流专项。
- 10/30/50/80/100/150 VU：各 2 分钟爬升，稳态 5/8/10/10/20/10 分钟，至少 3 分钟恢复。
- 100 VU 通过后做 2 小时稳定性与一次获批的导出/备份干扰。
- 固定到达率测试，记录目标 RPS、实际原始/有效 RPS 与 dropped iterations。

每轮报告按接口/场景输出 P50/P95/P99/max、4xx/5xx/业务失败/429/超时、有效 RPS、并发请求；并关联 CPU/throttling、内存/Swap/OOM、磁盘/inode/await/队列、网络重传/TLS/连接、连接池/活动连接/锁/慢 SQL/临时文件/缓存命中/数据库 I/O。满足计划中的任何立即停止条件即终止。

执行资产见 `perf/k6/README.md`、`perf/k6/capacity.js` 与 `perf/monitor/`。
