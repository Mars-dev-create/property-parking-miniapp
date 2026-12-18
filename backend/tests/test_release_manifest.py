from __future__ import annotations

import importlib.util
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pytest


def load_release_manifest_module() -> ModuleType:
    path = (
        Path(__file__).resolve().parents[2]
        / "deploy"
        / "self-hosted"
        / "create_release_manifest.py"
    )
    spec = importlib.util.spec_from_file_location("create_release_manifest", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


release_manifest = load_release_manifest_module()


def initialize_release_repo(root: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "Release Test"], cwd=root, check=True)
    subprocess.run(
        ["git", "config", "user.email", "release-test@example.invalid"],
        cwd=root,
        check=True,
    )
    (root / "frontend" / "dist" / "build" / "h5").mkdir(parents=True)
    (root / "frontend" / "dist" / "build" / "mp-weixin").mkdir(parents=True)
    (root / "frontend" / "dist" / "build" / "h5" / "index.html").write_text("h5", encoding="utf-8")
    (root / "frontend" / "dist" / "build" / "mp-weixin" / "app.js").write_text(
        "mini", encoding="utf-8"
    )
    (root / "openapi").mkdir()
    (root / "openapi" / "openapi.json").write_text("{}\n", encoding="utf-8")
    versions = root / "backend" / "alembic" / "versions"
    versions.mkdir(parents=True)
    (versions / "0001_initial.py").write_text(
        'revision = "0001"\ndown_revision = None\n', encoding="utf-8"
    )
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "release fixture"], cwd=root, check=True)


def test_tree_summary_is_deterministic_and_content_sensitive(tmp_path: Path) -> None:
    artifact = tmp_path / "artifact"
    artifact.mkdir()
    (artifact / "b.txt").write_text("two", encoding="utf-8")
    (artifact / "a.txt").write_text("one", encoding="utf-8")
    initial = release_manifest.summarize_tree(artifact)
    repeated = release_manifest.summarize_tree(artifact)
    assert initial == repeated
    assert initial.file_count == 2
    assert initial.total_bytes == 6

    (artifact / "a.txt").write_text("changed", encoding="utf-8")
    assert release_manifest.summarize_tree(artifact).sha256 != initial.sha256


def test_migration_head_requires_one_head(tmp_path: Path) -> None:
    versions = tmp_path / "versions"
    versions.mkdir()
    (versions / "0001.py").write_text('revision = "0001"\ndown_revision = None\n', encoding="utf-8")
    (versions / "0002.py").write_text(
        'revision: str = "0002"\ndown_revision: str | None = "0001"\n', encoding="utf-8"
    )
    assert release_manifest.migration_head(versions) == "0002"

    (versions / "parallel.py").write_text(
        'revision = "parallel"\ndown_revision = "0001"\n', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="exactly one"):
        release_manifest.migration_head(versions)


def test_repository_migration_head_matches_release_baseline() -> None:
    versions = Path(__file__).resolve().parent.parent / "alembic" / "versions"
    assert release_manifest.migration_head(versions) == "20261214_0081"


def test_build_manifest_binds_clean_source_contract_and_artifacts(tmp_path: Path) -> None:
    initialize_release_repo(tmp_path)
    manifest = release_manifest.build_manifest(
        repo_root=tmp_path,
        release_id="2026.08.15-rc1",
        backend_image_digest=f"sha256:{'a' * 64}",
        created_at=datetime(2026, 8, 15, tzinfo=UTC),
    )
    assert manifest["release_id"] == "2026.08.15-rc1"
    assert manifest["created_at"] == "2026-08-15T00:00:00Z"
    assert manifest["source"]["worktree_clean"] is True
    assert len(manifest["source"]["commit"]) == 40
    assert manifest["database"]["migration_head"] == "0001"
    assert manifest["artifacts"]["h5"]["file_count"] == 1
    assert manifest["artifacts"]["mp_weixin"]["file_count"] == 1


def test_build_manifest_rejects_dirty_source_and_mutable_image_reference(tmp_path: Path) -> None:
    initialize_release_repo(tmp_path)
    (tmp_path / "dirty.txt").write_text("dirty", encoding="utf-8")
    with pytest.raises(ValueError, match="clean Git worktree"):
        release_manifest.build_manifest(
            repo_root=tmp_path,
            release_id="rc1",
            backend_image_digest=f"sha256:{'b' * 64}",
        )
    with pytest.raises(ValueError, match="sha256"):
        release_manifest.validate_image_digest("registry.example.test/property:latest")


def test_write_manifest_is_read_only_and_refuses_overwrite(tmp_path: Path) -> None:
    output = tmp_path / "manifest.json"
    release_manifest.write_manifest(output, {"schema_version": 1})
    assert output.read_text(encoding="utf-8").endswith("\n")
    assert output.stat().st_mode & 0o222 == 0
    with pytest.raises(ValueError, match="already exists"):
        release_manifest.write_manifest(output, {"schema_version": 2})

