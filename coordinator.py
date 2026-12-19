"""Data coordinator for Towngas."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    TowngasApiClient,
    TowngasApiError,
    TowngasAuthError,
    TowngasConnectionError,
)
from .const import DEFAULT_SCAN_INTERVAL_SECONDS, DOMAIN
from .maintenance import should_skip_data_request
from .model import TowngasAccountConfig, TowngasSnapshot

_LOGGER = logging.getLogger(__name__)


class TowngasCoordinator(DataUpdateCoordinator[dict[str, TowngasSnapshot]]):
    """Fetch all linked Towngas accounts under one config entry."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        client: TowngasApiClient,
        accounts: Sequence[TowngasAccountConfig],
        update_interval: timedelta | None = None,
        *,
        update_interval_seconds: int = DEFAULT_SCAN_INTERVAL_SECONDS,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=update_interval
            or timedelta(seconds=update_interval_seconds),
        )
        self.client = client
        self.accounts = tuple(accounts)

    async def _async_update_data(self) -> dict[str, TowngasSnapshot]:
        previous = self.data
        if previous and should_skip_data_request(has_previous_data=True):
            _LOGGER.debug(
                "Towngas maintenance window (23:30-00:30 CST); "
                "skipping data request and retaining previous snapshots"
            )
            return previous

        try:
            return await self.client.async_fetch_all_snapshots(
                self.accounts,
                previous=previous,
            )
        except TowngasAuthError as err:
            raise ConfigEntryAuthFailed from err
        except TowngasConnectionError as err:
            raise UpdateFailed(f"Unable to reach Towngas: {err}") from err
        except TowngasApiError as err:
            raise UpdateFailed(f"Towngas API error: {err}") from err
