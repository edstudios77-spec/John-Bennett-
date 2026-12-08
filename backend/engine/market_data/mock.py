"""MOCK market and account data for development.

NOT MARKET DATA. Prices are a deterministic function of time built from
sine waves of several periods plus hashed noise, so:
  * any candle window is identical no matter how it is requested,
  * the forming candle's close equals the current quote,
  * results are reproducible in tests.
Every response built from this provider is tagged source=MOCK, is_live=false.
The backend refuses to start with DATA_MODE=mock outside development.
"""

import math
import random
import zlib
from datetime import datetime, timedelta, timezone

from backend.core.timeutil import utcnow
from backend.engine.market_data.base import MarketDataProvider
from backend.schemas.account import AccountInfo, ClosedTrade, PendingOrder, Position, Side
from backend.schemas.common import DataSource
from backend.schemas.market import TIMEFRAME_SECONDS, Candle, Quote, SymbolSpec

# Typical contract specifications, for illustration only. Real ones come from MT5 (Phase 5).
_SPECS = {
    # symbol: (description, digits, base price, hourly vol (price units), contract size, tick size, base ccy, profit ccy, spread)
    "EURUSD": ("Euro vs US Dollar", 5, 1.085, 0.0009, 100000, 0.00001, "EUR", "USD", 0.00008),
    "GBPUSD": ("Pound vs US Dollar", 5, 1.27, 0.0011, 100000, 0.00001, "GBP", "USD", 0.00012),
    "USDJPY": ("US Dollar vs Yen", 3, 151.2, 0.11, 100000, 0.001, "USD", "JPY", 0.012),
    "AUDUSD": ("Aussie vs US Dollar", 5, 0.66, 0.0007, 100000, 0.00001, "AUD", "USD", 0.0001),
    "XAUUSD": ("Gold vs US Dollar", 2, 2350.0, 4.2, 100, 0.01, "XAU", "USD", 0.25),
    "BTCUSD": ("Bitcoin vs US Dollar", 2, 68000.0, 420.0, 1, 0.01, "BTC", "USD", 18.0),
}

# (period seconds, relative weight)
_WAVES = [(30 * 86400, 1.0), (9 * 86400, 0.8), (2.5 * 86400, 0.6), (86400 * 0.75, 0.45), (4 * 3600, 0.3), (3600, 0.18), (900, 0.1)]


def _seed(*parts) -> int:
    return zlib.crc32(":".join(str(p) for p in parts).encode())


def _gauss(*parts) -> float:
    return random.Random(_seed(*parts)).gauss(0.0, 1.0)


