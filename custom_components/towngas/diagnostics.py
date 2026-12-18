"""Diagnostics support for Towngas."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import TowngasConfigEntry

TO_REDACT = {
    "access_token",
    "refresh_token",
    "subs_code",
    "subs_id",
    "org_id",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: TowngasConfigEntry
) -> dict[str, Any]:
    """Return non-credential diagnostic data."""
    data = entry.runtime_data.coordinator.data
    return {
        "entry": {
            "title": entry.title,
            "data": {
                key: "**REDACTED**" if key in TO_REDACT else value
                for key, value in entry.data.items()
            },
        },
        "account": {
            "balance": data.balance,
            "arrears": data.arrears,
            "fee_types": list(data.fee_types),
            "bill_count": len(data.bills),
            "meter_reading": data.meter_reading,
            "current_gas_price": data.current_gas_price,
            "daily_usage_count": len(data.daily_usage),
            "latest_daily_usage_date": (
                data.latest_daily_usage.get("date") if data.latest_daily_usage else None
            ),
        },
        "last_update_success": entry.runtime_data.coordinator.last_update_success,
    }
