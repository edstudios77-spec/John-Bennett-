import { test } from "node:test";
import assert from "node:assert/strict";

import { analyse } from "../js/core/analysis-preview.js";
import { pipSize, runBacktest } from "../js/core/backtest-preview.js";
import { toCsv } from "../js/core/csv.js";
import { fmtDuration, fmtMoney, fmtPercent } from "../js/core/format.js";
import { positionSize } from "../js/core/risk-math.js";
import { buildHash, createRouter, parseHash } from "../js/core/router.js";
import {
  SOURCE, SYMBOLS, accountSummary, generateCandles, openPositions, performanceStats, profitUsd, tradeHistory,
} from "../js/core/sample-data.js";
import * as store from "../js/core/store.js";
import { blankStrategy, validateStrategy } from "../js/core/strategy-model.js";
import { validateConnection } from "../js/pages/account.js";
import { filterTrades } from "../js/pages/history.js";
import { filterNotifications } from "../js/pages/notifications.js";
import { validateProfile } from "../js/pages/risk.js";
import { defaultRiskProfile, defaultStrategies } from "../js/core/sample-data.js";

// ---------- Sample data ----------

test("sample candles are deterministic and well-formed", () => {
  const a = generateCandles("EURUSD", "H1", { count: 50 });
  const b = generateCandles("EURUSD", "H1", { count: 50 });
  assert.deepEqual(a, b);
  for (let i = 0; i < a.length; i++) {
    const c = a[i];
    assert.ok(c.high >= Math.max(c.open, c.close) && c.low <= Math.min(c.open, c.close));
    if (i) assert.equal(c.time - a[i - 1].time, 3600);
  }
});

test("every sample entity is tagged SAMPLE", () => {
  assert.equal(accountSummary().source, SOURCE);
  assert.ok(openPositions().every((p) => p.source === "SAMPLE"));
  assert.ok(tradeHistory().every((t) => t.source === "SAMPLE"));
});

test("account summary is internally consistent", () => {
  const a = accountSummary();
  assert.ok(Math.abs(a.equity - (a.balance + a.floating)) < 0.01);
  assert.ok(Math.abs(a.freeMargin - (a.equity - a.margin)) < 0.01);
});

test("sample performance is plausible, not fantasy", () => {
  const s = performanceStats();
  assert.ok(s.totalTrades > 50);
  assert.ok(s.winRate > 30 && s.winRate < 65, `win rate ${s.winRate}`);
  assert.ok(Math.abs(s.netProfit) < 5000, `net ${s.netProfit} on a 10k account`);
});

test("profit converts JPY-quoted pairs to USD", () => {
  // 0.1 lot USDJPY, +1.00 yen move at 150 → 10,000 JPY / 150 ≈ $66.67
  assert.ok(Math.abs(profitUsd("USDJPY", "BUY", 0.1, 149, 150) - 66.67) < 0.01);
  assert.ok(Math.abs(profitUsd("EURUSD", "SELL", 1, 1.1, 1.099) - 100) < 1e-6);
});

// ---------- Risk math ----------

test("position size: 1% of 10k with a 20-pip EURUSD stop is 0.50 lots", () => {
  const r = positionSize({ equity: 10000, riskPercent: 1, stopDistance: 0.002, tickSize: 0.00001, tickValue: 1 });
  assert.equal(r.ok, true);
  assert.equal(r.lots, 0.5);
  assert.ok(r.actualRisk <= r.riskAmount + 1e-9);
});

test("position size rounds down so risk never exceeds the target", () => {
  const r = positionSize({ equity: 10657.3, riskPercent: 1, stopDistance: 0.002, tickSize: 0.00001, tickValue: 1 });
  assert.equal(r.lots, 0.53);
  assert.ok(r.actualRisk <= r.riskAmount);
});

test("position size below the minimum lot is skipped, above maximum is capped", () => {
  const small = positionSize({ equity: 100, riskPercent: 0.1, stopDistance: 0.01, tickSize: 0.00001, tickValue: 1 });
  assert.equal(small.lots, 0);
  assert.equal(small.warnings.length, 1);
  const big = positionSize({ equity: 1e9, riskPercent: 5, stopDistance: 0.0001, tickSize: 0.00001, tickValue: 1, volumeMax: 50 });
  assert.equal(big.lots, 50);
});

