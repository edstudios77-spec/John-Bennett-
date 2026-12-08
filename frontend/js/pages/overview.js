import { h, replace } from "../core/dom.js";
import { fmtDateTime, fmtMoney, fmtNumber, fmtPercent, fmtPrice, signClass } from "../core/format.js";
import { accountSummary, openPositions, performanceStats, recentSignals } from "../core/sample-data.js";
import { createAreaChart } from "../components/chart.js";
import { badge, card, directionBadge, kv, pageHeader, sampleBadge, stat, table } from "../components/ui.js";
import { api, checkHealth, subscribeHealth } from "../services/health.js";

export default {
  title: "Overview",
  render(root, { navigate }) {
    const acc = accountSummary();
    const perf = performanceStats();
    const positions = openPositions();
    const signals = recentSignals().slice(0, 6);

    const kpis = h("div", { class: "grid grid-stats" },
      stat({ label: "Balance", value: fmtMoney(acc.balance), tag: sampleBadge("Sample") }),
      stat({ label: "Equity", value: fmtMoney(acc.equity), tag: sampleBadge("Sample") }),
      stat({ label: "Free margin", value: fmtMoney(acc.freeMargin), sub: `Margin level ${fmtNumber(acc.marginLevel, 0)}%` }),
      stat({ label: "Used margin", value: fmtMoney(acc.margin) }),
      stat({ label: "Floating P/L", value: fmtMoney(acc.floating, "USD", { sign: true }), valueClass: signClass(acc.floating) }),
      stat({ label: "Daily P/L", value: fmtMoney(acc.dailyPnl, "USD", { sign: true }), valueClass: signClass(acc.dailyPnl) }),
      stat({ label: "Total trades", value: String(acc.totalTrades), sub: "Closed, all time" }),
      stat({ label: "Win rate", value: fmtPercent(acc.winRate), sub: `PF ${fmtNumber(perf.profitFactor, 2)}` }),
      stat({ label: "Active positions", value: String(acc.activePositions) }),
      stat({
        label: "MT5 connection",
        value: "Offline",
        valueClass: "neg",
        sub: "Real status. MT5 integration arrives in Phase 5",
        title: "This value is real: no MT5 terminal is connected yet.",
      }));

    const chartEl = h("div", { class: "chart chart-md" });
    const equityCard = card({
      title: "Equity curve",
      actions: [sampleBadge(), h("button", { class: "btn sm", type: "button", onClick: () => navigate("performance") }, "Analytics →")],
      body: chartEl,
    });

    const healthBody = h("div");
    const unsubscribe = subscribeHealth((s) => {
      const statusBadge = s.status === "ok" ? badge("Connected", "positive", { dot: true })
        : s.status === "error" ? badge("Unreachable", "negative", { dot: true }) : badge("Checking…", "warning", { dot: true });
      replace(healthBody, kv([
        ["Backend API", statusBadge],
        ["Endpoint", h("span", { class: "small" }, api.baseUrl)],
        ["Environment", s.health?.environment ?? "—"],
        ["Live trading", s.health ? (s.health.live_trading_enabled ? badge("ENABLED", "negative") : badge("Disabled", "positive")) : "—"],
        ["Latency", s.latencyMs !== null ? `${s.latencyMs} ms` : "—"],
        ["MT5 terminal", badge("Not connected", "negative", { dot: true })],
      ]));
    });

    const systemCard = card({
      title: "System status",
      actions: h("button", { class: "btn sm", type: "button", onClick: checkHealth }, "Refresh"),
      body: healthBody,
      footer: "Backend status is live. MT5 status is real (not connected).",
    });

    const accountCard = card({
      title: "Account",
      actions: sampleBadge(),
      body: kv([
        ["Login", acc.login], ["Server", h("span", { class: "small" }, acc.server)], ["Type", badge(acc.type, "accent")],
        ["Currency", acc.currency], ["Leverage", `1:${acc.leverage}`],
      ]),
    });

    const positionsCard = card({
      title: "Open positions",
      actions: [sampleBadge(), h("button", { class: "btn sm", type: "button", onClick: () => navigate("trades") }, "All trades →")],
      flush: true,
      body: table({
        caption: "Open positions",
        empty: "No open positions",
        columns: [
          { label: "Symbol", render: (p) => h("strong", {}, p.symbol) },
          { label: "Side", render: (p) => directionBadge(p.direction) },
          { label: "Lots", num: true, render: (p) => fmtNumber(p.lots, 2) },
          { label: "Entry", num: true, render: (p) => fmtPrice(p.entry, p.digits) },
          { label: "Current", num: true, render: (p) => fmtPrice(p.current, p.digits) },
          { label: "P/L", num: true, render: (p) => h("span", { class: signClass(p.profit) }, fmtMoney(p.profit, "USD", { sign: true })) },
        ],
        rows: positions,
      }),
    });

    const signalsCard = card({
      title: "Recent signals",
      actions: [sampleBadge(), h("button", { class: "btn sm", type: "button", onClick: () => navigate("analysis") }, "Analysis →")],
      flush: true,
      body: signals.length
        ? h("ul", { class: "list" }, signals.map((s) =>
            h("li", { class: "list-item" },
              directionBadge(s.direction),
              h("div", { class: "list-item-main" },
                h("div", { class: "list-item-title" }, `${s.symbol} · ${s.timeframe}`),
                h("div", { class: "list-item-meta" }, s.reason)),
              h("div", { class: "small muted mono list-item-time" }, fmtDateTime(s.time)))))
        : h("div", { class: "state" }, "No signals"),
    });

    root.append(
      pageHeader("Overview", "Account summary, open risk and recent activity."),
      kpis,
      h("div", { class: "grid grid-main-side" }, equityCard, h("div", { class: "grid" }, systemCard, accountCard)),
      h("div", { class: "grid grid-2" }, positionsCard, signalsCard));

    const chart = createAreaChart(chartEl, perf.equityCurve);
    return () => { unsubscribe(); chart.destroy(); };
  },
};
