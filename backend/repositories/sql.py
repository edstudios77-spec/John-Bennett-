"""SQLAlchemy repositories.

They accept and return the domain dataclasses (backend/domain/models.py), so services never
hold ORM objects or sessions. Every method runs in `Database.run`, which commits, rolls back,
retries transient failures, or joins an enclosing `unit_of_work()`.
"""

import dataclasses
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from typing import Any, Generic, TypeVar

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from backend.core.errors import ConflictError, NotFoundError
from backend.core.timeutil import utcnow
from backend.db import models as m
from backend.db.session import Database
from backend.domain.models import (
    AuditEntry, EmergencyStopState, Notification, OrderRecord, RefreshSession, Role, Signal, Strategy, User, new_id,
)

T = TypeVar("T")


def _plain(value: Any) -> Any:
    return float(value) if isinstance(value, Decimal) else value


def _to_domain(row, cls, **overrides):
    values = {}
    for f in dataclasses.fields(cls):
        if f.name in overrides:
            values[f.name] = overrides[f.name]
        elif hasattr(row, f.name):
            values[f.name] = _plain(getattr(row, f.name))
    return cls(**values)


def _row_dict(row) -> dict:
    return {c.key: getattr(row, c.key) for c in row.__table__.columns}


def name_key(name: str) -> str:
    return " ".join(name.split()).lower()


class SqlRepository(Generic[T]):
    """Domain-object repository for one table."""

    model: type
    domain: type
    entity_name = "Record"

    def __init__(self, db: Database):
        self.db = db

    # mapping hooks
    def to_domain(self, row) -> T:
        return _to_domain(row, self.domain)

    def apply(self, row, item: T) -> None:
        for f in dataclasses.fields(self.domain):
            if f.name not in ("id", "created_at") and hasattr(row, f.name):
                value = getattr(item, f.name)
                setattr(row, f.name, value.value if isinstance(value, Role) else value)

    # CRUD
    def add(self, item: T) -> T:
        def op(s: Session):
            row = self.model(id=item.id, created_at=item.created_at)  # type: ignore[attr-defined]
            self.apply(row, item)
            s.add(row)
            s.flush()
            return self.to_domain(row)
        return self.db.run(op)

    def get(self, item_id: str) -> T | None:
        def op(s: Session):
            row = s.get(self.model, item_id)
            return self.to_domain(row) if row else None
        return self.db.run(op)

    def require(self, item_id: str) -> T:
        item = self.get(item_id)
        if item is None:
            raise NotFoundError(f"{self.entity_name} not found")
        return item

    def update(self, item: T) -> T:
        def op(s: Session):
            row = s.get(self.model, item.id)  # type: ignore[attr-defined]
            if row is None:
                raise NotFoundError(f"{self.entity_name} not found")
            self.apply(row, item)
            if hasattr(row, "updated_at"):
                row.updated_at = utcnow()
            s.flush()
            return self.to_domain(row)
        return self.db.run(op)

    def delete(self, item_id: str) -> bool:
        return self.db.run(lambda s: s.execute(delete(self.model).where(self.model.id == item_id)).rowcount > 0)

    def _page(self, s: Session, stmt, order_by, limit: int, offset: int) -> tuple[list[T], int]:
        total = s.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = s.scalars(stmt.order_by(*order_by).limit(limit).offset(offset)).all()
        return [self.to_domain(r) for r in rows], total


