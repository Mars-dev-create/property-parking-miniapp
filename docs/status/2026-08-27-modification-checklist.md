---
id: modification-checklist-2026-08-27
title: 2026-08-27 工作区修改清单
type: status
status: active
owner: codex
canonical_for: property-parking-miniapp-working-tree-modifications-2026-08-27
created_at: 2026-08-27
updated_at: 2026-08-27
---

# 工作区修改清单

## 快照与范围

- 仓库：`property-parking-miniapp`
- 历史基线：`main` / `HEAD` `3a4f376f2a608b19e72dc8f2e7ebdeda8588216a`
- 本轮统计 UI 基线：`main` / `HEAD` `ff4def8`（本轮开始前工作区干净）
- 上游：`origin/main`（Gitee）
- 本轮提交分支：`codex/statistics-ui-cleanup-20260827`
- 工作区差异：历史前端、后端、部署、文档和测试改动已拆成逻辑提交；本轮新增统计页模板/脚本/CSS 与相关 E2E 断言，原始截图证据位于被忽略的 `docs/evidence/`，不计入提交文件。
- 远端一致性（本轮开始前）：已执行 `git fetch origin main`、`git ls-remote origin refs/heads/main` 和 `git rev-list --left-right --count HEAD...origin/main`；`HEAD` 与 `origin/main` 均为 `ff4def8`，分叉计数为 `0 0`。
- 推送结果：本轮统计 UI 代码、测试和文档提交已普通 push 到 `origin/codex/statistics-ui-cleanup-20260827`；推送后本地与远端分叉计数为 `0 0`。

## 本轮统计模块继续优化（2026-08-27）

### 已确认展示范围

- 删除“待办与关注”整卡、 “资产与待收”整卡、“资产使用”整卡、“资产趋势”整卡和“到期欠费明细”整卡（含标题、金额、空态提示及“查看分类”）。
- “物业费缴费情况”仅保留标题、住宅户号环形图和右侧状态图例；删除进度条、状态明细行及“收起 0 项”。
- 保留概览卡、居住特征、费用趋势和导出任务；保留筛选、下钻、导出及后台刷新/异常处理逻辑，不改后端接口。
- 删除后的布局依赖卡片移除后的自然收拢，未引入新的大范围布局重构。

### 本轮截图证据

本轮按用户确认的验收边界只修改代码，不执行微信开发者工具、真机或界面截图验证，因此不生成新的“修改后”截图。以下既有截图仅作为删除范围的需求基线，不能证明本轮修改后的视觉结果：

| 类型 | 证据路径 | 用途 |
| --- | --- | --- |
| 修改前截图 | `docs/evidence/2026-08-27-statistics-ui/before/` 下 7 张用户红框截图 | 对照本轮删除卡片、百分比/辅助说明及导出元数据范围。 |
| 代码级断言 | `frontend/e2e/room-features-evidence.spec.ts`、`frontend/e2e-real/statistics-dashboard.spec.ts` | 校验已删除节点数量为 0，以及保留的概览、缴费环形图、费用趋势和居住特征仍存在。 |
| 修改后视觉截图 | 未生成 | 按本轮验收要求，状态为 `not verified`。 |

## 截图证据

截图原件保存在被忽略的 `docs/evidence/2026-08-27-statistics-ui/`，避免把大体积原始证据和本地运行产物提交到 Git。以下路径可在当前工作区直接打开；提交内容仅保留本清单中的路径、命令和结论。

### 修改前需求基线

以下 7 张截图来自用户提供的统计页红框标注，用于确认删除范围：

