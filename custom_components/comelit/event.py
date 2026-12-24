"""Native Comelit Hub ViP doorbell events."""

import time

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import callback

from .const import DOMAIN


def setup_platform(hass, _config, add_entities, _discovery_info=None):
    """Set up Comelit doorbell event platform from legacy YAML."""
    hub = hass.data[DOMAIN]["hub"]
    hub.event_add_entities = add_entities
    # The Hub's level-1 hierarchy omits the apartment ViP object.
    # This standard object ID was also verified against the installed Hub.
    hub.update_vip("VIP#APARTMENT", "Campanello")


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Comelit doorbell event platform from a config entry."""
    hub = hass.data[DOMAIN][entry.entry_id]["hub"]

    def _add(entities):
        hass.loop.call_soon_threadsafe(async_add_entities, entities)

    hub.event_add_entities = _add
    hub.update_vip("VIP#APARTMENT", "Campanello")


class ComelitDoorbell(EventEntity):
    """Doorbell event entity fed by Comelit Hub ViP MQTT notifications."""

    _attr_has_entity_name = False
    _attr_should_poll = False
    _attr_device_class = EventDeviceClass.DOORBELL
    _attr_event_types = ["ring"]

    def __init__(self, object_id, description, hub, device_info=None):
        self._attr_unique_id = f"comelit_doorbell_{object_id}"
        self._attr_name = "Comelit Campanello"
        self._object_id = object_id
        self._hub = hub
        self._armed_after = time.monotonic() + 3
        self._last_ring = -float("inf")
        if device_info is not None:
            self._attr_device_info = device_info

    @property
    def available(self):
        return self._hub.client.is_connected()

    @property
    def extra_state_attributes(self):
        return {
            "comelit_object_id": self._object_id,
            "source": "Comelit Hub MQTT ViP",
        }

    def notification_received(self):
        """Called by the MQTT worker; entity writes belong on the HA loop."""
        if self.hass is not None:
            self.hass.loop.call_soon_threadsafe(self._async_ring)

    @callback
    def _async_ring(self):
        now = time.monotonic()
        if now < self._armed_after or now - self._last_ring < 2:
            return
        self._last_ring = now
        self._trigger_event("ring")
        self.async_write_ha_state()

    def reconnected(self):
        # Subscription snapshots must never look like a visitor.
        self._armed_after = time.monotonic() + 3
