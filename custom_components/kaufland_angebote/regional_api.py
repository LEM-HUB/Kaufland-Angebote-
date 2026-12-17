"""Kaufland leaflet API client and pure parsers.

The leaflet viewer at leaflets.kaufland.com loads a flyer by its identifier
(for example ``DE_de_KDZ1_1980_D51-P``) from the public flyer API at
endpoints.leaflets.schwarz. This module resolves the matching flyer for a
calendar week, fetches its structured data and merges prices from the public
Kaufland offers overview page for the same store.
"""

from __future__ import annotations

import html as html_lib
import json
import logging
import random
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import aiohttp

from .const import (
    ATTR_BASE_PRICE,
    ATTR_CATEGORY,
    ATTR_PICTURE,
    ATTR_PRICE,
    ATTR_PRODUCT,
    FLYER_API_URL,
    LEAFLET_VIEW_URL,
    OFFERS_OVERVIEW_URL,
    STORE_PAGE_URL,
    USER_AGENTS,
)

_LOGGER = logging.getLogger(__name__)

_LEAFLET_HREF_RE = re.compile(
    r"(?:https://leaflets\.kaufland\.com)?/de-DE/"
    r"(DE_[A-Za-z]{2}_[A-Za-z0-9-]+_\d+_[A-Za-z0-9_-]+)/ar/(\d+)"
)
_IDENTIFIER_RE = re.compile(r"^DE_[A-Za-z]{2}_([^_]+)_(\d+)_(.+)$")
_WEEK_SUFFIX_RE = re.compile(r"(?:^|[-_])(?:D|WW)(\d{1,2})(?=[-_]|$)", re.IGNORECASE)
_SSR_ASSIGN_RE = re.compile(r"window\.SSR\[[^\]]+\]\s*=\s*")
_SCRIPT_RE = re.compile(r"<script[^>]*>(.*?)</script>", re.IGNORECASE | re.DOTALL)
_STORE_TITLE_RE = re.compile(
    r"<title[^>]*>\s*Dein\s+(Kaufland[^<|]+?)\s*\|\s*Kaufland", re.IGNORECASE | re.DOTALL
)


class KauflandError(Exception):
    """Base error for Kaufland requests and parsing."""


class KauflandConnectionError(KauflandError):
    """Network error or unexpected HTTP status."""


class KauflandAccessBlockedError(KauflandConnectionError):
    """Kaufland answered with HTTP 403 or 429."""


class KauflandNotFoundError(KauflandError):
    """A requested resource was not found (HTTP 404)."""


class KauflandStoreNotFoundError(KauflandNotFoundError):
    """The store number does not exist."""


class KauflandFlyerNotFoundError(KauflandNotFoundError):
    """No flyer exists for the requested identifier or calendar week."""


class KauflandRegionMismatchError(KauflandError):
    """The regional code does not belong to the given store."""


@dataclass(frozen=True)
class LeafletRef:
    """Reference to a Kaufland leaflet found on a store page."""

    identifier: str
    region_code: str
    store_number: str
    week: int | None

    @property
    def view_url(self) -> str:
        """Return the public leaflet viewer URL for page 1."""
        return LEAFLET_VIEW_URL.format(identifier=self.identifier)


def leaflet_week_for_date(day: date) -> int:
    """Return the Kaufland leaflet calendar week for a date.

    Kaufland weekly leaflets start on Sunday, one day before the ISO week
    Monday. On Sundays the upcoming ISO week is therefore the leaflet week.
    """
    if day.weekday() == 6:
        day = day + timedelta(days=1)
    return day.isocalendar().week


def normalize_whitespace(value: Any) -> str:
    """Unescape HTML entities and collapse all whitespace."""
    text = html_lib.unescape(str(value or ""))
    text = text.replace("\u2028", " ").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def parse_identifier(identifier: str) -> tuple[str, str, str] | None:
    """Split a flyer identifier into region code, store number and suffix."""
    match = _IDENTIFIER_RE.match(identifier.strip())
    if not match:
        return None
    return match.group(1), match.group(2), match.group(3)


