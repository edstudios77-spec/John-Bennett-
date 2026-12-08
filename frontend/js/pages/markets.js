import { h, replace } from "../core/dom.js";
import { fmtNumber, fmtPercent, fmtPrice, signClass } from "../core/format.js";
import { bollinger, ema, macd, rsi } from "../core/indicators.js";
import {
  SYMBOLS, SYMBOL_LIST, TIMEFRAMES, crossSignals, generateCandles, simulateTick, tickValueUsd, watchlist,
} from "../core/sample-data.js";
import { COLORS, createPriceChart, signalMarkers, toLineData } from "../components/chart.js";
import { badge, card, kv, notice, pageHeader, sampleBadge, segmented, select } from "../components/ui.js";
import { getSettings, store } from "../services/app-state.js";

const INDICATORS = [
  { id: "ema9", label: "EMA 9", color: COLORS.ema9 },
  { id: "ema20", label: "EMA 20", color: COLORS.ema20 },
  { id: "ema50", label: "EMA 50", color: COLORS.ema50 },
  { id: "ema200", label: "EMA 200", color: COLORS.ema200 },
  { id: "bb", label: "Bollinger", color: COLORS.bb },
  { id: "rsi", label: "RSI pane" },
  { id: "macd", label: "MACD pane" },
  { id: "signals", label: "Signals" },
];
const DEFAULT_ON = ["ema20", "ema50", "signals"];

