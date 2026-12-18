# Phase 1L-B 楼栋前端纵向切片 UI 验收记录

> 初始验收日期：2026-08-10
> Building V2 两步流程更新：2026-08-12
> 自动化文件：`frontend/e2e/building-slice-evidence.spec.ts`
> 视口：320×720、375×667、390×844、844×390、1440×1000

## 验收结果

Playwright 楼栋创建专项共 6 项全部通过，并由楼栋生命周期专项 4 项继续覆盖重生成和只读状态：

1. 楼栋列表覆盖 loading、默认、empty、error 和 403 no-permission。
2. 列表显示 2 栋、5 单元、169 户，楼栋行使用分隔线、状态文字和整行触控，不使用圆角卡片。
3. 普通楼栋不进入高级页也可直接请求服务端最终预览；高级配置作为独立子页面按需进入。
4. 高级页覆盖单元独立默认、0 户用途层和明确房号，返回后显示紧凑摘要。
5. 最终预览优先展开有差异的单元和特殊楼层，普通楼层按需查看房号；提交中按钮锁定，成功后返回列表。
6. 详情显示真实服务端单元与户号结构。
7. 创建和详情的服务端 403 均显示明确无权限状态，不使用假成功或本地角色推断。
8. 320px、375px、390px、桌面和横屏均通过无水平溢出断言。

## 前端请求合同证据

以下请求由 Playwright 在本地 H5 环境拦截，用于验证前端请求地址、请求体和 UI 响应；后端 FastAPI + PostgreSQL 的真实请求/响应证据见 [Phase 1L-A API 验收记录](../PHASE-1L-A/api/API验收记录.md)。

### UI-API-01 查询楼栋列表

- 请求方法：`GET`
- 接口地址：`http://127.0.0.1:8000/api/v1/buildings`
- 响应状态码：`200`
- 响应摘要：`2` 栋、`5` 单元、`169` 户

### UI-API-02 创建楼栋

- 请求方法：`POST`
- 接口地址：`http://127.0.0.1:8000/api/v1/buildings`
- 请求头：`Idempotency-Key` 为 UUID v4，Playwright 已断言格式
- 响应状态码：`201`

```json
{
  "name": "3号楼",
  "unit_count": 2,
  "start_floor": 1,
  "highest_floor": 10,
  "rooms_per_floor": 4,
  "refuge_floors": [],
  "excluded_rooms": [
    { "unit_no": 1, "floor_no": 4, "room_no": 4 }
  ]
}
```

响应摘要：创建 `2` 单元、`79` 户、排除 `1` 户，`status=draft`。

### UI-API-03 查询楼栋详情

- 请求方法：`GET`
- 接口地址：`http://127.0.0.1:8000/api/v1/buildings/11111111-1111-4111-8111-111111111111`
- 响应状态码：`200`
- 响应摘要：1 单元 `39` 户、2 单元 `40` 户，排除项为 `{unit_no:1,floor_no:4,room_no:4}`

### UI-API-04 权限和服务错误

- `GET /api/v1/buildings`：`403 PERMISSION_DENIED`、`503 SERVICE_UNAVAILABLE`
- `POST /api/v1/buildings`：`403 PERMISSION_DENIED`
- `GET /api/v1/buildings/{building_id}`：`403 PERMISSION_DENIED`
- 页面均显示服务端错误文字；未泄漏 token、tenant/community UUID 或真实个人数据。

## 截图凭证

- [列表加载中（桌面）](./ui/00-building-list-loading-desktop-1440.png)
- [列表默认（桌面）](./ui/01-building-list-desktop-1440.png)
- [列表默认（390px）](./ui/02-building-list-mobile-390.png)
- [列表默认（320px）](./ui/03-building-list-small-mobile-320.png)
- [列表默认（375px）](./ui/03a-building-list-standard-mobile-375.png)
- [列表横屏（844×390）](./ui/03b-building-list-landscape-844x390.png)
- [新建表单](./ui/04-building-create-form-mobile-390.png)
- [普通结构直接预览](./ui/04a-building-create-default-preview-mobile-390.png)
- [高级结构最终预览](./ui/05-building-create-preview-mobile-390.png)
- [新建提交中](./ui/05-building-create-submitting-mobile-390.png)
- [创建成功返回列表](./ui/06-building-create-success-list-mobile-390.png)
- [详情 1 单元](./ui/07-building-detail-unit-1-mobile-390.png)
- [详情 2 单元](./ui/08-building-detail-unit-2-mobile-390.png)
- [列表空状态](./ui/09-building-list-empty-mobile-390.png)
- [列表错误状态](./ui/10-building-list-error-mobile-390.png)
- [列表无权限](./ui/11-building-list-no-permission-mobile-390.png)
- [创建无权限](./ui/12-building-create-no-permission-mobile-390.png)
- [详情无权限](./ui/13-building-detail-no-permission-mobile-390.png)

## 执行命令与结果

```text
pnpm type-check                                                    PASS
pnpm test                                                          PASS：26 files / 105 tests
pnpm exec playwright test e2e/building-slice-evidence.spec.ts      PASS：6 tests
pnpm exec playwright test e2e/building-lifecycle-room-evidence.spec.ts PASS：4 tests
pnpm build:h5                                                      PASS
pnpm build:mp-weixin                                               PASS
```

## 已知边界

- Playwright 使用固定虚构 UUID 和拦截响应，不替代 Phase 1L-A 的真实 FastAPI/PostgreSQL API 验收。
- 微信小程序构建已通过；微信开发者工具已打开最新 `dist/build/mp-weixin`，模拟器正常显示登录页且问题计数为 0。真机预览仍需在取得可用测试账号后执行。
- 当前详情接口没有逐户入住、已缴和欠费字段，UI 只显示“结构已生成”。
- 构建存在上游 Dart Sass legacy JS API deprecation warning，不影响本轮构建结果。
