# 容量测试本地就绪证据

- 时间基线：2026-09-06 20:51:06 +08:00。
- k6：v2.2.0，Windows amd64，commit `00a9a1b7f5`，Go 1.26.5。
- 下载源：Grafana k6 官方 GitHub Release；未触发镜像切换。
- 观察平均下载速度：815.8 KiB/s；归档大小约 29.91 MiB。
- 官方 SHA-256：`ceb2b1e1cf9dbe1303c6c33ec83ffda86dda5c610b4def92064d3c7ebae8d9f4`；本地校验 `passed`。
- `k6 inspect --execution-requirements perf/k6/capacity.js`：smoke/capacity/arrival/login/upload 均 `passed`。
- 150 VU / 10 分钟稳态解析：`maxVUs=150`；恢复观察在卸载与 30 秒 graceful window 后开始，持续 180 秒且不发送 HTTP；总窗口约 16 分 5 秒。
- 安全门禁负向运行：`passed`；`setup()` 因七项环境门禁、目标标识、数据规模、版本和占位 Token 缺失而退出，业务场景进度 0%，没有进入 HTTP 请求函数。
- 延续审查后再次运行安全门禁负向测试：`passed`；同时拒绝占位 access/refresh token 和 mock login code，原始/有效 RPS 均为 0。
- 修正后重新执行 k6 v2.2.0 离线解析：smoke、capacity、soak、arrival、login、upload 均 `passed`；arrival 的 10/s 明确为业务操作到达率，不冒充 HTTP RPS。
- 容量/稳定性汇总已改为仅按稳态秒数计算原始/有效 RPS；请求样本带角色标签，角色计数只覆盖本轮 VU 账号池。
- `observed_active_requests` 未提供，状态 `unknown`；必须使用独立 OTLP/APM 的 Nginx/API active-request 证据，不能以 Little's Law 估算冒充实测。
- 最终离线验证：六种 k6 模式、Python AST、PowerShell parser、原生 Git Bash `bash -n`、示例 JSON、PNG 字节数/签名、任务 whitespace 和废弃 RPS 口径扫描均 `passed`。
- 项目 `scripts/verify.sh --quick`：`failed`（原生 Git Bash 已进入测试，现有 knowledge-base 二次同步测试为 `changed=1`，期望 `0`）；本容量任务未修改或绕过该无关失败。
- 1 MiB fixture：1,048,576 bytes；5 MiB fixture：5,242,880 bytes。
- 目标 HTTP 请求：0。目标环境、测试账号和监控缺失，因此 smoke/阶梯/稳定性/到达率均为 `blocked`。

该文件不含 Token、Cookie、密码、目标 URL、个人信息或响应 payload。
