"""Logging setup shared by the whole backend."""

import logging
import sys

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level)
    # Avoid duplicate handlers when the app is reloaded or re-created in tests.
    if not any(getattr(h, "_platform_handler", False) for h in root.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        handler._platform_handler = True  # type: ignore[attr-defined]
        root.addHandler(handler)
