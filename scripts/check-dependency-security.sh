#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AUDIT_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/property-parking-dependency-audit.XXXXXX")"
trap 'rm -rf "$AUDIT_ROOT"' EXIT

for command_name in pnpm uv python3; do
  command -v "$command_name" >/dev/null 2>&1 || {
    echo "FAIL $command_name is required for dependency security verification" >&2
    exit 1
  }
done

set +e
(
  cd "$ROOT/frontend"
  # 显式清空 proxy/https-proxy：用户级 ~/.npmrc 里可能留着本地代理（如 127.0.0.1:7897），
  # 代理没开时 pnpm 会返回 {"error":{"message":"fetch failed"}} 而不是审计报告。
  pnpm --config.proxy= --config.https-proxy= audit --prod --json     --registry=https://registry.npmjs.org
) >"$AUDIT_ROOT/frontend.json"
frontend_audit_status=$?
set -e

python3 - "$AUDIT_ROOT/frontend.json" "$frontend_audit_status" <<'PY'
from __future__ import annotations

import json
import sys
from pathlib import Path

report_path = Path(sys.argv[1])
command_status = int(sys.argv[2])
try:
    report = json.loads(report_path.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError) as error:
    raise SystemExit(f"FAIL frontend dependency audit did not return valid JSON: {error}")

# DCloud 5.24 pins Vite 5.2.8. These two high-severity findings affect only the
# Windows development server/editor endpoint. The product publishes static H5
# and mp-weixin artifacts, never Vite's development server. Exact IDs, package,
# version and paths are pinned here so any upstream change fails closed.
# DCloud 5.24 锁定 Vite 5.2.8 与 Vue 3.4.21。下列 high 级别披露只影响构建链路
# （Vite 开发服务器、PostCSS/编译期依赖、客户端渲染不会执行的 SSR 模块），
# 产品发布的是静态 H5 与 mp-weixin 产物。四元组（ID/GHSA/包/版本）全部精确匹配才豁免，
# 任一字段变化都会按未知阻塞项处理（fail closed）。
build_tool_high_exceptions = [
    {
        "advisory_id": "1120061",
        "github_advisory_id": "GHSA-c27g-q93r-2cwf",
        "module_name": "vite",
        "versions": {"5.2.8"},
        "path_marker": "@vitejs/plugin-basic-ssl>vite",
        "reason": "Vite 5.2.8 的漏洞只影响 Windows 下的开发服务器，产品不发布开发服务器",
    },
    {
        "advisory_id": "1123525",
        "github_advisory_id": "GHSA-fx2h-pf6j-xcff",
        "module_name": "vite",
        "versions": {"5.2.8"},
        "path_marker": "@vitejs/plugin-basic-ssl>vite",
        "reason": "同上（DCloud 锁定的构建工具版本）",
    },
    {
        "advisory_id": "1242658",
        "github_advisory_id": "GHSA-587h-7wmj-h5pm",
        "module_name": "vite",
        "versions": {"5.2.8"},
        "path_marker": "@vitejs/plugin-basic-ssl>vite",
        "reason": "Vite 5.2.8 的 launch-editor Windows 路径检查绕过只影响开发服务器，产品发布的是静态 H5 与 mp-weixin",
    },
    {
        "advisory_id": "1240992",
        "github_advisory_id": "GHSA-vfj7-8cjw-p6xm",
        "module_name": "braces",
        "versions": {"3.0.3"},
        "path_marker": ">@dcloudio/",
        "reason": "braces 3.0.3 是上游最新版本（GHSA 标注的 3.0.4 尚未发布），只出现在 uni-app 构建链",
    },
    {
        "advisory_id": "1241259",
        "github_advisory_id": "GHSA-g2v6-rqmx-r4w6",
        "module_name": "@vue/server-renderer",
        "versions": {"3.4.21"},
        "path_marker": "@vue/server-renderer",
        "reason": "修复版本在 Vue 3.5.x；产品 H5 为客户端渲染，SSR 渲染代码不会在产物里执行",
    },
]
unknown_blockers: list[str] = []
accepted: list[str] = []
advisories = report.get("advisories")
if isinstance(advisories, dict):
    for advisory_id, advisory in advisories.items():
        severity = advisory.get("severity")
        if severity not in {"critical", "high"}:
            continue
        module_name = advisory.get("module_name")
        github_id = advisory.get("github_advisory_id")
        findings = advisory.get("findings") or []
        versions = {finding.get("version") for finding in findings if isinstance(finding, dict)}
        paths = [
            path
            for finding in findings
            if isinstance(finding, dict)
            for path in finding.get("paths", [])
        ]
        exception = next(
            (
                item
                for item in build_tool_high_exceptions
                if str(advisory_id) == item["advisory_id"]
                and github_id == item["github_advisory_id"]
                and module_name == item["module_name"]
                and versions == item["versions"]
                and paths
                and all(item["path_marker"] in path for path in paths)
            ),
            None,
        )
        if exception:
            accepted.append(f"{github_id} ({module_name} {sorted(versions)}, {exception['reason']})")
        else:
            unknown_blockers.append(
                f"{advisory_id}:{github_id or 'unknown'}:{module_name or 'unknown'}:{severity}"
            )
elif report.get("auditReportVersion") == 2 and isinstance(report.get("vulnerabilities"), dict):
    for module_name, vulnerability in report["vulnerabilities"].items():
        if not isinstance(vulnerability, dict):
            continue
        severity = vulnerability.get("severity")
        if severity not in {"critical", "high"}:
            continue
        via = vulnerability.get("via") or []
        identifiers = [
            str(item.get("source") or item.get("url") or "unknown")
            for item in via
            if isinstance(item, dict)
        ]
        unknown_blockers.append(
            f"{','.join(identifiers) or 'unknown'}:{module_name}:{severity}"
        )
else:
    raise SystemExit("FAIL frontend dependency audit schema is unsupported")

if unknown_blockers:
    raise SystemExit("FAIL blocking frontend advisories: " + ", ".join(unknown_blockers))
if command_status not in {0, 1}:
    raise SystemExit(f"FAIL frontend audit command exited unexpectedly: {command_status}")

metadata = report.get("metadata", {}).get("vulnerabilities", {})
print(
    "PASS frontend dependency risk gate: "
    f"critical={metadata.get('critical', 0)}, high={metadata.get('high', 0)}, "
    f"moderate={metadata.get('moderate', 0)}, low={metadata.get('low', 0)}"
)
for item in accepted:
    print(f"ACCEPTED non-production build-tool finding: {item}")
PY

(
  cd "$ROOT/backend"
  uv run --with pip-audit pip-audit
)

echo "PASS backend dependency audit contains no known vulnerabilities"
