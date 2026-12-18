---
id: wechat-miniapp-permission-management
title: 微信小程序权限管理现状
type: status
status: active
owner: property-parking
canonical_for: wechat-miniapp-permission-management
created_at: 2026-08-31
updated_at: 2026-08-31
---

# 微信小程序权限管理现状

## 1. 结论摘要

当前小程序权限不是单一 RBAC，而是多层联合裁决：

```text
微信身份
  -> 有效 Session
  -> 当前租户/小区作用域
  -> 套餐 entitlement
  -> 角色与细粒度 permission
  -> ResourceScope 数据范围
  -> 资源状态与高风险动作校验
```

后端是最终安全边界。前端页面守卫、按钮隐藏和 capability 快照只负责减少误操作、改善提示，不能替代后端鉴权。

当前实现基线如下：

- 8 个系统角色、17 个可配置细粒度权限；物业费、商铺费、车位费登记是服务端派生权限。
- 运行时授权裁决器的核心阶段为 `scope_binding → entitlement → permission → resource_scope`。
- Session 默认 access token 有效期 15 分钟，refresh token 有效期 7 天；refresh 会轮换 token。
- 最近一次 staging 微信构建已验证为 staging 环境、HTTPS API、微信登录开关开启；真实微信客户端登录仍未在本轮完成。
- 运行时 `create_app().openapi()` 生成 213 个 operation 和 213 份安全合同；仓库静态 `openapi/openapi.json` 统计为 250 个 operation，存在同步漂移风险。

## 2. 范围与事实状态

本文梳理当前源码、权限矩阵、接口设计、运行时安全合同、前端请求层和自动化测试，不修改权限规则或生产配置。

事实状态使用以下标记：

| 标记 | 含义 |
|---|---|
| `verified` | 已从当前源码、运行时输出或本轮实际测试观察到 |
| `inference` | 根据多个已验证事实作出的合理归纳，仍应在联调中复核 |
| `unverified` | 本轮未执行，不能当作已生效行为 |
| `unknown` | 当前资料不足，不能安全推断 |

主要事实源：

- `02-角色权限矩阵.md`
- `04-前端技术架构.md`
- `05-后端接口设计.md`
- `07-验收标准.md`
- `backend/app/domains/authorization_matrix.py`
- `backend/app/domains/authorization.py`
- `backend/app/domains/organization/resource_scope.py`
- `backend/app/api/security_contract.py`
- `backend/app/api/v1/auth.py`
- `frontend/src/services/auth.ts`
- `frontend/src/services/wechat.ts`
- `frontend/src/stores/session.ts`
- `frontend/src/stores/scope.ts`
- `frontend/src/api/request.ts`
- `frontend/src/api/policy.ts`

## 3. 权限分层架构

| 层 | 解决的问题 | 当前实现 | 失败时的典型结果 |
|---|---|---|---|
| 微信身份 | 用户是谁 | `uni.login({ provider: "weixin" })`，服务端向微信换取身份 | 登录凭证无效为 400；上游不可用为 502 |
| Session | 当前请求是否有有效会话 | access/refresh token、Session 状态、用户状态、过期时间 | 401 `AUTH_REQUIRED` |
| 作用域绑定 | 当前请求在哪个租户/小区内执行 | Session 中的 `tenant_id`、`community_id`，由服务端 grant 校验 | 403 `PERMISSION_DENIED` 或要求选择小区 |
| 套餐 entitlement | 租户是否购买了该能力，当前是否允许写入 | `CurrentEntitlementsData`，区分 `available` 与 `write_allowed` | 403 `ENTITLEMENT_REQUIRED` |
| 角色 permission | 当前角色能否执行动作 | 系统角色、自定义权限、派生费用权限 | 403 `PERMISSION_DENIED` |
| ResourceScope | 能操作哪些楼栋、户号、商铺、车位台账 | `ResourceScope` 合并多条成员关系后的资源集合 | 对象越权通常为 404 |
| 资源状态 | 资源当前状态是否允许该动作 | 领域服务和仓储的状态/版本/关系校验 | 400/409，按业务合同返回 |
| 微信端能力 | 当前编译目标是否具备微信登录等平台能力 | uni-app 条件编译和 `VITE_WECHAT_LOGIN_ENABLED` | 前端能力不可用提示，不构成后端授权 |

### 3.1 服务端裁决顺序

`authorize_context()` 先从当前 Session 取得服务端订阅快照，再进入 `authorize_scoped_action()`：

