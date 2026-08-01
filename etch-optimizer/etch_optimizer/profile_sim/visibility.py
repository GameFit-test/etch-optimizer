"""Ballistic visibility (shadowing) calculation: for a surface point inside
a trench, what fraction of incoming ion/neutral flux actually reaches it,
given it may be shadowed by the mask or by the trench walls themselves.

This is the mechanism that produces real emergent behavior -- undercut,
RIE lag (reduced etch rate deep in high-aspect-ratio features), and
faceting -- from geometry, not from a hand-tuned "aspect ratio penalty."
"""

from __future__ import annotations

import math
import random


def _ray_unobstructed(material, nx, ny, i0: int, j0: int, angle_rad: float, max_steps: int) -> bool:
    """March a ray from (i0, j0) in direction (sin(angle), -cos(angle))
    (angle measured from vertical, "up" = decreasing j) until it exits the
    domain (unobstructed) or hits solid material (obstructed)."""
    dx, dy = math.sin(angle_rad), -math.cos(angle_rad)
    x, y = float(i0), float(j0)
    for _ in range(max_steps):
        x += dx
        y += dy
        i, j = int(round(x)), int(round(y))
        if j < 0:
            return True  # escaped out the top -> open sky
        if i < 0 or i >= nx:
            return True  # escaped out the side -> treat as open (wide-field approx)
        if j >= ny:
            return True  # shouldn't normally happen, treat as open
        if material[j, i] != 0:  # 0 == void
            return False
    return True


def ion_visibility(
    material, nx: int, ny: int, i0: int, j0: int,
    sigma_deg: float, n_rays: int, rng: random.Random,
) -> tuple[float, float]:
    """Sample rays from a Gaussian angular distribution around vertical.
    Returns (visibility_fraction, mean_unobstructed_angle_rad)."""
    max_steps = ny + nx
    unobstructed_angles = []
    for _ in range(n_rays):
        angle_deg = rng.gauss(0, sigma_deg)
        angle_rad = math.radians(max(min(angle_deg, 89), -89))
        if _ray_unobstructed(material, nx, ny, i0, j0, angle_rad, max_steps):
            unobstructed_angles.append(abs(angle_rad))
    if not unobstructed_angles:
        return 0.0, 0.0
    return len(unobstructed_angles) / n_rays, sum(unobstructed_angles) / len(unobstructed_angles)


def neutral_visibility(
    material, nx: int, ny: int, i0: int, j0: int,
    n_rays: int, rng: random.Random,
) -> float:
    """Sample rays from a cosine-weighted (Lambertian) hemispherical
    distribution -- the standard view-factor approximation for isotropic
    (thermal/neutral) flux arriving from all upward directions."""
    max_steps = ny + nx
    hits = 0
    for _ in range(n_rays):
        # cosine-weighted sampling over [-90, 90] deg from vertical
        u = rng.random()
        angle_rad = math.asin(2 * u - 1)  # gives cosine-weighted distribution
        if _ray_unobstructed(material, nx, ny, i0, j0, angle_rad, max_steps):
            hits += 1
    return hits / n_rays
