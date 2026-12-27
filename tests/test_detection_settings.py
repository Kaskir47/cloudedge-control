"""Erkennungs-Einstellungen der Kamera und Meldungsfilter in HA."""
from .test_integration import SN, api, setup  # noqa: F401


async def test_camera_settings_only_for_known_codes(hass, setup, api):  # noqa: F811
    assert hass.states.get("switch.kamera_innenhof_camera_person_detection_ai").state == "on"
    assert hass.states.get("number.kamera_innenhof_camera_pir_sensitivity").state == "8.0"
    assert hass.states.get("number.kamera_innenhof_camera_person_sensitivity").state == "2.0"
    # Code 109/110 (Geräusch) kennt diese Kamera nicht -> keine Entität
    assert hass.states.get("switch.kamera_innenhof_camera_sound_detection") is None
    assert hass.states.get("sensor.kamera_innenhof_battery").state == "55"  # verschachtelte Werte


async def test_writing_camera_setting_goes_to_cloud_copy(hass, setup, api):  # noqa: F811
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.kamera_innenhof_camera_person_detection_ai"}, blocking=True)
    api.set_device_iot_value.assert_called_with(SN, "108", 0)
    assert hass.states.get("switch.kamera_innenhof_camera_person_detection_ai").state == "off"
    await hass.services.async_call("number", "set_value", {"entity_id": "number.kamera_innenhof_camera_pir_sensitivity", "value": 4}, blocking=True)
    api.set_device_iot_value.assert_called_with(SN, "151", 4)
    api.wake_device.assert_not_called()


async def test_filter_suppresses_event_type(hass, setup):  # noqa: F811
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.kamera_innenhof_report_animal"}, blocking=True)
    before = setup.image
    setup.on_motion_threadsafe("Pet", b"\xff\xd8x")
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.kamera_innenhof_motion").state == "off"
    assert hass.states.get("event.kamera_innenhof_alarm").state == "unknown"
    assert setup.image == before
    setup.on_motion_threadsafe("Person", None)  # andere Arten laufen weiter
    await hass.async_block_till_done()
    assert hass.states.get("event.kamera_innenhof_alarm").attributes["event_type"] == "person"
