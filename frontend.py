"""Auto-register the Towngas Lovelace card with Home Assistant."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

FRONTEND_SCRIPT_URL = f"/{DOMAIN}/towngas-card.js"
FRONTEND_VERSION = "0.13.0"


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Serve and auto-load the Towngas custom card once per HA session."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("frontend_registered"):
        return

    card_file = Path(__file__).parent / "www" / "towngas-card.js"
    if not card_file.is_file():
        _LOGGER.warning("Towngas frontend card not found at %s", card_file)
        return

    if hass.http is not None:
        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    FRONTEND_SCRIPT_URL,
                    str(card_file),
                    cache_headers=False,
                )
            ]
        )

    add_extra_js_url(hass, f"{FRONTEND_SCRIPT_URL}?v={FRONTEND_VERSION}")
    domain_data["frontend_registered"] = True
    _LOGGER.debug("Registered Towngas Lovelace card at %s", FRONTEND_SCRIPT_URL)
