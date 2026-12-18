# Phase 1M-D Vehicle 户号车辆关系前端纵向切片任务包与验收

## 基本信息

- 任务编号：PHASE-1M-D
- 任务名称：户号车辆列表、新建/复用、显式完整车牌与关系解除
- 需求来源：`FR-VEH-001`、`AC-VEH-001`、`AC-VEH-002`
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

授权物业成员可以在真实户号详情中查看脱敏车辆关系，新建 Vehicle 或使用已知 Vehicle ID 绑定已有车辆，主动读取完整车牌，并以原因和二次确认解除关系。停用户号保持只读，全部请求沿用 Phase 1M-C OpenAPI，不在页面保存完整车牌。

## 允许修改

- `services/buildings.ts` 中 Vehicle typed contract。
- 户号车辆纯表单模型、独立 `RoomVehiclesSection` 和户号详情接入。
- Vitest、Playwright route adapter、H5/mp-weixin 构建和 UI 截图。

## 禁止修改

- 不修改 Phase 1M-C 后端合同，不增加 Vehicle 搜索、编辑或兼容接口。
- 不实现车位车辆关系、Billing、车辆图片、多资产中心或真实微信能力。
- 不在 Vue 页面硬编码业务 Mock，不把完整车牌写入 Pinia 或持久化存储。
- 不推送、不部署、不修改共享环境。

## 必须通过的场景

1. `GET /rooms/{room_id}/vehicles` 默认只展示 `display_plate_number`、颜色、类型、品牌和关系。
2. 新建车辆与绑定已有车辆分别满足 `vehicle`/`vehicle_id` 二选一合同。
3. 车牌提交前执行 NFKC、去分隔符和大写规范化，与后端规则一致。
4. 只有用户主动点击“完整车牌”时才请求 `include_sensitive=true`，关闭操作区后不再展示完整值。
5. 重复车牌 409、loading、empty、500、403、只读和成功状态均有明确文字反馈。
6. 解除关系要求 2–500 字原因和二次确认，提交 binding version，成功后从有效列表移除。
7. 320px、375px、390px、768px 和 844×390 横屏无水平溢出，触控目标不小于 44px。
8. type-check、Vitest、专项 Playwright、H5 和 mp-weixin 构建通过。

## 验收证据

- UI 自动化记录：`harness/evidence/runs/PHASE-1M-D/UI验收记录.md`。
- UI 截图目录：`harness/evidence/runs/PHASE-1M-D/ui/`，共 15 张。
- Playwright：`frontend/e2e/vehicle-room-evidence.spec.ts`，3 项通过。
- 单元测试：`frontend/tests/building-model.test.ts`、`frontend/tests/buildings-service.test.ts`，前端全量 66 项通过。
- 后端真实 API/PostgreSQL 证据：`harness/evidence/runs/PHASE-1M-C/api/API验收记录.md`。

## 完成记录

- 实现结果：户号车辆脱敏列表、新建/复用、显式完整车牌和带原因解绑已形成前端闭环。
- UI 结果：使用高密度分隔行、单一绿色 accent 和同页单操作区，没有新增卡片容器或大型 UI 依赖。
- 自动化结果：type-check 通过；Vitest 15 files / 66 tests；整仓 Playwright 21 passed；后端 85 passed / 26 skipped；H5 与 mp-weixin 构建、OpenAPI 和知识库 full verification 通过。
- 功能 Git commit：`c2d230382e74667ada926c16ba864818f995958b`。
- 推送结果：未授权推送。
- 下一步：Phase 1N-A 物业费账单生成与发布；Vehicle 多资产中心、车位关系、搜索和图片继续按后续切片实施。
