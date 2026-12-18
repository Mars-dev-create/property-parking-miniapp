# 微信小程序 UI 自动化：20261026T063500Z-mp-ui-scope

- 状态：**passed**
- 开始：2026-10-26T04:38:08.916Z
- 结束：2026-10-26T04:38:40.149Z
- 构建产物：`/Users/imac/Desktop/物业小程序/frontend/dist/build/mp-weixin`
- API：`http://127.0.0.1:8001/api/v1`
- 自动化端口：ws://127.0.0.1:9420

## 会话

- 登录方式：refresh
- 工作小区：已绑定
- 角色：OWNER
- 权限数：20

## 用例

| 用例 | 状态 | 耗时 | 证据 |
| --- | --- | --- | --- |
| statistics-scope 切换小区后统计筛选与看板重置 | passed | 26.1s | `screenshots/01-statistics-scope-reset.png` |

## 备注

- statistics-scope: 已从「自动化验收一号小区」切换到「自动化验收二号小区-ppvor20 项权限」并清空筛选

## 说明

- 本报告只包含只读烟测，不创建、修改或删除业务数据。
- 登录令牌不写入报告、截图或日志。
- 微信开发者工具自动化需要 GUI 环境；Linux/无头 CI 无法执行本轨。
