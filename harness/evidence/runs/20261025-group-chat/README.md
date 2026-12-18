# 群聊入口与本地消息闭环（2026-10-25）

## 范围

- 群组列表两个分区的行点击进入聊天；行内齿轮保留成员身份/群组配置。
- 文字、图片、历史分页、未读数、发送失败重试、断线横幅与轮询补拉。
- 图片使用 `mediaCheckAsync` 异步审核，pending/approved/rejected 状态；举报队列支持隐藏/忽略。
- FastAPI 服务端鉴权、租户/小区隔离、幂等、限流、举报和微信回调验签。
- 图片经短期签名 URL 读取；消息、已读、举报和审核记录落 PostgreSQL。
- WebSocket 仅支持单 API 进程广播。

## 验证

- 后端单元：`backend/tests/test_chat_schemas.py`、`test_chat_security.py`、`test_chat_hub.py`、`test_wechat_content_security.py`、`test_chat_moderation.py`、`test_chat_wechat_callback.py`、`test_chat_reports_api.py`。
- 后端数据库集成：`backend/tests/test_chat_api.py`、`test_chat_moderation.py`、`test_chat_reports_api.py`，覆盖发送/双幂等/冲突、分页、未读、非成员、跨小区/租户、归档、停用只读、图片上传/签名下载/越权、审核 pending/approved/rejected、回调验签/AES、举报队列与处置、WS 票据。
- 后端全量集成：552 passed，2 skipped。
- 前端单元：`chat-service.test.ts`、`chat-store.test.ts`、`chat-groups-entry.test.ts`；全量 580 passed。
- H5 Playwright：`frontend/e2e/group-chat.spec.ts` 16 个用例；群组相关 34 个用例通过；全量 128 个通过。
- 截图：`ui/01-group-entry.png` 至 `ui/16-chat-reports-empty.png`。
- 真实微信接口：`wechat-content-security-probe.md`；真实 openid 下文本返回 pass、同步图片返回 ok、异步返回 trace_id。

## 限制

- 图片异步审核依赖微信消息推送回调；发布环境必须配置 `WECHAT_MESSAGE_PUSH_TOKEN`、`PUBLIC_API_BASE_URL` 和微信后台回调 URL。审核/回调不可用时 fail closed，聊天图片上限 5MB。
- 真实 token、文本 `msgSecCheck`、同步图片检测和 `mediaCheckAsync` 受理均已用开发/测试 AppID 验证；真实回调推送仍需在微信后台配置公网 URL。
- WebSocket 进程内 hub 要求单 uvicorn worker；多 worker 需共享 pub/sub。
- OpenIM 路线未启用：Docker Hub/GitHub 不可达，无法拉取服务端；官方 `@openim/client-sdk` 为 GPL-3.0-only，存在商业分发许可证风险。
- 微信开发者工具已恢复登录并完成 `wx.login` 会话建立；模拟器自动化在 `getPageMetaByWebviewId` 处返回空，页面级自动化仍需排查，不能标记为已通过。
- 聊天记录保留期限和用户删除流程仍需在产品上线前确定；隐私协议和服务协议已更新到 `2026-10-25-v1`。
