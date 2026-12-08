// Application bootstrap: navigation, routing and the global status indicators.

import { h, replace } from "./core/dom.js";
import { createRouter } from "./core/router.js";
import * as store from "./core/store.js";
import { errorState } from "./components/ui.js";
import { DEFAULT_PATH, NAV, ROUTES } from "./routes.js";
import { startHealthPolling, subscribeHealth } from "./services/health.js";
import { KEYS, getEmergencyStop, unreadCount } from "./services/app-state.js";

const $ = (id) => document.getElementById(id);
const app = $("app");
const view = $("view");

// ---------- Navigation ----------

function renderNav() {
  const count = unreadCount();
  replace($("nav"), NAV.map((group) =>
    h("div", { class: "nav-group" },
      h("div", { class: "nav-group-title" }, group.group),
      group.items.map((item) =>
        h("a", { class: "nav-link", href: `#/${item.path}`, dataset: { path: item.path } },
          h("span", { class: "nav-icon", "aria-hidden": "true" }, item.icon),
          h("span", {}, item.title),
          item.path === "notifications" && count > 0 ? h("span", { class: "nav-count", "aria-label": `${count} unread` }, String(count)) : null)))));
}

function setActiveNav(path) {
  document.querySelectorAll(".nav-link").forEach((a) => {
    if (a.dataset.path === path) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
}

function setNavOpen(open) {
  app.dataset.navOpen = String(open);
  $("menu-toggle").setAttribute("aria-expanded", String(open));
}

$("menu-toggle").addEventListener("click", () => setNavOpen(app.dataset.navOpen !== "true"));
$("scrim").addEventListener("click", () => setNavOpen(false));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") setNavOpen(false); });

// ---------- Status badges ----------

subscribeHealth(({ status, health, error }) => {
  const backend = $("backend-badge");
  backend.className = `badge ${status === "ok" ? "positive" : status === "error" ? "negative" : "warning"}`;
  backend.title = status === "ok" ? "Backend API connected" : status === "error" ? `Backend API unreachable: ${error}` : "Checking backend…";
  backend.querySelector(".badge-label").textContent = status === "ok" ? "API online" : status === "error" ? "API offline" : "API …";

  const env = $("env-badge");
  if (health) {
    const live = health.live_trading_enabled;
    env.textContent = live ? "LIVE TRADING" : `ENV: ${health.environment.toUpperCase()}`;
    env.className = `badge ${live ? "negative" : "accent"}`;
  } else {
    env.textContent = "ENV: unknown";
    env.className = "badge";
  }
});

function renderEmergencyBadge() {
  const { active } = getEmergencyStop();
  const el = $("estop-badge");
  el.hidden = !active;
  el.className = "badge negative";
  el.textContent = "EMERGENCY STOP";
  el.title = "Emergency stop is engaged (UI preview)";
}

store.subscribe(KEYS.notifications, () => { renderNav(); setActiveNav(currentPath); });
store.subscribe(KEYS.emergencyStop, renderEmergencyBadge);

// ---------- Router ----------

let currentPath = DEFAULT_PATH;

const router = createRouter({
  routes: ROUTES,
  defaultPath: DEFAULT_PATH,
  container: view,
  onNavigate: ({ path, title }) => {
    currentPath = path;
    setActiveNav(path);
    setNavOpen(false);
    $("page-title").textContent = title;
    document.title = `${title} · AI MT5 Trading Platform`;
    window.scrollTo(0, 0);
  },
  onError: (err, path) => {
    console.error(`Failed to render page "${path}"`, err);
    replace(view, errorState({
      title: "This page failed to load",
      message: err.message,
      onRetry: () => router.resolve(),
    }));
  },
});

renderNav();
renderEmergencyBadge();
startHealthPolling();
router.start();
