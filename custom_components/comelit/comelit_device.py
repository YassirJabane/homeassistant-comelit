"""Base entity class for Comelit SimpleHome/Vedo devices."""

from homeassistant.helpers.entity import Entity

from .const import DOMAIN


class ComelitDevice(Entity):
    """Base entity keeping legacy unique_id/name format while supporting device_info."""

    _attr_has_entity_name = False

    def __init__(self, id, device_type, name, device_info=None):
        """Initialize the Comelit device."""
        self._is_available = True
        self._device_type = device_type
        self._id = id
        self._state = None
        if device_type is None:
            self._name = self.entity_name = "{0}_{1}".format(
                DOMAIN, name.lower().replace(" ", "-")
            )
            self._unique_id = f"{DOMAIN}_{id}"
        else:
            self._name = self.entity_name = "{0}_{1}_{2}".format(
                DOMAIN, device_type, name.lower().replace(" ", "-")
            )
            self._unique_id = f"{DOMAIN}_{device_type}_{id}"
        if device_info is not None:
            self._attr_device_info = device_info

    @property
    def name(self):
        """Return the name of the device."""
        return self._name

    @property
    def unique_id(self):
        """Return a unique ID."""
        return self._unique_id

    @property
    def available(self):
        """Return True if entity is available."""
        return self._is_available

    def update_state(self, state):
        old = self._state
        self._state = state
        if old != state and self.hass is not None:
            self.schedule_update_ha_state()

    @property
    def state(self):
        return self._state

    @property
    def should_poll(self):
        return False
