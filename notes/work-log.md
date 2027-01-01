---
title: Work log
type: log
tags: [vault, work-log]
created: 2026-09-13
---

# Work log

Reverse-chronological session log (most recent first). Each entry should be
short: objective, affected files, finding or decision, validation, next step.
Use [[templates/daily-note.md|the daily-note template]] to start a new entry.

This log is a lightweight, session-scoped complement to the repository's
existing tracking files — it does not replace them (see
[[decisions.md#2026-09-13 — `notes/work-log.md` complements, not replaces, existing tracking files|the related decision]]).

## 2027-01-01 — The reviews of the whole package, the small pending tasks, and the checks of the whole (same branch)

- **Objective**: to go on without the author, after the change of the default of the ventilation control: the entries of `TODO.md` that did not need them, and reviews of what nobody had read.
- **Affected files**: 351: 8 new modules and 54 new files of tests; the guides; the notebooks, with 25 of their pages run again; and 25 of the 41 golden files.
- **Finding or decision**: [[code-review-2026-12-22.md]], 7.42 to 7.81; [[decisions.md]], the entries of 2026-12-31 and 2027-01-01, provisional. Two errors that accim 1.1.0 has too: the means of the totals of energy of `Table` (half of the real ones), and the models of EnergyPlus 9.1 to 9.3, with which `AddAccis()` stopped. One of EnergyPlus: the weights of the running mean of CEN 15251 in 9.5 and before.
- **Validation**: [[../DEVLOG.md]], 2027-01-01: all the tests, the notebooks, the documentation and six versions of EnergyPlus. GitHub found what they did not: 5 tests that failed with Python 3.14 and on Linux, and 15 with Python 3.9, corrected on the same day.
- **Next step**: [[../TODO.md]]. The author asked that day for the commits and the push, to leave the rest as pending tasks (their answer to the 26 decisions, and six changes that are recommended), and then for the new description of the pull request.

## 2026-12-31 — The automatic opening of the windows, by default in mixed mode (same branch)

- **Objective**: the author left to Claude Code whether `ventilation_control=4` becomes the default ("Haz lo que creas mejor"), and asked to go on with the pending tasks with as many agents as needed.
- **Affected files**: `accim/sim/generation.py` and `accis.py`, `param_accis.py` and `main.py` of the parametric module, the prompts and the graphical user interface; 8 notebooks with their pages; the user guide.
- **Finding or decision**: [[decisions.md]], 2026-12-31, provisional. The full air-conditioning of `vrf_ac` and HVAC mode 0 of `vrf_mm` are not the same: the first one also has the setpoints without occupants.
- **Validation**: [[../DEVLOG.md]].
- **Next step**: the author confirms the default, or it goes back to 0 with one line.

## 2026-12-31 — The dates over the end of the year, and the automatic opening in the notebooks (same branch)

- **Objective**: the two things that the author accepted on 2026-12-30: the dates of the hourly tables of a run period that goes over the end of the year, and `ventilation_control=4` in the examples of mixed mode.
- **Affected files**: `hourly.py`, `utils.py` and `hourly_plotting.py` of the parametric module, `simulation_csv.py`, `outputs.py` and their tests; 12 notebooks with their pages, and the page of 09; one test that failed with Python 3.9 on GitHub.
- **Finding or decision**: [[decisions.md]], 2026-12-31 (which notebooks). [[code-review-2026-12-22.md]], 7.41: the first correction of the dates was not enough, and the other cases are corrected too; and a random sample of the example files of EnergyPlus found what the sample model does not show (a value one column late in the CSV files of 9.6 to 26.2). [[../DEVLOG.md]]: the automatic opening counts on the air of the previous timestep, so a change of the wind still cools the zones too much in some hours, with 2 timesteps per hour.
- **Validation**: the suites without failures: 3,550 passed and 318 skipped without EnergyPlus, and 890 and 3 those that simulate with it. The tables against the records of the ESO files of real simulations, read without accim. Three independent reviewers ([[code-review-2026-12-22.md]], 7.40 and 7.41).
- **Next step**: [[../TODO.md]], the entries [todo] of the parametric module.

## 2026-12-30 — The answers of the author to the seven decisions that the reviews left (same branch; `2ee8e81f`)

- **Objective**: what the author accepted on the evening of 2026-12-29 ("sí a todo"): the size of the HVAC systems, comfort
  mode 1 out of the limits, AUS DeDear, the default ventilation control of the mixed mode of the PMV, the defaults of the
  studies, the zones that nothing cools, and the small things of the reviews.
- **How**: eight agents in parallel, each one in a copy on drive C, and one of them to try to break what the others had
  changed. The main session read every change, joined them one at a time and ran the suites and the notebooks.
- **Affected files**: 52 modules of the package (`accim/sim/ems/design_day_mean.py` and `accim/data/postprocessing/figure_texts.py`
  are new), the user guide, 25 notebooks with their pages, 38 golden files and 56 test files (three are new).
- **Finding or decision**: the independent review measured the new size in the systems with a supply air temperature, which the
  author had not seen: hundreds of hours above the setpoint in mixed mode. Asked again, the author chose it only for the VRF
  systems of accim with a temperature difference ([[decisions.md]], [[code-review-2026-12-22.md]], 7.39).
- **Validation**: the three suites without failures, the golden files compared program by program, and 25 of the 27 notebooks
  executed again ([[../DEVLOG.md]]).
- **Next step**: `TODO.md`: the dates of the hourly tables of a run period over the end of the year (P1), and whether the
  examples of mixed mode take the automatic opening of the windows.

## 2026-12-29 — Eleven agents in parallel: the reviews of what nobody had read, and three tasks (same branch; `50964f9f`)

- **Objective**: what the author asked for that noon, to use the quota: other agents on whatever could go in parallel with the
  three decisions of that morning.
- **How**: a copy of the code for each one on drive C, the same rules for all, and a written report with its evidence. The
  main session read every change, ran its tests, tried again what looked doubtful and joined them one at a time.
- **Affected files**: with the three decisions of that morning, 63 modules of the package, 12 notebooks and 14 of their
  pages, the user guide, and 20 new test files. The tasks: the automatic opening of the windows with the setpoints based on
  the PMV (`auto_opening.py`, `window_rule.py`, `pmv_mixed_mode.py`), the EMS names that a model has (`own_names.py`, new), and
  the zones whose HVAC system only heats.
- **Finding or decision**: [[code-review-2026-12-22.md]], 7.30 to 7.38; [[decisions.md]], the entries of this day. The most
  serious ones gave wrong numbers without a word: the hourly tables of the parametric module with outputs at timestep
  frequency, its hourly figures, and three of the figures of the results.
- **Validation**: in [[../DEVLOG.md]], the entries of this day.
- **Next step**: the author says what they left open: the entries of this day in [[../TODO.md]].

## 2026-12-29 — The zones that nothing cools, in mixed mode (same branch; `50964f9f`)

- **Objective**: the option that the author accepted that morning: with an HVAC system that only heats, the windows open above
  the cooling setpoint too.
- **Affected files**: `accim/sim/hvac/existing.py`, `accim/sim/pmv_mixed_mode.py`, and `program_lines.py`, `programs.py`,
  `window_rule.py`, `auto_opening.py`, `custom_regimes.py` and `mixed_mode_control.py` of `accim/sim/ems`;
  `accim/utils/verification.py` and `ems_code.py`; sections 4.1, 4.2, 4.6, 4.7 and 4.8.3 of the detailed use and the migration
  guide; the golden file `b08`; `test_zones_without_cooling.py` (new).
- **Finding or decision**: [[decisions.md]], the entry of this day, and [[code-review-2026-12-22.md]], 7.31: the independent
  review found that the first version left zones without cooling.
- **Validation**: in [[../DEVLOG.md]], the first entry of this day.
- **Next step**: what is left for the author to say, in [[../TODO.md]].

## 2026-12-29 — The comfort standards, after their papers (same branch; `50964f9f`)

- **Objective**: what the author accepted that morning: the outdoor means, the limits and the hours that some comfort
  standards had and their papers do not, and the two differences between the full table of the setpoints and the code.
- **Affected files**: `standard_lines.py`, `setpoint_lines.py`, `program_lines.py`, `outdoor_metric.py`, `programs.py` and
  `inputs.py` of `accim/sim/ems`; `accis.py`, `preview.py` and `standards.py` of `accim/sim`; `ems_code.py` and
  `verification.py`; the interface, `Table` and `param_accis.py`; the full table and its image; sections 4.2 and 4.3 of the
  detailed use and the migration guide; the golden files; `test_comfort_standards_of_their_papers.py` (new).
- **Finding or decision**: [[decisions.md#2026-12-29 — The comfort standards have the mean outdoor temperatures, the limits
  and the hours of their papers|the decision record]]. Found on the way: `modify_accis` gave the models of accim 1.1.0 the
  objects of a mean that their code does not read, and said that it did.
- **Validation**: in [[../DEVLOG.md]], the entries of this day.
- **Next step**: the author says the weights of comfort standard 14, and the ventilation setpoint of comfort mode 1 from 7 to
  15 h ([[../TODO.md]]).

## 2026-12-29 — The five findings of the review of the decisions of 2026-12-28 (same branch; `8ea5a682`)

- **Objective**: to reproduce, fix and test what the independent review of `1f483ee5` found, to look at what it left, and to
  have the fixes reviewed before any commit.
- **Affected files**: `zone_systems.py` and `vrf.py` of `accim/sim/hvac`; `mixed_mode_control.py`, `previous_accis.py`,
  `pmv_mixed_mode.py`, `pmv_index.py`, `apmv.py`, `build.py`, `comfort_hooks.py` and `outputs.py` of `accim/sim`;
  `verification.py`; `param_accis.py` and `param_apmv.py`; their tests; section 4.1.5 of the detailed use. With the pending
  task on what EnergyPlus and eppy said first ([[../DEVLOG.md]], the other entry of this day): `arguments.py`, `accis.py`,
  `inputs.py` and `ems_code.py`, their tests, and sections 4.2 and 4.9.
- **Finding or decision**: [[code-review-2026-12-22.md]], 7.28 and 7.29, and [[decisions.md#2026-12-29 — What the review of the
  decisions of 2026-12-28 found: the nodes of the equipment that goes, the exhaust fans of the AirflowNetwork, and the
  models of the development|the decision record]]. Found on the way: with radiators, the zones in mixed mode reach 51 °C in
  May in Seville with their windows closed.
  While the suites ran, the full table of the setpoints and its test (the running means of 36 rows), and the papers of the
  comfort standards 2, 3, 6 and 9 to 20 ([[comfort-standards-check-2026-12-22.md]], "Second reading"): six of them read
  another running mean than that of their paper.
- **Validation**: in [[../DEVLOG.md]], the entries of this day.
- **Next step**: committed when the author asked for it. They accepted what was proposed for the zones whose HVAC system
  only heats, the differences of the comfort standards with their papers and those of the full table of the setpoints with
  the code ([[../TODO.md]]): that comes next.

## 2026-12-28 — The decisions of the author on mixed mode, the static setpoints, BRA Rupp and the VRF systems on models with HVAC systems (same branch; `1f483ee5`)

- **Objective**: the code, the tests and the documentation of what the author answered that evening to the ten questions
  that were left.
- **Affected files**: 95 changed, 4 new and 5 deleted (`accim/sim/ems/changeover.py`, its tests and its golden files);
  `window_rule.py`, `program_lines.py`, `setpoint_lines.py` and `previous_accis.py` of `accim/sim/ems`; `accim/sim/pmv_mixed_mode.py`; `accim/sim/hvac/vrf.py`
  and `zone_systems.py` (new); the parametric module, the interface and check 2; 29 golden files; sections 4.1.2, 4.1.5
  (new), 4.2, 4.2.8, 4.8.3 and 4.9.3 of the detailed use, the full table of the setpoints and the migration guide.
- **Finding or decision**: [[decisions.md#2026-12-28 — Mixed mode has two modes, and the rule compares the same moment; the
  static setpoints, BRA Rupp, the setpoints based on the PMV, and the VRF systems on models with HVAC systems|the decision
  record]]. Found on the way: 32 rows of MEX Oropeza of the full table were swapped; and with the setpoints based on the
  PMV and a narrow band, the rule opens the windows little or never.
- **Validation**: in [[../DEVLOG.md]], the first entry of this day.
- **Next step**: committed when the author asked for it. Its independent review had not finished: it goes on the next day.
  Two new questions for the author in [[../TODO.md]].

## 2026-12-28 — `ventilation_control=4`: the automatic opening of the windows in mixed mode (same branch; `bb78adf9`)

- **Objective**: what the author asked for that day, after looking at the figures of the modes with permanent occupancy:
  windows that open as much as the zone needs, with an explanation of the calculation.
- **Affected files**: `accim/sim/ems/auto_opening.py` (new), `window_rule.py`, `mixed_mode_control.py` and six more of
  `accim/sim/ems`; `accis.py`, `generation.py` and `prompts.py`; `accim/utils/verification.py`; the parametric module; the
  interface; two golden files new and two written again; `tests/core/test_auto_opening.py` (new) and ten more test files;
  sections 4.1.2, 4.2.8, 4.2.8.2 (new), 4.2.9 and 4.6.1 of the detailed use, and the migration guide.
- **Finding or decision**: [[decisions.md#2026-12-28 — `ventilation_control=4`: the windows of mixed mode open as much as
  the zone needs to stay at its ventilation setpoint|the decision record]].
- **Review**: one independent review, whose finding of weight changed how the flow of the windows is remembered while they
  are closed ([[code-review-2026-12-22.md]], 7.27).
- **Validation**: in [[../DEVLOG.md]], the entry of this day.
- **Next step**: committed when the author asked for it. Four questions for them in [[../TODO.md]]: which of
  the modes of mixed mode stay; the openings and closings of the rule in the mornings with ventilation controls 0 to 3; the
  ventilation setpoint with static setpoints; and a minimum of 18 °C with the setpoints of the SET.

## 2026-12-27 — `mixed_mode_control`: the rule and the trial and lock of mixed mode, and two errors of the mode of always (same branch; `91d12f05`)

- **Objective**: what the author decided that day in the session of the mixed mode in Seville, which left the
  specification and its year of results on drive C.
- **Affected files**: `accim/sim/ems/mixed_mode_control.py` and `window_rule.py` (new), `changeover.py`, `hvac_off.py`,
  `program_lines.py` and six more of `accim/sim`; `accim/utils/verification.py`; the parametric module; the interface;
  `tools/mixed_mode_rules.py`; the golden files of 24 configurations; sections 4.1.2, 4.2.8, 4.2.9, 4.6.1 and 4.8.3 of
  the detailed use, and the migration guide.
- **Finding or decision**: [[decisions.md#2026-12-27 — Mixed mode has three modes: that of always, a rule that compares
  temperatures, and the trial and lock, tried at the ventilation setpoint|the decision record]]. The implementation
  gives the results of the specification, timestep by timestep.
- **Validation**: in [[../DEVLOG.md]], the entry of this day.
- **Next step**: the author looks at it, and says whether to commit it. A new entry of [[../TODO.md]]: the trial of the
  mixed mode of the setpoints based on the PMV at its ventilation setpoint.

## 2026-12-26 — The pending tasks of `TODO.md`, and the decisions that waited for the author, by their delegation (same branch; committed on 2026-12-27)

- **Objective**: the author asked to go on with the pending tasks without them, to take the decisions for them and to
  write everything down, and to leave the especially hard ones for another day ("trabajando forma autónoma y toma las
  decisiones por mí, registrando todo").
- **Affected files**: `accim/sim` (`accis.py`, `apmv.py`, `build.py`, `model.py`, `outputs.py`, `people.py`,
  `pmv_index.py`, `pmv_mixed_mode.py`, `results_size.py`, nine modules of `ems` and four of `hvac`; new among them,
  `ems/previous_accis.py`, `hvac/comfort_averages.py` and `hvac/thermostats.py`), `accim/utils/editing.py` and
  `verification.py`, three files of the parametric module, one of the reading of the results and one of the interface;
  four test files new and eighteen changed; four golden files; the detailed use, the migration guide, the parametric
  module and the API; and the tracking files.
- **Finding or decision**:
  - Fourteen entries leave [[../TODO.md]]; the decisions are a table with the reason of each one and what it takes to
    change it ([[decisions.md#2026-12-26 — The decisions that waited for the author, and those of the pending tasks,
    taken by Claude Code by their delegation|the decision record]]).
  - Four things change results: with the setpoints based on the PMV, the heating of the zones was sized without
    setpoints on the design days, and EnergyPlus 22.2 to 26.2 calculate wrongly the average PMV of the zones with
    several groups of occupants (a bug of EnergyPlus); in mixed mode with the HVAC systems of the model, the windows of
    the conditioned zones without occupants were open on the design days; and the tables of the parametric module by
    day, month and run period added up ratios and percentages by the words of their names.
  - EnergyPlus 25.1 stops at random, without a message, in some models with an operative temperature control (another
    bug of EnergyPlus). accim avoids it with thermostats that control nothing, with the same results.
  - The relative humidity that the hooks read does not matter in a year, and does in a single week.
  - Four entries are new: the changeover and the hours within the limits of comfort, from what the author said on that
    evening of a year in Seville (the defaults of the changeover are open again); the two bugs of EnergyPlus, for the
    author to report or not; what stays of some HVAC systems when the VRF systems replace them; and a model with an EMS
    variable named `DesignDay`.
  - Three independent reviews: 23 findings in the work, one of them twice, and seven in the fixes of those. Fixed or
    documented, but one that is a task.
- **Validation**: in [[../DEVLOG.md]], the entry of this day.
- **Next step**: committed and pushed on 2026-12-27, when the author said yes to it once they had the report, with the
  new description of pull request #14 published. What waits for them is in [[../TODO.md]]: their answer on the
  changeover and comfort, their look at the notebook of the SET and at the full table of the setpoints, and whether to
  report the two bugs of EnergyPlus. The setpoints of the SET without the ACCIS wait for another session.

## 2026-12-26 — `hvac_off_with_windows_open` and the changeover of the ACCIS are refused in the zones with thermal comfort (Fanger) thermostats (same branch; committed on 2026-12-27)

- **Objective**: the author asked whether the improved mixed mode was not applicable to the adaptive setpoints (it
  is, and they have it: the pending task was about the zones with thermostats of the PMV), and chose "Rechazar con
  error" for that task of [[../TODO.md]].
- **Affected files**: `accim/sim/ems/thermal_comfort_zones.py` (new), `accim/sim/accis.py`, `accim/sim/build.py`,
  `accim/sim/pmv_index.py`, `accim/sim/apmv.py`, `accim/sim/ems/hvac_off.py`, `accim/sim/ems/changeover.py`,
  `accim/utils/editing.py`, `accim/utils/verification.py`, `accim/gui/tasks.py`, `funcs_for_besos/param_accis.py`
  and `main.py` of the parametric module; `tests/core/test_thermal_comfort_zones.py` and
  `tests/parametric_and_optimisation/test_thermal_comfort_zone_parameters.py` (new); sections 4.2.8, 4.2.9, 4.6.1
  and 4.8 of the detailed use, the parameters of the parametric module and the API of `accim.sim.ems`;
  `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (115), `DEVLOG.md`, `TODO.md`, `notes/decisions.md`,
  `notes/code-review-2026-12-22.md` (7.24) and this file.
- **Finding or decision**:
  - One rule in both directions, with a `ValueError` before anything changes: no option for a zone with a thermal
    comfort thermostat, and no such thermostat for a zone with an option ([[decisions.md#2026-12-26 —
    `hvac_off_with_windows_open` and the changeover of the ACCIS are refused in the zones with thermal comfort
    (Fanger) thermostats|the decision]]: the refusal is the author's; how it is done in each way, provisional).
  - `AddAccis` has to look at the model once the ACCIS is added: with the existing HVAC systems it removes the
    thermal comfort thermostats of the occupied zones by default, and the options work there.
  - Two more ways than the four of the task give the same thermostats (the VRF systems with `setpoint_type='pmv'`
    and `convert_standard_to_comfort_thermostats()`): refused too.
  - What check 2 passed, measured in EnergyPlus: 30 timesteps with a window open, the schedules at −100 and 100 °C in
    all of them, and the coils working in 28.
  - An independent reviewer found no way that gets through, and five things of medium weight, fixed
    ([[code-review-2026-12-22.md]], 7.24): two pieces of advice of the messages that did not work (one left a zone
    without any thermostat), a thermostat that controls nothing counted as one that does, the changeover without a
    check of its own in check 2, and a study with an empty list of models.
  - Two bugs of code that was there, found by it, are tasks of [[../TODO.md]]: the conversion of the thermostats of
    `accim.utils` fails with any model, and `AddAccis` on an output IDF of `AddAccis` keeps the code of the options
    without their inputs.
- **Validation**: in [[../DEVLOG.md]], the entry of this day.
- **Next step**: none here: committed on 2026-12-27 with the work of the entry above, which decided the three choices of
  the implementation that waited for the author and did the two tasks.

## 2026-12-25 — A third and a fourth review of the mixed mode of the setpoints based on the PMV, and what they led to (same branch; committed on 2026-12-25)

- **Objective**: what was written after the second review of the entry below had no reviewer but its tests, and the
  author had asked for more things to improve without stopping ("quiero que no pares de trabajar de forma
  autónoma"; "si tienes que tomar alguna decisión tú, haz lo de creas mejor").
- **Affected files**: `accim/sim/pmv_mixed_mode.py`, `accim/sim/pmv_index.py`, `accim/sim/build.py`,
  `accim/sim/accis.py`, `accim/sim/apmv.py`, `accim/utils/verification.py`,
  `accim/parametric_and_optimisation/hourly.py`; `tests/core/test_pmv_mixed_mode.py`, `test_pmv_index.py`,
  `test_pmv_setpoints_after_accis.py`, `test_verification_hvac_off.py`, the stand-in models of four older test
  files and `tests/parametric_and_optimisation/test_study_integrity.py`, a golden file (`s10`); sections 4.2.9,
  4.6.1, 4.8 and 4.8.3 of the detailed use, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (114), `DEVLOG.md`, `TODO.md`,
  `notes/decisions.md`, `notes/code-review-2026-12-22.md` (7.23) and this file.
- **Finding or decision**:
  - A third independent reviewer found a bug of the mixed mode: on a model of the ACCIS (`vrf_ac`,
    `setpoint_type='pmv'`) it removed the EMS internal variable and the output of the air volume of the zones, which
    are of the ACCIS and had the names of those of its changeover, and EnergyPlus stopped. Fixed, with a name of its
    own.
  - And one of the code that was there: the thermostats that the setpoints replace left their operative temperature
    controls, with which EnergyPlus stops. Fixed; behind it was another reason for the same models to stop (their
    People objects without the Fanger model), which the setpoints give now ([[decisions.md#2026-12-25 — The setpoints
    based on the PMV give the Fanger model to the occupants, and the ACCIS refuses the models with these setpoints
    that it cannot take|the decision]], provisional).
  - The other order of the calls (the setpoints first, the ACCIS or the VRF systems afterwards) had two ways of
    stopping EnergyPlus without a word of accim: they are errors of accim now, before the model changes, and
    `AddAccis` over a folder leaves such a model out and goes on (the same decision).
  - A fourth reviewer, on all that, found that a refusal that the session had added to `modify_accis()` closed one
    of four ways of writing `hvac_off_with_windows_open` in a zone with a Fanger thermostat: taken back, and written
    as a task for the author in [[../TODO.md]].
  - Two numbers of the notes of the day before said more than was measured (490 and 510 h with a coil with load and
    the windows open are 466 and 495; "most of the hours" in all the climates), and the check of the coils with the
    load to the setpoints cannot fail by itself: corrected, and said.
  - The tests as the workflow of GitHub runs them found 11 broken by the session's own changes before anything
    reached the repository (stand-in models that the new code reads): the reason for running them on each tree.
- **Validation**: in [[../DEVLOG.md]], the entry of this day.
- **Next step**: committed and pushed that night, when the author asked for it ("Cuando termines la tarea, haz commit
  y push y para de trabajar"), and the work stopped there. What is left is written in [[../TODO.md]], as the author
  asked ("Registra el trabajo que has identificado que queda por hacer"): the choices that wait for them (the default
  of `min_outdoor_temp` among them), four tasks and what no test and no reviewer has covered.

## 2026-12-24 — Mixed mode with the setpoints based on the PMV, and its changeover (same branch; committed on 2026-12-25)

- **Objective**: the author asked for the two tasks of [[../TODO.md]] that the entry below left ("Haz las tareas del
  todo sobre el modo mixto con consignas adaptativas y apmv setpoints; mantén el funcionamiento actual, y añade el
  funcionamiento del todo").
- **Affected files**: `accim/sim/pmv_mixed_mode.py` (new), `accim/sim/pmv_index.py`, `accim/sim/apmv.py`,
  `accim/sim/model.py`, `accim/utils/verification.py`, `accim/data/postprocessing/pmv_index_columns.py`, the three
  files of the parameters of the parametric module, `accim/gui/forms.py` and `app.py`;
  `tests/core/test_pmv_mixed_mode.py` and `tests/parametric_and_optimisation/test_pmv_mixed_mode_parameters.py` (new),
  the tests of `Table`, of the interface and of the parameters, the golden master (two configurations more); sections
  4.8.3 (new), 4.1.2, 4.1.3, 4.2.8, 4.2.9, 4.6.1, 4.7.3, 4.8 and 4.10 of the detailed use, the page of the parametric
  module and the API reference, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (110), `DEVLOG.md`, `TODO.md`,
  `notes/decisions.md`, `notes/code-review-2026-12-22.md` (7.23) and this file.
- **Finding or decision**:
  - `mixed_mode=True` of `apply_apmv_setpoints`, `apply_epmv_setpoints`, `apply_pmv_setpoints` and
    `apply_pmv_index_setpoints` ([[decisions.md#2026-12-24 — Mixed mode of the setpoints based on the PMV (the aPMV,
    the ePMV and the PMV), with its changeover: the choices of the implementation|the choices]], provisional but for
    what the author asked: an option, with the present behaviour kept). The models without it do not change.
  - The PMV setpoints of a zone without occupants do not switch a Fanger thermostat off (it keeps the air between 12.8
    and 40 °C), so the program also sets its air temperature setpoints (the EMS actuators `Zone Comfort Control`).
  - The adaptive setpoints needed nothing: they have both options in the programs of the ACCIS.
  - An independent review of the work (another agent, with its own copy and its own simulations) found ten things, all
    fixed with their tests ([[code-review-2026-12-22.md]], 7.23): EnergyPlus stopped with a natural ventilation object
    of a list of zones after `add_vrf_system()`, and check 2 passed a model that heated with its windows open. It also
    found that EnergyPlus refused a model with the ACCIS and then these setpoints, which is older than this work
    (accim 1.1.0 has it): fixed afterwards, with the EMS variables of the season declared once (approved by the
    author, [[decisions.md]]), after measuring that such a model then has the results of the model of
    `add_vrf_system()`.
  - The check of `verify_accim_simulation` that the two reviews hardened was missing whole for the option of the ACCIS
    of that day, `hvac_off_with_windows_open`: written too (`Check2_NoSetpoints` and `Check2_CoilsOff` in its zones),
    without changing the option.
  - Another session was writing in the checkout while this one worked: the work was done in a copy on drive C and
    brought to the working tree at the end, file by file.
- **Validation**: in [[../DEVLOG.md]], the entry of this day.
- **Next step**: none here: committed and pushed on 2026-12-25, when the author asked for it, with what the entry
  above has (the author approved on 2026-12-24 the choices that the report of the work put to them).

## 2026-12-24 — Neither heating nor cooling while the windows are open in mixed mode, as an option (same branch; committed at the request of the author of 2026-12-24)

- **Objective**: the author asked for a way to avoid the timesteps with the windows open and the zone cooled, then for
  the option proposed ("impleméntala así"), for a complete review of the work, and for tasks in [[../TODO.md]] where
  it can be applied to the adaptive setpoints and to those of the aPMV.
- **Affected files**: `accim/sim/ems/hvac_off.py` (new), `accim/sim/ems/inputs.py`, `accim/sim/generation.py`,
  `accim/sim/accis.py`, the three files of the parameters of the parametric module, `accim/gui/forms.py` and `app.py`,
  `tools/mixed_mode_rules.py`; `tests/core/test_hvac_off.py` and
  `tests/parametric_and_optimisation/test_hvac_off_parameters.py` (new), four test files more, the golden master (two
  configurations more); section 4.2.9 of the detailed use and the API reference, `CHANGELOG.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (109), `DEVLOG.md`, `TODO.md`, `notes/decisions.md`, `notes/code-review-2026-12-22.md`
  (7.22) and this file.
- **Finding or decision**:
  - `hvac_off_with_windows_open` of `AddAccis`, `modify_accis` and `zone_arguments` ([[decisions.md#2026-12-24 —
    Neither heating nor cooling while the windows are open in mixed mode, as an option: the choices of the
    implementation|the choices]], provisional but for what the author decided: an option of its own, for the heating
    and the cooling, off by default). The zones without it, and their results, do not change.
  - It costs hours below the heating limit in cold weather, above all with a narrow band (244 h instead of 32 with the
    setpoints of the PMV in a year in Seville).
  - The adaptive setpoints and those of the hooks have it, since they share the EMS programs. The setpoints of the
    aPMV have no mixed mode: in a year of the sample model their coils work about 550 h in each zone with the windows
    open. Two tasks in [[../TODO.md]].
- **Validation**: in [[../DEVLOG.md]], the entry of this day.
- **Next step**: the verdict of the author on the provisional choices.

## 2026-12-23 — After the changeover, without the author: check 2 with what the EMS reads, the tests whatever their order, the changeover in the interface and in other climates (same branch; committed on 2026-12-24)

- **Objective**: the author asked to look at `TODO.md` for more work ("hay que consumir la cuota") and then could
  not attend: "Toma las mejores decisiones que consideres y apúntalas, no te puedo atender, trabaja de forma
  autónoma". And: no email nor message to anyone.
- **Affected files**: `accim/sim/outputs.py`, `accim/utils/verification.py`, `accim/sim/ems/changeover.py`,
  `accim/gui/forms.py` and `app.py`, `tests/core/conftest.py`, `tests/core/test_verification.py`,
  `test_changeover.py`, `test_gui.py` and `test_drift_limiter.py`, seven golden files, `tools/README.md`, sections
  4.1, 4.2.8, 4.6.1 and that of the interface of the detailed use, `CHANGELOG.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (107 and 108), `DEVLOG.md`, `TODO.md`, `notes/decisions.md`,
  `notes/code-review-2026-12-22.md` and this file.
- **Finding or decision**
  ([[decisions.md#2026-12-23 — Check 2 of the verification with what the EMS reads, and the IDD of the session of the tests (decided without the author)|the choices]],
  provisional):
  - The two entries that the changeover had left in [[../TODO.md]] are done: with the detailed outputs, the models of
    mixed mode report what the EMS reads of the HVAC system of each zone, and check 2 takes it (939 false mismatches
    in a year, none with them); and the tests of `tests/core` read a model of EnergyPlus 25.1 first.
  - The tab of `AddAccis` of the graphical user interface has the fields of the changeover.
  - The changeover was measured in three climates more (Guangzhou, Sydney and Montreal): where the windows of a
    model cannot take the load of its coils it costs comfort in the four, and `changeover_max_air_changes=10` gives
    it back for 2 to 6 points of the saving. Its default stays 0, for the author to decide
    ([[decisions.md#2026-12-23 — The changeover from the cooling to the windows in mixed mode, in the package: the choices of the implementation|choice 3]]).
  - A second independent review, on what was written after the first one: the outputs of what the EMS reads were
    those of its sensors, which have another value in a model with an EMS program of its own later in the timestep
    (a program of accim copies them at the beginning of the timestep now); check 2 could pass a zone with the
    changeover without a timestep checked; and three smaller defects. All fixed, with tests.
  - A third independent review, on what changed after the second one: no false mismatch and no wrong reading. Its
    findings, fixed: three lines of the replay of check 2 that no test pinned, the outputs in a model that already
    has a part of their objects, the number 0 of three more forms, and, with `min_opening_factor=0`, a zone without
    a cooling setpoint while the windows that its program has open are shut by an opening factor of 0 (it keeps its
    cooling setpoint in those timesteps now).
  - With `min_opening_factor=0` the changeover is of little use in the sample model (−4.5 % of the electricity of
    the HVAC system for 75 and 79 h above the cooling setpoint), measured and documented.
  - The tests run EnergyPlus with ExpandObjects in the working folder of pytest: two processes of pytest in the same
    folder can crash it (found when two scratch scripts stopped; open in
    [[code-review-2026-12-22.md]], 7.21).
- **Validation**: in [[../DEVLOG.md]], the two entries of that day above that of the changeover, and that one (the
  interface, the other climates, and everything run again on the final code).
- **Next step**: the verdicts of the author. The work of this entry and of the one below was committed, by subject,
  and pushed on 2026-12-24, when the author asked for it ("haz commit y push"); the author then asked for its pull
  request ("Abre el PR"), which is number 14, and its five checks passed.

## 2026-12-23 — The changeover from the cooling to the windows in mixed mode, in the package (on the branch `claude/set-data-in-eso-and-mixed-mode-rules`, on the PC of the author; committed on 2026-12-24)

- **Objective**: the author asked for the changeover of the comparison below in the package, as an option of mixed
  mode whose difference and whose lock the user gives.
- **Affected files**: `accim/sim/ems/changeover.py` (new), `accim/sim/ems/inputs.py`, `accim/sim/generation.py`,
  `accim/sim/accis.py`, `accim/utils/verification.py`, the three files of the parameters of the parametric module,
  `accim/gui/forms.py`, `tools/mixed_mode_rules.py`; `tests/core/test_changeover.py` and
  `tests/parametric_and_optimisation/test_changeover_parameters.py` (new), three test files more, the golden master
  (two configurations more); section 4.2.8 of the detailed use, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (106),
  `DEVLOG.md`, `TODO.md`, `notes/decisions.md`, `notes/code-review-2026-12-22.md` (7.21) and this file.
- **Finding or decision**:
  - `changeover_temp_diff` (with four arguments more) of `AddAccis`, `modify_accis` and `zone_arguments`
    ([[decisions.md#2026-12-23 — The changeover from the cooling to the windows in mixed mode, in the package: the choices of the implementation|the choices]],
    provisional but for what the author decided: an option, with the difference and the lock of the user). The
    zones without it, and their results, do not change.
  - The first version stopped the heating too while the windows were open, as the rule that had been measured. A
    year of the sample model with ventilation control 3 showed a zone that alternated in every timestep of the
    winter mornings between the windows open, with its air at 9 °C, and the heating: the option stops the cooling
    only now, and the heating off stays as a change for the author to decide, measured.
  - An independent review found that check 2 of the verification took the inputs of the changeover of all the zones
    together, and three smaller defects; all fixed, with tests.
  - Found on the way, in the code that was there, and fixed afterwards (the entry above): check 2 reported false
    mismatches when a coil works in a part of a timestep only (939 in a year of the sample model with ventilation
    control 3, without the changeover), and the tests of `tests/core` passed or failed by which model their process
    read first.
- **Validation**: in [[../DEVLOG.md]]: the changeover of the package gives the results of the same rule as the study
  script writes it, column by column, in a year of five cases; its tests; check 2 in a year of three
  configurations; the whole suite.
- **Next step**: the verdict of the author on the choices (the defaults and the heating above all); committed on
  2026-12-24, when the author asked for it (the entry above).

## 2026-12-23 — Mixed mode: the rule of the windows against candidates, in a year in Seville (a study for the author; on `master`, not committed, on the PC of the author)

- **Objective**: the author said to go on with the pending tasks autonomously; the next entry of [[../TODO.md]] that
  can go on without the author is "Mixed mode: another rule to switch between the windows and the air conditioning,
  tried in Seville", whose rule the author chooses: so the comparison, as evidence to choose from.
- **Affected files**: `tools/mixed_mode_rules.py` and `tests/core/test_mixed_mode_rules_study.py` (new),
  `tools/README.md`, `tests/core/test_missing_hook.py` (below), `TODO.md`, `DEVLOG.md`, `notes/decisions.md` and this
  file. Nothing of `accim/`.
- **Finding or decision**:
  - With the present rule, a quarter to a half of the hours with cooling of the model of the validation study have
    outdoor air 2 K cooler than the zone or more, and the coils work with the windows open, since the thermostat
    keeps its setpoints while they are open. Three changes were tried, one by one and together (16 rules, 92
    simulations of a year): the thermostat off while the windows are open, a changeover from the cooling to the
    windows, and a hysteresis below the ventilation setpoint
    ([[decisions.md#2026-12-23 — Mixed mode: candidates for the rule that switches between the windows and the air conditioning, compared in a year in Seville (no rule chosen)|the record]],
    provisional: the author chooses).
  - The changeover saves 8.5 to 32 % of the electricity of the HVAC system of the year in that model; in the sample
    model, whose surfaces are far warmer than its air, the windows cannot take the place of the coil in most of the
    changeovers, and it needs a condition on the load.
  - Found on the way: a test of `tests/core/test_missing_hook.py` (of the fixes of the review of 2026-12-22) ran
    its simulation with the API inside the process of pytest, after which the first function that numba compiles in
    a later test stops that process with an access violation: `test_pierce_set.py` did so in the runs of the whole
    suite of 2026-12-22 and of this day (the review had it as not reproducible; the two files in one process
    reproduce it). That simulation now runs in a process of its own.
- **Validation**: in [[../DEVLOG.md]]: the present rule as the script writes it gives the results of the model as
  accim writes it, column by column, in five simulations of a year; the tests of the script; the two files in one
  process, after the fix.
- **Next step**: the author chooses the rule (or none), its parameters, and whether as an option or as the default;
  then it is written in `accim/sim/ems/program_lines.py` for `vrf_mm` and `ex_mm`, with tests, the golden files and
  the documentation.

## 2026-12-23 — The data of the causal comfort zone in the ESO file: the SET, its setpoints and its inputs (on `master`, not committed, on the PC of the author)

- **Objective**: the author asked for "los resultados de SET y SET-setpoints en el .eso", as a pending task that was
  not in [[../TODO.md]] yet; another session wrote it there meanwhile ("The data of the causal comfort zone in the ESO
  file: the inputs of the SET, the SET and its setpoints on the scale of the SET"), and the author said to go on
  with the pending tasks autonomously.
- **Affected files**: `accim/sim/comfort_hooks.py`, `accim/sim/ems/set_feedback.py`, `accim/utils/verification.py`,
  `accim/data/postprocessing/optional_output_columns.py`; six test files of `tests/core` and of
  `tests/parametric_and_optimisation`; two golden files (`b23`, `b24`); `docs/source/4_detailed use.md` (4.7.5, 4.9.2,
  4.9.3), `docs/source/parametric_and_optimisation.rst` and the page of notebook 11; `CHANGELOG.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (section 105), `DEVLOG.md`, `TODO.md`, `notes/decisions.md` and this file.
- **Finding or decision**:
  - The models of `apply_set_setpoints` and `apply_sun2026_setpoints` report, for each zone, the SET (with the table
    of the setpoints too), the setpoints of the SET on its scale (`SET Heating Setpoint_<zone>`, `SET Cooling
    Setpoint_<zone>`) and the seven inputs of the SET as the hook used them (`SET Input Air Temperature_<zone>`...),
    without another function; `Table` names them and check 4 calculates them again
    ([[decisions.md#2026-12-23 — The data of the causal comfort zone in the ESO file (the SET, its setpoints and its inputs): the choices of the implementation|the choices]],
    provisional). No other result of a simulation changes.
  - An independent review of the first version found that the relative humidity of the inputs cannot be
    `HookRH_<zone>`, which changes in the timesteps in which the hook calculates no SET: the inputs are seven
    outputs of their own, set with the SET.
- **Validation**: in [[../DEVLOG.md]]: the SET of the reported inputs is `SET_<zone>`, the same number, in every
  timestep of six simulations (the nights without activity among them); a year before and after with the same
  results; the tests of the hooks and the whole suite; the review.
- **Next step**: the verdict of the author on the names and the other choices; then the next entries of
  [[../TODO.md]] that can go on without the author (the rule of mixed mode, as a comparison for the author to
  choose from).

## 2026-12-23 — Pull request 13 merged into master, and the first run of the tests on GitHub

- **Objective**: the author said to commit and push the fixes of the review, chose a pull request straight into
  master, and then said to merge it and to log the merge here.
- **Affected files**: none by the merge: the eight commits of the branch `claude/review-fixes-2026-12-22` as they
  were, with the merge commit `59e7b40f`. After the first run of the workflow: `tests/conftest.py`,
  `accim/data/postprocessing/main.py`, `.github/workflows/tests.yml`, `notes/code-review-2026-12-22.md` and this
  file.
- **Finding or decision**:
  - The branch `v1.2.0` is four commits behind master and has nothing that master lacks, so the pull request went
    straight into master; `git merge-tree` showed no conflict with either.
  - The first run of `.github/workflows/tests.yml`, with the pull request, built the distribution and installed it
    in a clean environment, and failed in its three jobs of tests with the same 20 tests (16 of
    `test_design_day_windows.py`, 2 of `test_drift_limiter.py`, 1 of `test_drift_parameters.py` and 1 of
    `test_table_time_plot.py`): they read a model with eppy, which needs the IDD of EnergyPlus 25.1, and no
    `skipif` says it, so on a computer without EnergyPlus they stopped with the `FileNotFoundError` of
    `find_energyplus`. Everything else passed: 2,502 tests on Windows with Python 3.14, 2,450 on Linux with 3.12
    (the first run of the suite on Linux) and 2,466 on Windows with 3.9, in 4 to 5 minutes each.
  - `tests/conftest.py` now reports as skipped, with that message, a test that stops with that error, in its body
    or in a fixture: no test file was changed, and a test added later is covered too.
  - With Python 3.9 one more test failed: `Table.arguments` had its keys in another order than the signature,
    because `locals()` lists the arguments that the nested functions use after the others until Python 3.10, and
    the `Table.__init__` of these fixes has such functions. `Table` takes the order from its code object.
  - The pull request was merged while its tests were still running, as the author said; the failure was read
    seven minutes later.
- **Validation**: with a plugin of pytest that makes accim look for EnergyPlus where it is not, the tests without
  the marker `energyplus` give 2,502 passed and 183 skipped, none failed (GitHub: 2,502 passed, 163 skipped, 19
  failed and 1 error). The order of the arguments could not be tried with Python 3.9 or 3.10, which are not
  installed here.
- **Next step**: the three commits of this entry (the two fixes and this log) are pushed to master when the
  author says so; the workflow then runs again,
  and Read the Docs builds for the first time with Python 3.12: both are to be looked at.

## 2026-12-22 and 23 — The fixes of the review, from the floor area on; in the branch `claude/review-fixes-2026-12-22`

- **Objective**: the author said to fix everything that the review found, beginning with the floor area, to go on
  without waiting for answers, and to use as many workers as needed.
- **Affected files**: 167 files of the working tree changed (about 12,400 lines added and 21,000 removed) and 41 new ones.
  Section 7 of [[code-review-2026-12-22.md]] has each fix with its files, its tests and what was left; the
  entries are under `[Unreleased]` of `CHANGELOG.md`, and what changes for the user in section 9.5 of the
  migration guide. By area: `accim/sim` (the floor area, the combinations without output IDFs, the encoding of
  the models, the EMS names, `modify_accis`, the sizing with calculated outdoor metrics, the missing hook, the
  faster writing); `accim/data` (`Table` cut into stages, with a reader of the CSV files of both EnergyPlus and
  ReadVarsESO; the names of the EPW files in two steps; the morphing on copies); `accim/run` (threads that launch
  EnergyPlus, process trees that end with the call); `accim/gui`; `accim/parametric_and_optimisation`
  (`main.py` split into eleven modules, the study-integrity fixes); packaging, a workflow of GitHub, the
  documentation and 26 notebook pages executed again.
- **Finding or decision**:
  - RES-01 does not depend on EnergyPlus: the programs divided the floor area by 2 to make up for a summed output
    of January 2022, and accim 0.5.0 made the output an average and kept the division, so accim 0.5.0 to 1.1.0
    report half the area and the energy per floor area of `Table` was twice the real one. Seen from end to end in
    `research_paper_case_study`: 421.76 kWh/m2 in the page of before, 210.88 kWh/m2 now, with the same simulations.
  - RES-14 was a real defect too: with the outdoor metrics that the EMS calculates (comfort standards 9 and 23,
    the custom model), the zones were sized without setpoints (7782 W of cooling for 4478 W).
  - Each area was then given to a reviewer that had not written it. All five found defects, several of them
    regressions of the fixes: the worst, in the reader of the CSV files of `Table` (it took the layout of
    ReadVarsESO, and `run_ep` leaves the file that EnergyPlus writes itself, in the order of the dates), in the
    runner (no CSV file with an accent in the temporary folder; EnergyPlus left running after the console
    closed) and in the checkpoints of the parametric studies. All were fixed, each with a test.
  - Decisions taken without the author, to be confirmed: `remove_files()` keeps the `.eio` files; `Table` corrects
    the halved areas when the evidence is beside the CSV files and warns when it cannot check them; `Table` counts
    the zones with multipliers as many times; `modify_accis` keeps the arguments that are not given; the zone
    names that the EMS cannot use, and the models with bytes that eppy misreads, are errors.
  - Left to the author: the version number, the rounding of the cooling setpoints (RES-13, a recorded decision),
    the differences of some comfort standards with their sources ([[comfort-standards-check-2026-12-22.md]]),
    the history and the unused files of the repository, and what of `notes/` stays public.
- **Validation**: on drive C, in mirrors of the working tree. The final tree: 3,232 tests, 3,230 passed and 2
  skipped (877 of the parametric module and 2,353 of the core), with one test run again after its fix and one
  crash of the interpreter inside numba that did not happen again in three runs (section 7.9). The wheel builds
  in isolation; Sphinx builds the documentation with no warning of a page. Not run: the workflow on GitHub, Read
  the Docs, Linux and macOS, the Future Weather Generator.
- **Next step**: the author reviews the branch (eight commits on `e5fbd295`, one for each area: the table at the
  beginning of section 7 of the record) and merges it into master, where the workflow of GitHub and Read the Docs
  will run for the first time with it; the notebook `using_morph_epws` is executed again where there is Java and
  the Future Weather Generator; the results kept of simulations with comfort standard 9 and autosized systems are
  simulated again.

## 2026-12-22 — Whole-package review at `e5fbd295`, and its record

- **Objective**: the author asked for a complete review of accim and what can be improved, `accim/data` in
  particular and without the constraint of keeping its way of use, and for a record of what was reviewed, so that
  it is not reviewed again.
- **Affected files**: `notes/code-review-2026-12-22.md` (new), `notes/README.md`, `notes/work-log.md`. No code,
  no test, no page of the documentation.
- **Finding or decision**: the record is [[code-review-2026-12-22.md]]: the coverage by area, the findings with
  their evidence (measured, read, delegated or suspected), what is done well, the proposals and what was not
  covered. The earlier reviews (`attachments/revision_v1.2.0_hallazgos.json`,
  `attachments/autoauditoria_sesion2_v1.2.0.json`) checked the new code of 1.2.0 against its sources; this one
  covers the inherited code, the structure, the packaging, the tests and the documentation. Its first finding
  (RES-01): the EMS outputs `Zone Floor Area_<zone>` and `Zone Air Volume_<zone>` are half the values of the
  `eio` file with EnergyPlus 9.4, 9.6, 25.1 and 26.2, so the kWh/m2 of `Table` are twice the real ones. Nothing
  was decided or fixed: the findings wait for the author.
- **Validation**: the experiments named in the record, all in `C:\accim_work` (the floor area in 236 zone
  outputs and in three EnergyPlus versions, `Table` with and without the areas, `run_ep` from a script without
  the `__main__` guard, `rename_epw_files`, a model in UTF-8, a combination that is not valid) and the build log
  of Read the Docs. The test run of `tests/core` and `tests/parametric_and_optimisation` ended later: 2,575
  passed, 9 failed, 5 skipped in 5 h 23 min; the 9 failures come from the versions of pandas, matplotlib and
  pythermalcomfort of that environment (section 6 of the record).
- **Next step**: the author says which findings to fix first. RES-01 needs one run of the sample model with
  EnergyPlus 22.x to 24.x, which are not installed on that PC.

## 2026-12-22 — What was pending, with the author: two reports dropped, the answers of Ruiji Sun, the table with comfort standard 23, SALib 1.5.2, the relative humidity of the hooks and the figures of notebook 11 (branch `claude/salib-requirement-and-notebook-11`, on the PC of the author)

- **Objective**: the author asked which tasks were pending, got the eight entries of [[../TODO.md]] and what was
  pending out of it, asked for a recommendation for each one and answered them one by one; then for a Python
  environment on that PC, with every simulation on its drive C. With what that showed, they decided the requirement
  of SALib and asked for a figure in notebook 11, and for a commit and a push of everything.
- **Affected files**: `TODO.md`, `ROADMAP.md`, `DEVLOG.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`,
  `docs/source/4_detailed use.md` (the note of section 4.3), `docs/source/html_files/full_setpoint_table.html`,
  `docs/source/images/full_table.png`, `docs/source/parametric_and_optimisation.rst`, `docs/README.md`, `setup.py`,
  notebook 11 and its page, `tests/parametric_and_optimisation/test_sampling_plans.py` and
  `test_set_setpoints_notebook.py`, `notes/decisions.md`, `notes/questions.md`, the two drafts of issues of `notes`
  and `notes/work-log.md`. No code of the package.
- **Finding or decision**:
  - The reports to eppy and to EnergyPlus are not sent
    ([[decisions.md#2026-12-22 — The time that eppy 0.6 takes to write the objects with many fields is not reported to eppy|eppy]],
    [[decisions.md#2026-12-22 — The draft of the issue for EnergyPlus on its Pierce SET is not sent either|EnergyPlus]]);
    their drafts are kept, each with a note. [R-01] of [[../ROADMAP.md]] is closed, and the first archive cycle of
    [R-02] goes with the release of 1.2.0.
  - The repository was behind the article: Ruiji Sun had answered on 2026-12-04 (the SET of the model is `set_tmp` of
    pythermalcomfort), and the validation study had been simulated out of the repository, with another design
    ([[decisions.md#2026-12-22 — Ruiji Sun confirmed the SET of the causal model, and the validation study of F3 was simulated out of the repository|the record]]).
    The entry of the message leaves [[../TODO.md]]; that of block F has a status that says so.
  - The full table of the setpoints has comfort standard 23: the spreadsheet of the author was found, and a copy of
    it, the HTML file and the image have its eight rows.
  - The sensitivity tests pass with SALib 1.6.0, which pip installs, and with 1.5.2, and fail with 1.4.8, 1.5.0 and
    1.5.1, which do not work with NumPy 2 or pandas 3. The author decided the requirement with it: `setup.py` asks
    for `SALib>=1.5.2`
    ([[decisions.md#2026-12-22 — `setup.py` asks for SALib 1.5.2 or later|the decision]]), which implies NumPy 2.0 or
    later.
  - Reading the relative humidity of the hooks from the humidity ratio of the zone changes nothing with the windows
    closed, and the electricity of the HVAC system of a year by −0.19 to +0.13 % in mixed mode (the model of the
    article in four locations). `master` reproduces the indicators of the campaign of the article in those
    simulations (a largest relative difference of 1.7e-13).
  - Notebook 11: asked for a figure with the temperature, the heating, the cooling and the air changes, Part 1 is in
    mixed mode and draws two weeks of the hourly results of two rows of its plan; Part 2 stays in full
    air-conditioning
    ([[decisions.md#2026-12-22 — The notebook of the setpoints of the SET in mixed mode, with figures of its hourly results: the choices of the implementation|the choices]],
    provisional).
- **Validation**: in [[../DEVLOG.md]], the six entries of that day: the logs of the runs with each SALib and the
  test of the new requirement, the check of the numbers of the new rows of the table against the code of accim, the
  20 simulations of the measurement, none with a severe error, the notebook run twice with the same results, its
  tests and those of the pages (33 passed), and the docs build (47 warnings, those of before). The whole suite was
  not run.
- **Next step**: for the author, before the release of 1.2.0: the look at the design of the hooks in mixed mode (A4),
  at the new page of notebook 11 and at the new rows of the table. Then the release, with the first archive cycle of
  [R-02].

## 2026-12-14 — Pull request 12 merged into `v1.2.0`, and `v1.2.0` into `master`; the branch of the pull request deleted

- **Objective**: The request of the author ("fusiónalo todo en master y limpia la rama"): merge everything into
  `master` and clean up the branch. Asked afterwards whether to log it as the merge of `v1.1.0` was, the author said
  yes ("Sí, anótala"): this entry, committed on `master`.
- **Affected files**: none in the tree until this entry (`notes/work-log.md`). On GitHub, `v1.2.0` moved from
  `4d39bb71` to `ed798b3f`, the merge commit of the pull request (#12), and `master`, from `6ca8c69d` (the log of the
  1.1.0 release) to that commit; the branch `claude/parametric-set-setpoints` was deleted there, and so was the branch
  of the clone of the server from which its commits were pushed.
- **Finding or decision**: `master` was an ancestor of `v1.2.0` (110 commits behind), and `v1.2.0`, of the head of the
  pull request (`357fd3b0`, 20 commits ahead): nothing had to be resolved. The pull request was merged on GitHub with
  a merge commit, as the pull requests 8 to 11 (`gh pr merge 12 --merge --match-head-commit`; GitHub gave it as
  mergeable, with its only check, that of GitGuardian, passed): `ed798b3f`, whose parents are `4d39bb71` and
  `357fd3b0` and whose tree is that of `357fd3b0` (`git diff --quiet`). `master` was then fast-forwarded to it, with
  no merge commit of its own, as `v1.1.0` on 2026-11-08, and pushed without forcing (`6ca8c69..ed798b3`, 131 commits).
  As then, and unlike §4.8 of [[../packaging/README.md]], `master` is pushed before the release because the author
  asked for it: `latest` of Read the Docs and `master` show the changes of 1.2.0, which is not on PyPI, under the
  title of 1.1.0 (`__version__`). No tag, no release and no version commit were made. `v1.2.0` was kept: the release
  guide deletes it before pushing the tag (§4.5), and [[COPILOT_SIGUIENTE_SESION.md]] works on it. Before the push, as
  on 2026-11-08, the Python files were checked against Python 3.9, that of Read the Docs: the 160 files of `accim`,
  `setup.py` and `docs/source/conf.py` were parsed with the Python 3.9.4 of the server (`py -3.9 -B`, `ast.parse`),
  without a syntax error, and a static look at the files of `accim` for `X | Y` evaluated at import and for names and
  arguments of the standard library of Python 3.10 or later found none of those that it looks for. That Python has no
  packages, so accim was not imported with it.
- **Validation**: `git ls-remote --heads origin`: `master` and `v1.2.0` at `ed798b3f`, and no other branch; `gh pr
  view 12`: merged, and no pull request is open; the clone of the server is on `master`, with a clean tree. The tree
  of `ed798b3f` is that of `357fd3b0`, whose whole suite is in its message (2588 passed, 1 skipped). The builds
  36626852 (`latest`) and 36626853 (`master`) of Read the Docs, of `ed798b3f`, passed, with Python 3.9.25 and Sphinx
  7.4.7: their logs, read whole, say `build succeeded, 47 warnings.` for the HTML, as the log of the last build of
  `latest` before the merge (35733417, of `6ca8c69d`) and as the local build, have no line with `failed to import` or
  with a traceback, and give exit code 0 for their 16 commands. In those logs pip says that SALib 1.5.2 and rbfopt
  4.3.0 require numpy 2.0 or later and that numpy 1.26.4 is installed (`docs/requirements.txt` asks for
  `numpy<2.0.0`); the same lines are in the log of the build of before the merge. For the commit of this entry: the
  whole suite (`tests/core` and `tests/parametric_and_optimisation`, on a copy of the tree with the entry, eppy
  0.5.69): 2588 passed and 1 skipped, without a failure, in 1 h 21 min 57 s, the 2589 tests of the suite of
  `357fd3b0`, each with its name, with as many warnings; and the docs build of that copy: exit 0 in 2 min 9 s, `build
  succeeded, 47 warnings.`; its log is that of the build of `357fd3b0`, line by line (without the folders of the
  copies). No code, no test and no page of the documentation changes.
- **Next step**: where the work goes on (`master`, as after 2026-11-08, or `v1.2.0`) is for the author to say:
  `v1.2.0` stays at the merge commit, one commit behind `master` (this entry), and has to be fast-forwarded before any
  work on it. At the release, delete the branch `v1.2.0` (local and on GitHub) before pushing the tag `v1.2.0` (§4.5
  of [[../packaging/README.md]]). What waits for the author is in [[../TODO.md]].

## 2026-12-14 — The verdicts of the author on the provisional choices of the sensitivity analysis, and `SALib>=1.4.8` in `setup.py` (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the review of the provisional choices of the two entries below, which the author asked for ("Sí,
  prepáralo"): 15 numbered points with a recommendation each, all of them accepted ("Sí, todas"). To record the
  verdicts, and to make the only change that they ask for: a minimum version of SALib in `setup.py`.
- **Affected files**: `setup.py`, `tests/parametric_and_optimisation/test_sampling_plans.py`,
  `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`, `DEVLOG.md`, `TODO.md`, `notes/decisions.md`,
  `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 102).
- **Finding or decision**: (1) The 14 choices of the implementation of the two entries of 2026-12-13 of
  `notes/decisions.md` stay as they are, accepted by the author. (2) `setup.py` asks for `SALib>=1.4.8`, the first
  version whose functions take every argument that accim gives them: read in the code of SALib at the tags of its
  repository, `SALib.sample.sobol` is of SALib 1.4.6, and the argument `scaled` of its analysis of Morris, which accim
  1.1.0 gave it already, of SALib 1.4.8. (3) A test checks the requirement and, with the calls of accim read from its
  code, that the functions of the installed SALib take their arguments. (4) accim was run with SALib 1.5.2 alone: the
  runs with SALib 1.4.8 and with 1.6.0, the latest release, were offered to the author and not asked for, and are a
  new entry of [[../TODO.md]].
  ([[decisions.md#2026-12-14 — The verdicts of the author on the provisional choices of the sensitivity analysis and of its error in loaded sessions|the verdicts]].)
- **Validation**: the new test fails with the `setup.py` of the commit before (1 failed, and the 23 other tests of its
  file passed) and passes with that of this entry; and each of five pieces changed, one at a time, makes it fail (the
  detail, in [[../DEVLOG.md]]). The whole suite (`tests/core` and `tests/parametric_and_optimisation`, on a copy of
  the tree, eppy 0.5.69, SALib 1.5.2): 2588 passed and 1 skipped, without a failure, in 1 h 20 min 15 s, the 2588
  tests of the commit before and the new one. The docs build: exit 0 in 2 min 6 s, `build succeeded, 47 warnings.`;
  its log is that of the build of the entry below, line by line (without the folders of the copies). The page of the
  module has the new paragraph of *Sensitivity analysis*. Not run: accim with SALib 1.4.8 or with SALib 1.6.0.
- **Next step**: none of this work. What waits for the author is in [[../TODO.md]]: what only they can do, and the
  runs with the other versions of SALib if they ask for them.

## 2026-12-13 — The sensitivity analysis of the results loaded in another session says what the session lacks (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the entry of [[../TODO.md]] that the second review of the change of the sensitivity analysis left
  (the entry below), decided by the author that day: in a session that only loaded results, `run_sensitivity_analysis`
  and `run_sensitivity_analysis_by_epw` stopped with an `AttributeError` that did not say what the session lacked, and
  the error must say it, with a test and a sentence in the documentation.
- **Affected files**: `accim/parametric_and_optimisation/main.py`, `accim/parametric_and_optimisation/analysis.py`,
  `tests/parametric_and_optimisation/test_sampling_plans.py`,
  `tests/parametric_and_optimisation/test_set_setpoints_sensitivity.py`,
  `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`, `DEVLOG.md`, `TODO.md`, `notes/decisions.md`,
  `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 101).
- **Finding or decision**: (1) What the session lacks is the problem of besos, from whose ranges accim takes the
  bounds for SALib: `load_outputs_parametric` gives a session without a problem a stand-in with the names alone (the
  Pickle and JSON files), or nothing (the CSV file). Measured with the methods of the module: with `set_parameters`,
  `set_output_readers` and `set_problem` called in the session, before or after the load, the loaded results are
  analysed as in the session that simulated. (2) The function that builds the problem of SALib raises a `ValueError`
  that says so and names those three methods, for the two analyses and for `sampling_sobol` and `sampling_morris`
  before `set_problem()`. (3) The analysis of each weather file refuses before it writes anything (it made its folder
  first), and counts the rows with the parameters of that problem. (4) The other way of the entry, the bounds of the
  parameters kept with the results, is not done.
  ([[decisions.md#2026-12-13 — The sensitivity analysis of loaded results: the error that says what the session lacks|the decision]]:
  the way to fix it, by the author; the choices of the implementation, provisional.)
- **Validation**: the three new tests and the changed one fail with the code of the commit before (4 failed, with the
  two `AttributeError`s of before) and pass with that of this entry; and each of eight pieces of the change taken out
  or changed, one at a time, makes one of them fail (the detail, in [[../DEVLOG.md]]). The whole suite (`tests/core`
  and `tests/parametric_and_optimisation`, on a copy of the tree, eppy 0.5.69): 2587 passed and 1 skipped, without a
  failure, in 1 h 22 min 52 s, the 2585 tests of the commit before and the 3 of this one. The docs build: exit 0 in 2
  min 2 s, `build succeeded, 47 warnings.`; its log is that of the build of the entry below, line by line (without the
  folders of the copies). The page of the module has the new paragraph of *Sensitivity analysis* and the sentence of
  the paragraph of the table of results.
- **Next step**: the choices of the implementation of this entry are for the author to accept or change
  ([[decisions.md#2026-12-13 — The sensitivity analysis of loaded results: the error that says what the session lacks|their record]]).
  What the entries below left for the author stays as they say.

## 2026-12-13 — The sensitivity analysis is that of the sampling of the plan, with a seed for its plans and `SALib.sample.sobol` (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the only new work of the verdicts of the entry below (their point 5; [[../TODO.md]], the entry "The
  sensitivity analysis: the sampling of each plan remembered, a seed for the plans of Morris, and
  `SALib.sample.sobol`"): `run_sensitivity_analysis` took its method and its number of levels from its arguments, and
  SALib analyses the results of the plan of another sampling without an error when the number of rows fits;
  `sampling_morris` had no seed; and `sampling_sobol` drew its plan with `SALib.sample.saltelli`, which SALib
  announces that it will remove.
- **Affected files**: `accim/parametric_and_optimisation/sampling_plans.py` (new),
  `accim/parametric_and_optimisation/main.py`, `accim/parametric_and_optimisation/analysis.py`,
  `tests/parametric_and_optimisation/test_sampling_plans.py` (new),
  `tests/parametric_and_optimisation/test_mn_filter.py`,
  `tests/parametric_and_optimisation/test_set_setpoints_sensitivity.py`,
  `tests/parametric_and_optimisation/test_sensitivity_analysis_by_epw.py`,
  `docs/source/parametric_and_optimisation.rst`, `docs/source/api/accim.parametric_and_optimisation.rst`, notebook 05
  of the examples of the parametric module (the notebook and its page of the documentation), `CHANGELOG.md`,
  `DEVLOG.md`, `TODO.md`, `notes/decisions.md`, `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 100).
- **Finding or decision**: (1) The sampling is written in the plan and in the results, not in the object: each
  sampling method writes which one drew the plan, and with which arguments, in the attrs of its DataFrame
  (`attrs['sampling']`), and `run_parametric_simulation` copies it to its results, which their Pickle and JSON files
  and the plan of the checkpoints keep. An attribute of the object would be the sampling of the last plan drawn, which
  is not always the plan that is simulated. (2) `run_sensitivity_analysis` and `run_sensitivity_analysis_by_epw` take
  the method and the number of levels from there, and raise a `ValueError` for another method, for another number of
  levels, for `calc_second_order=False` with a plan of `sampling_sobol`, and for the plans of the other sampling
  methods; the results that do not say their sampling are analysed with the arguments of the call, as before. (3)
  `sampling_morris` and `sampling_sobol` take a seed (`None` by default), and the second one draws its plan with
  `SALib.sample.sobol`: its plans are not those of accim 1.1.0, and without a seed they are others in each call. (4) A
  defect found with it and fixed: with the m-n filter set, `run_parametric_simulation` filtered the plans of Sobol and
  of Morris too (24 of the 64 rows of one of Sobol were left), against what the documentation and the warnings of
  their sampling methods said; the plans that say their sampling are now simulated whole. (5) An independent review of
  the change before its commit (a subagent, which changed nothing) found five defects of it, reproduced and fixed
  here: the rows chosen from a plan said its sampling, since pandas keeps the attrs in them (the record of a plan of
  Sobol or of Morris tells its number of rows, and accim counts them: a plan with other rows is taken as one that does
  not say its sampling, with a warning, and the analysis of such results is refused); the comparators of two runs told
  the results that say their sampling from the same results without it (they do not compare it by default); `merge`
  kept the record of one plan for the rows of two (it keeps what their analysis needs); the rows that the m-n filter
  had excluded from the plan before were left with a plan of Sobol or of Morris; and `sampling_morris` stopped with a
  seed that is an integer of numpy. With them, `run_sensitivity_analysis_by_epw` puts the results of the session back
  when the analysis of a weather file stops. (6) A second independent review, of the change with those fixes, found no
  defect in what the code calculates and no study that worked and does not now. Of what it found, three things are
  fixed here (the building, counted as a parameter of the plan in a session loaded from the results of several
  buildings; the error of the rows, which did not tell how to analyse the first trajectories of a plan; and the
  grouping of a categorical column, which depended on the default of pandas), one is documented (a plan of Sobol or of
  Morris read from a CSV file is filtered as any other) and one is left as it is (the message of the m-n filter in a
  resumed run with such a plan).
  ([[decisions.md#2026-12-13 — The sensitivity analysis: the sampling that the plans and the results say|the decision]]:
  the three changes, by the author; the choices of the implementation, provisional.)
- **Validation**: the new tests fail with the code of the commit before: with the new module alone next to the
  `main.py` and the `analysis.py` of before, 26 of the 49 tests of the four files (18 of the 21 of the new file, whose
  other 3 test the module alone, the 4 new ones of the m-n filter and the 4 that now give a seed); and each of 36
  pieces of the new code taken out, one at a time, makes a new test fail (the detail, in [[../DEVLOG.md]]). The whole
  suite (`tests/core` and `tests/parametric_and_optimisation`, on a copy of the tree, eppy 0.5.69): 2584 passed and 1
  skipped, without a failure, in 1 h 20 min 44 s, the 2560 tests of the commit before and the 25 of this one. The docs
  build: exit 0 in 2 min 8 s, `build succeeded, 47 warnings.`; its log is that of the build of the entry below, line
  by line (without the folders of the copies), but for the numbers of the lines of four warnings of before (the
  `Unexpected indentation` of the docstrings of `set_mn_filter`, which has four more lines above it, and of
  `compare_simulation_instances`, which has two more) and for the lines of the highlighting of the code (one more,
  that of the new module, and the percentages of 30 others). Notebook 05: It was run again with the code of this entry
  (`docs/prepare_parametric_notebooks.py run`: 59 s, without errors, with the 12 simulations of its plan of Morris of
  seed 1) and exported to its page of the documentation (`export`), whose other outputs are those of this run too (the
  page was that of a run of 2026-11-02, with accim 1.0.0 in its messages). The run had
  `PYTHONWARNINGS=ignore:IProgress not found` in its environment: the Python of the server has no ipywidgets, and a
  first run had the warning of tqdm about it in the output of its first cell, which the page did not have (that of
  notebook 11, of this pull request, has it).
- **Next step**: the choices of the implementation of this entry are for the author to accept or change
  ([[decisions.md#2026-12-13 — The sensitivity analysis: the sampling that the plans and the results say|their record]]),
  with whether `setup.py` should ask for a minimum version of SALib, and with the new entry of [[../TODO.md]] (the
  error of the sensitivity analyses of a session loaded from results without its parameters, which does not say what
  the session lacks; it was so before this change). What the verdicts left for the author is in the entry below.

## 2026-12-13 — The verdicts of the author on the provisional choices of pull request 12 and on the questions of TODO.md (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the author asked for help to take the decisions that waited for them ("necesito que me ayudes a tomar
  las decisiones"): the 14 entries of [[decisions.md]] of 2026-12-09 to 2026-12-12 marked as provisional (115 numbered
  points), the provisional parts of five entries of November, and the 18 entries of [[../TODO.md]].
- **Affected files**: `notes/decisions.md`, `TODO.md`, `notes/BORRADOR_issue_eppy_EpBunch_repr_2026-12-13.md` (new),
  `notes/questions.md`, `DEVLOG.md`, `notes/work-log.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 99),
  `accim/sim/ems/static_setpoints.py` (a docstring) and `docs/source/4_detailed use.md` (a sentence of section 4.2.7).
- **Finding or decision**: the whole list was given to the author as 22 points, by what each one weighs, with a
  recommendation for each one: five that deserved their attention (the new names that the users see, the timesteps at
  a limit of the causal band, the relative humidity that the hooks read, the slope of the fallback of the EMS, and the
  sensitivity analysis), eleven to leave as they are, the other choices of the implementation to accept together, and
  five that only the author can do. They answered "Sí, todas"
  ([[decisions.md#2026-12-13 — The verdicts of the author on the provisional choices of pull request 12 and on the questions of TODO.md|the verdicts]]).
  The only new work is that of the sensitivity analysis, the next task. Ten entries leave [[../TODO.md]], and four are
  rewritten or have a new status.
- **Validation**: no code and no test is changed. The whole suite (`tests/core` and
  `tests/parametric_and_optimisation`, on a copy of the tree, eppy 0.5.69): 2559 passed and 1 skipped, without a
  failure, in 1 h 25 min 38 s, the same tests as the commit before. The docs build: exit 0 in 1 min 59 s, `build
  succeeded, 47 warnings.`; its log is that of the build of the entry below, line by line (391 lines, without the
  folders of the copies). A first build, launched on the copy of the suite before it, had no pandoc on its `PATH` and
  stopped at the first notebook (`PandocMissing`). What the verdicts say of the code, of the entries of the notes and
  of the measurements was checked against them; the list is in [[../DEVLOG.md]].
- **Next step**: the sensitivity analysis (its entry of [[../TODO.md]], now a task). For the author: to read the page
  of notebook 11, to send the issue to eppy ([[BORRADOR_issue_eppy_EpBunch_repr_2026-12-13.md]]), the review of the
  setpoints of the ATHB in mixed mode, the spreadsheet of the full table of the setpoints, and what `TODO.md` should
  say of the validation study of block F and of the message to Ruiji Sun.

## 2026-12-12 — The outputs with a schedule of their own in the reader of accim of the ESO files (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: what the entry below left for the author about the reader of accim of the ESO files ([[../TODO.md]],
  the entry "The outputs with a schedule of their own in the results of the simulations: whether accim should read
  them"): `read_eso_using_readvarseso` listed the outputs whose `Output:Variable` objects have a schedule (their field
  Schedule Name, which a model generated by DesignBuilder may have) under the frequency `Other`, with the end of the
  name of the schedule as their variable. The author decided on 2026-12-12 to fix it: the reader lists them with their
  variable and their frequency, and how to tell apart two outputs that differ in the schedule only is a provisional
  choice.
- **Affected files**: `accim/utils/outputs.py`, `tests/core/test_utils_outputs_schedules.py` (new),
  `tests/parametric_and_optimisation/test_outputs_with_schedule.py`, `docs/source/parametric_and_optimisation.rst`
  (step 3), `CHANGELOG.md`, `DEVLOG.md`, `TODO.md`, `notes/decisions.md`, `notes/work-log.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (section 98).
- **Finding or decision**: (1) The cause is in how the reader took the names from the columns of ReadVarsESO, which
  writes the name of the schedule after the frequency of the column of such an output (`BLOCK1:ZONE1:Zone Mean Air
  Temperature [C](Hourly:ON)`): the frequency, from the end of the column, and the key and the variable, from the text
  before and after its last ':'. (2) An output with a schedule is now read as the same output without it
  (`_csv_column_and_schedule`, in `read_csv_outputs`): in the table of its frequency, with its key, its variable and
  its units, and with its values in the rows in which EnergyPlus reported it. (3) Measured: EnergyPlus reports an
  output with a schedule and the same output without it as different outputs, and a model generated by DesignBuilder
  to which accim adds its outputs has them. Of the outputs that the file has more than once, the one without a
  schedule keeps its name and each of those with a schedule has the name of its schedule after the variable (`Zone
  Operative Temperature (ON)`); the metadata of a file with such outputs have the column `Schedule`. (4) The results
  of a file without such outputs are as before, and the outputs of the frequency `Detailed` stay under `Other`.
  ([[decisions.md#2026-12-12 — The outputs with a schedule of their own in the reader of accim of the ESO files|the decision]]:
  that the reader lists them so, by the author; the choices of the implementation, provisional.)
- **Validation**: the new tests pass: 4 in the new `tests/core/test_utils_outputs_schedules.py` (the name of a column
  without the schedule; a CSV file with an output of each frequency with a schedule, with the tables of the same file
  without the schedules; a file with the same output with and without a schedule; and, with EnergyPlus 25.1, the
  sample model with eight outputs, three of them the same output without a schedule and with two schedules) and 1 more
  in `tests/parametric_and_optimisation/test_outputs_with_schedule.py` (the hourly outputs that the parametric module
  reads from an ESO file with outputs with a schedule). With the code of the commit before, the five fail (the new
  module, on the import of the function that this commit adds; without that import, three of its four tests on the
  outputs under `Other`), and the tests of the two modules pass also with eppy 0.6.7. The whole suite (`tests/core`
  and `tests/parametric_and_optimisation`, on a copy of the tree, eppy 0.5.69): 2559 passed and 1 skipped, without a
  failure, in 1 h 19 min 40 s. The docs build: exit 0 in 2 min 1 s, with the same 59 lines of warnings. Measured on
  two simulations (the sample model with eleven outputs with a schedule, and the model of the PTAC units generated by
  DesignBuilder with the outputs of accim next to its own): the outputs that were under `Other` are in the tables of
  their frequencies with the values of before, the outputs of before have the same values in the same rows, and
  `verify_accim_simulation` gives the same result; those and the other measurements are in [[../DEVLOG.md]].
- **Next step**: whether besos should read the outputs with a schedule, so that a study can keep them, and the choices
  of the reader (the name of the schedule after the variable, the column `Schedule`, the outputs of the frequency
  `Detailed`) are for the author to decide, in the entry of [[../TODO.md]], rewritten ("The outputs with a schedule of
  their own in the results of a study: whether besos should read them, and the choices of the reader of accim").

## 2026-12-12 — The test simulation of the outputs with a model whose outputs have a schedule of their own (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the finding of the entry below of the parametric study of the GUI ([[../TODO.md]], the entry "The
  test simulation of the outputs stops with a model whose outputs have a schedule of their own", which leaves the
  file): the study of the tab, and `discover_available_outputs()` in a script, stopped with `AttributeError:
  'NoneType' object has no attribute 'keys'` with a model whose `Output:Variable` objects have a schedule, as that of
  the PTAC units of the tests, generated by DesignBuilder. The author decided on 2026-12-12 how to fix it: the test
  simulation without the schedule of the outputs in its copy of the model, and an error that says the cause.
- **Affected files**: `accim/utils/outputs.py`, `accim/_besos_compat.py`, `accim/parametric_and_optimisation/main.py`,
  `tests/parametric_and_optimisation/test_outputs_with_schedule.py` (new), `tests/core/test_gui.py`,
  `docs/source/parametric_and_optimisation.rst` (step 3), `docs/source/4_detailed use.md` (section 4.10),
  `CHANGELOG.md`, `DEVLOG.md`, `TODO.md`, `notes/decisions.md`, `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md`
  (section 97).
- **Finding or decision**: (1) The cause is in how besos reads the ESO file: EnergyPlus writes the name of the
  schedule of an output at the end of its line, and besos does not read the lines of the daily, monthly and run period
  outputs with it, nor those of a schedule whose name has spaces; it reads the other hourly and timestep ones with the
  name in their frequency (`Hourly,ON`). The patch of accim for those files warns and returns None, which the test
  simulation took as the results. (2) The test simulations of the outputs (that of the ESO file, and that of the RDD
  and MDD files) run within a context that blanks the field Schedule Name of the `Output:Variable` objects of the
  model and puts it back after it (`_outputs_without_schedule`): the copy that besos writes has no schedule in its
  outputs, and the model keeps them. (3) Measured for this fix: a study whose model keeps a daily output with a
  schedule stopped in its first simulation with `TypeError: 'NoneType' object is not subscriptable`. The patch of
  `read_eso` now keeps why besos could not read the last ESO file, and the errors that follow say it, with what to
  change in the model when the line ends with the name of a schedule: that of the test simulation, and that of an
  evaluation of a study (a patch of `EvaluatorEP.eval_single`). The evaluations that read no results go on as before.
  (4) Found while checking the fix: `accim.utils.identify_variable_key_pattern` did not find the variable that the
  model reports with a schedule (ReadVarsESO writes the name of the schedule in the column of such an output, and the
  reader of accim splits the name at its last colon); its simulation runs within the context too.
  ([[decisions.md#2026-12-12 — The outputs with a schedule of their own: the test simulations and the errors|the decision]]:
  the way of the fix, by the author; the choices of the implementation, provisional.)
- **Validation**: the new tests pass: 7 in the new `tests/parametric_and_optimisation/test_outputs_with_schedule.py`
  (the context; the ESO files that besos reads and does not read, with the warning and the message; the error of the
  test simulation whose results besos does not return; and, with EnergyPlus 25.1, the test simulations of a model with
  five outputs with a schedule, the key pattern of a variable that the model reports with a schedule, a study whose
  model keeps a daily output with a schedule, and the evaluations of an evaluator of besos) and 1 more in
  `tests/core/test_gui.py` (the study of the tab on a model with three outputs with the schedule `On`, with the
  results of the model with those outputs without a schedule, digit by digit). The eight fail with the code of the
  commit before, and the 7 of the new module pass also with eppy 0.6.7. The whole suite (`tests/core` and
  `tests/parametric_and_optimisation`, on a copy of the tree, eppy 0.5.69): 2554 passed and 1 skipped, without a
  failure, in 1 h 19 min 56 s. The docs build: exit 0 in 1 min 59 s, with the same 59 lines of warnings. The study of
  the tab on the model of the PTAC units of the tests as it is, which stopped before, runs with the three kinds of
  parameters, each with the results of the model without its eight outputs with a schedule, digit by digit; those and
  the other measurements are in [[../DEVLOG.md]].
- **Next step**: whether accim should read the outputs with a schedule in the results of the simulations, so that a
  study can keep them, is for the author to decide, in a new entry of [[../TODO.md]] ("The outputs with a schedule of
  their own in the results of the simulations: whether accim should read them"), with what the reader of accim of the
  ESO files lists for them.

## 2026-12-12 — A notebook of the setpoints of the SET: a parametric simulation and an optimisation (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the twelfth and last of the extensions that the author asked for ([[../TODO.md]], the entry of the
  extensions, which leaves the file; the third of the three that the author asked on 2026-12-12 to go on with,
  autonomously): a notebook with a parametric simulation and an optimisation of the setpoints of the SET, with those
  of the parametric module, and its page of the documentation.
- **Affected files**: `accim/sample_files/jupyter_notebooks/parametric_and_optimisation_examples`
  (`11_set_setpoints_parametric_and_optimization.ipynb`, new, and `README.md`),
  `docs/source/jupyter_notebooks/parametric_and_optimisation_examples` (the page of the notebook, new, and
  `index.rst`), `docs/source/parametric_and_optimisation.rst`, `docs/source/2_installation.md`, `README.md`,
  `docs/README.md`, `docs/prepare_parametric_notebooks.py` (its docstring),
  `accim/parametric_and_optimisation/patches.py`, `accim/parametric_and_optimisation/main.py`,
  `tests/parametric_and_optimisation/test_set_setpoints_notebook.py` (new),
  `tests/parametric_and_optimisation/test_people_inputs_parameters.py`, `CHANGELOG.md`, `DEVLOG.md`, `TODO.md`,
  `notes/decisions.md`, `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 96).
- **Finding or decision**: (1) A topic tutorial, number 11, in two parts: a parametric simulation of `'set setpoints'`
  with the hook (the full set of `set_midpoint`, `set_band` and `set_clo`, with the energy meters and the hours with a
  setpoint at a limit) and an optimisation of `'sun2026 setpoints'` in comfort mode 2 with the fallback of the EMS
  (`set_offset` and `air_velocity_cooling_season`; the electricity of the HVAC system and the mean absolute causal TSV
  as the objectives, and two constraints, with `SetComfort`), with a seed, on the high-performance sample model in
  Seville in full air-conditioning. (2) Found with its optimisation: `run_optimisation` with several processes stopped
  in every evaluation when a parameter adds objects to the model (those of the schedules of the People objects), since
  eppy had no IDD in the processes of platypus, which receive the model pickled; each of them now reads the IDD of the
  model once (`_ensure_idd_of_model`). (3) A test runs the code of the notebook with a run period of two days, which
  no other notebook of the examples has. The choices of the notebook are the author's to confirm
  ([[decisions.md#2026-12-12 — The notebook of the setpoints of the SET: the choices of the implementation|the decision]],
  provisional).
- **Validation**: the new tests pass: 4 in the new `tests/parametric_and_optimisation/test_set_setpoints_notebook.py`
  (the format of the notebook; its imports, its parameters and its metrics; its page of the documentation; and its
  code, run with a run period of two days and two processes), 2 more in
  `tests/parametric_and_optimisation/test_people_inputs_parameters.py` (the modifier of a parameter of the People
  objects in a process that has read no model, and an optimisation in two processes whose evaluation gives, digit by
  digit, the results of a parametric simulation of its values; without the fix, it fails), and the case of the new
  page in `tests/core/test_docs_notebook_pages.py`. The two of the fix pass also with eppy 0.6.7. The whole suite
  (`tests/core` and `tests/parametric_and_optimisation`, on a copy of the tree, eppy 0.5.69): 2546 passed and 1
  skipped, without a failure, in 1 h 19 min 21 s. The docs build: exit 0 in 2 min 0 s, with the 59 lines of warnings
  that it had before this task: the new page adds none. The notebook, run as it is for its page (the whole year),
  ended without an error in about 2 min; its results and the measurements of the fix are in [[../DEVLOG.md]].
- **Next step**: none of the extensions is left. What this one left for the author to decide is in a new entry of
  [[../TODO.md]] ("The notebook of the setpoints of the SET: the choices to confirm, and what it leaves out"), as what
  the others left is in theirs.

## 2026-12-12 — The setpoints of the hooks in the parametric study of the GUI (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the eleventh of the extensions that the author asked for ([[../TODO.md]], the entry of the
  extensions, which loses its line "The parameters types of the setpoints of the SET in the parametric tab of the
  GUI"; the second of the three that the author asked on 2026-12-12 to go on with, autonomously): the tab "8.
  Parametric study" of the GUI with the parameters types of the setpoints of a hook, and the arguments of
  `setpoints_arguments` in fields as those of the tab "3. Setpoints of a hook".
- **Affected files**: `accim/gui/forms.py`, `accim/gui/app.py`, `accim/gui/tasks.py`, `tests/core/test_gui.py`,
  `docs/source/4_detailed use.md` (section 4.10), `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`,
  `DEVLOG.md`, `TODO.md`, `notes/decisions.md`, `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 95).
- **Finding or decision**: (1) The four parameters types of the hooks (`set setpoints`, `sun2026 setpoints`, `athb
  setpoints`, `pmv hook setpoints`) in `PARAMETERS_TYPES`, with the parameters of `params_dicts` written in the forms
  module and a test that compares them. (2) `setpoints_arguments` from the fields of the tab 3, in a frame of the tab
  8, built by one function for both forms (`_hook_function_arguments`), and returned with those types only: the
  arguments and the steps of the other types are what they were. (3) The form checks what needs no model (`tsv_limit`
  as options with its three values; in a Latin hypercube sample, ranges of a heating and a cooling setpoint that do
  not overlap), and the task runs the check of the parameters of the parametric module
  (`set_setpoints.check_parameters`) before the test simulation of the outputs, so its errors are shown at once. (4)
  The results are the sums of the meters, as with the other types: the results of the comfort of the SET in the tab
  are left for the author
  ([[decisions.md#2026-12-12 — The setpoints of the hooks in the parametric tab of the GUI: the choices of the implementation|the decision]],
  provisional).
- **Validation**: the new tests pass (24 more in `tests/core/test_gui.py`: the parameters of the form against those of
  the parametric module; the arguments of a study of each type and 18 forms that are refused; the task with a
  simulation that records its calls; the tab and its sessions; and two studies with EnergyPlus on the sample model, of
  comfort standard 24 with the fallback of the EMS and of the setpoints of the SET with their hook), and the 155 of
  the module of before pass as they were, none changed. The whole suite (`tests/core` and
  `tests/parametric_and_optimisation`, on a copy of the tree, eppy 0.5.69): 2539 passed and 1 skipped, without a
  failure, in 1 h 19 min 4 s. The docs build: exit 0 in 1 min 59 s, with the 59 lines of warnings that it had before
  this task. The measurements (ten studies run by the task of the GUI with the arguments of its form, in full
  air-conditioning, in mixed mode and with a model that has an HVAC system of its own) are in [[../DEVLOG.md]].
- **Next step**: the last of the extensions ([[../TODO.md]], the entry of the extensions): the notebook with a
  parametric simulation and an optimisation of the setpoints of the SET. What this one left for the author to decide
  is in a new entry of [[../TODO.md]] ("The parametric study of the GUI with the setpoints of the hooks: the results
  of the comfort of the SET"), and a finding of its measurements, which it did not change, in another ("The test
  simulation of the outputs stops with a model whose outputs have a schedule of their own").

## 2026-12-12 — Objectives and constraints of the comfort of the SET for the optimisations (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the tenth of the extensions that the author asked for ([[../TODO.md]], the entry of the extensions,
  which loses its line "Objectives and constraints of the comfort of the SET for the optimisations"; the author asked
  on 2026-12-12 to go on with the three that were left, autonomously): objectives and constraints of an optimisation
  with the hours within the causal band, the mean causal TSV and the hours with a setpoint at a limit, with
  `WorstPeriodDeviation` as the pattern.
- **Affected files**: `accim/parametric_and_optimisation/objectives.py`, `accim/parametric_and_optimisation/main.py`,
  `accim/sim/comfort_hooks.py` (a docstring), `tests/parametric_and_optimisation/test_set_comfort_objectives.py`
  (new), `docs/source/parametric_and_optimisation.rst`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `DEVLOG.md`,
  `TODO.md`, `notes/decisions.md`, `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 94).
- **Finding or decision**: (1) Three reducers of the outputs of each zone (`hours_in_causal_band`, `mean_causal_tsv`,
  `hours_at_setpoint_limit`), which check the name of the output and its values, for both kinds of simulations. (2)
  `SetComfort`, a reader of besos with seven metrics for a zone or the building in the run period of each evaluation
  (the occupied hours within the band and out of it, their percentages of the occupied hours of the evaluation, the
  mean causal TSV of the occupied hours and that of its absolute value, and the hours at a setpoint limit), which the
  evaluators of the optimisations set up with their models. (3) `RunPeriodReader`, the class that `SetComfort` and
  `WorstPeriodDeviation` share, and the argument `readers` of `set_output_readers`, with which a reader given as an
  object can be an objective. (4) Measured in a day of July of the sample model with the hook: a zone that arrives at
  a setpoint that is the limit of the band passes it for some timesteps, which the output counts as out of the band
  (1.4 % and 3.5 % of the occupied hours with the bands of ±0.5 and ±1.0); the documentation says so, and the output
  is left as it is. The choices are in
  [[decisions.md#2026-12-12 — The objectives and the constraints of the comfort of the SET: the choices of the implementation|the decision]],
  provisional, pending author.
- **Validation**: the new tests pass (`tests/parametric_and_optimisation/test_set_comfort_objectives.py`, 16: the
  reducers and their checks; the metrics of `SetComfort` with hand-made results, its errors and its setup; an
  evaluation of besos against the hourly outputs; a parametric simulation with the reducers against the CSV files; and
  two optimisations, with the fallback of the EMS and with the hook), and those of `WorstPeriodDeviation` pass as they
  were, none changed. The whole suite (`tests/core` and `tests/parametric_and_optimisation`, on a copy of the tree,
  eppy 0.5.69): 2515 passed and 1 skipped, without a failure, in 1 h 18 min 38 s. The docs build: exit 0 in 2 min 13
  s, with the 59 lines of warnings that it had before this task. The measurements are in [[../DEVLOG.md]].
- **Next step**: the two extensions that are left, in their order ([[../TODO.md]], the entry of the extensions): the
  parameters types of the setpoints of the SET in the parametric tab of the GUI, and the notebook. What this one left
  for the author to decide is in a new entry of [[../TODO.md]] ("The objectives of the comfort of the SET: what is
  left").

## 2026-12-10 — A faster hook of comfort standard 24: the SET with the function of the two-node model of pythermalcomfort (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the ninth of the extensions that the author asked for ([[../TODO.md]], the entry of the extensions,
  which loses its line "A faster hook of comfort standard 24"): find where the time of the hook of comfort standard 24
  goes (7 min 30 s for a year of the sample model, against 33 s with EnergyPlus alone) and make it faster without
  changing its setpoints.
- **Affected files**: `accim/sim/comfort_hooks.py`, `accim/sim/energyplus_api/model_hooks.py` and
  `accim/parametric_and_optimisation/set_setpoints.py` (their docstrings), `tests/core/test_set_function.py` (new),
  `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`, `DEVLOG.md`,
  `TODO.md`, `notes/decisions.md`, `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 93).
- **Finding or decision**: (1) Nine tenths of the time of each SET were not the two-node model: `set_tmp` validates
  its inputs twice and makes a `numpy.vectorize` of the function of the model that numba compiles in each call (about
  190 of the 208 µs of a call with two temperatures; the function itself takes 7.6 µs for each set of inputs). The
  first calls of pythermalcomfort and numba were not the problem (0.02 s besides the import), nor the bisection
  itself. (2) accim now calls that function itself (`_gagge_two_nodes_optimized`), with the arguments and the vapour
  pressure that `set_tmp` gives it: the same SET, bit by bit, in 30 µs. It is not part of the interface of
  pythermalcomfort, so the first SET of each process compares it with `set_tmp` in five sets of inputs and falls back
  to `set_tmp`, with a warning, if they differ or the function is not there; the environment variable `ACCIM_SET_TMP`
  asks for `set_tmp`; and the inputs that the hooks do not give (lists, None, other postures) still go to `set_tmp`,
  with its checks. (3) The bisection of the hooks does its arithmetic with the numbers of Python (0.1 ms less each,
  the same temperatures). (4) Three quarters of the calls of the hook in a simulation of three days are those of the
  design days of the sizing and of their warm-up days, which are not skipped (the sizing would change). (5) A table as
  that of `SetSetpointHook(method='table')` does not fit comfort standard 24, whose setpoints depend on five inputs of
  each zone in each timestep. (6) The result: a bisection of both setpoints takes 0.43 ms instead of 2.96 ms; three
  days of the sample model with the hook, 14 to 15 s instead of 43 s; a year, about 2 min instead of 7 min 30 s,
  against 34 s with EnergyPlus alone; and the output files of EnergyPlus are the same, digit by digit. (7) The hooks
  of the ATHB and of the PMV are now the slow ones (0.57 and 0.99 ms for each bisection): they are left to the author,
  with the import of pythermalcomfort and the two reads of the model in each simulation, in a new entry of
  [[../TODO.md]]. The choices, provisional, are in `notes/decisions.md` (2026-12-10).
- **Validation**: the new tests pass (`tests/core/test_set_function.py`, 7: the SET against `set_tmp`, bit by bit; the
  choice of the first SET of a process; the inputs that still get `set_tmp`; the bisection against that of before; the
  setpoints of the hooks; and a simulation with EnergyPlus with the same results, digit by digit), and those of the
  hooks pass as they were, none changed. The whole suite (`tests/core` and `tests/parametric_and_optimisation`, on a
  copy of the tree, eppy 0.5.69): 2499 passed and 1 skipped, without a failure, in 1 h 13 min 59 s. The docs build:
  exit 0 in 2 min 6 s, with the 59 lines of warnings that it had before this task. The measurements are in
  [[../DEVLOG.md]].
- **Next step**: none of the list is begun: the author asked on 2026-12-10 to finish the tasks that were begun and to
  leave the others pending (the objectives and constraints of the comfort of the SET, the parametric tab of the GUI
  and the notebook: [[../TODO.md]], the entry of the extensions).

## 2026-12-10 — Comfort standard 24 in `AddAccis`, with its hook and the fallback of the EMS (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the eighth of the extensions that the author asked for ([[../TODO.md]], the entry "`AddAccis` with
  comfort standard 24 and the fallback of the EMS", which is closed): `AddAccis` writes the output IDFs of comfort
  standard 24 (INT Sun2026 SET) in one step, with the objects of its hook and of the fallback of the EMS, and with the
  design that the entry left to the task (its arguments, the comfort temperature and the applicability limits of its
  zones, the People objects, tests and the golden master).
- **Affected files**: `accim/sim/accis.py`, `accim/sim/generation.py`, `accim/sim/comfort_hooks.py`,
  `accim/sim/standards.py`, `accim/sim/preview.py`, `accim/sim/prompts.py`, `accim/sim/ems/setast.py`,
  `accim/sim/ems/setpoint_lines.py`, `accim/sim/ems/static_setpoints.py`, `accim/sim/ems/inputs.py`,
  `accim/sim/ems/objects.py`, `accim/sim/ems/programs.py`, `accim/utils/ems_code.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`,
  `accim/parametric_and_optimisation/parameters.py`, `accim/parametric_and_optimisation/params_dicts.py`,
  `accim/gui/forms.py`, `accim/gui/app.py`, `tests/core/test_sun2026_add_accis.py` (new),
  `tests/core/test_sun2026_set.py`, `tests/core/test_ems_code.py`, `tests/core/test_zone_arguments.py`,
  `tests/core/test_gui.py`, `tests/core/test_golden_master.py`, `tests/core/golden_master` (`configs.py`, `runner.py`,
  `README.md` and the two new golden files), `docs/source/4_detailed use.md`,
  `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`, [[../TODO.md]], [[../DEVLOG.md]], [[decisions.md]],
  `CAMBIOS_CODIGO_v1.2.0.md` (section 92).
- **Finding or decision**: (1) The output IDF of comfort standard 24 is the model of the two steps made in one:
  `AddAccis` writes the model with the ACCIS, sets the arguments of the combination in a model of its own and calls
  `apply_sun2026_setpoints(..., ems_fallback=True)` with `tsv_limit`, `set_offset` (comfort mode 2 only),
  `ems_relaxation` and `ems_slope`, so there is one code of the hook and of the feedback. A test compares it, object
  by object, with the model of the two steps over JPN Aqilah 2025 in comfort mode 0, and their results in EnergyPlus
  with both backends: the same, digit by digit, but for the outputs of the code of the comfort standard. (2) Comfort
  standard 24 got EMS code, only in the models prepared for it (`setast.HOOK_COMFORT_MODES`): the static setpoints of
  the zone in the timesteps without those of the hook or of the feedback. The other programs of the comfort standard
  needed nothing new: the `else` of their chains gives a comfort standard without a branch no comfort temperature and
  applicability limits of 50, so every hour is "non applicable cold" for the counters with applicability. The output
  IDFs of the other comfort standards, and the 31 golden files of before, do not change. (3) What cannot be a comfort
  standard as the others says so: all the zones of an output IDF of comfort standard 24 have it (`zone_arguments`),
  `modify_accis` and the parameters of the ACCIS neither give it to a zone nor change the category or the comfort mode
  of the zones that have it (`modify_set_setpoints` does, in the hook and in the zones), and `compute_setpoints` takes
  it with the setpoints of the hook only. (4) The first comparison with the model of the two steps differed at the
  1e-8 to 1e-10 level: that model had been saved with `idf.saveas`, which writes the coefficients of the curves of the
  VRF systems with 7 digits, while the output IDFs of `AddAccis` keep their text; saved within
  `numbers_with_all_digits()`, the results are the same. (5) Measured ([[../DEVLOG.md]] has the numbers): one
  simulation of three days of July takes 2 s with EnergyPlus alone and 50 s with the hook; from the second day, the
  cooling setpoints of the feedback are 0.20 and 0.22 K above those of the hook on average (0.38 K in absolute value).
  (6) Tests whose specification changed: the test that fixed that `AddAccis`, the arguments of the zones, the EMS code
  and the list of the GUI refused comfort standard 24 (`tests/core/test_sun2026_set.py`, renamed), and the cases of
  comfort standard 24 of the tables of `tests/core/test_ems_code.py` and `tests/core/test_zone_arguments.py`, which
  expected "has no EMS code"; none skipped or weakened. (7) Two questions are left to the author in a new entry of
  [[../TODO.md]]: the hours with applicability of the zones of comfort standard 24, and whether `AddAccis` should
  request the outputs that check 4 needs. The choices are provisional
  ([[decisions.md#2026-12-10 — Comfort standard 24 in `AddAccis`: the choices of the implementation|the decision]]).
- **Validation**: the new and changed tests pass (`tests/core/test_sun2026_add_accis.py`, 14; two new cases of
  `tests/core/test_gui.py`; `tests/core/test_golden_master.py`, 38, with the two new configurations and a new test;
  `tests/core/test_sun2026_set.py`, `tests/core/test_ems_code.py` and `tests/core/test_zone_arguments.py` with the
  cases of comfort standard 24 that changed). The whole suite (`tests/core` and `tests/parametric_and_optimisation`,
  on a copy of the tree, eppy 0.5.69): 2492 passed and 1 skipped, without a failure, in 1 h 23 min 16 s. The docs
  build: exit 0 in 1 min 54 s, with the 59 lines of warnings that it had before this task. The measurements are in
  [[../DEVLOG.md]].
- **Next step**: a faster hook of comfort standard 24 ([[../TODO.md]], the entry of the extensions); then the
  objectives and constraints of SET comfort, the parametric tab of the GUI and the notebook.

## 2026-12-10 — The fallback of the EMS for the setpoints of the SET of `apply_set_setpoints` (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the seventh of the extensions that the author asked for ([[../TODO.md]], the entry of the
  extensions): a fallback of the EMS for the setpoints of `apply_set_setpoints`, as that of comfort standard 24, so
  that its models also run with EnergyPlus alone.
- **Affected files**: `accim/sim/ems/set_feedback.py`, `accim/sim/comfort_hooks.py`,
  `accim/sim/ems/hook_setpoints.py`, `accim/run/run.py`, `accim/sim/energyplus_api/runner.py`,
  `accim/utils/verification.py`, `accim/parametric_and_optimisation/params_dicts.py`,
  `accim/parametric_and_optimisation/parameters.py`, `accim/parametric_and_optimisation/set_setpoints.py`,
  `accim/parametric_and_optimisation/patches.py`, `accim/parametric_and_optimisation/main.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_set.py`, `accim/gui/forms.py`, `accim/gui/app.py`,
  `tests/core/test_set_fallback.py` and `tests/parametric_and_optimisation/test_set_fallback_parameters.py` (new),
  `tests/core/test_hook_arguments.py`, `tests/core/test_gui.py`, `tests/core/test_verify_hook_setpoints.py`,
  `tests/parametric_and_optimisation/test_set_setpoints_parameters.py`,
  `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py`, `docs/source/4_detailed use.md`,
  `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`, [[../TODO.md]], [[../DEVLOG.md]], [[decisions.md]],
  `CAMBIOS_CODIGO_v1.2.0.md` (section 91).
- **Finding or decision**: (1) The feedback of `accim.sim.ems.set_feedback` already took two setpoints of the SET, so
  the fallback of `apply_set_setpoints` is that program without the lines of the causal TSV, with the setpoints of the
  function. It reads the SET of the Pierce model of EnergyPlus, which takes the occupants from the schedules of the
  People objects and the mean radiant temperature of each zone, so it is for the hook that reads the same inputs
  (`method='bisection'`, `tr_mode='zone'`, and `met`, `clo`, `air_speed` and `air_speed_heating` None); with other
  arguments the function raises a ValueError that names them, before it changes the model. (2) Measured against the
  hook with the sample model in Seville ([[../DEVLOG.md]] has the numbers): while a zone is cooled, its cooling
  setpoint is 0.10 to 0.35 K below that of the hook (most of it, the SET of EnergyPlus, which is 0.12 to 0.19 K above
  that of the hook there), and with the windows of the model closed the electricity for cooling of a week is 0.7 %
  above that of the hook in July and 4.9 % above in January; the setpoint far from the zone is an estimate with the
  slope, about 1 K off in winter with the default (1.0 K of SET per K fits the 0.5 clo of summer, about 0.8 the 1.0
  clo of winter); the windows of the sample model, which open above 24 °C with a control of their own, open in
  different timesteps in the two simulations, and with them the energies of the week of January are far apart (423
  against 243 MJ of electricity for cooling); and with 1.2 met the cooling setpoints are 0.9 K below those of the hook
  (the SET of EnergyPlus above about 1.05 met). (3) No hook checks the setpoints of the models that EnergyPlus runs
  alone, so in the parametric module the patched `run_energyplus` of BESOS reads the pair that the model keeps and
  raises the error of the hook for a heating setpoint of the SET that is not lower than the cooling one. (4) Accim
  without pythermalcomfort prepares and modifies these models (the hook by bisection calculates no SET until it runs),
  and the sample model of EnergyPlus 9.6, whose Python API cannot run the hooks, runs with the fallback (a test). (5)
  Tests whose specification changed: the error of `modify_set_setpoints` for `ems_slope` in a model without the
  fallback, the list of the parameters of `'set setpoints'`, `ems_fallback` as an argument that `apply_set_setpoints`
  and the form of the GUI did not take, the message for the models of an EnergyPlus version before 24.2, and the
  models of the test module of check 4 ([[../DEVLOG.md]] lists them); none skipped or weakened. The choices are
  provisional
  ([[decisions.md#2026-12-10 — The fallback of the EMS for the setpoints of the SET of `apply_set_setpoints`: the choices of the implementation|the decision]]).
- **Validation**: the new and changed tests pass (`tests/core/test_set_fallback.py`, 9;
  `tests/parametric_and_optimisation/test_set_fallback_parameters.py`, 6; one new case of `tests/core/test_gui.py` and
  one of `tests/core/test_verify_hook_setpoints.py`). The whole suite (`tests/core` and
  `tests/parametric_and_optimisation`, on a copy of the tree, eppy 0.5.69): 2470 passed and 1 skipped, without a
  failure, in 1 h 23 min 2 s. The docs build: exit 0 in 1 min 54 s, with the 59 lines of warnings that it had before
  this task (a first build had two more: an inline literal of the docstring of modify_ems_slope cut by the end of a
  line in its "Usage" section, whose lines napoleon takes one by one; it is in one line now). The measurements are in
  [[../DEVLOG.md]].
- **Next step**: comfort standard 24 in `AddAccis`, with its fallback of the EMS ([[../TODO.md]], its entry); then the
  faster hook of comfort standard 24, the objectives and constraints of SET comfort, the parametric tab of the GUI
  and the notebook.

## 2026-12-10 — The schedules of the People objects as parameters of the setpoints of the hooks (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the sixth of the extensions that the author asked for ([[../TODO.md]], the entry of the
  extensions): the metabolic rate, the clothing insulation and the air speed of the People objects, for the whole
  year and by season, as parameters of the parametric module for the models whose hook reads the occupants from
  them.
- **Affected files**: `accim/sim/apmv.py`, `accim/sim/comfort_hooks.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_apmv.py`,
  `accim/parametric_and_optimisation/params_dicts.py`, `accim/parametric_and_optimisation/parameters.py`,
  `accim/parametric_and_optimisation/set_setpoints.py`, `tests/core/test_update_people_sensors.py` and
  `tests/parametric_and_optimisation/test_people_inputs_parameters.py` (new),
  `tests/core/test_pmv_input_parameters.py`, `tests/parametric_and_optimisation/test_set_setpoints_parameters.py`,
  `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py`,
  `tests/parametric_and_optimisation/test_legacy_names.py`, `tests/core/test_energyplus_versions.py`,
  `docs/source/parametric_and_optimisation.rst`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, [[../TODO.md]],
  [[../DEVLOG.md]], [[decisions.md]], `CAMBIOS_CODIGO_v1.2.0.md` (section 90).
- **Finding or decision**: (1) The parameters `clothing_insulation`, `activity_level` and `air_velocity` of
  `'apmv setpoints'` could not just be added to the parameters types of the hooks: the sensors of a hook read the
  schedules that the People objects had when the model was prepared, and `set_pmv_input_parameters` gives them new
  ones, so the setpoints would not have followed the parameter. `update_people_sensors` (new, in
  `accim.sim.comfort_hooks`) adds the sensors again; the modifiers call it. (2) In a model with the ACCIS,
  `set_pmv_input_parameters` wrote the Fanger model over the first thermal comfort model of the People objects,
  whose running mean a sensor of the ACCIS reads, and EnergyPlus stopped with a fatal error: fixed (the Fanger model
  goes to the first empty field). (3) Six new parameters, the value of each input in the heating season and in the
  cooling season, which is that of the ACCIS of each zone; each keeps the value of the other season, which
  `set_pmv_input_parameters` now reads from the schedule of the People object (one value for the year, or one of
  its own schedules with the same days), and stops with an error for any other schedule. (4) `set_parameters`
  refuses the parameter of the whole year with those of its seasons, the parameters of an input of which the model
  keeps a number, and the models with several People objects in a zone of the hook. (5) Tests whose specification
  changed: one case of the wrong values of `set_pmv_input_parameters`, the lists of the parameters of the four
  parameters types, that of the names without a name of accim 0.x, and the thermal comfort models that a test of
  `tests/core/test_energyplus_versions.py` expected after `set_pmv_input_parameters`, which were those of before the
  fix (the first run of the whole suite found it; [[../DEVLOG.md]] lists them); none skipped or weakened. The
  choices are provisional
  ([[decisions.md#2026-12-10 — The schedules of the People objects as parameters of the setpoints of the hooks: the choices of the implementation|the decision]]).
- **Validation**: the new and changed tests pass (`tests/core/test_update_people_sensors.py`, 17;
  `tests/parametric_and_optimisation/test_people_inputs_parameters.py`, 10; 10 new cases of
  `tests/core/test_pmv_input_parameters.py`). The whole suite (`tests/core` and `tests/parametric_and_optimisation`,
  on a copy of the tree, eppy 0.5.69): 2453 passed and 1 skipped, without a failure, in 1 h 16 min 31 s (the second
  run: the first one had one failure, the test of `tests/core/test_energyplus_versions.py` whose specification
  changed, which was then updated). The docs build: exit 0 in 1 min 59 s, with the 59 lines of warnings that it had
  before this task. The measurements are in [[../DEVLOG.md]].
- **Next step**: the fallback of the EMS for the setpoints of `apply_set_setpoints` ([[../TODO.md]], the entry of the
  extensions).

## 2026-12-10 — `run_ep`, the GUI and check 4 with the hooks that the models keep (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the fifth of the extensions that the author asked for ([[../TODO.md]], part (2) of the entry "A4
  and A6", which it closes): `run_ep` simulates each model of a folder with the hook that it keeps, the graphical
  user interface applies the setpoints of the hooks and runs their models, and check 4 of `verify_accim_simulation`
  checks the zones of a hook.
- **Affected files**: `accim/run/run.py`, `accim/sim/energyplus_api/runner.py` and `__init__.py`,
  `accim/sim/ems/hook_setpoints.py`, `accim/sim/comfort_hooks.py`, `accim/sim/preview.py`,
  `accim/utils/verification.py`, `accim/gui` (`app.py`, `forms.py`, `tasks.py`), `accim/utils/session.py` (a tab
  number), `tests/core/test_run_ep_kept_hooks.py` and `tests/core/test_verify_hook_setpoints.py` (new),
  `tests/core/test_gui.py`, `tests/core/test_preview.py`, `tests/core/test_verification.py`,
  `tests/core/test_comfort_hooks.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, [[../TODO.md]],
  [[../DEVLOG.md]], [[decisions.md]], `CAMBIOS_CODIGO_v1.2.0.md` (section 89).
- **Finding or decision**: (1) `run_ep(backend='api')` with no hook of the setpoints given makes the hook of each
  model in the process of its simulation (the new argument `kept_hook` of the runner of the API); a hook given in
  `hooks` is still that of all the models. (2) To calculate the setpoints of a hook again, check 4 needs the values
  that its sensors read. The outputs give all of them but the relative humidity, whose sensor reads that of the last
  system timestep (the entry of [[../TODO.md]] of 2026-11-19): with the output of the zone, the setpoints of the ATHB
  differed by up to 0.156 K. So the hooks now report the humidity that they read (`HookRH_<zone>`, one more output of
  the models prepared for a hook), and check 4 runs the hook itself with the values of the outputs: no mismatch at
  0.001 K with the four hooks. (3) The variable is 0 without the hook, which tells the models prepared for a hook and
  simulated without it (`Check4_hook`). (4) The graphical user interface has a third tab, "3. Setpoints of a hook",
  and the tabs after it another number; the session files open as before. (5) Tests whose specification changed: the
  list of the tabs and two messages of a session of the graphical user interface, the line of check 4 of the zones of
  a hook with hourly outputs only, and four tests of the hooks, for the humidity that they report ([[../DEVLOG.md]]
  lists them); none skipped or weakened. The choices are provisional
  ([[decisions.md#2026-12-10 — `run_ep`, the GUI and check 4 with the hooks that the models keep: the choices of the implementation|the decision]]).
- **Validation**: the new and changed tests pass (`tests/core/test_run_ep_kept_hooks.py`, 6;
  `tests/core/test_verify_hook_setpoints.py`, 12; 19 new cases of `tests/core/test_gui.py` and 4 of
  `tests/core/test_preview.py`). The whole suite (`tests/core` and `tests/parametric_and_optimisation`, on a copy of
  the tree, eppy 0.5.69): 2416 passed and 1 skipped, without a failure, in 1 h 12 min 30 s. The docs build: exit 0 in
  2 min 0 s, with the 59 lines of warnings that it had before this task (the same ones, compared without the folder of
  each copy and without the numbers of the lines). The measurements are in [[../DEVLOG.md]].
- **Next step**: the schedules of the People objects as parameters of the parametric module ([[../TODO.md]], the
  entry of the extensions).

## 2026-12-10 — The models keep the arguments of the hooks of the ATHB and of the PMV, with their parameters types (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the fourth of the extensions that the author asked for ([[../TODO.md]], part (1) of the entry "A4
  and A6"): the models of `apply_athb_setpoints` and `apply_pmv_hook_setpoints` keep the arguments of their hooks,
  as those of the SET do since 2026-12-09, and the parametric module has their parameters types.
- **Affected files**: `accim/sim/comfort_hooks.py`, `accim/sim/ems/hook_arguments.py` and
  `accim/sim/energyplus_api/model_hooks.py` (docstrings), `accim/parametric_and_optimisation` (`main.py`,
  `set_setpoints.py`, `params_dicts.py`, `parameters.py`, `patches.py`, `funcs_for_besos/param_accis.py` and the new
  `funcs_for_besos/param_hooks.py`), `tests/core/test_hook_arguments.py`,
  `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py` (new),
  `tests/parametric_and_optimisation/test_set_setpoints_parameters.py` and `test_epmv_parameters.py` (assertions),
  `tests/parametric_and_optimisation/test_legacy_names.py` (its list of the parameters without a name of accim 0.x),
  `docs/source/parametric_and_optimisation.rst`, `docs/source/4_detailed use.md`, the API page of
  `funcs_for_besos`, `CHANGELOG.md`, [[../TODO.md]], [[../DEVLOG.md]], [[decisions.md]],
  `CAMBIOS_CODIGO_v1.2.0.md` (section 88).
- **Finding or decision**: (1) the two hooks got what the hooks of the SET have: a kind (3 and 4), `kept_arguments`,
  `from_model` and a function that changes the kept arguments (`modify_athb_setpoints`, `modify_pmv_hook_setpoints`);
  `hook_from_model`, `hook_from_file` and `run_kept_hook_simulation` then serve the four hooks. (2) The parameters
  types are `'athb setpoints'` and `'pmv hook setpoints'`, with the code of those of the SET (`is_hook_setpoints`).
  The parameters of the PMV of the hook have the prefix `pmv_hook_`, since `pmv_cooling_setpoint` and
  `pmv_heating_setpoint` are parameters of `'apmv setpoints'` and the modifiers are found by the name of the
  parameter. (3) `'adaptive'` cannot be an option of `athb_clo` in a study, because `set_parameters` makes numbers of
  all the values: the documentation says how to compare it. (4) Tests whose specification changed: one test replaced,
  four assertions updated and the ten new parameters added to the list of those without a name of accim 0.x
  ([[../DEVLOG.md]] lists them); none skipped or weakened. (5) With 0.5 clo, the heating setpoint of the PMV of −0.5
  is about 24 °C, and the sample model has heating on 15 July in Seville, as with the high heating setpoints of the
  SET of the entry below. The choices are provisional
  ([[decisions.md#2026-12-10 — The arguments of the hooks of the ATHB and of the PMV in the model, and their parameters types: the choices of the implementation|the decision]]).
- **Validation**: the new and changed tests pass (`tests/core/test_hook_arguments.py`, 24 cases;
  `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py`, 12). The whole suite (`tests/core` and
  `tests/parametric_and_optimisation`, on a copy of the tree, eppy 0.5.69): a first run gave 1 failed (the list of
  `test_legacy_names.py`, which had not the ten new parameters), 2374 passed and 1 skipped; with the list updated, the
  second run, on a fresh copy: 2375 passed and 1 skipped, without a failure, in 1 h 12 min 56 s. The docs build ends
  with exit 0 and the same 59 lines of warnings. The measurements are in [[../DEVLOG.md]].
- **Next step**: `run_ep`, the GUI and check 4 of `verify_accim_simulation` with the kept arguments
  ([[../TODO.md]], the entry "A4 and A6").

## 2026-12-09 — The sensitivity analysis with the setpoints of the SET (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the third of the extensions that the author asked for ([[../TODO.md]]): the sensitivity analysis of
  the parametric module (Sobol and Morris, with SALib) with the parameters types `'set setpoints'` and `'sun2026
  setpoints'`, with tests and documentation.
- **Affected files**: `accim/parametric_and_optimisation/set_setpoints.py` (`check_parameters`),
  `tests/parametric_and_optimisation/test_set_setpoints_sensitivity.py` (new, 8 tests),
  `docs/source/parametric_and_optimisation.rst` (*The setpoints of the SET* and *Sensitivity analysis*),
  `CHANGELOG.md`, [[../TODO.md]], [[../DEVLOG.md]], [[decisions.md]], `CAMBIOS_CODIGO_v1.2.0.md` (section 87).
- **Finding or decision**: (1) the samplings and the analysis needed no change: with `set_midpoint` and `set_band`
  every row of a plan of Sobol or Morris can be simulated, and the indices of outputs that are a known function of
  the parameters are the exact ones. (2) `tsv_limit` takes three values only, and a range of it passed
  `set_parameters` and stopped the study in a simulation: it is now refused when the parameters are set. (3) Found
  and left as they are, for the author ([[../TODO.md]], P3): the analysis does not check that its method is that of
  the sampling of the plan (SALib analyses some plans of Morris as those of Sobol, and the other way round, without
  an error), and the plans of Morris are others in each run, without a seed. (4) The tests with EnergyPlus keep
  those plans: the 16 points of the grid of each one were simulated once, and what they check held for every plan
  that SALib can draw on them. (5) With a narrow or high band of the SET, the sample model needs heating in July
  (its windows open above 24 °C): the documentation says to read both energies together. The choices are
  provisional
  ([[decisions.md#2026-12-09 — The sensitivity analysis with the setpoints of the SET: a range of `tsv_limit` is refused, and the plans stay as they are|the decision]]).
- **Validation**: the 8 new tests pass (2 min 10 s); the whole suite on a copy of the tree, 2353 passed and 1
  skipped (EnergyPlus 26.1), without a failure, in 1 h 7 min 19 s; the docs build without an error, with the 59
  lines of warnings of `ec56925`; and the grids of the two tests with EnergyPlus, simulated whole once
  ([[../DEVLOG.md]]).
- **Next step**: the arguments of the hooks of the ATHB and of the PMV in the model, with their parameters types
  ([[../TODO.md]], the entry "A4 and A6").

## 2026-12-09 — The table of the units of the fields with eppy 0.6: the argument `idf_writer` (branch `claude/parametric-set-setpoints`, #12, on the server)

- **Objective**: the second of the extensions that the author asked for ([[../TODO.md]]): accim writes its models
  with eppy 0.6 in a fraction of the time, with the table of the units of the fields by default and an argument to go
  back to eppy as it is, and the times of the documentation measured again. The work goes on in Claude Code on the
  server of the author, where the whole suite runs.
- **Affected files**: `accim/sim/accis.py` (`units_from_table`, `IDF_WRITERS`, `check_idf_writer`,
  `active_idf_writer`, `AddAccis`), `accim/run/run.py`, `accim/sim/energyplus_api` (`runner.py`, `model_hooks.py`),
  `accim/parametric_and_optimisation` (`main.py`, `patches.py`, `analysis.py`, `set_setpoints.py`),
  `accim/utils/outputs.py`, `accim/utils/editing.py`, `accim/sim/schedule_files.py`, `accim/sim/chile_funcs.py`,
  `accim/gui/tasks.py`, two scripts of `tools`, two new files of tests, section 4.9 (and 4.2 and 4.6) of the detailed
  use, `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`, [[../TODO.md]], [[../DEVLOG.md]],
  [[decisions.md]], `CAMBIOS_CODIGO_v1.2.0.md` (section 86).
- **Finding or decision**: (1) with the table, eppy 0.6.7 writes the same files, byte by byte, and the sample model
  with the ACCIS and the setpoints of the SET in 0.4 s instead of 34 s (0.1 s with eppy 0.5.69), so its simulations
  take what they take with eppy 0.5.69; with eppy 0.6.7 as it is, each model written adds those 34 s (a row of a
  parametric simulation of two days with the hook of the SET, 90 s instead of 14 s). (2) The times of the
  documentation of the first commits of this branch were those of the Linux container with eppy 0.6.7 alone: on the
  server, the simulation with the hook of the table of the SET takes some 8.5 s more than EnergyPlus alone whatever
  its length, and that of comfort standard 24 some 47 s. (3) The choices that the decision of the author did not
  make are provisional
  ([[decisions.md#2026-12-09 — The table of the units of the fields with eppy 0.6: the choices of its implementation|the decision]]):
  the innermost context decides, the code that writes inside besos takes the `idf_writer` of the open context, the
  processes get it as an argument only when it is not the default, and the tests take the other version of eppy from
  the folder of `ACCIM_OTHER_EPPY`. (4) The whole suite had never run on Windows for this branch: at `ec56925` it
  gives 2316 passed and 4 skipped, without the 14 failures of the container.
- **Validation**: the whole suite on a copy of the tree with the eppy 0.5.69 of the environment, 2345 passed and 1
  skipped (EnergyPlus 26.1), without a failure, in 1 h 6 min 7 s; the same again with a probe of the writes of the
  models, in which the 993 writes of the code of accim (of 1301, in 103 processes) were all inside a context of
  `units_from_table`; with eppy 0.6.7 as the eppy of the processes, the first 936 tests (935 passed, 1 skipped)
  before the 2-hour limit of the session cut the run, and the other 1410 running again; the docs build without an
  error, with the 59 lines of warnings of `ec56925`; and the files and the times of the finding (1), measured with
  both versions of eppy ([[../DEVLOG.md]]).
- **Next step**: the sensitivity analysis with the parameters types of the setpoints of the SET ([[../TODO.md]]).

## 2026-12-09 — The setpoints of the SET by their midpoint and the width of their band (branch `claude/parametric-set-setpoints`, #12)

- **Objective**: the first of the extensions that the author asked for ([[../TODO.md]]): setpoints of the SET that
  cannot cross each other in the samplings and the optimisations of the parametric module.
- **Affected files**: `accim/sim/comfort_hooks.py` (`modify_set_setpoints`), `accim/parametric_and_optimisation`
  (`funcs_for_besos/param_set.py`, `params_dicts.py`, `parameters.py`, `set_setpoints.py`), three files of tests,
  `docs/source/parametric_and_optimisation.rst`, section 4.9.2 of the detailed use, `CHANGELOG.md`, [[../TODO.md]],
  [[../DEVLOG.md]], [[decisions.md]], `CAMBIOS_CODIGO_v1.2.0.md` (section 85).
- **Finding or decision**: the same two setpoints with other coordinates, `set_midpoint` and `set_band` (the heating
  setpoint is the midpoint minus half the band, and the cooling one the midpoint plus it), so any pair of values with
  a band greater than 0 is valid and each parameter has a meaning of its own (where the band is, and how wide). The
  modifiers of besos change one parameter at a time, so the model keeps both numbers beside its setpoints and the
  result does not depend on their order; a study takes the setpoints or their midpoint and band, not both
  ([[decisions.md#2026-12-09 — The setpoints of the SET by their midpoint and the width of their band: the model keeps both numbers|the decision]],
  provisional).
- **Validation**: the whole suite with eppy 0.5.69, on a copy of the working tree: 2243 passed, 63 skipped and 14
  failed (2241, 63 and 14 at `509e02e`: the two new tests, and the same failures of the container); the new tests and
  those of the lists of the parameters with eppy 0.6.7, 22 passed; the docs build, with the warnings of `4d39bb7`
  ([[../DEVLOG.md]]). No new simulation: the tests compare the setpoints with those of a model prepared with them.
- **Next step**: the table of the units of the fields while eppy 0.6 writes ([[../TODO.md]]).

## 2026-12-09 — The setpoints of the SET in the parametric module: the whole suite, the version of eppy, and the answers of the author (branch `claude/parametric-set-setpoints`, #12)

- **Objective**: close the entry below, committed (`509e02e`) with 49 files of `tests/core` still running; find why
  the models take so long to write; and record what the author answered to the list of extensions of #12.
- **Affected files**: [[../DEVLOG.md]], [[../TODO.md]], `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 84),
  [[decisions.md]], [[questions.md]] (notes only, no code).
- **Finding or decision**: (1) the some 20 s that each model takes to write are of eppy 0.6.1 to 0.6.7, whose
  `EpBunch.__repr__` writes the units of each field in its comment; with eppy 0.5.69, the version of the environment
  of the author, `saveas` of the same model takes 0.07 s instead of 18 to 25 s, so the fixed time of a simulation with
  the hook of the table of the SET is some 4 s, not 20 s, and the times of the documentation of the entry below are
  those of eppy 0.6.7, the version that pip installs today (to be corrected with the times measured again). (2) The
  author asked for all the extensions of the list, each with its commit ([[../TODO.md]]). (3) He wants the code of
  accim based on eppy and besos, to be able to read it, and chose a table of the units of the fields used by default
  while eppy 0.6 writes, with an argument to go back to eppy as it is
  ([[decisions.md#2026-12-09 — accim writes the models with eppy, and with a table of the units of the fields by default with eppy 0.6|the decision]]).
  (4) His request for the hooks of the ATHB and of the PMV, `run_ep`, the GUI and check 4 with the design of the kept
  arguments was taken as his acceptance of it ([[decisions.md]], [[questions.md]]).
- **Validation**: the whole suite at `509e02e` with eppy 0.5.69, in a worktree of the commit: 2241 passed, 63 skipped
  and 14 failed (12 min 5 s; the 14 are the 8 of `test_energyplus_versions.py` and the 6 of
  `test_plotting_parametric_new_methods.py`, which fail the same at `4d39bb7`, where the suite gives 2211 passed, 63
  skipped and 14 failed: the 30 new tests apart, the same); with eppy 0.6.7, the other 48 files of `tests/core`, 860
  passed and 17 skipped, and the 27 outputs of the golden master that the container can make, identical to the golden
  files (compared by hand: its process of pytest was stopped by mistake) ([[../DEVLOG.md]]).
- **Next step**: the extensions, one commit each: first the setpoints of the SET by their midpoint and the width of
  their band, and the table of the units.

## 2026-12-09 — The setpoints of the SET in the parametric module (branch `claude/parametric-set-setpoints`, #12)

- **Objective**: the setpoints of the SET (`apply_set_setpoints`) and of comfort standard 24
  (`apply_sun2026_setpoints`) as parameters of the parametric simulations and the optimisations of
  `accim.parametric_and_optimisation`, with the patterns of the module (its parameters types, the modifiers of besos
  and its patches).
- **Affected files**: `accim/sim/ems/hook_arguments.py` and `accim/sim/energyplus_api/model_hooks.py` (new),
  `accim/sim/comfort_hooks.py`, `accim/parametric_and_optimisation` (`set_setpoints.py` and
  `funcs_for_besos/param_set.py`, new; `main.py`, `parameters.py`, `params_dicts.py`, `patches.py` and
  `funcs_for_besos/param_accis.py`), two new files of tests and two updated,
  `docs/source/parametric_and_optimisation.rst`, sections 4.9.1 and 4.9.2 of the detailed use, the API reference,
  `CHANGELOG.md`, [[../TODO.md]], [[../DEVLOG.md]], [[decisions.md]], [[questions.md]], `CAMBIOS_CODIGO_v1.2.0.md`
  (section 84).
- **Finding or decision**: besos simulates files, and the setpoints of the SET are those of a Python object; so the
  models now keep the arguments of their hook (the EMS program `HookArguments`, which nothing runs), the modifiers of
  the parameters change them (`modify_set_setpoints`), and a patch of besos simulates each model with the hook made
  from it, in a new process (`run_kept_hook_simulation`). The design is provisional, pending the author
  ([[decisions.md]], [[questions.md]]). Two findings on the way: (1) the backend of the API is not 15 times slower
  than EnergyPlus, as the first runs of this work, of two days, seemed to show: it has a fixed time of some 20 s for
  each simulation, and a year takes 2.5 times as long with the table of the SET and 15 times with the bisection of
  comfort standard 24; (2) most of that fixed time is eppy 0.6.7 writing the model, some 0.4 s for each
  `Schedule:Compact` object, which every model that accim writes pays, also those that besos writes for the other
  parameters types (a new entry of [[../TODO.md]], with a way that writes the same file in 2.2 s instead of 25.4 s;
  not changed here).
- **Validation**: the new tests (13 and 17) and the folder of the parametric module (526 passed; its 6 failures are
  those of `4d39bb7` in this container, of matplotlib); of `tests/core`, the ten files of the hooks (212 passed), those
  of the backend of the API and of the text of the numbers (38 passed) and the 24 that import the parametric package or
  the GUI (532 passed, 53 skipped and 8 failed: those of `test_energyplus_versions.py`, which expect the folders of
  EnergyPlus of Windows and fail the same at `4d39bb7`), and the other 49 files ended after the commit (the entry
  above); the ESO files of the simulations with the hook made from the model, with the hook that prepared it, without
  the program, and with the arguments changed in the model and the model prepared with them, identical digit by digit;
  two parametric simulations and two optimisations with EnergyPlus 25.1; the docs build, with the warnings of `4d39bb7`
  ([[../DEVLOG.md]]). The tests that need Windows, EnergyPlus 25.2, 26.1 or 26.2, the Future Weather Generator or
  pyfwg did not run here: the whole suite is left for the machine of the author.
- **Next step**: the answer of the author on the design; then the hooks of the ATHB and of the PMV, check 4 of
  `verify_accim_simulation`, `run_ep` and the GUI (the entry "A4 and A6" of [[../TODO.md]]), and the time that eppy
  takes to write the models.

## 2026-11-24 — What the session of Claude Science of 2026-11-24 left for the repository (branch `v1.2.0`, on the server)

- **Objective**: the author asked for what the sandbox of Claude Science could not do with its uncommitted changes (the
  hooks in mixed mode, the hook of the PMV, five cases of the study): the tests that simulate, a test with EnergyPlus
  of the hooks in mixed mode, the indicators of the models whose zones have not the pattern block:zone, and the docs
  build; without reopening the decisions of that day ([[decisions.md]]), and without a commit until the author asked
  for it.
- **Affected files**: `tests/core/test_comfort_hooks.py`, `accim/data/postprocessing/indoor_adaptation.py`,
  `tools/indoor_adaptation_study.py`, `tests/core/test_people_set_inputs.py`,
  `tests/core/test_indoor_adaptation_study.py`, sections 4.1.2 and 4.7.6 of the detailed use, [[../TODO.md]],
  [[../DEVLOG.md]], `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`.
- **Finding or decision**: no test fails because of the changes of 2026-11-24. With EnergyPlus, the windows of mixed
  mode follow the setpoints of the hooks, timestep by timestep (six simulations of the sample model); while a zone
  ventilates its thermostat keeps its setpoints, and with the PMV setpoints all the heating of two days of July is in
  the timesteps with the windows open or right after one (for the decision of the author on the limits of the
  ventilation). `table_indicators` finds the zones that `Table` names with a block of `block_zone_hierarchy`; and the
  study script makes the models simulate the run period, since the small office of the DOE simulated its design days
  only.
- **Validation**: the five files of the hooks and the study, 99 passed; the whole suite at `5032816`, with the files
  of 2026-11-24 and with those of this entry ([[../DEVLOG.md]]); `indicators.csv` of two days of the sample model,
  identical before and after; the docs build, with the warnings of `5032816`.
- **Next step**: the decisions of the author on what the pilot showed, and the simulations of the study.

## 2026-11-22 — What the session of Claude Science of 2026-11-19 left for the repository (branch `v1.2.0`)

- **Objective**: the author asked what was left; the session of Claude Science on the article with Ruiji Sun had left
  uncommitted changes (the study script, a decision record) and four tasks for the repository.
- **Affected files**: `tools/indoor_adaptation_study.py`, [[../TODO.md]], [[decisions.md]], [[../DEVLOG.md]], section
  4.7.6 of the detailed use, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, a new test.
- **Finding or decision**: the case `iii_model` of the causal SET model with the inputs of the model; `--cases study`
  as the default and `--cases all` for all the cases (decided here); the entries of the study in `TODO.md` narrowed.
- **Validation**: the four cases of the study in two days of July of the sample model; the new test; the docs build.
- **Next step**: the simulations of the study, after the answers of Ruiji Sun and the weather files of the climates.

## 2026-11-19 — The decisions delegated by the author (branch `v1.2.0`, on the server)

- **Objective**: the author delegated the decisions on the four open questions of 2026-11-18 ("Toma las decisiones
  que consideres mejores y continua trabajando") and asked to keep working.
- **Affected files**: [[decisions.md]], [[questions.md]], [[../TODO.md]], [[../DEVLOG.md]], section 4.6 of the
  detailed use.
- **Finding or decision**: option (a) of each question, the recommendations of Claude Code; the provisional decisions
  of 2026-11-18 accepted. The windows of full air-conditioning on the design days is the next work, with the resume
  of `run_optimisation`. Done since: the resume of `run_optimisation` checks the problem (6298c5b), and, by the same
  delegation, the standard outputs of mixed mode keep those of the site for check 2 (`output_type='detailed'` adds
  those of the zones). Then full air-conditioning closes the windows on the design days (`accim.sim.ems.design_days`,
  the choices of the implementation in [[decisions.md]]): the VRF systems of the sample model went from 303 and 357
  kW of design heating load to 1.5 and 1.7 kW, so every measurement made with it in full air-conditioning was taken
  again by two workflows (16 tests, and 51 statements of the docs found by an inventory of 84 candidates, each with a
  skeptic); one test check that the skeptic found dropped was pinned again. No defect of accim was found: the
  failures of the hooks came from the relative humidity of the last system timestep that their sensors read (a P3
  entry of [[../TODO.md]]), and a warm-up that does not converge, from the windows of the sample model chattering
  against its right-sized systems.
- **Validation**: the docs build; `tests/parametric_and_optimisation` (533 passed) for the resume; for the windows,
  the sizing with both backends, the names of the instances against the EDD of EnergyPlus 25.1 and 9.6, the golden
  master checked line by line, and the full suite.
- **Next step**: the adversarial review of the windows of the design days, the full suite, and the commit.

## 2026-11-18 — The review of the work of the autonomous session (branch `v1.2.0`, on the server)

- **Objective**: an adversarial review, with the ultracode mode on, of C2 (before its commit), of the fallback of the
  EMS of comfort standard 24 (already pushed, 02a4b41) and of the notes of IND IMAC: a workflow of four reviewers, one
  dimension each, and a skeptic that tried to refute each finding (17 agents).
- **Affected files**: C2 (`objectives.py`, `main.py`, `results_size.py`, `long_term_discomfort.py`, its tests), the
  fallback (`comfort_hooks.py`, `set_feedback.py`, `hook_setpoints.py`, `run.py`, `runner.py`, its tests), the docs and
  the notes.
- **Finding or decision**: 12 findings confirmed, 1 refuted: in C2, 29 February of a leap year, an add_output not set
  up, the parametric worker, one reader for several models and rows without a period; in the fallback, the timesteps
  without the setpoints of the hook, stale docstrings and a measurement with another model; in IND IMAC, a stale
  paragraph and entry, the contradiction of the paper and the scope. All fixed before the commits of C2 and of the
  notes, and in a commit of the fallback; a finding of the review that predates C2 (the resume of `run_optimisation`)
  is a P2 entry of [[../TODO.md]].
- **Validation**: the full suite (2237 passed, 4 skipped) and the docs (33 warnings), [[../DEVLOG.md]].
- **Next step**: the answers of the author to the questions of 2026-11-18 ([[questions.md]]).

## 2026-11-18 — Check 2, the VRF heating of the sample model and IND IMAC: what needed no code (branch `v1.2.0`, on the server)

- **Objective**: the last tasks of the autonomous session: check 2 with the HVAC system on in a part of the previous
  timestep, the heating of the VRF systems of the sample model with warm zones, and the static setpoints of IND IMAC.
- **Affected files**: section 4.2 of the detailed use, a comment of `accim/sim/ems/setpoint_lines.py`,
  [[../TODO.md]], [[../DEVLOG.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: (1) a year of the sample model in mixed mode has no false mismatch of check 2, and no window
  opens after a timestep with the coils on: the entry waits for the author, since its way would loosen check 2. (2) In
  `vrf_ac` the windows of the sample model are open in the sizing of its winter design day (its own venting schedule,
  0 °C on those days): VRF units about 100 times too large, whose fans heat the zones; a P1 entry and a question for
  the author. (3) The line 0.078·T + 23.25 and ±1.5 K (90 %) of IND IMAC are those of the National Building Code of
  India 2016 (in the library since 2026-11-09), from Dhaka & Mathur (2017), whose text gives the ±2.72 K of 80 % of
  accim (its Table 7, ±1.36 K); the ±2.11 K of 85 % is their mean.
- **Validation**: in the entries of [[../DEVLOG.md]].
- **Next step**: the answers of the author to the four questions of 2026-11-18 ([[questions.md]]).

## 2026-11-18 — C2: the worst week, month or year of Table E.1 as a constraint (branch `v1.2.0`, on the server)

- **Objective**: the P2 entry C2 of [[../TODO.md]], in the autonomous session of the afternoon: the weekly and
  monthly deviations of CEN/TR 16798-2, Table E.1, as constraints of the optimisation.
- **Affected files**: `accim/parametric_and_optimisation/objectives.py` (`WorstPeriodDeviation`),
  `accim/data/postprocessing/long_term_discomfort.py` (`period_deviations`, `calendar_weeks`), their tests, the page of
  the parametric module (step 5), section 4.7.4 of the detailed use, [[../CHANGELOG.md]], [[../TODO.md]],
  [[decisions.md]].
- **Finding or decision**: besos gives each constraint all the results of the evaluation, so a reader can take the
  hours outside and the occupied hours of each period of the evaluation itself; the calendar weeks come from the day
  type of EnergyPlus (*Site Day Type Index*: 1 Sunday to 7 Saturday, 9 and 10 on the design days), and the rows of the
  sizing periods come first in the outputs (provisional decision of [[decisions.md]]).
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: check 2 with the HVAC system on in a part of the previous timestep ([[../TODO.md]]).

## 2026-11-18 — Comfort standard 24 with the EMS backend: the fallback of the EMS (branch `v1.2.0`, on the server)

- **Objective**: the P2 entry of [[../TODO.md]] of task F1 (way (a) of v03 A6), in the autonomous session of the
  afternoon ("continua con todas las tareas que puedas; trabaja de forma autónoma"): a model of comfort standard 24
  that runs with the EMS backend, without the hook.
- **Affected files**: `accim/sim/ems/set_feedback.py` (new), `accim/sim/comfort_hooks.py`
  (`apply_sun2026_setpoints`), `accim/run/run.py`, `accim/sim/energyplus_api/runner.py`, `accim/sim/standards.py`,
  `tests/core/test_sun2026_set.py`, section 4.9.3 of the detailed use, [[../CHANGELOG.md]], [[../TODO.md]],
  [[decisions.md]], [[questions.md]] and the notes.
- **Finding or decision**: the loop of the proposal (a gain on the setpoint of the previous timestep) does not converge
  where the SET grows by more than 2.5 K per K of operative temperature (up to 4.0 with pythermalcomfort) and drifts
  while the zone floats; the fallback moves each setpoint half the way to an estimate from the SET of EnergyPlus and the
  operative temperature, with a slope of 1 K/K (provisional decision of [[decisions.md]]). Measured with EnergyPlus
  25.1, the setpoints follow those of the hook (in July, +0.01 to +0.02 K the cooling ones and +0.4 K the heating
  ones), and the setpoint far from the zone is an extrapolation (+2.2 K the heating ones in January). `AddAccis` with
  comfort standard 24 is the open question of [[questions.md]].
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: C2 of [[../TODO.md]], the weekly and monthly deviations of Table E.1 as constraints.

## 2026-11-18 — accim keeps all the digits of the numbers of the models that it writes (branch `v1.2.0`, on the server)

- **Objective**: the answer of the author to the question of the same day ([[questions.md]]): `AddAccis` and the
  parametric module keep all the digits of the numbers that eppy wrote with 7 significant digits.
- **Affected files**: `accim/sim/accis.py`, `accim/parametric_and_optimisation/main.py` and `patches.py`,
  `accim/gui/tasks.py`, `accim/utils/editing.py`, `accim/sim/chile_funcs.py`, `accim/sim/schedule_files.py`, the tests,
  18 files of the golden master, section 4.9 of the detailed use, [[../CHANGELOG.md]], [[../TODO.md]],
  [[decisions.md]], [[questions.md]] and the notes.
- **Finding or decision**: two contexts, `numbers_with_all_digits()` (eppy writes all the digits) and
  `numbers_as_text(only_wide=True)` (only the numbers that eppy would cut keep their text), in `AddAccis`, the parametric
  module and the other files of models that accim writes. The input models had such numbers too (the sample model and
  the office models of OpenStudio), which now keep their digits; the golden master changes in 18 files, only in those
  numbers. The output IDFs of `AddAccis` give the results of the models of `add_accis_to_idf`, digit by digit.
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the next entry of [[../TODO.md]] that does not need the author.

## 2026-11-18 — The difference between the backends: eppy's copies of the models (branch `v1.2.0`, on the server)

- **Objective**: the P2 entry of [[../TODO.md]] of 2026-11-12: the EMS and API backends differed in their last digits
  with the models of `add_accis_to_idf`.
- **Affected files**: `accim/sim/accis.py` (`numbers_as_text`), `accim/run/run.py`,
  `accim/sim/energyplus_api/runner.py`, `tests/core/test_numbers_as_text.py`, the tests of both backends of
  `test_jpn_aqilah2025.py`, `test_pmv_index.py`, `test_apmv_coefficients.py`, `test_epmv.py` and
  `test_ppd_weighted_hours.py`, section 4.9 (and 4.6) of the detailed use, [[../CHANGELOG.md]], [[../TODO.md]],
  [[decisions.md]], [[questions.md]] and the notes.
- **Finding or decision**: not a difference between the backends. Both simulate a copy that eppy writes, and eppy
  writes the numbers wider than 18 characters with 7 significant digits (four coefficients of the curves of the indoor
  units of the VRF systems); the tests compared EnergyPlus with the IDF itself and the API. Found by comparing all the
  outputs with all their digits (SQLite), the trace of the EMS against the calls of the controller, and an eppy copy
  simulated with the EMS, which gave the results of the API. The runners now read the models in `numbers_as_text()`,
  so the copies keep the text of the numbers; the results are identical. The same cause explained the "rounding
  errors" of the thermal comfort thermostats of the setpoints based on the PMV. Whether `AddAccis` keeps all the digits
  in its output IDFs is a question for the author ([[questions.md]]).
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the answer of the author; the next entry of [[../TODO.md]] that does not need the author.

## 2026-11-18 — The paths of the `Schedule:File` objects relative to the folder of the model (branch `v1.2.0`, on the server)

- **Objective**: the P2 entry of [[../TODO.md]] of decision 7 of the review of accim 1.2.0, with the design that the
  author accepted ("Sí, sigue"): a function that gives the `Schedule:File` objects relative paths, off by default,
  and the runners of accim give the copies of the models the absolute paths.
- **Affected files**: `accim/sim/schedule_files.py`, `accim/run/run.py`, `accim/sim/energyplus_api/runner.py`,
  `accim/parametric_and_optimisation/main.py`, `accim/utils/outputs.py`, `tests/core/test_schedule_files.py`,
  `tests/parametric_and_optimisation/test_schedule_file_paths.py`, sections 4.2.2, 4.6.2 (new) and 4.8 of the
  detailed use, [[../CHANGELOG.md]], [[../TODO.md]], [[decisions.md]] and the notes.
- **Finding or decision**: measured with EnergyPlus 25.1 before the changes: EnergyPlus looks for the file of a
  relative path in the current folder and then in the folder of the IDF file, but `run_ep` (both backends) and the
  parametric module simulate copies of the models in temporary folders, where it did not find the files, even with
  them in the working folder (the severe error `File Name: "..." not found`). The decision is in [[decisions.md]]
  (2026-11-18).
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the next entry of [[../TODO.md]] that does not need the author.

## 2026-11-18 — `Schedule:File` with EnergyPlus 9.4 and 9.6 and daylight saving time (branch `v1.2.0`, on the server)

- **Objective**: the entry of findings A22 and A26 of [[../TODO.md]]: EnergyPlus 9.4 and 9.6 shift the values of the
  `Schedule:File` objects of accim by one hour with daylight saving time.
- **Affected files**: `accim/sim/schedule_files.py`, `accim/sim/ems/outdoor_metric.py`, `accim/sim/apmv.py`,
  `tests/core/test_schedule_files.py`, sections 4.2.2 and 4.8 of the detailed use, [[../CHANGELOG.md]],
  [[../TODO.md]] and the notes.
- **Finding or decision**: measured with EnergyPlus 9.6 (installed on the server): in July, each hour of the
  `Schedule:File` takes the value of the next hour of the CSV file; not in January, nor with EnergyPlus 25.1. accim
  warns (`write_schedule_file`, with `daylight_saving_period`), instead of shifting the CSV file, whose period would
  depend on the dates of each model and year.
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the next entry of [[../TODO.md]] that does not need the author.

## 2026-11-18 — A4: the People objects in the hook of the ATHB (branch `v1.2.0`, on the server)

- **Objective**: the entry of A4 of [[../TODO.md]] (finding A4-2 of v04): the metabolic rate and the air speed of the
  People objects in the hook of the ATHB, as in the hooks of the SET.
- **Affected files**: `accim/sim/comfort_hooks.py`, `tests/core/test_comfort_hooks.py`, section 4.9.1 of the detailed
  use, [[../CHANGELOG.md]], [[../TODO.md]] and the notes.
- **Finding or decision**: `met=None` and `air_speed=None` read the activity level and air velocity schedules of the
  People object of each zone in each timestep (`ATHB_Act_<zone>`, `ATHB_Vel_<zone>`); the relative air speed is the
  `v_relative` of pythermalcomfort, which 4.8.1 moved to `pythermalcomfort.environment` (that of
  `pythermalcomfort.utilities` warns that it is deprecated).
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the next entry of [[../TODO.md]] that does not need the author.

## 2026-11-18 — B2: check 4 with the conditions 'hvac_off' and 'hvac_on' (branch `v1.2.0`, on the server)

- **Objective**: the entry of B2 of [[../TODO.md]]: check 4 of `verify_accim_simulation` did not check the zones
  whose regimes have the conditions of the HVAC system.
- **Affected files**: `accim/sim/preview.py`, `accim/utils/verification.py`, `tests/core/test_custom_regimes.py`,
  sections 4.2.4, 4.3.1 and 4.6.1 of the detailed use, [[../CHANGELOG.md]], [[../TODO.md]] and the notes.
- **Finding or decision**: `compute_setpoints(hvac_off=...)` evaluates those conditions given the state of the HVAC
  system in each previous timestep, and check 4 takes it from the outputs of the coils (or of the load) where they are
  0, and elsewhere from the regime reported: the EMS sensors read the values of the last system timestep, which
  EnergyPlus makes shorter than the timestep of the zone when the HVAC system needs it (found with a coil of 119 W on
  average in a timestep that was 0 for the EMS). Check 2 takes those outputs as exact: a new entry of the TODO.
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the entry of check 2 of [[../TODO.md]].

## 2026-11-18 — E1: the running means of EnergyPlus with the weather files of 366 days (branch `v1.2.0`, on the server)

- **Objective**: the entry of E1 of [[../TODO.md]] left on 2026-11-17: what EnergyPlus does with a weather file of 366
  days, and the preview doing the same.
- **Affected files**: `accim/sim/preview.py`, `tests/core/test_preview.py`, section 4.3.1 of the detailed use,
  [[../CHANGELOG.md]], [[../TODO.md]] and the notes.
- **Finding or decision**: measured with EnergyPlus 25.1: with LeapYear Observed `Yes` in the header of the weather
  file, it does not simulate the adaptive comfort models of the People objects (a severe error before the
  simulation), so the preview raises a `ValueError`; with 366 days and `No`, it simulates a year of 365 days with the
  records of the dates of the simulated days, but reads the days before the run period by their position in the file
  (from March, one day earlier than their dates), and the preview does the same.
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the next entry of [[../TODO.md]] that does not need the author.

## 2026-11-18 — The range of the setpoints of comfort standard 24 (branch `v1.2.0`, on the server)

- **Objective**: the question of 2026-11-17 of [[questions.md]], which the author answered on 2026-11-18 with option
  (c), the recommendation.
- **Affected files**: `accim/sim/comfort_hooks.py`, `tests/core/test_comfort_hooks.py`,
  `tests/core/test_sun2026_set.py`, sections 4.9.2 and 4.9.3 of the detailed use, [[../CHANGELOG.md]],
  [[../TODO.md]] and the notes.
- **Finding or decision**: [[decisions.md]] (2026-11-18): `temperature_range` is the range of the setpoints of the
  thermostats with both values of `tr_mode`; with `'zone'`, the bisection looks for the air temperature from 2·low −
  MRT to 2·high − MRT, and the setpoints at a limit are the limits themselves. In the weeks of the tests, no setpoint
  is at a limit (before, all those of January and 62–64 % of those of July), and the heating setpoint of the zone
  without a minimum goes from 17.5 to 15.0 °C on average in January; the zones stay far above it, so their
  temperatures hardly change.
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the simulations of the validation study of F3 ([[../TODO.md]]), once the author has agreed its
  choices with Ruiji Sun.

## 2026-11-17 — E1: the running mean of ASHRAE 55 with a .stat file (branch `v1.2.0`, on the server)

- **Objective**: the first half of a P2 entry of [[../TODO.md]]: with a .stat file next to the weather file, EnergyPlus
  takes the monthly means of the .stat file as PMOT, which `accim.sim.preview` and check 4 did not reproduce.
- **Affected files**: `accim/sim/preview.py`, `accim/utils/verification.py`, `tests/core/test_preview.py`,
  `tests/core/test_verification.py`, section 4.3.1 and the description of check 4 of the detailed use,
  [[../CHANGELOG.md]] and the notes.
- **Finding or decision**: `ThermalComfort.cc` of EnergyPlus 25.1 reads the line 'Daily Avg' (8 lines after 'Monthly
  Statistics for Dry Bulb temperatures', tabs, columns 3 to 14) and gives each day the mean of its month; the .stat
  files of the Future Weather Generator have the same layout, so the future weather files of `morph_epws` had PMOT
  1.9 K away on average (7.7 K at most) in the previews. `stat_file='auto'` reads it as EnergyPlus. The leap years
  stay in the entry: they need a measurement with EnergyPlus first.
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the leap years (the entry of [[../TODO.md]]).

## 2026-11-17 — The tests of tests/core without besos (branch `v1.2.0`, on the server)

- **Objective**: the P2 entry of [[../TODO.md]]: the tests of `tests/core` that need besos are skipped without it,
  not failed (rule 1 of the instructions).
- **Affected files**: `tests/core/_optional.py` (`read_model`), 18 test files, `tests/core/golden_master/runner.py`,
  its README and the golden files of `s01` to `s09`.
- **Finding or decision**: `load_idf` cannot replace `get_building` of besos as it is: eppy reads all the models of a
  session with one IDD, the tests read models of EnergyPlus 25.1 and 25.2 in one session, and `load_idf` raises a
  ValueError for a model of another version (besos warned and read it with the IDD of the session). `read_model` does
  what besos did. And besos returns an IDF of geomeppy, which writes the numbers of the input models as they are:
  with eppy, nine golden files changed in how 7 to 18 numbers are written (the same values), and were written again.
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: none.

## 2026-11-17 — A6: the setpoints of the SET at the limits of their range (branch `v1.2.0`, on the server)

- **Objective**: the P2 entry of [[../TODO.md]]: the hooks of the SET did not tell when their setpoints were at the
  limits of the range of the bisection, as that of the ATHB does since task H4.
- **Affected files**: `accim/sim/comfort_hooks.py`, `accim/data/postprocessing/optional_output_columns.py`, three
  test files, sections 4.7.5 and 4.9.2 of the detailed use, [[../CHANGELOG.md]] and the notes.
- **Finding or decision**: the output is `SETsaturated_<zone>`, without '_' after SET, since Table averages the
  columns whose names contain `EMS:SET_` (the SET of the zone): with `SET_saturated` it would have averaged these
  hours.
- **Finding**: with `tr_mode='zone'`, the default of comfort standard 24, the range of 10 to 40 °C is that of the
  air temperature found, and in the weeks of the EnergyPlus tests of the sample model the air temperature of
  the heating setpoint was below 10 °C in all the timesteps of January and in 62–64 % of those of July: heating
  setpoints 2.4 and 1.0 K higher on average than with a range of −20 to 40 °C. An open question for the
  author in [[questions.md]] (2026-11-17); the default is unchanged.
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: none.

## 2026-11-17 — The tests of pythermalcomfort without numba (branch `v1.2.0`, on the server)

- **Objective**: the P2 entry of [[../TODO.md]]: the tests that need the models of pythermalcomfort failed instead
  of skipping where numba cannot be loaded (Windows Smart App Control on the server, 2026-11-11 and 2026-11-12).
- **Affected files**: `tests/core/_optional.py` (new) and seven test files.
- **Finding or decision**: a helper that imports `pythermalcomfort.models` or skips, for every version of pytest;
  the tests that made a hook of the SET by the table to check other things make it by bisection.
- **Validation**: in the entry of [[../DEVLOG.md]], with numba blocked in every process by a plugin.
- **Next step**: none.

## 2026-11-17 — The run period of `read_eso_using_readvarseso` (branch `v1.2.0`, on the server)

- **Objective**: the P2 entry of [[../TODO.md]] of 2026-11-09: the reader of the outputs cut long outputs at timestep
  frequency to 8760 rows.
- **Affected files**: `accim/utils/outputs.py`, `accim/utils/verification.py`, `tests/core/test_utils_outputs.py`,
  [[../CHANGELOG.md]] and the notes.
- **Finding or decision**: it also took a sizing period for the first day of the run period (the winter design day
  of the sample model, 15 January, before a run period from 1 January). The environments are now told apart by the
  continuity of the dates and times of the rows, and by the first date and time of the run period in the ESO file.
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: none.

## 2026-11-17 — E4 with the jar of the Future Weather Generator (branch `v1.2.0`, on the server)

- **Objective**: the entries of E4 of [[../TODO.md]] that waited for the jar of the tool, which the author downloaded
  (FWG CMIP6 Global 5.3.0).
- **Affected files**: `accim/data/morphing.py`, `tests/core/test_morphing.py`, the new How-to notebook
  `using_morph_epws` (`accim/sample_files/jupyter_notebooks/future_weather_files/` and its executed copy),
  `docs/prepare_howto_notebooks.py`, sections 2, 3 and 4.5.1 of the documentation, its index, `docs/README.md`,
  [[../CHANGELOG.md]] and the notes.
- **Finding or decision**: the default engine of `morph_epws` could not morph an EPW file with the current tool,
  whose FWG Engine has another command line; it runs it now, the one of pyfwg, and both engines give the same files.
  The tool needs Java 17 or later, and the Java of the PATH of the server is 8: `morph_epws` checks it before moving
  any file
  ([[decisions.md#2026-11-17 — E4 with the jar of the Future Weather Generator: the Java engine of `morph_epws`, the Java of the tool and the How-to notebook|the decisions, provisional]]).
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the versions 3 and 4 of the tool with their jars ([[../TODO.md]]); a Java 17 or later in the PATH of
  the server (the author).

## 2026-11-13 — The validation study of F3: the fans that the occupants control (branch `v1.2.0`, on the server)

- **Objective**: the open question of 2026-11-12 on cases (iv) and (v) of the validation study, which the author
  asked to resolve: the air speed of the fans in the heating setpoint of the causal SET model, and the limiter of the
  drift with setpoints that change within the day.
- **Affected files**: `accim/sim/comfort_hooks.py`, `accim/data/postprocessing/indoor_adaptation.py`,
  `tools/indoor_adaptation_study.py`, `tests/core/test_sun2026_set.py`, `tests/core/test_people_set_inputs.py`,
  sections 4.2.7, 4.7.6, 4.9.2 and 4.9.3 of the detailed use, [[../CHANGELOG.md]] and the notes.
- **Finding or decision**: the hooks of the SET have `air_speed_heating` (off by default): the air speed of the People
  objects is then that of fans that the occupants have only when they need them, so the heating setpoint and the SET
  of the hours without need of them are those of still air. The study uses it, with the fans in all the hours of the
  cooling season, and the limiter stays as it is
  ([[decisions.md#2026-11-13 — The validation study of F3: the fans that the occupants control, and the limiter of the drift with the setpoints of a hook|the decisions, provisional]]).
  In the week of July, the heating coils of the cases with fans give 0 kWh (up to 343.6 before), and the limiter
  changes their cooling energy by −1.1 to +6.7 % (−24 % before). The limiter still acts mostly within the day on the
  setpoints of the hook (2.0 to 3.5 K of change within the occupied hours with 1.2 m/s).
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the author agrees the choices with the authors of the models, and decides whether the cases of the
  causal SET model stay in case (v) ([[../TODO.md]]).

## 2026-11-13 — Check 1 apart and an exact check 2 of the verification (branch `v1.2.0`, on the server)

- **Objective**: what the author decided on the question of that morning ("Haz los checks 1 y 2"): check 1 of
  `verify_accim_simulation` apart from the mismatches, check 2 written as checks 3 to 6, and one implementation for
  the function and `AccimSimulationVerifier`.
- **Affected files**: `accim/utils/verification.py`, `accim/utils/outputs.py`, `accim/utils/__init__.py`,
  `accim/sim/outputs.py`, `tests/core/test_verification.py`, `tests/core/test_drift_limiter.py`,
  `tests/core/test_long_term_discomfort_counters.py`, three golden files, sections 4.1 and 4.6.1 of the detailed use,
  [[../CHANGELOG.md]] and the notes.
- **Finding or decision**: what the programs of the windows read was measured with EnergyPlus 25.1: the operative
  temperature of the zone and its HVAC system, of the previous timestep; the outdoor air temperature and the wind
  speed of the zone (not those of the site), the occupants and the setpoints of the EMS, of the timestep itself.
  With them check 2 is exact (`Check2_OpeningFactor`): no mismatch in the week in which the old one reported 213.
  The standard outputs lack the outdoor outputs of the zones, so `output_type='detailed'` adds them in mixed mode and
  check 2 takes those of the site otherwise, with a note
  ([[decisions.md#2026-11-13 — Checks 1 and 2 of the verification: check 1 apart, an exact check 2, and one implementation|the decision and its choices]]).
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: whether the standard outputs of mixed mode get what the programs of the windows read
  ([[../TODO.md]]).

## 2026-11-13 — Checks 1 and 2 of the verification with the names that have ':' (branch `v1.2.0`, on the server)

- **Objective**: the last P1 entry of [[../TODO.md]], which the author asked for after the session of 2026-11-12:
  check 1 of `verify_accim_simulation` skipped the zones whose names have ':'.
- **Affected files**: `accim/utils/verification.py`, `tests/core/test_verification.py`,
  `tests/core/test_drift_limiter.py`, `tests/core/test_long_term_discomfort_counters.py`, section 4.6.1 of the
  detailed use, [[../CHANGELOG.md]] and the notes.
- **Finding or decision**: the key of an output is the text before its last ':'; the closest key and variable are
  preferred, and each window has the outputs of its own surface and zone
  ([[decisions.md#2026-11-13 — Checks 1 and 2 of the verification find the outputs whose keys have ':': the choices of the fix|the choices]]).
  Check 2 and `AccimSimulationVerifier` had the same fault (the class raised a `ValueError`). The checks report now
  what they skipped: check 1, the hours in which the system of the sample model, on, does not hold the cooling
  setpoint (77 and 71 of the 168 hours of each zone in a week of July with fixed setpoints); check 2 of the
  function, 213 mismatches in a week in mixed mode that are not errors of the EMS (the class reports none in it).
  What to do with them is an open question ([[questions.md]]).
- **Validation**: in the entry of [[../DEVLOG.md]].
- **Next step**: the decision of the author on what checks 1 and 2 report, and one implementation of them for the
  function and the class ([[../TODO.md]]).

## 2026-11-12 — The implementation of the decisions of 2026-11-12 (branch `v1.2.0`, on the server)

- **Objective**: the author asked Claude Code to implement, autonomously, the P1 and P2 tasks that the decisions of
  2026-11-12 left in [[../TODO.md]], one commit and one push for each task, with the rules of the review sessions
  (`COPILOT_SIGUIENTE_SESION.md` §2).
- **Affected files**: those of each task, in its entry of [[../DEVLOG.md]].
- **Finding or decision**: the choices that the decisions do not cover are in
  [[decisions.md#2026-11-12 — The implementation of the decisions of 2026-11-12: the choices that they do not cover|the entry of the implementation]].
  By task:
  - Comfort standards 9 and 10: 10 reads PMOT, and 9 the mean of the 7 previous days that the EMS calculates (the
    code of the outdoor metric of the custom model, `'ndrm'` with 7 days, in every model with a zone of 9); the heating
    setpoint of comfort mode 1 of 9 out of its limits takes the minus sign. A model without that code whose zone is
    edited by hand to comfort standard 9 stops EnergyPlus (documented); a zone that leaves 9 gets `'pmot'` again. With
    `Seville_Present.epw` and a year, their comfort temperatures change by up to 2.0 and 1.7 K (0.6 K on average).
  - A19 with S1: where the minimum or the maximum of the setpoints binds, the thermostat gets it with the tolerance
    (20.1 and 25.9 °C with limits of 20 and 26 °C), and the setpoints without the tolerance are the limits. A maximum
    less than twice the tolerance above the minimum is now a `ValueError` (the thermostats on both would cross), as
    the window of the limiter of the drift; the warning of S1 and check 5 compare the setpoints of the thermostats.
  - A24: every zone of a model with the code of JPN Aqilah 2025 has the inputs of its static setpoints (the defaults
    in the zones of the other comfort standards), so a zone edited by hand to comfort standard 23 runs in EnergyPlus;
    the golden master changes in `s01` to `s06` and `s09` only (two lines in each zone).
  - E-F1 measured again (A1 and A2): with 110.7, 115 and 126 W/person, the SET of pythermalcomfort is 0.05, 0.33 and
    0.94 to 0.97 K below the Pierce SET of EnergyPlus on average (standing, a year in Seville), and 0.05 to 0.06 K at
    the three activity levels without the term of the activity of the convective coefficient of its real environment,
    which the code of EnergyPlus has only in the standard environment (its Engineering Reference gives it for the
    model): both SET agree up to about 1.05 met only. The 1.8 m² of the hooks, instead of the 1.8258 m² of the Pierce
    model, change the SET by 0.01 to 0.02 K. The draft of the issue for EnergyPlus, which the author posts, is
    [[BORRADOR_issue_EnergyPlus_SET_Pierce_2026-11-12.md]].
  - A4: `run_ep` raises a `ValueError` with the EMS backend when a model of the folder is prepared for a hook (the
    programs `ApplyHookSetpoints_<zone>`), and the backend of the API warns (`MissingHookWarning`) when such a model
    gets no hook before its EMS programs; before, it ran with the setpoints of the comfort standard of its zones and
    the outputs of the hook at 0, in silence. A test of `Table` that ran such a model with the EMS backend now runs it
    with the API and the hook.
  - A25: `modify_accis` gives the warning of RMOT when a call without `epw` writes the programs of the outdoor metric
    again and the zones of JPN Aqilah 2025 of the model lose the running mean of the weather file, and the warning of
    the metrics that begin with PMOT no longer names theirs.
  - A8: `AddAccis` and `modify_accis` warn when a zone gets `drift_mode='window'`, an experimental mode; `'rate'` is
    the recommended one. Measured again (the sample model in Seville): with the window, the heating coils use 32 488
    kWh in April instead of 125.9 kWh, and the VRF system 21 715 kWh of electricity instead of 7817 kWh; the rate
    changes the setpoints on two Mondays of April only (152.9 kWh).
  - The reference SET: the documentation and the docstrings say that the SET of reference of the causal band is that
    of pythermalcomfort (that of the database of the model, calculated standing), no longer "provisional", and that
    the Pierce SET of EnergyPlus is the indicator that every model has, an approximation up to about 1.05 met.
  - S4 (ii): `table_indicators(..., pythermalcomfort_set='people')` and `set_of_results` take the metabolic rate, the
    clothing insulation and the air speed of the People objects of each zone in each row (the outputs of
    `add_thermal_comfort_outputs(..., occupant_inputs=True)`; the schedules, from the model of each simulation). In a
    week of July with comfort standard 24, the hours within the causal band are those of the hook (27.8 and 34.3 of
    60), and 24.7 and 31.2 with the Pierce SET. Found on the way: the sensor of the mean radiant temperature of the
    hooks reads that of the timestep itself, not that of the previous one (the documentation is corrected).
  - A15: the documentation says what the constant range of `long_term_range` leaves out, and
    `('en16798_seasonal', category, building_type)` takes the ranges of the heating and cooling seasons of EN 16798-1,
    Table B.5, by the RMOT of each timestep (below 10 °C, above 15 °C, or between them), in the EMS counters, in check
    6 and in the postprocessing (`range_limits`, `table_indicators(..., long_term_range=...)`). In two weeks of
    January of the sample model, 70 of the 120 occupied hours of each zone are above the 24 °C of the heating season,
    which the constant range (26 °C) counts as comfortable but for 5 and 19 h.
  - The validation study of F3: its script, `tools/indoor_adaptation_study.py` (the cases with the decided choices,
    from a model with the ACCIS, and the table of their indicators), tried with a winter and a summer week in
    Seville. The simulations of the study (a year of each case, the humid climate, the PMV reference, 2050 and 2080)
    are not run: they wait for the author (the agreement with Ruiji Sun, the weather files) and take hours. The
    try-runs left an open question ([[questions.md]]): the air speed of the fans is in the heating setpoint of the
    causal SET model too, and the limiter of the drift limits the setpoints of a hook within the day and in the
    unoccupied hours.
  - Found in the final checks: with the models of `add_accis_to_idf` (the code of all the comfort standards), the
    EMS and API backends give identical setpoints and EMS outputs, but the other outputs differ in their last digits
    (up to 5e-10 K and 5e-3 J in two days of July), from the design days on; with the output IDFs of `AddAccis`, which
    the tests of both backends compare, the files are identical. It is older than this session (the same numbers
    with `f3f9eb5`); its cause is an entry of [[../TODO.md]]. The test of A24 now runs both backends.
- **Validation**: in the entry of each task of [[../DEVLOG.md]] (the tests of the task, EnergyPlus 25.1 with both
  backends where the EMS code changes, and the golden master, compared line by line before writing it again). The
  final checks of the whole repository, with all the tasks together, are in the report of the session,
  [[INFORME_SESION_v1.2.0_2026-11-12_4.md]] (section 5).
- **Next step**: for the author, the open question of the validation study ([[questions.md]]), the message to Ruiji
  Sun, the weather file of the humid climate and a model of the study, the jar of the Future Weather Generator and
  the issue for EnergyPlus; the review of Claude Science of sessions 2 and 3, which also covers this session; and the
  entries of [[../TODO.md]] (one P1 left: check 1 of `verify_accim_simulation`).

## 2026-11-12 — The decisions on the six open questions, taken for the author (branch `v1.2.0`, on the server)

- **Objective**: the author delegated to Claude Code all the decisions that were open in [[questions.md]] after
  session 3, to be taken with the papers of his library where needed.
- **Affected files**: [[decisions.md]], [[questions.md]], [[../TODO.md]], [[../ROADMAP.md]], [[../DEVLOG.md]].
- **Finding or decision**: the thirteen verdicts are in
  [[decisions.md#2026-11-12 — The decisions on the six questions left open after session 3 of the review of 1.2.0|the decisions of 2026-11-12]].
  The two that waited for Ruiji Sun could be decided with sources: the paper builds its model with the SET of the
  ASHRAE Global Thermal Comfort Database II, version 2.1, whose script calculates it with `set_tmp` of pythermalcomfort
  (and the earlier paper of the same authors reads that column), so the reference SET of the causal band is that of
  pythermalcomfort; and EN 16798-1, Table B.5, has the seasonal limits that finding A15 missed. The code of EnergyPlus
  25.1 confirms findings A1 and A2 (1.8258 m², and no term of the activity in the convective coefficient of the real
  environment of its Pierce model).
- **Validation**: the sources of each verdict, read on the server (the entry in [[../DEVLOG.md]]); no code changed, no
  test run.
- **Next step**: the tasks of [[../TODO.md]] in the next implementation session; the review of Claude Science; the
  message of the author to Ruiji Sun, the jar of the Future Weather Generator and the issue for EnergyPlus.

## 2026-11-12 — The tests of pythermalcomfort with numba again (branch `v1.2.0`, on the server)

- **Objective**: run again the tests that Smart App Control kept from running (the report of session 3, section 5),
  once the author turned it off.
- **Affected files**: [[../TODO.md]], [[questions.md]], [[INFORME_SESION_v1.2.0_2026-11-11_3.md]] (an addendum),
  [[../DEVLOG.md]].
- **Finding or decision**: with numba 0.68.1, the five test files give 99 passed and `tests/core` 1542 passed and 2
  skipped: the 19 failures were the environment only. Smart App Control decides file by file with the reputation
  service of Microsoft, and its verdict changes (numba loaded on the day it was installed and was blocked from the
  next one).
- **Validation**: see the entry in [[../DEVLOG.md]].
- **Next step**: the review of Claude Science; the `TODO.md` entries of A1 and A2 and of the tests that skip without
  numba.

## 2026-11-12 — The final checks and the report of session 3 (branch `v1.2.0`, on the server)

- **Objective**: §8 of the instructions: the whole suites, the golden master, the documentation build, Python 3.9,
  and the report. Copilot stopped on 2026-11-11 (its monthly quota) with the tasks pushed and the report drafted;
  completed with Claude Code from the logs of its checks.
- **Affected files**: [[INFORME_SESION_v1.2.0_2026-11-11_3.md]], [[../DEVLOG.md]].
- **Finding or decision**: `tests/core`, 1511 passed, 19 failed and 14 skipped; the parametric suite, 520 passed; the
  golden master byte-identical; the documentation with the warnings of session 2. The 19 failures (and 12 of the
  skipped tests) are tests of session 2 that need pythermalcomfort, whose numba Windows Smart App Control blocks on
  the server since 2026-11-11; with a pure-Python stand-in of numba (the appendix of the report), the 99 tests of
  their five files pass.
- **Validation**: the report checked against `git log`, [[../TODO.md]], [[questions.md]] and the JSON file of the
  self-audit; the logs of the checks belong to `7cb4058`.
- **Next step**: the review of Claude Science of sessions 2 and 3; the answers of the author ([[questions.md]]); those
  tests again where numba loads.

## 2026-11-11 — The fixes of the self-audit of session 2 (branch `v1.2.0`, on the server)

- **Objective**: §7 of the instructions: fix the bugs and scientific findings (A1–A26) with a test that fails before,
  the small design, test, doc and minor ones in groups, and leave the others to the author.
- **Affected files**: `accim/sim/comfort_hooks.py` (A7, A3, A5), `accim/data/postprocessing/indoor_adaptation.py`
  (A12, A13, A14), `accim/sim/ems/drift_limiter.py` and `accim/sim/accis.py` (A9, A11), `param_accis.py` (A9, A23),
  `accim/sim/ems/outdoor_metric.py` (A21), the documentation (A16–A18, A20, A22, A24, A26), [[questions.md]],
  [[../TODO.md]], [[../DEVLOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§43).
- **Finding or decision**: the bugs A3, A7, A9 and A12 fixed; A24 (a bug) contradicts the decision of G4, so it is
  documented and left to the author with A1, A2, A4, A8, A15, A19 and A25 ([[questions.md]]); A10 was covered by S3.
- **Validation**: see the entries of each fix in [[../DEVLOG.md]].
- **Next step**: the final checks and the report of the session.

## 2026-11-11 — S5: the notes of the accepted decisions 1, 7, 16 and 22 (branch `v1.2.0`, on the server)

- **Objective**: the instructions of the verdicts of decisions 1 (an example of a clothing function of the
  temperature at 6:00), 7 (the absolute path of the CSV files of the `Schedule:File` objects), 16 (comfort modes 0 and
  3 of comfort standard 24) and 22 (the one-day delay of the running means of EnergyPlus in the first timestep).
- **Affected files**: [[../docs/source/4_detailed use.md]] (4.2, 4.2.2, 4.3.1, 4.8),
  `tests/core/test_pmv_input_parameters.py`, `tests/core/test_sun2026_set.py`, [[../TODO.md]], [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]] (§42), [[../DEVLOG.md]].
- **Finding or decision**: EnergyPlus 25.1 stops before the simulation when the CSV file of a `Schedule:File` object
  is not found; the comfort temperature of INT EN16798 in the first timestep of each day is that of the day before (up
  to 0.44 K away in Seville).
- **Validation**: see the entry of S5 in [[../DEVLOG.md]].
- **Next step**: the fixes of the self-audit.

## 2026-11-11 — S4: the indicators of the causal band with the SET of pythermalcomfort (branch `v1.2.0`, on the server)

- **Objective**: decision 9 (provisional, pending Ruiji Sun): keep the Pierce SET in the indicators of F3 and add,
  off by default, the same indicators with the SET of pythermalcomfort (`set_of_results`).
- **Affected files**: `accim/data/postprocessing/indoor_adaptation.py`, `tests/core/test_indoor_adaptation.py`,
  [[../docs/source/4_detailed use.md]] (4.7.6), [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§41),
  [[questions.md]], [[../DEVLOG.md]].
- **Finding or decision**: `table_indicators(..., pythermalcomfort_set={'met': ..., 'clo': ..., 'air_speed': ...})`
  reads the conditions of the zones from the CSV file of each simulation; the inputs of the occupants are constant
  (E-F1 used the schedules of the People objects): the design choices are provisional in [[questions.md]].
- **Validation**: see the entry of S4 in [[../DEVLOG.md]].
- **Next step**: S5 (the notes of the accepted decisions #1, #7, #16 and #22).

## 2026-11-11 — S3: the reference of the rate of the limiter of the drift (branch `v1.2.0`, on the server)

- **Objective**: decision 13: the reference of the daily limit of `drift_mode='rate'` is the mean of the setpoints
  applied in the occupied timesteps of the previous day (not those of its last timestep).
- **Affected files**: `accim/sim/ems/drift_limiter.py`, `accim/sim/accis.py`, `tests/core/test_drift_limiter.py`,
  [[../docs/source/4_detailed use.md]] (4.2.7), [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§40),
  [[decisions.md]], [[../DEVLOG.md]].
- **Finding or decision**: as decided; the same results with the setpoints of the ACCIS (constant in the occupied
  timesteps of each day); after a day without occupants, the reference of the last occupied day (decision 14).
- **Validation**: see the entry of S3 in [[../DEVLOG.md]].
- **Next step**: S4 (the indicators of the causal band with the SET of pythermalcomfort).

## 2026-11-11 — S2: the static setpoints of Qatar, 20 and 26 °C (branch `v1.2.0`, on the server)

- **Objective**: decision 20: the static setpoints of the YAML file of Qatar are those of the offices of category II
  of EN 16798-1, Table B.2 (20 and 26 °C), not 25.5 °C (category I).
- **Affected files**: the two copies of `qat_indraganti2018_hvac.yaml`, the How-to notebook of the registry (source and
  exported), `tests/core/test_comfort_standard_registry.py`, [[../docs/source/4_detailed use.md]] (4.2.5),
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§39), [[decisions.md]], [[../DEVLOG.md]].
- **Finding or decision**: as decided; only comfort modes 0 and 1 of comfort standard 102 change.
- **Validation**: see the entry of S2 in [[../DEVLOG.md]].
- **Next step**: S3 (the reference of the rate of the limiter of the drift).

## 2026-11-11 — S1: the warning of the minimum and maximum with the setpoints of the comfort model (branch `v1.2.0`, on the server)

- **Objective**: decision 19: replace the comparison of the minimum and maximum of the setpoints with `ACSTaul`/
  `AHSTall` by the setpoints of the comfort model of each zone with the weather file (`compute_setpoints`).
- **Affected files**: `accim/sim/ems/setpoint_limits.py`, `accim/sim/accis.py`, `tests/core/test_setpoint_limits.py`,
  [[../docs/source/4_detailed use.md]] (4.2.3), [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§38),
  [[decisions.md]], [[questions.md]], [[../DEVLOG.md]].
- **Finding or decision**: one warning per zone with the limit, the extreme setpoint, the days and the first day; no
  warning without `epw`; the first timestep of a run period (running means of 0 in the EMS) can cross by itself. The
  details are provisional in [[questions.md]].
- **Validation**: see the entry of S1 in [[../DEVLOG.md]].
- **Next step**: S2 (the static setpoints of Qatar).

## 2026-11-11 — The self-audit of session 2 (branch `v1.2.0`, on the server)

- **Objective**: audit the 15 code tasks of session 2 with the checklist of the handoff of Claude Science (Appendix A),
  as an independent reviewer, without fixing anything.
- **Affected files**: [[attachments/autoauditoria_sesion2_v1.2.0.json]], [[../DEVLOG.md]].
- **Finding or decision**: three read-only reviewers on a worktree at `fe42957`; G1, G2 and H5 correct, the others
  correct with issues; 26 findings (5 bug, 3 scientific, 6 design, 3 test, 4 doc, 5 minor). numba is blocked by Smart
  App Control on this server, so what needs `pythermalcomfort.models` was not assessed.
- **Validation**: see the entry of the self-audit in [[../DEVLOG.md]].
- **Next step**: S1; the fixes of the audit after S5.

## 2026-11-11 — Step 0 of session 3: the verdicts on the 23 provisional decisions (branch `v1.2.0`, on the server)

- **Objective**: apply the verdicts of the handoff of Claude Science (§3) to the 23 provisional decisions of the
  session of the review v04, and record the pending items (comfort standards 9 and 10; the validation study of F3).
- **Affected files**: [[decisions.md]], [[questions.md]], [[../TODO.md]], [[../DEVLOG.md]].
- **Finding or decision**: 18 accepted (four with an instruction for S5), 3 changed (#13, #19, #20: tasks S3, S1,
  S2), 2 open with Ruiji Sun (#9, #12); comfort standards 9 and 10 stay as they are by the decision of the author,
  with the verified analysis in [[../TODO.md]] and a question in [[questions.md]]. Found while starting: Smart App
  Control (enforcement) blocks the DLLs of numba 0.68.1 on this server since 2026-11-11, so `pythermalcomfort.models`
  cannot be imported (the tests of the hooks of the SET and of the ATHB fail or skip).
- **Validation**: see the entry of Step 0 in [[../DEVLOG.md]].
- **Next step**: the self-audit of session 2 (`notes/attachments/autoauditoria_sesion2_v1.2.0.json`).

## 2026-11-11 — The report of the session of the review v04 (branch `v1.2.0`, on the server)

- **Objective**: the report that the task asks for once the list of v04 §7 is done: tasks and commits, deviations,
  TODO entries, provisional decisions, tests and backends, blocked items.
- **Affected files**: [[INFORME_SESION_v1.2.0_2026-11-10_2.md]], [[../DEVLOG.md]].
- **Finding or decision**: every task of v04 §7 (Step 0, G1–G5, H1, E-F1, F1–F3, H2–H6) is done and pushed; still
  blocked: CIBSE TM52/TM59, the jar of the Future Weather Generator and the validation study of F3; 23 provisional
  decisions wait for the author in [[questions.md]].
- **Validation**: the report checked against [[../DEVLOG.md]] and `git log`.
- **Next step**: the answers of the author ([[questions.md]], [[../TODO.md]]).

## 2026-11-10 — H6: the clothing insulation as a function of the outdoor temperature (branch `v1.2.0`, on the server)

- **Objective**: task H6 of v04 §7 (A5, decision of §6): `clothing_insulation=callable` of `set_pmv_input_parameters`,
  written as a `Schedule:File` from the weather file with `accim.sim.preview.outdoor_metrics`.
- **Affected files**: `accim/sim/apmv.py`, `accim/sim/preview.py`, `tests/core/test_pmv_input_parameters.py`,
  `tests/core/test_preview.py`, [[../docs/source/4_detailed use.md]] (4.8), [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]] (§37), [[../DEVLOG.md]], [[../TODO.md]], [[questions.md]].
- **Finding or decision**: EnergyPlus 25.1 reads the Schedule:File hour by hour in standard time (also with the
  daylight saving time of the model), but reports *Zone Thermal Comfort Clothing Value* as 0 with the method
  `ClothingInsulationSchedule` (the PMV uses the schedule); `read_epw_dry_bulb` failed on the sample `Seville.epw`
  (a header in Latin-1), fixed. The choices of the function, its temperature and the CSV name are in [[questions.md]].
- **Validation**: see the entry of H6 in [[../DEVLOG.md]].
- **Next step**: the session report (`notes/INFORME_SESION_v1.2.0_2026-11-10_2.md`).

## 2026-11-10 — H5: the outdoor metric of each regime, and several regimes in the YAML files (branch `v1.2.0`, on the server)

- **Objective**: task H5 of v04 §7 (decisions 1 and 4 of §6, findings B2-1 and B2-2): an outdoor metric for each
  regime of the custom model; several regimes of a comfort standard defined by its data (key `regimes`); the
  documentation of the averaged `CustomRegime_<zone>` and of the alternation of `'hvac_off'`/`'hvac_on'`.
- **Affected files**: `accim/sim/arguments.py`, `accim/sim/standards.py`, `accim/sim/ems/custom_regimes.py`,
  `outdoor_metric.py` and `standard_lines.py`, `accim/sim/accis.py`, `accim/utils/ems_code.py` and `verification.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `accim/gui/forms.py`,
  [[../docs/source/4_detailed use.md]] (4.2.4, 4.2.5), [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§36),
  [[../DEVLOG.md]], [[../TODO.md]], [[questions.md]].
- **Finding or decision**: a comfort standard with regimes reuses the program of the regimes of the custom model (its
  branches read the inputs of the custom model and its metric is always `Tout_metric`), so it gives exactly the
  setpoints of the custom model with the same regimes; the programs of the outdoor metric are kept while they calculate
  the metrics of the regimes (a plain `modify_accis` no longer loses the weather-file start). Provisional choices in
  [[questions.md]] (the schema of `regimes`, the EMS code, the names and the programs kept).
- **Validation**: see the entry of H5 in [[../DEVLOG.md]].
- **Next step**: H6 (`clothing_insulation=callable` as a Schedule:File).

## 2026-11-10 — H4: the saturation, frequencies and ranges of the hook of the ATHB (branch `v1.2.0`, on the server)

- **Objective**: task H4 of v04 §7 (findings A4-1 to A4-3, the test finding of §3.4): report the setpoints of the
  ATHB at the limits of their range, the frequencies of its outputs, the ranges of met and air speed, the documentation
  of W/person and the relative air speed, and a bounded scientific test.
- **Affected files**: `accim/sim/comfort_hooks.py`, `accim/sim/energyplus_api/runner.py`, `accim/constants.py`,
  `accim/data/postprocessing/optional_output_columns.py`, [[../docs/source/4_detailed use.md]] (4.7.5, 4.9.1),
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§35), [[../DEVLOG.md]], [[../TODO.md]].
- **Finding or decision**: in a July week of the sample model the ATHB_PMV stays within 0.25 of the cooling setpoint
  in every occupied timestep with cooling (at most 0.68); the reported ATHB_PMV differs from that of the averaged
  outputs of the previous timestep by up to 0.02 (the sensors read the last system timestep).
- **Validation**: see the entry of H4 in [[../DEVLOG.md]].
- **Next step**: H5 (the outdoor metric of each regime, and several regimes in the YAML files).

## 2026-11-10 — H3: the constant long-term range, Method C and Table by timestep (branch `v1.2.0`, on the server)

- **Objective**: task H3 of v04 §7 (findings C2-1 and D1-1, decision 5 of §6, verdict #20): `long_term_range` with the
  constant limits of EN 16798-1, Table B.2; Method C (the PPD-weighted hours) for the setpoints based on the PMV;
  `Table` with `source_frequency='timestep'`; the hourly indicators of `Table` against the timestep EMS counters.
- **Affected files**: `accim/sim/ems/long_term_discomfort.py`, `accim/sim/accis.py`, `accim/sim/pmv_index.py`,
  `accim/sim/apmv.py`, `accim/utils/verification.py`, `accim/parametric_and_optimisation/objectives.py` and `main.py`,
  `accim/data/postprocessing/main.py`, `long_term_discomfort.py` and `pmv_index_columns.py`, the GUI,
  [[../docs/source/4_detailed use.md]] (4.2.6, 4.7.3, 4.7.4, 4.8.2 new, 4.6.1, 4.10), [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]] (§34), [[../DEVLOG.md]], [[../TODO.md]], [[questions.md]].
- **Finding or decision**: Method C compares the PMV of the previous timestep with the setpoints of the index converted
  to the scale of the PMV by the inverse of the index (as the thermostats); the building type is required for
  categories III and IV of Table B.2 (two provisional choices in [[questions.md]]).
- **Validation**: see the entry of H3 in [[../DEVLOG.md]] (EnergyPlus 25.1, both backends, checks 3 and 6).
- **Next step**: H4 (the saturation of the ATHB setpoints and the rest of A4).

## 2026-11-10 — H2: T0 of te_ref_nl from the weather file (branch `v1.2.0`, on the server)

- **Objective**: task H2 of v04 §7: T0 of `te_ref_nl` is the mean of the maximum and minimum of the whole day (verdict
  #8), from the weather file as a `Schedule:File`, or that of the previous day without it.
- **Affected files**: `accim/sim/schedule_files.py` (new), `accim/sim/ems/outdoor_metric.py`, `accim/utils/ems_code.py`,
  `accim/sim/preview.py`, [[../docs/source/4_detailed use.md]], [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]]
  (§33), [[../DEVLOG.md]], [[../TODO.md]], [[questions.md]].
- **Finding or decision**: EnergyPlus 25.1 gives the *Schedule Value* of the day from its first timestep at
  `BeginTimestepBeforePredictor`, so Te,ref is constant within each day and `compute_setpoints` reproduces it exactly;
  the CSV file goes to the folder of the model with its absolute path (two provisional choices in [[questions.md]]).
- **Validation**: `tests/core/test_outdoor_metric.py` 42 passed (EnergyPlus 25.1, both backends identical); `tests/core` 1386 passed, 2 skipped; parametric 511 passed; docs with the same 35 warnings.
- **Next step**: H3 (long-term range of EN 16798 and Method C).

## 2026-11-10 — F3: the indicators of the adaptation to the indoor climate (branch `v1.2.0`, on the server)

- **Objective**: task F3 of block F: the indicators of the causal band, the overcooling, T_rm_in and Tn_exp and the
  cooling effect for every simulation, and the design of the validation study.
- **Affected files**: `accim/data/postprocessing/indoor_adaptation.py` (new), `accim/data/postprocessing/main.py`,
  `accim/data/postprocessing/optional_output_columns.py`, `accim/sim/people.py`, the GUI,
  [[../docs/source/4_detailed use.md]], [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§32), [[../DEVLOG.md]],
  [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The indicators of the adaptation to the indoor climate measure every model with the SET of EnergyPlus (F3)|the decision]].
  The names of the proposal (`SET`, `PMV_SET`) would contain or be contained in others (`SET (°C)` of the hook,
  `<zone>_PMV`), so they are `SET_Pierce (°C)` and `SET_Pierce_PMV`; four provisional choices in [[questions.md]]; the
  simulations of the study wait for the author ([[../TODO.md]]).
- **Validation**: `tests/core/test_indoor_adaptation.py` 20 passed (also with EnergyPlus 25.1); `tests/core` 1377 passed, 2 skipped; docs with the same 35 warnings.
- **Next step**: H2 (T0 of `te_ref_nl` from the weather file).

## 2026-11-10 — F2: the limiter of the drift of the setpoints (branch `v1.2.0`, on the server)

- **Objective**: task F2 of block F: `drift_mode` 'rate' or 'window' (Parkinson, de Dear & Brager, 2020), an option of
  the ACCIS of each zone in Erl, for every comfort standard and the hooks.
- **Affected files**: `accim/sim/ems/drift_limiter.py` (new), `accim/sim/ems/inputs.py`, `accim/sim/generation.py`,
  `accim/sim/accis.py`, `accim/utils/ems_code.py`, `accim/sim/preview.py`, `accim/utils/verification.py`, the
  parametric module, the GUI, `Table`, [[../docs/source/4_detailed use.md]], [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]] (§31), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The limiter of the drift of the setpoints is an option of the ACCIS of each zone, in Erl (F2)|the decision]].
  The window clips both setpoints, so its band is 2 K wide around T_rm_in by default; three provisional choices in
  [[questions.md]].
- **Validation**: `tests/core/test_drift_limiter.py` 11 passed (both backends identical with EnergyPlus 25.1, T_rm_in
  of pandas within 1e-4 K); `drift_mode=None` gives byte-identical output IDFs; `tests/core` 1356 passed, 2 skipped;
  `tests/parametric_and_optimisation` 511 passed; docs with the same 35 warnings.
- **Next step**: F3 (the indicators in `Table`).

## 2026-11-10 — F1: comfort standard 24, INT Sun2026 SET (branch `v1.2.0`, on the server)

- **Objective**: task F1 of block F: the causal SET model of Sun, Brager & Schiavon (2026) as comfort standard 24, a
  thin layer on the hook of the SET by bisection, with the inputs of the People objects and `tr_mode`.
- **Affected files**: `accim/sim/comfort_hooks.py`, `accim/sim/standards.py`, `accim/sim/generation.py`,
  `accim/sim/prompts.py`, `accim/utils/ems_code.py`, `accim/gui/forms.py`,
  `accim/data/postprocessing/optional_output_columns.py`, `tests/core/test_sun2026_set.py`,
  [[../docs/source/4_detailed use.md]], [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§30), [[../DEVLOG.md]],
  [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — Comfort standard 24, INT Sun2026 SET, is a thin layer on the hook of the SET by bisection (F1)|the decision]].
  The SET of the hook is 0.08 K (winter) and 0.155 K (summer) below the Pierce SET of EnergyPlus (at most 0.29 K,
  hourly); three provisional decisions in [[questions.md]].
- **Validation**: `tests/core/test_sun2026_set.py` 18 passed (two weeks with EnergyPlus 25.1; both backends identical
  without the hook).
- **Next step**: F2 (the limiter of the setpoint drift).

## 2026-11-10 — E-F1: the SET of EnergyPlus (Pierce) against pythermalcomfort (branch `v1.2.0`, on the server)

- **Objective**: task E-F1 of the review v04 and of block F: compare, hour by hour, the SET of EnergyPlus's Pierce
  model with `set_tmp` of pythermalcomfort from the same outputs, before F1.
- **Affected files**: `accim/sim/people.py` (`add_thermal_comfort_model`), `tests/core/test_pierce_set.py`,
  [[../docs/source/4_detailed use.md]], [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§29), [[../DEVLOG.md]],
  [[../TODO.md]], [[decisions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The SET of EnergyPlus (Pierce) against that of pythermalcomfort, measured (E-F1)|the decision]].
  pythermalcomfort is 0.045 K below EnergyPlus on average (at most 0.20 K) standing, 0.116 K (at most 0.34 K) sitting.
- **Validation**: the yearly EnergyPlus 25.1 run of the test reproduces the table within 0.001 K; 50 related tests
  passed.
- **Next step**: F1 (the causal SET of Sun et al. 2026 as comfort standard 24).

## 2026-11-10 — H1: the minimum and maximum of the setpoints (branch `v1.2.0`, on the server)

- **Objective**: task H1 of the review v04 (§4.5): rename `heating_setpoint_floor`/`cooling_setpoint_ceiling` to
  `heating_setpoint_minimum`/`cooling_setpoint_maximum` (EMS `AHSTmin`/`ACSTmax`, parameters
  `HeatingSetpointMinimum`/`CoolingSetpointMaximum`) with deprecated aliases.
- **Affected files**: `accim/_deprecation.py`, `accim/sim/arguments.py`, the modules of the ACCIS, the EMS code, the
  verification, the GUI and the parametric module, [[../docs/source/4_detailed use.md]], [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]] (§28), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The minimum and maximum of the setpoints replace the floor and ceiling (H1)|the decision]].
  The warnings say "since accim 1.2.0" (`accim._deprecation` takes the version).
- **Validation**: `tests/core` 1323 passed, 2 skipped (golden master byte-identical); `tests/parametric_and_optimisation`
  509 passed; documentation build with the baseline warnings.
- **Next step**: E-F1 (EnergyPlus Pierce SET against pythermalcomfort).

## 2026-11-10 — G5: the housekeeping of the review of 1.2.0 (branch `v1.2.0`, on the server)

- **Objective**: task G5 of the review v04 (A3-1, A3-2, B5-1 to B5-3, B1-2, B3-1 to B3-3, E4-1 to E4-3, §3.4, §3.5).
- **Affected files**: `accim/sim/ems/setpoint_limits.py`, `erl.py` (`format_number`), `outdoor_metric.py`,
  `standard_lines.py`, `custom_regimes.py`, `accim/sim/standards.py`, `pmv_index.py`, `apmv.py`, `accis.py`,
  `preview.py`, `accim/utils/ems_code.py`, `verification.py`, `accim/run/run.py`, `energyplus_api/runner.py`,
  `accim/data/morphing.py`, the GUI label, the YAML of Qatar and the How-to notebook of the registry,
  [[../docs/source/4_detailed use.md]], [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§27), [[../DEVLOG.md]],
  [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The floor and ceiling bound the setpoints with and without the tolerance and are exact; the housekeeping of the review (G5)|the decision]].
  Provisional: verdict #13 read literally (ACSTaul/AHSTall are outdoor applicability limits), the static setpoints of
  Qatar (25.5 vs 26 °C of Table B.2) and the exact floor ([[questions.md]]).
- **Validation**: `tests/core` 1286 passed, 2 skipped; golden master 35 passed (byte-identical);
  `tests/parametric_and_optimisation` 507 passed; EnergyPlus 25.1: checks 4 and 5 with 0 mismatches, both backends
  identical; outdoor metrics of EnergyPlus against pandas within 1e-9 °C; documentation build with the baseline warnings.
- **Next step**: H1 (rename the floor and ceiling).

## 2026-11-10 — G4: JPN Aqilah 2025 with the weather file, and its static setpoints (branch `v1.2.0`, on the server)

- **Objective**: task G4 of the review v04 (findings B4-1, B4-2): comfort standard 23 with `rmot_alpha` from the weather
  file when it is given (RMOT and a warning otherwise), the test against 101, and `static_heating_setpoint` /
  `static_cooling_setpoint` (`StaticAHST`/`StaticACST`) in `AddAccis`, `modify_accis`, `zone_arguments`, the EMS code
  functions, the parametric module and the GUI.
- **Affected files**: `accim/sim/ems/static_setpoints.py` (new), `standard_lines.py`, `outdoor_metric.py`,
  `programs.py`, `objects.py`, `inputs.py`, `setpoint_lines.py`, `accim/sim/accis.py`, `generation.py`, `preview.py`,
  `standards.py`, `accim/utils/ems_code.py`, `verification.py`, the parametric module, the GUI, the golden files
  `s01`–`s06` and `s09`, [[../docs/source/4_detailed use.md]] (§4.1, §4.2, §4.2.5, §4.3, §4.3.1, §4.10),
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§26), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]],
  [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — JPN Aqilah 2025 reads the running mean of EN 16798-1 of the weather file when the model has its values, and its static setpoints are inputs of its zones (G4)|the decision]].
  Measured: the literal test criterion fails from 1 January (0.92 K on day 1, hours 2–24) and in some first hours of
  the year (0.1013 K, one timestep of reading lag); the test uses the starts of 1 April and 1 July and the hours 2–24
  (provisional, [[questions.md]]).
- **Validation**: `tests/core` 1269 passed, 2 skipped; golden master 35 passed (7 files written again, only the static
  lines of 23 and their declaration); `tests/parametric_and_optimisation` 507 passed; EnergyPlus 25.1: check 4 with 0
  mismatches (also `Tout_metric`), EMS and API backends identical with and without the weather file; documentation
  build with the warnings of the baseline.
- **Next step**: G5.

## 2026-11-10 — G3: the SET in the callbacks of EnergyPlus (branch `v1.2.0`, on the server)

- **Objective**: task G3 of the review v04 (findings A6-1 to A6-4): `SetSetpointHook(method='bisection')`, its
  outputs, `set_of_results`, the posture by default, and the documentation of `set_tmp`.
- **Affected files**: `accim/sim/comfort_hooks.py`, `accim/sim/energyplus_api/runner.py`,
  `accim/data/postprocessing/optional_output_columns.py`, `tests/core/test_comfort_hooks.py`,
  [[../docs/source/4_detailed use.md]] (§4.9, §4.9.2, §4.7.5), [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]]
  (§25), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The hook of the SET calculates by bisection in the callbacks on request, after calling pythermalcomfort before the API of EnergyPlus is loaded (G3)|the decision]].
  The access violation of `set_tmp` is its first call in a process that has loaded the library of the API of
  EnergyPlus (Python 3.14.3, numba 0.68.1), not the callback; `run_simulation` calls `prepare()` before loading it.
- **Validation**: 28 tests of the hooks (two days by bisection with EnergyPlus 25.1, exact to 1e-6), 58 with the API
  tests, 47 of Table; documentation build unchanged (59 warnings).
- **Next step**: G4.

## 2026-11-10 — G2: the running mean of ASHRAE 55 from the 2nd to the 30th of January (branch `v1.2.0`, on the server)

- **Objective**: task G2 of the review v04 (finding E1-1): `compute_setpoints` reproduces the PMOT of EnergyPlus with
  a run period that begins between the 2nd and the 30th of January.
- **Affected files**: `accim/sim/preview.py`, `accim/utils/verification.py`, `tests/core/test_preview.py`,
  `tests/core/test_verification.py`, [[../docs/source/4_detailed use.md]] (§4.3.1, §4.6.1), [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]] (§24), [[../DEVLOG.md]], [[../TODO.md]].
- **Finding or decision**: EnergyPlus 25.1 writes the mean of 31 December over the day before such a run period for
  30 days; accim does the same now (10.574306 °C on 8 January, the value of EnergyPlus).
- **Validation**: 44 tests (one with EnergyPlus 25.1 from 8 January); the documentation build, the same 59 warnings
  as before the session (pandoc installed for it).
- **Next step**: G3.

## 2026-11-10 — G1: the hooks of the ATHB and of the SET and the counters of the ACCIS (branch `v1.2.0`, on the server)

- **Objective**: task G1 of the review v04 (finding A4/A6-1): the hour counters and outputs of the ACCIS follow the
  setpoints of the hooks.
- **Affected files**: `accim/sim/ems/hook_setpoints.py` (new), `accim/sim/comfort_hooks.py`,
  `accim/sim/ems/setpoint_limits.py`, `accim/run/run.py`, `accim/utils/verification.py`,
  `tests/core/test_comfort_hooks.py`, [[../docs/source/4_detailed use.md]] (§4.9, §4.9.1, §4.9.2, §4.6.1),
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§23), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]],
  [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The hooks of the setpoints run before the EMS programs and give their setpoints to the ACCIS through a program of each zone (G1)|the decision]].
  Option (a) works by running the hooks before the programs and taking their setpoints right after SetAST; the
  thermostats get them with the tolerance (provisional, [[questions.md]]).
- **Validation**: 23 tests of the hooks (with EnergyPlus 25.1; both backends identical with and without the setpoints
  of a hook); 119 tests of the affected files; golden master unchanged.
- **Next step**: G2.

## 2026-11-10 — Step 0 of the review v04: the verdicts of the author and the unblocked tasks (branch `v1.2.0`, on the server)

- **Objective**: the step 0 of the task of the session: the 36 provisional decisions to [[decisions.md]] with the
  verdicts of v04 §5, `TODO.md` with v04 §6 and the renaming of B5, and the decision on `tr_mode` (v04 §4.4).
- **Affected files**: [[decisions.md]], [[questions.md]], [[../TODO.md]], [[../DEVLOG.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts]],
  [[decisions.md#2026-11-10 — The decisions of the author on the blocked tasks of 1.2.0 and the name of the setpoint limits of B5|the blocked tasks]]
  and [[decisions.md#2026-11-10 — With tr_mode='zone', the inverted SET setpoint of air temperature is written as an operative-temperature setpoint|tr_mode]].
- **Validation**: a script moved the entries and checked one verdict for each; no code changes.
- **Next step**: G1, then the list of v04 §7 in the order of the author.

## 2026-11-10 — The report of the session (branch `v1.2.0`, on the server)

- **Objective**: the report that the author asked for at the end of the list of proposals.
- **Affected files**: [[INFORME_SESION_v1.2.0_2026-11-10.md]], [[../DEVLOG.md]].
- **Finding or decision**: all the proposals of the list are done; the parts that wait for the author or for missing
  documents and tools are blocked tasks in [[../TODO.md]], and 36 decisions taken provisionally are in [[questions.md]].
- **Validation**: the figures of the report checked against [[../DEVLOG.md]] and `git log`.
- **Next step**: the answers of the author.

## 2026-11-10 — D2, completed: the optional outputs of the ACCIS and of the ATHB in Table (branch `v1.2.0`, on the server)

- **Objective**: the task of D2 left in `TODO.md` (its outputs of A4, B1 and B5, and B2), unblocked once A4 was done.
- **Affected files**: `accim/data/postprocessing/optional_output_columns.py` (new), `accim/data/postprocessing/main.py`,
  `tests/core/test_table_optional_outputs.py` (new), [[../docs/source/4_detailed use.md]] (§4.7.5),
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§22), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]],
  [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The optional outputs of the ACCIS and of the ATHB in Table (D2, completed)|the decision]].
  Table dropped these outputs with `standard_outputs=True` and added up the ATHB_PMV over time; the outdoor metric of
  each zone keeps its EMS name, so that `Tout_metric (°C)` is not part of other names.
- **Validation**: 18 new tests (one with EnergyPlus 25.1); the tests of Table; the whole suite (1783 passed, 2
  skipped); the documentation build (59 warning lines, as before).
- **Next step**: the report of the session.

## 2026-11-10 — A6: the setpoints of the SET and the PPD (branch `v1.2.0`, on the server)

- **Objective**: A6, the last proposal of the list of the author.
- **Affected files**: `accim/sim/comfort_hooks.py`, `tests/core/test_comfort_hooks.py`, `setup.py`, `accim/run/run.py`,
  [[../docs/source/4_detailed use.md]] (§4.8, §4.9.2), [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§21),
  [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The setpoints of the SET are a hook of the API backend with a table by relative humidity (A6)|the decision]].
  `pythermalcomfort.models.set_tmp` stops EnergyPlus with an access violation at its first call in a callback (not the
  stack, not the compilation), so the hook tabulates its setpoints by humidity before the simulation.
- **Validation**: 6 new tests (one with EnergyPlus 25.1 through `run_ep(backend='api', hooks=[hook])`); the whole suite
  (1765 passed, 2 skipped); the documentation build (59 warning lines, as before).
- **Next step**: R-06 in `ROADMAP.md`, and the report of the session.

## 2026-11-10 — A4: the setpoints of the ATHB with the Python API (branch `v1.2.0`, on the server)

- **Objective**: A4, after E4, in the order of the author (with D10 and the adjustment of the brief: `help(ErlController)`
  read first).
- **Affected files**: `accim/sim/comfort_hooks.py` (new), `accim/run/run.py`, `setup.py`,
  `tests/core/test_comfort_hooks.py` (new), [[../docs/source/4_detailed use.md]] (§4.9.1),
  `docs/source/2_installation.md`, `docs/source/api/accim.sim.rst`, [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]] (§20), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The setpoints of the ATHB are a hook of the backend of the Python API on the setpoints of the ACCIS (A4)|the decision]].
  The equations of v03 are those of the installed pythermalcomfort 4.8.1 (read in its source), which needs Python 3.11
  or later. The sensors of the zones read the last values of the previous timestep, while the outputs are the means of
  each timestep, so the ATHB_PMV of the outputs cannot be recalculated exactly from them; the setpoints can.
- **Validation**: 12 new tests (a fake controller, and EnergyPlus 25.1 with `run_ep(backend='api', hooks=[hook])` and
  both backends without the hook); the whole suite; the documentation build.
- **Next step**: A6.

## 2026-11-10 — E4: the future weather files with pyfwg (branch `v1.2.0`, on the server)

- **Objective**: E4, after C2, in the order of the author.
- **Affected files**: `accim/data/morphing.py`, `setup.py`, `tests/core/test_morphing.py`, `tests/README.md`,
  [[../docs/source/4_detailed use.md]] (§4.5.1), `docs/source/2_installation.md`, [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]] (§19), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — morph_epws delegates in pyfwg on request, for the global tool, and pyfwg and pyweatherfiles are the extra accim[weather] (E4)|the decision]].
  The API of pyfwg was read in its installed source (0.4.0, from PyPI); its command for the version 3 of the tool has
  more arguments than that of `engine='java'` ([[../TODO.md]]). The jar of the tool is not on the server, so the
  notebook waits.
- **Validation**: 10 new tests (pyfwg mocked, and the arguments and constants against the installed pyfwg; one with
  the tool, skipped without its jar); the tests of `tests/core`; the documentation build.
- **Next step**: A4.

## 2026-11-10 — C2: the long-term comfort objectives (branch `v1.2.0`, on the server)

- **Objective**: C2, after B4, in the order of the author.
- **Affected files**: `accim/sim/ems/long_term_discomfort.py` (new), `accim/sim/accis.py`,
  `accim/parametric_and_optimisation/objectives.py`, `accim/parametric_and_optimisation/main.py`,
  `accim/data/postprocessing/long_term_discomfort.py`, `accim/utils/verification.py`, `accim/gui/app.py`,
  `accim/gui/forms.py`, `tests/core/test_long_term_discomfort_counters.py` (new) and three test files,
  [[../docs/source/4_detailed use.md]], `docs/source/parametric_and_optimisation.rst`, [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]] (§18), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-10 — The long-term comfort objectives are EMS counters of the ACCIS with the range of its setpoints, opt-in (C2)|the decision]].
  The reducers of besos get one output each, so the indicators are counted by the EMS; EnergyPlus writes the units of
  the EMS output variables in capitals (`Kh` is reported as `[KH]`). Method C and the weekly and monthly constraints
  wait ([[questions.md]], [[../TODO.md]]).
- **Validation**: 22 new tests of the counters, 6 of the reducers and the parametric module, and 1 new (and 1 extended)
  of the GUI; EnergyPlus 25.1: a winter and a
  summer week (check 6, 0 mismatches; the totals of the functions of D1), the other outputs unchanged, three models
  with the EMS and API backends (identical), and a parametric study of two simulations with the new reducers; the golden
  master (unchanged); the whole suite; the documentation build.
- **Next step**: E4.

## 2026-11-09 — B4: JPN Aqilah 2025, comfort standard 23 (branch `v1.2.0`, on the server)

- **Objective**: B4, after B3, in the order of the author (with decisions D1 and D2).
- **Affected files**: `accim/sim/standards.py`, `accim/sim/ems/program_lines.py`, `accim/sim/ems/setpoint_lines.py`,
  `accim/sim/ems/setast.py`, `accim/sim/generation.py`, `accim/sim/accis.py`, `accim/utils/ems_code.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `README.md`, `tests/core/test_jpn_aqilah2025.py`
  (new) and four updated tests, the golden master (7 files and its README), [[../docs/source/4_detailed use.md]],
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§17), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]],
  [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — JPN Aqilah 2025 is the built-in comfort standard 23, defined by its data, with the running mean of EnergyPlus (B4)|the decision]].
  Changing the literal `SET_VST` would have changed every output IDF in mixed mode, so the branches of 23 go at the end
  of the chains, as those of B3. The running mean and the way to configure the static setpoints wait for the author
  ([[questions.md]], [[../TODO.md]]).
- **Validation**: 13 new tests; EnergyPlus 25.1: a week of January (check 4, 0 mismatches; the static setpoint at the
  first timestep), and three models with the EMS and API backends (identical); the golden master (only additions in
  the 7 in-memory configurations); the whole suite; the documentation build.
- **Next step**: C2.

## 2026-11-09 — B3: comfort standards defined by their data (branch `v1.2.0`, on the server)

- **Objective**: B3, after B2, in the order of the author (with decisions D1 and D11).
- **Affected files**: `accim/sim/standards.py`, `accim/sim/ems/standard_lines.py` (new),
  `accim/sim/ems/program_lines.py`, `accim/sim/ems/programs.py`, `accim/sim/ems/outdoor_metric.py`,
  `accim/sim/ems/inputs.py`, `accim/sim/accis.py`, `accim/sim/generation.py`, `accim/sim/__init__.py`,
  `accim/sim/preview.py`, `accim/utils/ems_code.py`, `accim/utils/verification.py`,
  `accim/parametric_and_optimisation/` (`main.py`, `patches.py`, `funcs_for_besos/param_accis.py`), `accim/gui/`
  (`app.py`, `forms.py`, `tasks.py`), `setup.py`, `accim/sample_files/comfort_standards/` (new),
  `accim/sample_files/jupyter_notebooks/comfort_standards_registry/` (new), `docs/prepare_howto_notebooks.py`, the
  docs (4.2.5 and its references, the How-to page, `index.rst`, `api/accim.sim.ems.rst`), the tests,
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§16), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]],
  [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — Comfort standards defined by their data are registered for the session, and their EMS code is added at the end of the chains of the built-in ones (B3)|the decision]].
  The Erl interpreter of accim rejected `PMOT*(-0.2)` ("Minus sign used on the right side of multiplication sign", as
  EnergyPlus), so negative slopes are written with the intercept first. The workers of the parallel simulations are
  new processes without the registry, so they receive the definitions. The Qatar example waits for its data
  ([[questions.md]], [[../TODO.md]]).
- **Validation**: the new tests (core, parametric and GUI); EnergyPlus 25.1: a week of April (check 4, 0 mismatches,
  also `Tout_metric`), a year in the How-to notebook (0 mismatches in 8760 hours), and three models with the EMS and
  API backends (identical); the whole suite; the documentation build.
- **Next step**: B4.

## 2026-11-09 — B2: several regimes of the custom model (branch `v1.2.0`, on the server)

- **Objective**: B2, after D1, in the order of the author (with decision D6).
- **Affected files**: `accim/sim/arguments.py`, `accim/sim/ems/custom_regimes.py` (new),
  `accim/sim/ems/program_lines.py`, `accim/sim/ems/outdoor_metric.py`, `accim/sim/accis.py`, `accim/sim/__init__.py`,
  `accim/sim/preview.py`, `accim/utils/ems_code.py`, `accim/utils/verification.py`,
  `accim/data/postprocessing/main.py`, `accim/parametric_and_optimisation/` (`params_dicts.py`, `parameters.py`,
  `main.py`, `funcs_for_besos/param_accis.py`), `accim/gui/forms.py`, `accim/gui/app.py`,
  `tests/core/test_custom_regimes.py` (new), `tests/parametric_and_optimisation/test_custom_regime_parameters.py`
  (new), `tests/core/test_gui.py`, [[../docs/source/4_detailed use.md]] (4.2.4 and its references),
  `docs/source/parametric_and_optimisation.rst`, `docs/source/api/accim.sim.ems.rst`, [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]] (§15), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — The custom model has several regimes, selected in each timestep by a program of each zone (B2)|the decision]].
  The program writes the inputs of the custom model, not ACSTall/ACSToffset (SetAppLimits and ApplyCAT would overwrite
  them); eppy drops the comment lines of the EMS programs when it reads an IDF, so the regimes are read back from the
  Erl lines. The outdoor metric of each regime waits for the author ([[questions.md]], [[../TODO.md]]).
- **Validation**: 20 + 4 new tests and 2 of the GUI; EnergyPlus 25.1: a week of April with three regimes (check 4 of
  `verify_accim_simulation`, 0 mismatches), a week of June with 'hvac_off' in mixed mode (the regime follows the coils
  of the previous timestep, and the setpoints those of the regime), and the EMS and API backends identical; the whole
  suite; the documentation build.
- **Next step**: B3.

## 2026-11-09 — D1: the indicators of the long-term thermal discomfort (branch `v1.2.0`, on the server)

- **Objective**: D1, after C1, in the order of the author (with decision D8).
- **Affected files**: `accim/data/postprocessing/long_term_discomfort.py` (new), `accim/data/postprocessing/main.py`,
  `accim/gui/forms.py`, `accim/gui/app.py`, `tests/core/test_long_term_discomfort.py` (new), `tests/core/test_gui.py`,
  [[../docs/source/4_detailed use.md]] (4.7.4, 4.10), `docs/source/api/accim.data.postprocessing.rst`,
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§14), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]],
  [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — The indicators of the long-term discomfort are functions of a module of their own, and Table gives those of the temperature on request (D1)|the decision]].
  Annex D and Table E.1 of CEN/TR 16798-2 and formula (5) of ISO 7730:2025 checked in the documents. `Table` with
  timestep CSV files and `standard_outputs=True` drops all the outputs (in [[../TODO.md]]). Three details decided
  provisionally in [[questions.md]].
- **Validation**: 9 new tests and 2 of the GUI; the indicators of a timestep table equal to a direct calculation from
  the CSV file of a simulation of B5; the whole suite; the documentation build.
- **Next step**: B2.

## 2026-11-09 — C1: the parameters of the occupants, the new indices and the custom model (branch `v1.2.0`, on the server)

- **Objective**: C1, after B5, in the order of the author (with the adjustment of the brief: `clothing_insulation` and
  `activity_level` instead of `clo` and `met`).
- **Affected files**: `accim/constants.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_apmv.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`,
  `accim/parametric_and_optimisation/params_dicts.py`, `accim/parametric_and_optimisation/parameters.py`,
  `accim/parametric_and_optimisation/main.py`, `accim/gui/forms.py`,
  `tests/parametric_and_optimisation/test_pmv_and_metric_parameters.py` (new),
  `tests/parametric_and_optimisation/test_epmv_parameters.py`, `tests/parametric_and_optimisation/test_legacy_names.py`,
  `docs/source/parametric_and_optimisation.rst`, [[../docs/source/4_detailed use.md]] (4.2.2, 4.8),
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§13), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]],
  [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — The parametric module varies the inputs of the PMV and the outdoor metric of the custom model (C1)|the decision]].
  The ranges of ISO 7730:2025 §4 and the body surface area of 1.8 m² checked in the standard and in the Engineering
  Reference of EnergyPlus 25.2 (§19.1). Applying `custom_alpha` before `custom_outdoor_metric` in a sample lost the
  alpha (the inputs were removed while the metric was 'pmot'): the modifiers keep them. The factory of the regimes of
  B2 waits for B2 (in [[../TODO.md]]). Four details decided provisionally in [[questions.md]].
- **Validation**: 8 new tests (a two-point design of `clothing_insulation` with besos, without simulating); the
  whole suite; the documentation build.
- **Next step**: D1.

## 2026-11-09 — B5: the floor and ceiling of the setpoints, and the hours below some temperatures (branch `v1.2.0`, on the server)

- **Objective**: B5, after B1, in the order of the author (with decision D5).
- **Affected files**: `accim/sim/ems/setpoint_limits.py` (new), `accim/constants.py`, `accim/sim/ems/inputs.py`,
  `accim/sim/ems/programs.py`, `accim/sim/generation.py`, `accim/sim/accis.py`, `accim/sim/preview.py`,
  `accim/utils/ems_code.py`, `accim/utils/verification.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `accim/parametric_and_optimisation/parameters.py`,
  `accim/parametric_and_optimisation/params_dicts.py`, `accim/gui/forms.py`, `accim/gui/app.py`,
  `tests/core/test_setpoint_limits.py` (new), `tests/core/test_gui.py`,
  `tests/parametric_and_optimisation/test_setpoint_limit_parameters.py` (new),
  `tests/parametric_and_optimisation/test_legacy_names.py`, [[../docs/source/4_detailed use.md]] (4.2, 4.2.1, 4.2.3,
  4.3, 4.6.1, 4.10), `docs/source/api/accim.sim.ems.rst`, `docs/source/parametric_and_optimisation.rst`,
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§12), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]],
  [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — The setpoints of the ACCIS can have a floor and a ceiling, and the zones count the occupied hours below some temperatures (B5)|the decision]].
  Table B.2 and clause B.2.2 checked in UNE-EN 16798-1:2020. A program of each zone after SetAST that bounds the
  setpoints and rounds them again gives the setpoints of the lines of v03 (checked with the interpreter). The
  counters read the occupants of the timestep and the operative temperature of the previous one (checked with
  EnergyPlus 25.1). With a run period from 8 January, the PMOT of `energyplus_running_means` (E1) is 0.142361 °C above
  that of EnergyPlus (in [[../TODO.md]]). Four details decided provisionally in [[questions.md]].
- **Validation**: 20 new tests (three with EnergyPlus 25.1), 2 of the parametric module and 2 of the GUI; two weeks of
  EnergyPlus 25.1 at timestep frequency without mismatches in checks 4 and 5; `run_ep` with both backends, identical;
  a screenshot of the frame; the whole suite; the documentation build.
- **Next step**: C1.

## 2026-11-09 — B1: the outdoor metric of the custom model (branch `v1.2.0`, on the server)

- **Objective**: B1, after A3, in the order of the author (with decisions D3 and D7).
- **Affected files**: `accim/sim/ems/outdoor_metric.py` (new), `accim/sim/ems/program_lines.py`,
  `accim/sim/ems/setast.py`, `accim/sim/ems/programs.py`, `accim/sim/ems/inputs.py`, `accim/sim/generation.py`,
  `accim/sim/accis.py`, `accim/sim/preview.py`, `accim/utils/ems_code.py`, `accim/utils/verification.py`,
  `accim/data/postprocessing/main.py`, `accim/gui/forms.py`, `accim/gui/app.py`,
  `tests/core/test_outdoor_metric.py` (new), `tests/core/test_gui.py`, [[../docs/source/4_detailed use.md]] (4.2.2,
  4.3.1, 4.6.1, 4.10), `docs/source/api/accim.sim.ems.rst`, [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]]
  (§11), [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — The custom model calculates its outdoor metric in Erl, only where a zone needs it (B1)|the decision]].
  The first simulations found that the built-in variable `TimeStepsPerHour` reads 0 at BeginTimestepBeforePredictor
  in EnergyPlus 25.1 (the hourly values were never added; the interpreter of `compute_setpoints` had hidden it, since
  it set the value), and that the running means are not initialised without the EPW (EnergyPlus stopped: a variable
  used before it was set); the end of the hour is `Minute > 59.5`, and `InitOutdoorMetric` sets them to 0.
  `read_eso_using_readvarseso` keeps the last 8760 rows of long outputs (in [[../TODO.md]]). Five details decided
  provisionally in [[questions.md]].
- **Validation**: 34 new tests (two with EnergyPlus 25.1) and 2 of the GUI; five simulations of EnergyPlus 25.1 at
  timestep frequency (every metric, with and without the EPW, mixed mode) without mismatches in check 4; `run_ep` with
  both backends, identical; a screenshot of the frame; the whole suite; the documentation build.
- **Next step**: B5.

## 2026-11-09 — A3: the catalogue of adaptive coefficients of the aPMV and pmv_sign (branch `v1.2.0`, on the server)

- **Objective**: A3, after E2, in the order of the author (with decision D4).
- **Affected files**: `accim/constants.py`, `accim/sim/pmv_index.py`, `accim/sim/apmv.py`, `accim/gui/forms.py`,
  `accim/gui/app.py`, `tests/core/test_apmv_coefficients.py` (new), `tests/core/test_gui.py`,
  [[../docs/source/4_detailed use.md]] (4.8), [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§10),
  [[../DEVLOG.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — The aPMV takes the adaptive coefficients of a catalogue, and with pmv_sign the coefficient of the side of the PMV (A3)|the decision]].
  With 'pmv_sign', the λ of the sign of the current PMV would make the PMV setpoints of the thermostats jump when the
  PMV changes sign, so each setpoint is converted with the λ of its side; that, and the keys that fill one
  coefficient only, are decided provisionally in [[questions.md]].
- **Validation**: 6 new tests (one with both backends of EnergyPlus 25.1) and those of the GUI; `run_ep` with both
  backends, identical; a screenshot of the tab; the whole suite; the documentation build.
- **Next step**: B1.

## 2026-11-09 — E2: `verify_accim_simulation` checks what the EMS calculates (branch `v1.2.0`, on the server)

- **Objective**: E2, after E1, in the order of the author.
- **Affected files**: `accim/utils/verification.py`, `accim/sim/preview.py`, `tests/core/test_verification.py` (new),
  [[../docs/source/4_detailed use.md]] (4.6.1), [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§9),
  [[../TODO.md]], [[../DEVLOG.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — verify_accim_simulation checks the indices of the PMV with the outputs at timestep frequency, and every comfort standard against compute_setpoints (E2)|the decision]].
  The EMS reads the PMV of the previous timestep and the occupants of the current one; the outputs follow the
  formulas within 1e-16 at timestep frequency, not hourly. The 5.5–6.1 % of the brief is decided provisionally in
  [[questions.md]]. Check 1 skips the zones whose names have ':' (pre-existing, in [[../TODO.md]]).
- **Validation**: 12 new tests, two with simulations of EnergyPlus 25.1; the whole suite; the documentation build.
- **Next step**: A3.

## 2026-11-09 — E1: the setpoints of the ACCIS without EnergyPlus (branch `v1.2.0`, on the server)

- **Objective**: E1, the first proposal of the list of the author for this session (the brief
  `notes/COPILOT_BRIEF_v1.2.0_v01.md`, decisions D1-D12), after D2.
- **Affected files**: `accim/sim/preview.py` (new), `accim/utils/ems_code.py`, `accim/utils/__init__.py`,
  `accim/sim/__init__.py`, `tests/core/test_preview.py` (new), [[../docs/source/4_detailed use.md]] (4.3.1),
  `docs/source/api/accim.sim.rst`, [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§8), [[../TODO.md]],
  [[../DEVLOG.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — compute_setpoints runs the setpoint programs of the output IDFs with the running means of EnergyPlus, start-up transient included (E1)|the decision]].
  EnergyPlus starts the running mean of CEN 15251 without normalising equation 19.82 (v03 says there is no start-up
  transient), takes the daily means of the simulated days from the first timestep of each hour, and its EMS reads the
  running means of the previous day at the first timestep of each day; `compute_setpoints` reproduces it to machine
  precision. Two possible errors of comfort standards 9 and 10, left in [[../TODO.md]] for the author; the first days
  of `outdoor_metrics`, decided provisionally in [[questions.md]].
- **Validation**: 30 new tests, two of them with simulations of EnergyPlus 25.1; the whole suite; the documentation
  build.
- **Next step**: E2.

## 2026-11-09 — D2: `Table` with the simulations of the setpoints based on the PMV (branch `v1.2.0`, on the server)

- **Objective**: D2 of the proposals (v02 and v03), included in 1.2.0 by the author; then the session plan of the
  author (brief `notes/COPILOT_BRIEF_v1.2.0_v01.md`, decisions D1-D12), in which D2 comes after E1: D2 was finished
  first because it was in progress.
- **Affected files**: `accim/data/postprocessing/main.py`, `accim/data/postprocessing/pmv_index_columns.py` (new),
  `accim/sim/pmv_index.py`, `tests/core/test_table_pmv_index.py` (new), [[../docs/source/4_detailed use.md]] (4.7.3),
  [[../CHANGELOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (§7), [[../TODO.md]], [[../DEVLOG.md]], [[decisions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — Table reads the CSV files of the simulations of any IDF and names the outputs of the setpoints based on the PMV after their zones, with names that do not contain each other (D2)|the decision]].
  `Table` could not read the CSV files of these simulations, added up their indices and setpoints over time and gave
  infinite totals per m2; v03 of the proposals was written on the code of 1.1.0, so its names of the outputs of A1
  differ from those of the code, which are used.
- **Validation**: 29 new tests; two simulations of 3 days with EnergyPlus 25.1; 1490 passed and 1 skipped; the
  documentation build with the same warnings.
- **Next step**: E1, and the rest of the session plan.

## 2026-11-09 — The answers of the author: A5 committed, the conventions of TODO.md, and D2, E2 and E1 for 1.2.0

- **Objective**: The author answered the five questions: commit and push the work to `v1.2.0`, apply the two
  proposals of [[../TODO.md]] (priorities and format of the references), do E1 and then the last part of A5, and
  include D2 and E2 in 1.2.0; he installed EnergyPlus 26.2 (`C:\EnergyPlusV26-2-0`).
- **Affected files**: [[../TODO.md]], [[../DEVLOG.md]], [[../ROADMAP.md]], [[decisions.md]], `tests/README.md`.
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — The priorities of TODO.md and the format of the references to issues and pull requests|the decision]].
  GitHub names the repository of EnergyPlus `NatLabRockies/EnergyPlus` (`NREL/EnergyPlus` redirects to it); the pull
  requests 11409 ("Catch EMS variables initialized after reference") and 11551 (its follow-up) were read there.
- **Validation**: with the installed EnergyPlus 26.2, the golden master and `tests/core/test_energyplus_versions.py`:
  86 passed and 1 skipped (EnergyPlus 26.1, not installed); A5 committed (`6a6267d`) and pushed.
- **Next step**: D2, E2, E1 and the clothing insulation as a function of the outdoor temperature (A5).

## 2026-11-09 — `set_clothing_method` (A5) with the option of the author; the sources of the dynamic clothing model

- **Objective**: The answer of the author to the open question ("Opción (b)"), and the articles that the proposals
  lacked, in `D:\DSG\Otros articulos pendientes` and `D:\DSG\Mendeley library` (on the server).
- **Affected files**: `accim/sim/people.py`, `tests/core/test_pmv_input_parameters.py`,
  `tests/core/test_people_instance.py`, [[../docs/source/4_detailed use.md]] (4.8), [[../CHANGELOG.md]],
  [[../CAMBIOS_CODIGO_v1.2.0.md]], [[../TODO.md]], [[../DEVLOG.md]], [[decisions.md]], [[questions.md]],
  [[PROPUESTAS_MEJORAS_post_1.1.0_v02.md]] (§9.2).
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — The schedule of set_clothing_method is the clothing insulation schedule, and CalculationMethodSchedule has its own argument|the decision]].
  The equations of the dynamic model are those of Schiavon and Lee (2013, equation 10) and ASHRAE 55-2020
  (Figure 5-1), which accepts the model in mechanically conditioned buildings.
