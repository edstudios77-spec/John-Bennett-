"""Builds every repository and service once per application instance."""

from dataclasses import dataclass

from backend.core.config import DataMode, Settings
from backend.engine.market_data.base import MarketDataProvider
from backend.engine.market_data.mock import MockMarketDataProvider
from backend.repositories import memory as repos
from backend.services.audit import AuditService
from backend.services.auth import AuthService
from backend.services.market import AccountService, AnalyticsService, MarketService
from backend.services.mt5 import MT5Service
from backend.services.notifications import NotificationService
from backend.services.orders import OrderService
from backend.services.risk import RiskService
from backend.services.settings import SettingsService
from backend.services.signals import SignalService
from backend.services.strategies import StrategyService
from backend.services.users import UserService
from backend.websocket.manager import ConnectionManager


@dataclass
class Services:
    settings: Settings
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
    user_repo: repos.UserRepository


def build_provider(settings: Settings) -> MarketDataProvider:
    if settings.data_mode == DataMode.MOCK:
        return MockMarketDataProvider()
    raise RuntimeError("DATA_MODE=mt5 requires the MT5 connector, which arrives in Phase 5")


def build_services(settings: Settings, provider: MarketDataProvider | None = None) -> Services:
    provider = provider or build_provider(settings)
    events = ConnectionManager()
    user_repo, session_repo = repos.UserRepository(), repos.SessionRepository()
    audit = AuditService(repos.AuditRepository())
    market = MarketService(provider)
    account = AccountService(provider)
    system = SettingsService(settings, repos.KeyValueRepository(), repos.KeyValueRepository(), market, audit)
    notifications = NotificationService(repos.NotificationRepository(), events)
    risk = RiskService(repos.KeyValueRepository(), repos.EmergencyStopRepository(), market, account, audit, events,
                       notifications, user_repo)
    return Services(
        settings=settings, provider=provider, events=events, audit=audit,
        auth=AuthService(settings, user_repo, session_repo, audit, system),
        users=UserService(user_repo, session_repo, audit),
        market=market, account=account, analytics=AnalyticsService(provider),
        strategies=StrategyService(repos.StrategyRepository(), market, audit),
        signals=SignalService(repos.SignalRepository(), events, notifications),
        notifications=notifications, risk=risk,
        orders=OrderService(settings, repos.OrderRepository(), market, risk, audit),
        system=system, mt5=MT5Service(settings, provider, audit), user_repo=user_repo,
    )
