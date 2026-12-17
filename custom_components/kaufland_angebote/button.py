"""Button platform for the Kaufland Angebote integration."""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import KauflandConfigEntry
from .regional_coordinator import KauflandRegionalCoordinator
from .sensor import KauflandRegionalBaseEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KauflandConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the regional force-update button if a store is configured."""
    runtime = entry.runtime_data
    entities: list[ButtonEntity] = []
    active_unique_ids: set[str] = set()

    if runtime.regional is not None:
        entities.append(KauflandForceUpdateButton(runtime.regional, entry))
        active_unique_ids.add(f"{entry.entry_id}_regional_force_update")

    # Remove the button when the regional store was removed from the options.
    ent_reg = er.async_get(hass)
    prefix = f"{entry.entry_id}_"
    for entity in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if (
            entity.domain == "button"
            and entity.unique_id.startswith(prefix)
            and entity.unique_id not in active_unique_ids
        ):
            ent_reg.async_remove(entity.entity_id)
            _LOGGER.debug("Removed stale button %s", entity.entity_id)

    async_add_entities(entities, update_before_add=False)


class KauflandForceUpdateButton(KauflandRegionalBaseEntity, ButtonEntity):
    """Button to manually trigger a regional leaflet refresh."""

    _attr_icon = "mdi:refresh"
    _attr_entity_registry_enabled_default = False

    def __init__(
        self, coordinator: KauflandRegionalCoordinator, entry: KauflandConfigEntry
    ) -> None:
        """Initialize the button."""
        super().__init__(coordinator, entry)
        self._attr_name = "Aktualisierung erzwingen"
        self._attr_unique_id = f"{entry.entry_id}_regional_force_update"

    async def async_press(self) -> None:
        """Fetch new leaflet data immediately."""
        _LOGGER.info(
            "Manual Kaufland refresh triggered for %s", self.coordinator.store_key
        )
        await self.coordinator.async_force_refresh()
