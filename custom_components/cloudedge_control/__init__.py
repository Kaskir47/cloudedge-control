"""CloudEdge Control – akkuschonende Integration für CloudEdge/Meari-Kameras.

Grundsatz: Die Integration weckt eine Akkukamera nur, wenn du es willst –
per Knopf, Dienst oder einer Regel, die du selbst einschaltest. Bewegung,
Alarmbilder, Akku und Status kommen aus der Cloud, ohne die Kamera zu wecken.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.event import async_track_time_interval

from .const import CONF_CAMERAS, DEFAULT_SAVE_IMAGES, DOMAIN, OPT_SAVE_IMAGES, PLATFORMS
from .controller import CameraController
from .hub import AccountHub

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hub = AccountHub(hass, entry)
    try:
        await hub.async_login()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise ConfigEntryNotReady(f"Anmeldung bei der Cloud fehlgeschlagen: {exc}") from exc

    devices = hub.devices()
    wanted = entry.options.get(CONF_CAMERAS) or entry.data.get(CONF_CAMERAS) or list(devices)
    for sn in wanted:
        device = devices.get(sn)
        if device is None:
            _LOGGER.warning("Kamera %s ist nicht mehr im Konto", sn)
            continue
        ctrl = CameraController(hass, hub, device)
        await ctrl.async_setup()
        hub.controllers[sn] = ctrl

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = hub
    # Einmal die Cloud-Konfiguration lesen, damit klar ist, welche
    # Kamera-Einstellungen es gibt (weckt die Kamera nicht).
    await hub.async_poll_status()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await hub.async_start()

    if entry.options.get(OPT_SAVE_IMAGES, DEFAULT_SAVE_IMAGES):

        async def _cleanup(_now) -> None:
            for ctrl in hub.controllers.values():
                await hass.async_add_executor_job(ctrl.cleanup_archive_blocking)

        entry.async_on_unload(async_track_time_interval(hass, _cleanup, timedelta(hours=6)))
        hass.async_create_task(_cleanup(None))

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    hub: AccountHub | None = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if hub is not None:
        await hub.async_stop()
    return unloaded
