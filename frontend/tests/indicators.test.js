import { test } from "node:test";
import assert from "node:assert/strict";
import { atr, bollinger, crossovers, ema, last, macd, rsi, sma } from "../js/core/indicators.js";

const close = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) < eps, `${a} ≈ ${b}`);

test("sma averages a sliding window with nulls before warm-up", () => {
  assert.deepEqual(sma([1, 2, 3, 4, 5], 3), [null, null, 2, 3, 4]);
});

test("ema seeds with the SMA and then smooths", () => {
  const out = ema([1, 2, 3, 4, 5], 3);
  assert.deepEqual(out.slice(0, 2), [null, null]);
  close(out[2], 2);
  close(out[3], 3); // 4*0.5 + 2*0.5
  close(out[4], 4);
});

test("ema returns all nulls when there is not enough data", () => {
  assert.deepEqual(ema([1, 2], 5), [null, null]);
});

test("rsi is 100 for a series that only rises and 0 for one that only falls", () => {
  const up = Array.from({ length: 30 }, (_, i) => i);
  const down = up.map((v) => 100 - v);
  assert.equal(last(rsi(up, 14)), 100);
  close(last(rsi(down, 14)), 0);
  assert.equal(rsi(up, 14)[13], null);
});

test("rsi stays within 0–100 on noisy data", () => {
  const values = Array.from({ length: 200 }, (_, i) => 100 + Math.sin(i / 3) * 5 + (i % 7));
  for (const v of rsi(values, 14)) if (v !== null) assert.ok(v >= 0 && v <= 100);
});

test("macd histogram equals line minus signal", () => {
  const values = Array.from({ length: 120 }, (_, i) => 50 + Math.sin(i / 8) * 3);
  const m = macd(values);
  for (let i = 0; i < values.length; i++) {
    if (m.histogram[i] !== null) close(m.histogram[i], m.line[i] - m.signal[i]);
  }
  assert.equal(m.line[24], null);
  assert.notEqual(m.line[25], null);
});

test("bollinger bands are symmetric around the middle band", () => {
  const values = Array.from({ length: 40 }, (_, i) => 10 + (i % 5));
  const bb = bollinger(values, 20, 2);
  for (let i = 19; i < 40; i++) close(bb.upper[i] - bb.middle[i], bb.middle[i] - bb.lower[i]);
});

test("atr uses true range including gaps", () => {
  const candles = [
    { high: 10, low: 9, close: 9.5 },
    { high: 12, low: 11, close: 11.5 }, // gap: TR = 12 - 9.5 = 2.5
  ];
  close(atr(candles, 2)[1], (1 + 2.5) / 2);
});

test("crossovers detect up and down crosses at the bar they happen", () => {
  const fast = [1, 2, 3, 2, 1];
  const slow = [2, 2, 2, 2, 2];
  assert.deepEqual(crossovers(fast, slow), [
    { index: 2, direction: "BUY" },
    { index: 4, direction: "SELL" },
  ]);
});

test("indicators have no look-ahead: earlier values do not change when data is appended", () => {
  const values = Array.from({ length: 100 }, (_, i) => 100 + Math.sin(i / 4) * 4);
  const shorter = rsi(values.slice(0, 60), 14);
  const longer = rsi(values, 14);
  for (let i = 0; i < 60; i++) assert.equal(shorter[i], longer[i]);
});
