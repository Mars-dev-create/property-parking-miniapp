# Phase 1G-A Playwright 截图与 pytest 接口验收凭证任务包

## 基本信息

- 任务编号：PHASE-1G-A
- 任务名称：前端 Playwright UI 截图与后端 pytest API 请求响应验收凭证
- 需求来源：继续开发任务的验收方向调整；前端必须有 UI 自动化截图，后端必须保存接口地址、请求内容、状态码和响应内容
- 风险等级：中
- 负责人：Codex 与用户共同验收
- 目标分支：`phase/1g-a-automated-acceptance-evidence`

## 业务目标

把“页面已构建”和“接口测试通过”升级为可复核的自动化证据：任何人都可以重复运行 Playwright 和 pytest，得到同样的关键页面截图和脱敏 API 明细，并由仓库验证脚本阻止截图缺失、接口覆盖不足或凭据泄漏。

## 允许修改

- 前端 Playwright 配置、E2E 验收场景、开发依赖和锁文件。
- 后端 pytest 验收场景、API 证据记录器和脱敏单元测试。
- `harness/AUTOMATED_EVIDENCE.md`、本阶段任务包、运行证据目录和证据检查脚本。
- 在现有 `scripts/verify.sh` 上增加本阶段文件、证据检查和 Playwright 执行入口。

## 禁止修改

- 业务页面功能、FastAPI 生产接口行为、数据模型和 Alembic 迁移。
- 生产环境、真实微信 Provider、真实用户数据和生产数据库。
- 在截图、Markdown、pytest 输出或 Git 中保存 API Key、Authorization、access/refresh token、微信临时 code、session key 或数据库密码。
- 合并 `main`、构建知识库或覆盖本阶段开始前已存在的验收文档重命名改动。

## 事实源与验收编号

- 相关产品文档：`01-产品需求文档.md`、`04-前端技术架构.md`、`05-后端接口设计.md`
- 相关安全规则：`AGENTS.md`、`harness/ACCEPTANCE.md`、`harness/AUTOMATED_EVIDENCE.md`
- 相关接口：`/api/v1/auth/wechat/login`、`/session`、`/session/scopes`、`/session/scope`、`/refresh`、`/logout`
- `07-验收标准.md` 条目：认证、租户/小区作用域、失败状态、安全日志与可重复验收

## 必须通过的场景

- 正常路径：桌面端登录进入工程预览、个人中心可见；手机端创建/加入物业页面可切换；登录、查询、绑定、刷新和退出 API 返回预期 200。
- 无权限路径：未登录读取会话返回 401；绑定无权限小区返回 403；截图包含小区作用域受控异常态。
- 非法状态：旧令牌在刷新后返回 401，退出后令牌重用返回 401。
- 重复请求/幂等：证据生成可重复执行；动态 UUID、request ID 和过期时间稳定化，不把随机值带入 Git。
- 跨租户访问：越权作用域绑定使用独立小区 ID 并被后端拒绝。
- 并发或失败回滚：API 测试全部运行在外层 PostgreSQL 测试事务中，测试结束回滚；本阶段不新增并发业务写入。

## 外部副作用与审批

- 涉及的操作：`edit_in_task_scope`、`run_local_tests`、`commit_feature_branch`、`push_remote_branch`。
- 是否需要人工批准：阶段分支提交与推送已获持续开发授权；本阶段不执行数据库迁移。
- 数据库范围：仅连接本机健康测试 PostgreSQL 容器，并在外层事务中回滚。
- 回滚方式：`git revert <本阶段提交哈希>`；删除生成证据不会影响业务数据。

## 验收命令

```bash
cd frontend && pnpm evidence:ui

cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_api_acceptance_evidence.py

cd ..
python3 scripts/check_acceptance_evidence.py
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 验收证据

- UI 截图目录：[`./runs/PHASE-1G-A/ui`](./runs/PHASE-1G-A/ui)
- API 请求响应记录：[`./runs/PHASE-1G-A/api/API验收记录.md`](./runs/PHASE-1G-A/api/API验收记录.md)
- 自动化使用手册：[`../AUTOMATED_EVIDENCE.md`](../AUTOMATED_EVIDENCE.md)
- Playwright 场景：[`../../frontend/e2e/evidence.spec.ts`](../../frontend/e2e/evidence.spec.ts)
- pytest 场景：[`../../backend/tests/test_api_acceptance_evidence.py`](../../backend/tests/test_api_acceptance_evidence.py)

## 完成记录

- 修改文件：Playwright 配置与 2 个 UI 测试、7 张 UI 截图、pytest API 场景、递归脱敏器、2 个脱敏单元测试、10 次 API 请求响应记录、统一证据检查脚本和操作手册。
- 专项结果：Playwright `2 passed`；API 验收 pytest `1 passed`；脱敏单元测试 `2 passed`；证据检查通过。
- 完整验证：
  - `./scripts/verify.sh --quick`：通过；Harness 18 个操作、12 个策略用例、截图/API 证据检查、密钥扫描和 diff 检查全部通过。
  - 带健康本地 PostgreSQL 的 `./scripts/verify.sh --full`：通过。
  - 后端：Ruff 与格式通过，Alembic `20260804_0001 (head)`，pytest `41 passed`，OpenAPI 快照一致。
  - 前端：peer dependency、TypeScript 通过，Vitest `39 passed`，Playwright `2 passed`，H5 与微信小程序构建通过。
- Git commit：提交后在交付消息提供。
- 推送结果：推送后在交付消息提供。
- 未完成项：后续业务切片需按相同模式扩展截图和 API 记录；当前 UI 仍是工程预览和初始化契约阶段。
- 已知风险：Playwright 首次运行需要安装 Chromium；pytest API 证据生成需要本地/测试 PostgreSQL 和当前迁移。
- 下一步：在下一业务切片中继续增加页面级截图、接口成功/失败样例和阶段独立提交。
