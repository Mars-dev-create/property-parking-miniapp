# 水电费表号可编辑

- 日期：2026-10-04
- 页面：`/pages/building-extra/room-utility/index`（户号水电费）与房间详情页的共享水电区。
- 环境：本机微信开发者工具，项目 `frontend/dist/dev/mp-weixin`（staging 配置）。截图来自仍在运行的模拟器。

## 改动

- 户号水电费页：表计副行（如 `业主表 / 手工表 · 123`）变成可点入口，带「修改表号」胶囊标签，点开「修改水表/电表信息」底部弹层，可改表计类型和表号，保存走 `POST /utility-meters/{id}/actions/set-kind`，带 `version` 乐观锁。
- 房间详情页 / 商户水电页共用的 `RoomUtilitiesSection`：表计卡片新增「修改表号」按钮，与「更换表计」并列，表单同样只改类型和表号。
- 物业自用表不提交表号（后端 `meter_number` 有 `min_length=1`，空串会被拒），页面上也不显示表号输入框。
- 表计类型文案统一为「业主表 / 手工表」「固定水厂表」「物业自用表」，卡片和下拉共用一套。

## 截图

- `01-utility-page-water.png`：16栋 1-01 户号水电费页，副行带「修改表号」标签。
- `02-meter-edit-sheet.png`：点开「修改水表信息」，表号带出 123，说明文案提示「已出账单不变」。
- `03-noop-save-closed.png`：表单未改动时点「保存」直接关闭，不发请求、不报错。
- `04-room-detail-meter-actions.png`：户号详情页水电区，表计卡片出现「修改表号 / 更换表计」两个动作。

## 未验证

- 真实保存只对 `api.joesix.cloud` 的测试房间有写操作风险，按项目规则未执行，因此「保存后表号变化」没有线上凭证；保存分支由 `frontend/tests/room-utility-meter-edit.test.ts` 覆盖。
- 房间详情页组件内部的「修改表号」面板没有在模拟器里点开：miniprogram-automator 读不到自定义组件内部节点（既有「更换表计」同样读不到），只能靠截图与源码测试确认。
- `frontend/scripts/build-mp-weixin-staging.mjs` 的主包体积门禁本来就超限（改动前 1516401 bytes，改动后 1518917 bytes，预算 1500000），这次没有动分包配置。
