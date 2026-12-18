# 部署记录：82.156.105.232（youmide.cloud）

- 日期：2026-09-23
- 目标：`82.156.105.232`（Debian 13，Docker Compose 单机），H5=`https://www.youmide.cloud`，API=`https://api.youmide.cloud/api/v1`
- 部署方式：文件拷贝（`/opt/property-parking` 非 git 仓库）+ 服务器内 `docker compose build`，与仓库 Gitee Go 发布链路无关。
- 提交：`4ce8c89`（feat(building): 收窄户号面板并分开登记水电表计类型）

## 变更内容

1. 后端 1 行：`backend/app/domains/utilities/postgres_repository.py:2129` 批量抄表预检取表增加 `UtilityMeter.meter_kind != "property"`（物业自用表不再被判定可出账）。SHA-256 `b77e1223…` 上传并校验一致。
2. H5 前端：户号 2×2 四卡、户号设置页、水电三种表计类型 + 四个读数框、业主/租户表单收窄。本地按 production 构建（`VITE_API_BASE_URL=https://api.youmide.cloud/api/v1`、微信登录开、预览关），打包后替换 `/var/www/property-parking-h5/current`，旧站备份在 `current.bak-20260923T094850Z`。

## 发布步骤与验证

| 步骤 | 结果 |
|---|---|
| 重建镜像（清华 PyPI 源） | api `b834ff4f4da3`、outbox-worker `71d6c68eb0ed`、export-worker `ceaf2e9c0c8d` |
| 重建容器 `up -d api outbox-worker export-worker` | 全部 Up（health starting → ready） |
| 容器内代码校验 | `grep meter_kind !=` 命中第 2129 行 |
| `https://api.youmide.cloud/api/v1/health/ready` | 200，五类检查 ok |
| H5 根路径 | 200 |
| postdeploy_smoke | `ok: true`，8 项检查全过（h5.root / h5.deep_link / api.live / api.ready / api.outbox / api.runtime / cors.get / cors.put），runtime trace `83983e8a40644e199c78fe0e08fec8be` |

## 部署中修复的问题

- 原 H5 nginx `location = /index.html` 只写了 `add_header Cache-Control`，按 nginx 规则不继承 server 级安全头，导致根路径缺 `X-Content-Type-Options`，smoke 第一次失败。已在 `property-h5` 的两个 add_header location 内重复声明全部安全头（与仓库基线 `deploy/self-hosted/nginx-h5.conf` 一致），`nginx -t` 通过后 reload；旧配置备份在 `/tmp/property-h5.conf.bak`，当前配置源 `/etc/nginx/sites-available/property-h5`。该问题为既有配置偏差，不是本次应用改动引入。

## 未验证/备注

- 微信小程序包（mp-weixin）未在此部署范围；H5 生产包已完成。
- 数据库无 schema 变更，未执行 alembic（提交无新增迁移）。
- 不包含密码、令牌、AppSecret 或私钥。
