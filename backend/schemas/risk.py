from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from backend.schemas.common import ApiModel
from backend.schemas.strategy import Session


class RiskProfile(ApiModel):
    name: str = Field("Conservative", min_length=1, max_length=40)
    sizing_mode: Literal["percent", "fixed"] = "percent"
    risk_per_trade_percent: float = Field(1.0, ge=0.01, le=10)
    fixed_lots: float = Field(0.1, ge=0.01, le=100)
    max_open_trades: int = Field(5, ge=1, le=50)
    max_daily_loss_percent: float = Field(3.0, ge=0.1, le=50)
    max_drawdown_percent: float = Field(10.0, ge=1, le=90)
    max_exposure_per_symbol_percent: float = Field(20.0, ge=1, le=100, description="Margin used on one symbol / equity")
    max_aggregate_exposure_percent: float = Field(50.0, ge=1, le=100, description="Total margin used / equity")
    max_spread_points: int = Field(30, ge=0, le=10000)
    max_slippage_points: int = Field(10, ge=0, le=10000)
    min_margin_level_percent: float = Field(300, ge=100, le=10000)
    require_stop_loss: bool = True
    min_reward_risk: float = Field(1.5, ge=0, le=20)
    sessions: list[Session] = Field(default_factory=lambda: [Session.LONDON, Session.NEWYORK], min_length=1)
    manual_approval_above_risk_percent: float = Field(2.0, ge=0.01, le=20)

    @model_validator(mode="after")
    def _relationships(self):
        if self.max_exposure_per_symbol_percent > self.max_aggregate_exposure_percent:
            raise ValueError("max_exposure_per_symbol_percent cannot exceed max_aggregate_exposure_percent")
        if self.manual_approval_above_risk_percent < self.risk_per_trade_percent:
            raise ValueError("manual_approval_above_risk_percent must be at or above risk_per_trade_percent")
        return self


class PositionSizeRequest(ApiModel):
    symbol: str = Field(min_length=1, max_length=32)
    risk_percent: float = Field(gt=0, le=10)
    stop_loss_points: float = Field(gt=0, le=1_000_000, description="Stop distance in points (tick sizes)")
    equity: float | None = Field(None, gt=0, description="Defaults to the account equity")


class PositionSizeResult(ApiModel):
    symbol: str
    lots: float
    raw_lots: float
    risk_amount: float
    actual_risk: float
    actual_risk_percent: float
    loss_per_lot: float
    equity_used: float
    tick_size: float
    tick_value: float
    volume_min: float
    volume_max: float
    volume_step: float
    warnings: list[str]


class EmergencyStopOut(ApiModel):
    active: bool
    engaged_at: datetime | None
    engaged_by: str | None
    reason: str
    released_at: datetime | None
    released_by: str | None


class EmergencyEngageRequest(ApiModel):
    reason: str = Field("", max_length=200)


class EmergencyReleaseRequest(ApiModel):
    acknowledge: bool = Field(description="Must be true: confirms open positions and limits were reviewed.")

    @model_validator(mode="after")
    def _must_ack(self):
        if not self.acknowledge:
            raise ValueError("Releasing the emergency stop requires acknowledge=true")
        return self
