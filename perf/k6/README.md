# k6 容量测试执行说明

本目录只允许用于明确隔离且获批的测试环境。`capacity.js` 在 `setup()` 中校验七项安全门禁；未通过时会在第一条 HTTP 请求前退出。

## 1. 当前状态

- k6 脚本：已创建；本地 `k6 v2.2.0 inspect` 通过。
- 1 MiB / 5 MiB PNG：可由 `generate-upload-fixtures.py` 生成，二进制已被 Git 忽略。
- 目标、远端部署、测试数据、账号、监控：尚未提供，禁止发压。
- 账号、Token、登录 code 和结果目录均被 Git 忽略；不要把凭据写入命令历史、日志或报告。

## 2. 下载便携 k6

Windows PowerShell：

```powershell
./perf/k6/download-k6.ps1
```

下载器实时显示百分比与速度。官方源连续 20 秒无数据，或最近 8 秒低于 256 KiB/s 时自动切换 SourceForge 镜像；无论使用哪个源，都必须通过官方 GitHub Release SHA-256 清单后才解压。默认安装到 `.tools/k6/`，不修改系统 PATH。

Debian/Ubuntu 压测机应优先按 Grafana 官方仓库安装：<https://grafana.com/docs/k6/latest/set-up/install-k6/>。不要在被测服务器上安装或运行 k6。

## 3. 测试数据

从示例复制本地文件，然后只在未提交文件中注入隔离账号和 Token：

```powershell
Copy-Item perf/k6/accounts.example.json perf/k6/accounts.json
Copy-Item perf/k6/login-codes.example.json perf/k6/login-codes.json
python perf/k6/generate-upload-fixtures.py
```

每个可能并发执行的 VU 必须有独立账号、access token 和 refresh token。工作人员账号还必须有独立可写楼栋、当前 `version`、楼栋内户号和单元 ID。`building_version` 在每轮前从隔离库重新导出；不能复用上轮已被修改的值。登录 code 必须来自隔离微信模拟服务且每次唯一。脚本会在第一条 HTTP 前拒绝重复/占位账号、Token、楼栋和登录 code，以及未知角色。

角色由 `accounts.json` 的 `role` 决定，报告只统计本轮实际参与的前 N 个账号。工作人员操作权重按操作计：员工首页 30%、查询 25%、详情 20%、统计 15%、楼栋写入 8%、上传 2%；默认思考时间 3–8 秒。居民账号执行 profile + resident dashboard，居民内部操作权重需在正式测试前由业务方确认。

## 4. 必须先确认的门禁

以下变量不能当作“口头绕过开关”。设置为通过前，须在证据目录保存对应的脱敏核验记录：

| 变量 | 必须有的证据 |
|---|---|
| `TARGET_CONFIRMED=isolated-approved` | 环境所有者、窗口、目标标识及非生产确认 |
| `LOAD_GENERATOR_SEPARATE=yes` | 压测机与被测机主机标识不同、压测机空闲基线 |
| `DEPLOYMENT_VERIFIED=yes` | 镜像摘要、脱敏 Compose 生效摘要、容器配额/重启、数据库池 |
| `MONITORING_CONFIRMED=yes` | 主机、容器、Nginx/API、PostgreSQL、压测机指标均可采集 |
| `TEST_DATA_CONFIRMED=yes` | 数据量、租户隔离、账号权限、每 VU 写入资源及清理方案 |
| `MOCK_SERVICES_CONFIRMED=yes` | 微信、支付、通知均指向测试模拟服务或明确不调用 |
| `NO_REAL_SIDE_EFFECTS_CONFIRMED=yes` | 支付、通知、生产微信及真实用户链路不会被触发 |

另需设置 `TARGET_LABEL`、实际 `TEST_VERSION`、`DATA_SCALE_LABEL` 和以 `/api/v1` 结尾的 `BASE_URL`。不要把 Token 作为 `-e` 命令行参数；Token 只放忽略的 `accounts.json`。

## 5. 执行顺序

以下仅是模板，必须由获批测试窗口内的执行人设置环境变量。每个 `capacity` 级别已内置：2 分钟爬升、稳态、15 秒卸载，以及一个仅休眠、不发 HTTP 的 3 分钟恢复观察场景。

1. `MODE=smoke`、`VUS=1`：必须开启登录、写入和上传，覆盖 scope、refresh、首页扇出、cursor、详情、三类统计、PATCH 幂等、1 MiB avatar、5 MiB community logo。
2. `MODE=login`：默认 6 次/分钟、5 分钟，低于当前静态登录限流 10 次/IP/分钟；429 单列且不计有效吞吐。
3. `MODE=upload`：默认 4 次/分钟，轮换 avatar/logo 与 1 MiB/5 MiB；需根据生效限流调整，不能绕过限流。
4. `MODE=capacity`：依次单独运行 10/5、30/8、50/10、80/10、100/20、150/10（VU/稳态分钟）。每级恢复并通过后才升级。
5. 100 VU 通过后运行 `MODE=soak VUS=100 HOLD_MIN=120`。
6. 在 100 VU 稳态窗口由获批运维人员触发一次隔离导出或备份干扰；k6 不负责启动真实备份。
7. `MODE=arrival`：逐级设置 `RATE_OPERATIONS_PER_SECOND`。该值是业务操作到达率，不是 HTTP RPS；混合操作具有不同请求扇出，报告须同时给出目标操作数/秒、实际原始/有效 HTTP RPS、`dropped_iterations` 和平均在途请求估算。