export default {
  title: "Live Markets",
  render(root, { params, navigate }) {
    const settings = getSettings();
    let symbol = SYMBOLS[params.symbol] ? params.symbol : settings.defaultSymbol;
    let timeframe = TIMEFRAMES.includes(params.tf) ? params.tf : settings.defaultTimeframe;
    const enabled = new Set(store.get("marketIndicators", DEFAULT_ON));
    let quotes = watchlist();
    let candles = [];
    let chart = null;

    // ---------- Watchlist ----------
    const watchBody = h("tbody");
    const renderWatchlist = () => {
      replace(watchBody, quotes.map((q) => {
        const row = h("tr", {
          class: `clickable watch-row ${q.direction ?? ""} ${q.symbol === symbol ? "selected" : ""}`,
          tabindex: "0",
          onClick: () => selectSymbol(q.symbol),
          onKeydown: (e) => { if (e.key === "Enter") selectSymbol(q.symbol); },
        },
        h("td", {}, h("div", { class: "watch-symbol" }, q.symbol), h("div", { class: "watch-name" }, SYMBOLS[q.symbol].name)),
        h("td", { class: "num mono bid" }, fmtPrice(q.bid, q.digits)),
        h("td", { class: "num mono" }, fmtPrice(q.ask, q.digits)),
        h("td", { class: `num mono ${signClass(q.change)}` }, fmtPercent(q.changePercent, 2, { sign: true })));
        return row;
      }));
    };
    const watchCard = card({
      title: "Watchlist",
      actions: sampleBadge("Simulated ticks"),
      flush: true,
      body: h("div", { class: "table-wrap" }, h("table", { class: "table compact" },
        h("caption", { class: "visually-hidden" }, "Market watchlist"),
        h("thead", {}, h("tr", {}, h("th", {}, "Symbol"), h("th", { class: "num" }, "Bid"), h("th", { class: "num" }, "Ask"), h("th", { class: "num" }, "Chg"))),
        watchBody)),
    });

    // ---------- Chart toolbar ----------
    const legend = h("div", { class: "chart-legend" });
    const chartEl = h("div", { class: "chart chart-main" });
    const chartWrap = h("div", { style: { position: "relative" } }, legend, chartEl);

    const symbolSelect = select({ options: SYMBOL_LIST, value: symbol, label: "Symbol", className: "select inline", onChange: (v) => selectSymbol(v) });
    const tfControl = segmented({
      options: TIMEFRAMES.map((t) => ({ value: t })), value: timeframe, label: "Timeframe",
      onChange: (v) => { timeframe = v; syncUrl(); loadChart(); },
    });
    const indicatorChecks = h("div", { class: "toolbar" }, INDICATORS.map((ind) => {
      const input = h("input", { type: "checkbox", checked: enabled.has(ind.id) });
      input.addEventListener("change", () => {
        if (input.checked) enabled.add(ind.id); else enabled.delete(ind.id);
        store.set("marketIndicators", [...enabled]);
        applyIndicators();
      });
      return h("label", { class: "check small" }, input,
        ind.color ? h("span", { class: "swatch", style: { display: "inline-block", width: "10px", height: "3px", background: ind.color } }) : null,
        ind.label);
    }));

    const chartCard = card({
      title: h("div", { class: "toolbar" }, symbolSelect, tfControl),
      actions: sampleBadge(),
      body: h("div", { style: { display: "grid", gap: "12px" } }, indicatorChecks, chartWrap),
      footer: "Signals mark EMA 20/50 crosses, confirmed on candle close. Sample candles are generated, not market data.",
    });

    // ---------- Ticket + spec ----------
    const ticketBody = h("div");
    const specBody = h("div");
    const renderSide = () => {
      const q = quotes.find((x) => x.symbol === symbol);
      const spec = SYMBOLS[symbol];
      replace(ticketBody,
        h("div", { class: "ticket" },
          h("button", { class: "btn sell", type: "button", disabled: true, title: "Order execution arrives in Phase 10" }, "SELL", h("small", {}, fmtPrice(q.bid, q.digits))),
          h("button", { class: "btn buy", type: "button", disabled: true, title: "Order execution arrives in Phase 10" }, "BUY", h("small", {}, fmtPrice(q.ask, q.digits)))),
        h("p", { class: "small muted", style: { margin: "12px 0 0" } },
          `Spread ${fmtNumber((q.ask - q.bid) / spec.tickSize, 0)} points. Trading is disabled: order execution arrives in Phase 10 and always passes the risk manager.`));
      replace(specBody, kv([
        ["Description", spec.name],
        ["Digits", String(spec.digits)],
        ["Tick size", String(spec.tickSize)],
        ["Contract size", fmtNumber(spec.contractSize, 0)],
        ["Tick value (1 lot)", `$${fmtNumber(tickValueUsd(symbol, q.bid), 4)}`],
        ["Day range", `${fmtPrice(q.low, q.digits)} – ${fmtPrice(q.high, q.digits)}`],
      ]));
    };

    root.append(
      pageHeader("Live Markets", "Charts, watchlist and indicator overlays."),
      notice("sample", "Prices on this page are simulated. Live quotes from MT5 replace them in Phase 5.", "◆"),
      h("div", { class: "grid grid-side-main", style: { marginTop: "16px" } },
        h("div", { class: "grid", style: { alignContent: "start" } },
          watchCard,
          card({ title: "Order ticket", actions: badge("Disabled", "warning"), body: ticketBody }),
          card({ title: "Symbol specification", actions: sampleBadge(), body: specBody })),
        chartCard));

    // ---------- Chart logic ----------
    function syncUrl() {
      const hash = `#/markets?symbol=${symbol}&tf=${timeframe}`;
      if (location.hash !== hash) history.replaceState(null, "", hash);
    }

    function selectSymbol(s) {
      if (s === symbol) return;
      symbol = s;
      symbolSelect.value = s;
      syncUrl();
      renderWatchlist();
      renderSide();
      loadChart();
    }

    function applyIndicators() {
      if (!chart) return;
      const times = candles.map((c) => c.time);
      const closes = candles.map((c) => c.close);
      for (const [id, period] of [["ema9", 9], ["ema20", 20], ["ema50", 50], ["ema200", 200]]) {
        if (enabled.has(id)) chart.setLine(id, toLineData(times, ema(closes, period)), { color: COLORS[id], width: id === "ema200" ? 2 : 1 });
        else chart.removeOverlay(id);
      }
      if (enabled.has("bb")) {
        const bb = bollinger(closes);
        chart.setLine("bbU", toLineData(times, bb.upper), { color: COLORS.bb, style: 2 });
        chart.setLine("bbM", toLineData(times, bb.middle), { color: COLORS.bb, style: 1 });
        chart.setLine("bbL", toLineData(times, bb.lower), { color: COLORS.bb, style: 2 });
      } else ["bbU", "bbM", "bbL"].forEach((id) => chart.removeOverlay(id));

      // Indicator panes: remove both, then re-add so pane order is stable.
      ["rsi", "rsi70", "rsi30", "macdH", "macdL", "macdS"].forEach((id) => chart.removeOverlay(id));
      chart.removeEmptyPanes();
      let pane = 1;
      if (enabled.has("rsi")) {
        const r = rsi(closes, 14);
        chart.setLine("rsi", toLineData(times, r), { color: COLORS.ema9, pane, title: "RSI 14" });
        chart.setLine("rsi70", times.map((t) => ({ time: t, value: 70 })), { color: COLORS.bb, pane, style: 2 });
        chart.setLine("rsi30", times.map((t) => ({ time: t, value: 30 })), { color: COLORS.bb, pane, style: 2 });
        pane += 1;
      }
      if (enabled.has("macd")) {
        const m = macd(closes);
        chart.setHistogram("macdH", toLineData(times, m.histogram).map((d) => ({ ...d, color: d.value >= 0 ? `${COLORS.up}99` : `${COLORS.down}99` })), { pane });
        chart.setLine("macdL", toLineData(times, m.line), { color: COLORS.ema20, pane, title: "MACD" });
        chart.setLine("macdS", toLineData(times, m.signal), { color: COLORS.ema9, pane });
      }
      const panes = chart.chart.panes();
      for (let i = 1; i < panes.length; i++) panes[i].setHeight(110);
      chartEl.classList.toggle("with-panes", enabled.has("rsi") || enabled.has("macd"));

      chart.setMarkers(enabled.has("signals") ? signalMarkers(crossSignals(candles)) : []);
    }

    function updateLegend(bar) {
      const d = SYMBOLS[symbol].digits;
      if (!bar) bar = candles[candles.length - 1];
      replace(legend,
        h("span", {}, h("strong", {}, `${symbol} · ${timeframe}`)),
        h("span", {}, `O ${fmtPrice(bar.open, d)}`), h("span", {}, `H ${fmtPrice(bar.high, d)}`),
        h("span", {}, `L ${fmtPrice(bar.low, d)}`),
        h("span", { class: bar.close >= bar.open ? "pos" : "neg" }, `C ${fmtPrice(bar.close, d)}`));
    }

    function loadChart() {
      chart?.destroy();
      candles = generateCandles(symbol, timeframe, { count: 400 });
      chart = createPriceChart(chartEl, { digits: SYMBOLS[symbol].digits });
      chart.setCandles(candles);
      applyIndicators();
      chart.fit();
      updateLegend();
      chart.chart.subscribeCrosshairMove((p) => {
        const bar = p?.seriesData?.get(chart.candles);
        updateLegend(bar && bar.open !== undefined ? bar : null);
      });
    }

    // ---------- Simulated ticks ----------
    let tickTimer = null;
    if (settings.simulateTicks) {
      tickTimer = setInterval(() => {
        quotes = quotes.map((q) => simulateTick(q));
        renderWatchlist();
        renderSide();
        const q = quotes.find((x) => x.symbol === symbol);
        const lastBar = candles[candles.length - 1];
        if (lastBar && chart) {
          const bar = { ...lastBar, close: q.bid, high: Math.max(lastBar.high, q.bid), low: Math.min(lastBar.low, q.bid) };
          candles[candles.length - 1] = bar;
          chart.updateCandle(bar);
          updateLegend();
        }
      }, 1500);
    }

    renderWatchlist();
    renderSide();
    loadChart();

    return () => { clearInterval(tickTimer); chart?.destroy(); };
  },
};
