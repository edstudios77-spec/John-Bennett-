import { h, replace } from "../core/dom.js";
import { fmtDate } from "../core/format.js";
import { describeRule } from "../core/strategy-model.js";
import { badge, card, confirmDialog, emptyState, notice, pageHeader, sampleBadge, toast, toggle } from "../components/ui.js";
import { getSettings, getStrategies, saveStrategies } from "../services/app-state.js";

export default {
  title: "Trading Strategies",
  render(root, { navigate }) {
    const listEl = h("div", { class: "grid grid-2" });
    let filter = "all";

    const render = () => {
      const all = getStrategies();
      const list = all.filter((s) => filter === "all" || (filter === "active" ? s.active : !s.active));
      if (!list.length) {
        replace(listEl, h("div", { style: { gridColumn: "1 / -1" } }, card({
          body: emptyState({
            title: all.length ? "No strategies match this filter" : "No strategies yet",
            message: all.length ? "" : "Create your first strategy with the Strategy Builder.",
            action: h("button", { class: "btn primary", type: "button", onClick: () => navigate("builder") }, "New strategy"),
          }),
        })));
        return;
      }
      replace(listEl, list.map(strategyCard));
    };

    function strategyCard(s) {
      const buy = s.entryRules.filter((r) => r.side === "BUY");
      const sell = s.entryRules.filter((r) => r.side === "SELL");
      return card({
        title: h("div", {},
          h("h2", {}, s.name),
          h("div", { class: "strategy-meta" },
            badge(`${s.symbol} · ${s.timeframe}`, "accent"),
            s.active ? badge("Active", "positive", { dot: true }) : badge("Inactive"),
            s.source === "SAMPLE" ? sampleBadge("Sample") : null)),
        actions: toggle({
          checked: s.active,
          label: s.active ? "On" : "Off",
          onChange: (on) => setActive(s.id, on),
        }),
        body: h("div", {},
          s.description ? h("p", { class: "muted", style: { marginTop: 0 } }, s.description) : null,
          h("div", { class: "small" },
            h("div", {}, h("strong", { class: "pos" }, "BUY when "), buy.length ? buy.map(describeRule).join(" AND ") : h("span", { class: "faint" }, "no rules")),
            h("div", { style: { marginTop: "4px" } }, h("strong", { class: "neg" }, "SELL when "), sell.length ? sell.map(describeRule).join(" AND ") : h("span", { class: "faint" }, "no rules")),
            h("div", { class: "muted", style: { marginTop: "8px" } },
              `SL ${s.stopLoss.mode} ${s.stopLoss.value} · TP ${s.takeProfit.mode} ${s.takeProfit.value} · max ${s.maxOpenTrades} open · ${s.maxTradesPerDay}/day`))),
        footer: h("div", { class: "toolbar", style: { justifyContent: "space-between" } },
          h("span", {}, `Updated ${fmtDate(s.updatedAt)}`),
          h("div", { class: "toolbar" },
            h("button", { class: "btn sm", type: "button", onClick: () => navigate("backtesting", { strategy: s.id }) }, "Backtest"),
            h("button", { class: "btn sm", type: "button", onClick: () => duplicate(s.id) }, "Duplicate"),
            h("button", { class: "btn sm", type: "button", onClick: () => navigate("builder", { id: s.id }) }, "Edit"),
            h("button", { class: "btn sm danger", type: "button", onClick: () => remove(s.id) }, "Delete"))),
      });
    }

    async function setActive(id, on) {
      const s = getStrategies().find((x) => x.id === id);
      if (on && getSettings().confirmDangerousActions) {
        const ok = await confirmDialog({
          title: `Activate "${s.name}"?`,
          body: h("p", { style: { margin: 0 } }, "In later phases an active strategy generates signals that can lead to automated orders, always subject to the risk manager. In this build activation only changes the saved status."),
          confirmLabel: "Activate",
        });
        if (!ok) { render(); return; }
      }
      saveStrategies(getStrategies().map((x) => (x.id === id ? { ...x, active: on, updatedAt: Math.floor(Date.now() / 1000) } : x)));
      toast(`${s.name} ${on ? "activated" : "deactivated"}`, on ? "success" : "info");
      render();
    }

    function duplicate(id) {
      const all = getStrategies();
      const s = all.find((x) => x.id === id);
      let name = `${s.name} (copy)`;
      for (let i = 2; all.some((x) => x.name === name); i++) name = `${s.name} (copy ${i})`;
      const copy = { ...structuredClone(s), id: `stg-${Date.now().toString(36)}`, name, active: false, updatedAt: Math.floor(Date.now() / 1000) };
      saveStrategies([...all, copy]);
      toast(`Created "${name}" (inactive)`, "success");
      render();
    }

    async function remove(id) {
      const s = getStrategies().find((x) => x.id === id);
      const ok = await confirmDialog({
        title: "Delete strategy?",
        body: h("p", { style: { margin: 0 } }, `"${s.name}" will be permanently removed from this browser.`),
        confirmLabel: "Delete",
        variant: "danger",
      });
      if (!ok) return;
      saveStrategies(getStrategies().filter((x) => x.id !== id));
      toast(`Deleted "${s.name}"`, "info");
      render();
    }

    const filterSelect = h("select", { class: "select inline", "aria-label": "Filter strategies" },
      h("option", { value: "all" }, "All strategies"), h("option", { value: "active" }, "Active"), h("option", { value: "inactive" }, "Inactive"));
    filterSelect.addEventListener("change", () => { filter = filterSelect.value; render(); });

    root.append(
      pageHeader("Trading Strategies", "Create, edit, activate and deactivate rule-based strategies.", [
        filterSelect,
        h("button", { class: "btn primary", type: "button", onClick: () => navigate("builder") }, "+ New strategy"),
      ]),
      notice("info", "Strategies are saved in this browser for now. The backend stores them from Phase 3/4, and they start generating signals in Phase 7."),
      h("div", { style: { marginTop: "16px" } }, listEl));
    render();
  },
};
