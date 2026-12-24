"""GrowBox Companion integration setup and services."""

from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr

from .const import (
    CARD_JS_FILENAME,
    DOMAIN,
    PLATFORMS,
    SERVICE_ADVANCE_PHASE,
    SERVICE_APPLY_PHASE_SETPOINTS,
    SERVICE_DELETE_PLANT,
    SERVICE_GENERATE_DASHBOARD,
    SERVICE_RELOAD_CATALOG,
    SERVICE_RESET_CYCLE,
    SERVICE_SET_CYCLE_STATE,
    SERVICE_SET_SOW_DATE,
    SERVICE_UPSERT_PLANT,
    STATIC_URL_BASE,
    VERSION,
)
from .coordinator import GrowBoxCompanionCoordinator
from .models import PlantProfile

_LOGGER = logging.getLogger(__name__)
_FRONTEND_DIR = Path(__file__).resolve().parent / "frontend"
_FRONTEND_REG_KEY = f"{DOMAIN}_frontend_registered"


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Register bundled Lovelace schematic card JS and WebP assets once."""
    if hass.data.get(_FRONTEND_REG_KEY):
        return
    if hasattr(hass, "http") and hass.http is not None:
        try:
            await hass.http.async_register_static_paths(
                [StaticPathConfig(STATIC_URL_BASE, str(_FRONTEND_DIR), cache_headers=False)]
            )
        except Exception as err:  # pragma: no cover
            _LOGGER.debug("Static path %s already registered or unavailable: %s", STATIC_URL_BASE, err)
    add_extra_js_url(hass, f"{STATIC_URL_BASE}/{CARD_JS_FILENAME}?v={VERSION}")
    hass.data[_FRONTEND_REG_KEY] = True


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    await _async_register_frontend(hass)
    return True


def _resolve_coordinator(hass: HomeAssistant, call: ServiceCall) -> GrowBoxCompanionCoordinator:
    entries: dict[str, GrowBoxCompanionCoordinator] = hass.data.get(DOMAIN, {})
    if not entries:
        raise HomeAssistantError("No GrowBox Companion entries are configured")

    entry_id = call.data.get("entry_id")
    if entry_id:
        coord = entries.get(str(entry_id))
        if coord is None:
            raise HomeAssistantError(f"Unknown entry_id: {entry_id}")
        return coord

    device_id = call.data.get("device_id")
    if device_id:
        dev_reg = dr.async_get(hass)
        device = dev_reg.async_get(str(device_id))
        if device:
            for eid in device.config_entries:
                if eid in entries:
                    return entries[eid]
        raise HomeAssistantError(f"No GrowBox Companion entry for device_id: {device_id}")

    if len(entries) == 1:
        return next(iter(entries.values()))

    raise HomeAssistantError("Multiple GrowBox Companion entries exist; specify entry_id or device_id")


def _register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_APPLY_PHASE_SETPOINTS):
        return

    base_target = {
        vol.Optional("entry_id"): str,
        vol.Optional("device_id"): str,
    }

    async def _handle_apply(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        await coord.async_apply_setpoints()

    async def _handle_advance(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        await coord.async_advance_phase()

    async def _handle_reset(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        sow_raw = call.data.get("sow_date")
        sow_dt = dt.date.fromisoformat(sow_raw) if isinstance(sow_raw, str) and sow_raw else sow_raw
        push = bool(call.data.get("push_setpoints", False))
        await coord.async_reset_cycle(sow_date=sow_dt, push=push)

    async def _handle_set_sow_date(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        sow_raw = call.data["sow_date"]
        sow_dt = dt.date.fromisoformat(sow_raw) if isinstance(sow_raw, str) else sow_raw
        await coord.async_set_sow_date(sow_dt)

    async def _handle_set_cycle_state(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        sow_raw = call.data.get("sow_date")
        sow_dt = dt.date.fromisoformat(sow_raw) if isinstance(sow_raw, str) and sow_raw else sow_raw
        phase_raw = call.data.get("phase_started_date")
        phase_dt = dt.date.fromisoformat(phase_raw) if isinstance(phase_raw, str) and phase_raw else phase_raw
        await coord.async_set_cycle_state(
            sow_date=sow_dt,
            phase_started_date=phase_dt,
            cumulative_gdd=float(call.data["cumulative_gdd"]) if "cumulative_gdd" in call.data else None,
            daily_gdd=float(call.data["daily_gdd"]) if "daily_gdd" in call.data else None,
            cumulative_dli=float(call.data["cumulative_dli"]) if "cumulative_dli" in call.data else None,
            daily_dli=float(call.data["daily_dli"]) if "daily_dli" in call.data else None,
        )

    async def _handle_upsert_plant(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        try:
            plant = PlantProfile.from_dict(dict(call.data["plant"]))
        except (KeyError, ValueError, TypeError) as err:
            raise HomeAssistantError(f"Invalid plant profile: {err}") from err
        await coord.async_upsert_plant(plant)

    async def _handle_delete_plant(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        await coord.async_delete_plant(str(call.data["plant_id"]))

    async def _handle_reload_catalog(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        await coord.async_reload_catalog()

    async def _handle_generate_dashboard(call: ServiceCall) -> dict[str, Any]:
        coord = _resolve_coordinator(hass, call)
        title = call.data.get("title") or coord.name
        hours = int(call.data.get("hours_to_show", 24))
        include_schematic = bool(call.data.get("include_schematic", False))
        yaml_text = coord.build_dashboard_yaml(
            title=title,
            hours_to_show=hours,
            include_schematic=include_schematic,
        )
        return {
            "entry_id": coord.entry.entry_id,
            "title": title,
            "yaml": yaml_text,
        }

    hass.services.async_register(
        DOMAIN,
        SERVICE_APPLY_PHASE_SETPOINTS,
        _handle_apply,
        schema=vol.Schema(base_target),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_ADVANCE_PHASE,
        _handle_advance,
        schema=vol.Schema(base_target),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RESET_CYCLE,
        _handle_reset,
        schema=vol.Schema(
            {
                **base_target,
                vol.Optional("sow_date"): vol.Any(str, dt.date),
                vol.Optional("push_setpoints", default=False): bool,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_SOW_DATE,
        _handle_set_sow_date,
        schema=vol.Schema({**base_target, vol.Required("sow_date"): vol.Any(str, dt.date)}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_CYCLE_STATE,
        _handle_set_cycle_state,
        schema=vol.Schema(
            {
                **base_target,
                vol.Optional("sow_date"): vol.Any(str, dt.date),
                vol.Optional("phase_started_date"): vol.Any(str, dt.date),
                vol.Optional("cumulative_gdd"): vol.Coerce(float),
                vol.Optional("daily_gdd"): vol.Coerce(float),
                vol.Optional("cumulative_dli"): vol.Coerce(float),
                vol.Optional("daily_dli"): vol.Coerce(float),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_UPSERT_PLANT,
        _handle_upsert_plant,
        schema=vol.Schema({**base_target, vol.Required("plant"): dict}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_DELETE_PLANT,
        _handle_delete_plant,
        schema=vol.Schema({**base_target, vol.Required("plant_id"): str}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RELOAD_CATALOG,
        _handle_reload_catalog,
        schema=vol.Schema(base_target),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GENERATE_DASHBOARD,
        _handle_generate_dashboard,
        schema=vol.Schema(
            {
                **base_target,
                vol.Optional("title"): str,
                vol.Optional("hours_to_show", default=24): vol.Coerce(int),
                vol.Optional("include_schematic", default=False): bool,
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    await _async_register_frontend(hass)
    coord = GrowBoxCompanionCoordinator(hass, entry)
    await coord.async_setup()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coord
    _register_services(hass)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coord: GrowBoxCompanionCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coord.async_unload()
        if not hass.data[DOMAIN]:
            for srv in (
                SERVICE_APPLY_PHASE_SETPOINTS,
                SERVICE_ADVANCE_PHASE,
                SERVICE_RESET_CYCLE,
                SERVICE_SET_CYCLE_STATE,
                SERVICE_SET_SOW_DATE,
                SERVICE_UPSERT_PLANT,
                SERVICE_DELETE_PLANT,
                SERVICE_RELOAD_CATALOG,
                SERVICE_GENERATE_DASHBOARD,
            ):
                hass.services.async_remove(DOMAIN, srv)
    return unload_ok