class UserRepository(SqlRepository[User]):
    model, domain, entity_name = m.UserRow, User, "User"

    def to_domain(self, row) -> User:
        return _to_domain(row, User, role=Role(row.role))

    def add(self, item: User) -> User:
        item.email = item.email.strip().lower()
        if self.get_by_email(item.email):
            raise ConflictError("A user with this email already exists")
        return super().add(item)

    def get_by_email(self, email: str) -> User | None:
        email = email.strip().lower()
        return self.db.run(lambda s: (lambda r: self.to_domain(r) if r else None)(
            s.scalar(select(m.UserRow).where(m.UserRow.email == email))))

    def count(self) -> int:
        return self.db.run(lambda s: s.scalar(select(func.count()).select_from(m.UserRow)))

    def count_active_admins(self) -> int:
        return self.db.run(lambda s: s.scalar(select(func.count()).select_from(m.UserRow).where(
            m.UserRow.role == Role.ADMIN.value, m.UserRow.is_active.is_(True))))

    def active_ids(self) -> list[str]:
        return self.db.run(lambda s: list(s.scalars(select(m.UserRow.id).where(m.UserRow.is_active.is_(True)))))

    def page(self, limit: int, offset: int) -> tuple[list[User], int]:
        return self.db.run(lambda s: self._page(s, select(m.UserRow), [m.UserRow.created_at, m.UserRow.id], limit, offset))


class SessionRepository(SqlRepository[RefreshSession]):
    model, domain, entity_name = m.UserSessionRow, RefreshSession, "Session"

    def get_by_token_hash(self, token_hash: str, for_update: bool = False) -> RefreshSession | None:
        stmt = select(m.UserSessionRow).where(m.UserSessionRow.token_hash == token_hash)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.run(lambda s: (lambda r: self.to_domain(r) if r else None)(s.scalar(stmt)))

    def revoke_family(self, family_id: str, at: datetime) -> int:
        return self.db.run(lambda s: s.execute(update(m.UserSessionRow).where(
            m.UserSessionRow.family_id == family_id, m.UserSessionRow.revoked_at.is_(None)).values(revoked_at=at)).rowcount)

    def revoke_user(self, user_id: str, at: datetime) -> int:
        return self.db.run(lambda s: s.execute(update(m.UserSessionRow).where(
            m.UserSessionRow.user_id == user_id, m.UserSessionRow.revoked_at.is_(None)).values(revoked_at=at)).rowcount)

    def count_live_in_family(self, family_id: str) -> int:
        return self.db.run(lambda s: s.scalar(select(func.count()).select_from(m.UserSessionRow).where(
            m.UserSessionRow.family_id == family_id, m.UserSessionRow.revoked_at.is_(None))))

    def purge_expired(self, before: datetime) -> int:
        """Housekeeping: delete sessions that expired before `before`."""
        return self.db.run(lambda s: s.execute(delete(m.UserSessionRow).where(m.UserSessionRow.expires_at < before)).rowcount)


