"""Diagnostics support for the Kaufland Angebote integration."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry (no credentials are stored)."""
    runtime = entry.runtime_data
    national_data = runtime.national.data

    diagnostics: dict[str, Any] = {
        "entry": {
            "entry_id": entry.entry_id,
            "version": entry.version,
            "domain": entry.domain,
            "title": entry.title,
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
        "national": {
            "categories": runtime.national.categories,
            "offers_count": len(national_data.offers) if national_data else 0,
            "section_count": national_data.section_count if national_data else 0,
            "valid_until": (
                national_data.valid_until.isoformat()
                if national_data and national_data.valid_until
                else None
            ),
        },
        "next_week": None,
        "regional": None,
    }

    if runtime.next_week is not None:
        next_data = runtime.next_week.data
        diagnostics["next_week"] = {
            "offers_count": len(next_data.offers) if next_data else 0,
            "section_count": next_data.section_count if next_data else 0,
            "valid_from": (
                next_data.valid_from.isoformat()
                if next_data and next_data.valid_from
                else None
            ),
            "valid_until": (
                next_data.valid_until.isoformat()
                if next_data and next_data.valid_until
                else None
            ),
            "week_dates": (
                [day.isoformat() for day in next_data.week_dates]
                if next_data
                else []
            ),
        }

    if runtime.regional is not None:
        regional = runtime.regional
        data = regional.data or {}
        diagnostics["regional"] = {
            "region_code": regional.region_code,
            "store_number": regional.store_number,
            "store_name": regional.store_name,
            "consecutive_failures": regional._consecutive_failures,  # noqa: SLF001
            "last_success": (
                regional._last_success.isoformat()  # noqa: SLF001
                if regional._last_success  # noqa: SLF001
                else None
            ),
            "backoff_until": (
                regional._backoff_until.isoformat()  # noqa: SLF001
                if regional._backoff_until  # noqa: SLF001
                else None
            ),
            "has_data": regional.data is not None,
            "current_week": data.get("current_week"),
            "next_week": data.get("next_week"),
            "preview_week": data.get("preview_week"),
            "leaflet_identifier": data.get("leaflet_identifier"),
            "leaflet_url": data.get("leaflet_url"),
            "next_leaflet_url": data.get("next_leaflet_url"),
            "preview_leaflet_url": data.get("preview_leaflet_url"),
            "valid_until": data.get("valid_until"),
            "pages": data.get("pages", 0),
            "current_offers_count": len(data.get("discounts", [])),
            "next_offers_count": len(data.get("next_discounts", [])),
            "preview_offers_count": len(data.get("preview_discounts", [])),
            "price_enrichment": data.get("price_enrichment", False),
        }

    return diagnostics
