# FastAPI 后端

## 本地启动

```bash
uv sync --frozen
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

本地默认 `LOG_FORMAT=console`、`OTEL_ENABLED=false`。staging/production 必须使用 JSON stdout 日志；OTLP traces/metrics 是可选增强能力，但启用时必须配置完整 HTTPS endpoint 并通过安全预检。微信 code2session 采用手工安全 span，禁止启用会采集完整 query URL 的通用 HTTP 客户端自动 instrumentation。完整接入与告警验收见 `deploy/self-hosted/OBSERVABILITY.md`。

当前提供工程入口、统一响应、request ID、错误处理、健康探针和首个身份/组织数据库迁移：

- `GET /api/v1/health/live`
- `GET /api/v1/health/ready`
- `GET /api/v1/health/outbox`（要求 `X-Operator-Token`）
- `GET /api/v1/health/runtime`（要求 `X-Operator-Token`）
- `POST /api/v1/auth/wechat/login`
- `GET /api/v1/auth/session`
- `GET /api/v1/auth/session/scopes`
- `POST /api/v1/auth/session/scope`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`

成功响应使用 `{ data, meta.request_id }`，错误响应使用 `{ error }`；响应头同时返回 `X-Request-ID`。

## H5 本地跨域

开发环境默认允许以下 uni-app H5 来源访问 API：

- `http://127.0.0.1:4174`
- `http://localhost:4174`

其他环境默认不开放跨域。需要部署独立 H5 域名时，通过未提交的环境变量显式配置 JSON 数组，例如：

```bash
export CORS_ALLOWED_ORIGINS='["https://property.example.com"]'
```

不要使用 `*` 放开生产来源。微信小程序请求不依赖浏览器 CORS，但仍需在微信公众平台配置合法 HTTPS 请求域名。

本地真实 H5 登录统一使用仓库脚本：

```bash
./scripts/start-h5-local.sh
```

脚本只连接明确命名的本地 PostgreSQL 容器和固定专用库 `property_parking_h5_demo`，从 macOS Keychain 读取已有开发密钥，先迁移、幂等写入演示数据并构建统计投影，再开启 development-only 身份 Provider，同时启动 API、H5、Outbox worker 和 Statistics worker。它不会打印数据库密码、会话 token 或密钥。`WECHAT_AUTH_MODE=development_persona` 仅允许 `development`；测试环境必须使用隔离 HTTPS Mock，预发布/生产仅允许 `official`。

seed 还包含 `new_owner`、`new_member`、`new_team_member` 三个未绑定开发身份，以及过期、撤销、用尽三类受保护邀请码案例，用于真实验收首次创建物业、普通邀请成员闭环、群组邀请与 TEAM_SET 会话失效。邀请码明文只写入被 Git 忽略的本地 manifest。

需要清空并重建演示库时运行：

```bash
./scripts/reset-h5-demo.sh
```

该脚本只允许删除并重建固定本地演示库，随后生成 `backend/.data/h5-demo-manifest.json`。服务启动后，运行 `./scripts/smoke-h5-real.sh` 可执行不拦截业务接口的真实 H5 认证 smoke。

导出或检查 OpenAPI 契约：

```bash
uv run python scripts/export_openapi.py
uv run python scripts/export_openapi.py --check
```

OpenAPI 的每个业务 operation 还包含 `x-security-contract`，用于静态检查 access model、permission/entitlement/scope、幂等、审计、越权 404 与禁止自动写重放。应用创建时会递归扫描 FastAPI 惰性 router 树；未知路由或无显式豁免的非幂等 mutation 直接失败。

## 微信内容安全验证

发布环境启用群聊时必须配置：

```bash
WECHAT_CONTENT_SECURITY_ENABLED=true
WECHAT_CONTENT_SECURITY_IMAGE_MODE=async
WECHAT_MESSAGE_PUSH_TOKEN=<微信后台消息推送 Token>
WECHAT_MESSAGE_PUSH_ENCODING_AES_KEY=<可选，43 字符安全模式密钥>
PUBLIC_API_BASE_URL=https://api.example.com
```

