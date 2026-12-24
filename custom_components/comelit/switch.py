"""Platform for sensor integration."""

import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON

from .comelit_device import ComelitDevice
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def setup_platform(hass, _config, add_entities, _discovery_info=None):
    hass.data[DOMAIN]["hub"].switch_add_entities = add_entities
    _LOGGER.info("Comelit Switch Integration started")


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Comelit platform from a config entry."""
    hub = hass.data[DOMAIN][entry.entry_id]["hub"]

    def _add(entities):
        hass.loop.call_soon_threadsafe(async_add_entities, entities)

    hub.switch_add_entities = _add
    _LOGGER.info("Comelit Switch Integration started")


class ComelitSwitch(ComelitDevice, SwitchEntity):
    def __init__(self, id, description, icon, switch_hub, device_info=None):
        self._switch = switch_hub
        self._icon = icon
        ComelitDevice.__init__(self, id, None, description, device_info=device_info)

    @property
    def is_on(self):
        return self._state == STATE_ON

    @property
    def icon(self):
        return self._icon

    def turn_on(self, **kwargs):
        self._switch.switch_on(self._id)

    def turn_off(self, **kwargs):
        self._switch.switch_off(self._id)


class ComelitOther(ComelitSwitch):
    def __init__(self, id, description, switch_hub):
        ComelitSwitch.__init__(self, id, description, None, switch_hub)
