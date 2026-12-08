"""FastAPI application entry point.

Run from the project root:
    python -m backend
or  uvicorn backend.main:create_app --factory --reload
"""

import asyncio
import contextlib
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend import __version__
from backend.api.router import api_router
from backend.api.routes.ws import run_ticker
from backend.core.config import Settings, get_settings
from backend.core.errors import register_exception_handlers
from backend.core.logging import configure_logging
from backend.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from backend.services.container import Services, build_services

logger = logging.getLogger("backend")

DESCRIPTION = """
REST and WebSocket API for the AI MT5 Trading Platform.

* Authenticate with `POST /auth/login`, then send `Authorization: Bearer <access_token>`.
* Responses with market or account data carry `source` and `is_live`. In development `source` is
  **MOCK**: generated data, never market data.
* Order execution is **disabled** in this build: order endpoints validate and audit requests, then refuse
  them with `TRADING_DISABLED`.
* Errors share one shape: `{"error": {"code", "message", "details"}, "request_id"}`.
* WebSocket: `GET {prefix}/ws`. The protocol is described in `backend/api/routes/ws.py` and `docs/api.md`.
"""


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_format)
    services = services or build_services(settings)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        services.events.bind_loop(asyncio.get_running_loop())
        ticker = asyncio.create_task(run_ticker(services, settings.mock_tick_interval_seconds))
        logger.info("Starting %s v%s (env=%s, data_mode=%s, database=%s, live_trading_enabled=%s)", settings.app_name, __version__,
                    settings.app_env.value, settings.data_mode.value, services.db.dialect, settings.live_trading_enabled)
        try:
            yield
        finally:
            ticker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await ticker
            services.db.dispose()  # close pooled connections cleanly

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=DESCRIPTION,
        docs_url=f"{settings.api_prefix}/docs",
        redoc_url=f"{settings.api_prefix}/redoc",
        openapi_url=f"{settings.api_prefix}/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.services = services

    register_exception_handlers(app)
    # Starlette runs the last-added middleware first: request context → security headers → CORS.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,  # bearer tokens, no cookies
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(SecurityHeadersMiddleware, hsts=not settings.is_development)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(api_router, prefix=settings.api_prefix)
    return app