class StrategyRepository(SqlRepository[Strategy]):
    """Strategies with versioned parameters: each config change adds a `strategy_parameters` row."""

    model, domain, entity_name = m.TradingStrategyRow, Strategy, "Strategy"

    def _config(self, s: Session, row) -> dict:
        return s.scalar(select(m.StrategyParameterRow.parameters).where(
            m.StrategyParameterRow.strategy_id == row.id, m.StrategyParameterRow.version == row.current_version))

    def _domain(self, s: Session, row) -> Strategy:
        return _to_domain(row, Strategy, config=self._config(s, row))

    def add(self, item: Strategy) -> Strategy:
        def op(s: Session):
            row = m.TradingStrategyRow(id=item.id, owner_id=item.owner_id, name=item.name, name_key=name_key(item.name),
                                       description=item.description, symbol=item.symbol, timeframe=item.timeframe,
                                       active=item.active, current_version=1, created_at=item.created_at, updated_at=item.updated_at)
            s.add(row)
            s.flush()
            s.add(m.StrategyParameterRow(id=new_id(), strategy_id=row.id, version=1, parameters=item.config, created_by=item.owner_id))
            s.flush()
            return self._domain(s, row)
        return self.db.run(op)

    def get(self, item_id: str) -> Strategy | None:
        def op(s: Session):
            row = s.get(m.TradingStrategyRow, item_id)
            return self._domain(s, row) if row else None
        return self.db.run(op)

    def update(self, item: Strategy) -> Strategy:
        def op(s: Session):
            row = s.get(m.TradingStrategyRow, item.id, with_for_update=True)
            if row is None:
                raise NotFoundError("Strategy not found")
            if self._config(s, row) != item.config:
                row.current_version += 1
                s.add(m.StrategyParameterRow(id=new_id(), strategy_id=row.id, version=row.current_version,
                                             parameters=item.config, created_by=item.owner_id))
            row.name, row.name_key = item.name, name_key(item.name)
            row.description, row.symbol, row.timeframe, row.active = item.description, item.symbol, item.timeframe, item.active
            row.updated_at = utcnow()
            s.flush()
            return self._domain(s, row)
        return self.db.run(op)

    def list_for_owner(self, owner_id: str) -> list[Strategy]:
        return self.db.run(lambda s: [self._domain(s, r) for r in s.scalars(select(m.TradingStrategyRow).where(
            m.TradingStrategyRow.owner_id == owner_id).order_by(m.TradingStrategyRow.created_at, m.TradingStrategyRow.id))])

    def count_for_owner(self, owner_id: str) -> int:
        return self.db.run(lambda s: s.scalar(select(func.count()).select_from(m.TradingStrategyRow).where(
            m.TradingStrategyRow.owner_id == owner_id)))

    def name_taken(self, owner_id: str, name: str, exclude_id: str | None = None) -> bool:
        def op(s: Session):
            stmt = select(func.count()).select_from(m.TradingStrategyRow).where(
                m.TradingStrategyRow.owner_id == owner_id, m.TradingStrategyRow.name_key == name_key(name))
            if exclude_id:
                stmt = stmt.where(m.TradingStrategyRow.id != exclude_id)
            return s.scalar(stmt) > 0
        return self.db.run(op)

    def versions(self, strategy_id: str) -> list[dict]:
        return self.db.run(lambda s: [
            {"version": r.version, "parameters": r.parameters, "created_by": r.created_by, "created_at": r.created_at}
            for r in s.scalars(select(m.StrategyParameterRow).where(m.StrategyParameterRow.strategy_id == strategy_id)
                               .order_by(m.StrategyParameterRow.version.desc()))])

    def current_version(self, strategy_id: str) -> int | None:
        return self.db.run(lambda s: s.scalar(select(m.TradingStrategyRow.current_version).where(m.TradingStrategyRow.id == strategy_id)))


class SignalRepository(SqlRepository[Signal]):
    model, domain, entity_name = m.TradingSignalRow, Signal, "Signal"

    def add(self, item: Signal) -> Signal:
        def op(s: Session):
            version = s.scalar(select(m.TradingStrategyRow.current_version).where(m.TradingStrategyRow.id == item.strategy_id))
            row = m.TradingSignalRow(id=item.id, created_at=item.created_at, strategy_version=version)
            self.apply(row, item)
            s.add(row)
            s.flush()
            return self.to_domain(row)
        return self.db.run(op)

    def exists_for_candle(self, strategy_id: str, symbol: str, timeframe: str, candle_time: datetime, direction: str) -> bool:
        return self.db.run(lambda s: s.scalar(select(func.count()).select_from(m.TradingSignalRow).where(
            m.TradingSignalRow.strategy_id == strategy_id, m.TradingSignalRow.symbol == symbol,
            m.TradingSignalRow.timeframe == timeframe, m.TradingSignalRow.candle_time == candle_time,
            m.TradingSignalRow.direction == direction)) > 0)

    def search(self, owner_id: str, *, symbol=None, strategy_id=None, direction=None, since=None, limit=50, offset=0):
        R = m.TradingSignalRow
        stmt = select(R).where(R.owner_id == owner_id)
        if symbol:
            stmt = stmt.where(R.symbol == symbol.upper())
        if strategy_id:
            stmt = stmt.where(R.strategy_id == strategy_id)
        if direction:
            stmt = stmt.where(R.direction == direction)
        if since:
            stmt = stmt.where(R.created_at >= since)
        return self.db.run(lambda s: self._page(s, stmt, [R.created_at.desc(), R.id], limit, offset))


