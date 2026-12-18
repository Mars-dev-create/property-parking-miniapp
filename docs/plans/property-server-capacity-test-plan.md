---
id: property-server-capacity-test-plan
title: 物业服务器容量与压测方案
type: plan
status: draft
owner: performance-engineering
canonical_for: property-server-capacity-test-plan
created_at: 2026-09-06
updated_at: 2026-09-07
---

# 物业服务器容量与压测方案

## 1. 目标与范围

评估 Debian 13.2 64 位、4 核 CPU、4 GB 内存、40 GB 系统盘的单机是否能在当前版本和目标数据规模下支撑约 100 名在线用户。范围包括 API、PostgreSQL、Nginx、后台 worker、本地文件存储和核心业务接口；压测机必须与被测机分离。

初版仅完成静态评估。2026-09-07 已按用户授权部署独立测试栈并执行完整 1 VU smoke；用户随后将本容量测试核心读 P95 门槛调整为 <1000ms，重跑通过。随后执行 100 VU 容量轮，达到 100 VU 后因服务端 5xx 超过停止门槛而失败，20 分钟稳态未完成，不能据此判定支持 100 人在线。实际结果和边界见 [业务 smoke 报告](../verification/property-capacity-business-smoke-report.md) 与 [100 VU 容量报告](../verification/property-server-capacity-100vu-report.md)。下文静态部署信息和历史验收目标保留其原始口径，本容量测试当前门槛以第 9 节为准。

## 2. 已验证项目现状

| 项目 | 现状 | 状态 |
|---|---|---|
| 前端 | `frontend/`，uni-app + Vue 3 + TypeScript + Pinia，支持 H5/微信小程序 | `verified` |
| 后端 | `backend/`，Python 3.12、FastAPI、Uvicorn、SQLAlchemy async、asyncpg | `verified` |
| 数据库 | PostgreSQL 16；API 使用异步 SQLAlchemy 连接池 | `verified` |
| 缓存 | 未在已检查依赖、源码和 Compose 中发现 Redis/Memcached；统计使用业务表和月度快照 | `verified` |
| 部署 | Docker Compose：PostgreSQL、API、Outbox worker、Export worker；Nginx 提供 HTTPS/H5 | `verified` |
| 文件 | 附件、导入、导出写入受控本地 volume | `verified` |
| 监控能力 | readiness/runtime、worker 心跳、连接池快照、进程内低基数指标、可选 OTLP | `verified` |
| 外部 APM/告警 | `OTEL_ENABLED` 默认 `false`；线上是否接入未知 | `unknown` |
| 初版引用的验收目标 | 40–50 名内部员工并发；核心读 API P95 < 500ms；核心写 API P95 < 800ms；服务端错误率 < 1%；本容量测试核心读门槛已按第 9 节用户指令调整 | `verified` |

当前 Compose 未运行 Statistics worker，统计接口直接读业务表和月度快照；验收文档仍包含 Statistics worker 要求，线上采用哪一套配置需核对，状态为 `unknown`。

## 3. 部署资源配额与信息缺口

### 3.1 当前 Compose 配额

| 服务 | 内存上限 | CPU 上限 | 应用数据库连接预算 |
|---|---:|---:|---:|
| PostgreSQL | 1024 MiB | 1.0 核 | 服务端 `max_connections` 待查 |
| API | 768 MiB | 1.0 核 | 5 + 5 overflow |
| Outbox worker | 512 MiB | 0.5 核 | 2 |
| Export worker | 768 MiB | 1.0 核 | 2 |
| 合计上限 | 3072 MiB | 3.5 核 | 14 条应用连接 |

4 GB 主机还需容纳内核、Docker、Nginx、日志、备份和文件系统缓存；“容器上限合计”不等于可用余量。若线上仍启用旧的 Statistics worker 配置，内存压力会更高。

### 3.2 必须在压测前补齐

- 实际镜像摘要、Compose 生效文件、容器数量、cgroup 配额和重启次数。
- CPU 型号/steal、可用内存、Swap、磁盘类型/IOPS、剩余空间、带宽上限和网络延迟。
- 用户角色与活跃比例、操作频率、小区/楼栋/户号/车位/商铺/账单规模。
- PostgreSQL `max_connections`、库大小、索引、慢 SQL、锁等待、临时文件、autovacuum、WAL/备份增长。
- 测试账号、测试租户/小区、有效权限、微信模拟服务、上传文件和数据清理方案。
- APM/日志/告警是否实际接收信号；当前状态 `unknown`。

