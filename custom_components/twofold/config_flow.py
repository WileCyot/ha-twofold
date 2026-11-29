"""Config and options flows for Twofold."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_ALLOW_SKIP,
    CONF_CATEGORIES,
    CONF_CUSTOM_ENABLED,
    CONF_CUSTOM_MAX_DAYS,
    CONF_CUSTOM_MIN_DAYS,
    CONF_DASHBOARD_PATH,
    CONF_NOTIFY_A,
    CONF_NOTIFY_B,
    CONF_NOTIFY_NEW,
    CONF_NOTIFY_PARTNER,
    CONF_NOTIFY_REPLY,
    CONF_NOTIFY_REVEAL,
    CONF_NOTIFY_SHOW_TEXT,
    CONF_PARTNER_A,
    CONF_PARTNER_B,
    CONF_QUESTION_TIME,
    CONF_REMINDER_ENABLED,
    CONF_REMINDER_TIME,
    DEFAULTS,
    DOMAIN,
)
from .questions import CATEGORIES

_PERSON = selector.EntitySelector(selector.EntitySelectorConfig(domain="person"))


def _partner_errors(user_input: dict[str, Any]) -> dict[str, str]:
    if user_input[CONF_PARTNER_A] == user_input[CONF_PARTNER_B]:
        return {"base": "same_person"}
    return {}


class TwofoldConfigFlow(ConfigFlow, domain=DOMAIN):
    """Initial setup: choose the two partners."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _partner_errors(user_input)
            if not errors:
                return self.async_create_entry(title="Twofold", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {vol.Required(CONF_PARTNER_A): _PERSON, vol.Required(CONF_PARTNER_B): _PERSON}
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return TwofoldOptionsFlow()


class TwofoldOptionsFlow(OptionsFlow):
    """Partners, questions and notifications."""

    def _opts(self) -> dict[str, Any]:
        return {**DEFAULTS, **self.config_entry.data, **self.config_entry.options}

    def _finish(self, updates: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(title="", data={**self.config_entry.options, **updates})

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["partners", "questions", "notifications"])

    async def async_step_partners(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        opts = self._opts()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _partner_errors(user_input)
            if not errors:
                return self._finish(
                    {
                        CONF_PARTNER_A: user_input[CONF_PARTNER_A],
                        CONF_PARTNER_B: user_input[CONF_PARTNER_B],
                        CONF_NOTIFY_A: user_input.get(CONF_NOTIFY_A) or "",
                        CONF_NOTIFY_B: user_input.get(CONF_NOTIFY_B) or "",
                    }
                )
        phones = sorted(
            f"notify.{name}"
            for name in self.hass.services.async_services().get("notify", {})
            if name.startswith("mobile_app_")
        )
        phone = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=phones, custom_value=True, mode=selector.SelectSelectorMode.DROPDOWN
            )
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_PARTNER_A, default=opts.get(CONF_PARTNER_A)): _PERSON,
                vol.Optional(CONF_NOTIFY_A, description={"suggested_value": opts[CONF_NOTIFY_A] or None}): phone,
                vol.Required(CONF_PARTNER_B, default=opts.get(CONF_PARTNER_B)): _PERSON,
                vol.Optional(CONF_NOTIFY_B, description={"suggested_value": opts[CONF_NOTIFY_B] or None}): phone,
            }
        )
        return self.async_show_form(step_id="partners", data_schema=schema, errors=errors)

    async def async_step_questions(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        opts = self._opts()
        if user_input is not None:
            shortest = int(user_input.get(CONF_CUSTOM_MIN_DAYS, 3))
            longest = int(user_input.get(CONF_CUSTOM_MAX_DAYS, 21))
            return self._finish(
                {
                    CONF_QUESTION_TIME: user_input[CONF_QUESTION_TIME],
                    CONF_CATEGORIES: [c for c in user_input.get(CONF_CATEGORIES, []) if c in CATEGORIES],
                    CONF_ALLOW_SKIP: bool(user_input.get(CONF_ALLOW_SKIP)),
                    CONF_CUSTOM_ENABLED: bool(user_input.get(CONF_CUSTOM_ENABLED)),
                    CONF_CUSTOM_MIN_DAYS: min(shortest, longest),
                    CONF_CUSTOM_MAX_DAYS: max(shortest, longest),
                }
            )
        days = selector.NumberSelector(
            selector.NumberSelectorConfig(min=1, max=90, step=1, mode=selector.NumberSelectorMode.BOX)
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_QUESTION_TIME, default=opts[CONF_QUESTION_TIME]): selector.TimeSelector(),
                vol.Optional(
                    CONF_CATEGORIES, description={"suggested_value": opts[CONF_CATEGORIES]}
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(value=key, label=label)
                            for key, label in CATEGORIES.items()
                        ],
                        multiple=True,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
                vol.Required(CONF_ALLOW_SKIP, default=opts[CONF_ALLOW_SKIP]): selector.BooleanSelector(),
                vol.Required(CONF_CUSTOM_ENABLED, default=opts[CONF_CUSTOM_ENABLED]): selector.BooleanSelector(),
                vol.Required(CONF_CUSTOM_MIN_DAYS, default=opts[CONF_CUSTOM_MIN_DAYS]): days,
                vol.Required(CONF_CUSTOM_MAX_DAYS, default=opts[CONF_CUSTOM_MAX_DAYS]): days,
            }
        )
        return self.async_show_form(step_id="questions", data_schema=schema)

    async def async_step_notifications(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        opts = self._opts()
        if user_input is not None:
            return self._finish(
                {
                    CONF_NOTIFY_NEW: bool(user_input.get(CONF_NOTIFY_NEW)),
                    CONF_NOTIFY_SHOW_TEXT: bool(user_input.get(CONF_NOTIFY_SHOW_TEXT)),
                    CONF_NOTIFY_REPLY: bool(user_input.get(CONF_NOTIFY_REPLY)),
                    CONF_NOTIFY_PARTNER: bool(user_input.get(CONF_NOTIFY_PARTNER)),
                    CONF_NOTIFY_REVEAL: bool(user_input.get(CONF_NOTIFY_REVEAL)),
                    CONF_REMINDER_ENABLED: bool(user_input.get(CONF_REMINDER_ENABLED)),
                    CONF_REMINDER_TIME: user_input[CONF_REMINDER_TIME],
                    CONF_DASHBOARD_PATH: (user_input.get(CONF_DASHBOARD_PATH) or "").strip(),
                }
            )
        toggle = selector.BooleanSelector()
        schema = vol.Schema(
            {
                vol.Required(CONF_NOTIFY_NEW, default=opts[CONF_NOTIFY_NEW]): toggle,
                vol.Required(CONF_NOTIFY_SHOW_TEXT, default=opts[CONF_NOTIFY_SHOW_TEXT]): toggle,
                vol.Required(CONF_NOTIFY_REPLY, default=opts[CONF_NOTIFY_REPLY]): toggle,
                vol.Required(CONF_NOTIFY_PARTNER, default=opts[CONF_NOTIFY_PARTNER]): toggle,
                vol.Required(CONF_NOTIFY_REVEAL, default=opts[CONF_NOTIFY_REVEAL]): toggle,
                vol.Required(CONF_REMINDER_ENABLED, default=opts[CONF_REMINDER_ENABLED]): toggle,
                vol.Required(CONF_REMINDER_TIME, default=opts[CONF_REMINDER_TIME]): selector.TimeSelector(),
                vol.Optional(
                    CONF_DASHBOARD_PATH, description={"suggested_value": opts[CONF_DASHBOARD_PATH] or None}
                ): selector.TextSelector(),
            }
        )
        return self.async_show_form(step_id="notifications", data_schema=schema)