def parse_week_from_identifier(identifier: str) -> int | None:
    """Extract the calendar week from a flyer identifier suffix.

    Handles suffixes such as ``D51-P``, ``D50``, ``WW53``, ``D46-OD`` and
    ``D51-InterI``.
    """
    parsed = parse_identifier(identifier)
    if parsed is None:
        return None
    suffix = parsed[2]
    match = _WEEK_SUFFIX_RE.search(suffix)
    if not match:
        return None
    week = int(match.group(1))
    return week if 1 <= week <= 53 else None


def build_identifier_candidates(
    region_code: str, store_number: str, week: int
) -> list[str]:
    """Build direct flyer identifier candidates for a calendar week.

    Kaufland uses the pattern ``DE_de_{region}_{store}_D{kw}`` and sometimes a
    variant suffix like ``-P``. The store page is the primary source; these
    candidates are only a fallback when the store page does not list the week.
    """
    regions = [region_code]
    upper = region_code.upper()
    if upper != region_code:
        regions.append(upper)

    candidates: list[str] = []
    seen: set[str] = set()
    for region in regions:
        week_strings = [f"{week:02d}", str(week)]
        for week_string in dict.fromkeys(week_strings):
            for suffix in (f"D{week_string}", f"D{week_string}-P"):
                identifier = f"DE_de_{region}_{store_number}_{suffix}"
                if identifier not in seen:
                    seen.add(identifier)
                    candidates.append(identifier)
    return candidates


def parse_leaflet_refs_from_store_page(html: str) -> list[LeafletRef]:
    """Extract all leaflet references from a Kaufland store page."""
    unescaped = html_lib.unescape(html)
    refs: list[LeafletRef] = []
    seen: set[tuple[str, str]] = set()
    for match in _LEAFLET_HREF_RE.finditer(unescaped):
        identifier = match.group(1)
        link_store = match.group(2)
        if (identifier, link_store) in seen:
            continue
        parsed = parse_identifier(identifier)
        if parsed is None:
            continue
        region_code, identifier_store, _suffix = parsed
        if identifier_store != link_store:
            continue
        seen.add((identifier, link_store))
        refs.append(
            LeafletRef(
                identifier=identifier,
                region_code=region_code,
                store_number=identifier_store,
                week=parse_week_from_identifier(identifier),
            )
        )
    return refs


def find_leaflet_for_week(
    refs: list[LeafletRef],
    region_code: str,
    store_number: str,
    week: int,
) -> LeafletRef | None:
    """Find the leaflet for a region, store and calendar week."""
    matches = [
        ref
        for ref in refs
        if ref.week == week
        and ref.store_number == store_number
        and ref.region_code.casefold() == region_code.casefold()
    ]
    if not matches:
        return None
    # Prefer the main "D{kw}" leaflet over weekly specials such as "WW{kw}".
    matches.sort(key=lambda ref: "WW" in ref.identifier.upper())
    return matches[0]


def parse_store_name(html: str) -> str | None:
    """Extract the store name from a Kaufland store page title."""
    match = _STORE_TITLE_RE.search(html)
    if not match:
        return None
    name = normalize_whitespace(match.group(1))
    return name or None


def parse_offers_overview(html: str) -> list[dict[str, Any]]:
    """Parse offer data from the server-rendered Kaufland offers overview.

    The page embeds the offers as ``window.SSR[...] = {...}``. Each offer
    carries its article number (``klNr``), price and category. Offers are
    returned as flat dictionaries with ``_category`` added.
    """
    offers: list[dict[str, Any]] = []
    for script_match in _SCRIPT_RE.finditer(html):
        body = script_match.group(1)
        if '"offerData"' not in body:
            continue
        marker = _SSR_ASSIGN_RE.search(body)
        if marker is None:
            continue
        payload_text = body[marker.end() :].strip().rstrip(";").strip()
        try:
            payload = json.loads(payload_text)
        except (TypeError, ValueError):
            _LOGGER.debug("Could not parse window.SSR offer payload")
            continue
        if not isinstance(payload, dict):
            continue
        props = payload.get("props")
        offer_data = props.get("offerData") if isinstance(props, dict) else None
        cycles = offer_data.get("cycles") if isinstance(offer_data, dict) else None
        if not isinstance(cycles, list):
            continue

        for cycle in cycles:
            if not isinstance(cycle, dict):
                continue
            for category in cycle.get("categories") or []:
                if not isinstance(category, dict):
                    continue
                category_name = normalize_whitespace(
                    category.get("displayName") or category.get("name") or ""
                )
                for offer in category.get("offers") or []:
                    if not isinstance(offer, dict):
                        continue
                    item = dict(offer)
                    if category_name:
                        item["_category"] = category_name
                    offers.append(item)
        if offers:
            break
    return offers


