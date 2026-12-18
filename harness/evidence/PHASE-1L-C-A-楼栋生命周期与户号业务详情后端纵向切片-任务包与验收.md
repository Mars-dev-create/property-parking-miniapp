# Phase 1L-C-A 楼栋生命周期与户号业务详情后端纵向切片任务包与验收

## 基本信息

- 任务编号：PHASE-1L-C-A
- 任务名称：楼栋编辑、状态动作、草稿删除保护和户号业务详情后端闭环
- 需求来源：`FR-BLD-004`、`FR-ROOM-001`、`FR-ROOM-002`、`AC-BLD-004`、`AC-BLD-005`
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

授权物业成员可以在当前服务端租户/小区作用域内编辑楼栋名称，通过明确动作启用、停用、归档和恢复楼栋，读取真实户号标识并维护房号、面积和客户属性。仅负责人可删除无业务历史的草稿；非草稿和未来存在业务依赖的资产禁止物理删除。

## 允许修改

- 楼栋/户号 SQLAlchemy 模型和单一线性 Alembic revision。
- Building repository、状态机、FastAPI buildings/units/rooms 路由。
- OpenAPI、编号文档、pytest、API/数据库证据和知识库 catalog。

## 禁止修改

- 不实现 Person、Vehicle、Bill、Payment、文件上传或前端页面。
- 不伪造未登记、已缴或欠费聚合。
- 不修改共享、预发布或生产数据库；不部署、不推送。

## 必须通过的场景

- 楼栋名称规范化编辑与相同幂等键重放。
- 旧 version 返回 `VERSION_CONFLICT`；非法状态动作返回 `STATE_CONFLICT`。
- `draft/inactive -> active`、`active -> inactive`、`active/inactive -> archived`、`archived -> active`。
- 停用、归档和删除缺少原因时受控拒绝。
- 单元户号 API 返回真实 room ID；户号正式属性可读取、修改和重放。
- 同层重复户号返回 `DUPLICATE_RESOURCE`。
- 停用/归档楼栋下户号只读；跨租户读取返回 404。
- active/inactive/archived 不可物理删除；无业务历史 draft 删除后结构子数据级联清理。
- 每个成功写动作原子写入审计、幂等结果和 Outbox。

## 验收命令

```bash
cd backend
DATABASE_URL='postgresql+asyncpg://<user>:<redacted>@127.0.0.1:<port>/<task-db>' \
  uv run alembic downgrade 20260810_0005
DATABASE_URL='postgresql+asyncpg://<user>:<redacted>@127.0.0.1:<port>/<task-db>' \
  uv run alembic upgrade head
DATABASE_URL='postgresql+asyncpg://<user>:<redacted>@127.0.0.1:<port>/<task-db>' \
  uv run alembic check
TEST_DATABASE_URL='postgresql+asyncpg://<user>:<redacted>@127.0.0.1:<port>/<task-db>' \
  uv run pytest tests/test_building_lifecycle.py tests/test_building_lifecycle_schema.py \
  tests/test_building_generation.py tests/test_buildings_schema.py tests/test_buildings_api.py \
  tests/test_building_lifecycle_api.py tests/test_governed_action_gateway.py
uv run ruff check .
uv run python scripts/export_openapi.py --check
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改结果：已完成 Building 更新与四个状态动作、真实单元户号列表、Room 正式属性 GET/PATCH 和草稿删除保护。
- 迁移结果：隔离 PostgreSQL 16 通过空库 upgrade、单 revision downgrade/upgrade 和 `alembic check`。
- 目标测试：30 passed。
- API 证据：`harness/evidence/runs/PHASE-1L-C-A/api/API验收记录.md`，共 26 次脱敏请求。
- 数据库证据：`harness/evidence/runs/PHASE-1L-C-A/数据库迁移验收记录.md`。
- Git commit：`ffc7a5bb5a843ef8d10976e0b45dcbee64362fac`。
- 推送结果：未授权推送。
- 下一步：Phase 1L-C-B 前端楼栋生命周期、真实户号网格和户号详情。
