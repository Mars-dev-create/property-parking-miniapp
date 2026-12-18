# 小程序 UI 自动化扩展用例（2026-10-23）

## 运行

```bash
cd frontend
MP_UI_PORT=9430 pnpm test:mp-ui:reuse
```

- 环境：macOS + 微信开发者工具 GUI
- 构建产物：`frontend/dist/build/mp-weixin`
- API：`https://api.youmide.cloud/api/v1`
- 用例：13 个（11 通过、2 跳过）

## 结果

| 用例 | 结果 | 说明 |
| --- | --- | --- |
| `shell` | 通过 | 登录恢复与首页外壳 |
| `tabs` | 通过 | 五个 Tab |
| `subpackages` | 通过 | 分包与缺参错误态 |
| `deep-links` | 通过 | 5/5 深链 |
| `shop-filter` | 通过 | 独立商铺筛选 3→3；空结果「楼栋1」保留外壳 |
| `invite-code` | 通过 | 负责人组已生成 → 「重新生成」 |
| `member-filter` | 通过 | 群组筛选在搜索与 onShow 后保持 |
| `statistics-scope` | 跳过 | 当前账号只有一个可用小区 |
| `room-fee` | 通过 | 全年预览 ¥100×12=¥1200；0 与 0.001 被拦截 |
| `refresh` | 通过 | 下拉刷新与 onShow 后保留楼栋筛选 |
| `permissions-vip` | 通过 | 17 行权限状态完整；账号已有车位写权限，无 VIP 锁定入口 |
| `form-validation` | 通过 | 车库名称必填拦截 |
| `garage-write` | 跳过 | 未设置 `MP_UI_WRITE=1`，未执行受控写 |

## 新增覆盖

1. 商铺楼栋快捷筛选同页停留、chip 高亮、空结果保留工具栏和筛选状态条。
2. 邀请码状态与按钮文案一致（生成 / 重新生成 / 停用）。
3. 成员页带群组筛选进入，搜索和 onShow 返回后筛选不丢失。
4. 统计切小区重置（当前账号只有一个小区，待有第二小区时执行）。
5. 户号物业费全年预览、空值、零值、三位小数格式校验。
6. 商铺下拉刷新与返回后的 onShow 刷新。
7. 权限清单状态标签与 VIP 只读锁定入口。
8. 车库名称必填校验。
9. 受控写：新建车库回显、改名、删除（默认关闭）。

## 未执行/限制

- `garage-write` 需要专用测试小区和写操作授权，默认不执行。
- `statistics-scope` 需要至少两个可用小区。
- `permissions-vip` 的 VIP 锁定分支需要无对应权益的账号；当前账号有车位写权限。
- 服务端 409 冲突和重复提交需要可回滚测试租户，未放入默认只读集。

## 实现说明

- 新增 `test-id` 输入标识：`AppFormField` 支持 `testId`，户号费用金额/单价/减免已标注。
- 自定义组件按钮需要先取组件内的 `.app-button` 再点击，`tapTestId` 已封装。
- 所有默认用例只读；证据截图见 `screenshots/`。
