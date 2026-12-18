# 容量压测服务器信息门禁证据

- 核验时间：2026-09-06T22:27:58+08:00。
- 输入文件：用户指定的服务器信息文件；大小 81 bytes，5 个非空行。
- 输入 SHA-256：`1A972E1804738FB6278952CA4478E4BEDF6CCF1481066AEA1F5FF2B7A4310317`。
- 脱敏字段：host、port、user、一个敏感字段。敏感值未输出、复制或保存。
- 服务器标识：存在非本机标识；具体 host、端口、用户名和敏感值不写入证据。
- 开发/非生产声明：用户在后续消息中明确声明为开发服务器，`verified`（用户声明）。
- 当前执行授权：用户明确授权立即测试，`verified`（当前授权）。
- 独立压测机完整证据：未发现，`not verified`。
- 测试账号、login code、隔离数据、数据规模和清理方案：未发现，`blocked`。
- 微信/支付/通知模拟或禁用证据：未发现，`blocked`。
- 主机、容器、Nginx/API、PostgreSQL 和压测机监控证据：未发现，`blocked`。
- 本地 k6 v2.2.0、1 MiB PNG、5 MiB PNG：存在，`passed`。
- `perf/k6/accounts.json`、`perf/k6/login-codes.json`：不存在，`blocked`。
- 目标端口连通性：`passed`。
- SSH：执行 1 次不使用密码的 BatchMode 只读认证探测；结果 `no-noninteractive-auth`，未输出 host/user/error 原文。
- 密码使用：0。
- HTTP 请求：0。
- 100 VU 结论：`blocked`。
