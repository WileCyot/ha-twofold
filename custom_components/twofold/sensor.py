"""A sensor for today's progress. It never carries the question or the answers."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .manager import TwofoldManager


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    manager: TwofoldManager = hass.data[DOMAIN]["manager"]
    async_add_entities([TwofoldTodaySensor(manager, entry)])


class TwofoldTodaySensor(SensorEntity):
    """Where today's question stands."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "today"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["no_question", "waiting", "one_answered", "both_answered"]
    _attr_icon = "mdi:account-heart"

    def __init__(self, manager: TwofoldManager, entry: ConfigEntry) -> None:
        self._manager = manager
        self._attr_unique_id = f"{entry.entry_id}_today"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Twofold",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._manager.async_add_listener(self._refresh))

    @callback
    def _refresh(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> str:
        return self._manager.status()["state"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        status = self._manager.status()
        return {
            "day": status["day"],
            "answered_by": status["answered_by"],
            "streak": status["streak"],
            "answered_together": status["answered_together"],
        }
