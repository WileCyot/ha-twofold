"""Twofold: a private daily question for two partners, inside Home Assistant."""

from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import CARD_FILENAME, DOMAIN, STORAGE_KEY, STORAGE_VERSION, URL_BASE, VERSION
from .manager import TwofoldManager
from .websocket_api import async_register_websocket

PLATFORMS: list[Platform] = [Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the things that must only ever be registered once."""
    hass.data.setdefault(DOMAIN, {})
    frontend_dir = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL_BASE, str(frontend_dir), cache_headers=False)]
    )
    add_extra_js_url(hass, f"{URL_BASE}/{CARD_FILENAME}?v={VERSION}")
    async_register_websocket(hass)

    async def send_test(call: ServiceCall) -> None:
        manager: TwofoldManager | None = hass.data.get(DOMAIN, {}).get("manager")
        if manager is None:
            raise ServiceValidationError("Twofold is not set up")
        person = call.data.get("partner") or manager.person_for_user(call.context.user_id)
        await manager.async_send_test(person)

    hass.services.async_register(
        DOMAIN, "send_test", send_test, schema=vol.Schema({vol.Optional("partner"): cv.entity_id})
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Twofold from its config entry."""
    manager = TwofoldManager(hass, {**entry.data, **entry.options})
    await manager.async_load()
    hass.data.setdefault(DOMAIN, {})["manager"] = manager
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    manager.async_start()
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload Twofold."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        manager: TwofoldManager | None = hass.data.get(DOMAIN, {}).pop("manager", None)
        if manager is not None:
            manager.async_stop()
            await manager.async_flush()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Removing Twofold deletes every question and answer it kept."""
    await Store(hass, STORAGE_VERSION, STORAGE_KEY).async_remove()
