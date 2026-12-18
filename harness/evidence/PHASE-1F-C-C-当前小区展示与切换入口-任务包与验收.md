# Phase 1F-C-C 当前小区展示与切换入口任务包与验收

## 基本信息

- 任务编号：PHASE-1F-C-C
- 任务名称：业务页当前小区摘要和个人中心切换入口
- 需求来源：FR-AUTH-004、FR-PRO-001、`04-前端技术架构.md` CommunitySwitcher 设计
- 风险等级：中
- 目标分支：`phase/1f-c-c-scope-display-switch`

## 业务目标

让已绑定用户在业务页看见当前小区名称，并可从个人中心返回服务端候选作用域列表进行切换。小区名称只能来自服务端候选项；会话恢复只有 UUID 而没有名称时显示安全占位，不展示或猜测 UUID。

## 允许修改

- scope store、候选绑定 service、基础业务页头部、个人中心和 Vitest。
- README、前端架构文档、验证脚本和本凭证。

## 禁止修改

- 后端、OpenAPI、数据库和 Alembic 迁移。
- 持久化租户/小区名称或历史 UUID、从页面自造作用域。
- 绕过 scope selector 或直接修改后端会话。
- 部署、合并 main、真实微信 Provider 或知识库。

## 必须通过的场景

- 正常路径：绑定成功后保存服务端候选名称，业务页显示当前小区；个人中心进入切换页。
- 无权限路径：未绑定用户仍由既有守卫进入选择页。
- 非法状态：恢复会话只有 UUID 时显示“已绑定服务端小区”，不暴露 UUID 或伪造名称。
- 重复请求/幂等：切换入口只导航，不写作用域；选择成功后才覆盖当前名称。
- 跨租户访问：名称与 UUID 来自同一个服务端候选对象，绑定响应仍必须匹配。
- 并发或失败回滚：绑定失败不会改 scope store，原作用域保持不变。

## 外部副作用与审批

- 操作：`edit_in_task_scope`、`run_local_tests`、`commit_feature_branch`、`push_remote_branch`。
- 本阶段无迁移或生产操作；阶段分支提交和推送已获持续开发授权。
- 回滚：`git revert <本阶段提交哈希>`。

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：scope store、scope binding service、`AppPage` 当前小区摘要、个人中心切换入口、Vitest、README、前端架构文档、验证脚本和本凭证。
- 测试结果：
  - 前端 Vitest：39 passed；新增 3 个 scope store 名称与清理用例。
  - 服务端候选名称在绑定确认后显示；相同作用域 refresh 保留名称。
  - 冷启动只有 UUID 时显示“已绑定服务端小区”，断言不会暴露 ID。
  - clear/logout 后名称和 UUID 一起清除，恢复“尚未连接业务数据”。
  - `./scripts/verify.sh --quick`：通过；Harness、密钥扫描和 diff 检查通过。
  - 带健康本地 PostgreSQL 的 `./scripts/verify.sh --full`：通过；后端 31 passed、前端 39 passed，Ruff、格式、Alembic head、OpenAPI、TypeScript、H5 和微信小程序构建全部通过。
- 浏览器验收：
  - development 工程预览的楼栋和个人中心仍显示“演示状态 / 尚未连接业务数据”，不会伪造小区名称。
  - 个人中心完整显示“切换当前小区”和“安全退出”，点击切换后进入 `/pages/onboarding/scopes/index`。
  - 控制台无 error/warn，中文无乱码。
  - `390x844` 视口页面宽度 390、无横向溢出；两个操作按钮宽度约 361px，均位于左右边界内并可纵向滚动到达。
- Git commit：提交后在交付消息提供。
- 推送结果：推送后在交付消息提供。
- 未完成项：真实登录后的端到端切换 smoke、租户初始化事务。
- 已知风险：名称不持久化，冷启动恢复后需在后续作用域摘要接口中补全显示名称。
- 下一步：迁移获批后实现创建/加入事务，或进入楼栋数据表迁移评审。
