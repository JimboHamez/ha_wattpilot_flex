"""Tests for what the platform entities do with charger values.

Entities are built straight from their YAML definition (no Home Assistant
platform setup) so each platform's write path, state coercion and failure
handling can be driven directly.
"""

from __future__ import annotations

import logging
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

pytest.importorskip("wattpilot_api", reason="integration import unavailable")
from homeassistant.components.update import UpdateEntity
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.wattpilot_flex import button as button_mod
from custom_components.wattpilot_flex.binary_sensor import ChargerBinarySensor
from custom_components.wattpilot_flex.button import ChargerButton
from custom_components.wattpilot_flex.number import ChargerNumber
from custom_components.wattpilot_flex.select import ChargerSelect
from custom_components.wattpilot_flex.sensor import ChargerSensor
from custom_components.wattpilot_flex.switch import ChargerSwitch
from custom_components.wattpilot_flex.update import ChargerUpdate

COMPONENT_DIR = os.path.dirname(button_mod.__file__)


def _catalog(platform: str) -> dict:
    """Return the platform's catalog definitions keyed by uid (or id)."""
    with open(os.path.join(COMPONENT_DIR, f"{platform}.yaml"), encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    return {item.get("uid", item["id"]): item for item in cfg[platform]}


def _build(entity_class, platform: str, key: str, charger, **overrides):
    """Build one entity from its catalog definition."""
    hass = MagicMock()
    entry = MagicMock()
    entry.entry_id = "e1"
    entry.data = {"friendly_name": "WB"}
    cfg = dict(_catalog(platform)[key])
    cfg.setdefault("source", "property")
    cfg.update(overrides)
    return entity_class(hass, entry, cfg, charger)


# --- button -------------------------------------------------------------------


async def test_button_press_writes_its_configured_value(make_charger):
    """Pressing a button writes the value from its definition."""
    charger = make_charger(props={"frc": 0, "typ": "m", "var": 11})
    entity = _build(ChargerButton, "button", "frc1", charger)

    await entity.async_press()

    assert charger.sent[-1] == ("frc", 1)


async def test_button_press_raises_when_the_charger_rejects_it(make_charger):
    """A write the charger did not take reaches the caller (action-exceptions)."""
    charger = make_charger(props={"frc": 0, "typ": "m", "var": 11})
    entity = _build(ChargerButton, "button", "frc1", charger)

    with (
        patch("custom_components.wattpilot_flex.entities.async_SetChargerProp", new=AsyncMock(return_value=False)),
        pytest.raises(HomeAssistantError) as err,
    ):
        await entity.async_press()
    assert err.value.translation_key == "entity_write_failed"


async def test_button_press_wraps_an_unexpected_failure(make_charger, caplog):
    """An unexpected error is logged with its traceback and raised as a HomeAssistantError."""
    charger = make_charger(props={"frc": 0, "typ": "m", "var": 11})
    entity = _build(ChargerButton, "button", "frc1", charger)

    with (
        caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.entities"),
        patch("custom_components.wattpilot_flex.entities.async_SetChargerProp", side_effect=RuntimeError("boom")),
        pytest.raises(HomeAssistantError) as err,
    ):
        await entity.async_press()
    assert err.value.translation_key == "entity_action_failed"
    assert any("async_press failed" in r.getMessage() for r in caplog.records)


async def test_button_without_a_set_value_is_reported(make_charger, caplog):
    """A definition missing 'set_value' is reported at construction."""
    charger = make_charger(props={"frc": 0, "typ": "m", "var": 11})

    with caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.button"):
        _build(ChargerButton, "button", "frc1", charger, set_value=None)

    assert any("'set_value' missing" in r.getMessage() for r in caplog.records)


async def test_button_does_not_poll(make_charger):
    """Buttons hold no state, so polling is a no-op."""
    charger = make_charger(props={"frc": 0, "typ": "m", "var": 11})
    entity = _build(ChargerButton, "button", "frc1", charger)

    assert await entity.async_local_poll() is None


# --- binary sensor ------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(True, STATE_ON), ("true", STATE_ON), (1, STATE_ON), (False, STATE_OFF), ("false", STATE_OFF), (0, STATE_OFF)],
)
async def test_binary_sensor_maps_charger_values_to_states(make_charger, raw, expected):
    """Truthy and falsy charger values become on/off states."""
    charger = make_charger(props={"alw": False, "typ": "m", "var": 11})
    entity = _build(ChargerBinarySensor, "binary_sensor", "alw", charger)

    assert await entity._async_update_validate_platform_state(raw) == expected


