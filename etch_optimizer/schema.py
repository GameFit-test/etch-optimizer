"""Core data structures for an etch run: context, recipe, and measurement."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Context:
    """Fixed, non-optimized properties of the physical sample being etched.

    These describe *what you have on the tool right now*. They are logged
    and used as conditioning features so the surrogate model learns their
    effect on outcomes, but for a given real experiment you fix them
    (you don't get to choose whether your sample is a wafer or a chip --
    you tell the optimizer what it is, and it proposes knobs accordingly).
    """

    material: str  # e.g. "Si", "GaAs", "SiO2", "SiNx", "InP", "GaN", "AlGaAs"
    mask_material: str  # e.g. "photoresist", "Ni", "SiO2_hardmask", "Cr"
    mounting_method: str  # e.g. "chip_no_grease", "chip_with_grease", "full_wafer_esc"
    sample_form: str  # "full_wafer" or "diced_chip"
    sample_size_mm: float  # diameter (wafer) or characteristic dimension (chip)
    mask_thickness_nm: Optional[float] = None
    film_thickness_nm: Optional[float] = None  # target film/epilayer thickness if known
    notes: str = ""


@dataclass
class RecipeParams:
    """The physical process knobs actually sent to the ICP-RIE tool."""

    icp_power_w: float
    bias_power_w: float
    pressure_mtorr: float
    primary_gas: str
    primary_gas_flow_sccm: float
    passivation_gas: str
    passivation_gas_flow_sccm: float
    o2_flow_sccm: float
    temperature_c: float
    time_s: float


@dataclass
class NormalizedParams:
    """The [0,1] dial values the Ax optimizer actually searches over,
    before being mapped to physical units for a specific material."""

    icp_power_frac: float
    bias_power_frac: float
    pressure_frac: float
    primary_gas_frac: float
    passivation_gas_frac: float
    o2_frac: float
    temperature_frac: float
    time_s: float  # kept in real units -- it's already comparable across materials


@dataclass
class Measurement:
    """Measured results from a completed etch run. Fill in what you have;
    leave the rest as None -- the optimizer only uses metrics you provide."""

    etch_rate_nm_min: Optional[float] = None
    selectivity: Optional[float] = None
    sidewall_angle_deg: Optional[float] = None  # raw measured angle; error computed later
    roughness_rms_nm: Optional[float] = None  # ETCHED FLOOR roughness (typical AFM reading)
    sidewall_roughness_rms_nm: Optional[float] = None  # optional: striations on the sidewall itself, if measured separately
    uniformity_pct_range: Optional[float] = None
    notes: str = ""

    def sidewall_angle_error_deg(self) -> Optional[float]:
        if self.sidewall_angle_deg is None:
            return None
        return abs(90.0 - self.sidewall_angle_deg)


@dataclass
class Run:
    """One full record: a proposed/executed recipe, its context, and
    (once available) its measured outcome."""

    context: Context
    recipe: RecipeParams
    normalized: NormalizedParams
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    trial_index: Optional[int] = None  # Ax trial index, links back to the optimizer
    created_ts: float = field(default_factory=time.time)
    operator: str = ""
    tool_id: str = ""
    measurement: Optional[Measurement] = None
    status: str = "proposed"  # proposed -> running -> measured -> abandoned

    def to_flat_dict(self) -> dict:
        """Flatten for CSV/DataFrame logging."""
        d = {
            "run_id": self.run_id,
            "trial_index": self.trial_index,
            "created_ts": self.created_ts,
            "operator": self.operator,
            "tool_id": self.tool_id,
            "status": self.status,
        }
        d.update({f"ctx_{k}": v for k, v in asdict(self.context).items()})
        d.update({f"recipe_{k}": v for k, v in asdict(self.recipe).items()})
        d.update({f"norm_{k}": v for k, v in asdict(self.normalized).items()})
        if self.measurement is not None:
            m = asdict(self.measurement)
            m["sidewall_angle_error_deg"] = self.measurement.sidewall_angle_error_deg()
            d.update({f"meas_{k}": v for k, v in m.items()})
        return d
