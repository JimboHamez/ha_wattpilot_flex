"""Update entities for the Fronius Wattpilot integration."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.const import CONF_TIMEOUT
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .catalog import async_setup_catalog_entities
from .const import DEFAULT_TIMEOUT, DOMAIN
from .entities import ChargerPlatformEntity
from .firmware import parse_firmware_version
from .models import entry_config
from .utils import GetChargerProp

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .models import WattpilotConfigEntry

_LOGGER: Final = logging.getLogger(__name__)
platform = "update"
PARALLEL_UPDATES = 0  # local push over a single WebSocket; no rate limit needed


async def async_setup_entry(
    hass: HomeAssistant, entry: WattpilotConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the update platform."""
    await async_setup_catalog_entities(
        hass,
        entry,
        async_add_entities,
        platform,
        ChargerUpdate,
        source="property",
        required=("id", "id_installed", "id_trigger", "source"),
    )


class ChargerUpdate(ChargerPlatformEntity, UpdateEntity):
    """Update class for Fronius Wattpilot integration."""

    _state_attr = "_attr_latest_version"
    _dummy_version = "0.0.1"

    def _init_platform_specific(self) -> None:
        """Platform specific init actions."""
        _LOGGER.debug("%s - %s: _init_platform_specific", self._charger_id, self._identifier)
        # The version names the charger offers, exactly as it reports them: the
        # name shown as latest_version is also the one written back on install.
        self._available_versions: list[str] = []
        self._identifier_installed = self._entity_cfg.get("id_installed")
        self._identifier_trigger = self._entity_cfg.get("id_trigger", None)
        self._identifier_status = self._entity_cfg.get("id_status", None)

        self._attr_installed_version = GetChargerProp(self._charger, self._identifier_installed, None)
        self._attr_latest_version = self._update_available_versions(None, True)

        if self._identifier_trigger is not None:
            self._attr_supported_features |= UpdateEntityFeature.INSTALL
            self._attr_supported_features |= UpdateEntityFeature.SPECIFIC_VERSION
        # if not self._identifier_status is None: #wattpilot disconnects during update
        #    self._attr_supported_features |= UpdateEntityFeature.PROGRESS
        _LOGGER.debug("%s - %s: _init_platform_specific complete", self._charger_id, self._identifier)

    def _update_available_versions(self, v_list: Any = None, return_latest: bool = False) -> str | None:
        """Record the versions the charger offers and return the newest.

        Args:
            v_list: The offered version names, a single name, or None to read
                them from the charger.
            return_latest: Return the dummy version instead of None when no
                offered name can be ordered.

        Returns:
            The newest offered version name, as the charger reports it.
        """
        _LOGGER.debug("%s - %s: _update_available_versions", self._charger_id, self._identifier)
        try:
            if v_list is None:
                v_list = GetChargerProp(self._charger, self._identifier, None)
            if v_list is None and hasattr(self, "_attr_installed_version") and self._attr_installed_version is not None:
                v_list = [self._attr_installed_version]
            elif v_list is None:
                v_list = [self._dummy_version]
            elif not isinstance(v_list, list):
                v_list = [v_list]
            self._available_versions = [str(v) for v in v_list]
            # Order by the parsed version but keep the charger's own name: a
            # release candidate's "44.0-rc1-4" must stay comparable with the
            # "44.0-rc1-4-g065980e095" it reports as installed (see version_is_newer).
            ordered = [
                (parsed, v) for v in self._available_versions if (parsed := parse_firmware_version(v)) is not None
            ]
            if not ordered:
                _LOGGER.error(
                    "%s - %s: _update_available_versions: no offered version can be ordered: %s",
                    self._charger_id,
                    self._identifier,
                    self._available_versions,
                )
                return self._dummy_version if return_latest else None
            return max(ordered, key=lambda item: item[0])[1]
        except Exception as e:
            _LOGGER.exception(
                "%s - %s: _update_available_versions failed: %s (%s.%s)",
                self._charger_id,
                self._identifier,
                str(e),
                e.__class__.__module__,
                type(e).__name__,
            )
            if return_latest:
                return self._dummy_version
            return None

    def _resolve_version(self, version: str) -> str | None:
        """Return the offered version name that ``version`` stands for.

        Args:
            version: The version asked for: the charger's own name, or any
                spelling of the same version (``40.1``, ``V40.1``).

        Returns:
            The name to write to the charger, or None if it does not offer it.
        """
        if version in self._available_versions:
            return version
        wanted = parse_firmware_version(version)
        if wanted is None:
            return None
        return next((v for v in self._available_versions if parse_firmware_version(v) == wanted), None)

    def version_is_newer(self, latest_version: str, installed_version: str) -> bool:
        """Return True if latest_version is newer than installed_version.

        Home Assistant's own comparison cannot order a release candidate's
        installed name ("44.0-rc1-4-g065980e095") at all, and an update entity
        that cannot compare its versions reports an update. Both names are
        compared as the charger's firmware versions instead, falling back to
        Home Assistant's comparison only for a name that is not one.

        Args:
            latest_version: The newest version the charger offers.
            installed_version: The version the charger runs.

        Returns:
            True if the offered version is newer than the installed one.
        """
        latest = parse_firmware_version(latest_version)
        installed = parse_firmware_version(installed_version)
        if latest is None or installed is None:
            return super().version_is_newer(latest_version, installed_version)
        return latest > installed

    async def async_install(self, version: str | None, backup: bool, **kwargs: Any) -> None:
        """Trigger update install."""
        try:
            _LOGGER.debug("%s - %s: async_install: update charger to: %s", self._charger_id, self._identifier, version)
            if version is None:
                version = self._attr_latest_version
            if version is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="update_no_version",
                    translation_placeholders={"entity": str(self.entity_id)},
                )
            v_name = self._resolve_version(version)
            if v_name is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="update_unknown_version",
                    translation_placeholders={
                        "entity": str(self.entity_id),
                        "version": str(version),
                        "versions": ", ".join(str(v) for v in self._available_versions),
                    },
                )
            _LOGGER.debug(
                "%s - %s: async_install: trigger charger update via: %s -> %s",
                self._charger_id,
                self._identifier,
                self._identifier_trigger,
                v_name,
            )
            # INSTALL is only advertised when id_trigger is set, so it is never None here.
            await self._async_write_property(
                str(self._identifier_trigger), v_name, force=True, force_type=self._set_type
            )
            # Resolve the configured connection timeout (falling back to the
            # default). A firmware flash plus reboot takes far longer than a
            # normal connect, so allow up to 4x that budget below.
            timeout = entry_config(self._entry).get(CONF_TIMEOUT, DEFAULT_TIMEOUT) * 4
            # The charger drops its WebSocket while flashing: first wait for it
            # to disconnect (update started), then wait for it to reconnect.
            timer = 0
            while timeout > timer and self._charger.connected:
                await asyncio.sleep(1)
                timer += 1
            if self._charger.connected:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="update_install_timeout",
                    translation_placeholders={"entity": str(self.entity_id), "timeout": str(timeout)},
                )
            _LOGGER.debug(
                "%s - %s: async_install: charger disconnected - waiting for reconnect",
                self._charger_id,
                self._identifier,
            )
            timer = 0
            while timeout > timer and not self._charger.connected:
                await asyncio.sleep(1)
                timer += 1
            if not self._charger.connected:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="update_restart_timeout",
                    translation_placeholders={"entity": str(self.entity_id), "timeout": str(timeout)},
                )
        except HomeAssistantError:
            raise
        except Exception as e:
            raise self._action_failure("async_install", e) from e

    async def _async_update_validate_platform_state(self, state: Any = None) -> Any:
        """Async: Validate the given state for sensor specific requirements."""
        _LOGGER.debug("%s - %s: _async_update_validate_platform_state", self._charger_id, self._identifier)
        self._attr_installed_version = GetChargerProp(self._charger, self._identifier_installed, None)
        state = await self.hass.async_add_executor_job(self._update_available_versions, state, True)
        _LOGGER.debug(
            "%s - %s: _async_update_validate_platform_state: state: %s", self._charger_id, self._identifier, state
        )
        return state
