<p align="center">
  <img src="custom_components/kaufland_angebote/brand/icon@2x.png" alt="Logo der Integration Kaufland Angebote" width="180">
</p>

# Kaufland Angebote für Home Assistant

Inoffizielle Home-Assistant-Integration, die die Angebote aus der öffentlichen
Übersicht auf
[filiale.kaufland.de](https://filiale.kaufland.de/angebote/uebersicht.html)
einliest und als Sensoren bereitstellt.

Die Integration deckt drei Quellen ab:

* **Bundesweite Angebote** der aktuellen Woche als ein Sensor mit Produkten und
  Preisen,
* **Bundesweite Angebote der darauffolgenden Woche** als eigener Sensor
  (abschaltbar),
* **Regionaler Prospekt einer Filiale** mit drei Wochen-Sensoren (aktuell,
  nächste Woche, Vorschau), Produktfiltern und einem Button zum manuellen
  Aktualisieren (optional, sobald Regionalcode und Filialnummer eingetragen
  sind).

Die Funktionen der früheren Einzel-Integrationen
[Kaufland-Angebote-next-week](https://github.com/LEM-HUB/Kaufland-Angebote-next-week)
und
[Kaufland-Angebote-Regional](https://github.com/LEM-HUB/Kaufland-Angebote-Regional)
sind hier enthalten.

Die Integration ist für aktuelle Home-Assistant-Versionen (2025.x / 2026.x)
geschrieben: Einrichtung komplett über die Oberfläche, `DataUpdateCoordinator`,
`runtime_data`, Geräte-Registry und Options-Flow.

## Installation

### Über HACS

1. HACS → Integrationen → Drei-Punkte-Menü → **Benutzerdefinierte Repositories**
2. Repository-URL `https://github.com/LEM-HUB/Kaufland-Angebote-` hinzufügen,
   Kategorie **Integration**
3. „Kaufland Angebote“ installieren und Home Assistant neu starten

### Manuell

Den Ordner `custom_components/kaufland_angebote` nach
`config/custom_components/kaufland_angebote` kopieren und Home Assistant neu
starten.

## Einrichtung

**Einstellungen → Geräte & Dienste → Integration hinzufügen → Kaufland Angebote**

| Feld | Bedeutung |
| --- | --- |
| Name | Name des Sensors/Geräts, z. B. `Kaufland Angebote` |
| Kategorien | Reguläre Hauptkategorien der Angebotsseite (Standard: alle dreizehn). Mehrfachauswahl; ohne Auswahl gelten ebenfalls alle dreizehn |
| Aktualisierungsintervall | Abrufintervall in Stunden (1–24, Standard 3) |
| Bundesweite Angebote der nächsten Woche | Schalter für den Sensor mit den bundesweiten Angeboten der kommenden Woche (Standard: an); regionale Angebote sind nicht enthalten |
| Regionalcode (optional) | Regionalcode der Filiale, z. B. `KDZ1` |
| Filialnummer (optional) | Filialnummer der Filiale, z. B. `1980` |

Über **Konfigurieren** an der Integration lassen sich alle Werte jederzeit
ändern; der Eintrag wird danach automatisch neu geladen. Wird ein Sensor nicht
mehr benötigt (nächste Woche ausgeschaltet, Filiale entfernt, Produktfilter
gelöscht), entfernt die Integration die zugehörige Entität aus der
Entitätsregistrierung.

Wählbar sind nur die dreizehn regulären Hauptkategorien:

* Obst, Gemüse, Pflanzen
* Fleisch, Geflügel, Wurst
* Fisch
* Molkereiprodukte, Fette
* Tiefkühlkost
* Feinkost, Konserven
* Grundnahrungsmittel
* Kaffee, Tee, Süßwaren, Knabberartikel
* Getränke, Spirituosen
* Drogerie, Tiernahrung
* Elektro, Büro, Medien
* Heim, Haus
* Bekleidung, Auto, Freizeit, Spiel

Aktions- und Saisonbereiche (Topartikel, Knüller, Kaufland Card XTRA,
Weihnachts- und Aktionsseiten) werden nicht mehr angeboten: Sie wechseln
wöchentlich und blähen die Sensor-Attribute unnötig auf. Bereits gespeicherte
Einträge mit solchen Bereichen fallen automatisch auf die dreizehn
Hauptkategorien zurück.

### Regionale Filiale einrichten

So findest du Regionalcode und Filialnummer:

1. [filiale.kaufland.de/prospekte.html?catalog=](https://filiale.kaufland.de/prospekte.html?catalog=) öffnen
2. Oben rechts die eigene Filiale auswählen
3. Einen Prospekt öffnen und die URL ansehen:

```text
https://leaflets.kaufland.com/de-DE/DE_de_KDZ1_1980_D51-P/view/flyer/page/1
```

| Feld | Wert im Beispiel |
| --- | --- |
| Regionalcode | `KDZ1` |
| Filialnummer | `1980` |
| Kalenderwoche im Prospekt | `51` (`D51-P`) |

Beim Speichern prüft die Integration, ob die Filiale existiert, ob der
Regionalcode zur Filiale passt und ob für die aktuelle Kalenderwoche ein
Prospekt vorliegt. Solange beide Felder leer sind, werden nur die bundesweiten
Sensoren angelegt.

## Sensoren

### Bundesweite Angebote (aktueller Prospekt)

Die Entity-ID ergibt sich aus dem Namen, bei `Kaufland Angebote` also
`sensor.kaufland_angebote`.

* **State**: Anzahl der Angebote (z. B. `20`)
* **Attribute**:

| Attribut | Beschreibung |
| --- | --- |
| `market_id` | `national` – die Übersichtsseite liefert bundesweite Angebote |
| `national` | `true` |
| `store` | `Kaufland Deutschland` |
| `categories` | Kategorien, die aktuell Angebote enthalten |
| `valid_until` | spätestes Gültigkeitsdatum (`YYYY-MM-DD`) |
| `discounts` | Liste aller Angebote |
| `attribution` | Datenquelle |

Jeder Eintrag in `discounts`:

```yaml
- product: WEIHENSTEPHAN Butter oder Die Streichzarte
  price: 1.19
  base_price: 1 kg = 4.76
  picture_link: https://kaufland.media.schwarz/is/image/schwarz/00650002
  valid_until: '2026-11-28'
  category: Molkereiprodukte, Fette
  valid_from: '2026-11-23'
  old_price: 2.99
  discount: -60
  unit: je 250-g-Packg.
  xtra_price: 0.99
  article_id: '00650002'
```

* `price` – Angebotspreis (bei reinen Kaufland-Card-Angeboten der XTRA-Preis)
* `base_price` – Grundpreis-Text der Seite (`1 kg = 4.76`), leer wenn keiner angegeben ist
* `old_price` / `discount` – Streichpreis und Rabatt in Prozent
* `unit` – Mengenangabe (`je 250-g-Packg.`)
* `xtra_price` – Preis mit Kaufland Card XTRA, sonst `null`
* `valid_from` / `valid_until` – Gültigkeit der Angebotssektion
* `article_id` – Artikelnummer aus dem Produktbild

### Bundesweite Angebote der nächsten Woche

Sensor `Nächste Woche` am selben Gerät, also
`sensor.kaufland_angebote_nachste_woche` (nur wenn der Schalter aktiv ist).

* **State**: Anzahl der Angebote der kommenden Woche (z. B. `104`)
* **Attribute**:

| Attribut | Beschreibung |
| --- | --- |
| `market_id` / `national` / `store` | wie beim aktuellen Sensor |
| `offer_week` | Gültigkeitswoche als Text, z. B. `2026-12-14 - 2026-12-19` |
| `valid_from` | erster Gültigkeitstag (`YYYY-MM-DD`) |
| `valid_until` | letzter Gültigkeitstag (`YYYY-MM-DD`) |
| `starts_at` | Beginn der Gültigkeit als Zeitstempel (00:00 Uhr Ortszeit am ersten Gültigkeitstag) |
| `ends_at` | Ende der Gültigkeit als Zeitstempel (23:59:59 Uhr am letzten Gültigkeitstag) |
| `days_until_valid` | Tage bis zum Beginn der Gültigkeit (`0` = heute) |
| `active` | `true`, sobald die Angebote gültig sind |
| `categories` | Angebotsbereiche, die Angebote enthalten |
| `discounts` | Liste aller Angebote der kommenden Woche |
| `attribution` | Datenquelle |

Jeder Eintrag in `discounts`:

```yaml
- product: WEIHENSTEPHAN Butter oder Die Streichzarte   # Marke + Produkt
  brand: WEIHENSTEPHAN
  title: Butter oder Die Streichzarte
  price: 1.19                 # Angebotspreis
  old_price: 2.99             # Streichpreis / UVP, sonst null
  discount: 60                # Rabatt in Prozent, null ohne Rabatt
  base_price: 1 kg = 4.76     # Grundpreis-Text, leer wenn keiner angegeben ist
  unit: je 250-g-Packg.
  picture_link: https://kaufland.media.schwarz/is/image/schwarz/00650002
  valid_from: '2026-12-14'
  valid_until: '2026-12-19'
  xtra_price: 0.99            # Preis mit Kaufland Card XTRA, sonst null
  article_id: '00650002'
  offer_id: ART.123456_KAV.3804141
  label: reducedPrice         # reducedPrice | halfPrice | none
  category: Nächste Woche
  category_id: Vorwerbung
  description: '> Aus Rohstoffen pflanzlichen Ursprungs …'
```

### Regionaler Prospekt (Filiale)

Sobald Regionalcode und Filialnummer eingetragen sind, entsteht ein eigenes
Gerät `Kaufland Filiale <Filialnummer>` mit drei Wochen-Sensoren:

| Sensor | Bedeutung |
| --- | --- |
| `sensor.kaufland_filiale_<nummer>_angebote` | Anzahl der Angebote im aktuellen Prospekt |
| `sensor.kaufland_filiale_<nummer>_nachste_woche` | Anzahl der Angebote für die nächste Woche |
| `sensor.kaufland_filiale_<nummer>_vorschau` | Anzahl der Angebote für die übernächste Woche |

Wichtige Attribute:

| Attribut | Bedeutung |
| --- | --- |
| `discounts` | Liste der Angebote |
| `valid_until` | letzter Gültigkeitstag des Prospekts |
| `leaflet_url` | Link zur Prospektseite (`.../view/flyer/page/1`) |
| `calendar_week` | Kalenderwoche des Prospekts |
| `flyer_title` | Titel des Prospekts |
| `pdf_url` | Link zum PDF-Prospekt |
| `pages` | Anzahl der Prospektseiten |
| `store_name`, `store_number`, `region_code` | Filialdaten |
| `attribution` | Datenquelle |

Jedes Element in `discounts` enthält unter anderem:

```yaml
product: DALLMAYR Prodomo
price: 5,49 €
old_price: 9,99 €
discount: 45
base_price: je 500-g-Packg. · (1 kg = 10,98)
picture_link: https://kaufland.media.schwarz/...
category: Kaffee, Tee, Süßwaren, Knabberartikel
product_id: "02433639"
valid_until: "2026-12-19"
page: 3
```

Die Feldnamen `product`, `price`, `base_price`, `picture_link`, `category` und
`valid_until` können direkt in Dashboards und Karten verwendet werden. Zusätzlich
sind `title`, `old_price`, `regular_price`, `discount`, `discount_percent`,
`description`, `unit`, `image`, `product_id`, `valid_from` und `page` enthalten.

### Produktfilter (regional)

Unter **Konfigurieren** können Stichwörter angegeben werden, z. B. `Butter` oder
`Kaffee`. Für jedes Stichwort entsteht ein Sensor
`sensor.kaufland_filiale_<nummer>_filter_<stichwort>`:

* **State**: bester gefundener Preis oder `Nicht im Angebot`
* **Attribute**: `on_sale`, `match_count`, `best_price`, `base_price`,
  `product_title`, `brand`, `category`, `valid_until`, `picture_link`,
  `matches`

### Button

Am regionalen Gerät gibt es die Schaltfläche `Aktualisierung erzwingen`
(`button.kaufland_filiale_<nummer>_aktualisierung_erzwingen`). Sie ist
standardmäßig deaktiviert und lädt den Prospekt sofort neu.

## Optionen

* **Kategorien** – bundesweite Hauptkategorien
* **Aktualisierungsintervall** – 1 bis 24 Stunden, Standard 3
* **Bundesweite Angebote der nächsten Woche** – Nächste-Woche-Sensor ein- oder ausschalten
* **Regionalcode / Filialnummer** – Filiale einrichten, ändern oder entfernen
* **Produktfilter** – Stichwörter für regionale Filter-Sensoren

## Beispiele

### Markdown-Karte (bundesweit, aktuell)

```jinja
{% set offers = state_attr('sensor.kaufland_angebote', 'discounts') %}
{% if offers %}
{% for offer in offers %}
- **{{ offer.product }}** – {{ '%.2f'|format(offer.price) }} €
  {%- if offer.discount %} ({{ offer.discount }} %){% endif %}
  – gültig bis {{ offer.valid_until }}
{% endfor %}
{% else %}
Keine Angebote
{% endif %}
```

### Markdown-Karte (nächste Woche)

```jinja
{% set offers = state_attr('sensor.kaufland_angebote_nachste_woche', 'discounts') %}
{% if offers %}
**Nächste Woche – gültig ab {{ state_attr('sensor.kaufland_angebote_nachste_woche', 'valid_from') }}**
{% for offer in offers %}
- **{{ offer.product }}** – {{ '%.2f'|format(offer.price) }} €
  {%- if offer.discount %} statt {{ '%.2f'|format(offer.old_price) }} € ({{ offer.discount }} %){% endif %}
{% endfor %}
{% else %}
Noch keine Angebote für die nächste Woche veröffentlicht.
{% endif %}
```

### Template-Sensor für ein einzelnes Produkt

```yaml
template:
  - sensor:
      - name: "Kaufland Butter Preis"
        unit_of_measurement: "€"
        state: >
          {% set offers = state_attr('sensor.kaufland_angebote', 'discounts') or [] %}
          {% set match = offers | selectattr('product', 'search', 'Butter') | list %}
          {{ match[0].price if match else 'unknown' }}
```

### Automation zum Gültigkeitsbeginn der nächsten Woche

```yaml
automation:
  - alias: "Kaufland: neue Angebote sind gültig"
    triggers:
      - trigger: template
        value_template: >
          {{ state_attr('sensor.kaufland_angebote_nachste_woche', 'active') is true }}
    actions:
      - action: notify.persistent_notification
        data:
          title: "Kaufland-Angebote gelten ab heute"
          message: >
            {{ state_attr('sensor.kaufland_angebote_nachste_woche', 'discounts') | count }}
            Angebote gültig bis
            {{ state_attr('sensor.kaufland_angebote_nachste_woche', 'valid_until') }}.
```

Alternativ mit fester Uhrzeit am Gültigkeitstag:

```yaml
triggers:
  - trigger: time
    at: "07:00:00"
conditions:
  - condition: template
    value_template: >
      {{ state_attr('sensor.kaufland_angebote_nachste_woche', 'days_until_valid') == 0 }}
```

## Wie die Daten gelesen werden

### Bundesweite Angebote (aktuell)

Die Übersichtsseite wird mit `?kloffer-week=current` geladen und aus dem
servergerenderten HTML gelesen (`div.k-product-section`, `div.k-grid__item`).

### Bundesweite Angebote (nächste Woche)

Die Übersichtsseite wird mit `?kloffer-week=next` geladen. Sie enthält ihre
kompletten Angebotsdaten als JSON in der Seite (`window.SSR['<id>'] = {…}`),
inklusive maschinenlesbarer Gültigkeiten:

```text
props.weekData.nextWeekDates          -> Tage der kommenden Woche
props.offerData.cycles[].categories[] -> Angebotsbereiche
  offers[].salesFrom / salesTo        -> Gültigkeit je Angebot
```

Ausgewertet wird ausschließlich der Bereich **„Nächste Woche“** (`Vorwerbung`),
damit Produkte nicht mehrfach erscheinen. Fehlt der Bereich, greifen die
Datumsangaben der Seite als Rückfall.

### Regionaler Prospekt

Kaufland-Prospekte starten am Sonntag, einen Tag vor der ISO-Kalenderwoche.
Deshalb gilt am Sonntag bereits die kommende Kalenderwoche als Prospektwoche.

1. Die Integration lädt die öffentliche Filialseite:
   `https://filiale.kaufland.de/service/filiale.storeName=DE<Filialnummer>.html`
2. Dort stehen die aktuellen und angekündigten Prospekte der Filiale inklusive
   Regionalcode und Kalenderwoche.
3. Für die aktuelle, die nächste und die übernächste Kalenderwoche wird der
   Prospekt mit passendem Regionalcode und passender Filialnummer gesucht.
4. Die Prospektdaten kommen von der öffentlichen API:
   `https://endpoints.leaflets.schwarz/v4/flyer?flyer_identifier=...`
5. Preise werden aus
   `https://filiale.kaufland.de/angebote/uebersicht.html?storeName=DE<Filialnummer>`
   über die Artikelnummer (`klNr`) ergänzt. Ist diese Seite nicht erreichbar,
   bleiben die Prospektangebote ohne Preis verfügbar.

Die Prospekt-URL wird bei jedem Aktualisieren neu gebildet. Ändert sich die
Kalenderwoche, zeigt das Gerät automatisch auf den neuen Prospekt.

## Diagnose

**Einstellungen → Geräte & Dienste → Kaufland Angebote → Diagnose** liefert
eine Übersicht über den Eintrag, die bundesweiten Angebote (Anzahl, Kategorien),
die Angebote der nächsten Woche und den regionalen Prospekt (Filiale,
Kalenderwochen, Prospekt-URLs, Anzahl der Angebote, Fehlerzähler). Zugangsdaten
werden nicht gespeichert.

## Hinweise

* Die bundesweiten Seiten liefern die **bundesweiten** Angebote;
  filialgenaue Abweichungen stehen nur im regionalen Prospekt.
* Angezeigt wird beim Nächste-Woche-Sensor die **Vorausschau** der kommenden
  Woche. Sobald die neue Woche zur aktuellen Woche wird, rückt er automatisch
  auf die darauffolgende Woche weiter – die Gültigkeitsdaten kommen immer aus
  den Daten der Seite.
* Die Angebotsseiten sind ca. 1,5–3 MB groß und werden im Hintergrund geparst;
  das Standardintervall von 3 Stunden ist ausreichend, Angebote wechseln
  wöchentlich.
* `discounts` wird bei allen Sensoren bewusst nicht in der Datenbank aufgezeichnet
  (`_unrecorded_attributes`), weil die Liste die 16-KiB-Grenze für
  State-Attribute überschreitet. Für Karten, Templates und Automationen steht
  das Attribut weiterhin vollständig zur Verfügung; nur die History/Statistik
  speichert es nicht.
* Der regionale Prospekt wird lokal zwischengespeichert. Bei HTTP 403/429 oder
  Verbindungsfehlern pausiert die Integration temporär und nutzt die zuletzt
  gültigen Daten, solange sie zur aktuellen Woche passen.
* Es werden keine Cookies, Logins oder Zugangsdaten benötigt.
* Inoffizielle Integration: Ändert Kaufland den Seitenaufbau, kann ein Sensor
  vorübergehend nicht verfügbar sein (Log: „keine Angebotsbereiche gefunden“
  bzw. „keine Angebotsdaten gefunden“).
* Bekannte Grenzen des regionalen Prospekts: Einzelne Produkte haben keinen
  Preis in der Angebotsübersicht und werden mit leerem `price` aufgeführt.
  Gibt es für eine Woche keinen Prospekt mit dem angegebenen Regionalcode,
  bleibt der jeweilige Sensor bei `0`.

## Lizenz

MIT
