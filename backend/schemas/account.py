from datetime import datetime
from enum import Enum

from pydantic import Field

from backend.schemas.common import ApiModel, Sourced


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class AccountInfo(Sourced):
    login: str
    server: str
    name: str
    account_type: str = Field(description="DEMO or LIVE")
    currency: str
    leverage: int
    balance: float
    equity: float
    margin: float
    free_margin: float
    margin_level: float | None
    floating_pnl: float


class Position(ApiModel):
    ticket: int
    symbol: str
    side: Side
    volume: float
    open_price: float
    current_price: float
    stop_loss: float | None
    take_profit: float | None
    swap: float
    profit: float
    margin: float
    open_time: datetime
    strategy: str | None = None
    digits: int


class PositionList(Sourced):
    items: list[Position]
    total_profit: float


class PendingOrder(ApiModel):
    ticket: int
    symbol: str
    order_type: str
    volume: float
    price: float
    current_price: float
    stop_loss: float | None
    take_profit: float | None
    placed_time: datetime
    expiry: datetime | None
    strategy: str | None = None
    digits: int


class PendingOrderList(Sourced):
    items: list[PendingOrder]


class ClosedTrade(ApiModel):
    ticket: int
    symbol: str
    side: Side
    volume: float
    open_price: float
    close_price: float
    open_time: datetime
    close_time: datetime
    profit: float
    commission: float
    swap: float
    net: float
    r_multiple: float | None
    exit_reason: str
    strategy: str | None
    digits: int