async def test_binary_sensor_reports_an_unmappable_value(make_charger, caplog):
    """A value that is neither true nor false becomes unknown, with a warning."""
    charger = make_charger(props={"alw": False, "typ": "m", "var": 11})
    entity = _build(ChargerBinarySensor, "binary_sensor", "alw", charger)

    with caplog.at_level(logging.WARNING, logger="custom_components.wattpilot_flex.binary_sensor"):
        assert await entity._async_update_validate_platform_state("maybe") == STATE_UNKNOWN

    assert any("not valid for binary sensor platform" in r.getMessage() for r in caplog.records)


async def test_binary_sensor_passes_through_unknown(make_charger):
    """An unknown state stays unknown instead of being coerced."""
    charger = make_charger(props={"alw": False, "typ": "m", "var": 11})
    entity = _build(ChargerBinarySensor, "binary_sensor", "alw", charger)

    assert await entity._async_update_validate_platform_state(STATE_UNKNOWN) == STATE_UNKNOWN


async def test_binary_sensor_validation_failure_is_logged(make_charger, caplog):
    """An unexpected error while validating is logged with a traceback, and the value is dropped."""
    charger = make_charger(props={"alw": False, "typ": "m", "var": 11})
    entity = _build(ChargerBinarySensor, "binary_sensor", "alw", charger)

    class _Unprintable:
        def __str__(self) -> str:
            raise RuntimeError("boom")

    with caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.binary_sensor"):
        assert await entity._async_update_validate_platform_state(_Unprintable()) is None

    [record] = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert "_async_update_validate_platform_state failed: boom" in record.getMessage()
    assert record.exc_info is not None


async def test_binary_sensor_is_on_follows_the_state(make_charger):
    """is_on mirrors the validated state, and the state follows is_on."""
    charger = make_charger(props={"alw": False, "typ": "m", "var": 11})
    entity = _build(ChargerBinarySensor, "binary_sensor", "alw", charger)

    assert entity.is_on is None
    assert entity.state is None
    entity._binary_state = STATE_ON
    assert entity.is_on is True
    assert entity.state == STATE_ON
    entity._binary_state = STATE_OFF
    assert entity.is_on is False
    assert entity.state == STATE_OFF


async def test_binary_sensor_stops_polling_once_it_has_a_real_value(make_charger):
    """A reported True or False is never the default state, so the entity then waits for pushes.

    Polling rewrites the cached value, which would move last_reported forward
    without a new report from the charger (issue #51).
    """
    charger = make_charger(props={"alw": False, "typ": "m", "var": 11})
    entity = _build(ChargerBinarySensor, "binary_sensor", "alw", charger)
    entity.async_write_ha_state = MagicMock()

    assert entity.should_poll is True
    await entity.async_local_poll()
    assert entity.is_on is False
    assert entity.should_poll is False

    await entity.async_local_push(True)
    assert entity.is_on is True
    assert entity.should_poll is False


# --- switch -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(True, STATE_ON), ("true", STATE_ON), (1, STATE_ON), (False, STATE_OFF), ("false", STATE_OFF), (0, STATE_OFF)],
)
async def test_switch_maps_charger_values_to_states(make_charger, raw, expected):
    """Truthy and falsy charger values become on/off states."""
    charger = make_charger(props={"fup": False, "typ": "m", "var": 11})
    entity = _build(ChargerSwitch, "switch", "fup", charger)

    assert await entity._async_update_validate_platform_state(raw) == expected


async def test_switch_reports_an_unmappable_value(make_charger, caplog):
    """A value that is neither true nor false becomes unknown, with a warning."""
    charger = make_charger(props={"fup": False, "typ": "m", "var": 11})
    entity = _build(ChargerSwitch, "switch", "fup", charger)

    with caplog.at_level(logging.WARNING, logger="custom_components.wattpilot_flex.switch"):
        assert await entity._async_update_validate_platform_state("maybe") == STATE_UNKNOWN

    assert any("not valid for switch platform" in r.getMessage() for r in caplog.records)


async def test_switch_passes_through_unknown(make_charger):
    """An unknown state stays unknown instead of being coerced."""
    charger = make_charger(props={"fup": False, "typ": "m", "var": 11})
    entity = _build(ChargerSwitch, "switch", "fup", charger)

    assert await entity._async_update_validate_platform_state(STATE_UNKNOWN) == STATE_UNKNOWN


