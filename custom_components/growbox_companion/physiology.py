"""Pure-Python physiology calculations, GDD/DLI integration, and evaluation."""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import date
from typing import Any

from .models import (
    CycleState,
    MetricEvaluation,
    Phenophase,
    PhysiologySnapshot,
    PlantProfile,
)

# Default warning margin bands beyond optimal min/max before entering "stress"
_WARN_MARGINS: dict[str, float] = {
    "temperature": 1.5,
    "vpd": 0.15,
    "moisture": 5.0,
    "ppfd": 40.0,
    "ec": 200.0,
}


def resolve_sensor_pool(
    values: Iterable[float | None],
    min_valid: float = -math.inf,
    max_valid: float = math.inf,
) -> tuple[float | None, int]:
    """Universal multi-sensor selector matching ESP32 SensorPool::resolve.

    Filters out None, NaN, and out-of-bounds readings (e.g. <5% probe-in-air),
    then returns the statistical median (middle value for odd N, mean of middle
    pair for even N, direct value for N=1) and valid sensor count.
    """
    valid: list[float] = []
    for raw in values:
        if raw is None:
            continue
        fval = float(raw)
        if math.isnan(fval) or fval < min_valid or fval > max_valid:
            continue
        valid.append(fval)
    if not valid:
        return (None, 0)
    valid.sort()
    n = len(valid)
    mid = n // 2
    if n % 2 == 1:
        return (valid[mid], n)
    return (0.5 * (valid[mid - 1] + valid[mid]), n)


def compute_vpd_kpa(temp_c: float | None, rh_pct: float | None) -> float | None:
    """Compute air Vapor Pressure Deficit (kPa) using the Tetens equation."""
    if temp_c is None or rh_pct is None:
        return None
    if math.isnan(temp_c) or math.isnan(rh_pct):
        return None
    clamped_rh = max(0.0, min(100.0, float(rh_pct)))
    svp = 0.61078 * math.exp((17.27 * float(temp_c)) / (float(temp_c) + 237.3))
    vpd = svp * (1.0 - clamped_rh / 100.0)
    return round(max(0.0, vpd), 3)


def compute_dew_point_c(temp_c: float | None, rh_pct: float | None) -> float | None:
    """Compute dew point (°C) using the Magnus-Tetens approximation."""
    if temp_c is None or rh_pct is None:
        return None
    if math.isnan(temp_c) or math.isnan(rh_pct) or rh_pct <= 0.0:
        return None
    rh = max(0.1, min(100.0, float(rh_pct)))
    t = float(temp_c)
    gamma = math.log(rh / 100.0) + (17.27 * t) / (t + 237.3)
    denom = 17.27 - gamma
    if abs(denom) < 1e-6:
        return None
    return round((237.3 * gamma) / denom, 2)


def compute_ppfd(lux: float | None, lux_to_ppfd_factor: float = 0.017) -> float | None:
    """Estimate PPFD (μmol/m²/s) from illuminance (lux)."""
    if lux is None or math.isnan(lux):
        return None
    return round(max(0.0, float(lux)) * float(lux_to_ppfd_factor), 1)


def accumulate_interval(
    cycle_state: CycleState,
    dt_s: float,
    temp_c: float | None,
    ppfd: float | None,
    plant: PlantProfile,
    current_day_str: str,
) -> None:
    """Integrate GDD and DLI over dt_s seconds, handling day rollover."""
    if cycle_state.last_day_key and cycle_state.last_day_key != current_day_str:
        cycle_state.daily_gdd = 0.0
        cycle_state.daily_dli = 0.0
    cycle_state.last_day_key = current_day_str

    if dt_s <= 0.0:
        return

    if temp_c is not None and not math.isnan(temp_c):
        eff_t = min(float(temp_c), plant.upper_temp_c)
        gdd_inc = max(0.0, eff_t - plant.base_temp_c) * (dt_s / 86400.0)
        cycle_state.daily_gdd += gdd_inc
        cycle_state.cumulative_gdd += gdd_inc

    if ppfd is not None and not math.isnan(ppfd) and ppfd > 0.0:
        dli_inc = float(ppfd) * dt_s * 1e-6
        cycle_state.daily_dli += dli_inc
        cycle_state.cumulative_dli += dli_inc


