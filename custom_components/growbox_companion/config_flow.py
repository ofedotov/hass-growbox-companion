"""Config flow and Options flow for GrowBox Companion (bound strictly to ESPHome growbox_controller)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .catalog import PlantCatalog
from .const import (
    ALL_ENTITY_MAPPING_KEYS,
    CONF_CUSTOM_CATALOG_DIR,
    CONF_DEVICE_ID,
    CONF_INITIAL_PLANT,
    CONF_LUX_TO_PPFD,
    CONF_NAME,
    DEFAULT_LUX_TO_PPFD,
    DEFAULT_NAME,
    DEFAULT_PLANT_ID,
    DOMAIN,
)
from .discovery import (
    discover_esphome_entities,
    is_valid_controller_discovery,
    resolve_controller_device_id,
)
from .models import (
    AdvancementCriteria,
    ControllerSetpoints,
    OptimalRanges,
    Phenophase,
    PlantProfile,
)


class GrowBoxCompanionConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Single-step config flow pairing strictly with an ESPHome growbox_controller device."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        catalog = PlantCatalog(autoload=False)
        await self.hass.async_add_executor_job(catalog.reload)
        plant_options = [
            selector.SelectOptionDict(value=p.id, label=p.name)
            for p in catalog.list_plants()
        ]

        if user_input is not None:
            name = str(user_input.get(CONF_NAME) or DEFAULT_NAME).strip()
            device_id = str(user_input.get(CONF_DEVICE_ID) or "").strip()
            initial_plant = str(user_input.get(CONF_INITIAL_PLANT) or DEFAULT_PLANT_ID).strip()
            lux_to_ppfd = float(user_input.get(CONF_LUX_TO_PPFD, DEFAULT_LUX_TO_PPFD))
            custom_dir = str(user_input.get(CONF_CUSTOM_CATALOG_DIR) or "").strip()

            discovered = discover_esphome_entities(self.hass, device_id) if device_id else {}
            if not device_id or not is_valid_controller_discovery(discovered):
                errors[CONF_DEVICE_ID] = "invalid_esphome_device"
            else:
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_NAME: name,
                        CONF_DEVICE_ID: device_id,
                        CONF_INITIAL_PLANT: initial_plant,
                        CONF_LUX_TO_PPFD: lux_to_ppfd,
                        CONF_CUSTOM_CATALOG_DIR: custom_dir,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
                vol.Required(CONF_DEVICE_ID): selector.DeviceSelector(
                    selector.DeviceSelectorConfig(integration="esphome")
                ),
                vol.Optional(CONF_INITIAL_PLANT, default=DEFAULT_PLANT_ID): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=plant_options,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(CONF_LUX_TO_PPFD, default=DEFAULT_LUX_TO_PPFD): vol.Coerce(float),
                vol.Optional(CONF_CUSTOM_CATALOG_DIR, default=""): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return GrowBoxCompanionOptionsFlow(config_entry)


class GrowBoxCompanionOptionsFlow(config_entries.OptionsFlow):
    """Options flow for ESPHome controller device binding and custom plant/phase editor."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._entry = config_entry
        self._selected_plant_id: str | None = None

    def _coordinator(self):
        return self.hass.data[DOMAIN][self._entry.entry_id]

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        return self.async_show_menu(
            step_id="init",
            menu_options=["controller", "add_plant", "edit_phase", "delete_plant"],
        )

    async def async_step_controller(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            device_id = str(user_input.get(CONF_DEVICE_ID) or "").strip()
            discovered = discover_esphome_entities(self.hass, device_id) if device_id else {}
            if not device_id or not is_valid_controller_discovery(discovered):
                errors[CONF_DEVICE_ID] = "invalid_esphome_device"
            else:
                merged_options = {
                    k: v
                    for k, v in self._entry.options.items()
                    if k not in ALL_ENTITY_MAPPING_KEYS
                }
                merged_options[CONF_DEVICE_ID] = device_id
                merged_options[CONF_LUX_TO_PPFD] = float(
                    user_input.get(CONF_LUX_TO_PPFD, DEFAULT_LUX_TO_PPFD)
                )
                merged_options[CONF_CUSTOM_CATALOG_DIR] = str(
                    user_input.get(CONF_CUSTOM_CATALOG_DIR) or ""
                ).strip()
                return self.async_create_entry(title="", data=merged_options)

        defaults: dict[str, Any] = dict(self._entry.data)
        defaults.update(self._entry.options)
        cur_dev = resolve_controller_device_id(
            self.hass,
            defaults.get(CONF_DEVICE_ID),
            defaults,
        )
        fields: dict[Any, Any] = {}
        if cur_dev:
            fields[vol.Required(CONF_DEVICE_ID, default=cur_dev)] = selector.DeviceSelector(
                selector.DeviceSelectorConfig(integration="esphome")
            )
        else:
            fields[vol.Required(CONF_DEVICE_ID)] = selector.DeviceSelector(
                selector.DeviceSelectorConfig(integration="esphome")
            )
        fields[
            vol.Optional(
                CONF_LUX_TO_PPFD,
                default=float(defaults.get(CONF_LUX_TO_PPFD, DEFAULT_LUX_TO_PPFD)),
            )
        ] = vol.Coerce(float)
        fields[
            vol.Optional(
                CONF_CUSTOM_CATALOG_DIR,
                default=str(defaults.get(CONF_CUSTOM_CATALOG_DIR, "") or ""),
            )
        ] = str
        return self.async_show_form(
            step_id="controller",
            data_schema=vol.Schema(fields),
            errors=errors,
        )

    async def async_step_add_plant(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                sp = ControllerSetpoints(
                    photoperiod_hours=float(user_input["photoperiod_hours"]),
                    day_target_temp=float(user_input["day_target_temp"]),
                    night_target_temp=float(user_input["night_target_temp"]),
                    target_vpd=float(user_input["target_vpd"]),
                    circulation_day_speed=float(user_input["circulation_day_speed"]),
                    circulation_night_speed=float(user_input["circulation_night_speed"]),
                    exhaust_base_speed=float(user_input["exhaust_base_speed"]),
                    start_moisture=float(user_input["start_moisture"]),
                    target_moisture=float(user_input["target_moisture"]),
                )
                opt = OptimalRanges(
                    temp_day_min=sp.day_target_temp - 2.0,
                    temp_day_max=sp.day_target_temp + 2.0,
                    temp_night_min=sp.night_target_temp - 2.0,
                    temp_night_max=sp.night_target_temp + 2.0,
                    vpd_min=max(0.10, round(sp.target_vpd - 0.20, 2)),
                    vpd_max=min(3.00, round(sp.target_vpd + 0.20, 2)),
                    moisture_min=max(5.0, sp.start_moisture - 2.0),
                    moisture_max=min(95.0, sp.target_moisture + 4.0),
                    ppfd_min=float(user_input.get("ppfd_min", 100.0)),
                    ppfd_max=float(user_input.get("ppfd_max", 300.0)),
                    dli_min=float(user_input.get("dli_min", 6.0)),
                    dli_max=float(user_input.get("dli_max", 18.0)),
                    ec_min=float(user_input.get("ec_min", 200.0)),
                    ec_max=float(user_input.get("ec_max", 1000.0)),
                )
                phase = Phenophase(
                    id=str(user_input.get("phase_id") or "default").strip(),
                    name=str(user_input.get("phase_name") or "Default").strip(),
                    setpoints=sp,
                    optimal=opt,
                    advancement=AdvancementCriteria(
                        min_days=int(user_input.get("min_days", 14)),
                        gdd_target=float(user_input.get("gdd_target", 0.0)),
                        dli_target=float(user_input.get("dli_target", 0.0)),
                    ),
                )
                plant = PlantProfile(
                    id=str(user_input["plant_id"]).strip(),
                    name=str(user_input["plant_name"]).strip(),
                    latin_name=str(user_input.get("latin_name") or "").strip(),
                    base_temp_c=float(user_input.get("base_temp_c", 8.0)),
                    upper_temp_c=float(user_input.get("upper_temp_c", 30.0)),
                    phases=[phase],
                )
                await self._coordinator().async_upsert_plant(plant)
                return self.async_create_entry(title="", data=dict(self._entry.options))
            except (KeyError, ValueError, TypeError):
                errors["base"] = "invalid_plant"

        schema = vol.Schema(
            {
                vol.Required("plant_id"): str,
                vol.Required("plant_name"): str,
                vol.Optional("latin_name", default=""): str,
                vol.Optional("base_temp_c", default=8.0): vol.Coerce(float),
                vol.Optional("upper_temp_c", default=30.0): vol.Coerce(float),
                vol.Required("phase_id", default="initial"): str,
                vol.Required("phase_name", default="Initial"): str,
                vol.Optional("photoperiod_hours", default=16.0): vol.Coerce(float),
                vol.Optional("day_target_temp", default=22.0): vol.Coerce(float),
                vol.Optional("night_target_temp", default=18.0): vol.Coerce(float),
                vol.Optional("target_vpd", default=1.0): vol.Coerce(float),
                vol.Optional("circulation_day_speed", default=50.0): vol.Coerce(float),
                vol.Optional("circulation_night_speed", default=30.0): vol.Coerce(float),
                vol.Optional("exhaust_base_speed", default=10.0): vol.Coerce(float),
                vol.Optional("start_moisture", default=28.0): vol.Coerce(float),
                vol.Optional("target_moisture", default=44.0): vol.Coerce(float),
                vol.Optional("ppfd_min", default=100.0): vol.Coerce(float),
                vol.Optional("ppfd_max", default=300.0): vol.Coerce(float),
                vol.Optional("dli_min", default=6.0): vol.Coerce(float),
                vol.Optional("dli_max", default=18.0): vol.Coerce(float),
                vol.Optional("ec_min", default=200.0): vol.Coerce(float),
                vol.Optional("ec_max", default=1000.0): vol.Coerce(float),
                vol.Optional("min_days", default=14): vol.Coerce(int),
                vol.Optional("gdd_target", default=0.0): vol.Coerce(float),
                vol.Optional("dli_target", default=0.0): vol.Coerce(float),
            }
        )
        return self.async_show_form(step_id="add_plant", data_schema=schema, errors=errors)

    async def async_step_edit_phase(self, user_input: dict[str, Any] | None = None):
        coord = self._coordinator()
        if user_input is not None:
            self._selected_plant_id = str(user_input["plant_id"])
            return await self.async_step_edit_phase_values()

        plant_opts = [
            selector.SelectOptionDict(value=p.id, label=p.name)
            for p in coord.catalog.list_plants()
        ]
        schema = vol.Schema(
            {
                vol.Required("plant_id", default=coord.active_plant.id): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=plant_opts, mode=selector.SelectSelectorMode.DROPDOWN)
                )
            }
        )
        return self.async_show_form(step_id="edit_phase", data_schema=schema)

    async def async_step_edit_phase_values(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        coord = self._coordinator()
        plant = coord.catalog.get_plant(self._selected_plant_id or coord.active_plant.id) or coord.active_plant
        phase_opts = [selector.SelectOptionDict(value=ph.id, label=ph.name) for ph in plant.phases]

        if user_input is not None:
            try:
                phase_id = str(user_input["phase_id"])
                target_phase = plant.get_phase(phase_id)
                if target_phase is None:
                    raise ValueError("unknown phase")
                sp = ControllerSetpoints(
                    photoperiod_hours=float(user_input["photoperiod_hours"]),
                    day_target_temp=float(user_input["day_target_temp"]),
                    night_target_temp=float(user_input["night_target_temp"]),
                    target_vpd=float(user_input["target_vpd"]),
                    circulation_day_speed=float(user_input["circulation_day_speed"]),
                    circulation_night_speed=float(user_input["circulation_night_speed"]),
                    exhaust_base_speed=float(user_input["exhaust_base_speed"]),
                    start_moisture=float(user_input["start_moisture"]),
                    target_moisture=float(user_input["target_moisture"]),
                )
                opt = OptimalRanges(
                    temp_day_min=float(user_input["temp_day_min"]),
                    temp_day_max=float(user_input["temp_day_max"]),
                    temp_night_min=float(user_input["temp_night_min"]),
                    temp_night_max=float(user_input["temp_night_max"]),
                    vpd_min=float(user_input["vpd_min"]),
                    vpd_max=float(user_input["vpd_max"]),
                    moisture_min=float(user_input["moisture_min"]),
                    moisture_max=float(user_input["moisture_max"]),
                    ppfd_min=target_phase.optimal.ppfd_min,
                    ppfd_max=target_phase.optimal.ppfd_max,
                    dli_min=target_phase.optimal.dli_min,
                    dli_max=target_phase.optimal.dli_max,
                    ec_min=target_phase.optimal.ec_min,
                    ec_max=target_phase.optimal.ec_max,
                )
                adv = AdvancementCriteria(
                    min_days=int(user_input["min_days"]),
                    gdd_target=float(user_input["gdd_target"]),
                    dli_target=float(user_input["dli_target"]),
                )
                updated_phases = [
                    Phenophase(
                        id=ph.id,
                        name=ph.name,
                        setpoints=sp,
                        optimal=opt,
                        advancement=adv,
                        notes=ph.notes,
                    )
                    if ph.id == phase_id
                    else ph
                    for ph in plant.phases
                ]
                updated_plant = PlantProfile(
                    id=plant.id,
                    name=plant.name,
                    latin_name=plant.latin_name,
                    base_temp_c=plant.base_temp_c,
                    upper_temp_c=plant.upper_temp_c,
                    phases=updated_phases,
                    notes=plant.notes,
                )
                await coord.async_upsert_plant(updated_plant)
                return self.async_create_entry(title="", data=dict(self._entry.options))
            except (KeyError, ValueError, TypeError):
                errors["base"] = "invalid_phase"

        cur_ph = plant.phases[0]
        sp = cur_ph.setpoints
        opt = cur_ph.optimal
        adv = cur_ph.advancement
        schema = vol.Schema(
            {
                vol.Required("phase_id", default=cur_ph.id): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=phase_opts, mode=selector.SelectSelectorMode.DROPDOWN)
                ),
                vol.Required("photoperiod_hours", default=sp.photoperiod_hours): vol.Coerce(float),
                vol.Required("day_target_temp", default=sp.day_target_temp): vol.Coerce(float),
                vol.Required("night_target_temp", default=sp.night_target_temp): vol.Coerce(float),
                vol.Required("target_vpd", default=sp.target_vpd): vol.Coerce(float),
                vol.Required("circulation_day_speed", default=sp.circulation_day_speed): vol.Coerce(float),
                vol.Required("circulation_night_speed", default=sp.circulation_night_speed): vol.Coerce(float),
                vol.Required("exhaust_base_speed", default=sp.exhaust_base_speed): vol.Coerce(float),
                vol.Required("start_moisture", default=sp.start_moisture): vol.Coerce(float),
                vol.Required("target_moisture", default=sp.target_moisture): vol.Coerce(float),
                vol.Required("temp_day_min", default=opt.temp_day_min): vol.Coerce(float),
                vol.Required("temp_day_max", default=opt.temp_day_max): vol.Coerce(float),
                vol.Required("temp_night_min", default=opt.temp_night_min): vol.Coerce(float),
                vol.Required("temp_night_max", default=opt.temp_night_max): vol.Coerce(float),
                vol.Required("vpd_min", default=opt.vpd_min): vol.Coerce(float),
                vol.Required("vpd_max", default=opt.vpd_max): vol.Coerce(float),
                vol.Required("moisture_min", default=opt.moisture_min): vol.Coerce(float),
                vol.Required("moisture_max", default=opt.moisture_max): vol.Coerce(float),
                vol.Required("min_days", default=adv.min_days): vol.Coerce(int),
                vol.Required("gdd_target", default=adv.gdd_target): vol.Coerce(float),
                vol.Required("dli_target", default=adv.dli_target): vol.Coerce(float),
            }
        )
        return self.async_show_form(step_id="edit_phase_values", data_schema=schema, errors=errors)

    async def async_step_delete_plant(self, user_input: dict[str, Any] | None = None):
        coord = self._coordinator()
        user_plants = [p for p in coord.catalog.list_plants() if coord.catalog.is_user_override(p.id)]
        if not user_plants:
            return self.async_abort(reason="no_custom_plants")

        if user_input is not None:
            await coord.async_delete_plant(str(user_input["plant_id"]))
            return self.async_create_entry(title="", data=dict(self._entry.options))

        opts = [selector.SelectOptionDict(value=p.id, label=p.name) for p in user_plants]
        schema = vol.Schema(
            {
                vol.Required("plant_id"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=opts, mode=selector.SelectSelectorMode.DROPDOWN)
                )
            }
        )
        return self.async_show_form(step_id="delete_plant", data_schema=schema)
