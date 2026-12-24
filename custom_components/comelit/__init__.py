"""Comelit SimpleHome/Vedo integration."""

import logging

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.const import (
    CONF_BINARY_SENSORS,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    EVENT_HOMEASSISTANT_STOP,
)
from homeassistant.core import HomeAssistant
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
import voluptuous as vol

from .const import (
    CONF_CLIENT,
    CONF_ENABLE_CLIMATE_SELECT,
    CONF_ENABLE_DEHUMIDIFIER,
    CONF_ENABLE_DOORBELL,
    CONF_HUB,
    CONF_MQTT_PASSWORD,
    CONF_MQTT_USER,
    CONF_SERIAL,
    CONF_VEDO,
    CONF_VIP_AUDIO,
    DEFAULT_CLIENT,
    DEFAULT_HUB_SCAN_INTERVAL,
    DEFAULT_MQTT_PASSWORD,
    DEFAULT_MQTT_PORT,
    DEFAULT_MQTT_USER,
    DEFAULT_VEDO_PORT,
    DEFAULT_VEDO_SCAN_INTERVAL,
    DOMAIN,
)
from .hub import ComelitHub
from .vedo import ComelitVedo

_LOGGER = logging.getLogger(__name__)

HUB_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Optional(CONF_PORT, default=DEFAULT_MQTT_PORT): cv.port,
        vol.Optional(CONF_MQTT_USER, default=DEFAULT_MQTT_USER): cv.string,
        vol.Optional(CONF_MQTT_PASSWORD, default=DEFAULT_MQTT_PASSWORD): cv.string,
        vol.Required(CONF_SERIAL): cv.string,
        vol.Required(CONF_USERNAME): cv.string,
        vol.Required(CONF_PASSWORD): cv.string,
        vol.Optional(CONF_CLIENT, default=DEFAULT_CLIENT): cv.string,
        vol.Optional(
            CONF_SCAN_INTERVAL, default=DEFAULT_HUB_SCAN_INTERVAL
        ): cv.positive_int,
    }
)

VEDO_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Optional(CONF_PORT, default=DEFAULT_VEDO_PORT): cv.port,
        vol.Required(CONF_PASSWORD): cv.string,
        vol.Optional(
            CONF_SCAN_INTERVAL, default=DEFAULT_VEDO_SCAN_INTERVAL
        ): cv.positive_int,
        vol.Optional(CONF_BINARY_SENSORS, default=False): cv.boolean,
    }
)

BASE_HUB_PLATFORMS = ["sensor", "light", "cover", "scene", "switch", "climate"]
VEDO_PLATFORMS = ["binary_sensor", "alarm_control_panel"]


