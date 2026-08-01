# etch-optimizer

Multi-material ICP-RIE recipe optimization for fab R&D: propose the next
etch recipe, run it on your tool, log what you measured, repeat -- and
watch a Pareto front of etch rate / selectivity / anisotropy / roughness /
uniformity build up across every material system you work with (GaAs, Si,
SiO2, SiNx, InP, GaN, AlGaAs, ...), instead of restarting a spreadsheet DOE
from scratch every time you switch materials.

## Why this design

- **One shared model across materials.** Instead of a separate script per
  material, the optimizer searches normalized `[0,1]` process "dials"
  (ICP power, bias power, pressure, gas fractions, temperature, time) and a
  per-material config (`configs/materials.yaml`) maps those dials to real
  physical units and real gas chemistry (SF6/C4F8 for Si, Cl2/BCl3 for
  GaAs, CHF3/CF4 for oxides, etc). Add a new material by editing the YAML --
  no code changes.
- **Context is fixed per real experiment, not "optimized."** Sample form
  (wafer vs. diced chip), mounting method (bare chip, chip + thermal
  grease, wax-bonded carrier, ESC, mechanical clamp), hard mask material,
  and sample size are logged as conditioning features so the model learns
  their effect -- but for a given real run, you tell the optimizer what you
  actually have on the tool, and it only proposes the knobs it controls.
- **Real multi-objective optimization, not one blended score.** Etch rate,
  selectivity, sidewall angle error, roughness, and uniformity are
  optimized jointly via Ax/BoTorch (`qNEHVI`), producing a genuine Pareto
  front you can pick a trade-off from *after* seeing the data, rather than
  baking in a weighting up front.
- **Recipe files, not tool control.** This does not talk to your RIE tool
  directly. Each suggestion is exported as a plain JSON + CSV recipe file;
  you (or a small per-tool adapter you add later) translate that into your
  tool's own recipe editor / import format.
- **Everything lands in one SQLite log.** Every proposed and measured run,
  across every material, is queryable as one tidy DataFrame -- this is
  arguably the biggest R&D speedup on its own.

## Install

```bash
pip install -r requirements.txt
```

(Installs `ax-platform`, which pulls in BoTorch/GPyTorch/PyTorch -- this is
a real ML dependency stack, budget a few minutes and a few GB on first
install.)

## Usage

**1. Propose a recipe for the sample you actually have:**

```bash
python scripts/suggest_next.py \
    --material GaAs --mask Ni --mounting chip_with_grease \
    --sample-form diced_chip --sample-size 10 \
    --operator jdoe --tool ICP-1
```

This prints a recipe, writes `data/recipes/recipe_<run_id>.{json,csv}`, and
prints the `run_id` you'll need to log the result.

**2. Run it on your tool, measure the outcome (profilometry/SEM for etch
rate and sidewall angle, mask thickness before/after for selectivity, AFM
for roughness), then log it:**

```bash
python scripts/log_result.py --run-id <run_id> \
    --etch-rate 145 --selectivity 3.2 --sidewall-angle 88.5 \
    --roughness 6.1 --uniformity 5.0
```

Any metric you don't have yet can be omitted -- the model only uses what
you provide. Sidewall angle is logged as the raw measured angle; the
optimizer computes `abs(90 - angle)` internally as the anisotropy error.

**3. Repeat** for the next sample -- same material or a different one,
wafer or chip, with or without grease. The shared model updates every time.

**4. Look at the Pareto front:**

```bash
python scripts/plot_pareto.py --x etch_rate_nm_min --y selectivity
```

Saves a plot to `data/plots/`, colored by material, with the non-dominated
front outlined.

**5. Query the raw log directly for anything else** (pandas/Excel/Jupyter):

```python
from etch_optimizer import database
df = database.fetch_all_runs_df("data/etch_runs.db")
```

## Project layout

```
configs/
  materials.yaml     per-material physical bounds + gas chemistry, plus
                      shared mask/mounting/sample-form option lists
  objectives.yaml     objective directions + hypervolume thresholds
etch_optimizer/
  schema.py           Context / RecipeParams / NormalizedParams / Measurement / Run
  config.py           YAML loaders
  experiment.py       Ax search-space + multi-objective experiment builder
  optimizer.py        suggest_next() / complete_run() -- the core loop
  recipe_export.py    normalized -> physical mapping + recipe file writer
  database.py         SQLite run log
  analysis.py         Pareto-front extraction + plotting
scripts/
  suggest_next.py     CLI: propose next recipe for a fixed sample context
  log_result.py        CLI: log a measured outcome
  plot_pareto.py       CLI: plot a 2D Pareto slice
tests/
  test_end_to_end.py   full loop smoke test (no physical tool required)
```

## Extending this

- **Per-tool recipe formatting:** add e.g. `export_oxford_plasmalab()` /
  `export_spts_xml()` next to `export_recipe_file()` in `recipe_export.py`
  once you know your tool's native import schema.
- **More objectives:** add a row to `configs/objectives.yaml` and a field
  to `Measurement` -- everything else picks it up automatically.
- **New materials:** add a block to `configs/materials.yaml`. No code
  changes required.
- **Direct tool control:** if your tool exposes an API/SECS-GEM interface,
  a `runner.py` could call it directly instead of exporting a file, with
  `complete_run()` fed by an automated metrology step rather than manual
  CLI args.
- **Constraints:** e.g. "don't propose more than 250 W bias on a chip
  mounted without grease" (thermal risk) can be added as
  `parameter_constraints` in `experiment.py`, or enforced by clamping
  bounds per-mounting-method in the YAML.

## Status

This is a working v0.1 scaffold (search space, multi-objective loop,
logging, and Pareto plotting are all tested end-to-end) meant to be a
starting point you adapt to your tool, your metrology, and your actual
process windows -- not a validated recipe generator. Treat early
suggestions as exploratory (the model starts with no prior knowledge of
your chamber) and sanity-check anything before running it on production
material.
