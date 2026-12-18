#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODE="${1:---full}"
if [[ "$MODE" != "--quick" && "$MODE" != "--full" ]]; then
  echo "Usage: ./scripts/verify.sh [--quick|--full]"
  exit 2
fi

if ! command -v rg >/dev/null 2>&1; then
  if command -v rg.exe >/dev/null 2>&1; then
    rg() {
      rg.exe "$@"
    }
  else
    echo "FAIL ripgrep is required"
    exit 1
  fi
fi

PYTHON_BIN=""
for candidate in python3.12 python3 python.exe python; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" --version >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v "$candidate")"
    break
  fi
done
if [[ -z "$PYTHON_BIN" ]]; then
  echo "FAIL Python 3 is required for repository verification"
  exit 1
fi

required=(
  README.md
  AGENTS.md
  01-产品需求文档.md
  02-角色权限矩阵.md
  03-业务状态机.md
  04-前端技术架构.md
  05-后端接口设计.md
  06-数据模型.md
  07-验收标准.md
  08-当前进度与后续开发计划.md
  09-Figma设计与uni-app开发规范.md
  待评审文档.md
  harness/ACCEPTANCE.md
  harness/APPROVAL_POLICY.md
  harness/EVALUATION.md
  harness/GIT_GATES.md
  harness/AUTOMATED_EVIDENCE.md
  harness/TASK_PACKAGE_TEMPLATE.md
  harness/approval-policy.json
  harness/evals/policy-cases.json
  harness/evidence/PHASE-1A-前后端工程骨架-任务包与验收.md
  frontend/package.json
  frontend/scripts/verify-h5-csp.mjs
  frontend/pnpm-lock.yaml
  frontend/pnpm-workspace.yaml
  backend/pyproject.toml
  backend/uv.lock
  backend/alembic.ini
  backend/alembic/env.py
  backend/alembic/versions/20260804_0001_identity_organization.py
  backend/alembic/versions/20260806_0002_workspace_persistence.py
  backend/alembic/versions/20260806_0003_invitations.py
  backend/app/models/workspace_persistence.py
  backend/app/models/invitations.py
  backend/app/domains/organization/invitation_security.py
  backend/app/domains/organization/invitation_service.py
  backend/app/domains/organization/postgres_invitation_gateway.py
  backend/tests/test_workspace_persistence_schema.py
  backend/tests/test_invitation_schema.py
  backend/tests/test_invitation_security.py
  backend/tests/test_invitation_gateway.py
  backend/app/domains/organization/postgres_gateway.py
  backend/tests/test_workspace_persistence_gateway.py
  backend/app/api/v1/tenants.py
  backend/app/api/v1/invitations.py
  backend/app/api/dependencies.py
  backend/app/domains/organization/invitation_schemas.py
  backend/tests/test_invitation_api.py
  backend/app/models/audit_outbox.py
  backend/alembic/versions/20260806_0004_audit_outbox.py
  backend/alembic/versions/20260810_0005_buildings_rooms.py
  backend/alembic/versions/20260811_0006_building_lifecycle_room_details.py
  backend/alembic/versions/20260811_0007_people_room_bindings.py
  backend/alembic/versions/20260811_0008_vehicles_room_bindings.py
  backend/alembic/versions/20260811_0009_property_billing.py
  backend/alembic/versions/20260811_0010_rate_limit_buckets.py
  backend/alembic/versions/20260812_0011_data_import_jobs.py
  backend/alembic/versions/20260812_0012_building_generation_v2.py
  backend/alembic/versions/20260812_0013_room_utilities.py
  backend/alembic/versions/20260813_0014_outbox_runtime.py
  backend/alembic/versions/20260813_0015_subjects.py
  backend/alembic/versions/20260813_0016_plan_catalog.py
  backend/alembic/versions/20260813_0017_custom_rbac_self_scope.py
  backend/alembic/versions/20260813_0018_shops.py
  backend/alembic/versions/20260813_0019_shop_subjects_files.py
  backend/alembic/versions/20260813_0020_shop_billing.py
  backend/alembic/versions/20260813_0021_shop_utilities_payments.py
  backend/alembic/versions/20260813_0022_parking_ledgers.py
  backend/alembic/versions/20260813_0023_parking_relationships.py
  backend/alembic/versions/20260813_0024_parking_billing.py
  backend/alembic/versions/20260813_0025_parking_utilities.py
  backend/alembic/versions/20260814_0026_exports.py
  backend/alembic/versions/20260814_0027_profile_settings.py
  backend/alembic/versions/20260814_0028_notification_queries.py
  backend/alembic/versions/20260814_0029_groups_team_scope.py
  backend/alembic/versions/20260816_0033_community_manage_permission.py
  backend/alembic/versions/20260816_0034_room_features.py
  backend/alembic/versions/20260817_0035_export_formats_asset_history.py
  backend/app/models/profile.py
  backend/app/domains/profile/schemas.py
  backend/app/domains/profile/postgres_repository.py
  backend/app/api/v1/profile.py
  backend/tests/test_profile_settings_api.py
  backend/app/domains/resident/postgres_repository.py
  backend/app/domains/resident/schemas.py
  backend/app/api/v1/resident.py
  backend/tests/test_resident_dashboard_api.py
  backend/app/domains/organization/group_schemas.py
  backend/app/domains/organization/group_service.py
  backend/app/domains/organization/postgres_group_gateway.py
  backend/app/api/v1/groups.py
  backend/tests/test_group_gateway.py
  backend/app/models/exports.py
  backend/app/domains/exports/catalog.py
  backend/app/domains/exports/postgres_repository.py
  backend/app/domains/exports/schemas.py
  backend/app/domains/exports/security.py
  backend/app/core/operational_metrics.py
  backend/app/core/observability.py
  backend/app/core/worker_liveness.py
  backend/app/core/security_headers.py
  backend/app/infrastructure/export_storage.py
  backend/app/api/v1/exports.py
  backend/tests/test_export_storage.py
  backend/tests/test_exports_api.py
  backend/tests/test_exports_domain.py
  backend/tests/test_worker_liveness.py
  backend/app/models/parking.py
  backend/app/domains/parking/schemas.py
  backend/app/domains/parking/service.py
  backend/app/domains/parking/postgres_repository.py
  backend/app/domains/billing/parking_postgres_repository.py
  backend/app/api/v1/parking.py
  backend/tests/test_parking_service.py
  backend/tests/test_parking_api.py
  backend/tests/test_parking_billing_repository.py
  backend/tests/test_parking_billing_api.py
  backend/tests/test_parking_utilities_api.py
  backend/app/domains/statistics/schemas.py
  backend/app/domains/statistics/postgres_repository.py
  backend/app/api/v1/statistics.py
  backend/alembic/versions/20260827_0036_statistics_monthly_snapshots.py
  backend/alembic/versions/20260828_0037_statistics_entitlements.py
  backend/app/models/statistics_snapshots.py
  backend/app/commands_capture_statistics_snapshots.py
  backend/app/domains/statistics/excel.py
  backend/tests/test_statistics_contract.py
  backend/app/models/room_features.py
  backend/app/domains/room_features/catalog.py
  backend/app/domains/room_features/schemas.py
  backend/app/domains/room_features/service.py
  backend/app/domains/room_features/postgres_repository.py
  backend/app/api/v1/room_features.py
  backend/tests/test_room_features_domain.py
  backend/tests/test_room_features_api.py
  backend/app/dev/seed_statistics_performance.py
  backend/tests/test_statistics_performance_tools.py
  backend/tests/test_audit_outbox_schema.py
  backend/app/domains/governance/postgres_gateway.py
  backend/app/domains/governance/audit_schemas.py
  backend/app/domains/governance/audit_repository.py
  backend/app/api/v1/audit.py
  backend/tests/test_governed_action_gateway.py
  backend/tests/test_audit_api.py
  backend/app/models/notifications.py
  backend/app/domains/governance/outbox_worker.py
  backend/app/domains/governance/outbox_replay.py
  backend/app/worker.py
  backend/app/outbox_replay.py
  backend/tests/test_outbox_runtime_schema.py
  backend/tests/test_outbox_worker.py
  backend/tests/test_outbox_replay.py
  backend/tests/test_release_preflight.py
  backend/tests/test_observability.py
  backend/tests/test_release_manifest.py
  backend/tests/test_postdeploy_smoke.py
  backend/tests/test_gitee_release.py
  deploy/self-hosted/compose.yaml
  deploy/self-hosted/README.md
  deploy/self-hosted/.env.example
  deploy/self-hosted/backup.sh
  deploy/self-hosted/preflight.sh
  deploy/self-hosted/create_release_manifest.py
  deploy/self-hosted/postdeploy_smoke.py
  deploy/self-hosted/ci-release.sh
  deploy/self-hosted/rollback.sh
  deploy/self-hosted/nginx-h5.conf
  deploy/self-hosted/OBSERVABILITY.md
  .workflow/gitee-verify.yml
  .workflow/gitee-release.yml
  scripts/ci-gitee-verify.sh
  docs/release/H5-RC-20260814.md
  backend/app/models/buildings.py
  backend/app/release_preflight.py
  backend/app/domains/buildings/schemas.py
  backend/app/domains/buildings/service.py
  backend/app/domains/buildings/postgres_repository.py
  backend/app/api/v1/buildings.py
  backend/tests/test_building_generation.py
  backend/tests/test_buildings_schema.py
  backend/tests/test_buildings_api.py
  backend/tests/test_building_lifecycle.py
  backend/tests/test_building_lifecycle_schema.py
  backend/tests/test_building_lifecycle_api.py
  backend/tests/test_building_active_contract.py
  backend/app/models/people.py
  backend/app/domains/people/security.py
  backend/app/domains/people/schemas.py
  backend/app/domains/people/postgres_repository.py
  backend/app/api/v1/people.py
  backend/tests/test_people_security.py
  backend/tests/test_people_schema.py
  backend/tests/test_people_api.py
  backend/app/domains/subscriptions/schemas.py
  backend/app/domains/subscriptions/service.py
  backend/app/api/v1/subscriptions.py
  backend/tests/test_subscriptions_service.py
  backend/tests/test_subscriptions_api.py
  backend/app/domains/authorization.py
  backend/app/domains/authorization_matrix.py
  backend/tests/test_authorization.py
  backend/tests/test_authorization_matrix.py
  backend/tests/test_authorization_entitlement_api.py
  backend/app/domains/organization/role_schemas.py
  backend/app/domains/organization/role_service.py
  backend/app/domains/organization/postgres_role_gateway.py
  backend/app/domains/organization/resource_scope.py
  backend/app/api/v1/roles.py
  backend/tests/test_role_schemas.py
  backend/tests/test_role_gateway.py
  backend/tests/test_roles_api.py
  backend/tests/test_resource_scope.py
  backend/app/models/shops.py
  backend/app/domains/shops/security.py
  backend/app/domains/shops/schemas.py
  backend/app/domains/shops/service.py
  backend/app/domains/shops/postgres_repository.py
  backend/app/api/v1/shops.py
  backend/tests/test_shops_security.py
  backend/tests/test_shops_schema.py
  backend/tests/test_shops_service.py
  backend/tests/test_shops_api.py
  backend/app/models/vehicles.py
  backend/app/domains/vehicles/security.py
  backend/app/domains/vehicles/schemas.py
  backend/app/domains/vehicles/postgres_repository.py
  backend/app/api/v1/vehicles.py
  backend/tests/test_vehicle_security.py
  backend/tests/test_vehicle_schema.py
  backend/tests/test_vehicle_api.py
  backend/app/models/billing.py
  backend/app/models/files.py
  backend/app/infrastructure/file_storage.py
  backend/app/domains/files/schemas.py
  backend/app/domains/files/postgres_repository.py
  backend/tests/test_file_storage.py
  backend/tests/test_shop_subjects_files_schema.py
  backend/app/domains/billing/schemas.py
  backend/app/domains/billing/service.py
  backend/app/domains/billing/postgres_repository.py
  backend/app/api/v1/billing.py
  backend/tests/test_billing_schema.py
  backend/tests/test_billing_service.py
  backend/tests/test_billing_api.py
  backend/app/models/utilities.py
  backend/app/domains/utilities/schemas.py
  backend/app/domains/utilities/service.py
  backend/app/domains/utilities/postgres_repository.py
  backend/app/api/v1/utilities.py
  backend/tests/test_utilities_schema.py
  backend/tests/test_utilities_service.py
  backend/tests/test_utilities_repository.py
  backend/tests/test_utilities_api.py
  backend/tests/test_workspace_initialization_api.py
  backend/app/infrastructure/wechat.py
  backend/app/infrastructure/rate_limit.py
  backend/app/models/security.py
  backend/app/api/v1/members.py
  backend/app/domains/organization/member_service.py
  backend/app/domains/organization/postgres_member_gateway.py
  backend/tests/test_wechat_provider.py
  backend/tests/test_rate_limit.py
  backend/tests/test_member_gateway.py
  backend/app/models/imports.py
  backend/app/infrastructure/import_workbooks.py
  backend/app/domains/imports/workbook.py
  backend/app/domains/imports/postgres_gateway.py
  backend/app/api/v1/imports.py
  backend/tests/test_import_workbook.py
  backend/tests/test_import_api.py
  harness/evidence/PHASE-1D-身份组织权限与会话数据库基线-任务包与验收.md
  harness/evidence/PHASE-1E-A-微信身份保护与不透明会话令牌-任务包与验收.md
  harness/evidence/PHASE-1E-B-隐私同意微信身份与原子登录接口-任务包与验收.md
  harness/evidence/PHASE-1E-C-会话刷新退出与租户小区作用域绑定-任务包与验收.md
  harness/evidence/PHASE-1F-A-前端登录会话恢复刷新与安全退出-任务包与验收.md
  harness/evidence/PHASE-1F-B-A-创建或加入物业的首次初始化引导-任务包与验收.md
  harness/evidence/PHASE-1F-C-A-可绑定租户小区作用域查询接口-任务包与验收.md
  harness/evidence/PHASE-1F-C-B-前端小区选择会话绑定与深链守卫-任务包与验收.md
  harness/evidence/PHASE-1F-C-C-当前小区展示与切换入口-任务包与验收.md
  harness/evidence/PHASE-1F-B-B-A-新物业工作区原子初始化领域契约-任务包与验收.md
  openapi/README.md
  openapi/openapi.json
  scripts/check_harness.py
  scripts/check_acceptance_evidence.py
  scripts/check-production-security.sh
  scripts/check-dependency-security.sh
  scripts/check-operational-resilience.sh
  scripts/check-real-e2e-boundary.sh
  scripts/run_integration_tests.py
  scripts/verify-integration.sh
  scripts/reset-h5-demo.sh
  scripts/reset-statistics-performance.sh
  scripts/verify-local-backup-restore.sh
  scripts/smoke-h5-real.sh
  scripts/start-h5-local.sh
  frontend/playwright.config.ts
  frontend/playwright.real.config.ts
  frontend/e2e-real/auth-core.spec.ts
  frontend/e2e-real/audit-log.spec.ts
  frontend/e2e-real/people-vehicles-billing.spec.ts
  frontend/e2e-real/subscription-entitlements.spec.ts
  frontend/e2e-real/roles-scopes.spec.ts
  frontend/e2e-real/authorization-matrix.spec.ts
  frontend/e2e-real/utilities-permissions.spec.ts
  frontend/e2e-real/shops-ledger.spec.ts
  frontend/e2e-real/parking-ledger-preview.spec.ts
  frontend/e2e-real/statistics-dashboard.spec.ts
  frontend/e2e-real/exports-center.spec.ts
  frontend/e2e-real/profile-settings.spec.ts
  frontend/e2e-real/profile-redesign.spec.ts
  frontend/e2e-real/notifications-center.spec.ts
  frontend/e2e-real/resident-self-dashboard.spec.ts
  frontend/e2e-real/production-navigation.spec.ts
  frontend/src/services/shops.ts
  frontend/src/stores/shops.ts
  frontend/src/pages/shop/model.ts
  frontend/src/pages/shop/index.vue
  frontend/tests/shops-service.test.ts
  frontend/tests/shop-model.test.ts
  frontend/src/services/statistics.ts
  frontend/tests/statistics-service.test.ts
  frontend/src/pages/building-extra/components/RoomFeaturesSection.vue
  frontend/src/pages/statistics/room-features/index.vue
  frontend/e2e/room-features-evidence.spec.ts
  frontend/src/services/exports.ts
  frontend/tests/exports-service.test.ts
  frontend/src/services/profile.ts
  frontend/src/services/settings.ts
  frontend/src/services/notifications.ts
  frontend/src/pages/profile/notifications/index.vue
  frontend/tests/notifications-service.test.ts
  frontend/src/services/resident.ts
  frontend/src/components/resident/ResidentFeesView.vue
  frontend/tests/resident-service.test.ts
  frontend/src/utils/cache.ts
  frontend/src/pages/profile/account/index.vue
  frontend/src/pages/profile/settings/index.vue
  frontend/tests/profile-service.test.ts
  frontend/tests/settings-service.test.ts
  frontend/tests/cache.test.ts
  harness/evidence/runs/NIGHT-10/UI验收记录.md
  harness/evidence/runs/NIGHT-10/ui/01-professional-subscription-mobile-390.png
  harness/evidence/runs/NIGHT-10/ui/02-basic-subscription-mobile-390.png
  harness/evidence/runs/NIGHT-11/UI验收记录.md
  harness/evidence/runs/NIGHT-11/ui/01-role-list-mobile-390.png
  harness/evidence/runs/NIGHT-11/ui/02-role-conflict-mobile-390.png
  harness/evidence/runs/NIGHT-11/ui/03-member-building-scope-mobile-390.png
  harness/evidence/runs/NIGHT-11/ui/04-basic-entitlement-mobile-390.png
  harness/evidence/runs/NIGHT-11/ui/05-self-scope-mobile-390.png
  harness/evidence/runs/NIGHT-11/ui/06-role-list-small-mobile-320.png
  harness/evidence/runs/NIGHT-11/ui/07-role-list-landscape-844x390.png
  harness/evidence/runs/NIGHT-11/ui/08-role-list-desktop-1440.png
  harness/evidence/runs/NIGHT-12/验收记录.md
  harness/evidence/runs/NIGHT-13/验收记录.md
  harness/evidence/runs/NIGHT-13/UI验收记录.md
  harness/evidence/runs/NIGHT-13/ui/01-shops-small-mobile-320.png
  harness/evidence/runs/NIGHT-13/ui/02-shops-mobile-390.png
  harness/evidence/runs/NIGHT-13/ui/03-shops-landscape-844x390.png
  harness/evidence/runs/NIGHT-13/ui/04-shops-desktop-1440.png
  frontend/src/pages/profile/audit/index.vue
  frontend/src/pages/profile/audit/model.ts
  frontend/src/services/audit.ts
  frontend/src/services/subscriptions.ts
  frontend/src/pages/profile/subscription/index.vue
  frontend/src/services/roles.ts
  frontend/src/pages/profile/roles/index.vue
  frontend/src/domain/roles/model.ts
  frontend/tests/subscriptions-service.test.ts
  frontend/tests/subscription-model.test.ts
  frontend/tests/roles-service.test.ts
  frontend/tests/role-model.test.ts
  frontend/tests/audit-model.test.ts
  frontend/tests/audit-service.test.ts
  design-system/property-parking-miniapp/pages/audit-log.md
  design-system/property-parking-miniapp/pages/room-subjects.md
  design-system/property-parking-miniapp/pages/subscription.md
  design-system/property-parking-miniapp/pages/roles.md
  frontend/e2e/evidence.spec.ts
  frontend/e2e/workspace-create-evidence.spec.ts
  frontend/e2e/invitation-join-evidence.spec.ts
  frontend/src/services/invitations.ts
  frontend/tests/invitations-service.test.ts
  backend/tests/api_evidence.py
  backend/tests/test_api_acceptance_evidence.py
  backend/tests/test_api_evidence_redaction.py
  harness/evidence/PHASE-1G-A-Playwright截图与pytest接口验收凭证-任务包与验收.md
  harness/evidence/runs/PHASE-1G-A/api/API验收记录.md
  knowledge_base/README.md
  knowledge_base/KNOWLEDGE_BASE_MANUAL.md
  knowledge_base/TECHNICAL_IMPLEMENTATION_GUIDE.md
  knowledge_base/catalog/features.json
  knowledge_base/catalog/quality-baseline.json
  knowledge_base/catalog/review.json
  knowledge_base/store.py
  knowledge_base/cli.py
  knowledge_base/runtime.sh
  knowledge_base/server.py
  knowledge_base/web/index.html
  knowledge_base/web/styles.css
  knowledge_base/web/app.js
  knowledge_base/start.sh
  knowledge_base/update.sh
  knowledge_base/verify.sh
  knowledge_base/tests/test_store.py
  knowledge_base/reports/CURRENT_STATUS.md
  harness/evidence/PHASE-1H-A-增量项目知识库与版本状态检索-任务包与验收.md
  harness/evidence/PHASE-1H-B-知识库可复制技术实现手册-任务包与验收.md
  harness/evidence/PHASE-1H-C-本地数据库迁移免逐次审批治理-任务包与验收.md
  harness/evidence/PHASE-1H-D-当前进度盘点与后续开发路线图-任务包与验收.md
  harness/evidence/PHASE-1I-A-工作区套餐订阅与初始化幂等迁移-任务包与验收.md
  harness/evidence/runs/PHASE-1I-A/数据库迁移验收记录.md
  harness/evidence/PHASE-1I-B-工作区原子持久化PostgreSQL适配器-任务包与验收.md
  harness/evidence/runs/PHASE-1I-B/PostgreSQL适配器事务验收记录.md
  harness/evidence/PHASE-1I-C-创建物业HTTP接口与请求响应凭证-任务包与验收.md
  harness/evidence/runs/PHASE-1I-C/api/API验收记录.md
  harness/evidence/PHASE-1I-D-前端创建物业接入与Playwright截图凭证-任务包与验收.md
  harness/evidence/runs/PHASE-1I-D/UI验收记录.md
  harness/evidence/runs/PHASE-1I-D/ui/01-create-workspace-form-mobile.png
  harness/evidence/runs/PHASE-1I-D/ui/02-create-workspace-api-error-mobile.png
  harness/evidence/runs/PHASE-1I-D/ui/03-create-workspace-success-mobile.png
  harness/evidence/PHASE-1J-A-邀请码安全持久化与状态约束迁移-任务包与验收.md
  harness/evidence/runs/PHASE-1J-A/数据库迁移验收记录.md
  harness/evidence/PHASE-1J-B-邀请码HMAC保护与创建撤销原子加入事务-任务包与验收.md
  harness/evidence/runs/PHASE-1J-B/PostgreSQL邀请事务验收记录.md
  harness/evidence/PHASE-1J-C-邀请码创建撤销接受API与请求响应凭证-任务包与验收.md
  harness/evidence/runs/PHASE-1J-C/api/API验收记录.md
  harness/evidence/PHASE-1J-D-前端邀请码加入真实接口与Playwright截图凭证-任务包与验收.md
  harness/evidence/runs/PHASE-1J-D/UI验收记录.md
  harness/evidence/runs/PHASE-1J-D/ui/01-join-invitation-form-mobile.png
  harness/evidence/runs/PHASE-1J-D/ui/02-join-invitation-revoked-mobile.png
  harness/evidence/runs/PHASE-1J-D/ui/03-join-invitation-success-mobile.png
  harness/evidence/PHASE-1K-A-不可变审计动作幂等与最小Outbox迁移-任务包与验收.md
  harness/evidence/runs/PHASE-1K-A/数据库迁移验收记录.md
  harness/evidence/PHASE-1K-B-业务变更审计幂等Outbox原子事务适配器-任务包与验收.md
  harness/evidence/runs/PHASE-1K-B/PostgreSQL原子事务验收记录.md
  harness/evidence/PHASE-1L-A-楼栋单元户号后端纵向切片-任务包与验收.md
  harness/evidence/runs/PHASE-1L-A/数据库迁移验收记录.md
  harness/evidence/runs/PHASE-1L-A/api/API验收记录.md
  harness/evidence/PHASE-1L-C-A-楼栋生命周期与户号业务详情后端纵向切片-任务包与验收.md
  harness/evidence/runs/PHASE-1L-C-A/数据库迁移验收记录.md
  harness/evidence/runs/PHASE-1L-C-A/api/API验收记录.md
  harness/evidence/PHASE-1L-C-B-楼栋生命周期与户号详情前端纵向切片-任务包与验收.md
  harness/evidence/runs/PHASE-1L-C-B/UI验收记录.md
  harness/evidence/PHASE-1M-A-Person手机号保护与户号人员关系后端纵向切片-任务包与验收.md
  harness/evidence/runs/PHASE-1M-A/数据库迁移验收记录.md
  harness/evidence/runs/PHASE-1M-A/api/API验收记录.md
  harness/evidence/PHASE-1M-C-Vehicle车牌保护与户号车辆关系后端纵向切片-任务包与验收.md
  harness/evidence/runs/PHASE-1M-C/数据库迁移验收记录.md
  harness/evidence/runs/PHASE-1M-C/api/API验收记录.md
  harness/evidence/PHASE-1M-D-Vehicle户号车辆关系前端纵向切片-任务包与验收.md
  harness/evidence/runs/PHASE-1M-D/UI验收记录.md
  frontend/e2e/vehicle-room-evidence.spec.ts
  frontend/src/pages/building-extra/components/RoomVehiclesSection.vue
  harness/evidence/runs/PHASE-1M-D/ui/01-vehicles-default-masked-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/02-create-vehicle-form-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/03-create-vehicle-success-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/04-sensitive-vehicle-explicit-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/05-vehicle-duplicate-conflict-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/06-bind-existing-vehicle-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/07-unbind-vehicle-success-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/08-vehicles-small-mobile-320.png
  harness/evidence/runs/PHASE-1M-D/ui/09-vehicles-standard-mobile-375.png
  harness/evidence/runs/PHASE-1M-D/ui/10-vehicles-landscape-844x390.png
  harness/evidence/runs/PHASE-1M-D/ui/11-vehicles-loading-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/12-vehicles-empty-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/13-vehicles-error-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/14-vehicles-no-permission-mobile-390.png
  harness/evidence/runs/PHASE-1M-D/ui/15-vehicles-readonly-mobile-390.png
  harness/evidence/PHASE-1N-物业费账单人工缴费与凭证纵向切片-任务包与验收.md
  harness/evidence/runs/PHASE-1N/数据库迁移验收记录.md
  harness/evidence/runs/PHASE-1N/api/API验收记录.md
  harness/evidence/runs/PHASE-1N/UI验收记录.md
  frontend/e2e/billing-room-evidence.spec.ts
  frontend/src/api/files.ts
  frontend/src/api/upload.ts
  frontend/src/pages/building-extra/components/RoomBillingSection.vue
  frontend/src/services/billing.ts
  frontend/tests/billing-service.test.ts
  frontend/src/components/base/AppIcon.vue
  frontend/src/components/base/AppSearchSelect.vue
  frontend/src/pages/profile/members/index.vue
  frontend/src/pages/profile/import/index.vue
  frontend/src/services/members.ts
  frontend/src/services/imports.ts
  frontend/e2e/import-evidence.spec.ts
  frontend/tests/icon.test.ts
  frontend/tests/member-model.test.ts
  frontend/tests/members-service.test.ts
  frontend/tests/import-files.test.ts
  frontend/tests/import-model.test.ts
  frontend/tests/imports-service.test.ts
  harness/evidence/PRODUCTION-READINESS-生产功能门禁认证成员搜索与导入-任务包与验收.md
  harness/evidence/runs/PRODUCTION-READINESS-IMPORT/api/API验收记录.md
  harness/evidence/runs/PHASE-1N/ui/01-billing-issued-mobile-390.png
  harness/evidence/runs/PHASE-1N/ui/02-billing-payment-proof-mobile-390.png
  harness/evidence/runs/PHASE-1N/ui/03-billing-paid-success-mobile-390.png
  harness/evidence/runs/PHASE-1N/ui/04-billing-paid-small-mobile-320.png
  harness/evidence/runs/PHASE-1N/ui/05-billing-paid-landscape-844x390.png
  harness/evidence/PHASE-1O-户号水电表计月度读数计费快照与更正纵向切片-任务包与验收.md
  harness/evidence/runs/PHASE-1O/api/API验收记录.md
  harness/evidence/runs/PHASE-1O/数据库迁移验收记录.md
  harness/evidence/runs/PHASE-1O/UI验收记录.md
  harness/evidence/runs/PHASE-1O/ui/01-utilities-water-issued-mobile-390.png
  harness/evidence/runs/PHASE-1O/ui/02-utilities-electricity-empty-mobile-390.png
  harness/evidence/runs/PHASE-1O/ui/03-utilities-meter-form-mobile-390.png
  harness/evidence/runs/PHASE-1O/ui/04-utilities-meter-form-small-mobile-320.png
  harness/evidence/runs/PHASE-1O/ui/05-utilities-meter-form-landscape-844x390.png
  harness/evidence/runs/PHASE-1O/ui/06-utilities-no-permission-mobile-375.png
  frontend/e2e/utilities-room-evidence.spec.ts
  frontend/src/components/utilities/RoomUtilitiesSection.vue
  frontend/src/services/utilities.ts
  frontend/tests/utilities-service.test.ts
  frontend/e2e/building-lifecycle-room-evidence.spec.ts
  frontend/src/components/base/AppSelectField.vue
  frontend/src/pages/building-extra/room/index.vue
  harness/evidence/runs/PHASE-1L-C-B/ui/01-building-detail-active-mobile-390.png
  harness/evidence/runs/PHASE-1L-C-B/ui/02-building-name-updated-mobile-390.png
  harness/evidence/runs/PHASE-1L-C-B/ui/04-room-detail-default-mobile-390.png
  harness/evidence/runs/PHASE-1L-C-B/ui/05-room-detail-saved-mobile-390.png
  harness/evidence/runs/PHASE-1L-C-B/ui/06-room-detail-small-mobile-320.png
  harness/evidence/runs/PHASE-1L-C-B/ui/07-room-detail-landscape-844x390.png
  harness/evidence/runs/PHASE-1L-C-B/ui/08-room-detail-no-permission-mobile-390.png
  harness/evidence/runs/20260903-compact-building/ui/01-compact-building-form-mobile-390.png
  harness/evidence/runs/20260903-compact-building/ui/02-compact-building-saved-mobile-390.png
  harness/evidence/PHASE-1K-C-批次一设计系统与认证初始化页面重构-任务包与验收.md
  docs/design/页面与功能覆盖矩阵.md
  docs/design/Figma-Frame与uni-app映射表.md
  frontend/e2e/batch1-design-evidence.spec.ts
  harness/evidence/runs/PHASE-1K-C/UI验收记录.md
  harness/evidence/runs/PHASE-1K-C/figma/state.json
  harness/evidence/runs/PHASE-1K-C/figma/01-cover.png
  harness/evidence/runs/PHASE-1K-C/figma/02-foundations.png
  harness/evidence/runs/PHASE-1K-C/figma/03-button-component.png
  harness/evidence/runs/PHASE-1K-C/figma/04-components.png
  harness/evidence/runs/PHASE-1K-C/figma/05-login-states.png
  harness/evidence/runs/PHASE-1K-C/figma/06-onboarding-states.png
  harness/evidence/runs/PHASE-1K-C/figma/07-scope-states.png
  harness/evidence/runs/PHASE-1K-C/figma/08-approved-batch1.png
  harness/evidence/runs/PHASE-1K-C/ui/01-login-default-desktop-1440.png
  harness/evidence/runs/PHASE-1K-C/ui/02-login-default-mobile-390.png
  harness/evidence/runs/PHASE-1K-C/ui/03-login-default-small-mobile-320.png
  harness/evidence/runs/PHASE-1K-C/ui/04-login-error-small-mobile-320.png
  harness/evidence/runs/PHASE-1K-C/ui/05-onboarding-create-mobile-390.png
  harness/evidence/runs/PHASE-1K-C/ui/06-onboarding-join-mobile-390.png
  harness/evidence/runs/PHASE-1K-C/ui/07-onboarding-error-mobile-390.png
  harness/evidence/runs/PHASE-1K-C/ui/08-scope-loading-mobile-390.png
  harness/evidence/runs/PHASE-1K-C/ui/09-scope-default-mobile-390.png
  harness/evidence/runs/PHASE-1K-C/ui/10-scope-empty-mobile-390.png
  harness/evidence/runs/PHASE-1K-C/ui/11-scope-error-mobile-390.png
  harness/evidence/runs/PHASE-1K-C/ui/12-scope-no-permission-mobile-390.png
  harness/evidence/runs/PHASE-1H-A/UI验收记录.md
  harness/evidence/runs/PHASE-1H-A/ui/01-知识库桌面总览.jpg
  harness/evidence/runs/PHASE-1H-A/ui/02-未开发功能筛选.jpg
  harness/evidence/runs/PHASE-1H-A/ui/03-功能版本与关系图.jpg
  harness/evidence/runs/PHASE-1H-A/ui/04-微信登录全文检索.jpg
  harness/evidence/runs/PHASE-1H-A/ui/05-知识库手机端.jpg
  harness/evidence/runs/PHASE-1H-A/ui/06-手机端关系图.jpg
)

