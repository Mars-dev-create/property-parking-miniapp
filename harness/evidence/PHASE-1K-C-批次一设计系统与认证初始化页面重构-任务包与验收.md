# Phase 1K-C 批次一设计系统与认证初始化页面重构任务包与验收

## 基本信息

- 任务编号：PHASE-1K-C
- 任务名称：Design Token、公共状态组件、登录、首次初始化和小区选择商业级重构
- 需求来源：`FR-AUTH-001` 至 `FR-AUTH-004`、`AC-AUTH-001` 至 `AC-AUTH-006`、`AC-GEN-003`
- 风险等级：中
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

在不改变 OpenAPI、认证、租户/小区作用域和权限逻辑的前提下，建立可映射到 Figma 的统一 Design Token 与基础组件，并完成登录、创建/加入物业和小区选择页面重构。

## 允许修改

- Batch 1 Figma 独立文件、设计节点、截图和映射文档。
- `frontend/src/styles`、`frontend/src/components/base` 和 Batch 1 页面。
- Batch 1 Vitest、Playwright、H5/微信构建与验收凭证。
- 页面覆盖矩阵、待评审记录和本任务包。

## 禁止修改

- 不修改 OpenAPI、后端接口、业务状态机、角色权限和数据范围。
- 不把 Mock 数据硬编码进 Vue 页面，不让生产构建默认启用 Mock。
- 不实现楼栋、商铺、车位和统计的假接口或假成功。
- 不接真实微信授权、支付、审核、共享环境或生产发布。
- 不写入 Token、密钥、真实用户、手机号、住址或会话凭据。

## 必须通过的场景

- 登录隐私门禁、提交禁用、可见错误反馈和开发预览边界保持正确。
- 创建物业和接受邀请码沿用真实 service、请求结构、幂等和服务端作用域。
- 小区选择覆盖 loading、default、empty、error、no-permission 和 binding 状态。
- 触控区不小于 44px，小屏与长文本无关键内容截断。
- Figma Frame、组件和代码映射可追踪，节点使用语义命名与 Auto Layout。
- H5 与微信小程序构建、TypeScript、Vitest、Playwright 和仓库门禁通过。

## 预期验收命令

```bash
cd frontend
pnpm type-check
pnpm test
pnpm evidence:ui
pnpm build:h5
pnpm build:mp-weixin
cd ..
./scripts/verify.sh --quick
```

## 完成记录

### 2026-08-11 商业化复验

- 全局品牌由绿色切换为 Brand Navy `#14213d` + Action Cobalt `#1d4ed8` + Cool Grey；Success `#16794c` 单独表达成功状态。
- 新增严格配置 `VITE_WECHAT_LOGIN_ENABLED`，由平台 adapter 与配置共同解析 `available / unsupported-platform / provider-disabled`。
- H5 与 Provider 未启用环境首屏直接显示“微信登录暂不可用”；Development 的“进入功能预览”为主操作，协议框仅在能力可用时出现。
- Figma Working Root：[`391:152`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=391-152)，新增 390/1440 登录三态与 App Shell 共 8 个 Ready-for-Dev Frame。
- 复验结果：17 个 Vitest 文件 / 74 项测试通过；Batch 1 Playwright 3 场景通过；H5 与微信小程序构建通过。

- Figma 文件：[物业管理小程序-Design-System与批次1-2026-08-07](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp)，Approved Root 为 [`33:522`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-522)。
- Figma 结果：4 个变量集合、90 个变量、25 个语义 Alias、7 个字体样式、3 个阴影样式；17 个状态 Frame 已标记 `Ready-For-Dev`。
- Figma QA：221 个文本节点字体检查通过，24 个交互节点触控检查通过，broken alias、缺失 Web syntax、缺失 scope 和小于 44px 触控项均为 0。
- 公共实现：`AppPage`、`AppButton`、`AppFormField`、`AppNotice`、`AppStatePanel` 与统一 SCSS/运行时 Token。
- 页面实现：登录、首次初始化、小区选择已按 Approved Design 重构；现有 service、Store、权限与 API Contract 保持不变。
- 自动化结果：TypeScript 通过；13 个 Vitest 文件 / 43 项测试通过；7 个 Playwright 场景通过；H5 和微信小程序构建通过。
- Figma 截图目录：`harness/evidence/runs/PHASE-1K-C/figma/`，共 8 张。
- 截图目录：`harness/evidence/runs/PHASE-1K-C/ui/`。
- UI 截图：桌面 1440px、普通手机 390px、小屏 320px，以及登录错误、初始化 Create/Join/Error、小区 Loading/Default/Empty/Error/NoPermission，共 12 张。
- 映射文档：`docs/design/Figma-Frame与uni-app映射表.md`。
- UI 验收记录：`harness/evidence/runs/PHASE-1K-C/UI验收记录.md`。
- Git commit：`14945a3 feat(frontend): rebuild batch 1 auth and onboarding UI`。
- 未完成项：Batch 2/3 页面、微信开发者工具/真机、真实 Provider 不属于本任务；Figma 长期团队归属保留 `REVIEW-20260807-001`。
