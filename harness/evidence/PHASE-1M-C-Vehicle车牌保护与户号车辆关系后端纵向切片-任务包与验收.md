# Phase 1M-C Vehicle 车牌保护与户号车辆关系后端纵向切片任务包与验收

## 基本信息

- 任务编号：PHASE-1M-C
- 任务名称：租户级 Vehicle、受保护车牌与户号车辆关系
- 需求来源：`FR-VEH-001`、`AC-VEH-001`、`AC-VEH-002`、`AC-BLD-005`
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

授权物业成员可以在当前租户/小区作用域内为真实户号创建或复用 Vehicle。车牌规范化后使用租户级 HMAC 唯一索引和认证密文保存；默认接口只展示脱敏车牌，解绑仅停用关系并保留历史。

## 允许修改

- Vehicle、RoomVehicleBinding SQLAlchemy 模型和线性 Alembic revision。
- Vehicle 数据保护、Repository、FastAPI room-vehicles 路由、OpenAPI。
- 楼栋草稿车辆依赖删除保护、pytest、API/数据库证据、编号文档和知识库 catalog。

## 禁止修改

- 不实现车位台账、`parking_vehicle_bindings`、Billing、支付、车辆图片或前端页面。
- 不增加 Vehicle 搜索/编辑兼容接口，不把页面 Mock 或真实车牌写入后端。
- 不把完整车牌、密钥或认证凭据写入审计、Outbox、幂等记录和验收文件。
- 不推送、不部署、不修改共享环境。

## 必须通过的场景

- Unicode NFKC、空白/常见分隔符移除和拉丁字母大写后，同租户车牌哈希唯一。
- 同小区可按规范化车牌复用 Vehicle 到多个户号；同户重复 active 绑定稳定返回 409。
- 相同车牌但元数据冲突、跨作用域已存在车牌和跨租户 Vehicle ID 不泄漏车辆详情。
- 默认列表只返回 `display_plate_number`；`include_sensitive=true` 仅对 `building.write` 开放。
- 绑定与解绑支持 UUID 幂等键、version 冲突、审计和 Outbox；解绑写入 `inactive/ended_at`。
- 只读角色可读脱敏列表但不能读取完整车牌或写入；跨租户户号按 404 处理。
- 存在车辆关系历史的楼栋草稿禁止物理删除。
- migration upgrade/downgrade/upgrade、Alembic check、Ruff、pytest 和 OpenAPI 一致性通过。

## 验收证据

- API 自动化记录：`harness/evidence/runs/PHASE-1M-C/api/API验收记录.md`，共 26 次脱敏请求。
- 数据库迁移记录：`harness/evidence/runs/PHASE-1M-C/数据库迁移验收记录.md`。
- 目标测试：`backend/tests/test_vehicle_security.py`、`test_vehicle_schema.py`、`test_vehicle_api.py`。
- 全量 PostgreSQL 回归：111 passed。
- OpenAPI：`openapi/openapi.json` 与 FastAPI application 一致。

## 完成记录

- 实现结果：Vehicle、受保护车牌、同小区复用、户号车辆关系、权限、历史和删除保护后端闭环已完成。
- Git commit：`cfce11e6d5937429057328489eef013d87908e02`。
- 推送结果：未授权推送。
- 下一步：Phase 1M-D 户号车辆关系前端纵向切片。
