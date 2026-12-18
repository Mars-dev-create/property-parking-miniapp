# Phase 1F-B-B-A 租户初始化领域事务契约任务包与验收

## 基本信息

- 任务编号：PHASE-1F-B-B-A
- 任务名称：新租户、小区、OWNER 成员和试用订阅的原子编排契约
- 需求来源：FR-AUTH-003、FR-SUB-001、AC-AUTH-004、幂等与事务要求
- 风险等级：高
- 目标分支：`phase/1f-b-b-a-initialization-domain`

## 业务目标

在不新增数据库表、不执行迁移的前提下，定义创建物业工作空间的领域输入、幂等指纹、试用计划选择和原子持久化边界。未来 PostgreSQL adapter 必须一次创建租户、小区、负责人组、OWNER 成员、试用订阅、用户默认作用域和会话作用域，不能留下半成品。

## 允许修改

- 新增 organization domain 的 schema、service、Protocol 和纯单元测试。
- 后端设计文档、README、验证脚本和本凭证。

## 禁止修改

- SQLAlchemy 数据模型、Alembic 迁移、数据库表、OpenAPI 和 HTTP 路由。
- 用内存 fake 作为 production repository。
- 硬编码套餐价格、真实凭据、真实数据或绕过幂等冲突。
- 部署、合并 main 或知识库。

## 必须通过的场景

- 正常路径：名称规范化，获取有效试用计划，计算到期时间并调用一次原子持久化边界。
- 无权限路径：用户/会话有效性由未来 HTTP 认证依赖和 adapter 再校验，本纯领域阶段不伪造授权。
- 非法状态：无有效试用计划、非正试用天数或无时区时间立即失败，不调用写边界。
- 重复请求/幂等：相同用户、幂等键和请求指纹返回第一次结果；相同键不同请求体明确冲突。
- 跨租户访问：命令不接受客户端 tenant/community UUID，所有新 UUID 由持久化 adapter 创建。
- 并发或失败回滚：`create_atomic_workspace` 是唯一写边界；adapter 失败时不产生完成幂等记录。

## 外部副作用与审批

- 操作：`edit_in_task_scope`、`run_local_tests`、`commit_feature_branch`、`push_remote_branch`。
- 本阶段不创建或执行迁移，无数据库写入；阶段分支提交与推送已获持续开发授权。
- 回滚：`git revert <本阶段提交哈希>`。

## 验收命令

```bash
cd backend && uv run pytest tests/test_workspace_initialization_service.py
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：organization domain schema、初始化 service/Protocol、内存 gateway 单元测试、README、后端接口/数据模型文档、验证脚本和本凭证。
- 专项测试：7 passed。
  - 名称规范化为“安心 物业 / 安心家园一期”。
  - 读取服务端 `TRIAL` plan 并按 30 天计算带时区到期时间。
  - 原子规格明确 OWNER、TENANT_ALL、负责人组、用户默认作用域和当前会话绑定。
  - 相同幂等键和指纹只调用一次写边界，第二次返回原 tenant 并标记 replay。
  - 相同键不同请求体抛出 `IdempotencyConflictError`，不产生第二次写入。
  - 无 plan、0 天 plan 和 naive datetime 在写边界前失败。
  - 模拟原子持久化失败后没有完成幂等记录。
- 完整验证：
  - `./scripts/verify.sh --quick`：通过；Harness、密钥扫描和 diff 检查通过。
  - 带健康本地 PostgreSQL 的 `./scripts/verify.sh --full`：通过；后端 38 passed、前端 39 passed，Ruff、格式、Alembic head、OpenAPI、TypeScript、H5 和微信小程序构建全部通过。
- Git commit：提交后在交付消息提供。
- 推送结果：推送后在交付消息提供。
- 未完成项：套餐/幂等表迁移、PostgreSQL adapter、HTTP API、前端真实提交。
- 已知风险：Protocol 只定义原子边界，真正回滚能力必须由获批后的 PostgreSQL 事务测试证明。
- 下一步：批准并实现 Phase 1F-B-B 数据库迁移，然后接入 adapter 与 `POST /tenants`。
