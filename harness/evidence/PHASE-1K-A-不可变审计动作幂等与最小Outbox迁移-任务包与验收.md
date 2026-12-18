# Phase 1K-A 不可变审计、动作幂等与最小 Outbox 迁移任务包与验收

## 基本信息

- 任务编号：PHASE-1K-A
- 任务名称：不可变审计日志、业务动作幂等约束与最小 Outbox 数据基线
- 需求来源：`AC-STATE-003`、事务/审计/outbox 架构约束、两周 MVP Day 4
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1k-a-audit-outbox-schema`

## 业务目标

建立可供楼栋、账单、成员和通知动作复用的 PostgreSQL 治理事实层：审计记录写入后不可修改或删除；动作幂等记录具备规范请求指纹、完整资源引用和有效期约束；Outbox 事件可去重、重试、锁定、发布和进入死信状态。

## 允许修改

- 审计与 Outbox SQLAlchemy model、现有 `idempotency_records` 的治理约束。
- 线性 Alembic revision `20260806_0004` 和 metadata 导入。
- 模型结构测试、任务专用 PostgreSQL 约束/回滚测试和迁移验收记录。
- 数据模型、README、当前进度、Harness 清单和验证脚本。

## 禁止修改

- 不接入具体历史业务接口，不开放审计查询 API，不启动 Outbox worker。
- 不连接真实通知、导出、支付、模型或知识库服务。
- 不在审计 payload 中放入 token、微信 code、数据库密码或真实个人数据。
- 不执行共享测试、预发布或生产数据库迁移，不部署、不推送远端。
- 不重建知识库；仅记录待同步功能状态。

## 事实源与验收编号

- 相关产品文档：`01-产品需求文档.md` 的写事务/outbox 约束。
- 相关权限规则：审计由后端事务写入，客户端不能伪造 actor、tenant 或 community。
- 相关状态机：`03-业务状态机.md` 的业务动作、审计与 outbox 同事务要求。
- `07-验收标准.md`：`AC-STATE-003`。

## 必须通过的场景

- 正常路径：同一事务写入有效审计、动作幂等和待发布 Outbox 事实。
- 无权限路径：本阶段无 HTTP 路由；actor 和 tenant 使用受约束外键，后续 adapter 必须来自可信会话。
- 非法状态：审计 UPDATE/DELETE、非法动作代码、无效指纹、不完整资源引用、非法 Outbox 状态/锁/发布组合均被数据库拒绝。
- 重复请求/幂等：同一用户、动作和幂等键唯一；同一租户、事件类型和 dedup key 的 Outbox 事件唯一。
- 跨租户访问：审计和 Outbox 的 community 必须属于相同 tenant。
- 并发或失败回滚：本阶段验证唯一键和数据库约束；并发 claim 与业务事务原子写入在 Phase 1K-B 实现。

## 外部副作用与审批

- 涉及的操作 ID：`edit_in_task_scope`、`create_database_migration`、`run_local_tests`、`commit_feature_branch`。
- 是否需要人工批准：不需要；仅功能分支和任务专用本地 PostgreSQL。
- 批准范围、环境与有效期：当前本地仓库与 `property_parking_phase_1k_a` 测试数据库。
- 回滚方式：在任务专用数据库执行 `alembic downgrade 20260806_0003`；代码使用 Git revert。

## 验收命令

```bash
cd backend
TEST_DATABASE_URL="$TEST_DATABASE_URL" uv run pytest -vv tests/test_audit_outbox_schema.py
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic upgrade head
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic downgrade 20260806_0003
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic upgrade head
uv run ruff check .
uv run pytest
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改文件：审计/Outbox model、动作幂等治理约束、Alembic metadata 导入、`20260806_0004` 迁移、模型/真实 PostgreSQL 测试、批准表白名单、数据模型、README、进度文档和 Harness 验收清单。
- 测试结果：任务库 upgrade/downgrade/upgrade、降级表检查和 `alembic check` 通过；Phase 1K-A 3 项测试通过；四代 schema 回归 13 项通过；Ruff/OpenAPI 通过；后端全量 44 通过、19 个数据库依赖用例按配置跳过；仓库 quick 门禁通过。
- 验收证据目录：`harness/evidence/runs/PHASE-1K-A/数据库迁移验收记录.md`。
- Git commit：本任务包所在独立 Phase 1K-A 提交。
- 推送结果：未授权推送。
- 知识库待同步：`AUDIT-IDEMPOTENCY` 在 Phase 1K 里程碑或每日收尾批量更新，本功能 commit 不重建知识库。
- 未完成项：事务 adapter、业务接口接入、Outbox worker、审计查询 API。
- 已知风险：数据库 trigger 只保证 append-only，不代替 payload 脱敏、保留期限、分区和访问权限设计。
- 下一步：Phase 1K-B 通用事务适配器与原子写入验证。
