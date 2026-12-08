import { createApiClient } from "./api.js";
import { getApiBaseUrl } from "./config.js";

const api = createApiClient(getApiBaseUrl());
const $ = (id) => document.getElementById(id);

function setStatus(state, text) {
  $("status-dot").dataset.state = state;
  $("status-text").textContent = text;
}

function renderHealth(health, latencyMs) {
  $("detail-api").textContent = api.baseUrl;
  $("detail-version").textContent = health.version;
  $("detail-env").textContent = health.environment;
  $("detail-live").textContent = health.live_trading_enabled ? "ENABLED" : "Disabled";
  $("detail-time").textContent = health.server_time_utc;
  $("detail-latency").textContent = `${latencyMs} ms`;
  $("status-details").hidden = false;

  const badge = $("env-badge");
  badge.textContent = `Environment: ${health.environment}${health.live_trading_enabled ? " · LIVE" : ""}`;
  badge.dataset.live = String(health.live_trading_enabled);
}

async function checkHealth() {
  const button = $("refresh-btn");
  button.disabled = true;
  setStatus("loading", "Checking backend connection…");
  const started = performance.now();
  try {
    const health = await api.getHealth();
    renderHealth(health, Math.round(performance.now() - started));
    setStatus("ok", `Backend connected — ${health.app_name}`);
  } catch (err) {
    $("status-details").hidden = true;
    setStatus("error", `Backend not reachable at ${api.baseUrl} (${err.message})`);
  } finally {
    button.disabled = false;
  }
}

$("refresh-btn").addEventListener("click", checkHealth);
checkHealth();