1. 必须存在有效租户、小区和成员 grant（`scope_binding`）。
2. 若合同声明 entitlement，则检查套餐是否 `available`；写操作还必须 `write_allowed`（`entitlement`）。
3. 检查 permission 是否在 grant 中，且能解析出承担该权限的成员（`permission`）。
4. 检查该 permission 的 `ResourceScope`，必要时要求完整小区范围（`resource_scope`）。
5. 通过授权后，才进入资源存在性、状态、版本、幂等和业务规则检查。

拒绝详情仅包含受控的 `authorization_stage`、`permission_code`、`entitlement_code`（如有）和 `reason`，不回显请求正文或敏感资料。

## 4. 微信登录、隐私同意与 Session 生命周期

### 4.1 登录流程

1. 登录页要求用户勾选当前隐私政策和服务条款版本。
2. 小程序调用 `requestWechatLoginCode()`，内部使用 `uni.login` 的微信 provider 获取一次性临时代码。
3. 前端调用 `POST /api/v1/auth/wechat/login`，请求体包含 `code` 和 `privacy_consent`。
4. 后端 `WechatAuthProvider` 调用微信 `jscode2session`，将 openid/unionid 映射为受保护的用户身份。
5. 后端在同一事务中解析或创建 active 用户、记录隐私同意、签发无作用域 Session。
6. 前端保存 access token 到内存，保存 refresh token 及过期时间到最小化的会话存储，然后清空旧作用域并尝试恢复最近使用的小区。

当前隐私同意的运行时事实是：同意记录由 `/auth/wechat/login` 一起写入。设计文档中列出的 `/auth/privacy-consents` 与 `/auth/privacy-consents/current` 当前没有运行时路由，见第 13 节差异清单。

### 4.2 Token 与 Session

- access token 默认有效期：15 分钟（`SessionTokenManager`）。
- refresh token 默认有效期：7 天。
- 服务端数据库只保存 token hash，不保存明文 token。
- refresh token 使用轮换流程；旧 token/session 不能继续使用，自动化 API 测试已覆盖该行为。
- Session 必须处于 active、未过期，且关联用户必须 active 且未删除。
- 登录后的初始 Session 可以没有租户/小区作用域；业务页需要先绑定有效作用域。
- 退出登录调用 `POST /auth/logout`，服务端撤销 Session；前端无论请求是否成功，都会清理本地 Session、scope 和 refresh 记录。

### 4.3 H5 开发登录边界

H5 开发登录是独立的开发/测试能力，不是小程序生产登录替代品：

- 前端只在 H5 条件编译、`VITE_APP_ENV=development` 且 `VITE_H5_DEV_LOGIN_ENABLED=true` 时加载开发登录面板。
- 后端开发身份 provider 只允许 loopback 网络标识访问。
- staging/production 不允许开启后端 H5 开发身份认证配置。
- 本轮只验证了源码和测试开关逻辑，未把 H5 开发登录当作真实微信登录证据。

## 5. 租户、小区与作用域切换

### 5.1 可用作用域与绑定

- `GET /api/v1/auth/session/scopes` 返回当前用户可绑定的租户/小区、名称、时区、角色代码和权限集合。
- `POST /api/v1/auth/session/scope` 只接受服务端已经解析出的有效 grant；客户端提交的 `tenant_id`、`community_id` 不能直接获得权限。
- 绑定成功后，Session 写入当前租户/小区并递增版本；前端同步业务时区、业务日期、角色和权限快照。
- 没有 active scope 的页面由 `useProtectedPage` 重定向到 `/pages/onboarding/scopes/index`；没有有效 Session 则重定向到登录页。

### 5.2 ScopeAccessRepository 的裁剪规则

`ScopeAccessRepository.resolve()` 会过滤以下无效对象：

- inactive 或已删除的租户、小区、群组、成员和角色；
- 不属于当前用户、当前租户或当前小区的成员关系；
- 失效的角色权限和资源映射。

同一用户通过多条有效成员关系获得同一权限时，服务端合并角色、权限和资源范围，并记录该权限对应的承担成员 ID。前端只消费聚合结果，不自行合并成员关系。

## 6. 角色与细粒度权限

### 6.1 8 个系统角色

