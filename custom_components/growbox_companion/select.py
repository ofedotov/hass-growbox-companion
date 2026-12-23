"""Select platform for GrowBox Companion (Plant & Phase)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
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
    async_add_entities([PlantSelect(coord), PhenophaseSelect(coord)])


class _BaseCompanionSelect(SelectEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator: GrowBoxCompanionCoordinator, key: str) -> None:
        self.coordinator = coordinator
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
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


class PlantSelect(_BaseCompanionSelect):
    """Select active plant species/profile."""

    _attr_icon = "mdi:leaf"

    def __init__(self, coordinator: GrowBoxCompanionCoordinator) -> None:
        super().__init__(coordinator, "plant")

    @property
    def options(self) -> list[str]:
        return [p.name for p in self.coordinator.catalog.list_plants()]

    @property
    def current_option(self) -> str | None:
        return self.coordinator.active_plant.name

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        plant = self.coordinator.active_plant
        return {
            "plant_id": plant.id,
            "latin_name": plant.latin_name,
            "base_temp_c": plant.base_temp_c,
            "upper_temp_c": plant.upper_temp_c,
            "notes": plant.notes,
        }

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_select_plant(option, push=True)


class PhenophaseSelect(_BaseCompanionSelect):
    """Select active growth/propagation phase for the current plant."""

    _attr_icon = "mdi:timeline-clock"

    def __init__(self, coordinator: GrowBoxCompanionCoordinator) -> None:
        super().__init__(coordinator, "phase")

    @property
    def options(self) -> list[str]:
        return [ph.name for ph in self.coordinator.active_plant.phases]

    @property
    def current_option(self) -> str | None:
        return self.coordinator.active_phase.name

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        ph = self.coordinator.active_phase
        return {
            "phase_id": ph.id,
            "notes": ph.notes,
            "setpoints": ph.setpoints.to_dict(),
            "optimal": ph.optimal.to_dict(),
            "advancement": ph.advancement.to_dict(),
        }

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_select_phase(option, push=True)
