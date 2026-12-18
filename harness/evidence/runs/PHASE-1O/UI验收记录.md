# Phase 1O 户号水电 UI 验收记录

> 验收日期：2026-08-12
> 自动化文件：`frontend/e2e/utilities-room-evidence.spec.ts`
> 视口：320×720、375×812、390×844、844×390

## 验收结果

Playwright 专项自动化 2 项通过：

1. 户号详情可在水表和电表之间切换，不依赖颜色理解当前类型。
2. 已登记水表展示表号、安装信息和已发布月度记录，金额来自接口返回的真实字段映射。
3. 已发布记录展示“更正”动作；电表无数据时显示空态和“登记表计”。
4. 登记表单在 390、320 和 844×390 下均无水平溢出。
5. 表计与记录接口返回 403 时，组件显示“无权查看水电数据”且不暴露写入口。
6. 截图使用虚构 UUID、表号、读数和金额，不包含真实个人、凭据或生产数据。

## 请求合同

- `GET /api/v1/rooms/{room_id}/utility-meters`
- `GET /api/v1/rooms/{room_id}/utility-records`
- 页面操作合同另由 `frontend/tests/utilities-service.test.ts` 验证创建、更新和动作路径。

## 截图凭证

- [已发布水费记录](./ui/01-utilities-water-issued-mobile-390.png)
- [电表空态](./ui/02-utilities-electricity-empty-mobile-390.png)
- [登记电表表单](./ui/03-utilities-meter-form-mobile-390.png)
- [320px 小屏表单](./ui/04-utilities-meter-form-small-mobile-320.png)
- [844×390 横屏表单](./ui/05-utilities-meter-form-landscape-844x390.png)
- [375px 无权限状态](./ui/06-utilities-no-permission-mobile-375.png)

## 执行结果

```text
pnpm playwright test e2e/utilities-room-evidence.spec.ts    PASS：2 tests
```

## 已知边界

- Playwright route adapter 不替代真实 FastAPI + PostgreSQL API 证据；后端结果见 `api/API验收记录.md`。
- 当前只覆盖户号水电；商铺、车位和水电缴费不在 Phase 1O。
- H5 与 mp-weixin 构建由最终仓库验证统一记录。
- 微信开发者工具和真机 changed-flow smoke 尚未执行。