### 3.3 计划假设

以下负载模型按“物业工作人员为主、查询多于写入、100 人在线但非 100 人持续发请求”制定，均为 `inference`。若实际用户以业主工作台、批量抄表、导入或支付为主，应单独调整模型。

## 4. 主要风险

- API 和 PostgreSQL 各限制为 1 核；主机有 4 核不代表应用或数据库可使用 4 核。
- 四个当前容器内存上限合计约 3 GiB，4 GB 主机给宿主机和文件缓存留下的余量可能不足。
- 无 Swap 时突发内存更容易 OOM；持续换页会显著拉高 P99。
- 40 GB 系统盘同时承载镜像、数据库/WAL、附件、导入导出、日志和备份，空间与 I/O 可能成为先发瓶颈。
- 鉴权、权限范围和套餐判断会访问数据库；连接池默认为 API 5 + 5，池等待上限 5 秒。
- API SQL statement timeout 为 3 秒、锁等待为 2 秒；慢查询或锁竞争会转化为尾延迟和超时。
- 楼栋首页在列表、详情后按单元请求户号，单页请求数随单元数扇出；统计接口含多次聚合查询。
- 上传先读入内存，文件保存包含同步本地 I/O；上传与导出可能和 API 争用内存及磁盘。
- 登录默认每 IP 10 次/分钟，头像上传每用户每 10 分钟 20 次；429 必须单列，不能计为有效吞吐。
- 外部微信、支付、通知不得在生产压测中真实调用；否则结果和风险均不可接受。

## 5. 接口与业务场景

所有路径默认带 `/api/v1` 前缀。

| 场景 | 接口/链路 | 负载与验证重点 |
|---|---|---|
| 登录 | `POST /auth/wechat/login` → `GET /auth/session/scopes` → `POST /auth/session/scope` | 微信 code 由模拟服务一次性签发；验证隐私同意、会话和作用域；登录限流单独测试 |
| 续期 | `POST /auth/refresh` | access token 默认 15 分钟；错峰刷新，验证旋转和并发 refresh 行为 |
| 员工首页 | `GET /profile`、`GET /auth/session/scopes`、可选 `GET /communities`、`GET /buildings`、`GET /buildings/{id}`、各 `GET /units/{unit_id}/rooms` | 按前端并行关系建模；记录整页耗时、扇出请求数和权限差异 |
| 居民首页 | `GET /resident/dashboard` | 与员工首页分开统计，不混用角色数据 |
| 查询 | `GET /buildings?page_size=20`、关键字、`status`、`overdue_only`、cursor | 热数据、冷数据、无结果、后续游标和授权范围 |
| 详情 | `GET /buildings/{building_id}`、`GET /rooms/{room_id}` | 热点与分散资源各一组；校验返回资源 ID |
| 统计 | `GET /statistics/dashboard`、`/summary`、`/overview`、趋势/明细接口 | 5 年账单/水电记录、不同月份和权限范围；监控聚合 SQL |
| 写入 | `PATCH /buildings/{building_id}`，请求含 `name`、`version`、UUID `Idempotency-Key` | 测试楼栋按 VU 隔离；验证幂等、版本冲突、事务一致性和写后查询 |
| 上传 | `POST /profile/avatar` multipart `file`；另测社区 logo | 100 KiB、1 MiB、5 MiB 文件分组；验证限流、内存峰值、磁盘 I/O 和内容可读 |

支付、账单发布、导入和真实第三方调用默认不进入混合场景；需要覆盖时必须在隔离环境使用模拟服务、影子数据和独立清理方案。

建议测试数据至少满足现有验收下限：20 个楼栋、2,000 个户号、1,000 个车位、500 个商铺、5 年账单与水电记录；另准备每个 VU 独立测试账号及写入资源。

## 6. 在线用户、并发请求与 RPS 模型

- **在线用户**：已登录并可能操作的用户数，不等于同时发请求数。
- **并发请求**：某一时刻尚未完成的 HTTP 请求数。
- **RPS/QPS**：每秒完成的 HTTP 请求数；数据库 SQL 速率另行记录。

