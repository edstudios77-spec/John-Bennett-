# Development progress

| Phase | Title | Status |
|---|---|---|
| 1 | Project foundation | ✅ Complete |
| 2 | UI/UX and dashboard | ✅ Complete |
| 3 | Backend and API | ✅ Complete |
| 4 | MySQL database | ⏳ Next |
| 5 | MT5 integration | Not started |
| 6 | Market analysis engine | Not started |
| 7 | Trading strategy engine | Not started |
| 8 | AI intelligence engine | Not started |
| 9 | Risk management | Not started |
| 10 | Automated trade execution | Not started |
| 11 | Backtesting and demo testing | Not started |
| 12 | Deployment and production | Not started |

## Phase 3: Backend and API

**Delivered**

- 48 documented paths covering authentication, users, dashboard, MT5 status, market data, account data,
  history, analytics, strategies, signals, orders, risk, notifications, settings, analysis and audit.
  Swagger at `/api/v1/docs`; conventions in [api.md](api.md).
- Layering: routes → services → repositories, wired in one container (`services/container.py`).
- Authentication:
  - Argon2id password hashing with strength rules.
  - 15-minute JWT access tokens and rotating 7-day refresh tokens, stored hashed. Reusing a refresh token ends the session.
  - Logout, logout-all and password change end sessions at once.
  - Login rate limiting and closable registration.
- Roles: viewer, trader and admin. The first account is admin. An admin can't demote themselves, and the last admin can't be removed.
- One error envelope with request IDs. Unhandled errors return 500 without internals.
- Structured logging (text or JSON) with a request ID on every line, and security headers (HSTS outside development).
- WebSocket `/api/v1/ws`:
  - Authenticates in the first message, never the URL.
  - Checks the Origin header and limits subscriptions.
  - Channels: quotes, account and system (shared); notifications and signals (per user).
  - Closes when the token expires; clients can re-authenticate in place.
- Development data mode: deterministic mock market and account data, labelled `source: MOCK`, `is_live: false`
  in every response and WebSocket message. Staging and production refuse to start in mock mode.
- Risk endpoints:
  - Risk profile with cross-field validation.
  - Position-size calculator that rounds down and warns.
  - Emergency stop: any trader can engage it, only an admin can release it (with an explicit acknowledgement), and everyone is notified.
- Orders, close, modify and cancel are fully validated (SL/TP sides, price rules, idempotency key) and audited,
  then refused with `TRADING_DISABLED`. The emergency stop takes precedence and returns `EMERGENCY_STOP_ACTIVE`.
- MT5 connect, technical analysis and AI analysis answer `501 FEATURE_NOT_AVAILABLE` with the phase that
  delivers them, rather than pretending.

**Verified**

- 74 backend tests pass (`pytest`):
  - Auth: registration, login, wrong credentials, rate limit, forged and expired tokens, refresh rotation and
    reuse detection, logout and logout-all, password change, deactivation.
  - Roles, the error envelope, and that the OpenAPI document lists every route with a summary and success response.
  - Mock labelling, strategies (CRUD, validation, ownership), risk sizing and profile rules, emergency stop,
    refused orders and their audit, notifications, signals, settings.
  - WebSocket: bad token, wrong first message, timeout, origin, subscriptions, streamed quotes,
    private events, re-auth after logout.
  - Production-config refusal.
- A live-server smoke test over real HTTP and WebSocket: register, login, quotes, refused order, docs,
  and streamed quotes and account updates.
- The 43 frontend unit tests still pass.

**Fixed during verification**

- Role changes from the admin API failed (request enums arrive as strings). Now coerced.
- A market BUY with its stop-loss above its take-profit passed validation. Now rejected for both sides.
- Any trader could release the emergency stop. Release now needs an admin.

**Not in this phase (by design)**

- Persistence: repositories are in memory, so data resets on restart. MySQL arrives in Phase 4.
- The frontend still shows browser-side sample data. It switches to the API in Phase 4, once data persists.
- No MT5 connection, analysis engine, strategy evaluation, AI or execution. Those are Phases 5–10.

## Phase 2: UI/UX and dashboard

**Delivered**

- App shell: sidebar navigation in 3 groups, topbar with live API status, environment,
  MT5 status and emergency-stop badges, and a permanent SAMPLE DATA banner. Off-canvas menu on mobile.
