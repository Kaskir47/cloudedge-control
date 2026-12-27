from unittest.mock import MagicMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cloudedge_control.const import DOMAIN

SN = "ppsl0000000000000000"
DEVICE = {"snNum": SN, "deviceID": 123, "deviceName": "Kamera Innenhof", "_category": "snap"}
JPEG = b"\xff\xd8\xff" + b"0" * 200


@pytest.fixture
def api():
    client = MagicMock()
    client.get_camera_devices.return_value = [DEVICE]
    client.get_device_iot_config.return_value = {
        "154": 55, "156": {"value": 0}, "1007": 70, "1": "cid",
        "106": 1, "107": 1, "108": 1, "224": 2, "150": 1, "151": 8,
        "103": 1, "104": 1, "187": 0}
    client.set_device_iot_value.return_value = True
    client.get_device_status.return_value = "dormancy"
    with patch("custom_components.cloudedge_control.hub.meari_api.build_api_client", return_value=client), \
         patch("custom_components.cloudedge_control.hub.meari_motion.MotionEventListener") as listener:
        listener.return_value.register.return_value = lambda: None
        yield client


@pytest.fixture
async def setup(hass, api):
    entry = MockConfigEntry(domain=DOMAIN, data={
        "email": "a@b.de", "password": "x", "country_code": "DE", "phone_code": "49",
        "app_profile": "cloudedge", "cameras": [SN]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return hass.data[DOMAIN][entry.entry_id].controllers[SN]


async def test_setup_reads_cloud_without_waking(hass, setup, api):
    assert hass.states.get("sensor.kamera_innenhof_battery").state == "55"
    assert hass.states.get("sensor.kamera_innenhof_status").state == "schlaeft"
    assert hass.states.get("switch.kamera_innenhof_automatic_wake_allowed").state == "off"
    api.wake_device.assert_not_called()
    assert hass.states.get("camera.kamera_innenhof") is not None


async def test_manual_snapshot(hass, setup, api):
    with patch("custom_components.cloudedge_control.controller.grab_snapshot", return_value=JPEG) as grab:
        await hass.services.async_call("button", "press", {"entity_id": "button.kamera_innenhof_take_snapshot"}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
    grab.assert_called_once()
    assert setup.image == JPEG
    assert hass.states.get("sensor.kamera_innenhof_wakes_today").state == "1"
    assert hass.states.get("camera.kamera_innenhof").attributes["bildquelle"] == "weckbild"


async def test_service_respects_rules_unless_forced(hass, setup):
    with patch("custom_components.cloudedge_control.controller.grab_snapshot", return_value=JPEG) as grab:
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(DOMAIN, "take_snapshot", {"entity_id": "camera.kamera_innenhof"}, blocking=True)
        grab.assert_not_called()
        await hass.services.async_call(DOMAIN, "take_snapshot", {"entity_id": "camera.kamera_innenhof", "force": True}, blocking=True)
        await hass.async_block_till_done()
        grab.assert_called_once()


async def test_motion_with_cloud_image_and_wake_rules(hass, setup):
    events = []
    hass.bus.async_listen("state_changed", lambda e: events.append(e) if e.data["entity_id"] == "event.kamera_innenhof_alarm" else None)
    with patch("custom_components.cloudedge_control.controller.grab_snapshot", return_value=JPEG) as grab:
        setup.on_motion_threadsafe("Person", JPEG)
        await hass.async_block_till_done()
        assert hass.states.get("binary_sensor.kamera_innenhof_motion").state == "on"
        assert hass.states.get("binary_sensor.kamera_innenhof_person").state == "on"
        assert hass.states.get("event.kamera_innenhof_alarm").attributes["event_type"] == "person"
        assert setup.image_source == "cloud_alarmbild"
        grab.assert_not_called()  # Wecken bei Bewegung ist aus

        await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.kamera_innenhof_snapshot_on_motion"}, blocking=True)
        await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.kamera_innenhof_automatic_wake_allowed"}, blocking=True)
        setup.on_motion_threadsafe("PIR", None)
        await hass.async_block_till_done()
        assert grab.call_count == 1
        setup.on_motion_threadsafe("PIR", None)  # Mindestabstand greift
        await hass.async_block_till_done()
        assert grab.call_count == 1
    assert "Mindestabstand" in hass.states.get("sensor.kamera_innenhof_automatic_wake").state


async def test_failures_pause_automation(hass, setup):
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.kamera_innenhof_automatic_wake_allowed"}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.kamera_innenhof_minimum_interval_between_wakes", "value": 0}, blocking=True)
    with patch("custom_components.cloudedge_control.controller.grab_snapshot", return_value=None):
        for _ in range(3):
            await setup.async_request_snapshot("dienst", automatic=True)
    assert setup.stats.failures_in_row == 2
    assert hass.states.get("binary_sensor.kamera_innenhof_automation_paused").state == "on"
    await hass.services.async_call("button", "press", {"entity_id": "button.kamera_innenhof_clear_pause"}, blocking=True)
    assert hass.states.get("binary_sensor.kamera_innenhof_automation_paused").state == "off"


async def test_settings_persist_across_reload(hass, setup):
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await hass.services.async_call("number", "set_value", {"entity_id": "number.kamera_innenhof_max_automatic_wakes_per_day", "value": 7}, blocking=True)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("number.kamera_innenhof_max_automatic_wakes_per_day").state == "7.0"


async def test_options_flow_reloads_with_new_settings(hass, setup):
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"cameras": [SN]})
    assert result["step_id"] == "general"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {
        "event_poll_s": 30, "status_poll_min": 15, "use_mqtt": False, "save_images": True, "retention_days": 3})
    assert result["step_id"] == "passwords"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {f"pw_{SN}": "123456"})
    await hass.async_block_till_done()
    assert entry.options["video_passwords"] == {SN: "123456"}
    assert entry.options["cameras"] == [SN]
    ctrl = hass.data[DOMAIN][entry.entry_id].controllers[SN]
    assert ctrl.video_password == "123456"
    assert hass.data[DOMAIN][entry.entry_id].mqtt_enabled is False
