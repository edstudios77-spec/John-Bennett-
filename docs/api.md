# API reference

The interactive contract is generated from the code and always current:

- Swagger UI: `http://127.0.0.1:8000/api/v1/docs`
- ReDoc: `http://127.0.0.1:8000/api/v1/redoc`
- OpenAPI JSON: `http://127.0.0.1:8000/api/v1/openapi.json`

This page covers the conventions those documents don't explain.

## Conventions

- Every path starts with `API_PREFIX` (default `/api/v1`).
- JSON in and out. Timestamps are ISO-8601 UTC.
- Authenticate with `Authorization: Bearer <access_token>`. Everything except `/health`, `/auth/register`,
  `/auth/login`, `/auth/refresh` and the docs needs a token.
- Every response carries an `X-Request-ID` header. Send your own (1–64 characters from `A-Z a-z 0-9 - _ .`)
  to trace a request through the logs.
- Lists are paginated with `limit` and `offset` and return `{"items": [...], "total": N, "limit", "offset"}`.

## Errors

Every error has the same shape:

```json
{
  "error": { "code": "VALIDATION_FAILED", "message": "Request validation failed",
             "details": [{ "location": ["body", "volume"], "message": "Input should be greater than 0", "type": "greater_than" }] },
  "request_id": "5f0c…"
}
```

