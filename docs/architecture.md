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

Requests flow **route → service → repository**, and each layer only talks to the next one:

| Package | Holds | Rule |
|---|---|---|
| `api/routes/*` | Routers | Thin: declare the contract (schemas, status codes, documented errors), check the role, call one service |
| `api/deps.py` | Dependencies | `current_user`, `require_trader`, `require_admin`, `get_services` |
| `schemas/` | Pydantic models | Every request and response. Validation lives here (ranges, cross-field rules) |
| `services/` | Business logic | Ownership checks, idempotency, audit entries, events. No HTTP types |
| `repositories/` | Data access | SQLAlchemy. Takes and returns domain objects; services never see sessions or ORM rows |
| `db/` | Persistence | Models (20 tables), `Database` (pool, transactions, retries), Alembic migrations, seed. See [database.md](database.md) |
| `domain/` | Internal models | Dataclasses the services and repositories exchange |
| `engine/market_data/` | `MarketDataProvider` | `MockMarketDataProvider` now; the MT5 connector implements the same interface in Phase 5 |
| `websocket/` | `ConnectionManager` | Channels and thread-safe `publish()` |
| `core/` | Cross-cutting | Settings, logging (text/JSON with request IDs), errors, middleware, rate limiting |

- `create_app(settings, services=None)` builds the app. Run it with `uvicorn backend.main:create_app --factory`, so
  nothing connects to the database on import. `build_services(settings)` is the single place where
  dependencies are wired: it opens the database, checks or applies migrations, and syncs symbols.
  Tests inject settings, a database or replacement services.
- Multi-step operations that must be atomic run inside `db.unit_of_work()`.
- Errors are raised as `AppError` subclasses and rendered by one handler into the standard envelope.
- Sensitive actions (login, password change, role change, risk-profile change, emergency stop, order attempts,
  MT5 connect) write an append-only audit entry. Passwords never appear in it.
- Settings refuse unsafe production setups at startup: mock data, a missing or short `SECRET_KEY`, or a `*` CORS origin.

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
