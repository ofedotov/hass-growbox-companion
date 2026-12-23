"""Binary sensor platform for GrowBox Companion."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import GrowBoxCompanionCoordinator


@dataclass(frozen=True, kw_only=True)
class CompanionBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[GrowBoxCompanionCoordinator], bool]
    attrs_fn: Callable[[GrowBoxCompanionCoordinator], dict[str, Any]] | None = None


BINARY_SENSOR_DESCRIPTIONS: tuple[CompanionBinarySensorDescription, ...] = (
    CompanionBinarySensorDescription(
        key="phase_ready",
        translation_key="phase_ready",
        icon="mdi:skip-next-circle-outline",
        value_fn=lambda c: bool(c.snapshot.phase_ready) if c.snapshot else False,
        attrs_fn=lambda c: {
            "next_phase_id": c.snapshot.next_phase_id if c.snapshot else None,
            "next_phase_name": c.snapshot.next_phase_name if c.snapshot else None,
        },
    ),
    CompanionBinarySensorDescription(
        key="climate_optimal",
        translation_key="climate_optimal",
        icon="mdi:check-circle-outline",
        value_fn=lambda c: bool(c.snapshot.climate_optimal) if c.snapshot else False,
        attrs_fn=lambda c: {
            "climate_status": c.snapshot.climate_status if c.snapshot else "unknown",
        },
    ),
    CompanionBinarySensorDescription(
        key="setpoints_synced",
        translation_key="setpoints_synced",
        icon="mdi:sync",
        value_fn=lambda c: c.setpoints_synced,
        attrs_fn=lambda c: {
            "drifted_setpoints": list(c.drifted_setpoints),
            "last_synced_at": c.cycle_state.last_synced_at,
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: GrowBoxCompanionCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([CompanionBinarySensor(coord, desc) for desc in BINARY_SENSOR_DESCRIPTIONS])


class CompanionBinarySensor(BinarySensorEntity):
    """Binary sensor for readiness, climate optimal check, and setpoint sync state."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: CompanionBinarySensorDescription

    def __init__(
        self,
        coordinator: GrowBoxCompanionCoordinator,
        description: CompanionBinarySensorDescription,
    ) -> None:
        self.coordinator = coordinator
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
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
    def is_on(self) -> bool:
        return self.entity_description.value_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator)