| 角色代码 | 名称 | 默认职责 | 默认数据范围 |
|---|---|---|---|
| `OWNER` | 负责人 | 租户所有权、套餐、成员和全部权限 | 当前租户全部小区 |
| `GENERAL_MANAGER` | 总经理 | 经营管理、统计和重要业务 | 授权的全部小区 |
| `MANAGER` | 经理 | 楼栋、商铺、车位和费用管理 | 指定小区/楼栋 |
| `CLERK` | 文员 | 资料维护、费用登记、统计查看 | 指定小区/楼栋 |
| `ACCOUNTANT` | 会计 | 费用查看、登记、导出和对账 | 指定小区 |
| `SECURITY_CLEANER` | 保洁/保安 | 基础资产和必要联系人只读查询 | 指定小区/班组 |
| `UTILITY_WORKER` | 水电工 | 水电读数、费用登记及相关资产查看 | 指定小区/楼栋 |
| `RESIDENT` | 业主 | 查看本人绑定资产、账单、消息和资料 | 仅本人数据 |

负责人不能被普通成员删除或降级；所有权转移需要独立流程。

### 6.2 17 个可配置权限

| 权限代码 | 名称 | 风险 | 典型动作 | entitlement |
|---|---|---|---|---|
| `community.manage` | 小区管理 | 高 | 新增、编辑、启停和受控删除小区 | `building.enabled` |
| `building.read` | 楼栋查看 | 低 | 查看楼栋、单元、户号 | `building.enabled` |
| `building.write` | 楼栋编辑 | 中 | 新建、修改楼栋和户号 | `building.enabled` |
| `room_feature.read` | 户号特征查看 | 中 | 查看结构化居住特征和网格摘要 | `building.enabled` |
| `room_feature.write` | 户号特征编辑 | 高 | 登记、核实和修改敏感居住特征 | `building.enabled` |
| `room_feature.statistics` | 户号特征统计 | 高 | 聚合统计和受控户号下钻 | `building.enabled` |
| `building.delete` | 楼栋删除 | 高 | 删除楼栋/户号 | `building.enabled` |
| `parking.read` | 车位查看 | 低 | 查看台账、布局、车位和车辆 | `parking.enabled` |
| `parking.write` | 车位编辑 | 中 | 新建台账、修改车位和绑定车辆 | `parking.enabled` |
| `parking.delete` | 车位删除 | 高 | 删除台账/车位 | `parking.enabled` |
| `shop.read` | 商铺查看 | 低 | 查看商铺、业主和缴费 | `shop.enabled` |
| `shop.write` | 商铺编辑 | 中 | 新建、修改商铺和绑定业主 | `shop.enabled` |
| `shop.delete` | 商铺删除 | 高 | 删除商铺 | `shop.enabled` |
| `statistics.read` | 统计查看 | 中 | 查看统计卡片、趋势和明细 | `building.enabled` |
| `export.execute` | Excel 导出 | 高 | 创建和下载导出任务 | `export.enabled` |
| `utility_fee.write` | 水电费登记 | 高 | 读数、费用、缴费和更正 | `building.enabled` |
| `member.manage` | 成员管理 | 高 | 邀请、移除、禁用、分配角色 | `building.enabled` |

### 6.3 系统角色默认权限集合

以下集合来自运行时事实源 `authorization_matrix.py`，自定义角色不能通过前端猜测权限键集合：

| 角色 | 默认权限 |
|---|---|
| `OWNER` | 17 项全部权限 |
| `GENERAL_MANAGER` | `community.manage`, `building.read`, `building.write`, `parking.read`, `parking.write`, `shop.read`, `shop.write`, `statistics.read`, `export.execute`, `utility_fee.write` |
| `MANAGER` | `building.read`, `building.write`, `parking.read`, `parking.write`, `shop.read`, `shop.write`, `statistics.read`, `utility_fee.write` |
| `CLERK` | `building.read`, `building.write`, `parking.read`, `shop.read`, `statistics.read`, `utility_fee.write` |
| `ACCOUNTANT` | `building.read`, `parking.read`, `shop.read`, `statistics.read`, `export.execute`, `utility_fee.write` |
| `SECURITY_CLEANER` | `building.read`, `parking.read`, `shop.read` |
| `UTILITY_WORKER` | `building.read`, `parking.read`, `shop.read`, `statistics.read`, `utility_fee.write` |
| `RESIDENT` | `building.read`, `parking.read`, `shop.read`, `statistics.read` |

### 6.4 派生费用权限

下列权限不是可配置的 17 项，而是服务端根据角色派生：

- `property_fee.record`
- `shop_fee.record`
- `parking_fee.record`

