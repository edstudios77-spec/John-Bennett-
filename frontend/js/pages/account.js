import { h, replace } from "../core/dom.js";
import { fmtDateTime } from "../core/format.js";
import { SAMPLE_NOW, accountSummary } from "../core/sample-data.js";
import { badge, card, kv, notice, pageHeader, sampleBadge, table, toast } from "../components/ui.js";

export function validateConnection({ login, server, password, terminalPath }) {
  const e = {};
  if (!/^\d{4,12}$/.test(login.trim())) e.login = "Login is the numeric MT5 account number (4–12 digits).";
  if (!server.trim()) e.server = "Server is required, e.g. BrokerName-Demo.";
  else if (!/^[\w.\-]+$/.test(server.trim())) e.server = "Use the exact server name shown in MT5 (letters, digits, dot, dash).";
  if (!password) e.password = "Password is required.";
  if (terminalPath && !/\.exe$/i.test(terminalPath.trim())) e.terminalPath = "Should point to terminal64.exe, or leave blank.";
  return e;
}

export default {
  title: "MT5 Account",
  render(root) {
    const acc = accountSummary();
    const errs = {};
    const fieldEl = (id, label, input, hint) => {
      errs[id] = h("span", { class: "error-text" });
      return h("div", { class: "field" }, h("label", { for: `mt5-${id}` }, label), input, hint ? h("span", { class: "hint" }, hint) : null, errs[id]);
    };
    const login = h("input", { class: "input", id: "mt5-login", inputmode: "numeric", autocomplete: "off" });
    const server = h("input", { class: "input", id: "mt5-server", autocomplete: "off", placeholder: "BrokerName-Demo" });
    const password = h("input", { class: "input", id: "mt5-password", type: "password", autocomplete: "new-password" });
    const terminalPath = h("input", { class: "input", id: "mt5-terminalPath", placeholder: "C:\\Program Files\\MetaTrader 5\\terminal64.exe" });
    const envSel = h("select", { class: "select", id: "mt5-env" }, h("option", { value: "DEMO" }, "Demo account"), h("option", { value: "LIVE" }, "Live account"));
    const envWarning = h("div");
    envSel.addEventListener("change", () => {
      replace(envWarning, envSel.value === "LIVE"
        ? notice("danger", "Live accounts use real money. Live trading stays disabled until all safety and demo-testing phases have passed, and then requires explicit activation.", "⚠")
        : null);
    });

    const resultEl = h("div");
    const form = h("form", { novalidate: true, autocomplete: "off", onSubmit: (e) => {
      e.preventDefault();
      const values = { login: login.value, server: server.value, password: password.value, terminalPath: terminalPath.value };
      const errors = validateConnection(values);
      Object.entries(errs).forEach(([k, el]) => { el.textContent = errors[k] ?? ""; });
      [login, server, password, terminalPath].forEach((el) => el.setAttribute("aria-invalid", String(Boolean(errors[el.id.replace("mt5-", "")]))));
      // The password is never stored in the browser. Clear it right away.
      password.value = "";
      if (Object.keys(errors).length) return;
      replace(resultEl, notice("info",
        "Details are valid, but nothing was sent: the backend MT5 connector arrives in Phase 5. Your password was cleared and was not stored.", "ℹ"));
      toast("MT5 connection is not available yet (Phase 5)", "info");
    } },
      h("div", { class: "form-grid" },
        fieldEl("login", "Account login", login),
        fieldEl("server", "Server", server, "Exactly as shown in the MT5 login dialog"),
        fieldEl("password", "Password", password, "Sent once over HTTPS and stored encrypted on the server. Never kept in the browser."),
        h("div", { class: "field" }, h("label", { for: "mt5-env" }, "Account type"), envSel),
        fieldEl("terminalPath", "Terminal path (optional)", terminalPath, "On the Windows machine running MT5")),
      envWarning,
      h("div", { class: "form-actions" },
        h("button", { class: "btn", type: "button", disabled: true, title: "Available in Phase 5" }, "Disconnect"),
        h("button", { class: "btn primary", type: "submit" }, "Connect")),
      resultEl);

    const log = [
      { time: SAMPLE_NOW - 600, event: "Status check", detail: "No MT5 connector configured (expected in Phase 1–4)." },
    ];

    root.append(
      pageHeader("MT5 Account", "Connect the platform to a MetaTrader 5 trading account."),
      h("div", { class: "grid grid-main-side" },
        h("div", { class: "grid", style: { alignContent: "start" } },
          card({
            title: "Connection status",
            actions: badge("Not connected", "negative", { dot: true }),
            body: kv([
              ["Terminal", "Not connected"],
              ["Broker server", "—"],
              ["Trading permitted", "—"],
              ["Last check", fmtDateTime(Date.now())],
            ]),
            footer: "This status is real: no MT5 terminal is connected.",
          }),
          card({ title: "Connect account", body: form })),
        h("div", { class: "grid", style: { alignContent: "start" } },
          card({
            title: "Account details",
            actions: sampleBadge(),
            body: kv([
              ["Name", acc.name], ["Login", acc.login], ["Server", h("span", { class: "small" }, acc.server)],
              ["Type", badge(acc.type, "accent")], ["Currency", acc.currency], ["Leverage", `1:${acc.leverage}`],
            ]),
            footer: "Replaced by real details from MT5 in Phase 5.",
          }),
          card({
            title: "Security",
            body: h("ul", { class: "bullets small" },
              h("li", {}, "Credentials are only ever handled by the backend."),
              h("li", {}, "Passwords are encrypted at rest and never returned to the browser."),
              h("li", {}, "The MT5 terminal and trading worker run on your Windows VPS."),
              h("li", {}, "Test on a demo account before any live account is connected.")),
          }),
          card({
            title: "Connection log", flush: true,
            body: table({
              caption: "Connection log",
              columns: [{ label: "Time", render: (x) => h("span", { class: "small" }, fmtDateTime(x.time)) }, { label: "Event", key: "event" }, { label: "Detail", render: (x) => h("span", { class: "small muted" }, x.detail) }],
              rows: log,
            }),
          }))));
  },
};
