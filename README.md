# AI MT5 Trading Platform

A web-based trading platform that connects to MetaTrader 5. It is planned to
provide market analysis, rule-based strategies, AI-assisted signal review, an
independent risk manager and automated execution.

> **Status: Phase 4 of 12 (database).** The interface (13 pages), a REST + WebSocket API, and a
> MySQL 8 database (20 tables, Alembic migrations) are built. Accounts, strategies, risk settings,
> notifications, the emergency stop and the audit trail now survive restarts; MT5 passwords are
> stored encrypted. Market and account data are **generated mock data**, labelled `source: MOCK` and
> `is_live: false` everywhere. No MT5 connection, real market data or order execution exists yet:
> order endpoints validate and audit requests, then refuse them. Live trading is disabled by default
> and must stay disabled until all safety phases have passed.

## Architecture

```
Browser (HTML/CSS/JS)  ──REST / WebSocket──▶  FastAPI backend  ──▶  Trading core  ──▶  MT5 connector  ──▶  MetaTrader 5
                                                     │
                                                     └──▶ MySQL 8 (SQLAlchemy + Alembic)
```

The Python backend is the single authority for order execution. See
[docs/architecture.md](docs/architecture.md) for details and
[docs/progress.md](docs/progress.md) for phase status.

## Project structure

```
.
├── backend/              FastAPI application (Python package)
│   ├── api/              HTTP layer: routers, auth dependencies
│   │   └── routes/       one module per API area, plus the WebSocket endpoint
│   ├── core/             configuration, logging, errors, middleware, rate limiting
│   ├── auth/             password hashing (Argon2id) and tokens (JWT)
│   ├── schemas/          Pydantic request/response contracts
│   ├── services/         business logic (auth, market, strategies, risk, orders, ...)
│   ├── db/               SQLAlchemy models (20 tables), sessions, migrations/, seed script
│   ├── repositories/     data access (SQLAlchemy), returns domain objects
│   ├── domain/           internal data models
│   ├── engine/           trading core; market_data/ has the mock provider
│   ├── websocket/        connection manager and channel publishing
│   ├── mt5/              MT5 connector (Phase 5)
│   ├── tests/            pytest suite
│   ├── main.py           app factory / ASGI entry point
│   └── __main__.py       `python -m backend` launcher
├── frontend/             static single-page app, no build step
│   ├── index.html        app shell (sidebar, topbar, sample-data banner)
│   ├── css/              main (tokens), layout, components, pages
│   ├── js/
│   │   ├── app.js        bootstrap: navigation, router, status badges
│   │   ├── routes.js     the 13 pages and sidebar groups
│   │   ├── api.js, config.js
│   │   ├── core/         pure logic: indicators, sample data, router, store, risk math, previews
│   │   ├── components/   UI kit (cards, tables, forms, modal, toasts) and chart wrapper
│   │   ├── services/     backend health polling, browser-stored state
│   │   └── pages/        one module per page
│   ├── vendor/           TradingView Lightweight Charts (Apache-2.0)
│   ├── assets/
│   └── tests/            unit tests (node:test) and e2e/ browser smoke test
├── mt5/experts/          optional MQL5 code (only if ever needed)
├── docs/                 architecture, API, database and progress documentation
├── scripts/              operational scripts (later phases)
├── requirements.txt      runtime Python dependencies
├── requirements-dev.txt  + test dependencies
├── .env.example          configuration template
├── alembic.ini           migration configuration (reads DATABASE_URL from .env)
├── docker-compose.yml    local MySQL 8 for development
└── pytest.ini
```

## Prerequisites

- Python 3.11 or newer (developed on 3.13)
- Node.js 18 or newer (only to run the frontend tests)
- Git

## Installation

Run every command from the project root.

**1. Create a virtual environment**

macOS / Linux:

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

Windows (PowerShell):

