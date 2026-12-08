"""Order management API surface.

Execution is NOT implemented in Phase 3: every submission is validated,
checked against the emergency stop and the live-trading flag, audited and
then refused with TRADING_DISABLED. Phase 10 adds risk approval, MT5
submission, broker confirmation and reconciliation.
"""

from backend.core.config import Settings
from backend.core.errors import NotFoundError, TradingDisabledError
from backend.domain.models import OrderRecord, User
from backend.repositories.memory import OrderRepository, paginate
from backend.schemas.trading import ModifyPositionRequest, OrderRequest
from backend.services.audit import AuditService
from backend.services.market import MarketService
from backend.services.risk import RiskService

EXECUTION_PHASE = 10


class OrderService:
    def __init__(self, settings: Settings, repo: OrderRepository, market: MarketService, risk: RiskService, audit: AuditService):
        self.settings = settings
        self.repo = repo
        self.market = market
        self.risk = risk
        self.audit = audit

    def list(self, user: User, *, status: str | None, limit: int, offset: int):
        items = self.repo.find(lambda o: o.owner_id == user.id and (status is None or o.status == status))
        items.sort(key=lambda o: o.created_at, reverse=True)
        return paginate(items, limit, offset)

    def get(self, user: User, order_id: str) -> OrderRecord:
        o = self.repo.get(order_id)
        if o is None or o.owner_id != user.id:
            raise NotFoundError("Order not found")
        return o

    def _guard(self, user: User, action: str, ip: str | None, **details) -> None:
        """Checks every trading action goes through, in order. All refusals are audited."""
        if self.risk.emergency_state().active:
            self.audit.record(action, actor_id=user.id, outcome="denied", ip=ip, reason="emergency stop", **details)
            raise TradingDisabledError("Emergency stop is engaged. New orders are blocked.", code="EMERGENCY_STOP_ACTIVE")
        self.audit.record(action, actor_id=user.id, outcome="denied", ip=ip, reason="execution not available", **details)
        raise TradingDisabledError(
            f"Order execution is not available yet (Phase {EXECUTION_PHASE}). No order was sent.",
            details={"phase": EXECUTION_PHASE, "live_trading_enabled": self.settings.live_trading_enabled},
        )

    def submit(self, user: User, req: OrderRequest, ip: str | None = None) -> OrderRecord:
        # Validate the symbol exists before anything else.
        symbol = self.market.symbol(req.symbol).symbol
        existing = self.repo.get_by_client_id(user.id, req.client_order_id)
        if existing:
            return existing  # idempotent replay: never create a second order for the same key
        self._guard(user, "order.submit", ip, client_order_id=req.client_order_id, symbol=symbol,
                    side=req.side, volume=req.volume, order_type=req.order_type)
        raise AssertionError("unreachable")  # pragma: no cover

    def close_position(self, user: User, ticket: int, ip: str | None = None) -> None:
        self._guard(user, "position.close", ip, ticket=ticket)

    def modify_position(self, user: User, ticket: int, req: ModifyPositionRequest, ip: str | None = None) -> None:
        self._guard(user, "position.modify", ip, ticket=ticket, **req.model_dump())

    def cancel_order(self, user: User, ticket: int, ip: str | None = None) -> None:
        self._guard(user, "order.cancel", ip, ticket=ticket)
