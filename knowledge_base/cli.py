from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from knowledge_base.store import (
    check_database,
    check_repository_freshness,
    commit_detail,
    commit_rows,
    connect,
    feature_detail,
    feature_rows,
    node_detail,
    search,
    status_summary,
    sync_history,
    sync_repository,
    write_catalog_review,
)

REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = REPOSITORY / "knowledge_base/artifacts/knowledge.db"
DEFAULT_CATALOG = REPOSITORY / "knowledge_base/catalog/features.json"
DEFAULT_QUALITY_BASELINE = REPOSITORY / "knowledge_base/catalog/quality-baseline.json"
DEFAULT_REVIEW = REPOSITORY / "knowledge_base/catalog/review.json"
DEFAULT_REPORT = REPOSITORY / "knowledge_base/reports/CURRENT_STATUS.md"


def database_path(value: str | None) -> Path:
    return Path(value).resolve() if value else DEFAULT_DATABASE


def require_database(path: Path) -> None:
    if not path.is_file():
        raise SystemExit(
            f"知识库尚未构建：{path}\n"
            "请先执行 python3 -m knowledge_base.cli sync"
        )


def print_json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def command_sync(args: argparse.Namespace) -> None:
    result = sync_repository(
        REPOSITORY,
        database_path(args.database),
        Path(args.catalog).resolve() if args.catalog else DEFAULT_CATALOG,
        Path(args.report).resolve() if args.report else DEFAULT_REPORT,
        staged=args.staged,
    )
    print_json(result)


def command_status(args: argparse.Namespace) -> None:
    path = database_path(args.database)
    require_database(path)
    with connect(path, readonly=True) as connection:
        print_json(status_summary(connection))


def command_search(args: argparse.Namespace) -> None:
    path = database_path(args.database)
    require_database(path)
    with connect(path, readonly=True) as connection:
        items = search(
            connection,
            args.query,
            status=args.status,
            kind=args.kind,
            limit=args.limit,
        )
    if args.json:
        print_json({"query": args.query, "items": items})
        return
    for item in items:
        status = f" [{item['status']}]" if item.get("status") else ""
        commit = f" @{item['commit'][:12]}" if item.get("commit") else ""
        location = f" · {item['path']}" if item.get("path") else ""
        print(f"{item['kind']}{status}{commit} · {item['title']}{location}")
        if item.get("snippet"):
            print(f"  {item['snippet']}")


def command_features(args: argparse.Namespace) -> None:
    path = database_path(args.database)
    require_database(path)
    with connect(path, readonly=True) as connection:
        items = feature_rows(
            connection,
            status=args.status,
            area=args.area,
            query=args.query,
        )
    if args.json:
        print_json({"items": items})
        return
    for item in items:
        commit = (item["completion_commit"] or "-")[:12]
        print(
            f"{item['feature_id']} · {item['status']} · {item['priority']} · "
            f"{item['title']} · commit {commit}"
        )


def command_feature(args: argparse.Namespace) -> None:
    path = database_path(args.database)
    require_database(path)
    with connect(path, readonly=True) as connection:
        item = feature_detail(connection, args.feature_id)
    if item is None:
        raise SystemExit(f"未找到功能：{args.feature_id}")
    print_json(item)


def command_commits(args: argparse.Namespace) -> None:
    path = database_path(args.database)
    require_database(path)
    with connect(path, readonly=True) as connection:
        items = commit_rows(connection, args.query, args.limit)
    print_json({"items": items})


def command_commit(args: argparse.Namespace) -> None:
    path = database_path(args.database)
    require_database(path)
    with connect(path, readonly=True) as connection:
        item = commit_detail(connection, args.commit_sha)
    if item is None:
        raise SystemExit(f"未找到 commit：{args.commit_sha}")
    print_json(item)


def command_node(args: argparse.Namespace) -> None:
    path = database_path(args.database)
    require_database(path)
    with connect(path, readonly=True) as connection:
        item = node_detail(connection, args.node_id)
    if item is None:
        raise SystemExit(f"未找到节点：{args.node_id}")
    print_json(item)


def command_history(args: argparse.Namespace) -> None:
    path = database_path(args.database)
    require_database(path)
    with connect(path, readonly=True) as connection:
        print_json({"items": sync_history(connection, args.limit)})


def command_check(args: argparse.Namespace) -> None:
    path = database_path(args.database)
    require_database(path)
    with connect(path, readonly=True) as connection:
        result = check_database(connection)
    print_json(result)
    if not result["ok"]:
        raise SystemExit(1)


