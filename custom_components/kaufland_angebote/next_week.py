"""Parse the Kaufland offers overview page into the upcoming week's offers.

The page is rendered by Adobe Experience Manager and embeds its complete offer
data as JSON in a ``window.SSR['<id>'] = {...}`` assignment. That payload holds
every offer section with machine-readable validity dates, so no HTML scraping is
needed:

* ``props.weekData.currentWeekDates`` / ``nextWeekData.nextWeekDates``
* ``props.offerData.cycles[].categories[].offers[]`` with ``salesFrom`` and
  ``salesTo`` per offer.

Asking the page for ``kloffer-week=next`` fills the ``Vorwerbung`` section
("Nächste Woche") with the full preview of the upcoming week.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from html import unescape
from typing import Any

_SSR_RE = re.compile(r"window\.SSR\[[^\]]*\]\s*=\s*")
#: ``&#x2028;``/``&#x2029;`` are line separators inside titles and subtitles.
_LINE_SEPARATORS = re.compile(r"[\u2028\u2029]+")
_WHITESPACE = re.compile(r"\s+")
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d{1,2})?")

_NEXT_WEEK_SECTION = "vorwerbung"
_NEXT_WEEK_LABELS = ("nächste woche", "naechste woche")


class NextWeekParserError(Exception):
    """Raised when the offers page cannot be understood."""


@dataclass(slots=True)
class NextWeekOffer:
    """A single offer of the upcoming week."""

    product: str
    price: float | None
    category: str
    category_id: str
    valid_from: date | None = None
    valid_until: date | None = None
    brand: str = ""
    title: str = ""
    base_price: str = ""
    unit: str = ""
    old_price: float | None = None
    discount: int | None = None
    xtra_price: float | None = None
    picture_link: str | None = None
    article_id: str | None = None
    offer_id: str | None = None
    label: str | None = None
    description: str = ""

    def as_dict(self) -> dict[str, Any]:
        """Return the offer as sensor attribute dict."""
        return {
            "product": self.product,
            "brand": self.brand,
            "title": self.title,
            "price": self.price,
            "old_price": self.old_price,
            "discount": self.discount,
            "base_price": self.base_price,
            "unit": self.unit,
            "picture_link": self.picture_link,
            "valid_from": _iso(self.valid_from),
            "valid_until": _iso(self.valid_until),
            "xtra_price": self.xtra_price,
            "article_id": self.article_id,
            "offer_id": self.offer_id,
            "label": self.label,
            "category": self.category,
            "category_id": self.category_id,
            "description": self.description,
        }


@dataclass(slots=True)
class NextWeekOffersData:
    """Result of one offers page fetch."""

    offers: list[NextWeekOffer]
    categories: dict[str, str]
    section_count: int
    week_dates: list[date]

    @property
    def valid_from(self) -> date | None:
        """Return the earliest start of the included offers."""
        dates = [offer.valid_from for offer in self.offers if offer.valid_from]
        if dates:
            return min(dates)
        return min(self.week_dates) if self.week_dates else None

    @property
    def valid_until(self) -> date | None:
        """Return the latest end of the included offers."""
        dates = [offer.valid_until for offer in self.offers if offer.valid_until]
        if dates:
            return max(dates)
        return max(self.week_dates) if self.week_dates else None

    @property
    def category_labels(self) -> list[str]:
        """Return the labels of the sections that contain next week's offers."""
        labels: dict[str, str] = {}
        for offer in self.offers:
            labels.setdefault(offer.category_id, offer.category)
        return list(labels.values())


def _iso(value: date | None) -> str | None:
    """Return an ISO date string."""
    return value.isoformat() if value else None


def _clean(value: Any) -> str:
    """Return normalized, unescaped text."""
    if not isinstance(value, str):
        return ""
    text = unescape(value)
    text = _LINE_SEPARATORS.sub(" ", text)
    return _WHITESPACE.sub(" ", text).strip()


def _to_float(value: Any) -> float | None:
    """Extract the first number of a price string like ``UVP 12.49``."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    match = _NUMBER_RE.search(_clean(value))
    if match is None:
        return None
    try:
        return float(match.group().replace(",", "."))
    except ValueError:
        return None


def _to_date(value: Any) -> date | None:
    """Parse an ISO date string."""
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _json_object_at(text: str, start: int) -> str | None:
    """Return the JSON object starting at ``start`` by matching its braces."""
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None


def _extract_props(html: str) -> dict[str, Any]:
    """Return the ``props`` of the page's offer component."""
    for match in _SSR_RE.finditer(html):
        raw = _json_object_at(html, match.end())
        if raw is None:
            continue
        try:
            payload = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(payload, dict):
            continue
        props = payload.get("props")
        if isinstance(props, dict) and "offerData" in props:
            return props
    raise NextWeekParserError(
        "Auf der Kaufland-Angebotsseite wurden keine Angebotsdaten gefunden. "
        "Möglicherweise hat sich der Seitenaufbau geändert."
    )


def _categories(props: dict[str, Any]) -> list[dict[str, Any]]:
    """Return every offer category of the page."""
    offer_data = props.get("offerData")
    if not isinstance(offer_data, dict):
        return []
    categories: list[dict[str, Any]] = []
    cycles = offer_data.get("cycles")
    if not isinstance(cycles, list):
        return categories
    for cycle in cycles:
        if not isinstance(cycle, dict):
            continue
        entries = cycle.get("categories")
        if not isinstance(entries, list):
            continue
        categories.extend(entry for entry in entries if isinstance(entry, dict))
    return categories