示例（PowerShell 环境变量仅示意，未提供真实值）：

```powershell
$env:MODE = 'capacity'
$env:VUS = '100'
$env:HOLD_MIN = '20'
$env:BASE_URL = 'https://isolated.example.test/api/v1'
$env:TARGET_CONFIRMED = 'isolated-approved'
$env:LOAD_GENERATOR_SEPARATE = 'yes'
$env:DEPLOYMENT_VERIFIED = 'yes'
$env:MONITORING_CONFIRMED = 'yes'
$env:TEST_DATA_CONFIRMED = 'yes'
$env:MOCK_SERVICES_CONFIRMED = 'yes'
$env:NO_REAL_SIDE_EFFECTS_CONFIRMED = 'yes'
$env:TARGET_LABEL = 'isolated-capacity'
$env:TEST_VERSION = 'sha256:<actual-image-digest>'
$env:DATA_SCALE_LABEL = '<actual-sanitized-scale>'
$env:ACCOUNTS_FILE = './accounts.json'
$env:ENABLE_MUTATIONS = 'yes'
$env:ENABLE_UPLOADS = 'yes'
$env:UPLOAD_1M_PATH = './fixtures/perf-1mib.png'
$env:UPLOAD_5M_PATH = './fixtures/perf-5mib.png'
$env:SUMMARY_JSON = './results/100-vu-summary.json'
& ./.tools/k6/v2.2.0/k6-v2.2.0-windows-amd64/k6.exe run --out json=./perf/k6/results/100-vu-raw.json ./perf/k6/capacity.js
```

路径传给 `open()` 时以 `capacity.js` 所在目录为基准；`SUMMARY_JSON` 和 `--out` 以当前工作目录为基准。先创建结果目录。

## 6. 指标口径

- 有效请求：2xx、响应结构/关键 ID 校验通过且非 429。
- 容量/稳定性模式的有效 RPS 只使用 `measured_effective_requests ÷ 稳态秒数`；原始 RPS 使用 `measured_requests ÷ 稳态秒数`，排除爬升、卸载和恢复观察。固定到达率/专项模式按其调度窗口计算。全程 k6 rate 仅作诊断，不得冒充稳态 RPS。
- 平均在途请求估算：`RPS × 平均响应秒数`。这是 Little's Law 估算，不是峰值；实际并发请求数以 Nginx/API active-request 监控为准。
- 登录、上传、核心读、核心写和每个 endpoint 均有独立角色/场景 tags 与 Trend；P50 用 `med`，并输出 P95/P99/max。
- 核心读 P95 门槛按用户 2026-09-07 指令调整为 `<1000 ms`；P99 仍为 `<1000 ms`，其余门槛不变。旧门槛运行记录保留原始结果。
- `server_error_rate`、`timeout_rate`、`rate_limited_rate`、`business_failure_rate` 与 4xx/5xx/429/超时计数分开记录。
- `http_req_connecting`、`http_req_tls_handshaking`、`data_sent/received` 由 k6 内置指标提供。

k6 阈值只用于验收，不足以表达“持续 60 秒/2 分钟”的全部立即停止条件。执行人必须同时盯住 `perf/monitor/` 的主机/数据库/压测机证据；满足计划中的任何停止条件应立即终止当前 k6 进程并标记该轮 `failed` 或 `not verified`。

Linux 主机和压测机可先分别保存静态快照，再在整个“爬升 + 稳态 + 卸载 + 恢复”窗口运行实时采集；目录必须预先创建在本轮 `harness/evidence/` 下：

```bash
./perf/monitor/collect-host.sh harness/evidence/<run-id>
./perf/monitor/collect-load-generator.sh harness/evidence/<run-id>
./perf/monitor/collect-live.sh harness/evidence/<run-id> <total-seconds> 5
```

`collect-live.sh` 每 5 秒保存 MemAvailable/Swap/PSI、磁盘空间/inode、TCP/重传、Docker CPU/内存/网络/块 I/O/OOM/重启，以及 cgroup `cpu.stat` throttling 和 `memory.events`；若已安装 sysstat/procps，还并行保存 vmstat、mpstat、iostat、sar、pidstat。PostgreSQL 在每级开始和结束使用 `postgres-snapshot.sql` 保存只读快照；连接凭据由现有安全通道提供，不写入脚本或证据。Nginx/API 实测 active requests 必须从已验证的外部 OTLP/APM 平台另行导出并按时间戳关联；当前脚本不会把 Little's Law 估算冒充实测并发。