class MockMarketDataProvider(MarketDataProvider):
    source = DataSource.MOCK
    is_live = False

    INITIAL_DEPOSIT = 10000.0
    LEVERAGE = 100

    def __init__(self, clock=utcnow):
        self.clock = clock
        self._phases = {s: [random.Random(_seed(s, i)).uniform(0, 2 * math.pi) for i in range(len(_WAVES))] for s in _SPECS}

    # ---------- price model ----------

    def _price(self, symbol: str, ts: float) -> float:
        desc, digits, base, vol, *_ = _SPECS[symbol]
        v = vol / base  # relative hourly volatility
        x = sum(w * v * math.sqrt(p / 3600) * 0.35 * math.sin(2 * math.pi * ts / p + ph)
                for (p, w), ph in zip(_WAVES, self._phases[symbol]))
        x += _gauss(symbol, "m", int(ts // 60)) * v * 0.12
        x += _gauss(symbol, "s", int(ts)) * v * 0.015
        return base * math.exp(x)

    def _round(self, symbol: str, value: float) -> float:
        return round(value, _SPECS[symbol][1])

    # ---------- symbols & quotes ----------

    def _require(self, symbol: str) -> tuple:
        if symbol not in _SPECS:
            raise KeyError(symbol)
        return _SPECS[symbol]

    def _spec(self, symbol: str, price: float | None = None) -> SymbolSpec:
        desc, digits, base, vol, contract, tick, ccy_base, ccy_profit, spread = self._require(symbol)
        price = price or base
        tick_value = tick * contract if ccy_profit == "USD" else tick * contract / price
        return SymbolSpec(
            symbol=symbol, description=desc, digits=digits, tick_size=tick, tick_value=round(tick_value, 6),
            contract_size=contract, volume_min=0.01, volume_max=100.0, volume_step=0.01,
            currency_base=ccy_base, currency_profit=ccy_profit, trade_allowed=True,
        )

    def list_symbols(self) -> list[SymbolSpec]:
        return [self._spec(s) for s in _SPECS]

    def get_symbol(self, symbol: str) -> SymbolSpec | None:
        return self._spec(symbol, self._price(symbol, self.clock().timestamp())) if symbol in _SPECS else None

    def get_quote(self, symbol: str) -> Quote:
        desc, digits, base, vol, contract, tick, _, _, spread = self._require(symbol)
        now = self.clock()
        bid = self._round(symbol, self._price(symbol, now.timestamp()))
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        prev_close = self._price(symbol, day_start)
        return Quote(
            symbol=symbol, bid=bid, ask=self._round(symbol, bid + spread), spread_points=round(spread / tick),
            digits=digits, time=now, change_percent=round((bid - prev_close) / prev_close * 100, 3),
        )

    def get_candles(self, symbol: str, timeframe: str, count: int, end: datetime | None = None) -> list[Candle]:
        self._require(symbol)
        tf = TIMEFRAME_SECONDS[timeframe]
        now = self.clock().timestamp()
        end_ts = min(end.timestamp(), now) if end else now
        last_open = int(end_ts // tf) * tf
        candles = []
        samples = 8
        for i in range(count):
            t0 = last_open - (count - 1 - i) * tf
            t1 = min(t0 + tf, now)  # the forming candle ends "now"
            prices = [self._price(symbol, t0 + (t1 - t0) * k / samples) for k in range(samples + 1)]
            o, c = prices[0], prices[-1]
            candles.append(Candle(
                time=datetime.fromtimestamp(t0, timezone.utc),
                open=self._round(symbol, o), close=self._round(symbol, c),
                high=self._round(symbol, max(prices)), low=self._round(symbol, min(prices)),
                tick_volume=200 + int(abs(_gauss(symbol, "v", tf, t0)) * 1500),
            ))
        return candles

    # ---------- money ----------

    def profit(self, symbol: str, side: Side | str, volume: float, open_price: float, price: float) -> float:
        *_, contract, tick, _, ccy_profit, _ = _SPECS[symbol]
        sign = 1 if Side(side) == Side.BUY else -1
        quote_profit = (price - open_price) * sign * volume * contract
        return quote_profit if ccy_profit == "USD" else quote_profit / price

    def margin(self, symbol: str, volume: float, price: float) -> float:
        _, _, _, _, contract, _, ccy_base, _, _ = _SPECS[symbol]
        notional = volume * contract if ccy_base == "USD" else volume * contract * price
        return notional / self.LEVERAGE

    # ---------- positions, orders, history ----------

    _POSITIONS = [
        (900101, "EURUSD", Side.BUY, 0.5, 5, -0.004, 0.006, "EMA Trend + RSI"),
        (900102, "XAUUSD", Side.SELL, 0.1, 11, 14.0, -22.0, "Breakout Momentum"),
        (900103, "USDJPY", Side.BUY, 0.3, 2, -0.6, 0.9, "EMA Trend + RSI"),
    ]

    def positions(self) -> list[Position]:
        now = self.clock()
        out = []
        for ticket, symbol, side, vol, hours_ago, sl, tp, strategy in self._POSITIONS:
            q = self.get_quote(symbol)
            opened = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=hours_ago)
            entry = self._round(symbol, self._price(symbol, opened.timestamp()))
            current = q.bid if side == Side.BUY else q.ask
            out.append(Position(
                ticket=ticket, symbol=symbol, side=side, volume=vol, open_price=entry, current_price=current,
                stop_loss=self._round(symbol, entry + sl), take_profit=self._round(symbol, entry + tp),
                swap=round(-0.35 * hours_ago * vol, 2), profit=round(self.profit(symbol, side, vol, entry, current), 2),
                margin=round(self.margin(symbol, vol, current), 2), open_time=opened, strategy=strategy, digits=q.digits,
            ))
        return out

    def pending_orders(self) -> list[PendingOrder]:
        now = self.clock()
        out = []
        for ticket, symbol, otype, vol, offset, sl, tp, strategy in [
            (900201, "GBPUSD", "BUY_LIMIT", 0.4, -0.0035, -0.003, 0.007, None),
            (900202, "BTCUSD", "SELL_STOP", 0.05, -900.0, 700.0, -1800.0, "Breakout Momentum"),
        ]:
            q = self.get_quote(symbol)
            price = self._round(symbol, q.bid + offset)
            out.append(PendingOrder(
                ticket=ticket, symbol=symbol, order_type=otype, volume=vol, price=price, current_price=q.bid,
                stop_loss=self._round(symbol, price + sl), take_profit=self._round(symbol, price + tp),
                placed_time=now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=2), expiry=None,
                strategy=strategy, digits=q.digits,
            ))
        return out

    def trade_history(self) -> list[ClosedTrade]:
        """About 90 days of closed trades, each sized to risk ~0.5% with a modest, imperfect edge."""
        now = self.clock()
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        rng = random.Random(_seed("history", day.date().isoformat()))
        strategies = ["EMA Trend + RSI", "Breakout Momentum", "Mean Reversion BB", None]
        symbols = list(_SPECS)
        trades: list[ClosedTrade] = []
        t = (day - timedelta(days=90)).timestamp()
        end = now.timestamp() - 8 * 3600
        ticket = 800000
        while True:
            t += rng.uniform(6, 36) * 3600
            if t >= end:
                break
            symbol = rng.choice(symbols)
            _, digits, base, vol, *_ = _SPECS[symbol]
            side = Side.BUY if rng.random() > 0.5 else Side.SELL
            entry = self._round(symbol, self._price(symbol, t))
            risk = vol * rng.uniform(8, 18)
            loss_per_lot = abs(self.profit(symbol, Side.BUY, 1, entry, entry - risk))
            volume = max(0.01, round(self.INITIAL_DEPOSIT * 0.005 / loss_per_lot, 2))
            win = rng.random() < 0.47
            r = rng.uniform(0.5, 2.2) if win else -rng.uniform(0.6, 1.0)
            sign = 1 if side == Side.BUY else -1
            exit_price = self._round(symbol, entry + sign * r * risk)
            duration = rng.uniform(0.5, 30) * 3600
            close_t = min(t + duration, now.timestamp())
            profit = round(self.profit(symbol, side, volume, entry, exit_price), 2)
            commission = round(-volume * (2 if symbol == "BTCUSD" else 7), 2)
            swap = round(-(duration / 86400) * volume * 2, 2)
            trades.append(ClosedTrade(
                ticket=ticket, symbol=symbol, side=side, volume=volume, open_price=entry, close_price=exit_price,
                open_time=datetime.fromtimestamp(t, timezone.utc), close_time=datetime.fromtimestamp(close_t, timezone.utc),
                profit=profit, commission=commission, swap=swap, net=round(profit + commission + swap, 2),
                r_multiple=round(r, 2), exit_reason="TP" if r > 1.7 else ("SL" if r < -0.9 else "Signal"),
                strategy=rng.choice(strategies), digits=digits,
            ))
            ticket += 1
        return sorted(trades, key=lambda tr: tr.close_time, reverse=True)

    def account_info(self) -> AccountInfo:
        positions = self.positions()
        balance = round(self.INITIAL_DEPOSIT + sum(t.net for t in self.trade_history()), 2)
        floating = round(sum(p.profit + p.swap for p in positions), 2)
        equity = round(balance + floating, 2)
        margin = round(sum(p.margin for p in positions), 2)
        return AccountInfo(
            source=self.source, is_live=False, as_of=self.clock(),
            login="MOCK-000000", server="Mock-Server (not a broker)", name="Mock account", account_type="DEMO",
            currency="USD", leverage=self.LEVERAGE, balance=balance, equity=equity, margin=margin,
            free_margin=round(equity - margin, 2), margin_level=round(equity / margin * 100, 2) if margin else None,
            floating_pnl=floating,
        )
