---
title: Whole-package review of 2026-12-22
type: review
tags: [review, quality, record]
created: 2026-12-22
---

# Whole-package review of 2026-12-22

A record of what was reviewed, how, with what result, and what was left out, so that the next review can start
from here instead of repeating it.

- **Commit reviewed**: `e5fbd295` (master = origin/master, clean tree). Every `path:line` below refers to it.
- **Asked by the author**: a complete review of accim and what can be improved; then, in particular,
  `accim/data` (the EPW handling, the tables and the figures), without the constraint of keeping its way of use.
- **Environment of the measurements**: Windows 11, Python 3.14.11, pandas 3.1.2, NumPy 2.5.5, eppy 0.6.7,
  besos 2.2.3, pythermalcomfort 4.9.1, SALib 1.6.0; EnergyPlus 8.9, 9.0.1, 9.4, 9.6, 25.1, 25.2, 26.1, 26.2.
- **Nothing was changed** in the package, the tests or the documentation during the review. The fixes that
  followed it, on the same day and after it, are in section 7, and each finding that they close is marked
  **Fixed** in section 3.

## How to use this record

1. Before reviewing again, run `git diff --stat e5fbd295..HEAD -- accim tests docs setup.py` and review only
   what changed, plus what section 6 lists as not covered.
2. A finding is closed by the commit that fixes it: write the commit beside its identifier here (or delete the
   line) instead of opening a new list.
3. Evidence of each finding:
   - **M** measured: reproduced in this review (the experiment is named).
   - **R** read: the cited lines were read by the reviewer who signs the record.
   - **D** delegated: reported by one of the eight delegated reading passes, with the lines; not checked again.
   - **S** suspected: follows from the code, needs a run to confirm (the run is named).

## 1. Earlier reviews, and what they covered

| Record | Scope | Findings |
| --- | --- | --- |
| `notes/attachments/revision_v1.2.0_hallazgos.json` (2026-11) | The proposals of accim 1.2.0, by four reviewers: E1, E2, D1, D2, C2 (preview, verification, long-term discomfort); B1, B2, B5, A3 (outdoor metric, custom regimes, setpoint limits, aPMV coefficients); B3, B4, C1, E4 (registry of comfort standards, JPN Aqilah 2025, morphing with pyfwg); A4, A6 (hooks of the ATHB and of the SET) | 45, each with its fix, plus the lists `verified_correct` and `not_assessed` |
| `notes/attachments/autoauditoria_sesion2_v1.2.0.json` (2026-11) | The second block of 1.2.0, by three reviewers: G1, G3, E-F1, F1 (hooks, Pierce SET); F2, F3, H3, H4 (drift limiter, indoor adaptation); G2, G4, G5, H1, H2, H5, H6 (preview, custom model) | 26 |
| `notes/PROPUESTAS_MEJORAS_post_1.1.0_v01..v04.md` | The proposals themselves | — |
| `notes/branch-reviews.md` | The branches and archived tags against `v1.0.0` | — |

Those reviews checked the **new code of 1.2.0 against its sources** (equations, coefficients, EnergyPlus
behaviour). They did not look at the code inherited from 0.x (`Table`, `rename_epw_files`, the flow of
`AddAccis`, the VRF script), at the structure of `accim/parametric_and_optimisation`, at the packaging, the test
infrastructure, the documentation as a whole or the repository. This review covers that ground and does **not**
repeat the scientific checks of the new features: for those, the two JSON files remain the record.

Overlaps found: RES-13 (the rounding) is their B5 finding, fixed then only in `ApplySetpointLimits`; ROB-11
(a model prepared for a hook and simulated without it) is their F1 finding, fixed for `run_ep(backend='ems')`
only; the banner `v1.1.0` (PKG-01) is their B1 finding.

## 2. Coverage

| Area | Files | Depth | Evidence |
| --- | --- | --- | --- |
| Generation core of `accim/sim` | `accis.py`, `arguments.py`, `build.py`, `generation.py`, `model.py`, `prompts.py`, `targets.py`, `windows.py`, `outputs.py`, `people.py`, `schedule_files.py`, `standards.py`, `hvac/*`, `accis_single_idf*.py`, `apmv_setpoints.py`, `chile_funcs.py`, `constants.py`, `energyplus.py`, `_deprecation.py`, `lists.py` | Read in full (27 files); `preview.py`, `results_size.py`, `hvac/vrf_data.py` for structure only | D, plus M and R where marked |
| EMS generation | `accim/sim/ems/*` (18 files), `standards.py` | Read; `setpoint_lines.py` 1800-2110 and 2670-2890 only through statistics; `drift_limiter.py` lightly | D, plus M and R |
| Hooks, PMV, API backend, run | `comfort_hooks.py`, `pmv_index.py`, `apmv.py`, `energyplus_api/*`, `run/*`, `energyplus.py` | Read in full | D, plus M and R |
| Parametric: `main.py` | 14,607 lines | Mapped in full with `ast`; read about 60 % (the list of the ranges not read is in section 6) | D, plus R |
| Parametric: the other modules | `parameters.py`, `funcs_for_besos/*`, `objectives.py`, `utils.py`, `patches.py`, `mn_filter.py`, `set_setpoints.py`, `params_dicts.py`, `file_cleanup.py`, `optimisation_progress.py`, `sampling_plans.py`, `_pareto.py`, `_besos_compat.py`; `plotting.py`, `hourly_plotting.py`, `analysis.py` | The first group read (`parameters.py` 30 % plus an AST cross-check); the plotting and analysis modules 25 to 50 % | D, plus R |
| `accim/data` | `preprocessing.py`, `morphing.py` (both read line by line by the signing reviewer); `postprocessing/main.py` (lines 505-1590 by the signing reviewer, the rest by a delegated pass); the other modules of `postprocessing` | Read | R and M, plus D |
| `accim/utils` | `verification.py`, `outputs.py`, `people.py`, `editing.py`, `session.py`, `versions.py`, `accim_args.py`, `workspace.py`; `ems_code.py` for structure only | Read | D |
| GUI | `gui/app.py`, `gui/forms.py`, `gui/tasks.py`: during the review, `app.py` 280-2385 and `forms.py` 345-2147 were only searched; read in full afterwards (section 7.11) | Read | D |
| Tests | READMEs, conftests, the golden master, about 25 files read in part, the rest by `ast` statistics | Structure | D, plus M |
| Packaging and release | `setup.py`, `MANIFEST.in`, `packaging/*`, the `.bat` files, `.readthedocs.yaml`, `docs/requirements.txt` | Read; no distribution was built | R and D, plus M |
| Documentation | `README.md`, pages 1 to 3 against the code; `4_detailed use.md` only its first 60 lines and statistics; links; notebooks (deprecated names, duplicates) | Partial | D, plus M |
| Tracking files | Headers, samples and statistics of `DEVLOG.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_*`, `notes/*` | Statistics | D |
| Whole package, mechanically | `ast` metrics of the 114 files; pylint 4.2.1 with 60 selected checks (387 messages, read one by one for the error class) | Complete | M |

Mechanical checks that found nothing, so that they are not repeated: every file of `accim/` parses with the
grammar of Python 3.9; no API removed in pandas 3, NumPy 2 or matplotlib 3.9 is used (the `cm.get_cmap` of
`plotting.py:2379` is a guarded fallback); the 14 `no-name-in-module` and 8 `undefined-all-variable` messages
of pylint come from the lazy `__getattr__` of `accim.utils` and `accim.sim`, and are not defects.

## 3. Findings

### 3.1 Results that are wrong or can be wrong

- **RES-01 (M) — Fixed (section 7.1). The floor area and the air volume of the zones are reported at half their
  value, and `Table` divides the energy by them: its kWh/m2 are twice the real ones.** `accim/sim/ems/program_lines.py:639-640`
  (`set ZoneFloorArea_{zone} = ZFA_{zone}/2`, in the code since 2022-01-08), `accim/data/postprocessing/main.py:1434-1469`.
  - In the 236 zone outputs of the test run of this review (EnergyPlus 25.1 and 26.2), `EMS:Zone Floor Area_<zone>`
    is 0.5 times the floor area of the `eio` file, in the rows of the run period too.
  - The sample model (`TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V940/V960/V2510`) with `AddAccis` and
    EnergyPlus 9.4, 9.6 and 25.1: 15.05 and 18.10 m2 against 30.10 and 36.20 m2.
  - A minimal model without accim (`1ZoneUncontrolled.idf` plus an EMS output of the internal variable) gives the
    area and the volume of the `eio` in the eight installed versions, so EnergyPlus does not double them there.
  - `Table` with and without `normalised_energy_units` on one simulation: the building totals are divided by
    33.149 m2; the model has 66.30 m2.
  - `CHANGELOG.md:326` ([0.8.2]) gives the example itself: 5136.95 kWh became 341.38 kWh/m2 for a zone of 30.10 m2.
  - Explained after the review (section 7.1): it does not depend on the EnergyPlus version. The two outputs were
    declared as summed when the division was written (2022-01-08, `e6448020`), so the hourly value of the sample
    model, which had 2 timesteps per hour, was twice the area; `06b17344` (2022-12-14, "0.5.0 - Outputs updated")
    declared them as averaged and kept the division. The sample CSV files of the `Table` notebook were simulated
    before that commit, which is why they hold the whole area (and why their daily, monthly and run period values
    in `z_other_CSVs` of the history are 24, 744 and 8760 times the area). accim 0.5.0 to 1.1.0 are affected.
  - The tests of `Table` use those CSV files, so none failed.
- **RES-02 (R) — Fixed (7.3). `[W]` is renamed `(Wh)` whatever the frequency of the CSV files.** `main.py:1413-1417`. It is right
  only for hourly files added up; with timestep files the coil demand and the electricity of the building are N
  times too high (6 with 10-minute timesteps) while the VRF consumption in J is right, and with daily, monthly or
  run period files they are 24, about 730 or 8760 times too low (D for the factors).
- **RES-03 (D, replayed with pandas) — Fixed for `wrangled_table` (7.3) and, on 2026-12-29, for the figures of `Table` (7.34). Comparisons and figures of `Table` select the columns by substring.**
  `main.py:2627-2636`, `3066-3139`. With `CM_0`, `CM_0.1`, `CM_1` and `CM_1.1`, `reshaping='unstack'` leaves out
  `CM_0.1` and stores the value of `CM_1.1` under `1-(CM_1/CM_0)`.
- **RES-04 (R for `Table`, D for the rest) — Fixed in `Table` (7.3). Neither `Table` nor the parametric module tells the environments of a
  CSV file apart.**
  `main.py:875-897`; `parametric_and_optimisation/main.py:12774`; `hourly_plotting.py:813`. A model that simulates
  its sizing periods gets the rows of its design days in the totals. The sample model of `AddAccis` does not
  simulate them; the three sample models of the parametric examples do (16 notebooks set the flag by hand).
  `accim.utils.outputs.read_csv_outputs` already separates them.
- **RES-05 (R, D) — Fixed (7.3, 7.12). Aggregation and units are decided by name.** `frequency_agg_func` is applied to every column
  that is not in a hand-written list, so `[ach]` outputs are added up over time (`main.py:861-870`); with
  `level=None` the electricity of the whole building is not divided by the area but is renamed `(kWh/m2)`
  (`main.py:1466`, `1503`); `.sum(axis=1)` without `min_count` gives 0 where an output is missing.
- **RES-06 (R) — Fixed (7.7). The plots of the parametric module take the parameters whose names contain "heating", "cooling",
  "energy"... for energy.** `plotting.py:338-340`, `analysis.py:1695`. 31 of the 79 parameter names match; a
  published page shows `adaptive_coefficient_cooling (kWh/m2)` (D for the page).
- **RES-07 (R) — Fixed (7.7). The options of the parameters are rounded to 2 decimals.** `parametric_and_optimisation/main.py:6669-6671`:
  `custom_slope` 0.534 runs as 0.53.
- **RES-08 (R) — Fixed (7.7). The full factorial sampling never simulates the upper bound.** `main.py:7328`; besos
  `sampling.py:147` returns `fullfact(...) / level`.
- **RES-09 (D) — Fixed (7.7). The wrong model is simulated when the name of an IDF contains that of another.** `main.py:9382`.
- **RES-10 (D) — Fixed (7.7). In the results tables of the parametric module:** repeated cases are added up twice
  (`main.py:12186`); `get_monthly_df()` reuses the hourly table of an earlier run (`12474`);
  `apply_category_mapping()` overwrites the results pickle with the last table (`7712`); `minimize_outputs=None`
  is maximised by besos and minimised by `_pareto.py:68` (`7167`); `PPD Weighted Hours` is averaged (`12061`).
- **RES-11 (R) — Fixed (7.7). `run_clustering` replaces the results in memory with their Pareto subset.** `analysis.py:2497`, `2524`.
- **RES-12 (R, D) — Fixed: it is an error (7.5). `ex_ac` and `ex_mm` with `setpoint_type='pmv'` get no Fanger thermostats.** `sim/build.py:82-88`:
  the output is named `[CS_PMV[...` and runs with the default inputs of the EMS (not simulated).
- **RES-13 (R) — Left to the author (7.5). Rounding.** `sim/ems/setpoint_lines.py:3091`: a cooling setpoint already on the grid is lowered a
  step (1e-4 K with the default accuracy, a whole step with a coarse one); full air-conditioning applies the
  setpoint without rounding (`program_lines.py:973`, D). Known as finding B5 of the earlier review.
- **RES-14 (S, then M) — Confirmed and fixed (7.15). Sizing with an outdoor metric calculated by the EMS.** `sim/ems/outdoor_metric.py:238`: the state
  is first set at `BeginNewEnvironment`, so the setpoints may be unset during the sizing periods. To confirm:
  comfort standard 9, comfort mode 3, and compare the sizing loads of the `eio` with those of standard 10.
- **RES-15 (S) — Fixed on 2026-12-29, by the decision of the author (`decisions.md`): see `comfort-standards-check-2026-12-22.md` (7.10; the papers of 2, 3, 6 and 9 to 20, read that day). Comfort standards to check against their sources:** the limits of GB/T 50785
  (`program_lines.py:316-326`) are applied to the outdoor mean; standards 3, 4, 5 and 21 read the PMOT. This
  comes from the recollection of the reader, not from the texts.
- **RES-16 (D) — One part fixed, the other is a guard, now documented (7.5, 7.15).** `sim/pmv_index.py:1311` turns a heating setpoint of 0 or more into 0; `sim/apmv.py:622` selects
  the program of a zone by substring (`Office` finds `Open_Office`); `pmv_index.py:1524` repeats a loop.
- **RES-17 (D, replayed) — Fixed (7.3). `Table.time_plot` reads the dates as day/month.** `main.py:4327`; EnergyPlus writes
  month/day.
- **RES-18 (D) — Fixed on the side of `Table` (7.3). `split_epw_names` and the names that `morph_epws` writes do not agree.** `main.py:1559`:
  `Seville_ssp245_2050` becomes country `Seville`, city `ssp245`.
- **RES-19 (D) — Fixed for the hourly tables (7.7), and for the files that the figures read (7.41).** `hourly_plotting.py:490-498` assumes hourly data from 1 January of a year without 29 February.
- **RES-20 (D) — Fixed; the pooled plans warn (7.7).** `analysis.py:2580` runs the robustness analysis with the first model only; the sensitivity
  analysis pools the plans of several EPW or IDF files (`1903-1922`); `_sum_floor_area` (`699`) ignores the zone
  multipliers.
- **RES-21 (D) — Fixed (7.7).** `patches.py:596`: with `processes=1`, an evaluation answered from the cache of besos gets the
  additional outputs of the previous candidate.

### 3.2 Crashes, runs that never end, lost files

- **ROB-01 (M) — Fixed (7.6). On Windows, a script that calls `run_ep()` at its top level, without `if __name__ == '__main__':`,
  never ends.** `run/run.py:276` calls `runIDFs` of eppy, which makes a `multiprocessing.Pool`; each worker
  imports the script again and dies, and the pool refills them for ever. Here: 6,022 workers, 28 MB of
  tracebacks and no simulation in 2 h 50 min. Neither the README nor the documentation mentions the guard. What
  removes the cause: threads that launch EnergyPlus as subprocesses, as `run/results_size.py` already does.
- **ROB-02 (M) — Fixed for `run_ep`, `Table` and `rename_epw_files` (7.3, 7.4, 7.6); `AddAccis` keeps its prompts. An argument left at `None` means "ask with `input()`".** `run_ep(only_accim_idfs=True, confirm=True)`
  waits for the EnergyPlus version (`run/run.py:103-112`); `rename_epw_files` asks twice whatever its arguments
  (`data/preprocessing.py:579`, `625`); `Table` at `main.py:1163`, `1322`, `2625`... The package has 42 calls to
  `input()` (24 in `Table`), so none of this runs unattended.
- **ROB-03 (M) — Fixed (7.4). `rename_epw_files` stops with `KeyError: 'EPW_year'`** for a file with a scenario and no year
  (`Aberdeen_RCP85.epw`): `preprocessing.py:344` comes before the default of `349`.
- **ROB-04 (M) — Fixed (7.5). A model in UTF-8 with an accent or an ñ in a name stops `AddAccis` with `UnicodeEncodeError` when
  it saves,** after all the processing (`sim/accis.py:1635`; eppy reads ISO-8859-2 and writes latin-1). In
  cp1252, ñ fails and the accented vowels do not.
- **ROB-05 (M) — Fixed (7.5). A combination that is not valid gives no output and no error.** `AddAccis(comfort_standard=[2],
  category=[1], ...)` prints "the total number of output IDFs is going to be 0" and returns
  (`sim/generation.py:233-238`).
- **ROB-06 (D) — Fixed but for a worker of platypus that dies (7.7). One simulation that fails stops a parametric study and discards the finished ones.**
  `parametric_and_optimisation/main.py:10300`; in the optimisation, `8459` and `11085` (the checkpoint is off by
  default).
- **ROB-07 (R) — Fixed (7.4, 7.6, 7.7). Deletions wider than what the call made.** `analysis.py:2589-2593` and `main.py:11163-11178`
  remove every `BESOS_Output*` folder of `out_dir`; `main.py:5876`, `5954` remove `available_outputs` of the
  working folder; `run/run.py:329-342` removes every file with `[` in its name and another extension;
  `data/morphing.py:330`, `382` remove a folder named like the EPW that was there before, and `334` moves the
  original EPW files without a `try/finally`.
- **ROB-08 (R) — Fixed (7.6). `read_eso_using_readvarseso` writes, and by default deletes, `<name>.csv` beside the ESO file,**
  which is the CSV file of the simulation (`utils/outputs.py:474`, `501`).
- **ROB-09 (R) — Fixed (7.6). pythermalcomfort will remove `limit_inputs` of `set_tmp` in 4.11 or 5.0,** and accim gives it
  (`sim/comfort_hooks.py:1018`) with `pythermalcomfort>=4.8` and no upper bound.
- **ROB-10 (D) — Fixed, with DES-09 (7.6).** The default backend does not use `ACCIM_ENERGYPLUS_DIR` for the executable (`run/run.py:94`).
- **ROB-11 (D) — Fixed: a severe error, not a fatal one (7.15).** A model prepared for a hook, run with plain EnergyPlus, EP-Launch or DesignBuilder, runs with
  the setpoints of its comfort standard and exit code 0 (`comfort_hooks.py:1724`). Partly known (F1).
- **ROB-12 (D) — Fixed (7.6).** With `backend='api'`, a worker that crashes loses the batch, and a simulation that stops leaves
  a truncated CSV under the normal name (`energyplus_api/runner.py:367`, `217`).
- **ROB-13 (D, then M) — Fixed: it is an error (7.15).** EMS names: a zone whose name begins with a digit, and two zones that are the same after
  `sanitize_ems_name` (`sim/targets.py:23`, `sim/ems/objects.py:221`).
- **ROB-14 (D) — Fixed (7.5).** An `energyplus_version` given by the user is not compared with that of the file
  (`sim/accis.py:229-231`).
- **ROB-15 (D) — Fixed (7.15).** `modify_accis` resets the arguments that are not given to their defaults, and does not check the
  combination that results (`sim/accis.py:1793`).
- **ROB-16 (D) — It warns; the removal stays (7.15).** The VRF script removes 11 object types from the whole model (`sim/hvac/vrf.py:203`); with
  `'pmv'` it names a schedule that only the models of DesignBuilder have (`vrf.py:96`).
- **ROB-17 (D) — Fixed (7.6).** `verify_accim_simulation` says "All checks passed" when nothing could be compared
  (`utils/verification.py:371`).
- **ROB-18 (D) — Fixed (7.7).** Parametric module: resuming after the results folder is moved simulates nothing and rewrites
  the checkpoint (`main.py:10105`); `warnings.filterwarnings('ignore')` stays for the session (`main.py:493`);
  `keep_sim_files='non-dominated'` deletes nothing with `processes=1` (`11156`).
- **ROB-19 (R) — Fixed (7.4). `rename_epw_files`, besides ROB-03:** without a network it stops instead of asking (only
  `SSLError` is caught, `preprocessing.py:429-445`); the third fallback imports pyOpenSSL, which is not a
  dependency (`155`); an EPW whose name has no word of its address gets an empty city (`418-419`); one request to
  Nominatim for each file, without the second between requests that its policy asks for, and without a cache for
  the files of one place (`402`); the copies overwrite (`645`).
- **ROB-20 (D) — Fixed (7.11).** GUI: closing the window kills the running task without asking (`gui/app.py:2645`).

### 3.3 Design and maintainability

- **DES-01 (M) — `Table.__init__` and the parametric `main.py` split (7.3, 7.18). Size.** 114 files, 88,264 lines, 29 % of them docstrings. 2,286 functions: 116 longer than 100
  lines, 50 longer than 200. `Table.__init__` has 1,478 lines (complexity 356); `compare_simulation_instances`,
  996; `SimulationBase`, 10,727 lines and 151 methods; `AddAccis.__init__`, 75 parameters; 39 functions have more
  than 20 parameters.
- **DES-02 (M) — The silent handlers of the parametric module removed (7.18); the rest left. Errors and messages.** 85 `except Exception` or broader, 29 of them with an empty body (46 in
  `parametric_and_optimisation/main.py`); 437 calls to `print` and 5 to `logging`; `os.chdir` in three modules.
- **DES-03 (R) The working folder is a hidden argument** of `AddAccis`, `run_ep`, `Table`, `rename_epw_files`
  and `morph_epws`, and the arguments of a simulation travel in its file name (`[CS_...[CA_...`), which `Table`
  parses back (`main.py:610-624`, `1533`).
