"""Platform for sensor integration."""

import logging

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
)

from .comelit_device import ComelitDevice
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def setup_platform(hass, _config, add_entities, _discovery_info=None):
    hass.data[DOMAIN]["vedo"].alarm_add_entities = add_entities
    _LOGGER.info("Comelit Vedo Alarm Integration started")


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Comelit Vedo alarm control panel from a config entry."""
    vedo = hass.data[DOMAIN][entry.entry_id].get("vedo")
    if vedo is not None:
        def _add(entities):
            hass.loop.call_soon_threadsafe(async_add_entities, entities)

        vedo.alarm_add_entities = _add
        _LOGGER.info("Comelit Vedo Alarm Integration started")


class VedoAlarm(ComelitDevice, AlarmControlPanelEntity):
    def __init__(self, id, description, state, vedo, device_info=None):
        ComelitDevice.__init__(self, id, "vedo", description, device_info=device_info)
        self._vedo = vedo
        self._state = state

    def alarm_disarm(self, code=None):
        self._vedo.disarm(self._id)

    def alarm_arm_home(self, code=None):
        raise NotImplementedError()
        # self._vedo.arm(self._id)

    def alarm_arm_away(self, code=None):
        self._vedo.arm(self._id)

    def alarm_arm_night(self, code=None):
        self._vedo.arm_night(self._id)

    @property
    def code_arm_required(self):
        return False

    @property
    def supported_features(self):
        return (
            AlarmControlPanelEntityFeature.ARM_AWAY
            | AlarmControlPanelEntityFeature.ARM_NIGHT
        )