| 截图 | 证据内容 |
| --- | --- |
| `docs/evidence/2026-08-27-statistics-ui/before/codex-clipboard-7956b1ff-4467-424b-931a-e7a11df23b58.png` | 顶部标题/描述、当前小区信息、概览卡片状态与辅助说明。 |
| `docs/evidence/2026-08-27-statistics-ui/before/codex-clipboard-89ca3cb9-d347-4a7b-84d6-1372b567e3c8.png` | 待办与关注、物业费缴费情况说明。 |
| `docs/evidence/2026-08-27-statistics-ui/before/codex-clipboard-a9031086-f038-4fd9-910c-4f5808b564b9.png` | 缴费状态百分比、明细定义和资产与待收说明。 |
| `docs/evidence/2026-08-27-statistics-ui/before/codex-clipboard-46696f97-78f1-4e6a-8f0c-de80ef44cbe0.png` | 资产与待收辅助文案、资产使用分子/分母和状态分布。 |
| `docs/evidence/2026-08-27-statistics-ui/before/codex-clipboard-249b8078-9d20-4780-8042-485dc0712ae3.png` | 资产趋势说明、有效快照提示、趋势定义和欠费说明。 |
| `docs/evidence/2026-08-27-statistics-ui/before/codex-clipboard-6d38efb2-ecf4-4d1c-9f66-31c524a6c25a.png` | 居住特征说明和辅助统计文字。 |
| `docs/evidence/2026-08-27-statistics-ui/before/codex-clipboard-956f4c5d-e16c-48d2-b35e-c7a9b8181924.png` | 导出任务说明、范围摘要、文件元数据和状态信息。 |

### 修改后验证截图

使用本地 H5 预览数据，通过 Playwright 操作“进入功能预览 → 统计”生成。生成时使用了移动端 `390×844` 与桌面端 `1440×900` 视口；原始证据目录已加入 `.gitignore`，避免误提交截图缓存。

```powershell
cd frontend
pnpm exec node --input-type=module -e "import { chromium } from '@playwright/test'; /* 进入预览、打开统计页并分别截图 */"
```

| 截图 | 验证结论 |
| --- | --- |
| `docs/evidence/2026-08-27-statistics-ui/statistics-mobile-after.png` | 移动端保留核心数值、图表、筛选/导出操作；红框辅助说明、百分比、分子/分母和任务元数据已移除。 |
| `docs/evidence/2026-08-27-statistics-ui/statistics-desktop-after.png` | 桌面端卡片结构和原位置保留，导出任务区仍保留刷新、新建导出和空态/任务状态区域。 |

修改后截图 SHA-256：

- `statistics-mobile-after.png`: `19D7D18E2214CB94CFD0888D0ED8BD6ABA91B6268B065D1023452C519D3500F5`
- `statistics-desktop-after.png`: `11FBE5BE815871593D6D38ACB989B53B096FA11B191C1AAED5E52D86385B6B66`

截图证据状态：`passed`（页面渲染和截图生成成功）；微信开发者工具、真机和真实后端数据视觉验证不在本次截图生成范围内，状态为 `not verified`。

说明：本节截图对应上一轮统计页视觉基线；本轮继续删除统计卡片和缴费明细后未重新生成截图，当前轮次的视觉验收状态以“本轮截图证据”小节记录为准（`not verified`）。

## 提交记录

本轮未改写历史；基于 `ff4def8` 创建任务分支并按逻辑范围拆分提交，随后已普通 push 到远端任务分支：

| 提交 | 范围 |
| --- | --- |
| `5dbcf96` | 前端预览数据、路由保护、楼栋/商铺/车位/统计页面及相关测试。 |
| `10fabb7` | 后端商铺状态冲突映射、开发 CORS、时区依赖及后端回归测试。 |
| `d8b725e` | self-hosted Nginx 域名、证书路径、CSP 和部署说明。 |
| `eb358bd` | 微信开发者工具 staging 构建脚本及产物配置校验。 |
| `6455f91` | 本地缓存、构建缓存和原始证据目录的 `.gitignore` 规则。 |
| `1f325c7` | README、前端技术架构、前端环境示例和初版修改清单。 |
| `150b8d6` | 对齐 development preview 统计数据、趋势、居住特征和只读下钻断言。 |
| `c170984` | `fix(frontend): simplify statistics dashboard sections`，移除确认删除的统计卡片与缴费明细。 |
| `cb5afc8` | `test(frontend): align statistics dashboard assertions`，同步预览与真实统计 E2E 断言。 |
| `da183fb` | `docs: record statistics dashboard simplification`，补充本轮范围、证据与验证状态。 |
| 本次文档收尾 | 修正提交状态、验证结果、截图证据和远端同步说明。 |

