---
id: property-capacity-business-smoke-report
title: 隔离测试认证与完整 1 VU 业务 smoke 验证报告
type: verification
status: active
owner: performance-engineering
canonical_for: property-capacity-business-smoke
created_at: 2026-09-07
updated_at: 2026-09-07
---

# 验收结论

**当前完整 1 VU 业务 smoke 整体验收：`passed`（2026-09-07 11:58 重跑，k6 exit 0）。**

用户明确将本容量测试核心读取 P95 门槛从 `<500 ms` 调整为 `<1000 ms`；P99 `<1000 ms` 和所有其他断言、门槛保持不变。重新生成相同规模隔离数据和一次性 code 后执行完整 `capacity.js`，并非拿旧指标重新判定。

| 本次实际指标 | 结果 |
|---|---|
| 业务请求 / checks / 完成迭代 | 24/24 有效请求，72/72 checks，1/1 iteration |
| 核心读 P50 / P95 / P99 / max | 72.436 / **644.555** / 650.402 / 651.864 ms |
| k6 失败门槛 / 退出码 | 无 / **0** |
| 4xx / 5xx / 429 / 超时 / 业务失败 | 0 / 0 / 0 / 0 / 0 |
| 原始 / 有效 RPS | 2.097 / 2.097，约 11.45 秒 smoke 窗口 |
| ASGI 实测峰值在途请求 | 4；完整窗口 24 个请求记录 |
| 监控 | 10 样本；最低可用内存 1310.293 MiB；PostgreSQL 最大连接 5、锁等待 0 |
| 清理 | `passed`；专用库 public 总行数 0、移除 2 个上传文件、Mock 有效 code 0，本地/远端会话文件已删除 |
| 原有数据与部署 | 13 张业务表指纹一致，原有容器身份/镜像/启动/重启/挂载集合一致 |

本次仍使用镜像 `sha256:a214e41a6c70cd5f390e733e5dc10a51d61a25c36e5d08f0a337b21cb0c5301c`，测试规模仍为 25 楼栋、159 房间、1 名工作人员参与，私有 HTTPS Mock 的信任正负向、code 重放拒绝和身份匹配重新验证通过。开始造数前专用库总行数为 0；清理后隔离服务保留且 API ready 200。测试覆盖和独立栈限制同下文。

100 VU、稳定性和真实第三方业务仍为 `not verified`，本次没有执行升压。新的通过结果来自用户明确修订后的标准，不表示服务性能已优化，也不覆盖新库迁移或项目全量门禁。旧 500 ms 运行的失败结果保留。新结果的按接口分位数、命令和原始证据哈希见 [1000 ms 重跑证据](../../harness/evidence/property-capacity-business-smoke-1000ms-20260907/report.md)。

本轮重新执行仓库门禁：`scripts/verify.sh --full` 的 quick 阶段 `passed`，full 仍在原有 3 项 Ruff 格式问题处 `failed`（exit 1），未修改无关文件；`knowledge_base/verify.sh --full` 为 `passed`（10 tests，exit 0）。其后未到达的项目级检查仍为 `not verified`。本轮 k6 通过不等同于整个仓库全量门禁通过。

# 历史验收：2026-09-07 00:06（500 ms 门槛）

**完整业务功能断言：`passed`；本轮 k6 整体验收：`failed`。**

2026-09-07 00:06:51–00:07:03（Asia/Shanghai）执行现有 `perf/k6/capacity.js` 的完整 smoke，1 VU、1 iteration、24 个请求、72/72 checks 通过。核心读取 P95 为 **656.293 ms**，超过原有 `<500 ms` 门槛，k6 退出码 **99**。未放宽断言、未隐藏失败、未用基础链路冒烟替代业务流程。

100 VU 容量为 `not verified`；更高负载执行为 `blocked`，本轮没有执行阶梯、稳定性或固定到达率测试。

# 部署与数据边界

