"""High-level suggest / complete loop tying together the Ax client, the
normalized<->physical recipe mapping, and the SQLite run log.

Typical usage for a real experiment:

    You have a diced GaAs chip, mounted with grease, Ni hard mask, 10mm.
    You want the optimizer to propose only the *process knobs* -- it should
    not pretend it can also choose your sample form for you. So the
    context is FIXED and only the continuous dials are searched.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ax.service.ax_client import AxClient
from ax.service.utils.instantiation import FixedFeatures

from etch_optimizer.recipe_export import denormalize
from etch_optimizer.schema import Context, Measurement, NormalizedParams, Run


def attach_manual_run(
    client: AxClient,
    context: Context,
    recipe: RecipeParams,
    operator: str = "",
    tool_id: str = "",
) -> Run:
    """Register a recipe YOU chose (e.g. from literature, or a hand-picked
    guess) as a real trial, instead of one the optimizer proposed. This is
    how a literature-informed starting point becomes actual training data:
    it goes into the model exactly like a suggest_next() run once you log
    a measurement for it.
    """
    from etch_optimizer.recipe_export import normalize

    norm = normalize(context.material, recipe)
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
    _, trial_index = client.attach_trial(parameters=parameterization)

    return Run(
        context=context,
        recipe=recipe,
        normalized=norm,
        trial_index=trial_index,
        operator=operator,
        tool_id=tool_id,
        status="proposed",
    )


def suggest_next(
    client: AxClient,
    context: Context,
    operator: str = "",
    tool_id: str = "",
) -> Run:
    """Ask Ax for the next set of process-knob values, holding the given
    sample context fixed, and return a fully-formed Run ready to export
    and execute on the tool."""

    fixed = FixedFeatures(
        parameters={
            "material": context.material,
            "mask_material": context.mask_material,
            "mounting_method": context.mounting_method,
            "sample_form": context.sample_form,
            "sample_size_mm": context.sample_size_mm,
        }
    )

    param_dict, trial_index = client.get_next_trial(fixed_features=fixed)

    norm = NormalizedParams(
        icp_power_frac=param_dict["icp_power_frac"],
        bias_power_frac=param_dict["bias_power_frac"],
        pressure_frac=param_dict["pressure_frac"],
        primary_gas_frac=param_dict["primary_gas_frac"],
        passivation_gas_frac=param_dict["passivation_gas_frac"],
        o2_frac=param_dict["o2_frac"],
        temperature_frac=param_dict["temperature_frac"],
        time_s=param_dict["time_s"],
    )
    recipe = denormalize(context.material, norm)

    run = Run(
        context=context,
        recipe=recipe,
        normalized=norm,
        trial_index=trial_index,
        operator=operator,
        tool_id=tool_id,
        status="proposed",
    )
    return run


def complete_run(
    client: AxClient,
    run: Run,
    measurement: Measurement,
    sems: Optional[dict[str, float]] = None,
) -> None:
    """Feed a measured outcome back into Ax so the surrogate model updates.

    `sems` optionally gives the standard error of each metric (e.g. from
    repeated measurement spots on the sample); omit for a single reading
    per metric (Ax will treat it as noiseless/low-noise by default).
    """
    raw_data = {}
    if measurement.etch_rate_nm_min is not None:
        raw_data["etch_rate_nm_min"] = measurement.etch_rate_nm_min
    if measurement.selectivity is not None:
        raw_data["selectivity"] = measurement.selectivity
    err = measurement.sidewall_angle_error_deg()
    if err is not None:
        raw_data["sidewall_angle_error_deg"] = err
    if measurement.roughness_rms_nm is not None:
        raw_data["roughness_rms_nm"] = measurement.roughness_rms_nm
    if measurement.uniformity_pct_range is not None:
        raw_data["uniformity_pct_range"] = measurement.uniformity_pct_range

    if sems:
        raw_data = {k: (v, sems.get(k)) for k, v in raw_data.items()}

    client.complete_trial(trial_index=run.trial_index, raw_data=raw_data)
    run.measurement = measurement
    run.status = "measured"
