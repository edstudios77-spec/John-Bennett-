# Database (Phase 4)

MySQL 8 through SQLAlchemy 2, with Alembic migrations. In development, if `DATABASE_URL` is empty, a local
SQLite file (`data/dev.sqlite3`) is used so the app runs without a database server. Staging and production
refuse to start unless `DATABASE_URL` points to MySQL.

## Tables

| Area | Table | Holds | Key relationships and constraints |
|---|---|---|---|
| Access | `users` | Accounts: email, Argon2id hash, role, active flag, UI preferences | `email` unique; `role` checked: admin, trader or viewer |
| | `user_sessions` | Refresh tokens, as SHA-256 hashes only | → users (cascade); `token_hash` unique; index on (family, revoked) |
| | `mt5_accounts` | Broker login, server, type and **encrypted** password | → users (cascade); unique per (user, login, server); type DEMO or LIVE |
| | `account_connection_logs` | MT5 connect, disconnect and failure events (filled in Phase 5) | → mt5_accounts (set null), → users |
| Market | `market_symbols` | Symbol specs: digits, tick size and value, volume limits | Primary key `symbol`. Synced from the data provider at startup |
| | `market_candles` | OHLC bars | → market_symbols; unique (symbol, timeframe, time, source); `low <= high` |
| | `technical_indicators` | Computed indicator values (Phase 6) | → market_symbols; unique per (symbol, timeframe, time, name, params, source) |
| Strategy | `trading_strategies` | Strategy header: owner, symbol, timeframe, active, current version | → users (cascade), → market_symbols; unique (owner, normalised name) |
| | `strategy_parameters` | **Every version** of a strategy's configuration | → trading_strategies (cascade); unique (strategy, version) |
| | `ai_analysis` | AI reviews: direction, confidence, reasons, risks, input hash (Phase 8) | → users, → market_symbols; confidence 0–100 |
| | `trading_signals` | BUY, SELL or HOLD signals with evidence and the strategy version used | → strategies (cascade), → users, → ai_analysis; **unique (strategy, symbol, timeframe, candle, direction)** |
| Risk | `risk_profiles` | One risk profile per user, one column per limit | → users (cascade, unique) |
| Trading | `trade_orders` | Orders placed through the platform | → users, mt5_accounts, strategies, signals, symbols; **unique (owner, client_order_id)** for idempotency |
| | `trade_positions` | Open and closed positions | → orders, mt5_accounts; unique (account, ticket, environment) |
| | `trade_executions` | Broker deals (fills), with requested price and slippage | → orders (cascade), → positions; unique (deal ticket, environment) |
| | `trade_history` | Closed trades | → positions, strategies, mt5_accounts; indexes on (owner, close time) and (symbol, close time) |
| | `performance_metrics` | Statistics per period and scope | → users, → strategies; unique (owner, scope, environment, period, start) |
| System | `notifications` | User notifications | → users (cascade); index on (user, read, time) |
| | `system_settings` | Key/value JSON documents, such as registration settings and the **emergency stop** | Primary key `key` |
| | `audit_logs` | Append-only audit trail | No foreign key to users, so entries outlive deleted accounts; indexes on (action, time) and (actor, time) |

Every row with market or trading data carries `source` or `environment`: `MOCK`, `MT5_DEMO`, `MT5_LIVE`,
`BACKTEST` or `PAPER`. Demo, backtest and live data therefore can't be mixed up. Unique keys include that column,
so mock candles and real candles for the same bar are stored separately.

## Conventions

- **Money and prices are DECIMAL, never FLOAT.**

  | Kind | Type | Range |
  |---|---|---|
  | Prices | `DECIMAL(18,8)` | Up to 10 integer digits: FX, JPY pairs, gold, crypto |
  | Money | `DECIMAL(19,4)` | Account-currency amounts |
  | Volumes | `DECIMAL(12,4)` | Lots |
  | Percentages | `DECIMAL(9,4)` | |

- **Time is UTC.** Columns are `DATETIME(6)` holding UTC. The `UTCDateTime` type converts any timezone-aware value
  to UTC on the way in, returns UTC-aware values on the way out, and **rejects naive datetimes**.
  The local Docker MySQL also runs with `--default-time-zone=+00:00`.
- Constraint names are deterministic (`uq_…`, `fk_…`, `ck_…`, `ix_…`), so migrations are stable.
- Ids are UUID strings. High-volume tables (candles, indicators, connection logs) use auto-increment `BIGINT`.

## Credentials and secrets

| What | How it is stored |
|---|---|
| User passwords | Argon2id hash in `users.password_hash`. Never plain text |
| Refresh tokens | SHA-256 hash in `user_sessions.token_hash` |
| MT5 passwords | Encrypted with Fernet (AES-128-CBC with HMAC-SHA256) in `mt5_accounts.password_ciphertext`, kept away from `users`. The key is `CREDENTIALS_KEYS` in the server environment, never in the database |

