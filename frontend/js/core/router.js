// Hash-based router: #/overview, #/markets?symbol=EURUSD, ...
// A page module exports `default { title, render(container, ctx) }`.
// render may return a cleanup function, which runs before the next page mounts.

export function parseHash(hash) {
  const raw = (hash || "").replace(/^#\/?/, "");
  const [path, query = ""] = raw.split("?");
  return { path: path || "", params: Object.fromEntries(new URLSearchParams(query)) };
}

export function buildHash(path, params = {}) {
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")).toString();
  return `#/${path}${qs ? `?${qs}` : ""}`;
}

export function createRouter({ routes, defaultPath, container, onNavigate, onError, win = globalThis.window }) {
  let cleanup = null;
  let token = 0;

  async function resolve() {
    const { path, params } = parseHash(win.location.hash);
    if (!routes[path]) {
      win.location.replace(buildHash(defaultPath));
      return;
    }
    const current = ++token;
    if (typeof cleanup === "function") {
      try { cleanup(); } catch (err) { console.error(err); }
    }
    cleanup = null;
    try {
      const mod = await routes[path].load();
      if (current !== token) return; // a newer navigation started
      const page = mod.default;
      onNavigate?.({ path, params, title: page.title ?? routes[path].title });
      container.replaceChildren();
      cleanup = await page.render(container, { params, navigate });
    } catch (err) {
      if (current !== token) return;
      onError?.(err, path);
    }
  }

  function navigate(path, params) {
    const hash = buildHash(path, params);
    if (win.location.hash === hash) resolve();
    else win.location.hash = hash;
  }

  return {
    start() {
      win.addEventListener("hashchange", resolve);
      return resolve();
    },
    navigate,
    resolve,
  };
}