for file in "${required[@]}"; do
  [[ -s "$file" ]] || { echo "FAIL missing or empty: $file"; exit 1; }
done

while IFS= read -r evidence_file; do
  evidence_name="$(basename "$evidence_file")"
  if [[ "$evidence_name" =~ ^PHASE-[0-9]+[A-Z](-[A-Z])*-任务包与验收\.md$ ]] ||
    [[ "$evidence_name" =~ ^HARNESS-[A-Z0-9-]+-任务包与验收\.md$ ]]; then
    echo "FAIL evidence filename lacks a concrete delivery topic: $evidence_file"
    exit 1
  fi
done < <(find harness/evidence -maxdepth 1 -type f -name '*-任务包与验收.md' | sort)

for index in 01 02 03 04 05 06 07 08 09; do
  find docs/assets -maxdepth 1 -type f -name "${index}-*.png" | grep -q . || {
    echo "FAIL missing reference image: ${index}"
    exit 1
  }
done

rg -q "uni-app" 04-前端技术架构.md
rg -q "Vue 3" 04-前端技术架构.md
rg -q "TypeScript" 04-前端技术架构.md
rg -q "FastAPI" 05-后端接口设计.md
rg -q "8 个默认角色|8 种角色" 02-角色权限矩阵.md
rg -q "17 个细粒度权限|17 项细粒度权限" 02-角色权限矩阵.md
rg -q "community.manage" 02-角色权限矩阵.md 05-后端接口设计.md 07-验收标准.md
rg -q "room_feature.read" 02-角色权限矩阵.md 05-后端接口设计.md 07-验收标准.md openapi/openapi.json
rg -q "statistics_room_feature_projections" 05-后端接口设计.md 06-数据模型.md 07-验收标准.md
rg -q "tenant_id" 05-后端接口设计.md 06-数据模型.md
rg -q "幂等" 03-业务状态机.md 05-后端接口设计.md 07-验收标准.md
rg -q "微信审核" 01-产品需求文档.md 07-验收标准.md
rg -q "Building Generation V2" 01-产品需求文档.md 05-后端接口设计.md 07-验收标准.md
rg -q "preview_fingerprint" 05-后端接口设计.md 07-验收标准.md openapi/openapi.json
rg -q '"mode"' openapi/openapi.json
rg -q '"rules"' openapi/openapi.json
rg -q '"explicit"' openapi/openapi.json
rg -q "api/v1/imports/explicit-template" openapi/openapi.json
rg -q "用户已明确批准进入知识库阶段" AGENTS.md
rg -q "更新对应编号文档、任务验收包和知识库 catalog" AGENTS.md
rg -q "Git.*唯一事实源" AGENTS.md knowledge_base/README.md
rg -q "Figma 设计与 uni-app 开发约束|uni-app 开发约束" AGENTS.md
rg -q "UI 测试双轨制" AGENTS.md
rg -q "Playwright.*不能替代微信小程序端验证" AGENTS.md 09-Figma设计与uni-app开发规范.md
rg -q "待评审文档.md" AGENTS.md 09-Figma设计与uni-app开发规范.md
rg -q "REVIEW-[0-9]{8}-[0-9]{3}|当前没有待评审项" 待评审文档.md
rg -q '"default_decision": "deny"' harness/approval-policy.json

