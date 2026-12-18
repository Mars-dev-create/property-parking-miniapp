# 覆盖审计与缺参缺陷修复（2026-10-23）

## 本轮发现

### 已修复

1. 商铺费 `/pages/shop-extra/fee/index` 缺少 `shop_id` 时永久停在加载态。
2. 商铺水电 `/pages/shop-extra/utility/index` 缺少 `shop_id` 时永久停在加载态。
3. 业主信息 `/pages/building-extra/room-owner/index` 缺少 `room_id` 时永久停在加载态。
4. 租户信息 `/pages/building-extra/room-tenant/index` 缺少 `room_id` 时永久停在加载态。
5. 住户与居住详情 `/pages/building-extra/room-resident/index` 缺少 `room_id` 时永久停在加载态。
6. 户号物业费 `/pages/building-extra/room-fee/index` 缺少 `room_id` 时永久停在加载态。
7. 户号水电 `/pages/building-extra/room-utility/index` 缺少 `room_id` 时永久停在加载态。

统一改为：缺参时结束 loading，并显示「缺少商铺编号 / 缺少户号编号」错误态。

新增回归用例 `missing-params`，逐个验证 7 个页面都进入错误态而不是加载态。

### 仍存在的产品/覆盖缺口

- 车位费批量预检工作台 `ParkingBillingWorkbench.vue` 没有页面引用，当前无法从 UI 进入；FR-PRK-007 的批量预检/原子发布入口仍缺。
- 统计详情、欠费明细、趋势分析在当前账号返回无权限，未验证内容；需要具备 `statistics.read` 的测试账号。
- 车位快捷面板、预留/新建账单/登记缴费/作废、地图编辑页未覆盖。
- 商铺业主/租户页、图片档案、批量新增、催缴、账单生成/缴费/作废未覆盖。
- 统计筛选原生 picker、导出实际提交、房间分组深链未覆盖。
- 我的：设置保存、消息已读、成员编辑、角色新建/编辑、群组创建/邀请码生成、导入预检/确认未覆盖。
- 低权限账号的 403/无权限矩阵、VIP 锁定分支、网络失败、409/422、会话过期未覆盖。
- 真机安全区、键盘、日期选择、长列表未覆盖。

## 运行与结果

```bash
cd frontend
MP_UI_PORT=9433 pnpm test:mp-ui:reuse
```

- 用例：31 个
- 结果：27 通过、4 跳过、0 失败
- 跳过：`statistics-scope`（仅一个小区）、`garage-write`、`building-write`、`room-people-write`（未开启写模式）

## Allure 报告

已从本次 `summary.json` 生成 Allure：

```text
allure-results/     # 31 个 test，44 个截图 attachment
allure-report/      # 静态 HTML
```

- 结果统计：27 passed / 4 skipped / 0 failed。
- 每个用例有「执行用例」「证据截图」两个 step。
- 查看：`allure open allure-report`，或
  `python3 -m http.server 4180 --directory allure-report` 后访问 `http://127.0.0.1:4180/`。
- 生成物已在 `.gitignore` 中忽略。

## 验证

- `pnpm type-check`：通过。
- `./scripts/verify.sh --quick`：退出码 0。
- 证据截图在 `screenshots/`。