test("position size rejects invalid inputs", () => {
  const r = positionSize({ equity: 0, riskPercent: 0, stopDistance: 0, tickSize: 0, tickValue: 1 });
  assert.equal(r.ok, false);
  assert.equal(r.errors.length, 4);
});

// ---------- Backtest ----------

test("pip size follows broker digit conventions", () => {
  assert.equal(pipSize(SYMBOLS.EURUSD), 0.0001);
  assert.equal(pipSize(SYMBOLS.USDJPY), 0.01);
});

test("backtest is reproducible and its accounting adds up", () => {
  const candles = generateCandles("EURUSD", "H1", { count: 1500 });
  const strategy = defaultStrategies()[0];
  const args = { candles, spec: SYMBOLS.EURUSD, strategy, capital: 10000, riskPercent: 1 };
  const a = runBacktest(args);
  const b = runBacktest(args);
  assert.deepEqual(a.stats, b.stats);
  assert.ok(a.stats.totalTrades > 0);
  const sumNet = a.trades.reduce((s, t) => s + t.net, 0);
  assert.ok(Math.abs(sumNet - a.stats.netProfit) < 1e-6);
  assert.equal(a.stats.winningTrades + a.stats.losingTrades, a.stats.totalTrades);
  // Trades never enter on the signal bar itself (next-bar-open fills).
  for (const t of a.trades) assert.ok(t.entryIndex >= 1);
});

test("backtest costs reduce results", () => {
  const candles = generateCandles("GBPUSD", "H1", { count: 1500 });
  const strategy = defaultStrategies()[0];
  const free = runBacktest({ candles, spec: SYMBOLS.GBPUSD, strategy, spreadPoints: 0, slippagePoints: 0, commissionPerLot: 0 });
  const costly = runBacktest({ candles, spec: SYMBOLS.GBPUSD, strategy, spreadPoints: 20, slippagePoints: 5, commissionPerLot: 7 });
  assert.ok(costly.stats.netProfit < free.stats.netProfit);
});

test("backtest result for early bars is unaffected by later data (no look-ahead)", () => {
  const candles = generateCandles("EURUSD", "H1", { count: 1500 });
  const strategy = defaultStrategies()[0];
  const full = runBacktest({ candles, spec: SYMBOLS.EURUSD, strategy });
  const part = runBacktest({ candles: candles.slice(0, 900), spec: SYMBOLS.EURUSD, strategy });
  const closedEarly = (r) => r.trades.filter((t) => t.exitTime < candles[850].time && t.reason !== "End of data");
  assert.deepEqual(closedEarly(part), closedEarly(full));
});

// ---------- Analysis preview ----------

test("analysis reports insufficient history instead of guessing", () => {
  const r = analyse(generateCandles("EURUSD", "H1", { count: 100 }));
  assert.equal(r.ok, false);
  assert.match(r.error, /Insufficient history/);
});

test("analysis returns the required structured fields", () => {
  const r = analyse(generateCandles("EURUSD", "H1", { count: 400 }), { symbol: "EURUSD", timeframe: "H1" });
  assert.equal(r.ok, true);
  for (const k of ["trend", "condition", "signal", "confidence", "bullish", "bearish", "conflicts", "risk", "explanation", "analysedAt"]) assert.ok(k in r, k);
  assert.ok(["BUY", "SELL", "HOLD"].includes(r.signal));
  assert.ok(r.confidence >= 0 && r.confidence <= 100);
  if (r.signal === "HOLD") assert.ok(r.explanation.includes(r.holdReason));
});

// ---------- Validation ----------

test("strategy validation catches missing and inconsistent fields", () => {
  const e = validateStrategy({ ...blankStrategy(), indicators: { emaFast: 50, emaSlow: 20, rsiPeriod: 14, atrPeriod: 14 } });
  assert.ok(e.name && e.entryRules && e.emaSlow);
  const ok = validateStrategy(defaultStrategies()[0], []);
  assert.deepEqual(ok, {});
});

test("strategy names must be unique (case-insensitive)", () => {
  const existing = defaultStrategies();
  const e = validateStrategy({ ...existing[0], id: "other", name: "ema trend + rsi" }, existing);
  assert.match(e.name, /already exists/);
});

test("risk profile validation enforces ranges and relationships", () => {
  assert.deepEqual(validateProfile(defaultRiskProfile()), {});
  const e = validateProfile({ ...defaultRiskProfile(), riskPerTradePercent: 50, maxExposurePerSymbolPercent: 80, maxAggregateExposurePercent: 50, sessions: [] });
  assert.ok(e.riskPerTradePercent && e.maxExposurePerSymbolPercent && e.sessions);
});