```text
RPS ≈ 在线人数 × 活跃比例 × 每次操作请求数 ÷ 操作间隔秒数
平均在途请求数 ≈ RPS × 平均响应时间(秒)
```

初始操作权重（`inference`，按操作而非 HTTP 请求计）：首页 30%、查询/筛选/分页 25%、详情 20%、统计 15%、编辑 8%、上传 2%。操作间隔 3–8 秒。首页的多个单元请求必须计入实际 HTTP RPS，不能把操作权重直接当作请求权重。

除闭环 VU 外，另做固定到达率场景，逐步提高 RPS，防止响应变慢时闭环模型自动降低发压量。L1 单接口场景 Think Time=0；L2 混合场景 Think Time=500ms；L3 全链路 Think Time=1–3s，均为 `inference`。

## 7. 阶梯压测方案

每级独立保存结果；通过并确认恢复后再进入下一级。爬升 2 分钟，稳态时间如下，结束后至少观察 3 分钟恢复期。

| 活跃并发用户/VU | 稳态时间 | 目的 |
|---:|---:|---|
| 10 | 5 分钟 | 脚本、账号、权限、数据和链路基线 |
| 30 | 8 分钟 | 正常负载趋势 |
| 50 | 10 分钟 | 对照现有 40–50 人验收目标 |
| 80 | 10 分钟 | 观察接近目标时的排队拐点 |
| 100 | 20 分钟 | 目标容量；覆盖 token 续期窗口 |
| 150 | 10 分钟 | 余量/击穿观察；触发停止条件则终止 |

每级至少包含混合场景和以下专项：登录与续期、员工首页、查询/详情、写入、上传。100 VU 通过后，再做 2 小时稳定性测试；另做一次导出或备份干扰测试。固定到达率测试记录目标 RPS、实际 RPS、`dropped_iterations` 和排队变化。

## 8. 监控指标

### 应用与负载生成器

- 按路由、方法、角色和场景记录请求数、有效 RPS、P50/P95/P99、最大值。
- 记录 HTTP 4xx/5xx、业务失败率、429 率、客户端/网关/数据库超时率。
- 记录连接建立、TLS、Nginx upstream、API 处理、响应体大小和首页完整链路耗时。
- k6 施压机 CPU、内存、网络、文件描述符、端口和自身丢压；施压机饱和时结果无效。

### Debian/容器

- CPU 使用率、load、steal、cgroup CPU throttling、事件循环阻塞。
- `MemAvailable`、容器 RSS/working set、OOM、重启次数、Swap in/out、memory PSI。
- 磁盘剩余空间/inode、读写吞吐、await、队列、I/O PSI、数据库/WAL/文件目录增长。
- 入/出方向带宽、重传、连接数和错误；Nginx access/error 日志量。

### PostgreSQL

- `numbackends`、事务提交/回滚、缓存命中、读写块、临时文件/字节、死锁、读写 I/O 时间。
- API/worker 连接池 checked-out、overflow、池等待；锁阻塞和 wait event。
- 若已启用，采集 `pg_stat_statements` 的 calls、total/mean execution time、rows、shared/temp blocks；未启用记为 `not verified`，不得为此临时重启生产库。

## 9. 参考通过条件与停止条件

以下除现有验收目标外均为 `inference` 的参考值；最终门禁须由项目负责人确认，并只能依据实际测试数据判定。

### 参考通过条件

| 指标 | 条件 |
|---|---|
| 核心读 | P95 < 1000ms（2026-09-07 用户明确调整本容量测试门槛，`verified`）；P99 < 1s（保留） |
| 核心写 | P95 < 800ms（现有验收目标，`verified`）；P99 < 1.5s（参考） |
| 登录/续期 | 模拟微信依赖时 P95 < 1s、P99 < 2s（参考）；429 单列 |
| 上传 | 1 MiB P95 < 2s、P99 < 4s（参考）；5 MiB 单独报告 |
| 错误 | 服务端错误率 < 1%（现有验收目标，`verified`）；非预期失败率 < 1%（参考） |
| 超时 | < 0.1%（参考） |
| 吞吐 | 稳态有效 RPS 不持续下降；固定到达率无 `dropped_iterations`（参考） |
| 资源 | 主机持续 CPU 建议 < 70%；`MemAvailable` ≥ 512 MiB；无 OOM；无持续 Swap；磁盘剩余建议 ≥ 20%（参考） |
| 数据库 | 无非预期死锁/语句超时；连接池无持续饱和或等待增长；后台积压可恢复（参考） |

