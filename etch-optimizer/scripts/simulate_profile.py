#!/usr/bin/env python3
"""Physics-based feature-scale profile simulation: given a recipe and
context, simulates the actual 2D cross-section evolution (ion-angle
sputtering, ballistic shadowing, ion-enhanced/chemical etching, sidewall
passivation) and reports the emergent depth, sidewall angle, roughness,
and selectivity.

IMPORTANT: this is a SIMPLIFIED, uncalibrated physics model (see
configs/plasma_physics.yaml). It's independent from the Bayesian
optimizer (predict.py) -- this does not read or write your logged
real-run data, so simulated results never contaminate your real model.
Treat it as a physically-motivated screening/exploration tool, not a
validated prediction for your chamber.

Example:
    python scripts/simulate_profile.py --material GaAs --mask SiNx --mask-thickness-nm 300 \\
        --mounting chip_with_grease --sample-form diced_chip --sample-size 10 \\
        --icp-power 400 --bias-power 70 --pressure 4 \\
        --primary-gas-flow 6 --passivation-gas-flow 24 --o2-flow 0 \\
        --temperature 25 --time 90
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from etch_optimizer.profile_sim.simulate import simulate
from etch_optimizer.profile_sim.render import render
from etch_optimizer.schema import Context, RecipeParams

DATA_DIR = ROOT / "data"
SIM_DIR = DATA_DIR / "simulations"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--material", required=True)
    p.add_argument("--mask", required=True, dest="mask_material")
    p.add_argument("--mask-thickness-nm", type=float, default=300.0)
    p.add_argument("--mounting", required=True, dest="mounting_method")
    p.add_argument("--sample-form", required=True, choices=["full_wafer", "diced_chip"])
    p.add_argument("--sample-size", required=True, type=float, dest="sample_size_mm")

    p.add_argument("--icp-power", required=True, type=float, dest="icp_power_w")
    p.add_argument("--bias-power", required=True, type=float, dest="bias_power_w")
    p.add_argument("--pressure", required=True, type=float, dest="pressure_mtorr")
    p.add_argument("--primary-gas-flow", required=True, type=float, dest="primary_gas_flow_sccm")
    p.add_argument("--passivation-gas-flow", required=True, type=float, dest="passivation_gas_flow_sccm")
    p.add_argument("--o2-flow", type=float, default=0.0, dest="o2_flow_sccm")
    p.add_argument("--temperature", required=True, type=float, dest="temperature_c")
    p.add_argument("--time", required=True, type=float, dest="time_s")

    p.add_argument("--feature-width-nm", type=float, default=None,
                   help="trench opening width (default: from configs/plasma_physics.yaml)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default=None)
    args = p.parse_args()

    context = Context(
        material=args.material,
        mask_material=args.mask_material,
        mask_thickness_nm=args.mask_thickness_nm,
        mounting_method=args.mounting_method,
        sample_form=args.sample_form,
        sample_size_mm=args.sample_size_mm,
    )
    recipe = RecipeParams(
        icp_power_w=args.icp_power_w,
        bias_power_w=args.bias_power_w,
        pressure_mtorr=args.pressure_mtorr,
        primary_gas="",
        primary_gas_flow_sccm=args.primary_gas_flow_sccm,
        passivation_gas="",
        passivation_gas_flow_sccm=args.passivation_gas_flow_sccm,
        o2_flow_sccm=args.o2_flow_sccm,
        temperature_c=args.temperature_c,
        time_s=args.time_s,
    )

    print("Running physics-based feature-scale simulation...")
    result = simulate(context, recipe, seed=args.seed, feature_width_nm=args.feature_width_nm)

    print(f"\nSimulated result (NOT a measurement -- simplified/uncalibrated physics model):")
    print(f"  depth:                {result.depth_nm:.0f} nm")
    print(f"  sidewall angle:       {result.sidewall_angle_deg:.1f} deg")
    print(f"  floor roughness:      {result.floor_roughness_rms_nm:.1f} nm RMS")
    print(f"  mask consumed:        {result.mask_consumed_nm:.0f} nm "
          f"(of {args.mask_thickness_nm:.0f} nm available)")
    print(f"  emergent selectivity: {result.selectivity_emergent:.1f}")

    SIM_DIR.mkdir(parents=True, exist_ok=True)
    out_path = args.out or str(SIM_DIR / f"sim_{args.material}_{int(args.icp_power_w)}W_{int(args.time_s)}s.png")
    render(result, context, recipe, out_path)
    print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()
