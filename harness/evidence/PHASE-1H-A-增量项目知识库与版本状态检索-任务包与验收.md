# Phase 1H-A 增量项目知识库与版本状态检索任务包与验收

## 1. 任务信息

- 任务编号：`PHASE-1H-A`
- 分支：`phase/1h-a-incremental-knowledge-base`
- 风险等级：中
- 目标：将当前已开发、部分完成和未开发内容同步为可持续维护的项目知识库，并支持按功能、版本、变更文件、需求、测试和验收凭证检索。

## 2. 已批准范围

- 新增独立的本地 SQLite 派生索引，不修改业务 PostgreSQL schema，不执行 Alembic migration。
- 扫描 Git tracked 文本文件、所有可见 commit/branch、OpenAPI、测试与 Harness 凭证。
- 建立人工评审的功能状态 catalog。
- 提供 CLI、本地 HTTP API、响应式 Web UI 和一跳关系图。
- 提供更新、启动、备份、重建、验证和团队维护手册。
- 生成 Playwright 桌面端与手机端截图凭证。

## 3. 禁止范围

- 不把 SQLite 二进制数据库提交 Git。
- 不索引 `.env`、API Key、数据库密码、私钥和真实个人数据。
- 不自动修改业务代码、合并 main、部署生产或执行外部通知。
- 不引入向量数据库、图数据库或云服务作为首版本运行依赖。

## 4. 架构决策

Git 中的代码、编号文档、OpenAPI、测试和 Harness 凭证是事实源。`knowledge_base/catalog/features.json` 是功能状态与交付版本的受审目录。SQLite 仅保存可删除、可重建的派生索引，包括 FTS5 文本块、Git commit/branch/change file、图节点、图关系、同步历史与 change events。

核心关系：

- `feature → implemented_in → commit`
- `commit → changes → source`
- `feature → governed_by → requirement`
- `requirement → tested_by → test`
- `feature → accepted_by → evidence`
- `client_api → calls_api → api_endpoint`
- `feature → depends_on → feature`

生成的 `reports/CURRENT_STATUS.md` 不作为同步输入，避免报告更新自身造成无限增量循环。

## 5. 功能状态基线

catalog 必须同时包含：

- `done`：已有准确完成 commit 的已交付能力。
- `partial`：首次初始化页面、工作区初始化领域契约等未完成纵向闭环的能力。
- `planned`：物业初始化持久化、邀请码、楼栋户号、业主车辆、物业费、水电、商铺、车位、套餐 RBAC、统计导出、真实微信提审和可观测部署等。
- `deferred`：支付和生产 Agent 等第二阶段能力。

团队不得把只有文档、页面壳或领域契约的能力错误标记为 done。

## 6. 验收标准

- [x] `python3 -m knowledge_base.cli sync` 可从 Git 重建数据库并生成状态报告。
- [x] 连续第二次同步的 source added/changed 和 feature added/changed 均为 0。
- [x] 中文全文搜索“微信登录”返回功能、文档或代码结果。
- [x] `AUTH-SCOPE-LIFECYCLE` 可追溯 commit `7262db6341d18de686661b2a093c28f45189e100`、实现文件、测试和验收凭证。
- [x] planned 筛选包含 `WORKSPACE-PERSISTENCE-API`。
- [x] commit 详情正确显示 UTF-8 中文文件名和历史文件名。
- [x] `implemented_in`、`tested_by`、`calls_api`、`changes` 关系均存在。
- [x] Web 页面在桌面和手机宽度可用，无中文乱码、无横向页面溢出；关系图手机端可横向滚动。
- [x] 浏览器自动化保存桌面总览、planned 筛选、功能版本详情、中文搜索和手机端截图。
- [x] `./scripts/verify.sh --quick` 与带 PostgreSQL 的 `./scripts/verify.sh --full` 通过。
- [x] 密钥扫描不发现凭据；数据库、备份、PID 和运行日志不进入 Git。

## 7. 验收命令

```bash
./knowledge_base/verify.sh --quick
./knowledge_base/verify.sh --full
python3 -m knowledge_base.cli search '微信登录'
python3 -m knowledge_base.cli features --status planned
python3 -m knowledge_base.cli feature AUTH-SCOPE-LIFECYCLE
python3 -m knowledge_base.cli commit 7262db6
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 8. 验收凭证

- UI 截图目录：`harness/evidence/runs/PHASE-1H-A/ui/`
- 当前状态报告：`knowledge_base/reports/CURRENT_STATUS.md`
- 自动化测试：`knowledge_base/tests/test_store.py`
- 实现 commit：`50268e971564672d239d95bb6fd6a978e4a7a487`。
- Gitee 推送结果：在阶段交付消息中记录。

## 9. 回滚与恢复

- 代码和 catalog：通过后续 Git revert 提交回滚，不改写共享历史。
- 本地索引：删除 `knowledge_base/artifacts/knowledge.db` 后运行 `./knowledge_base/update.sh` 重建。
- 更新前数据库备份位于 `knowledge_base/backups/`，默认仅保留最近 10 份且不提交 Git。

## 10. 未包含的后续演进

- PostgreSQL/pgvector 或专用图数据库的团队共享部署。
- Embedding、语义重排和百万级 RAG。
- 远程鉴权、多用户权限、审计和高可用。
- 自动监听 Gitee webhook 或 CI 定时同步。

这些能力只有在本地方案稳定、规模和团队协作需求明确后再评审，避免过早增加运行成本和双事实源风险。
