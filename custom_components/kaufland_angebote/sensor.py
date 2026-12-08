"""Sensor platform for the Kaufland Angebote integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import KauflandConfigEntry
from .const import DOMAIN
from .coordinator import KauflandOffersCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KauflandConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Kaufland offers sensor."""
    async_add_entities([KauflandOffersSensor(entry.runtime_data, entry)])


class KauflandOffersSensor(
    CoordinatorEntity[KauflandOffersCoordinator], SensorEntity
):
    """All current Kaufland offers of the selected categories."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_icon = "mdi:cart-percent"
    _attr_native_unit_of_measurement = "items"

    #: The offer list is far larger than the recorder's 16 KiB limit for state
    #: attributes. Keeping it out of the database avoids the recorder warning
    #: and the database load; templates and cards still see the full attribute.
    _unrecorded_attributes = frozenset({"discounts"})

    def __init__(
        self, coordinator: KauflandOffersCoordinator, entry: KauflandConfigEntry
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_offers"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Kaufland",
            model="Angebote (bundesweit)",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> int:
        """Return the number of offers."""
        return len(self.coordinator.data.offers)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the offers as attributes."""
        data = self.coordinator.data
        return {
            "market_id": "national",
            "national": True,
            "store": "Kaufland Deutschland",
            "categories": data.category_labels,
            "valid_until": data.valid_until.isoformat() if data.valid_until else None,
            "discounts": [offer.as_dict() for offer in data.offers],
            "attribution": "Daten von kaufland.de (inoffiziell)",
        }
