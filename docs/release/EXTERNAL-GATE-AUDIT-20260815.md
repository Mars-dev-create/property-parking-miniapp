# 外部门禁执行记录 2026-08-15

## 结论

正式 H5、API、PostgreSQL schema 和微信开发版已完成本轮发布。运行时代码对应 `62d0cb3`：生产关闭 OTLP 外发，但保留 JSON 安全日志、健康检查、request ID、W3C trace context 与 `X-Trace-ID`；如后续启用 OTLP，HTTPS endpoint、采样、namespace 和认证 header 仍按 fail-closed 合同校验。

`REAL-WECHAT-REVIEW` 与 `OBSERVABILITY-DEPLOYMENT` 继续保持 `partial`：前者还缺 iOS/Android 真机、隐私/类目核验和提审结果；后者还缺可选的外部日志/APM 平台、告警接收人与触发/恢复送达演练。它们不再阻塞当前 H5/API 与微信开发版交付。

## 代码与制品

- `origin/main` 与 `enterprise/main` 均已顺序推送到 `62d0cb3`；每次 pre-push full 均通过。
- 运行时策略提交为 `54fb551`，发布后 smoke 合同修正提交为 `62d0cb3`。
- 最终 release：`prod-20260814T194853Z-62d0cb3`。
- 最终只读 manifest 绑定 commit `62d0cb3`、migration head `20260814_0030`、H5 240 个文件、mp-weixin 400 个文件和当前运行后端镜像 sha256。
- 完整门禁结果：后端 `309 passed / 78 skipped`、前端 `175/175`、Playwright `26/26`，H5/mp-weixin production build、CSP、安全/依赖、备份恢复、Harness 和知识库 full 全部通过。

## 生产备份、迁移与切换

- 发布前已保存 PostgreSQL、附件、导入工作簿和导出文件四类同时间点备份，生成 SHA-256 清单并将文件权限收敛为只读。
- 数据库备份已恢复到明确命名的隔离数据库；migration head 为 `20260814_0030`，tenant/community/plan/role/user profile 核心计数一致，验证后仅删除本次临时恢复库。
- 上一版四个应用镜像已按 release 标记，旧 release 与备份均保留，可按手册回滚；未执行 downgrade、删 volume 或清库。
- 一次性 Alembic 完成后，PostgreSQL、API、Outbox worker、Export worker、Statistics worker 全部 healthy。
- `/opt/property-parking/current` 与 H5 `current` 已原子切到最终 release；Nginx 配置与 release 一致，`nginx -t` 和 reload 成功。
- 生产 `.env` 保持 root 受控和 `0600`，已原子设置 `LOG_FORMAT=json`、`OTEL_ENABLED=false`，且保存发布前配置备份；没有把 secret 写入 Git、前端、manifest 或日志。

## 线上只读 smoke

`deploy/self-hosted/postdeploy_smoke.py` 已在正式 HTTPS 域名通过以下检查：

- H5 首页和工作台 SPA 深链；
- CSP、Permissions-Policy、HSTS、nosniff、SAMEORIGIN 与 Referrer-Policy；
- API live、ready、outbox、runtime；
- GET 与 PUT CORS 预检；
- 端到端 `X-Request-ID`；
- ready/runtime 的 sampled W3C trace context 与 `X-Trace-ID`。

`/health/live` 继续排除在 tracing instrumentation 外，避免高频存活探针污染未来 APM；smoke 不再错误要求该端点返回 trace ID，但 ready、outbox、runtime 仍严格验证 trace 链路。最终 runtime trace ID 已由 smoke 生成并验证，未写入本记录。

## 微信开发者工具

- 微信开发者工具版本 `2.02.2608122`，CLI 登录状态为 `true`。
- AppID `wxeba2686d00f4e0ad` 的 mp-weixin production build 已上传为 `1.0.1`。
- 上传包大小 `2,077,005 bytes`，描述绑定运行时 commit `62d0cb3`。
- 尚未完成 iOS/Android 真机 smoke、隐私指引/类目复核和正式提审，因此不得把微信外部门禁标记为 done。

## 剩余外部门禁

1. 在 iOS 与 Android 真机验证微信登录、五模块导航、授权拒绝/失败回退、上传下载和真实域名白名单。
2. 完成小程序隐私指引、服务类目和提审，记录审核结果。
3. 需要更强运维能力时再接入托管日志/APM，启用 OTLP 并完成真实 trace/metrics/logs 到达与告警触发/恢复演练。
4. 微信支付、订阅消息真实投递和生产 Agent 仍按各自外部门禁单独交付。
