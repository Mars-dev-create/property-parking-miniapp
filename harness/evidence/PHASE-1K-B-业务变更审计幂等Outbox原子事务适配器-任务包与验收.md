# Phase 1K-B 业务变更、审计、幂等与 Outbox 原子事务适配器任务包与验收

## 基本信息

- 任务编号：PHASE-1K-B
- 任务名称：业务变更、审计、动作幂等和 Outbox 同事务适配器
- 需求来源：`AC-STATE-003`、两周 MVP Day 4
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

提供后端内部可复用执行边界，使一个受控业务 mutation、不可变审计、成功幂等响应和 Outbox 事件在同一 PostgreSQL 事务提交；失败时全部回滚，重放时不重复执行 mutation。

## 允许修改

- governance domain/result、PostgreSQL adapter 和真实事务测试。
- 后端/data model/进度文档、Harness 凭证和验证清单。

## 禁止修改

- 不开放 HTTP API，不改历史业务接口，不启动 worker。
- 不接受客户端传入 tenant/actor 作为可信事实；接入时必须来自已认证上下文。
- 不保存 token、密码、微信 code 或敏感 payload。
- 不迁移共享/生产数据库，不部署、不推送、不重建知识库。

## 必须通过的场景

- 正常路径：versioned mutation、审计、幂等结果和 pending Outbox 同时提交。
- 非法状态：无效 actor/tenant、敏感 payload 和版本冲突拒绝。
- 重复请求：同键同指纹重放结果且不重复 mutation/audit/outbox；同键异指纹冲突。
- 失败回滚：mutation 回调异常时四类事实均不落库。

## 外部副作用与审批

- 操作 ID：`edit_in_task_scope`、`run_local_tests`、`commit_feature_branch`。
- 人工批准：不需要；仅任务专用本地 PostgreSQL。
- 回滚：Git revert 本阶段提交。

## 验收命令

```bash
cd backend
TEST_DATABASE_URL="$TEST_DATABASE_URL" uv run pytest -vv tests/test_governed_action_gateway.py
uv run ruff check .
uv run pytest
cd ..
./scripts/verify.sh --quick
```

## 完成记录

- 修改文件：governance domain package、PostgreSQL gateway、真实事务测试、README/data model/进度文档、Harness 凭证和验证清单。
- 测试结果：任务专用 PostgreSQL 2 项原子事务测试通过；Ruff/OpenAPI 通过；后端全量 44 通过、21 个数据库依赖用例按配置跳过；仓库 quick 门禁通过。
- 验收证据：`harness/evidence/runs/PHASE-1K-B/PostgreSQL原子事务验收记录.md`。
- Git commit：本任务包所在独立 Phase 1K-B 提交。
- 推送结果：未授权推送。
- 知识库待同步：`AUDIT-IDEMPOTENCY` 在 Phase 1K 里程碑批量更新。
- 未完成项：HTTP 接入、worker、审计查询。
- 下一步：Phase 1K-C 接入首个真实业务动作。
