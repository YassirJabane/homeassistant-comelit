"""Comelit thermostat state, confirmed setpoint handling, and presets."""

import logging
import math
from threading import RLock
import time

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature

from .comelit_device import ComelitDevice
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
SETPOINT_CONFIRM_TIMEOUT = 15.0
PRESET_AUTO = "Auto"
PRESET_MANUAL = "Manuale"
PRESET_TO_MODE = {PRESET_AUTO: 1, PRESET_MANUAL: 2}
MODE_TO_PRESET = {1: PRESET_AUTO, 2: PRESET_MANUAL}


def setup_platform(hass, _config, add_entities, _discovery_info=None):
    """Set up Comelit climate platform from legacy YAML."""
    hass.data[DOMAIN]["hub"].climate_add_entities = add_entities
    _LOGGER.info("Comelit Climate Integration started")


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Comelit climate platform from a config entry."""
    hub = hass.data[DOMAIN][entry.entry_id]["hub"]

    def _add(entities):
        hass.loop.call_soon_threadsafe(async_add_entities, entities)

    hub.climate_add_entities = _add
    _LOGGER.info("Comelit Climate Integration started")


class ComelitClimate(ComelitDevice, ClimateEntity):
    """Representation of a Comelit SimpleHome thermostat."""

    def __init__(self, id, description, state_dict, hub, device_info=None):
        ComelitDevice.__init__(self, id, "climate", description, device_info=device_info)
        self._hub = hub
        self._state = dict(state_dict)
        self._command_lock = RLock()
        self._pending_temperature = None
        self._pending_until = 0.0
        self._reported_target = state_dict["target_temperature"]
        self._setpoint_error = None
        self._latest_received_state = dict(state_dict)

    @staticmethod
    def _mode(state):
        # status describes demand, not whether the thermostat is enabled.
        if not state["is_enabled"]:
            return HVACMode.OFF
        return HVACMode.HEAT if state["is_winter_season"] else HVACMode.COOL

    @property
    def hvac_mode(self):
        return self._mode(self._state)

    @property
    def state(self):
        # ComelitDevice precedes ClimateEntity in the MRO; override its dict state.
        return self.hvac_mode

    @property
    def hvac_modes(self):
        return [HVACMode.HEAT, HVACMode.COOL, HVACMode.OFF]

    @property
    def hvac_action(self):
        if not self._state["is_enabled"]:
            return HVACAction.OFF
        if int(self._state["status"]) & 1:
            return (
                HVACAction.HEATING
                if self._state["is_winter_season"]
                else HVACAction.COOLING
            )
        return HVACAction.IDLE

    @property
    def native_target_temperature(self):
        return self._state["target_temperature"]

    @property
    def target_temperature_step(self):
        return 0.5

    @property
    def precision(self):
        return 0.1

    @property
    def native_temperature_unit(self):
        return UnitOfTemperature.CELSIUS

    @property
    def native_current_temperature(self):
        return self._state["measured_temperature"]

    @property
    def current_humidity(self):
        return self._state.get("measured_humidity")

    @property
    def preset_modes(self):
        return [PRESET_AUTO, PRESET_MANUAL]

    @property
    def preset_mode(self):
        return MODE_TO_PRESET.get(self._state.get("control_mode"))

    @property
    def supported_features(self):
        return (
            ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.TURN_ON
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.PRESET_MODE
        )

    @property
    def extra_state_attributes(self):
        control_mode = self._state.get("control_mode", self._state.get("auto_man"))
        return {
            "comelit_auto_man": control_mode,
            "comelit_control_mode": control_mode,
            "comelit_season": "winter"
            if self._state.get("is_winter_season")
            else "summer",
            "comelit_status": self._state["status"],
            "reported_target_temperature": self._reported_target,
            "setpoint_pending": self._pending_temperature is not None,
            "setpoint_error": self._setpoint_error,
        }

    def set_temperature(self, **kwargs):
        value = kwargs.get(ATTR_TEMPERATURE)
        if value is None:
            return
        temperature = float(value)
        if not math.isfinite(temperature):
            raise ValueError("The target temperature must be finite")
        with self._command_lock:
            self._pending_temperature = temperature
            self._pending_until = time.monotonic() + SETPOINT_CONFIRM_TIMEOUT
            self._setpoint_error = None
            try:
                # Match the official app: explicitly enable a thermostat that
                # is OFF before writing its target. Keep the requested manual
                # mode active; switching OFF again restores the old threshold.
                if not self._state["is_enabled"]:
                    self._hub.climate_set_state(
                        self._id,
                        HVACMode.HEAT
                        if self._state["is_winter_season"]
                        else HVACMode.COOL,
                    )
                    self._wait_for_state(lambda s: s.get("control_mode") == 2)
                elif self._state.get("control_mode") != 2:
                    self._hub.climate_set_control_mode(self._id, 2)
                    self._wait_for_state(lambda s: s.get("control_mode") == 2)
                self._hub.climate_set_temperature(self._id, temperature)
                self._wait_for_state(
                    lambda s: math.isclose(
                        float(s["target_temperature"]), temperature, abs_tol=0.051
                    )
                )
            except Exception as error:
                self._pending_temperature = None
                self._setpoint_error = str(error)
                self._state = dict(self._latest_received_state)
                self._reported_target = self._state["target_temperature"]
                if self.hass is not None:
                    self.schedule_update_ha_state()
                raise
            self._state = dict(self._latest_received_state)
            self._reported_target = self._state["target_temperature"]
            self._pending_temperature = None
            if self.hass is not None:
                self.schedule_update_ha_state()

    def _wait_for_state(self, predicate):
        deadline = time.monotonic() + SETPOINT_CONFIRM_TIMEOUT
        while time.monotonic() < deadline:
            self._hub.climate_request_state(self._id)
            time.sleep(0.75)
            if predicate(self._latest_received_state):
                return
        raise RuntimeError("Comelit did not confirm the requested thermostat state")

    def set_hvac_mode(self, hvac_mode):
        if hvac_mode not in self.hvac_modes:
            raise ValueError("Unsupported HVAC mode")
        with self._command_lock:
            self._hub.climate_set_state(self._id, hvac_mode)

    def turn_on(self):
        self.set_hvac_mode(
            HVACMode.HEAT if self._state["is_winter_season"] else HVACMode.COOL
        )

    def turn_off(self):
        self.set_hvac_mode(HVACMode.OFF)

    def set_preset_mode(self, preset_mode):
        if preset_mode not in PRESET_TO_MODE:
            raise ValueError(f"Unsupported Comelit climate preset: {preset_mode}")
        target_mode = PRESET_TO_MODE[preset_mode]
        with self._command_lock:
            if not self._state["is_enabled"]:
                self._hub.climate_set_state(
                    self._id,
                    HVACMode.HEAT if self._state["is_winter_season"] else HVACMode.COOL,
                )
                self._wait_for_state(lambda s: s.get("is_enabled"))
            self._hub.climate_set_control_mode(self._id, target_mode)
            self._wait_for_state(lambda s: s.get("control_mode") == target_mode)
            self._state = dict(self._latest_received_state)
            if self.hass is not None:
                self.schedule_update_ha_state()

    def update_state(self, state):
        self._latest_received_state = dict(state)
        if not self._command_lock.acquire(blocking=False):
            return
        try:
            incoming = dict(state)
            self._reported_target = incoming["target_temperature"]
            pending = self._pending_temperature
            if pending is not None:
                confirmed = math.isclose(
                    float(self._reported_target), pending, abs_tol=0.051
                )
                if confirmed:
                    self._pending_temperature = None
                    self._setpoint_error = None
                elif time.monotonic() < self._pending_until:
                    # A snapshot already in flight can still contain the old setpoint.
                    incoming["target_temperature"] = pending
                else:
                    self._pending_temperature = None
                    self._setpoint_error = "Hub did not confirm the requested setpoint"
                    _LOGGER.warning(
                        "Comelit %s did not confirm %.1f C; hub reports %.1f C",
                        self._id,
                        pending,
                        self._reported_target,
                    )
            self._state = incoming
            # Confirmation/error attributes also need publishing when the target is equal.
            if self.hass is not None:
                self.schedule_update_ha_state()
        finally:
            self._command_lock.release()
