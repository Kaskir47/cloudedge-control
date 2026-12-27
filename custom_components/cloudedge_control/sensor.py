"""Sensoren: Akku, Status, Weck-Statistik, Prognose."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import REASON_LABELS, STATUS_OPTIONS
from .controller import CameraController
from .entity import CloudEdgeEntity, controllers
from .policy import BLOCK_LABELS


@dataclass(frozen=True, kw_only=True)
class CESensorDescription(SensorEntityDescription):
    value: Callable[[CameraController], Any]
    attrs: Callable[[CameraController], dict[str, Any]] | None = None
    battery_only: bool = False


SENSORS: tuple[CESensorDescription, ...] = (
    CESensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda c: c.battery,
        attrs=lambda c: {"stand_von": c.status_updated.isoformat() if c.status_updated else None},
        battery_only=True,
    ),
    CESensorDescription(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUS_OPTIONS,
        value=lambda c: c.status,
    ),
    CESensorDescription(
        key="wifi_signal",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda c: c.wifi,
    ),
    CESensorDescription(
        key="wakes_today",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement="Weckvorgänge",
        value=lambda c: c.stats.wakes_today,
        attrs=lambda c: {
            "davon_automatisch": c.stats.auto_wakes_today,
            "insgesamt": c.stats.total_wakes,
        },
    ),
    CESensorDescription(
        key="awake_time_today",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value=lambda c: round(c.stats.awake_seconds_today),
    ),
    CESensorDescription(
        key="last_wake",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda c: c.last_wake_dt,
        attrs=lambda c: {
            "grund": REASON_LABELS.get(c.stats.last_wake_reason or "", c.stats.last_wake_reason),
            "erfolgreich": c.stats.last_wake_ok,
        },
    ),
    CESensorDescription(
        key="last_image",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda c: c.image_time,
        attrs=lambda c: {"quelle": c.image_source},
    ),
    CESensorDescription(
        key="last_event",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda c: c.last_event,
        attrs=lambda c: {"art": c.motion_type},
    ),
    CESensorDescription(
        key="auto_wake_state",
        value=lambda c: BLOCK_LABELS.get(c.auto_state, c.auto_state),
        attrs=lambda c: {
            "code": c.auto_state,
            "letzte_sperre": BLOCK_LABELS.get(c.last_block, c.last_block),
            "letzte_sperre_zeit": c.last_block_time.isoformat() if c.last_block_time else None,
            "fehlversuche_in_folge": c.stats.failures_in_row,
        },
    ),
    CESensorDescription(
        key="battery_drain",
        native_unit_of_measurement="%/Tag",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda c: c.drain_per_day,
        battery_only=True,
    ),
    CESensorDescription(
        key="battery_remaining",
        native_unit_of_measurement=UnitOfTime.DAYS,
        device_class=SensorDeviceClass.DURATION,
        suggested_display_precision=1,
        value=lambda c: c.remaining_days,
        battery_only=True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        CESensor(c, d)
        for c in controllers(hass, entry)
        for d in SENSORS
        if c.is_battery or not d.battery_only
    )


class CESensor(CloudEdgeEntity, SensorEntity):
    entity_description: CESensorDescription

    def __init__(self, ctrl: CameraController, description: CESensorDescription) -> None:
        super().__init__(ctrl, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.ctrl)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs is None:
            return None
        return self.entity_description.attrs(self.ctrl)
