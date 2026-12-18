# 微信开发者工具开发身份登录验收

- 日期：2026-10-02
- AppID：`wxeba2686d00f4e0ad`
- 运行目录：`frontend/dist/dev/mp-weixin`
- 本地 API：`http://127.0.0.1:8000/api/v1`
- 开发身份：`owner_pro`（虚构验收身份）

## 构建与运行

1. 使用 `VITE_APP_ENV=development`、`VITE_H5_DEV_LOGIN_ENABLED=true`、`VITE_WECHAT_LOGIN_ENABLED=true` 和本地 API 地址启动 `pnpm dev:mp-weixin`。
2. 微信开发者工具 CLI 成功打开项目，AppID 校验成功，自动化端口为 `9421`。
3. 持续构建输出 `DONE Build complete. Watching for changes...`。

## 微信工具轨道验证

1. 清除开发者工具本地会话并重启到 `pages/auth/login/index`。
2. 登录页渲染“本地开发会话”“负责人（专业版）”和“以该身份登录”。
3. 未勾选隐私协议时开发登录按钮为禁用；勾选后按钮变为可用。
4. 点击开发登录后进入 `pages/building/index`。
5. `property-auth-refresh-v1` 仅检查到刷新令牌存在；证据文件不保存令牌值。

## API 验证

`api-login-evidence.json` 记录本地存活检查和开发身份登录请求的地址、请求体、状态码以及脱敏响应摘要：

- `GET /api/v1/health/live`：200
- `POST /api/v1/auth/wechat/login`：200
- 访问令牌与刷新令牌只记录 `present=true`，不保存实际值。

## 截图

- `login-page.png`：开发身份入口与隐私协议门禁。
- `after-development-login.png`：成功登录后的楼栋工作台。
