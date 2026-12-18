# 物业楼栋车位缴费管理系统

面向物业公司和小区内部协作的微信小程序，统一管理楼栋、户号、业主、物业费、水电费、商铺、车位、车辆、统计导出、成员和权限。

> 使用说明请先阅读：[用户手册](./用户手册.md)。

## 当前状态

当前已完成从 **Phase 1A 工程骨架** 到 **Phase 1O 户号水电**，并继续完成商铺、车位、统计导出、审计查询、Outbox worker、统一 Subject 主体模型和套餐/权益服务端事实源。项目已迁移为真实 uni-app，当前原生 TabBar 对所有角色固定为楼栋、商铺、车位、统计、我的；角色差异由页内内容和服务端权限表达。核心资产、费用、套餐权益和协作入口均已有真实前后端实现与自动化证据：

- `frontend/`：包含 Cobalt/冷灰商业 UI、楼栋/商铺/车位/统计/我的五 Tab、商业化登录首屏、协议、创建/加入物业、成员管理、套餐与权益、批量导入、户号 Subject/车辆/物业费/水电完整操作区。
- `backend/`：包含真实微信 `jscode2session` Provider、PostgreSQL refresh 行锁与原子限流、成员治理、套餐目录/订阅快照/权益查询、自然人/企业 Subject 与受保护联系方式/信用代码、受保护车辆搜索、楼栋最终结构预览/草稿重生成、双 Excel 原子导入、物业费和户号水电，以及租户隔离、审计查询、幂等和 Outbox worker。
- `openapi/`：版本化 OpenAPI 3.1 快照及一致性检查。
- `harness/evidence/`：分阶段任务包与验收证据。
- `knowledge_base/`：已开发、部分完成和未开发功能目录，Git 版本追踪、全文检索、关系图、CLI 与本地 Web。

前端已接入登录、refresh 和 logout 契约：access token 只保存在内存中，持久化层只保存 refresh token 与到期时间；启动和受保护页面会共用一次恢复流程，并发 401 共用一次 refresh，原请求最多重试一次且保持原幂等键。后端租户/小区只能由有效成员关系绑定，每次受保护请求重新验证用户、群组、成员和小区状态。真实微信 Provider 仅在服务端配置受控 AppID/AppSecret 后启用；H5、配置缺失或微信能力不可用时首屏明确不可用，不返回假成功。仓库不包含真实生产凭据。

新用户登录响应为 `requires_onboarding=true` 时会进入首次初始化页。创建物业模式调用真实 `POST /api/v1/tenants`；加入物业模式调用真实 `POST /api/v1/invites/actions/accept`。两类写请求都使用 UUID 幂等键并在提交期间阻止重复点击，成功后只使用服务端返回的 tenant/community UUID 更新作用域并进入楼栋页。邀请加入还会从服务端候选作用域补充物业和小区显示名称，名称加载失败不覆盖已确认的作用域 ID。

登录用户可调用 `GET /api/v1/auth/session/scopes` 查询可绑定作用域。服务端会过滤停用或删除的租户、小区、群组、成员和角色，并按 `TENANT_ALL`、`COMMUNITY_SET` 等数据范围计算角色与权限；返回列表只是候选，`POST /auth/session/scope` 和后续每次受保护请求仍会重新验证。

前端登录后根据用户状态进入创建/加入引导或服务端候选小区选择页。业务 Tab 默认要求有效 tenant/community；已登录但未绑定的深链会进入选择页。只有 `POST /auth/session/scope` 返回与所选候选一致的作用域后，前端才写入 `scopeStore` 并进入首页 Tab。

绑定成功时 `scopeStore` 同时保存服务端候选中的物业和小区名称，业务页头部展示当前小区，个人中心可进入切换页。名称不持久化；冷启动恢复只有作用域 ID 时显示“已绑定服务端小区”，不会把 UUID 当名称展示。

