"""Knöpfe: Bild holen, Live starten/beenden, Fehlversuche zurücksetzen."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import REASON_MANUAL_LIVE, REASON_MANUAL_SNAPSHOT
from .entity import CloudEdgeEntity, controllers
from .policy import ALLOWED, BLOCK_LABELS


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entities = []
    for c in controllers(hass, entry):
        entities += [
            SnapshotButton(c, "snapshot"),
            LiveButton(c, "live_start"),
            StopLiveButton(c, "live_stop"),
            ResetButton(c, "reset_failures"),
        ]
    async_add_entities(entities)


def _check(ctrl, verdict: str) -> None:
    if verdict != ALLOWED:
        raise HomeAssistantError(
            f"{ctrl.name}: nicht ausgeführt – {BLOCK_LABELS.get(verdict, verdict)}"
        )


class SnapshotButton(CloudEdgeEntity, ButtonEntity):
    _attr_icon = "mdi:camera-iris"

    async def async_press(self) -> None:
        # Manuell: gilt nur die absolute Akku-Untergrenze.
        _check(self.ctrl, await self.ctrl.async_request_snapshot(
            REASON_MANUAL_SNAPSHOT, automatic=False, background=True
        ))


class LiveButton(CloudEdgeEntity, ButtonEntity):
    _attr_icon = "mdi:play-circle"

    async def async_press(self) -> None:
        _check(self.ctrl, await self.ctrl.async_start_live(REASON_MANUAL_LIVE, automatic=False))


class StopLiveButton(CloudEdgeEntity, ButtonEntity):
    _attr_icon = "mdi:stop-circle"

    async def async_press(self) -> None:
        self.ctrl.stop_live()


class ResetButton(CloudEdgeEntity, ButtonEntity):
    _attr_icon = "mdi:restore"
    _attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        self.ctrl.reset_failures()
