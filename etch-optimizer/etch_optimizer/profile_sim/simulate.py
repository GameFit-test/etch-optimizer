"""Feature-scale profile simulation: evolves a 2D cross-section grid over
time using local ion/neutral flux (attenuated by ballistic shadowing) and
angle-dependent etch rates.

Grid convention: j (row) increases downward (into the substrate), i
(column) is lateral position. material[j,i]: 0=void, 1=substrate, 2=mask.
fill[j,i] in [0,1]: fraction of the cell still solid (volume-of-fluid
style erosion, avoids needing full level-set reinitialization).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import numpy as np

from etch_optimizer.profile_sim import physics as P
from etch_optimizer.profile_sim import visibility as V
from etch_optimizer.schema import Context, RecipeParams

VOID, SUBSTRATE, MASK = 0, 1, 2


@dataclass
class SimResult:
    material: np.ndarray       # final (ny, nx) grid, 0/1/2
    fill: np.ndarray
    dx_nm: float
    dy_nm: float
    x0_nm: float
    y0_nm: float                # physical y of row 0 (top of domain)
    depth_nm: float             # measured etched depth at trench center
    sidewall_angle_deg: float   # measured from the actual simulated profile
    floor_roughness_rms_nm: float
    mask_remaining_nm: float
    mask_consumed_nm: float
    selectivity_emergent: float
    elapsed_steps: int


def _find_surface_cells(material: np.ndarray, fill: np.ndarray):
    ny, nx = material.shape
    solid = material != VOID
    surface = []
    for j in range(ny):
        for i in range(nx):
            if not solid[j, i]:
                continue
            if j == 0:
                surface.append((j, i))
                continue
            # touches a void neighbor (4-connected) -> it's a surface cell
            if (
                (j > 0 and material[j - 1, i] == VOID)
                or (j < ny - 1 and material[j + 1, i] == VOID)
                or (i > 0 and material[j, i - 1] == VOID)
                or (i < nx - 1 and material[j, i + 1] == VOID)
            ):
                surface.append((j, i))
    return surface


def simulate(
    context: Context,
    recipe: RecipeParams,
    seed: int = 0,
    feature_width_nm: float | None = None,
    progress_callback=None,
) -> SimResult:
    cfg = P.load_physics_config()
    gcfg = cfg["grid"]
    rng = random.Random(seed)

    nx, ny = gcfg["nx"], gcfg["ny"]
    fw = feature_width_nm or gcfg["feature_width_nm"]
    mask_thickness = context.mask_thickness_nm or 300.0

    # Quick pre-estimate of expected depth (full visibility, normal
    # incidence -- i.e. an upper bound before shadowing) so the grid
    # resolution scales with THIS recipe's actual etch rate, instead of a
    # fixed depth budget that would be far too coarse or far too fine
    # depending on the settings.
    energy_ev = P.ion_energy_ev(recipe.bias_power_w, cfg)
    ion_flux = P.ion_flux_baseline(recipe.icp_power_w, recipe.pressure_mtorr, cfg)
    total_flow = recipe.primary_gas_flow_sccm + recipe.passivation_gas_flow_sccm
    neutral_flux = P.neutral_flux_baseline(total_flow, cfg)
    sigma_deg = P.ion_angular_sigma_deg(recipe.pressure_mtorr, cfg)
    passivation = P.passivation_strength(recipe.passivation_gas_flow_sccm, recipe.primary_gas_flow_sccm, cfg)

    est_rate_nm_s = P.local_etch_rate_nm_per_s(
        material="substrate", ion_flux=ion_flux, ion_visibility=1.0, ion_mean_angle_rad=0.0,
        neutral_flux=neutral_flux, neutral_visibility=1.0, energy_ev=energy_ev,
        passivation=passivation, cfg=cfg,
    )
    est_depth_nm = est_rate_nm_s * recipe.time_s
    depth_budget = max(min(est_depth_nm * 1.5 + mask_thickness, 30000.0), 200.0 + mask_thickness)

    dy = depth_budget / (ny * 0.8)
    domain_width_nm = fw * 3.0
    dx = domain_width_nm / nx

    j_mask_top = 0
    j0 = max(int(round(mask_thickness / dy)), 1)  # row where substrate begins
    if j0 >= ny - 5:
        j0 = ny - 5  # keep some substrate depth available regardless

    material = np.full((ny, nx), SUBSTRATE, dtype=np.int8)
    fill = np.ones((ny, nx), dtype=np.float64)

    x_coords = (np.arange(nx) - nx / 2) * dx
    opening_half = fw / 2.0
    in_opening = np.abs(x_coords) < opening_half

    for j in range(j0):
        material[j, :] = np.where(in_opening, VOID, MASK)
        fill[j, :] = np.where(in_opening, 0.0, 1.0)

    # ion energy / flux / passivation already computed above for grid sizing

    total_time_s = recipe.time_s
    n_steps = 90
    dt = total_time_s / n_steps

    n_ion_rays = gcfg["n_ion_rays"]
    n_neutral_rays = gcfg["n_neutral_rays"]
    recompute_every = gcfg["visibility_recompute_every_n_steps"]

    cached_vis = {}

    for step in range(n_steps):
        surface_cells = _find_surface_cells(material, fill)
        if not surface_cells:
            break

        need_recompute = (step % recompute_every == 0) or not cached_vis
        if need_recompute:
            cached_vis = {}
            for (j, i) in surface_cells:
                if j == 0:
                    iv, ia = 1.0, 0.0
                    nv = 1.0
                else:
                    iv, ia = V.ion_visibility(material, nx, ny, i, j, sigma_deg, n_ion_rays, rng)
                    nv = V.neutral_visibility(material, nx, ny, i, j, n_neutral_rays, rng)
                cached_vis[(j, i)] = (iv, ia, nv)

        for (j, i) in surface_cells:
            if (j, i) not in cached_vis:
                cached_vis[(j, i)] = (1.0, 0.0, 1.0)
            iv, ia, nv = cached_vis[(j, i)]
            mat_name = "mask" if material[j, i] == MASK else "substrate"
            rate = P.local_etch_rate_nm_per_s(
                material=mat_name,
                ion_flux=ion_flux,
                ion_visibility=iv,
                ion_mean_angle_rad=ia,
                neutral_flux=neutral_flux,
                neutral_visibility=nv,
                energy_ev=energy_ev,
                passivation=passivation,
                cfg=cfg,
            )
            fill[j, i] -= rate * dt / dy
            if fill[j, i] <= 0:
                fill[j, i] = 0.0
                material[j, i] = VOID

        if progress_callback:
            progress_callback(step, n_steps)

    return _measure_result(material, fill, dx, dy, j0, mask_thickness, x_coords)


def _measure_result(material, fill, dx, dy, j0, mask_thickness, x_coords) -> SimResult:
    ny, nx = material.shape
    cx = nx // 2

    # depth at trench center: first substrate-origin row (>= j0) that is now void
    depth_row = None
    for j in range(j0, ny):
        if material[j, cx] == VOID:
            depth_row = j
    depth_nm = (depth_row - j0 + 1) * dy if depth_row is not None else 0.0

    # mask remaining: how many mask-band rows at the mask columns are still solid
    mask_cols = np.where(np.abs(x_coords) > (x_coords.max() * 0.4))[0]
    mask_remaining_rows = 0
    if len(mask_cols) > 0:
        col = mask_cols[len(mask_cols) // 2]
        for j in range(j0):
            if material[j, col] == MASK:
                mask_remaining_rows += 1
    mask_remaining_nm = mask_remaining_rows * dy
    mask_consumed_nm = max(mask_thickness - mask_remaining_nm, 0.0)

    # sidewall angle: fit the trench wall on the left side using the
    # boundary between void and solid across depth
    wall_points = []
    wall_row_range = range(j0, depth_row + 1) if depth_row is not None else range(0)
    for j in wall_row_range:
        row_solid = np.where(material[j, :cx] != VOID)[0]
        if len(row_solid) > 0:
            wall_points.append((row_solid[-1], j))
    if len(wall_points) >= 3:
        xs = np.array([p[0] for p in wall_points], dtype=float) * dx
        ys = np.array([p[1] for p in wall_points], dtype=float) * dy
        # fit x = a*y + b (wall position vs depth); angle from vertical
        A = np.vstack([ys, np.ones_like(ys)]).T
        slope, _ = np.linalg.lstsq(A, xs, rcond=None)[0]
        angle_from_vertical = math.degrees(math.atan(abs(slope)))
        sidewall_angle_deg = 90.0 - angle_from_vertical
    else:
        sidewall_angle_deg = 90.0

    # floor roughness: RMS of the floor row position around trench center
    if depth_row is not None:
        floor_positions = []
        for i in range(cx - 5, cx + 6):
            if 0 <= i < nx:
                col_void = np.where(material[j0:, i] == VOID)[0]
                if len(col_void) > 0:
                    floor_positions.append(col_void[-1])
        if len(floor_positions) >= 3:
            arr = np.array(floor_positions, dtype=float) * dy
            floor_roughness_rms_nm = float(np.std(arr))
        else:
            floor_roughness_rms_nm = 0.0
    else:
        floor_roughness_rms_nm = 0.0

    selectivity = (depth_nm / mask_consumed_nm) if mask_consumed_nm > 1e-6 else float("inf")

    return SimResult(
        material=material,
        fill=fill,
        dx_nm=dx,
        dy_nm=dy,
        x0_nm=x_coords[0],
        y0_nm=0.0,
        depth_nm=depth_nm,
        sidewall_angle_deg=sidewall_angle_deg,
        floor_roughness_rms_nm=floor_roughness_rms_nm,
        mask_remaining_nm=mask_remaining_nm,
        mask_consumed_nm=mask_consumed_nm,
        selectivity_emergent=selectivity,
        elapsed_steps=0,
    )
