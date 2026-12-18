---
id: wechat-device-compatibility-plan
title: 微信小程序多机型显示兼容实施方案
type: plan
status: ready
owner: property-parking-team
canonical_for: wechat-device-compatibility-plan
created_at: 2026-09-09
updated_at: 2026-09-09
source_report: docs/verification/wechat-device-compatibility-report.md
---

# 微信小程序多机型显示兼容实施方案

本方案落实 [wechat-device-compatibility-report.md](../verification/wechat-device-compatibility-report.md) 的复核结论。目标不是重写页面，而是让同一模块在支持范围内的 iOS / Android 微信上，高度、安全区、自定义导航和底部操作条表现一致。

## 1. 目标与边界

- 范围内：WXSS 高度回退、安全区 token、自定义导航保护、关键 JS 内建对象的最低版本策略、真机矩阵与验收记录。
- 范围外：业务字段、接口、状态机、视觉改版、主包拆包以外的性能优化、支付、通知。
- 不做预防性 polyfill 层；能用版本门禁解决的，不引入兼容库。
- 过时实现直接删掉并换成统一写法，不保留双轨 fallback 组件。

## 2. 支持基线（先定再改）

需求原文是“优先支持最近两个主要基础库版本”。实施前把下面这张表填成产品数字，未填写前按 `manifest.json` 的 `libVersion: 3.17.0` 作为开发假设，不向下无限兼容。

| 项目 | 建议填写 | 用途 |
|---|---|---|
| 最低基础库 | 3.17.0（与 manifest 对齐）或需求确认的“最近两个主要版本”下限 | 决定 `dvh` / `getWindowInfo` 要不要降级 |
| 最低 iOS | 待产品确认 | 决定 JavaScriptCore / `dvh` / 安全区 |
| 最低 Android | 待产品确认 | 决定 XWeb / `globalThis` / 文件选择器 |
| 最低微信 | 待产品确认 | 决定隐私弹窗、胶囊 API |
| 默认 API 域名 | `https://api.joesix.cloud` | 微信后台 request / uploadFile / downloadFile 合法域名 |

低于基线的机型：不承诺显示一致，真机矩阵里只保留一台“下限机”用于发现崩溃，不作为视觉验收机。

## 3. 显示不一致的根因

同一套代码在不同手机上长得不一样，当前不是业务分叉，而是四套规则并存：

1. 高度单位混用：通用页 / 登录 / 楼栋弹层用 `dvh`，商铺面板 / 楼栋操作菜单 / 车位运营页用 `vh`，都没有另一单位回退。
2. 安全区写法不统一：车位布局同时写 `constant(safe-area-inset-bottom)` 和 `env(...)`，其余页面多数只有 `env(...)`。
3. 自定义导航覆盖不完整：楼栋、商铺、车位、统计读取胶囊高度；登录页同样 `navigationStyle: custom` 却不读胶囊。
4. rpx 策略只作用于 H5：微信端大屏机与 H5 截图不能直接对比。

## 4. 代码方案

### 4.1 统一视口高度（P0，消掉大部分显示差异）

规则：凡是视口高度，先写旧内核认识的 `vh`，再写 `dvh`。禁止某一模块单独使用另一种单位。

```scss
.min-viewport {
  min-height: 100vh;
  min-height: 100dvh;
}

.sheet-panel {
  height: 84vh;
  height: 84dvh;
  max-height: 84vh;
  max-height: 84dvh;
}
```

弹层统一为 **84vh / 84dvh**，不要再出现商铺 `88vh`、统计导出 `82dvh`、作用域抽屉 `88dvh` 三种数字。列表区用百分比或 flex，不再用 `46dvh` / `56dvh` 这种第二套视口高度。

优先改这些文件：

