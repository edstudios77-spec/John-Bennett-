// Shared client-side state keys and accessors for user-editable sample data.

import * as store from "../core/store.js";
import { defaultNotifications, defaultRiskProfile, defaultStrategies } from "../core/sample-data.js";

export const KEYS = {
  strategies: "strategies",
  notifications: "notifications",
  riskProfile: "riskProfile",
  emergencyStop: "emergencyStop",
  settings: "settings",
  watchlist: "watchlist",
};

export const DEFAULT_SETTINGS = {
  defaultSymbol: "EURUSD",
  defaultTimeframe: "H1",
  timeDisplay: "utc",
  simulateTicks: true,
  notifyTrades: true,
  notifySignals: true,
  notifyRisk: true,
  notifySystem: true,
  confirmDangerousActions: true,
};

export const getStrategies = () => store.get(KEYS.strategies, defaultStrategies);
export const saveStrategies = (list) => store.set(KEYS.strategies, list);

export const getNotifications = () => store.get(KEYS.notifications, defaultNotifications);
export const saveNotifications = (list) => store.set(KEYS.notifications, list);
export const unreadCount = () => getNotifications().filter((n) => !n.read).length;

export const getRiskProfile = () => ({ ...defaultRiskProfile(), ...store.get(KEYS.riskProfile, {}) });
export const saveRiskProfile = (p) => store.set(KEYS.riskProfile, p);

export const getEmergencyStop = () => store.get(KEYS.emergencyStop, { active: false, since: null });
export const setEmergencyStop = (active) => store.set(KEYS.emergencyStop, { active, since: active ? new Date().toISOString() : null });

export const getSettings = () => ({ ...DEFAULT_SETTINGS, ...store.get(KEYS.settings, {}) });
export const saveSettings = (s) => store.set(KEYS.settings, s);

export { store };
