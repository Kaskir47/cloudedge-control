"""Alarmarten: vom Rohereignis bis zum Ereignis in HA."""
import json
from unittest.mock import MagicMock

import pytest

from custom_components.cloudedge_control.meari.media.motion import MotionEventListener

from .test_integration import SN, api, setup  # noqa: F401  (Fixtures)


def payload(evt: int) -> bytes:
    return json.dumps({"deviceID": "123", "snNum": SN, "evt": evt, "msgID": evt}).encode()


@pytest.mark.parametrize(
    ("evt", "kind", "name"),
    [(20, "motion", "Person"), (18, "motion", "Pet"), (19, "motion", "Package"), (12, "motion", "Face detected"),
     (14, "sound", "Dog bark"), (10, "sound", "Tamper"), (39, "sound", "Fire"), (21, "sound", "SD card removed")],
)
def test_listener_dispatches_all_types(evt, kind, name):
    listener = MotionEventListener(MagicMock())
    on_motion, on_sound = MagicMock(), MagicMock()
    listener.register("123", SN, on_motion, on_sound, MagicMock(), MagicMock())
    listener._handle_payload(payload(evt), "event list")  # noqa: SLF001
    if kind == "motion":
        assert on_motion.call_args[0][0] == name
        on_sound.assert_not_called()
    else:
        on_sound.assert_called_once_with(name)
        on_motion.assert_not_called()


@pytest.mark.parametrize(
    ("handler", "name", "event_type", "motion", "sound", "tamper"),
    [("motion", "Pet", "tier", True, False, False),
     ("motion", "Package", "paket", True, False, False),
     ("sound", "Dog bark", "tier", False, True, False),
     ("sound", "Tamper", "manipulation", False, False, True),
     ("sound", "Fire", "feuer", False, False, False),
     ("sound", "SD card removed", "sd_karte_entfernt", False, False, False),
     ("sound", "Noise", "geraeusch", False, True, False)],
)
async def test_controller_maps_types(hass, setup, handler, name, event_type, motion, sound, tamper):  # noqa: F811
    if handler == "motion":
        setup.on_motion_threadsafe(name, None)
    else:
        setup.on_sound_threadsafe(name)
    await hass.async_block_till_done()
    assert hass.states.get("event.kamera_innenhof_alarm").attributes["event_type"] == event_type
    assert hass.states.get("binary_sensor.kamera_innenhof_motion").state == ("on" if motion else "off")
    assert hass.states.get("binary_sensor.kamera_innenhof_sound").state == ("on" if sound else "off")
    assert hass.states.get("binary_sensor.kamera_innenhof_tamper").state == ("on" if tamper else "off")