def _evaluate_metric(
    key: str,
    live: float | None,
    min_val: float,
    max_val: float,
    target: float | None = None,
) -> MetricEvaluation:
    if live is None or math.isnan(live):
        return MetricEvaluation(
            key=key,
            live=None,
            min_val=min_val,
            max_val=max_val,
            target=target,
            status="unknown",
            deviation=None,
        )

    val = float(live)
    if min_val <= val <= max_val:
        return MetricEvaluation(
            key=key,
            live=round(val, 2),
            min_val=min_val,
            max_val=max_val,
            target=target,
            status="optimal",
            deviation=0.0,
        )

    width = max(0.0, max_val - min_val)
    margin = max(_WARN_MARGINS.get(key, 0.0), width * 0.15)
    if val < min_val:
        dev = val - min_val
        status = "warning" if abs(dev) <= margin else "stress"
    else:
        dev = val - max_val
        status = "warning" if abs(dev) <= margin else "stress"

    return MetricEvaluation(
        key=key,
        live=round(val, 2),
        min_val=min_val,
        max_val=max_val,
        target=target,
        status=status,
        deviation=round(dev, 2),
    )


def _parse_iso_date(raw: str, fallback: date) -> date:
    if not raw:
        return fallback
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return fallback


def evaluate_physiology(
    phase: Phenophase,
    plant: PlantProfile,
    cycle_state: CycleState,
    readings: dict[str, float | None],
    is_day: bool,
    now_date: date,
) -> PhysiologySnapshot:
    """Evaluate live readings against the active phase's optimal ranges."""
    opt = phase.optimal
    sp = phase.setpoints

    temp_min = opt.temp_day_min if is_day else opt.temp_night_min
    temp_max = opt.temp_day_max if is_day else opt.temp_night_max
    temp_target = sp.day_target_temp if is_day else sp.night_target_temp

    soil_temp = readings.get("soil_temp")
    air_temp = readings.get("air_temp")
    air_rh = readings.get("air_humidity")
    air_vpd_direct = readings.get("air_vpd")
    moisture = readings.get("soil_moisture")
    ppfd = readings.get("ppfd")
    ec = readings.get("ec")

    primary_temp = soil_temp if soil_temp is not None else air_temp
    vpd_kpa = air_vpd_direct if air_vpd_direct is not None else compute_vpd_kpa(air_temp, air_rh)
    dew_point = compute_dew_point_c(air_temp, air_rh)

    projected_dli = None
    if ppfd is not None and not math.isnan(ppfd):
        projected_dli = round(float(ppfd) * sp.photoperiod_hours * 0.0036, 2)

    root_air_delta_t = None
    if soil_temp is not None and air_temp is not None:
        root_air_delta_t = round(float(soil_temp) - float(air_temp), 2)

    ptr = None
    if cycle_state.daily_gdd > 1.5:
        ptr = round(cycle_state.daily_dli / cycle_state.daily_gdd, 2)
    elif cycle_state.cumulative_gdd > 1.0:
        ptr = round(cycle_state.cumulative_dli / cycle_state.cumulative_gdd, 2)

    evaluations: dict[str, MetricEvaluation] = {
        "temperature": _evaluate_metric("temperature", primary_temp, temp_min, temp_max, temp_target),
        "vpd": _evaluate_metric("vpd", vpd_kpa, opt.vpd_min, opt.vpd_max, sp.target_vpd),
        "moisture": _evaluate_metric("moisture", moisture, opt.moisture_min, opt.moisture_max, None),
        "ec": _evaluate_metric("ec", ec, opt.ec_min, opt.ec_max, None),
    }
    if is_day and sp.photoperiod_hours > 0.0:
        evaluations["ppfd"] = _evaluate_metric("ppfd", ppfd, opt.ppfd_min, opt.ppfd_max, None)
    else:
        evaluations["ppfd"] = MetricEvaluation(
            key="ppfd",
            live=round(ppfd, 1) if ppfd is not None and not math.isnan(ppfd) else None,
            min_val=opt.ppfd_min,
            max_val=opt.ppfd_max,
            target=None,
            status="unknown",
            deviation=None,
        )

    active_statuses = [ev.status for ev in evaluations.values() if ev.status != "unknown"]
    if not active_statuses:
        climate_status = "unknown"
    elif "stress" in active_statuses:
        climate_status = "stress"
    elif "warning" in active_statuses:
        climate_status = "warning"
    else:
        climate_status = "optimal"

    # Dates & advancement progress
    sow_dt = _parse_iso_date(cycle_state.sow_date, now_date)
    phase_dt = _parse_iso_date(cycle_state.phase_started_date, now_date)
    cycle_days = max(0, (now_date - sow_dt).days)
    phase_days = max(0, (now_date - phase_dt).days)

    active_idx = 0
    for idx, ph in enumerate(plant.phases):
        if ph.id == phase.id:
            active_idx = idx
            break

    prev_gdd = 0.0
    prev_dli = 0.0
    for prev_ph in plant.phases[:active_idx]:
        if prev_ph.advancement.gdd_target > prev_gdd:
            prev_gdd = prev_ph.advancement.gdd_target
        if prev_ph.advancement.dli_target > prev_dli:
            prev_dli = prev_ph.advancement.dli_target

    adv = phase.advancement
    pcts: list[float] = []
    if adv.min_days > 0:
        pcts.append(min(100.0, (phase_days / adv.min_days) * 100.0))
    if adv.gdd_target > 0.0:
        base_gdd = prev_gdd if 0.0 < prev_gdd < adv.gdd_target else 0.0
        span_gdd = adv.gdd_target - base_gdd
        pcts.append(max(0.0, min(100.0, ((cycle_state.cumulative_gdd - base_gdd) / span_gdd) * 100.0)))
    if adv.dli_target > 0.0:
        base_dli = prev_dli if 0.0 < prev_dli < adv.dli_target else 0.0
        span_dli = adv.dli_target - base_dli
        pcts.append(max(0.0, min(100.0, ((cycle_state.cumulative_dli - base_dli) / span_dli) * 100.0)))

    phase_progress_pct = round(min(pcts), 1) if pcts else 100.0
    all_criteria_met = (not pcts) or all(p >= 100.0 for p in pcts)

    next_ph = plant.next_phase(phase.id)
    phase_ready = bool(next_ph is not None and all_criteria_met)

    # ETA estimation using days remaining and observed GDD rate
    eta_candidates: list[float] = []
    if adv.min_days > 0 and phase_days < adv.min_days:
        eta_candidates.append(float(adv.min_days - phase_days))
    if adv.gdd_target > 0.0 and cycle_state.cumulative_gdd < adv.gdd_target:
        elapsed = max(float(cycle_days), 0.5)
        avg_gdd_rate = cycle_state.cumulative_gdd / elapsed if cycle_days >= 1 else 0.0
        if avg_gdd_rate < 1.0 and primary_temp is not None:
            est_rate = max(0.0, min(float(primary_temp), plant.upper_temp_c) - plant.base_temp_c)
            avg_gdd_rate = max(avg_gdd_rate, est_rate)
        if avg_gdd_rate > 0.2:
            eta_candidates.append((adv.gdd_target - cycle_state.cumulative_gdd) / avg_gdd_rate)
    if adv.dli_target > 0.0 and cycle_state.cumulative_dli < adv.dli_target:
        elapsed = max(float(cycle_days), 0.5)
        avg_dli_rate = cycle_state.cumulative_dli / elapsed if cycle_days >= 1 else 0.0
        if avg_dli_rate < 0.5 and projected_dli is not None and projected_dli > 0.0:
            avg_dli_rate = max(avg_dli_rate, projected_dli)
        if avg_dli_rate > 0.1:
            eta_candidates.append((adv.dli_target - cycle_state.cumulative_dli) / avg_dli_rate)

    phase_eta_days: float | None
    if phase_ready:
        phase_eta_days = 0.0
    elif eta_candidates:
        phase_eta_days = round(max(eta_candidates), 1)
    else:
        phase_eta_days = None

    # Milestones list for markdown dashboard (completed < active_idx, active == active_idx, pending > active_idx)
    milestones: list[dict[str, Any]] = []
    for idx, ph in enumerate(plant.phases):
        a = ph.advancement
        if idx < active_idx:
            ph_pct = 100.0
            ph_reached = True
        elif idx == active_idx:
            ph_pct = phase_progress_pct
            ph_reached = all_criteria_met
        else:
            ph_pct = 0.0
            ph_reached = False
        milestones.append(
            {
                "id": ph.id,
                "name": ph.name,
                "active": idx == active_idx,
                "min_days": a.min_days,
                "gdd_target": a.gdd_target,
                "dli_target": a.dli_target,
                "progress_pct": ph_pct,
                "reached": ph_reached,
            }
        )

    return PhysiologySnapshot(
        is_day=is_day,
        temp_min=temp_min,
        temp_max=temp_max,
        temp_target=temp_target,
        vpd_min=opt.vpd_min,
        vpd_max=opt.vpd_max,
        vpd_target=sp.target_vpd,
        moisture_min=opt.moisture_min,
        moisture_max=opt.moisture_max,
        ppfd_min=opt.ppfd_min,
        ppfd_max=opt.ppfd_max,
        dli_min=opt.dli_min,
        dli_max=opt.dli_max,
        ec_min=opt.ec_min,
        ec_max=opt.ec_max,
        soil_moisture_pct=round(float(moisture), 1) if moisture is not None and not math.isnan(moisture) else None,
        soil_temp_c=round(float(soil_temp), 1) if soil_temp is not None and not math.isnan(soil_temp) else None,
        air_temp_c=round(float(air_temp), 1) if air_temp is not None and not math.isnan(air_temp) else None,
        air_humidity_pct=round(float(air_rh), 1) if air_rh is not None and not math.isnan(air_rh) else None,
        illuminance_lx=round(float(readings["illuminance"]), 0)
        if readings.get("illuminance") is not None and not math.isnan(float(readings["illuminance"]))
        else None,
        ec_us_cm=round(float(ec), 0) if ec is not None and not math.isnan(ec) else None,
        air_vpd_kpa=vpd_kpa,
        dew_point_c=dew_point,
        ppfd=round(ppfd, 1) if ppfd is not None and not math.isnan(ppfd) else None,
        projected_dli=projected_dli,
        root_air_delta_t=root_air_delta_t,
        ptr=ptr,
        daily_gdd=round(cycle_state.daily_gdd, 2),
        cumulative_gdd=round(cycle_state.cumulative_gdd, 2),
        daily_dli=round(cycle_state.daily_dli, 2),
        cumulative_dli=round(cycle_state.cumulative_dli, 2),
        cycle_days=cycle_days,
        phase_days=phase_days,
        phase_progress_pct=phase_progress_pct,
        phase_eta_days=phase_eta_days,
        phase_ready=phase_ready,
        next_phase_id=next_ph.id if next_ph else None,
        next_phase_name=next_ph.name if next_ph else None,
        climate_status=climate_status,
        climate_optimal=(climate_status == "optimal"),
        evaluations=evaluations,
        milestones=milestones,
    )
