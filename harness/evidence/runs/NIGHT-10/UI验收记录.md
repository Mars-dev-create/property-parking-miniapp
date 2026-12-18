# Night 10 套餐与权益 H5 验收记录

- 验收日期：2026-08-13
- 轨道：真实 H5 + 真实 FastAPI + 本地专用 PostgreSQL
- 用例：`frontend/e2e-real/subscription-entitlements.spec.ts`
- 禁止项：无 `page.route().fulfill()`、无伪造 token、无直接写 localStorage

## 覆盖

1. 专业版负责人真实登录并绑定锦云府，读取 `/plans`、`/subscription/current`、`/entitlements/current`。
2. 当前套餐显示专业版、服务中、剩余天数、可用至和可正常使用；商铺、车位、导出、自定义角色权限均显示可使用。
3. 基础版负责人真实登录并绑定安和家园，专业能力显示未包含。
4. “联系开通”只说明在线支付尚未接入，不出现购买成功。
5. 320、390、844×390、1440 视口无横向溢出。

## 截图

- `ui/01-professional-subscription-mobile-390.png`
- `ui/02-basic-subscription-mobile-390.png`
