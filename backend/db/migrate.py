"""Programmatic access to the Alembic migrations (used at startup and in tests)."""

import logging

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.engine import Engine

from backend.core.config import PROJECT_ROOT

logger = logging.getLogger("backend.db")


def alembic_config(url: str | None = None, connection=None) -> Config:
    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    cfg.attributes["configure_logger"] = False  # keep the application's logging setup
    if url:
        cfg.attributes["url"] = url
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def head_revision() -> str:
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def upgrade(engine: Engine, target: str = "head") -> None:
    with engine.begin() as conn:
        command.upgrade(alembic_config(connection=conn), target)


def downgrade(engine: Engine, target: str) -> None:
    with engine.begin() as conn:
        command.downgrade(alembic_config(connection=conn), target)


def ensure_schema(engine: Engine, *, auto_migrate: bool) -> None:
    """Bring the schema to the latest revision, or refuse to start if it is behind and auto-migrate is off."""
    current, head = current_revision(engine), head_revision()
    if current == head:
        return
    if auto_migrate:
        logger.info("Migrating database schema %s -> %s", current or "(empty)", head)
        upgrade(engine)
        return
    raise RuntimeError(
        f"Database schema is at {current or 'no revision'}, the application needs {head}. "
        "Run `alembic upgrade head` (after a backup) before starting the server."
    )
