# 部署记录：82.156.105.232（youmide.cloud）· H5 楼栋模块 UI 改版

- 日期：2026-09-26
- 目标：`82.156.105.232`（Debian，Docker Compose 单机），H5=`https://www.youmide.cloud`，API=`https://api.youmide.cloud/api/v1`
- 部署方式：本地 production 构建（`VITE_APP_ENV=production`、`VITE_API_BASE_URL=https://api.youmide.cloud/api/v1`）→ tar 上传 → 服务器内 `stage-*` 解包 → 备份旧目录 `current.bak-20260926T153452Z` → 替换 `/var/www/property-parking-h5/current` → `nginx -t && nginx -s reload`。
- 提交基准：`4d39236`（revert 后），范围 = 楼栋/小区模块 UI 改版 33+1 提交（下拉悬浮、⋯ 菜单、行合并、单元区块、户号详情 b02、管理入口、编辑名称返回子页面等）。**后端零变更**（`git diff origin/main..HEAD -- backend/` 为空），未重建镜像、未跑 alembic。

## 发布步骤与验证

| 步骤 | 结果 |
|---|---|
| 本地 `uni build`（production，api.youmide.cloud） | DONE，dist/build/h5 2.9M，产物含 `api.youmide.cloud` |
| 上传解包 `assets/index.html/static` | stage 内容完整 |
| 备份并替换 current | `current.bak-20260926T153452Z` |
| `nginx -t && nginx -s reload` | 通过，reload 成功 |
| `https://www.youmide.cloud/` | 200 |
| `https://www.youmide.cloud/index.html` | 200 |
| `https://api.youmide.cloud/api/v1/health/live` | 200 |
| `https://api.youmide.cloud/api/v1/health/ready` | 200，`status: ready`，application ok（outbox 检查含于 ready） |
| H5 安全头 `X-Content-Type-Options` | `nosniff` 存在（上一轮修复保持有效） |
| CORS OPTIONS（Origin youmide → API) | 200 |

## 未验证/备注

- 微信小程序包（mp-weixin）不在本次部署范围（与 20260923 口径一致）；H5 生产包已完成并生效。
- 数据库无 schema 变更，未执行迁移。
- 凭据仅在会话运行时读取，未写入 Git、未写入任何仓库文件。