class OrderRepository(SqlRepository[OrderRecord]):
    model, domain, entity_name = m.TradeOrderRow, OrderRecord, "Order"

    def get_by_client_id(self, owner_id: str, client_order_id: str) -> OrderRecord | None:
        return self.db.run(lambda s: (lambda r: self.to_domain(r) if r else None)(s.scalar(select(m.TradeOrderRow).where(
            m.TradeOrderRow.owner_id == owner_id, m.TradeOrderRow.client_order_id == client_order_id))))

    def search(self, owner_id: str, *, status=None, limit=50, offset=0):
        R = m.TradeOrderRow
        stmt = select(R).where(R.owner_id == owner_id)
        if status:
            stmt = stmt.where(R.status == status)
        return self.db.run(lambda s: self._page(s, stmt, [R.created_at.desc(), R.id], limit, offset))


class NotificationRepository(SqlRepository[Notification]):
    model, domain, entity_name = m.NotificationRow, Notification, "Notification"

    def add_many(self, items: Iterable[Notification]) -> int:
        def op(s: Session):
            rows = [m.NotificationRow(id=n.id, user_id=n.user_id, category=n.category, severity=n.severity,
                                      title=n.title, message=n.message, read=n.read, created_at=n.created_at) for n in items]
            s.add_all(rows)
            return len(rows)
        return self.db.run(op)

    def search(self, user_id: str, *, unread=None, category=None, limit=50, offset=0):
        R = m.NotificationRow
        stmt = select(R).where(R.user_id == user_id)
        if unread is not None:
            stmt = stmt.where(R.read.is_(not unread))
        if category:
            stmt = stmt.where(R.category == category)
        return self.db.run(lambda s: self._page(s, stmt, [R.created_at.desc(), R.id], limit, offset))

    def unread_count(self, user_id: str) -> int:
        return self.db.run(lambda s: s.scalar(select(func.count()).select_from(m.NotificationRow).where(
            m.NotificationRow.user_id == user_id, m.NotificationRow.read.is_(False))))

    def mark_all_read(self, user_id: str) -> int:
        return self.db.run(lambda s: s.execute(update(m.NotificationRow).where(
            m.NotificationRow.user_id == user_id, m.NotificationRow.read.is_(False)).values(read=True)).rowcount)


class AuditRepository(SqlRepository[AuditEntry]):
    """Append-only: no update or delete."""

    model, domain, entity_name = m.AuditLogRow, AuditEntry, "Audit entry"

    def update(self, item):
        raise PermissionError("Audit log is append-only")

    def delete(self, item_id):
        raise PermissionError("Audit log is append-only")

    def search(self, *, action_prefix=None, actor_id=None, limit=50, offset=0):
        R = m.AuditLogRow
        stmt = select(R)
        if action_prefix:
            escaped = action_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            stmt = stmt.where(R.action.like(escaped + "%", escape="\\"))
        if actor_id:
            stmt = stmt.where(R.actor_id == actor_id)
        return self.db.run(lambda s: self._page(s, stmt, [R.created_at.desc(), R.id], limit, offset))


# ---------------------------------------------------------------- documents stored per user / per key

class UserPreferencesRepository:
    def __init__(self, db: Database):
        self.db = db

    def get(self, user_id: str) -> dict | None:
        return self.db.run(lambda s: s.scalar(select(m.UserRow.preferences).where(m.UserRow.id == user_id)))

    def put(self, user_id: str, value: dict) -> dict:
        def op(s: Session):
            if s.execute(update(m.UserRow).where(m.UserRow.id == user_id).values(preferences=value)).rowcount == 0:
                raise NotFoundError("User not found")
            return value
        return self.db.run(op)


RISK_FIELDS = [c.key for c in m.RiskProfileRow.__table__.columns if c.key not in ("id", "user_id", "created_at", "updated_at")]


