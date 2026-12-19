"""Set up the Towngas WeChat H5 integration (multi-region & multi-account)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store

from .frontend import async_register_frontend

from .api import TowngasApiClient, TowngasAuthError, TowngasError
from .const import (
    BILL_CACHE_LIMIT,
    BILL_STORAGE_VERSION,
    CONF_ACCESS_TOKEN,
    CONF_ACCOUNT_NAME,
    CONF_ACCOUNTS,
    CONF_CLIENT_ID,
    CONF_ORG_CODE,
    CONF_ORG_ID,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    CONF_SUBS_CODE,
    CONF_SUBS_ID,
    CONF_TOKEN_CREATE_TIME,
    CONF_TOKEN_EXPIRES_IN,
    CONF_TOKEN_REFRESH_INTERVAL,
    DAILY_USAGE_CACHE_LIMIT,
    DAILY_USAGE_STORAGE_VERSION,
    DEFAULT_HISTORY_LIMIT,
    DEFAULT_ORG_CODE,
    DEFAULT_SCAN_INTERVAL_SECONDS,
    DEFAULT_TOKEN_REFRESH_INTERVAL,
    DOMAIN,
)
from .coordinator import TowngasCoordinator
from .model import (
    TowngasAccountConfig,
    cached_bills_by_account_from_store,
    daily_usage_by_account_from_store,
)
from .orgs import build_wechat_client_id, normalize_org_code

_LOGGER = logging.getLogger(__name__)
PLATFORMS: list[Platform] = [Platform.SENSOR]


@dataclass(slots=True)
class TowngasRuntimeData:
    """Runtime objects attached to a config entry."""

    client: TowngasApiClient
    coordinator: TowngasCoordinator
    accounts: tuple[TowngasAccountConfig, ...]


type TowngasConfigEntry = ConfigEntry[TowngasRuntimeData]


def _bill_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the per-entry persistent bill cache store."""
    return Store(hass, BILL_STORAGE_VERSION, f"{DOMAIN}.{entry_id}_bills")


def _daily_usage_store(
    hass: HomeAssistant,
    entry_id: str,
) -> Store[dict[str, Any]]:
    """Return the per-entry persistent daily-usage store."""
    return Store(
        hass,
        DAILY_USAGE_STORAGE_VERSION,
        f"{DOMAIN}.{entry_id}_daily_usage",
    )