Phase 1F-B-B-A 已定义新租户初始化的领域事务契约：规范化组织/小区名称、生成请求指纹、处理幂等重放与冲突、读取服务端试用计划，并要求未来 PostgreSQL adapter 在一个原子边界内创建租户、小区、负责人组、OWNER/TENANT_ALL 成员、试用订阅、用户默认作用域和当前会话绑定。本阶段没有新增或执行数据库迁移。

Phase 1I-A 已新增 `plans`、`subscriptions` 和 `idempotency_records` 模型及 Alembic revision `20260806_0002`，种入唯一 30 天 `TRIAL` 试用计划，并验证同租户单一当前订阅、初始化幂等唯一键以及 `upgrade -> downgrade -> upgrade`。

Phase 1I-B 已新增生产 PostgreSQL Adapter：在一次事务中创建租户、小区、负责人组、OWNER/TENANT_ALL 成员、试用订阅、默认作用域、当前会话作用域和幂等结果。真实 PostgreSQL 测试覆盖相同请求重放、相同键不同请求冲突、无效会话回滚和同用户并发初始化。

Phase 1I-C 已开放 `POST /api/v1/tenants` 并更新 OpenAPI。接口只接受物业和小区名称，用户与 session 来自 Bearer 会话，`Idempotency-Key` 必须为 UUID；自动验收记录保存 8 次脱敏请求/响应。

Phase 1I-D 已将前端创建物业页接入该接口，并以 Playwright 保存创建表单、409 服务端错误和成功进入楼栋页三张移动端凭证。接口失败不会写入本地作用域；邀请码持久化与加入仍待 Phase 1J。

Phase 1J-A 已建立邀请码安全持久化基线：数据库只保存哈希，约束有效状态、最大使用次数、撤销元数据、同租户群组和同租户角色。生成、撤销、原子接受、API 与前端仍由后续 Phase 1J 切片完成。

Phase 1J-B 已实现邀请码密钥保护与 PostgreSQL 原子事务：负责人权限由后端重新校验，创建幂等重放只保存认证密文，接受操作使用行锁防止并发超限，并原子创建最低权限成员、更新计数及绑定会话作用域。HTTP API 和前端分别由 Phase 1J-C/D 接入。

Phase 1J-C 已开放邀请码创建、撤销和接受 API，并更新 OpenAPI。真实 PostgreSQL ASGI 验收记录 18 次请求，覆盖 200/201/400/401/403/404/409/503；邀请码明文在凭证中定点脱敏。

Phase 1J-D 已将加入物业页接入真实邀请接受 API：提交中禁止重复点击，409 等状态错误保留输入并在表单内显示；成功后使用服务端作用域进入楼栋页，并通过服务端候选补充小区名称。Playwright 保存加入表单、撤销错误和成功进入楼栋页三张移动端凭证。

Phase 1K-A 已新增不可变 `audit_logs`、治理后的 `idempotency_records` 和最小 `outbox_events` 数据基线。审计 UPDATE/DELETE、跨租户 actor/community、非法请求指纹、不完整资源引用、重复 Outbox 和非法处理状态均由 PostgreSQL 约束拒绝；事务 adapter 和 worker 仍由后续 Phase 1K 切片实现。

Phase 1K-B 已实现可复用原子治理事务适配器：业务 mutation、审计、幂等响应和 Outbox 同时提交；重放不重复执行，异常、版本冲突和敏感 payload 全部回滚。该能力尚未绑定公开 API，首个真实业务动作由 Phase 1K-C 接入。

Phase 1L-A 至 1L-C-B 及 Building Generation V2 已完成楼栋生命周期、删除保护、默认/单元/特殊楼层规则、地下与跳过楼层、明确房号、服务端逐层预览指纹、实际楼层事实、无业务关系草稿重生成和真实单元户号列表；户号房号、面积、居住状态、标签和客户属性已有前后端闭环。

Phase 1M-A 至 1M-D 的 Person 纵向切片已由 Night 9 一次性升级为正式 Subject 合同，不保留旧 API 或旧表兼容层。当前支持自然人、企业主体、受保护多联系方式和统一社会信用代码、六类户号关系、主体资产聚合、跨户号复用，以及租户级 Vehicle 和受保护车牌。商铺/车位主体关系、多资产中心和主体图片仍待对应专业资产切片。