def index_offers_by_klNr(
    offers: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Index offers by their Kaufland article number (``klNr``)."""
    index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for offer in offers:
        if not isinstance(offer, dict):
            continue
        kl_nr = str(offer.get("klNr") or "").strip()
        if kl_nr:
            index[kl_nr].append(offer)
    return dict(index)


def format_euro(value: Any) -> str:
    """Format a numeric price or price string as a German euro amount."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        return f"{value:.2f} €".replace(".", ",")
    text = str(value).strip()
    if not text:
        return ""
    numeric = text.replace("€", "").replace(" ", "").replace(".", "").replace(",", ".")
    # Prices like "1.99" from the API contain a decimal point, not thousands.
    if text.count(",") == 0 and text.count(".") == 1:
        numeric = text.replace("€", "").replace(" ", "")
    try:
        amount = float(numeric)
    except ValueError:
        return text
    return f"{amount:.2f} €".replace(".", ",")


def _select_offer(
    candidates: list[dict[str, Any]],
    valid_from: str,
    valid_until: str,
) -> dict[str, Any] | None:
    """Pick the offer whose validity best matches the flyer."""
    if not candidates:
        return None
    if valid_from or valid_until:
        start = valid_from or "0000-00-00"
        end = valid_until or "9999-99-99"
        exact: list[dict[str, Any]] = []
        overlapping: list[dict[str, Any]] = []
        for offer in candidates:
            offer_from = str(offer.get("dateFrom") or offer.get("salesFrom") or "")
            offer_to = str(offer.get("dateTo") or offer.get("salesTo") or "")
            if not offer_from or not offer_to:
                continue
            if offer_from <= end and offer_to >= start:
                overlapping.append(offer)
                if (
                    (not valid_from or offer_from == valid_from)
                    and (not valid_until or offer_to == valid_until)
                ):
                    exact.append(offer)
        if exact:
            return exact[0]
        if overlapping:
            return overlapping[0]
    return candidates[0]


def parse_flyer_offers(
    flyer: dict[str, Any] | None,
    offer_index: dict[str, list[dict[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    """Build the offer list for one flyer, deduplicated by article number."""
    if not isinstance(flyer, dict):
        return []
    offer_index = offer_index or {}
    products = flyer.get("products")
    if not isinstance(products, dict):
        products = {}

    valid_from = normalize_whitespace(
        flyer.get("offerStartDate") or flyer.get("startDate") or ""
    )
    valid_until = normalize_whitespace(
        flyer.get("offerEndDate") or flyer.get("endDate") or ""
    )

    pages = flyer.get("pages")
    if not isinstance(pages, list):
        return []

    def page_order(page: dict[str, Any]) -> int:
        try:
            return int(page.get("number") or 0)
        except (TypeError, ValueError):
            return 0

    result: list[dict[str, Any]] = []
    seen: set[str] = set()

    for page in sorted(
        (item for item in pages if isinstance(item, dict)), key=page_order
    ):
        page_number = page.get("number")
        for link in page.get("links") or []:
            if not isinstance(link, dict) or link.get("displayType") != "product":
                continue

            details = link.get("productDetails")
            if not isinstance(details, dict):
                details = {}
            product_key = link.get("id")
            product = products.get(product_key) if isinstance(product_key, str) else None
            if not isinstance(product, dict):
                product = {}

            product_id = str(
                details.get("productId") or product.get("productId") or ""
            ).strip()
            dedupe_key = product_id or str(product_key or "").strip()
            if not dedupe_key or dedupe_key in seen:
                continue
            seen.add(dedupe_key)

            candidates = offer_index.get(product_id, []) if product_id else []
            offer = _select_offer(candidates, valid_from, valid_until) if candidates else None
            if offer is None and candidates:
                offer = candidates[0]
            offer_data = offer or {}

            title = normalize_whitespace(
                product.get("title")
                or details.get("title")
                or link.get("title")
                or offer_data.get("detailTitle")
                or ""
            )
            if not title:
                continue

            price = format_euro(offer_data.get("formattedPrice")) or format_euro(
                offer_data.get("price")
            )
            old_price = format_euro(offer_data.get("formattedOldPrice"))
            discount_value = offer_data.get("discount")
            try:
                discount = (
                    int(discount_value) if discount_value is not None else None
                )
            except (TypeError, ValueError):
                discount = None

            unit = normalize_whitespace(offer_data.get("unit") or "")
            raw_base_price = normalize_whitespace(
                offer_data.get("formattedBasePrice")
                or offer_data.get("basePrice")
                or ""
            )
            description = normalize_whitespace(
                offer_data.get("detailDescription") or ""
            )
            base_price = " · ".join(part for part in (unit, raw_base_price) if part)
            picture = normalize_whitespace(
                product.get("image") or offer_data.get("listImage") or ""
            )
            category = (
                normalize_whitespace(offer_data.get("_category") or "") or "Prospekt"
            )
            brand = normalize_whitespace(offer_data.get("brand") or "")

            item: dict[str, Any] = {
                ATTR_PRODUCT: title,
                "title": title,
                ATTR_PRICE: price,
                "old_price": old_price,
                "regular_price": old_price,
                "discount": discount,
                "discount_percent": discount,
                ATTR_BASE_PRICE: base_price,
                "description": description,
                "unit": unit,
                ATTR_PICTURE: picture,
                "image": picture,
                ATTR_CATEGORY: category,
                "product_id": product_id,
                "valid_from": valid_from,
                "valid_until": valid_until,
                "page": page_number,
            }
            if brand:
                item[ATTR_BRAND] = brand
            result.append(item)

    return result


def _browser_headers(
    accept: str,
    *,
    referer: str | None = None,
    origin: str | None = None,
) -> dict[str, str]:
    """Return browser-like request headers."""
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": accept,
        "Accept-Language": "de-DE,de;q=0.9,en;q=0.7",
        "DNT": "1",
        "Cache-Control": "no-cache",
    }
    if referer:
        headers["Referer"] = referer
    if origin:
        headers["Origin"] = origin
    return headers


def _raise_for_status(status: int, url: str) -> None:
    """Translate an HTTP status code into a Kaufland error."""
    if status in (403, 429):
        raise KauflandAccessBlockedError(f"Zugriff blockiert (HTTP {status}) für {url}")
    if status == 404:
        raise KauflandNotFoundError(f"Nicht gefunden (HTTP 404): {url}")
    if status != 200:
        raise KauflandConnectionError(f"Unerwarteter HTTP-Status {status} für {url}")


async def _request_text(
    session: aiohttp.ClientSession,
    url: str,
    *,
    params: dict[str, str] | None = None,
    accept: str = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    referer: str | None = None,
    origin: str | None = None,
    timeout: int = 30,
) -> str:
    """Fetch a text resource with consistent error handling."""
    headers = _browser_headers(accept, referer=referer, origin=origin)
    try:
        async with session.get(
            url,
            params=params,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as response:
            _raise_for_status(response.status, url)
            return await response.text()
    except KauflandError:
        raise
    except (aiohttp.ClientError, TimeoutError) as err:
        raise KauflandConnectionError(f"Verbindungsfehler für {url}: {err}") from err


async def _request_json(
    session: aiohttp.ClientSession,
    url: str,
    *,
    params: dict[str, str] | None = None,
    referer: str | None = None,
    origin: str | None = None,
    timeout: int = 30,
) -> Any:
    """Fetch a JSON resource with consistent error handling."""
    headers = _browser_headers(
        "application/json, text/plain, */*", referer=referer, origin=origin
    )
    try:
        async with session.get(
            url,
            params=params,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as response:
            _raise_for_status(response.status, url)
            try:
                return await response.json(content_type=None)
            except (TypeError, ValueError) as err:
                raise KauflandConnectionError(
                    f"Ungültige JSON-Antwort von {url}"
                ) from err
    except KauflandError:
        raise
    except (aiohttp.ClientError, TimeoutError) as err:
        raise KauflandConnectionError(f"Verbindungsfehler für {url}: {err}") from err


async def async_fetch_store_page(
    session: aiohttp.ClientSession, store_number: str
) -> str:
    """Fetch the public Kaufland store page for a store number."""
    url = STORE_PAGE_URL.format(store_number=store_number)
    try:
        return await _request_text(
            session,
            url,
            referer="https://filiale.kaufland.de/",
            timeout=45,
        )
    except KauflandNotFoundError as err:
        raise KauflandStoreNotFoundError(
            f"Filiale {store_number} wurde nicht gefunden"
        ) from err


async def async_fetch_flyer(
    session: aiohttp.ClientSession, identifier: str
) -> dict[str, Any]:
    """Fetch structured flyer data for a flyer identifier."""
    try:
        payload = await _request_json(
            session,
            FLYER_API_URL,
            params={"flyer_identifier": identifier},
            referer="https://leaflets.kaufland.com/",
            origin="https://leaflets.kaufland.com",
            timeout=45,
        )
    except KauflandNotFoundError as err:
        raise KauflandFlyerNotFoundError(
            f"Kein Prospekt für {identifier} gefunden"
        ) from err

    if (
        not isinstance(payload, dict)
        or not payload.get("success")
        or not isinstance(payload.get("flyer"), dict)
    ):
        raise KauflandFlyerNotFoundError(
            f"Ungültige oder leere Prospektdaten für {identifier}"
        )
    return payload


async def async_fetch_offers_overview(
    session: aiohttp.ClientSession, store_number: str
) -> str:
    """Fetch the public offers overview page for a store."""
    return await _request_text(
        session,
        OFFERS_OVERVIEW_URL,
        params={"storeName": f"DE{store_number}"},
        referer="https://filiale.kaufland.de/",
        timeout=60,
    )


async def async_validate_store(
    session: aiohttp.ClientSession,
    region_code: str,
    store_number: str,
    week: int,
) -> None:
    """Validate region/store and make sure a flyer exists for the week.

    Raises:
        KauflandStoreNotFoundError: store page has no leaflet for the store.
        KauflandRegionMismatchError: store exists, but region code differs.
        KauflandFlyerNotFoundError: no flyer for the requested week.
        KauflandConnectionError: network or blocked error.
    """
    html = await async_fetch_store_page(session, store_number)
    refs = parse_leaflet_refs_from_store_page(html)
    store_refs = [ref for ref in refs if ref.store_number == store_number]
    if not store_refs:
        raise KauflandStoreNotFoundError(
            f"Filiale {store_number} wurde auf der Kaufland-Filialseite nicht gefunden"
        )
    if not any(
        ref.region_code.casefold() == region_code.casefold() for ref in store_refs
    ):
        regions = sorted({ref.region_code for ref in store_refs})
        raise KauflandRegionMismatchError(
            f"Regionalcode {region_code} passt nicht zu Filiale {store_number} "
            f"(gefunden: {', '.join(regions)})"
        )

    ref = find_leaflet_for_week(refs, region_code, store_number, week)
    if ref is not None:
        try:
            await async_fetch_flyer(session, ref.identifier)
            return
        except KauflandFlyerNotFoundError:
            _LOGGER.debug("Store page flyer %s is not available", ref.identifier)

    for candidate in build_identifier_candidates(region_code, store_number, week):
        if ref is not None and candidate == ref.identifier:
            continue
        try:
            await async_fetch_flyer(session, candidate)
            return
        except KauflandFlyerNotFoundError:
            continue

    raise KauflandFlyerNotFoundError(
        f"Kein Prospekt für {region_code}/{store_number} in KW {week} gefunden"
    )

