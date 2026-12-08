import { h, replace } from "../core/dom.js";
import { toCsv, downloadText } from "../core/csv.js";
import { fmtDate, fmtDateTime, fmtDuration, fmtMoney, fmtNumber, fmtPercent, fmtPrice, signClass } from "../core/format.js";
import { SYMBOL_LIST, tradeHistory } from "../core/sample-data.js";
import { badge, card, directionBadge, pageHeader, sampleBadge, stat, table, toast } from "../components/ui.js";

const PAGE_SIZE = 20;

export function filterTrades(trades, f) {
  const from = f.from ? Date.parse(`${f.from}T00:00:00Z`) / 1000 : -Infinity;
  const to = f.to ? Date.parse(`${f.to}T23:59:59Z`) / 1000 : Infinity;
  return trades.filter((t) =>
    (!f.symbol || t.symbol === f.symbol) &&
    (!f.direction || t.direction === f.direction) &&
    (!f.result || (f.result === "win" ? t.net > 0 : t.net <= 0)) &&
    (!f.strategy || t.strategy === f.strategy) &&
    t.closeTime >= from && t.closeTime <= to);
}

export default {
  title: "Trade History",
  render(root) {
    const all = tradeHistory();
    const strategies = [...new Set(all.map((t) => t.strategy))].sort();
    const f = { symbol: "", direction: "", result: "", strategy: "", from: "", to: "" };
    let page = 1;
    const statsEl = h("div", { class: "grid grid-stats" });
    const tableEl = h("div");
    const pagerEl = h("div", { class: "pagination" });

    const sel = (key, label, options) => {
      const el = h("select", { class: "select inline", "aria-label": label },
        h("option", { value: "" }, `All ${label.toLowerCase()}`), options.map((o) => h("option", { value: o.value ?? o }, o.label ?? o)));
      el.addEventListener("change", () => { f[key] = el.value; page = 1; render(); });
      return el;
    };
    const date = (key, label) => {
      const el = h("input", { class: "input", type: "date", "aria-label": label, style: { width: "auto" } });
      el.addEventListener("change", () => { f[key] = el.value; page = 1; render(); });
      return el;
    };
    const filters = h("div", { class: "toolbar" },
      sel("symbol", "Symbols", SYMBOL_LIST),
      sel("direction", "Directions", ["BUY", "SELL"]),
      sel("result", "Results", [{ value: "win", label: "Winners" }, { value: "loss", label: "Losers" }]),
      sel("strategy", "Strategies", strategies),
      date("from", "From date"), h("span", { class: "muted" }, "to"), date("to", "To date"),
      h("button", { class: "btn sm ghost", type: "button", onClick: () => {
        Object.keys(f).forEach((k) => (f[k] = ""));
        filters.querySelectorAll("select, input").forEach((el) => (el.value = ""));
        page = 1; render();
      } }, "Reset"));

    const exportCsv = () => {
      const rows = filterTrades(all, f);
      if (!rows.length) { toast("Nothing to export", "warning"); return; }
      const csv = toCsv(rows, [
        { label: "source", key: "source" }, { label: "ticket", key: "ticket" }, { label: "symbol", key: "symbol" },
        { label: "direction", key: "direction" }, { label: "lots", key: "lots" }, { label: "entry", key: "entry" }, { label: "exit", key: "exit" },
        { label: "open_time_utc", value: (t) => new Date(t.openTime * 1000).toISOString() },
        { label: "close_time_utc", value: (t) => new Date(t.closeTime * 1000).toISOString() },
        { label: "profit", key: "profit" }, { label: "commission", key: "commission" }, { label: "swap", key: "swap" }, { label: "net", key: "net" },
        { label: "r_multiple", key: "rMultiple" }, { label: "exit_reason", key: "exitReason" }, { label: "strategy", key: "strategy" },
      ]);
      downloadText(`trade-history-SAMPLE-${fmtDate(Date.now())}.csv`, csv);
      toast(`Exported ${rows.length} trades`, "success");
    };

    function render() {
      const rows = filterTrades(all, f);
      const wins = rows.filter((t) => t.net > 0).length;
      const net = rows.reduce((a, t) => a + t.net, 0);
      replace(statsEl,
        stat({ label: "Trades", value: String(rows.length), tag: sampleBadge("Sample") }),
        stat({ label: "Win rate", value: rows.length ? fmtPercent((wins / rows.length) * 100) : "—" }),
        stat({ label: "Net P/L", value: fmtMoney(net, "USD", { sign: true }), valueClass: signClass(net) }),
        stat({ label: "Average trade", value: rows.length ? fmtMoney(net / rows.length, "USD", { sign: true }) : "—" }));

      const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
      page = Math.min(page, pages);
      const slice = rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
      replace(tableEl, table({
        caption: "Closed trades",
        empty: "No trades match these filters",
        columns: [
          { label: "Closed", render: (t) => h("span", { class: "small" }, fmtDateTime(t.closeTime)) },
          { label: "Symbol", render: (t) => h("strong", {}, t.symbol) },
          { label: "Side", render: (t) => directionBadge(t.direction) },
          { label: "Lots", num: true, render: (t) => fmtNumber(t.lots, 2) },
          { label: "Entry", num: true, render: (t) => fmtPrice(t.entry, t.digits) },
          { label: "Exit", num: true, render: (t) => fmtPrice(t.exit, t.digits) },
          { label: "Duration", num: true, render: (t) => fmtDuration(t.closeTime - t.openTime) },
          { label: "R", num: true, render: (t) => h("span", { class: signClass(t.rMultiple) }, fmtNumber(t.rMultiple, 2)) },
          { label: "Net P/L", num: true, render: (t) => h("strong", { class: signClass(t.net) }, fmtMoney(t.net, "USD", { sign: true })) },
          { label: "Exit", render: (t) => badge(t.exitReason, t.exitReason === "TP" ? "positive" : t.exitReason === "SL" ? "negative" : "") },
          { label: "Strategy", render: (t) => h("span", { class: "small muted" }, t.strategy) },
        ],
        rows: slice,
      }));
      replace(pagerEl,
        h("span", { class: "small muted" }, rows.length ? `Showing ${(page - 1) * PAGE_SIZE + 1}–${Math.min(page * PAGE_SIZE, rows.length)} of ${rows.length}` : "No results"),
        h("div", { class: "toolbar" },
          h("button", { class: "btn sm", type: "button", disabled: page <= 1, onClick: () => { page -= 1; render(); } }, "← Previous"),
          h("span", { class: "small mono" }, `${page} / ${pages}`),
          h("button", { class: "btn sm", type: "button", disabled: page >= pages, onClick: () => { page += 1; render(); } }, "Next →")));
    }

    root.append(
      pageHeader("Trade History", "Closed trades with filters and CSV export.", [h("button", { class: "btn", type: "button", onClick: exportCsv }, "Export CSV")]),
      statsEl,
      card({ title: filters, actions: sampleBadge(), flush: true, body: tableEl, footer: pagerEl }));
    render();
  },
};