微信公众平台的消息推送 URL 配置为：

```text
https://api.example.com/api/v1/chat/wechat/media-check
```

用当前环境做一次真实接口连通性验证（只输出状态码、errcode/suggest/label 和 trace_id，不打印 AppSecret、access_token、openid 或正文）：

```bash
cd backend
uv run python scripts/verify_wechat_content_security.py
# 文本接口要求真实 openid 时：
uv run python scripts/verify_wechat_content_security.py --openid <测试用户 openid>
```

如果 token 返回 `40125 invalid appsecret`，替换当前环境的 `WECHAT_APP_SECRET` 为小程序后台当前值后再跑；`mediaCheckAsync` 还需要图片 URL 能被微信服务器访问。回调签名/AES 解密由自动化测试覆盖，真实回调需在微信后台保存 URL 后由微信触发。

## 本地 PostgreSQL

仓库只提供 Compose 配置，不会自动启动数据库。先在本地 shell 设置临时开发密码：

```bash
export POSTGRES_PASSWORD='<your-local-development-password>'
docker compose -f ../compose.yaml up -d postgres
```

然后将 `DATABASE_URL` 放入当前 shell 或未提交的 `backend/.env`，执行：

```bash
uv run alembic upgrade head
uv run alembic current
uv run alembic check
```

不要把密码写入 README、`.env.example`、Git 或验收日志。`downgrade base` 只用于经过批准的本地/测试空库回滚验证，不能直接用于生产。

当前迁移链从 `20260804_0001` 推进到 `20260814_0030`，已经创建：

- `user_profiles`、`tenants`、`communities`
- `roles`、`permissions`、`role_permissions`
- `groups`、`group_members`
- `sessions`、`privacy_consents`
- `plans`、`subscriptions`、`idempotency_records`
- `invitations`
- `audit_logs`、`outbox_events`、`notifications`、`statistics_monthly_snapshots`、`outbox_worker_heartbeats`
- `buildings`、`building_units`、`building_floors`、`rooms`
- `subjects`、`subject_contacts`、`room_subject_bindings`
- `vehicles`、`room_vehicle_bindings`
- `property_fee_bills`、`payments`
- `shops`、`shop_subject_bindings`
- `files`、`file_bindings`
- `rate_limit_buckets`、`data_import_jobs`
- `utility_meters`、`utility_meter_replacements`、`utility_records`

初始迁移写入 13 项权限、8 个系统角色和 104 条默认角色权限快照；`20260816_0033` 增加 `community.manage`，`20260816_0034` 增加三项户号特征权限、结构化特征事实和统计投影，当前为 17 项权限和 136 条系统角色权限快照。跨租户小区/群组/会话、邀请、审计、Outbox、楼栋、单元、实际楼层、户号、人员、车辆、物业费和户号特征由复合外键或触发器拒绝；审计表为 append-only。

`20260813_0016` 补全 `TRIAL` 并种入 `BASIC`、`PROFESSIONAL` 的服务端价格和七项标准权益；已存在的试用订阅同步保存完整权益快照。`20260813_0018` 建立商铺台账，`20260813_0019` 增加商铺主体关系并以通用 `files` / `file_bindings` 取代独立缴费凭证表。

## 套餐、订阅与权益 API

- `GET /api/v1/plans`：登录用户读取当前服务端套餐目录、价格、试用天数和标准权益。
- `GET /api/v1/subscription/current`：已绑定小区的有效成员读取当前租户订阅周期、实时状态、剩余天数和访问模式。
- `GET /api/v1/entitlements/current`：读取开通时权益快照，并返回每项 `available` 与 `write_allowed`。

目录始终读取最新 Plan；当前租户始终读取 Subscription 快照。状态按请求时间归一化为 `trial|active|grace|cancelled|expired`，过期为 `read_only`。Night 10 不提供购买、续费、退款或后台改价写接口。