def _week_dates(props: dict[str, Any]) -> list[date]:
    """Return the dates of the upcoming offer week."""
    week = props.get("weekData")
    if not isinstance(week, dict):
        return []
    raw = week.get("nextWeekDates")
    if not isinstance(raw, list):
        return []
    return [parsed for value in raw if (parsed := _to_date(value))]


def _is_announced_section(category: dict[str, Any]) -> bool:
    """Return whether a section is the page's preview of the next week."""
    name = str(category.get("name", "")).strip().lower()
    if name == _NEXT_WEEK_SECTION:
        return True
    display = _clean(category.get("displayName")).lower()
    return display.startswith(_NEXT_WEEK_LABELS)


def _build_offer(
    offer: dict[str, Any], category: dict[str, Any]
) -> NextWeekOffer | None:
    """Convert one payload entry into a ``NextWeekOffer``."""
    subtitle = _clean(offer.get("subtitle"))
    brand = _clean(offer.get("title"))
    if not brand and not subtitle:
        return None

    detail_title = _clean(offer.get("detailTitle"))
    product = f"{brand} {subtitle}".strip() if subtitle else brand or detail_title
    price = _to_float(offer.get("price"))
    old_price = _to_float(offer.get("formattedOldPrice"))
    discount_value = offer.get("discount")
    discount: int | None = None
    if isinstance(discount_value, (int, float)) and not isinstance(discount_value, bool):
        discount = int(discount_value) or None

    xtra_price = None
    loyalty = offer.get("loyaltyDiscount")
    if isinstance(loyalty, (int, float)) and not isinstance(loyalty, bool) and loyalty:
        xtra_price = _to_float(offer.get("loyaltyFormattedPrice"))

    base_price = _clean(offer.get("basePrice"))
    if base_price.startswith("(") and base_price.endswith(")"):
        base_price = base_price[1:-1].strip()

    article_id = offer.get("klNr")
    label = offer.get("label")
    offer_id = offer.get("offerId")

    return NextWeekOffer(
        product=product,
        price=price,
        category=_clean(category.get("displayName")) or _clean(category.get("name")),
        category_id=_clean(category.get("name")),
        valid_from=_to_date(offer.get("salesFrom")),
        valid_until=_to_date(offer.get("salesTo")),
        brand=brand,
        title=subtitle,
        base_price=base_price,
        unit=_clean(offer.get("unit")),
        old_price=old_price,
        discount=discount,
        xtra_price=xtra_price,
        picture_link=offer.get("listImage") if isinstance(offer.get("listImage"), str) else None,
        article_id=str(article_id) if article_id else None,
        offer_id=str(offer_id) if offer_id else None,
        label=label if isinstance(label, str) else None,
        description=_clean(offer.get("detailDescription")),
    )


def parse_next_week_offers(
    page: str | bytes, today: date | None = None
) -> NextWeekOffersData:
    """Parse the offers page and return the upcoming week's offers."""
    if isinstance(page, bytes):
        html = page.decode("utf-8", errors="replace")
    else:
        html = page

    props = _extract_props(html)
    week_dates = _week_dates(props)
    next_dates = set(week_dates)
    reference = today or date.today()

    categories = _categories(props)
    if not categories:
        raise NextWeekParserError(
            "Auf der Kaufland-Angebotsseite wurden keine Angebotsbereiche "
            "gefunden. Möglicherweise hat sich der Seitenaufbau geändert."
        )

    sections: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for category in categories:
        entries = category.get("offers")
        if not isinstance(entries, list):
            continue
        found = [entry for entry in entries if isinstance(entry, dict)]
        if found:
            sections.append((category, found))

    # The page's "Nächste Woche" section is the single source for the upcoming
    # week. Reading only that section keeps products that the page repeats in
    # other sections (Kaufland Card XTRA, seasonal and campaign pages, the same
    # product in several categories) out of the sensor, so no offer is listed
    # twice. Offers of that section that have already expired are skipped in
    # case the page still serves the previous week.
    announced = [
        (
            category,
            [
                entry
                for entry in entries
                if (_to_date(entry.get("salesTo")) or reference) >= reference
            ],
        )
        for category, entries in sections
        if _is_announced_section(category)
    ]

    if any(entries for _, entries in announced):
        selected = announced
    elif next_dates:
        # Fallback when that section is missing or empty: use the dates the page
        # reports for the upcoming week.
        selected = [
            (
                category,
                [
                    entry
                    for entry in entries
                    if _to_date(entry.get("salesFrom")) in next_dates
                ],
            )
            for category, entries in sections
        ]
    else:
        # Last fallback for a page without the section and without week dates.
        selected = [
            (
                category,
                [
                    entry
                    for entry in entries
                    if (_to_date(entry.get("salesFrom")) or reference) > reference
                ],
            )
            for category, entries in sections
        ]

    offers: list[NextWeekOffer] = []
    labels: dict[str, str] = {}
    seen: set[str] = set()

    for category, relevant in selected:
        if not relevant:
            continue
        labels.setdefault(
            _clean(category.get("name")),
            _clean(category.get("displayName")) or _clean(category.get("name")),
        )
        for entry in relevant:
            offer = _build_offer(entry, category)
            if offer is None:
                continue
            key = offer.offer_id or f"{offer.product}|{offer.price}|{offer.unit}"
            if key in seen:
                continue
            seen.add(key)
            offers.append(offer)

    return NextWeekOffersData(
        offers=offers,
        categories=labels,
        section_count=len(sections),
        week_dates=week_dates,
    )
