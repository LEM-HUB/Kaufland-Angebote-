"""Sensor platform for the Kaufland Angebote integration."""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import date, datetime, time
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import ATTR_ATTRIBUTION
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import KauflandConfigEntry
from .const import (
    ATTR_BASE_PRICE,
    ATTR_BRAND,
    ATTR_CALENDAR_WEEK,
    ATTR_CATEGORY,
    ATTR_DISCOUNTS,
    ATTR_LEAFLET_URL,
    ATTR_PICTURE,
    ATTR_PRICE,
    ATTR_PRODUCT,
    ATTR_VALID_UNTIL,
    ATTRIBUTION,
    DOMAIN,
    MANUFACTURER,
    OFFERS_URL,
    REGIONAL_ATTRIBUTION,
    STORE_PAGE_URL,
)
from .coordinator import KauflandNextWeekCoordinator, KauflandOffersCoordinator
from .regional_coordinator import KauflandRegionalCoordinator

_LOGGER = logging.getLogger(__name__)

_WEEK_SENSOR_SPECS: tuple[dict[str, str], ...] = (
    {
        "key": "current",
        "name": "Angebote",
        "icon": "mdi:cart-percent",
        "data_key": "discounts",
        "url_key": "leaflet_url",
        "valid_until_key": "valid_until",
        "week_key": "current_week",
        "pages_key": "pages",
        "title_key": "flyer_title",
        "pdf_key": "pdf_url",
    },
    {
        "key": "next",
        "name": "Nächste Woche",
        "icon": "mdi:calendar-arrow-right",
        "data_key": "next_discounts",
        "url_key": "next_leaflet_url",
        "valid_until_key": "next_valid_until",
        "week_key": "next_week",
        "pages_key": "next_pages",
        "title_key": "next_flyer_title",
        "pdf_key": "next_pdf_url",
    },
    {
        "key": "preview",
        "name": "Vorschau",
        "icon": "mdi:calendar-clock",
        "data_key": "preview_discounts",
        "url_key": "preview_leaflet_url",
        "valid_until_key": "preview_valid_until",
        "week_key": "preview_week",
        "pages_key": "preview_pages",
        "title_key": "preview_flyer_title",
        "pdf_key": "preview_pdf_url",
    },
)


def _filter_slug(product_filter: str) -> str:
    """Return a stable slug for a product filter keyword."""
    slug = re.sub(r"[^a-z0-9_-]+", "_", product_filter.lower()).strip("_")
    if not slug:
        slug = hashlib.sha1(product_filter.casefold().encode()).hexdigest()[:8]
    return slug


