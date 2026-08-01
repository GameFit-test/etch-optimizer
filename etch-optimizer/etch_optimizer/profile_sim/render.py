"""Render a SimResult grid as a cross-section image -- shows the actual
simulated material distribution (including any emergent undercut,
faceting, or roughness), not a schematic reconstruction."""

from __future__ import annotations


def render(result, context, recipe, out_path: str, run_label: str = ""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from etch_optimizer.profile_sim.simulate import VOID, SUBSTRATE, MASK

    ny, nx = result.material.shape
    extent = [result.x0_nm, result.x0_nm + nx * result.dx_nm, ny * result.dy_nm, 0]

    cmap_colors = {VOID: (1, 1, 1), SUBSTRATE: (0.69, 0.69, 0.69), MASK: (0.54, 0.71, 0.84)}
    img = np.zeros((ny, nx, 3))
    for val, color in cmap_colors.items():
        mask_sel = result.material == val
        for c in range(3):
            img[:, :, c][mask_sel] = color[c]

    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    ax.imshow(img, extent=extent, aspect="equal", interpolation="nearest")
    ax.set_xlabel("x (nm)", fontsize=9)
    ax.set_ylabel("depth (nm)", fontsize=9)

    title = f"{context.material} feature-scale simulation"
    if run_label:
        title += f"  ({run_label})"
    ax.set_title(title, fontsize=11)

    caption = (
        f"depth: {result.depth_nm:.0f} nm   angle: {result.sidewall_angle_deg:.1f}\N{DEGREE SIGN}   "
        f"floor roughness: {result.floor_roughness_rms_nm:.1f} nm RMS   "
        f"emergent selectivity: {result.selectivity_emergent:.1f}\n"
        f"mask: {context.mask_material} ({context.mask_thickness_nm or 300:.0f} nm, "
        f"{result.mask_consumed_nm:.0f} nm consumed)   |   "
        f"ICP {recipe.icp_power_w:.0f}W  bias {recipe.bias_power_w:.0f}W  "
        f"{recipe.pressure_mtorr:.1f}mTorr  {recipe.time_s:.0f}s\n"
        f"SIMULATED (simplified physics, not calibrated to a real chamber) -- see README caveats"
    )
    ax.text(0.5, -0.14, caption, transform=ax.transAxes, ha="center", va="top",
            fontsize=7.5, color="#333")

    fig.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out_path
