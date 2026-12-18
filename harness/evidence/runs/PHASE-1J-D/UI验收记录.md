# Phase 1J-D 邀请码加入前端 UI 验收记录

> 验收日期：2026-08-06
> 自动化文件：`frontend/e2e/invitation-join-evidence.spec.ts`
> 视口：390 × 844，移动端触控模式

## 验收结果

Playwright 自动化通过以下断言：

1. 加入物业页可输入 6 位邀请码，并将小写输入规范化为大写。
2. `POST http://127.0.0.1:8000/api/v1/invites/actions/accept` 请求体只包含邀请码，不提交 tenant/community UUID。
3. 写请求携带 UUID v4 格式 `Idempotency-Key`。
4. 请求进行中按钮带 `disabled=true`，强制触发第二次点击不会产生第二个 HTTP 请求。
5. 服务端返回 409 时，页面保留邀请码并显示结构化错误“邀请码已撤销”。
6. 服务端返回 200 时，前端先使用接受响应中的 tenant/community UUID 更新作用域。
7. 前端从 `GET /api/v1/auth/session/scopes` 匹配相同服务端作用域并补充物业、小区显示名称。
8. 成功后进入楼栋页，并显示服务端小区名称“晨光花园一期”。

## 截图凭证

- [邀请码加入表单](./ui/01-join-invitation-form-mobile.png)
- [撤销邀请码错误可见](./ui/02-join-invitation-revoked-mobile.png)
- [加入成功并显示服务端小区](./ui/03-join-invitation-success-mobile.png)

## 执行命令与结果

```text
pnpm type-check                                      PASS
pnpm test                                            PASS：13 files / 43 tests
pnpm playwright test --config=playwright.config.ts  PASS：4 tests
pnpm build:h5                                        PASS
pnpm build:mp-weixin                                 PASS
./scripts/verify.sh --quick                          PASS
```

## 隐私与安全检查

- HTTP 响应使用固定虚构 UUID、物业/小区名称和 request ID。
- 邀请码 `A1B2C3` 为界面示例值，不连接真实后端或数据库。
- 截图不包含 access token、refresh token、微信 code、真实姓名、手机号、住址或其他个人数据。
- 本阶段未调用真实微信、共享数据库、生产服务或远端部署。
