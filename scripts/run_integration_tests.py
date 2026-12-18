"""Run the backend integration suite against disposable PostgreSQL databases.

The repository's normal ``verify.sh --full`` run skips database-backed tests
when ``TEST_DATABASE_URL`` is absent. This runner creates two throwaway
databases from the local ``backend/.env`` connection, migrates the primary one
to the current Alembic head, and always drops both databases afterwards.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import asyncpg
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
ENV_PATH = BACKEND / ".env"


def read_database_url() -> str:
    for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("DATABASE_URL=") and not line.startswith("#"):
            value = line.split("=", 1)[1].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
                value = value[1:-1]
            return value
    raise SystemExit("DATABASE_URL is required in backend/.env")


async def connect_admin(base):
    return await asyncpg.connect(
        host=base.host,
        port=base.port,
        user=base.username,
        password=base.password,
        database="postgres",
        timeout=10,
    )


async def create_databases(base, names: tuple[str, str]) -> None:
    connection = await connect_admin(base)
    try:
        for name in names:
            await connection.execute(f'CREATE DATABASE "{name}"')
    finally:
        await connection.close()


async def drop_databases(base, names: tuple[str, str]) -> None:
    connection = await connect_admin(base)
    try:
        for name in names:
            await connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = $1 AND pid <> pg_backend_pid()",
                name,
            )
            await connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    finally:
        await connection.close()


def pytest_temp_root() -> Path:
    configured = os.environ.get("PYTEST_DEBUG_TEMPROOT")
    root = Path(configured) if configured else Path("C:/tmp/pytest-root")
    if os.name != "nt":
        root = Path(tempfile.gettempdir()) / "property-parking-pytest"
    root.mkdir(parents=True, exist_ok=True)
    return root


def main() -> int:
    if not ENV_PATH.is_file():
        raise SystemExit(f"missing environment file: {ENV_PATH}")
    base = make_url(read_database_url())
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    suffix = f"{stamp}_{secrets.token_hex(3)}"
    names = (f"verify_full_{suffix}", f"verify_subject_{suffix}")

    print(f"creating disposable databases: {names[0]}, {names[1]}")
    asyncio.run(create_databases(base, names))
    try:
        main_url = base.set(database=names[0]).render_as_string(hide_password=False)
        subject_url = base.set(database=names[1]).render_as_string(hide_password=False)
        environment = {
            **os.environ,
            "DATABASE_URL": main_url,
            "TEST_DATABASE_URL": main_url,
            "TEST_SUBJECT_MIGRATION_DATABASE_URL": subject_url,
            "PYTEST_DEBUG_TEMPROOT": str(pytest_temp_root()),
        }

        print("migrating primary test database to head")
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=BACKEND,
            env=environment,
            check=True,
        )

        print("running backend integration suite")
        completed = subprocess.run(
            [sys.executable, "-m", "pytest", "-o", "addopts=", "-q"],
            cwd=BACKEND,
            env=environment,
            check=False,
        )
        return completed.returncode
    finally:
        print(f"dropping disposable databases: {names[0]}, {names[1]}")
        asyncio.run(drop_databases(base, names))


if __name__ == "__main__":
    raise SystemExit(main())
