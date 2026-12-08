import { h, replace } from "../core/dom.js";
import { SYMBOL_LIST, TIMEFRAMES } from "../core/sample-data.js";
import { badge, card, confirmDialog, kv, notice, pageHeader, toast, toggle } from "../components/ui.js";
import { api, checkHealth, subscribeHealth } from "../services/health.js";
import { getSettings, saveSettings, store } from "../services/app-state.js";

export default {
  title: "Settings",
  render(root) {
    let s = getSettings();
    const set = (key, value) => { s = { ...s, [key]: value }; saveSettings(s); toast("Setting saved", "success", 1500); };

    const sel = (id, label, options, key) => {
      const el = h("select", { class: "select", id }, options.map((o) => h("option", { value: o, selected: o === s[key] }, o)));
      el.addEventListener("change", () => set(key, el.value));
      return h("div", { class: "field" }, h("label", { for: id }, label), el);
    };
    const sw = (key, label, hint) => h("div", { style: { padding: "8px 0" } },
      toggle({ checked: s[key], label, onChange: (v) => set(key, v) }),
      hint ? h("div", { class: "small faint", style: { marginLeft: "42px" } }, hint) : null);

    // System status: the Phase 1 health check, kept here.
    const statusEl = h("div");
    const checkBtn = h("button", { class: "btn sm", type: "button", id: "refresh-btn", onClick: checkHealth }, "Check again");
    const unsub = subscribeHealth((st) => {
      checkBtn.disabled = st.status === "loading";
      const head = st.status === "ok" ? badge("Backend connected", "positive", { dot: true })
        : st.status === "error" ? badge("Backend not reachable", "negative", { dot: true }) : badge("Checking…", "warning", { dot: true });
      replace(statusEl,
        h("div", { id: "status-text", role: "status", "aria-live": "polite", style: { marginBottom: "12px" } }, head,
          st.status === "error" ? h("span", { class: "small muted" }, ` ${st.error} at ${api.baseUrl}`) : null),
        st.health ? kv([
          ["API", h("span", { class: "small" }, api.baseUrl)],
          ["App", st.health.app_name],
          ["Version", st.health.version],
          ["Environment", st.health.environment],
          ["Live trading", st.health.live_trading_enabled ? badge("ENABLED", "negative") : badge("Disabled", "positive")],
          ["Server time (UTC)", h("span", { class: "small" }, st.health.server_time_utc)],
          ["Response time", `${st.latencyMs} ms`],
        ]) : null);
    });

    root.append(
      pageHeader("Settings", "Application preferences and system information."),
      h("div", { class: "grid grid-2" },
        card({
          title: "General",
          body: h("div", {},
            h("div", { class: "form-grid" },
              sel("set-symbol", "Default symbol", SYMBOL_LIST, "defaultSymbol"),
              sel("set-tf", "Default timeframe", TIMEFRAMES, "defaultTimeframe")),
            h("p", { class: "small muted", style: { marginBottom: 0 } }, "All times are shown in UTC, matching how the platform stores them.")),
        }),
        card({ title: "System status", actions: checkBtn, body: statusEl }),
        card({
          title: "Notifications",
          body: h("div", {},
            sw("notifyTrades", "Trade events"), sw("notifySignals", "New signals"),
            sw("notifyRisk", "Risk warnings"), sw("notifySystem", "System and connection events"),
            h("p", { class: "small faint", style: { marginBottom: 0 } }, "Delivery of notifications starts with the backend in Phase 3.")),
        }),
        card({
          title: "Interface and safety",
          body: h("div", {},
            sw("simulateTicks", "Animate sample prices on Live Markets", "Simulated ticks only; turned off automatically once live data is available."),
            sw("confirmDangerousActions", "Ask before activating strategies", "Deleting data and engaging or releasing the emergency stop always asks for confirmation.")),
        }),
        card({
          title: "Local data",
          body: h("div", {},
            notice("info", "Strategies, risk profile, notifications and settings are stored in this browser until the backend database arrives (Phase 4). No credentials are ever stored here."),
            h("div", { class: "form-actions" },
              h("button", { class: "btn danger", type: "button", onClick: async () => {
                const ok = await confirmDialog({
                  title: "Reset all local data?",
                  body: h("p", { style: { margin: 0 } }, "Your strategies, risk profile, notifications and settings in this browser return to the sample defaults."),
                  confirmLabel: "Reset", variant: "danger",
                });
                if (!ok) return;
                store.clearAll();
                toast("Local data reset", "success");
                location.reload();
              } }, "Reset local data"))),
        }),
        card({
          title: "About",
          body: kv([
            ["Product", "AI MT5 Trading Platform"],
            ["Build", "Phase 2: interface"],
            ["Data in this build", badge("SAMPLE", "sample")],
            ["Charts", h("a", { href: "https://www.tradingview.com/", target: "_blank", rel: "noopener" }, "TradingView Lightweight Charts")],
          ]),
        })));
    return unsub;
  },
};
