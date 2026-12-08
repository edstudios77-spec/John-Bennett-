import { h, replace } from "../core/dom.js";
import { fmtDateTime } from "../core/format.js";
import { badge, card, confirmDialog, emptyState, pageHeader, sampleBadge, tabs, toast } from "../components/ui.js";
import { getNotifications, saveNotifications } from "../services/app-state.js";

const FILTERS = [
  { value: "all", label: "All" }, { value: "unread", label: "Unread" }, { value: "trade", label: "Trades" },
  { value: "signal", label: "Signals" }, { value: "risk", label: "Risk" }, { value: "system", label: "System" },
];

export function filterNotifications(list, filter) {
  if (filter === "all") return list;
  if (filter === "unread") return list.filter((n) => !n.read);
  return list.filter((n) => n.category === filter);
}

export default {
  title: "Notifications",
  render(root) {
    let filter = "all";
    const tabsEl = h("div");
    const listEl = h("div");

    const update = (fn) => { saveNotifications(fn(getNotifications())); render(); };

    function render() {
      const all = getNotifications().sort((a, b) => b.time - a.time);
      replace(tabsEl, tabs({
        items: FILTERS.map((f) => ({ ...f, count: filterNotifications(all, f.value).length })),
        value: filter,
        onChange: (v) => { filter = v; render(); },
      }));
      const list = filterNotifications(all, filter);
      if (!list.length) { replace(listEl, emptyState({ title: "No notifications", message: filter === "all" ? "You're all caught up." : "Nothing in this category." })); return; }
      replace(listEl, h("ul", { class: "list" }, list.map((n) =>
        h("li", { class: `list-item notif ${n.read ? "" : "unread"}` },
          h("span", { class: `notif-sev ${n.severity}`, "aria-hidden": "true" }),
          h("div", { class: "list-item-main" },
            h("div", { class: "list-item-title" }, n.title),
            h("div", { class: "small" }, n.message),
            h("div", { class: "list-item-meta" }, badge(n.category), " ", fmtDateTime(n.time), " ", n.source === "SAMPLE" ? sampleBadge("Sample") : null)),
          h("div", { class: "toolbar" },
            h("button", { class: "btn sm ghost", type: "button", onClick: () => update((l) => l.map((x) => (x.id === n.id ? { ...x, read: !x.read } : x))) }, n.read ? "Mark unread" : "Mark read"),
            h("button", { class: "btn sm ghost", type: "button", "aria-label": `Delete ${n.title}`, onClick: () => { update((l) => l.filter((x) => x.id !== n.id)); toast("Notification deleted", "info"); } }, "Delete"))))));
    }

    root.append(
      pageHeader("Notifications", "Trade, signal, risk and system events.", [
        h("button", { class: "btn", type: "button", onClick: () => { update((l) => l.map((x) => ({ ...x, read: true }))); toast("All marked as read", "success"); } }, "Mark all read"),
        h("button", { class: "btn", type: "button", onClick: async () => {
          const read = getNotifications().filter((n) => n.read).length;
          if (!read) { toast("No read notifications to clear", "info"); return; }
          if (!(await confirmDialog({ title: "Clear read notifications?", body: h("p", { style: { margin: 0 } }, `${read} read notification(s) will be removed.`), confirmLabel: "Clear", variant: "danger" }))) return;
          update((l) => l.filter((x) => !x.read));
          toast(`Cleared ${read} notification(s)`, "success");
        } }, "Clear read"),
      ]),
      card({ title: tabsEl, flush: true, body: listEl }));
    render();
  },
};
