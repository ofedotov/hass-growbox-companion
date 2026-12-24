"""Constants for the GrowBox Companion integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "growbox_companion"
VERSION = "1.2.0"
STATIC_URL_BASE = f"/{DOMAIN}/static"
CARD_JS_FILENAME = "growbox-schematic-card.js"

PLATFORMS: list[Platform] = [
    Platform.SELECT,
    Platform.BUTTON,
    Platform.DATE,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]

# Config & option keys
CONF_NAME = "name"
CONF_DEVICE_ID = "device_id"
CONF_INITIAL_PLANT = "initial_plant"
CONF_INITIAL_PHASE = "initial_phase"
CONF_LUX_TO_PPFD = "lux_to_ppfd"
CONF_CUSTOM_CATALOG_DIR = "custom_catalog_dir"
CONF_TEMP_PRIMARY_SOURCE = "temp_primary_source"

DEFAULT_NAME = "GrowBox Companion"
DEFAULT_LUX_TO_PPFD = 0.017
DEFAULT_PLANT_ID = "paulownia"
DEFAULT_TEMP_PRIMARY_SOURCE = "soil_or_air"

# Input sensor entity keys
CONF_SOIL_TEMP_ENTITY = "soil_temp_entity"
CONF_AIR_TEMP_ENTITY = "air_temp_entity"
CONF_AIR_HUMIDITY_ENTITY = "air_humidity_entity"
CONF_AIR_VPD_ENTITY = "air_vpd_entity"
CONF_SOIL_MOISTURE_ENTITY = "soil_moisture_entity"
CONF_ILLUMINANCE_ENTITY = "illuminance_entity"
CONF_EC_ENTITY = "ec_entity"
CONF_IS_DAY_ENTITY = "is_day_entity"

INPUT_ENTITY_KEYS: tuple[str, ...] = (
    CONF_SOIL_TEMP_ENTITY,
    CONF_AIR_TEMP_ENTITY,
    CONF_AIR_HUMIDITY_ENTITY,
    CONF_AIR_VPD_ENTITY,
    CONF_SOIL_MOISTURE_ENTITY,
    CONF_ILLUMINANCE_ENTITY,
    CONF_EC_ENTITY,
    CONF_IS_DAY_ENTITY,
)

# ESPHome setpoint number.* keys (matching esphome-growbox-controller)
SETPOINT_KEYS: tuple[str, ...] = (
    "photoperiod_hours",
    "day_target_temp",
    "night_target_temp",
    "target_vpd",
    "circulation_day_speed",
    "circulation_night_speed",
    "exhaust_base_speed",
    "start_moisture",
    "target_moisture",
)

CONF_SETPOINT_ENTITIES: dict[str, str] = {
    key: f"number_{key}" for key in SETPOINT_KEYS
}

# Optional ESPHome status entity keys for dashboard generation
CONF_FAULT_LOCKOUT_ENTITY = "fault_lockout_entity"
CONF_WATERING_LOCKOUT_ENTITY = "watering_lockout_entity"
CONF_HUMIDIFIER_LOCKOUT_ENTITY = "humidifier_lockout_entity"
CONF_HUMIDIFIER_EMPTY_ENTITY = "humidifier_empty_entity"
CONF_OVERHEAT_ACTIVE_ENTITY = "overheat_active_entity"
CONF_WATERING_STATUS_ENTITY = "watering_status_entity"
CONF_HUMIDIFIER_TANKS_ENTITY = "humidifier_tanks_entity"
CONF_HEAT_DUTY_ENTITY = "heat_duty_entity"
CONF_DAILY_PUMPED_ENTITY = "daily_pumped_entity"

# Optional ESPHome auto-mode switch keys for dashboard quick tiles
CONF_AUTO_PHOTOPERIOD_ENTITY = "auto_photoperiod_entity"
CONF_AUTO_HEATING_ENTITY = "auto_heating_entity"
CONF_AUTO_HUMIDIFIER_ENTITY = "auto_humidifier_entity"
CONF_AUTO_CIRCULATION_ENTITY = "auto_circulation_entity"
CONF_AUTO_EXHAUST_ENTITY = "auto_exhaust_entity"
CONF_AUTO_WATERING_ENTITY = "auto_watering_entity"

STATUS_ENTITY_KEYS: tuple[str, ...] = (
    CONF_FAULT_LOCKOUT_ENTITY,
    CONF_WATERING_LOCKOUT_ENTITY,
    CONF_HUMIDIFIER_LOCKOUT_ENTITY,
    CONF_HUMIDIFIER_EMPTY_ENTITY,
    CONF_OVERHEAT_ACTIVE_ENTITY,
    CONF_WATERING_STATUS_ENTITY,
    CONF_HUMIDIFIER_TANKS_ENTITY,
    CONF_HEAT_DUTY_ENTITY,
    CONF_DAILY_PUMPED_ENTITY,
    CONF_AUTO_PHOTOPERIOD_ENTITY,
    CONF_AUTO_HEATING_ENTITY,
    CONF_AUTO_HUMIDIFIER_ENTITY,
    CONF_AUTO_CIRCULATION_ENTITY,
    CONF_AUTO_EXHAUST_ENTITY,
    CONF_AUTO_WATERING_ENTITY,
)

ALL_ENTITY_MAPPING_KEYS: tuple[str, ...] = (
    INPUT_ENTITY_KEYS + tuple(CONF_SETPOINT_ENTITIES.values()) + STATUS_ENTITY_KEYS
)

# Storage constants
STORE_VERSION = 1
CATALOG_STORE_KEY = f"{DOMAIN}.user_catalog"

# Sync tolerances
SETPOINT_TOLERANCE_DEFAULT = 0.05
SETPOINT_TOLERANCE_BY_KEY: dict[str, float] = {
    "target_vpd": 0.02,
}
SETPOINT_PUSH_EPS = 0.01

# Interval for GDD / DLI integration
UPDATE_INTERVAL_SECONDS = 60

# Service names
SERVICE_APPLY_PHASE_SETPOINTS = "apply_phase_setpoints"
SERVICE_ADVANCE_PHASE = "advance_phase"
SERVICE_RESET_CYCLE = "reset_cycle"
SERVICE_SET_SOW_DATE = "set_sow_date"
SERVICE_SET_CYCLE_STATE = "set_cycle_state"
SERVICE_UPSERT_PLANT = "upsert_plant"
SERVICE_DELETE_PLANT = "delete_plant"
SERVICE_RELOAD_CATALOG = "reload_catalog"
SERVICE_GENERATE_DASHBOARD = "generate_dashboard"

# Physical validity bounds for universal multi-sensor median pools (matching esphome-growbox-controller)
SENSOR_POOL_BOUNDS: dict[str, tuple[float, float]] = {
    CONF_SOIL_TEMP_ENTITY: (-55.0, 100.0),
    CONF_AIR_TEMP_ENTITY: (-55.0, 100.0),
    CONF_AIR_HUMIDITY_ENTITY: (0.0, 100.0),
    CONF_AIR_VPD_ENTITY: (0.0, 10.0),
    CONF_SOIL_MOISTURE_ENTITY: (5.0, 100.0),
    CONF_ILLUMINANCE_ENTITY: (0.0, 1000000.0),
    CONF_EC_ENTITY: (1.0, 50000.0),
}

# ESPHome physical bounds (matching esphome-growbox-controller)
BOUNDS_PHOTOPERIOD = (0.0, 24.0)
BOUNDS_TEMP_C = (5.0, 45.0)
BOUNDS_VPD_KPA = (0.10, 3.00)
BOUNDS_FAN_PCT = (0.0, 100.0)
BOUNDS_MOISTURE_PCT = (5.0, 95.0)
