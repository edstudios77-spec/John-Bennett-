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

- `js/config.js`: runtime configuration (the API base URL comes from a meta tag).
- `js/api.js`: the single REST client, with timeouts and typed `ApiError`s.
- Every data view must handle loading, error, empty and connected states.
