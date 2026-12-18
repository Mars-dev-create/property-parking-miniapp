#!/bin/bash
# 由 cron 定时调用：检测 Gitee master 是否有新提交，有则走 ci-release.sh 完整发布。
# ci-release.sh 自带 flock、备份、构建、迁移、健康检查和失败回滚。
set -uo pipefail

ROOT=/opt/property-parking
LOG=/var/log/property-parking-autodeploy.log
# 状态文件必须留在工作区之外：ci-release.sh 生成发布清单时要求 Git 工作区干净，
# 任何未跟踪文件都会让 manifest 步骤直接失败。
STATE_DIR=/var/lib/property-parking
STATE=$STATE_DIR/autodeploy-state

export HOME=/root
unset GIT_DIR GIT_WORK_TREE

mkdir -p "$(dirname "$LOG")" "$STATE_DIR"
touch "$LOG"
chmod 640 "$LOG"

log() { printf '[%s] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >> "$LOG"; }

cd "$ROOT" || { log "FATAL 无法进入 $ROOT"; exit 1; }

git config --global --add safe.directory "$ROOT" 2>/dev/null || true

REMOTE_SHA="$(timeout 60 git fetch origin --prune --quiet >/dev/null 2>&1; git rev-parse origin/master 2>/dev/null || true)"
if [ -z "$REMOTE_SHA" ]; then
  log "SKIP 取不到 origin/master"
  exit 0
fi

LOCAL_SHA="$(git rev-parse HEAD 2>/dev/null || echo none)"

if [ "$REMOTE_SHA" = "$LOCAL_SHA" ]; then
  exit 0
fi

log "DETECT 本地 $LOCAL_SHA 远端 $REMOTE_SHA，开始发布"

if [ -f "$STATE" ] && grep -qx "$REMOTE_SHA" "$STATE" 2>/dev/null; then
  log "SKIP $REMOTE_SHA 此前发布失败过，等待人工介入"
  exit 0
fi

printf '%s\n' "$REMOTE_SHA" > "$STATE"
chmod 600 "$STATE"

RELEASE_COMMIT="$REMOTE_SHA" timeout 3600 bash "$ROOT/deploy/self-hosted/ci-release.sh" >> "$LOG" 2>&1
RC=$?

if [ "$RC" -eq 0 ]; then
  log "OK 发布成功 $REMOTE_SHA"
  rm -f "$STATE"
else
  log "FAIL 发布失败 rc=$RC，记录 $REMOTE_SHA 以避免重复触发"
fi
exit "$RC"
