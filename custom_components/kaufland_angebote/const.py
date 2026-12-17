"""Constants for the Kaufland Angebote integration."""

from __future__ import annotations

from collections.abc import Collection

DOMAIN = "kaufland_angebote"

DEFAULT_NAME = "Kaufland Angebote"

MANUFACTURER = "Kaufland"

ATTRIBUTION = "Daten von kaufland.de (inoffiziell)"
REGIONAL_ATTRIBUTION = (
    "Daten von Kaufland (leaflets.kaufland.com / filiale.kaufland.de, inoffiziell)"
)

#: Public overview page. The server-rendered HTML already contains every offer;
#: ``kloffer-week=current`` selects the current offer week.
OFFERS_URL = "https://filiale.kaufland.de/angebote/uebersicht.html"
OFFERS_PARAMS = {"kloffer-week": "current"}
#: ``kloffer-week=next`` renders the upcoming offer week ("Nächste Woche").
NEXT_WEEK_PARAMS = {"kloffer-week": "next"}

#: Public endpoints for the regional leaflet (flyer) of a store.
LEAFLET_VIEW_URL = (
    "https://leaflets.kaufland.com/de-DE/{identifier}/view/flyer/page/1"
)
FLYER_API_URL = "https://endpoints.leaflets.schwarz/v4/flyer"
STORE_PAGE_URL = (
    "https://filiale.kaufland.de/service/filiale.storeName=DE{store_number}.html"
)
OFFERS_OVERVIEW_URL = OFFERS_URL
#: Public leaflets page used in the config flow help text.
LEAFLETS_PAGE_URL = "https://filiale.kaufland.de/prospekte.html?catalog="

CONF_CATEGORIES = "categories"
CONF_NAME = "name"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_NEXT_WEEK = "next_week"
CONF_REGION_CODE = "region_code"
CONF_STORE_NUMBER = "store_number"
CONF_PRODUCT_FILTERS = "product_filters"

DEFAULT_SCAN_INTERVAL_HOURS = 3
MIN_SCAN_INTERVAL_HOURS = 1
MAX_SCAN_INTERVAL_HOURS = 24

REQUEST_TIMEOUT = 60

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

USER_AGENTS = [
    USER_AGENT,
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:133.0) Gecko/20100101 Firefox/133.0",
]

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

#: Sensor attribute names of the regional flyer sensors.
ATTR_DISCOUNTS = "discounts"
ATTR_PRODUCT = "product"
ATTR_PRICE = "price"
ATTR_BASE_PRICE = "base_price"
ATTR_PICTURE = "picture_link"
ATTR_CATEGORY = "category"
ATTR_BRAND = "brand"
ATTR_VALID_UNTIL = "valid_until"
ATTR_LEAFLET_URL = "leaflet_url"
ATTR_CALENDAR_WEEK = "calendar_week"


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
