"""Platform for sensor integration."""

import logging

from homeassistant.components.scene import Scene

from .comelit_device import ComelitDevice
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def setup_platform(hass, _config, add_entities, _discovery_info=None):
    hass.data[DOMAIN]["hub"].scene_add_entities = add_entities
    _LOGGER.info("Comelit Scenario Integration started")


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Comelit platform from a config entry."""
    hub = hass.data[DOMAIN][entry.entry_id]["hub"]

    def _add(entities):
        hass.loop.call_soon_threadsafe(async_add_entities, entities)

    hub.scene_add_entities = _add
    _LOGGER.info("Comelit Scenario Integration started")


class ComelitScenario(ComelitDevice, Scene):
    def __init__(self, id, description, scenario_hub, device_info=None):
        self._scenario = scenario_hub
        ComelitDevice.__init__(self, id, None, description, device_info=device_info)

    def activate(self):
        self._scenario.activate(self._id)
