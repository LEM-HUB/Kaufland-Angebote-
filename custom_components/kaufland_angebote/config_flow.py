"""Config flow for the Kaufland Angebote integration."""

from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from . import regional_api as api
from .const import (
    CATEGORIES,
    CONF_CATEGORIES,
    CONF_NAME,
    CONF_NEXT_WEEK,
    CONF_PRODUCT_FILTERS,
    CONF_REGION_CODE,
    CONF_SCAN_INTERVAL,
    CONF_STORE_NUMBER,
    DEFAULT_CATEGORIES,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    LEAFLETS_PAGE_URL,
    MAX_SCAN_INTERVAL_HOURS,
    MIN_SCAN_INTERVAL_HOURS,
    normalize_categories,
)

_LOGGER = logging.getLogger(__name__)

_REGION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,19}$")
_STORE_RE = re.compile(r"^\d{1,6}$")


def _category_options(labels: dict[str, str] | None = None) -> list[SelectOptionDict]:
    """Return the category choices; page headlines refine the known labels."""
    return [
        SelectOptionDict(value=value, label=(labels or {}).get(value) or label)
        for value, label in CATEGORIES.items()
    ]


def _normalize_store_number(value: Any) -> str:
    """Normalize a store number to at least four digits."""
    store = str(value).strip()
    if len(store) < 4:
        store = store.zfill(4)
    return store


def _cleaned_filters(values: Any) -> list[str]:
    """Return trimmed, unique product filter keywords."""
    if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple)):
        return []
    return list(
        dict.fromkeys(
            str(item).strip() for item in values if str(item).strip()
        )
    )


async def _async_validate_regional(
    hass: HomeAssistant, region: str, store: str
) -> dict[str, str]:
    """Validate regional code and store number; return form errors."""
    errors: dict[str, str] = {}
    if not _REGION_RE.fullmatch(region):
        errors[CONF_REGION_CODE] = "invalid_region"
    if not _STORE_RE.fullmatch(store):
        errors[CONF_STORE_NUMBER] = "invalid_store"
    if errors:
        return errors

    session = async_get_clientsession(hass)
    week = api.leaflet_week_for_date(dt_util.now().date())
    try:
        await api.async_validate_store(session, region, store, week)
    except api.KauflandStoreNotFoundError:
        errors["base"] = "store_not_found"
    except api.KauflandRegionMismatchError:
        errors[CONF_REGION_CODE] = "region_mismatch"
    except api.KauflandFlyerNotFoundError:
        errors["base"] = "no_current_flyer"
    except (api.KauflandAccessBlockedError, api.KauflandConnectionError):
        errors["base"] = "cannot_connect"
    except api.KauflandError:
        _LOGGER.exception("Unexpected Kaufland error while validating the store")
        errors["base"] = "unknown"
    return errors


