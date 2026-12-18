# 自有服务器部署

本目录是自有服务器部署基线，不会由本地验收脚本自动发布。生产变更必须在明确授权后由操作者执行。

## 边界

- API 仅绑定宿主机 `127.0.0.1:18000`，公网只经 Nginx HTTPS 进入。
- PostgreSQL 不发布宿主机端口，只允许 Compose 内网访问。
- `.env` 只存在服务器 `/opt/property-parking/deploy/self-hosted/.env`，权限必须为 `0600`；不得提交到 Git、复制到前端或写入镜像。
- `outbox-worker`、`export-worker` 与 API 使用同一镜像但作为三个独立进程运行；统计查询直接读取领域表与月度快照，不再运行统计专用 worker。
- 四个服务都设置显式 CPU/内存预算；`export-worker` 固定单并发，应用自身仍以 512MiB 文件和 100 万行作为更早的硬停止边界。
- 附件、导入工作簿和导出文件使用独立受控 volume；数据库备份不包含这些文件，生产备份策略必须同时覆盖三个 volume。

单实例 Compose 预算如下。宿主机还要为 Docker、Nginx、日志和备份预留至少 1GiB 内存；资源不足时先扩容，不得删除限制或把 worker 并入 API：

| 服务 | 内存上限 | CPU 上限 | PostgreSQL 连接上限 |
|---|---:|---:|---:|
| PostgreSQL | 1024MiB | 1.0 | 服务端按实际实例配置，必须大于应用预算并预留运维连接 |
| API | 768MiB | 1.0 | 5 + 5 overflow |
| Outbox worker | 512MiB | 0.5 | 2 |
| Export worker | 768MiB | 1.0 | 2 |

应用单实例最大占用 16 条数据库连接。增加 API/worker 副本前必须按副本数重新计算总连接，并为迁移、备份和人工排障预留至少 10 条 PostgreSQL 连接；不得只提高 `max_connections` 掩盖连接泄漏。

## Gitee Go 自动发布

推送到受保护的 `main`/`master` 后，Gitee Go 先在云端执行 `scripts/ci-gitee-verify.sh`（`./scripts/verify.sh --full`、Compose 配置检查和生产镜像构建），再 SSH 到本机 `/opt/property-parking` 运行 `ci-release.sh`。Merge Request 只验证，不发布。

服务器上的自动发布顺序：

1. 记录当前 Git HEAD、H5 `current` 软链和正在运行的 API/worker 镜像 ID。
2. 检出待发布 commit，执行 `backup.sh`，并把数据库 dump 与三个文件 volume 快照复制到本次 release 目录。
3. 构建 production H5、staging 微信包和后端镜像，生成只读 manifest，再执行 `preflight.sh`。
4. 把新 H5 复制到 `/var/www/property-parking-h5/releases/<release-id>`，此时不切换 `current`。
5. 一次性容器执行 `alembic upgrade head`，再启动新 API/worker，等待本机 `health/ready`。
6. 若已有旧 H5，先对旧 H5 + 新 API 做只读 smoke；通过后 current 只在验证后切换 到新目录，再对正式入口 smoke 一次。

失败时 `ci-release.sh` 恢复旧 H5 指针。若 schema 尚未迁移，同时恢复旧镜像；schema 已变更则跳过自动镜像回滚，保留发布前备份供人工处理。不得使用 `docker compose down -v` 或未验证的 Alembic downgrade。人工回滚入口是 `rollback.sh --state-file <previous.json>`；`--restore-database` 会直接拒绝。

Gitee 保密变量只保存 `DEPLOY_SSH_HOST`、`DEPLOY_SSH_USER`、`DEPLOY_SSH_PRIVATE_KEY`。服务器 `.env`、operator token 和数据库凭据不得进入流水线 YAML 或 Git。

发布节点上的 `/opt/property-parking` 必须是可拉取 `origin` 的 Git 工作副本，并已检出可发布的 `main`/`master`；H5 `current` 必须是软链。节点通过只读部署密钥或受控账号密钥访问仓库，密钥只保存在服务器 `/root/.ssh` 且权限为 `0600`，不得进入仓库、流水线 YAML 或镜像。`git fetch` 失败会在检出阶段终止，不会改动线上。测试或非默认域名部署时，在服务器 `.env` 中设置 `PROPERTY_H5_ORIGIN` 与 `PROPERTY_API_BASE_URL`，发布脚本会同时用于前端构建和 post-deploy smoke。

