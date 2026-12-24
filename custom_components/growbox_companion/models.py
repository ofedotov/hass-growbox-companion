"""Pure-Python data models and validators for GrowBox Companion."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

# Physical bounds mirrored from esphome-growbox-controller
_PHOTOPERIOD_BOUNDS = (0.0, 24.0)
_TEMP_BOUNDS = (5.0, 45.0)
_VPD_BOUNDS = (0.10, 3.00)
_FAN_BOUNDS = (0.0, 100.0)
_MOISTURE_BOUNDS = (5.0, 95.0)


def _require_range(name: str, value: float, lo: float, hi: float) -> float:
    fval = float(value)
    if fval < lo or fval > hi:
        raise ValueError(f"{name}={fval} out of bounds [{lo}, {hi}]")
    return fval


def _require_pair(name: str, lo_val: float, hi_val: float, abs_lo: float | None = None, abs_hi: float | None = None) -> tuple[float, float]:
    lo = float(lo_val)
    hi = float(hi_val)
    if abs_lo is not None and lo < abs_lo:
        raise ValueError(f"{name}_min={lo} below allowed minimum {abs_lo}")
    if abs_hi is not None and hi > abs_hi:
        raise ValueError(f"{name}_max={hi} above allowed maximum {abs_hi}")
    if lo > hi:
        raise ValueError(f"{name}_min ({lo}) must be <= {name}_max ({hi})")
    return lo, hi


@dataclass
class ControllerSetpoints:
    """Setpoint values pushed to the ESPHome growbox_controller numbers."""

    photoperiod_hours: float
    day_target_temp: float
    night_target_temp: float
    target_vpd: float
    circulation_day_speed: float
    circulation_night_speed: float
    exhaust_base_speed: float
    start_moisture: float
    target_moisture: float

    def validate(self) -> None:
        _require_range("photoperiod_hours", self.photoperiod_hours, *_PHOTOPERIOD_BOUNDS)
        _require_range("day_target_temp", self.day_target_temp, *_TEMP_BOUNDS)
        _require_range("night_target_temp", self.night_target_temp, *_TEMP_BOUNDS)
        _require_range("target_vpd", self.target_vpd, *_VPD_BOUNDS)
        _require_range("circulation_day_speed", self.circulation_day_speed, *_FAN_BOUNDS)
        _require_range("circulation_night_speed", self.circulation_night_speed, *_FAN_BOUNDS)
        _require_range("exhaust_base_speed", self.exhaust_base_speed, *_FAN_BOUNDS)
        _require_range("start_moisture", self.start_moisture, *_MOISTURE_BOUNDS)
        _require_range("target_moisture", self.target_moisture, *_MOISTURE_BOUNDS)
        if float(self.start_moisture) > float(self.target_moisture):
            raise ValueError(
                f"start_moisture ({self.start_moisture}) must be <= target_moisture ({self.target_moisture})"
            )

    def to_dict(self) -> dict[str, float]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ControllerSetpoints":
        obj = cls(
            photoperiod_hours=float(data["photoperiod_hours"]),
            day_target_temp=float(data["day_target_temp"]),
            night_target_temp=float(data["night_target_temp"]),
            target_vpd=float(data["target_vpd"]),
            circulation_day_speed=float(data["circulation_day_speed"]),
            circulation_night_speed=float(data["circulation_night_speed"]),
            exhaust_base_speed=float(data["exhaust_base_speed"]),
            start_moisture=float(data["start_moisture"]),
            target_moisture=float(data["target_moisture"]),
        )
        obj.validate()
        return obj


@dataclass
class OptimalRanges:
    """Optimal min/max envelope bounds for graphs and physiology scoring."""

    temp_day_min: float
    temp_day_max: float
    temp_night_min: float
    temp_night_max: float
    vpd_min: float
    vpd_max: float
    moisture_min: float
    moisture_max: float
    ppfd_min: float
    ppfd_max: float
    dli_min: float
    dli_max: float
    ec_min: float
    ec_max: float

    def validate(self) -> None:
        _require_pair("temp_day", self.temp_day_min, self.temp_day_max, 0.0, 50.0)
        _require_pair("temp_night", self.temp_night_min, self.temp_night_max, 0.0, 50.0)
        _require_pair("vpd", self.vpd_min, self.vpd_max, 0.0, 4.0)
        _require_pair("moisture", self.moisture_min, self.moisture_max, 0.0, 100.0)
        _require_pair("ppfd", self.ppfd_min, self.ppfd_max, 0.0, 2500.0)
        _require_pair("dli", self.dli_min, self.dli_max, 0.0, 100.0)
        _require_pair("ec", self.ec_min, self.ec_max, 0.0, 10000.0)

    def to_dict(self) -> dict[str, float]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OptimalRanges":
        obj = cls(
            temp_day_min=float(data["temp_day_min"]),
            temp_day_max=float(data["temp_day_max"]),
            temp_night_min=float(data["temp_night_min"]),
            temp_night_max=float(data["temp_night_max"]),
            vpd_min=float(data["vpd_min"]),
            vpd_max=float(data["vpd_max"]),
            moisture_min=float(data["moisture_min"]),
            moisture_max=float(data["moisture_max"]),
            ppfd_min=float(data["ppfd_min"]),
            ppfd_max=float(data["ppfd_max"]),
            dli_min=float(data["dli_min"]),
            dli_max=float(data["dli_max"]),
            ec_min=float(data["ec_min"]),
            ec_max=float(data["ec_max"]),
        )
        obj.validate()
        return obj


@dataclass
class AdvancementCriteria:
    """Criteria used to calculate progress and readiness for the next phase."""

    min_days: int = 0
    gdd_target: float = 0.0
    dli_target: float = 0.0

    def validate(self) -> None:
        if int(self.min_days) < 0:
            raise ValueError("min_days must be >= 0")
        if float(self.gdd_target) < 0.0:
            raise ValueError("gdd_target must be >= 0")
        if float(self.dli_target) < 0.0:
            raise ValueError("dli_target must be >= 0")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AdvancementCriteria":
        obj = cls(
            min_days=int(data.get("min_days", 0)),
            gdd_target=float(data.get("gdd_target", 0.0)),
            dli_target=float(data.get("dli_target", 0.0)),
        )
        obj.validate()
        return obj


@dataclass
class Phenophase:
    """One growth/propagation phase within a plant profile."""

    id: str
    name: str
    setpoints: ControllerSetpoints
    optimal: OptimalRanges
    advancement: AdvancementCriteria = field(default_factory=AdvancementCriteria)
    notes: str = ""

    def validate(self) -> None:
        if not self.id or not self.id.strip():
            raise ValueError("phase id must be non-empty")
        if not self.name or not self.name.strip():
            raise ValueError("phase name must be non-empty")
        self.setpoints.validate()
        self.optimal.validate()
        self.advancement.validate()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "notes": self.notes,
            "setpoints": self.setpoints.to_dict(),
            "optimal": self.optimal.to_dict(),
            "advancement": self.advancement.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Phenophase":
        obj = cls(
            id=str(data["id"]).strip(),
            name=str(data["name"]).strip(),
            setpoints=ControllerSetpoints.from_dict(data["setpoints"]),
            optimal=OptimalRanges.from_dict(data["optimal"]),
            advancement=AdvancementCriteria.from_dict(data.get("advancement", {})),
            notes=str(data.get("notes", "")),
        )
        obj.validate()
        return obj


@dataclass
class PlantProfile:
    """Complete plant profile with base/upper thermal limits and ordered phases."""

    id: str
    name: str
    latin_name: str
    base_temp_c: float
    upper_temp_c: float
    phases: list[Phenophase]
    notes: str = ""

    def validate(self) -> None:
        if not self.id or not self.id.strip():
            raise ValueError("plant id must be non-empty")
        if not self.name or not self.name.strip():
            raise ValueError("plant name must be non-empty")
        if float(self.base_temp_c) >= float(self.upper_temp_c):
            raise ValueError("base_temp_c must be < upper_temp_c")
        if not self.phases:
            raise ValueError(f"plant '{self.id}' must define at least one phase")
        seen_ids: set[str] = set()
        seen_names: set[str] = set()
        for ph in self.phases:
            ph.validate()
            if ph.id in seen_ids:
                raise ValueError(f"duplicate phase id '{ph.id}' in plant '{self.id}'")
            if ph.name in seen_names:
                raise ValueError(f"duplicate phase name '{ph.name}' in plant '{self.id}'")
            seen_ids.add(ph.id)
            seen_names.add(ph.name)

    def get_phase(self, phase_id: str) -> Phenophase | None:
        for ph in self.phases:
            if ph.id == phase_id:
                return ph
        return None

    def get_phase_by_name(self, name: str) -> Phenophase | None:
        for ph in self.phases:
            if ph.name == name:
                return ph
        return None

    def next_phase(self, phase_id: str) -> Phenophase | None:
        for idx, ph in enumerate(self.phases):
            if ph.id == phase_id and idx + 1 < len(self.phases):
                return self.phases[idx + 1]
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "latin_name": self.latin_name,
            "base_temp_c": self.base_temp_c,
            "upper_temp_c": self.upper_temp_c,
            "notes": self.notes,
            "phases": [p.to_dict() for p in self.phases],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PlantProfile":
        obj = cls(
            id=str(data["id"]).strip(),
            name=str(data["name"]).strip(),
            latin_name=str(data.get("latin_name", "")).strip(),
            base_temp_c=float(data["base_temp_c"]),
            upper_temp_c=float(data["upper_temp_c"]),
            phases=[Phenophase.from_dict(p) for p in data["phases"]],
            notes=str(data.get("notes", "")),
        )
        obj.validate()
        return obj


@dataclass
class CycleState:
    """Persisted runtime state for one growbox companion instance."""

    plant_id: str
    phase_id: str
    sow_date: str = ""
    phase_started_date: str = ""
    daily_gdd: float = 0.0
    cumulative_gdd: float = 0.0
    daily_dli: float = 0.0
    cumulative_dli: float = 0.0
    last_day_key: str = ""
    last_synced_at: str = ""

    def ensure_dates(self, today: date) -> None:
        iso = today.isoformat()
        if not self.sow_date:
            self.sow_date = iso
        if not self.phase_started_date:
            self.phase_started_date = iso
        if not self.last_day_key:
            self.last_day_key = iso

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any], default_plant_id: str, default_phase_id: str) -> "CycleState":
        return cls(
            plant_id=str(data.get("plant_id") or default_plant_id),
            phase_id=str(data.get("phase_id") or default_phase_id),
            sow_date=str(data.get("sow_date") or ""),
            phase_started_date=str(data.get("phase_started_date") or ""),
            daily_gdd=float(data.get("daily_gdd", 0.0)),
            cumulative_gdd=float(data.get("cumulative_gdd", 0.0)),
            daily_dli=float(data.get("daily_dli", 0.0)),
            cumulative_dli=float(data.get("cumulative_dli", 0.0)),
            last_day_key=str(data.get("last_day_key") or ""),
            last_synced_at=str(data.get("last_synced_at") or ""),
        )


@dataclass
class MetricEvaluation:
    """Evaluation of a single live metric against its optimal band."""

    key: str
    live: float | None
    min_val: float
    max_val: float
    target: float | None
    status: str  # "optimal" | "warning" | "stress" | "unknown"
    deviation: float | None  # signed offset from nearest bound (0.0 when inside optimal)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PhysiologySnapshot:
    """Computed physiology metrics, evaluations, and phase progress."""

    is_day: bool
    temp_min: float
    temp_max: float
    temp_target: float
    vpd_min: float
    vpd_max: float
    vpd_target: float
    moisture_min: float
    moisture_max: float
    ppfd_min: float
    ppfd_max: float
    dli_min: float
    dli_max: float
    ec_min: float
    ec_max: float

    air_vpd_kpa: float | None
    dew_point_c: float | None
    ppfd: float | None
    projected_dli: float | None
    root_air_delta_t: float | None
    ptr: float | None

    daily_gdd: float
    cumulative_gdd: float
    daily_dli: float
    cumulative_dli: float

    cycle_days: int
    phase_days: int
    phase_progress_pct: float
    phase_eta_days: float | None
    phase_ready: bool
    next_phase_id: str | None
    next_phase_name: str | None

    climate_status: str  # "optimal" | "warning" | "stress" | "unknown"
    climate_optimal: bool
    soil_moisture_pct: float | None = None
    soil_temp_c: float | None = None
    air_temp_c: float | None = None
    air_humidity_pct: float | None = None
    illuminance_lx: float | None = None
    ec_us_cm: float | None = None
    evaluations: dict[str, MetricEvaluation] = field(default_factory=dict)
    milestones: list[dict[str, Any]] = field(default_factory=list)
