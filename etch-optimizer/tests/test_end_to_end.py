"""End-to-end smoke test: build client -> suggest -> denormalize -> log ->
complete -> pareto front, across two different materials in the same
experiment (proving the shared multi-material model works)."""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from etch_optimizer import database
from etch_optimizer.experiment import new_client
from etch_optimizer.optimizer import complete_run, suggest_next
from etch_optimizer.schema import Context, Measurement


def fake_measure(run) -> Measurement:
    """Stand-in for a real SEM/profilometer/AFM measurement, so the test
    doesn't need a physical tool. Loosely correlates outputs with recipe
    knobs just so the Pareto front isn't degenerate."""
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
    )


def test_end_to_end(tmp_path):
    db_path = tmp_path / "runs.db"
    database.init_db(db_path)

    client = new_client(experiment_name="test_experiment")

    contexts = [
        Context(
            material="GaAs",
            mask_material="Ni",
            mounting_method="chip_with_grease",
            sample_form="diced_chip",
            sample_size_mm=10.0,
        ),
        Context(
            material="Si",
            mask_material="SiO2_hardmask",
            mounting_method="full_wafer_esc",
            sample_form="full_wafer",
            sample_size_mm=150.0,
        ),
    ]

    for i in range(12):
        ctx = contexts[i % 2]
        run = suggest_next(client, ctx, operator="test", tool_id="ICP-1")
        database.insert_run(db_path, run)

        measurement = fake_measure(run)
        complete_run(client, run, measurement)
        database.update_measurement(db_path, run.run_id, measurement.__dict__)

    df = database.fetch_all_runs_df(db_path)
    assert len(df) == 12
    assert set(df["ctx_material"].unique()) == {"GaAs", "Si"}
    assert df["status"].eq("measured").all()

    from etch_optimizer.analysis import pareto_front
    pf = pareto_front(df)
    assert len(pf) >= 1
    assert len(pf) <= len(df)

    print(f"\n{len(df)} runs logged, {len(pf)} on the Pareto front")
    print(df[["ctx_material", "meas_etch_rate_nm_min", "meas_selectivity"]])

    from etch_optimizer.profile_diagram import draw_profile
    out_png = tmp_path / "profile_test.png"
    draw_profile(run.context, run.recipe, run.measurement, str(out_png), run_id=run.run_id)
    assert out_png.exists() and out_png.stat().st_size > 0


if __name__ == "__main__":
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        test_end_to_end(Path(d))
    print("\nOK: end-to-end smoke test passed.")