Night 10–12 已在既有 `plans/subscriptions/roles` 上建立套餐权益和自定义 RBAC 闭环：H5 负责人可查看套餐事实源，专业版可创建、复制、编辑和停用租户角色，并为成员分配当前小区、指定楼栋或服务端识别的本人资产范围。角色与成员变更具备版本、原因、审计、Outbox 和 Session 失效；基础版由服务端拒绝自定义角色。当前稳定目录为 8 个系统角色 × 14 项可配置权限，包含独立高风险 `community.manage`。

未登录深链会回到登录页。`development` 默认支持功能预览；`staging` 仅在构建时显式设置 `VITE_H5_PREVIEW_ENABLED=true` 后显示并允许进入预览；`production` 始终禁止。预览由用户主动开启，刷新或清会话后失效，且不代表已通过后端鉴权。

## 技术方向

- 前端：uni-app + Vue 3 + TypeScript + Pinia + uni-ui。
- 后端：Python 3.12+、FastAPI、Pydantic v2、SQLAlchemy 2、Alembic、PostgreSQL。
- 接口：REST + OpenAPI 3.1，统一错误码、分页、幂等键和审计 ID。
- 安全：微信登录、JWT/短期会话、RBAC、租户隔离、最小权限和敏感数据脱敏。
- 知识库：文档和代码合并后按文件哈希增量更新，Git 始终是事实源。
- CI/CD：Gitee Go 在 Merge Request 上完整验证；推送到 `main`/`master` 后经 SSH 复用 `deploy/self-hosted/` 备份、构建、迁移和 smoke，失败不切换 H5 `current`。

## 需求文档

1. [产品需求文档](./01-产品需求文档.md)
2. [角色权限矩阵](./02-角色权限矩阵.md)
3. [业务状态机](./03-业务状态机.md)
4. [前端技术架构](./04-前端技术架构.md)
5. [后端接口设计](./05-后端接口设计.md)
6. [数据模型](./06-数据模型.md)
7. [验收标准](./07-验收标准.md)
8. [当前进度与后续开发计划](./08-当前进度与后续开发计划.md)
9. [Figma 设计与 uni-app 开发规范](./09-Figma设计与uni-app开发规范.md)
10. [待评审文档](./待评审文档.md)

## 参考资料

