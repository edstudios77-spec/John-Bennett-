"""Market data, account data and performance analytics on top of the active data provider."""

from collections import defaultdict
from datetime import datetime, timedelta

from backend.core.errors import NotFoundError, ValidationFailedError
from backend.core.timeutil import utcnow
from backend.engine.market_data.base import MarketDataProvider
from backend.schemas.account import ClosedTrade, PendingOrderList, PositionList
from backend.schemas.market import TIMEFRAME_SECONDS, CandleSeries, QuoteList, SymbolList, SymbolSpec
from backend.schemas.misc import EquityPoint, GroupStats, MonthlyPnl, PerformanceReport

MAX_CANDLES = 5000
MAX_QUOTES = 50


class MarketService:
    def __init__(self, provider: MarketDataProvider):
        self.provider = provider

    def _meta(self) -> dict:
        return {"source": self.provider.source, "is_live": self.provider.is_live, "as_of": utcnow()}

    @staticmethod
    def normalise(symbol: str) -> str:
        return symbol.strip().upper()

    def symbol(self, symbol: str) -> SymbolSpec:
        spec = self.provider.get_symbol(self.normalise(symbol))
        if spec is None:
            raise NotFoundError(f"Unknown symbol: {symbol}")
        return spec

    def symbols(self) -> SymbolList:
        return SymbolList(items=self.provider.list_symbols(), **self._meta())

    def quotes(self, symbols: list[str]) -> QuoteList:
        names = list(dict.fromkeys(self.normalise(s) for s in symbols if s.strip()))
        if not names:
            names = [s.symbol for s in self.provider.list_symbols()]
        if len(names) > MAX_QUOTES:
            raise ValidationFailedError(f"At most {MAX_QUOTES} symbols per request")
        for n in names:
            self.symbol(n)
        return QuoteList(items=[self.provider.get_quote(n) for n in names], **self._meta())

    def candles(self, symbol: str, timeframe: str, count: int, end: datetime | None) -> CandleSeries:
        spec = self.symbol(symbol)
        if not 1 <= count <= MAX_CANDLES:
            raise ValidationFailedError(f"count must be between 1 and {MAX_CANDLES}")
        candles = self.provider.get_candles(spec.symbol, timeframe, count, end)
        last_closed = True
        if candles:
            closes_at = candles[-1].time + timedelta(seconds=TIMEFRAME_SECONDS[timeframe])
            last_closed = closes_at <= utcnow()
        return CandleSeries(symbol=spec.symbol, timeframe=timeframe, candles=candles, last_candle_closed=last_closed, **self._meta())


class AccountService:
    def __init__(self, provider: MarketDataProvider):
        self.provider = provider

    def _meta(self) -> dict:
        return {"source": self.provider.source, "is_live": self.provider.is_live, "as_of": utcnow()}

    def account(self):
        return self.provider.account_info()

    def positions(self) -> PositionList:
        items = self.provider.positions()
        return PositionList(items=items, total_profit=round(sum(p.profit + p.swap for p in items), 2), **self._meta())

    def pending_orders(self) -> PendingOrderList:
        return PendingOrderList(items=self.provider.pending_orders(), **self._meta())

    def history(self, *, symbol=None, side=None, result=None, strategy=None, date_from=None, date_to=None) -> list[ClosedTrade]:
        def keep(t: ClosedTrade) -> bool:
            return ((symbol is None or t.symbol == symbol.upper())
                    and (side is None or t.side == side)
                    and (result is None or (t.net > 0) == (result == "win"))
                    and (strategy is None or t.strategy == strategy)
                    and (date_from is None or t.close_time >= date_from)
                    and (date_to is None or t.close_time <= date_to))
        return [t for t in self.provider.trade_history() if keep(t)]


class AnalyticsService:
    def __init__(self, provider: MarketDataProvider, initial_balance: float = 10000.0):
        self.provider = provider
        self.initial_balance = initial_balance

    def performance(self, days: int | None) -> PerformanceReport:
        trades = self.provider.trade_history()
        if days is not None:
            cutoff = utcnow() - timedelta(days=days)
            trades = [t for t in trades if t.close_time >= cutoff]
        report = compute_performance(trades, self.initial_balance)
        return PerformanceReport(period_days=days, source=self.provider.source, is_live=self.provider.is_live,
                                 as_of=utcnow(), **report)


def _group(trades: list[ClosedTrade], key) -> list[GroupStats]:
    groups: dict[str, list[ClosedTrade]] = defaultdict(list)
    for t in trades:
        groups[key(t) or "Manual"].append(t)
    out = [GroupStats(key=k, trades=len(v), win_rate=round(sum(t.net > 0 for t in v) / len(v) * 100, 2),
                      net=round(sum(t.net for t in v), 2)) for k, v in groups.items()]
    return sorted(out, key=lambda g: g.net, reverse=True)


def compute_performance(trades: list[ClosedTrade], initial_balance: float) -> dict:
    """Pure statistics over closed trades (also used by the backtester in Phase 11)."""
    ordered = sorted(trades, key=lambda t: t.close_time)
    wins = [t for t in ordered if t.net > 0]
    losses = [t for t in ordered if t.net <= 0]
    gross_profit = sum(t.net for t in wins)
    gross_loss = sum(t.net for t in losses)
    equity = peak = initial_balance
    max_dd = max_dd_pct = 0.0
    curve = []
    if ordered:
        curve.append(EquityPoint(time=ordered[0].open_time, value=round(equity, 2)))
    for t in ordered:
        equity += t.net
        peak = max(peak, equity)
        if peak - equity > max_dd:
            max_dd, max_dd_pct = peak - equity, (peak - equity) / peak * 100
        curve.append(EquityPoint(time=t.close_time, value=round(equity, 2)))
    monthly: dict[str, float] = defaultdict(float)
    for t in ordered:
        monthly[t.close_time.strftime("%Y-%m")] += t.net
    r_values = [t.r_multiple for t in ordered if t.r_multiple is not None]
    n = len(ordered)
    return dict(
        total_trades=n, winning_trades=len(wins), losing_trades=len(losses),
        win_rate=round(len(wins) / n * 100, 2) if n else 0.0,
        gross_profit=round(gross_profit, 2), gross_loss=round(gross_loss, 2), net_profit=round(gross_profit + gross_loss, 2),
        profit_factor=round(gross_profit / abs(gross_loss), 3) if gross_loss else None,
        avg_win=round(gross_profit / len(wins), 2) if wins else 0.0,
        avg_loss=round(gross_loss / len(losses), 2) if losses else 0.0,
        avg_r_multiple=round(sum(r_values) / len(r_values), 3) if r_values else None,
        max_drawdown=round(max_dd, 2), max_drawdown_percent=round(max_dd_pct, 3),
        avg_duration_seconds=round(sum((t.close_time - t.open_time).total_seconds() for t in ordered) / n, 1) if n else 0.0,
        equity_curve=curve,
        monthly=[MonthlyPnl(month=m, net=round(v, 2)) for m, v in sorted(monthly.items())],
        by_symbol=_group(ordered, lambda t: t.symbol),
        by_strategy=_group(ordered, lambda t: t.strategy),
    )