- **Validation**: 1451 passed and 11 skipped (EnergyPlus 26.x); the documentation build with the same 59 lines of
  warnings.
- **Next step**: the tasks of [[../TODO.md]] that need the author.

## 2026-11-09 — The open points of `CAMBIOS_CODIGO_v1.2.0.md` (branch `v1.2.0`, on the server)

- **Objective**: The request of the author: "continúa con lo que puedas hacer del documento
  CAMBIOS_CODIGO_v1.2.0.md": the tests with EnergyPlus 26.x, the calling point of the metabolic correction "sin
  probarlo" and the cause of the differences between the backends, not looked for.
- **Affected files**: `tests/core/test_energyplus_versions.py`, [[../CAMBIOS_CODIGO_v1.2.0.md]] (§1, §2, §3, §5),
  [[../TODO.md]], [[../DEVLOG.md]], [[questions.md]].
- **Finding or decision**: EnergyPlus 26.1 and 26.2 can be tested without installing them: the zip files of NREL,
  linked with directory junctions at the default folders (`ACCIM_ENERGYPLUS_DIR` is not enough for besos and four
  tests). The correction before the internal gains makes them follow it in the same timestep, but delays the season
  one timestep, with negligible differences in a year: it stays. The backends start to differ in the HVAC or zone air
  solution of the warm-up, not in the EMS, the PMV or the comfort thermostat. Details in [[../DEVLOG.md]]; the
  question of `set_clothing_method`, in [[questions.md]].
