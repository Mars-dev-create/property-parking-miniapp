---
id: wechat-device-compatibility-verification
title: 微信小程序多手机兼容性检查报告
type: verification
status: active
owner: property-parking-team
canonical_for: wechat-device-compatibility-verification
created_at: 2026-09-09
updated_at: 2026-09-09
reviewed_at: 2026-09-09
review_verdict: conclusion-stands-with-corrections
---

# 微信小程序多手机兼容性检查报告

## 1. 结论

当前版本的微信小程序工程级兼容门禁为 `passed`：TypeScript、68 个 Vitest 文件/240 项测试、H5 构建、微信小程序构建均通过，微信开发者工具 2.02.2608060 的 CLI 可以打开构建产物并识别 AppID。

“不同手机微信兼容”整体验收状态为 `not verified`，不能据此宣布 Android/iOS 多机型兼容。原因不是已发现确定性真机崩溃，而是当前没有 Android/iOS 真机运行、微信键盘/安全区、相册/相机、聊天文件、文档打开、Canvas 手势与弱网证据；仓库也没有微信 `miniprogram-automator` 自动化。

发布前有三项优先门禁：确认新 API 域名已配置到微信后台的 request/uploadFile/downloadFile 合法域名；为 `dvh` 等现代 WXSS 提供兼容策略或完成目标机型验证；在真实 iOS/Android 微信上完成核心链路 smoke。

## 2. 本轮实际覆盖

| 检查项 | 状态 | 事实说明 |
|---|---|---|
| TypeScript | passed | `pnpm --dir frontend type-check`，退出 0 |
| 前端单元测试 | passed | `pnpm --dir frontend test`，68 files / 240 tests |
| H5 构建 | passed | 当前 HEAD `pnpm --dir frontend build:h5`，退出 0 |
| 微信小程序构建 | passed | `pnpm --dir frontend build:mp-weixin`，当前 HEAD 主包 1,460,450 bytes |
| H5 触控/排版最小回归 | passed | 390×844、移动触控模式，2/2 tests，7.3 秒 |
| 微信开发者工具 CLI | passed | 2.02.2608060；`open` 与 `auto --trust-project` 成功，识别 AppID |
| 开发者工具模拟器画面/问题面板 | not verified | 当前环境无法采集桌面窗口；CLI 成功不等于页面视觉通过 |
| Android 微信真机 | not verified | 本轮没有设备、远程调试或真机截图/日志 |
| iOS 微信真机 | not verified | 本轮没有设备、远程调试或真机截图/日志 |
| 微信后台合法域名/隐私配置 | not verified | 仓库和 CLI 不提供后台配置证据 |

H5 结果只用于发现基础响应式和触控目标问题，不能替代微信 WXSS、原生组件、XWeb、iOS JavaScriptCore 或真实微信授权行为。

## 3. 兼容性风险

### R1 · 高 · 真机合法域名配置没有证据

- `verified`：当前构建默认 API 为 `https://api.joesix.cloud/api/v1`。
- `verified`：2026-08-12 的历史微信冒烟使用旧域名 `api.billnb666.site`；仓库随后已切换到新域名。
- `verified`：`frontend/src/manifest.json` 设置 `urlCheck: false`，该设置只会让开发者工具放宽检查，不能证明手机微信后台白名单正确。
- 影响：若新域名未分别配置为 request、uploadFile、downloadFile 合法域名，登录后请求、图片/附件上传和导出下载会在真机失败。
- 处置：发布前在微信公众平台核对三类合法域名，并用体验版在 iOS/Android 各执行一次登录、列表请求、图片上传和文件下载。

### R2 · 高 · 现代动态视口单位没有降级

