"""Constants for the Kaufland Angebote integration."""

from __future__ import annotations

DOMAIN = "kaufland_angebote"

DEFAULT_NAME = "Kaufland Angebote"

#: Public overview page. The server-rendered HTML already contains every offer;
#: ``kloffer-week=current`` selects the current offer week.
OFFERS_URL = "https://filiale.kaufland.de/angebote/uebersicht.html"
OFFERS_PARAMS = {"kloffer-week": "current"}

CONF_CATEGORIES = "categories"
CONF_NAME = "name"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_CATEGORIES: list[str] = ["0001_TopArticle"]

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

#: Section ids of the offers page mapped to their German headline. Seasonal
#: sections come and go; categories found on the page are offered dynamically
#: in the options flow as well.
CATEGORIES: dict[str, str] = {
    "0001_TopArticle": "Topartikel",
    "0002_K-Card": "Kaufland Card XTRA",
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
    "112_Bester_Preis": "Ab Mo.: Deutschlands beste Preise",
    "135_Foodknueller": "Ab Mo.: Unsere Knüller",
    "177_Weihnachtsbacken": "Alles fürs Adventsbacken",
    "197_Kueche": "Alles für deine Küche",
    "226_NF_Weihnachten": "Weihnachtsfreude für dich und dein Zuhause",
    "281_XXL": "Große Packungen zum kleinen Preis",
    "294_Weihnachtsbaum": "Dein Baum zum Fest",
    "335_CSR": "10 Jahre Tierwohl-Programm",
    "375_Weihnachtssueßwaren": "Am 6.12. ist Nikolaus",
    "445_Samstagswerbung": "Unsere Preisknüller zum Wochenende",
    "557_Regio": "Genuss aus deiner Region",
    "671_Haushalt": "Praktische Helfer für deinen Haushalt",
    "708_Backshop": "Bäckerei",
    "711_Eigenmarken": "Unsere Eigenmarken: Preise auf die 1",
    "740_MultiBuy": "Ab Mo.: Mehr kaufen. Mehr sparen.",
    "764_K-Card_XTRA": "Ab Mo.: Jetzt sparen mit Kaufland Card XTRA",
    "766_K-Card_Xtra2": "Ab Do.: Jetzt sparen mit Kaufland Card XTRA",
    "767_MultiBuy2": "Ab Do.: Mehr kaufen. Mehr sparen.",
    "806_Foodknueller2": "Ab Do.: Unsere Knüller",
    "807_Frische": "Unsere Frische-Highlights",
    "810_Bester_Preis2": "Ab Do.: Deutschlands beste Preise",
    "816_K-Pop": "K-Pop Demon Hunters",
    "817_Bio2": "Kaufland: Hier ist Bio zu Hause",
}
