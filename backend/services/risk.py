"""Risk profiles, position sizing and the emergency stop.

The full pre-trade risk manager (APPROVED / REJECTED / REQUIRES_MANUAL_APPROVAL)
arrives in Phase 9. The emergency stop already blocks the order endpoints.
"""

import math

from backend.core.errors import ConflictError
from backend.core.timeutil import utcnow
from backend.domain.models import EmergencyStopState, User
from backend.repositories.memory import EmergencyStopRepository, KeyValueRepository
from backend.schemas.risk import EmergencyStopOut, PositionSizeRequest, PositionSizeResult, RiskProfile
from backend.services.audit import AuditService
from backend.services.market import AccountService, MarketService


def calculate_position_size(*, equity: float, risk_percent: float, stop_points: float, tick_size: float,
                            tick_value: float, volume_min: float, volume_max: float, volume_step: float) -> dict:
    """Lots so that hitting the stop loses at most risk_percent of equity. Rounds DOWN to the volume step."""
    risk_amount = equity * risk_percent / 100
    # stop_points are in points (= tick sizes for the instruments supported here)
    loss_per_lot = stop_points * tick_value
    raw = risk_amount / loss_per_lot
    steps = math.floor(raw / volume_step + 1e-9)
    lots = round(steps * volume_step, 8)
    warnings = []
    if lots < volume_min:
        warnings.append(f"Calculated size {raw:.4f} is below the minimum volume {volume_min}; the trade should be skipped.")
        lots = 0.0
    elif lots > volume_max:
        warnings.append(f"Size capped at the maximum volume {volume_max}.")
        lots = volume_max
    actual = lots * loss_per_lot
    return dict(lots=lots, raw_lots=round(raw, 6), risk_amount=round(risk_amount, 2), actual_risk=round(actual, 2),
                actual_risk_percent=round(actual / equity * 100, 4), loss_per_lot=round(loss_per_lot, 4), warnings=warnings)


class RiskService:
    def __init__(self, profiles: KeyValueRepository, emergency: EmergencyStopRepository, market: MarketService,
                 account: AccountService, audit: AuditService, events, notifications, users):
        self.profiles = profiles
        self.emergency = emergency
        self.market = market
        self.account = account
        self.audit = audit
        self.events = events
        self.notifications = notifications
        self.users = users

    # ---------- profile ----------

    def get_profile(self, user: User) -> RiskProfile:
        stored = self.profiles.get(user.id)
        return RiskProfile.model_validate(stored) if stored else RiskProfile()

    def save_profile(self, user: User, profile: RiskProfile) -> RiskProfile:
        before = self.get_profile(user).model_dump(mode="json")
        after = profile.model_dump(mode="json")
        self.profiles.put(user.id, after)
        changed = {k: {"from": before[k], "to": after[k]} for k in after if before.get(k) != after[k]}
        self.audit.record("risk.profile_update", actor_id=user.id, target=user.id, changes=changed)
        return profile

    # ---------- sizing ----------

    def position_size(self, req: PositionSizeRequest) -> PositionSizeResult:
        spec = self.market.symbol(req.symbol)
        equity = req.equity if req.equity is not None else self.account.account().equity
        result = calculate_position_size(
            equity=equity, risk_percent=req.risk_percent, stop_points=req.stop_loss_points, tick_size=spec.tick_size,
            tick_value=spec.tick_value, volume_min=spec.volume_min, volume_max=spec.volume_max, volume_step=spec.volume_step,
        )
        return PositionSizeResult(symbol=spec.symbol, equity_used=equity, tick_size=spec.tick_size, tick_value=spec.tick_value,
                                  volume_min=spec.volume_min, volume_max=spec.volume_max, volume_step=spec.volume_step, **result)

    # ---------- emergency stop ----------

    def emergency_state(self) -> EmergencyStopState:
        return self.emergency.get()

    def _announce(self, state: EmergencyStopState, title: str, severity: str, message: str) -> None:
        self.events.publish("system", {"event": "emergency_stop", "state": EmergencyStopOut.model_validate(state).model_dump(mode="json")})
        active_ids = [u.id for u in self.users.find(lambda u: u.is_active)]
        self.notifications.broadcast(active_ids, category="risk", severity=severity, title=title, message=message)

    def engage(self, user: User, reason: str, ip: str | None = None) -> EmergencyStopState:
        state = self.emergency.get()
        if state.active:
            raise ConflictError("Emergency stop is already engaged")
        state = EmergencyStopState(active=True, engaged_at=utcnow(), engaged_by=user.id, reason=reason.strip())
        self.emergency.save(state)
        self.audit.record("risk.emergency_stop.engage", actor_id=user.id, target="system", ip=ip, reason=state.reason)
        self._announce(state, "Emergency stop engaged", "danger",
                       f"{user.display_name} engaged the emergency stop. New automated orders are blocked." +
                       (f" Reason: {state.reason}" if state.reason else ""))
        return state

    def release(self, user: User, ip: str | None = None) -> EmergencyStopState:
        state = self.emergency.get()
        if not state.active:
            raise ConflictError("Emergency stop is not engaged")
        state.active = False
        state.released_at = utcnow()
        state.released_by = user.id
        self.emergency.save(state)
        self.audit.record("risk.emergency_stop.release", actor_id=user.id, target="system", ip=ip)
        # Automated trading does NOT resume by itself; the bot must be started explicitly (Phase 10).
        self._announce(state, "Emergency stop released", "warning",
                       f"{user.display_name} released the emergency stop. Automated trading stays stopped until started explicitly.")
        return state
