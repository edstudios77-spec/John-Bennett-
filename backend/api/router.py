"""Aggregates all API routers under the configured prefix."""

from fastapi import APIRouter

from backend.api.routes import (
    auth, health, history, market, mt5_accounts, notifications, risk, strategies, system, trading, users, ws,
)

api_router = APIRouter()
for module in (health, auth, users, system, mt5_accounts, market, history, strategies, trading, risk, notifications, ws):
    api_router.include_router(module.router)
api_router.include_router(market.account_router)
