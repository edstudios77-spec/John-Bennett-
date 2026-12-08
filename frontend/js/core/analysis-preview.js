// Rule-based market analysis PREVIEW for the Phase 2 interface.
// This is a heuristic, NOT the AI engine (Phase 8) and NOT the server-side
// analysis engine (Phase 6). It runs on whatever candles it is given; in
// Phase 2 those are sample candles.

import { atr, bollinger, ema, last, macd, rsi } from "./indicators.js";

export const MIN_CANDLES = 210; // EMA 200 needs at least 200 bars, plus a few for slope.

export function analyse(candles, { symbol, timeframe } = {}) {
  if (!Array.isArray(candles) || candles.length < MIN_CANDLES) {
    return { ok: false, error: `Insufficient history: ${candles?.length ?? 0} candles, need ${MIN_CANDLES}.` };
  }
  const closes = candles.map((c) => c.close);
  const price = closes[closes.length - 1];
  const e9 = ema(closes, 9), e20 = ema(closes, 20), e50 = ema(closes, 50), e200 = ema(closes, 200);
  const r = rsi(closes, 14);
  const m = macd(closes);
  const bb = bollinger(closes, 20, 2);
  const a = atr(candles, 14);

  const v = {
    price,
    ema9: last(e9), ema20: last(e20), ema50: last(e50), ema200: last(e200),
    ema20Prev: e20[e20.length - 6],
    rsi: last(r),
    macd: last(m.line), macdSignal: last(m.signal), macdHist: last(m.histogram),
    bbUpper: last(bb.upper), bbMiddle: last(bb.middle), bbLower: last(bb.lower),
    atr: last(a),
  };
  v.atrPercent = (v.atr / price) * 100;
  v.bbWidthPercent = ((v.bbUpper - v.bbLower) / v.bbMiddle) * 100;
  v.emaSpreadAtr = Math.abs(v.ema20 - v.ema50) / v.atr;

  const bullish = [];
  const bearish = [];
  const add = (cond, list, text) => { if (cond) list.push(text); };

  add(v.ema20 > v.ema50, bullish, "EMA 20 is above EMA 50 (short-term trend up).");
  add(v.ema20 < v.ema50, bearish, "EMA 20 is below EMA 50 (short-term trend down).");
  add(price > v.ema200, bullish, "Price is above EMA 200 (long-term bias up).");
  add(price < v.ema200, bearish, "Price is below EMA 200 (long-term bias down).");
  add(v.ema20 > v.ema20Prev, bullish, "EMA 20 is rising over the last 5 bars.");
  add(v.ema20 < v.ema20Prev, bearish, "EMA 20 is falling over the last 5 bars.");
  add(v.rsi > 55, bullish, `RSI ${v.rsi.toFixed(1)} shows bullish momentum.`);
  add(v.rsi < 45, bearish, `RSI ${v.rsi.toFixed(1)} shows bearish momentum.`);
  add(v.macdHist > 0, bullish, "MACD is above its signal line.");
  add(v.macdHist < 0, bearish, "MACD is below its signal line.");
  add(price > v.bbUpper, bullish, "Price closed above the upper Bollinger Band (breakout pressure).");
  add(price < v.bbLower, bearish, "Price closed below the lower Bollinger Band (breakdown pressure).");

  const score = bullish.length - bearish.length; // -6 … +6
  const trend = score >= 2 ? "BULLISH" : score <= -2 ? "BEARISH" : "NEUTRAL";
  const condition = v.emaSpreadAtr > 0.8 && v.bbWidthPercent > v.atrPercent * 2 ? "TRENDING" : "RANGING";

  const conflicts = [];
  if (v.ema20 > v.ema50 && v.rsi < 45) conflicts.push("Trend is up but RSI momentum is weak.");
  if (v.ema20 < v.ema50 && v.rsi > 55) conflicts.push("Trend is down but RSI momentum is strong.");
  if (v.ema20 > v.ema50 && v.macdHist < 0) conflicts.push("Trend is up but MACD is below its signal line.");
  if (v.ema20 < v.ema50 && v.macdHist > 0) conflicts.push("Trend is down but MACD is above its signal line.");
  if (v.rsi > 70) conflicts.push(`RSI ${v.rsi.toFixed(1)} is overbought; chasing longs is risky.`);
  if (v.rsi < 30) conflicts.push(`RSI ${v.rsi.toFixed(1)} is oversold; chasing shorts is risky.`);

  let signal = "HOLD";
  let holdReason = "Bullish and bearish rules are too evenly balanced for an entry.";
  if (trend === "BULLISH") {
    if (v.rsi >= 70) holdReason = `The trend is bullish, but RSI ${v.rsi.toFixed(1)} is overbought, so the preview waits for a pullback.`;
    else if (v.rsi <= 50) holdReason = `The trend is bullish, but RSI ${v.rsi.toFixed(1)} does not confirm momentum.`;
    else signal = "BUY";
  } else if (trend === "BEARISH") {
    if (v.rsi <= 30) holdReason = `The trend is bearish, but RSI ${v.rsi.toFixed(1)} is oversold, so the preview waits for a bounce.`;
    else if (v.rsi >= 50) holdReason = `The trend is bearish, but RSI ${v.rsi.toFixed(1)} does not confirm momentum.`;
    else signal = "SELL";
  }

  // Heuristic agreement score (0–100). It measures how many rules agree.
  // It is NOT a calibrated probability; Phase 8 introduces calibrated confidence.
  const agreement = Math.abs(score) / 6;
  const confidence = Math.round(Math.max(0, Math.min(1, agreement - conflicts.length * 0.1 + (condition === "TRENDING" ? 0.1 : 0))) * 100);

  const risk = [];
  if (v.atrPercent > 1.5) risk.push(`High volatility: ATR is ${v.atrPercent.toFixed(2)}% of price.`);
  else if (v.atrPercent < 0.05) risk.push("Very low volatility: spreads may dominate the expected move.");
  if (condition === "RANGING") risk.push("Market is ranging; trend-following entries are prone to whipsaws.");
  if (conflicts.length >= 2) risk.push("Several indicators disagree; consider smaller size or waiting.");
  if (!risk.length) risk.push("No elevated risk factors detected by the preview rules.");
  const riskLevel = risk.length >= 3 || v.atrPercent > 1.5 ? "HIGH" : risk.length === 2 ? "MEDIUM" : "LOW";

  const explanation =
    `${symbol ?? "The market"} on ${timeframe ?? "this timeframe"} is ${trend.toLowerCase()} and ${condition.toLowerCase()}. ` +
    `${bullish.length} bullish and ${bearish.length} bearish rules are met. ` +
    (signal === "HOLD"
      ? `The preview signal is HOLD. ${holdReason}`
      : `The preview signal is ${signal} because the trend and RSI momentum agree.`) +
    (conflicts.length ? ` Note: ${conflicts.length} conflicting reading${conflicts.length > 1 ? "s" : ""}.` : "");

  return {
    ok: true,
    symbol, timeframe,
    analysedAt: candles[candles.length - 1].time,
    trend, condition, signal, holdReason: signal === "HOLD" ? holdReason : null, confidence, riskLevel,
    values: v, bullish, bearish, conflicts, risk, explanation,
  };
}
