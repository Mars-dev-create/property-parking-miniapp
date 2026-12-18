# OpenAPI 共享契约

本目录保存从 FastAPI 导出的、经过版本控制的 OpenAPI 3.1 契约，以及后续生成的前端类型说明。

`openapi.json` 是当前后端路由和 schema 的机器可读快照。修改接口后执行：

```bash
cd backend
uv run python scripts/export_openapi.py
```

完整验证会使用 `--check` 比较快照与 FastAPI 实际输出，未同步快照时验证失败。前端业务代码后续从该快照生成 DTO/client，但页面仍通过稳定的 API facade 调用。

当前快照已包含 Phase 1I-C `POST /api/v1/tenants`，要求 Bearer 会话、UUID `Idempotency-Key` 和物业/小区名称请求体。

当前快照同时包含首次工作台用的 `POST /api/v1/tenants/bootstrap`：同一请求提交物业组织、小区和首栋楼生成规则，服务端在一个事务内创建工作区及首栋楼全量结构，失败整体回滚；幂等指纹覆盖完整请求体。

Phase 1J-C 新增 `POST /api/v1/invites`、`DELETE /api/v1/invites/{invitation_id}` 和 `POST /api/v1/invites/actions/accept`，覆盖成员管理权限、一次展示邀请码、撤销和登录用户原子加入。

Phase 1L-A 新增 `GET /api/v1/buildings`、`POST /api/v1/buildings` 和 `GET /api/v1/buildings/{building_id}`。创建接口要求 `building.write`、UUID `Idempotency-Key` 和结构化生成规则；列表/详情要求 `building.read`，作用域完全来自当前服务端会话。

Phase 1L-C-A 新增楼栋 PATCH、activate/deactivate/archive/restore 动作、draft DELETE、单元户号列表以及户号 GET/PATCH。写动作同时要求 UUID `Idempotency-Key` 与资源 `version`，并在契约中区分 `VERSION_CONFLICT`、`STATE_CONFLICT` 和 `DUPLICATE_RESOURCE`。

Building Generation V2 新增 `POST /api/v1/buildings/actions/preview` 和 `POST /api/v1/buildings/{building_id}/actions/regenerate`。生成规则支持全楼默认、单元默认、跳过楼层、全楼/单元特殊楼层、0 户用途层和明确房号；`POST /buildings` 与 regenerate 均强制提交服务端返回的 `preview_fingerprint`，重生成额外要求当前 `version`。

生产化补充新增成员列表/修改、邀请码列表、人员/车辆 POST 业务搜索，以及 `GET /imports/template` 规则模板、`GET /imports/explicit-template` 逐户明细模板、预检、确认和错误报告接口。所有敏感搜索值位于请求体；导入确认要求 UUID `Idempotency-Key` 并返回原子提交摘要。

Night 11 新增 `GET /roles`、`POST /roles`、`POST /roles/{role_id}/actions/copy`、`PATCH /roles/{role_id}` 和 `POST /roles/{role_id}/actions/deactivate`，并将成员更新合同扩展为 BUILDING_SET/SELF。角色管理由 OWNER + Professional entitlement 双重保护；SELF 不接受客户端资源 ID。

年度物业费批量工作台新增 `POST /api/v1/billing/property-bills/actions/preview`。它与生成接口复用计价和范围请求体，使用 `property_fee.record` 与当前服务端资源范围，只读返回目标户数、冲突、缺面积和预计金额；实际生成仍通过带 `Idempotency-Key` 的 `/actions/generate` 原子提交。

年度草稿批量发布新增 `POST /api/v1/billing/property-bills/actions/issue-preview` 与 `POST /api/v1/billing/property-bills/actions/issue`。预检按楼栋/单元和年度返回状态、金额聚合及 `preview_token`，不返回全量账单；确认要求 UUID `Idempotency-Key`，在锁内重新校验令牌后原子发布全部目标草稿，并保留逐账单 Outbox 语义。

住宅单元批量抄表新增 `POST /api/v1/units/{unit_id}/utility-records/actions/batch-preview` 与 `batch-create`。预检最多返回 200 个有权限户号的逐行表计、上期读数和阻塞状态；确认只接收已填写的 ready 子集，要求 UUID `Idempotency-Key` 和 `preview_token`，在锁内复核范围与读数基线后原子创建草稿。

住宅单元表计初始化新增 `POST /api/v1/units/{unit_id}/utility-meters/actions/batch-preview` 与 `batch-create`。预检按单元、表类和安装日期最多返回 200 户的 `ready / existing_meter / inactive_room` 与现有表号；确认只接收填写完整的 ready 子集，要求 UUID `Idempotency-Key` 和 `preview_token`，锁内复核 active meter 后原子创建表计，已有表计不覆盖。

住宅单元批量结算新增 `POST /api/v1/units/{unit_id}/utility-records/actions/batch-finalize-preview` 与 `batch-finalize`。预检按 `action=calculate|issue` 返回最多 200 户的状态和金额聚合；确认要求 UUID `Idempotency-Key` 与 `preview_token`，在锁内复核记录集合和版本后只执行 `draft → calculated` 或 `calculated → issued`，批量发布保留逐记录 `utility_record.issued` Outbox。

车位布局收敛新增 `GET /api/v1/parking-ledgers/{ledger_id}/generation`，并将 `GET /layout` 改为服务端搜索、占用/欠费筛选与不透明游标分页合同。台账详情只保留元数据与重建保护状态，不再携带全量车位。

车位费批量工作台新增 `POST /api/v1/billing/parking-bills/actions/preview`、`issue-preview` 与 `issue`。生成预检复用精确账期和固定金额合同，集合查询重复账单并返回聚合与最多 20 个问题车位；发布预检按台账和精确账期返回状态/金额聚合及 `preview_token`。确认发布要求 UUID `Idempotency-Key`，锁定范围后重算令牌并原子发布全部目标草稿，同时保留逐账单 `parking_bill.issued` Outbox。

批次改造新增接口与字段：

- `GET/POST /api/v1/rooms/{room_id}/communications` 与 `DELETE /api/v1/rooms/{room_id}/communications/{log_id}`：沟通记录独立成表，按条新增与软删，不再拼进 `rooms.owner_voice` 的 500 字字段。读需 `building.read`，写删需 `building.write`，写操作要求 UUID `Idempotency-Key`。
- `POST /api/v1/rooms/{room_id}/actions/settle-arrears`：按户号一次性结清全部欠费（可跨年）。不传 `amount` 表示全部欠费；按账期从早到晚分配；`proof_files` 与账单顺序一一对应，每张账单各带一份凭证；返回 `batch_id` 与逐账单明细。要求 `property_fee.record` 与 UUID `Idempotency-Key`。
- `PATCH /api/v1/rooms/{room_id}` 新增 `display_name`：显示名允许用户自定义，留空时按「楼层-房号」自动生成。
- `POST /api/v1/billing/property-bills/actions/generate` 新增 `conflict_policy`：`abort`（默认整批回滚）、`skip`（跳过已有月份，返回 `skipped_count` / `skipped_periods`）、`overwrite`（旧账单置 void 后重建，返回 `voided_count`；已有实缴须先冲正）。
- `POST /api/v1/groups` 新增 `community_id`：群组归属小区，跨租户返回 404。
- 主体接口新增 `id_card`（请求）与 `display_id_card` / `full_id_card`（响应）：身份证按 GB 11643-1999 校验后加密存储，默认只返回脱敏值，明文需 `include_sensitive=true` 且调用者有 `building.write`。