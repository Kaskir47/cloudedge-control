"""Kamera-Entität: zeigt immer das letzte Bild, streamt nur während Live."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    REASON_LIVE_VIEW,
    REASON_SERVICE,
    S_LIVE_VIEW_WAKES,
)
from .entity import CloudEdgeEntity, controllers
from .policy import ALLOWED, BLOCK_LABELS

SERVICE_SCHEMA_WAKE = {
    vol.Optional("force", default=False): cv.boolean,
    vol.Optional("ignore_battery", default=False): cv.boolean,
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(CloudEdgeCamera(c) for c in controllers(hass, entry))
    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        "take_snapshot", SERVICE_SCHEMA_WAKE, "async_service_snapshot"
    )
    platform.async_register_entity_service(
        "start_live",
        {
            **SERVICE_SCHEMA_WAKE,
            vol.Optional("duration"): vol.All(vol.Coerce(int), vol.Range(min=10, max=1800)),
        },
        "async_service_live",
    )
    platform.async_register_entity_service("stop_live", {}, "async_service_stop_live")


class CloudEdgeCamera(CloudEdgeEntity, Camera):
    _attr_name = None  # Gerätename

    def __init__(self, ctrl) -> None:
        CloudEdgeEntity.__init__(self, ctrl, "camera")
        Camera.__init__(self)
        self._attr_translation_key = None

    @property
    def supported_features(self) -> CameraEntityFeature:
        if self.ctrl.live is not None or self.ctrl.settings[S_LIVE_VIEW_WAKES]:
            return CameraEntityFeature.STREAM
        return CameraEntityFeature(0)

    @property
    def is_streaming(self) -> bool:
        return self.ctrl.live is not None

    @property
    def is_recording(self) -> bool:
        return False

    @property
    def motion_detection_enabled(self) -> bool:
        return True

    @property
    def frame_interval(self) -> float:
        return 5.0

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        # Weckt NIE: liefert das zuletzt bekannte Bild.
        return self.ctrl.image

    async def stream_source(self) -> str | None:
        if self.ctrl.live is None and self.ctrl.settings[S_LIVE_VIEW_WAKES]:
            await self.ctrl.async_start_live(REASON_LIVE_VIEW, automatic=True)
        return self.ctrl.live_url

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "bildquelle": self.ctrl.image_source,
            "bild_zeit": self.ctrl.image_time.isoformat() if self.ctrl.image_time else None,
            "bewegungsart": self.ctrl.motion_type,
            "live": self.ctrl.live is not None,
        }

    # -- Dienste ----------------------------------------------------------
    def _raise_if_blocked(self, verdict: str) -> None:
        if verdict != ALLOWED:
            from homeassistant.exceptions import HomeAssistantError

            raise HomeAssistantError(
                f"{self.ctrl.name}: nicht ausgeführt – {BLOCK_LABELS.get(verdict, verdict)}"
            )

    async def async_service_snapshot(self, force: bool = False, ignore_battery: bool = False) -> None:
        verdict = await self.ctrl.async_request_snapshot(
            REASON_SERVICE, automatic=not force, force=force, ignore_battery=ignore_battery
        )
        self._raise_if_blocked(verdict)

    async def async_service_live(
        self, force: bool = False, ignore_battery: bool = False, duration: int | None = None
    ) -> None:
        verdict = await self.ctrl.async_start_live(
            REASON_SERVICE,
            automatic=not force,
            duration_s=duration,
            force=force,
            ignore_battery=ignore_battery,
        )
        self._raise_if_blocked(verdict)

    async def async_service_stop_live(self) -> None:
        self.ctrl.stop_live()
