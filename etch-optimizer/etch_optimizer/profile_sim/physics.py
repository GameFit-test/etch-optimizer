"""Physics building blocks for the feature-scale profile simulator.

Every function here is a SIMPLIFIED, approximate model -- see
configs/plasma_physics.yaml for the constants and the caveats on each.
The goal is the right qualitative physics (angle-dependent sputtering,
energy threshold behavior, pressure-dependent ion scattering, sidewall
passivation) at plausible orders of magnitude, not a calibrated match to
any specific chamber.
"""

from __future__ import annotations

import math
from functools import lru_cache

import yaml
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "configs" / "plasma_physics.yaml"


@lru_cache(maxsize=1)
def load_physics_config() -> dict:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def ion_energy_ev(bias_power_w: float, cfg: dict) -> float:
    """Crude linear proxy for DC self-bias / mean ion energy from RF bias power."""
    return cfg["ion_energy"]["ev_per_watt"] * bias_power_w


def sputter_energy_prefactor(energy_ev: float, cfg: dict) -> float:
    """Threshold sputtering model: yield ~ max(sqrt(E) - sqrt(E_th), 0).
    Standard textbook form (Sigmund-type threshold behavior) -- below the
    threshold energy, ions don't have enough energy to sputter at all."""
    e_th = cfg["ion_energy"]["threshold_ev"]
    if energy_ev <= e_th:
        return 0.0
    return math.sqrt(energy_ev) - math.sqrt(e_th)


def angular_sputter_yield(theta_rad: float, cfg: dict) -> float:
    """Y(theta)/Y(0) = cos(theta) * (1 + k*sin^2(theta)).
    Simplified stand-in for measured sputtering yield curves: yield rises
    off-normal to a peak (~40-55 deg depending on k), then falls to zero
    at grazing incidence (90 deg). Not fit to GaAs-specific data."""
    k = cfg["sputter_yield"]["angular_peak_k"]
    c, s = math.cos(theta_rad), math.sin(theta_rad)
    return max(c * (1 + k * s * s), 0.0)


def ion_flux_baseline(icp_power_w: float, pressure_mtorr: float, cfg: dict) -> float:
    """Rough scaling: more ICP power ionizes more; higher pressure increases
    collisional loss, reducing flux reaching the surface somewhat."""
    coeff = cfg["flux_scaling"]["ion_flux_coeff"]
    return coeff * icp_power_w / math.sqrt(max(pressure_mtorr, 0.1))


def neutral_flux_baseline(total_reactive_flow_sccm: float, cfg: dict) -> float:
    coeff = cfg["flux_scaling"]["neutral_flux_coeff"]
    return coeff * total_reactive_flow_sccm


def ion_angular_sigma_deg(pressure_mtorr: float, cfg: dict) -> float:
    """Ion angular distribution widens with pressure (more sheath
    collisional scattering -> less directional ion bombardment)."""
    base = cfg["angular_spread"]["base_sigma_deg"]
    slope = cfg["angular_spread"]["pressure_widening_deg_per_mtorr"]
    return base + slope * pressure_mtorr


def passivation_strength(passivation_gas_flow_sccm: float, primary_gas_flow_sccm: float, cfg: dict) -> float:
    """Fraction of passivant in the reactive gas mix, scaled by a tunable
    coefficient. Drives suppression of chemical etch on ion-shadowed
    (sidewall) surfaces -- the mechanism reported in literature for how
    BCl3/N2-rich chemistries produce vertical GaAs sidewalls."""
    total = passivation_gas_flow_sccm + primary_gas_flow_sccm
    if total <= 0:
        return 0.0
    frac = passivation_gas_flow_sccm / total
    return min(cfg["chemistry"]["passivation_strength_coeff"] * frac, 1.0)


def local_etch_rate_nm_per_s(
    *,
    material: str,  # "substrate" or "mask"
    ion_flux: float,
    ion_visibility: float,
    ion_mean_angle_rad: float,
    neutral_flux: float,
    neutral_visibility: float,
    energy_ev: float,
    passivation: float,
    cfg: dict,
) -> float:
    """Combine ion-driven physical sputtering + ion-enhanced/chemical
    etching into one local rate (nm/s), for either the substrate or the
    mask material at a given surface point."""
    is_mask = material == "mask"

    chem_reactivity = (
        cfg["chemistry"]["mask_chem_reactivity"] if is_mask
        else cfg["chemistry"]["gaas_chem_reactivity"]
    )
    sputter_ratio = (
        cfg["sputter_yield"]["mask_sputter_yield_ratio"] if is_mask
        else 1.0
    )

    energy_prefactor = sputter_energy_prefactor(energy_ev, cfg)
    yield_theta = angular_sputter_yield(ion_mean_angle_rad, cfg)
    ion_rate = ion_flux * ion_visibility * energy_prefactor * yield_theta * sputter_ratio

    # chemical rate suppressed by passivation in proportion to how SHADOWED
    # the point is from ions (sidewalls, low ion_visibility) -- this is what
    # protects sidewalls while the (ion-exposed) floor keeps etching.
    local_passivation = passivation * (1.0 - ion_visibility)
    chem_rate = neutral_flux * neutral_visibility * chem_reactivity * (1.0 - local_passivation)

    total = cfg["rate_calibration"]["global_rate_nm_per_min"] * (ion_rate + chem_rate)
    return total / 60.0  # nm/min -> nm/s
