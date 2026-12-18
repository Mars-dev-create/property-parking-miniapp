from collections.abc import AsyncIterator
from dataclasses import dataclass
from functools import cached_property, lru_cache
from typing import Literal

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings, get_settings


class DatabaseConfigurationError(RuntimeError):
    """Raised when a database operation is requested without safe configuration."""


type DatabaseRole = Literal["api", "outbox", "export", "statistics"]


@dataclass(frozen=True)
class DatabaseBudget:
    pool_size: int
    max_overflow: int
    pool_timeout_seconds: float
    statement_timeout_ms: int


@dataclass(frozen=True)
class DatabasePoolSnapshot:
    role: DatabaseRole
    pool_size: int
    max_overflow: int
    checked_out: int
    overflow: int


class DatabaseRuntime:
    def __init__(self, settings: Settings, *, role: DatabaseRole = "api") -> None:
        self.settings = settings
        self.role = role

    @property
    def budget(self) -> DatabaseBudget:
        return DatabaseBudget(
            pool_size=getattr(self.settings, f"database_{self.role}_pool_size"),
            max_overflow=getattr(self.settings, f"database_{self.role}_max_overflow"),
            pool_timeout_seconds=getattr(
                self.settings,
                f"database_{self.role}_pool_timeout_seconds",
            ),
            statement_timeout_ms=getattr(
                self.settings,
                f"database_{self.role}_statement_timeout_ms",
            ),
        )

    def require_url(self) -> str:
        if self.settings.database_url is None:
            raise DatabaseConfigurationError(
                "DATABASE_URL is required before using the database runtime"
            )
        return self.settings.database_url.get_secret_value()

    @cached_property
    def engine(self) -> AsyncEngine:
        budget = self.budget
        return create_async_engine(
            self.require_url(),
            echo=self.settings.database_echo,
            pool_pre_ping=True,
            pool_size=budget.pool_size,
            max_overflow=budget.max_overflow,
            pool_timeout=budget.pool_timeout_seconds,
            connect_args={
                "timeout": self.settings.database_connect_timeout_seconds,
                "server_settings": {
                    "application_name": f"property-parking:{self.role}",
                    "statement_timeout": str(budget.statement_timeout_ms),
                    "lock_timeout": str(self.settings.database_lock_timeout_ms),
                    "idle_in_transaction_session_timeout": str(
                        self.settings.database_idle_transaction_timeout_ms
                    ),
                },
            },
        )

    @cached_property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        return async_sessionmaker(
            bind=self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    async def dispose(self) -> None:
        if "engine" in self.__dict__:
            await self.engine.dispose()

    def pool_snapshot(self) -> DatabasePoolSnapshot:
        budget = self.budget
        if "engine" not in self.__dict__:
            return DatabasePoolSnapshot(
                role=self.role,
                pool_size=budget.pool_size,
                max_overflow=budget.max_overflow,
                checked_out=0,
                overflow=0,
            )
        pool = self.engine.sync_engine.pool
        checked_out = int(pool.checkedout()) if hasattr(pool, "checkedout") else 0
        overflow = int(pool.overflow()) if hasattr(pool, "overflow") else 0
        return DatabasePoolSnapshot(
            role=self.role,
            pool_size=budget.pool_size,
            max_overflow=budget.max_overflow,
            checked_out=max(0, checked_out),
            overflow=max(0, overflow),
        )


@lru_cache
def get_database_runtime(role: DatabaseRole = "api") -> DatabaseRuntime:
    return DatabaseRuntime(get_settings(), role=role)


async def get_session() -> AsyncIterator[AsyncSession]:
    runtime = get_database_runtime()
    async with runtime.session_factory() as session:
        yield session