- `verified`：重新从 Docker 实际标签找到现有 release 部署。原有 API 保持 staging、官方微信端点和镜像 `sha256:ba116a6d5dd5f3205a646452c4e2f93f29dd4ba58374eeac18f184d549f26fee`，未替换现有服务。
- `verified`：本次独立镜像为 `sha256:a214e41a6c70cd5f390e733e5dc10a51d61a25c36e5d08f0a337b21cb0c5301c`，复用上述已核验镜像的依赖层，并覆盖 Git `c3a4fc2` 已提交的后端源码、Alembic 与后端脚本；未打包其他任务未提交改动。
- `verified`：部署后的配置模块、微信 provider 与认证 API 三个文件 SHA-256 均与上述 Git 源码一致。
- `verified`：专用 API 采用 `APP_ENV=test`、`WECHAT_AUTH_MODE=test_mock`。API、Mock、PostgreSQL 使用本次新建的内部 Docker 网络；数据库和上传存储均为本次独立卷，使用新生成的测试机密。未复用现有业务库连接或文件卷。
- `verified`：Mock 通过 HTTPS 提供 code2session；匹配主机名的证书校验通过，显式使用系统 CA 的不信任测试拒绝该证书，一次性 code 重放被拒绝。正常应用登录返回身份与造数身份一致。
- `verified`：独立 Windows k6 通过 SSH 加密转发访问远端专用 API 内部地址；不开放新的公网入口。API 到 Mock 的链路为经校验的 HTTPS。测试网络 `Internal=true`，没有部署通知、支付或导出 worker。
- `verified`：本次只读复制运行库结构和套餐参考配置，业务数据使用虚构造数。全库测试规模为 13 用户、2 租户、3 小区、25 楼栋、159 房间、4 商铺、10 成员关系；参与 smoke 的账号为 1 名 staff（OWNER 权限），实际触发第二页查询。
- `inference`：该独立轻量栈适合当前功能 smoke，但资源配额、访问路径、无 worker 和数据规模与原有栈不同，不能代表原有部署的容量。

# 实际业务覆盖

以下均为 `passed`：微信 Mock 正常登录、作用域列表与绑定、刷新会话、profile/小区/楼栋首页并发读取、楼栋查询和真实 cursor 第二页、楼栋/单元房间/房间详情、三个统计接口、楼栋 PATCH、写后读和同键幂等重放、1 MiB 头像上传及重放、5 MiB 小区 Logo 上传及重放。

本轮是脚本定义的工作人员完整 smoke，按固定顺序覆盖业务步骤；摘要中的混合操作权重和 3–8 秒思考时间属于脚本通用配置，不是本次 smoke 的随机操作分布。本轮未验证居民业务、真实微信、支付、通知、导出或完整产品的所有业务。

| 指标 | 本轮实际结果 |
|---|---|
| 完成迭代 / 中断迭代 | 1 / 0 |
| 请求 / 有效业务请求 | 24 / 24 |
| checks | 72 passed，0 failed |
| 4xx / 5xx / 429 / 超时 / 业务失败 | 0 / 0 / 0 / 0 / 0 |
| 核心读取 P50 / P95 / P99 / max | 104.077 / 656.293 / 677.839 / 683.226 ms |
| 原始 / 有效 RPS | 2.166 / 2.166（约 11.08 秒极短窗口） |
| ASGI 实测峰值在途请求 | 4（对应首页 batch，不把 1 VU 当作 1 个请求） |
| 平均在途请求估算 | 1.196，Little's Law 推算，非实测平均 |
| dropped iterations | 0 |
| k6 失败门槛 | `core_read_duration: p(95)<500` |

P95 超限集中在首页并发读取，单次约 641–683 ms；单次样本不足以判定稳定的服务端瓶颈。SSH 转发、首次访问及共享主机均可能影响结果，根因仍为 `unverified`，没有通过重跑筛选较好成绩。5 MiB 上传及重放约 3.74/3.72 秒，脚本没有对应 5 MiB 时延阈值，不将其表述为性能门槛通过。

# 监控与数据保留

采集 26 个主机/容器/PostgreSQL 样本（约 4 秒间隔），并以外层 ASGI 记录实际请求开始/结束和峰值。完整 smoke 窗口内恰好记录 24 个请求。日志不记录 headers、body、URL 或测试身份。客户端按接口的原始 k6 指标已保留到 Git 忽略的结果目录。

