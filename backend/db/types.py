"""Column types shared by every table.

* Timestamps are stored as UTC without an offset (MySQL DATETIME(6)) and always come back
  timezone-aware in UTC. Naive datetimes are rejected so local time can never slip in.
* Money and prices use DECIMAL, never FLOAT.
"""

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Numeric, String
from sqlalchemy.dialects import mysql
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator):
    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "mysql":
            return dialect.type_descriptor(mysql.DATETIME(fsp=6))
        return dialect.type_descriptor(DateTime())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetime: use timezone-aware UTC datetimes")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc)


def Money():  # noqa: N802  account currency amounts: balances, profit, commission
    return Numeric(19, 4)


def Price():  # noqa: N802  instrument prices: up to 10 integer digits, 8 decimals (covers JPY, gold, crypto, FX)
    return Numeric(18, 8)


def Volume():  # noqa: N802  lots
    return Numeric(12, 4)


def Percent():  # noqa: N802
    return Numeric(9, 4)


def Id():  # noqa: N802  UUID text ids
    return String(36)


JSONType = JSON().with_variant(mysql.JSON(), "mysql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
