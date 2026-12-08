"""Strategy configuration contract. Mirrors frontend/js/core/strategy-model.js."""

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import Field, field_validator, model_validator

from backend.schemas.common import ApiModel
from backend.schemas.market import Timeframe


class Operand(str, Enum):
    CLOSE = "CLOSE"
    EMA_FAST = "EMA_FAST"
    EMA_SLOW = "EMA_SLOW"
    EMA_200 = "EMA_200"
    RSI = "RSI"
    MACD = "MACD"
    MACD_SIGNAL = "MACD_SIGNAL"
    MACD_HIST = "MACD_HIST"
    BB_UPPER = "BB_UPPER"
    BB_MIDDLE = "BB_MIDDLE"
    BB_LOWER = "BB_LOWER"
    ATR = "ATR"
    VALUE = "VALUE"


class Operator(str, Enum):
    GT = ">"
    LT = "<"
    CROSSES_ABOVE = "crosses_above"
    CROSSES_BELOW = "crosses_below"
    CROSSES_AGAINST = "crosses_against"


class Session(str, Enum):
    ASIA = "asia"
    LONDON = "london"
    NEWYORK = "newyork"


class Indicators(ApiModel):
    ema_fast: int = Field(20, ge=2, le=500)
    ema_slow: int = Field(50, ge=2, le=500)
    rsi_period: int = Field(14, ge=2, le=100)
    rsi_buy_above: float = Field(50, ge=0, le=100)
    rsi_sell_below: float = Field(50, ge=0, le=100)
    atr_period: int = Field(14, ge=2, le=100)

    @model_validator(mode="after")
    def _fast_before_slow(self):
        if self.ema_fast >= self.ema_slow:
            raise ValueError("ema_slow must be longer than ema_fast")
        return self


class Rule(ApiModel):
    side: Literal["BUY", "SELL", "ANY"]
    left: Operand
    op: Operator
    right: Operand
    value: float | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.left == Operand.VALUE:
            raise ValueError("The left operand cannot be a fixed value")
        if self.right == Operand.VALUE and self.value is None:
            raise ValueError("A rule compared with VALUE needs a numeric value")
        if self.right != Operand.VALUE:
            self.value = None
        if self.left == self.right:
            raise ValueError("A rule cannot compare an operand with itself")
        return self


class StopLoss(ApiModel):
    mode: Literal["pips", "atr", "swing"]
    value: float = Field(gt=0, le=10000)


class TakeProfit(ApiModel):
    mode: Literal["pips", "atr", "rr"]
    value: float = Field(gt=0, le=10000)


class StrategyConfig(ApiModel):
    indicators: Indicators = Field(default_factory=Indicators)
    entry_rules: list[Rule] = Field(min_length=1, max_length=20)
    exit_rules: list[Rule] = Field(default_factory=list, max_length=20)
    stop_loss: StopLoss
    take_profit: TakeProfit
    sessions: list[Session] = Field(min_length=1)
    max_open_trades: int = Field(1, ge=1, le=20)
    max_trades_per_day: int = Field(3, ge=1, le=100)
    candle_close_confirmation: bool = True

    @field_validator("entry_rules")
    @classmethod
    def _entry_sides(cls, rules: list[Rule]) -> list[Rule]:
        if any(r.side == "ANY" for r in rules):
            raise ValueError("Entry rules must be BUY or SELL")
        return rules

    @field_validator("sessions")
    @classmethod
    def _dedupe(cls, v: list[Session]) -> list[Session]:
        return list(dict.fromkeys(v))


def _clean_name(v: str) -> str:
    v = " ".join(v.split())
    if not v:
        raise ValueError("Name is required")
    return v


class StrategyCreate(ApiModel):
    name: str = Field(min_length=1, max_length=60)
    description: str = Field("", max_length=200)
    symbol: str = Field(min_length=1, max_length=32)
    timeframe: Timeframe
    config: StrategyConfig
    active: bool = False

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return _clean_name(v)


class StrategyUpdate(ApiModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    description: str | None = Field(None, max_length=200)
    symbol: str | None = Field(None, min_length=1, max_length=32)
    timeframe: Timeframe | None = None
    config: StrategyConfig | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        return None if v is None else _clean_name(v)


class StrategyOut(ApiModel):
    id: str
    name: str
    description: str
    symbol: str
    timeframe: Timeframe
    active: bool
    config: StrategyConfig
    created_at: datetime
    updated_at: datetime


class StrategyActivation(ApiModel):
    active: bool


class StrategyVersionOut(ApiModel):
    version: int
    parameters: StrategyConfig
    created_by: str | None
    created_at: datetime
