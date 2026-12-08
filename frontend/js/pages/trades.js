import { h, replace } from "../core/dom.js";
import { fmtDateTime, fmtMoney, fmtNumber, fmtPrice, signClass } from "../core/format.js";
import { openPositions, pendingOrders } from "../core/sample-data.js";
import { badge, card, directionBadge, futureButton, notice, pageHeader, sampleBadge, stat, table, tabs } from "../components/ui.js";

export default {
  title: "Active Trades",
  render(root) {
    const positions = openPositions();
    const orders = pendingOrders();
    const body = h("div");
    let tab = "positions";

    const floating = positions.reduce((a, p) => a + p.profit + p.swap, 0);
    const margin = positions.reduce((a, p) => a + p.margin, 0);
    const lots = positions.reduce((a, p) => a + p.lots, 0);

    const actions = () => h("div", { class: "toolbar" }, futureButton("Modify", 10, "sm"), futureButton("Close", 10, "sm"));

    const renderTab = () => {
      if (tab === "positions") {
        replace(body, table({
          caption: "Open positions",
          empty: "No open positions",
          columns: [
            { label: "Ticket", render: (p) => h("span", { class: "mono" }, String(p.ticket)) },
            { label: "Symbol", render: (p) => h("strong", {}, p.symbol) },
            { label: "Side", render: (p) => directionBadge(p.direction) },
            { label: "Size", num: true, render: (p) => fmtNumber(p.lots, 2) },
            { label: "Entry", num: true, render: (p) => fmtPrice(p.entry, p.digits) },
            { label: "Current", num: true, render: (p) => fmtPrice(p.current, p.digits) },
            { label: "Stop-loss", num: true, render: (p) => h("span", { class: "neg" }, fmtPrice(p.sl, p.digits)) },
            { label: "Take-profit", num: true, render: (p) => h("span", { class: "pos" }, fmtPrice(p.tp, p.digits)) },
            { label: "Swap", num: true, render: (p) => fmtMoney(p.swap) },
            { label: "Floating P/L", num: true, render: (p) => h("strong", { class: signClass(p.profit) }, fmtMoney(p.profit, "USD", { sign: true })) },
            { label: "Opened", render: (p) => h("span", { class: "small muted" }, fmtDateTime(p.openTime)) },
            { label: "Strategy", render: (p) => h("span", { class: "small" }, p.strategy) },
            { label: "", render: actions },
          ],
          rows: positions,
          footer: ["Total", "", "", fmtNumber(lots, 2), "", "", "", "", "", h("span", { class: signClass(floating) }, fmtMoney(floating, "USD", { sign: true })), "", "", ""],
        }));
      } else {
        replace(body, table({
          caption: "Pending orders",
          empty: "No pending orders",
          columns: [
            { label: "Ticket", render: (o) => h("span", { class: "mono" }, String(o.ticket)) },
            { label: "Symbol", render: (o) => h("strong", {}, o.symbol) },
            { label: "Type", render: (o) => badge(o.type, o.type.startsWith("BUY") ? "positive" : "negative") },
            { label: "Size", num: true, render: (o) => fmtNumber(o.lots, 2) },
            { label: "Order price", num: true, render: (o) => fmtPrice(o.price, o.digits) },
            { label: "Current", num: true, render: (o) => fmtPrice(o.current, o.digits) },
            { label: "Stop-loss", num: true, render: (o) => fmtPrice(o.sl, o.digits) },
            { label: "Take-profit", num: true, render: (o) => fmtPrice(o.tp, o.digits) },
            { label: "Placed", render: (o) => h("span", { class: "small muted" }, fmtDateTime(o.placedTime)) },
            { label: "Expiry", render: (o) => o.expiry ? fmtDateTime(o.expiry) : h("span", { class: "muted" }, "GTC") },
            { label: "", render: () => h("div", { class: "toolbar" }, futureButton("Modify", 10, "sm"), futureButton("Cancel", 10, "sm")) },
          ],
          rows: orders,
        }));
      }
    };

    root.append(
      pageHeader("Active Trades", "Open positions and pending orders.", [futureButton("Close all positions", 10, "danger")]),
      notice("sample", "Positions and orders below are sample data. Modifying and closing positions arrives in Phase 10, and every action will be confirmed by the broker before it is shown as done.", "◆"),
      h("div", { class: "grid grid-stats", style: { marginTop: "16px" } },
        stat({ label: "Open positions", value: String(positions.length), tag: sampleBadge("Sample") }),
        stat({ label: "Pending orders", value: String(orders.length) }),
        stat({ label: "Total volume", value: `${fmtNumber(lots, 2)} lots` }),
        stat({ label: "Margin used", value: fmtMoney(margin) }),
        stat({ label: "Floating P/L", value: fmtMoney(floating, "USD", { sign: true }), valueClass: signClass(floating) })),
      card({
        title: tabs({
          items: [{ value: "positions", label: "Open positions", count: positions.length }, { value: "orders", label: "Pending orders", count: orders.length }],
          value: tab,
          onChange: (v) => { tab = v; renderTab(); },
        }),
        actions: sampleBadge(),
        flush: true,
        body,
      }));
    renderTab();
  },
};