- `verified`：编译产物有 11 个 WXSS 文件包含 `dvh`，其中 `100dvh` 分布于 7 个文件，另有 `84dvh`、`88dvh`。
- `verified`：通用页面、登录页、楼栋空态、楼栋创建弹层、户号快捷弹层和作用域抽屉等核心路径直接以 `dvh` 作为唯一高度值；编译器原样输出，没有补 `vh` 回退。
- `inference`：较旧 iOS WebKit/Android XWeb 若不识别 `dvh`，对应 `min-height`、`height` 或 `max-height` 声明会失效，可能出现弹层过高/过矮、内容滚动区失效或底部按钮被遮挡。
- 处置：若产品只支持明确的新微信/新系统，应形成最低版本基线；否则先声明 `vh`/窗口高度回退，再用 iPhone 刘海屏、Android 小屏和横屏验证。

主要位置：

- `frontend/src/components/base/AppPage.vue:112`
- `frontend/src/components/base/AppScopeSwitcher.vue:296`
- `frontend/src/pages/auth/login/index.vue:377`
- `frontend/src/pages/building/components/BuildingCreateSheet.vue:106`
- `frontend/src/pages/building/components/RoomQuickSheet.vue:464`

### R3 · 中 · 自定义导航栏 API 缺少能力/异常保护

- `verified`：`frontend/src/services/navigation-layout.ts:3` 在微信端直接调用 `uni.getMenuButtonBoundingClientRect()`，随后访问 `menuButton.height`，没有存在性检测或异常回退。
- 影响：极旧基础库、异常宿主返回或特定设备胶囊信息异常时，自定义导航页可能首屏报错或顶部与状态栏重叠。
- 处置：先明确最低基础库；若仍覆盖较旧客户端，对 API 与返回值做保护，并以 `getWindowInfo`/安全默认值形成可测试的导航布局模型。

### R4 · 中 · 生成包依赖未降级的现代 JavaScript 内建对象

- `verified`：生成 JS 仍包含 `globalThis`、`Intl.DateTimeFormat` 和 `Object.fromEntries`，没有看到全量 polyfill。
- `verified`：`globalThis.wx` 位于 Excel/附件选择路径，`requestAnimationFrame` 位于车库地图编辑 Canvas 路径；日期格式化和 `Object.fromEntries` 分布在多个业务页面。
- `inference`：旧 iOS JavaScriptCore 或旧 Android XWeb 缺失相应内建对象时，进入特定页面可能运行时报错；基础库版本本身不能完全代表宿主 JavaScript 引擎能力。
- 处置：建立最低 iOS/Android/微信版本，或用项目级兼容实现替换关键路径的裸调用；至少在最低目标系统真机覆盖导入、统计、户号特征和车库地图编辑。

### R5 · 中 · 安全区处理不一致

- `verified`：车位布局页同时声明 `constant(safe-area-inset-bottom)` 和 `env(...)`；其他通用页面和底部弹层普遍只有 `env(...)`。
- 影响：刘海屏、Home Indicator、沉浸式底部手势区域上的底部操作条/弹层可能出现遮挡或额外空白，尤其是旧 iOS WebView 与横屏。
- 处置：统一安全区 token/组件策略；在带 Home Indicator 的 iPhone 竖屏和横屏、Android 全面屏手势导航上核对底部按钮可点击性。

### R6 · 中 · 文件、图片和文档能力缺少双端证据

- `verified`：Excel/附件使用 `globalThis.wx.chooseMessageFile`，图片使用 `uni.chooseImage`，导出使用 `downloadFile + openDocument`。
- 影响：iOS/Android 的聊天文件入口、相册/相机授权、取消错误文案、临时文件路径、CSV/XLSX 打开器行为存在平台差异；当前单测只验证适配逻辑。
- 处置：双端覆盖取消、拒绝授权、超大文件、中文文件名、无可用打开器、前后台切换后继续上传等场景。

### R7 · 中 · Canvas 地图性能和触控只经过代码/逻辑检查

- `verified`：地图按 `getSystemInfoSync().pixelRatio` 放大画布，并依赖同层 Canvas、`requestAnimationFrame`/16ms timer、双指缩放和多层绘制。
- 影响：高 DPR iPhone、低内存 Android、60/120Hz 屏幕上的内存、首绘、拖拽、双指缩放和触摸坐标可能不同；构建与 Vitest 无法验证帧率和事件行为。
- 处置：至少选择一台高 DPR iPhone 和一台低端 Android，加载接近最大元素量的车库图，记录首绘时间、拖拽/缩放可用性、内存告警与前后台恢复。

