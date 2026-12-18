# 微信小程序 UI 自动化：20261026T072500Z-mp-ui-room-refresh

- 状态：**passed**
- 开始：2026-10-26T05:18:04.418Z
- 结束：2026-10-26T05:18:26.687Z
- 构建产物：`/Users/imac/Desktop/物业小程序/frontend/dist/build/mp-weixin`
- API：`http://127.0.0.1:8001/api/v1`
- 自动化端口：ws://127.0.0.1:9420

## 会话

- 登录方式：wx-login
- 工作小区：已绑定
- 角色：OWNER
- 权限数：20

## 用例

| 用例 | 状态 | 耗时 | 证据 |
| --- | --- | --- | --- |
| room-people-write 测试户号添加业主与租户并清理（受控写） | passed | 17.2s | `screenshots/01-room-people-created.png` |

## 备注

- room-people-write: 测试户号已添加业主「自动化验收-业主-ot2s8f」和租户「自动化验收-租户-ot2s8f」

## 说明

- 本报告只包含只读烟测，不创建、修改或删除业务数据。
- 登录令牌不写入报告、截图或日志。
- 微信开发者工具自动化需要 GUI 环境；Linux/无头 CI 无法执行本轨。
