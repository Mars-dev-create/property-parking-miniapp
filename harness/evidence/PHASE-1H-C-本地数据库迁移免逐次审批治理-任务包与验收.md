# Phase 1H-C 本地数据库迁移免逐次审批治理任务包与验收

## 任务目标

减少物业小程序持续开发中的人工审批等待：功能分支内的数据库字段、SQLAlchemy 模型和 Alembic migration 允许在验证后直接实施，不再逐次请求人工批准。

## 新审批边界

- `create_database_migration`：`allow_after_verification`。
- 允许在本机、容器或任务专用临时数据库执行 upgrade/downgrade 和集成测试。
- `apply_shared_database_migration`：`require_human_approval`。
- 共享测试、预发布、生产数据库、真实数据转换和破坏性 DDL 继续保留人工审批。

## 修改范围

- `AGENTS.md`
- `harness/approval-policy.json`
- `harness/evals/policy-cases.json`
- `harness/APPROVAL_POLICY.md`
- `harness/ACCEPTANCE.md`
- 根目录和后端 README
- 知识库功能状态风险说明

历史任务包中的旧批准记录不修改，继续作为当时的真实审计证据。

## 验收标准

- [x] 机器策略将本地数据库迁移判定为 `allow_after_verification`。
- [x] 机器策略将共享环境数据库迁移判定为 `require_human_approval`。
- [x] `AGENTS.md` 明确本地/任务专用数据库可自动验证。
- [x] 破坏性 DDL、真实数据转换和共享数据库仍有人工门禁。
- [x] README 和当前功能风险说明不再声明“创建迁移必须先批准”。
- [x] Harness 策略评测和仓库 quick 验证通过。

## 验收命令

```bash
python3 scripts/check_harness.py
./scripts/verify.sh --quick
```

## 回滚

通过后续 Git revert 恢复旧策略；不得修改历史验收凭证或改写共享历史。
