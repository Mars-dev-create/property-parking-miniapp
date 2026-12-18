from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_DIR = ROOT / ".workflow"
CI_VERIFY = ROOT / "scripts" / "ci-gitee-verify.sh"
CI_RELEASE = ROOT / "deploy" / "self-hosted" / "ci-release.sh"
ROLLBACK = ROOT / "deploy" / "self-hosted" / "rollback.sh"
GIT_GATES = ROOT / "harness" / "GIT_GATES.md"
README = ROOT / "deploy" / "self-hosted" / "README.md"


def test_gitee_workflows_exist_and_keep_secrets_out_of_git() -> None:
    verify_yaml = (WORKFLOW_DIR / "gitee-verify.yml").read_text(encoding="utf-8")
    release_yaml = (WORKFLOW_DIR / "gitee-release.yml").read_text(encoding="utf-8")
    assert "bash scripts/ci-gitee-verify.sh" in verify_yaml
    assert 'git show "$RELEASE_COMMIT:deploy/self-hosted/ci-release.sh"' in release_yaml
    assert "bash /tmp/property-parking-ci-release.sh" in release_yaml
    assert "$DEPLOY_SSH_HOST" in release_yaml
    assert "$DEPLOY_SSH_USER" in release_yaml
    assert "$DEPLOY_SSH_PRIVATE_KEY" in release_yaml
    assert "merge_request" in verify_yaml
    assert "merge_request" not in release_yaml
    ssh_commands = release_yaml.split("git show", 1)[0]
    assert "git checkout" not in ssh_commands
    assert "git reset" not in ssh_commands
    release_prefix = release_yaml.split("bash /tmp/property-parking-ci-release.sh", 1)[0]
    assert "git checkout" not in release_prefix
    for body in (verify_yaml, release_yaml):
        lowered = body.lower()
        assert "begin rsa private key" not in lowered
        assert "@aa12345" not in lowered
        assert "wechat_app_secret" not in lowered
        assert "operator_health_token" not in lowered
        assert "postgres_password" not in lowered


def test_ci_verify_rejects_production_secrets_and_runs_full_gate() -> None:
    body = CI_VERIFY.read_text(encoding="utf-8")
    assert "set +o xtrace" in body
    assert "./scripts/verify.sh --full" in body
    assert "./build-images.sh" in body
    assert "FAIL CI must not receive production secret" in body
    for name in (
        "WECHAT_APP_SECRET",
        "OPERATOR_HEALTH_TOKEN",
        "POSTGRES_PASSWORD",
        "DATABASE_URL",
    ):
        assert name in body
    assert "joesix.cloud" in body


def test_ci_release_does_not_leave_new_h5_current_on_failure() -> None:
    body = CI_RELEASE.read_text(encoding="utf-8")
    assert "set +o xtrace" in body
    assert '"$DEPLOY_DIR/backup.sh"' in body
    assert "alembic upgrade head" in body
    assert "postdeploy_smoke.py" in body
    assert "docker compose down -v" not in body
    assert "alembic downgrade" not in body
    before_checkout, _after_checkout = body.split("git checkout --force", 1)
    assert 'previous_commit="$(git rev-parse HEAD)"' in before_checkout
    before_switch, after_switch = body.split('switch_h5_current "$new_h5_dir"', 1)
    assert 'if [[ -n "$previous_h5" ]]; then' in before_switch
    assert "run_smoke" in before_switch
    assert "run_smoke" in after_switch
    assert "rollback_if_safe" in body
    assert "schema already changed; skipping automatic image rollback" in body
    token_loader = body.split("extract_operator_token()", 1)[1].split("run_smoke()", 1)[0]
    assert "echo" not in token_loader
    assert "printf" not in token_loader


def test_ci_release_reads_deployment_origins_from_env_file() -> None:
    body = CI_RELEASE.read_text(encoding="utf-8")
    assert "read_env_value()" in body
    assert "read_env_value PROPERTY_H5_ORIGIN" in body
    assert "read_env_value PROPERTY_API_BASE_URL" in body
    assert "https://h5.joesix.cloud" in body
    assert "https://api.joesix.cloud/api/v1" in body
    assert body.index("read_env_value PROPERTY_API_BASE_URL") < body.index(
        'VITE_API_BASE_URL="$API_BASE_URL"'
    )


def test_ci_release_resolves_built_api_image_without_running_container() -> None:
    body = CI_RELEASE.read_text(encoding="utf-8")
    assert "config --format json" in body
    assert "docker image inspect --format '{{.Id}}' \"$backend_image_ref\"" in body
    assert "images -q api" not in body
    previous_image_probe = (
        "docker inspect --format '{{.Image}} {{.Config.Image}}' \"$container_id\" "
        "2>/dev/null || true"
    )
    assert previous_image_probe in body


def test_rollback_refuses_volume_delete_and_database_restore() -> None:
    body = ROLLBACK.read_text(encoding="utf-8")
    assert "--restore-database" in body
    assert "database restore is not allowed from automatic rollback" in body
    assert "docker compose down -v" not in body
    assert "alembic downgrade" not in body
    assert "ln -sfn" in body
    assert "--no-build" in body


def test_git_gates_and_deploy_docs_describe_gitee_go() -> None:
    gates = GIT_GATES.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8")
    assert "Gitee Go" in gates
    assert "DEPLOY_SSH_PRIVATE_KEY" in gates
    assert "ci-gitee-verify.sh" in gates
    assert "Gitee Go" in readme
    assert "ci-release.sh" in readme
    assert "current 只在验证后切换" in readme
