#!/usr/bin/env python3
"""Plot the Pareto front between two measured objectives across all logged
runs (all materials, colored by material by default).

Example:
    python scripts/plot_pareto.py --x etch_rate_nm_min --y selectivity
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from etch_optimizer import database
from etch_optimizer.analysis import plot_pareto_2d

DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "etch_runs.db"
PLOT_DIR = DATA_DIR / "plots"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--x", required=True, help="e.g. etch_rate_nm_min")
    p.add_argument("--y", required=True, help="e.g. selectivity")
    p.add_argument("--color-by", default="ctx_material")
    p.add_argument("--out", default=None)
    args = p.parse_args()

    df = database.fetch_all_runs_df(DB_PATH)
    if df.empty:
        print("No runs logged yet.")
        sys.exit(1)

    PLOT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = args.out or str(PLOT_DIR / f"pareto_{args.x}_vs_{args.y}.png")
    plot_pareto_2d(df, args.x, args.y, out_path, color_by=args.color_by)
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
