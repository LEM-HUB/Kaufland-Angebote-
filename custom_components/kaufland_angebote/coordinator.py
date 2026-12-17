"""Data update coordinators for the Kaufland Angebote integration."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_CATEGORIES,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    HEADERS,
    NEXT_WEEK_PARAMS,
    OFFERS_PARAMS,
    OFFERS_URL,
    REQUEST_TIMEOUT,
    normalize_categories,
)
from .next_week import (
    NextWeekOffersData,
    NextWeekParserError,
    parse_next_week_offers,
)
from .parser import KauflandOffersData, parse_offers

_LOGGER = logging.getLogger(__name__)


def entry_config(entry: ConfigEntry) -> dict[str, Any]:
    """Return entry data overridden by the entry options."""
    config: dict[str, Any] = dict(entry.data)
    config.update(entry.options)
    return config


def _interval_hours(entry: ConfigEntry) -> float:
    """Return the configured update interval in hours."""
    interval = entry_config(entry).get(CONF_SCAN_INTERVAL)
    return float(interval or DEFAULT_SCAN_INTERVAL_HOURS)


async def _async_fetch_page(
    hass: HomeAssistant, params: dict[str, str]
) -> bytes:
    """Download the offers overview page and return the raw payload."""
    session = async_get_clientsession(hass)
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT):
            response = await session.get(OFFERS_URL, params=params, headers=HEADERS)
            response.raise_for_status()
            return await response.read()
    except (TimeoutError, ClientError) as err:
        raise UpdateFailed(
            f"Kaufland-Angebotsseite konnte nicht geladen werden: {err}"
        ) from err


class KauflandOffersCoordinator(DataUpdateCoordinator[KauflandOffersData]):
    """Fetch and parse the Kaufland offers page of the current week."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        config = entry_config(entry)
        self.categories: list[str] = normalize_categories(
            config.get(CONF_CATEGORIES)
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(hours=_interval_hours(entry)),
        )

    async def _async_update_data(self) -> KauflandOffersData:
        """Download the offers page and parse it."""
        payload = await _async_fetch_page(self.hass, OFFERS_PARAMS)

        data: KauflandOffersData = await self.hass.async_add_executor_job(
            parse_offers, payload, self.categories
        )

        if data.section_count == 0:
            raise UpdateFailed(
                "Auf der Kaufland-Angebotsseite wurden keine Angebotsbereiche "
                "gefunden. Möglicherweise hat sich der Seitenaufbau geändert."
            )

        if not data.offers:
            _LOGGER.warning(
                "Keine Angebote für die Kategorien %s gefunden", self.categories
            )

        return data


class KauflandNextWeekCoordinator(DataUpdateCoordinator[NextWeekOffersData]):
    """Fetch and parse the national offers of the upcoming week."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_next_week",
            update_interval=timedelta(hours=_interval_hours(entry)),
        )

    async def _async_update_data(self) -> NextWeekOffersData:
        """Download the next week's page and parse its embedded offer data."""
        payload = await _async_fetch_page(self.hass, NEXT_WEEK_PARAMS)

        try:
            data: NextWeekOffersData = await self.hass.async_add_executor_job(
                parse_next_week_offers, payload
            )
        except NextWeekParserError as err:
            raise UpdateFailed(str(err)) from err

        if not data.offers:
            _LOGGER.warning(
                "Auf der Kaufland-Angebotsseite sind derzeit keine Angebote für "
                "die kommende Woche veröffentlicht"
            )

        return data
