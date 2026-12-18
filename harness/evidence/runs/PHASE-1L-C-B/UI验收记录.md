# Phase 1L-C-B 楼栋生命周期与户号详情 UI 验收记录

> 验收日期：2026-08-11
> 自动化文件：`frontend/e2e/building-lifecycle-room-evidence.spec.ts`
> 视口：320×720、390×844、844×390

## 验收结果

Playwright 专项自动化 3 项全部通过：

1. 楼栋草稿显示编辑名称、启用和删除草稿；启用后显示停用和归档。
2. 名称编辑和启用动作使用 version，确认框关闭后页面重新读取最新楼栋与真实户号。
3. 单元户号来自 `GET /units/{unit_id}/rooms`，点击真实 room ID 进入户号详情。
4. 户号房号、面积和标签保存成功；请求同时携带居住状态、客户性质和客户类型。
5. 服务端 403 显示明确无权限状态；inactive 户号显示只读说明且不展示保存按钮。
6. 320px 小屏和 844×390 横屏通过无水平溢出断言。
7. 截图前等待 Toast 和确认遮罩结束，避免 transient feedback 污染视觉凭证。

## 前端请求合同证据

以下请求由 Playwright 在本地 H5 环境拦截，验证前端请求地址、请求体和响应状态。后端 FastAPI + PostgreSQL 的真实请求/响应见 [Phase 1L-C-A API 验收记录](../PHASE-1L-C-A/api/API验收记录.md)。

### UI-API-01 编辑楼栋名称

- 逻辑方法：`PATCH`
- uni-app H5 传输方法：`POST`
- 接口地址：`http://127.0.0.1:8000/api/v1/buildings/11111111-1111-4111-8111-111111111111`
- 请求头：`X-HTTP-Method-Override: PATCH`、自动生成 `Idempotency-Key`
- 响应状态码：`200`

```json
{
  "name": "迎宾主楼",
  "version": 1
}
```

### UI-API-02 启用楼栋

- 请求方法：`POST`
- 接口地址：`http://127.0.0.1:8000/api/v1/buildings/11111111-1111-4111-8111-111111111111/actions/activate`
- 响应状态码：`200`

```json
{
  "version": 2
}
```

### UI-API-03 读取单元真实户号

- 请求方法：`GET`
- 接口地址：`http://127.0.0.1:8000/api/v1/units/22222222-2222-4222-8222-222222222222/rooms`
- 响应状态码：`200`
- 响应摘要：返回真实 `room_id`、`display_name=2-01`、`status` 和 `version`。

### UI-API-04 修改户号正式属性

- 逻辑方法：`PATCH`
- uni-app H5 传输方法：`POST`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333`
- 请求头：`X-HTTP-Method-Override: PATCH`、自动生成 `Idempotency-Key`
- 响应状态码：`200`

```json
{
  "version": 2,
  "room_no": "01A",
  "area_sqm": "98.50",
  "living_status": "unknown",
  "owner_tags": ["重点关注"],
  "customer_nature": "unknown",
  "customer_type": "unknown"
}
```

### UI-API-05 权限和只读状态

- `GET /api/v1/rooms/{room_id}` 返回 `403 PERMISSION_DENIED` 时页面显示“无权查看户号详情”。
- room `status=inactive` 时页面显示“当前户号只读”，所有表单禁用且不显示保存按钮。

## 截图凭证

- [楼栋草稿详情](./ui/01-building-detail-draft-mobile-390.png)
- [楼栋名称已更新](./ui/02-building-name-updated-mobile-390.png)
- [楼栋启用后动作](./ui/03-building-active-actions-mobile-390.png)
- [户号详情默认状态](./ui/04-room-detail-default-mobile-390.png)
- [户号详情保存完成](./ui/05-room-detail-saved-mobile-390.png)
- [户号详情 320px](./ui/06-room-detail-small-mobile-320.png)
- [户号详情横屏](./ui/07-room-detail-landscape-844x390.png)
- [户号详情无权限](./ui/08-room-detail-no-permission-mobile-390.png)
- [户号详情停用只读](./ui/09-room-detail-readonly-mobile-390.png)

## 执行命令与结果

```text
pnpm type-check                                                        PASS
pnpm test                                                              PASS：15 files / 58 tests
pnpm evidence:ui -- building-lifecycle-room-evidence.spec.ts           PASS：3 tests
pnpm build:h5                                                          PASS
pnpm build:mp-weixin                                                   PASS
```

## 已知边界

- Playwright 使用固定虚构 UUID 和网络 adapter，不替代 Phase 1L-C-A 的真实 FastAPI/PostgreSQL 验收。
- 微信小程序构建已通过；本轮尚未在微信开发者工具和真机执行视觉 smoke。
- Person 与 Billing 尚未实现，页面不展示业主关系、已缴或欠费聚合。
- 构建存在上游 Dart Sass legacy JS API deprecation warning，不影响本轮构建结果。
