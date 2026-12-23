"""Config flow for the Shine Monitor integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    ShineMonitorAuthError,
    ShineMonitorConnectionError,
    ShineMonitorError,
    authenticate,
    fetch_plants,
)
from .const import (
    CONF_COMPANY_KEY,
    CONF_PLANT_ID,
    CONF_PLANT_NAME,
    CONF_SECRET,
    CONF_TOKEN,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class ShineMonitorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Shine Monitor."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize flow."""
        self.plants: list[dict[str, Any]] = []
        self.auth_info: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the initial credentials step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            session = async_get_clientsession(self.hass)
            try:
                token, secret = await authenticate(
                    session,
                    user_input[CONF_USERNAME],
                    user_input[CONF_PASSWORD],
                    user_input[CONF_COMPANY_KEY],
                )
                plants = await fetch_plants(session, token, secret)
                if not plants:
                    errors["base"] = "no_plants"
                else:
                    self.auth_info = {
                        CONF_USERNAME: user_input[CONF_USERNAME],
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_COMPANY_KEY: user_input[CONF_COMPANY_KEY],
                        CONF_TOKEN: token,
                        CONF_SECRET: secret,
                    }
                    self.plants = plants
                    return await self.async_step_plant()
            except ShineMonitorAuthError:
                errors["base"] = "invalid_auth"
            except ShineMonitorConnectionError:
                errors["base"] = "cannot_connect"
            except ShineMonitorError:
                _LOGGER.exception("ShineMonitor API error during setup")
                errors["base"] = "unknown"
            except Exception:
                _LOGGER.exception("Unexpected error during ShineMonitor setup")
                errors["base"] = "unknown"

        data_schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Required(CONF_COMPANY_KEY): str,
            }
        )

        return self.async_show_form(
            step_id="user", data_schema=data_schema, errors=errors
        )

    async def async_step_plant(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle plant selection."""
        errors: dict[str, str] = {}

        if user_input is not None:
            selected_plant = next(
                (
                    plant
                    for plant in self.plants
                    if str(plant["pid"]) == user_input["plant"]
                ),
                None,
            )

            if selected_plant:
                plant_id = str(selected_plant["pid"])
                await self.async_set_unique_id(plant_id)
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=f"Shine Monitor - {selected_plant['name']}",
                    data={
                        **self.auth_info,
                        CONF_PLANT_ID: selected_plant["pid"],
                        CONF_PLANT_NAME: selected_plant["name"],
                    },
                )

        plant_schema = vol.Schema(
            {
                vol.Required("plant"): vol.In(
                    {str(plant["pid"]): plant["name"] for plant in self.plants}
                )
            }
        )

        return self.async_show_form(
            step_id="plant", data_schema=plant_schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> ShineMonitorOptionsFlowHandler:
        """Return the options flow handler."""
        return ShineMonitorOptionsFlowHandler()


class ShineMonitorOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle Shine Monitor options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage the options."""
        return await self.async_step_user(user_input)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle credential updates."""
        errors: dict[str, str] = {}

        if user_input is not None:
            session = async_get_clientsession(self.hass)
            try:
                token, secret = await authenticate(
                    session,
                    user_input[CONF_USERNAME],
                    user_input[CONF_PASSWORD],
                    user_input[CONF_COMPANY_KEY],
                )
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data={
                        **self.config_entry.data,
                        CONF_TOKEN: token,
                        CONF_SECRET: secret,
                    },
                )
                return self.async_create_entry(title="", data=user_input)
            except ShineMonitorAuthError:
                errors["base"] = "invalid_auth"
            except ShineMonitorConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error updating ShineMonitor options")
                errors["base"] = "unknown"

        current_username = self.config_entry.options.get(
            CONF_USERNAME, self.config_entry.data.get(CONF_USERNAME, "")
        )
        current_password = self.config_entry.options.get(
            CONF_PASSWORD, self.config_entry.data.get(CONF_PASSWORD, "")
        )
        current_company_key = self.config_entry.options.get(
            CONF_COMPANY_KEY, self.config_entry.data.get(CONF_COMPANY_KEY, "")
        )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_USERNAME, default=current_username): str,
                    vol.Required(CONF_PASSWORD, default=current_password): str,
                    vol.Required(CONF_COMPANY_KEY, default=current_company_key): str,
                }
            ),
            errors=errors,
        )
