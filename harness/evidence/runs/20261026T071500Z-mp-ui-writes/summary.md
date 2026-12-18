# 微信小程序 UI 自动化：20261026T071500Z-mp-ui-writes

- 状态：**passed**
- 开始：2026-10-26T05:08:51.646Z
- 结束：2026-10-26T05:10:03.858Z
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
| garage-write 新建车库回显、改名与删除闭环（受控写） | passed | 32.1s | `screenshots/01-garage-create-selected.png`<br>`screenshots/01-garage-edited.png`<br>`screenshots/01-garage-deleted.png` |
| building-write 新建楼栋、编辑名称与删除闭环（受控写） | passed | 18.3s | `screenshots/02-building-created.png`<br>`screenshots/02-building-edited.png`<br>`screenshots/02-building-deleted.png` |
| room-people-write 测试户号添加业主与租户并清理（受控写） | passed | 16.6s | `screenshots/03-room-people-created.png` |

## 备注

- garage-write: 已创建、改名并删除测试车库：自动化验收-r1v6-改
- building-write: 已创建、改名并删除测试楼栋：自动化验收-楼栋-osrmkh-改
- room-people-write: 测试户号已添加业主「自动化验收-业主-oss0ol」和租户「自动化验收-租户-oss0ol」

## 说明

- 本报告只包含只读烟测，不创建、修改或删除业务数据。
- 登录令牌不写入报告、截图或日志。
- 微信开发者工具自动化需要 GUI 环境；Linux/无头 CI 无法执行本轨。