- **Validation**: `tests/core` and `tests/parametric_and_optimisation` with EnergyPlus 26.x linked: 1448 passed, no
  skips (the junctions and the copies removed afterwards).
- **Next step**: the answers of the author ([[questions.md]], [[../TODO.md]]).

## 2026-11-09 — The pending tasks of `TODO.md` and A5 (branch `v1.2.0`, on the server); the standards checked

- **Objective**: The requests of the author: "quiero que actualices accim a la rama v1.2.0" (the server, `D:\DSG\accim`,
  had a shallow clone of July at 0.7.8), "vamos a trabajar en las tareas pendientes; mira las del TODO.md; cuando
  termines, vamos a continuar con las tareas de los cambios de la v1.2.0 ... no quiero que te inventes nada", and the
  standards that the proposals lacked, in `D:\DSG\Normativas` (EN 16798-1, CEN/TR 16798-2 and ISO 7730:2025).
- **Affected files**: `accim/sim/apmv.py`, `tests/core/test_pmv_input_parameters.py` (new),
  `tests/core/test_people_instance.py`, the ePMV notebook and its page (new), `docs/source/index.rst`,
  `2_installation.md`, `3_quick tutorial.md`, [[../docs/source/4_detailed use.md]] (4.8, 4.8.1), [[../docs/README.md]]
  (§2, §7), [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]], [[../TODO.md]], [[decisions.md]],
  [[PROPUESTAS_MEJORAS_post_1.1.0_v02.md]] (§9.2).
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — The activity level and the clothing insulation take values by season in set_pmv_input_parameters, with the cooling season of the setpoints, and 'dynamic_ashrae55' sets the dynamic clothing model of EnergyPlus|the decision]].
  Read the Docs already had `v1.1.0` active. ISO 7730:2025 names I to IV the categories (A to C in 2005), and the
  approximation of the metabolic correction holds with the PMV program of its Annex D (details in [[../DEVLOG.md]]).
  On the server, `py` is Python 3.14 (accim in editable mode) and `python` is Python 3.10 (accim 0.7.8); EnergyPlus 9.4,
  9.6, 25.1 and 25.2 are installed (not 26.x), and pandoc is not (the documentation build used a portable copy).
