# Phase 1B-A HTTP 契约任务包与验收

> 开始日期：2026-08-04
> 状态：已完成，待提交

## 基本信息

- 任务编号：PHASE-1B-A
- 任务名称：统一响应、request ID、错误处理与 OpenAPI 契约
- 需求来源：`05-后端接口设计.md` 第 3、14、18、19 节与 Phase 1A 后续计划
- 风险等级：中
- 负责人：Codex 与用户协作
- 目标分支：`phase/1b-http-contract`

## 业务目标

让前后端从第一个业务接口开始就使用同一套成功/错误响应、request ID 和类型契约，使错误可以追踪、客户端可以稳定解析，并通过版本化 OpenAPI 防止接口字段静默漂移。

## 允许修改

- 后端 schemas、错误处理、请求上下文、中间件、健康接口和测试。
- 前端 request client、响应类型和纯函数测试。
- `openapi/openapi.json` 及导出/一致性检查脚本。
- `05-后端接口设计.md`、README、验证脚本和本任务验收证据。

## 禁止修改

- 数据库依赖、Alembic 配置或迁移文件。
- 登录、权限、租户、金额和业务状态机实现。
- 生产环境、真实凭据和真实个人数据。
- 合并或直接推送 `main`。

## 事实源与验收编号

- 相关产品文档：`05-后端接口设计.md`
- 相关权限规则：本阶段不鉴权；错误模型为后续 `PERMISSION_DENIED` 和 `ENTITLEMENT_REQUIRED` 预留
- 相关状态机：不改变业务状态；为 `STATE_CONFLICT`、`VERSION_CONFLICT` 预留统一表达
- `07-验收标准.md`：第 14 节 API 与合同验收、第 16 节错误不泄漏内部信息、第 19 节 request ID 可关联

## 必须通过的场景

- 正常路径：健康接口返回 `{data, meta.request_id}`，响应头返回同一 `X-Request-ID`。
- 无权限路径：本阶段没有受保护资源；通过错误码枚举和 OpenAPI 模型保留契约。
- 非法状态：非法/过长请求 ID 不信任，服务端生成安全 request ID。
- 重复请求/幂等：本阶段只有 GET；相同合法 `X-Request-ID` 在单次请求链路保持一致。
- 跨租户访问：不适用，没有租户业务数据。
- 并发或失败回滚：每个请求使用独立上下文；异常统一返回，不写数据库或外部系统。

## 外部副作用与审批

- 涉及的操作 ID：`edit_in_task_scope`、`commit_feature_branch`、`push_remote_branch`
- 是否需要人工批准：阶段分支推送已由用户明确要求；本阶段不创建数据库迁移、不合并 `main`
- 批准范围、环境与有效期：当前任务、Gitee 仓库 `duan-wenrui/property-parking-miniapp`、`phase/1b-http-contract`
- 回滚方式：`git revert <当前阶段提交哈希>`

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：后端 schemas/core/health/tests/export 脚本，前端 API contracts/request/tests，`openapi/openapi.json`，接口文档、README 和验证脚本
- 测试结果：后端 Ruff/格式检查通过、6 个 Pytest 通过；前端 TypeScript 通过、6 个 Vitest 通过；H5/微信小程序构建通过；OpenAPI 快照检查通过
- 验收证据目录：`harness/evidence/`
- Git commit：当前文档所在提交；提交后在阶段交付消息中提供精确哈希
- 推送结果：验证和提交后在阶段交付消息中提供
- 未完成项：数据库、鉴权、租户作用域、业务接口
- 已知风险：`ready` 目前只检查应用进程；request client 尚未注入会话、租户、幂等键或实现刷新单飞锁；OpenAPI 目前只有健康接口
- 下一步：Phase 1B-B 数据库与迁移基线，需要单独审批迁移操作

## 验收结果

- 合法客户端 `X-Request-ID: acceptance-http-001` 在响应头和 `meta.request_id` 中保持一致。
- 非法 request ID 被替换为服务端生成的 `req_` 前缀 ID。
- 404 返回 `RESOURCE_NOT_FOUND` 和安全中文消息，不透传框架英文 detail。
- 请求验证失败返回 HTTP 400、`VALIDATION_ERROR` 和不包含原始输入值的字段明细。
- 畸形成功响应会在前端抛出 `INVALID_API_RESPONSE`，未知错误体不会直接展示上游原始文本。
- OpenAPI 版本为 3.1.0，包含 2 条路径、5 个 schema 和统一错误响应模型。
