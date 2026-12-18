# Phase 1F-A 前端认证会话接入任务包与验收

## 基本信息

- 任务编号：PHASE-1F-A
- 任务名称：uni-app 登录、会话恢复、refresh 单飞和安全退出
- 需求来源：`04-前端技术架构.md` 第 7/8 节、AC-AUTH-001/002、前端体验验收
- 风险等级：中
- 目标分支：`phase/1f-a-frontend-auth-session`

## 业务目标

把现有后端认证契约接入 uni-app：隐私同意后提交微信 code，内存保存短期 access token，只持久化 refresh token 和到期时间；启动时恢复，401 时仅允许一个 refresh 请求，退出时撤销服务端会话并清除本地认证与作用域。

## 允许修改

- 前端 auth service、request client、session/scope store、App 启动、登录页和个人页。
- Vitest、文档和验收凭证。

## 禁止修改

- 后端、数据库迁移、真实 AppID/AppSecret、生产 API 地址。
- 将 access token 长期持久化。
- production 开发预览绕过、自动创建租户或伪造作用域。

## 必须通过的场景

- 正常路径：同意后登录并保存会话；启动用 refresh 恢复；退出清空认证和作用域。
- 无权限路径：无 refresh 或 refresh 失败时保持匿名并回登录页。
- 非法状态：过期/损坏持久化记录被删除，不发送 refresh。
- 重复请求：并发 401 共用一个 refresh Promise，每个原请求最多重试一次。
- 跨租户访问：scope 只使用后端 session 响应，不从页面自造 UUID。
- 失败回滚：登录/恢复失败不留下半会话；logout 网络失败仍清本地凭据。

## 外部副作用与审批

- 操作：任务范围编辑、测试、功能分支提交与已授权推送。
- 不调用真实微信或生产后端；测试使用 fake。
- 回滚：`git revert <本阶段提交哈希>`。

## 验收命令

```bash
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

## 完成记录

- 修改文件：request client、refresh 单飞协调器、refresh-only 持久化、auth service、session store、App 启动、页面守卫、登录页、个人中心、Vitest、README、前端架构文档、验证脚本和本凭证。
- 安全结果：
  - access token 只保存在 Pinia 内存，不进入 `uni.setStorageSync`。
  - 本地只保存 refresh token 与 `refreshExpiresAt`；损坏或过期记录自动删除。
  - scope 只使用后端 refresh/session 响应；登录产生的未绑定会话会清空历史 scope。
  - 认证端点禁止递归 refresh；并发 401 共用单个 refresh Promise，原请求最多重试一次。
  - 写请求在 401 后重试时复用第一次生成的幂等键。
  - logout 即使服务端请求失败也会清除本地认证、作用域和开发预览。
- 自动化结果：
  - 前端 Vitest：24 passed，包括 refresh 单飞、refresh-only 持久化、过期/损坏清理和安全退出材料清理。
  - TypeScript、H5 构建和微信小程序构建通过。
  - `./scripts/verify.sh --quick`：通过；Harness 18 项操作和 12 个策略用例通过，密钥扫描与 diff 检查通过。
  - 带健康本地 PostgreSQL 的 `./scripts/verify.sh --full`：通过；后端 30 passed、前端 24 passed，Ruff、格式、Alembic head、OpenAPI、TypeScript、H5 和微信小程序构建全部通过。
- 浏览器证据：
  - H5 桌面与 `390x844` 手机视口登录页布局完整，中文无乱码。
  - 同意隐私后点击微信登录，页面显示“当前环境尚未配置真实微信 Provider”的受控失败说明；控制台无 error/warn。
  - 开发预览可进入楼栋页，五个 Tab 与空状态正常显示；控制台无 error/warn。
- Git commit：提交后在交付消息提供。
- 推送结果：推送后在交付消息提供。
- 未完成项：租户创建/加入 UI、真实微信 Provider 和真机 smoke。
- 下一步：Phase 1F-B 租户/小区初始化界面与后端事务。
