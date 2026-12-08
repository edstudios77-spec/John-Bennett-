import { h, replace } from "../core/dom.js";
import { fmtDateTime, fmtMoney, fmtNumber, fmtPercent } from "../core/format.js";
import { positionSize } from "../core/risk-math.js";
import { SYMBOLS, SYMBOL_LIST, accountSummary, defaultRiskProfile, quoteFor, riskUsage, tickValueUsd } from "../core/sample-data.js";
import { pipSize } from "../core/backtest-preview.js";
import { SESSIONS } from "../core/strategy-model.js";
import { badge, card, confirmDialog, kv, meter, notice, pageHeader, sampleBadge, toast } from "../components/ui.js";
import { getEmergencyStop, getRiskProfile, saveRiskProfile, setEmergencyStop, store } from "../services/app-state.js";

const PROFILE_FIELDS = [
  { key: "riskPerTradePercent", label: "Risk per trade (%)", min: 0.01, max: 10, step: 0.05 },
  { key: "fixedLots", label: "Fixed lot size", min: 0.01, max: 100, step: 0.01 },
  { key: "maxOpenTrades", label: "Max open trades", min: 1, max: 50, step: 1, int: true },
  { key: "maxDailyLossPercent", label: "Max daily loss (%)", min: 0.1, max: 50, step: 0.1 },
  { key: "maxDrawdownPercent", label: "Max account drawdown (%)", min: 1, max: 90, step: 0.5 },
  { key: "maxExposurePerSymbolPercent", label: "Max exposure per symbol (% margin/equity)", min: 1, max: 100, step: 1 },
  { key: "maxAggregateExposurePercent", label: "Max aggregate exposure (% margin/equity)", min: 1, max: 100, step: 1 },
  { key: "maxSpreadPoints", label: "Spread filter (max points)", min: 0, max: 10000, step: 1 },
  { key: "maxSlippagePoints", label: "Slippage limit (points)", min: 0, max: 10000, step: 1 },
  { key: "minMarginLevelPercent", label: "Min margin level after trade (%)", min: 100, max: 10000, step: 10 },
  { key: "minRewardRisk", label: "Min reward:risk", min: 0, max: 20, step: 0.1 },
  { key: "manualApprovalAboveRiskPercent", label: "Manual approval above risk (%)", min: 0.01, max: 20, step: 0.05 },
];

export function validateProfile(p) {
  const errors = {};
  for (const f of PROFILE_FIELDS) {
    const v = p[f.key];
    if (!Number.isFinite(v) || v < f.min || v > f.max) errors[f.key] = `Must be between ${f.min} and ${f.max}.`;
    else if (f.int && !Number.isInteger(v)) errors[f.key] = "Must be a whole number.";
  }
  if (!errors.maxExposurePerSymbolPercent && !errors.maxAggregateExposurePercent && p.maxExposurePerSymbolPercent > p.maxAggregateExposurePercent) {
    errors.maxExposurePerSymbolPercent = "Cannot exceed the aggregate exposure limit.";
  }
  if (!errors.manualApprovalAboveRiskPercent && !errors.riskPerTradePercent && p.manualApprovalAboveRiskPercent < p.riskPerTradePercent) {
    errors.manualApprovalAboveRiskPercent = "Should be at or above risk per trade, or every trade needs approval.";
  }
  if (!p.sessions?.length) errors.sessions = "Select at least one session.";
  return errors;
}

