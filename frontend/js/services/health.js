// Backend health polling, shared by the topbar, Overview and Settings.

import { createApiClient } from "../api.js";
import { getApiBaseUrl } from "../config.js";

export const api = createApiClient(getApiBaseUrl());

const listeners = new Set();
let state = { status: "loading", health: null, error: null, latencyMs: null, checkedAt: null };
let timer = null;

function emit() { listeners.forEach((fn) => fn(state)); }

export function getHealthState() { return state; }

export function subscribeHealth(fn) {
  listeners.add(fn);
  fn(state);
  return () => listeners.delete(fn);
}

export async function checkHealth() {
  state = { ...state, status: "loading" };
  emit();
  const started = performance.now();
  try {
    const health = await api.getHealth();
    state = { status: "ok", health, error: null, latencyMs: Math.round(performance.now() - started), checkedAt: new Date() };
  } catch (err) {
    state = { status: "error", health: null, error: err.message, latencyMs: null, checkedAt: new Date() };
  }
  emit();
  return state;
}

export function startHealthPolling(intervalMs = 30000) {
  if (timer) return;
  checkHealth();
  timer = setInterval(checkHealth, intervalMs);
}