### 停止条件

- OOM、数据库异常退出、数据越权/错写、真实环境受到影响：立即停止。
- 非预期错误率 > 5% 持续 60 秒，或超时率 > 1% 持续 60 秒（参考）。
- 核心读 P95 > 2 秒持续 2 分钟（参考）。
- `MemAvailable` < 200 MiB 持续 30 秒，持续 swap-in/out 且延迟恶化，或出现容器 OOM（参考）。
- 磁盘剩余 < 10% 或 < 2 GiB，I/O 队列持续增长（参考）。
- CPU > 90% 且伴随排队/超时，数据库池或后台队列持续增长（参考）。
- 压测机 CPU、内存、网络、端口或文件描述符饱和：停止该轮并标记结果 `not verified`。

## 10. k6 执行入口

已创建 `perf/k6/capacity.js`，并使用便携 k6 v2.2.0 对 smoke、capacity、soak、login、upload 和 fixed-arrival-rate 配置进行离线解析；`k6 inspect` 状态为 `passed`。此前脚本执行门禁的负向测试也已通过；随后在独立测试栈实际执行了 1 VU smoke 和 100 VU 容量轮。100 VU 轮因应用 5xx 停止，详见 [100 VU 容量报告](../verification/property-server-capacity-100vu-report.md)。

```bash
# k6：每次只运行一个阶梯；BASE_URL 必须是已核实的隔离环境
MODE=capacity ENABLE_MUTATIONS=yes ENABLE_UPLOADS=yes \
BASE_URL=https://<isolated-api>/api/v1 \
TARGET_CONFIRMED=isolated-approved LOAD_GENERATOR_SEPARATE=yes \
DEPLOYMENT_VERIFIED=yes MONITORING_CONFIRMED=yes TEST_DATA_CONFIRMED=yes \
MOCK_SERVICES_CONFIRMED=yes NO_REAL_SIDE_EFFECTS_CONFIRMED=yes \
ACCOUNTS_FILE=./accounts.json \
UPLOAD_1M_PATH=./fixtures/perf-1mib.png UPLOAD_5M_PATH=./fixtures/perf-5mib.png \
VUS=100 HOLD_MIN=20 \
k6 run --out json=perf/k6/results/100-vu-raw.json perf/k6/capacity.js

# 启用隔离环境的写入/上传专项
MODE=capacity ENABLE_MUTATIONS=yes ENABLE_UPLOADS=yes \
UPLOAD_1M_PATH=./fixtures/perf-1mib.png UPLOAD_5M_PATH=./fixtures/perf-5mib.png \
BASE_URL=https://<isolated-api>/api/v1 TARGET_CONFIRMED=isolated-approved \
LOAD_GENERATOR_SEPARATE=yes DEPLOYMENT_VERIFIED=yes MONITORING_CONFIRMED=yes \
TEST_DATA_CONFIRMED=yes MOCK_SERVICES_CONFIRMED=yes NO_REAL_SIDE_EFFECTS_CONFIRMED=yes \
ACCOUNTS_FILE=./accounts.json VUS=100 HOLD_MIN=20 \
k6 run --out json=perf/k6/results/100-vu-mixed-raw.json perf/k6/capacity.js

```

k6 脚本使用每 VU 独立账号、参数化 UUID、真实 multipart 文件、错峰 refresh、按接口/场景打标签并输出 P50/P95/P99/max。登录、写入、上传单独采样，429 不计入有效成功量；已包含首页 `http.batch` 并行关系、游标分页、写后校验和幂等重放。实际账号/Token、登录 code、上传二进制和结果目录均被 Git 忽略。

## 11. Debian 监控命令

以下命令只允许在获准的被测环境和只读监控权限下执行；本轮未执行。

