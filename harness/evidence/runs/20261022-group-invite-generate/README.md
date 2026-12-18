# 邀请码生成文案与负责人组生成修复（0.2.19）

## 问题

1. 群组邀请码未生成时，配置弹层按钮仍显示“重新生成”，语义不对。
2. 点击后负责人组返回 404「当前小区中不存在该群组」：`PostgresGroupGateway._group()` 只按 `primary_community_id == 当前小区` 查找，负责人组没有归属小区。

## 修复

- 未生成时按钮为“生成邀请码”，确认弹窗标题/内容/按钮和成功提示同步使用“生成”；已有邀请码时才显示“重新生成”。
- `_group()` 统一使用：当前小区群组 OR（无小区归属且本人是活跃成员），覆盖生成/停用邀请码、改名、删除、移交等管理操作。
- 新增后端集成断言：无小区归属的负责人组可以生成邀请码。

## 验证

- 本地 H5 + 真实本地 API：
  - 未生成时显示“生成邀请码”；
  - 点击并确认后生成 6 位邀请码，按钮变为“重新生成”，并出现“停用”；
  - 截图：`01-generate-before.png`、`02-after-generated.png`。
- `frontend/tests/profile-scope-group-member-v2.test.ts` 覆盖动态文案。
- `backend/tests/test_group_gateway.py::test_owner_group_without_primary_community_is_visible_to_member` 覆盖负责人组生成邀请码。
- 前端 546 用例通过。