清单收尾时任务分支与 `origin/codex/statistics-ui-cleanup-20260827` 分叉计数为 `0 0`；`origin/main` 保持 `ff4def8`，未直接推送或改写主分支。

## 修改主题摘要

### 1. 预览模式与环境开关

- 新增 `frontend/src/preview/demo-data.ts`，提供确定性的楼栋、商铺、车位和统计仪表盘演示数据，支持商铺筛选；预览数据不分页、不写入真实服务端。
- 前端新增 `VITE_H5_PREVIEW_ENABLED` 类型和配置。development 默认允许预览，staging 只有显式设置为 `true` 才允许，production 强制关闭。
- 路由守卫、受保护页面恢复逻辑和登录页统一使用预览开关；未认证的预览会跳过真实会话恢复，但仍要求用户主动进入预览。
- 楼栋、车位、商铺、统计页面接入只读预览数据，显示预览提示，拦截创建、编辑、启用、详情/钻取等真实数据操作。
- 车位和商铺 Store 新增 `setPreview`，用于加载演示列表并清除分页/错误状态。

### 1.1 微信开发者工具联调构建

- `frontend/package.json` 新增 `build:mp-weixin:staging`，避免沿用本地 H5 `.env` 的 `VITE_WECHAT_LOGIN_ENABLED=false`。
- `frontend/scripts/build-mp-weixin-staging.mjs` 固定 staging、HTTPS API 和 `VITE_WECHAT_LOGIN_ENABLED=true`，构建后校验产物配置。

### 2. 商铺启用 409 业务冲突

- `frontend/src/pages/shop/model.ts` 新增 `shopActivationBlockReason()`，在经营状态待核验、主体关系缺失、空置仍有关联主体或所属楼栋未启用时生成可执行提示。
- `frontend/src/pages/shop/index.vue` 在启用前执行预检，禁用不满足条件的启用按钮，并保留运行时拦截；同时改善提交异常保护、输入错误 Toast、防重复提交和测试定位标识。
- `backend/app/api/v1/shops.py` 将已知 `ShopStateConflictError` 映射为中文 HTTP 409，保留 `STATE_CONFLICT` 语义并附带稳定的 `details.reason`。

### 3. 小程序表单输入与开发联调

- `AppFormField` 和商铺模型将小程序端非字符串输入统一转换为安全字符串，避免 `trim()` 等运行时异常。
- 微信真实联调构建文档改为显式使用 staging、HTTPS API、真实微信登录开关，并关闭 H5 开发登录/预览。
- 认证 E2E 用例更新为当前“退出登录”文案和 `profile-logout` 测试标识。

### 4. 开发环境与依赖

- 后端 development 默认 CORS 增加 `5173`、`4175` 端口，示例环境文件同步更新。
- 后端新增 `tzdata>=2026.3` 依赖，`backend/uv.lock` 同步锁定版本和哈希。

### 5. 部署域名与安全配置文档

- self-hosted Nginx API/H5 配置从旧域名切换到 `api.joesix.cloud` / `h5.joesix.cloud`，同步证书路径、H5 CSP 的 API `connect-src` 和安全响应配置。
- README、前端技术架构和 self-hosted 部署说明同步预览策略、PowerShell 构建方式和 mp-weixin 产物检查项。

## 文件级清单

### 文档、配置与部署

| 状态 | 文件 | 修改内容 |
| --- | --- | --- |
| M | `04-前端技术架构.md` | 更新 development/staging/production 预览策略及路由守卫说明。 |
| M | `README.md` | 更新预览边界、staging 微信小程序构建参数、PowerShell 命令和产物校验说明。 |
| M | `backend/.env.example` | development CORS 示例增加 5173、4175。 |
| M | `frontend/.env.example` | 增加 `VITE_H5_PREVIEW_ENABLED` 占位配置。 |
| M | `frontend/package.json` | 增加微信开发者工具 staging 联调构建命令。 |
| A | `docs/status/2026-08-27-modification-checklist.md` | 记录工作区差异、截图证据、验证命令和风险边界。 |
| M | `deploy/self-hosted/README.md` | 增加显式 staging/真实微信登录构建步骤及预览开关说明。 |
| M | `deploy/self-hosted/nginx-api.conf` | API server_name、证书路径切换到 `api.joesix.cloud`。 |
| M | `deploy/self-hosted/nginx-h5.conf` | H5 server_name、证书路径和 CSP API 来源切换到 `h5.joesix.cloud` / `api.joesix.cloud`。 |
| M | `.gitignore` | 增加本地缓存、构建缓存和原始截图证据目录忽略规则。 |

