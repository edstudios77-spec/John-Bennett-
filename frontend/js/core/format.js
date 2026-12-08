// Number, money and date formatting used across the UI.

export function fmtNumber(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return Number(value).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtMoney(value, currency = "USD", { sign = false } = {}) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const abs = Math.abs(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const prefix = value < 0 ? "-" : sign && value > 0 ? "+" : "";
  const symbol = currency === "USD" ? "$" : `${currency} `;
  return `${prefix}${symbol}${abs}`;
}

export function fmtPercent(value, digits = 1, { sign = false } = {}) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const prefix = sign && value > 0 ? "+" : "";
  return `${prefix}${Number(value).toFixed(digits)}%`;
}

export function fmtPrice(value, digits) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return Number(value).toFixed(digits);
}

export function fmtDateTime(ts) {
  if (!ts) return "—";
  const d = new Date(typeof ts === "number" && ts < 1e12 ? ts * 1000 : ts);
  return `${d.toISOString().slice(0, 10)} ${d.toISOString().slice(11, 16)} UTC`;
}

export function fmtDate(ts) {
  if (!ts) return "—";
  const d = new Date(typeof ts === "number" && ts < 1e12 ? ts * 1000 : ts);
  return d.toISOString().slice(0, 10);
}

export function fmtDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "—";
  const m = Math.round(seconds / 60);
  if (m < 60) return `${m}m`;
  const hrs = Math.floor(m / 60);
  if (hrs < 24) return `${hrs}h ${m % 60}m`;
  return `${Math.floor(hrs / 24)}d ${hrs % 24}h`;
}

/** CSS class for a signed value. */
export function signClass(value) {
  if (!value) return "";
  return value > 0 ? "pos" : "neg";
}
