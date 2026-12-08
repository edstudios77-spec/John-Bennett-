"""Schemas for dashboard, analytics, notifications, settings, MT5, analysis and audit."""

from datetime import datetime
from typing import Literal

from pydantic import Field, SecretStr

from backend.schemas.account import AccountInfo
from backend.schemas.common import ApiModel, DataSource, Sourced
from backend.schemas.market import Timeframe
from backend.schemas.risk import EmergencyStopOut


# ---------- Notifications ----------

class NotificationOut(ApiModel):
    id: str
    category: Literal["trade", "signal", "risk", "system"]
    severity: Literal["info", "success", "warning", "danger"]
    title: str
    message: str
    read: bool
    created_at: datetime


class NotificationUpdate(ApiModel):
    read: bool


# ---------- Settings ----------

class UserSettings(ApiModel):
    default_symbol: str = Field("EURUSD", min_length=1, max_length=32)
    default_timeframe: Timeframe = Timeframe.H1
    notify_trades: bool = True
    notify_signals: bool = True
    notify_risk: bool = True
    notify_system: bool = True
    confirm_dangerous_actions: bool = True


class SystemSettings(ApiModel):
    allow_registration: bool
    maintenance_message: str = Field("", max_length=200)


class SystemSettingsUpdate(ApiModel):
    allow_registration: bool | None = None
    maintenance_message: str | None = Field(None, max_length=200)


class SystemInfo(ApiModel):
    environment: str
    data_mode: str
    live_trading_enabled: bool
    settings: SystemSettings


# ---------- MT5 ----------

class MT5ConnectRequest(ApiModel):
    login: int = Field(gt=0, lt=10**12)
    server: str = Field(min_length=1, max_length=100, pattern=r"^[\w.\-]+$")
    password: SecretStr = Field(min_length=1, max_length=128)
    account_type: Literal["DEMO", "LIVE"] = "DEMO"
    terminal_path: str | None = Field(None, max_length=260)


class MT5Status(ApiModel):
    connector: Literal["none", "mt5"]
    connected: bool
    data_mode: str
    data_source: DataSource
    account_login: int | None = None
    server: str | None = None
    trade_allowed: bool | None = None
    last_checked: datetime
    message: str


# ---------- Dashboard ----------

class DashboardSummary(Sourced):
    account: AccountInfo
    open_positions: int
    pending_orders: int
    daily_pnl: float
    total_trades: int
    win_rate: float
    active_strategies: int
    unread_notifications: int
    emergency_stop: EmergencyStopOut
    mt5: MT5Status
    live_trading_enabled: bool


# ---------- Analytics ----------

class EquityPoint(ApiModel):
    time: datetime
    value: float


class MonthlyPnl(ApiModel):
    month: str
    net: float


class GroupStats(ApiModel):
    key: str
    trades: int
    win_rate: float
    net: float


class PerformanceReport(Sourced):
    period_days: int | None
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    gross_profit: float
    gross_loss: float
    net_profit: float
    profit_factor: float | None
    avg_win: float
    avg_loss: float
    avg_r_multiple: float | None
    max_drawdown: float
    max_drawdown_percent: float
    avg_duration_seconds: float
    equity_curve: list[EquityPoint]
    monthly: list[MonthlyPnl]
    by_symbol: list[GroupStats]
    by_strategy: list[GroupStats]


# ---------- Analysis (contract only until Phases 6 and 8) ----------

class AnalysisResult(ApiModel):
    symbol: str
    timeframe: Timeframe
    trend: Literal["BULLISH", "BEARISH", "NEUTRAL"]
    market_condition: Literal["TRENDING", "RANGING", "BREAKOUT"]
    bullish_evidence: list[str]
    bearish_evidence: list[str]
    supporting_indicators: list[str]
    conflicting_indicators: list[str]
    signal_assessment: str
    confidence_score: float = Field(ge=0, le=100)
    confidence_type: Literal["statistical", "llm_subjective", "rule_agreement"]
    risk_observations: list[str]
    explanation: str
    indicators: dict[str, float | None]
    analysed_at: datetime
    source: DataSource


# ---------- Audit ----------

class AuditEntryOut(ApiModel):
    id: str
    created_at: datetime
    action: str
    outcome: str
    actor_id: str | None
    target: str | None
    details: dict
    ip: str | None
    request_id: str | None


# ---------- MT5 accounts (stored credentials) ----------

class MT5AccountCreate(ApiModel):
    label: str = Field("", max_length=60)
    login: int = Field(gt=0, lt=10**12)
    server: str = Field(min_length=1, max_length=100, pattern=r"^[\w.\-]+$")
    password: SecretStr = Field(min_length=1, max_length=128, description="Encrypted before storage; never returned")
    account_type: Literal["DEMO", "LIVE"] = "DEMO"
    terminal_path: str | None = Field(None, max_length=260)


class MT5AccountUpdate(ApiModel):
    label: str | None = Field(None, max_length=60)
    server: str | None = Field(None, min_length=1, max_length=100, pattern=r"^[\w.\-]+$")
    password: SecretStr | None = Field(None, min_length=1, max_length=128, description="Replaces the stored password")
    terminal_path: str | None = Field(None, max_length=260)


class MT5AccountOut(ApiModel):
    id: str
    label: str
    login: int
    server: str
    account_type: Literal["DEMO", "LIVE"]
    terminal_path: str | None
    has_password: bool = Field(description="A password is stored (encrypted). It is never returned.")
    last_connected_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ConnectionLogOut(ApiModel):
    id: int
    event: str
    success: bool
    message: str
    terminal_build: int | None
    latency_ms: int | None
    created_at: datetime
