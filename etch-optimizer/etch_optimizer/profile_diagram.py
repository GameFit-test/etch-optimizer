"""Schematic etch cross-section diagram from a run's context + recipe +
measurement. This is NOT a simulation and NOT a substitute for an actual
SEM image -- it's a quick, to-scale-ish visual sanity check of what your
*measured numbers* imply about the profile: mask remaining, etch depth,
sidewall angle, and a roughness-jittered etched surface.

Useful for eyeballing a batch of runs at a glance before digging into
real SEM/AFM data.
"""

from __future__ import annotations

import numpy as np

from etch_optimizer.schema import Context, Measurement, RecipeParams


def draw_profile(
    context: Context,
    recipe: RecipeParams,
    measurement: Measurement,
    out_path: str,
    run_id: str = "",
):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    etch_rate = measurement.etch_rate_nm_min or 50.0          # nm/min
    depth_nm = etch_rate * (recipe.time_s / 60.0)
    angle_deg = measurement.sidewall_angle_deg if measurement.sidewall_angle_deg is not None else 90.0
    roughness_nm = measurement.roughness_rms_nm or 0.0
    sidewall_roughness_nm = measurement.sidewall_roughness_rms_nm  # None if not measured separately
    selectivity = measurement.selectivity or 3.0

    mask_thickness_nm = context.mask_thickness_nm or 300.0
    mask_consumed_nm = depth_nm / max(selectivity, 0.1)
    mask_remaining_nm = max(mask_thickness_nm - mask_consumed_nm, 0.0)
    mask_fully_consumed = mask_consumed_nm >= mask_thickness_nm
    mask_etch_rate = etch_rate / max(selectivity, 0.1)

    # geometry, drawn in nm, feature half-width arbitrary for a clean schematic
    half_width_top = 800.0
    lean = depth_nm / np.tan(np.radians(max(min(angle_deg, 179), 1)))
    half_width_bottom = max(half_width_top - lean, 20.0)

    fig, ax = plt.subplots(figsize=(6, 5))

    bottom_y = -depth_nm - 400

    # Roughened trench floor
    n = 60
    floor_x = np.linspace(-half_width_bottom, half_width_bottom, n)
    rng = np.random.default_rng(abs(hash(run_id)) % (2**32) if run_id else 0)
    floor_y = -depth_nm + rng.normal(0, max(roughness_nm, 0.01), n)

    # Sidewalls: jittered with sidewall_roughness_rms_nm if you measured it
    # separately (e.g. from a tilted SEM), otherwise drawn as a clean
    # straight line at the measured angle -- a straight sidewall line does
    # NOT mean the real sidewall is smooth, just that striations weren't
    # measured for this run.
    n_wall = 20
    if sidewall_roughness_nm:
        left_y = np.linspace(0, -depth_nm, n_wall)
        left_lean = np.linspace(0, lean, n_wall)
        left_x = -half_width_top + left_lean + rng.normal(0, sidewall_roughness_nm, n_wall)
        right_y = np.linspace(-depth_nm, 0, n_wall)
        right_lean = np.linspace(lean, 0, n_wall)
        right_x = half_width_top - right_lean + rng.normal(0, sidewall_roughness_nm, n_wall)
        left_x[0], left_x[-1] = -half_width_top, -half_width_bottom
        right_x[0], right_x[-1] = half_width_bottom, half_width_top
    else:
        left_x, left_y = [-half_width_top, -half_width_bottom], [0, -depth_nm]
        right_x, right_y = [half_width_bottom, half_width_top], [-depth_nm, 0]

    # One filled polygon = the ENTIRE solid substrate body (unetched side
    # mesas + bulk below), so both sides of the trench read as the same
    # material. The trench itself (etched-away region, between the
    # sidewalls, above the floor) is left unfilled -- that's real void,
    # not "missing" material.
    poly_x = [-1400, -1400] + list(left_x) + list(floor_x) + list(right_x) + [1400, 1400]
    poly_y = [bottom_y, 0] + list(left_y) + list(floor_y) + list(right_y) + [0, bottom_y]
    ax.fill(poly_x, poly_y, facecolor="#b0b0b0", edgecolor="black", linewidth=1.5, zorder=1)

    # remaining mask, two blocks sitting on top of the mesas either side of the trench
    if mask_remaining_nm > 0:
        ax.add_patch(plt.Rectangle((-1400, 0), 1400 - half_width_top, mask_remaining_nm,
                                    facecolor="#8ab6d6", edgecolor="black", linewidth=1, zorder=2))
        ax.add_patch(plt.Rectangle((half_width_top, 0), 1400 - half_width_top, mask_remaining_nm,
                                    facecolor="#8ab6d6", edgecolor="black", linewidth=1, zorder=2))
    elif mask_fully_consumed:
        ax.text(0, 60, f"mask fully consumed before etch end\n"
                        f"({mask_consumed_nm:.0f} nm needed vs {mask_thickness_nm:.0f} nm available)",
                ha="center", va="bottom", fontsize=8, color="#a33", style="italic")

    ax.set_xlim(-1500, 1500)
    ax.set_ylim(-depth_nm - 500, max(mask_thickness_nm, 100) + 150)
    ax.set_aspect("equal")
    ax.axis("off")

    # material labels
    ax.text(-1150, bottom_y + 180, context.material, fontsize=9, color="#333",
             ha="left", va="center", style="italic")
    if mask_remaining_nm > 0:
        ax.text(-1150, mask_remaining_nm / 2, context.mask_material, fontsize=8,
                 color="#1a3a5c", ha="left", va="center")

    title = f"{context.material} etch profile"
    if run_id:
        title += f"  ({run_id})"
    ax.set_title(title, fontsize=11)

    caption = (
        f"depth: {depth_nm:.0f} nm   angle: {angle_deg:.1f}\N{DEGREE SIGN}   "
        f"floor roughness: {roughness_nm:.1f} nm RMS   selectivity: {selectivity:.1f}\n"
        f"mask: {context.mask_material} ({mask_thickness_nm:.0f} nm, "
        f"etching at {mask_etch_rate:.1f} nm/min)  |  "
        f"mounting: {context.mounting_method}  |  "
        f"{context.sample_form}, {context.sample_size_mm:.0f} mm"
    )
    ax.text(0, -depth_nm - 470, caption, ha="center", va="top", fontsize=8, color="#333")

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path
