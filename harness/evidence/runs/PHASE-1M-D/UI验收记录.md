# Phase 1M-D 户号车辆关系 UI 验收记录

> 验收日期：2026-08-11
> 自动化文件：`frontend/e2e/vehicle-room-evidence.spec.ts`
> 视口：320×720、375×812、390×844、768×1024、844×390

## 验收结果

Playwright 专项自动化 3 项全部通过：

1. 默认列表只展示脱敏车牌、车牌颜色、车辆类型、品牌、关系和 Vehicle ID。
2. 新建 Vehicle、绑定已有 Vehicle、显式完整车牌和解除关系均使用 Phase 1M-C 正式合同。
3. 前端车牌规范化将 `粤b·12 345` 提交为 `粤B12345`，品牌空白同步规范化。
4. 重复车牌 409 保留表单并显示服务端稳定错误，不伪造本地成功。
5. 完整车牌只在主动操作区展示，并显示敏感资料警告。
6. 解除关系要求原因和确认框，成功后从有效关系列表移除。
7. loading、empty、500 error、403 no-permission 和 inactive 只读状态均有独立反馈。
8. 320、375、390、768 和 844×390 均通过无水平溢出断言。
9. 截图只使用明显虚构 UUID 和测试车牌，不包含真实个人或车辆数据。

## 前端请求合同证据

以下请求由 Playwright 在本地 H5 环境拦截并断言。后端 FastAPI + PostgreSQL 的真实请求/响应、权限、跨作用域和事务证据见 [Phase 1M-C API 验收记录](../PHASE-1M-C/api/API验收记录.md)。

### UI-API-01 查询脱敏户号车辆

- 请求方法：`GET`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/vehicles`
- 响应状态码：`200`
- 响应摘要：返回 active binding、Vehicle version、关系和 `display_plate_number`；`full_plate_number` 为 `null`。

### UI-API-02 新建 Vehicle 并绑定

- 请求方法：`POST`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/vehicles`
- 响应状态码：`201`

```json
{
  "vehicle": {
    "plate_number": "粤B12345",
    "plate_color": "blue",
    "vehicle_type": "small_car",
    "brand": "比亚迪 海豚"
  },
  "relation_type": "resident",
  "source": "manual"
}
```

### UI-API-03 显式查询完整车牌

- 请求方法：`GET`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/vehicles?include_sensitive=true`
- 响应状态码：`200`
- 页面行为：只把目标 binding 的 `full_plate_number` 放入临时操作区；关闭后清空 active binding。

### UI-API-04 重复车牌冲突

- 请求方法：`POST`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/vehicles`
- 响应状态码：`409 DUPLICATE_RESOURCE`
- 页面提示：`车牌已存在且不能在当前作用域直接复用`。

### UI-API-05 绑定已有 Vehicle

- 请求方法：`POST`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/vehicles`
- 响应状态码：`201`

```json
{
  "vehicle_id": "66666666-6666-4666-8666-666666666663",
  "relation_type": "resident",
  "source": "manual"
}
```

### UI-API-06 解除车辆关系

- 请求方法：`DELETE`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/vehicles/77777777-7777-4777-8777-777777777773`
- 响应状态码：`200`

```json
{
  "version": 1,
  "reason": "车辆已经迁出当前户号"
}
```

### UI-API-07 状态与权限

- 列表返回 `500 INTERNAL_ERROR` 时显示错误说明和“重新加载”。
- 列表返回 `403 PERMISSION_DENIED` 时显示“无权查看户号车辆”。
- room `status=inactive` 时列表仍可脱敏读取，但不展示新建、绑定、完整车牌或解除入口。

## 截图凭证

- [默认脱敏列表](./ui/01-vehicles-default-masked-mobile-390.png)
- [新建车辆表单](./ui/02-create-vehicle-form-mobile-390.png)
- [创建并绑定成功](./ui/03-create-vehicle-success-mobile-390.png)
- [显式完整车牌](./ui/04-sensitive-vehicle-explicit-mobile-390.png)
- [重复车牌冲突](./ui/05-vehicle-duplicate-conflict-mobile-390.png)
- [绑定已有 Vehicle](./ui/06-bind-existing-vehicle-mobile-390.png)
- [解除关系成功](./ui/07-unbind-vehicle-success-mobile-390.png)
- [320px 小屏](./ui/08-vehicles-small-mobile-320.png)
- [375px 标准手机](./ui/09-vehicles-standard-mobile-375.png)
- [844×390 横屏车辆区](./ui/10-vehicles-landscape-844x390.png)
- [加载状态](./ui/11-vehicles-loading-mobile-390.png)
- [空数据状态](./ui/12-vehicles-empty-mobile-390.png)
- [错误状态](./ui/13-vehicles-error-mobile-390.png)
- [无权限状态](./ui/14-vehicles-no-permission-mobile-390.png)
- [停用只读状态](./ui/15-vehicles-readonly-mobile-390.png)

## 执行命令与结果

```text
pnpm type-check                                                        PASS
pnpm test                                                              PASS：15 files / 66 tests
pnpm exec playwright test e2e/vehicle-room-evidence.spec.ts            PASS：3 tests
pnpm exec playwright test e2e/person-room-evidence.spec.ts \
  e2e/building-lifecycle-room-evidence.spec.ts                          PASS：6 tests
pnpm build:h5                                                          PASS
pnpm build:mp-weixin                                                   PASS
./scripts/verify.sh --quick                                            PASS
./scripts/verify.sh --full                                             PASS：Playwright 21 tests；backend 85 passed / 26 skipped
```

## 已知边界

- Playwright route adapter 不替代 Phase 1M-C 的真实 PostgreSQL API 验收；两类证据必须一起阅读。
- 后端尚无车辆搜索接口，因此“绑定已有”首期只接受完整 Vehicle ID。
- 微信小程序构建已通过；本轮尚未在微信开发者工具和真机执行 changed-flow smoke。
- 多资产车辆中心、车位车辆关系、Vehicle 编辑、图片和 Billing 不在本切片。
- 当前产品视觉基线为 light theme；本切片未新增 dark theme 设计范围。
- 构建存在上游 Dart Sass legacy JS API deprecation warning，不影响本轮结果。