def _as_datetime(day: date | None, at: time) -> datetime | None:
    """Return a timezone-aware datetime for a date of the offer week."""
    if day is None:
        return None
    return datetime.combine(day, at, tzinfo=dt_util.DEFAULT_TIME_ZONE)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KauflandConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the national and regional Kaufland sensors."""
    runtime = entry.runtime_data
    entities: list[SensorEntity] = [KauflandOffersSensor(runtime.national, entry)]
    active_unique_ids: set[str] = {f"{entry.entry_id}_offers"}

    if runtime.next_week is not None:
        entities.append(KauflandNextWeekSensor(runtime.next_week, entry))
        active_unique_ids.add(f"{entry.entry_id}_next_week")

    if runtime.regional is not None:
        regional = runtime.regional
        for spec in _WEEK_SENSOR_SPECS:
            entities.append(KauflandWeekSensor(regional, entry, spec))
            active_unique_ids.add(f"{entry.entry_id}_regional_{spec['key']}")

        for raw_filter in regional.product_filters:
            clean_filter = str(raw_filter).strip()
            if not clean_filter:
                continue
            unique_id = (
                f"{entry.entry_id}_regional_filter_{_filter_slug(clean_filter)}"
            )
            if unique_id in active_unique_ids:
                _LOGGER.debug("Skipping duplicate product filter %s", clean_filter)
                continue
            active_unique_ids.add(unique_id)
            entities.append(
                KauflandProductFilterSensor(regional, entry, clean_filter)
            )

    # Remove sensors that belong to this entry but are no longer provided
    # (next week disabled, regional store removed, product filter removed).
    ent_reg = er.async_get(hass)
    prefix = f"{entry.entry_id}_"
    for entity in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if (
            entity.domain == "sensor"
            and entity.unique_id.startswith(prefix)
            and entity.unique_id not in active_unique_ids
        ):
            ent_reg.async_remove(entity.entity_id)
            _LOGGER.debug("Removed stale sensor %s", entity.entity_id)

    async_add_entities(entities, update_before_add=False)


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
    _unrecorded_attributes = frozenset({ATTR_DISCOUNTS})

    def __init__(
        self, coordinator: KauflandOffersCoordinator, entry: KauflandConfigEntry
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_offers"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model="Angebote (bundesweit)",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=OFFERS_URL,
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
            "attribution": ATTRIBUTION,
        }


class KauflandNextWeekSensor(
    CoordinatorEntity[KauflandNextWeekCoordinator], SensorEntity
):
    """The national Kaufland offers of the upcoming week."""

    _attr_has_entity_name = True
    _attr_name = "Nächste Woche"
    _attr_icon = "mdi:calendar-arrow-right"
    _attr_native_unit_of_measurement = "items"

    #: See KauflandOffersSensor: the list exceeds the recorder's attribute limit.
    _unrecorded_attributes = frozenset({ATTR_DISCOUNTS})

    def __init__(
        self, coordinator: KauflandNextWeekCoordinator, entry: KauflandConfigEntry
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_next_week"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model="Angebote (bundesweit)",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=OFFERS_URL,
        )

    @property
    def native_value(self) -> int | None:
        """Return the number of offers of the upcoming week."""
        data = self.coordinator.data
        return len(data.offers) if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the upcoming offers and their validity window."""
        data = self.coordinator.data
        if data is None:
            return {}
        now = dt_util.now()
        starts_at = _as_datetime(data.valid_from, time.min)
        ends_at = _as_datetime(data.valid_until, time(23, 59, 59))

        return {
            "market_id": "national",
            "national": True,
            "store": "Kaufland Deutschland",
            "valid_from": data.valid_from.isoformat() if data.valid_from else None,
            "valid_until": data.valid_until.isoformat() if data.valid_until else None,
            #: The offers become valid at the start of their first day.
            "starts_at": starts_at.isoformat() if starts_at else None,
            "ends_at": ends_at.isoformat() if ends_at else None,
            "days_until_valid": (
                (data.valid_from - now.date()).days if data.valid_from else None
            ),
            "active": bool(starts_at and now >= starts_at),
            "offer_week": (
                f"{data.valid_from.isoformat()} - {data.valid_until.isoformat()}"
                if data.valid_from and data.valid_until
                else None
            ),
            "categories": data.category_labels,
            "discounts": [offer.as_dict() for offer in data.offers],
            "attribution": ATTRIBUTION,
        }


def _regional_device_info(coordinator: KauflandRegionalCoordinator) -> DeviceInfo:
    """Return the shared device description for all entities of a store."""
    fallback_url = STORE_PAGE_URL.format(store_number=coordinator.store_number)
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.device_identifier)},
        name=f"Kaufland Filiale {coordinator.store_number}",
        manufacturer=MANUFACTURER,
        model=f"Prospekt ({coordinator.region_code})",
        configuration_url=coordinator.current_url or fallback_url,
    )


class KauflandRegionalBaseEntity(CoordinatorEntity[KauflandRegionalCoordinator]):
    """Base entity bound to the regional coordinator and its store device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: KauflandRegionalCoordinator, entry: KauflandConfigEntry
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._entry = entry

    @property
    def device_info(self) -> DeviceInfo:
        """Return fresh device info, including the current leaflet URL."""
        return _regional_device_info(self.coordinator)


class KauflandWeekSensor(KauflandRegionalBaseEntity, SensorEntity):
    """Regional leaflet sensor of one calendar week."""

    _attr_native_unit_of_measurement = "items"
    _unrecorded_attributes = frozenset({ATTR_DISCOUNTS})

    def __init__(
        self,
        coordinator: KauflandRegionalCoordinator,
        entry: KauflandConfigEntry,
        spec: dict[str, str],
    ) -> None:
        """Initialize the weekly sensor."""
        super().__init__(coordinator, entry)
        self._spec = spec
        self._attr_name = spec["name"]
        self._attr_icon = spec["icon"]
        self._attr_unique_id = f"{entry.entry_id}_regional_{spec['key']}"

    def _offers(self) -> list[dict[str, Any]]:
        """Return the offers for this week."""
        data = self.coordinator.data or {}
        offers = data.get(self._spec["data_key"])
        return offers if isinstance(offers, list) else []

    @property
    def native_value(self) -> int:
        """Return the number of offers."""
        return len(self._offers())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return offers, validity and leaflet link."""
        data = self.coordinator.data or {}
        return {
            ATTR_DISCOUNTS: self._offers(),
            ATTR_VALID_UNTIL: data.get(self._spec["valid_until_key"], ""),
            ATTR_LEAFLET_URL: data.get(self._spec["url_key"], ""),
            ATTR_CALENDAR_WEEK: data.get(self._spec["week_key"]),
            "flyer_title": data.get(self._spec["title_key"], ""),
            "pdf_url": data.get(self._spec["pdf_key"], ""),
            "pages": data.get(self._spec["pages_key"], 0),
            "region_code": data.get("region_code", self.coordinator.region_code),
            "store_number": data.get("store_number", self.coordinator.store_number),
            "store_name": data.get("store_name", self.coordinator.store_name),
            ATTR_ATTRIBUTION: REGIONAL_ATTRIBUTION,
        }


