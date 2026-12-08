// Wrapper around TradingView Lightweight Charts with the platform theme.

import {
  AreaSeries, CandlestickSeries, ColorType, CrosshairMode, HistogramSeries, LineSeries, LineStyle,
  createChart, createSeriesMarkers,
} from "../../vendor/lightweight-charts/lightweight-charts.mjs";

export const COLORS = {
  up: "#22c55e",
  down: "#ef4444",
  accent: "#3b82f6",
  text: "#8b98a8",
  grid: "#1a2230",
  border: "#243040",
  ema9: "#f59e0b",
  ema20: "#3b82f6",
  ema50: "#a78bfa",
  ema200: "#e6edf3",
  bb: "#5f6b7a",
};

function baseOptions(extra = {}) {
  return {
    autoSize: true,
    layout: {
      background: { type: ColorType.Solid, color: "#121821" },
      textColor: COLORS.text,
      fontFamily: "ui-monospace, 'SF Mono', Consolas, monospace",
      fontSize: 11,
      attributionLogo: true,
      panes: { separatorColor: COLORS.border, separatorHoverColor: "#33425a" },
    },
    grid: { vertLines: { color: COLORS.grid }, horzLines: { color: COLORS.grid } },
    rightPriceScale: { borderColor: COLORS.border },
    timeScale: { borderColor: COLORS.border, timeVisible: true, secondsVisible: false },
    crosshair: { mode: CrosshairMode.Normal },
    ...extra,
  };
}

/** Converts [{time, value|null}] into series data, dropping nulls. */
export function toLineData(times, values) {
  const out = [];
  for (let i = 0; i < times.length; i++) if (values[i] !== null && values[i] !== undefined) out.push({ time: times[i], value: values[i] });
  return out;
}

/**
 * Candlestick chart with optional overlays and indicator panes.
 * Returns an API; call destroy() when the page unmounts.
 */
export function createPriceChart(container, { digits = 5 } = {}) {
  const chart = createChart(container, baseOptions({
    localization: { priceFormatter: (p) => p.toFixed(digits) },
  }));
  const candles = chart.addSeries(CandlestickSeries, {
    upColor: COLORS.up, downColor: COLORS.down, borderVisible: false,
    wickUpColor: COLORS.up, wickDownColor: COLORS.down,
    priceFormat: { type: "price", precision: digits, minMove: 1 / 10 ** digits },
  });
  const markers = createSeriesMarkers(candles, []);
  const overlays = new Map();

  return {
    chart,
    candles,
    setCandles(data) { candles.setData(data); },
    updateCandle(bar) { candles.update(bar); },
    /** Add or replace a line overlay. pane 0 is the price pane. */
    setLine(id, data, { color, width = 1, pane = 0, style = LineStyle.Solid, title = "" } = {}) {
      if (!overlays.has(id)) {
        overlays.set(id, chart.addSeries(LineSeries, {
          color, lineWidth: width, lineStyle: style, priceLineVisible: false, lastValueVisible: false,
          crosshairMarkerVisible: false, title,
        }, pane));
      }
      overlays.get(id).setData(data);
      return overlays.get(id);
    },
    setHistogram(id, data, { pane = 1 } = {}) {
      if (!overlays.has(id)) {
        overlays.set(id, chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, pane));
      }
      overlays.get(id).setData(data);
      return overlays.get(id);
    },
    removeOverlay(id) {
      if (overlays.has(id)) { chart.removeSeries(overlays.get(id)); overlays.delete(id); }
    },
    removeEmptyPanes() {
      const panes = chart.panes();
      for (let i = panes.length - 1; i > 0; i--) if (panes[i].getSeries().length === 0) chart.removePane(i);
    },
    setMarkers(list) { markers.setMarkers(list); },
    fit() { chart.timeScale().fitContent(); },
    destroy() { chart.remove(); },
  };
}

export function signalMarkers(signals) {
  return signals.map((s) => ({
    time: s.time,
    position: s.direction === "BUY" ? "belowBar" : "aboveBar",
    color: s.direction === "BUY" ? COLORS.up : COLORS.down,
    shape: s.direction === "BUY" ? "arrowUp" : "arrowDown",
    text: s.direction,
  }));
}

/** Area chart for equity and balance curves. */
export function createAreaChart(container, data, { color = COLORS.accent, precision = 2 } = {}) {
  const chart = createChart(container, baseOptions({ timeScale: { borderColor: COLORS.border, timeVisible: false } }));
  const series = chart.addSeries(AreaSeries, {
    lineColor: color, topColor: `${color}55`, bottomColor: `${color}05`, lineWidth: 2,
    priceFormat: { type: "price", precision, minMove: 1 / 10 ** precision },
  });
  series.setData(data);
  chart.timeScale().fitContent();
  return { chart, series, destroy: () => chart.remove() };
}

/** Histogram of signed values: green when positive, red when negative. */
export function createBarChart(container, data) {
  const chart = createChart(container, baseOptions({ timeScale: { borderColor: COLORS.border, timeVisible: false } }));
  const series = chart.addSeries(HistogramSeries, { priceFormat: { type: "price", precision: 2, minMove: 0.01 } });
  series.setData(data.map((d) => ({ ...d, color: d.value >= 0 ? COLORS.up : COLORS.down })));
  chart.timeScale().fitContent();
  return { chart, series, destroy: () => chart.remove() };
}
