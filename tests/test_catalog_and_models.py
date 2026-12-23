"""Unit tests for pure-Python models and layered PlantCatalog."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "custom_components"))

from mock_ha import install_mock_ha  # noqa: E402

install_mock_ha()

from growbox_companion.catalog import PlantCatalog  # noqa: E402
from growbox_companion.models import (  # noqa: E402
    AdvancementCriteria,
    ControllerSetpoints,
    OptimalRanges,
    Phenophase,
    PlantProfile,
)

EXPECTED_PLANTS = {
    "paulownia",
    "gleditsia_triacanthos",
    "pinus_sylvestris",
    "corylus_colurna",
    "thuja_cuttings",
}


class TestCatalogAndModels(unittest.TestCase):
    def test_builtin_catalog_contains_all_five_species(self) -> None:
        cat = PlantCatalog()
        plants = cat.list_plants()
        ids = {p.id for p in plants}
        self.assertEqual(ids, EXPECTED_PLANTS)
        for plant in plants:
            plant.validate()
            self.assertGreaterEqual(len(plant.phases), 4)
            self.assertLess(plant.base_temp_c, plant.upper_temp_c)
            # Bilingual names must include "/" separator
            self.assertIn("/", plant.name)
            for ph in plant.phases:
                self.assertIn("/", ph.name)
                sp = ph.setpoints
                self.assertGreaterEqual(sp.day_target_temp, 5.0)
                self.assertLessEqual(sp.day_target_temp, 45.0)
                self.assertGreaterEqual(sp.target_vpd, 0.10)
                self.assertLessEqual(sp.target_vpd, 3.00)
                self.assertGreaterEqual(sp.start_moisture, 5.0)
                self.assertLessEqual(sp.target_moisture, 95.0)

    def test_invalid_bounds_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ControllerSetpoints(
                photoperiod_hours=16.0,
                day_target_temp=50.0,  # out of range
                night_target_temp=18.0,
                target_vpd=1.0,
                circulation_day_speed=50.0,
                circulation_night_speed=30.0,
                exhaust_base_speed=0.0,
                start_moisture=30.0,
                target_moisture=45.0,
            ).validate()

        with self.assertRaises(ValueError):
            OptimalRanges(
                temp_day_min=26.0,
                temp_day_max=22.0,  # min > max
                temp_night_min=18.0,
                temp_night_max=21.0,
                vpd_min=0.8,
                vpd_max=1.2,
                moisture_min=25.0,
                moisture_max=45.0,
                ppfd_min=100.0,
                ppfd_max=300.0,
                dli_min=6.0,
                dli_max=16.0,
                ec_min=200.0,
                ec_max=900.0,
            ).validate()

    def test_custom_dir_merge_and_user_override_revert(self) -> None:
        custom_plant_dict = {
            "id": "custom_oak",
            "name": "Red Oak / Дуб красный",
            "latin_name": "Quercus rubra",
            "base_temp_c": 6.0,
            "upper_temp_c": 29.0,
            "phases": [
                {
                    "id": "germination",
                    "name": "Germination / Прорастание",
                    "setpoints": {
                        "photoperiod_hours": 14.0,
                        "day_target_temp": 20.0,
                        "night_target_temp": 16.0,
                        "target_vpd": 0.90,
                        "circulation_day_speed": 45.0,
                        "circulation_night_speed": 25.0,
                        "exhaust_base_speed": 10.0,
                        "start_moisture": 30.0,
                        "target_moisture": 45.0,
                    },
                    "optimal": {
                        "temp_day_min": 18.0,
                        "temp_day_max": 23.0,
                        "temp_night_min": 14.0,
                        "temp_night_max": 18.0,
                        "vpd_min": 0.70,
                        "vpd_max": 1.15,
                        "moisture_min": 28.0,
                        "moisture_max": 50.0,
                        "ppfd_min": 120.0,
                        "ppfd_max": 250.0,
                        "dli_min": 6.0,
                        "dli_max": 13.0,
                        "ec_min": 100.0,
                        "ec_max": 600.0,
                    },
                    "advancement": {"min_days": 14, "gdd_target": 150.0, "dli_target": 0.0},
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            fp = os.path.join(tmp, "oak.json")
            Path(fp).write_text(json.dumps(custom_plant_dict), encoding="utf-8")
            cat = PlantCatalog(custom_dir=tmp)
            self.assertIsNotNone(cat.get_plant("custom_oak"))

            # Override built-in paulownia
            paul = cat.get_plant("paulownia")
            assert paul is not None
            orig_temp = paul.phases[0].setpoints.day_target_temp
            modified = PlantProfile.from_dict(paul.to_dict())
            modified.phases[0].setpoints.day_target_temp = 26.0
            cat.upsert_user_plant(modified)
            self.assertTrue(cat.is_user_override("paulownia"))
            self.assertEqual(cat.get_plant("paulownia").phases[0].setpoints.day_target_temp, 26.0)

            # Revert built-in override restores original value
            self.assertEqual(cat.delete_user_plant("paulownia"), "reverted")
            self.assertFalse(cat.is_user_override("paulownia"))
            self.assertEqual(cat.get_plant("paulownia").phases[0].setpoints.day_target_temp, orig_temp)

            # Add and delete purely custom user plant
            temp_custom = PlantProfile(
                id="temp_plant",
                name="Temp Plant",
                latin_name="",
                base_temp_c=8.0,
                upper_temp_c=30.0,
                phases=[
                    Phenophase(
                        id="only",
                        name="Only",
                        setpoints=modified.phases[0].setpoints,
                        optimal=modified.phases[0].optimal,
                        advancement=AdvancementCriteria(min_days=7),
                    )
                ],
            )
            cat.upsert_user_plant(temp_custom)
            self.assertIsNotNone(cat.get_plant("temp_plant"))
            self.assertEqual(cat.delete_user_plant("temp_plant"), "deleted")
            self.assertIsNone(cat.get_plant("temp_plant"))


if __name__ == "__main__":
    unittest.main()
