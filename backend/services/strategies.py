from backend.core.errors import ConflictError, NotFoundError
from backend.domain.models import Strategy, User
from backend.repositories.sql import StrategyRepository
from backend.schemas.strategy import StrategyCreate, StrategyUpdate
from backend.services.audit import AuditService
from backend.services.market import MarketService

MAX_STRATEGIES_PER_USER = 100


class StrategyService:
    def __init__(self, repo: StrategyRepository, market: MarketService, audit: AuditService):
        self.repo = repo
        self.market = market
        self.audit = audit

    def list(self, user: User) -> list[Strategy]:
        return self.repo.list_for_owner(user.id)

    def get(self, user: User, strategy_id: str) -> Strategy:
        s = self.repo.get(strategy_id)
        # Same 404 for "missing" and "someone else's", so IDs cannot be probed.
        if s is None or s.owner_id != user.id:
            raise NotFoundError("Strategy not found")
        return s

    def create(self, user: User, data: StrategyCreate) -> Strategy:
        if self.repo.count_for_owner(user.id) >= MAX_STRATEGIES_PER_USER:
            raise ConflictError(f"Strategy limit reached ({MAX_STRATEGIES_PER_USER})")
        symbol = self.market.symbol(data.symbol).symbol
        if self.repo.name_taken(user.id, data.name):
            raise ConflictError("A strategy with this name already exists")
        s = Strategy(owner_id=user.id, name=data.name, description=data.description.strip(), symbol=symbol,
                     timeframe=data.timeframe, config=data.config.model_dump(mode="json"), active=data.active)
        self.repo.add(s)
        self.audit.record("strategy.create", actor_id=user.id, target=s.id, name=s.name, active=s.active)
        return s

    def update(self, user: User, strategy_id: str, data: StrategyUpdate) -> Strategy:
        s = self.get(user, strategy_id)
        fields = data.model_dump(exclude_unset=True, mode="json")
        if "name" in fields and fields["name"] is not None:
            if self.repo.name_taken(user.id, fields["name"], exclude_id=s.id):
                raise ConflictError("A strategy with this name already exists")
            s.name = fields["name"]
        if fields.get("description") is not None:
            s.description = fields["description"].strip()
        if fields.get("symbol") is not None:
            s.symbol = self.market.symbol(fields["symbol"]).symbol
        if fields.get("timeframe") is not None:
            s.timeframe = fields["timeframe"]
        if fields.get("config") is not None:
            s.config = fields["config"]
        s = self.repo.update(s)
        self.audit.record("strategy.update", actor_id=user.id, target=s.id, fields=sorted(k for k, v in fields.items() if v is not None))
        return s

    def set_active(self, user: User, strategy_id: str, active: bool) -> Strategy:
        s = self.get(user, strategy_id)
        if s.active != active:
            s.active = active
            s = self.repo.update(s)
            self.audit.record("strategy.activate" if active else "strategy.deactivate", actor_id=user.id, target=s.id)
        return s

    def versions(self, user: User, strategy_id: str) -> "list[dict]":
        self.get(user, strategy_id)  # ownership check
        return self.repo.versions(strategy_id)

    def delete(self, user: User, strategy_id: str) -> None:
        s = self.get(user, strategy_id)
        self.repo.delete(s.id)
        self.audit.record("strategy.delete", actor_id=user.id, target=s.id, name=s.name)
