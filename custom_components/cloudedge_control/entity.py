"""Gemeinsame Basis für alle Entitäten."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .controller import CameraController


class CloudEdgeEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, ctrl: CameraController, key: str) -> None:
        self.ctrl = ctrl
        self._attr_unique_id = f"{ctrl.sn}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, ctrl.sn)},
            name=ctrl.name,
            manufacturer="Meari (CloudEdge)",
            model=ctrl.model,
            sw_version=ctrl.firmware,
            serial_number=ctrl.sn,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.ctrl.async_add_listener(self.async_write_ha_state))


def controllers(hass, entry) -> list[CameraController]:
    return list(hass.data[DOMAIN][entry.entry_id].controllers.values())
