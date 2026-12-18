# Phase 1I-D 创建物业前端 UI 验收记录

> 验收日期：2026-08-06
> 自动化文件：`frontend/e2e/workspace-create-evidence.spec.ts`
> 视口：390 × 844，移动端触控模式

## 验收结果

Playwright 自动化通过以下断言：

1. 创建页可输入物业组织与首个小区名称。
2. 请求体将连续空格和首尾空白规范化为 `晨光 物业`、`晨光花园一期`。
3. `POST http://127.0.0.1:8000/api/v1/tenants` 携带 UUID v4 格式 `Idempotency-Key`。
4. 请求进行中按钮带 `disabled=true`，强制触发第二次点击不会产生第二个 HTTP 请求。
5. 服务端返回 409 时，页面保留表单并显示结构化错误“该账号已经创建过物业工作空间”。
6. 服务端返回 201 时，前端只使用响应中的 tenant/community UUID 更新作用域。
7. 成功后进入楼栋页，并显示提交的小区名称“晨光花园一期”。

## 截图凭证

- [创建物业表单](./ui/01-create-workspace-form-mobile.png)
- [服务端错误可见](./ui/02-create-workspace-api-error-mobile.png)
- [创建成功并进入楼栋页](./ui/03-create-workspace-success-mobile.png)

## 执行命令与结果

```text
pnpm type-check                                      PASS
pnpm test                                            PASS：12 files / 40 tests
pnpm playwright test --config=playwright.config.ts  PASS：3 tests
pnpm build:h5                                        PASS
pnpm build:mp-weixin                                 PASS
./scripts/verify.sh --quick                          PASS
```

## 隐私与安全检查

- HTTP 响应使用固定虚构 UUID 和测试 request ID。
- 截图不包含 access token、refresh token、微信 code、真实姓名、手机号、住址或其他个人数据。
- 本阶段未调用真实微信、共享数据库、生产服务或远端部署。
