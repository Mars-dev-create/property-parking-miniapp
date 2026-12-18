# Night 13 商铺台账 UI 验收记录

## 设计基线

- 产品类型：物业运营 B2B 台账，不是营销页。
- 设计拨盘：变化 4、动效 2–3、密度 7–8。
- 视觉事实源：项目 Cobalt/冷灰 Design System 与 `frontend/src/styles/tokens.scss`。
- 筛选属于按需高级能力；清除条件后自动折叠，默认首屏优先展示商铺事实。

## 真实交互

- 使用 development 白名单身份经 `/auth/wechat/login` 获取真实 Session，不注入 token 或 localStorage。
- 页面使用真实 `/shops`、`/buildings` API 和 PostgreSQL 数据，无 request interception 或 Mock 响应。
- 编辑面板使用有界高度和内部滚动；手机端可到达备注、保存和全部生命周期操作。
- 异步操作提供 loading/disabled，错误在面板内就地显示，状态同时使用文字而非只靠颜色。

## 多视口证据

| 视口 | 文件 | 结果 |
|---|---|---|
| 320×740 | `ui/01-shops-small-mobile-320.png` | 无横向溢出；双主操作纵向排列；5 条台账可连续阅读 |
| 390×844 | `ui/02-shops-mobile-390.png` | 无横向溢出；筛选默认折叠；列表事实与状态清晰 |
| 844×390 | `ui/03-shops-landscape-844x390.png` | 无横向溢出；横屏字号与间距未异常放大 |
| 1440×900 | `ui/04-shops-desktop-1440.png` | 约 880px 工作区居中；台账为连续分隔行而非营销卡片网格 |

## 人工复核

- 无渐变、玻璃拟态、发光、绿色普通主操作或嵌套卡片堆叠。
- 触控控件使用项目 44px 下限；按钮文字不换行，主次操作对比明确。
- “数据口径”明确说明主体关系和欠费未接入，不展示假业主或假欠费。
- reduced-motion 媒体查询保留；本页无装饰性持续动画。
- 首轮真实检查发现编辑面板不可滚到保存按钮，已修为确定高度与 `scroll-view` 剩余高度；修复后真实专项 2/2。
