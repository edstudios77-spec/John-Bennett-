from datetime import datetime

from fastapi import APIRouter, Depends, Query

from backend.api.deps import current_user, get_services
from backend.schemas.account import AccountInfo, PendingOrderList, PositionList
from backend.schemas.common import ERRORS_AUTH, ERRORS_NOT_FOUND, ERRORS_VALIDATION
from backend.schemas.market import CandleSeries, QuoteList, SymbolList, SymbolSpec, Timeframe
from backend.services.container import Services

router = APIRouter(tags=["market data"], dependencies=[Depends(current_user)])
account_router = APIRouter(prefix="/account", tags=["account"], dependencies=[Depends(current_user)])


@router.get("/market/symbols", response_model=SymbolList, summary="Tradable symbols and their specifications", responses=ERRORS_AUTH)
def symbols(services: Services = Depends(get_services)):
    return services.market.symbols()


@router.get("/market/symbols/{symbol}", response_model=SymbolSpec, summary="One symbol's specification",
            responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def symbol(symbol: str, services: Services = Depends(get_services)):
    return services.market.symbol(symbol)


@router.get("/market/quotes", response_model=QuoteList, summary="Current bid/ask quotes",
            responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND, **ERRORS_VALIDATION})
def quotes(symbols: str = Query("", description="Comma-separated symbols; empty for all", max_length=1000),
           services: Services = Depends(get_services)):
    return services.market.quotes(symbols.split(","))


@router.get("/market/candles", response_model=CandleSeries, summary="Historical OHLC candles (UTC)",
            responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND, **ERRORS_VALIDATION})
def candles(symbol: str = Query(..., min_length=1, max_length=32), timeframe: Timeframe = Timeframe.H1,
            count: int = Query(300, ge=1, le=5000), end: datetime | None = Query(None, description="Latest candle time (UTC); default now"),
            services: Services = Depends(get_services)):
    return services.market.candles(symbol, Timeframe(timeframe).value, count, end)


@account_router.get("", response_model=AccountInfo, summary="Account balance, equity and margin", responses=ERRORS_AUTH)
def account(services: Services = Depends(get_services)):
    return services.account.account()


@account_router.get("/positions", response_model=PositionList, summary="Open positions", responses=ERRORS_AUTH)
def positions(services: Services = Depends(get_services)):
    return services.account.positions()


@account_router.get("/orders", response_model=PendingOrderList, summary="Pending orders at the broker", responses=ERRORS_AUTH)
def pending(services: Services = Depends(get_services)):
    return services.account.pending_orders()
