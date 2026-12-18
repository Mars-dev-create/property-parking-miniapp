# Production Readiness：生产功能门禁、认证加固、成员搜索与导入任务包

## 1. 目标

- 全局采用同一商业图标体系，生产环境隐藏未完成的商铺、车位和统计 Tab。
- 实现受控真实微信 `jscode2session` Provider，配置缺失安全失败。
- refresh rotation 在 PostgreSQL 并发下最多成功一次；登录、refresh、邀请码和上传/导入入口具备原子限流。
- 负责人可查看和管理成员、角色、小区范围、状态与邀请码。
- 人员和车辆按业务字段搜索后绑定，不要求复制 UUID，敏感查询不进入 URL。
- Excel 支持模板、跨端选择、预检、错误报告和楼栋/户号/人员/车辆原子导入。

## 2. 安全边界

- 不写入真实 AppID、AppSecret、数据库密码、token 或真实个人数据。
- production 不显示开发预览和未完成模块入口；前端门禁不替代后端权限。
- 微信 code、session key、手机号、车牌和备注不进入日志、验收凭证、审计或 Outbox。
- 成员管理不能修改 OWNER；角色/范围/状态变化后撤销目标成员活跃会话。
- 导入确认前重新校验作用域、过期时间、文件 SHA-256 和并发业务冲突；失败整批回滚。

## 3. 主要实现

### 前端

- `frontend/src/components/base/AppIcon.vue`、`frontend/src/components/base/icon.ts`
- `frontend/scripts/generate-icons.mjs`、`frontend/src/static/icons/`、`frontend/src/static/tabbar/`
- `frontend/src/config/features.ts`、`frontend/src/pages.json`
- `frontend/src/pages/auth/login/index.vue`、`frontend/src/services/wechat.ts`
- `frontend/src/pages/profile/members/index.vue`、`frontend/src/services/members.ts`
- `frontend/src/components/base/AppSearchSelect.vue`
- `frontend/src/pages/profile/import/index.vue`、`frontend/src/services/imports.ts`

### 后端

- `backend/app/infrastructure/wechat.py`
- `backend/app/domains/identity/repository.py`
- `backend/app/infrastructure/rate_limit.py`
- `backend/alembic/versions/20260811_0010_rate_limit_buckets.py`
- `backend/app/api/v1/members.py`、`backend/app/domains/organization/postgres_member_gateway.py`
- `backend/app/api/v1/people.py`、`backend/app/api/v1/vehicles.py`
- `backend/app/models/imports.py`、`backend/app/domains/imports/`、`backend/app/api/v1/imports.py`
- `backend/alembic/versions/20260812_0011_data_import_jobs.py`

## 4. 已有自动化证据

- 真实 PostgreSQL 生产化目标测试 21 项通过；后端全量真实数据库测试 135 项通过。
- 前端 25 个测试文件、98 项 Vitest 通过，TypeScript 检查通过。
- H5 与 mp-weixin 构建通过；微信产物包含成员与导入页面，原生 TabBar 仅有楼栋/我的及两组正常/选中图标。
- Playwright 全量 23 项通过；人员和车辆历史证据已改为业务搜索、脱敏结果选择和绑定，不再等待 UUID 输入框。
- Excel Playwright 覆盖 390px、320px、844×390 和 1440px；预检截图无临时 toast 和水平溢出。
- API 请求/响应记录：`harness/evidence/runs/PRODUCTION-READINESS-IMPORT/api/API验收记录.md`。
- UI 截图：`harness/evidence/runs/PRODUCTION-READINESS-IMPORT/ui/`。

## 5. 最终验收命令

```bash
cd backend
uv run ruff check .
uv run pytest
uv run python scripts/export_openapi.py --check

cd ../frontend
pnpm test
pnpm exec vue-tsc --noEmit
pnpm build:h5
pnpm build:mp-weixin
pnpm exec playwright test --config=playwright.config.ts

cd ..
./scripts/verify.sh --full
./knowledge_base/verify.sh --full
git diff --check
```

## 6. 最终结果

- `./scripts/verify.sh --full`：通过。
- `./knowledge_base/verify.sh --full`：通过。
- `git diff --check`：通过。
- OpenAPI 快照与 FastAPI 当前输出一致，新增成员、搜索和导入路径均存在。
- 真实 AppID/AppSecret、体验版、真机和生产部署保持人工审批，不属于仓库内自动执行范围；仓库内真实 Provider、配置门禁和失败边界已经完成。
