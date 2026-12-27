"""Unit tests for pure-Python physiology engine."""

from __future__ import annotations

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "custom_components"))

from mock_ha import install_mock_ha  # noqa: E402

install_mock_ha()

from growbox_companion.catalog import PlantCatalog  # noqa: E402
from growbox_companion.models import CycleState  # noqa: E402
from growbox_companion.physiology import (  # noqa: E402
    accumulate_interval,
    compute_dew_point_c,
    compute_ppfd,
    compute_vpd_kpa,
    evaluate_physiology,
)


class TestPhysiology(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = PlantCatalog()
        self.paulownia = self.catalog.get_plant("paulownia")
        assert self.paulownia is not None

    def test_vpd_dew_point_and_ppfd(self) -> None:
        vpd = compute_vpd_kpa(25.0, 50.0)
        self.assertIsNotNone(vpd)
        self.assertAlmostEqual(vpd, 1.584, delta=0.02)

        dp = compute_dew_point_c(25.0, 50.0)
        self.assertIsNotNone(dp)
        self.assertAlmostEqual(dp, 13.86, delta=0.2)

        self.assertEqual(compute_ppfd(10000.0, 0.017), 170.0)
        self.assertIsNone(compute_vpd_kpa(None, 50.0))
        self.assertIsNone(compute_dew_point_c(20.0, 0.0))

    def test_gdd_and_dli_accumulation_and_rollover(self) -> None:
        st = CycleState(plant_id="paulownia", phase_id="germination", last_day_key="2026-12-01")
        # 1 day (86400 s) at 25 C (base 10, upper 30) -> 15 GDD; PPFD 100 -> 8.64 mol/m2
        accumulate_interval(st, 86400.0, 25.0, 100.0, self.paulownia, "2026-12-01")
        self.assertAlmostEqual(st.daily_gdd, 15.0, delta=0.01)
        self.assertAlmostEqual(st.cumulative_gdd, 15.0, delta=0.01)
        self.assertAlmostEqual(st.daily_dli, 8.64, delta=0.01)
        self.assertAlmostEqual(st.cumulative_dli, 8.64, delta=0.01)

        # Next day resets daily counters, keeps cumulative
        accumulate_interval(st, 3600.0, 35.0, 200.0, self.paulownia, "2026-12-02")
        # Clamped at upper_temp_c=30 -> (30-10)/24 = 0.833
        self.assertAlmostEqual(st.daily_gdd, 20.0 / 24.0, delta=0.01)
        self.assertAlmostEqual(st.cumulative_gdd, 15.0 + 20.0 / 24.0, delta=0.01)
        self.assertAlmostEqual(st.daily_dli, 0.72, delta=0.01)

    def test_day_night_band_evaluation_and_readiness(self) -> None:
        ph = self.paulownia.get_phase("germination")
        assert ph is not None
        today = date(2026, 12, 22)
        st = CycleState(
            plant_id="paulownia",
            phase_id="germination",
            sow_date=(today - timedelta(days=5)).isoformat(),
            phase_started_date=(today - timedelta(days=5)).isoformat(),
            daily_gdd=12.0,
            cumulative_gdd=60.0,
            daily_dli=6.0,
            cumulative_dli=25.0,
            last_day_key=today.isoformat(),
        )
        # Optimal day reading
        snap_day = evaluate_physiology(
            phase=ph,
            plant=self.paulownia,
            cycle_state=st,
            readings={
                "soil_temp": 26.5,
                "air_temp": 24.0,
                "air_humidity": 78.0,
                "soil_moisture": 42.0,
                "ppfd": 120.0,
                "ec": 200.0,
            },
            is_day=True,
            now_date=today,
        )
        self.assertTrue(snap_day.climate_optimal)
        self.assertEqual(snap_day.temp_min, ph.optimal.temp_day_min)
        self.assertEqual(snap_day.temp_max, ph.optimal.temp_day_max)
        self.assertAlmostEqual(snap_day.root_air_delta_t, 2.5, delta=0.01)
        self.assertAlmostEqual(snap_day.ptr, 0.5, delta=0.01)
        self.assertFalse(snap_day.phase_ready)
        self.assertEqual(snap_day.next_phase_id, "early_seedling")

        # Night band switches temp_min/max downward; 26.5 C is optimal for night too (23..27),
        # while 18 C is stress
        snap_night = evaluate_physiology(
            phase=ph,
            plant=self.paulownia,
            cycle_state=st,
            readings={"soil_temp": 18.0, "air_temp": 18.0, "air_humidity": 50.0, "soil_moisture": 15.0},
            is_day=False,
            now_date=today,
        )
        self.assertEqual(snap_night.temp_min, ph.optimal.temp_night_min)
        self.assertEqual(snap_night.climate_status, "stress")
        self.assertFalse(snap_night.climate_optimal)

        # Satisfy min_days (10) and gdd_target (110) -> phase_ready True
        st.sow_date = (today - timedelta(days=12)).isoformat()
        st.phase_started_date = (today - timedelta(days=12)).isoformat()
        st.cumulative_gdd = 120.0
        snap_ready = evaluate_physiology(ph, self.paulownia, st, {}, True, today)
        self.assertTrue(snap_ready.phase_ready)
        self.assertEqual(snap_ready.phase_progress_pct, 100.0)
        self.assertEqual(snap_ready.phase_eta_days, 0.0)

    def test_milestone_monotonic_phase_progress(self) -> None:
        veg = self.paulownia.get_phase("vegetative")
        assert veg is not None
        today = date(2026, 12, 28)
        st = CycleState(
            plant_id="paulownia",
            phase_id="vegetative",
            sow_date="2026-11-25",
            phase_started_date="2026-12-27",
            cumulative_gdd=480.66,
            cumulative_dli=202.58,
            last_day_key=today.isoformat(),
        )
        snap = evaluate_physiology(veg, self.paulownia, st, {}, False, today)
        ms = {m["id"]: m for m in snap.milestones}
        # Completed earlier phases show Reached (100%)
        self.assertTrue(ms["germination"]["reached"])
        self.assertEqual(ms["germination"]["progress_pct"], 100.0)
        self.assertTrue(ms["early_seedling"]["reached"])
        self.assertEqual(ms["early_seedling"]["progress_pct"], 100.0)
        # Active phase shows incremental progress within Vegetative, not exceeded by future Hardening phase
        self.assertFalse(ms["vegetative"]["reached"])
        self.assertGreater(ms["vegetative"]["progress_pct"], 0.0)
        self.assertLess(ms["vegetative"]["progress_pct"], 10.0)
        # Future phase (Hardening) has not started -> 0.0% and not reached
        self.assertFalse(ms["hardening"]["reached"])
        self.assertEqual(ms["hardening"]["progress_pct"], 0.0)


if __name__ == "__main__":
    unittest.main()
