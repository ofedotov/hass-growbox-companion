"""End-to-end host tests for HA integration, discovery, flows, translations, and py_compile."""

from __future__ import annotations

import asyncio
import json
import py_compile
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMP_DIR = ROOT / "custom_components" / "growbox_companion"
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "custom_components"))

from mock_ha import (  # noqa: E402
    FakeConfigEntry,
    FakeDeviceEntry,
    FakeHass,
    FakeRegistryEntry,
    install_mock_ha,
)

install_mock_ha()

from growbox_companion import async_setup_entry, async_unload_entry  # noqa: E402
from growbox_companion.config_flow import (  # noqa: E402
    GrowBoxCompanionConfigFlow,
    GrowBoxCompanionOptionsFlow,
)
from growbox_companion.const import (  # noqa: E402
    CONF_DEVICE_ID,
    CONF_INITIAL_PLANT,
    CONF_NAME,
    DOMAIN,
    SERVICE_GENERATE_DASHBOARD,
    SETPOINT_KEYS,
)
from growbox_companion.discovery import discover_esphome_entities  # noqa: E402


def _collect_keys(obj, prefix="") -> set[str]:
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f"{prefix}.{k}" if prefix else k
            keys.add(full)
            keys.update(_collect_keys(v, full))
    return keys


class TestIntegrationE2E(unittest.TestCase):
    def test_py_compile_all_integration_files(self) -> None:
        py_files = sorted(COMP_DIR.glob("*.py"))
        self.assertGreaterEqual(len(py_files), 12)
        for fp in py_files:
            py_compile.compile(str(fp), doraise=True)

    def test_translation_key_parity(self) -> None:
        strings = json.loads((COMP_DIR / "strings.json").read_text(encoding="utf-8"))
        base_keys = _collect_keys(strings)
        for lang in ("en", "ru", "uk"):
            tr = json.loads((COMP_DIR / "translations" / f"{lang}.json").read_text(encoding="utf-8"))
            self.assertEqual(_collect_keys(tr), base_keys, f"Key mismatch in translations/{lang}.json")

    def test_manifest_and_hacs_json(self) -> None:
        manifest = json.loads((COMP_DIR / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["domain"], DOMAIN)
        self.assertTrue(manifest["config_flow"])
        hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual(hacs["name"], "GrowBox Companion")

    def test_discovery_coordinator_sync_and_services(self) -> None:
        async def _run() -> None:
            hass = FakeHass()
            dev_id = "esphome_dev_1"
            hass.device_registry.devices[dev_id] = FakeDeviceEntry(id=dev_id, config_entries={"esp_entry"})

            # Populate fake ESPHome device registry entries
            reg_entries = [
                FakeRegistryEntry(f"number.growbox_{k}", dev_id, unique_id=f"gb_{k}")
                for k in SETPOINT_KEYS
            ] + [
                FakeRegistryEntry("sensor.growbox_soil_temperature", dev_id, original_device_class="temperature"),
                FakeRegistryEntry("sensor.growbox_air_temperature", dev_id, original_device_class="temperature"),
                FakeRegistryEntry("sensor.growbox_air_humidity", dev_id, original_device_class="humidity"),
                FakeRegistryEntry("sensor.growbox_soil_moisture", dev_id, original_device_class="moisture"),
                FakeRegistryEntry("sensor.growbox_canopy_illuminance", dev_id, original_device_class="illuminance"),
                FakeRegistryEntry("sensor.growbox_soil_conductivity", dev_id),
                FakeRegistryEntry("binary_sensor.growbox_is_day", dev_id),
                FakeRegistryEntry("binary_sensor.growbox_fault_lockout", dev_id),
                FakeRegistryEntry("switch.growbox_auto_heating_ssr", dev_id),
                # Unrelated raw probe on a different device must never be read by Companion
                FakeRegistryEntry("sensor.raw_ble_probe_moisture", "other_ble_dev", original_device_class="moisture"),
                # Disabled entity must be ignored
                FakeRegistryEntry("number.growbox_target_vpd_disabled", dev_id, disabled_by="user"),
            ]
            hass.entity_registry.entries.extend(reg_entries)

            discovered = discover_esphome_entities(hass, dev_id)
            for k in SETPOINT_KEYS:
                self.assertEqual(discovered[f"number_{k}"], f"number.growbox_{k}")
            self.assertEqual(discovered["soil_temp_entity"], "sensor.growbox_soil_temperature")
            self.assertEqual(discovered["air_temp_entity"], "sensor.growbox_air_temperature")
            self.assertEqual(discovered["air_humidity_entity"], "sensor.growbox_air_humidity")
            self.assertEqual(discovered["soil_moisture_entity"], "sensor.growbox_soil_moisture")
            self.assertEqual(discovered["illuminance_entity"], "sensor.growbox_canopy_illuminance")
            self.assertEqual(discovered["ec_entity"], "sensor.growbox_soil_conductivity")
            self.assertEqual(discovered["is_day_entity"], "binary_sensor.growbox_is_day")
            self.assertEqual(discovered["auto_heating_entity"], "switch.growbox_auto_heating_ssr")

            # Seed states for ESPHome numbers and sensors
            for k in SETPOINT_KEYS:
                hass.states.set(f"number.growbox_{k}", "10.0", {"min": 0.0, "max": 100.0})
            hass.states.set("sensor.growbox_soil_temperature", "26.5")
            hass.states.set("sensor.growbox_air_temperature", "24.0")
            hass.states.set("sensor.growbox_air_humidity", "76.0")
            hass.states.set("sensor.growbox_soil_moisture", "27.5")
            hass.states.set("sensor.growbox_canopy_illuminance", "7000.0")
            hass.states.set("sensor.growbox_soil_conductivity", "170.0")
            hass.states.set("binary_sensor.growbox_is_day", "on")
            hass.states.set("sensor.raw_ble_probe_moisture", "99.0")

            # Single-step Config Flow: rejects empty/non-growbox device, creates entry directly for valid ESPHome device
            flow = GrowBoxCompanionConfigFlow()
            flow.hass = hass
            bad = await flow.async_step_user(
                {
                    CONF_NAME: "Nursery Box",
                    CONF_DEVICE_ID: "other_ble_dev",
                    CONF_INITIAL_PLANT: "paulownia",
                }
            )
            self.assertEqual(bad["type"], "form")
            self.assertEqual(bad["errors"][CONF_DEVICE_ID], "invalid_esphome_device")

            created = await flow.async_step_user(
                {
                    CONF_NAME: "Nursery Box",
                    CONF_DEVICE_ID: dev_id,
                    CONF_INITIAL_PLANT: "paulownia",
                }
            )
            self.assertEqual(created["type"], "create_entry")
            self.assertNotIn("soil_moisture_entity", created["data"])

            # Even if legacy raw probe overrides exist in entry.options, Companion ignores them and reads ESPHome only
            entry = FakeConfigEntry(
                "entry_1",
                created["title"],
                created["data"],
                options={"soil_moisture_entity": "sensor.raw_ble_probe_moisture"},
            )
            ok = await async_setup_entry(hass, entry)
            self.assertTrue(ok)
            self.assertEqual(len(hass.http.static_paths), 1)
            self.assertEqual(hass.http.static_paths[0].url_path, "/growbox_companion/static")
            fe_dir = Path(hass.http.static_paths[0].path)
            self.assertTrue((fe_dir / "growbox-schematic-card.js").is_file())
            self.assertTrue((fe_dir / "schematic_open.webp").is_file())
            self.assertTrue((fe_dir / "schematic_dome.webp").is_file())
            self.assertEqual(len(hass.extra_js_urls), 1)
            self.assertIn("/growbox_companion/static/growbox-schematic-card.js?v=", hass.extra_js_urls[0])
            coord = hass.data[DOMAIN]["entry_1"]
            self.assertEqual(coord.active_plant.id, "paulownia")
            self.assertEqual(coord.active_phase.id, "germination")
            self.assertFalse(coord.setpoints_synced)  # numbers start at 10.0

            # Switching plant pushes setpoints to ESPHome numbers
            await coord.async_select_plant("pinus_sylvestris", push=True)
            self.assertEqual(coord.active_plant.id, "pinus_sylvestris")
            self.assertEqual(coord.active_phase.id, "stratification")
            self.assertEqual(hass.states.get("number.growbox_day_target_temp").state, "5.0")
            self.assertTrue(coord.setpoints_synced)

            # Manual tweak on ESPHome flips setpoints_synced OFF without overwriting
            hass.states.set("number.growbox_day_target_temp", "7.5", {"min": 5.0, "max": 45.0})
            self.assertFalse(coord.setpoints_synced)
            self.assertIn("day_target_temp", coord.drifted_setpoints)
            self.assertEqual(hass.states.get("number.growbox_day_target_temp").state, "7.5")

            # Apply re-syncs
            await coord.async_apply_setpoints()
            self.assertTrue(coord.setpoints_synced)
            self.assertEqual(hass.states.get("number.growbox_day_target_temp").state, "5.0")

            # Advance moves to next phase (germination) and pushes setpoints
            advanced = await coord.async_advance_phase()
            self.assertTrue(advanced)
            self.assertEqual(coord.active_phase.id, "germination")
            self.assertEqual(hass.states.get("number.growbox_day_target_temp").state, "20.0")

            # Integrate GDD/DLI and reset cycle
            coord.integrate_interval(3600.0, current_date=date.today())
            self.assertGreater(coord.cycle_state.cumulative_gdd, 0.0)
            await coord.async_reset_cycle()
            self.assertEqual(coord.cycle_state.cumulative_gdd, 0.0)
            self.assertEqual(coord.active_phase.id, "stratification")

            # set_sow_date & set_cycle_state services work after platform modules are imported
            await hass.services.async_call(
                DOMAIN,
                "set_sow_date",
                {"sow_date": "2026-11-25"},
            )
            self.assertEqual(coord.cycle_state.sow_date, "2026-11-25")
            await hass.services.async_call(
                DOMAIN,
                "set_cycle_state",
                {
                    "sow_date": "2026-11-25",
                    "phase_started_date": "2026-12-03",
                    "cumulative_gdd": 426.7,
                    "daily_gdd": 1.23,
                    "cumulative_dli": 170.71,
                    "daily_dli": 0.05,
                },
            )
            self.assertAlmostEqual(coord.cycle_state.cumulative_gdd, 426.7)
            self.assertAlmostEqual(coord.cycle_state.cumulative_dli, 170.71)
            self.assertEqual(coord.cycle_state.phase_started_date, "2026-12-03")
            self.assertEqual(len(hass.config_entries.entities), 37)

            # Companion reads resolved values strictly from ESPHome growbox_controller (ignoring legacy raw probe overrides)
            snap_esp = coord.refresh_state()
            self.assertAlmostEqual(snap_esp.soil_moisture_pct, 27.5)
            self.assertAlmostEqual(snap_esp.ec_us_cm, 170.0)
            self.assertAlmostEqual(snap_esp.illuminance_lx, 7000.0)
            self.assertEqual(coord.get_esphome_entity("soil_moisture_entity"), "sensor.growbox_soil_moisture")
            self.assertEqual(coord.get_esphome_entity("ec_entity"), "sensor.growbox_soil_conductivity")

            # Dynamic entity-registry update: newly registered ESPHome air_vpd sensor is bound live
            hass.entity_registry.entries.append(FakeRegistryEntry("sensor.growbox_air_vpd", dev_id))
            hass.states.set("sensor.growbox_air_vpd", "1.12")
            hass.bus.fire("entity_registry_updated", {"action": "create", "entity_id": "sensor.growbox_air_vpd"})
            self.assertEqual(coord.get_esphome_entity("air_vpd_entity"), "sensor.growbox_air_vpd")
            self.assertAlmostEqual(coord.snapshot.air_vpd_kpa, 1.12)

            # generate_dashboard service response
            dash_resp = await hass.services.async_call(
                DOMAIN,
                SERVICE_GENERATE_DASHBOARD,
                {"title": "Nursery Box", "hours_to_show": 24},
                return_response=True,
            )
            self.assertEqual(dash_resp["entry_id"], "entry_1")
            self.assertIn("sensor.nursery_box_optimal_temp_min", dash_resp["yaml"])
            self.assertNotIn("custom:", dash_resp["yaml"])

            # Options flow: add custom plant
            opt_flow = GrowBoxCompanionOptionsFlow(entry)
            opt_flow.hass = hass
            res_add = await opt_flow.async_step_add_plant(
                {
                    "plant_id": "test_spruce",
                    "plant_name": "Spruce / Ель",
                    "latin_name": "Picea abies",
                    "base_temp_c": 5.0,
                    "upper_temp_c": 26.0,
                    "phase_id": "germ",
                    "phase_name": "Germ",
                    "photoperiod_hours": 16.0,
                    "day_target_temp": 19.0,
                    "night_target_temp": 15.0,
                    "target_vpd": 0.8,
                    "circulation_day_speed": 45.0,
                    "circulation_night_speed": 30.0,
                    "exhaust_base_speed": 10.0,
                    "start_moisture": 28.0,
                    "target_moisture": 42.0,
                }
            )
            self.assertEqual(res_add["type"], "create_entry")
            self.assertIsNotNone(coord.catalog.get_plant("test_spruce"))

            # Unload cleans up services
            self.assertTrue(await async_unload_entry(hass, entry))
            self.assertFalse(hass.services.has_service(DOMAIN, SERVICE_GENERATE_DASHBOARD))

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
