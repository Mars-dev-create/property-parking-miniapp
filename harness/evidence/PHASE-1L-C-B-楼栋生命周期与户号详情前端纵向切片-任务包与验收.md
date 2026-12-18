# Phase 1L-C-B 楼栋生命周期与户号详情前端纵向切片任务包与验收

## 基本信息

- 任务编号：PHASE-1L-C-B
- 任务名称：uni-app 楼栋生命周期、真实户号网格与户号详情前端闭环
- 需求来源：`FR-BLD-004`、`FR-ROOM-001`、`FR-ROOM-002`、`AC-BLD-004`、`AC-BLD-005`
- 风险等级：中
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

物业成员可以在楼栋详情中编辑名称，按服务端状态机执行启用、停用、归档、恢复和草稿删除；按单元加载真实 room ID，并进入户号详情维护房号、面积、居住状态、标签、客户性质和客户类型。

## 允许修改

- 现有 Building/Room typed service、纯模型、楼栋页面和必要基础表单组件。
- 户号详情新路由、Vitest、Playwright、双端构建和文档/知识库。

## 禁止修改

- 不修改 Phase 1L-C-A 后端 API Contract。
- 不实现 Person、Vehicle、Billing 或伪造入住、已缴和欠费。
- 不引入大型 UI 框架，不把 Mock 写入业务页面。
- 不推送、不部署、不修改共享环境。

## 验收场景

1. 楼栋名称通过 `PATCH /buildings/{id}` 更新并携带 version。
2. 状态动作只展示状态机允许项；停用、归档和删除要求原因，删除二次确认。
3. 单元切换调用 `GET /units/{id}/rooms`，每个真实 room ID 都可进入详情。
4. 户号详情通过 `GET/PATCH /rooms/{id}` 读取和保存正式属性，面积保持 decimal 字符串。
5. inactive/archived 户号只读；服务端 403 显示无权限状态。
6. 320px、390px 和 844×390 横屏无水平溢出；触控目标不小于 44px。
7. type-check、Vitest、专项 Playwright、H5 和 mp-weixin 构建通过。

## 验收证据

- UI 自动化记录：`harness/evidence/runs/PHASE-1L-C-B/UI验收记录.md`
- UI 截图目录：`harness/evidence/runs/PHASE-1L-C-B/ui/`
- Playwright：`frontend/e2e/building-lifecycle-room-evidence.spec.ts`
- 单元测试：`frontend/tests/building-model.test.ts`、`frontend/tests/buildings-service.test.ts`
- 后端真实 API/PostgreSQL 证据：`harness/evidence/runs/PHASE-1L-C-A/api/API验收记录.md`

## 完成记录

- 实现结果：楼栋名称与生命周期动作、真实单元户号、户号详情及正式属性编辑已完成。
- UI 结果：9 张截图已生成并人工复核；页面采用分隔线、高密度网格和单一绿色 accent，未增加通用卡片容器。
- 自动化结果：type-check 通过；Vitest 15 files / 58 tests；专项 Playwright 3 passed；H5 与 mp-weixin 构建通过。
- Git commit：`4ce2044bdae6eb91bdb3ea1cd8e06b502b475471`。
- 推送结果：未授权推送。
- 下一步：Phase 1M-A Person、电话和户号人员关系。