默认授予 `OWNER`、`GENERAL_MANAGER`、`MANAGER`、`CLERK`、`ACCOUNTANT`。保洁/保安、水电工和业主默认没有这些费用登记权限。会计拥有费用登记能力，不因此获得楼栋、商铺或车位资产编辑能力。

## 7. ResourceScope 数据范围

### 7.1 业务范围类型

| 类型 | 含义 | 典型角色 |
|---|---|---|
| `TENANT_ALL` | 当前租户全部小区资源 | 负责人 |
| `COMMUNITY_SET` | 被授权的小区集合；覆盖当前小区时可视为全小区 | 总经理、会计等 |
| `BUILDING_SET` | 指定楼栋集合 | 经理、文员、水电工 |
| `TEAM_SET` | 班组负责范围 | 保洁/保安；当前需有群组到资产映射 |
| `SELF` | 用户本人绑定的户号/资产 | 业主 |

### 7.2 代码层资源集合

`ResourceScope` 目前可承载：

- `all_resources`
- `building_ids`
- `shop_building_ids`
- `room_ids`
- `room_building_ids`
- `shop_ids`
- `parking_ledger_ids`

`BUILDING_SET` 会同时形成楼栋和商铺所在楼栋范围；`SELF` 由用户主体绑定转换为 room 范围；`TEAM_SET` 在没有正式群组资源映射时解析为空范围，不应被当作“默认全量”。多个成员关系合并时取并集，任一关系拥有全量资源则结果为全量。

### 7.3 对象可见性

带资源 ID 的 scoped RBAC 路由通常将跨租户、跨小区或超出 ResourceScope 的对象视为不存在，返回 404 `not_found`，以减少资源存在性泄漏。需要完整小区范围的创建操作（例如创建楼栋、小区级导入）若只有局部楼栋范围，会在授权阶段返回 403。

## 8. 套餐 entitlement 与过期策略

### 8.1 当前套餐与权益码

当前种子套餐为 `TRIAL`、`BASIC`、`PROFESSIONAL`（前端展示代码为 `trial`、`basic`、`professional`）。核心权益码包括：

- `building.enabled`
- `shop.enabled`
- `parking.enabled`
- `export.enabled`
- `custom_rbac.enabled`
- 成员上限和数据量上限等限制项

套餐基线：试用版开放完整能力但有限制；基础版不含商铺、车位、导出和自定义 RBAC；专业版开放完整业务能力并允许配置上限。最终判断以服务端 Subscription 快照和当前 Plan 目录为准。

### 8.2 订阅状态与读写模式

当前订阅状态包括 `trial`、`active`、`grace`、`cancelled`、`expired`。`expired` 时：

- 读取通常仍可用（`entitlement_available=true`）；
- 写操作需要 `write_allowed=true`，因此通常转为只读；
- 前端个人中心将状态区分为“角色未授权”“套餐未开通”“只读受限”，避免把套餐问题误报为角色问题。

### 8.3 权限与套餐必须同时通过

拥有 permission 不等于拥有功能。例如：

- 有 `parking.write` 但套餐没有 `parking.enabled`，仍不能编辑车位；
- 有 `export.execute` 但套餐没有 `export.enabled`，仍不能创建或下载导出；
- 套餐包含能力但角色没有 permission，仍返回 `PERMISSION_DENIED`。

## 9. 后端 SecurityContract 与接口模块映射

每个运行时 OpenAPI operation 都由 `security_contract.py` 生成 `x-security-contract`，声明 access model、scope requirement、permission、entitlement、幂等、审计和越权可见性。典型模块如下：

