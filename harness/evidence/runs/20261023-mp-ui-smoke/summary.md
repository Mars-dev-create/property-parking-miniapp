# 微信小程序 UI 自动化：20261023-mp-ui-smoke

- 状态：**passed**
- 开始：2026-10-23T04:26:42.284Z
- 结束：2026-10-23T04:28:44.341Z
- 构建产物：`/Users/imac/Desktop/物业小程序/frontend/dist/build/mp-weixin`
- API：`https://api.youmide.cloud/api/v1`
- 自动化端口：ws://127.0.0.1:9420

## 会话

- 登录方式：refresh
- 工作小区：已绑定
- 角色：OWNER
- 权限数：20

## 用例

| 用例 | 状态 | 耗时 | 证据 |
| --- | --- | --- | --- |
| shell 启动、登录态与首页外壳 | passed | 6.2s | `screenshots/01-building-home.png` |
| tabs 五个 TabBar 路由与基础渲染 | passed | 29.9s | `screenshots/02-tab-building.png`<br>`screenshots/02-tab-shop.png`<br>`screenshots/02-tab-parking.png`<br>`screenshots/02-tab-statistics.png`<br>`screenshots/02-tab-profile.png` |
| subpackages 分包页面加载与缺参错误态 | passed | 47.0s | `screenshots/03-missing-parking-detail.png`<br>`screenshots/03-missing-parking-subjects.png`<br>`screenshots/03-missing-parking-operations.png`<br>`screenshots/03-missing-room-detail.png`<br>`screenshots/03-statistics-parking-subpackage.png` |
| deep-links 真实样本的详情深链 | passed | 33.9s | `screenshots/04-deep-building-detail.png`<br>`screenshots/04-deep-room-detail.png`<br>`screenshots/04-deep-parking-detail.png`<br>`screenshots/04-deep-parking-layout.png`<br>`screenshots/04-deep-shop-fee.png` |

## 备注

- deep-links: 深链验证 5/5

## 说明

- 本报告只包含只读烟测，不创建、修改或删除业务数据。
- 登录令牌不写入报告、截图或日志。
- 微信开发者工具自动化需要 GUI 环境；Linux/无头 CI 无法执行本轨。
