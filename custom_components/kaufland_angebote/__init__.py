"""The Kaufland Angebote integration."""

from __future__ import annotations

from dataclasses import dataclass
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_NEXT_WEEK, CONF_REGION_CODE, CONF_STORE_NUMBER
from .coordinator import (
    KauflandNextWeekCoordinator,
    KauflandOffersCoordinator,
    entry_config,
)
from .regional_coordinator import KauflandRegionalCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BUTTON]

KauflandConfigEntry = ConfigEntry["KauflandRuntimeData"]


@dataclass(slots=True)
class KauflandRuntimeData:
    """Coordinators of one config entry."""

    national: KauflandOffersCoordinator
    next_week: KauflandNextWeekCoordinator | None = None
    regional: KauflandRegionalCoordinator | None = None


async def async_setup_entry(
    hass: HomeAssistant, entry: KauflandConfigEntry
) -> bool:
    """Set up Kaufland Angebote from a config entry."""
    config = entry_config(entry)

    national = KauflandOffersCoordinator(hass, entry)
    await national.async_config_entry_first_refresh()

    runtime = KauflandRuntimeData(national=national)
    entry.runtime_data = runtime

    if config.get(CONF_NEXT_WEEK, True):
        next_week = KauflandNextWeekCoordinator(hass, entry)
        try:
            await next_week.async_config_entry_first_refresh()
        except ConfigEntryNotReady:
            _LOGGER.warning(
                "Angebote der nächsten Woche konnten beim Start nicht geladen "
                "werden; der Sensor bleibt bis zur nächsten Aktualisierung "
                "nicht verfügbar"
            )
        runtime.next_week = next_week

    if config.get(CONF_REGION_CODE) and config.get(CONF_STORE_NUMBER):
        regional = KauflandRegionalCoordinator(hass, entry)
        await regional.async_load_cache()
        try:
            await regional.async_config_entry_first_refresh()
        except ConfigEntryNotReady:
            _LOGGER.warning(
                "Regionale Angebote für Filiale %s konnten beim Start nicht "
                "geladen werden; die Sensoren bleiben bis zur nächsten "
                "Aktualisierung nicht verfügbar",
                regional.store_number,
            )
        runtime.regional = regional

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: KauflandConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_entry(
    hass: HomeAssistant, entry: KauflandConfigEntry
) -> None:
    """Reload the entry after its options changed."""
    await hass.config_entries.async_reload(entry.entry_id)