| 模块 | access model | 作用域要求 | 主要权限/权益 |
|---|---|---|---|
| 健康检查 | `public` / `operator_token` | 无 | 公共 live/ready；outbox/runtime 需 operator token |
| 微信登录、刷新 | `credential_exchange` | 无 | provider code 或 refresh token；限流 |
| Session/租户 | `authenticated` | 无或已认证 | 查询/绑定作用域，绑定只接受服务端 grant |
| 小区 | `scoped_rbac` | `FULL_COMMUNITY` | `community.manage` + `building.enabled` |
| 楼栋/户号 | `scoped_rbac` | 创建需全小区，其余 actor scope | `building.read/write/delete` + `building.enabled` |
| 商铺 | `scoped_rbac` | 创建需全小区，其余 actor scope | `shop.read/write/delete` + `shop.enabled` |
| 车位/地图 | `scoped_rbac` | 读 actor scope，写通常需全小区 | `parking.read/write/delete` + `parking.enabled` |
| 账单 | `scoped_rbac` | actor scope | 读取用资产 read；登记用派生费用权限和对应权益 |
| 水电 | `scoped_rbac` | actor scope | 查询资产 read；写入 `utility_fee.write`，权益按资源类型解析 |
| 人员/车辆/户号特征 | `scoped_rbac` | actor scope | `building.read/write` 或 `room_feature.read/write` |
| 统计 | `scoped_rbac` | actor scope | `statistics.read`；含户号特征时追加 `room_feature.statistics` |
| 导出 | `scoped_rbac` | actor scope | `export.execute` + `export.enabled` |
| 导入 | `scoped_rbac` | `FULL_COMMUNITY` | `building.write` + `building.enabled` |
| 成员/邀请 | `scoped_rbac` | active scope | `member.manage` + `building.enabled` |
| 角色/群组 | `scoped_rbac` | active scope | `member.manage` + `custom_rbac.enabled` |
| 业主自有资源 | `scoped_self_resource` | `SELF_ASSETS` | `building.read` + `building.enabled` |
| 个人资料/通知 | `self_resource` | 个人资源 | 只允许访问当前用户资源 |
| 审计 | `scoped_rbac` | active scope | `member.manage` + `building.enabled` |

`permission_resolution` 可为 `fixed`、`query_dependent` 或 `resource_dependent`。例如户号特征 `include_sensitive=true`、统计含户号特征、车位空间写入和跨资产水电接口，都会根据请求参数或资源类型解析权限，而不是只看固定单一权限。

## 10. 前端页面、按钮与请求层门禁

### 10.1 页面入口

大多数业务页通过 `useProtectedPage`：

- 未登录：跳转 `/pages/auth/login/index`；
- 已登录但无当前租户/小区：跳转 `/pages/onboarding/scopes/index`；
- 作用域存在后才执行页面 `onReady` 加载逻辑。

这是导航体验层，后端接口仍会重新计算 Session、grant、entitlement 和 ResourceScope。

### 10.2 能力快照与可见性

前端 scope store 保存当前租户、小区、角色代码、permission 和业务时间。收到 403 后，默认只刷新 `/auth/session` capability snapshot，不重放原请求。个人中心将权限状态显示为：

- `available`：角色和套餐均允许；
- `role-denied`：角色未授权；
- `plan-locked`：套餐未开通；
- `read-only`：套餐或订阅状态只允许读取。

按钮隐藏、`no-permission` 页面和 Toast 只改善用户体验；任何直接构造请求的客户端都必须经过服务端合同检查。

### 10.3 请求头、幂等与自动重试

`buildRequestPolicy()` 会覆盖调用方传入的安全头：

- `Authorization` 来自内存 access token；
- `X-Tenant-ID`、`X-Community-ID` 来自当前 scope store；
- `X-Request-ID` 每次请求生成；
- POST/PUT/PATCH/DELETE 自动补 `Idempotency-Key`；PATCH 通过方法覆写传输；
- 调用方不能用自定义 header 覆盖上述保留头。

401 行为：全局 single-flight refresh；refresh 成功后只对 GET/下载安全自动重试一次，写请求、上传和其他 mutation 不自动重放。refresh 失败会清理本地凭据并通知需要重新登录。

403 行为：刷新 capability snapshot，不自动重放原请求，由页面呈现无权限、套餐锁定或只读提示。

## 11. 微信原生平台权限现状

当前源码中已发现的微信/平台能力：

- `uni.login`：微信登录临时代码；
- `uni.chooseImage`：图片选择；
- 微信条件编译下的 `chooseMessageFile`：凭证/文件选择；
- `uni.request`、`uni.uploadFile`、`uni.downloadFile`：网络、上传和下载；
- 文件/头像选择均由用户点击后触发，平台授权提示由原生选择器处理。

本轮未发现以下主动授权 API 的调用：

- `uni.authorize`；
- 定位权限；
- 扫码权限；
- 订阅消息权限。

因此，当前“业务权限”与“微信平台能力授权”是两套边界：业务权限由后端 SecurityContract 决定；平台能力是否可用由微信客户端和 uni-app adapter 决定。不能因为业务角色允许上传，就推断用户已经授予相册或文件能力。

## 12. 错误、审计与安全日志

### 12.1 常见 HTTP 行为