### R8 · 低 · 主包预算余量较小

- `verified`：当前 HEAD 主包 1,460,450 bytes，距离项目 1,500,000 bytes 预算约 39.6 KB；仍低于项目门禁，并非当前上传失败。
- 影响：后续少量公共依赖或资源进入主包即可触发构建门禁，影响发布而非手机运行。
- 处置：后续功能继续优先落分包，避免公共入口无意引入大模块。

## 4. 建议真机矩阵

| 优先级 | 设备环境 | 必测目的 | 核心场景 |
|---|---|---|---|
| P0 | 当前主流 iPhone，最新 iOS + 最新微信 | iOS 基线、刘海/安全区、键盘 | 登录、楼栋创建弹层、户号弹层、图片上传、Excel/导出 |
| P0 | 当前主流 Android，最新系统 + 最新微信 | Android/XWeb 基线 | 同上，并验证返回键、文件选择器和文档打开 |
| P0 | 一台低端 Android，仍在支持范围的最低系统/微信 | JS/CSS 下限与性能 | 首屏、长列表、弱网恢复、车库地图拖拽/缩放 |
| P1 | 产品支持范围内的最低 iOS + 最低微信 | `dvh`、`globalThis`、`Intl` 下限 | 登录、通用页面高度、所有底部弹层、统计日期 |
| P1 | 小屏 Android（约 320 CSS px） | 窄屏、键盘顶起、按钮可达 | 登录、创建/编辑表单、导入确认、角色/成员弹层 |
| P1 | 带 Home Indicator 的 iPhone 横屏 | 横屏安全区和固定定位 | 户号详情、车位布局、底部操作条、弹层关闭 |
| P2 | Android 平板/折叠屏 | 大视口与窗口变化 | 分栏/网格、窗口 resize、Canvas 重算 |

每台设备至少记录：手机型号、系统版本、微信版本、实际基础库、网络类型、测试账号角色、场景结果、截图/录屏、控制台错误与请求失败信息。

## 5. 发布判定

- 工程构建与逻辑基线：`passed`。
- H5 单点移动触控回归：`passed`，但不是微信端证据。
- 微信开发者工具导入/自动化入口：`passed`，但模拟器视觉与问题面板 `not verified`。
- Android/iOS 多手机兼容验收：`not verified`。
- 当前建议：不要以“已兼容不同手机微信”作为发布声明；先完成 R1、R2 对应门禁和 P0 真机矩阵。

## 6. 环境限制与未执行项

- 微信官方文档站本轮无法由网页工具读取，API 最低基础库与 WXSS 支持范围未获得在线官方页面复核，事实状态为 `unknown`。
- 当前桌面截图能力不可用，未保存开发者工具模拟器或问题面板截图。
- 未上传体验版、未生成预览二维码、未读取账号凭据、未访问生产数据。
- 检查期间另有任务提交 `15e726c`（商铺首页隐藏作用域入口）；本报告未回退该提交。提交后已在当时 HEAD 重新执行 type-check、68 文件/240 项 Vitest、微信构建和 `git diff --check`，均通过。

## 7. 2026-09-09 复核

对照 `e0b0711` 源码与编号文档复核。大结论仍然成立：工程构建门禁可视为 `passed`，Android/iOS 多手机兼容验收仍是 `not verified`，不能据此发布“各机型显示一致”。后续兼容实施方案见 [`docs/plans/wechat-device-compatibility-plan.md`](../plans/wechat-device-compatibility-plan.md)。

### 7.1 仍然正确

