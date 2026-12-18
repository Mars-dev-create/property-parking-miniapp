---
id: building-ui-optimization-plan
title: 楼栋 UI 与交互优化执行计划
type: plan
status: active
owner: property-parking-team
canonical_for: building-ui-optimization
created_at: 2026-09-05
updated_at: 2026-09-05
---

# 楼栋 UI 与交互优化执行计划

## 目标与范围
- 目标：优化楼栋列表、楼栋新建/编辑流程，降低物业人员操作门槛，提高查询效率并强化误操作防护。
- 范围内：楼栋列表、楼栋创建、楼栋编辑、楼栋操作菜单、空/加载/错误/无权限状态、相关 H5 验收与截图。
- 后续阶段：详情、网格和户号详情不在本轮实施范围内，须另行确认，不自动扩展。
- 范围外：批量操作、字段扩展、数据库迁移、状态流转变更、客户性质语义重定义。

## 已确认决策
- 新建和编辑均采用四步向导；编辑仅修改楼栋名称，生成规则只读。
- 首要任务是快速找到房号并进入详情；本轮楼栋列表增加楼栋名称搜索，房号搜索放到详情阶段。
- 保持现有生成字段、living_status、billing_status、接口和状态机。
- 删除保留物理删除能力，增加二次确认；文案说明删除楼栋及其结构数据且不可恢复，不虚构关联数量。
- 楼栋操作使用显式“更多”按钮，长按保留为辅助入口。
- 完整覆盖 Loading、Empty、Error、NoPermission、Success 状态。
- 验收目录：harness/evidence/runs/20260905-building-ui-optimization/。

## 阶段
1. 现状基线核对：页面、组件、服务、接口、权限和现有测试。
2. P0 UI/交互实现：列表状态、搜索、菜单、删除确认、四步向导和保存反馈。
3. 测试与验收：Vitest、Playwright、H5 截图、微信构建可验证范围。
4. 文档与知识库同步：验收记录、features catalog、知识库更新。
5. 收尾：检查任务文件、暂存本轮改动并创建最多一个 Conventional Commit；不推送。

## 停止条件与风险
- 若现有接口无法支持删除影响说明或编辑向导保存语义，停止相关扩展并记录接口缺口，不臆造字段。
- 若发现需求文档、OpenAPI、源码和测试存在无法安全消解的冲突，先写入待评审记录并暂停受影响修改。
- 不覆盖当前工作区既有未提交修改：AGENTS.md、docs/plans/1. 配置楼栋流程.md、video_frames/、小程序交互视频/。

## 验收标准
- 列表和向导覆盖默认、加载、空、错误、无权限、保存中、成功、失败状态。
- 新建向导可前进、返回、校验、预览、保存；失败保留草稿。
- 编辑仅修改名称，生成规则只读。
- 搜索、卡片点击、更多菜单、删除确认和取消行为正确。
- 保存和删除均防重复提交，保留现有幂等与版本机制。
- 现有楼栋服务、生成规则、接口和相关测试回归通过。
- H5 目标视口无横向溢出，关键控件满足项目交互基线。
- 验证报告和截图统一保存到指定目录；微信端无法执行时明确标记未验证。

## 验证命令
- `cd frontend; pnpm vitest run tests/buildings-service.test.ts tests/building-model.test.ts tests/building-generation-store.test.ts`
- `cd frontend; pnpm exec playwright test e2e/building-slice-evidence.spec.ts e2e/building-lifecycle-room-evidence.spec.ts`
- `./scripts/verify.sh --quick`
- `git diff --check`
- 交付前按环境执行 `./scripts/verify.sh --full` 与 `./knowledge_base/verify.sh --full`

## 当前实施边界与差异
- 用户已明确批准实施，并再次要求最小化修改；不新增接口、数据库字段、状态或批量操作。
- verified：首页为楼栋选择条和房号网格，不是卡片列表；保留现状，只补搜索与“更多”入口。
- 当前小区的新增统一进入创建向导；不再从楼栋新增表单隐式创建或切换小区。小区管理、切换小区和首次初始化入口不变。
- 编辑向导第二步展示已存规则，第三步展示已存单元与户号数量，不调用创建预览、不生成结构。
- 新建第三步展示服务端汇总、警告和房号抽样；规则变化后旧预览失效。成功反馈后由用户返回列表，定位已保存楼栋，可切回查看全部。
- 报告与截图：[本轮验证记录](../../harness/evidence/runs/20260905-building-ui-optimization/report.md)。H5 测试为模拟 API，不能作为真实数据库或微信实机验收。
- 节点：实现 → 定向回归 → 构建和截图 → 文档收尾；耗时以里程碑管理，不对未知的全仓环境耗时作承诺。