async def test_inverted_switch_flips_both_states(make_charger):
    """An inverted switch reports the opposite of the charger value."""
    charger = make_charger(props={"fup": False, "typ": "m", "var": 11})
    entity = _build(ChargerSwitch, "switch", "fup", charger, invert=True)

    assert await entity._async_update_validate_platform_state(True) == STATE_OFF
    assert await entity._async_update_validate_platform_state(False) == STATE_ON


async def test_switch_turn_on_and_off_write_booleans(make_charger):
    """Turning a switch on and off writes true and false."""
    charger = make_charger(props={"fup": False, "typ": "m", "var": 11})
    entity = _build(ChargerSwitch, "switch", "fup", charger)

    await entity.async_turn_on()
    assert charger.sent[-1] == ("fup", True)
    await entity.async_turn_off()
    assert charger.sent[-1] == ("fup", False)


async def test_inverted_switch_writes_inverted_booleans(make_charger):
    """An inverted switch writes the opposite value to the charger."""
    charger = make_charger(props={"fup": False, "typ": "m", "var": 11})
    entity = _build(ChargerSwitch, "switch", "fup", charger, invert=True)

    await entity.async_turn_on()
    assert charger.sent[-1] == ("fup", False)
    await entity.async_turn_off()
    assert charger.sent[-1] == ("fup", True)


async def test_switch_is_on_follows_the_state(make_charger):
    """is_on mirrors the validated switch state, and the state follows is_on."""
    charger = make_charger(props={"fup": False, "typ": "m", "var": 11})
    entity = _build(ChargerSwitch, "switch", "fup", charger)

    assert entity.is_on is None
    assert entity.state is None
    entity._switch_state = STATE_ON
    assert entity.is_on is True
    assert entity.state == STATE_ON
    entity._switch_state = STATE_OFF
    assert entity.is_on is False
    assert entity.state == STATE_OFF


@pytest.mark.parametrize("method", ["async_turn_on", "async_turn_off"])
async def test_switch_write_failure_is_raised(make_charger, caplog, method):
    """A failing write reaches the caller: rejected as entity_write_failed, unexpected as entity_action_failed."""
    charger = make_charger(props={"fup": False, "typ": "m", "var": 11})
    entity = _build(ChargerSwitch, "switch", "fup", charger)

    with (
        patch("custom_components.wattpilot_flex.entities.async_SetChargerProp", new=AsyncMock(return_value=False)),
        pytest.raises(HomeAssistantError) as err,
    ):
        await getattr(entity, method)()
    assert err.value.translation_key == "entity_write_failed"

    with (
        caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.entities"),
        patch("custom_components.wattpilot_flex.entities.async_SetChargerProp", side_effect=RuntimeError("boom")),
        pytest.raises(HomeAssistantError) as err,
    ):
        await getattr(entity, method)()
    assert err.value.translation_key == "entity_action_failed"
    assert any(f"{method} failed" in r.getMessage() for r in caplog.records)


# --- number -------------------------------------------------------------------


async def test_number_scales_raw_values_on_read(make_charger):
    """A factor converts the charger's raw unit into the entity's unit."""
    charger = make_charger(props={"fmt": 600000, "typ": "m", "var": 11})
    entity = _build(ChargerNumber, "number", "fmt", charger)

    # 'fmt' is milliseconds on the charger, minutes on the entity (factor 60000).
    assert await entity._async_update_validate_platform_state(600000) == 10


async def test_number_scales_values_back_on_write(make_charger):
    """Setting a value multiplies it back into the charger's raw unit."""
    charger = make_charger(props={"fmt": 0, "typ": "m", "var": 11})
    entity = _build(ChargerNumber, "number", "fmt", charger)

    await entity.async_set_native_value(10)

    assert charger.sent[-1] == ("fmt", 600000)


async def test_number_without_a_factor_writes_the_value_unchanged(make_charger):
    """An unscaled number writes exactly what it was given."""
    charger = make_charger(props={"amp": 6, "typ": "m", "var": 11})
    entity = _build(ChargerNumber, "number", "amp", charger, variant=None)

    await entity.async_set_native_value(16)

    assert charger.sent[-1] == ("amp", 16)


