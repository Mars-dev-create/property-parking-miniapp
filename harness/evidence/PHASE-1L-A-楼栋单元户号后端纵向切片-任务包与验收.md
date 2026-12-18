# Phase 1L-A 楼栋、单元、户号后端纵向切片任务包与验收

## 基本信息

- 任务编号：PHASE-1L-A
- 任务名称：楼栋、单元、户号数据模型、原子批量生成和 HTTP 查询闭环
- 需求来源：`FR-BLD-001`、`FR-BLD-002`、`FR-BLD-003`、`AC-BLD-001`、`AC-BLD-002`、`AC-BLD-003`
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

具备楼栋写权限的物业成员可以在当前服务端作用域内一次创建楼栋、单元和户号；相同请求可安全重放，跨租户和同名冲突受控拒绝。创建动作同时写入不可变审计、成功幂等结果和 pending Outbox，列表和详情可以读取实际生成数量。

## 允许修改

- 楼栋、单元、户号 SQLAlchemy 模型和 Alembic migration。
- 楼栋领域生成规则、PostgreSQL repository、治理事务接入和 FastAPI 路由。
- 认证 scope grant 的成员引用，以及治理网关真实 HTTP 事务接入所需的最小修正。
- OpenAPI、编号文档、pytest、Harness 凭证、验证脚本和知识库 catalog。

## 禁止修改

- 不实现楼栋编辑、启停、删除保护、户号属性修改或账单聚合。
- 不实现 Phase 1L-B 前端页面和 UI 截图。
- 不修改真实微信、支付、业主、车辆或账单业务。
- 不迁移共享、预发布或生产数据库，不部署、不推送。

## 事实源与验收编号

- 产品：`01-产品需求文档.md` 8.2。
- 权限：`02-角色权限矩阵.md` 的 `building.read`、`building.write`。
- 状态机：`03-业务状态机.md` 的资产 `draft/active/inactive/archived`。
- 接口：`05-后端接口设计.md` 第 6 节。
- 数据：`06-数据模型.md` 第 6 节。
- 验收：`AC-BLD-001`、`AC-BLD-002`、`AC-BLD-003`。

## 必须通过的场景

- 正常路径：2 单元、10 层、每层 4 户，明确排除 1 单元 4-04 后创建 79 户。
- 无权限路径：只有 `building.read` 的成员创建返回 403。
- 非法输入：楼层、单元、房号、避难层或排除项越界返回稳定校验错误。
- 重复请求：同键同请求返回首次结果且不增加楼栋、单元、户号、审计和 Outbox；同键异请求返回 409。
- 编号冲突：同小区同名楼栋返回 `DUPLICATE_RESOURCE` 和冲突字段。
- 跨租户访问：另一个租户读取楼栋详情返回 404。
- 失败回滚：治理网关回归测试继续验证 mutation、审计、幂等和 Outbox 全部回滚。
- 不适用：删除保护和户号网格不在 Phase 1L-A，留给 Phase 1L-B/C。

## 外部副作用与审批

- 操作 ID：`edit_in_task_scope`、`run_local_tests`、`local_database_migration`、`commit_feature_branch`。
- 人工批准：本地/任务专用 PostgreSQL 迁移不需逐次批准；共享和生产环境仍需明确批准。
- 回滚：Git revert 阶段提交；空测试库可 downgrade 到 `20260806_0004`。

## 验收命令

```bash
cd backend
DATABASE_URL='postgresql+asyncpg://<user>:<redacted>@127.0.0.1:5432/<task-db>' \
  uv run alembic upgrade head
DATABASE_URL='postgresql+asyncpg://<user>:<redacted>@127.0.0.1:5432/<task-db>' \
  uv run alembic downgrade 20260806_0004
DATABASE_URL='postgresql+asyncpg://<user>:<redacted>@127.0.0.1:5432/<task-db>' \
  uv run alembic upgrade head
TEST_DATABASE_URL='postgresql+asyncpg://<user>:<redacted>@127.0.0.1:5432/<task-db>' \
  uv run pytest -vv tests/test_building_generation.py tests/test_buildings_schema.py \
  tests/test_buildings_api.py tests/test_governed_action_gateway.py
uv run ruff check .
uv run python scripts/export_openapi.py --check
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改结果：新增 `buildings`、`building_units`、`rooms`，开放楼栋列表、原子创建和详情 API；`building.create` 成为首个使用通用治理网关的真实物业业务动作。
- 迁移结果：任务专用空 PostgreSQL 完成 `upgrade head -> downgrade 20260806_0004 -> upgrade head`，最终为 `20260810_0005 (head)`，`alembic check` 无差异。
- 测试结果：12 项目标测试全部通过，覆盖领域生成、迁移约束、HTTP 权限/幂等/跨租户和治理网关回归。
- API 证据：`harness/evidence/runs/PHASE-1L-A/api/API验收记录.md`，Building V2 更新后共 14 次脱敏请求；新增一次服务端最终结构预览，创建仍独立验证幂等、冲突和跨租户边界。
- 数据库证据：`harness/evidence/runs/PHASE-1L-A/数据库迁移验收记录.md`。
- Git commit：`6df87ae8ea1f367b680008d53e0ecc253ad3ad8d`。
- 推送结果：未授权推送。
- 未完成项：Phase 1L-B 前端；Phase 1L-C 编辑、启停、删除保护；Outbox worker 和审计查询。
- 下一步：Phase 1L-B 楼栋列表、创建表单、详情和户号网格 H5 纵向闭环及 Playwright 截图。