- **DES-04 (D) — The disagreement fixed, not the five definitions (7.7). One parameter, five definitions:** `sim/ems/inputs.py`, `params_dicts.py`, `parameters.py` (75
  classes of about 52 lines for 488 lines of code), `funcs_for_besos/*`, `gui/forms.py:283`. The valid
  categories and comfort modes of each standard are in four places, and `sim/ems/setast.py:50,55` disagrees with
  the other two for standards 6 and 11.
- **DES-05 (D) `SETPOINT_LINES`:** 99 keys and 2,833 lines of Erl for 76 distinct bodies and 38 shapes; each
  coefficient is written 10 to 48 times. Standards 1, 2, 3, 7 to 12, 15, 16, 21 and 23 would fit
  `ComfortStandardDefinition` with five additions (named in the report of the reader).
- **DES-06 (D) — The version is checked (7.18); replacing besos is the author's plan. besos:** nine patches, global to the process, without a check of its version; about 25 symbols
  and 1.3k of its 5.9k lines are used. Estimate for [R-06]: two to three weeks.
- **DES-07 (D) Hooks:** four hooks on two engines, and `air_speed` is the relative speed in one and that of the
  zone in another (`comfort_hooks.py:538`, `3232`).
- **DES-08 (M, D) — The placeholders written (7.18); the history in the docstrings left. Docstrings carry the history of the project** ("finding E4-1 of the review", dates, decisions)
  in 13 modules; `parametric_and_optimisation/main.py` has 323 placeholder lines ("Argument used by `X`.").
- **DES-09 (D) — Fixed (7.6).** EnergyPlus is located in three ways (`energyplus.py:70`, `utils/versions.py:90`,
  `utils/outputs.py:441`); the patches of eppy are skipped without a message with another eppy (`accis.py:273`).
- **Split plans** for `Table.__init__` (12 steps) and for `parametric_and_optimisation/main.py` (8 steps, each a
  move) were written by the readers; they are in section 5.

### 3.4 Performance

- **PERF-01 (D)** The hooks invert their index by bisection, 8 to 13 evaluations for each zone and timestep
  (`comfort_hooks.py:494`). A warm start from the setpoint of the previous timestep, one compiled function for
  all the zones, or a table filled as it is used, would give about ten times.
- **PERF-02 (D, measured on synthetic tables) — Fixed (7.3, 7.12).** `Table`: a loop over the rows that changes nothing with pandas 3
  (`main.py:1590`, 1.5 s for each simulation-year); `.agg('['.join, axis=1)` in every figure; every column is
  read before the unwanted ones are dropped (`762`).
- **PERF-03 (D) — The writing fixed; the three parses left (7.15).** `AddAccis` parses each input IDF three times and writes the whole model for each output;
  `getobject` is linear and is called inside the loops over zones and windows.
- **PERF-04 (M) — A measurement, nothing to fix.** `import accim` and `import accim.sim` load nothing; `from accim.sim import accis`, 0.8 s;
  `import accim.parametric_and_optimisation`, 4.2 s and 2,855 modules (besos).
- **PERF-05 (D)** 5 to 8 MB for each annual simulation of a parametric study, with nothing removed by default.

### 3.5 Packaging, tests and continuous integration

- **PKG-01 (R) — Fixed but for the version (7.8).** No `pyproject.toml`; `setup.py` imports accim; `__version__` is still `'1.1.0'` on master, whose
  metadata are no longer those of 1.1.0 (`1.2.0.dev0` would say so); the only classifier of operating system is
  Windows, and none of Python version.
- **PKG-02 (D) — Left to the author; with Python 3.9 the tests without EnergyPlus pass but for one, fixed (7.20).** `python_requires='>=3.9'` is not tested: the suite runs on 3.14, and on 3.9 and 3.10 pip installs
  pandas 2.x. `pip install accim[comfort]` installs nothing there, without a message.
- **PKG-03 (D) — `requests` declared; the rest is not a defect (7.8).** Every user installs 128 distributions (688 MB); 51 (258 MB) are enough without the parametric
  module. `datapackage` is imported by no file; `requests` is imported and not declared; besos has no version.
- **PKG-04 (M) — Changed, not seen to build there (7.8).** Read the Docs builds with Python 3.9 and `numpy<2.0.0`: pip reports "salib 1.5.2 requires
  numpy>=2.0, but you have numpy 1.26.4" and the build passes (47 warnings) because SALib is imported inside
  functions.
- **PKG-05 (D) — Left to the author (the panel of Read the Docs).** The default documentation is that of master under the title of 1.1.0; `stable` is off.
- **TEST-01 (M) — Fixed; the workflow ran on GitHub with pull request 13 (7.8, 7.20).** No workflow in the repository. pytest collects 2,589 tests from `tests/core` and
  `tests/parametric_and_optimisation`; the eleven numbered files (82 tests) are left out by their names, by
  design; there is no marker to leave out the slow ones.
- **TEST-02 (D) — Fixed (7.8).** `pytest` alone, at the root, stops with five collection errors (the workflow scripts run at
  import); `tests/parametric_and_optimisation/pytest.ini` has the section header of `setup.cfg`.
- **TEST-03 (D) — The literal paths fixed (7.14); the rest is by design.** 23 files look for `C:/EnergyPlusV...` literally (the 8 failures of the Linux run); 315
  `monkeypatch.setattr` and 16 patches of `main._run_single_evaluation_worker` tie the tests to the layout of
  `main.py`; three tests parse `install_requires` out of `setup.py`.
- **TEST-04 (M) — Fixed: tests that simulate (7.1, 7.12).** The fixtures of `Table` are the CSV files of 2023, which is why RES-01 fails no test.
- The proposal of a CI (jobs, triggers, what to change first) is in section 5.

### 3.6 Documentation, process and repository

- **DOC-01 (M) — Fixed: a tested script in the README (7.8).** The example of the quick tutorial works as written (10 IDFs in 7.3 s, 599 lines printed). The
  README has no example that runs: its "longer version" is a template with types. No page goes from an IDF to a
  result in one script.
- **DOC-02 (M, D) — Left to the author.** `4_detailed use.md` is one page of 433 KB (65,100 words); `CHANGELOG.md` has 212 KB under
  `[Unreleased]`, with bullets of 1,400 characters on average; the API reference is 104 `automodule` pages.
- **DOC-03 (D) — Fixed (7.8).** `README.md:120` says comfort standards 0 to 23 (there is a 24); its table of notebooks lacks two.
- **DOC-04 (M) — The files added (7.8, 7.14); the settings of GitHub are the author's.** GitHub: no issue ever opened, no branch protection, community profile 42 % (no CONTRIBUTING,
  CITATION.cff, templates).
- **PROC-01 (D) — Left to the author.** Each change is written in five or six files: the last 30 commits carry 1.01 MB of log text for
  0.61 MB of code and 0.80 MB of tests.
- **PROC-02 (D) — Left to the author.** `.github/copilot-instructions.md` sends the assistants to `AGENTS_v2.md`, which is a generic
  guide to building LLM agents; both maintainer guides are dated with accim 0.8.2.
- **REPO-01 (M) — Left to the author.** The history weighs 4.35 GB (old `dist/*.tar.gz`, 3.1 GB uncompressed; simulation results,
  2.2 GB) for 165 MB at HEAD.
- **REPO-02 (D) — Left to the author.** 44.4 MB of exact duplicates in the tree (26 %); 54 tracked paths with spaces; `accim/misc`,
  `to_be_hold/`, two `reinstall_*.bat` and `README.rst` are not used.
- **REPO-03 (D) — Left to the author.** The public repository holds summaries of private correspondence, the design of a study not yet
  published and personal paths, in `notes/`, `DEVLOG.md`, `TODO.md` and one page of the manual. The author judges
  what stays.

## 4. What is done well, to keep

- The lazy imports (`import accim` loads nothing), the frozen dataclasses of the arguments, and the errors that
  give the value and the valid choices in the modules written for 1.x.
- `accim.sim.ems.inputs` as the only path to read and write the inputs; `erl.py`, with which the tests run the
  generated EMS code without EnergyPlus; the golden master of the output IDFs.
- The newer modules of `accim/data/postprocessing` (`long_term_discomfort`, `indoor_adaptation`,
  `setpoint_hours`) and `accim.utils.outputs.read_csv_outputs`: pure functions, units and environments read
  from the headers. They are the model for the rest of `accim/data`.
- The checkpoints of the parametric runs (atomic writes, digests of the IDF and EPW files), `_pareto.py`,
  `mn_filter.py`, `sampling_plans.py`.
- The notebook pipeline of the documentation (sources without outputs, executed copies made by scripts; 27 of 27
  with the same code, no errors, no personal paths), and no broken link among 92 links and 223 references.
- The tests: no network, seeded random numbers, `tmp_path`, optional dependencies skipped.

## 5. Proposals written during the review

- **`accim/data` with another way of use** (the author accepted that it changes):
  - No `input()` and no working folder in the library: paths in, tables and figures out, errors raised before
    any file is read. The questions stay in a thin layer for the console and the GUI.
  - One reader of the results (`read_csv_outputs` extended): header parsed once into a catalogue (key, variable,
    unit, frequency), dates as datetimes, environments explicit. The unit decides the aggregation (sum for J,
    mean for W, C, % and ach) and the conversion (W to Wh by the hours of the row).
  - The arguments of each simulation from a small file written beside the IDF, and from its name only as a
    fallback; the floor areas from the `eio` file or the geometry.
  - `Table` as a thin adapter over those functions for one version, so that the golden tables of
    `tests/core/golden/table` keep pinning the numbers while the code moves.
  - EPW files: `plan_epw_names(paths)` (no files written, no questions; one geocoder, with a cache by
    coordinates and the pause of Nominatim), `apply_epw_names(plan, output_dir=...)`, and `morph_epws` on copies
    in a temporary folder, returning the paths that it wrote.
