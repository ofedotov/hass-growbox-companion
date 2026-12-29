"""Coordinator managing plant catalog, cycle state, GDD/DLI, and ESPHome sync."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from datetime import timedelta

from .catalog import PlantCatalog
from .const import (
    CATALOG_STORE_KEY,
    CONF_AIR_HUMIDITY_ENTITY,
    CONF_AIR_TEMP_ENTITY,
    CONF_AIR_VPD_ENTITY,
    CONF_CUSTOM_CATALOG_DIR,
    CONF_DEVICE_ID,
    CONF_EC_ENTITY,
    CONF_ILLUMINANCE_ENTITY,
    CONF_INITIAL_PHASE,
    CONF_INITIAL_PLANT,
    CONF_IS_DAY_ENTITY,
    CONF_LUX_TO_PPFD,
    CONF_NAME,
    CONF_SETPOINT_ENTITIES,
    CONF_SOIL_MOISTURE_ENTITY,
    CONF_SOIL_TEMP_ENTITY,
    DEFAULT_LUX_TO_PPFD,
    DEFAULT_NAME,
    DEFAULT_PLANT_ID,
    DOMAIN,
    INPUT_ENTITY_KEYS,
    SETPOINT_KEYS,
    SETPOINT_PUSH_EPS,
    SETPOINT_TOLERANCE_BY_KEY,
    SETPOINT_TOLERANCE_DEFAULT,
    STORE_VERSION,
    UPDATE_INTERVAL_SECONDS,
)
from .dashboard import generate_dashboard_yaml
from .discovery import discover_esphome_entities, resolve_controller_device_id
from .models import CycleState, Phenophase, PhysiologySnapshot, PlantProfile
from .physiology import accumulate_interval, compute_ppfd, evaluate_physiology

_LOGGER = logging.getLogger(__name__)


def _parse_float_state(hass: HomeAssistant, entity_id: str | None) -> float | None:
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, "", None):
        return None
    try:
        return float(state.state)
    except (ValueError, TypeError):
        return None


def _parse_bool_state(hass: HomeAssistant, entity_id: str | None) -> bool | None:
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, "", None):
        return None
    return state.state == STATE_ON


def _slugify_object_id(name: str) -> str:
    out = []
    prev_us = False
    for ch in name.lower():
        if ch.isalnum():
            out.append(ch)
            prev_us = False
        elif not prev_us:
            out.append("_")
            prev_us = True
    return "".join(out).strip("_") or DOMAIN


class GrowBoxCompanionCoordinator:
    """Central runtime object for one GrowBox Companion config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[Callable[[], None]] = []
        self._state_watch_unsub: Callable[[], None] | None = None
        self._watched_eids: tuple[str, ...] = ()
        self._catalog_store: Store = Store(hass, STORE_VERSION, CATALOG_STORE_KEY)
        self._state_store: Store = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self.catalog = PlantCatalog(custom_dir=self.get_config(CONF_CUSTOM_CATALOG_DIR), autoload=False)
        self.cycle_state: CycleState = CycleState(plant_id=DEFAULT_PLANT_ID, phase_id="germination")
        self.device_id: str = ""
        self.discovered_entities: dict[str, str] = {}
        self.snapshot: PhysiologySnapshot | None = None
        self.drifted_setpoints: list[str] = []
        self.setpoints_synced: bool = True
        self._last_tick_monotonic: float | None = None
        self._last_saved_monotonic: float = 0.0

    @property
    def name(self) -> str:
        return str(self.get_config(CONF_NAME) or self.entry.title or DEFAULT_NAME)

    @property
    def companion_prefix(self) -> str:
        return _slugify_object_id(self.name)

    def get_config(self, key: str, default: Any = None) -> Any:
        if self.entry.options and key in self.entry.options:
            return self.entry.options[key]
        return self.entry.data.get(key, default)

    def get_esphome_entity(self, key: str) -> str | None:
        return self.discovered_entities.get(key)

    def entity_map(self) -> dict[str, str]:
        return dict(self.discovered_entities)

    def _refresh_discovered_entities(self) -> bool:
        merged_cfg = dict(self.entry.data)
        if self.entry.options:
            merged_cfg.update(self.entry.options)
        self.device_id = resolve_controller_device_id(
            self.hass,
            self.get_config(CONF_DEVICE_ID),
            merged_cfg,
        )
        new_map = discover_esphome_entities(self.hass, self.device_id) if self.device_id else {}
        changed = new_map != self.discovered_entities
        self.discovered_entities = new_map

        watched: list[str] = []
        for key in INPUT_ENTITY_KEYS:
            if eid := self.discovered_entities.get(key):
                watched.append(eid)
        for key in SETPOINT_KEYS:
            if eid := self.discovered_entities.get(CONF_SETPOINT_ENTITIES[key]):
                watched.append(eid)
        unique_watched = tuple(dict.fromkeys(watched))

        if unique_watched != self._watched_eids:
            if self._state_watch_unsub is not None:
                self._state_watch_unsub()
                self._state_watch_unsub = None
            self._watched_eids = unique_watched
            if unique_watched:
                self._state_watch_unsub = async_track_state_change_event(
                    self.hass, list(unique_watched), self._on_watched_state_changed
                )
        return changed

    @property
    def active_plant(self) -> PlantProfile:
        plant = self.catalog.get_plant(self.cycle_state.plant_id)
        if plant is None:
            plants = self.catalog.list_plants()
            if not plants:
                raise RuntimeError("GrowBox Companion plant catalog is empty")
            plant = plants[0]
            self.cycle_state.plant_id = plant.id
        return plant

    @property
    def active_phase(self) -> Phenophase:
        plant = self.active_plant
        phase = plant.get_phase(self.cycle_state.phase_id)
        if phase is None:
            phase = plant.phases[0]
            self.cycle_state.phase_id = phase.id
        return phase

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def _remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _remove

    def _notify_listeners(self) -> None:
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:  # pragma: no cover
                _LOGGER.exception("Error notifying listener for %s", self.name)

    async def async_setup(self) -> None:
        await self.hass.async_add_executor_job(self.catalog.reload)
        # Load shared user plant catalog overrides
        raw_catalog = await self._catalog_store.async_load()
        if isinstance(raw_catalog, list):
            self.catalog.load_user_plants(raw_catalog)
        elif isinstance(raw_catalog, dict) and "plants" in raw_catalog:
            self.catalog.load_user_plants(raw_catalog["plants"])

        # Resolve initial defaults
        init_plant_id = str(self.get_config(CONF_INITIAL_PLANT) or DEFAULT_PLANT_ID)
        init_plant = self.catalog.resolve_plant(init_plant_id) or self.catalog.list_plants()[0]
        init_phase_id = str(self.get_config(CONF_INITIAL_PHASE) or init_plant.phases[0].id)
        init_phase = init_plant.get_phase(init_phase_id) or init_plant.phases[0]

        # Load persisted cycle state
        raw_state = await self._state_store.async_load()
        if isinstance(raw_state, dict):
            self.cycle_state = CycleState.from_dict(raw_state, init_plant.id, init_phase.id)
        else:
            self.cycle_state = CycleState(plant_id=init_plant.id, phase_id=init_phase.id)

        # Ensure IDs remain valid against current catalog
        _ = self.active_phase
        self.cycle_state.ensure_dates(date.today())

        # Discover and subscribe strictly to entities exposed by the bound ESPHome growbox_controller device
        self._refresh_discovered_entities()
        bus = getattr(self.hass, "bus", None)
        if bus is not None and hasattr(bus, "async_listen"):
            self._unsubs.append(
                bus.async_listen("entity_registry_updated", self._on_entity_registry_updated)
            )

        self._last_tick_monotonic = time.monotonic()
        self._last_saved_monotonic = self._last_tick_monotonic
        self._unsubs.append(
            async_track_time_interval(
                self.hass,
                self._async_periodic_tick,
                timedelta(seconds=UPDATE_INTERVAL_SECONDS),
            )
        )

        self.refresh_state()

    async def async_unload(self) -> None:
        if self._state_watch_unsub is not None:
            self._state_watch_unsub()
            self._state_watch_unsub = None
        self._watched_eids = ()
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        await self._async_save_state()

    @callback
    def _on_entity_registry_updated(self, event: Event) -> None:
        if self._refresh_discovered_entities():
            self.refresh_state()
            self._notify_listeners()

    @callback
    def _on_watched_state_changed(self, event: Event) -> None:
        self.refresh_state()
        self._notify_listeners()

    async def _async_periodic_tick(self, now: datetime | None = None) -> None:
        now_mono = time.monotonic()
        dt_s = 0.0 if self._last_tick_monotonic is None else max(0.0, min(600.0, now_mono - self._last_tick_monotonic))
        self._last_tick_monotonic = now_mono

        self.integrate_interval(dt_s)
        self.refresh_state()
        self._notify_listeners()

        if (now_mono - self._last_saved_monotonic) >= 300.0:
            await self._async_save_state()
            self._last_saved_monotonic = now_mono

    def integrate_interval(self, dt_s: float, current_date: date | None = None) -> None:
        today = current_date or date.today()
        readings = self._read_inputs()
        primary_temp = readings.get("soil_temp")
        if primary_temp is None:
            primary_temp = readings.get("air_temp")
        accumulate_interval(
            self.cycle_state,
            dt_s,
            primary_temp,
            readings.get("ppfd"),
            self.active_plant,
            today.isoformat(),
        )

    def _read_inputs(self) -> dict[str, float | None]:
        lux = _parse_float_state(self.hass, self.get_esphome_entity(CONF_ILLUMINANCE_ENTITY))
        factor = float(self.get_config(CONF_LUX_TO_PPFD, DEFAULT_LUX_TO_PPFD) or DEFAULT_LUX_TO_PPFD)
        return {
            "soil_temp": _parse_float_state(self.hass, self.get_esphome_entity(CONF_SOIL_TEMP_ENTITY)),
            "air_temp": _parse_float_state(self.hass, self.get_esphome_entity(CONF_AIR_TEMP_ENTITY)),
            "air_humidity": _parse_float_state(self.hass, self.get_esphome_entity(CONF_AIR_HUMIDITY_ENTITY)),
            "air_vpd": _parse_float_state(self.hass, self.get_esphome_entity(CONF_AIR_VPD_ENTITY)),
            "soil_moisture": _parse_float_state(self.hass, self.get_esphome_entity(CONF_SOIL_MOISTURE_ENTITY)),
            "illuminance": lux,
            "ppfd": compute_ppfd(lux, factor),
            "ec": _parse_float_state(self.hass, self.get_esphome_entity(CONF_EC_ENTITY)),
        }

    def _resolve_is_day(self) -> bool:
        val = _parse_bool_state(self.hass, self.get_esphome_entity(CONF_IS_DAY_ENTITY))
        if val is not None:
            return val
        # Fallback if ESPHome is_day entity is not exposed
        hour = datetime.now().hour
        photoperiod = self.active_phase.setpoints.photoperiod_hours
        if photoperiod <= 0.0:
            return False
        if photoperiod >= 24.0:
            return True
        start_h = 7.0
        end_h = (start_h + photoperiod) % 24.0
        if start_h < end_h:
            return start_h <= hour < end_h
        return hour >= start_h or hour < end_h

    def check_setpoints_synced(self) -> tuple[bool, list[str]]:
        """Compare live ESPHome number.* states against active phase targets."""
        sp = self.active_phase.setpoints
        drifted: list[str] = []
        for key in SETPOINT_KEYS:
            eid = self.get_esphome_entity(CONF_SETPOINT_ENTITIES[key])
            if not eid:
                continue
            live = _parse_float_state(self.hass, eid)
            if live is None:
                continue
            target = float(getattr(sp, key))
            tol = SETPOINT_TOLERANCE_BY_KEY.get(key, SETPOINT_TOLERANCE_DEFAULT)
            if abs(live - target) > tol:
                drifted.append(key)
        return (len(drifted) == 0, drifted)

    def refresh_state(self, now_date: date | None = None) -> PhysiologySnapshot:
        self._refresh_discovered_entities()
        today = now_date or date.today()
        readings = self._read_inputs()
        is_day = self._resolve_is_day()
        self.snapshot = evaluate_physiology(
            phase=self.active_phase,
            plant=self.active_plant,
            cycle_state=self.cycle_state,
            readings=readings,
            is_day=is_day,
            now_date=today,
        )
        synced, drifted = self.check_setpoints_synced()
        self.setpoints_synced = synced
        self.drifted_setpoints = drifted
        return self.snapshot

    async def _async_save_state(self) -> None:
        await self._state_store.async_save(self.cycle_state.to_dict())

    async def _async_save_catalog(self) -> None:
        await self._catalog_store.async_save(self.catalog.export_user_plants())

    async def async_select_plant(self, plant_id_or_name: str, push: bool = True) -> bool:
        plant = self.catalog.resolve_plant(plant_id_or_name)
        if plant is None:
            _LOGGER.warning("Unknown plant '%s'", plant_id_or_name)
            return False
        self.cycle_state.plant_id = plant.id
        self.cycle_state.phase_id = plant.phases[0].id
        self.cycle_state.phase_started_date = date.today().isoformat()
        if push:
            await self.async_apply_setpoints()
        else:
            self.refresh_state()
            await self._async_save_state()
            self._notify_listeners()
        return True

    async def async_select_phase(self, phase_id_or_name: str, push: bool = True) -> bool:
        plant = self.active_plant
        phase = plant.get_phase(phase_id_or_name) or plant.get_phase_by_name(phase_id_or_name)
        if phase is None:
            _LOGGER.warning("Unknown phase '%s' for plant '%s'", phase_id_or_name, plant.id)
            return False
        self.cycle_state.phase_id = phase.id
        self.cycle_state.phase_started_date = date.today().isoformat()
        if push:
            await self.async_apply_setpoints()
        else:
            self.refresh_state()
            await self._async_save_state()
            self._notify_listeners()
        return True

    async def async_apply_setpoints(self) -> list[str]:
        """Push active phase setpoints to ESPHome growbox_controller number.* entities."""
        self._refresh_discovered_entities()
        sp = self.active_phase.setpoints
        pushed: list[str] = []

        for key in SETPOINT_KEYS:
            eid = self.get_esphome_entity(CONF_SETPOINT_ENTITIES[key])
            if not eid:
                continue
            state = self.hass.states.get(eid)
            if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
                _LOGGER.debug("Skipping unavailable setpoint entity %s", eid)
                continue

            target = float(getattr(sp, key))
            attrs = getattr(state, "attributes", {}) or {}
            if "min" in attrs:
                try:
                    target = max(float(attrs["min"]), target)
                except (ValueError, TypeError):
                    pass
            if "max" in attrs:
                try:
                    target = min(float(attrs["max"]), target)
                except (ValueError, TypeError):
                    pass

            try:
                current = float(state.state)
                if abs(current - target) <= SETPOINT_PUSH_EPS:
                    continue
            except (ValueError, TypeError):
                pass

            await self.hass.services.async_call(
                "number",
                "set_value",
                {"entity_id": eid, "value": round(target, 2)},
                blocking=True,
            )
            pushed.append(key)

        self.cycle_state.last_synced_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.refresh_state()
        await self._async_save_state()
        self._notify_listeners()
        return pushed

    async def async_advance_phase(self) -> bool:
        next_ph = self.active_plant.next_phase(self.active_phase.id)
        if next_ph is None:
            _LOGGER.info("Plant '%s' is already in final phase '%s'", self.active_plant.id, self.active_phase.id)
            return False
        return await self.async_select_phase(next_ph.id, push=True)

    async def async_reset_cycle(self, sow_date: date | None = None, push: bool = False) -> None:
        dt = sow_date or date.today()
        iso = dt.isoformat()
        plant = self.active_plant
        self.cycle_state.phase_id = plant.phases[0].id
        self.cycle_state.sow_date = iso
        self.cycle_state.phase_started_date = iso
        self.cycle_state.daily_gdd = 0.0
        self.cycle_state.cumulative_gdd = 0.0
        self.cycle_state.daily_dli = 0.0
        self.cycle_state.cumulative_dli = 0.0
        self.cycle_state.last_day_key = date.today().isoformat()
        if push:
            await self.async_apply_setpoints()
        else:
            self.refresh_state()
            await self._async_save_state()
            self._notify_listeners()

    async def async_set_sow_date(self, new_date: date) -> None:
        self.cycle_state.sow_date = new_date.isoformat()
        self.refresh_state()
        await self._async_save_state()
        self._notify_listeners()

    async def async_set_cycle_state(
        self,
        *,
        sow_date: date | None = None,
        phase_started_date: date | None = None,
        cumulative_gdd: float | None = None,
        daily_gdd: float | None = None,
        cumulative_dli: float | None = None,
        daily_dli: float | None = None,
    ) -> None:
        if sow_date is not None:
            self.cycle_state.sow_date = sow_date.isoformat()
        if phase_started_date is not None:
            self.cycle_state.phase_started_date = phase_started_date.isoformat()
        if cumulative_gdd is not None:
            self.cycle_state.cumulative_gdd = max(0.0, float(cumulative_gdd))
        if daily_gdd is not None:
            self.cycle_state.daily_gdd = max(0.0, float(daily_gdd))
        if cumulative_dli is not None:
            self.cycle_state.cumulative_dli = max(0.0, float(cumulative_dli))
        if daily_dli is not None:
            self.cycle_state.daily_dli = max(0.0, float(daily_dli))
        self.cycle_state.last_day_key = date.today().isoformat()
        self.refresh_state()
        await self._async_save_state()
        self._notify_listeners()

    async def async_upsert_plant(self, plant: PlantProfile) -> None:
        self.catalog.upsert_user_plant(plant)
        await self._async_save_catalog()
        self.refresh_state()
        self._notify_listeners()

    async def async_delete_plant(self, plant_id: str) -> str:
        result = self.catalog.delete_user_plant(plant_id)
        if result != "not_found":
            await self._async_save_catalog()
            _ = self.active_phase
            self.refresh_state()
            await self._async_save_state()
            self._notify_listeners()
        return result

    async def async_reload_catalog(self) -> None:
        await self.hass.async_add_executor_job(
            self.catalog.set_custom_dir, self.get_config(CONF_CUSTOM_CATALOG_DIR)
        )
        raw_catalog = await self._catalog_store.async_load()
        if isinstance(raw_catalog, list):
            self.catalog.load_user_plants(raw_catalog)
        elif isinstance(raw_catalog, dict) and "plants" in raw_catalog:
            self.catalog.load_user_plants(raw_catalog["plants"])
        _ = self.active_phase
        self.refresh_state()
        self._notify_listeners()

    def build_dashboard_yaml(
        self,
        title: str | None = None,
        hours_to_show: int = 24,
        include_schematic: bool = False,
    ) -> str:
        return generate_dashboard_yaml(
            title=title or self.name,
            entity_map=self.entity_map(),
            companion_prefix=self.companion_prefix,
            hours_to_show=hours_to_show,
            include_schematic=include_schematic,
        )
