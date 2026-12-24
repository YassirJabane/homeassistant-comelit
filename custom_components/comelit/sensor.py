"""Platform for sensor integration."""

import logging

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,  # <-- Added
    SensorStateClass,
)
from homeassistant.const import (
    UnitOfPower,
    UnitOfTemperature,
)

from .comelit_device import ComelitDevice
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def setup_platform(hass, _config, add_entities, _discovery_info=None):
    hass.data[DOMAIN]["hub"].sensor_add_entities = add_entities
    _LOGGER.info("Comelit Sensor Integration started")


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up Comelit platform from a config entry."""
    hub = hass.data[DOMAIN][entry.entry_id]["hub"]

    def _add(entities):
        hass.loop.call_soon_threadsafe(async_add_entities, entities)

    hub.sensor_add_entities = _add
    _LOGGER.info("Comelit Sensor Integration started")


class ComelitSensor(ComelitDevice, SensorEntity):  # <-- Changed
    def __init__(
        self,
        id,
        description,
        state,
        type,
        icon,
        unit_of_measurement,
        device_class,
        state_class=None,
        device_info=None,
    ):
        ComelitDevice.__init__(self, id, type, description, device_info=device_info)
        self._type = type
        self._icon = icon
        self._state = state
        self._unit_of_measurement = unit_of_measurement
        self._device_class = device_class
        self._state_class = state_class

    @property
    def unit_of_measurement(self):
        """Return the unit of measurement."""
        return self._unit_of_measurement

    @property
    def icon(self):
        return self._icon

    @property
    def device_class(self):
        return self._device_class

    @property
    def state_class(self):
        return self._state_class


class PowerSensor(ComelitSensor):
    def __init__(self, id, description, value, prod, device_info=None):
        """Initialize the sensor."""
        self.prod = prod
        if prod:
            power_type = "power_prod"
            icon = "mdi:solar-power"
        else:
            power_type = "power_cons"
            icon = "mdi:power-plug"
        ComelitSensor.__init__(
            self,
            id,
            description,
            value,
            power_type,
            icon,
            UnitOfPower.WATT,
            SensorDeviceClass.POWER,
            SensorStateClass.MEASUREMENT,
            device_info=device_info,
        )


class TemperatureSensor(ComelitSensor):
    """Representation of a Sensor."""

    def __init__(self, id, description, value, device_info=None):
        """Initialize the sensor."""
        ComelitSensor.__init__(
            self,
            id,
            description,
            value,
            "temperature",
            "mdi:home-thermometer",
            UnitOfTemperature.CELSIUS,
            SensorDeviceClass.TEMPERATURE,
            SensorStateClass.MEASUREMENT,
            device_info=device_info,
        )


class HumiditySensor(ComelitSensor):
    def __init__(self, id, description, value, device_info=None):
        """Initialize the sensor."""
        ComelitSensor.__init__(
            self,
            id,
            description,
            value,
            "humidity",
            "mdi:water-percent",
            "%",
            SensorDeviceClass.HUMIDITY,
            SensorStateClass.MEASUREMENT,
            device_info=device_info,
        )
