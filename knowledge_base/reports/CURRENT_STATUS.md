# 物业小程序知识库当前状态

> 本文件由 `python3 -m knowledge_base.cli sync` 生成。Git、代码、OpenAPI、产品文档和 Harness 验收凭证是事实源；本报告不是人工维护的第二事实源。

## 索引版本

- 分支：`master`
- HEAD：`c2b8c75d18b7c3f3bfc4d6049e392099e0daa5d2`
- 清单哈希：`e029caa1d07f118b0aaa78961ccbd5264b53790c8957267ff5d21b64b6a22cc2`
- 新鲜度判据：`清单哈希`（HEAD 仅用于版本追溯）
- 源文件：1236
- 文本块：5208
- 图节点：3830
- 图关系：18193

## 功能进度

| 状态 | 数量 |
|---|---:|
| 已完成 | 40 |
| 部分完成 | 3 |
| 未开发/计划中 | 0 |
| 阻塞 | 0 |
| 后续阶段 | 1 |

## 功能、版本与证据

| 功能 ID | 功能 | 状态 | 阶段 | 完成 commit | 分支 |
|---|---|---|---|---|---|
| `REAL-WECHAT-REVIEW` | 真实微信 Provider、开发者工具、真机与提审 | 部分完成 | 阶段 1-3 持续 | `-` | `-` |
| `GROUP-CHAT` | 我的群组进入群聊与本地消息闭环 | 部分完成 | 群聊切片 1 | `-` | `main` |
| `OBSERVABILITY-DEPLOYMENT` | OpenTelemetry、部署、备份与回滚闭环 | 部分完成 | 阶段 1-3 持续 | `-` | `-` |
| `ACCEPTANCE-EVIDENCE` | Playwright UI 截图与 pytest API 验收凭证 | 已完成 | Phase 1G-A | `46f8e761df2c` | `phase/1g-a-automated-acceptance-evidence` |
| `API-CONTRACT` | 统一响应、错误处理与 OpenAPI 契约 | 已完成 | Phase 1B-A | `91b23caab65b` | `phase/1b-http-contract` |
| `AUDIT-IDEMPOTENCY` | 审计日志、幂等记录、乐观锁与 Outbox | 已完成 | 阶段 1 | `097d995038a3` | `phase/1k-b-governed-action-adapter` |
| `AUTH-LEGAL-CONTRACT` | 隐私和服务协议版本化同意契约 | 已完成 | Phase 1C-B | `555867ec9640` | `phase/1c-privacy-contract` |
| `AUTH-LOGIN-API` | 隐私同意、微信身份与原子登录接口 | 已完成 | Phase 1E-B | `8b7e63120743` | `phase/1e-b-auth-api` |
| `AUTH-PRIVACY-SHELL` | 微信认证适配、隐私门禁与登录页 | 已完成 | Phase 1C-A | `05ed65a3d3bd` | `phase/1c-auth-shell` |
| `AUTH-PRODUCTION-HARDENING` | 真实微信 Provider、refresh 并发保护与入口限流 | 已完成 | Production Readiness | `7c0f18847339` | `phase/1k-b-governed-action-adapter` |
| `AUTH-ROUTE-GUARD` | 登录路由守卫与受控开发预览 | 已完成 | Phase 1C-C | `7bababdb3e73` | `phase/1c-route-guard` |
| `AUTH-SCOPE-LIFECYCLE` | 会话刷新、退出与租户小区作用域绑定 | 已完成 | Phase 1E-C | `7262db6341d1` | `phase/1e-c-session-scope` |
| `AVAILABLE-SCOPES-API` | 可绑定租户小区作用域查询接口 | 已完成 | Phase 1F-C-A | `009b6c2ace18` | `phase/1f-c-a-available-scopes-api` |
| `BUILDING-ROOMS` | Building Generation V2 与楼栋户号纵向切片 | 已完成 | Phase 1L-A 至 1L-C + Building V2 | `4ce2044bdae6` | `phase/1k-b-governed-action-adapter` |
| `DATA-IMPORT` | 规则/逐户双 Excel 模板、预检与原子导入 | 已完成 | Production Readiness | `7c0f18847339` | `phase/1k-b-governed-action-adapter` |
| `DATABASE-RUNTIME` | PostgreSQL 异步运行时与治理模型基类 | 已完成 | Phase 1B-C | `55f512da7021` | `phase/1b-database-runtime` |
| `DOC-BASELINE` | 产品与技术文档基线 | 已完成 | 阶段 0 | `74f5d0617576` | `main` |
| `ENGINE-SCAFFOLD` | uni-app 与 FastAPI 工程骨架 | 已完成 | Phase 1A | `d387846d33c9` | `phase/1a-engine-scaffold` |
| `FRONTEND-AUTH-LIFECYCLE` | 前端登录、会话恢复、刷新和安全退出 | 已完成 | Phase 1F-A | `b5a7d7c737c0` | `phase/1f-a-frontend-auth-session` |
| `FRONTEND-TRANSPORT` | 前端请求策略、幂等和作用域注入 | 已完成 | Phase 1B-B | `df315ae98d88` | `phase/1b-frontend-transport` |
| `HARNESS-GATES` | Harness 仓库治理与审批门禁 | 已完成 | Harness Baseline | `2ffa462a552c` | `phase/harness-baseline` |
| `IDENTITY-SCHEMA` | 身份、组织、权限与会话数据库基线 | 已完成 | Phase 1D | `e9fe376d2f72` | `phase/1d-identity-schema` |
| `IDENTITY-SESSION-CORE` | 微信身份保护与不透明会话令牌 | 已完成 | Phase 1E-A | `9d44079572a7` | `phase/1e-a-identity-session-core` |
| `INVITATION-JOIN` | 群组限时邀请码与原子加入 | 已完成 | Phase 1F-B-C | `ae5cfb9135e4` | `phase/1j-d-onboarding-invitation-integration` |
| `KNOWLEDGE-BASE` | 增量项目知识库与版本状态检索 | 已完成 | Phase 1H-A | `50268e971564` | `phase/1h-a-incremental-knowledge-base` |
| `MEMBER-MANAGEMENT` | 成员、角色、范围与状态管理 | 已完成 | Production Readiness | `7c0f18847339` | `phase/1k-b-governed-action-adapter` |
| `ONBOARDING-UI` | 创建或加入物业的首次初始化引导 | 已完成 | Phase 1F-B | `9c107348248e` | `phase/1f-b-a-onboarding-ui` |
| `OWNERS-VEHICLES` | 业主、联系人、车辆与资产绑定 | 已完成 | Phase 1M-A 至 1M-D + Night 9 | `c2d230382e74` | `phase/1k-b-governed-action-adapter` |
| `PRODUCTION-NAV-GATES` | 统一商业图标与生产功能门禁 | 已完成 | Production Readiness | `7c0f18847339` | `phase/1k-b-governed-action-adapter` |
| `PROPERTY-BILLING` | 物业费账单、人工缴费、撤销和欠费 | 已完成 | 阶段 1 | `dc3800b2d98e` | `phase/1k-b-governed-action-adapter` |
| `SCOPE-DISPLAY-SWITCH` | 当前小区展示与切换入口 | 已完成 | Phase 1F-C-C | `976749d5cf81` | `phase/1f-c-c-scope-display-switch` |
| `SCOPE-SELECTOR-UI` | 前端小区选择、会话绑定与深链守卫 | 已完成 | Phase 1F-C-B | `aac9fdfe618c` | `phase/1f-c-b-scope-selector-ui` |
| `SUBSCRIPTION-RBAC` | 套餐权益、自定义角色和 13 项细粒度权限 | 已完成 | Night 12 | `bdb469bb9247` | `main` |
| `UI-FOUNDATION` | 全站 UI 基础规则（按钮尺寸/小胶囊/紧凑空态） | 已完成 | 全站优化批次 1 | `4c61ecbe0984` | `main` |
| `UTILITIES` | 水电读数、换表、更正与账单快照 | 已完成 | Phase 1O | `407f682eb277` | `main` |
| `WORKSPACE-INITIALIZATION-DOMAIN` | 新物业工作区原子初始化领域契约 | 已完成 | Phase 1F-B-B | `f89aa2a71200` | `phase/1f-b-b-a-initialization-domain` |
| `WORKSPACE-PERSISTENCE-API` | 物业工作区初始化迁移、Adapter 与 HTTP API | 已完成 | Phase 1F-B-B | `9ee7dc3125f3` | `phase/1i-d-onboarding-create-integration` |
| `EVIDENCE-NAMING` | 历史验收凭证可读命名治理 | 已完成 | Phase 1G-A | `eb45814dd68a` | `phase/1g-a-automated-acceptance-evidence` |
| `PARKING-MODULE` | 车位事实清单、预览生成、主体车辆和车位费 | 已完成 | 阶段 2 | `d14d95d8422d` | `main` |
| `PROFILE-MESSAGE-GROUP` | 个人资料、消息、群组、成员和设置 | 已完成 | 阶段 3 | `d14d95d8422d` | `main` |
| `SHOP-MODULE` | 商铺、业主、缴费和水电专业模块 | 已完成 | 阶段 2 | `d14d95d8422d` | `main` |
| `STATISTICS-EXPORT` | 统计口径、趋势和异步脱敏导出 | 已完成 | 阶段 3 | `d14d95d8422d` | `main` |
| `SUBJECT-MODEL` | 自然人、企业主体与多资产关系模型 | 已完成 | Night 9 | `bdb469bb9247` | `main` |
| `PAYMENT-AGENT` | 微信支付、模型网关与 LangGraph Agent | 后续阶段 | 阶段 4 | `-` | `-` |

## 使用说明

- 搜索：`python3 -m knowledge_base.cli search '微信登录'`
- 查看未开发：`python3 -m knowledge_base.cli features --status planned`
- 查看功能版本：`python3 -m knowledge_base.cli feature AUTH-SCOPE-LIFECYCLE`
- 启动 Web：`./knowledge_base/start.sh`，浏览 `http://127.0.0.1:4190/`。