## 服务器自轮询自动发布（Gitee Go 未开通时）

Gitee Go 需要单独开通，未开通时用服务器侧轮询替代，效果等同：推送即发布。

`/etc/cron.d/property-parking-autodeploy` 每 2 分钟调用 `/opt/property-parking/deploy/self-hosted/auto-deploy.sh`：

1. `git fetch origin`，比较 `origin/master` 与本地 `HEAD`，相同则静默退出，不产生日志。
2. 有新提交时写入 `.autodeploy-state`，再以 `RELEASE_COMMIT=<sha>` 调用 `ci-release.sh`，后续备份、构建、迁移、健康检查和回滚全部沿用该脚本，不重复实现。
3. 发布成功清除状态文件；失败保留，同一 commit 不再重复触发，等待人工介入。
4. 日志追加到 `/var/log/property-parking-autodeploy.log`。

依赖（缺一即失败）：

| 依赖 | 要求 |
|---|---|
| Git 工作副本 | `/opt/property-parking` 可 `fetch origin`，`origin` 指向 `gitee-deploy:inventionyin/property-parking-miniapp.git` |
| 只读部署密钥 | `/root/.ssh/gitee_deploy`（公钥已加到仓库部署公钥），`~/.ssh/config` 中 `Host gitee-deploy` 段 |
| H5 软链 | `/var/www/property-parking-h5/current` 必须是软链，`ci-release.sh` 遇到普通目录会直接终止 |
| Node.js | `>= 22.13`（`pnpm 11.5.1` 的 `engines` 要求），`/usr/local/bin/node` 指向 v22 |
| pnpm | `11.5.1`，`pnpm install --frozen-lockfile` 需在前端目录可执行 |
| Docker | 可构建 `self-hosted-api` 等三个镜像 |

验证方式：`bash /opt/property-parking/deploy/self-hosted/auto-deploy.sh`，无新提交时退出码 0 且不写日志。

服务器 `.env` 的两个必填项格式固定，写错会在 post-deploy smoke 阶段失败：

| 键 | 正确格式 | 易错点 |
|---|---|---|
| `PROPERTY_API_BASE_URL` | `https://api.wucetong.ltd/api/v1` | 漏掉 `/api/v1` 时 `postdeploy_smoke.py` 报 `config.url: API base URL must end with /api/v1` |
| `PROPERTY_H5_ORIGIN` | `https://wucetong.ltd` | 不带路径后缀 |

脚本自身还有两条硬性前置，不满足会在 manifest 或检出阶段直接终止：Git 工作区必须干净（任何未跟踪文件都会让 `create_release_manifest.py` 拒绝生成清单），`current` 必须是软链。自动部署的状态文件因此放在 `/var/lib/property-parking/` 而非仓库根目录。

发布脚本、`backup.sh`、`create_release_manifest.py` 等以 `./` 形式直接执行的文件必须带可执行位。Windows 工作区提交会丢失执行位，需用 `git update-index --chmod=+x` 修正后再提交。

## 发布前置条件

1. 确认 Git 工作区干净，记录待发布 commit、release ID 和回滚负责人。
2. 确认 HTTPS、Nginx、域名与 CORS 精确源已配置；禁止 `*` 携带认证请求。
3. 从 `.env.example` 创建服务器 `.env`，权限设为 `0600`；七类内部密钥和 operator token 必须各自独立，AppSecret 只从 Secret Manager 注入。
4. 运行仓库完整门禁：`./scripts/verify.sh --full`。
5. 构建前端制品和后端镜像，生成只读 release manifest，再执行 `./preflight.sh`；任何配置错误必须在数据库迁移前失败关闭。
6. 生成数据库备份，并在隔离数据库验证可恢复；确认三个文件 volume 有同时间点备份。
7. 检查数据库是否存在足够磁盘空间，确认 API 和 worker 可以同时使用新 schema。

