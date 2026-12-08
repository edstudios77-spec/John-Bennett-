// Reusable UI components built on the DOM helper.

import { h } from "../core/dom.js";

export function badge(text, variant = "", { dot = false, title } = {}) {
  return h("span", { class: `badge ${variant}`, title }, dot ? h("span", { class: "badge-dot", "aria-hidden": "true" }) : null, text);
}

/** Marks a block of data as sample data. Use it wherever sample data is shown. */
export function sampleBadge(label = "Sample data") {
  return badge(label, "sample", { title: "Generated sample data. Not live market or account data." });
}

export function directionBadge(direction) {
  const variant = direction === "BUY" ? "positive" : direction === "SELL" ? "negative" : "";
  return badge(direction, variant);
}

export function card({ title, actions, body, footer, flush = false, id, className = "" }) {
  return h("section", { class: `card ${className}`, id },
    title || actions
      ? h("div", { class: "card-header" },
          typeof title === "string" ? h("h2", {}, title) : title,
          actions ? h("div", { class: "card-header-actions" }, actions) : null)
      : null,
    h("div", { class: `card-body${flush ? " flush" : ""}` }, body),
    footer ? h("div", { class: "card-footer" }, footer) : null);
}

export function stat({ label, value, sub, valueClass = "", tag, title }) {
  return h("div", { class: "stat", title },
    h("div", { class: "stat-label" }, label, tag),
    h("div", { class: `stat-value ${valueClass}` }, value),
    sub ? h("div", { class: "stat-sub" }, sub) : null);
}

export function pageHeader(title, description, actions) {
  return h("div", { class: "page-header" },
    h("div", {}, h("h1", {}, title), description ? h("p", {}, description) : null),
    actions ? h("div", { class: "page-actions" }, actions) : null);
}

/**
 * columns: [{ key, label, num?, render?(row) }]
 */
export function table({ columns, rows, empty = "No data", onRowClick, rowClass, footer, caption }) {
  if (!rows.length) return emptyState({ title: empty });
  return h("div", { class: "table-wrap" },
    h("table", { class: "table" },
      caption ? h("caption", { class: "visually-hidden" }, caption) : null,
      h("thead", {}, h("tr", {}, columns.map((c) => h("th", { class: c.num ? "num" : "", scope: "col" }, c.label)))),
      h("tbody", {}, rows.map((row) =>
        h("tr", {
          class: [onRowClick ? "clickable" : "", rowClass?.(row) ?? ""].join(" ").trim() || null,
          onClick: onRowClick ? () => onRowClick(row) : null,
          tabindex: onRowClick ? "0" : null,
          onKeydown: onRowClick ? (e) => { if (e.key === "Enter") onRowClick(row); } : null,
        }, columns.map((c) => h("td", { class: c.num ? "num" : "" }, c.render ? c.render(row) : row[c.key]))))),
      footer ? h("tfoot", {}, h("tr", {}, footer.map((cell, i) => h("td", { class: columns[i]?.num ? "num" : "" }, cell)))) : null));
}

export function emptyState({ title = "Nothing here yet", message, action, icon = "○" } = {}) {
  return h("div", { class: "state" },
    h("div", { class: "state-icon", "aria-hidden": "true" }, icon),
    h("div", { class: "state-title" }, title),
    message ? h("div", { class: "small" }, message) : null,
    action ?? null);
}

export function errorState({ title = "Something went wrong", message, onRetry } = {}) {
  return h("div", { class: "state error", role: "alert" },
    h("div", { class: "state-icon", "aria-hidden": "true" }, "⚠"),
    h("div", { class: "state-title" }, title),
    message ? h("div", { class: "small" }, message) : null,
    onRetry ? h("button", { class: "btn sm", type: "button", onClick: onRetry }, "Retry") : null);
}

export function loadingState(lines = 3) {
  return h("div", { "aria-busy": "true", "aria-label": "Loading", style: { display: "grid", gap: "10px" } },
    Array.from({ length: lines }, (_, i) => h("div", { class: "skeleton", style: { width: `${90 - i * 15}%` } })));
}

export function notice(variant, content, icon = "ℹ") {
  return h("div", { class: `notice ${variant}`, role: variant === "danger" ? "alert" : null },
    h("span", { class: "notice-icon", "aria-hidden": "true" }, icon), h("div", {}, content));
}

