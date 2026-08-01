#!/usr/bin/env python3
"""Log a measured outcome for a previously-proposed run_id, feeding it back
into the Ax model so future suggestions improve.

Example:
    python scripts/log_result.py --run-id a1b2c3d4e5f6 \\
        --etch-rate 145 --selectivity 3.2 --sidewall-angle 88.5 \\
        --roughness 6.1 --uniformity 5.0
"""

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from etch_optimizer import database
from etch_optimizer.experiment import load_or_new_client, save_client
from etch_optimizer.optimizer import complete_run
from etch_optimizer.schema import Measurement

DATA_DIR = ROOT / "data"
STATE_PATH = DATA_DIR / "ax_client_state.json"
DB_PATH = DATA_DIR / "etch_runs.db"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", required=True)
    p.add_argument("--etch-rate", type=float, default=None, dest="etch_rate_nm_min")
    p.add_argument("--selectivity", type=float, default=None)
    p.add_argument("--sidewall-angle", type=float, default=None, dest="sidewall_angle_deg")
    p.add_argument("--roughness", type=float, default=None, dest="roughness_rms_nm",
                   help="Etched FLOOR roughness (typical AFM reading)")
    p.add_argument("--sidewall-roughness", type=float, default=None, dest="sidewall_roughness_rms_nm",
                   help="Optional: sidewall striations, if measured separately (e.g. tilted SEM)")
    p.add_argument("--uniformity", type=float, default=None, dest="uniformity_pct_range")
    p.add_argument("--notes", default="")
    args = p.parse_args()

    row = database.get_run(DB_PATH, args.run_id)
    if row is None:
        print(f"No run found with run_id={args.run_id}")
        sys.exit(1)
    if row["trial_index"] is None:
        print(f"Run {args.run_id} has no Ax trial_index -- was it created outside suggest_next.py?")
        sys.exit(1)

    client = load_or_new_client(STATE_PATH)

    measurement = Measurement(
        etch_rate_nm_min=args.etch_rate_nm_min,
        selectivity=args.selectivity,
        sidewall_angle_deg=args.sidewall_angle_deg,
        roughness_rms_nm=args.roughness_rms_nm,
        sidewall_roughness_rms_nm=args.sidewall_roughness_rms_nm,
        uniformity_pct_range=args.uniformity_pct_range,
        notes=args.notes,
    )

    fake_run = SimpleNamespace(trial_index=row["trial_index"])
    complete_run(client, fake_run, measurement)
    save_client(client, STATE_PATH)

    database.update_measurement(DB_PATH, args.run_id, measurement.__dict__)

    print(f"Logged measurement for run {args.run_id} (trial {row['trial_index']}).")
    print(json.dumps(measurement.__dict__, indent=2))

    if args.etch_rate_nm_min is not None and args.selectivity:
        mask_rate = args.etch_rate_nm_min / args.selectivity
        print(f"\nDerived mask etch rate: {mask_rate:.1f} nm/min "
              f"(= etch rate / selectivity)")


if __name__ == "__main__":
    main()
