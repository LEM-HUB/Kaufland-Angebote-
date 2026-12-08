"""Constants for the Kaufland Angebote integration."""

from __future__ import annotations

from collections.abc import Collection

DOMAIN = "kaufland_angebote"

DEFAULT_NAME = "Kaufland Angebote"

#: Public overview page. The server-rendered HTML already contains every offer;
#: ``kloffer-week=current`` selects the current offer week.
OFFERS_URL = "https://filiale.kaufland.de/angebote/uebersicht.html"
OFFERS_PARAMS = {"kloffer-week": "current"}

CONF_CATEGORIES = "categories"
CONF_NAME = "name"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_SCAN_INTERVAL_HOURS = 3
MIN_SCAN_INTERVAL_HOURS = 1
MAX_SCAN_INTERVAL_HOURS = 24

REQUEST_TIMEOUT = 60

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.5",
}

#: Section ids of the offers page mapped to their German headline. Only the
#: regular assortment categories are offered: the promotional and seasonal
#: sections change every week and would make the sensor attributes far larger
#: than the recorder can store.
CATEGORIES: dict[str, str] = {
    "02_Obst__Gemuese__Pflanzen": "Obst, Gemüse, Pflanzen",
    "01_Fleisch__Gefluegel__Wurst": "Fleisch, Geflügel, Wurst",
    "01a_Frischer_Fisch": "Fisch",
    "03_Molkereiprodukte__Fette": "Molkereiprodukte, Fette",
    "04_Tiefkuehlkost": "Tiefkühlkost",
    "05_Feinkost__Konserven": "Feinkost, Konserven",
    "06_Grundnahrungsmittel": "Grundnahrungsmittel",
    "07_Kaffee__Tee__Suesswaren__Knabberartikel": (
        "Kaffee, Tee, Süßwaren, Knabberartikel"
    ),
    "08_Getraenke__Spirituosen": "Getränke, Spirituosen",
    "09_Drogerie__Tiernahrung": "Drogerie, Tiernahrung",
    "10_Elektro__Buero__Medien": "Elektro, Büro, Medien",
    "11_Heim__Haus": "Heim, Haus",
    "12_Bekleidung__Auto__Freizeit__Spiel": "Bekleidung, Auto, Freizeit, Spiel",
}

#: Every regular category is selected by default.
DEFAULT_CATEGORIES: list[str] = list(CATEGORIES)


def normalize_categories(values: object) -> list[str]:
    """Return the configured categories that are still offered.

    Entries saved by earlier versions may contain sections that are no longer
    selectable (promotional or seasonal sections); those are dropped. Without
    any remaining category every regular category is used.
    """
    if isinstance(values, (str, bytes)) or not isinstance(values, Collection):
        return list(DEFAULT_CATEGORIES)
    selected = [
        value for value in values if isinstance(value, str) and value in CATEGORIES
    ]
    return selected or list(DEFAULT_CATEGORIES)
