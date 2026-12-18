# 全年账单：标题与账期参数

- 日期：2026-10-05
- 页面：`/pages/building-extra/room-fee/index`（物业费）「一键生成全年账单」。
- 环境：本机微信开发者工具模拟器 + 后端 `.venv` 本地校验。

## 问题

1. 全年入口打开的弹层标题写死成「生成2026年1月账单」，看不出是全年。
2. 点「确认生成」报 `请求参数校验失败 (body: Value error, property fee periods must use the first day of a month)`。

原因是 `submitCreate` 给全年账期填了 `2026-12-31`：后端 `GeneratePropertyBillsRequest` 要求 `billing_period_start` 和 `billing_period_end` **都必须是某月 1 号**，再按首日逐月展开。写月末日期会被拒。

## 改动

- 账期计算抽到 `frontend/src/pages/building-extra/room-fee/period.ts` 的 `propertyFeePeriod()`：单月返回当月首日，全年返回 `1 月 1 号 → 12 月 1 号`；页面不再手拼日期，`monthDate` 一并删除。
- 弹层标题按 `createWholeYear` 分支：全年为「生成2026年全年账单」，单月仍是「生成2026年7月账单」。

## 凭证

- `02-period-schema-check.txt`：用后端自己的校验器跑前端产出的账期（本地执行，不联网、不写库）。修复前的 `2026-12-31` 复现了用户看到的同一句报错；修复后的 `2026-01-01 → 2026-12-01` 通过并展开成 12 期（2026-01-01 → 2026-12-31）；单月仍然 1 期。
- `frontend/tests/room-fee-period.test.ts`：5 条用例守住「任何分支都不产出月末日期」、全年为 1→12 月首日、标题分全年/单月，以及页面不再出现 `-12-31`。

## 未验证

- 模拟器里没能打开这个弹层截图：当前登录会话没有 `property_fee.record` 权限，物业费页直接显示「当前账号无权登记物业费。」（见 `01-fee-page-no-permission.png`），「一键生成全年账单」按钮因此不渲染。标题与请求体的核对改用上面两条离线证据。
- 未对 `api.joesix.cloud` 执行任何写操作；生成全年账单会产生 12 张真实账单，需要授权后再跑。