def _entry_platforms(entry: ConfigEntry) -> list[str]:
    """Return the list of platforms to forward for a config entry."""
    platforms: list[str] = []
    if entry.data.get(CONF_HUB):
        platforms.extend(BASE_HUB_PLATFORMS)
        if entry.options.get(CONF_ENABLE_DOORBELL, True):
            platforms.append("event")
        if entry.options.get(CONF_ENABLE_DEHUMIDIFIER, True):
            platforms.append("humidifier")
        if entry.options.get(CONF_ENABLE_CLIMATE_SELECT, False):
            platforms.append("select")
    if entry.data.get(CONF_VEDO):
        platforms.extend(VEDO_PLATFORMS)
    return platforms


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Import legacy YAML configuration into a UI config entry."""
    hass.data.setdefault(DOMAIN, {})
    conf = config.get(DOMAIN)
    if conf is not None:
        hass.data[DOMAIN]["conf"] = conf
        _LOGGER.warning(
            "Comelit YAML configuration detected; importing automatically into a "
            "UI Config Entry (preserving all existing unique_ids). You can remove "
            "the 'comelit:' block from configuration.yaml after verifying."
        )
        hass.async_create_task(
            hass.config_entries.flow.async_init(
                DOMAIN, context={"source": SOURCE_IMPORT}, data=conf
            )
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Comelit SimpleHome/Vedo from a UI config entry."""
    hass.data.setdefault(DOMAIN, {})
    entry_data: dict = {"platforms": _entry_platforms(entry)}
    hass.data[DOMAIN][entry.entry_id] = entry_data

    hub_conf = entry.data.get(CONF_HUB)
    hub = None
    if hub_conf is not None:
        schema = HUB_SCHEMA(hub_conf)
        scan_interval = entry.options.get(
            CONF_SCAN_INTERVAL, schema[CONF_SCAN_INTERVAL]
        )
        hub_serial = schema[CONF_SERIAL]
        hub = ComelitHub(
            schema[CONF_CLIENT],
            hub_serial,
            schema[CONF_HOST],
            schema[CONF_PORT],
            schema[CONF_MQTT_USER],
            schema[CONF_MQTT_PASSWORD],
            schema[CONF_USERNAME],
            schema[CONF_PASSWORD],
            scan_interval,
        )
        hub.hass = hass
        # Keep individual Hub entities detached from a shared Hub device so HA
        # and Matter bridges never prepend "Comelit Hub (<serial>) " to names.
        hub.device_info = None
        ent_reg = er.async_get(hass)
        dev_reg = dr.async_get(hass)
        old_hub_device = dev_reg.async_get_device(identifiers={(DOMAIN, hub_serial)})
        if old_hub_device is not None:
            for reg_entity in er.async_entries_for_device(
                ent_reg, old_hub_device.id, include_disabled_entities=True
            ):
                ent_reg.async_update_entity(reg_entity.entity_id, device_id=None)
            dev_reg.async_remove_device(old_hub_device.id)
        entry_data["hub"] = hub
        hass.data[DOMAIN]["hub"] = hub

    vedo_conf = entry.data.get(CONF_VEDO)
    vedo = None
    if vedo_conf is not None:
        schema = VEDO_SCHEMA(vedo_conf)
        vedo_host = schema[CONF_HOST]
        vedo = ComelitVedo(
            vedo_host,
            schema[CONF_PORT],
            schema[CONF_PASSWORD],
            schema[CONF_SCAN_INTERVAL],
            schema[CONF_BINARY_SENSORS],
        )
        vedo.device_info = DeviceInfo(
            identifiers={(DOMAIN, f"vedo_{vedo_host}")},
            name=f"Comelit Vedo ({vedo_host})",
            manufacturer="Comelit",
            model="Vedo",
        )
        entry_data["vedo"] = vedo
        hass.data[DOMAIN]["vedo"] = vedo

    platforms = entry_data["platforms"]
    if platforms:
        await hass.config_entries.async_forward_entry_setups(entry, platforms)

    if hub is not None:

        async def async_stop_hub(_event):
            """Finish background work before Home Assistant closes its loop."""
            await hass.async_add_executor_job(hub.stop)

        entry.async_on_unload(
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, async_stop_hub)
        )
        hub.start()
        _LOGGER.info("Comelit SimpleHome integration started")

    if vedo is not None:
        vedo.start()
        _LOGGER.info("Comelit Vedo integration started")

    vip_audio_conf = entry.data.get(CONF_VIP_AUDIO)
    if vip_audio_conf is not None:
        from .vip_audio import async_setup_audio

        stop_audio = await async_setup_audio(hass, vip_audio_conf)
        entry_data["stop_vip_audio"] = stop_audio

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Comelit config entry cleanly."""
    entry_data = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    platforms = entry_data.get("platforms", [])
    unload_ok = (
        await hass.config_entries.async_unload_platforms(entry, platforms)
        if platforms
        else True
    )
    hub = entry_data.get("hub")
    if hub is not None:
        await hass.async_add_executor_job(hub.stop)
        if hass.data.get(DOMAIN, {}).get("hub") is hub:
            hass.data[DOMAIN].pop("hub", None)
    vedo = entry_data.get("vedo")
    if vedo is not None:
        if hasattr(vedo, "vedo_updater"):
            vedo.vedo_updater._active = False
        if hass.data.get(DOMAIN, {}).get("vedo") is vedo:
            hass.data[DOMAIN].pop("vedo", None)
    stop_audio = entry_data.get("stop_vip_audio")
    if stop_audio is not None:
        stop_audio()
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
