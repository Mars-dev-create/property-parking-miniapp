# Phase 1B-B 前端请求策略任务包与验收

> 开始日期：2026-08-04
> 状态：已完成，待提交

## 基本信息

- 任务编号：PHASE-1B-B
- 任务名称：前端会话、作用域、幂等与超时请求策略
- 需求来源：`04-前端技术架构.md` 第 6、7 节和 Phase 1B-A HTTP 契约
- 风险等级：中
- 负责人：Codex 与用户协作
- 目标分支：`phase/1b-frontend-transport`

## 业务目标

让所有前端 API 调用通过同一个可测试策略注入会话、租户/小区、request ID、幂等键和超时，防止页面自行拼接可信请求头或因连续点击产生缺少幂等标识的写请求。

## 允许修改

- 前端 session/scope store、API context、请求策略、request client 和测试。
- 前端架构文档、README、验证脚本和本验收证据。

## 禁止修改

- 后端鉴权、数据库、迁移和业务接口。
- 长期持久化 token 或完整隐私数据。
- 页面直接覆盖 Authorization、租户、小区、request ID 和幂等请求头。
- 生产环境、真实凭据、合并 `main`。

## 事实源与验收编号

- 相关产品文档：`04-前端技术架构.md`
- 相关权限规则：前端只改善体验，后端仍是权限和数据范围最终权威
- 相关状态机：写请求携带幂等键，但不实现业务状态迁移
- `07-验收标准.md`：AC-BLD-002、AC-FEE-002 的重复提交基础；第 17 节登录失效、重复提交和作用域缓存边界

## 必须通过的场景

- 正常路径：GET 注入 request ID、会话和当前作用域，默认 15 秒超时。
- 无权限路径：前端无 token 时不伪造 Authorization；最终拒绝由后端实现。
- 非法状态：页面传入的保留请求头被过滤，不能覆盖可信上下文。
- 重复请求/幂等：POST/PUT/PATCH/DELETE 默认携带幂等键，显式键保持不变。
- 跨租户访问：作用域只来自集中 store，不接受单次页面请求覆盖；后端后续仍需重新授权。
- 并发或失败回滚：本阶段无业务写入；网络失败返回结构化 ApiClientError。

## 外部副作用与审批

- 涉及的操作 ID：`edit_in_task_scope`、`commit_feature_branch`、`push_remote_branch`
- 是否需要人工批准：阶段分支推送已由用户明确要求；不涉及迁移、部署或真实外部调用
- 批准范围、环境与有效期：当前任务、Gitee 仓库 `duan-wenrui/property-parking-miniapp`、`phase/1b-frontend-transport`
- 回滚方式：`git revert <当前阶段提交哈希>`

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：`frontend/src/api/context.ts`、`policy.ts`、`request.ts`、session store、main 初始化、请求策略测试；后端 PATCH method override 适配与测试；前后端架构文档、README 和本任务包
- 测试结果：前端 TypeScript 通过、11 个 Vitest 通过、H5/微信小程序构建通过；后端 Ruff/格式通过、7 个 Pytest 通过、OpenAPI 一致
- 验收证据目录：`harness/evidence/`
- Git commit：当前文档所在提交；提交后在阶段交付消息中提供精确哈希
- 推送结果：验证和提交后在阶段交付消息中提供
- 未完成项：后端鉴权、token 刷新、数据库和业务接口
- 已知风险：access token 当前只保存在内存且没有刷新单飞锁；作用域尚未由后端会话验证；自动幂等键需要后端幂等存储才能形成完整保证
- 下一步：进入数据库基线审批，或继续实现微信适配器接口与 mock

## 验收结果

- GET 默认 15 秒超时，写请求默认 30 秒，可由 facade 显式缩短或延长。
- Authorization、`X-Tenant-ID`、`X-Community-ID`、`X-Request-ID`、`Idempotency-Key` 和 method override 不能被页面 header 覆盖。
- 无会话/作用域时不伪造对应请求头。
- POST/PUT/PATCH/DELETE 自动生成幂等键；业务 facade 提供稳定键时保持原值。
- 微信小程序逻辑 PATCH 使用 POST + `X-HTTP-Method-Override: PATCH`，后端只允许这一种单向还原。
- method override 不改变 OpenAPI 对外的 PATCH 契约，也不绕过后续路由权限与审计。
