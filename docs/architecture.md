# Architecture

## Layers

| Layer | Technology | Responsibility |
|---|---|---|
| Web client | HTML5, CSS3, vanilla JS (ES modules) | UI only. Holds no secrets and makes no trading decisions. |
| API | FastAPI, Pydantic | Authentication, validation, REST and WebSocket endpoints |
| Trading core | Python | Market data → analysis → strategy → signals → AI review → **risk manager** → order manager |
| MT5 connector | MetaTrader5 Python package | The only code that talks to the terminal; calls are serialised |
| Database | MySQL 8, SQLAlchemy, Alembic | Persistence, audit trail, reconciliation against MT5 |

## Non-negotiable rules

1. The Python backend is the single authority for order execution.
2. The AI advises only. It cannot place orders or bypass the risk manager.
3. The risk manager approves, rejects or escalates every automated order, and logs each decision.
4. Live trading is off by default (`LIVE_TRADING_ENABLED=false`).
5. Demo, backtest and live data are always labelled, and sample data is never shown as live.
6. Broker credentials never reach the browser.
7. Orders are idempotent and are reconciled against the broker after any reconnect or timeout.

## Backend layout conventions

- `backend/api/routes/*`: thin routers. Validate input, call a service, return a schema.
- `backend/core/`: configuration (`Settings`, read from `.env`) and logging.
- Business logic goes in service and engine modules, never in routers (from Phase 3).
- `create_app(settings)` builds the app, so tests can inject their own settings.

## Frontend layout conventions

- A single-page app with hash routing (`#/markets?symbol=EURUSD&tf=H1`). No build step; native ES modules.
- `js/routes.js` lists every page. A page module exports `{ title, render(container, ctx) }`, and
  `render` may return a cleanup function (for chart teardown, timers and subscriptions).
- `js/core/` holds pure, DOM-free logic, unit-tested with `node:test`.
- `js/components/ui.js` builds elements with `h()`, which only ever inserts **text nodes**,
  so data cannot inject HTML.
- `js/config.js`: runtime configuration (the API base URL comes from a meta tag).
- `js/api.js`: the single REST client, with timeouts and typed `ApiError`s.
- Every data view handles loading, error, empty and connected states.
- **Sample data** (`js/core/sample-data.js`) is deterministic and tagged `source: "SAMPLE"`.
  Every place that shows it carries a "Sample" badge, and a global banner says so.
  Phases 3–5 replace it with API data, page by page.
- Browser storage (`js/core/store.js`) holds only user-edited sample entities and preferences,
  **never credentials**. The MT5 password field is cleared on submit and never stored.
- Controls for later phases (order execution, MT5 connect) are visible but disabled, with a tooltip
  naming the phase that enables them.
