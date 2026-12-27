"""Binärsensoren: Bewegung, Person, Geräusch, Wach, Laden, Automatik pausiert."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import S_MAX_FAILURES
from .controller import CameraController
from .entity import CloudEdgeEntity, controllers


@dataclass(frozen=True, kw_only=True)
class CEBinaryDescription(BinarySensorEntityDescription):
    value: Callable[[CameraController], bool]
    attrs: Callable[[CameraController], dict[str, Any]] | None = None
    battery_only: bool = False


BINARY: tuple[CEBinaryDescription, ...] = (
    CEBinaryDescription(
        key="motion",
        device_class=BinarySensorDeviceClass.MOTION,
        value=lambda c: c.motion,
        attrs=lambda c: {"art": c.motion_type},
    ),
    CEBinaryDescription(
        key="person",
        device_class=BinarySensorDeviceClass.OCCUPANCY,
        value=lambda c: c.person,
    ),
    CEBinaryDescription(
        key="sound",
        device_class=BinarySensorDeviceClass.SOUND,
        value=lambda c: c.sound,
    ),
    CEBinaryDescription(
        key="tamper",
        device_class=BinarySensorDeviceClass.TAMPER,
        value=lambda c: c.tamper,
    ),
    CEBinaryDescription(
        key="awake",
        device_class=BinarySensorDeviceClass.RUNNING,
        value=lambda c: c.busy,
        attrs=lambda c: {"live": c.live is not None},
    ),
    CEBinaryDescription(
        key="charging",
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
        value=lambda c: c.charging,
        battery_only=True,
    ),
    CEBinaryDescription(
        key="auto_paused",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda c: int(c.settings[S_MAX_FAILURES]) > 0
        and c.stats.failures_in_row >= int(c.settings[S_MAX_FAILURES]),
        attrs=lambda c: {"fehlversuche_in_folge": c.stats.failures_in_row},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        CEBinary(c, d)
        for c in controllers(hass, entry)
        for d in BINARY
        if c.is_battery or not d.battery_only
    )


class CEBinary(CloudEdgeEntity, BinarySensorEntity):
    entity_description: CEBinaryDescription

    def __init__(self, ctrl: CameraController, description: CEBinaryDescription) -> None:
        super().__init__(ctrl, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        return bool(self.entity_description.value(self.ctrl))

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs is None:
            return None
        return self.entity_description.attrs(self.ctrl)
