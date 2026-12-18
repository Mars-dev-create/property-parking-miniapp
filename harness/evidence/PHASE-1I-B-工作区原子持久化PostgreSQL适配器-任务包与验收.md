# Phase 1I-B 工作区原子持久化 PostgreSQL Adapter 任务包与验收

## 基本信息

- 任务编号：PHASE-1I-B
- 任务名称：工作区原子持久化 PostgreSQL Adapter
- 需求来源：`FR-AUTH-003`、`FR-SUB-001`、`AC-AUTH-004`、两周 MVP Day 2
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1i-b-workspace-persistence-adapter`

## 业务目标

将工作区初始化领域契约连接到 PostgreSQL，在一个事务中创建租户、小区、负责人组、OWNER 成员、试用订阅、默认作用域、会话作用域和幂等结果；失败时不留下半成品。

## 允许修改

- 新增 PostgreSQL Gateway/Adapter。
- 新增真实 PostgreSQL 事务、幂等、并发和回滚测试。
- 更新后端文档和验收凭证。

## 禁止修改

- 不开放 HTTP API，不修改前端。
- 不执行共享测试、预发布或生产数据库操作。
- 不修改套餐价格、权限矩阵或真实微信配置。

## 必须通过的场景

- 正常路径：八类事实在一次提交后同时存在。
- 无权限路径：无效用户或会话不能创建工作区。
- 非法状态：已有默认工作区的用户不能用另一个幂等键再次初始化。
- 重复请求/幂等：相同键同请求返回首次结果；相同键不同请求冲突。
- 跨租户访问：所有新建事实共享同一 tenant/community，OWNER 角色使用系统种子。
- 并发或失败回滚：同一用户并发初始化只有一次成功，失败事务不留 tenant/subscription/idempotency 记录。

## 外部副作用与审批

- 操作 ID：`edit_in_task_scope`、`run_local_tests`。
- 是否需要人工批准：不需要；仅使用任务专用本地测试数据库。
- 回滚方式：Git revert 当前提交；本阶段不新增迁移。

## 验收命令

```bash
cd backend
uv run ruff check .
TEST_DATABASE_URL='<任务专用数据库>' uv run pytest tests/test_workspace_persistence_gateway.py
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改文件：`backend/app/domains/organization/postgres_gateway.py`、组织领域导出、真实 PostgreSQL 集成测试、后端文档和验证清单。
- 测试结果：Ruff 通过；无数据库领域测试 7 通过/3 跳过；任务专用 PostgreSQL Adapter 集成测试 3 项全部通过。
- 验收证据目录：`harness/evidence/runs/PHASE-1I-B/PostgreSQL适配器事务验收记录.md`。
- Git commit：本任务包所在独立 Phase 1I-B 提交。
- 推送结果：未授权推送。
- 知识库待同步：记录 Adapter、集成测试、凭证和 commit；不在本功能 commit 重建知识库。
- 未完成项：创建物业 HTTP API、OpenAPI、前端初始化页真实提交。
- 已知风险：本阶段由 Adapter 管理提交/回滚，后续 API 必须避免在外层重复提交。
- 下一步：Phase 1I-C 创建物业 API。
