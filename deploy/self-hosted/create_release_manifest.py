#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

RELEASE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
IMAGE_DIGEST_PATTERN = re.compile(r"^(?:[^\s@]+@)?sha256:[0-9a-f]{64}$")


@dataclass(frozen=True)
class TreeSummary:
    sha256: str
    file_count: int
    total_bytes: int


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def summarize_tree(directory: Path) -> TreeSummary:
    if not directory.is_dir():
        raise ValueError(f"artifact directory is missing: {directory.name}")
    digest = hashlib.sha256()
    file_count = 0
    total_bytes = 0
    for path in sorted(candidate for candidate in directory.rglob("*") if candidate.is_file()):
        relative_path = path.relative_to(directory).as_posix()
        file_size = path.stat().st_size
        file_digest = sha256_file(path)
        digest.update(relative_path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(file_size).encode("ascii"))
        digest.update(b"\0")
        digest.update(file_digest.encode("ascii"))
        digest.update(b"\n")
        file_count += 1
        total_bytes += file_size
    if file_count == 0:
        raise ValueError(f"artifact directory is empty: {directory.name}")
    return TreeSummary(
        sha256=digest.hexdigest(),
        file_count=file_count,
        total_bytes=total_bytes,
    )


def migration_head(versions_directory: Path) -> str:
    revisions: set[str] = set()
    referenced_revisions: set[str] = set()
    for path in sorted(versions_directory.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        values: dict[str, Any] = {}
        for node in tree.body:
            target: ast.expr | None = None
            value: ast.expr | None = None
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target = node.targets[0]
                value = node.value
            elif isinstance(node, ast.AnnAssign):
                target = node.target
                value = node.value
            if (
                isinstance(target, ast.Name)
                and target.id in {"revision", "down_revision"}
                and value is not None
            ):
                values[target.id] = ast.literal_eval(value)
        revision = values.get("revision")
        if not isinstance(revision, str) or not revision:
            continue
        revisions.add(revision)
        down_revision = values.get("down_revision")
        if isinstance(down_revision, str):
            referenced_revisions.add(down_revision)
        elif isinstance(down_revision, tuple):
            referenced_revisions.update(
                item for item in down_revision if isinstance(item, str) and item
            )
    heads = revisions - referenced_revisions
    if len(heads) != 1:
        raise ValueError("release manifest requires exactly one Alembic migration head")
    return heads.pop()


def git_output(repo_root: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def validate_release_id(release_id: str) -> str:
    if not RELEASE_ID_PATTERN.fullmatch(release_id):
        raise ValueError("release id must use 1-64 letters, digits, dots, underscores, or dashes")
    return release_id


def validate_image_digest(image_digest: str) -> str:
    normalized = image_digest.strip()
    if not IMAGE_DIGEST_PATTERN.fullmatch(normalized):
        raise ValueError(
            "backend image digest must be a sha256 digest or immutable image reference"
        )
    return normalized


def build_manifest(
    *,
    repo_root: Path,
    release_id: str,
    backend_image_digest: str,
    created_at: datetime | None = None,
) -> dict[str, Any]:
    normalized_release_id = validate_release_id(release_id)
    normalized_image_digest = validate_image_digest(backend_image_digest)
    status = git_output(repo_root, "status", "--porcelain=v1", "--untracked-files=all")
    if status:
        raise ValueError("release manifest requires a clean Git worktree")

    h5_summary = summarize_tree(repo_root / "frontend" / "dist" / "build" / "h5")
    mini_program_summary = summarize_tree(repo_root / "frontend" / "dist" / "build" / "mp-weixin")
    openapi_path = repo_root / "openapi" / "openapi.json"
    if not openapi_path.is_file():
        raise ValueError("OpenAPI snapshot is missing")

    timestamp = created_at or datetime.now(UTC)
    if timestamp.tzinfo is None:
        raise ValueError("release manifest timestamp must be timezone-aware")
    return {
        "schema_version": 1,
        "release_id": normalized_release_id,
        "created_at": timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "source": {
            "branch": git_output(repo_root, "branch", "--show-current"),
            "commit": git_output(repo_root, "rev-parse", "HEAD"),
            "worktree_clean": True,
        },
        "database": {
            "migration_head": migration_head(repo_root / "backend" / "alembic" / "versions")
        },
        "contracts": {"openapi_sha256": sha256_file(openapi_path)},
        "artifacts": {
            "h5": asdict(h5_summary),
            "mp_weixin": asdict(mini_program_summary),
            "backend_image_digest": normalized_image_digest,
        },
    }


def write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    if path.exists():
        raise ValueError("release manifest output already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            json.dump(manifest, target, ensure_ascii=False, indent=2, sort_keys=True)
            target.write("\n")
            target.flush()
            os.fsync(target.fileno())
        os.chmod(temporary_path, 0o444)
        os.replace(temporary_path, path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create an immutable source and artifact release manifest."
    )
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backend-image-digest", required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    try:
        manifest = build_manifest(
            repo_root=repo_root,
            release_id=args.release_id,
            backend_image_digest=args.backend_image_digest,
        )
        write_manifest(args.output.resolve(), manifest)
    except (OSError, subprocess.CalledProcessError, SyntaxError, ValueError) as error:
        print(f"release manifest failed: {error}")
        return 1
    print(f"release manifest written: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
