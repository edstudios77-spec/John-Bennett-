// Simplified backtest PREVIEW for the Phase 2 interface.
// Supports the EMA-cross + RSI template only, using the strategy's EMA/RSI
// periods and stop-loss/take-profit settings. Phase 11 replaces this with the
// server-side backtester (full rule evaluation, out-of-sample and
// walk-forward testing).
//
// Bias controls:
//  - Signals are computed from bar i's close and filled at bar i+1's open.
//  - If SL and TP are both inside one bar, the SL is assumed to fill first.
//  - Spread, slippage and commission are always charged.

import { atr, ema, rsi } from "./indicators.js";

export function pipSize(spec) {
  return spec.digits === 5 || spec.digits === 3 ? spec.tickSize * 10 : spec.tickSize * 10 ** Math.max(0, 2 - spec.digits + 1);
}

/** Profit in account currency (USD) of a price move for `lots`. */
function moneyFor(spec, lots, priceDiff, price) {
  const q = priceDiff * lots * spec.contractSize;
  return spec.quote === "USD" ? q : q / price;
}

export function runBacktest({
  candles, spec, strategy, capital = 10000, riskPercent = 1,
  spreadPoints = 10, slippagePoints = 2, commissionPerLot = 7, maxBarsInTrade = Infinity,
}) {
  const ind = strategy.indicators;
  const closes = candles.map((c) => c.close);
  const fast = ema(closes, ind.emaFast);
  const slow = ema(closes, ind.emaSlow);
  const r = rsi(closes, ind.rsiPeriod);
  const a = atr(candles, ind.atrPeriod ?? 14);
  const spread = spreadPoints * spec.tickSize;
  const slip = slippagePoints * spec.tickSize;
  const pip = pipSize(spec);

  let equity = capital;
  let peak = capital;
  let maxDd = 0;
  let maxDdPct = 0;
  let pos = null;
  const trades = [];
  const curve = [{ time: candles[0]?.time, value: capital }];
  let pendingEntry = null;
  let pendingExit = false;

  const stopDistance = (i) => {
    const { mode, value } = strategy.stopLoss;
    if (mode === "atr") return a[i] === null ? null : a[i] * value;
    return value * pip; // pips; "swing" treated as pips in the preview
  };
  const targetDistance = (i, sl) => {
    const { mode, value } = strategy.takeProfit;
    if (mode === "rr") return sl * value;
    if (mode === "atr") return a[i] === null ? null : a[i] * value;
    return value * pip;
  };

  function close(i, price, reason) {
    const dir = pos.direction === "BUY" ? 1 : -1;
    const exit = price - dir * slip; // slippage against us
    const gross = moneyFor(spec, pos.lots, (exit - pos.entry) * dir, exit);
    const commission = commissionPerLot * pos.lots;
    const net = gross - commission;
    equity += net;
    trades.push({ ...pos, exit, exitTime: candles[i].time, reason, gross, commission, net, rMultiple: net / pos.riskMoney });
    pos = null;
  }

  for (let i = 1; i < candles.length; i++) {
    const bar = candles[i];

    // 1) Fill orders decided at the previous close, at this bar's open.
    // SELL positions close by buying at the ask (bid + spread).
    if (pendingExit && pos) close(i, bar.open + (pos.direction === "SELL" ? spread : 0), "Signal");
    pendingExit = false;
    if (pendingEntry && !pos) {
      const { direction, sl, tp } = pendingEntry;
      const dir = direction === "BUY" ? 1 : -1;
      const entry = bar.open + (direction === "BUY" ? spread : 0) + dir * slip;
      const riskMoney = equity * (riskPercent / 100);
      const lossPerLot = moneyFor(spec, 1, sl, entry);
      const lots = Math.floor((riskMoney / lossPerLot) / 0.01) / 100;
      if (lots >= 0.01) {
        pos = {
          direction, entry, lots, entryTime: bar.time, entryIndex: i,
          sl: entry - dir * sl, tp: entry + dir * tp, riskMoney: lots * lossPerLot,
        };
      }
    }
    pendingEntry = null;

    // 2) Check SL/TP within this bar (bid-based; SELL exits pay the spread).
    if (pos) {
      const isBuy = pos.direction === "BUY";
      const hiAsk = bar.high + (isBuy ? 0 : spread);
      const loAsk = bar.low + (isBuy ? 0 : spread);
      const hitSl = isBuy ? bar.low <= pos.sl : hiAsk >= pos.sl;
      const hitTp = isBuy ? bar.high >= pos.tp : loAsk <= pos.tp;
      // A gap through the stop fills at the (worse) open price.
      if (hitSl) close(i, isBuy ? Math.min(pos.sl, bar.open) : Math.max(pos.sl, bar.open + spread), "SL");
      else if (hitTp) close(i, pos.tp, "TP");
      else if (i - pos.entryIndex >= maxBarsInTrade) close(i, bar.close, "Time");
    }

    // 3) Decide on this bar's close.
    const vals = [fast[i], slow[i], fast[i - 1], slow[i - 1], r[i]];
    if (!vals.some((v) => v === null)) {
      const crossUp = fast[i - 1] <= slow[i - 1] && fast[i] > slow[i];
      const crossDown = fast[i - 1] >= slow[i - 1] && fast[i] < slow[i];
      if (pos && ((pos.direction === "BUY" && crossDown) || (pos.direction === "SELL" && crossUp))) pendingExit = true;
      if (!pos || pendingExit) {
        let direction = null;
        if (crossUp && r[i] > ind.rsiBuyAbove) direction = "BUY";
        if (crossDown && r[i] < ind.rsiSellBelow) direction = "SELL";
        const sl = direction ? stopDistance(i) : null;
        if (direction && sl > 0) pendingEntry = { direction, sl, tp: targetDistance(i, sl) };
      }
    }

    // Mark-to-market equity for the curve and drawdown.
    let mtm = equity;
    if (pos) {
      const dir = pos.direction === "BUY" ? 1 : -1;
      mtm += moneyFor(spec, pos.lots, (bar.close - pos.entry) * dir, bar.close);
    }
    peak = Math.max(peak, mtm);
    if (peak - mtm > maxDd) { maxDd = peak - mtm; maxDdPct = ((peak - mtm) / peak) * 100; }
    curve.push({ time: bar.time, value: Math.round(mtm * 100) / 100 });
  }
  if (pos) close(candles.length - 1, candles[candles.length - 1].close, "End of data");

  const wins = trades.filter((t) => t.net > 0);
  const losses = trades.filter((t) => t.net <= 0);
  const grossProfit = wins.reduce((s, t) => s + t.net, 0);
  const grossLoss = losses.reduce((s, t) => s + t.net, 0);
  return {
    trades,
    equityCurve: curve,
    stats: {
      totalTrades: trades.length,
      winningTrades: wins.length,
      losingTrades: losses.length,
      winRate: trades.length ? (wins.length / trades.length) * 100 : 0,
      grossProfit,
      grossLoss,
      netProfit: equity - capital,
      returnPercent: ((equity - capital) / capital) * 100,
      profitFactor: grossLoss ? grossProfit / Math.abs(grossLoss) : null,
      maxDrawdown: maxDd,
      maxDrawdownPercent: maxDdPct,
      avgR: trades.length ? trades.reduce((s, t) => s + t.rMultiple, 0) / trades.length : 0,
      avgDurationSeconds: trades.length ? trades.reduce((s, t) => s + (t.exitTime - t.entryTime), 0) / trades.length : 0,
      finalEquity: equity,
    },
  };
}
