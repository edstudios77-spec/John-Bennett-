"""Engine, connection pool and transactions.

`Database.transaction()` is the only way the application touches the database:

* It commits on success and rolls back on any exception, so no half-written change survives.
* Calls nest: a repository call inside `unit_of_work()` joins the outer transaction, so a
  multi-step service operation commits or rolls back as one.
* Integrity violations (unique keys, foreign keys) become `ConflictError` (409).
* Transient failures (deadlock, lock wait timeout, lost connection) are retried a few times
  for standalone calls; if the database is still unreachable the request fails with
  `ServiceUnavailableError` (503), never with partial data.
"""

import contextlib
import contextvars
import logging
import time
from collections.abc import Callable, Iterator
from typing import TypeVar

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DataError, DBAPIError, IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.errors import ConflictError, ServiceUnavailableError, ValidationFailedError

logger = logging.getLogger("backend.db")
T = TypeVar("T")

# MySQL error codes worth retrying: deadlock, lock wait timeout, server gone away, lost connection.
TRANSIENT_MYSQL_CODES = {1213, 1205, 2006, 2013}
# Constraint violations that PyMySQL reports as OperationalError: CHECK constraint (3819).
CONSTRAINT_MYSQL_CODES = {3819}
RETRIES = 3

_current: contextvars.ContextVar[Session | None] = contextvars.ContextVar("db_session", default=None)


def _code(exc: DBAPIError):
    orig = getattr(exc, "orig", None)
    return orig.args[0] if orig is not None and getattr(orig, "args", None) else None


def _is_transient(exc: DBAPIError) -> bool:
    return bool(exc.connection_invalidated) or _code(exc) in TRANSIENT_MYSQL_CODES


def make_engine(url: str, *, pool_size=5, max_overflow=10, pool_timeout=10, pool_recycle=1800, echo=False) -> Engine:
    if url.startswith("sqlite"):
        in_memory = url in ("sqlite://", "sqlite:///:memory:")
        engine = create_engine(
            url, echo=echo, future=True,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool if in_memory else None,
        )

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _):  # foreign keys are off by default in SQLite
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            if not in_memory:
                cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

        return engine
    return create_engine(
        url, echo=echo, future=True,
        pool_size=pool_size, max_overflow=max_overflow, pool_timeout=pool_timeout,
        pool_recycle=pool_recycle,  # recycle before MySQL's wait_timeout closes idle connections
        pool_pre_ping=True,  # detect dead connections before use instead of failing a request
        isolation_level="READ COMMITTED",
    )


class Database:
    def __init__(self, engine: Engine):
        self.engine = engine
        self._sessions = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    @classmethod
    def from_settings(cls, settings) -> "Database":
        return cls(make_engine(
            settings.resolved_database_url(), pool_size=settings.db_pool_size, max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout_seconds, pool_recycle=settings.db_pool_recycle_seconds,
            echo=settings.db_echo,
        ))

    @property
    def dialect(self) -> str:
        return self.engine.dialect.name

    @contextlib.contextmanager
    def transaction(self) -> Iterator[Session]:
        outer = _current.get()
        if outer is not None:  # join the surrounding unit of work
            yield outer
            return
        session = self._sessions()
        token = _current.set(session)
        try:
            yield session
            session.commit()
        except IntegrityError as e:
            session.rollback()
            logger.info("Integrity error: %s", e.orig)
            raise ConflictError("The change conflicts with existing data") from e
        except DataError as e:  # value too long / out of range for its column
            session.rollback()
            logger.info("Data error: %s", e.orig)
            raise ValidationFailedError("A value does not fit its database column") from e
        except OperationalError as e:
            session.rollback()
            if _code(e) in CONSTRAINT_MYSQL_CODES:
                logger.info("Constraint violation: %s", e.orig)
                raise ConflictError("The change violates a data constraint") from e
            logger.error("Database operational error: %s", e.orig)
            raise
        except BaseException:
            session.rollback()
            raise
        finally:
            _current.reset(token)
            session.close()

    unit_of_work = transaction

    def run(self, fn: Callable[[Session], T]) -> T:
        """Run `fn` in a transaction, retrying transient failures when not inside an outer transaction."""
        if _current.get() is not None:
            return fn(_current.get())
        delay = 0.05
        for attempt in range(1, RETRIES + 1):
            try:
                with self.transaction() as s:
                    return fn(s)
            except (OperationalError, DBAPIError) as e:
                if isinstance(e, IntegrityError):
                    raise
                if attempt < RETRIES and _is_transient(e):
                    logger.warning("Transient database error (attempt %d/%d), retrying: %s", attempt, RETRIES, e.orig)
                    time.sleep(delay)
                    delay *= 4
                    continue
                raise ServiceUnavailableError("The database is unavailable. Try again shortly.") from e
        raise AssertionError("unreachable")  # pragma: no cover

    def ping(self) -> bool:
        try:
            with self.engine.connect() as c:
                c.execute(text("SELECT 1"))
            return True
        except Exception as e:  # health checks report, never raise
            logger.warning("Database ping failed: %s", e)
            return False

    def dispose(self) -> None:
        self.engine.dispose()
