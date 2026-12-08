"""MT5 connection management. The connector itself arrives in Phase 5."""

import logging

from backend.core.config import Settings
from backend.core.errors import FeatureNotAvailableError
from backend.core.timeutil import utcnow
from backend.domain.models import User
from backend.engine.market_data.base import MarketDataProvider
from backend.schemas.misc import MT5ConnectRequest, MT5Status
from backend.services.audit import AuditService

logger = logging.getLogger("backend.mt5")


class MT5Service:
    def __init__(self, settings: Settings, provider: MarketDataProvider, audit: AuditService):
        self.settings = settings
        self.provider = provider
        self.audit = audit

    def status(self) -> MT5Status:
        return MT5Status(
            connector="none", connected=False, data_mode=self.settings.data_mode.value, data_source=self.provider.source,
            last_checked=utcnow(),
            message="No MT5 connector is configured. Market and account data are MOCK data (development only).",
        )

    def connect(self, user: User, req: MT5ConnectRequest, ip: str | None = None) -> MT5Status:
        # The password is a SecretStr: it is never logged, audited or returned.
        self.audit.record("mt5.connect", actor_id=user.id, target=f"{req.login}@{req.server}", outcome="denied", ip=ip,
                          account_type=req.account_type, reason="connector not available")
        raise FeatureNotAvailableError("MT5 connection", 5)

    def disconnect(self, user: User) -> MT5Status:
        raise FeatureNotAvailableError("MT5 connection", 5)