## 部署顺序

先在仓库根目录生成已经通过门禁的前端制品：

```bash
cd frontend
pnpm install --frozen-lockfile
pnpm build:h5
# 微信开发者工具联调包必须显式开启真实微信登录
VITE_APP_ENV=staging \
VITE_API_BASE_URL=https://api.joesix.cloud/api/v1 \
VITE_WECHAT_LOGIN_ENABLED=true \
VITE_H5_DEV_LOGIN_ENABLED=false \
VITE_H5_PREVIEW_ENABLED=false \
pnpm build:mp-weixin
cd ../deploy/self-hosted
```

随后在 `/opt/property-parking/deploy/self-hosted` 构建后端镜像、记录不可变清单并部署：

若发布 staging H5 并需要功能预览，构建前必须显式设置 `VITE_APP_ENV=staging` 和 `VITE_H5_PREVIEW_ENABLED=true`；微信小程序联调必须额外设置 `VITE_WECHAT_LOGIN_ENABLED=true`，并使用正式 HTTPS API 地址。production 构建使用 `VITE_APP_ENV=production`，即使误设预览变量也会被前端强制关闭。

```bash
./build-images.sh
docker compose images -q api > /opt/property-parking/releases/backend-image-digest.txt
read -r BACKEND_IMAGE_DIGEST < /opt/property-parking/releases/backend-image-digest.txt
./create_release_manifest.py \
  --release-id 2026.08.15-rc1 \
  --backend-image-digest "$BACKEND_IMAGE_DIGEST" \
  --output /opt/property-parking/releases/2026.08.15-rc1.json
unset BACKEND_IMAGE_DIGEST
./preflight.sh
docker compose run --rm api /app/.venv/bin/alembic upgrade head
docker compose up -d postgres api outbox-worker export-worker
docker compose ps
```

`build-images.sh` 对单个 Python 包源设置有限时构建，依次尝试清华、阿里云和官方 PyPI；某个源超时或不可用时自动切换，不影响正在运行的旧容器。镜像构建先从 `uv.lock` 导出精确版本与哈希，再从当前选定源安装并强制校验哈希，避免锁文件中的官方制品绝对地址绕过镜像源。可用 `BUILD_ATTEMPT_TIMEOUT_SECONDS` 调整单源上限。

`preflight.sh` 首先验证 `.env` 权限和 Compose 插值，然后在待发布 API 镜像内执行 fail-closed 配置审计。发布器可通过 `PROPERTY_APP_ENV_FILE` 显式指定受控环境文件；权限检查跟随软链接并验证最终目标必须为 `0600`。它检查 production/staging 环境、非 loopback PostgreSQL、精确 HTTPS CORS、正式微信 AppID/官方 code2session、AppSecret 注入、八类独立安全密钥（含 operator token）、关闭开发登录、三个独立存储目录、16 条数据库连接预算和 JSON stdout 日志。如启用 OTLP，还会严格检查 HTTPS traces/metrics endpoint、非零采样和认证 header。输出只包含固定错误码和说明，不输出任何密钥、连接串或凭据。

生产必须启用 JSON stdout 日志。OTLP/APM 可按运维成熟度后续接入；开启后的日志采集、告警规则、接收人和触发/恢复演练见 `OBSERVABILITY.md`。`preflight.sh` 只验证当前已启用能力的安全配置合同，不能证明外部平台已经收到信号或告警已经送达。

`create_release_manifest.py` 只接受干净 Git 工作区和 `sha256` 镜像摘要，记录 commit、分支、唯一 Alembic head、OpenAPI SHA-256，以及 H5/mp-weixin 的文件数、总字节数和确定性树摘要。输出文件创建后为只读，已存在时拒绝覆盖；应保存在仓库外的受控 release 目录并随发布记录备份。镜像摘要文件和 manifest 不含密钥，但仍应限制为运维人员可写。

## H5 静态站点

生产 H5 使用独立域名 `h5.joesix.cloud`，静态文件按不可变 release 放在 `/var/www/property-parking-h5/releases/<release-id>`，`/var/www/property-parking-h5/current` 只在验证后切换。Nginx 基线见 `nginx-h5.conf`，证书使用 Certbot webroot `/var/www/certbot` 签发，并必须覆盖 `h5.joesix.cloud`。

