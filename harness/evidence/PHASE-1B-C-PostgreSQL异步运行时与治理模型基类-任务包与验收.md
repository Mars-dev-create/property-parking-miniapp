# Phase 1B-C 数据库运行时任务包与验收

> 开始日期：2026-08-04
> 状态：已完成，待提交

## 基本信息

- 任务编号：PHASE-1B-C
- 任务名称：PostgreSQL/SQLAlchemy 异步运行时与治理模型基类
- 需求来源：`05-后端接口设计.md`、`06-数据模型.md` 与 Phase 1B 后续计划
- 风险等级：中
- 负责人：Codex 与用户协作
- 目标分支：`phase/1b-database-runtime`

## 业务目标

在不创建迁移、不启动数据库、不写数据的前提下，建立统一的 PostgreSQL 异步连接、会话工厂和租户治理字段基类，让后续每个业务模型默认具备 UUID、租户/小区、时间、版本和软删除边界。

## 允许修改

- SQLAlchemy/asyncpg 依赖与锁文件。
- 后端数据库配置、异步运行时、Declarative Base、治理 mixin 和单元测试。
- 仅用于本地开发的 `compose.yaml`，不得自动启动。
- 数据模型文档、README、验证脚本和本任务证据。

## 禁止修改

- Alembic revision、真实数据库 schema 或任何数据库写入。
- 具体业务表、生产连接串和真实数据库密码。
- 登录、权限、账单或状态机接口。
- 合并或直接推送 `main`。

## 事实源与验收编号

- 相关产品文档：`05-后端接口设计.md`、`06-数据模型.md`
- 相关权限规则：租户/小区字段是数据隔离基础，但本阶段不实现授权查询
- 相关状态机：version、deleted_at 为后续乐观锁和软删除提供基础
- `07-验收标准.md`：第 15 节所有业务行的租户字段、时间、版本和迁移边界；本阶段只验收运行时与基类，不声明迁移完成

## 必须通过的场景

- 正常路径：合法 PostgreSQL async URL 可创建惰性 engine/session factory，且不发起连接。
- 无权限路径：不适用，尚无业务查询。
- 非法状态：未配置 DATABASE_URL 时明确失败，不静默连接默认或生产数据库。
- 重复请求/幂等：不适用，尚无写接口。
- 跨租户访问：模型基类提供 tenant/community 字段；repository 强制注入将在业务阶段实现。
- 并发或失败回滚：每个请求使用独立 AsyncSession；本阶段测试只创建/释放 engine，不启动事务。

## 外部副作用与审批

- 涉及的操作 ID：`edit_in_task_scope`、`commit_feature_branch`、`push_remote_branch`
- 是否需要人工批准：阶段分支推送已授权；本阶段不执行 `docker compose up`，不创建迁移
- 批准范围、环境与有效期：当前任务、指定 Gitee 仓库、`phase/1b-database-runtime`
- 回滚方式：`git revert <当前阶段提交哈希>`

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：`backend/pyproject.toml`/`uv.lock`、数据库配置与运行时、模型基类、测试、`compose.yaml`、数据模型文档、README 和本任务包
- 测试结果：后端 Ruff/格式通过、10 个 Pytest 通过、OpenAPI 一致；前端 11 个测试和双端构建在完整验证中通过；Compose 配置只读解析通过
- 验收证据目录：`harness/evidence/`
- Git commit：当前文档所在提交；提交后在阶段交付消息中提供精确哈希
- 推送结果：验证和提交后在阶段交付消息中提供
- 未完成项：Alembic 与业务表迁移、真实 PostgreSQL smoke、租户 repository
- 已知风险：尚未连接真实 PostgreSQL，pool 参数和网络故障行为未做集成测试；治理 mixin 不能替代具体表的复合唯一约束和外键；`ready` 尚未检查数据库
- 下一步：取得迁移操作批准后创建 Alembic 基线和首批组织/身份表

## 验收结果

- 未配置 `DATABASE_URL` 时抛出 `DatabaseConfigurationError`，不回退到隐式数据库。
- 使用明显虚构的 PostgreSQL URL 创建 engine 不会建立网络连接，渲染 URL 时密码被隐藏。
- engine 可在未连接状态安全释放。
- 测试模型包含 UUID、租户、小区、创建/更新时间、version、软删除和业务字段。
- 本地 Compose 绑定 `127.0.0.1:5432`，密码必须由 shell 提供，仓库没有默认密码。
- `docker compose config --quiet` 使用验证占位环境变量通过；没有执行 `up`，没有创建容器、卷或数据库数据。