export default {
  title: "Risk Management",
  render(root) {
    // ---------- Emergency stop ----------
    const estopEl = h("div");
    const renderEstop = () => {
      const { active, since } = getEmergencyStop();
      replace(estopEl, h("div", { class: `estop ${active ? "engaged" : ""}` },
        h("div", {},
          h("h2", {}, active ? "Emergency stop ENGAGED" : "Emergency stop"),
          h("p", { class: "small", style: { margin: "4px 0 0" } },
            active
              ? `Engaged ${fmtDateTime(since)}. New automated orders are blocked. Existing positions stay open for you to manage.`
              : "Immediately blocks all new automated orders. Existing positions are not closed automatically."),
          h("p", { class: "small muted", style: { margin: "4px 0 0" } }, "UI preview: enforced server-side from Phase 9.")),
        active
          ? h("button", { class: "btn", type: "button", onClick: release }, "Release emergency stop…")
          : h("button", { class: "btn sell", type: "button", onClick: engage }, "ENGAGE EMERGENCY STOP")));
    };
    async function engage() {
      const ok = await confirmDialog({
        title: "Engage emergency stop?",
        body: h("p", { style: { margin: 0 } }, "All new automated orders will be blocked until you release the stop. Open positions are not closed."),
        confirmLabel: "Engage stop", variant: "danger",
      });
      if (!ok) return;
      setEmergencyStop(true);
      toast("Emergency stop engaged", "error");
    }
    async function release() {
      const ack = h("input", { type: "checkbox" });
      const ok = await confirmDialog({
        title: "Release emergency stop?",
        body: h("div", {},
          h("p", { style: { marginTop: 0 } }, "Automated trading will NOT restart by itself. You will need to start the bot explicitly."),
          h("label", { class: "check" }, ack, "I have reviewed open positions and risk limits.")),
        confirmLabel: "Release",
      });
      if (!ok) return;
      if (!ack.checked) { toast("Confirm that you reviewed positions and limits to release the stop.", "warning"); return; }
      setEmergencyStop(false);
      toast("Emergency stop released. The bot remains stopped.", "info");
    }
    const unsubEstop = store.subscribe("emergencyStop", renderEstop);

    // ---------- Limit usage ----------
    const usageEl = h("div");
    const renderUsage = () => {
      const p = getRiskProfile();
      const u = riskUsage(p);
      replace(usageEl,
        meter({ label: "Open trades", value: u.openTrades.used, max: u.openTrades.limit, display: `${u.openTrades.used} / ${u.openTrades.limit}` }),
        meter({ label: "Daily loss", value: u.dailyLoss.used, max: u.dailyLoss.limit, display: `${fmtPercent(u.dailyLoss.used, 2)} / ${fmtPercent(u.dailyLoss.limit)}` }),
        meter({ label: "Drawdown from peak", value: u.drawdown.used, max: u.drawdown.limit, display: `${fmtPercent(u.drawdown.used, 2)} / ${fmtPercent(u.drawdown.limit)}` }),
        meter({ label: "Aggregate exposure", value: u.aggregateExposure.used, max: u.aggregateExposure.limit, display: `${fmtPercent(u.aggregateExposure.used, 2)} / ${fmtPercent(u.aggregateExposure.limit)}` }),
        u.exposureBySymbol.map((e) => meter({ label: `Exposure · ${e.symbol}`, value: e.percent, max: p.maxExposurePerSymbolPercent, display: `${fmtPercent(e.percent, 2)} / ${fmtPercent(p.maxExposurePerSymbolPercent)}` })));
    };

    // ---------- Profile form ----------
    let profile = getRiskProfile();
    const errEls = {};
    const inputs = {};
    const profileForm = h("form", { novalidate: true, onSubmit: (e) => { e.preventDefault(); saveProfile(); } });
    const modeSel = h("select", { class: "select", id: "rp-mode" },
      h("option", { value: "percent", selected: profile.sizingMode === "percent" }, "Percentage of equity"),
      h("option", { value: "fixed", selected: profile.sizingMode === "fixed" }, "Fixed lots"));
    const slReq = h("input", { type: "checkbox", checked: profile.requireStopLoss });
    const sessionChecks = SESSIONS.map((s) => ({ s, el: h("input", { type: "checkbox", checked: profile.sessions.includes(s.value) }) }));
    errEls.sessions = h("span", { class: "error-text" });
    const nameInput = h("input", { class: "input", id: "rp-name", value: profile.name, maxlength: "40" });

    replace(profileForm,
      h("div", { class: "form-grid" },
        h("div", { class: "field" }, h("label", { for: "rp-name" }, "Profile name"), nameInput),
        h("div", { class: "field" }, h("label", { for: "rp-mode" }, "Position sizing"), modeSel),
        PROFILE_FIELDS.map((f) => {
          inputs[f.key] = h("input", { class: "input", type: "number", id: `rp-${f.key}`, value: profile[f.key], min: f.min, max: f.max, step: f.step });
          errEls[f.key] = h("span", { class: "error-text" });
          return h("div", { class: "field" }, h("label", { for: `rp-${f.key}` }, f.label), inputs[f.key], errEls[f.key]);
        })),
      h("div", { class: "field", style: { marginTop: "16px" } }, h("span", { class: "field-label" }, "Allowed sessions"),
        h("div", { class: "toolbar" }, sessionChecks.map(({ s, el }) => h("label", { class: "check" }, el, s.label))), errEls.sessions),
      h("label", { class: "check", style: { marginTop: "12px" } }, slReq, "Reject orders without a stop-loss"),
      h("div", { class: "form-actions" },
        h("button", { class: "btn", type: "button", onClick: resetProfile }, "Reset to defaults"),
        h("button", { class: "btn primary", type: "submit" }, "Save profile")));

    function readForm() {
      const p = { ...profile, name: nameInput.value.trim() || "Custom", sizingMode: modeSel.value, requireStopLoss: slReq.checked };
      for (const f of PROFILE_FIELDS) p[f.key] = inputs[f.key].value === "" ? NaN : Number(inputs[f.key].value);
      p.sessions = sessionChecks.filter((x) => x.el.checked).map((x) => x.s.value);
      return p;
    }
    async function saveProfile() {
      const p = readForm();
      const errors = validateProfile(p);
      Object.entries(errEls).forEach(([k, el]) => { el.textContent = errors[k] ?? ""; });
      Object.entries(inputs).forEach(([k, el]) => el.setAttribute("aria-invalid", String(Boolean(errors[k]))));
      if (Object.keys(errors).length) { toast("Fix the highlighted limits before saving.", "error"); return; }
      if (!p.requireStopLoss) {
        const ok = await confirmDialog({
          title: "Allow orders without a stop-loss?",
          body: h("p", { style: { margin: 0 } }, "Positions without a stop-loss have unlimited downside. This is strongly discouraged."),
          confirmLabel: "Allow anyway", variant: "danger",
        });
        if (!ok) return;
      }
      profile = p;
      saveRiskProfile(p);
      renderUsage();
      toast(`Risk profile "${p.name}" saved`, "success");
    }
    async function resetProfile() {
      const ok = await confirmDialog({ title: "Reset risk profile?", body: h("p", { style: { margin: 0 } }, "All limits return to the conservative defaults."), confirmLabel: "Reset" });
      if (!ok) return;
      const d = defaultRiskProfile();
      saveRiskProfile(d);
      profile = d;
      nameInput.value = d.name; modeSel.value = d.sizingMode; slReq.checked = d.requireStopLoss;
      for (const f of PROFILE_FIELDS) inputs[f.key].value = d[f.key];
      sessionChecks.forEach((x) => { x.el.checked = d.sessions.includes(x.s.value); });
      Object.values(errEls).forEach((el) => { el.textContent = ""; });
      renderUsage();
      toast("Risk profile reset", "info");
    }

    // ---------- Position size calculator ----------
    const acc = accountSummary();
    const calc = { symbol: "EURUSD", equity: acc.equity, riskPercent: profile.riskPerTradePercent, stopPips: 20 };
    const calcOut = h("div");
    const calcIn = (label, key, attrs) => {
      const el = h("input", { class: "input", type: "number", id: `calc-${key}`, value: calc[key], ...attrs });
      el.addEventListener("input", () => { calc[key] = Number(el.value); renderCalc(); });
      return h("div", { class: "field" }, h("label", { for: el.id }, label), el);
    };
    const calcSym = h("select", { class: "select", id: "calc-symbol" }, SYMBOL_LIST.map((s) => h("option", { value: s, selected: s === calc.symbol }, s)));
    calcSym.addEventListener("change", () => { calc.symbol = calcSym.value; renderCalc(); });
    function renderCalc() {
      const spec = SYMBOLS[calc.symbol];
      const price = quoteFor(calc.symbol).bid;
      const pip = pipSize(spec);
      const res = positionSize({
        equity: calc.equity, riskPercent: calc.riskPercent, stopDistance: calc.stopPips * pip,
        tickSize: spec.tickSize, tickValue: tickValueUsd(calc.symbol, price),
      });
      if (!res.ok) { replace(calcOut, notice("danger", res.errors.join(" "), "⚠")); return; }
      replace(calcOut,
        h("div", { class: "calc-result", "aria-live": "polite" }, `${fmtNumber(res.lots, 2)} lots`),
        kv([
          ["Target risk", fmtMoney(res.riskAmount)],
          ["Actual risk at this size", `${fmtMoney(res.actualRisk)} (${fmtPercent(res.actualRiskPercent, 2)})`],
          ["Loss per 1.0 lot at stop", fmtMoney(res.lossPerLot)],
          ["Stop distance", `${calc.stopPips} pips = ${fmtNumber(calc.stopPips * pip, spec.digits)}`],
          ["Tick value (1 lot)", `$${fmtNumber(tickValueUsd(calc.symbol, price), 4)}`],
        ]),
        res.warnings.map((w) => notice("warning", w, "⚠")),
        h("p", { class: "small faint", style: { marginBottom: 0 } }, "Rounded down to the 0.01 lot step so risk never exceeds the target. Uses sample contract specs; Phase 9 uses the broker's specifications."));
    }

    root.append(
      pageHeader("Risk Management", "Limits that every automated order must pass. The risk manager has the final say, including over AI recommendations."),
      estopEl,
      h("div", { class: "grid grid-main-side", style: { marginTop: "16px" } },
        card({ title: "Risk profile", actions: badge(profile.name, "accent"), body: profileForm, footer: "Saved in this browser. Enforced server-side from Phase 9." }),
        h("div", { class: "grid", style: { alignContent: "start" } },
          card({ title: "Limit usage", actions: sampleBadge(), body: usageEl }),
          card({
            title: "Position size calculator",
            body: h("div", {},
              h("div", { class: "form-grid", style: { gridTemplateColumns: "1fr 1fr" } },
                h("div", { class: "field" }, h("label", { for: "calc-symbol" }, "Symbol"), calcSym),
                calcIn("Equity (USD)", "equity", { min: "0", step: "100" }),
                calcIn("Risk (%)", "riskPercent", { min: "0", max: "100", step: "0.1" }),
                calcIn("Stop-loss (pips)", "stopPips", { min: "0", step: "1" })),
              h("div", { style: { marginTop: "16px" } }, calcOut)),
          }),
          card({
            title: "Order decisions",
            body: h("div", { class: "small" },
              h("p", { style: { marginTop: 0 } }, badge("APPROVED", "positive"), " All limits pass. The order may be sent."),
              h("p", {}, badge("REJECTED", "negative"), " A hard limit fails. The order is never sent."),
              h("p", { style: { marginBottom: 0 } }, badge("REQUIRES_MANUAL_APPROVAL", "warning"), " Within hard limits but above the manual-approval threshold.")),
            footer: "Every decision will be written to the audit log. Risk is never increased automatically to recover losses.",
          }))));

    renderEstop();
    renderUsage();
    renderCalc();
    return () => unsubEstop();
  },
};
