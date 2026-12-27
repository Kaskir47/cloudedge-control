"""Ruhezeit Beginn/Ende."""
from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import S_QUIET_END, S_QUIET_START
from .entity import CloudEdgeEntity, controllers
from .policy import parse_time


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        SettingTime(c, key) for c in controllers(hass, entry) for key in (S_QUIET_START, S_QUIET_END)
    )


class SettingTime(CloudEdgeEntity, TimeEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:clock-outline"

    def __init__(self, ctrl, key: str) -> None:
        super().__init__(ctrl, key)
        self._key = key

    @property
    def native_value(self) -> time:
        return parse_time(self.ctrl.settings[self._key], time(0, 0))

    async def async_set_value(self, value: time) -> None:
        self.ctrl.set_setting(self._key, value.strftime("%H:%M:%S"))
