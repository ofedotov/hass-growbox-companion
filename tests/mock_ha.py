"""Minimal Home Assistant & voluptuous stubs for host unit tests."""

from __future__ import annotations

import importlib
import sys
import types
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Callable


def _ensure_module(name: str) -> types.ModuleType:
    if name in sys.modules:
        return sys.modules[name]
    mod = types.ModuleType(name)
    sys.modules[name] = mod
    if "." in name:
        parent_name, attr = name.rsplit(".", 1)
        parent = _ensure_module(parent_name)
        setattr(parent, attr, mod)
    return mod


class FakeState:
    def __init__(self, entity_id: str, state: str, attributes: dict[str, Any] | None = None) -> None:
        self.entity_id = entity_id
        self.state = str(state)
        self.attributes = attributes or {}


class FakeStates:
    def __init__(self) -> None:
        self._data: dict[str, FakeState] = {}
        self._listeners: list[tuple[list[str], Callable[[Any], None]]] = []

    def get(self, entity_id: str) -> FakeState | None:
        return self._data.get(entity_id)

    def set(self, entity_id: str, value: Any, attributes: dict[str, Any] | None = None) -> None:
        st = FakeState(entity_id, str(value), attributes)
        self._data[entity_id] = st
        for entity_ids, cb in list(self._listeners):
            if entity_id in entity_ids:
                cb(types.SimpleNamespace(data={"entity_id": entity_id, "new_state": st}))

    def add_listener(self, entity_ids: list[str], cb: Callable[[Any], None]) -> Callable[[], None]:
        item = (list(entity_ids), cb)
        self._listeners.append(item)

        def _remove() -> None:
            if item in self._listeners:
                self._listeners.remove(item)

        return _remove


class FakeServices:
    def __init__(self, states: FakeStates) -> None:
        self._states = states
        self._handlers: dict[tuple[str, str], tuple[Callable[..., Any], Any]] = {}
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def async_register(
        self,
        domain: str,
        service: str,
        handler: Callable[..., Any],
        schema: Any = None,
        supports_response: Any = None,
    ) -> None:
        self._handlers[(domain, service)] = (handler, supports_response)

    def async_remove(self, domain: str, service: str) -> None:
        self._handlers.pop((domain, service), None)

    def has_service(self, domain: str, service: str) -> bool:
        return (domain, service) in self._handlers

    async def async_call(
        self,
        domain: str,
        service: str,
        service_data: dict[str, Any] | None = None,
        blocking: bool = False,
        return_response: bool = False,
    ) -> Any:
        data = dict(service_data or {})
        self.calls.append((domain, service, data))
        if (domain, service) == ("number", "set_value"):
            eid = data["entity_id"]
            val = data["value"]
            prev = self._states.get(eid)
            attrs = prev.attributes if prev else {}
            self._states.set(eid, str(val), attrs)
            return None
        if (domain, service) in self._handlers:
            handler, _ = self._handlers[(domain, service)]
            call = types.SimpleNamespace(data=data)
            res = handler(call)
            if hasattr(res, "__await__"):
                return await res
            return res
        return None


class FakeStoreData:
    buckets: dict[str, Any] = {}


class FakeStore:
    def __init__(self, hass: Any, version: int, key: str) -> None:
        self.hass = hass
        self.version = version
        self.key = key

    async def async_load(self) -> Any:
        return self.hass._stores.get(self.key)

    async def async_save(self, data: Any) -> None:
        self.hass._stores[self.key] = data


@dataclass
class FakeRegistryEntry:
    entity_id: str
    device_id: str
    unique_id: str = ""
    original_name: str = ""
    original_device_class: str | None = None
    disabled_by: str | None = None


class FakeEntityRegistry:
    def __init__(self) -> None:
        self.entries: list[FakeRegistryEntry] = []


@dataclass
class FakeDeviceEntry:
    id: str
    config_entries: set[str] = field(default_factory=set)


class FakeDeviceRegistry:
    def __init__(self) -> None:
        self.devices: dict[str, FakeDeviceEntry] = {}

    def async_get(self, device_id: str) -> FakeDeviceEntry | None:
        return self.devices.get(device_id)


class FakeConfigEntries:
    def __init__(self, hass: Any = None) -> None:
        self._hass = hass
        self.forwarded: list[tuple[str, list[Any]]] = []
        self.reloaded: list[str] = []
        self.entities: list[Any] = []

    async def async_forward_entry_setups(self, entry: Any, platforms: list[Any]) -> None:
        self.forwarded.append((entry.entry_id, list(platforms)))
        for plat in platforms:
            mod = importlib.import_module(f"growbox_companion.{str(plat)}")
            await mod.async_setup_entry(self._hass, entry, lambda ents: self.entities.extend(ents))

    async def async_unload_platforms(self, entry: Any, platforms: list[Any]) -> bool:
        return True

    async def async_reload(self, entry_id: str) -> None:
        self.reloaded.append(entry_id)


