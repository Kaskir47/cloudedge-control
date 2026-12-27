"""Auswahl-Einstellungen in der Kamera selbst (IoT-Codes, weckt nicht)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .camera_settings import CAM_SELECTS, CamSelectSpec
from .entity import CloudEdgeEntity, controllers


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        CameraSelect(c, spec)
        for c in controllers(hass, entry)
        for spec in CAM_SELECTS
        if c.supports(spec.feature or "", spec.code)
    )


class CameraSelect(CloudEdgeEntity, SelectEntity):
    """Gilt ab dem nächsten Aufwachen der Kamera."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, ctrl, spec: CamSelectSpec) -> None:
        super().__init__(ctrl, spec.key)
        self._spec = spec
        self._attr_icon = spec.icon
        self._attr_options = list(spec.options.values())

    @property
    def current_option(self) -> str | None:
        value = self.ctrl.iot_value(self._spec.code)
        try:
            return self._spec.options.get(int(value))
        except (TypeError, ValueError):
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"iot_code": self._spec.code, "hinweis": "Gilt ab dem nächsten Aufwachen der Kamera"}

    async def async_select_option(self, option: str) -> None:
        for value, name in self._spec.options.items():
            if name == option:
                await self.ctrl.async_set_iot(self._spec.code, value)
                return
