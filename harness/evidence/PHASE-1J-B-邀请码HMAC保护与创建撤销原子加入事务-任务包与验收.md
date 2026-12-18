# Phase 1J-B 邀请码 HMAC 保护与创建撤销原子加入事务任务包与验收

## 基本信息

- 任务编号：PHASE-1J-B
- 任务名称：邀请码密钥保护、权限校验、创建/撤销和原子加入 PostgreSQL 事务
- 需求来源：`FR-AUTH-003`、`FR-GRP-001`、`FR-GRP-002`、`AC-AUTH-005`、`AC-AUTH-006`
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1j-b-invitation-transactions`

## 业务目标

让负责人可以安全生成和撤销邀请码，让登录用户可以通过有效邀请码原子加入最低权限成员；邀请码明文不进入普通数据库字段或日志，并发接受不能超过使用上限。

## 允许修改

- 邀请码密钥管理、领域服务和 PostgreSQL gateway。
- 邀请创建、撤销、接受的真实 PostgreSQL 集成测试和事务证据。
- 本地公开配置示例、后端说明、进度文档和验证清单。

## 禁止修改

- 不开放 HTTP API，不更新 OpenAPI，不接入前端。
- 不保存或记录真实邀请码、token、数据库密码和个人数据。
- 不执行共享/生产数据库迁移，不部署、不推送。
- 不重建知识库。

## 必须通过的场景

- 正常路径：`member.manage` 成员创建邀请码；登录用户接受后获得最低权限成员和服务端作用域。
- 无权限路径：普通成员创建/撤销被拒绝；无效用户或 session 被拒绝。
- 非法状态：过期、撤销、已用尽邀请码不创建成员。
- 重复请求/幂等：创建重放返回同一邀请码但数据库只保存密文；接受重放只创建一个成员并只计数一次。
- 跨租户访问：只能管理当前租户/小区群组的邀请码；接受结果完全来自服务端邀请事实。
- 并发或失败回滚：max_uses=1 的并发接受只有一个成功，失败方不创建成员、不增加计数。

## 外部副作用与审批

- 操作 ID：`edit_in_task_scope`、`run_local_tests`、`create_feature_commit`。
- 是否需要人工批准：不需要；仅当前功能分支和任务专用本地 PostgreSQL。
- 回滚方式：Git revert 本阶段提交；本阶段不新增 migration。

## 验收命令

```bash
cd backend
TEST_DATABASE_URL="$TEST_DATABASE_URL" uv run pytest -vv tests/test_invitation_security.py tests/test_invitation_gateway.py
uv run ruff check .
uv run ruff format --check .
uv run pytest
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改文件：邀请码 security manager、领域 service、PostgreSQL gateway、独立配置项、8 项 security/事务测试、README/数据模型/进度文档、Harness 凭证和验证清单。
- 测试结果：任务专用 PostgreSQL 下 8 项专项测试通过；并发单次接受只有一个成功；Ruff/格式/Alembic head/OpenAPI 通过；后端全量 42 通过、17 个数据库依赖用例按配置跳过。
- 验收证据目录：`harness/evidence/runs/PHASE-1J-B/PostgreSQL邀请事务验收记录.md`。
- Git commit：本任务包所在独立 Phase 1J-B 提交。
- 推送结果：未授权推送。
- 知识库待同步：`INVITATION-JOIN` 仍为 partial，Phase 1J 完整闭环或每日收尾批量同步。
- 未完成项：HTTP API、OpenAPI、pytest 请求响应凭证、前端加入页面。
- 已知风险：6 位码必须在 API 层限流；创建成功后明文只展示一次，客户端不得持久化。
- 下一步：Phase 1J-C 邀请 API 与自动化请求响应凭证。