def _offer_settings(
    *,
    categories: list[str],
    scan_interval: float,
    next_week: bool,
    region_code: str,
    store_number: str,
    options: list[SelectOptionDict],
    product_filters: list[str] | None = None,
) -> dict[vol.Marker, Any]:
    """Return the schema fields shared by the config and options flow."""
    schema: dict[vol.Marker, Any] = {
        vol.Required(CONF_CATEGORIES, default=categories): SelectSelector(
            SelectSelectorConfig(
                options=options,
                multiple=True,
                mode=SelectSelectorMode.LIST,
            )
        ),
        vol.Required(CONF_SCAN_INTERVAL, default=scan_interval): NumberSelector(
            NumberSelectorConfig(
                min=MIN_SCAN_INTERVAL_HOURS,
                max=MAX_SCAN_INTERVAL_HOURS,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="h",
            )
        ),
        vol.Required(CONF_NEXT_WEEK, default=next_week): bool,
        vol.Optional(CONF_REGION_CODE, default=region_code): str,
        vol.Optional(CONF_STORE_NUMBER, default=store_number): str,
    }
    if product_filters is not None:
        schema[vol.Optional(CONF_PRODUCT_FILTERS, default=product_filters)] = (
            SelectSelector(
                SelectSelectorConfig(
                    options=list(product_filters),
                    multiple=True,
                    custom_value=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        )
    return schema


class KauflandOffersConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow of Kaufland Angebote."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the sensor name, categories, interval and optional regional store."""
        errors: dict[str, str] = {}
        defaults: dict[str, Any] = {
            CONF_NAME: DEFAULT_NAME,
            CONF_CATEGORIES: list(DEFAULT_CATEGORIES),
            CONF_SCAN_INTERVAL: float(DEFAULT_SCAN_INTERVAL_HOURS),
            CONF_NEXT_WEEK: True,
            CONF_REGION_CODE: "",
            CONF_STORE_NUMBER: "",
        }

        if user_input is not None:
            name = str(user_input.get(CONF_NAME, "")).strip() or DEFAULT_NAME
            region = str(user_input.get(CONF_REGION_CODE, "")).strip()
            raw_store = str(user_input.get(CONF_STORE_NUMBER, "")).strip()
            store = _normalize_store_number(raw_store) if raw_store else ""

            await self.async_set_unique_id(slugify(name))
            self._abort_if_unique_id_configured()

            if bool(region) != bool(store):
                errors["base"] = "regional_incomplete"
            elif region and store:
                errors = await _async_validate_regional(self.hass, region, store)

            if not errors:
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_NAME: name,
                        CONF_CATEGORIES: normalize_categories(
                            user_input.get(CONF_CATEGORIES)
                        ),
                        CONF_SCAN_INTERVAL: user_input.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_HOURS
                        ),
                        CONF_NEXT_WEEK: bool(user_input.get(CONF_NEXT_WEEK, True)),
                        CONF_REGION_CODE: region,
                        CONF_STORE_NUMBER: store,
                    },
                )

            defaults.update(
                {
                    CONF_NAME: name,
                    CONF_CATEGORIES: user_input.get(
                        CONF_CATEGORIES, DEFAULT_CATEGORIES
                    ),
                    CONF_SCAN_INTERVAL: user_input.get(
                        CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_HOURS
                    ),
                    CONF_NEXT_WEEK: bool(user_input.get(CONF_NEXT_WEEK, True)),
                    CONF_REGION_CODE: region,
                    CONF_STORE_NUMBER: raw_store,
                }
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=defaults[CONF_NAME]): str,
                **_offer_settings(
                    categories=normalize_categories(defaults[CONF_CATEGORIES]),
                    scan_interval=float(defaults[CONF_SCAN_INTERVAL]),
                    next_week=bool(defaults[CONF_NEXT_WEEK]),
                    region_code=str(defaults[CONF_REGION_CODE]),
                    store_number=str(defaults[CONF_STORE_NUMBER]),
                    options=_category_options(),
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders={"leaflets_url": LEAFLETS_PAGE_URL},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return KauflandOffersOptionsFlow()


class KauflandOffersOptionsFlow(OptionsFlow):
    """Adjust national categories, interval, next week and the regional store."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        config: dict[str, Any] = dict(self.config_entry.data)
        config.update(self.config_entry.options)

        current: dict[str, Any] = {
            CONF_CATEGORIES: normalize_categories(config.get(CONF_CATEGORIES)),
            CONF_SCAN_INTERVAL: float(
                config.get(CONF_SCAN_INTERVAL) or DEFAULT_SCAN_INTERVAL_HOURS
            ),
            CONF_NEXT_WEEK: bool(config.get(CONF_NEXT_WEEK, True)),
            CONF_REGION_CODE: str(config.get(CONF_REGION_CODE) or ""),
            CONF_STORE_NUMBER: str(config.get(CONF_STORE_NUMBER) or ""),
            CONF_PRODUCT_FILTERS: _cleaned_filters(
                config.get(CONF_PRODUCT_FILTERS)
            ),
        }
        errors: dict[str, str] = {}

        if user_input is not None:
            region = str(user_input.get(CONF_REGION_CODE, "")).strip()
            raw_store = str(user_input.get(CONF_STORE_NUMBER, "")).strip()
            store = _normalize_store_number(raw_store) if raw_store else ""
            filters = _cleaned_filters(user_input.get(CONF_PRODUCT_FILTERS))

            if bool(region) != bool(store):
                errors["base"] = "regional_incomplete"
            elif region and store:
                # The network check is only needed when the store changed.
                store_changed = (
                    region.casefold(),
                    store,
                ) != (
                    current[CONF_REGION_CODE].casefold(),
                    current[CONF_STORE_NUMBER],
                )
                if store_changed:
                    errors = await _async_validate_regional(
                        self.hass, region, store
                    )

            if not errors:
                return self.async_create_entry(
                    data={
                        CONF_CATEGORIES: normalize_categories(
                            user_input.get(CONF_CATEGORIES)
                        ),
                        CONF_SCAN_INTERVAL: user_input.get(
                            CONF_SCAN_INTERVAL, current[CONF_SCAN_INTERVAL]
                        ),
                        CONF_NEXT_WEEK: bool(user_input.get(CONF_NEXT_WEEK, True)),
                        CONF_REGION_CODE: region,
                        CONF_STORE_NUMBER: store,
                        CONF_PRODUCT_FILTERS: filters,
                    }
                )

            current.update(
                {
                    CONF_CATEGORIES: normalize_categories(
                        user_input.get(CONF_CATEGORIES)
                    ),
                    CONF_SCAN_INTERVAL: float(
                        user_input.get(
                            CONF_SCAN_INTERVAL, current[CONF_SCAN_INTERVAL]
                        )
                    ),
                    CONF_NEXT_WEEK: bool(user_input.get(CONF_NEXT_WEEK, True)),
                    CONF_REGION_CODE: region,
                    CONF_STORE_NUMBER: raw_store,
                    CONF_PRODUCT_FILTERS: filters,
                }
            )

        coordinator = getattr(self.config_entry, "runtime_data", None)
        discovered = (
            coordinator.national.data.categories
            if coordinator is not None and coordinator.national.data
            else None
        )

        schema = vol.Schema(
            _offer_settings(
                categories=current[CONF_CATEGORIES],
                scan_interval=current[CONF_SCAN_INTERVAL],
                next_week=current[CONF_NEXT_WEEK],
                region_code=current[CONF_REGION_CODE],
                store_number=current[CONF_STORE_NUMBER],
                options=_category_options(discovered),
                product_filters=current[CONF_PRODUCT_FILTERS],
            )
        )
        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            errors=errors,
            description_placeholders={"leaflets_url": LEAFLETS_PAGE_URL},
        )
