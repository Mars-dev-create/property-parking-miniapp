# Phase 1O 户号水电表计、月度读数、计费快照与更正纵向切片任务包与验收

## 基本信息

- 任务编号：PHASE-1O
- 任务名称：户号水/电表计、月度读数、计算发布、更正与换表
- 需求来源：`FR-UTIL-001` 至 `FR-UTIL-003`、`AC-UTL-001` 至 `AC-UTL-006`
- 风险等级：高
- 负责人：Codex

## 业务目标

授权物业成员可以在户号详情中登记当前水表或电表，录入月度读数草稿，冻结单价与金额快照后发布；错误的已发布记录通过更正链保留历史，换表动作保留旧表终止读数、原因和新表初始读数。所有写入继续服从租户/小区/楼栋范围、幂等、乐观锁、审计和 Outbox。

## 允许修改

- Utilities 模型、Alembic migration、领域服务、PostgreSQL repository、FastAPI 路由和 OpenAPI。
- uni-app typed service、户号水电组件、户号详情集成和共享商业视觉 Token。
- pytest API 证据、Playwright 截图、设计系统、编号文档和知识库 catalog。

## 禁止修改

- 不接 IoT 自动抄表、真实在线支付、商铺/车位水电或完整经营统计。
- 不迁移共享测试、预发布或生产数据库。
- 不部署、不推送、不写入真实 AppSecret、数据库密码或生产数据。

## 必须通过的场景

1. 同户号同类型最多一个 active 表计；水表和电表可并存。
2. 月度草稿自动使用上一有效读数，读数倒退提示换表流程。
3. 同户号、费用类型和账期只有一个当前有效版本。
4. 计算冻结用量、单价、金额与舍入口径；发布后不可直接编辑。
5. 更正将原记录转 `corrected`，创建带 `supersedes_id` 的新草稿并可重新发布。
6. 换表原子停用旧表、写换表历史并创建新 active 表。
7. 401/403/404/409/422、跨租户、未分配楼栋、幂等重放、version 冲突、审计与 Outbox 有自动验证。
8. 前端覆盖 loading、empty、issued、form、error、403、read-only，并在 320/375/390/844×390 无水平溢出。

## 验收证据

- API 自动化：`harness/evidence/runs/PHASE-1O/api/API验收记录.md`，共 26 次脱敏请求。
- 数据库迁移：`harness/evidence/runs/PHASE-1O/数据库迁移验收记录.md`。
- UI 自动化：`harness/evidence/runs/PHASE-1O/UI验收记录.md`。
- UI 截图：`harness/evidence/runs/PHASE-1O/ui/`，共 6 张。
- 后端专项：7 tests passed。
- 完整后端：155 tests passed。
- 前端专项：Utilities Playwright 2 tests passed；全量结果以最终验证记录为准。

## 完成记录

- 数据结构：`utility_meters`、`utility_meter_replacements`、`utility_records`。
- API：住宅户号表计/记录查询与写入、计算、发布、作废、更正、换表。
- UI：`RoomUtilitiesSection.vue` 已接入户号详情并使用原型迁移后的 Cobalt/冷灰视觉系统。
- 未完成：商铺/车位表计、水电统一收款、微信开发者工具与真机 changed-flow smoke。
- 外部动作：未部署、未推送、未迁移共享或生产数据库。
