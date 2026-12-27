"""Konto-Sitzung: Cloud-Login, Ereignisse, Status – alles ohne die Kamera zu wecken."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CONF_APP_PROFILE,
    CONF_COUNTRY_CODE,
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_PHONE_CODE,
    DEFAULT_EVENT_POLL_S,
    DEFAULT_STATUS_POLL_MIN,
    DEFAULT_USE_MQTT,
    OPT_EVENT_POLL_S,
    OPT_STATUS_POLL_MIN,
    OPT_USE_MQTT,
)
from .meari import api as meari_api
from .meari.media import motion as meari_motion

if TYPE_CHECKING:
    from .controller import CameraController

_LOGGER = logging.getLogger(__name__)


def build_client(data: dict[str, Any]) -> meari_api.MeariApiClient:
    return meari_api.build_api_client(
        data[CONF_EMAIL],
        data[CONF_PASSWORD],
        data[CONF_COUNTRY_CODE],
        str(data[CONF_PHONE_CODE]),
        data[CONF_APP_PROFILE],
    )


class AccountHub:
    """Ein Cloud-Konto mit seinen Kameras."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.api = build_client(dict(entry.data))
        self.controllers: dict[str, CameraController] = {}
        self._listener: meari_motion.MotionEventListener | None = None
        self._unsubs: list[Callable[[], None]] = []
        self._status_lock = asyncio.Lock()
        self.mqtt_enabled = False
        self.last_status_error: str | None = None

    # -- Optionen ---------------------------------------------------------
    def opt(self, key: str, default: Any) -> Any:
        return self.entry.options.get(key, default)

    # -- Lebenszyklus -----------------------------------------------------
    async def async_login(self) -> None:
        await self.hass.async_add_executor_job(self.api.login)

    def devices(self) -> dict[str, dict[str, Any]]:
        """snNum -> Geräte-Dict aller Kameras im Konto."""
        return {str(d.get("snNum")): d for d in self.api.get_camera_devices() if d.get("snNum")}

    async def async_start(self) -> None:
        # Ereignis-Abfrageintervall gilt kontoweit (Modulkonstante des Listeners).
        meari_motion.ALARM_POLL_INTERVAL = float(self.opt(OPT_EVENT_POLL_S, DEFAULT_EVENT_POLL_S))
        listener = meari_motion.MotionEventListener(self.api)
        for ctrl in self.controllers.values():
            ctrl.unsub_listener = listener.register(
                ctrl.device_id,
                ctrl.sn,
                ctrl.on_motion_threadsafe,
                ctrl.on_sound_threadsafe,
                ctrl.on_image_threadsafe,
                ctrl.on_ring_threadsafe,
            )
        self._listener = listener
        self.mqtt_enabled = bool(self.opt(OPT_USE_MQTT, DEFAULT_USE_MQTT))
        if self.mqtt_enabled:
            await self.hass.async_add_executor_job(listener.start)
        else:
            # Nur die Cloud-Ereignisliste abfragen, kein MQTT.
            await self.hass.async_add_executor_job(listener._start_alarm_poll)  # noqa: SLF001

        minutes = float(self.opt(OPT_STATUS_POLL_MIN, DEFAULT_STATUS_POLL_MIN))
        self._unsubs.append(
            async_track_time_interval(
                self.hass, self._async_status_tick, timedelta(minutes=minutes)
            )
        )
        self.hass.async_create_task(self.async_poll_status())

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        for ctrl in self.controllers.values():
            await ctrl.async_shutdown()
        if self._listener is not None:
            await self.hass.async_add_executor_job(self._listener.stop)
            self._listener = None

    # -- Status (Cloud-Kopie) --------------------------------------------
    async def _async_status_tick(self, _now: Any) -> None:
        await self.async_poll_status()

    async def async_poll_status(self) -> None:
        if self._status_lock.locked():
            return
        async with self._status_lock:
            for ctrl in list(self.controllers.values()):
                try:
                    iot, status = await self.hass.async_add_executor_job(
                        self._read_status_blocking, ctrl.sn
                    )
                except Exception as exc:  # pylint: disable=broad-exception-caught
                    self.last_status_error = str(exc)
                    _LOGGER.debug("Status für %s nicht lesbar: %s", ctrl.sn, exc)
                    continue
                self.last_status_error = None
                ctrl.apply_status(iot, status)

    def _read_status_blocking(self, sn: str) -> tuple[dict[str, Any], str]:
        """Liest die gespeicherte IoT-Kopie und den Cloud-Status (kein Wecken)."""
        for attempt in range(2):
            try:
                iot = self.api.get_device_iot_config(sn)
                status = self.api.get_device_status(sn)
                return iot, status
            except (OSError, RuntimeError, ValueError, KeyError):
                if attempt:
                    raise
                self.api.relogin()
        return {}, "unknown"

    # -- Wecken -----------------------------------------------------------
    def wake_blocking(self, sn: str, device_id: int) -> None:
        try:
            self.api.wake_device(sn, device_id)
        except (OSError, RuntimeError, ValueError, KeyError) as exc:
            _LOGGER.debug("Wecken von %s fehlgeschlagen: %s", sn, exc)