API 的生产 `.env` 必须把 `CORS_ALLOWED_ORIGINS` 精确配置为 H5 HTTPS origin；不要使用 `*`。H5 CSP 只允许同源脚本、内联样式、业务 API 和 uni-app 固定图片 CDN；不允许 DCloud 遥测连接。若生产域名变化，必须同步修改 `nginx-h5.conf` 的 `server_name`、证书、`connect-src`，再用下述 smoke 验证，不能临时放宽为 `https:` 或 `*`。

数据库迁移必须由一次性容器执行，不能依赖多实例启动时抢跑。部署后先从可访问两个正式 HTTPS 域名的受控运维终端运行只读 smoke：

```bash
read -r -s OPERATOR_HEALTH_TOKEN
export OPERATOR_HEALTH_TOKEN
./postdeploy_smoke.py \
  --h5-origin https://h5.joesix.cloud \
  --api-base-url https://api.joesix.cloud/api/v1
unset OPERATOR_HEALTH_TOKEN
```

该命令不会登录、写业务数据或输出响应正文；token 只从命名环境变量读取。它会验证 H5 首页与 SPA 深链、TLS、H5 CSP/Permissions-Policy/HSTS、API live/ready/outbox/runtime、GET/PUT CORS 预检、端到端 `X-Request-ID` 和 sampled W3C trace。任一运行状态为 degraded/unavailable、发生跨域重定向或响应超过 1MiB 都失败关闭。成功输出只含检查项名称与可在 APM 查询的 runtime trace ID；失败输出只含固定检查名与安全摘要，不包含 token 或业务明细。

- `/health/live` 只证明进程存活。
- `/health/ready` 必须同时报告 application、database、file/import/export storage 为 `ok`。
- `/health/outbox` 必须有近期 worker 心跳；failed、dead letter、stale lock 或最老未发布事件超过 30 秒为 degraded，近期心跳为 0 时为 unavailable。
- `/health/runtime` 检查 Outbox、导出、统计、API 数据库池和低基数失败指标，不包含业务 payload、租户或用户 ID。
- Export failed/stale lock/排队超过 300 秒、Statistics failed/dead-letter/stale lock/未处理超过 5 秒、API checked-out 达到 10 都进入 degraded。
- 两个 worker 的 Compose healthcheck 每 10 秒检查本容器事件循环心跳；超过 20 秒未刷新即 unhealthy。该检查与数据库队列状态互补，不能互相替代。

建议告警连续两次检查异常后触发，恢复连续两次 healthy 后关闭，避免单次抖动。`OPERATOR_HEALTH_TOKEN` 只保存在服务器 Secret Manager 或权限为 `0600` 的 `.env`，不得进入 Nginx 公网路由、浏览器、前端包、命令行参数、Git 或日志。

## Outbox 死信受控重放

先根据健康接口确认存在 dead letter，再在服务器内只查询必要元数据；不要读取或复制 `payload_json`、`headers_json`：

```bash
docker compose exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "
    SELECT id, event_type, attempt_count, version, created_at, last_error_code
    FROM outbox_events
    WHERE status = '\''dead_letter'\''
    ORDER BY created_at
    LIMIT 20;
  "'
```

修复根因后，对单个事件先 dry-run。`--reason` 只接受 3–64 位小写原因代码，不得写姓名、电话、token 或故障原文：

```bash
docker compose run --rm api /app/.venv/bin/python -m app.outbox_replay \
  --event-id 00000000-0000-0000-0000-000000000000 \
  --reason projection.fixed
```

复核 dry-run 返回的事件类型、状态和版本后，使用同一 UUID、原因和版本执行。版本或状态已变化时命令安全拒绝：

```bash
docker compose run --rm api /app/.venv/bin/python -m app.outbox_replay \
  --event-id 00000000-0000-0000-0000-000000000000 \
  --reason projection.fixed \
  --execute \
  --expected-version 3
```

