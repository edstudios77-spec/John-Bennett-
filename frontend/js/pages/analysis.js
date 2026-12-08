import { h, replace } from "../core/dom.js";
import { fmtDateTime, fmtNumber, fmtPrice } from "../core/format.js";
import { analyse } from "../core/analysis-preview.js";
import { SYMBOLS, SYMBOL_LIST, TIMEFRAMES, generateCandles } from "../core/sample-data.js";
import { badge, card, errorState, kv, loadingState, meter, notice, pageHeader, sampleBadge, select, table } from "../components/ui.js";
import { getSettings } from "../services/app-state.js";

const trendBadge = (t) => badge(t, t === "BULLISH" ? "positive" : t === "BEARISH" ? "negative" : "warning");
const riskBadge = (r) => badge(r, r === "LOW" ? "positive" : r === "MEDIUM" ? "warning" : "negative");

export default {
  title: "AI Market Analysis",
  render(root, { params }) {
    const settings = getSettings();
    let symbol = SYMBOLS[params.symbol] ? params.symbol : settings.defaultSymbol;
    let timeframe = TIMEFRAMES.includes(params.tf) ? params.tf : settings.defaultTimeframe;
    const output = h("div");
    let timer = null;

    const run = () => {
      replace(output, card({ title: "Analysing…", body: loadingState(5) }));
      clearTimeout(timer);
      // Short delay so the loading state is visible; Phase 8 replaces this with an API call.
      timer = setTimeout(() => {
        const candles = generateCandles(symbol, timeframe, { count: 400 });
        const result = analyse(candles, { symbol, timeframe });
        if (!result.ok) { replace(output, errorState({ title: "Analysis unavailable", message: result.error, onRetry: run })); return; }
        const mtf = ["M15", "H1", "H4", "D1"].map((tf) => ({ tf, r: analyse(generateCandles(symbol, tf, { count: 400 }), { symbol, timeframe: tf }) }));
        replace(output, renderResult(result, mtf));
      }, 250);
    };

    root.append(
      pageHeader("AI Market Analysis", "Trend, momentum, signals and risk for a symbol.", [
        select({ options: SYMBOL_LIST, value: symbol, label: "Symbol", className: "select inline", onChange: (v) => { symbol = v; run(); } }),
        select({ options: TIMEFRAMES, value: timeframe, label: "Timeframe", className: "select inline", onChange: (v) => { timeframe = v; run(); } }),
        h("button", { class: "btn primary", type: "button", onClick: run }, "Run analysis"),
      ]),
      notice("sample",
        "Preview only: this page runs simple rule-based checks on sample candles. The AI engine (Phase 8) will add model-based analysis on real MT5 data. " +
        "AI output is advisory and can never bypass the risk manager.", "◆"),
      h("div", { style: { marginTop: "16px" } }, output));

    run();
    return () => clearTimeout(timer);

    function renderResult(r, mtf) {
      const v = r.values;
      const d = SYMBOLS[symbol].digits;
      const signalCard = card({
        title: "Signal",
        actions: [sampleBadge(), badge("Rule-based preview", "accent")],
        body: h("div", {},
          h("div", { class: "signal-hero" },
            h("div", { class: `signal-direction ${r.signal}` }, r.signal),
            h("div", { class: "confidence" },
              meter({ label: "Rule agreement score", value: r.confidence, max: 100, display: `${r.confidence}/100`, thresholds: [2, 2] }),
              h("div", { class: "small faint", style: { marginTop: "6px" } }, "Share of preview rules that agree. Not a calibrated probability."))),
          h("p", { style: { marginBottom: 0 } }, r.explanation)),
        footer: `${symbol} · ${timeframe} · last candle ${fmtDateTime(r.analysedAt)}`,
      });

      const summaryCard = card({
        title: "Market state",
        body: kv([
          ["Trend", trendBadge(r.trend)],
          ["Condition", badge(r.condition, "accent")],
          ["Risk level", riskBadge(r.riskLevel)],
          ["Price", fmtPrice(v.price, d)],
          ["ATR 14", `${fmtPrice(v.atr, d)} (${fmtNumber(v.atrPercent, 2)}%)`],
        ]),
      });

      const list = (items, empty) => items.length ? h("ul", { class: "bullets" }, items.map((t) => h("li", {}, t))) : h("p", { class: "muted small" }, empty);
      const evidenceCard = card({
        title: "Evidence",
        body: h("div", {},
          h("div", { class: "evidence" }, h("h3", { class: "pos" }, `Bullish (${r.bullish.length})`), list(r.bullish, "None.")),
          h("div", { class: "evidence" }, h("h3", { class: "neg" }, `Bearish (${r.bearish.length})`), list(r.bearish, "None.")),
          h("div", { class: "evidence" }, h("h3", { class: "warn" }, `Conflicting (${r.conflicts.length})`), list(r.conflicts, "No conflicting readings."))),
      });

      const readings = [
        ["EMA 9", fmtPrice(v.ema9, d), v.price > v.ema9 ? "Price above" : "Price below"],
        ["EMA 20", fmtPrice(v.ema20, d), v.ema20 > v.ema20Prev ? "Rising" : "Falling"],
        ["EMA 50", fmtPrice(v.ema50, d), v.ema20 > v.ema50 ? "Below EMA 20" : "Above EMA 20"],
        ["EMA 200", fmtPrice(v.ema200, d), v.price > v.ema200 ? "Price above" : "Price below"],
        ["RSI 14", fmtNumber(v.rsi, 1), v.rsi > 70 ? "Overbought" : v.rsi < 30 ? "Oversold" : v.rsi > 50 ? "Bullish" : "Bearish"],
        ["MACD", fmtNumber(v.macd, d), v.macdHist > 0 ? "Above signal" : "Below signal"],
        ["MACD signal", fmtNumber(v.macdSignal, d), ""],
        ["BB upper", fmtPrice(v.bbUpper, d), ""],
        ["BB lower", fmtPrice(v.bbLower, d), `Width ${fmtNumber(v.bbWidthPercent, 2)}%`],
      ];
      const readingsCard = card({
        title: "Indicator readings",
        flush: true,
        body: table({
          caption: "Indicator readings",
          columns: [{ label: "Indicator", render: (x) => x[0] }, { label: "Value", num: true, render: (x) => h("span", { class: "mono" }, x[1]) }, { label: "Reading", render: (x) => h("span", { class: "muted" }, x[2]) }],
          rows: readings,
        }),
      });

      const mtfCard = card({
        title: "Multi-timeframe",
        flush: true,
        body: table({
          caption: "Multi-timeframe trend",
          columns: [
            { label: "Timeframe", render: (x) => h("strong", {}, x.tf) },
            { label: "Trend", render: (x) => x.r.ok ? trendBadge(x.r.trend) : "—" },
            { label: "Condition", render: (x) => x.r.ok ? x.r.condition : "—" },
            { label: "RSI", num: true, render: (x) => x.r.ok ? fmtNumber(x.r.values.rsi, 1) : "—" },
            { label: "Signal", render: (x) => x.r.ok ? x.r.signal : "—" },
          ],
          rows: mtf,
        }),
      });

      const riskCard = card({ title: "Risk observations", actions: riskBadge(r.riskLevel), body: list(r.risk, "") });

      return h("div", { class: "stack" },
        h("div", { class: "grid grid-main-side" }, signalCard, summaryCard),
        h("div", { class: "grid grid-3" }, evidenceCard, readingsCard, h("div", { class: "grid", style: { alignContent: "start" } }, mtfCard, riskCard)));
    }
  },
};