How MT5 passwords are protected:
- Each ciphertext also names its own row, so copying it onto another account makes decryption fail.
- The API accepts a password but never returns it (`has_password: true` only).
- Audit entries record which fields changed, never the values.
- Only `MT5AccountService.credentials_for_connector` decrypts, server-side, for the Phase 5 connector.
- Accounts are private to their owner. Other users, administrators included, get 404.

**Key rotation:** set `CREDENTIALS_KEYS=new-key,old-key`. New writes use the first key, and every key can
decrypt. `CredentialCipher.rotate()` re-encrypts a value under the new key. Remove the old key once nothing uses it.

## Connections and transactions

`backend/db/session.py`:

- **Pool:** `DB_POOL_SIZE` connections plus `DB_MAX_OVERFLOW`, with these settings:
  - `pool_pre_ping`: dead connections are replaced before use.
  - `pool_recycle` (`DB_POOL_RECYCLE_SECONDS`): connections are renewed before MySQL's `wait_timeout` closes them.
  - Isolation level `READ COMMITTED`.
- **Every repository call runs in a transaction**: commit on success, rollback on any error.
- **Units of work:** service operations that must be atomic wrap several repository calls in
  `db.unit_of_work()`. Refresh-token rotation does this and locks the session row (`SELECT … FOR UPDATE`),
  so the same refresh token can't be used twice concurrently.
- **Failure handling:**

  | Failure | Result |
  |---|---|
  | Unique, foreign-key or CHECK violation | `409 CONFLICT`, after a rollback |
  | Value too long or out of range | `422 VALIDATION_FAILED` |
  | Deadlock, lock-wait timeout or lost connection (1213, 1205, 2006, 2013) | Retried up to 3 times with backoff |
  | Still failing after retries | `503 SERVICE_UNAVAILABLE`. Never partial data, never internal details |

- `GET /health` reports `database: ok | unavailable` and `status: ok | degraded`.

## Migrations

```bash
alembic upgrade head          # apply everything (production: take a backup first)
alembic current               # where the database is
alembic downgrade -1          # undo the latest migration
alembic revision --autogenerate -m "add x"   # draft a migration after changing backend/db/models.py; review it before committing
alembic check                 # fails if the models and the migrations disagree
```

Alembic reads `DATABASE_URL` from `.env` (`alembic.ini` contains no credentials).
- **Development:** the server applies pending migrations at startup (`DB_AUTO_MIGRATE` defaults to on).
- **Elsewhere:** the server **refuses to start** while the schema is behind, and says to run `alembic upgrade head`.
  Migrating is a deliberate deployment step, done after a backup.

The tests build every database with the real migrations and check that the models match them.
The migrations are also tested upgrade → downgrade → upgrade on MySQL 8.4 and SQLite.

## Seed data (development only)

```bash
python -m backend.db.seed
```

This creates `admin@example.com`, `trader@example.com` and `viewer@example.com`, plus:
- a risk profile;
- an example strategy with two parameter versions;
- welcome notifications;
- default system settings.

The password comes from `SEED_PASSWORD`, or is generated and printed once. Running the seed again changes
nothing. It refuses to run unless `APP_ENV=development`.

## Local MySQL

```bash
docker compose up -d mysql
```

Then, in `.env`:

```
DATABASE_URL=mysql+pymysql://trading:change-me-local-only@127.0.0.1:3306/trading?charset=utf8mb4
```

Run the whole test suite against MySQL. It needs a dedicated, empty test database, which it wipes:

```bash
TEST_DATABASE_URL="mysql+pymysql://trading:change-me-local-only@127.0.0.1:3306/trading_test?charset=utf8mb4" pytest
```

## Production notes

- Create the database with `utf8mb4` and run MySQL in UTC.
- Give the application its own MySQL user with data rights only (no `CREATE`, `ALTER` or `DROP`), and run
  migrations with a separate, more privileged user. Grant per table, so the audit log can be made append-only at
  the database level as well. MySQL can't revoke a table privilege that was granted for the whole database, so
  don't grant `trading.*`:

  ```sql
  -- repeat for each table except audit_logs:
  GRANT SELECT, INSERT, UPDATE, DELETE ON trading.users TO 'trading_app'@'%';
  -- the audit log: read and append only
  GRANT SELECT, INSERT ON trading.audit_logs TO 'trading_app'@'%';
  ```
- Back up before every migration, and on a schedule. Backup scheduling and monitoring are part of Phase 12.
- Expired refresh sessions can be purged with `SessionRepository.purge_expired()`. A scheduled job arrives with
  the trading worker.