| Status | `code` | Meaning |
|---|---|---|
| 401 | `UNAUTHENTICATED` | Missing, invalid or expired token, or the session has ended |
| 403 | `FORBIDDEN` | Your role may not do this |
| 403 | `TRADING_DISABLED` | Order execution is not available in this build. Nothing was sent |
| 403 | `EMERGENCY_STOP_ACTIVE` | The emergency stop blocks new orders |
| 404 | `NOT_FOUND` | Missing, or it belongs to someone else (the two aren't distinguished) |
| 409 | `CONFLICT` | Duplicate (email, strategy name, signal) or invalid state change |
| 422 | `VALIDATION_FAILED` | Input failed validation. `details` lists each problem |
| 429 | `RATE_LIMITED` | Too many attempts. See the `Retry-After` header |
| 501 | `FEATURE_NOT_AVAILABLE` | Arrives in a later phase. `details.phase` says which |
| 503 | `SERVICE_UNAVAILABLE` | The database could not be reached after retries. Nothing was half-written. Try again |
| 500 | `INTERNAL_ERROR` | Unexpected. Internals are logged, never returned |

## Authentication

| Endpoint | Notes |
|---|---|
| `POST /auth/register` | The first account becomes **admin**, later ones **trader**. Password: 10–128 characters, 3 of 4 character classes, must not contain the email name. 5 per IP per hour. Admins can close registration |
| `POST /auth/login` | Returns `access_token` (15 min), `refresh_token` (7 days) and the user. Wrong email and wrong password give the same answer. 10 failures per IP and email in 5 minutes give 429 |
| `POST /auth/refresh` | Rotates: returns a new pair, and the old refresh token stops working. **Reusing an old refresh token ends the whole session**, the way a stolen-token replay would |
| `POST /auth/logout` | Ends this session (send its refresh token) |
| `POST /auth/logout-all` | Ends every session. Existing access tokens stop working immediately |
| `POST /auth/change-password` | Ends every session. Log in again with the new password |

Passwords are hashed with Argon2id. Refresh tokens are stored only as SHA-256 hashes.

### Roles

| Role | Can |
|---|---|
| viewer | Read market, account, history, analytics, strategies, risk and notifications; use the position-size calculator |
| trader | The above, plus create and edit strategies, edit their risk profile, submit orders (refused in this build) and engage the emergency stop |
| admin | Everything, plus manage users, change system settings, release the emergency stop, connect MT5 and read the audit log |

## Endpoint groups

| Group | Paths |
|---|---|
| System | `GET /health` (includes `database: ok/unavailable`), `GET /dashboard/summary`, `GET/PUT /settings/me`, `GET/PATCH /settings/system`, `GET /audit` |
| Users | `PATCH /users/me`, `GET /users`, `GET/PATCH /users/{id}` |
| Market | `GET /market/symbols`, `GET /market/symbols/{symbol}`, `GET /market/quotes?symbols=`, `GET /market/candles?symbol=&timeframe=&count=&end=` |
| Account | `GET /account`, `GET /account/positions`, `GET /account/orders`, `GET /trades/history`, `GET /analytics/performance` |
| Strategies | `GET/POST /strategies`, `GET/PATCH/DELETE /strategies/{id}`, `POST /strategies/{id}/activation`, `GET /strategies/{id}/versions` (every saved parameter version, newest first) |
| Signals and orders | `GET /signals`, `GET /signals/{id}`, `GET/POST /orders`, `GET /orders/{id}`, `POST /positions/{ticket}/close`, `PATCH /positions/{ticket}`, `DELETE /orders/pending/{ticket}` |
| Risk | `GET/PUT /risk/profile`, `POST /risk/position-size`, `GET /risk/emergency-stop`, `POST /risk/emergency-stop/engage`, `POST /risk/emergency-stop/release` |
| Notifications | `GET /notifications`, `GET /notifications/unread-count`, `POST /notifications/read-all`, `PATCH/DELETE /notifications/{id}` |
| MT5 | `GET /mt5/status`, `POST /mt5/connect` and `/mt5/disconnect` (501 until Phase 5) |
| MT5 accounts | `GET/POST /mt5/accounts`, `GET/PATCH/DELETE /mt5/accounts/{id}`, `GET /mt5/accounts/{id}/connection-logs`. Passwords are encrypted at rest and never returned (`has_password: true`). Accounts are private to their owner |
| Analysis | `GET /analysis/{symbol}` (501 until Phase 6), `POST /analysis/{symbol}/ai` (501 until Phase 8) |

### Data labelling

Every response with market or account data carries `source` and `is_live`:

| `source` | Meaning |
|---|---|
| `MOCK` | Generated in development mode. Not market data. `is_live` is always false |
| `MT5_DEMO` / `MT5_LIVE` | From the MT5 connector (Phase 5) |
| `BACKTEST` | From the backtester (Phase 11) |

Mock data is deterministic: the price is a function of time, so a candle is the same however you request it,
and a quote equals the close of the forming candle. Staging and production refuse to start in mock mode.

### Orders in this build

`POST /orders` validates the request fully:
- volume and order type, with a price required for LIMIT and STOP;
- stop-loss and take-profit on the correct sides;
- a `client_order_id` (8–64 characters, letters, digits, `-` and `_`) for idempotency.

It then checks the emergency stop, writes an audit entry, and refuses with `TRADING_DISABLED`. Close, modify and
cancel work the same way. No order reaches a broker until Phase 10, and only after the Phase 9 risk manager approves it.

## WebSocket

`GET /api/v1/ws` (use `ws://` or `wss://`). The Origin header must be in `CORS_ORIGINS`.

```text
→ {"type":"auth","token":"<access token>"}            first message, within WS_AUTH_TIMEOUT_SECONDS
← {"type":"welcome","user":{"id","role"},"channels":[...],"data_source":"MOCK"}
→ {"type":"subscribe","channels":["quotes:EURUSD","account","notifications"]}
← {"type":"subscribed","channels":[...]}
← {"type":"event","channel":"quotes:EURUSD","data":{...},"ts":"..."}
→ {"type":"unsubscribe","channels":["account"]}
→ {"type":"ping"}                                      ← {"type":"pong"}
→ {"type":"auth","token":"<fresh token>"}              extends the connection before the old token expires
← {"type":"error","code":"UNKNOWN_CHANNEL","message":"..."}
```

The token goes in a message, not the URL, so it never lands in access logs.

| Channel | Who | Content |
|---|---|---|
| `quotes:<SYMBOL>` | anyone authenticated | Bid/ask every `MOCK_TICK_INTERVAL_SECONDS` |
| `account` | anyone authenticated | Balance, equity and margin about every 5 s |
| `system` | anyone authenticated | Emergency stop engaged or released |
| `notifications` | the user only | New notifications |
| `signals` | the strategy owner only | New signals |

Close codes: `4401` authentication failed, token expired or session ended; `4403` origin not allowed; `4408` no auth message in time.
Each connection allows at most `WS_MAX_SUBSCRIPTIONS` channels. A slow client's queue is bounded: when it is full, new events for that client are dropped and a warning is logged.
