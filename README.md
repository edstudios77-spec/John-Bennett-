# AI MT5 Trading Platform

A web-based trading platform that connects to MetaTrader 5. It is planned to
provide market analysis, rule-based strategies, AI-assisted signal review, an
independent risk manager and automated execution.

> **Status: Phase 1 of 12 (foundation).** There is no market data, strategy or
> trading functionality yet. Live trading is disabled by default and must stay
> disabled until all safety phases have passed.

## Architecture

```
Browser (HTML/CSS/JS)  ──REST / WebSocket──▶  FastAPI backend  ──▶  Trading core  ──▶  MT5 connector  ──▶  MetaTrader 5
                                                     │
                                                     └──▶ MySQL (Phase 4)
```

The Python backend is the single authority for order execution. See
[docs/architecture.md](docs/architecture.md) for details and
[docs/progress.md](docs/progress.md) for phase status.

## Project structure

```
.
├── backend/              FastAPI application (Python package)
│   ├── api/              HTTP routers only
│   │   └── routes/       one module per API area
│   ├── core/             configuration, logging
│   ├── mt5/              MT5 connector (Phase 5)
│   ├── tests/            pytest suite
│   ├── main.py           app factory / ASGI entry point
│   └── __main__.py       `python -m backend` launcher
├── frontend/             static site, no build step
│   ├── index.html
│   ├── css/  js/  pages/  components/  assets/
│   └── tests/            Node built-in test runner
├── mt5/experts/          optional MQL5 code (only if ever needed)
├── docs/                 architecture and progress documentation
├── scripts/              operational scripts (later phases)
├── requirements.txt      runtime Python dependencies
├── requirements-dev.txt  + test dependencies
├── .env.example          configuration template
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

## Running

**Backend** (http://127.0.0.1:8000):

```bash
python -m backend
```

Or run uvicorn directly:

```bash
uvicorn backend.main:app --reload
```

- Health check: http://127.0.0.1:8000/api/v1/health
- API docs (Swagger): http://127.0.0.1:8000/api/v1/docs

**Frontend** (http://localhost:5500), in a second terminal:

```bash
python -m http.server 5500 --directory frontend
```

Open http://localhost:5500. The status card turns green with
"Backend connected" when the frontend reaches the API. If the backend is
stopped, it shows a red "Backend not reachable" message. Use **Check again**
to retry.

The frontend reads the API address from the `api-base-url` meta tag in
`frontend/index.html`. The backend only accepts browser requests from origins
listed in `CORS_ORIGINS`.

## Tests

Backend:

```bash
pytest
```

Frontend (from the `frontend` folder):

```bash
npm test
```

## Configuration reference

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | AI MT5 Trading Platform | Display name |
| `APP_ENV` | development | development, staging or production |
| `LOG_LEVEL` | INFO | DEBUG, INFO, WARNING, ERROR |
| `API_HOST` / `API_PORT` | 127.0.0.1 / 8000 | Bind address for `python -m backend` |
| `API_PREFIX` | /api/v1 | Prefix for every API route |
| `CORS_ORIGINS` | localhost:5500 and 127.0.0.1:5500 | Comma-separated allowed frontend origins |
| `LIVE_TRADING_ENABLED` | false | Safety flag. Must stay false until Phase 12 checks pass |

## Disclaimer

Trading carries risk. Backtests and demo results do not guarantee future
performance. Do not connect a live account until the platform has been tested
on a demo account and every risk control has been verified.
