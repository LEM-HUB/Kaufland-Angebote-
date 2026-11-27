"""Parse the Kaufland offers overview page into structured offers."""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from typing import Any

from bs4 import BeautifulSoup, Tag

_WHITESPACE = re.compile(r"\s+")
_PRICE_RE = re.compile(r"\d+(?:[.,]\d{1,2})?")
_PERCENT_RE = re.compile(r"-?\d+")
_DATE_RE = re.compile(r"(\d{1,2})\.\s*(\d{1,2})\.")

_SECTION_SELECTOR = "div.k-product-section"
_TILE_SELECTOR = "div.k-grid__item"


def _iso(value: date | None) -> str | None:
    """Return an ISO date string."""
    return value.isoformat() if value else None


@dataclass(slots=True)
class KauflandOffer:
    """A single offer of the Kaufland offers page."""

    product: str
    price: float
    category: str
    category_id: str
    base_price: str = ""
    picture_link: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    old_price: float | None = None
    discount: int | None = None
    unit: str = ""
    xtra_price: float | None = None
    article_id: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return the offer as sensor attribute dict."""
        return {
            "product": self.product,
            "price": self.price,
            "base_price": self.base_price,
            "picture_link": self.picture_link,
            "valid_until": _iso(self.valid_until),
            "category": self.category,
            "valid_from": _iso(self.valid_from),
            "old_price": self.old_price,
            "discount": self.discount,
            "unit": self.unit,
            "xtra_price": self.xtra_price,
            "article_id": self.article_id,
        }


@dataclass(slots=True)
class KauflandOffersData:
    """Result of one offers page fetch."""

    offers: list[KauflandOffer]
    categories: dict[str, str]
    section_count: int

    @property
    def valid_until(self) -> date | None:
        """Return the latest validity date of all offers."""
        dates = [offer.valid_until for offer in self.offers if offer.valid_until]
        return max(dates) if dates else None

    @property
    def category_labels(self) -> list[str]:
        """Return the labels of the categories that contain offers."""
        labels: dict[str, str] = {}
        for offer in self.offers:
            labels.setdefault(offer.category_id, offer.category)
        return list(labels.values())


def _text(node: Tag | None) -> str:
    """Return normalized text of a tag."""
    if node is None:
        return ""
    return _WHITESPACE.sub(" ", node.get_text(" ", strip=True)).strip()


def _to_float(node: Tag | None) -> float | None:
    """Extract a price like ``1.19`` from a price tag."""
    match = _PRICE_RE.search(_text(node))
    if match is None:
        return None
    return float(match.group().replace(",", "."))


def _clean_base_price(node: Tag | None) -> str:
    """Return the base price text without wrapping parentheses or footnotes."""
    text = _text(node).rstrip("*").strip()
    if (
        text.startswith("(")
        and text.endswith(")")
        and text.count("(") == 1
        and text.count(")") == 1
    ):
        text = text[1:-1].strip()
    return text


def _build_date(day: int, month: int, reference: date) -> date | None:
    """Build a date, choosing the year closest to the reference day."""
    candidates: list[date] = []
    for year in (reference.year - 1, reference.year, reference.year + 1):
        try:
            candidates.append(date(year, month, day))
        except ValueError:
            continue
    if not candidates:
        return None
    return min(candidates, key=lambda candidate: abs((candidate - reference).days))


def _parse_validity(text: str, reference: date) -> tuple[date | None, date | None]:
    """Parse headlines like ``Gültig vom 23.11. bis 28.11.`` or ``Gültig am 27.11.``."""
    matches = _DATE_RE.findall(text)
    if not matches:
        return None, None

    dates = [
        value
        for value in (
            _build_date(int(day), int(month), reference) for day, month in matches[:2]
        )
        if value is not None
    ]
    if not dates:
        return None, None
    if len(dates) == 1:
        return dates[0], dates[0]

    start, end = dates
    if end < start:
        try:
            end = end.replace(year=end.year + 1)
        except ValueError:
            pass
    return start, end


def _section_title(section: Tag) -> str:
    """Return the headline of a product section."""
    headline = section.select_one(".k-product-section__headline")
    if headline is None:
        return ""
    heading = headline.select_one("h2")
    if heading is None:
        heading = headline.select_one("h1")
    if heading is None:
        heading = headline
    return _text(heading)


def _parse_tile(
    tile: Tag,
    category_id: str,
    category: str,
    valid_from: date | None,
    valid_until: date | None,
) -> KauflandOffer | None:
    """Parse a single product tile."""
    normal_tag = tile.select_one(".k-product-tile__pricetags-normal .k-price-tag")
    loyalty_tag = tile.select_one(".k-product-tile__pricetags-loyalty .k-price-tag")

    price = _to_float(normal_tag.select_one(".k-price-tag__price")) if normal_tag else None
    xtra_price = (
        _to_float(loyalty_tag.select_one(".k-price-tag__price")) if loyalty_tag else None
    )
    if price is None and xtra_price is None:
        return None

    primary_tag = normal_tag if price is not None else loyalty_tag
    old_price = None
    discount = None
    if primary_tag is not None:
        old_price = _to_float(primary_tag.select_one(".k-price-tag__old-price-line-through"))
        percent = _PERCENT_RE.search(_text(primary_tag.select_one(".k-price-tag__discount")))
        if percent is not None:
            discount = int(percent.group())

    brand = _text(tile.select_one(".k-product-tile__title"))
    name = _text(tile.select_one(".k-product-tile__subtitle"))
    product = f"{brand} {name}".strip() if name else brand
    if not product:
        return None

    picture_link = None
    article_id = None
    image = tile.select_one("img.k-product-tile__main-image")
    if image is not None:
        source = image.get("src")
        if not source:
            source = image.get("data-src")
        if isinstance(source, str) and source.startswith("http"):
            picture_link = source.split("?")[0]
            article_id = picture_link.rsplit("/", 1)[-1] or None

    return KauflandOffer(
        product=product,
        price=price if price is not None else xtra_price,  # type: ignore[arg-type]
        category=category,
        category_id=category_id,
        base_price=_clean_base_price(tile.select_one(".k-product-tile__base-price")),
        picture_link=picture_link,
        valid_from=valid_from,
        valid_until=valid_until,
        old_price=old_price,
        discount=discount,
        unit=_text(tile.select_one(".k-product-tile__unit-price")),
        xtra_price=xtra_price,
        article_id=article_id,
    )


def parse_offers(
    html: str | bytes,
    categories: Collection[str] | None = None,
    today: date | None = None,
) -> KauflandOffersData:
    """Parse the offers overview page.

    ``categories`` holds section ids to include; an empty collection includes
    every category.
    """
    soup = BeautifulSoup(html, "html.parser")
    reference = today or date.today()
    selected = set(categories or ())
    offers: list[KauflandOffer] = []
    labels: dict[str, str] = {}
    seen: set[tuple[str, str, float | None]] = set()
    section_count = 0

    for section in soup.select(_SECTION_SELECTOR):
        raw_id = section.get("id") or ""
        category_id = raw_id[4:] if raw_id.startswith("cat_") else raw_id
        if not category_id:
            continue
        section_count += 1
        category = _section_title(section) or category_id
        labels.setdefault(category_id, category)

        if selected and category_id not in selected:
            continue

        valid_from, valid_until = _parse_validity(
            _text(section.select_one(".k-product-section__subheadline")), reference
        )

        for tile in section.select(_TILE_SELECTOR):
            offer = _parse_tile(tile, category_id, category, valid_from, valid_until)
            if offer is None:
                continue
            key = (offer.category_id, offer.product, offer.price)
            if key in seen:
                continue
            seen.add(key)
            offers.append(offer)

    return KauflandOffersData(
        offers=offers, categories=labels, section_count=section_count
    )
