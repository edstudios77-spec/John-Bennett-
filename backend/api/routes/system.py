"""Dashboard, settings, MT5 connection, analysis contract and audit log."""

from fastapi import APIRouter, Depends, Query, Request

from backend.api.deps import client_ip, current_user, get_services, require_admin, require_trader
from backend.core.errors import FeatureNotAvailableError
from backend.core.timeutil import utcnow
from backend.domain.models import User
from backend.schemas.common import ERRORS_AUTH, ERRORS_NOT_AVAILABLE, ERRORS_VALIDATION, Page
from backend.schemas.market import Timeframe
from backend.schemas.misc import (
    AnalysisResult, AuditEntryOut, DashboardSummary, MT5ConnectRequest, MT5Status, SystemInfo, SystemSettingsUpdate, UserSettings,
)
from backend.schemas.risk import EmergencyStopOut
from backend.services.container import Services

router = APIRouter()


# ---------- Dashboard ----------

@router.get("/dashboard/summary", response_model=DashboardSummary, tags=["dashboard"], summary="Everything the overview page needs",
            responses=ERRORS_AUTH)
def dashboard(user: User = Depends(current_user), services: Services = Depends(get_services)):
    account = services.account.account()
    history = services.provider.trade_history()
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    closed_today = sum(t.net for t in history if t.close_time >= today)
    wins = sum(1 for t in history if t.net > 0)
    return DashboardSummary(
        source=services.provider.source, is_live=services.provider.is_live, as_of=utcnow(),
        account=account,
        open_positions=len(services.provider.positions()),
        pending_orders=len(services.provider.pending_orders()),
        daily_pnl=round(closed_today + account.floating_pnl, 2),
        total_trades=len(history),
        win_rate=round(wins / len(history) * 100, 2) if history else 0.0,
        active_strategies=sum(1 for s in services.strategies.list(user) if s.active),
        unread_notifications=services.notifications.unread_count(user),
        emergency_stop=EmergencyStopOut.model_validate(services.risk.emergency_state()),
        mt5=services.mt5.status(),
        live_trading_enabled=services.settings.live_trading_enabled,
    )


# ---------- Settings ----------

@router.get("/settings/me", response_model=UserSettings, tags=["settings"], summary="Your preferences", responses=ERRORS_AUTH)
def my_settings(user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.system.get_user(user)


@router.put("/settings/me", response_model=UserSettings, tags=["settings"], summary="Replace your preferences",
            responses={**ERRORS_AUTH, **ERRORS_VALIDATION})
def put_my_settings(body: UserSettings, user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.system.save_user(user, body)


@router.get("/settings/system", response_model=SystemInfo, tags=["settings"], summary="System configuration (read-only for non-admins)",
            responses=ERRORS_AUTH)
def system_info(_: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.system.info()


@router.patch("/settings/system", response_model=SystemInfo, tags=["settings"], summary="Change system settings (admin)",
              responses={**ERRORS_AUTH, **ERRORS_VALIDATION})
def update_system(body: SystemSettingsUpdate, actor: User = Depends(require_admin), services: Services = Depends(get_services)):
    return services.system.update(actor, body)


# ---------- MT5 ----------

@router.get("/mt5/status", response_model=MT5Status, tags=["mt5"], summary="MT5 terminal and broker connection status", responses=ERRORS_AUTH)
def mt5_status(_: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.mt5.status()


@router.post("/mt5/connect", response_model=MT5Status, tags=["mt5"], summary="Connect an MT5 account (Phase 5)",
             responses={**ERRORS_AUTH, **ERRORS_VALIDATION, **ERRORS_NOT_AVAILABLE})
def mt5_connect(body: MT5ConnectRequest, request: Request, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    return services.mt5.connect(user, body, ip=client_ip(request))


@router.post("/mt5/disconnect", response_model=MT5Status, tags=["mt5"], summary="Disconnect MT5 (Phase 5)",
             responses={**ERRORS_AUTH, **ERRORS_NOT_AVAILABLE})
def mt5_disconnect(user: User = Depends(require_trader), services: Services = Depends(get_services)):
    return services.mt5.disconnect(user)


# ---------- Analysis (contract published now; engines arrive later) ----------

@router.get("/analysis/{symbol}", response_model=AnalysisResult, tags=["analysis"],
            summary="Technical market analysis (Phase 6)", responses={**ERRORS_AUTH, **ERRORS_NOT_AVAILABLE})
def technical_analysis(symbol: str, timeframe: Timeframe = Timeframe.H1, _: User = Depends(current_user)):
    raise FeatureNotAvailableError("Technical market analysis", 6)


@router.post("/analysis/{symbol}/ai", response_model=AnalysisResult, tags=["analysis"],
             summary="AI-assisted market analysis (Phase 8)", responses={**ERRORS_AUTH, **ERRORS_NOT_AVAILABLE})
def ai_analysis(symbol: str, timeframe: Timeframe = Timeframe.H1, _: User = Depends(current_user)):
    raise FeatureNotAvailableError("AI market analysis", 8)


# ---------- Audit ----------

@router.get("/audit", response_model=Page[AuditEntryOut], tags=["audit"], summary="Audit log, newest first (admin)", responses=ERRORS_AUTH)
def audit_log(action: str | None = Query(None, max_length=64, description="Prefix match, e.g. 'auth.'"),
              actor_id: str | None = None, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
              _: User = Depends(require_admin), services: Services = Depends(get_services)):
    items, total = services.audit.list(action=action, actor_id=actor_id, limit=limit, offset=offset)
    return Page(items=[AuditEntryOut.model_validate(e) for e in items], total=total, limit=limit, offset=offset)
