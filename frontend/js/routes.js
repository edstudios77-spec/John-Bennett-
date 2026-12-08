// Every page in the app, grouped as they appear in the sidebar.

export const NAV = [
  {
    group: "Trading",
    items: [
      { path: "overview", title: "Overview", icon: "◧", load: () => import("./pages/overview.js") },
      { path: "markets", title: "Live Markets", icon: "◔", load: () => import("./pages/markets.js") },
      { path: "analysis", title: "AI Market Analysis", icon: "✦", load: () => import("./pages/analysis.js") },
      { path: "trades", title: "Active Trades", icon: "⇅", load: () => import("./pages/trades.js") },
      { path: "history", title: "Trade History", icon: "☰", load: () => import("./pages/history.js") },
    ],
  },
  {
    group: "Strategy",
    items: [
      { path: "strategies", title: "Trading Strategies", icon: "◈", load: () => import("./pages/strategies.js") },
      { path: "builder", title: "Strategy Builder", icon: "✎", load: () => import("./pages/builder.js") },
      { path: "backtesting", title: "Backtesting", icon: "↺", load: () => import("./pages/backtesting.js") },
    ],
  },
  {
    group: "Control",
    items: [
      { path: "risk", title: "Risk Management", icon: "⛨", load: () => import("./pages/risk.js") },
      { path: "performance", title: "Performance Analytics", icon: "▤", load: () => import("./pages/performance.js") },
      { path: "account", title: "MT5 Account", icon: "⚭", load: () => import("./pages/account.js") },
      { path: "notifications", title: "Notifications", icon: "◉", load: () => import("./pages/notifications.js") },
      { path: "settings", title: "Settings", icon: "⚙", load: () => import("./pages/settings.js") },
    ],
  },
];

export const ROUTES = Object.fromEntries(NAV.flatMap((g) => g.items).map((r) => [r.path, r]));
export const DEFAULT_PATH = "overview";