| 文件 | 现状 | 改为 |
|---|---|---|
| `frontend/src/components/base/AppPage.vue` | `min-height: 100dvh` | `100vh` + `100dvh` |
| `frontend/src/components/base/LegalDocument.vue` | `100dvh` | 同上 |
| `frontend/src/pages/auth/login/index.vue` | 三处 `100dvh` | 同上 |
| `frontend/src/pages/building/index.vue` | `calc(100dvh - 280rpx)` | 先 `calc(100vh - 280rpx)` 再 `dvh` |
| `frontend/src/pages/profile/index.vue` | `calc(100dvh - 240rpx)` | 同上 |
| `frontend/src/pages/building/components/BuildingCreateSheet.vue` | `84dvh` | `84vh` + `84dvh` |
| `frontend/src/pages/building/components/RoomQuickSheet.vue` | `84dvh` / `calc(84dvh - 36rpx)` | 先 vh 再 dvh |
| `frontend/src/pages/shop/index.vue` | `height: 88vh` | 与楼栋弹层对齐为 84vh/84dvh |
| `frontend/src/components/base/AppScopeSwitcher.vue` | `88dvh` / `46dvh` | 外层 84vh/84dvh，内层 flex |
| `frontend/src/pages/statistics/index.vue` | `82dvh` / `56dvh` | 同上 |
| `frontend/src/pages/profile/roles/index.vue` | `calc(100dvh - 96rpx)` | 先 vh 再 dvh |
| `frontend/src/pages/profile/members/index.vue` | 同上 | 同上 |
| `frontend/src/pages/building/components/BuildingActions.vue` | `85vh` | 与弹层同一套 84vh/84dvh |
| `frontend/src/pages/parking/operations/index.vue` | `100vh` | 补 `100dvh` |

不要抽一个新的全局 mixin 文件，除非改完后确有三处以上完全相同的声明。优先在现有 token / 基础组件上收敛。

### 4.2 统一安全区（P0）

底部固定条、页面 padding、弹层 `bottom` 一律两行：

```scss
padding-bottom: calc(#{$spacing} + constant(safe-area-inset-bottom));
padding-bottom: calc(#{$spacing} + env(safe-area-inset-bottom));
```

左右固定条同样补 `safe-area-inset-left/right`。已有正确双写的 `BottomActionBar.vue`、`frontend/src/styles/assets.scss`、车位布局页作为样例，其余只写了 `env(...)` 的页面按同样模式补 `constant(...)`。

登录页、楼栋创建粘性底栏、户号弹层、商铺面板、作用域抽屉、角色/成员弹层是第一批。

### 4.3 自定义导航保护（P0）

`frontend/src/services/navigation-layout.ts` 改为：

1. 微信端先取 `uni.getWindowInfo()`（失败再退 `getSystemInfoSync()`）得到 `statusBarHeight`。
2. `getMenuButtonBoundingClientRect` 包在 `try/catch` 里；返回值缺少 `height` / `top` 或 `height <= 0` 时不用。
3. 默认值：`--native-navigation-top = statusBarHeight`，`--native-navigation-height = 32px`（与常见胶囊高度接近，且 CSS 已有 `88rpx` 再兜底）。
4. 登录页同样调用该函数，避免自定义导航页各走一套。

页面侧继续使用已有 CSS 变量，不把胶囊计算散落到各个 `.vue`。

### 4.4 JavaScript 内建对象（P1，用基线而不是垫片）

| 用法 | 位置 | 策略 |
|---|---|---|
| `globalThis.wx` | `frontend/src/api/files.ts` | 保留；已有 `wx?.chooseMessageFile` 可选链。基线内的微信都有 `globalThis`。 |
| `Intl.DateTimeFormat` | 登录业务日、户号特征、统计居住特征 | 基线覆盖则保留；若下限机没有 `Intl`，改用项目内已有日期格式化，不引入 polyfill。 |
| `Object.fromEntries` | policy、图标、角色、地图编辑、户号弹层 | 同上，必要时改成显式循环。 |
| `requestAnimationFrame` | 车库地图 | 已有 16ms timer 回退，保持。 |

### 4.5 文件、图片、Canvas（P1，真机验证为主）

代码只补保护，不改交互：