```powershell
py -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

**2. Install dependencies**

```bash
pip install -r requirements-dev.txt
```

**3. Create your configuration**

```bash
cp .env.example .env
```

(Windows: `copy .env.example .env`.) Edit `.env` if you need other ports or
origins. Never commit `.env`.

**4. Choose a database**

Without `DATABASE_URL`, development uses a local SQLite file (`data/dev.sqlite3`), so
no database server is needed. To use MySQL 8 (required for staging and production):

```bash
docker compose up -d mysql
```

Then set `DATABASE_URL` in `.env` as shown in `.env.example`. Migrations run
automatically at startup in development. Elsewhere run them yourself, after a backup:

```bash
alembic upgrade head
```

Optional development data (three users, an example strategy, notifications):

```bash
python -m backend.db.seed
```

Set `SECRET_KEY` in `.env` so logins survive restarts. See [docs/database.md](docs/database.md).

## Running

**Backend** (http://127.0.0.1:8000):

```bash
python -m backend
```

Or run uvicorn directly:

```bash
uvicorn backend.main:create_app --factory --reload
```

- Health check: http://127.0.0.1:8000/api/v1/health
- API docs (Swagger): http://127.0.0.1:8000/api/v1/docs
- API conventions, errors, roles and the WebSocket protocol: [docs/api.md](docs/api.md)

To try the API in Swagger: open the docs and register with **POST /auth/register**
(the first account becomes admin). Log in with **POST /auth/login**, copy the
`access_token`, and paste it into **Authorize**. Without `SECRET_KEY` in `.env`,
development uses a random key, so you need to log in again after each restart.

**Frontend** (http://localhost:5500), in a second terminal:

```bash
python -m http.server 5500 --directory frontend
```

Open http://localhost:5500. The topbar badge shows **API online** when the
frontend reaches the backend and **API offline** when it does not. The full
status card, with **Check again**, is under **Settings → System status**.
The purple banner and "Sample" badges mark generated data. The **MT5 offline**
badge is real: no terminal is connected until Phase 5.

The interface works even when the backend is offline, because its pages still use
browser-side sample data. They switch to the API in Phase 5, when real MT5 data is available. Strategies, risk profile, notifications and settings
you edit are saved in the browser's localStorage. Reset them under
**Settings → Local data**.

The frontend reads the API address from the `api-base-url` meta tag in
`frontend/index.html`. The backend only accepts browser requests from origins
listed in `CORS_ORIGINS`.

## Tests

Backend (each test gets a fresh database built by the real migrations):

```bash
pytest
```

The same suite against MySQL (use an empty, dedicated test database: it is wiped):

```bash
TEST_DATABASE_URL="mysql+pymysql://trading:change-me-local-only@127.0.0.1:3306/trading_test?charset=utf8mb4" pytest
```

Frontend unit tests (from the `frontend` folder):

```bash
npm test
```

Frontend browser smoke test. This needs Playwright and Chromium, and the
backend and frontend must both be running:

```bash
npm i -D playwright
```

```bash
npx playwright install chromium
```

```bash
npm run test:e2e
```

## Configuration reference

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | AI MT5 Trading Platform | Display name |
| `APP_ENV` | development | development, staging or production |
| `LOG_LEVEL` | INFO | DEBUG, INFO, WARNING, ERROR |
| `LOG_FORMAT` | text | text, or json for servers |
| `API_HOST` / `API_PORT` | 127.0.0.1 / 8000 | Bind address for `python -m backend` |
| `API_PREFIX` | /api/v1 | Prefix for every API route |
| `CORS_ORIGINS` | localhost:5500 and 127.0.0.1:5500 | Comma-separated allowed frontend origins (also checked for WebSockets). `*` is refused outside development |
| `SECRET_KEY` | (random in development) | Signs access tokens. Required, 32+ characters, in staging and production |
| `ACCESS_TOKEN_MINUTES` / `REFRESH_TOKEN_DAYS` | 15 / 7 | Token lifetimes |
| `ALLOW_REGISTRATION` | true | Initial value. Admins can change it at runtime |
| `LOGIN_RATE_LIMIT` / `LOGIN_RATE_WINDOW_SECONDS` | 10 / 300 | Failed logins allowed per IP and email in the window |
| `DATABASE_URL` | (SQLite file in development) | MySQL URL. Required outside development |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | 5 / 10 | Connection pool |
| `DB_POOL_TIMEOUT_SECONDS` / `DB_POOL_RECYCLE_SECONDS` | 10 / 1800 | Wait for a connection; renew connections before MySQL closes them |
| `DB_AUTO_MIGRATE` | on in development | Apply migrations at startup. Off elsewhere: the server refuses to start on an old schema |
| `CREDENTIALS_KEYS` | (temporary in development) | Fernet key(s) encrypting stored MT5 passwords. Required outside development |
| `DATA_MODE` | mock | `mock`: generated data, development only. `mt5`: the connector (Phase 5) |
| `MOCK_TICK_INTERVAL_SECONDS` | 1.0 | How often mock quotes stream over WebSocket |
| `WS_AUTH_TIMEOUT_SECONDS` / `WS_MAX_SUBSCRIPTIONS` | 10 / 50 | WebSocket limits |
| `LIVE_TRADING_ENABLED` | false | Safety flag. Must stay false until Phase 12 checks pass |

## Deployment

**Frontend preview (public): https://ai-mt5-trading-platform.vercel.app**

Vercel project `ai-mt5-trading-platform`, serving `frontend/` as a static site with no build step.
`frontend/vercel.json` sets the security headers: CSP, no framing, nosniff, referrer and permissions policies.
`frontend/.vercelignore` keeps tests out of the deployment.

What the preview shows: the full interface with its **sample data** (clearly labelled). The topbar says
**API offline**, because the backend is not deployed. The backend needs MySQL and, from Phase 5, the MT5
terminal on Windows. It is deployed to a Windows VPS in Phase 12, and the frontend's `api-base-url` is then pointed at it.

## Disclaimer

Trading carries risk. Backtests and demo results do not guarantee future
performance. Do not connect a live account until the platform has been tested
on a demo account and every risk control has been verified.
