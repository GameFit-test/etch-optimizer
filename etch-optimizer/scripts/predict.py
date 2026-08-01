#!/usr/bin/env python3
"""'What if I used this recipe?' -- ask the CURRENTLY TRAINED model to
predict outcomes for a specific set of knob values, without running a
real experiment or consuming an Ax trial.

This is NOT a physics simulation. It reflects only what the model has
learned from your logged runs so far:
  - With 0-5 logged runs: predictions are close to a flat prior, wide
    uncertainty, not very meaningful yet.
  - With ~15+ logged runs, especially ones that bracket the knob values
    you're asking about: predictions start reflecting real learned
    trends and become genuinely useful for "should I try this?" checks.

Example:
    python scripts/predict.py --material GaAs --mask Ni --mounting chip_with_grease \\
        --sample-form diced_chip --sample-size 10 \\
        --icp-power 900 --bias-power 100 --pressure 15 \\
        --primary-gas-flow 20 --passivation-gas-flow 5 --o2-flow 2 \\
        --temperature 30 --time 120
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from etch_optimizer.experiment import load_or_new_client
from etch_optimizer.recipe_export import normalize
from etch_optimizer.schema import Context, RecipeParams

DATA_DIR = ROOT / "data"
STATE_PATH = DATA_DIR / "ax_client_state.json"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--material", required=True)
    p.add_argument("--mask", required=True, dest="mask_material")
    p.add_argument("--mounting", required=True, dest="mounting_method")
    p.add_argument("--sample-form", required=True, choices=["full_wafer", "diced_chip"])
    p.add_argument("--sample-size", required=True, type=float, dest="sample_size_mm")

    p.add_argument("--icp-power", required=True, type=float, dest="icp_power_w")
    p.add_argument("--bias-power", required=True, type=float, dest="bias_power_w")
    p.add_argument("--pressure", required=True, type=float, dest="pressure_mtorr")
    p.add_argument("--primary-gas-flow", required=True, type=float, dest="primary_gas_flow_sccm")
    p.add_argument("--passivation-gas-flow", required=True, type=float, dest="passivation_gas_flow_sccm")
    p.add_argument("--o2-flow", required=True, type=float, dest="o2_flow_sccm")
    p.add_argument("--temperature", required=True, type=float, dest="temperature_c")
    p.add_argument("--time", required=True, type=float, dest="time_s")
    args = p.parse_args()

    if not STATE_PATH.exists():
        print("No trained model found yet -- run suggest_next.py / log_result.py a few times first.")
        sys.exit(1)

    client = load_or_new_client(STATE_PATH)

    n_completed = sum(1 for t in client.experiment.trials.values() if t.status.is_completed)
    if n_completed < 3:
        print(f"Warning: only {n_completed} completed run(s) logged so far. "
              f"Predictions will be close to a flat prior and not very informative yet.\n")

    context = Context(
        material=args.material,
        mask_material=args.mask_material,
        mounting_method=args.mounting_method,
        sample_form=args.sample_form,
        sample_size_mm=args.sample_size_mm,
    )
    recipe = RecipeParams(
        icp_power_w=args.icp_power_w,
        bias_power_w=args.bias_power_w,
        pressure_mtorr=args.pressure_mtorr,
        primary_gas="",  # filled in by the material's chemistry, not needed for prediction
        primary_gas_flow_sccm=args.primary_gas_flow_sccm,
        passivation_gas="",
        passivation_gas_flow_sccm=args.passivation_gas_flow_sccm,
        o2_flow_sccm=args.o2_flow_sccm,
        temperature_c=args.temperature_c,
        time_s=args.time_s,
    )
    norm = normalize(args.material, recipe)

    parameterization = {
        "material": context.material,
        "mask_material": context.mask_material,
        "mounting_method": context.mounting_method,
        "sample_form": context.sample_form,
        "sample_size_mm": context.sample_size_mm,
        "icp_power_frac": norm.icp_power_frac,
        "bias_power_frac": norm.bias_power_frac,
        "pressure_frac": norm.pressure_frac,
        "primary_gas_frac": norm.primary_gas_frac,
        "passivation_gas_frac": norm.passivation_gas_frac,
        "o2_frac": norm.o2_frac,
        "temperature_frac": norm.temperature_frac,
        "time_s": norm.time_s,
    }

    client.fit_model()
    try:
        predictions = client.get_model_predictions_for_parameterizations(
            parameterizations=[parameterization]
        )[0]
    except NotImplementedError:
        print(f"Not enough data yet for real predictions -- the optimizer is still in its "
              f"random initial-exploration phase ({n_completed} run(s) logged). Log a few more "
              f"results with log_result.py and try again.")
        sys.exit(1)

    print(f"\nModel prediction ({n_completed} logged runs used to train it):\n")
    for metric, (mean, sem) in predictions.items():
        print(f"  {metric:28s} {mean:8.2f}  (+/- {sem:.2f})")

    print(f"\nDerived: predicted mask ({context.mask_material}) etch rate = "
          f"predicted etch rate / predicted selectivity")


if __name__ == "__main__":
    main()
