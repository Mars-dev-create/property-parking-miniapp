# Phase 1M-B Person 户号人员关系前端纵向切片任务包与验收

## 基本信息

- 任务编号：PHASE-1M-B
- 任务名称：户号人员列表、创建/绑定、完整资料编辑、主业主替换与关系解除
- 需求来源：`FR-OWNER-001`、`FR-OWNER-002`、`AC-OWN-001`、`AC-OWN-002`、`AC-OWN-003`
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

授权物业成员可以在真实户号详情中查看脱敏人员关系，新建 Person 或使用已知 Person ID 绑定已有人员，显式读取并编辑完整敏感资料，调整户号角色、原子替换主业主，并以原因和二次确认解除关系。停用户号保持只读，所有接口结构沿用 Phase 1M-A OpenAPI。

## 允许修改

- `services/buildings.ts` 中 Phase 1M-A Person/people typed contract。
- 户号人员纯表单模型、`RoomPeopleSection` 和户号详情接入。
- Vitest、Playwright route adapter、H5/mp-weixin 构建、UI 截图和编号文档。

## 禁止修改

- 不修改 Phase 1M-A 后端 API Contract，不增加 owners 兼容接口。
- 不实现 Vehicle、Billing、人员图片、人员模糊搜索或居民自助端。
- 不在 Vue 页面硬编码业务 Mock，不引入大型 UI 框架。
- 不自动读取完整手机号和备注，不把敏感资料持久化到 store。
- 不推送、不部署、不修改共享环境。

## 必须通过的场景

1. `GET /rooms/{room_id}/people` 默认只展示姓名、角色和 `display_number`。
2. 新建人员与绑定已有人员分别满足 `person`/`person_id` 二选一合同。
3. 只有用户主动点击“完整资料”时才请求 `include_sensitive=true`；编辑使用 Person version。
4. 设置新主业主前显示原子替换说明，提交 PATCH 后刷新整个关系列表。
5. 解除关系要求 2–500 字原因和二次确认，调用 DELETE 后不在当前有效列表展示。
6. loading、empty、error、403、只读、成功和 version 409 均有明确文字反馈。
7. 320px、375px、390px、768px 和 844×390 横屏无水平溢出，触控目标不小于 44px。
8. type-check、Vitest、专项 Playwright、H5 和 mp-weixin 构建通过。

## 验收证据

- UI 自动化记录：`harness/evidence/runs/PHASE-1M-B/UI验收记录.md`。
- UI 截图目录：`harness/evidence/runs/PHASE-1M-B/ui/`，共 17 张。
- Playwright：`frontend/e2e/person-room-evidence.spec.ts`，3 项通过。
- 单元测试：`frontend/tests/building-model.test.ts`、`frontend/tests/buildings-service.test.ts`，前端全量 62 项通过。
- 后端真实 API/PostgreSQL 证据：`harness/evidence/runs/PHASE-1M-A/api/API验收记录.md`。

## 完成记录

- 实现结果：户号人员列表、新建/绑定、完整资料显式读取与编辑、角色调整、主业主替换和解除关系已形成前端闭环。
- UI 结果：采用同页第二业务分区、高密度分隔行和单一绿色 accent，没有新增卡片容器或装饰动画。
- 自动化结果：type-check 通过；Vitest 15 files / 62 tests；专项 Playwright 3 passed；H5 与 mp-weixin 构建通过。
- 功能 Git commit：`75830d7ca17cde03c26826985fccb874331cb763`。
- 推送结果：未授权推送。
- 下一步：Phase 1M-C 租户级 Vehicle 主数据与户号车辆绑定。
