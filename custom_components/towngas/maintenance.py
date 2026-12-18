"""Maintenance-window checks for the Towngas portal."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))


def is_maintenance_window(now: datetime | None = None) -> bool:
    """Return whether the portal is in its 23:30-00:30 CST maintenance window."""
    current = now or datetime.now(CST)
    if current.tzinfo is None:
        current = current.replace(tzinfo=CST)
    else:
        current = current.astimezone(CST)
    return (current.hour == 23 and current.minute >= 30) or (
        current.hour == 0 and current.minute < 30
    )


def should_skip_data_request(
    now: datetime | None = None,
    *,
    has_previous_data: bool,
) -> bool:
    """Skip scheduled data requests only when previous sensor data exists."""
    return has_previous_data and is_maintenance_window(now)