## 楼栋、单元和户号 API

Building Generation V2 已开放：

- `GET /api/v1/buildings`：要求 `building.read`，返回当前小区楼栋及实际户号数量。
- `POST /api/v1/buildings/actions/preview`：校验全楼/单元默认、跳过楼层、特殊楼层和明确房号，返回逐单元、逐楼层、逐房号最终结构与 `preview_fingerprint`。
- `POST /api/v1/buildings`：要求 `building.write`、UUID `Idempotency-Key` 和服务端预览指纹，在同一事务创建楼栋、单元、实际楼层、户号、审计、幂等结果和 pending Outbox。
- `GET /api/v1/buildings/{building_id}`：要求 `building.read`，返回生成配置和单元户数摘要；跨租户/小区按 404 处理。

生成合同使用 `default_rooms_per_floor`、`units[].default_rooms_per_floor`、`skipped_floors` 和 `floor_overrides`；0 户的避难/设备/大堂层仍写入 `building_floors`。楼栋编辑、启停归档恢复、删除/重生成保护、真实户号网格和户号详情均已实现。

## 身份与会话安全核心

Phase 1E-A 提供尚未暴露为 HTTP API 的安全核心：

- openid/unionid 使用 HMAC-SHA256 做确定性查找哈希，使用 Fernet 认证加密保存密文。
- access/refresh token 使用 `secrets` 生成，原值只在签发结果中出现一次，数据库仅保存带密钥 HMAC。
- active、expired、revoked 会话按服务端时间判定；用户 disabled/deleted 后不能认证或签发新会话。
- repository 不自动 commit，身份创建、协议同意和会话签发可在后续 API 中纳入单一事务。

需要以下三个彼此独立、至少 32 字节的 Secret Manager 配置：

- `IDENTITY_HASH_KEY`
- `IDENTITY_ENCRYPTION_KEY`
- `SESSION_TOKEN_HASH_KEY`
- `SUBJECT_DATA_KEY`
- `VEHICLE_DATA_KEY`

缺少或过短时安全组件默认拒绝启动。不得把这些值提交到 Git；`.env.example` 只提供无效占位符。

## Subject 与 Vehicle API

- `GET/POST /api/v1/rooms/{room_id}/subjects`、`PATCH/DELETE /api/v1/rooms/{room_id}/subjects/{binding_id}` 维护户号主体关系。
- `GET/PATCH /api/v1/subjects/{subject_id}` 维护当前小区可见 Subject；敏感详情额外要求 `building.write`。
- `POST /api/v1/subjects/actions/search` 按名称模糊查询，或按完整手机号、统一社会信用代码执行 HMAC 精确查询。
- `GET/POST /api/v1/rooms/{room_id}/vehicles` 读取或创建/复用户号车辆关系。
- `DELETE /api/v1/rooms/{room_id}/vehicles/{binding_id}` 以 version 和原因停用关系并保留历史。

Subject 支持 `individual|organization`。自然人填写姓名；企业填写企业名称和统一社会信用代码。户号关系为 `primary_owner/co_owner/tenant/operator/user/contact`，企业经营者不会自动成为产权人。手机号、统一社会信用代码和车牌只在请求边界出现明文，数据库保存域分离 HMAC 与认证密文。列表默认返回掩码；完整字段必须显式请求且通过写权限校验。审计、Outbox、幂等记录和验收证据禁止保存完整手机号、信用代码、车牌和备注。

## 户号水电 API

- `GET/POST /api/v1/rooms/{room_id}/utility-meters` 查询或登记当前水表/电表。
- `GET/POST /api/v1/rooms/{room_id}/utility-records` 查询或录入月度读数草稿。
- `PATCH /api/v1/utility-records/{record_id}` 编辑未发布读数。
- `POST /api/v1/utility-records/{record_id}/actions/calculate|issue|void|correct` 计算、发布、作废或创建更正草稿。
- `POST /api/v1/utility-meters/{meter_id}/actions/set-kind` 设置在用表计的计费类型，不换表、不改历史账单。
- `POST /api/v1/utility-meters/{meter_id}/actions/replace` 原子停用旧表、登记换表历史并创建新表。

