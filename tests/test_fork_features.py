"""Tests for enhanced fork features (unique_id parity, climate presets, dehumidifier, doorbell)."""

from unittest.mock import Mock

from homeassistant.components.climate import ClimateEntityFeature, HVACAction, HVACMode
from homeassistant.components.humidifier.const import HumidifierAction
from homeassistant.const import UnitOfTemperature
import pytest

from custom_components.comelit.climate import (
    PRESET_AUTO,
    PRESET_MANUAL,
    ComelitClimate,
)
from custom_components.comelit.event import ComelitDoorbell
from custom_components.comelit.humidifier import ComelitDehumidifier
from custom_components.comelit.light import ComelitLight
from custom_components.comelit.scene import ComelitScenario
from custom_components.comelit.sensor import (
    HumiditySensor,
    PowerSensor,
    TemperatureSensor,
)
from custom_components.comelit.switch import ComelitSwitch


def test_unique_id_formats_preserved():
    hub = Mock()
    assert ComelitLight("DOM#LT#2.1", "Luce Cucina", "off", None, None, hub).unique_id == "comelit_DOM#LT#2.1"
    assert ComelitSwitch("DOM#LD#5.1", "EV Cucina", None, hub).unique_id == "comelit_DOM#LD#5.1"
    assert ComelitScenario("GEN#SC#0", "Apri Porta", hub).unique_id == "comelit_GEN#SC#0"
    assert TemperatureSensor("DOM#CL#20.2", "Cucina", 20.0).unique_id == "comelit_temperature_DOM#CL#20.2"
    assert HumiditySensor("DOM#CL#20.2", "Cucina", 55).unique_id == "comelit_humidity_DOM#CL#20.2"
    assert PowerSensor("DOM#CN#17.1", "TA 1", "100.00", False).unique_id == "comelit_power_cons_DOM#CN#17.1"
    assert ComelitDehumidifier("DOM#CL#18.1", "Corridoio", {}, hub).unique_id == "comelit_dehumidifier_DOM#CL#18.1"
    assert ComelitDoorbell("VIP#APARTMENT", "Campanello", hub).unique_id == "comelit_doorbell_VIP#APARTMENT"


def test_climate_features_and_bitwise_demand():
    state = {
        "control_mode": 1,
        "auto_man": 1,
        "is_enabled": True,
        "is_winter_season": True,
        "status": 5,  # heating bit (1) + dehumidification bit (4)
        "measured_temperature": 19.5,
        "target_temperature": 20.0,
        "measured_humidity": 65.0,
    }
    entity = ComelitClimate("DOM#CL#20.2", "Cucina", state, Mock())
    assert entity.unique_id == "comelit_climate_DOM#CL#20.2"
    assert entity.native_temperature_unit == UnitOfTemperature.CELSIUS
    assert entity.hvac_mode == HVACMode.HEAT
    assert entity.hvac_action == HVACAction.HEATING
    assert entity.preset_mode == PRESET_AUTO
    assert entity.preset_modes == [PRESET_AUTO, PRESET_MANUAL]
    expected_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
        | ClimateEntityFeature.PRESET_MODE
    )
    assert entity.supported_features == expected_features
    attrs = entity.extra_state_attributes
    assert attrs["comelit_season"] == "winter"
    assert attrs["comelit_auto_man"] == 1
    assert attrs["comelit_control_mode"] == 1


def test_climate_invalid_preset_raises():
    state = {
        "control_mode": 2,
        "is_enabled": True,
        "is_winter_season": True,
        "status": 0,
        "measured_temperature": 20.0,
        "target_temperature": 20.0,
    }
    entity = ComelitClimate("DOM#CL#20.2", "Cucina", state, Mock())
    with pytest.raises(ValueError, match="Unsupported Comelit climate preset"):
        entity.set_preset_mode("ECO")


def test_dehumidifier_bitwise_drying_and_validation():
    hub = Mock()
    entity = ComelitDehumidifier(
        "DOM#CL#18.1",
        "Corridoio",
        {"auto_man_umi": 2, "umidita": 66, "soglia_attiva_umi": 50, "status": 5},
        hub,
    )
    assert entity.is_on is True
    assert entity.action == HumidifierAction.DRYING
    with pytest.raises(ValueError, match="umidità"):
        entity.set_humidity(95)
