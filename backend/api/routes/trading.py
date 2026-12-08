"""Signals and orders. Order execution is refused until Phase 10."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request

from backend.api.deps import client_ip, current_user, get_services, require_trader
from backend.domain.models import User
from backend.schemas.common import ERRORS_AUTH, ERRORS_NOT_FOUND, ERRORS_VALIDATION, ErrorResponse, Page
from backend.schemas.trading import ModifyPositionRequest, OrderOut, OrderRequest, SignalOut
from backend.services.container import Services

router = APIRouter(tags=["signals and orders"])
REFUSED = {403: {"model": ErrorResponse, "description": "TRADING_DISABLED or EMERGENCY_STOP_ACTIVE: no order was sent"}}


@router.get("/signals", response_model=Page[SignalOut], summary="Your strategies' signals, newest first", responses=ERRORS_AUTH)
def list_signals(symbol: str | None = Query(None, max_length=32), strategy_id: str | None = None,
                 direction: Literal["BUY", "SELL", "HOLD"] | None = None, since: datetime | None = None,
                 limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                 user: User = Depends(current_user), services: Services = Depends(get_services)):
    items, total = services.signals.list(user, symbol=symbol, strategy_id=strategy_id, direction=direction,
                                         since=since, limit=limit, offset=offset)
    return Page(items=[SignalOut.model_validate(s) for s in items], total=total, limit=limit, offset=offset)


@router.get("/signals/{signal_id}", response_model=SignalOut, summary="Get a signal", responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def get_signal(signal_id: str, user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.signals.get(user, signal_id)


@router.get("/orders", response_model=Page[OrderOut], summary="Orders placed through the platform", responses=ERRORS_AUTH)
def list_orders(status: str | None = Query(None, max_length=32), limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                user: User = Depends(current_user), services: Services = Depends(get_services)):
    items, total = services.orders.list(user, status=status, limit=limit, offset=offset)
    return Page(items=[OrderOut.model_validate(o) for o in items], total=total, limit=limit, offset=offset)


@router.get("/orders/{order_id}", response_model=OrderOut, summary="Get an order", responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def get_order(order_id: str, user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.orders.get(user, order_id)


@router.post("/orders", response_model=OrderOut, status_code=201,
             summary="Submit an order (refused until Phase 10)",
             responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND, **ERRORS_VALIDATION, **REFUSED})
def submit_order(body: OrderRequest, request: Request, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    return services.orders.submit(user, body, ip=client_ip(request))


@router.post("/positions/{ticket}/close", summary="Close a position (refused until Phase 10)", responses={**ERRORS_AUTH, **REFUSED})
def close_position(ticket: int, request: Request, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    services.orders.close_position(user, ticket, ip=client_ip(request))


@router.patch("/positions/{ticket}", summary="Modify stop-loss / take-profit (refused until Phase 10)",
              responses={**ERRORS_AUTH, **ERRORS_VALIDATION, **REFUSED})
def modify_position(ticket: int, body: ModifyPositionRequest, request: Request, user: User = Depends(require_trader),
                    services: Services = Depends(get_services)):
    services.orders.modify_position(user, ticket, body, ip=client_ip(request))


@router.delete("/orders/pending/{ticket}", summary="Cancel a pending order (refused until Phase 10)", responses={**ERRORS_AUTH, **REFUSED})
def cancel_pending(ticket: int, request: Request, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    services.orders.cancel_order(user, ticket, ip=client_ip(request))