class RiskProfileRepository:
    def __init__(self, db: Database):
        self.db = db

    def get(self, user_id: str) -> dict | None:
        def op(s: Session):
            row = s.scalar(select(m.RiskProfileRow).where(m.RiskProfileRow.user_id == user_id))
            return {k: _plain(getattr(row, k)) for k in RISK_FIELDS} if row else None
        return self.db.run(op)

    def put(self, user_id: str, value: dict) -> dict:
        def op(s: Session):
            row = s.scalar(select(m.RiskProfileRow).where(m.RiskProfileRow.user_id == user_id).with_for_update())
            if row is None:
                row = m.RiskProfileRow(id=new_id(), user_id=user_id)
                s.add(row)
            for k in RISK_FIELDS:
                setattr(row, k, value[k])
            row.updated_at = utcnow()
            return value
        return self.db.run(op)


class SystemSettingsRepository:
    def __init__(self, db: Database):
        self.db = db

    def get(self, key: str) -> dict | None:
        return self.db.run(lambda s: s.scalar(select(m.SystemSettingRow.value).where(m.SystemSettingRow.key == key)))

    def put(self, key: str, value: dict, updated_by: str | None = None) -> dict:
        def op(s: Session):
            row = s.get(m.SystemSettingRow, key, with_for_update=True)
            if row is None:
                s.add(m.SystemSettingRow(key=key, value=value, updated_by=updated_by))
            else:
                row.value, row.updated_by, row.updated_at = value, updated_by, utcnow()
            return value
        return self.db.run(op)


EMERGENCY_KEY = "emergency_stop"


class EmergencyStopRepository:
    """The emergency stop survives restarts: it is stored, not held in memory."""

    def __init__(self, settings_repo: SystemSettingsRepository):
        self.settings = settings_repo

    def get(self) -> EmergencyStopState:
        raw = self.settings.get(EMERGENCY_KEY)
        if not raw:
            return EmergencyStopState()
        for k in ("engaged_at", "released_at"):
            if raw.get(k):
                raw[k] = datetime.fromisoformat(raw[k])
        return EmergencyStopState(**raw)

    def save(self, state: EmergencyStopState) -> EmergencyStopState:
        raw = dataclasses.asdict(state)
        for k in ("engaged_at", "released_at"):
            raw[k] = raw[k].isoformat() if raw[k] else None
        self.settings.put(EMERGENCY_KEY, raw, updated_by=state.released_by if not state.active else state.engaged_by)
        return state


# ---------------------------------------------------------------- market data

class SymbolRepository:
    def __init__(self, db: Database):
        self.db = db

    FIELDS = [c.key for c in m.MarketSymbolRow.__table__.columns if c.key not in ("source", "updated_at")]

    def sync(self, specs: Iterable, source: str) -> int:
        """Insert or update symbol specifications (from the market data provider)."""
        def op(s: Session):
            n = 0
            for spec in specs:
                data = spec.model_dump() if hasattr(spec, "model_dump") else dict(spec)
                row = s.get(m.MarketSymbolRow, data["symbol"])
                if row is None:
                    row = m.MarketSymbolRow(symbol=data["symbol"])
                    s.add(row)
                for k in self.FIELDS:
                    if k != "symbol":
                        setattr(row, k, data[k])
                row.source = source
                n += 1
            return n
        return self.db.run(op)

    def list(self) -> list[dict]:
        return self.db.run(lambda s: [{k: _plain(v) for k, v in _row_dict(r).items()}
                                      for r in s.scalars(select(m.MarketSymbolRow).order_by(m.MarketSymbolRow.symbol))])


