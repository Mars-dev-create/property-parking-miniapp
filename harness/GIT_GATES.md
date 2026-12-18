# Git 门禁配置

本地 Hook 提供快速反馈，远程受保护分支才是最终门禁。两者都需要启用。

## 本地安装

```bash
./scripts/install-git-hooks.sh
```

安装后：

- `pre-commit` 执行 `./scripts/verify.sh --quick`。
- `pre-push` 执行 `./scripts/verify.sh --full`。

Hook 不能替代远程 CI，因为本地 Hook 可以被机器所有者移除。禁止使用 `--no-verify` 绕过失败。

## Gitee 必设项

在仓库管理页面将 `main` 设置为保护分支，并配置：

1. 禁止直接推送和强制推送。
2. 只允许通过 Pull Request 合并。
3. 至少一名人工审核者批准。
4. CI 完整验证通过后才能合并。
5. 数据库、支付、安全、权限和生产配置变更指定额外审核人。
6. 合并前分支必须基于最新 `main`。
7. 禁止自动删除审计和验收证据。

若当前 Gitee 套餐不支持必需状态检查，至少保留保护分支和人工审核，并将 `./scripts/verify.sh --full` 与 `./scripts/verify-integration.sh` 的完整输出作为 PR 验收证据。不能把本地“运行过”当作远程强制门禁。

## CI 最低步骤

```bash
./scripts/verify.sh --full
./scripts/verify-integration.sh
```

`verify-integration.sh` 会从 `backend/.env` 读取本地 PostgreSQL 连接，自动创建两个临时数据库、迁移主库、运行数据库集成测试，并在结束时删除临时库。它不得输出数据库密码；本地没有 PostgreSQL 或没有 CREATEDB 权限时应明确失败，不能静默跳过。

CI 使用占位或专用测试配置，禁止注入生产微信密钥、支付证书或生产数据库凭据。构建产物和测试日志不得包含真实个人数据。

## Gitee Go

仓库使用 Gitee Go 经典流水线：

- `.workflow/gitee-verify.yml` 在指向 `main`/`master` 的 Merge Request 和推送上执行 `scripts/ci-gitee-verify.sh`。
- `.workflow/gitee-release.yml` 仅在推送到 `main`/`master` 后先完整验证，再通过 SSH 在服务器执行 `deploy/self-hosted/ci-release.sh`。

Gitee 仓库保密变量只允许保存部署 SSH 材料，变量名固定为：

- `DEPLOY_SSH_HOST`
- `DEPLOY_SSH_USER`
- `DEPLOY_SSH_PRIVATE_KEY`

生产数据库、微信 AppSecret、支付证书和 `OPERATOR_HEALTH_TOKEN` 只能留在服务器 `/opt/property-parking/deploy/self-hosted/.env`（权限 `0600`）。`ci-gitee-verify.sh` 若在 runner 环境中发现这些密钥会失败关闭。SSH 私钥、Token 和服务器环境变量禁止写入 Git。

验证 runner 必须能运行 Docker（本地备份恢复演练和生产镜像构建）。`ci-gitee-verify.sh` 会补齐 ripgrep、uv、Python 3.12、pnpm 和 Playwright Chromium；缺少 Docker 时不得跳过检查。若 Gitee 云端主机没有 Docker，改用已安装 Docker 的自建 runner，不要降低 `./scripts/verify.sh --full` 断言。
