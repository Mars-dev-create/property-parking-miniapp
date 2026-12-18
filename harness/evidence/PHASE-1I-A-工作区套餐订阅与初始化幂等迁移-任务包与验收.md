# Phase 1I-A 工作区套餐订阅与初始化幂等迁移任务包与验收

## 基本信息

- 任务编号：PHASE-1I-A
- 任务名称：工作区套餐、订阅与初始化幂等数据基线
- 需求来源：`FR-AUTH-003`、`FR-SUB-001`、`AC-AUTH-004`、两周 MVP Day 1
- 风险等级：中
- 负责人：Codex
- 目标分支：`phase/1i-a-workspace-persistence-schema`

## 业务目标

为“新用户创建物业”提供可回滚的数据库事实层：试用套餐由服务端配置，租户只能有一个当前有效订阅，相同用户、动作和幂等键不能创建第二条初始化记录。

## 允许修改

- SQLAlchemy `Plan`、`Subscription`、`IdempotencyRecord` 模型。
- 新增 Alembic revision 和 30 天试用计划种子。
- 数据模型文档、后端 README、迁移测试和仓库验证清单。

## 禁止修改

- 不实现 PostgreSQL Adapter、HTTP API 或前端提交。
- 不执行共享测试、预发布或生产数据库迁移。
- 不接入真实微信、支付、通知或生产凭据。

## 事实源与验收编号

- `05-后端接口设计.md` 第 7、15 节。
- `06-数据模型.md` 第 5.2、13.2 节。
- `07-验收标准.md`：`AC-AUTH-004`、数据迁移与回滚要求。

## 必须通过的场景

- 正常路径：迁移创建三张表并种入唯一 `TRIAL` 30 天试用计划。
- 无权限路径：不适用，本阶段不开放 API。
- 非法状态：拒绝非法套餐/订阅/幂等状态和非法订阅周期。
- 重复请求/幂等：`(user_id, action, idempotency_key)` 唯一。
- 跨租户访问：订阅和幂等记录通过外键绑定有效租户，初始化前幂等记录允许 tenant 为空。
- 并发或失败回滚：同租户只允许一个 trial/active/grace 当前订阅；执行 upgrade/downgrade/upgrade。

## 外部副作用与审批

- 操作 ID：`create_database_migration`、`run_local_tests`、`edit_in_task_scope`。
- 是否需要人工批准：不需要；只在功能分支和任务专用本地数据库执行。
- 回滚方式：Alembic downgrade 到 `20260804_0001`，Git revert 当前提交。

## 验收命令

```bash
cd backend
uv run ruff check .
uv run pytest tests/test_workspace_persistence_schema.py tests/test_identity_schema.py
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic upgrade head
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic downgrade 20260804_0001
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic upgrade head
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改文件：`backend/app/models/workspace_persistence.py`、`backend/app/models/__init__.py`、`backend/alembic/env.py`、`backend/alembic/versions/20260806_0002_workspace_persistence.py`、相关测试、文档和验证清单。
- 测试结果：Ruff 与格式检查通过；后端全量 37 通过/7 个依赖数据库的用例按配置跳过；任务专用 PostgreSQL 集成测试 7 通过；upgrade/downgrade/upgrade 通过，最终 revision 为 `20260806_0002 (head)`；仓库 quick 门禁通过。
- 验收证据目录：`harness/evidence/runs/PHASE-1I-A/数据库迁移验收记录.md`。
- Git commit：本任务包所在的独立 Phase 1I-A 提交；精确哈希在阶段交付记录中提供。
- 推送结果：未授权推送。
- 知识库待同步：`WORKSPACE-PERSISTENCE-API` 保持 `planned`，本切片完成后记录模型、迁移、测试和 commit；不在本功能 commit 重建知识库。
- 未完成项：PostgreSQL Adapter、原子创建事务、HTTP API、前端接入。
- 已知风险：套餐权益当前使用 JSONB 快照，后续自定义套餐阶段再拆分 entitlement 表。
- 下一步：Phase 1I-B PostgreSQL Adapter。
