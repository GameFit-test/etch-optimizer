#!/usr/bin/env python3
"""Register a recipe YOU chose (not one the optimizer proposed) as a real
run, so it becomes actual training data once you log its outcome. Use this
for your first run on a new material/mask combo when you want to start
from a literature-informed guess rather than the optimizer's random
initial exploration.

Example:
    python scripts/log_manual_run.py \\
        --material GaAs --mask SiNx --mask-thickness-nm 300 \\
        --mounting chip_with_grease --sample-form diced_chip --sample-size 10 \\
        --icp-power 400 --bias-power 70 --pressure 4 \\
        --primary-gas-flow 6 --passivation-gas-flow 24 --o2-flow 0 \\
        --temperature 25 --time 90 \\
        --source "literature starting point, see IIT Madras ICP-RIE GaAs paper"
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from etch_optimizer import database
from etch_optimizer.experiment import load_or_new_client, save_client
from etch_optimizer.optimizer import attach_manual_run
from etch_optimizer.recipe_export import export_recipe_file
from etch_optimizer.schema import Context, RecipeParams

DATA_DIR = ROOT / "data"
STATE_PATH = DATA_DIR / "ax_client_state.json"
DB_PATH = DATA_DIR / "etch_runs.db"
RECIPE_DIR = DATA_DIR / "recipes"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--material", required=True)
    p.add_argument("--mask", required=True, dest="mask_material")
    p.add_argument("--mask-thickness-nm", type=float, default=None)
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

    p.add_argument("--operator", default="")
    p.add_argument("--tool", default="", dest="tool_id")
    p.add_argument("--source", default="", help="where this recipe came from, e.g. a paper citation")
    args = p.parse_args()

    database.init_db(DB_PATH)
    client = load_or_new_client(STATE_PATH)

    from etch_optimizer.config import load_materials_config
    cfg = load_materials_config()
    mat = cfg["materials"][args.material]

    context = Context(
        material=args.material,
        mask_material=args.mask_material,
        mask_thickness_nm=args.mask_thickness_nm,
        mounting_method=args.mounting_method,
        sample_form=args.sample_form,
        sample_size_mm=args.sample_size_mm,
        notes=args.source,
    )
    recipe = RecipeParams(
        icp_power_w=args.icp_power_w,
        bias_power_w=args.bias_power_w,
        pressure_mtorr=args.pressure_mtorr,
        primary_gas=mat["primary_gas"],
        primary_gas_flow_sccm=args.primary_gas_flow_sccm,
        passivation_gas=mat["passivation_gas"],
        passivation_gas_flow_sccm=args.passivation_gas_flow_sccm,
        o2_flow_sccm=args.o2_flow_sccm,
        temperature_c=args.temperature_c,
        time_s=args.time_s,
    )

    run = attach_manual_run(client, context, recipe, operator=args.operator, tool_id=args.tool_id)
    database.insert_run(DB_PATH, run)
    save_client(client, STATE_PATH)

    recipe_path = export_recipe_file(run.run_id, run.context, run.recipe, RECIPE_DIR)

    print(f"\nRegistered manual run: {run.run_id}  (Ax trial {run.trial_index})")
    print(f"Recipe file: {recipe_path}")
    print(f"\nAfter running this on the tool and measuring the result, log it with:")
    print(f"  python scripts/log_result.py --run-id {run.run_id} "
          f"--etch-rate <nm/min> --selectivity <ratio> --sidewall-angle <deg> "
          f"--roughness <nm> --uniformity <pct>")


if __name__ == "__main__":
    main()
