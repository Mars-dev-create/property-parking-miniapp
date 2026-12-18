from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.security_contract import attach_security_contracts
from app.core.config import get_settings
from app.core.exception_handlers import register_exception_handlers
from app.core.method_override import MethodOverrideMiddleware
from app.core.observability import initialize_observability, instrument_fastapi
from app.core.request_context import RequestContextMiddleware
from app.core.security_headers import SecurityHeadersMiddleware


def create_app() -> FastAPI:
    settings = get_settings()
    observability = initialize_observability(settings, service_role="api")

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        del application
        yield
        observability.shutdown()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url="/redoc" if settings.app_env != "production" else None,
        lifespan=lifespan,
    )
    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(MethodOverrideMiddleware)
    application.add_middleware(
        SecurityHeadersMiddleware,
        production_mode=settings.app_env in {"staging", "production"},
    )
    allowed_origins = settings.cors_allowed_origins
    if not allowed_origins and settings.app_env == "development":
        allowed_origins = (
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:4174",
            "http://localhost:4174",
            "http://127.0.0.1:4175",
            "http://localhost:4175",
        )
    if allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(allowed_origins),
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                "Idempotency-Key",
                "X-Community-ID",
                "X-Export-Download-Token",
                "X-HTTP-Method-Override",
                "X-Operator-Token",
                "X-Request-ID",
                "X-Tenant-ID",
            ],
            expose_headers=["Content-Disposition", "X-Request-ID", "X-Trace-ID"],
        )
    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    application.state.security_contracts = attach_security_contracts(application)
    application.state.observability = observability
    instrument_fastapi(application, observability)
    return application


app = create_app()
