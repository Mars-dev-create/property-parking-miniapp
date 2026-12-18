# Phase 1L-B 楼栋列表、创建、详情与户号网格前端纵向切片任务包与验收

## 基本信息

- 任务编号：PHASE-1L-B
- 任务名称：uni-app 楼栋列表、创建表单、详情、单元切换与结构户号网格
- 需求来源：`FR-BLD-001`、`FR-BLD-002`、`FR-BLD-003`、`FR-ROOM-001`、`AC-BLD-001`、`AC-BLD-004`
- 风险等级：中
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

物业成员在当前服务端小区作用域内可以查看楼栋列表、提交楼栋生成模板、创建成功返回并刷新列表、进入详情切换单元和查看服务端生成的户号结构。所有请求复用现有认证、作用域、幂等和错误处理边界。

## 允许修改

- 楼栋 typed service、纯校验/结构模型、列表/创建/详情页面和页面注册。
- 前端 Vitest、Playwright UI 自动化、截图、编号文档和知识库功能目录。
- 不改变业务规则的少量页面视觉修正。

## 禁止修改

- 不修改 Phase 1L-A 后端接口、数据表、OpenAPI 字段或状态机。
- 不实现编辑、启停、归档、删除保护、户号属性编辑、业主或账单。
- 不把结构户号标记为入住、已缴或欠费；当前接口没有这些事实。
- 不在页面硬编码 Mock、API Base URL、tenant/community UUID 或微信专属 API。

## 验收场景

1. 列表调用 `GET /api/v1/buildings`，展示名称、状态、单元数、户数和版本。
2. 新建表单默认按“填写结构 → 核对创建”两步执行，不进入高级页也能请求服务端预览；单元差异、跳过楼层和特殊楼层通过独立高级配置页按需设置。
3. 写请求沿用统一 request policy 生成 UUID v4 `Idempotency-Key`，提交中禁用按钮。
4. 高级配置支持单元独立默认、0 户用途层和明确房号，返回基础页显示摘要；最终预览优先展开受影响单元和特殊楼层，成功后回到列表。
5. 详情调用 `GET /api/v1/buildings/{building_id}`；1 单元不显示 `4-04` 且 39 户，2 单元显示 `4-04` 且 40 户。
6. loading、empty、error、列表/创建/详情 403 no-permission 均有明确文字状态。
7. 减少单元数后，引用已删除单元的规则保持无效并阻止预览，不得静默改为全部单元。
8. 320px、375px、390px、桌面和横屏无水平溢出；列表和创建页使用分隔行而非多层卡片。
9. H5 与 mp-weixin 均可构建，前端类型检查、Vitest 和专项 Playwright 通过。

## 验收证据

- UI 自动化记录：`harness/evidence/runs/PHASE-1L-B/UI验收记录.md`
- UI 截图目录：`harness/evidence/runs/PHASE-1L-B/ui/`
- 前端专项测试：`frontend/tests/building-model.test.ts`、`frontend/tests/buildings-service.test.ts`
- Playwright：`frontend/e2e/building-slice-evidence.spec.ts`
- 后端真实 API/PostgreSQL 证据沿用 Phase 1L-A：`harness/evidence/runs/PHASE-1L-A/api/API验收记录.md`

## 完成记录

- 实现结果：typed service、楼栋列表、新建表单、创建刷新、详情、单元 Tab 和结构户号网格已完成。
- UI 结果：16 张截图已生成并人工复核；移除 H5 原生按钮伪元素造成的列表卡片外框。
- 自动化结果：type-check 通过；Vitest 15 files / 50 tests；专项 Playwright 5 passed；H5 与 mp-weixin 构建通过。
- Git commit：`f233f3bce45c2c0f0933530d7b9618ef9296c309`。
- 推送结果：未授权推送。
- 未完成项：Phase 1L-C 编辑、启停/归档、删除保护；逐户入住、已缴、欠费和属性维护。
