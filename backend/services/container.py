"""Builds the database, every repository and every service once per application instance."""

import logging
from dataclasses import dataclass

from backend.core.config import DataMode, Settings
from backend.core.crypto import CredentialCipher
from backend.db import models as m
from backend.db.migrate import ensure_schema
from backend.db.session import Database
from backend.engine.market_data.base import MarketDataProvider
from backend.engine.market_data.mock import MockMarketDataProvider
from backend.repositories import sql as repos
from backend.services.audit import AuditService
from backend.services.auth import AuthService
from backend.services.market import AccountService, AnalyticsService, MarketService
from backend.services.mt5 import MT5Service
from backend.services.mt5_accounts import MT5AccountService
from backend.services.notifications import NotificationService
from backend.services.orders import OrderService
from backend.services.risk import RiskService
from backend.services.settings import SettingsService
from backend.services.signals import SignalService
from backend.services.strategies import StrategyService
from backend.services.users import UserService
from backend.websocket.manager import ConnectionManager

logger = logging.getLogger("backend")


@dataclass
class Services:
    settings: Settings
    db: Database
    provider: MarketDataProvider
    events: ConnectionManager
    audit: AuditService
    auth: AuthService
    users: UserService
    market: MarketService
    account: AccountService
    analytics: AnalyticsService
    strategies: StrategyService
    signals: SignalService
    notifications: NotificationService
    risk: RiskService
    orders: OrderService
    system: SettingsService
    mt5: MT5Service
    mt5_accounts: MT5AccountService
    user_repo: repos.UserRepository
    tables: dict  # generic CRUD repositories for tables filled by later phases


def build_provider(settings: Settings) -> MarketDataProvider:
    if settings.data_mode == DataMode.MOCK:
        return MockMarketDataProvider()
    raise RuntimeError("DATA_MODE=mt5 requires the MT5 connector, which arrives in Phase 5")


def build_services(settings: Settings, provider: MarketDataProvider | None = None, db: Database | None = None,
                   migrate: bool = True) -> Services:
    provider = provider or build_provider(settings)
    db = db or Database.from_settings(settings)
    if migrate:
        ensure_schema(db.engine, auto_migrate=settings.auto_migrate)
    # Symbols referenced by strategies, signals and orders must exist (foreign keys).
    symbols = repos.SymbolRepository(db)
    symbols.sync(provider.list_symbols(), source=str(getattr(provider.source, "value", provider.source)))

    events = ConnectionManager()
    user_repo, session_repo = repos.UserRepository(db), repos.SessionRepository(db)
    settings_repo = repos.SystemSettingsRepository(db)
    audit = AuditService(repos.AuditRepository(db))
    market = MarketService(provider)
    account = AccountService(provider)
    system = SettingsService(settings, repos.UserPreferencesRepository(db), settings_repo, market, audit)
    notifications = NotificationService(repos.NotificationRepository(db), events)
    risk = RiskService(repos.RiskProfileRepository(db), repos.EmergencyStopRepository(settings_repo), market, account, audit,
                       events, notifications, user_repo)
    tables = {name: repos.TableRepository(db, model) for name, model in {
        "account_connection_logs": m.AccountConnectionLogRow, "technical_indicators": m.TechnicalIndicatorRow,
        "ai_analysis": m.AIAnalysisRow, "trade_positions": m.TradePositionRow, "trade_executions": m.TradeExecutionRow,
        "trade_history": m.TradeHistoryRow, "performance_metrics": m.PerformanceMetricRow,
    }.items()}
    tables["market_symbols"] = symbols
    tables["market_candles"] = repos.CandleRepository(db)
    return Services(
        settings=settings, db=db, provider=provider, events=events, audit=audit,
        auth=AuthService(settings, user_repo, session_repo, audit, system, uow=db.unit_of_work),
        users=UserService(user_repo, session_repo, audit),
        market=market, account=account, analytics=AnalyticsService(provider),
        strategies=StrategyService(repos.StrategyRepository(db), market, audit),
        signals=SignalService(repos.SignalRepository(db), events, notifications),
        notifications=notifications, risk=risk,
        orders=OrderService(settings, repos.OrderRepository(db), market, risk, audit),
        system=system, mt5=MT5Service(settings, provider, audit),
        mt5_accounts=MT5AccountService(repos.MT5AccountRepository(db), tables["account_connection_logs"],
                                       CredentialCipher.from_settings(settings), audit),
        user_repo=user_repo, tables=tables,
    )
