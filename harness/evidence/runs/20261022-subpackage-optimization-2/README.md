# 分包优化二期与负责人组修复（2026-10-22）

## 分包结果

| 指标 | 0.2.13 | 0.2.14 | 变化 |
| --- | ---: | ---: | ---: |
| 主包 | 1,146,636 B | 1,027,306 B | -119,330 B |
| 相对 0.2.12 主包 | 1,445,175 B | 1,027,306 B | -417,869 B（-28.9%） |
| 1.5 MB 预算余量 | 353,364 B | 472,694 B | +119,330 B |

本轮继续下沉：

- `ShopBillingSection`、`ShopSubjectsSection`、`useShopSubjectPage` → `pages/shop-extra`。
- `ParkingSubjectsSection`、`ParkingQuickSheet`、`ParkingSubjectSummary`、`subject-marks` → `pages/parking-extra/components`。
- 删除 `src/static/figma` 下 22 个未引用资源，只保留被页面使用的 `close.png`。

## 负责人组与成员修复

根因：负责人组的 `groups.primary_community_id` 为空，群组概览和成员查询都只按当前小区过滤，导致负责人组永远不在结果里。

后端改动：

- 群组概览在“当前小区群组”之外，加入本人所在的无小区归属群组。
- 成员列表、成员统计、邀请码统计、成员页群组筛选使用同一范围条件。
- `ManagedGroupData.community_id` 允许 `null`，OpenAPI 与前端 Contract 同步。

前端改动：

- 负责人组管理入口在列表里找不到时，按群组名称直接查询一次，不再只刷新第一页。

本地 API 验证（演示租户，已脱敏）：

```text
GET /api/v1/groups?page_size=20
total 1, count 2
宏景物业全域团队  is_owner_group=true  community_id=null
锦云府运营团队     is_owner_group=false community_id=aadefc01-...

GET /api/v1/members?group_id=<负责人组>&page_size=50
count 2
总经理（专业版） 总经理 active
文瑞            负责人 active

GET /api/v1/members/metadata
total_members 9
```

修复前同一负责人组筛选返回 0 人，群组概览也查不到该组。

## 验证

| 验证 | 结果 |
| --- | --- |
| `pnpm type-check` | 通过 |
| `pnpm test` | 105 个文件 / 530 个用例通过 |
| 后端群组/成员/健康检查定向测试 | 25 passed / 10 skipped |
| `pnpm build:mp-weixin` | 通过，主包 1,027,306 B |
| `pnpm build:h5` | 通过 |
| 本地 API 真实请求 | 负责人组与成员返回正确 |