- **Validation**: `tests/core` and `tests/parametric_and_optimisation`: 1437 passed, 10 skipped (EnergyPlus 26.x);
  the notebook run twice (the same results); the documentation build, with the same 59 lines of warnings as `HEAD`.
- **Next step**: the tests with EnergyPlus 26.x and the two parts of A5 not done ([[../TODO.md]]).

## 2026-11-09 — A1: the ePMV setpoints (branch `v1.2.0`)

- **Objective**: The request of the author: go on with the work of the previous session, "termines el A1 y el A5 lo
  dejes pendiente"; the How-to notebook of the ePMV "no lo ejecutes; déjalo como tarea pendiente".
- **Affected files**: `accim/sim/pmv_index.py`, `accim/sim/apmv.py`, `accim/constants.py`, the parametric module
  (`param_apmv.py`, `params_dicts.py`, `parameters.py`, `main.py`), the GUI (`forms.py`, `tasks.py`, `app.py`), the new
  folder `accim/sample_files/jupyter_notebooks/example_epmv_setpoints`, `docs/prepare_howto_notebooks.py`,
  `tests/core/test_epmv.py` (new), `tests/core/test_gui.py`, [[../docs/source/4_detailed use.md]] (4.8.1),
  `docs/source/parametric_and_optimisation.rst`, `docs/source/2_installation.md`, [[../README.md]],
  [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]], [[../TODO.md]], [[decisions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-09 — The ePMV applies the expectancy factor in the cooling season to the warm side only, and its metabolic correction uses the PMV of the previous timestep|the decision]].
  The heat gains of the occupants follow the corrected activity level one timestep later, and the correction converges
  to a slightly smaller reduction than that of Fanger and Toftum; both documented. The author's file of proposals has a
  v02 with the coefficients checked.
