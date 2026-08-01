"""Maps normalized [0,1] optimizer dials to real physical recipe parameters
for a given material, and exports a tool-agnostic recipe file that you can
hand-translate (or script-translate) into your ICP-RIE tool's own recipe
editor / import format (Oxford PlasmaLab, SPTS, Trion, Unaxis, etc.).

Keeping this as a plain, human-readable file (CSV + JSON) is deliberate:
different tools have wildly different native recipe formats, and this file
is the shared handoff point between the optimizer and whatever you use to
actually load a step onto the tool.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from etch_optimizer.config import load_materials_config
from etch_optimizer.schema import Context, NormalizedParams, RecipeParams


def _lerp(frac: float, bounds: list[float]) -> float:
    lo, hi = bounds
    frac = min(1.0, max(0.0, frac))
    return lo + frac * (hi - lo)


def normalize(material: str, recipe: RecipeParams) -> NormalizedParams:
    """Inverse of denormalize(): map a physical recipe back to [0,1] dials
    for a given material, e.g. for feeding a manually-specified recipe into
    the model for a what-if prediction."""
    cfg = load_materials_config()
    mat = cfg["materials"][material]

    def _inv_lerp(value: float, bounds: list[float]) -> float:
        lo, hi = bounds
        if hi == lo:
            return 0.5
        return min(1.0, max(0.0, (value - lo) / (hi - lo)))

    return NormalizedParams(
        icp_power_frac=_inv_lerp(recipe.icp_power_w, mat["icp_power_w"]),
        bias_power_frac=_inv_lerp(recipe.bias_power_w, mat["bias_power_w"]),
        pressure_frac=_inv_lerp(recipe.pressure_mtorr, mat["pressure_mtorr"]),
        primary_gas_frac=_inv_lerp(recipe.primary_gas_flow_sccm, mat["primary_gas_flow_sccm"]),
        passivation_gas_frac=_inv_lerp(recipe.passivation_gas_flow_sccm, mat["passivation_gas_flow_sccm"]),
        o2_frac=_inv_lerp(recipe.o2_flow_sccm, mat["o2_flow_sccm"]),
        temperature_frac=_inv_lerp(recipe.temperature_c, mat["temperature_c"]),
        time_s=recipe.time_s,
    )


def denormalize(material: str, norm: NormalizedParams) -> RecipeParams:
    """Map [0,1] dials -> physical units + real gas species for `material`."""
    cfg = load_materials_config()
    mat = cfg["materials"][material]

    return RecipeParams(
        icp_power_w=round(_lerp(norm.icp_power_frac, mat["icp_power_w"]), 1),
        bias_power_w=round(_lerp(norm.bias_power_frac, mat["bias_power_w"]), 1),
        pressure_mtorr=round(_lerp(norm.pressure_frac, mat["pressure_mtorr"]), 2),
        primary_gas=mat["primary_gas"],
        primary_gas_flow_sccm=round(
            _lerp(norm.primary_gas_frac, mat["primary_gas_flow_sccm"]), 1
        ),
        passivation_gas=mat["passivation_gas"],
        passivation_gas_flow_sccm=round(
            _lerp(norm.passivation_gas_frac, mat["passivation_gas_flow_sccm"]), 1
        ),
        o2_flow_sccm=round(_lerp(norm.o2_frac, mat["o2_flow_sccm"]), 1),
        temperature_c=round(_lerp(norm.temperature_frac, mat["temperature_c"]), 1),
        time_s=round(norm.time_s, 1),
    )


def export_recipe_file(
    run_id: str,
    context: Context,
    recipe: RecipeParams,
    out_dir: str | Path,
) -> Path:
    """Write a generic single-step recipe as both JSON (machine-readable,
    round-trippable) and CSV (easy to eyeball or paste into a tool's recipe
    editor). Returns the path to the JSON file.

    Extend this with a per-tool formatter (e.g. `export_oxford_plasmalab`,
    `export_spts_xml`) once you know your tool's exact import schema --
    everything downstream just needs a RecipeParams + Context.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "run_id": run_id,
        "context": context.__dict__,
        "recipe_steps": [
            {
                "step": 1,
                "name": "main_etch",
                "icp_power_w": recipe.icp_power_w,
                "bias_power_w": recipe.bias_power_w,
                "pressure_mtorr": recipe.pressure_mtorr,
                "gases_sccm": {
                    recipe.primary_gas: recipe.primary_gas_flow_sccm,
                    recipe.passivation_gas: recipe.passivation_gas_flow_sccm,
                    "O2": recipe.o2_flow_sccm,
                },
                "chuck_temperature_c": recipe.temperature_c,
                "time_s": recipe.time_s,
            }
        ],
    }

    json_path = out_dir / f"recipe_{run_id}.json"
    with open(json_path, "w") as f:
        json.dump(payload, f, indent=2)

    csv_path = out_dir / f"recipe_{run_id}.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["parameter", "value"])
        writer.writerow(["run_id", run_id])
        writer.writerow(["material", context.material])
        writer.writerow(["mask_material", context.mask_material])
        writer.writerow(["mounting_method", context.mounting_method])
        writer.writerow(["sample_form", context.sample_form])
        writer.writerow(["sample_size_mm", context.sample_size_mm])
        writer.writerow([])
        writer.writerow(["icp_power_w", recipe.icp_power_w])
        writer.writerow(["bias_power_w", recipe.bias_power_w])
        writer.writerow(["pressure_mtorr", recipe.pressure_mtorr])
        writer.writerow([f"{recipe.primary_gas}_sccm", recipe.primary_gas_flow_sccm])
        writer.writerow(
            [f"{recipe.passivation_gas}_sccm", recipe.passivation_gas_flow_sccm]
        )
        writer.writerow(["O2_sccm", recipe.o2_flow_sccm])
        writer.writerow(["chuck_temperature_c", recipe.temperature_c])
        writer.writerow(["time_s", recipe.time_s])

    return json_path
