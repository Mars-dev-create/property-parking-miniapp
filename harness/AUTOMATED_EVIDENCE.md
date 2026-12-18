# UI 与 API 自动化验收凭证手册

## 1. 目标

本仓库不再只把“构建成功”作为前后端验收依据：

- 前端通过 Playwright 打开真实 H5 页面、执行关键交互并保存桌面端和移动端截图。
- 后端通过 pytest、FastAPI ASGITransport 和 PostgreSQL 测试事务发起真实接口请求，并保存脱敏后的请求与响应明细。
- `scripts/check_acceptance_evidence.py` 检查截图格式、尺寸、数量、API 覆盖和凭据脱敏结果。

## 2. 前端截图验收

在仓库根目录执行：

```bash
cd frontend
pnpm install --frozen-lockfile
pnpm exec playwright install chromium
pnpm evidence:ui
```

Playwright 会自动启动开发环境 H5 服务，并依次验证登录页、楼栋工程预览、个人中心、创建物业、加入物业和小区作用域受控异常状态。

截图输出目录：[`./evidence/runs/PHASE-1G-A/ui`](./evidence/runs/PHASE-1G-A/ui)

当前固定生成 7 张 PNG：

1. 桌面端登录页。
2. 桌面端楼栋工程预览。
3. 桌面端个人中心与小区切换入口。
4. 手机端登录页。
5. 手机端创建物业表单。
6. 手机端加入物业表单。
7. 手机端小区列表受控异常状态。

测试只有在关键文字和交互状态可见后才会截图；元素缺失、路由跳转失败或点击被遮挡都会使 Playwright 失败。

## 3. 后端 API 验收

准备一个已执行当前 Alembic 迁移的本地/测试 PostgreSQL 数据库，然后在当前 shell 注入测试连接地址：

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \
  uv run pytest -vv -s tests/test_api_acceptance_evidence.py
```

该 pytest 场景覆盖：

- 未登录读取会话返回 401。
- 微信临时 code 登录返回 200。
- 读取当前会话返回 200。
- 查询可用小区作用域返回 200。
- 越权绑定作用域返回 403。
- 合法绑定作用域返回 200。
- 刷新并轮换令牌返回 200。
- 旧令牌失效返回 401。
- 退出返回 200。
- 退出后令牌重用返回 401。

详细记录：[`./evidence/runs/PHASE-1G-A/api/API验收记录.md`](./evidence/runs/PHASE-1G-A/api/API验收记录.md)

记录包含接口地址、请求方法、请求头、请求内容、响应状态码和响应内容。以下字段会递归脱敏：

- `Authorization`
- `access_token`
- `refresh_token`
- 微信临时 `code`
- `session_key`
- API Key、password、secret 和 private key 类字段

动态用户/会话 UUID、request ID 和令牌过期时间会稳定化，保证重复运行不会把随机凭据写进 Git。

## 4. 统一检查

```bash
python3 scripts/check_acceptance_evidence.py
./scripts/verify.sh --quick
./scripts/verify.sh --full
```

新增页面或接口后，应先扩展 Playwright/pytest 场景，再更新本手册、阶段任务包和预期凭证列表。截图和 API 记录必须与产生它们的测试代码一同提交。
