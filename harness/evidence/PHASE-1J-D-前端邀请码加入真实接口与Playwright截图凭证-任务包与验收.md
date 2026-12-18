# Phase 1J-D 前端邀请码加入真实接口与 Playwright 截图凭证任务包与验收

## 基本信息

- 任务编号：PHASE-1J-D
- 任务名称：前端邀请码加入真实 API 接入、重复提交保护与 Playwright 截图凭证
- 需求来源：`FR-AUTH-003`、`FR-GRP-001`、`FR-GRP-002`、`AC-AUTH-005`、`AC-AUTH-006`
- 风险等级：中
- 负责人：Codex
- 目标分支：`phase/1j-d-onboarding-invitation-integration`

## 业务目标

让已登录且尚未绑定物业的新用户从首次初始化页调用真实 `POST /api/v1/invites/actions/accept`，加入成功后只使用服务端返回的租户和小区作用域进入楼栋页；邀请码无效、过期、撤销或用尽时保留输入并显示明确错误。

## 允许修改

- 前端初始化页、邀请码 service 和相应 Vitest。
- Phase 1J-D Playwright 自动化、移动端截图和 UI 验收记录。
- 验收脚本、README、前端架构和当前进度文档。

## 禁止修改

- 不修改邀请码后端事务、数据库模型、权限规则或 OpenAPI。
- 不实现邀请码创建/撤销管理页面或成员管理页面。
- 不执行共享/生产数据库迁移，不部署、不推送远端。
- 不在测试、截图和日志中记录真实邀请码、token、微信 code 或个人数据。
- 不重建知识库；仅记录待同步功能状态。

## 事实源与验收编号

- 相关产品文档：`01-产品需求文档.md` 的 `FR-AUTH-003`、`FR-GRP-001`、`FR-GRP-002`。
- 相关权限规则：加入结果、角色和作用域均由服务端邀请事务决定，客户端不提交 tenant/community UUID。
- 相关状态机：有效邀请码原子加入；过期、撤销、用尽或已加入必须拒绝且不产生前端伪成功。
- `07-验收标准.md`：`AC-AUTH-005`、`AC-AUTH-006`、UI 自动化与截图凭证要求。

## 必须通过的场景

- 正常路径：规范化 6 位邀请码后接受邀请，写入服务端返回的作用域并进入楼栋页。
- 无权限路径：401 沿用统一 request client 的 refresh/错误链路；后端拒绝证据由 Phase 1J-C 覆盖。
- 非法状态：409 撤销/过期/用尽错误在表单内可见，不清空邀请码，不写入本地作用域。
- 重复请求/幂等：写请求自动携带 UUID v4 幂等键；提交中按钮禁用，重复点击不产生第二次请求。
- 跨租户访问：tenant/community ID 只取接受邀请响应；物业和小区名称只取服务端候选作用域。
- 并发或失败回滚：接受接口失败不更新 scopeStore；后端并发与事务回滚沿用 Phase 1J-B/C 凭证。

## 外部副作用与审批

- 涉及的操作 ID：`edit_in_task_scope`、`run_local_tests`、`create_feature_commit`。
- 是否需要人工批准：不需要；仅当前功能分支内本地修改、验证和提交。
- 批准范围、环境与有效期：当前本地仓库和 Phase 1J-D 分支。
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

- 修改文件：初始化页、邀请码 service、service Vitest、Vitest 别名配置、Playwright 专项用例、3 张移动端截图、UI 验收记录、README、前端架构、进度文档和验收脚本。
- 测试结果：TypeScript 通过；Vitest 13 个文件/43 项测试通过；Playwright 4 项通过；H5 与微信小程序构建通过；仓库 quick 门禁通过。
- 验收证据目录：`harness/evidence/runs/PHASE-1J-D/`，包含 UI 验收记录和 3 张移动端 PNG。
- Git commit：本任务包所在独立 Phase 1J-D 提交。
- 推送结果：未授权推送。
- 知识库待同步：`INVITATION-JOIN`、`ONBOARDING-UI` 在 Phase 1J 里程碑或每日收尾批量更新，本功能 commit 不重建知识库。
- 未完成项：邀请码列表、创建/撤销管理页面和成员管理仍属于后续功能；真实微信 Provider/真机未接入。
- 已知风险：真实微信 Provider 尚未接入，Playwright 使用开发预览和受控 HTTP mock 验证前端状态。
- 下一步：完成后进入 Phase 1K 通用审计、幂等和最小 Outbox。
