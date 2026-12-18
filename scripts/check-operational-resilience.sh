#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON_BIN=""
for candidate in python3.12 python3 python.exe python; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" --version >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v "$candidate")"
    break
  fi
done
if [[ -z "$PYTHON_BIN" ]]; then
  echo "FAIL Python 3 is required for operational resilience verification"
  exit 1
fi

"$PYTHON_BIN" - <<'PY'
import re
from pathlib import Path

compose = Path("deploy/self-hosted/compose.yaml").read_text(encoding="utf-8")
budgets = {
    "postgres": ("1024m", "1.0"),
    "api": ("768m", "1.0"),
    "outbox-worker": ("512m", "0.5"),
    "export-worker": ("768m", "1.0"),
}

for service, (memory, cpus) in budgets.items():
    match = re.search(
        rf"^  {re.escape(service)}:\n(?P<body>.*?)(?=^  [A-Za-z0-9_-]+:|\Z)",
        compose,
        flags=re.MULTILINE | re.DOTALL,
    )
    if match is None:
        raise SystemExit(f"FAIL missing Compose service: {service}")
    body = match.group("body")
    if f"    mem_limit: {memory}\n" not in body:
        raise SystemExit(f"FAIL {service} memory budget is not {memory}")
    if f"    cpus: {cpus}\n" not in body:
        raise SystemExit(f"FAIL {service} CPU budget is not {cpus}")
    if service.endswith("worker") and "app.core.worker_liveness" not in body:
        raise SystemExit(f"FAIL {service} lacks the worker liveness healthcheck")

build_script = Path("deploy/self-hosted/build-images.sh").read_text(encoding="utf-8")
for service in ("api", "outbox-worker", "export-worker"):
    if service not in build_script:
        raise SystemExit(f"FAIL image build script omits {service}")

required_contracts = {
    "backend/app/core/worker_liveness.py": [
        "worker_heartbeat_is_fresh",
        "maintain_worker_heartbeat",
    ],
    "backend/tests/test_health.py": [
        "test_old_outbox_backlog_is_degraded_even_without_failed_rows",
        "test_missing_outbox_worker_is_unavailable",
        "test_export_failures_stale_locks_and_old_queue_are_degraded",
        "test_statistics_failures_dead_letters_and_delay_are_degraded",
        "test_saturated_api_database_pool_is_degraded",
    ],
    "deploy/self-hosted/README.md": [
        "OPERATOR_HEALTH_TOKEN",
        "应用单实例最大占用 16 条数据库连接",
        "依赖故障与降级",
        "RPO 不超过 24 小时",
        "postdeploy_smoke.py",
        "Gitee Go",
        "ci-release.sh",
        "current 只在验证后切换",
    ],
    "harness/GIT_GATES.md": [
        "Gitee Go",
        "DEPLOY_SSH_PRIVATE_KEY",
        "ci-gitee-verify.sh",
    ],
    "deploy/self-hosted/ci-release.sh": [
        "postdeploy_smoke.py",
        "switch_h5_current",
        "schema already changed; skipping automatic image rollback",
        "docker compose down -v",
    ],
    "deploy/self-hosted/rollback.sh": [
        "database restore is not allowed from automatic rollback",
        "--no-build",
    ],
    "scripts/ci-gitee-verify.sh": [
        "./scripts/verify.sh --full",
        "FAIL CI must not receive production secret",
    ],
    "deploy/self-hosted/nginx-h5.conf": [
        "Content-Security-Policy",
        "Permissions-Policy",
        "https://api.joesix.cloud",
    ],
    "deploy/self-hosted/postdeploy_smoke.py": [
        "api.outbox",
        "api.runtime",
        "cors.put",
        "X-Request-ID",
    ],
    "deploy/self-hosted/OBSERVABILITY.md": [
        "sampled_runtime_trace_id",
        "TelemetryMissing",
        "ApiErrorRate",
        "连续两次异常",
        "触发与恢复演练",
    ],
    "backend/app/core/observability.py": [
        "SafeJsonLogFormatter",
        "wechat_code",
        "trace_id",
        "OTLPSpanExporter",
        "OTLPMetricExporter",
    ],
}
for raw_path, snippets in required_contracts.items():
    body = Path(raw_path).read_text(encoding="utf-8")
    for snippet in snippets:
        if raw_path.endswith("ci-release.sh") and snippet == "docker compose down -v":
            if snippet in body:
                raise SystemExit(f"FAIL {raw_path} must not use {snippet}")
            continue
        if snippet not in body:
            raise SystemExit(f"FAIL {raw_path} lacks operational contract: {snippet}")
PY

if command -v docker >/dev/null 2>&1 && [[ -f deploy/self-hosted/.env ]]; then
  docker compose -f deploy/self-hosted/compose.yaml config --quiet
fi

echo "PASS operational resilience contract"