- **Split of `Table.__init__`** (by today's lines): validate (545-605, 1115, 1533, 1589); find the CSV files
  (667-693); read one simulation (754-823); aggregate (826-924); concatenate and check the rows (925-1030); the
  map of zones (1110-1240); totals (1243-1405); units (1409-1513); the fields of the simulation (1516-1570);
  dates (1572-1630); order and names (1724-1890); varying columns (1901-1959); indicators (1976-1987).
- **Split of `parametric_and_optimisation/main.py`**, each step a move with a re-export: `comparison.py`
  (669-3137), `csv_filter.py` (13381-13865), `checkpoints.py` (8678-9298), `idf_outputs.py`, `hourly.py`
  (11929-13379), `categories.py`, `summary.py`, `preflight.py`, `sampling.py`, `worker.py`; then merge the twin
  methods. Before it: a test of the names that other files import from `main`.
- **CI**: on each push, a lint of the syntax errors, the tests without EnergyPlus on Windows and Linux with the
  lowest and the highest Python, the build of both distributions with an install in a clean environment, and
  the documentation; nightly, the tests with EnergyPlus 25.1 to 26.2 on Windows. First: a root pytest
  configuration with `testpaths` and markers, and one helper to find EnergyPlus in the tests.
- **Tracking files** ([R-02]): one log for each change (`DEVLOG.md`, 15 lines an entry), the CHANGELOG written
  at the release, the files cut at each tag into an archive, and budgets checked by a test.

## 6. Not covered

- **Not run**: the numbered integration tests, the full-workflow scripts, a build of the distributions, the
  Sphinx build, the GUI, the notebooks, the hooks in EnergyPlus, Java and the Future Weather Generator, the
  network of `rename_epw_files`.
- **The test run of the review** (`tests/core` and `tests/parametric_and_optimisation` at `e5fbd295`, Python 3.14,
  pandas 3.1.2, matplotlib 3.11.2, pythermalcomfort 4.9.1): 2,575 passed, 9 failed and 5 skipped in 5 h 23 min
  (about 3 h of them lost to the runaway processes of ROB-01, which ran beside it). The 9 failures do not come
  from accim's results but from the versions of its dependencies, where the tests take warnings as errors:
  2 of `test_set_function.py` (the `DeprecationWarning` of `limit_inputs`, ROB-09); 1 of
  `test_outputs_with_schedule.py` (pandas 3.1 deprecates `inplace=True`, which `accim.utils.outputs.read_csv_outputs`
  used: 15 uses in the package); 6 of `test_plotting_parametric_new_methods.py` (matplotlib 3.11 leaves a closed
  figure without the canvas of its backend, and the test asked that canvas for a renderer). Section 7.2.
- **Not read**: `parametric_and_optimisation/main.py` 794-3137, 3762-3800, 3938-4187, 4451-5439, 5489-5561,
  5771-5805, 5960-6487, 7483-7532, 7836-8436, 9738-9907, 11628-11707, 13213-13460, 13651-13865; about 70 % of
  `parameters.py`, 75 % of `plotting.py`, 65 % of `hourly_plotting.py`, half of `analysis.py`;
  `utils/ems_code.py`; the bodies of most tests (the GUI was read in full after the review, section 7.11);
  `4_detailed use.md` after its line 60, and the parametric pages, against the code.
  *Since 2026-12-29* they are read, but for `main.py` and what 7.33 lists as not covered: the figures (7.34), the other
  modules of the parametric one and its page (7.33), `ems_code.py` (7.36), and the user guide (7.32).
- **Not checked**: the equations of the comfort standards against their sources (RES-15 is a doubt, not a
  finding); EnergyPlus 22.x to 24.x for RES-01; macOS and Linux; paths longer than 260 characters; the
  consequences in EnergyPlus of the findings marked D in 3.1 and 3.2.
- The findings marked **D** rest on one reading each. Before fixing one, read its lines again.

## 7. Fixes after the review

Committed on 2026-12-23 in the branch `claude/review-fixes-2026-12-22`, on `e5fbd295`, in one commit for each
area and one for these notes, and merged into master the same day by pull request 13 (merge commit `59e7b40f`).
The series was tested as a whole at its end (7.9), in mirrors of the working tree on another drive, not commit by
commit, so an intermediate commit may not pass the tests of the others:

| Commit | Area | Sections |
|---|---|---|
| `439cb47b` | `accim/sim` and the golden master | 7.1, 7.5, 7.15, 7.17 |
| `e697bbe4` | `accim/data`: `Table` and the EPW files | 7.1, 7.3, 7.4, 7.12, 7.13, 7.16 |
| `e92bd609` | `accim/run`, `accim/utils`, the API backend | 7.2, 7.6, 7.13, 7.16 |
| `945ba7af` | `accim/parametric_and_optimisation` | 7.2, 7.7, 7.18 |
| `68dbbe1a` | `accim/gui` | 7.11, 7.13 |
| `af7eea05` | packaging, the workflow, the tests that looked for `C:/` | 7.8, 7.14 |
| `4fb66bfa` | the documentation and the pages of the notebooks | 7.8, 7.19 |
| `b7849f82` | `CHANGELOG.md` and `notes/` | all |

### 7.1 RES-01, the floor area and the air volume (2026-12-22)

- **Cause** (see RES-01): a division by 2 that made up for a summed output with 2 timesteps per hour, kept when
  the output became an average. Found with the history of the repository: the 590 CSV files with the column that
  were ever committed (full area until December 2022, half from May 2023 on, with the same EMS line), the code
  at nine dates, and the two commits named in RES-01. No EnergyPlus version is involved, so the experiment with
  22.x to 24.x that the review asked for is not needed.
- **Fix**: `accim/sim/ems/program_lines.py` (`SET_GEO_VAR` without the division); the golden master of the output
  IDFs written again (31 of its 33 files, 1,824 lines, all of them the two lines of `SetGeoVar<zone>`; checked
  line by line).
- **Earlier results**: the new module `accim/data/postprocessing/zone_geometry.py` reads the table
  `Zone Information` of an `eio` file and finds whether the CSV file of a simulation holds the halves, from its
  `eio` file or else from the text of its IDF. `Table` uses it for each CSV file, multiplies the halved outputs by
  2 with one warning that names the files, and keeps what it found in `geometry_checks`;
  `Table(halved_floor_areas=True)` is for the CSV files that have neither file beside them.
  `accim.run.remove_files()` keeps the `.eio` files.
- **Tests**: `tests/core/test_zone_geometry.py` (38 tests: the programs run with the rules of the EMS, the `eio`
  reader, the IDF text, the check with and without each file, `Table`, and one simulation of the sample model
  with EnergyPlus 25.1 whose outputs at four frequencies are compared with the `eio` file);
  `tests/core/test_run_removefiles.py` changed for the `.eio` files.
- **Not affected**: the energy in kWh or Wh, and `accim.parametric_and_optimisation`, which takes the floor area
  from the floors of the IDF (`analysis.py`, `_sum_floor_area`).
- **Left to do**: the executed copies of the notebooks that show energy per floor area from simulations of accim
  0.5.0 or later (`full_example_IBPSA`, `research_paper_case_study`) show twice the real values until they are
  executed again; the relative comparisons in them (savings in %) do not change.

### 7.2 The failures of the test run of the review (2026-12-22)

- pandas 3.1: `inplace=True` removed from `accim/utils/outputs.py` (three uses) and from
  `accim/parametric_and_optimisation/analysis.py` (`_convert_energy_columns`, which keeps renaming in place);
  those of `accim/data/postprocessing/main.py` go with the redesign of `Table`.
- matplotlib 3.11: `tests/parametric_and_optimisation/test_plotting_parametric_new_methods.py` gives the closed
  figure an Agg canvas before measuring its texts.
- ROB-09 (`limit_inputs`): with the fixes of `accim/run` (section 7.3, when written).

### 7.3 `Table` (2026-12-22)

- **Structure** (DES-01, the split of section 5): `Table.__init__` went from 1,478 lines to about 200 that call
  stages. `accim/data/postprocessing/simulation_csv.py` (new) finds the CSV files, reads the fields of their
  names, and gives the rows of one frequency of a file with the hours that each row lasts, and aggregates them;
  `accim/data/postprocessing/table_stages.py` (new) has the zones and the names of the columns (the helpers that
  were at the top of `main.py`, moved as they were), the totals of each zone, the values of the blocks and of the
  building, the units and the names. `main.py` went from 4,550 to about 3,050 lines. The golden tables of the
  sample results are the same column by column except the four columns of the air changes per hour.
- **Fixed**: RES-02 (the outputs in W times the hours of each row, at any frequency of the files), RES-04 (the
  sizing periods left out, told apart with the `eio` file or, without it, as the environments of one day that are
  not the last one; `sizing_periods=True` keeps them), RES-05 (the intensive units and the schedule values are
  averaged; the electricity of the whole building is divided by the floor area whatever `level` is; **not** changed:
  the sums over the zones still give 0 where every output is missing), RES-03 (`wrangled_table(reshaping='unstack')`
  finds the columns by value column and category), RES-17 (`time_plot` reads month/day), RES-18 (the names of the
  EPW files are read as far as they can be), ROB-02 for `Table` (no `input()` is left in `main.py`: 24 calls became
  errors that name the valid choices, or defaults), PERF-02 in part (the loop over the rows of the dates is gone).
- **New arguments**: `path` (the folder of the CSV files), `sizing_periods`, `verbose`, `halved_floor_areas`;
  `idf_path=None` takes the IDF beside the first CSV file; the figures return their figure and take `show` and
  `figname=None`.
- **Tests**: `tests/core/test_simulation_csv.py` (34), `tests/core/test_table_arguments.py` (28),
  `tests/core/test_table_pivot.py` (three tests rewritten for the errors that replace the questions, one new for
  RES-03). With the other tests of `Table`, of the indicators and of the GUI: 477 passed.
- **Left**: the arguments of each simulation still come from the name of its CSV file (DES-03); the floor areas of
  the simulations without the EMS outputs (the setpoints based on the PMV) are not taken from the `eio` file yet;
  the plotting methods (1,750 lines) were changed only where they asked questions, saved or read dates.

### 7.4 The EPW files: names and morphing (2026-12-22, delegated and checked)

- Written by a delegated worker with the design of section 5; the signing reviewer read the new module in full,
  the new `rename_epw_files` and the file operations of `morph_epws`, and ran its tests in another mirror
  (155 passed, 4 skipped for lack of Java and pyfwg; **the real Future Weather Generator was not run**).
- `accim/data/epw_names.py` (new): `plan_epw_names()` (no files written, no questions; the location from the
  values given, the coordinates through a geocoder that is an argument, the `LOCATION` line or the file name; one
  request for each place, one a second at most; the errors of the network are notes) and `apply_epw_names()`
  (everything checked before any file is written, copies staged under temporary names, originals deleted only when
  asked and after every copy). `rename_epw_files` is a function over them (it was a class of one constructor of 428
  lines), asks only for the two confirmations that are not given, and takes `amendments` and `exclusions` where
  it asked. The three `give_address*` classes are one function.
- `morph_epws` works on copies in a temporary folder that it removes in a `finally`, moves and deletes nothing of
  the user, takes `output_dir` and returns the paths written.
- The GUI calls the new functions and answers no questions (`RENAME_EPWS_ANSWERS` is gone).
- `split_epw_name` reads back the names that both write, also the future files of an EPW already renamed
  (`Spain_Seville_Present_ssp245_2050`), with a test for each.
- **Left**: the pages and notebooks that show the questions of `rename_epw_files` (`using_rename_epw_files`,
  `full_example_IBPSA`, `research_paper_case_study`, their scripted answers in `docs/prepare_howto_notebooks.py`,
  sections 4.5 and 4.5.1 of the detailed use, the migration guide) and `api/accim.data.rst`.

### 7.5 The generation of the models, `accim/sim` (2026-12-22)

- ROB-05: `accim.sim.generation.check_combinations()` raises when the arguments give no output IDF and warns of
  the comfort standards left without any, with the categories and comfort modes that each has (`valid_values()`).
- ROB-04: `accim.sim.accis.save_models_with_their_bytes()` makes eppy save with the encoding with which it reads
  (ISO-8859-2), so the names that are not ASCII keep the bytes of the file read, in UTF-8 or in the code page of
  Windows; it applies to every model that eppy saves in the session. `tests/core/test_model_encoding.py`
  (9 passed; one simulates the design days of a model in UTF-8 with EnergyPlus 25.1).
- ROB-14: `load_idf` refuses a version that is not that of the `Version` object of the file.
- RES-12: `setpoint_type='pmv'` with `ex_ac` or `ex_mm` is a `ValueError`. Read again before fixing: only
  `accim/sim/hvac/vrf.py` adds the Fanger thermostats.
- **RES-13 left**: the strict rounding of the cooling setpoints is a recorded decision (`notes/decisions.md`, and
  finding B5 of the review of 1.2.0, which kept the IDFs of 1.1.0 and fixed only the limits); making a cooling
  setpoint that is already on the grid keep its value would change every output IDF and the last digits of the
  results. The author decides.
- Tests: `test_generation.py` (3 new), `test_addaccis_arguments.py` (2 new), `test_load_idf_versions.py` (1 new),
  `test_model_encoding.py` (new); with `test_energyplus_versions.py`, 99 passed.
- **Not done** of 3.1 and 3.2 for `accim/sim`: RES-14, RES-15 (they need simulations or the texts of the standards),
  RES-16, ROB-11, ROB-13, ROB-15, ROB-16 (findings of one delegated reading, not read again).

### 7.6 Running the simulations: `accim/run` and the utilities (2026-12-22, delegated and checked)

- Written by a delegated worker; the signing reviewer read the new runner and the new `run_ep`, added the warning
  of the simulations without a CSV file, and ran the tests again in another mirror (the result is in 7.9).
- ROB-01: with the default backend, threads launch EnergyPlus as subprocesses (`accim/run/_simulations.py`, new),
  each in a temporary folder of its own with its copy of the model; no other Python process is started. A test runs
  a script without the `__main__` guard as a subprocess, with a timeout. With `backend='api'`, such a script gets an
  error that explains it. A simulation that fails does not stop the others; `multi_runs` is no longer made.
- ROB-02 for `run_ep`: only the confirmation is asked. ROB-10 and DES-09: one way to find EnergyPlus
  (`find_energyplus`) in `run_ep`, `utils/versions.py` and `utils/outputs.py`. ROB-09: `limit_inputs` is given only
  to the versions of pythermalcomfort whose default needs it (the same SET with 4.8.1 and 4.9.1 in one check).
  ROB-08: `read_eso_using_readvarseso` works in a temporary folder. ROB-17: `verify_accim_simulation` says when it
  compared nothing. ROB-12: a process of the API backend that crashes fails only its simulation.
- ROB-07, the rest: `print_available_outputs_mod` removes only what its test simulation wrote in a folder that
  was there before.
- **Found and left**: with an accent in the path of the working folder, EnergyPlus 25.1 ends with exit code 0 and
  ReadVarsESO writes no CSV file (plain EnergyPlus does the same); `run_ep` now warns of the simulations that end
  without their CSV file. `limit_inputs=False` is still in three test files (`test_comfort_hooks.py`,
  `test_pierce_set.py`, `test_sun2026_set.py`), which will fail when pythermalcomfort removes the argument.

### 7.7 The parametric module (2026-12-22, delegated and checked)

- Written by a delegated worker, who confirmed each finding with a failing test first (57 of its 60 new tests fail
  with the code of `e5fbd295`); the signing reviewer read the new full factorial plan, the change of the options
  and the multipliers of the floor area, and ran the whole folder again (7.9).
- Fixed: RES-07 (the options are simulated with the value given), RES-08 (`sampling_full_factorial` includes both
  ends of each range; `level` of 2 or more), RES-09, RES-10 (five parts), RES-11, RES-06, RES-19 (for the hourly
  tables; `compute_hourly_indicators` reading CSV files still assumes 1 January), RES-20 (the robustness analysis
  uses the model of each solution; the floor area counts the multipliers; the pooled sensitivity plans warn),
  RES-21, ROB-06 (the failures are recorded in `simulation_error`; `stop_at_first_failure`), ROB-07 for the
  module, ROB-18 (three parts).
- DES-04, read again and confirmed: `get_valid_param_combinations()` gave as valid the comfort modes 0 and 1 of
  CHN Yang (6) and 0 of IND Dhaka (11), which have no setpoint lines (EnergyPlus stops in the first timestep);
  it now keeps the comfort modes with setpoints, and a test compares it with `accim.sim.generation.valid_values()`
  for the comfort standards 1 to 23. `MODULAR_COMFORT_MODES` of `sim/ems/setast.py` still lists them, so that the
  EMS text of the models does not change (their branches set no setpoint).
- **Not covered**: a worker process of platypus that dies still stops an optimisation, and so does a parallel
  batch whose pool keeps dying; `get_output_df` still ignores new filters when an hourly table of the same results
  exists; a failure that depends on the order of two test files (`10_test_outputs_preflight.py` before
  `test_outputs_with_schedule.py`) was there before.
- **Behaviour that changes results**: the full factorial plans, the kWh/m2 of the models with zone multipliers
  (they go down), the sums of hours that were averaged, and what `minimize_outputs=None` optimises.

### 7.8 Packaging, tests and continuous integration (2026-12-22)

- `pyproject.toml` (new): the build system (setuptools) and the configuration of pytest (`testpaths`), so that
  `pytest` alone at the root runs `tests/core` and `tests/parametric_and_optimisation` (TEST-02: 2,861 tests
  collected, no collection error). The metadata stay in `setup.py`, which three tests read; it no longer imports
  accim (the version is read from `accim/__init__.py`), so an isolated build works: a wheel was built with
  `pip wheel` on drive C (119 files, 4.5 MB, no tests and no sample files in it).
- `tests/conftest.py` (new): the marker `energyplus`, given to every test whose `skipif` names EnergyPlus;
  `pytest -m "not energyplus"` runs the 2,356 tests that need no installation (TEST-01).
  `tests/parametric_and_optimisation/pytest.ini`, whose section header was not that of pytest, is removed.
- `.github/workflows/tests.yml` (new): the build of the distribution and its install in a clean environment, and
  the tests without EnergyPlus on Windows with Python 3.14 (required) and on Linux with 3.12 and Windows with 3.9
  (informative). **It has not run on GitHub**: it will run at the first push.
- `setup.py`: `requests` declared (PKG-03). `datapackage` stays: accim does not import it, but besos needs it
  (`ROADMAP.md`, R-06), so that part of PKG-03 was not a defect.
- `CITATION.cff` (new, from the citation section of the README) and `README.md` (the comfort standards go to 24:
  DOC-03).
- PKG-04: `.readthedocs.yaml` asks for Python 3.12 (it was 3.9, where pip left the environment in conflict: SALib
  1.5.2 needs NumPy 2), and `docs/requirements.txt` has only the packages of Sphinx (its old pins, `numpy<2` and
  `matplotlib<=3.7`, contradicted `setup.py`). **Not seen to build on Read the Docs**; a local build with the same
  packages is in 7.9.
- **Left to the author**: the version on master (`1.1.0`), the classifiers of operating system and Python, the
  minimum Python (PKG-01, PKG-02), the versions that Read the Docs shows (PKG-05), the guides for assistants (PROC-02), the rewrite of the history
  (REPO-01), the unused files (REPO-02) and what of `notes/` stays public (REPO-03).

### 7.9 The whole suite on the final tree, and the builds (2026-12-23)

- **Before the fixes** (`e5fbd295`, section 6): 2,575 passed, 9 failed, 5 skipped.
- **The final tree** (a mirror of the working tree made at 03:39 of 2026-12-23, after the last change of the
  workers; Python 3.14.11, pandas 3.1.2, NumPy 2.5.5, matplotlib 3.11.2, pythermalcomfort 4.9.1, eppy 0.6.7,
  numba 0.68.1; EnergyPlus 9.4, 9.6, 25.1, 25.2, 26.1 and 26.2 installed): 3,232 tests are collected, 2,355 of `tests/core` and 877 of
  `tests/parametric_and_optimisation`; 547 of them need an EnergyPlus installation (the marker `energyplus`).
  - `tests/parametric_and_optimisation`, in two processes: **877 passed** (33 min).
  - `tests/core`, in four processes (1 h 21 min): 818 passed and 1 failed; 453 passed and 1 skipped; 567 passed;
    and 281 passed in the fourth, which then ended with an access violation of Windows inside the function that
    numba compiles in `test_pierce_set.py::test_the_term_of_the_activity_of_the_convective_coefficient_is_the_difference`
    (the test compiles a copy of the two-node model of pythermalcomfort; the file was not changed). That file,
    run alone three times, passed each time (6 tests), so the crash is not reproducible, and the 15 files that the
    process had left were run after it: 256 passed and 1 skipped, with the two below.
    (Corrected on 2026-12-23: the crash is reproducible and is not of that file. `test_missing_hook.py`, in the same
    process, simulated with the API inside the process of pytest in a test of these fixes; that test now simulates in
    a process of its own: `DEVLOG.md`, the entry of that day.)
  - The one failure was of these changes: `test_printed_messages.py` asks that every text that accim prints can be
    written in the code page of Windows, and a new message had a letter that cp1252 lacks. Fixed, and run again
    with `test_model_encoding.py`, which reads that message.
  - **In all: 3,230 passed and 2 skipped** (one needs eppy 0.5.69; one is a name that cp1252 cannot write), none
    failed, with one test run again after its fix and one crash of the interpreter that did not happen again.
  - Each process had its share of the files, so the order in which the files share an interpreter was not that of
    one run of the whole folder: `pytest` alone at the root was last run whole before these fixes.
- **The run without EnergyPlus** (`-m "not energyplus"`, what the workflow of GitHub runs), on the tree of 22:20
  of 2026-12-22: 2,352 passed and 4 skipped in 49 min. It was not repeated on the final tree as such: its tests
  are among those above.
- **The wheel**: built from the final tree in an isolated environment (`pip wheel . --no-deps`): 131 files, with
  the 14 new modules, without tests or sample files.
- **The documentation**: Sphinx 9.2.0 builds it from the final tree, with the 26 pages of the notebooks executed
  again (7.19), without errors; its 52 warnings are all of the format of docstrings (41 were known in October
  2026), none of a page, a link or a table of contents.
- **Not run**: the build on Read the Docs, which runs with the push to master; the tests with EnergyPlus on Linux,
  and any test on macOS (the workflow of GitHub, and with it the tests without EnergyPlus on Linux, ran on
  2026-12-23: 7.20); the eleven numbered test files of the parametric module (two workers ran 01 to 04, 06, 10
  and 11: 75 passed); the real Future Weather Generator. The requests to OpenStreetMap were made once, by the
  notebook of 7.19.

### 7.10 The comfort standards against their sources (2026-12-22, delegated; no code changed)

- A delegated reader built, from the code, the table of what accim implements for the comfort standards 0 to 22,
  and looked for each published model; the result, item by item and with the kind of evidence of each one (the
  source itself, a second-hand quotation, or only the extract of a search result), is
  `notes/comfort-standards-check-2026-12-22.md`. Most publishers refused automated reading: only Manu et al. 2016
  (7, 8), Pérez-Fargallo et al. 2018 (21) and the thesis of Rupp (15, 16) were read at their source.
- **Differences that it reports, for the author to judge with the texts**: GB/T 50785 (4, 5): the limits of 18/28
  and 16/30 °C are of the indoor operative temperature, and accim applies them to the outdoor mean, with a 30-day
  mean where the standard has a 7-day weighted one (with the weather of Seville, the cooling setpoint of comfort
  standard 4 goes above those limits for some 3,000 hours); CHL Pérez-Fargallo (21): the table of the paper ends at
  an outdoor mean of 12 °C and accim uses 20, and the paper has another line below 6.5 °C; JPN Rijal (3) and BRA
  Rupp (15, 16): the outdoor metric; AUS (13, 14): the static heating setpoint until noon where the code says
  midnight; ESP CTE (0): the hours and the months of the setpoints.
- Nothing of this was changed: the equations of the models are the author's, the evidence for several is
  second-hand, and each change would alter the results of the studies made with them. The note lists what to read
  first.

### 7.11 The graphical user interface (2026-12-22, delegated and checked)

- A delegated worker read `accim/gui/app.py` (2,668 lines), `forms.py` (2,147), `tasks.py`, `__init__.py` and
  `__main__.py` in full, against the present code of what they call, so the GUI is no longer "partial" in the
  coverage of section 2. The signing reviewer read the code that ends the processes of a stopped task: it takes
  only the descendants of the process of the window (EnergyPlus, its programs and Python) that were not there
  before the task.
- ROB-20, measured before fixing: closing the window did not stop the simulations (with the default backend, the
  four simulations of the test still ran without a window). Closing now asks, and a yes stops the task and its
  simulations.
- Also fixed: errors that left the window busy or deaf to later tasks, or that went only to the console; dialogs
  taller than the screen; the simulations that fail without an error are told in a dialog; the selection of the
  files of the lists is kept after each task; `pmv` with the existing HVAC systems and arguments without output
  IDFs are refused in the form with what is valid. New fields: `block_zone_hierarchy`, `halved_floor_areas` and
  `sizing_periods` of `Table`; `output_dir` and `overwrite` of the renaming. `FIGURE_ANSWERS` is gone.
- Tests: `tests/core/test_gui.py` (17 new functions) and `tests/core/test_table_figures.py`: 206 passed in the
  mirror of the worker; 26 of the 28 new or extended tests fail with the GUI of `e5fbd295`.
- **Found and left**: the `\r` of the progress bars of tqdm is not interpreted in the log (`app.py`, near 2644);
  the mouse wheel does not scroll on Linux (`app.py:161`); with `pmv`, the disabled fields of the form are still
  parsed; the question of the tab of the ACCIS does not say when existing output IDFs would be overwritten;
  closing during a simulation of the API backend can leave `accim_api_*` folders in the temporary folder; the new
  fields were not looked at on screen.

### 7.12 `Table`, the parts left in 7.3 (2026-12-22, delegated and checked)

- The floor areas and air volumes that a simulation does not report (the setpoints based on the PMV, the
  simplified outputs) come from its `eio` file, for the occupied zones with outputs in the file
  (`zone_geometry.add_missing_geometry`); the zones come from the IDF beside the CSV file or from the model of
  `idf_path`. One test simulates the simplified outputs and the aPMV setpoints with EnergyPlus 25.1.
- RES-05, the rest: every sum over zones uses `min_count=1` (no value, not 0, when all its outputs are missing).
- PERF-02, the rest: the joins of several variables are vectorised (3.9 s to 0.015 s for three columns and 35,040
  rows, identical result); the columns are chosen from the header and read with `usecols` only when they are less
  than about a third of the file (with more, `usecols` was slower than reading everything: 0.43 s to 0.31 s for a
  file of 388 columns, no gain for the 100 columns of a standard simulation).
- The schedules of the setpoints are standard outputs again: `'_Sch'` of the list (since `d4cae994`, accim 0.2.5)
  never matched the capitals of EnergyPlus. The golden tables gained four columns (111 to 115), and no other
  column changed.
- Tests: 322 passed in the mirror of the signing reviewer (the tests of `Table`, of the indicators and of the
  figures of the GUI), after making two figure tests independent of the figures that other tests leave open.
- DES-03 stays open, with a proposal: `AddAccis` would write `<output IDF>.accim.json` beside each output IDF (the
  version, the typed fields of the combination, the other arguments that the names cannot hold, the zone of each
  EMS suffix and a hash of the IDF), and `Table` would read it, with the names as a fallback.

### 7.13 An independent review of the changes of 7.4 and 7.6, and its fixes (2026-12-22)

A reviewer that had not written the code, and was told only what the changes were meant to do, tested
`accim/run`, `accim/utils`, `accim/sim/energyplus_api` and the EPW modules as they stood at 23:00 (its scripts
are not in the repository). It reported eight groups of defects, several of them regressions against `e5fbd295`;
each went back to the worker that had written the code, with the instruction of a test that fails without the fix.

- **EPW files** (fixed; 127 passed and 4 skipped in the mirror of the signing reviewer):
  `apply_epw_names(overwrite=True, delete_originals=True)` could delete the copy that it had just written when
  `output_dir` was the folder of the EPW files written in another way (a junction, a mapped drive), because the
  paths were compared as text; the files are compared now (`os.path.samefile`, and the identity of the folder for
  the files that do not exist yet), also in `morph_epws`. The country of the new names is written in ASCII
  (`Turkiye`, `Cote-d'Ivoire`): EnergyPlus writes no CSV file for a simulation whose EPW has a name that is not
  ASCII.
- **Running the simulations** (fixed by the worker of 7.6; each fix undone in turn makes a test fail, except
  ending only the direct process, which the job object covers):
  - with an accent in the temporary folder of the system (a user name such as `José García`), no simulation wrote
    its CSV file: the copies of the models were there, and ReadVarsESO does not find `in.rvi` in such a path (a
    regression of 7.6; before, they were in `multi_runs`, in the working folder). They are in a folder of the
    working folder that the call makes and removes. An accent in the working folder itself, or in the name of a
    file, still gives no CSV file (EnergyPlus's own limit), with the warning;
  - EnergyPlus ran detached from the console and only `energyplus.exe` was ended: closing the console left the
    simulations running without a window, Ctrl+C with `processes=0` was raised when the simulation ended (54 s for
    6 s), and ReadVarsESO went on after an interruption. The subprocesses are in a job object of Windows that the
    system ends with Python (`accim/run/_process_tree.py`, new; a session of their own and `killpg` elsewhere,
    **not tried on Linux nor macOS**), their output goes to a file, and `processes=0` runs in a thread;
  - `read_eso_using_readvarseso` returned 255 columns at most (ReadVarsESO without `unlimited`; it was so at
    `e5fbd295` too), and `verify_accim_simulation` then skipped checks and said "All checks passed";
  - a process of the API backend that crashed left its folder, with the `.err` file, in the temporary folder; a
    simulation that failed kept the CSV files of an earlier run; the IDD was set before EnergyPlus was looked for;
    `sys.stdin = None` gave another error than the one with the advice; three tests could not fail.
  The signing reviewer read `_process_tree.py`; the tests in a mirror of the whole tree are in 7.9.
- **The graphical user interface** (a second independent reviewer, on the changes of 7.11; fixed by the worker
  of 7.11, 219 passed in its mirror, and each fix undone in turn makes a test fail): closing the window did not
  end ReadVarsESO nor ExpandObjects, which EnergyPlus launches through `cmd.exe` (the search went by the names of
  the programs); it could end processes that the task had not started (a parent number that Windows gives to
  another process, and the descendants of a child older than the task); the window stayed busy for ever when the
  folder from which it was opened was gone (a regression of 7.11: the end message was sent after `os.chdir`);
  `accim.gui.main()` ended the Python of the program that called it with `os._exit`; a session of an earlier
  version kept the present values of the window in the fields that it lacks. `accim.gui.tasks.TaskProcesses`
  (new) takes the new children of the window that run a program of the tasks, with all their descendants, checks
  the creation time of each process against that of its parent, and ends a process only while its number is still
  its own; the signing reviewer read that class and the functions that list and end the processes on Windows.
  **Not tested**: the searches of Linux (`/proc`) and macOS (`ps`), and closing during a real parametric study.

### 7.14 The tests that looked for EnergyPlus in `C:/`, and the files of the repository (2026-12-23)

- TEST-03: the test files that had the folder of EnergyPlus written in them (`C:/EnergyPlusV25-1-0/...`) take it
  from `accim.energyplus.idd_path()` or `find_energyplus()`, as the other 43 already did, so they are skipped, and
  not failed, where EnergyPlus is elsewhere or missing: `test_addaccis_setast`, `test_apmv_calling_managers`,
  `test_apmv_defaults`, `test_generation`, `test_preview`, `test_sizing`, `test_utils_package`,
  `test_vrf_ideal_loads`, `test_objectives`, `test_predef_wrapper_baseline` (each run in a process of its own:
  175 passed), and `test_energyplus_versions` (56 passed), whose tests of the IDD of each version compared it with
  the folder of Windows and now compare it with the folder of the installer of each operating system
  (`default_energyplus_folder`): they were the failures of the run on Linux. The patches of `main._run_single_evaluation_worker` and the tests that read `setup.py` are by
  design, and stay.
- DOC-04: `.github/ISSUE_TEMPLATE/bug_report.yml` and `feature_request.yml` (the versions, the script and the
  messages of EnergyPlus that a report needs), besides `CONTRIBUTING.md` and `CITATION.cff` of 7.8.

### 7.15 The rest of `accim/sim` (2026-12-22 and 23)

By the signing reviewer, after 7.5:
- ROB-13, measured first (a zone `1stBlock:Zone1` stops EnergyPlus 25.1 with "Invalid variable name entered"):
  `AccimModel._check_ems_names()` raises for the occupied zones whose names begin with a digit or are the same
  once made valid for the EMS, and `_add_window` for the windows that begin with a digit
  (`tests/core/test_ems_names.py`).
- ROB-04, again: the codec of 7.5 (ISO-8859-2) could not write a character that it lacks, such as the `ñ` of a
  name given in Python, which eppy saved in latin-1; the codec `accim-idf` falls back to latin-1 for those.
- RES-16, the part of `apmv.py`: `change_adaptive_coeff` finds the program of a zone by its whole name.

By a delegated worker (its tests run file by file in its mirror; the whole folder is in 7.9):
- **RES-14 was a real defect.** EnergyPlus runs the zone sizing calculations before the EMS program that begins
  the outdoor metrics calculated by the EMS (`InitOutdoorMetric`), so the daily means had no value and the design
  days were sized without setpoints: a zone of the sample model with comfort standard 9 got 7782 W of cooling and
  0 W of heating, where comfort standards 2 and 10 give 4444/1627 W and 4574/1471 W. During the zone sizing
  calculations the metric is now PMOT (4478/1565 W; since 2026-12-29 the mean of the design day, 7.30, as PMOT is 0
  in them). It affects comfort standards 9 and 23 (with a weather file)
  and the custom model, and its regimes, with a calculated metric; the setpoints of the run period were right.
  `tests/core/test_outdoor_metric_sizing.py` simulates it. Golden files `b01` and `b03` have the new lines only.
- ROB-15: `modify_accis` keeps every argument that is not given, also in the models of 0.x, and checks the
  comfort standard, category and comfort mode that each zone would have. The first call after `add_accis_to_idf`
  gives the same model as before (golden file `s02`: its second call now keeps 7 values).
- ROB-11: a model prepared for a hook and run without it writes a severe error with code 404 once in each
  environment (the new program `WarnMissingHook`), instead of simulating without setpoints in silence; it is not
  fatal because the test simulations of the parametric module run those models without the hook on purpose.
- ROB-16: the VRF script warns of the HVAC objects that the zones without a VRF system lose and of the removed
  objects that others refer to; the schedule of the Fanger thermostats is added if missing (golden file `s08`).
- RES-16, the part of `pmv_index.py`: the 0 for a heating setpoint of the index of 0 or more is a guard (the
  cooling one mirrors it): documented, pinned by a test, and with a warning when it acts; a loop ran twice.
- PERF-03: writing was about 70 % of the time of `AddAccis`; the text of the objects that do not change between
  output IDFs is reused (12 IDFs: 17.6 s to 7.4 s of CPU, identical files). The three parses of each input IDF
  (about 14 %) and `getobject` (about 1 %) stay.
- ROB-05, again: `check_combinations` of 7.5 raised a misleading error for comfort standard 24 with comfort mode
  2 and no `set_offset`; the earlier warning is back.
- **To check by the author**: the results kept of simulations with comfort standard 9, or with a calculated
  metric of the custom model, and autosized systems, carry the sizing defect.

### 7.16 An independent review of `Table` (7.3 and 7.12), and its fixes (2026-12-23)

A reviewer that had not written the code compared the new `Table` with that of `e5fbd295` on real and made-up
files (identical, but for the announced changes, in two annual simulations with 18 sets of arguments and in 60
made-up cases), and simulated what the tests did not have. Its main finding was a wrong assumption of 7.3.

- **The CSV file that the models of AddAccis leave is not that of ReadVarsESO.** With `Output CSV` in
  `OutputControl:Files`, EnergyPlus 9.4 or later writes the file itself, and that one stays although `run_ep`
  also runs ReadVarsESO (measured with 9.4 and 25.1; `ReadVarsESO.exe` run by hand on the same ESO files gives
  the other layout). Its rows are in the order of their dates: the design days are among the days of the run
  period; where both have a value for the same date and output, that of the run period replaces that of the
  design day (checked against the ESO file: 35.17 C at 15:00 of 15 July, that of the run period, not the 38.2 C
  of the design day); the "month" and the "run period" of a design day stay in the row of its last timestep; a
  file with the outputs of the days only has ` 01/15  24:00:00`, not ` 01/15`; one with those of the months or of
  the run periods only has a row for each month (` March`), not `simdays=65`. `simulation_csv` of 7.3 read the
  layout of ReadVarsESO only: with design days and a run period of ten days of March it gave the table of the
  September design day; daily files gave a 24th of their energy; a file of run periods, the 744 hours of the
  month of its row; a run period through the end of the year, wrong hours.
- **Fix** (the signing reviewer): `read_simulation_csv` assigns each row to an environment of the `eio` file by
  its dates (`read_environments()`, new): in the order of ReadVarsESO if the days of the file are those of the
  environments one after the other, and by date otherwise; without the `eio` file, from the rows (blocks of rows
  that follow each other; those of one whole day are design days; a block from 1 January and another to 31
  December are one run period). The values of the months and of the run periods are taken only from the rows that
  end one within their environment, so those that a design day leaves on a day of the run period are left out.
  The hours of a row are a constant of its frequency, the days of its month in the environment, or the days of the
  environment, counted from the rows or taken from the dates of the `eio` file. What cannot be found out is told
  (`SimulationRows.notes`, `Table.csv_notes` and a warning), and dates that are not read are an error.
- **Checked**: against the run period of the ESO file of 15 simulations (two EnergyPlus versions; hourly,
  timestep, daily, monthly and run period outputs; with and without design days, inside and outside the run
  period; a run period through the end of the year), in both layouts and with and without the `eio` file: every
  value and every hour right, except, without the `eio` file, the files with the outputs of the months or of the
  run periods only, which cannot be right and say so. `tests/core/test_simulation_csv_native.py` (57 tests: files
  written as both programs write them, and one simulation with EnergyPlus 25.1 compared with its ESO file); on
  the same files the reader of 7.3 gives 96,000 Wh for 24,000, 6,500 for 156,000 and 74,400 for 876,000.
- **Also fixed** (a delegated worker, checked): the floor areas on the word of the IDF (the IDF counts only if
  it declares the outputs as averaged, as accim 0.3.0 to 0.4.1 had the division with summed outputs, and if it is
  not newer than the CSV file; a warning names the files that could not be checked); the zones with multipliers
  (the sums, means and floor areas of the blocks and of the building count each zone as many times as the model
  says, and the energy of the HVAC system of such a zone, which EnergyPlus gives for all the zones that it stands
  for, is given for one: measured with multipliers of 1, 2 and 6); a block whose name is the end of another's;
  `block_zone_hierarchy` with zones that are not occupied; `time_plot` of the tables of days and months; two
  tests that could not fail. The means over months of different lengths are weighted with their hours.
- **The other reader**: `accim.utils.outputs.read_csv_outputs`, which `verify_accim_simulation` uses on the CSV
  file beside the ESO file, took the last rows that followed each other for the run period: in a file of
  EnergyPlus with a run period of March and design days, those of the September design day. It takes the
  rows of the last run period with the same logic (`simulation_csv.run_period_rows()`, new), and leaves out the
  values of the months and of the run periods that a design day leaves among them: on six real simulations, the
  same rows from the file of EnergyPlus and from that of ReadVarsESO.
- **Left**: without the `eio` file, a design day on the eve of the run period, or on the day after it, is taken
  for a part of it; the building values of
  `long_term_indicators` and of `indoor_adaptation_indicators` count each zone once; multi-year run periods
  cannot be read from the file of EnergyPlus, whose dates have no year.

### 7.17 An independent review of `accim/sim` (7.1, 7.5, 7.15), and its fixes (2026-12-23)

A reviewer that had not written the code tested the twelve claims of the changes of `accim/sim` with EnergyPlus.
**Found sound**: the faster writing of 7.15 (923 output IDFs byte-identical with and without it, in four
EnergyPlus versions, over `zone_arguments`, the drift limiter, the long-term discomfort, the limits, comfort
standards 9, 23, 24 and those defined by their data, regimes, the PMV and names that are not ASCII); RES-14 (only
the four new lines differ, the outputs of the run period are identical over seven days, and the design loads go
from 7782/0 W to 4478/1565 W); the program of the missing hook (one severe error without the hook, none with
it); the floor areas (36.20 and 30.10 m2, as the `eio` file); `modify_accis` on new models, output IDFs and a
model of 0.x. **Found wrong**, and fixed:

- ROB-04 (the signing reviewer's own change of 7.5 and 7.15): eppy takes the byte 0x85 for a line break and 0xA0
  for a blank, which in a file in UTF-8 are parts of letters (`Å`, `ą`, Cyrillic, Chinese; a final `à`). A model
  with such names was read as another one. At `e5fbd295` it then stopped when it was saved; with the encoding that
  keeps the bytes it was written broken (the name of the zone 0 of 114 times, and 26 to 42 severe errors of
  EnergyPlus). `load_idf` and `run_ep` now stop at such a file, with its lines (`lines_that_eppy_misreads`,
  `check_that_eppy_reads`). And a model saved to a text file object keeps its text. **Left**: reading the models
  with their real encoding (decoding them in accim and giving eppy the text) would let those models be used, and
  would make the names in Python those that the user types; today a name given in Python does not match one read
  from a file in UTF-8, and must be given as accim lists it.
- ROB-05 (7.5): `check_combinations` let through a number that is not a comfort standard (no output IDF, no
  message), and blamed the categories when the cause was the tolerance or the ventilation control. It names the
  cause; comfort mode 2 of comfort standard 24 without `set_offset` stays a warning, as its tests have it.
- ROB-13 (7.15): the check of the names ran in every flow, also in that of the setpoints based on the PMV, whose
  EMS names only end with the name of the zone, so a model with a zone `1Block:Zone1` that EnergyPlus completes
  was refused; and it looked for a leading digit only, while `_Block1:Zone1` or `Área1:Zone1` give names that
  begin with an underscore, which EnergyPlus refuses in the programs (measured with 25.1). It is made in the flows
  of the ACCIS only, and asks for a first letter without an accent. The sensors of the zones without occupants of
  `add_building_averages` (the same at `e5fbd295`) get valid names.
- ROB-15 (7.15): `modify_accis` refused a zone that keeps a comfort standard defined by its data and not loaded
  in the session; and a zone given on purpose the values of a new model was taken for a new one in the next call
  (a line `set InputsGiven = 1` marks it now).
  Tests of the worker, file by file: the golden master (38, no file changed), `test_ems_names` (10),
  `test_modifyaccis_setast` (14), `test_zone_arguments` (34), `test_missing_hook` (10), `test_existing_hvac` (44)
  and five more files.
- **Known and left**: the warning of ROB-16 names a node list where EnergyPlus stops for the air loop left
  without zones; the values that other code than `modify_accis` gives to the inputs of a zone (the setters of
  the parametric module) are not marked as given.

### 7.18 The parametric module: the split, the hardening and an independent review (2026-12-22 and 23)

- **The split** (DES-01, the plan of section 5; a delegated worker): `main.py` went from 14,920 lines to 3,657;
  the code went, as it was, to `comparison`, `idf_outputs`, `hourly`, `optimisation`, `checkpoints`, `sampling`,
  `preflight`, `summary`, `categories`, `csv_filter` and `worker`, whose classes are bases of `SimulationBase`.
  The source, signature, docstring and globals of every function were compared with the original (1,180
  comparisons, no difference); every name is still imported from `main` (`test_main_public_names.py`, 82
  names); a parametric run and an NSGA-II run with EnergyPlus gave the same results in both trees, and each
  version resumes the checkpoint of the other.
- **An independent review of 7.7 and of the split** found the split sound (no method in two bases, every name of
  `main` there, each module imports alone, the runs with two processes work) and six defects of 7.7, all fixed by
  the worker, each with a test that fails without the fix:
  a failed simulation wrote its checkpoint over that of another study in the same folder, and the next resume
  ran that other plan (a regression of 7.7); the additional outputs of failed candidates were `pd.NA`, so their
  columns were not numbers and `normalize_outputs` left them in J; `run_optimisation(processes=1)` with
  additional outputs ended in a `ValueError` when a failed candidate was in the final population; the fix of the
  comfort modes without setpoints (DES-04, 7.7) had not reached `drop_invalid_param_combinations`, which had a
  table of its own (the test checked the function that nothing called); options with the noise of the floats were
  dropped as not valid since they are not rounded (RES-07, 7.7); and the dates of the hourly tables began on
  1 January unless `start_date=None` was given, which only the test did (RES-19, 7.7).
- **Hardening** (the same worker): a pool that breaks keeps every finished simulation (the test that failed by
  chance is deterministic); `get_output_df` applies the filters of each call (it was "not covered" in 7.7); the
  25 broad handlers with an empty body of the module are gone (DES-02: warnings, one error, or the narrow
  exception with a comment; one of them swallowed the error of its own check); besos is checked against 2.2.3,
  the only version in the records of the project (DES-06); the 307 placeholder docstrings ("Argument used by
  `X`.") say what each argument is (DES-08).
- The whole folder, on the files of the tree: 877 passed (1 h 13 min) in the mirror of the worker; the run of
  the signing reviewer is in 7.9.
- **Left**: `checkpoint_every_batch=True` without a resume still writes over the checkpoint of the folder; a
  simulation that always kills its process can still make the unfinished ones of its batch count as failed; the
  other broad handlers (about 40, with a body) stay; a checkpoint moved between Windows and Linux simulates
  everything again (`basename` does not split the paths of the other system).

### 7.19 The pages of the notebooks, executed again (2026-12-23)

- With `docs/prepare_howto_notebooks.py` and `docs/prepare_parametric_notebooks.py`, in a mirror of the working
  tree on drive C, with the requests to the internet blocked: `using_addAccis`, `using_runEp`, `using_Table`,
  `full_example_IBPSA`, `research_paper_case_study` (33 min), `using_apmv_setpoints`, `using_epmv_setpoints`,
  `using_comfort_standard_registry`, and the 17 notebooks of the parametric module (00 to 11, wf1 to wf5). No
  cell with an error, every scripted answer used, the figures in place, no personal path; 25 pages of
  `docs/source/jupyter_notebooks` were written again by `export`, and one more below.
- **RES-01 from end to end**: in the tables of `research_paper_case_study`, with the same simulations, the
  cooling demand of the first row goes from 421.761113 kWh/m2 in the page published before to 210.880557 kWh/m2,
  exactly half, and so the others.
- `using_Table` gives `halved_floor_areas=False` to its tables, with a note: its sample CSV files are of before
  accim 0.5.0, have the real floor areas and no `eio` file, so `Table` would warn that it cannot check them.
- `using_rename_epw_files`, later the same day, once the author said to run it (it asks OpenStreetMap for the
  places of the coordinates of its three EPW files): no error, and its page shows the function of 7.4 instead of
  the questions of the class of before. It is also the first run of the new code against the real geocoder: the
  three addresses came back, and the names are `United-Kingdom_Aberdeen_Present`, `United-Kingdom_London_Present`
  and `Brazil_Ponta-Grossa_RCP26-2100`; with `rename_city_dict` and `country_to_city_dict`, only the file that
  they do not name is looked up.
- **Not executed**: `using_morph_epws` (it needs Java and the Future Weather Generator). The author can run it with
  the commands of `docs/README.md`, section 7.2.
- Seen in passing, as before these changes: notebook 06 prints "simulation_summary could not be updated for
  parametric: unhashable type: 'list'" (`build_simulation_summary` with a plan of several IDFs and EPWs).
- `docs/source/api`: written again with `sphinx.ext.apidoc` for the eleven new modules of the parametric module;
  two references of the pages to methods that moved point to their new classes (`CsvFilterMixin`,
  `SamplingMixin`).

### 7.20 The first run of the workflow on GitHub (2026-12-23)

- With pull request 13 (run 51269688759). The job that builds the distribution and installs it in a clean
  environment passed (1 min 24 s): the first build of accim outside this computer. The three jobs of the tests
  failed, all with the same 20 tests and for one cause: 16 of `tests/core/test_design_day_windows.py`, 2 of
  `test_drift_limiter.py`, 1 of `tests/parametric_and_optimisation/test_drift_parameters.py` and the fixture of 1
  of `test_table_time_plot.py` read a model with eppy, which needs the IDD of EnergyPlus 25.1, without a `skipif`
  that says it, so they are not among those of the marker `energyplus` and stopped with the `FileNotFoundError` of
  `find_energyplus`. The run of 7.8 without EnergyPlus (2,352 passed) was made on a computer that has it, where
  they pass: "the tests that need no installation" had never been run without one.
- The rest: 2,502 passed and 163 skipped on Windows with Python 3.14 (4 min 17 s); 2,450 passed and 215 skipped on
  Linux with Python 3.12, the first run of the suite on Linux since TEST-03 (no failure of its own); 2,466 passed
  and 198 skipped on Windows with Python 3.9, with one more failure, of 7.3: `Table.arguments` had its keys in
  another order than the signature, since `locals()` lists the arguments that nested functions use after the
  others until Python 3.10 (PKG-02: nothing else of accim failed with 3.9).
- **Fixed**: `tests/conftest.py` reports as skipped, with its message, a test that stops with that error in its
  body or in a fixture, so no test file changes and the tests added later are covered; `Table` takes the order of
  its arguments from its code object. With a plugin of pytest that makes accim look for EnergyPlus where it is
  not, on the computer of 7.9: 2,502 passed and 183 skipped, none failed, the numbers of GitHub with the 20 as
  skipped. **Not tried**: the order of the arguments with Python 3.9 or 3.10 (not installed there); the workflow
  again on GitHub, which runs with the push of the fix.
- The pull request was merged while its tests were running, as the author said, so master had these 20 failures
  in its own run until the fix.

### 7.21 An independent review of the changeover of mixed mode, and what its work found in the code that was there (2026-12-23)

New code, written after this review (`accim/sim/ems/changeover.py` and what it touches; `DEVLOG.md`, the entry of
that day, on a branch, not committed when this was written). A reviewer that had not written it, with a mirror of
the tree and EnergyPlus 25.1, tested it as it stood before its thermostat was changed to stop the cooling only (its
scripts are not in the repository).

- **Confirmed, and fixed** (each with a test; **M**):
  - check 2 of `verify_accim_simulation` took the inputs of the changeover from the inputs of all the zones
    together (`get_accim_args_flattened`), so a zone without the changeover was checked as one with it, with the
    arguments of another zone: 171 false rows in three days of a model with it in one zone of two. They are those
    of the program of each zone now;
  - a `modify_accis` that could not write the changeover (a program of mixed mode that is not that of this version)
    raised its ValueError after writing the inputs and the programs of the zones before it: `has_changeover` true,
    no InitChangeover and no global variables. The model is checked whole before anything is written
    (`check_changeover_code`), also by the modifiers of the parametric module;
  - `float('inf')` passed as a number of minutes (`set ChangeoverLockTime = inf`);
  - with `min_opening_factor=0` and ventilation controls 2 and 3, a changeover stopped the cooling for windows whose
    opening factor is 0 (the outdoor air `opening_factor_max_temp_diff` cooler than the zone, or more): it is not
    tried then.
- **Suspected by it, and fixed** (**S**, then **M** with a test): the timesteps that check 2 left unchecked at the
  beginning of an environment (as many as the lock and the trial, and one more) were not always enough, since a
  state of the check that is not that of the programs can set a lock of its own later than them. They are left
  unchecked until the state cannot matter (the docstring of `_changeover_ventilates`).
- **Left as it is**: `modify_accis` takes the changeover in a model of `add_accis_to_idf` with
  `setpoint_type='pmv'`, which `AddAccis` refuses; so it takes the limiter of the drift (it does not know the
  setpoint type of a model). A lock of one timestep is no lock (documented).
- **Found correct by it**: the EMS programs in 15 short simulations (the defaults; no lock, no tolerance, all the
  arguments at 0; a lock of 180 minutes; 1, 4 and 12 timesteps per hour; HVAC modes 0 and 1 with the inputs
  present; `ex_mm`; the design days), with check 2 without a mismatch; the rounding of the times; the values kept
  by `modify_accis` across calls and with the other optional features in both orders; comfort standard 24 through
  `AddAccis`; the modifiers of the parametric module. **Not done by it**: EnergyPlus 9.4 and 9.6.

A **second reviewer**, later that evening, on what was written after the first one (the replay of the changeover
in check 2, the outputs of what the EMS reads of the next paragraphs, the writing all or nothing, the fields of the
interface, the fixture of the tests):

- **Confirmed, and fixed** (**M**):
  - the outputs `... Read by the EMS_<zone>` were outputs of the EMS of the sensors themselves, which are right with
    the ACCIS alone (432 timesteps of 432) and wrong in a model with an EMS program of its own later in the timestep:
    EnergyPlus reads the sensors again at every calling point at which a program runs (63 of 432 timesteps with a
    program at the end of each timestep, and 24 false mismatches of check 2 in three days). A program of accim
    copies the sensors at the beginning of each timestep now, and the outputs are those of the copies;
  - check 2 could leave the windows of a zone with the changeover without a timestep checked, and its summary read
    as a pass: with ventilation controls 2 and 3 and a minimum opening factor of 0, a shut window was never taken as
    a closed one. It is where an open one would have an opening above 0, and where the outdoor air or the occupancy
    do not allow an opening; and a window without a timestep checked is reported as not checked;
  - the replay of the guard of the shut windows did not mirror it for a negative `min_opening_factor` (which
    `modify_accis` accepts), nor the guard the exact limit of `opening_factor_max_temp_diff`; the form of the
    interface took a number 0 as an empty field.
- **Left as it is**: a `modify_accis` in which the code of the limits of the setpoints or of the limiter of the
  drift raises (a `RunACCIS_<zone>` edited by hand, without `run SetAST`) leaves the inputs of that call written,
  those of the changeover among them; so it was with the inputs of those two before.
- **Found correct by it**: the replay against the real programs in 6,600 random sequences from arbitrary states
  (controls 0 to 3, both kinds of HVAC system, design days, unoccupied timesteps, values on the thresholds), with no
  false mismatch in a checked timestep; `_plan` and `check_changeover_code`; the form and the window of the
  interface; the fixture of the IDD. **Not done by it**: `ex_mm` and the Python API backend with the outputs of what
  the EMS reads, in EnergyPlus; the window of the interface running.

A **third reviewer**, that night, on what changed after the second one only (the program that copies what the EMS
reads, the windows that the replay takes as closed, the windows not checked, the guard at its limit, the form). It
found no false mismatch and no wrong reading:

- **Confirmed, and fixed**:
  - **TEST (M-L)** three lines of the replay had no test that pinned them: a wrong variant of each (the guard at its
    limit, a shut window taken as a closed one where an open one would have an opening factor of 0, and the windows
    taken as closed in every timestep whose state is not known) passed every test, and gives false mismatches. A
    new test has its counterexamples, with the real program of the opening factor in the Erl interpreter; the ten
    variants that it tried fail a test now.
  - **(L)** the outputs of what the EMS reads were added to a model that already had a program of the name of
    theirs without their global variables, and EnergyPlus stopped; and an output of one of their names that
    reported the sensor itself was kept. Each object is added if the model lacks it now (the program gets the lines
    that it lacks, the outputs report the copies), with a warning if the model runs that program at another calling
    point too.
  - **(L)** outside its diff: the forms of the limiter of the drift, of the limits of the setpoints and of INT
    Sun2026 SET took a number 0 as an empty field too (one helper for all of them now); and the summary of
    `AccimSimulationVerifier` ended with "0 mismatch(es) of the operation of the windows." when no window had been
    checked (it says what was not checked now).
- **Confirmed, and fixed afterwards (L-M)**: the guard of the windows that would stay shut acted in the timestep in
  which a changeover begins only, and the zone had no cooling setpoint while the program of its zone had its windows
  open, whatever their opening factor. With `min_opening_factor=0` (ventilation controls 2 and 3), a changeover
  that began with the outdoor air 5.5 K cooler went on in the next timestep with the air 6.1 K cooler: the windows
  shut, the cooling stayed off, and the zone went from 28.1 to 29.5 °C with a setpoint of 27.6 (one of 31
  changeovers of a zone in a fortnight of May of the sample model); the openings of the rule without a changeover
  with an opening factor of 0 did the same on a smaller scale (3 to 34 timesteps in a fortnight, 0.1 to 0.6 K
  above). Check 2 replayed all of it without a mismatch. **Fixed**: in the zones with the changeover, the cooling
  setpoint is 100 °C only while the open windows have an opening above 0; while their opening factor is 0, the zone
  has its cooling setpoint, as with its windows closed (four lines more in `ApplyAST_<zone>`, with a test of that
  sequence; in the simulation of the review, the zone goes from 28.09 to 27.69 °C in that timestep, and no timestep
  open by a factor of 0 is without a cooling setpoint). **Left**: a minimum opening factor above 0, however small,
  is an opening for the guard and for the thermostat (the user asked for it).
- **Found correct by it**: the outputs against what the programs of accim copy themselves in ten simulations (VRF
  and `ex_mm`, programs of the model at the same calling point and at nine others, design days: 5,328 rows the same,
  where the output of the sensor itself differs in up to 708 of a run; the Python API backend the same in 119
  columns); the replay against the real programs in an exhaustive search of 280 sets of parameters (41.8 million
  transitions, 12.8 million checked, none false) and in 8,100 random sequences; 17 simulations with the changeover
  without a mismatch. **Not done by it**: other EnergyPlus versions, year runs, the window of the interface, zones
  with several People objects.

What that work found in the code that was there before, fixed that evening without the author, who could not
attend and said to take the decisions and write them down (`notes/decisions.md`, provisional; `DEVLOG.md`):

- **RES (M)** Check 2 reports false mismatches when a coil works in a part of a timestep only, which section 4.6.1
  of the detailed use described as possible and not found: 939 in a year in Seville of the sample model without
  the changeover, with ASHRAE 55 and ventilation control 3 (none with EN 16798-1 and ventilation controls 0 and 2).
  By the outputs at the `detailed` frequency: the heating coil gives 558 W in the first third of a timestep and
  nothing afterwards; the EMS reads its last system timestep (no load) and opens the windows; the check reads the
  mean (186 W) and expects them closed. **Fixed**: with `output_type='detailed'`, the models of mixed mode report
  what the EMS reads of the HVAC system of each zone (outputs of the EMS of copies of its sensors, which a program of
  accim makes at the beginning of each timestep; the outputs of the sensors themselves, the first version, were
  wrong in a model with an EMS program of its own later in the timestep: the second review, above), and check 2
  takes it: that year has no mismatch. Without those outputs the check is as before, with a note in its summary.
- **TEST (M)** The tests of `tests/core` pass or fail by which model their process reads first: a process that
  begins with `test_apmv_defaults.py` (a model of EnergyPlus 25.2) leaves eppy with that IDD, and the 104 tests
  after it that read a model of 25.1 with `load_idf` or `AddAccis` fail. `pytest tests/core` in one process reads
  one of 25.1 first; a split in processes passes or fails by its split. **Fixed**: a fixture of the session in
  `tests/core/conftest.py` reads a model of 25.1 first, where it is installed.
- **TEST (L, open)** The tests that simulate with EnergyPlus run it with `-x` (ExpandObjects) in the working folder
  of pytest: 33 calls of `subprocess.run` without `cwd` in 25 files of `tests/core`. ExpandObjects writes files with
  fixed names there, so two runs that begin at the same time in the same folder crash EnergyPlus (exit code
  0xC0000409 right after ExpandObjects, without an `.err` file): 11 of 16 runs that began four at a time, and none
  of 16 with a working folder for each run (measured that evening with EnergyPlus 25.1, when two scratch scripts
  that ran side by side stopped). One process of pytest runs them one after the other, and the tests workflow does
  not run them, so nothing fails today; several processes of pytest in the same folder (pytest-xdist, or a split of
  the suite) can, and one test of three such processes failed so that night (it passes alone). The package gives
  each simulation a folder of its own (`accim.run`, both backends). **Not changed**: a `cwd` of its own in those
  calls (the folder of the test) would fix it; meanwhile, each process of pytest can have a working folder of its
  own (`--rootdir` and `-c` with those of the repository), as the last run of the whole suite of that night had.
- For the author, not a defect: with ventilation control 3 (the ventilation setpoint is the heating setpoint) and
  the default `min_outdoor_temp_offset` of `AddAccis` (50 K, no limit), the windows of the present rule open on the
  mornings of January every other timestep, and the heating coil gives 13.8 to 14.0 kW with them open (2 January,
  5.8 °C outdoors); 87 and 89 % of the hours of heating of its two zones in that year are with the windows open.

### 7.22 The heating and the cooling off while the windows are open, in mixed mode: the review of its work (2026-12-24)

New code too (`accim/sim/ems/hvac_off.py` and what it touches; `DEVLOG.md`, the entry of that day, not committed when
this was written). **Not independent**: the author asked for a review of everything, and the session that wrote the
change read its whole diff again, twice, with the programs that it touches, and tested it against an implementation
that is not its own, the rule `off` of `tools/mixed_mode_rules.py`. Nobody else has reviewed it.

- **Found, and fixed**:
  - the API reference of the documentation had neither the module of the option nor, since the day before, that of the
    changeover (7.21): `sphinx-apidoc` adds the two, and gives every other page as it was;
  - the README of the golden master and the docstring of its test still gave the number of configurations of before
    the changeover (33; they were 35, and are 37).
- **Found correct** (**M**): the option gives the results of the rule `off`, in every column that the models share, in
  a year in Seville with five cases of setpoints, those of two hooks among them, and, in the sample model (1 to 5
  November and 1 to 5 July; its two zones), with the limiter of the drift, with a minimum heating setpoint and a
  maximum cooling setpoint, with regimes of the custom model that read whether the HVAC system was on (`hvac_on` and
  `hvac_off`), with 4 timesteps per hour, with ventilation controls 0 to 3, and with EnergyPlus 26.2 (scripts
  that are not in the repository). No timestep has the windows open and load.
- **Found in the tests, not changed (TEST, L)**: four of them depend on the computer; on that of this session they
  fail with the code of `64138c1d` too. `test_the_error_of_an_eso_file_that_besos_cannot_read`
  (`tests/parametric_and_optimisation/test_outputs_with_schedule.py`) asks that the word "schedule" is not in a
  message that has the path of its temporary folder, so it fails if that path has the word (a `--basetemp` named after
  the test file), and `test_every_supported_version_has_an_idd_path[25.1]` (`tests/core/test_energyplus_versions.py`)
  expects the default folder of EnergyPlus, so it fails if `ACCIM_ENERGYPLUS_DIR` points to another: both pass without
  that. Two of `tests/core/test_run_unattended.py` expect what Windows does, and fail on Linux:
  `test_the_backend_of_the_api_warns_without_a_csv_file` (the simulation with a weather file named `Türkiye.epw`
  writes its CSV file there) and `test_a_process_of_the_api_that_crashes_does_not_lose_the_others` (the `.err` file of
  the process that crashes is empty there).
- **Found in the code that was there**: the windows of the models of the setpoints of the aPMV, of the ePMV and of the
  PMV with Fanger thermostats work against their coils, since nothing relates them (in a year of the sample model in
  Seville, 541 and 568 h of its two zones with the windows open and load). Two tasks in `TODO.md`.
- **The tests**: the whole suite, on Linux with EnergyPlus 25.1, and 25.2 and 26.2 where it needs them: 3,283 passed,
  22 skipped (`DEVLOG.md` says why), and the two above failed. The golden master compares its 37 configurations, and
  none of those that there were changes.
- **Not covered**: any version of EnergyPlus but 25.1 and, for ten days of the sample model, 26.2; Windows, and with
  it the user interface as its user sees it (its tab was looked at on Linux); the existing HVAC systems (`ex_mm`) for
  more than three days. (The option alone in other climates was in this list, and was simulated later that day: 15
  climates, four cases of setpoints, no timestep with the windows open and load; `DEVLOG.md`.)

### 7.23 The mixed mode of the setpoints based on the PMV: an independent review, and its fixes (2026-12-24)

New code too (`accim/sim/pmv_mixed_mode.py` and what it touches; `DEVLOG.md`, the entry of that day, not committed
when this was written). A reviewer that had not written it, with a copy of the tree as it stood once the module, check
2, the golden files and the documentation were written (the parameters of the parametric module and the fields of the
interface were being written by two other agents), EnergyPlus 25.1 and the Erl interpreter: it was given the diff and
the task, and not the conclusions of the session that wrote the change (its scripts are not in the repository).

- **Confirmed, and fixed** (each with a test; **M**):
  - **EnergyPlus stopped** with a model without an AirflowNetwork whose natural ventilation object is assigned to a
    `ZoneList` of zones with Space objects, after `add_vrf_system()`: the mixed mode replaces that object with one per
    zone (`control_ventilation_objects`), whose instances have other names (`<zone> <name>`, and EnergyPlus names those
    of the list after the spaces), and the actuators of their flow rates of the program `CloseWindowsOnDesignDays`
    were left without their components ("Actuator ... not found", fatal). The mixed mode released the actuators of
    that program only with an AirflowNetwork. It also removes now those of the instances that the model no longer
    has, with their lines (`_release_replaced_ventilation`);
  - **check 2 said that all the checks passed in a model that heated with its windows open**: `Check2_CoilsOff`
    needed the outputs of the coils, which the models of accim do not request, and `Check2_NoSetpoints` read only the
    schedules of the PMV setpoints, which do not switch the system off. With the lines of the air temperature
    setpoints taken out of the programs (the first version of the option), a week of January had 7 and 9 timesteps
    with the heating coil on and the windows open, no mismatch and "All checks passed". The check takes now what the
    EMS read of the HVAC system at the beginning of the next timestep, which is among the outputs of the mixed mode
    (and the setpoints of the air temperature of the thermostat, if the outputs have them): 7 and 9 mismatches in
    that week, none in the other simulations of the review;
  - two lines of check 2 that said that something was not checked (a zone whose changeover has no timestep with its
    state known, and a window without its output) were not written as the others (`: not checked`), so they did not
    count: `compared` true, `not_checked` empty and "All checks passed" with the outputs of a run cut to five
    timesteps, in which no opening factor of that zone was compared;
  - `add_mixed_mode(building, hvac_sensors='load')` did nothing in a model that already had the mixed mode, against
    the documentation: its zones read the load to the setpoints of their thermostats from then on now;
  - a function of the setpoints with `mixed_mode=True` raised its ValueError for a model with the ACCIS in mixed
    mode after it had applied the setpoints (8 programs added and the thermostats changed), against its "nothing
    changes then": it is checked before anything changes;
  - the mixed mode given again without the changeover that the zones had left its EMS global variables, the internal
    variable of the air volume and the output `Zone Air Volume_<zone>` of a variable that no program set (0 m³ in
    the results): what a zone no longer has is removed (`_remove_former`), and the model is that of the mixed mode
    without the changeover;
  - five tests of `tests/core/test_verification_nothing_compared.py`, which replace the functions of the checks with
    their own, failed: the new check ran on their empty model. They replace it too.
- **Confirmed, and already changed when its report came** (its copy was of some hours before): `set_mixed_mode_inputs`
  wrote the zones one after the other, and raised for the second one after it had changed the first one (an argument
  of the changeover without `changeover_temp_diff`, in a model with the changeover in one zone only), which the agent
  that wrote the parameters of the parametric module had found too: the inputs come in any order now, an argument of
  the changeover waits in the zones without it, and nothing raises once the first zone is written; the documentation
  named the parameters of the parametric module and the box of the interface, which its copy did not have yet; and a
  model whose windows the EMS cannot open got a `ScheduleTypeLimits` object, against "it stays as it was".
- **Found by it in the code that was there, and fixed afterwards** (**M**, with tests; `DEVLOG.md`, the entry above
  that of the mixed mode): EnergyPlus refused any model with the ACCIS (`add_accis_to_idf(..., setpoint_type='pmv')`,
  `vrf_ac` and `vrf_mm`) and then the setpoints of `apply_pmv_setpoints()` or `apply_apmv_setpoints()`: the EMS global
  variables `CoolingSeason`, `CoolSeasonStart` and `CoolSeasonEnd` were declared twice ("Name conflicts with an
  existing global variable name", fatal), also without mixed mode and with the code of before this change, and in
  accim 1.1.0 (the functions of the setpoints looked for those variables in the first name of each
  EnergyManagementSystem:GlobalVariable object only, and the ACCIS declares them with others in one object). They
  are declared once now, and such a model has the results of the same setpoints after `add_vrf_system()`, in every
  timestep of the runs compared (the choice, which the author approved, in `notes/decisions.md`).
- **Found correct by it**: the program of a zone against what check 2 expects, in 1,400 runs of 600 timesteps in the
  Erl interpreter with random inputs (equal temperature differences, a minimum opening factor of 0 and of 1,
  `mixed_mode` 0, a lock and a trial of 0 minutes and not multiples of the timestep, setpoints across neutral, the
  coils and the load, environments that begin anywhere): no difference, no variable read before it is set, and an
  opening always with −100 and 100 in the four actuators of the thermostat, Null otherwise; the state of the
  changeover, global and started by `init_mixed_mode`; five nested IF blocks at most. In EnergyPlus 25.1, with check
  2 without a mismatch and no timestep with a window open and a coil with load: the PMV with the load and the
  changeover with its condition on the air changes; the ePMV with natural ventilation objects, the changeover and a
  minimum opening factor of 0; an existing HVAC system (PTAC); and the design days in the outputs, which give no
  false mismatch. The sizing of the systems is the same with and without the mixed mode (the lines of the `eio`
  file, with both kinds of windows). A model saved and read again; one zone without windows; a zone with two People
  objects; no EMS name of the mixed mode is one of the ACCIS.
A **second reviewer**, that evening, on what was written after the first one (its fixes, the inputs in any order, the
parameters of the parametric module and the fields of the interface), with a copy of the tree and EnergyPlus 9.4,
25.1 and 26.2 (its scripts are not in the repository). **It found no bug in the code of the option.**

- **Confirmed, and fixed** (each with a test; **M**):
  - **check 2 passed a model whose program never gave the setpoints back to the thermostat** (the two lines
    `set Air_*_SP_act = Null` taken out of each program): the air temperature setpoints at −100 and 100 °C in the 432
    timesteps of three days of May, the HVAC system off, the aPMV up to 2.55 with the zone occupied, and "0
    mismatches". `Check2_NoSetpoints` looked at the timesteps with an opening only, and at those setpoints only if
    the outputs had them, which the models did not request. The mixed mode requests them now at timestep frequency
    (at the others their means would mix −100 or 100 °C with the setpoints of the other timesteps), and the check
    looks at them in every timestep: −100 and 100 °C with an opening, and not so without it;
  - a function of the setpoints with `mixed_mode=True` and an argument of the changeover given as None (which is its
    default) warned that it had been given without a changeover;
  - the warnings named the model by the text of its object ("the model <eppy.modeleditor.IDF object at 0x...>"), as
    those of `add_vrf_system()` did before: they name it by its file;
  - a key of a dictionary that is not a zone of the model was told of twice in a call;
  - two slips of the tests (the model was compared with itself after the call that must change nothing, and a line
    that the next one overwrote), and the docstring of the module, which said "about 550 h" where the measured hours
    were 490 and 510 (466 and 495, by the third review, below).
- **Found correct by it**: 24 runs of EnergyPlus of three days (of May or of January), each one followed by
  `verify_accim_simulation` at a tolerance of 1e-6, without a severe error or a mismatch: the three indices, with and
  without the changeover; `min_opening_factor=0`, the temperature differences crossed, inputs that wait and
  `mixed_mode` 0; the changeover taken away and the load in place of the coils by a second call; two People objects in
  a zone; a zone whose windows are cracks; the ePMV with its metabolic correction and the PPD-weighted hours; the
  residential model without an AirflowNetwork; a natural ventilation object of a `ZoneList` with Space objects (the
  fix of the first review: EnergyPlus runs) and without them; EnergyPlus 9.4, and 26.2 with People:Instance. Both
  backends give the same results, digit by digit, with the load, the changeover in one zone and an input that waits.
  In the parametric module, the path of the worker (a besos model read from its file, values of numpy) gives the
  model of the function in both orders, and a study of four simulations from a model without the mixed mode has its
  two rows of `pmv_mixed_mode` 0 equal. The programs give the setpoints back in every timestep without an opening of
  15 results of zones (EnergyPlus 9.4, 25.1 and 26.2). The interface, read, with its tests.
- **Not covered by it**: a year; HVAC systems other than the VRF systems of accim; `OptimisationSimulation` and
  several processes; the hybrid ventilation managers, the occupant ventilation controls and the SpaceList objects
  (read only); the window of the interface by hand.


The session, afterwards, with the final programs (their scripts are not in the repository): a year of the sample model
with 13 other weather files (Sydney, Aberdeen, London, Chapecó, Palmas today and in 2100, Ahmedabad, Shimla, San
Francisco, Golden, Tampa, Chicago and Washington), 50 years with the option (**M**): no timestep with a window open
and a coil with load, by the outputs of the coils and by what the EMS read, and the thermostat at −100 °C in every
timestep with an opening; `verify_accim_simulation` of four of them whole, with the changeover (52,560 timesteps of
each zone): no mismatch. And a year in Seville with the setpoints of the ePMV and of the PMV, without and with the
changeover: the same, with `verify_accim_simulation` of the four years whole. What they showed is not a bug, and is in
the documentation: with the default of `min_outdoor_temp`, no limit, the windows open with any outdoor temperature,
and the air of the occupied zones of the sample model fell below 0 °C in Chicago, Golden and Washington.

The same hole was whole in the check of the option of the ACCIS of that day (7.22): check 2 follows the opening of
its windows, which `hvac_off_with_windows_open` does not change, and nothing looked at the setpoints of the thermostat
nor at the coils with a window open. Closed afterwards by the same session (**M**; `_hvac_off_mismatches`,
`DEVLOG.md`): three whole years of the sample model with the option without a mismatch, and 154 and 4 mismatches in
three days of the model whose program `ApplyHVACoff_<zone>` does nothing, which passed before.

A **third reviewer**, that night, on what was written after the second one (its fixes, the outputs of the thermostats
that check 2 reads, the setpoints on a model of the ACCIS, the default aggregation and the check of
`hvac_off_with_windows_open`), with a copy of the tree and EnergyPlus 25.1 (its scripts are not in the repository).

- **Confirmed, and fixed** (each with a test; **M**):
  - **`mixed_mode=True` on a model of the ACCIS stopped EnergyPlus** (`AddAccis` with `script_type='vrf_ac'` and
    `setpoint_type='pmv'`) unless every zone had the changeover: the changeover of the mixed mode had an EMS internal
    variable and an output with the names of those of the ACCIS (`ZAV_<zone>`, `Zone Air Volume_<zone>`), and the
    mixed mode removed them from the zones without it, also when a changeover was taken away ("ZAV_<zone> ... has
    not been initialized", in the program `SetGeoVar<zone>` of the ACCIS). Its internal variable has a name of its
    own now (`mm_air_volume_<zone>`), and it removes only the outputs that report its own EMS variables;
  - **the thermostats that the setpoints replace left their operative temperature controls** (code that was there,
    in accim 1.1.0 too): EnergyPlus stopped with the models of `AddAccis` with `setpoint_type='temperature'` and
    with the model with PTACs of the golden master ("invalid ZoneControl:Thermostat reference not found"). They go
    with their thermostat;
  - **numbers that said more than was measured**: the hours with a coil with load and the windows open of the model
    without the option (490 and 510) were its hours of heating plus those of cooling, and the hours with either are
    466 and 495; and "most of the hours below the heating limit in all of them", of section 4.8.3, is not so in
    Shimla (374 to 225 h). Corrected in the docstring of the module, in the documentation and in the notes of that
    day; the eight reference years of the cooler climates were run again with the right count (1,100 to 2,100 h, as
    written);
  - **the default aggregation of the hourly results** still added up the values of the schedules (those of the
    setpoints of the thermostats and of the windows without an AirflowNetwork) and the expectancy factor of the
    ePMV: averaged too.
- **Confirmed, and said** (no change of the code): `Check2_CoilsOff` cannot fail by itself with the load to the
  setpoints (the existing HVAC systems of the ACCIS, and the mixed mode of the setpoints with another system than the
  VRF of accim): the load is what the thermostat asks of the system, which is 0 by construction once the thermostat
  has no setpoints, and the equipment that does not follow the thermostat is not seen. The line of the check ends
  with a note that says it, and so do its docstrings and sections 4.2.9 and 4.6.1 of the detailed use.
- **Confirmed, and left to the author** (a task of `TODO.md`): `modify_accis(hvac_off_with_windows_open=True)` takes
  a model of `AddAccis` with `setpoint_type='pmv'`, which `AddAccis` refuses: `Check2_NoSetpoints` has no mismatch
  while the Fanger thermostat heats with the windows open (`Check2_CoilsOff` does report it). The session made
  `modify_accis()` refuse it, and took that back after the fourth review (below).
- **Not changed**: on a model of the ACCIS, the EMS output `Occupied hours_<zone>` of the setpoints is not created,
  since the ACCIS has one with that name (`Occupied Hours_<zone>`, with the same values); a warning says so.
- **Found by the session while fixing the second one** (**M**): without the controls, EnergyPlus stopped next with
  those models because their People objects have no Fanger model ("Invalid Output:Variable or Output:Meter Name =
  ZONE THERMAL COMFORT FANGER MODEL PMV"), which only `add_vrf_system()` and `set_pmv_input_parameters()` gave. The
  functions of the setpoints give it now (a decision of the session, provisional: `notes/decisions.md`).
- **Found by the session in what the review had not covered** (**M**): the other order of the calls, the setpoints
  first and the ACCIS afterwards. With `setpoint_type='temperature'`, the ACCIS took the Fanger model from the People
  objects and EnergyPlus stopped for the same sensor, without a word of accim: a `ValueError` now, before the model
  changes (the same decision record). With the mixed mode of the setpoints and then the ACCIS in mixed mode, the
  ACCIS warns that other EMS actuators give the opening factors of its windows, as with any model: not changed.
- **Found correct by it**: the tests of the new files and of those modules; `_hvac_off_mismatches`, without a false
  mismatch in 17 runs; the setpoints of the three indices on a model of the ACCIS in mixed mode (`vrf_mm`), equal to
  those after `add_vrf_system()` in four comparisons; the warning of the setpoints that a model keeps; check 2 of
  the mixed mode with the outputs of the thermostats; and the 24 outputs that the new words of the default
  aggregation reach, which are averages.
- **Not covered by it**: EnergyPlus 9.4 and 26.2; the interface and the parametric module; the setpoints applied
  before the ACCIS (tried by the session afterwards: above).

A **fourth reviewer**, the same night, on what the third review led to, with a copy of the tree and EnergyPlus 9.4,
25.1 and 26.2 (its scripts are not in the repository).

- **Confirmed, and fixed** (each with a test; **M**):
  - **the ACCIS with `setpoint_type='pmv'`, or `add_vrf_system()`, after the setpoints stopped EnergyPlus** unless
    the model had got `add_vrf_system()` before them (code that was there; the refusal that the session had just
    written, its docstring and its test said that this order was fine): the setpoints on a model without the VRF
    systems of accim give its zones thermal comfort thermostats of their own, the VRF systems look for theirs by
    its name (`<zone> Comfort Control`), and each zone got a second one ("field previously assigned"). A
    `ValueError` now, before the model changes; with the thermostats of the VRF systems, the model is taken, and its
    results are those of the model without the ACCIS (40 columns equal, by the review);
  - **`AddAccis` over a folder stopped for one model with the setpoints**, without naming it, which is how the
    interface leaves a folder (it writes the model with the setpoints beside the input IDF): that model is left out
    with a warning that names it, and the others get their output IDFs;
  - **the refusal took any EMS program whose name begins as those of the setpoints** for them: it looks for the
    program of the inputs of the same zone too;
  - **a `DemandManager:Thermostats` object that names a replaced thermostat** stopped EnergyPlus, and a
    `FaultModel:ThermostatOffset` object of one was ignored without a word (the IDD has four types that name a
    thermostat, and two went with it): a `ValueError` before anything changes, and a warning;
  - **the default aggregation** still added up the two outputs of the metabolic correction of the ePMV: averaged.
- **Confirmed, and a warning now**: the refusal looked at the programs of the setpoints only, and a model with
  thermal comfort thermostats and without them (that of `add_vrf_system()`, or of the ACCIS with
  `setpoint_type='pmv'`) given to the ACCIS with `setpoint_type='temperature'` runs with those thermostats in
  control: in two days of July, a zone was cooled in 146 timesteps, all of them more than 0.5 K below the cooling
  setpoint of the ACCIS (1.25 K on average), against none in the model of the ACCIS alone. It is code of the ACCIS
  that was there; it warns now, and the model is still taken.
- **Confirmed, and taken back** (a task of `TODO.md` for the author): the refusal of `hvac_off_with_windows_open`
  and of the changeover in the zones with Fanger thermostats was in `modify_accis()` only. The modifiers of the
  parametric module (`modify_HVACoffVent`, `modify_ChangeoverTempDiff`) write the inputs directly; `AddAccis`
  refuses them only with `setpoint_type='pmv'`, not with the thermal comfort thermostats of a model with its own
  HVAC systems; and the setpoints applied to a model of the ACCIS that has them say nothing. And it refused a call
  that repeats what the zones have. `modify_accis()` is as it was, and the documentation says what nothing checks.
- **Confirmed, and said**: with a People object without an empty field for the Fanger model,
  `set_pmv_input_parameters()` replaces its first model, as before (its docstring said that the models stay); a
  thermostat of a `ZoneList` is not replaced, and stays beside the new one, with the same results (section 4.8 said
  that every thermostat is replaced).
- **Found correct by it**: what is of the ACCIS stays in a model with the mixed mode, in seven calls with each of
  the three indices (but the closing of the windows on the design days, which is documented), and check 2 with the
  changeover and its condition on the air changes; the fields of the controls of the thermostats in the IDDs of
  9.4, 25.1 and 26.2, and the ACCIS with setpoint temperatures and then the setpoints in 9.4 and 26.2; the two errors
  of the Fanger model leave the model as it was, also with `People:Instance` objects; the lines of the summary of
  check 2 with their note, which nothing else of the package reads; the numbers of section 4.8.3 against the data of
  the years (466.3 and 494.7 h; 1,078 to 2,125 h; 21.5 to 70.9 %); the interface (its forms and tasks) and a
  parametric study of the setpoints with their mixed mode on the model with PTACs; the ACCIS with the HVAC systems
  of that model and then the setpoints.
- **Not covered by it**: whole years; the windows of the interface themselves, the optimisation and the hooks in
  EnergyPlus; EnergyPlus 9.4 and 26.2 with the model with PTACs; the removal of
  `ZoneControl:Thermostat:TemperatureAndHumidity` in EnergyPlus (read only); the metabolic correction of the ePMV
  with the new code; the sizing of a model with its own HVAC
  systems and only thermal comfort thermostats (EnergyPlus warns that the zone has no thermostat, and sizes the
  heating on a morning of the summer design day: as before these changes, and the setpoints were met in July).

The session, on the tree with those fixes (**M**): a year of a model of the ACCIS (`vrf_ac`) with the setpoints of
the aPMV in mixed mode, in four cases (`setpoint_type='pmv'` without the changeover, with it in one zone and with it
in both; `setpoint_type='temperature'` with it in both): no severe error, no timestep with a window open and a coil
with load, and no mismatch of `verify_accim_simulation` in any of the four years whole; the first two and the fourth
stopped EnergyPlus before. And a year of the model with PTACs of the golden master (`exptac`, the setpoints of the PMV
in mixed mode, without and with the changeover): no timestep with a window open and a coil with load, and no mismatch
of `verify_accim_simulation` in either year. The tests as the workflow of GitHub runs them, on the tree before the
fourth review, had found 11 tests that the session's own changes broke (stand-in models that the new code reads):
fixed in the tests.

- **The tests**: the whole suite on the final tree, on Windows with EnergyPlus 25.1 (and the other versions that its
  tests need), with that check of the option of the ACCIS and with what the third and the fourth review led to
  in it: `tests/core`, 2,499 passed, 6 skipped; `tests/parametric_and_optimisation`, 903 passed; and the tests
  as the workflow of GitHub runs them, without EnergyPlus: 2,586 passed, 220 skipped. The golden master compares its
  39 configurations, and none of the 37 that there were changes. The documentation builds with the 52 warnings of
  before.
- **Not covered** (a task of `TODO.md` has the whole list): a year of other models than the sample one and the one
  with PTACs of the golden master (the residential model of OpenStudio, for a week);
  EnergyPlus 9.4 and 26.2 for more than five days; Linux; the window of
  the interface as its user sees it (its tests build it without showing it). What was written after the fourth review
  (the last form of what the ACCIS and the VRF systems refuse of a model with the setpoints, the check of what names a
  replaced thermostat and two words of the default aggregation) has had no reviewer but its tests.

### 7.24 `hvac_off_with_windows_open` and the changeover refused in the zones with thermal comfort thermostats: an independent review, and its fixes (2026-12-26)

The task that the fourth reviewer of 7.23 left for the author, done that day by the choice of the author ("Rechazar
con error"; `notes/decisions.md`, `DEVLOG.md`). A reviewer that had not written it (another agent), with a copy of
the tree once the refusal, its tests and its documentation were written, the tree of before rebuilt beside it,
EnergyPlus 9.4, 25.1 and 26.2, and about 150 calls: it was given the diff and the rule, and not the conclusions of the
session that wrote the change (its scripts are not in the repository).

- **No way gets through**: no sequence of the public calls of accim that it tried (`modify_accis`, the modifiers
  and the studies of the parametric module, `AddAccis`, the setpoints based on the PMV, the VRF systems, the forms
  and the tasks of the interface without a display) ended with one of the two options in a zone with a thermal
  comfort thermostat without an error: with the values `True`, 1, 1.0 and those of numpy, the zones by any of their
  names, Space objects, the People of a `ZoneList`, thermostats of a `ZoneList` and models in which only some zones
  have the thermostat. Of 80 steps run on both trees, 72 are identical and the other 8 are the refusals and what
  follows from them; `AddAccis` writes no file when it refuses; check 2 of five simulations of models that are right
  is the same in both trees.
- **Confirmed, and fixed** (each with a test; **M**):
  - **the advice of a message left a zone without any thermostat**: "or remove them from the model". In a model
    whose thermostats are those of the setpoints based on the PMV, which replaced the temperature ones, the zone had
    none after it: EnergyPlus ran without a severe error and no coil worked in 432 timesteps (in 97 in the model as
    it should be). The message no longer says it;
  - **"the changeover cannot be removed from a model: add the ACCIS again without it"** sent the user to what does
    not work: the ACCIS added again to the model that has it keeps the changeover, and the refusal; and `AddAccis` on
    an output IDF drops its inputs and keeps its code, with which EnergyPlus stops (code that was there: a task of
    `TODO.md`). The message says what works: the model without the ACCIS, and the ACCIS added to it without the
    changeover;
  - **a thermal comfort thermostat that controls nothing** (its control type schedule at 0) was refused in the
    four ways, and check 2 reported 78 timesteps of a simulation that was right (the thermostat without setpoints
    and no coil working), with a text that said that it controlled the zone. One whose control type schedule is a
    `Schedule:Constant` of 0 is not counted now; and check 2 reads the values of that schedule if the outputs have
    them, reports the timesteps in which it is not 0, compares the schedules of the setpoints in the others, and
    says so when it has not those values;
  - **check 2 passed a zone with the changeover and such a thermostat**: in a week of July, 199 timesteps with a
    window open, the schedule of the cooling setpoint at 100 °C in all of them, the cooling coil working in 53, and
    "All checks passed". Reported now, as that of the option (`Check2_NoSetpoints`);
  - **`set_parameters` of a study with an empty list of models** raised an `AttributeError` (its model is then a
    list): what is not a model is left out.
- **Confirmed, and fixed or said** (**L**): `AddAccis` with `setpoint_type='pmv'` leaves an IDF with the options
  out with a warning, as the other models that the ACCIS cannot take, where the documentation said a `ValueError`
  (said, with a test); the advice of `zone_arguments` came from the parametric module too, which writes the options
  in all the zones, and the messages did not say which model of a study (its own advice, and the name of the
  model); the parametric module applied the setpoints to the first model of a study before it refused the second
  (every model is looked at first); the task of the parametric study of the interface refused after its test
  simulation (before it now); the names of the inputs were read with their case, and `True` was not 1 (as the EMS
  reads them now); the zones of a model without its sensors and without its occupants raised a `KeyError` (the
  names as they are); and `modify_ChangeoverTempDiff(idf, None)` wrote "set ChangeoverTempDiff = None" (code that
  was there: a `ValueError`).
- **Confirmed, and left** (two tasks of `TODO.md`): `accim.utils.convert_standard_to_comfort_thermostats()` raises a
  `TypeError` with any model with a dual setpoint thermostat, with the IDDs of 9.4, 25.1 and 26.2 and before this
  change too (it gives its Fanger setpoint object two fields that it has not), so the refusal that it got guards a
  way that does not exist yet; and `AddAccis` on an output IDF of `AddAccis`, above.
- **Its mutants**: of 30 changes of the code that take a refusal away or weaken it, the tests with EnergyPlus
  noticed 26; the four that survived have a test now (the zones without their sensors, the gate of the ACCIS with
  setpoint temperatures, the second model of a study, the thermostat of a `ZoneList` in check 2). Without
  EnergyPlus, as the workflow of GitHub runs the tests, none of the call sites of the refusal was tested: five are
  now, with stand-in models (the two modifiers, `set_parameters`, the gate of the VRF systems and the conversion of
  the thermostats); `modify_accis`, `AddAccis` and the setpoints need the IDD.
- **Not changed, by design**: a zone with the option in HVAC mode 0 or 1 is refused too (the mode can change
  later); check 2 says nothing of a zone whose windows do not open in the period; the building blocks
  (`set_hvac_off_input`, `set_changeover_code`, `add_accis_objects`) write what they are given; an EMS sensor
  `<zone>_OpT` whose key was edited by hand is believed.
- **Not covered by it**: the windows of the interface themselves; `run_parametric_simulation` and
  `run_optimisation` from end to end; models with HVACTemplate objects, `People:Instance` objects, radiant systems
  or staged thermostats (which keep their own setpoint schedules too, and are not looked at); whole years (its runs
  were of three to seven days).

- **The tests**: the whole suites on the final tree, on Windows with EnergyPlus 25.1 (and the other versions that its
  tests need): `tests/core`, 2,518 passed and 6 skipped; `tests/parametric_and_optimisation`, 910 passed; and the tests
  as the workflow of GitHub runs them, without EnergyPlus: 2,596 passed, 231 skipped. The golden master compares its 39
  configurations, and none changes. The documentation builds with the 52 warnings of before.
  What was written after this review (its fixes and their tests) has had no reviewer but its tests.

### 7.25 The pending tasks closed on 2026-12-26 with the decisions taken by delegation: three independent reviews, and their fixes (2026-12-26)

The work of the day after 7.24 (`DEVLOG.md`, "The pending tasks of `TODO.md`"), reviewed once its code, its tests and
its documentation were written, by reviewers that had not written it (other agents), each with a copy of the tree, the
diff, EnergyPlus, the part to look at, and neither the scripts nor the conclusions of the session that wrote the change.
Their marks were kept: seen in EnergyPlus, seen in the objects of the model, or read.

- **The first two** (the same diff, of 45 files): the side of the ACCIS (`AddAccis` on its own output IDFs, the
  changeover that goes away, check 2, the VRF systems; about 200 pairs of calls compared with the direct ones, 12
  simulations) and that of the setpoints based on the PMV (the averages of EnergyPlus, the conversion, the design
  days; 42 sequences of calls, the 593 example files of EnergyPlus 25.1 with occupants and thermostats, 15
  simulations). Ten and thirteen findings, one of them the same.
- **Confirmed, and fixed** (each with a test, or a check of what is written, that fails with the code of before):
  - **the windows of the conditioned zones without occupants were open on the design days in mixed mode** with the HVAC
    systems of the model: 492,567 W of design heating load against 3,928 W (**H** in those models);
  - **the VRF systems left the objects that name the thermostats that they replace**, and EnergyPlus stopped, unless the
    thermostats were named `<zone> Thermostat`, as those of all the models of the tests (**H**; both reviewers);
  - **`AddAccis` again without `epw` kept the values of the weather file of the earlier call**: with `te_ref_nl` and
    another weather file, the cooling setpoint was up to 1.3 K off in seven days of July (**H** there);
  - **the output IDFs of accim 1.0.0 and 1.1.0 passed as those of this version**, with their old programs: half the
    floor area and air volume, and with 1.0.0 no heating load on the design days (**M**);
  - **the zones whose thermal comfort thermostats share a setpoint object followed the setpoints of the last one**;
    that of a `ZoneList` stayed beside those of its zones, with which EnergyPlus stops, and the conversion of
    `accim.utils` writes such models; and two zones with the same name for the EMS, of which one had no control
    (**M**);
  - **the conversion left the controls that name the thermostat of a zone of a `ZoneList`**, and gave the Fanger model
    to occupants of zones that it does not convert: EnergyPlus stopped with both (**M**);
  - **`ex_ac` and `ex_mm` left without a thermostat the zones that only had one of thermal comfort** (**M**);
  - **the biggest group of a zone was not always the biggest**: the floors of `Floor:GroundContact` and the rest of a
    zone with Space objects counted as nothing. The floor areas are those of EnergyPlus now (**M**);
  - **the default aggregation of the hourly results** added up a COP, a part load ratio and the humidity of a zone named
    "Loading dock", without a warning (**M**);
  - **`add_accis_to_idf()` again on a model of comfort standard 24** took away the Pierce model that its EMS reads
    (**M**);
  - **`existing_hvac_operative_temperature_control=False` and `existing_hvac_radiant_setpoints=False` in a second
    call** did nothing without a word, and one warning said the contrary of what the model did (**M**; they warn now);
  - and of less weight: a thermal comfort thermostat of the model whose name ends in "Comfort Control" was taken for
    one of accim; `setpoint_type='pmv'` left out an output IDF whose options the same call takes away;
    `Check2_SetpointsBack` gave 288 false rows on a day of the run period of the type of a design day, and looked for
    the occupants in a sensor that does not exist; two warnings spoke of the actuators of accim as if they were of the
    user; two sentences of section 4.8 were false since the day before.
- **What they could not settle without more simulations, settled**: a thermal comfort thermostat with several controls
  keeps only that of accim (which one EnergyPlus follows is not said); and the staged thermostats win over any other, so
  the VRF systems remove them and the setpoints based on the PMV warn of them.
- **Found while the fixes were tried**, by no reviewer: EnergyPlus 25.1 stops at random, without a message, in a model
  with an operative temperature control and a zone with HVAC equipment and no thermostat of temperature. A test that
  failed one time in three led to it; the bug is of EnergyPlus (`DEVLOG.md`), and accim gives those zones a thermostat
  that controls nothing (`accim/sim/hvac/thermostats.py`). And two mistakes of the fixes themselves: the controls of a
  thermostat left with empty fields, with which EnergyPlus stops (their fields are deleted), and a test of the weather
  file that also passed with the code of before (replaced with one that does not).
- **Confirmed, and left**: an EMS variable of the model named `DesignDay` with the ACCIS in mixed mode (a task of
  `TODO.md`; no model of the examples of EnergyPlus 9.4, 25.1 and 26.2 nor of the repository has one).
- **Documented, not changed**: what stays without any effect after a second call (sensors of the air changes,
  `Output:EnergyManagementSystem`, setpoint objects of thermal comfort), and `ex_ac` after `vrf_ac`, which takes the VRF
  systems as those of the model (section 4.2).
- **The third, of those fixes only** (another reviewer, with the tree before and after them; 21 simulations of two or
  three days or of the design days, 112 example files of EnergyPlus 25.1 with four calls each, 15 sequences and 20
  pairs of calls). Nothing of high severity, and seven findings, fixed with a test each:
  - **the program that closes the windows on the design days stayed as it was in a later call** (**M**, in few models):
    full air-conditioning and then the mixed mode of the setpoints based on the PMV, with the ventilation object of a
    list of zones that have Space objects, and a conditioned zone without occupants among them. The zone was ventilated
    on the design days: 21,638 W of design heating load instead of 3,817 W. And `vrf_ac` on an output IDF of `ex_ac`
    went on closing the windows of a zone that no longer had HVAC systems (**L**). Each call leaves now in the program
    the windows that it would have without the earlier one;
  - the averages of the building left out the zones that get their thermostat in the same call; the model of the ankle
    draft of ASHRAE 55 was taken away although an EMS sensor read it, and EnergyPlus stopped; and the estimate of the
    size of the results counted the idle thermostats (**L**);
  - **the default aggregation of the hourly results, again** (**L**, two findings): the brackets in the name of a zone
    were read as the unit, and six averages were added up without the warning that they had. It is now compared with
    the type that EnergyPlus gives to each output (`SetupOutputVariables.csv` of its folder): of the 2,788 to 3,089
    outputs of each version from 8.9 to 26.2, 486 to 613 were not aggregated as EnergyPlus does before that day, 95 to
    120 of them without a warning, and 12 to 19 are not now: energy that EnergyPlus declares as an average and flows
    that it declares as a sum, above all. In six pairs of models, it found the results and the sizes with and without
    the idle thermostats identical. None of its few simulations without them stopped, so it says nothing of how often
    EnergyPlus does.
- **Not covered by the three**: whole years; the interface; the optimisation (the parametric class on a model that
  already has the ACCIS neither); the comfort standards of the registry in a second call; Linux and macOS with
  EnergyPlus.

- **The tests**: after the fixes of the three, the whole suite on a frozen copy of the tree: 2,619 passed and
  6 skipped in the core, 917 passed in the parametric module, none failed; without EnergyPlus, 2,609
  passed and 262 skipped.

### 7.26 The modes of the mixed mode, `mixed_mode_control`: an independent review, and its fixes (2026-12-27)

One reviewer, on a copy of the tree with the work finished and its full suites running: the rule, the trial and lock,
the two errors of the default mode, check 2, `modify_accis`, a second `AddAccis` and the parametric modifiers. 17
simulations of the sample model and of one with existing HVAC systems in Seville, from 20 April to 20 June. Five
findings, all reproduced:

- **The trial and lock opened the windows with the zone above its cooling setpoint (H).** The ventilation setpoint does
  not follow `cooling_setpoint_maximum`, and an offset moves it: with it above the cooling setpoint, a zone that its
  coil held was already "at the ventilation setpoint", and the trial let it rise 0.5 K above that. With ASHRAE 55 and
  a maximum of 25 °C, that was so in 383.8 occupied and unoccupied hours of the two months. *Fixed*: no changeover unless the ventilation setpoint is below the
  cooling setpoint, and the limit of the trial is never above it. In that case, the windows open in no timestep after
  one in which the zone was at its cooling setpoint or above; the occupied hours above it with the windows open are 3.3
  and 2.3 instead of 8.0 and 7.3, and they are those of single timesteps, after which the windows close.
- **`AddAccis` on a model with the changeover of the development version of 23 to 27 December gave a model with which
  EnergyPlus stops (M).** Its inputs have no `MixedModeCtrl`, so its programs stayed without them. *Fixed*: it is
  refused with a message, by `AddAccis` and `modify_accis`. No release had it.
- **The rule took its first effect, 1/4, whatever the opening factor (M).** With `ventilation_control=2` and
  `min_opening_factor=0.05`, the first opening took a zone 2 K above its cooling setpoint. *Fixed*: it is that of
  windows open in full, and it is reduced with the factor. The highest excess is 0.8 K instead of 2.0 K.
- **What the rule measures is not scaled up for windows that would open more (L).** With `min_opening_factor=0` it
  hardly opened the windows, and with the fix above it does not open them. *Documented* (section 4.2.8.1): the rule is
  for the default minimum opening factor, 0.25, or a larger one. To scale it up would expect more than was measured.
- **The output `Lowered to the Ventilation Setpoint_<zone>` was 1 where nothing was lowered (L)**: HVAC modes 0 and 1,
  design days and no occupants. *Fixed*.
- **Found right**: check 2 without a mismatch in all of its cases, `modify_accis` in random sequences of twelve changes,
  `AddAccis` on its own output IDFs, the 24 orders of the parametric modifiers, the names at the limit of length, and
  no more than five nested IF blocks.
- **After the fixes**: the year in Seville with both modes and ventilation controls 0 and 2 has the electricity of
  before (6,270.7, 6,945.3, 7,436.5 and 7,775.8 kWh), with every output the same but in the rule with ventilation
  control 2, whose temperatures and opening factors differ from its specification, by more than 0.001, only from 1 to
  7 January (what the warm-up days leave); check 2, no mismatch.
- **Not covered**: buildings whose zones are connected by doors that accim opens, other climates than Seville with the
  fixes, and EnergyPlus versions other than 25.1.
- **The tests**: after the fixes, 2,638 passed and 6 skipped in the core, 918 passed in the parametric module; without
  EnergyPlus, 2,624 passed and 264 skipped.

### 7.27 `ventilation_control=4`, the automatic opening of the windows: an independent review, and its fixes (2026-12-28)

One reviewer, on the working copy with the work finished and its full suites passed: the calculation of the opening, its
use by `'default'` and `'rule'`, `AddAccis`, `modify_accis`, the parametric module, check 2, the documentation and the
tests, with simulations of the sample model and of a sample house whose windows are `ZoneVentilation` objects, for years
and weeks in Seville, and in EnergyPlus 9.4 to 26.2. Six findings, all reproduced:

- **An opening counted on the flow of the last time that the windows were open, however old it was (H).** With one
  measured in a calm, the windows opened in full, and took the zone below its ventilation setpoint in a timestep: by
  more than 1 K in 56 of the 917 openings of the sample model in a year with `'default'` and in 64 of the 2,042 of the
  house with `'rule'`, and by 2.05 and 3.80 K at most. In warm weather, `'rule'` kept the windows of the house shut for
  hours for the same reason. *Fixed*: with the windows closed, each zone remembers the largest flow of late, on which the
  first timestep of an opening counts, and the one to expect, with which `'rule'` decides; with them open, the opening
  counts on a tenth of the largest or more; and the first flow measured says how large the windows are. In the same two
  years, the first timestep of an opening is 0.5 K below at most in the sample model, and at it or above in the house;
  and with the windows open, any timestep, 0.7 and 0.9 K below.
- **EnergyPlus 26.1 stopped with `'rule'` in a zone occupied at midnight (H), with ventilation controls 0 and 2 since the
  rule exists (2026-12-27) and with 4**: it simulates some timesteps before `BeginNewEnvironment`, where the programs
  that start their state had not run, and stops with "Variable = 'OPTNEXT' used in expression has not been initialized".
  EnergyPlus 25.2 and 26.2 do not. *Fixed*: the programs start their state themselves if nobody did.
- **The models of accim 1.0.0 accepted ventilation control 4 and `'rule'`, and EnergyPlus stopped (M)**: they have no
  sensor `DesignDay`. *Fixed*: `modify_accis` refuses them with the message of the models of another version. Those of
  1.1.0 have it, and simulate.
- **The documentation and the tests hid the first one (M)**: both left out the first timestep of each opening.
  *Fixed*: `test_auto_opening.py` counts it, and the figures of the documentation too.
- **A parametric study with only `hvac_mode`, whose model has ventilation control 4 (or 2 and 3), accepted natural
  ventilation, with which EnergyPlus stops (L)**, and the same with only `ventilation_control` and a model with natural
  ventilation. It was so before. *Fixed*: a `ValueError` when the parameters are set
  (`accim.sim.ems.mixed_mode_control.check_parameters`).
- **Check 2 takes the two heats of the opening from the outputs of the EMS (L)**, so it sees an opening that is not
  their quotient, but not heats that are wrong. *Documented* (section 4.6.1). An error in the heats shows in the
  simulations of `test_auto_opening.py`, where the zones have to stay at their ventilation setpoint; and the example of
  section 4.2.8.2 is calculated by hand from the outputs of EnergyPlus.
- **Found right**: the 37 output IDFs of 11 configurations without ventilation control 4, the same as before by the
  byte; the lists of `ventilation_control` that mix it with others; `AddAccis` on its own output IDFs; all the
  transitions of `modify_accis` to and from 4, by zone and in any order; the zones and the models without windows; the
  hook of the SET; comfort standards 0, 4, 5, 6, 9 and 23, offsets of the ventilation setpoint of ±4 K, 2 and 60
  timesteps per hour, `hvac_off_with_windows_open` and `ex_mm`; and the parametric module.
- **After the fixes**: the years of the table of section 4.2.8.2, simulated again: with the windows open, the zones 0.8 K
  below their ventilation setpoint at most in the four climates, and 1.6 K, once, in the house. 14 periods of ten days
  that begin in a calm: the first timestep of an opening, 0.8 K below at most. In 25.1, 25.2, 26.1 and 26.2, 16 cases of
  two days with zones occupied at midnight and with those of an office: all of them end. Check 2, no mismatch in twelve
  years, nor in two weeks in 9.4, 9.6, 25.2, 26.1 and 26.2.
- **One choice more, measured then**: the flow is not measured with the windows open less than 1 %, where the cracks of
  a window nearly closed passed for its flow (with the packaged terminal air conditioners, two timesteps of the year were
  1.2 and 1.8 K below; without it, 0.8 K at most); and what the outdoor air takes away in those timesteps, over the flow
  that is known, is taken as infiltration, so the heat balance stays exact.
- **And another, seen in those years and not by the reviewer**: the windows open for an opening of 0.3 % or more, and not
  of 1 %. With freezing outdoor air the zones need less than 1 %, so in Chicago their windows did not open in the noons
  of winter, and with `'rule'` the HVAC system cooled them with less than 15 °C outdoors in 41 hours of the year (4 in
  London). With 0.3 %, in none of the four climates.
- **Not covered**: other climates than the four of the table, zones whose windows would have to open apart (the opening
  is one for each zone), and other versions of EnergyPlus than those.
- **The tests**: 43 in `tests/core/test_auto_opening.py`, 8 of them with EnergyPlus. The whole suites, on a frozen copy:
  without EnergyPlus, 2,670 passed and 267 skipped; the same tests with it installed, 2,933 passed and 4 skipped; those
  that simulate with it, 681 passed and 2 skipped. None fails.

### 7.28 The decisions of the author of 2026-12-28 on mixed mode, the static setpoints, BRA Rupp and the VRF systems: an independent review, and its fixes (2026-12-29)

One reviewer, on `1f483ee5`: the trial and lock out, the comparison of the rule, the ventilation setpoint of the static
setpoints, BRA Rupp, the mixed mode of the setpoints based on the PMV with `mixed_mode_control`, and the VRF systems on
models with HVAC systems. The author stopped the work of that day when the review was about to end, so the commit was
pushed with what it found. Five findings, all reproduced the next day:

- **With the VRF systems of accim, a setpoint manager on a node of the equipment of the zones stopped EnergyPlus, and
  accim said nothing (M)**: "Setpoint node did not find a matching node". Until `1f483ee5` it ended, with severe errors.
  The same with an availability manager or a sensor of the EMS on the air node of a zone, if the model calls it otherwise
  than accim; that was so before. *Fixed*: what controlled the nodes that go goes with them
  (`accim.sim.hvac.zone_systems.controls_of_nodes`), and the warning names what else names one of them.
- **An exhaust fan of a zone in a model with AirflowNetwork: EnergyPlus ended without a message (M)**, with an empty
  error file. Before `1f483ee5` it stopped too, and said why. *Fixed*: the model is refused before it changes, as those
  with loops.
- **The models of the ACCIS with the trial and lock of the development were not refused everywhere (L)**:
  `modify_HVACoffVent` wrote its input and then stopped, `modify_VentCtrl` with 4 said that the model had no EMS programs
  of accim, the other parameters changed the model without a word, and `verify_accim_simulation()` gave 45 false
  mismatches. *Fixed*: all of them, and the studies when their parameters are set, begin with `check_no_changeover()`.
- **The models with the setpoints based on the PMV and the changeover of the development were taken (L)**, which stayed
  or left its inputs and 16 global variables unused. *Fixed*: the same check.
- **A second call of the functions of the setpoints requested the outputs of the rule at the other frequencies (L)**,
  which say nothing as averages. Found with the fix: `add_accis_to_idf()` did the same with those of the rule and of
  ventilation control 4. *Fixed*: `accim.sim.outputs.only_at_timestep`.
- **Found while fixing them, and fixed**: a water heater outdoors lost its outdoor air node if it was in an
  `OutdoorAir:NodeList` (two severe errors).
- **Suspected, and left as it is**: with the setpoints based on the PMV, if the temperature that the thermostat works with
  is at its limit of 40 °C, the rule measures a growth of the index of 0.7 to 1.9 for each kelvin instead of 0.3, and its
  operative setpoints would be 0.6 K off. It was seen only with occupants whose activity was all external work (a work
  efficiency of 1), for whom no temperature below 40 °C gives the setpoint, and with no wrong result.
- **Found right**: 1,046 models of the ACCIS, before and after: only the differences that were decided; `'default'` with
  the setpoints based on the PMV, 22 simulations the same as before; the static setpoints, 80 simulations with comfort
  standards 13 to 16, in which the ventilation setpoint is the middle; the rule with ventilation controls 0 to 4 and with
  the setpoints of the three indices, no mismatch in check 2; the calls in any order; 74 examples of EnergyPlus with HVAC
  systems, 31 refused without a change and, in the others, only the equipment of the zones, its parts and its faults
  gone; and the parametric module.
- **What it left, looked at afterwards**: the rule with the chilled beams of a model, five days with the zones always
  occupied: its windows open in up to 353 of the 720 timesteps, with no mismatch. The two offices of OpenStudio have no
  window that accim opens, and those of the model with electric radiators do not open (below). Four days in EnergyPlus 9.6, 25.2 and 26.1 with the rule, the static setpoints,
  ventilation control 4 and the setpoints based on the PMV: none either. The questions of the console with comfort mode
  0: the same model as with the arguments. The interface: its tests open it.
- **A question for the author, from the radiators**: the zones whose HVAC system only heats do not open their windows
  above the cooling setpoint, in any mode, since accim 0.x ([[../TODO.md]]).
- **Not covered**: whole years of the rule in those versions of EnergyPlus.
- **The tests**: 14 new cases, 12 of which fail with `1f483ee5` (the other two watch that the fixes do not take away too
  much), and two tests that were there with more to check, which fail with it too: that of the models of the development,
  and the one that simulates the models whose equipment was replaced. The whole suites, with the fixes of 7.29 too:
  below.

### 7.29 The fixes of 7.28 and the checks of the arguments: a second independent review (2026-12-29)

One reviewer, with experiments (EnergyPlus 25.1), on the fixes of 7.28 and on the pending task of what EnergyPlus and
eppy say ([[../DEVLOG.md]], 2026-12-29), before any commit. Fifteen findings, all reproduced and fixed.

The VRF systems of accim on models with HVAC systems:

- **A setpoint manager of the model on a node list with the name of one of accim (M)**, which are the names of
  DesignBuilder (`<zone> Air Inlet Node List`): the list stayed, accim wrote its own, and EnergyPlus stopped with
  "Duplicate name found for object of type NodeList". **The same in a second call (M)**, with a manager of the user on a
  list of accim. *Fixed*: those lists go in any case, and the nodes of a manager are those of the list that the model
  had.
- **An outdoor air node that only a sensor of the EMS reads (M)** went, and EnergyPlus stopped, and so did **that of an
  outdoor unit of accim to which the user had given another node (M)**, in a second call. **That of a refrigeration
  condenser that is outdoors (L)** went too, since the name of its field ends in `_Node_Name_or_Zone_Name`; EnergyPlus
  ran. *Fixed*: they stay.
- **The warning of what names what went said nothing (L)** of the EMS sensors of a manager that went with the nodes,
  with which EnergyPlus stops, nor of the objects of the external interface. *Fixed*.

The models of the development with the changeover:

- **The parameters of the minimum and the maximum of the setpoints, the outdoor metric, the regimes, the limiter and the
  static setpoints, and those of the setpoints based on the PMV, changed them (L)**, and so did **the setpoints of the
  hooks and `add_vrf_system()` (L)**, or they stopped with another message. *Fixed*: `check_no_changeover()` comes first
  in all the parameters, which a test goes through one by one, so that a new one does it too, and in what adds
  setpoints.
- **`AddAccis` with `setpoint_type='pmv'` wrote the output IDFs of a model with the changeover of the setpoints based on
  the PMV (L)**. *Fixed*: it leaves it out, with a warning.

The checks of the arguments:

- **`zone_arguments` were not checked (M)**: a text (`custom_slope='steep'`) got to the EMS, and EnergyPlus stopped.
  *Fixed*: `check_zone_arguments()` checks them, with the name of the zone.
- **A zone given by two of its names, each with one of the differences of the opening factor (L)**: each half was
  checked with the values of the call, so a right pair was refused, and a wrong one was taken. *Fixed*: the check of
  each zone comes after its names are resolved, before any output IDF is written.
- **Three refusals too many (L)**: the arguments that the prompts replace, when they ask for them; and a `Decimal` or an
  array of numpy without dimensions, which worked before. *Fixed*.
- **The text of a number passed the check and was a `TypeError` afterwards (L)** in `setpoint_tolerance_start` and
  `setpoint_tolerance_step` of `AddAccis`, and in `setpoint_accuracy` and `setpoint_tolerance` of `modify_accis()`; and
  **`vrf_eer` and `vrf_cop` were not checked (L)**. *Fixed*: the text is taken as its number (`as_numbers()`), also in
  these two.
- **The reason to refuse the two differences swapped (L)**, in [[decisions.md]], was true of ventilation controls 2 and
  3 only. *Corrected* there: they stay refused with any of them, as the prompts do.
- **Found while fixing them, and fixed**: with `setpoint_accuracy=0`, EnergyPlus stops too (the EMS divides by it). Only
  the negative ones were refused, although the manual says "greater than 0"; now `modify_accis()`, `AddAccis`, the
  parameter of the studies and `print_setpoint_ems_code()` refuse it, and `drop_invalid_param_combinations()` leaves it
  out.

The rest:

- **Found right**: the outputs that are requested in one call and in two, with ventilation controls 0 and 4, with
  `'default'` and `'rule'` and with the setpoints based on the PMV (28 cases): only those of the rule and of the
  automatic opening that the second call requested at the other frequencies are gone. The models that accim writes: the
  same bytes as before for the five examples of EnergyPlus of seven that the published code could write; the other two,
  `LookupTables.idf` and `RefrigeratedWarehouse.idf`, are written now, whole. The numbers in the examples of the
  documentation and of the notebooks: none is refused. The models of the development without the changeover are taken.
- **Left as it is**: `accim.sim.apmv.set_pmv_input_parameters()`, which only gives values to the `People` objects, takes
  the models with the changeover, as the generic utilities do.
- **Not covered**: other versions of EnergyPlus than 25.1, whole years, a real study with besos, and the `SpaceHVAC`
  objects without an air loop (the only example that has them has one, so it is refused). A study with only one of the
  two temperature differences as a parameter can still give it the value that the model has for the other one, and
  EnergyPlus stops in that simulation: `drop_invalid_param_combinations()` compares them when the plan has both.
- **The tests**: the new ones fail with the published code or with that of before these fixes, but those that watch that
  the checks do not refuse too much. Two older ones of `test_deprecation.py` failed with the fixes, because their
  stand-in of an EMS program had no list of values, which `check_no_changeover()` reads; it has one now. The whole
  suites, on a frozen copy with the fixes of 7.28 and 7.29: without EnergyPlus, 2,675 passed and 265 skipped; the same
  tests with it installed, 2,936 passed and 4 skipped; those that simulate with it, 713 passed and 3 skipped. None
  fails.

### 7.30 The mean outdoor temperatures, the limits and the hours of the comfort standards: an independent review, and its fixes (2026-12-29)

One reviewer, with experiments (EnergyPlus 25.1, and models written with accim 1.1.0), on the two decisions of that day on
the comfort standards ([[decisions.md]], 2026-12-29), before any commit. Ten findings, all reproduced and fixed, with
`tests/core/test_review_2026_12_29_comfort_standards.py`:

- **GB/T 50785 (4 and 5) with a `heating_setpoint_minimum` of 20 °C (I) or 18 °C (II) always stops EnergyPlus (H)**, in
  the zone sizing: the mean is 0 °C there, so the cooling setpoint is at its lowest (19.9 or 17.9 °C with the
  tolerance), and the minimum crosses it. `warn_crossed_setpoint_limits()` only looked at the run period, with `epw`.
  *Fixed*: it calculates the setpoints of the sizing calculations too (`_sizing_setpoints()`), without the weather file.
- **The HVAC systems of 4 and 5 were 20 to 29 % larger than before, and 30 to 54 % larger than what the zones need (M)**,
  since PMOT is 0 in the zone sizing in every comfort standard and version. *Fixed*: there, the mean that the EMS
  calculates is that of the design day (`DesignDaySum`, `DesignDayHours`). The comfort standards that read RMOT or PMOT of
  EnergyPlus are sized with the setpoints of 0 °C outdoors, as since accim 1.0: that is for the author ([[../TODO.md]]).
- **A model of accim 1.0 or 1.1 in mixed mode in which a zone gets another comfort standard (M)**: `SetVST` was written
  again, and the ventilation setpoint of the zones with static setpoints, and with 4 to 6 and 10, changed without a
  warning. *Fixed*: `standards_with_other_setpoints()` compares it, and the warning names it.
- **The first running mean of 13, 15 and 16 on a model that began with the weather file (M)** was that of α = 0.8.
  *Fixed*: it is calculated again from the 30 daily means that the program keeps; also with the parameter `custom_alpha`
  of a study.
- **From 3 to the custom model with `modify_accis()` (M)**, the zones kept the mean of 3; **and from 13 to it (M)**, with a
  `custom_outdoor_metric` and no `custom_alpha` or `custom_days`, those of 13. *Fixed*: `left_metric_inputs()` knows the
  means of the weather file and those of the comfort standards of the user too, and what is not given is the default.
- **Comfort mode 0 of 11 was taken in the models of 1.0 and 1.1 (M)**, whose code has no setpoints for it: EnergyPlus
  stopped. *Fixed*: a subprogram without setpoints for the mode counts as a comfort standard without code.
- **A `modify_accis()` that fails left the model without the programs of the setpoints (L)**, for instance with `epw` and
  without a RunPeriod. *Fixed*: what can fail comes first.
- **The parameters of the outdoor metric before `comfort_standard` in a study (L)** were lost. *Fixed*: a `ValueError`
  (`check_order()`).
- **The documentation (L)**: the lowest cooling setpoints of category II of 4 and 5 in a year (20.7 and 18.1 °C), the
  limits of 18 and 20 in the comments, and the error of a zone edited by hand.
- **Not covered**: simulations with the existing HVAC systems, the windows of the interface, run periods across the new
  year, and daylight saving time (7.36 looked at it).

### 7.31 The zones that nothing cools, an independent review (2026-12-29)

By a reviewer who had not written it, before joining it with the rest: 38 changes that break the code, one at a time, the
743 example files of EnergyPlus 25.1, the simulations of two weeks and of a year again, and the texts.

- **The zones of the `HVACTemplate` objects were left without cooling with the setpoints based on the PMV (H)**: those zones
  have no equipment until EnergyPlus expands the objects, so they counted as zones without any. With templates of ideal
  loads, a week of May in Seville, the windows were open in the 60 occupied hours and the cooling was 0 (288.6 and 211.3
  kWh before the change). *Fixed*: the zones and the plenums that they name can be cooled, but with
  `HVACTemplate:Zone:BaseboardHeat` alone.
- **The zones that something cools without being in their equipment list (M)**: those of a group of ventilated slabs. *Fixed*,
  with the others of that kind: radiant systems and slabs in the list of another zone, cool towers, earth tubes, plenums,
  and the leaks of the terminals of EnergyPlus 26.1. A test reads the IDDs installed, and fails with an object that names a
  zone and is not in its table.
- **Check 2 passed a zone with `'rule'` whose windows never opened (M)**, also before this change: it left out the timesteps
  that depend on what the warm-up days had measured. *Fixed*: they are compared with the decision that the EMS reports.
- **Check 2 follows the programs of each zone, whatever its equipment is (L)**. *Changed*: a note of the summary names the zones
  whose programs are not those of their equipment, which is not a mismatch.
- **Five holes in the tests** (loops of two branches, the regimes `hvac_off` and `hvac_on`, check 2 with the setpoints based on
  the PMV). *Added*. Of 54 changes that break the final code, the tests that do not simulate notice 53, and the other one
  changes nothing that can be seen.
- **Six texts with the condition of before (L)**. *Fixed*.
- **Found while fixing it: with the aPMV those zones kept their windows closed (H)**: PMV/(1 + λ·PMV) changes its sign with a
  PMV above 3.4 in the heating season, and a very hot zone looked very cold. A year in Seville: open in 27 and 32 of the
  3,120 occupied hours, and now in 3,067 and 3,089. *Fixed* in the programs of these zones; in those that can be cooled, and
  in the output `aPMV_<zone>`, the formula is as it was.
- **For the author** ([[../TODO.md]]): the ventilation controls 2 and 3 open the windows less the hotter the zone is; condition
  4 of `'rule'` closes them in cold weather although the zone is hot; an ideal loads system limited to 0 W, and radiators
  with a central ventilation, count as cooling.
- **Not covered**: a real model with radiators and central ventilation, thermostats with one heating setpoint only, and the
  simulations with other versions than 25.1 (of 9.4 and 26.2, which zones they are).

### 7.32 The user guide, read against the code (2026-12-29)

Two readers, sentence by sentence, who ran the examples and most of the statements: `4_detailed use.md` whole (section
4.10, the interface, against its code, without opening it), the README, and the pages 1, 2, 3, 5 and 9.

- **56 corrections**, 30 of them up to section 4.3 ([[../CHANGELOG.md]]). Those that could give wrong results to who
  followed the page: ventilation control 1 in natural ventilation; in which HVAC modes the minimum outdoor temperature,
  the maximum wind speed and the offset of the ventilation setpoint act; the setpoints of the comfort modes 1 to 3 out of
  the applicability limits; the example of a Python function during the simulation (section 4.9), which changed a variable
  that no thermostat follows; the PMV setpoint of cooling with an expectancy factor (0.571, not 0.714); and the tolerances
  of the aPMV setpoints, which narrow the band.
- **Defects of the code that they found, fixed**: category 0 of EN 16798-1 and ISO 7730 stopped EnergyPlus (M); negative
  limits of the outdoor air (L); `run_ep(energyplus_version=...)` with the models of another version (M); the arguments of
  the call that the prompts replaced without asking them (M); the files that `idfs` leaves out in silence (L); the table
  of `verify_accim_simulation()` without columns when all passes (L); messages in Spanish (L); and `Table`, which added up
  over time the outputs without units and took any value of its arguments (M, 7.34).
- **For the author** ([[../TODO.md]]): the ventilation setpoint of comfort mode 1 of EN 16798-1 and ASHRAE 55 from 7 to
  15 h out of the applicability limits, 35 °C.
- `tests/core/test_detailed_use_page.py` compares the tables of the arguments and of the comfort standards, and the
  examples, with the code.

### 7.33 The parametric and optimisation module: what 7.7 and 7.18 had not read (2026-12-29)

One reviewer, on `parameters.py`, `params_dicts.py`, `param_accis.py`, `param_apmv.py`, `analysis.py`, `objectives.py`,
`idf_outputs.py`, `comparison.py`, `mn_filter.py`, `csv_filter.py`, `hourly.py`, `set_setpoints.py`, `summary.py` and the
page of the module, with small studies and EnergyPlus 25.1. Fixed, each with tests that fail with the code of before:

- **The hourly tables took each row of a CSV file for an hour (H)**, whatever it was: with the outputs of each timestep,
  576 rows labelled until 22 February for four days, and 4.18 MJ of electricity on 30 January instead of 178.0; with daily
  outputs, four days as four hours; with design days, their hours as those of January; and two models with other run
  periods, with the dates of the first one. The daily, monthly and run period tables, the plots and the indicators are
  made from them.
- **`{'comfort_standard': [1, 2]}`, the example of the page, stopped EnergyPlus (H)**: the category of the predefined
  models does not exist in ASHRAE 55. `hvac_mode` 3 ended with other results and no message.
- **`normalize_outputs()` divided what is not an energy (M)**, and the analyses after it did not find their columns (M).
- **`run_clustering()` (M)** with repeated labels in the index gave the clusters of a weather file to another one.
- **The combinations dropped as repeated that no other row repeats (M)**, and those without a value, in silence.
- **A parameter that sets two values, after one of them (M)**: the rows that differed in it were the same simulation.
- **`compare_with()` and `compare_simulation_instances()` (M)**: four errors, and a tolerance that was not that asked for.
- **The outputs of the models (M)**: `select_outputs()`, the meters by model, `mode='replace'`, the preflight.
- **Low**: the parameters of the PMV in models without those setpoints; `min_opening_factor` out of 0 to 1; dates and
  names in the options; a floor area of 0; `MNFilter.from_data()` in silence.
- **Found right**: with 14 comfort standards, the models that the parameters give have the same EMS objects and inputs as
  those of `modify_accis()`; the checks of the mixed mode in a study; the name, the modifier and the docstring of the 87
  classes of `parameters.py`; the defaults of the custom model in the page; and a whole study with its example.
- **For the author** ([[../TODO.md]]): the arguments that a study does not vary have the defaults of
  `add_accis_to_idf()`, not those of `AddAccis()` (128.7 against 120.0 kWh in three days of July), which the page says now;
  and nine smaller ones.
- **Not covered**: `patches.py`, `worker.py`, `checkpoints.py`, `optimisation.py` (but for lines 505 to 580),
  `file_cleanup.py`, `preflight.py`, `sampling_plans.py`, `param_hooks.py`, `param_set.py`, and the rest of `sampling.py`
  and of `main.py`; the optimisation algorithms, run only in part.

### 7.34 The figures of the parametric module and of `Table`: what nobody had read (2026-12-29)

One reviewer, on `plotting.py`, `hourly_plotting.py`, `_pareto.py` and `categories.py` of
`accim/parametric_and_optimisation`, the figures of `accim/data/postprocessing/main.py` with what prepares their data, and
two pages. Each figure was drawn from a small table with a known answer, and the values read back from the figure. Fixed,
with 125 tests (112 fail with the code of before; the others are controls):

- **High (the figure or the number is wrong, without a message)**. In the hourly ones: the panels of a row with their own
  scale and no numbers (`plot_hourly_period`); the floor area of the first building for all of them; the axes of the
  weather variables swapped (`plot_hourly_scatter_matrix`); two cases with one colour (`plot_load_duration_curves`); the
  energy of the outputs in W, 1000 times too high (`compute_hourly_indicators`); the series by weather file by position,
  so that a run of July got January; `Seville` taken for `Seville_2050`; the months of filtered or half-hourly tables; the
  degree hours times 100, and evaluations not drawn (`plot_comfort_screening`); the lowest edge of the bins, left out. In
  those of the results: every output divided by 3.6e6 (`plot_categorical_boxplots`); the colours chosen in each subplot;
  both axes with the heating (`plot_best_compromise_solutions`); the first of several rows (`plot_parametric_contour`);
  and a setpoint in °C drawn as energy. In `Table`: what was left of RES-03, and the missing values drawn as zeros.
- **Medium and low**: legends with the groups of the first panel only, colours repeated from the ninth case, sizes of the
  legend of the front, `errorbar=None`, curves in the order of the rows, secondary axes without numbers, repeated labels
  in the index, more than five weather files, and tables of one simulation.
- **`Table` added up over time the outputs without units (M)**, and those of several groups of occupants, also their
  temperatures; and **took any value of its arguments (M)**.
- **Checked against EnergyPlus**: with the outputs that it says that it averages or adds up (`SetupOutputVariables.csv`,
  8.9 to 26.2), `Table` treated otherwise 363 to 409 of each version, and now 5 to 14, declared oddly there.
- **For the author** ([[../TODO.md]]): `People Occupant Count_<zone>` declared `Summed`, the combinations without
  simulations as zeros in `wrangled_table(reshaping='pivot')`, and five on the look of the figures.
- **Not covered**: `add_trend='lowess'`; the rest of `wrangled_table`; most of the images were checked from what they draw,
  not looked at.

### 7.35 The notebooks of the documentation, against the code of today (2026-12-29)

The 27 pages had been executed on 2026-12-23 (7.19), before the outdoor means, the static setpoints and the ventilation
setpoint of 2026-12-28 and 2026-12-29. One reviewer: 412 calls to accim bound to the signatures of today; the models of
nine notebooks generated with the code of 2026-12-23 and with that of today, and compared; and what the texts say.

- **42 replacements in 30 cells of 12 notebooks**, and in their pages: texts, comments, and the outdoor metric of the x
  axis of the full example. No output was changed by hand.
- **The dynamic clothing model with thermal comfort thermostats stops EnergyPlus (M)**, found in the notebook of the PMV
  setpoints. *Fixed*: accim refuses it (`check_dynamic_clothing()`), tried with 9.4, 9.6, 25.2, 26.1 and 26.2.
- **Seven pages were executed again on 2026-12-29** (`full_example_IBPSA`, `using_comfort_standard_registry`, `wf2`,
  `using_addAccis`, `using_Table`, and those of the aPMV and the ePMV), and their texts with figures read again. The
  results change in the first three. In the full example, the adaptive setpoints need 18 to 70 % less energy than the
  static ones (19 to 63 % before), and its text has the new figures. In the registry, the VRF systems of JPN Aqilah 2025
  and JPN Rijal use 10,133 and 7,314 kWh instead of 12,270 and 9,460, mostly since EnergyPlus sizes them with the mean
  of the design day (7.30). In `wf2`, mixed mode saves 6 and 9 % on average, as its text said. The other 20 are those of
  2026-12-23: what their models run has not changed (page `02` prints the list of the parameters without the new ones).

### 7.36 The interpreter of Erl, the preview, the sizes, the discomfort indicators and the options of the EMS (2026-12-29)

One reviewer, on 18 modules that had been skimmed or had grown after their sweep: `utils/ems_code.py`; `sim/preview.py`,
`results_size.py`, `schedule_files.py` and `people.py`; `run/results_size.py`; `drift_limiter.py`,
`long_term_discomfort.py`, `setpoint_limits.py`, `static_setpoints.py`, `thermal_comfort_zones.py`, `previous_accis.py` and
`erl.py` of `sim/ems`; and the indicators of `data/postprocessing`. No finding gives wrong results in common use.

- **The indicators of `Table` stopped with the zones that it names after their spaces (M)**, the conventions of
  OpenStudio. *Fixed* (`_zone_column()`), without taking the columns of another zone whose name begins with the same text.
- **`setpoint_accuracy` above 70 million (L)**: `@Round` of EnergyPlus gives integers of 32 bits, so the cooling setpoint
  was -21.47 °C in the outputs, and in mixed mode EnergyPlus stopped. *Fixed*: 10 million at most, and the interpreter
  rounds as EnergyPlus.
- **The interpreter took blocks that EnergyPlus refuses (L)**. *Fixed*: `ErlSyntaxError`.
- **Found right**: the interpreter against EnergyPlus 25.1 in 3,300 random expressions and 600 random programs;
  `compute_setpoints()` in 7 models with 10 comfort standards, 1 to 60 timesteps per hour and six run periods; the
  indicators of 6 of those runs, calculated apart; the estimated sizes; and the hours of the static setpoints with
  daylight saving time, which are those of standard time (the page says it now).
- **Left** ([[../TODO.md]]): the size that `AddAccis()` prints does not count the outputs that come after the estimate
  (2.6 to 9.7 % less).

### 7.37 The graphical user interface, against the functions of today (2026-12-29)

`accim/gui` was read in full on 2026-12-22 (7.11), and the functions that it calls have changed since. One reviewer, who
compared what the forms give with the signatures (`inspect`) and tried the values of the fields in the functions. Fixed,
with 30 cases that fail with the files of before:

- **The custom model of a zone had setpoints of 0 °C (H)**: the comfort standards of the zones did not count for what the
  form gives and enables. The weather file was left out in the same way.
- **`drift_mode` of a zone could not be given (M)**; **a decimal comma made two numbers (M)**; **`name_suffix` with `:` lost
  the output IDF (M)**; **the parameters of a study that are codes had no names, and took any number (M)**.
- **Low**: the input IDFs left out were only in the log; what *Preview* did not check; the values given twice; the relative
  working folder; a thread that does not start; and the texts of the ventilation controls.
- **Defects of the functions that it found, fixed by the main session**: the custom model without coefficients, the suffix
  of the names, the repeated values, the windows of the zones checked late, and the impossible values of
  `set_pmv_input_parameters()`.
- **Found right**: the names, the defaults and the types of the arguments; no script is written; what happens when a task
  fails or the window is closed.
- **How the window looks**, which the reviewer did not cover (it was only used hidden): the main session took pictures of
  the eight tabs. At the size with which it opens, the first one cut the names of the ventilation controls 0, 1 and 4, as
  it did before that day, and a button. The other texts are whole, and a test measures them all on Windows. With the
  fonts of a screen at 125 and 150 %, 11 and 21 texts were cut, since the size of the window was in pixels: it follows the
  scaling now, and none is.
- **Not covered**: Linux and macOS.

### 7.38 The EMS objects of its own that a model has, and the names of accim (2026-12-29)

What 7.25 confirmed and left. `accim/sim/ems/own_names.py` (new) refuses, before it changes, a model whose own EMS objects
have names that it cannot share with those that the call writes; written by one agent, with 103 tests, and read whole by the
main session before it was joined with the rest.

- **What happened before**: with EnergyPlus 25.1, in 18 cases, a sensor `DesignDay` of the model kept the windows closed, a
  counter `n` had a mean of 18.7 instead of 72.5, a program that set `OutT` lowered the cooling setpoint by 2.6 K with the
  metric `rmot_alpha`, and a program `SetAST` stopped EnergyPlus; none of them gave a message of accim.
- **Found while testing, and fixed**: the first version refused `AtticRoof_RadiantBarriers.idf`, whose program sets its `n`
  before it reads it, since the compiler of `erl.py` does not read some functions of EnergyPlus (the module reads the
  statements by itself now); the list of the programs of accim lacked `correct_activity_<people>`; and a model refused for
  the names of an option still counted in the table of the sizes of `AddAccis`.
- **Found right**: none of the 52 example files of EnergyPlus 25.1 with EMS objects of their own is refused, and the output
  models of nine configurations of the golden master have the same bytes.
- **Left**, in the docstring of the module and in [[../TODO.md]]: an actuator with another name on a component that accim sets;
  the global variables that a Python script uses through the API; and the names of the local variables of accim in a model that
  already has the ACCIS.

### 7.39 The size of the HVAC systems and the ventilation setpoint of comfort mode 1, an independent review (2026-12-29)

By a reviewer who had not written them: some 80 yearly runs with EnergyPlus 9.6 and 25.1 in five climates, the traces of the sizing with the Python API, a real 9.0.1, the models of accim 1.0.0, 1.1.0 and of the branch, and the corrections of the first five findings, reviewed again.

- **The existing systems lose more than their loads (H)**: those of the sample with packaged units (supply air at 14 °C), 31 to 37 % of their capacity with loads 14 % smaller, since the air flow is the load divided by the difference between the setpoint and that temperature. Occupied hours of a year more than 0.5 K above the cooling setpoint, of 6,240: 0 to 40 in full air-conditioning and 20 to 462 in mixed mode in Chicago, 0 to 33 and 15 to 704 in Seville. The figures with which it was accepted were of the VRF systems of accim. *Decided by the author* on 2026-12-30: those systems, and the VRF systems of accim with a supply air temperature, keep the size of accim 1.1.0 (`notes/decisions.md`).
- **EnergyPlus 9.1 to 9.3 stopped with every output IDF (H)**: `TimeStepNum`, in the condition of the first timestep of the day, is a variable of the EMS since 9.4. *Fixed*: the hour and the minute; the sizes are the same digit by digit with 1, 2, 4, 6, 10, 20 and 60 timesteps per hour.
- **`add_accis_to_idf()` and `modify_accis()` on a model of the branch without the new program gave models with which EnergyPlus stopped (H)**, two cases: `SizingDone` and `OutdoorStarted` without a value. *Fixed*.
- **The ventilation setpoint of the custom model with an outdoor metric in the models of earlier versions (M)**: PMOT was compared with the limits, without a message. *Fixed* in the output IDFs of `AddAccis` and then in the models with the code of all the comfort standards, with the hour counters of those of 1.0 and 1.1.
- **The runs of one study sized in two ways (M)**: `comfort_standard` and the outdoor metric as parameters, on a model of an earlier version. *Fixed*, with a warning.
- **The check of the setpoints that cross had the daily profile of the ASHRAE handbooks before 2009 (M)**: 28.35 instead of 28.82 °C, so a maximum between 23.2 and 23.4 °C stopped EnergyPlus without the warning. *Fixed*; 9 cases agree with EnergyPlus.
- **Five sentences of the guide (L)**: ESP CTE does cool from 7 to 15 h, the figures of two weather files of Seville together, what the systems are sized with, the crossing of the setpoints in the sizing, and the design day of GB/T 50785. *Fixed*.
- **Tried without finding anything**: the six installed versions from 9.4 to 26.2; 1 to 60 timesteps per hour; design days in another order, one only, `SizingPeriod:WeatherFileDays` and `WeatherFileConditionType`; `Run Simulation for Sizing Periods`, the HVAC sizing simulation and the pulse of the component loads; two run periods; daylight saving; the averaging window; the Python API, twice in one process; the names of a model with an EMS of its own; the VRF systems of accim in five climates.
- **Not covered**: a real 9.1, 9.2 and 9.3; the southern hemisphere, other existing systems (fan coils, VAV, ideal loads), and the notebooks.

### 7.40 The notebooks with the automatic opening of the windows, read against their results (2026-12-31)

One reviewer that had not written them: the texts of the 12 pages against their tables and figures, the numbers
calculated again from the saved results, every figure looked at, and the year of the two rows of the figures of 11
simulated with the outputs of each timestep (ventilation control 4 with 2 and 6 timesteps per hour, and 0 with 2).

- **No number of the pages was wrong.** The nine corrections proposed are applied.
- **The cause of the falls of temperature of 11 (M)**: its text and the logs said that it was the wind from behind the
  opening, which explains 17 and 48 of the 58 and 115 hours of the year with a fall of 2 K or more below the ventilation
  setpoint. With the calms and the wind that rises, the changes of the wind explain 45 and 96. *Fixed*, and said in
  section 4.2.8.2 of the detailed use.
- **Three sentences that were half true (L)**: with control 4, an open window does not close at the ventilation setpoint
  (11); the heating with a wider band (11); and which pairs of `wf2` use more electricity with control 0. *Fixed*.
- **A figure of `wf2` that nobody could read (L)**, also in the earlier pages: the names of the comfort models were one
  over another. *Fixed* (`aspect=2.2`), and the notebook run again.
- **The page of 09 had the results of 02 and 07 of before (M)**: it reads them. *Fixed*, run again.
- **Four details (L)** of the registry, 01, 11 and `wf2`. *Fixed*.
- **Not covered**: whether the days of the cooling season explain a part of what `wf2` gives to the climate, and 11 with a
  minimum outdoor temperature offset of 7 K, which was only compared with the simulations of the session.

### 7.41 The dates of the hourly tables, an independent review (2026-12-31)

One reviewer, on the first correction of the dates of a run period over the end of the year: 99 simulations of the sample
model with EnergyPlus 25.1, from 2 to 730 days, whose tables were compared row by row with the records of the ESO files,
read without accim. The layout of the monthly files was looked at in 9.4, 9.6, 25.1, 25.2, 26.1 and 26.2.

- **The correction was right where it was written for, and not enough (M)**. Each of these had other dates or values,
  without a message. *Fixed*, with tests that fail without each fix:
  - the hours after 28 February of the second year (792 of 3,720, from 30 October to 2 April), and a leap year and an
    ordinary one in the same study (7,344 of 8,760);
  - several run periods in a model (168 of 240), and one of more than a year (all of them);
  - the hourly values of the cells (`return_time_series`), dated from the first row of the CSV file;
  - the files with monthly outputs only: a design day of 21 July was the run period of 1 to 7 July (95 MJ for 485), and an
    ESO file without its eio file still gave the last month;
  - the sizing periods with days of the weather file, taken for run periods (216 hours for 168);
  - the indicators and the series that the figures read from the files (1,128 hours for 1,056), the open part of RES-19.
- **EnergyPlus closes the February of the second year on the 28th (M)**, and counts the 29th with March, or as another
  February if it is the last day. *Read so* now.
- **The correction itself broke two things (M)**. With the hours in the order of the simulation, those of a run period of
  July to June had the running mean of the weather file from 1 January in `compute_hourly_indicators()`: 8,106 Kh outside
  category II instead of 1,189 (calculated again without accim). And the ESO files with several run periods and daily or
  monthly outputs only gave no table. *Fixed*, before it was in the repository.
- **`Table` was right (M)**: it already had the rows in the order of the simulation, so the running mean of its indicators
  of indoor adaptation too.
- **Two numbered tests that nobody ran (M)**, of `10_test_outputs_preflight.py`: they failed since `2ee8e81f`, because the
  study needs the ACCIS that they did not add. *Fixed*; pytest does not collect those files unless they are named.
- **Limits that stay**: without the eio file, a CSV file does not say a design day next to the run period, run periods
  simulated in another order, or a run period of 1 July to 30 June (its rows are those of a calendar year). In the ESO
  files, the second of two run periods whose dates go back is of the next year. With ISO 8601 dates
  (`OutputControl:Timestamp`), EnergyPlus writes the years and every row in the order of the simulation, which would remove
  these limits, but accim does not read them.
- **Not covered by the reviewer**: daylight saving time, the HVAC sizing simulations, the annual outputs of the ESO files
  (EnergyPlus 25.1 stops with them in this model), and the figures of the tables with several run periods, beyond their
  tests. All but the values of the annual outputs were looked at afterwards; daylight saving time and those figures are right.
- **The HVAC sizing simulation (M)**: EnergyPlus (8.9 to 26.2) goes through the list of environments several times and
  writes it in the eio file each time, so accim took the design days for environments simulated after the run period. The
  new code left their two days out of the table of a year (8,712 rows of 8,760), also in `Table`; the code before only gave
  a false warning. And if the sizing periods are not simulated, the eio file does not list the design days of that
  simulation, which were rows of the hourly table before too. *Fixed*: an environment was simulated the time that its
  warm-up days come after it, and the data of those design days ('Environment:Design Day Misc') say their dates.
  EnergyPlus 9.4 and 9.6 do not end the lines of the special days, so the next environment is in them; it is read there.
- **627 simulations more, of the example files of EnergyPlus (M)**: random samples of those of 8.9, 9.4, 9.6, 25.2 and 26.2,
  with their own sizing and sizing periods, 1 to 3 run periods and outputs of each timestep, hour, day, month, run period and
  year. Their 3,144 hourly, daily and monthly tables, from the CSV and the ESO files, against the records of the ESO files,
  read without accim. In the first sample, of 139 simulations, 86 had some wrong table with the code of `80e920f8`, and 13
  with the corrections of the reviewer, because of the design days of the previous point and of this:
- **EnergyPlus 9.6 to 26.2 writes the value of the first output one column late where it is alone in its row (M)**
  (` 07/01  01:00:00,,17.075`; every pair of frequencies was tried with 25.2; the files of ReadVarsESO are right). The files with
  one output had no dates for pandas, and a monthly output after a daily one had its values. *Fixed* in every reader of accim
  (`simulation_csv.read_energyplus_csv`). No table of the samples is wrong now.
- **A third review, of that reader (M)**: its first version took a value alone for that of the first output if this had the
  shortest frequency. It moved values of the files of EnergyPlus 9.4, which has nothing out of place (up to 23 of 336 hours
  and 9 of 14 days), and got wrong an hourly output beside one of each step of the systems (`Each Call`), in either order:
  the last step of some hours has the minute before (07:59), so the row of 08:00 has the hourly value only. *Fixed*, before it
  was in the repository: the dates of the rows say whose each value is (`late_values`), and a row with the first output
  alone in its own column says that the file has nothing out of place. The reviewer found right the environments of 651
  simulations, 354 filtered copies, the files of ReadVarsESO and others made up.
- **The outputs with a schedule of their own (M)** (found by the same review): if the schedule leaves values out, EnergyPlus
  (9.4 to 26.2) writes the others in its CSV file from the first row, one after another, with the dates of others, and
  without the schedule in the name. Beside another output of the same frequency, nothing in the file says whose a value
  alone is. *Not fixed*: a warning. Of 15,788 CSV files of simulations, 286 have such outputs: the 18 whose schedule leaves
  values out give it, and the others, always on or written by ReadVarsESO, are right. One of the 18 is a simulation of the
  day before, whose values of 29 March are on 1 January. The tables of the ESO files are right.
- **Random outputs, for that reader (M)**: 150 simulations of example files of EnergyPlus 9.4, 9.6, 25.2 and 26.2, with one to
  four outputs of random frequencies and order, some with a schedule, and 1 to 12 timesteps per hour. Of their 324 outputs
  without a schedule, pandas gives 95 wrong, and accim 2, both with the warning. In 54 more over the end of the year, the last
  step of 31 December was taken for the value of a run period that goes on in January (*fixed*: 108 outputs, none wrong).
- **Spoilt files, for that reader (L)**: a row without its date stopped it with a monthly output in the file, with pandas 3
  (`astype(str)` leaves it empty), and the code before did not stop (*fixed*). Then 26 files of those simulations, with and
  without their eio file, with a row less, twice, without its date, with an odd one or with commas only, without the last
  rows and without blanks: of their 1,664 hourly, daily and monthly tables, none is an error in either version.
- **Limit that stays (M)**: the HVAC sizing simulation of a model whose sizing periods are days of the weather file
  (`SizingPeriod:WeatherFileDays`), which no example file has. EnergyPlus (25.2) never lists those passes, and repeats dates
  in them; their hours stay in the hourly tables, with a warning (`TODO.md`).
