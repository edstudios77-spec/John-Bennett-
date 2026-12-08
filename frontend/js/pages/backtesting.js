import { h, replace } from "../core/dom.js";
import { runBacktest } from "../core/backtest-preview.js";
import { fmtDate, fmtDateTime, fmtDuration, fmtMoney, fmtNumber, fmtPercent, fmtPrice, signClass } from "../core/format.js";
import { SAMPLE_NOW, SYMBOLS, SYMBOL_LIST, TIMEFRAMES, TIMEFRAME_SECONDS, generateCandles } from "../core/sample-data.js";
import { createAreaChart } from "../components/chart.js";
import { badge, card, directionBadge, emptyState, errorState, loadingState, notice, pageHeader, sampleBadge, stat, table } from "../components/ui.js";
import { getStrategies } from "../services/app-state.js";

const MAX_BARS = 5000;

export default {
  title: "Backtesting",
  render(root, { params }) {
    const strategies = getStrategies();
    const results = h("div", { class: "stack" });
    let chart = null;

    if (!strategies.length) {
      root.append(pageHeader("Backtesting"), card({ body: emptyState({ title: "No strategies to test", message: "Create a strategy first." }) }));
      return;
    }

    const initial = strategies.find((s) => s.id === params.strategy) ?? strategies[0];
    const f = {
      strategyId: initial.id, symbol: initial.symbol, timeframe: initial.timeframe,
      from: fmtDate((SAMPLE_NOW - 120 * 86400) * 1000), to: fmtDate(SAMPLE_NOW * 1000),
      capital: 10000, riskPercent: 1, spreadPoints: 10, slippagePoints: 2, commissionPerLot: 7,
    };
    const errorsEl = h("div", { class: "error-text", role: "alert" });

    const ctl = (label, key, type = "number", attrs = {}) => {
      const el = h("input", { class: "input", type, value: f[key], id: `bt-${key}`, ...attrs });
      el.addEventListener("input", () => { f[key] = type === "number" ? Number(el.value) : el.value; });
      return h("div", { class: "field" }, h("label", { for: el.id }, label), el);
    };
    const pick = (label, key, options, onChange) => {
      const el = h("select", { class: "select", id: `bt-${key}` }, options.map((o) => h("option", { value: o.value ?? o, selected: (o.value ?? o) === f[key] }, o.label ?? o)));
      el.addEventListener("change", () => { f[key] = el.value; onChange?.(el.value); });
      return h("div", { class: "field" }, h("label", { for: el.id }, label), el);
    };

    const symbolField = pick("Symbol", "symbol", SYMBOL_LIST);
    const tfField = pick("Timeframe", "timeframe", TIMEFRAMES);
    const strategyField = pick("Strategy", "strategyId", strategies.map((s) => ({ value: s.id, label: s.name })), (id) => {
      const s = strategies.find((x) => x.id === id);
      f.symbol = s.symbol; f.timeframe = s.timeframe;
      symbolField.querySelector("select").value = s.symbol;
      tfField.querySelector("select").value = s.timeframe;
    });

    function validate() {
      const e = [];
      const from = Date.parse(`${f.from}T00:00:00Z`);
      const to = Date.parse(`${f.to}T23:59:59Z`);
      if (!Number.isFinite(from) || !Number.isFinite(to) || from >= to) e.push("Choose a valid date range (start before end).");
      if (!(f.capital >= 100)) e.push("Starting capital must be at least 100.");
      if (!(f.riskPercent > 0 && f.riskPercent <= 10)) e.push("Risk per trade must be between 0 and 10%.");
      if (!(f.spreadPoints >= 0) || !(f.slippagePoints >= 0) || !(f.commissionPerLot >= 0)) e.push("Costs cannot be negative.");
      const bars = Math.floor((to - from) / 1000 / TIMEFRAME_SECONDS[f.timeframe]);
      if (bars > MAX_BARS) e.push(`That range is ${bars.toLocaleString()} ${f.timeframe} bars. The preview is limited to ${MAX_BARS.toLocaleString()}; shorten the range or use a higher timeframe.`);
      return { errors: e, from, to, bars };
    }

    function run() {
      const v = validate();
      errorsEl.textContent = v.errors.join(" ");
      if (v.errors.length) return;
      chart?.destroy(); chart = null;
      replace(results, card({ title: "Running backtest…", body: loadingState(4) }));
      setTimeout(() => {
        try {
          const strategy = strategies.find((s) => s.id === f.strategyId);
          const candles = generateCandles(f.symbol, f.timeframe, { count: v.bars, endTime: v.to / 1000 });
          if (candles.length < strategy.indicators.emaSlow + 10) {
            replace(results, errorState({ title: "Not enough history", message: `Only ${candles.length} bars in range; the slow EMA needs at least ${strategy.indicators.emaSlow + 10}.` }));
            return;
          }
          const res = runBacktest({ candles, spec: SYMBOLS[f.symbol], strategy, ...f });
          renderResults(res, strategy, candles);
        } catch (err) {
          replace(results, errorState({ title: "Backtest failed", message: err.message, onRetry: run }));
        }
      }, 50);
    }

    function renderResults(res, strategy, candles) {
      const s = res.stats;
      const d = SYMBOLS[f.symbol].digits;
      const chartEl = h("div", { class: "chart chart-md" });
      replace(results,
        h("div", { class: "toolbar", style: { marginBottom: "12px" } },
          badge("BACKTEST · SAMPLE DATA", "sample"),
          h("span", { class: "small muted" }, `${strategy.name} · ${f.symbol} ${f.timeframe} · ${candles.length} bars · ${fmtDate(candles[0].time)} → ${fmtDate(candles[candles.length - 1].time)}`)),
        h("div", { class: "grid grid-stats" },
          stat({ label: "Net profit", value: fmtMoney(s.netProfit, "USD", { sign: true }), valueClass: signClass(s.netProfit), sub: fmtPercent(s.returnPercent, 2, { sign: true }) }),
          stat({ label: "Total trades", value: String(s.totalTrades), sub: `${s.winningTrades} won · ${s.losingTrades} lost` }),
          stat({ label: "Win rate", value: fmtPercent(s.winRate) }),
          stat({ label: "Profit factor", value: s.profitFactor === null ? "—" : fmtNumber(s.profitFactor, 2) }),
          stat({ label: "Max drawdown", value: fmtMoney(-s.maxDrawdown), valueClass: "neg", sub: fmtPercent(-s.maxDrawdownPercent, 2) }),
          stat({ label: "Gross profit", value: fmtMoney(s.grossProfit), valueClass: "pos" }),
          stat({ label: "Gross loss", value: fmtMoney(s.grossLoss), valueClass: "neg" }),
          stat({ label: "Avg R per trade", value: fmtNumber(s.avgR, 2), valueClass: signClass(s.avgR) }),
          stat({ label: "Avg duration", value: fmtDuration(s.avgDurationSeconds) })),
        card({ title: "Equity curve", actions: sampleBadge("Backtest on sample data"), body: chartEl }),
        card({
          title: `Trades (${res.trades.length})`,
          flush: true,
          body: res.trades.length ? table({
            caption: "Backtest trades",
            columns: [
              { label: "Entry", render: (t) => h("span", { class: "small" }, fmtDateTime(t.entryTime)) },
              { label: "Side", render: (t) => directionBadge(t.direction) },
              { label: "Lots", num: true, render: (t) => fmtNumber(t.lots, 2) },
              { label: "Entry price", num: true, render: (t) => fmtPrice(t.entry, d) },
              { label: "Exit price", num: true, render: (t) => fmtPrice(t.exit, d) },
              { label: "Exit", render: (t) => badge(t.reason, t.reason === "TP" ? "positive" : t.reason === "SL" ? "negative" : "") },
              { label: "R", num: true, render: (t) => h("span", { class: signClass(t.rMultiple) }, fmtNumber(t.rMultiple, 2)) },
              { label: "Net", num: true, render: (t) => h("strong", { class: signClass(t.net) }, fmtMoney(t.net, "USD", { sign: true })) },
            ],
            rows: [...res.trades].reverse().slice(0, 200),
          }) : emptyState({ title: "No trades", message: "The strategy's entry conditions never triggered in this range." }),
          footer: res.trades.length > 200 ? "Showing the latest 200 trades." : null,
        }));
      chart = createAreaChart(chartEl, res.equityCurve, { color: s.netProfit >= 0 ? "#22c55e" : "#ef4444" });
    }

    root.append(
      pageHeader("Backtesting", "Test a strategy on historical data before it trades."),
      notice("sample",
        h("span", {}, h("strong", {}, "Preview backtester on sample data. "),
          "It supports the EMA-cross + RSI template using your strategy's EMA, RSI, stop-loss and take-profit settings. " +
          "Signals use closed candles and fill on the next bar's open, with spread, slippage and commission charged. " +
          "Full rule evaluation, real MT5 history, out-of-sample and walk-forward testing arrive in Phase 11. Past results never guarantee future returns."), "◆"),
      card({
        title: "Configuration",
        className: "",
        body: h("div", {},
          h("div", { class: "form-grid" },
            strategyField, symbolField, tfField,
            ctl("Start date", "from", "date"), ctl("End date", "to", "date"),
            ctl("Starting capital (USD)", "capital", "number", { min: "100", step: "100" }),
            ctl("Risk per trade (%)", "riskPercent", "number", { min: "0.1", max: "10", step: "0.1" }),
            ctl("Spread (points)", "spreadPoints", "number", { min: "0", step: "1" }),
            ctl("Slippage (points)", "slippagePoints", "number", { min: "0", step: "1" }),
            ctl("Commission per lot (USD)", "commissionPerLot", "number", { min: "0", step: "0.5" })),
          errorsEl,
          h("div", { class: "form-actions" }, h("button", { class: "btn primary", type: "button", onClick: run }, "Run backtest"))),
      }),
      h("div", { style: { marginTop: "16px" } }, results));

    replace(results, card({ body: emptyState({ title: "No results yet", message: "Configure the test and select Run backtest." }) }));
    return () => chart?.destroy();
  },
};
