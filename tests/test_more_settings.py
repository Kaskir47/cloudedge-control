"""Weitere Kamera-Einstellungen: LED, Sirene, SD-Aufnahmeart."""
from .test_integration import SN, api, setup  # noqa: F401


async def test_led_siren_and_sd_mode(hass, setup, api):  # noqa: F811
    led = "switch.kamera_innenhof_camera_status_led"
    siren = "switch.kamera_innenhof_camera_siren_on_motion"
    sd = "select.kamera_innenhof_camera_sd_record_mode"
    assert hass.states.get(led).state == "on"
    assert hass.states.get(siren).state == "off"
    assert hass.states.get(sd).state == "ereignis"
    # Unbekannte Codes (z. B. Flimmerschutz) -> keine Entität
    assert hass.states.get("select.kamera_innenhof_camera_anti_flicker") is None
    await hass.services.async_call("select", "select_option", {"entity_id": sd, "option": "dauer"}, blocking=True)
    api.set_device_iot_value.assert_called_with(SN, "104", 0)
    await hass.services.async_call("switch", "turn_off", {"entity_id": led}, blocking=True)
    api.set_device_iot_value.assert_called_with(SN, "103", 0)
    api.wake_device.assert_not_called()
