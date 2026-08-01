"""Tests for the feature-scale physics simulator. These check QUALITATIVE
physical trends (the actual point of building real physics) rather than
exact numbers, since the underlying constants are explicitly uncalibrated.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from etch_optimizer.profile_sim.simulate import simulate
from etch_optimizer.schema import Context, RecipeParams


def _make_context():
    return Context(
        material="GaAs", mask_material="SiNx", mounting_method="chip_with_grease",
        sample_form="diced_chip", sample_size_mm=10.0, mask_thickness_nm=300.0,
    )


def _run(bias_power_w=70, pressure_mtorr=4, passivation_gas_flow_sccm=24, seed=1):
    ctx = _make_context()
    recipe = RecipeParams(
        icp_power_w=400, bias_power_w=bias_power_w, pressure_mtorr=pressure_mtorr,
        primary_gas="Cl2", primary_gas_flow_sccm=6, passivation_gas="BCl3",
        passivation_gas_flow_sccm=passivation_gas_flow_sccm, o2_flow_sccm=0,
        temperature_c=25, time_s=90,
    )
    return simulate(ctx, recipe, seed=seed)


def test_higher_bias_power_increases_verticality():
    low = _run(bias_power_w=30)
    high = _run(bias_power_w=150)
    assert high.sidewall_angle_deg > low.sidewall_angle_deg, (
        f"expected higher bias power -> more vertical, got {low.sidewall_angle_deg:.1f} "
        f"(low bias) vs {high.sidewall_angle_deg:.1f} (high bias)"
    )


def test_higher_pressure_decreases_verticality():
    low_p = _run(pressure_mtorr=2)
    high_p = _run(pressure_mtorr=30)
    assert low_p.sidewall_angle_deg > high_p.sidewall_angle_deg, (
        f"expected higher pressure -> less vertical, got {low_p.sidewall_angle_deg:.1f} "
        f"(low pressure) vs {high_p.sidewall_angle_deg:.1f} (high pressure)"
    )


def test_more_passivation_gas_increases_verticality():
    low = _run(passivation_gas_flow_sccm=2)
    high = _run(passivation_gas_flow_sccm=28)
    assert high.sidewall_angle_deg > low.sidewall_angle_deg, (
        f"expected more passivation gas -> more vertical, got {low.sidewall_angle_deg:.1f} "
        f"(low passivation) vs {high.sidewall_angle_deg:.1f} (high passivation)"
    )


def test_selectivity_is_positive_and_plausible_order_of_magnitude():
    result = _run()
    assert result.selectivity_emergent > 1.0, "GaAs should etch faster than a hard mask"
    assert result.selectivity_emergent < 200.0, "sanity ceiling -- selectivity shouldn't be absurd"


def test_depth_scales_with_time():
    ctx = _make_context()
    recipe_short = RecipeParams(
        icp_power_w=400, bias_power_w=70, pressure_mtorr=4, primary_gas="Cl2",
        primary_gas_flow_sccm=6, passivation_gas="BCl3", passivation_gas_flow_sccm=24,
        o2_flow_sccm=0, temperature_c=25, time_s=45,
    )
    recipe_long = RecipeParams(**{**recipe_short.__dict__, "time_s": 150})
    short_result = simulate(ctx, recipe_short, seed=1)
    long_result = simulate(ctx, recipe_long, seed=1)
    assert long_result.depth_nm > short_result.depth_nm


def test_runtime_is_interactive():
    t0 = time.time()
    _run()
    elapsed = time.time() - t0
    assert elapsed < 15.0, f"simulation took {elapsed:.1f}s, too slow for interactive use"


if __name__ == "__main__":
    test_higher_bias_power_increases_verticality()
    test_higher_pressure_decreases_verticality()
    test_more_passivation_gas_increases_verticality()
    test_selectivity_is_positive_and_plausible_order_of_magnitude()
    test_depth_scales_with_time()
    test_runtime_is_interactive()
    print("All profile_sim physics trend tests passed.")
