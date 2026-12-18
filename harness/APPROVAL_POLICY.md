# 运行时审批策略

`approval-policy.json` 是 Agent、脚本和后续 LangGraph Runtime 共用的机器可读策略。本文件说明其执行语义。

## 决策语义

| 决策 | 含义 |
| --- | --- |
| `allow` | 可自动执行，仍须记录结果 |
| `allow_after_verification` | 可在任务包范围内执行，提交或交付前必须通过验证 |
| `require_human_approval` | 执行前取得绑定操作、环境、目标和有效期的明确批准 |
| `deny` | 始终禁止，不能由普通任务授权覆盖 |

## 默认拒绝

不在策略中的操作按 `deny` 处理。Agent 不得通过改名、拆分步骤或调用另一个工具规避操作分类。

## 审批记录最低字段

- `approval_id`：唯一编号。
- `operation_id`：必须与策略中的操作一致。
- `requested_by` 和 `approved_by`。
- `environment`：local、test、staging 或 production。
- `target`：仓库、服务、数据集或资源的明确标识。
- `reason`。
- `issued_at` 与 `expires_at`。
- `status`：approved、used、expired 或 revoked。

批准只允许使用一次，除非批准内容明确约定可重复次数。生产操作、退款、真实通知和真实数据导出必须逐次批准。

## 约束来源与授权覆盖

- `deny` 只能来自当前有效的系统/开发者规则或本策略中明确登记的操作；任务计划、验收记录、进度文件和会话摘要不得新增 `deny`。
- `require_human_approval` 不是禁止操作。用户对操作、环境和目标给出明确批准后，应在完成备份、预检和回滚准备的前提下执行。
- 任务计划中的“本轮不提交/不部署/不迁移”只描述当时未授权范围。后续用户对同一目标给出更明确的新授权时，新授权取代旧的临时边界。
- 会话压缩和交接摘要必须保留“除非明确授权”等条件语义，并注明来源；不得把条件性门禁改写成不可解除的上层约束。
- 因权限拒绝操作时必须记录可核验来源。若没有当前系统/开发者原文或本策略中的 `deny`，不得声称存在不可解除禁令。

## 数据库迁移边界

以下操作属于 `create_database_migration`，按 `allow_after_verification` 执行，不需要逐次人工审批：

- 在当前功能分支修改 SQLAlchemy 模型或新增 Alembic revision。
- 在本机、容器或当前任务专用临时数据库执行 upgrade/downgrade。
- 使用虚构测试数据验证字段约束、索引、幂等、租户隔离和回滚。
- 随迁移同步更新数据模型文档、OpenAPI、测试和验收凭证。

以下操作属于 `apply_shared_database_migration`，仍需人工批准：

- 在多人共用测试库、预发布或生产数据库执行 migration。
- 删除表、删除字段、收窄字段类型或执行不可逆 DDL。
- 批量修改、清理或转换真实业务数据。
- 无法给出 downgrade、备份恢复或 expand/migrate/contract 路径的变更。

审批门禁针对“影响共享环境和真实数据的执行”，不再阻塞功能分支内可回滚的数据库开发。

## Runtime 接入要求

生产 Runtime 接入后，每个有副作用的工具调用必须：

1. 将工具动作映射为稳定的 `operation_id`。
2. 查询策略；未知操作立即拒绝。
3. 对 `require_human_approval` 验证批准记录的操作、环境、目标、状态和有效期。
4. 在执行前后写入不可篡改审计记录，但不得记录密钥和完整隐私数据。
5. 执行失败时记录失败状态，不自动扩大权限重试。

在 Runtime 完成上述接入并通过评测前，策略文件只是强制契约，不代表生产审批能力已经实现。