查询要求 `building.read`，写入要求 `utility_fee.write`；所有写入使用 UUID 幂等键和 version。当前只支持住宅户号，已发布记录通过 `corrected + supersedes_id` 保留更正链，商铺/车位表计和水电收款留待后续专业切片。

登录接口要求同时提交微信临时 code 和精确版本的隐私同意。身份、同意与初始会话在一个事务内完成；重复登录复用用户和有效同意，但每次签发不同 token。生产 Provider 已通过 `WechatCode2SessionProvider` 实现 HTTPS `jscode2session`，仅在服务端同时配置 `WECHAT_APP_ID` 与 `WECHAT_APP_SECRET` 时启用；配置缺失时 `UnavailableWechatAuthProvider` 安全返回 502。开发 persona 只允许 development/test，不能进入 production 构建或运行配置。

初始会话的 `tenant_id/community_id` 均为空。客户端选择作用域时，后端查询 active user、group、group member、community 和 role，再根据 `TENANT_ALL`、`COMMUNITY_SET` 或群组主小区计算 grant。refresh 采用 token rotation：同一事务撤销旧会话并创建保留已验证作用域的新会话；成员被 suspend/remove 后，旧 access 和 refresh 均不再可用。

`GET /auth/session/scopes` 使用相同成员与数据范围规则计算所有候选租户/小区，并聚合角色和权限。候选结果只用于选择体验；`POST /auth/session/scope` 和后续每次受保护请求仍重新解析数据库事实。

## 租户初始化领域契约

Phase 1F-B-B-A 在 `app/domains/organization/` 定义工作区初始化契约：

- 请求只接受物业组织名称和首个小区名称，不接受客户端 tenant/community UUID。
- 相同用户、幂等键和规范化请求体返回第一次结果；相同键不同请求体冲突。
- 试用天数来自服务端有效 plan，不由客户端或 service 硬编码套餐价格与权益。
- 唯一写边界 `create_atomic_workspace` 必须同时创建租户、小区、负责人组、OWNER/TENANT_ALL 成员和试用订阅，并更新用户默认作用域及当前会话。
- 当前只有 Protocol 与内存测试 fake；fake 不得成为 production adapter。后续可直接在功能分支补充 PostgreSQL 迁移、事务 adapter 和集成测试，但只能在本地或任务专用测试库自动执行；共享或生产数据库迁移仍需审批。

Phase 1I-A 已实现 `app/models/workspace_persistence.py` 和 Alembic `20260806_0002`：

- `plans`：服务端套餐配置与 30 天 `TRIAL` 种子。
- `subscriptions`：租户套餐周期、来源和权益快照，同租户只允许一个当前有效订阅。
- `idempotency_records`：工作区初始化请求指纹、状态和响应摘要，按用户/动作/幂等键唯一。
- 已在任务专用 PostgreSQL 完成 upgrade/downgrade/upgrade。

Phase 1I-B 已实现 `PostgresWorkspaceInitializationGateway`：

- 使用数据库行锁验证 active user、current session、系统 OWNER 角色和 active TRIAL plan。
- 按外键顺序原子创建租户、小区、负责人组、成员、订阅、幂等结果、AuditLog 和 pending Outbox。
- 同时更新用户默认 tenant/community 和当前 session scope。
- 相同幂等键同请求重放首次结果；请求指纹变化时冲突。
- 无效 session 或任一步失败全部 rollback；同一用户并发初始化只允许一次成功。
- HTTP 层通过 Phase 1I-C 独立切片接入。

