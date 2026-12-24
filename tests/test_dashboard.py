"""Unit tests for built-in Lovelace dashboard YAML generator."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "custom_components"))

from mock_ha import install_mock_ha  # noqa: E402

install_mock_ha()

from growbox_companion.dashboard import generate_dashboard_yaml  # noqa: E402

BUILTIN_CARDS = {"heading", "conditional", "tile", "markdown", "history-graph"}


class TestDashboard(unittest.TestCase):
    def test_generated_yaml_uses_only_builtin_cards_and_optimal_bands(self) -> None:
        entity_map = {
            "soil_temp_entity": "sensor.gb_soil_temp",
            "air_temp_entity": "sensor.gb_air_temp",
            "soil_moisture_entity": "sensor.gb_moisture",
            "ec_entity": "sensor.gb_ec",
            "fault_lockout_entity": "binary_sensor.gb_fault_lockout",
            "auto_heating_entity": "switch.gb_auto_heating",
        }
        yaml_text = generate_dashboard_yaml("Test Box", entity_map, "test_box", hours_to_show=48)
        self.assertIn("type: sections", yaml_text)
        self.assertIn("hours_to_show: 48", yaml_text)
        self.assertNotIn("custom:", yaml_text)

        card_types = set(re.findall(r"-\s+type:\s+([a-z-]+)", yaml_text))
        # grid is a section type; select-options is a built-in tile feature type
        card_types.discard("grid")
        card_types.discard("select-options")
        self.assertTrue(card_types.issubset(BUILTIN_CARDS), f"Unexpected types: {card_types}")

        for expected in (
            "sensor.test_box_optimal_temp_min",
            "sensor.test_box_optimal_temp_target",
            "sensor.test_box_optimal_temp_max",
            "sensor.test_box_optimal_vpd_min",
            "sensor.test_box_optimal_vpd_max",
            "sensor.test_box_optimal_moisture_min",
            "sensor.test_box_optimal_moisture_max",
            "sensor.test_box_optimal_ppfd_min",
            "sensor.test_box_optimal_ppfd_max",
            "sensor.test_box_optimal_ec_min",
            "sensor.test_box_optimal_ec_max",
            "sensor.gb_soil_temp",
            "sensor.gb_ec",
            "switch.gb_auto_heating",
        ):
            self.assertIn(expected, yaml_text)

    def test_example_dashboard_exists_and_uses_only_builtin_cards(self) -> None:
        dash_path = ROOT / "dashboards" / "growbox_companion_dashboard.yaml"
        self.assertTrue(dash_path.exists())
        text = dash_path.read_text(encoding="utf-8")
        self.assertNotIn("custom:", text)
        self.assertIn("history-graph", text)
        self.assertIn("optimal_temp_min", text)

    def test_generated_yaml_with_schematic_hero_section(self) -> None:
        entity_map = {
            "soil_moisture_entity": "sensor.gb_moisture",
            "air_vpd_entity": "sensor.gb_vpd",
            "heat_duty_entity": "sensor.gb_heat_duty",
            "auto_heating_entity": "switch.gb_auto_heating",
        }
        yaml_text = generate_dashboard_yaml(
            "Test Box",
            entity_map,
            "test_box",
            hours_to_show=24,
            include_schematic=True,
        )
        self.assertIn("column_span: 3", yaml_text)
        self.assertIn("type: custom:growbox-schematic-card", yaml_text)
        self.assertIn("columns: full", yaml_text)
        self.assertIn("phase_entity: select.test_box_phase", yaml_text)
        self.assertIn("heat_duty_entity: sensor.gb_heat_duty", yaml_text)


if __name__ == "__main__":
    unittest.main()
