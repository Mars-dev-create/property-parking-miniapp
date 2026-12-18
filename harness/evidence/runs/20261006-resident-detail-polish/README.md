# 户号详情与弹层体验整改

- 日期：2026-10-06
- 来源：用户在真机与微信开发者工具上提的 6 条反馈
- 页面：`/pages/building/index`、`/pages/building-extra/room-resident/index`、`/pages/building-extra/room-fee/index`、`/pages/building-extra/room-utility/index`
- H5 视口：390×844 与 320×568

## 六条改动

| # | 反馈 | 处理 |
| --- | --- | --- |
| 1 | 楼栋页筛选后不该显示避难层 | `buildingFloorRows` 增加 `includeRefugeRows` 选项，筛选态传 `false` |
| 2 | 入住时间 / 居住人数 字体与布局不合理 | 两处都用卡片统一的 `.field-label`，控件统一 `border-box; height: 88rpx` |
| 3 | 自定义标签看不到、删不掉 | 预设之外的标签渲染成带 × 的胶囊；顺带按契约 10 个上限做前置拦截 |
| 4 | 「住户与居住详情」标题位置不合理 | 标题栏改 `content-box`，并把重复的安全区让位去掉 |
| 5 | 物业费 / 水电费返回键样式不统一 | 抽 `PageBackButton`，三处共用 |
| 6 | 弹层标签超过 3 个只显示 `+N`、点不开 | `+N` 可点展开，展开态横向滑动，收起钉在右侧 |

## 排查记录

**第 4 条不是「位置差一点」，是标题被挤出了条带。** 量出来的标题栏高度是 49.9px，
而它同时设了 `height: 96rpx`（49.92px）和 `padding-top: var(--native-navigation-top)`（真机 48px）。
说明标题栏是 `box-sizing: border-box`，48px 安全区把 96rpx 里的内容区吃成 2px，
标题只能溢出到条带外面；页面本身还加了同一份安全区，于是标题又被整体顶低一截。
改成 `content-box` 并去掉页面那份之后，标题栏高 97.9px，标题中心 72.95px，返回键中心 70px。

**第 6 条的 `+N` 只统计没显示出来的那些。** `hiddenTagCount = 去重后总数 - 3`，
折叠态渲染 3 个标签 + `+N`，展开态把全部标签放进 `scroll-view scroll-x`。
截图 09 里总数是 8（居住状态 1 + 自定义标签 5 + 客户类型 1 + 客户性质 1），所以显示 `+5`。

**顺手修掉一个挡路的缺陷。** 验证第 1 条时发现筛选面板的操作行被底部 Tab 压住：
面板 `z-index: 40` 低于 Tab，Playwright 报「`uni-tabbar-bottom` subtree intercepts pointer events」，
截图 `02-filter-sheet-actions-above-tabbar.png` 里「确定筛选」只剩一条边。
同一模块的户号弹层用的是 `z-index: 1000`，筛选面板跟着改成 1000。

## 契约缺口（未改，已登记）

「入住时间」与「居住人数」两个输入**填了不落库**。住户页收集 `moveInDate` 与 `residentCount`，
但 `updateRoom` 载荷里没有它们，后端户更新结构与 `openapi/openapi.json` 也没有对应字段。
本轮只按要求修版式，没有擅自新增契约字段，缺口登记在 `待评审文档.md` 的 `REVIEW-20261006-001`。

## 截图

- `01-floor-grid-with-refuge.png`：未筛选时，4 层作为避难层占位行保留。
- `02-filter-sheet-actions-above-tabbar.png`：筛选面板操作行已高于底部 Tab。
- `03-floor-grid-filtered-no-refuge.png`：筛选客户类型 A 后，网格仍有命中户号，但避难层占位行消失。
- `04-living-status-fields.png`：入住时间与居住人数标签同款、控件等高；下方能看到自定义标签胶囊。
- `05-customer-tags-existing.png` / `06-customer-tags-added.png`：自定义标签可见、可删、可新增。
- `07-resident-header.png`：标题居中在奶油色条带里，返回键同一水平线。
- `08-fee-header.png` / `09-utility-header.png`：物业费与水电费都用同一个 `‹` 返回键。
- `10-sheet-tags-collapsed.png`：折叠态 3 个标签 + `+5`。
- `11-sheet-tags-expanded.png`：展开态横向滑动，标签完整显示，「收起」钉在右侧不动。

## 覆盖用例

- `frontend/e2e/resident-detail-polish-evidence.spec.ts`：六条各一条用例，含几何断言
  （标题居中在条带内且与返回键同线、返回键触控区 ≥44px、两个控件等高、
  标签可用宽度、`+N` 计数、展开后确有可横向滚动的元素、收起不在滚动容器内）。
- `frontend/tests/building-model.test.ts`：`buildingFloorRows` 带 `includeRefugeRows: false` 不插占位行。
- `frontend/tests/shop-wechat-button-stacking.test.ts`：返回键抽组件后仍不是微信原生 button。
