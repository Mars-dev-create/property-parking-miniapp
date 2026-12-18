# PHASE-1K-C UI 验收记录

> 最近复验：2026-08-11
> 范围：Design Token、公共组件、微信登录、首次初始化、小区选择
> Figma Commercial Working Root：[391:152](https://www.figma.com/design/LBrHx9VdZ3jnMBUEDrSTGp?node-id=391-152)
> 实现提交：`14945a3 feat(frontend): rebuild batch 1 auth and onboarding UI`

## 1. 自动化结果

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| TypeScript | 通过 | `pnpm type-check`，0 error |
| Vitest | 通过 | 17 个测试文件、74 项测试全部通过 |
| Playwright | 通过 | Batch 1 登录、初始化和小区选择 3 个场景通过 |
| H5 构建 | 通过 | `pnpm build:h5`，产物生成完成 |
| 微信小程序构建 | 通过 | `pnpm build:mp-weixin`，`dist/build/mp-weixin` 生成完成 |
| Figma 字体检查 | 通过 | 221 个文本节点，非 `Noto Sans SC` 节点为 0 |
| Figma 触控检查 | 通过 | 24 个交互节点，小于 44px 的节点为 0 |
| 商业化 Working 状态 | 通过 | 8 个新 Frame 均标记 `Ready-For-Dev`；25 个语义 Alias 无断链，零 `ALL_SCOPES` |

构建输出仅包含 Dart Sass legacy JS API 和 Node `module.register()` 弃用警告，不影响本次构建和测试结果；未忽略任何 error。

## 2. Playwright 新增截图

| 文件 | 视口/状态 | 验收结论 |
| --- | --- | --- |
| `01-login-unavailable-desktop-1440.png` | 1440×1000 / 登录不可用 | 海军蓝品牌区与认证操作区层级清晰 |
| `02-login-unavailable-mobile-390.png` | 390×844 / 登录不可用 | 首屏直接显示能力状态，无无效协议勾选框 |
| `03-login-unavailable-small-mobile-320.png` | 320×720 / 登录不可用 | 主操作、禁用登录与边界说明无重叠 |
| `04-login-unavailable-landscape-844x390.png` | 844×390 / 横屏 | 保持单栏完整宽度，不提前挤入桌面双栏 |
| `05-onboarding-create-mobile-390.png` | 390×844 / 创建模式 | 页头、双模式切换、两字段和主操作层级清晰 |
| `06-onboarding-join-mobile-390.png` | 390×844 / 加入模式 | 邀请码字段和安全边界说明完整 |
| `07-onboarding-error-mobile-390.png` | 390×844 / API 409 | 服务端错误可见，重复提交保护保留 |
| `08-scope-loading-mobile-390.png` | 390×844 / Loading | 加载说明明确且不显示旧数据 |
| `09-scope-default-mobile-390.png` | 390×844 / Default | 两个小区、角色与权限数可快速扫描 |
| `10-scope-empty-mobile-390.png` | 390×844 / Empty | 提供创建或加入物业的明确下一步 |
| `11-scope-error-mobile-390.png` | 390×844 / Error | 展示后端错误并提供重新加载 |
| `12-scope-no-permission-mobile-390.png` | 390×844 / NoPermission | 明确说明权限不足，不提供越权操作 |

截图目录：`harness/evidence/runs/PHASE-1K-C/ui/`

## 3. Figma 截图

| 文件 | 内容 |
| --- | --- |
| `01-cover.png` | 文件封面、技术与业务边界 |
| `02-foundations.png` | 颜色、排版、间距、圆角和阴影 |
| `03-button-component.png` | Button 9 个 Variant |
| `04-components.png` | FormField、Notice、StatePanel、PageHeader |
| `05-login-states.png` | 登录 5 状态 |
| `06-onboarding-states.png` | 初始化 6 状态 |
| `07-scope-states.png` | 小区选择 6 状态 |
| `08-approved-batch1.png` | Approved Design 全部 17 状态 |

截图目录：`harness/evidence/runs/PHASE-1K-C/figma/`

## 4. 人工视觉检查

- 桌面、390px 和 320px 均无横向溢出、文字截断、卡片重叠或按钮超出容器。
- 品牌与主交互已从绿色切换为海军蓝 + 钴蓝，成功绿保持独立语义。
- Primary、Secondary、Disabled、Error、Warning 与 NoPermission 层级可区分。
- 登录协议、小区角色、权限数和服务端错误在小屏上仍可扫描。
- 表单、按钮和状态组件均使用统一 Token；页面没有散落颜色常量。
- H5 只作为视觉与交互自动化凭证，不能替代微信开发者工具和真机验收。

## 5. 未完成与外部边界

- 未配置真实微信 Provider；H5 首屏按能力模型直接显示不可用，不再伪装成点击后的运行时错误。
- 微信开发者工具导入与真机截图尚未执行；微信构建已通过。
- Batch 2/3 页面不属于本记录。
- Figma 长期团队归属仍记录在 `待评审文档.md` 的 `REVIEW-20260807-001`。
