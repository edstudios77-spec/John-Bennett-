"""Health-check endpoint used by the frontend and monitoring. No authentication."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from backend import __version__
from backend.core.config import Settings, get_settings

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    data_mode: str
    live_trading_enabled: bool
    server_time_utc: datetime


@router.get("/health", response_model=HealthResponse, summary="Service health check")
def health(request: Request, settings: Settings = Depends(get_settings)) -> HealthResponse:
    settings = getattr(request.app.state, "settings", settings)
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=__version__,
        environment=settings.app_env.value,
        data_mode=settings.data_mode.value,
        live_trading_enabled=settings.live_trading_enabled,
        server_time_utc=datetime.now(timezone.utc),
    )
