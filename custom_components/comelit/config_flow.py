"""Config flow and Options flow for Comelit SimpleHome/Vedo."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import (
    CONF_BINARY_SENSORS,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
)
from homeassistant.core import callback
import voluptuous as vol

from .const import (
    CONF_CLIENT,
    CONF_ENABLE_CLIMATE_SELECT,
    CONF_ENABLE_DEHUMIDIFIER,
    CONF_ENABLE_DOORBELL,
    CONF_ENABLE_HUB,
    CONF_ENABLE_VEDO,
    CONF_ENABLE_VIP_AUDIO,
    CONF_HUB,
    CONF_MQTT_PASSWORD,
    CONF_MQTT_USER,
    CONF_SERIAL,
    CONF_VEDO,
    CONF_VIP_AUDIO,
    CONF_VIP_ENTRANCE,
    CONF_VIP_SOURCE,
    CONF_VIP_TOKEN,
    DEFAULT_CLIENT,
    DEFAULT_HUB_SCAN_INTERVAL,
    DEFAULT_MQTT_PASSWORD,
    DEFAULT_MQTT_PORT,
    DEFAULT_MQTT_USER,
    DEFAULT_VEDO_PORT,
    DEFAULT_VEDO_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

TOKEN_RE = re.compile(r"^[a-fA-F0-9]{32}$")
ADDR_RE = re.compile(r"^[A-Za-z0-9#]{1,10}$")


async def _test_tcp(host: str, port: int, timeout: float = 5.0) -> bool:
    """Return True if host:port accepts a TCP connection."""
    try:
        _reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )
        writer.close()
        await writer.wait_closed()
        return True
    except (OSError, TimeoutError):
        return False


def _hub_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=d.get(CONF_HOST, "")): str,
            vol.Optional(
                CONF_PORT, default=d.get(CONF_PORT, DEFAULT_MQTT_PORT)
            ): vol.All(int, vol.Range(min=1, max=65535)),
            vol.Required(CONF_SERIAL, default=d.get(CONF_SERIAL, "")): str,
            vol.Required(CONF_USERNAME, default=d.get(CONF_USERNAME, "admin")): str,
            vol.Required(CONF_PASSWORD, default=d.get(CONF_PASSWORD, "")): str,
            vol.Optional(
                CONF_MQTT_USER, default=d.get(CONF_MQTT_USER, DEFAULT_MQTT_USER)
            ): str,
            vol.Optional(
                CONF_MQTT_PASSWORD,
                default=d.get(CONF_MQTT_PASSWORD, DEFAULT_MQTT_PASSWORD),
            ): str,
            vol.Optional(
                CONF_CLIENT, default=d.get(CONF_CLIENT, DEFAULT_CLIENT)
            ): str,
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=d.get(CONF_SCAN_INTERVAL, DEFAULT_HUB_SCAN_INTERVAL),
            ): vol.All(int, vol.Range(min=1, max=300)),
        }
    )


def _vedo_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=d.get(CONF_HOST, "")): str,
            vol.Optional(
                CONF_PORT, default=d.get(CONF_PORT, DEFAULT_VEDO_PORT)
            ): vol.All(int, vol.Range(min=1, max=65535)),
            vol.Required(CONF_PASSWORD, default=d.get(CONF_PASSWORD, "")): str,
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=d.get(CONF_SCAN_INTERVAL, DEFAULT_VEDO_SCAN_INTERVAL),
            ): vol.All(int, vol.Range(min=1, max=300)),
            vol.Optional(
                CONF_BINARY_SENSORS, default=d.get(CONF_BINARY_SENSORS, False)
            ): bool,
        }
    )


def _vip_audio_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=d.get(CONF_HOST, "")): str,
            vol.Required(CONF_VIP_TOKEN, default=d.get(CONF_VIP_TOKEN, "")): str,
            vol.Required(CONF_VIP_SOURCE, default=d.get(CONF_VIP_SOURCE, "")): str,
            vol.Required(
                CONF_VIP_ENTRANCE, default=d.get(CONF_VIP_ENTRANCE, "")
            ): str,
        }
    )


class ComelitConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Comelit SimpleHome/Vedo."""

    VERSION = 1

    def __init__(self) -> None:
        self._selected: dict[str, bool] = {}
        self._data: dict[str, Any] = {}
        self._reconfigure_entry: ConfigEntry | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return ComelitOptionsFlowHandler(config_entry)

    def _entry_unique_id(self, data: dict[str, Any]) -> str:
        if CONF_HUB in data and data[CONF_HUB]:
            return f"hub_{data[CONF_HUB][CONF_SERIAL]}"
        if CONF_VEDO in data and data[CONF_VEDO]:
            return f"vedo_{data[CONF_VEDO][CONF_HOST]}"
        if CONF_VIP_AUDIO in data and data[CONF_VIP_AUDIO]:
            return f"vip_{data[CONF_VIP_AUDIO][CONF_HOST]}"
        return DOMAIN

    def _entry_title(self, data: dict[str, Any]) -> str:
        parts = []
        if data.get(CONF_HUB):
            parts.append(f"Hub ({data[CONF_HUB][CONF_SERIAL]})")
        if data.get(CONF_VEDO):
            parts.append(f"Vedo ({data[CONF_VEDO][CONF_HOST]})")
        if data.get(CONF_VIP_AUDIO):
            parts.append("ViP Audio")
        return "Comelit " + " + ".join(parts) if parts else "Comelit SimpleHome/Vedo"

    async def _next_step(self) -> ConfigFlowResult:
        if self._selected.get(CONF_ENABLE_HUB) and CONF_HUB not in self._data:
            return await self.async_step_hub()
        if self._selected.get(CONF_ENABLE_VEDO) and CONF_VEDO not in self._data:
            return await self.async_step_vedo()
        if (
            self._selected.get(CONF_ENABLE_VIP_AUDIO)
            and CONF_VIP_AUDIO not in self._data
        ):
            return await self.async_step_vip_audio()

        if self._reconfigure_entry is not None:
            return self.async_update_reload_and_abort(
                self._reconfigure_entry,
                data_updates=self._data,
                title=self._entry_title(self._data),
            )

        await self.async_set_unique_id(self._entry_unique_id(self._data))
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=self._entry_title(self._data),
            data=self._data,
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose which Comelit subsystems to configure."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not any(
                user_input.get(k)
                for k in (CONF_ENABLE_HUB, CONF_ENABLE_VEDO, CONF_ENABLE_VIP_AUDIO)
            ):
                errors["base"] = "select_at_least_one"
            else:
                self._selected = dict(user_input)
                self._data = {}
                return await self._next_step()

        schema = vol.Schema(
            {
                vol.Optional(CONF_ENABLE_HUB, default=True): bool,
                vol.Optional(CONF_ENABLE_VEDO, default=False): bool,
                vol.Optional(CONF_ENABLE_VIP_AUDIO, default=False): bool,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_hub(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure the Comelit SimpleHome Hub (MQTT)."""
        errors: dict[str, str] = {}
        defaults = None
        if self._reconfigure_entry is not None:
            defaults = self._reconfigure_entry.data.get(CONF_HUB)

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            serial = user_input[CONF_SERIAL].strip()
            if not host or not serial:
                errors["base"] = "invalid_input"
            elif not await _test_tcp(host, port):
                errors["base"] = "cannot_connect"
            else:
                cleaned = dict(user_input)
                cleaned[CONF_HOST] = host
                cleaned[CONF_SERIAL] = serial
                self._data[CONF_HUB] = cleaned
                return await self._next_step()
            defaults = user_input

        return self.async_show_form(
            step_id="hub",
            data_schema=_hub_schema(defaults),
            errors=errors,
        )

    async def async_step_vedo(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure the Comelit Vedo alarm central (HTTP)."""
        errors: dict[str, str] = {}
        defaults = None
        if self._reconfigure_entry is not None:
            defaults = self._reconfigure_entry.data.get(CONF_VEDO)

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            if not host:
                errors["base"] = "invalid_input"
            elif not await _test_tcp(host, port):
                errors["base"] = "cannot_connect"
            else:
                cleaned = dict(user_input)
                cleaned[CONF_HOST] = host
                self._data[CONF_VEDO] = cleaned
                return await self._next_step()
            defaults = user_input

        return self.async_show_form(
            step_id="vedo",
            data_schema=_vedo_schema(defaults),
            errors=errors,
        )

    async def async_step_vip_audio(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure optional native ViP intercom audio."""
        errors: dict[str, str] = {}
        defaults = None
        if self._reconfigure_entry is not None:
            defaults = self._reconfigure_entry.data.get(CONF_VIP_AUDIO)

        if user_input is not None:
            token = user_input[CONF_VIP_TOKEN].strip()
            source = user_input[CONF_VIP_SOURCE].strip()
            entrance = user_input[CONF_VIP_ENTRANCE].strip()
            if not TOKEN_RE.match(token):
                errors[CONF_VIP_TOKEN] = "invalid_token"
            elif not ADDR_RE.match(source):
                errors[CONF_VIP_SOURCE] = "invalid_address"
            elif not ADDR_RE.match(entrance):
                errors[CONF_VIP_ENTRANCE] = "invalid_address"
            else:
                self._data[CONF_VIP_AUDIO] = {
                    CONF_HOST: user_input[CONF_HOST].strip(),
                    CONF_VIP_TOKEN: token,
                    CONF_VIP_SOURCE: source,
                    CONF_VIP_ENTRANCE: entrance,
                }
                return await self._next_step()
            defaults = user_input

        return self.async_show_form(
            step_id="vip_audio",
            data_schema=_vip_audio_schema(defaults),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow reconfiguring an existing entry from the UI."""
        self._reconfigure_entry = self._get_reconfigure_entry()
        self._selected = {
            CONF_ENABLE_HUB: bool(self._reconfigure_entry.data.get(CONF_HUB)),
            CONF_ENABLE_VEDO: bool(self._reconfigure_entry.data.get(CONF_VEDO)),
            CONF_ENABLE_VIP_AUDIO: bool(
                self._reconfigure_entry.data.get(CONF_VIP_AUDIO)
            ),
        }
        self._data = {}
        return await self._next_step()

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Automatically import legacy configuration.yaml entries."""
        data: dict[str, Any] = {}
        if import_data.get(CONF_HUB) is not None:
            hub = dict(import_data[CONF_HUB])
            hub.setdefault(CONF_PORT, DEFAULT_MQTT_PORT)
            hub.setdefault(CONF_MQTT_USER, DEFAULT_MQTT_USER)
            hub.setdefault(CONF_MQTT_PASSWORD, DEFAULT_MQTT_PASSWORD)
            hub.setdefault(CONF_CLIENT, DEFAULT_CLIENT)
            hub.setdefault(CONF_SCAN_INTERVAL, DEFAULT_HUB_SCAN_INTERVAL)
            data[CONF_HUB] = hub
        if import_data.get(CONF_VEDO) is not None:
            vedo = dict(import_data[CONF_VEDO])
            vedo.setdefault(CONF_PORT, DEFAULT_VEDO_PORT)
            vedo.setdefault(CONF_SCAN_INTERVAL, DEFAULT_VEDO_SCAN_INTERVAL)
            vedo.setdefault(CONF_BINARY_SENSORS, False)
            data[CONF_VEDO] = vedo
        if import_data.get(CONF_VIP_AUDIO) is not None:
            data[CONF_VIP_AUDIO] = dict(import_data[CONF_VIP_AUDIO])

        if not data:
            return self.async_abort(reason="empty_import")

        unique_id = self._entry_unique_id(data)
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        _LOGGER.info(
            "Imported Comelit SimpleHome/Vedo configuration from YAML into UI entry '%s'",
            self._entry_title(data),
        )
        return self.async_create_entry(
            title=self._entry_title(data),
            data=data,
        )


class ComelitOptionsFlowHandler(OptionsFlow):
    """Handle Comelit SimpleHome/Vedo options from the UI."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage integration options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        options = self._config_entry.options
        hub_data = self._config_entry.data.get(CONF_HUB) or {}
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=options.get(
                        CONF_SCAN_INTERVAL,
                        hub_data.get(CONF_SCAN_INTERVAL, DEFAULT_HUB_SCAN_INTERVAL),
                    ),
                ): vol.All(int, vol.Range(min=1, max=300)),
                vol.Optional(
                    CONF_ENABLE_DOORBELL,
                    default=options.get(CONF_ENABLE_DOORBELL, True),
                ): bool,
                vol.Optional(
                    CONF_ENABLE_DEHUMIDIFIER,
                    default=options.get(CONF_ENABLE_DEHUMIDIFIER, True),
                ): bool,
                vol.Optional(
                    CONF_ENABLE_CLIMATE_SELECT,
                    default=options.get(CONF_ENABLE_CLIMATE_SELECT, False),
                ): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