class KauflandProductFilterSensor(KauflandRegionalBaseEntity, SensorEntity):
    """Regional sensor showing the best matching current offer for a keyword."""

    _attr_icon = "mdi:tag-search"

    def __init__(
        self,
        coordinator: KauflandRegionalCoordinator,
        entry: KauflandConfigEntry,
        product_filter: str,
    ) -> None:
        """Initialize the product filter sensor."""
        super().__init__(coordinator, entry)
        self.product_filter = product_filter
        self._attr_name = f"Filter {product_filter}"
        self._attr_unique_id = (
            f"{entry.entry_id}_regional_filter_{_filter_slug(product_filter)}"
        )

    def _get_matches(self) -> list[dict[str, Any]]:
        """Return current offers matching the filter keyword."""
        data = self.coordinator.data or {}
        offers = data.get("discounts") or data.get("current_discounts") or []
        needle = self.product_filter.casefold()
        matches: list[dict[str, Any]] = []
        for offer in offers:
            if not isinstance(offer, dict):
                continue
            haystack = " ".join(
                str(offer.get(key) or "")
                for key in (
                    ATTR_PRODUCT,
                    "title",
                    ATTR_BRAND,
                    ATTR_CATEGORY,
                    "description",
                )
            ).casefold()
            if needle in haystack:
                matches.append(offer)
        return matches

    @staticmethod
    def _parse_price(price_value: Any) -> float | None:
        """Parse a German or English price string into a float."""
        price_text = str(price_value or "").strip()
        if not price_text:
            return None
        match = re.search(r"(\d+(?:[.,]\d+)?)", price_text.replace(" ", ""))
        if not match:
            return None
        try:
            return float(match.group(1).replace(",", "."))
        except ValueError:
            return None

    def _get_best_match(
        self, matches: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        """Return the matching offer with the lowest price."""
        if not matches:
            return None
        best_item: dict[str, Any] | None = None
        best_price = float("inf")
        for item in matches:
            price = self._parse_price(item.get(ATTR_PRICE))
            if price is not None and price < best_price:
                best_price = price
                best_item = item
        return best_item or matches[0]

    @property
    def native_value(self) -> str:
        """Return the best matching price or 'Nicht im Angebot'."""
        matches = self._get_matches()
        if not matches:
            return "Nicht im Angebot"
        best = self._get_best_match(matches)
        if best and best.get(ATTR_PRICE):
            return str(best[ATTR_PRICE])
        return "Im Angebot"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return filter matches and best offer details."""
        matches = self._get_matches()
        best = self._get_best_match(matches)
        data = self.coordinator.data or {}
        valid_until = (
            best.get(ATTR_VALID_UNTIL)
            if best and best.get(ATTR_VALID_UNTIL)
            else data.get(ATTR_VALID_UNTIL)
        )
        return {
            "filter": self.product_filter,
            "on_sale": bool(matches),
            "match_count": len(matches),
            "best_price": best.get(ATTR_PRICE) if best else None,
            ATTR_BASE_PRICE: best.get(ATTR_BASE_PRICE) if best else None,
            "product_title": best.get(ATTR_PRODUCT) if best else None,
            "brand": best.get(ATTR_BRAND) if best else None,
            ATTR_CATEGORY: best.get(ATTR_CATEGORY) if best else None,
            "valid_until": valid_until,
            ATTR_PICTURE: best.get(ATTR_PICTURE) if best else None,
            "matches": matches,
            ATTR_ATTRIBUTION: REGIONAL_ATTRIBUTION,
        }
