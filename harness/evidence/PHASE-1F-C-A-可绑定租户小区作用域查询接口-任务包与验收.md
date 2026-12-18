# Phase 1F-C-A 可用租户/小区作用域查询任务包与验收

## 基本信息

- 任务编号：PHASE-1F-C-A
- 任务名称：基于有效成员关系查询可绑定租户/小区作用域
- 需求来源：FR-AUTH-004/005、AC-AUTH-007、`05-后端接口设计.md` 第 4/5 节
- 风险等级：高
- 目标分支：`phase/1f-c-a-available-scopes-api`

## 业务目标

让已登录用户在绑定当前租户/小区前，获得服务端根据有效成员关系计算的可选作用域。列表必须排除无权、停用、删除或越权的租户、小区、群组和成员，并返回该作用域下的角色与权限摘要；真正绑定时仍由既有接口重新校验。

## 允许修改

- 现有 identity scope repository、认证 schema 和 auth API。
- PostgreSQL 集成测试、OpenAPI、接口文档、README、验证脚本和本凭证。

## 禁止修改

- 数据库模型、Alembic 迁移、套餐/邀请表和真实数据。
- 相信客户端提交的 tenant/community UUID 或绕过绑定时二次校验。
- 写入成员关系、自动切换作用域、真实微信 Provider、部署、合并 main 或知识库。

## 事实源与验收编号

- 产品文档：FR-AUTH-004/005。
- 权限规则：`02-角色权限矩阵.md` 数据范围与成员失效规则。
- 状态机：成员 active/suspended/removed。
- 验收标准：AC-AUTH-007、租户隔离与权限验收。

## 必须通过的场景

- 正常路径：未绑定会话可列出所有有效可访问小区以及每个作用域的角色/权限。
- 无权限路径：缺失或无效 Bearer 返回 401；没有成员关系返回空列表。
- 非法状态：inactive/suspended/deleted 租户、小区、群组、成员和角色不出现在列表中。
- 重复请求/幂等：接口只读；重复请求结果一致且不写数据库。
- 跨租户访问：只返回当前用户有效成员关系覆盖的租户/小区，`COMMUNITY_SET` 不扩展到同租户其他小区。
- 并发或失败回滚：只读查询无事务副作用；后续绑定仍调用 `/auth/session/scope` 重新校验。

## 外部副作用与审批

- 操作：`edit_in_task_scope`、`run_local_tests`、`commit_feature_branch`、`push_remote_branch`。
- 本阶段无迁移、部署或真实外部调用；阶段分支提交与推送已获持续开发授权。
- 回滚：`git revert <本阶段提交哈希>`。

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：scope repository、认证 schema/API、PostgreSQL 集成测试、OpenAPI、README、前后端架构文档、验证脚本和本凭证。
- 专项测试结果：
  - `test_available_scopes_api.py` 与既有 session scope 生命周期测试通过。
  - 缺失 Bearer 返回 401；无成员关系返回空列表。
  - `SELF` 只返回群组主小区；`COMMUNITY_SET` 只返回显式小区，同租户未覆盖小区不返回且绑定返回 403。
  - 每个候选项返回聚合后的角色和权限；CLERK 不包含 `member.manage`，OWNER 返回 13 项权限。
  - 重复查询 data 完全一致，`group_members` 记录数不变。
  - PostgreSQL 现有触发器会拒绝跨租户自定义角色写入；查询层同时保留同租户角色条件作为纵深防御。
- OpenAPI：已导出 `GET /api/v1/auth/session/scopes` 及 `AvailableScopeData` 契约。
- 完整验证：
  - `./scripts/verify.sh --quick`：通过；Harness、密钥扫描和 diff 检查通过。
  - 带健康本地 PostgreSQL 的 `./scripts/verify.sh --full`：通过；后端 31 passed、前端 31 passed，Ruff、格式、Alembic head、OpenAPI、TypeScript、H5 和微信小程序构建全部通过。
- Git commit：提交后在交付消息提供。
- 推送结果：推送后在交付消息提供。
- 未完成项：前端作用域选择页、租户初始化事务、套餐和邀请码。
- 已知风险：作用域列表是选择候选，不是授权缓存；绑定和每次受保护请求仍必须重新校验。
- 下一步：前端接入作用域选择，或在迁移获批后实现初始化事务。
