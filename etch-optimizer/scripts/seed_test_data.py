#!/usr/bin/env python3
"""TESTING ONLY -- seeds several placeholder runs with made-up measurements
so you can try out predict.py / plot_pareto.py / plot_profile.py right
away, without waiting on real tool time.

These numbers are FAKE. They exist only to exercise the software. Delete
data/etch_runs.db and data/ax_client_state.json before starting real data
collection, so none of this synthetic data contaminates your real model.

Usage:
    python scripts/seed_test_data.py --n 10
"""

import argparse
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from etch_optimizer import database
from etch_optimizer.experiment import load_or_new_client, save_client
from etch_optimizer.optimizer import complete_run, suggest_next
from etch_optimizer.schema import Context, Measurement

DATA_DIR = ROOT / "data"
STATE_PATH = DATA_DIR / "ax_client_state.json"
DB_PATH = DATA_DIR / "etch_runs.db"


def fake_measure(run) -> Measurement:
    """Loosely correlates fake outputs with recipe knobs so the data isn't
    pure noise -- good enough to exercise predictions and Pareto plotting."""
    r = run.recipe
    rate = 20 + 0.15 * r.icp_power_w + 0.5 * r.primary_gas_flow_sccm - 0.05 * r.pressure_mtorr
    rate += random.uniform(-5, 5)
    selectivity = 1.0 + 3.0 * (r.passivation_gas_flow_sccm / (r.primary_gas_flow_sccm + 1))
    selectivity += random.uniform(-0.3, 0.3)
    angle = 90 - 0.02 * r.pressure_mtorr + random.uniform(-3, 3)
    roughness = 5 + 0.02 * r.bias_power_w + random.uniform(-2, 2)
    uniformity = 5 + 0.01 * abs(r.icp_power_w - 700) + random.uniform(-1, 1)

    return Measurement(
        etch_rate_nm_min=max(rate, 0.1),
        selectivity=max(selectivity, 0.1),
        sidewall_angle_deg=angle,
        roughness_rms_nm=max(roughness, 0.1),
        uniformity_pct_range=max(uniformity, 0.1),
        notes="SEED TEST DATA -- not real",
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=10, help="how many fake runs to generate")
    p.add_argument("--material", default="GaAs")
    p.add_argument("--mask", default="Ni", dest="mask_material")
    p.add_argument("--mask-thickness-nm", type=float, default=800.0)
    p.add_argument("--mounting", default="chip_with_grease", dest="mounting_method")
    p.add_argument("--sample-form", default="diced_chip")
    p.add_argument("--sample-size", type=float, default=10.0, dest="sample_size_mm")
    args = p.parse_args()

    database.init_db(DB_PATH)
    client = load_or_new_client(STATE_PATH)

    context = Context(
        material=args.material,
        mask_material=args.mask_material,
        mask_thickness_nm=args.mask_thickness_nm,
        mounting_method=args.mounting_method,
        sample_form=args.sample_form,
        sample_size_mm=args.sample_size_mm,
    )

    for i in range(args.n):
        run = suggest_next(client, context, operator="seed_test_data.py", tool_id="SIMULATED")
        database.insert_run(DB_PATH, run)

        measurement = fake_measure(run)
        complete_run(client, run, measurement)
        database.update_measurement(DB_PATH, run.run_id, measurement.__dict__)

        print(f"[{i+1}/{args.n}] run {run.run_id}: "
              f"etch_rate={measurement.etch_rate_nm_min:.0f}  "
              f"selectivity={measurement.selectivity:.2f}")

    save_client(client, STATE_PATH)
    print(f"\nSeeded {args.n} fake runs. Try:\n"
          f"  python scripts/predict.py --material {args.material} --mask {args.mask_material} "
          f"--mounting {args.mounting_method} --sample-form {args.sample_form} "
          f"--sample-size {args.sample_size_mm} --icp-power 900 --bias-power 100 --pressure 15 "
          f"--primary-gas-flow 20 --passivation-gas-flow 5 --o2-flow 2 --temperature 30 --time 120")


if __name__ == "__main__":
    main()
