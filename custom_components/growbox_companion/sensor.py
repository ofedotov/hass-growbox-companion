"""Sensor platform exposing optimal bands, derived physiology, and phase progress."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    UnitOfTemperature,
    UnitOfTime,
)
try:
    from homeassistant.const import UnitOfConductivity

    _UNIT_EC = str(getattr(UnitOfConductivity.MICROSIEMENS_PER_CM, "value", UnitOfConductivity.MICROSIEMENS_PER_CM))
except ImportError:
    _UNIT_EC = "µS/cm"
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_EC_ENTITY,
    CONF_ILLUMINANCE_ENTITY,
    CONF_SOIL_MOISTURE_ENTITY,
    DOMAIN,
)
from .coordinator import GrowBoxCompanionCoordinator
from .models import PhysiologySnapshot

_UNIT_KPA = "kPa"
_UNIT_PPFD = "μmol/m²/s"
_UNIT_DLI = "mol/m²"
_UNIT_DLI_DAY = "mol/m²/d"
_UNIT_GDD = "GDD"
_UNIT_PTR = "mol/°C·d"


@dataclass(frozen=True, kw_only=True)
class CompanionSensorDescription(SensorEntityDescription):
    value_fn: Callable[[PhysiologySnapshot], Any]
    attrs_fn: Callable[[GrowBoxCompanionCoordinator, PhysiologySnapshot], dict[str, Any]] | None = None


def _climate_status_attrs(
    coord: GrowBoxCompanionCoordinator, snap: PhysiologySnapshot
) -> dict[str, Any]:
    return {
        "plant_id": coord.active_plant.id,
        "plant_name": coord.active_plant.name,
        "phase_id": coord.active_phase.id,
        "phase_name": coord.active_phase.name,
        "is_day": snap.is_day,
        "evaluations": {k: v.to_dict() for k, v in snap.evaluations.items()},
        "milestones": snap.milestones,
    }


SENSOR_DESCRIPTIONS: tuple[CompanionSensorDescription, ...] = (
    # Optimal envelope sensors (12) for built-in history-graph plotting
    CompanionSensorDescription(
        key="optimal_temp_min",
        translation_key="optimal_temp_min",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        icon="mdi:thermometer-chevron-down",
        value_fn=lambda s: s.temp_min,
    ),
    CompanionSensorDescription(
        key="optimal_temp_max",
        translation_key="optimal_temp_max",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        icon="mdi:thermometer-chevron-up",
        value_fn=lambda s: s.temp_max,
    ),
    CompanionSensorDescription(
        key="optimal_temp_target",
        translation_key="optimal_temp_target",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        icon="mdi:thermometer-check",
        value_fn=lambda s: s.temp_target,
    ),
    CompanionSensorDescription(
        key="optimal_vpd_min",
        translation_key="optimal_vpd_min",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_KPA,
        suggested_display_precision=2,
        icon="mdi:water-minus",
        value_fn=lambda s: s.vpd_min,
    ),
    CompanionSensorDescription(
        key="optimal_vpd_max",
        translation_key="optimal_vpd_max",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_KPA,
        suggested_display_precision=2,
        icon="mdi:water-plus",
        value_fn=lambda s: s.vpd_max,
    ),
    CompanionSensorDescription(
        key="optimal_vpd_target",
        translation_key="optimal_vpd_target",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_KPA,
        suggested_display_precision=2,
        icon="mdi:water-thermometer-outline",
        value_fn=lambda s: s.vpd_target,
    ),
    CompanionSensorDescription(
        key="optimal_moisture_min",
        translation_key="optimal_moisture_min",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        icon="mdi:water-percent",
        value_fn=lambda s: s.moisture_min,
    ),
    CompanionSensorDescription(
        key="optimal_moisture_max",
        translation_key="optimal_moisture_max",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        icon="mdi:water-percent",
        value_fn=lambda s: s.moisture_max,
    ),
    CompanionSensorDescription(
        key="optimal_ppfd_min",
        translation_key="optimal_ppfd_min",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_PPFD,
        suggested_display_precision=0,
        icon="mdi:weather-sunny",
        value_fn=lambda s: s.ppfd_min,
    ),
    CompanionSensorDescription(
        key="optimal_ppfd_max",
        translation_key="optimal_ppfd_max",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_PPFD,
        suggested_display_precision=0,
        icon="mdi:weather-sunny-alert",
        value_fn=lambda s: s.ppfd_max,
    ),
    CompanionSensorDescription(
        key="optimal_ec_min",
        translation_key="optimal_ec_min",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_EC,
        suggested_display_precision=0,
        icon="mdi:flask-outline",
        value_fn=lambda s: s.ec_min,
    ),
    CompanionSensorDescription(
        key="optimal_ec_max",
        translation_key="optimal_ec_max",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_EC,
        suggested_display_precision=0,
        icon="mdi:flask",
        value_fn=lambda s: s.ec_max,
    ),
    # Derived physiology sensors (10)
    CompanionSensorDescription(
        key="air_vpd",
        translation_key="air_vpd",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_KPA,
        suggested_display_precision=2,
        icon="mdi:water-sync",
        value_fn=lambda s: s.air_vpd_kpa,
    ),
    CompanionSensorDescription(
        key="dew_point",
        translation_key="dew_point",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        icon="mdi:thermometer-water",
        value_fn=lambda s: s.dew_point_c,
    ),
    CompanionSensorDescription(
        key="ppfd",
        translation_key="ppfd",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_PPFD,
        suggested_display_precision=0,
        icon="mdi:brightness-7",
        value_fn=lambda s: s.ppfd,
    ),
    CompanionSensorDescription(
        key="projected_dli",
        translation_key="projected_dli",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_DLI_DAY,
        suggested_display_precision=1,
        icon="mdi:solar-power-variant",
        value_fn=lambda s: s.projected_dli,
    ),
    CompanionSensorDescription(
        key="root_air_delta_t",
        translation_key="root_air_delta_t",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        icon="mdi:thermometer-lines",
        value_fn=lambda s: s.root_air_delta_t,
    ),
    CompanionSensorDescription(
        key="daily_gdd",
        translation_key="daily_gdd",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_GDD,
        suggested_display_precision=2,
        icon="mdi:sun-thermometer-outline",
        value_fn=lambda s: s.daily_gdd,
    ),
    CompanionSensorDescription(
        key="cumulative_gdd",
        translation_key="cumulative_gdd",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=_UNIT_GDD,
        suggested_display_precision=1,
        icon="mdi:sun-thermometer",
        value_fn=lambda s: s.cumulative_gdd,
    ),
    CompanionSensorDescription(
        key="daily_dli",
        translation_key="daily_dli",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_DLI,
        suggested_display_precision=2,
        icon="mdi:white-balance-sunny",
        value_fn=lambda s: s.daily_dli,
    ),
    CompanionSensorDescription(
        key="cumulative_dli",
        translation_key="cumulative_dli",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=_UNIT_DLI,
        suggested_display_precision=1,
        icon="mdi:solar-power",
        value_fn=lambda s: s.cumulative_dli,
    ),
    CompanionSensorDescription(
        key="ptr",
        translation_key="ptr",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_PTR,
        suggested_display_precision=2,
        icon="mdi:scale-balance",
        value_fn=lambda s: s.ptr,
    ),
    # ESPHome growbox_controller mirror sensors (3)
    CompanionSensorDescription(
        key="soil_moisture",
        translation_key="soil_moisture",
        device_class=getattr(SensorDeviceClass, "MOISTURE", None),
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        icon="mdi:water-percent",
        value_fn=lambda s: s.soil_moisture_pct,
        attrs_fn=lambda c, s: {"source_entity": c.get_esphome_entity(CONF_SOIL_MOISTURE_ENTITY)},
    ),
    CompanionSensorDescription(
        key="soil_ec",
        translation_key="soil_ec",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=_UNIT_EC,
        suggested_display_precision=0,
        icon="mdi:flash-triangle-outline",
        value_fn=lambda s: s.ec_us_cm,
        attrs_fn=lambda c, s: {"source_entity": c.get_esphome_entity(CONF_EC_ENTITY)},
    ),
    CompanionSensorDescription(
        key="illuminance",
        translation_key="illuminance",
        device_class=getattr(SensorDeviceClass, "ILLUMINANCE", None),
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="lx",
        suggested_display_precision=0,
        icon="mdi:brightness-5",
        value_fn=lambda s: s.illuminance_lx,
        attrs_fn=lambda c, s: {"source_entity": c.get_esphome_entity(CONF_ILLUMINANCE_ENTITY)},
    ),
    # Status & progress sensors (3)
    CompanionSensorDescription(
        key="climate_status",
        translation_key="climate_status",
        icon="mdi:heart-pulse",
        value_fn=lambda s: s.climate_status,
        attrs_fn=_climate_status_attrs,
    ),
    CompanionSensorDescription(
        key="phase_progress",
        translation_key="phase_progress",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        icon="mdi:progress-check",
        value_fn=lambda s: s.phase_progress_pct,
        attrs_fn=lambda c, s: {
            "cycle_days": s.cycle_days,
            "phase_days": s.phase_days,
            "next_phase_id": s.next_phase_id,
            "next_phase_name": s.next_phase_name,
        },
    ),
    CompanionSensorDescription(
        key="phase_eta_days",
        translation_key="phase_eta_days",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=1,
        icon="mdi:calendar-clock",
        value_fn=lambda s: s.phase_eta_days,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: GrowBoxCompanionCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([CompanionSensor(coord, desc) for desc in SENSOR_DESCRIPTIONS])


class CompanionSensor(SensorEntity):
    """Sensor exposing optimal bounds, derived physiology, or progress."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: CompanionSensorDescription

    def __init__(
        self,
        coordinator: GrowBoxCompanionCoordinator,
        description: CompanionSensorDescription,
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
    def native_value(self) -> Any:
        snap = self.coordinator.snapshot
        if snap is None:
            return None
        return self.entity_description.value_fn(snap)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        snap = self.coordinator.snapshot
        if snap is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator, snap)
