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

**4. Draw a schematic cross-section for a run** (not an SEM image -- a
to-scale-ish diagram built from your measured numbers: depth from etch
rate x time, sidewall angle, roughness, mask consumption from
selectivity. Useful for eyeballing a batch of runs at a glance):

```bash
python scripts/plot_profile.py --run-id <run_id>
```

Saves `data/profiles/profile_<run_id>.png`.

**5. Look at the Pareto front:**

```bash
python scripts/plot_pareto.py --x etch_rate_nm_min --y selectivity
```

Saves a plot to `data/plots/`, colored by material, with the non-dominated
front outlined.

**7. Register a recipe YOU chose** (e.g. a literature-informed starting
point, rather than the optimizer's random exploration) so it becomes real
training data once measured:

```bash
python scripts/log_manual_run.py \
    --material GaAs --mask SiNx --mask-thickness-nm 300 \
    --mounting chip_with_grease --sample-form diced_chip --sample-size 10 \
    --icp-power 400 --bias-power 70 --pressure 4 \
    --primary-gas-flow 6 --passivation-gas-flow 24 --o2-flow 0 \
    --temperature 25 --time 90 --source "literature starting point"
```
Then `log_result.py` it exactly like a normal run.

**8. Ask the trained model "what if?"** for a specific set of knob values,
without running a real trial (only meaningful once you have a decent
number of logged real runs -- see caveats in the script):

```bash
python scripts/predict.py --material GaAs --mask Ni --mounting chip_with_grease \
    --sample-form diced_chip --sample-size 10 \
    --icp-power 900 --bias-power 100 --pressure 15 \
    --primary-gas-flow 20 --passivation-gas-flow 5 --o2-flow 2 \
    --temperature 30 --time 120
```

**9. Testing only:** generate placeholder runs without waiting on real
tool time, to try out the commands above:
```bash
python scripts/seed_test_data.py --n 10
```

**10. Query the raw log directly for anything else** (pandas/Excel/Jupyter):

```python
from etch_optimizer import database
df = database.fetch_all_runs_df("data/etch_runs.db")
```

## Physics-based feature-scale profile simulator (optional, separate from the optimizer)

`scripts/simulate_profile.py` is a genuinely physics-based 2D cross-section
simulator -- ion-angle-dependent sputtering yield, ballistic
shadowing/visibility (the mechanism behind RIE lag and undercut), and
ion-enhanced chemical etching with sidewall passivation. It's built on
real published feature-scale etch simulation techniques, not a black box.

**What it is NOT:** a calibrated match to your chamber. The translation
from your knobs (ICP power, bias power, pressure, gas flows) into ion
energy/flux uses simplified scaling laws documented in
`configs/plasma_physics.yaml` -- tune those constants against your own
measured data if you want closer quantitative agreement. It's also
**completely independent from the Bayesian optimizer** -- it never reads
or writes `data/etch_runs.db` or `data/ax_client_state.json`, so simulated
results can never contaminate your real experimental model.

```bash
python scripts/simulate_profile.py \
    --material GaAs --mask SiNx --mask-thickness-nm 300 \
    --mounting chip_with_grease --sample-form diced_chip --sample-size 10 \
    --icp-power 400 --bias-power 100 --pressure 3 \
    --primary-gas-flow 6 --passivation-gas-flow 24 --o2-flow 0 \
    --temperature 25 --time 140
```

Reports simulated depth, sidewall angle, floor roughness, mask
consumption, and emergent selectivity (selectivity isn't an input here --
it emerges from the physics, same as it would on a real tool), plus a
rendered cross-section PNG showing the actual simulated material grid.

`tests/test_profile_sim.py` locks in the qualitative physics: higher bias
power increases verticality, higher pressure decreases it, more
passivation gas increases it -- these are the checks that actually matter,
since the underlying constants are explicitly uncalibrated.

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
  plot_profile.py      CLI: schematic etch cross-section diagram for a run
  predict.py            CLI: what-if prediction from the trained model, no real trial consumed
  log_manual_run.py     CLI: register a manually-chosen recipe as real training data
  seed_test_data.py     CLI: TESTING ONLY -- generate placeholder runs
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
