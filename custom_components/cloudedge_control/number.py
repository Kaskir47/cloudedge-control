"""Zahlenwerte für die Weck-Regeln."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    S_AUTO_BATTERY_MIN,
    S_GRAB_TIMEOUT_S,
    S_HARD_BATTERY_MIN,
    S_LIVE_DURATION_S,
    S_MAX_FAILURES,
    S_MAX_WAKES_DAY,
    S_MIN_INTERVAL_MIN,
    S_MOTION_HOLD_S,
)
from .camera_settings import CAM_NUMBERS, CamNumberSpec
from .entity import CloudEdgeEntity, controllers


@dataclass(frozen=True, kw_only=True)
class CENumberDescription(NumberEntityDescription):
    battery_only: bool = False


NUMBERS = (
    CENumberDescription(key=S_MAX_WAKES_DAY, native_min_value=0, native_max_value=200, native_step=1, icon="mdi:counter"),
    CENumberDescription(key=S_MIN_INTERVAL_MIN, native_min_value=0, native_max_value=720, native_step=1, native_unit_of_measurement=UnitOfTime.MINUTES, icon="mdi:timer-sand"),
    CENumberDescription(key=S_AUTO_BATTERY_MIN, native_min_value=0, native_max_value=100, native_step=1, native_unit_of_measurement=PERCENTAGE, icon="mdi:battery-50", battery_only=True),
    CENumberDescription(key=S_HARD_BATTERY_MIN, native_min_value=0, native_max_value=100, native_step=1, native_unit_of_measurement=PERCENTAGE, icon="mdi:battery-alert", battery_only=True),
    CENumberDescription(key=S_LIVE_DURATION_S, native_min_value=10, native_max_value=1800, native_step=10, native_unit_of_measurement=UnitOfTime.SECONDS, icon="mdi:timer-play"),
    CENumberDescription(key=S_GRAB_TIMEOUT_S, native_min_value=10, native_max_value=120, native_step=5, native_unit_of_measurement=UnitOfTime.SECONDS, icon="mdi:timer-alert"),
    CENumberDescription(key=S_MOTION_HOLD_S, native_min_value=5, native_max_value=3600, native_step=5, native_unit_of_measurement=UnitOfTime.SECONDS, icon="mdi:motion-sensor"),
    CENumberDescription(key=S_MAX_FAILURES, native_min_value=0, native_max_value=20, native_step=1, icon="mdi:alert-circle-outline"),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entities: list[NumberEntity] = []
    for c in controllers(hass, entry):
        entities += [SettingNumber(c, d) for d in NUMBERS if c.is_battery or not d.battery_only]
        entities += [CameraNumber(c, spec) for spec in CAM_NUMBERS if c.supports(spec.feature, spec.code)]
    async_add_entities(entities)


class SettingNumber(CloudEdgeEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(self, ctrl, description: CENumberDescription) -> None:
        super().__init__(ctrl, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float:
        return float(self.ctrl.settings[self.entity_description.key])

    async def async_set_native_value(self, value: float) -> None:
        self.ctrl.set_setting(self.entity_description.key, int(value))


class CameraNumber(CloudEdgeEntity, NumberEntity):
    """Empfindlichkeit in der Kamera selbst; gilt ab dem nächsten Aufwachen."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.SLIDER
    _attr_native_step = 1

    def __init__(self, ctrl, spec: CamNumberSpec) -> None:
        super().__init__(ctrl, spec.key)
        self._spec = spec
        self._attr_icon = spec.icon
        self._attr_native_min_value = spec.min_value
        self._attr_native_max_value = spec.max_value

    @property
    def native_value(self) -> float | None:
        value = self.ctrl.iot_value(self._spec.code)
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @property
    def extra_state_attributes(self) -> dict:
        return {"iot_code": self._spec.code, "hinweis": "Gilt ab dem nächsten Aufwachen der Kamera"}

    async def async_set_native_value(self, value: float) -> None:
        await self.ctrl.async_set_iot(self._spec.code, int(value))