- **Validation**: 17 new tests of the ePMV (one with both backends), 6 of the GUI and 2 of the parametric module;
  simulations of the residential model; `tests/core` and `tests/parametric_and_optimisation`: 1421 passed and one test
  of the legacy names fixed (`expectancy_factor` has no name of accim 0.x); the documentation build (the same 59
  lines of warnings).
- **Next step**: run and export the notebook ([[../TODO.md]]); A5, pending.

## 2026-11-08 — A2: one engine for the setpoints based on indices derived from the PMV (branch `v1.2.0`)

- **Objective**: The request of the author: "vamos a añadir una serie de nuevas funcionalidades a accim; quiero que lo
  hagas en una nueva rama v1.2.0" (he first wrote v1.3.0, then "me refería a la v1.2.0"), those of his file
  `notes/PROPUESTAS_MEJORAS_post_1.1.0_v01.md` (not in git), "empezamos con el bloque A". He chose the P1 proposals
  (A2, A1 and A5, in this order), one commit for each pushed to GitHub, the ePMV of the proposal (the expectancy
  factor only in the cooling season and on the cooling setpoint) and its optional metabolic correction.
- **Affected files**: `accim/sim/pmv_index.py` (new), `accim/sim/apmv.py`, `accim/sim/__init__.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_apmv.py`, `tests/core/test_pmv_index.py` (new),
  [[../docs/source/4_detailed use.md]] (4.8, 4.9), `docs/source/api/accim.sim.rst`, [[../CHANGELOG.md]],
  [[../DEVLOG.md]], [[../CAMBIOS_CODIGO_v1.2.0.md]] (new), [[decisions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-08 — The setpoints based on indices derived from the PMV share one engine, with the Erl of each index in a registry|the decision]].
  The index of each zone is calculated from the PMV of the previous timestep. With the thermal comfort thermostats,
  the two backends give the same setpoints but results of EnergyPlus that differ by rounding (about 1e-10 °C), already
  with 1.1.0.