async def test_next_trip_energy_forces_kwh_mode(make_charger):
    """Writing the next-trip energy target also forces the kWh flag."""
    charger = make_charger(props={"fte": 0, "esk": False, "typ": "m", "var": 11})
    entity = _build(ChargerNumber, "number", "fte", charger)

    await entity.async_set_native_value(20)

    assert ("esk", True) in charger.sent
    assert charger.sent[-1] == ("fte", 20000)


async def test_number_write_failure_is_raised(make_charger, caplog):
    """A failing write reaches the caller instead of only the log."""
    charger = make_charger(props={"amp": 6, "typ": "m", "var": 11})
    entity = _build(ChargerNumber, "number", "amp", charger, variant=None)

    with (
        patch("custom_components.wattpilot_flex.entities.async_SetChargerProp", new=AsyncMock(return_value=False)),
        pytest.raises(HomeAssistantError) as err,
    ):
        await entity.async_set_native_value(16)
    assert err.value.translation_key == "entity_write_failed"

    with (
        caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.entities"),
        patch("custom_components.wattpilot_flex.entities.async_SetChargerProp", side_effect=RuntimeError("boom")),
        pytest.raises(HomeAssistantError) as err,
    ):
        await entity.async_set_native_value(16)
    assert err.value.translation_key == "entity_action_failed"
    assert any("async_set_native_value failed" in r.getMessage() for r in caplog.records)


async def test_number_fte_stops_when_the_unit_switch_is_rejected(make_charger):
    """If forcing kWh ('esk') fails, the next-trip energy is not written in the wrong unit."""
    charger = make_charger(props={"fte": 0, "esk": False, "typ": "m", "var": 11})
    entity = _build(ChargerNumber, "number", "fte", charger)
    written = []

    async def _write(_charger, identifier, value, **_kwargs):
        written.append(identifier)
        return identifier != "esk"

    with (
        patch("custom_components.wattpilot_flex.entities.async_SetChargerProp", new=_write),
        pytest.raises(HomeAssistantError),
    ):
        await entity.async_set_native_value(20)
    assert written == ["esk"]


# --- sensor -------------------------------------------------------------------