| 状态 | 典型错误码/场景 | 前端策略 |
|---|---|---|
| 400 | 登录 code 无效、请求参数校验失败 | 展示可执行提示，不重放写请求 |
| 401 | access token 缺失、过期、撤销或用户失效 | single-flight refresh；失败则清理会话并回登录 |
| 403 | `PERMISSION_DENIED`、`ENTITLEMENT_REQUIRED`、作用域不满足 | 刷新 capability；显示无权限/套餐/只读状态 |
| 404 | 资源不存在或不在当前 ResourceScope | 按资源不存在处理，避免泄漏对象存在性 |
| 409 | 资源状态、版本、关系或幂等冲突 | 展示当前状态和可执行动作，不自动重放 |
| 502 | 微信上游暂不可用 | 提示稍后重试，不能把上游异常当作权限失败 |

### 12.2 幂等与审计

- 业务 mutation 默认要求 `Idempotency-Key`；天然幂等的绑定作用域、退出登录、通知已读等接口使用 intrinsic 模式。
- 导出创建、重试、取消、下载授权和消费下载凭证受导出 entitlement 及合同约束。
- 高风险动作（删除、成员变更、敏感资料编辑、导出和费用更正等）应保留审计记录；角色变更会撤销受影响成员在该租户的 active Session。
- 授权拒绝日志记录 request ID、user/member ID、permission、authorization stage 和受控 reason code；指标按低基数字段聚合，不记录请求正文、token、手机号、车牌或其他敏感资料。
- 邀请码保存哈希用于校验，并保存加密密文用于群组页再次展示，不存明文；用户账户不会因成员移除而删除，历史审计保留操作时的姓名快照和用户 ID。

## 13. 已验证项、未验证项与契约差异

### 13.1 本轮已验证

- 后端权限相关 pytest：51 passed，6 skipped；跳过原因均为当前环境未配置 `TEST_DATABASE_URL`。
- 后端运行时 OpenAPI：213 operations / 213 security contracts。
- 前端权限相关 Vitest：10 个文件、36 项全部通过。
- 已从源码核对 8 个角色、17 个权限、派生费用权限、作用域裁剪、订阅读写模式、401/403 策略和微信能力调用点。
- 最新 staging mp-weixin 构建校验显示环境为 staging、API 为 HTTPS 地址、微信登录开关开启。

### 13.2 尚未验证

- 微信开发者工具真实导入、编译、扫码登录和真机体验版；
- 真实 `jscode2session` 回调、AppID/AppSecret、域名白名单和上游异常；
- 不同套餐、角色、成员关系和多小区账号的真实联调；
- 真机相册/文件选择、平台授权提示、上传下载和系统文件可见性；
- 生产或远程数据库上的权限数据完整性；
- `TEAM_SET` 群组到资产正式映射后的实际资源裁剪。

### 13.3 已发现的文档/契约差异

1. `05-后端接口设计.md` 列出的 `/auth/privacy-consents` 和 `/auth/privacy-consents/current` 当前没有运行时路由；当前实现把隐私同意随 `/auth/wechat/login` 同事务写入。
2. `05-后端接口设计.md` 将 `GET /communities` 描述为有效成员可用，但当前 `communities.py` 与运行时安全合同要求 `community.manage + FULL_COMMUNITY`。实际行为应以运行时合同为准，文档需要修订。
3. 静态 `openapi/openapi.json` 与 `create_app().openapi()` 的 operation 数量不一致（250 对 213）；静态文件疑似未同步，不能直接作为“当前运行时权限”依据。

## 14. 后续建议

按优先级建议：

1. 在 CI 中从 `create_app().openapi()` 重新生成并校验静态 OpenAPI，阻止 operation 或 `x-security-contract` 漂移。
2. 修订 `05-后端接口设计.md` 的隐私同意端点和 `GET /communities` 权限说明，明确“设计文档”与“运行时合同”的权威关系。
3. 增加真实组合测试矩阵：套餐 × 角色 × 作用域 × 资源状态，至少覆盖读取、写入、删除、导出和敏感字段读取。
4. 为每个高风险接口补充 401/403/404/409 断言，确认越权对象统一不泄漏存在性。
5. 在微信开发者工具和真机执行一次受控联调，保存脱敏的请求路径、状态码、错误码和构建配置证据；不要记录 token、AppSecret 或个人资料。
6. 明确 `TEAM_SET` 的群组资源映射数据模型和验收用例，避免“有班组角色但资源范围为空”被误认为权限缺失。
7. 继续保持前端的“403 刷新能力、不重放写请求”策略，并对导出、上传和支付类接口进行人工确认重试。