- **Validation**: the golden master (the aPMV unchanged); 8 new tests; `tests/core` and
  `tests/parametric_and_optimisation`: 1395 passed (one fixed: 'λ' in a printed text); the documentation build.
- **Next step**: A1, the ePMV setpoints.

## 2026-11-08 — Release 1.1.0 (PyPI, GitHub, Read the Docs)

- **Objective**: The request of the author: "quiero publicar en github, pypi, y actualizar readthedocs con la v1.1.0".
- **Affected files**: [[../CHANGELOG.md]] (the release commit `33f2cae8`), [[../TODO.md]], [[../DEVLOG.md]]; the branch
  `v1.1.0` deleted (local and GitHub), the tag `v1.1.0`, the GitHub release, PyPI and TestPyPI.
- **Finding or decision**: As §4 of [[../packaging/README.md]]. Deleting the branch `v1.1.0` before pushing the tag
  let Read the Docs give the tag the slug `v1.1.0`. The new version of Read the Docs is inactive, and only the author
  can activate it (his session): the one step left, in [[../TODO.md]]. The local `PYTHONPATH` has an empty entry (the
  current folder), so the tests of the installed wheels ran with `PYTHONPATH` empty.
- **Validation**: 1386 tests; the local wheels, TestPyPI and PyPI in new venvs (`pip check`, 133 sample files, and with
  the local wheels and PyPI a smoke test of the functions of 1.1.0 and one day of simulation with both backends:
  identical CSV files); the builds of `latest` and `master` passed, with the same 30 warnings, and `/en/latest/`
  shows 1.1.0 and the new tutorials. Details in [[../DEVLOG.md]].