class CandleRepository:
    def __init__(self, db: Database):
        self.db = db

    def upsert_many(self, symbol: str, timeframe: str, candles: Iterable[dict], source: str) -> int:
        """Store bars idempotently: a bar already stored for (symbol, timeframe, time, source) is updated, not duplicated."""
        def op(s: Session):
            candles_ = list(candles)
            if not candles_:
                return 0
            times = [c["time"] for c in candles_]
            existing = {r.open_time: r for r in s.scalars(select(m.MarketCandleRow).where(
                m.MarketCandleRow.symbol == symbol, m.MarketCandleRow.timeframe == timeframe,
                m.MarketCandleRow.source == source, m.MarketCandleRow.open_time.in_(times)))}
            for c in candles_:
                row = existing.get(c["time"])
                if row is None:
                    row = m.MarketCandleRow(symbol=symbol, timeframe=timeframe, open_time=c["time"], source=source)
                    s.add(row)
                row.open, row.high, row.low, row.close = c["open"], c["high"], c["low"], c["close"]
                row.tick_volume = c.get("tick_volume", c.get("volume", 0)) or 0
                row.spread_points = c.get("spread_points", 0) or 0
            return len(candles_)
        return self.db.run(op)

    def range(self, symbol: str, timeframe: str, start: datetime, end: datetime, source: str) -> list[dict]:
        R = m.MarketCandleRow
        return self.db.run(lambda s: [
            {"time": r.open_time, "open": r.open, "high": r.high, "low": r.low, "close": r.close,
             "tick_volume": r.tick_volume, "spread_points": r.spread_points, "source": r.source}
            for r in s.scalars(select(R).where(R.symbol == symbol, R.timeframe == timeframe, R.source == source,
                                               R.open_time >= start, R.open_time <= end).order_by(R.open_time))])


class TableRepository:
    """Generic CRUD on dicts, for tables whose producers arrive in later phases
    (connection logs, indicators, AI analyses, positions, executions, history, performance metrics)."""

    def __init__(self, db: Database, model):
        self.db = db
        self.model = model
        self._pk = model.__table__.primary_key.columns.values()[0].key
        self._uuid_pk = isinstance(model.__table__.c[self._pk].type, type(m.Id()))

    def create(self, **fields) -> dict:
        def op(s: Session):
            if self._uuid_pk and not fields.get(self._pk):
                fields[self._pk] = new_id()
            row = self.model(**fields)
            s.add(row)
            s.flush()
            return _row_dict(row)
        return self.db.run(op)

    def get(self, pk) -> dict | None:
        return self.db.run(lambda s: (lambda r: _row_dict(r) if r else None)(s.get(self.model, pk)))

    def update(self, pk, **fields) -> dict:
        def op(s: Session):
            row = s.get(self.model, pk)
            if row is None:
                raise NotFoundError("Record not found")
            for k, v in fields.items():
                setattr(row, k, v)
            s.flush()
            return _row_dict(row)
        return self.db.run(op)

    def delete(self, pk) -> bool:
        col = getattr(self.model, self._pk)
        return self.db.run(lambda s: s.execute(delete(self.model).where(col == pk)).rowcount > 0)

    def list(self, *, order_by: str | None = None, descending: bool = True, limit: int = 100, offset: int = 0, **filters) -> list[dict]:
        def op(s: Session):
            stmt = select(self.model)
            for k, v in filters.items():
                stmt = stmt.where(getattr(self.model, k) == v)
            if order_by:
                col = getattr(self.model, order_by)
                stmt = stmt.order_by(col.desc() if descending else col)
            return [_row_dict(r) for r in s.scalars(stmt.limit(limit).offset(offset))]
        return self.db.run(op)

    def count(self, **filters) -> int:
        def op(s: Session):
            stmt = select(func.count()).select_from(self.model)
            for k, v in filters.items():
                stmt = stmt.where(getattr(self.model, k) == v)
            return s.scalar(stmt)
        return self.db.run(op)


class MT5AccountRepository(TableRepository):
    """Raw rows include the ciphertext; only MT5AccountService decides what leaves the backend."""

    def __init__(self, db: Database):
        super().__init__(db, m.MT5AccountRow)