### 后端

| 状态 | 文件 | 修改内容 |
| --- | --- | --- |
| M | `backend/app/api/v1/shops.py` | 新增商铺状态冲突到中文 409 + `details.reason` 的映射。 |
| M | `backend/app/main.py` | development 默认 CORS 增加 5173、4175。 |
| M | `backend/pyproject.toml` | 新增 `tzdata>=2026.3`。 |
| M | `backend/uv.lock` | 锁定新增 `tzdata` 包及哈希。 |
| M | `backend/tests/test_health.py` | 增加 4175 development H5 Origin 的 CORS 回归测试。 |
| A | `backend/tests/test_shop_error_mapping.py` | 新增商铺状态冲突错误码、中文提示和 reason 字段测试。 |

### 前端基础设施与状态

| 状态 | 文件 | 修改内容 |
| --- | --- | --- |
| M | `frontend/src/config/env.ts` | 解析环境后计算 `previewEnabled`：development 默认、staging 显式、production 禁止。 |
| M | `frontend/src/env.d.ts` | 声明 `VITE_H5_PREVIEW_ENABLED`。 |
| M | `frontend/src/router/access.ts` | 路由访问判断加入 `previewEnabled`，防止 staging/production 未授权预览放行。 |
| M | `frontend/src/composables/useProtectedPage.ts` | 未认证预览跳过会话恢复，并将预览开关传给路由守卫。 |
| M | `frontend/src/components/base/AppFormField.vue` | 兼容小程序 `detail.value` 缺失或非字符串输入。 |
| M | `frontend/src/stores/parking.ts` | 新增 `setPreview`，加载只读车位演示列表。 |
| M | `frontend/src/stores/shops.ts` | 新增 `setPreview`，加载只读商铺演示列表。 |
| A | `frontend/src/preview/demo-data.ts` | 新增楼栋、商铺、车位、统计演示数据及筛选/预览判定函数。 |
| M | `frontend/package.json` | 增加微信开发者工具 staging 联调构建命令。 |
| A | `frontend/scripts/build-mp-weixin-staging.mjs` | 固定真实微信登录构建配置并校验生成产物。 |

### 前端页面与业务模型

| 状态 | 文件 | 修改内容 |
| --- | --- | --- |
| M | `frontend/src/pages/auth/login/index.vue` | 使用统一预览开关控制“进入功能预览”入口和提示文案。 |
| M | `frontend/src/pages/building/index.vue` | 接入楼栋演示数据；预览中禁用小区/楼栋真实加载和写操作，增加只读提示。 |
| M | `frontend/src/pages/parking/index.vue` | 接入车位演示数据；预览中禁用创建、详情、预览、写入和布局加载。 |
| M | `frontend/src/pages/shop/index.vue` | 接入商铺/楼栋演示数据；预览中禁用写操作；增加表单保护、启用预检和可执行提示。 |
| M | `frontend/src/pages/shop/model.ts` | 规范化商铺表单输入；新增启用前置条件检查函数。 |
| M | `frontend/src/pages/statistics/index.vue` | 使用统计演示仪表盘；预览中停止导出轮询和钻取，显示只读提示；本轮移除确认删除的统计卡片与缴费明细。 |

### 测试与联调

