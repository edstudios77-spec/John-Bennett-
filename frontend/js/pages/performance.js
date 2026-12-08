import { h, replace } from "../core/dom.js";
import { fmtDuration, fmtMoney, fmtNumber, fmtPercent, signClass } from "../core/format.js";
import { SAMPLE_NOW, bySymbol, monthlyPnl, performanceStats, tradeHistory } from "../core/sample-data.js";
import { createAreaChart, createBarChart } from "../components/chart.js";
import { card, pageHeader, sampleBadge, segmented, stat, table } from "../components/ui.js";

const RANGES = [{ value: "30", label: "30D" }, { value: "60", label: "60D" }, { value: "all", label: "All" }];

export function rDistribution(trades) {
  const buckets = [
    { label: "< -1R", test: (r) => r < -1 }, { label: "-1R to 0", test: (r) => r >= -1 && r < 0 },
    { label: "0 to 1R", test: (r) => r >= 0 && r < 1 }, { label: "1R to 2R", test: (r) => r >= 1 && r < 2 },
    { label: "≥ 2R", test: (r) => r >= 2 },
  ];
  return buckets.map((b) => ({ label: b.label, count: trades.filter((t) => b.test(t.rMultiple)).length }));
}

export default {
  title: "Performance Analytics",
  render(root) {
    let range = "all";
    const body = h("div", { class: "stack" });
    let charts = [];

    const destroyCharts = () => { charts.forEach((c) => c.destroy()); charts = []; };

    function render() {
      destroyCharts();
      const all = tradeHistory();
      const trades = range === "all" ? all : all.filter((t) => t.closeTime >= SAMPLE_NOW - Number(range) * 86400);
      const s = performanceStats(trades);
      const equityEl = h("div", { class: "chart chart-md" });
      const monthlyEl = h("div", { class: "chart chart-sm" });
      const strategies = Object.values(trades.reduce((m, t) => {
        const x = m[t.strategy] ?? { name: t.strategy, trades: 0, wins: 0, net: 0 };
        x.trades += 1; if (t.net > 0) x.wins += 1; x.net += t.net;
        m[t.strategy] = x; return m;
      }, {})).sort((a, b) => b.net - a.net);
      const dist = rDistribution(trades);
      const maxCount = Math.max(1, ...dist.map((d) => d.count));

      replace(body,
        h("div", { class: "grid grid-stats" },
          stat({ label: "Net profit", value: fmtMoney(s.netProfit, "USD", { sign: true }), valueClass: signClass(s.netProfit), tag: sampleBadge("Sample") }),
          stat({ label: "Win rate", value: fmtPercent(s.winRate), sub: `${s.winningTrades}W / ${s.losingTrades}L` }),
          stat({ label: "Profit factor", value: s.profitFactor === null ? "—" : fmtNumber(s.profitFactor, 2) }),
          stat({ label: "Max drawdown", value: fmtPercent(-s.maxDrawdownPercent, 2), valueClass: "neg", sub: fmtMoney(-s.maxDrawdown) }),
          stat({ label: "Avg R", value: fmtNumber(s.avgR, 2), valueClass: signClass(s.avgR) }),
          stat({ label: "Avg win", value: fmtMoney(s.avgWin), valueClass: "pos" }),
          stat({ label: "Avg loss", value: fmtMoney(s.avgLoss), valueClass: "neg" }),
          stat({ label: "Avg duration", value: fmtDuration(s.avgDurationSeconds) })),
        h("div", { class: "grid grid-main-side" },
          card({ title: "Equity curve", actions: sampleBadge(), body: equityEl }),
          card({
            title: "R-multiple distribution",
            body: h("div", {}, dist.map((d) => h("div", { class: "meter-row" },
              h("div", { class: "meter-head" }, h("span", {}, d.label), h("span", { class: "mono muted" }, String(d.count))),
              h("div", { class: "meter" }, h("div", { class: `meter-fill ${d.label.startsWith("-") || d.label.startsWith("<") ? "negative" : "positive"}`, style: { width: `${(d.count / maxCount) * 100}%` } }))))),
          })),
        card({ title: "Monthly net P/L", actions: sampleBadge(), body: monthlyEl }),
        h("div", { class: "grid grid-2" },
          card({
            title: "By symbol", flush: true,
            body: table({
              caption: "Performance by symbol",
              columns: [
                { label: "Symbol", render: (x) => h("strong", {}, x.symbol) },
                { label: "Trades", num: true, key: "trades" },
                { label: "Win rate", num: true, render: (x) => fmtPercent(x.winRate) },
                { label: "Net", num: true, render: (x) => h("span", { class: signClass(x.net) }, fmtMoney(x.net, "USD", { sign: true })) },
              ],
              rows: bySymbol(trades),
            }),
          }),
          card({
            title: "By strategy", flush: true,
            body: table({
              caption: "Performance by strategy",
              columns: [
                { label: "Strategy", render: (x) => h("strong", {}, x.name) },
                { label: "Trades", num: true, key: "trades" },
                { label: "Win rate", num: true, render: (x) => fmtPercent((x.wins / x.trades) * 100) },
                { label: "Net", num: true, render: (x) => h("span", { class: signClass(x.net) }, fmtMoney(x.net, "USD", { sign: true })) },
              ],
              rows: strategies,
            }),
          })));

      if (trades.length) {
        charts.push(createAreaChart(equityEl, s.equityCurve));
        charts.push(createBarChart(monthlyEl, monthlyPnl(trades).map((m) => ({ time: `${m.month}-01`, value: m.net }))));
      } else {
        replace(equityEl, h("div", { class: "state" }, "No trades in this range"));
      }
    }

    root.append(
      pageHeader("Performance Analytics", "Results of closed trades. Sample results are never mixed with backtests or live results.", [
        segmented({ options: RANGES, value: range, label: "Date range", onChange: (v) => { range = v; render(); } }),
      ]),
      body);
    render();
    return destroyCharts;
  },
};
