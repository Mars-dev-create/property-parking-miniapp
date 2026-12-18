# Phase 1F-C-B 前端作用域选择与绑定任务包与验收

## 基本信息

- 任务编号：PHASE-1F-C-B
- 任务名称：uni-app 可用小区选择、会话绑定和未绑定深链守卫
- 需求来源：FR-AUTH-004/005、Phase 1F-C-A OpenAPI、`04-前端技术架构.md` 第 6/8 节
- 风险等级：高
- 目标分支：`phase/1f-c-b-scope-selector-ui`

## 业务目标

让登录用户从服务端候选列表选择租户/小区，调用受控绑定接口，并且只有绑定成功后才能进入五个业务 Tab。已登录但未绑定作用域的业务深链必须进入选择页；新用户没有成员关系时可继续进入创建/加入物业引导。

## 允许修改

- 前端 scope service、作用域选择页、登录后导航、路由守卫、scope store 和 Vitest。
- pages 配置、README、前端架构文档、验证脚本和本凭证。

## 禁止修改

- 后端、OpenAPI、数据库和 Alembic 迁移。
- 从缓存或页面自造 tenant/community UUID；绑定失败时提前写 scope。
- 绕过服务端成员、角色、权限和数据范围校验。
- production 开发预览、真实微信 Provider、部署、合并 main 或知识库。

## 事实源与验收编号

- 产品文档：FR-AUTH-004/005。
- 接口事实源：`GET /auth/session/scopes`、`POST /auth/session/scope`。
- 权限规则：服务端返回 role_codes/permissions，仅作选择摘要。
- 验收标准：AC-AUTH-007、前端深链与失败状态验收。

## 必须通过的场景

- 正常路径：加载候选作用域；选择后绑定；只使用绑定响应写入 scope；成功进入楼栋 Tab。
- 无权限路径：匿名进入选择页回登录；登录但未绑定业务深链转到选择页。
- 非法状态：空列表引导创建/加入物业；加载或绑定失败显示明确错误且不写 scope。
- 重复请求/幂等：加载可重复；绑定中禁用重复点击。
- 跨租户访问：请求参数只来自服务端候选项，绑定仍由后端二次验证。
- 并发或失败回滚：绑定 Promise 完成前不更新 scope；失败保留未绑定状态。

## 外部副作用与审批

- 操作：`edit_in_task_scope`、`run_local_tests`、`commit_feature_branch`、`push_remote_branch`。
- 本阶段无迁移、生产调用或部署；阶段分支提交与推送已获持续开发授权。
- 回滚：`git revert <本阶段提交哈希>`。

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：scope service、作用域选择页及模型、pages 配置、登录后导航、集中路由守卫、Vitest、README、前端架构文档、验证脚本和本凭证。
- 测试结果：
  - 前端 Vitest：36 passed；新增未绑定深链、onboarding 例外、登录后候选发现、候选分组和绑定响应匹配测试。
  - 业务页要求有效会话和作用域；初始化/选择页允许有效未绑定会话。
  - 登录后优先查询真实候选作用域：空列表进入创建/加入页，非空进入选择页；查询失败才回退到登录响应提示。
  - 候选项按服务端 tenant ID 分组，不改变 tenant/community ID。
  - 绑定响应 tenant/community 任一不匹配时拒绝确认，不写本地 scope。
  - `./scripts/verify.sh --quick`：通过；Harness、密钥扫描和 diff 检查通过。
  - 带健康本地 PostgreSQL 的 `./scripts/verify.sh --full`：通过；后端 31 passed、前端 36 passed，Ruff、格式、Alembic head、OpenAPI、TypeScript、H5 和微信小程序构建全部通过。
- 浏览器验收：
  - 匿名直接访问选择页会重定向登录。
  - development 工程预览进入选择页后显示“没有真实会话”受控错误，重试状态稳定，控制台无 error/warn。
  - 桌面端标题、错误卡片、重试按钮和安全边界完整显示，中文无乱码。
  - `390x844` 视口 `bodyScrollWidth=390`，hero 与状态卡片左右边界均位于视口内，无横向溢出。
- Git commit：提交后在交付消息提供。
- 推送结果：推送后在交付消息提供。
- 未完成项：真实微信登录真机 smoke、租户初始化事务和套餐/邀请迁移。
- 已知风险：开发预览没有真实 access token，只能验收页面空/错误和布局；成功绑定由 service 测试与后端集成测试覆盖。
- 下一步：迁移获批后完成创建/加入事务，或继续楼栋纵向切片的前端基础。
