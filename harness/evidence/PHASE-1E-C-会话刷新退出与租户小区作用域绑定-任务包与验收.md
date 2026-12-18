# Phase 1E-C 会话生命周期与成员作用域任务包与验收

## 基本信息

- 任务编号：PHASE-1E-C
- 任务名称：Bearer 会话、刷新轮换、退出和租户/小区作用域绑定
- 需求来源：FR-AUTH-004/005、AC-AUTH-007、`05-后端接口设计.md` 第 3/4/5 节
- 风险等级：高
- 目标分支：`phase/1e-c-session-scope`

## 业务目标

让初始未绑定会话经过后端有效成员关系校验后才能选择租户/小区；提供当前会话、refresh token 轮换和 logout。受保护请求不能只信任 token 内旧作用域或客户端 header，必须重新验证用户、群组、成员、小区和角色状态。

## 允许修改

- identity/session/scope repository、service、认证依赖和 auth API。
- OpenAPI、后端测试、文档和 Harness 证据。

## 禁止修改

- 数据库迁移、真实微信 Provider、生产配置或真实数据。
- 只依据 `X-Tenant-ID`/`X-Community-ID` 放行。
- 把前端路由守卫作为权限边界。
- 合并 main、部署、支付或知识库。

## 必须通过的场景

- 正常路径：Bearer 查询当前会话；有效成员绑定作用域；refresh 轮换并撤销旧会话；logout 后 token 失效。
- 无权限路径：缺失/伪造/过期/revoked token 返回 401；disabled 用户或 suspended/removed 成员返回 401/403。
- 非法状态：跨租户 community、inactive group/community 或不匹配 data scope 拒绝绑定。
- 重复请求：旧 refresh token 轮换后不能再次使用；重复 logout 不产生新的副作用。
- 跨租户访问：租户/小区来自数据库 grant，客户端 UUID 只作为选择目标。
- 失败回滚：刷新在同一事务撤销旧会话并创建新会话；失败时不产生半轮换。

## 外部副作用与审批

- 操作：`edit_in_task_scope`、`run_local_tests`、`commit_feature_branch`、`push_remote_branch`
- 审批：阶段推送已授权；无迁移、真实外部调用或生产操作。
- 回滚：`git revert <本阶段提交哈希>`。

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：scope/session repository、会话 service、认证 schema/API、OpenAPI、专项测试、README 和本凭证。
- 测试结果：
  - 真实 PostgreSQL 会话作用域生命周期专项测试：1 passed。
  - 未绑定会话可查询；伪造 tenant UUID 绑定返回 403。
  - 有效 OWNER/TENANT_ALL 成员绑定成功，返回 OWNER 和 13 项权限。
  - refresh 保留已验证作用域，旧 access 与旧 refresh 均返回 401。
  - 成员变为 suspended 后，新 access 与 refresh 都返回 401。
  - logout 返回 logged_out，随后相同 Bearer 返回 401。
  - OpenAPI 快照已同步并通过一致性检查。
  - `./scripts/verify.sh --full`：后端 30 passed、前端 19 passed，Ruff、OpenAPI、TypeScript、H5 和微信小程序构建通过。
- Git commit：提交后提供。
- 推送结果：推送后提供。
- 未完成项：真实微信 Provider、租户创建/邀请加入 API、前端会话接入。
- 下一步：Phase 1F-A 租户、小区创建与默认负责人初始化事务。
