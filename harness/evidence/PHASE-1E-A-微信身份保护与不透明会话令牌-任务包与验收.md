# Phase 1E-A 身份持久化与会话安全原语任务包与验收

## 基本信息

- 任务编号：PHASE-1E-A
- 任务名称：微信身份保护、用户 repository 与不透明会话 token
- 需求来源：`05-后端接口设计.md` 第 4 节、`06-数据模型.md` 第 4 节、`07-验收标准.md` AC-AUTH-002/003/007
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1e-a-identity-session-core`

## 业务目标

让后续微信登录 API 能够安全地“查找或创建内部用户”和签发可撤销的短期会话：微信 openid/unionid 使用带密钥的确定性哈希查找、认证加密密文保存；客户端只收到一次原始随机 token，数据库只保存带密钥哈希。

## 允许修改

- 身份保护、token 生成、identity/session repository 和 service。
- 对应配置、依赖、单元测试和本地 PostgreSQL 集成测试。
- 本阶段直接相关的后端文档与验收记录。

## 禁止修改

- Alembic revision 和数据库 schema；如发现必须改迁移，停止并重新请求批准。
- 真实微信 code2session、AppSecret、真实用户数据和生产凭据。
- 对外开放登录/刷新 API；本阶段只建立可测试核心，不宣称完整鉴权。
- 前端、楼栋、账单、支付和知识库模块。
- 合并 `main` 或部署。

## 事实源与验收编号

- 相关产品文档：FR-AUTH-002、FR-AUTH-004、FR-AUTH-005。
- 相关权限规则：会话只能携带已验证作用域；前端请求头不构成授权事实。
- 相关状态机：用户 active/disabled/deleted；会话 active/revoked/expired。
- `07-验收标准.md`：AC-AUTH-002、AC-AUTH-003、AC-AUTH-007、第 15/16 节敏感字段和租户隔离。

## 必须通过的场景

- 正常路径：同一微信标识重复解析得到同一用户；签发 token 后可以通过哈希查询 active session。
- 无权限路径：缺少加密/哈希密钥时拒绝构造安全组件；禁用用户不签发会话。
- 非法状态：过期或 revoked session 不作为 active session 返回。
- 重复请求/幂等：openid 哈希唯一；并发创建冲突后可重新读取同一用户，不产生重复身份。
- 跨租户访问：session 的 tenant/community 仍受 Phase 1D 组合外键约束；本阶段不把 header 当作成员授权。
- 并发或失败回滚：repository 写入由调用方事务控制，失败不自动 commit；集成测试全部 rollback。

## 外部副作用与审批

- 涉及操作 ID：`edit_in_task_scope`、`run_local_tests`、`commit_feature_branch`、`push_remote_branch`
- 是否需要人工批准：代码修改和提交在验证后允许；用户已要求各阶段推送到既定 Gitee 功能分支。无新数据库迁移、真实外部调用或生产操作。
- 批准范围：当前开发任务、当前阶段分支和 `duan-wenrui/property-parking-miniapp`；不含合并 `main`。
- 回滚方式：`git revert <本阶段提交哈希>`。

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full

cd backend
uv run pytest tests/test_identity_session_core.py
```

## 完成记录

- 修改文件：
  - `backend/app/domains/identity/security.py`
  - `backend/app/domains/identity/repository.py`
  - `backend/app/domains/identity/session_service.py`
  - `backend/app/core/config.py`、`backend/.env.example`
  - `backend/tests/test_identity_session_core.py`
  - `backend/pyproject.toml`、`backend/uv.lock`
  - `README.md`、`backend/README.md`、`05-后端接口设计.md`
  - `scripts/verify.sh` 和本验收文件
- 测试结果：
  - 专项单元与 PostgreSQL 集成测试：4 passed，无跳过。
  - 同一 openid 重复解析返回同一内部用户，不创建重复身份。
  - openid 哈希稳定、密文随机且可认证解密；篡改密文被拒绝。
  - 数据库不保存 openid、unionid、access token、refresh token 或 Provider session key 明文。
  - 原始 access/refresh token 使用 `SecretStr`，repr 脱敏；数据库只保存 HMAC-SHA256。
  - active session 可认证；revoke 后立即失效；disabled 用户不能签发新会话。
  - 缺少或短于 32 字节的密钥配置默认拒绝。
  - `./scripts/verify.sh --full`：退出码 0；后端 28 passed，前端 19 passed，Ruff、OpenAPI、TypeScript、H5 和微信小程序构建通过。
- 验收证据：本文件。
- Git commit：提交后在阶段交付消息中提供。
- 推送结果：推送后在阶段交付消息中提供。
- 未完成项：真实微信 Provider、登录/刷新/登出 API、成员授权与租户初始化事务。
- 已知风险：本阶段安全原语只有在密钥来自 Secret Manager 且定期轮换时才达到生产要求。
- 下一步：Phase 1E-B 接入受控开发 Provider 和认证 API，生产环境默认拒绝 fake Provider。

## 安全边界声明

本阶段只签发未绑定租户/小区的初始会话。它没有接受客户端 `X-Tenant-ID` 或 `X-Community-ID` 来写入会话，也没有把前端守卫当成授权。租户作用域必须在下一阶段查询有效 group membership、角色和数据范围后单独绑定；在该校验完成前，对外登录 API 不开放。

测试使用明显虚构的微信标识和本地测试密钥，所有数据库写入在测试事务结束时 rollback。验收记录不包含真实 token、密钥、openid、unionid 或个人信息。
