# Phase 1D 身份与组织数据基线任务包与验收

## 基本信息

- 任务编号：PHASE-1D
- 任务名称：身份、组织、权限与会话初始数据库迁移
- 需求来源：`02-角色权限矩阵.md`、`05-后端接口设计.md`、`06-数据模型.md`、`07-验收标准.md`
- 风险等级：高
- 负责人：Codex（人工批准后执行）
- 目标分支：`phase/1d-identity-schema`

## 业务目标

建立可回滚、可审查的首个 PostgreSQL schema，使后续微信登录、租户初始化、成员授权、会话撤销和隐私同意接口能够依赖真实数据库约束，而不是以内存状态或客户端请求头作为安全事实源。

## 允许修改

- `backend/` 下的 SQLAlchemy 身份/组织模型、Alembic 配置、迁移和数据库测试。
- `backend/pyproject.toml`、`backend/uv.lock` 中 Alembic 开发与运行依赖。
- 与本阶段状态、迁移和本地启动方式直接相关的 README、数据模型文档和验收证据。
- 仅在本地/测试 PostgreSQL 容器执行迁移 smoke。

## 禁止修改

- 与身份/组织数据库基线无关的前端、楼栋、账单、支付和 Agent 模块。
- 生产环境、远程数据库和真实数据。
- 真实微信 code2session、AppSecret、API Key 或其他凭据。
- 合并 `main`、删除远程分支或改写共享历史。
- 第一版代码验收前构建知识库或向量索引。

## 事实源与验收编号

- 相关产品文档：`01-产品需求文档.md` 的 FR-AUTH-002 至 FR-AUTH-005。
- 相关权限规则：8 个默认角色、13 个稳定权限码；角色与权限按租户边界关联。
- 相关状态机：账号、租户、成员和会话的 active/disabled/suspended/revoked 生命周期。
- `07-验收标准.md`：AC-AUTH-002 至 AC-AUTH-007、第 13 节权限矩阵基础、第 15 节数据验收、第 16 节安全隐私验收。

## 必须通过的场景

- 正常路径：空库执行 `upgrade head` 后创建 10 张身份/组织表及 `alembic_version`。
- 无权限路径：本阶段不开放业务 API；数据库层只提供角色权限事实结构，不声明后端授权已完成。
- 非法状态：状态字段具有数据库 `CHECK` 约束；无效状态写入被拒绝。
- 重复请求/幂等：权限码、用户微信哈希、租户内角色代码、租户内小区名称和成员关系具有稳定唯一约束。
- 跨租户访问：关联表携带租户边界，组合外键或约束阻止把小区、角色、群组成员关联到其他租户。
- 并发或失败回滚：执行 `upgrade -> downgrade base -> upgrade`；失败时容器和阶段提交可独立移除/回滚。

## 外部副作用与审批

- 涉及的操作 ID：`create_database_migration`、`push_feature_branch`
- 是否需要人工批准：需要；数据库迁移已取得本轮明确批准，阶段分支推送沿用用户对本开发任务的明确授权。
- 批准 ID：`APPR-20260804-PHASE-1D-001`
- 批准人：用户
- 批准时间：2026-08-04 08:43:39 +0800
- 批准范围：仅本地/测试环境 PostgreSQL；创建 Alembic 初始迁移及 `user_profiles`、`tenants`、`communities`、`roles`、`permissions`、`role_permissions`、`groups`、`group_members`、`sessions`、`privacy_consents`；执行 upgrade/downgrade 验证；提交并推送独立阶段分支。
- 明确排除：生产、真实数据、合并 `main`。
- 状态：used
- 使用完成时间：2026-08-04 09:01:23 +0800
- 回滚方式：Alembic `downgrade base`；Git 使用 `git revert <本阶段提交哈希>`，不改写历史。

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full

cd backend
uv run alembic upgrade head
uv run alembic downgrade base
uv run alembic upgrade head
uv run pytest tests/test_identity_schema.py
```

## 完成记录

- 修改文件：
  - `backend/alembic.ini`
  - `backend/alembic/env.py`
  - `backend/alembic/script.py.mako`
  - `backend/alembic/versions/20260804_0001_identity_organization.py`
  - `backend/app/models/identity_organization.py`
  - `backend/app/models/__init__.py`
  - `backend/tests/test_identity_schema.py`
  - `backend/pyproject.toml`、`backend/uv.lock`
  - `compose.yaml`、`scripts/verify.sh`
  - `README.md`、`backend/README.md`、`05-后端接口设计.md`、`06-数据模型.md`
  - 本验收文件
- 测试结果：
  - 修改前 `./scripts/verify.sh --quick`：退出码 0。
  - `alembic upgrade head`：revision `20260804_0001 (head)`。
  - `alembic downgrade base` 后仅保留 Alembic 自身的 `alembic_version` 表，10 张应用表全部删除。
  - 再次 `alembic upgrade head`：成功从空库重建。
  - `alembic check`：`No new upgrade operations detected.`，模型 metadata 与迁移一致。
  - PostgreSQL 集成测试：4 passed；验证 10 张表、13 项权限、8 个系统角色、104 条角色权限快照。
  - 集成测试明确拒绝跨租户小区、跨租户角色、跨租户会话、角色租户变更和 `agreed=false` 隐私同意。
  - `./scripts/verify.sh --full`：退出码 0；后端 24 passed，前端 19 passed，OpenAPI、H5 和微信小程序构建通过。
  - 本地容器：`postgres:16`，绑定 `127.0.0.1:5432`，验收结束时 health 为 healthy。
- 验收证据目录：`harness/evidence/PHASE-1D-身份组织权限与会话数据库基线-任务包与验收.md`
- Git commit：待提交后回填交付消息。
- 推送结果：待完整验证后回填交付消息。
- 未完成项：真实微信登录、隐私同意 API、会话签发/刷新、租户 repository 与 RBAC 依赖仍属于后续阶段。
- 已知风险：初始 schema 只建立身份/组织事实层；数据库约束不能替代后续 service/repository 的权限与数据范围检查。
- 下一步：实现可审计的隐私同意写入、微信身份落库、短期会话与租户初始化事务。

## 失败与修复记录

首次真实迁移在创建 PL/pgSQL 函数和触发器时失败，原因是 `asyncpg` 不允许一个 prepared statement 包含多条命令。PostgreSQL transactional DDL 自动回滚了整个 revision，没有留下半套 schema。修复为每个函数和触发器使用独立 `op.execute` 后，完整 `upgrade -> downgrade -> upgrade` 通过。该修复没有放宽约束或绕过测试。

Docker Hub 拉取 `postgres:16-alpine` 时发生 registry 请求超时。本机已有可信的官方 `postgres:16` 镜像，因此 Compose 固定到同一大版本的 `postgres:16` 完成验证；未使用第三方镜像源，也未降低 TLS 校验。
