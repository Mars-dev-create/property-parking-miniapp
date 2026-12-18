# Harness Engineering 基线任务包与验收

> 验收日期：2026-08-04
> 验收对象：当前文档所在提交

## 基本信息

- 任务编号：HARNESS-BASELINE
- 任务名称：仓库治理、审批策略与持续验证基线
- 需求来源：用户要求将 Harness Engineering 结合当前系统落地，并要求分阶段提交和保留验收凭证
- 风险等级：中
- 负责人：Codex 与用户协作
- 目标分支：`phase/harness-baseline`

## 业务目标

让后续 AI Agent 和人工开发都遵循同一套事实源、审批、测试、Git 和阶段交付规则，避免一次性生成整套系统、提交密钥、绕过权限或在没有证据时声明完成。

## 允许修改

- 根目录 `AGENTS.md`。
- `harness/` 下审批策略、任务模板、持续评测、Git 门禁和验收契约。
- `.githooks/` 与 Harness 验证脚本。
- 根 `scripts/verify.sh` 的 quick/full 两级门禁。
- 本任务包与验收证据。

## 禁止修改

- 编号需求中的业务范围、角色、金额、状态机和数据模型。
- 前后端业务实现。
- 生产环境、真实数据和真实凭据。
- 合并或强制推送 `main`。

## 事实源与验收编号

- 相关产品文档：七份编号文档不修改，仅作为治理事实源。
- 相关权限规则：`02-角色权限矩阵.md`；Harness 不替代运行时 RBAC。
- 相关状态机：`03-业务状态机.md`；Harness 不改变业务迁移规则。
- `07-验收标准.md`：第 2、14、16、19、20 节的文档、契约、安全、可观测性和知识库边界。
- 仓库验收契约：`harness/ACCEPTANCE.md`。

## 必须通过的场景

- 正常路径：只读和本地测试操作允许；任务范围编辑与功能分支提交在验证后允许。
- 无权限路径：远端推送、数据库迁移、主分支合并、部署和真实副作用要求人工批准。
- 非法状态：未知操作默认拒绝；禁止项不能通过任务授权降级。
- 重复请求/幂等：审批记录规范要求操作、环境、目标、状态和有效期匹配；生产高风险操作逐次批准。
- 跨租户访问：`bypass_tenant_or_rbac` 固定为 deny，不得为通过功能测试而绕过。
- 并发或失败回滚：本地 Hook 只做快速反馈，远程保护分支、PR、CI 和人工审核是最终门禁；验证失败不得推送或交付。

## 外部副作用与审批

- 涉及的操作 ID：`edit_in_task_scope`、`commit_feature_branch`、`push_remote_branch`
- 是否需要人工批准：远端阶段分支推送由用户在当前开发任务中明确要求；本阶段不合并 `main`
- 批准范围、环境与有效期：仅限本次任务、Gitee 仓库 `duan-wenrui/property-parking-miniapp` 和当前阶段分支
- 回滚方式：在阶段分支执行 `git revert <提交哈希>`；不改写共享历史

## 实现内容

- `AGENTS.md`：事实源优先级、任务启动协议、架构/安全硬约束、审批、Git 门禁、评测和阶段交付。
- `approval-policy.json`：默认拒绝，18 个稳定操作 ID，覆盖 allow、验证后允许、人工批准和 deny。
- `policy-cases.json`：12 个固定策略用例，覆盖四类决策。
- `scripts/check_harness.py`：零第三方依赖验证策略结构、唯一性、固定禁止项和评测覆盖。
- `verify.sh --quick`：文档、Harness、Git diff 和密钥扫描。
- `verify.sh --full`：锁文件依赖恢复、Ruff 格式/检查、Pytest、TypeScript、Vitest、H5 和微信小程序构建。
- `.githooks/pre-commit` 与 `pre-push`：分别执行 quick 和 full 验证。
- 知识库边界：第一版代码验收前禁止构建或自动摄取知识库，Git 是当前唯一事实源。

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
python3 scripts/check_harness.py
git diff --check
```

## 完成记录

- 修改文件：`AGENTS.md`、`.githooks/`、`harness/`、`scripts/check_harness.py`、`scripts/install-git-hooks.sh`、`scripts/verify.sh`
- 测试结果：提交前执行 quick/full，结果记录在阶段交付消息
- 验收证据目录：`harness/evidence/`
- Git commit：当前文档所在提交；提交后在阶段交付消息中提供精确哈希
- 推送结果：验证和提交后回填到阶段交付消息
- 未完成项：Gitee 保护分支、远程 CI、真实 Runtime 审批存储尚未配置
- 已知风险：本地 Hook 可被机器所有者移除，不能替代远程门禁；策略文件是契约，不代表生产审批系统已经实现
- 下一步：在 Gitee 配置 `main` 保护与 PR/CI；业务切片持续增加权限、跨租户、幂等和并发评测
