"""Regional leaflet coordinator for the Kaufland Angebote integration.

Fetches the weekly Kaufland leaflet of one store (current, next and preview
week), enriches its products with prices from the store's offers overview and
keeps the last good result cached and persisted.
"""

from __future__ import annotations

import asyncio
import datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import storage
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import regional_api as api
from .const import (
    CONF_PRODUCT_FILTERS,
    CONF_REGION_CODE,
    CONF_SCAN_INTERVAL,
    CONF_STORE_NUMBER,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class KauflandRegionalCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch weekly Kaufland leaflets for one region and store."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        config = {**entry.data, **entry.options}
        self.region_code = str(config.get(CONF_REGION_CODE, "")).strip()
        self.store_number = str(config.get(CONF_STORE_NUMBER, "")).strip()
        self.product_filters = [
            str(item).strip()
            for item in config.get(CONF_PRODUCT_FILTERS, [])
            if str(item).strip()
        ]

        #: Unique identifier of this entry for device registry and unique ids.
        self.entry_key = entry.entry_id
        self.device_identifier = f"{entry.entry_id}_regional"

        self.store: storage.Store = storage.Store(
            hass,
            1,
            f"{DOMAIN}_{self.entry_key}_regional",
        )
        self._last_success: datetime.datetime | None = None
        self._backoff_until: datetime.datetime | None = None
        self._consecutive_failures = 0
        self._force_refresh = False
        self._fetch_lock = asyncio.Lock()

        self.current_url = ""
        self.store_name = ""

        interval = config.get(CONF_SCAN_INTERVAL) or DEFAULT_SCAN_INTERVAL_HOURS
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {self.region_code} {self.store_number}",
            update_interval=datetime.timedelta(hours=float(interval)),  # type: ignore[arg-type]
        )

    @property
    def store_key(self) -> str:
        """Return a stable lowercase key for this store."""
        return f"{self.region_code}_{self.store_number}".casefold()

    def _current_week(self, today: datetime.date | None = None) -> int:
        """Return the Kaufland leaflet week for a date (default: today)."""
        return api.leaflet_week_for_date(today or dt_util.now().date())

    def _cached_current_valid(self) -> bool:
        """Return True if cached data belongs to the current week and is valid."""
        if not self.data:
            return False
        today = dt_util.now().date()
        if self.data.get("current_week") != self._current_week(today):
            return False
        valid_until = self.data.get("valid_until")
        if valid_until:
            parsed = dt_util.parse_date(str(valid_until)[:10])
            if parsed is not None and parsed < today:
                return False
        return True

    def _cache_is_fresh(self) -> bool:
        """Return True if the cached data can be reused for this update."""
        if not self._last_success or not self._cached_current_valid():
            return False
        now = dt_util.now()
        interval = self.update_interval or datetime.timedelta(
            hours=DEFAULT_SCAN_INTERVAL_HOURS
        )
        try:
            age = now - self._last_success
        except TypeError:
            return False
        return age < interval - datetime.timedelta(minutes=5)

    async def async_load_cache(self) -> None:
        """Load cached flyer data from Home Assistant storage."""
        cache = await self.store.async_load()
        if not isinstance(cache, dict):
            return
        # Ignore the cache when the configured store changed.
        if (
            str(cache.get("region_code", "")).casefold() != self.region_code.casefold()
            or str(cache.get("store_number", "")) != self.store_number
        ):
            return
        self.data = cache
        self.current_url = str(cache.get("leaflet_url") or "")
        self.store_name = str(cache.get("store_name") or "")
        last_success = cache.get("last_success")
        if isinstance(last_success, str):
            self._last_success = dt_util.parse_datetime(last_success)

    async def async_force_refresh(self) -> None:
        """Force a real network refresh, bypassing cache and backoff."""
        self._force_refresh = True
        self._backoff_until = None
        try:
            await self.async_refresh()
        finally:
            self._force_refresh = False

    async def _async_fetch_week_flyer(
        self,
        session: Any,
        refs: list[api.LeafletRef],
        week: int,
        *,
        allow_candidates: bool,
    ) -> tuple[api.LeafletRef | None, dict[str, Any] | None]:
        """Fetch the flyer for a calendar week.

        The store page is the primary source. For the current week, direct
        identifier candidates are tried as a fallback when the store page does
        not list the flyer (for example briefly after the week rollover).
        """
        ref = api.find_leaflet_for_week(
            refs, self.region_code, self.store_number, week
        )
        if ref is not None:
            try:
                payload = await api.async_fetch_flyer(session, ref.identifier)
                return ref, payload
            except api.KauflandFlyerNotFoundError:
                _LOGGER.debug(
                    "Flyer %s listed for KW %s is not available", ref.identifier, week
                )
                if not allow_candidates:
                    return None, None

        if not allow_candidates:
            return None, None

        for identifier in api.build_identifier_candidates(
            self.region_code, self.store_number, week
        ):
            if ref is not None and identifier == ref.identifier:
                continue
            try:
                payload = await api.async_fetch_flyer(session, identifier)
            except api.KauflandFlyerNotFoundError:
                continue
            _LOGGER.debug(
                "Resolved flyer %s for %s/%s KW %s without store page entry",
                identifier,
                self.region_code,
                self.store_number,
                week,
            )
            return (
                api.LeafletRef(
                    identifier=identifier,
                    region_code=self.region_code,
                    store_number=self.store_number,
                    week=week,
                ),
                payload,
            )
        return None, None

    @staticmethod
    def _flyer_of(payload: dict[str, Any] | None) -> dict[str, Any]:
        """Return the nested flyer object or an empty dict."""
        if not isinstance(payload, dict):
            return {}
        flyer = payload.get("flyer")
        return flyer if isinstance(flyer, dict) else {}

    async def _async_fetch_all(self, session: Any) -> dict[str, Any]:
        """Fetch store page, flyers, prices and build coordinator data."""
        today = dt_util.now().date()
        current_week = api.leaflet_week_for_date(today)
        next_week = api.leaflet_week_for_date(today + datetime.timedelta(days=7))
        preview_week = api.leaflet_week_for_date(today + datetime.timedelta(days=14))

        store_html = await api.async_fetch_store_page(session, self.store_number)
        refs = api.parse_leaflet_refs_from_store_page(store_html)
        store_refs = [ref for ref in refs if ref.store_number == self.store_number]
        if not store_refs:
            raise api.KauflandStoreNotFoundError(
                f"Filiale {self.store_number} wurde auf der Kaufland-Filialseite nicht gefunden"
            )
        if not any(
            ref.region_code.casefold() == self.region_code.casefold()
            for ref in store_refs
        ):
            regions = sorted({ref.region_code for ref in store_refs})
            raise api.KauflandRegionMismatchError(
                f"Regionalcode {self.region_code} passt nicht zu Filiale "
                f"{self.store_number} (gefunden: {', '.join(regions)})"
            )
        store_name = api.parse_store_name(store_html) or self.store_name

        current_ref, current_payload = await self._async_fetch_week_flyer(
            session, refs, current_week, allow_candidates=True
        )
        if current_ref is None or current_payload is None:
            raise api.KauflandFlyerNotFoundError(
                f"Kein Prospekt für {self.region_code}/{self.store_number} "
                f"in KW {current_week} gefunden"
            )

        next_ref, next_payload = await self._async_fetch_week_flyer(
            session, refs, next_week, allow_candidates=False
        )
        preview_ref, preview_payload = await self._async_fetch_week_flyer(
            session, refs, preview_week, allow_candidates=False
        )

        # Price enrichment is best-effort. The leaflet data is still useful
        # without prices if the offers overview page is temporarily unavailable.
        offers: list[dict[str, Any]] = []
        try:
            overview_html = await api.async_fetch_offers_overview(
                session, self.store_number
            )
            offers = api.parse_offers_overview(overview_html)
        except api.KauflandAccessBlockedError:
            raise
        except api.KauflandError as err:
            _LOGGER.warning(
                "Kaufland-Preisübersicht konnte nicht geladen werden: %s", err
            )
        offer_index = api.index_offers_by_klNr(offers)

        current_flyer = self._flyer_of(current_payload)
        next_flyer = self._flyer_of(next_payload)
        preview_flyer = self._flyer_of(preview_payload)

        current_discounts = api.parse_flyer_offers(current_flyer, offer_index)
        next_discounts = api.parse_flyer_offers(next_flyer, offer_index)
        preview_discounts = api.parse_flyer_offers(preview_flyer, offer_index)

        self.current_url = current_ref.view_url
        self.store_name = store_name

        return {
            "region_code": self.region_code,
            "store_number": self.store_number,
            "store_name": store_name,
            "current_week": current_week,
            "next_week": next_week,
            "preview_week": preview_week,
            "leaflet_identifier": current_ref.identifier,
            "leaflet_url": current_ref.view_url,
            "next_leaflet_url": next_ref.view_url if next_ref else "",
            "preview_leaflet_url": preview_ref.view_url if preview_ref else "",
            "flyer_title": api.normalize_whitespace(
                current_flyer.get("title") or ""
            ),
            "next_flyer_title": api.normalize_whitespace(
                next_flyer.get("title") or ""
            ),
            "preview_flyer_title": api.normalize_whitespace(
                preview_flyer.get("title") or ""
            ),
            "pdf_url": current_flyer.get("pdfUrl") or "",
            "next_pdf_url": next_flyer.get("pdfUrl") or "",
            "preview_pdf_url": preview_flyer.get("pdfUrl") or "",
            "valid_until": current_flyer.get("offerEndDate")
            or current_flyer.get("endDate")
            or "",
            "next_valid_until": next_flyer.get("offerEndDate")
            or next_flyer.get("endDate")
            or "",
            "preview_valid_until": preview_flyer.get("offerEndDate")
            or preview_flyer.get("endDate")
            or "",
            "pages": len(current_flyer.get("pages") or []),
            "next_pages": len(next_flyer.get("pages") or []),
            "preview_pages": len(preview_flyer.get("pages") or []),
            "discounts": current_discounts,
            "current_discounts": current_discounts,
            "next_discounts": next_discounts,
            "preview_discounts": preview_discounts,
            "price_enrichment": bool(offer_index),
        }

    def _async_update_device_url(self, url: str) -> None:
        """Keep the device configuration URL in sync with the current leaflet."""
        if not url:
            return
        try:
            registry = dr.async_get(self.hass)
            device = registry.async_get_device(
                identifiers={(DOMAIN, self.device_identifier)}
            )
            if device is not None and device.configuration_url != url:
                registry.async_update_device(device.id, configuration_url=url)
        except Exception:  # noqa: BLE001 - registry update must not break updates
            _LOGGER.debug("Could not update device configuration URL", exc_info=True)

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch current, next and preview week flyer data."""
        if not self._force_refresh and self._cache_is_fresh():
            _LOGGER.debug("Reusing cached Kaufland data for %s", self.store_key)
            assert self.data is not None
            return self.data

        if self._backoff_until and dt_util.now() < self._backoff_until:
            if self._cached_current_valid():
                _LOGGER.warning(
                    "Kaufland update skipped during backoff until %s; using cached data",
                    self._backoff_until,
                )
                assert self.data is not None
                return self.data
            raise UpdateFailed(
                f"Kaufland-Anfragen pausiert bis {self._backoff_until.isoformat()}"
            )

        async with self._fetch_lock:
            if not self._force_refresh and self._cache_is_fresh():
                assert self.data is not None
                return self.data

            session = async_get_clientsession(self.hass)
            try:
                data = await self._async_fetch_all(session)
            except api.KauflandAccessBlockedError as err:
                self._consecutive_failures += 1
                backoff_hours = min(24, max(2, self._consecutive_failures * 2))
                self._backoff_until = dt_util.now() + datetime.timedelta(
                    hours=backoff_hours
                )
                _LOGGER.error(
                    "Kaufland blockiert Anfragen (%s). Pause für %d Stunden bis %s",
                    err,
                    backoff_hours,
                    self._backoff_until,
                )
                if self._cached_current_valid():
                    assert self.data is not None
                    return self.data
                raise UpdateFailed(
                    f"Kaufland blockiert Anfragen (HTTP 403/429): {err}"
                ) from err
            except (
                api.KauflandFlyerNotFoundError,
                api.KauflandStoreNotFoundError,
                api.KauflandRegionMismatchError,
            ) as err:
                self._consecutive_failures += 1
                backoff_minutes = min(120, max(15, self._consecutive_failures * 15))
                self._backoff_until = dt_util.now() + datetime.timedelta(
                    minutes=backoff_minutes
                )
                _LOGGER.warning(
                    "Kein passender Kaufland-Prospekt gefunden: %s. Nächster Versuch nach %d Minuten",
                    err,
                    backoff_minutes,
                )
                if self._cached_current_valid():
                    assert self.data is not None
                    return self.data
                raise UpdateFailed(
                    f"Kein passender Kaufland-Prospekt für {self.store_key}: {err}"
                ) from err
            except (api.KauflandConnectionError, api.KauflandError) as err:
                self._consecutive_failures += 1
                backoff_minutes = min(
                    1440, max(30, self._consecutive_failures * 60)
                )
                self._backoff_until = dt_util.now() + datetime.timedelta(
                    minutes=backoff_minutes
                )
                _LOGGER.warning(
                    "Kaufland-Daten konnten nicht geladen werden: %s. "
                    "Nächster Versuch nach %d Minuten",
                    err,
                    backoff_minutes,
                )
                if self._cached_current_valid():
                    assert self.data is not None
                    return self.data
                raise UpdateFailed(
                    f"Kaufland-Daten konnten nicht geladen werden: {err}"
                ) from err
            else:
                self._consecutive_failures = 0
                self._backoff_until = None
                self._last_success = dt_util.now()
                data["last_success"] = self._last_success.isoformat()
                self.current_url = str(data.get("leaflet_url") or self.current_url)
                self.store_name = str(data.get("store_name") or self.store_name)
                await self.store.async_save(data)
                self._async_update_device_url(self.current_url)
                return data
