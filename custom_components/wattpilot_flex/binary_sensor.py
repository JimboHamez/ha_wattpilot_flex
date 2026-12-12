"""Binary sensor entities for the Fronius Wattpilot integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNKNOWN

from .catalog import async_setup_catalog_entities
from .entities import ChargerPlatformEntity
from .switch import FALSE_VALUES, TRUE_VALUES

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .models import WattpilotConfigEntry

_LOGGER: Final = logging.getLogger(__name__)
platform = "binary_sensor"
PARALLEL_UPDATES = 0  # local push over a single WebSocket; no rate limit needed


async def async_setup_entry(
    hass: HomeAssistant, entry: WattpilotConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the binary sensor platform."""
    await async_setup_catalog_entities(
        hass, entry, async_add_entities, platform, ChargerBinarySensor, source="property"
    )


class ChargerBinarySensor(ChargerPlatformEntity, BinarySensorEntity):
    """Binary sensor class for Fronius Wattpilot integration.

    Like ``ChargerSwitch``, the validated STATE_ON / STATE_OFF / STATE_UNKNOWN
    value lives in ``_binary_state`` and ``is_on`` reads it back. Keeping the
    STATE_UNKNOWN string, rather than None, as the unseeded value means the
    entity polls only until the charger has reported a real value: a reported
    True or False never equals the default state, so the entity stops polling
    and from then on is written only when the charger pushes a change.
    """

    _state_attr = "_binary_state"
    _binary_state: str = STATE_UNKNOWN

    async def _async_update_validate_platform_state(self, state: Any = None) -> Any:
        """Async: Validate the given state for binary sensor specific requirements."""
        try:
            if str(state) == STATE_UNKNOWN:
                return state
            if str(state).lower() in TRUE_VALUES:
                return STATE_ON
            if str(state).lower() in FALSE_VALUES:
                return STATE_OFF
            _LOGGER.warning(
                "%s - %s: _async_update_validate_platform_state failed: state %s not valid for binary sensor platform",
                self._charger_id,
                self._identifier,
                state,
            )
            return STATE_UNKNOWN
        except Exception as e:
            _LOGGER.exception(
                "%s - %s: _async_update_validate_platform_state failed: %s (%s.%s)",
                self._charger_id,
                self._identifier,
                str(e),
                e.__class__.__module__,
                type(e).__name__,
            )
            return None

    @property
    def is_on(self) -> bool | None:
        """Return true if the binary sensor is on, or None while the state is unknown."""
        if self._binary_state == STATE_ON:
            return True
        if self._binary_state == STATE_OFF:
            return False
        return None
