"""Config flow for the Kaufland Angebote integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import slugify

from .const import (
    CATEGORIES,
    CONF_CATEGORIES,
    CONF_NAME,
    CONF_SCAN_INTERVAL,
    DEFAULT_CATEGORIES,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    MAX_SCAN_INTERVAL_HOURS,
    MIN_SCAN_INTERVAL_HOURS,
    normalize_categories,
)


def _category_options(labels: dict[str, str] | None = None) -> list[SelectOptionDict]:
    """Return the category choices; page headlines refine the known labels."""
    return [
        SelectOptionDict(value=value, label=(labels or {}).get(value) or label)
        for value, label in CATEGORIES.items()
    ]


def _offer_settings(
    categories: list[str],
    scan_interval: float,
    options: list[SelectOptionDict],
) -> dict[vol.Marker, Any]:
    """Return the schema fields shared by the config and options flow."""
    return {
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
    }


class KauflandOffersConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow of Kaufland Angebote."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the sensor name, categories and update interval."""
        if user_input is not None:
            name = str(user_input[CONF_NAME]).strip() or DEFAULT_NAME
            await self.async_set_unique_id(slugify(name))
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title=name,
                data={
                    CONF_NAME: name,
                    CONF_CATEGORIES: normalize_categories(
                        user_input[CONF_CATEGORIES]
                    ),
                    CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                },
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
                **_offer_settings(
                    DEFAULT_CATEGORIES,
                    DEFAULT_SCAN_INTERVAL_HOURS,
                    _category_options(),
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return KauflandOffersOptionsFlow()


class KauflandOffersOptionsFlow(OptionsFlow):
    """Adjust categories and update interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        config: dict[str, Any] = dict(self.config_entry.data)
        config.update(self.config_entry.options)

        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_CATEGORIES: normalize_categories(
                        user_input[CONF_CATEGORIES]
                    ),
                    CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                }
            )

        coordinator = getattr(self.config_entry, "runtime_data", None)
        discovered = coordinator.data.categories if coordinator and coordinator.data else None

        schema = vol.Schema(
            _offer_settings(
                normalize_categories(config.get(CONF_CATEGORIES)),
                float(config.get(CONF_SCAN_INTERVAL) or DEFAULT_SCAN_INTERVAL_HOURS),
                _category_options(discovered),
            )
        )
        return self.async_show_form(step_id="init", data_schema=schema)
