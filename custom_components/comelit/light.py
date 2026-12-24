"""Platform for light integration."""

import logging

# Import the device class from the component that you want to support
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.const import STATE_OFF, STATE_ON

from .comelit_device import ComelitDevice
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def setup_platform(hass, _config, add_entities, _discovery_info=None):
    hass.data[DOMAIN]["hub"].light_add_entities = add_entities
    _LOGGER.info("Comelit Light Integration started")


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Comelit platform from a config entry."""
    hub = hass.data[DOMAIN][entry.entry_id]["hub"]

    def _add(entities):
        hass.loop.call_soon_threadsafe(async_add_entities, entities)

    hub.light_add_entities = _add
    _LOGGER.info("Comelit Light Integration started")


class ComelitLight(ComelitDevice, LightEntity):
    def __init__(self, id, description, state, brightness, rgb, light_hub, device_info=None):
        ComelitDevice.__init__(self, id, None, description, device_info=device_info)
        self._light = light_hub
        self._state = state
        self._brightness = brightness
        self._rgb = rgb

    @property
    def is_on(self):
        """Return true if light is on."""
        return self._state == STATE_ON

    @property
    def supported_color_modes(self):
        if self._rgb is not None:
            return {ColorMode.RGB}
        return (
            {ColorMode.BRIGHTNESS}
            if self._brightness is not None
            else {ColorMode.ONOFF}
        )

    @property
    def color_mode(self):
        if self._rgb is not None:
            return ColorMode.RGB
        return ColorMode.BRIGHTNESS if self._brightness is not None else ColorMode.ONOFF

    @property
    def brightness(self):
        return self._brightness

    @property
    def rgb_color(self):
        return self._rgb

    def sync_with_hub(self, state, brightness, rgb):
        """Update the light from a hub status poll (hub is the source of truth)."""
        changed = (
            self._state != state or self._brightness != brightness or self._rgb != rgb
        )
        self._brightness = brightness
        self._rgb = rgb
        self._state = state
        if changed:
            if self.hass is not None:
                self.schedule_update_ha_state()

    def turn_on(self, **kwargs):
        if ATTR_BRIGHTNESS in kwargs:
            self._brightness = kwargs[ATTR_BRIGHTNESS]
        if ATTR_RGB_COLOR in kwargs:
            self._rgb = kwargs[ATTR_RGB_COLOR]
        self._light.light_on(self._id, self._brightness, self._rgb)
        self._state = (
            STATE_ON  # Immediately update the state, don't wait for the next update
        )
        if self.hass is not None:
            self.schedule_update_ha_state()

    def turn_off(self, **kwargs):
        self._light.light_off(self._id)
        self._state = (
            STATE_OFF  # Immediately update the state, don't wait for the next update
        )
        if self.hass is not None:
            self.schedule_update_ha_state()