if rg -n '>\s*\*' frontend/src --glob '*.scss' --glob '*.css' ||
  rg -n '^[[:space:]]*[^<[:space:]].*>[[:space:]]*\*' frontend/src --glob '*.vue'; then
  echo "FAIL child universal selectors compile to invalid WeChat WXSS; use an explicit child class"
  exit 1
fi

"$PYTHON_BIN" scripts/check-wechat-component-selectors.py || exit 1

"$PYTHON_BIN" scripts/check_harness.py
"$PYTHON_BIN" scripts/check_acceptance_evidence.py
./scripts/check-real-e2e-boundary.sh
./scripts/check-operational-resilience.sh
./knowledge_base/verify.sh --quick

if ! git diff --check; then
  echo "FAIL whitespace errors detected"
  exit 1
fi

if rg --hidden -n \
  'sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----' \
  . \
  --glob '!.git/**' \
  --glob '!**/node_modules/**' \
  --glob '!**/.venv/**' \
  --glob '!**/dist/**' \
  --glob '!**/.pytest_cache/**' \
  --glob '!**/.ruff_cache/**'; then
  echo "FAIL possible secret detected"
  exit 1
fi

echo "PASS quick repository and Harness verification"

if [[ "$MODE" == "--quick" ]]; then
  exit 0
