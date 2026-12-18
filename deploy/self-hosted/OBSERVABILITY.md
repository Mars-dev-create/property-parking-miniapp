# 生产可观测性与告警接入

本项目不在业务服务器内捆绑 Tempo、Loki、Prometheus 和 Grafana。JSON 安全日志始终写 stdout；API 与三个 worker 已具备标准 OTLP/HTTP trace 和低基数 metrics 能力，但生产可在选定托管或独立观测平台后再启用。平台账号、采集器和告警接收人属于可选生产基础设施，不能用进程内健康数据冒充。

## 信号合同

四个进程使用稳定 service name：

- `property-parking-api`
- `property-parking-outbox`
- `property-parking-export`
- `property-parking-statistics`

`OTEL_SERVICE_NAMESPACE` 可整体替换 `property-parking`，但一次发布内必须固定。不得加入租户、小区、用户、请求 ID 或主机名等高基数值。

API 使用 FastAPI instrumentation 输出服务端 request trace 和 HTTP metrics。微信 code2session 只输出固定 `wechat.code2session` span，属性仅含 peer host、443、GET 与固定 route；禁止记录完整 URL、query、AppID、AppSecret、微信 code 或响应正文。worker 输出 `worker.<role>.cycle` span，不记录任务 payload、租户、用户或文件内容。

所有 trace 在交给 OTLP exporter 前统一清理：删除 `http.url`、`http.target`、`url.full`、`url.path`、peer 地址、User-Agent、认证头和正文属性，仅保留框架解析出的低基数 `http.route`。exception event 只保留 `exception.type` 与 `exception.escaped`，status description、异常消息和 stacktrace 不导出。该边界已用本地真实 OTLP protobuf 接收端覆盖恶意 token、AppSecret、微信 code、手机号、query、路径标识和本地路径。

JSON 日志固定包含 timestamp、level、logger、message、service、service_role、environment 和 version；请求上下文存在时增加 request_id、trace_id、span_id。异常只记录类型，不记录异常正文或 traceback，避免连接串、本地路径或第三方响应泄漏。Authorization、password、secret、session_key、wechat_code、Bearer token 和中国大陆手机号模式会二次脱敏。

## 发布配置

未接入 APM 时使用以下基线，健康检查、请求 ID 和 JSON 日志仍然有效：

```dotenv
LOG_FORMAT=json
OTEL_ENABLED=false
```

需要接入 APM 时，再从 Secret Manager 注入以下值，不得写入 Git、镜像、前端或命令行参数：

```dotenv
LOG_FORMAT=json
OTEL_ENABLED=true
OTEL_SERVICE_NAMESPACE=property-parking
OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=https://otel.example.com/v1/traces
OTEL_EXPORTER_OTLP_METRICS_ENDPOINT=https://otel.example.com/v1/metrics
OTEL_EXPORTER_OTLP_HEADERS=Authorization=Bearer%20<secret-manager-value>
OTEL_EXPORTER_OTLP_TIMEOUT_SECONDS=5
OTEL_TRACE_SAMPLE_RATIO=0.1
OTEL_METRIC_EXPORT_INTERVAL_SECONDS=60
```

两类 endpoint 必须是非 loopback 的完整 HTTPS signal URL。认证 header 使用逗号分隔、URL 编码的 `name=value`；真实值只存在 Secret Manager。`preflight.sh` 始终拒绝 console 日志；当 `OTEL_ENABLED=true` 时，还会在迁移前拒绝错误 endpoint、零采样和占位认证 header。

## 首次接入验收

1. 在 APM 创建独立的 production environment、数据保留策略和访问控制；开发人员默认只读，只有值班负责人可修改告警。
2. 配置 OTLP traces/metrics 接收端，并由宿主机日志 agent 采集 Compose stdout；日志解析失败时保留原始行但不得改成采集 `.env` 或 volume 内容。
3. 先运行 `./preflight.sh`，确认配置在数据库迁移前通过。
4. 部署后运行 `./postdeploy_smoke.py`。它为每个 API 请求发送 sampled W3C `traceparent`，并验证响应 `X-Trace-ID` 与请求 trace 一致。
5. 从成功输出复制 `sampled_runtime_trace_id`，在 2 分钟内于 APM 查询；必须看到 `property-parking-api` 的 `/api/v1/health/runtime` server span，且 span 中没有 Authorization、operator token、业务 payload、租户或用户字段。
6. 在日志平台按同一 trace ID 查询，确认 JSON 字段可解析且能与 span 互跳。没有业务日志时，可用一次受控的无权限请求产生固定安全日志；不得提交真实手机号、车牌或微信 code 作为探针。
7. 等待至少一个 metrics export interval，确认 HTTP request count/duration 与 active request 指标可查询，并按 service/environment 聚合。
8. 保存 APM 查询截图或导出、告警规则版本、接收人和演练时间到仓库外发布记录；不得保存 token 或业务明细。

## 最小告警集

所有告警连续两次异常才触发，连续两次恢复才关闭。告警标签只允许 environment、service、route template、status class 和固定 reason code。

| 告警 | 条件 | 优先级 | 首要动作 |
|---|---|---:|---|
| TelemetryMissing | 任一运行中 service 5 分钟无 trace、metric 和日志 | P1 | 检查 collector、网络和 exporter 配置；业务健康正常时不要重启数据库 |
| ApiUnavailable | `/health/ready` 连续两次非 200 或 status 非 ready | P0 | 从负载均衡摘除 API，检查数据库和三个存储目录 |
| ApiErrorRate | 5 分钟 5xx 比例大于 2% 且至少 20 个请求 | P1 | 按 trace ID 定位固定 route 与异常类型，禁止记录请求正文 |
| ApiLatency | 5 分钟 p95 大于 1 秒且至少 20 个请求 | P1 | 检查 route、数据库池、锁等待和下游，不先盲目扩连接 |
| OutboxUnavailable | outbox status unavailable 或无近期 worker | P0 | 恢复 Outbox worker，确认积压年龄下降 |
| OutboxDegraded | dead letter、failed、stale lock 或积压超过 30 秒 | P1 | 修复根因后按单事件 dry-run/版本锁定重放 |
| DatabasePoolSaturated | API checked_out 达到 10 | P1 | 查慢请求和连接泄漏；不得只提高 max_connections |
| ExportDelayed | failed/stale lock 或最老排队超过 300 秒 | P2 | 恢复 Export worker 或缩小导出范围 |
| StatisticsDelayed | failed/dead letter/stale lock 或未处理超过 5 秒 | P2 | 恢复 Statistics worker，必要时维护窗重建投影 |
| StorageFailure | file/import/export 固定失败指标增加 | P1 | 检查磁盘、权限、volume 和对象可读性 |

P0 至少路由给主值班人和备份值班人，P1/P2 路由给运维群并具备升级超时。接收端必须实际完成一次触发与恢复演练；只保存“规则已创建”截图不能证明路由可用。

## 回滚与失效边界

OTLP exporter 失败不能阻塞业务请求或 worker 事务。发现 exporter 引起资源异常时，先保留 trace ID、容器指标和配置版本，再回滚到上一版镜像；不得为了消除告警关闭 readiness、删除资源限制或把敏感字段加入日志。未启用 OTEL 的环境不得宣称外部 APM/metrics/告警验收通过；但这不阻塞已通过 JSON 日志、健康检查和备份恢复验证的业务发布。
