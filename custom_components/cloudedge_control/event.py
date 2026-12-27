"""Ereignis-Entität „Alarm“ für Automationen (Bewegung, Person, Tier, …)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import EVENT_TYPES
from .entity import CloudEdgeEntity, controllers


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(AlarmEvent(c, "alarm") for c in controllers(hass, entry))


class AlarmEvent(CloudEdgeEntity, EventEntity):
    _attr_device_class = EventDeviceClass.MOTION
    _attr_event_types = EVENT_TYPES

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.ctrl.async_add_event_listener(self._handle))

    @callback
    def _handle(self, event_type: str, data: dict[str, Any]) -> None:
        self._trigger_event(event_type, data)
        self.async_write_ha_state()
