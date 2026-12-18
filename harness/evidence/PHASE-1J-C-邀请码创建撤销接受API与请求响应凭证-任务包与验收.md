# Phase 1J-C 邀请码创建撤销接受 API 与请求响应凭证任务包与验收

## 基本信息

- 任务编号：PHASE-1J-C
- 任务名称：邀请码创建、撤销、接受 HTTP API、OpenAPI 与 pytest 请求响应凭证
- 需求来源：`FR-AUTH-003`、`FR-GRP-001`、`FR-GRP-002`、`AC-AUTH-005`、`AC-AUTH-006`
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1j-c-invitation-api`

## 业务目标

通过稳定 FastAPI 契约开放负责人创建/撤销邀请码和登录用户接受邀请码，并保留包含接口地址、请求内容、响应状态码和脱敏响应的自动化证据。

## 允许修改

- `/api/v1/invites`、`/api/v1/invites/{id}`、`/api/v1/invites/actions/accept`。
- API schema、依赖、路由、错误映射、OpenAPI 和真实 PostgreSQL ASGI 测试。
- API evidence recorder 的邀请码响应定点脱敏能力。
- 接口文档、README、进度文档、Harness 凭证和验证脚本。

## 禁止修改

- 不实现邀请码列表/管理页面，不接入前端加入页。
- 不在验收记录中保留 6 位邀请码明文、Bearer token、微信 code 或数据库密码。
- 不连接共享/生产数据库，不部署、不推送远端。
- 不重建知识库。

## 必须通过的场景

- 正常路径：负责人创建/重放/撤销；未绑定登录用户接受并绑定服务端作用域。
- 无权限路径：未登录 401；最低权限成员创建邀请码 403。
- 非法状态：不存在邀请码 404；撤销邀请码接受 409。
- 重复请求/幂等：创建重放返回同一业务结果；改变请求体 409；接受重放不重复计数。
- 跨租户访问：群组与作用域由后端事务校验，客户端 UUID 不能绕过当前 tenant/community。
- 并发或失败回滚：沿用 Phase 1J-B 行锁并发测试；API 验证数据库最终只有预期成员和计数。

## 外部副作用与审批

- 操作 ID：`edit_in_task_scope`、`run_local_tests`、`create_feature_commit`。
- 是否需要人工批准：不需要；仅本地 ASGI 和任务专用 PostgreSQL。
- 回滚方式：Git revert 本阶段提交。

## 验收命令

```bash
cd backend
TEST_DATABASE_URL="$TEST_DATABASE_URL" uv run pytest -vv -s tests/test_invitation_api.py
uv run python scripts/export_openapi.py --check
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改文件：邀请 API 路由、请求/响应 schema、共享幂等键依赖、错误映射、OpenAPI、API evidence 定点脱敏、真实 PostgreSQL ASGI 测试、README/接口/进度文档和验收脚本。
- 测试结果：任务专用 PostgreSQL 下端到端 API 测试通过并记录 17 次请求；覆盖 200/201/400/401/403/404/409/503；Ruff/格式/Alembic head/OpenAPI 通过；后端全量 42 通过、18 个数据库依赖用例按配置跳过。
- 验收证据目录：`harness/evidence/runs/PHASE-1J-C/api/API验收记录.md`。
- Git commit：本任务包所在独立 Phase 1J-C 提交。
- 推送结果：未授权推送。
- 知识库待同步：`INVITATION-JOIN` API 状态在 Phase 1J-D 或每日收尾批量更新，本功能 commit 不重建知识库。
- 未完成项：邀请码列表接口、前端加入提交、Playwright 截图。
- 已知风险：生产仍需在网关增加按用户/IP/邀请码 HMAC 的限流；创建响应中的明文只能展示一次。
- 下一步：Phase 1J-D 前端加入物业接入与截图凭证。
