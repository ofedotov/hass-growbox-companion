"""Button platform for GrowBox Companion."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import GrowBoxCompanionCoordinator


@dataclass(frozen=True, kw_only=True)
class CompanionButtonDescription(ButtonEntityDescription):
    press_fn: Callable[[GrowBoxCompanionCoordinator], Awaitable[object]]


BUTTON_DESCRIPTIONS: tuple[CompanionButtonDescription, ...] = (
    CompanionButtonDescription(
        key="apply_phase_setpoints",
        translation_key="apply_phase_setpoints",
        icon="mdi:upload",
        press_fn=lambda c: c.async_apply_setpoints(),
    ),
    CompanionButtonDescription(
        key="advance_phase",
        translation_key="advance_phase",
        icon="mdi:skip-next",
        press_fn=lambda c: c.async_advance_phase(),
    ),
    CompanionButtonDescription(
        key="reset_cycle",
        translation_key="reset_cycle",
        icon="mdi:restart",
        press_fn=lambda c: c.async_reset_cycle(push=False),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: GrowBoxCompanionCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([CompanionButton(coord, desc) for desc in BUTTON_DESCRIPTIONS])


class CompanionButton(ButtonEntity):
    """Action button bound to a GrowBox Companion coordinator."""

    _attr_has_entity_name = True
    entity_description: CompanionButtonDescription

    def __init__(
        self,
        coordinator: GrowBoxCompanionCoordinator,
        description: CompanionButtonDescription,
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

    async def async_press(self) -> None:
        await self.entity_description.press_fn(self.coordinator)
