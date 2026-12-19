"""Diagnostics support for Towngas."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import TowngasConfigEntry
from .const import CONF_ACCOUNTS, CONF_ORG_ID, CONF_SUBS_CODE, CONF_SUBS_ID

TO_REDACT = {
    "access_token",
    "refresh_token",
    "subs_code",
    "subs_id",
    "org_id",
}


def _redact_entry_data(data: dict[str, Any]) -> dict[str, Any]:
    redacted: dict[str, Any] = {}
    for key, value in data.items():
        if key in TO_REDACT:
            redacted[key] = "**REDACTED**"
        elif key == CONF_ACCOUNTS and isinstance(value, list):
            redacted[key] = [
                {
                    item_key: (
                        "**REDACTED**"
                        if item_key in {CONF_SUBS_CODE, CONF_SUBS_ID, CONF_ORG_ID}
                        else item_val
                    )
                    for item_key, item_val in item.items()
                }
                for item in value
                if isinstance(item, dict)
            ]
        else:
            redacted[key] = value
    return redacted


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: TowngasConfigEntry,
) -> dict[str, Any]:
    """Return non-credential diagnostic data."""
    snapshots = entry.runtime_data.coordinator.data or {}
    accounts_summary = []
    for account in entry.runtime_data.accounts:
        snap = snapshots.get(account.key)
        item: dict[str, Any] = {
            "account_name": account.account_name,
            "org_name": account.org_name,
            "org_code": account.org_code,
            "subs_code": "**REDACTED**",
            "available": snap is not None,
        }
        if snap is not None:
            item.update(
                {
                    "balance": snap.balance,
                    "arrears": snap.arrears,
                    "fee_types": list(snap.fee_types),
                    "bill_count": len(snap.bills),
                    "meter_reading": snap.meter_reading,
                    "current_gas_price": snap.current_gas_price,
                    "daily_usage_count": len(snap.daily_usage),
                    "latest_daily_usage_date": (
                        snap.latest_daily_usage.get("date")
                        if snap.latest_daily_usage
                        else None
                    ),
                }
            )
        accounts_summary.append(item)

    return {
        "entry": {
            "title": entry.title,
            "version": entry.version,
            "data": _redact_entry_data(dict(entry.data)),
            "options": dict(entry.options),
        },
        "accounts": accounts_summary,
        "last_update_success": entry.runtime_data.coordinator.last_update_success,
    }