fi

command -v uv >/dev/null 2>&1 || {
  echo "FAIL uv is required for backend verification"
  exit 1
}
command -v pnpm >/dev/null 2>&1 || {
  echo "FAIL pnpm is required for frontend verification"
  exit 1
}
if ! "$PYTHON_BIN" --version 2>&1 | rg -q "Python 3\.12"; then
  echo "FAIL Python 3.12 is required for backend verification"
  exit 1
fi

(
  cd backend
  uv sync --frozen --python 3.12
  uv run ruff check .
  uv run ruff format --check .
  uv run alembic heads
  # 本机 %TEMP%\pytest-of-12703 自 2026-08-25 起被锁死（takeown/icacls 均被拒），
  # pytest 在其中建目录会 PermissionError。用 pytest 官方变量把临时根指到可写目录。
  if [[ -z "${PYTEST_DEBUG_TEMPROOT:-}" ]]; then
    case "$(uname -s)" in
      MINGW*|MSYS*) PYTEST_DEBUG_TEMPROOT="C:/tmp/pytest-root" ;;
      *) PYTEST_DEBUG_TEMPROOT="${TMPDIR:-/tmp}/property-parking-pytest" ;;
    esac
  fi
  mkdir -p "$PYTEST_DEBUG_TEMPROOT"
  export PYTEST_DEBUG_TEMPROOT
  uv run pytest
  uv run python scripts/export_openapi.py --check
)

(
  cd frontend
  pnpm install --frozen-lockfile
  pnpm peers check
  pnpm type-check
  pnpm test
  pnpm evidence:ui
  pnpm build:h5
  pnpm verify:h5-csp
  pnpm build:mp-weixin
)

./scripts/check-production-security.sh
./scripts/check-dependency-security.sh
./scripts/verify-local-backup-restore.sh

"$PYTHON_BIN" scripts/check_acceptance_evidence.py
./knowledge_base/verify.sh --full

echo "PASS full property parking miniapp verification"
