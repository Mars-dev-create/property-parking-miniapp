# 真实微信内容安全接口验证（2026-10-25）

## 环境

- AppID：`wxeba2686d00f4e0ad`（开发/测试小程序）
- AppSecret 只通过命令环境变量传入，未写入 `.env`、日志、截图或 Git。
- 真实 openid 通过微信开发者工具中的 `wx.login` 获取，仅临时保存在本机 `/tmp`，未写入仓库。

## 结果

| 接口 | HTTP | errcode | 结果 |
|---|---:|---:|---|
| `sns/jscode2session` | 200 | 0 | 取得真实 openid |
| `cgi-bin/token` | 200 | 0 | 取得 access_token |
| `wxa/msg_sec_check`（正常文本） | 200 | 0 / `suggest=pass` | 通过 |
| `wxa/img_sec_check`（1x1 PNG） | 200 | 0 / `ok` | 通过 |
| `wxa/media_check_async`（公开图片 URL） | 200 | 0 / `trace_id` 已返回 | 微信已受理异步任务 |

说明：

- 文本接口必须携带属于当前 AppID 的真实 openid；本次已通过 DevTools `wx.login` 获取并传入。
- “赌博和毒品交易的信息”这条测试文本微信仍返回 `pass`，说明真实样本选择不影响 API 连通性；`review/risky` 拒绝分支由 `MockTransport` 单测覆盖。
- `mediaCheckAsync` 已真实受理并返回 trace_id；本机没有公网回调 URL 配置，因此微信不会把结果推送到本地服务。回调签名、AES 解密和状态更新由单测覆盖。
- 未打印或保存 AppSecret、access_token、openid、trace_id、正文或图片内容到仓库。

## 复测命令

```bash
cd backend
WECHAT_APP_SECRET='<当前有效 AppSecret>' uv run python scripts/verify_wechat_content_security.py
```

如需文本接口验证，开发者工具登录后可用 `wx.login` 的真实 openid：

```bash
cd backend
WECHAT_APP_SECRET='<当前有效 AppSecret>' uv run python scripts/verify_wechat_content_security.py \
  --openid '<真实测试用户 openid>'
```

上线前在微信公众平台配置：

```text
消息推送 URL：https://<API域名>/api/v1/chat/wechat/media-check
Token：WECHAT_MESSAGE_PUSH_TOKEN
EncodingAESKey：可选
```

然后用真实小程序账号上传一张图片，确认 `pending → approved/rejected` 和回调广播。
