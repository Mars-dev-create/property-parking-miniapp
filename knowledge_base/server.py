from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from knowledge_base.store import (
    commit_detail,
    commit_rows,
    connect,
    feature_detail,
    feature_rows,
    node_detail,
    search,
    status_summary,
    sync_history,
)

WEB_ROOT = Path(__file__).resolve().parent / "web"


def one(params: dict[str, list[str]], key: str, default: str = "") -> str:
    return params.get(key, [default])[0]


def bounded_int(
    params: dict[str, list[str]], key: str, default: int, maximum: int
) -> int:
    try:
        value = int(one(params, key, str(default)))
    except ValueError:
        return default
    return max(1, min(value, maximum))


class KnowledgeHandler(BaseHTTPRequestHandler):
    database_path: Path

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path.startswith("/api/"):
                self.handle_api(parsed.path, parse_qs(parsed.query))
            else:
                self.serve_static(parsed.path)
        except (ValueError, KeyError) as error:
            self.json_response({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except Exception as error:  # noqa: BLE001 - HTTP boundary must return controlled JSON.
            self.json_response(
                {"error": "知识库请求失败", "detail": str(error)},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def handle_api(self, path: str, params: dict[str, list[str]]) -> None:
        with connect(self.database_path, readonly=True) as connection:
            if path == "/api/health":
                self.json_response({"status": "ok"})
            elif path == "/api/status":
                summary = status_summary(connection)
                summary["areas"] = [
                    row["area"]
                    for row in connection.execute(
                        "SELECT DISTINCT area FROM features ORDER BY area"
                    )
                ]
                summary["node_types"] = [
                    dict(row)
                    for row in connection.execute(
                        "SELECT node_type AS type, count(*) AS count FROM graph_nodes "
                        "WHERE deleted_at IS NULL GROUP BY node_type ORDER BY node_type"
                    )
                ]
                self.json_response(summary)
            elif path == "/api/search":
                query = one(params, "q").strip()
                if not query:
                    raise ValueError("missing q")
                self.json_response(
                    {
                        "query": query,
                        "items": search(
                            connection,
                            query,
                            status=one(params, "status"),
                            kind=one(params, "kind"),
                            limit=bounded_int(params, "limit", 50, 150),
                        ),
                    }
                )
            elif path == "/api/features":
                self.json_response(
                    {
                        "items": feature_rows(
                            connection,
                            status=one(params, "status"),
                            area=one(params, "area"),
                            query=one(params, "q"),
                        )
                    }
                )
            elif path == "/api/feature":
                feature_id = one(params, "id")
                item = feature_detail(connection, feature_id)
                if item is None:
                    self.json_response({"error": "feature not found"}, HTTPStatus.NOT_FOUND)
                else:
                    self.json_response(item)
            elif path == "/api/commits":
                self.json_response(
                    {
                        "items": commit_rows(
                            connection,
                            one(params, "q"),
                            bounded_int(params, "limit", 80, 200),
                        )
                    }
                )
            elif path == "/api/commit":
                item = commit_detail(connection, one(params, "sha"))
                if item is None:
                    self.json_response({"error": "commit not found"}, HTTPStatus.NOT_FOUND)
                else:
                    self.json_response(item)
            elif path == "/api/node":
                item = node_detail(connection, one(params, "id"))
                if item is None:
                    self.json_response({"error": "node not found"}, HTTPStatus.NOT_FOUND)
                else:
                    self.json_response(item)
            elif path == "/api/history":
                self.json_response(
                    {"items": sync_history(connection, bounded_int(params, "limit", 20, 100))}
                )
            elif path == "/api/changes":
                sync_id = one(params, "sync_id")
                if not sync_id:
                    row = connection.execute(
                        "SELECT sync_id FROM sync_runs ORDER BY started_at DESC LIMIT 1"
                    ).fetchone()
                    sync_id = row[0] if row else ""
                rows = connection.execute(
                    "SELECT entity_kind, entity_id, operation, occurred_at "
                    "FROM change_events WHERE sync_id=? ORDER BY event_id LIMIT ?",
                    (sync_id, bounded_int(params, "limit", 100, 500)),
                ).fetchall()
                self.json_response({"sync_id": sync_id, "items": [dict(row) for row in rows]})
            else:
                self.json_response({"error": "API not found"}, HTTPStatus.NOT_FOUND)

    def serve_static(self, request_path: str) -> None:
        relative = unquote(request_path).lstrip("/") or "index.html"
        candidate = (WEB_ROOT / relative).resolve()
        if WEB_ROOT.resolve() not in candidate.parents and candidate != WEB_ROOT.resolve():
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if candidate.is_dir():
            candidate = candidate / "index.html"
        if not candidate.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {
            "application/javascript",
            "application/json",
        }:
            content_type += "; charset=utf-8"
        payload = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def json_response(
        self, payload: object, status: HTTPStatus = HTTPStatus.OK
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, message: str, *args: object) -> None:
        print(f"[{self.log_date_time_string()}] {message % args}")


def serve(database_path: Path, *, bind: str = "127.0.0.1", port: int = 4190) -> None:
    if not database_path.is_file():
        raise SystemExit(
            f"知识库数据库不存在：{database_path}\n请先执行 ./knowledge_base/update.sh"
        )
    handler = type("ConfiguredKnowledgeHandler", (KnowledgeHandler,), {"database_path": database_path})
    server = ThreadingHTTPServer((bind, port), handler)
    print(f"Property Knowledge Base: http://{bind}:{port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
