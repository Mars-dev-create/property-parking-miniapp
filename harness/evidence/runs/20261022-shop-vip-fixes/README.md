# 2026-10-22 名称保存、VIP、商铺布局与车位热力着色修复

## 范围

- 我的 → 修改名称：`default_scope` 只提交 `tenant_id` / `community_id`，修复服务端 422。
- 我的 → 查看权益：VIP 页增加 loading/error/empty 状态，套餐目录失败不再清空订阅和权益。
- 商铺：新增楼栋快捷筛选和网格/列表切换，默认两列网格。
- 车位：移除“热力着色”按钮、状态、props 和 Canvas 热力绘制。

## 证据

- `h5/18-vip-fixed.png`：H5 上 VIP 页正常展示套餐、当前权益和价格。
- `h5/19-shop-grid.png`：H5 上商铺页显示楼栋快捷 chips、已加载数量、网格/列表切换和两列网格。
- `h5/20-parking-no-heat.png`：H5 车位页已无“热力着色”按钮，仅保留列表/布局图与状态色。

## 验证

- `pnpm type-check` 通过。
- `pnpm test`：105 文件、529 用例通过。
- `pnpm run build:mp-weixin` 成功，主包 1,449,067 bytes。
- 小程序构建产物已无 `热力着色` / `heat-toggle` / `heatMode`。

## 限制

- 微信开发者工具自动化接口本轮仍反复超时，VIP 页和小程序端交互未能在 DevTools 自动化中复测；H5 同构页面和构建产物已验证，建议在开发者工具/真机再点一次“查看权益”。
