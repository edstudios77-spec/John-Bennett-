from datetime import datetime
from enum import Enum

from pydantic import Field, model_validator

from backend.schemas.account import Side
from backend.schemas.common import ApiModel


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"


class OrderRequest(ApiModel):
    client_order_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$",
                                 description="Idempotency key chosen by the client. Re-sending the same key never creates a second order.")
    symbol: str = Field(min_length=1, max_length=32)
    side: Side
    order_type: OrderType = OrderType.MARKET
    volume: float = Field(gt=0, le=100)
    price: float | None = Field(None, gt=0, description="Required for LIMIT and STOP orders")
    stop_loss: float | None = Field(None, gt=0)
    take_profit: float | None = Field(None, gt=0)
    strategy_id: str | None = None
    comment: str = Field("", max_length=64)

    @model_validator(mode="after")
    def _check(self):
        if self.order_type != OrderType.MARKET and self.price is None:
            raise ValueError("price is required for LIMIT and STOP orders")
        if self.order_type == OrderType.MARKET and self.price is not None:
            raise ValueError("price must be omitted for MARKET orders")
        if self.stop_loss is not None and self.take_profit is not None:
            if (self.side == Side.BUY and self.stop_loss >= self.take_profit) or \
               (self.side == Side.SELL and self.stop_loss <= self.take_profit):
                raise ValueError("stop_loss and take_profit are the wrong way round for this side")
        ref = self.price
        if ref is not None and self.stop_loss is not None:
            if (self.side == Side.BUY and self.stop_loss >= ref) or (self.side == Side.SELL and self.stop_loss <= ref):
                raise ValueError("stop_loss is on the wrong side of the order price")
        if ref is not None and self.take_profit is not None:
            if (self.side == Side.BUY and self.take_profit <= ref) or (self.side == Side.SELL and self.take_profit >= ref):
                raise ValueError("take_profit is on the wrong side of the order price")
        return self


class OrderOut(ApiModel):
    id: str
    client_order_id: str
    symbol: str
    side: Side
    order_type: str
    volume: float
    price: float | None
    stop_loss: float | None
    take_profit: float | None
    status: str
    broker_ticket: int | None
    message: str
    created_at: datetime
    updated_at: datetime


class ModifyPositionRequest(ApiModel):
    stop_loss: float | None = Field(None, gt=0)
    take_profit: float | None = Field(None, gt=0)


class SignalOut(ApiModel):
    id: str
    strategy_id: str
    symbol: str
    timeframe: str
    direction: str
    candle_time: datetime
    entry_reference: float | None
    stop_loss_reference: float | None
    take_profit_reference: float | None
    reasons: list[str]
    evidence: dict
    source: str
    created_at: datetime