class FakeConfigEntry:
    def __init__(self, entry_id: str, title: str, data: dict[str, Any], options: dict[str, Any] | None = None) -> None:
        self.entry_id = entry_id
        self.title = title
        self.data = dict(data)
        self.options = dict(options or {})
        self._unloads: list[Callable[[], None]] = []

    def async_on_unload(self, cb: Callable[[], None]) -> None:
        self._unloads.append(cb)

    def add_update_listener(self, cb: Callable[..., Any]) -> Callable[[], None]:
        return lambda: None


class FakeHttp:
    def __init__(self) -> None:
        self.static_paths: list[Any] = []

    async def async_register_static_paths(self, configs: list[Any]) -> None:
        self.static_paths.extend(configs)


class FakeEventBus:
    def __init__(self) -> None:
        self._listeners: dict[str, list[Callable[[Any], None]]] = {}

    def async_listen(self, event_type: str, cb: Callable[[Any], None]) -> Callable[[], None]:
        bucket = self._listeners.setdefault(event_type, [])
        bucket.append(cb)

        def _remove() -> None:
            if cb in bucket:
                bucket.remove(cb)

        return _remove

    def fire(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        ev = types.SimpleNamespace(event_type=event_type, data=data or {})
        for cb in list(self._listeners.get(event_type, [])):
            cb(ev)


class FakeHass:
    def __init__(self) -> None:
        self.data: dict[str, Any] = {}
        self.bus = FakeEventBus()
        self.http = FakeHttp()
        self.extra_js_urls: list[str] = []
        self.states = FakeStates()
        self.services = FakeServices(self.states)
        self.config_entries = FakeConfigEntries(self)
        self.entity_registry = FakeEntityRegistry()
        self.device_registry = FakeDeviceRegistry()
        self._stores: dict[str, Any] = {}
        self.intervals: list[Callable[..., Any]] = []

    async def async_add_executor_job(self, target: Callable[..., Any], *args: Any) -> Any:
        return target(*args)


def install_mock_ha() -> None:
    """Install minimal Home Assistant and voluptuous stub modules into sys.modules."""
    # voluptuous stub
    vol = _ensure_module("voluptuous")

    class _Marker:
        def __init__(self, key: Any, default: Any = None) -> None:
            self.schema = key
            self.default = default

    vol.Optional = lambda key, default=None: _Marker(key, default)
    vol.Required = lambda key, default=None: _Marker(key, default)
    vol.Schema = lambda mapping: mapping
    vol.Coerce = lambda t: t
    vol.Any = lambda *args: args

    # homeassistant root + const
    ha = _ensure_module("homeassistant")
    _ = ha
    const = _ensure_module("homeassistant.const")

    class Platform(StrEnum):
        SELECT = "select"
        BUTTON = "button"
        DATE = "date"
        SENSOR = "sensor"
        BINARY_SENSOR = "binary_sensor"

    class UnitOfTemperature(StrEnum):
        CELSIUS = "°C"

    class UnitOfTime(StrEnum):
        DAYS = "d"

    class UnitOfConductivity(StrEnum):
        MICROSIEMENS_PER_CM = "µS/cm"

    const.Platform = Platform
    const.STATE_ON = "on"
    const.STATE_OFF = "off"
    const.STATE_UNKNOWN = "unknown"
    const.STATE_UNAVAILABLE = "unavailable"
    const.PERCENTAGE = "%"
    const.UnitOfConductivity = UnitOfConductivity
    const.UnitOfTemperature = UnitOfTemperature
    const.UnitOfTime = UnitOfTime

    # exceptions
    exc = _ensure_module("homeassistant.exceptions")

    class HomeAssistantError(Exception):
        pass

    exc.HomeAssistantError = HomeAssistantError

    # core
    core = _ensure_module("homeassistant.core")

    class SupportsResponse(StrEnum):
        NONE = "none"
        OPTIONAL = "optional"
        ONLY = "only"

    core.HomeAssistant = FakeHass
    core.Event = Any
    core.ServiceCall = Any
    core.SupportsResponse = SupportsResponse
    core.callback = lambda fn: fn

    # config_entries
    ce = _ensure_module("homeassistant.config_entries")

    class ConfigFlow:
        VERSION = 1

        def __init_subclass__(cls, domain: str = "", **kwargs: Any) -> None:
            cls.domain = domain

        def async_show_form(self, step_id: str, data_schema: Any = None, errors: dict[str, str] | None = None):
            return {"type": "form", "step_id": step_id, "data_schema": data_schema, "errors": errors or {}}

        def async_create_entry(self, title: str, data: dict[str, Any]):
            return {"type": "create_entry", "title": title, "data": data}

        def async_show_menu(self, step_id: str, menu_options: list[str]):
            return {"type": "menu", "step_id": step_id, "menu_options": menu_options}

        def async_abort(self, reason: str):
            return {"type": "abort", "reason": reason}

    class OptionsFlow(ConfigFlow):
        pass

    ce.ConfigEntry = FakeConfigEntry
    ce.ConfigFlow = ConfigFlow
    ce.OptionsFlow = OptionsFlow

    # helpers
    helpers = _ensure_module("homeassistant.helpers")
    _ = helpers

    er_mod = _ensure_module("homeassistant.helpers.entity_registry")
    er_mod.async_get = lambda hass: hass.entity_registry
    er_mod.async_entries_for_device = lambda reg, dev_id: [e for e in reg.entries if e.device_id == dev_id]

    dr_mod = _ensure_module("homeassistant.helpers.device_registry")
    dr_mod.DeviceInfo = dict
    dr_mod.async_get = lambda hass: hass.device_registry

    ep_mod = _ensure_module("homeassistant.helpers.entity_platform")
    ep_mod.AddEntitiesCallback = Any

    ev_mod = _ensure_module("homeassistant.helpers.event")
    ev_mod.async_track_state_change_event = lambda hass, eids, cb: hass.states.add_listener(eids, cb)

    def _track_interval(hass: Any, cb: Callable[..., Any], interval: Any) -> Callable[[], None]:
        hass.intervals.append(cb)
        return lambda: hass.intervals.remove(cb) if cb in hass.intervals else None

    ev_mod.async_track_time_interval = _track_interval

    st_mod = _ensure_module("homeassistant.helpers.storage")
    st_mod.Store = FakeStore

    sel_mod = _ensure_module("homeassistant.helpers.selector")
    sel_mod.EntitySelectorConfig = lambda **kw: kw
    sel_mod.EntitySelector = lambda cfg: ("entity", cfg)
    sel_mod.DeviceSelectorConfig = lambda **kw: kw
    sel_mod.DeviceSelector = lambda cfg: ("device", cfg)
    sel_mod.SelectOptionDict = dict
    sel_mod.SelectSelectorMode = types.SimpleNamespace(DROPDOWN="dropdown")
    sel_mod.SelectSelectorConfig = lambda **kw: kw
    sel_mod.SelectSelector = lambda cfg: ("select", cfg)

    # component base classes
    comp_sel = _ensure_module("homeassistant.components.select")

    class SelectEntity:
        def async_write_ha_state(self) -> None:
            pass

    comp_sel.SelectEntity = SelectEntity

    comp_btn = _ensure_module("homeassistant.components.button")

    @dataclass(frozen=True, kw_only=True)
    class ButtonEntityDescription:
        key: str
        translation_key: str | None = None
        icon: str | None = None

    class ButtonEntity:
        pass

    comp_btn.ButtonEntity = ButtonEntity
    comp_btn.ButtonEntityDescription = ButtonEntityDescription

    comp_date = _ensure_module("homeassistant.components.date")

    class DateEntity:
        def async_write_ha_state(self) -> None:
            pass

    comp_date.DateEntity = DateEntity

    comp_sens = _ensure_module("homeassistant.components.sensor")

    class SensorDeviceClass(StrEnum):
        TEMPERATURE = "temperature"
        MOISTURE = "moisture"
        ILLUMINANCE = "illuminance"

    class SensorStateClass(StrEnum):
        MEASUREMENT = "measurement"
        TOTAL_INCREASING = "total_increasing"

    @dataclass(frozen=True, kw_only=True)
    class SensorEntityDescription:
        key: str
        translation_key: str | None = None
        device_class: Any = None
        state_class: Any = None
        native_unit_of_measurement: str | None = None
        suggested_display_precision: int | None = None
        icon: str | None = None

    class SensorEntity:
        def async_write_ha_state(self) -> None:
            pass

    comp_sens.SensorDeviceClass = SensorDeviceClass
    comp_sens.SensorStateClass = SensorStateClass
    comp_sens.SensorEntityDescription = SensorEntityDescription
    comp_sens.SensorEntity = SensorEntity

    comp_bin = _ensure_module("homeassistant.components.binary_sensor")

    @dataclass(frozen=True, kw_only=True)
    class BinarySensorEntityDescription:
        key: str
        translation_key: str | None = None
        icon: str | None = None

    class BinarySensorEntity:
        def async_write_ha_state(self) -> None:
            pass

    comp_bin.BinarySensorEntityDescription = BinarySensorEntityDescription
    comp_bin.BinarySensorEntity = BinarySensorEntity

    comp_http = _ensure_module("homeassistant.components.http")

    @dataclass
    class StaticPathConfig:
        url_path: str
        path: str
        cache_headers: bool = True

    comp_http.StaticPathConfig = StaticPathConfig

    comp_fe = _ensure_module("homeassistant.components.frontend")
    comp_fe.add_extra_js_url = lambda hass, url, es5=False: hass.extra_js_urls.append(url)
