# Phase 1M-A Person 手机号保护与户号人员关系后端纵向切片任务包与验收

## 基本信息

- 任务编号：PHASE-1M-A
- 任务名称：Person 主数据、受保护电话、户号人员关系和主业主原子替换
- 需求来源：`FR-OWNER-001`、`FR-OWNER-002`、`AC-OWN-001`、`AC-OWN-002`、`AC-OWN-003`
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

授权物业成员可以在当前租户/小区作用域内为真实户号原子创建或绑定 Person，维护多个受保护联系电话，并在不产生双主业主的前提下替换主业主。低权限默认只能看到脱敏电话，关系解除和角色替换保留历史。

## 允许修改

- Person、PersonPhone、RoomPersonBinding SQLAlchemy 模型和线性 Alembic revision。
- Person 数据保护、Repository、FastAPI people/persons 路由、OpenAPI。
- 楼栋草稿人员依赖删除保护、pytest、API/数据库证据、编号文档和知识库 catalog。

## 禁止修改

- 不实现 Vehicle、Billing、人员图片或前端页面。
- 不保留 owners 旧接口兼容层，不把手机号设为 Person 唯一标识。
- 不把完整手机号、备注、密钥或认证凭据写入审计、Outbox、幂等记录和验收文件。
- 不推送、不部署、不修改共享环境。

## 必须通过的场景

- 同一户号支持主业主、共同业主、租户和联系人多关系。
- 新主业主原子替换旧主业主，数据库始终最多一个 active 主业主。
- 不同 Person 可共用规范化手机号；同一 Person 当前电话不能重复且只有一个主电话。
- 默认列表/详情脱敏；`building.write` 显式请求可读完整电话和备注；只读角色 403。
- Person 与关系写入支持 UUID 幂等键、version 冲突、审计和 Outbox。
- 跨租户/小区统一 404；关系停用保留历史；存在人员历史的楼栋草稿禁止物理删除。
- migration upgrade/downgrade/upgrade、Alembic check、Ruff、pytest 和 OpenAPI 一致性通过。

## 验收证据

- API 自动化记录：`harness/evidence/runs/PHASE-1M-A/api/API验收记录.md`，共 23 次脱敏请求。
- 数据库迁移记录：`harness/evidence/runs/PHASE-1M-A/数据库迁移验收记录.md`。
- 目标测试：`backend/tests/test_people_security.py`、`test_people_schema.py`、`test_people_api.py`。
- 全量 PostgreSQL 回归：103 passed。
- OpenAPI：`openapi/openapi.json` 与 FastAPI application 一致。

## 完成记录

- 实现结果：Person、受保护多电话、户号人员关系、主业主替换、脱敏权限和删除保护后端闭环已完成。
- Git commit：`9b83ea6853af0701c2be0aae53bbbaf1cf3ced6b`。
- 推送结果：未授权推送。
- 下一步：Phase 1M-B Person/户号人员关系前端纵向切片。
