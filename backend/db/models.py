"""SQLAlchemy models: the 20 tables of the platform.

Conventions
* Primary keys: UUID strings for entities; auto-increment BIGINT for high-volume rows
  (candles, indicators, connection logs).
* Every timestamp is UTC (see types.UTCDateTime). Money, prices and volumes are DECIMAL.
* Every row that holds market or trading data records its `source`/`environment`
  (MOCK, MT5_DEMO, MT5_LIVE, BACKTEST, PAPER), so demo, backtest and live data are never mixed up.
* Sensitive credentials live only in `mt5_accounts.password_ciphertext`, encrypted, never in `users`.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, ForeignKey, Index, Integer, MetaData, SmallInteger, String, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from backend.db.types import Id, JSONType, Money, Percent, Price, UTCDateTime, Volume, utcnow

# Deterministic constraint names, so migrations are stable across databases.
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

ROLES = ("admin", "trader", "viewer")
SIDES = ("BUY", "SELL")
ENVIRONMENTS = ("MOCK", "MT5_DEMO", "MT5_LIVE", "BACKTEST", "PAPER")


def _in(column: str, values) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False)


# ---------------------------------------------------------------- users & access

class UserRow(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", ROLES), name="role"),)

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)  # Argon2id; never plain text
    display_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="trader", index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    preferences: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    last_login_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=True)

    sessions = relationship("UserSessionRow", back_populates="user", cascade="all, delete-orphan", passive_deletes=True)
    mt5_accounts = relationship("MT5AccountRow", back_populates="user", cascade="all, delete-orphan", passive_deletes=True)
    risk_profile = relationship("RiskProfileRow", back_populates="user", uselist=False, cascade="all, delete-orphan", passive_deletes=True)
    strategies = relationship("TradingStrategyRow", back_populates="owner", cascade="all, delete-orphan", passive_deletes=True)


class UserSessionRow(Base):
    """One refresh token (stored as its SHA-256 hash only)."""

    __tablename__ = "user_sessions"
    __table_args__ = (Index("ix_user_sessions_family_revoked", "family_id", "revoked_at"),)

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    family_id: Mapped[str] = mapped_column(Id(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    user_agent: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    ip: Mapped[str] = mapped_column(String(45), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    revoked_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=True)
    replaced_by: Mapped[str | None] = mapped_column(Id(), nullable=True)

    user = relationship("UserRow", back_populates="sessions")


class MT5AccountRow(TimestampMixin, Base):
    """Broker login details, kept apart from `users`. The password is encrypted (see core/crypto.py)."""

    __tablename__ = "mt5_accounts"
    __table_args__ = (
        UniqueConstraint("user_id", "login", "server", name="uq_mt5_accounts_user_login_server"),
        CheckConstraint(_in("account_type", ("DEMO", "LIVE")), name="account_type"),
    )

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    login: Mapped[int] = mapped_column(BigInteger, nullable=False)
    server: Mapped[str] = mapped_column(String(100), nullable=False)
    account_type: Mapped[str] = mapped_column(String(8), nullable=False, default="DEMO")
    password_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    terminal_path: Mapped[str | None] = mapped_column(String(260), nullable=True)
    last_connected_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=True)

    user = relationship("UserRow", back_populates="mt5_accounts")
    connection_logs = relationship("AccountConnectionLogRow", back_populates="account", passive_deletes=True)


class AccountConnectionLogRow(Base):
    __tablename__ = "account_connection_logs"
    __table_args__ = (Index("ix_account_connection_logs_account_time", "mt5_account_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    mt5_account_id: Mapped[str | None] = mapped_column(ForeignKey("mt5_accounts.id", ondelete="SET NULL"), nullable=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    event: Mapped[str] = mapped_column(String(32), nullable=False)  # connect | disconnect | failure | reconnect | heartbeat_lost
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    terminal_build: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    account = relationship("MT5AccountRow", back_populates="connection_logs")


# ---------------------------------------------------------------- market data

class MarketSymbolRow(Base):
    __tablename__ = "market_symbols"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    description: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    digits: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    tick_size: Mapped[Decimal] = mapped_column(Price(), nullable=False)
    tick_value: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    contract_size: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    volume_min: Mapped[Decimal] = mapped_column(Volume(), nullable=False)
    volume_max: Mapped[Decimal] = mapped_column(Volume(), nullable=False)
    volume_step: Mapped[Decimal] = mapped_column(Volume(), nullable=False)
    currency_base: Mapped[str] = mapped_column(String(10), nullable=False)
    currency_profit: Mapped[str] = mapped_column(String(10), nullable=False)
    trade_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False)


class MarketCandleRow(Base):
    __tablename__ = "market_candles"
    __table_args__ = (
        UniqueConstraint("symbol", "timeframe", "open_time", "source", name="uq_market_candles_bar"),
        Index("ix_market_candles_lookup", "symbol", "timeframe", "open_time"),
        CheckConstraint("low <= high", name="low_le_high"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("market_symbols.symbol", ondelete="CASCADE"), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(4), nullable=False)
    open_time: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    open: Mapped[Decimal] = mapped_column(Price(), nullable=False)
    high: Mapped[Decimal] = mapped_column(Price(), nullable=False)
    low: Mapped[Decimal] = mapped_column(Price(), nullable=False)
    close: Mapped[Decimal] = mapped_column(Price(), nullable=False)
    tick_volume: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    spread_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source: Mapped[str] = mapped_column(String(16), nullable=False)


class TechnicalIndicatorRow(Base):
    __tablename__ = "technical_indicators"
    __table_args__ = (
        UniqueConstraint("symbol", "timeframe", "candle_time", "name", "params_key", "source", name="uq_technical_indicators_point"),
        Index("ix_technical_indicators_lookup", "symbol", "timeframe", "name", "candle_time"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("market_symbols.symbol", ondelete="CASCADE"), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(4), nullable=False)
    candle_time: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    name: Mapped[str] = mapped_column(String(32), nullable=False)  # EMA, RSI, MACD, ATR, BB ...
    params_key: Mapped[str] = mapped_column(String(64), nullable=False)  # canonical form of parameters, e.g. "period=20"
    parameters: Mapped[dict] = mapped_column(JSONType, nullable=False)
    value: Mapped[dict] = mapped_column(JSONType, nullable=False)  # {"value": 1.08} or {"macd":..,"signal":..,"hist":..}
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


# ---------------------------------------------------------------- strategies, analysis, signals

class TradingStrategyRow(TimestampMixin, Base):
    __tablename__ = "trading_strategies"
    __table_args__ = (UniqueConstraint("owner_id", "name_key", name="uq_trading_strategies_owner_name"),)

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    name_key: Mapped[str] = mapped_column(String(60), nullable=False)  # normalised name for uniqueness
    description: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    symbol: Mapped[str] = mapped_column(ForeignKey("market_symbols.symbol"), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(4), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    owner = relationship("UserRow", back_populates="strategies")
    parameters = relationship("StrategyParameterRow", back_populates="strategy", cascade="all, delete-orphan",
                              passive_deletes=True, order_by="StrategyParameterRow.version")


class StrategyParameterRow(Base):
    """Every version of a strategy's configuration is kept, so signals and backtests stay reproducible."""

    __tablename__ = "strategy_parameters"
    __table_args__ = (UniqueConstraint("strategy_id", "version", name="uq_strategy_parameters_version"),)

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    strategy_id: Mapped[str] = mapped_column(ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    parameters: Mapped[dict] = mapped_column(JSONType, nullable=False)
    created_by: Mapped[str | None] = mapped_column(Id(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    strategy = relationship("TradingStrategyRow", back_populates="parameters")


class AIAnalysisRow(Base):
    __tablename__ = "ai_analysis"
    __table_args__ = (
        Index("ix_ai_analysis_symbol_time", "symbol", "timeframe", "created_at"),
        CheckConstraint("confidence >= 0 AND confidence <= 100", name="confidence_range"),
        CheckConstraint(_in("direction", ("BUY", "SELL", "HOLD")), name="direction"),
    )

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("market_symbols.symbol"), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(4), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    direction: Mapped[str] = mapped_column(String(4), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Percent(), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    reasons: Mapped[list] = mapped_column(JSONType, nullable=False)
    risks: Mapped[list] = mapped_column(JSONType, nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # what the model saw, for reproducibility
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class TradingSignalRow(Base):
    __tablename__ = "trading_signals"
    __table_args__ = (
        # Duplicate-signal guard enforced by the database itself.
        UniqueConstraint("strategy_id", "symbol", "timeframe", "candle_time", "direction", name="uq_trading_signals_candle"),
        Index("ix_trading_signals_owner_time", "owner_id", "created_at"),
        CheckConstraint(_in("direction", ("BUY", "SELL", "HOLD")), name="direction"),
    )

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    strategy_id: Mapped[str] = mapped_column(ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=False)
    strategy_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    symbol: Mapped[str] = mapped_column(ForeignKey("market_symbols.symbol"), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(4), nullable=False)
    direction: Mapped[str] = mapped_column(String(4), nullable=False)
    candle_time: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    entry_reference: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    stop_loss_reference: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    take_profit_reference: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    reasons: Mapped[list] = mapped_column(JSONType, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSONType, nullable=False)
    ai_analysis_id: Mapped[str | None] = mapped_column(ForeignKey("ai_analysis.id", ondelete="SET NULL"), nullable=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


# ---------------------------------------------------------------- risk

class RiskProfileRow(TimestampMixin, Base):
    __tablename__ = "risk_profiles"

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    sizing_mode: Mapped[str] = mapped_column(String(8), nullable=False)
    risk_per_trade_percent: Mapped[Decimal] = mapped_column(Percent(), nullable=False)
    fixed_lots: Mapped[Decimal] = mapped_column(Volume(), nullable=False)
    max_open_trades: Mapped[int] = mapped_column(Integer, nullable=False)
    max_daily_loss_percent: Mapped[Decimal] = mapped_column(Percent(), nullable=False)
    max_drawdown_percent: Mapped[Decimal] = mapped_column(Percent(), nullable=False)
    max_exposure_per_symbol_percent: Mapped[Decimal] = mapped_column(Percent(), nullable=False)
    max_aggregate_exposure_percent: Mapped[Decimal] = mapped_column(Percent(), nullable=False)
    max_spread_points: Mapped[int] = mapped_column(Integer, nullable=False)
    max_slippage_points: Mapped[int] = mapped_column(Integer, nullable=False)
    min_margin_level_percent: Mapped[Decimal] = mapped_column(Percent(), nullable=False)
    require_stop_loss: Mapped[bool] = mapped_column(Boolean, nullable=False)
    min_reward_risk: Mapped[Decimal] = mapped_column(Percent(), nullable=False)
    sessions: Mapped[list] = mapped_column(JSONType, nullable=False)
    manual_approval_above_risk_percent: Mapped[Decimal] = mapped_column(Percent(), nullable=False)

    user = relationship("UserRow", back_populates="risk_profile")


# ---------------------------------------------------------------- trading

class TradeOrderRow(TimestampMixin, Base):
    __tablename__ = "trade_orders"
    __table_args__ = (
        UniqueConstraint("owner_id", "client_order_id", name="uq_trade_orders_owner_client_id"),  # idempotency
        Index("ix_trade_orders_owner_time", "owner_id", "created_at"),
        CheckConstraint(_in("side", SIDES), name="side"),
        CheckConstraint("volume > 0", name="volume_positive"),
    )

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    mt5_account_id: Mapped[str | None] = mapped_column(ForeignKey("mt5_accounts.id", ondelete="SET NULL"), nullable=True)
    strategy_id: Mapped[str | None] = mapped_column(ForeignKey("trading_strategies.id", ondelete="SET NULL"), nullable=True)
    signal_id: Mapped[str | None] = mapped_column(ForeignKey("trading_signals.id", ondelete="SET NULL"), nullable=True)
    client_order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    symbol: Mapped[str] = mapped_column(ForeignKey("market_symbols.symbol"), nullable=False)
    side: Mapped[str] = mapped_column(String(4), nullable=False)
    order_type: Mapped[str] = mapped_column(String(16), nullable=False)
    volume: Mapped[Decimal] = mapped_column(Volume(), nullable=False)
    price: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    stop_loss: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    take_profit: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    broker_ticket: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    message: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    environment: Mapped[str] = mapped_column(String(10), nullable=False, default="MOCK")


class TradePositionRow(Base):
    __tablename__ = "trade_positions"
    __table_args__ = (
        UniqueConstraint("mt5_account_id", "ticket", "environment", name="uq_trade_positions_ticket"),
        Index("ix_trade_positions_owner_status", "owner_id", "status"),
        CheckConstraint(_in("side", SIDES), name="side"),
    )

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    mt5_account_id: Mapped[str | None] = mapped_column(ForeignKey("mt5_accounts.id", ondelete="SET NULL"), nullable=True)
    order_id: Mapped[str | None] = mapped_column(ForeignKey("trade_orders.id", ondelete="SET NULL"), nullable=True)
    strategy_id: Mapped[str | None] = mapped_column(ForeignKey("trading_strategies.id", ondelete="SET NULL"), nullable=True)
    ticket: Mapped[int] = mapped_column(BigInteger, nullable=False)
    symbol: Mapped[str] = mapped_column(ForeignKey("market_symbols.symbol"), nullable=False)
    side: Mapped[str] = mapped_column(String(4), nullable=False)
    volume: Mapped[Decimal] = mapped_column(Volume(), nullable=False)
    open_price: Mapped[Decimal] = mapped_column(Price(), nullable=False)
    current_price: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    stop_loss: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    take_profit: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    swap: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=0)
    profit: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="open")  # open | closed
    environment: Mapped[str] = mapped_column(String(10), nullable=False)
    opened_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    closed_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False)


class TradeExecutionRow(Base):
    """One broker deal (fill). Several executions can belong to one order or position."""

    __tablename__ = "trade_executions"
    __table_args__ = (
        UniqueConstraint("deal_ticket", "environment", name="uq_trade_executions_deal"),
        CheckConstraint(_in("side", SIDES), name="side"),
    )

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("trade_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    position_id: Mapped[str | None] = mapped_column(ForeignKey("trade_positions.id", ondelete="SET NULL"), nullable=True, index=True)
    deal_ticket: Mapped[int] = mapped_column(BigInteger, nullable=False)
    symbol: Mapped[str] = mapped_column(ForeignKey("market_symbols.symbol"), nullable=False)
    side: Mapped[str] = mapped_column(String(4), nullable=False)
    entry: Mapped[str] = mapped_column(String(4), nullable=False)  # IN | OUT
    volume: Mapped[Decimal] = mapped_column(Volume(), nullable=False)
    requested_price: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    price: Mapped[Decimal] = mapped_column(Price(), nullable=False)
    slippage_points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    commission: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=0)
    swap: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=0)
    fee: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=0)
    profit: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=0)
    retcode: Mapped[int | None] = mapped_column(Integer, nullable=True)
    environment: Mapped[str] = mapped_column(String(10), nullable=False)
    executed_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class TradeHistoryRow(Base):
    """Closed trades, one row per closed position."""

    __tablename__ = "trade_history"
    __table_args__ = (
        UniqueConstraint("mt5_account_id", "ticket", "environment", name="uq_trade_history_ticket"),
        Index("ix_trade_history_owner_close", "owner_id", "close_time"),
        Index("ix_trade_history_symbol_close", "symbol", "close_time"),
        CheckConstraint(_in("side", SIDES), name="side"),
    )

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    mt5_account_id: Mapped[str | None] = mapped_column(ForeignKey("mt5_accounts.id", ondelete="SET NULL"), nullable=True)
    position_id: Mapped[str | None] = mapped_column(ForeignKey("trade_positions.id", ondelete="SET NULL"), nullable=True)
    strategy_id: Mapped[str | None] = mapped_column(ForeignKey("trading_strategies.id", ondelete="SET NULL"), nullable=True)
    ticket: Mapped[int] = mapped_column(BigInteger, nullable=False)
    symbol: Mapped[str] = mapped_column(ForeignKey("market_symbols.symbol"), nullable=False)
    side: Mapped[str] = mapped_column(String(4), nullable=False)
    volume: Mapped[Decimal] = mapped_column(Volume(), nullable=False)
    open_time: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    close_time: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    open_price: Mapped[Decimal] = mapped_column(Price(), nullable=False)
    close_price: Mapped[Decimal] = mapped_column(Price(), nullable=False)
    stop_loss: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    take_profit: Mapped[Decimal] = mapped_column(Price(), nullable=True)
    commission: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=0)
    swap: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=0)
    profit: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    environment: Mapped[str] = mapped_column(String(10), nullable=False)


