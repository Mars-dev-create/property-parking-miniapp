# VIP 页面移除顶部套餐卡片（2026-10-25）

## 改动

- 删除 `/pages/profile/subscription/index` 顶部的 `vip-hero` 大卡片。
- 删除只服务该卡片的 `statusTone`、`heroSecondaryPrice`、`coreEntitlements` 逻辑和对应样式。
- 保留页面标题、当前权益、可用套餐和底部服务说明入口。
- 顺手修复权益行标题和描述挤在一行的问题，改为上下两行。

## 验证

- 新增 H5 Playwright 用例 `e2e/vip-card-removal.spec.ts`：
  - 断言 `.vip-hero` 不存在。
  - 断言「新人首月免费」「剩余天数」不再出现。
  - 断言「当前权益」「可用套餐」正常渲染。
  - 截图：`ui/01-vip-without-hero-390.png`。
- 前端 unit 556 个通过；小程序构建通过。

## 限制

- 当前开发者工具登录态未恢复，未在小程序模拟器复跑；小程序构建通过，模拟器/真机轨道标记为未验证。
