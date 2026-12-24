"""Platform for sensor integration."""

import logging

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import STATE_ON

from .comelit_device import ComelitDevice
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def setup_platform(hass, _config, add_entities, _discovery_info=None):
    if "vedo" in hass.data[DOMAIN] and hass.data[DOMAIN]["vedo"] is not None:
        hass.data[DOMAIN]["vedo"].binary_sensor_add_entities = add_entities
        _LOGGER.info("Comelit Vedo Binary Sensor Integration started")


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Comelit Vedo binary sensors from a config entry."""
    vedo = hass.data[DOMAIN][entry.entry_id].get("vedo")
    if vedo is not None:
        def _add(entities):
            hass.loop.call_soon_threadsafe(async_add_entities, entities)

        vedo.binary_sensor_add_entities = _add
        _LOGGER.info("Comelit Vedo Binary Sensor Integration started")


class VedoSensor(ComelitDevice, BinarySensorEntity):
    def __init__(self, id, description, state, device_info=None):
        ComelitDevice.__init__(self, id, "vedo", description, device_info=device_info)
        self._state = state

    @property
    def is_on(self):
        return self._state == STATE_ON

    @property
    def device_class(self):
        return BinarySensorDeviceClass.MOTION
