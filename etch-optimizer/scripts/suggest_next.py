#!/usr/bin/env python3
"""Propose the next ICP-RIE recipe for a given (fixed) sample context.

Example:
    python scripts/suggest_next.py \\
        --material GaAs --mask Ni --mounting chip_with_grease \\
        --sample-form diced_chip --sample-size 10 \\
        --operator jdoe --tool ICP-1
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from etch_optimizer import database
from etch_optimizer.experiment import load_or_new_client, save_client
from etch_optimizer.optimizer import suggest_next
from etch_optimizer.recipe_export import export_recipe_file
from etch_optimizer.schema import Context

DATA_DIR = ROOT / "data"
STATE_PATH = DATA_DIR / "ax_client_state.json"
DB_PATH = DATA_DIR / "etch_runs.db"
RECIPE_DIR = DATA_DIR / "recipes"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--material", required=True, help="e.g. GaAs, Si, SiO2, SiNx, InP, GaN, AlGaAs")
    p.add_argument("--mask", required=True, dest="mask_material")
    p.add_argument("--mounting", required=True, dest="mounting_method",
                   help="e.g. chip_no_grease, chip_with_grease, chip_wax_carrier, full_wafer_esc")
    p.add_argument("--sample-form", required=True, choices=["full_wafer", "diced_chip"])
    p.add_argument("--sample-size", required=True, type=float, dest="sample_size_mm",
                   help="mm: wafer diameter, or chip characteristic dimension")
    p.add_argument("--mask-thickness-nm", type=float, default=None)
    p.add_argument("--film-thickness-nm", type=float, default=None)
    p.add_argument("--operator", default="")
    p.add_argument("--tool", default="", dest="tool_id")
    p.add_argument("--notes", default="")
    args = p.parse_args()

    database.init_db(DB_PATH)
    client = load_or_new_client(STATE_PATH)

    context = Context(
        material=args.material,
        mask_material=args.mask_material,
        mounting_method=args.mounting_method,
        sample_form=args.sample_form,
        sample_size_mm=args.sample_size_mm,
        mask_thickness_nm=args.mask_thickness_nm,
        film_thickness_nm=args.film_thickness_nm,
        notes=args.notes,
    )

    run = suggest_next(client, context, operator=args.operator, tool_id=args.tool_id)
    database.insert_run(DB_PATH, run)
    save_client(client, STATE_PATH)

    recipe_path = export_recipe_file(run.run_id, run.context, run.recipe, RECIPE_DIR)

    print(f"\nRun ID: {run.run_id}  (Ax trial {run.trial_index})")
    print(f"Recipe file: {recipe_path}")
    print("\nProposed recipe:")
    for k, v in run.recipe.__dict__.items():
        print(f"  {k}: {v}")
    print(f"\nAfter running this on the tool and measuring the result, log it with:")
    print(f"  python scripts/log_result.py --run-id {run.run_id} "
          f"--etch-rate <nm/min> --selectivity <ratio> --sidewall-angle <deg> "
          f"--roughness <nm> --uniformity <pct>")


if __name__ == "__main__":
    main()
