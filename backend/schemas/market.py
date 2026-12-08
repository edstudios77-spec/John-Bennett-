from datetime import datetime
from enum import Enum

from pydantic import Field

from backend.schemas.common import ApiModel, Sourced


class Timeframe(str, Enum):
    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    M30 = "M30"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"


TIMEFRAME_SECONDS = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}


class SymbolSpec(ApiModel):
    symbol: str
    description: str
    digits: int
    tick_size: float = Field(description="Minimum price increment")
    tick_value: float = Field(description="Value of one tick for 1.0 lot, in account currency")
    contract_size: float
    volume_min: float
    volume_max: float
    volume_step: float
    currency_base: str
    currency_profit: str
    trade_allowed: bool


class SymbolList(Sourced):
    items: list[SymbolSpec]


class Quote(ApiModel):
    symbol: str
    bid: float
    ask: float
    spread_points: int
    digits: int
    time: datetime
    change_percent: float = Field(description="Change versus the previous daily close")


class QuoteList(Sourced):
    items: list[Quote]


class Candle(ApiModel):
    time: datetime = Field(description="Candle open time (UTC)")
    open: float
    high: float
    low: float
    close: float
    tick_volume: int


class CandleSeries(Sourced):
    symbol: str
    timeframe: Timeframe
    candles: list[Candle]
    last_candle_closed: bool = Field(description="False when the newest candle is still forming")
