"""Auto-discovery of ESPHome growbox_controller entities via HA device registry."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_AIR_HUMIDITY_ENTITY,
    CONF_AIR_TEMP_ENTITY,
    CONF_AIR_VPD_ENTITY,
    CONF_AUTO_CIRCULATION_ENTITY,
    CONF_AUTO_EXHAUST_ENTITY,
    CONF_AUTO_HEATING_ENTITY,
    CONF_AUTO_HUMIDIFIER_ENTITY,
    CONF_AUTO_PHOTOPERIOD_ENTITY,
    CONF_AUTO_WATERING_ENTITY,
    CONF_DAILY_PUMPED_ENTITY,
    CONF_EC_ENTITY,
    CONF_FAULT_LOCKOUT_ENTITY,
    CONF_HEAT_DUTY_ENTITY,
    CONF_HUMIDIFIER_EMPTY_ENTITY,
    CONF_HUMIDIFIER_LOCKOUT_ENTITY,
    CONF_HUMIDIFIER_TANKS_ENTITY,
    CONF_ILLUMINANCE_ENTITY,
    CONF_IS_DAY_ENTITY,
    CONF_OVERHEAT_ACTIVE_ENTITY,
    CONF_SETPOINT_ENTITIES,
    CONF_SOIL_MOISTURE_ENTITY,
    CONF_SOIL_TEMP_ENTITY,
    CONF_WATERING_LOCKOUT_ENTITY,
    CONF_WATERING_STATUS_ENTITY,
    SETPOINT_KEYS,
)

# Canonical ESPHome growbox_controller entity suffixes (domain-agnostic, zero raw probe names)
_SENSOR_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (CONF_SOIL_TEMP_ENTITY, "sensor", ("soil_temperature", "soil_temp")),
    (CONF_AIR_TEMP_ENTITY, "sensor", ("air_temperature", "air_temp")),
    (CONF_AIR_HUMIDITY_ENTITY, "sensor", ("air_humidity", "air_rh")),
    (CONF_AIR_VPD_ENTITY, "sensor", ("air_vpd",)),
    (CONF_SOIL_MOISTURE_ENTITY, "sensor", ("soil_moisture",)),
    (CONF_ILLUMINANCE_ENTITY, "sensor", ("canopy_illuminance", "illuminance")),
    (CONF_EC_ENTITY, "sensor", ("soil_conductivity", "conductivity", "soil_ec")),
    (CONF_IS_DAY_ENTITY, "binary_sensor", ("is_day",)),
    (CONF_FAULT_LOCKOUT_ENTITY, "binary_sensor", ("fault_lockout",)),
    (CONF_WATERING_LOCKOUT_ENTITY, "binary_sensor", ("watering_lockout",)),
    (CONF_HUMIDIFIER_LOCKOUT_ENTITY, "binary_sensor", ("humidifier_lockout",)),
    (CONF_HUMIDIFIER_EMPTY_ENTITY, "binary_sensor", ("humidifier_empty",)),
    (CONF_OVERHEAT_ACTIVE_ENTITY, "binary_sensor", ("overheat_active",)),
    (CONF_WATERING_STATUS_ENTITY, "text_sensor", ("watering_status",)),
    (CONF_WATERING_STATUS_ENTITY, "sensor", ("watering_status",)),
    (CONF_HUMIDIFIER_TANKS_ENTITY, "text_sensor", ("humidifier_tanks",)),
    (CONF_HUMIDIFIER_TANKS_ENTITY, "sensor", ("humidifier_tanks",)),
    (CONF_HEAT_DUTY_ENTITY, "sensor", ("heat_mat_ssr_duty", "heat_duty")),
    (CONF_DAILY_PUMPED_ENTITY, "sensor", ("daily_pumped",)),
    (CONF_AUTO_PHOTOPERIOD_ENTITY, "switch", ("auto_photoperiod",)),
    (CONF_AUTO_HEATING_ENTITY, "switch", ("auto_heating_ssr", "auto_heating")),
    (CONF_AUTO_HUMIDIFIER_ENTITY, "switch", ("auto_humidifier_vpd", "auto_humidifier")),
    (CONF_AUTO_CIRCULATION_ENTITY, "switch", ("auto_circulation",)),
    (CONF_AUTO_EXHAUST_ENTITY, "switch", ("auto_exhaust",)),
    (CONF_AUTO_WATERING_ENTITY, "switch", ("auto_watering",)),
)


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _entry_matches_suffix(entry: Any, suffix: str) -> bool:
    obj_id = entry.entity_id.split(".", 1)[1] if "." in entry.entity_id else entry.entity_id
    norm_obj = _normalize(obj_id)
    if norm_obj == suffix or norm_obj.endswith(f"_{suffix}"):
        return True
    uid = getattr(entry, "unique_id", None) or ""
    norm_uid = _normalize(uid)
    if norm_uid == suffix or norm_uid.endswith(f"_{suffix}"):
        return True
    orig_name = getattr(entry, "original_name", None) or ""
    norm_name = _normalize(orig_name)
    if norm_name == suffix or norm_name.endswith(f"_{suffix}"):
        return True
    return False


def discover_esphome_entities(hass: HomeAssistant, device_id: str) -> dict[str, str]:
    """Auto-discover ESPHome growbox_controller entities bound to device_id."""
    if not device_id:
        return {}
    registry = er.async_get(hass)
    entries = er.async_entries_for_device(registry, device_id)
    enabled = [e for e in entries if getattr(e, "disabled_by", None) is None]

    discovered: dict[str, str] = {}

    # 1. Match 9 ESPHome setpoint number.* entities
    for key in SETPOINT_KEYS:
        conf_key = CONF_SETPOINT_ENTITIES[key]
        for entry in enabled:
            domain = entry.entity_id.split(".", 1)[0]
            if domain != "number":
                continue
            if _entry_matches_suffix(entry, key):
                discovered[conf_key] = entry.entity_id
                break

    # 2. Match sensors, binary sensors, text sensors, switches
    for conf_key, expected_domain, suffixes in _SENSOR_RULES:
        if conf_key in discovered:
            continue
        matched: str | None = None
        for suffix in suffixes:
            for entry in enabled:
                domain = entry.entity_id.split(".", 1)[0]
                if domain != expected_domain:
                    continue
                if _entry_matches_suffix(entry, suffix):
                    matched = entry.entity_id
                    break
            if matched:
                break
        if matched:
            discovered[conf_key] = matched

    # 3. Fallback matching by original_device_class on the same ESPHome controller device
    device_class_fallbacks = (
        (CONF_SOIL_TEMP_ENTITY, "sensor", "temperature", ("soil", "seedbed", "root")),
        (CONF_AIR_TEMP_ENTITY, "sensor", "temperature", ("air", "box")),
        (CONF_AIR_HUMIDITY_ENTITY, "sensor", "humidity", ()),
        (CONF_SOIL_MOISTURE_ENTITY, "sensor", "moisture", ()),
        (CONF_ILLUMINANCE_ENTITY, "sensor", "illuminance", ()),
    )
    for conf_key, expected_domain, dev_cls, hints in device_class_fallbacks:
        if conf_key in discovered:
            continue
        for entry in enabled:
            domain = entry.entity_id.split(".", 1)[0]
            if domain != expected_domain:
                continue
            if getattr(entry, "original_device_class", None) != dev_cls:
                continue
            if entry.entity_id in discovered.values():
                continue
            hay = _normalize(f"{entry.entity_id} {getattr(entry, 'original_name', '') or ''}")
            if hints and not any(h in hay for h in hints):
                continue
            discovered[conf_key] = entry.entity_id
            break

    return discovered


def is_valid_controller_discovery(discovered: dict[str, str]) -> bool:
    """Return True only if discovered entities include growbox_controller setpoints or auto loops."""
    if not discovered:
        return False
    for key in SETPOINT_KEYS:
        if CONF_SETPOINT_ENTITIES[key] in discovered:
            return True
    controller_markers = (
        CONF_IS_DAY_ENTITY,
        CONF_WATERING_STATUS_ENTITY,
        CONF_AUTO_PHOTOPERIOD_ENTITY,
        CONF_AUTO_HEATING_ENTITY,
        CONF_AUTO_HUMIDIFIER_ENTITY,
        CONF_AUTO_WATERING_ENTITY,
    )
    return any(m in discovered for m in controller_markers)


def resolve_controller_device_id(
    hass: HomeAssistant,
    configured_device_id: str | None,
    legacy_config: dict[str, Any] | None = None,
) -> str:
    """Resolve the bound ESPHome growbox_controller device_id (with legacy v1.x fallback)."""
    if configured_device_id and str(configured_device_id).strip():
        return str(configured_device_id).strip()

    registry = er.async_get(hass)
    raw_entries = getattr(registry, "entities", None)
    if isinstance(raw_entries, dict):
        all_entries = list(raw_entries.values())
    else:
        all_entries = list(getattr(registry, "entries", []) or [])

    by_eid = {e.entity_id: e for e in all_entries if getattr(e, "entity_id", None)}
    if legacy_config:
        for key in SETPOINT_KEYS:
            eid = legacy_config.get(CONF_SETPOINT_ENTITIES[key])
            if isinstance(eid, str) and eid in by_eid and getattr(by_eid[eid], "device_id", None):
                return str(by_eid[eid].device_id)

    # Fallback: if exactly one device in HA exposes growbox_controller setpoints, bind to it
    candidate_devs: set[str] = set()
    for entry in all_entries:
        dev_id = getattr(entry, "device_id", None)
        if not dev_id or getattr(entry, "disabled_by", None) is not None:
            continue
        if entry.entity_id.startswith("number.") and _entry_matches_suffix(entry, "start_moisture"):
            candidate_devs.add(str(dev_id))
    if len(candidate_devs) == 1:
        return next(iter(candidate_devs))
    return ""