test("MT5 connection form validation", () => {
  assert.deepEqual(validateConnection({ login: "12345678", server: "Broker-Demo", password: "x", terminalPath: "" }), {});
  const e = validateConnection({ login: "abc", server: "bad server!", password: "", terminalPath: "C:\\mt5" });
  assert.deepEqual(Object.keys(e).sort(), ["login", "password", "server", "terminalPath"]);
});

// ---------- Filters ----------

test("trade history filters combine", () => {
  const all = tradeHistory();
  const eurWins = filterTrades(all, { symbol: "EURUSD", result: "win" });
  assert.ok(eurWins.every((t) => t.symbol === "EURUSD" && t.net > 0));
  assert.equal(filterTrades(all, {}).length, all.length);
  assert.equal(filterTrades(all, { from: "2030-01-01" }).length, 0);
});

test("notification filters", () => {
  const list = [{ category: "risk", read: false }, { category: "trade", read: true }];
  assert.equal(filterNotifications(list, "unread").length, 1);
  assert.equal(filterNotifications(list, "trade").length, 1);
  assert.equal(filterNotifications(list, "all").length, 2);
});

// ---------- Router ----------

test("parseHash and buildHash round-trip", () => {
  assert.deepEqual(parseHash("#/markets?symbol=EURUSD&tf=H1"), { path: "markets", params: { symbol: "EURUSD", tf: "H1" } });
  assert.deepEqual(parseHash(""), { path: "", params: {} });
  assert.equal(buildHash("markets", { symbol: "EURUSD", empty: "" }), "#/markets?symbol=EURUSD");
});

test("router renders pages, runs cleanup and redirects unknown routes", async () => {
  const calls = [];
  const win = {
    location: { hash: "#/a", replace(h) { this.hash = h; } },
    addEventListener() {},
  };
  const container = { replaceChildren() {} };
  const routes = {
    a: { load: async () => ({ default: { title: "A", render: () => { calls.push("render a"); return () => calls.push("cleanup a"); } } }) },
    b: { load: async () => ({ default: { title: "B", render: () => { calls.push("render b"); } } }) },
  };
  const router = createRouter({ routes, defaultPath: "a", container, win, onNavigate: ({ title }) => calls.push(`nav ${title}`) });
  await router.start();
  win.location.hash = "#/b";
  await router.resolve();
  assert.deepEqual(calls, ["nav A", "render a", "cleanup a", "nav B", "render b"]);
  win.location.hash = "#/nope";
  await router.resolve();
  assert.equal(win.location.hash, "#/a");
});

test("router reports page errors", async () => {
  let reported;
  const win = { location: { hash: "#/x" }, addEventListener() {} };
  await createRouter({
    routes: { x: { load: async () => { throw new Error("boom"); } } },
    defaultPath: "x", container: { replaceChildren() {} }, win,
    onError: (err) => { reported = err.message; },
  }).start();
  assert.equal(reported, "boom");
});

// ---------- CSV, format, store ----------

test("CSV escapes quotes and neutralises formula injection", () => {
  const csv = toCsv([{ a: 'He said "hi"', b: "=cmd()", c: -12.5 }], [{ label: "a", key: "a" }, { label: "b", key: "b" }, { label: "c", key: "c" }]);
  assert.equal(csv, 'a,b,c\r\n"He said ""hi""",\'=cmd(),-12.5');
});

test("formatters", () => {
  assert.equal(fmtMoney(-1234.5), "-$1,234.50");
  assert.equal(fmtMoney(10, "USD", { sign: true }), "+$10.00");
  assert.equal(fmtPercent(12.345, 1, { sign: true }), "+12.3%");
  assert.equal(fmtDuration(90 * 60), "1h 30m");
  assert.equal(fmtMoney(null), "—");
});

test("store falls back to memory and notifies subscribers", () => {
  const seen = [];
  const off = store.subscribe("k", (v) => seen.push(v));
  assert.equal(store.get("k", "default"), "default");
  store.set("k", { a: 1 });
  assert.deepEqual(store.get("k"), { a: 1 });
  store.remove("k");
  off();
  store.set("k", 2);
  assert.deepEqual(seen, [{ a: 1 }, undefined]);
});
