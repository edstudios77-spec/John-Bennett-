from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query

from backend.api.deps import current_user, get_services
from backend.core.timeutil import utcnow
from backend.schemas.account import ClosedTrade, Side
from backend.schemas.common import ERRORS_AUTH, Sourced
from backend.schemas.misc import PerformanceReport
from backend.services.container import Services

router = APIRouter(tags=["history and analytics"], dependencies=[Depends(current_user)])


class TradeHistoryPage(Sourced):
    items: list[ClosedTrade]
    total: int
    limit: int
    offset: int
    net_total: float


@router.get("/trades/history", response_model=TradeHistoryPage, summary="Closed trades, newest first", responses=ERRORS_AUTH)
def history(symbol: str | None = Query(None, max_length=32), side: Side | None = None,
            result: Literal["win", "loss"] | None = None, strategy: str | None = Query(None, max_length=60),
            date_from: datetime | None = None, date_to: datetime | None = None,
            limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
            services: Services = Depends(get_services)):
    trades = services.account.history(symbol=symbol, side=side, result=result, strategy=strategy, date_from=date_from, date_to=date_to)
    p = services.provider
    return TradeHistoryPage(items=trades[offset: offset + limit], total=len(trades), limit=limit, offset=offset,
                            net_total=round(sum(t.net for t in trades), 2), source=p.source, is_live=p.is_live, as_of=utcnow())


@router.get("/analytics/performance", response_model=PerformanceReport, summary="Performance statistics", responses=ERRORS_AUTH)
def performance(days: int | None = Query(None, ge=1, le=3650, description="Only trades closed in the last N days"),
                services: Services = Depends(get_services)):
    return services.analytics.performance(days)