- 飞书参考应用：[物业车位缴费管理助手](https://4knjb3ggw0syu.feishuapp.com/spark/faas/app_17amgh1xqtd)
- [需求截图目录](./docs/assets/)

参考应用当前公开页面只展示登录入口；功能范围主要依据用户提供的九张截图整理。截图中“8 种角色”实际只列出 7 种，本方案补充“业主”作为第 8 个默认角色。

## 已确定的产品边界

- 产品采用多租户模型：一个物业负责人可管理一个或多个小区，所有业务数据按租户和小区隔离。
- 第一阶段的“缴费”是账单、读数、应缴/已缴状态和人工登记，不直接承诺微信支付；微信支付作为第二阶段能力。
- VIP 是 SaaS 套餐能力，不是绕过权限的手段。后端同时校验套餐权益、角色权限和数据范围。
- 第一个开发切片为：微信登录 -> 小区/楼栋 -> 单元/户号 -> 物业费账单 -> 人工标记已缴 -> 审计记录。

## 验证

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

完整验证会依次执行 TypeScript、前端单测、H5/微信小程序构建、Ruff、Pytest、Harness 策略和密钥扫描。

## 项目知识库

```bash
./knowledge_base/update.sh
./knowledge_base/start.sh
```

打开 [http://127.0.0.1:4190/](http://127.0.0.1:4190/)，可以按状态查看已完成、部分完成和未开发功能，检索需求/代码/接口/测试/凭证，并追溯功能完成 commit、分支和变更文件。SQLite 是本地可重建索引，不进入 Git；`start.sh` 每次启动前都会用临时报表增量同步。每个包含可索引文件变化的提交都必须在暂存后运行 `update.sh`，Quick/Full 门禁会以内容 manifest 检查版本化报告是否新鲜；操作见 [知识库使用维护手册](./knowledge_base/KNOWLEDGE_BASE_MANUAL.md)，其他团队从零复刻见 [知识库技术实现手册](./knowledge_base/TECHNICAL_IMPLEMENTATION_GUIDE.md)。

## 本地运行

推荐使用统一真实 H5 环境，它会使用固定专用数据库完成迁移、确定性 seed，并同时启动 API 与 H5：

```bash
./scripts/start-h5-local.sh
```

`./scripts/start-h5-local.sh` 会在启动 API、Outbox、Export、Statistics 和 H5 前安全重置专用演示库并准备确定性数据；服务就绪后使用 `./scripts/smoke-h5-real.sh` 运行真实 H5 全套。不要在 worker 运行期间单独执行 `reset-h5-demo.sh`，需要刷新数据时先停止本地服务再重新启动。脚本不会操作 `property_parking`、共享库或生产库。

前端 H5：

```bash
cd frontend
cp .env.example .env
pnpm install --frozen-lockfile
pnpm run dev:h5
```

微信小程序构建：

```bash
cd frontend
# 联调包必须显式使用 staging + 真实微信登录；不要直接使用本地 .env 的 development 配置
VITE_APP_ENV=staging \
VITE_API_BASE_URL=https://api.youmide.cloud/api/v1 \
VITE_WECHAT_LOGIN_ENABLED=true \
VITE_H5_DEV_LOGIN_ENABLED=false \
VITE_H5_PREVIEW_ENABLED=false \
pnpm run build:mp-weixin
```

也可以直接使用专用联调命令，避免沿用本地 H5 `.env` 中关闭微信登录的配置：

```powershell
cd frontend
pnpm run build:mp-weixin:staging
```

该命令固定生成 staging + HTTPS API + `VITE_WECHAT_LOGIN_ENABLED=true` 的微信开发者工具包，并在完成后校验 `dist/build/mp-weixin/config/env.js`。

PowerShell 使用：

```powershell
cd frontend
$env:VITE_APP_ENV="staging"
$env:VITE_API_BASE_URL="https://api.youmide.cloud/api/v1"
$env:VITE_WECHAT_LOGIN_ENABLED="true"
$env:VITE_H5_DEV_LOGIN_ENABLED="false"
$env:VITE_H5_PREVIEW_ENABLED="false"
pnpm run build:mp-weixin
```

构建完成后，在微信开发者工具中导入 `frontend/dist/build/mp-weixin/`。AppID 与服务端 AppSecret 必须分别通过平台配置和未提交环境变量管理，不得写入仓库。可用 `dist/build/mp-weixin/config/env.js` 检查 `environment:"staging"`、`wechatLoginEnabled:true` 和正式 HTTPS API 地址。

后端：

```bash
cd backend
cp .env.example .env
uv sync --frozen --python 3.12
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

本地 PostgreSQL 与迁移：

```bash
export POSTGRES_PASSWORD='<仅本地开发密码>'
docker compose up -d postgres

cd backend
export DATABASE_URL='postgresql+asyncpg://property_app:<仅本地开发密码>@127.0.0.1:5432/property_parking_h5_demo'
uv run alembic upgrade head
uv run alembic current
```

真实 H5 E2E 使用 `new_owner`、`new_member` 和 `new_team_member` 三个未绑定身份，分别验收首次创建物业、普通邀请成员闭环，以及群组邀请与 TEAM_SET 会话失效。先运行 `./scripts/start-h5-local.sh` 获取全新确定性环境，再执行 `./scripts/smoke-h5-real.sh`；`cd frontend && pnpm e2e:real` 只运行测试，不会在后台 worker 存活时重建数据库。

不要把本地密码或 `DATABASE_URL` 写入 Git、README、日志或验收凭证。迁移回滚 smoke 使用 `uv run alembic downgrade base`，只允许在本地/测试空库执行。

健康检查：

- `GET http://127.0.0.1:8000/api/v1/health/live`
- `GET http://127.0.0.1:8000/api/v1/health/ready`

详细记录见 [Phase 1A 前后端工程骨架任务包与验收](./harness/evidence/PHASE-1A-前后端工程骨架-任务包与验收.md)。

HTTP 契约验收见 [Phase 1B-A 统一响应错误处理与 OpenAPI 契约任务包与验收](./harness/evidence/PHASE-1B-A-统一响应错误处理与OpenAPI契约-任务包与验收.md)。

前端请求策略验收见 [Phase 1B-B 会话作用域幂等与超时策略任务包与验收](./harness/evidence/PHASE-1B-B-前端会话作用域幂等与超时请求策略-任务包与验收.md)。

数据库运行时验收见 [Phase 1B-C PostgreSQL 异步运行时任务包与验收](./harness/evidence/PHASE-1B-C-PostgreSQL异步运行时与治理模型基类-任务包与验收.md)。

微信认证外壳验收见 [Phase 1C-A 微信认证适配与隐私门禁任务包与验收](./harness/evidence/PHASE-1C-A-微信认证适配隐私门禁与登录页-任务包与验收.md)。

协议契约验收见 [Phase 1C-B 隐私服务协议与版本化同意任务包与验收](./harness/evidence/PHASE-1C-B-隐私服务协议与版本化同意契约-任务包与验收.md)。

路由守卫验收见 [Phase 1C-C 登录路由守卫与开发预览任务包与验收](./harness/evidence/PHASE-1C-C-登录路由守卫与受控开发预览-任务包与验收.md)。

身份与组织数据库验收见 [Phase 1D 身份组织权限与会话数据库基线任务包与验收](./harness/evidence/PHASE-1D-身份组织权限与会话数据库基线-任务包与验收.md)。

前端认证会话接入验收见 [Phase 1F-A 前端登录会话生命周期任务包与验收](./harness/evidence/PHASE-1F-A-前端登录会话恢复刷新与安全退出-任务包与验收.md)。

首次初始化引导验收见 [Phase 1F-B-A 创建或加入物业引导任务包与验收](./harness/evidence/PHASE-1F-B-A-创建或加入物业的首次初始化引导-任务包与验收.md)。

邀请码前端加入闭环验收见 [Phase 1J-D 前端邀请码加入与 Playwright 截图任务包与验收](./harness/evidence/PHASE-1J-D-前端邀请码加入真实接口与Playwright截图凭证-任务包与验收.md)。

审计、动作幂等与 Outbox 数据基线验收见 [Phase 1K-A 不可变审计与最小 Outbox 迁移任务包与验收](./harness/evidence/PHASE-1K-A-不可变审计动作幂等与最小Outbox迁移-任务包与验收.md)。

可用作用域查询验收见 [Phase 1F-C-A 可绑定租户小区作用域查询任务包与验收](./harness/evidence/PHASE-1F-C-A-可绑定租户小区作用域查询接口-任务包与验收.md)。

前端作用域选择与绑定验收见 [Phase 1F-C-B 前端小区选择与会话绑定任务包与验收](./harness/evidence/PHASE-1F-C-B-前端小区选择会话绑定与深链守卫-任务包与验收.md)。

当前小区展示与切换验收见 [Phase 1F-C-C 当前小区展示与切换入口任务包与验收](./harness/evidence/PHASE-1F-C-C-当前小区展示与切换入口-任务包与验收.md)。

初始化领域事务契约验收见 [Phase 1F-B-B-A 新物业工作区原子初始化契约任务包与验收](./harness/evidence/PHASE-1F-B-B-A-新物业工作区原子初始化领域契约-任务包与验收.md)。

增量项目知识库验收见 [Phase 1H-A 增量项目知识库与版本状态检索任务包与验收](./harness/evidence/PHASE-1H-A-增量项目知识库与版本状态检索-任务包与验收.md)。
