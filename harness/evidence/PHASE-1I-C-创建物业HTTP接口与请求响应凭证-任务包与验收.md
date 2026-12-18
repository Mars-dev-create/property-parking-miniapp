# Phase 1I-C 创建物业 HTTP 接口与请求响应凭证任务包与验收

## 基本信息

- 任务编号：PHASE-1I-C
- 任务名称：创建物业 HTTP API、OpenAPI 与自动化请求响应凭证
- 需求来源：`FR-AUTH-003`、`FR-SUB-001`、`AC-AUTH-004`、两周 MVP Day 2
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1i-c-workspace-api`

## 业务目标

允许已登录且尚未初始化的用户通过 `POST /api/v1/tenants` 原子创建物业工作区，并获得服务端绑定后的租户、小区、试用订阅和会话作用域。

## 允许修改

- 新增 tenants API 路由、请求/响应 schema、错误映射和 OpenAPI。
- 新增真实 PostgreSQL ASGI 集成测试及脱敏 API 请求/响应记录。
- 扩展通用 API 验收记录器以支持阶段标题和测试文件名。

## 禁止修改

- 不接入前端初始化页，不实现邀请码加入。
- 不执行共享/生产数据库迁移或部署。
- 不记录 access token、微信 code、数据库密码或真实个人数据。

## 必须通过的场景

- 正常路径：登录用户携带 UUID 幂等键创建工作区并收到 201。
- 无权限路径：未登录返回 401；无效会话不产生数据。
- 非法状态：已初始化用户使用新幂等键返回 409。
- 重复请求/幂等：同键同请求返回首次 ID 且标记 replay；同键不同请求返回 409。
- 跨租户访问：tenant/community 只能来自服务端新建结果，不接受客户端 UUID。
- 并发或失败回滚：沿用 Phase 1I-B 事务和并发测试；API 测试确认数据库只生成一套事实。

## 外部副作用与审批

- 操作 ID：`edit_in_task_scope`、`run_local_tests`。
- 是否需要人工批准：不需要；只使用 FastAPI ASGI 和任务专用本地 PostgreSQL。
- 回滚方式：Git revert 当前提交。

## 验收命令

```bash
cd backend
TEST_DATABASE_URL='<任务专用数据库>' uv run pytest -vv -s tests/test_workspace_initialization_api.py
uv run python scripts/export_openapi.py --check
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改文件：tenants API 路由、组织请求/响应 schema、API 记录器、真实 PostgreSQL ASGI 测试、OpenAPI、文档和凭证检查脚本。
- 测试结果：任务专用 PostgreSQL 下 1 项端到端 API 测试通过并记录 8 次请求；后端全量 37 通过/11 个数据库依赖用例按配置跳过；Ruff、格式、OpenAPI 快照、验收凭证检查和仓库 quick 门禁全部通过。
- 验收证据目录：`harness/evidence/runs/PHASE-1I-C/api/API验收记录.md`。
- Git commit：本任务包所在独立 Phase 1I-C 提交。
- 推送结果：未授权推送。
- 知识库待同步：`WORKSPACE-PERSISTENCE-API` 在 API、OpenAPI、前端闭环后更新；本功能 commit 不重建知识库。
- 未完成项：前端创建物业提交、邀请码加入。
- 已知风险：真实微信 Provider 尚未接入，验收使用依赖覆盖的受控 fake。
- 下一步：Phase 1I-D 前端初始化页接入，或按两周计划进入邀请码闭环。
