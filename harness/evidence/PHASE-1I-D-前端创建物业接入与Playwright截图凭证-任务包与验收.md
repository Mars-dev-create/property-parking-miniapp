# Phase 1I-D 前端创建物业接入与 Playwright 截图凭证任务包与验收

## 基本信息

- 任务编号：PHASE-1I-D
- 任务名称：前端创建物业真实 API 接入、重复提交保护与 Playwright 截图凭证
- 需求来源：`FR-AUTH-003`、`FR-SUB-001`、`AC-AUTH-004`、两周 MVP 工作区初始化闭环
- 风险等级：中
- 负责人：Codex
- 目标分支：`phase/1i-d-onboarding-create-integration`

## 业务目标

让已登录的新用户从首次初始化页调用真实 `POST /api/v1/tenants`，创建成功后使用服务端返回的租户和小区作用域进入楼栋页；失败时保留表单并展示明确错误。

## 允许修改

- 前端初始化页、workspace service、统一 request client 和相应测试。
- Phase 1I-D Playwright 自动化与移动端截图凭证。
- 验收脚本、README、前端架构和当前进度文档。

## 禁止修改

- 不实现邀请码创建、撤销或加入。
- 不修改创建物业后端事务、数据库模型和 OpenAPI。
- 不执行共享/生产数据库迁移，不部署、不推送远端。
- 不记录真实 token、微信 code、个人数据或其他凭据。

## 事实源与验收编号

- 相关产品文档：`01-产品需求文档.md` 的 `FR-AUTH-003`、`FR-SUB-001`。
- 相关权限规则：创建者身份由 Bearer session 决定，客户端不提交角色或作用域 UUID。
- 相关状态机：工作区初始化必须原子成功或完整失败。
- `07-验收标准.md`：`AC-AUTH-004`、API 与合同验收、自动化凭证要求。

## 必须通过的场景

- 正常路径：规范化名称后创建工作区，写入服务端返回的作用域并进入楼栋页。
- 无权限路径：401 由统一 request client 进入既有 refresh/错误链路；本阶段复用后端 Phase 1I-C 凭证。
- 非法状态：409 错误在表单内可见，不清空输入，不伪造成功。
- 重复请求/幂等：写请求携带 UUID v4 格式幂等键；提交中按钮禁用，防止重复点击。
- 跨租户访问：tenant/community ID 仅取服务端成功响应，页面不生成或提交 UUID。
- 并发或失败回滚：前端失败时不更新 scopeStore；事务回滚沿用 Phase 1I-B/C 后端验证。

## 外部副作用与审批

- 涉及的操作 ID：`edit_in_task_scope`、`run_local_tests`、`create_feature_commit`。
- 是否需要人工批准：功能分支内本地修改、验证和提交不需要新增批准；远端推送仍需明确批准。
- 批准范围、环境与有效期：仅当前本地仓库和 Phase 1I-D 分支。
- 回滚方式：Git revert 本阶段独立提交。

## 验收命令

```bash
cd frontend
pnpm type-check
pnpm test
pnpm playwright test --config=playwright.config.ts
pnpm build:h5
pnpm build:mp-weixin
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改文件：初始化页、workspace service、UUID 幂等键生成器、前端环境示例、Playwright 配置与专项用例、Vitest、验收脚本、README、前端架构和进度文档。
- 测试结果：TypeScript 通过；Vitest 12 个文件/40 项测试通过；Playwright 3 项通过；H5 与微信小程序构建通过；仓库 quick 门禁通过。
- 验收证据目录：`harness/evidence/runs/PHASE-1I-D/`，包含 UI 验收记录和 3 张移动端 PNG。
- Git commit：本任务包所在独立 Phase 1I-D 提交。
- 推送结果：未授权推送。
- 知识库待同步：`ONBOARDING-UI` 与 `WORKSPACE-INITIALIZATION-DOMAIN` 状态在每日收尾或阶段里程碑批量更新，本功能 commit 不重建知识库。
- 未完成项：邀请码加入仍属于 Phase 1J。
- 已知风险：真实微信 Provider 尚未接入，Playwright 使用开发预览和受控 HTTP mock 验证前端状态。
- 下一步：Phase 1J 邀请码持久化、创建/撤销/加入 API 与前端加入闭环。