首次工作台入口使用 `POST /api/v1/tenants/bootstrap`，在同一事务中额外创建首栋楼、单元、楼层和房号；请求体的 `first_building` 直接复用楼栋生成规则，避难层保留楼层但不生成房号，剔除层/房号不会进入后续账单范围。幂等指纹覆盖完整工作区和首栋楼请求，任一步失败全部 rollback。已有 `POST /api/v1/tenants` 仍只处理独立工作区初始化，前端首屏不再串联两个保存请求。

## 邀请码持久化

Phase 1J-A 新增 `invitations` 模型和 Alembic revision `20260806_0003`：

- 只持久化 64 位 `code_hash`，不长期保存 6 位邀请码明文。
- 邀请绑定同租户群组、默认角色、创建人、过期时间和最多 20 次使用限制。
- 数据库约束状态与计数、撤销时间/撤销人一致。
- 复合外键拒绝跨租户群组，触发器拒绝跨租户自定义角色。
- Phase 1J-B/C 再接入服务端密钥 HMAC、`member.manage`、行锁原子计数、限流和 API。

Phase 1J-B 已完成事务层：

- `INVITATION_CODE_KEY` 通过域分离派生 HMAC 和 Fernet 密钥；邀请码明文只存在于创建响应和内存 `SecretStr`。
- 创建重放从 `idempotency_records.response_json` 的认证密文恢复原邀请码，数据库和普通日志不保存明文。
- 创建和撤销重新验证当前 scoped session、目标群组和 `member.manage`。
- 接受邀请码锁定 invitation 行，原子创建 `SECURITY_CLEANER/COMMUNITY_SET` 成员、增加使用次数、更新用户默认作用域并绑定当前 session。
- 过期、撤销、用尽、已有成员、无效 session 和并发超限均在提交前拒绝或完整回滚。
- HTTP API、限流和稳定错误映射由 Phase 1J-C 接入。

Phase 1J-C 已开放邀请 HTTP 契约：

- `POST /api/v1/invites`：`member.manage` 创建邀请码，201 返回一次展示 code。
- `DELETE /api/v1/invites/{invitation_id}`：`member.manage` 撤销 active 邀请。
- `POST /api/v1/invites/actions/accept`：有效登录用户原子加入并返回服务端 tenant/community/role。
- 所有写请求要求 UUID `Idempotency-Key`，稳定映射 400/401/403/404/409/503。
- pytest 真实 PostgreSQL ASGI 场景记录 18 次请求，邀请码明文、token 和微信 code 均脱敏。

## 自定义角色与服务端 SELF 范围

Night 11 新增 `GET/POST /api/v1/roles`、复制、PATCH 和停用动作。仅租户 OWNER 且当前订阅包含 `custom_rbac.enabled` 时可管理；系统角色只读，OWNER 不可复制，租户 active 角色名称唯一。所有写操作要求与服务端当前目录完全一致的 14 项权限快照、原因、UUID 幂等键和版本，并与审计、Outbox、引用成员 Session 撤销同事务提交。

成员数据范围正式支持 `TENANT_ALL`、`COMMUNITY_SET`、`BUILDING_SET` 和 `SELF`。`SELF` 通过 `user_subject_bindings` 关联 active Subject，再读取 active `room_subject_bindings`；客户端 room ID 不参与授权。`TEAM_SET` 在没有真实班组资产映射前继续安全拒绝，不进入 H5 选项。

## 审计、动作幂等与 Outbox

`app/models/audit_outbox.py` 和 Alembic `20260806_0004` 建立治理事实：

- `audit_logs` 只允许追加，UPDATE/DELETE 由 PostgreSQL trigger 拒绝。
- actor member 必须与审计 tenant 和 actor user 匹配，community 不能跨 tenant。
- `idempotency_records` 增加 SHA-256 形状请求指纹、有效期和完整资源引用约束。
- `outbox_events` 支持去重、pending/processing/published/failed/dead letter 状态、worker 锁、重试次数和发布时间。
- 审计查询、事务 adapter、Outbox worker、通知/统计投影、运行健康和人工死信重放均已接入。

