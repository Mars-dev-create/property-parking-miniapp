from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = "1"
ALLOWED_STATUSES = {"done", "partial", "planned", "blocked", "deferred"}
TEXT_EXTENSIONS = {
    ".css",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".md",
    ".py",
    ".scss",
    ".sh",
    ".sql",
    ".toml",
    ".ts",
    ".tsx",
    ".vue",
    ".xml",
    ".yaml",
    ".yml",
}
IGNORED_PARTS = {
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "artifacts",
    "dist",
    "node_modules",
    "unpackage",
}
SENSITIVE_NAMES = {
    ".env",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    "secrets.json",
}
STATUS_REPORT_MANIFEST_PATTERN = re.compile(
    r"^- 清单哈希：`([0-9a-f]{64})`\s*$",
    re.MULTILINE,
)
PRODUCT_CHANGE_PREFIXES = (
    "backend/alembic/",
    "backend/app/",
    "backend/tests/",
    "design-system/",
    "frontend/e2e/",
    "frontend/e2e-real/",
    "frontend/src/",
    "frontend/tests/",
    "harness/evidence/",
    "openapi/",
)
PRODUCT_DOCUMENT_PATTERN = re.compile(r"^0[1-9]-[^/]+\.md$")
CATALOG_PATH = "knowledge_base/catalog/features.json"
CATALOG_REVIEW_PATH = "knowledge_base/catalog/review.json"
QUALITY_BASELINE_PATH = "knowledge_base/catalog/quality-baseline.json"
QUALITY_ISSUE_KEYS = (
    "missing_completion_commit",
    "missing_evidence",
    "missing_tests",
)
REQUIREMENT_PATTERN = re.compile(r"\b(?:FR|AC)-[A-Z]+-\d{3}\b")
PYTHON_ENDPOINT_PATTERN = re.compile(
    r"@router\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)", re.IGNORECASE
)
MARKDOWN_ENDPOINT_PATTERN = re.compile(
    r"\|\s*(GET|POST|PUT|PATCH|DELETE)\s*\|\s*`([^`]+)`", re.IGNORECASE
)
CLIENT_API_PATTERN = re.compile(r"path\s*:\s*[\"'](/[^\"']+)[\"']")
TEST_PATTERNS = (
    re.compile(r"(?:async\s+)?def\s+(test_[A-Za-z0-9_]+)\s*\("),
    re.compile(r"(?:test|it)\(\s*[\"']([^\"']+)[\"']"),
)
TABLE_PATTERNS = (
    re.compile(r"__tablename__\s*=\s*[\"']([a-z][a-z0-9_]*)[\"']"),
    re.compile(r"op\.create_table\(\s*[\"']([a-z][a-z0-9_]*)[\"']"),
)


@dataclass(frozen=True)
class SourceEntity:
    entity_id: str
    entity_type: str
    label: str
    metadata: dict[str, Any]


class KnowledgeConnection(sqlite3.Connection):
    """Connection context manager that also closes the SQLite handle."""

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> bool:
        try:
            return bool(super().__exit__(exc_type, exc_value, traceback))
        finally:
            self.close()


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def content_hash(value: str | bytes) -> str:
    raw = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(raw).hexdigest()


