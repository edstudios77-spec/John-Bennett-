from datetime import datetime

from backend.core.errors import ConflictError, NotFoundError
from backend.domain.models import Signal, User
from backend.repositories.memory import SignalRepository, paginate
from backend.schemas.trading import SignalOut


class SignalService:
    """Stores and publishes strategy signals. The strategy engine (Phase 7) is the producer."""

    def __init__(self, repo: SignalRepository, events, notifications):
        self.repo = repo
        self.events = events
        self.notifications = notifications

    def record(self, signal: Signal) -> Signal:
        if self.repo.exists_for_candle(signal.strategy_id, signal.symbol, signal.timeframe, signal.candle_time, signal.direction):
            raise ConflictError("Duplicate signal for this strategy, symbol, candle and direction")
        s = self.repo.add(signal)
        self.events.publish("signals", SignalOut.model_validate(s).model_dump(mode="json"), user_id=s.owner_id)
        if s.direction in ("BUY", "SELL"):
            self.notifications.create(s.owner_id, category="signal", severity="info",
                                      title=f"{s.direction} signal on {s.symbol} {s.timeframe}",
                                      message="; ".join(s.reasons)[:300] or "New signal")
        return s

    def list(self, user: User, *, symbol=None, strategy_id=None, direction=None,
             since: datetime | None = None, limit: int = 50, offset: int = 0):
        items = self.repo.find(lambda s: s.owner_id == user.id
                               and (symbol is None or s.symbol == symbol.upper())
                               and (strategy_id is None or s.strategy_id == strategy_id)
                               and (direction is None or s.direction == direction)
                               and (since is None or s.created_at >= since))
        items.sort(key=lambda s: s.created_at, reverse=True)
        return paginate(items, limit, offset)

    def get(self, user: User, signal_id: str) -> Signal:
        s = self.repo.get(signal_id)
        if s is None or s.owner_id != user.id:
            raise NotFoundError("Signal not found")
        return s
