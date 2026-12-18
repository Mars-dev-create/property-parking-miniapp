import json
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_dockerfile_uses_locked_runtime_and_cloudrun_port() -> None:
    dockerfile = (BACKEND_ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert "uv export" in dockerfile
    assert "--frozen" in dockerfile
    assert "--no-emit-project" in dockerfile
    assert "uv pip install" in dockerfile
    assert "--require-hashes" in dockerfile
    assert 'UV_DEFAULT_INDEX="$UV_DEFAULT_INDEX"' in dockerfile
    assert "ENV PYTHONDONTWRITEBYTECODE=1" in dockerfile
    assert "EXPOSE 8000" in dockerfile
    assert 'CMD ["./docker-entrypoint.sh"]' in dockerfile


def test_dockerfile_prepares_current_governed_storage_roots() -> None:
    dockerfile = (BACKEND_ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert "/app/.data/files" in dockerfile
    assert "/app/.data/import-workbooks" in dockerfile
    assert "/app/.data/exports" in dockerfile
    assert "/app/.data/payment-proofs" not in dockerfile


def test_entrypoint_requires_explicit_migration_switch() -> None:
    entrypoint = (BACKEND_ROOT / "docker-entrypoint.sh").read_text(encoding="utf-8")

    assert "RUN_DATABASE_MIGRATIONS:-false" in entrypoint
    assert "alembic upgrade head" in entrypoint
    assert '--host 0.0.0.0 --port "$port"' in entrypoint


def test_dockerignore_excludes_secrets_and_runtime_data() -> None:
    ignored = set((BACKEND_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines())

    assert {".env", ".env.*", ".data", "tests"} <= ignored


def test_manifest_keeps_real_wechat_appid() -> None:
    manifest = json.loads(
        (BACKEND_ROOT.parent / "frontend" / "src" / "manifest.json").read_text(encoding="utf-8")
    )

    assert manifest["mp-weixin"]["appid"] == "wx8b9bca35a1af298a"