- **Next step**: the author activates `v1.1.0` in Read the Docs ([[../TODO.md]]).

## 2026-11-08 — The tutorials show the functions of 1.1.0; the How-to pages generated again

- **Objective**: The request of the author: "quiero que los tutoriales (al menos, uno de ellos) muestren las nuevas
  funcionalidades que hemos implementado", before publishing 1.1.0 (the release has its own entry).
- **Affected files**: the source notebooks `using_addAccis`, `using_runEp` and `full_example_IBPSA` (in
  `accim/sample_files/jupyter_notebooks/`), their pages and that of `research_paper_case_study`,
  [[../docs/source/3_quick tutorial.md]] (3.1.3), [[../docs/source/4_detailed use.md]] (two labels),
  [[../README.md]], `docs/prepare_howto_notebooks.py`, `tests/core/test_docs_notebook_pages.py`, [[../docs/README.md]],
  [[../CHANGELOG.md]], [[../DEVLOG.md]].
- **Finding or decision**: *Using AddAccis()* shows `results_size`, the EMS code of the comfort standard of an output
  IDF only, `print_setpoint_ems_code()`/`get_setpoint_ems_code()` (new 2.3) and `modify_accis()` (new 2.4); *Using
  run_ep()* shows `estimate_results_size()` without and with simulation (23.3 and 21.9 MB; the files, 21.9 MB). The
  export of the How-to pages shortened a joined output of exactly 100 line breaks (an off-by-one between
  `_merge_streams` and `_clean_stream`), which hid the size and the confirmation of `AddAccis()`: fixed, with a test.
  The research paper case study changes slightly with 1.1.0 (Shimla, `Ind_Adap_MM`: 89.67 to 89.59 kWh/m2).
- **Validation**: the four notebooks ran without problems; the pages compared cell by cell with the previous ones;
  `test_docs_notebook_pages.py` (25 passed; the new test fails before the fix); the documentation build (the same 59
  lines of warnings); `tests/core` and `tests/parametric_and_optimisation`: 1386 passed.
- **Next step**: the release of 1.1.0 ([[../packaging/README.md]]).

## 2026-11-08 — The GUI reviewed against 1.1.0: the arguments of each zone, the EMS code, the size of the results