- 采样最低 MemAvailable：1306.254 MiB。
- 采样 API / DB / Mock 最高 CPU：16.68% / 4.97% / 0.01%。配额分别为 1 / 0.5 / 0.2 CPU，内存限制分别为 512 / 256 / 64 MiB。
- API 内存首末样本：112.4 / 127.1 MiB；DB：43.07 / 60.5 MiB；Mock：13.27 / 13.27 MiB。它们不是长时间泄漏或稳定性结论。
- 最终容器检查：三个隔离服务均 running，`OOMKilled=false`、自动重启计数 0；清理期间的显式 stop/start 是计划内操作。
- PostgreSQL 采样最大连接数 5，锁等待连接最大值 0。连接池等待、慢 SQL、磁盘延迟、网络重传及负载机 CPU 时序未采集，为 `not verified`。
- 原有业务数据在 smoke 前、结束后和清理后指纹一致：`d051766bcc88e27f91cbd4dec224f2a5b0e4494d69ae4c006368e69cb5a5b4b4`。指纹范围是用户、租户、小区、楼栋、房间、商铺、人员、车位、三类账单、水表和水电记录共 13 张业务表；不是对全部运行时表的无变化证明。
- 原有所有容器 ID、镜像、启动时间、重启次数与挂载集合最终比较一致。Docker 返回的挂载顺序可能不同，按集合规范化后比较，不能把列表顺序差异误判为部署变化。

# 清理结果与保留服务

清理验收为 `passed`。操作前同时核验本次所有权记录、三个容器标签和两个独立卷标签；只在本次专用 PostgreSQL 实例清空生成的表数据，复核 public 表总行数为 **0**。只清理本次独立上传卷的 **2 个文件**；删除本次本地及远端会话/登录 code 文件，Mock 有效 code 数为 **0**。没有执行现有库重置、现有卷删除或已有数据清理。

保留 `property-smoke-c3a4fc2-api`、`property-smoke-c3a4fc2-mock`、`property-smoke-c3a4fc2-db` 三个独立服务及其配置、结构、镜像和私有网络，API 清理后 ready 为 200。后续执行需重新生成专用数据与 code。Mock 测试证书有效期至 2026-09-08 23:59:10（Asia/Shanghai），不作为长期证书管理方案。

# 执行中发现的问题与验证限制

1. 首次镜像构建把原始 image ID 误解析为远程仓库引用，失败；改用本次本地标签后构建成功。
2. `alembic upgrade head` 在新库失败：`utility_meters` 同名 check constraint 重复创建。保留失败事实；本轮使用运行库纯结构副本。新库完整迁移验收为 `failed`，未修复迁移链。
3. 通用演示造数脚本与当前必填 `meter_kind` 不一致，事务回滚；采用本次局部造数脚本，未修改产品代码或扩大到水表修复。
4. 首次 k6 尝试因内部网络主机端口映射未生效而转发失败，仅有 1 个客户端失败请求，未进入业务。保留独立结果后，使用已验证的容器内部地址完成第二次运行。
5. H5 UI、微信开发者工具、标准发布入口 Nginx 和完整项目测试不由这次 API smoke 替代。

# 本轮仓库验证

| 实际命令或检查 | 结果 |
|---|---|
| 现有 `capacity.js`，`MODE=smoke VUS=1`，启用 login/mutations/uploads，所有隔离门禁经核验后开启 | 24 请求、72 checks；功能 `passed`，P95 门槛 `failed`，exit 99 |
| 部署后认证源码哈希 / TLS 信任正负向 / code 重放拒绝 | `passed` |
| 原有业务指纹 / 现有容器规范化快照 / 专用数据清理与 ready | `passed` |
| Git Bash `scripts/verify.sh --full` | quick 阶段 `passed`；full 在 Ruff 阶段 `failed`，exit 1 |
| Git Bash `knowledge_base/verify.sh --full` | `passed`，10 tests OK，exit 0；此前历史知识库幂等失败本轮未复现 |
| 任务文件 whitespace、文档元数据、指标与证据哈希对应检查 | `passed` |

Ruff 的 3 项实际失败为：`backend/alembic/versions/20260907_0046_repair_parking_map_zone_key.py:23` 的 E501，以及其他任务未提交文件 `backend/tests/test_gitee_release.py:1` 的 I001、`:29` 的 E501。未改这些文件，未使用自动修复或降低检查。full 在此停止，其后的 pytest、OpenAPI 导出核对、前端类型/测试/UI/双端构建和安全/备份门禁均为 `not verified`，不能用历史成功替代。

知识库 full 已通过可指定临时报表的 sync/check 更新派生索引。默认 `knowledge_base/update.sh` 会覆盖其他任务已经修改的 `CURRENT_STATUS.md` 并轮换旧备份，因此本轮采用其等效 sync/check 并把报表输出到忽略目录，保护现有改动。产品功能状态没有变化，不修改其他任务的 catalog。

本轮提交只包含容量测试报告与脱敏证据，不推送。按接口分位数及原始证据哈希见 [证据索引](../../harness/evidence/property-capacity-business-smoke-20260907/report.md)。