- 13 pages: Overview, Live Markets, AI Market Analysis, Active Trades, Trade History,
  Trading Strategies, Strategy Builder, Backtesting, Risk Management, Performance Analytics,
  MT5 Account, Notifications, Settings.
- TradingView Lightweight Charts v5.3.0, bundled locally: candlesticks with EMA 9/20/50/200,
  Bollinger, RSI and MACD panes, and BUY/SELL markers (EMA 20/50 cross on candle close).
  Also equity area charts and a monthly P/L histogram.
- Working controls: symbol and timeframe selectors, watchlist with simulated ticks, indicator toggles,
  strategy create/edit/duplicate/delete/activate with validation, a rule builder,
  history filters/pagination/CSV export, a backtest preview, risk-profile editing,
  a position-size calculator, emergency stop engage/release, notifications read/delete,
  and settings that persist.
- The Phase 1 health check is kept: in the topbar badge, on Overview, and in Settings → System status.

**Honesty safeguards**

- All sample data is deterministic, tagged `SAMPLE` and badged on screen. Sample trade results are
  deliberately modest (about 43% win rate, profit factor about 1.3, drawdowns present).
- The MT5 status is real ("Not connected"), not sample data.
- Analysis is labelled a "rule-based preview", not AI. Its score is a "rule agreement score",
  explicitly not a calibrated probability.
- The backtest preview fills at the next bar's open, assumes the stop fills before the target in the
  same bar, fills gaps at the worse price, and charges spread, slippage and commission.
- Order buttons are disabled with "Phase 10" tooltips. The MT5 form validates input but sends nothing,
  and clears the password field.

**Verified**

- 43 frontend unit tests pass (`npm test`): indicators (including no look-ahead), sample-data
  consistency, position sizing, backtest accounting/costs/no look-ahead, analysis output,
  validation, filters, router, CSV injection safety, formatters, store.
- 21/21 browser smoke checks pass (`npm run test:e2e`): every page loads through navigation,
  charts render, every main control responds, no console errors, and all 13 pages have
  no horizontal overflow at 390 px mobile width.
- 10 backend tests still pass.

**Fixed during verification**

- Cards in multi-column rows stretched or were offset vertically → spacing moved to a `.stack` utility.
- The watchlist clipped its Ask and Change columns → wider side column and a compact table.
- The notification tabs overflowed on mobile → card header children may now shrink, and the tabs scroll.
- The analysis HOLD explanation gave a vague reason → it now states the actual reason (e.g. overbought RSI).
- The first version of the sample data showed unrealistic returns → trades re-sized to 0.5% risk with a modest edge.

**Known limitations (by design for this phase)**

- No data comes from the backend except `/health`. Pages switch to the API in Phases 3–5.
- User-edited entities live in browser localStorage until the database arrives (Phase 4).
- The backtest preview supports only the EMA-cross + RSI template. Full rule evaluation is Phase 11.

## Phase 1: Project foundation

**Delivered**

- Folder structure for the frontend, backend, MT5 and docs
- FastAPI app factory with `.env`-based settings (validated), logging and CORS
- `GET /api/v1/health` returns status, version, environment, the live-trading flag and server UTC time
- Swagger docs at `/api/v1/docs`
- Static frontend shell (dark theme tokens) that calls the health endpoint and shows loading, connected and error states
- `requirements.txt`, `requirements-dev.txt`, `.env.example`, `.gitignore`, README

**Verified**

- 10 backend tests pass (`pytest`): health response, live trading off by default, CORS allow/deny, OpenAPI available, custom prefix, config validation
- 6 frontend tests pass (`npm test`): API client success, HTTP error, network failure, timeout, base-URL config
- Manual end-to-end check in headless Chromium, desktop and mobile widths:
  - Frontend shows "Backend connected", with no console errors
  - With the backend stopped, it shows a "Backend not reachable" error
  - "Check again" recovers once the backend is back

**Fixed during verification**

- The details panel stayed visible in the error state because the CSS `display` rule overrode the `hidden` attribute. A global `[hidden]` rule now fixes this.

**Known limitations**

- The frontend is a single status page. The full interface is Phase 2.
- No authentication yet (Phase 3).
