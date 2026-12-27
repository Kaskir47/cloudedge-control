"""Diagnosedaten (ohne Zugangsdaten)."""
from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN, OPT_VIDEO_PASSWORDS


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    hub = hass.data[DOMAIN][entry.entry_id]
    options = {k: v for k, v in entry.options.items() if k != OPT_VIDEO_PASSWORDS}
    return {
        "options": options,
        "mqtt_enabled": hub.mqtt_enabled,
        "last_status_error": hub.last_status_error,
        "cameras": [c.diagnostics() for c in hub.controllers.values()],
    }
