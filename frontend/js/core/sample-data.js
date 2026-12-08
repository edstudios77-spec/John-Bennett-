// SAMPLE DATA ONLY. Deterministic, generated data for building and testing
// the interface in Phase 2. Nothing in this module is market data or a real
// trading result. Every object it returns is tagged `source: "SAMPLE"`.
// Real data replaces this module through the API in Phases 3–5.

import { crossovers, ema, rsi } from "./indicators.js";

export const SOURCE = "SAMPLE";

export const TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"];
export const TIMEFRAME_SECONDS = { M1: 60, M5: 300, M15: 900, M30: 1800, H1: 3600, H4: 14400, D1: 86400 };

// Contract specifications here are typical values for illustration only.
// Real specifications come from the broker through MT5 (Phase 5).
export const SYMBOLS = {
  EURUSD: { name: "Euro vs US Dollar", digits: 5, base: 1.085, vol: 0.0009, contractSize: 100000, tickSize: 0.00001, quote: "USD", spread: 0.00008 },
  GBPUSD: { name: "Pound vs US Dollar", digits: 5, base: 1.27, vol: 0.0011, contractSize: 100000, tickSize: 0.00001, quote: "USD", spread: 0.00012 },
  USDJPY: { name: "US Dollar vs Yen", digits: 3, base: 151.2, vol: 0.11, contractSize: 100000, tickSize: 0.001, quote: "JPY", spread: 0.012 },
  AUDUSD: { name: "Aussie vs US Dollar", digits: 5, base: 0.66, vol: 0.0007, contractSize: 100000, tickSize: 0.00001, quote: "USD", spread: 0.0001 },
  XAUUSD: { name: "Gold vs US Dollar", digits: 2, base: 2350, vol: 4.2, contractSize: 100, tickSize: 0.01, quote: "USD", spread: 0.25 },
  BTCUSD: { name: "Bitcoin vs US Dollar", digits: 2, base: 68000, vol: 420, contractSize: 1, tickSize: 0.01, quote: "USD", spread: 18 },
};
export const SYMBOL_LIST = Object.keys(SYMBOLS);

export const SAMPLE_ACCOUNT = {
  source: SOURCE,
  login: "SAMPLE-000000",
  server: "Sample-Server (not connected)",
  name: "Sample account",
  type: "DEMO",
  currency: "USD",
  leverage: 100,
  initialDeposit: 10000,
};

// ---------- Deterministic random ----------

