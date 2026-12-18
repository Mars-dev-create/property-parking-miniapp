# Figma Frame 与 uni-app 映射表

> 批次：PHASE-1K-C / Batch 1
> 日期：2026-08-11
> Figma 文件：[物业管理小程序-Design-System与批次1-2026-08-07](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp)
> Approved Root：[Approved/Batch-1](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-522)

## 1. 映射原则

- `06-Approved-Design` 保留 2026-08-07 历史批准稿；本次商业化改版明确以 `90-AI-Working / Commercial Redesign / 2026-08-11` 为当前实现事实源，待后续设计评审再复制到 Approved。
- Approved Root 和 17 个状态 Frame 均写入 `property_miniapp/status = Ready-For-Dev`。
- Figma 的 React + Tailwind 代码仅作为结构参考；实现已转换为 uni-app + Vue 3 + TypeScript + SCSS Token。
- 页面继续调用现有 `services`、Pinia Store 和 OpenAPI Contract，没有把截图中的示例数据硬编码进 Vue 页面。
- Figma 以 `Noto Sans SC` 保证中文设计稿可读；代码使用跨端系统中文字体栈。

## 2. Design System 与公共组件

| Figma 节点 | node-id | uni-app 实现 | 约束 |
| --- | --- | --- | --- |
| Foundations/Token-Overview | [`10:2`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=10-2) | `frontend/src/styles/tokens.scss`、`tokens.ts`、`App.vue` | 语义颜色、8pt 间距、字体、圆角、阴影、44px 触控下限 |
| Button | [`19:2`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=19-2) | `frontend/src/components/base/AppButton.vue` | Primary / Secondary / Danger；Default / Loading / Disabled |
| FormField | [`23:2`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=23-2) | `frontend/src/components/base/AppFormField.vue` | Label、48px 控件、Help / Error / Disabled |
| Notice | [`25:2`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=25-2) | `frontend/src/components/base/AppNotice.vue` | Info / Success / Warning / Error |
| StatePanel | [`26:35`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=26-35) | `frontend/src/components/base/AppStatePanel.vue` | Loading / Empty / Error / NoPermission / Success |
| PageHeader | [`28:2`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=28-2) | `frontend/src/components/base/AppPage.vue` | Brand / Neutral 页头、当前作用域、状态分流与内容插槽 |

## 3. 微信登录

代码入口：`frontend/src/pages/auth/login/index.vue`

| Approved Frame | node-id | 代码状态/触发条件 |
| --- | --- | --- |
| Auth/Login/Default/Mobile | [`33:526`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-526) | 未勾选协议；主按钮 Disabled |
| Auth/Login/Loading/Mobile | [`33:542`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-542) | `submitting = true`；按钮 Loading 且阻止重复提交 |
| Auth/Login/Error/Mobile | [`33:558`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-558) | 微信能力或登录 API 失败；`AppNotice(error)` |
| Auth/Login/NoPermission/Mobile | [`33:575`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-575) | 服务端拒绝登录/账号状态异常时沿用 API 错误信息 |
| Auth/Login/Success/Mobile | [`33:592`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-592) | 登录成功 Toast 后按服务端事实跳转初始化或小区选择 |

### 3.1 2026-08-11 商业化改版（当前 Ready-for-Dev）

Working Root：[`391:152`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=391-152)，Page：`90-AI-Working`。以下节点均写入 `property_miniapp/status = Ready-For-Dev`。

| Figma Frame | node-id | uni-app 状态 / 实现 |
| --- | --- | --- |
| Auth/Login/Unavailable/Mobile | [`392:153`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=392-153) | H5 或 Provider 未启用；首屏说明、预览主操作、禁用微信登录 |
| Auth/Login/Available/Mobile | [`392:167`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=392-167) | 小程序 + 配置启用；显示协议门禁和微信登录 |
| Auth/Login/Runtime-Error/Mobile | [`392:181`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=392-181) | `uni.login` 或登录 API 失败；保留同意状态并支持重试 |
| Auth/Login/Unavailable/Desktop | [`393:152`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=393-152) | 1440px 双栏不可用态 |
| Auth/Login/Available/Desktop | [`393:171`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=393-171) | 1440px 双栏可用态 |
| Auth/Login/Runtime-Error/Desktop | [`393:191`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=393-191) | 1440px 双栏运行时错误态 |
| App-Shell/Overview/Desktop | [`394:152`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=394-152) | `AppPage` 与业务工作台桌面层级参考 |
| App-Shell/Overview/Mobile | [`394:194`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=394-194) | 390px 公共工作台与 Tab 层级参考 |

能力模型：`frontend/src/config/env.ts` + `frontend/src/services/wechat.ts`；页面：`frontend/src/pages/auth/login/index.vue`；测试：`frontend/tests/wechat-capability.test.ts`、`frontend/tests/login-model.test.ts`、`frontend/e2e/batch1-design-evidence.spec.ts`。

## 4. 首次初始化

代码入口：`frontend/src/pages/onboarding/index.vue`

