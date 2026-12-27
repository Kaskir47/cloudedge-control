"""Einrichtung und Optionen."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    APP_PROFILES,
    CONF_APP_PROFILE,
    CONF_CAMERAS,
    CONF_COUNTRY_CODE,
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_PHONE_CODE,
    DEFAULT_APP_PROFILE,
    DEFAULT_COUNTRY_CODE,
    DEFAULT_EVENT_POLL_S,
    DEFAULT_PHONE_CODE,
    DEFAULT_RETENTION_DAYS,
    DEFAULT_SAVE_IMAGES,
    DEFAULT_STATUS_POLL_MIN,
    DEFAULT_USE_MQTT,
    DOMAIN,
    NAME,
    OPT_EVENT_POLL_S,
    OPT_RETENTION_DAYS,
    OPT_SAVE_IMAGES,
    OPT_STATUS_POLL_MIN,
    OPT_USE_MQTT,
    OPT_VIDEO_PASSWORDS,
)
from .hub import build_client


def _camera_label(dev: dict[str, Any]) -> str:
    kind = "Akku" if str(dev.get("_category", "")).lower() == "snap" else "Netz"
    return f"{dev.get('deviceName') or dev.get('snNum')} ({kind}, …{str(dev.get('snNum'))[-4:]})"


class CloudEdgeControlConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._devices: dict[str, dict[str, Any]] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                **user_input,
                CONF_COUNTRY_CODE: user_input[CONF_COUNTRY_CODE].strip().upper(),
                CONF_PHONE_CODE: str(user_input[CONF_PHONE_CODE]).strip().lstrip("+"),
            }
            await self.async_set_unique_id(
                f"{data[CONF_EMAIL].strip().lower()}|{data[CONF_APP_PROFILE]}"
            )
            self._abort_if_unique_id_configured()
            client = build_client(data)
            try:
                await self.hass.async_add_executor_job(client.login)
            except (RuntimeError, ValueError, KeyError):
                errors["base"] = "invalid_auth"
            except OSError:
                errors["base"] = "cannot_connect"
            else:
                self._data = data
                self._devices = {
                    str(d["snNum"]): d for d in client.get_camera_devices() if d.get("snNum")
                }
                if not self._devices:
                    errors["base"] = "no_cameras"
                else:
                    return await self.async_step_cameras()

        schema = vol.Schema(
            {
                vol.Required(CONF_EMAIL): str,
                vol.Required(CONF_PASSWORD): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Required(CONF_COUNTRY_CODE, default=DEFAULT_COUNTRY_CODE): str,
                vol.Required(CONF_PHONE_CODE, default=DEFAULT_PHONE_CODE): str,
                vol.Required(CONF_APP_PROFILE, default=DEFAULT_APP_PROFILE): vol.In(APP_PROFILES),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_cameras(self, user_input: dict[str, Any] | None = None):
        if user_input is not None and user_input.get(CONF_CAMERAS):
            return self.async_create_entry(
                title=f"{NAME} ({self._data[CONF_EMAIL]})",
                data={**self._data, CONF_CAMERAS: list(user_input[CONF_CAMERAS])},
            )
        options = {sn: _camera_label(dev) for sn, dev in self._devices.items()}
        schema = vol.Schema({vol.Required(CONF_CAMERAS): cv.multi_select(options)})
        return self.async_show_form(
            step_id="cameras",
            data_schema=schema,
            errors={"base": "select_camera"} if user_input is not None else {},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return CloudEdgeControlOptionsFlow()


class CloudEdgeControlOptionsFlow(config_entries.OptionsFlow):
    def __init__(self) -> None:
        self._general: dict[str, Any] = {}
        self._cameras: list[str] | None = None

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Erst die Kameras, dann die kontoweiten Einstellungen."""
        hub = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        if hub is None:
            return await self.async_step_general()
        if user_input is not None and user_input.get(CONF_CAMERAS):
            self._cameras = list(user_input[CONF_CAMERAS])
            return await self.async_step_general()
        try:
            devices = await self.hass.async_add_executor_job(hub.devices)
        except Exception:  # pylint: disable=broad-exception-caught
            return await self.async_step_general()
        current = (
            self.config_entry.options.get(CONF_CAMERAS)
            or self.config_entry.data.get(CONF_CAMERAS)
            or list(devices)
        )
        options = {sn: _camera_label(dev) for sn, dev in devices.items()}
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_CAMERAS, default=[sn for sn in current if sn in options]
                ): cv.multi_select(options)
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            errors={"base": "select_camera"} if user_input is not None else {},
        )

    async def async_step_general(self, user_input: dict[str, Any] | None = None):
        opts = self.config_entry.options
        if user_input is not None:
            self._general = user_input
            return await self.async_step_passwords()
        schema = vol.Schema(
            {
                vol.Required(OPT_EVENT_POLL_S, default=opts.get(OPT_EVENT_POLL_S, DEFAULT_EVENT_POLL_S)): NumberSelector(
                    NumberSelectorConfig(min=5, max=300, step=1, unit_of_measurement="s", mode=NumberSelectorMode.BOX)
                ),
                vol.Required(OPT_STATUS_POLL_MIN, default=opts.get(OPT_STATUS_POLL_MIN, DEFAULT_STATUS_POLL_MIN)): NumberSelector(
                    NumberSelectorConfig(min=1, max=120, step=1, unit_of_measurement="min", mode=NumberSelectorMode.BOX)
                ),
                vol.Required(OPT_USE_MQTT, default=opts.get(OPT_USE_MQTT, DEFAULT_USE_MQTT)): bool,
                vol.Required(OPT_SAVE_IMAGES, default=opts.get(OPT_SAVE_IMAGES, DEFAULT_SAVE_IMAGES)): bool,
                vol.Required(OPT_RETENTION_DAYS, default=opts.get(OPT_RETENTION_DAYS, DEFAULT_RETENTION_DAYS)): NumberSelector(
                    NumberSelectorConfig(min=1, max=365, step=1, unit_of_measurement="Tage", mode=NumberSelectorMode.BOX)
                ),
            }
        )
        return self.async_show_form(step_id="general", data_schema=schema)

    async def async_step_passwords(self, user_input: dict[str, Any] | None = None):
        hub = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        ctrls = list(hub.controllers.values()) if hub else []
        current = self.config_entry.options.get(OPT_VIDEO_PASSWORDS, {}) or {}
        if user_input is not None or not ctrls:
            passwords = {
                c.sn: str((user_input or {}).get(f"pw_{c.sn}", "") or "").strip() for c in ctrls
            }
            data = {
                **self._general,
                OPT_VIDEO_PASSWORDS: {k: v for k, v in passwords.items() if v},
            }
            cams = self._cameras or self.config_entry.options.get(CONF_CAMERAS)
            if cams:
                data[CONF_CAMERAS] = cams
            return self.async_create_entry(data=data)
        schema = vol.Schema(
            {
                vol.Optional(
                    f"pw_{c.sn}",
                    description={"suggested_value": current.get(c.sn, "")},
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
                for c in ctrls
            }
        )
        names = ", ".join(f"pw_…{c.sn[-4:]} = {c.name}" for c in ctrls)
        return self.async_show_form(
            step_id="passwords",
            data_schema=schema,
            description_placeholders={"cameras": names},
        )