- 没有真机、键盘、安全区、相册/相机、聊天文件、文档打开、Canvas 手势和弱网证据；仓库也没有 `miniprogram-automator`。
- 默认微信构建 API 为 `https://api.joesix.cloud/api/v1`；`urlCheck: false` 只作用于开发者工具。
- 源码中的 `dvh` 仍是唯一高度值，没有 `vh` 回退。
- `getMenuButtonBoundingClientRect()` 没有存在性检测或异常保护。
- 生成路径仍使用 `globalThis`、`Intl.DateTimeFormat`、`Object.fromEntries`。
- 安全区策略不统一：车位布局同时写了 `constant()` 与 `env()`，多数页面只有 `env()`。
- 产品要求见 `01-产品需求文档.md` 第 11.4 节：优先支持最近两个主要基础库；`07-验收标准.md` 第 17 节要求 iOS/Android 真机验证滚动、上传、日期、键盘和安全区。这些要求本报告当时未引用，但不改变“未验证”判定。

### 7.2 需要修正

| 原文 | 复核结果 |
|---|---|
| “11 个 WXSS 文件包含 `dvh`，其中 `100dvh` 分布于 7 个文件” | 这是 `f3df121` 编译产物快照，不是当前源码清单。当前源码有 11 个 Vue 文件使用 `dvh`。含 `100dvh` 的仍是 7 个文件，但另外还有 `82dvh`、`56dvh`、`46dvh`，原文未列。 |
| 68 files / 240 tests、主包 1,460,450 bytes | 同为 `f3df121` 快照。复核未重跑构建；报告后已有 `96ebfae`、`e0b0711`，数字不能当当前 HEAD 证据。 |
| R3 写成“随后访问 `menuButton.height`，没有存在性检测” | 过重。源码有 `height > 0` 判断，CSS 也有 `var(--native-navigation-height, 88rpx)` 回退。真正缺口是：API 不存在或抛错时没有 `try/catch`，也没有 `getWindowInfo()` 默认值。 |
| 登录页列为 `dvh` 风险 | 登录页还是 `navigationStyle: custom`，但没有调用 `getNativeNavigationStyle()`。刘海屏上登录顶栏与胶囊的关系原文没写。 |
| 检查期间只提到 `15e726c` | 报告后还有 `96ebfae`（onboarding 文案）和 `e0b0711`（统计首页隐藏小区切换）。两者不改变兼容结论，但 HEAD 已前移。 |

### 7.3 需要补充的风险

- **R9 · 高 · `vh` / `dvh` 混用**：商铺编辑面板是 `height: 88vh`，楼栋创建/户号弹层是 `84dvh`。新机会出现“同是底部弹层高度不一致”；旧机上只有一边高度失效，差异更大。
- **R10 · 中 · 自定义导航覆盖不完整**：`pages.json` 中 custom 导航页为登录、楼栋首页、新建楼栋、商铺、车位、统计。实际消费胶囊高度的只有楼栋首页、新建楼栋、商铺、车位布局、统计；登录页自定义导航但未对齐胶囊。
- **R11 · 中 · 现代 CSS 在 WXSS 中的表现未测**：业务页大量使用 `inset`、`gap`、`grid`、`rgb(… / α)`；车库地图还有 `clamp()`。这些在 H5 正常，不能证明旧 Android XWeb 布局相同。
- **R12 · 中 · rpx 换算策略只作用于 H5**：`pages.json` 的 `rpxCalcMaxDeviceWidth` 等写在 `#ifdef H5` 内。微信端走默认 rpx，大屏 Android / 折叠屏与 H5 截图不可直接对比。
- **R13 · 中 · 微信隐私弹窗 API 未接**：登录只有页内 checkbox，没有 `wx.requirePrivacyAuthorize` / `onNeedPrivacyAuthorization`。真机首次授权相册、选文件时，系统隐私弹窗与页内勾选可能叠在一起。
- **R14 · 低 · 最低基础库未写成产品基线**：`manifest.json` 的 `libVersion` 是 `3.17.0`，但需求只写“最近两个主要基础库”，没有对应的最低 iOS / Android / 微信版本，也无法据此判断 `dvh` 要不要降级。

### 7.4 复核后的发布判定

与第 5 节相同，并增加一条：不要把本报告的测试数、主包体积或 WXSS 文件数当成当前 HEAD 的实时证据；实施兼容方案前应重跑 `pnpm --dir frontend type-check`、`test`、`build:mp-weixin`。
