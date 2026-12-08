"""Development seed data: `python -m backend.db.seed`.

Creates three users (admin, trader, viewer), a risk profile, an example strategy with two parameter
versions, a welcome notification and the default system settings. Safe to run repeatedly:
existing users are left alone.

Passwords come from SEED_PASSWORD, or a random one is generated and printed once.
Refuses to run outside APP_ENV=development.
"""

import argparse
import os
import secrets
import sys

from backend.auth.passwords import hash_password, password_problems
from backend.core.config import Settings, get_settings
from backend.domain.models import Notification, Role, Strategy, User
from backend.repositories import sql as repos
from backend.schemas.risk import RiskProfile
from backend.services.container import build_services

USERS = [
    ("admin@example.com", "Dev Admin", Role.ADMIN),
    ("trader@example.com", "Dev Trader", Role.TRADER),
    ("viewer@example.com", "Dev Viewer", Role.VIEWER),
]

EXAMPLE_STRATEGY = {
    "indicators": {"ema_fast": 20, "ema_slow": 50, "rsi_period": 14, "rsi_buy_above": 50, "rsi_sell_below": 50, "atr_period": 14},
    "entry_rules": [
        {"side": "BUY", "left": "EMA_FAST", "op": "crosses_above", "right": "EMA_SLOW", "value": None},
        {"side": "SELL", "left": "EMA_FAST", "op": "crosses_below", "right": "EMA_SLOW", "value": None},
    ],
    "exit_rules": [],
    "stop_loss": {"mode": "atr", "value": 1.5},
    "take_profit": {"mode": "rr", "value": 2.0},
    "sessions": ["london", "newyork"],
    "max_open_trades": 1,
    "max_trades_per_day": 3,
    "candle_close_confirmation": True,
}


def generate_password() -> str:
    while True:
        candidate = "Dev-" + secrets.token_urlsafe(12) + "-9"
        if not password_problems(candidate):
            return candidate


def seed(settings: Settings, password: str | None = None, out=sys.stdout) -> dict:
    if not settings.is_development:
        raise SystemExit("Refusing to seed: APP_ENV is not development.")
    password = password or os.environ.get("SEED_PASSWORD") or generate_password()
    problems = password_problems(password)
    if problems:
        raise SystemExit("SEED_PASSWORD is too weak: " + " ".join(problems))

    services = build_services(settings)
    db = services.db
    users_repo = repos.UserRepository(db)
    created, ids = [], {}
    with db.unit_of_work():  # all or nothing
        for email, name, role in USERS:
            existing = users_repo.get_by_email(email)
            if existing:
                ids[role] = existing.id
                continue
            user = users_repo.add(User(email=email, password_hash=hash_password(password), display_name=name, role=role))
            ids[role] = user.id
            created.append(email)

        trader = ids[Role.TRADER]
        risk = repos.RiskProfileRepository(db)
        if risk.get(trader) is None:
            risk.put(trader, RiskProfile(risk_per_trade_percent=0.5).model_dump(mode="json"))

        strategies = repos.StrategyRepository(db)
        if not strategies.name_taken(trader, "EMA trend (example)"):
            s = strategies.add(Strategy(owner_id=trader, name="EMA trend (example)", symbol="EURUSD", timeframe="H1",
                                        description="Seed data: EMA 20/50 crossover on candle close", config=EXAMPLE_STRATEGY))
            s.config = {**EXAMPLE_STRATEGY, "take_profit": {"mode": "rr", "value": 2.5}}
            strategies.update(s)  # second version, to show parameter history

        notes = repos.NotificationRepository(db)
        if created:
            notes.add_many([Notification(user_id=uid, category="system", severity="info", title="Welcome",
                                         message="Development seed data. Market data in this environment is MOCK.")
                            for uid in ids.values()])

        system = repos.SystemSettingsRepository(db)
        if system.get("__system__") is None:
            system.put("__system__", {"allow_registration": settings.allow_registration, "maintenance_message": ""})
    db.dispose()

    print(f"Seeded database ({db.dialect}).", file=out)
    if created:
        print("Created users: " + ", ".join(created), file=out)
        if not os.environ.get("SEED_PASSWORD") and password:
            print(f"Password for the new users (shown once): {password}", file=out)
    else:
        print("Users already existed; nothing new was created for them.", file=out)
    return {"created": created, "ids": {r.value: i for r, i in ids.items()}}


def main() -> None:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    seed(get_settings())


if __name__ == "__main__":
    main()