- 选文件 / 选图：取消、拒绝授权、无聊天文件时给出已有错误文案，不把原生错误对象抛到页面。
- `openDocument`：iOS 打不开 xlsx 时保留失败提示，不假装已打开。
- 车库地图：保持 `type=2d` 失败时回退 `createCanvasContext` 的现有逻辑；真机记录首绘、拖拽、双指缩放，不为低端机另做一套渲染器。

### 4.6 微信后台与隐私（发布门禁，不改业务）

- 公众平台配置 `api.joesix.cloud` 的 request、uploadFile、downloadFile 合法域名。`urlCheck: false` 不能代替这项。
- 核对隐私协议、用户信息、相册/选文件权限声明。页内 checkbox 保留；系统隐私弹窗按微信要求补接，不把两种同意混成一个状态。

## 5. 真机矩阵

每台设备记录：型号、系统、微信版本、基础库、网络、角色、截图、控制台错误、失败请求。

| 优先级 | 环境 | 必看 |
|---|---|---|
| P0 | 新 iPhone + 新微信 | 登录居中、楼栋/户号/商铺弹层高度、底部按钮、键盘顶起、刘海与胶囊 |
| P0 | 新 Android + 新微信 | 同上，加返回键、文件选择、文档打开 |
| P0 | 支持范围内最低 Android | `dvh` 失效后 vh 回退是否生效、长列表、地图拖拽 |
| P1 | 支持范围内最低 iOS | 安全区、`Intl`、登录日期 |
| P1 | 约 320 CSS px 的小屏 Android | 登录、创建表单、导入确认、成员弹层 |
| P1 | 带 Home Indicator 的 iPhone 横屏 | 户号详情、车位布局、底部条 |

核心场景（每台 P0 都走）：登录 → 楼栋首页空态/列表 → 打开创建弹层 → 打开户号弹层 → 商铺编辑面板 → 统计导出菜单 → 车位底部操作条 → 选一张图 → 导出或打开一份文档。

## 6. 实施顺序

1. 产品确认第 2 节版本基线；未确认则按基础库 3.17.0 实施 vh/dvh 双写，不向下加 polyfill。
2. 改 4.1 高度回退，先基础组件和登录，再弹层，再商铺/统计对齐。
3. 改 4.2 安全区双写。
4. 改 4.3 导航保护，并让登录页接入。
5. 重跑 `pnpm --dir frontend type-check`、相关 Vitest、H5 390×844 触控回归、`pnpm --dir frontend build:mp-weixin`。
6. 微信开发者工具导入后，按第 5 节跑 P0 真机；证据放到 `harness/evidence/`，不含真实账单或个人信息。
7. 合法域名与隐私配置由有后台权限的人核对，结果写回本方案“验收记录”。

一次只做一个可验收切片。不要把无关 UI 重构混进来。

## 7. 验收

通过条件：

- 支持范围内的 P0 三台设备上，登录卡片、楼栋创建弹层、户号弹层、商铺编辑面板高度差目视可接受（底部操作不被遮挡，弹层不会铺满到胶囊下方）。
- 有 Home Indicator 的 iPhone 上，底部主按钮可点，不被手势条挡住。
- 自定义导航标题不与胶囊重叠；胶囊 API 失败时页面仍可滚动、可返回。
- 体验版能完成一次登录、一次列表请求、一次图片上传、一次文件下载。
- 工程检查：type-check、相关单测、微信构建、`git diff --check` 通过。

失败即未完成：任何 P0 设备出现弹层高度为 0、底部按钮不可点、登录请求因合法域名失败、自定义导航把首屏内容顶出可视区。

## 8. 明确不在本方案里做的事

- 不为 H5 的 `@media (min-width: 960px)` 登录分栏单独做小程序适配；小程序宽度达不到该断点。
- 不把 `rpxCalc*` 从 H5 条件编译拿到微信端，除非真机证明大屏 Android 字号不可用。
- 不引入 `miniprogram-automator` 作为本方案前置；有余力再补轨道 B 自动化。
- 不把主包体积优化塞进本方案；体积仍按现有 1.5 MB 门禁独立处理。
