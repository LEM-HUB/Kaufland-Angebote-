# Kaufland Angebote für Home Assistant

Inoffizielle Home-Assistant-Integration, die die aktuellen Angebote aus der
öffentlichen Übersicht auf
[filiale.kaufland.de](https://filiale.kaufland.de/angebote/uebersicht.html)
einliest und als **einen Sensor** mit Produkten und Preisen bereitstellt.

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
| Kategorien | Bereiche der Angebotsseite (Standard: `Topartikel`). Mehrfachauswahl; leer = alle Kategorien |
| Aktualisierungsintervall | Abrufintervall in Stunden (1–24, Standard 3) |

Über **Konfigurieren** an der Integration lassen sich Kategorien und Intervall
jederzeit ändern; der Eintrag wird danach automatisch neu geladen.

## Sensor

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
  category: Topartikel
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

## Beispiel: Markdown-Karte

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

## Beispiel: Template-Sensor für ein einzelnes Produkt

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

## Hinweise

* Die Seite liefert die **bundesweiten** Angebote; filialgenaue Abweichungen
  sind auf dieser Übersicht nicht enthalten.
* Die Seite ist ca. 3,7 MB groß und wird im Hintergrund geparst; das
  Standardintervall von 3 Stunden ist ausreichend, Angebote wechseln wöchentlich.
* Es werden keine Cookies, Logins oder Zugangsdaten benötigt.
* Inoffizielle Integration: Ändert Kaufland den Seitenaufbau, kann der Sensor
  vorübergehend nicht verfügbar sein (Log: „keine Angebotsbereiche gefunden“).