def command_freshness(args: argparse.Namespace) -> None:
    result = check_repository_freshness(
        REPOSITORY,
        Path(args.catalog).resolve() if args.catalog else DEFAULT_CATALOG,
        Path(args.report).resolve() if args.report else DEFAULT_REPORT,
        base_ref=args.base,
        quality_baseline_path=(
            Path(args.quality_baseline).resolve()
            if args.quality_baseline
            else DEFAULT_QUALITY_BASELINE
        ),
        staged=args.staged,
    )
    print_json(result)
    if not result["ok"]:
        raise SystemExit(1)


def command_review(args: argparse.Namespace) -> None:
    try:
        result = write_catalog_review(
            REPOSITORY,
            Path(args.output).resolve() if args.output else DEFAULT_REVIEW,
            args.reason,
            base_ref=args.base,
        )
    except ValueError as error:
        raise SystemExit(str(error)) from error
    print_json(result)


def command_serve(args: argparse.Namespace) -> None:
    from knowledge_base.server import serve

    serve(
        database_path(args.database),
        bind=args.bind,
        port=args.port,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="物业小程序增量知识库")
    parser.add_argument("--database", help="覆盖 SQLite 数据库路径")
    subparsers = parser.add_subparsers(dest="command", required=True)

    sync_parser = subparsers.add_parser("sync", help="增量同步 Git、文档、代码与功能目录")
    sync_parser.add_argument("--catalog")
    sync_parser.add_argument("--report")
    sync_parser.add_argument("--staged", action="store_true")
    sync_parser.set_defaults(handler=command_sync)

    status_parser = subparsers.add_parser("status", help="查看知识库规模和功能状态")
    status_parser.set_defaults(handler=command_status)

    search_parser = subparsers.add_parser("search", help="全文与结构化检索")
    search_parser.add_argument("query")
    search_parser.add_argument("--status", choices=sorted(ALLOWED_STATUS_CHOICES))
    search_parser.add_argument("--kind", default="")
    search_parser.add_argument("--limit", type=int, default=40)
    search_parser.add_argument("--json", action="store_true")
    search_parser.set_defaults(handler=command_search)

    features_parser = subparsers.add_parser("features", help="按状态查看已开发与未开发功能")
    features_parser.add_argument("--status", choices=sorted(ALLOWED_STATUS_CHOICES))
    features_parser.add_argument("--area", default="")
    features_parser.add_argument("--query", default="")
    features_parser.add_argument("--json", action="store_true")
    features_parser.set_defaults(handler=command_features)

    feature_parser = subparsers.add_parser("feature", help="查看单个功能的版本和关系")
    feature_parser.add_argument("feature_id")
    feature_parser.set_defaults(handler=command_feature)

    commits_parser = subparsers.add_parser("commits", help="查看 commit 历史")
    commits_parser.add_argument("--query", default="")
    commits_parser.add_argument("--limit", type=int, default=80)
    commits_parser.set_defaults(handler=command_commits)

    commit_parser = subparsers.add_parser("commit", help="查看 commit 变更文件和关联功能")
    commit_parser.add_argument("commit_sha")
    commit_parser.set_defaults(handler=command_commit)

    node_parser = subparsers.add_parser("node", help="查看图节点和一跳关系")
    node_parser.add_argument("node_id")
    node_parser.set_defaults(handler=command_node)

    history_parser = subparsers.add_parser("history", help="查看知识库同步历史")
    history_parser.add_argument("--limit", type=int, default=30)
    history_parser.set_defaults(handler=command_history)

    check_parser = subparsers.add_parser("check", help="验证索引完整性")
    check_parser.set_defaults(handler=command_check)

    freshness_parser = subparsers.add_parser(
        "freshness",
        help="验证版本化状态报告和功能目录覆盖当前变更",
    )
    freshness_parser.add_argument("--catalog")
    freshness_parser.add_argument("--report")
    freshness_parser.add_argument("--base", help="覆盖用于 catalog 评审检查的 Git 基线")
    freshness_parser.add_argument("--quality-baseline")
    freshness_parser.add_argument("--staged", action="store_true")
    freshness_parser.set_defaults(handler=command_freshness)

    review_parser = subparsers.add_parser(
        "review",
        help="确认当前产品变更不需要修改功能状态目录",
    )
    review_parser.add_argument("--reason", required=True)
    review_parser.add_argument("--base", help="覆盖用于 catalog 评审检查的 Git 基线")
    review_parser.add_argument("--output")
    review_parser.set_defaults(handler=command_review)

    serve_parser = subparsers.add_parser("serve", help="启动本地知识库网站")
    serve_parser.add_argument("--bind", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=4190)
    serve_parser.set_defaults(handler=command_serve)
    return parser


ALLOWED_STATUS_CHOICES = {"done", "partial", "planned", "blocked", "deferred"}


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if hasattr(args, "status") and args.status is None:
        args.status = ""
    try:
        args.handler(args)
    except BrokenPipeError:
        sys.exit(0)


if __name__ == "__main__":
    main()
