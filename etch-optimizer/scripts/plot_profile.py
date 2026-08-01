#!/usr/bin/env python3
"""Draw a schematic etch cross-section for a logged (and measured) run_id.

Not a simulation or an SEM image -- a to-scale-ish schematic built from
your measured numbers (depth from etch rate x time, sidewall angle,
roughness, mask consumption from selectivity). Good for a quick visual
sanity check across a batch of runs.

Example:
    python scripts/plot_profile.py --run-id a1b2c3d4e5f6
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from etch_optimizer import database
from etch_optimizer.profile_diagram import draw_profile
from etch_optimizer.schema import Context, Measurement, RecipeParams

DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "etch_runs.db"
PROFILE_DIR = DATA_DIR / "profiles"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", required=True)
    p.add_argument("--out", default=None)
    args = p.parse_args()

    row = database.get_run(DB_PATH, args.run_id)
    if row is None:
        print(f"No run found with run_id={args.run_id}")
        sys.exit(1)
    if not row["measurement_json"]:
        print(f"Run {args.run_id} has no measurement logged yet -- run log_result.py first.")
        sys.exit(1)

    context = Context(**json.loads(row["context_json"]))
    recipe = RecipeParams(**json.loads(row["recipe_json"]))
    measurement = Measurement(**json.loads(row["measurement_json"]))

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    out_path = args.out or str(PROFILE_DIR / f"profile_{args.run_id}.png")
    draw_profile(context, recipe, measurement, out_path, run_id=args.run_id)
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
