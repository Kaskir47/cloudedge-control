"""Schalter für die Weck-Regeln."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .camera_settings import CAM_SWITCHES, CamSwitchSpec
from .const import (
    EVENT_TYPES,
    S_AUTO_WAKE,
    S_LIVE_VIEW_WAKES,
    S_QUIET_ENABLED,
    S_WAKE_ON_MOTION,
    filter_key,
)
from .entity import CloudEdgeEntity, controllers

SWITCHES = {
    S_AUTO_WAKE: "mdi:alarm-light-outline",
    S_WAKE_ON_MOTION: "mdi:motion-sensor",
    S_LIVE_VIEW_WAKES: "mdi:television-play",
    S_QUIET_ENABLED: "mdi:sleep",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entities: list[SwitchEntity] = []
    for c in controllers(hass, entry):
        entities += [SettingSwitch(c, key, icon) for key, icon in SWITCHES.items()]
        entities += [FilterSwitch(c, t) for t in EVENT_TYPES]
        entities += [CameraSwitch(c, spec) for spec in CAM_SWITCHES if c.supports(spec.feature, spec.code)]
    async_add_entities(entities)


class SettingSwitch(CloudEdgeEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, ctrl, key: str, icon: str) -> None:
        super().__init__(ctrl, key)
        self._key = key
        self._attr_icon = icon

    @property
    def is_on(self) -> bool:
        return bool(self.ctrl.settings[self._key])

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.ctrl.set_setting(self._key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.ctrl.set_setting(self._key, False)


class FilterSwitch(SettingSwitch):
    """Meldungen dieser Alarmart in HA an/aus. Ändert nichts an der Kamera."""

    def __init__(self, ctrl, event_type: str) -> None:
        super().__init__(ctrl, filter_key(event_type), "mdi:filter-outline")


class CameraSwitch(CloudEdgeEntity, SwitchEntity):
    """Einstellung in der Kamera selbst; gilt ab dem nächsten Aufwachen."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, ctrl, spec: CamSwitchSpec) -> None:
        super().__init__(ctrl, spec.key)
        self._spec = spec
        self._attr_icon = spec.icon

    @property
    def is_on(self) -> bool | None:
        value = self.ctrl.iot_value(self._spec.code)
        if value is None:
            return None
        try:
            return int(value) == 1
        except (TypeError, ValueError):
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"iot_code": self._spec.code, "hinweis": "Gilt ab dem nächsten Aufwachen der Kamera"}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.ctrl.async_set_iot(self._spec.code, 1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.ctrl.async_set_iot(self._spec.code, 0)
