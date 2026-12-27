from unittest.mock import MagicMock, patch

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.cloudedge_control.const import DOMAIN

DEVICES = [
    {"snNum": "ppsl1111", "deviceName": "Kamera Innenhof", "_category": "snap"},
    {"snNum": "ppsl2222", "deviceName": "Kamera Garten", "_category": "snap"},
]
USER = {"email": "a@b.de", "password": "x", "country_code": "de", "phone_code": "+49", "app_profile": "cloudedge"}


async def test_full_flow(hass):
    client = MagicMock()
    client.get_camera_devices.return_value = DEVICES
    with patch("custom_components.cloudedge_control.config_flow.build_client", return_value=client), \
         patch("custom_components.cloudedge_control.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
        assert result["step_id"] == "cameras"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"cameras": ["ppsl1111"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["cameras"] == ["ppsl1111"]
    assert result["data"]["country_code"] == "DE" and result["data"]["phone_code"] == "49"


async def test_bad_login(hass):
    client = MagicMock()
    client.login.side_effect = RuntimeError("1003")
    with patch("custom_components.cloudedge_control.config_flow.build_client", return_value=client):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["errors"] == {"base": "invalid_auth"}
