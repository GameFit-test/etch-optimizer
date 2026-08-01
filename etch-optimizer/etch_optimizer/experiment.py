"""Builds the Ax multi-objective experiment: a single search space that
spans every material system by searching normalized [0,1] process dials
plus categorical context, so one shared surrogate model learns across
GaAs / Si / SiO2 / SiNx / III-V epilayers simultaneously.
"""

from __future__ import annotations

from pathlib import Path

from ax.service.ax_client import AxClient
from ax.service.utils.instantiation import ObjectiveProperties

from etch_optimizer.config import load_materials_config, load_objectives_config


def build_search_space_parameters() -> list[dict]:
    cfg = load_materials_config()

    params: list[dict] = [
        {
            "name": "material",
            "type": "choice",
            "values": list(cfg["materials"].keys()),
            "is_ordered": False,
        },
        {
            "name": "mask_material",
            "type": "choice",
            "values": cfg["mask_materials"]["options"],
            "is_ordered": False,
        },
        {
            "name": "mounting_method",
            "type": "choice",
            "values": cfg["mounting_methods"]["options"],
            "is_ordered": False,
        },
        {
            "name": "sample_form",
            "type": "choice",
            "values": cfg["sample_forms"]["options"],
            "is_ordered": False,
        },
        {
            "name": "sample_size_mm",
            "type": "range",
            "bounds": cfg["sample_size_mm"],
            "value_type": "float",
        },
        # normalized process dials, shared across all materials
        {"name": "icp_power_frac", "type": "range", "bounds": [0.0, 1.0], "value_type": "float"},
        {"name": "bias_power_frac", "type": "range", "bounds": [0.0, 1.0], "value_type": "float"},
        {"name": "pressure_frac", "type": "range", "bounds": [0.0, 1.0], "value_type": "float"},
        {"name": "primary_gas_frac", "type": "range", "bounds": [0.0, 1.0], "value_type": "float"},
        {"name": "passivation_gas_frac", "type": "range", "bounds": [0.0, 1.0], "value_type": "float"},
        {"name": "o2_frac", "type": "range", "bounds": [0.0, 1.0], "value_type": "float"},
        {"name": "temperature_frac", "type": "range", "bounds": [0.0, 1.0], "value_type": "float"},
        {"name": "time_s", "type": "range", "bounds": cfg["time_s"], "value_type": "float"},
    ]
    return params


def build_objectives() -> dict[str, ObjectiveProperties]:
    obj_cfg = load_objectives_config()
    objectives = {}
    for name, spec in obj_cfg.items():
        minimize = spec["direction"] == "minimize"
        objectives[name] = ObjectiveProperties(
            minimize=minimize, threshold=spec["threshold"]
        )
    return objectives


def new_client(experiment_name: str = "icp_rie_multi_material") -> AxClient:
    client = AxClient()
    client.create_experiment(
        name=experiment_name,
        parameters=build_search_space_parameters(),
        objectives=build_objectives(),
        overwrite_existing_experiment=True,
        is_test=False,
        # Default init-phase length scales with dimensionality and can be
        # 15-25+ trials for this search space. Set it explicitly and lower
        # so the Bayesian model (and what-if predictions) kick in sooner --
        # trade-off: less thorough initial coverage of the space, fine for
        # an R&D tool where you're steering interactively anyway.
        choose_generation_strategy_kwargs={"num_initialization_trials": 8},
    )
    return client


def load_or_new_client(state_path: str | Path, experiment_name: str = "icp_rie_multi_material") -> AxClient:
    state_path = Path(state_path)
    if state_path.exists():
        return AxClient.load_from_json_file(str(state_path))
    return new_client(experiment_name)


def save_client(client: AxClient, state_path: str | Path) -> None:
    state_path = Path(state_path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    client.save_to_json_file(str(state_path))