`PostgresGovernedActionGateway` 由业务仓储调用：gateway 锁定 active actor、复核 active tenant 和同租户有效成员，并在同一事务完成 mutation、审计、成功幂等结果和 pending Outbox。相同请求重放不重复 mutation；指纹变化、版本冲突、异常或敏感 payload 全部拒绝并回滚。失败事务不另起第二次提交伪造审计成功事实；拒绝与冲突使用低基数运行指标观测。

Night 8 已补齐 Outbox 运行闭环，worker 作为独立进程启动：

```bash
uv run python -m app.worker
```

worker 使用 PostgreSQL `FOR UPDATE SKIP LOCKED` 抢占到期事件，失败采用指数退避，达到上限后进入 `dead_letter`；陈旧 `processing` 锁可以回收。站内通知与 `published` 标记在同一 worker 事务中完成，不会回滚已提交的原业务事务。统计查询直接读取领域表与月度快照，不再写入统计失效队列。`GET /api/v1/health/outbox` 返回聚合积压、失败、死信、陈旧锁、最老事件年龄和最近心跳，不返回事件 payload 或租户明细。

死信人工重放只开放服务器 CLI，不提供浏览器或公网 API。命令默认只预演；真实执行必须指定单个事件 UUID、受限原因代码和预演返回的期望版本。服务只接受 `dead_letter`，重置尝试次数后重新进入 pending，并保留不含 payload 的重放元数据：

```bash
uv run python -m app.outbox_replay \
  --event-id 00000000-0000-0000-0000-000000000000 \
  --reason projection.fixed

uv run python -m app.outbox_replay \
  --event-id 00000000-0000-0000-0000-000000000000 \
  --reason projection.fixed \
  --execute \
  --expected-version 3
```

导出使用独立进程，不能与 API 或 Outbox 共用运行循环：

```bash
uv run python -m app.export_worker
```

Export worker 单并发运行，数据库按 1,000 行批次流式读取并直接写临时 CSV，成功后原子提交。默认硬上限为 100 万行和 512MiB；每用户、每租户最多 1 个运行任务，每租户最多 10 个排队任务，资源超限不会自动或手动重试。

统计查询不运行专用 worker；月度快照由受控的 `app.commands_capture_statistics_snapshots` 命令在月末生成，查询接口只读快照和当前领域表。Outbox 与 Export 仍分别作为独立进程运行。

两个常驻 worker 都由独立后台协程每 5 秒刷新容器内 liveness 文件；Compose 每 10 秒检查一次，超过 20 秒未刷新即标记 unhealthy。该心跳只判断事件循环是否仍推进，数据库队列、失败和延迟状态仍由受 operator token 保护的 `/health/outbox` 与 `/health/runtime` 判断。

数据库运行时按 `api/outbox/export` 拆为三个角色，统计查询复用 API 连接池，默认连接总上限 16。每个角色具有独立 pool size、overflow、pool timeout、statement timeout 和 PostgreSQL `application_name`，全局连接同时启用 connect、lock、idle-in-transaction timeout。生产和预发布必须配置至少 32 字符的 `OPERATOR_HEALTH_TOKEN`，用户登录 token 不能访问详细健康接口。

所有持续增长的列表使用 `items/next_cursor/has_more` seek 分页，默认 20、最大 50。游标签名绑定筛选条件，主体/车辆敏感搜索只使用受保护哈希参与签名；旧 `page/total` 字段已经删除。

## 创建物业 API

`POST /api/v1/tenants` 要求：

- `Authorization: Bearer <access-token>` 来自未失效的当前 session。
- `Idempotency-Key` 为 UUID。
- 请求体只包含 `tenant_name` 和 `community_name`，不接受客户端 tenant/community UUID。
- 成功返回 201 和 tenant、community、group、membership、subscription、试用期及 replay 标记。
- 相同键同请求返回首次结果；相同键不同请求或已初始化用户返回 409。
- API 自动验收凭证位于 `harness/evidence/runs/PHASE-1I-C/api/API验收记录.md`。
