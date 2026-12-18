# Phase 1E-B 受控微信登录 API 任务包与验收

## 基本信息

- 任务编号：PHASE-1E-B
- 任务名称：隐私同意、微信身份与初始会话原子登录接口
- 需求来源：FR-AUTH-001/002、AC-AUTH-001/002/003、`05-后端接口设计.md` 第 4 节
- 风险等级：高
- 目标分支：`phase/1e-b-auth-api`

## 业务目标

开放 `POST /api/v1/auth/wechat/login` 契约，使经过依赖注入验证的微信临时 code 可以在同一事务中完成用户查找/创建、版本化隐私同意和未绑定租户会话签发；仓库默认 Provider 必须拒绝真实交换，测试 fake 只能由测试显式覆盖。

## 允许修改

- 认证 schema、repository、service、FastAPI 路由和依赖。
- OpenAPI 快照、认证 API 测试和直接相关文档。

## 禁止修改

- 数据库迁移、真实微信 AppSecret/code2session、生产配置或真实数据。
- 将测试 fake Provider 设为 development/production 默认值。
- 从请求头直接绑定租户/小区、绕过成员关系或权限验证。
- 前端业务页面、支付、楼栋和知识库。

## 必须通过的场景

- 正常路径：合法 code 与精确协议版本创建/复用用户、同意记录和初始会话。
- 无权限路径：disabled 用户拒绝；默认 Provider 返回 502 且不创建数据。
- 非法状态：`agreed=false`、无时区时间和模糊版本在进入 Provider 前返回 400。
- 重复请求：相同身份和协议版本不重复创建用户或有效同意记录，但每次成功登录签发独立会话。
- 跨租户访问：登录只签发 tenant/community 均为空的会话。
- 失败回滚：事务中任一步失败时用户、同意和会话不留半成品。

## 外部副作用与审批

- 操作：`edit_in_task_scope`、`run_local_tests`、`commit_feature_branch`、`push_remote_branch`
- 审批：阶段分支推送已由用户对本开发任务明确授权；无迁移、部署或真实外部调用。
- 回滚：`git revert <本阶段提交哈希>`。

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：认证 schema/repository、默认拒绝 Provider、FastAPI auth 路由、API 集成测试、OpenAPI、README、验证脚本和本凭证。
- 测试结果：
  - 专项真实 PostgreSQL API 集成测试：1 passed。
  - 两次同身份登录：1 个用户、1 条有效隐私同意、2 个独立未绑定租户会话。
  - 原始 access token 与数据库 hash 不相等。
  - `agreed=false` 返回 400，测试 Provider 未收到该 code。
  - disabled 用户返回 403，且不新增会话。
  - 默认 Provider 返回 502/`UPSTREAM_UNAVAILABLE`，用户、同意和会话数量不变。
  - OpenAPI 快照已包含登录接口并通过一致性检查。
  - `./scripts/verify.sh --full`：后端 29 passed、前端 19 passed，Ruff、OpenAPI、TypeScript、H5 和微信小程序构建通过。
- Git commit：提交后在交付消息提供。
- 推送结果：推送后在交付消息提供。
- 未完成项：真实微信 Provider、refresh/logout/session、成员作用域和前端接入。
- 下一步：Phase 1E-C 会话查询、刷新、登出和成员作用域绑定。
