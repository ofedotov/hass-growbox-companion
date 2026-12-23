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

# (config_key, expected_domain, suffix_candidates)
_SENSOR_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (CONF_SOIL_TEMP_ENTITY, "sensor", ("soil_temperature", "soil_temp", "bab8_temperature", "seedbed_temperature")),
    (CONF_AIR_TEMP_ENTITY, "sensor", ("air_temperature", "air_temp", "box_air_temp")),
    (CONF_AIR_HUMIDITY_ENTITY, "sensor", ("air_humidity", "air_rh", "box_air_rh", "humidity")),
    (CONF_AIR_VPD_ENTITY, "sensor", ("air_vpd", "vpd")),
    (CONF_SOIL_MOISTURE_ENTITY, "sensor", ("soil_moisture", "bab8_moisture", "moisture")),
    (CONF_ILLUMINANCE_ENTITY, "sensor", ("illuminance", "ambient_lux", "bab8_illuminance", "lux")),
    (CONF_EC_ENTITY, "sensor", ("conductivity", "soil_ec", "bab8_conductivity", "ec")),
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
    (CONF_AUTO_CIRCULATION_ENTITY, "switch", ("auto_circulation", "auto_mist_blower", "auto_blower")),
    (CONF_AUTO_EXHAUST_ENTITY, "switch", ("auto_exhaust", "auto_exhaust_fan")),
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

    # 3. Fallback matching by original_device_class for temperature/humidity/moisture/illuminance
    device_class_fallbacks = (
        (CONF_SOIL_TEMP_ENTITY, "sensor", "temperature", ("soil", "seedbed", "root", "bab8")),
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