执行后事件回到 `pending`、尝试次数归零，由常驻 Outbox worker 正常抢占。随后检查 `/health/outbox`，确认 pending/dead-letter 数下降且没有新的失败。禁止批量 SQL 改状态、直接清空死信或把该命令暴露为公网接口。

## 依赖故障与降级

| 故障 | 对外行为 | 操作要求 |
|---|---|---|
| PostgreSQL 不可用或连接池超时 | `/health/ready` 返回 503；业务读写安全失败，不回显连接串或 SQL | 从负载均衡摘除 API，停止写入，先恢复数据库；不要反复重启制造连接风暴 |
| Outbox worker 不可用 | API 和已提交业务事实保持可用；通知/统计失效留在队列，详细健康为 unavailable/degraded | 优先恢复 Outbox；确认积压年龄下降和无新增 dead letter 后再关闭告警 |
| Export worker 不可用或任务失败 | 创建请求仍可进入有界队列；任务显示 queued/failed，不阻塞 API | 恢复 worker；只对非终止失败使用受控重试，资源超限必须缩小筛选范围 |
| Statistics worker 延迟或 dead letter | Dashboard 显示 delayed/首次构建中，不回退对全量业务表实时聚合 | 恢复 worker，处理 dead letter；必要时在受控维护窗口执行 `--rebuild-all` |
| worker 事件循环卡死 | 对应 Compose 容器变为 unhealthy 并由编排/值班流程处理 | 保存日志和任务 ID，确认锁超时回收后再观察新实例接管 |

健康检查通过后再执行登录、选择小区、一个只读查询和一个可回滚的治理写入 smoke。Nginx 必须透传 `X-Request-ID`，并保留服务端安全响应头。

## 备份与恢复

每日备份由服务器 cron 调用 `backup.sh`，默认保留 14 天：

```cron
17 2 * * * /opt/property-parking/deploy/self-hosted/backup.sh >>/var/log/property-parking-backup.log 2>&1
```

`backup.sh` 生成权限受限的 `property_parking_*.sql.gz`。当前单机每日全量备份基线目标为 RPO 不超过 24 小时、演练后的 RTO 不超过 4 小时；需要更低 RPO 时必须增加 WAL/PITR 和异机备份，不能把每日 dump 描述为实时灾备。每次发布前必须额外保存一份不受短期保留策略清理的发布点备份，并记录 SHA-256。恢复不得直接覆盖仍在服务的数据库；先停写、保留故障现场，再恢复到新建数据库进行校验：

```bash
gzip -t /opt/property-parking/backups/property_parking_UTC.sql.gz
sha256sum /opt/property-parking/backups/property_parking_UTC.sql.gz
docker compose exec -T postgres sh -c \
  'createdb -U "$POSTGRES_USER" property_parking_restore_check'
gzip -dc /opt/property-parking/backups/property_parking_UTC.sql.gz \
  | docker compose exec -T postgres sh -c \
      'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d property_parking_restore_check'
docker compose exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d property_parking_restore_check -c "TABLE alembic_version;"'
```

环境变量引用必须来自服务器受控 shell/`.env`，不要把真实密码写进命令历史。恢复校验至少包含 migration head、核心表数量、业务抽样和附件/导出对象可读性。仓库的 `scripts/verify-local-backup-restore.sh` 只用于 loopback 本地 PostgreSQL 演练，固定测试库名，不能代替生产恢复流程。

## 回滚

回滚前必须具备：上一版不可变镜像/commit、发布前数据库与三个文件 volume 备份、明确的 schema 兼容判断和停写窗口。默认流程：

1. 从负载均衡摘除 API 或切维护页，停止所有写入和 worker。
2. 保存当前失败版本日志、`X-Request-ID`、数据库和文件快照。
3. 若新版本未写入不可逆业务事实且旧代码可读取当前 schema，只回滚 API/worker 镜像。
4. 若 schema 或数据已不兼容，恢复发布前数据库到新数据库、恢复同时间点文件 volume，再切换受控连接配置。
5. 启动上一版 API/worker，依次检查 live、ready、outbox、runtime 和关键业务 smoke。

不得在生产直接执行未验证的 Alembic downgrade，也不得用 `docker compose down -v`、删除 volume 或清库作为回滚手段。
