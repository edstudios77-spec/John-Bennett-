// Small persistent store backed by localStorage, with change subscriptions.
// Phase 2 keeps user-edited sample entities (strategies, notifications,
// settings) in the browser. Phases 3–4 move them to the backend database.
// Never store credentials here.

const PREFIX = "mt5p:";
const listeners = new Map();
const memory = new Map();

function storage() {
  try {
    const s = globalThis.localStorage;
    s.setItem(`${PREFIX}__probe`, "1");
    s.removeItem(`${PREFIX}__probe`);
    return s;
  } catch {
    return null;
  }
}

export function get(key, fallback) {
  const s = storage();
  const raw = s ? s.getItem(PREFIX + key) : memory.get(key);
  if (raw === null || raw === undefined) return typeof fallback === "function" ? fallback() : fallback;
  try {
    return JSON.parse(raw);
  } catch {
    return typeof fallback === "function" ? fallback() : fallback;
  }
}

export function set(key, value) {
  const raw = JSON.stringify(value);
  const s = storage();
  if (s) s.setItem(PREFIX + key, raw); else memory.set(key, raw);
  for (const fn of listeners.get(key) ?? []) fn(value);
  return value;
}

export function update(key, fallback, fn) {
  return set(key, fn(get(key, fallback)));
}

export function remove(key) {
  const s = storage();
  if (s) s.removeItem(PREFIX + key); else memory.delete(key);
  for (const fn of listeners.get(key) ?? []) fn(undefined);
}

export function clearAll() {
  const s = storage();
  if (s) {
    Object.keys(s).filter((k) => k.startsWith(PREFIX)).forEach((k) => s.removeItem(k));
  }
  memory.clear();
  for (const [key, fns] of listeners) fns.forEach((fn) => fn(undefined, key));
}

/** Subscribe to changes of a key. Returns an unsubscribe function. */
export function subscribe(key, fn) {
  if (!listeners.has(key)) listeners.set(key, new Set());
  listeners.get(key).add(fn);
  return () => listeners.get(key)?.delete(fn);
}