def stable_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def run_git(repository: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return completed.stdout


def connect(database_path: Path, *, readonly: bool = False) -> sqlite3.Connection:
    if readonly:
        connection = sqlite3.connect(
            f"file:{database_path}?mode=ro",
            uri=True,
            timeout=10,
            factory=KnowledgeConnection,
        )
    else:
        database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(
            database_path,
            timeout=30,
            factory=KnowledgeConnection,
        )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    if not readonly:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
    return connection


SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_runs (
    sync_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL,
    head_commit TEXT NOT NULL,
    branch TEXT NOT NULL,
    manifest_hash TEXT,
    stats_json TEXT NOT NULL DEFAULT '{}',
    error TEXT
);

CREATE TABLE IF NOT EXISTS sources (
    path TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    language TEXT NOT NULL,
    title TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    last_changed_commit TEXT,
    indexed_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY,
    path TEXT NOT NULL REFERENCES sources(path),
    chunk_index INTEGER NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    heading TEXT,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    chunk_id UNINDEXED,
    path UNINDEXED,
    title,
    heading,
    content,
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS source_entities (
    entity_id TEXT NOT NULL,
    path TEXT NOT NULL REFERENCES sources(path),
    entity_type TEXT NOT NULL,
    label TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    content_hash TEXT NOT NULL,
    PRIMARY KEY (entity_id, path)
);

CREATE TABLE IF NOT EXISTS features (
    feature_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    area TEXT NOT NULL,
    status TEXT NOT NULL,
    priority TEXT NOT NULL,
    summary TEXT NOT NULL,
    target_phase TEXT,
    completion_commit TEXT,
    completion_branch TEXT,
    requirements_json TEXT NOT NULL,
    source_paths_json TEXT NOT NULL,
    test_paths_json TEXT NOT NULL,
    evidence_paths_json TEXT NOT NULL,
    dependencies_json TEXT NOT NULL,
    risks_json TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS commits (
    commit_sha TEXT PRIMARY KEY,
    parent_shas TEXT NOT NULL,
    committed_at TEXT NOT NULL,
    subject TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS branches (
    branch_name TEXT PRIMARY KEY,
    commit_sha TEXT NOT NULL,
    is_remote INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS commit_files (
    commit_sha TEXT NOT NULL REFERENCES commits(commit_sha),
    path TEXT NOT NULL,
    change_type TEXT NOT NULL,
    PRIMARY KEY (commit_sha, path)
);

CREATE TABLE IF NOT EXISTS graph_nodes (
    node_id TEXT PRIMARY KEY,
    node_type TEXT NOT NULL,
    label TEXT NOT NULL,
    status TEXT,
    source_path TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    content_hash TEXT NOT NULL,
    first_seen_sync TEXT NOT NULL,
    last_changed_sync TEXT NOT NULL,
    deleted_at TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
    node_id UNINDEXED,
    node_type UNINDEXED,
    status UNINDEXED,
    label,
    content,
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS graph_edges (
    edge_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    edge_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    content_hash TEXT NOT NULL,
    first_seen_sync TEXT NOT NULL,
    last_changed_sync TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS change_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    sync_id TEXT NOT NULL,
    entity_kind TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chunks_path ON chunks(path);
CREATE INDEX IF NOT EXISTS idx_source_entities_path ON source_entities(path);
CREATE INDEX IF NOT EXISTS idx_features_status ON features(status);
CREATE INDEX IF NOT EXISTS idx_commit_files_path ON commit_files(path);
CREATE INDEX IF NOT EXISTS idx_graph_nodes_type ON graph_nodes(node_type, deleted_at);
CREATE INDEX IF NOT EXISTS idx_graph_edges_source ON graph_edges(source_id, deleted_at);
CREATE INDEX IF NOT EXISTS idx_graph_edges_target ON graph_edges(target_id, deleted_at);
"""


def ensure_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA)
    connection.execute(
        "INSERT INTO metadata(key, value) VALUES('schema_version', ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (SCHEMA_VERSION,),
    )


def source_kind(path: str) -> str:
    if path.startswith("harness/evidence/"):
        return "evidence"
    if path.startswith("harness/"):
        return "governance"
    if path.startswith("openapi/"):
        return "api_contract"
    if path.startswith("frontend/"):
        return "frontend_code" if "/src/" in path else "frontend_test"
    if path.startswith("backend/"):
        return "backend_code" if "/app/" in path else "backend_test"
    if path.startswith("knowledge_base/"):
        return "knowledge_base"
    if path.endswith(".md"):
        return "document"
    return "repository_file"


def language_for(path: str) -> str:
    suffix = Path(path).suffix.lower()
    return {
        ".css": "css",
        ".html": "html",
        ".js": "javascript",
        ".json": "json",
        ".md": "markdown",
        ".py": "python",
        ".scss": "scss",
        ".sh": "shell",
        ".sql": "sql",
        ".toml": "toml",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".vue": "vue",
        ".xml": "xml",
        ".yaml": "yaml",
        ".yml": "yaml",
    }.get(suffix, "text")


def is_indexable(path: str) -> bool:
    candidate = Path(path)
    if path.startswith("knowledge_base/reports/"):
        # Generated status reports are derivative output. Indexing them would
        # make every sync change its own input and create a perpetual loop.
        return False
    if candidate.suffix.lower() not in TEXT_EXTENSIONS:
        return False
    if any(part in IGNORED_PARTS for part in candidate.parts):
        return False
    name = candidate.name.lower()
    if name in SENSITIVE_NAMES or name.startswith(".env."):
        return False
    if candidate.suffix.lower() in {".key", ".pem", ".p12", ".pfx"}:
        return False
    return True


def tracked_files(
    repository: Path,
    *,
    require_worktree_file: bool = True,
) -> list[str]:
    raw = subprocess.run(
        ["git", "ls-files", "-z", "--cached"],
        cwd=repository,
        check=True,
        capture_output=True,
    ).stdout
    return sorted(
        path.decode("utf-8")
        for path in raw.split(b"\0")
        if path
        and is_indexable(path.decode("utf-8"))
        and (
            not require_worktree_file
            or (repository / path.decode("utf-8")).is_file()
        )
    )


def read_text(path: Path) -> str:
    return decode_text(path.read_bytes())


def decode_text(raw: bytes) -> str:
    if len(raw) > 2_000_000:
        raise ValueError("file is larger than the knowledge indexing limit")
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("file is not supported text")


def read_tree_text(repository: Path, treeish: str, path: str) -> str:
    completed = subprocess.run(
        ["git", "show", f"{treeish}:{path}"],
        cwd=repository,
        check=True,
        capture_output=True,
    )
    return decode_text(completed.stdout)


def staged_texts(repository: Path, paths: list[str]) -> dict[str, str]:
    records = subprocess.run(
        ["git", "ls-files", "-s", "-z"],
        cwd=repository,
        check=True,
        capture_output=True,
    ).stdout.split(b"\0")
    blob_by_path: dict[str, str] = {}
    for record in records:
        if not record:
            continue
        metadata, raw_path = record.split(b"\t", 1)
        _, raw_sha, stage = metadata.split()
        if stage == b"0":
            blob_by_path[raw_path.decode("utf-8")] = raw_sha.decode("ascii")
    selected = [(path, blob_by_path[path]) for path in paths if path in blob_by_path]
    completed = subprocess.run(
        ["git", "cat-file", "--batch"],
        cwd=repository,
        check=True,
        input="".join(f"{sha}\n" for _, sha in selected).encode("ascii"),
        capture_output=True,
    )
    output = completed.stdout
    offset = 0
    contents: dict[str, str] = {}
    for path, _ in selected:
        header_end = output.index(b"\n", offset)
        header = output[offset:header_end].split()
        size = int(header[2])
        start = header_end + 1
        try:
            contents[path] = decode_text(output[start : start + size])
        except ValueError:
            pass
        offset = start + size + 1
    return contents


def document_title(path: str, content: str) -> str:
    for line in content.splitlines()[:40]:
        if line.startswith("# "):
            return line[2:].strip()
    return Path(path).name


def last_changed_commit(repository: Path, path: str) -> str | None:
    value = run_git(repository, "log", "-1", "--format=%H", "--", path).strip()
    return value or None


def chunk_text(path: str, title: str, content: str) -> list[dict[str, Any]]:
    lines = content.splitlines()
    if not lines:
        return []
    chunks: list[dict[str, Any]] = []
    start = 0
    index = 0
    heading = title
    while start < len(lines):
        end = min(len(lines), start + 90)
        selected = lines[start:end]
        for line in selected:
            if line.startswith("#"):
                heading = line.lstrip("#").strip() or heading
        text = "\n".join(selected).strip()
        if text:
            chunks.append(
                {
                    "chunk_id": f"chunk:{path}:{index}",
                    "chunk_index": index,
                    "start_line": start + 1,
                    "end_line": end,
                    "heading": heading,
                    "content": text,
                    "content_hash": content_hash(text),
                }
            )
            index += 1
        if end == len(lines):
            break
        start = max(start + 1, end - 12)
    return chunks


def line_context(content: str, value: str) -> str:
    for line in content.splitlines():
        if value in line:
            cleaned = re.sub(r"\s+", " ", line.strip(" |#\t"))
            return cleaned[:180]
    return value


def add_entity(
    entities: dict[str, SourceEntity],
    entity_id: str,
    entity_type: str,
    label: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    entities[entity_id] = SourceEntity(
        entity_id=entity_id,
        entity_type=entity_type,
        label=label,
        metadata=metadata or {},
    )


def extract_entities(path: str, content: str) -> list[SourceEntity]:
    entities: dict[str, SourceEntity] = {}
    for requirement_id in sorted(set(REQUIREMENT_PATTERN.findall(content))):
        entity_type = "acceptance" if requirement_id.startswith("AC-") else "requirement"
        add_entity(
            entities,
            f"{entity_type}:{requirement_id}",
            entity_type,
            line_context(content, requirement_id),
            {"requirement_id": requirement_id},
        )

    if path == "openapi/openapi.json":
        try:
            payload = json.loads(content)
            for endpoint_path, operations in payload.get("paths", {}).items():
                for method, operation in operations.items():
                    method_upper = method.upper()
                    if method_upper not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                        continue
                    label = f"{method_upper} {endpoint_path}"
                    add_entity(
                        entities,
                        f"endpoint:{label}",
                        "api_endpoint",
                        label,
                        {
                            "summary": operation.get("summary", ""),
                            "operation_id": operation.get("operationId", ""),
                        },
                    )
        except json.JSONDecodeError:
            pass

    for method, endpoint_path in PYTHON_ENDPOINT_PATTERN.findall(content):
        label = f"{method.upper()} {endpoint_path}"
        add_entity(entities, f"route:{path}:{label}", "api_route", label)
    for method, endpoint_path in MARKDOWN_ENDPOINT_PATTERN.findall(content):
        label = f"{method.upper()} {endpoint_path}"
        add_entity(entities, f"documented_endpoint:{label}", "documented_endpoint", label)

    if path.endswith("pages.json"):
        try:
            payload = json.loads(content)
            for page in payload.get("pages", []):
                page_path = page.get("path")
                if page_path:
                    add_entity(
                        entities,
                        f"page:{page_path}",
                        "page",
                        page.get("style", {}).get("navigationBarTitleText", page_path),
                        {"page_path": page_path},
                    )
        except json.JSONDecodeError:
            pass

    for match in CLIENT_API_PATTERN.finditer(content):
        window = content[max(0, match.start() - 260) : match.end() + 80]
        method_match = re.search(r"method\s*:\s*[\"'](GET|POST|PUT|PATCH|DELETE)[\"']", window)
        method = method_match.group(1) if method_match else "GET"
        endpoint_path = match.group(1)
        label = f"{method} {endpoint_path}"
        add_entity(entities, f"client_api:{path}:{label}", "client_api", label)

    for pattern in TABLE_PATTERNS:
        for table_name in pattern.findall(content):
            add_entity(
                entities,
                f"table:{table_name}",
                "database_table",
                table_name,
                {"table_name": table_name},
            )

    if path == "06-数据模型.md":
        for candidate in re.findall(r"`([a-z][a-z0-9_]{2,})`", content):
            if candidate.endswith("s") or "_" in candidate:
                add_entity(
                    entities,
                    f"table:{candidate}",
                    "database_table",
                    candidate,
                    {"documented": True},
                )

    if "/tests/" in f"/{path}" or Path(path).name.startswith("test_"):
        for pattern in TEST_PATTERNS:
            for test_name in pattern.findall(content):
                add_entity(
                    entities,
                    f"test:{path}:{test_name}",
                    "test",
                    test_name,
                    {"test_path": path},
                )
    return sorted(entities.values(), key=lambda item: item.entity_id)


def sync_sources(
    connection: sqlite3.Connection,
    repository: Path,
    sync_id: str,
    treeish: str | None = None,
) -> dict[str, int]:
    current_paths = tracked_files(
        repository,
        require_worktree_file=not bool(treeish),
    )
    staged_content = staged_texts(repository, current_paths) if treeish else {}
    current_set = set(current_paths)
    existing = {
        row["path"]: row
        for row in connection.execute("SELECT path, content_hash, status FROM sources")
    }
    stats = Counter()

    for path in current_paths:
        try:
            content = (
                staged_content[path]
                if treeish
                else read_text(repository / path)
            )
        except (KeyError, ValueError):
            stats["skipped"] += 1
            continue
        digest = content_hash(content)
        previous = existing.get(path)
        if previous and previous["content_hash"] == digest and previous["status"] == "active":
            stats["unchanged"] += 1
            continue

        operation = "added" if previous is None or previous["status"] == "deleted" else "changed"
        title = document_title(path, content)
        connection.execute(
            """
            INSERT INTO sources(
                path, kind, language, title, content_hash, last_changed_commit,
                indexed_at, status, deleted_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, 'active', NULL)
            ON CONFLICT(path) DO UPDATE SET
                kind=excluded.kind,
                language=excluded.language,
                title=excluded.title,
                content_hash=excluded.content_hash,
                last_changed_commit=excluded.last_changed_commit,
                indexed_at=excluded.indexed_at,
                status='active',
                deleted_at=NULL
            """,
            (
                path,
                source_kind(path),
                language_for(path),
                title,
                digest,
                last_changed_commit(repository, path),
                utc_now(),
            ),
        )
        connection.execute("DELETE FROM chunks WHERE path=?", (path,))
        connection.execute("DELETE FROM chunks_fts WHERE path=?", (path,))
        connection.execute("DELETE FROM source_entities WHERE path=?", (path,))

        for chunk in chunk_text(path, title, content):
            connection.execute(
                """
                INSERT INTO chunks(
                    chunk_id, path, chunk_index, start_line, end_line,
                    heading, content, content_hash
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk["chunk_id"],
                    path,
                    chunk["chunk_index"],
                    chunk["start_line"],
                    chunk["end_line"],
                    chunk["heading"],
                    chunk["content"],
                    chunk["content_hash"],
                ),
            )
            connection.execute(
                "INSERT INTO chunks_fts(chunk_id, path, title, heading, content) "
                "VALUES(?, ?, ?, ?, ?)",
                (
                    chunk["chunk_id"],
                    path,
                    title,
                    chunk["heading"],
                    chunk["content"],
                ),
            )
        for entity in extract_entities(path, content):
            entity_digest = content_hash(
                stable_json(
                    {
                        "type": entity.entity_type,
                        "label": entity.label,
                        "metadata": entity.metadata,
                    }
                )
            )
            connection.execute(
                """
                INSERT INTO source_entities(
                    entity_id, path, entity_type, label, metadata_json, content_hash
                ) VALUES(?, ?, ?, ?, ?, ?)
                """,
                (
                    entity.entity_id,
                    path,
                    entity.entity_type,
                    entity.label,
                    stable_json(entity.metadata),
                    entity_digest,
                ),
            )
        connection.execute(
            "INSERT INTO change_events(sync_id, entity_kind, entity_id, operation, occurred_at) "
            "VALUES(?, 'source', ?, ?, ?)",
            (sync_id, path, operation, utc_now()),
        )
        stats[operation] += 1

    for path, row in existing.items():
        if path in current_set or row["status"] == "deleted":
            continue
        connection.execute(
            "UPDATE sources SET status='deleted', deleted_at=?, indexed_at=? WHERE path=?",
            (utc_now(), utc_now(), path),
        )
        connection.execute("DELETE FROM chunks WHERE path=?", (path,))
        connection.execute("DELETE FROM chunks_fts WHERE path=?", (path,))
        connection.execute("DELETE FROM source_entities WHERE path=?", (path,))
        connection.execute(
            "INSERT INTO change_events(sync_id, entity_kind, entity_id, operation, occurred_at) "
            "VALUES(?, 'source', ?, 'deleted', ?)",
            (sync_id, path, utc_now()),
        )
        stats["deleted"] += 1
    return dict(stats)


def parse_catalog(content: str) -> list[dict[str, Any]]:
    payload = json.loads(content)
    features = payload.get("features")
    if not isinstance(features, list):
        raise ValueError("catalog must contain a features list")
    identifiers: set[str] = set()
    for feature in features:
        feature_id = feature.get("id")
        if not feature_id or feature_id in identifiers:
            raise ValueError(f"duplicate or missing feature id: {feature_id}")
        identifiers.add(feature_id)
        if feature.get("status") not in ALLOWED_STATUSES:
            raise ValueError(f"unsupported feature status: {feature.get('status')}")
    return features


def load_catalog(catalog_path: Path) -> list[dict[str, Any]]:
    return parse_catalog(catalog_path.read_text(encoding="utf-8"))


def sync_features(
    connection: sqlite3.Connection,
    catalog_path: Path,
    sync_id: str,
    catalog_content: str | None = None,
) -> dict[str, int]:
    features = parse_catalog(catalog_content) if catalog_content else load_catalog(catalog_path)
    existing = {
        row["feature_id"]: row["content_hash"]
        for row in connection.execute("SELECT feature_id, content_hash FROM features")
    }
    current_ids: set[str] = set()
    stats = Counter()
    for feature in features:
        feature_id = feature["id"]
        current_ids.add(feature_id)
        normalized = {
            "id": feature_id,
            "title": feature["title"],
            "area": feature["area"],
            "status": feature["status"],
            "priority": feature.get("priority", "P1"),
            "summary": feature["summary"],
            "target_phase": feature.get("target_phase"),
            "completion_commit": feature.get("completion_commit"),
            "completion_branch": feature.get("completion_branch"),
            "requirements": feature.get("requirements", []),
            "source_paths": feature.get("source_paths", []),
            "test_paths": feature.get("test_paths", []),
            "evidence_paths": feature.get("evidence_paths", []),
            "depends_on": feature.get("depends_on", []),
            "risks": feature.get("risks", []),
        }
        digest = content_hash(stable_json(normalized))
        operation = "added" if feature_id not in existing else "changed"
        if existing.get(feature_id) == digest:
            stats["unchanged"] += 1
            continue
        connection.execute(
            """
            INSERT INTO features(
                feature_id, title, area, status, priority, summary, target_phase,
                completion_commit, completion_branch, requirements_json,
                source_paths_json, test_paths_json, evidence_paths_json,
                dependencies_json, risks_json, content_hash, updated_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(feature_id) DO UPDATE SET
                title=excluded.title,
                area=excluded.area,
                status=excluded.status,
                priority=excluded.priority,
                summary=excluded.summary,
                target_phase=excluded.target_phase,
                completion_commit=excluded.completion_commit,
                completion_branch=excluded.completion_branch,
                requirements_json=excluded.requirements_json,
                source_paths_json=excluded.source_paths_json,
                test_paths_json=excluded.test_paths_json,
                evidence_paths_json=excluded.evidence_paths_json,
                dependencies_json=excluded.dependencies_json,
                risks_json=excluded.risks_json,
                content_hash=excluded.content_hash,
                updated_at=excluded.updated_at
            """,
            (
                feature_id,
                normalized["title"],
                normalized["area"],
                normalized["status"],
                normalized["priority"],
                normalized["summary"],
                normalized["target_phase"],
                normalized["completion_commit"],
                normalized["completion_branch"],
                stable_json(normalized["requirements"]),
                stable_json(normalized["source_paths"]),
                stable_json(normalized["test_paths"]),
                stable_json(normalized["evidence_paths"]),
                stable_json(normalized["depends_on"]),
                stable_json(normalized["risks"]),
                digest,
                utc_now(),
            ),
        )
        connection.execute(
            "INSERT INTO change_events(sync_id, entity_kind, entity_id, operation, occurred_at) "
            "VALUES(?, 'feature', ?, ?, ?)",
            (sync_id, feature_id, operation, utc_now()),
        )
        stats[operation] += 1
    for feature_id in set(existing) - current_ids:
        connection.execute("DELETE FROM features WHERE feature_id=?", (feature_id,))
        connection.execute(
            "INSERT INTO change_events(sync_id, entity_kind, entity_id, operation, occurred_at) "
            "VALUES(?, 'feature', ?, 'deleted', ?)",
            (sync_id, feature_id, utc_now()),
        )
        stats["deleted"] += 1
    return dict(stats)


def sync_commits(connection: sqlite3.Connection, repository: Path) -> dict[str, int]:
    records = run_git(
        repository,
        "log",
        "--all",
        "--pretty=format:%H%x1f%P%x1f%aI%x1f%s%x1e",
    )
    existing = {
        row["commit_sha"] for row in connection.execute("SELECT commit_sha FROM commits")
    }
    stats = Counter()
    for record in records.split("\x1e"):
        record = record.strip("\n")
        if not record:
            continue
        commit_sha, parents, committed_at, subject = record.split("\x1f", 3)
        connection.execute(
            "INSERT INTO commits(commit_sha, parent_shas, committed_at, subject) "
            "VALUES(?, ?, ?, ?) ON CONFLICT(commit_sha) DO UPDATE SET "
            "parent_shas=excluded.parent_shas, committed_at=excluded.committed_at, "
            "subject=excluded.subject",
            (commit_sha, parents, committed_at, subject),
        )
        stats["unchanged" if commit_sha in existing else "added"] += 1
        changed = subprocess.run(
            [
                "git",
                "diff-tree",
                "--root",
                "--no-commit-id",
                "--name-status",
                "-r",
                "-z",
                commit_sha,
            ],
            cwd=repository,
            check=True,
            capture_output=True,
        ).stdout
        fields = [field for field in changed.split(b"\0") if field]
        connection.execute("DELETE FROM commit_files WHERE commit_sha=?", (commit_sha,))
        index = 0
        while index + 1 < len(fields):
            change_type = fields[index].decode("ascii", errors="replace")[:1]
            index += 1
            # Rename/copy entries contain old path + new path; the new path is
            # the version that belongs to this commit's resulting tree.
            if change_type in {"R", "C"} and index + 1 < len(fields):
                index += 1
            path = fields[index].decode("utf-8")
            index += 1
            connection.execute(
                "INSERT OR REPLACE INTO commit_files(commit_sha, path, change_type) "
                "VALUES(?, ?, ?)",
                (commit_sha, path, change_type),
            )

    connection.execute("DELETE FROM branches")
    refs = run_git(
        repository,
        "for-each-ref",
        "--format=%(refname)%09%(objectname)",
        "refs/heads",
        "refs/remotes/origin",
    )
    for line in refs.splitlines():
        ref_name, commit_sha = line.split("\t", 1)
        if ref_name.endswith("/HEAD"):
            continue
        is_remote = int(ref_name.startswith("refs/remotes/"))
        prefix = "refs/remotes/" if is_remote else "refs/heads/"
        connection.execute(
            "INSERT INTO branches(branch_name, commit_sha, is_remote) VALUES(?, ?, ?)",
            (ref_name.removeprefix(prefix), commit_sha, is_remote),
        )
    return dict(stats)


def node_payload(
    node_type: str,
    label: str,
    *,
    status: str | None = None,
    source_path: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {
        "node_type": node_type,
        "label": label,
        "status": status,
        "source_path": source_path,
        "metadata": metadata or {},
    }
    payload["content_hash"] = content_hash(stable_json(payload))
    return payload


def add_edge(
    edges: dict[str, dict[str, Any]],
    source_id: str,
    edge_type: str,
    target_id: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    edge_id = "edge:" + content_hash(f"{source_id}\0{edge_type}\0{target_id}")[:24]
    payload = {
        "source_id": source_id,
        "edge_type": edge_type,
        "target_id": target_id,
        "metadata": metadata or {},
    }
    payload["content_hash"] = content_hash(stable_json(payload))
    edges[edge_id] = payload


def parse_json_list(row: sqlite3.Row, key: str) -> list[str]:
    return list(json.loads(row[key]))


def rebuild_graph(connection: sqlite3.Connection, sync_id: str) -> dict[str, int]:
    nodes: dict[str, dict[str, Any]] = {
        "repository:property-parking-miniapp": node_payload(
            "repository",
            "物业停车小程序",
            metadata={"repository": "property-parking-miniapp"},
        )
    }
    edges: dict[str, dict[str, Any]] = {}
    repository_id = "repository:property-parking-miniapp"

    active_sources = list(
        connection.execute("SELECT * FROM sources WHERE status='active' ORDER BY path")
    )
    for source in active_sources:
        source_id = f"source:{source['path']}"
        nodes[source_id] = node_payload(
            "source",
            source["title"],
            source_path=source["path"],
            metadata={
                "path": source["path"],
                "kind": source["kind"],
                "language": source["language"],
                "last_changed_commit": source["last_changed_commit"],
            },
        )
        add_edge(edges, repository_id, "contains", source_id)

    grouped_entities: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for entity in connection.execute("SELECT * FROM source_entities ORDER BY entity_id, path"):
        grouped_entities[entity["entity_id"]].append(entity)
    for entity_id, definitions in grouped_entities.items():
        definition = definitions[0]
        paths = [item["path"] for item in definitions]
        nodes[entity_id] = node_payload(
            definition["entity_type"],
            definition["label"],
            source_path=definition["path"],
            metadata={"defined_in": paths},
        )
        for path in paths:
            add_edge(edges, f"source:{path}", "declares", entity_id)

    for feature in connection.execute("SELECT * FROM features ORDER BY feature_id"):
        feature_id = f"feature:{feature['feature_id']}"
        nodes[feature_id] = node_payload(
            "feature",
            feature["title"],
            status=feature["status"],
            metadata={
                "feature_id": feature["feature_id"],
                "area": feature["area"],
                "priority": feature["priority"],
                "summary": feature["summary"],
                "target_phase": feature["target_phase"],
                "completion_commit": feature["completion_commit"],
                "completion_branch": feature["completion_branch"],
            },
        )
        add_edge(edges, repository_id, "tracks", feature_id)
        for requirement_id in parse_json_list(feature, "requirements_json"):
            target = (
                f"acceptance:{requirement_id}"
                if requirement_id.startswith("AC-")
                else f"requirement:{requirement_id}"
            )
            if target in nodes:
                add_edge(edges, feature_id, "governed_by", target)
        for path in parse_json_list(feature, "source_paths_json"):
            target = f"source:{path}"
            if target in nodes:
                add_edge(edges, feature_id, "documented_by", target)
                for entity in connection.execute(
                    "SELECT entity_id FROM source_entities WHERE path=?", (path,)
                ):
                    if entity["entity_id"] in nodes:
                        add_edge(edges, feature_id, "covers", entity["entity_id"])
        test_targets: list[str] = []
        for path in parse_json_list(feature, "test_paths_json"):
            matching_tests = [
                item["entity_id"]
                for item in connection.execute(
                    "SELECT entity_id FROM source_entities "
                    "WHERE path=? AND entity_type='test'",
                    (path,),
                )
            ]
            if matching_tests:
                test_targets.extend(matching_tests)
                for target in matching_tests:
                    add_edge(edges, feature_id, "verified_by", target)
            elif f"source:{path}" in nodes:
                test_targets.append(f"source:{path}")
                add_edge(edges, feature_id, "verified_by", f"source:{path}")
        for requirement_id in parse_json_list(feature, "requirements_json"):
            requirement_node = (
                f"acceptance:{requirement_id}"
                if requirement_id.startswith("AC-")
                else f"requirement:{requirement_id}"
            )
            if requirement_node in nodes:
                for test_target in test_targets:
                    add_edge(edges, requirement_node, "tested_by", test_target)
        for path in parse_json_list(feature, "evidence_paths_json"):
            target = f"source:{path}"
            if target in nodes:
                add_edge(edges, feature_id, "accepted_by", target)
        for dependency in parse_json_list(feature, "dependencies_json"):
            target = f"feature:{dependency}"
            add_edge(edges, feature_id, "depends_on", target)
        if feature["completion_commit"]:
            target = f"commit:{feature['completion_commit']}"
            add_edge(edges, feature_id, "implemented_in", target)

    for commit in connection.execute("SELECT * FROM commits ORDER BY committed_at"):
        node_id = f"commit:{commit['commit_sha']}"
        nodes[node_id] = node_payload(
            "commit",
            f"{commit['commit_sha'][:8]} · {commit['subject']}",
            metadata={
                "commit_sha": commit["commit_sha"],
                "committed_at": commit["committed_at"],
                "subject": commit["subject"],
            },
        )
        add_edge(edges, repository_id, "has_version", node_id)
        for changed in connection.execute(
            "SELECT path, change_type FROM commit_files WHERE commit_sha=?",
            (commit["commit_sha"],),
        ):
            target = f"source:{changed['path']}"
            if target in nodes:
                add_edge(
                    edges,
                    node_id,
                    "changes",
                    target,
                    {"change_type": changed["change_type"]},
                )

    for branch in connection.execute("SELECT * FROM branches ORDER BY branch_name"):
        node_id = f"branch:{branch['branch_name']}"
        nodes[node_id] = node_payload(
            "branch",
            branch["branch_name"],
            metadata={"is_remote": bool(branch["is_remote"])},
        )
        target = f"commit:{branch['commit_sha']}"
        if target in nodes:
            add_edge(edges, node_id, "points_to", target)

    endpoints: dict[tuple[str, str], str] = {}
    for node_id, payload in nodes.items():
        if payload["node_type"] != "api_endpoint":
            continue
        method, endpoint_path = payload["label"].split(" ", 1)
        endpoints[(method, endpoint_path)] = node_id
    for node_id, payload in nodes.items():
        if payload["node_type"] != "client_api":
            continue
        method, client_path = payload["label"].split(" ", 1)
        candidates = [
            endpoint_id
            for (endpoint_method, endpoint_path), endpoint_id in endpoints.items()
            if endpoint_method == method
            and (endpoint_path == client_path or endpoint_path.endswith(client_path))
        ]
        for endpoint_id in candidates:
            add_edge(edges, node_id, "calls_api", endpoint_id)

    stats = Counter()
    _sync_graph_nodes(connection, nodes, sync_id, stats)
    _sync_graph_edges(connection, edges, sync_id, stats)
    connection.execute("DELETE FROM nodes_fts")
    for node_id, payload in nodes.items():
        metadata_text = json.dumps(payload["metadata"], ensure_ascii=False)
        connection.execute(
            "INSERT INTO nodes_fts(node_id, node_type, status, label, content) "
            "VALUES(?, ?, ?, ?, ?)",
            (
                node_id,
                payload["node_type"],
                payload["status"] or "",
                payload["label"],
                metadata_text,
            ),
        )
    return dict(stats)


def _sync_graph_nodes(
    connection: sqlite3.Connection,
    nodes: dict[str, dict[str, Any]],
    sync_id: str,
    stats: Counter[str],
) -> None:
    existing = {
        row["node_id"]: row
        for row in connection.execute(
            "SELECT node_id, content_hash, deleted_at FROM graph_nodes"
        )
    }
    for node_id, payload in nodes.items():
        previous = existing.get(node_id)
        if previous is None or previous["deleted_at"] is not None:
            operation = "added"
            first_seen = sync_id
        elif previous["content_hash"] != payload["content_hash"]:
            operation = "changed"
            first_seen = connection.execute(
                "SELECT first_seen_sync FROM graph_nodes WHERE node_id=?", (node_id,)
            ).fetchone()[0]
        else:
            continue
        connection.execute(
            """
            INSERT INTO graph_nodes(
                node_id, node_type, label, status, source_path, metadata_json,
                content_hash, first_seen_sync, last_changed_sync, deleted_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            ON CONFLICT(node_id) DO UPDATE SET
                node_type=excluded.node_type,
                label=excluded.label,
                status=excluded.status,
                source_path=excluded.source_path,
                metadata_json=excluded.metadata_json,
                content_hash=excluded.content_hash,
                last_changed_sync=excluded.last_changed_sync,
                deleted_at=NULL
            """,
            (
                node_id,
                payload["node_type"],
                payload["label"],
                payload["status"],
                payload["source_path"],
                stable_json(payload["metadata"]),
                payload["content_hash"],
                first_seen,
                sync_id,
            ),
        )
        _record_graph_event(connection, sync_id, "node", node_id, operation)
        stats[f"nodes_{operation}"] += 1
    for node_id, row in existing.items():
        if node_id in nodes or row["deleted_at"] is not None:
            continue
        connection.execute(
            "UPDATE graph_nodes SET deleted_at=?, last_changed_sync=? WHERE node_id=?",
            (utc_now(), sync_id, node_id),
        )
        _record_graph_event(connection, sync_id, "node", node_id, "deleted")
        stats["nodes_deleted"] += 1


def _sync_graph_edges(
    connection: sqlite3.Connection,
    edges: dict[str, dict[str, Any]],
    sync_id: str,
    stats: Counter[str],
) -> None:
    existing = {
        row["edge_id"]: row
        for row in connection.execute(
            "SELECT edge_id, content_hash, deleted_at FROM graph_edges"
        )
    }
    for edge_id, payload in edges.items():
        previous = existing.get(edge_id)
        if previous is None or previous["deleted_at"] is not None:
            operation = "added"
            first_seen = sync_id
        elif previous["content_hash"] != payload["content_hash"]:
            operation = "changed"
            first_seen = connection.execute(
                "SELECT first_seen_sync FROM graph_edges WHERE edge_id=?", (edge_id,)
            ).fetchone()[0]
        else:
            continue
        connection.execute(
            """
            INSERT INTO graph_edges(
                edge_id, source_id, edge_type, target_id, metadata_json,
                content_hash, first_seen_sync, last_changed_sync, deleted_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, NULL)
            ON CONFLICT(edge_id) DO UPDATE SET
                source_id=excluded.source_id,
                edge_type=excluded.edge_type,
                target_id=excluded.target_id,
                metadata_json=excluded.metadata_json,
                content_hash=excluded.content_hash,
                last_changed_sync=excluded.last_changed_sync,
                deleted_at=NULL
            """,
            (
                edge_id,
                payload["source_id"],
                payload["edge_type"],
                payload["target_id"],
                stable_json(payload["metadata"]),
                payload["content_hash"],
                first_seen,
                sync_id,
            ),
        )
        _record_graph_event(connection, sync_id, "edge", edge_id, operation)
        stats[f"edges_{operation}"] += 1
    for edge_id, row in existing.items():
        if edge_id in edges or row["deleted_at"] is not None:
            continue
        connection.execute(
            "UPDATE graph_edges SET deleted_at=?, last_changed_sync=? WHERE edge_id=?",
            (utc_now(), sync_id, edge_id),
        )
        _record_graph_event(connection, sync_id, "edge", edge_id, "deleted")
        stats["edges_deleted"] += 1


def _record_graph_event(
    connection: sqlite3.Connection,
    sync_id: str,
    entity_kind: str,
    entity_id: str,
    operation: str,
) -> None:
    connection.execute(
        "INSERT INTO change_events(sync_id, entity_kind, entity_id, operation, occurred_at) "
        "VALUES(?, ?, ?, ?, ?)",
        (sync_id, entity_kind, entity_id, operation, utc_now()),
    )


def repository_state(repository: Path) -> tuple[str, str]:
    head = run_git(repository, "rev-parse", "HEAD").strip()
    branch = run_git(repository, "branch", "--show-current").strip() or "detached"
    return head, branch


def manifest_hash(
    connection: sqlite3.Connection,
    catalog_path: Path,
    catalog_content: str | None = None,
) -> str:
    entries = [
        f"{row['path']}\0{row['content_hash']}"
        for row in connection.execute(
            "SELECT path, content_hash FROM sources WHERE status='active' ORDER BY path"
        )
    ]
    catalog_value: str | bytes = (
        catalog_content if catalog_content is not None else catalog_path.read_bytes()
    )
    entries.append(f"catalog\0{content_hash(catalog_value)}")
    return content_hash("\n".join(entries))


def repository_manifest_hash(
    repository: Path,
    catalog_path: Path,
    *,
    treeish: str | None = None,
) -> str:
    entries: list[str] = []
    paths = tracked_files(
        repository,
        require_worktree_file=not bool(treeish),
    )
    staged_content = staged_texts(repository, paths) if treeish else {}
    for path in paths:
        try:
            source_content = (
                staged_content[path] if treeish else read_text(repository / path)
            )
        except (KeyError, ValueError):
            continue
        entries.append(f"{path}\0{content_hash(source_content)}")
    catalog_value: str | bytes = (
        read_tree_text(repository, treeish, CATALOG_PATH)
        if treeish
        else catalog_path.read_bytes()
    )
    entries.append(f"catalog\0{content_hash(catalog_value)}")
    return content_hash("\n".join(entries))


def report_manifest_hash(report_path: Path) -> str | None:
    if not report_path.is_file():
        return None
    match = STATUS_REPORT_MANIFEST_PATTERN.search(
        report_path.read_text(encoding="utf-8")
    )
    return match.group(1) if match else None


def is_product_change(path: str) -> bool:
    normalized = path.replace("\\", "/")
    return normalized.startswith(PRODUCT_CHANGE_PREFIXES) or bool(
        PRODUCT_DOCUMENT_PATTERN.match(normalized)
    )


def _git_ref_exists(repository: Path, ref: str) -> bool:
    completed = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
        cwd=repository,
        check=False,
        capture_output=True,
    )
    return completed.returncode == 0


def _default_change_base(repository: Path) -> str | None:
    for candidate in ("origin/main", "origin/master"):
        if not _git_ref_exists(repository, candidate):
            continue
        merge_base = run_git(repository, "merge-base", "HEAD", candidate).strip()
        head = run_git(repository, "rev-parse", "HEAD").strip()
        if merge_base and merge_base != head:
            return merge_base
    parents = run_git(repository, "rev-list", "--parents", "-n", "1", "HEAD").split()
    return parents[1] if len(parents) > 1 else None


def changed_paths(
    repository: Path,
    *,
    base_ref: str | None = None,
    staged: bool = False,
) -> list[str]:
    paths: set[str] = set()
    selected_base = (
        base_ref if base_ref is not None else _default_change_base(repository)
    )
    if selected_base and selected_base != "HEAD":
        paths.update(
            run_git(
                repository,
                "diff",
                "--name-only",
                "--diff-filter=ACMRD",
                f"{selected_base}...HEAD",
            ).splitlines()
        )
    worktree_args = ["diff", "--name-only", "--diff-filter=ACMRD"]
    if staged:
        worktree_args.append("--cached")
    worktree_args.append("HEAD")
    paths.update(run_git(repository, *worktree_args).splitlines())
    return sorted(path.replace("\\", "/") for path in paths if path)


def catalog_quality_issues(
    catalog_path: Path,
    catalog_content: str | None = None,
) -> dict[str, list[str]]:
    completed = [
        feature
        for feature in (
            parse_catalog(catalog_content) if catalog_content else load_catalog(catalog_path)
        )
        if feature["status"] == "done"
    ]
    return {
        "missing_completion_commit": sorted(
            feature["id"]
            for feature in completed
            if not feature.get("completion_commit")
        ),
        "missing_evidence": sorted(
            feature["id"] for feature in completed if not feature.get("evidence_paths")
        ),
        "missing_tests": sorted(
            feature["id"] for feature in completed if not feature.get("test_paths")
        ),
    }


def check_catalog_quality(
    catalog_path: Path,
    baseline_path: Path,
    previous_baseline: dict[str, list[str]] | None = None,
    *,
    catalog_content: str | None = None,
    baseline_content: str | None = None,
) -> dict[str, Any]:
    issues = catalog_quality_issues(catalog_path, catalog_content)
    baseline_payload = (
        json.loads(baseline_content)
        if baseline_content is not None
        else (
            json.loads(baseline_path.read_text(encoding="utf-8"))
            if baseline_path.is_file()
            else {}
        )
    )
    baseline = {
        key: sorted(set(baseline_payload.get(key, []))) for key in QUALITY_ISSUE_KEYS
    }
    regressions = {
        key: sorted(set(issues[key]) - set(baseline[key])) for key in QUALITY_ISSUE_KEYS
    }
    resolved = {
        key: sorted(set(baseline[key]) - set(issues[key])) for key in QUALITY_ISSUE_KEYS
    }
    baseline_expansions = {
        key: (
            sorted(set(baseline[key]) - set(previous_baseline.get(key, [])))
            if previous_baseline is not None
            else []
        )
        for key in QUALITY_ISSUE_KEYS
    }
    return {
        "ok": not any(regressions.values()) and not any(baseline_expansions.values()),
        "issues": issues,
        "regressions": regressions,
        "resolved_baseline_items": resolved,
        "baseline_expansions": baseline_expansions,
    }


def quality_baseline_at_ref(
    repository: Path,
    ref: str | None,
) -> dict[str, list[str]] | None:
    if not ref:
        return None
    completed = subprocess.run(
        ["git", "show", f"{ref}:{QUALITY_BASELINE_PATH}"],
        cwd=repository,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        return None
    payload = json.loads(completed.stdout)
    return {key: list(payload.get(key, [])) for key in QUALITY_ISSUE_KEYS}


def write_catalog_review(
    repository: Path,
    review_path: Path,
    reason: str,
    *,
    base_ref: str | None = None,
) -> dict[str, Any]:
    normalized_reason = reason.strip()
    if not normalized_reason:
        raise ValueError("catalog review reason is required")
    impacted_paths = [
        path
        for path in changed_paths(repository, base_ref=base_ref)
        if is_product_change(path)
    ]
    if not impacted_paths:
        raise ValueError("no product changes require a catalog review")
    payload = {
        "version": 1,
        "reviewed_at": utc_now(),
        "reason": normalized_reason,
        "impacted_paths": impacted_paths,
    }
    review_path.parent.mkdir(parents=True, exist_ok=True)
    review_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return payload


def catalog_review_matches(
    review_path: Path,
    impacted_paths: list[str],
    review_content: str | None = None,
) -> bool:
    if review_content is None and not review_path.is_file():
        return False
    payload = json.loads(
        review_content
        if review_content is not None
        else review_path.read_text(encoding="utf-8")
    )
    reason = payload.get("reason")
    reviewed_paths = payload.get("impacted_paths")
    return (
        isinstance(reason, str)
        and bool(reason.strip())
        and isinstance(reviewed_paths, list)
        and sorted(reviewed_paths) == impacted_paths
    )


def check_repository_freshness(
    repository: Path,
    catalog_path: Path,
    report_path: Path,
    *,
    base_ref: str | None = None,
    quality_baseline_path: Path | None = None,
    staged: bool = False,
) -> dict[str, Any]:
    treeish = run_git(repository, "write-tree").strip() if staged else None
    expected_manifest = repository_manifest_hash(
        repository,
        catalog_path,
        treeish=treeish,
    )
    recorded_manifest = report_manifest_hash(report_path)
    selected_base = (
        base_ref if base_ref is not None else _default_change_base(repository)
    )
    paths = changed_paths(repository, base_ref=selected_base, staged=staged)
    impacted_paths = [path for path in paths if is_product_change(path)]
    catalog_changed = CATALOG_PATH in paths
    review_path = repository / CATALOG_REVIEW_PATH
    explicit_review_changed = CATALOG_REVIEW_PATH in paths
    explicit_review_matches = explicit_review_changed and catalog_review_matches(
        review_path,
        impacted_paths,
        read_tree_text(repository, treeish, CATALOG_REVIEW_PATH) if treeish else None,
    )
    baseline_path = quality_baseline_path or repository / QUALITY_BASELINE_PATH
    quality = check_catalog_quality(
        catalog_path,
        baseline_path,
        quality_baseline_at_ref(repository, selected_base),
        catalog_content=(
            read_tree_text(repository, treeish, CATALOG_PATH) if treeish else None
        ),
        baseline_content=(
            read_tree_text(repository, treeish, QUALITY_BASELINE_PATH)
            if treeish
            else None
        ),
    )
    failures: list[str] = []
    if recorded_manifest != expected_manifest:
        failures.append("status report manifest is stale")
    if impacted_paths and not (catalog_changed or explicit_review_matches):
        failures.append("product changes are missing catalog review")
    if not quality["ok"]:
        failures.append("catalog traceability quality regressed")
    return {
        "ok": not failures,
        "failures": failures,
        "manifest": {
            "expected": expected_manifest,
            "recorded": recorded_manifest,
            "fresh": recorded_manifest == expected_manifest,
        },
        "catalog_review": {
            "required": bool(impacted_paths),
            "catalog_changed": catalog_changed,
            "explicit_review_changed": explicit_review_changed,
            "explicit_review_matches": explicit_review_matches,
            "impacted_paths": impacted_paths,
            "base_ref": selected_base,
            "source": "staged" if staged else "worktree",
        },
        "catalog_quality": quality,
    }


def sync_repository(
    repository: Path,
    database_path: Path,
    catalog_path: Path,
    report_path: Path | None = None,
    *,
    staged: bool = False,
) -> dict[str, Any]:
    repository = repository.resolve()
    treeish = run_git(repository, "write-tree").strip() if staged else None
    catalog_content = (
        read_tree_text(repository, treeish, CATALOG_PATH) if treeish else None
    )
    head, branch = repository_state(repository)
    sync_id = f"{head[:12]}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%fZ')}"
    started_at = utc_now()
    with connect(database_path) as connection:
        ensure_schema(connection)
        connection.execute(
            "INSERT INTO sync_runs(sync_id, started_at, status, head_commit, branch) "
            "VALUES(?, ?, 'running', ?, ?)",
            (sync_id, started_at, head, branch),
        )
        try:
            source_stats = sync_sources(connection, repository, sync_id, treeish)
            feature_stats = sync_features(
                connection,
                catalog_path,
                sync_id,
                catalog_content,
            )
            commit_stats = sync_commits(connection, repository)
            graph_stats = rebuild_graph(connection, sync_id)
            manifest = manifest_hash(connection, catalog_path, catalog_content)
            stats = {
                "sources": source_stats,
                "features": feature_stats,
                "commits": commit_stats,
                "graph": graph_stats,
            }
            connection.execute(
                "UPDATE sync_runs SET completed_at=?, status='success', manifest_hash=?, "
                "stats_json=? WHERE sync_id=?",
                (utc_now(), manifest, stable_json(stats), sync_id),
            )
            for key, value in {
                "repository": str(repository),
                "latest_sync_id": sync_id,
                "latest_head_commit": head,
                "latest_branch": branch,
                "manifest_hash": manifest,
            }.items():
                connection.execute(
                    "INSERT INTO metadata(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (key, value),
                )
            connection.commit()
        except Exception as error:
            connection.execute(
                "UPDATE sync_runs SET completed_at=?, status='failed', error=? WHERE sync_id=?",
                (utc_now(), str(error), sync_id),
            )
            connection.commit()
            raise
        result = status_summary(connection)
        result["sync"] = {
            "sync_id": sync_id,
            "head_commit": head,
            "branch": branch,
            "manifest_hash": manifest,
            "stats": stats,
        }
        if report_path is not None:
            write_status_report(connection, report_path)
        return result


def metadata(connection: sqlite3.Connection) -> dict[str, str]:
    return {row["key"]: row["value"] for row in connection.execute("SELECT * FROM metadata")}


def status_summary(connection: sqlite3.Connection) -> dict[str, Any]:
    feature_status = {
        row["status"]: row["count"]
        for row in connection.execute(
            "SELECT status, count(*) AS count FROM features GROUP BY status ORDER BY status"
        )
    }
    counts = {
        "sources": connection.execute(
            "SELECT count(*) FROM sources WHERE status='active'"
        ).fetchone()[0],
        "chunks": connection.execute("SELECT count(*) FROM chunks").fetchone()[0],
        "features": connection.execute("SELECT count(*) FROM features").fetchone()[0],
        "commits": connection.execute("SELECT count(*) FROM commits").fetchone()[0],
        "nodes": connection.execute(
            "SELECT count(*) FROM graph_nodes WHERE deleted_at IS NULL"
        ).fetchone()[0],
        "edges": connection.execute(
            "SELECT count(*) FROM graph_edges WHERE deleted_at IS NULL"
        ).fetchone()[0],
    }
    return {"metadata": metadata(connection), "counts": counts, "feature_status": feature_status}


def feature_rows(
    connection: sqlite3.Connection,
    *,
    status: str = "",
    area: str = "",
    query: str = "",
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[str] = []
    if status:
        clauses.append("status=?")
        params.append(status)
    if area:
        clauses.append("area=?")
        params.append(area)
    if query:
        clauses.append("(feature_id LIKE ? OR title LIKE ? OR summary LIKE ?)")
        wildcard = f"%{query}%"
        params.extend([wildcard, wildcard, wildcard])
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    rows = connection.execute(
        "SELECT * FROM features" + where + " ORDER BY "
        "CASE status WHEN 'partial' THEN 0 WHEN 'planned' THEN 1 WHEN 'blocked' THEN 2 "
        "WHEN 'done' THEN 3 ELSE 4 END, priority, feature_id",
        params,
    ).fetchall()
    return [feature_to_dict(row) for row in rows]


def feature_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "feature_id": row["feature_id"],
        "title": row["title"],
        "area": row["area"],
        "status": row["status"],
        "priority": row["priority"],
        "summary": row["summary"],
        "target_phase": row["target_phase"],
        "completion_commit": row["completion_commit"],
        "completion_branch": row["completion_branch"],
        "requirements": json.loads(row["requirements_json"]),
        "source_paths": json.loads(row["source_paths_json"]),
        "test_paths": json.loads(row["test_paths_json"]),
        "evidence_paths": json.loads(row["evidence_paths_json"]),
        "dependencies": json.loads(row["dependencies_json"]),
        "risks": json.loads(row["risks_json"]),
        "updated_at": row["updated_at"],
    }


def feature_detail(connection: sqlite3.Connection, feature_id: str) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM features WHERE feature_id=?", (feature_id,)
    ).fetchone()
    if row is None:
        return None
    result = feature_to_dict(row)
    result["relations"] = relations_for_node(connection, f"feature:{feature_id}")
    if result["completion_commit"]:
        commit = connection.execute(
            "SELECT committed_at, subject FROM commits WHERE commit_sha=?",
            (result["completion_commit"],),
        ).fetchone()
        result["commit"] = dict(commit) if commit else None
    return result


def relations_for_node(connection: sqlite3.Connection, node_id: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT e.source_id, e.edge_type, e.target_id, e.metadata_json,
               sn.label AS source_label, sn.node_type AS source_type,
               tn.label AS target_label, tn.node_type AS target_type
        FROM graph_edges e
        LEFT JOIN graph_nodes sn ON sn.node_id=e.source_id
        LEFT JOIN graph_nodes tn ON tn.node_id=e.target_id
        WHERE e.deleted_at IS NULL AND (e.source_id=? OR e.target_id=?)
        ORDER BY e.edge_type, source_label, target_label
        """,
        (node_id, node_id),
    ).fetchall()
    return [
        {
            "source_id": row["source_id"],
            "source_label": row["source_label"],
            "source_type": row["source_type"],
            "edge_type": row["edge_type"],
            "target_id": row["target_id"],
            "target_label": row["target_label"],
            "target_type": row["target_type"],
            "metadata": json.loads(row["metadata_json"]),
        }
        for row in rows
    ]


def node_detail(connection: sqlite3.Connection, node_id: str) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM graph_nodes WHERE node_id=? AND deleted_at IS NULL", (node_id,)
    ).fetchone()
    if row is None:
        return None
    return {
        "node_id": row["node_id"],
        "node_type": row["node_type"],
        "label": row["label"],
        "status": row["status"],
        "source_path": row["source_path"],
        "metadata": json.loads(row["metadata_json"]),
        "first_seen_sync": row["first_seen_sync"],
        "last_changed_sync": row["last_changed_sync"],
        "relations": relations_for_node(connection, node_id),
    }


def commit_rows(connection: sqlite3.Connection, query: str = "", limit: int = 80) -> list[dict[str, Any]]:
    if query:
        rows = connection.execute(
            "SELECT * FROM commits WHERE commit_sha LIKE ? OR subject LIKE ? "
            "ORDER BY committed_at DESC LIMIT ?",
            (f"{query}%", f"%{query}%", limit),
        ).fetchall()
    else:
        rows = connection.execute(
            "SELECT * FROM commits ORDER BY committed_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


def commit_detail(connection: sqlite3.Connection, commit_sha: str) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM commits WHERE commit_sha LIKE ? ORDER BY commit_sha LIMIT 1",
        (f"{commit_sha}%",),
    ).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["files"] = [
        dict(item)
        for item in connection.execute(
            "SELECT path, change_type FROM commit_files WHERE commit_sha=? ORDER BY path",
            (row["commit_sha"],),
        )
    ]
    result["features"] = [
        feature_to_dict(item)
        for item in connection.execute(
            "SELECT * FROM features WHERE completion_commit=? ORDER BY feature_id",
            (row["commit_sha"],),
        )
    ]
    result["branches"] = [
        item["branch_name"]
        for item in connection.execute(
            "SELECT branch_name FROM branches WHERE commit_sha=? ORDER BY branch_name",
            (row["commit_sha"],),
        )
    ]
    return result


def _fts_query(query: str) -> str:
    terms = [term for term in re.split(r"\s+", query.strip()) if term]
    return " AND ".join('"' + term.replace('"', '""') + '"' for term in terms)


def search(
    connection: sqlite3.Connection,
    query: str,
    *,
    status: str = "",
    kind: str = "",
    limit: int = 60,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for feature in feature_rows(connection, status=status, query=query):
        if kind and kind != "feature":
            continue
        item_id = f"feature:{feature['feature_id']}"
        seen.add(item_id)
        results.append(
            {
                "item_id": item_id,
                "kind": "feature",
                "title": feature["title"],
                "status": feature["status"],
                "path": "",
                "commit": feature["completion_commit"],
                "snippet": feature["summary"],
            }
        )

    if not kind or kind in {"node", "requirement", "acceptance", "api_endpoint", "page", "test", "database_table"}:
        node_rows: Iterable[sqlite3.Row]
        try:
            node_rows = connection.execute(
                """
                SELECT f.node_id, f.node_type, f.status, f.label,
                       n.source_path, n.metadata_json
                FROM nodes_fts f JOIN graph_nodes n ON n.node_id=f.node_id
                WHERE nodes_fts MATCH ? AND n.deleted_at IS NULL
                LIMIT ?
                """,
                (_fts_query(query), limit),
            ).fetchall()
        except sqlite3.OperationalError:
            node_rows = []
        for row in node_rows:
            if row["node_id"] in seen:
                continue
            if status and row["status"] != status:
                continue
            if kind and kind not in {"node", row["node_type"]}:
                continue
            seen.add(row["node_id"])
            results.append(
                {
                    "item_id": row["node_id"],
                    "kind": row["node_type"],
                    "title": row["label"],
                    "status": row["status"] or "",
                    "path": row["source_path"] or "",
                    "commit": "",
                    "snippet": json.loads(row["metadata_json"]).get("summary", ""),
                }
            )

    if not kind or kind in {"source", "text"}:
        chunk_rows: Iterable[sqlite3.Row]
        try:
            chunk_rows = connection.execute(
                """
                SELECT f.chunk_id, f.path, f.title, f.heading,
                       snippet(chunks_fts, 4, '[', ']', '…', 24) AS snippet,
                       s.last_changed_commit
                FROM chunks_fts f JOIN sources s ON s.path=f.path
                WHERE chunks_fts MATCH ? AND s.status='active'
                LIMIT ?
                """,
                (_fts_query(query), limit),
            ).fetchall()
        except sqlite3.OperationalError:
            chunk_rows = []
        if not chunk_rows:
            chunk_rows = connection.execute(
                """
                SELECT c.chunk_id, c.path, s.title, c.heading,
                       substr(c.content, 1, 260) AS snippet, s.last_changed_commit
                FROM chunks c JOIN sources s ON s.path=c.path
                WHERE c.content LIKE ? AND s.status='active'
                LIMIT ?
                """,
                (f"%{query}%", limit),
            ).fetchall()
        for row in chunk_rows:
            if row["chunk_id"] in seen:
                continue
            seen.add(row["chunk_id"])
            results.append(
                {
                    "item_id": row["chunk_id"],
                    "kind": "text",
                    "title": row["title"],
                    "status": "",
                    "path": row["path"],
                    "commit": row["last_changed_commit"] or "",
                    "snippet": row["snippet"],
                    "heading": row["heading"],
                }
            )
    return results[:limit]


def sync_history(connection: sqlite3.Connection, limit: int = 30) -> list[dict[str, Any]]:
    return [
        {
            **dict(row),
            "stats": json.loads(row["stats_json"]),
        }
        for row in connection.execute(
            "SELECT * FROM sync_runs ORDER BY started_at DESC LIMIT ?", (limit,)
        )
    ]


def check_database(connection: sqlite3.Connection) -> dict[str, Any]:
    summary = status_summary(connection)
    failures: list[str] = []
    if summary["metadata"].get("schema_version") != SCHEMA_VERSION:
        failures.append("schema version mismatch")
    if summary["counts"]["features"] == 0:
        failures.append("feature catalog is empty")
    if summary["feature_status"].get("done", 0) == 0:
        failures.append("no completed features")
    remaining_count = sum(
        summary["feature_status"].get(status, 0)
        for status in ("partial", "planned", "blocked", "deferred")
    )
    if remaining_count == 0:
        failures.append("no remaining or deferred features")
    orphan_edges = connection.execute(
        """
        SELECT count(*) FROM graph_edges e
        LEFT JOIN graph_nodes s ON s.node_id=e.source_id AND s.deleted_at IS NULL
        LEFT JOIN graph_nodes t ON t.node_id=e.target_id AND t.deleted_at IS NULL
        WHERE e.deleted_at IS NULL AND (s.node_id IS NULL OR t.node_id IS NULL)
        """
    ).fetchone()[0]
    if orphan_edges:
        failures.append(f"orphan graph edges: {orphan_edges}")
    for relation in ("implemented_in", "tested_by", "calls_api"):
        count = connection.execute(
            "SELECT count(*) FROM graph_edges WHERE edge_type=? AND deleted_at IS NULL",
            (relation,),
        ).fetchone()[0]
        if count == 0:
            failures.append(f"missing core relation: {relation}")
    return {"ok": not failures, "failures": failures, **summary}


def write_status_report(connection: sqlite3.Connection, report_path: Path) -> None:
    summary = status_summary(connection)
    head = summary["metadata"].get("latest_head_commit", "")
    branch = summary["metadata"].get("latest_branch", "")
    features = feature_rows(connection)
    status_labels = {
        "done": "已完成",
        "partial": "部分完成",
        "planned": "未开发/计划中",
        "blocked": "阻塞",
        "deferred": "后续阶段",
    }
    lines = [
        "# 物业小程序知识库当前状态",
        "",
        "> 本文件由 `python3 -m knowledge_base.cli sync` 生成。Git、代码、OpenAPI、产品文档和 Harness 验收凭证是事实源；本报告不是人工维护的第二事实源。",
        "",
        "## 索引版本",
        "",
        f"- 分支：`{branch}`",
        f"- HEAD：`{head}`",
        f"- 清单哈希：`{summary['metadata'].get('manifest_hash', '')}`",
        "- 新鲜度判据：`清单哈希`（HEAD 仅用于版本追溯）",
        f"- 源文件：{summary['counts']['sources']}",
        f"- 文本块：{summary['counts']['chunks']}",
        f"- 图节点：{summary['counts']['nodes']}",
        f"- 图关系：{summary['counts']['edges']}",
        "",
        "## 功能进度",
        "",
        "| 状态 | 数量 |",
        "|---|---:|",
    ]
    for status in ("done", "partial", "planned", "blocked", "deferred"):
        lines.append(f"| {status_labels[status]} | {summary['feature_status'].get(status, 0)} |")
    lines.extend(
        [
            "",
            "## 功能、版本与证据",
            "",
            "| 功能 ID | 功能 | 状态 | 阶段 | 完成 commit | 分支 |",
            "|---|---|---|---|---|---|",
        ]
    )
    for feature in features:
        commit = (feature["completion_commit"] or "-")[:12]
        lines.append(
            f"| `{feature['feature_id']}` | {feature['title']} | "
            f"{status_labels[feature['status']]} | {feature['target_phase'] or '-'} | "
            f"`{commit}` | `{feature['completion_branch'] or '-'}` |"
        )
    lines.extend(
        [
            "",
            "## 使用说明",
            "",
            "- 搜索：`python3 -m knowledge_base.cli search '微信登录'`",
            "- 查看未开发：`python3 -m knowledge_base.cli features --status planned`",
            "- 查看功能版本：`python3 -m knowledge_base.cli feature AUTH-SCOPE-LIFECYCLE`",
            "- 启动 Web：`./knowledge_base/start.sh`，浏览 `http://127.0.0.1:4190/`。",
            "",
        ]
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