export function hashString(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export function mulberry32(seed) {
  let a = seed >>> 0;
  return function rng() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gaussian(rng) {
  const u = Math.max(rng(), 1e-12);
  const v = rng();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

const round = (v, digits) => Number(v.toFixed(digits));

// Fixed reference time so sample data is identical on every load.
export const SAMPLE_NOW = Date.UTC(2026, 11, 8, 12, 0, 0) / 1000;

// ---------- Candles ----------

/**
 * Generate OHLC candles as a random walk with drifting trend regimes.
 * @returns {{time:number, open:number, high:number, low:number, close:number, volume:number}[]}
 */
export function generateCandles(symbol, timeframe = "H1", { count = 300, endTime = SAMPLE_NOW } = {}) {
  const spec = SYMBOLS[symbol];
  const tf = TIMEFRAME_SECONDS[timeframe];
  if (!spec) throw new Error(`Unknown sample symbol: ${symbol}`);
  if (!tf) throw new Error(`Unknown timeframe: ${timeframe}`);

  const rng = mulberry32(hashString(`${symbol}:${timeframe}`));
  const vol = spec.vol * Math.sqrt(tf / 3600);
  const lastOpen = Math.floor(endTime / tf) * tf;
  const candles = [];
  let price = spec.base * (1 + (rng() - 0.5) * 0.02);
  let drift = 0;

  for (let i = 0; i < count; i++) {
    if (i % 40 === 0) drift = (rng() - 0.5) * vol * 0.5;
    const open = price;
    const close = Math.max(open + drift + gaussian(rng) * vol, spec.base * 0.2);
    const high = Math.max(open, close) + Math.abs(gaussian(rng)) * vol * 0.6;
    const low = Math.min(open, close) - Math.abs(gaussian(rng)) * vol * 0.6;
    candles.push({
      time: lastOpen - (count - 1 - i) * tf,
      open: round(open, spec.digits),
      high: round(high, spec.digits),
      low: round(low, spec.digits),
      close: round(close, spec.digits),
      volume: Math.round(500 + rng() * 2500),
    });
    price = close;
  }
  return candles;
}

// ---------- Quotes ----------

export function quoteFor(symbol) {
  const spec = SYMBOLS[symbol];
  const d1 = generateCandles(symbol, "D1", { count: 2 });
  const h1 = generateCandles(symbol, "H1", { count: 2 });
  const bid = h1[1].close;
  const prevClose = d1[0].close;
  return {
    source: SOURCE,
    symbol,
    bid,
    ask: round(bid + spec.spread, spec.digits),
    digits: spec.digits,
    change: bid - prevClose,
    changePercent: ((bid - prevClose) / prevClose) * 100,
    high: Math.max(d1[1].high, bid),
    low: Math.min(d1[1].low, bid),
  };
}

export function watchlist(symbols = SYMBOL_LIST) {
  return symbols.map(quoteFor);
}

/** One simulated tick: a small random move. Used to animate sample prices. */
export function simulateTick(quote, rng = Math.random) {
  const spec = SYMBOLS[quote.symbol];
  const move = (rng() - 0.5) * spec.vol * 0.15;
  const bid = round(quote.bid + move, spec.digits);
  const open = quote.bid - quote.change;
  return {
    ...quote,
    bid,
    ask: round(bid + spec.spread, spec.digits),
    change: bid - open,
    changePercent: ((bid - open) / open) * 100,
    high: Math.max(quote.high, bid),
    low: Math.min(quote.low, bid),
    direction: move >= 0 ? "up" : "down",
  };
}

// ---------- Money arithmetic ----------

/** Profit in USD for a position, using the sample contract specs. */
export function profitUsd(symbol, direction, lots, entry, price) {
  const spec = SYMBOLS[symbol];
  const sign = direction === "BUY" ? 1 : -1;
  const quoteProfit = (price - entry) * sign * lots * spec.contractSize;
  return spec.quote === "USD" ? quoteProfit : quoteProfit / price;
}

export function marginUsd(symbol, lots, price, leverage = SAMPLE_ACCOUNT.leverage) {
  const spec = SYMBOLS[symbol];
  const notionalUsd = symbol.startsWith("USD") ? lots * spec.contractSize : lots * spec.contractSize * price;
  return notionalUsd / leverage;
}

/** Value of one tick per 1.0 lot, in USD. */
export function tickValueUsd(symbol, price = quoteFor(symbol).bid) {
  const spec = SYMBOLS[symbol];
  const v = spec.tickSize * spec.contractSize;
  return spec.quote === "USD" ? v : v / price;
}

// ---------- Positions and orders ----------

const POSITION_SEEDS = [
  { ticket: 900101, symbol: "EURUSD", direction: "BUY", lots: 0.5, entryOffset: -0.0021, sl: -0.004, tp: 0.006, hoursAgo: 5, strategy: "EMA Trend + RSI" },
  { ticket: 900102, symbol: "XAUUSD", direction: "SELL", lots: 0.1, entryOffset: 6.4, sl: 14, tp: -22, hoursAgo: 11, strategy: "Breakout Momentum" },
  { ticket: 900103, symbol: "USDJPY", direction: "BUY", lots: 0.3, entryOffset: 0.18, sl: -0.6, tp: 0.9, hoursAgo: 2, strategy: "EMA Trend + RSI" },
];

export function openPositions() {
  return POSITION_SEEDS.map((p) => {
    const spec = SYMBOLS[p.symbol];
    const q = quoteFor(p.symbol);
    const current = p.direction === "BUY" ? q.bid : q.ask;
    const entry = round(q.bid - p.entryOffset, spec.digits);
    return {
      source: SOURCE,
      ticket: p.ticket,
      symbol: p.symbol,
      direction: p.direction,
      lots: p.lots,
      entry,
      current,
      sl: round(entry + p.sl, spec.digits),
      tp: round(entry + p.tp, spec.digits),
      openTime: SAMPLE_NOW - p.hoursAgo * 3600,
      strategy: p.strategy,
      digits: spec.digits,
      swap: round(-0.35 * p.hoursAgo * p.lots, 2),
      profit: round(profitUsd(p.symbol, p.direction, p.lots, entry, current), 2),
      margin: round(marginUsd(p.symbol, p.lots, current), 2),
    };
  });
}

export function pendingOrders() {
  const seeds = [
    { ticket: 900201, symbol: "GBPUSD", type: "BUY LIMIT", lots: 0.4, offset: -0.0035, sl: -0.003, tp: 0.007, strategy: "Manual" },
    { ticket: 900202, symbol: "BTCUSD", type: "SELL STOP", lots: 0.05, offset: -900, sl: 700, tp: -1800, strategy: "Breakout Momentum" },
  ];
  return seeds.map((o) => {
    const spec = SYMBOLS[o.symbol];
    const q = quoteFor(o.symbol);
    const price = round(q.bid + o.offset, spec.digits);
    return {
      source: SOURCE,
      ticket: o.ticket,
      symbol: o.symbol,
      type: o.type,
      lots: o.lots,
      price,
      current: q.bid,
      sl: round(price + o.sl, spec.digits),
      tp: round(price + o.tp, spec.digits),
      placedTime: SAMPLE_NOW - 7200,
      expiry: null,
      strategy: o.strategy,
      digits: spec.digits,
    };
  });
}

// ---------- Trade history ----------

let historyCache = null;

export function tradeHistory() {
  if (historyCache) return historyCache;
  const rng = mulberry32(hashString("history"));
  const strategies = ["EMA Trend + RSI", "Breakout Momentum", "Mean Reversion BB", "Manual"];
  const symbols = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "AUDUSD", "BTCUSD"];
  const trades = [];
  let t = SAMPLE_NOW - 90 * 86400;
  let ticket = 800000;

  while (t < SAMPLE_NOW - 3600 * 8) {
    t += Math.round((6 + rng() * 30) * 3600);
    const symbol = symbols[Math.floor(rng() * symbols.length)];
    const spec = SYMBOLS[symbol];
    const direction = rng() > 0.5 ? "BUY" : "SELL";
    const entry = round(spec.base * (1 + (rng() - 0.5) * 0.03), spec.digits);
    const risk = spec.vol * (8 + rng() * 10);
    // Size each sample trade to risk about 0.5% of the initial deposit.
    const lossPerLot = Math.abs(profitUsd(symbol, "BUY", 1, entry, entry - risk));
    const lots = Math.max(0.01, round((SAMPLE_ACCOUNT.initialDeposit * 0.005) / lossPerLot, 2));
    // Modest, imperfect edge: losing streaks and drawdowns are expected.
    const win = rng() < 0.47;
    const rMultiple = win ? 0.5 + rng() * 1.7 : -(0.6 + rng() * 0.4);
    const sign = direction === "BUY" ? 1 : -1;
    const exit = round(entry + sign * rMultiple * risk, spec.digits);
    const duration = Math.round((0.5 + rng() * 30) * 3600);
    const commission = round(-lots * (symbol === "BTCUSD" ? 2 : 7), 2);
    const profit = round(profitUsd(symbol, direction, lots, entry, exit), 2);
    trades.push({
      source: SOURCE,
      ticket: ticket++,
      symbol,
      direction,
      lots,
      entry,
      exit,
      sl: round(entry - sign * risk, spec.digits),
      tp: round(entry + sign * risk * 2, spec.digits),
      openTime: t,
      closeTime: Math.min(t + duration, SAMPLE_NOW),
      profit,
      commission,
      swap: round(-(duration / 86400) * lots * 2, 2),
      net: round(profit + commission, 2),
      rMultiple: round(rMultiple, 2),
      strategy: strategies[Math.floor(rng() * strategies.length)],
      digits: spec.digits,
      exitReason: win ? (rMultiple > 1.7 ? "TP" : "Signal") : rMultiple < -0.9 ? "SL" : "Signal",
    });
  }
  historyCache = trades.sort((a, b) => b.closeTime - a.closeTime);
  return historyCache;
}

// ---------- Account summary ----------

export function accountSummary() {
  const positions = openPositions();
  const history = tradeHistory();
  const realised = history.reduce((a, tr) => a + tr.net + tr.swap, 0);
  const balance = round(SAMPLE_ACCOUNT.initialDeposit + realised, 2);
  const floating = round(positions.reduce((a, p) => a + p.profit + p.swap, 0), 2);
  const equity = round(balance + floating, 2);
  const margin = round(positions.reduce((a, p) => a + p.margin, 0), 2);
  const dayStart = Math.floor(SAMPLE_NOW / 86400) * 86400;
  const closedToday = history.filter((tr) => tr.closeTime >= dayStart).reduce((a, tr) => a + tr.net, 0);
  const wins = history.filter((tr) => tr.net > 0).length;
  return {
    ...SAMPLE_ACCOUNT,
    balance,
    equity,
    margin,
    freeMargin: round(equity - margin, 2),
    marginLevel: margin > 0 ? (equity / margin) * 100 : null,
    floating,
    dailyPnl: round(closedToday + floating, 2),
    totalTrades: history.length,
    winRate: history.length ? (wins / history.length) * 100 : 0,
    activePositions: positions.length,
  };
}

// ---------- Performance ----------

export function performanceStats(trades = tradeHistory()) {
  const sorted = [...trades].sort((a, b) => a.closeTime - b.closeTime);
  const wins = sorted.filter((t) => t.net > 0);
  const losses = sorted.filter((t) => t.net <= 0);
  const grossProfit = wins.reduce((a, t) => a + t.net, 0);
  const grossLoss = losses.reduce((a, t) => a + t.net, 0);
  let equity = SAMPLE_ACCOUNT.initialDeposit;
  let peak = equity;
  let maxDd = 0;
  let maxDdPct = 0;
  const curve = [{ time: sorted.length ? sorted[0].openTime : SAMPLE_NOW, value: equity }];
  for (const t of sorted) {
    equity += t.net + t.swap;
    peak = Math.max(peak, equity);
    const dd = peak - equity;
    if (dd > maxDd) { maxDd = dd; maxDdPct = (dd / peak) * 100; }
    curve.push({ time: t.closeTime, value: round(equity, 2) });
  }
  const avgDuration = sorted.length ? sorted.reduce((a, t) => a + (t.closeTime - t.openTime), 0) / sorted.length : 0;
  return {
    source: SOURCE,
    totalTrades: sorted.length,
    winningTrades: wins.length,
    losingTrades: losses.length,
    winRate: sorted.length ? (wins.length / sorted.length) * 100 : 0,
    grossProfit: round(grossProfit, 2),
    grossLoss: round(grossLoss, 2),
    netProfit: round(grossProfit + grossLoss, 2),
    profitFactor: grossLoss !== 0 ? grossProfit / Math.abs(grossLoss) : null,
    avgWin: wins.length ? grossProfit / wins.length : 0,
    avgLoss: losses.length ? grossLoss / losses.length : 0,
    avgR: sorted.length ? sorted.reduce((a, t) => a + t.rMultiple, 0) / sorted.length : 0,
    maxDrawdown: round(maxDd, 2),
    maxDrawdownPercent: maxDdPct,
    avgDurationSeconds: avgDuration,
    equityCurve: dedupeTimes(curve),
  };
}

/** Lightweight Charts needs strictly increasing times. */
export function dedupeTimes(points) {
  const out = [];
  for (const p of points) {
    if (out.length && p.time <= out[out.length - 1].time) out[out.length - 1] = { ...p, time: out[out.length - 1].time };
    else out.push(p);
  }
  return out;
}

export function monthlyPnl(trades = tradeHistory()) {
  const months = new Map();
  for (const t of trades) {
    const d = new Date(t.closeTime * 1000);
    const key = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
    months.set(key, (months.get(key) ?? 0) + t.net);
  }
  return [...months.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([month, net]) => ({ month, net: round(net, 2) }));
}

export function bySymbol(trades = tradeHistory()) {
  const map = new Map();
  for (const t of trades) {
    const s = map.get(t.symbol) ?? { symbol: t.symbol, trades: 0, wins: 0, net: 0 };
    s.trades += 1;
    if (t.net > 0) s.wins += 1;
    s.net += t.net;
    map.set(t.symbol, s);
  }
  return [...map.values()].map((s) => ({ ...s, net: round(s.net, 2), winRate: (s.wins / s.trades) * 100 })).sort((a, b) => b.net - a.net);
}

// ---------- Signals and analysis ----------

/** EMA 20/50 crossover markers on candles, confirmed on candle close. */
export function crossSignals(candles, fast = 20, slow = 50) {
  const closes = candles.map((c) => c.close);
  return crossovers(ema(closes, fast), ema(closes, slow)).map((x) => ({
    time: candles[x.index].time,
    price: candles[x.index].close,
    direction: x.direction,
  }));
}

export function recentSignals() {
  const out = [];
  for (const symbol of SYMBOL_LIST) {
    const candles = generateCandles(symbol, "H1");
    const closes = candles.map((c) => c.close);
    const r = rsi(closes, 14);
    const sigs = crossSignals(candles);
    const lastSig = sigs[sigs.length - 1];
    if (!lastSig) continue;
    const idx = candles.findIndex((c) => c.time === lastSig.time);
    const rsiAt = r[idx];
    const confirmed = lastSig.direction === "BUY" ? rsiAt > 50 : rsiAt < 50;
    out.push({
      source: SOURCE,
      symbol,
      timeframe: "H1",
      direction: confirmed ? lastSig.direction : "HOLD",
      rawDirection: lastSig.direction,
      price: lastSig.price,
      time: lastSig.time,
      rsi: rsiAt,
      strategy: "EMA Trend + RSI",
      digits: SYMBOLS[symbol].digits,
      reason: confirmed
        ? `EMA 20 crossed ${lastSig.direction === "BUY" ? "above" : "below"} EMA 50 with RSI ${rsiAt.toFixed(1)} confirming.`
        : `EMA cross without RSI confirmation (RSI ${rsiAt.toFixed(1)}).`,
    });
  }
  return out.sort((a, b) => b.time - a.time);
}

// ---------- Defaults for user-editable sample entities ----------

export function defaultStrategies() {
  return [
    {
      id: "stg-ema-rsi",
      name: "EMA Trend + RSI",
      description: "EMA 20/50 crossover confirmed by RSI and market structure.",
      symbol: "EURUSD",
      timeframe: "H1",
      active: true,
      indicators: { emaFast: 20, emaSlow: 50, rsiPeriod: 14, rsiBuyAbove: 50, rsiSellBelow: 50, atrPeriod: 14 },
      entryRules: [
        { id: "r1", side: "BUY", left: "EMA_FAST", op: "crosses_above", right: "EMA_SLOW", value: null },
        { id: "r2", side: "BUY", left: "RSI", op: ">", right: "VALUE", value: 50 },
        { id: "r3", side: "SELL", left: "EMA_FAST", op: "crosses_below", right: "EMA_SLOW", value: null },
        { id: "r4", side: "SELL", left: "RSI", op: "<", right: "VALUE", value: 50 },
      ],
      exitRules: [{ id: "x1", side: "ANY", left: "EMA_FAST", op: "crosses_against", right: "EMA_SLOW", value: null }],
      stopLoss: { mode: "atr", value: 1.5 },
      takeProfit: { mode: "rr", value: 2 },
      sessions: ["london", "newyork"],
      maxOpenTrades: 2,
      maxTradesPerDay: 4,
      candleCloseConfirmation: true,
      updatedAt: SAMPLE_NOW - 86400 * 3,
      source: SOURCE,
    },
    {
      id: "stg-breakout",
      name: "Breakout Momentum",
      description: "Trades closes beyond Bollinger Bands with MACD momentum.",
      symbol: "XAUUSD",
      timeframe: "H4",
      active: true,
      indicators: { emaFast: 9, emaSlow: 20, rsiPeriod: 14, rsiBuyAbove: 55, rsiSellBelow: 45, atrPeriod: 14 },
      entryRules: [
        { id: "r1", side: "BUY", left: "CLOSE", op: ">", right: "BB_UPPER", value: null },
        { id: "r2", side: "BUY", left: "MACD_HIST", op: ">", right: "VALUE", value: 0 },
        { id: "r3", side: "SELL", left: "CLOSE", op: "<", right: "BB_LOWER", value: null },
        { id: "r4", side: "SELL", left: "MACD_HIST", op: "<", right: "VALUE", value: 0 },
      ],
      exitRules: [{ id: "x1", side: "ANY", left: "CLOSE", op: "crosses_against", right: "BB_MIDDLE", value: null }],
      stopLoss: { mode: "atr", value: 2 },
      takeProfit: { mode: "rr", value: 1.5 },
      sessions: ["london", "newyork"],
      maxOpenTrades: 1,
      maxTradesPerDay: 2,
      candleCloseConfirmation: true,
      updatedAt: SAMPLE_NOW - 86400 * 9,
      source: SOURCE,
    },
    {
      id: "stg-meanrev",
      name: "Mean Reversion BB",
      description: "Fades extremes at the Bollinger Bands when RSI is stretched.",
      symbol: "GBPUSD",
      timeframe: "M30",
      active: false,
      indicators: { emaFast: 20, emaSlow: 50, rsiPeriod: 14, rsiBuyAbove: 30, rsiSellBelow: 70, atrPeriod: 14 },
      entryRules: [
        { id: "r1", side: "BUY", left: "RSI", op: "<", right: "VALUE", value: 30 },
        { id: "r2", side: "SELL", left: "RSI", op: ">", right: "VALUE", value: 70 },
      ],
      exitRules: [{ id: "x1", side: "ANY", left: "CLOSE", op: "crosses_against", right: "BB_MIDDLE", value: null }],
      stopLoss: { mode: "pips", value: 25 },
      takeProfit: { mode: "pips", value: 35 },
      sessions: ["asia", "london"],
      maxOpenTrades: 1,
      maxTradesPerDay: 3,
      candleCloseConfirmation: true,
      updatedAt: SAMPLE_NOW - 86400 * 20,
      source: SOURCE,
    },
  ];
}

export function defaultNotifications() {
  const n = (id, category, severity, title, message, minutesAgo, read = false) =>
    ({ id, category, severity, title, message, time: SAMPLE_NOW - minutesAgo * 60, read, source: SOURCE });
  return [
    n("n1", "trade", "info", "Position opened (sample)", "BUY 0.30 USDJPY by EMA Trend + RSI.", 120),
    n("n2", "signal", "info", "New signal (sample)", "EURUSD H1: EMA 20 crossed above EMA 50.", 190),
    n("n3", "risk", "warning", "Exposure warning (sample)", "XAUUSD exposure at 72% of the per-symbol limit.", 300),
    n("n4", "trade", "success", "Take-profit hit (sample)", "GBPUSD SELL closed at TP for +$184.20.", 600, true),
    n("n5", "system", "info", "MT5 not connected", "MT5 integration arrives in Phase 5. Data shown is sample data.", 720, true),
    n("n6", "risk", "danger", "Daily loss limit check (sample)", "Daily loss reached 45% of the configured limit.", 1500, true),
    n("n7", "system", "success", "Backtest complete (sample)", "Breakout Momentum on XAUUSD H4 finished.", 2900, true),
  ];
}

export function defaultRiskProfile() {
  return {
    name: "Conservative",
    sizingMode: "percent",
    riskPerTradePercent: 1,
    fixedLots: 0.1,
    maxOpenTrades: 5,
    maxDailyLossPercent: 3,
    maxDrawdownPercent: 10,
    maxExposurePerSymbolPercent: 20,
    maxAggregateExposurePercent: 50,
    maxSpreadPoints: 30,
    maxSlippagePoints: 10,
    minMarginLevelPercent: 300,
    requireStopLoss: true,
    minRewardRisk: 1.5,
    sessions: ["london", "newyork"],
    manualApprovalAboveRiskPercent: 2,
  };
}

/** Sample usage of each risk limit, as a fraction of the limit. */
export function riskUsage(profile = defaultRiskProfile()) {
  const acc = accountSummary();
  const positions = openPositions();
  const dailyLossUsed = acc.dailyPnl < 0 ? Math.abs(acc.dailyPnl) / acc.balance * 100 : 0;
  // Exposure is defined here as margin used / equity. Phase 9 defines it formally.
  const exposureBySymbol = positions.map((p) => ({ symbol: p.symbol, percent: (p.margin / acc.equity) * 100 }));
  const curve = performanceStats().equityCurve;
  const peak = Math.max(...curve.map((c) => c.value), acc.equity);
  const currentDrawdown = ((peak - acc.equity) / peak) * 100;
  const aggregate = exposureBySymbol.reduce((a, e) => a + e.percent, 0);
  return {
    source: SOURCE,
    openTrades: { used: positions.length, limit: profile.maxOpenTrades },
    dailyLoss: { used: dailyLossUsed, limit: profile.maxDailyLossPercent },
    drawdown: { used: currentDrawdown, limit: profile.maxDrawdownPercent },
    aggregateExposure: { used: aggregate, limit: profile.maxAggregateExposurePercent },
    exposureBySymbol,
    marginLevel: acc.marginLevel,
  };
}
