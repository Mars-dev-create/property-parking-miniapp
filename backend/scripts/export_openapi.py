#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = BACKEND_ROOT.parent
TARGET = REPOSITORY_ROOT / "openapi" / "openapi.json"
sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app  # noqa: E402


def render_openapi() -> str:
    return (
        json.dumps(
            app.openapi(),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Export or verify the FastAPI OpenAPI snapshot")
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail when openapi/openapi.json differs from the application contract",
    )
    args = parser.parse_args()
    rendered = render_openapi()

    if args.check:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != rendered:
            raise SystemExit(
                "FAIL OpenAPI snapshot is stale; run backend/scripts/export_openapi.py"
            )
        print("PASS OpenAPI snapshot matches FastAPI application")
        return

    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(rendered, encoding="utf-8")
    print(f"PASS wrote {TARGET.relative_to(REPOSITORY_ROOT)}")


if __name__ == "__main__":
    main()
