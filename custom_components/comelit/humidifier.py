"""Independent humidity control for Comelit thermostat/dehumidifier devices."""

import math
from threading import RLock

from homeassistant.components.humidifier import HumidifierEntity
from homeassistant.components.humidifier.const import (
    HumidifierAction,
    HumidifierDeviceClass,
    HumidifierEntityFeature,
)

from .comelit_device import ComelitDevice
from .const import DOMAIN


def setup_platform(hass, _config, add_entities, _discovery_info=None):
    """Set up Comelit dehumidifier platform from legacy YAML."""
    hass.data[DOMAIN]["hub"].humidifier_add_entities = add_entities


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Comelit dehumidifier platform from a config entry."""
    hub = hass.data[DOMAIN][entry.entry_id]["hub"]

    def _add(entities):
        hass.loop.call_soon_threadsafe(async_add_entities, entities)

    hub.humidifier_add_entities = _add


class ComelitDehumidifier(ComelitDevice, HumidifierEntity):
    """Representation of an independent Comelit dehumidifier channel."""

    _attr_device_class = HumidifierDeviceClass.DEHUMIDIFIER
    _attr_min_humidity = 20
    _attr_max_humidity = 80
    _attr_target_humidity_step = 1
    _attr_supported_features = HumidifierEntityFeature(0)

    def __init__(self, object_id, description, data, hub, device_info=None):
        ComelitDevice.__init__(
            self, object_id, "dehumidifier", description, device_info=device_info
        )
        self._state = dict(data)
        self._hub = hub
        self._command_lock = RLock()

    @property
    def available(self):
        return self._hub.client.is_connected()

    @property
    def is_on(self):
        return int(self._state.get("auto_man_umi", 6)) in (1, 2, 3, 4)

    @property
    def state(self):
        return "on" if self.is_on else "off"

    @property
    def current_humidity(self):
        value = self._state.get("umidita")
        return float(value) if value is not None else None

    @property
    def target_humidity(self):
        value = self._state.get("soglia_attiva_umi")
        return float(value) if value is not None else None

    @property
    def action(self):
        if not self.is_on:
            return HumidifierAction.OFF
        # Heating/cooling demand (bit 0) is not dehumidification demand (bit 2).
        return (
            HumidifierAction.DRYING
            if int(self._state.get("status", 0)) & 4
            else HumidifierAction.IDLE
        )

    @property
    def extra_state_attributes(self):
        return {
            "comelit_humidity_mode": self._state.get("auto_man_umi"),
            "comelit_object_id": self._id,
        }

    def _command(self, action, value):
        self._hub.publish(
            {
                "req_type": 1,
                "req_sub_type": 3,
                "obj_id": self._id,
                "act_type": action,
                "act_params": [value],
            }
        )

    def _refresh(self):
        self._hub.publish(
            {
                "req_type": 0,
                "req_sub_type": -1,
                "obj_id": self._id,
                "detail_level": 2,
            }
        )

    def turn_on(self, **kwargs):
        with self._command_lock:
            self._command(23, 2)  # humidity manual mode, independent of heating
            self._command(0, 3)  # ON_HUMI
            self._refresh()

    def turn_off(self, **kwargs):
        with self._command_lock:
            self._command(0, 2)  # OFF_HUMI; never send OFF_THERMO
            self._refresh()

    def set_humidity(self, humidity):
        value = float(humidity)
        if not math.isfinite(value) or not 20 <= value <= 80:
            raise ValueError("La soglia di umidità deve essere fra 20 e 80%")
        with self._command_lock:
            if self.is_on and int(self._state.get("auto_man_umi", 6)) != 2:
                self._command(23, 2)
            self._command(19, round(value))
            self._refresh()