export function meter({ label, value, max, display, thresholds = [0.6, 0.85] }) {
  const ratio = max > 0 ? Math.min(Math.max(value / max, 0), 1) : 0;
  const variant = ratio >= thresholds[1] ? "negative" : ratio >= thresholds[0] ? "warning" : "positive";
  return h("div", { class: "meter-row" },
    h("div", { class: "meter-head" }, h("span", {}, label), h("span", { class: "mono muted" }, display)),
    h("div", { class: "meter", role: "meter", "aria-label": label, "aria-valuemin": "0", "aria-valuemax": String(max), "aria-valuenow": String(value) },
      h("div", { class: `meter-fill ${variant}`, style: { width: `${ratio * 100}%` } })));
}

export function kv(pairs) {
  return h("dl", { class: "kv" }, pairs.flatMap(([k, v, cls]) => [h("dt", {}, k), h("dd", { class: cls ?? "" }, v)]));
}

/** Segmented button group. options: [{value, label}] */
export function segmented({ options, value, onChange, label }) {
  const group = h("div", { class: "segmented", role: "group", "aria-label": label });
  const render = (current) => {
    group.replaceChildren(...options.map((o) =>
      h("button", {
        type: "button",
        "aria-pressed": String(o.value === current),
        onClick: () => { render(o.value); onChange(o.value); },
      }, o.label ?? o.value)));
  };
  render(value);
  return group;
}

export function select({ options, value, onChange, label, id, className = "select", name }) {
  const el = h("select", { class: className, id, name, "aria-label": id ? null : label },
    options.map((o) => {
      const opt = typeof o === "object" ? o : { value: o, label: o };
      return h("option", { value: opt.value, selected: String(opt.value) === String(value) }, opt.label);
    }));
  if (onChange) el.addEventListener("change", () => onChange(el.value));
  return el;
}

export function toggle({ checked, onChange, label, id }) {
  const input = h("input", { type: "checkbox", role: "switch", checked, id });
  input.addEventListener("change", () => onChange?.(input.checked));
  return h("label", { class: "switch" }, input, h("span", { class: "switch-track", "aria-hidden": "true" }), label ? h("span", {}, label) : null);
}

export function field({ label, input, hint, error, id }) {
  if (id && input instanceof HTMLElement && !input.id) input.id = id;
  return h("div", { class: "field" },
    h("label", { for: id ?? input.id }, label),
    input,
    error ? h("span", { class: "error-text" }, error) : hint ? h("span", { class: "hint" }, hint) : null);
}

export function tabs({ items, value, onChange }) {
  const bar = h("div", { class: "tabs", role: "tablist" });
  const render = (current) => {
    bar.replaceChildren(...items.map((t) =>
      h("button", {
        class: "tab", role: "tab", type: "button",
        "aria-selected": String(t.value === current),
        onClick: () => { render(t.value); onChange(t.value); },
      }, t.label, t.count !== undefined ? h("span", { class: "count" }, String(t.count)) : null)));
  };
  render(value);
  return bar;
}

// ---------- Toasts ----------

let toastRoot;
export function toast(message, variant = "info", timeout = 3500) {
  if (!toastRoot) {
    toastRoot = h("div", { class: "toasts", role: "status", "aria-live": "polite" });
    document.body.append(toastRoot);
  }
  const el = h("div", { class: `toast ${variant}` }, message);
  toastRoot.append(el);
  setTimeout(() => el.remove(), timeout);
  return el;
}

// ---------- Modal ----------

/**
 * Show a modal dialog. Resolves true when confirmed and false when cancelled.
 * Escape and clicking the backdrop cancel.
 */
export function confirmDialog({ title, body, confirmLabel = "Confirm", cancelLabel = "Cancel", variant = "primary" }) {
  return new Promise((resolve) => {
    const previous = document.activeElement;
    const close = (result) => {
      document.removeEventListener("keydown", onKey);
      backdrop.remove();
      previous?.focus?.();
      resolve(result);
    };
    const onKey = (e) => { if (e.key === "Escape") close(false); };
    const confirmBtn = h("button", { class: `btn ${variant}`, type: "button", onClick: () => close(true) }, confirmLabel);
    const backdrop = h("div", { class: "modal-backdrop", onClick: (e) => { if (e.target === backdrop) close(false); } },
      h("div", { class: "modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "modal-title" },
        h("div", { class: "modal-header" }, h("h2", { id: "modal-title" }, title)),
        h("div", { class: "modal-body" }, body),
        h("div", { class: "modal-footer" },
          h("button", { class: "btn", type: "button", onClick: () => close(false) }, cancelLabel),
          confirmBtn)));
    document.addEventListener("keydown", onKey);
    document.body.append(backdrop);
    confirmBtn.focus();
  });
}

/** A button that is visible but disabled because its feature arrives in a later phase. */
export function futureButton(label, phase, variant = "") {
  return h("button", { class: `btn ${variant}`, type: "button", disabled: true, title: `Available in Phase ${phase}` }, label);
}