```bash
cat /etc/os-release; uname -r; lscpu; free -h; swapon --show
df -hT; df -i; lsblk -o NAME,TYPE,SIZE,ROTA,MOUNTPOINTS; uptime; ss -s
vmstat 1
mpstat -P ALL 1
iostat -xz 1
pidstat -u -r -d -w 1
sar -n DEV,TCP,ETCP 1
watch -n 2 'cat /proc/pressure/cpu /proc/pressure/memory /proc/pressure/io'
docker stats
docker system df
journalctl -k --since "-30 min" --no-pager | grep -Ei 'oom|out of memory|killed process|I/O error'

# 仅读取已确认容器的配额、OOM 和重启状态；不要输出环境变量
docker inspect --format \
  'Memory={{.HostConfig.Memory}} NanoCpus={{.HostConfig.NanoCpus}} OOM={{.State.OOMKilled}} Restarts={{.RestartCount}}' \
  <container-id>
```

PostgreSQL 只读监控建议保存每一级开始/结束快照：

```sql
SELECT name, setting, unit FROM pg_settings
WHERE name IN ('max_connections','shared_buffers','work_mem',
  'maintenance_work_mem','effective_cache_size','track_io_timing',
  'shared_preload_libraries');

SELECT application_name, state, wait_event_type, wait_event, count(*)
FROM pg_stat_activity WHERE datname = current_database()
GROUP BY 1,2,3,4;

SELECT numbackends, xact_commit, xact_rollback, blks_read, blks_hit,
  temp_files, temp_bytes, deadlocks, blk_read_time, blk_write_time
FROM pg_stat_database WHERE datname = current_database();

SELECT count(*) AS blocked_sessions FROM pg_stat_activity
WHERE datname = current_database() AND cardinality(pg_blocking_pids(pid)) > 0;

SELECT pg_size_pretty(pg_database_size(current_database()));

-- 仅当已启用 pg_stat_statements 时执行
SELECT queryid, calls, total_exec_time, mean_exec_time, rows,
  shared_blks_read, temp_blks_written
FROM pg_stat_statements
WHERE dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
ORDER BY total_exec_time DESC LIMIT 15;
```

## 12. 当前测试结果

| 项目 | 结果 |
|---|---|
| 代码、接口、部署和监控静态检查 | `passed`（仅本地文件读取） |
| k6 v2.2.0 下载、SHA-256 与脚本离线解析 | `passed` |
| 未确认环境的发压前阻断 | `passed`；`setup()` 阶段退出，未进入 HTTP 场景 |
| 线上版本、容器配额、硬件和实时资源 | `not verified` |
| 10/30/50/80/100/150 并发压测 | `failed`；仅执行 100 VU，达到目标后因 5xx 超过停止门槛提前终止，其他阶梯未执行 |
| P95/P99、RPS、错误率、超时率 | `failed`；100 VU 5xx 约 16.04%，20 分钟稳态未完成，不能形成可验收稳态分位数/RPS |
| CPU、内存、Swap、磁盘、网络、数据库负载 | `passed`（本轮已采集的主机/容器/PG/压测机窗口证据；长期稳定性未验证） |
| 是否支撑 100 名在线用户 | `failed`，本轮证据不支持该结论 |

## 13. 后续执行清单

- [ ] 确认测试目标、角色比例、活跃率、操作频率和最终 SLA。
- [ ] 确认隔离环境、独立压测机、测试窗口、执行人和监控人。
- [ ] 核对线上 Compose 生效配置、镜像版本、服务数量和资源配额，处理 Statistics worker 口径冲突。
- [ ] 准备验收规模及更高规模测试数据、独立账号、权限、测试租户/小区和写入资源。
- [ ] 准备微信模拟服务、有效测试 code、1 MiB/5 MiB 文件；禁用真实支付和通知副作用。
- [x] 创建 k6 脚本并完成 smoke/capacity/soak/login/upload/arrival 离线解析和安全门禁负向验证。
- [x] 在隔离环境完成 k6 单 VU smoke，验证响应结构、权限、幂等、token 续期和失败处理；核心读门槛调整后通过。
- [ ] 配置主机、容器、Nginx、PostgreSQL、应用和压测机监控，先采集空闲基线。
- [ ] 依次执行 10 → 30 → 50 → 80 → 100 → 150；100 VU 已执行但因 5xx 失败，其他阶梯未执行。
- [ ] 完成固定到达率、100 VU 2 小时稳定性和后台导出/备份干扰测试。
- [ ] 保存脱敏结果、P95/P99、有效 RPS、错误/超时/429、资源和数据库快照。
- [ ] 根据证据定位瓶颈并优化后回归；最终结论只写 `passed`、`failed`、`blocked` 或 `not verified`。
