"""Date platform for GrowBox Companion (sow/start date)."""

from __future__ import annotations

from datetime import date

from homeassistant.components.date import DateEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import GrowBoxCompanionCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: GrowBoxCompanionCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SowDateEntity(coord)])


class SowDateEntity(DateEntity):
    """Editable sow/propagation start date entity."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "sow_date"
    _attr_icon = "mdi:calendar-start"

    def __init__(self, coordinator: GrowBoxCompanionCoordinator) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}_sow_date"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=coordinator.name,
            manufacturer="GrowBox Companion",
            model="Plant & Phase Manager",
        )
        self._unsub = None

    async def async_added_to_hass(self) -> None:
        self._unsub = self.coordinator.add_listener(self._handle_update)

    async def async_will_remove_from_hass(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> date | None:
        raw = self.coordinator.cycle_state.sow_date
        if not raw:
            return None
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return None

    async def async_set_value(self, value: date) -> None:
        await self.coordinator.async_set_sow_date(value)
