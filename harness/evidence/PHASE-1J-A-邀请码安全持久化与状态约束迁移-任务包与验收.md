# Phase 1J-A 邀请码安全持久化与状态约束迁移任务包与验收

## 基本信息

- 任务编号：PHASE-1J-A
- 任务名称：邀请码哈希持久化、状态约束与可回滚 PostgreSQL 迁移
- 需求来源：`FR-AUTH-003`、`FR-GRP-001`、`FR-GRP-002`、`AC-AUTH-005`、`AC-AUTH-006`
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1j-a-invitation-schema`

## 业务目标

为 6 位邀请码建立不保存明文、可限制有效期和使用次数、可撤销且不能跨租户绑定群组或角色的持久化基线，为后续原子创建与加入事务提供数据库事实源。

## 允许修改

- 新增 `Invitation` SQLAlchemy 模型和 Alembic revision。
- 新增任务专用 PostgreSQL schema/约束集成测试。
- 更新数据模型、后端说明、进度计划、验收脚本和迁移凭证。

## 禁止修改

- 不实现邀请码生成、展示、撤销或接受 API。
- 不保存 6 位邀请码明文，不接触真实成员或生产数据。
- 不执行共享、预发布或生产数据库迁移。
- 不重建知识库，不推送远端。

## 事实源与验收编号

- 相关产品文档：`01-产品需求文档.md` 的 `FR-AUTH-003`、`FR-GRP-001`、`FR-GRP-002`。
- 相关权限规则：`member.manage`；普通成员不能创建或撤销邀请码。
- 相关状态机：`03-业务状态机.md` 7.1 active/consumed/expired/revoked。
- `07-验收标准.md`：`AC-AUTH-005`、`AC-AUTH-006`、成员与消息验收。

## 必须通过的场景

- 正常路径：有效租户、群组、默认角色和创建人可以写入哈希邀请码。
- 无权限路径：本切片只建立 schema；创建人权限将在 Phase 1J-B/C 服务层强制校验。
- 非法状态：active 满额、撤销但缺少撤销人/时间、使用次数越界均由数据库拒绝。
- 重复请求/幂等：`code_hash` 全局唯一；业务幂等由既有 `idempotency_records` 在后续事务接入。
- 跨租户访问：复合外键拒绝跨租户群组，触发器拒绝跨租户自定义角色。
- 并发或失败回滚：后续原子计数使用行锁；本切片必须通过 upgrade/downgrade/upgrade。

## 外部副作用与审批

- 涉及的操作 ID：`edit_in_task_scope`、`run_local_tests`、`create_local_migration`、`run_task_database_migration`、`create_feature_commit`。
- 是否需要人工批准：不需要；只在当前功能分支和任务专用本地数据库执行。
- 批准范围、环境与有效期：当前 Phase 1J-A，本地 PostgreSQL 临时数据库。
- 回滚方式：Alembic downgrade 到 `20260806_0002`，或 Git revert 本阶段提交。

## 验收命令

```bash
cd backend
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic upgrade head
TEST_DATABASE_URL="$TEST_DATABASE_URL" uv run pytest -vv tests/test_invitation_schema.py
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic downgrade 20260806_0002
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic upgrade head
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改文件：`Invitation` 模型、Alembic `20260806_0003`、真实 PostgreSQL schema 测试、数据模型/README/进度文档、Harness 任务包与迁移记录、仓库验证清单。
- 测试结果：Ruff 和格式检查通过；任务专用 PostgreSQL 下 3 项测试通过；upgrade/downgrade/upgrade 通过，最终 revision 为 `20260806_0003 (head)`；后端全量 39 通过、12 个数据库依赖用例按配置跳过；OpenAPI 快照一致。
- 验收证据目录：`harness/evidence/runs/PHASE-1J-A/数据库迁移验收记录.md`。
- Git commit：本任务包所在独立 Phase 1J-A 提交。
- 推送结果：未授权推送。
- 知识库待同步：`INVITATION-JOIN` 保持 partial/planned，阶段或每日收尾批量更新；本功能 commit 不重建知识库。
- 未完成项：邀请码哈希生成、权限校验、创建/撤销/接受事务、API 和前端。
- 已知风险：6 位码空间有限，服务层必须使用服务端密钥 HMAC、限流、过期和碰撞重试，不能使用普通可枚举哈希。
- 下一步：Phase 1J-B 原子邀请事务与并发接受测试。
