"""Thread-safe in-memory repositories (Phase 3).

Records are deep-copied on the way in and out, so callers cannot mutate
stored state without calling `update` — the same semantics a database gives.
Data does not survive a restart; Phase 4 replaces these with MySQL.
"""

import copy
import threading
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Generic, TypeVar

from backend.core.errors import ConflictError, NotFoundError
from backend.domain.models import (
    AuditEntry, EmergencyStopState, Notification, OrderRecord, RefreshSession, Signal, Strategy, User,
)

T = TypeVar("T")


class InMemoryRepository(Generic[T]):
    entity_name = "Record"

    def __init__(self) -> None:
        self._items: dict[str, T] = {}
        self._lock = threading.RLock()

    def add(self, item: T) -> T:
        with self._lock:
            if item.id in self._items:  # type: ignore[attr-defined]
                raise ConflictError(f"{self.entity_name} already exists")
            self._items[item.id] = copy.deepcopy(item)  # type: ignore[attr-defined]
            return copy.deepcopy(item)

    def get(self, item_id: str) -> T | None:
        with self._lock:
            item = self._items.get(item_id)
            return copy.deepcopy(item) if item else None

    def require(self, item_id: str) -> T:
        item = self.get(item_id)
        if item is None:
            raise NotFoundError(f"{self.entity_name} not found")
        return item

    def update(self, item: T) -> T:
        with self._lock:
            if item.id not in self._items:  # type: ignore[attr-defined]
                raise NotFoundError(f"{self.entity_name} not found")
            if hasattr(item, "updated_at"):
                from backend.core.timeutil import utcnow
                item.updated_at = utcnow()  # type: ignore[attr-defined]
            self._items[item.id] = copy.deepcopy(item)  # type: ignore[attr-defined]
            return copy.deepcopy(item)

    def delete(self, item_id: str) -> bool:
        with self._lock:
            return self._items.pop(item_id, None) is not None

    def find(self, predicate: Callable[[T], bool] = lambda _: True) -> list[T]:
        with self._lock:
            return [copy.deepcopy(i) for i in self._items.values() if predicate(i)]

    def count(self, predicate: Callable[[T], bool] = lambda _: True) -> int:
        with self._lock:
            return sum(1 for i in self._items.values() if predicate(i))


class UserRepository(InMemoryRepository[User]):
    entity_name = "User"

    def get_by_email(self, email: str) -> User | None:
        email = email.strip().lower()
        found = self.find(lambda u: u.email == email)
        return found[0] if found else None

    def add(self, item: User) -> User:
        with self._lock:
            if self.get_by_email(item.email):
                raise ConflictError("A user with this email already exists")
            return super().add(item)


class SessionRepository(InMemoryRepository[RefreshSession]):
    entity_name = "Session"

    def get_by_token_hash(self, token_hash: str) -> RefreshSession | None:
        found = self.find(lambda s: s.token_hash == token_hash)
        return found[0] if found else None

    def revoke_family(self, family_id: str, at: datetime) -> int:
        with self._lock:
            n = 0
            for s in self._items.values():
                if s.family_id == family_id and s.revoked_at is None:
                    s.revoked_at = at
                    n += 1
            return n

    def revoke_user(self, user_id: str, at: datetime) -> int:
        with self._lock:
            n = 0
            for s in self._items.values():
                if s.user_id == user_id and s.revoked_at is None:
                    s.revoked_at = at
                    n += 1
            return n


class StrategyRepository(InMemoryRepository[Strategy]):
    entity_name = "Strategy"

    def list_for_owner(self, owner_id: str) -> list[Strategy]:
        return sorted(self.find(lambda s: s.owner_id == owner_id), key=lambda s: s.created_at)

    def name_taken(self, owner_id: str, name: str, exclude_id: str | None = None) -> bool:
        key = name.strip().lower()
        return self.count(lambda s: s.owner_id == owner_id and s.id != exclude_id and s.name.strip().lower() == key) > 0


class SignalRepository(InMemoryRepository[Signal]):
    entity_name = "Signal"

    def exists_for_candle(self, strategy_id: str, symbol: str, timeframe: str, candle_time: datetime, direction: str) -> bool:
        """Duplicate-signal guard: one signal per strategy, symbol, candle and direction."""
        return self.count(lambda s: (s.strategy_id, s.symbol, s.timeframe, s.candle_time, s.direction)
                          == (strategy_id, symbol, timeframe, candle_time, direction)) > 0


class OrderRepository(InMemoryRepository[OrderRecord]):
    entity_name = "Order"

    def get_by_client_id(self, owner_id: str, client_order_id: str) -> OrderRecord | None:
        found = self.find(lambda o: o.owner_id == owner_id and o.client_order_id == client_order_id)
        return found[0] if found else None


class NotificationRepository(InMemoryRepository[Notification]):
    entity_name = "Notification"

    def mark_all_read(self, user_id: str) -> int:
        with self._lock:
            n = 0
            for item in self._items.values():
                if item.user_id == user_id and not item.read:
                    item.read = True
                    n += 1
            return n


class AuditRepository(InMemoryRepository[AuditEntry]):
    """Append-only: entries cannot be updated or deleted."""

    entity_name = "Audit entry"

    def update(self, item):  # noqa: D401
        raise PermissionError("Audit log is append-only")

    def delete(self, item_id):
        raise PermissionError("Audit log is append-only")


class KeyValueRepository:
    """Per-key JSON-like documents (user settings, risk profiles, system settings)."""

    def __init__(self) -> None:
        self._data: dict[str, dict] = {}
        self._lock = threading.RLock()

    def get(self, key: str) -> dict | None:
        with self._lock:
            v = self._data.get(key)
            return copy.deepcopy(v) if v is not None else None

    def put(self, key: str, value: dict) -> dict:
        with self._lock:
            self._data[key] = copy.deepcopy(value)
            return copy.deepcopy(value)


class EmergencyStopRepository:
    def __init__(self) -> None:
        self._state = EmergencyStopState()
        self._lock = threading.RLock()

    def get(self) -> EmergencyStopState:
        with self._lock:
            return copy.deepcopy(self._state)

    def save(self, state: EmergencyStopState) -> EmergencyStopState:
        with self._lock:
            self._state = copy.deepcopy(state)
            return copy.deepcopy(state)


def paginate(items: Iterable[T], limit: int, offset: int) -> tuple[list[T], int]:
    items = list(items)
    return items[offset: offset + limit], len(items)
