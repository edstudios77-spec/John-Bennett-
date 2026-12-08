// Strategy configuration model: operands, operators and validation.
// Shared by the Strategy Builder and Strategies pages. Phase 7 moves
// validation and evaluation to the backend, using the same shape.

export const OPERANDS = [
  { value: "CLOSE", label: "Close price" },
  { value: "EMA_FAST", label: "EMA fast" },
  { value: "EMA_SLOW", label: "EMA slow" },
  { value: "EMA_200", label: "EMA 200" },
  { value: "RSI", label: "RSI" },
  { value: "MACD", label: "MACD line" },
  { value: "MACD_SIGNAL", label: "MACD signal" },
  { value: "MACD_HIST", label: "MACD histogram" },
  { value: "BB_UPPER", label: "BB upper" },
  { value: "BB_MIDDLE", label: "BB middle" },
  { value: "BB_LOWER", label: "BB lower" },
  { value: "ATR", label: "ATR" },
  { value: "VALUE", label: "Value…" },
];

export const OPERATORS = [
  { value: ">", label: "is above" },
  { value: "<", label: "is below" },
  { value: "crosses_above", label: "crosses above" },
  { value: "crosses_below", label: "crosses below" },
  { value: "crosses_against", label: "crosses against position" },
];

export const SESSIONS = [
  { value: "asia", label: "Asia (00:00–09:00 UTC)" },
  { value: "london", label: "London (07:00–16:00 UTC)" },
  { value: "newyork", label: "New York (12:00–21:00 UTC)" },
];

export const SL_MODES = [
  { value: "pips", label: "Fixed pips" },
  { value: "atr", label: "ATR multiple" },
  { value: "swing", label: "Last swing high/low" },
];

export const TP_MODES = [
  { value: "pips", label: "Fixed pips" },
  { value: "atr", label: "ATR multiple" },
  { value: "rr", label: "Reward:risk ratio" },
];

const operandLabel = (v) => OPERANDS.find((o) => o.value === v)?.label ?? v;
const operatorLabel = (v) => OPERATORS.find((o) => o.value === v)?.label ?? v;

export function describeRule(rule) {
  const right = rule.right === "VALUE" ? String(rule.value) : operandLabel(rule.right);
  return `${operandLabel(rule.left)} ${operatorLabel(rule.op)} ${right}`;
}

export function newId(prefix = "id") {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
}

export function blankStrategy() {
  return {
    id: null,
    name: "",
    description: "",
    symbol: "EURUSD",
    timeframe: "H1",
    active: false,
    indicators: { emaFast: 20, emaSlow: 50, rsiPeriod: 14, rsiBuyAbove: 50, rsiSellBelow: 50, atrPeriod: 14 },
    entryRules: [],
    exitRules: [],
    stopLoss: { mode: "atr", value: 1.5 },
    takeProfit: { mode: "rr", value: 2 },
    sessions: ["london", "newyork"],
    maxOpenTrades: 1,
    maxTradesPerDay: 3,
    candleCloseConfirmation: true,
  };
}

const isInt = (v) => Number.isInteger(v);

/** Returns a map of field → error message. Empty when valid. */
export function validateStrategy(s, existing = []) {
  const e = {};
  const name = (s.name ?? "").trim();
  if (!name) e.name = "Name is required.";
  else if (name.length > 60) e.name = "Name must be 60 characters or fewer.";
  else if (existing.some((o) => o.id !== s.id && o.name.trim().toLowerCase() === name.toLowerCase())) e.name = "A strategy with this name already exists.";

  const ind = s.indicators ?? {};
  if (!isInt(ind.emaFast) || ind.emaFast < 2 || ind.emaFast > 500) e.emaFast = "Whole number from 2 to 500.";
  if (!isInt(ind.emaSlow) || ind.emaSlow < 2 || ind.emaSlow > 500) e.emaSlow = "Whole number from 2 to 500.";
  if (!e.emaFast && !e.emaSlow && ind.emaFast >= ind.emaSlow) e.emaSlow = "Slow EMA must be longer than fast EMA.";
  if (!isInt(ind.rsiPeriod) || ind.rsiPeriod < 2 || ind.rsiPeriod > 100) e.rsiPeriod = "Whole number from 2 to 100.";
  if (!isInt(ind.atrPeriod) || ind.atrPeriod < 2 || ind.atrPeriod > 100) e.atrPeriod = "Whole number from 2 to 100.";

  const buy = (s.entryRules ?? []).filter((r) => r.side === "BUY");
  const sell = (s.entryRules ?? []).filter((r) => r.side === "SELL");
  if (!buy.length && !sell.length) e.entryRules = "Add at least one BUY or SELL entry rule.";
  for (const r of [...(s.entryRules ?? []), ...(s.exitRules ?? [])]) {
    if (r.right === "VALUE" && !Number.isFinite(r.value)) { e.rules = "Every rule compared with a value needs a number."; break; }
    if (r.left === r.right) { e.rules = "A rule cannot compare an operand with itself."; break; }
  }

  if (!(s.stopLoss?.value > 0)) e.stopLoss = "Stop-loss is required and must be greater than zero.";
  if (!(s.takeProfit?.value > 0)) e.takeProfit = "Take-profit must be greater than zero.";
  if (!s.sessions?.length) e.sessions = "Select at least one trading session.";
  if (!isInt(s.maxOpenTrades) || s.maxOpenTrades < 1 || s.maxOpenTrades > 20) e.maxOpenTrades = "Whole number from 1 to 20.";
  if (!isInt(s.maxTradesPerDay) || s.maxTradesPerDay < 1 || s.maxTradesPerDay > 100) e.maxTradesPerDay = "Whole number from 1 to 100.";
  return e;
}
