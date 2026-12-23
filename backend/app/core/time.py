from datetime import UTC, datetime


def utcnow() -> datetime:
    """Timezone-aware current time. Naive datetimes are a classic source of bugs."""
    return datetime.now(UTC)
