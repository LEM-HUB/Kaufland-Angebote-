"""Data update coordinator for the Kaufland Angebote integration."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_CATEGORIES,
    CONF_SCAN_INTERVAL,
    DEFAULT_CATEGORIES,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    HEADERS,
    OFFERS_PARAMS,
    OFFERS_URL,
    REQUEST_TIMEOUT,
)
from .parser import KauflandOffersData, parse_offers

_LOGGER = logging.getLogger(__name__)


def _entry_config(entry: ConfigEntry) -> dict[str, object]:
    """Return entry data overridden by the entry options."""
    config: dict[str, object] = dict(entry.data)
    config.update(entry.options)
    return config


class KauflandOffersCoordinator(DataUpdateCoordinator[KauflandOffersData]):
    """Fetch and parse the Kaufland offers page."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        config = _entry_config(entry)
        self.categories: list[str] = list(
            config.get(CONF_CATEGORIES) or DEFAULT_CATEGORIES  # type: ignore[arg-type]
        )
        interval = config.get(CONF_SCAN_INTERVAL) or DEFAULT_SCAN_INTERVAL_HOURS
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(hours=float(interval)),  # type: ignore[arg-type]
        )

    async def _async_update_data(self) -> KauflandOffersData:
        """Download the offers page and parse it."""
        session = async_get_clientsession(self.hass)
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                response = await session.get(
                    OFFERS_URL, params=OFFERS_PARAMS, headers=HEADERS
                )
                response.raise_for_status()
                payload = await response.read()
        except (TimeoutError, ClientError) as err:
            raise UpdateFailed(
                f"Kaufland-Angebotsseite konnte nicht geladen werden: {err}"
            ) from err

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