class PerformanceMetricRow(Base):
    __tablename__ = "performance_metrics"
    __table_args__ = (
        UniqueConstraint("owner_id", "scope", "environment", "period", "period_start", name="uq_performance_metrics_period"),
    )

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    strategy_id: Mapped[str | None] = mapped_column(ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=True)
    scope: Mapped[str] = mapped_column(String(40), nullable=False)  # "all" or "strategy:<id>": NULL-free uniqueness
    environment: Mapped[str] = mapped_column(String(10), nullable=False)
    period: Mapped[str] = mapped_column(String(8), nullable=False)  # day | month | all
    period_start: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    period_end: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    trades: Mapped[int] = mapped_column(Integer, nullable=False)
    wins: Mapped[int] = mapped_column(Integer, nullable=False)
    losses: Mapped[int] = mapped_column(Integer, nullable=False)
    gross_profit: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    gross_loss: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    net_profit: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    max_drawdown: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    win_rate: Mapped[Decimal] = mapped_column(Percent(), nullable=False)
    profit_factor: Mapped[Decimal] = mapped_column(Percent(), nullable=True)  # NULL when there were no losses
    expectancy: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


# ---------------------------------------------------------------- notifications, settings, audit

class NotificationRow(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_read_time", "user_id", "read", "created_at"),)

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class SystemSettingRow(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONType, nullable=False)
    updated_by: Mapped[str | None] = mapped_column(Id(), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False)


class AuditLogRow(Base):
    """Append-only. The application never updates or deletes rows; in production the database
    user should also lack UPDATE/DELETE on this table (see docs/database.md)."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_action_time", "action", "created_at"),
        Index("ix_audit_logs_actor_time", "actor_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(Id(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(Id(), nullable=True)  # no FK: entries outlive deleted users
    target: Mapped[str | None] = mapped_column(String(254), nullable=True)
    details: Mapped[dict] = mapped_column(JSONType, nullable=False)
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


ALL_TABLES = sorted(Base.metadata.tables)
