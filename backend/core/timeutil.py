from datetime import datetime, timezone


def utcnow() -> datetime:
    """Timezone-aware current UTC time. All timestamps in the platform are UTC."""
    return datetime.now(timezone.utc)
