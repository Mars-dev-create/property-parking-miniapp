# Phase 1N 物业费账单、人工缴费与凭证纵向切片任务包与验收

## 基本信息

- 任务编号：PHASE-1N
- 任务名称：物业费账单生成、发布、人工缴费、冲正、欠费聚合与凭证
- 需求来源：`AC-FEE-001` 至 `AC-FEE-004`、`AC-BLD-004`、`AC-BLD-005`
- 风险等级：高
- 负责人：Codex
- 目标分支：`phase/1k-b-governed-action-adapter`

## 业务目标

授权物业成员可以在户号详情中生成年度物业费账单，编辑并发布草稿，登记部分或足额人工缴费，上传可选 JPG/PNG 凭证，查看不可删除的缴费流水，并以原因和冲正流水撤销错误登记。户号和楼栋使用同一欠费口径，账单历史阻止楼栋物理删除。

## 允许修改

- Billing 模型、迁移、领域服务、PostgreSQL repository、FastAPI 路由和 OpenAPI。
- 楼栋/户号 Billing 聚合与删除保护。
- uni-app Billing typed service、上传/文件选择适配器、户号账单组件。
- pytest API 证据、Playwright 截图、编号文档和验收记录。

## 禁止修改

- 不接真实微信支付、退款、分账或平台审核。
- 不实现水电费、商铺费、车位费、多资产中心或统计导出。
- 不更新或重建 `knowledge_base/`。
- 不迁移共享测试、预发布或生产数据库，不推送或部署。

## 必须通过的场景

1. 固定金额、按面积和单户自定义金额生成账单，批量失败原子回滚。
2. 草稿可编辑、发布和无支付作废；重复年度有效账单被拒绝。
3. 部分/足额缴费重算状态，幂等重放不重复创建流水。
4. 撤销不删除原付款，创建负数冲正，重复撤销被拒绝。
5. 户号展示未登记、待缴、已缴费、欠费；楼栋聚合当前年度欠费户数。
6. 凭证限制 JPG/PNG/PDF 和 5MB，校验 MIME/文件签名、租户隔离和唯一绑定。
7. 权限、跨租户、乐观锁、审计、Outbox 和楼栋删除保护通过真实 PostgreSQL API 验收。
8. 前端上传失败不得调用缴费 API；H5 与 mp-weixin 均可构建。

## 验收证据

- API 自动化记录：`harness/evidence/runs/PHASE-1N/api/API验收记录.md`。
- 数据库迁移记录：`harness/evidence/runs/PHASE-1N/数据库迁移验收记录.md`。
- UI 自动化记录：`harness/evidence/runs/PHASE-1N/UI验收记录.md`。
- UI 截图目录：`harness/evidence/runs/PHASE-1N/ui/`，共 5 张。
- 后端专项：9 tests passed。
- 前端全量：16 files / 69 tests passed；Billing Playwright 1 passed。

## 完成记录

- 实现结果：前三模块在当前范围内形成前后端闭环，知识库按用户要求暂不处理。
- 数据库结果：`20260811_0009` upgrade、autogenerate check、downgrade、upgrade 通过。
- 构建结果：H5 与 mp-weixin 均通过。
- OpenAPI：已从 FastAPI 应用重新导出并校验。
- 功能 Git commit：后端 `00236ee`；前端与验收 `dc3800b`。
- 推送结果：未授权推送。
- 下一步：Phase 1O 户号水电表计、月度读数和计费快照。