async def test_sensor_maps_enum_values_to_slugs(make_charger):
    """An enum sensor turns the charger's raw code into its option slug."""
    charger = make_charger(props={"car": 1, "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "car", charger)

    assert await entity._async_update_validate_platform_state(1) == "idle"


async def test_sensor_rejects_a_value_outside_its_enum(make_charger):
    """An unmapped code yields no state rather than an invalid one."""
    charger = make_charger(props={"car": 1, "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "car", charger)

    assert await entity._async_update_validate_platform_state(99) is None


async def test_sensor_keeps_plain_numeric_values(make_charger):
    """A plain sensor passes its value through untouched."""
    charger = make_charger(props={"rssi": -55, "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "rssi", charger)

    assert await entity._async_update_validate_platform_state(21.5) == 21.5


# 'tma' is a list of temperature sensors: current hardware populates indexes
# 2..5 and leaves 0..1 null, older hardware does the opposite, so the catalog
# reduces over whatever is reported instead of naming a fixed index.
TMA_CURRENT = [None, None, 29.75, 33.625, 28.625, 27]
TMA_LEGACY = [11, 16.75]


async def test_temperature_sensor_states_the_hottest_reported_sensor(make_charger):
    """The charger's temperature list reduces to its highest reading."""
    charger = make_charger(props={"tma": TMA_CURRENT, "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "tma", charger)

    assert await entity._async_update_validate_property(TMA_CURRENT) == 33.625


async def test_temperature_sensor_exposes_only_the_reported_sensors(make_charger):
    """Indexes the hardware leaves null are dropped from the attributes."""
    charger = make_charger(props={"tma": TMA_CURRENT, "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "tma", charger)

    await entity._async_update_validate_property(TMA_CURRENT)

    assert entity.extra_state_attributes["sensor_3"] == 33.625
    assert "sensor_0" not in entity.extra_state_attributes
    assert "sensor_1" not in entity.extra_state_attributes


async def test_temperature_sensor_reads_legacy_hardware_indexes(make_charger):
    """A charger reporting only indexes 0..1 still yields a temperature."""
    charger = make_charger(props={"tma": TMA_LEGACY, "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "tma", charger)

    assert await entity._async_update_validate_property(TMA_LEGACY) == 16.75
    # Indexes past the end of the shorter list are dropped, not an error.
    assert entity.extra_state_attributes["sensor_0"] == 11
    assert "sensor_2" not in entity.extra_state_attributes


async def test_temperature_sensor_drops_an_attribute_that_stops_reporting(make_charger):
    """A sensor that goes null is removed rather than left at a stale value."""
    charger = make_charger(props={"tma": TMA_CURRENT, "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "tma", charger)

    await entity._async_update_validate_property(TMA_CURRENT)
    await entity._async_update_validate_property([None, None, 29.75, None, 28.625, 27])

    assert "sensor_3" not in entity.extra_state_attributes


async def test_temperature_sensor_has_no_state_until_a_sensor_reports(make_charger):
    """An all-null list leaves the state unknown instead of a sentinel value."""
    charger = make_charger(props={"tma": [None, None], "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "tma", charger)

    # Nothing was seeded at init, and nothing readable arrived.
    assert entity.native_value is None
    assert await entity._async_update_validate_property([None, None]) is None


def _card_charger(make_charger, **props):
    """Return a charger reporting the flat per-slot RFID card properties."""
    return make_charger(props={"typ": "m", "var": 11, **props})


async def test_card_energy_sensor_reads_the_flat_slot_properties(make_charger):
    """A card sensor states its slot's Wh and names the card in its attributes."""
    charger = _card_charger(make_charger, c0e=420, c0i=True, c0n="Flick")
    entity = _build(ChargerSensor, "sensor", "card_0_energy", charger)

    assert entity._init_failed is False
    # The charger counts Wh; Home Assistant converts the display to kWh.
    assert entity.native_unit_of_measurement == "Wh"
    assert entity.suggested_unit_of_measurement == "kWh"
    assert await entity._async_update_validate_property(420) == 420
    assert entity.extra_state_attributes["card_name"] == "Flick"
    assert entity.extra_state_attributes["card_id_stored"] is True


async def test_card_energy_sensor_is_skipped_without_the_slot_property(make_charger):
    """Firmware that reports 'cards' instead of 'cNe' gets no flat card sensor."""
    charger = _card_charger(make_charger, cards=[])
    entity = _build(ChargerSensor, "sensor", "card_0_energy", charger)

    assert entity._init_failed is True


async def test_current_card_name_sensor_resolves_the_active_slot(make_charger):
    """The 1-based 'trx' code resolves to the name of the slot it authorised."""
    charger = _card_charger(make_charger, c0n="Flick", c1n="Jim", trx=2)
    entity = _build(ChargerSensor, "sensor", "card_current_name", charger)

    state = await entity._async_update_validate_property(2)

    assert await entity._async_update_validate_platform_state(state) == "Jim"


@pytest.mark.parametrize("code", [0, 999])
async def test_current_card_name_sensor_without_a_session(make_charger, code):
    """No chip (0) and no transaction (999) map to no slot, so no name."""
    charger = _card_charger(make_charger, c0n="Flick", trx=code)
    entity = _build(ChargerSensor, "sensor", "card_current_name", charger)

    state = await entity._async_update_validate_property(code)

    assert await entity._async_update_validate_platform_state(state) == STATE_UNKNOWN


# --- update -------------------------------------------------------------------


def _update_entity(charger, **overrides):
    """Build the firmware update entity."""
    return _build(ChargerUpdate, "update", next(iter(_catalog("update"))), charger, **overrides)


async def test_update_reports_installed_and_latest_version(make_charger):
    """The entity reads the installed version and the newest available one."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5", "40.1"], "typ": "m", "var": 11})
    entity = _update_entity(charger)

    assert entity._attr_installed_version == "38.5"
    assert entity._attr_latest_version == "40.1"


async def test_update_wraps_a_single_version_into_a_list(make_charger):
    """A charger reporting one version instead of a list is still handled."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5"], "typ": "m", "var": 11})
    entity = _update_entity(charger)

    assert entity._update_available_versions("41.0") == "41.0"


async def test_update_reports_unsortable_versions(make_charger, caplog):
    """Version names that cannot be ordered fall back to the dummy version."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5"], "typ": "m", "var": 11})
    entity = _update_entity(charger)

    with caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.update"):
        assert entity._update_available_versions(["not a version"], True) == entity._dummy_version
        assert entity._update_available_versions(["not a version"]) is None

    assert any("no offered version can be ordered" in r.getMessage() for r in caplog.records)


async def test_update_skips_an_unsortable_version_name(make_charger):
    """One name that is not a version does not hide the others."""
    charger = make_charger(props={"fwv": "38.5", "typ": "m", "var": 11})
    entity = _update_entity(charger)

    assert entity._update_available_versions(["garbage", "40.1", "38.5"]) == "40.1"


async def test_update_version_failure_is_logged(make_charger, caplog):
    """An unexpected failure while ordering versions is logged, not raised."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5"], "typ": "m", "var": 11})
    entity = _update_entity(charger)

    with (
        caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.update"),
        patch("custom_components.wattpilot_flex.update.parse_firmware_version", side_effect=RuntimeError("boom")),
    ):
        assert entity._update_available_versions(["38.5"], True) == entity._dummy_version
        assert entity._update_available_versions(["38.5"]) is None

    assert any("_update_available_versions failed: boom" in r.getMessage() for r in caplog.records)


async def test_update_keeps_the_chargers_version_names(make_charger):
    """The newest version is chosen by its parsed value but shown as the charger names it."""
    charger = make_charger(props={"fwv": "V1.2.2", "onv": ["V1.2.2", "V1.2.3-beta4"], "typ": "m", "var": 11})
    entity = _update_entity(charger)

    assert entity._attr_latest_version == "V1.2.3-beta4"


async def test_update_release_candidate_is_up_to_date(make_charger):
    """A release candidate is not offered as an update to itself.

    The installed name carries a git-describe hash the offered name does not,
    and Home Assistant's own comparison cannot order it: it reported an update.
    These are the names a Flex on 44.0-rc1 reported.
    """
    charger = make_charger(props={"fwv": "44.0-rc1-4-g065980e095", "onv": "44.0-rc1-4", "typ": "m", "var": 22})
    entity = _update_entity(charger)

    assert entity._attr_installed_version == "44.0-rc1-4-g065980e095"
    assert entity._attr_latest_version == "44.0-rc1-4"
    assert entity.state == STATE_OFF


@pytest.mark.parametrize(
    ("installed", "offered", "expected"),
    [
        ("44.0-rc1-4-g065980e095", "44.0-rc1-5", STATE_ON),
        ("44.0-rc1-4-g065980e095", "44.0", STATE_ON),
        ("44.0-rc1-4-g065980e095", "43.5", STATE_OFF),
        ("43.5", "44.0-rc1-4", STATE_ON),
        ("44.0", "44.0-rc1-4", STATE_OFF),
        ("43.5", "43.5", STATE_OFF),
    ],
)
async def test_update_orders_release_candidates(make_charger, installed, offered, expected):
    """An update is reported only for an offered version newer than the installed one."""
    charger = make_charger(props={"fwv": installed, "onv": offered, "typ": "m", "var": 22})
    entity = _update_entity(charger)

    assert entity.state == expected


async def test_update_compares_a_name_that_is_not_a_version_as_home_assistant_does(make_charger):
    """A name the firmware parser cannot read is left to Home Assistant's comparison."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["40.1"], "typ": "m", "var": 11})
    entity = _update_entity(charger)

    with patch.object(UpdateEntity, "version_is_newer", return_value=True) as base:
        assert entity.version_is_newer("40.1", "garbage") is True

    base.assert_called_once_with("40.1", "garbage")


async def test_update_install_triggers_the_charger(make_charger):
    """Installing writes the raw version name to the trigger property."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5", "40.1"], "typ": "m", "var": 11})
    entity = _update_entity(charger)
    # The charger drops its connection while flashing and comes back after.
    charger.connected = False

    async def _reconnect(_seconds):
        charger.connected = True

    with patch("custom_components.wattpilot_flex.update.asyncio.sleep", new=_reconnect):
        await entity.async_install("40.1", backup=False)

    assert any(identifier == "oct" and value == "40.1" for identifier, value in charger.sent)


async def test_update_install_accepts_another_spelling_of_an_offered_version(make_charger):
    """A version asked for in another spelling still writes the charger's own name."""
    charger = make_charger(props={"fwv": "V1.2.2", "onv": ["V1.2.3-beta4"], "typ": "m", "var": 11})
    entity = _update_entity(charger)
    charger.connected = False

    async def _reconnect(_seconds):
        charger.connected = True

    with patch("custom_components.wattpilot_flex.update.asyncio.sleep", new=_reconnect):
        await entity.async_install("1.2.3b4", backup=False)

    assert ("oct", "V1.2.3-beta4") in [(identifier, value) for identifier, value in charger.sent]


@pytest.mark.parametrize("version", ["99.9", "garbage"])
async def test_update_install_rejects_an_unknown_version(make_charger, version):
    """A version the charger does not offer is refused before writing."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5"], "typ": "m", "var": 11})
    entity = _update_entity(charger)

    with pytest.raises(ServiceValidationError) as err:
        await entity.async_install(version, backup=False)

    assert err.value.translation_key == "update_unknown_version"
    assert charger.sent == []


async def test_update_install_reports_a_charger_that_never_disconnects(make_charger):
    """A charger still connected after the timeout is raised as a failure."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5", "40.1"], "typ": "m", "var": 11})
    entity = _update_entity(charger)

    with (
        patch("custom_components.wattpilot_flex.update.asyncio.sleep", new=AsyncMock()),
        pytest.raises(HomeAssistantError) as err,
    ):
        await entity.async_install("40.1", backup=False)

    assert err.value.translation_key == "update_install_timeout"


async def test_update_install_reports_a_charger_that_never_returns(make_charger):
    """A charger that stays offline after flashing is raised as a failure."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5", "40.1"], "typ": "m", "var": 11})
    entity = _update_entity(charger)
    charger.connected = False

    with (
        patch("custom_components.wattpilot_flex.update.asyncio.sleep", new=AsyncMock()),
        pytest.raises(HomeAssistantError) as err,
    ):
        await entity.async_install("40.1", backup=False)

    assert err.value.translation_key == "update_restart_timeout"


# --- select -------------------------------------------------------------------


async def test_select_rejects_a_value_outside_its_options(make_charger, caplog):
    """A raw value with no matching option leaves the selection unchanged."""
    charger = make_charger(props={"lmo": 3, "typ": "m", "var": 11})
    entity = _build(ChargerSelect, "select", "lmo", charger)

    with caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.select"):
        assert await entity._async_update_validate_platform_state(99) is None

    assert any("not within options" in r.getMessage() for r in caplog.records)


async def test_select_accepts_an_already_mapped_slug(make_charger):
    """A slug that is already an option is passed through unchanged."""
    charger = make_charger(props={"lmo": 3, "typ": "m", "var": 11})
    entity = _build(ChargerSelect, "select", "lmo", charger)

    assert await entity._async_update_validate_platform_state("eco") == "eco"


async def test_select_state_validation_failure_is_logged(make_charger, caplog):
    """An unusable option mapping is logged rather than raised."""
    charger = make_charger(props={"lmo": 3, "typ": "m", "var": 11})
    entity = _build(ChargerSelect, "select", "lmo", charger)
    entity._opt_dict = None  # breaks the membership test

    with caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.select"):
        assert await entity._async_update_validate_platform_state(3) is None

    assert any("_async_update_validate_platform_state failed" in r.getMessage() for r in caplog.records)


async def test_select_rejects_an_unknown_option(make_charger):
    """Selecting an option the charger does not know writes nothing and is a validation error."""
    charger = make_charger(props={"lmo": 3, "typ": "m", "var": 11})
    entity = _build(ChargerSelect, "select", "lmo", charger)

    with pytest.raises(ServiceValidationError) as err:
        await entity.async_select_option("teleport")

    assert err.value.translation_key == "invalid_option"
    assert charger.sent == []


async def test_select_write_failure_is_raised(make_charger, caplog):
    """A failing write reaches the caller instead of only the log."""
    charger = make_charger(props={"lmo": 3, "typ": "m", "var": 11})
    entity = _build(ChargerSelect, "select", "lmo", charger)

    with (
        patch("custom_components.wattpilot_flex.entities.async_SetChargerProp", new=AsyncMock(return_value=False)),
        pytest.raises(HomeAssistantError) as err,
    ):
        await entity.async_select_option("eco")
    assert err.value.translation_key == "entity_write_failed"

    with (
        caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.entities"),
        patch("custom_components.wattpilot_flex.entities.async_SetChargerProp", side_effect=RuntimeError("boom")),
        pytest.raises(HomeAssistantError) as err,
    ):
        await entity.async_select_option("eco")
    assert err.value.translation_key == "entity_action_failed"
    assert any("async_select_option failed" in r.getMessage() for r in caplog.records)


async def test_select_reads_dynamic_options_from_the_charger(make_charger):
    """Options named by an attribute are read off the charger object."""
    charger = make_charger(props={"lmo": 3, "typ": "m", "var": 11}, lmoValues={3: "Default", 4: "Eco"})
    entity = _build(ChargerSelect, "select", "lmo", charger, options="lmoValues")

    assert entity._attr_options == ["Default", "Eco"]
    assert await entity._async_update_validate_platform_state(4) == "Eco"


async def test_select_without_usable_options_has_none(make_charger):
    """An attribute that is not an option mapping yields no options."""
    charger = make_charger(props={"lmo": 3, "typ": "m", "var": 11})
    entity = _build(ChargerSelect, "select", "lmo", charger, options="doesNotExist")

    assert entity._attr_options == []


# --- sensor: timestamps, text and enums ---------------------------------------


async def test_timestamp_sensor_parses_the_charger_format(make_charger):
    """The charger's offset format (with a space) is parsed into a datetime."""
    charger = make_charger(props={"loc": "x", "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "loc", charger)

    parsed = await entity._async_update_validate_platform_state("2026-07-12T01:41:26.437 +10:00")

    assert parsed is not None
    assert parsed.tzinfo is not None
    assert parsed.year == 2026


async def test_timestamp_sensor_rejects_an_unparseable_value(make_charger):
    """A value that is not a timestamp yields no state."""
    charger = make_charger(props={"loc": "x", "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "loc", charger)

    assert await entity._async_update_validate_platform_state("not a date") is None
    assert await entity._async_update_validate_platform_state(None) is None


async def test_timestamp_sensor_passes_through_a_datetime(make_charger):
    """An already parsed datetime is used as-is."""
    from datetime import UTC, datetime

    charger = make_charger(props={"loc": "x", "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "loc", charger)
    moment = datetime(2026, 7, 12, tzinfo=UTC)

    assert await entity._async_update_validate_platform_state(moment) is moment


async def test_numeric_sensor_reports_a_missing_value_as_none(make_charger):
    """A numeric sensor cannot show the 'unknown' string, so it shows nothing."""
    charger = make_charger(props={"tma": 5.0, "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "tma", charger)

    assert await entity._async_update_validate_platform_state(None) is None
    assert await entity._async_update_validate_platform_state("None") is None


async def test_enum_sensor_accepts_an_already_mapped_slug(make_charger):
    """A slug that is already an option is passed through unchanged."""
    charger = make_charger(props={"car": 1, "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "car", charger)

    assert await entity._async_update_validate_platform_state("idle") == "idle"


async def test_sensor_state_validation_failure_is_logged(make_charger, caplog):
    """An unusable enum mapping is logged rather than raised."""
    charger = make_charger(props={"car": 1, "typ": "m", "var": 11})
    entity = _build(ChargerSensor, "sensor", "car", charger)
    entity._state_enum = None  # breaks the membership test

    with caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.sensor"):
        assert await entity._async_update_validate_platform_state(1) is None

    assert any("_async_update_validate_platform_state failed" in r.getMessage() for r in caplog.records)


async def test_update_install_without_a_version_is_reported(make_charger):
    """An install with nothing to install is a validation error and writes nothing."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5"], "typ": "m", "var": 11})
    entity = _update_entity(charger)
    entity._attr_latest_version = None

    with pytest.raises(ServiceValidationError) as err:
        await entity.async_install(None, backup=False)

    assert err.value.translation_key == "update_no_version"
    assert charger.sent == []


async def test_update_install_failure_is_raised(make_charger, caplog):
    """An unexpected failure during install is logged with its traceback and raised."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5", "40.1"], "typ": "m", "var": 11})
    entity = _update_entity(charger)

    with (
        caplog.at_level(logging.ERROR, logger="custom_components.wattpilot_flex.entities"),
        patch("custom_components.wattpilot_flex.entities.async_SetChargerProp", side_effect=RuntimeError("boom")),
        pytest.raises(HomeAssistantError) as err,
    ):
        await entity.async_install("40.1", backup=False)

    assert err.value.translation_key == "entity_action_failed"
    assert any("async_install failed" in r.getMessage() for r in caplog.records)


async def test_update_state_validation_refreshes_both_versions(make_charger):
    """Validating a pushed value refreshes the installed and latest versions."""
    charger = make_charger(props={"fwv": "38.5", "onv": ["38.5"], "typ": "m", "var": 11})
    entity = _update_entity(charger)
    entity.hass.async_add_executor_job = AsyncMock(side_effect=lambda fn, *args: fn(*args))

    state = await entity._async_update_validate_platform_state(["38.5", "40.1"])

    assert state == "40.1"
    assert entity._attr_installed_version == "38.5"
