# 商铺模块与账期选择器整改

- 日期：2026-10-06
- 来源：用户在真机与微信开发者工具上提的第二批反馈（8 条）
- 页面：`/pages/shop/index`、`/pages/building-extra/room-fee/index`、楼栋户号弹层
- H5 视口：390×844

## 八条改动

| # | 反馈 | 处理 |
| --- | --- | --- |
| 1 | 户号弹层标签行的「4分·满意客户」不要展示 | 从弹层标签列表移除客户性质；分类入口那张卡保留 |
| 2 | 商铺模块左上角有时只显示一个小区 | 小区列表改成每次展开都重新拉取，失败保留上次结果，并发只认最后一次 |
| 3 | 新建商铺去掉右上角「取消」 | 删掉文字取消键，只留左上返回箭头与右上关闭 |
| 4 | 新建商铺后顶部四个数据没同步 | 增删改统一走 `refreshShopListAndMetrics()`，列表与 KPI 一起刷 |
| 5 | 筛选键没有图标 | `/static/figma/filter.png` 是一张纯色空白图，改成 CSS 画的三条递减横线 |
| 6 | 商铺详情关闭键要用户号弹层的 X | 换成与 `RoomQuickSheet` 同一个 `/static/figma/close.png`（36rpx） |
| 7 | 物业费金额过长会溢出卡片 | hero 与右侧已缴/未缴都允许换行，金额不再越出深色卡 |
| 8 | 上下年份要能各选各的 | 两个年份面板各自持有年份与箭头，可「上 2024 / 下 2027」 |

## 排查记录

**第 5 条不是图标丢了，是图本身是空的。** 用 Pillow 读 `filter.png`：128×128 全部为
RGB(199~214) 的不透明浅灰像素，没有一个深色像素。等于在白色按钮上贴了一块浅灰方块，
所以看起来「没有图标」。改成三条 `currentColor` 画出来的横线后，按钮激活时会跟着变白。

**第 2 条的根因是缓存，不是接口。** `useCommunityScope` 只在页面 setup 时拉一次小区列表
（`watch(hasActiveScope)` 且要求 `scopes.length === 0`），列表被缓存住；而楼栋页用的
`AppScopeSwitcher` 是每次 `openPanel()` 都重新拉，所以同一个账号在楼栋页看得到两个小区、
在商铺页可能只看到一个。现在商铺页在 `onShow` 和每次展开时都会刷新，并且失败时保留上一次
的成功结果（原来失败会清空，左上角切换入口直接消失）。

**第 8 条原来是真的绑死的。** 旧实现 `panelYears = [draftYear, draftYear + 1]`，两个面板共用
一个年份变量，翻哪边都是一起动，而且上面板被限制在 `maxYear - 1`。现在两个面板各自持有年份，
边界独立按 `[minYear, maxYear]` 收敛；快捷筛选（整年/上半年…）仍会把两个面板重置到区间两端。

## 截图

- `02-community-dropdown-refreshed.png`：展开触发重新拉取后，两个小区都在（接口前两次只返回一个）。
- `03-shop-create-panel.png`：新建面板右上角是 `✕` 图标，不再是「取消」文字。
- `04-shop-summary-after-create.png`：新建一间后总铺位从 1 变 2，KPI 与列表同步。
- `05-shop-filter-icon.png`：筛选键带上画出来的漏斗图标。
- `06-fee-hero-fits.png`：本期费用 ¥1444000.00 换行占满一行，已缴/未缴落到下一行，全部在卡内。
- `07-period-picker-decoupled.png`：上面板 2024 年、下面板 2027 年，各自带左右箭头。
- `08-sheet-tags-without-nature.png`：户号弹层标签行只剩居住状态/标签/客户类型。

## 覆盖用例

- `frontend/e2e/shop-period-polish-evidence.spec.ts`：六条（小区刷新、新建面板、指标同步、
  筛选图标、金额不溢出、年份解耦），含几何断言（图标三条线宽度递减、金额右边界不越卡、
  两个面板年份差 > 1）。
- `frontend/e2e/resident-detail-polish-evidence.spec.ts`：新增「标签行不再展示客户性质」。
- `frontend/tests/period-picker-range.test.ts`：改锁新契约，并显式禁止退回 `draftYear + 1` 强绑定。