| 状态 | 文件 | 修改内容 |
| --- | --- | --- |
| M | `frontend/e2e-real/auth-core.spec.ts` | 更新退出登录文案和 `profile-logout` 选择器。 |
| M | `frontend/e2e/room-features-evidence.spec.ts` | 对齐统计页删除范围，移除已删除卡片的截图/断言并保留核心图表与居住特征断言。 |
| M | `frontend/e2e-real/statistics-dashboard.spec.ts` | 对齐概览卡测试标识，增加已删除区块不存在及缴费环形图保留断言。 |
| M | `frontend/tests/route-access.test.ts` | 增加 staging 预览启用/禁用及 production 强制禁止用例。 |
| M | `frontend/tests/shop-model.test.ts` | 增加非字符串输入归一化和商铺启用冲突提示测试。 |
| A | `frontend/tests/preview-mode.test.ts` | 新增预览判定、楼栋/商铺/车位演示数据及统计数据测试。 |

## 合并冲突热点与处理建议

1. 优先处理 `frontend/src/pages/shop/index.vue`、`frontend/src/pages/building/index.vue`、`frontend/src/pages/parking/index.vue`、`frontend/src/pages/statistics/index.vue`：这些文件同时包含页面现有业务逻辑和预览分支，合并时保留目标分支的最新业务代码，再逐段移植 `previewMode`、演示数据加载、只读拦截和提示组件。
2. `frontend/src/pages/shop/model.ts` 与 `backend/app/api/v1/shops.py` 必须保持规则对应：前端只做可预见冲突预检，后端仍是最终状态机权威；不要删除服务端 409 校验。
3. `frontend/src/config/env.ts`、`frontend/src/router/access.ts`、`frontend/src/composables/useProtectedPage.ts` 需要一起合并，避免只合入页面而遗漏 staging 预览权限边界。
4. `backend/pyproject.toml` 与 `backend/uv.lock` 要成对处理；若锁文件冲突，按最终 `pyproject.toml` 重新生成并检查依赖哈希。
5. `deploy/self-hosted/nginx-*.conf` 的域名、证书路径和 CSP 必须成套变更；不要把真实 `.env`、AppSecret 或服务器凭据加入提交。
6. `frontend/src/preview/demo-data.ts`、新增测试文件和本清单均已纳入本轮提交范围；后续合并时仍需按功能边界成组移植。

## 已执行验证

| 命令/证据 | 结果 |
| --- | --- |
| `git diff --check`、`git diff --cached --check` | `passed` |
| `cd backend; uv run pytest tests/test_shop_error_mapping.py tests/test_health.py` | `28 passed` |
| `cd frontend; VITE_APP_ENV=development VITE_H5_DEV_LOGIN_ENABLED=false pnpm test` | `59 passed`、`216 passed` |
| `cd frontend; pnpm type-check` | `passed` |
| `cd frontend; pnpm run build:mp-weixin:staging` | `passed`；产物为 staging、HTTPS API，`wechatLoginEnabled:true` |
| `cd frontend; pnpm exec playwright test e2e/room-features-evidence.spec.ts --config=playwright.config.ts` | `1 passed`；生成统计证据截图 |
| 移动端/桌面端截图 SHA-256 | 与本清单记录一致，状态 `passed` |

真实微信开发者工具登录、微信平台回调和真机交互未在本轮执行，状态为 `not verified`；未改动后端接口契约，已 push 到任务分支，未触碰远端 `main`。

### 本轮统计 UI 代码验证

| 命令/证据 | 结果 |
| --- | --- |
| `cd frontend; pnpm type-check` | `passed`（`vue-tsc --noEmit`）。 |
| `cd frontend; pnpm test` | 首次运行受当前 shell 的 H5 开发登录环境变量影响，`wechat-capability` 1 项失败；该结果不作为本轮代码失败结论。 |
| `cd frontend; $env:VITE_H5_DEV_LOGIN_ENABLED='false'; pnpm test` | `passed`，59 个测试文件、216 项测试通过。 |
| `cd frontend; pnpm build:h5` | `passed`；模板与 SCSS 编译完成，仅有既有 Dart Sass legacy JS API 弃用提示。 |
| `git diff --check` | `passed`。 |
| 微信开发者工具、真机、界面截图和 Playwright UI 验收 | 按用户要求未执行，状态 `not verified`。 |
