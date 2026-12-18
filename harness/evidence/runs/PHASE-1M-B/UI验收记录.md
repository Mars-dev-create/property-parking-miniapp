# Phase 1M-B 户号人员关系 UI 验收记录

> 验收日期：2026-08-11
> 自动化文件：`frontend/e2e/person-room-evidence.spec.ts`
> 视口：320×720、375×812、390×844、768×1024、844×390

## 验收结果

Playwright 专项自动化 3 项全部通过：

1. 默认人员列表只展示姓名、户号角色和脱敏电话，并明确标注“号码默认脱敏”。
2. 新建 Person、绑定已有 Person、显式读取完整资料、编辑 Person、角色调整和解除关系均使用 Phase 1M-A 正式合同。
3. 新主业主提交前显示原子替换说明；服务端返回后旧主业主显示为共同业主，新关系显示为主业主。
4. Person version 冲突显示“资源已被其他操作更新，请刷新后重试”，不会伪造本地成功。
5. 解除关系要求原因和确认框，成功后从有效关系列表移除。
6. loading、empty、500 error、403 no-permission 和 inactive 只读状态均有独立页面反馈。
7. 320、375、390、768 和 844×390 均通过无水平溢出断言。
8. 截图使用固定虚构 UUID、姓名和电话，完整号码仅用于测试显式敏感详情，不属于真实个人数据。

## 前端请求合同证据

以下请求由 Playwright 在本地 H5 环境拦截并断言。后端 FastAPI + PostgreSQL 的真实请求/响应、权限、跨作用域和事务证据见 [Phase 1M-A API 验收记录](../PHASE-1M-A/api/API验收记录.md)。

### UI-API-01 查询脱敏户号人员

- 请求方法：`GET`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/people`
- 响应状态码：`200`
- 响应摘要：返回 active binding、Person version、角色和 `display_number`；`full_number`/`note` 为 `null`。

### UI-API-02 新建 Person 并绑定

- 请求方法：`POST`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/people`
- 响应状态码：`201`

```json
{
  "person": {
    "name": "王小雨",
    "phones": [
      {
        "number": "+8613800001003",
        "phone_type": "mobile",
        "is_primary": true
      }
    ],
    "note": "夜班后联系"
  },
  "relation_type": "co_owner",
  "source": "manual"
}
```

### UI-API-03 显式查询与编辑完整资料

- 查询：`GET /api/v1/persons/66666666-6666-4666-8666-666666666661?include_sensitive=true`，响应 `200`。
- 修改逻辑方法：`PATCH`；uni-app H5 传输方法：`POST`。
- 请求头：`X-HTTP-Method-Override: PATCH`、自动生成 `Idempotency-Key`。
- 首次响应：`409 VERSION_CONFLICT`，页面保留表单并显示刷新提示。
- 再次响应：`200`，列表刷新为服务端姓名/version。

```json
{
  "version": 1,
  "name": "张晓敏（更新）",
  "phones": [
    {
      "number": "+8613800001001",
      "phone_type": "mobile",
      "is_primary": true
    }
  ],
  "note": "测试住户资料，请勿用于真实业务"
}
```

### UI-API-04 原子替换主业主

- 逻辑方法：`PATCH`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/people/77777777-7777-4777-8777-777777777773`
- 响应状态码：`200`

```json
{
  "version": 1,
  "relation_type": "primary_owner"
}
```

### UI-API-05 绑定已有 Person

- 请求方法：`POST`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/people`
- 响应状态码：`201`

```json
{
  "person_id": "66666666-6666-4666-8666-666666666662",
  "relation_type": "contact",
  "source": "manual"
}
```

### UI-API-06 解除人员关系

- 请求方法：`DELETE`
- 接口地址：`http://127.0.0.1:8000/api/v1/rooms/33333333-3333-4333-8333-333333333333/people/77777777-7777-4777-8777-777777777772`
- 响应状态码：`200`

```json
{
  "version": 1,
  "reason": "登记关系已经结束"
}
```

### UI-API-07 状态与权限

- 列表返回 `500 INTERNAL_ERROR` 时显示错误说明和“重新加载”。
- 列表返回 `403 PERMISSION_DENIED` 时显示“无权查看户号人员”。
- room `status=inactive` 时人员列表仍可脱敏读取，但不展示任何写操作。

## 截图凭证

- [默认脱敏列表](./ui/01-people-default-masked-mobile-390.png)
- [新建人员表单](./ui/02-create-person-form-mobile-390.png)
- [创建并绑定成功](./ui/03-create-person-success-mobile-390.png)
- [显式敏感详情](./ui/04-sensitive-person-explicit-mobile-390.png)
- [Person version 冲突](./ui/05-person-edit-version-conflict-mobile-390.png)
- [Person 编辑成功](./ui/05-person-edit-success-mobile-390.png)
- [主业主原子替换](./ui/06-primary-owner-replaced-mobile-390.png)
- [绑定已有 Person](./ui/07-bind-existing-person-mobile-390.png)
- [解除关系成功](./ui/08-unbind-person-success-mobile-390.png)
- [320px 小屏](./ui/09-people-small-mobile-320.png)
- [375px 标准手机](./ui/09b-people-standard-mobile-375.png)
- [844×390 横屏人员区](./ui/10-people-landscape-844x390.png)
- [加载状态](./ui/11-people-loading-mobile-390.png)
- [空数据状态](./ui/12-people-empty-mobile-390.png)
- [错误状态](./ui/13-people-error-mobile-390.png)
- [无权限状态](./ui/14-people-no-permission-mobile-390.png)
- [停用只读状态](./ui/15-people-readonly-mobile-390.png)

## 执行命令与结果

```text
pnpm type-check                                                        PASS
pnpm test                                                              PASS：15 files / 62 tests
pnpm exec playwright test --config=playwright.config.ts person-room-evidence.spec.ts
                                                                       PASS：3 tests
pnpm build:h5                                                          PASS
pnpm build:mp-weixin                                                   PASS
./scripts/verify.sh --quick                                            PASS
```

## 已知边界

- Playwright route adapter 不替代 Phase 1M-A 的真实 PostgreSQL API 验收；两类证据必须一起阅读。
- 后端尚无人员搜索接口，因此“绑定已有”首期只接受完整 Person ID，不提供伪搜索。
- 微信小程序构建已通过；本轮尚未在微信开发者工具和真机执行 changed-flow smoke。
- Vehicle、多资产人员中心和人员图片不在本切片。
- 当前产品视觉基线为 light theme；本切片未新增 dark theme 设计范围。
- 构建存在上游 Dart Sass legacy JS API deprecation warning，不影响本轮结果。
