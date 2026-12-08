// Technical indicators used for chart overlays in the UI.
// Pure functions over arrays of numbers. Every output has the same length as
// its input, with null where there is not yet enough history. Values at index
// i depend only on data up to i (no look-ahead).
// The authoritative analysis engine is server-side (Phase 6).

export function sma(values, period) {
  const out = new Array(values.length).fill(null);
  let sum = 0;
  for (let i = 0; i < values.length; i++) {
    sum += values[i];
    if (i >= period) sum -= values[i - period];
    if (i >= period - 1) out[i] = sum / period;
  }
  return out;
}

export function ema(values, period) {
  const out = new Array(values.length).fill(null);
  if (values.length < period) return out;
  const k = 2 / (period + 1);
  let prev = values.slice(0, period).reduce((a, b) => a + b, 0) / period;
  out[period - 1] = prev;
  for (let i = period; i < values.length; i++) {
    prev = values[i] * k + prev * (1 - k);
    out[i] = prev;
  }
  return out;
}

/** Wilder's RSI. */
export function rsi(values, period = 14) {
  const out = new Array(values.length).fill(null);
  if (values.length <= period) return out;
  let gain = 0;
  let loss = 0;
  for (let i = 1; i <= period; i++) {
    const d = values[i] - values[i - 1];
    if (d >= 0) gain += d; else loss -= d;
  }
  gain /= period;
  loss /= period;
  out[period] = loss === 0 ? 100 : 100 - 100 / (1 + gain / loss);
  for (let i = period + 1; i < values.length; i++) {
    const d = values[i] - values[i - 1];
    gain = (gain * (period - 1) + Math.max(d, 0)) / period;
    loss = (loss * (period - 1) + Math.max(-d, 0)) / period;
    out[i] = loss === 0 ? 100 : 100 - 100 / (1 + gain / loss);
  }
  return out;
}

export function macd(values, fast = 12, slow = 26, signal = 9) {
  const f = ema(values, fast);
  const s = ema(values, slow);
  const line = values.map((_, i) => (f[i] === null || s[i] === null ? null : f[i] - s[i]));
  const firstIdx = line.findIndex((v) => v !== null);
  const sig = new Array(values.length).fill(null);
  if (firstIdx >= 0) {
    const compact = ema(line.slice(firstIdx), signal);
    compact.forEach((v, j) => { sig[firstIdx + j] = v; });
  }
  const hist = line.map((v, i) => (v === null || sig[i] === null ? null : v - sig[i]));
  return { line, signal: sig, histogram: hist };
}

export function bollinger(values, period = 20, mult = 2) {
  const mid = sma(values, period);
  const upper = new Array(values.length).fill(null);
  const lower = new Array(values.length).fill(null);
  for (let i = period - 1; i < values.length; i++) {
    const slice = values.slice(i - period + 1, i + 1);
    const variance = slice.reduce((a, v) => a + (v - mid[i]) ** 2, 0) / period;
    const sd = Math.sqrt(variance);
    upper[i] = mid[i] + mult * sd;
    lower[i] = mid[i] - mult * sd;
  }
  return { upper, middle: mid, lower };
}

/** Wilder's ATR over candles {high, low, close}. */
export function atr(candles, period = 14) {
  const out = new Array(candles.length).fill(null);
  const tr = candles.map((c, i) =>
    i === 0 ? c.high - c.low
      : Math.max(c.high - c.low, Math.abs(c.high - candles[i - 1].close), Math.abs(c.low - candles[i - 1].close)));
  if (candles.length < period) return out;
  let prev = tr.slice(0, period).reduce((a, b) => a + b, 0) / period;
  out[period - 1] = prev;
  for (let i = period; i < candles.length; i++) {
    prev = (prev * (period - 1) + tr[i]) / period;
    out[i] = prev;
  }
  return out;
}

/**
 * Indices where the fast series crosses the slow series.
 * A cross at i means the relationship changed between bar i-1 and bar i,
 * so it is only known once bar i has closed.
 */
export function crossovers(fast, slow) {
  const result = [];
  for (let i = 1; i < fast.length; i++) {
    if ([fast[i], slow[i], fast[i - 1], slow[i - 1]].some((v) => v === null)) continue;
    const before = fast[i - 1] - slow[i - 1];
    const now = fast[i] - slow[i];
    if (before <= 0 && now > 0) result.push({ index: i, direction: "BUY" });
    else if (before >= 0 && now < 0) result.push({ index: i, direction: "SELL" });
  }
  return result;
}

export function last(series) {
  for (let i = series.length - 1; i >= 0; i--) if (series[i] !== null) return series[i];
  return null;
}
