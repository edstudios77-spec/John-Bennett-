import { h, replace } from "../core/dom.js";
import { SYMBOL_LIST, TIMEFRAMES } from "../core/sample-data.js";
import {
  OPERANDS, OPERATORS, SESSIONS, SL_MODES, TP_MODES, blankStrategy, describeRule, newId, validateStrategy,
} from "../core/strategy-model.js";
import { badge, card, confirmDialog, notice, pageHeader, toast, toggle } from "../components/ui.js";
import { getStrategies, saveStrategies } from "../services/app-state.js";

export default {
  title: "Strategy Builder",
  render(root, { params, navigate }) {
    const existing = params.id ? getStrategies().find((s) => s.id === params.id) : null;
    const draft = existing ? structuredClone(existing) : blankStrategy();
    const isEdit = Boolean(existing);
    let dirty = false;
    let attempted = false;

    if (params.id && !existing) {
      root.append(pageHeader("Strategy Builder"), notice("warning", `Strategy "${params.id}" was not found. Starting a new strategy instead.`, "⚠"));
    }

    // ---------- Field helpers ----------
    const errorEls = {};
    const errSpan = (key) => (errorEls[key] = h("span", { class: "error-text", "aria-live": "polite" }));
    const markDirty = () => { dirty = true; refresh(); };

    function input({ id, label, type = "text", get, set, hint, errorKey, attrs = {} }) {
      const el = h("input", { class: "input", id, type, value: get(), ...attrs });
      el.addEventListener("input", () => { set(type === "number" ? (el.value === "" ? NaN : Number(el.value)) : el.value); markDirty(); });
      return h("div", { class: "field" }, h("label", { for: id }, label), el, hint ? h("span", { class: "hint" }, hint) : null, errorKey ? errSpan(errorKey) : null);
    }

    function selectField({ id, label, options, get, set, errorKey }) {
      const el = h("select", { class: "select", id }, options.map((o) => {
        const opt = typeof o === "object" ? o : { value: o, label: o };
        return h("option", { value: opt.value, selected: opt.value === get() }, opt.label);
      }));
      el.addEventListener("change", () => { set(el.value); markDirty(); });
      return h("div", { class: "field" }, h("label", { for: id }, label), el, errorKey ? errSpan(errorKey) : null);
    }

    // ---------- Rules ----------
    function ruleRow(list, rule, sides) {
      const sideSel = h("select", { class: "select", "aria-label": "Side" }, sides.map((s) => h("option", { value: s, selected: rule.side === s }, s)));
      const left = h("select", { class: "select", "aria-label": "Left operand" }, OPERANDS.filter((o) => o.value !== "VALUE").map((o) => h("option", { value: o.value, selected: rule.left === o.value }, o.label)));
      const op = h("select", { class: "select", "aria-label": "Operator" }, OPERATORS.map((o) => h("option", { value: o.value, selected: rule.op === o.value }, o.label)));
      const right = h("select", { class: "select", "aria-label": "Right operand" }, OPERANDS.map((o) => h("option", { value: o.value, selected: rule.right === o.value }, o.label)));
      const val = h("input", { class: "input", type: "number", step: "any", "aria-label": "Value", value: rule.value ?? "", disabled: rule.right !== "VALUE" });
      sideSel.addEventListener("change", () => { rule.side = sideSel.value; markDirty(); });
      left.addEventListener("change", () => { rule.left = left.value; markDirty(); });
      op.addEventListener("change", () => { rule.op = op.value; markDirty(); });
      right.addEventListener("change", () => {
        rule.right = right.value;
        val.disabled = rule.right !== "VALUE";
        if (val.disabled) { rule.value = null; val.value = ""; }
        markDirty();
      });
      val.addEventListener("input", () => { rule.value = val.value === "" ? NaN : Number(val.value); markDirty(); });
      const del = h("button", { class: "btn icon ghost", type: "button", "aria-label": "Remove rule", onClick: () => {
        list.splice(list.indexOf(rule), 1);
        renderRules();
        markDirty();
      } }, "✕");
      return h("div", { class: "rule-row" }, sideSel, left, op, right, val, del);
    }

    const entryList = h("div", { class: "rule-list" });
    const exitList = h("div", { class: "rule-list" });
    function renderRules() {
      replace(entryList, draft.entryRules.map((r) => ruleRow(draft.entryRules, r, ["BUY", "SELL"])));
      replace(exitList, draft.exitRules.map((r) => ruleRow(draft.exitRules, r, ["ANY", "BUY", "SELL"])));
    }
    const addRule = (list, side) => () => {
      list.push({ id: newId("r"), side, left: "RSI", op: ">", right: "VALUE", value: 50 });
      renderRules();
      markDirty();
    };

    // ---------- Sessions ----------
    const sessionsEl = h("div", { class: "toolbar" }, SESSIONS.map((s) => {
      const cb = h("input", { type: "checkbox", checked: draft.sessions.includes(s.value) });
      cb.addEventListener("change", () => {
        draft.sessions = cb.checked ? [...new Set([...draft.sessions, s.value])] : draft.sessions.filter((x) => x !== s.value);
        markDirty();
      });
      return h("label", { class: "check" }, cb, s.label);
    }));

    const confirmCb = h("input", { type: "checkbox", checked: draft.candleCloseConfirmation });
    confirmCb.addEventListener("change", () => { draft.candleCloseConfirmation = confirmCb.checked; markDirty(); });

    // ---------- Summary ----------
    const summary = h("div");
    function refresh() {
      const errors = validateStrategy(draft, getStrategies());
      for (const [key, el] of Object.entries(errorEls)) el.textContent = attempted ? (errors[key] ?? "") : "";
      const buy = draft.entryRules.filter((r) => r.side === "BUY");
      const sell = draft.entryRules.filter((r) => r.side === "SELL");
      const count = Object.keys(errors).length;
      replace(summary,
        h("div", { class: "toolbar", style: { marginBottom: "12px" } },
          count ? badge(`${count} issue${count > 1 ? "s" : ""}`, "warning") : badge("Valid", "positive"),
          dirty ? badge("Unsaved changes", "accent") : null),
        h("p", { style: { marginTop: 0 } }, h("strong", {}, draft.name || "Untitled strategy"), ` trades ${draft.symbol} on ${draft.timeframe}.`),
        h("p", { class: "small" }, h("strong", { class: "pos" }, "BUY when: "), buy.length ? buy.map(describeRule).join(" AND ") : "—"),
        h("p", { class: "small" }, h("strong", { class: "neg" }, "SELL when: "), sell.length ? sell.map(describeRule).join(" AND ") : "—"),
        h("p", { class: "small" }, h("strong", {}, "Exit when: "), draft.exitRules.length ? draft.exitRules.map(describeRule).join(" OR ") : "SL/TP only"),
        h("p", { class: "small muted" },
          `Stop-loss: ${draft.stopLoss.mode} ${draft.stopLoss.value}. Take-profit: ${draft.takeProfit.mode} ${draft.takeProfit.value}. ` +
          `${draft.candleCloseConfirmation ? "Signals wait for candle close." : "Signals may fire intra-candle."}`),
        h("p", { class: "small faint", style: { marginBottom: 0 } }, "All orders from this strategy will still require risk-manager approval."));
      return errors;
    }

    // ---------- Save ----------
    async function save() {
      attempted = true;
      const errors = refresh();
      if (Object.keys(errors).length) {
        toast("Fix the highlighted issues before saving.", "error");
        root.querySelector(".error-text:not(:empty)")?.scrollIntoView({ behavior: "smooth", block: "center" });
        return;
      }
      const all = getStrategies();
      const record = { ...draft, name: draft.name.trim(), id: draft.id ?? newId("stg"), updatedAt: Math.floor(Date.now() / 1000), source: "USER" };
      saveStrategies(isEdit ? all.map((s) => (s.id === record.id ? record : s)) : [...all, record]);
      dirty = false;
      toast(`Strategy "${record.name}" saved`, "success");
      navigate("strategies");
    }

    async function cancel() {
      if (dirty && !(await confirmDialog({ title: "Discard changes?", body: h("p", { style: { margin: 0 } }, "Your unsaved changes will be lost."), confirmLabel: "Discard", variant: "danger" }))) return;
      dirty = false;
      navigate("strategies");
    }

    const ind = draft.indicators;
    const form = h("form", { class: "stack", novalidate: true, onSubmit: (e) => { e.preventDefault(); save(); } },
      card({
        title: "Basics",
        body: h("div", {},
          h("div", { class: "form-grid" },
            input({ id: "s-name", label: "Strategy name", get: () => draft.name, set: (v) => (draft.name = v), errorKey: "name", attrs: { maxlength: "60", required: true } }),
            selectField({ id: "s-symbol", label: "Symbol", options: SYMBOL_LIST, get: () => draft.symbol, set: (v) => (draft.symbol = v) }),
            selectField({ id: "s-tf", label: "Timeframe", options: TIMEFRAMES, get: () => draft.timeframe, set: (v) => (draft.timeframe = v) })),
          h("div", { style: { marginTop: "16px" } },
            input({ id: "s-desc", label: "Description (optional)", get: () => draft.description, set: (v) => (draft.description = v), attrs: { maxlength: "200" } })),
          h("label", { class: "check", style: { marginTop: "16px" } }, confirmCb, "Require candle-close confirmation")),
      }),
      card({
        title: "Indicator parameters",
        body: h("div", { class: "form-grid" },
          input({ id: "i-ef", label: "EMA fast period", type: "number", get: () => ind.emaFast, set: (v) => (ind.emaFast = v), errorKey: "emaFast", attrs: { min: "2", max: "500", step: "1" } }),
          input({ id: "i-es", label: "EMA slow period", type: "number", get: () => ind.emaSlow, set: (v) => (ind.emaSlow = v), errorKey: "emaSlow", attrs: { min: "2", max: "500", step: "1" } }),
          input({ id: "i-rsi", label: "RSI period", type: "number", get: () => ind.rsiPeriod, set: (v) => (ind.rsiPeriod = v), errorKey: "rsiPeriod", attrs: { min: "2", max: "100", step: "1" } }),
          input({ id: "i-atr", label: "ATR period", type: "number", get: () => ind.atrPeriod, set: (v) => (ind.atrPeriod = v), errorKey: "atrPeriod", attrs: { min: "2", max: "100", step: "1" } })),
      }),
      card({
        title: "Entry conditions",
        actions: [
          h("button", { class: "btn sm", type: "button", onClick: addRule(draft.entryRules, "BUY") }, "+ BUY rule"),
          h("button", { class: "btn sm", type: "button", onClick: addRule(draft.entryRules, "SELL") }, "+ SELL rule"),
        ],
        body: h("div", {}, h("p", { class: "small muted", style: { marginTop: 0 } }, "All rules for a side must be true at the same time (AND)."), entryList, errSpan("entryRules"), errSpan("rules")),
      }),
      card({
        title: "Exit conditions",
        actions: h("button", { class: "btn sm", type: "button", onClick: addRule(draft.exitRules, "ANY") }, "+ Exit rule"),
        body: h("div", {}, h("p", { class: "small muted", style: { marginTop: 0 } }, "A position closes when any exit rule is true (OR), or at its stop-loss or take-profit."), exitList),
      }),
      card({
        title: "Stop-loss and take-profit",
        body: h("div", { class: "form-grid" },
          selectField({ id: "sl-mode", label: "Stop-loss method", options: SL_MODES, get: () => draft.stopLoss.mode, set: (v) => (draft.stopLoss.mode = v) }),
          input({ id: "sl-val", label: "Stop-loss value", type: "number", get: () => draft.stopLoss.value, set: (v) => (draft.stopLoss.value = v), errorKey: "stopLoss", hint: "Pips, ATR multiple or swing buffer in pips", attrs: { min: "0", step: "any" } }),
          selectField({ id: "tp-mode", label: "Take-profit method", options: TP_MODES, get: () => draft.takeProfit.mode, set: (v) => (draft.takeProfit.mode = v) }),
          input({ id: "tp-val", label: "Take-profit value", type: "number", get: () => draft.takeProfit.value, set: (v) => (draft.takeProfit.value = v), errorKey: "takeProfit", attrs: { min: "0", step: "any" } })),
      }),
      card({
        title: "Sessions and limits",
        body: h("div", {},
          h("div", { class: "field" }, h("span", { class: "field-label" }, "Trading sessions"), sessionsEl, errSpan("sessions")),
          h("div", { class: "form-grid", style: { marginTop: "16px" } },
            input({ id: "max-open", label: "Max open trades", type: "number", get: () => draft.maxOpenTrades, set: (v) => (draft.maxOpenTrades = v), errorKey: "maxOpenTrades", attrs: { min: "1", max: "20", step: "1" } }),
            input({ id: "max-day", label: "Max trades per day", type: "number", get: () => draft.maxTradesPerDay, set: (v) => (draft.maxTradesPerDay = v), errorKey: "maxTradesPerDay", attrs: { min: "1", max: "100", step: "1" } }))),
      }),
      card({
        title: "Activation",
        body: h("div", {},
          toggle({ checked: draft.active, label: "Strategy active", onChange: (on) => { draft.active = on; markDirty(); } }),
          h("p", { class: "small muted", style: { marginBottom: 0 } }, "Active strategies generate signals from Phase 7. Live order placement stays disabled until every safety phase has passed.")),
      }),
      h("div", { class: "form-actions" },
        h("button", { class: "btn", type: "button", onClick: cancel }, "Cancel"),
        h("button", { class: "btn primary", type: "submit" }, isEdit ? "Save changes" : "Create strategy")));

    root.append(
      pageHeader(isEdit ? `Edit: ${existing.name}` : "Strategy Builder", "Define indicators, entry and exit rules, and risk settings."),
      h("div", { class: "grid grid-main-side" },
        form,
        h("div", {}, h("div", { style: { position: "sticky", top: "72px" } }, card({ title: "Summary", body: summary })))));

    renderRules();
    refresh();

    const beforeUnload = (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } };
    window.addEventListener("beforeunload", beforeUnload);
    return () => window.removeEventListener("beforeunload", beforeUnload);
  },
};
