---
title: Decisions
type: log
tags: [vault, decisions, adr]
created: 2026-09-13
---

# Decisions

Durable architectural/process decisions for this repository and its Obsidian
vault. Newest first. Use [[templates/decision-record.md|the decision-record
template]] to add a new entry.

## 2027-01-01 — What the review of the EMS programs changed in the zones with limits or with the limiter of the drift

- **Status**: provisional, of Claude Code (the author could not attend).
- **Context**: an independent review of the EMS programs of this day, with EnergyPlus 25.1. Two of the rows correct the program `ApplyLimitsVST_<zone>` (the first row of the next decision, also of this day), and two the limiter of the drift, whose mode `'window'` the author left as experimental on 2026-11-12 (finding A8 of the self-audit: "the dead band collapses"). None changes a model without a minimum, a maximum or the limiter.

| Choice | Why | How much it changes | To undo it |
|---|---|---|---|
| In the hours without cooling of comfort mode 1 of EN 16798-1 and ASHRAE 55 (1 and 2), where the ventilation setpoint (22.5 °C) is at or below the heating setpoint because of the minimum, it becomes the heating setpoint plus 2.5 °C, not the middle of both setpoints | The 50 °C of those hours stand for "no cooling": the middle with them (36.55 °C with a minimum of 23 °C) leaves the windows closed while nothing cools the zone, which is what the author decided against on 2026-12-29. 2.5 °C is what that decision has between its ventilation and heating setpoints (22.5 and 20 °C). Left out: 22.5 °C as it is, with which the windows open while the zone is heated (492 kWh in the case of the next column) | Only with a minimum of 22.4 °C or more (with the default tolerance) and no maximum, and with ventilation controls 0, 2 and 4. January and February in Seville, category II, a minimum of 23 °C, control 4: 198 kWh instead of 237, and 5.2 and 0.0 hours above 27 °C instead of 69.7 and 66.0. With control 0: 953 kWh instead of 836, and 6.2 and 5.2 hours instead of 69.8 and 65.8 | In `accim/sim/ems/setpoint_limits.py`, the branch `if roundedACST < 45` of `ventilation_program_lines()` (`NO_COOLING_SETPOINT`, `VENTILATION_ABOVE_HEATING`); `within` in `_ventilation_setpoint_mismatches()` of `accim/utils/verification.py`; and the golden file of `b24` |
| With the limiter of the drift, where the comfort band is out of the window, or less than twice the tolerance of it is within, both thermostats get the middle of what is left, and the setpoints without the tolerance are that middle minus and plus the tolerance | EnergyPlus stops with a heating setpoint above the cooling one, and hours of simulation are lost. Left out: a message, since the running mean of the indoor temperature is not known before the simulation | Nothing in the simulations that ended. Those that stopped end: a year of the sample model in Seville, in mixed mode with the defaults of `'window'`, stopped on 27 September (a running mean of 30.0 °C and a band of 22.2 to 29.2 °C: 29.12 and 29.10 °C in the thermostats) | The last block of `program_lines()` of `accim/sim/ems/drift_limiter.py`; `limiter` in `limit_program_lines()` of `accim/sim/ems/setpoint_limits.py`; and the middle in `_drift_mismatches()` of `accim/utils/verification.py` |
| In mixed mode and natural ventilation, the zones with the limiter have the program `ApplyLimitsVST_<zone>` too, with both modes | It is the choice of this same day for the minimum and the maximum, for the same reason: the windows opened below the heating setpoint, by up to 3 K | With `'window'`, a year in Seville: 5,695 kWh instead of 5,931, and the windows open 904 and 496 hours instead of 648 and 668. With `'rate'`, nothing in the two cases simulated (INT EN16798, and MEX Oropeza DryTropic with 90 %, whose comfort temperature is out of the setpoints in 360 of the 18,720 occupied timesteps) | `ventilation`, in `set_setpoint_limits_code()` of `accim/sim/ems/setpoint_limits.py`: `mixed_mode and limited` |
| A minimum above the window of the limiter, or a maximum below it, still crosses the setpoints, and EnergyPlus stops | The minimum and the maximum bound the setpoints after the limiter, by decision, and the user gives both. The guide and the page of problems say it; the warning of `AddAccis()` cannot | Nothing | - |
| The warning of the limits looks at the design days that the model simulates and at the warm-up days of the run period too, with the weather file or without it, and gives one message for each zone, that of the first crossing | EnergyPlus stops there as well, and the message names the cause before the simulation | No result: only a warning more in the models that stopped | `_without_the_weather_file()` of `accim/sim/ems/setpoint_limits.py` |

## 2027-01-01 — A study moved with the files that its models read is the same study

- **Status**: provisional, of Claude Code.
- **Context**: the studies give their models the absolute paths of the files of 14 types of objects (a `Schedule:File`, a `Table:Lookup`...), which were part of what tells a simulation apart in the checkpoints. A study whose folder was moved was simulated again from the start, against what the docstring of `resume_from_checkpoint` says.

| Choice | Why | Option left out | To change it |
|---|---|---|---|
| Those files count by their name and content | EnergyPlus gives the same results with them wherever they are. Another content is still another simulation | To compare the paths from the folder of the study: a file that is out of it would still be another one | `_TYPES_WITH_FILES` and `_schedule_files_digests()` of `checkpoints.py` |
| The files that a parameter or the plan has as a value need the same path | The path is the value of the parameter, and a column of the results: the resumed table would have two values for one file | To compare them by their content too | `_files_digests()` |
| The models with Python plugins are simulated again after a move | Their `PythonPlugin:SearchPaths` object gets the folders of the modules, which can have others that the plugins import, and the checkpoint does not look at those | To leave those folders out | `_content_digest()` |

## 2027-01-01 — Small things of the studies: what is refused, what is told, and how a study is interrupted

- **Status**: provisional, of Claude Code, on four entries of `TODO.md` and three things seen in the reviews (the author could not attend).
- **Context**: calls that ended in an error of EnergyPlus or of pandas, or in results that nothing told apart.
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| `AddAccis()` warns of a value of `category`, `comfort_mode` or `ventilation_control` only if nothing in the call has it and other values of its list give output IDFs | 18 of the 35 calls of the guide, the README and the notebooks with the three lists have values that only some of their comfort standards have: a warning for each one would be in nearly every call with several. In none of the 35 is there a value that no comfort standard has. `AddAccis()` prints the list of the output IDFs | `accim/sim/generation.py`, `_values_of_none()` |
| Two static setpoints that cross in the thermostat are an error in `AddAccis()` and `modify_accis()`, and a warning in `set_parameters()` | EnergyPlus stops with them (17 simulations). In a study, the other rows can be right. In comfort mode 1 they are refused too, although the setpoints are only used out of the applicability limits: it depends on the weather file, which `AddAccis()` may not have | `accim/sim/ems/static_setpoints.py`, `check_thermostat_setpoints()` |
| The hourly tables of parametric results without names have the columns with the names of parameters of accim, with a warning that says the others | Without parameters, a table cannot tell its simulations apart. Not chosen: an error, which would stop calls that work; and every column that is not an output, which cannot be known | `HourlyTablesMixin._parameters_of_results_without_names()` |
| A file that is not a checkpoint in `resume_from_checkpoint` is an error, and not a run from the beginning | The path is a wrong one, and the run would take hours to do what was not asked. `resume_from_checkpoint=True` without a checkpoint still begins again, with its warning | `results_files.check_checkpoint()` |
| The loads go by the extension of the file, and not by the argument | `pickle_path='results.csv'` can only mean that file | `results_files.read_results()` |
| An interruption ends the simulations in course, and does not wait for them | Who interrupts does not want to wait. The files of a simulation that was ended are not taken for good ones: its folder stays only with `keep_dirs=True`, without "EnergyPlus Completed Successfully", and no result names it. The results of the batch in course are lost, as before | `accim/_interruption.py` |
| The wait for EnergyPlus looks at the interruptions every 0.5 s | On Windows, Python only sees them between two waits. A program of 0.3 s took 0.006 s more | `_interruption.STEP` |
| A moved study is resumed by looking for its simulations with the path that a weather file of the same name had, and its results get the paths of the call | The format of the signatures does not change, so the checkpoints that exist are valid. The signature has the content of the weather file, so a match is certain. With the paths of the call there is one label for each climate, the one that the plan, the category rules and a run from scratch have | `checkpoints.py`, `_moved_files()` and `_cases_with_the_names_of()`; `main.py`, `_iter_parametric_task_blueprints()` |

- **Consequences**: no result of a call that worked changes, but for the tables of results loaded without names, which have more columns. Refused now: the static setpoints and the limits that stopped EnergyPlus, and those static setpoints in comfort mode 1 in a climate that never uses them. A resume with other weather files of the same names in another folder and a plan with the column `epw`, which was an error ("another plan"), simulates them, with the warning that the checkpoint has none of its simulations.
- **References**: `notes/code-review-2026-12-22.md`, 7.78.

## 2027-01-01 — The tests of whole models on GitHub, and the models of EnergyPlus 9.1 to 9.3

- **Status**: provisional, taken for the author by Claude Code.
- **Context**: GitHub runs the tests without EnergyPlus, and 445 of them, which read a model, are skipped there. Section 7.77 of the review record.

| Choice | Why | Option left out | To change it |
|---|---|---|---|
| The new tests read their models with the IDD file of EnergyPlus 9.2 that eppy 0.6.7 brings, in a class of their own | It is on any computer with eppy, also on GitHub, with nothing to install. The model of two zones with the ACCIS takes 2 to 4 s. A class of its own, since eppy keeps one IDD file for each class | The IDD file of 25.1 or EnergyPlus itself in the workflow, with which the 445 tests could run too (not tried). It changes the workflow, which is for the author (a job with EnergyPlus is a proposal of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v01.md`) | `idd_file()` and `model_class()` of `tests/core/_eppy_idd.py` |
| In a model of EnergyPlus 9.1, 9.2 or 9.3, accim leaves out the `OutputControl:Files` object and says it in the text that it prints | They are in the requirements, and have no such object. The object only says which files are written | An error that says that these versions are not supported: nobody has simulated with them here | `add_output_control_files()` of `accim/sim/outputs.py`, `_add_outputs()` of `accim/sim/pmv_index.py`, `_ensure_output_control_files_for_building()` of `accim/parametric_and_optimisation/idf_outputs.py` |

## 2027-01-01 — A warning of the design days that are much milder than the weather files

- **Status**: provisional, of Claude Code, on an entry of `TODO.md` (the author could not attend).
- **Context**: accim simulates an IDF with many weather files, and EnergyPlus sizes its HVAC systems with the design days of the IDF. Only the guide said it.
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| It compares temperatures: the hottest and the coldest design day with the ones of 0.4 % of the hours of the weather file | It is the cause of a system that is too small. The design days of Madrid are good enough for Seville of today, at 390 km, and not for Seville in 2050 or 2080. Left out: the distance between the places (the proposal of the entry), which would warn of the first and not of the last | `design_days.warn_mild_design_days` |
| The temperatures of the hours, and not those of the header (`DESIGN CONDITIONS`) | 11 of the 24 files of the repository and of EnergyPlus have none, all those of the future among them, and the header of a real year is that of the typical year (2 to 3 K less) | `design_days._read_weather` |
| 3 K in the heat and 6 K in the cold | Up to them, the electricity was within 5 % in the heat and up to 9 % less in the cold, and hardly any hour was added out of the setpoints (at most, 58 to 63 hours below the heating setpoint). The typical years are within about 1 K of the design conditions of their place, and EnergyPlus adds 25 % to the heating | `design_days.HOTTER` and `COLDER` |
| The cold does not count for the VRF systems | Their heating has the capacity of their cooling: the same results with a winter design day up to 10 K milder | `design_days._design_of` |
| One warning for each call, before its simulations, and once in a session for a model and a weather file | A study has thousands of simulations. The output IDFs of a model count as one | `design_days._TOLD` |
| Another remedy for the weather files of the same place (less than 50 km): their temperatures in the design days, or to ignore the warning | A study of climate change can be that of the systems sized for today, and the `.ddy` file of the place has the temperatures of today | `design_days._message` |
| A warning, and no change of the design days | The sizes are a choice of the user. A function that gives a model the design days of a weather file is a new entry of `TODO.md` | - |

- **Consequences**: no result changes. Two notebooks would show it, with reason: `full_example_IBPSA` and `research_paper_case_study`, with the design days of another climate and mixed mode. To undo it: the five calls and the module.
- **References**: `tests/core/test_design_days.py`, `tests/parametric_and_optimisation/test_design_days_of_the_studies.py`; `notes/code-review-2026-12-22.md`, 7.76; section 4.2 of the detailed use.

## 2027-01-01 — The arguments with which EnergyPlus would stop are errors, and those that only look wrong, warnings

- **Status**: provisional.
- **Context**: a review of the messages with the mistakes of a new user. Some wrong arguments were written in the models without a word.
- **Choices**:

| Argument | Choice | Why, and the option left out |
|---|---|---|
| `vrf_availability_schedule` with a name that is not a schedule of the model | `ValueError`, before anything is written | EnergyPlus stops with it always, and `existing_hvac_availability_schedule` did it already. Left out: a warning, for who adds the schedule to the model afterwards: it has to be there before now |
| A text or a list in the inputs of `set_pmv_input_parameters()` | `ValueError`, before the model changes; a text with a number is that number | As in the arguments of `AddAccis()`. Left out: to write it in the schedule, with which EnergyPlus stops |
| `cooling_season_start` and `cooling_season_end` of the setpoints of the PMV out of 1 to 366 | `ValueError` | The check of `AddAccis()`, for the same argument. The same day in both is still no cooling season |
| The offsets of the custom model with the other sign, or equal | A warning | A cooling offset below 0 can be wanted (a band beside the comfort temperature), and EnergyPlus only stops if the heating setpoint is above the cooling one |
| A setpoint of the aPMV beyond 1/λ | A warning that says what to give; the setpoint of the thermostat stays as it was | Left out: to give the thermostat a setpoint of ±100 there, which would be what is asked for (no PMV reaches it), since it changes the results: for the author (`TODO.md`) |
| `run_ep()` with nothing to simulate | A warning | Left out: an error, which would stop the scripts that go on with other folders |

## 2027-01-01 — What the review of the figures, of the files of accim 1.1.0 and of the files of the models decided

- **Status**: provisional, of Claude Code (the author could not attend).
- **Context**: an independent review of three blocks of changes of 2027-01-01. Each choice corrects something that was seen in a run, and the results of the calls that worked do not change, but for the first row.

| Choice | Why | To change it |
|---|---|---|
| In a concatenated CSV file, what the model of `idf_path` says of the simulations of a model with another name counts only if it is what was found for some other simulation (its own ones, or those with an eio file) | A second building may have the same names of zones and half the floor area. In a file of this version, right, its areas were doubled, with a warning that said that accim 1.1.0 had written it: 19.17 Wh/m2 instead of 38.33 in an example. The variants of a building, with the same areas, are corrected as before. Left out: to read the IDF of each building, which may not be there, and to decide for the whole file by the order of its columns, since a file of this version can have halves that could not be checked when it was written | `idf_path=idf_path` in the call to `correct_concatenated_geometry()` of `Table.__init__` |
| The legend of `plot_parametric_distributions()` has the groups in the order of the data in all its subplots | The names that begin with `_`, which matplotlib leaves out, need an order that does not depend on the subplot. It was that of the first subplot with data | `hue_order=groups` in `plot_parametric_distributions()`, and `_colour_the_keys()` |
| The paths with accents that accim gives to a model have the letters that EnergyPlus opens, and the object shows others where they are not those of eppy (Linux, macOS, and `Š`, `ž` or `€` on Windows) | eppy saves ISO-8859-2 or latin-1, and EnergyPlus opens the code page of Windows (measured with 9.4, 9.6, 25.1, 25.2 and 26.2). With the letters of Western Europe on Windows, the text is the same as before | `_text_in_a_model()` of `accim.sim.schedule_files` |
| The folders of the Python plugins with an accent go in UTF-8 to EnergyPlus 9.4 and 9.6, in the code page from 25.1 on, and are left out in the versions between them, as before | On Windows, each version stops or does not find the modules with the letters of the other (measured with 9.4, 9.6, 25.1, 25.2 and 26.2). Those between are not in the computer where it was measured, and wrong letters stop a simulation that works without the folder | `_encoding_of_the_plugins()` of `accim.sim.schedule_files` |

## 2027-01-01 — What the totals of energy of `Table` add up, and the zones without occupants

- **Status**: provisional, of Claude Code (the author could not attend).

1. **The mean of an energy is that of the zones, not that of the columns.** It changes `(mean)` of the two totals by 2 in the models with cooling and heating. To undo it: `_mean_of()` in the place of `_mean_energy_of()` in `add_level_values()`, and the golden tables of before. The units of no zone count as many times as there are of them with the same output, so the cooling coil and the heating coil of a system are one (records 7.75 and 7.80).
2. **The energy that is not divided by a floor area says (kWh).** The option left out was to keep `(kWh/m2)` with the message, for the scripts that look for that name; the same was decided before for the electricity of the whole building.
3. **In the models with SpaceLists, the building leaves out the zones without occupants, as the blocks did, but not their energy.** Without their energy, the total of a building would lose that of its conditioned corridors without a message. To undo it: `counted = counted_energy` in `add_level_values()`.
4. **Not decided, for the author**: see the two entries of `TODO.md`.

## 2027-01-01 — Where `Table` looks for the zone of a column

- **Status**: provisional, of Claude Code (the author could not attend). Before, anywhere in the name of the column. Now, at the end of the outputs of the EMS (`EMS:Comfort Temperature_North`) and of the meters (`InteriorLights:Electricity:Zone:North`), and in the key of the others (`North VRF Coil:Cooling Coil Total Cooling Rate`), never in the name of the output. In the key, a name of one or two letters counts only as a whole word; the longer ones, and the digits, are found anywhere in it, as before. The option left out was to look for every name as a whole word, which would lose the objects such as `Zone1People`. What changes for a user: the tables of the models whose zones are called `N`, `NE`, `1`, `Zone`, `Total`... with `block_zone_hierarchy`; a meter of the user with a ':' in its name and a zone after it keeps its name. To undo it: `_places_of_zones()` returns `[(name, '%s', 1)]`.

## 2027-01-01 — The running mean of CEN 15251 of EnergyPlus 9.5 and before: a warning

- **Status**: provisional, of Claude Code (the author could not attend).
- **Context**: EnergyPlus 9.5 and before have the two weights of the running mean outdoor temperature of CEN 15251 the other way round (record 7.70). The setpoints of INT EN16798, those of JPN Rijal and JPN Aqilah 2025 without `epw`, and the custom model with `'rmot'` follow it. It has been so in all the versions of accim. DesignBuilder 7 exports models of EnergyPlus 9.4, so many users have them.
- **Choice**: `AddAccis()`, `modify_accis()` and the studies warn, check 4 of the verification says whose the mismatches are, and the troubleshooting page has the two ways out. The results do not change.

| The other choices | For | Against |
|---|---|---|
| To correct it in the EMS of those versions, from the sensor itself: with R' the mean of EnergyPlus and R the right one, R(d) = 0.8·R(d−1) + 0.25·(R'(d) − 0.2·R'(d−1)), and R = R' on the first day | The setpoints would be those of the standard without the user doing anything | The output column of EnergyPlus, which the figures have in their x axis, would still be the wrong one, and so would the first day; one more program in each model of those versions; the results of whoever continues a study would change |
| To support EnergyPlus from 9.6 on | One thing less to explain. `AddAccis()` stopped with every model of 9.1 to 9.3, also in accim 1.1.0 (`KeyError: 'OUTPUTCONTROL:FILES'`, corrected on the same day), and nobody has told it | The models of DesignBuilder 7 would have to be updated first (`update_idf_version()` does it) |

- **Recommended**: to keep the warning. The first of the other choices only if the author wants the models of DesignBuilder 7 to have the right setpoints as they are.
- **Consequences**: the earlier studies with INT EN16798 (or CEN 15251) and EnergyPlus 9.5 or before have setpoints that are not exactly those of the standard: 0.4 K away on average and 1.7 K at most in Seville and in London. The electricity of a year changes by less than 2 %, since the warmer and the colder days make up for each other.
- **Not verified**: 9.1, 9.2, 9.3 and 9.5 were not run (they are not in this computer); their source code was read.

## 2027-01-01 — The setpoints that a thermal comfort (Fanger) thermostat does not follow: a warning

- **Status**: provisional, of Claude Code.
- **Context**: in the zones with such a thermostat, the two options that act through the setpoint temperatures are a `ValueError` since 2026-12-26 (decision of the author). The other arguments of the setpoints (comfort standard, category, limits, tolerance, limiter of the drift) were taken without a word.
- **Choice**: a warning, and not an error: the outputs of the ACCIS (the hours of comfort, the comfort temperature) read those arguments, and somebody may want them for a model controlled by the PMV.
- **To change it**: `warn_unused_setpoints()` of `accim.sim.ems.thermal_comfort_zones` would raise a `ValueError`.

## 2027-01-01 — The copies of the models of a study, without looking for a method of Python in the objects of eppy

- **Status**: provisional, of Claude Code.
- **Context**: besos copies the whole model with `copy.deepcopy` for each simulation. Python asks each object whether it has `__deepcopy__`, and `EpBunch.__getattr__` of eppy takes that name for a field: in the objects with any number of fields (10,001 in a `Schedule:Compact` of EnergyPlus 25.1) it makes the names of all of them again each time. Each copy of the sample model with the ACCIS took 4.3 s of processor, more than half of the time of a row besides EnergyPlus. It is not new: the published commit has it as well (the cause is in besos and eppy).
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| The class `EpBunch` gets `__deepcopy__ = None`, which `copy.deepcopy` reads as "none" and then copies the object as before | The objects are the same after it: the IDF of the copy is equal byte by byte, and a change of the copy does not change the model. 4.3 s become 0.3 s | Remove `_patch_copies_of_models()` of `accim/_besos_compat.py`, its call and its test |
| It is with the patches of besos, which `accim.parametric_and_optimisation` applies when it is imported, and not in the whole of accim | Only that module copies models again and again. Who does not use it has eppy as it is | Call it also from `accim/__init__.py` |
| Nothing is done if a version of eppy has the method | It would be the one of eppy | - |

- **Consequences**: each row of a study of the sample model goes from 6.0-8.2 to 3.4-3.5 s of processor besides EnergyPlus, and each evaluation of an optimisation from 6.3 to 1.6 s. The peak of the memory of the process is some 60 to 100 MB higher (+10 %): the copies of before stay some time more until Python frees them, and it does not grow with the rows (284 MB over the start with 10 rows, 287 with 30).
- **Left out**: to free the copies after each simulation (`gc.collect()`), which goes over all the objects of the process each time; and to copy only the objects of the model and not the fields of the IDD, which would need another function in place of the one of besos.
- **Not verified**: Python 3.9 and 3.10, which are not in this computer. Their `copy` also asks each object for `__getstate__`, which the class has (munch 4.0.0), so nothing else should be looked for among the fields (read in the code, not measured).
- **References**: `accim/_besos_compat.py`, `tests/parametric_and_optimisation/test_parametric_worker.py`.

## 2027-01-01 — What the comparison of the EMS programs with the guide left to decide

- **Status**: provisional, of Claude Code (the author could not attend).
- **Context**: a model written from the guide was compared with the programs of the EMS in 87 cases. Where they did not agree, or where both gave something that no user would want, either the guide or the program could change. One program was added (the first row), for two arguments that no published version has. The others stay: each of them has figures in the guide and results of users behind it.

| Choice | Why | To change it |
|---|---|---|
| In mixed mode, the ventilation setpoint of a zone with `heating_setpoint_minimum` or `cooling_setpoint_maximum` is the middle of both setpoints (plus `ventilation_setpoint_offset`) where the comfort temperature is not between them, and 2.5 °C above the heating setpoint in the hours without cooling (the decision above) | It is the decision of the author of 2026-12-28 on the static setpoints, for the same reason. Task G5 of 2026-11-10 (finding B5-3) only corrected the documentation, which said that the ventilation setpoint followed the limits. With the limits of EN 16798-1 (category II, 20 and 26 °C), the comfort temperature is above the cooling setpoint in 2,928 hours of a year in Seville, and the windows were closed in all but 18 of them at most. With a minimum of 20 °C and AUS Williamson it is below the heating setpoint in 2,736 hours, and the heating and the open windows took turns (1,303 and 1,076 hours in a zone with `'default'` and ventilation control 0). It only changes those timesteps | `ventilation_program_lines()` of `accim.sim.ems.setpoint_limits`. With the middle wherever a limit bounds a setpoint (`if (AHSTnoTol == AHSTmin) \|\| (ACSTnoTol == ACSTmax)`), the electricity of the three cases of the guide would go down further (9,806, 8,600 and 10,486 kWh, instead of 9,944, 8,830 and 10,911), but it would also change the timesteps in which the windows work today. To undo it, take the second program out of `set_setpoint_limits_code()` |
| A warning, and not other values, for the run periods after the first one with `epw` | The programs have the values of one day. Values for each run period need a block of lines for each in `SetOutdoorMetric`, `SetOutdoorMetric_<zone>` and `InitOutdoorMetric`, and the run periods of a model can change after accim writes them. A model for each run period gives the right means now | `building_program_lines()`, `zone_program_lines()`, `init_program_lines()` and `set_initial_running_means()` of `accim.sim.ems.outdoor_metric` |
| The guide says that the warm-up days have running means of 0 °C, and the programs stay | It is what EnergyPlus gives until the first day of the run period. With the mean of the outdoor temperature of the day, as in the sizing, the cooling of the first day goes from 57.2 to 75.1 kWh where a run period that began before has 76.2 (Sydney), and from 51.4 to 63.8 where it has 58.9 (Seville). It would change the first days of all the models whose run period begins in warm weather, which is for the author to decide | `SetDesignDayMean`: `if (SizingDone == 1) && (WarmupFlag == 0)` in the place of `if SizingDone == 1` |
| The thermostat of `'default'` with ventilation control 4 stays as it is, and the guide says it | It gives the zone the setpoints of the timestep while it is at its ventilation setpoint or below it. In the six cases that have it, these are 2,665 timesteps, and the coil works in none. Afterwards the setpoints kept are up to 0.1 K away from those of the last timestep with the windows closed (3 K with ESP CTE) | `ApplyAST_<zone>` |
| `setpoint_accuracy` keeps its rounding (a cooling setpoint that needs none goes down by a step), and the guide says it | With the default (10000) it is 0.0001 K. Changing it changes every cooling setpoint of every model by that, and the golden files | `ROUNDING`, of `accim.sim.ems.setpoint_lines` |
| The guide says the days of the summer of MEX Oropeza (2 May to 22 October) | They are those of the code, and their paper does not give them (`notes/comfort-standards-check-2026-12-22.md`). They do not follow `cooling_season_start`, which the guide says too | The lines of 17 to 20 in `accim.sim.ems.setpoint_lines` |

- **Left out**: to change the rule so that the first timestep of an opening uses the trend, as the guide said: 143 of the 306 openings of two zones in four weeks would close at once, since the air falls in that timestep and its trend says nothing of the next ones.

## 2027-01-01 — Ctrl+C in the backend of the API, and the files that the objects of a model read

- **Status**: provisional, of Claude Code, on two entries of `TODO.md`; the author cannot attend.

| Choice | Why | Option left out | To change it |
|---|---|---|---|
| accim handles Ctrl+C while EnergyPlus runs, only if the handler is that of Python and in the main thread | A handler of the user, or that of Jupyter for a cell with `await`, goes on as before, and so does a run in another thread, where Python has no handlers | To say in the docstring that `processes=0` cannot be interrupted | `_ctrl_c_stops()` in `accim/sim/energyplus_api/runner.py` |
| The first Ctrl+C stops EnergyPlus at its next time step, or a hook that is running at once; the second one is that of Python | A hook can take long (the bisection of the SET). Outside a hook, the API would ignore the exception | To raise it only when EnergyPlus returns | `ErlController.interrupt()` |
| Interrupted while the files of a simulation are put in their folder, all of them are put before the `KeyboardInterrupt` | That simulation has ended. Half of the files would be of it, and the others of one of before | To stop there | The `with _ctrl_c_stops()` of `run_simulation()` |
| With processes, those of the simulations in course are ended too | The entry only spoke of `processes=0`, but the default had a similar problem: it waited for them, 16 to 20 s in the trials, and as long as they last. They end in about 3 s at most, since they look for it once a second | To leave it, and to correct the entry | `_end_with_parent()` and `_run_job_in_new_process()` |
| `absolute_schedule_files()` keeps its name, and treats all the types of objects with a file. The paths that it returns have the name of the `Schedule:File`, and the type and the name for the others | The name is in the guide, in the docstrings and in the code of who uses the development version | A new function for all the types, and this one only for the schedules | `FILE_FIELDS` and `absolute_schedule_files()` in `accim/sim/schedule_files.py` |
| A file that is not found is not an error before the simulation: it is named in the error if EnergyPlus fails, and a study warns when it is made | EnergyPlus also looks in its own folder, so a model with a file there is simulated today | An error before the simulation | `missing_files_message()` |
| The folders of the Python plugins are given to the copies too, though they are not in a field with a file | They failed for the same reason, and EnergyPlus alone simulates them | To leave them out, and to say so in the guide | `_give_search_paths()` |
| `relative_schedule_files()` is still only for the `Schedule:File` objects | accim only writes absolute paths in them; the paths of the others are those that the user wrote | To change all the types, which would change the models of who calls it today | `relative_schedule_files()` |
| In a study, a file that EnergyPlus finds from the current folder keeps its relative path if it may not open the absolute one (an accent, a comma) | These studies work today, and with the absolute path some would stop. The script must not change the current folder until the simulations run: the docstring and the guide say it | A `ValueError` that asks to rename the folder, as until now with the `Schedule:File` objects | `run_folder` of `absolute_schedule_files()` |
| `print_available_outputs_mod()` gives the model its own paths again | It only lists the outputs: a model that is saved after it has to be the same | To change them, as a study does | `_paths_from_another_folder()` in `accim/utils/outputs.py` |

## 2027-01-01 — The studies: another HVAC mode, the combinations without setpoints, and the names of the outputs

- **Status**: provisional, of Claude Code, on three entries of `TODO.md` (the author could not attend).
- **Context**: what the reviews of 2026-12-31 saw in the arguments of the studies and did not change, since the results of a study that works today would change or it would stop.
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| A study with `hvac_mode` gives a zone what `modify_accis(building, hvac_mode=...)` gives it: from the values of an output IDF in full air conditioning, 0 K, 50 K and 50 m/s; and the default control of the new mode, if it has that of the mode that it had | The windows of full air conditioning, always closed, do not use the 7 K and the 6 m/s, and nobody gave them. The same change before the study (`modify_accis()`) or as its parameter gave other results. Left out: to go on with the warning of 2026-12-31 only, which told the control and not the 7 K and the 6 m/s | `param_accis.modify_HVACmode` (without `_ventilation_of_another_mode`, as before, and the warning in `warn_of_ventilation_controls`) |
| What the study or the user gave stays. A zone has what nobody gave if it has exactly 0 K, 7 K and 6 m/s, and not the mark of `modify_accis()` | The same rule as `modify_accis()` | `accis._arguments_of_the_first_ventilation` |
| The models of `add_accis_to_idf()` keep the control 0 in mixed mode, with a warning | They are in mixed mode already, so their HVAC mode does not change: what a model has is what its user chose (2026-12-29) | - |
| Each zone with the custom model keeps its coefficients, and the others get those of the study or the defaults | The rule of 2026-12-29 (a model keeps what its user chose), for a model with other comfort standards in some zones | `param_accis.give_custom_model` |
| A combination that never has setpoints is a simulation that fails before EnergyPlus runs, and a warning before the first one. The whole study stops with a `ValueError` only if no simulation can be made | It is how the module treats the other values that do not agree, and the other rows of the plan are right. Left out: an error for the whole plan, which would stop studies that give results today; and to take the rows out of the plan, which would change its number of rows | `param_accis.check_combinations` |
| Those out of the table with which the EMS can have setpoints, 29 of the 1,748 of the entry of `TODO.md`, are simulated, with a warning | No simulation that works today stops. 27 of them only run while the mean outdoor temperature is out of the applicability limits, so they can only end in a short run period: to refuse them would be better, if the author agrees | `param_accis.check_setpoint_pairs`: `== 'never'` to `!= 'always'`, and the text of `_WHEN_IT_HAS_SETPOINTS` |
| When a combination has setpoints is what the EMS programs of the model do, and not a table | The programs of accim 1.1 have setpoints with the categories 1 and 2 of comfort standard 15 and the categories 0, 1 and 4 of 16 in comfort mode 0, and those that a user has edited can have others. What the interpreter cannot read counts as having them | `param_accis._when_it_has_setpoints` |
| The names of the outputs are compared without capitals when the results are read. The exact name comes first | It is what EnergyPlus does, and accim only knows the names after a test simulation. Left out: to write the name of EnergyPlus in the columns, which would change those that the user asked for and the resumes | `_besos_compat._patch_readers` |
| `set_parameters()` tries the values of the parameters in a copy of the models of accim 0.x and 1.0 | Their modifiers refuse some of them in each simulation (`ventilation_control` 4, the limits of the setpoints, the limiter of the drift...). It takes 0.05 to 0.3 s for each value; the models of accim 1.1 and later refuse none, and are not tried | `param_accis.warn_of_refused_values` |
| The form of `AddAccis()` only stops with natural ventilation only | `AddAccis()` leaves out the output IDFs of natural ventilation with a warning, and writes the others | `accim/gui/forms.py` |

- **Consequences**: the results of the studies of `hvac_mode` on an output IDF of `AddAccis()` change (23 % less electricity in mixed mode from full air conditioning, in the sample model in Seville). For the former ones, `min_outdoor_temp_offset=[7]`, `max_wind_speed=[6]` and `ventilation_control=[0]` as parameters of the study.
- **References**: `tests/parametric_and_optimisation/test_pairs_of_values.py`, `test_default_ventilation_control.py` and `test_review_2026_12_31_readers.py`; `notes/code-review-2026-12-22.md`, 7.65.

## 2027-01-01 — What `verify_accim_simulation()` checks, and with which outputs

- **Status**: provisional, of Claude Code.
- **Context**: a trial of the function with 64 models drawn at random and with models with one thing broken. A check that says "wrong" of a right simulation is as bad as one that says "right" of a wrong one.
- **Choices**:

| Choice | Why | Left out |
|---|---|---|
| Without the outputs of the outdoor air of the zones, check 2 calculates them as EnergyPlus does, with the heights of the eio file | The standard outputs stay as they are (the decision of 2026-11-19), and the false mismatches go away. It is exact but for the two decimals of the heights, and the openings that they could decide are not compared | To add the two outputs to the standard ones, which changes the output IDFs; to say "not checked" without them, which would leave check 2 out of the default outputs |
| Without the eio file, or with `ZoneProperty:LocalEnvironment`, it takes those of the site, with the note of before | It is what it did, and most of the openings do not depend on the difference | Not to check the windows |
| Check 7 compares the schedules of the thermostats with the outputs of the EMS, timestep by timestep | It is a comparison of two outputs of the simulation, and nothing else saw a setpoint that did not reach its thermostat. In `hvac_mode` 2, the timesteps in which the windows open keep the setpoints that there were, so they are not compared | To repeat the program `ApplyAST_<zone>`, which would need what the EMS read of the HVAC system |
| The ventilation setpoint has to be one of those that `SetVST` can give, without saying which | Which one it is depends on the hours and the dates of each comfort standard: repeating them would be a copy of the program, with its defects | That copy |
| The targets of the limiter of the drift are not compared at 24:00 with the programs without a line for it | The setpoints applied are right, and the program stays as it is (the decision B of 2026-12-31) | To change the program |
| The timesteps of a zone beyond its setpoint with its VRF system off are a line of the summary, not rows of `attrs['setpoints_not_met']` | The criterion of check 1 is the system on (the author, 2026-11-13). In the trial there are none, in the 70 zones of the 35 models with those systems (83,040 timesteps and 2,400 hours) | To add them to that table, with an identifier of their own; and to say it of the existing HVAC systems, which can have other equipment than the coil found by its name |
| A simulation that did not end is verified until its last outputs, with a warning and a line in `attrs['not_checked']` | What there is can be useful to find the error, and the final line no longer says that all the checks passed | To raise an error, or to give `attrs['compared']` as `False` |
| The hour counters are compared without calculating the applicability limits | It needs only the outputs: where one of the two counters of the hours out of the limits counts, the others have to be 0 | To calculate them with the running mean and the limits of each comfort standard |
| Nothing checks the sensors of the EMS nor the schedules of the thermostats in the model | It is a check of the IDF and not of the simulation, and the models can have those of the user | A check 8, of the IDF |

- **To change them**: `_outdoor_air_of_the_zone()`, `_thermostat_mismatches()`, `_ventilation_setpoint_mismatches()`, `_hour_counter_mismatches()`, `_setpoints_not_met()`, `_unfinished_simulation()` and `_without_setpoints_at_midnight()`, of `accim.utils.verification`.
- **Consequences**: only what `verify_accim_simulation()` and `AccimSimulationVerifier` report. No output IDF and no simulation changes. A model whose programs were changed by hand can have mismatches of check 7 that no check gave before, and `attrs['not_checked']` has more lines: with hourly outputs, the hour counters, the limiter of the drift and the thermostats of `hvac_mode` 0 and 2 (so the summary of a full air-conditioning model with hourly outputs no longer ends with "All checks passed", if it has the hour counters); the models of earlier versions of accim; and the simulations that did not end.
- **References**: `tests/core/test_verification_thermostats.py`, `tests/core/test_verification_results.py`, `tests/core/test_verification.py`; section 4.6.1 of the detailed use.

## 2027-01-01 — The results of a study say where its simulations are now, and each building has its own floor area after a merge

- **Status**: provisional, of Claude Code.
- **Context**: the folder of a study that is moved or copied to another computer, and sessions with a building each that are joined with `merge()`.

| Choice | Why | What was left out |
|---|---|---|
| The folder of a simulation is looked for beside the file of the results only if it is not in the path that the results say | The results that were not moved are read as before. The names that besos gives to the folders are not repeated, so it is the same simulation | To write relative paths: the results would not say where they are, and those of before would still need this |
| A weather file with an absolute path in another folder is another one for a resume | The label of a weather file in the results is its path: the resumed table would have two labels for one climate | To compare its name and its content (`TODO.md`) |
| The IDFs of a merge without a model have no floor area, with a warning, and `normalize_outputs()` is an error | The area of another building is a wrong number that nothing says | To use the area of the only model, as until now |
| If the results are of one IDF, the area is that of the only model of the session, whatever its name is, and `run_robustness_analysis()` simulates their solutions with it | The names of the model and of the results can differ in right scripts (a model read again from a copy) | An error |
| In the hourly figures, `{idf: m²}` with one IDF is the area of that IDF only: an error that names the others | It is what `normalize_outputs()` and the other figures do, and a merge can leave such a dict. A number is still the area of every row | The area of the only entry for every row, as until now (a test said so: `test_plot_floor_areas.py`) |
| A failed simulation of `run_robustness_analysis()` is a row with its error | As in the studies: the others took hours | To stop |
| The evaluators of an optimisation have a copy of the model of the session | What besos adds to it does not change what the next run or the checkpoint see. A copy takes some tenths of a second | To leave out of the signature the outputs that besos adds: the setup of a parameter or of a reader can change anything else |

## 2027-01-01 — The files that accim 1.1.0 wrote, and where the migration guide says what changed

- **Status**: provisional, of Claude Code (the author could not attend).
- **Context**: the tables saved by accim 1.1.0 and its concatenated CSV files have the energy per floor area with the half of the floor area that its models report. `Table` corrects it in the CSV files of the simulations.
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| A concatenated file is corrected by comparing the floor areas of each simulation with its eio file, or else with the zones of the model of `idf_path` | The file has the areas, so nothing has to be supposed: they are those of the zones (within 1 %) or half of them. If they are neither, it is left as it is with a warning. Left out: to believe the IDFs beside the file, which say how the model was made and not which version wrote the file, since this version writes the file corrected | `zone_geometry.correct_concatenated_geometry()`; `halved_floor_areas=False` in a call leaves the file as it is |
| A saved table keeps its values, and a warning says that they may be twice the real ones | The table does not say which version made its models, and its figures may be already in a report. Left out: to halve its columns in Wh/m2 and kWh/m2 when it is read | `accim/utils/session.py`, `_read_pickle()` |
| `show` goes at the end of the arguments of the three figures of `Table` | No published version has it, and the calls by position of accim 1.1.0 keep their meaning | The signatures, and `tests/core/golden/argument_places_1_1_0.json` |
| All the changes after accim 1.1.0 are in section 9.5, also those that correct what version 1.0 or 1.1 brought | The page sends a user of accim 1.1.0 to that section only. A user of an earlier version reads the sections in order, so they lose nothing | The page |
| `AddAccis` goes on ending without an error if the only input IDFs are output IDFs of accim 1.1.0 | It is as it was decided (the interface writes its models beside the input IDF), and its warning names them | `accim/sim/accis.py`, `leave_out(stem, error, stops=False)` |

## 2027-01-01 — The legends, the groups without a density and the rows without a value in the parametric module

- **Status**: provisional, of Claude Code (the author could not attend).
- **Context**: three points of `TODO.md` that waited for the author to say which ones, and the clusters with an empty output.
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| The legend of `plot_parametric_distributions()` is outside by default | With the name of the model of `wf1`, the violins of its page are a strip under it. The other grids of accim have it outside | `legend_out=False` in the call, or the default of the argument |
| At the right of the subplots, and not below them | It is where the other figures of the results have it, and it does not push the axis labels | `_legend_at_the_right()` and `_set_grid_size()` of `plotting.py` |
| A legend that takes more than half of the `figsize` goes beyond it: the image is wider than what was asked for | The alternatives are a legend over the subplots, or subplots without room. The subplots keep the size that was asked for | `_set_grid_size()` |
| The simulations of a group without a density are points, and a message names the group | They are results of the user that the figure did not show. A message alone would leave the figure without them | `_draw_group_densities()` |
| The letter in brackets after `<output>_<zone>` is of the zone, unless it is the unit of that output | The tables of results have no units in the default names, so the last pair of brackets alone would leave the energy of `OFFICE [A]` in J. A name of the user with its unit (`Heating energy_north [J]`) is read as before | `_OUTPUT_OF_A_ZONE` and `_LETTERS_OF_UNITS` of `hourly.py` |
| The rows without a value are left out of the clusters, and not kept with an empty `Cluster_ID` | The simulations that failed are left out already. The table keeps the labels of the rows, so the others can be found | `run_clustering()` |
| The best compromise is chosen among the solutions with all their objectives, with a warning | With one empty value, the distances of all the solutions of the front are empty, and the first one was given | `get_best_compromise_solution()` |
| The figure of the best solutions keeps an empty panel for the front of a weather file whose simulations all failed | The others have their solutions, and the panel shows that this one has none | `plot_best_compromise_solutions()` |

- **Left out**: to say in the figures of the Pareto front, of the parallel coordinates and of the robustness which points have no value (they are not drawn, as before); the run says which simulations failed and which outputs are empty.
- **References**: `tests/parametric_and_optimisation/test_review_2027_01_01_legends_units_and_empty_values.py`.

## 2026-12-31 — The automatic opening of the windows is the default of mixed mode

- **Status**: provisional, of Claude Code. Asked whether `ventilation_control` 4 becomes the default of mixed mode, in `AddAccis()` and in the models of the studies, the author answered "Haz lo que creas mejor, no te puedo atender".
- **Context**: since 2026-12-29 the defaults of `AddAccis()` for the outdoor temperature and the wind let the windows open in any weather. With 0, they open in full, so in cold weather the zones cool more than they need and the HVAC system
  heats them afterwards. The examples have 4 since that morning, and the mixed mode of the setpoints based on the PMV since 2026-12-29.
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| 4 in mixed mode and 0 in natural ventilation, which cannot have it | In a year of the sample model in five climates, with the same occupied hours outside the setpoints by their hourly means, the HVAC system uses 1 to 37 % less than with 0 (`DEVLOG.md`) | `accim.sim.generation.DEFAULT_VENTILATION_CONTROLS` |
| `AddAccis()` does not ask for it, nor stop without it, if it is the only argument missing | A default that must be typed is not one. The prompts still ask for it with the others, and take an empty answer | `accim.sim.accis.AddAccis`, `accim.sim.prompts` |
| `add_accis_to_idf()` leaves its models with 0 | It documents its start state, and who calls it relies on it, as with the other three defaults (2026-12-29) | - |
| `modify_accis()` gives the default to the zones in its first call after `add_accis_to_idf()`, and to a zone whose `hvac_mode` the call changes if it has the default of the mode that it had. Otherwise the zone keeps what it has | The two functions together are the way to do what `AddAccis()` does without its files. A value that is not the default is one that somebody chose. Of the default, nothing tells whether somebody typed it: with the HVAC mode changed, to give it is the likely intention, and a warning names the zones that go from 0 to 4 | `accim.sim.accis._default_ventilation_control` |
| The models of accim 1.0 and earlier keep 0; those of accim 1.1 follow the rule | The EMS code of the former cannot have the automatic opening. That of the latter can, and there `modify_accis()` gave 0 in every call, so the migration guide says it | the same |
| A study with `hvac_mode` 1 gives 0 to its simulations, if the zones have 4. And since 2027-01-01, one with `hvac_mode` 2 gives 4 to the zones of another HVAC mode that have 0 (see that entry) | Without it, a study of the HVAC modes would need the parameter of the ventilation control to run | `param_accis.modify_HVACmode` |
| `hvac_mode=[1, 2]` with `ventilation_control=[4]` leaves out the output IDFs of natural ventilation, as before | Who names the control knows which one it is. An alias (1, 4) of (1, 0) would write a file whose name says what it does not do | `accim.sim.generation` |
| A warning if the arguments of the opening factor are given and no window uses them | They act with 2 and 3 only, and with the new default more users can give them without any effect | `accim.sim.accis._warn_unused_opening_factor` |
| 4 stays the default after measuring where it does worse, with a warning in the guide | In 121 pairs of a year (10 models, 14 weather files, 7 comfort models). With `'default'` and no limits of temperature or wind, it uses less energy in 46 of 58 pairs and 1.2 % more at most, and never leaves more hours below the heating setpoint. With `'rule'` it is nearly a draw (of the 54 pairs in which something cools, less in 26 and more in 23). It does worse in heavy buildings occupied day and night with `'rule'` (15.6 % more in Seville, 11.2 % in Madrid and 12.0 % in Tampa, with no occupied hour outside the setpoints), and `ventilation_setpoint_offset=-2` gives it back | The same constant |

- **Left out**: 0 again, which overcools the zones and heats them afterwards with `'default'`; and 4 with `'default'` and 0 with `'rule'`, which would help only in those heavy buildings and give two defaults to one argument.
- **Not done**: the automatic opening in natural ventilation (HVAC mode 1), which would be a new option and not a default; and a mark in the EMS programs of who chose the control.
- **Consequences**: the results of the studies in mixed mode that do not vary the ventilation control change, and those of the scripts that call `add_accis_to_idf()` and `modify_accis()` without it; and the names of the output IDFs that `AddAccis()`
  writes without it have `VC_4`. For the former ones, `ventilation_control=0`.
- **References**: `tests/core/test_default_ventilation_control.py`, `tests/parametric_and_optimisation/test_default_ventilation_control.py`; sections 4.2.2 and 4.2.8.2 of the detailed use.

## 2026-12-31 — What the migration guide tells the users of accim 1.1.0

- **Status**: provisional, of Claude Code (the author could not attend).
- **Context**: section 9.5 was written entry by entry, with each change. Read from the side of a user of 1.1.0, and with the results of the
  same scripts in both versions, it was in no order of importance, it said "the results change" without a figure where the changes are the
  largest, and it had entries about code that no published version had.

| Choice | Why | To change it |
|---|---|---|
| A. Section 9.5 begins with the changes that move the results most, with their size measured in the sample model, in that order | A user reads the beginning. The largest one (the windows on the design days in full air-conditioning, -97 % in Seville) was in the second half of the list, without a figure. Left out: ordering the whole section by effect, which would break the references and the diffs of the other branches | The list at the beginning of 9.5 |
| B. Three entries are out of the guide: the zones sized without setpoints with an outdoor metric of the EMS, the error of a model prepared for a hook (code 404), and `cooling_setpoint_maximum` | They are about features that accim 1.1.0 does not have, or about models of the development of 1.2.0: no user of 1.1.0 can meet them. They stay in the changelog | Put them back from `git show HEAD:docs/source/9_migration_guide.md` |
| C. The page is called "Migrating from earlier versions of accim", and says at the beginning which section is for which version | It was "from accim 0.x to accim 1.0.0", so a user of 1.1.0 had no reason to open it | The first lines of the page |

## 2026-12-31 — The years of the hourly tables, and the outputs that the CSV files of EnergyPlus have out of place

- **Status**: the three points were proposed in [[../TODO.md]]; the choices of the table are provisional, of Claude Code.
- **Context**: the CSV files of EnergyPlus have no years; the eio file has them from EnergyPlus 9.0 on, and does not say if the model gave them or EnergyPlus chose them. A table with a wrong date is worse than a warning, and a warning about a right table is a defect too.
- **Choices**:

| Choice | Why | Left out |
|---|---|---|
| The first hour is still of 2023 (or of 2022, 2021 or 2024), and the years of the other run periods are counted from it | Those of the eio file would change the dates of every table, also those of the models without years, for which EnergyPlus writes 2017 or the year in which the run period begins on its day of the week | The years of the eio file as they are |
| The years of the eio file are taken for those of the model if one of them is not among those that EnergyPlus chooses (2007, 2010, 2011, 2013, 2014, 2015 and 2017; for a run period that begins on 29 February, 1992 to 2016) | It is the only thing that tells them apart without the IDF. Otherwise a run period that goes back is of the next year, as before | To read the IDF, which may not be beside the results, or may have been changed after them. It stays as before for a model whose years are all among those and go back without repeating dates |
| The files with ISO 8601 dates give the tables with their years | The user asked EnergyPlus for them, and they are in the file | The years of the other tables, 2023 on, which would throw away what the file says |
| A date of several run periods has a row for each one in the tables of days and months, and the table of the run period has one row for each simulation | Added together, a day would have the energy of two | One row, with the last run period: it would leave energy out |
| The outputs with a schedule are read from the ESO file only if its values, written as EnergyPlus does, are those of the CSV file, all of them | An ESO file of another simulation would give a table that seems right | To trust the name of the file, or its date |
| The outputs of each call with a schedule, and the files with the dates of `OutputControl:Timestamp`, stay as they are, with the warning | The steps of the systems are not whole minutes, and those dates are not those of the ESO file: there is no exact way to compare them | To read them without the comparison |
| Without the ESO file, an output with a schedule beside one of each call may have values of this one, without a warning (written in the docstring of `read_energyplus_csv()`) | The file does not say it. Of 21 simulations of the example files with such a pair whose values may be of either, 19 have no schedule: the warning would be false for them | The warning for all of them |
| The warning names only the outputs that are asked for, and that may have a value out of its place | An output whose schedule leaves out its only value is empty, as it has to be | The warning for every output with fewer values |
| The hours of the months and of the run periods that share dates are those of the eio file | The CSV file has each date once | A warning: the energy in it would be wrong all the same |

- **To change them**: `years_of()` and `_with_the_scheduled_values()`, of `accim.data.postprocessing.simulation_csv`; `_first_year()`, of `accim.parametric_and_optimisation.hourly`.

## 2026-12-31 — ESP CTE in the last timestep of the day, the hours of the static setpoints, and the comments of the EMS programs

- **Status**: provisional, of Claude Code (the author could not attend).
- **Context**: `CurrentTime` of the EMS is the end of the timestep, 24.0 in the last one of the day. The ventilation setpoint of ESP CTE had no value for it, and the zone took that of another one. The review of the other conditions on the clock and the calendar found three more things to decide.

| Choice | Why | To change it |
|---|---|---|
| A. `else` in the last branch of the hours of ESP CTE in `SetVST`, in every model | It was a value of another zone. The energy of a year changes by 0.4 % at most in the sample model, only with zones of several comfort standards occupied at midnight | `SET_VST` in `accim.sim.ems.program_lines` |
| The models of earlier versions keep their line until the code of their comfort standards is written again, and no warning names ESP CTE | A model does not change by itself, and the warning would be about one timestep a day that most models do not notice | `standards_with_other_ventilation_setpoint()` |
| B. The setpoints of ESP CTE, and of comfort mode 1 of INT EN16798 and INT ASHRAE55, keep `CurrentTime < 24`, without a line for the last timestep | Each zone keeps its own setpoints of the timestep before, which are those of the same hours of the night: the results are right. `else` would change the lines of `SetAST_CS0_0`, `CS1_0` and `CS2_0` of nearly every output IDF for nothing. What it would correct: with the limiter of the drift, its outputs of the target and of the limited hours do not count that timestep, and a hook that gives setpoints until 23:50 and none at 24:00 would leave its own (both only read, not measured) | `SETPOINT_LINES`: `else` instead of the last condition |
| C. The hours of the static setpoints still change one timestep early (`CurrentTime < 8`: at 7:50 with 6 timesteps an hour, at 7:00 with one); the user guide says it now | It has always been so, tests and `compute_setpoints()` have it, and `<=` changes the results of everybody who uses them: with it, in a year in Seville of the sample model in full air-conditioning, ESP CTE goes from 11,999.97 to 11,980.88 kWh of electricity of the HVAC system with 6 timesteps an hour (−0.16 %) and from 12,204.57 to 12,100.50 with one (−0.85 %), and AUS Williamson with 80 % and comfort mode 0.1 from 8,497.16 to 8,466.54 with 6 (−0.36 %) | The conditions `<` of `SETPOINT_LINES` and of `SET_VST` (`>= 7` is `> 7` then) |
| D. The programs of the EMS have no comments; what `WarnMissingHook` said is in an object `Output:PreprocessorMessage` | A `!` comments out the rest of a file in one line. EnergyPlus and eppy keep the object in any format, and EnergyPlus writes it in the `.err` file of each simulation, where the reader looks when something is wrong. Left out: a variable or a program with a long name, which says little | `MISSING_HOOK_MESSAGE` in `accim.sim.ems.hook_setpoints` |
| E. The same day in `cooling_season_start` and `cooling_season_end` of the setpoints based on the PMV is no cooling season | So it is in `AddAccis()` and in `Table`. Left out: a `ValueError`, as in `set_pmv_input_parameters()`, whose schedules cannot have a season without days; and the line in every model, which would change all their IDFs | `_add_programs()` in `accim.sim.pmv_index` |
| F. In a leap year with a weather file with 29 February, the cooling season of the setpoints based on the PMV begins and ends one day before the dates; the guide says it | `DayOfYear` counts that day (121 is 30 April), and the models with the ACCIS cannot have such a weather file (EnergyPlus refuses it with the adaptive comfort models). It is one day of each season, and only if the user has a file of a leap year that says so | The day of the year of each date, by the year of the `RunPeriod`, or `Month` and `DayOfMonth` in the program |

## 2026-12-31 — `run_ep()` with files whose names have accents

- **Status**: the change is the one proposed to the author in [[../TODO.md]], where it waited for a decision; it was done without
  it, as the author asked for the pending tasks to go on ("toma las decisiones por mí, registrando todo"). Provisional, of Claude Code,
  with the choices of the table.

| Choice | Why | Option left out | To change it |
|---|---|---|---|
| Relative paths, from the folder where EnergyPlus runs | They work in any folder, and nobody has to choose another one | The short names (8.3) of the folders, which not every drive has. A folder in ASCII such as `C:\Users\Public` or `C:\ProgramData`: results in a folder that others can read, and not every computer lets it be written | `path_from()` and `folder_of_runs()` in `accim/energyplus.py` |
| Without the warning of 2026-12-29 | It has no case left | To keep it for a case that cannot happen | - |
| Only the simulations that need it take other names; the others run with the command line of before | Nothing that works today changes | All of them the same way: one code path, but any defect in it would reach everybody | `cannot_write()` |
| One rule for all the versions: a character that is not ASCII, or a long path | 9.4 and 9.6 write 'Cádiz' as it is, but stop with it if the model has `Output:SQLite`. The versions that are not installed here are not a guess either | A rule for each version, or to look for `Output:SQLite` in the model | `opens()` |
| The files are copied and take their place at once (`os.replace`), not moved | A file that is moved keeps the private permissions of the folder of the temporary files. A copy that stops halfway leaves the file of before | `shutil.move` | `_replace_file()` |
| A file that cannot take its place makes the simulation fail, and is kept | The user would read the results of before as the new ones, as EnergyPlus alone does when the CSV file is open in Excel | A warning | `_run_and_clean()` in `accim/run/_simulations.py`; `run_simulation()` in the backend of the API |
| After an interruption, nothing is put in the working folder | The files are not complete, and those of before are | To put them, as EnergyPlus alone leaves them | `_run_and_clean()`; `stopped` in `_run_job_in_new_process()` |
| The files of before that the new simulation does not write stay, but for the CSV files if it fails, and the `.eso`, `.mtr` and `.dbg` ones if it works | It is what happens without accents: EnergyPlus 8.9, 9.4, 9.6, 25.1, 25.2, 26.1 and 26.2 delete those three when they have no values for them, and 25.1 none of the other 63 endings tried | To remove all those with the names of the simulation | `put_output_files()`, `_WITHOUT_VALUES` |
| A model whose `Schedule:File` would have a path with a comma, `;` or `!` is a `ValueError` (in a study, only if the file is not in the current folder: 2027-01-01) | The IDF file would be another model, which nobody can read, and it was written without a message | To give the object the path relative to the model, which `run_ep()` simulates: the model could not be saved in another folder without its file, which the absolute paths were chosen for | `_check_path()` in `accim/sim/schedule_files.py` |
| Two simulations with the same name are a warning, not an error | A call of today that repeats a simulation, or that wants only the last one, goes on | An error; or to add the name of the EPW to the prefix, which would change the names of the results of `run_simulations()` | `same_files_message()` in `accim/run/_simulations.py` |
| The processes of the API end when the one that called them is killed, with their simulations half done | The user stopped them, and EnergyPlus ends so with the default backend | To let them end and put their files, over those of a new call | `_end_with_parent()` in `accim/sim/energyplus_api/runner.py` |
| The results that earlier versions left with other names (`CÃ¡diz[...`) are not touched | They are files of the user. The guide says that they can be deleted | To delete them | - |
| A name that the output of the program cannot print is printed with codes | It stopped `run_ep()` before it simulated anything | To change the encoding of the output of the user's script | `say()` in `accim/run/_simulations.py` |

## 2026-12-31 — The values of a study that have to agree, and the limits of the custom model

- **Status**: provisional, of Claude Code, on an entry of [[../TODO.md]] whose definition of done was that the author says which ones.
- **Context**: `AddAccis()` and `modify_accis()` refuse some pairs of values, and `sampling_full_set()` leaves them out. The plans of the user, those of ranges and the optimisations simulated them: EnergyPlus stopped, or gave results of
  something else without a message. The limits of the custom model were not looked at anywhere.
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| The pairs are looked at when the model of a simulation has all its parameters, and a pair that does not agree is a simulation that fails | The parameters are written one after the other, so a pair can cross the old value on its way. It is what the module does with any simulation that fails: a row without results, with its message, or a candidate without objectives, and the study goes on | `param_accis.check_setpoint_pairs` |
| The values that a zone does not use are not looked at: the opening factor with its differences the other way round, only in natural ventilation and with the controls 2 and 3 of mixed mode; the window of the limiter, not in natural ventilation; the limits of the custom model, not with a slope of 0 nor with a last regime `'always'` | Measured: there, the results are the same with the differences in any order, EnergyPlus runs with the window, and the limits change no setpoint, so a study with them works today. Left out: to refuse them always, as `AddAccis()` does with the opening factor of mixed mode | The same, `_check_zone_ventilation` and `_check_zone_drift_window` |
| `ventilation_control` 2, 3 or 4 with `hvac_mode` 1 fails if the control is a parameter of the study, in any order. The model of the simulation says that the study wrote it | With the 0 that natural ventilation gives to the zones with 4, the row had the results of another one. Left out: to tell each modifier the names of the other parameters, which would not know those of `additional_params` | `param_accis._GIVEN_BY_THE_STUDY` |
| `set_parameters()` warns, and does not refuse, when some simulations of the study would fail: two ranges that overlap, or a value that does not agree with the one of the model | The rest of the study is right. The user knows it before the hours of simulation: a sensitivity analysis needs all its rows. Left out: an error, or an error only in the samplings of Sobol and Morris. No warning for two lists of options, whose bad combinations `sampling_full_set()` leaves out | `param_accis.warn_of_pairs` |
| Crossed limits of the custom model are an error in `AddAccis()`, also when the upper one is not given (it is 0) | The setpoint does not follow the outdoor temperature, which is what the custom model is for. A script that works with them has other setpoints than those it asks for | `accim.sim.arguments.check_custom_limits` |
| Two equal limits are not refused, and a slope with neither of the two limits is a warning | Equal limits are a way to have a constant setpoint. The warning is that of the slope and the intercept that are not given | The same, and `accim.sim.accis._warn_custom_model_without_coefficients` |
| `modify_accis()` refuses the two limits of the same call, and warns if the call gives only one of them | A script that changes them in two calls passes through a pair that crosses, and works today | `accim.sim.accis._warn_crossed_custom_limits` |
| A negative `max_wind_speed` or `min_outdoor_temp_offset` is refused by the modifiers, and not in the model of each simulation | They are single values, as `min_opening_factor`, which its modifier refuses. A model of accim 1.1.0 can have one, and a study that does not vary it goes on. Left out: an error of `set_parameters()`, which would stop the whole study for one option | `param_accis.modify_MaxWindSpeed` and `modify_MinOToffset` |

- **Not decided**, since the results of a study that works today would change or it would stop: a combination of comfort standard, category and comfort mode that `AddAccis()` refuses. (Decided on 2027-01-01, as provisional: see that entry.)

## 2026-12-31 — The warnings of accim show the line of the user

- **Status**: provisional, of Claude Code.
- **Context**: of the 235 calls of `warnings.warn` of the package, 113 had no `stacklevel` and most of the others a number written by hand. The warnings of `AddAccis()`, `modify_accis()` and the functions of the setpoints based on the PMV showed a line of accim.
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| The level is counted when the warning is given (`find_stack_level()`), as pandas does | The number of calls in between changes with the decorator of the old names, with which function of accim calls the one that warns and, until Python 3.11, with the comprehensions. Python 3.12 has an argument for this (`skip_file_prefixes`), but accim runs in 3.9 | `accim._stack_level` |
| The nearest line of the user, not the first one | If a hook of the user, or a class that inherits one of accim, calls accim, that is the line to correct | the same |
| Without a line of the user (a thread, another process, an event of a window), the line that warns | It is what Python does without a level. The first line out of accim would be one of `concurrent/futures/thread.py`, which says nothing | `accim._stack_level._FIRST_CALLERS` |
| The warning of a deprecated *name* keeps showing the line that has the name, also if it is of accim | Python hides the `DeprecationWarning` of the lines that are not of the script or of the notebook, so nobody sees that of an old name that only accim uses | `accim._deprecation` |
| That of a deprecated *value* (`hvac_zone_map`, the old names of the parameters in a dictionary or in a column) shows the line of the user | The value is of the user, who has to change it. That of `hvac_zone_map` was hidden | - |
| `<cell>:3:` in the pages of the documentation | The format of Python, with a name that does not change from one run to the next. The number says which line of the cell it is | `CELL_FILE` in `docs/prepare_parametric_notebooks.py` |

- **Not done**: a category of its own for the warnings of accim (`AccimWarning`, a `UserWarning`), with which one filter would hide all of them, now that a filter by module does not find them. Until then, the user filters by the beginning of the text, or with `catch_warnings()`.
- **Consequences**: who has `filterwarnings('ignore', module='accim')` sees the warnings again, and in a notebook they are shown each time that a cell is run. The pages of the documentation can have more warnings than before when they are run again.
- **References**: `tests/core/test_warning_places.py`; section 9.5 of the migration guide.

## 2026-12-31 — `'rule'` with ventilation controls 0 to 3 forgets after 24 hours what keeps the windows closed

- **Status**: provisional, of Claude Code (the author was not available). It was a proposal, not tried, of the same day.
- **Context**: with ventilation controls 0 to 3 the rule measures only with the windows open, so one bad measurement could keep them closed for weeks or for the rest of the year (`notes/code-review-2026-12-22.md`, 7.57). Ventilation control 4 does not have it: it forgets the flow of air that it measured after three hours closed.

| Choice | Why | To change it |
|---|---|---|
| 24 hours | What an opening measures is good for the same hours of the next day. With 3 and 12 hours the windows and the coil of the sample model always occupied take turns 1.2 to 3.1 times as often in Seville, London, Ahmedabad and Tampa (in Seville, 148 and 143 times a year, against 47), for 2.4 % less electricity at most; in the house, 3 hours use 7 % less electricity and leave 163 occupied hours more than 0.2 K outside the setpoints instead of 49, of 17,520. With 48 hours, the heavy building of Tampa gives the same (2,132 kWh), and the house uses 5,519 kWh instead of 5,480 and is cooled for up to 18 hours in a row with the outdoor air more than 4 K cooler, instead of 12.5. | `accim.sim.ems.window_rule.FORGETS_AFTER` |
| Only the hours with occupants count | Without occupants the windows are closed whatever the rule expects. Counting all the hours, an office forgot every weekend how much its surfaces fall when the windows open, and on some Mondays its zones went below their heating setpoint (in London, 1.0 occupied hours more than 0.2 K outside the setpoints instead of 0.3) | The line `if WinReason_<zone> > 0` of `rule_lines()`, and `occupied` in `_rule_ventilates()` of `accim/utils/verification.py` |
| It forgets only what keeps the windows closed: the drop, the excess, and the effect if it is less than 1/4 | A larger effect opens them, and that opening measures it again. Forgetting everything, the sample model with the hours of an office used 5,400 kWh in Seville instead of 5,316 (both counting all the hours) | `rule_lines()` |
| The effect is measured only with the surfaces 1 K or more warmer than the outdoor air | With less than 0.5 K, 18 of the 46 effects measured in the heavy building of Tampa were below 0.1, and 8 negative; from 1 K on, all were between 0.29 and 0.45. With the 24 hours alone, that building uses 2,243 kWh instead of 2,132, with 124 hours of cooling with the outdoor air more than 4 K cooler instead of 34. In the house it hardly matters | `accim.sim.ems.window_rule.LEAST_DIFFERENCE` |

- **Left out**: to keep the drop in condition 4, that of the cold, after the 24 hours. It corrects the same models, and avoids that in cold weather the first opening after forgetting takes a zone below its heating setpoint for a timestep: in a year of the sample model always occupied in London with category III, 28 timesteps more than 0.2 K below in its two zones, by 0.8 K at most, and 2 with it. It would use 1 % more electricity there (2,381 kWh instead of 2,358), and it is one exception more in the rule. Also left out: the 3 hours of ventilation control 4, whose opening is only as large as the zone needs, so trying costs little; a margin to open the windows as that control has (0.1 K), which would change the models without the defect; and to open the windows for a timestep to measure again, which would be another rule.
- **Consequences**: the results of the models with `'rule'` and ventilation controls 0 to 3 can change (no release has the mode), in those whose windows were closed for more than 24 hours with occupants; so do four golden files. The models made before keep the former program until `modify_accis(building, mixed_mode_control='rule')`, and check 2 of `verify_accim_simulation()` reports the timesteps in which the former rule kept their windows closed.
- **References**: `accim/sim/ems/window_rule.py`, `accim/utils/verification.py`, `tests/core/test_window_rule.py`; section 4.2.8.1 of the detailed use.

## 2026-12-31 — numba is given the functions of the Python of the process before the API of EnergyPlus is loaded

- **Status**: provisional, of Claude Code (the author was not available)
- **Context**: after loading the library of EnergyPlus in Windows, the first function that numba compiled stopped the process, because EnergyPlus brings another Python and LLVM took its functions (`DEVLOG.md` of the same day). accim avoided it only in its own hooks.
- **Decision**: `load_energyplus_api()` registers in LLVM the functions of the running Python, with `llvmlite.binding.add_symbol()`, a public function. The table of names of the library is read from its header with `ctypes`, since Python has no list of what it exports.
- **Alternatives considered**: to say it in the guide (the process closes without a message, and in a notebook everything is lost); to calculate a SET before loading the library (up to 16 s, and it only serves for the functions already compiled); to run every simulation with the API in another process (`run_simulation()` is for the current one: its hooks and its results are objects of it); `load_library_permanently()` with the library of the running Python (tried: LLVM looks first in all the libraries of the process).
- **Consequences**: 0.15 s in the first simulation with the API of each process, in Windows and with numba installed. It also serves the other libraries that use numba in the same process.
- **References**: `accim/sim/energyplus_api/runtime.py`, `tests/core/test_energyplus_api.py`

## 2026-12-31 — The schedules of a model with the names of those of accim, and the windows with which the automatic opening does not settle

- **Status**: provisional, of Claude Code, on five small defects that other works of the day found.
- **Context**: EnergyPlus does not take two schedules with the same name, whatever their types, and accim adds its own with fixed names. The automatic opening (`ventilation_control` 4, the default of mixed mode since that day) counts on windows
  whose area is in proportion to their opening factor, and nothing told the user when it was not. `reduce_runtime()` changed the dates of the run period and not its years.
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| A schedule of the model with the name of one of accim is used, whatever its type, and a warning says when its values are not those that accim needs | It is what accim has always done with a `Schedule:Compact`, without the warning. Left out: another name for the schedule of accim, which would change the models of the users who give their own `On 24/7` on purpose, and an error, which would stop the scripts that work with one | `accim.sim.hvac.schedules.give_schedule` |
| No warning for the schedules that the EMS sets (the setpoints and `Vent_Sch_<zone>`), nor for those that accim adds and nothing uses (`On`, the seasonal ones) | Their values do not matter: the results are the same with any | The same, `any_values` |
| The values of a `Schedule:File`, or of any schedule that accim cannot read, are a warning too | The user can look at them; accim cannot say that they are right | The same |
| The windows with which the automatic opening does not settle are a warning of `AddAccis()`, `modify_accis()` and the mixed mode of the PMV, and not an error, nor another ventilation control in their zones | The simulation ends, and the electricity of the HVAC system is nearly the same (1 % more in the worst case that was measured); what is wrong is the temperature of the zones. Who has these windows has to choose how to describe them | `accim.sim.ems.auto_opening.warn_openings_out_of_proportion` |
| The limits: an area that grows up to 1.6 % for each 1 % of the opening factor, and up to 0.3 % of it open at the opening factor 0 | Measured in a year of two models: up to there the windows open about as often as with an area in proportion (15 % more in one of the models at 1.6); with 1.7, 78 % more in that one; with 1.95, eleven times as often in both. With 0.3 % open, 1.7 and 1.8 times as often, and with 1 %, 4 times. The 0.3 % is also the opening that a zone has to need for its windows to open | `MOST_AREA_GROWTH` and `MOST_AREA_AT_ZERO`, in the same module |
| The program of the automatic opening does not correct the curve of the windows | It can be done, and was tried on the text of the output IDFs: `TODO.md` has it, with its figures. None of the files of DesignBuilder and examples of EnergyPlus that were looked at has an area that grows so fast; such windows come from an edit of the model | - |
| `VentCtrl` written by hand in a zone with the automatic opening is said in the guide, and the programs do not read it | With `'default'`, a condition in its two programs would be enough (tried: the same results to the last digit as with `modify_accis()`). With `'rule'`, the model has neither the rule of the other controls (101 lines for each zone, 10 state variables and a sensor) nor the program that starts its state. To write both rules in every model for an edit by hand is not worth it | - |
| `reduce_runtime()` writes the End Year in which the period ends, with a message, instead of asking for it | The dates that the call gives say how long the period is: a year at most. No caller gives the years, and the example files have 2002 in both | `accim.utils.editing._end_year` |
| A day that does not exist, or 29 February without a leap year in the run period, is a `ValueError` | EnergyPlus stopped with some, and simulated from 368 to 1,124 days with others, without a message | `accim.utils.editing.reduce_runtime` |
| The variable of the groups of `plot_parametric_radar()` among its `metrics` is a `ValueError` | An axis with the value of the group would say nothing. The figure stopped with it before, with another message | `accim.parametric_and_optimisation.plotting.plot_parametric_radar` |

- **Left to the author**: whether `vrf_mm` goes on opening in full the windows of DesignBuilder (`..._Win`), whatever part of them opens in the model. The guide says it now; `TODO.md` has the question.
- **Consequences**: no result of a model that runs today changes. The calls with one of these schedules or windows have a warning that they did not have; and those of `reduce_runtime()` with a run period of several years in the model simulate the days that they ask for, and not years.
- **References**: `tests/core/test_schedule_names.py`, `tests/core/test_auto_opening.py`, `tests/core/test_utils_editing.py`, `tests/parametric_and_optimisation/test_review_2026_12_29_parametric_figures.py`; sections 4.1.7, 4.2.1 and 4.2.8.2 of the detailed use.

## 2026-12-31 — The readers of the studies take the frequencies in any capitals, and the outputs of some options are empty in the other simulations

- **Status**: provisional, of Claude Code.
- **Context**: a study whose readers had `'hourly'` simulated everything and then failed; one with `drift_mode=[0, 1]` lost all the results of the simulations without the limiter if it read its outputs.

| Choice | Why | What was left out |
|---|---|---|
| The frequency is written as the ESO file has it when the readers are set, and not when the results are read | The error of a frequency that does not exist comes before the simulations, and besos compares the frequency with that of the model too | To compare without capitals in the reading, in a patch of besos |
| The reader of the user is not changed: the study has a copy with the right word | The user can use the same object in another study | To change it |
| The readers with a way of their own to read (the classes of the user, `SetComfort`, `WorstPeriodDeviation`) are left as they are | They can compare the frequency in their own way | To change the frequency of all of them |
| The key `*` with a frequency is a `ValueError` | besos looks for a zone called `*`, which no simulation has | To read all the zones as a list, or to make a reader of each one: the study would have other columns than those that the user wrote |
| The outputs of the limiter of the drift and of the outdoor metric are empty in the simulations without them, with a warning | As those of the windows: the simulation is right, and the rest of its outputs were lost | An error before the simulations |
| An optimisation refuses, before simulating, the functions that Python cannot send to other processes | It stopped without naming them, or did not end | To run it with one process, without being asked |

## 2026-12-31 — What identifies the functions and the files of a study in its checkpoints

- **Status**: provisional, of Claude Code (the author could not attend).
- **Context**: a resume gave the results of before after a change that it did not see (a helper module, the class of an object, a file of a table), or simulated everything again without a reason. It completes the choices of the same day about the checkpoints ("The algorithms of the optimisations have what they need, and a seed gives other candidates").

| Choice | Why | To change it |
|---|---|---|
| Of a module of the user, only what the function names | A module of helpers changes for other reasons (a path, the function of a figure), and each change would simulate the whole study again. Left out: its whole file, which is simpler and also sees what is called by a text (`getattr(module, 'name')`) | `checkpoints._taken_from_outside` |
| The functions of the installed packages are their name and the digest of the file of their module; those of accim, besos, platypus, numpy and pandas, their name | Their code, followed as that of the user, was up to 176 kB for each row. A new version of accim changes many files and few results, and what it writes in the model is in the content of the IDF. Left out: the version of each package, which stays the same while a package installed from a folder changes | `checkpoints._installed_code`, `_PACKAGES_OF_KNOWN_CODE` |
| What cannot be looked into is its class, and a warning says that a change in it will not be seen | The study can run. Left out: an error, and no message | `checkpoints._value_signature` |
| A checkpoint that has none of the simulations of a parametric run is renamed, and the run takes its path | As in the optimisations: the next `resume_from_checkpoint=True` finds the last study. Left out: another name for that of the run, as with a checkpoint of another plan that has some of its simulations | `CheckpointsMixin._checkpoint_path_of_run` |
| The results of the weather files and models that a run does not have stay in the checkpoint of the same plan | They can be hours of simulations | `signatures_of_others` in `run_parametric_simulation()` |
| Every value of a row, or option of a parameter, that is the path of a file counts with its content | A parameter can choose the file of a schedule, and only the function of the user knows it. Left out: a mark for those parameters, which the user would have to know and write | `CheckpointsMixin._files_digests` |
| The content of what a function opens, the modules that a plugin imports and the versions of the packages are not in the signature; the guide says it | They cannot be known without running the function. Left out: a signature with all the packages installed, which any `pip install` would change | - |

- **References**: `tests/parametric_and_optimisation/test_what_a_resume_sees.py`.

## 2026-12-31 — The algorithms of the optimisations have what they need, and a seed gives other candidates

- **Status**: provisional, of Claude Code. The author could not attend, and had asked for the decisions to be taken and written down.
- **Context**: a review of the parametric module found that three algorithms of `run_optimisation()` did not search as they should, that a resume could give the results of another study, and that the same seed gave other candidates by what was done with the
  folders. Correcting them changes the solutions of those three algorithms and, in all of them, the candidates that a seed gives. NSGA-II, the default, searches as before.
- **Choices**:

| Choice | Why | To change it |
|---|---|---|
| GDE3 has the differential evolution of platypus if all the parameters are numeric ranges and `population_size` is 4 or more | It is the algorithm; with the crossover of besos, it was worse than NSGA-II with the same evaluations | `algorithm_options={'variator': ...}`; `optimisation_algorithms.algorithm_arguments` |
| MOEAD divides each objective by its range among the solutions compared that no other one dominates | An energy in J beside a number of hours left only the first one. With the range of all of them, a few very bad candidates made an objective hardly count (a hypervolume of 3.35, and of 3.63 with the front) | `algorithm_options={'scalarizing_function': ...}`; `optimisation_algorithms.ScaledChebyshev` |
| CMAES sees each parameter between 0 and 1, and `sigma` is a fraction of the ranges | Its first steps were 0.5 in the units of each parameter | `optimisation_algorithms.algorithm_types` |
| An error before the run if the algorithm cannot solve the problem (maximised objectives, constraints, sizes) | Some stopped in the middle of the run, and CMAES gave a minimum where a maximum was asked for | `optimisation_algorithms._check_optimisation_algorithm` |
| The names of the folders do not take the random numbers of the algorithm | To repeat an optimisation, whatever is kept of it. A seed of an earlier version gives other candidates, once | `patches._ensure_folder_names_leave_the_seed` |
| The signatures of the checkpoints have the code of the functions of the user; those of earlier versions are run again | With the name alone, a function that had changed gave the results of the old one | `checkpoints._value_signature` |
| `merge()` computes one front only for sessions with the same objectives and constraints; with other ones, each row keeps the status of its session, with a warning | A candidate of the session without a constraint was never optimal, as nobody knows whether it meets it | `main._pareto_of_merge` |
| The checkpoint of another study is renamed, not replaced | It can be hours of simulations | `checkpoints.CheckpointsMixin._set_checkpoint_aside` |
| With several processes, `keep_sim_files='non-dominated'` deletes at the end of each generation | No process has the evaluations of the others while it runs | `patches.FoldersOfDominated` |

- **Not done**: IBEA with simulations that fail, which count as 1e30 and spoil its ranges: the docstring says it.
- **References**: `tests/parametric_and_optimisation/test_review_2026_12_31_optimisation.py`, `test_optimisation_algorithms.py`.

## 2026-12-31 — Each output of a study is read once, and the monthly outputs weigh their days

- **Status**: the two changes are those proposed in `TODO.md` on 2026-12-29; the choices of the table are provisional, of Claude Code.
- **Context**: the tables of `select_outputs()` have a row for each IDF that has the output, because `set_output_meters_to_idf()` and the preflight write the outputs of each model from them. `set_output_readers()` made a reader of each row, and all the simulations read all the
  readers. In a study of two models (EnergyPlus 25.1), one of them with gas, the results had 8 columns for 5 outputs, and the simulation of the model without gas failed.

| Choice | Why | To change it |
|---|---|---|
| The rows with the same output, name, zone, frequency and function are one reader, whatever IDFs they name, also if they are of the same one | They give the same values in all the simulations. The rows that differ in something (two functions) are still two columns | `_rows_of_each_reader()` |
| The rows stay in the tables of `select_outputs()` and only `set_output_readers()` puts them together | The outputs are written in each model from its rows. Left out: a table with a row for each output, which would need a list of IDFs in a cell | `select_outputs()` |
| A `print` that begins with `[set_output_readers]`, and not a warning | It is the normal case of any study of several IDFs, not something to correct; other functions of the study print so | `set_output_readers()` |
| An output that the rows only give to other IDFs is NaN in the simulations of an IDF without it, and the message names it | The simulations are right, and the rest of their outputs were lost. Left out: 0 (a model without a gas meter uses none, but a zone that does not exist is not at 0 °C, and a sum would hide it), and an error before the simulations (a study of models with other zones could not be made) | `_ReaderThatMayBeEmpty` (`worker.py`) |
| The objectives and the constraints of an optimisation stay an error | An algorithm would take NaN for a result; the evaluations of the other IDFs go on | `set_evaluator()`, `may_be_empty` |
| An output that the rows give to the simulated IDF stays an error | A wrong name or a model without its outputs must be seen | `_reader_for_idf()` |
| `minimize_outputs` with another number of values than outputs is a `ValueError` that lists the outputs | Who wrote a value for each row has more values than outputs now, and the values could go to other outputs. Left out: to take the number of values of before | `set_problem()` |
| The hourly tables take the columns of hourly values with some empty cells, and their hours are NaN | They are the simulations without the output, and the values of the others were lost without a word. Left out: a message for each column | `identify_hourly_columns()` |
| The results of a resumed run have only its own outputs, and not the columns of the checkpoint's other outputs | They were empty in all the rows of the run, and a script with a name of before got NaN instead of a `KeyError`. The results of the checkpoint stay in its files | `_merge_parametric_batch_pickles()` |
| `run_sensitivity_analysis()` leaves out an output with empty values, with a warning | With Sobol, SALib gives zeros for it. Left out: an error, which would leave the other outputs without their analysis | `run_sensitivity_analysis()` |
| The mean of an output that is added up (energy, hours), asked for with `agg_funcs`, is the plain mean of its values, in all the files | It is the mean energy of a month; with weights it is not the energy of anything. In the files without hourly outputs, which gave tables since 2026-12-29 only, it had the weights | `_weight_the_averages()` |
| The weight of a month is the hours that it has in the run period | That is what its value is the mean of. Left out: the days of the calendar month (31 for the 10 days of August of a run period that ends that day) | `_weight_the_averages()` |

## 2026-12-31 — `Table` divides the occupants of the old CSV files, and compares only the same simulations

- **Status**: provisional, of Claude Code (the author cannot attend). It replaces the first choice of the table of 2026-12-29 ("`Table` reads
  the `People Occupant Count_<zone>` of the CSV files of earlier versions as they are, without a warning").
- **Context**: the entry of `TODO.md` "`Table`: two things that it could say".

| Choice | Why | What was left out |
|---|---|---|
| The occupants of the CSV files of accim 1.1.0 or earlier are divided by the timesteps of each row if the IDF beside the file says that they were added up, with a warning; there is no argument for it | As the floor areas. The IDF says it, and the division is exact | An argument (`summed_occupants`) for the files without their IDF: they get a warning, and dividing a column by hand is one line |
| What cannot be checked, or divided, stays as it is, with a warning | The rest of the table is right, and the user knows which files | To leave those columns without value (NaN) |
| The timesteps come from the eio file before the IDF | EnergyPlus uses another number in some cases: 6 with `Timestep, 7`, 20 with `ConductionFiniteDifference`, 1 with some modes of `PerformancePrecisionTradeoffs` (measured with 25.1) | The IDF only |
| The cells of two categories without the same simulations, or the same hours, have a warning **and** no comparison (NaN); their sums stay | The entry proposed the warning only. A table goes to Excel or to a figure without its warnings, and the comparison is false; it is what was decided on 2026-12-29 for the run periods of other months | The warning only; or no value in the sums too |
| Two categories are matched by the variables left out of which they have some value in common | The others change with the category (`VC_0` and `VC_4` in two HVAC modes, or the categories of two standards), and would always differ | To match all of them: false alarms. **Not seen**: two categories simulated in the same number of cities, with none in common |
| The hours of each simulation are counted, not matched one by one, and a leap day more or less is alike, in February and in run periods | It is enough for the shorter run periods, also in the monthly and run period files, which do not say their dates; and there are EPW files of leap years | To match the dates. **Not seen**: two categories simulated on other days of the same month, as many in each one |
| The categories of other months have the warning of those in no row together, without the advice to gather or to leave out the dates | With it, January would be compared with February | The same advice as for the other variables |
| The ventilation control is not in the rows if the HVAC modes are gathered and each mode has one | The names of the categories and of the columns do not change (`HM_0`, `1-(HM_2/HM_0)`), nor do the calls | To gather it too: the categories would be `HM_0[VC_X`, and `baseline='HM_0'` would be an error |
| Any other variable that changes with the categories only gives a warning, which says what to gather or to leave out | `CAT` changes with the standards on purpose: only the user knows whether they can be compared | To leave them out as well |
| A file that is twice in `datasets` is read once, without a warning; the files with the same name in several folders are all read, with one | The first is the same simulation. The others may be other simulations, and `Table` has nothing but their names | An error |
| The figure with a baseline tells the points of simulations with other hours, but draws them | The point shows the two values, as the wrangled table does; a point that is missing would not be seen | To leave them out |
| `NS_X` and `NS_new` (or two EPW files with the same parts in their names) are in rows of their own only if there are rows that nothing else tells apart | The tables in which each category has its suffix stay as they were | To take every suffix as a variable that changes |

- **Consequences**: comparisons that had a number have none in incomplete designs; the tables of the simulations with and without suffix have one
  more variable in their rows. The complete designs do not change.

## 2026-12-31 — The figures of the parametric module: the unit is in the names, and the groups have a second cue

- **Status**: the five points were proposed in [[../TODO.md]]; the choices of the table are provisional, of Claude Code.
- **Choices**:

| Choice | Why | Left out |
|---|---|---|
| The unit of each column is that of its name (`_kWh/m2`, `[kWh/m2]`, `[J]`), and without unit that of its table | It is what is left of the normalisation in the files, and it is right also for a column added afterwards | To write the state in the files: those of before would not have it. To take a loaded table for normalised if some of its names say so: a column in J added to it would be drawn wrong |
| The resource of a meter says if it is energy | The names of the meters of EnergyPlus are a closed list, of 9.1 to 26.2. A custom meter with another name goes by its words, as before | The place ('Facility') as a word of energy only with some resources: the list of the resources is needed too |
| The water and the emissions keep their values and their names in `normalize_outputs()` | It converts energy | To divide them by the floor area (m³/m²): it would be another unit without saying it |
| The scale of the front is that of each figure (one for each weather file) | It was so with all the solutions. One scale for all the figures would leave the front of a mild climate in one colour | One scale for all the weather files |
| `share_color_scale=True` by default for the hexagons, with the same hexagons in all the panels | The heat maps and the contours do it since 2026-12-29. With hexagons of another size, equal counts are not equal densities | One scale with the hexagons of each panel |
| Twelve colours: the first six of Okabe and Ito, which the hourly figures use, and six chosen by computation | The yellow of Okabe and Ito has a contrast of 1.3 to 1 with white, and black is the colour of the texts and the edges | The eight of Okabe and Ito; tab10 with a second cue only, which leaves two groups with one colour |
| A second cue in all the figures with groups, by default | The colour alone is not enough on paper in black and white either | An argument to ask for it: who needs it would not know that it exists |
| The markers of `plot_hourly_scatter()` begin at `marker_size` 9 (3 points across) | The shape of a smaller point is not seen; the default is 1 | Larger points by default, which would hide the clouds |
| The colours that the user gives to matplotlib (`axes.prop_cycle`) are used first | They were used until now | - |
| The default name of the image of the front has `_` where Windows takes no character | On Linux the names with ':' change too, but a study gives the same names in every system | Only on Windows |

- **To change them**: `GROUP_COLOURS`, `GROUP_MARKERS`, `GROUP_DASHES` and `GROUP_HATCHES`, of `accim.parametric_and_optimisation.hourly_plotting`.

## 2026-12-31 — The examples in mixed mode open the windows only as much as the zones need

- **Status**: that the examples of mixed mode take the automatic opening is of the author (2026-12-30: "sí" to the proposal); which notebooks, provisional.
- **Context**: with ventilation control 0 and the defaults of `AddAccis()` since 2026-12-29 (a minimum outdoor temperature offset of 50 K), the windows of mixed mode open in full in cold weather too. A row of the notebook of the setpoints of the SET heated
  798 kWh in the year, 567 of them in hours with the windows open.
- **Choices**:

| Notebook | Choice | Why |
|---|---|---|
| 02, 11 and `wf2` of the parametric module, and the registry of comfort standards | `ventilation_control` 4, named in the notebook | They are about mixed mode |
| 00, 01, 04 to 08 and 10 | 4, without naming it since it is the default (the entry above); that morning, `modify_VentCtrl(building, 4)` after the study is created | Their custom model is in mixed mode by default (`script_type='vrf_mm'`), which they did not say. The heating is one of their two objectives: 284 to 43 kWh in the high-performance model, 297 to 99 in the base one and 7,509 to 7,462 in the low-performance one (Seville, one point of the study), with 1 to 2 % less electricity in the first two |
| `wf2`, although it follows an example of a paper | 4, saying that the accim of the paper did not have it | It is an adaptation already, with another building |
| 09 | Only its page, run again | It simulates nothing: it reads the results of 02 and 07 |
| The case study of the research paper and the full example of the IBPSA webinar | No change (0) | They reproduce something published |
| `using_addAccis` | No change (2) | Its example is about that control and its arguments |
| `wf1` and `wf4`; 03, `wf3` and `wf5` | No change | Full air conditioning |
| `using_morph_epws` | No change (0) | Natural ventilation only (HVAC mode 1), where control 4 does not act |

- **Not decided** then: the default ventilation control of the custom model of the studies and of `AddAccis()`, which is the entry above.

## 2026-12-29 — "Sí a todo": the size of the HVAC systems, comfort mode 1 and other answers of the author

- **Status**: accepted by the author, who answered "sí a todo" that evening to a list of eight questions, each with what
  Claude Code proposed; the choices of the second table are provisional, of Claude Code.
- **Context**: the questions that the reviews of that day had left in [[../TODO.md]]. The first one was the commit and the
  publication of the work of the day. The others change results, output models or defaults, so they waited.

| Question | Answer | Where |
|---|---|---|
| The size of the HVAC systems, which EnergyPlus calculated with the setpoints of an outdoor mean of 0 °C | With the mean of the design day, in all the comfort standards, for the VRF systems of accim whose supply air temperature is that of a temperature difference; the other systems keep the size of accim 1.1.0 (the second answer of the author, 2026-12-30: see the consequences) | `accim/sim/ems/design_day_mean.py` |
| The arguments that a parametric study does not vary | The defaults of `AddAccis` (0.1 K, 50 K and 50 m/s; they were 0.25, 7 and 6) | `accim.parametric_and_optimisation.funcs_for_besos.param_accis.set_default_arguments` |
| Comfort mode 1 of EN 16798-1 and ASHRAE 55 (1 and 2) out of the applicability limits from 7 to 15 h, when the CTE has no cooling | A ventilation setpoint of 22.5 °C plus its offset, as ESP CTE (0), and not the middle of 20 and 50 °C | `accim.sim.ems.program_lines.SET_VST` |
| The default of `ventilation_control` in the mixed mode of the setpoints based on the PMV | 4, the automatic opening | `accim.sim.pmv_mixed_mode.DEFAULTS` |
| The outdoor mean of AUS DeDear (14), whose paper does not give its weights | The running mean with α = 0.6, as 15 and 16, of the same laboratory | `accim.sim.ems.standard_lines.BUILT_IN_METRICS` |
| The small things of the figures, the tables, the parametric module and others | As each entry proposed (below) | - |
| The zones that nothing cools | Nothing changes: section 4.2.8.3 of the detailed use recommends the ventilation control 4 | - |

The choices of Claude Code in what was accepted:

| Choice | Why | To change it |
|---|---|---|
| The mean of the design day is that of the previous one, since EnergyPlus repeats each design day until the building converges, and the temperature of its first timestep on the first of them | All the running means of a day that is repeated are its mean. It needs neither the weather file nor the objects of the design days, and it takes the design days made from the weather file too | `accim.sim.ems.design_day_mean.program_lines` |
| It gives its value to the sensors RMOT and PMOT, and not to other variables | All the programs of accim read them, and those that a user adds. EnergyPlus gives them their values again at each timestep | The same |
| The end of the sizing is a variable that `InitASTvariables` sets at the beginning of each environment, not a flag of EnergyPlus | EnergyPlus sizes the zones before its first environment, and the EMS has no flag of it in the versions that accim takes | `SIZING_DONE`, of that module |
| The models of accim 1.0 and 1.1 keep their size with `modify_accis`, unless they get an outdoor metric of the EMS | As with the comfort standards of the same day: a model of a published version does not change its results in silence | `accim.sim.ems.design_day_mean.add_design_day_mean` |
| The ventilation setpoint of 22.5 °C is for the ventilation controls 0, 2 and 4, whose setpoint is that of the EMS variable `VST`; 1 and 3 have the heating setpoint as before | They open from the heating setpoint, whatever the cooling one is | `accim.sim.ems.program_lines.VST_WITHOUT_COOLING` |
| The systems are told apart when the ACCIS are written: those of the design days are the models with the VRF outdoor units of accim whose `Sizing:Zone` objects all have the temperature difference | It is the only case in which the air flow follows the load and the size had been measured to be enough. The program `SetDesignDayMean` is in all the models: in the others it gives 0 °C, as EnergyPlus does, also to the comfort standards whose mean the EMS calculates | `accim.sim.ems.design_day_mean.sized_with_the_design_days` |
| In a study with the parameter `comfort_standard`, or with those of the outdoor metric of the custom model, on a model of an earlier version, all the runs are sized as this version sizes the model | The runs whose mean the EMS calculates get it with the code of that mean, so the others would have been sized in another way in the same study. A warning says it, if the size is that of the design days | `_size_with_the_design_days`, of `accim.parametric_and_optimisation.funcs_for_besos.param_accis` |
| The models of an earlier version that get an outdoor metric of the custom model get only its branch in `SetVST` and in the hour counters, and keep the rest of the code of their version | A model of a published version does not change its results in silence | `_set_custom_model_lines`, of `accim.sim.ems.outdoor_metric` |

- **E-F1 measured again**, with the HVAC systems sized with the outdoor mean of the design day (`tests/core/test_pierce_set.py`): the SET of pythermalcomfort minus that of the Pierce
  model of EnergyPlus, on average in the year, is −0.031 K at 1.06 met, −0.311 at 1.1 and −0.937 at 1.2 standing, and −0.094, −0.376 and −1.008 sitting (0.18, 0.62 and 1.51 K at most standing,
  and 0.33, 0.76 and 1.65 sitting). The means change by 0.001 K at most and the largest differences by 0.02 K.
- **Consequences**: the autosized capacities, and with them the energy, of nearly every output IDF with those VRF systems change (17 % less cooling
  capacity and 11 % less electricity in a year of the sample model in Seville), and so do the results of comfort mode 1 of 1 and 2 out
  of their limits, of 14, and of the studies that do not vary those arguments. **The author accepted the size with what had been measured with the VRF systems of accim** (no occupied
  hour more than 0.5 K above the cooling setpoint with either size); the review found afterwards that the systems sized with a supply air
  temperature lose more capacity, and that those of a model in mixed mode (`'ex_mm'`) leave the zones above it in many more hours (15 to 704 of
  6,240 in Seville with packaged units). Asked again, the author chose on 2026-12-30 to size with the design days only the VRF systems of accim with a temperature difference,
  and to leave the others as in the published versions. The alternative was the new size for all of them, with the guide saying to raise the `Zone Cooling Sizing Factor` of the
  `Sizing:Zone` objects: with 1.5, 58 and 70 hours instead of 704 and 462 in Seville and Chicago; with 2, 5 and 13. The saving of the new size was 0 to 5 % there.
- **References**: `notes/code-review-2026-12-22.md` (7.39); `tests/core/test_outdoor_metric_sizing.py`,
  `tests/core/test_setpoints_of_every_standard.py`, `tests/core/test_comfort_standards_of_their_papers.py`.

## 2026-12-29 — `ventilation_control=4` is the default of the mixed mode of the setpoints based on the PMV

- **Status**: the default, of the author ("sí a todo", 2026-12-29, to what [[../TODO.md]] proposed); the rest, provisional,
  of Claude Code.
- **Context**: since the same day that mixed mode had the automatic opening of the windows as an option, and its default was
  the opening factor by the difference between the temperatures (2). No published version has this mixed mode, but there are
  models that the development version wrote.

| Choice | Why | To change it |
|---|---|---|
| The line `set ventilation_control_<zone> = ...` is always in the inputs of a zone, and a zone without it has 2 | The line of the default was left out, so the models that exist have no line and mean 2. If the line of the new default were left out, a model would change from 2 to 4 by itself, or 2 would have to be written as the exception and nothing would tell the old models. The cost: a line and an EMS global variable in each zone | `accim.sim.pmv_mixed_mode._input_lines`, `mixed_mode_zones` |
| Without `mixed_mode=True`, `ventilation_control=2` is the `ValueError`, as `mixed_mode_control='rule'` | The rule is that of the other argument: a value that is not the default has been asked for, and it would do nothing. The default is always given | `check_call` |
| An argument of the opening factor with another value than its default, in a zone without ventilation control 2, is a warning that names the arguments and the zones | With the former default they worked without saying the ventilation control, so whoever gives them alone would get nothing from them. Not an error: the model is right, and they count when the zone gets 2 (their lines are in it). Nor does it take them as asking for 2: that would make the ventilation control depend on another argument. `AddAccis` says nothing in the same case (see below) | `_warn_unused_opening_factor` |
| In a parametric study, the same warning, in `set_parameters()`, if no zone of its models can use them | The simulations that differ only in them would be the same, and that is known before they run. With 2 among the values of `pmv_ventilation_control`, or in the model, there is none | `check_parameters` |
| A second call with `mixed_mode=True` that does not say the ventilation control gives 4, also to a model with 2 | As with the other inputs: they become those of the call. Without `mixed_mode`, the model keeps the one that it has | `add_mixed_mode` |
| In the interface, the three fields are enabled with ventilation control 2 only, and are neither given nor checked with 4; a session of before, without the field of the ventilation control, has 2 | A field that does nothing looks as if it did something. What the user saved keeps its results | `accim.gui.forms.pmv_mixed_mode_arguments`, `current_names` |
| In the golden master, `s10` and `s11` say `ventilation_control=2` | They are about the opening factor; `s12` has the automatic opening | `tests/core/golden_master/configs.py` |

- **Alternatives considered**: to write the version of accim in the model, and to read the default by it (nothing else needs
  it).
- **Consequences**: it replaces the row "The default stays at 2" of the entry "The mixed mode of the setpoints based on the
  PMV has the automatic opening of the windows". A script that called these functions with `mixed_mode=True` and the
  development version gets the automatic opening from now on.
- **References**: `accim/sim/pmv_mixed_mode.py`, `accim/gui/forms.py`, `accim/gui/app.py`,
  `accim/parametric_and_optimisation/main.py`; `tests/core/test_pmv_auto_opening.py`, `tests/core/test_pmv_mixed_mode.py`,
  `tests/parametric_and_optimisation/test_pmv_mixed_mode_parameters.py`.

## 2026-12-29 — With EnergyPlus before 9.6, the setpoints of the index start from the operative temperature of its PMV

- **Status**: provisional, of Claude Code (the author accepted to correct it; [[../TODO.md]] proposed another way).
- **Context**: with EnergyPlus 9.4 the mixed mode of the setpoints based on the PMV held the zones worse. The PMV of a
  timestep has there the air temperature of the timestep before and the radiant temperature of its own (exactly, with 8.9,
  9.0 and 9.4; not so with 9.6, 25.1 and 26.2), and the EMS turned the setpoints of the index into temperatures from the
  operative temperature of the zone.

| Choice | Why | To change it |
|---|---|---|
| They start from the operative temperature of the zone with the air temperature of the PMV, which comes from the operative and the radiant temperature of the People object | It is exact, needs no state, and is that of the zone where the PMV has the air temperature of its timestep: the program is right in a model that is updated to a later version. The operative temperature of the timestep before, which [[../TODO.md]] proposed, is 0.04 K from it on average, needs a state and would be wrong in that model | `accim.sim.pmv_mixed_mode._temperature_lines` |
| The version of the model (its object `Version`) says whether the lines are written | So the models of EnergyPlus 9.6 and later do not change. Written in all of them, they would add two or three sensors, a variable and an output to each zone for the same results | `_has_older_air`, `FIRST_VERSION_WITH_PRESENT_AIR` |
| 9.1 to 9.3 and 9.5, which are not installed and were not tried, have them | They are right with both PMVs | `FIRST_VERSION_WITH_PRESENT_AIR` |
| Not from the radiant temperature that the EMS reads | From EnergyPlus 9.6 it is that of the timestep that begins, while the other temperatures are those of the one before (measured): in an updated model the setpoints would be up to 0.29 K off | `_temperature_lines` |
| A new output, `Operative Temperature of the Index_<zone>`, at timestep frequency | Check 2 of `verify_accim_simulation()` needs what the EMS started from | `OLDER_AIR_OUTPUTS` |

- **Consequences**: the models of EnergyPlus before 9.6 with `'rule'` or with the automatic opening in this mixed mode
  change; those with `'default'` and ventilation control 2 do not. What is left of the difference between 9.4 and 25.1 is of
  the mean radiant temperature, from which the automatic opening takes the air temperature that the zone needs: the EMS of
  9.4 reads that of the timestep before (given that one, 25.1 holds the zones as 9.4 does). The automatic opening of the
  ACCIS has it too. It is left as it is: at the calling point of these programs, the EMS of 9.4 does not have that of the
  timestep that begins.
- **References**: `accim/sim/pmv_mixed_mode.py`, `accim/utils/verification.py`; `tests/core/test_pmv_auto_opening.py`;
  section 4.8.3 of the detailed use.

## 2026-12-29 — With the automatic opening of the ACCIS, `'rule'` closes the windows by what it expects of them, not by what the zone is at

- **Status**: provisional, of Claude Code. It was in [[../TODO.md]] as something to measure.
- **Context**: with `ventilation_control=4`, the first timestep of an opening opens the windows about a third of what the zone
  needs. Where the ventilation setpoint is about 1 K below the cooling one, a zone that its coil kept at the cooling setpoint
  went above it in that timestep, which closed the windows; the coil worked for a timestep, and they opened again. In a year of
  the sample model with the category A of ISO 7730, 2,715 of the 5,639 openings of four climates lasted one timestep. With the
  hours of an office, whose zones are above the cooling setpoint when their occupants arrive, also 568 of 2,422 with the static
  setpoints of category II of EN 16798-1.

| Choice | Why | To change it |
|---|---|---|
| With the windows open, condition 5 is only what the EMS expects of them, during the whole opening | 44 of 2,968 openings last one timestep; 0.3 to 2.5 % less electricity, and 10 hours more than 0.2 K above the cooling setpoint instead of 416. With the usual adaptive setpoints nothing changes (less than 0.05 % of the electricity). It takes a condition away, and has no parameter | `accim.sim.ems.window_rule.automatic_rule_lines()`, and `_automatic_ventilates()` of `accim/utils/verification.py` |
| No limit of time, as the half an hour of the mixed mode of the PMV has | With that half an hour as it is, the openings of one timestep in Tampa (category I of EN 16798-1) went from 44 to 120, since it has the margin to open the windows also while they are open. Without the margin it gives nearly the same years as this, with one more state for each zone and a number | The same |
| What is expected counts on how little the windows open in a calm | The opening counts on a tenth of the largest flow of late or more, so in a calm the windows open a part, and the EMS expected of them what they take away open in full. Without this, a zone whose wind stops could stay up to 2.7 K above its cooling setpoint for hours, with its windows open (seen in the Erl interpreter, with a zone made for it). In the years simulated it changes nearly nothing | The lines of `AutoCalm`, the same function |
| The mixed mode of the PMV keeps its half an hour | Measured there on 2026-12-31. In a year of the sample model in Seville, the condition of the ACCIS gives the same (567 openings, 38 of one timestep, and 6,759 kWh, against 571, 45 and 6,762). In a year of the house it gives fewer openings (2,164, 667 of one timestep, against 2,306 and 822) and the same electricity, but 2.67 hours more above the cooling limit (51.83 against 49.17), more than the 2 that were set before measuring. The condition of the ACCIS has less code (a constant, a state, a function of check 2 and an argument) at that cost | `accim.sim.pmv_mixed_mode.JUST_OPEN` |

- **Consequences**: the output models with `ventilation_control=4` and `'rule'` change (no release has them). In a building
  whose windows get little wind (the sample house), the openings are fewer and the electricity is the same, but the zones are not
  held better.

## 2026-12-29 — The occupants of a zone are their mean, what was not simulated has no value, and the figures say what they leave out

- **Status**: accepted by the author on 2026-12-29 ("sí a todo", the entry of [[../TODO.md]] on the figures and the tables); the choices of
  the table are provisional, of Claude Code.
- **Context**: `notes/code-review-2026-12-22.md`, 7.34.

| Choice | Why | To change it |
|---|---|---|
| `Table` reads the `People Occupant Count_<zone>` of the CSV files of earlier versions as they are, without a warning; the documentation says it | Nothing in a CSV file says whether its model added them up. The IDF beside it does (the field of the output), so `Table` could divide them when it finds it: it is proposed, not done | `accim.data.postprocessing.table_stages`, as `zone_geometry` does with the floor areas |
| A model that has the output already gets the type of this version when the ACCIS is added again | An output IDF has to be the same as that of the model without the ACCIS | `accim.sim.ems.objects._add_output_variable` |
| In `'pivot'`, the run period is still the sum of the months that a simulation has, but it is not compared with that of other months | The sum is right (runs of winter and of summer); the comparison is not | `Table.wrangled_table` |
| A misspelt name in an order is a warning, and an order without any of the categories is an error | A script may have one order for several studies, some of whose cases are missing. For the same reason, a name that is one of those of the `labels` of the argument gives no warning in the hourly figures if no group is left out | `accim.data.postprocessing.main._in_order`, `accim.parametric_and_optimisation.hourly_plotting._ordered` |
| The outputs of the hook of the PMV are `Hook_PMV` and `Hook_saturated (h)` | As `ATHB_PMV` and `ATHB_saturated (h)`. With their EMS names, `HookPMVsaturated (h)` contains `HookPMV`, and the figures take the columns whose names contain the name given | `accim.data.postprocessing.optional_output_columns.ZONE_OUTPUTS` |
| Only the names of the data are written as they are; the labels of the user go to matplotlib as they come | They may have a formula on purpose (`$T_{op}$`) | `accim.data.postprocessing.figure_texts` |
| The figures with two or more secondary axes are widened, and the axes placed from the size of their texts | With a fixed distance (15 % of the width of the subplot) the texts overlapped in the narrow subplots; without more width, the axes would take it from the subplots | `accim.data.postprocessing.main._place_secondary_axes` |
| Without `supxlabel`, a label that says what is on the axis, and an empty text for none | A figure without the name of its axis cannot be read | `scatter_plot`, `scatter_plot_with_baseline` |

- **Alternatives considered**: to make a misspelt name an error; to escape the `$` in every text.
- **Consequences**: that field of the output IDFs and the golden files change; two figures of the notebooks change their look
  (`full_example_IBPSA` and `using_Table`, those with two secondary axes).
- **References**: section 9.5 of the migration guide; `tests/core/test_hour_counters.py`, `tests/core/test_table_pivot.py`,
  `tests/core/test_table_optional_outputs.py`, `tests/core/test_review_2026_12_29_table_figures.py`,
  `tests/parametric_and_optimisation/test_review_2026_12_29_hourly_figures.py`.

## 2026-12-29 — The small things of the reviews: which models `AddAccis()` leaves out, the names with accents, the estimated size and the own EMS actuators

- **Status**: what is done is of the author, who accepted the proposals of the entry of [[../TODO.md]] on 2026-12-29; the choices
  of the table are provisional, of Claude Code.
- **Context**: a model without occupants stopped `AddAccis()` for the others of the folder; `run_ep()` said nothing of the names with
  which EnergyPlus writes no CSV file; the printed size did not count the outputs that some output IDFs have besides the others;
  `accim.lists` gave no warning; and `accim.sim.ems.own_names` did not look at the EMS actuators with other names, at the variables of the
  Python scripts, or at the local variables of accim in a model that has the ACCIS.

| Choice | Why | To change it |
|---|---|---|
| What a model is or has leaves it out (no occupants, its version, the names of its zones, what eppy does not read); what an argument asks and it cannot have stops the call | The rule of 2026-12-26: who asks for something has to know that it is not done. A model that is in the folder for something else did not ask for anything | `leave_out()` and what is after it in `AddAccis.__init__` |
| With one input IDF, its own error, as before; with several and none left, an error with all the reasons | `AddAccis()` stopped in those cases, and a script that expects the error still gets it | the same |
| The models left out before this day (the ACCIS of another script type, the setpoints based on the PMV, names of accim in their EMS) still give only the warning if none is left | They did not stop the call | `stops=False` in `leave_out()` |
| `run_ep()` warns of the names with accents, and does not stop nor rename (Replaced on 2026-12-31: `run_ep()` simulates them, see that day.) | Nothing is lost but the time of the simulations, and other files may refer to those names. Proposed to the author: to simulate with ASCII names in an ASCII folder and rename the results at the end, so that nobody has to rename anything | `accim.energyplus.file_names_message` |
| EnergyPlus 22.1 to 24.2, which could not be measured, are taken as 25.1 (Replaced on 2026-12-31: `run_ep()` simulates them, see that day.) | It is not known what they do, and a warning too many costs less than simulations without results | `file_names_message` |
| The estimate of the size makes an output IDF of each kind (comfort standard, HVAC mode, ventilation control) in memory, instead of a list of the outputs of each option | A list would have to follow each new option. The price: 1.6 to 1.9 s for each input IDF after the first one | `estimate_sizes()` in `AddAccis._write_output_idfs` |
| `results_size` has a row for each group of output IDFs with the same size, and the message, a line | A mean would be of none of them | `_SizeOfOutputIdfs` |
| The own EMS actuators on what accim controls give a warning, not an error | The model works and which one counts is known; the actuators on windows already had a warning; an error would refuse an example file of EnergyPlus that has one (`EMSAirflowNetworkOpeningControlByHumidity`) | `OwnEmsObjects.check` in `accim.sim.ems.own_names` |
| The global variables that only a script can use give a warning, and what is inside the scripts is not looked at | They are declared for something that accim cannot see, or they are left over. The scripts are other files, and can build the names as they run | `_only_for_scripts` |
| An object with the name of a local variable of accim added to a model with the ACCIS is an error, as the other names | It gives wrong results to the programs of the user without a message, and another name solves it | `ACCIM_LOCAL_VARIABLES`, `_own_objects` |

## 2026-12-29 — The results and the figures of the parametric module: one colour scale, the names of the zones, and `None` for what could not be compared

- **Status**: the author accepted the eight changes on 2026-12-29 ("sí a todo", the entries of [[../TODO.md]]); the choices of the
  table are provisional, of Claude Code.
- **Context**: what the review of 2026-12-29 left for the author (`notes/code-review-2026-12-22.md`, 7.33 and 7.34).

| Choice | Why | To change it |
|---|---|---|
| `share_color_scale=True` in the heat maps and the contours with several panels: their figures change | With a scale for each panel, the same colour is another value beside it: that is misleading. The similar functions of the module share (`sharey=True`, one range for the rows of `plot_hourly_heatmaps()`). The contours had the same defect | the default of the argument, in each of the two methods of `plotting.py` |
| `equal` is `None`, not `False`, when no output could be compared | It is not true in an `if`, and `False` would say that they differ, which is not known either | `accim.parametric_and_optimisation.comparison` |
| `<variable>_<zone>` for the variables of several zones without a `name` | As the outputs of the EMS of accim (`Comfortable Hours_No Applicability_<zone>`). Only those whose names were repeated: the scripts with one zone, and those with a `name`, do not change | `_names_of_readers()`, in `idf_outputs.py` |
| `get_output_df()` reads the longer outputs only if no simulation of the table has hourly ones; in a study that mixes them, those without are left out, with a warning | The columns have other names (`(Daily)`, `(Hourly)`), so a table with both would have half of its cells empty | `_aggregated_outputs()`, in `hourly.py` |
| The value of an output of a longer period is in the row in which its period ends, and is not split | It is how EnergyPlus writes them, and how the tables made from the hourly outputs had them | `_rows_of_periods()`, in `hourly.py` |
| A CSV file of months only with design days and without its eio file is refused | Its rows only say ' July', and nothing else tells them apart: counted with those of the run period, the design days add 9 % to the electricity of the 44 days of the test | `_months_by_environment()`, in `hourly.py` |
| The dominated solutions have the same grey in the three figures (`#868e96`) and are smaller than those of the front, under them | A contrast of 3.3 to 1 with white, and still behind. The front of the compromise solutions is a darker blue, because the former one was nearly that grey | `_DOMINATED_COLOUR`, in `plotting.py` |
| Viridis for `color_by`, instead of the scale from red to green | Its ends are the same colour for a deutan reader (a distance of 4 of 100 in OKLab, against 70), and red to green says bad to good, which a parameter is not | `plot_pareto_front()` |
| The radar needs three metrics with different values in the groups | With one or two there is no figure to draw; the table has the values | `plot_parametric_radar()` |

- **Alternatives considered**: `share_color_scale=False` by default, with a message; `equal=False`; the names of besos with a warning.
- **Consequences**: the figures of the notebooks WF1, WF2, WF4, WF5, 08, 09 and 10 change; no output IDF changes.
- **References**: `docs/source/parametric_and_optimisation.rst`, `docs/source/9_migration_guide.md`;
  `tests/parametric_and_optimisation/test_review_2026_12_29_*.py`.

## 2026-12-29 — The studies have the defaults of AddAccis, each model once, and any valid pair of limits

- **Status**: accepted by the author what was proposed in the entry of the parametric module of `TODO.md` ("sí a todo"); the
  choices of the table are of Claude Code, provisional.
- **Context**: `notes/code-review-2026-12-22.md`, 7.33. A study prepares its models with `add_accis_to_idf()`, whose defaults
  (0.25 K, 7 K and 6 m/s) are not those of `AddAccis()` (0.1 K, 50 K and 50 m/s); its full set simulated the same model of
  full air-conditioning once for each option of the windows; and the parameters, applied one after the other, refused valid
  pairs of limits.

| Choice | Why | To change it |
|---|---|---|
| The study gives the defaults of `AddAccis()` to the models after `add_accis_to_idf()`, and only to those that did not have the ACCIS | `add_accis_to_idf()` documents its defaults, and who calls it relies on them. What a model already has is what its user chose, whether it is the value of `add_accis_to_idf()` or not: nothing tells one from the other | `accim.parametric_and_optimisation.funcs_for_besos.param_accis.set_default_arguments` |
| The comfort standard, the category, the modes and the coefficients of the custom model are still those of `add_accis_to_idf()` (and the ventilation control, until 2026-12-31) | `AddAccis()` has no defaults for the first ones: it asks. For the coefficients it has zeros, with which EnergyPlus stops | the same |
| Of the combinations that repeat a model, one stays, with the first options of the plan | It is what the filter did with comfort standards 0 and 22. No option of a mode is lost, and the message says which parameters change nothing | `param_accis._CHANGE_NOTHING` |
| A parameter only counts as one that changes nothing if the one that decides it is in the plan | The plan does not know the values of the models | the same |
| The plans that the user writes, those of ranges and the optimisation are not filtered | They are simulated as they are, as before; two equal rows of a user's plan also stay | `sampling_full_set` |
| The category is in the table with the static setpoints (comfort mode 0) of comfort standards 17 to 20 and 23, and its offsets with those that do not use them (0, 4, 5, 6, 22 and comfort mode 0) | Their setpoints are the same whatever the category is. `AddAccis()` does write an output IDF for each category, which its user names | the same |
| The dates of the cooling season, `alpha_indoor` with `drift_mode` 1, `custom_alpha` and `custom_days` are not in the table | They change an output (`T_rm_in`), depend on the weather file, or a regime of the zone can read them | the same |
| `AccimPredefModelsParamSim` does not give its baseline (comfort standard 99, HVAC mode 2...) to a model that already has the ACCIS | The brief of the change: a study does not reset what its user chose. It documents its baseline for the models that it prepares | `AccimPredefModelsParamSim.__init__` |
| The pairs are looked at in each simulation, when its model has all the parameters, and not when the parameters are set | The full set already leaves out the pairs that cross, and for the other plans only the row says which values go together | `param_accis.check_setpoint_pairs`, called by `patches._patched_run_building` |
| A pair with an expression that the user wrote in the program of a zone is not looked at | It has no number to compare | the same |
| A 0 of the custom model of the user is a value if the other one of its pair is not 0 | A lower limit of 0 °C, an offset of 0 K and a slope of 0 are possible | `param_accis.custom_model_arguments_not_set` |

- **Consequences**: the results of the studies that do not vary the three arguments change (a year of the sample model in
  Seville: 10,167 to 10,211 kWh in mixed mode, with 58 to 829 kWh of heating; 11,164 to 10,462 in full air-conditioning), those
  of the notebooks of the module too. The full sets with `hvac_mode` 0 have fewer rows, or the first ones that they had not.
- **References**: `tests/parametric_and_optimisation/test_review_2026_12_29_parameters.py`, `test_param_accis_filter.py`,
  `test_setpoint_limit_parameters.py`; `docs/source/parametric_and_optimisation.rst`, steps 3 to 5.

## 2026-12-29 — In the zones that nothing cools, the windows of mixed mode open above the cooling setpoint too

- **Status**: the option is of the author, who accepted it on 2026-12-29 (option (a) of the entry of [[../TODO.md]]); the
  choices of the table are provisional, of Claude Code.
- **Context**: with the existing HVAC systems (`ex_mm`), the programs close the windows at the cooling setpoint and leave the
  zone to its HVAC system. If that system only heats, nothing cools the zone: up to 59.8 °C in a year in Seville of the
  sample model with electric radiators, and 50.0 °C now.

| Choice | Why | To change it |
|---|---|---|
| Only what certainly cannot cool counts, by a list of equipment that only heats; what accim does not know can cool | A mistake in one sense leaves the zone as it was, and in the other opens the windows with the cooling on | `accim.sim.hvac.existing.zones_without_cooling` |
| An ideal loads system can cool whatever its limits are, and so can an air loop with an outdoor air system | A limit can be a schedule or be autosized, and the outdoor air cools. The price: a zone whose ideal loads are limited to 0 W stays as before (48.0 °C in a week of May, and 34.3 °C with radiators only) | `_WITHOUT_COOLING`, of that module |
| A zone with a thermostat and without equipment can cool | EnergyPlus stops with it, so its equipment comes later | `zones_without_cooling` |
| The models made before keep their programs with `modify_accis()` and the parametric module; the ACCIS added again gives them the new ones | Their results do not change by themselves | `accim.sim.ems.programs.programs_without_cooling` |
| Check 2 follows the programs of each zone, and a note of its summary names those that are not of its equipment | The simulation did what its programs say, so it is not a mismatch | `accim.utils.verification._equipment_notes` |
| `'rule'` keeps its condition 4 (the zone would be cold with all of its air from outdoors) | It is what keeps the zone from getting cold with ventilation controls 0 to 3, which do not know how much air it needs. The price: 110 to 263 hours a year above the cooling setpoint with the windows closed. The ventilation control 4 has none | `accim.sim.ems.window_rule.rule_lines` |
| The ventilation controls 2 and 3 open these windows as the others, less the more the zone is above the outdoor air | It is what they are, and 0 and 4 are there. The price: up to 55.2 °C in Seville, and 50.0 °C with 0, 1 and 4 | `accim.sim.ems.program_lines` |
| With the aPMV beyond its scale, only the program of these zones takes it with the opposite sign; the output is still the formula | In the zones that can be cooled it is seldom that hot, and their results do not change. `adaptive_coefficient_by='pmv_sign'` avoids it in all | `accim.sim.pmv_mixed_mode._beyond_the_scale_lines` |

- **Alternatives considered**: (b) a warning only; (c) to say it in the documentation only.
- **Consequences**: the output IDFs of the models with such zones change, only in the programs of these zones; the others are
  the same.
- **References**: section 4.2.8.3 of the detailed use; `notes/code-review-2026-12-22.md` (7.31);
  `tests/core/test_zones_without_cooling.py`.

## 2026-12-29 — The mixed mode of the setpoints based on the PMV has the automatic opening of the windows (`ventilation_control=4`)

- **Status**: provisional, of Claude Code. It was in [[../TODO.md]] as a decision for the author (whether these setpoints
  get it), and it is an option whose default changes nothing.
- **Context**: with -0.5 and 0.5, the setpoints of an index are 2 to 3 K from each other as temperatures. With an opening
  of 25 % at least, `'default'` cooled the zones below their heating setpoint, and `'rule'` opened the windows 114 and
  123 hours of the year in Seville, and none in five of eight climates.

| Choice | Why | To change it |
|---|---|---|
| The argument is `ventilation_control`, with the codes of the ACCIS, and only 2 (the default, what this mixed mode did) and 4 | It is the same thing with the same name in the whole of accim, and the codes that studies already have. 0 is `min_opening_factor=1` here, and 1 and 3 are 0 and 2 with a `ventilation_setpoint_offset` of minus half the distance between the setpoints: the message of the `ValueError` says so. Alternatives: `automatic_opening=True`; `window_opening='temperatures'` or `'automatic'`; the five codes | `accim.sim.pmv_mixed_mode.VENTILATION_CONTROLS`, and the names of the argument in `accim.sim.apmv` and `accim.sim.pmv_index` |
| The default stays at 2 | No model changes by itself. With 4, this mixed mode uses 20 % less electricity with `'default'` and 30 % less with `'rule'` in Seville, and leaves no cold hours; no published version has it, so its default can still change without breaking anything. Since that evening it is 4: the entry above that says so | `accim.sim.pmv_mixed_mode.DEFAULTS` |
| In the parametric module, `pmv_ventilation_control` | As the others of this mixed mode (`pmv_mixed_mode_control`...), so that it is not that of the ACCIS | `accim.parametric_and_optimisation.params_dicts` |
| With `'rule'`, what the zone is at does not close the windows in the first half an hour of an opening, only what the EMS expects of them. In the ACCIS it does not close them at any time (since the same day, an entry above) | A zone that its coil keeps at the cooling setpoint is about 1 K above the ventilation one here (2 to 3 K between the setpoints), and the first timestep opens the windows a third of what they need. The windows and the coil took turns: 728 of 1,192 openings of a year in Seville lasted one timestep, and now 45 of 571, with 2 % less electricity. Without a limit of time, a zone whose windows give less than expected would stay above its cooling setpoint | `accim.sim.pmv_mixed_mode.JUST_OPEN` |
| The ventilation setpoint is turned into an operative temperature as for the rule, with what the index grows for each kelvin by the thermostat of the zone | The balance is of temperatures. At the setpoint the index lacks nothing to reach it, so an error of that growth changes how fast the zone gets there, and not where it stays | `accim.sim.pmv_mixed_mode._temperature_lines` |
| The natural ventilation objects have it too | The balance does not need the AirflowNetwork: the heat that the outdoor air takes away is an output of the zone, whatever brings it. The ACCIS had it so | - |
| Its outputs are at timestep frequency only | As those of the ACCIS: their averages say nothing | `accim.sim.pmv_mixed_mode.TIMESTEP_OUTPUTS` |

- **Alternatives considered**: to open the windows less with the arguments that there were (a lower `min_opening_factor`),
  which knows neither the windows nor the heat of the zone.
- **Consequences**: the output models without the argument do not change. The figures of a year in nine climates are in
  section 4.8.3 of the detailed use.
- **References**: `accim/sim/pmv_mixed_mode.py`, `accim/sim/ems/auto_opening.py`, `accim/sim/ems/window_rule.py`;
  `tests/core/test_pmv_auto_opening.py`.

## 2026-12-29 — A model whose own EMS objects have names of those of accim is refused

- **Status**: provisional, of Claude Code (the author asked for the pending tasks to go on and has not seen it).
- **Context**: the EMS objects of accim have fixed names, and EnergyPlus does not take two with the same name. accim did not
  add those that the model had, so both shared them without a message. The entry of [[../TODO.md]] asked for a check of all
  the names, before the model changes, that does not refuse the models of accim.
- **Consequences**: no output IDF of a model that is not refused changes. In the example files of EnergyPlus 25.1 with EMS
  objects of their own (52), none is refused.

| Choice | Why | To change it |
| --- | --- | --- |
| To refuse, not to rename the objects of accim or those of the model | The names of accim are in its programs, its outputs, `Table`, `verify_accim_simulation()`, the hooks and the scripts of its users; those of the model can be in other files (Python scripts, an external interface) | `accim/sim/ems/own_names.py` (`OwnEmsObjects.check`) |
| The names come from what the call writes in a copy of the model, not from a list | They depend on the arguments, the zones and the windows (193 names of programs in the golden files), and a list gets old. The cost is a second run of the call, only in the models with EMS objects of their own (0.6 s without the copy and 1.5 s with it in the sample model of two zones; 54 s for `ex_mm` in an example file of 130 zones) | `_copy_without` |
| Only what can change results is refused, and nothing gives a warning | The names that the 49 example files of EnergyPlus that `ex_mm` can take share with accim are `m` and `n`, in three of them, whose programs set them before they read them. With the ACCIS (`ex_ac`, two days), as they are against renamed: 0 of 204 columns change in `AtticRoof_RadiantBarriers.idf` and 0 of 3259 in `HospitalBaselineReheatReportEMS.idf` (77 and 2 change if the programs get the values of accim), and in `EMSTestMathAndKill.idf` 2 of 194, `z_test_CustAST_m` and `z_test_CustAST_n`, test outputs of accim that report the value of the model. A warning in each of them would say nothing useful | `_clashes`, `_TEST_OUTPUTS` |
| A sensor with the name of a variable that accim reads only with some options is refused always (`OutT`: with the default arguments no program reads it) | The user can ask for the option later, with `modify_accis` | `_is_same` |
| A sensor with the name of a local variable of accim (`slope`) is refused only if an output reports it | EnergyPlus gives the sensors their values again each time that it calls the EMS, and the programs of the model run before those of accim: 0 of 112 outputs change, unless an EMS output reports the sensor (0.52 instead of 3.76) | `_clashes` |
| In a model with the ACCIS, what the programs of accim use is of accim | Its user can add programs that read or set `ACST`... and call accim again. The price: an EMS object with the name of a local variable of accim, added to a model that has the ACCIS, is not found | `_own_objects` |

## 2026-12-29 — What the seven reviews in parallel chose, in the figures, the studies, the interface and the inputs of the occupants

- **Status**: provisional, of Claude Code. The author asked for the reviews without choosing their tasks, and what they
  found is in `notes/code-review-2026-12-22.md`, 7.33 to 7.37. What changes results, or is a matter of taste, is in
  [[../TODO.md]] and was not done.

| Choice | Why | To change it |
|---|---|---|
| The dynamic clothing model of ASHRAE 55 is a `ValueError` in the zones with thermal comfort (Fanger) thermostats, in both orders | EnergyPlus stops with it in the five versions that were tried. A warning would leave a model that cannot be simulated | `accim.sim.ems.thermal_comfort_zones.check_dynamic_clothing` |
| The custom model (99) without a slope and an intercept is a warning, not an error | The coefficients can come afterwards, with `modify_accis` | `accim.sim.accis._warn_custom_model_without_coefficients` |
| `name_suffix` refuses the characters that a file name cannot have, and `[`; it does not replace them | A name that is not the one that was asked for would be found by nobody | `accim.sim.generation.check_name_suffix` |
| `setpoint_accuracy` is 10000000 at most, although values up to about 70000000 worked | From there on it depends on the setpoint whether the EMS holds it; ten million is a round limit with room | `accim.sim.arguments.MAX_SETPOINT_ACCURACY` |
| The hourly tables take the values of each timestep, added up or averaged, with a warning; without hourly nor timestep outputs they are an error | An hour made of its timesteps is that of EnergyPlus (differences of 1e-15). Of a day, its hours cannot be known | `accim.parametric_and_optimisation.hourly` |
| `plot_parametric_contour()` draws the mean of the rows with the same x and y, with a message that says it | The other figures of the module also give means of the rows of a group | `PlottingMixin.plot_parametric_contour` |
| `plot_comfort_screening(y_as_percent=None)` makes percentages of the columns whose name begins with `share_` and of those with all their values between 0 and 1, except the hours and degree hours | Before, everything was a percentage | `y_as_percent=True` or `False` |
| The outputs without units of an EMS program that is not of accim keep `frequency_agg_func` in `Table` | A counter and a factor look the same in the CSV file, and averaging the counters of a user would be a silent change | `accim.data.postprocessing.simulation_csv.is_averaged` |
| A series that has neither the hours of the simulation nor those of a year is an error in `attach_hourly_series_by_epw()` | It was repeated until the end | `HourlyPlottingMixin.attach_hourly_series_by_epw` |
| In the interface, `5,10` without a blank is refused in the lists of offsets, speeds and temperatures | It can be 5.10 with a decimal comma. In the lists of codes (categories, modes) it is still two | `accim.gui.forms._check_decimal_comma` |
| `comfort_standard` in a study goes before `custom_outdoor_metric`, `custom_alpha` and `custom_days` | Its modifier gives the zones the mean of the comfort standard, which would replace them | `accim.parametric_and_optimisation.params_dicts.check_order` |

- **References**: `tests/core/test_review_2026_12_29_*.py`, `tests/parametric_and_optimisation/test_review_2026_12_29_*.py`.

## 2026-12-29 — The comfort standards have the mean outdoor temperatures, the limits and the hours of their papers

- **Status**: accepted by the author, who told Claude Code to go on with the three pending decisions "siguiendo tus
  recomendaciones y propuestas"; the choices of the table are provisional, of Claude Code. The proposals were the entries
  of [[../TODO.md]] on what some comfort standards have and their sources do not (its points 1 to 5; the sixth, to leave
  the rest and say it in the documentation) and on the two differences between the code and the full table of the
  setpoints.
- **Context**: the comfort standards had been read in their papers ([[comfort-standards-check-2026-12-22.md]]). 3 to 6, 13
  to 16 and 21 read the mean of the 30 previous days of ASHRAE 55 where their papers have one of about a week; the limits
  of the indoor temperature of 4 and 5 were taken for limits of the outdoor temperature; and the upper limit of 21, the
  summer limits of 18 and 20 and the hours of the static heating setpoint of 13 and 14 were others. That record says, item
  by item, what the code has now.
- **Consequences**: the setpoints of all of them change, and with them the results; section 4.2 of the detailed use says how
  much in a year of three climates. The zones of 4, 5, 6, 13 to 16 and 21 get the EMS code of the outdoor metric, as those
  of 9, so without the weather file (`epw`) there is a warning that their mean begins with that of 30 days.

| Choice | Why | To change it |
|---|---|---|
| 3 reads the RMOT of EnergyPlus and, with the weather file, the running mean of EN 16798-1 that the EMS calculates, as 23 | Both papers are of the same authors, with the same recursive mean, α = 0.8 | `accim.sim.ems.standard_lines.WEATHER_FILE_METRICS` |
| 14 had the weights of EN 15251 (1, 0.8, 0.6, 0.5, 0.4, 0.3 and 0.2, over 3.8), for the author to say: since that evening, α = 0.6 (the entry of the eight answers, above) | Its paper says that the mean is of 7 days and weighted, not its weights; the case study of the author with that model (2024) uses those | `accim.sim.ems.standard_lines.BUILT_IN_METRICS` |
| 4 and 5 have those weights too | GB/T 50785 has 7 days and α = 0.8, whose powers those weights are, rounded | The same |
| 13, 15 and 16 have the recursive mean with the α of their papers, whose equations stop at the seventh day | It is what the EMS already calculated for the custom model, and what ASHRAE 55 gives as the same mean. The equation of 13 is divided by the sum of its weights, and its comfort temperature is 0.03 K from that of accim on average in Seville; those of 15 and 16 are not, and taken as they are written they are 0.3 and 0.05 K below | A metric of 7 days with α, in `accim.sim.ems.outdoor_metric` |
| The setpoints of 4 and 5 are their lines, kept within the indoor temperatures of the standard at any outdoor temperature, and their applicability limits (those of the outdoor temperature, from a review) are only for the hour counters | The standard gives the band of the indoor temperature for any mean outdoor temperature. The other way, with each line up to where it reaches its indoor limit, had steps, and hours without the comfort standard | `SETPOINT_LINES[(4, 3)]` and `[(5, 3)]` |
| In category I of both, the cooling setpoint is not below 20 °C nor the heating one above 26 °C | The band of the standard ends in one temperature (18 °C in the cold, 28 °C in the heat), where the setpoints with their tolerances would cross and EnergyPlus would stop. 2 K is the width of the band of category II at its ends | The same |
| The cooling setpoint of 4 and 5 in cold weather (18 or 20 °C) is that of the standard, and the documentation warns of it | It is the upper limit of a band for buildings without heating and cooling: a zone with sun or internal gains may be cooled in winter. Another cooling setpoint for the winter would not be of the standard | The same |
| The ventilation setpoint of 4 to 6 is the middle of the setpoints, within and out of the limits | They have no comfort temperature, and in 4 and 5 the limits are only for the counters | `accim.sim.ems.program_lines.SET_VST` |
| The static setpoints that depend on the outdoor temperature (the line of the Indian code, and the season of the Brazilian one) keep PMOT | They are not of the adaptive model; for 9 it was decided on 2026-11-12 | `SETPOINT_LINES` |
| `modify_accis` keeps the code of the comfort standards of the models of accim 1.0 and 1.1, and their results; the parametric module too. When a zone gets a comfort standard whose code they do not have, the code of all of them is that of this version, with a warning if other zones change | A model of a published version must not change its results in silence. Before, it got the objects of a mean that nothing read, and a warning that said that it had it | `accim.sim.ems.outdoor_metric.standards_of_earlier_versions`, `accim.sim.ems.programs.standards_with_other_setpoints` and `_earlier_code_that_stays` of `accim/sim/accis.py` |

- **Alternatives considered**: to leave the means of 30 days and say it in the documentation; for 21, a line of the model
  below its limits, which its paper does not have either.
- **References**: `accim/sim/ems/setpoint_lines.py`, `program_lines.py`, `standard_lines.py`, `outdoor_metric.py`;
  `tests/core/test_comfort_standards_of_their_papers.py`, `tests/core/test_setpoints_of_every_standard.py`.

## 2026-12-29 — Arguments that gave nothing are errors, and what the reading of the user guide left as it is

- **Status**: provisional, of Claude Code, on the defects of the code that the reading of the user guide against it found
  (`notes/code-review-2026-12-22.md`, 7.32). The author asked for more agents working in parallel, without choosing the
  tasks.
- **Context**: the page said one thing and the code did another in some arguments that accim took without a word.

| Choice | Why | To change it |
|---|---|---|
| Category 0 of EN 16798-1 (1) and ISO 7730 (22) is a `ValueError` | accim took it since 0.x ("no offset"), but no program has a branch for it, and EnergyPlus stops with a fatal error. Neither standard has it | `accim.sim.generation._generates` |
| `min_outdoor_temp_offset` and `max_wind_speed` cannot be negative | The page always said so. An offset of -5, written for "5 K below", opened the windows only 5 K above the heating setpoint | `accim.sim.arguments.check_outdoor_limits` |
| `run_ep` with a version that is not that of a model is a `ValueError`, not a warning | The model was read with the fields of another version, as in `load_idf` | `accim.run.run._check_version_of_idfs` |
| The files of `idfs` that are left out are a warning, not an error | A list made with `glob('*.idf')` has the output IDFs of the last call | `accim.sim.accis._input_files` |
| `morph_epws` warns when the tool ends without an error and writes nothing | The tool may have been asked for nothing: it was so until now, and its other failures are errors | `accim.data.morphing.morph_epws` |
| In comfort mode 1 of EN 16798-1 and ASHRAE 55, the ventilation setpoint from 7 to 15 h out of the applicability limits stays at 35 °C, the middle of 20 and 50 °C (Replaced the same evening by the author: it is 22.5 °C.) | It is so since accim 1.0, and it changes results: it is for the author (`TODO.md`) | `accim.sim.ems.program_lines.SET_VST` |

- **References**: `tests/core/test_review_2026_12_29_arguments.py`, `tests/core/test_detailed_use_page.py`.

## 2026-12-29 — What the review of the decisions of 2026-12-28 found: the nodes of the equipment that goes, the exhaust fans of the AirflowNetwork, and the models of the development

- **Status**: provisional, of Claude Code, on the five findings of the independent review of the decisions of the entry
  below (`notes/code-review-2026-12-22.md`, 7.28) and on the fifteen of the review of their fixes (7.29). The author asked
  to go on working ("continua trabajando"), and the fixes had been announced to them the day before.
- **Context**: with the VRF systems of accim on a model with equipment of its zones, EnergyPlus stopped if a setpoint
  manager controlled a node of that equipment, without a word of accim, and ended without a message if the AirflowNetwork
  had its exhaust fans; and the models with the changeover of the development (2026-12-23 to 2026-12-28) were not refused
  everywhere.

| Choice | Why | To change it |
|---|---|---|
| The setpoint managers all of whose nodes went go too, and so do the availability managers that read one, with their lists | They controlled what went, and EnergyPlus stops with a node that no other object has | `accim.sim.hvac.zone_systems.controls_of_nodes` |
| Those with a node of something that stays (a setpoint manager of several nodes, the availability managers of a `PlantLoop` that stays) stay, and the warning names them | What they do for the rest of the model is not known | The same, and `accim.sim.hvac.vrf._warn_removed` |
| The node lists of the model with the names of those of accim go in any case, although something that stays names them | They are those of the zones, in the models of DesignBuilder, and accim writes its own with the same names: EnergyPlus stops with two of one name | `accim.sim.hvac.vrf.add_vrf_objects` (`own_lists`) |
| What reads the air node of a zone that accim calls otherwise is told, and not changed | It would be the same node with another name, but the object is of the model; and the message says what to change | `accim.sim.hvac.vrf._warn_removed` |
| The outdoor air nodes of what stays stay, also those that only an object of the EMS or of the external interface reads | EnergyPlus gave severe errors for a water heater outdoors, and stopped with a sensor of the EMS. A node more, that nothing uses, does no harm | `accim.sim.hvac.zone_systems.outdoor_air_lists_in_use` |
| A model whose AirflowNetwork has the exhaust fans of its zones is refused, as those with loops | Without the fan, its surface would need another component, and which one (a crack with the coefficients of the fan that is off, or a wall without a leak) changes the infiltration of the model. It stopped before too | `accim.sim.hvac.zone_systems.check_loops` |
| A model with the changeover of the development is refused by everything that changes or checks its setpoints or its HVAC systems: the parameters of the ACCIS and of the setpoints based on the PMV, the studies when their parameters are set, the verification, the VRF systems, and the setpoints based on the PMV and of the hooks. `AddAccis` leaves it out with a warning. What only changes its schedules of the occupants, and the generic utilities, take it | This version does not know its programs: it changed them by halves, or called false mismatches what they did. No published version had it, so nobody needs a conversion | `accim.sim.ems.mixed_mode_control.check_no_changeover` |
| The outputs of what the windows do in each timestep are requested at that frequency only, also in a second call | It is how the first call requests them: their averages say nothing | `accim.sim.outputs.only_at_timestep` |
| The arguments of the opening factor that the prompts refuse are refused in `AddAccis` and `modify_accis` too, with any ventilation control: the largest difference not above the smallest one, and a factor out of 0 to 1 (a pending task, not of the review) | With the two differences equal, EnergyPlus stops with any ventilation control: the program of the windows calculates the factor always. With them swapped, or with a factor above 1, it ran, and ventilation controls 2 and 3 gave another thing than what was asked; with the others it changed nothing, but the model can get another ventilation control later, and the prompts do not tell them apart either | `accim.sim.arguments.check_opening_factor` |
| So are the other arguments that are one number, if they are not: a list, `None` or another text. A text with a number, a `Decimal` or an array of numpy without dimensions is taken as the number | accim wrote them as they were, and EnergyPlus stopped with a message about its EMS. The text of a number worked in most of them, and it stays | `accim.sim.arguments.as_numbers` |
| The full table of the setpoints follows the code in 36 rows more, whose running means were others (9, 10, 11 and 13), as in the 33 of the day before | For 9 and 10 the author decided it on 2026-11-12, and the table had stayed behind; for 11 and 13, a table that says what accim does not do misleads. Which one is right for them is a question for the author ([[../TODO.md]]; [[comfort-standards-check-2026-12-22.md]], "Second reading") | The file |
| `setpoint_accuracy` has to be greater than 0, as the manual and the prompts said | The EMS divides by it, and EnergyPlus stops with 0; only the negative ones were refused, in `modify_accis` and in `zone_arguments` | `accim.sim.arguments.check_setpoint_accuracy` |

- **Alternatives considered**: for the exhaust fans, to turn their component into an `AirflowNetwork:MultiZone:Surface:Crack`
  with the same coefficients; for the air node of the zones, to write its new name in what reads it.
- **Consequences**: the output IDFs of the other models do not change (golden master). One question more for the author,
  found while looking at what the review left: the zones whose HVAC system only heats ([[../TODO.md]]).

## 2026-12-28 — Mixed mode has two modes, and the rule compares the same moment; the static setpoints, BRA Rupp, the setpoints based on the PMV, and the VRF systems on models with HVAC systems

- **Status**: **decided by the author** on 2026-12-28 (evening), on the questions that the work of that day and of the
  days before had left in `TODO.md`. To the list of ten: "1. sí 2. qué es lo que cambiarías? 3. sí 4. no 5. hay que
  mirar en el artículo [...] 6. no puedo usar default (VST) y rule? 7. no 8. no lo tengo claro 9. pendiente 10.
  pendiente"; and to what Claude Code proposed for 2, 5, 6 and 8 with its reasons, "me parecen bien todas tus
  recomendaciones". The choices of the second table are of Claude Code, provisional.
- **Context**: figures of a year with permanent occupancy of each mode and ventilation control, and the measurements of
  `ventilation_control=4` (the next entry). None of what changes in mixed mode was in a published version; the
  ventilation setpoint of the static setpoints and those of BRA Rupp were.

| | Decision of the author | Before |
|---|---|---|
| 1 | `mixed_mode_control` has two values, `'default'` and `'rule'`. The trial and lock and its five `changeover_...` go | Three. The author had asked to keep it on 2026-12-27; the rule uses less electricity in the six climates of section 4.2.8, and has no parameters |
| 2 | While the windows are open, the rule compares the outdoor air of the previous timestep with the air of the zone, which is of the end of that timestep, instead of the outdoor air of now | The windows closed when the outdoor air reached the temperature that the zone had ten minutes before, and opened again within the hour: 126 and 361 times in a year in Seville. Now, none and one |
| 3 | The ventilation setpoint of the static setpoints (comfort mode 0) is their middle, with ventilation controls 0, 2 and 4 | The comfort temperature of the adaptive model, above the cooling setpoint in 20 to 38 % of the year in Seville: no window opened then |
| 4 | No minimum of 18 °C for the setpoints of the SET: section 4.9.3 recommends `ventilation_control=4` | The same |
| 5 | BRA Rupp NV and AC (15 and 16): comfort mode 0 has the static setpoints of the article of accim of 2024 (its Table 4), by category and season; and category 90 with comfort mode 1, 21.5 °C as the heating setpoint of the cold season | 25 and 20 °C in comfort mode 0, and 23 °C for both setpoints there, which crossed with the tolerance |
| 6 | The mixed mode of the setpoints based on the PMV (`apply_apmv_setpoints()`...) has `mixed_mode_control`, with the two modes of the ACCIS, and loses its own changeover | A changeover of its own, tried at the cooling setpoint |
| 7 | The two bugs of EnergyPlus found on 2026-12-26 are not reported | A question |
| 8 | The VRF systems of accim on a model whose zones are served by loops: a `ValueError` before anything changes. The equipment of the zones goes whole, with its fans and coils | EnergyPlus stopped, or gave severe errors, with what accim left |
| 9, 10 | The setpoints of the SET without the ACCIS, the table of the setpoints and the notebook of the SET: pending | The same |

| Choice | Why | To change it |
|---|---|---|
| The condition of the static setpoints in `SetVST` is `ComfMod < 1`, in every output IDF in mixed mode or in natural ventilation | The static comfort modes are 0 and, in comfort standards 13 and 14, 0.1 to 0.5. It is two lines, and `modify_accis` can change the comfort mode afterwards | `accim.sim.ems.program_lines.SET_VST` |
| The season of BRA Rupp changes at 20 °C of the outdoor metric of its comfort standard (PMOT) | The article says 20 °C, and the code of accim 0.7.x, which had these setpoints, compares PMOT with it | `accim.sim.ems.setpoint_lines` |
| The full table of the setpoints (`full_setpoint_table.html`) was corrected after the code in 33 rows; two differences stay, for the author ([[../TODO.md]]) | But for the one of BRA Rupp, the code of those rows is that of accim 0.7.6, and the table had their categories or their seasons swapped | The file |
| The rule of the setpoints based on the PMV turns the setpoints of the index into operative temperatures, with the growth of the index that the thermostat of the zone works with | EnergyPlus calculates it in every timestep for the occupants of the zone; a fixed one would be wrong with other clothes or activities | `accim.sim.pmv_mixed_mode._rule_lines` |
| A model with loops is refused if they serve what goes: every `AirLoopHVAC`, and the `PlantLoop` and `CondenserLoop` with a component of the zones. The loops of the domestic hot water stay | They may serve something else, so accim cannot take them away, and cut they stop EnergyPlus | `accim.sim.hvac.zone_systems.check_loops` |
| The heat pump water heaters and the refrigeration chiller sets of a zone are refused too | They are equipment of the zone and part of a system that serves something else | `accim.sim.hvac.zone_systems` |
| The faults (`FaultModel:*`) of what goes go with it | EnergyPlus stops with a fault without its coil or its fan | `accim.sim.hvac.zone_systems.zone_systems` |

- **Alternatives considered**: for 2, the comparison of ventilation control 4 (whether the air of the zone *would be*
  warmer than the outdoor air), which needs the flow of the windows; for 8, that the whole HVAC system goes with its loops
  but for what serves something else, which accim would have to tell apart. For 6, only `'default'`: the author asked for
  both.
- **Consequences**: a model with the trial and lock is a `ValueError` that says what to use. In a year with permanent
  occupancy in Seville, London, Chicago and Tampa and ventilation control 0, the rule uses 0 to 0.7 % less electricity
  than before the change, with 6 to 38 % fewer openings. In a year in Seville with static setpoints and the rule, 10 and
  12 % less (ASHRAE 55 and EN 16798-1). With the setpoints based on the PMV, the rule avoids the hours below the heating
  setpoint of `'default'`, but with −0.5 and 0.5 it opens the windows little, or never in the cold climates, and uses up
  to 17 % more electricity there (section 4.8.3).

## 2026-12-28 — `ventilation_control=4`: the windows of mixed mode open as much as the zone needs to stay at its ventilation setpoint

- **Status**: **asked by the author** on 2026-12-28, after seeing figures of a year with permanent occupancy: "¿habría
  forma de automatizar el % de apertura de la ventana para evitar ese exceso de frío?", and to the proposal of a fourth
  ventilation control, "Sí, añade el VentCtrl 4 con apertura automática; explícame cómo calcula el % de apertura, y dime
  si lo has hecho en EMS o de otra manera". The choices of the table are of Claude Code, provisional.
- **Context**: ventilation controls 0 to 3 open the windows in full, or by the difference between the indoor and outdoor
  temperatures. In cold weather that is too much: a zone of the sample model in Seville fell to 14 °C with `'default'`,
  and the windows opened and closed 10,970 times in a year. The author also said that the logic of the mixed mode is
  natural ventilation whenever it is favourable, and the air conditioning when it is not.
- **Decision**: ventilation control 4 (`accim.sim.ems.auto_opening`), in the EMS: in every timestep, the opening is the
  heat that has to leave the air of the zone for it to be at its ventilation setpoint, divided by what its windows would
  take away open in full. The flow of the windows is measured in each zone and timestep, so nobody gives a number of air
  changes, as the author asked for the rule on 2026-12-27.
- **Alternatives considered**: a minimum outdoor temperature (`min_outdoor_temp_offset`), which closes the windows
  instead of opening them less; the opening factor by temperatures (2 and 3), which does not know the windows nor the
  heat of the zone, and left a zone at 18 °C; a proportional control on the distance to the ventilation setpoint, which
  needs a gain for each building; a first version of the calculation from the temperatures of the zone only, which
  opened too much and too little by turns in some mornings, since the air takes half an hour to follow the windows; and
  a second one that counted on the last flow measured, however old it was, which took a house 3.8 K below its
  ventilation setpoint in a timestep (found by the review, `notes/code-review-2026-12-22.md`, 7.27).

| Choice | Why | To change it |
|---|---|---|
| A ventilation control, and not another argument or another mode | It is how much the windows open, which is what `ventilation_control` says; when they open is `mixed_mode_control` | `accim.sim.ems.auto_opening` |
| In HVAC mode 2 only, with `'default'` and `'rule'`; a `ValueError` with `'trial_and_lock'` | The trial is made at the ventilation setpoint, where this opening holds the zone: the two would work against each other. Natural ventilation (HVAC mode 1) has two controls of its own | `CONTROLS`, and `accim.sim.generation` |
| Its ventilation setpoint is that of 0 and 2, the middle of the setpoints plus the offset | It is the one with room on both sides. At the heating setpoint (1 and 3) the zone would be held at the edge of the cold | `accim.sim.ems.program_lines.VST_AT_THE_CENTRE_AUTOMATIC` |
| 4.5 W for each kelvin and m³ to bring the air to where it has to be | Measured in the sample model (its surfaces give 2.1 to 3.6 W more for each kelvin), and tried with 1 to 6 in the tests: what is wrong in it is corrected in the next timestep | `_SURFACES` and `_AIR` |
| The infiltration is measured while the windows are closed, and the fans of the HVAC system count | Without the first, a house with small windows was further from its ventilation setpoint; without the second, the sample model stayed 0.12 K from it, and now 0.05 | `opening_program_lines` |
| An opening begins with the largest flow of late (a smaller one brings it closer with a time constant of a week), and not with the last one | The flow changes with the wind while the windows are closed: the correlation of those of two moments is 0.83 with an hour between them, 0.56 with three and less than 0.2 with twelve. With the last one, the windows opened up to 100 % after a calm. A first timestep that opens less than it could costs little: from 56 kWh less to 36 more in a year in the four climates. With 72 hours instead of a week, some first timesteps were 1.1 K too cold | `_WEEK` |
| `'rule'` decides whether to open with another flow, the one to expect: the last one during three hours, and then a third of the largest | With the largest one, it would open the windows for nothing; with the last one alone, a calm kept them shut for hours. The third is what the usual flow is of the largest one in the two sample models | `_VALID` and `_LARGEST` |
| While they are open, the opening counts on a tenth of the largest flow or more | In a calm they would be open in full, and the wind that came back took the house 1.4 K below its ventilation setpoint in a year of Seville and 3.0 K in one of Chicago; with it, 0.9 and 1.0 K, for 3 kWh more | `_CALM` |
| 40 air changes per hour until the first opening of each environment, which counts on three times that; and the first flow measured says how large the windows are: the largest one is three times it, or that of the 40 if it is more | Without the second part, the windows of a building where they are small stayed too closed for weeks. Without the "if it is more", a study that began in a calm would forget how large they can be: 4 in 10 of the days of the year in the house | `INITIAL_FLOW` and `_LARGEST` |
| With the windows open less than 1 %, their flow is not measured | What enters by the cracks of a window nearly closed is not the flow of an open one: with it, a zone with packaged terminal air conditioners was 1.8 K below its ventilation setpoint in a timestep of the year, and now 0.8 | `opening_program_lines` |
| The windows open for an opening of 0.3 % or more and close below 0.1 %; with `'rule'`, to open them the zone has to be expected 0.1 K below its cooling setpoint | With one limit for both, the windows opened and closed by turns: 279 openings in eight weeks of the house, and 157 with two (in the first version). It was 1 % to open at first, and with freezing outdoor air the zones need less: in Chicago, their windows stayed closed in the noons of winter, and the HVAC system cooled them with `'rule'` in 41 hours of the year with less than 15 °C outdoors. With 0.3 %, in none, for 1.5 % more electricity there, since the zones need in the evening the heat that the windows took away at noon (London, 0.4 % more; Seville and Tampa, the same) | `LEAST_TO_OPEN`, `MIN_OPENING` and `accim.sim.ems.window_rule.AUTOMATIC_MARGIN` |
| With `'rule'`, its conditions come from the same heat balance, instead of from what the last opening did | The balance says how warm the zone would be with that opening; what the last opening did is of windows open in full | `accim.sim.ems.window_rule.automatic_rule_program_lines` |
| `SetVST` has the condition of the new control only in the models with a zone that has it | The output IDFs of the other models do not change by a byte | `program_lines.with_automatic_opening` |
| A ventilation control that does not exist is a `ValueError` of `AddAccis`, and the parametric module drops natural ventilation with ventilation controls 2 to 4, or refuses it when the parameters are set if the other one is of the model | EnergyPlus stopped with them | `check_combinations`, `drop_invalid_param_combinations`, `mixed_mode_control.check_parameters` |
| The programs of `'rule'` and of the automatic opening start their state themselves if nobody did | EnergyPlus 26.1 stops otherwise in the timesteps that it simulates before the first day, also with the rule committed on 2026-12-27. It changes the output IDFs of `'rule'` (four lines) and no result | `accim.sim.ems.window_rule`, `opening_program_lines` |

- **Consequences**: the results of the models without it do not change. In four climates, less electricity than with
  ventilation control 0 in all the cases tried with `'default'` (10 to 58 %) and with `'rule'` (0.5 to 20 %), and from
  six tenths to a fifteenth of the openings (section 4.2.8.2 of the detailed use). In a year of the house, 0.2 % more with
  `'default'` and 17 % less with `'rule'`; and with the setpoints of the SET in Seville, 2 % less and 0.5 % more, but
  no hour below 18 °C. Which modes stay, and whether the rule of ventilation controls 0 to 3 gets the same comparison
  with the outdoor air, are questions for the author ([[../TODO.md]]).

## 2026-12-27 — Mixed mode has three modes: that of always, a rule that compares temperatures, and the trial and lock, tried at the ventilation setpoint

- **Superseded in part on 2026-12-28** by the author: the trial and lock goes, and the rule compares the outdoor air
  and the zone of the same moment while the windows are open ([[#2026-12-28 — Mixed mode has two modes, and the rule compares the same moment; the static setpoints, BRA Rupp, the setpoints based on the PMV, and the VRF systems on models with HVAC systems|the record of that day]]).
- **Status**: **decided by the author** on 2026-12-27, in the session that studied the mixed mode in a year of Seville:
  "sí, pon la regla en el modo mejorado y corrige los errores; no obstante, no quiero que elimines el modo de '2 K de
  diferencia, la prueba, el bloqueo y el límite de renovaciones', aunque quiero que sea claramente diferenciado; creo que
  ese modo puede estar bien si la prueba se hace sobre el VST en lugar de la consigna de refrigeración". And that the
  rule does not depend on the air changes per hour: its base are the relations between the variables. The names and the
  choices of the table are of Claude Code, provisional.
- **Context**: the author had said on 2026-12-26 that the most important thing is that the hours are within the limits
  of comfort, by the windows or by the air conditioning, and that a trial that takes the zone above its setpoint did not
  convince them. The changeover of 2026-12-23 (below) took the zones above it in 148 of 1,267 and 371 of 966 changes.
- **Decision**: `mixed_mode_control`, an argument with three values: `'default'`, `'rule'`
  (`accim.sim.ems.window_rule`) and `'trial_and_lock'` (`accim.sim.ems.changeover`). It replaces the decision of
  2026-12-23 on the changeover, and the proposal (13) of 2026-12-26.
- **Alternatives considered**: an air changes condition by default (discarded by the author); the trial at the cooling
  setpoint (it saves more, 6,076 and 6,420 kWh against 7,437 and 7,776, and takes the zones above the limit); the rule
  instead of the trial (the author wants both).
- **Choices of the implementation** (provisional):

| Choice | Why | To change it |
|---|---|---|
| One argument with the name of the mode, not one for each | A zone cannot have two of them, and the author wants them clearly told apart | `accim.sim.ems.mixed_mode_control` |
| `changeover_...` without `'trial_and_lock'` is a `ValueError`, not a warning | They would do nothing, and `changeover_temp_diff` alone gave another mode until that day | `check_arguments_of_zones` |
| Neither heating nor cooling with the windows open is part of the two new modes, and `hvac_off_with_windows_open` is of `'default'` only | Asked for both by the author; the rule and the trial need it | `hvac_off.program_lines` |
| The input `MixedModeCtrl` only in the zones with a mode other than `'default'` | Their output IDFs, and so their results, are those of a model without the argument | `accim.sim.ems.inputs` |
| The mixed mode of the setpoints based on the PMV keeps its changeover at the cooling setpoint of the index | The author spoke of the ACCIS; an entry of [[../TODO.md]] asks for the comparison first | `accim.sim.pmv_mixed_mode` |
| The two errors of `'default'` are corrected without an option to go back | They are errors, and the author asked for it | `accim.sim.ems.program_lines` |

- **Consequences**: the scripts of the development version with `changeover_temp_diff` alone stop with an error that says
  what to write (`CHANGELOG.md`; no release had it). The models of `'default'` with comfort standards 4, 5 and 6 out of
  their limits give other results.

## 2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation

- **Status**: **decided by Claude Code by delegation of the author** on 2026-12-26: "Quiero que continúes trabajando en
  tareas pendientes; si consideras que hay alguna especialmente difícil […], no la hagas, que la haremos más adelante
  […]; trabajando forma autónoma y toma las decisiones por mí, registrando todo". The author has not seen them one by
  one: any of them can be overturned, and the last column of the table says what that takes.
- **Context**: [[../TODO.md]] had eight entries that ended in a decision for the author, and this file seven records
  whose choices were "provisional, pending author". The evidence of each one is in [[../DEVLOG.md]], the entry of this
  day.
- **Decision**, of the pending tasks:

| | Question | Decision | Why | To change it |
|---|---|---|---|---|
| 1 | `AddAccis` on one of its own output IDFs: refuse the model, or write its programs again in full | Written again in full: the options of the earlier call go first, and the output IDFs are those of the model without the ACCIS. Left out with a warning (`AddAccis`), or a `ValueError` (`add_accis_to_idf()`): the ACCIS of another script type, that of accim 0.x, 1.0.0 and 1.1.0 (19) and the models with a hook. `add_accis_to_idf()` keeps the options that the model has, as it did | The user gives all the arguments in the call, so nothing of the earlier one should stay. The other cases gave other results, or could not be undone, without a word | `accim.sim.ems.previous_accis` |
| 2 | `convert_standard_to_comfort_thermostats()`: fix it or remove it | Fixed | It is public and documented, and it is the only way to have a PMV setpoint schedule of the user's own | — |
| 3 | The VRF systems on a model with thermal comfort thermostats: replace them, refuse the model, or go on warning | They replace them, with a warning that names them; a model with the setpoints of `accim.sim.apmv` is still refused | The VRF systems replace the HVAC systems and the thermostats of the model already, with a warning | `remove_comfort_thermostats` of `accim/sim/hvac/vrf.py` |
| 4 | Whether `modify_accis()` can take the changeover away | `changeover_temp_diff=False`, as `hvac_off_with_windows_open=False`; `None` keeps what each zone has. Not in the parametric module, whose parameter is a number | The messages told the user to start again from the model without the ACCIS | `accim.sim.ems.changeover` |
| 5 | Whether a call that repeats an option in a zone with a Fanger thermostat passes, and whether `AddAccis` goes on with the other IDFs | Neither: both stay errors | The option does nothing there, and what `AddAccis` refuses is an argument of the call, not a model | `accim.sim.ems.thermal_comfort_zones` |
| 6 | The two mixed modes in one model, in the other order of the calls | The ACCIS in mixed mode refuses a model with the mixed mode of the setpoints based on the PMV; in full air-conditioning it takes it | With both, 18 of the 30 columns compared of the results differed from those of the ACCIS alone; in full air-conditioning, none | `check_pmv_setpoints` |
| 7 | A People object without a free field for the Fanger model | An error in `set_pmv_input_parameters()` too, as in the setpoints | It replaced a model that the user had asked for | `_fanger_model_field` of `accim/sim/apmv.py` |
| 8 | The timesteps in which the thermostat has not its setpoints back | A check of its own, `Check2_SetpointsBack`, made always | It is what was left of the definition of done | — |
| 9 | The sizing of the models with the setpoints based on the PMV | Their zones have the setpoints on the design days whether they are occupied or not, and in full air-conditioning the windows are closed then | They are the rules of the author for the ACCIS (2026-11-07 and 2026-11-19), and without them the heating was sized to nothing. **It changes results** (below) | `accim.sim.ems.design_days`, `accim.sim.pmv_index` |
| 10 | The zones with several groups of occupants, whose average PMV EnergyPlus 22.2 to 26.2 calculates wrongly | The thermostat follows the group with the most occupants, with a warning, only in those versions and in the models with two or more of those zones | The average of EnergyPlus gave setpoint temperatures 11 K off, or stopped it. **It changes results** | `accim.sim.hvac.comfort_averages` |
| 11 | The default of `min_outdoor_temp` of the mixed mode of the setpoints based on the PMV: no limit, or 12 °C | It stays without a limit | The author accepted it on 2026-12-24, with the numbers of Seville alone. It is the default of the ACCIS too (`min_outdoor_temp_offset` of 50 K), so the two mixed modes compare with their defaults, and section 4.8.3 has the table of the cold climates and says to give a limit there. **The one to look at first**: without it, the air of the occupied zones fell to −5 °C in Chicago | `DEFAULTS` of `accim/sim/pmv_mixed_mode.py` |
| 12 | The relative humidity that the hooks read: that of their sensor, or one calculated from the mean humidity ratio | That of the sensor, and the question is closed | The author decided it for accim 1.2.0 on 2026-12-13. In a year, the other reading changes the electricity of the HVAC system by −0.9 to 0.0 % with the hook of the ATHB (measured on this day) and by 0.2 % at most with the other two; section 4.9.1 says that a single week can change by up to 22 % | The sensors of `accim/sim/comfort_hooks.py`, and the measurements of section 4.9 again |
| 13 | The names and the defaults of the changeover and of `hvac_off_with_windows_open`, and what was left out of them | As they are, **but the author spoke of the defaults afterwards** (below the tables): 60 minutes of lock, 20 of trial, 0.5 K, no condition on the load (the documentation recommends 10 air changes per hour where the windows cannot take the load); neither is on by default, and `min_outdoor_temp_offset` stays at 50 K; the fan of the VRF systems goes on running, as the author accepted for the setpoints based on the PMV. Not added: the hysteresis below the ventilation setpoint, the state of the changeover as outputs, `print_setpoint_ems_code` with their programs | A default of mixed mode that changes would change the results of every model in it. The hysteresis saved 4 to 10 % of the electricity in one model, for half to two thirds of the openings of the windows: another task, if the author wants it | `accim.sim.ems.changeover`, `accim.sim.ems.hvac_off` |
| 14 | The setpoints of the ATHB in mixed mode (A4) | The design of the author of 2026-11-24, reviewed: accepted, and the task is closed | 32 simulations, without a mismatch of check 2 with the detailed outputs | — |
| 15 | The hooks of the PMV and of the ATHB: whether they report their inputs as those of the SET | No | Nobody asked for it, and they report their index | — |

- **Decision**, of what the reviews of that work found ([[code-review-2026-12-22.md]], 7.25):

| | Question | Decision | Why | To change it |
|---|---|---|---|---|
| 16 | The windows of the conditioned zones without occupants on the design days, in mixed mode with the HVAC systems of the model (`ex_mm`, and the setpoints based on the PMV) | Closed, as those of the occupied zones and as in full air-conditioning | It is the rule of the author of 2026-11-19, which mixed mode did not follow in them: 493 kW of design heating load in one, 3.9 kW with them closed. **It changes results** | `accim.sim.ems.design_days` |
| 17 | The zones with HVAC equipment and without a thermostat, with which EnergyPlus 25.1 stops at random if another zone has an operative temperature control | A thermostat that controls nothing, in every version of EnergyPlus | The code of EnergyPlus is the same in all of them, and the results of the simulations that end do not change. The other way, not to add the operative temperature controls in those models, would change their setpoints | `give_idle_thermostats` of `accim.sim.hvac.thermostats` |
| 18 | A `DemandManager:Thermostats` object that names a thermostat that the VRF systems replace | An error before anything changes, as with the setpoints based on the PMV | EnergyPlus stops with it, and only the user knows what it has to manage then | `check_demand_managers` of the same module |
| 19 | The output IDFs of accim 1.0.0 and 1.1.0 as input IDFs | Left out with a warning, or an error, as those of accim 0.x | Their programs halve the floor area and the air volume of the zones, and those of 1.0.0 have no setpoints on the design days; `add_accis_objects` does not write again the programs that a model has | `accis_kind` of `accim.sim.ems.previous_accis` |
| 20 | The zones whose only thermostat is one of thermal comfort, with `ex_ac` and `ex_mm` | They get one of temperature, with the setpoints of accim | They were left without any, and nothing asked their HVAC systems for heating or cooling | `accim.sim.hvac.existing` |
| 21 | `existing_hvac_operative_temperature_control=False` and `existing_hvac_radiant_setpoints=False` in a model that has the ACCIS already | They do not undo what an earlier call did, and a warning says so | The model does not keep what it had before, and nothing in it tells the thermostats of an earlier call from those of a model of DesignBuilder, which have the same names | The same module |
| 22 | The staged thermostats of the model | The VRF systems remove them; the setpoints based on the PMV leave them, with a warning | EnergyPlus takes their setpoint temperatures instead of any other. The VRF systems replace the HVAC systems that they control; the setpoints based on the PMV keep them | `accim/sim/hvac/vrf.py`, `accim/sim/pmv_index.py` |
| 23 | How the hourly results of the parametric module are aggregated by default | The unit of the output decides, and the words of its name only when it does not say it; the outputs of EnergyPlus without a unit are averaged | It is what EnergyPlus does with them: a COP of 4 was 192 after 48 hours, without a warning. **It changes the tables by day, month and run period** of those outputs; `agg_funcs` gives any function, as before | `_default_aggregation` of `accim/parametric_and_optimisation/hourly.py` |
| 24 | `AddAccis` with `setpoint_type='pmv'` on one of its own output IDFs with `hvac_off_with_windows_open` or the changeover | It takes the IDF, since both go first, as with (1) | It was left out with the advice to take them away by hand | The order of the calls in `AddAccis` |
| 25 | An EMS variable of the model named `DesignDay`, with the ACCIS in mixed mode | Left, as a task of [[../TODO.md]] of low priority | Its name is in the programs of every model in mixed mode, and no known model has it | — |

- **On (13), the author**, on that evening, in another session, once they had seen a year of the sample model in Seville
  with both options: "Lo que no me convence de lo del intento y bloqueo es que se exceda la consigna y el límite de confort y eso produzca un timestep de discomfort; para mí, algo de lo más importante es que las horas queden efectivamente dentro de confort, ya sea por ventilación o por aire acondicionado".
  It came after the decision, and goes before it: whether the condition on the load comes by default, and the rule near
  the limits of comfort, are a task of [[../TODO.md]] that waits for their answer. Nothing of the code has changed.
- **And the records that were provisional**: those of 2026-12-26 (the refusal of the options in the zones with
  Fanger thermostats), 2026-12-25 (the Fanger model, and what the ACCIS refuses), 2026-12-24 (three: the hourly
  results, the mixed mode of the setpoints based on the PMV, and the HVAC system off with the windows open) and
  2026-12-23 (four: check 2 and the IDD of the tests, the changeover, the candidates for the rule, and the data of
  the SET) are accepted as they are, but for what the table changes: choice 5 of the changeover ("nothing takes it
  away", now 4), decision 2 of 2026-12-25 (the warning is now a replacement, 3), and choice 7 of the first of this
  day (what the message advises, 4). That of the notebook of the SET (2026-12-22) still waits for the author, who
  wanted to read its page.
- **Kept from the entry of the rule of mixed mode, which leaves [[../TODO.md]]** (in full in the history of that file,
  commit `153d507b`): the words of the author of 2026-12-23 with which the changeover was designed. The rule: "para que
  el AC dejara de funcionar y las ventanas se abrieran en cuanto bajara del cooling setpoint, habría que usar otro
  VentCtrl, no?" and "Añade esa regla nueva al todo.md". The lock: "Lo del bloqueo de una hora quiero que sea
  simplemente una opción, y no necesariamente una hora, sino que el usuario pueda especificar el tiempo; me sugieres
  algo distinto?". The difference: "El usuario puede definir esa diferencia de temperatura y que sea otro valor en lugar
  de 2K? Me gustaría que pudiera".
- **Not decided**, because each needs the author, or a harder design than this day's: the notebook of the SET and the
  rows of the full table of the setpoints (the author looks at them), the simulations of block F (out of the
  repository), the setpoints of the SET without the ACCIS (left with an analysis in [[../TODO.md]] for the model that
  the author named for the hard tasks), and the merge of pull request #14. Reporting the two bugs of EnergyPlus, (10)
  and (17), to its developers is for the author too: nothing was sent to anybody.
- **Consequences**: (9) changes the results of the models with the setpoints based on the PMV whose HVAC systems are
  sized by the heating load of the zones: in the example `5ZoneAirCooled` of EnergyPlus in Chicago, in January, its
  zones were below the heating limit for 54 to 239 of their 253 occupied hours, and are for 18 to 23; with the VRF
  systems of accim, whose size follows the cooling, the energy changes by 3 % at most. (10) changes those of the models
  with two or more zones with several groups of occupants in EnergyPlus 22.2 or later. (16) changes the size of the HVAC
  systems of the conditioned zones without occupants whose windows were open on the design days, and (23) the aggregated
  tables of the outputs whose words said the contrary of their units. (3) changes those of the models
  that had thermal comfort thermostats: a zone was cooled more than 0.5 K below the cooling setpoint of the ACCIS in 247
  of 288 timesteps, and in none now. The others refuse what stopped EnergyPlus, or change no result.

## 2026-12-26 — `hvac_off_with_windows_open` and the changeover of the ACCIS are refused in the zones with thermal comfort (Fanger) thermostats

- **Status**: the refusal, **decided by the author** on 2026-12-26 ("Rechazar con error", of the three choices that
  the task of [[../TODO.md]] put to them: refuse, warn, or leave it to check 2 and to the documentation; the
  recommendation of Claude Code, the model Claude Fable 5.2, was the first one). How it is done in each way, below,
  was decided by Claude Code while the author could not attend, and accepted on 2026-12-26 by Claude Code, by delegation of the author ([[#2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation|the record of 2026-12-26]]), but for the advice of choice 7:
  `changeover_temp_diff=False` takes the changeover away since then.
- **Context**: both options act through the setpoint temperatures of the ACCIS, and a zone that a thermal comfort
  (Fanger) thermostat controls does not follow them: the schedules get −100 and 100 °C with a window open and the
  HVAC system goes on heating and cooling. Only `AddAccis` refused them, and only with `setpoint_type='pmv'`; the
  third and the fourth review of the mixed mode of the setpoints based on the PMV ([[code-review-2026-12-22.md]],
  7.23) found four other ways in which a zone with such a thermostat got them without a word, and that check 2 of
  `verify_accim_simulation()` passed its setpoints. The author asked first whether the improved mixed mode was not
  applicable to the adaptive setpoints: it is, and they have it (sections 4.2.8 and 4.2.9 of the detailed use); the
  task is about the zones whose thermostat is of the PMV, whose mixed mode is that of `accim.sim.pmv_mixed_mode`.
- **Decision** (the choices of the implementation, `accim.sim.ems.thermal_comfort_zones`):
  1. **One rule, in both directions**, with a `ValueError` before anything of the model changes: accim does not give
     one of the options to a zone with a thermal comfort thermostat, and does not give such a thermostat to a zone of
     the ACCIS that has one of them. The first half is three of the four ways of the task (`modify_accis()`, the
     modifiers of the parametric module and `AddAccis`); the second one is its fourth way (the setpoints based on the
     PMV) and two more that the task did not name and that give the same thermostats: the VRF systems with
     `setpoint_type='pmv'` (`add_vrf_system()`, and the ACCIS added to a model that has it) and
     `accim.utils.convert_standard_to_comfort_thermostats()`.
  2. **A zone has such a thermostat if a `ZoneControl:Thermostat:ThermalComfort` object names it**, by itself or in
     a `ZoneList`. One whose control type schedule is a `Schedule:Constant` of 0 controls nothing at any time and is
     not counted (the review of that day found such a zone refused, and reported by check 2 in a simulation that was
     right); the other schedules are not read, so a thermostat that controls its zone a part of the year counts.
  3. **`AddAccis` looks at the model once the ACCIS is added**: with the existing HVAC systems and
     `existing_hvac_operative_temperature_control=True`, the default, the ACCIS removes the thermal comfort
     thermostats of the occupied zones, which follow its setpoints, so the options work there and are taken. The
     error names the input IDF and stops the call before any output IDF is written, as the other errors of the
     arguments for a model do. (A model with the setpoints based on the PMV in the folder is left out with a warning
     since 2026-12-25, which is another case: nobody asked anything for that model. So is, by the same check, an IDF
     with the options given to `AddAccis` with `setpoint_type='pmv'`.)
  4. **What is refused is the request, not the state**: a call that gives an option to a zone that has it already
     with its thermostat (a model written by hand, or by accim before this day) is refused; one that takes the option
     away, or that does not name it, is not, so such a model can still be changed and repaired. The refusal of
     2026-12-25 that was taken back stopped a call that repeated what the zones had while three ways of getting
     there were open; they are closed now.
  5. **The parametric module also looks when the parameters are set** (`set_parameters`), for the models of the
     study: the error comes then, and not in the first simulation that writes the option (as the parameters of the
     setpoints of the hooks are tried when they are set).
  6. **Check 2 reports every timestep with a window open of a zone with the option, or with the changeover, and
     such a thermostat** (`Check2_NoSetpoints`), whatever its schedules have: what the check promises is that the
     thermostat has no setpoints, and that thermostat has those of the PMV. If the outputs have its control type
     schedule, the timesteps in which it is 0 are not reported (the schedules are compared in them, as in any zone);
     without it, the line of the summary says that it is taken as other than 0. Its rows have no values (NaN), as the
     other rows of the check that are not the comparison of two numbers.
  7. **The messages say what works**: to give the option to the other zones (`zone_arguments`) or, from the
     parametric module, which writes it in all the zones, that the model cannot have that parameter; and for the
     changeover, which `modify_accis()` cannot take away, to start from the model without the ACCIS. Not to remove
     the thermostats, which leaves without any a zone whose temperature thermostat the setpoints replaced, nor to
     add the ACCIS again, which keeps the changeover (both were in the first messages, and the review tried them).
- **Consequences**: errors where accim wrote an option that did nothing: `modify_accis()` and the two modifiers on
  a model with `setpoint_type='pmv'` or with the setpoints of `accim.sim.apmv`; `AddAccis` with the options on a
  model that keeps thermal comfort thermostats; the setpoints, `add_vrf_system()` and the conversion of the
  thermostats on a model of the ACCIS with the options. No model without those thermostats changes (no golden file
  changes), and no result of a model that worked. A model of the ACCIS in mixed mode with Fanger thermostats has
  neither of the two improved mixed modes (`mixed_mode=True` of the setpoints refuses a model with the ACCIS in mixed
  mode): the way to have the setpoints based on the PMV with it is the ACCIS without mixed mode (`vrf_ac`, or
  `add_vrf_system()` alone) and `mixed_mode=True`.
- **Alternatives considered**: a warning (the choice that the author did not take): the option would still be in
  the model, doing nothing. Making the options act on a thermal comfort thermostat too (on its PMV setpoints and on
  its air temperature setpoints, as the mixed mode of the setpoints does): the windows of that zone would follow the
  setpoint temperatures of the ACCIS and its coils the PMV, two controls that nobody asked to join. Refusing in
  `AddAccis` by the input model, before the ACCIS is added: it would refuse the models whose thermal comfort
  thermostats the ACCIS removes, in which the options work. Reading the control type schedule of the thermostat: it
  can be any kind of schedule, and one that is not 0 all the year controls the zone a part of it.
- **For the author**: whether a call that repeats the option of a zone that has it with its thermostat should pass
  (4); whether `AddAccis` should leave such a model out with a warning and go on with the other IDFs of the folder,
  as it does with the models that have the setpoints, instead of stopping (3); and whether `modify_accis()` should
  be able to take the changeover away, so that what the messages say is one call (its building blocks can:
  `remove_inputs` and `set_changeover_code`).
  Answered on that day, by delegation of the author ([[#2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation|the record of 2026-12-26]], 4 and 5): no, no, and yes.

## 2026-12-25 — The setpoints based on the PMV give the Fanger model to the occupants, and the ACCIS refuses the models with these setpoints that it cannot take

- **Status**: decided by Claude Code (the model Claude Fable 5.2) without asking, with the instructions of the author
  of 2026-12-24 ("quiero que busques más cosas que puedas mejorar; quiero que no pares de trabajar de forma
  autónoma"; "si tienes que tomar alguna decisión tú, haz lo de creas mejor"); accepted on 2026-12-26 by Claude Code, by delegation of the author ([[#2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation|the record of 2026-12-26]]), but for the warning of
  decision 2: the VRF systems replace those thermostats since then.
- **Context**: a third and a fourth independent review of the mixed mode of the setpoints based on the PMV
  ([[code-review-2026-12-22.md]], 7.23) found models that EnergyPlus refuses without a word of accim, in code that
  was there. `apply_apmv_setpoints()`, `apply_epmv_setpoints()` and `apply_pmv_setpoints()` left the operative
  temperature controls of the thermostats that they replace (fixed; no decision in it), and behind that the People
  objects of those models had no Fanger model, which only `add_vrf_system()` and `set_pmv_input_parameters()` (to
  the objects that get a schedule from it) gave. And in the other order of the calls, the setpoints first: the ACCIS
  with `setpoint_type='temperature'` took the Fanger model from the People objects, and the VRF systems of accim
  (the ACCIS with `setpoint_type='pmv'`, or `add_vrf_system()`) gave a second thermal comfort thermostat to each
  zone of a model that had got the setpoints without them.
- **Decision**:
  1. **The setpoints give the Fanger model** to the People objects that have not it (to their `People:Definition`
     objects, in EnergyPlus 26.2), in their first empty field and beside the models that they have, with
     `accim.sim.people.add_thermal_comfort_model`. The thermal comfort thermostat that these functions write and the
     EMS sensor of the PMV need it, so a model without it could not run. A People object without an empty field for
     it is a `ValueError` before anything changes. The inputs of the Fanger model (the schedules of the work
     efficiency, the clothing insulation and the air velocity) are not touched: EnergyPlus names those that a People
     object lacks, and `set_pmv_input_parameters()` gives them.
  2. **The ACCIS and the VRF systems refuse what EnergyPlus would refuse** (`accim.sim.build.check_pmv_setpoints`,
     before the model is scanned), in a model that has these setpoints (the EMS programs `apply_<index>_<zone>` with
     their `set_zone_input_data_<zone>`): with `setpoint_type='temperature'`, always; with `setpoint_type='pmv'` and
     in `add_vrf_system()`, if its thermal comfort thermostats are not those of the VRF systems of accim (`<zone>
     Comfort Control`), that is, if the setpoints were applied without them. A `ValueError` of `add_accis_to_idf()`
     and of `add_vrf_system()`; `AddAccis`, which works on the IDFs of a folder, leaves that model out with a warning
     and goes on with the others. What works stays: the setpoints after `add_vrf_system()` and then the ACCIS with
     `setpoint_type='pmv'`, whose results are those of the model without the ACCIS. Only refusals of what stopped
     EnergyPlus; one thing more is a warning and not an error, since the model runs: the VRF systems of the ACCIS
     with `setpoint_type='temperature'` on a model with thermal comfort thermostats and without these setpoints,
     which keep the control of their zones.
  3. **A `DemandManager:Thermostats` object that names a thermostat that the setpoints replace is a `ValueError`**,
     before anything changes: EnergyPlus stopped with it, and what to do with a demand manager (take the thermostat
     out of it, or the manager out of the model) is for the user. A `FaultModel:ThermostatOffset` object of such a
     thermostat, which EnergyPlus ignores, is left with a warning.
- **Consequences**: (1) changes the People objects of the models that could not run, and no other (an object with
  the Fanger model stays as it is): no golden file of the 39 configurations changes for it. (2) and (3) are errors
  for models that EnergyPlus refused, and a script that made the output IDFs of a folder in which one model has the
  setpoints gets those of the others, where it got one more that did not run.
- **Alternatives considered**: (1) a warning when the People objects have no Fanger model: it would be given in the
  order of the calls that the documentation shows (the setpoints first, `set_pmv_input_parameters()` afterwards), in
  which nothing is wrong. (2) Refusing every model with these setpoints, whatever the setpoint type: simpler, but it
  would stop a combination that works; making the ACCIS take the control from the setpoints: it would have to remove
  them from the model, which nothing of accim does; and giving the zone one thermostat for both: the VRF systems
  look for theirs by its name, and it is code of the ACCIS that was not touched. (3) Removing the thermostat from
  the demand manager: a manager without thermostats is another error of EnergyPlus.
- **Tried and taken back**: `modify_accis()` refusing `hvac_off_with_windows_open` and the changeover in the zones
  with Fanger thermostats, as `AddAccis` does with `setpoint_type='pmv'`. The fourth review showed that it closed
  one of four ways of writing them there (the modifiers of the parametric module, `AddAccis` with the thermal comfort
  thermostats of a model and the setpoints applied afterwards are the others) and that it stopped a call that
  repeats what the zones have. It is a task of [[../TODO.md]] for the author, and the documentation says what
  nothing checks. (Done on 2026-12-26, in the four ways, by the choice of the author: the entry above.)

## 2026-12-24 — The hourly results of the parametric module: what the EMS reads and the opening factors are averaged by default

- **Status**: decided by Claude Code (the model Claude Fable 5.2) without asking, with the instruction of the author
  of that day ("si tienes que tomar alguna decisión tú, haz lo de creas mejor"); accepted on 2026-12-26 by Claude Code, by delegation of the author ([[#2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation|the record of 2026-12-26]]).
- **Context**: the daily, monthly and run period tables of the hourly results of the parametric module
  (`get_output_df()` and the others) add up over time the columns whose names have a word of an extensive quantity or
  none that the function knows, and average those of the temperatures, of the indices of comfort, of the rates and
  of the coefficients. So the outputs of what the EMS reads (the detailed outputs of mixed mode of the ACCIS, of
  2026-12-23, and those of the mixed mode of the setpoints based on the PMV), the opening factors of the windows and
  the wind speeds were added up, which means nothing: the month of an opening factor was the sum of its hours.
- **Decision**: those columns are averaged by default: the names with "Read by the EMS", "Opening Factor", "Wind
  Speed", "Zone Air Volume" and "Zone Floor Area" (the last two, constants that the EMS reports for each zone). No
  other column changes, and `agg_funcs` gives any column another function, as before. Added on 2026-12-25, after
  the third and the fourth review of the mixed mode of the setpoints based on the PMV: the names with "Schedule
  Value" (the setpoints of the thermostats, and the schedules of the windows without an AirflowNetwork), "Expectancy
  Factor", "Correction Factor" and "Activity Level" (the outputs of the ePMV and of its metabolic correction).
- **Consequences**: a study that aggregated those columns with the defaults gets their means instead of their sums.
  It is a change of the default results of a function, small and towards what the numbers mean, without a
  deprecation; `agg_funcs={'<column>': 'sum'}` gives the sums. The names are matched by those words only, so an
  output of EnergyPlus with them in its name is averaged too (the opening factors of the AirflowNetwork and the wind
  speeds of the site and of the zones, which are not sums either).

## 2026-12-24 — The setpoints based on the PMV on a model of the ACCIS: the variables of the season are declared once

- **Status**: decided by Claude Code (the model Claude Fable 5.2) without asking, while the author could not attend
  ("quiero que busques más cosas que puedas mejorar; quiero que no pares de trabajar de forma autónoma"), and
  **approved by the author that same day**, on reading in the report of the work that such a model works now instead
  of being refused with an error ("para las decisiones pendientes, me parecen bien; si tienes que tomar alguna
  decisión tú, haz lo de creas mejor").
- **Context**: EnergyPlus refused every model of `add_accis_to_idf(..., setpoint_type='pmv')` (`vrf_ac` and `vrf_mm`)
  to which `apply_apmv_setpoints()`, `apply_epmv_setpoints()` or `apply_pmv_setpoints()` were applied afterwards: the
  EMS global variables `CoolingSeason`, `CoolSeasonStart` and `CoolSeasonEnd` were declared twice (found by the
  independent review of the mixed mode of these setpoints, `notes/code-review-2026-12-22.md`, 7.23; it is so in accim
  1.1.0 too). The two ways were a ValueError in the functions of the setpoints for a model with the ACCIS, or the
  variables declared once.
- **Decision**: **the variables are declared once** (`_add_global_variables` of `accim/sim/pmv_index.py` looks at
  every name of every EnergyManagementSystem:GlobalVariable object, whatever its case, instead of the first name of
  each). Measured before deciding: with them declared once, the model of the ACCIS (`vrf_ac`) with the setpoints of
  the aPMV has, in every timestep of a week of July and of a week of January of the sample model in Seville, the
  results of the same setpoints after `add_vrf_system()` with the same supply air method (the aPMV, the operative
  temperatures, the setpoints of the thermostats and the electricity of the HVAC system: no difference). A model of
  `AddAccis` with `setpoint_type='pmv'` is the model of `add_vrf_system()` with the programs of the ACCIS besides,
  which do not act on its Fanger thermostats, so nothing was a reason to refuse it; and the documentation already
  speaks of these setpoints "in a model with the ACCIS" (the People objects, section 4.8).
- **Consequences**: such a model simulates, with the setpoints of the index in place of the −0.5 and 0.5 of the ACCIS.
  Each side sets the three variables for itself in each timestep before it reads them (the ACCIS in the programs of
  its zones, `SetInputData_<zone>` and `SetAST_Master`, which `RunACCIS_<zone>` runs; the setpoints in
  `set_cooling_season_input_data` and `set_cooling_season`, whose calling managers come after), so each has the season
  of its own arguments: tested across 1 June, the beginning of a season of the setpoints that is not that of the ACCIS.
  The programs of the ACCIS stay, with their outputs of temperature setpoints that the thermostats do not follow, as
  in any model of `setpoint_type='pmv'`. With `vrf_mm`, the windows keep the mixed mode of the ACCIS, by its
  temperature setpoints, and `mixed_mode=True` of the setpoints is a ValueError. If the author prefers the ValueError
  for every model with the ACCIS, it is a line in `apply_pmv_index_setpoints` (beside `_check_other_indices`).

## 2026-12-24 — Mixed mode of the setpoints based on the PMV (the aPMV, the ePMV and the PMV), with its changeover: the choices of the implementation

- **Superseded in part on 2026-12-28** by the author: its changeover goes, and it has the two modes of
  `mixed_mode_control` ([[#2026-12-28 — Mixed mode has two modes, and the rule compares the same moment; the static setpoints, BRA Rupp, the setpoints based on the PMV, and the VRF systems on models with HVAC systems|the record of that day]]).
- **Status**: asked by the author on 2026-12-24, of the two tasks of `TODO.md` that the entry below left: "Haz las
  tareas del todo sobre el modo mixto con consignas adaptativas y apmv setpoints; mantén el funcionamiento actual, y
  añade el funcionamiento del todo". So choice 1 is of the author (an option, the present behaviour kept), and the
  design is that which the task recommended, its option (1). The other choices are those of Claude Code (the model
  Claude Fable 5.2), taken without asking. **The author approved, that same day, those that the report of the work put
  to them**: the defaults of `min_outdoor_temp` (no limit), of `changeover_trial_tolerance` (0.1) and of
  `changeover_max_air_changes` (0); the windows open only while the zone is occupied; and the fans of the VRF systems
  keep running with the windows open ("para las decisiones pendientes, me parecen bien; si tienes que tomar alguna
  decisión tú, haz lo de creas mejor"). That report had the numbers of Seville alone: the years of the other climates
  were simulated afterwards, and in the cold ones the default of `min_outdoor_temp` costs much more (the consequences,
  below), which the author has not seen yet. The other choices of this entry, which that report did not list one by
  one, were taken with the instruction of that answer, to decide what seems best, and accepted on 2026-12-26 by Claude Code, by delegation of the author ([[#2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation|the record of 2026-12-26]]),
  the default of `min_outdoor_temp` too, with the numbers of the cold climates.
- **Context**: the adaptive setpoints needed nothing (they have `hvac_off_with_windows_open` and `changeover_temp_diff`
  in the programs of the ACCIS). The setpoints of `apply_apmv_setpoints()`, `apply_epmv_setpoints()` and
  `apply_pmv_setpoints()` had no mixed mode: their windows kept the control of the model, and in a year of the sample
  model in Seville its coils had load with the windows open in 466 and 495 h (490 and 510 in this entry until the
  third review of that night, `code-review-2026-12-22.md`, 7.23: those were its hours of heating plus those of
  cooling).
- **Decision**:
  1. **An option, off by default** (`mixed_mode=False`): the models without it, and the golden files that there were,
     do not change.
  2. **In the EMS programs of the setpoints, without the ACCIS and without the Python API backend** (option (1) of the
     task), in a module of its own, `accim/sim/pmv_mixed_mode.py`: one program for each zone,
     `apply_mixed_mode_<zone>`, with its own calling manager after those of the index, so no program of the index
     changes. Option (2), the setpoints of the aPMV as temperatures of the ACCIS with the hook of the PMV, was not
     taken: it needs the ACCIS, pythermalcomfort and the API backend.
  3. **The arguments are those of the three functions** (and of `apply_pmv_index_setpoints`), with the names of
     `AddAccis` where they mean the same (`max_wind_speed`, the three of the opening factor, the five of the
     changeover). `add_mixed_mode()` gives it to a model that already has the setpoints.
  4. **Neither heating nor cooling while the windows are open is part of it, not an argument**: this mixed mode has no
     earlier results to keep, and the author's rule is that it should never happen ("o se refrigera con las ventanas
     cerradas, o se ventila sin HVAC activo").
  5. **Besides the PMV setpoints of a zone without occupants (−100 and 100), the EMS sets the air temperature
     setpoints of the thermostat** (the actuators `Zone Comfort Control`, −100 and 100 °C; Null in the other
     timesteps). Found with EnergyPlus: with −100 and 100 a Fanger thermostat keeps the air between its minimum and
     maximum dry-bulb temperatures (12.8 and 40 °C in the VRF systems of accim), and the coil of a zone whose open
     windows cooled its air to 12.8 °C heated it with them open. The task said only "the schedules have −100 and 100".
  6. **The rule is on the scale of the index**: the windows are open with the index above the ventilation setpoint and
     below the cooling setpoint (with its tolerance), as the operative temperature in the ACCIS. The setpoints compared
     are those that the thermostat follows (0 instead of a heating setpoint above it or of a cooling one below it).
  7. **The ventilation setpoint is the middle of the two setpoints plus `ventilation_setpoint_offset`** (0), on the
     scale of the index, as ventilation controls 0 and 2 of the ACCIS with the setpoints of a hook; an offset of minus
     half the band is the heating setpoint, as ventilation controls 1 and 3. No argument `ventilation_control`.
  8. **The opening factor is that of ventilation controls 2 and 3** (by how much cooler the outdoor air is, with the
     defaults of `AddAccis`, 1, 6 and 0.25; `min_opening_factor=1` is the full opening of controls 0 and 1), written
     without the branch of the program of the ACCIS for an outdoor air temperature at or below 0 °C, which adds that
     temperature instead of subtracting it.
  9. **`min_outdoor_temp` is a temperature (°C), not an offset below the heating setpoint**, which a Fanger thermostat
     has not as a temperature; its default, −50, is no limit, as that of `AddAccis`, and so is that of `max_wind_speed`
     (50). A default that matters is left for the author, with that of the ACCIS (the entry below).
  10. **The windows are those of mixed mode of the ACCIS** (`AccimModel._scan_windows`), and the model changes as there
      (the occupant ventilation controls and the hybrid ventilation managers are removed; the natural ventilation
      objects open with a schedule, without their limits). The opening geometry of the windows of the model is not
      changed (`vrf_mm` gives the full opening to those named `_Win`). The program `CloseWindowsOnDesignDays` of
      `add_vrf_system()` gives up the windows that the mixed mode takes, which closes them on the design days itself.
  11. **What the HVAC system did is read from the coils of the VRF systems of accim, or from the load to the setpoints
      of the thermostat** with another system, by itself, as `vrf_mm` and `ex_mm`.
  12. **Only while the zone is occupied**, as in the ACCIS ("the windows of an occupied zone", in the task): the model
      loses the ventilation of its own control in the empty hours.
  13. **The changeover is that of the ACCIS** (the same trial, lock and condition on the load, the same defaults), with
      **the tolerance of the trial on the scale of the index**, 0.1 by default: the EMS does not know the temperature
      that the thermostat gives to a PMV setpoint, and while the coils of the sample model cooled, its aPMV was no
      more than 0.06 above the cooling setpoint in 99 % of the timesteps. With the default tolerance of the cooling
      setpoint (−0.1), 0.1 is the setpoint without its tolerance.
  14. **Each argument is a number or a dictionary by zone whose missing zones take the default of the argument**,
      without the `default_<argument>` of the other arguments of these functions. `mixed_mode` itself is of the whole
      model; its input of each zone, `mixed_mode_<zone>`, can be 0, which keeps its windows closed (HVAC mode 0 of the
      ACCIS), for the parametric module.
  15. **The parameters of the parametric module have the prefix `pmv_`** (`pmv_mixed_mode`, `pmv_min_outdoor_temp`,
      `pmv_changeover_temp_diff`...): the parameters of all the types share their names, and those without it are of
      the ACCIS, two of them with other units. Their modifiers give the mixed mode to a model without it.
  16. **Its outputs include what the EMS read** (the operative and outdoor temperatures, the wind speed and the coils
      or the load), always, so that check 2 of `verify_accim_simulation` can follow the rule in any simulation at
      timestep frequency. `Table` names the ventilation setpoint and the opening factor after the zone.
  17. **It cannot be removed from a model. Its changeover can**: the mixed mode given again (`add_mixed_mode()`, or
      the function of the setpoints with `mixed_mode=True`) has the inputs of that call, so a zone without
      `changeover_temp_diff` in it loses its changeover, and what the zone no longer has goes with it (the output of
      its air volume, which no program would set, and its variables). The function of the setpoints called again
      without `mixed_mode` leaves the mixed mode as it is (and, as before this change, the programs of the setpoints
      that the model has: it does not change them). `set_mixed_mode_inputs()`, for the parametric module, changes only
      what it is given. With `hvac_sensors='load'`, the zones of a model in mixed mode that read their coils read the
      load from then on.
  18. **The inputs of `set_mixed_mode_inputs()` can come in any order**, since the parametric module applies the
      parameters of a simulation one after the other, in the order of a dictionary of the user: an argument of the
      changeover other than its difference waits in the programs of the zones without the changeover, and the two
      temperature differences of the opening factor are checked against each other only if both come in the same
      call (with the maximum one below the minimum one, the opening factor is a step at the maximum one). The other
      way was a ValueError in the middle of a study, for an order that says nothing of the model wanted.
  19. **Check 2 takes what the HVAC system did with the windows open from what the EMS read at the beginning of the
      next timestep**, which is always among the outputs of the mixed mode, rather than from outputs of the coils
      added to every model (it takes those too, if the outputs have them). The first version needed outputs that the
      models do not request, and the first independent review showed that it passed a model that heated with its
      windows open.
  20. **The mixed mode requests the air temperature setpoints that the thermostats follow** (*Zone Thermostat Heating
      Setpoint Temperature* and *Cooling*), **at timestep frequency only**: check 2 sees with them that the thermostat
      has no setpoints while the windows have an opening and that it has them back afterwards (the second review:
      a model whose program never gave them back passed). Only at timestep frequency, at which check 2 is done: at the
      others, their means would mix −100 or 100 °C with the setpoints of the other timesteps.
- **Consequences**: measured in a year in Seville of the sample model with the setpoints of the aPMV (`DEVLOG.md`): no
  timestep with a window open and a coil with load. Without the changeover, the electricity of the HVAC system is 4 %
  below that of the model with its windows always closed and 9 % above that of the model without mixed mode, whose
  windows also open in the empty hours; with the changeover at 2 K, 22 % below that of the mixed mode without it, with
  82 and 37 h above the cooling limit instead of 17 and 10, and 20 % below with the condition of 10 air changes per
  hour, without those hours. The cost is cold, above all with the changeover, which also opens the windows in winter:
  93 and 102 h below the heating limit, 56 and 84 without it, and half of them with `min_outdoor_temp=12`. In 58
  years of the same model with 13 other weather files (`DEVLOG.md`), no timestep with the option has a window open
  and a coil with load, and in the eight cooler climates the mixed mode takes 21 to 71 % of the electricity of the
  HVAC system of the model without it (whose windows are open with a coil with load in 1,100 to 2,100 h of each
  zone), and the changeover 22 to 52 % more. **The default of `min_outdoor_temp`, no limit, costs cold in the cold
  climates**: 194 to 365 h below the heating limit in Aberdeen, London, Chicago, Golden and Washington (270 to 514
  with the changeover), with the air of the occupied zones down to −5 °C in Chicago; with 12 °C, 23 to 106 h (75 to
  266) for 1 to 11 % more electricity. It is documented, and the default is not changed: it is that of the ACCIS,
  and the author approved it; whether these numbers change that is for the author. Left for
  the author: the names and the defaults (those of `min_outdoor_temp`, of `changeover_trial_tolerance` and of
  `changeover_max_air_changes` above all); whether the windows should also open in the empty hours; and whether the
  fans of the VRF systems should stop with the windows open. Not done: a hysteresis below the ventilation setpoint;
  `mixed_mode` for some zones only; the dictionaries by zone in the graphical user interface. An independent review
  of the work found ten things, which were fixed (`notes/code-review-2026-12-22.md`, 7.23), and one in the code that
  was there, fixed afterwards (the entry above): EnergyPlus refused a model with the ACCIS and then these setpoints
  (three EMS global variables declared twice), with or without mixed mode.

## 2026-12-24 — Neither heating nor cooling while the windows are open in mixed mode, as an option: the choices of the implementation

- **Status**: asked by the author on 2026-12-24 ("impleméntala así"), in answer to the proposal of an option of accim
  of its own, «sin HVAC con las ventanas abiertas», for the heating and the cooling, off by default so that the
  existing models do not change, to be used in all the strategies of the study when it is simulated again. So choices
  1 to 3 are of the author. The others are those of Claude (the model Claude Opus 5.6), accepted on 2026-12-26 by Claude Code, by delegation of the author ([[#2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation|the record of 2026-12-26]]).
- **Context**: in HVAC mode 2 the thermostat of a zone keeps, while its windows are open, the setpoints of the last
  timestep with them closed, so its coil can start with the windows open, which close in the next timestep because the
  coil had load. The author saw it in a figure of two days of July: "se abren las ventanas y se refrigera a la vez (lo
  cual no debería pasar nunca, si lo podemos evitar; o se refrigera con las ventanas cerradas, o se ventila sin HVAC
  activo)". It is change (a) of the comparison of 2026-12-23 (below), which the changeover, of the same day, left out,
  measured, for the author.
- **Decision**:
  1. **An option of its own, apart from the changeover**. `changeover_temp_diff` changes when the windows open, and
     takes the cooling setpoint away while they are open; this one does not change when they open or close, and takes
     both setpoints away. A zone can have one of them, both or none.
  2. **One option for the heating and the cooling**, not one for each.
  3. **Off by default**: the output IDFs without it, and the golden files that there were, do not change.
  4. **Its name**: `hvac_off_with_windows_open`, True or False (the input `HVACoffVent` of the EMS, 1 in the zones
     with it; the parametric module gives it 1 and 0, since its parameters are numbers).
  5. **It takes the setpoints away from the thermostat** (100 °C for cooling and −100 °C for heating, those that accim
     gives to a zone without occupants), rather than the availability of the systems: it needs no object more, it is
     the same for the VRF systems of accim and for the existing ones, and it stops what the author asked for, the
     heating and the cooling. The fan of a VRF system keeps running, as it does in the other timesteps without load
     (440 W in the office of the study: 905 kWh in the hours of the year with the windows open with the causal band, 6
     % of the electricity of its HVAC system); to stop it is another change, left for the author.
  6. **A program of its own for each zone, after those of its windows** (`ApplyHVACoff_<zone>`), rather than other
     lines in ApplyAST_<zone>, where the script of the comparison has them: it reads the opening factors that the
     windows have in the timestep, it goes with the programs of accim and with those of the changeover without another
     version of each, and the models without it have nothing new. The results are the same (`DEVLOG.md`).
  7. **The windows that an opening factor of 0 shuts count as closed** (ventilation controls 2 and 3 with
     `min_opening_factor=0`): the zone has its two setpoints then, or it would have neither windows nor HVAC system.
     It is choice 11 of the changeover, for both setpoints.
  8. **HVAC mode 2 only**: in mode 1 the thermostats have no setpoints, in mode 0 the windows do not open, and on the
     design days they are closed.
  9. **`modify_accis` takes it away with `False`**, which it cannot do with the changeover: the option is a program
     and a line, so the model without them is that of before.
  10. **Errors and warnings**: a ValueError with a script type without mixed mode, with `setpoint_type='pmv'` in
      `AddAccis` and in a model with the ACCIS of an earlier version; a warning if no output IDF has HVAC mode 2, and
      if the zones that get it have no windows that accim opens.
- **Consequences**: measured in a year in Seville of the office of the study (`DEVLOG.md`): no hour with the windows
  open and heating or cooling, for −1.2 % of the electricity of the HVAC system with the causal band, −0.5 to −0.6 %
  with ASHRAE 55, EN 16798-1 and fixed setpoints, and −8.2 % with those of the PMV, whose band of 2 K has 244 h below
  the heating limit instead of 32: nothing closes the windows within a timestep, and the heating with them open hid a
  part of it. A minimum outdoor temperature that matters (`min_outdoor_temp_offset`) limits that. Since the saving of
  a strategy with a narrow band is larger, the option changes the comparisons between strategies: all of them need it,
  or none. Left for the author: the name; whether it becomes the default (it would change every model in mixed mode);
  the default of `min_outdoor_temp_offset`; and the fan. The setpoints of the aPMV, of the ePMV and of the PMV with
  Fanger thermostats have no mixed mode, so they do not have the option: the author asked for tasks for them, which
  are in `TODO.md`.

## 2026-12-23 — Check 2 of the verification with what the EMS reads, and the IDD of the session of the tests (decided without the author)

- **Status**: accepted on 2026-12-26 by Claude Code, by delegation of the author ([[#2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation|the record of 2026-12-26]]). The author could not attend that evening and said: "Toma las mejores
  decisiones que consideres y apúntalas, no te puedo atender, trabaja de forma autónoma" (and, before, to look at
  `TODO.md` for more work, "hay que consumir la cuota"). These are the choices of Claude Code (the model Claude
  Fable 5.2) for the two entries of `TODO.md` that the work on the changeover had left that day.
- **Context**: (1) check 2 of `verify_accim_simulation` took whether the HVAC system of a zone was off from the
  outputs of its coils at timestep frequency, the means of the timestep, and the EMS reads the last system timestep:
  939 false mismatches in a year of the sample model with ventilation control 3, without the changeover
  (`DEVLOG.md`). (2) The tests of `tests/core` passed or failed by which model their process read first.
- **Decision**:
  1. **The models report what the EMS reads of the HVAC system of each zone, and check 2 takes it**: outputs of the
     EMS of copies of its sensors (`<zone>_CoolCoil`, `<zone>_HeatCoil`; `<zone>_LoadToSetpoint` with the existing
     HVAC systems) that a new program, `ReadHVACSensors`, makes when the programs of the ACCIS run, at the beginning
     of each timestep. Not outputs of the sensors themselves, which was the first version: with the ACCIS alone they
     have the same values (measured: 432 timesteps of 432), but EnergyPlus reads the sensors again at every calling
     point at which an EMS program runs, so in a model with a program of its own later in the timestep they have
     what the coil does in the timestep itself (the second review of that day: 63 timesteps of 432, and 24 false
     mismatches). Their names: `Cooling Coil Rate Read by the EMS_<zone>`, `Heating Coil Rate Read by the
     EMS_<zone>` and `Load to Setpoint Read by the EMS_<zone>`. Each of those objects is added if the model lacks
     it, and a model that runs a program of the name of that one at another calling point too gets a warning (the
     third review of that day).
  2. **Only with `output_type='detailed'`, in mixed mode**, as the outdoor air temperature and the wind speed of the
     zones of the windows, which are there for the same check: the output IDFs of the other output types, and their
     results, do not change. (The standard outputs request every output of the EMS that the model has, so the new
     ones are made with the detailed ones, not before.)
  3. **Without them, check 2 keeps taking the means and reporting those windows**, with a note in its summary, as
     the documentation had chosen (accepting both states wherever a coil worked would hide a window opened with the
     HVAC system on).
  4. **The state of the changeover (its lock and its trial) is not reported**: the check leaves the first timesteps
     of an environment unchecked until that state cannot matter (the entry of the changeover, below, choice 9).
  5. **The tests of `tests/core` read a model of EnergyPlus 25.1 first** (a fixture of the session in their
     `conftest.py`, where that version is installed), which is what happens when their files run in their
     alphabetical order in one process: no test changes, and a split in processes no longer decides the result.
     Those of `tests/parametric_and_optimisation` are left as they are (no failure was seen in them).
- **Consequences**: the output IDFs of `output_type='detailed'` in mixed mode have two outputs more for each zone
  (one with `ex_mm`) at each frequency, and their golden files change. A model made before, or with the standard
  outputs, is checked as before, with the note. The models of another version than 25.1 that a test reads first
  with `load_idf` in its own process (none today) would need the fixture to step aside.

## 2026-12-23 — The changeover from the cooling to the windows in mixed mode, in the package: the choices of the implementation

- **Superseded on 2026-12-28** by the author: the changeover goes ([[#2026-12-28 — Mixed mode has two modes, and the rule compares the same moment; the static setpoints, BRA Rupp, the setpoints based on the PMV, and the VRF systems on models with HVAC systems|the record of that day]]).
- **Status**: asked by the author on 2026-12-23 ("Perdona, sí, implementalo"), who had decided that day that the
  changeover is a new option of mixed mode, that its lock is an option whose length the user gives, and that the
  difference between the temperatures is the user's too (the statuses of the entry of mixed mode of `TODO.md` that
  quote the author). The other choices, below, are those of Claude Code (the model Claude Fable 5.2),
  accepted on 2026-12-26 by Claude Code, by delegation of the author ([[#2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation|the record of 2026-12-26]]), but for choice 5: `changeover_temp_diff=False` takes the changeover away since then.
- **Context**: the comparison of the entry below measured three changes of the rule of the windows of mixed mode,
  with a script that wrote them in the EMS programs of its models. The author asked for one of them, the changeover,
  in the package, with its difference and its lock as arguments of the user.
- **Decision**:
  1. **Arguments of their own, not a new ventilation control**: `changeover_temp_diff` is the switch (None, the
     default, for no changeover) and the difference. The ventilation controls choose the ventilation setpoint and the
     opening factor, and the changeover works with the four of them.
  2. **With the changeover, the zone is not cooled while its windows are open, in every opening** (its thermostat
     has no cooling setpoint), not only after a changeover: a changeover needs the cooling stopped, and a thermostat
     that stops it in some openings and keeps the setpoint of another timestep in the others would be harder to
     explain than either. **The heating does not change**: the heating setpoint is not written while the windows are
     open, as in the programs of accim. The first version of this day stopped the heating too (the rule `chg2` of the
     comparison, as it was measured, which was the recommendation of that entry); a year of the sample model through
     `AddAccis` changed it (`DEVLOG.md`): with the heating off, the windows that the rule opens in winter (with any
     outdoor temperature, unless `min_outdoor_temp_offset` says otherwise) take a zone below its heating setpoint
     before they close: 18 to 175 h of the occupants 0.5 K or more below it in the year (2 to 44 without the
     changeover), and, with ventilation control 3, a zone that alternated in every timestep of the mornings of
     January between the windows open with its air at 9 °C and the heating. It saved 53 to 76 % of the electricity
     for heating, most of which heats with the windows open in the present rule. But the author asked for the
     changeover of the cooling, and the heating off with the windows open is change (a) of the comparison, which
     `TODO.md` leaves for the author: it stays out of the option, measured, for the author to decide.
  3. **Five arguments, with the values of the rule that was measured as their defaults**: the difference (no
     default: it is the switch; the examples and the measurements have 2 K), `changeover_lock_time` (60 minutes; 0
     for none), `changeover_trial_time` (20 minutes) and `changeover_trial_tolerance` (0.5 K), and
     `changeover_max_air_changes` (0, no condition on the load). The lock has a default above 0 because without it a
     changeover that fails is tried again as soon as the cooling comes back; the condition on the load is off by
     default because the number of air changes that the windows of a building give is not known to accim.
     **Measured afterwards in four climates** (Seville, Guangzhou, Sydney and Montreal; `DEVLOG.md`), that default
     is the one that costs comfort where the windows cannot take the load of the coils: in the sample model, the
     occupants are 120 to 384 h of the year above the cooling limit with it (10 to 33 h without the changeover), and
     10 to 50 h with 10 air changes per hour, which gives up 1.5 to 5.6 points of a saving of 6 to 37 %; in the
     office of the validation study, 12 h or less (41 with the setpoints of the PMV in Sydney) without the
     condition. **It stays 0** (decided without the author, who could not attend: "Toma las mejores decisiones que
     consideres y apúntalas"): the author asked for a changeover by the difference between the temperatures, a
     default of 10 would put in every model an estimate of what its windows ventilate that accim cannot check, and
     the documentation recommends 10 for the models whose windows do not hold their zones (section 4.2.8). For the
     author: whether 10, or another number, is the default.
  4. **The times in minutes, rounded to whole timesteps by the EMS** (`@Round` of the time by the minutes of the
     timestep), so that a model keeps its lock when its timestep changes; the measured rule counted timesteps.
  5. **An optional feature of each zone, as the limiter of the drift**: only the zones with `changeover_temp_diff`
     have its inputs in SetInputData_<zone> and its lines in their programs, so the output IDFs without it, and the
     golden files that there were, do not change; `modify_accis` keeps its arguments, and cannot remove it. The
     arguments of `AddAccis` are numbers, not lists: the names of the output IDFs do not change.
  6. **Its lines go into the programs of accim** (`ApplyAST_<zone>` and `SetWindowOperation_<window>`, written again
     from `APPLY_AST_MIXED_MODE` and `SET_WINDOW_OPERATION` with them), and only where the programs of the model are
     those of this version of accim; the windows follow what the program of their zone decides, since the trial and
     the lock are a state of the zone.
  7. **The lock is set whenever the open windows close at the cooling setpoint**, also after an opening that was not
     a changeover, as in the measured rule: the windows could not keep the zone below it in either case. A lock of
     several hours can then delay the changeover of the evening (the documentation says so).
  8. **With the existing HVAC systems (`ex_mm`), the cooling is the negative part of the load to the setpoints of
     the thermostat of the zone**, which the programs of mixed mode already read to know whether the system is off;
     the condition on the load takes it (the sensible load) where the VRF systems take the total rate of the coil.
  9. **Check 2 of `verify_accim_simulation` follows the changeover** one timestep after the other, by the inputs of
     each zone, rather than reporting the windows of those zones as not checked. The state that the warm-up days of
     an environment leave is not in the outputs, so the check leaves its first timesteps unchecked until that state
     cannot matter: as many timesteps in a row as the longer of the lock and the trial, and one more, in which no
     changeover could be tried and no lock could be set (a fixed number of timesteps, the first version, is not
     enough: a state of the check that is not that of the programs can set a lock of its own later than them, which
     the review of that day suspected and a test shows). A window counts as closed in those timesteps when the
     outdoor air or the occupancy do not allow an opening, or when it is shut and an open one would have an opening
     factor above 0; and a window without a timestep checked (a run shorter than its lock) is reported as not
     checked, not as a pass (the second review of that day). The state as outputs of the EMS would make this exact,
     and is left out.
  10. **Its arguments are parameters of the parametric module** (the accim predefined and custom models, and the
      setpoints of the hooks), with modifiers whose inputs wait for the switch, as those of the limiter; the tab of
      the parametric study of the graphical user interface lists them, as it must list every parameter, and its tab
      of `AddAccis` has their fields with those of mixed mode (none with the field of the difference empty).
  11. **No changeover to windows that would stay shut, and no cooling off for windows that are**: with ventilation
      controls 2 and 3 and a minimum opening factor of 0, the windows are shut when the outdoor air is
      `opening_factor_max_temp_diff` cooler than the zone or more (at that difference exactly too). The changeover
      is not tried then (found by the first review: the cooling stopped for nothing), and in the timesteps in which
      the windows that the program of the zone has open are shut so, the zone has its cooling setpoint, as with its
      windows closed (found by the third review: the outdoor air can get that much cooler in the timestep after a
      changeover, and the openings of the rule of accim with the HVAC system off have that opening factor too).
  12. **A model is checked before anything of it is written**: `modify_accis` and the modifiers of the parametric
      module raise their ValueError (programs of mixed mode that are not those of this version of accim) with the
      model as it was (found by the review: the inputs and a part of the programs were left written).
- **Consequences**: left out, for the author to decide: the hysteresis below the ventilation setpoint of the
  comparison (with a narrow band, as that of the setpoints of the PMV, about half of the changeovers are followed by
  cooling within the hour without it); the heating off with the windows open, with the changeover or without it
  (asked by the author on 2026-12-24, as another option: `hvac_off_with_windows_open`, the entry of that day, above);
  outputs of its own (the changeovers, the lock); `print_setpoint_ems_code`; a way to remove it from a model; and the
  defaults, which are first guesses measured in two models and four climates (`DEVLOG.md`). With
  `min_opening_factor=0` the changeover is of little use in the sample model (−4.5 % for 75 and 79 h above the cooling
  setpoint, since its windows open little when the outdoor air is a few K cooler than the zone; choice 11 covers the
  windows that are shut, not those that are nearly shut): the documentation says so, and a condition on the opening
  factor (in the condition on the load, for instance) is left for the author. The heating with the windows open of the
  present rule stays, and the changeover adds to it where the windows overshoot below the heating setpoint (with the
  setpoints of the PMV, in Seville: 483 h of the year, 286 without it, and a quarter more heat; in Sydney, 708 h
  instead of 466, and 41 % more heat). `modify_accis` takes the changeover in a model whose setpoints are those of the
  PMV (`setpoint_type='pmv'` of `add_accis_to_idf`), which `AddAccis` refuses: it does not know the setpoint type of a
  model, as with the limiter of the drift.

## 2026-12-23 — Mixed mode: candidates for the rule that switches between the windows and the air conditioning, compared in a year in Seville (no rule chosen)

- **Status**: evidence for the author, who chooses the rule (the entry of `TODO.md` "Mixed mode: another rule to
  switch between the windows and the air conditioning, tried in Seville", left by the author on 2026-12-23: "which
  rule to try is not decided"). The candidates, their parameters and the recommendation below are those of Claude
  Code (the model Claude Fable 5.2), after the author's "Continua con las tareas pendientes de forma autónoma" of
  that day; accepted on 2026-12-26 by Claude Code, by delegation of the author ([[#2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation|the record of 2026-12-26]]). Nothing of the package changes. The same day, in another session, the
  author asked for the changeover of (b) below as a new option of mixed mode, and decided that its lock is an
  option whose length the user gives, not an hour by rule (the two statuses of that entry of `TODO.md` that quote
  the author); and, in this session, that the difference of the changeover is the user's too, not 2 K by rule (the
  status of the difference, in the same entry). On 2026-12-24 the author asked for (a) too, for the heating and the
  cooling, as another option (`hvac_off_with_windows_open`, the entry of that day, above). The rest stays open.
- **Context**: in HVAC mode 2, the windows of an occupied zone open only if its coils had no load in the previous
  timestep, and while they are open its thermostat keeps the setpoints of the last timestep with them closed
  (`accim/sim/ems/program_lines.py`). Measured in a year of the model of the validation study in Seville
  (`DEVLOG.md`, the entry of this day): a quarter to a half of the hours with cooling have outdoor air 2 K cooler
  than the zone or more, the cooling runs up to 11 days without a stop with the causal band (35 with the setpoints
  of the PMV), and the coils work with the windows open (cooling, 19 h; heating, 286 h with the setpoints of the
  PMV).
- **Decision** (what was tried, not what accim does):
  1. **Three changes, tried one by one and together**, each one a candidate by itself: (a) what the thermostat of a
     zone does while its windows are open (it keeps its setpoints, as now; it takes those of the rule in every
     timestep; or it stops); (b) a changeover from the cooling to the windows when the outdoor air is cooler than
     the zone by some difference, with the coil stopped while they are open, a trial of two timesteps in which the
     zone may be 0.5 K above the cooling setpoint, and a lock of an hour after the windows fail to keep the zone
     below it; (c) a hysteresis below the ventilation setpoint for the open windows. And, for (b), a condition on
     the load: only if some air changes per hour of outdoor air could take what the coil gave.
  2. **The candidates are written in the EMS programs of the models of a script of `tools/`**
     (`tools/mixed_mode_rules.py`), not in `accim/`: the entry leaves the rule, and whether accim takes it as an
     option or as the default, to the author. The script writes the present rule again in the same way, and its
     results are those of the model as accim writes it, column by column: the check that the comparison is of the
     rules and not of the script.
  3. **Two models**: that of the validation study, in which the author saw the problem, with three of its cases (the
     causal band, EN 16798-1 and the setpoints of the PMV), and the sample model of accim, as a building of another
     kind. Seville only, as the entry says.
  4. **The recommendation of Claude Code**, for the author to take or leave: (a) the thermostat off while the
     windows are open, since a coil that heats or cools a zone with its windows open is what the present rule does
     by accident (the thermostat does not stop: it keeps setpoints of another timestep), with a minimum outdoor
     temperature for the windows that matters (`min_outdoor_temp_offset`), since the heating no longer hides the
     cold air; (b) the changeover at 2 K, with the lock and with the condition on the load, as an option of mixed
     mode and not as its default, until it is tried in more climates and models: it is what takes the cooling out
     of the nights of the hot spells (−28 and −32 % of the electricity of the HVAC system of the year with the
     causal band and with the setpoints of the PMV, −8.5 % with EN 16798-1), and without the condition on the load
     it fails in a building as the sample model (the hours above the cooling limit, from 25 to 149); (c) the
     hysteresis as a parameter of its own, 0 by default, and never below the heating setpoint.
- **Consequences**: none for the package until the author chooses. Open for the author: which of the three changes
  accim takes, and whether as options (new arguments of `AddAccis` and `modify_accis`, and new input variables of the
  EMS) or as the default of HVAC mode 2, which would change the results of every model in mixed mode (and the golden
  files of `vrf_mm` and `ex_mm`); the parameters (the difference of the changeover, the trial, the lock, the air
  changes, the hysteresis), which are first guesses; `ex_mm`, where whether the HVAC system heated or cooled is read
  from the load to the setpoints and a changeover needs its sign; and whether the opening factor of ventilation
  controls 2 and 3, which is at its minimum when the outdoor air is coldest, stays as it is. The script and its test
  stay in the repository for the comparison to be made again.

## 2026-12-23 — The data of the causal comfort zone in the ESO file (the SET, its setpoints and its inputs): the choices of the implementation

- **Status**: asked by the author on 2026-12-23 ("En las tareas pendientes, debe haber una para generar los
  resultados de SET y SET-setpoints en el .eso; aplícalo"), with the entry of `TODO.md` that another session wrote
  that day from what the author asked there ("The data of the causal comfort zone in the ESO file: the inputs of the
  SET, the SET and its setpoints on the scale of the SET"). The choices below are those of Claude Code (the model
  Claude Fable 5.2), accepted on 2026-12-26 by Claude Code, by delegation of the author ([[#2026-12-26 — The decisions that waited for the author, and those of the pending tasks, taken by Claude Code by their delegation|the record of 2026-12-26]]).
- **Context**: the models of the setpoints based on the PMV report the index of each zone and its setpoints
  (`PMV_<zone>`, `PMV Heating Setpoint_<zone>`...). Those of the hooks of the SET reported the SET of each zone only
  with `method='bisection'` (so with comfort standard 24), never the setpoints of the SET, which were in the results
  only as the operative temperatures of the thermostats, and of the inputs of the SET only the relative humidity that
  the hook read (`HookRH_<zone>`): the other inputs had to be put together from outputs of EnergyPlus of two rows
  (the air temperature of the row before, the mean radiant temperature of the row), from the schedules of the People
  objects, which another function requests (`add_people_input_outputs`), and from the arguments of the hook. The
  figures of notebook 11 drew the operative temperature because of it (choice 3 of
  [[#2026-12-22 — The notebook of the setpoints of the SET in mixed mode, with figures of its hourly results: the choices of the implementation|the entry of 2026-12-22]]).
  The entry was not in `TODO.md` when the work began: the first part (the SET and its setpoints) was done on the
  reading of the request alone, as what the models of the PMV do; the entry, written while it was being done, added
  the inputs.
- **Decision**:
  1. **The outputs are those of the models of both functions of the SET**, `apply_set_setpoints` and
     `apply_sun2026_setpoints` (and so of the output IDFs of comfort standard 24 of `AddAccis`), always, without an
     argument and without another function: the entry asks for them in the models of comfort standard 24, and both
     functions make the same hook.
  2. **`SET_<zone>` with the table of the setpoints too** (`method='table'`, the default of `apply_set_setpoints`
     and that of `'set setpoints'` in the parametric module): the hook calculates one SET of numbers for each zone
     and timestep in the callbacks (about 30 µs), with the mean radiant temperature of the zone, as it did by
     bisection, and `prepare()` calculates a SET with the table too, before the library of the API of EnergyPlus is
     loaded. Until now the table calculated no SET in the callbacks, which was its reason when the SET of
     pythermalcomfort stopped the process there (2026-11-10); since `prepare()` (the same month) it does not. What
     it costs: a hook with the table that is given as an object to a simulation in another process now imports
     pythermalcomfort there (some 2 s; the hook made from the arguments that the model keeps did already).
  3. **The setpoints of the SET are `SET Heating Setpoint_<zone>` and `SET Cooling Setpoint_<zone>`** (°C of SET,
     averaged; the EMS global variables `SET_H_SP_<zone>` and `SET_C_SP_<zone>`), named as those of the setpoints
     based on the PMV. They are the numbers of the hook (`set_heating_setpoint` and `set_cooling_setpoint`; with
     comfort standard 24, those of its comfort mode), which it sets in every timestep in which it runs, also in
     those in which it gives no setpoints of the operative temperature: they are averaged outputs. They have no
     copies without the tolerance: the tolerance of the ACCIS is on the operative temperature.
  4. **With the fallback of the EMS, its program sets the setpoints of the SET** (in every timestep without a hook),
     and not the inputs, which are those of the hook: the SET of the fallback is that of the Pierce model of
     EnergyPlus. Without a hook and without the fallback, all of them are 0, as the other outputs of a hook.
  5. **The inputs of the SET as the hook used them are seven outputs of their own, set with `SET_<zone>`**: `SET
     Input Air Temperature_<zone>`, `SET Input Mean Radiant Temperature_<zone>` (°C), `SET Input Air Speed_<zone>`
     (m/s), `SET Input Relative Humidity_<zone>` (%), `SET Input Metabolic Rate_<zone>` (met), `SET Input Clothing
     Insulation_<zone>` (clo) and `SET Input Posture_<zone>` (1 for sitting and 2 for standing), in the order of the
     arguments of `standard_effective_temperature` (the EMS global variables `SETin_MAT_<zone>`...
     `SETin_Posture_<zone>`). They are the values with which `SET_<zone>` is calculated: the temperatures and the
     humidity that the sensors read, the occupants of the hook or of the People object, and, with
     `air_speed_heating`, the air speed of the two with which the SET of the zone was calculated. The hook sets them
     in the timesteps in which it calculates the SET and in no other, so they keep their values with it (and are 0
     until the first one of each environment), and `standard_effective_temperature` of the outputs of a timestep is
     `SET_<zone>` in every timestep (`set_input_outputs` gives their names). The first version of this change took
     `HookRH_<zone>`, the relative humidity that the hook reads in every timestep, for that of the inputs, and named
     the other six after it (`HookMAT_<zone>`...): an independent review of that version found that, where the hook
     calculates no SET (an activity level of 0 at night), `HookRH_<zone>` went on changing and the SET of the
     outputs was up to 1.1 K away from `SET_<zone>`; so the relative humidity of the inputs is one of the seven, and
     their names say that they are those of the SET.
  6. **`Table` names them** `<zone>_SET Heating Setpoint (°C)`, `<zone>_SET Cooling Setpoint (°C)`, `<zone>_SET
     Input Air Temperature (°C)`... (their names with their units), averages them, and gives them block and building
     values, but for the posture. `HookRH_<zone>` stays as it was (`Table` does not name it).
  7. **Check 4 of `verify_accim_simulation` calculates them again**, in the zones that it can calculate again:
     `Check4_SET_H_SP` and `Check4_SET_C_SP` (named after their EMS variables, since the names of their outputs have
     spaces), in the timesteps in which the hook ran, and `Check4_SETin_MAT`... `Check4_SETin_Posture`, in those in
     which it calculated the SET; and `Check4_SET` also with the table. As before, a zone whose hook reads the
     occupants from the People objects is checked only with the outputs of their schedules at timestep frequency
     (`add_people_input_outputs`), which the models do not request by themselves (verdict 9 of 2026-12-13): the
     review asked whether the new outputs were checked in a model of comfort standard 24 as it is prepared, and
     they are not, for that rule.
  8. **Not the hooks of the PMV and of the ATHB**, which report their index (`HookPMV_<zone>`, `ATHB_PMV_<zone>`) and
     not its setpoints nor its inputs (that of the ATHB, its adapted clothing insulation and metabolic rate): the
     entry is about the SET.
  9. **The models prepared before are not changed**: the hook sets variables that they do not report, and
     `modify_set_setpoints` writes their programs of the feedback without the new lines.
  10. **Notebook 11 is not changed**: its figures still draw the operative temperature and its setpoints; its page
      was run again because the number of the outputs that it prints changes.
- **Consequences**: the models of both functions have nine outputs more for each zone at each of their frequencies
  (ten with the table of `apply_set_setpoints`), so their ESO files are larger, and the golden files of the two
  configurations of comfort standard 24 (`b23` and `b24`) were written again. The setpoints and the results of the
  simulations do not change. The hook with the table calculates the SET in the callbacks. [[../DEVLOG.md]] has what
  was measured; [[../TODO.md]] keeps the entry, with what is left: the verdict of the author on these choices (the
  names above all, which the users will see), and whether the hooks of the PMV and of the ATHB get the same.

## 2026-12-22 — The notebook of the setpoints of the SET in mixed mode, with figures of its hourly results: the choices of the implementation

- **Status**: asked by the author on 2026-12-22, once they had the link of the page of the notebook to read it
  (point 18 of the verdicts of 2026-12-13): "quiero que añadas algún gráfico en el que se vea temperatura (o pmv, o
  set), calefacción, refrigeración, y ach; si es necesario, cambia el modo a modo mixto". The choices below are those
  of Claude Code (the model Claude Fable 5.2): **provisional, pending author**.
- **Context**: tutorial 11 of the examples of the parametric module
  ([[#2026-12-12 — The notebook of the setpoints of the SET: the choices of the implementation|its choices of 2026-12-12]])
  ran its two studies in full air-conditioning, and had no figure. The air changes of a model in full
  air-conditioning are those of its infiltration alone, so the figure that the author asks for needs mixed mode.
- **Decision**:
  1. **Part 1, the parametric simulation with the hook, is in mixed mode** (`script_type="vrf_mm"`, the default of
     the module), with the defaults of the arguments of the ACCIS for it (ventilation control 0, no offset of the
     ventilation setpoint, and the windows closed with the outdoor air more than 7 K below the heating setpoint or
     with a wind speed above 6 m/s). The notebook is about the setpoints: its text names the parameters of mixed
     mode, and leaves them as they are.
  2. **Part 2, the optimisation with the fallback of the EMS, stays in full air-conditioning**, with its results of
     before: the author asked for a figure, and mixed mode was needed only where the figure is. The function of the
     notebook that loads the model, `load_sample_model`, takes `full_air_conditioning=True` to keep the natural
     ventilation of the model closed, as it did for both parts.
  3. **The figures are drawn by a function of the notebook, `plot_hourly_week`, with matplotlib**, and not by
     `plot_hourly_period` of the module, which draws one energy variable and shades the hours of another one: the
     author asks for the heating, the cooling and the air changes. For each row of the plan, three panels, one over
     the other, with the time axis in common and no second y-axis: the temperatures (the outdoor air, and the mean
     of the two zones of the operative temperature and of the heating, cooling and ventilation setpoints), the
     electricity for cooling and for heating of each hour (the meters `Cooling:Electricity` and
     `Heating:Electricity`), and the air changes of the natural ventilation (*Zone Ventilation Current Density Air
     Change Rate*, the mean of the two zones). Of the three that the author allowed, the temperature is the operative
     one, that of the setpoints of the thermostats; the SET of the zones is an output of the hook only with
     `method='bisection'`, which Part 1 does not use.
  4. **Two rows of the plan, both with 0.5 clo**: the lowest and narrowest band of the setpoints (a SET of 21 to
     25 °C) and the highest and widest one (22 to 28 °C). **Two weeks, each a figure: 15 to 21 January and 9 to 15
     April**, chosen from the results of the year: the first one has the most heating, and no natural ventilation;
     the second one has natural ventilation, heating and cooling in both rows. From June to August the windows do
     not open in the first row, and in 28 hours in the second one: the system cools in almost all the hours.
  5. **The hourly outputs are read with `get_hourly_df_parametric`**, from the output files of those two
     simulations, so the run keeps the folders of its simulations (`keep_dirs=True`: some 40 MB with the year). The
     outputs of the figures are selected with those of the study, without the copies of the setpoints without their
     tolerance, and only `SETsaturated_<zone>` is a reader, as before.
  6. **The colours are those of the hourly plots of accim** (`#0072B2` for cooling, `#D55E00` for heating and
     `#009E73` for ventilation, each one the same in the three panels), which pass the checks of a palette for
     colour-blind readers on white (the separation of every pair, and the contrast).
  7. With a run period without those weeks (the quick trial that the notebook suggests, and its test), the figures
     draw the first days of the run period.
- **Consequences**: the results of Part 1 are those of mixed mode (its rows need 11,003 to 19,808 kWh of cooling
  and 30 to 161 kWh of heating in the year; in full air-conditioning, 11,510 to 19,984 kWh and 0 to 146 kWh), and
  the text of the notebook says what the figures show, among it the little heating that follows some hours of
  natural ventilation in the week of April. Its page was run and exported again (the table of the non-dominated
  solutions of Part 2 is that of before), and its test checks the hourly outputs and the figures. The entry of
  `TODO.md` of the notebook has what is left: the look of the author at the new page, and the options of 2026-12-13
  that were not asked for.

## 2026-12-22 — `setup.py` asks for SALib 1.5.2 or later

- **Status**: accepted (the author, on 2026-12-22: "Sube el requisito"). It supersedes point 11 of
  [[#2026-12-14 — The verdicts of the author on the provisional choices of the sensitivity analysis and of its error in loaded sessions|the verdicts of 2026-12-14]],
  `SALib>=1.4.8`.
- **Context**: that verdict took the requirement from the code of SALib, not from a run, and left the runs with the
  oldest and the newest SALib as an entry of `TODO.md`. The author asked for them on 2026-12-22, before the release
  of 1.2.0. In the environment that pip makes from `setup.py` (SALib 1.6.0, numpy 2.5.5 and pandas 3.1.2, with Python
  3.14), the 53 tests of the sensitivity analysis pass with SALib 1.6.0 and 1.5.2, and some fail with SALib 1.5.1 and
  1.5.0, which give a list to `pandas.unique` (pandas 3 refuses it), and with SALib 1.4.8, which uses `np.NAN` and
  `ndarray.ptp` (NumPy 2 has neither): [[../DEVLOG.md]]. Claude Code (the model Claude Fable 5.2) recommended
  `SALib>=1.5.2`, the oldest SALib that works where accim is tested and where pip installs it today, and said that it
  implies NumPy 2.0 or later, which SALib 1.5.2 requires; the other way was to keep `SALib>=1.4.8` and to say in the
  documentation which SALib NumPy 2 and pandas 3 need.
- **Decision**: `setup.py` asks for `SALib>=1.5.2`.
- **Consequences**: pip updates an older SALib when it installs accim, and NumPy 1 with it: accim 1.2.0 is for NumPy
  2.0 or later (the *Migration* of the entry of `CHANGELOG.md`). The suite of accim is run with NumPy 2 and pandas 3.
  Read the Docs, whose requirements ask for `numpy<2`, already built the documentation with SALib 1.5.2 and NumPy
  1.26.4, with a message of pip and no error (the logs of its builds of 2026-12-14), so its builds are not expected
  to change. The test of the requirement, the paragraph of *Sensitivity analysis* of the documentation of the module
  and section 103 of `CAMBIOS_CODIGO_v1.2.0.md` say the new requirement, and its entry leaves `TODO.md`.

## 2026-12-22 — Ruiji Sun confirmed the SET of the causal model, and the validation study of F3 was simulated out of the repository

- **Status**: recorded on 2026-12-22 by Claude Code (the model Claude Fable 5.2) from the messages of the author with
  Ruiji Sun, which the author asked it to read ("mira en mi correo las comunicaciones con ruiji; juraría que ya lo
  había confirmado"). The decisions are those of the author, of 2026-12-05; no code changes with this entry.
- **Context**: the entry of `TODO.md` "The message of the author to Ruiji Sun: the SET of the causal model, and the
  choices of the validation study" waited for his answers, and that of block F, for the choices of the study. The
  author sent the message on 2026-11-19, with the study as narrowed that day
  ([[#2026-11-19 — The validation study of F3: no minimum heating setpoint by default, and one case of the causal SET model|the decisions of 2026-11-19]])
  and four questions, and Ruiji Sun answered on 2026-12-04. The repository did not have the answers.
- **The answers of Ruiji Sun** (2026-12-04):
  1. The SET of Sun, Brager & Schiavon (2026) is the column `set` of the ASHRAE Global Thermal Comfort Database II,
     that is, `set_tmp` of pythermalcomfort: what the decisions of 2026-11-12 took, inferred from the code of the
     database, is confirmed.
  2. He agrees with the band as published, without a minimum heating setpoint (decision 1 of 2026-11-19).
  3. He asked for occupants at 1 met and 0.2 m/s, instead of the 1.06 met and 0.14 m/s of the model, and suggested
     fewer cases to compare with (one adaptive model instead of two) and fewer locations (Ningbo and Atlanta besides
     Seville, and not Singapore).
- **What the author decided with them** (the answer of 2026-12-05), which changes the decisions of 2026-11-19 and of
  [[#2026-11-24 — The validation study of F3 in mixed mode: the hooks in mixed mode, the PMV setpoints as temperature setpoints, five cases and thirteen locations|2026-11-24]]:
  1. The causal band is compared with three cases: the PMV setpoints of -0.5 and 0.5, the fixed setpoints of 20 and
     26 °C and ASHRAE 55 (80 %). The case of EN 16798-1 goes to the supplementary data.
  2. The occupants are at 1 met and 0.2 m/s in every case, with the clothing insulation of before (it was the
     activity and the air speed of the model: decision 5 of 2026-11-19).
  3. The locations are fifteen: Ningbo and Atlanta, besides the thirteen of 2026-11-23.
  4. Each case is simulated in mixed mode and with the windows closed all the year (it was mixed mode: decision 3 of
     2026-11-24), with the zone occupied in every hour of the year and a constant exchange of 164 L/s of outdoor air
     (0.7 air changes per hour).
  5. The simulations of the present were finished by then, and those of the future scenarios (SSP2-4.5 and SSP5-8.5,
     2050 and 2080) were running.
- **Consequences**: the entry of the message leaves `TODO.md`, since its definition of done is met, and the SET of the
  hooks of accim (`set_tmp`) is that of the model, by its first author. The study was simulated out of this
  repository, with the files of the article of the author, so the entry of block F of `TODO.md` is behind it: it has
  a status that says so. What of the study comes to the repository is for the author to say: the script
  `tools/indoor_adaptation_study.py` is that of 2026-11-24 (five cases, thirteen locations, the occupants of the
  model, mixed mode).

## 2026-12-22 — The draft of the issue for EnergyPlus on its Pierce SET is not sent either

- **Status**: accepted (the author, on 2026-12-22).
- **Context**: the decisions of 2026-11-12 left the draft of an issue for the repository of EnergyPlus
  ([[BORRADOR_issue_EnergyPlus_SET_Pierce_2026-11-12.md]]: the two differences between the code of its Pierce SET and
  its Engineering Reference, with what was measured by activity level) for the author to post if they saw fit, once
  the program of the SET of ASHRAE 55 that the code cites was checked. It was not an entry of `TODO.md`. On
  2026-12-22 Claude Code (the model Claude Fable 5.2) named it to the author among what was pending out of `TODO.md`.
- **Decision**: the author does not post it ("tampoco voy a contactar"), as the report to eppy of the entry below.
- **Consequences**: no code changes. The draft is kept as the record of what was measured on 2026-11-12, with a note
  at its top that says that it is not sent. The documentation still gives the differences between the two SETs by
  activity level (sections 4.7.6, 4.9.2 and 4.9.3 of the detailed use), and `tests/core/test_pierce_set.py`
  reproduces them.

## 2026-12-22 — The time that eppy 0.6 takes to write the objects with many fields is not reported to eppy

- **Status**: accepted (the author, on 2026-12-22). It supersedes point 19 of
  [[#2026-12-13 — The verdicts of the author on the provisional choices of pull request 12 and on the questions of TODO.md|the verdicts of 2026-12-13]],
  by which the report was for the author to send.
- **Context**: the draft of the issue ([[BORRADOR_issue_eppy_EpBunch_repr_2026-12-13.md]]) waited for the author since
  2026-12-13, as an entry of `TODO.md` ("Report to eppy the time that `EpBunch.__repr__` of eppy 0.6 takes to write
  the objects with many fields"). On 2026-12-22 the author asked Claude Code (the model Claude Fable 5.2) which tasks
  were pending, and got the eight entries of `TODO.md`, that one among them.
- **Decision**: the author drops it: "vamos a quitarla, no vamos a contactar". The issue is not sent to the
  repository of eppy, by the author or by anybody else for them.
- **Consequences**: the entry leaves `TODO.md`, and no code changes. accim does not wait for an answer of eppy: with
  eppy 0.6 it writes its models with the table of the units of the fields by default
  (`accim.sim.accis.units_from_table`: the decision of
  [[#2026-12-09 — accim writes the models with eppy, and with a table of the units of the fields by default with eppy 0.6|2026-12-09]]),
  which stays. The draft is kept as the record of what was measured on 2026-12-13, with a note at its top that says
  that it is not sent. Nobody follows whether a later version of eppy solves it.

## 2026-12-14 — The verdicts of the author on the provisional choices of the sensitivity analysis and of its error in loaded sessions

- **Status**: accepted (the author, on 2026-12-14). After the fix of the entry of 2026-12-13 below, Claude Code (the
  model Claude Fable 5.2, on the server of the author; the branch `claude/parametric-set-setpoints`, #12) offered a
  review of the provisional choices that remained, and the author asked for it ("Sí, prepáralo"). It was one message
  with 15 numbered points, each with a recommendation (to keep 14 choices as they are, and one change: a minimum
  version of SALib in `setup.py`), and the question of whether to accept all of them; the author answered "Sí, todas".
  The verdicts below are those recommendations, with the numbers of that message.
- **Context**: the two entries of 2026-12-13 below had 14 choices of the implementation marked "provisional, pending
  author": points 4 to 13 of that of the sensitivity analysis, and points 2 to 5 of that of its error in loaded
  sessions. The first one left a question in its consequences: `setup.py` required SALib without a version, and which
  version added `SALib.sample.sobol` had not been found. What was read for that recommendation is in [[../DEVLOG.md]].
- **Decision** (the numbers of the message: 1 to 5, the choices that a study that worked can notice; 6 to 10, those of
  the inner design, which a study that uses the module as before does not notice; 11, the change; 12 to 15, those of
  the error in loaded sessions):
  1. **Without a seed, `sampling_sobol` draws another plan in each call**, as `sampling_morris` did, and neither has a
     seed by default (point 9 of the entry of the sensitivity analysis): a study that needs the same plan in every run
     gives a `seed`.
  2. **The results of the plans of the other samplings are refused** by the sensitivity analysis (point 8).
  3. **Another number of levels than that of the plan of Morris, and `calc_second_order=False` for a plan of Sobol,
     are refused** (point 7).
  4. **The m-n filter leaves whole the plans of Sobol and of Morris**, with a warning (point 11).
  5. **A table that says the sampling of a plan of Sobol or of Morris must have the rows of that plan** (point 12): a
     plan with other rows is simulated as any plan of the user, with a warning, and the analysis of results with other
     rows is refused, with an error that tells the way out.
  6. **The sampling is written in the plan and in the results, not in the object** (point 4). The verdict of
     2026-12-13 said that the object remembers it; the author accepts the attrs of the tables in its place.
  7. **The results that do not say their sampling are analysed as before**, with the arguments of the call (point 5).
  8. **The defaults of `method` and of `num_levels` are those of the plan** (`None`; point 6).
  9. **A resumed run has the sampling of the plan of its checkpoint, and the merged results of two sessions say only
     what both say alike** (point 10).
  10. **The comparators of two runs do not compare the sampling by default** (point 13).
  11. **`setup.py` asks for `SALib>=1.4.8`** (new: the question of the consequences of that entry). It is the first
      version whose functions take every argument that accim gives them: `SALib.sample.sobol`, which `sampling_sobol`
      uses since accim 1.2.0, is of SALib 1.4.6, and the argument `scaled` of `SALib.analyze.morris.analyze`, which
      accim 1.1.0 gave it already, of SALib 1.4.8. That was read in the code of SALib, not run: accim was run with
      SALib 1.5.2 alone. The message offered the runs with SALib 1.4.8 and with the latest release, 1.6.0, each
      installed apart from the Python environment of the server, as something to ask for separately; the author did
      not ask for them, and they are an entry of `TODO.md`. Superseded on 2026-12-22, once they were run:
      `SALib>=1.5.2`
      ([[#2026-12-22 — `setup.py` asks for SALib 1.5.2 or later|the decision of that day]]).
  12. **The error of a session without the problem of besos is a `ValueError`** (point 2 of the entry of the error in
      loaded sessions).
  13. **One text of the error** for the analyses and for the samplings called before `set_problem()` (point 3).
  14. **The analysis of each weather file asks for the problem first**, before its filter, its count of the rows and
      its folder (point 4).
  15. **The error names the three methods and says that the loaded results stay**, and the documentation gives first
      the script of the study up to `set_problem()` (point 5).
  - Not asked again: point 1 of that entry (the bounds of the parameters are not kept with the results), which the
    author decided on 2026-12-13.
- **Consequences**: no choice of the two entries changes, and their status says that the author accepted them on
  2026-12-14. The code of the samplings and of the analyses is that of 2026-12-13. `setup.py` asks for a version of
  SALib, with which the installation of accim 1.2.0 with pip brings SALib 1.4.8 or later to an environment that has an
  older one (what pip does with a requirement that the installed version does not meet; not tried), and a test checks
  the requirement and that the functions of the installed SALib take the arguments of the four calls of accim to
  SALib. The author can change any of the verdicts.

## 2026-12-13 — The sensitivity analysis of loaded results: the error that says what the session lacks

- **Status**: point 1, decided by the author on 2026-12-13. Points 2 to 5, choices of the implementation, accepted by
  the author on 2026-12-14 (the verdicts of that day, above); provisional until then (Claude Code, the model Claude
  Fable 5.2, on the server of the author; the branch `claude/parametric-set-setpoints`, #12).
- **Context**: the two sensitivity analyses take the bounds of the parameters for SALib from the problem of besos of
  the session, and a session that only loaded results has not it: `load_outputs_parametric` gives it a stand-in with
  the names of the parameters and of the outputs, or nothing with a CSV file. In such a session, which is how the
  documentation loads the results, both analyses stopped with an `AttributeError` about an attribute of that stand-in
  or of the session, which did not say what the session lacked ([[../DEVLOG.md]]; found by the second review of the
  change of the entry below, and left in `TODO.md` with two ways to fix it).
- **Decision**:
  1. **The error says what the session lacks; the bounds of the parameters are not kept with the results.** By the
     author, between the two ways of the entry of `TODO.md`: an error that says that the analysis needs the parameters
     of the session with their ranges, with a sentence in the documentation and a test. The other way (the bounds in
     the attrs of the results, so that a session that only loaded them could run the analysis) would change what the
     files of the results keep, and is not done.
  2. **A `ValueError`, in the place of the `AttributeError`.** It is the error of the other refusals of the two
     analyses (another method, other rows, no results). A code that caught the `AttributeError` of before no longer
     catches it; accim has none.
  3. **One error for every session without the problem of besos.** It is raised where the problem of SALib is built
     (`_get_salib_problem`), for the session with the stand-in (the Pickle and JSON files), for the session without a
     problem (the CSV file), and for `sampling_sobol` and `sampling_morris` called before `set_problem()`, which build
     that problem too. Its text is one for all of them: it names the samplings and the analysis, and what it says of
     the loaded results does not apply to a sampling.
  4. **The analysis of each weather file refuses before it writes.** It builds the problem of SALib before its filter,
     its count of the rows and its folder (the folder was made, empty, before the error). Its count of the rows takes
     the number of the parameters from that problem, as that of `run_sensitivity_analysis`, and no longer from the
     names of the inputs of the session without the building (point 12 of the entry below), since the session with the
     stand-in is refused before. A session that lacks the problem and whose results have not the rows of their plan is
     told of the problem first.
  5. **The error names the three methods and says that the loaded results stay.** `set_parameters()`,
     `set_output_readers()` and `set_problem()`, as before the simulations. Measured with the sample model and the
     parameters of the setpoints of the SET: a session made as that of the study that loads the results, a session
     with its model that loads them first, and a session without a model, as the documentation makes it, in which the
     three methods are called after the load, give the indices of the session that simulated. The documentation gives
     the first way first (the script of the study up to `set_problem()`), since the analysis in a session without a
     model was tried with those parameters alone (the three methods, with ranges of the custom model and of the
     setpoints of the aPMV too: [[../DEVLOG.md]]).
- **Consequences**: a script that loaded results and ran a sensitivity analysis stopped before and stops now, with
  another error and, in the analysis of each weather file, without the empty folder. `sampling_sobol` and
  `sampling_morris` before `set_problem()` raise a `ValueError` in the place of an `AttributeError`. The results of
  every analysis that ran are those of before. For the author: whether to keep the bounds of the parameters with the
  results after all (point 1), which was not asked again, and the type and the text of the error (points 2, 3 and 5),
  which the author accepted on 2026-12-14 (the verdicts of that day, above).

## 2026-12-13 — The sensitivity analysis: the sampling that the plans and the results say

- **Status**: points 1 to 3, decided by the author on 2026-12-13 (point 5 of the verdicts of that day, below). Points
  4 to 13, choices of the implementation, accepted by the author on 2026-12-14 (the verdicts of that day, above);
  provisional until then (Claude Code, the model Claude Fable 5.2, on the server of the author; the branch
  `claude/parametric-set-setpoints`, #12). Points 10, 12 and 13 answer three of the defects that an independent review
  of the change found before its commit; a second review, of the change with them, found no defect in what the code
  calculates, and what it found is in points 11 and 12 and in the consequences ([[../DEVLOG.md]]).
- **Context**: `run_sensitivity_analysis` took the method and the number of levels of its analysis from its arguments,
  and SALib cannot tell the plan of one sampling from that of another: measured with SALib 1.5.2, it analyses the
  results of a plan of Morris as those of a plan of Sobol, and the other way round, when the number of rows fits, and
  those of a plan of Morris with another number of levels, without an error, and the indices mean nothing
  ([[../DEVLOG.md]]). `sampling_morris` gave SALib no seed, and `sampling_sobol` drew its plan with
  `SALib.sample.saltelli`, which SALib announces that it will remove. The entry of `TODO.md` of 2026-12-09 had the
  three changes as its definition of done, and the author decided them with the verdicts of 2026-12-13; how they are
  done is decided here.
- **Decision**:
  1. **The analysis is that of the sampling of the plan** (the author's): `run_sensitivity_analysis` and
     `run_sensitivity_analysis_by_epw` take the method and the number of levels from the sampling of the plan, and
     raise an error for the other method.
  2. **`sampling_morris` takes a `seed`** (the author's).
  3. **`sampling_sobol` draws its plan with `SALib.sample.sobol`, with its seed** (the author's): the plans of Sobol
     of the studies change, with the same number of rows.
  4. **The sampling is written in the plan and in the results, not in the object**: each sampling method writes which
     one drew the plan, and with which arguments, in the attrs of its DataFrame
     (`parameters_values_df.attrs['sampling']`, such as `{'method': 'morris', 'num_samples': 10, 'num_levels': 4,
     'seed': 1}`), and `run_parametric_simulation` copies it to the attrs of its results, where the analysis reads it.
     The entry of `TODO.md` and the verdict said that the object remembers it. An attribute of the object would be the
     sampling of the last plan drawn, which is not always the plan that is simulated
     (`run_parametric_simulation(df=...)` takes any plan: notebook 05 draws a plan of Sobol and one of Morris, and
     simulates one of them from a variable), and the results of another session would not have it. With the attrs, a
     copy of the plan keeps its sampling, and so do the Pickle and JSON files of the results
     (`load_outputs_parametric`) and the plan of the checkpoints. Measured with pandas 3.0.3: the attrs go through
     `copy`, `loc`, `reset_index`, `rename`, boolean indexing and Pickle, and not through `merge`; a CSV file has no
     place for them. That the rows chosen from a plan keep them too is what point 12 answers.
  5. **The results that do not say their sampling are analysed as before**, with the arguments of the call and their
     defaults of before (`'sobol'` in `run_sensitivity_analysis`, `'morris'` in `run_sensitivity_analysis_by_epw`, and
     4 levels), and nothing is checked: the results of a plan made by the user or read from a CSV file, the results
     that are read from a CSV file themselves, and those of accim before 1.2.0. accim cannot know their sampling, and
     refusing them would stop the studies that work.
  6. **The defaults of `method` and of `num_levels` are `None`**: those of the plan. A call with the method and the
     number of levels of the plan gives what it gave.
  7. **Another number of levels than that of the plan of Morris is refused**, as the other method is; and
     **`calc_second_order=False` is refused for the results of a plan of `sampling_sobol`**, which always has the rows
     of the second-order indices: measured with two parameters, SALib analyses such a plan without them without an
     error, with total indices of 0.471 and 1.374 instead of 0.021 and 0.872.
  8. **The results of a plan of another sampling method are refused** (`sampling_lhs`, `sampling_full_factorial`,
     `sampling_full_set`): their rows are not a plan of Sobol or of Morris, and before they were analysed as one when
     their number fitted.
  9. **The default seed of both samplings is `None`, and the other arguments of `SALib.sample.sobol` are its
     defaults** (scrambled sequences, no values skipped): without a seed, each call draws another plan. For
     `sampling_sobol` that is new: its plan was always the same.
  10. **A resumed run has the sampling of the plan that it simulates**: that of the plan of its checkpoint when the
      run goes on with it (`resume_plan_source`), also when the same plan is given without its attrs. The merged
      results of two sessions (`merge`) say what the analysis of both needs (the method, and the number of levels or
      the rows of the second-order indices) when the two say it and it is the same, and no sampling otherwise: never
      the number of samples or the seed of one of them, since two calls without a seed, or two sessions with other
      ranges, draw two plans that say the same.
  11. **The m-n filter leaves whole the plans that say that `sampling_sobol` or `sampling_morris` drew them**, in
      `run_parametric_simulation` and in `set_mn_filter` called after the sampling, with a warning. It is a defect
      found with this change: the documentation and the warning of those sampling methods said that their plans are
      not filtered, and both filtered them ([[../DEVLOG.md]]). The same rows in a plan that does not say its sampling
      are filtered, as before: also those of a plan of Sobol or of Morris read from a CSV file, which the
      documentation says now.
  12. **A table that says the sampling of a plan of Sobol or of Morris must have the rows of that plan.** pandas keeps
      the attrs of a table in the tables made from it (a selection of its rows, `nsmallest`...), which then say the
      sampling of a plan that they are not. The record tells how many rows the plan has for each building and weather
      file (`num_samples` × (2 × parameters + 2), or `num_samples` × (parameters + 1)), and accim counts them where it
      reads the record: a plan with other rows is taken as one that does not say its sampling, with a warning
      (`sampling_custom`, `set_mn_filter`, `run_parametric_simulation`: it is simulated as any plan of the user, the
      m-n filter is applied to it, and its results say no sampling), and the sensitivity analysis of results with
      other rows is refused. Only the number of rows is checked: a table with the rows of the plan in another order,
      or with other values in them, still says its sampling. The parameters are those of the problem of the session,
      without its building and its weather file (the problem of a session loaded from the results of several buildings
      has the building among its inputs). The rows that SALib can analyse on their own are refused too while they say
      the sampling of the plan (the first trajectories of a plan of Morris, in a study of its convergence): the error
      tells the way out, which is to delete the record from them (`del results.attrs['sampling']`), and they are then
      analysed with the arguments of the call.
  13. **The comparators of two runs do not compare the sampling by default** (`ignore_attr_keys` of
      `compare_simulation_instances`, `compare_with` and the others, which was `['idf_backup_path']`): the results of
      a plan and those of the same plan read from a CSV file, or saved before this change, are the same results, and
      the comparators reported them as equal before this change. `ignore_attr_keys=['idf_backup_path']` compares the
      sampling too.
  - Not taken: an attribute of the object with the sampling of its last plan (point 4); telling the sampling of a plan
    from its rows (those of a plan of Morris of an even number of trajectories are as many as those of a plan of
    Sobol); an argument of `run_sensitivity_analysis` to analyse the results against what they say (the user can take
    the record out of the attrs of the results, which are then analysed with the arguments of the call); a seed by
    default, with which every study without one would draw the same plan; `SALib.sample.sobol` without scrambling,
    whose first rows are the lower limits of the ranges; an argument `calc_second_order` in `sampling_sobol`, which
    has always drawn the rows of the second-order indices; and an error for the m-n filter set with a plan of Sobol or
    of Morris, which the documentation says is not filtered. For the rows (point 12): drawing the plan again from its
    seed to compare its rows (a plan without a seed cannot be drawn again, and the record has not the ranges of the
    parameters); an error instead of the warning for a plan with other rows, which is a plan that the user can want to
    simulate; taking as a plan the rows that are a whole number of its trajectories (the 8 best results of a plan of
    Morris of three parameters are two trajectories for SALib); and the whole record in the merged results of two
    sessions that say the same seed (their rows are those of the plan twice, or those of two plans of other ranges).
- **Consequences**: the analysis of the results of a plan of `sampling_sobol` or `sampling_morris` of accim 1.2.0
  needs no `method` or `num_levels`, and cannot be another one. Changes for a study that worked:
  `run_sensitivity_analysis_by_epw()` without a method after a plan of Sobol analysed it as one of Morris, without an
  error (the rows of a plan of Sobol are always a whole number of trajectories), and analyses it now as one of Sobol;
  `run_sensitivity_analysis()` without a method after a plan of Morris gave the indices of Sobol of its rows, or the
  error of SALib, and gives now those of Morris; the plan of `sampling_sobol` is not that of accim 1.1.0 for the same
  `num_samples`, and a study that needs the same plan in every run needs a seed. Measured with the linear outputs of a
  test and 128 samples, the indices of the plan of before were at most 0.0062 from the exact ones, and those of the
  plans of the seeds 0 to 299 of `SALib.sample.sobol`, at most 0.043 (0.006 on average). With the m-n filter set, the
  plans of Sobol and of Morris are simulated whole, with their rows outside the band: before, a sensitivity analysis
  with the filter set did not have the results of its plan. The analysis of some of the results of a plan of Sobol or
  of Morris (the best ones, those of a filter) is refused while they say its sampling: before, SALib gave indices of
  them when their number fitted, or its own error. That is so for the first trajectories of a plan of Morris too,
  which SALib analyses rightly: a study of the convergence of a plan has to delete the record from those rows, as the
  error says. In a resumed run with the m-n filter set and the plan read from a CSV file, the filter prints what it
  leaves of that plan, and the run goes on with the whole plan of the checkpoint, with the warning that says so. The
  results of two plans joined by hand say a sampling only if both said the same (`pandas.concat` keeps the attrs
  then), and are refused for their rows: `merge` joins them with a record that their analysis takes. `setup.py`
  required SALib without a version (it asks for `SALib>=1.4.8` since 2026-12-14: the verdicts of that day, above,
  point 11): the code needs one with `SALib.sample.sobol` (that of the server, 1.5.2, has it; its
  `SALib.sample.saltelli` says that it is deprecated since SALib 1.4.6, and which version added `SALib.sample.sobol`
  was not found then), and `sampling_sobol` says so in the error of its import.

## 2026-12-13 — The verdicts of the author on the provisional choices of pull request 12 and on the questions of TODO.md

- **Status**: accepted (the author, on 2026-12-13). Asked to help them take the decisions that waited for them
  ("necesito que me ayudes a tomar las decisiones"), Claude Code (the model Claude Fable 5.2, on the server of the
  author; the branch `claude/parametric-set-setpoints`, #12) gave them in one message the 18 entries of `TODO.md` and
  the choices of this file marked as provisional, as 22 numbered points with a recommendation for each one, and asked
  whether to apply all the recommendations as they were; the author answered "Sí, todas". The verdicts below are those
  recommendations, with the numbers of that message. Points 18 to 22 are what only the author can do, and stay open.
- **Context**: the work of pull request 12 (2026-12-09 to 2026-12-12), done autonomously at the request of the author,
  left 14 entries of this file with 115 numbered points marked "provisional, pending author", and the questions that
  those choices did not settle as entries of `TODO.md` whose definition of done was "the author decides". Five entries
  of November still had provisional parts. None of it stopped the work, and all of it waited for the author. What was
  checked on 2026-12-13 for the recommendations is in [[../DEVLOG.md]].
- **Decision** (the numbers of the message: 1 to 5, those that deserved the attention of the author; 6 to 16, those
  left as they are, whose entries leave `TODO.md`; 17, the choices accepted together; 18 to 22, what only the author
  can do):
  1. **The new names that the users see are accepted as they are**: the parameters types `'athb setpoints'` and `'pmv
     hook setpoints'`; the parameters `set_midpoint` and `set_band`, those of the hooks of the ATHB and of the PMV
     (`athb_...`, `pmv_hook_...`) and those of the seasons of the schedules of the People objects
     (`clothing_insulation_cooling_season`...); `SetComfort` and its seven metrics; the four arguments of `AddAccis`
     for comfort standard 24 (`tsv_limit`, `set_offset`, `ems_relaxation`, `ems_slope`); and the tab "3. Setpoints of
     a hook" of the graphical user interface. They follow the patterns that accim already has, and changing them after
     the release of 1.2.0 would break the scripts of the users.
  2. **The timesteps in which a zone passes a limit of the causal band count as out of the band**, as now: no
     tolerance in the output of the hook and of the fallback, and no setpoints inside the band. It is what happens in
     the simulation: in comfort mode 1 the setpoints of the SET are the limits of the band, and a zone that arrives at
     one passes it for some timesteps (20 and 50 of the 1440 occupied minutes of a day of July of the sample model
     with the hook, with the bands of ±0.5 and ±1.0: 1.4 % and 3.5 %). A tolerance would be another definition of the
     band. The documentation of the parametric module says it (step 3), and the bounds of the constraints leave room
     for those timesteps (90 % in its example).
  3. **The hooks of the ATHB and of the SET keep reading the relative humidity of their sensor in accim 1.2.0.** It is
     not a defect, and reading the humidity ratio of the zone instead would change the results of the simulations with
     those hooks. That alternative is feasible (checked that day: EnergyPlus 25.1 reports *Zone Mean Air Humidity
     Ratio* as an average of the zone timestep, as *Zone Mean Air Temperature*); its effect on the setpoints was not
     measured, and its entry of `TODO.md` stays, for after the release.
  4. **The slope of the fallback of the EMS stays one number for the whole simulation.** With the slope that fits the
     winter (0.78), the electricity for cooling of the week of January that was measured was still 28 % above that of
     the hook (311 MJ against 243 MJ; 423 MJ with 1.0): a slope for each season would add arguments to the functions,
     the kept arguments, the parameters and the graphical user interface without mending that. The fallback is an
     estimate, and the hook is the reference.
  5. **The sensitivity analysis is changed**, the only new work of the list: the object remembers the sampling of its
     plan and `run_sensitivity_analysis` refuses the other method; `sampling_morris` takes a seed; and
     `sampling_sobol` moves from `SALib.sample.saltelli`, which SALib announces that it will remove, to
     `SALib.sample.sobol`, which changes the plans of Sobol of the studies. Its entry of `TODO.md` is now a task.
  6. **besos is not made to read the outputs with a schedule of their own.** A study whose model keeps one that besos
     cannot read stops with the message that says what to change in the model, and reading them would need the name of
     the schedule in the keys of the results of besos, or one of two equal outputs left out.
  7. **The three choices of the reader of accim of the ESO files are confirmed**: the name of the schedule after the
     variable of the outputs that the file has more than once, the column `Schedule` only in the metadata of the files
     with such outputs, and the outputs of the frequency `Detailed` under `Other`.
  8. **The zones of comfort standard 24 stay without applicability limits.** It is what accim does with the other
     comfort standards that have no branch in `SetAppLimits` (checked that day: ESP CTE, 0, and INT ISO 7730, 22):
     their limits are those of the `else` of the chain, 50, as those of comfort standard 24.
  9. **`AddAccis` does not request the outputs that check 4 needs** in the output IDFs of comfort standard 24, as
     `apply_sun2026_setpoints` does not: they are outputs for one use, which `add_people_input_outputs` requests when
     they are wanted (check 4 needs them at timestep frequency), and without them check 4 says which ones are missing.
  10. **The simulations of `run_parametric_simulation` do not take the readers `SetComfort` and
      `WorstPeriodDeviation`**: a parametric study has the outputs of each zone, with the reducers, and calculates the
      percentages and the values of the building after the run.
  11. **The tab of the parametric study of the graphical user interface has not the results of the comfort of the
      SET**: its results are the sums of some meters, as with the other models, and the comfort of each simulation is
      read with Python.
  12. **`'apmv setpoints'` and `'epmv setpoints'` keep the parameters of the schedules of the People objects of the
      whole year only**, until a study needs those of a season.
  13. **Nothing is changed for the models with several People objects in a zone**: the errors say why, and none of the
      32 sample models of the package has more than one People object in a zone (counted that day).
  14. **The times of the simulations with the hooks are left as they are**: the bisections of the hooks of the ATHB
      and of the PMV (a year of the sample model takes 2 min 15 s and some 3 min 10 s with them, and about 2 min with
      the hook of comfort standard 24), the import of pythermalcomfort and the two reads of the model in each process,
      and the bisections of the design days of the sizing. The function that numba compiles for the PMV can be called
      as that of the SET is, when a large study with those hooks needs it.
  15. **The limiter of the drift gets no mode for each time of the day**: case (v) of the validation study has been
      aside since 2026-11-19.
  16. **`morph_epws(engine='java')` is not checked with the versions 3 and 4 of the Future Weather Generator**: their
      jars are not at hand, and `engine='pyfwg'`, which the error and the documentation name for them, runs them.
  17. **The other choices of the implementation are accepted together**: those of the 14 entries of this file of
      2026-12-09 to 2026-12-12 that were marked as provisional, and the provisional parts of five entries of November
      (the copies of the models that the runners simulate, 2026-11-18; E4 with the jar of the Future Weather
      Generator, 2026-11-17; the fans and the limiter of the validation study of F3, 2026-11-13, as the position of
      the author, still to be agreed with the authors of the models; the implementation of checks 1 and 2, 2026-11-13;
      and the choices of the implementation of the decisions of 2026-11-12). They are details of the implementation,
      tested, and the whole suite passes with them. One was named to the author as a risk: for the SET, accim calls a
      function of pythermalcomfort that is not part of its interface (`_gagge_two_nodes_optimized`); each process
      compares it with `set_tmp` before using it and goes back to `set_tmp`, with a warning, if they differ, and a
      year of the sample model with the hook of comfort standard 24 takes about 2 min instead of 7 min 30 s.
  18. *For the author*: reading the page of the notebook of the setpoints of the SET (number 11), to say what to
      change in it.
  19. *For the author*: **the time that eppy 0.6 takes to write the objects with many fields is to be reported to
      eppy.** The draft of the issue is [[BORRADOR_issue_eppy_EpBunch_repr_2026-12-13.md]], for the author to send: a
      message to another project is theirs. Superseded on 2026-12-22: the author decided not to report it
      ([[#2026-12-22 — The time that eppy 0.6 takes to write the objects with many fields is not reported to eppy|the decision of that day]]).
  20. *For the author*: the review of the design of the setpoints of the ATHB in mixed mode (the entry A4 of
      `TODO.md`), which the author decided on 2026-11-24 and has its test with EnergyPlus.
  21. *For the author*: the rows of comfort standard 23 in the spreadsheet of the full table of the setpoints.
  22. *For the author*: what `TODO.md` should say now of the simulations of the validation study of block F and of the
      message to Ruiji Sun.
- **Consequences**: the entries of this file of 2026-12-09 to 2026-12-12 and those five of November say in their
  status that the author accepted them on 2026-12-13. `TODO.md` loses ten entries, whose questions are answered here
  (the limiter of the drift of each time of the day; `morph_epws` with the versions 3 and 4 of the Future Weather
  Generator; the parameters of the schedules of the People objects by season with `'apmv setpoints'` and `'epmv
  setpoints'`; the zones with several People objects; the slope of the fallback of the EMS; comfort standard 24 in
  `AddAccis`; the time of the simulations with the hooks; the objectives of the comfort of the SET; the results of the
  comfort of the SET in the parametric study of the graphical user interface; and the outputs with a schedule of their
  own in the results of a study). Three are rewritten: that of the sensitivity analysis, as a task; that of the
  notebook, with what is left; and that of the report to eppy, with its draft. That of the relative humidity of the
  hooks has its status. The author can change any of the verdicts: each entry of this file says where its choice is
  made in the code. What would open again those left as they are: a study that needs them (12, 13 and 14), the jars
  (16), case (v) back in the validation study (15), or a user who needs the outputs with a schedule in the results of
  a study (6).

## 2026-12-12 — The outputs with a schedule of their own in the reader of accim of the ESO files

- **Status**: point 1, decided by the author on 2026-12-12 (asked whether to fix the reader of accim too, so that it
  recognises the columns of those outputs and lists them with their variable and their frequency, with the way of
  telling apart two outputs that differ in the schedule only as a provisional choice noted for the author, the author
  answered "Sí, arréglalo"). Points 2 to 6, choices of the implementation, were accepted by the author on 2026-12-13
  (the verdicts of that day, above); provisional until then (Claude Code, on the server of the author; the branch
  `claude/parametric-set-setpoints`, #12).
- **Context**: the entry of `TODO.md` of the outputs with a schedule of their own had the reader of accim of the ESO
  files (`read_eso_using_readvarseso`, with `read_csv_outputs`) as one of its options: it listed those outputs under
  the frequency `Other`, with the end of the name of the schedule as their variable ([[../DEVLOG.md]]).
  `verify_accim_simulation` and the hourly methods of the parametric module (`file_source='eso'`) read the ESO files
  with it. Measured: EnergyPlus reports an output with a schedule and the same output without it as different outputs,
  and a model generated by DesignBuilder to which accim adds its outputs has them (the hourly operative temperature of
  the zones, with `On` and without a schedule).
- **Decision**:
  1. **An output with a schedule is read as the same output without it** (the author's): it is in the table of its
     frequency, with its key, its variable and its units.
  2. **Of the outputs that the file has more than once, the one without a schedule keeps its name, and each of those
     with a schedule has the name of its schedule after the variable** (`Zone Operative Temperature (ON)`). The
     columns of a table must be different: `verify_accim_simulation` and the hourly methods take each output by its
     key and its variable. The output without a schedule is the one that accim adds and reads, so it keeps its name
     whatever the order of the outputs in the file (in the model generated by DesignBuilder, those of the model come
     first). An output with a schedule that the file has once has its name, as the same output without the schedule.
     When the file has an output with two schedules and not without one, both have the name of their schedule: neither
     of them is the output without a schedule.
  3. **The name of the schedule is in the metadata**, in a fourth column, `Schedule`, only in the metadata of a file
     that has outputs with a schedule: the results of the files without them are as before, also in their shape.
  4. **The rows of an output while its schedule is off have no value** (NaN), as ReadVarsESO leaves them: the table of
     a frequency has the rows in which any of its outputs has a value.
  5. **The outputs of the frequency `Detailed` stay under `Other`**, with `(Each Call)` after their variable, as those
     without a schedule were: with a schedule, they are read as the same output without it too.
  6. **`identify_variable_key_pattern` still simulates without the schedules of the outputs**: besos would warn about
     the ESO file of that simulation, which is read for the names of the outputs only.
  - Not taken: a fourth level in the columns of the tables, or a table for each schedule (`Hourly:ON`, as the
    frequency `Hourly,ON` of besos), which would change the shape of the results that `verify_accim_simulation`, the
    hourly methods and the scripts of the users read; the name of the schedule after the variable of every output with
    a schedule, with which an output that a model generated by DesignBuilder reports with `On` would not be found by
    its name; the name without the schedule for the first of those outputs in the file, which in the model generated
    by DesignBuilder with the ACCIS would be the output of the model and not that of accim; and the column `Schedule`
    in the metadata of every file.
- **Consequences**: the reader has no output with a schedule under `Other` (but those of the frequency `Detailed`):
  the tables of the frequencies of a file with such outputs have more columns than before, and a file whose outputs of
  a frequency have all a schedule has now the table of that frequency. The column of an output whose schedule is not
  always on has rows without a value. The outputs that accim reads by their names (those that accim adds, without a
  schedule) are the same as before, also when the model reports them with a schedule too: measured with the model
  generated by DesignBuilder, `verify_accim_simulation` gives the same result. The hourly methods of the parametric
  module with `file_source='eso'` have the hourly outputs with a schedule, with the name of the schedule in those that
  the file has more than once (`Zone Operative Temperature (ON) [C] | BLOCK1:ZONE1`). A script that read those outputs
  under `Other`, with the names of before, has to read them in the table of their frequency. besos reads the ESO files
  as before: whether it should read those outputs, so that a study can keep them, is for the author to decide
  ([[../TODO.md]]).

## 2026-12-12 — The outputs with a schedule of their own: the test simulations and the errors

- **Status**: points 1 and 2, decided by the author on 2026-12-12 (asked whether to fix the finding with the test
  simulation without the schedule of the outputs in its copy of the model and an error that says the cause, the author
  answered "Sí, arréglalo"). Points 3 to 7, choices of the implementation, were accepted by the author on 2026-12-13
  (the verdicts of that day, above); provisional until then (Claude Code, on the server of the author; the branch
  `claude/parametric-set-setpoints`, #12).
- **Context**: the parametric study of the tab of the GUI stopped in the test simulation that finds the outputs of the
  model (`AttributeError: 'NoneType' object has no attribute 'keys'`) with a model generated by DesignBuilder, eight
  of whose `Output:Variable` objects have the schedule `On` in their field Schedule Name (found on 2026-12-12;
  [[../DEVLOG.md]]). EnergyPlus writes the name of the schedule at the end of the line of the output in the ESO file,
  and besos does not read the lines of the daily, monthly and run period outputs with it, nor those of a schedule
  whose name has spaces; it reads the other hourly and timestep ones with the name in their frequency (`Hourly,ON`).
  The patch of accim for the ESO files that besos cannot read warns and returns None, which the test simulation took
  as the results. The entry of `TODO.md` had four options: the test simulation without the schedule of the outputs in
  its copy of the model; `prefer='rdd_mdd'` in the task of the GUI; a patch of the regular expression of besos; or, at
  the least, an error that says the cause.
- **Decision**:
  1. **The test simulation runs without the schedules of the outputs** (the author's). Only the key, the variable and
     the frequency of each output are read from it, which do not depend on its schedule. The model keeps its
     schedules: only the copy that besos writes for the test simulation has none.
  2. **An error that says the cause when besos returns no results** (the author's): the file, the error of besos with
     the line that it could not read and, when that line ends with the name of a schedule, what to change in the
     model.
  3. **The schedules are blanked in the model in memory, within a context, and put back after it**
     (`_outputs_without_schedule`), instead of in another copy of the model. besos writes its copy of the model within
     the context. With `reduce_sim_time=False`, and when `print_available_outputs_mod` is called on its own, the model
     that besos simulates is that of the user. A copy of it read again with eppy would leave it untouched, at the cost
     of writing and reading the model once more; the context changes it for the time of the test simulation only, and
     puts the schedules back, after an error too. The `Schedule` objects stay in the copy: other objects may use them.
  4. **The errors of a study say the cause too.** Measured for this fix, a study whose model keeps a daily output with
     a schedule stopped in its first simulation with `TypeError: 'NoneType' object is not subscriptable`, in the
     reader of besos (the entry of `TODO.md` had it as not measured). The patch of `read_eso` now keeps the path and
     the text of the error of the last ESO file that besos could not read, and a patch of `EvaluatorEP.eval_single`
     raises a `RuntimeError` with them, from the error of the reader, when an evaluation fails after besos could not
     read the ESO file of its simulation. The patch of `read_eso` still warns and returns None: the evaluations that
     read no results go on as before, and so does any code that checks for None.
  5. **The test simulation of the RDD and MDD files runs within the context too.** It does not read the ESO file, so
     it did not stop; but besos warned about that file, and its warning now has an advice to change the model, which
     the user does not need there.
  6. **The files of a test simulation whose ESO file besos cannot read stay in its folder**, as when EnergyPlus fails:
     they are what the user needs to look at.
  7. **The simulation of `identify_variable_key_pattern` runs within the context too.** Found while checking the fix:
     it did not find the variable that the model reports with a schedule (`Error: Variable '...' was not found in the
     simulation output.`), because ReadVarsESO writes the name of the schedule in the column of such an output
     (`BLOCK1:ZONE2:Zone Mean Air Temperature [C](Hourly:ON)`) and the reader of accim splits the name at its last
     colon. It is the same kind of simulation, of which only the names of the outputs are read, on a copy of the model
     that the function reads from its file.
  - Not taken: `prefer='rdd_mdd'` in the task of the GUI (the RDD and MDD files list all that the model can report,
    not what it reports, and the scripts that run the test simulation would stop as before); a patch of the regular
    expression of besos, with which besos would read those lines (it is in a new entry of `TODO.md`: two outputs that
    differ in the schedule only would have the same key in the results of besos, which refuses them); the models of a
    study without the schedules of their outputs, which would change what the model of the user reports; and a change
    of the reader of accim of the ESO files (`read_eso_using_readvarseso`), which lists the outputs with a schedule
    under the frequency `Other` with the end of the name of the schedule as the variable: what it should return for
    them is the same question as for besos.
- **Consequences**: the studies of the tab of the GUI and the test simulations of the scripts run with the models
  whose outputs have a schedule of their own as they are (measured with the model generated by DesignBuilder of the
  finding), and their tables of the outputs have the frequencies of the outputs (those of the hourly outputs with a
  schedule were `Hourly,ON`). A study whose model keeps an output with a schedule that besos cannot read still stops,
  now with the line, the schedule and what to change; the same message is in the warning of besos. The evaluations of
  besos (`EvaluatorEP.eval_single`) are wrapped while the parametric module of accim is imported: an error of an
  evaluation after an ESO file that besos could not read is a `RuntimeError` (it was that of the reader, which is its
  cause). `identify_variable_key_pattern` finds the variables that the model reports with a schedule. Whether accim
  should read the outputs with a schedule in the results of the simulations (with besos, and with its own reader of
  the ESO files) is for the author to decide ([[../TODO.md]]).

## 2026-12-12 — The notebook of the setpoints of the SET: the choices of the implementation

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author, who asked on 2026-12-09 for "a notebook with a parametric simulation and an
  optimisation of the setpoints of the SET", with those of the parametric module and its page of the documentation,
  one of the extensions of `TODO.md`, and asked on 2026-12-12 to go on with the list autonomously; these are the
  choices that the author has not made; the branch `claude/parametric-set-setpoints`, #12).
- **Context**: the examples of the parametric module are eleven topic tutorials (`00` to `10`) and five complete
  workflows (`wf1` to `wf5`), with a common style (the `README.md` of their folder), whose pages of the documentation
  are copies run beforehand (`docs/prepare_parametric_notebooks.py`). The setpoints of the SET have two parameters
  types (`'set setpoints'` and `'sun2026 setpoints'`), two routes (a hook of the Python API of EnergyPlus with
  pythermalcomfort, and a fallback of the EMS that EnergyPlus runs alone) and, since 2026-12-12, objectives and
  constraints of their comfort (the reader `SetComfort` and three reducers). The entry of `TODO.md` asked for one
  notebook, with a parametric simulation and an optimisation.
- **Decision**:
  1. **A topic tutorial, number 11, not a sixth workflow.** One topic in a notebook that runs on its own in about 2
     min, as the tutorials. The workflows are complete studies, with tens of simulations and the decision support,
     which notebooks 08 and 10 show and this one points to.
  2. **Two parts, one for each parameters type and each route.** Part 1 is a parametric simulation of `'set
     setpoints'` with the hook, the reference, which a study of a few rows can afford; Part 2 is an optimisation of
     `'sun2026 setpoints'` with the fallback of the EMS, the route that the documentation names for the optimisations.
     So one notebook shows both parameters types, both routes, a reducer and the reader. Each part has a model of its
     own, which a function of the notebook loads and prepares.
  3. **Full air-conditioning (`vrf_ac`)**, as the examples of the setpoints of the SET of the documentation; the
     function closes the always-open ventilation objects of the sample model. The mixed mode, the default of the
     parametric module, is left out.
  4. **The occupants.** The People object of the sample model has 1 as the clothing insulation, the air velocity and
     the work efficiency. The function gives it 0.1 m/s, no work efficiency, and a clothing insulation of 1.0 clo from
     October to March and 0.5 clo from April to September (a `Schedule:Compact` object written with eppy). The hook of
     Part 1 takes numbers (1.1 met, 0.5 clo and 0.1 m/s), so it takes its setpoints from a table, its fastest method,
     and `set_clo` is a parameter of the study; the fallback of Part 2 reads the People object.
  5. **The parameters.** Part 1: `set_midpoint` (23 and 25 °C) and `set_band` (4 and 6 K), the setpoints of the SET by
     their midpoint and the width of their band, which cannot cross each other, and `set_clo` (0.5 and 1.0): the full
     set, eight simulations. Part 2: `set_offset` (1 to 5 K, the half-width of the band in comfort mode 2) and
     `air_velocity_cooling_season` (0.1 to 0.8 m/s), a parameter of the schedules of the People objects.
  6. **The results.** Part 1: the heating and the cooling meters, and the hours with a setpoint at a limit
     (`SETsaturated_<zone>` with the reducer `hours_at_setpoint_limit`), the output that says whether the setpoints of
     the SET could be given. Part 2: the electricity of the HVAC system and the mean absolute causal TSV of the
     occupied hours as the objectives, and the percentage of the occupied hours within the causal band (at least 90 %)
     and the hours with a setpoint at a limit (none) as the constraints. The mean absolute TSV, not the hours out of
     the band, is the objective of the comfort: in comfort mode 2 with offsets below 4.5 K, the setpoints are within
     the band, the hours out of it are nearly none, and they do not tell the evaluations apart.
  7. **The budget and the seed.** NSGA-II with 12 evaluations (three generations of four), which show the steps in
     less than a minute; a real study needs many more, and the notebook says so. `random.seed(SEED)` before the run,
     as the workflows WF4 and WF5, so the page and the text that reads its results are those of every run.
  8. **`RUN_PERIOD`, a variable of the notebook** (the whole year by default) that every simulation takes: for a quick
     trial with a few days, and for the test that runs the notebook with two.
  9. **A test runs the code of the notebook** (two days of July and two processes, in a process of its own: about 2
     min of the suite). No other notebook of the examples has one; a notebook that the suite does not run can stop
     working without a failure of the suite, as the optimisation of this one would have.
  10. **The fix of the IDD of eppy in the processes of an optimisation is in the same commit.** The optimisation of
      the notebook runs in several processes with a parameter of the People objects, which stopped in every
      evaluation; the notebook, its page and its test need the fix.
  11. **What was considered and not done**: the hook in the optimisation (the same steps, in a longer time); a part
      with figures (those of notebooks 08 to 10 are for other results); a second weather file or model (tutorial 06
      shows them); a notebook for each parameters type; a notebook of the setpoints of the ATHB and of the PMV of the
      hook, which have none; and a workflow with a budget of a real study.
- **Consequences**: a user of the parametric module has a notebook to start a study of the setpoints of the SET from,
  with both parameters types and both routes, and the documentation shows its results. It needs pythermalcomfort and
  EnergyPlus 24.2 or later, unlike the other tutorials. The suite runs its code (one test of about 2 min more, with
  EnergyPlus 25.2). The figures of the text that reads the results are those of its page: if the notebook is run again
  after a change that moves its results, that text must be read again. Since the fix, the optimisations with several
  processes take the parameters of the schedules of the People objects, with every parameters type that has them.

## 2026-12-12 — The setpoints of the hooks in the parametric tab of the GUI: the choices of the implementation

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author, who asked on 2026-12-09 for the parameters types of the setpoints of the SET in
  the parametric tab of the GUI, one of the extensions of `TODO.md`, whose entry said that the tab could take those of
  the ATHB and of the PMV of the hook with them and that the fields of `setpoints_arguments` could follow those of the
  tab "3. Setpoints of a hook", and asked on 2026-12-12 to go on with the list autonomously; these are the choices
  that the author has not made; the branch `claude/parametric-set-setpoints`, #12).
- **Context**: the tab "8. Parametric study" of the GUI ran a basic `ParametricSimulation` of the predefined and the
  custom models: a list of the parameters of the type, their options or ranges, the full set or a Latin hypercube
  sample, and the sums of some meters as the results. The parametric module has four parameters types of the setpoints
  that a hook gives to the ACCIS (`'set setpoints'`, `'sun2026 setpoints'`, `'athb setpoints'`, `'pmv hook
  setpoints'`), whose simulation prepares each model with a function of `accim.sim.comfort_hooks` and the arguments of
  `setpoints_arguments`, checks the parameters in a copy of each model when they are set
  (`set_setpoints.check_parameters`) and the plan before its simulations (`check_plan`). The forms of the GUI
  (`accim/gui/forms.py`) work without tkinter and without the parametric module, which needs besos.
- **Decision**:
  1. **The four parameters types, not those of the SET alone.** The entry of `TODO.md` said that the tab could take
     those of the ATHB and of the PMV of the hook with them: the four are prepared and checked by the same code of the
     parametric module, and the tab 3 has the fields of the four functions.
  2. **The arguments of `setpoints_arguments` are the fields of the tab 3, in a frame of the tab 8**: the same fields,
     labels, choices and boxes (`HOOK_SETPOINT_FIELDS`, `HOOK_SETPOINT_CHOICES`, `HOOK_SETPOINT_OPTIONS`), those of
     the function of the type enabled (`HOOK_SETPOINT_PARAMETERS`), with the same rules (an empty field is the default
     of the function, `people`, `adaptive`, the two numbers of the range, the relaxation and the slope only with the
     box of the fallback). One function builds the arguments for both forms (`_hook_function_arguments`, the loop that
     `hook_setpoints_arguments` had). The frequencies of the outputs of the hook and the box of the outputs of the
     occupants of the tab 3 are not in the tab 8: the outputs of a study are its meters, and the simulation gives the
     hook its frequency.
  3. **The parameters of each type are written in `accim/gui/forms.py`**, as those of the predefined and the custom
     models, and a test compares them with `accim.parametric_and_optimisation.params_dicts` (their names and their
     order): the forms do not import the parametric module.
  4. **`parametric_arguments` returns `setpoints_arguments` with those types only**, so the arguments and the steps of
     the predefined and the custom models are what they were, to the last key (no test of before was changed).
  5. **What the form checks, and what it leaves to the parametric module.** The form checks what needs no model and
     what its user could not mend otherwise: that `tsv_limit` has its three values (read from
     `accim.sim.comfort_hooks`) as options, never a range; and that, in a Latin hypercube sample, the ranges of the
     heating and the cooling setpoint of a pair do not overlap. The parametric module warns about those ranges and
     stops before simulating a plan with a row whose setpoints cross each other, with a message that says to remove
     the rows from the plan, which the GUI cannot do: the form refuses them (also when they only touch, as the module
     warns then) and names `set_midpoint` and `set_band` for the setpoints of the SET. Everything else is the check of
     the module, not written again in the form: the task calls `set_setpoints.check_parameters` with the models of the
     simulation as soon as they have their setpoints, so its `ValueError` is shown before the test simulation that
     finds the outputs, and not after it (`set_parameters` runs the same check later, as in Python).
  6. **The Latin hypercube sample for the four types**, as for the custom models: their parameters take ranges in the
     parametric module, but for `tsv_limit`.
  7. **The results are the sums of the meters, as with the other types.** The reducers and the reader of the comfort
     of the SET of 2026-12-12 are not in the tab: which outputs of which zones, and the percentages of the occupied
     hours, are a design of their own, left for the author in `TODO.md`.
  8. **The three script types of the tab** (`vrf_mm`, `vrf_ac`, `ex_ac`), which the parametric module takes with these
     parameters types as with the models of accim. Measured with the three: the sample model with `vrf_ac` and
     `vrf_mm`, and a model with an HVAC system of its own (that of the PTAC units of the tests of the golden master)
     with `ex_ac` (`DEVLOG.md`, 2026-12-12). The form does not limit them by parameters type.
  9. **The fields of the functions of the other types keep their values, disabled**, as in the tab 3, and are left out
     of the arguments: changing the parameters type and back loses nothing. A value typed for another function in a
     field that both share (the cooling setpoint of the SET, in °C, and that of the ATHB) stays there, as in the tab
     3, and the function refuses it if it is not one of its setpoints.
  10. **What was considered and not done**: a tab of its own for the studies of the hooks (the same form twice); the
      IDFs that the tab 3 writes as the models of the study (the simulation of the tab adds the ACCIS and the
      setpoints to an input IDF itself, as it adds the ACCIS with the other types; the parametric module takes the
      models that already have the setpoints with `bypass_add_accis`, which the tab has not); all the checks of the
      parameters in the form (the rules of the module written twice); and no check in the form at all (the Latin
      hypercube sample of two ranges that overlap would stop after the test simulation with a message for Python).
- **Consequences**: a user of the GUI can run a study of the setpoints of the SET, of comfort standard 24, of the ATHB
  or of the PMV of the hook without writing Python, with the full set or a Latin hypercube sample, and gets the energy
  of each simulation; the comfort of each one (the hours within the causal band, the mean causal TSV) still needs
  Python. Each simulation with a hook runs with the Python API of EnergyPlus in its own process, so these studies take
  longer than those of the models of accim (the tab says so), unless the fallback of the EMS is used. The sessions
  saved before open as they did, and those saved now have the fields of the hook too. The parameters of the form must
  follow those of `params_dicts` when these change: the test of their names fails otherwise.

## 2026-12-12 — The objectives and the constraints of the comfort of the SET: the choices of the implementation

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author, who asked on 2026-12-09 for objectives and constraints of the comfort of the SET
  for the optimisations, one of the extensions of `TODO.md`, whose entry named the three outputs and
  `WorstPeriodDeviation` as the pattern, and asked on 2026-12-12 to go on with the list autonomously; these are the
  choices that the author has not made; the branch `claude/parametric-set-setpoints`, #12).
- **Context**: the models of the setpoints of the SET report three outputs of each zone, which the hook or the
  fallback of the EMS sets in each timestep: the occupied hours with the SET within the causal band of comfort
  standard 24 (`HoursInCausalBand_<zone>`, summed), its causal TSV (`TSV_causal_<zone>`, averaged, set with or without
  occupants) and the hours with a setpoint at a limit of the temperature range of the hook (`SETsaturated_<zone>`,
  summed). The objectives of a study of the parametric module are readers of besos of one output with a reducer;
  `WorstPeriodDeviation`, a reader of several outputs that the evaluators set up with their models, could be a
  constraint or an `add_output` only, and the simulations of `run_parametric_simulation` cannot read it.
- **Decision**:
  1. **Two levels: three reducers of one output of a zone, and a reader of besos of several outputs.** The reducers
     (`hours_in_causal_band`, `mean_causal_tsv`, `hours_at_setpoint_limit`) are for the readers of the data frames, in
     both kinds of simulations, as those of the long-term discomfort: they check that the output is theirs. The reader
     (`SetComfort`) is for what one output of a zone cannot give: the building, the percentages of the occupied hours
     of each evaluation, the means of the occupied hours, and the run period alone.
  2. **The seven metrics of `SetComfort` and their names**: `'hours in causal band'`, `'hours outside causal band'`
     (the default: an objective to minimise, as the energy), `'percentage in causal band'`, `'percentage outside
     causal band'`, `'mean causal TSV'`, `'mean absolute causal TSV'` and `'hours at setpoint limit'`. One class with
     a `metric`, and not seven classes or functions, since they share the zones, the rows and the checks. The default
     name of each one in the results is the metric and the zone (`'Hours outside causal band_Building'`), after the
     names of the outputs of the ACCIS (`<output>_<zone>`).
  3. **The means of the causal TSV of `SetComfort` are those of the occupied hours** (each row weighted by its
     occupied hours), as the `Mean TSV_causal` of `Table(indoor_adaptation_indicators=True)`: the comfort is that of
     the occupants, and the output has a value without them too (in a week of July of the sample model, 0.40 with the
     occupants and 0.36 in all its hours). The reducer `mean_causal_tsv`, which has that output alone, gives the mean
     of all the rows, and its docstring says so. The mean of the absolute value is there because a mean TSV of 0 can
     hide cold and warm hours that cancel out.
  4. **`SetComfort` takes the rows of the run period, without those of the sizing periods**, as `WorstPeriodDeviation`
     (the hook and the fallback set the outputs in the design days too: 36 occupied hours of each zone in those of the
     sample model); the reducers take all the rows, as the other reducers, and the documentation says so.
  5. **Without occupied hours in the run period, the percentages and the means raise a `ValueError`**, and are not 0
     or NaN: an evaluation whose objective is not defined must not pass as a valid one (the postprocessing gives NaN
     there, which an algorithm of platypus cannot compare). The hours within the band and out of it are 0 then,
     without an error, and the hours at a setpoint limit do not depend on the occupants.
  6. **`SetComfort` reads the outputs of the setpoints of the SET only.** The hours with a setpoint at a limit of the
     hooks of the ATHB and of the PMV (`ATHB_saturated_<zone>`, `HookPMVsaturated_<zone>`) have the reducer
     `hours_at_setpoint_limit`, which takes the three outputs; those hooks have no band of their own, and nothing was
     asked for them.
  7. **The outputs are read hourly by default, or at each timestep** (`frequency`): the models ask for hourly outputs
     by default, and both give the same hours (to 15 significant figures in the week measured). With hourly rows, the
     mean causal TSV weights the hourly mean of each hour by its occupied hours, which is exact when the occupants
     arrive and leave on the hour.
  8. **`RunPeriodReader`, a class for the readers that keep the state of a model** (`WorstPeriodDeviation` and
     `SetComfort`), so that the parametric module treats both alike by their class (a copy for each evaluator, the
     setup of the `add_outputs`, the error of `run_parametric_simulation`) and each one says what those simulations
     can do instead (`PARAMETRIC_ALTERNATIVE`).
  9. **The readers given as objects are an argument of `set_output_readers` (`readers`), not of `set_problem`**: the
     objectives of a problem are the outputs that `set_output_readers` keeps, and `minimize_outputs` follows their
     order (the meters and the variables of the data frames, and then `readers`). `WorstPeriodDeviation` can so be an
     objective too.
  10. **The simulations of `run_parametric_simulation` still cannot read these readers** (a `ValueError` before
      simulating, with the alternative): their workers make each reader again from its output and its reducer. Sending
      the readers themselves to the workers, which would set them up with their models, was not done: it changes how
      those simulations build their problems, and the reducers give the outputs of the zones to them.
  11. **The band is that of each evaluation** (`tsv_limit`, the half-width of the band of the output): the hours of
      the band of a study whose parameter is `tsv_limit` measure each evaluation against its own band, and the
      documentation says so instead of the reader calculating another band from the causal TSV (with hourly values,
      the hours of a band could not be counted as the hook counts them, timestep by timestep).
  12. **What was considered and not done**: the reducers alone (no building, no percentages, and the design days in
      the hours); a reader for each metric (seven classes for the same rows); the mean causal TSV of all the hours in
      `SetComfort` (it mixes the nights, whose TSV the control does not hold); 0 without occupied hours (an objective
      that looks valid); and a tolerance of the band in the reader (another definition of the hours than that of the
      output).
- **Consequences**: an optimisation of the setpoints of the SET can minimise the hours out of the causal band (or the
  mean absolute causal TSV) with the energy, and take as constraints a minimum percentage of the occupied hours within
  the band and no hours at a setpoint limit, without a first simulation for the occupied hours. A parametric study
  reads the outputs of each zone with the reducers and calculates the percentages and the values of the building after
  the run. In comfort mode 1 the setpoints are the limits of the band, so a zone that arrives at a setpoint can pass
  the limit for some timesteps, which the output counts as out of the band (1.4 % and 3.5 % of the occupied hours of a
  day of July of the sample model with the hook, with the bands of ±0.5 and ±1.0): a bound of 100 % of the occupied
  hours within the band can leave no evaluation that meets it. Whether those timesteps should count is a matter of the
  output, which is left as it is (`TODO.md`).

## 2026-12-10 — A faster hook of comfort standard 24: the choices of the implementation

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author, who asked on 2026-12-09 for a faster hook of comfort standard 24, one of the
  extensions of `TODO.md`, whose entry said to measure first where its time went and named the table of
  `SetSetpointHook(method='table')` as a pattern; these are the choices that the author has not made; the branch
  `claude/parametric-set-setpoints`, #12).
- **Context**: the hook of comfort standard 24 (as `SetSetpointHook(method='bisection')`) inverts the SET of
  pythermalcomfort by bisection for each zone in each timestep: with the mean radiant temperature of the zone and a
  tolerance of 0.05 K, 13 calls of `set_tmp` with two temperatures. Measured (`DEVLOG.md`, 2026-12-10), nine tenths of
  the time of each call were not the two-node model, which numba compiles, but what `set_tmp` does around it in each
  call: it validates its inputs twice (in `set_tmp` and in `two_nodes_gagge`) and makes a `numpy.vectorize` of the
  function of the model. And three quarters of the calls of the hook in a simulation of three days are those of the
  design days of the sizing and of their warm-up days.
- **Decision**:
  1. **accim calls the function of the two-node model of pythermalcomfort itself** (`_gagge_two_nodes_optimized` of
     `pythermalcomfort.models.two_nodes_gagge`, the one that `set_tmp` calls for each set of inputs through
     `two_nodes_gagge` and `numpy.vectorize`), with the arguments that `set_tmp` gives it and with the vapour pressure
     of the air calculated as `two_nodes_gagge` does (with numpy, from the arrays of the call): the SET is the same
     number, bit by bit, so the setpoints and the results of the simulations are the same, digit by digit. The
     alternatives: a table as that of `SetSetpointHook(method='table')` does not fit comfort standard 24, whose
     setpoints depend on five inputs of each zone in each timestep (its relative humidity and mean radiant
     temperature, and the metabolic rate, the clothing insulation and the air speed of its People objects), and its
     setpoints would be interpolated ones, not those of the bisection; an implementation of the two-node model in
     accim would be a second copy of the model to keep equal to that of pythermalcomfort, against the rule of the
     project of not writing what its libraries have; and fewer SET for each bisection (a wider tolerance, or the
     setpoints of the timestep before as its start) would change the setpoints.
  2. **That function is not part of the interface of pythermalcomfort, so each process checks it before using it**:
     the first SET of a process compares it with `set_tmp` in five sets of inputs (`_SET_CHECKS`: arrays of two
     temperatures and numbers, standing and sitting, from a cold environment to a hot and humid one), bit by bit, and
     accim uses it only if they are equal. With a pythermalcomfort in which the function is not where 4.8.1 has it,
     takes other arguments or gives another SET, every SET is that of `set_tmp`, as before, with a warning that says
     why: the results are right, and the simulations slower. The comparison takes a few milliseconds in each process.
  3. **An environment variable, `ACCIM_SET_TMP`, asks for `set_tmp` itself, and not an argument**: the results do not
     depend on it, so it is not an input of a model or of a hook (the models keep the arguments of their hooks, and it
     would be one more in every model, in the functions that prepare them and in the parameters of the parametric
     module). It is a switch to compare both or to rule the new function out when something looks wrong, and the
     processes of the simulations (those of `run_kept_hook_simulation` and of besos) inherit it.
  4. **`set_tmp` still answers what the hooks do not ask**: the function of the two-node model gets the numbers and
     the arrays of numbers with the postures `'sitting'` and `'standing'`. Any other input (a list, None, a string, a
     posture that `set_tmp` refuses, its third posture, postures in an array, and the numbers that `set_tmp` refuses:
     those of numpy of 16 bits, and the whole numbers of Python that do not fit in 64 bits) goes to `set_tmp`, with
     its checks and its errors: `standard_effective_temperature` is a public function, and without them the function
     of the model takes a posture that it does not know as standing, without an error.
  5. **The new function is inside `standard_effective_temperature`**, through which accim calculates every SET (the
     bisection of the hooks, the table, the SET of the zones that the hooks report, check 4 of
     `verify_accim_simulation` and the tests of the fallback of the EMS, some of which replace it there).
     `pythermalcomfort.models.set_tmp` is still imported in every call, so that without pythermalcomfort every SET
     raises the error that says how to install it, as before (a test of the fallback of the EMS depends on it).
  6. **The bisection of the four hooks does its own arithmetic with the numbers of Python** (`_bisect`; before, with
     arrays of numpy of two values): the same temperatures (a test compares 3000 cases with the code of before, also
     with indices that are not numbers), in 0.1 ms less for each bisection, which was a quarter of the time of that of
     the SET once its function took less. The index still gets arrays of numpy of two temperatures, so the hooks of
     the ATHB and of the PMV run as before.
  7. **The design days of the sizing are not skipped**, though three quarters of the calls of the hook in a simulation
     of three days are theirs: the setpoints of those days are part of the sizing of the systems, and so of the
     results.
  8. **What was measured and is left as it was** (an entry of `TODO.md`, for the author to decide): the bisections of
     the hooks of the ATHB and of the PMV, which now take longer than that of the SET (`pmv_athb` and `pmv_ppd_iso` of
     pythermalcomfort validate their inputs in each call too, around a function that numba compiles); the import of
     pythermalcomfort in each process of a simulation with a hook (3 to 4 s); and the two times that such a process
     reads the model with eppy (once to make the hook that it keeps, once in `run_simulation`).
- **Consequences**: a pythermalcomfort later than 4.8.1 that moves or changes `_gagge_two_nodes_optimized` or
  `p_sat_torr` does not break accim, nor change its results: the simulations with the hooks that calculate the SET in
  each timestep take the time of before, with one warning in each process. The tests of accim fix that the SET is that
  of `set_tmp` with the pythermalcomfort of the environment in which they run (1500 random cases, bit by bit), and
  that the first SET chooses the function of the two-node model without a warning there, so a new pythermalcomfort
  with which accim falls back to `set_tmp` shows up in the suite. If the author prefers not to depend on a function
  that pythermalcomfort does not document, the alternative is to ask pythermalcomfort for a way of calling its
  two-node model without the checks of each call (`set_tmp` has `limit_inputs`, which does not skip them), and the
  environment variable set by default until then.

## 2026-12-10 — Comfort standard 24 in `AddAccis`: the choices of the implementation

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author, who asked on 2026-12-09 for comfort standard 24 in `AddAccis`, with the fallback
  of the EMS, one of the extensions of `TODO.md`, whose entry left to the task the design of its arguments, of the
  comfort temperature and the applicability limits of its zones and of the People objects; these are the choices that
  the author has not made; the branch `claude/parametric-set-setpoints`, #12).
- **Context**: comfort standard 24 (INT Sun2026 SET, the decisions of 2026-11-10) is not a model of the outdoor
  temperature: its setpoints are those of a hook of the backend of the Python API of EnergyPlus, which inverts the SET
  in each timestep, or those of the feedback of the EMS that follows them (2026-11-18). It had no EMS code, and
  `AddAccis` refused it: its models were made in two steps, over the output IDF of another comfort standard. The
  ACCIS, the names of the output IDFs, `zone_arguments`, `modify_accis`, the parameters of the parametric module, the
  functions of the EMS code and the GUI are all built on comfort standards that are EMS code which the inputs of each
  zone choose. What is done is in `DEVLOG.md` (2026-12-10); these are its choices.
- **Decision**:
  1. **The output IDF of comfort standard 24 is the model of the two steps, made in one, always with the fallback of
     the EMS.** `AddAccis` writes the model with the ACCIS and prepares it with `apply_sun2026_setpoints(...,
     ems_fallback=True)`, so there is one code of the hook and of the feedback, and the output IDF is that model
     object by object (a test compares them, and their results in EnergyPlus). The fallback is not an argument: with
     the hook it does nothing (the results are those of the model without it, digit by digit), and without it an
     output IDF of `AddAccis` would not run with the default backend of `run_ep`, nor with EP-Launch.
  2. **Its EMS code has the static setpoints of the zone, those of `static_heating_setpoint` and
     `static_cooling_setpoint`** (20 and 28 °C by default, the inputs `StaticAHST` and `StaticACST` that JPN Aqilah
     2025 has): they are the setpoints of the timesteps in which neither the hook nor the feedback gives them (the
     first one of each environment with the EMS backend, and those with an activity level of 0), so they hardly
     matter, and the model gives none in operative temperature (its band is of SET). The alternatives were two numbers
     fixed in the code, or the setpoints of another comfort standard, which would have brought its category and its
     running mean with it.
  3. **Its zones have neither a comfort temperature nor applicability limits**, as the paper gives none: `Comfort
     Temperature_<zone>` is 0 and the applicability limits are 50, what a comfort standard without a branch in the
     chains of `SetComfTemp` and `SetAppLimits` already got. So the counters of the hours with applicability count
     every hour as `Discomfortable Non Applicable Cold Hours_<zone>`, and the hours within the setpoints are those of
     the counters without applicability and of `HoursInCausalBand_<zone>`. **For the author to decide**: limits that
     made every hour applicable (a branch of `SetAppLimits`) would give those hours in `Comfortable
     Hours_Applicability_<zone>` and in the two counters of the applicable discomfort too, and none as non applicable;
     it was not done because "applicable" would then mean nothing for this comfort standard, and the percentage of the
     hours within the setpoints of `accim.data` (`setpoint_hours`) already reads the counters without applicability.
  4. **Its EMS code is only in the models prepared for it** (`setast.HOOK_COMFORT_MODES`, apart from
     `MODULAR_COMFORT_MODES`): the models with the code of all the comfort standards do not get the subprogram
     `SetAST_CS24_0`, so no output IDF of the other comfort standards changes (the 31 golden files of before are the
     same), and no zone can get comfort standard 24 by editing its inputs, which would give it the static setpoints
     without the hook.
  5. **Four arguments of `AddAccis`, with one value each**: `tsv_limit`, `set_offset`, `ems_relaxation` and
     `ems_slope`, those of `apply_sun2026_setpoints` that the entry of `TODO.md` named, None by default (the band of
     the paper, no offset, and the defaults of the feedback). They are not lists (several bands or offsets in a call
     would multiply the output IDFs), and they are not in the names of the output IDFs, whose fields are those of the
     ACCIS (`name_suffix` tells apart those of two calls). The other arguments of the hook keep their defaults, which
     are those that the fallback needs (the mean radiant temperature of each zone, the occupants of the People
     objects, no air speed of its own for the heating setpoint); `modify_set_setpoints`, or the two steps, are for the
     rest. The prompts do not ask them, so they do not offer comfort standard 24.
  6. **Comfort mode 2 without `set_offset` gives no output IDF, with a warning**, as the combinations of a comfort
     standard and a comfort mode without setpoints do: a call with several comfort standards and `comfort_mode=[1, 2]`
     is valid for the others. The categories and comfort modes that are not those of comfort standard 24 give no
     output IDF without a warning, as with any comfort standard.
  7. **What can be checked is checked before any output IDF is written**: the four arguments before any model is read,
     and each input IDF with the ACCIS for what the hook and the Pierce model need of its People objects
     (`check_sun2026_model`), with an error that names the input IDF. The arguments given that no output IDF uses are
     a warning, not an error.
  8. **All the zones of an output IDF of comfort standard 24 have it, with one category and one comfort mode**, since
     `apply_sun2026_setpoints` sets the setpoints of all the zones of the model with one band: `zone_arguments` cannot
     give them another comfort standard, category or comfort mode, nor comfort standard 24 to the zones of the other
     output IDFs (a `ValueError` before anything is written); the other arguments of the zones are taken.
  9. **`modify_accis` and the parameters of the ACCIS do not give comfort standard 24 to a zone, nor change the
     category or the comfort mode of the zones that have it**: they are those of the hook, which
     `modify_set_setpoints` changes, and it keeps the inputs `CAT` and `ComfMod` of those zones in step, so that the
     model says the same in both places (the EMS code reads neither). A zone can leave comfort standard 24 with
     `modify_accis`: it is then a model of the two steps, with the hook over another comfort standard.
  10. **The functions of the EMS code take comfort standard 24** (`get_setpoint_ems_code`, `print_setpoint_ems_code`,
      `get_setpoint_ems_programs`), with a header that says what its code is; `compute_setpoints` takes it only with
      the setpoints of the hook (`hook_setpoints`), since without them it would give the static setpoints as if they
      were those of the model.
  11. **The graphical user interface has it in the list of the comfort standards of `AddAccis`, with the fields of its
      four arguments, and not in the table of the zones.**
  12. **`AddAccis` does not request the outputs that check 4 needs to calculate the hook again**
      (`add_people_input_outputs`: the temperatures and the humidity of the zones and the schedules of the People
      objects), as `apply_sun2026_setpoints` does not: they are outputs for one use, at timestep frequency, and the
      documentation tells how to add them. **For the author to decide** whether `AddAccis` should request them
      (always, or with an argument).
  13. **The estimated size of the results does not count the outputs of the hook**, and a note says so with the number
      of output IDFs that have them: the estimate is made once for each input IDF, from the model with the ACCIS.
  14. **Two configurations of the golden master, which `runner.py write --legacy` skips** (`configs.NOT_IN_LEGACY`):
      accim 0.x has no comfort standard 24, and leaving the new arguments out, as with the other new arguments, would
      not make them run.
  15. **`drop_invalid_param_combinations` of the parametric module is left as it is**: its table has no comfort
      standard 24, so it keeps its rows whatever their category; the models of comfort standard 24 of the parametric
      module are those of `'sun2026 setpoints'`, which does not use it.
- **Consequences**: comfort standard 24 is one more number in `comfort_standard`, with its name in the names of the
  output IDFs (`CS_INT Sun2026 SET`), and its output IDFs run with both backends of `run_ep` (with the hook that they
  keep, or with the feedback of the EMS). Where it is not a comfort standard as the others (the comfort temperature,
  the applicability, the zones, `modify_accis`, the parameters of the ACCIS, `compute_setpoints`), accim says so with
  an error or in the documentation instead of giving numbers that mean something else. The two steps stay for the hook
  over another comfort standard and for its other arguments. If the author prefers other choices, they are decided in
  `accim/sim/generation.py` (`hook_setpoints_arguments`, `combinations`, `hook_zone_arguments_errors`),
  `accim/sim/ems/setpoint_lines.py` (the lines of comfort standard 24) and `accim/sim/accis.py` (`_write_output_idfs`,
  `_check_hook_standard_zones`).

## 2026-12-10 — The fallback of the EMS for the setpoints of the SET of `apply_set_setpoints`: the choices of the implementation

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author; on 2026-12-09 he asked for a fallback of the EMS for the setpoints of
  `apply_set_setpoints`, as that of comfort standard 24, one of the extensions of `TODO.md`; these are the choices
  that he has not made; the branch `claude/parametric-set-setpoints`, #12).
- **Context**: the feedback of `accim.sim.ems.set_feedback` (the decisions of 2026-11-18) gave the setpoints of
  comfort standard 24 without the hook, from the SET of the Pierce model of EnergyPlus; its function already took two
  setpoints of the SET. The setpoints of `apply_set_setpoints` are two setpoints of the SET, with more freedom in the
  hook than comfort standard 24 has: the occupants as numbers or from the People objects, the mean radiant temperature
  of the zone or equal to the air temperature, an air speed for the heating setpoint, a table or the bisection. What
  is done is in `DEVLOG.md` (2026-12-10); these are its choices.
- **Decision**:
  1. **The fallback is for the hook that reads what EnergyPlus reads, and the function says so with an error.** The
     SET of the Pierce model of EnergyPlus takes the metabolic rate, the clothing insulation and the air speed from
     the schedules of the People objects, and the mean radiant temperature of each zone. A feedback on it cannot
     follow a hook with other inputs (numbers of the occupants, `tr_mode='equal_air'`, an air speed of its own for the
     heating setpoint), and the hook of the table (`method='table'`, the default) is one of them: it takes numbers of
     the occupants and the mean radiant temperature equal to the air temperature. So `ems_fallback=True` needs
     `method='bisection'`, `tr_mode='zone'`, and `met`, `clo`, `air_speed` and `air_speed_heating` None, and the
     function raises a ValueError that names all the arguments given otherwise, before it changes the model. The
     alternatives were to change those arguments silently with the fallback (the model would not be the one asked
     for), or to let the fallback and the hook of one model give different setpoints (the same model would then give
     other results with each backend for a reason that the user cannot see). The defaults of the function
     (`method='table'`, `tr_mode='equal_air'`) are not changed.
  2. **The defaults of the relaxation and of the slope are those of comfort standard 24** (0.5 and 1.0), and the slope
     is one number for the whole simulation. Measured (`DEVLOG.md`): 1.0 K of SET per K fits the 0.5 clo of the summer
     of the sample model, and about 0.8 its 1.0 clo of winter, when the default leaves the setpoint far from the zone
     about 1 K off. A slope by season, or one that the EMS estimates from the SET of the timesteps before, would be
     another program; an entry of `TODO.md` asks the author.
  3. **The model has no outputs of the causal TSV.** They are those of the band of comfort standard 24;
     `program_lines` and `set_set_feedback_code` take `band`, `tsv_slope` and `tsv_intercept` None, and the lines of
     the program of comfort standard 24 are those of before.
  4. **The model keeps `ems_fallback`, `ems_relaxation` and `ems_slope` with the arguments of its hook, and the hook
     of the model is the same with and without the fallback.** With the backend of the API and the hook, the hook
     gives the setpoints (the results are those of the model without the fallback, digit by digit), as with comfort
     standard 24. `modify_set_setpoints` changes the relaxation and the slope, not `ems_fallback` (the fallback is
     added when the model is prepared: it gives the People objects the Pierce model and an output), and refuses
     `air_speed_heating` in these models; it writes the programs of the feedback again with what the model keeps. With
     `check=False`, the way of the modifiers of the parametric module, a pair of setpoints of the SET that cross each
     other on the way is written as kept, as the arguments of the hook are.
  5. **In the parametric module, accim checks the setpoints that no hook checks.** The models with the fallback are
     simulated by EnergyPlus alone, so the ValueError of the hook for a heating setpoint of the SET that is not lower
     than the cooling one (which the optimisations can ask for) would not be raised, and EnergyPlus would run a
     feedback with crossed setpoints. The patched `run_energyplus` of BESOS reads the kept arguments from the text of
     the model (no eppy, no pythermalcomfort) and raises that error before EnergyPlus runs. `run_ep` does not check
     it: `apply_set_setpoints` and `modify_set_setpoints` (with its default `check=True`) do not write such a model.
  6. **`ems_relaxation` and `ems_slope` are parameters of `'set setpoints'` too**, with the names, the classes and the
     modifiers of `'sun2026 setpoints'`; `set_met`, `set_clo`, `set_air_speed` and `set_air_speed_heating` are not
     parameters of the models with the fallback, whose occupants are those of the People objects (their parameters are
     those of the schedules of the People objects, of 2026-12-10).
  7. **The graphical user interface passes the box of the fallback and its two fields with the setpoints `set`, and
     does not check what the fallback needs**: the error of the function is shown, as the other errors of the
     functions are. The note of the tab tells what it needs.
  8. **Check 4 of `verify_accim_simulation` does not check the zones simulated with the fallback**, as with comfort
     standard 24 (the decision of 2026-12-10 on check 4): their setpoints depend on the SET of the simulation, which
     the outputs give with a timestep of delay and the relaxation.
  9. **The error of `modify_set_setpoints` for `ems_relaxation` or `ems_slope` in a model of `apply_set_setpoints`
     without the fallback** is now that of the models of comfort standard 24 without it ("…is an argument of the
     fallback of the EMS, which this model has not"), instead of "cannot change ems_slope in a model with the
     setpoints of apply_set_setpoints".
- **Consequences**: a model of `apply_set_setpoints` can run with EnergyPlus alone (the EMS backend of `run_ep`,
  EP-Launch, the parametric module without a process for each simulation, the EnergyPlus versions before 24.2: a test
  runs the sample model of EnergyPlus 9.6), with the setpoints of the feedback, which are those of the hook within the
  differences measured (`DEVLOG.md`, section 4.9.2 of the detailed use): the hook stays the reference. The fallback
  inherits the two limits of the SET of EnergyPlus (above about 1.05 met it is higher than that of pythermalcomfort,
  and its occupants stand). If the author prefers the fallback to change `method` and `tr_mode` by itself, or other
  defaults of the slope, `_ems_fallback_arguments` and the first lines of `apply_set_setpoints`
  (`accim/sim/comfort_hooks.py`) are where they are decided.

## 2026-12-10 — The schedules of the People objects as parameters of the setpoints of the hooks: the choices of the implementation

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author; on 2026-12-09 he asked for the schedules of the People objects, by season, as
  parameters for the models whose hook reads the occupants from them, one of the extensions of `TODO.md`; these are
  the choices that he has not made; the branch `claude/parametric-set-setpoints`, #12).
- **Context**: `clothing_insulation`, `activity_level` and `air_velocity` were parameters of `'apmv setpoints'` and
  `'epmv setpoints'`, which set the schedules of the People objects with `set_pmv_input_parameters`. The models of
  the hooks read those schedules through EMS sensors added when they were prepared, and had no parameter of the
  occupants unless they were prepared with numbers. What is done is in `DEVLOG.md` (2026-12-10); these are its
  choices.
- **Decision**:
  1. **The same parameters, and two more for each input: `<input>_heating_season` and `<input>_cooling_season`.**
     The three parameters of `'apmv setpoints'` are also those of the four parameters types of a hook (without the
     clothing insulation with the ATHB, whose hook never reads it from the People objects), and each has one of the
     heating season and one of the cooling season, named after the keys of the dictionaries by season of
     `set_pmv_input_parameters`. One parameter with the two values was not possible (a parameter of besos has one
     value), and the season is what the author asked for.
  2. **The seasons are those of the ACCIS of each zone**, read from the model (`CoolSeasonStart` and `CoolSeasonEnd`
     of its EMS programs: the arguments `cooling_season_start` and `cooling_season_end` of `AddAccis`, 1 May and
     1 October by default, which `modify_accis` changes), and not arguments of the parameters: they are the dates of
     the seasons that the model already has, and a second pair of dates in a study would be one more thing to keep
     equal to them. The hooks themselves do not use the season. A model without the ACCIS takes no parameter of a
     season.
  3. **The parameters of a season are those of the parameters types of the hooks only.** `'apmv setpoints'` and
     `'epmv setpoints'` keep their three parameters: their models have not the ACCIS (the cooling season of their
     setpoints is an argument of `apply_apmv_setpoints` and `apply_epmv_setpoints`), and the author asked for the
     models of the hooks. An entry of `TODO.md` asks whether they should have them.
  4. **A parameter of a season keeps the value of the other season by reading the schedule, and stops if it cannot.**
     `set_pmv_input_parameters` takes a dictionary with one season (a ValueError before), and reads the other value
     from the schedule of the People object when it has one value for the year or is one that the function wrote for
     the same days; it does not try to read any schedule (other days, the hours, the days of the week): what the
     "value of the other season" of such a schedule is has no one answer. The error tells to set both seasons in the
     model before the study. The other choice, a default for the other season, would have changed the model of the
     author in silence.
  5. **The parameter of the whole year and those of the seasons of one input do not go in the same study.** The first
     writes both seasons, so the values of a simulation would depend on the order of the parameters, which is that
     of the dictionary of the author; `set_parameters` raises a ValueError.
  6. **A model takes the parameter of an input only if its hook reads that input from the People objects.** In a
     model that keeps a number of it, the parameter of the schedule would change the People objects (the PMV that
     EnergyPlus reports, and the heat of the occupants with the activity level) and not the setpoints, so the
     occupants of the setpoints and those of the model would be others without notice: the modifier raises a
     ValueError that names the parameter of the number. Whoever wants that can still change the schedules of the
     model before the study.
  7. **A model with several People objects in a zone of the hook does not take these parameters.** The modifiers give
     each People object its own schedule, and the hooks read one schedule of each input in each zone (they stop if
     the People objects of a zone have different ones). An entry of `TODO.md` asks whether it is worth solving.
  8. **`update_people_sensors` is a function of its own, and `set_pmv_input_parameters` does not call it.**
     `accim.sim.apmv` knows nothing of the hooks, and the same function sets the schedules of the models of the PMV
     thermostats; its docstring and section 4.8 tell to call it. The modifiers of the parametric module call both.
  9. **It adds the sensors again and leaves the rest**: the schedules that the People objects had and the requests of
     their outputs stay (other objects of the model may read them), and the outputs of the new schedules are
     requested where those of the old ones were.
  10. **The Fanger model beside the models of the People objects.** `set_pmv_input_parameters` gives it in the first
      empty field, not over the first model, which was a bug in the models with the ACCIS (`CHANGELOG.md`, *Fixed*).
      It is still given to the People objects of the models of the hooks, which do not need it: it is what the
      function does, it costs nothing but the PMV that EnergyPlus calculates, and its outputs are there to ask for.
- **Consequences**: the lists of the parameters of the four parameters types of a hook are longer (the tests of the
  lists were updated; `DEVLOG.md`), and a dictionary with one season is no longer an error of
  `set_pmv_input_parameters` in itself. The studies whose clothing insulation changes with the season in the model
  on other days than those of the cooling season of the ACCIS (the sample model of two zones does, on 2 April and
  1 October) need the two seasons set before the study. If the author prefers other names for the parameters, they
  are the keys of `params_dicts.people_inputs_params` (and those of the six classes of `parameters.py`); if he
  wants the seasons as arguments, or the parameters of a season in `'apmv setpoints'`, `_set_pmv_input` of
  `funcs_for_besos/param_apmv.py` is where the cooling season is read.

## 2026-12-10 — `run_ep`, the GUI and check 4 with the hooks that the models keep: the choices of the implementation

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author; on 2026-12-09 he asked for `run_ep`, the graphical user interface and check 4 of
  `verify_accim_simulation` with the arguments of the hooks that the models keep, the definition of done of the entry
  "A4 and A6" of `TODO.md`; these are the choices that he has not made; the branch `claude/parametric-set-setpoints`,
  #12).
- **Context**: the models prepared for the setpoints of a hook keep its arguments (the entry below and those of
  2026-12-09), and `hook_from_file` makes the hook again. What was left of the entry was to use them where
  the hooks were still Python objects that the user had to keep and give: the simulations of a folder (`run_ep`),
  the graphical user interface, and check 4 of `verify_accim_simulation`, which left the zones of a hook unchecked.
- **Decision**:
  1. **`run_ep` makes the hook of each model when no hook of the setpoints is given.** With `backend='api'` and no
     hook with `runs_before_programs` among `hooks`, each model that keeps arguments runs with the hook made from
     them (`kept_hook=True` of `run_simulation` and `run_simulations`, False by default, so nothing changes for
     those who call them). A hook of the setpoints given in `hooks` is used for all the models, as before, and the
     kept ones are not made: the scripts that give `hooks=[hook]` get the results that they got. The other choice,
     the kept hook always, would have ignored a hook given on purpose (one with other arguments than those kept).
  2. **Each hook is made in the process of its simulation**, from the text of its IDF file, before the library of
     the API of EnergyPlus is loaded (the rule of `prepare_hooks`); with `processes=0`, all of them before the
     first simulation. A hook that cannot be made is the error of its simulation, as an IDF that EnergyPlus refuses,
     not an error of `run_ep` before any simulation: the other models of the folder are simulated.
  3. **The hooks report the relative humidity that they read: the output `HookRH_<zone>`.** To calculate the
     setpoints of a hook again, check 4 needs the values that its sensors read at the beginning of each timestep.
     The outputs at timestep frequency give all of them (in the row of the timestep or in the row before) but the
     relative humidity: its sensor reads that of the last system timestep, and the output is the mean of the
     timestep (the entry of `TODO.md` of 2026-11-19). In two days of July of the sample model, the setpoints of the
     ATHB calculated with the output differed from those of the simulation by up to 0.156 K, in 36 of 287 timesteps
     (`DEVLOG.md`). So the hook itself sets a global variable with the humidity that it read, which the model
     reports. Left aside: a wide tolerance for these zones (it would hide the wrong setpoints that the check is
     for); the output of the humidity at each system timestep (the frequency `Detailed`: larger outputs, and
     another reading of them); and an EMS program that copies the sensor, as the tests of the hooks do (a program
     more for each zone, which the EMS backend would also run). The variable is 0 where the hook had not the values
     of its sensors and in the simulations without the hook, so it also tells whether the hook ran. `Table` does
     not name it, as it does not name `HookPMV_<zone>`.
  4. **Check 4 runs the hook itself**, with a controller that gives it the values of the outputs, and not other
     code that repeats its calculations: what is checked is that the setpoints and the outputs of the simulation
     are those of the hook that the model keeps with the values that it read, whatever the hook does (the table of
     the SET, the bisections, the adaptation of the ATHB, the inputs of the People objects). Its time is that of
     the hook in the simulation (2 to 5 ms per zone and timestep). The setpoints of the zone are then those of
     `compute_setpoints`, which gets the pairs of the hook in its new argument `hook_setpoints` (public, as its
     other arguments: with it the function previews the setpoints of a zone with those of a hook) and runs the
     program `ApplyHookSetpoints_<zone>` of the models, so the tolerance, the rounding, and the minimum and maximum
     of the setpoints are checked with the code of the other zones.
  5. **Only with the outputs at timestep frequency.** The hook runs in each timestep with the values of its
     beginning; the hourly means are not those values, so the zones of a hook are not checked with hourly outputs
     only (the summary says it). The first timestep has no row before: the mean air temperature that the hook read
     in it is not known, so the outputs of the hook that depend on it are not checked in that timestep (the
     setpoints do not depend on it, and are).
  6. **What is not checked, with its reason in the summary**: the models that keep no arguments (prepared before
     accim kept them) or no output `HookRH_<zone>` (prepared before this entry); a hook that cannot be made (for
     instance, without pythermalcomfort: the reason is the text of its error); a zone without an output that a
     sensor of the hook reads (`add_people_input_outputs` requests them, and the tab of the graphical user
     interface has a box for it); the zones with the limiter of the drift of the setpoints, as before; and the
     zones with the fallback of the EMS of comfort standard 24 simulated without the hook, whose setpoints depend
     on the SET of the simulation.
  7. **A model prepared for a hook and simulated without it is a mismatch** (`Check4_hook`, one row for each zone,
     at its first timestep), since its setpoints are not those that the model was prepared for; its setpoints are
     then checked as those of the comfort standard of the zone, which is what the ACCIS gives without the hook.
  8. **The graphical user interface: a tab of its own, the third one.** "3. Setpoints of a hook" comes after the
     two tabs that prepare the models and before those of the weather files and of the simulations, in the order
     of the work; the tabs after it have another number. The session files name the tabs by their keys, so they
     open as before; the texts that named a tab by its number were updated. A tab at the end would have kept the
     numbers, out of the order of the work.
  9. **One form for the four functions.** The fields are those of the arguments of the four functions, with those
     of the others disabled; an empty field leaves the default of the function (a note shows them), so the form
     does not copy the defaults; the word `people` is `None` (the hook reads the input from the People objects),
     and `adaptive` is the clothing of the ATHB. The task writes a new IDF, `<IDF>_ATHB.idf`, `<IDF>_SET.idf`,
     `<IDF>_Sun2026.idf` or `<IDF>_PMVhook.idf` by default, and never the IDF with the ACCIS that it reads (the
     same name is refused): the other tabs take that IDF too. The tab of the simulations is not changed, but for a
     sentence: it calls `run_ep` with its form, and the backend `api` now makes the hooks.
- **Consequences**: the models prepared for a hook from now on have, for each zone, one more EMS global variable,
  one more EMS output and its `Output:Variable` objects (`HookRH_<zone>`); their other results are the same, digit
  by digit (tested with the ATHB: the model without those objects, with the same hook). The models prepared for a
  hook before this entry run as before, and check 4 says that it cannot check their zones; those prepared before
  2026-12-09 or 2026-12-10 (the hooks of the SET, or those of the ATHB and of the PMV) keep no arguments, and
  `run_ep(backend='api')` simulates them without a hook, with the warning, unless `hooks=[hook]` is given. If the
  author decides that the hooks read the humidity ratio of the zone instead of its relative humidity (the entry of
  `TODO.md` of 2026-11-19), check 4 would take that input from an output of the zone, if EnergyPlus reports the one
  that the sensor reads, and `HookRH_<zone>` could go. If he prefers the tab elsewhere, or other names for the IDFs
  that it writes, they are in `accim/gui/app.py` (`HookSetpointsTab`, the order of `AccimApp`) and
  `accim/gui/forms.py` (`HOOK_SETPOINT_NAMES`).

## 2026-12-10 — The arguments of the hooks of the ATHB and of the PMV in the model, and their parameters types: the choices of the implementation

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author; on 2026-12-09 he asked for the arguments of the hooks of the ATHB and of the PMV
  in the model, with their parameters types of the parametric module, with the design of the EMS program
  `HookArguments` that he had accepted for the hooks of the SET; these are the choices that he has not made; the
  branch `claude/parametric-set-setpoints`, #12).
- **Context**: the models of `apply_set_setpoints` and `apply_sun2026_setpoints` keep the arguments of their hooks
  since 2026-12-09 (the entries of that day, below), and the parametric module has their parameters types. Doing the
  same for the hooks of the ATHB (`AthbSetpointHook`) and of the PMV as temperature setpoints (`PmvSetpointHook`)
  needed choices about what the models keep, the functions that change it, and the names of the parameters types
  and of their parameters.
- **Decision**:
  1. **The kinds.** The same program and the same lines, with two more kinds: 3, the ATHB; 4, the PMV (1 and 2 are
     the SET and comfort standard 24). `hook_from_model` and `hook_from_file` make the hook of the kind kept.
  2. **What is kept.** Numbers only, as before. The ATHB keeps a clothing insulation only when one is given: no
     line for `clo='adaptive'`, its default, since an argument without its line is its default (a code for it, such
     as 0 clo, would be a number with another meaning). The PMV keeps `relative_air_speed` as 1 or 0, and the mode
     of the mean radiant temperature by its code, as the hooks of the SET.
  3. **A function for each hook.** `modify_athb_setpoints` and `modify_pmv_hook_setpoints`, beside
     `modify_set_setpoints` (of the SET and of comfort standard 24), instead of one function for the four hooks:
     the arguments of each are those of its function (`modify_set_setpoints` has those of the SET in its name and
     among its arguments, `set_midpoint` and `set_band`), and each one refuses the models of the other hooks with a
     message that names the function that changes them.
  4. **The names of the parameters types**: `'athb setpoints'` and `'pmv hook setpoints'`, after `'set setpoints'`
     and the functions `apply_athb_setpoints` and `apply_pmv_hook_setpoints`. Not `'pmv setpoints'`: the
     parameters types `'apmv setpoints'` and `'epmv setpoints'` are those of the Fanger thermostats, which need no
     hook, and `apply_pmv_setpoints` is their function without adaptation.
  5. **The names of the parameters**: `athb_cooling_setpoint`, `athb_heating_setpoint`, `athb_met`,
     `athb_air_speed` and `athb_clo`; `pmv_hook_cooling_setpoint`, `pmv_hook_heating_setpoint`, `pmv_hook_met`,
     `pmv_hook_clo` and `pmv_hook_air_speed`. The modifier of a parameter is found by its name whatever the
     parameters type is (`params_dicts.all_params`), and `pmv_cooling_setpoint`, `pmv_heating_setpoint` and
     `pmv_setpoint` are parameters of `'apmv setpoints'` and `'epmv setpoints'`: so the parameters of the PMV of the
     hook have a prefix of their own, and the two of its setpoints have not the names of the arguments of
     `apply_pmv_hook_setpoints` (`pmv_cooling_setpoint`, `pmv_heating_setpoint`), which the documentation says.
  6. **What is not a parameter.** `tr_mode` and `relative_air_speed` (which change the model of the occupants, not
     a value of it), and the tolerance, the iterations and the range of the bisection, are those of
     `setpoints_arguments` in all the simulations of a study, as the same arguments of the SET are. No midpoint and
     band parameters for these two pairs of setpoints: the author asked for those of the SET; the ranges of both
     setpoints must not overlap in the samplings that take ranges and in the optimisations (the documentation
     says it, `sampling_full_set` leaves the crossed rows out and `run_parametric_simulation` stops for a plan
     with them).
  7. **`athb_clo` takes numbers in a study.** `set_parameters` makes numbers of the options of all the parameters
     (rounded to two decimals), so `'adaptive'` cannot be an option of a list beside a clothing insulation:
     `set_parameters` raises the `ValueError` of that conversion. The modifier called by itself
     (`param_hooks.modify_athb_clo`) and `modify_athb_setpoints` take it. The comparison of the clothing of the
     adaptation with a fixed one is made with two studies, or with a model prepared with `'adaptive'` and no
     `athb_clo`. Changing that conversion for one parameter, or a number that stands for `'adaptive'`, was left
     aside (for the author, if he wants that option in a study).
  8. **Where the code is.** A new module of modifiers, `funcs_for_besos/param_hooks.py` (`param_set.py` is that of
     the SET). `set_setpoints.py` keeps its name and that of `SET_PARAMETERS_TYPES`, now with the four types: they
     are the checks of the setpoints that a hook gives, and renaming them would change the imports of `main.py`
     and of the tests for nothing. `check_hook_backend` takes the parameters type for its messages (which name the
     SET, the ATHB or the PMV) instead of reading the kind from each model.
- **Consequences**: a model that `apply_athb_setpoints` or `apply_pmv_hook_setpoints` prepared before this change
  (accim 1.2.0 is not released; the commits before 2026-12-10) keeps no arguments: `hook_from_model` gives `None`
  for it and the parametric module refuses it, with a message that says to prepare it again. The models of these
  two functions have one more object, the EMS program `HookArguments`, which nothing runs; EnergyPlus 25.1 reads
  its lines, the negative setpoint among them, without a warning. If the author prefers other names for the
  parameters types or their parameters, they are in `main.py` (the three constructors and the checks of
  `parameters_type`), `set_setpoints.py` (`SET_PARAMETERS_TYPES`, `_SETPOINT_PAIRS`), `params_dicts.py`,
  `parameters.py`, `param_hooks.py`, `param_accis.py` (`drop_invalid_param_combinations`), the two test modules
  and the documentation.

## 2026-12-09 — The sensitivity analysis with the setpoints of the SET: a range of `tsv_limit` is refused, and the plans stay as they are

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author; he asked for the sensitivity analysis with the parameters types of the setpoints
  of the SET, with tests and documentation, on 2026-12-09; these are the choices that he has not made; the branch
  `claude/parametric-set-setpoints`, #12).
- **Context**: the samplings of SALib of the parametric module (`sampling_sobol`, `sampling_morris`) and its analysis
  (`run_sensitivity_analysis`, `run_sensitivity_analysis_by_epw`) take any parameter given as a range, so they work
  with `'set setpoints'` and `'sun2026 setpoints'` without changes. Testing them, three things came up that the
  request does not decide: `tsv_limit`, which takes three values only, could be given as a range; the analysis does
  not check that its method is that of the sampling of the plan; and the plans of Morris are others in each run.
- **Decision**:
  1. `set_parameters` raises a `ValueError` for a range of `tsv_limit` (`check_parameters`), which says to give it as
     a list of options, with `sampling_full_set` or `sampling_custom`. Such a study could not run before either: the
     range passed (its two limits are valid) and the first simulation with a sample between the three values stopped
     the study. The other option, rounding each sample to the nearest of the three values, was left aside: the plan
     simulated would no longer be that of the sampling, and SALib would analyse values that were not simulated.
  2. Nothing changes in the samplings nor in the analysis. That the method of the analysis must be that of the
     sampling of the plan (accim does not check it, and SALib analyses the results of some plans of Morris as those
     of Sobol, and the other way round, without an error) is now in the documentation, and with the plans of Morris
     without a seed it is an entry of [[../TODO.md]] (P3): remembering the sampling of each plan, a `seed` for
     `sampling_morris` and moving `sampling_sobol` from `SALib.sample.saltelli` (which SALib will remove) to
     `SALib.sample.sobol` change the arguments of the methods or the plans of the studies, which is for the author.
  3. The two tests with EnergyPlus keep the plans that `sampling_morris` draws, others in each run, instead of plans
     written in the tests: they test the sampling of accim as the users call it. The 16 points of the grid of each
     test were simulated once, and what the tests check held for every plan that SALib can draw on them (32
     trajectories, 1024 pairs; [[../DEVLOG.md]]).
- **Consequences**: a study with `tsv_limit` as a range stops when its parameters are set, not in a simulation.
  `tsv_limit` is not a parameter of the plans of Sobol and Morris, which take ranges only: its effect is studied with
  its three options (`sampling_full_set`), or with a sensitivity analysis for each of them. The tests with EnergyPlus
  cannot be compared row by row between two runs; if the author gives `sampling_morris` a seed, they can use it.

## 2026-12-09 — The table of the units of the fields with eppy 0.6: the choices of its implementation

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, on the server of the author; he decided the table by default and the argument `idf_writer` on 2026-12-09, the
  entry
  [[#2026-12-09 — accim writes the models with eppy, and with a table of the units of the fields by default with eppy 0.6|below]];
  these are the choices of its implementation that he has not made; the branch `claude/parametric-set-setpoints`,
  #12).
- **Context**: the decision of the author gives the table used by default while eppy 0.6 writes, a small helper apart
  from the code that uses eppy, an argument `idf_writer` (`'eppy_units_table'`, `'eppy'`) in the functions and classes
  that write models, the same way of writing in the processes that accim starts, and no side effects of importing
  accim. It does not say where the table lives, how the processes get the argument, which functions take it, nor how
  the tests get both versions of eppy.
- **Decision**:
  1. The helper is the context `accim.sim.accis.units_from_table(idf_writer)`, beside `numbers_with_all_digits()`.
     While it is open, `eppy.bunch_subclass.getunits` is an object (`_UnitsTable`) with a table for each IDD object:
     the tables are found by the list of the IDD that eppy keeps in each object (`objidd`, the same list for all the
     objects of an IDD object; each table keeps its list, so that the id of a list is never that of another one) and
     made from the names of the fields and the IDD of the first object asked (`objls` and `objidd`: the units of the
     first field of each name, as `list.index` finds it in eppy's own function), and eppy's own function answers what
     a table lacks. The tables live while the context is open: no state is left in eppy or in accim after it.
  2. The innermost context decides: `'eppy'` inside a context of the table puts eppy's own function back, so that
     `'eppy'` is always eppy as it is.
  3. The code that writes a model inside another tool takes the `idf_writer` of the innermost open context
     (`accim.sim.accis.active_idf_writer()`, a list of the open contexts; the default outside them): the patch of
     `besos.eplus_funcs.run_building`, which writes the copy of each simulation of the parametric module, and the
     patch of `run_energyplus`, which gives it to the process of a simulation with the hook that a model keeps. So
     the functions of the parametric module call besos in the context of the `idf_writer` of their object, and
     nothing else carries it: no environment variable, and no state in the patches. The other options were an
     environment variable, which every process started later would inherit, also after the study, and a variable of
     `patches.py` with its own context, which the functions of `accim.utils` that call besos would not share.
  4. The processes that accim starts get the `idf_writer` as an argument (the workers of the parallel simulations,
     in their `worker_kwargs`; the evaluators of the optimisations, as the attribute `_accim_idf_writer`, which the
     processes of platypus receive with them; the processes of the API backend, in the arguments of
     `run_simulation`; the process of `run_kept_hook_simulation`, in its JSON), and only when it is not the default,
     which is that of every function: the arguments of the existing tasks, and the tests that compare them, are
     those of before.
  5. The argument is in `AddAccis`, `run_ep`, `run_simulation` (and through them `run_simulations` and
     `run_kept_hook_simulation`), `SimulationBase`, `ParametricSimulation` and `OptimisationSimulation`,
     `print_available_outputs_mod`, `identify_variable_key_pattern`, `modify_timesteps_path`,
     `set_occupancy_to_always_path`, `set_operative_temp_control`, `relative_schedule_files`,
     `absolute_schedule_files` and `apply_heating_activation_time_sch`. Without it, and with the default: the
     graphical user interface (its task of the setpoints based on the PMV saves in the context; no field in its forms,
     since the files are the same and the option is for the scripts), `AccimPredefModelsParamSim` (the compatibility
     wrapper keeps its historical arguments; the attribute `idf_writer` of the object can be set) and the tools of the
     repository that save models (`tools/indoor_adaptation_study.py`, `tools/compare_backends.py`). The scripts of
     `accim/misc` and `accim/sample_files/script_usage`, which are not part of the functions of accim, are not
     changed.
  6. The tests of the files run in new processes with a version of eppy that writes the units and with one that does
     not: that of the environment, and the one of the folder of the environment variable `ACCIM_OTHER_EPPY` (as
     `pip install --target <folder> --no-deps eppy==0.6.7` makes it), and are skipped without it, as those of the
     other EnergyPlus versions and of the Future Weather Generator are. The files compared byte by byte are the
     sample model with the ACCIS and an output IDF of `AddAccis`, written with the table and by eppy alone (each
     file that eppy 0.6.7 writes alone takes half a minute); the other sites are tested by the `idf_writer` of the
     context in which each one writes.
- **Consequences**: with eppy 0.6, every model that accim writes takes a fraction of a second instead of half a
  minute, and the files are the same; with eppy 0.5.69 nothing changes. A model that a user saves with eppy outside
  the functions of accim takes the time of eppy, unless it is saved in the context (section 4.9 of the detailed
  use). If eppy changes how `EpBunch.__repr__` asks for the units (another function than `getunits`), the context
  replaces nothing useful and the files are still those of eppy: the test of the files would show the time again.

## 2026-12-09 — The setpoints of the SET by their midpoint and the width of their band: the model keeps both numbers

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, the model Claude Fable 5.2; the author asked for the extension on 2026-12-09, from a list of suggestions, and
  its details are choices of the implementation; the branch `claude/parametric-set-setpoints`, #12).
- **Context**: the parameters `set_cooling_setpoint` and `set_heating_setpoint` of `'set setpoints'` can cross each
  other in the plans of the samplings that take ranges and in the optimisations (decision 6 of the entry on the kept
  arguments, below: the modifiers change one argument at a time, and nothing repairs a crossed pair). Options
  considered: (a) the same setpoints by their midpoint and the width of their band; (b) a repair of the crossed pairs
  (swapping them, or moving one), which gives setpoints that the plan does not have; (c) a constraint of the
  optimisation, which the samplings do not have, and which costs evaluations.
- **Decision**:
  1. Option (a): `modify_set_setpoints` takes `set_midpoint` (°C of SET) and `set_band` (K of SET, greater than 0),
     and the parameters type `'set setpoints'` has both as parameters, beside the two setpoints.
  2. The model keeps both numbers beside its setpoints (`HookArg_set_midpoint` and `HookArg_set_band`), since besos
     calls the modifier of each parameter with the model only: the second one needs the value that the first one
     set, and the setpoints must be the same in whichever order besos calls them. The one that the model does not
     keep is that of its setpoints. The hook does not read them (it takes the two setpoints), and changing a
     setpoint by itself removes them, so they never contradict the setpoints.
  3. A call of `modify_set_setpoints` and a study of the parametric module take the setpoints or their midpoint and
     band, not both (a `ValueError`): with both, the setpoints of each simulation would depend on the order of the
     parameters.
  4. Only for the setpoints of `apply_set_setpoints`: comfort standard 24 has its band by `tsv_limit` and
     `set_offset`.
- **Consequences**: the plans of the Latin hypercube, Sobol and Morris and the evaluations of an optimisation are
  valid with any ranges of both parameters whose band is greater than 0. The models changed so have two more lines
  in `HookArguments`, which change no result (nothing runs that program).

## 2026-12-09 — accim writes the models with eppy, and with a table of the units of the fields by default with eppy 0.6

- **Status**: accepted (the author, on 2026-12-09); implemented that day (`DEVLOG.md`; the choices of its
  implementation, in the entry
  [[#2026-12-09 — The table of the units of the fields with eppy 0.6: the choices of its implementation|above]]).
- **Context**: eppy 0.6.1 to 0.6.7 write the units of each field in its comment (`!- Maximum Value {W}`). To do it,
  `EpBunch.__repr__` calculates the units of every field of the IDD object of each object that it writes, each one
  with a search in the list of the names of its fields (`getunits`, `getfieldidd`): some 0.4 s for each
  `Schedule:Compact` object, whose IDD object has 10,001 fields, and 18 to 25 s for each `saveas` of the sample model
  with the ACCIS and the setpoints of the SET, against 0.07 s with eppy 0.5.69, which writes the comments without the
  units (`DEVLOG.md`). With eppy 0.6, every model that accim writes pays it: the output IDFs of `AddAccis`, the copies
  that the runners simulate, and each model of a parametric simulation or an optimisation, which besos writes with
  eppy. Tried on 2026-12-09: with `eppy.bunch_subclass.getunits` replaced, while the model is written, by a function
  that reads the units from a table made once for each IDD object, `saveas` took 2.2 s instead of 25.4 s and wrote the
  same file, byte by byte. The other ways considered: the output types of eppy without comments
  (`idf.outputtype = 'nocomment'`), another text of the files; and reporting it to eppy.
- **Decision** (the author, in three answers of that day):
  1. The table was first left aside: "quiero que el código esté basado en el uso de eppy y/o besos", and "lo que más
     me importa es el uso como eppy, para poder entenderlo". So the code of accim that reads, changes and writes the
     models is that of eppy (`idfobjects`, `newidfobject`, `saveas`...) and of besos, which he can read; no writers
     or parsers of accim's own.
  2. Asked then whether the table could be used keeping eppy, with an argument for the user to choose, he chose, of
     the two ways offered (the table only when asked for, the recommendation of Claude Code, or by default): "ponemos
     la tabla por defecto, que es más rápido, y el resultado debería ser el mismo". accim uses the table by default
     while eppy 0.6 writes, and an argument goes back to eppy as it is.
- **Consequences**: eppy still writes every model, with its own `__repr__`; the table only answers what the units of a
  field are, and is a small helper apart from the code that uses eppy. The implementation needs a test that compares,
  byte by byte, the files written with the table and by eppy alone (his "the result should be the same"), and another
  one that nothing changes with eppy 0.5.69; and the times of the documentation of 2026-12-09, which are those of
  eppy 0.6.7 alone, measured again with eppy 0.5.69, with eppy 0.6.7 and the table, and with eppy 0.6.7 alone.

## 2026-12-09 — The models keep the arguments of the hooks of the SET, and the parametric module simulates each model with the hook made from it

- **Status**: accepted by the author on 2026-12-09, as Claude Code read his answer: offered, among the extensions of
  this work, the arguments of the hooks of the ATHB and of the PMV kept the same way, and `run_ep`, the GUI and check
  4 of `verify_accim_simulation` using the kept arguments, he asked for all of them ("me parece bien, hazlas todas"),
  and was told that his answer was taken as his acceptance of the design ([[questions.md]]). Provisional until then
  (Claude Code, the model Claude Fable 5.2, in the work that takes the setpoints of the SET to the parametric module;
  the branch `claude/parametric-set-setpoints`, #12). The design of the kept arguments is the one that the entry "A4
  and A6" of `TODO.md` proposed "for the author" (the lines of an EMS program that no calling manager runs).
- **Context**: the setpoints of the SET (`apply_set_setpoints`) and of comfort standard 24 (`apply_sun2026_setpoints`)
  are those of a hook of the backend of the Python API of EnergyPlus, a Python object whose arguments were only in the
  object that the function returned. The parametric module simulates each model with besos, which writes it to a
  temporary file and runs EnergyPlus on it, in worker processes that read each model again from a backup file and
  apply the parameters of the row to it: nothing there can carry a Python object from the main process to the
  simulation of each row, and the parameters must change the arguments of the hook row by row. Options considered:
  (a) the model keeps the arguments, as the lines of an EMS program that nothing runs; (b) a file next to the IDF
  (JSON), which the copies of besos (`in.idf` in a temporary folder), the backups and the checkpoints of the module
  would lose; (c) the hooks pickled and given to the workers, which cannot follow the modifiers of the parameters
  (besos calls them with the model only) and does not serve the files of the models of other tools; (d) comments in
  the IDF, which eppy does not keep.
- **Decision**:
  1. Option (a), for the hooks of the SET and of comfort standard 24: the EMS program `HookArguments`, with a line
     `set HookArg_<argument> = <number>` for each argument that is not None (`accim.sim.ems.hook_arguments`). Only
     numbers: the kind of the hook (1, `SetSetpointHook`; 2, `Sun2026SetpointHook`), the method, the mode of the mean
     radiant temperature and the posture are kept by their numbers, and `temperature_range` as two arguments. The
     zones, the keys and the schedules of the People objects are not kept: the model has them
     (`SetSetpointHook.from_model` reads them as the functions that prepare the model do).
  2. `hook_from_model` and `hook_from_file` make the hook again; `modify_set_setpoints` changes the arguments that
     change no other object of the model (not `method`, `tr_mode`, `ems_fallback` nor whether an input is read from
     the People objects), by making the hook with them, and writes again the programs of the fallback of the EMS.
  3. `run_kept_hook_simulation` runs each simulation in a new process, started with `subprocess` (a process loads
     the API of one EnergyPlus version; the first calls of pythermalcomfort must be made before that library is
     loaded; an error inside the library must not end the study; and the processes of a pool cannot start processes
     with `multiprocessing` on every platform).
  4. The parametric module has two parameters types, `'set setpoints'` and `'sun2026 setpoints'`, with the argument
     `setpoints_arguments` for the arguments of the functions that prepare the models, instead of defaults for the
     setpoints of the SET, which `apply_set_setpoints` has not. A patch of `besos.eplus_funcs.run_energyplus` sends the
     models whose zones need a hook to `run_kept_hook_simulation` and raises an error for those that keep no arguments
     (the hooks of the ATHB and of the PMV), which besos simulated until now without their setpoints, in silence; the
     models of comfort standard 24 with the fallback of the EMS run with EnergyPlus alone.
  5. The parameters of the occupants are `set_met`, `set_clo`, `set_air_speed` and `set_air_speed_heating`, not
     `met`, `clo` and `air_speed`: the workers find the modifier of each column of the plan by its name in
     `params_dicts.all_params`, whatever the parameters type is, so every name there is taken from the additional
     parameters of the studies, and those three are too likely there.
  6. The modifiers change one argument at a time, so they do not check that the heating setpoint of the SET is lower
     than the cooling one (`check=False`): `sampling_full_set` leaves the crossed combinations out,
     `run_parametric_simulation` checks its plan before simulating, and `set_parameters` warns when the values of
     both overlap. An optimisation fails when it evaluates a crossed pair: nothing repairs it (as the m-n filter
     moves the intercept of the custom model), so their ranges must not overlap.
  7. The test simulations that list the available outputs run with EnergyPlus alone, without the hook
     (`_without_setpoint_hooks`): only the names of the outputs are read from them.
- **Consequences**: the models of `apply_set_setpoints` and `apply_sun2026_setpoints` have one more EMS program,
  which changes no result (two days of July of the sample model with EnergyPlus 25.1, with and without the program:
  the same ESO files with EnergyPlus alone, with the fallback of the EMS, and with the backend of the API and the
  hook), and the arguments changed in a model give the results of the model prepared with them, digit by digit
  (`tests/core/test_hook_arguments.py`). A simulation with the hook takes longer than with EnergyPlus alone, since the
  EMS programs run in Python and the model is read and written again in the new process (`DEVLOG.md` has the times:
  some 20 s more for each simulation with eppy 0.6.7, and some 4 s with eppy 0.5.69; a year of the sample model in
  62 s with `'set setpoints'` and in 6 min 9 s with comfort standard 24, against 25 s, with eppy 0.6.7): the studies
  of comfort standard 24 should take the fallback of the EMS.
  Pending, in the entry "A4 and A6" of `TODO.md`: the arguments of the hooks of the ATHB and of the PMV, check 4 of
  `verify_accim_simulation` with the kept arguments, and `run_ep` and the GUI making the hook of each model.

## 2026-11-24 — The validation study of F3 in mixed mode: the hooks in mixed mode, the PMV setpoints as temperature setpoints, five cases and thirteen locations

- **Status**: accepted (the author, on 2026-11-23 and 2026-11-24, in the session of Claude Science on the article with
  Ruiji Sun). Claude Science changed the files below in the working tree, by instruction of the author ("hay que
  cambiarlo"; the files saved in the repository without a commit, which the author reviews and makes), and nothing else.
  Its sandbox cannot run the tests that simulate with EnergyPlus (the processes of `run_simulations` need named pipes,
  which it denies: 15 tests of `tests/core` fail there before and after these changes): **they are to be run before the
  commit**.
- **Context**: the study of 2026-11-19 (below) had four cases in the script (`i_fixed`, `ii_en16798`, `ii_ashrae55` and
  `iii_model`), with full air-conditioning (`vrf_ac`), and the static reference (a), the PMV setpoints, outside it. The
  model of the building that the author gave for the study (`ALJARAFE CENTER_onlyGeometry.idf`, which the author used in
  an earlier article, with A. L. Pisello and J. Kim; EnergyPlus 25.1, one office zone, AirflowNetwork) is made for mixed
  mode: its windows have the venting control Temperature with a setpoint of -0.5 °C, so with `vrf_ac`, in which the
  windows keep the control of the model, they are open whenever the zone is warmer than the outdoor air (30 to 34 of the
  48 hours of 15 and 16 July in Seville, 4 of them while the VRF system cooled). The hooks of `accim.sim.comfort_hooks`
  raised a `ValueError` in mixed mode (verdict #34 of 2026-11-10, and the entry A4 of `TODO.md`: "a question for the
  author first").
- **Decisions of the author**:
  1. (2026-11-23) The locations are thirteen: Seville and twelve of the ASHRAE Global Thermal Comfort Database II
     (v2.1.0), the most sampled location of each Köppen-Geiger class with at least 500 records with SET and thermal
     sensation vote: San Francisco, Guangzhou, Maceió, Sydney, Beijing, Athens, Kalgoorlie, Bangkok, Bandar Abbas,
     Melbourne, Montreal and Kuala Lumpur. They replace those of decision 3 of 2026-11-19 (Seville, Singapore and
     Shanghai or Ningbo first). The clothing insulation is the schedule of the model in the northern hemisphere (1.0 clo
     until 1 April and from 1 October, 0.5 clo between them), the same schedule shifted six months in the southern
     hemisphere (Sydney, Kalgoorlie and Melbourne), and 0.5 clo all the year in the tropical locations (Maceió, Bangkok
     and Kuala Lumpur). Ruiji Sun has not been told yet ("ya se lo contaremos a Ruiji").
  2. (2026-11-24) The study has five cases: the PMV setpoints of -0.5 and 0.5, fixed setpoints of 20 and 26 °C, EN
     16798-1 (category II), ASHRAE 55 (80 %) and the causal SET model ("el pmv tiene que ser uno de ellos"; asked
     whether the fixed setpoints stay, the author chose the five).
  3. (2026-11-24) All the cases run in mixed mode: "si se usa el modo mixto, las ventanas se deben poder abrir
     automáticamente cuando se cumplan las siguientes 2 condiciones (entre otras): se supere la consigna de
     refrigeración y no esté activado el sistema de aire acondicionado; el resto de las condiciones son las que se dan
     en los programas EMS". In the EMS of accim, the windows open above the ventilation setpoint and below the cooling
     setpoint; the sentence is read as the ventilation setpoint, which the author was told before choosing the
     ventilation control: 2 (above the comfort temperature, with the customised opening factor), with the offsets and
     limits of `AddAccis` by default (no offset of the ventilation setpoint, `min_outdoor_temp_offset` and
     `max_wind_speed` of 50: no limits that matter).
  4. (2026-11-24) In the cases without a comfort temperature of their own (the fixed setpoints, the PMV setpoints and
     the causal SET model), the ventilation setpoint is the midpoint of their two setpoints, as SetVST takes it for the
     static setpoints of comfort standard 0 and out of the applicability limits.
  5. (2026-11-24) The PMV setpoints are those of a new hook, which inverts the PMV to setpoints of the operative
     temperature as the hook of the SET does, so that the model has the ACCIS and its windows as the other cases; the
     Fanger thermostats of EnergyPlus (`accim.sim.apmv.apply_pmv_setpoints`, the reference (a) of the verdict of
     2026-11-12) stay as the alternative plan ("procedemos con la opción 1, pero quiero que se mantenga la opción 2
     como plan alternativo"): their models have no ACCIS, and accim does not control their windows.
- **What was done** (Claude Science, in the working tree):
  1. `accim/sim/ems/hook_setpoints.py`: in the models in mixed mode (those with the program SetVST), the program
     `ApplyHookSetpoints_<zone>` also sets the global variable `HookVST_<zone>` (1 in the timesteps in which the hook
     gave its setpoints, 0 otherwise), and the new program `ApplyHookVST_<zone>`, which `RunACCIS_<zone>` runs right
     after SetVST, sets with the ventilation controls 0 and 2 the ventilation setpoint to
     `(roundedACST + roundedAHST)/2 + VSToffset`. With the ventilation controls 1 and 3, SetVST already takes the heating
     setpoint of the zone, which is that of the hook; so the minimum outdoor temperature and the comparison of the
     operative temperature with the cooling setpoint in the programs of the windows. The programs of the models with full
     air-conditioning do not change (their output IDFs are the same).
  2. `accim/sim/comfort_hooks.py`: `_model_zones` no longer raises in mixed mode (`apply_athb_setpoints`,
     `apply_set_setpoints` and `apply_sun2026_setpoints` take the models of `vrf_mm` and `ex_mm`); the new
     `fanger_pmv`, `PmvSetpointHook` (a subclass of `SetSetpointHook` by bisection, which shares its sensors, with the
     outputs `HookPMV_<zone>` and `HookPMVsaturated_<zone>`), `apply_pmv_hook_setpoints` and `pmv_hook_zone_outputs`;
     `SetSetpointHook` gets the method `_index` (the SET, which the hook of the PMV overrides) and the names of its
     outputs as attributes of the class, and `set_of_results` gives the index of the hook (the PMV of each row, with a
     hook of the PMV).
  3. `tools/indoor_adaptation_study.py`: the case `i_pmv`; `STUDY_CASES` of five; `--script-type` (`vrf_mm` by default),
     `--hvac-mode` (2), `--ventilation-control` (2), `--ventilation-setpoint-offset`, `--min-outdoor-temp-offset` and
     `--max-wind-speed`; the comfort temperature of the fixed setpoints is their midpoint, 23 °C; the occupied zones
     without the pattern block:zone go to `Table` as those of one block (with the small office of the DOE and
     `--script-type ex_ac` the indicators still stop after that, in `table_indicators`: `DEVLOG.md`); the new indicators
     (the electricity of the whole HVAC system, the ventilation hours, and the PMV of the occupied hours with the
     reference PMV and with that of the Fanger model of EnergyPlus).
  4. The tests: `tests/core/test_comfort_hooks.py` (the models in mixed mode, the EMS of mixed mode with the Erl
     interpreter for the four ventilation controls, the hook of the PMV and `apply_pmv_hook_setpoints`; the two tests of
     the `ValueError` of mixed mode are removed) and `tests/core/test_indoor_adaptation_study.py`. Of the 99 tests of
     the five files of the hooks and the study, the 84 that do not simulate pass.
- **Measured** (2026-11-24, the model of the building in Seville, TMYx 2011–2025 of Sevilla.AP, EnergyPlus 25.1, 6
  timesteps per hour, the five cases in mixed mode with the defaults above, in series; a week takes about 14 minutes in
  the sandbox):
  1. The ventilation setpoint is the midpoint in the three cases without a comfort temperature (23.0 °C with the fixed
     setpoints; 25.9 and 23.0 °C in July and January with the PMV setpoints, whose setpoints were 24.8 and 27.1 °C, and
     21.4 and 24.6 °C; 23.1 and 20.4 °C with the causal SET model) and the comfort temperature in the adaptive cases.
  2. The PMV of the hook is that of pythermalcomfort with the outputs of each hour (0.000 and -0.002 away on average).
     The PMV of the Fanger model of EnergyPlus was above that of pythermalcomfort by 0.036 (1.0 clo) and 0.051 (0.5
     clo) with the same air speed, and by 0.068 and 0.108 with the relative air speed (the default of the hook, as that
     of the ATHB; `relative_air_speed=False` takes the air speed itself): with the hook at its cooling setpoint, the PMV
     of EnergyPlus is 0.54 to 0.59, above 0.5.
  3. 15–21 July: the cooling coils give 1749 (PMV), 1836 (fixed), 486 (EN 16798-1), 653 (ASHRAE 55) and 1717 kWh (causal
     SET model), with 0, 0, 42.0, 30.7 and 0 ventilation hours: in the three cases with the lower cooling setpoints
     (27.1, 26.0 and 27.4 °C on average, against 29.7 and 29.9 °C) the VRF system cools in the 168 hours, so the
     windows, which open only while it is off, never open; the adaptive cases cool in 103 and 113 hours and ventilate at
     night and in the morning (none of their ventilation hours is between 14 and 19 h).
  4. 15–21 January: the heating coils give 271, 59, 52, 44 and 9 kWh, with 10.3, 8.2, 11.8, 13.0 and 16.2 ventilation
     hours, and almost all the heating is in the hours with ventilation (269, 58, 52, 44 and 9 kWh): the outdoor air of
     those hours is at 13 to 15 °C on average, below the heating setpoints, which is what would happen if the windows
     opened for a timestep, the zone fell below its heating setpoint, the system heated and the windows closed (the
     hourly results do not show the order within the hour). With `--min-outdoor-temp-offset 7` (three cases), the
     heating is 0 (PMV), 21 (EN 16798-1) and 2.5 kWh (causal SET model), but the case of the PMV, whose band with 1.0
     clo ends at about 24 °C, cools in 92 hours (199 kWh) and never ventilates, as in July.
- **Open, for the author** (nothing of this was decided by Claude Science):
  1. What 3 and 4 above mean for the study: with the occupants and the lights of the model in the 24 hours, the
     results of mixed mode depend on whether the system of each case ever stops, and on the limits of the outdoor
     temperature for ventilation. The arguments of the script let the author choose them.
  2. `relative_air_speed` of the hook of the PMV (True by default).
  3. The tests with EnergyPlus of `tests/core`, and one of the hooks in mixed mode with EnergyPlus, which the sandbox
     could not run; `DEVLOG.md` has how the changes were checked instead. Neither could it make the indicators of the
     small office of the DOE (`--script-type ex_ac`), which stop in `table_indicators`.
  4. Section 4.9.4 of the detailed use and the paragraphs of 4.1.2, 4.7.6, 4.9.1 and 4.9.2 are new or changed; the
     How-to notebooks and the GUI do not have the hook of the PMV.
- **Consequences**: the study has 5 cases for each weather file, two of them with a hook (`i_pmv` and `iii_model`, by
  bisection in each timestep), in 13 locations; `--script-type vrf_ac` still gives the models of before. The entry A4 of
  `TODO.md` (the setpoints of the ATHB in mixed mode) has this design, to be reviewed by the author.

## 2026-11-19 — The validation study of F3: no minimum heating setpoint by default, and one case of the causal SET model

- **Status**: accepted (the author, on 2026-11-19, in the session of Claude Science on the article with Ruiji Sun).
  Claude Science changed `tools/indoor_adaptation_study.py` and wrote this entry in the working tree; it did not
  commit them (its sandbox cannot write the repository with git), and it changed nothing else.
- **Context**: the choices of the study of 2026-11-12 and 2026-11-13 (below) are the position of the author, to be
  agreed with Ruiji Sun. The script gave the cases of the causal SET model a minimum heating setpoint of 18 °C by
  default (`--heating-minimum 18`), and case (v), the limiter of the drift of the setpoints, was a part of the study
  and of the message to Ruiji Sun.
- **Decisions of the author**:
  1. The study applies the causal band as published, without a minimum heating setpoint ("no vamos a aplicar el lower
     bound [...]; si es necesario, lo haremos en el futuro"; "por defecto, el heating-minimum debe estar desactivado").
     `--heating-minimum` of the script is none by default; a value gives the cases that minimum, and -1 is still none.
  2. The incremental setpoints after Parkinson, de Dear and Brager (2020), case (v) of the study, are left aside for
     now ("por ahora [...] lo vamos a dejar de lado"): they are not in the message to Ruiji Sun nor in the design of
     the article. The limiter of accim (`drift_mode`) and the cases `v_*` of the script do not change.
  3. Climates: Seville, Singapore and Shanghai or Ningbo first, with all the cases of the study; the others of the
     proposal that Ruiji Sun received (Phoenix, Sydney and Beijing) as the time of the simulations allows. The
     message asks him which ones he finds most informative.
  4. The energy of the other cases is reported relative to that of the causal SET model (how much more or less they
     use than it), instead of the savings relative to one of the static references.
  5. The study is as simple as possible and narrowed to what Sun, Brager & Schiavon (2026) specify, without
     assumptions of its own ("limitándonos a lo especificado en el artículo de sun sin hacer suposiciones ni inventar
     datos"): one case of the causal SET model, the band of 19 to 28 °C SET as the setpoints of the whole year, with
     the clothing insulation, the activity and the air speed of the model of the building, the same in all the cases.
     No fans (the paper gives no air speeds), and neither the clothing insulation by season nor the dynamic clothing
     model given to the model. The static reference (a) stays the PMV setpoints of category II (±0.5).
- **Consequences**: the cases of the study are `i_fixed`, `ii_en16798`, `ii_ashrae55`, the static reference (a) and
  one case of the causal SET model that the script does not have yet (`iii_seasonal` and `iii_dynamic` change the
  clothing insulation of the model): 5 for each weather file, one of them with the hook. Not done here, left for the
  next session of the repository: that case of the script (by instruction of the author); the entries of `TODO.md`
  that still have cases (iv) and (v) and their questions for Ruiji Sun ("Block F: the simulations of the validation
  study of F3", "F2: a limiter of the drift of the setpoints of each time of the day" and "The message of the author
  to Ruiji Sun"); whether `--cases all` should leave the cases out of the study out; and `DEVLOG.md`, `CHANGELOG.md`
  and `CAMBIOS_CODIGO_v1.2.0.md`, which this session did not write.
- **Follow-up (2026-11-22, Claude Code, asked by the author)**: the script has the case of the causal SET model,
  `iii_model` (comfort standard 24 with the clothing insulation, the activity and the air speed of the People objects
  of the model, without fans and without a minimum heating setpoint). On `--cases all`, decided by Claude Code: it
  keeps running all the cases, as its name says and as the docstring of the script already said; a new selection,
  `--cases study` (`STUDY_CASES`: `i_fixed`, `ii_en16798`, `ii_ashrae55` and `iii_model`), is the default, and
  `--list` marks those cases, so that the study runs by default and the other cases stay for sensitivities. The entries
  of `TODO.md` are updated (the block F narrowed; F2 to P3, without the study; the message to Ruiji Sun without cases
  (iv) and (v), and with the climates), and so are section 4.7.6 of the detailed use, `DEVLOG.md`, `CHANGELOG.md` and
  `CAMBIOS_CODIGO_v1.2.0.md` (81); `tests/core/test_indoor_adaptation_study.py` checks the cases.

## 2026-11-19 — How full air-conditioning closes the windows on the design days

- **Status**: done (Claude Code, on 2026-11-19, implementing decision 1 of the entry "The four questions of
  2026-11-18", below, by the delegation of the author; the P1 entry of `TODO.md`). The choices of the implementation
  are recorded here, so that the author can change them.
- **Context**: a workflow mapped the code of mixed mode, the code path of full air-conditioning and the semantics of
  EnergyPlus 25.1 (about 40 short runs and the source of v25.1.0): the EMS programs at
  `BeginTimestepBeforePredictor` run in every timestep of the zone sizing; an AirflowNetwork window actuated by the
  EMS ignores its venting control and availability schedule, but not an occupant ventilation control
  (`AirflowNetwork:OccupantVentilationControl`), which overrides the EMS; the actuator of a `ZoneVentilation` object
  ('Zone Ventilation', 'Air Exchange Flow Rate') overrides its schedule and limits; Null releases an actuator in the
  same timestep, and EnergyPlus does not release the actuators between the sizing periods while it sizes the zones
  (BeginNewEnvironment does not run there).
- **Choices**:
  1. A program of its own, `CloseWindowsOnDesignDays`, with its own calling manager at
     `BeginTimestepBeforePredictor` (both backends run every calling manager): `if DesignDay == 1`, each actuator 0;
     `else`, each actuator Null, explicitly. It does not read the variables of mixed mode, and its name has none of
     the prefixes that other code reads (`SetVST`, `SetWindowOperation_`, `RunACCIS_`...).
  2. The windows of mixed mode, found without changing the model (`afn_openings`, and `ventilation_instances` for the
     `ZoneVentilation` objects): the occupant ventilation controls, the hybrid ventilation managers and the
     `ZoneVentilation` objects of the model do not change, since they control the windows on the other days.
  3. The `ZoneVentilation` objects are closed through the actuators of their instances, with the names that
     EnergyPlus gives them (`<space> <name>` for those of ZoneLists, SpaceLists and zones of several spaces; `<zone>
     <name>` for those of ZoneLists in the IDDs without spaces), checked against the actuators that EnergyPlus 25.1
     and 9.6 made available (their EDD files); a wrong name stops EnergyPlus ('Actuator ... not found'). Mixed mode
     changes their schedules instead, which would change the other days.
  4. The windows with an occupant ventilation control, and those that the EMS of the model actuates, are left out
     with a warning: the EMS cannot close the former, and an actuator of accim on the latter (Null on the other days)
     would release them, since EnergyPlus applies the actuators of a window one after the other.
  5. `add_vrf_system()` (the PMV-based setpoints) closes them too: its VRF systems are those of `vrf_ac`, with the
     same oversizing (design heating loads of 289 and 245 kW of the sample model with the aPMV setpoints, about 1 kW
     with the windows closed, measured by the workflow).
  6. The models without windows that open get nothing (no sensor `DesignDay` nor its schedule), so their output IDFs
     do not change.
  7. After the review of the same day: with `ex_ac`, also the windows of the zones with thermostats without occupants,
     whose systems EnergyPlus also sizes; a model with Python plugins or actuators of external interfaces gets no
     program, with a warning (EnergyPlus applies the EMS actuators after them, and accim cannot see what they
     actuate); the names that would not begin with a letter begin with `Win_` or `Vent_`; the sensor is
     `DesignDay_2`... if the model has another EMS variable named `DesignDay`; and a ZoneList named like a zone is not
     taken for it, as in EnergyPlus (the order of mixed mode, `windows._members()`, is kept: a rare case).
- **Consequences**: `accim.sim.ems.design_days`; the golden files of 10 configurations written again (only these
  objects added); the measurements of the tests and the docs made with the sample model in full air-conditioning
  taken again (`DEVLOG.md`, 2026-11-19). The values of the dated entries below that were measured with the oversized
  systems are kept as records of their day; those measured again on 2026-11-19 replace them in the docs and the tests:
  E-F1 (2026-11-12), the SET of pythermalcomfort below that of the Pierce model of EnergyPlus by 0.031 K standing and
  0.095 K sitting at 1.06 met (0.045 and 0.116 K before), 0.31 to 0.38 K at 1.1 met and 0.94 to 1.01 K at 1.2 met, the
  body surface area 0.01 to 0.03 K, and 0.04 to 0.05 K without the term of the activity; the hook of comfort standard
  24 (F1, 2026-11-10 and 2026-11-12), its hourly SET 0.02 to 0.03 K (winter) and 0.14 K (summer) below that of the
  Pierce model (0.08 and 0.155 K before), at most 0.72 K in the hours in which the windows of the model open, and the
  zones within the band in 60 and 60 (January) and 53.5 and 46.0 (July) of their 60 occupied hours. Measuring them
  showed that the windows of the sample model, which keep its venting control (above 24 °C) in full
  air-conditioning, are open in most of the hours in which its right-sized VRF systems heat, and that the hooks read
  the relative humidity of the last system timestep (a P3 entry of `TODO.md` for the author).

## 2026-11-19 — The standard outputs of mixed mode keep those of the site for check 2

- **Status**: accepted (Claude Code, on 2026-11-19, by the delegation of the author of the same day: "Toma las
  decisiones que consideres mejores y continua trabajando"). It closes the P2 entry of `TODO.md` that left it to the
  author.
- **Context**: the programs `SetWindowOperation_<window>` of mixed mode read the outdoor air temperature and the wind
  speed of the zone of each window (*Zone Outdoor Air Drybulb Temperature* and *Zone Outdoor Air Wind Speed*, at the
  height of its centroid) and, with `ex_mm`, the load to the setpoints of its thermostat. The standard outputs have
  those of the site only, so with them check 2 of `verify_accim_simulation` takes those of the site and says so in its
  summary, and with `ex_mm` and `hvac_mode=[2]` it does not check the windows (and says so). `output_type='detailed'`
  adds them in mixed mode, and with them check 2 is exact (2026-11-13). In the sample model, the outputs of the site
  gave no false mismatch in a week of spring with the default maximum wind speed (50 m/s), and 75 and 480 in 6042
  values (`hvac_mode` 2 and 1) with a maximum of 1 m/s.
- **Decision**: the standard outputs of mixed mode do not change. Two outputs more for each zone with windows (three
  with `ex_mm`) would change the output IDFs of mixed mode and the size of their results for a check that is exact with
  `output_type='detailed'` and differs with the standard outputs only near the maximum wind speed; the note of section
  4.6 of the detailed use, which says so and points to `output_type='detailed'`, stays. Option not taken: adding them
  to the standard outputs, with the golden master of mixed mode written again.
- **Consequences**: no change of code or docs; the windows of mixed mode are checked exactly with
  `output_type='detailed'`.

## 2026-11-19 — The four questions of 2026-11-18, decided by delegation of the author

- **Status**: accepted (Claude Code, on 2026-11-19, to which the author delegated the decisions: "Toma las decisiones
  que consideres mejores y continua trabajando"). Each one is option (a) of its question, the recommendation of Claude
  Code; the context of the questions is kept below. The provisional decisions of 2026-11-18 (the fallback of the EMS
  of comfort standard 24 and C2, below) are accepted by the same delegation.
- **1. The windows of the model on the design days in full air-conditioning** (`vrf_ac`; the P1 entry of `TODO.md`).
  Context: in `vrf_ac` the AirflowNetwork windows of the model keep its own control (section 4.1 of the detailed use),
  and those of the sample model open on its winter design day (its venting setpoint schedule `20001` is 0 °C on the
  winter design days and 24 °C on the other days), so its VRF systems were sized with the windows open at −4 °C: design
  heating loads of 303 and 357 kW, indoor units of 62 and 73 m³/s, coils of 1.0 and 1.2 MW and constant fans of 8.9 and
  10.5 kW, whose heat kept the zones at 22.6 to 26.6 °C in January (with the schedule at 24 °C on those days: 1.5 and
  1.7 kW, 0.61 and 0.79 m³/s, fans of 87 and 113 W). Mixed mode closes the windows on the design days with the EMS.
  Decision: in full air-conditioning (`vrf_ac` and `ex_ac`), the windows and doors of the occupied zones that the EMS
  of mixed mode would control are closed on the design days, as in mixed mode, and keep the natural ventilation of the
  model on the other days (options not taken: closing them always, a warning only, or fixing the sample model only).
  The output IDFs of full air-conditioning with such windows change (the golden master written again on purpose), and
  the measurements of the tests and the docs made with the sample model in `vrf_ac` are taken again.
- **2. Check 2 with the HVAC system on in a part of the previous timestep.** Context: the EMS sensors of the coils read
  their last system timestep, and check 2 takes the HVAC system as on where the outputs of the previous timestep are
  not 0, so a window opened after a timestep in which a coil worked in a part of it would be a false mismatch; none in a
  year of the sample model in mixed mode (2026-11-18). Decision: check 2 stays as it is (exact, the decision of
  2026-11-13), with a note in its docs; accepting both states wherever the coils worked would hide a window opened with
  the HVAC system on. The entry of `TODO.md` is closed.
- **3. The static setpoints of IND IMAC.** Context: the line 0.078·T + 23.25 with ±1.5 K (90 %) is that of the
  National Building Code of India 2016; ±2.72 K (80 %) is that of the text of Dhaka & Mathur (2017), whose Table 7
  contradicts it, and ±2.11 K (85 %) the mean of both; the code does not apply its equations below running means of
  15 °C. Decision: the setpoints do not change (documented in section 4.2 since 2026-11-18): the bands are those that
  accim has always had, and limiting the line at 15 °C would change the results of comfort standards 7 to 11 without
  a source that says what to do below it.
- **4. `AddAccis` with comfort standard 24.** Context: `apply_sun2026_setpoints(..., ems_fallback=True)` gives a model
  of comfort standard 24 the fallback of the EMS; `AddAccis` still raises a `ValueError` with comfort standard 24, and
  writing it would change its arguments and output IDFs, and need a comfort temperature and applicability limits for
  the zones. Decision: two steps (another comfort standard with `AddAccis`, then `apply_sun2026_setpoints`), until the
  validation study of F3 needs comfort standard 24 in parametric studies; the entry of `TODO.md` stays for then.

## 2026-11-18 — The static setpoints of IND IMAC checked in the National Building Code of India 2016

- **Status**: done (Claude Code, in the autonomous session of 2026-11-18; the P2 entry of `TODO.md`): a check, with no
  change of the setpoints. What it leaves for the author is the question of the same day of [[questions.md]].
- **Context**: comfort modes 0 and 1 of comfort standards 7 to 10 (and comfort mode 1 of 11, IND Dhaka, out of its
  applicability limits) take as static setpoints the line 0.078·T + 23.25, ±1.5 K (category 90), ±2.11 K (85: comfort
  standards 7 and 8 only, the others have categories 80 and 90) and ±2.72 K (80), with `PMOT`; on 2026-11-12 the line
  was **[not verified in the codes]** (the "What was checked" of the entry of 2026-11-12, below). The National Building Code of India 2016 is in
  the library of the author since 2026-11-09 (`Bureau of Indian Standards_2016_National Building Code of India Volume
  2.pdf`).
- **What was checked** (**[verified]** in the source, **[inferred]**):
  - The code **[verified]**: Volume 2, Part 8 (Building Services), Section 3 (Air Conditioning, Heating and Mechanical
    Ventilation), 6.2 (Design of Indoor Conditions as per Adaptive Thermal Comfort Model), c) the air-conditioned
    buildings, 1) the approach of the air temperature: the neutral operative temperature is 0.078·Tout + 23.25, with
    Tout the 30-day outdoor running mean air temperature, and the 90 % acceptability range is ±1.5 °C (pages 333 and
    334 of the PDF). It gives no range of 85 % or 80 %; it says that its equations are not applicable with outdoor
    running means below 15 °C; and it has an approach of the SET (0.014·Tout + 24.53, ±1.0 °C for 90 %) and the models
    of the naturally ventilated (0.54·Tout + 12.83, ±2.38 °C) and mixed-mode buildings (0.28·Tout + 17.87, ±3.46 °C).
  - The paper **[verified]**: the line is equation 3 of Dhaka & Mathur (2017), Building and Environment 112, 296-307,
    doi:10.1016/j.buildenv.2016.11.035 (air-conditioned buildings of the composite climate of India, outdoor
    temperatures of 25 to 44 °C, R² = 0.03). Its text gives 1.47 and 2.72 °C as the mean half-widths (range/2) of the
    90 % and 80 % acceptability limits (the text before its Table 7, page 10 of the PDF), but its Table 7 and the
    bandwidths of its text give bands 1.46 and 2.72 °C wide (upper minus lower limit), that is ±0.73 and ±1.36 °C: the
    paper contradicts itself (found by the review of 2026-11-18). The code took ±1.5 °C, the reading of the text.
  - accim **[inferred]**: ±1.5 K is the range of the code, ±2.72 K that of 80 % of the text of the paper, and ±2.11 K
    the mean of 1.5 and 2.72 (neither source gives 85 %); `PMOT`, the 30-day running mean of EnergyPlus, is the outdoor
    mean of the code.
- **Consequences**: section 4.2 of the detailed use cites the code and the paper, and so does a comment of
  `accim/sim/ems/setpoint_lines.py`; the setpoints do not change. Open for the author: the range of 85 %, and the
  running means below 15 °C, with which accim applies the line ([[questions.md]]).

## 2026-11-18 — C2: the worst week, month or year of Table E.1 as a constraint, with a reader of besos

- **Status**: accepted on 2026-11-19 by the delegation of the author (the entry of that day, above); taken by Claude
  Code in the autonomous session of 2026-11-18 ("continua con todas las tareas que puedas; trabaja de forma autónoma";
  the P2 entry C2 of `TODO.md`).
- **Context**: `deviation_constraint_bound` gives the bound of the yearly criterion of CEN/TR 16798-2:2019, Annex E,
  Table E.1, with the occupied hours of a first simulation. The weekly and monthly criteria compare the hours outside
  the range of each week or month with its own occupied hours, two outputs that a reducer of besos (one output) does
  not get together. The entry proposed an EMS counter of the hours outside minus the deviation, or a reducer with the
  occupied hours of each period as data.
- **Decision**:
  1. A reader of besos, `WorstPeriodDeviation` (a `VariableReader`), for the constraints of `set_problem`: besos calls
     each constraint with all the results of the evaluation, so the reader reads the hours outside the range and the
     occupied hours of the evaluation itself and returns the largest excess over the periods, in hours (bound
     `'<=0'`; the violation is the hours beyond the deviation in the worst period). Neither EMS code (the output IDFs
     and the level of the deviation would be in the model) nor a first simulation is needed.
  2. The weeks are the calendar weeks, from Monday to Sunday (as ISO 8601), from the day type of EnergyPlus of each
     day (*Site Day Type Index*, at daily frequency, which the reader adds); the months, the calendar months (the
     monthly outputs of EnergyPlus); 'yearly', the run period.
  3. Each period is measured against its own occupied hours, also the weeks and months that the run period does not
     cover whole, at its beginning or its end (a percentage of fewer hours); they are not left out.
  4. The rows of the run period are those after the rows of the sizing periods (EnergyPlus simulates them first: a day
     for each `SizingPeriod:DesignDay`, as `accim.sim.results_size` counts them), as many as the days or months of the
     one `RunPeriod` of the model (a `ValueError` with none or several), with a year that is not a leap year if it has
     none, and with or without its days 29 February (EnergyPlus skips them with the weather files without them, and
     goes on with the days of the week); other rows raise a `ValueError` rather than give a wrong value. (The first
     version took the last rows of the outputs, counting 29 February: the review of 2026-11-18 found it.)
  5. The building is the sum of the zones of the long-term discomfort (their hours outside, the output
     `..._Building`, and their occupied hours), as for the yearly bound.
  6. `period_deviations` and `calendar_weeks` (`accim.data.postprocessing.long_term_discomfort`) give the same
     deviations after the simulations.
  7. The reader keeps the state of the model with which it is set up, so each evaluator of the parametric module gets
     its own copy of it (`set_evaluator`), and sets up those of the `add_outputs` too, which besos does not;
     `run_parametric_simulation`, whose workers rebuild the readers from their specs, raises a `ValueError` with it.
- **Consequences**: no output IDF changes; the reader adds Output:Variable objects to the model of the evaluator (as
  every reader of besos). Tested against `deviation_check` with the hourly outputs of evaluations of besos (EnergyPlus
  25.1, the sample model from Thursday 20 June to Saturday 10 August with its four design days: weeks 25 to 32,
  three months, the run period; and from 23 February to 7 March 2004 over the day skipped), and in
  `run_optimisation`, also as an `add_output`.

## 2026-11-18 — The fallback of the EMS of comfort standard 24: a relaxed estimate of the setpoints, in `apply_sun2026_setpoints`

- **Status**: accepted on 2026-11-19 by the delegation of the author (the entry of that day, above, which also decided
  that `AddAccis` does not write comfort standard 24 yet); taken by Claude Code in the autonomous session of
  2026-11-18 ("continua con todas las tareas que puedas; trabaja de forma autónoma"; the P2 entry of `TODO.md` of task
  F1, way (a) of proposal A6 of v03).
- **Context**: comfort standard 24 (task F1) is a hook of the backend of the Python API; without it (the EMS backend),
  the model had the setpoints of the comfort standard of its zones, so `run_ep` refused it (finding A4 of the
  self-audit of 2026-11-11). v03 A6a proposes an Erl loop on the SET of the previous timestep that EnergyPlus
  calculates (the Pierce model): `T_sp = T_sp_prev + k·(SET_target − SET_prev)`, saturated, `k ≈ 0.8`.
- **Decision**:
  1. An option of `apply_sun2026_setpoints`, `ems_fallback` (False by default), not EMS code of `AddAccis`: the model is
     still generated with another comfort standard (its zones keep the comfort temperature and the applicability limits
     of that comfort standard), and `AddAccis` still raises a `ValueError` with comfort standard 24, whose message now
     points to `ems_fallback`.
  2. The feedback runs only where no hook ran in the timestep (`HookSetpoints_<zone>` is 0), right before
     `ApplyHookSetpoints_<zone>`: with the hook, the results are those of the model without the fallback, exactly. The
     hooks of the SET set the flag to −1 in the timesteps in which they give a zone no setpoints, and the feedback
     skips the timesteps with an activity level of 0 or less too, as the hook (both since the review of 2026-11-18,
     which found the feedback running in those timesteps). `run_ep` and the backend of the API take the zones with the
     feedback as zones that do not need a hook.
  3. Each setpoint moves a fraction `Relaxation` (0.5) of the way to an estimate, the operative temperature whose SET
     would be the setpoint of the SET if the SET grew by `Slope` (1.0) K per K of operative temperature, from the SET
     and the operative temperature of the zone of the previous timestep, instead of a gain on the setpoint of the
     previous timestep. Measured with pythermalcomfort, the growth s of the SET per K of operative temperature is 0.66
     to 4.0 K/K (1.27 in the median): the loop of the proposal does not converge where k·s > 2 (above s = 2.5 with
     k = 0.8) and, an integrator of the error of the SET, it drifts while the zone floats between the setpoints; the
     estimates do not depend on the setpoints, so they do not drift, and the error of the setpoint at which the
     thermostat holds the zone is multiplied by 1 − Relaxation·s/Slope in each timestep (it converges where s < 4 with
     the defaults, without overshoot where s < 2). A first version, a gain of 0.5 on the estimate itself, put the
     setpoint far from the zone at half its distance (4.2 K above the heating setpoints of the hook in a week of July).
     `ems_relaxation` (greater than 0, at most 1) and `ems_slope` (greater than 0) change them.
  4. It needs `tr_mode='zone'` (the SET of EnergyPlus is that of the conditions of the zone) and no `air_speed_heating`
     (the Pierce model takes the air velocity schedule of the People objects for both setpoints): `ValueError`
     otherwise, before the model changes.
- **Consequences**: the setpoints of the fallback follow those of the hook with a delay of one timestep, with the SET
  of the Pierce model of EnergyPlus (about 0.05 to 0.13 K above that of pythermalcomfort near 1 met, more at higher
  activity levels), and the setpoint far from the zone is an extrapolation. Measured with EnergyPlus 25.1 (the model
  of the measurement of section 4.9.3: the sample model in Seville with a minimum heating setpoint of 18 °C in
  Block1:Zone1, a week of July and one of January, against the setpoints of the hook without the tolerance): the
  cooling setpoints +0.00 and +0.02 K on average in July and −0.88 and −0.87 K in January, the heating setpoints +0.41
  and +0.42 K in July and +2.2 K in January in the zone without the minimum, the operative temperatures of the zones
  0.29 and 0.23 K and 0.05 and 0.07 K below those of the hook, and the occupied hours within the band 33.5 and 35.5 h
  against 27.8 and 34.3 h in July, and 60 and 53.5 h against 60 and 56.0 h in January (`DEVLOG.md`, section 4.9.3 of
  the detailed use; measured again after the review of 2026-11-18, the first measurement having used another model).

## 2026-11-18 — accim keeps all the digits of the numbers of the models that it writes

- **Status**: accepted (the author, on 2026-11-18, answering the question of [[questions.md]] of the same day with
  option (b), the recommendation of Claude Code: "Sí, hazlo"; "que `AddAccis` y el módulo paramétrico conserven todos
  los dígitos").
- **Context**: eppy converts the numbers of the fields to floats when it reads a model and writes those wider than 18
  characters with 7 significant digits. After the entry below, the copies that the runners simulate kept the text of
  the files, but `AddAccis` wrote its output IDFs from the text of each model read again by eppy, so four coefficients
  of the curves of the indoor units of the VRF systems of accim had 7 significant digits there, and all of them in the
  models of `add_accis_to_idf`: the results differed in their last digits by the function that made the model. While
  doing it, the input models turned out to have such numbers too: the sample model (`2.23467901234568E-07` and
  `1.85773456790123E-07`) and the office models of OpenStudio (`0.00299999999999999`, `0.00319999999999998` and
  `4.03777256956784e-06`, which the output IDFs had as `0.003`, `0.0032` and `4.037773e-06`).
- **Decision**:
  1. `AddAccis` writes the text of each model and its output IDFs in `accim.sim.accis.numbers_with_all_digits()` (eppy
     writes the floats as Python writes them, `scientificnotation` doing nothing), and reads the text of each model
     again in `numbers_as_text(only_wide=True)`: the numbers that eppy would write with fewer digits keep their text
     (those of accim, such as the coefficients of the curves, as accim writes them, and those of the input model as
     Python writes them), and the others are converted, as before, so the code that changes the model for each output
     IDF reads its fields as before.
  2. The parametric module writes its backups in `numbers_with_all_digits()`, its workers read them in
     `numbers_as_text(only_wide=True)`, and besos writes the copies that it simulates in `numbers_with_all_digits()`
     (`run_building` patched, as `run_energyplus` was: `_ensure_run_building_writes_all_digits` in the workers,
     `_patched_eval_func` and `set_evaluator`); so do its test simulations of the outputs.
  3. The same for the other files of models that accim writes, the numbers of the model in
     `numbers_with_all_digits()`: the IDFs of the setpoints based on the PMV of the graphical user interface, and those
     of `accim.utils.editing` (`modify_timesteps_path`, `set_occupancy_to_always_path` and the operative temperature
     of the thermostats with a path) and `accim.sim.chile_funcs`. The functions of `accim.sim.schedule_files` with the
     path of an IDF file read it in `numbers_as_text()`, since they change only the paths.
  4. A model saved by the user with eppy (`idf.save()`, after `add_accis_to_idf` or `modify_accis`) has those numbers
     with 7 digits, as eppy writes them: the user can save it in `numbers_with_all_digits()` (section 4.9 of the
     detailed use).
- **Consequences**: the output IDFs of `AddAccis` give the results of the models of `add_accis_to_idf` with the same
  arguments, digit by digit (measured with EnergyPlus 25.1 on 2026-11-18, a test). The golden master was written again
  on purpose: 18 of its files change, and only in those numbers, which keep their digits (the four coefficients of the
  curves, 407 times each, and the numbers of the input models above, from 7 to 388 times each); the number of lines
  does not change. The results of the output IDFs change in their last digits. The text of the numbers of the input
  models that were wider than 18 characters becomes that of Python (`2.23467901234568e-07` for `2.23467901234568E-07`),
  the same number.

## 2026-11-18 — The copies of the models that the runners simulate keep the text of the numbers of the IDF

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, for the author, in the P2 entry of `TODO.md` of 2026-11-12 on the difference between the EMS and API backends
  with the models of `add_accis_to_idf`, which the author asked to take on 2026-11-18: "Continua con eso").
- **Context**: measured on 2026-11-18 with EnergyPlus 25.1, the model of the test of A24 (two days of July, the design
  days and the warm-up days reported, all the outputs in an SQLite file, with all their digits). The EMS outputs, the
  values of the four actuators at every reported timestep and the sizes of the components were identical, and the
  values that the controller gave the actuators were those of the trace of the EMS (EDD, `Verbose`) at every call; the
  EMS made 15 more calls, those of the kick-off of the simulation, in which EnergyPlus does not call the callbacks of
  the API, but the results of the API did not change when its actuators were set to the values of the EMS before
  that kick-off, nor when they were released. The first difference was in the cooling coil of the indoor unit of
  one zone at the first timestep of the warm-up of the first design day, and each backend gave the same results twice,
  as did the EMS run by `energyplus.exe` and by the library of the API. The cause was the copy: both backends simulate
  a copy that eppy writes of the model that it has read, and eppy writes the numbers wider than 18 characters with 7
  significant digits (`'%e'`, in `eppy.bunch_subclass.EpBunch.__repr__`, since "E+ cannot read wide numbers"), four
  coefficients of the curves of the indoor units of the VRF systems of accim (`-0.000010819418650677` became
  `-1.081942e-05`). The copy simulated with the EMS gave the results of the API (all the 513 216 values), and
  `run_ep(backend='ems')` gave them too: the tests compared EnergyPlus with the IDF and the backend of the API, so the
  difference looked like one between the backends (and, in the models of the setpoints based on the PMV, which have
  the same curves, like rounding errors of the thermal comfort thermostats, `docs` 4.9 until now).
- **Decision**:
  1. The runners read the models whose copies they simulate in `accim.sim.accis.numbers_as_text()`, a context in which
     eppy does not convert the numbers of the fields (its `convertallfields` does nothing), so the copies have the text
     of the numbers of the IDF: `run_ep` with the EMS backend (`IDF(idf, epw)`, before `runIDFs`) and
     `accim.sim.energyplus_api.run_simulation` (`load_idf`, before `prepare_for_api`). Measured: the results of both
     backends and of EnergyPlus with the IDF are identical, digit by digit, also in the warm-up days, and the tests of
     both backends with the models of `add_accis_to_idf`, of the setpoints of the PMV, aPMV and ePMV and of Method C
     compare all their outputs exactly instead of within 1e-6.
  2. Not chosen: making eppy write the numbers with all their digits (its `scientificnotation` doing nothing), which
     gave identical results with this model, since EnergyPlus does not read every number as the nearest float
     (measured with EnergyPlus 9.4, 9.6, 25.1 and 25.2: 11 of 31 numbers wider than 18 characters, as Python writes
     them, one bit away, and `1.7976931348623157e+308` infinite), so a number written in another text than that of the
     IDF (the shortest of Python) can be another number for EnergyPlus.
  3. The controller of the API does not change: it gave the actuators the values of the EMS.
  4. `AddAccis`, whose output IDFs have those coefficients with 7 digits, and the parametric module, whose copies
     would too, do not change: a question for the author ([[questions.md]], 2026-11-18), answered the same day (the
     entry above: they keep all the digits).
- **Consequences**: the results of `run_ep` (both backends) with the models that have numbers wider than 18
  characters change in their last digits: they are those of EnergyPlus with the IDF itself. Those of the output IDFs of
  `AddAccis`, which eppy has already written, do not change, nor does the golden master. The models of the copies
  have their numbers as text, which the runners do not need as numbers (they change only their EMS objects and the
  paths of the `Schedule:File` objects). With a version of eppy without `convertallfields`, the context does nothing,
  and the exact tests of the backends would fail.

## 2026-11-18 — The paths of the `Schedule:File` objects relative to the folder of the model

- **Status**: accepted (the author, on 2026-11-18, answering "Sí, sigue" to the design that Claude Code proposed at the
  end of the previous task: "Mi idea es una función que convierta las rutas a relativas (desactivada por defecto, sin
  tocar `AddAccis`), y que el módulo paramétrico las vuelva absolutas al cargar los modelos"). It implements the
  pending option of decision 7 of the review of accim 1.2.0 (the verdicts of 2026-11-11, "an optional relative mode in
  the future"), the P2 entry of `TODO.md`.
- **Context**: accim gives the `Schedule:File` objects of T0 of `'te_ref_nl'` (H2) and of the functions of the
  clothing insulation (H6) the absolute paths of their CSV files (option (i) of the entry of 2026-11-10 "H2: where the
  CSV file of T0 of te_ref_nl is written"), so a model moved to another folder or computer does not find them.
  Measured with EnergyPlus 25.1 on 2026-11-18, with a model of two days whose `Schedule:File` object had a relative
  path, moved with its CSV file: EnergyPlus, run from another current folder, found the file next to the IDF file, and
  a file with the same path in the current folder was read instead (the current folder first, then that of the IDF
  file); `run_ep` stopped with the severe error `Schedule:File="PROBE", File Name: "probe.csv" not found` with both
  backends, even in the folder of the model and its file, since eppy simulates the copy `multi_runs/idf_<n>/in.idf`
  from a temporary current folder and the API backend the copy `in.idf` of a temporary folder; and the parametric
  module too (besos simulates in a folder of its own, `~/.besos_*`: a `CalledProcessError`).
- **Decision**:
  1. accim keeps writing the absolute paths, so the output IDFs do not change. On request,
     `accim.sim.schedule_files.relative_schedule_files(idf, folder=None)` gives the objects whose files are in the
     folder of the model or in its subfolders the paths relative to it, with `/` between the folders (EnergyPlus 25.1
     read them on Windows); the others keep their absolute paths, with a warning. It takes a model of eppy (changed
     in place) or the path of an IDF file (read with `load_idf` and saved again if a path changes). `AddAccis` and
     `modify_accis` get no argument for it.
  2. `absolute_schedule_files(idf, folders=None)` gives the objects with relative paths the absolute paths of their
     files, looked for in the current folder and then in that of the model, as EnergyPlus does, or in the folders
     given; the paths of files not found do not change (EnergyPlus reports them). `run_ep`, with both backends, and
     `accim.sim.energyplus_api.run_simulation` call it on the copies that they simulate (the IDF files keep their
     relative paths; the API backend looks in the current folder and in that of the IDF), the parametric module on
     the models that it gets (`SimulationBase.__init__`), and `identify_variable_key_pattern` on the model that it
     loads and simulates.
- **Consequences**: the models whose `Schedule:File` objects have relative paths, those of `relative_schedule_files`
  and any other, run with `run_ep` and the parametric module. Other tools that simulate a copy of the model in another
  folder (besos' `EvaluatorEP` and `run_building`, and `print_available_outputs_mod` of accim, which runs
  `run_building` with the model it gets and is left as it was, so as not to change that model) need
  `absolute_schedule_files` first: section 4.6.2 of the detailed use. The models that the parametric module gets are
  changed (as they are when it adds the ACCIS to them), so a model saved from it has the absolute paths.
  `modify_accis(..., epw=...)` writes the absolute path of the file of T0 again.
- **Alternatives considered**: (a) an argument of `AddAccis` and `modify_accis`: one more argument in their long
  signatures (and in the GUI) for a step that is only needed to move the models, which the function also does for the
  models of `set_pmv_input_parameters` and any other; (b) relative paths by default: the output IDFs would change,
  and the tools that simulate copies in other folders (besos) would stop finding the files; (c) the runners keep the
  relative paths: EnergyPlus does not find the files from the folders of the copies.

## 2026-11-18 — The range of the setpoints of comfort standard 24 with the mean radiant temperature of the zones

- **Status**: accepted (the author, on 2026-11-18, answering the question of 2026-11-17 of [[questions.md]] with
  option (c), the recommendation of Claude Code: "vamos a aplicar temperature_range a la consigna del termostato (la
  temperatura operativa)"). It changes how the range of the bisection of F1 ("Bisección en [10, 40] °C", decided on
  2026-11-10) applies with `tr_mode='zone'`, not the range itself.
- **Context**: with `tr_mode='zone'`, the default of comfort standard 24 (decision 4 of 2026-11-10), the unknown of
  the bisection of the hooks of the SET is the air temperature, with the mean radiant temperature of the zone, and
  the thermostat gets (air + MRT)/2. Until this decision, `temperature_range` (10 to 40 °C) was the range of that air
  temperature. The outputs of task A6 (`SETsaturated_<zone>`, 2026-11-17) showed that, in the weeks of the EnergyPlus
  tests of the sample model in Seville (8–14 January and 15–21 July, EnergyPlus 25.1; 1.06 met, 1.0 clo in winter and
  0.5 clo in summer, 0.137 m/s), the air temperature whose SET is the heating setpoint of the SET (19.09 °C) was at its
  lower limit in all the timesteps of January and in 62–64 % of those of July: the mean radiant temperature of the
  zones was high (25 and 29 °C on average, 1.2 and 3.6 K above the air temperature), and the heating setpoint was
  (10 + MRT)/2, above that of the causal SET model.
- **Decision**:
  1. `temperature_range` is the range of the setpoints that the hooks of the SET give to the thermostats of the ACCIS
     (the operative temperatures), with both values of `tr_mode`. With `tr_mode='zone'`, the unknown of the bisection
     is still the air temperature (decision 4 of 2026-11-10), from 2·low − MRT to 2·high − MRT (−5 to 55 °C with 10
     to 40 °C and a mean radiant temperature of 25 °C), so that (air + MRT)/2 is within `temperature_range`;
     `tolerance_k` is still the width of the interval of the air temperature. The default range stays 10 to 40 °C,
     and nothing changes with `tr_mode='equal_air'`.
  2. The setpoints at a limit are the limits of `temperature_range` themselves (an air temperature at a limit of its
     range gives the limit, not its mean with the mean radiant temperature, which can be a rounding error away from
     it), and `SETsaturated_<zone>`, `saturated_hours` and the warning of the hooks report the setpoints of the
     thermostats at a limit with both values of `tr_mode`: `SetSetpointHook.saturated()` takes the setpoints of
     `operative_temperatures()` (it took the temperatures of `inverted_temperatures()`, the air temperatures with
     `'zone'`).
  3. The hooks calculate the SET without the limits of the inputs of pythermalcomfort (`limit_inputs=False`, as
     before), so the air temperatures out of 10 to 40 °C are calculated. Measured on 2026-11-18 (pythermalcomfort
     4.8.1), the SET is finite over the whole range of the air temperatures with mean radiant temperatures of −10 to
     60 °C (9000 combinations of 0 to 100 % of relative humidity, 0.05 to 2 m/s, 1 to 2 met, 0 to 1.5 clo and both
     postures), and it grows with the air temperature but for local dips of up to 0.014 K over 0.1 K of air at 1.0 and
     1.06 met (20 within 10 to 40 °C, which the bisection met before, and 33 out of it), much smaller than the
     tolerance of the bisection.
  4. Measured with EnergyPlus 25.1 in the two weeks of the tests (before → after): no setpoint at a limit of the
     range (before, 168 of the 168 hours of January and 104.5 and 108.3 of those of July); the air temperature of the
     heating setpoint is below 10 °C in all the timesteps of January (5.1 and 5.2 °C on average, −1.7 °C at least) and
     in 62–64 % of those of July. The heating setpoints (without the tolerance, after the minimum of 18 °C of
     Block1:Zone1) go from 17.49 to 15.04 °C on average in January in Block1:Zone2 (from 18.29 to 14.77 °C in its
     occupied hours) and from 18.31 to 18.00 °C in Block1:Zone1, on its minimum; and in July from 19.80 to 18.81 °C
     in both zones (from 20.32 and 20.18 to 18.55 and 18.61 °C in the occupied hours). The cooling setpoints change by
     0.01 K at most on average. The zones stay far above the heating setpoints in those weeks (their operative
     temperature does not go below 22.6 °C in January), so their temperatures hardly change (0.02 K at most on
     average): the SET of the hook against that of the Pierce model changes only in the maximums of January (0.187
     and 0.204 K → 0.190 and 0.205 K), the occupied hours within the causal band are 60 and 56.0 in January (60 and
     58.2 before; Block1:Zone2 is above the band, near its upper limit, in the rest) and the same in July (27.8 and
     34.3), and the cooling coils give 912.7 and 1019.5 kWh in January (912.4 and 1022.6 before) and 1044.7 and
     1179.1 kWh in July (1044.6 and 1179.6). The heating coils of the VRF system of the sample model, which work a
     few hours at night and in the morning with the zones above 22 °C (not investigated), give 14.5 kWh in January
     instead of 5.0, all of them in Block1:Zone1, and none in July.
- **Consequences**: the setpoints of comfort standard 24 with `tr_mode='zone'` are those of the causal SET model
  wherever they are within 10 to 40 °C; its heating setpoints are lower where the zones are warm, which the minimum
  heating setpoint of B5 bounds (18 °C in the validation study of F3) and the hook warns of (below 18 °C, in the zones
  without a minimum). The try-runs of the validation study of F3 of 2026-11-12 and 2026-11-13, and the measurements
  of the limiter of 2026-11-13, were made with the range of before; the simulations of the study are made with this
  one (`TODO.md`). The tests (`tests/core/test_comfort_hooks.py`, `tests/core/test_sun2026_set.py`), sections 4.9.2
  and 4.9.3 of the detailed use and `CHANGELOG.md` follow it. [[questions.md]] has no open question.

## 2026-11-17 — E4 with the jar of the Future Weather Generator: the Java engine of `morph_epws`, the Java of the tool and the How-to notebook

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); provisional until then (Claude
  Code, the models Claude Fable 5.2 and Claude Opus 5.5, for the author, who downloaded the jar of FWG CMIP6 Global
  5.3.0 and said so on 2026-11-17, for the entries of E4 of `TODO.md` that waited for it). Points 1 and 2 follow the
  decision of the author of 2026-11-10 (v04 §6.7): the command line of pyfwg is the reference of that of the Java
  engine of accim
- **Context**: measured on 2026-11-17 on the server. The jar is FWG CMIP6 Global 5.3.0, with the FWG Engine 1.2.0 (its
  manifest), 23 climate models, the scenarios SSP1-2.6 to SSP5-8.5 and the years 2050 and 2080; the class file version
  of its classes is 61, that of Java 17. The Java of the PATH of the server is 1.8.0_481, with which the tool stops
  with an `UnsupportedClassVersionError`; a Java 17.0.4 and a Java 25 of other programs of the server run it (the PATH
  of the process was set for the checks; nothing was installed). pyfwg 0.4.0, the latest version in PyPI and the one
  installed, runs it: `morph_epws(engine='pyfwg')` gave the eight future EPW files of `Seville_Present.epw` in 5.8
  minutes with the 20 models of `DEFAULT_GCMS`, without warnings or errors of the tool. With `engine='java'`, the
  default, the tool rejected the 8 positional arguments of accim ("Unknown or malformed option", "Baseline EPW is
  required (-epw=<path>)"): `morph_epws` could not morph an EPW file with the current tool.
- **Decision**:
  1. `engine='java'` runs the command line of the FWG Engine for the jars whose manifest has its version
     (`FWG-Engine-Version`): the one that pyfwg 0.4.0 builds with the options of `morph_epws`
     (`_build_command_engine`), with the weather files in the folder `weather` of the folder of the EPW file (the
     layout ORGANIZED of the tool). So the default call works with the tool that is downloaded today, without an
     optional package. A test compares both command lines with the jar, and another one the files of both engines:
     the same, byte by byte (two climate models).
  2. The other jars keep the 8 positional arguments of before. The command lines of the versions 3 and 4 (12
     positional arguments, and keys and values, in pyfwg) are not built: without their jars nothing could be checked,
     and pyfwg runs them. The documentation and the error of `morph_epws` say to use `engine='pyfwg'` for them, and
     `TODO.md` has an entry. The version of those jars is not looked for in their file names, as pyfwg does: accim
     would not know what to do with it.
  3. The Java of the PATH is checked against the class file version of the main class of the jar, before any file
     is moved, with both engines. A jar that cannot be read and a Java that does not say its version are not checked
     (the tool tells). `morph_epws` has no argument for the path of Java: pyfwg runs `java` from the PATH, and the
     PATH of the process can be set before the call, which the documentation shows.
  4. `DEFAULT_GCMS` stays: the 20 models of the versions that accim used before, though the version 5.3.0 has 23
     (also `CNRM_CM6_1`, `EC_Earth3_Veg_LR` and `GFDL_ESM4`). The default ensemble of accim does not change with the
     version of the tool, and the documentation says which models are left out. Whether the default should be the
     models of the tool of the jar is for the author.
  5. With the FWG Engine, `fwg_options_interpolation_method_id` takes the identifiers of pyfwg (0, the inverse
     distance weighting, the default of the tool, to 6) or their names. Its documentation said that 0 was the
     bilinear interpolation, which is so in the versions that accim used before.
  6. The How-to notebook of v03 (E4) is `using_morph_epws`, in `jupyter_notebooks/future_weather_files`: the weather
     file of Seville, the default engine and models, a naturally ventilated model (`hvac_mode=[1]`, EN 16798-1,
     category II), whose long-term discomfort shows the effect of each scenario, and `Table(long_term_indicators=
     True)`. The path of the jar is that of the environment variable `ACCIM_FWG_JAR`, or a generic one, so that the
     notebook of the documentation has no path of this computer.
  7. The tests that run the tool are skipped unless `ACCIM_FWG_JAR` has the path of the jar and the Java of the PATH
     is the one that it needs: on the server, they run with a later Java first in the PATH of the process.
- **Consequences**: the two entries of E4 of `TODO.md` that waited for the jar are done, and none is blocked. The
  future weather files of the validation study of F3 can be made. The server keeps its Java 8 in the PATH: to use
  the tool there without setting the PATH in each session, the author installs a Java 17 or later.

## 2026-11-13 — The validation study of F3: the fans that the occupants control, and the limiter of the drift with the setpoints of a hook

- **Status**: accepted by the author on 2026-12-13 as their position (the verdicts of that day, above); provisional
  until then (Claude Code, the model Claude Fable 5.2, for the author, who asked on 2026-11-13 for the question of
  [[questions.md]] of 2026-11-12 to be resolved, and had delegated the open decisions of the review of 1.2.0). They
  are choices of the design of the validation study, to be agreed with the authors of the models (the entry of the
  message to Ruiji Sun of `TODO.md`); the defaults of accim do not change
- **Context**: the try-runs of `tools/indoor_adaptation_study.py` (2026-11-12, the weeks of 8–14 January and 15–21
  July of the sample model in Seville) showed two things of cases (iv) and (v). (1) The hook of comfort standard 24
  converts both limits of the causal band with the air speed of the People objects (decision 5 of the author of
  2026-11-10), so the fans of case (iv) raised the heating setpoint too (with 1.2 m/s, from about 19 °C to
  25.0–26.7 °C in their hours), and the heating coils worked. (2) The limiter of the drift (`drift_mode='rate'`,
  decision 13 of session 3) limits every timestep, so with fans in the occupied hours only it held the setpoints of
  those hours all day: with 1.2 m/s and 0.25 K/day, 343.6 instead of 10.6 kWh of the heating coils and 1549.6 instead
  of 2043.7 kWh of the cooling coils in the week of July.
- **Decision**:
  1. The fans of case (iv) are fans that the occupants control, who have them only when they need them (option (b)
     of point 1 of the question, as an option of the hooks of the SET): `air_speed_heating` of `SetSetpointHook`,
     `Sun2026SetpointHook`, `apply_set_setpoints` and `apply_sun2026_setpoints`. With it, the air speed of the hook
     (that of the People objects, in comfort standard 24) is the one that the occupants can have: the cooling
     setpoint is inverted with it, and the heating setpoint with `air_speed_heating` (0.1 m/s in the study; the lower
     of both in the timesteps in which the air speed is below it). It is `None` by default: decision 5 stands (the
     air speed of the fans is still that of the air velocity schedule of the People objects, and the hook has no air
     speed of the fans of its own), and nothing changes without it.
  2. The SET of the zones follows the same occupants: with `air_speed_heating`, it is the SET without the fans while
     it is not above the cooling setpoint of the SET, and the SET with them when it is, in the outputs of the hook
     (`SET_<zone>`, `TSV_causal_<zone>` and `HoursInCausalBand_<zone>`), in `set_of_results` and in
     `table_indicators(pythermalcomfort_set={..., 'air_speed_heating': 0.1})`, whose threshold is the upper limit of
     the causal band. Otherwise a zone at 22 °C with fans of 1.2 m/s in its schedule has a SET of 16.7 °C, below the
     band, while its occupants would have the fans off (21.1 °C; 1.1 met, 0.5 clo, 50 %). The SET of the Pierce
     model of EnergyPlus cannot follow them: it has the air speed of the schedule in every hour, so in the cases with
     fans its indicators are not those of such occupants (the reference SET is that of pythermalcomfort: decision
     12 of 2026-11-12).
  3. Option (c) of the question (fans that run above an operative temperature, with an EMS program for the air
     velocity schedule) is not taken: alone it does not remove the heating (the question), and with the heating
     setpoint of still air the cooling setpoint has to be that of the fans also while they are off, or the
     thermostat would cool at the temperature at which the fans would start (reasoned, not simulated). EN 16798-1
     (B.2.3 and Table B.4: 1.2, 1.8 and 2.2 K for 0.6, 0.9 and 1.2 m/s, in the summer comfort conditions with
     operative temperatures above 25 °C, only if the air speed is under personal control) corrects the warm side
     only, as this option does **[verified: UNE-EN 16798-1:2020, p. 54]**.
  4. The limiter stays as it is (option (a) of point 2). Limiting the occupied timesteps only (b) leaves a step at
     the beginning and at the end of the occupied hours while the limiter is active, which is worse for the
     adaptive setpoints, the main use of the limiter; limiting the daily mean and keeping the profile of the day
     (c) needs the mean of a day that has not ended, or the setpoints of each time of the day before (in Erl,
     without TrendVariable objects, a variable for each time of the day and setpoint of each zone): a change of F2
     for its authors, recorded in `TODO.md`; and the cases of the causal SET model stay in case (v) of the script
     (d), for the author to decide with the results.
  5. The study removes the cause that it can: the air speed of the fans is that of all the hours of the cooling
     season (it was that of the occupied hours of the weekdays: the decision of 2026-11-12). The schedule says the
     air speed that the occupants can have, and the setpoints of the unoccupied hours are those that the system
     would hold for them, as in the other cases, none of which has a setback. `--fan-hours` gives the hours, as
     before, and `--air-speed-heating -1` the hook without the option.
  6. Measured with both (the week of 15–21 July, EnergyPlus 25.1; before, in brackets). The heating coils do not
     work in any case with fans, with and without the limiter (without it, 1.4 and 10.6 kWh with 0.9 and 1.2 m/s;
     with it, 0.5 to 343.6 kWh). The cooling coils give 1546.4, 1413.8 and 1341.2 kWh with 0.6, 0.9 and 1.2 m/s
     (2082.0, 2058.8 and 2043.7: the unoccupied hours had no fans), and 2374.9 kWh without fans (the same). With
     the limiter at 0.25, 0.5 and 1.0 K/day: 1583.6, 1549.1 and 1528.8 kWh with 0.6 m/s (+2.4, +0.2 and −1.1 %),
     1485.4, 1441.1 and 1401.9 with 0.9 m/s (+5.1, +1.9 and −0.8 %) and 1431.2, 1382.7 and 1334.1 with 1.2 m/s
     (+6.7, +3.1 and −0.5 %; before, −24.2, −25.0 and −23.6 %). The week of January does not change (no fans): 51.2
     kWh of the heating coils without the limiter, and 74.9 with 0.25 K/day.
  7. What is left, and is not decided here: the limiter still acts mostly within the day on the setpoints of the
     hook, which follow the mean radiant temperature, the humidity and the clothing. In that week of July (hourly
     means), the cooling setpoint changed by 0.2 to 0.9 K within the occupied hours of each day without fans and
     by 2.0 to 3.5 K with 1.2 m/s, and its daily mean by 0.16 to 0.25 K and by 0.02 to 1.35 K (0.6 on average)
     between days; the limiter changed a setpoint in 81.3, 70.2 and 25.2 of the 120 occupied hours without fans and
     in 85.8, 74.8 and 56.0 with 1.2 m/s. So the sensitivity of the savings to the rate of the drift is clean in the
     adaptive setpoints of case (ii), constant within the day, and that of the causal SET model mixes the drift
     between days with the profile of each day.
- **Consequences**: [[questions.md]] has no open question. The script, its docstring and sections 4.2.7, 4.7.6, 4.9.2
  and 4.9.3 of the detailed use follow these choices; `TODO.md` has them in the entries of the study and of the
  message to Ruiji Sun, and a new entry for a limiter of the setpoints of each time of the day. The results of the
  try-runs of 2026-11-12 with fans are not those of the script any more.

## 2026-11-13 — Checks 1 and 2 of the verification: check 1 apart, an exact check 2, and one implementation

- **Status**: accepted (the author, 2026-11-13: "Haz los checks 1 y 2", after the recommendation of Claude Code in the
  question of [[questions.md]] of that day: option (b) for check 1 and option (c) for check 2, with one implementation
  for the function and the class); the choices of the implementation (points 3 to 9), provisional until then (Claude
  Code, the model Claude Fable 5.2), were accepted by the author on 2026-12-13 (the verdicts of that day, above)
- **Context**: with the outputs of the zones and the windows with ':' found (the entry below), check 1 of
  `verify_accim_simulation` reported the hours in which the HVAC system of the sample model, on, does not hold its
  setpoint (6 to 77 of the 168 hours of each zone in a week of July), and check 2 reported 213 mismatches in a week
  in mixed mode that were not errors of the EMS: it compared the conditions of `SetWindowOperation_<window>` with the
  outputs of the same timestep, and with constants for the ventilation setpoint and the minimum outdoor temperature.
  `AccimSimulationVerifier` had other checks 1 and 2, with other criteria and identifiers.
- **Decision**:
  1. Check 1 is reported apart from the mismatches. Its timesteps (`Check1_Cooling` and `Check1_Heating`, with the
     criterion of the function: the system of the zone on and the zone beyond its setpoint by more than `tolerance`)
     tell of the HVAC system, so an empty result of `verify_accim_simulation` means that the EMS does what its
     programs say.
  2. Check 2 is written as checks 3 to 6 are: the opening factor of each window against that of its EMS programs
     (`SetMyVOF_<window>` and `SetWindowOperation_<window>`) with the values that they read, within
     `calculation_tolerance`, for the three HVAC modes. The function and the class run the same code.
  3. What the programs read was measured, not assumed (EnergyPlus 25.1, the sample model, 2026-11-13). The operative
     temperature of the zone and the coils of its VRF system (with the existing HVAC systems, the load to the
     setpoints of its thermostat) are those of the previous timestep; the outdoor air temperature and the wind speed
     of the zone, the occupants and the EMS variables (the cooling setpoint, the ventilation setpoint and the minimum
     outdoor temperature) are those of the timestep itself. With them the replica is exact (the largest difference,
     about 1e-15) in seven simulations: `hvac_mode` 2 with `ventilation_control` 0 and 2, `hvac_mode` 1 with 0 and
     1, the first of each with a maximum wind speed that is reached, and a model with an existing HVAC system
     (`ex_mm`). The programs themselves, run with the Erl interpreter of `accim.utils.ems_code`, give the same
     opening factor in 14 combinations (a test).
  4. The timesteps of check 1 are in the attribute `attrs['setpoints_not_met']` of the result (a table with its
     columns) and in the summary; `setpoints_not_met=True` adds them to the result, for those who used them. A
     second return value would break the calls of accim 1.1.0.
  5. Check 2 has one identifier, `Check2_OpeningFactor`, and the description of each mismatch has the values that
     the programs read: an exact check compares the result of the programs, not each of their conditions. The
     identifiers `Check2_HVACmode<mode>_<condition>` of the function, and `Check2_Cond<number>_<condition>`,
     `Check1_TooHot` and `Check1_TooCold` of the class, are gone.
  6. Check 2 needs the outputs at timestep frequency, since the hourly ones do not have the values of the previous
     timestep. Without them it is not done, with a line in the summary (as checks 3 and 6).
  7. The standard outputs of accim do not change, nor their golden files. The programs read the outdoor air
     temperature and the wind speed of the zone of each window, which the standard outputs lack:
     `output_type='detailed'` adds them in mixed mode (and the load to the setpoints, with `ex_mm`). Without them,
     check 2 takes those of the site and its summary says so. In the sample model the wind speed of the zones is
     49 % of that of the site and their temperature 0.0016 K below it: in a week of spring, no false mismatch with
     the default maximum wind speed (50 m/s), and 75 and 480 in 6042 values with 1 m/s. Whether the standard outputs
     of mixed mode should have them is an entry of `TODO.md`. The output IDFs of the detailed outputs in mixed mode
     change on purpose: the three configurations of the golden master that have them (`b02_vrf_mm_grid`,
     `b13_vrf_mm_scheduled_vent` and `s02_add_modify`) are written again, and they differ from their golden files of
     before in these Output:Variable objects only (checked: without them, their texts are the same).
  8. `AccimSimulationVerifier` keeps its attributes (`violations`, `summary`, `summary_table_setpoint` and
     `summary_table_window`) and calls the functions of the two checks. It has the arguments `tolerance` and
     `calculation_tolerance`, reads the CSV file next to the ESO file if there is one, as before, and does not raise
     a `ValueError` when an output is missing: its summary says what is not checked. Its criterion of check 1 (the
     zone beyond its setpoint in any timestep, whatever its HVAC system does, but for the isolated timesteps) is
     gone, with its identifiers.
  9. `accim.utils.read_csv_outputs()` is public: it is the part of `read_eso_using_readvarseso()` that reads its
     CSV file, which the class needs for the CSV file that EnergyPlus leaves.
- **Consequences**: the results of `verify_accim_simulation` have no rows of check 1 unless they are asked for, and
  those of check 2 have another identifier. The tests of accim that assert an empty result in simulations of the
  sample model (that of the limiter of the drift and those of the long-term discomfort) assert it again of all the
  checks. The entry of `AccimSimulationVerifier` of `TODO.md` is done; checks 3 to 6 are still in the function only,
  as the docstring of the class says.

## 2026-11-13 — Checks 1 and 2 of the verification find the outputs whose keys have ':': the choices of the fix

- **Status**: accepted (the fix of the search, which the author asked for on 2026-11-13); point 4 is superseded by
  the decision of the author of the same day on what the checks report (the entry above)
- **Context**: `verify_accim_simulation` and `AccimSimulationVerifier` split the names of the outputs at their first
  ':', so checks 1 and 2 did not find the outputs of the zones and the windows whose names have ':' (those of the
  models of DesignBuilder, as the sample model): the function skipped them with a warning, and the class raised a
  `ValueError`. It was the P1 entry of `TODO.md` of 2026-11-09, which said that check 1 would then report the
  mismatches of the models where it did nothing.
- **Decision**:
  1. The key of an output is the text before its last ':' (the names of the output variables of EnergyPlus have
     none), as `read_eso_using_readvarseso` reads it: one function for the names that `verify_accim_simulation`
     makes and for the columns of the CSV files that the class reads.
  2. Of the columns with both fragments, the closest one: its key is the fragment, or has it as whole words, or has
     it within a longer name; then the same for its variable; then the first one. The search by fragments stays (the
     coils and the People objects of a zone have its name within theirs), but `Block1:Zone1` does not take the
     outputs of `Block1:Zone10`, which the fix would have made possible in the models that it reaches.
  3. Each window is checked with the opening factor of its own surface, the component that its EMS actuator sets
     (the name of the window in the EMS has '_' where that of its surface has ':'), and with the cooling setpoint
     and the occupancy of its own zone: before, with those of the first window of the zone and of the first zone
     with them.
  4. The logic of the checks and their identifiers do not change: what they report in the models that they skipped
     is for the author to decide. Meanwhile, their documentation says what their mismatches are (check 1, the system
     on and the zone beyond its setpoint, which tells of the system; check 2 of the function, the conditions of the
     same timestep with constants, which include the timesteps of the delay of the EMS), and the six tests of accim
     that asserted that `verify_accim_simulation` had no mismatch at all in simulations of the sample model, when
     check 1 skipped its zones, assert it of the other checks.
- **Consequences**: `TODO.md` has no P1 entry. Its entry of `AccimSimulationVerifier` has the differences between
  checks 1 and 2 of the function and of the class, to make them one. The results of `verify_accim_simulation` of the
  simulations of the sample model have the mismatches of check 1 now: its VRF system does not hold the cooling
  setpoint in many hours, in July and in January.

## 2026-11-12 — The implementation of the decisions of 2026-11-12: the choices that they do not cover

- **Status**: accepted by the author on 2026-12-13 (the verdicts of that day, above); accepted provisionally until
  then (taken on 2026-11-12 by Claude Code, the model Claude Fable 5.2, while it implemented the decisions of that day
  for the author, who asked it to work autonomously; the author can change any of them, and the review of Claude
  Science of sessions 2 and 3 can contrast them)
- **Context**: on 2026-11-12 the author asked for the implementation of the P1 and P2 tasks of
  [[decisions.md#2026-11-12 — The decisions on the six questions left open after session 3 of the review of 1.2.0|the decisions of that day]]
  (the entry below). The decisions say what to do; these are the choices of how, with the most conservative option
  where there was one, as the rules of the review sessions ask (`notes/COPILOT_SIGUIENTE_SESION.md` §2, rule 3). Each
  task is one commit, and `DEVLOG.md` has its verification.
- **Decision** (by task, in the order in which they were done):
  1. Comfort standards 9 and 10 (decision 11).
     - The code of 9 reads `Tout_metric` in every model, with no fallback to `PMOT`: in a model without the EMS code of
       the outdoor metric (those of `add_accis_to_idf`, or the output IDFs of other comfort standards), a zone whose
       program is edited to `set ComfStand = 9` stops EnergyPlus (the variable is not initialised). The alternatives
       were to write the lines of 9 with `PMOT` in the models without that code, as the custom model does (a silent
       running mean that is not that of the model, the error that the decision corrects), or to give that code to every
       model with the code of 9 (all the models of `add_accis_to_idf`, which would get the programs of the outdoor
       metric and the outputs `Tout_metric_<zone>` without using them). `AddAccis`, `modify_accis` and the parameter
       `comfort_standard` of the parametric module add the code.
     - A zone that leaves 9 gets the outdoor metric `'pmot'` again, unless the call gives it one, and the model loses
       the code of the outdoor metric when no zone needs it: otherwise the custom model would inherit the mean of 7
       days without being asked. The zones that leave a comfort standard of the registry keep theirs, as before.
     - The arguments `custom_outdoor_metric`, `custom_alpha` and `custom_days` do not change the metric of 9.
     - The static line 0.078·T + 23.25 keeps `PMOT` in 9 and takes it in 10, as decided; it is still not verified in
       the National Building Code of India 2016.
     - The models of earlier versions of accim (one program `SetInputData`) keep their code of 9 and 10; those of
       accim before 0.8, which get the subprograms of this version, get those of 9 with `PMOT`.
     - `Table.format_table(type_of_table='temperature')` takes `Tout_metric (°C)` for 9 in comfort modes 1 to 3.
     - The golden master changes in the output IDFs of 9 and 10, in one line of `SetVST` of every model in mixed mode
       (its branch of INT EN16798 named comfort standard 10) and in the models with the code of all the comfort
       standards; checked line by line before writing the golden files again.
  2. The minimum and maximum of the setpoints with the tolerance (decision 6, finding A19; and decision 10, task S1).
     - A maximum less than twice the tolerance of the setpoints above the minimum of the same zone is a `ValueError`
       (`check_setpoint_limits(..., setpoint_tolerance=...)`), as a window of the limiter of the drift narrower than
       twice the tolerance (finding A9): the setpoints of the thermostats on both limits would cross. The decision does
       not mention it; without it, limits less than 0.2 K apart (valid until now) would give EnergyPlus a heating
       setpoint above the cooling setpoint. `AddAccis` checks it with the largest tolerance of its output IDFs, and
       `modify_accis` in every call, also for the limits that the zones keep (the tolerance of the setpoints is an
       argument of every call).
     - The warning of S1 compares the setpoints of the thermostats on the limits, and its message gives both values
       when the tolerance is not 0 ("24.5 °C, 24.6 °C in its thermostat with the tolerance").
     - Check 5 of `verify_accim_simulation` compares the setpoints of the thermostats with the limits with the
       tolerance, and those without the tolerance with the limits themselves.
     - The models written with the limits before this change keep their program until their limits are written again
       (`modify_accis` with a limit); the limits are new in 1.2.0, so no released model has them.
     - The measurement of F1 of the winter week of comfort standard 24 (8–14 January, the sample model with a minimum
       of 18 °C in one zone) was made again, since that thermostat now heats to 18.1 °C: the largest hourly difference
       between the SET of the hook and that of EnergyPlus in that zone is 0.187 K (it was 0.191 K), and the other zone
       is within the causal band in 58.2 of its 60 occupied hours (56.3 before); checked against the commit before the
       change in a temporary worktree. The summer week does not change.
  3. The static setpoints of JPN Aqilah 2025 in every zone (decision 7, finding A24).
     - The inputs are added where the EMS global variables of the static setpoints are declared
       (`set_static_setpoint_variables`, which `add_accis_to_idf` and `set_comfort_standard_code` already call), so
       every function that writes the code of 23 gives them to all the zones, in the place of the inputs of the zones.
     - The zones of the other comfort standards get the defaults (20 and 28 °C), as the decision says, also when
       `AddAccis` or `modify_accis` are given other static setpoints for the zones of 23.
     - A model that loses the code of 23 (`set_comfort_standard_code` without it) loses these inputs in the zones of
       the other comfort standards, so that the output IDFs of `AddAccis` without that code do not change.
  4. E-F1 measured again (decisions 1 and 2, findings A1 and A2); the measurement is in the entry below.
     - The activity levels are 110.7 (that of the sample model), 115 and 126 W/person (the examples of the decision:
       1.1 and 1.2 met with the 1.8 m² of the hooks), constant all the year, each one in a simulation of a year; the
       clothing insulation is that of the sample model (1.0 and 0.5 clo by season), and its two levels are reported
       apart.
     - That the term of the activity of the convective coefficient is the difference is checked with a copy of the
       source of the two-node model of pythermalcomfort 4.8.1 in which the condition of that term is disabled in the
       real environment only (the test builds it from the installed source, and is skipped with another version):
       its argument `calculate_ce` removes the term from both environments, so it does not reproduce EnergyPlus.
     - The draft of the issue asks which behaviour is intended and does not say which one is right: the program of
       the SET of ASHRAE 55-2017, Appendix D, which the code of EnergyPlus cites, is not in the library.
     - The comments of `PMV_BODY_SURFACE_AREA` and `MET_ACTIVITY_LEVEL` said that EnergyPlus takes 1.8 m² in all its
       thermal comfort models; they now say which ones do.
  5. A model prepared for a hook that is simulated without it (decision 3, finding A4).
     - A model is "prepared for a hook" if its IDF file has a program `ApplyHookSetpoints_<zone>`, read from the text
       of the file (`hook_zones_of_file`), so that `run_ep` checks the models of the folder without loading them
       with eppy, whatever their EnergyPlus version is.
     - The backend of the API warns when a model prepared for a hook gets no hook before its EMS programs
       (`before_programs`; `hooks` with `runs_before_programs` in `run_ep`), whatever hook it is: the model does not
       keep which function prepared it (an entry of `TODO.md`), so a hook of another kind is not detected.
       `run_simulations` warns once for all its models (`MissingHookWarning`, a `UserWarning` that can be filtered).
     - `run_ep` raises before it prints the simulations and before any of them runs, also for a folder with other
       models that could run: the user takes the models of the hooks out of the folder, or runs it with the backend
       of the API.
     - `tests/core/test_table_optional_outputs.py` simulated a model with the objects of the ATHB with the EMS
       backend, and checked that the outputs of the ATHB were 0: it now runs it with the backend of the API and the
       hook (and checks the error of the EMS backend), so `Table` is tested with the outputs of the hook.
  6. The warning of RMOT of `modify_accis` (decision 8, finding A25).
     - The warning is that of JPN Aqilah 2025 without the weather file, with the reason before its text ("whose
       programs of the outdoor metric this call has written again without the weather file of the simulation"), once
       in the call. A model that already read RMOT is not warned again by the calls that do not give comfort standard
       23, as before.
     - The warning of the outdoor metrics that begin with PMOT leaves out the metric of the zones of JPN Aqilah 2025
       whenever the programs are written without a weather file (it already did in the models that did not begin with
       one; the fix is in `set_outdoor_metric_code`, so the parametric module follows), and is not given if no other
       metric begins with PMOT.
     - The input of the outdoor metric of those zones (`CustAST_metric = 2`) stays, unused, as before: a later call
       with `epw` gives them the running mean of the weather file again.
  7. The warning of `drift_mode='window'` (decision 4, finding A8).
     - The warning is given when a call gives the window to a zone (in its arguments or in `zone_arguments`), once in
       the call, after the checks of the arguments; not for the zones that keep it in a call that does not give it,
       and not by the parameter `drift_mode` of the parametric module, which would warn in every simulation (its
       documentation says that the window is experimental).
     - The measurements of the finding were made again before documenting them (the sample model in Seville, January,
       April and July, without the limiter, with the window and with the rate): those of the window are the same; the
       rate no longer gives exactly the results of no limiter, as the finding said, since it changed the setpoints by
       about 0.2 K on two Mondays of April and one of July (probably since task S3, which came after the self-audit:
       not checked with the earlier code). The documentation gives what was measured on 2026-11-12, and
       `tests/core/test_drift_limiter.py` reproduces April (three simulations of a month).
     - The documentation also gives the electricity of the VRF system (from 7817 to 21 715 kWh in April), which the
       finding did not have, since the energy of the coils alone hides that the cooling energy falls.
  8. The documentation of the reference SET of the causal band (decision 12).
     - Only texts change: section 4.7.6 (the paragraph of the SET of pythermalcomfort), 4.9.2 and 4.9.3 of the
       detailed use, the docstrings of `accim.data.postprocessing.indoor_adaptation` and of
       `apply_sun2026_setpoints`, and `CHANGELOG.md`. The difference of the posture is given as the 0.03 to 0.07 K
       of the decision (0.07 K is the mean of the year of E-F1 at 1.06 and 1.1 met).
     - The documentation says that the confirmation of the authors of the model is still to be asked: the reference
       is an inference from the script of the database and from the earlier paper of the same authors.
  9. The inputs of the occupants of the People objects in `pythermalcomfort_set` (decision 9, task S4, option (ii)).
     - The value is the string `'people'`: `pythermalcomfort_set='people'` for the three inputs, or `'people'` as the
       metabolic rate, the clothing insulation or the air speed of the dict, so that some can be constant. None is
       still an error in the dict (an input that is forgotten is not read from the model in silence); in a hook, None
       is what the hook reads from the People objects, so it is taken so if the hook has their schedules.
     - The schedules of the People objects are read from the model of each simulation, the IDF file of the current
       folder whose name is that of its CSV file up to its weather file (the names of `run_ep`), once for each model;
       the key `'idf'` gives another model for all the simulations, and a hook of `apply_set_setpoints` or
       `apply_sun2026_setpoints`, those of its model (`hook.people`, which these functions now set). `Table` is not
       given the argument (the verdict keeps it in `table_indicators`).
     - The outputs are requested by `add_thermal_comfort_outputs(..., occupant_inputs=True)` (off by default, so the
       outputs of the models that call it do not change), through `add_people_input_outputs`, which any model can
       call. `apply_set_setpoints` and `apply_sun2026_setpoints` do not request them: their models report the SET of
       the hook, and their outputs do not change.
     - `set_of_results` with a hook that reads inputs from the People objects no longer raises: it reads them from
       the results (a `ValueError` if they have not the outputs, `MissingOccupantInputs`, which `table_indicators`
       does not turn into NaN, unlike the missing conditions of a zone: the decision asks for a clear error). The rows
       in which the hook calculates no SET (an activity level of 0, a clothing insulation of the dynamic model of 0)
       are NaN.
     - The SET of each row takes the conditions of the row (the means of its timestep), as before; the hook takes
       the air temperature and the relative humidity of the previous timestep and the mean radiant temperature of
       the timestep itself. That was measured while testing this task (the values of its sensors against the
       outputs: those of the air temperature and the humidity are those of the previous row, exactly, and that of
       the mean radiant temperature, that of the same row), and the documentation and the docstrings, which said
       that the three were those of the previous timestep, were corrected; no code changes for it.
  10. The seasonal range of the long-term discomfort (decision 5, finding A15).
     - The value is `('en16798_seasonal', category, building_type)`, with the ranges of Table B.5 of EN 16798-1 as
       constants (`EN16798_TABLE_B5`, read in UNE-EN 16798-1:2020, p. 54: the eight rows of the living spaces of the
       dwellings and of the offices; its row of the other rooms of the dwellings, which has no cooling range, is left
       out). The building type is needed where the ranges of both types differ (categories I to III), as with the
       constant range in III and IV.
     - The running mean outdoor temperature is the RMOT of EnergyPlus (the running mean of CEN 15251, α = 0.8, a
       sensor of every model with the ACCIS), not that of a weather file: the counters then need nothing else, at the
       price of its low start in the first days of a run period (finding B4-1), which can take them for a colder
       season, and of the first timestep of each day, which reads that of the day before; both are documented. The
       thresholds of 10 and 15 °C (`EN16798_SEASON_RUNNING_MEANS`) are those of the decision, an inference from the
       note of the table: 10 and 15 °C themselves are between the seasons.
     - The limits of each timestep are local variables of the program of each zone (`LongTermLower` and
       `LongTermUpper`), so the model declares and reports what it does with the constant range; check 6 of
       `verify_accim_simulation` calculates them from the output of the running mean of the previous timestep (not
       checked without that output).
     - In the postprocessing, `range_limits` gives the limits of a range (of each row, with the running mean of each
       row) for the functions of Methods A and B, and `table_indicators` takes `long_term_range` (and the column of
       the running mean); `Table(long_term_indicators=True)` is not given the argument, as with
       `pythermalcomfort_set`. The rows without a running mean have no limits and are left out.
     - The list of the graphical user interface keeps the ranges of Table B.2 only (the seasonal ones can be added
       when someone needs them; the documentation says so).
  11. The simulations of the validation study of F3 (decision 13).
     - What can be done without the author is the script of the study, `tools/indoor_adaptation_study.py`, which
       makes the models of the cases from a model with the ACCIS with the choices of decision 13, simulates them with
       the backend of the API and writes the table of their indicators; it was tried with a winter week and a summer
       week of the sample model in Seville. The simulations of the study (a year of each case, in each climate) are
       not run: a year of a case of the causal SET model takes hours, and the choices are to be agreed with Ruiji Sun
       first; the hot and humid climate waits for its weather file, and the years 2050 and 2080 for the jar of the
       Future Weather Generator. The entry of `TODO.md` stays, with what is left.
     - The static reference (a), the PMV setpoints of `apply_pmv_setpoints`, is not a case of the script: its models
       have no outputs of the ACCIS (the occupied hours of each zone), which the indicators of `Table` need. It is
       recorded in `TODO.md` as part of what is left.
     - Choices of the script that the decision does not make: the base model of the cases of the causal SET model is
       an output IDF of INT EN16798 (category II, comfort mode 3), whose comfort temperature stays in the outputs;
       their minimum heating setpoint is 18 °C (the example of section 4.9.3, an argument of the script); the fans of
       case (iv) run from 7 to 19 h on the weekdays of the cooling season (the occupied hours of the sample model,
       an argument); the limiter of the drift of case (v) is applied to the two adaptive standards of (ii) and to the
       four air speeds of (iv), the 0.1 m/s of the dynamic clothing model of (iii) among them; the long-term
       discomfort of every case is counted with the seasonal range of the offices of category II; and the comfort
       standard of the fixed setpoints (number 120) has the comfort temperature and the band of EN 16798-1, which
       comfort mode 0 does not use.
     - Not decided here: the try-runs showed that the air speed of the fans of case (iv) raises the heating setpoint
       of the causal SET model too, and that the limiter of the drift acts on the setpoints of a hook within the day
       and in the unoccupied hours more than on the drift between days. Both are choices of the design of the study
       and of the limiter, with their authors: an open question of [[questions.md]] (2026-11-12), with the numbers
       and the options; the script keeps the cases as decided.
- **Consequences**: the tasks done leave `TODO.md` for `DEVLOG.md`; the documentation says what each choice means
  for the users (section 4.2 of the detailed use, and `CHANGELOG.md`).

## 2026-11-12 — E-F1 measured again: the SET of EnergyPlus (Pierce) against that of pythermalcomfort, by activity level

- **Status**: accepted (a measurement; task of `TODO.md` from findings A1 and A2 of the self-audit of 2026-11-11,
  decided on 2026-11-12: decisions 1 and 2 of the entry of the decisions below). It completes the measurement of
  2026-11-10 ([[decisions.md#2026-11-10 — The SET of EnergyPlus (Pierce) against that of pythermalcomfort, measured (E-F1)|E-F1]]),
  which holds near 1 met only.
- **Context**: the self-audit found that the Pierce model of EnergyPlus converts the activity level with 1.8258 m²
  (accim, with 1.8 m²: finding A1) and has no term of the activity in the convective coefficient of the real
  environment (finding A2), so E-F1, measured at the 110.7 W/person of the sample model, mixed an input difference with
  the model difference and could not be extended to other activity levels. Both were checked in the sources on
  2026-11-12 (the tag `v25.1.0` of the repository of EnergyPlus): in `ThermalComfort.cc`, `CalcStandardEffectiveTemp`
  takes an air velocity of at least 0.1 m/s and the convective coefficient of the real environment max(3.0·P^0.53,
  8.600001·(v·P)^0.53), with 5.66·(met − 0.85)^0.39 only in that of the standard environment, and its header cites
  ASHRAE 55-2017, Appendix D; `ThermalComfort.hh` has `BodySurfArea = 1.8` (Dubois) and `BodySurfAreaPierce = 1.8258`;
  and the Engineering Reference (`occupant-thermal-comfort.tex`) says that the convective coefficient of the Pierce
  model is the larger of 8.6·v^0.53 and 5.66·(M/58.2 − 0.85)^0.39, with the air velocity reset to 0.137 m/s, and that
  all the thermal comfort models take 1.8 m². pythermalcomfort 4.8.1 (`two_nodes_gagge.py`) has that term in both
  environments, unless `calculate_ce`. The listings of the SET of ASHRAE 55-2017 and 55-2020 are not in the library
  **[not verified]**.
- **Measurement** (2026-11-12, `tests/core/test_pierce_set.py`): the model of E-F1 (the sample model with the ACCIS,
  `vrf_ac`, INT EN16798, category II, comfort mode 3, and Pierce in its People objects; a year in Seville, EnergyPlus
  25.1, 6 timesteps per hour; air velocity 0.137 m/s; clothing insulation 1.0 clo until 1 April and from 1 October, 0.5
  clo between them), with the activity level schedules of its People objects at 110.7 (the sample model), 115 and 126
  W/person. Differences of the hourly means (`set_tmp` of pythermalcomfort 4.8.1 minus the Pierce SET of EnergyPlus),
  all the hours of the year, Block1:Zone1 / Block1:Zone2: mean, mean absolute and maximum absolute (K).

  With the metabolic rate of the hooks of accim, activity/(58.2·1.8):

  | Activity (met) | Posture | Mean | Mean absolute | Maximum absolute |
  |---|---|---|---|---|
  | 110.7 W (1.057) | standing | −0.045 / −0.045 | 0.057 / 0.056 | 0.181 / 0.196 |
  | 110.7 W (1.057) | sitting | −0.116 / −0.116 | 0.118 / 0.117 | 0.324 / 0.344 |
  | 115 W (1.098) | standing | −0.325 / −0.325 | 0.325 / 0.325 | 0.578 / 0.603 |
  | 115 W (1.098) | sitting | −0.398 / −0.397 | 0.398 / 0.397 | 0.711 / 0.746 |
  | 126 W (1.203) | standing | −0.943 / −0.943 | 0.943 / 0.943 | 1.411 / 1.441 |
  | 126 W (1.203) | sitting | −1.021 / −1.020 | 1.021 / 1.020 | 1.537 / 1.580 |

  With the metabolic rate of the Pierce model of EnergyPlus, activity/(58.2·1.8258) (the same inputs for both models):

  | Activity (met) | Posture | Mean | Mean absolute | Maximum absolute |
  |---|---|---|---|---|
  | 110.7 W (1.042) | standing | −0.058 / −0.058 | 0.058 / 0.058 | 0.132 / 0.144 |
  | 110.7 W (1.042) | sitting | −0.128 / −0.128 | 0.128 / 0.128 | 0.273 / 0.290 |
  | 115 W (1.082) | standing | −0.331 / −0.331 | 0.331 / 0.331 | 0.516 / 0.535 |
  | 115 W (1.082) | sitting | −0.403 / −0.403 | 0.403 / 0.403 | 0.649 / 0.677 |
  | 126 W (1.186) | standing | −0.966 / −0.966 | 0.966 / 0.966 | 1.387 / 1.411 |
  | 126 W (1.186) | sitting | −1.043 / −1.043 | 1.043 / 1.043 | 1.512 / 1.546 |

  By clothing insulation (the metabolic rate of the Pierce model, standing, Block1:Zone1; mean): −0.065 K (0.5 clo) and
  −0.051 K (1.0 clo) at 110.7 W/person; −0.373 and −0.290 K at 115 W/person; −1.090 and −0.843 K at 126 W/person.

  The body surface area of the conversion alone (`set_tmp` with 1.8 m² minus `set_tmp` with 1.8258 m², standing): +0.013
  K on average in the year at 110.7 W/person (+0.037 K with 1.0 clo and −0.012 K with 0.5 clo; at most 0.071 K), +0.006
  K at 115 W/person and +0.023 K at 126 W/person (at most 0.078 K).

  Without the term of the activity in the convective coefficient of the real environment of pythermalcomfort (its
  two-node model run from a copy of its source with that one condition disabled; the metabolic rate of the Pierce model,
  standing), as in the code of EnergyPlus:

  | Activity (met) | Mean | Mean absolute | Maximum absolute |
  |---|---|---|---|
  | 110.7 W (1.042) | −0.058 / −0.058 | 0.058 / 0.058 | 0.132 / 0.144 |
  | 115 W (1.082) | −0.056 / −0.056 | 0.056 / 0.056 | 0.130 / 0.141 |
  | 126 W (1.186) | −0.051 / −0.051 | 0.051 / 0.051 | 0.125 / 0.134 |

- **Decision**: (1) the statements of E-F1 and F1 on the agreement of both SET (0.05 to 0.2 K) hold near 1 met only
  (up to about 1.05 met, where the term of the activity is not the larger one at 0.137 m/s); at 1.1 met the SET of
  pythermalcomfort is 0.33 K below that of EnergyPlus on average, and at 1.2 met, 0.94 to 0.97 K (standing; 0.07 K more
  sitting). (2) That term of the convective coefficient of the real environment accounts for all the dependence on the
  activity level: without it, the difference is 0.05 to 0.06 K at the three activity levels, of the order of the other
  differences of both codes (the radiative fraction of the body, 0.72 in EnergyPlus and 0.73 standing or 0.70 sitting
  in pythermalcomfort). (3) The body surface area of the conversion (1.8 m² in the hooks of accim, kept by decision 1 of
  2026-11-12) changes the SET by 0.01 to 0.02 K on average (at most 0.08 K), so it is not what makes both SET differ.
  (4) The reference SET of F1 and F3 is that of pythermalcomfort (decision 12 of 2026-11-12), so these differences are
  the error of the Pierce SET of EnergyPlus as an approximation of it: the indicators of the causal band with the
  Pierce SET are comparable with those of the reference SET only for activity levels of about 1 met.
- **Consequences**: `tests/core/test_pierce_set.py` reproduces the three tables (the activity level is its parameter;
  the three simulations run at the same time), and sections 4.9.2, 4.9.3 and 4.7.6 of the detailed use give the
  differences by activity level. The draft of an issue for the repository of EnergyPlus
  ([[BORRADOR_issue_EnergyPlus_SET_Pierce_2026-11-12.md]]) has the measurement and the two differences between its
  code and its Engineering Reference; the author posts it, if he sees fit, once he has checked the program of the SET
  of ASHRAE 55 that the code cites.

## 2026-11-12 — The decisions on the six questions left open after session 3 of the review of 1.2.0

- **Status**: accepted (decided on 2026-11-12 by Claude Code, the model Claude Fable 5.2, for the author, who delegated
  to it all the decisions that were open in [[questions.md]]; the author can change any of them, and the review of
  Claude Science of sessions 2 and 3 can contrast them)
- **Context**: after session 3 ([[INFORME_SESION_v1.2.0_2026-11-11_3.md]]), [[questions.md]] had six open entries: the
  eight findings of the self-audit of session 2 that needed a decision of the author (A1, A2, A4, A8, A15, A19, A24 and
  A25), the details of tasks S4 and S1 (implemented provisionally), comfort standards 9 and 10, and the two questions of
  F3 that waited for the author with Ruiji Sun (#9, the SET of the indicators of the causal band, and #12, the static
  reference of case (i) of the validation study). Their sources were read again on the server before deciding; nothing
  of the code was changed.
- **What was checked** (on 2026-11-12; **[verified]** in the source, **[inferred]**, or as said):
  - The SET of the causal model **[verified]**: Sun, Brager & Schiavon (2026), Energy and Buildings 370, 118097 (the PDF
    is now with the other pending articles of the server, those of Appendix B of the handoff of Claude Science), builds
    its model with the ASHRAE Global Thermal Comfort Database II, version 2.1 (809 buildings and more than 100 000
    records, §3.1), with the SET as the metric of the indoor thermal environment, which takes in the metabolic rate and
    the clothing insulation (§3.2 and §4.1), and it describes no calculation of the SET of its own (its data are
    available on request). §4.3 gives TSV = 0.11·SET − 2.6 and the band of 19 to 28 °C of SET, 7 °C wider than that of
    the PMV model (24 to 26 °C), and proposes the limits of the band as the heating and cooling setpoints of the
    thermostats, and the band to assess the thermal comfort of building energy simulations. The script that makes that
    version of the database (`v2.1.0/main.py` of the repository `CenterForTheBuiltEnvironment/ashrae-db-II` of GitHub,
    which holds the code that maintains the database from version 2.1) drops the columns `pmv`, `ppd` and `set` of the
    earlier version and calculates `set` with `set_tmp(tdb=ta, tr=tr, v=vel, rh=rh, met=met, clo=clo)` of
    pythermalcomfort and no other argument: the air speed and the clothing insulation as recorded, and the defaults of
    the function (the posture, standing). And the code of the earlier paper of the same authors with the same database
    and metric (Sun et al., 2024, Building and Environment, 111530, doi:10.1016/j.buildenv.2024.111530; its notebook
    `neutral_temperature.ipynb`, in the repository `ruijis/paper-causal-thinking` of GitHub) reads the file of the
    measurements of version 2.1 from that repository and regresses the votes on its column `set`, without calculating
    the SET.
  - The Pierce model of EnergyPlus **[verified]**: in `src/EnergyPlus/ThermalComfort.cc` of EnergyPlus 25.1 (the tag
    `v25.1.0` of its repository), the Pierce model divides the activity level by `BodySurfAreaPierce` and the Fanger
    model by `BodySurfArea`; the convective coefficient of the real environment is the larger of 3.0·P^0.53 and
    8.600001·(v·P)^0.53, with an air velocity of at least 0.1 m/s, and 5.66·(met − 0.85)^0.39 is only in that of the
    standard environment; the function cites ASHRAE 55-2017, Appendix D. In pythermalcomfort 4.8.1
    (`two_nodes_gagge.py`) the real environment has that term too (unless `calculate_ce`). With `set_tmp` (standing, the
    air and mean radiant temperatures equal, 0.137 m/s, 50 %), that term lowers the SET by 0.16 K at 1.1 met and by 0.40
    K at 1.2 met with 0.5 clo and 26 °C, by 0.06 and 0.16 K with 1.0 clo and 21 °C, and by nothing at 1.042 met;
    standing is 0.03 to 0.04 K above sitting; and 110.7 W/person converted with 1.8 m² instead of 1.8258 m² give 0.01 K
    (0.5 clo) to 0.07 K (1.0 clo) more. These are two conditions, not the measurement of E-F1 (the self-audit estimated
    −0.39 K at 1.1 met and −0.97 K at 1.2 met with the conditions of the year of E-F1 and the algorithm of EnergyPlus).
  - Comfort standards 9 and 10 **[verified]**: Rawal et al. (2022), Building and Environment 219, 109187: its
    nomenclature tells the 7-day and 30-day running means of the outdoor temperature (Tout-7DRM and Tout-30DRM) apart
    from their weighted versions (Tout-7DRM-W and Tout-30DRM-W); §4.4 and Fig. 15 give model A with Tout-7DRM and model
    B with Tout-30DRM, both from 5.5 to 33 °C, for dwellings in natural ventilation or mixed mode; §5.1 weights them
    exponentially (α = 0.8) only to compare the model with others (Fig. 17); §3.2 says that both were calculated with
    functions written in R from hourly weather data, without a formula. In accim (`accim/sim/ems/setpoint_lines.py` and
    `program_lines.py`), 9 reads `PMOT`, 10 reads `RMOT`, and comfort mode 1 of 9 adds 2.72 and 1.5 to the heating
    setpoint out of the limits. The line 0.078·T + 23.25 (±1.5 °C for 90 %) is the model of the air-conditioned
    buildings of the National Building Code of India 2016 and of the Energy Conservation Building Code 2017, with the
    30-day outdoor running mean air temperature, according to two secondary sources found on the web (a course handout
    that reproduces the code of 2017, and a report of TERI); neither code is in the library **[not verified in the
    codes]**.
  - EN 16798-1 **[verified]**: UNE-EN 16798-1:2020, Table B.5 (B.2.4, p. 54), the temperature ranges for the hourly
    calculation of the heating and cooling energy, has the two limits of each season (with about 1.0 clo in the heating
    season and 0.5 clo in the cooling season): in category II, 20.0–24.0 and 23.0–26.0 °C in the offices, and 20.0–25.0
    and 23.0–26.0 °C in the living spaces of the dwellings; its note lets the limits within the winter and summer values
    be used between the seasons, with θrm between 10 and 15 °C. CEN/TR 16798-2:2019 has the same ranges in its Table B.4
    (p. 34; it differs in the heating range of the offices of category IV), repeats that note (7.2.2) and applies the
    criteria of the heating season below a running mean of 10 °C (its remarks on Figure B.1). Table B.4 of EN 16798-1
    (B.2.3, p. 54) gives the corrections for air speeds of 0.6, 0.9 and 1.2 m/s under personal control, with operative
    temperatures above 25 °C.
- **Decision** (the six entries of [[questions.md]] are below, moved as they were, each with its verdict):
  1. A1: the hooks keep the conversion of the activity level with 1.8 m² (option (i)); E-F1 is measured again with the
    1.8258 m² of the Pierce model too.
  2. A2: E-F1 is measured at 1.1 and 1.2 met, and its statements hold near 1 met until then (option (i)); the reference
    SET of F1 and F3 is that of pythermalcomfort (option (ii), with #9).
  3. A4: `run_ep` raises with the EMS backend, and the API backend warns, when a model prepared for a hook is simulated
    without it (option (ii)).
  4. A8: `'window'` stays as it is, documented with its energy cost and with a warning, and `'rate'` is the recommended
    mode (options (i) and (iii)); it is not redefined in 1.2.0.
  5. A15: the limitation of the constant range is documented (option (i)), and a seasonal range with the limits of EN
    16798-1, Table B.5, is a P2 task (option (ii)).
  6. A19: where the minimum or the maximum binds, the thermostats get it with the tolerance (option (ii)).
  7. A24: every zone of the models with the code of comfort standard 23 gets the inputs of its static setpoints (option
    (ii)).
  8. A25: `modify_accis` gives the warning of RMOT when the zones of 23 lose the start with the weather file (option
    (i)).
  9. S4: `pythermalcomfort_set` of `table_indicators` is final (option (i)), and it also takes the inputs of the
    occupants from the People objects (option (ii)).
  10. S1: the comparison stays as implemented (option (i)), with the thermostat setpoints of the verdict of A19.
  11. Comfort standards 9 and 10 are corrected in 1.2.0 as the review of Claude Science recommends (option (i)).
  12. #9: the reference SET of the causal band is that of pythermalcomfort, with which the SET of the database of the
    model was calculated; the Pierce SET of EnergyPlus stays as the indicator that every model has.
  13. #12: the validation study has both static references, the PMV setpoints of category II and the fixed 20 and 26 °C
    of EN 16798-1; its climates, clothing insulation and air speeds are chosen too.
- **Consequences**: [[questions.md]] has no open question. None of the decisions is implemented yet: `TODO.md` has their
  tasks (P1: comfort standards 9 and 10, A19 with S1, A24, A4, A8, A25, E-F1 measured again with the corrections of its
  documentation, and the documentation of the reference SET; P2: the inputs of the People objects in
  `pythermalcomfort_set`, the seasonal range of A15 and the simulations of the validation study). The overheating
  criteria of CIBSE TM52 and TM59 leave the scope of 1.2.0 for `ROADMAP.md` (the recommendation of the handoff of Claude
  Science, §4). Three things are left to the author, who is the one who can do them: the message to Ruiji Sun (to
  confirm the SET of the paper and to agree the choices of the study), the jar of the Future Weather Generator, and the
  issue for EnergyPlus on the convective coefficient of its Pierce model, once E-F1 is measured again.

### 2026-11-11 — The findings of the self-audit of session 2 that need a decision of the author
- Context: the self-audit of session 2 (`notes/attachments/autoauditoria_sesion2_v1.2.0.json`, findings A1–A26;
  §5 and §7 of `notes/COPILOT_SIGUIENTE_SESION.md`). The bugs and the small fixes are done in session 3 (see the entry
  of the report `notes/INFORME_SESION_v1.2.0_2026-11-11_3.md`); these need a choice of the author, so nothing was
  changed (the most conservative option), except the documentation where it says so.
- Why it matters: each one changes the results, the outputs or the model of some users.
- Options considered, by finding:
  - **A1 (scientific, E-F1 and F1)**: EnergyPlus converts the activity level of its Pierce model with a body surface
    area of 1.8258 m² (ThermalComfort.cc of EnergyPlus 25.1), and accim (the hooks of the SET and the comparison of
    E-F1) with 1.8 m² (`MET_ACTIVITY_LEVEL`, the convention of Fanger and ISO 7730): 1.43 % more met (1.057 against
    1.042 met for 110.7 W/person), so the differences of E-F1 and F1 (−0.045 K standing, −0.116 K sitting; −0.08 and
    −0.155 K) mix an input difference with the model difference. (i) Keep 1.8 m² and document the offset (about
    0.1 K, to be measured); (ii) convert with 1.8258 m² in the hooks, consistent with the Pierce SET that F1 and F3
    report beside them. The new measurement needs pythermalcomfort, which was blocked on this server on 2026-11-11
    (numba and Smart App Control) and is imported again since the author turned Smart App Control off on 2026-11-12
    (`TODO.md`).
  - **A2 (scientific, E-F1)**: in the real environment, EnergyPlus 25.1/25.2 computes the convective coefficient of
    the Pierce model without the term of the activity, 5.66·(met − 0.85)^0.39 (which it applies only to the standard
    environment), unlike its Engineering Reference and pythermalcomfort; above about 1.046 met that term is the larger
    one, so the agreement of E-F1 (the sample model is at 1.042 met in the Pierce model) holds near 1 met only. (i)
    Repeat E-F1 at 1.1 and 1.2 met and restrict the present statements to about 1 met (not blocked here any more, as
    A1); (ii) the choice of the reference SET of F1 and F3 together with decision 9 (Ruiji Sun).
  - **A4 (design, F1)**: a model prepared by `apply_athb_setpoints`, `apply_set_setpoints` or
    `apply_sun2026_setpoints` simulated without its hook (the EMS backend, or the API without hooks) runs without an
    error or a warning, with the setpoints of the ACCIS and the outputs of the hook at 0. (i) As now, documented; (ii)
    `run_ep` and `run_simulation` raise (EMS backend) or warn (API backend without a hook) when the model has the
    programs `ApplyHookSetpoints_<zone>`.
  - **A8 (design, F2)**: `drift_mode='window'` clips both setpoints to T_rm_in ± delta, and T_rm_in is the running
    mean of the operative temperature of the zone itself, so the dead band collapses to `delta_heat + delta_cool` (2 K)
    around the recent temperature of the zone (or to a point, with crossed thermostats, when the band of the comfort
    model is all out of the window), with much more heating or cooling, and the exposure can drift by only about
    (1 − α)·delta per day: a stricter control than `'rate'`. It is decision 6 of the author, implemented as written.
    (i) Document the collapse and its energy effect, and warn with `'window'`; (ii) redefine `'window'` to limit only
    the changes that move a setpoint farther than delta from T_rm_in, or to shift the whole band keeping its width;
    (iii) keep `'rate'` as the recommended mode (case (v) of the validation study uses it). The narrow window of
    finding A9 raises a `ValueError` since session 3.
  - **A15 (design, H3)**: the range of `long_term_range` of the long-term discomfort uses the minimum for heating and
    the maximum for cooling of EN 16798-1, Table B.2 (20–26 °C for category II) in all the timesteps, while the table
    gives seasonal one-sided design values (about 1.0 clo in winter and 0.5 clo in summer), so summer overcooling between
    20 and 23 °C and winter overheating between 24 and 26 °C count as comfortable. (i) State the limitation in section
    4.2.6 (and pair it with the overcooling indicator of F3); (ii) a seasonal variant with the cooling season of the
    ACCIS, once the author chooses a source for the missing bounds.
  - **A19 (design, G5)**: where the minimum (maximum) of the setpoints binds, the thermostat setpoint and the limit of
    the comfort band are both the limit (AHST = AHSTnoTol = AHSTmin), so the tolerance vanishes there, unlike the
    setpoints of the hooks (decision 23 of G1: the thermostats get the band plus the tolerance). (i) As now, documented
    (the hour counters at the limit); (ii) AHST = max(AHST, AHSTmin + AHSTtol) and ACST = min(ACST, ACSTmax +
    ACSTtol), with AHSTnoTol and ACSTnoTol bounded by the limits (changes the output IDFs with limits).
  - **A24 (bug, G4)**: in the models of `add_accis_to_idf` (the code of all the comfort standards), a zone switched to
    comfort standard 23 by editing `set ComfStand = 23` in its program `SetInputData_<zone>` stops EnergyPlus during
    the warm-up ("Variable = 'STATICACST' used in expression has not been initialized"), since only the zones of 23
    have the inputs `StaticAHST` and `StaticACST` (decision of G4: the zones of the other comfort standards do not get
    them, and their output IDFs do not change). (i) As now, documented in section 4.2.1 (session 3); (ii) give every
    zone of the models with the code of 23 the two inputs (changes the output IDFs of `add_accis_to_idf`, golden
    master s01–s06 and s09); (iii) initialise both global variables in a program at the beginning of each environment
    (changes them too).
  - **A25 (design, G4)**: a `modify_accis` call that changes the outdoor metric of another zone without `epw`
    rewrites the programs of the outdoor metric beginning with PMOT, so the zones of JPN Aqilah 2025 move silently from
    the running mean of the weather file to the RMOT of EnergyPlus (about 21 % low on the first day, B4-1), without the
    warning of RMOT, and the warning that is given says that `rmot_alpha` begins with PMOT, which is wrong for those
    zones. (i) Give the warning of RMOT whenever the model has zones of 23 and its programs stop beginning with a
    weather file, and leave those zones out of the warning of PMOT; (ii) keep the start with the weather file (do not
    rewrite without `epw` when the programs can be kept, or ask for `epw`); document it in `modify_accis`.
- Owner: the author (A1 and A2 with Ruiji Sun, as decision 9).
- Provisional decision (pending author until 2026-11-12): nothing changed but the documentation of A24 (section 4.2.1).
- Status: answered on 2026-11-12 (A1 (i); A2 (i) and (ii); A4 (ii); A8 (i) and (iii); A15 (i) and (ii); A19 (ii); A24
  (ii); A25 (i); decided by Claude Code for the author).
- Verdict (2026-11-12), by finding:
  - **A1**: option (i). The hooks keep the conversion with 1.8 m² (`MET_ACTIVITY_LEVEL`). The activity level of a People
    object is the heat of an activity that the user knows in met, which the documentation of EnergyPlus relates with
    58.2 W/m² and 1.8 m² (Input Output Reference 25.2, 1.14.2.1.10, as the decision of F1 records), the convention of
    ISO 7730 and ASHRAE 55 and of the other hooks of accim; `set_tmp` takes the metabolic rate in met (its own body
    surface area changes nothing at 0.001 K, E-F1), and the SET of the database of the causal model was calculated with
    the metabolic rate of its records (the verdict on the SET of the indicators, below). So the metabolic rate of the
    hook must be that of the activity, and the 1.8258 m² are a detail of the Pierce model of EnergyPlus, which reads
    1.43 % less met from the same schedule. To do (the entry of E-F1 of `TODO.md`): E-F1 also with met =
    activity/(58.2·1.8258), which compares both models with the same inputs, and the effect of the convention of accim
    reported apart; the sentence of section 4.9.2 on "the body surface area of 1.8 m² with which EnergyPlus gives the
    activity per person" corrected (true of its Fanger and KSU models, not of its Pierce model); the entries of E-F1 and
    F1 of this file, sections 4.9.2 and 4.9.3, `CHANGELOG.md` and the values of `tests/core/test_pierce_set.py` updated.
    Done on 2026-11-12 (the entry "E-F1 measured again" above: the conversion changes the SET by 0.01 to 0.02 K on
    average).
  - **A2**: options (i) and (ii). (i) E-F1 is repeated at 1.1 and 1.2 met (for instance, 115 and 126 W/person) with both
    clothing levels, and `tests/core/test_pierce_set.py` takes the activity level as a parameter; until then, the
    statements of E-F1 and F1 ("within 0.2 K standing and 0.35 K sitting", −0.08 and −0.155 K) hold near 1 met only, and
    the documentation says so, and that the code of EnergyPlus 25.1 and 25.2 follows the program of ASHRAE 55-2017,
    Appendix D, whose real environment has no term of the activity in the convective coefficient, unlike its Engineering
    Reference (19.1.4, equations 19.27 and 19.28) and unlike pythermalcomfort. (ii) The reference SET of F1 and F3 is
    that of pythermalcomfort (the verdict on the SET of the indicators, below). The difference between the code of
    EnergyPlus and its Engineering Reference is worth an issue in the repository of EnergyPlus
    (NatLabRockies/EnergyPlus) once it is measured: its draft, with the measurement, is part of the task, and the author
    posts it. Measured on 2026-11-12 (the entry "E-F1 measured again" above): standing, the SET of pythermalcomfort is
    0.33 K below that of EnergyPlus at 1.1 met and 0.94 to 0.97 K at 1.2 met, and 0.05 to 0.06 K at the three activity
    levels without that term; the draft of the issue is `notes/BORRADOR_issue_EnergyPlus_SET_Pierce_2026-11-12.md`.
  - **A4**: option (ii). A model with the programs `ApplyHookSetpoints_<zone>` was prepared for a hook, and without it
    its results are those of the comfort standard of its zones, with the outputs of the hook at 0: `run_ep` raises a
    `ValueError` with the EMS backend (its default), which cannot run a hook, naming the models and
    `run_ep(backend='api', hooks=[...])`; with the API backend (`run_ep`, `run_simulation` and `run_simulations`), a
    warning when no hook that runs before the programs (`runs_before_programs`) is given. It completes the clear error
    that the prompt of F1 asked for comfort standard 24 without the API backend. The test of both backends without the
    hook (`test_without_the_hook_both_backends_give_the_same_results_with_comfort_standard_24`) checks the error and the
    warning instead. The EMS output of the timesteps without the setpoints of the hook, which the finding gives as
    optional, is not added: the models simulated out of accim stay documented (sections 4.9.1 and 4.9.3). Implemented
    on 2026-11-12 (`DEVLOG.md`; section 48 of `CAMBIOS_CODIGO_v1.2.0.md`), with the choices of the entry "The
    implementation of the decisions of 2026-11-12" at the top of this file.
  - **A8**: options (i) and (iii); option (ii) is not done in accim 1.2.0. `'window'` stays as decision 6 defines it (it
    is implemented and tested), as an experimental mode: section 4.2.7 and the docstring of
    `accim.sim.ems.drift_limiter` say that both setpoints follow the recent temperature of the zone itself, that the
    dead band is `delta_heat` + `delta_cool` at most (2 K by default), what that costs (the measurements of the finding:
    the heating energy of April of the sample model in Seville, from 125.9 to 32 488 kWh) and that the exposure can then
    drift by about (1 − `alpha_indoor`)·delta per day; `AddAccis` and `modify_accis` warn when a zone gets
    `drift_mode='window'`; and `'rate'` is the recommended mode (in the documentation, and in case (v) of the validation
    study). The reason: the source of F2 supports the rate (the changes of the setpoints spread over a couple of weeks:
    Parkinson et al., 2020, section 4.3.2), while the window and its 1.0 K have no source (they are values that the
    proposal of block F chose for the author to correct, §6.6), and no paper read gives another rule either, so a new
    definition would be an invented one. If the validation study needs a window, it is designed then with its authors.
    Implemented on 2026-11-12 (`DEVLOG.md`; section 50 of `CAMBIOS_CODIGO_v1.2.0.md`), with the measurements made
    again that day.
  - **A15**: options (i) and (ii). (i) Section 4.2.6 and the docstring of `accim.sim.ems.long_term_discomfort` say that
    `('en16798', category)` takes the two design values of Table B.2 (the minimum of the heating season, with about 1.0
    clo, and the maximum of the cooling season, with about 0.5 clo) as a constant range of all the timesteps, so the
    summer hours that are too cold and the winter hours that are too warm within it count as comfortable, and point to
    the overcooling indicator of F3. (ii) The source of the missing limits is the standard itself: EN 16798-1:2019,
    Table B.5 (see "What was checked" above). A seasonal range is another value of `long_term_range` (the constant one
    does not change), with the limits of that table and the season of each day from the running mean of the outdoor
    temperature of the standard, θrm: the heating season below 10 °C, the cooling season above 15 °C, and between them
    the lower limit of the heating season and the upper limit of the cooling season, as the note of the table allows
    (**[inferred]** from that note and from CEN/TR 16798-2:2019, 7.2.2 and the remarks on Figure B.1), in the EMS
    counters and in the functions of the postprocessing. A P2 task, not needed to release 1.2.0. Both implemented on
    2026-11-12 (`DEVLOG.md`; section 53 of `CAMBIOS_CODIGO_v1.2.0.md`), with the choices of the entry "The
    implementation of the decisions of 2026-11-12" at the top of this file.
  - **A19**: option (ii). The minimum and the maximum are limits of the comfort band (finding B5-1: the minimum is a
    limit of the setpoint without the tolerance), so the thermostats get them with the tolerance, as every other
    setpoint of the ACCIS and as those of the hooks (decision 23 of G1): AHSTnoTol = max(AHSTnoTol, AHSTmin) and
    ACSTnoTol = min(ACSTnoTol, ACSTmax), as now, and AHST = max(AHST, AHSTmin + AHSTtol) and ACST = min(ACST, ACSTmax +
    ACSTtol), exact after the rounding (decision 21: the rounded setpoints are AHSTmin + AHSTtol and ACSTmax + ACSTtol
    where they bind). With the thermostat on the limit itself, the operative temperature settles on the limit of the
    band, and the hour counters, the long-term discomfort and the hours below the temperature of the minimum
    (`report_hours_below`, the use for which B5 was proposed) count the decimals of the control as discomfort, which is
    what the tolerance is for. The thermostats still respect the limits (0.1 K within them with the default tolerance),
    and nothing changes with `setpoint_tolerance=0`. The limits are new in 1.2.0, so no released output changes. The
    comparison of S1 follows it (its verdict below), and so do the documentation (section 4.2 and the module
    `accim.sim.ems.setpoint_limits`), check 5 of `verify_accim_simulation` and `tests/core/test_setpoint_limits.py`.
    Implemented on 2026-11-12 (`DEVLOG.md`; section 45 of `CAMBIOS_CODIGO_v1.2.0.md`), with the choices of the entry
    "The implementation of the decisions of 2026-11-12" at the top of this file.
  - **A24**: option (ii). Every zone of a model with the code of JPN Aqilah 2025 (its subprograms `SetAST_CS23_<chunk>`)
    gets the inputs `StaticAHST` and `StaticACST` in its program `SetInputData_<zone>`, with the defaults (20 and 28 °C)
    in the zones of the other comfort standards, which do not read them. The zones share those global variables, so a
    program that initialised them (option (iii)) would leave a zone switched by hand with the values of the zone that
    ran before it; and the documentation says that the models of `add_accis_to_idf` have the code of all the comfort
    standards, so they must work with any of them in any zone. The output IDFs of `add_accis_to_idf` change by two lines
    in each zone (the golden master s01–s06 and s09 updated, only additions; G4 already changed them, and comfort
    standard 23 is new in 1.2.0, so nothing released changes); the models of `AddAccis` with other comfort standards
    have not that code and do not change. It replaces the part of the decision of G4 that left the zones of the other
    comfort standards without the inputs, and the warning that session 3 wrote in section 4.2.1. Implemented on
    2026-11-12 (`DEVLOG.md`; section 46 of `CAMBIOS_CODIGO_v1.2.0.md`).
  - **A25**: option (i). When a call of `modify_accis` without `epw` writes again the programs of the outdoor metric of
    a model that began with the values of a weather file, and the model has zones of JPN Aqilah 2025, it gives the
    warning of RMOT (their code reads the RMOT of EnergyPlus again, about 21 % low on the first day), and those zones
    are left out of the warning of the metrics that begin with PMOT; documented in `modify_accis`. It is what accim does
    with the custom model in the same case (decision D3: without the weather file, the fallback, with a warning) and
    what G4 decided for 23 (RMOT without the weather file, with a warning): the fault is the missing warning and the
    wrong one. An error, or keeping programs that the call must write again (option (ii)), would treat these zones
    unlike those of the custom model. Implemented on 2026-11-12 (`DEVLOG.md`; section 49 of
    `CAMBIOS_CODIGO_v1.2.0.md`).

### 2026-11-11 — S4: how the indicators of the causal band are given with the SET of pythermalcomfort
- Context: decision 9 (provisional, the entry "F3: the SET of the indicators of the causal band" below; task S4 of
  `notes/COPILOT_SIGUIENTE_SESION.md`): keep the Pierce SET of EnergyPlus and add, behind an optional argument off by
  default, the same indicators with the SET of pythermalcomfort, through `set_of_results` (G3) and the inputs that
  E-F1 compared. It does not say where the argument goes, how the inputs of the occupants are given, where the
  conditions of the zones come from, nor how the rows of the CSV files are matched with those of the table.
- Why it matters: `set_of_results` takes constant inputs of the occupants (those of a hook), while E-F1 took the
  values of the schedules of the People objects in each timestep, as EnergyPlus does; and `Table` drops the mean
  radiant temperature and the relative humidity with `standard_outputs=True` (and adds them up over the timesteps of
  each hour with `frequency_agg_func='sum'`).
- Options considered: (i) the argument `pythermalcomfort_set` of
  `accim.data.postprocessing.indoor_adaptation.table_indicators` only (not of `Table` nor of the GUI): a dict with
  `met`, `clo`, `air_speed` and, optionally, `position` (the posture of the hooks by default), or a hook of the SET
  with them; the SET of `set_of_results` of the outputs *Zone Mean Air Temperature*, *Zone Mean Radiant Temperature*
  and *Zone Air Relative Humidity* of each zone, keyed by its name in the table, in each row of the CSV file of each
  simulation (the column `Source` with `.csv`, in the current folder), averaged over the rows of the CSV file of each
  row of the table (as `Table` averages the Pierce SET; the hour of each row as `Table` gives it); the columns
  `<zone>_Mean SET_pythermalcomfort (°C)`, `<zone>_Mean TSV_causal_pythermalcomfort` and `<zone>_Hours In / Above /
  Below Causal Band_pythermalcomfort (h)` and `(%)` after those of each zone and of the building; NaN, with a
  warning, for the zones without those outputs (such as those that `Table` names after their spaces); a `ValueError`
  if a CSV file is not found (implemented); (ii) the inputs of the occupants of each row from the schedules of the
  People objects (their outputs *Schedule Value*, as E-F1), which cases (iii) and (iv) of the validation study need
  (a seasonal clothing insulation, the dynamic clothing model): it needs those outputs requested and the People
  objects of each zone; (iii) an argument of `Table` too (and its box in the GUI); (iv) the conditions of the zones
  from the columns of the table.
- Owner: the author (with the answer of Ruiji Sun on decision 9).
- Provisional decision (pending author until 2026-11-12): option (i) implemented provisionally: off by default, the
  other indicators and the outputs do not change.
- Status: answered on 2026-11-12 (accepted as implemented, and option (ii) added; decided by Claude Code for the
  author).
- Verdict (2026-11-12): option (i), accepted as implemented and no longer provisional, with option (ii) as another value
  of the same argument; options (iii) and (iv) are not done. With the verdict on the SET of the indicators (the entry of
  F3 below), the indicators of `pythermalcomfort_set` are those of reference of the causal band, so they must be able to
  take the inputs of the occupants that the hook of comfort standard 24 takes: besides constant inputs (a dict, or a
  hook), the values of the People objects of each zone in each row of the CSV file (their activity level, clothing
  insulation and air velocity, as E-F1 read them and as the hook reads them with `met`, `clo` and `air_speed` None),
  which cases (iii) and (iv) of the validation study need; the outputs that it needs are requested with those of
  `add_thermal_comfort_outputs`. The argument stays in `table_indicators`: `Table(indoor_adaptation_indicators=True)`
  keeps giving the indicators that need nothing but EnergyPlus, and neither `Table` nor the GUI get the argument (option
  (iii)) until someone needs it; and the conditions of the zones are not taken from the columns of the table (option
  (iv)), which drop the mean radiant temperature and the relative humidity and add up the timesteps of each hour.
  Option (ii) implemented on 2026-11-12 (`DEVLOG.md`; section 52 of `CAMBIOS_CODIGO_v1.2.0.md`), with the choices of
  the entry "The implementation of the decisions of 2026-11-12" at the top of this file.

### 2026-11-11 — S1: the details of the comparison of the minimum and maximum with the setpoints of the comfort model
- Context: decision 19 (the verdicts of 2026-11-11 in [[decisions.md]]; task S1 of `notes/COPILOT_SIGUIENTE_SESION.md`)
  replaces the comparison with `ACSTaul`/`AHSTall` by option (ii): with the weather file, the setpoints of the comfort
  model of each zone with `accim.sim.preview.compute_setpoints`, and a warning for each zone whose minimum is at or
  above the lowest cooling setpoint, or whose maximum is at or below the highest heating setpoint, with the value, the
  first date and the number of days; the zones that `compute_setpoints` does not cover are left out with a debug
  message. It does not say which setpoints, which days, nor when `modify_accis` compares them.
- Why it matters: what the warning reports, and when it is given.
- Options considered: (i) the setpoints of the thermostats (`ACST`/`AHST`, with the tolerance, rounded: where they
  cross, the heating setpoint of the thermostats is at or above the cooling one), by timestep, with the timesteps per
  hour of the model, from the first day of its first `RunPeriod` to its last day (to the end of the year if the run
  period goes on in the next one), including the first timestep of the run period, whose running means are 0 in the
  EMS as in EnergyPlus; `modify_accis` compares whenever the model has a minimum or a maximum (given in the call or
  before) and `epw` is given; the zones left out: those whose setpoints a hook gives and those with the limiter of the
  drift of the setpoints (their setpoints are not those of `compute_setpoints`), and those whose arguments it rejects
  (with the debug message of the logger `accim.sim.ems.setpoint_limits`, the first use of `logging` in accim)
  (implemented); (ii) the setpoints without the tolerance (`ACSTnoTol`/`AHSTnoTol`, the comfort band), which cross
  later; (iii) the whole year of the weather file, whatever the run period; (iv) leave out the first timestep of the
  run period.
- Owner: the author.
- Provisional decision (pending author until 2026-11-12): option (i) implemented provisionally
  (`accim.sim.ems.setpoint_limits.warn_crossed_setpoint_limits`): it only adds warnings.
- Status: answered on 2026-11-12 (accepted as implemented, with the change of the verdict of finding A19; decided by
  Claude Code for the author).
- Verdict (2026-11-12): option (i), accepted as implemented, with the change that the verdict of finding A19 brings. The
  thermostats are what EnergyPlus gets, so the setpoints compared are theirs (with the tolerance, rounded), not the
  limits of the comfort band (option (ii)); the days are those of the run period of the model, which is what is
  simulated (option (iii) would warn of days that the model does not simulate); and the first timestep stays (option
  (iv) would hide a crossing that the EMS of the simulation gives too, with the same running means of 0). With the
  verdict of A19 (the entry of the self-audit above), the heating setpoint of the thermostat on the minimum is AHSTmin +
  AHSTtol and the cooling one on the maximum is ACSTmax + ACSTtol, so the warning compares these values with the cooling
  and heating setpoints of the comfort model.

### 2026-11-11 — Comfort standards 9 and 10 (IND IMAC R 7DRM and 30DRM): their running means, and the heating setpoint of 9 in comfort mode 1
- Context: the review of Claude Science of 2026-11-11 (`notes/TRASPASO_ClaudeScience_2026-11-11_v01.md` §2.1)
  checked the source of comfort standards 9 and 10, Rawal et al. (2022), Building and Environment 219, 109187
  (doi:10.1016/j.buildenv.2022.109187), Fig. 15: model A, Tneut = 0.39·Tout-7DRM + 18.42, with the simple mean of the 7
  previous days (the paper tells it apart from the weighted one, Tout-7DRM-W), and model B, Tneut = 0.42·Tout-30DRM +
  17.60. In accim the coefficients, the bands and the applicability limits are right, but the metrics are swapped: 9
  (7DRM) uses PMOT, the simple mean of 30 days of EnergyPlus, and 10 (30DRM) uses RMOT, the exponential running mean
  with α = 0.8 of EnergyPlus (`SetComfTemp` uses PMOT for both). In comfort mode 1 of 9, out of the applicability
  limits, the heating setpoint is `PMOT*0.078+23.25+2.72` (category 80) or `+1.5` (90), that of cooling, where comfort
  mode 0 of 9 and comfort mode 1 of 10 use the minus sign. The static equation 0.078·T + 23.25 could not be verified
  (it is not in Manu et al., 2016; probably the National Building Code of India 2016, not in the library). The
  analysis is in the entry of `TODO.md`.
- Why it matters: the setpoints of 9 and 10 follow other outdoor temperatures than those of their models, and the
  heating and cooling setpoints of 9 in comfort mode 1 are equal (but the tolerances) out of the limits; fixing them
  changes the results of 9 and 10 and their output IDFs.
- Options considered: (i) the recommendation of the review: 10 with PMOT (exactly the 30DRM); 9 with the arithmetic
  mean of the 7 previous days of the machinery of B1 (`'ndrm'`, 7 days, started from the weather file; without it, the
  start of B1); `SetComfTemp`, the setpoints and `CountHours` consistent; the minus sign in comfort mode 1 of 9; the
  golden master updated; `CHANGELOG.md` (Fixed) with a note of migration (the results published with accim 1.1.0 or
  earlier are reproduced with those versions); and, with the metrics corrected, the outdoor mean of the static line
  checked in its source (in 10 it reads RMOT today); (ii) keep them as they are, documented; (iii) fix the sign only.
- Owner: the author.
- Provisional decision (pending author until 2026-11-12): the author decided on 2026-11-11 not to change them in session
  3 (`notes/COPILOT_SIGUIENTE_SESION.md` §2, rule 7): nothing was changed.
- Status: answered on 2026-11-12 (option (i); decided by Claude Code for the author).
- Verdict (2026-11-12): option (i), the whole recommendation of the review, in accim 1.2.0. Checked again in Rawal et
  al. (2022) (see "What was checked" above): model A (0.39·T + 18.42) is defined with the 7-day running mean of the
  outdoor temperature and model B (0.42·T + 17.60) with the 30-day one, neither of them weighted, so comfort standard 10
  reads `PMOT` (the 30-day mean of EnergyPlus) and 9 the arithmetic mean of the 7 previous days of the machinery of B1
  (`'ndrm'` with 7 days, beginning with the values of the weather file; without it, the start of B1, with its warning);
  `SetComfTemp`, the setpoints and `CountHours` agree; the heating setpoint of comfort mode 1 of 9 out of the limits
  takes the minus sign; and the line 0.078·T + 23.25 reads `PMOT` in 10 too, as in 7, 8 and 9 (the 30-day running mean
  of the model of the air-conditioned buildings of the National Building Code of India 2016, according to secondary
  sources: to be checked in the code if the author gets it). Keeping them (option (ii)) would leave two comfort
  standards that do not follow the models of their names, and the sign alone (option (iii)) would leave the metrics. The
  golden master is updated, and `CHANGELOG.md` (Fixed) has the note of migration: the results of comfort standards 9 and
  10 change, and those published with accim 1.1.0 or earlier are reproduced with those versions. Rule 7 of the
  instructions of session 3, with which the author kept them unchanged, was for that session only.
- Implemented on 2026-11-12 (`DEVLOG.md`; `CHANGELOG.md`, Fixed; section 44 of `CAMBIOS_CODIGO_v1.2.0.md`;
  `tests/core/test_imac_r.py`), with the choices of the entry "The implementation of the decisions of 2026-11-12" at
  the top of this file.

### 2026-11-10 — F3: the SET of the indicators of the causal band
- Context: the proposal of block F (§4 F3) asks for the hours within the causal band of every model; the SET can be
  that of the Pierce model of EnergyPlus (any model, with the outputs of `add_thermal_comfort_outputs`) or that of
  pythermalcomfort of the hook of comfort standard 24 (`SET_<zone>`, only in its simulations).
- Why it matters: the SET of the hook is 0.08–0.155 K below that of EnergyPlus on average (E-F1, F1), so the hours of
  the band of a simulation of comfort standard 24 differ slightly between both.
- Options considered: (i) the SET of EnergyPlus for every simulation (implemented: the same measure for every model;
  the hook still reports its own hours, `HoursInCausalBand_<zone>`); (ii) the SET of the hook where it exists.
- Review (2026-11-11, the handoff of Claude Science, `notes/TRASPASO_ClaudeScience_2026-11-11_v01.md` §2.3 and
  §3, #9): pending a question for Ruiji Sun: the text of Sun, Brager & Schiavon (2026) does not say which
  implementation of the SET they used. Until the answer, keep the Pierce SET of EnergyPlus as the SET of the
  indicators, and report also the indicators of the SET of pythermalcomfort (recalculated with `set_of_results`):
  E-F1 measured differences of −0.045 K on average and 0.18–0.20 K at most standing, and −0.12 K and 0.32–0.34 K
  sitting, of the order of what moves the hours near the limits of the band of 19–28 °C. Done provisionally in
  task S4 of the session of 2026-11-11.
- Owner: the author, with Ruiji Sun.
- Provisional decision (pending author until 2026-11-12): option (i) implemented provisionally, and the indicators of
  the SET of pythermalcomfort as an option (task S4 of the session of 2026-11-11).
- Status: answered on 2026-11-12 (changed: the SET of pythermalcomfort is the reference; decided by Claude Code for the
  author).
- Verdict (2026-11-12): the reference SET of the causal band is that of pythermalcomfort (`set_tmp`) in every
  simulation, and the Pierce SET of EnergyPlus stays as the indicator that every model has without pythermalcomfort. The
  paper builds its model with the SET of the ASHRAE Global Thermal Comfort Database II, version 2.1, and describes no
  calculation of its own, and the script that makes that version of the database calculates its column `set` with
  `set_tmp` of pythermalcomfort, from the air and mean radiant temperatures, the air speed, the relative humidity, the
  metabolic rate and the clothing insulation of each record, with the defaults of the function, and the earlier paper of
  the same authors took that column as its SET (see "What was checked" above): so that is the SET of the paper
  (**[inferred]**: its authors are of the Center for the Built Environment, which maintains both the database and
  pythermalcomfort). Hence: comfort standard 24 is right as it is (its hook inverts the SET of pythermalcomfort); the
  indicators of reference of the causal band are those of the SET of pythermalcomfort (the outputs of the hook in the
  simulations of comfort standard 24, and `table_indicators(..., pythermalcomfort_set=...)` in any simulation: the
  verdict of S4 above), and the validation study reports them, with those of the Pierce SET beside them; the Pierce SET
  approximates it near 1 met (E-F1: within 0.2 K standing) and is higher above about 1.05 met, where the code of
  EnergyPlus has not the term of the activity of the convective coefficient (finding A2: tenths of a kelvin at 1.1 and
  1.2 met, to be measured; measured on 2026-11-12, 0.33 K at 1.1 met and 0.94 to 0.97 K at 1.2 met, standing: the entry
  "E-F1 measured again" above; the causal TSV changes by 0.11 per kelvin). No output or column changes its name, and
  `Table(indoor_adaptation_indicators=True)` does not change; the documentation (sections 4.7.6, 4.9.2 and 4.9.3) and
  the docstrings stop calling the indicators of pythermalcomfort provisional, and say which SET is the reference. The
  database calculated its SET with the default posture of `set_tmp` (standing), and the hooks of accim sit the occupants
  with 1.2 met or less (the decision of G3, not reopened), 0.03 to 0.07 K lower: it is documented, and
  `position='standing'` gives that of the database. The confirmation of Ruiji Sun is still worth asking (that the SET of
  the paper is the column `set` of the database), but nothing waits for it: with another answer, this verdict is
  reviewed. The documentation and the docstrings say so since 2026-11-12 (`DEVLOG.md`; section 51 of
  `CAMBIOS_CODIGO_v1.2.0.md`).

### 2026-11-10 — F3: the static reference of case (i) of the validation study
- Context: the design of the study (§4 F3) has the case "(i) referencia estática PMV (24–26 / 20–22 °C)".
- Why it matters: accim has the PMV setpoints of `apply_pmv_setpoints` (category II: −0.5 and 0.5), the static
  setpoints of comfort mode 0 of the comfort standards (those of ISO 7730 of categories 80 and 90 are 25 and 27 °C or
  24 and 26 °C for cooling, and 19 and 22 °C or 20 and 23 °C for heating), and fixed thermostats.
- Options considered: one of them, or fixed setpoints of 24–26 °C and 20–22 °C (which accim would set with the static
  setpoints of a comfort standard defined by its data, section 4.2.5).
- Review (2026-11-11, the handoff of Claude Science, `notes/TRASPASO_ClaudeScience_2026-11-11_v01.md` §3, #12):
  a decision of the author with Ruiji Sun. Recommendation: (a) the PMV setpoints of `apply_pmv_setpoints`,
  category II (±0.5), as the reference of a "fixed PMV" (question 1 of `01_informe/propuesta_paper_RuijiSun_v02.md`
  of the folder *Indoor adaptive setpoints* of the author); (b) besides, fixed static setpoints of EN 16798-1:2019,
  Table B.2, category II (offices, 20 and 26 °C).
- Owner: the author, with Ruiji Sun.
- Provisional decision (pending author until 2026-11-12): section 4.7.6 of the detailed use lists the first two; no
  simulation run (`TODO.md`).
- Status: answered on 2026-11-12 (both references of the recommendation of the review; decided by Claude Code for the
  author).
- Verdict (2026-11-12): both references of the recommendation of the review, as the position of the author for the study
  (to be agreed with Ruiji Sun before its simulations; nothing of accim 1.2.0 depends on it): (a) the PMV setpoints of
  `apply_pmv_setpoints`, category II (PMV ±0.5), the "fixed PMV" reference, which is the comparison of the paper itself
  (it measures its band against that of the PMV model, 24 to 26 °C, §4.3); and (b) fixed setpoints of 20 and 26 °C (EN
  16798-1:2019, Table B.2, category II: the minimum of the heating season and the maximum of the cooling season,
  which are also the lower limit of the heating range and the upper limit of the cooling range of its Table B.5 for the
  energy calculations), the usual static baseline, which accim sets as the static setpoints of a comfort standard
  defined by its data (section 4.2.5) in comfort mode 0. The static setpoints of comfort mode 0 of the built-in comfort
  standards are not a reference of the study. The other choices of the study that the review proposed are taken with it
  (the entry of the study in `TODO.md`): the climates, Seville and a hot and humid one, Singapore, unless Ruiji Sun
  prefers a humid one with a heating season (Shanghai or Ningbo); the clothing insulation by season of case (iii), 1.0
  and 0.5 clo with the cooling season from day 121 to 274, and the dynamic clothing model as a sensitivity; and the air
  speeds of case (iv), 0.6, 0.9 and 1.2 m/s (those of Table B.4 of EN 16798-1) in the occupied hours of the cooling
  season, besides 0.1 m/s.

## 2026-11-11 — The verdicts on the 23 provisional decisions of the session of the review v04

- **Status**: accepted (the verdicts of the review of Claude Science of 2026-11-11,
  `notes/TRASPASO_ClaudeScience_2026-11-11_v01.md` §3, made binding by the task of the author of 2026-11-11,
  `notes/COPILOT_SIGUIENTE_SESION.md` §1 and §4)
- **Context**: the session of the review v04 (2026-11-10 and 2026-11-11,
  [[INFORME_SESION_v1.2.0_2026-11-10_2.md]]) left 23 decisions taken provisionally in [[questions.md]], each with the
  most conservative, backward-compatible option. The review of Claude Science of 2026-11-11 gave a verdict on each
  one (handoff §3): accept as implemented (some with an instruction), change, or wait for the author with Ruiji Sun.
- **Decision**: 18 are accepted as implemented, four of them with an instruction done in task S5 of the session of
  2026-11-11: #1 (H6, an example of a clothing function of the column `'Tout'`), #7 (H2, the absolute path of the CSV
  file of T0, and a relative mode as a P2 entry of `TODO.md`), #16 (F1, a clear error for comfort modes 0 and 3 of
  comfort standard 24) and #22 (G4, the one-day delay of the native RMOT in the first timestep of each day); 3 are
  changed: #13 (F2, the reference of the rate: task S3), #19 (G5, the warning of verdict 13: task S1) and #20 (G5, the
  static setpoints of Qatar: task S2); #9 (F3, the SET of the indicators) and #12 (F3, the static reference of case (i)
  of the validation study) stay open in [[questions.md]], pending the author with Ruiji Sun (#9 done provisionally in
  task S4; both decided on 2026-11-12: the decisions of 2026-11-12 above). The 21 entries of [[questions.md]] are below,
  moved as they were, with their verdicts (numbered as in the handoff §3, in the order of [[questions.md]], newest
  first).
- **Consequences**: the decisions of 2026-11-10 that said "provisional" are final, but for the changed details (tasks
  S1 to S3, and the instructions of S5) and the two open questions; the tasks are those of
  `notes/COPILOT_SIGUIENTE_SESION.md` §6.

### 2026-11-10 — H6: the outdoor temperature of the functions of the clothing insulation, and their CSV files
- Context: the decision of A5 in v04 §6 is `clothing_insulation=callable`, written as a `Schedule:File` generated from
  the weather file with `accim.sim.preview.outdoor_metrics` (the TODO says `callable(rmot) -> clo`; v03 says "a
  callable that maps an outdoor-temperature pandas Series to clo values"). Neither says which temperature, with which
  alpha, how the function is called, nor where the file goes.
- Why it matters: the clothing insulation of the occupants of each hour, and the files that the models read.
- Options considered: (i) the function receives a pandas Series with the hourly values of a column of
  `outdoor_metrics(epw)` with its defaults (α = 0.8, 30 days), `clothing_outdoor_metric='RMOT'` by default (the
  running mean of EN 16798-1, B.1), and must return one value per hour (no element-wise fallback, so that a function
  of one value fails with a message instead of being called 8760 times); `epw` required; the values must be at least
  0 clo, with the warnings of the parametric parameter `clothing_insulation` (0–2 clo, ISO 7730; 1.5 clo, ASHRAE 55);
  the CSV file in the folder of the model, named `Sch_Clo_<people>_<weather file>_<8 characters of the SHA-1 of the
  values>.csv`, so that other values (or other models in the folder) do not replace the file that a model reads; the
  GUI takes numbers only (implemented); (ii) the whole DataFrame of `outdoor_metrics` as the argument; (iii) alpha and
  days of the metric as arguments.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (`accim.sim.apmv.clothing_insulation_values`).
- Status: answered on 2026-11-11 (accepted with an instruction; handoff §3, #1).
- Verdict (handoff §3, #1): Accepted, with an instruction: add to the documentation an example of a clothing function that uses the column `'Tout'`, for the models of the outdoor air temperature at 6 a.m. (Schiavon & Lee 2013, equation 4; ASHRAE 55-2020, Figure 5-1); done in task S5 of the session of 2026-11-11.

### 2026-11-10 — H5: the schema of the key regimes of the YAML files of the comfort standards
- Context: decision 4 of v04 §6 gives the key `regimes:` "with the same schema as CustomRegime of B2 (slope, intercept,
  offsets, limits, condition, outdoor_metric optional)", and says that a scalar `comfort_temperature` is a single regime
  'always'. It does not say whether the offsets are required, which conditions a comfort standard can have, or what
  applies when no condition holds.
- Why it matters: the custom model falls back on its scalar arguments when no regime holds; a comfort standard has no
  such arguments (its zones have those of the custom model, which are not its coefficients).
- Options considered: (i) the eight coefficients required, as in `CustomRegime` (no defaults); `condition`,
  `outdoor_metric`, `alpha` and `days` optional; the last regime must be 'always'; the conditions 'hvac_off' and
  'hvac_on' rejected (they read the HVAC system of the model in mixed mode, not the comfort model, and would make a
  comfort standard depend on the script type) (implemented); (ii) offsets 0 by default; (iii) allow every condition and
  check the mixed mode when the output IDFs are written.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (`accim.sim.standards.definition_from_mapping` and
  `ComfortStandardDefinition`).
- Status: answered on 2026-11-11 (accepted; handoff §3, #2).
- Verdict (handoff §3, #2): Accepted: a comfort standard must not depend on the script type (the HVAC system of the model).

### 2026-11-10 — H5: the EMS code of a comfort standard with regimes
- Context: decision 4 of v04 §6 does not say how the EMS selects the regime of a comfort standard.
- Why it matters: the branches of a registered comfort standard had its numbers written in them; with regimes, they
  change in each timestep.
- Options considered: (i) the code of the custom model: the branches read its inputs (`Tout_metric*m+n`,
  `CustAST_ACSTaul`..., the offsets of each category plus `CustAST_ACSToffset` and `CustAST_AHSToffset`), the zones get
  the program `SelectCustomRegime_<zone>` with the regimes of the comfort standard, and the outdoor metric is always
  `Tout_metric`, so the model has the EMS code of the outdoor metric also with 'pmot' and 'rmot' (implemented; a
  comfort standard with one regime 'always' without its own metric keeps the code of before, numbers in the branches);
  (ii) a chain of branches per regime in each program of the ACCIS; (iii) native PMOT/RMOT in the conditions when no
  regime has its own metric. Also: the zones get the regimes of their comfort standard whatever `custom_regimes` (that
  of the custom model), and lose them when `modify_accis` or the parameter `comfort_standard` gives them another comfort
  standard (`accim.sim.ems.custom_regimes.set_standard_regimes`); `modify_custom_regime` of the parametric module
  changes those of the custom model only.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (`accim.sim.ems.standard_lines.uses_regimes`).
- Status: answered on 2026-11-11 (accepted; handoff §3, #3).
- Verdict (handoff §3, #3): Accepted as implemented.

### 2026-11-10 — H5: the outdoor metric of a regime in the outputs, and the programs kept
- Context: decision 1 of v04 §6 (an outdoor metric per regime) proposes "a variable Tout_metric_<k> per metric" copied to
  `Tout_metric` by `SelectCustomRegime_<zone>`. `Tout_metric_<zone>` was already the EMS output of the outdoor metric of
  each zone (B1).
- Why it matters: the names, what `Tout_metric_<zone>` reports, and whether the programs of the outdoor metric, which
  begin with the values of the weather file, are written again when `modify_accis` changes other arguments.
- Options considered: (i) one variable per regime with its own metric, `ToutRegime_<regime>_<zone>` (and
  `RMOTr_<regime>_<zone>` for its own alpha), so that `Tout_metric_<zone>` keeps its name; after the chain of the
  regimes, `Tout_metric_<zone>` is the outdoor metric of the regime of the timestep; the programs are kept when they
  already calculate the outdoor metrics of the regimes of each zone, and written again otherwise (beginning with PMOT
  without `epw`, with a warning); a zone that leaves the custom model loses its regimes when one has its own outdoor
  metric (it would replace the `Tout_metric` that other comfort standards read), and keeps them otherwise, as before
  (implemented); (ii) one variable per distinct metric (`Tout_metric_<k>`), which would clash with the outputs of B1.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (`accim.sim.ems.outdoor_metric.zone_program_lines`).
- Status: answered on 2026-11-11 (accepted; handoff §3, #4).
- Verdict (handoff §3, #4): Accepted as implemented.

### 2026-11-10 — H3: the building type of long_term_range in categories III and IV
- Context: the decision of C2-1 (v04 §3.3, task H3) is `long_term_range=('en16798', category)`, with the constant
  limits of EN 16798-1:2019, Table B.2 (`accim.constants.EN16798_TABLE_B2`), whose minimum for heating differs between
  the residential and the office buildings in categories III (18.0 and 19.0 °C) and IV (16.0 and 18.0 °C).
- Why it matters: with `('en16798', 3)`, the lower limit is not defined by the category alone.
- Options considered: (i) `('en16798', category)` for categories I and II, whose limits are the same for both types,
  and `('en16798', category, building_type)` for any category, with a `ValueError` that lists both limits when the type
  is missing in categories III and IV (implemented: no limit is chosen for the user); (ii) the residential limits by
  default; (iii) the office limits by default.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (`accim.sim.ems.long_term_discomfort.long_term_limits`).
- Status: answered on 2026-11-11 (accepted; handoff §3, #5).
- Verdict (handoff §3, #5): Accepted: no limit is chosen for the user.

### 2026-11-10 — H3: the range of Method C on the scale of the PMV, and its output
- Context: decision 5 of v04 §6 asks for Method C in the models of `pmv_index` "with the limits pmv_heating_setpoint/
  pmv_cooling_setpoint without the tolerance and the PMV of the zone that the EMS already measures", wf =
  PPD(PMV)/PPD(PMV_limit), and a counter `PpdWeightedHours_<zone>`. With the aPMV and the ePMV, those setpoints are on
  the scale of the index, not of the PMV.
- Why it matters: the PPD of formula (5) of ISO 7730:2025 is that of the PMV; comparing the PMV with setpoints of the
  aPMV (or the PPD of an aPMV) mixes scales.
- Options considered: (i) the limits converted to the scale of the PMV with the inverse of the index, as the thermostats
  get their PMV setpoints (aPMV/(1 − λ·aPMV) with the λ of the timestep, or of each side with
  `adaptive_coefficient_by='pmv_sign'`; ePMV/e on the side where e applies), so that the PMV is outside the range when
  the index is outside the setpoints (implemented; with the PMV setpoints, the setpoints themselves); (ii) the index of
  the zone against its setpoints, with the PPD of the index (not a PPD of ISO 7730). Also: one output per zone with both
  periods added up, `PPD Weighted Hours_<zone>` (the decision names one counter; `ppd_weighted_hours` of D1 gives each
  period after the simulations), without a total of the building (the outputs of the setpoints based on the PMV have
  none; the parametric module takes one objective per zone); the PMV of the previous timestep, as the hour counters of
  the index; and, in the parametric module, `report_long_term_discomfort=True` with 'apmv setpoints' and 'epmv
  setpoints' adds Method C (before, it did nothing with them) instead of a new argument of its classes.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i), one output per zone without the building and the parametric argument implemented
  provisionally (`accim.sim.pmv_index.ppd_weighted_hours_lines`).
- Status: answered on 2026-11-11 (accepted; handoff §3, #6).
- Verdict (handoff §3, #6): Accepted: consistent with how the thermostats get their PMV setpoints.

### 2026-11-10 — H2: where the CSV file of T0 of te_ref_nl is written
- Context: verdict #8 (task H2) asks for "the daily (Tmax+Tmin)/2 of the current day from the EPW as a Schedule:File
  read by a Schedule Value sensor"; the Schedule:File object needs a CSV file and its path.
- Why it matters: the output IDFs must find the file when they are simulated (by `run_ep`, by the parametric module
  in temporary folders, or after they are moved).
- Options considered: (i) the folder of the model (that of its file, or the current folder of AddAccis, where it
  writes the output IDFs), with the absolute path in the object (implemented: the Input Output Reference recommends a
  full path; EnergyPlus 25.1 read a path of 139 characters, although the reference says 100 at most); (ii) a relative
  name (EnergyPlus 25.1 found it next to the IDF), which breaks when the IDF is simulated elsewhere; (iii) the folder
  of the weather file, which can be a shared library or the repository.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (`accim.sim.schedule_files`).
- Status: answered on 2026-11-11 (accepted with a note; handoff §3, #7).
- Verdict (handoff §3, #7): Accepted, with a note: document that the absolute path breaks when the IDF is simulated on another computer, and an optional relative mode in the future (a P2 entry of `TODO.md`); done in task S5 of the session of 2026-11-11.

### 2026-11-10 — H2: which models get the Schedule:File of T0
- Context: the programs of the outdoor metric of a model have the branch of every metric, and the parametric module
  changes the metric of the zones without the weather file (`param_accis.modify_CustAST_metric`).
- Why it matters: a model made with another metric and `epw` has no schedule; if a sample gives its zones
  `te_ref_nl`, T0 cannot be that of the day.
- Options considered: (i) the schedule only when a zone has `te_ref_nl` and the weather file is given, and programs
  that begin with the values of a weather file but do not read the sensor are written again, beginning with PMOT, with
  the warnings (implemented: the output IDFs of the other metrics do not get a schedule and a CSV file); (ii) the
  schedule in every model with the outdoor metric and the weather file.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally.
- Status: answered on 2026-11-11 (accepted; handoff §3, #8).
- Verdict (handoff §3, #8): Accepted as implemented.

### 2026-11-10 — F3: the definition of the overcooling
- Context: the proposal (§4 F3, a design decision) counts the "occupied hours with the operative temperature below the
  reference heating setpoint or, following Parkinson 2021, below 22 °C in the cooling season", without fixing the
  season of the first variant nor the reference setpoint.
- Why it matters: in the heating season, the hours below a heating setpoint are underheating, not overcooling.
- Options considered: (i) both variants in the cooling season of the ACCIS (from `cooling_season_start` to the day
  before `cooling_season_end`, 121 and 274 by default, by the date of each row), with one threshold: 22 °C by default,
  or the reference heating setpoint given as `overcooling_temperature` (implemented); (ii) the first variant in all
  the occupied hours; (iii) the hours of the cooling season defined by the operation of the cooling system.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally.
- Status: answered on 2026-11-11 (accepted; handoff §3, #10).
- Verdict (handoff §3, #10): Accepted as implemented.
- Note (finding A13 of the self-audit of 2026-11-11): the source of the 22 °C is Parkinson, de Dear & Brager (2020),
  Energy and Buildings 206, 109559, section 4.3.2 (the typical summer setpoint of the air-conditioned offices,
  "current summertime practices (~22 °C)"); Parkinson, Schiavon, de Dear & Brager (2021), Scientific Reports 11, the
  "Parkinson 2021" of the proposal, studies the overcooling but gives no temperature threshold. The value stays a
  design decision; the docstrings and section 4.7.6 cite the 2020 paper since then.

### 2026-11-10 — F3: T_rm_in and the band of Tn_exp
- Context: Tn_exp = 1.06 + 0.951·T_rm_in (Parkinson et al., 2020, Fig. 6, with T_rm_in instead of the mean indoor
  temperature of the building, Tin), and the hours with abs(To − Tn_exp) > 2.5 K, a threshold that the proposal marks
  as inferred.
- Why it matters: the simulations with the limiter of the drift have their own T_rm_in (the EMS, with the operative
  temperature of the previous timestep); the 2.5 K are not of a published source.
- Options considered: T_rm_in (i) calculated from the rows of the table for every simulation, with the definition and
  the start of the limiter (implemented: the same measure for every model), or (ii) the output of the limiter where it
  exists; the band (i) 2.5 K by default, as the proposal (implemented, documented as inferred, an argument), or (ii)
  no default.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): options (i) implemented provisionally; the coefficients of the air-conditioned buildings (AC) by
  default, as the proposal.
- Status: answered on 2026-11-11 (accepted; handoff §3, #11).
- Verdict (handoff §3, #11): Accepted: keep the mark of "inferred" of the band of 2.5 K.

### 2026-11-10 — F2: the setpoint "applied the previous day" of the rate
- Context: decision 6 of block F: with `drift_mode='rate'`, |setpoint(d) − setpoint_applied(d − 1)| ≤ `max_drift_rate`
  and "the state is the applied setpoint of the previous day". The setpoints of the ACCIS change in each timestep (the
  first timestep of each day reads the running mean of the day before, and those of the hooks follow the humidity
  and the mean radiant temperature), so "the setpoint of the previous day" needs a definition.
- Why it matters: it sets the reference of the limit of each day.
- Options considered: (i) the setpoint applied by the limiter in the last timestep of the previous day (implemented;
  for the adaptive setpoints, that of the whole day); (ii) the mean of the setpoints applied in the occupied
  timesteps of the previous day; (iii) that of its last occupied timestep.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (`DriftLastAHST_<zone>` → `DriftRefAHST_<zone>` at the change of
  DayOfYear), heating and cooling each one.
- Status: answered on 2026-11-11 (changed; handoff §3, #13).
- Verdict (handoff §3, #13): Changed: the reference of the daily limit of the rate is the mean of the setpoints applied in the occupied timesteps of the previous day (option (ii)), for each limited setpoint as before: the same for setpoints constant within the day (the ACCIS without hooks), and more representative for those of the hooks, which vary within the day; the days without occupied timesteps keep the reference of the last occupied day (#14); done in task S3 of the session of 2026-11-11.
- Implementation (task S3, 2026-11-11): `DriftSumAHST_<zone>` and `DriftSumACST_<zone>` add the setpoints applied
  in the occupied timesteps (counted by `n_occ_<zone>`, as T_rm_in); at the change of DayOfYear, if the day had
  occupied timesteps, `DriftRefAHST_<zone>`/`DriftRefACST_<zone>` are their means; `DriftLast*` removed (see the
  entry of S3 in [[../DEVLOG.md]]).

### 2026-11-10 — F2: the days without occupied hours in the running mean T_rm_in
- Context: T_rm_in(d) = (1 − alpha_indoor)·T_occ_mean(d − 1) + alpha_indoor·T_rm_in(d − 1), with T_occ_mean the mean
  operative temperature of the occupied hours; a day without occupants (a weekend) has no T_occ_mean.
- Why it matters: with offices, two days a week.
- Options considered: (i) T_rm_in does not change after a day without occupied hours (implemented: the occupants were
  not exposed); (ii) the mean of all the hours of that day; (iii) the decay of T_rm_in towards 0 (not meaningful).
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally.
- Status: answered on 2026-11-11 (accepted; handoff §3, #14).
- Verdict (handoff §3, #14): Accepted: without exposure, no change.

### 2026-11-10 — F2: the parameter drift_mode of the parametric module and the limiter off
- Context: the parametric module takes numbers as options (as `custom_outdoor_metric`, which takes the codes of the
  metrics), and a plan may combine the limiter with its absence.
- Why it matters: `modify_accis` cannot remove the limiter (`None` keeps the arguments, as the minimum and maximum of
  B5), so a sample without it must turn it off in a model that has it.
- Options considered: (i) the codes 0 (none), 1 ('rate') and 2 ('window'), also their names; 0 sets `DriftMode = 0`
  in the zones that have the limiter (whose program then changes nothing) and does nothing in a model without it
  (implemented); (ii) the names only, without an option of none.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (`param_accis.modify_DriftMode`).
- Status: answered on 2026-11-11 (accepted; handoff §3, #15).
- Verdict (handoff §3, #15): Accepted as implemented.

### 2026-11-10 — F1: the numbers of the comfort modes of comfort standard 24
- Context: the decision of the author names the comfort modes of comfort standard 24 'SET band' and 'SET neutral
  +/- offset' without numbers; the catalogue of accim (`accim.sim.standards.ComfortStandard.comfort_modes`) numbers
  them, and 0 means static setpoints in the other comfort standards.
- Why it matters: the number is part of the names of the output IDFs of the other comfort standards (`CM_`), and
  the parametric module numbers the comfort modes.
- Options considered: (i) 1 = 'SET band', 2 = 'SET neutral +/- offset' (implemented); (ii) 0 and 1; (iii) the names
  only.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (`SUN2026_COMFORT_MODES`; the functions take the number or the
  name): 0 keeps its meaning of static setpoints.
- Status: answered on 2026-11-11 (accepted with an instruction; handoff §3, #16).
- Verdict (handoff §3, #16): Accepted, with an instruction: check that comfort modes 0 and 3 of comfort standard 24 give a clear error (and make them do so if they do not); done in task S5 of the session of 2026-11-11.

### 2026-11-10 — F1: the "CustAST_ACSTaul/all and AHSTaul/all limits" of the prompt of F1
- Context: scope 2 of the prompt of F1 asks to apply "the existing CustAST_ACSTaul/all and AHSTaul/all limits and the
  B5 minimum/maximum" to the inverted setpoints. In the ACCIS, `ACSTaul`, `ACSTall`, `AHSTaul` and `AHSTall` (and the
  `CustAST_*` inputs of the custom model) are the applicability limits of the outdoor metric (RMOT, PMOT or
  `Tout_metric`), not limits of the setpoints (the same reading as the question of verdict 13 above).
- Why it matters: applied to the setpoints of the SET, they would bound an indoor temperature with limits of the
  outdoor temperature (10 and 30 °C for INT EN16798).
- Options considered: (i) the setpoints of the SET are bounded by the range of the bisection (10–40 °C) and by the
  minimum and maximum of B5 in the EMS after the hook, and the applicability limits of the comfort standard of the
  zone keep their role in the hour counters of the ACCIS (implemented); (ii) bound them with ACSTaul/ACSTall/AHSTaul/
  AHSTall as temperatures.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (it changes nothing in the ACCIS).
- Status: answered on 2026-11-11 (accepted; handoff §3, #17).
- Verdict (handoff §3, #17): Accepted: the model of Sun, Brager & Schiavon (2026) has no applicability limits of the outdoor temperature.

### 2026-11-10 — F1: the clothing insulation of the dynamic clothing model in the hook
- Context: the hook of comfort standard 24 reads the clothing insulation of the People objects (decision 5 of block
  F, "clothing via set_clothing_method of A5"). With the method DynamicClothingModelASHRAE55, EnergyPlus calculates
  it; the documentation of EnergyPlus lists the output *Zone Thermal Comfort Clothing Value* [clo] of the People
  objects without saying when it is calculated. Measured with EnergyPlus 25.1 and the Pierce model: with the dynamic
  model it was 0.75 until 6:00 of 1 January and then 0.534, 0.639...; with the clothing insulation schedule, 0.
- Why it matters: the hook needs the clothing insulation of each timestep.
- Options considered: (i) the output of the People object (that of the previous timestep, as the other sensors of
  the zone; the hook gives no setpoints while it is 0) with the dynamic model, the schedule with
  ClothingInsulationSchedule, and one of them by the calculation method schedule with CalculationMethodSchedule
  (implemented); (ii) the equations of the dynamic model of the Engineering Reference (19.1.7) in Python.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (it reads what EnergyPlus calculates).
- Status: answered on 2026-11-11 (accepted; handoff §3, #18).
- Verdict (handoff §3, #18): Accepted as implemented.

### 2026-11-10 — G5: the warning of verdict 13 compares the floor and ceiling with ACSTaul and AHSTall
- Context: verdict 13 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` (§5) asks for a `ValueError` if the floor of the
  heating setpoint is not lower than the ceiling of the cooling setpoint (there since B5) and a warning in the log if
  the floor exceeds `ACSTaul` or the ceiling falls below `AHSTall`, because crossed setpoints give warnings and
  meaningless results in EnergyPlus. In the ACCIS, `ACSTaul` and `AHSTall` (program `SetAppLimits`) are the upper
  applicability limit of the cooling setpoint and the lower one of the heating setpoint, limits of the outdoor metric
  (RMOT, PMOT or `Tout_metric`: 30 and 10 °C for INT EN16798), not setpoints.
- Why it matters: compared literally, an indoor setpoint limit is compared with a limit of the outdoor temperature, so
  the warning only fires with extreme values (a floor above 30 °C, a ceiling below 10 °C with INT EN16798), while the
  setpoints can cross with ordinary values (a floor of 24 °C above a cooling setpoint of 23.5 °C in winter).
- Options considered: (i) literal (implemented); (ii) compare with the extreme setpoints of the comfort model of the
  zone (the lowest cooling setpoint and the highest heating setpoint over the range of its outdoor metric, with the Erl
  interpreter of accim, which needs the comfort mode and, for some comfort standards, the weather file); (iii) a
  warning in the error file of EnergyPlus in the timesteps in which the heating setpoint is above the cooling one
  (`@WarnEP` in `ApplySetpointLimits_<zone>`, which changes the output IDFs).
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally
  (`accim.sim.ems.setpoint_limits.warn_crossed_setpoint_limits`, called by `AddAccis` and `modify_accis`): it is the
  text of the verdict and only adds a warning.
- Status: answered on 2026-11-11 (changed; handoff §3, #19).
- Verdict (handoff §3, #19): Changed: an error of v04 (handoff §2.2): `ACSTaul` and `AHSTall` are applicability limits of the outdoor metric, not setpoints, so comparing a limit of an indoor setpoint with them has no meaning. The literal comparison (option (i)) is removed and replaced by option (ii): with the weather file, the setpoints of the comfort model of each zone from `accim.sim.preview.compute_setpoints`, and a warning for each zone whose minimum heating setpoint is at or above its lowest cooling setpoint, or whose maximum cooling setpoint is at or below its highest heating setpoint; done in task S1 of the session of 2026-11-11.

### 2026-11-10 — G5: the static setpoints of the YAML file of Qatar (20 and 25.5 °C)
- Context: v04 §6.3 gives `static_setpoints: {heating: 20.0, cooling: 25.5}` for
  `qat_indraganti2018_hvac.yaml`, "EN 16798-1 Table B.2, offices, category II". In `accim.constants.EN16798_TABLE_B2`
  (UNE-EN 16798-1:2020, page 49, checked by `tests/core/test_setpoint_limits.py`), the offices of category II have 20
  and 26 °C; 25.5 °C is the cooling value of category I (21 and 25.5 °C).
- Why it matters: the value and its source disagree; comfort modes 0 and 1 of 102 use them.
- Options considered: (i) the numbers of v04 §6.3, 20 and 25.5 °C (implemented); (ii) category II of the table, 20 and
  26 °C; (iii) category I, 21 and 25.5 °C.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (the numbers of the decision; the YAML file notes the disagreement
  in a comment and its evidence says that they are a choice).
- Status: answered on 2026-11-11 (changed; handoff §3, #20).
- Verdict (handoff §3, #20): Changed to 20.0 and 26.0 °C (option (ii)): an error of v04 (handoff §2.2): EN 16798-1:2019, Table B.2 gives 20.0 and 26.0 °C for the offices of category II, and 25.5 °C is the cooling value of category I; done in task S2 of the session of 2026-11-11.

### 2026-11-10 — G5: the floor exact after the rounding, as the ceiling (B5-2)
- Context: finding B5-2 of v04 §3.3 asks to set `roundedACST = ACSTceil` where the ceiling bounds the cooling setpoint,
  since the strict rounding downwards gives one step of `SetpointAcc` below it, and says that the floor is exact. The
  floor is exact when its product by `SetpointAcc` is exact in binary (20 °C, or 25.5 °C with 10000); otherwise the
  strict rounding upwards gives one step above it (19.1 × 100 = 1910.0000000000002, so a floor of 19.1 °C gave 19.11 °C
  with an accuracy of 100).
- Why it matters: the heating setpoint bounded by the floor would be above the floor for some floors and accuracies.
- Options considered: (i) set `roundedAHST = AHSTfloor` where the floor bounds the heating setpoint too (implemented);
  (ii) only the ceiling, as written in the finding.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally: the program of the limits is new in 1.2.0, so no released output
  changes, and with the floors of Table B.2 and the default accuracy the result is that of option (ii).
- Status: answered on 2026-11-11 (accepted; handoff §3, #21).
- Verdict (handoff §3, #21): Accepted: symmetry with the maximum.

### 2026-11-10 — G4: the criterion of the test of JPN Aqilah 2025 against its YAML twin 101
- Context: task G4 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` (§3.1 B4-1) asks for a test of 23 (with the RMOT of
  EnergyPlus) against 101 (`rmot_alpha` from the weather file) with |ΔComfTemp| < 0.1 K from day 21 and > 1 K on day 1;
  the review suggested the start of 1 January. Measured with `compute_setpoints` (Seville, category 90, comfort mode 3):
  from 1 January, the difference of the first day is 0.92 K in hours 2 to 24 (1.30 K in the hourly maximum, which is
  that of the first hour, whose first timestep reads RMOT 0), and from day 21 the first hour of some days differs by up
  to 0.10 K (0.1013 K on 2 May): in the first timestep of each day 23 still reads the RMOT of the previous day while 101
  has already updated its running mean (0.52 K in that timestep), a difference that is not the transient of B4-1 and
  lasts all the year. In hours 2 to 24 the difference from day 21 is at most 0.024–0.028 K.
- Why it matters: the literal criterion fails with the start of 1 January (by 0.08 K on day 1, and by 0.0013 K on 2 May),
  and a test must not be loosened to pass.
- Options considered: (i) the starts of 1 April and 1 July of the review (the transient of the first day 1.47 and 1.93 K),
  hours 2 to 24 of each day, and all the hours of days 21 to 30; (ii) the start of 1 January with the hourly maximum of
  day 1 and the whole year from day 21 (fails); (iii) daily means of the comfort temperature.
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) implemented provisionally (`tests/core/test_jpn_aqilah2025.py`, thresholds unchanged), with the
  measured values in the test, `DEVLOG.md` and `notes/decisions.md`; with the weather file, 23 and 101 are identical in
  every timestep, which another test checks.
- Status: answered on 2026-11-11 (accepted with an instruction; handoff §3, #22).
- Verdict (handoff §3, #22): Accepted, with an instruction: document the one-day delay of the native RMOT in the first timestep of each day (it also affects comfort standard 1) where the test of 23 against 101 and comfort standards 1 and 23 are documented; done in task S5 of the session of 2026-11-11.

### 2026-11-10 — G1: the tolerance of the setpoints of the ACCIS with the setpoints of the hooks
- Context: task G1 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` (§3.1, finding A4/A6-1, option (a)): the hooks of
  the ATHB and of the SET update `ACST`, `AHST`, `ACSTnoTol`, `AHSTnoTol` and the rounded setpoints of the ACCIS
  before its hour counters run. In the ACCIS, the setpoints without the tolerance (`ACSTnoTol`, `AHSTnoTol`) are the
  limits of the comfort band, which the counters use, and the thermostats get the setpoints with the tolerance
  (`ACST = ACSTnoTol + ACSTtol`, `ACSTtol = −setpoint_tolerance`); v04 does not say which of them the setpoints of a
  hook are.
- Why it matters: the comfortable hours must be those of the band of the ATHB or of the SET, and the thermostats of A4
  and A6 got the setpoints of the hooks as they were (without a tolerance).
- Options considered: (i) the setpoints of a hook are the limits of the comfort band (without the tolerance), and the
  thermostats get them with the tolerance, as the adaptive setpoints; (ii) the thermostats get them as they are (as
  before G1), and the counters use a band wider by the tolerance; (iii) the thermostats get them as they are and the
  counters use their band (no tolerance anywhere: a second program after SetASTnoTol).
- Owner: the author.
- Provisional decision (pending author until 2026-11-11): option (i) decided provisionally: it is the only one in which the counters, the outputs and the floor
  and ceiling of B5 (D5) follow the hook in the same programs as the adaptive setpoints, and `setpoint_tolerance` keeps
  its meaning; `setpoint_tolerance=0` gives the thermostats the setpoints of the hook as they are (as before G1). It
  changes the thermostat setpoints of A4 and A6 (not released yet) by the tolerance (0.1 K by default), pending author.
- Status: answered on 2026-11-11 (accepted; handoff §3, #23).
- Verdict (handoff §3, #23): Accepted: the setpoints of a hook have the meaning of the adaptive setpoints (the setpoints without the tolerance are the limits of the comfort band).

## 2026-11-10 — The indicators of the adaptation to the indoor climate measure every model with the SET of EnergyPlus (F3)

- **Status**: accepted (task F3 of block F, `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §4 F3; the cooling effect of A6
  as an indicator, v04 §5 #35 and §6.8); the choices that the proposal does not fix were provisional in
  `notes/questions.md`: accepted on 2026-11-11 (the verdicts of 2026-11-11 above), but for the SET of the
  indicators and the static reference of case (i) of the study, decided on 2026-11-12 (the decisions of 2026-11-12
  above): the reference SET of the causal band is that of pythermalcomfort, and the Pierce SET of EnergyPlus of this
  decision stays as the indicator that every model has.
- **Context**: the article of validation of block F compares the setpoints of the comfort standards, of the causal SET
  model of comfort standard 24 and of the limiter of the drift in the same terms: the hours within the causal band, the
  overcooling, the neutrality by exposure and the cooling effect.
- **Decision**: a module of indicators, `accim.data.postprocessing.indoor_adaptation`, with functions of the rows of
  each timestep or hour (as those of the long-term discomfort, D1) and `Table(indoor_adaptation_indicators=True)`, an
  attribute with a row for each simulation; the SET of the indicators is that of the Pierce model of EnergyPlus, which
  any model reports with `accim.sim.people.add_thermal_comfort_outputs` (the models Fanger, Pierce and
  CoolingEffectASH55 of the People objects, and their outputs for each occupant instance); the cooling effect is the
  output of EnergyPlus (Engineering Reference 25.2, 19.1.9), not a setpoint; Tn_exp (Parkinson et al., 2020, Fig. 6)
  is only a diagnostic; the outputs of EnergyPlus get names in `Table` that no other name contains
  (`SET_Pierce (°C)`, `SET_Pierce_PMV`, `CoolingEffect (°C)`, `CoolingEffect_PMV`, `CoolingEffect_PPD`).
- **Consequences**: the indicators of the SET need the outputs of `add_thermal_comfort_outputs` before the simulations
  (without them, NaN and a warning); the indicators are those of the rows of the table (hourly means with hourly rows),
  and T_rm_in is calculated from them for every simulation; the study itself is a design (section 4.7.6 of the
  detailed use), whose simulations wait for choices of the author (`TODO.md`).

## 2026-11-10 — The limiter of the drift of the setpoints is an option of the ACCIS of each zone, in Erl (F2)

- **Status**: accepted (task F2 of block F; decisions 6 and 7 of the author of 2026-11-10,
  `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §6, copied here as the prompt of F2 asks, not reopened; since
  2026-11-12, `'window'` is an experimental mode, with a warning, and `'rate'` the recommended one: finding A8 in the
  decisions of 2026-11-12 above)
- **Context**: Parkinson, de Dear & Brager (2020), Energy and Buildings 206, 109559: the occupants adapt to the mean
  indoor temperature they are exposed to (Fig. 6), and the changes of the setpoints should be spread over days to
  weeks (section 4.3.2).
- **Decisions of the author (copied)**: (6) `drift_mode` None by default (the IDF and the results of every comfort
  standard unchanged); `'rate'`: |setpoint(d) − setpoint_applied(d − 1)| ≤ `max_drift_rate`, 0.5 K/day by default, the
  first occupied day without limit, and then the state is the setpoint applied the previous day; `'window'`: the
  target clipped to [T_rm_in − `delta_heat`, T_rm_in + `delta_cool`], 1.0 K each by default, T_rm_in(d) = (1 −
  `alpha_indoor`)·T_occ_mean(d − 1) + `alpha_indoor`·T_rm_in(d − 1) of the operative temperature of the zone in its
  occupied hours, `alpha_indoor` 0.8, inactive until one full occupied day, whose mean starts T_rm_in,
  `initial_T_rm_in` (None) overriding the start; the limiter applies to the heating and the cooling setpoints of any
  comfort standard (adaptive, PMV-derived temperatures and the SET of comfort standard 24); (7) only on request.
- **Implementation**: `accim.sim.ems.drift_limiter`: the inputs `DriftMode` (1 rate, 2 window, 0 none),
  `MaxDriftRate`, `AlphaIndoor`, `DeltaCool`, `DeltaHeat` and `InitTrmIn` of the zones with the limiter only
  (`accim.sim.ems.inputs`, optional); the program `ApplyDriftLimiter_<zone>`, run by `RunACCIS_<zone>` after `SetAST`
  and the program of a hook and before `SetASTnoTol` (so before the minimum and maximum of B5, "before the existing
  clipping" of the prompt), with the Erl accumulators `sum_T_occ_<zone>` and `n_occ_<zone>` (the operative
  temperature `<zone>_OpT` of the timesteps with `Occ_count_<zone>` > 0) flushed at the change of `DayOfYear`, out of
  the warm-up days (`WarmupFlag`, so the warm-up does not count, as decision 6 wants), without `TrendVariable`; the
  targets are the setpoints without the tolerance, and where the limiter changes them `AHST`/`ACST` get its setpoints
  plus the tolerance, rounded again; `InitDriftLimiter` at `BeginNewEnvironment`; the outputs `T_rm_in_<zone>`,
  `DriftTargetAHST_<zone>`, `DriftTargetACST_<zone>`, `DriftAppliedAHST_<zone>`, `DriftAppliedACST_<zone>`
  (averaged) and `DriftLimitedHours_<zone>` (summed). The setpoints of the PMV (`setpoint_type='pmv'`,
  `accim.sim.pmv_index`) have none (decision D5: they are not temperatures). Three choices that the decisions do
  not fix were provisional in `notes/questions.md` (the verdicts of 2026-11-11 above: two accepted, and the
  reference of the rate changed to the mean of the occupied timesteps of the previous day, task S3).
- **Consequences**: with `'window'`, both setpoints are clipped to the window, so the band is at most 2 K wide around
  T_rm_in: in the first 12 days of a run period from 1 April in Seville (the sample model, INT EN16798, category II,
  comfort mode 3, EnergyPlus 25.1), T_rm_in was 25.6–26.3 °C and the heating setpoint 24.6–25.3 °C instead of
  19–20.8 °C. `compute_setpoints` cannot calculate the limiter; `verify_accim_simulation` checks its targets.

## 2026-11-10 — Comfort standard 24, INT Sun2026 SET, is a thin layer on the hook of the SET by bisection (F1)

- **Status**: accepted (task F1 of block F; decisions 1 to 5 and 8 of the author of 2026-11-10,
  `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §6, copied here as the prompt of F1 asks, not reopened; the conversion
  of `tr_mode='zone'` is the decision of 2026-11-10 below; the plan of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md`
  §4.6: the hook of the SET generalised, and comfort standard 24 a thin layer on it)
- **Context**: the causal SET model of Sun, Brager & Schiavon (2026), Energy and Buildings 370, 118097, Fig. 7a:
  TSV = 0.11·SET − 2.6 (the band of TSV ±0.5 is 19.09 to 28.18 °C of SET, 19 and 28 °C in the paper; the neutral SET
  23.6 °C). EnergyPlus has no thermostat of the SET.
- **Decisions of the author (copied)**: (1) comfort standard 24, label `INT Sun2026 SET`, title `24 = INT Sun, Brager
  & Schiavon 2026 (causal SET band)`, with the comfort modes 'SET band' and 'SET neutral +/- offset'; (2) `tsv_limit`
  0.5 by default, 0.7 and 1.0 accepted with a warning (a linear extrapolation, SET = (±tsv_limit + 2.6)/0.11), and the
  categories 80 and 90 both give 0.5; (3) no own minimum: the common minimum of B5 (`heating_setpoint_minimum`, H1)
  after the inversion, None by default, with a warning when the inverted heating setpoint falls below 18 °C without
  it; (4) `tr_mode` 'zone' (default) or 'equal_air'; (5) the air speed, clothing insulation and metabolic rate of the
  schedules of the People object, no own air speed; (8) the names of H1.
- **Implementation**: `accim.sim.comfort_hooks`: `SetSetpointHook` takes `met`, `clo` and `air_speed` None (read from
  the People object of each zone in each timestep with the sensors `SET_Act_<zone>`, `SET_Clo_<zone>` or
  `SET_CloValue_<zone>` and `SET_CloMethod_<zone>`, and `SET_Vel_<zone>`; the activity level divided by 58.2 W/m²
  (Engineering Reference 25.2, equation 19.28) and 1.8 m² (Input Output Reference 25.2, 1.14.2.1.10)) and `tr_mode`;
  `Sun2026SetpointHook` (method 'bisection', 10–40 °C, 0.05 K) with the outputs `TSV_causal_<zone>` and
  `HoursInCausalBand_<zone>`; `apply_sun2026_setpoints` (also the Pierce model and its output);
  `accim.sim.standards.COMFORT_STANDARDS[24]` with `HOOK_COMFORT_STANDARDS`: no EMS code, so `AddAccis`,
  `modify_accis`, the EMS code and `compute_setpoints` reject it with a `ValueError` (the fallback of the EMS, v03
  A6a, is a P2 entry of `TODO.md`). The comfort modes are numbered 1 and 2, the "applicability limits" of the prompt
  are not applied to the setpoints of the SET, and the dynamic clothing model is read from its output: provisional
  decisions in `notes/questions.md`, accepted on 2026-11-11 (the verdicts of 2026-11-11 above).
- **Measurement (scope 6 of the prompt)**: the sample model with the ACCIS (INT EN16798, category II, comfort mode 3,
  `vrf_ac`, a minimum heating setpoint of 18 °C in Block1:Zone1), Seville, EnergyPlus 25.1, 6 timesteps per hour,
  the inputs of the People objects (1.06 met; 1.0 clo in winter, 0.5 clo in summer; 0.137 m/s), sitting (the posture
  of the hook with 1.2 met or less), `tr_mode='zone'`. Differences of the hourly means of `SET_<zone>` (the SET of
  the hook, with the values that its sensors read at the beginning of each timestep) minus the Pierce SET of
  EnergyPlus (K):

  | Week | Zone | Mean | Mean absolute | Maximum absolute |
  |---|---|---|---|---|
  | 8–14 January | Block1:Zone1 | −0.080 | 0.081 | 0.191 |
  | 8–14 January | Block1:Zone2 | −0.082 | 0.083 | 0.204 |
  | 15–21 July | Block1:Zone1 | −0.156 | 0.156 | 0.262 |
  | 15–21 July | Block1:Zone2 | −0.154 | 0.154 | 0.291 |

  Diagnostics: per timestep, the SET of the hook against the Pierce SET of the previous timestep (whose conditions its
  sensors read) differs by −0.080/−0.082 K (winter) and −0.156/−0.154 K (summer) on average, at most 0.27–0.40 K;
  computed standing (the posture of EnergyPlus), by −0.009/−0.010 K (winter) and −0.079/−0.078 K (summer), at most
  0.17–0.28 K, so the posture accounts for about 0.07 K, as in E-F1. Occupied hours within the band: 60 and 56.3 of 60
  in winter (the zone with the minimum of 18 °C, all), 27.8 and 34.3 of 60 in summer, when the VRF system of the sample
  model kept the operative temperature a median 0.45 and 0.71 K above the cooling setpoint in those hours (mean radiant
  temperature 5.8 and 4.7 K above the air temperature). The heating setpoints of the zone without minimum went down to
  16.0 °C in winter (the hook warns). `tests/core/test_sun2026_set.py` reproduces the table within 0.001 K.
- **Consequences**: the SET of the hook is lower than that of EnergyPlus by 0.08–0.16 K on average in these weeks
  (at most 0.29 K hourly), so the band of accim is reached at slightly warmer conditions than with the Pierce model;
  a paper with F1 should report the SET of both (the outputs of the hook and of the Pierce model are in every
  simulation of comfort standard 24).

## 2026-11-10 — The SET of EnergyPlus (Pierce) against that of pythermalcomfort, measured (E-F1)

- **Status**: accepted (task E-F1 of `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §3 and §5, and of the session of
  2026-11-10; a measurement, not a tolerance decided beforehand). Findings A1 and A2 of the self-audit of 2026-11-11
  (the decisions of 2026-11-12 above): this measurement holds near 1 met only (the code of EnergyPlus has not the term
  of the activity of the convective coefficient that the context below gives to its Pierce model, and that
  pythermalcomfort has), and its metabolic rate, converted with 1.8 m², is 1.43 % above that of the Pierce model
  (1.8258 m²); measured again on 2026-11-12, with 110.7, 115 and 126 W/person and both conversions (the entry "E-F1
  measured again" of that day, above), which keeps the values of this table for 110.7 W/person
- **Context**: F1 inverts the SET of pythermalcomfort (`set_tmp`, the code of ASHRAE 55) in the hook of the SET, while
  EnergyPlus reports the SET of its Pierce two-node model (Engineering Reference 25.2, 19.1.4: hc = max(8.6·v^0.53,
  5.66·(met − 0.85)^0.39) with v ≥ 0.137 m/s, radiative area 0.72 of the body, 1.8 m²). Block F asked to compare them,
  hour by hour, from the same outputs, before using F1 in a paper.
- **Measurement**: the sample model (`TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf`) with the ACCIS
  (`vrf_ac`, INT EN16798, category II, comfort mode 3) and Pierce in its People objects
  (`accim.sim.people.add_thermal_comfort_model`), a year in Seville (`Seville_Present.epw`), EnergyPlus 25.1, 6
  timesteps per hour; in each timestep, `set_tmp(tdb=Zone Mean Air Temperature, tr=Zone Mean Radiant Temperature,
  v=the air velocity schedule (0.137 m/s), rh=Zone Air Relative Humidity, met=activity schedule/(58.2·1.8) (110.7
  W/person, 1.057 met), clo=the clothing schedule (0.5 and 1.0), limit_inputs=False, round_output=False)` against
  `Zone Thermal Comfort Pierce Model Standard Effective Temperature` (the mean radiant temperature of the People objects,
  `EnclosureAveraged`, is that of the zone; the work efficiency schedule is 0; the output `Zone Thermal Comfort Clothing
  Value` was 0 in this run, so the schedule values were used). Differences of the hourly means (pythermalcomfort minus
  EnergyPlus), all the hours of the year (52 560 timesteps per zone):

  | Zone | Posture | Mean (K) | Mean absolute (K) | Maximum absolute (K) |
  |---|---|---|---|---|
  | Block1:Zone1 | standing | −0.045 | 0.056 | 0.180 |
  | Block1:Zone2 | standing | −0.045 | 0.056 | 0.196 |
  | Block1:Zone1 | sitting | −0.116 | 0.118 | 0.324 |
  | Block1:Zone2 | sitting | −0.116 | 0.117 | 0.344 |

  The differences of the timesteps are those of the hours to 0.001 K (standing: maximum 0.181 and 0.197 K, 95th
  percentile 0.144 and 0.149 K); in the occupied hours, the mean absolute differences are 0.076 and 0.073
  K (standing) and 0.160 and 0.154 K (sitting). The body surface area (1.8 or 1.8258 m²) and the barometric pressure of
  the site (99 900 to 103 200 Pa, or 101 325 Pa) do not change them at 0.001 K. Standing, the mean difference of the
  timesteps grows with the SET of EnergyPlus (Block1:Zone1 / Block1:Zone2): −0.007 / −0.008 K (22–24 °C), −0.014 /
  −0.012 K (24–26 °C), −0.045 / −0.043 K (26–28 °C), −0.094 / −0.096 K (28–30 °C) and −0.137 / −0.144 K (above 30 °C,
  maximum 0.181 / 0.197 K); −0.077 / −0.076 K with 0.5 clo and −0.014 K with 1.0 clo. The largest differences were in warm afternoons
  with the mean radiant temperature 7 K above the air temperature (Block1:Zone2, 29 July 17:20: SET 33.03 °C in
  EnergyPlus and 32.83 °C in pythermalcomfort).
- **Consequences**: the SET of accim (pythermalcomfort) is that of EnergyPlus within 0.2 K standing and 0.35 K sitting
  in this case, and slightly lower (so the setpoints of the SET of accim are slightly warmer than those that would give
  the same SET in EnergyPlus); F1 keeps the posture of the hook (sitting with 1.2 met or less, G3) and reports both
  SET; `tests/core/test_pierce_set.py` reproduces the table (within 0.001 K) and fails if EnergyPlus, pythermalcomfort
  or the model change it.

## 2026-11-10 — The minimum and maximum of the setpoints replace the floor and ceiling (H1)

- **Status**: accepted (task H1 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §7, §4.5; decision 8 of block F,
  `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §6)
- **Context**: `heating_setpoint_floor` could be read as a physical floor (a radiant floor); the names are public API
  of 1.2.0, so they change before the release.
- **Decision**: `heating_setpoint_minimum`/`cooling_setpoint_maximum` (EMS inputs `AHSTmin`/`ACSTmax`, parameter classes
  `HeatingSetpointMinimum`/`CoolingSetpointMaximum`, modifiers `modify_AHSTmin`/`modify_ACSTmax`, checks
  `Check5_AHSTmin`/`Check5_ACSTmax`); the old names of the arguments (also in `zone_arguments` and GUI sessions), of the
  parameters, classes and modifiers are deprecated aliases (`accim.sim.arguments.DEPRECATED_ARGUMENT_NAMES`, version
  1.2.0 in the warnings); the old EMS inputs are not read (only development builds had them). The prose of the code and
  the docs says "the minimum heating setpoint" and "the maximum cooling setpoint"; the program keeps its name
  `ApplySetpointLimits_<zone>`.
- **Consequences**: block F (F1, F2) uses the new names; models made with development builds of 1.2.0 that have
  `AHSTfloor`/`ACSTceil` must be made again.

## 2026-11-10 — The floor and ceiling bound the setpoints with and without the tolerance and are exact; the housekeeping of the review (G5)

- **Status**: accepted (task G5 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §7, findings A3-1, A3-2, B5-1 to B5-3,
  B1-2, B3-1 to B3-3, E4-1 to E4-3 and §3.4–§3.5, verdicts #3, #13, #26 and #28); three points were provisional
  (`notes/questions.md`: the literal reading of verdict #13 and the static setpoints of Qatar, changed by tasks S1
  and S2 of 2026-11-11; the exact floor, accepted: the verdicts of 2026-11-11 above). Changed in part on 2026-11-12
  (finding A19 in the decisions of 2026-11-12 above): where the minimum or the maximum binds, the thermostats get it
  with the tolerance, and the setpoints without the tolerance are the limit
- **Context**: the floor bounded only the setpoints with the tolerance (the comfort band of the counters was 0.1 K
  below it) and the strict rounding put the cooling setpoint one step below the ceiling; a key of the catalogue of the
  aPMV filled one side only; the YAML file of Qatar was incomplete; the outdoor metric could write `nan`; pyfwg added the
  urban heat island that Java does not.
- **Decision**: `ApplySetpointLimits_<zone>` runs right after `SetASTnoTol`, bounds `AHST`/`ACST`, rounds again, sets
  the rounded setpoints to the floor/ceiling where they bound them, and bounds `AHSTnoTol`/`ACSTnoTol` too; the line
  moves in the models of earlier builds of 1.2.0; `warn_crossed_setpoint_limits` warns if the floor is above `ACSTaul`
  or the ceiling below `AHSTall` (literal; replaced on 2026-11-11 by the comparison with the setpoints of the comfort
  model of each zone with the weather file, decision 19 of the verdicts of 2026-11-11 above, task S1).
  `adaptive_coefficients=<key>` gives both sides (`ValueError` with explicit
  values on a side); a key with the numeric default on the other side warns; with `'pmv_sign'` the setpoints must have
  their signs. One formatter of the numbers of the programs (`erl.format_number`), and a `ValueError` for a weather
  file without the 12 months. Qatar with the data of v04 §6.3 (its static setpoints 20 and 26 °C since decision 20 of
  2026-11-11, task S2); the categories in numeric order; a warning for the signs
  of the offsets. `fwg_add_uhi=False` unless given, a warning with `fwg_options_ensemble=0`, the cleanup after a
  `ValueError` of pyfwg. `processes=0` runs in the current process.
- **Consequences**: the hour counters, the long-term discomfort and the hours below some temperatures of the zones with
  a floor or a ceiling use the bounded band; check 5 of `verify_accim_simulation` checks the setpoints without the
  tolerance too; the output IDFs without a floor or a ceiling do not change (golden master byte-identical); the YAML
  101 gives the ApplyCAT lines of 23; the How-to notebook of the registry reads Qatar.

## 2026-11-10 — JPN Aqilah 2025 reads the running mean of EN 16798-1 of the weather file when the model has its values, and its static setpoints are inputs of its zones (G4)

- **Status**: accepted (task G4 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §7, findings B4-1 and B4-2, verdicts
  #29 and #30, decision §6.2); the criterion of its test was provisional (`notes/questions.md`;
  accepted on 2026-11-11, with the documentation of task S5: the verdicts of 2026-11-11 above). Changed in part on
  2026-11-12 (findings A24 and A25 in the decisions of 2026-11-12 above): every zone of the models with the code of 23
  gets the inputs of the static setpoints, and `modify_accis` warns when its zones go back to RMOT
- **Context**: comfort standard 23 read the RMOT of EnergyPlus, whose first value in a run period is not divided by
  1 − α⁷, and its static setpoints were literals. The author decided `rmot_alpha` from the weather file when `AddAccis`
  gets one (RMOT otherwise, with a warning) and the arguments `static_heating_setpoint`/`static_cooling_setpoint`
  (`StaticAHST`/`StaticACST`, 20.0/28.0). The EMS code of 23 is shared by all its zones (one branch of `SetComfTemp`),
  so the metric has to be a property of the model.
- **Decision**: the code of 23 reads `Tout_metric` exactly when the programs of the outdoor metric of the model begin
  with the values of a weather file (`epw` of `AddAccis` or `modify_accis`, or programs already written with it), and
  then its zones get the inputs of `rmot_alpha` with α 0.8 (`standard_lines.WEATHER_FILE_METRICS`,
  `outdoor_metric.outdoor_metric_needed`, `set_weather_file_lines`); otherwise RMOT, and the inputs of the outdoor metric
  of its zones are not used. The static setpoints are inputs of the zones of 23 only (other comfort standards ignore
  them), read in comfort modes 0 and 1 (D2: the static setpoints of the definition, those of both modes), declared as
  global variables in the models with the code of 23; in the parametric module they are written to all the zones, so
  that the order of the parameters of a sample does not matter.
- **Consequences**: with the weather file, 23 gives the setpoints of the YAML twin 101 from the first day; the models
  with the code of all the comfort standards (golden `s01`–`s06`, `s09`) changed by the static lines of 23 and their
  declaration; `compute_setpoints(outdoor_metric_start='epw')` (the default) gives the setpoints of 23 with the weather
  file. Measured: without it, 23 is 0.92/1.47/1.93 K lower on the first day (hours 2–24; starts 1 January, 1 April,
  1 July, Seville) and at most 0.028 K from day 21; the first hour of each day differs by up to 0.10 K for the timing of
  the readings (one timestep), not the transient.

## 2026-11-10 — The hook of the SET calculates by bisection in the callbacks on request, after calling pythermalcomfort before the API of EnergyPlus is loaded (G3)

- **Status**: accepted (task G3 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §7, findings A6-1 to A6-4, verdict #35;
  the rule of the session on `set_tmp` in the callbacks)
- **Context**: A6 tabulated the setpoints by humidity because `set_tmp` stopped EnergyPlus in the callbacks; the review
  ran it there with Python 3.12, and block F (F1) needs a SET whose inputs change in time. In this environment (Python
  3.14.3, numba 0.68.1), the first call of `set_tmp` in a process stops it with an access violation whenever the
  library of the API of EnergyPlus has been loaded before (inside a callback or not), and works when it is made before
  loading it; `NUMBA_DISABLE_JIT=1` makes pythermalcomfort 4.8.1 fail (`'function' object has no attribute 'py_func'`).
- **Decision**: `SetSetpointHook(method='table' | 'bisection')`, `'table'` by default; with `'bisection'`, the
  setpoints in each timestep and the output `SET_<zone>`; `prepare()` (one call with numbers, one with an array of two
  values), which `run_simulation` calls (`prepare_hooks`) before `load_energyplus_api`; `apply_set_setpoints` adds the
  sensors and the outputs of the mean air and radiant temperatures and the humidity, at the frequencies of the outputs
  of the ACCIS of the model by default; `set_of_results`; `position=None`: sitting with 1.2 met or less.
- **Consequences**: F1 builds on the bisection; the hooks with `prepare()` must run through `run_simulation` (or
  `run_ep`, whose processes are new); a process that has loaded the API of EnergyPlus before calling pythermalcomfort
  cannot calculate the SET in this environment.

## 2026-11-10 — The hooks of the setpoints run before the EMS programs and give their setpoints to the ACCIS through a program of each zone (G1)

- **Status**: accepted (task G1 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §7, option (a) of finding A4/A6-1; the
  tolerance decided provisionally, accepted on 2026-11-11: the verdicts of 2026-11-11 above); supersedes the way the hooks of A4 and A6 set the setpoints
  (the decisions of A4 and A6 of 2026-11-10 below)
- **Context**: the hooks of the ATHB and of the SET wrote the actuators of the setpoint schedules after the programs of
  the ACCIS, so its hour counters, the long-term discomfort of C2 and the outputs of the setpoints of the zones were
  those of the adaptive setpoints that the thermostats no longer followed. The counters run inside `RunACCIS_<zone>`,
  with the variables of the zone, after SetAST.
- **Decision**: option (a): the hooks run before the EMS programs (`runs_before_programs`, which `run_ep` routes to
  `before_programs`; as `after_programs` they stop the simulation) and set `HookAHST_<zone>`, `HookACST_<zone>` and
  `HookSetpoints_<zone>`; the program `ApplyHookSetpoints_<zone>` (`accim.sim.ems.hook_setpoints`), run by
  `RunACCIS_<zone>` right after SetAST (and before the floor and ceiling of B5), sets `AHST`/`ACST` to them plus the
  tolerance and rounds them, so SetASTnoTol, the counters, ApplyAST and the outputs follow the hook; `InitHookSetpoints`
  sets the flags to 0 at each new environment. Option (b) (counters of their own) was not needed.
- **Consequences**: the comfortable hours, the long-term discomfort and the outputs of the setpoints of the zones are
  those of the ATHB or the SET; the floor and ceiling of B5 bound them (D5); the thermostats get the setpoints of the
  hook with the tolerance of the setpoints of the zone; check 4 of `verify_accim_simulation` skips these zones; the
  comfort temperature and the applicability limits stay those of the comfort standard of the zone.

## 2026-11-10 — With tr_mode='zone', the inverted SET setpoint of air temperature is written as an operative-temperature setpoint

- **Status**: accepted (the author, in the task of the session of 2026-11-10, answering the open question of
  `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §4.4)
- **Context**: the SET setpoints of A6 are operative temperatures with the air and mean radiant temperatures equal
  (tr = ta = Top), written to the dual setpoint thermostats of the ACCIS, which control the operative temperature with
  the radiative fraction 0.5 (`TypOperativeTempControlSch`, 0 on the design days). F1 (decision 4 of block F,
  `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §6) solves the air temperature whose SET is the target with the mean
  radiant temperature of the zone (`tr_mode='zone'`, the default) or with tr = ta (`tr_mode='equal_air'`); v04 §4.4
  asked which thermostat receives the air-temperature setpoint.
- **Decision**: with `tr_mode='zone'`, the inverted air-temperature setpoint ta_sp is converted to an
  operative-temperature setpoint, Top_sp = (ta_sp + tr_zone)/2, with the mean radiant temperature of the zone of the
  previous timestep (that of the sensors of the hooks), and written to the operative-temperature thermostat that the
  ACCIS already actuates (`AHST_Act_<zone>`, `ACST_Act_<zone>`); with `tr_mode='equal_air'`, the solution of the
  bisection (ta = tr = Top) is written as it is (the behaviour of A6).
- **Consequences**: no new thermostat, actuator or HVAC change; the conversion uses the same weighting as the
  thermostats (0.5), and lags the mean radiant temperature by one timestep, as every input of the hooks.

## 2026-11-10 — The decisions of the author on the blocked tasks of 1.2.0 and the name of the setpoint limits of B5

- **Status**: accepted (the author, `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §4.5 and §6, made binding by the task of
  the session of 2026-11-10; §4.5 is decision 8 of block F, `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §6)
- **Context**: the session of the proposals of 1.2.0 left eight tasks of `TODO.md` blocked on the author, and A5 (the
  clothing as a function of the outdoor temperature) waiting for him; block F asked to rename the floor and ceiling
  of B5.
- **Decision**:
  - B2, an outdoor metric for each regime (§6.1): the conditions of all the regimes are evaluated with the metric of
    the zone (`CustAST_metric`), and the selected regime can set its own metric (`outdoor_metric`, `alpha`, `days`; the
    zone's when None) to calculate `ComfTemp`: `SetOutdoorMetric` calculates every distinct metric of the regimes of
    the zone (a variable `Tout_metric_<k>` for each one), and `SelectCustomRegime_<zone>` copies that of the selected
    regime into `Tout_metric`. P2.
  - B4, the static setpoints of JPN Aqilah 2025 (§6.2): new arguments `static_heating_setpoint` and
    `static_cooling_setpoint` (20.0 and 28.0 by default; EMS keys `StaticAHST`/`StaticACST`) of `AddAccis`,
    `modify_accis` and `zone_arguments`, for every comfort standard with comfort mode 1 whose standard does not fix
    static setpoints of its own (now only 23; the others ignore them, documented); parameters `StaticHeatingSetpoint`
    and `StaticCoolingSetpoint` of the parametric module.
  - B3, the data of Qatar (§6.3): `outdoor_metric: rmot_alpha`, `alpha: 0.8` (the article uses a running mean
    without α: that of EN 16798-1, noted in `evidence`); `comfort_temperature: {slope: 0.049, intercept: 22.5}`;
    `applicability: {metric_min: 10.0, metric_max: 40.0}` (the range of Tr of the study, mean 30.7 °C, SD 6.4 → about
    21–40 °C, opened to 10 °C to cover the winter of offices with HVAC, noted as a choice); `categories: {90: ±2.5, 80:
    ±3.5}` (the bands of ASHRAE 55, as the article compares, noted as "not own"); `comfort_modes: [0, 1, 2, 3]`;
    `static_setpoints: {heating: 20.0, cooling: 25.5}` (EN 16798-1, Table B.2, offices, category II; changed to 20.0
    and 26.0 °C, the values of that category, by decision 20 of 2026-11-11 above, task S2); `evidence: {N:
    3742, R2: 0.015, SE: 0.007, p: '<0.001', Tr_mean: 30.7, Tr_sd: 6.4, mode: HVAC, bands: 'ASHRAE 55, not own'}`.
    The file must load and be the second example.
  - B3, several regimes in a YAML file (§6.4): a key `regimes:` (a list) with the schema of `CustomRegime` of B2
    (`slope`, `intercept`, offsets, limits, `condition`, optional `outdoor_metric`); a scalar `comfort_temperature` is
    one regime `'always'`. It depends on the metric of each regime. P2.
  - C2, Method C (§6.5): only for the models with setpoints based on the PMV (`pmv_index`), with the limits
    `pmv_heating_setpoint`/`pmv_cooling_setpoint` without the tolerance and the PMV of the zone that the EMS already
    measures; wf = PPD(PMV)/PPD(PMV_limit) with formula (5) of ISO 7730:2025 in Erl (`@Exp`); counter
    `PpdWeightedHours_<zone>`. For the temperature models of the ACCIS, Method C does not apply (no PMV): a documented
    `ValueError`. P2.
  - C2 and D1, CIBSE TM52/TM59 (§6.6): still without the texts, blocked.
  - E4, the notebook and the test with the jar of the Future Weather Generator (§6.7): pending the jar
    (`ACCIM_FWG_JAR`) and the Java version it needs; the command line of pyfwg (12 arguments for version 3) is the
    reference for the 8 arguments of the Java engine of accim, to resolve with the jar.
  - A6, the cooling effect and the Erl way (§6.8): the Erl way is discarded; the cooling effect is postponed to F3
    (an indicator, not a setpoint); the convergence plan A6 → F1 of v04 §4.6 replaces the task.
  - A5, the clothing as a function of the outdoor temperature (§6): `clothing_insulation=callable`, written as a
    `Schedule:File` generated from the weather file with `accim.sim.preview.outdoor_metrics`; no Erl version by
    sections. P2.
  - B5, the names of the setpoint limits (§4.5): `heating_setpoint_floor`/`cooling_setpoint_ceiling` become
    `heating_setpoint_minimum`/`cooling_setpoint_maximum` (EMS keys `AHSTmin`/`ACSTmax`; parameters
    `HeatingSetpointMinimum`/`CoolingSetpointMaximum`), with deprecated aliases through `accim._deprecation`, before
    1.2.0 (P1): "floor" can be read as a physical floor (a radiant floor).
- **Consequences**: the tasks are in [[../TODO.md]] (unblocked), and their order in v04 §7 (G4, G5, H1, H3, H5, H6);
  CIBSE TM52/TM59 and the notebook of the Future Weather Generator stay blocked.

## 2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0

- **Status**: accepted (the author, `notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §5, made binding by the task of the session of 2026-11-10)
- **Context**: the session of the proposals of 1.2.0 (2026-11-09 and 2026-11-10,
  [[INFORME_SESION_v1.2.0_2026-11-10.md]]) left 36 decisions taken provisionally in [[questions.md]], each with the most
  conservative option. The independent review v04 gave the verdict of the author on each one (§5): accept as is, or
  with a change that becomes a task of v04 §7.
- **Decision**: 29 are accepted (some with a note to document) and 7 are changed, completely or in part: #3 (A3, a key
  of the catalogue: task G5), #8 (B1, T0 of `te_ref_nl`: task H2), #13 (B5, crossed setpoints: task G5), #20 (D1,
  Method C at the upper limit: task H3), #28 (B3, the data of Qatar: task G5), #29 (B4, the static setpoints: task
  G4) and #35 (A6: the convergence plan A6 → F1, tasks G3, E-F1 and F1–F3); #30 (B4, the running mean of 23) is
  accepted without a weather file and changed with one by finding B4-1 (task G4). The 36 entries of
  [[questions.md]] are below, moved as they were, with their verdicts (numbered as in v04 §5, oldest first).
- **Consequences**: the decisions of 2026-11-09 and 2026-11-10 that said "decided provisionally" are final, but for
  the changed details; the tasks of the changes are in [[../TODO.md]] and in v04 §7.

### 2026-11-09 — E1: the running means of the first days of the weather file in outdoor_metrics

- Context: `accim.sim.preview.outdoor_metrics` (E1) calculates the running means of the standards (EN 16798-1 B.1 and
  B.2, the mean of the n previous days of ASHRAE 55, the reference temperature of the ATG) from the daily means of the
  previous days, and the first days of the weather file have no previous days in it. v03 and D1-D12 do not say what
  they get.
- Why it matters: the values of the first days of January, and the initial values of the running means of B1 (D3).
- Options considered: (a) a year that repeats: the first days take the last days of the file, as EnergyPlus does for
  ASHRAE 55 at the beginning of a run period, and B.1 is its infinite sum (a closed form); (b) NaN for the days without
  enough previous days (B.1 would never be complete); (c) the sums truncated at the first day of the file.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author (it is what accim does; `energyplus_running_means`
  gives the values of EnergyPlus, whatever the answer).
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #1).
- Verdict (v04 §5, #1): Accepted: consistent with the Engineering Reference §19.1 (the running means are "calculated directly from the weather file"); the documentation says that EnergyPlus 25.1 begins the running mean of CEN 15251 without dividing it by 1 − α⁷ and that `compute_setpoints` reproduces it (finding E1-1 adds the start between 2 and 30 January, task G2).

### 2026-11-09 — E2: what the metabolic correction of the ePMV is checked against (the 5.5–6.1 % of the brief)

- Context: the brief asks E2 to check "the metabolic correction with the tolerance of 5.5–6.1 %". The EMS sets the
  factor of each People object to 1 − 0.067·PMV with the PMV of the previous timestep (exact in EnergyPlus 25.1:
  differences of 1e-16 with the outputs at timestep frequency); the 5.5–6.1 % is the reduction of the activity level
  for a PMV of 1 *before* the correction, once the correction converges (section 4.8.1 of the detailed use), and the
  outputs of a simulation do not have that PMV (EnergyPlus calculates the PMV with the corrected activity level).
- Why it matters: a check of the reduction against the reported PMV of the same timestep would give about 6.7 %, not
  5.5–6.1 %, and one against the PMV before the correction needs the PMV calculated again (A6, `accim[comfort]`).
- Options considered: (a) the relation of the EMS, factor = 1 − 0.067·PMV of the previous timestep (0–3, cooling
  season), and corrected activity = activity·factor, with `calculation_tolerance` (0.001); (b) a band of 5.5–6.7 % on
  (1 − factor)/PMV of the same timestep, approximate and also with hourly outputs; (c) the PMV before the correction
  calculated with pythermalcomfort, and the band 5.5–6.1 %.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author (it is exact and catches any other reduction; the
  5.5–6.1 % stays documented as the result of the correction).
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #2).
- Verdict (v04 §5, #2): Accepted: the band of 5.5–6.1 % is the result of the correction, not the rule.

### 2026-11-09 — A3: does a key of the catalogue in one coefficient also set the other one

- Context: the design of A3 says that a key given in `adaptive_coefficient_cooling` "fills both coefficients at once
  unless the other is given explicitly"; its prompt only says that the arguments accept a key, and the defaults of the
  coefficients are numbers (0.293 and −0.293), so an explicit value equal to the default cannot be told apart.
- Why it matters: `adaptive_coefficient_cooling='yao2009_chongqing_classrooms'` alone gives λ 0.293 and −0.293 (the
  default) with (a), and 0.293 and −0.125 with (b).
- Options considered: (a) each argument takes the coefficient of its own side of the key (give the key to both to use
  the entry); (b) the defaults become None, which takes the other coefficient of a key, or 0.293/−0.293 otherwise (the
  signature changes, and the GUI and the documentation show other defaults); (c) a new argument with the key for both.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author (the conservative, backward-compatible one;
  documented in the docstring and in section 4.8).
- Status: answered by the author on 2026-11-10 (changed; v04 §5, #3).
- Verdict (v04 §5, #3): Changed (finding A3-1, task G5): the catalogue is made of pairs, so a key given on one side only must not pair a sourced λ with the default −0.293/0.293, which has no source: a new argument `adaptive_coefficients=<key>` sets both sides (a `ValueError` if it is combined with explicit numbers), the keys of each side are kept (an explicit number on the other side wins), and a warning is given when one side is a key and the other is left at the numeric default.

### 2026-11-09 — A3: with adaptive_coefficient_by='pmv_sign', which λ converts each setpoint into the PMV setpoint of the thermostat

- Context: the design of A3 gives the Erl of the option, "if PMV_{s} >= 0 set adap_coeff = λ_warm else λ_cool", with
  the PMV of the previous timestep, but not which λ converts the setpoints of the aPMV into the PMV setpoints of the
  thermostats (PMV = aPMV/(1 − λ·aPMV), v03 §11.1); with 'season' it is the λ of the season, as in accim 1.1.0.
- Why it matters: with the λ of the sign of the current PMV, the PMV setpoints of the thermostat would change each
  time the PMV changes sign (with λ 0.21/−0.49, the heating setpoint −0.5 would be the PMV −0.45 or −0.66).
- Options considered: (a) each setpoint with the λ of its side of the scale (the heating setpoint, negative where it
  is converted, with the λ of cool sensations; the cooling one with that of warm sensations), which is the inverse of
  aPMV(PMV) with λ by the sign; (b) both with the λ of the sign of the PMV of the previous timestep (the Erl of the
  design applied to the inverse too).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author (the monitor and the output `Adaptive
  Coefficient_<zone>` follow the design).
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #4).
- Verdict (v04 §5, #4): Accepted: the cooling setpoint is an aPMV > 0 (λ of warm sensations) and the heating setpoint an aPMV < 0 (λ of cool sensations); the signs of the setpoints are validated with `pmv_sign` (finding A3-2, task G5).

### 2026-11-09 — B1: does every model of the custom model have the EMS code of the outdoor metric, or only those that need it

- Context: the prompt of B1 says that SetComfTemp, SetAppLimits and COUNT_HOURS of the custom model use `Tout_metric`,
  a new global variable and EMS output; with the default `'pmot'`, the behaviour must not change.
- Why it matters: with the code in every model of the custom model (and in the models of `add_accis_to_idf`, which
  have the code of all the comfort standards), the output IDFs of 1.1.0 with comfort standard 99 would get new
  programs, global variables and outputs (new columns in the CSV files), although their setpoints would not change.
- Options considered: (a) always; (b) only if a zone has a metric other than `'pmot'` (`CustAST_metric` ≠ 0) and the
  model has the code of the custom model; otherwise the custom model uses PMOT, as in 1.1.0.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (b) decided provisionally, pending author (the golden master does not change; the parametric
  parameters of C1 will add the code when they set a metric).
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #5).
- Verdict (v04 §5, #5): Accepted: the output IDFs of 1.1.0 do not change.

### 2026-11-09 — B1: which programs of the custom model use Tout_metric

- Context: the prompt names SetComfTemp, SetAppLimits and COUNT_HOURS. In accim, SetAppLimits only sets the limits of
  the custom model from its inputs; the outdoor temperature is compared with them in the subprogram of its setpoints
  (`SetAST_CS99_0`), in `CountHours_<zone>` and, in mixed mode, in `SetVST` (the ventilation setpoint).
- Why it matters: with PMOT in some of them, the custom model would mix two outdoor temperatures.
- Options considered: (a) only the programs of the prompt (SetAppLimits unchanged); (b) every program where the
  custom model uses its outdoor temperature: SetComfTemp, `SetAST_CS99_0`, `CountHours_<zone>` and `SetVST`.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (b) decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #6).
- Verdict (v04 §5, #6): Accepted: more complete than v03, which forgot SetVST.

### 2026-11-09 — B1: on which day do the programs of the outdoor metric begin with the values of the weather file

- Context: decision D3 says to initialise the running means with the values that accim calculates from the EPW given
  to AddAccis, but not for which day; the programs keep constants, not the whole year.
- Why it matters: if the model is simulated from another day (another RunPeriod, or the design days), the constants
  of the first day would be wrong.
- Options considered: (a) the constants of the first day of the first RunPeriod of the input IDF, used only if the
  environment begins on that day (otherwise, the PMOT of EnergyPlus, as without the EPW); (b) the constants of the
  365 days (more than 10 000 program lines).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #7).
- Verdict (v04 §5, #7): Accepted: as decision D3.

### 2026-11-09 — B1: T0 of te_ref_nl before the first hour of the day has ended

- Context: v03 gives Te,ref = (T0 + 0.8·T−1 + 0.4·T−2 + 0.2·T−3)/2.4 with T0 "the running (max+min)/2 of today"; at
  the first timesteps of a day, no hourly value of the day has ended.
- Options considered: (a) the outdoor temperature of the timestep; (b) the mean of the maximum and minimum of the
  previous day.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (changed; v04 §5, #8).
- Verdict (v04 §5, #8): Changed (task H2): van der Linden et al. (2006) define Ti as the mean of the maximum and the minimum of the whole day, and the partial value makes Te,ref drift within the day. With the weather file, T0 is the daily value of the weather file, written as a `Schedule:File` read by a sensor `Schedule Value`; without it, the (max+min)/2 of the previous day, with a warning. Until H2, the drift is documented.

### 2026-11-09 — B1: the arguments of the outdoor metric in modify_accis

- Context: the other arguments of the custom model of `modify_accis` (`custom_slope`...) default to 0 and are always
  written.
- Options considered: (a) `custom_outdoor_metric='pmot'`, `custom_alpha=0.8`, `custom_days=30` written by every call
  (a call without them would remove the metric of the zones); (b) `None` by default, keeping the values of each zone,
  as `comfort_standard` and the other arguments that are None.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (b) decided provisionally, pending author (the most conservative: a call without them changes
  nothing of the outdoor metric).
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #9).
- Verdict (v04 §5, #9): Accepted as is.

### 2026-11-09 — B5: where the floor and ceiling bound the setpoints

- Context: the prompt of B5 puts the lines `if AHST < AHSTfloor ...` and `if ACST > ACSTceil ...` at the end of
  SetAST, before ROUNDING, for every comfort standard and comfort mode. In accim, SetAST runs SetAST_Master and the
  subprograms `SetAST_CS<n>_<k>`, shared by all the zones, whose branches of each comfort mode end with ROUNDING;
  ROUNDING reads ACST and AHST (unrounded) and writes `roundedACST` and `roundedAHST`.
- Why it matters: lines in the subprograms would change the output IDFs without a floor or a ceiling (they would need
  a sentinel value for the zones without them, and a Null variable stops EnergyPlus), and they would be repeated in
  every branch of every comfort mode.
- Options considered: (a) the lines in every branch of the subprograms, with sentinel values; (b) a program of each
  zone with a floor or a ceiling, `ApplySetpointLimits_<zone>`, run by `RunACCIS_<zone>` right after `run SetAST`,
  which bounds ACST and AHST and runs the lines of ROUNDING again: the same setpoints as (a), and the output IDFs
  without them do not change.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (b) decided provisionally, pending author (checked with the Erl interpreter: the setpoints are
  those of bounding before the rounding; with EnergyPlus 25.1, no mismatch with `compute_setpoints`).
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #10).
- Verdict (v04 §5, #10): Accepted: better than lines in the shared subprograms.

### 2026-11-09 — B5: the floor and ceiling in modify_accis

- Context: `modify_accis` writes the inputs of its arguments that are not None; several of them have numbers as
  defaults, which every call writes.
- Options considered: (a) numbers as defaults; (b) `None` by default, keeping the floor and ceiling of each zone, as
  the arguments of the outdoor metric of B1; there is no way to remove them with `modify_accis` (a model without them
  is made again with `AddAccis` or `add_accis_to_idf`, or the lines are removed from `SetInputData_<zone>` and
  `accim.sim.ems.setpoint_limits.set_setpoint_limits_code` is called).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (b) decided provisionally, pending author (the most conservative: a call without them changes
  nothing of the floor and ceiling).
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #11).
- Verdict (v04 §5, #11): Accepted as is.

### 2026-11-09 — B5: the outputs of report_hours_below and the setpoint types

- Context: the prompt asks for the counters `HoursBelow_<T>_<zone>`, but not with which outputs and setpoint types.
- Options considered: the outputs of every `output_type` but 'custom' (the standard and detailed outputs take all the
  EMS outputs; with 'simplified', their `Output:Variable` objects are added; with 'custom', the user keeps those
  chosen); the counters also with `setpoint_type='pmv'`, since they only need the occupants and the operative
  temperature (only the floor and ceiling are rejected there, D5); the temperatures with decimals named with `p`
  (`HoursBelow_17p5_<zone>`: the names of the EMS cannot have dots) and `m` for the minus sign.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): these options decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #12).
- Verdict (v04 §5, #12): Accepted as is.

### 2026-11-09 — B5: a floor above the cooling setpoint, or a ceiling below the heating setpoint

- Context: the floor only bounds the heating setpoint and the ceiling the cooling setpoint; accim checks that the floor
  is lower than the ceiling, but a floor above the cooling setpoint of the comfort model (or a ceiling below its heating
  setpoint) gives a heating setpoint above the cooling setpoint in those timesteps. v03 does not say what to do.
- Options considered: (a) as v03 writes the lines, documented; (b) also raise the cooling setpoint to the floor and
  lower the heating setpoint to the ceiling (not in v03).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author (documented in section 4.2.3 of the detailed use).
- Status: answered by the author on 2026-11-10 (changed; v04 §5, #13).
- Verdict (v04 §5, #13): Changed: a `ValueError` when the model is built if the floor is not lower than the ceiling (as the code already does), and a warning in the log if the floor is above `ACSTaul` or the ceiling below `AHSTall` (crossed setpoints make EnergyPlus warn and give meaningless results; task G5).

### 2026-11-09 — C1: with which parameters types are the inputs of the PMV parameters

- Context: the prompt of C1 asks to register `Clo`, `Met` and `AirVelocity` "in get_available_params_apmv_setpoints()",
  and the brief points to `get_available_params_epmv_setpoints()` as the recent pattern; with the accim models
  (temperature setpoints), they would only change the outputs of the PMV.
- Options considered: (a) the parameters types 'apmv setpoints' and 'epmv setpoints' only; (b) also the accim models.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #14).
- Verdict (v04 §5, #14): Accepted: the models of the ACCIS control temperatures; clo and met are not their parameters.

### 2026-11-09 — C1: the units and range of activity_level

- Context: the brief replaces `met` with `activity_level`, the argument of `set_pmv_input_parameters`, in W/person (as
  the People objects of EnergyPlus); the prompt warns outside 0.8–4 met (ISO 7730:2025 §4: 46–232 W/m²).
- Options considered: (a) the parameter in W/person, warning outside 82.8–417.6 W/person (46–232 W/m² times the body
  surface area of 1.8 m² of ISO 7730:2025 §4 and of EnergyPlus, Engineering Reference 19.1); (b) a parameter in met,
  converted to W/person.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author (the name and units of the argument of accim).
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #15).
- Verdict (v04 §5, #15): Accepted: 82.8 W/person (46 W/m² of ISO 7730:2025 §4 times 1.8 m²) stays the documented bound; 0.8 met × 58.2 W/m² × 1.8 m² = 83.8 W/person would be the bound written in met.

### 2026-11-09 — C1: the outdoor metric of the custom model as a parameter

- Context: the parametric module turns the options into floats, and samples ranges with floats; the modifiers get the
  model and the value only (not the weather file of the simulation); its parameters are applied one after the other.
- Options considered: `custom_outdoor_metric` takes the codes of the metrics (0–7) as options (a code that is not
  whole raises a ValueError); `custom_days` is rounded to the nearest whole day; the metrics begin with PMOT, unless
  the model was given the weather file with `modify_accis(..., epw=...)` before the study, whose programs are kept
  ('monthly_mean' needs them); while the metric is 'pmot' and the model has no code of the outdoor metric, the inputs
  given stay in `SetInputData_<zone>` as local Erl variables, so that `custom_alpha` or `custom_days` given before
  `custom_outdoor_metric` are kept.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): these options decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #16).
- Verdict (v04 §5, #16): Accepted as is.

### 2026-11-09 — C1: the plans with a floor of the heating setpoint not lower than the ceiling

- Context: the prompt asks to update "the plans of `sampling_full_set()`"; the modifiers of B5 reject a floor that is
  not lower than the ceiling, which stops that simulation.
- Options considered: `drop_invalid_param_combinations` leaves those rows out, and `sampling_full_set()` also applies it
  to the accim custom models (before, only to the predefined models; its other rules need columns that the custom
  models do not have).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #17).
- Verdict (v04 §5, #17): Accepted: consistent with the verdict on the floor above the cooling setpoint (#13).

### 2026-11-09 — D1: what are the warm and cold periods of the indicators of Table

- Context: the prompt of D1 asks Table for the indicators "per zone and building for the warm and cold periods, using
  the ACSTnoTol/AHSTnoTol columns as limits by default"; CEN/TR 16798-2 (Annex D, Methods B and C) calls "warm period"
  the sum of the time above the upper limit and "cold period" that below the lower limit, while the design of v03
  also says "por estación cálida/fría definida con cooling_season_start/end".
- Options considered: (a) the warm and cold periods of the TR (above and below the range), with the setpoints of each
  hour as the limits (which already follow the cooling season); (b) also split by the cooling and heating seasons.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #18).
- Verdict (v04 §5, #18): Accepted: it is the literal definition of Annex D (the sums above the upper limit and below the lower limit).

### 2026-11-09 — D1: what Table(long_term_indicators=True) gives

- Context: the prompt asks Table for "these indicators per zone and building"; the indicators are sums of each
  simulation, while the rows of `Table.df` are timesteps or hours (the indicators need them).
- Options considered: Methods A and B with the temperature (the operative temperature and the setpoints without the
  tolerance of each zone), the occupied hours of each row (the EMS output `Occupied Hours_<zone>`) as the time, in a
  new attribute `long_term_indicators` (a row per simulation, columns `<zone>_...` and `Building_...`, the building
  adding up its zones), only for the tables that ask for it (so the files of the other tables do not change); Method C
  (which needs the PMV and its limits), the deviations of Table E.1 and the hours below some temperatures with the
  functions of the module.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #19).
- Verdict (v04 §5, #19): Accepted as is.

### 2026-11-09 — D1: the gaps of CEN/TR 16798-2 in Method C and Table E.1

- Context: Method C gives wf = 0 for PMVlimit,lower ≤ PMV < PMVlimit,upper and the weight for PMV < PMVlimit,lower or
  PMVlimit,upper < PMV, so a PMV equal to the upper limit is in neither; Table E.1 gives 44 h for 25 % of 175 h
  (43.75 h), and 58 h of 166 h for 50 % of the weekly total time.
- Options considered: a PMV equal to the upper limit is within the range (as in Method B); `deviation_check` uses the
  percentages of Table E.1 (43.75 h), not its rounded hours.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted in part, changed in part; v04 §5, #20).
- Verdict (v04 §5, #20): Accepted for the percentages of Table E.1 (its hours do not match, as found). Changed for Method C: the range of wf = 0 follows the literal text of the TR, PMVlimit,lower ≤ PMV < PMVlimit,upper, so a PMV equal to the upper limit is outside the range (task H3).

### 2026-11-09 — B2: an outdoor metric for each regime of the custom model

- Context: the design of B2 in v03 gives `CustomRegime` the field `outdoor_metric: Optional[str] = None  # overrides
  custom_outdoor_metric for this regime (B1)`, and its prompt only says "optional outdoor_metric". Neither says which
  metric the conditions `metric_below/above/between` compare when the regimes have different metrics (that of the zone,
  or that of each regime), nor how the running means of the metrics that the zone does not use begin and are kept
  (B1 keeps one running mean `RMOTa_<zone>` with the alpha of the zone, and its daily means only if a zone has a
  metric other than 'pmot').
- Why it matters: with a metric for each regime, the comfort temperature, the setpoints and the applicability of the
  custom model would change of variable from one timestep to the next, and the EMS would have to keep the running
  means of several metrics in each zone.
- Options considered: (a) not available yet: `outdoor_metric` must be None, and all the regimes use the metric of the
  zone (`custom_outdoor_metric`); (b) the conditions compare the metric of the zone, and the regime selected sets
  `Tout_metric` to its own metric (EMS code of B1 for every metric used by a regime, with the alpha and days of the
  zone); (c) as (b), with the alpha and days of each regime.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally (a `ValueError` explains it), pending author. `TODO.md` has the task.
- Status: answered by the author on 2026-11-10 (accepted for now; v04 §5, #21).
- Verdict (v04 §5, #21): Accepted for now; the decision of v04 §6.1 unblocks it (task H5).

### 2026-11-09 — B2: how the program of the regimes sets the custom model

- Context: the prompt of B2 says that `SelectCustomRegime` "assigns m, n, ACSToffset, AHSToffset, ACSTall, ACSTaul,
  AHSTall and AHSTaul ... so that SetComfTemp, SetAppLimits, ApplyCAT and the ComfStand 99 setpoint lines do not
  change"; but SetAppLimits sets ACSTall... from the inputs `CustAST_ACSTall`... of the zone, and ApplyCAT sets
  ACSToffset to `CustAST_ACSToffset + CATcoolOffset`, so values written in ACSTall or ACSToffset before them are
  overwritten. Decision D6 says that, if the last regime is not 'always', "accim appends one built from the scalar
  CustAST_* arguments".
- Options considered: (a) one program `SelectCustomRegime_<zone>` for each zone of the custom model (the conditions
  of the HVAC system read the sensors of the zone), run by `RunACCIS_<zone>` right before `SetAppLimits`, that writes
  the inputs `m`, `n`, `CustAST_ACSToffset`, `CustAST_AHSToffset`, `CustAST_ACSTall`, `CustAST_ACSTaul`,
  `CustAST_AHSTall` and `CustAST_AHSTaul`, so the programs of the custom model do not change and the offsets of the
  category still apply; without a last regime 'always', the program has no `else`, so the inputs of
  `SetInputData_<zone>` (the scalar arguments, which `modify_accis` and the parametric module can still change) are the
  appended regime; a regime 'always' before the last one raises a `ValueError` (the regimes after it would never
  apply); the new EMS global and output variable `CustomRegime_<zone>` is the number of the regime (0 for the scalar
  arguments), which `verify_accim_simulation` checks; (b) one program for all the zones that writes ACSTall... after
  SetAppLimits and ApplyCAT (they would need changes, and the HVAC conditions are of each zone).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #22).
- Verdict (v04 §5, #22): Accepted as is.

### 2026-11-09 — B2: the meaning of the conditions of the regimes

- Context: the prompt lists the conditions without saying what each one compares, nor whether the limits of the
  conditions of the outdoor metric are included.
- Options considered: 'cooling_season' and 'heating_season' are CoolingSeason 1 or 0, calculated with the lines of
  SetAST_Master and the cooling season of the zone; 'hvac_off' and 'hvac_on' are NoH_NoC_reqs 1 or 0, calculated with
  the lines with which ApplyAST_<zone> of mixed mode calculates it (the coils of the VRF systems of accim, or the load
  to the setpoints of the existing HVAC systems, of the previous timestep), so they need 'vrf_mm' or 'ex_mm'
  (`ValueError` otherwise, as v03 says) and `compute_setpoints` cannot calculate them (`ValueError`);
  ('metric_below', x) is metric < x, ('metric_above', x) is metric > x, and ('metric_between', (x1, x2)) is
  x1 <= metric <= x2, as the applicability limits of the ACCIS (`>=` and `<=` within, `<` and `>` outside).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #23).
- Verdict (v04 §5, #23): Accepted as is.

### 2026-11-09 — B2: the regimes in the zones and in the parametric module

- Context: v03 does not say whether the regimes can differ between zones, nor which coefficients the factory
  `custom_regime_parameters(n)` makes parameters ("CustAST_m_1, CustAST_n_1, ...").
- Options considered: the same regimes in all the zones whose comfort standard is 99 (`zone_arguments` cannot give
  them); in the parametric module, the eight coefficients of each regime (not the values of its condition), as the
  parameters `custom_regime_<regime>_<field>` of the accim custom models (accepted by `set_parameters` and
  `accis_parameter`, applied by BESOS through `param_accis.modify_custom_regime`) and the classes `CustAST_m_1`,
  `CustAST_n_1`, `CustAST_ACSToffset_1`, `CustAST_AHSToffset_1`, `CustAST_ACSTall_1`, `CustAST_ACSTaul_1`,
  `CustAST_AHSTall_1` and `CustAST_AHSTaul_1` of the factory.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #24).
- Verdict (v04 §5, #24): Accepted; regimes by zone would be a future P2 task, if they are needed.

### 2026-11-09 — B3: what `load_comfort_standards` does by default

- Context: the prompt asks for `load_comfort_standards(yaml_path)` returning the definitions, and
  `register_comfort_standard(definition)`; it does not say whether loading registers them.
- Options considered: (a) `register=True` by default (loading a file makes its comfort standards usable, as the GUI
  needs), `register=False` to only read them, `replace=False` (a number already registered raises a `ValueError`);
  (b) only read, and register with `register_comfort_standard`.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #25).
- Verdict (v04 §5, #25): Accepted as is.

### 2026-11-09 — B3: comfort mode 2 and the outdoor metric of the comfort standards defined by their data

- Context: the comfort modes of the built-in comfort standards are 0 (static setpoints), 1 (adaptive when applicable,
  otherwise static), 2 (otherwise the static setpoints of ISO 7730) and 3 (otherwise horizontally extended); v03 lists
  `comfort_modes: [0, 1, 2, 3]` for JPN Aqilah 2025 but defines only `static_setpoints` (modes 0 and 1). The code has
  ISO 7730 static setpoints for comfort mode 2 only for the categories 80 and 90 (25/27 °C cooling and 19/22 °C heating
  with 80; 24/26 and 20/23 °C with 90, below/above the limits, the same in comfort standards 2, 3, 6, 9–12, 15, 16 and
  21). The metrics of B1 other than PMOT and RMOT are calculated by the EMS code of the custom model with the inputs
  `CustAST_metric`, `CustAST_alpha` and `CustAST_days` of the zone.
- Options considered: comfort mode 2 (a) only with the categories 80 and 90, with those values (`ValueError`
  otherwise), or (b) a key with the static setpoints of comfort mode 2; the metric (a) through the inputs of the zone
  (the zones of a registered comfort standard get those of its metric; a zone keeps them when `modify_accis` gives it
  another comfort standard), or (b) an EMS variable of its own for each registered comfort standard.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): options (a) and (a) decided provisionally (the code's ISO 7730 values; one EMS code of the outdoor
  metric for all), pending author.
- Status: answered by the author on 2026-11-10 (accepted with a note; v04 §5, #26).
- Verdict (v04 §5, #26): Accepted with a note: document that comfort mode 2 (the static setpoints of ISO 7730 out of the applicability) is not defined for the categories I–IV of a YAML file (task G5).

### 2026-11-09 — B3: one regime for each comfort standard defined by its data

- Context: the design of B3 gives `ComfortStandardDefinition` `regimes: Tuple[CustomRegime, ...]  # B2; one regime for
  a single line`, but its YAML schema has one comfort temperature, one applicability and no conditions, and neither v03
  nor the brief say how comfort modes 0 to 3 apply with several regimes (which limits give the static or the extended
  setpoints), nor how a YAML file writes them.
- Options considered: (a) one regime with the condition 'always' (several, or another condition, raise a
  `ValueError`), whose offsets are added to those of the categories; the YAML files give it with
  `comfort_temperature` and `applicability`; (b) several regimes, written into the branches of SetComfTemp, SetAppLimits
  and ApplyCAT with the conditions of B2.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally, pending author. `TODO.md` has the task.
- Status: answered by the author on 2026-11-10 (accepted for now; v04 §5, #27).
- Verdict (v04 §5, #27): Accepted for now; several regimes in a YAML file follow the decision of v04 §6.4 (task H5).

### 2026-11-09 — B3: the data of the comfort model of Qatar of the sample files

- Context: decision D11 asks that the YAML files of B3 ship with the two examples of v03, JPN Aqilah 2025 and Qatar
  (Indraganti & Boussaa 2018, offices with HVAC). For Qatar, v03 (B3 and §11.5) gives the comfort temperature
  (`Tc = 0.049·Tr + 22.5`), the citation and the statistics (N = 3742, R² = 0.015, SE = 0.007, p < 0.001; `Tr` with mean
  30.7 °C and SD 6.4; mean comfort temperature 24.0 °C), but writes "—" for its band, its applicability and its metric:
  `Tr` is "a running mean outdoor temperature", without α or days. The article is not one of the sources of this
  session, and the EMS cannot calculate setpoints without a metric, a band and limits.
- Options considered: (a) ship the file with the data of v03 and the missing keys empty (null), so
  `load_comfort_standards` rejects it with a message that names the keys, until the author adds them; (b) fill the
  missing keys with assumed values (a metric, the band of ASHRAE 55, limits from the range of `Tr`); (c) ship only the
  file of JPN Aqilah 2025.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally (nothing invented, D11 kept), pending author. `TODO.md` has the task.
- Status: answered by the author on 2026-11-10 (changed; v04 §5, #28).
- Verdict (v04 §5, #28): Changed: the YAML file is completed with the data of v04 §6.3, so that it loads (task G5).

### 2026-11-09 — B4: how the static setpoints of JPN Aqilah 2025 are configurable (decision D2)

- Context: decision D2 says that the static setpoints of comfort mode 1 are 20.0 °C for heating and 28.0 °C for
  cooling "by default, configurable", documented as a choice of the user; it does not say how. The setpoints of the
  built-in comfort standards are literal lines of the EMS, and their arguments are those of `AddAccis`.
- Options considered: (a) 20 and 28 °C in the lines of comfort standard 23 (comfort modes 0 and 1), and other values
  through a comfort standard defined by its data with the same data and other `static_setpoints` (B3; the YAML file
  of the sample files is a copy to edit), without new arguments; (b) new arguments of `AddAccis`, `modify_accis` and
  `zone_arguments` (for instance `static_heating_setpoint` and `static_cooling_setpoint`), inputs of the zones of
  comfort standard 23 that its lines read, with the GUI and the parametric module; (c) inputs of the zones without
  arguments (edited in `SetInputData_<zone>`).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally (no new arguments, which are hard to take back; (b) can be added
  later without breaking anything), pending author. `TODO.md` has the task.
- Status: answered by the author on 2026-11-10 (changed; v04 §5, #29).
- Verdict (v04 §5, #29): Changed: new arguments `static_heating_setpoint` and `static_cooling_setpoint` (v04 §6.2; task G4).

### 2026-11-09 — B4: the running mean of JPN Aqilah 2025 (comfort standard 23)

- Context: the model of Aqilah et al. (2025, equation 8) uses `Trm = α·Trm−1 + (1 − α)·Tod−1` with α = 0.8 (McCartney
  & Nicol, equation 7), "started a week before the day of the survey" (v03, B4). EnergyPlus calculates the running mean
  of CEN 15251 with α = 0.8 (RMOT, Engineering Reference 19.1, equation 19.82: the same recursion, begun with a sum of 7
  days that is not divided by 1 − α⁷), which INT EN16798 (1) uses; B1 gives the EMS the exact recursion (`rmot_alpha`,
  begun with the weather file), which needs the EMS code of the outdoor metric in the output IDFs and `epw`.
- Options considered: (a) RMOT of EnergyPlus, as INT EN16798: the comfort standard has literal lines, no EMS code of the
  outdoor metric and no inputs of it in its zones; (b) `rmot_alpha` of B1, as the YAML file of the sample files (101).
  They differ by less than 0.05 °C after three weeks with `Seville_Present.epw` (section 4.2.2 of the detailed use).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): option (a) decided provisionally (as the other comfort standards with this running mean; (b) is
  available as a comfort standard defined by its data), pending author.
- Status: answered by the author on 2026-11-10 (accepted without a weather file; changed with one; v04 §5, #30).
- Verdict (v04 §5, #30): Accepted for the models without a weather file: Aqilah et al. (2025) use α = 0.8 begun a week before (equation 7), and the RMOT of EnergyPlus is α = 0.8 truncated at 7 days (Engineering Reference 19.82), the same definition in practice, to be documented in the docstring of comfort standard 23. With a weather file given to `AddAccis`, finding B4-1 of v04 §3.1 applies (the RMOT of EnergyPlus begins about 21 % below the running mean, and the deficit decays as 0.8^n): comfort standard 23 uses `rmot_alpha` begun with the weather file, and the RMOT of EnergyPlus otherwise, with a warning (task G4).

### 2026-11-10 — C2: Method C (the PPD-weighted hours) as an objective

- Context: Method C weighs each occupied hour outside the range with PPD(PMV)/PPD(PMVlimit) (ISO 7730:2025, formula
  (5)). The models with temperature setpoints do not calculate the PMV (the Fanger model of their People objects only
  with `setpoint_type='pmv'`), and the setpoints based on the PMV control an index (aPMV, ePMV or PMV) whose setpoints
  are not PMV limits but for the PMV index.
- Options considered: (a) not counted until the author chooses (blocked task in `TODO.md`); (b) the EMS of
  `accim.sim.pmv_index` counts it with the PMV of each zone and the PMV setpoints of its thermostats without the
  tolerance (the inverse of the setpoints of the index), only for the PMV index or for all; (c) the models with
  temperature setpoints get the Fanger model and fixed PMV limits of a category of EN 16798-1 (their output IDFs change,
  and their PMV depends on clothing, activity and air speed that they do not set).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): (a) decided provisionally (the most conservative: no output IDF changes and no choice of PMV or limits
  is made for the author), pending author.
- Status: answered by the author on 2026-11-10 (accepted for now; v04 §5, #31).
- Verdict (v04 §5, #31): Accepted for now; the decision of v04 §6.5 unblocks Method C for the setpoints based on the PMV only (task H3).

### 2026-11-10 — C2: how the long-term comfort objectives reach the optimisation, and with which range

- Context: v03 (C2) asks for `hours_outside_range` (Method A), `degree_hours` (Method B) and `ppd_weighted_hours`
  (Method C) of CEN/TR 16798-2:2019, Annex D, in `objectives.py`, by zone and building and by warm and cold period,
  "with the categories of EN 16798-1 as ranges", and the deviations of Table E.1 as constraints; it has no prompt, and
  the brief no adjustment. The reducers of besos get one output (`EPResults`) each, so they cannot combine the
  operative temperature, the limits and the occupants that the functions of D1 need.
- Options considered: (a) the EMS counts the indicators in each timestep (summed EMS outputs of each zone and of the
  building), opt-in, and the reducers sum them; (b) only after the simulations (`Table(long_term_indicators=True)` of
  D1), which a parametric study can use but an optimisation cannot; (c) reducers of the operative temperature with fixed
  limits, which cannot leave out the hours without occupants. For the range: (i) the setpoints without the tolerance of
  the ACCIS (`AHSTnoTol`, `ACSTnoTol`), those of the hour counters of accim and of `Table(long_term_indicators=True)`,
  which are the limits of the categories of EN 16798-1 with INT EN16798 (1) within its applicability; (ii) fixed ranges
  of the categories (Table B.2 of EN 16798-1, for instance), independent of the comfort model of the control. For the
  building: (1) the sums of the zones, as D1; (2) their means, as `add_building_averages`.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): (a), (i) and (1) decided provisionally (`report_long_term_discomfort=False` by default, so the output
  IDFs do not change; the same limits as D1 and the other hour counters; the EnergyPlus comfort status of
  `hours_outside_comfort` stays the objective independent of the control), pending author. The constraint bound of
  `deviation_constraint_bound` is that of the simulated period (the yearly criterion); the weekly and monthly ones are
  checked after the simulations (`TODO.md`). The setpoints based on the PMV are left out (`ValueError`): their zones do
  not keep the setpoints of the ACCIS.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #32).
- Verdict (v04 §5, #32): Accepted as is.

### 2026-11-10 — E4: how morph_epws delegates in pyfwg, and what "accepts TMY of pyweatherfiles" means

- Context: v03 (E4): "`morph_epws()` delega opcionalmente en `pyfwg` (Future Weather Generator) y acepta TMY de
  `pyweatherfiles`; sólo si están instalados (`accim[weather]`)", with a notebook; no prompt, and the brief no
  adjustment. pyfwg 0.4.0 (PyPI) runs the global, Europe and CORDEX distributions of the tool
  (`morph_epw_global`, `morph_epw_europe`, `morph_epw_cordex`), checks the parameters and supports the versions 3, 4
  and 5 of the global tool; pyweatherfiles generates typical meteorological years (`TMYGenerator`, exported to CSV,
  TMY or XLSX) and writes EPW files from hourly data (`HourlyEPWConverter`).
- Options considered: for the delegation, (a) a new argument `engine` ('java' by default, as before; 'pyfwg'), (b)
  pyfwg whenever it is installed (the default behaviour of `morph_epws` would change with the packages of the
  environment); for the distributions, (i) the global one only (that of the command of `engine='java'`, with its
  options), (ii) all those of pyfwg (their options differ); for pyweatherfiles, (1) `morph_epws(engine='pyfwg')` takes
  paths of EPW files of any folder, such as those that pyweatherfiles writes, and the docs say how to get them, (2)
  `morph_epws` takes the objects or TMY files of pyweatherfiles and converts them (a base EPW and the columns would be
  new arguments).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): (a), (i) and (1) decided provisionally (the default behaviour does not change; `pyfwg_arguments` gives
  the other arguments of `pyfwg.morph_epw_global`), pending author. The notebook waits for the jar of the tool
  (`TODO.md`).
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #33).
- Verdict (v04 §5, #33): Accepted as is.

### 2026-11-10 — A4: the models, hours and range of the setpoints of the ATHB

- Context: the prompt of A4 asks for the hook of the backend of the Python API that sets the operative temperatures of
  the ATHB setpoints "to the setpoint schedule actuators used by the ACCIS", and `apply_athb_setpoints` that prepares
  the IDF; it does not say which models (mixed mode, whose windows follow the setpoints of the ACCIS), whether the
  setpoints apply without occupants, nor the range of the bisection.
- Options considered: models: (a) full air-conditioning only (`ValueError` in mixed mode), (b) also mixed mode (the
  windows would follow the adaptive setpoints and the HVAC the ATHB ones); hours: (i) every timestep, as the ACCIS in
  full air-conditioning, (ii) only with occupants (the PMV-based setpoints of accim set back the thermostats without
  occupants); range: 10–30 °C (the air temperatures with which ISO 7730:2025 uses the PMV, v03 C1), with its limits as
  the setpoints out of it, or a wider one.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): (a), (i) and 10–30 °C (an argument, `temperature_range`) decided provisionally (the most conservative:
  the ACCIS keeps controlling everything but the setpoints of the HVAC, and the PMV is used within its range), pending
  author. Also provisional: the ATHB_PMV of each zone is reported from its air and mean radiant temperatures (the
  setpoints, for both equal to the operative temperature); at the first timestep of each environment the running mean
  is 0, as for the ACCIS; the cache or table of v03 (performance) is not needed (about 1 ms per zone and timestep).
- Status: answered by the author on 2026-11-10 (accepted with a note; v04 §5, #34).
- Verdict (v04 §5, #34): Accepted with a note: the range of 10–30 °C is that of the validity of the PMV (ISO 7730:2025 §4: ta 10–30 °C); the ATHB setpoints in mixed mode stay a P2 task (`TODO.md`).

### 2026-11-10 — A6: which setpoints of SET, PPD or cooling effect

- Context: v03 (A6, no prompt) gives two ways for the setpoints of the SET, (a) a proportional control in Erl of the
  setpoint from the SET of the previous timestep (k ≈ 0.8, with saturation; "sencillo pero con retardo y posible
  oscilación") and (b) a hook of the API backend with `pythermalcomfort.models.set_tmp` and bisection ("exacto"); the
  PPD through A2 (the PMV setpoints of the categories of ISO 7730:2025, Table A.1); and names the cooling effect
  without a design; it gives no defaults for the SET setpoints, the metabolic rate, the clothing or the air speed.
- Options considered: (b) only, as A4, with required arguments (chosen); (a) also; the cooling effect with some index
  and setpoints (not designed in v03). The SET of pythermalcomfort crashes in the callbacks of EnergyPlus, so (b) became
  a table of the setpoints by relative humidity (every 1 %, interpolated), without an output of the SET.
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): (b) with the table decided provisionally; (a) and the cooling effect wait for the author (blocked task
  in `TODO.md`).
- Status: answered by the author on 2026-11-10 (changed; v04 §5, #35).
- Verdict (v04 §5, #35): Changed: the table by relative humidity is replaced by the convergence plan A6 → F1 of v04 §4.6 (the table stays the default method of `SetSetpointHook`, and a method by bisection in the callbacks is added, task G3); the Erl way (a) is discarded, since the author chose the API backend in block F; the cooling effect is postponed to F3 (an indicator, not a setpoint).

### 2026-11-10 — D2 (completed): the names in Table of the optional outputs of the ACCIS and of the ATHB

- Context: v03 (D2) asks Table to recognise `ATHB_PMV_<zone>`, `Tout_metric` and `HoursBelow_*_<zone>` in the renaming
  and in the figures and `wrangled_table`; it does not give their names in Table, nor those of `Tout_metric_<zone>`,
  `CustomRegime_<zone>` (B2, added to the task in `TODO.md`) or the outputs of C2, nor their block and building values.
- Options considered: the outdoor metric of each zone: (a) it keeps its EMS name, as the comfort temperature and the
  setpoints of each zone of the ACCIS (chosen), or (b) `<zone>_Tout_metric (°C)`, which contains `Tout_metric (°C)`, the
  name of that of the model, so the figures would take the zones with it; the outputs of C2: (i) the same names as the
  indicators of `Table(long_term_indicators=True)`, `<zone>_Hours Above Upper Limit (h)`... and `Building_...` for the
  EMS sums of the building (chosen), or (ii) not renamed (v03 does not list them); block and building values for the
  hours, the degree hours and the ATHB (as for the index of the PMV-based setpoints), not for the regime and the outdoor
  metric of the zones (as for the schedules of the thermostats).
- Owner: the author.
- Provisional decision (pending author until 2026-11-10): (a), (i) and the levels above decided provisionally (no name contains another one, and the names follow
  those that Table already gives), pending author.
- Status: answered by the author on 2026-11-10 (accepted; v04 §5, #36).
- Verdict (v04 §5, #36): Accepted as is.

## 2026-11-10 — The optional outputs of the ACCIS and of the ATHB in Table (D2, completed)

- **Status**: accepted (proposal D2 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md`, the outputs of A4, B1 and B5 that it
  lists, with those of B2 and C2; the names decided provisionally, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]])
- **Context**: D2 was done on 2026-11-09 for the PMV-based setpoints, before the outputs of the other proposals existed;
  Table dropped the optional outputs with `standard_outputs=True`, kept their EMS names in capitals without block and
  building values, and added up the outputs of the ATHB over time.
- **Decision**: a module `accim.data.postprocessing.optional_output_columns`, as `pmv_index_columns`, with the names of
  Table (`<zone>_HoursBelow_<T> (h)`, `<zone>_Hours Above Upper Limit (h)`, `Building_...`, `<zone>_ATHB_PMV`,
  `<zone>_CustomRegime`, `Tout_metric (°C)`), what is averaged and what has block and building values; the outdoor metric
  of each zone keeps its EMS name, so that no name contains another one.
- **Consequences**: Table keeps and names every optional output of 1.2.0; a test checks the names against the modules of
  `accim.sim` that create the outputs, so a new optional output needs its name in Table.

## 2026-11-10 — The setpoints of the SET are a hook of the API backend with a table by relative humidity (A6)

- **Status**: accepted (proposal A6 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md`, way (b); decided provisionally,
  answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]]);
  partly superseded: the way the hook gives its setpoints, by
  [[decisions.md#2026-11-10 — The hooks of the setpoints run before the EMS programs and give their setpoints to the ACCIS through a program of each zone (G1)|G1]],
  and the rest by the convergence plan A6 → F1 (verdict #35)
- **Context**: v03 gives the SET setpoints by Erl (approximate) or by a hook with pythermalcomfort (exact), and the PPD
  through the PMV setpoints; the SET of pythermalcomfort stops EnergyPlus when it is calculated in its callbacks
  (corrected by G3: only at its first call in a process that has loaded the library of the API of EnergyPlus,
  in Python 3.14.3 with numba 0.68.1).
- **Decision**: `apply_set_setpoints` and `SetSetpointHook` in `accim.sim.comfort_hooks`, as the ATHB, with the setpoints
  calculated by bisection for each relative humidity (0–100 %, every 1 %) when the hook is made and interpolated in the
  callbacks; no output of the SET; the PPD documented as the PMV setpoints of `apply_pmv_setpoints`.
- **Consequences**: the hook takes about 1.5 s to be made, and nothing of pythermalcomfort runs in the callbacks; the
  SET of the zones is calculated after the simulations; the Erl way and the cooling effect wait for the author.

## 2026-11-10 — The setpoints of the ATHB are a hook of the backend of the Python API on the setpoints of the ACCIS (A4)

- **Status**: accepted (proposal A4 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md`, its prompt, the adjustment of the
  brief and D10; details decided provisionally, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]]);
  partly superseded: the way the hook gives its setpoints, by
  [[decisions.md#2026-11-10 — The hooks of the setpoints run before the EMS programs and give their setpoints to the ACCIS through a program of each zone (G1)|G1]]
- **Context**: the ATHB (Schweiker, 2022) needs the whole PMV with the adapted clothing and metabolic rate in each
  timestep, which the EMS cannot calculate; the backend of the Python API of accim 1.0.0 runs Python hooks after the
  EMS programs.
- **Decision**: `accim.sim.comfort_hooks.apply_athb_setpoints` adds to a model with the ACCIS (full air-conditioning)
  the sensors and outputs of the ATHB and returns `AthbSetpointHook`, which sets the actuators of the setpoint
  schedules of the ACCIS to the operative temperatures of the ATHB setpoints, found by bisection with
  `pythermalcomfort.models.pmv_athb` (imported only then, the extra `accim[comfort]`); `run_ep` gets `hooks` (API
  backend only).
- **Consequences**: the ACCIS keeps its programs, thermostats and outputs, and the hook replaces its setpoints; the
  model needs the API backend and the hook (the EMS gives the ACCIS setpoints); pythermalcomfort needs Python 3.11 or
  later, so the setpoints of the ATHB too; the arguments of the hook are not in the model (`TODO.md`).

## 2026-11-10 — morph_epws delegates in pyfwg on request, for the global tool, and pyfwg and pyweatherfiles are the extra accim[weather] (E4)

- **Status**: accepted (proposal E4 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md`, which has no prompt; the design
  decided provisionally, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]])
- **Context**: `morph_epws` ran the Future Weather Generator with Java from the command line, with the arguments of an
  earlier version of the tool; v03 asks for an optional delegation in pyfwg and the TMY of pyweatherfiles, only if they
  are installed (`accim[weather]`, the extra of v03, E3).
- **Decision**: `engine='pyfwg'` (`'java'` by default) runs the global tool through `pyfwg.morph_epw_global`, with the
  options of `morph_epws` and `pyfwg_arguments` for the others, and renames and moves the future EPWs as the Java
  engine does; pyfwg is imported only then. `setup.py` gets the extra `weather` (`pyfwg>=0.4.0`, `pyweatherfiles`);
  accim does not import pyweatherfiles: its EPWs are morphed by path.
- **Consequences**: the default behaviour of `morph_epws` does not change; with pyfwg, the versions 3, 4 and 5 of the
  global tool and EPWs of any folder can be used; the other distributions are run with pyfwg directly; the notebook and
  the test with the tool wait for its jar.

## 2026-11-10 — The long-term comfort objectives are EMS counters of the ACCIS with the range of its setpoints, opt-in (C2)

- **Status**: accepted (proposal C2 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md`, which has no prompt; the design
  decided provisionally, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]])
- **Context**: v03 asks for the indicators of CEN/TR 16798-2:2019 (Annex D: Methods A, B and C) as objectives of the
  parametric and optimisation module, reusing D1, and the deviations of Table E.1 as constraints. The reducers of besos
  get one output each, while the indicators need the operative temperature, the limits and the occupants together.
- **Decision**: with `report_long_term_discomfort=True` (False by default), the EMS of each zone counts Methods A and B
  in each timestep with the setpoints without the tolerance as the limits, as the hour counters of the ACCIS and
  `Table(long_term_indicators=True)` of D1 (`accim.sim.ems.long_term_discomfort`), with the sums of the zones for the
  building; `hours_outside_range` and `degree_hours` sum these outputs, and `deviation_constraint_bound` gives the
  bound of a constraint with Table E.1 (`deviation_limit` of D1). Method C is not counted (it needs a PMV and limits
  that the author has to choose).
- **Consequences**: the output IDFs do not change unless it is asked; the objectives follow the comfort model of the
  control (the comfort status of EnergyPlus stays the objective independent of it); the setpoints based on the PMV
  cannot have them; the weekly and monthly deviations of Table E.1 are checked after the simulations.

## 2026-11-09 — JPN Aqilah 2025 is the built-in comfort standard 23, defined by its data, with the running mean of EnergyPlus (B4)

- **Status**: accepted (proposal B4 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md` with decisions D1 and D2 of the
  brief; two details decided provisionally, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]])
- **Context**: v03 asks for the adaptive model of Japanese dwellings in free-running mode of Aqilah et al. (2025) as a
  new comfort standard, without changing JPN Rijal (3); D1 gives it the number 23 and D2 the static setpoints of 20 and
  28 °C, configurable. A new built-in comfort standard changes the chains of `SetComfTemp`, `SetAppLimits`, `ApplyCAT`,
  `CountHours_<zone>` and `SetVST`, which the output IDFs of the other comfort standards also have (`SetVST` whole).
- **Decision**: its EMS code is written as that of the comfort standards defined by their data (B3): literal branches
  (`program_lines.BUILT_IN_BRANCHES`) added at the end of the literal chains of accim 1.1.0, and its setpoint lines,
  equal to those that `standard_lines` writes from its definition (`standards.built_in_definitions()`), which also
  gives its source and evidence to `print_setpoint_ems_code`; its running mean is RMOT of EnergyPlus, as for INT
  EN16798; its static setpoints are literal (20/28 °C), and other values are given with a comfort standard defined by
  its data with the same data.
- **Consequences**: the output IDFs of `AddAccis` of the other comfort standards do not change; the models with the
  code of all the comfort standards (`add_accis_to_idf`) gain that of 23 (7 golden files written again, only
  additions); the models of earlier versions cannot be given 23 (`ValueError`); arguments for its static setpoints
  wait for the author.

## 2026-11-09 — Comfort standards defined by their data are registered for the session, and their EMS code is added at the end of the chains of the built-in ones (B3)

- **Status**: accepted (proposal B3 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md` with decisions D1 and D11 of the
  brief; four details decided provisionally, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]])
- **Context**: adding a comfort model needed changes in the catalogue, the chains of the EMS programs, the setpoint
  lines and the GUI, and a release. The prompt asks for `ComfortStandardDefinition`, `register_comfort_standard()`,
  `load_comfort_standards()` with the YAML schema of v03, Erl built from the registry for the numbers 100 or more while
  the built-in comfort standards keep their literal lines (byte-identical output IDFs), the two YAML examples of v03,
  a How-to notebook, the GUI lists from the registry and `print_setpoint_ems_code` with the evidence.
- **Decision**: `accim.sim.standards` keeps the registry of the Python session (`register_comfort_standard`,
  `load_comfort_standards`, which registers by default); the new module `accim.sim.ems.standard_lines` writes the
  branches `elseif ComfStand == <n>` of a definition (SetComfTemp, SetAppLimits, ApplyCAT and, with a metric other
  than PMOT, CountHours and SetVST) and its setpoint lines, as those of the built-in comfort standards, and
  `accim.sim.ems.program_lines` adds them at the end of the literal chains, which do not change; the metrics that the
  EMS calculates use the EMS code of the outdoor metric of the custom model (B1), through the inputs of the zones of
  the comfort standard; a definition has one regime 'always'; comfort mode 2 uses the ISO 7730 values of the code
  (categories 80 and 90 only); a negative slope is written with the intercept first (Erl takes no minus sign after a
  multiplication sign); the processes of the parallel simulations of the parametric module receive the definitions.
- **Consequences**: the output IDFs of the built-in comfort standards do not change, with or without registered ones
  (golden master; each output IDF of `AddAccis` only has the code of its comfort standards), while the models of
  `add_accis_to_idf` have the code of those registered when they are made; the registry must be loaded again in each
  session; the Qatar example is incomplete and rejected until the author gives its metric, band and limits.

## 2026-11-09 — The custom model has several regimes, selected in each timestep by a program of each zone (B2)

- **Status**: accepted (proposal B2 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md` with decision D6 of the brief;
  four details decided provisionally and one left open, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]])
- **Context**: many comfort models have several equations or limits, each one under some conditions; the custom model
  (comfort standard 99) had one set of coefficients, the inputs `m`, `n`, `CustAST_*` of `SetInputData_<zone>`. The
  prompt asks for `CustomRegime`, `custom_regimes` in `AddAccis`, an Erl chain `if/elseif` in priority order that
  leaves `SetComfTemp`, `SetAppLimits`, `ApplyCAT` and the setpoint lines unchanged, the scalar arguments as a regime
  'always' (identical output IDFs without regimes), a `ValueError` for 'hvac_off'/'hvac_on' without mixed mode, and the
  factory `custom_regime_parameters(n)`.
- **Decision**: `accim.sim.arguments.CustomRegime` (frozen, checked) and `check_custom_regimes`; the module
  `accim.sim.ems.custom_regimes` writes `SelectCustomRegime_<zone>` in the zones of the custom model, run right before
  `SetAppLimits`, which sets the inputs of the custom model of the zone (so the category offsets still apply) and
  `CustomRegime_<zone>` (an EMS output, 0 when the scalar inputs apply, which are the appended regime of D6); the
  conditions reuse the lines of the cooling season of `SetAST_Master` and those of `NoH_NoC_reqs` of `ApplyAST_<zone>`;
  the outdoor metric of B1 rewrites them as the other programs of the custom model; `custom_regimes_of` reads the
  regimes back from the Erl (the comments of the programs are lost when eppy reads an IDF), for
  `verify_accim_simulation` and the parametric module (`custom_regime_<regime>_<field>`, `modify_custom_regime`,
  `custom_regime_parameters(n)`).
- **Consequences**: the output IDFs without regimes do not change (golden master), the regimes need comfort standard 99
  and `setpoint_type` 'temperature', and `compute_setpoints` cannot calculate the conditions of the HVAC system; the
  regimes use the outdoor metric of the zone (an outdoor metric for each regime is pending the author).

## 2026-11-09 — The indicators of the long-term discomfort are functions of a module of their own, and Table gives those of the temperature on request (D1)

- **Status**: accepted (proposal D1 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md` with decision D8 of the brief;
  three details decided provisionally, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]])
- **Context**: CEN/TR 16798-2:2019 (Annex D: Methods A, B and C; Annex E: Table E.1) is the reference of the long-term
  evaluation, since ISO 7730:2025 left it out (checked in the TR, pages 68–71, and in ISO 7730:2025, formula 5). The
  prompt asks for pure pandas functions, `Table(long_term_indicators=True)` with the setpoints without tolerance as
  limits, and tests of Table D.1, which D8 replaces with analytic tests (Method B), the PPD formula (Method C) and the
  PPD at 0, ±0.5 and ±1.
- **Decision**: `accim.data.postprocessing.long_term_discomfort` with `hours_outside_range`, `degree_hours`,
  `ppd_weighted_hours`, `ppd_from_pmv`, `deviation_check` (`DEVIATION_LIMITS`, levels '3%' and '6%') and
  `hours_below`, on Series of each row, with the occupancy and the hours of each row; `table_indicators` and
  `Table(long_term_indicators=True)` give Methods A and B of each simulation, zone and building, in the attribute
  `long_term_indicators`, separate from the constructor (R-04); the GUI shows them.
- **Consequences**: the tables without the option and their files do not change. With timestep tables, the indicators
  of Table are those of the CSV files (checked against a direct calculation with a simulation of B5); with hourly rows
  of timestep outputs, they use the means of each hour.

## 2026-11-09 — The parametric module varies the inputs of the PMV and the outdoor metric of the custom model (C1)

- **Status**: accepted (proposal C1 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md`, with the adjustment of the brief:
  `clothing_insulation`/`activity_level` instead of `clo`/`met`; four details decided provisionally, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]])
- **Context**: the parametric module had no parameters for the clothing insulation, the activity level or the air
  velocity, nor for the new arguments of B1 and B5; the prompt asks for the classes `Clo`, `Met`, `AirVelocity`,
  `ExpectancyFactor`, `HeatingSetpointFloor`, `CoolingSetpointCeiling`, `CustAST_metric`, `CustAST_alpha` and
  `CustAST_days`, with warnings outside the ranges of ISO 7730:2025 §4 and ASHRAE 55 (clo ≤ 1.5).
- **Decision**: the parameters `clothing_insulation`, `activity_level` (W/person) and `air_velocity` of the parameters
  types 'apmv setpoints' and 'epmv setpoints' call `set_pmv_input_parameters`, and warn outside
  `accim.constants.PMV_INPUT_RANGES` (ISO 7730:2025 §4, with A_Du = 1.8 m²) and above
  `ASHRAE55_MAX_CLOTHING_INSULATION`; `custom_outdoor_metric` (codes), `custom_alpha` and `custom_days` of the accim
  custom models set the inputs of B1 and its EMS code as `modify_accis` does, without removing the inputs given
  while the metric is 'pmot'; the wrapper classes have the names of v03 (with `AdaptiveCoefficientCooling` and
  `AdaptiveCoefficientHeating`); the full sets leave out a floor that is not lower than the ceiling. The factory of
  the regimes of B2 waits for B2.
- **Consequences**: the parameters of the PMV-based setpoints and of the accim custom models grow (the lists of
  `get_available_parameters()`, `test_epmv_parameters.py`, `test_legacy_names.py` and the GUI follow). A two-point
  design of `clothing_insulation` gives IDFs whose `Sch_Clo_<people>` schedules have each value (checked with
  `EvaluatorEP.generate_building` of besos, without simulating).

## 2026-11-09 — The setpoints of the ACCIS can have a floor and a ceiling, and the zones count the occupied hours below some temperatures (B5)

- **Status**: accepted (proposal B5 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md` with decision D5 of
  `notes/COPILOT_BRIEF_v1.2.0_v01.md`; four details were decided provisionally, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]])
- **Context**: EN 16798-1:2019 gives in Table B.2 the default design values of the indoor operative temperature
  (minimum for heating, maximum for cooling) of the buildings with mechanical cooling, and B.2.2 applies them in winter
  to those without it (checked in UNE-EN 16798-1:2020, pages 49 and 51). In accim, the applicability limits change the
  equation of the setpoints but do not bound them. B5 asks for `heating_setpoint_floor` (`AHSTfloor`) and
  `cooling_setpoint_ceiling` (`ACSTceil`), applied before ROUNDING in every comfort standard and comfort mode,
  `EN16798_TABLE_B2`, `report_hours_below` (`HoursBelow_<T>_<zone>`) and the parametric classes
  `HeatingSetpointFloor` and `CoolingSetpointCeiling`; D5: the setpoints based on the PMV have neither.
- **Decision**: `accim.sim.ems.setpoint_limits`: the zones with a floor or a ceiling get the optional inputs
  `AHSTfloor` and `ACSTceil` in `SetInputData_<zone>` and the program `ApplySetpointLimits_<zone>`, which
  `RunACCIS_<zone>` runs right after `SetAST`: it bounds AHST and ACST and runs the lines of ROUNDING again, so the
  setpoints are those of bounding before the rounding; the shared subprograms do not change. `report_hours_below`
  adds `CountHoursBelow_<zone>` after the other hour counters, with summed EMS outputs in hours. `AddAccis` rejects the
  floor and ceiling with `setpoint_type='pmv'`; `modify_accis` keeps them when its arguments are None; the parametric
  module sets them in all the zones. `get_setpoint_ems_code`, `compute_setpoints`, `verify_accim_simulation` (check 5)
  and the GUI (with the values of Table B.2) follow.
- **Consequences**: the output IDFs without a floor or a ceiling do not change (golden master). Since the cooling
  setpoint is rounded down strictly, a cooling setpoint bounded by the ceiling is one step of `setpoint_accuracy`
  below it (25.9999 °C with 26 °C and 10000), as with the lines of v03. With EnergyPlus 25.1, the setpoints of a winter
  and a summer week are within them and those of `compute_setpoints`, the counters are those of the occupants of the
  timestep and the operative temperature of the previous one, and both backends give identical results.

## 2026-11-09 — The custom model calculates its outdoor metric in Erl, only where a zone needs it (B1)

- **Status**: accepted (proposal B1 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md` with decisions D3 and D7 of
  `notes/COPILOT_BRIEF_v1.2.0_v01.md`; four details were decided provisionally, answered on 2026-11-10, see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]])
- **Context**: B1 asks for `custom_outdoor_metric` ('pmot' by default, 'rmot', 'rmot_alpha' with `custom_alpha`,
  'rmot_7day', 'daily_mean', 'ndrm' with `custom_days`, 'monthly_mean' and 'te_ref_nl') for the custom model, in a new
  Erl program SetOutdoorMetric without `EnergyManagementSystem:TrendVariable`, with `Tout_metric` as a global variable
  and an EMS output; D3: the running means begin with the values of the EPW given to AddAccis, or with PMOT and a
  warning, and 'monthly_mean' needs the EPW (ValueError); D7: alpha outside 0.6–0.9 and days outside 7–30 warn.
- **Decision**: `accim.sim.ems.outdoor_metric` writes three programs: `SetOutdoorMetric` (building, at
  BeginTimestepBeforePredictor before the zones: the hourly values of the end of each hour, `Minute > 59.5`, and at the
  first timestep of each day, `(Hour == 0) && (TimeStepNum == 1)`, the daily means `Tday_1...Tday_n` (n = max(30,
  `custom_days`)) and the means of the maximum and minimum `Tmid_1...Tmid_3`, without the warm-up days),
  `SetOutdoorMetric_<zone>` (run by `RunACCIS_<zone>` after its inputs `CustAST_metric`, `CustAST_alpha`,
  `CustAST_days`: the recursive running mean `RMOTa_<zone>` and `Tout_metric`) and `InitOutdoorMetric`
  (BeginNewEnvironment: the values are 0 until they begin). The EPW gives constants for the first day of the first
  RunPeriod (used if the environment begins that day; otherwise PMOT once it is not 0). `set_comfort_standard_code`
  writes these objects only if the model has the code of the custom model and a zone has a metric other than 'pmot';
  then `SetComfTemp`, `SetAST_CS99_0`, `CountHours_<zone>` and `SetVST` use `Tout_metric` instead of PMOT (constants
  `*_OUTDOOR_METRIC` of `program_lines`, `subprograms(outdoor_metric=True)`), and the outputs are `Tout_metric_<zone>`
  and `Tout_metric`. `modify_accis` keeps the metric when its arguments are None. `get_setpoint_ems_code`,
  `compute_setpoints` (`outdoor_metric_start`), `verify_accim_simulation` (`Check4_Tout_metric`), `Table` (averaged)
  and the GUI follow.
- **Consequences**: the output IDFs of the other comfort standards and of 'pmot' do not change (golden master). The
  built-in variable `TimeStepsPerHour` of the EMS Application Guide reads 0 at BeginTimestepBeforePredictor in
  EnergyPlus 25.1 (found with an EMS output of a copy of it, 2026-11-09), so the end of the hour is `Minute > 59.5`
  (the guide: Minute, 1.0–60.0, the end of the timestep). With EnergyPlus 25.1, every metric gives the values of
  `compute_setpoints` in every timestep, and both backends give identical results. The test of v03 (rmot_alpha(0.8)
  against the native RMOT, |Δ| < 0.05 K after 14 days) is made after 21 days: EnergyPlus begins its running mean of
  CEN 15251 with equation 19.82 not divided by 1 − α⁷ and uses the daily means of the first timestep of each hour,
  which gives 0.10 K on day 15 with `Seville_Present.epw` from 1 January, and less than 0.045 K from day 22.

## 2026-11-09 — The aPMV takes the adaptive coefficients of a catalogue, and with pmv_sign the coefficient of the side of the PMV (A3)

- **Status**: accepted (proposal A3 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md` with decision D4 of
  `notes/COPILOT_BRIEF_v1.2.0_v01.md`; the details below were not in the proposal: for the review of the author)
- **Context**: A3 asks for `APMV_ADAPTIVE_COEFFICIENTS` (Yao 2009, GB/T 50785-2012, the λN of Zhang 2024 as
  'literature'), keys in `adaptive_coefficient_cooling/heating` resolved in `generate_df_from_args`, a warning for
  the 'literature' entries, `get_adaptive_coefficients(key)` and `adaptive_coefficient_by='season'|'pmv_sign'`; D4
  keeps 'season' as the default. In the code, `apply_apmv_setpoints` goes through `accim.sim.pmv_index`, whose EMS
  programs choose the coefficient in `apply_aPMV_<zone>` (by season) and calculate the aPMV in `monitor_aPMV_<zone>`.
- **Decision**: the catalogue is in `accim.constants`, with the values of v03 §11.2 and A3. The keys are resolved by
  the engine (a new hook `PmvIndex.resolve`, also used by `generate_df_from_args`), so `apply_pmv_index_setpoints`
  takes them too; each argument takes the coefficient of its own side (changed on 2026-11-10: see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]]). With 'pmv_sign', the program
  of the setpoints does not choose the coefficient (the new hook `PmvIndex.seasonal_coefficient`), the monitor chooses
  it by the sign of the PMV of the zone (after `average_PMV_<zone>`, so with the PMV of the previous timestep also in
  zones with several People objects), and each setpoint is converted with the λ of its side ([[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]]). The
  `get_adaptive_coefficients` of `accim.sim.apmv` is that of `accim.sim.pmv_index`. The GUI keeps numbers in its
  fields: the list of the catalogue fills them and shows the grade, source and notes.
- **Consequences**: the output IDFs of 'season' do not change (golden master); 'pmv_sign' gives the same results with
  both backends and passes check 3 of `verify_accim_simulation`. Section 4.8 of
  [[../docs/source/4_detailed use.md]] and section 10 of [[../CAMBIOS_CODIGO_v1.2.0.md]].

## 2026-11-09 — verify_accim_simulation checks the indices of the PMV with the outputs at timestep frequency, and every comfort standard against compute_setpoints (E2)

- **Status**: accepted (proposal E2 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md` and its adjustment in
  `notes/COPILOT_BRIEF_v1.2.0_v01.md`; the details below were not in the proposal: for the review of the author)
- **Context**: E2 asks `verify_accim_simulation` to check ePMV = e·PMV (with PMV > 0, as implemented), aPMV =
  PMV/(1 + λ·PMV), the corrected activity level, `Tout_metric` (B1), the floor and ceiling of B5 and, for B3, the
  setpoints of the registered models against `compute_setpoints`. The EMS calculates the index at the beginning of
  each timestep from the PMV of the previous timestep and the occupants of the current one (checked with simulations
  of EnergyPlus 25.1: differences of 1e-16 with the outputs at timestep frequency); hourly outputs average both, so
  the relations do not hold in them.
- **Decision**: check 3 compares the index of each zone, the metabolic factor and the corrected activity level with
  their formulas applied to the PMV of the previous timestep, only with the outputs at timestep frequency (with hourly
  ones it warns that it needs them); the first timestep of each environment is not checked, and the expected values
  are independent of the Erl of the model, except the cooling season, which the programs of the model give. Check 4,
  only with the new argument `epw`, compares the setpoints of every zone of an output IDF of `AddAccis` with
  `compute_setpoints` (with the arguments of its program `SetInputData_<zone>`) and the running means of EnergyPlus
  with `energyplus_running_means`, in the run period, so the comfort standards of B3 will go through it. The checks of
  before do not change; the new ones have their own tolerance, `calculation_tolerance` (0.001).
- **Consequences**: the outputs of the indices, the metabolic correction and the setpoints of the ACCIS can be checked
  after a simulation; the checks of B1 and B5 wait for their outputs ([[../TODO.md]]). A wrong weather file makes check
  4 fail in every adaptive setpoint (not in the static ones). Section 4.6.1 of
  [[../docs/source/4_detailed use.md]] and section 9 of [[../CAMBIOS_CODIGO_v1.2.0.md]]; the 5.5–6.1 % of the brief
  is in [[questions.md]].

## 2026-11-09 — compute_setpoints runs the setpoint programs of the output IDFs with the running means of EnergyPlus, start-up transient included (E1)

- **Status**: accepted (proposal E1 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md` and decision D9 of
  `notes/COPILOT_BRIEF_v1.2.0_v01.md`; the details below were not in the proposal: for the review of the author)
- **Context**: E1 asks for `compute_setpoints`, which evaluates the Erl programs of `get_setpoint_ems_code` hour by hour
  with the running means as EnergyPlus calculates them ("both computed from the weather file, so no start-up
  transient"), tested against the hourly CSV of EnergyPlus within the rounding of `SetpointAcc`. But
  `get_setpoint_ems_code` gives text whose subprograms are cut to the lines of the comfort mode, which `SetAST_Master`
  cannot run. And EnergyPlus 25.1 (simulations of the sample model, and its `ThermalComfort.cc`) starts the running
  mean of CEN 15251 with equation 19.82 not divided by 1 − α⁷, takes the daily means of the simulated days from the
  first timestep of each hour, and its EMS reads the running means of the previous day at the first timestep of each
  day.
- **Decision**: a new function, `accim.utils.get_setpoint_ems_programs`, gives the programs by name with the whole
  subprograms (the text of `get_setpoint_ems_code` does not change). `compute_setpoints` runs them in each timestep, as
  `RunACCIS_<zone>` does, with the running means as EnergyPlus calculates them, including the start-up transient of
  CEN 15251 that v03 says does not exist (D9: reproduce the running means of EnergyPlus). The hourly values are the
  means of the timesteps, as the hourly EMS outputs of EnergyPlus; `applicable` and `cooling_season` are those of the
  last timestep of the hour. `outdoor_metrics` gives the metrics as the standards define them, apart from those of
  EnergyPlus (`energyplus_running_means`). The `.stat` file that EnergyPlus reads for ASHRAE 55 is not reproduced.
- **Consequences**: the values of `compute_setpoints` are those of the EMS outputs of EnergyPlus 25.1 to machine
  precision (the tests allow 0.0001 °C); a run period from 1 January has the low running mean of CEN 15251 of
  EnergyPlus in its first days. B1 can initialise its running means in Erl from `outdoor_metrics` (D3). Section 4.3.1
  of [[../docs/source/4_detailed use.md]] and section 8 of [[../CAMBIOS_CODIGO_v1.2.0.md]]; the `.stat` file, the leap
  years and two possible errors of comfort standards 9 and 10 found on the way are in [[../TODO.md]].

## 2026-11-09 — Table reads the CSV files of the simulations of any IDF and names the outputs of the setpoints based on the PMV after their zones, with names that do not contain each other (D2)

- **Status**: accepted (proposal D2 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v02.md` and `_v03.md`, which the author
  included in 1.2.0 on 2026-11-09; the details below were not in the proposal: for the review of the author)
- **Context**: D2 asks `Table` to recognise `ePMV_<zone>`, `e_<zone>` (`Expectancy Factor_<zone>`) and `aPMV_<zone>` in
  `rename_cols` and in `time_plot`. A simulation of the ePMV setpoints showed that `Table` could not read their CSV
  files at all: `run_ep` names them `<IDF>[<EPW>.csv`, and `Table` split every name into the twelve parts of the names
  of the output IDFs of `AddAccis`. It also added up their index and setpoints over time and took the corrected activity
  level for an energy. The figures of `Table` take the columns whose names contain the names they are given.
- **Decision**: the names with two parts give `Model` (the IDF) and `EPW`, and the other columns `CS_X`... `NS_X`, as
  the arguments of `AddAccis` that do not apply; other names stop `Table` with a clear `ValueError`. The outputs of the
  zones are named `<zone>_<name>`: the index and its coefficient with their names, the setpoints with the index in
  parentheses after them (`Heating Setpoint (aPMV)`, `Cooling Setpoint_No Tolerance (aPMV)`), so that no name contains
  another one (`<zone>_aPMV` would be part of `<zone>_aPMV Heating Setpoint`), the hour counters with `(h)`, the
  schedules of the thermostats `Thermostat Heating Setpoint (PMV)` and `Thermostat Cooling Setpoint (PMV)`. They keep
  their EMS names: `PMV_<zone>` of the PMV setpoints (`<zone>_PMV` is the PMV of EnergyPlus), `Occupied hours_<zone>`
  (the same column as `Occupied Hours_<zone>` of the ACCIS, which `Table` does not rename) and the outputs of the
  metabolic correction of the People objects of several zones; those of a People object of one zone get the name of
  the zone, `<zone>_Metabolic Correction Factor` and `<zone>_Corrected Activity Level (W/person)` (the
  `Activity_corrected_<zone>` of v03 of the proposals), with the mean of the People objects of a zone that has several.
  All but the hour counters are averaged over time; the index,
  the coefficient, the setpoints and the counters get block and building values. The names of the outputs come from
  `accim.sim.pmv_index` (`zone_outputs`), and what `Table` does with them is in the module
  `accim.data.postprocessing.pmv_index_columns`, not in the constructor of `Table` (R-04).
- **Consequences**: the GUI and `Table` make the tables and figures of these simulations, also together with those of
  the ACCIS (they are told apart by `Model`; `ComfStand` with one standard and `CS_X` is not a variable of the table, as
  the other `_X` values). The tables of the ACCIS do not change, unless they have `Zone Mean Air Temperature`. Section
  4.7.3 of [[../docs/source/4_detailed use.md]] and section 7 of [[../CAMBIOS_CODIGO_v1.2.0.md]]; the parts of D2 for B1
  and B5 are in [[../TODO.md]].

## 2026-11-09 — The priorities of TODO.md and the format of the references to issues and pull requests

- **Status**: accepted (the author approved both proposals of [[../TODO.md]] of 2026-10-31, 2026-11-09: "¿Apruebas las
  dos propuestas del TODO.md (prioridades y formato de enlaces)? Sí")
- **Context**: the conventions of [[../TODO.md]] named the priorities `P0`, `P1` and `P2` without criteria, and the
  tracking files referred to issues and pull requests in several ways ("PR #6", "EnergyPlus pull request 11409").
- **Decision**: `P0`, it stops users or a release now; `P1`, needed for the next release, or wrong behaviour that has
  a workaround, failing tests, or documentation that misleads; `P2`, improvements, refactors, reviews and tasks without
  a date; when in doubt, the lower priority, raised when a user is affected. References: `#123` for this repository and
  `owner/repo#123` for other repositories, which GitHub links (not inside code spans); full URLs only for other sites.
  The repository of EnergyPlus is now `NatLabRockies/EnergyPlus` on GitHub (`NREL/EnergyPlus` redirects to it), so the
  references use that name.
- **Consequences**: the conventions of [[../TODO.md]] have the criteria and the format, and those of
  [[../DEVLOG.md]] refer to them; the two references of [[../DEVLOG.md]] to the pull requests of EnergyPlus follow the
  format, and the dependency of R-01 in [[../ROADMAP.md]] is solved. The numbered "PR 1" to "PR 4" of the entries of the
  branch reviews are the steps of `notes/branch-reviews.md`, not pull requests of GitHub, and are kept.

## 2026-11-09 — The schedule of set_clothing_method is the clothing insulation schedule, and CalculationMethodSchedule has its own argument

- **Status**: accepted (the author answered the open question of `notes/questions.md`, 2026-11-09: "Opción (b)")
- **Context**: the design of A5 proposes `accim.sim.people.set_clothing_method(building, method, schedule=None)`
  without defining `schedule`. The field *Clothing Insulation Calculation Method* has three methods:
  `ClothingInsulationSchedule` reads the clothing insulation schedule, `DynamicClothingModelASHRAE55` no schedule, and
  `CalculationMethodSchedule` a schedule that chooses the method (1, the clothing insulation schedule; 2, the dynamic
  model) and, for the periods with 1, the clothing insulation schedule.
- **Decision**: `schedule` is the clothing insulation schedule (with `ClothingInsulationSchedule`, and for the periods
  of the method 1 of `CalculationMethodSchedule`; an error with `DynamicClothingModelASHRAE55`), and
  `calculation_method_schedule`, named as its field in the IDD, is the schedule that chooses the method, required with
  `CalculationMethodSchedule` and an error with the other methods. Without `schedule`, the People objects keep theirs.
  The function sets all the People objects (and the People:Instance objects of EnergyPlus 26.2), and checks the method,
  the schedules and the values of the calculation method schedule (1 and 2) before changing anything.
- **Consequences**: with `set_pmv_input_parameters` (`'dynamic_ashrae55'` and the values by season), accim sets the
  three methods of EnergyPlus; the clothing insulation as a function of the outdoor temperature, which needs E1, is
  the part of A5 that is left ([[../TODO.md]]). Section 4.8 of [[../docs/source/4_detailed use.md]] and section 4 of
  [[../CAMBIOS_CODIGO_v1.2.0.md]].

## 2026-11-09 — The activity level and the clothing insulation take values by season in set_pmv_input_parameters, with the cooling season of the setpoints, and 'dynamic_ashrae55' sets the dynamic clothing model of EnergyPlus

- **Status**: accepted (proposal A5 of the author's file of proposals after 1.1.0,
  `notes/PROPUESTAS_MEJORAS_post_1.1.0_v02.md`, done as its prompt asks; the author asked to work on the pending tasks
  of `TODO.md` and then on those of the changes of 1.2.0, "pero no quiero que te inventes nada")
- **Context**: `set_pmv_input_parameters` wrote a constant `Schedule:Compact` for each parameter of each People object,
  with one value for the model or a dictionary with a value for each target, and reused an existing schedule with its
  old value. A5 asks for `clothing_insulation` as a number, `'dynamic_ashrae55'` (the method
  `DynamicClothingModelASHRAE55` of the field *Clothing Insulation Calculation Method*, in the People objects of the
  IDDs of 9.4 to 25.2 and in the People:Instance objects of 26.2) or a dictionary by season "aligned with
  cooling_season_start/end", and the same dictionary for `activity_level`. The function had no cooling season, and its
  dictionaries already meant "by target".
- **Decision**: a dictionary whose keys are among `'heating_season'` and `'cooling_season'` is by season (with both
  keys and numbers, or a `ValueError`); any other one is by target, as before, and its values can also be dictionaries
  by season or `'dynamic_ashrae55'` (only for the clothing insulation). The keyword-only arguments
  `cooling_season_start` and `cooling_season_end` (after `verbose`, so that positional calls keep their meaning) have
  the defaults and the meaning of those of the setpoints (from the first day to the day before the second one, also
  across the new year), and give the `Through:` dates of the schedule, those of a year that is not a leap year, as
  `transform_ddmm_to_int`. `'dynamic_ashrae55'` only sets the method and keeps the clothing insulation schedule, which
  EnergyPlus does not read with it; a number or a dictionary by season sets `ClothingInsulationSchedule` back when the
  field has another method, and does not touch an empty field, so earlier models do not change. Each call replaces the
  schedules of the parameters that it receives, which fixes the reuse of the old value.
- **Consequences**: the user gives the same cooling season to the setpoints and to `set_pmv_input_parameters`. With the
  daylight saving time of a model, EnergyPlus changes the schedule one hour before the EMS programs change the season
  (at 0:00 of the local time instead of the standard time), on the same day; documented in
  [[../CAMBIOS_CODIGO_v1.2.0.md]] §4. The clothing insulation as a function of the outdoor temperature (which needs E1)
  and `set_clothing_method` of the proposal are pending in [[../TODO.md]]. Section 4.8 of
  [[../docs/source/4_detailed use.md]].

## 2026-11-09 — The ePMV applies the expectancy factor in the cooling season to the warm side only, and its metabolic correction uses the PMV of the previous timestep

- **Status**: accepted (the author chose, for A1: "e solo en la estación de refrigeración y en la consigna de
  refrigeración; apply_to_heating=True lo aplica también a la de calefacción, con aviso", with the ePMV of each zone
  coherent with it, and the metabolic correction "opcional (metabolic_correction=False por defecto), documentando la
  aproximación y el efecto en las ganancias internas"; the How-to notebook written but not run, "déjalo como tarea
  pendiente")
- **Context**: Fanger and Toftum (2002) define ePMV = e·PMV for buildings without air-conditioning in warm climates,
  and only the upper limit of the comfort zone depends on e (their Table 3). They also reduce the metabolic rate by
  6.7 % for each unit of PMV, calculated with the uncorrected rate, and calculate the PMV again. EnergyPlus calculates
  the PMV once per timestep, at its end, with the activity level of the People objects, which also gives their heat
  gains; an activity level schedule may be shared by several People objects, and a People object may apply to several
  zones (OpenStudio models: one People object for a SpaceList).
- **Decision**: the index `'epmv'` of [[decisions.md#2026-11-08 — The setpoints based on indices derived from the PMV share one engine, with the Erl of each index in a registry|the engine]]:
  e (0.5 to 1, `ValueError` otherwise) in the cooling season and 1 in the heating season; the PMV setpoint of the
  cooling thermostat is the setpoint divided by e, the heating setpoint is a PMV setpoint unless `apply_to_heating`
  (warning); the ePMV of each zone is e·PMV for positive PMV and the PMV otherwise (always e·PMV with
  `apply_to_heating`), so that the hours within the setpoints are counted with the index that the thermostat keeps. The
  metabolic correction (EMS programs run after those of the zones, at `BeginTimestepBeforePredictor`) multiplies the
  activity level of each People object by 1 - 0.067·PMV, with the PMV of the previous timestep, between 0 and 3, in the
  cooling season; each People object gets its own activity level schedule, a copy of its own that the EMS sets, and an
  EMS sensor reads the original one; a People object of several zones is corrected with the mean PMV of its occupants
  in them (warning). `set_pmv_input_parameters` refuses to set the activity level of a corrected People object. The
  engine gets `PmvIndex.add_objects` for these objects.
- **Consequences**: the correction converges to the activity level whose PMV gives it, slightly less than Fanger and
  Toftum (5.5 to 6.1 % instead of 6.7 % for a PMV of 1 with 1 to 1.2 met; PMV 0.01 to 0.04 higher), and the heat gains
  of the occupants follow it one timestep later (EnergyPlus calculates the internal gains before the calling point),
  both documented in section 4.8.1 of [[../docs/source/4_detailed use.md]]. The ePMV is also a parameters type of the
  parametric module and an index of the tab *2. PMV-based setpoints* of the GUI. Section 3 of
  [[../CAMBIOS_CODIGO_v1.2.0.md]]; the notebook to run is in [[../TODO.md]].

## 2026-11-08 — The setpoints based on indices derived from the PMV share one engine, with the Erl of each index in a registry

- **Status**: accepted (proposal A2 of the author's file of proposals after 1.1.0,
  `notes/PROPUESTAS_MEJORAS_post_1.1.0_v01.md`; the author chose the P1 proposals of its block A for the branch
  `v1.2.0`: A2, A1 and A5)
- **Context**: the aPMV setpoints (`apply_apmv_setpoints`), the ePMV setpoints of A1 and setpoints of the PMV itself
  need the same thermostats (Fanger, dual setpoint), sensors, actuators, averaged PMV of the zones with several
  occupant instances and hour counters; a function per index would copy about 600 lines of `accim/sim/apmv.py` for
  each one.
- **Decision**: `accim/sim/pmv_index.py` has the engine, `apply_pmv_index_setpoints(building, index,
  index_parameters, ...)`, moved from `apmv.py` with the same code, and a registry `PMV_INDICES` of `PmvIndex`
  objects with what depends on the index: its name in the EMS objects (`apply_<name>_<zone>`, `<name>_<zone>`...),
  its parameters by zone (lines of `set_zone_input_data_<zone>`), the coefficient of each season, the inverse (the
  PMV setpoint of the thermostat from the setpoint of the index) and the monitor (the index of the zone; none for the
  PMV, whose index is the sensor `PMV_<zone>`). `apply_apmv_setpoints` and the new `apply_pmv_setpoints` are thin
  wrappers in `accim.sim.apmv`, the module that users import; the output IDFs of the aPMV do not change (golden
  master). A model has the setpoints of one index only (`ValueError`), and the modifiers of the parametric module
  (`param_apmv`) find the lines by the names of their variables, since their positions depend on the index.
- **Consequences**: a new index is an entry of `PMV_INDICES` (a few Erl lines) and a wrapper with its arguments.
  The EMS variables of the aPMV keep the names of accim 0.x (`adap_coeff_cooling_<zone>`...). Section 2 of
  [[../CAMBIOS_CODIGO_v1.2.0.md]], section 4.8 of [[../docs/source/4_detailed use.md]].

## 2026-11-08 — The GUI gives fields for the arguments of each zone and asks for the confirmation of AddAccis after the estimated size

- **Status**: accepted (the author asked to review whether the GUI was up to date with the code, "no he visto ninguna
  opción para especificar la configuración de accis (comfort standard, etc) por zona", and then to work
  autonomously)
- **Context**: the table of `zone_arguments` existed since 2026-11-02, but at the end of the tab *Add the ACCIS*
  (y = 1122 of 1497 px, with 600 px visible), below the existing HVAC systems and the tolerances, and with a single
  free-text field of pairs `name=value`; the author did not find it. The functions of 1.1.0 (the EMS code of the
  setpoints, the size of the results, which `AddAccis` prints before writing the output IDFs so that other outputs can
  be chosen) and some arguments (`vrf_*`, the offsets of the category, `setpoint_accuracy`, `debug_ems`, the
  dictionaries of `apply_apmv_setpoints`, the zones of `filter_by_hours_within_setpoints`) were not in the GUI, which
  asked for the confirmation before running `AddAccis` with `confirm=True`.
- **Decision**: a table of the zones shared by *Add the ACCIS* and *aPMV setpoints* (`_ZoneTable` in
  `accim/gui/app.py`): the zone (from *Find the occupied zones*, or typed), a field for each main argument (comfort
  standard, category, comfort mode, HVAC mode and ventilation control; the adaptive coefficients and aPMV setpoints)
  and the others as pairs `name=value`; the rows keep the text of the arguments, so the session files do not change.
  The table of `zone_arguments` goes right below the comfort models, and the buttons of the two tabs stay at the
  bottom. The forms check each zone with every output IDF (`forms.zone_arguments_problems`, with the functions of
  `accim.sim.generation` that `AddAccis` uses). The window runs `AddAccis` with `confirm=None` and answers its
  question with a dialog that shows what it printed (the number of output IDFs and the estimated size of their
  results): a task can now ask the user through `AccimApp.ask_from_task`, and the answers of `_no_prompts` can be
  functions of the question and of what the task printed. The zones of the aPMV setpoints are given by their names
  and get the keys of their targets in the task (`tasks.apmv_target_keys`); an unknown zone stops it, since
  `apply_apmv_setpoints` only warns.
- **Consequences**: `accim/gui/forms.py`, `tasks.py` and `app.py`; tests in `tests/core/test_gui.py`; section 4.10 of
  [[../docs/source/4_detailed use.md]]. Still in Python only: the `custom` output type, `modify_accis()`, the other
  figures and the reshaping of `Table`, and the aPMV setpoints, outputs, objectives, optimisations and plots of the
  parametric module.

## 2026-11-08 — The size of the results is estimated from the outputs of the models, and AddAccis prints it before writing the output IDFs

- **Status**: proposed (implemented in the branch `v1.1.0` at the request of the author, "añadir función o método
  para estimar el peso de los resultados de simulación, de forma similar al existente en parametric_and_optimisation,
  pero que funcione con el módulo run; me gustaría que se pudiera estimar sin simulación, o de forma más exacta, con
  simulación, y que el usuario lo pueda elegir", and "también estaría bien conocer el peso estimado cuando se genera
  el idf, para poder decidir sobre los outputs"; the details are for his review)
- **Context**: `run_ep` writes about 30 MB in each simulation of a standard hourly output IDF of the sample model, so
  140 output IDFs with 6 EPWs take about 25 GB. The estimate of the parametric module is the memory of the hourly
  tables (`get_hourly_df_parametric`), not the size of the files. Reading an output IDF with eppy takes about 0.7 s.
- **Decision**: the size is the disk space of the files of the simulations (the memory to read the values of the CSV
  files, at 8 bytes each as in the parametric module, is also given). Without simulation
  (`accim.sim.results_size.estimate_simulation_size`), it counts the values that the outputs of the model report and
  the times they are reported, with the bytes of each value measured in the files of EnergyPlus 25.1; with
  simulation (`accim.run.estimate_results_size(simulate=True)`), it runs one simulation of each group of IDFs with the
  same outputs, as `run_ep` runs it, in a temporary folder, and measures its files. The groups are made from the text
  of the IDFs (their output objects and the number of objects of each type), not with eppy, only to compare them
  (an exception to [[#2026-11-06 — `accim.sim` reads, changes and writes the models with eppy, even where code of its own was faster|reading the models with eppy]]:
  eppy would take more than a minute for 140 output IDFs); the representative of each group is read with eppy.
  `AddAccis` prints the estimate of each model before asking whether to write the output IDFs, and keeps it in
  `results_size`; `add_accis_to_idf` does not print it (the parametric module calls it for each sample).
- **Consequences**: the estimate is approximate: within 10 % of the files for results of more than 5 MB in 16
  simulations (9 of calibration, 7 of validation with example files of EnergyPlus), within 45 % for smaller ones,
  and short for the variables whose keys it does not know (counted as one, and named in its notes) or reported at each
  HVAC timestep. The bytes per value were measured with EnergyPlus 25.1 on Windows (line ends of two bytes); other
  versions write the same formats. Sections 4.1, 4.4 and 4.6 of [[../docs/source/4_detailed use.md]], section 9 of
  [[../CAMBIOS_CODIGO_v1.1.0.md]].

## 2026-11-07 — Mixed mode air-conditions the zones on the design days with `vrf_mm` too

- **Status**: accepted (option (a) of the question of [[questions.md]], chosen by the author on 2026-11-07)
- **Context**: since the decision below (of the same day), `ex_mm` air-conditions the zones on the design days with the
  windows closed, occupied or not: its HVAC systems were off on the design days without occupants, and EnergyPlus
  sized them for no load. `vrf_mm` had the same rule (the HVAC systems off without occupants and while the windows are
  open) and autosized VRF systems, but it was left as it was, as an open question, since the request was about `ex_ac`
  and `ex_mm`.
- **Decision**: the same rule for `vrf_mm`: its programs `ApplyAST_<zone>` and `SetWindowOperation_<window>` end with
  the lines of the design days, and the sensor `DesignDay` is added in mixed mode (`ems.objects.add_design_day_sensor`,
  moved from `hvac/existing.py`).
- **Consequences**: the output IDFs of `vrf_mm` change (the 12 configurations of `vrf_mm` of the golden master, only
  with added lines), and so the sizes of its VRF systems: with the sample model, whose winter design day has no
  occupants, the heating design loads of its two zones go from 0 (EnergyPlus warned that they were zero) to 1.9 and
  2.2 kW, and the cooling design loads, and so the VRF systems, are about 6 % lower, since the peak no longer includes
  the pull-down after the hours without occupants. Section 4.1 of [[../docs/source/4_detailed use.md]], section 9.4 of
  [[../docs/source/9_migration_guide.md]] and section 8 of [[../CAMBIOS_CODIGO_v1.1.0.md]].

## 2026-11-07 — In mixed mode accim takes the whole control of the windows it opens, and `ex_mm` air-conditions the zones on the design days

- **Status**: proposed (done in the branch `v1.1.0` while the author asked to work autonomously: "quiero que pruebes
  distintos idfs [...] con distintos HVAC system para comprobar que funciona en cualquiera", "en el ex_mm puede haber
  ventilación scheduled o con airflow network" and "las ventanas se deben poder abrir y cerrar cuando sea necesario
  para trabajar en modo mixto"; he may revise it)
- **Context**: `ex_ac` and `ex_mm` were run with 618 example files of EnergyPlus 25.1 (see [[../DEVLOG.md]],
  2026-11-07). In mixed mode, accim only found the AirflowNetwork windows named as in DesignBuilder; it took the fans of
  the `ZoneVentilation:DesignFlowRate` objects as windows; it kept the limits of the `ZoneVentilation` objects, which
  kept closed the windows that the EMS opened (the first window of the OSM residential model of the golden master never
  ventilated: its maximum indoor temperature was a schedule of 1 °C); and the occupant ventilation controls and hybrid
  ventilation managers of the models overrode the EMS. With `ex_mm`, the HVAC systems were off on the design days
  without occupants, so EnergyPlus sized them for no load (it stopped with the furnaces of `House-2FurnaceAC-*`).
  Thermostats of ZoneLists stopped accim, and thermal comfort (PMV) and staged thermostats kept the zones away from
  the setpoints.
- **Decision**: the windows of mixed mode are found by what EnergyPlus simulates (`accim.sim.windows`): the exterior
  windows, doors and glass doors with AirflowNetwork openings when the AirflowNetwork simulates the multizone
  airflows, otherwise the natural ventilation `ZoneVentilation` objects (also of spaces and lists, split for each
  zone). accim takes their whole control: their own limits are removed, and the occupant ventilation controls of these
  windows (also that of their zones, which is given to the other openings of the zones) and, when accim controls
  windows, the hybrid ventilation managers (which act on all the ventilation objects of the zones of their air loops)
  are removed with a warning, except the hybrid ventilation managers of an AirflowNetwork that simulates the air
  distribution system together with the windows (`MultizoneWithDistribution`), which stay so that the air loops are off
  while the windows are open (EnergyPlus stopped without them). With `ex_mm`,
  the design days (day types `SummerDesignDay` and `WinterDesignDay`, sensor `DesignDay`) are air-conditioned with the
  windows closed, occupied or not. The thermostats of ZoneLists are split per zone; with
  `existing_hvac_operative_temperature_control=True`, the PMV thermostats of the occupied zones are removed and the
  staged thermostats get the setpoint schedules of their zones (with `False`, warnings).
- **Consequences**: the output IDFs of `ex_mm` change (design days), and those of `vrf_mm` and `ex_mm` with
  `ZoneVentilation` objects with limits or fans (golden master `b13` and `b15`). The rule of the design days was not
  applied to `vrf_mm`; the author chose to apply it too (see
  [[#2026-11-07 — Mixed mode air-conditions the zones on the design days with `vrf_mm` too|the decision above]]). The
  sizing periods of the type `SizingPeriod:WeatherFileDays` are not detected as design days. Sections 4.1, 4.1.1 and
  4.1.2 of [[../docs/source/4_detailed use.md]], section 9.4 of [[../docs/source/9_migration_guide.md]], section 8 of
  [[../CAMBIOS_CODIGO_v1.1.0.md]].

## 2026-11-06 — Each output IDF of `AddAccis` only has the EMS code of the comfort standards of its zones, and the EMS programs are indented

- **Status**: accepted (option 1, the recommendation, chosen by the author on 2026-11-07 for the question of
  [[questions.md]]; implemented before in the branch `v1.1.0` for his review: he had asked whether the EMS
  code could be indented, "de forma que se pueda ver claramente dónde empiezan y terminan los bloques
  if-elif-else-endif", and what I thought of "añadir únicamente el EMS program para las consignas especificadas, en
  lugar de añadir todas las líneas de todos los posibles comfort_standard"; he was not available to choose among the
  options below, so the recommended one was implemented)
- **Context**: the models had the code of the 24 comfort standards in `SetComfTemp`, `SetAppLimits`, `ApplyCAT`,
  `CountHours_<zone>`, `SetAST_Master` and the subprograms `SetAST_CS<n>_<chunk>`, so that the comfort standard of a
  zone could be changed in its program `SetInputData_<zone>`: the parametric module does it in each sample, and
  `AddAccis` writes all its output IDFs from one model. An output IDF of the sample model with two zones had 78
  programs with 6851 lines (645 KB), 5166 of them in the subprograms. The lines had no indentation, and eppy removes
  the spaces at the beginning of the fields when it reads an IDF.
- **Decision**: of the options (1) the code of the comfort standards of each output IDF in all the programs that
  depend on the comfort standard, (2) only in the subprograms and `SetAST_Master` (less code, but `SetComfTemp`,
  `SetAppLimits` and `ApplyCAT` would still have every comfort standard) and (3) the code of all of them, as before,
  option 1. `AddAccis` writes in each output IDF the code of the comfort standards of its zones
  (`ems.programs.set_comfort_standard_code`, with the chains cut by `ems.program_lines.for_comfort_standards`);
  `add_accis_to_idf` keeps the code of all of them (the parametric module needs it); `modify_accis`, and
  `modify_ComfStand` of the parametric module, add the code that a model lacks and remove none. A program without code
  for the comfort standards of the model only returns
  (EnergyPlus needs a line). The lines are indented with 4 spaces for each block `IF` or `WHILE`: `add_program` and
  `set_program_lines` indent what they write, and `AddAccis` and `modify_accis` indent all the programs and subroutines
  of the model (`indent_programs`).
- **Consequences**: the comfort standard of an output IDF can only be changed with `modify_accis` (by hand,
  EnergyPlus stops); the category, the comfort mode and the other inputs can still be changed by hand. The output
  IDFs are about half as large (357 KB, 34 programs with 1393 lines) and give the same results (the Erl compiler of
  accim with every comfort standard, category and comfort mode; 19 pairs of output IDFs in EnergyPlus 9.4, 9.6, 25.1
  and 26.2), and `AddAccis` takes about the same time. The golden files of the 22 configurations of `AddAccis` were
  written again. Details in section 7 of [[../CAMBIOS_CODIGO_v1.1.0.md]], in [[../CHANGELOG.md]] and in section 9.4
  of [[../docs/source/9_migration_guide.md]].

## 2026-11-06 — `accim.sim` reads, changes and writes the models with eppy, even where code of its own was faster

- **Status**: accepted (the author asked for another restructuring of accim "using, when possible, eppy", mainly in
  `accim.sim`, in a new branch `v1.1.0`, "as easy and simple to understand as possible"; then, that he prefers it
  "more understandable even if a bit slower", and that eppy is better than besos whenever possible)
- **Context**: the restructuring of 1.0.0 kept code of its own where eppy has methods: helpers
  (`accim.sim.idf_tools`: `try_objects`, `remove_objects`, `copy_idf`, `idf_text`, the lines of the EMS programs
  through `.obj`), lookups by name with lists, raw `.obj` slices, an `IdfWriter` that wrote the output IDFs from text
  rendered once, and a parser of IDF text in the Python API backend; and `load_idf('auto')` read the models with
  besos. eppy is slower where 1.0.0 had optimised: `EpBunch.__repr__` formats the comments of all the fields of the
  IDD of each object, so saving each output IDF with eppy took 126 ms instead of 7 ms with the sample model.
- **Decision**: eppy wherever it has the method, and besos only where its features are needed (the parametric
  module; running EnergyPlus and reading the ESO in `accim.utils.outputs`). `load_idf` reads every model with eppy
  (the version of its `Version` object, the IDD where accim finds it); `AddAccis` reads each file twice
  (`input_idfs`, and the model that gets the ACCIS), keeps the text of each model (`IDF.idfstr`, since an eppy model
  takes about 140 times the memory of its text) and saves each output IDF with `IDF.savecopy`, after
  `generation.set_combination`; existence checks with `IDF.getobject` (case-insensitive, as EnergyPlus);
  `removeallidfobjects`; `fieldvalues`/`key` instead of `.obj`; the API backend reads and changes the model with eppy
  (`read_ems`, `prepare_for_api`) and saves it. Small helpers only where eppy has none: `ems.programs.add_program`
  and `set_program_lines`, `ems.objects.add_sensor`, `hvac.schedules.add_compact_schedule`. `Table`, `chile_funcs`
  and the functions of `accim.utils` that only read an IDF use `load_idf`.
- **Consequences**: `AddAccis` is slower with many output IDFs (`AddAccis` with the 140 of the sample model: 17 s instead of about 6 s).
  One EnergyPlus version per Python session for every reading of accim, also with `'auto'`, in `Table` and in
  `run_simulation` (a clear `ValueError`; before, besos only warned). The output IDFs write some numbers as eppy does
  (same values and results; the golden files of 19 configurations were written again), and `input_idfs` and
  `output_idfs` are eppy objects, without the methods of besos. The internal helpers removed are listed in
  [[../CHANGELOG.md]] and in section 9.4 of [[../docs/source/9_migration_guide.md]]; the guide for the maintainer is
  [[../CAMBIOS_CODIGO_v1.1.0.md]]. Code that reads numeric fields must not use `value or ''`: eppy gives 0 as a
  number (the bug of the outdoor temperature limits of 0 °C, fixed).

## 2026-11-03 — Tables and sessions are saved in a pickle file, to resume them, and a JSON file, to read them

- **Status**: accepted (the author asked to save a pickle file that resumes the session of the classic workflow, as
  in the research paper notebook, "as the parametric module already does", also in the GUI, with a readable JSON
  file; he chose both `Table.save`/`Table.load` and `save_session`/`load_session`, and in the GUI the whole session
  plus opening tables saved in Python)
- **Context**: the results of `run_ep` stay in the CSV files, but the tables of `Table` were lost with the session,
  and making them again reads every CSV file (an hourly table of only 4 sample CSV files takes about 9 s; one of the
  20 of the case study, much longer). The GUI forgot its forms and results when closed.
- **Decision**: two files with the same name: a pickle file (`pd.to_pickle`, as the parametric module), which
  resumes the session, written first, and a JSON file only for reading (metadata first, strict JSON: NaN as `null`,
  infinity as `"Infinity"`, `ensure_ascii=False`), never read back, in which each DataFrame shows its number of rows
  and its first 1000 rows (`json_max_rows`; `None` for all): the whole JSON of the hourly table of the 4 sample CSV
  files took 5.4 s and 70 MB (its pickle, 0.06 s), and the review of the change found 21.5 s, 292 MB and 0.5 GB of
  memory for 24 simulations; with the limit, 0.11 s and 2.3 MB. `Table.save`/`Table.load` pickle the `Table` itself
  (all its attributes, so that its methods work as before), with `Table._JSON_ATTRIBUTES` in the JSON (`df` as
  `format_table` left it, not `df_backup`); `accim.utils.save_session(filename, /, *, json_max_rows=1000, **objects)`
  pickles a dictionary with `accim_session` (format 1), the version, the date, the working folder and the objects,
  and `load_session` returns the objects by name. Each file is written through a temporary one; an object that
  pickle cannot save is named in the error. `Table` keeps `arguments` and the `type_of_table`/`custom_cols` of the
  last successful `format_table` (`'all'` after one that fails), so that the GUI can make a table again from
  `df_backup` before each figure. The GUI session (menu *Session*) is a `save_session` file with `gui_forms` (the
  folder and the `state()` of each tab) and the results of the tabs 5, 6 and 7; opening it replaces the forms and
  the results, and lists the files that are no longer in the folder.
- **Consequences**: pickle files can run code when they are read, and need a pandas that reads those of the version
  that saved them (documented); the pickle files of hourly tables of many simulations are large, as their CSV files.
  A table saved in Python
  opens in the tab *Table and figures*, and a session of the GUI loads in Python with `load_session`. Section 4.7.2
  of [[../docs/source/4_detailed use.md]]; tests in `tests/core/test_session.py` and `tests/core/test_gui.py`.

## 2026-11-03 — The radiant systems, ventilated slabs and cooling panels follow the setpoints with `existing_hvac_radiant_setpoints`

- **Status**: accepted (the author answered the TODO item on 2026-11-03: "yes, but as one or several True/False
  arguments that apply the change or not, in line with the previous decisions", and chose `True` as the default)
- **Context**: with `ex_ac` and `ex_mm`, these objects heat or cool with setpoint schedules of their own, not with
  the thermostats, so their zones kept the setpoints of the model (65 to 82 % of the occupied hours of the example
  file `RadLoHydrHeatCoolAuto` of EnergyPlus within the setpoints, in a year in Seville). Since 2026-11-02 accim only
  warned about them.
- **Decision**: one argument, `existing_hvac_radiant_setpoints` (`True`), in `AddAccis`, `add_accis_to_idf`, the
  classes of the parametric module and the GUI. Those of the occupied zones get the setpoint schedules of their zones
  in the setpoint fields that they have (so they keep heating, cooling or both) and the operative temperature as their
  control temperature; the constant flow systems and ventilated slabs get the same schedule as high and low control
  temperature (on/off at the setpoint, which EnergyPlus accepts: checked in its sources); the `:Design` objects shared
  by several zones are copied per zone; the cooling panels of zones with a thermostat get `ZoneTotalLoad` instead,
  because their operative temperature control gave plant flow errors in `5ZoneCoolingPanelBaseboard`. `False` keeps
  them as in 0.x, with the warning.
- **Consequences**: the output IDFs of the models with these objects change by default (none of the golden master);
  `RadLoHydrHeatCoolAuto` reaches 99.5 to 100 % within the setpoints, and the hours that remain in other example files
  come from the models (radiant systems that only heat, slow slabs, capacity). The zones whose radiant systems follow
  the setpoints are not reported as zones without a thermostat. Section 4.1.1 of [[../docs/source/4_detailed use.md]].

## 2026-11-03 — The GUI shows the `existing_hvac_*` arguments with the existing HVAC systems

- **Status**: accepted (answer of the author to the TODO item on 2026-11-03)
- **Context**: the tab *Add the ACCIS* used the defaults of these arguments without showing them.
- **Decision**: a frame with the four booleans and the availability schedule (empty, `On 24/7` or any schedule
  typed), enabled with `ex_ac` and `ex_mm` (the two options of the setpoints only with temperature setpoints), in
  *Add the ACCIS* and in *Parametric study* (with `ex_ac`, its only existing HVAC script type). The other script types
  do not get these arguments.
- **Consequences**: `accim/gui/forms.py` (`EXISTING_HVAC_*`, `existing_hvac_arguments`), `app.py`, `tasks.py`;
  tests in `tests/core/test_gui.py`.

## 2026-11-03 — ESP CTE and INT ISO7730 keep one row per combination of the other parameters in the full sets

- **Status**: accepted (answer of the author to the TODO item on 2026-11-03)
- **Context**: `drop_invalid_param_combinations` dropped all the rows of ESP CTE (`comfort_standard` 0) when the
  plan had `category` or `comfort_mode`, and kept INT ISO7730 (22) only with `comfort_mode` 0, although their
  setpoints do not depend on these parameters (ESP CTE: neither; ISO7730: not on the comfort mode).
- **Decision**: their rows are kept only with the first value of these columns in the plan (`pd.unique(...)[0]`),
  so each one is simulated once for each combination of the other parameters.
- **Consequences**: plans with these columns can compare ESP CTE with the other standards; the results tables have
  one row of them per combination, with the first category and comfort mode of the plan. Migration guide, 9.3.

## 2026-11-03 — The heating setpoints of CHN Yang with `ComfMod` 2 are those of the source of the standard

- **Status**: accepted (the author checked the formulas of `(6, 2)` and `(6, 3)` against the source and corrected 2
  lines of `(6, 2)` on 2026-11-03); supersedes the decision of 2026-10-31 on comfort standard 6 below
- **Context**: within the applicability limits, the heating setpoint of `(6, 2)` used the formula of the cooling
  setpoint, as in 0.x.
- **Decision**: `PMOT*0.32+14.88` (category 80) and `PMOT*0.31+17.14` (category 90), as in `(6, 3)`.
- **Consequences**: the subprogram `SetAST_CS6_0` changes in every output IDF (every configuration of the golden
  master was written again, and only these 2 lines differ); the results change only with comfort standard 6 and
  comfort mode 2. Test in `tests/core/test_setast_chn_yang.py`.

## 2026-11-02 — The existing HVAC systems keep the operative temperature between the setpoints with arguments `existing_hvac_*`

- **Status**: accepted (asked by the author on 2026-11-02, who chose the default of the operative temperature control,
  the availability as an option with a warning, and the names; the rest was done while he asked to work
  autonomously, "if they are False, it is simulated as it is", so he may revise it)
- **Context**: With `ex_ac` and `ex_mm`, the operative temperature could be out of the adaptive setpoints in many
  hours (the author used the VRF systems of accim instead). The causes (simulations in
  [[../DEVLOG.md]], 2026-11-02): the existing thermostats controlled the air temperature, while the VRF systems of
  accim control the operative temperature; accim only gave the setpoints to the first control of each thermostat
  (the thermostats of the example files of EnergyPlus kept the setpoints of the model, and EnergyPlus stopped); the
  HVAC systems may be unavailable while the zones are occupied, may lock out their compressors or heaters with some
  outdoor temperatures, or may lack capacity, controls or equipment that heats or cools; and the radiant systems,
  ventilated slabs and cooling panels follow setpoint schedules of their own.
- **Decision**: four arguments of `AddAccis`, `add_accis_to_idf` and the classes of the parametric module, in
  `accim/sim/hvac/existing.py`: `existing_hvac_operative_temperature_control` (`True`: the thermostat of each
  occupied zone uses only a dual setpoint object of its own with the schedules of the zone, always, and controls the
  operative temperature as those of the VRF systems; `False`: the thermostats as in accim 0.x);
  `existing_hvac_availability_schedule` (`None`, with a warning; a schedule for the HVAC objects that heat or cool,
  the operation schemes with one scheme and the availability managers of the air and plant loops);
  `existing_hvac_widen_outdoor_temperature_limits` (`False`, with a warning; the limits of the VRF systems, -20 and
  80 °C, within the IDD); and `existing_hvac_ideal_loads_backup` (`False`; an ideal loads air system as the last
  equipment of each occupied zone, for the load that the existing system does not meet, whatever it is). Only
  warnings for the objects with setpoints of their own.
- **Consequences**: the output IDFs of the models without operative temperature thermostats change by default (the
  OSM office of the golden master: `b10`, `b11`, `s04`); those of DesignBuilder and of the VRF systems do not. The
  models with the thermostats of the example files of EnergyPlus simulate. With all the options, the sample models
  have 99.7 to 100 % of the occupied hours between the setpoints in a year in Seville; the energy of a backup is
  reported apart (district heating and cooling), as the loads that the existing system does not meet. Pending
    ([[../TODO.md]]): the radiant systems following the setpoints, and the arguments in the GUI (both done on
    2026-11-03, see the decisions above).

## 2026-11-02 — The arguments and parameters have descriptive names, the same in the whole package

- **Status**: accepted (the author's answer of 2026-11-02 to the open question of the names: option (a), and the
  parametric module too)
- **Context**: The names of 1.0.0 were a mechanical translation of those of 0.x to snake case
  ([[#2026-10-30 — PEP 8 names with deprecated aliases for accim 0.x|decision of 2026-10-30]]), with their
  abbreviations (`comf_mod`, `cat`, `vst_offset`...). The author asked for a review ("`ComfMod` no me gusta"), chose
  the suggested names, and asked that the arguments and parameters of `accim.parametric_and_optimisation` take the
  names of `accim.sim` ("el módulo debe ser consistente con el resto"), although the decision of 2026-10-30 had kept
  them.
- **Decision**: The arguments of `AddAccis`, `add_accis_to_idf`, `modify_accis` and `zone_arguments`, of
  `apply_apmv_setpoints` and the other functions of `accim.sim.apmv`, of `run_ep`, and the arguments, attributes and
  parameters of the parametric module have descriptive names, the same everywhere: `comfort_standard`, `category`,
  `comfort_mode`, `setpoint_type`, `output_frequencies`, `ventilation_control`, `min_opening_factor`,
  `setpoint_tolerance`, `custom_slope`..., `adaptive_coefficient_cooling`, `pmv_cooling_setpoint`,
  `only_accim_idfs`, `processes`, `use_default_values`... (the full list is in §9.2 of
  [[../docs/source/9_migration_guide.md]]). The names of 0.x stay as deprecated aliases with `DeprecationWarning`:
  arguments (`accepts_legacy_kwargs`), attributes of the parametric classes, names of parameters (`'ComfStand'`,
  `'CustAST_m'`... in `set_parameters`, `accis_parameter`, the samples and the plans) and columns of the results
  saved with 0.x, renamed when they are loaded. The snake-case names of the earlier commits of `v1.0.0` were never
  released, so they get no alias. The EMS variables (`ComfStand`, `CAT`...), the tags of the names of the output
  IDFs (`[CS_`, `[CA_`, `[CM_`...), the columns of `Table`, the texts of the prompts, the `modify_*` functions of
  `param_accis` and the class names of the wrappers of `parameters.py` keep their names: they are read by the EMS
  programs, by `Table` or by the results of earlier versions.
- **Consequences**: The output IDFs do not change (golden master). The scripts, notebooks and saved results of 0.x
  keep working with warnings; the documentation and the example notebooks use the new names. The aliases are removed
  with the others in a future major version ([[../ROADMAP.md]], R-03).

## 2026-11-02 — The GUI keeps tkinter and gets tabs for more steps

- **Status**: accepted (the author's answer of 2026-11-02 to the open question of the GUI: the first option)
- **Context**: [[#2026-11-01 — The first GUI uses tkinter and covers AddAccis, run_ep and the hours within the setpoints|The first GUI]]
  had three tabs; the open question offered more tabs with tkinter, a web interface as an optional extra, or leaving
  the rest in Python.
- **Decision**: tkinter, with seven tabs that share the working folder: *Add the ACCIS* (now with a table of the
  arguments of some zones, `zone_arguments`, and the occupied zones of the IDF), *aPMV setpoints*
  (`apply_apmv_setpoints`, the same setpoints in all the zones), *Rename the EPWs* (`rename_epw_files`), *Run the
  simulations*, *Hours within the setpoints*, *Table and figures* (`Table`, its scatter and time plots saved as PNG
  files) and *Parametric study* (a basic `ParametricSimulation`: full set or Latin hypercube, sums of meters). The
  forms stay in `forms.py` and the tasks that call accim are in `tasks.py`, both without tkinter, so they are tested
  without a display. A task can get fixed answers for the questions of the prompt that the GUI knows (those of
    `rename_epw_files` about amending or excluding EPWs, and those of the figures of `Table` about renaming the rows and
    columns of the subplots); any other question stops it with an error.
- **Consequences**: No new dependency. Still in Python only: the `custom` output type, different aPMV setpoints for
  each zone (in the GUI since
  [[#2026-11-08 — The GUI gives fields for the arguments of each zone and asks for the confirmation of AddAccis after the estimated size|2026-11-08]]),
  the other figures and the reshaping of `Table`, and the outputs, objectives, optimisations and plots of
  the parametric module. eppy keeps one IDD per process, so IDFs of different EnergyPlus versions need a new session
  of the GUI.

## 2026-11-02 — The check of `claude/admiring-cori-fe6c57` is ported to `v1.0.0`, and the branch is deleted

- **Status**: accepted (the author asked on 2026-11-02 for the recommended option)
- **Context**: The local branch `claude/admiring-cori-fe6c57` (2 commits of 2026-10-19 on the old `master`, with a
  worktree in `.claude/worktrees/`) kept the `tests` package out of the wheel of accim, which `setup.py` of `v1.0.0`
  already does, and added a check to `packaging/release.py check` and the update of [[../packaging/README.md]]
  (its §7 still listed the problem as pending). Merging it conflicts in `CHANGELOG.md`, `notes/work-log.md` and
  `setup.py`.
- **Decision**: port only what `v1.0.0` lacked: the check of `release.py` (no top-level entry in the wheel of accim
  other than `accim` and its `.dist-info`), step 5 of §4.3 of the guide without its §7, and the CHANGELOG entry (the
  0.8.2 wheel installed `tests`). The branch was saved in a git bundle in the git-ignored
  `llm_project_files/branch_review_reports/`, and its worktree and the branch were removed (git refused to remove the
  worktree while its gitdir had an empty `modules` folder, which was deleted first).
- **Consequences**: checked with a wheel of `v1.0.0` built in a temporary folder (only `accim` and its
  `.dist-info`: no problem) and with a copy that adds `tests/__init__.py` (reported). `master` gets the change
  when it is fast-forwarded to `v1.0.0`.

## 2026-11-01 — The first GUI uses tkinter and covers AddAccis, run_ep and the hours within the setpoints

- **Status**: superseded in its scope by [[#2026-11-02 — The GUI keeps tkinter and gets tabs for more steps]]
  (accepted for the first version: priority task asked by the author on 2026-11-01; its item said that he would
  choose the scope and the technology, which he did on 2026-11-02)
- **Context**: A GUI in English, so that users without Python can add the ACCIS, run the simulations and look at the
  results. accim is used on Windows with EnergyPlus; its steps print a lot, ask in the prompt when an argument is
  missing, run long and use processes (`run_ep`).
- **Decision**: tkinter (with Python on Windows and macOS: no new dependency) in a package `accim.gui`, with the
  command `accim-gui` (`console_scripts`, so that EnergyPlus keeps a console) and `python -m accim.gui`. Three tabs
  with a common working folder: `AddAccis` (all the arguments of its prompts, except `custom` outputs and the
  arguments of each zone), `run_ep` (both backends) and the hours within the setpoints
  ([[../DEVLOG.md]], 2026-11-01). The logic of the forms (`forms.py`: choices, defaults, checks, the arguments of
  accim, the preview of the number of output IDFs) does not import tkinter, so it is tested without a display. Each
  task runs in a thread, in the folder, with its output in a log and `input()` raising an error (the GUI gives all
  the arguments, so a prompt is a bug).
- **Consequences**: no `Table`, figures, aPMV setpoints or parametric module in the GUI yet; Linux users may need
  `python3-tk`; the documentation mocks tkinter (`autodoc_mock_imports`). The tests of the window are skipped where
  tkinter cannot open one.

## 2026-11-01 — `ex_mm` reads whether the HVAC system is off from the load that the thermostat asks for

- **Status**: accepted (priority task asked by the author on 2026-11-01; the design was chosen while he could not
  answer, so he may revise it)
- **Context**: In mixed mode, the windows of a zone open only when its HVAC system is off. `ex_mm` found one heating
  and one cooling object of each zone and read their coils, which failed with several kinds of coils, with zones
  without cooling (or heating) equipment and with central systems, and needed `hvac_zone_map` when it could not find
  the zone of an object. The task asked to identify all the equipment of each zone (zone equipment, air loops, plant
  loops, baseboards, radiant systems...). The zone outputs of the air system (`Zone Air System Sensible
  Heating/Cooling Rate`) are not a state: a DOAS keeps them above 0, and they leave out the heat of the
  baseboards.
- **Decision**: read, for each zone (and the zone of each window), the load to the setpoints that its thermostat asks
  the HVAC system for (`Zone Predicted Sensible Load to Setpoint Heat Transfer Rate`, previous timestep): the HVAC
  system is off when it is 0, whatever the equipment. `vrf_mm` keeps its coils (its results do not change). No
  topology: the resolver of the zones of the HVAC objects is removed, and `hvac_zone_map` is deprecated without
  effect.
- **Consequences**: the four sample models simulate, the PTACs give the same results as with their coils, and the
  windows no longer stay open while the beams cool. Each occupied zone needs a thermostat (as with `ex_ac`). A zone
  whose thermostat has a cooling setpoint but no equipment that cools keeps its windows closed while the thermostat
  asks for cooling (HVAC mode 2 opens them only below the cooling setpoint anyway: no such timestep in the sample
  model with radiators). An HVAC system that is not available when the thermostat asks for a load counts as on.

## 2026-11-01 — The hour counters are corrected, and the percentage within the setpoints is computed from them in Python

- **Status**: accepted (priority task asked by the author on 2026-11-01; the design was chosen while he could not
  answer, so he may revise it)
- **Context**: The author asked that the hours within the setpoints (the EMS output of the comfortable hours, or
  similar) be easy to measure, to filter out the simulations below a percentage. The ACCIS had the counters
  (`Occupied Comfortable Hours_No Applicability_<zone>`, `Occupied Hours_<zone>`...), but they were wrong (see
  [[../DEVLOG.md]], 2026-11-01): the occupied comfortable hours kept their value out of the setpoints and could
  exceed the occupied hours, `CountHours_<zone>` set nothing below the heating setpoint and used the setpoints of
  the previous timestep. A percentage is a ratio of two sums, which one EnergyPlus output cannot give at every
  reporting frequency, and a reader of besos reads one output.
- **Decision**: correct the counters (all set in every timestep; `CountHours_<zone>` after `SetASTnoTol`, so
  `ACSTnoTol`/`AHSTnoTol` are results of each zone, not state) and compute the percentages in Python from the
  sums of the two existing counters, in `accim.data.postprocessing.setpoint_hours` (`hours_within_setpoints`,
  `filter_by_hours_within_setpoints`), for the CSV files of `run_ep` and for any table with one row per
  simulation (the results of the parametric module with readers of the counters, named after them). The building
  is the ratio of the sums over its zones. No new EMS output: a per-timestep status (1, 0, -1 as the comfort
  status of EnergyPlus) would work as one reader, but its hourly averages mix the occupied and unoccupied
  timesteps of an hour. For an optimisation, the sum of `Occupied Discomfortable Hours_No Applicability_<zone>`
  is the constraint (the occupied hours of a model and weather file do not change between evaluations).
- **Consequences**: the counters of the output IDFs change (the golden master was written again), not the setpoints
  or the other results; the models of earlier versions keep their counters. `make_averages` no longer stops
  EnergyPlus (`b02`, `b17`). The block and building totals of `Table` only add up the outputs of the zones. The
  aPMV setpoints (`accim.sim.apmv`) have their own counters, without occupied comfortable hours, which the module
  does not read.

## 2026-11-01 — Each zone has its arguments in `SetInputData_<zone>`, run by `RunACCIS_<zone>` with the shared programs

- **Status**: accepted (asked by the author on 2026-11-01, who chose the options of the API, the outputs and the
  models of earlier versions)
- **Context**: The author asked that the user can give the arguments of the ACCIS (comfort standard, category,
  comfort mode, HVAC mode...) for each zone or space, and that all the inputs be in one program (`SetInputData`)
  per zone. The ACCIS had one value of each argument for the whole model, in five programs (`SetInputData`,
  `SetVOFinputData`, `ApplyCAT`, `SetAppLimits`, `SetAST`), and all its programs calculated one set of setpoints
  with global variables; the subprograms of the setpoints have about 3000 lines.
- **Decision**: each occupied zone (each target of `resolve_targets`) has all its inputs in
  `SetInputData_<zone>` (`accim/sim/ems/inputs.py`, `INPUT_VARIABLES`, with the names of 0.x for the EMS
  variables until the review of the names), and a program `RunACCIS_<zone>`, the only one with a calling manager
  besides `SetGeoVar<zone>` and `InitASTvariables`, runs it and then the shared programs, in the order in which
  they ran for all the zones (so the subprograms are not repeated for each zone). The variables that the shared
  programs read before setting them in a timestep (`ACST`, `AHST`, `ACSTnoTol`, `AHSTnoTol`, `ComfTemp`,
  `CoolingSeason`) are restored and stored for each zone, and initialised at each new environment (the setpoints
  as Null, so that a zone without setpoints still stops EnergyPlus). The user gives `zone_arguments={zone:
  {argument: value}}` to `AddAccis` (the same in all the output IDFs, checked before writing them) and to
  `modify_accis` (`None` keeps the values of each zone); the zones by name, key of the aPMV setpoints or EMS name.
  The setpoints of each zone are new outputs, and those of the whole model keep their names (the values of the
  last zone). The models of earlier versions keep their programs, which `modify_accis` and the parametric module
  still set, without arguments per zone.
- **Consequences**: the EMS objects of the output IDFs change (the golden master was written again); with the
  same arguments in all the zones, the results do not change (simulations of up to four output IDFs of each
  configuration of the golden master, compared output by output, and the two backends); with different
  arguments, the setpoints of each zone equal those of a model whose zones all have its arguments. The EMS
  runs the shared programs once per zone. `get_accim_args` returns one dictionary per zone. Not done: per-zone
  parameters in `accim.parametric_and_optimisation` (its parameters set all the zones) and per-zone setpoints in
  `Table`. The program order of 0.x is kept, including its quirks (`CountHours_<zone>` reads the setpoints of the
  previous timestep; see [[../TODO.md]]); later the same day, the decision above moved `CountHours_<zone>` after
  `SetASTnoTol`, so `ACSTnoTol` and `AHSTnoTol` are no longer restored.

## 2026-10-31 — Two parts of the integrity block of `review/refactor-sim-v1-20261024` are adapted, the rest dropped

- **Status**: accepted (the recommendation of [[questions.md]], chosen by the author on 2026-10-31)
- **Context**: That branch holds a block of versioned checkpoints with the identity of each evaluation, owned run
  folders and locks, the cleanup of owned paths only and a Pareto status with constraints, written against 0.8.2
  ([[branch-reviews.md]], section 1.3). Rebuilding it on the `main.py` of `v1.0.0` would rewrite a large part of
  it and reject the existing checkpoints. Two of its problems were real in `v1.0.0`: the Pareto status (and the
  cleanup of `keep_sim_files='non-dominated'`) ignored the constraints, and a resumed parametric run identified
  its simulations by the names of the IDF and the EPW and the parameters only.
- **Decision**: adapt those two parts, without changing how the module is used: a constraint-first dominance, as
  platypus (`accim/parametric_and_optimisation/_pareto.py`), in `_annotate_pareto_status` and in the cleanup of
  the workers; and the content of the IDF (its objects) and of the EPW, and the names of the outputs, in the
  signatures of the parametric tasks (`_content_digest`, `_build_parametric_task_signature`). Drop the rest
  (versioned checkpoint files, owned folders and locks, the patches, the benchmarks, the documentation page):
  `WorkspaceArtifactCleaner` already deletes only what appears after its snapshot.
- **Consequences**: the Pareto front of the optimisations with constraints changes (the evaluations that do not
  meet them no longer dominate those that do), and the evaluations without finite values are not pareto-optimal.
  A resumed run simulates again the tasks whose files or outputs changed, and those of the checkpoints written
  before (0.x included), without any migration. The branch was deleted on 2026-10-31, when the author confirmed.

## 2026-10-31 — The comfort objective independent of the control comes from the adaptive comfort status of EnergyPlus

- **Status**: accepted (the recommendation of [[questions.md]], chosen by the author on 2026-10-31)
- **Context**: The tag `archive/feat-comfort-metrics-experiment-api` computes comfort metrics with EMS programs,
  independent of the control ([[branch-reviews.md]], section 2). The comfort hours of accim follow the comfort
  model that accim controls, so an optimisation that changes it (the custom model of WF4, the aPMV setpoints of
  WF5) measures each evaluation against a different model; WF4 and WF5 minimise the mean operative temperature
  instead. EnergyPlus already computes, for each `People` object of the models of accim (which always get the
  adaptive models of ASHRAE 55 and CEN 15251), whether the zone is within their ranges: 1, 0, or -1 when it is
  empty or the running mean is out of range (`ThermalComfort.cc`).
- **Decision**: no EMS module. Two reducers in `objectives.py`: `hours_outside_comfort` (the occupied hours outside
  the range, from hourly values) and `fraction_outside_comfort` (their fraction of the occupied time, from hourly
  or timestep values), with an example in the overview page of the parametric module. The PMV indicators of
  `compute_hourly_indicators` wait for a study that needs them (they need the Fanger model in the `People`
  objects, which accim only adds with `temp_ctrl='pmv'`).
- **Consequences**: an optimisation can minimise the hours outside CEN 15251 or ASHRAE 55, a fixed reference,
  with no new EMS programs, outputs in the IDFs or work for the Python API backend. The objective is per zone
  (`People` object), and the hours of the design days count when the model simulates its sizing periods, as
  with the other readers. WF4 and WF5 keep their objectives. The tag was deleted on 2026-10-31, when the author
  confirmed (`checked_sum_results` and `openpyxl` are already in `v1.0.0`).

## 2026-10-31 — The fixes and tests of the branch reviews go to `v1.0.0`, before the release

- **Status**: accepted (option (a), chosen by the author on 2026-10-31)
- **Context**: [[branch-reviews.md]] marked as `port` or `adapt` six fixes and five groups of tests of
  `refactor/sim-v1`, and the strict reducer and the `openpyxl` dependency of the tag
  `archive/feat-comfort-metrics-experiment-api`, in four PRs; PR 1 (five small fixes) was already in the working
  tree of `v1.0.0`. The options were: (a) everything on `v1.0.0` before the release; (b) PR 1 on `v1.0.0`, the rest
  on `master` after the merge.
- **Decision**: (a). On 2026-10-31, `v1.0.0` got PR 2 (`objectives.checked_sum_results` and `openpyxl` in
  `install_requires`), PR 3 (the tests of sim-v1 adapted to `tests/core`, with the repair of
  `Table.wrangled_table(reshaping='pivot')`) and PR 4 (the golden master of the output IDFs in
  `tests/core/golden_master`, which also repeats the comparison with 0.8.2, and `tools/compare_backends.py`).
- **Consequences**: `v1.0.0` holds everything that the reviews proposed to keep from `refactor/sim-v1` and the
  comfort-metrics tag. After the decisions on the other two questions (above), the four refs of the reviews were
  deleted on 2026-10-31, when the author confirmed (see [[branch-reviews.md]]).

## 2026-10-31 — accim removes the ideal loads systems of the input model when it adds its VRF systems

- **Status**: accepted (chosen by the author on 2026-10-31)
- **Context**: `hvac/vrf.add_vrf_objects` replaces the zone equipment lists and connections of the model with
  those of the VRF systems, but kept its `ZoneHVAC:IdealLoadsAirSystem` objects (with their availability set to
  'On' by `set_ideal_loads_availability_on`), so they were left unconnected and EnergyPlus reported one severe
  error for each of them in every run ("Orphaned ZoneHVAC object found"), as in 0.x ([[branch-reviews.md]],
  section 3). The options were: remove them; keep the behaviour of 0.x.
- **Decision**: remove them. `add_vrf_objects` removes all the `ZoneHVAC:IdealLoadsAirSystem` objects of the model,
  with `AddAccis`, `add_accis_to_idf` (and so `accim.parametric_and_optimisation`) and
  `accim.sim.apmv.add_vrf_system`; `set_ideal_loads_availability_on` (new in 1.0.0, with no alias) was removed. The
  existing HVAC systems (`ex_ac`, `ex_mm`) keep them.
- **Consequences**: the output IDFs with the VRF systems lose these objects (17 of the 29 configurations of the
  golden master; nothing else changes), and their results do not change: with the sample model, Seville and a whole
  year, the hourly CSV files of `AddAccis` (`vrf_ac`) and of the aPMV setpoints are identical, without the 2 severe
  errors.

## 2026-10-31 — The setpoints of comfort standard 6 with `ComfMod` 2 stay as in 0.x until they are checked

- **Status**: superseded on 2026-11-03 by "The heating setpoints of CHN Yang with `ComfMod` 2 are those of the source
  of the standard" (above): the author checked them and corrected them
- **Context**: In `accim/sim/ems/setpoint_lines.py`, key `(6, 2)` (CHN Yang), the heating setpoint uses, within the
  applicability limits, the formula of the cooling setpoint (`PMOT*0.30+25.9` with `CAT` 80, `+23.6` with 90), as
  in 0.x (question of the review of 2026-10-24, [[branch-reviews.md]], section 1.4). With `ComfMod` 3, the heating
  setpoint is `PMOT*0.32+14.88` (`CAT` 80) or `PMOT*0.31+17.14` (`CAT` 90). The applicability limits of this
  standard are -7 to 30 °C and its category offsets are 0, so both setpoints are almost always equal: for
  instance, 30.4 °C for a PMOT of 15 °C with `CAT` 80, against a heating setpoint of 19.7 °C with `ComfMod` 3.
- **Decision**: keep them as they are for now, and check them later against the source of the standard.
- **Consequences**: the output IDFs and results of this combination do not change. If the check finds an error,
  its fix changes them (in the golden master, the configuration `b01`), with a CHANGELOG entry.

## 2026-10-31 — The air-conditioned parametric notebooks close the windows of the sample model

- **Status**: accepted (option (a), chosen by the author on 2026-10-31)
- **Context**: The sample model of the parametric notebooks (`OSM_TestResidentialUnit_v01_onlygeometry_SchNatVent_v2520*.idf`)
  has two `ZoneVentilation:WindandStackOpenArea` objects (2 m2 per zone) with the schedule `Always On Discrete
  hvac_library`, without temperature limits. accim only controls them with the mixed-mode script types (`vrf_mm`,
  as `AddAccis` since 0.7.8). WF1 and WF4 used `ScriptType="vrf_ac"` with `HVACmode` 0, and 03, WF3 and WF5 apply
  aPMV setpoints, which only control the HVAC system, so these "fully air-conditioned" examples heated and cooled
  with the windows open all year (also with 0.8.2): heating 4-53 kWh/m2 (WF1), 2-51 (WF4), 52-71 (03), against
  0-1 in WF2 in air conditioning, with the windows closed. Found by the review of the texts of the notebooks run
  again with 1.0.0. The options were: (a) WF1 and WF4 with `ScriptType="vrf_mm"` and `HVACmode` 0, so that accim
  closes the windows, and the aPMV notebooks closing the ventilation objects; (b) a variant of the sample model
  without natural ventilation; (c) keep them and explain it in their texts.
- **Decision**: (a). WF1 and WF4 add the VRF system with `ScriptType="vrf_mm"`, and `modify_HVACmode(building, 0)`
  keeps the windows closed (with `HVACmode` 0, `SetWindowOperation_<window>` sets their opening factor to 0). 03,
  WF3 and WF5 set the `Opening_Area_Fraction_Schedule_Name` of the `ZoneVentilation:WindandStackOpenArea` objects to
  the `Always Off Discrete` schedule of the model. accim itself does not change: with `vrf_ac` and `ex_ac` it
  leaves the natural ventilation of the model as it is, as `AddAccis` always has; Detailed use and the overview
  page of the parametric module now say so, with these two ways of closing the windows.
- **Consequences**: The five notebooks describe fully air-conditioned buildings with their windows closed, as their
  texts said. Their results change: for instance, the HVAC electricity of WF3 goes from 171-228 to 67-87 kWh/m2 and
  the heating of 03 from 52-71 to 3-13 kWh/m2, close to WF2 in air conditioning. They were run again and their
  texts checked against the new results (see [[../DEVLOG.md]]).

## 2026-10-31 — The hourly tables of the parametric module follow the calendar of EnergyPlus

- **Status**: accepted (to be confirmed by the author: it changes the daily and monthly tables, and the year of
  the hourly tables without `start_date`)
- **Context**: EnergyPlus labels each hourly or timestep value with the end of its interval (01:00 to 24:00) and
  writes no year. The hourly methods labelled the values from `'2024-01-01 01'` (the default `start_date`, and
  the year of the dates read from the CSV files), a leap year, and grouped them by the day of their label. So the
  value of 24:00 went to the next day and month (a 3-day run gave 4 daily rows), and a standard year of 8760
  hours got a 29 February, with every value from 1 March labelled one day early. Found by the regression tests
  of the post-processing (TODO P1). The options for the year were: keep 2024 and skip 29 February (labels
  that are not evenly spaced), a year chosen from the length of the series, or keep it and document it.
- **Decision**: Without `start_date` (or with the date read from the CSV files), the year is 2024 only for 8784
  hourly values, and 2023 otherwise; an explicit `start_date` keeps its year. The default of the argument is
  still `'2024-01-01 01'` (a `str` subclass, `_AutoYearStartDate`, marks it as automatic), so the signatures do
  not change. The daily and monthly aggregation moves the labels back one second before grouping when the step
  is one hour or less and the first label is not at midnight (labels at the start of each interval, and daily
  or monthly values, are grouped as they are).
- **Consequences**: Each day of the daily tables has its 24 values, and each month its hours. The hourly tables
  without `start_date` are labelled in 2023 for a standard year, so the scripts that select dates of 2024 in them
  must pass `start_date` (the tests and notebooks of the repository already do). Tests:
  `tests/parametric_and_optimisation/test_normalised_units_aggregation.py`.

## 2026-10-31 — `population_size` is the size of every generation, and the settings of the algorithms are checked first

- **Status**: accepted (to be confirmed by the author: it changes the results of 5 algorithms)
- **Context**: `run_optimisation()` documents `population_size` as the number of individuals (EnergyPlus
  simulations) of each generation, but platypus 1.4 takes the size of the generations of some algorithms from
  other options, 100 by default: `swarm_size` (OMOPSO, SMPSO) and `offspring_size` (CMAES, GeneticAlgorithm,
  EvolutionaryStrategy). It ignored `population_size` for the swarms and CMA-ES (its `Algorithm` swallows unknown
  keyword arguments) and took it only as the initial population of the other two, so these optimisations ran 100
  simulations per generation. Also, PAES (one solution, one parent) could not run, `ParticleSwarm` is abstract,
  and several algorithms need options or kinds of parameters that `run_optimisation()` did not check, so they
  failed with the errors of platypus after the first case had started (the 16-algorithm smoke test hid some
  failures: with `evaluations=2` most algorithms stopped after the initial population, so OMOPSO and
    EvolutionaryStrategy never reached their first iteration, which failed).
- **Decision**: `population_size` is also passed as `swarm_size` or `offspring_size` (`algorithm_options` can
  still give them); PAES gets no `population_size`, and PAES and EvolutionaryStrategy (one parent for each
  solution) get a mutation as their variator, instead of the crossover that besos gives every algorithm (with it,
  EvolutionaryStrategy stopped after the initial population); `_check_optimisation_algorithm()`
  raises clear errors before anything is written (`ParticleSwarm`; `epsilons` and `divisions_outer`; SPEA2 with
  fewer than k + 2 solutions; categorical parameters with OMOPSO, SMPSO and CMAES; NSGAIII with maximised
  objectives; single-objective algorithms with several objectives). The list of accepted names keeps all the
  algorithms that can run; `ParticleSwarm` gets its own error instead of disappearing silently.
- **Consequences**: The optimisations with OMOPSO, SMPSO, CMAES, GeneticAlgorithm and EvolutionaryStrategy run the
  planned number of simulations, and their results change (CHANGELOG, migration guide 9.3). The requirements are
  in the docstring of `run_optimisation()`. Tests: `test_optimisation_algorithms.py` (fast) and
  `04_test_optimization.py` (each algorithm iterates at least once with EnergyPlus).

## 2026-10-31 — The subprograms of ESP CTE and INT ISO7730 set their setpoints whatever `ComfMod` is

- **Status**: accepted (to be confirmed by the author, who was given the two options in `TODO.md`)
- **Context**: The setpoints of ESP CTE (`ComfStand` 0) and INT ISO7730 (22) do not depend on the comfort mode,
  but their subprograms (`SetAST_CS0_0`, `SetAST_CS22_0`) only set them in the branch `ComfMod == 0`. The
  output IDFs of `AddAccis` set `ComfMod` 0 for them, but the models of `accim.parametric_and_optimisation`
  keep the `ComfMod` of their baseline (3), so their plans with `ComfStand` 0 or 22 stopped EnergyPlus
  ("Variable = 'ACST' used in expression has not been initialized!" in `SetASTnoTol`), also in 0.8.2. The
  options were: (1) these subprograms set the setpoints whatever `ComfMod` is; (2) the setter of `ComfStand`
  of the parametric module sets `ComfMod` 0 for them.
- **Decision**: (1). `ems/setast.py` writes the lines of the comfort standards whose only key in
  `SETPOINT_LINES` is `(ComfStand, None)` (`depends_on_comfort_mode()`) without the branches of `ComfMod`
  (13 and 14 also have that key, as a fallback, so they keep them). The fix lives in the EMS programs, where the
  bug is: it works with any `ComfMod` of `SetInputData`, with the plans of every sampling method, with
  `modify_accis` and with the edits by hand, while (2) only covered the parametric setter. `modify_accis`
  rewrites these two subprograms in the models of earlier versions (those of `bypass_addAccis=True`), as it
  already adds `SetAST_Master` to the models of accim before 0.8.
- **Consequences**: The text of the two subprograms changes in every output IDF, not the results (golden
  master: the 426 output IDFs with ACCIS differ only in these two programs). The parametric plans with
  `ComfStand` 0 or 22 run. The plan filter of the predefined models still drops `ComfStand` 0 when the plan
  has `CAT` or `ComfMod` (see `TODO.md`). Tests: `tests/core/test_setast_static_standards.py`,
  `tests/core/test_modifyaccis_setast.py`, `08_test_accim_predef_model.py`.

## 2026-10-31 — `add_accis_to_idf` and `add_vrf_system` enable the sizing calculations of the VRF systems

- **Status**: accepted (option (b), chosen by the author)
- **Context**: The VRF systems that accim adds are autosized, and EnergyPlus cannot run them without a zone
  sizing run ("For autosizing of ZoneHVAC:TerminalUnit:VariableRefrigerantFlow ..., a zone sizing run must be
  done"). `AddAccis` (IDF files) enabled the zone, system and plant sizing calculations for every script type
  (since 0.7.8), but `add_accis_to_idf` (IDF objects, used by `accim.parametric_and_optimisation`) and
  `apmv.add_vrf_system` did not, also in 0.8.2, so the parametric module could not run the models whose zone
  sizing was off. Checked with EnergyPlus 9.6 (`SF_Detached_B`, `vrf_mm`): with the zone sizing on and a sizing
  period, the model runs; without sizing periods, EnergyPlus stops ("Sizing for Zones has been requested but
  there are no design environments specified", `CheckEnvironmentSpecifications`, only when the model has
  `Sizing:Zone`, `Sizing:System` or `Sizing:Plant` objects); the system and plant sizing only add a warning when
  there are no plant loops. The options were: (a) keep 0.8.2; (b) enable them in `add_accis_to_idf` only with
  the VRF script types; (c) enable them with every script type, as `AddAccis`.
- **Decision**: (b). `add_accis_to_idf` (with `vrf_ac` and `vrf_mm`) and `apmv.add_vrf_system` call the same
  `enable_sizing_calculations()` as `AddAccis`, so both paths build the same VRF models. With `ex_ac` and
  `ex_mm`, `add_accis_to_idf` keeps the user's sizing settings: accim adds no autosized equipment to them, and
  enabling the sizing of a model with sizing objects but no sizing periods would stop EnergyPlus. Accim does not
  add sizing periods (design conditions are a modelling choice, and weather-file days would size the systems
  differently for each EPW of a study); `enable_sizing_calculations()` warns when a model has sizing objects
  but no sizing periods.
- **Consequences**: The VRF models whose zone sizing was off now run if they have sizing periods; the models
  that already ran keep their results (golden master: only `SimulationControl` changes in the 7 in-memory VRF
  and aPMV configurations; the 20 `AddAccis` configurations and the 2 `ex_*` ones are identical). `AddAccis`
  still enables the sizing of the `ex_*` models, which may stop those without sizing periods (now with the
  warning); revisit if it is reported. Tests: `tests/core/test_sizing.py`.

## 2026-10-30 — `add_accis_to_idf` builds the same model as `AddAccis`, including the scheduled natural ventilation

- **Status**: accepted (to be confirmed by the author, since it changes results of the parametric module)
- **Context**: In accim 0.8.2, `addAccis` (files) and `accis_single_idf_funcs.addAccis` (IDF objects, used by
  `accim.parametric_and_optimisation`) were separate code paths. The scheduled natural ventilation of 0.7.8
  (mixed mode through `ZoneVentilation` objects in models without AirflowNetwork) was only implemented in the
  first one, so in the parametric module the ventilation of these models was not controlled, and its
  ventilation parameters (`VentCtrl`, `MaxTempDiffVOF`, `VSToffset`...) had no effect. accim 1.0.0 builds both
  from the same model and sequence (`AccimModel` in `accim/sim/model.py`, which finds the windows and the
  scheduled ventilation, and `accim/sim/build.py`). A comparison of the parametric classes against 0.8.2
  (session script, model of the parametric notebooks) found the difference: the IDFs of `vrf_ac` and the aPMV
  setpoints are identical, and those of `vrf_mm` differ only in the objects of the scheduled ventilation.
- **Decision**: Keep one sequence: `add_accis_to_idf` applies the scheduled natural ventilation, as `AddAccis`
  does, and the change is documented as a fix (`CHANGELOG.md`, migration guide 9.3). The sizing calculations
  were decided later ([[#2026-10-31 — `add_accis_to_idf` and `add_vrf_system` enable the sizing calculations of the VRF systems|the decision of 2026-10-31]]).
- **Consequences**: The parametric and optimisation studies of mixed-mode models with `ZoneVentilation`
  objects give different results than with 0.8.2, including those of the parametric example notebooks, whose
  published pages were computed with 0.8.2 ([[../TODO.md]]). Reverting would need an option of `AccimModel`
  that skips the scheduled ventilation for IDF objects.

## 2026-10-30 — PEP 8 names with deprecated aliases for accim 0.x

- **Status**: accepted; the mechanical translation of the names and the parametric module keeping its names are
  superseded by [[#2026-11-02 — The arguments and parameters have descriptive names, the same in the whole package]]
- **Context**: The author asked to refactor accim to the conventions of Python, keeping the usage similar, and
  allowed renaming the classes and arguments that break the rules; later, the usage of
  `accim.parametric_and_optimisation` had to stay the same. Many scripts, notebooks and papers use the names
  of 0.x (`addAccis`, `ScriptType`, `ComfStand`, `runEp`...).
- **Decision**: In accim 1.0.0 the public names follow PEP 8 with a mechanical translation (`addAccis` ->
  `AddAccis`, `ScriptType` -> `script_type`, `runEp` -> `run_ep`, `apmv_setpoints` -> `apmv`...), and every
  old name stays as a deprecated alias (`accim/_deprecation.py`, `LEGACY_ARGUMENT_NAMES`) that warns with
  `DeprecationWarning`. The classes used as functions (`rename_epw_files`, `Table`) keep their names, as PEP 8
  allows. The parametric module keeps its API and only changes its internal calls. The prompts keep their
  texts.
- **Consequences**: The scripts of 0.x run unchanged (with warnings); the migration guide
  (`docs/source/9_migration_guide.md`) lists the names; the aliases are removed in a future major version
  ([[../ROADMAP.md]], R-03).

## 2026-10-30 — The Python API backend runs the EMS programs of the IDF in Python

- **Status**: accepted
- **Context**: The author wanted to use accim through the Python API of EnergyPlus in parallel to eppy and the
  EMS. The control logic of accim lives in the EMS programs that it writes in the output IDFs (SetAST,
  ApplyAST, SetWindowOperation...). Writing that logic again in Python would give two implementations to keep
  in sync, with results that could differ.
- **Decision**: The backend reads the EMS objects of the IDF, runs EnergyPlus through `pyenergyplus` without
  the programs, calling managers and actuators, and runs the programs in the callbacks of the API with an Erl
  interpreter (`accim/sim/ems/erl.py`) that follows `RuntimeLanguageProcessor.cc` and `EMSManager.cc`
  (operator grouping, Null and uninitialised values, errors while sizing, resets at each new environment,
  actuators released when Null). Sensors and internal variables are read from the Erl variables of
  EnergyPlus, so it requires EnergyPlus 24.2 or later (`getEMSGlobalVariableHandle`). `run_ep(backend='ems')`
  stays the default.
- **Consequences**: One source of truth (the IDF), identical results (checked against the EMS backend in the
  tests), and Python hooks that can read and change the variables of the programs. The interpreter must follow
  the changes of the EMS in new EnergyPlus versions (the tests compare both backends). Some EMS features are not
  supported and raise an error ([[../ROADMAP.md]], R-05).

## 2026-10-15 — Hourly results of the parametric notebooks only where they are analysed

- **Status**: accepted
- **Context**: The notebooks of `parametric_and_optimisation_examples` are
  run by users on their own computers, and hourly outputs are what makes each
  simulation heavy (about 1 MB of `eplusout.csv` per annual simulation with
  the minimal outputs). The author asked for simulations as light as
  possible, with annual results.
- **Decision**: wf1 is the only workflow that keeps the hourly results of
  every evaluation (the ASHRAE 55 screening needs them). wf2 and wf4 run in
  annual mode, without simulation folders, and then simulate again, with
  hourly outputs, only the configurations or solutions analysed hourly (wf2:
  the 4 EN 16798-1 Cat. III configurations; wf4: the non-dominated
  solutions). All of them use 2 timesteps per hour, the full-year run
  period, no design-day environments and only the outputs they read.
- **Consequences**: The screening of wf4 covers the non-dominated solutions,
  not every evaluation as in the paper. The re-simulations reproduce the
  annual results exactly, and each one is checked in the notebook. Annual
  results differ slightly from runs with the 6 timesteps of the model.


## 2026-10-15 — Ship sample files as the separate distribution `accim-samples`

- **Status**: accepted
- **Context**: `accim/sample_files` (notebooks, IDFs, EPWs, CSVs) made the
  accim wheel about 36 MB and will grow as more notebooks are added. pip
  extras cannot add files to a distribution, only extra dependencies. No
  runtime code of accim reads `sample_files`.
- **Decision**: The core `accim` distribution excludes `accim/sample_files`
  (`setup.py` + `prune` in `MANIFEST.in`). The files are published as
  `accim-samples` (built by `packaging/build_samples_dist.py`), which only
  contains `accim/sample_files/**` and installs into the same folder. The
  extra `accim[samples]` requires `accim-samples==<accim version>`, and
  `accim-samples` requires `accim==<same version>`. Only the wheel is built
  by default to reduce the size uploaded to PyPI.
- **Consequences**: Every accim release must upload both distributions with
  the same version (`dist_build_package.bat` builds both into `dist/`).
  `accim-samples` must never contain `accim/__init__.py`. PyPI's default
  per-file limit is 100 MB (the build script warns); a larger limit must be
  requested if the samples wheel grows beyond it. Installs from git only get
  the library. See [[../README.md]] and
  [[../docs/source/2_installation.md]] for user instructions.


## 2026-09-13 — Treat `AGENTS_v2.md` as the current `AGENTS.md`

- **Status**: accepted
- **Context**: The repository does not have a literal `AGENTS.md` file, but
  has [[../AGENTS_v2.md|AGENTS_v2.md]] ("AGENTS.md (v2)"), which defines
  agent design/operation guidelines for this project.
- **Decision**: [[../.github/copilot-instructions.md|Copilot instructions]]
  point to `AGENTS_v2.md` as the file to consult when instructions say
  "`AGENTS.md`, if it exists".
- **Consequences**: If a literal `AGENTS.md` is added later, update the
  Copilot instructions to prefer it (or merge both) instead of
  `AGENTS_v2.md`.

## 2026-09-13 — `notes/work-log.md` complements, not replaces, existing tracking files

- **Status**: accepted
- **Context**: The repository already separates work tracking across
  `CHANGELOG.md`, `DEVLOG.md`, `TODO.md` and `ROADMAP.md` (see
  [[../DEVLOG.md#Tracking files|Tracking files]]).
- **Decision**: `notes/work-log.md` is a lightweight, session-scoped log for
  fast context recovery (by humans or an AI assistant). It must not duplicate
  or replace the existing four tracking files; durable outcomes are still
  promoted to them as before.
- **Consequences**: Two logs exist with different scopes. Copilot
  instructions clarify which one to read for which purpose.

## 2026-09-13 — No documentation is duplicated or rewritten for the vault

- **Status**: accepted
- **Context**: The repository already has substantial documentation
  (`README.md`, `CHANGELOG.md`, `DEVLOG.md`, `TODO.md`, `ROADMAP.md`,
  `AGENTS_v2.md`, `docs/source/`, root-level reports).
- **Decision**: [[../Home.md|Home.md]] and vault notes only link to existing
  documentation with wiki links; they never copy or restate its content.
- **Consequences**: Home.md must be revisited if canonical files are renamed
  or restructured (see [[obsidian-tutorial.md#4. What NOT to do|What NOT to
  do]]).

## 2026-09-13 — Vault content stays in English, ASCII, kebab-case

- **Status**: accepted
- **Context**: The rest of the repository's process documentation
  (`CHANGELOG.md`, `DEVLOG.md`, `TODO.md`, `ROADMAP.md`) was already
  translated to English (see `DEVLOG.md`, entry *2026-06-11*). No
  multilingual pair of README/TODO exists to mirror.
- **Decision**: All new vault notes are written in English, with ASCII,
  kebab-case file and folder names under `notes/`. `Home.md` is the single
  intentional exception (Obsidian's conventional vault-index filename).
- **Consequences**: Any future vault note should follow the same convention
  for consistency and predictable linking.

## 2026-09-13 — Use the repository root as the Obsidian vault; ignore `.obsidian/` in git

- **Status**: accepted
- **Context**: The goal is persistent documentation and working context for
  this repository, browsable with Obsidian, without introducing a separate
  vault folder that would fragment the existing file layout.
- **Decision**: The repository root is the Obsidian vault. `.obsidian/` is
  added to `.gitignore` (local UI/workspace/preferences); `Home.md` and
  `notes/` are the versionable vault content.
- **Consequences**: `sync_branch.bat`'s `git clean -fd` was updated to
  exclude `Home.md` and `notes/`, since they are not committed by default and
  would otherwise be deleted as untracked files.