- **Objective**: The request of the author: review whether the GUI is up to date with the code ("no he visto ninguna
  opción para especificar la configuración de accis (comfort standard, etc) por zona"), working autonomously.
- **Affected files**: `accim/gui/forms.py`, `tasks.py` and `app.py`, `tests/core/test_gui.py`,
  [[../docs/source/4_detailed use.md]] (4.10), [[../README.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]],
  [[decisions.md]].
- **Finding or decision**: See
  [[decisions.md#2026-11-08 — The GUI gives fields for the arguments of each zone and asks for the confirmation of AddAccis after the estimated size|the decision]].
  The table of the zones existed, but at the end of the tab 1, out of view; the functions of 1.1.0 and some
  arguments were missing (the list is in [[../DEVLOG.md]]). Scripts that drive the window and run `run_ep` on Windows
  need `if __name__ == '__main__':`, since its processes re-run the main module (`accim-gui` and `python -m accim.gui`
  have it). ImageGrab only captures the desktop from the process of the agent: `PrintWindow` of the Win32 API renders
  the window.
- **Validation**: 109 tests of the GUI (24 new); screenshots of the tabs; a run through the window with EnergyPlus
  25.1 (zones, `AddAccis` with the confirmation after the estimate, the EMS code, the size of the results, `run_ep`,
  the hours, a parametric study with the eppy building), with no error; the documentation build.
- **Next step**: the review of the author (committed and pushed to `master` at his request).

## 2026-11-08 — `__version__` is 1.1.0 on `master` (in development); the stale editable installs of accim

- **Objective**: The requests of the author: open the GUI (the command `accim-gui` needed `pip install -e .`), then
  "hay que actualizar la versión a 1.1.0", only the number: `## [Unreleased]` of [[../CHANGELOG.md]] stays until the
  release, since the work on the GUI goes on.
- **Affected files**: `accim/__init__.py`, `tests/core/test_deprecation.py` (`test_version`),
  [[../docs/source/4_detailed use.md]] (the two headers of the transcriptions, §5 of [[../docs/README.md]]),
  [[../packaging/README.md]] (§4.2 names `test_version`), [[../DEVLOG.md]]; outside the repository, the editable
  install of accim in the local Python 3.14.
- **Finding or decision**: The other mentions of 1.0.0 are historical and stay. The local Python had three editable
  installs (0.7.6, 0.7.8 and, after `pip install -e .`, 1.0.0; pip reported `Successfully installed accim-0.7.6`)
  because the local `PYTHONPATH` ends with `;`: Python takes the empty entry as the current folder, which pip keeps in
  `sys.path` (it only removes `sys.path[0]`), so `pip install -e .` from the root of the repository took the
  `accim.egg-info` of the repository for the installed accim, and left the previous install in site-packages. The old
  ones were uninstalled, with the consent of the author, and accim was reinstalled from another folder
  (`pip install -e D:\Python\accim`), which replaced 1.0.0 with 1.1.0.
- **Validation**: `test_deprecation.py`, `test_addaccis_banner.py` and `test_session.py`: 36 passed;
  `importlib.metadata.version('accim')` and `accim.__version__`: 1.1.0; `accim-gui.exe` in the Scripts folder.
- **Next step**: the work on the GUI; at the release, only the CHANGELOG and the commit `Release v1.1.0` remain of
  §4.2 of [[../packaging/README.md]].

## 2026-11-08 — `v1.1.0` merged into `master` and pushed; the work goes on in `master`

- **Objective**: The requests of the author: move the changes of `v1.1.0` to `master` and push them; then commit this
  entry, push it and go on working in `master`.
- **Affected files**: none in the tree: `master`, local and on GitHub, moved from `73f958b5` (the log of the 1.0.0
  release) to `bb98ede5`, the commit of `v1.1.0`.
- **Finding or decision**: `master` was an ancestor of `v1.1.0` (12 commits behind), so it was fast-forwarded
  (`git fetch . v1.1.0:master`), with no merge commit, as `v1.0.0` on 2026-11-01. Unlike §4.8 of
  [[../packaging/README.md]], `master` was pushed before the release, because the author asked for it: `latest` (the
  default version of Read the Docs) and `master` now show the changes of 1.1.0, which is not on PyPI yet, under the
  title of 1.0.0 (`__version__`). Before the push, the Python files of `accim` were checked statically against Python
  3.9, that of Read the Docs (the local Python is 3.14, so the local build of the documentation cannot see it): syntax,
  `X | Y` evaluated at run time, f-strings of 3.12 and imports of 3.10+; nothing found.
- **Validation**: `git ls-remote origin`: `master` and `v1.1.0` at `bb98ede5`; the builds 35730336 (`latest`) and
  35730337 (`master`) of Read the Docs passed, with the same number of Sphinx warnings (30) as the previous builds and
  no failed import; the API reference of `latest` shows `estimate_results_size` and `print_setpoint_ems_code`.
- **Next step**: the work goes on in `master`, at the request of the author (`v1.1.0` stays, equal to `master` with
  this entry); at the release, delete the branch `v1.1.0` (local and on GitHub) before pushing the tag `v1.1.0` (§4.5
  of [[../packaging/README.md]]).

## 2026-11-08 — The size of the results of the simulations, before running them (branch `v1.1.0`)

- **Objective**: The request of the author: estimate the weight of the results of the simulations of `run_ep`, like
  the estimate of the parametric module, without simulation or, more exactly, with simulation, as the user chooses;
  and know it when the output IDFs are generated, to choose their outputs.
- **Affected files**: `accim/sim/results_size.py` (new), `accim/run/results_size.py` (new), `accim/run/__init__.py`,
  `accim/run/run.py`, `accim/sim/accis.py`; `tests/core/test_results_size.py` (new); [[../CHANGELOG.md]],
  [[../DEVLOG.md]], [[../docs/source/4_detailed use.md]] (4.1, 4.4, 4.6), [[../docs/source/9_migration_guide.md]],
  `docs/source/api/accim.run.rst` and `accim.sim.rst`, [[../CAMBIOS_CODIGO_v1.1.0.md]] (section 9), [[decisions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-08 — The size of the results is estimated from the outputs of the models, and AddAccis prints it before writing the output IDFs|the decision]].
  The ESO and CSV files are 90 to 95 % of the results, and their size is that of their values: about 30 MB for each
  simulation of a standard hourly output IDF of the sample model (25 GB for 140 output IDFs and 6 EPWs). The estimate
  without simulation counts the values that the outputs report, with the bytes measured in the files of EnergyPlus 25.1;
  `estimate_results_size(simulate=True)` simulates one IDF of each group with the same outputs, as `run_ep`.
- **Validation**: 16 simulations (9 of calibration, 7 of example files of EnergyPlus): within 10 % for the results of
  more than 5 MB; 10 new tests, one of them against a simulation; `tests/core` and `tests/parametric_and_optimisation`:
  1362 passed; the documentation build (the same warnings).
- **Next step**: committed and pushed to `v1.1.0` at the request of the author; his review.

## 2026-11-07 — The EMS code of the setpoints before adding the ACCIS, the How-to pages, and the indentation (branch `v1.1.0`)

- **Objective**: The requests of the author: a helper to read the EMS code of the setpoints before using accim
  (which setpoints apply, and what happens out of the applicability limits); the pending task of [[../TODO.md]] (the
  How-to pages that show EMS programs); and an example of the indentation of the EMS code of a generated IDF.
- **Affected files**: `accim/utils/ems_code.py` (new), `accim/utils/__init__.py`, `accim/sim/ems/setast.py`;
  `tests/core/test_ems_code.py` (new); the pages `full_example_IBPSA` and `using_apmv_setpoints` of
  `docs/source/jupyter_notebooks/`; [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../docs/source/4_detailed use.md]] (4.3),
  `docs/source/api/accim.utils.rst`, [[../CAMBIOS_CODIGO_v1.1.0.md]], [[../TODO.md]].
- **Finding or decision**: `accim.utils.print_setpoint_ems_code(comfort_standard, category, comfort_mode, ...)`
  prints the code of the output IDFs, built with the functions that write them, in the order in which it runs. The
  results of the full example of the How-to pages change slightly, only because of the design days of `vrf_mm`: run
  with the code of `a235b1c9`, they are those of the pages of 1.0.0. In an output IDF of `AddAccis`, the 34 programs
  are indented, and the same IDF without indentation only differs in spaces.
- **Validation**: 33 new tests; the pages compared with those of 1.0.0 (section 7.4 of [[../docs/README.md]]) and
  with a run of `a235b1c9`; the documentation build (the same warnings); `tests/core` and
  `tests/parametric_and_optimisation`: 1352 passed.
- **Next step**: committed and pushed to `v1.1.0` at the request of the author; his review.

## 2026-11-07 — The answers of the author: `vrf_mm` on the design days, and the EMS code of the comfort standards (branch `v1.1.0`)

- **Objective**: The answers of the author to the two open questions of [[questions.md]]: option (a) for the design
  days of `vrf_mm` (the rule of `ex_mm`) and option 1 for the EMS code of the comfort standards of each output IDF
  (implemented on 2026-11-06).
- **Affected files**: `accim/sim/ems/program_lines.py`, `accim/sim/ems/objects.py`, `accim/sim/build.py`,
  `accim/sim/hvac/existing.py`, `accim/sim/hvac/schedules.py`; `tests/core/test_existing_hvac_mixed_mode.py`,
  `tests/core/test_hour_counters.py`, the 12 golden files of `vrf_mm`; [[../CHANGELOG.md]], [[../DEVLOG.md]],
  [[../docs/source/4_detailed use.md]], [[../docs/source/9_migration_guide.md]], [[../CAMBIOS_CODIGO_v1.1.0.md]],
  [[decisions.md]], [[questions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-07 — Mixed mode air-conditions the zones on the design days with `vrf_mm` too|the decision]];
  that of 2026-11-06 on the EMS code is accepted, with no change. With the sample model (no occupants on its winter
  design day), `vrf_mm` sized the VRF systems for heating design loads of 0 (EnergyPlus warned); now 1.9 and 2.2 kW,
  and the cooling design loads, and so the VRF systems, are about 6 % lower (no pull-down after the hours without
  occupants).
- **Validation**: the Erl test of the design days and a new test of the sensor and the lines, with `ex_mm` and
  `vrf_mm` (both fail with `vrf_mm` without the change); golden master: only the 12 configurations of `vrf_mm` change,
  only with added lines; the sizing periods of the sample model with EnergyPlus 25.1, before and after;
  `tests/core` and `tests/parametric_and_optimisation`: 1317 passed.
- **Next step**: committed and pushed to `v1.1.0` at the request of the author; before the release, the How-to pages
  of [[../TODO.md]].

## 2026-11-07 — `ex_ac` and `ex_mm` with the example files of EnergyPlus (branch `v1.1.0`)

- **Objective**: The request of the author: test `ex_mm` and `ex_ac` with many IDFs with different HVAC systems, so
  that they work with any model whose original simulates, with scheduled or AirflowNetwork natural ventilation in
  `ex_mm`, and windows that open and close when needed in mixed mode; later, to reduce the number or the length of the
  simulations (the first campaign took hours).
- **Affected files**: `accim/sim/windows.py` (new), `accim/sim/model.py`, `accim/sim/hvac/existing.py`,
  `accim/sim/hvac/schedules.py`, `accim/sim/ems/objects.py`, `accim/sim/ems/program_lines.py`, `accim/sim/build.py`,
  `accim/sim/accis.py`, `accim/energyplus.py`; `tests/core/test_mixed_mode_windows.py` (new), `test_existing_hvac.py`,
  `test_existing_hvac_mixed_mode.py`, golden files (`ex_mm`, `b13`, `b15`, `b22`); [[../CHANGELOG.md]],
  [[../DEVLOG.md]], [[../docs/source/4_detailed use.md]], [[../docs/source/9_migration_guide.md]],
  `docs/source/api/accim.sim.rst`, [[../CAMBIOS_CODIGO_v1.1.0.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-07 — In mixed mode accim takes the whole control of the windows it opens, and `ex_mm` air-conditions the zones on the design days|the decision]].
  Besides the windows and the design days: accim replaced the EMS global and internal variables of the models (33
  example files stopped), the backup broke NodeLists and AirflowNetwork distribution models, `ZoneVentilation:DesignFlowRate`
  gave a `BadEPFieldError`, the VRF systems failed with the availability schedule, and `HVACTemplate` models kept their
  setpoints (now expanded by `AddAccis`). EnergyPlus 25.1 crashes with the Kiva examples with operative temperature
  control (not accim).
- **Validation**: baseline with the code before (618 example files, 4 variants); after the fixes, 170 selected models
  with 5-day periods (see [[../DEVLOG.md]]); new tests; the golden master changes only where expected (checked line by
  line); `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1314 passed.
- **Next step**: the review of the author; the open question on `vrf_mm` and the design days.

## 2026-11-06 — EMS programs: only the code of the comfort standards of each output IDF, and indented lines (branch `v1.1.0`)

- **Objective**: The questions of the author: could the EMS code of the generated IDFs be indented, to see where each block `if`-`elseif`-`else`-`endif` begins and ends, and what about adding only the EMS code of the comfort standards chosen instead of that of all of them. He was not available to choose, so the recommended option was implemented for his review ([[questions.md#2026-11-06 — Keep only the EMS code of the comfort standards of each output IDF of `AddAccis`?|the open question]]).
- **Affected files**: `accim/sim/ems/` (`programs.py`, `program_lines.py`, `setast.py`, `inputs.py`), `accim/sim/accis.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `tests/core/test_comfort_standard_code.py` (new) and three other tests, the 22 golden files of `AddAccis`, [[../CHANGELOG.md]], [[../docs/source/9_migration_guide.md]], [[../docs/source/4_detailed use.md]], [[../CAMBIOS_CODIGO_v1.1.0.md]], [[../DEVLOG.md]], [[../TODO.md]], the source notebook `full_example_IBPSA`.
- **Finding or decision**: See [[decisions.md#2026-11-06 — Each output IDF of `AddAccis` only has the EMS code of the comfort standards of its zones, and the EMS programs are indented|the decision]]. eppy removes the spaces at the beginning of the fields when it reads an IDF, so `AddAccis` and `modify_accis` indent the programs again; EnergyPlus ignores them. An output IDF of the sample model goes from 78 programs with 6851 lines (645 KB) to 34 with 1393 lines (357 KB); the comfort standard of an output IDF is then changed with `modify_accis` (or `modify_ComfStand`), which add its code.
- **Validation**: the Erl compiler gives the same variables with the code of each comfort standard as with that of all of them (every category and comfort mode); 424 output IDFs of the golden master checked object by object; identical EnergyPlus results for 19 pairs of output IDFs (9.4, 9.6, 25.1, 26.2); the test suites and the documentation build (see [[../DEVLOG.md]]).
- **Next step**: the review of the author; regenerate the How-to pages `full_example_IBPSA` and `using_apmv_setpoints` before the release ([[../TODO.md]]).

## 2026-11-06 — `accim.sim` restructured around eppy (branch `v1.1.0`)

- **Objective**: The request of the author: another restructuring of accim using eppy whenever possible, mainly in `accim.sim`, in a new branch `v1.1.0`, as easy and simple to understand as possible; then, understandable even if a bit slower, and eppy rather than besos whenever possible.
- **Affected files**: `accim/sim/` (`accis.py`, `generation.py`, `model.py`, `people.py`, `outputs.py`, `apmv.py`, `chile_funcs.py`, `ems/`, `hvac/`, `energyplus_api/idf.py` and `runner.py`; `idf_tools.py` removed), `accim/utils/` (`people.py`, `editing.py`, `verification.py`, `accim_args.py`), `accim/data/postprocessing/main.py`, `tools/compare_backends.py`, 20 test files (new `test_chile_funcs.py`) and 19 golden files; [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../CAMBIOS_CODIGO_v1.1.0.md]] (new), [[../docs/source/9_migration_guide.md]] (9.4), [[../docs/source/4_detailed use.md]], [[../docs/source/5_troubleshooting.md]], [[decisions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-06 — `accim.sim` reads, changes and writes the models with eppy, even where code of its own was faster|the decision]]. eppy reads the numeric fields as numbers (besos kept text): the output IDFs write some numbers in another way (same values, identical EnergyPlus results), and `str(value or '')` took a limit of 0 °C as an empty field (fixed). Saving each output IDF with eppy is about 18 times slower than the writer of 1.0.0 (`EpBunch.__repr__`): `AddAccis` with 140 output IDFs, about 6 s → 17 s.
- **Validation**: 1277 tests of `tests/core` and `tests/parametric_and_optimisation` and the 87 numbered tests of the parametric module passed; golden master: only number formatting changed in 19 configurations (2926 fields), checked field by field and with simulations; both backends of the API give identical CSV files; details in [[../DEVLOG.md]].
- **Next step**: the review of the author (committed and pushed to `v1.1.0` at his request); the release.

## 2026-11-03 — Release 1.0.0 (PyPI, GitHub, Read the Docs)

- **Objective**: The request of the author: publish 1.0.0 on PyPI, make the GitHub release, move the changes to `master` and push them, and make sure that the notebook pages of Read the Docs show the results of every cell.
- **Affected files**: `docs/prepare_parametric_notebooks.py`, the page of the parametric tutorial 10, `tests/core/test_docs_notebook_pages.py` (new), `docs/source/conf.py`, [[../CHANGELOG.md]], [[../docs/README.md]], [[../packaging/README.md]], [[../DEVLOG.md]], [[../TODO.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]].
- **Finding or decision**: The published page of tutorial 10 had two empty outputs (tqdm widgets, whose state the export drops): the export now leaves them out. The PDF of Read the Docs stopped at the value of `SETPOINT_LINES` (more than 200,000 characters in one line), and then Read the Docs published nothing: `conf.py` cuts long values, and, with the approval of the author, the tag `v1.0.0` was moved to that fix of the documentation (the package is unchanged). The branch `v1.0.0` was deleted before pushing the tag (same name: git and the slug of Read the Docs).
- **Validation**: 1273 tests; three clean installs (local wheels, TestPyPI, PyPI), two of them with simulations of the installed accim; the 23 notebook pages of `latest`, `master` and `v1.0.0` compared cell by cell with their notebooks; details in [[../DEVLOG.md]].
- **Next step**: none for the release.

## 2026-11-03 — Sessions saved in a pickle file and a readable JSON file

- **Objective**: The request of the author: save a pickle file that resumes the session of the classic workflow (as in the notebook of the research paper case study), as the parametric module does, also in the GUI, and a JSON file that people can read; he chose `Table.save`/`Table.load` and `save_session`/`load_session`, and in the GUI the whole session plus opening tables saved in Python.
- **Affected files**: `accim/utils/session.py` (new), `accim/utils/__init__.py`, `accim/data/postprocessing/main.py` (`Table`), `accim/gui/` (`app.py`, `tasks.py`, `__init__.py`), `tests/core/test_session.py` (new), `tests/core/test_gui.py`, the notebook of the research paper case study and its page; [[../docs/source/4_detailed use.md]] (4.7.2, 4.10), [[../README.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]], [[decisions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-03 — Tables and sessions are saved in a pickle file, to resume them, and a JSON file, to read them|the decision]]: the pickle file resumes the session and is written first; the JSON file is only for reading, and shows at most 1000 rows of each table (`json_max_rows`), since the review found that the JSON of whole hourly tables cost seconds to minutes and hundreds of MB. The review also found that `format_table` recorded its arguments before its checks, and that the GUI resolved relative paths twice: both fixed.
- **Validation**: 14 new tests of the sessions and 9 of the GUI; a GUI session reopened in a new window; the notebook ran end to end (2007 s) and its page was regenerated, with only the expected differences; 1249 tests of `tests/core` and `tests/parametric_and_optimisation` passed, and the documentation builds without new warnings; details in [[../DEVLOG.md]].
- **Next step**: the review of the author; the release ([[../TODO.md]]).

## 2026-11-03 — The answers to the P2 items, EnergyPlus 26.1, and the EMS of 0.8.2 against 1.0.0

- **Objective**: Apply the answers of the author to the five P2 items of [[../TODO.md]] (radiant systems with a True/False argument, the `existing_hvac_*` arguments in the GUI, ESP CTE in the full sets, his correction of CHN Yang, EnergyPlus 26.1), and show him an output IDF to see whether the EMS code changed since 0.x.
- **Affected files**: `accim/sim/hvac/existing.py`, `model.py`, `build.py`, `accis.py`, `ems/setpoint_lines.py` (the author), `accim/parametric_and_optimisation/main.py`, `funcs_for_besos/param_accis.py`, `accim/gui/` (`forms.py`, `app.py`, `tasks.py`); tests (`test_existing_hvac.py`, `test_setast_chn_yang.py` (new), `test_gui.py`, `test_energyplus_versions.py`, `_golden.py`, `test_golden_master.py`, all the golden files, `test_param_accis_filter.py`); [[../docs/source/4_detailed use.md]], [[../docs/source/9_migration_guide.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]], [[decisions.md]].
- **Finding or decision**: Four decisions of 2026-11-03 in [[decisions.md]] (radiant setpoints, the GUI, ESP CTE rows, CHN Yang). The cooling panels follow the thermostat (`ZoneTotalLoad`), since their operative temperature control gave plant flow errors. The stop of the custom model without `InitASTvariables` comes with EnergyPlus 26.2, not 26.1 (contrary to the notes of 0.8.2). The EMS of 1.0.0 is restructured (per-zone `RunACCIS_<zone>` and `SetInputData_<zone>`, 5 calling managers instead of 29) with the same results as 0.8.2 except the corrected hour counters.
- **Validation**: year simulations of six radiant example files; the 26.1 campaign (14 simulations per version: identical sums to 25.2, both backends identical, a parametric study); the 0.8.2 comparison (86/96 and 90/100 identical columns); the test suites; details in [[../DEVLOG.md]].
- **Next step**: the review of the author (committed and pushed to `v1.0.0` at his request); the release ([[../TODO.md]]).

## 2026-11-02 — The existing HVAC systems keep the operative temperature between the setpoints

- **Objective**: The question of the author: with existing HVAC systems the operative temperature exceeded the setpoints in some models (he used the VRF systems instead); can the existing equipment keep it between them (`ex_mm`)? Then: investigate the HVAC systems themselves (capacity, outdoor temperature limits), for any IDF, with arguments that simulate the model as it is when they are off.
- **Affected files**: `accim/sim/hvac/existing.py`, `accim/sim/hvac/schedules.py` (new), `vrf.py`, `build.py`, `accis.py`, `outputs.py`, `model.py`, `accim/parametric_and_optimisation/main.py`; `tests/core/test_existing_hvac.py` (new), the golden master (`b10`, `b11`, `s04`, new `b21`, `b22`); [[../docs/source/4_detailed use.md]] (4.1.1), [[../docs/source/9_migration_guide.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]], [[decisions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-02 — The existing HVAC systems keep the operative temperature between the setpoints with arguments `existing_hvac_*`|the decision]]: the main cause was air temperature control (the VRF systems control the operative temperature); also the thermostats with several controls (EnergyPlus examples: setpoints not applied, EnergyPlus stopped), the availability, the outdoor temperature limits and the HVAC system itself (capacity, controls, no cooling equipment), which only a backup ideal loads system covers for any system.
- **Validation**: year simulations in Seville of the four sample models and `5ZoneAirCooled` (OSM office: 53–77 % → 86–93 % → 100 %); 21 new tests; all the tests of `tests/core` and `tests/parametric_and_optimisation` passed; golden master: only the OSM office changes, `b21` (`False`) equals the former `b11`; details in [[../DEVLOG.md]].
- **Next step**: the review of the author; the radiant systems and the GUI ([[../TODO.md]]).

## 2026-11-02 — The findings of the branch reviews, fixed

- **Objective**: Continue, without answers of the author, with the P2 items of [[../TODO.md]] that need no decision: the findings of the branch reviews ([[branch-reviews.md]], 1.4), the block means of `Table` and `keep_input` in the parametric notebooks.
- **Affected files**: `accim/data/` (`postprocessing/main.py`, `postprocessing/utils.py`, `preprocessing.py`, `morphing.py`), `accim/run/run.py`, `accim/utils/` (`editing.py`, `workspace.py`, `accim_args.py`, `verification.py`), `accim/sim/` (`prompts.py`, `accis.py`, `apmv.py`), `accim/parametric_and_optimisation/main.py`, ten notebooks and their pages, 17 test files (four new); [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]], [[branch-reviews.md]].
- **Finding or decision**: Two of them lost data (`rename_epw_files` deleted the EPWs excluded from the renaming; `WorkspaceArtifactCleaner` removed the empty folders of the user), one ran code of the IDF (`eval` in `get_accim_args`) and one read models with the IDD of another version (`load_idf('auto')`). The relative comparisons of `wrangled_table` stay fractions (their columns are named after the formula): the documentation was corrected instead. Found on the way: messages that cp1252 cannot write stopped the scripts with their output redirected to a file.
- **Validation**: every new test fails with the code before; 1160 tests passed; the golden master is unchanged; the GUI workflow with real simulations again; details in [[../DEVLOG.md]].
- **Next step**: the release of 1.0.0 ([[../TODO.md]]).

## 2026-11-02 — Seven tabs in the GUI

- **Objective**: The answer of the author on the GUI: keep tkinter and add tabs for more steps.
- **Affected files**: `accim/gui/` (`forms.py`, `tasks.py` (new), `app.py`, `__init__.py`), `accim/data/postprocessing/main.py` (`Table.generate_fig_data`), `tests/core/test_gui.py`, `tests/core/test_table_figures.py` (new); [[../docs/source/4_detailed use.md]] (4.10), [[../README.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]], [[decisions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-02 — The GUI keeps tkinter and gets tabs for more steps|the decision]]: the arguments of some zones, the aPMV setpoints, the renaming of the EPWs, `Table` and its figures, and a basic parametric study. Running the tabs with real simulations found that the figures of `Table` failed with run period tables (fixed in `Table`), needed colours and asked whether to rename the rows and columns (the GUI answers no); the test with a fake `Table` had missed them.
- **Validation**: 72 GUI tests and 5 figure tests with real `Table`s; the whole workflow through the window with real simulations (all seven tabs, no error); details in [[../DEVLOG.md]].
- **Next step**: the release of 1.0.0 ([[../TODO.md]]).

## 2026-11-02 — Descriptive names of the arguments in the whole package

- **Objective**: The answer of the author on the review of the names: the suggested names (option a), also for the arguments and parameters of the parametric module.
- **Affected files**: `accim/sim/`, `accim/run/run.py`, `accim/parametric_and_optimisation/`, `accim/_deprecation.py`, the sample scripts and notebooks, the tests (new `tests/parametric_and_optimisation/test_legacy_names.py`); [[../docs/source/9_migration_guide.md]], [[../docs/source/4_detailed use.md]], [[../docs/source/parametric_and_optimisation.rst]], the executed notebooks, [[../README.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-02 — The arguments and parameters have descriptive names, the same in the whole package|the decision]]: only the names of 0.x stay as deprecated aliases (arguments, attributes, parameters and saved results); the EMS variables, the tags of the output IDFs and the columns of `Table` keep their names.
- **Validation**: 1115 tests passed; the golden master is unchanged; 21 example notebooks run again without errors or deprecation warnings of accim.
- **Next step**: the GUI tabs (entry above).

## 2026-11-02 — The branch `claude/admiring-cori-fe6c57`: its check ported, the branch deleted

- **Objective**: The open question on that branch, for which the author asked for the recommended option.
- **Affected files**: `packaging/release.py`, [[../packaging/README.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-02 — The check of `claude/admiring-cori-fe6c57` is ported to `v1.0.0`, and the branch is deleted|the decision]]: only the check of `release.py`, the guide and the CHANGELOG entry were missing in `v1.0.0`; the branch is kept in a git bundle and was deleted with its worktree.
- **Validation**: a wheel of `v1.0.0` passes the check, and a copy with a `tests` package fails it.
- **Next step**: the other two answers of the author (the names of the arguments, the scope of the GUI).

## 2026-11-01 — A GUI in English (`accim-gui`)

- **Objective**: The third priority task of [[../TODO.md]]: a graphical user interface in English.
- **Affected files**: `accim/gui/` (new), `accim/__init__.py`, `setup.py`, `tests/core/test_gui.py` (new); [[../docs/source/4_detailed use.md]] (4.10), [[../docs/source/index.rst]], [[../README.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-01 — The first GUI uses tkinter and covers AddAccis, run_ep and the hours within the setpoints|the decision]]: tkinter, three tabs (add the ACCIS, run the simulations, hours within the setpoints), forms checked without tkinter, tasks in a thread with a log and no prompts. The scope was the author's to choose: open question in [[questions.md]].
- **Validation**: 25 tests; the whole workflow through the window with its threads (AddAccis, `run_ep` with processes, the hours table); `python -m accim.gui` opens; screenshots reviewed.
- **Next step**: the answers of the author (names of the arguments, scope of the GUI); then the release.

## 2026-11-01 — `ex_mm` for any existing HVAC system

- **Objective**: The second priority task of [[../TODO.md]]: develop `ex_mm`, which was "UNDER DEVELOPMENT" (it had to identify all the HVAC equipment of each zone to open the windows when the air conditioning is off).
- **Affected files**: `accim/sim/ems/program_lines.py`, `programs.py`, `accim/sim/hvac/existing.py` (rewritten), `hvac/resolver.py` (removed), `accim/sim/model.py`, `build.py`, `accis.py`, `tests/core/test_existing_hvac_mixed_mode.py` (new), the golden master; [[../docs/source/4_detailed use.md]] (4.1), [[../docs/source/9_migration_guide.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]], [[decisions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-01 — `ex_mm` reads whether the HVAC system is off from the load that the thermostat asks for|the decision]]: instead of finding the equipment, the load that the thermostat of each zone asks for (0 when the HVAC system is off), for any equipment; `hvac_zone_map` is deprecated. The baseline showed two of the four sample models failing and, with the beams, windows open while cooling.
- **Validation**: the four sample models and the `ex_mm` configurations of the golden master simulate; PTACs identical to before; windows open with a load only in the first timestep of the load; both backends identical; details in [[../DEVLOG.md]].
- **Next step**: the GUI in English.

## 2026-11-01 — The hours within the setpoints, easy to measure and to filter by

- **Objective**: The first priority task of [[../TODO.md]] asked by the author: the hours within the setpoints easy to measure, to filter out the simulations below a percentage (working autonomously: the author could not answer).
- **Affected files**: `accim/sim/ems/program_lines.py`, `accim/sim/ems/programs.py`, `accim/data/postprocessing/setpoint_hours.py` (new), `accim/data/postprocessing/main.py` (`Table`), `tests/core/test_hour_counters.py` and `test_setpoint_hours.py` (new), the golden master; [[../docs/source/4_detailed use.md]] (4.7.1), [[../docs/source/parametric_and_optimisation.rst]], [[../docs/source/9_migration_guide.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]], [[decisions.md]].
- **Finding or decision**: The counters were wrong, so the percentage could not be measured: the occupied comfortable hours kept their value out of the setpoints (up to 107 % of the occupied hours), and `CountHours_<zone>` never counted the cold hours and used the setpoints of the previous timestep. All corrected, which also fixed the P2 task of `make_averages`. See [[decisions.md#2026-11-01 — The hour counters are corrected, and the percentage within the setpoints is computed from them in Python|the decision]]: percentages in Python from the two counters, for CSV files and for tables of results. Found, not changed (P2 in [[../TODO.md]]): the block means of `Table` include the excluded zones.
- **Validation**: simulations of the sample model before and after (only the counters change; the occupied counters now add up); `b02` and `b17` with `make_averages` simulate; the example of the parametric documentation run end to end; 1012 tests passed; details in [[../DEVLOG.md]].
- **Next step**: the priority task of `ex_mm`, then the GUI in English.

## 2026-11-01 — The arguments of each zone, in one EMS program per zone

- **Objective**: The three changes asked by the author on `v1.0.0`: the arguments of the ACCIS for each zone or space, all the inputs of the EMS in one program per zone, and a review of the names of the arguments with suggestions; later, three tasks for the TODO (hours within the setpoints as a filter, `ex_mm`, a GUI in English) and a commit and push when finished.
- **Affected files**: `accim/sim/ems/inputs.py` (new), `programs.py`, `program_lines.py`, `objects.py`, `accim/sim/generation.py`, `accis.py`, `accis_single_idf.py`, `accim/utils/accim_args.py`, `verification.py`, `param_accis.py`, `main.py` of the parametric module; their tests and the golden master; [[../docs/source/4_detailed use.md]], [[../docs/source/9_migration_guide.md]], [[../CAMBIOS_CODIGO_v1.0.0.md]], [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See [[decisions.md#2026-11-01 — Each zone has its arguments in `SetInputData_<zone>`, run by `RunACCIS_<zone>` with the shared programs|the decision]]: `SetInputData_<zone>` with all the inputs, and `RunACCIS_<zone>`, which runs it and the shared programs and keeps for each zone the variables they read before setting them (without that, a zone took the setpoints of the zone that ran before it, as at the end of the day with ESP CTE). The names of the EMS variables do not change until the author answers the review of the names (open question in [[questions.md]], with a suggestion for each argument). Found, not changed (in [[../TODO.md]]): `CountHours_<zone>` reads the setpoints of the previous timestep and never counts the cold discomfort, and `make_averages` stops EnergyPlus in two cases; both as before.
- **Validation**: simulations of up to four output IDFs of each configuration of the golden master with the commit before and after: all their common outputs identical; with different arguments per zone, the setpoints of each zone equal those of a model whose zones all have its arguments, and both backends give identical files; 987 tests and the 87 numbered tests of the parametric module passed; details in [[../DEVLOG.md]].
- **Next step**: the answer of the author on the names; then the release (`master` must be fast-forwarded again to `v1.0.0`).

## 2026-11-01 — `v1.0.0` merged into `master`

- **Objective**: Move the changes of `v1.0.0` to `master`, as the author asked: the first step of the 1.0.0 release ([[../packaging/README.md]], §4.1).
- **Affected files**: none in the tree: the local `master` moved from `1a2f5947` to `a4a3e164`, the commit of `v1.0.0`; [[../TODO.md]] (the release item), [[questions.md]].
- **Finding or decision**: `master` was an ancestor of `v1.0.0` (29 commits behind), so it was fast-forwarded, as the branches merged into `master` on 2026-10-19 whenever possible; no merge commit. `master` is not pushed: §4.8 of the release guide pushes it after PyPI, because Read the Docs then builds `latest` from it. The local branch `claude/admiring-cori-fe6c57` (2 commits on the old `master`) is not in `v1.0.0`; what to do with it is a new question in [[questions.md]].
- **Validation**: `master` and `v1.0.0` point to `a4a3e164` and `git diff v1.0.0 master` is empty; `master` is 29 commits ahead of `origin/master`; `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider` on `master`: 953 passed in 8 min 45 s, with no file left in the working tree.
- **Next step**: the question on `claude/admiring-cori-fe6c57`; then the release steps of [[../packaging/README.md]] (§4.1 to §4.11), with the push of `master` and of the tag at §4.8.

## 2026-10-31 — The refs of the branch reviews deleted

- **Objective**: Delete the refs reviewed in [[branch-reviews.md]], as the author confirmed.
- **Affected files**: [[../TODO.md]] (the three review items removed), [[../DEVLOG.md]], [[branch-reviews.md]], [[decisions.md]].
- **Finding or decision**: `refactor/sim-v1`, `review/refactor-sim-v1-20261024` and the tag `archive/feat-comfort-metrics-experiment-api` deleted locally and on `origin`, and the local tag `archive/codex-paper-simple-energy` deleted; a git bundle with their commits and the agent reports stay in the git-ignored `llm_project_files/branch_review_reports/`.
- **Validation**: `git ls-remote origin` lists only `master` and `v1.0.0`; no local ref of the four is left.
- **Next step**: none for the reviews; the open items are in [[../TODO.md]].

## 2026-10-31 — The last two recommendations: Pareto with constraints, checkpoints, comfort objectives

- **Objective**: Apply the recommendations that the author chose for the last two questions of [[questions.md]].
- **Affected files**: `accim/parametric_and_optimisation/_pareto.py` (new), `main.py`, `patches.py`, `objectives.py`; their tests; `docs/source/parametric_and_optimisation.rst`, `docs/source/9_migration_guide.md`; [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]], [[branch-reviews.md]].
- **Finding or decision**: Two decision records (see [[decisions.md]]). The Pareto status and the cleanup of the workers compare the evaluations as platypus does, with the constraints; the parametric checkpoints identify each simulation by the content of its IDF and EPW and its output names too; and two reducers turn the adaptive comfort status of EnergyPlus into a comfort objective with a fixed reference. `select_outputs` only finds the variables that the model already requests, so the status variable must be added first (the overview page shows how).
- **Validation**: the reducers agree with the timestep counts of a real simulation; 457 tests of the parametric module and the numbered tests 03 and 04 pass; details in [[../DEVLOG.md]].
- **Next step**: the author confirms the deletion of the refs reviewed in [[branch-reviews.md]].

## 2026-10-31 — Answers of the author on the branch reviews

- **Objective**: Apply the answers of the author to the questions of [[questions.md]]: everything to `v1.0.0` (1), the setpoints of CS6 with `ComfMod` 2 kept until checked (4), the orphan ideal loads systems removed (5); recommend for (2) and (3).
- **Affected files**: `accim/sim/hvac/vrf.py`, `accim/parametric_and_optimisation/objectives.py`, `accim/data/postprocessing/`, `accim/utils/`, `setup.py`; `tests/core/golden_master/`, `tests/core/test_golden_master.py` and the tests of PR 3; `tools/`; the How-to page of `Table`; [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]], [[branch-reviews.md]].
- **Finding or decision**: Three decision records (see [[decisions.md]]). PRs 2 to 4 of [[branch-reviews.md]] are in `v1.0.0`; the tests of PR 3 found 11 bugs, all fixed. The golden master runs each configuration in its own process: eppy keeps the IDD of the first model of a Python session (with `'auto'`, besos only warns), a finding added to [[../TODO.md]]. The heating setpoint of CS6 with `ComfMod` 2 equals the cooling one within its limits, which the TODO item records for the check.
- **Validation**: identical results without the ideal loads systems (whole year, both the ACCIS and the aPMV setpoints); the goldens equal the outputs checked against 0.8.2 except those objects, and `--legacy` repeats the comparison with 0.8.2; 87 numbered tests passed; details in [[../DEVLOG.md]].
- **Next step**: the author confirms the deletion of `refactor/sim-v1` and answers (2) and (3) of [[questions.md]].

## 2026-10-31 — The air-conditioned parametric notebooks close the windows of the sample model

- **Objective**: Apply the answer of the author (option (a)) to the open windows of the "fully air-conditioned" parametric notebooks.
- **Affected files**: the notebooks `03`, `wf1`, `wf3`, `wf4`, `wf5` and their pages; `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, `docs/README.md`; [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See [[decisions.md#2026-10-31 — The air-conditioned parametric notebooks close the windows of the sample model|the decision]]: WF1 and WF4 use `vrf_mm` with `HVACmode` 0, and the aPMV notebooks set the `ZoneVentilation` objects to `Always Off Discrete`; accim does not change, and its docs now warn that `vrf_ac` and `ex_ac` keep the natural ventilation of the model. The working folder of the first run kept the results of the morning, which inflated the folder sizes printed by WF1 and WF4: the notebooks were run again in a new folder, and `docs/README.md` now asks for one.
- **Validation**: the five notebooks run without errors and were exported; the HVAC electricity of WF3 drops from 171-228 to 67-87 kWh/m2; a subagent checked the texts against the new outputs and two claims by simulation. Details in [[../DEVLOG.md]].
- **Next step**: the other open questions of [[questions.md]].

## 2026-10-31 — Texts of the parametric notebooks checked against their results with 1.0.0

- **Objective**: Make the markdown of the 16 parametric notebooks, re-run with 1.0.0, agree with their new results.
- **Affected files**: markdown cells of `09`, `wf2` (cells 5, 15, 33), `wf3`, `wf4` and `wf5` in `accim/sample_files/jupyter_notebooks/parametric_and_optimisation_examples/` (and their executed copies), their pages in `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/` (re-exported), `docs/source/parametric_and_optimisation.rst`.
- **Finding or decision**: WF2 no longer says that mixed mode needs AirflowNetwork: accim controls the `ZoneVentilation` objects of the sample model, and mixed mode uses about 3 % (Seville) and 4 % (Sydney) less HVAC electricity than air conditioning; the design days would add about 2 %, not 3 % (16 + 16 check simulations). Older statements contradicted by the outputs also fixed (WF3 hours within the aPMV setpoints, MCDM axis label in WF4/WF5, per-table normalisation of the plots in 09, seeds in the overview page). Found, not changed: with `ScriptType="vrf_ac"` (WF1, WF4) and with the aPMV setpoints (03, WF3, WF5), the always-open `ZoneVentilation` objects of the sample model stay open all year, so these "fully air-conditioned" runs heat and cool with open windows.
- **Validation**: `git diff` of the sources shows only the edited lines; the export of `09 wf2 wf3 wf4 wf5` wrote the 5 pages, which differ from the previous export only in those cells.
- **Next step**: the author decides how WF1, WF4, 03, WF3 and WF5 should close the windows of the sample model (notebook code or accim), and runs them again.

## 2026-10-31 — Pending tasks of TODO.md: ComfStand 0 and 22, plan filter, wrapper baseline, algorithms, post-processing, branch reviews

- **Objective**: Work through the pending tasks of [[../TODO.md]] after the sizing option (b) and the guide to the code changes.
- **Affected files**: `accim/sim/ems/setast.py`, `accim/sim/accis.py`, `accim/parametric_and_optimisation/main.py`, `analysis.py`, `utils.py`, `plotting.py`, `hourly_plotting.py`, `funcs_for_besos/param_accis.py`; new tests `tests/core/test_setast_static_standards.py`, and in `tests/parametric_and_optimisation`: `test_param_accis_filter.py`, `test_predef_wrapper_baseline.py`, `test_optimisation_algorithms.py`, `test_normalisation_multi_idf.py`, `test_normalised_units_aggregation.py`, `test_missing_csv_diagnostics.py`, `test_plot_floor_areas.py`; numbered tests 04 and 08 and the full-workflow scripts 01 and 02; [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], `docs/source/9_migration_guide.md`, [[../CAMBIOS_CODIGO_v1.0.0.md]].
- **Finding or decision**: The subprograms of ESP CTE and INT ISO7730 now set their setpoints whatever `ComfMod` is ([[decisions.md#2026-10-31 — The subprograms of ESP CTE and INT ISO7730 set their setpoints whatever `ComfMod` is|decision]]); the plan filter checks each rule; the wrapper baseline has the default coefficients of the custom model. Checking the algorithms one step at a time showed that platypus ignored `population_size` for 5 of them (100 simulations per generation), that EvolutionaryStrategy and OMOPSO (categorical) failed at their first iteration, and that the smoke test hid it with `evaluations=2` ([[decisions.md#2026-10-31 — `population_size` is the size of every generation, and the settings of the algorithms are checked first|decision]]). The regression tests of the post-processing found 11 problems (floor areas, units, double normalisation, calendar, diagnostics), fixed with the same pattern in the plots ([[decisions.md#2026-10-31 — The hourly tables of the parametric module follow the calendar of EnergyPlus|decision on the calendar]]); the tests of the groups of `split_by` found 3 more (zero-filled sums, uncategorised simulations dropped, groups left in J). The reviews of `refactor/sim-v1` and of the archived tags are in [[branch-reviews.md]]; the five small fixes of its PR 1 are in `v1.0.0`, and its other steps wait for the author ([[questions.md]]). The process items (priority rules, link format) have proposals and wait for the author.
- **Validation**: Erl interpreter tests that reproduce the errors of EnergyPlus without the fixes; numbered tests (87 passed) and the 5 full-workflow scripts with EnergyPlus 9.6, run again after the last fixes of the aggregation; golden master (only the two subprograms change); default suites, 762 passed. Details in [[../DEVLOG.md]].
- **Next step**: the decisions of the author ([[questions.md]]: the windows of the air-conditioned notebooks, the target branch of the PRs of the reviews, and the other open questions; the decisions of the day "to be confirmed" in [[decisions.md]]).

## 2026-10-31 — Sizing calculations of the VRF systems (option b)

- **Objective**: Implement the option chosen by the author for the open question on sizing: `add_accis_to_idf` enables the sizing calculations with the VRF script types, as `AddAccis` does.
- **Affected files**: `accim/sim/accis.py`, `accim/sim/apmv.py`, `accim/sim/outputs.py`, `tests/core/test_sizing.py`, docs (`4_detailed use.md`, `9_migration_guide.md`, `parametric_and_optimisation.rst`); [[../CHANGELOG.md]], [[../DEVLOG.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: See [[decisions.md#2026-10-31 — `add_accis_to_idf` and `add_vrf_system` enable the sizing calculations of the VRF systems|the decision]]. Also `apmv.add_vrf_system`, which adds the same autosized VRF systems. EnergyPlus also needs sizing periods (it stops only when the model has sizing objects and no `SizingPeriod` objects, checked in its source), so accim now warns in that case. The parametric overview page still used names of 0.x and said that mixed mode needs AirflowNetwork; fixed.
- **Validation**: EnergyPlus 9.6 end to end (runs with a sizing period; warns and stops as expected without); `test_sizing.py` 8 passed (6 fail without the change); golden master: only `SimulationControl` changes, in the 7 in-memory VRF/aPMV configurations; 518 passed. Details in [[../DEVLOG.md]].
- **Next step**: the guide to the code changes of 1.0.0, then the pending tasks of [[../TODO.md]].

## 2026-10-30 — accim 1.0.0: parametric tests that run, and integer actuators of the API backend

- **Objective**: Make the numbered tests and the full-workflow scripts of the parametric module run (they never had: 28 of 84 tests failed, also on `master`, and the 5 scripts stopped early), and set the integer actuators of the API backend as the EMS does.
- **Affected files**: `tests/test_setup.py`, `tests/parametric_and_optimisation/*`, `tests/parametric_and_optimisation_full_workflow/*`, `accim/parametric_and_optimisation/main.py` and `analysis.py` (two internal fixes), `accim/sim/energyplus_api/controller.py`, `accim/sim/ems/erl.py`; [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[questions.md]].
- **Finding or decision**: The tests were written for an older API and with test models that cannot size the VRF systems; fixed in the tests only, with a shared `enable_sizing()`. Running them found two crashes of the parametric module, fixed without changing its usage (an evaluation log named after the path of the EPW, and the Sobol analysis by EPW), and three problems left for the author in [[../TODO.md]]: ComfStand 0 (and 22) with the baseline ComfMod, the plan filter that stops its checks at a missing column, and the invalid baseline of `AccimPredefModelsParamSim`. The API backend now finds the type of each actuator and sets integer and logical actuators as the EMS (the API alone rounds them, which even crashed EnergyPlus in a test), and supports `@WarnEP`, `@SevereWarnEP` and `@FatalHaltEP`.
- **Validation**: numbered tests 84 passed; the 5 full-workflow scripts run to the end; `tests/core` and `tests/parametric_and_optimisation` 510 passed; both backends give identical CSV files for an EnergyPlus example with an integer actuator set to 6.6. Details in [[../DEVLOG.md]].
- **Next step**: the decisions of the author ([[questions.md]], [[decisions.md]], [[../TODO.md]]); run the parametric notebooks again; release.

## 2026-10-30 — accim 1.0.0: samples, notebooks and a check of the parametric module

- **Objective**: After the push of `v1.0.0`, update the sample scripts, notebooks and transcripts to the names of 1.0.0, and deal with the stale tests of the parametric module.
- **Affected files**: `accim/sample_files/script_usage/*.py`, the notebooks of `accim/sample_files/jupyter_notebooks` and their pages in `docs/source/jupyter_notebooks`, `docs/source/4_detailed use.md`, `docs/source/9_migration_guide.md`, `docs/README.md`, `accim/__init__.py` (lazy subpackages), `tests/core/*.py`; [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[decisions.md]], [[questions.md]].
- **Finding or decision**: A comparison of the parametric classes with 0.8.2 showed that `add_accis_to_idf` now applies the scheduled natural ventilation (mixed mode through `ZoneVentilation` objects), which in 0.8.2 only `addAccis` applied; kept and documented as a fix, since the results of the parametric module change for these models (see [[decisions.md#2026-10-30 — `add_accis_to_idf` builds the same model as `AddAccis`, including the scheduled natural ventilation|the decision]]). `add_accis_to_idf` still does not enable the sizing calculations, as in 0.8.2, which is why the full-workflow scripts of the parametric tests fail (open question in [[questions.md]]). All 28 failures of the numbered parametric tests are the same on `master`.
- **Validation**: the 7 How-to notebooks run without errors and their figures do not change; `tests/core` and `tests/parametric_and_optimisation`: 490 passed, plus a new test of the hash seed. Details in [[../DEVLOG.md]].
- **Next step**: the author confirms the decision and answers the question; run the parametric notebooks again with 1.0.0 (see [[../TODO.md]]).

## 2026-10-30 — accim 1.0.0: refactoring and Python API backend

- **Objective**: Refactor accim to the conventions of Python (PEP 8), faster and split into modules, and run its models through the Python API of EnergyPlus in parallel to eppy and the EMS, keeping the usage (and, at the author's request, the usage of `parametric_and_optimisation`); branch `v1.0.0`.
- **Affected files**: `accim/sim/**` (rebuilt: `accis`, `model`, `build`, `generation`, `ems/`, `hvac/`, `energyplus_api/`...), `accim/utils/**` (package, lazy), `accim/run/run.py`, `accim/_deprecation.py`, `accim/_besos_compat.py`, `accim/energyplus.py`, `accim/constants.py`, `accim/data/postprocessing/*.py`, internal calls of `accim/parametric_and_optimisation/main.py`, `tests/core/**`, `docs/source/**`, `README.md`, `setup.py`; [[../CHANGELOG.md]], [[../DEVLOG.md]], [[../TODO.md]], [[../ROADMAP.md]].
- **Finding or decision**: New names with deprecated aliases for those of 0.x (see [[decisions.md#2026-10-30 — PEP 8 names with deprecated aliases for accim 0.x|the decision]]); the API backend runs the EMS programs of the IDF in Python with the exact rules of the EMS, EnergyPlus 24.2 or later (see [[decisions.md#2026-10-30 — The Python API backend runs the EMS programs of the IDF in Python|the decision]]). The comparison with 0.8.2 found several bugs, fixed and listed in the CHANGELOG (combinations without setpoints, `SingleCooling`, `make_averages`, extra calling managers, tolerances...). A code review then found 6 more problems (Erl operators with Null, output variables in the scope of a program, long sums, `pow` of C, EPW names with dots, positional arguments of the deprecated class), checked against the source of EnergyPlus and fixed.
- **Validation**: output IDFs byte-identical to 0.8.2 in 29 configurations (with the corrections); identical CSV files with both backends for the 10 model types of accim and 9 of the 11 EMS examples of EnergyPlus; `tests/core` 279 passed, `tests/parametric_and_optimisation` 209 passed; `AddAccis` about 3 times faster. Details in [[../DEVLOG.md]].
- **Next step**: update the sample scripts and notebooks to the new names, then review, commit and release 1.0.0 (see [[../TODO.md]]).

## 2026-10-19 — Release guide

- **Objective**: Write a guide, like the one of the documentation, for building the distributions of accim and uploading them to PyPI.
- **Affected files**: `packaging/README.md`, `docs/README.md` (link to it); [[../DEVLOG.md]].
- **Finding or decision**: Written in Spanish, for the author, in `packaging`, which no distribution includes. Found while writing it: the wheel of accim installs a top-level `tests` package in site-packages, and the editable install of the author's Python keeps the metadata of 0.7.6.
- **Validation**: the checks of `release.py` that upload nothing (`tools`, `check`, `upload --dry-run`) and the commands of the smoke test ran. Details in [[../DEVLOG.md]].
- **Next step**: exclude `tests` from the packages of `setup.py` in the next release.

## 2026-10-19 — Maintenance guide of the documentation

- **Objective**: Write a guide in `docs` with everything needed to maintain the documentation, to reread it when in doubt.
- **Affected files**: `docs/README.md`; [[../DEVLOG.md]].
- **Finding or decision**: Written in Spanish, for the author, outside `docs/source`, so that Sphinx does not publish it. Found while checking it: the ComfMod figure of `4_detailed use.md` is linked from MDPI, which answers 403 to Read the Docs, so it is missing from the PDF and the EPUB; `docs/Makefile` points to `.` instead of `source`.
- **Validation**: the two scripts of the guide were run; its links and paths exist; markdown-it renders it. Details in [[../DEVLOG.md]].
- **Next step**: none.

## 2026-10-19 — Documentation after 0.8.2

- **Objective**: Check whether the documentation needed updates after 0.8.2, and update what was left.
- **Affected files**: `docs/source/4_detailed use.md`, `docs/source/8_pdfs_for_prev_versions.md`, the pages of `using_addAccis`, `full_example_IBPSA` and `research_paper_case_study`; [[../DEVLOG.md]].
- **Finding or decision**: The pages already described 0.8.2, and `using_Table` run again gives the same page. Only the version banners (v0.7.8 in the executed pages, v0.8.0 in the transcripts of `Detailed use`) and the page of previous versions were left. The author chose to run again only the three How-to notebooks that print the banner, not the parametric ones.
- **Validation**: same figures and results in the three pages; the differences are the banner, `InitASTvariables`, the order of the zones and the shortened logs. Details in [[../DEVLOG.md]].
- **Next step**: the parametric pages still print v0.7.8.

## 2026-10-19 — Release 0.8.2

- **Objective**: Publish accim 0.8.2 (with `accim-samples`): EnergyPlus 26.1 and 26.2, the `People:Definition` and `People:Instance` objects of 26.2, and the fixes of `TempCtrl='pmv'`, `ComfStand=[0]` and `Table`.
- **Affected files**: `accim/__init__.py`, [[../CHANGELOG.md]]; [[../DEVLOG.md]].
- **Finding or decision**: The author kept 0.8.2 although the release adds features (Semantic Versioning would make it 0.9.0). From TestPyPI only `accim` and `accim-samples` were installed (`--no-deps`), with the dependencies from PyPI. The clean environments get newer libraries than the development one (eppy 0.6.7, pandas 3.0.6), and accim works with them.
- **Validation**: tests; three clean venvs (local wheels, TestPyPI, PyPI) with imports and a 1-day simulation with EnergyPlus 26.2; GitHub release. Details in [[../DEVLOG.md]].
- **Next step**: none; `v0.8.2` is active in Read the Docs.

## 2026-10-17 — Release 0.8.1 (`pulp<4`)

- **Objective**: Fix the import of `accim.parametric_and_optimisation` in new installations: PuLP 4 renamed the `pulp.apis.*_api` modules that `pyehub` (a dependency of besos) imports.
- **Affected files**: `setup.py`, `accim/__init__.py`, [[../CHANGELOG.md]], `docs/source/5_troubleshooting.md`, [[../TODO.md]]; [[../DEVLOG.md]].
- **Finding or decision**: `'pulp<4'` in `install_requires` is enough. A shim for the renamed modules was not needed. The test of a clean installation with all the dependencies has to be done before the upload, from the local wheels (`pip install --find-links dist`).
- **Validation**: tests; clean venv with the local wheels before the upload; clean install from PyPI after it; GitHub release. Details in [[../DEVLOG.md]].
- **Next step**: activate `v0.8.0` and `v0.8.1` in Read the Docs.

## 2026-10-17 — Release 0.8.0

- **Objective**: Publish accim 0.8.0 on PyPI (with `accim-samples`), show 0.8.0 on Read the Docs and make the GitHub release.
- **Affected files**: `accim/__init__.py`, [[../CHANGELOG.md]], `README.md`, two pages of `docs/source`, a docstring and a stale test; [[../DEVLOG.md]].
- **Finding or decision**: 0.7.8 was never published, so the version goes from 0.7.7 to 0.8.0 and the texts that said 0.7.8 now say 0.8.0. A test that contradicted `f1e6bdc` (partial custom subplot orders) was removed. Only the tag `v0.8.0` was pushed. Right after an upload, the CDN can serve the old index page for a few minutes.
- **Validation**: tests; dry run from TestPyPI; clean install from PyPI; GitHub release with the three files of `dist/`. Details in [[../DEVLOG.md]].
- **Next step**: activate `v0.8.0` in Read the Docs.

## 2026-10-16 — How-to notebooks: one source, run with accim 0.7.8

- **Objective**: Make the sample files the only source of the How-to notebooks, correct them for accim 0.7.8 and EnergyPlus 25.1, run them and export them to the documentation.
- **Affected files**: the seven How-to notebooks and their IDFs in `accim/sample_files/jupyter_notebooks/`; new `docs/prepare_howto_notebooks.py`; `docs/source/jupyter_notebooks/` (exported notebooks; data copies removed); [[../CHANGELOG.md]]; [[../DEVLOG.md]].
- **Finding or decision**: Three notebooks needed fixes of accim code, found here and made in PR #6: `Table.time_plot` with pandas 3, the `'nan'` checks of `rename_epw_files`, and the `SetAST` program of `addAccis` with several output IDFs (stale lines since `95b695b`). The executed copies were run against PR #6. Details in [[../DEVLOG.md]].
- **Validation**: the seven notebooks run without errors with PR #6, EnergyPlus 25.1 and pandas 3; local html build without warnings from these pages; `accim-samples` wheel 25.3 MB.
- **Next step**: merge after PR #6.

## 2026-10-16 — Sample notebook `full_example` removed

- **Objective**: Decide what to do with the older full example of the sample files (`jupyter_notebooks/full_example`, EPW files of Japan), which failed after `pip install "accim[samples]"` and was left out of the update of the How-to notebooks.
- **Affected files**: `accim/sample_files/jupyter_notebooks/full_example/` (removed); [[../CHANGELOG.md]]; [[../DEVLOG.md]].
- **Finding or decision**: The author chose to remove it rather than update it: it repeated `full_example_IBPSA`, which is in the documentation. Nothing in the repository links to the folder; the link that `addAccis()` prints to its old documentation page (404) changes in PR #6.
- **Validation**: `accim-samples` wheel 27.6 MB (29.8 MB before). Details in [[../DEVLOG.md]].
- **Next step**: optional page redirect in Read the Docs for the link printed by accim 0.7.8 and earlier.


## 2026-10-16 — Release scripts, README and docs for `accim-samples`

- **Objective**: Publish accim on PyPI and build the documentation by running the `dist_*.bat` scripts; explain in the README and the documentation how to run the example notebooks with `accim[samples]`, and remove section 0 of the README.
- **Affected files**: new `packaging/release.py`; `dist_build_package.bat`, `dist_upload.bat`, `dist_upload_test.bat`, `dist_build_docs.bat`; `docs/source/api/accim.parametric_and_optimisation.rst`; `accim/parametric_and_optimisation/main.py` (docstring); [[../README.md]]; `docs/source/{1_requirements,2_installation,4_detailed use}.md`; [[../DEVLOG.md]]; [[../Home.md]]; [[README.md|notes/README]]; [[decisions.md]]; `.github/copilot-instructions.md`; [[../CHANGELOG.md]].
- **Finding or decision**: The upload scripts uploaded all of `dist/`, which held an old 0.7.8.1 build; now only the current version goes, `accim-samples` before `accim`, after confirmation. The README section 0 was used by agents: its content moved to [[../DEVLOG.md#Tracking files|Tracking files]].
- **Validation**: both distributions built and checked; dry runs and cancelled uploads (nothing uploaded); docs built with the script. Details in [[../DEVLOG.md]].
- **Next step**: First upload of `accim-samples` (token for the entire account).


## 2026-10-16 — Agent-generated files removed

- **Objective**: Remove the files written by AI agents that do not belong in the repository, and the Spanish page on comparing pickles from Read the Docs, as the author asked.
- **Affected files**: `docs/source/index.rst`, `CHANGELOG.md`, `.gitignore`, [[../Home.md]], [[references.md]]; removed reports in `docs/` and at the root, run logs `exp_4_*_run.log` and tracked `.ipynb_checkpoints` folders. Full list in [[../DEVLOG.md]].
- **Finding or decision**: The author keeps this vault, `AGENTS_v2.md`, `.github/copilot-instructions.md`, `DEVLOG.md`, `TODO.md` and `ROADMAP.md`. The review and plan of 2026-07-25 left the repository and stay in the author's project files.
- **Validation**: no tracked file refers to the removed files; local html build with notebooks never executed.
- **Next step**: none.


## 2026-10-16 — The parametric notebooks in the documentation

- **Objective**: Show the workflows and tutorials of `parametric_and_optimisation_examples` on Read the Docs, as the author asked.
- **Affected files**: new `docs/prepare_parametric_notebooks.py` and `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/` (index and 16 executed notebooks); `docs/source/conf.py`, `docs/source/index.rst`, `docs/requirements.txt`; tutorials 05, 08 and 09; [[../CHANGELOG.md]]; [[../DEVLOG.md]].
- **Finding or decision**: Read the Docs cannot run these notebooks (EnergyPlus), so the documentation shows copies run beforehand, as for the other notebook pages, and `conf.py` never runs notebooks. The copies are exported with relative paths, without progress bars, with shortened logs and smaller figures; a 256-colour palette shrinks most figures but bands heatmaps, so each figure keeps its colours when the palette would change it visibly. The runs used a copy of the committed accim (`git archive`, first in `PYTHONPATH`) because another session was editing the working copy.
- **Validation**: the 16 notebooks ran without errors; local html, latex and epub builds without errors or warnings from the new pages; pages checked in the browser. Details in [[../DEVLOG.md]].
- **Next step**: Merge into `master` so that Read the Docs builds the section; export wf4 and wf5 again after the minor fixes are committed.


## 2026-10-15 — Parametric plan, extra parameters, custom baseline and MCDM per front

- **Objective**: Fix the accim bugs that made tutorial 06 simulate the wrong model and ignore its roof insulation, and that forced workarounds in tutorial 05; choose compromise solutions per front. Requested by the author, with tests.
- **Affected files**: `accim/parametric_and_optimisation/main.py`, `analysis.py`, `plotting.py`; new `tests/parametric_and_optimisation/test_parametric_plan.py`, plus `test_parametric_worker.py` and `test_analysis_output_resolution.py`; tutorials 05, 06 and 10; [[../CHANGELOG.md]]; [[../DEVLOG.md]].
- **Finding or decision**: Parametric results now follow the task order (by IDF, EPW and plan row), with one row per plan row even when rows repeat, so parallel runs give the same table as sequential ones. The worker gets the non-accim BESOS parameters as a keyword argument, so the existing fake workers of the tests keep working. `get_best_compromise_solution` uses the same grouping as `plot_best_compromise_solutions`.
- **Validation**: 14 new tests, 11 failing on the previous code; parametric suite 174 passed, 1 old failure. Tutorials 05, 06 and 10 executed and checked (plan order, model of each row, effect of the roof thickness, ComfStand 99 in both IDFs). Details in [[../DEVLOG.md]].
- **Next step**: Commit, after the author's approval.


## 2026-10-15 — Notebooks wf3, wf5 and tutorials 00-10

- **Objective**: Finish the notebooks of `parametric_and_optimisation_examples`: wf3 and wf5 (aPMV setpoints, Examples 3 and 5 of the paper) and the tutorials 00-10, all runnable with the sample IDF and EPW files.
- **Affected files**: `wf2`, `wf3`, `wf5` and `00`-`10` in `accim/sample_files/jupyter_notebooks/parametric_and_optimisation_examples/`; [[../DEVLOG.md]].
- **Finding or decision**: The sample model has a work efficiency, clothing and air velocity of 1 in its People object, which overheats the zones under aPMV setpoints; wf3, wf5 and tutorial 03 set realistic PMV inputs. The aPMV cooling season is given by dates, so wf3 and wf5 use Seville only, and wf2 gives Sydney the cooling season of the southern hemisphere. Several tutorials ran without errors but gave wrong results; the causes in accim are listed in [[../DEVLOG.md]] (dropped `idf` column with one building, `additional_params` ignored by the parametric worker, custom-model baseline only on the first building, row order and duplicates in Morris/Sobol runs, MCDM over the fronts of all EPWs). None of them affects the campaign of the paper, which uses one building, accim parameters only and no Sobol/Morris.
- **Validation**: wf3 in full and wf5 reduced, without errors; tutorials 00-10 executed in order without errors. Details in [[../DEVLOG.md]].
- **Next step**: The author decides whether to fix those issues in accim and whether to commit the notebooks.


## 2026-10-15 — Notebooks wf1, wf2, wf4 and the parametric evaluation worker

- **Objective**: Rewrite the notebooks wf1, wf2 and wf4 of `parametric_and_optimisation_examples` after the handoff from the paper chat, with light simulations, and fix the bugs they exposed.
- **Affected files**: the three notebooks; `accim/parametric_and_optimisation/main.py` (`_run_single_evaluation_worker`); new `tests/parametric_and_optimisation/test_parametric_worker.py`; [[../CHANGELOG.md]]; [[../DEVLOG.md]].
- **Finding or decision**: Full hourly results only in wf1; wf2 and wf4 run in annual mode and simulate the chosen configurations or solutions again with hourly outputs (see [[decisions.md#2026-10-15 — Hourly results of the parametric notebooks only where they are analysed|the decision]]). The sample IDFs simulate 7 design days, which the annual readers added to the results (+3.3 % HVAC electricity); the notebooks set `Run_Simulation_for_Sizing_Periods = "No"`. The evaluation worker shared one folder with `keep_dirs=False`, could create `BESOS_Output` twice at once and lost the `add_outputs`; fixed. Mixed mode needs AirflowNetwork openings, which the sample model lacks.
- **Validation**: 6 new worker tests (4 fail on the previous code); parametric unit tests 160 passed, 1 failure that predates the change; the three notebooks executed with reduced runs. Details in [[../DEVLOG.md]].
- **Next step**: Design days in the sample IDFs; wf3, wf5 and tutorials 00-10.


## 2026-10-15 — Optional sample files: `accim` and `accim[samples]`

- **Objective**: Allow installing accim from pip with or without `accim/sample_files`, since more (heavy) notebooks will be added.
- **Affected files**: `setup.py`, `MANIFEST.in`, new `packaging/accim-samples/` and `packaging/build_samples_dist.py`, `dist_build_package.bat`, `dist_upload*.bat`, `.gitignore`, [[../README.md]], `docs/source/{1_requirements,2_installation,4_detailed use}.md`, [[../CHANGELOG.md]], [[../DEVLOG.md]].
- **Finding or decision**: pip extras only add dependencies, so the sample files are a second distribution, `accim-samples`, pulled in by the `samples` extra and installed into the same `accim/sample_files` folder (see [[decisions.md#2026-10-15 — Ship sample files as the separate distribution `accim-samples`|the decision]]). No runtime code uses `sample_files`. Parallel edits to the same file lost changes again (`setup.py`, `dist_build_package.bat`); they were re-applied one at a time.
- **Validation**: Core wheel 0.51 MB without sample files; samples wheel 29.1 MB with 129/129 files and no `accim/__init__.py`; install/uninstall of each distribution in a temporary venv left the other intact. Details in [[../DEVLOG.md]].
- **Next step**: First upload of `accim-samples` to TestPyPI/PyPI and test `pip install "accim[samples]"`.


## 2026-10-03 — Exp 4.4 failure: EnergyPlus MAX_PATH

- **Objective**: Find out why exp 4.4 fails on this PC with no `eplusout.err` written.
- **Affected files**: `accim/parametric_and_optimisation/main.py` (`_warn_if_out_dir_too_long_for_energyplus`); new `tests/parametric_and_optimisation/test_energyplus_path_length_warning.py`; `llm_project_files/entrega_pc_lab_20261002/accim_source/examples/paper_experiments/exp_4_*.py`; [[../CHANGELOG.md]]; [[../DEVLOG.md]].
- **Finding or decision**: `llm_project_files` is a junction to OneDrive. `Path.resolve()` expanded it to a run folder of 257 characters, and EnergyPlus 9.4 cannot write output paths of 260 or more characters. Reproduced manually. The "á" is not the cause. The scripts now use `os.path.abspath`, and accim warns early. Most `main.py` edits from the previous session had not been saved and were re-applied; edits to the same file must not be run in parallel.
- **Validation**: 9 tests passed. A real exp 4.4 test run is noted in [[../DEVLOG.md]].
- **Next step**: Regenerate the delivery zip if needed.

## 2026-10-03 — Progress reporting in run_optimisation

- **Objective**: Show simulation progress during `run_optimisation`, similar to `run_parametric_simulation`.
- **Affected files**: new `accim/parametric_and_optimisation/optimisation_progress.py`; `accim/parametric_and_optimisation/main.py` (`run_optimisation`, new `show_progress` argument); new `tests/parametric_and_optimisation/test_optimisation_progress.py`; [[../CHANGELOG.md]]; [[../DEVLOG.md]].
- **Finding or decision**: The final number of simulations is only an estimate (`pop × ceil(evals/pop)` per case for generational algorithms), so it is shown with `~`. Progress is reported from the main process by wrapping the Platypus default evaluator, and each finished job is reported through `as_completed`.
- **Validation**: Toy NSGA-II tests (sequential and process pool) passed: 3/3. Checkpoint-resume tests passed: 3/3.
- **Next step**: Check the output in a real multi-process run.

## 2026-10-03 — Filtered copies of per-simulation output CSVs

- **Objective**: Reduce the size of already-run results by writing column-filtered copies of each `eplusout.csv`, for both parametric and optimisation sessions.
- **Affected files**: `accim/parametric_and_optimisation/main.py` (`SimulationBase.filter_simulation_output_csvs` + private helpers); new test module `tests/parametric_and_optimisation/test_filter_simulation_output_csvs.py`; [[../docs/source/filter_output_csvs.rst|how-to guide]]; [[../CHANGELOG.md]]; [[../DEVLOG.md]].
- **Finding or decision**: Values are copied as text, so they are never re-formatted. Originals and session paths are never modified. Plan A pickles store `output_dir` relative to the campaign root, so callers must `chdir` there, as with `get_hourly_df*`. Experiment 4.3 has no consolidated results or CSVs. No new durable decision was needed.
- **Validation**: 33 new tests and 17 related tests passed (Python 3.14, pandas 3.0.5). Real-data runs on 4.1/4.2 wrote to a temporary folder: 420/420 files written, about 52–57% smaller, and a sampled copy matched the original verbatim. Details are in [[../DEVLOG.md]].
- **Next step**: Run the tests under Python 3.9 on the simulation PC; build the docs.

## 2026-09-13 — Integrate Obsidian vault into the repository

- **Objective**: Set up the repository root as an Obsidian vault for
  persistent documentation and working context, without duplicating
  existing technical documentation, tasks or code.
- **Affected files**:
  - Created: `Home.md`, `notes/README.md`, `notes/obsidian-tutorial.md`,
    `notes/work-log.md`, `notes/decisions.md`, `notes/questions.md`,
    `notes/references.md`, `notes/templates/daily-note.md`,
    `notes/templates/decision-record.md`, `notes/attachments/.gitkeep`,
    `.obsidian/app.json`, `.obsidian/core-plugins.json`,
    `.obsidian/community-plugins.json`, `.obsidian/templates.json`,
    `.github/copilot-instructions.md`.
  - Modified: `.gitignore` (ignore `.obsidian/`),
    `sync_branch.bat` (exclude `Home.md` and `notes/` from `git clean -fd`).
  - Not modified: `README.md`, `README.rst`, `CHANGELOG.md`, `DEVLOG.md`,
    `TODO.md`, `ROADMAP.md`, `AGENTS_v2.md`, `docs/source/**`, and all root
    reports (linked from `Home.md`, not rewritten).
- **Finding or decision**: No literal `AGENTS.md` exists (only
  `AGENTS_v2.md`); no multilingual README/TODO pair exists to mirror in
  English. See [[decisions.md]] for the full list of decisions made in this
  session.
- **Validation**: All wiki links in `Home.md` and `notes/**` were checked
  against real file paths and exact heading text; JSON files in `.obsidian/`
  were parsed successfully; YAML frontmatter parsed successfully in every
  new note; `git diff --check` reported no whitespace errors; a search for
  the old `git clean -fd` (without exclusions) found no other destructive
  cleanup scripts in the repository.
- **Next step**: Open the vault in Obsidian once to confirm the local
  `.obsidian/` settings are picked up as expected (attachments, new-note
  folder, templates folder, relative wiki links, auto-update on rename, and
  the requested core plugins).