| Approved Frame | node-id | 代码状态/触发条件 |
| --- | --- | --- |
| Onboarding/Workspace/Create/Mobile | [`33:612`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-612) | `mode = create`；物业组织与首个小区表单 |
| Onboarding/Workspace/Join/Mobile | [`33:624`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-624) | `mode = join`；6 位邀请码表单 |
| Onboarding/Workspace/Loading/Mobile | [`33:635`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-635) | `createSubmitting` 或 `joinSubmitting`；字段与按钮禁用 |
| Onboarding/Workspace/Error/Mobile | [`33:647`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-647) | API 非 403 错误；错误 Notice 和可重试按钮 |
| Onboarding/Workspace/NoPermission/Mobile | [`33:660`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-660) | API 403；Warning Notice 明确无权执行 |
| Onboarding/Workspace/Success/Mobile | [`33:670`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-670) | 服务端事务成功、Store 写入确认作用域、跳转楼栋页 |

## 5. 小区选择

代码入口：`frontend/src/pages/onboarding/scopes/index.vue`

| Approved Frame | node-id | 代码状态/触发条件 |
| --- | --- | --- |
| Onboarding/Scope/Default/Mobile | [`33:686`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-686) | 服务端候选项按租户分组展示 |
| Onboarding/Scope/Loading/Mobile | [`33:707`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-707) | 验证会话与加载候选作用域 |
| Onboarding/Scope/Empty/Mobile | [`33:714`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-714) | 候选列表为空；引导创建或加入物业 |
| Onboarding/Scope/Error/Mobile | [`33:721`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-721) | 网络或服务错误；支持重新加载 |
| Onboarding/Scope/NoPermission/Mobile | [`33:728`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-728) | API 403；不提供扩大权限的客户端操作 |
| Onboarding/Scope/Success/Mobile | [`33:735`](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=33-735) | 绑定 API 返回匹配作用域后进入业务 Tab |

## 6. “我的”模块专项设计事实

本轮没有把外部 Demo 冒充 Approved Figma Frame。经设计审查后的代码事实、状态/API 映射与视觉约束分别落在：

- `.planning/profile-redesign-20260820/design-spec.md`
- `.planning/profile-redesign-20260820/design-review.md`
- `design-system/property-parking-miniapp/pages/profile.md`

| 页面/状态 | uni-app 实现 | 关键合同 |
| --- | --- | --- |
| 我的/Default | `frontend/src/pages/profile/index.vue` | 暖色工作区、钴蓝身份、琥珀 VIP、13 项菜单、2 项复用快捷入口、独立退出 |
| 我的/Permission-Denied | 同上 + `pages/profile/permissions/index.vue` | 常显“无权限”，跳到服务端权限解释 |
| 我的/Plan-Locked | 同上 + `pages/profile/subscription/index.vue` | 常显“开通VIP”，不伪造购买成功 |
| 我的/Sync-Error | 同上 | 常显“待同步”，未知状态不放行 |
| 我的群组 | `pages/profile/groups/index.vue` | 本人群组可读、唯一限时邀请码生成/复制/停用、邀请码加入；管理能力独立鉴权 |
| 消息通知 | `pages/profile/notifications/index.vue` | 四类筛选、整行幂等已读、服务端目标导航 |

## 7. 验收证据

### 7.1 Building Generation V2 代码事实映射

本轮楼栋复杂表单以已验收 uni-app 页面和 Playwright 证据为当前实现事实源，视觉沿用 Trust & Authority 商业 B2B 设计系统；尚未创建新的 Approved Figma Frame，不把历史 Batch 2 占位稿冒充当前成品。

| 交互状态 | uni-app 实现 | 验收证据 |
| --- | --- | --- |
| Building/Create/Compact | `frontend/src/pages/building-extra/create/index.vue` | `20260903-compact-building/ui/01-compact-building-form-mobile-390.png` |
| Building/Create/Saved | 同上 | `20260903-compact-building/ui/02-compact-building-saved-mobile-390.png` |
| Building/Detail/Active | `frontend/src/pages/building-extra/detail/index.vue` | `PHASE-1L-C-B/ui/01-building-detail-active-mobile-390.png` |

紧凑单页表单、避难层保留、剔除层/房号不生成和服务端预览指纹的合同事实分别位于 `frontend/src/services/buildings.ts`、`frontend/src/pages/building/model.ts` 与 `openapi/openapi.json`。

- Figma 截图：`harness/evidence/runs/PHASE-1K-C/figma/`
- Playwright 截图：`harness/evidence/runs/PHASE-1K-C/ui/`
- Figma 节点状态：`harness/evidence/runs/PHASE-1K-C/figma/state.json`
- UI 验收记录：`harness/evidence/runs/PHASE-1K-C/UI验收记录.md`
- 自动化脚本：`frontend/e2e/batch1-design-evidence.spec.ts`

## 8. 后续批次边界

- Batch 2：将 Building Generation V2 已验收代码事实补录为 Approved Frame，再设计商铺与车位；车位必须先冻结事实预览合同。
- Batch 3：统计与协议后续补录 Approved Frame；“我的”本轮先以已评审代码事实和专项设计规范为准。
- 微信真机、真实微信 Provider、支付和平台审核不属于本批次，不能用 H5 结果替代。
