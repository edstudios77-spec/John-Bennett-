"""Domain records. Repositories store and return these; API schemas are separate.

Phase 4 maps these to SQLAlchemy tables with the same fields.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from backend.core.timeutil import utcnow


def new_id() -> str:
    return str(uuid.uuid4())


class Role(str, Enum):
    ADMIN = "admin"  # manage users and system settings
    TRADER = "trader"  # manage own strategies, risk and trading controls
    VIEWER = "viewer"  # read-only


@dataclass
class User:
    email: str
    password_hash: str
    display_name: str
    role: Role = Role.TRADER
    is_active: bool = True
    id: str = field(default_factory=new_id)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    last_login_at: datetime | None = None


@dataclass
class RefreshSession:
    """One refresh token. Only its SHA-256 hash is stored."""

    user_id: str
    token_hash: str
    family_id: str  # all rotations of one login share a family; reuse revokes the family
    expires_at: datetime
    user_agent: str = ""
    ip: str = ""
    id: str = field(default_factory=new_id)
    created_at: datetime = field(default_factory=utcnow)
    revoked_at: datetime | None = None
    replaced_by: str | None = None


@dataclass
class Strategy:
    owner_id: str
    name: str
    symbol: str
    timeframe: str
    config: dict[str, Any]
    description: str = ""
    active: bool = False
    id: str = field(default_factory=new_id)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class Signal:
    strategy_id: str
    owner_id: str
    symbol: str
    timeframe: str
    direction: str  # BUY | SELL | HOLD
    candle_time: datetime
    entry_reference: float | None = None
    stop_loss_reference: float | None = None
    take_profit_reference: float | None = None
    reasons: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    source: str = "MOCK"
    id: str = field(default_factory=new_id)
    created_at: datetime = field(default_factory=utcnow)


@dataclass
class OrderRecord:
    owner_id: str
    client_order_id: str
    symbol: str
    side: str
    order_type: str
    volume: float
    status: str
    price: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    broker_ticket: int | None = None
    message: str = ""
    id: str = field(default_factory=new_id)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class Notification:
    user_id: str
    category: str  # trade | signal | risk | system
    severity: str  # info | success | warning | danger
    title: str
    message: str
    read: bool = False
    id: str = field(default_factory=new_id)
    created_at: datetime = field(default_factory=utcnow)


@dataclass
class EmergencyStopState:
    active: bool = False
    engaged_at: datetime | None = None
    engaged_by: str | None = None
    reason: str = ""
    released_at: datetime | None = None
    released_by: str | None = None


@dataclass
class AuditEntry:
    action: str
    actor_id: str | None
    target: str | None = None
    details: dict[str, Any] = field(default_factory=dict)
    ip: str | None = None
    request_id: str | None = None
    outcome: str = "success"  # success | failure | denied
    id: str = field(default_factory=new_id)
    created_at: datetime = field(default_factory=utcnow)
