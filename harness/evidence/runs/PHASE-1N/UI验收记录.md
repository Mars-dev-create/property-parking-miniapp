# Phase 1N 物业费账单与人工缴费 UI 验收记录

> 验收日期：2026-08-11
> 自动化文件：`frontend/e2e/billing-room-evidence.spec.ts`
> 视口：320×720、390×844、844×390

## 验收结果

Playwright 专项自动化 1 项通过：

1. 户号展示已发布账单、应付/已缴/未缴金额、到期日、状态和版本。
2. 人工缴费默认使用当前未缴金额，并明确说明不发起在线支付。
3. 用户通过 H5 真实文件选择器选择 PNG，页面显示原文件名与大小。
4. 上传请求先于缴费请求，携带独立幂等键；缴费请求使用返回的真实 `proof_file_id`。
5. 缴费成功后页面即时更新为“已缴清”，应付、已缴和未缴金额一致。
6. 320px 小屏金额区纵向排列，390px 和 844×390 横屏均无水平溢出。
7. 截图使用虚构 UUID、金额和凭证，不包含真实个人或生产数据。

## 前端请求合同证据

### UI-API-01 查询户号账单

- 请求方法：`GET`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/bills`
- 响应状态码：`200`

### UI-API-02 上传缴费凭证

- 请求方法：`POST multipart/form-data`
- 接口地址：`http://127.0.0.1:8000/api/v1/billing/payment-proofs`
- 响应状态码：`201`
- 断言：请求携带 `Idempotency-Key`，响应返回 `proof_file_id`、MIME、大小和 SHA-256。

### UI-API-03 登记人工缴费

- 请求方法：`POST`
- 接口地址：`http://127.0.0.1:8000/api/v1/bills/66666666-6666-4666-8666-666666666666/actions/record-payment`
- 响应状态码：`201`

```json
{
  "version": 3,
  "amount": "1200.00",
  "method": "cash",
  "paid_at": "<ISO-8601 +08:00>",
  "proof_file_id": "77777777-7777-4777-8777-777777777777"
}
```

## 截图凭证

- [已发布待缴账单](./ui/01-billing-issued-mobile-390.png)
- [选择真实缴费凭证](./ui/02-billing-payment-proof-mobile-390.png)
- [缴费成功并已缴清](./ui/03-billing-paid-success-mobile-390.png)
- [320px 小屏已缴清](./ui/04-billing-paid-small-mobile-320.png)
- [844×390 横屏已缴清](./ui/05-billing-paid-landscape-844x390.png)

## 执行命令与结果

```text
pnpm type-check                                                        PASS
pnpm test                                                              PASS：16 files / 69 tests
pnpm playwright test e2e/billing-room-evidence.spec.ts                 PASS：1 test
pnpm build:h5                                                          PASS
pnpm build:mp-weixin                                                   PASS
```

## 已知边界

- Playwright route adapter 不替代真实 FastAPI + PostgreSQL API 证据；后端结果见 `api/API验收记录.md`。
- 第一阶段只从相册/相机选择 JPG、PNG；后端 PDF 能力保留给后续文件选择入口。
- 微信小程序构建已通过，本轮尚未在微信开发者工具和真机执行 changed-flow smoke。
- 当前为 light theme；未新增 dark theme 范围。
- 构建存在上游 Dart Sass legacy JS API deprecation warning，不影响本轮结果。