async def async_migrate_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> bool:
    """Migrate v1 desktop or v2 single-account H5 entries to v3 multi-account H5."""
    if entry.version > 3:
        return False

    if entry.version == 1:
        org_code = normalize_org_code(
            str(entry.data.get(CONF_ORG_CODE, DEFAULT_ORG_CODE))
        )
        preserved = {
            CONF_ORG_CODE: org_code,
            CONF_CLIENT_ID: build_wechat_client_id(org_code),
            CONF_SUBS_CODE: str(entry.data.get(CONF_SUBS_CODE, "")).strip(),
            CONF_ACCOUNT_NAME: str(entry.data.get(CONF_ACCOUNT_NAME, "")).strip(),
        }
        hass.config_entries.async_update_entry(entry, data=preserved, version=3)
        return True

    if entry.version == 2:
        old = dict(entry.data)
        org_code = normalize_org_code(
            str(old.get(CONF_ORG_CODE, DEFAULT_ORG_CODE))
        )
        client_id = str(old.get(CONF_CLIENT_ID, "")).strip() or build_wechat_client_id(
            org_code
        )
        accounts = list(old.get(CONF_ACCOUNTS) or [])
        if not accounts and old.get(CONF_SUBS_ID) and old.get(CONF_ORG_ID):
            account = TowngasAccountConfig(
                org_id=str(old[CONF_ORG_ID]).strip(),
                org_code=org_code,
                subs_id=str(old[CONF_SUBS_ID]).strip(),
                subs_code=str(old.get(CONF_SUBS_CODE, "")).strip(),
                account_name=str(old.get(CONF_ACCOUNT_NAME, "")).strip(),
            )
            accounts = [account.as_dict()]

        new_data: dict[str, Any] = {
            CONF_ORG_CODE: org_code,
            CONF_CLIENT_ID: client_id,
            CONF_ACCOUNTS: accounts,
        }
        for key in (
            CONF_ACCESS_TOKEN,
            CONF_REFRESH_TOKEN,
            CONF_TOKEN_CREATE_TIME,
            CONF_TOKEN_EXPIRES_IN,
        ):
            if key in old:
                new_data[key] = old[key]

        hass.config_entries.async_update_entry(entry, data=new_data, version=3)
    return True


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TowngasConfigEntry,
) -> bool:
    """Set up Towngas and start the shared H5 token keepalive."""
    await async_register_frontend(hass)

    refresh_token = str(entry.data.get(CONF_REFRESH_TOKEN, "")).strip()
    raw_accounts = entry.data.get(CONF_ACCOUNTS) or []
    accounts = tuple(
        TowngasAccountConfig.from_mapping(item)
        for item in raw_accounts
        if isinstance(item, dict) and item.get(CONF_SUBS_ID) and item.get(CONF_ORG_ID)
    )
    if not refresh_token or not accounts:
        raise ConfigEntryAuthFailed("微信 H5 授权已失效或未绑定户号，请重新扫码授权")

    org_code = normalize_org_code(
        str(entry.data.get(CONF_ORG_CODE) or accounts[0].org_code or DEFAULT_ORG_CODE)
    )
    client_id = str(entry.data.get(CONF_CLIENT_ID, "")).strip() or build_wechat_client_id(
        org_code
    )
    fallback_key = accounts[0].key if len(accounts) == 1 else None

    bill_store = _bill_store(hass, entry.entry_id)
    try:
        stored_bill_payload = await bill_store.async_load()
    except Exception:
        _LOGGER.exception("Unable to load persisted Towngas bill cache")
        stored_bill_payload = None
    cached_bills_by_account = cached_bills_by_account_from_store(
        stored_bill_payload,
        fallback_account_key=fallback_key,
    )

    daily_usage_store = _daily_usage_store(hass, entry.entry_id)
    try:
        stored_daily_payload = await daily_usage_store.async_load()
    except Exception:
        _LOGGER.exception("Unable to load persisted Towngas daily usage cache")
        stored_daily_payload = None
    cached_daily_by_account = daily_usage_by_account_from_store(
        stored_daily_payload,
        limit=DAILY_USAGE_CACHE_LIMIT,
        fallback_account_key=fallback_key,
    )

    async def _store_refreshed_tokens(
        access_token: str,
        new_refresh_token: str,
        token_create_time: float,
        token_expires_in: int,
    ) -> None:
        hass.config_entries.async_update_entry(
            entry,
            data={
                **entry.data,
                CONF_ACCESS_TOKEN: access_token,
                CONF_REFRESH_TOKEN: new_refresh_token,
                CONF_TOKEN_CREATE_TIME: token_create_time,
                CONF_TOKEN_EXPIRES_IN: token_expires_in,
            },
        )

    async def _store_bill_cache(
        account_key: str,
        bills: tuple[dict[str, Any], ...],
    ) -> None:
        cached_bills_by_account[account_key] = bills
        await bill_store.async_save(
            {
                "updated_at": datetime.now(UTC).isoformat(),
                "accounts": {
                    key: [dict(bill) for bill in rows]
                    for key, rows in cached_bills_by_account.items()
                },
            }
        )

    async def _store_daily_usage_cache(
        account_key: str,
        daily_usage: tuple[dict[str, Any], ...],
    ) -> None:
        cached_daily_by_account[account_key] = daily_usage
        await daily_usage_store.async_save(
            {
                "updated_at": datetime.now(UTC).isoformat(),
                "accounts": {
                    key: [dict(row) for row in rows]
                    for key, rows in cached_daily_by_account.items()
                },
            }
        )

    client = TowngasApiClient(
        async_get_clientsession(hass),
        client_id=client_id,
        org_code=org_code,
        access_token=str(entry.data.get(CONF_ACCESS_TOKEN, "")),
        refresh_token=refresh_token,
        token_create_time=entry.data.get(CONF_TOKEN_CREATE_TIME, 0),
        token_expires_in=entry.data.get(CONF_TOKEN_EXPIRES_IN, 7200),
        token_update_callback=_store_refreshed_tokens,
        history_limit=DEFAULT_HISTORY_LIMIT,
        cached_bills_by_account=cached_bills_by_account,
        bill_update_callback=_store_bill_cache,
        cache_limit=BILL_CACHE_LIMIT,
        cached_daily_usage_by_account=cached_daily_by_account,
        daily_usage_update_callback=_store_daily_usage_cache,
    )

    scan_interval = int(
        entry.options.get(
            CONF_SCAN_INTERVAL,
            DEFAULT_SCAN_INTERVAL_SECONDS,
        )
    )
    token_refresh_interval = int(
        entry.options.get(
            CONF_TOKEN_REFRESH_INTERVAL,
            DEFAULT_TOKEN_REFRESH_INTERVAL,
        )
    )
    coordinator = TowngasCoordinator(
        hass,
        entry,
        client,
        accounts=accounts,
        update_interval_seconds=scan_interval,
    )
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = TowngasRuntimeData(
        client=client,
        coordinator=coordinator,
        accounts=accounts,
    )

    stopped = False
    cancel_token_timer: Callable[[], None] | None = None

    def _schedule_token_refresh(delay: int) -> None:
        nonlocal cancel_token_timer
        cancel_token_timer = async_call_later(hass, delay, _token_refresh_job)

    async def _token_refresh_job(_now: Any = None) -> None:
        nonlocal cancel_token_timer
        cancel_token_timer = None
        if stopped:
            return

        try:
            await client.async_refresh_access_token(force=True)
        except TowngasAuthError as err:
            _LOGGER.warning("Towngas refresh_token 已失效，启动重新扫码: %s", err)
            entry.async_start_reauth(hass)
            return
        except TowngasError as err:
            _LOGGER.warning("Towngas token 保活暂时失败，稍后重试: %s", err)
        except Exception:
            _LOGGER.exception("Unexpected Towngas token keepalive error")
        if not stopped:
            _schedule_token_refresh(token_refresh_interval)

    def _cancel_token_refresh() -> None:
        nonlocal stopped, cancel_token_timer
        stopped = True
        if cancel_token_timer is not None:
            cancel_token_timer()
            cancel_token_timer = None

    entry.async_on_unload(_cancel_token_refresh)
    first_refresh_delay = min(
        token_refresh_interval,
        max(client.bearer_remain - 60, 60),
    )
    _schedule_token_refresh(first_refresh_delay)

    async def _async_options_updated(
        _hass: HomeAssistant,
        updated_entry: TowngasConfigEntry,
    ) -> None:
        updated_scan = int(
            updated_entry.options.get(
                CONF_SCAN_INTERVAL,
                DEFAULT_SCAN_INTERVAL_SECONDS,
            )
        )
        updated_token = int(
            updated_entry.options.get(
                CONF_TOKEN_REFRESH_INTERVAL,
                DEFAULT_TOKEN_REFRESH_INTERVAL,
            )
        )
        if updated_scan == scan_interval and updated_token == token_refresh_interval:
            return
        await hass.config_entries.async_reload(updated_entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: TowngasConfigEntry,
) -> bool:
    """Unload Towngas sensor platforms."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant,
    entry: TowngasConfigEntry,
) -> None:
    """Delete persistent caches when the integration is removed."""
    await _bill_store(hass, entry.entry_id).async_remove()
    await _daily_usage_store(hass, entry.entry_id).async_remove()
