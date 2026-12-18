# Phase 1C-C 路由守卫任务包与验收

> 开始日期：2026-08-04
> 状态：已完成，待提交

## 基本信息

- 任务编号：PHASE-1C-C
- 任务名称：登录路由守卫与受控开发预览
- 需求来源：`04-前端技术架构.md` 第 8 节、AC-AUTH 登录初始化要求
- 风险等级：中
- 负责人：Codex 与用户协作
- 目标分支：`phase/1c-route-guard`

## 业务目标

防止未登录用户通过深链直接进入五个主 Tab；开发预览只有在 development 环境由用户主动点击后才在当前内存会话放行，production 不能使用预览标志绕过登录体验。

## 允许修改

- 前端 session store、纯函数路由决策、保护页面 composable、五个 Tab 和登录页。
- 前端测试、架构文档、README 和本任务证据。

## 禁止修改

- 把前端守卫描述为后端安全边界。
- production 默认放行、持久化开发预览或用 URL 参数开启预览。
- 创建数据库迁移、真实会话或生产部署。

## 事实源与验收编号

- 相关产品文档：`04-前端技术架构.md`
- 相关权限规则：前端只控制导航体验，后端仍需验证 token、成员、权限和数据范围
- 相关状态机：不适用
- `07-验收标准.md`：登录与初始化、第 17 节退出登录和旧缓存边界

## 必须通过的场景

- 正常路径：有效会话可以进入受保护 Tab。
- 无权限路径：未登录深链重定向登录页。
- 非法状态：production 即使内存 preview 标志为 true 也必须重定向。
- 重复请求/幂等：页面重复 onShow 不创建业务写入。
- 跨租户访问：本阶段只守登录；后端租户授权仍待实现。
- 并发或失败回滚：开发预览只在内存，退出/清会话同步移除。

## 外部副作用与审批

- 涉及的操作 ID：`edit_in_task_scope`、`commit_feature_branch`、`push_remote_branch`
- 是否需要人工批准：阶段分支推送已授权；无数据库或外部服务操作
- 批准范围、环境与有效期：当前任务、指定 Gitee 仓库、`phase/1c-route-guard`
- 回滚方式：`git revert <当前阶段提交哈希>`

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：route access 纯函数、保护页面 composable、session preview 状态、登录页和五个 Tab 接入、测试、文档和本任务包
- 测试结果：前端 TypeScript 通过、19 个 Vitest 通过、H5/微信小程序构建通过；后端 20 个测试和 OpenAPI 在完整验证中通过；移动深链/预览/刷新实测通过
- 验收证据目录：`harness/evidence/`
- Git commit：当前文档所在提交；提交后在阶段交付消息中提供精确哈希
- 推送结果：验证和提交后在阶段交付消息中提供
- 未完成项：真实 session 校验、刷新、权限和租户守卫
- 已知风险：当前 `isAuthenticated` 只检查内存 token 和到期时间，尚未调用 `/auth/session`；前端守卫不能防止直接调用 API；真实退出和成员禁用尚未接入
- 下一步：身份表迁移获批后用 `/auth/session` 替换内存判断

## 验收结果

- development 环境匿名直达 `#/pages/building/index` 被重定向到登录页。
- 登录页主动点击“开发环境：查看工程预览”后进入楼栋页，并显示五个 Tab。
- 刷新楼栋页后预览内存状态清空，再次回到登录页。
- production 决策测试证明即使 preview 标志为 true 也返回 `redirect-login`。
- `clearSession()` 同时清除 token、到期时间和开发预览。
- 五个 Tab 共用同一 composable，没有各自复制不同守卫规则。
