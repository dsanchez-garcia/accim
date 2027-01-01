# Golden master of the output IDFs

`tests/core/test_golden_master.py` checks that the output IDFs of accim do not change by accident: it runs 41
configurations and compares their outputs, object by object and in their order, with the outputs stored in
`golden/`, those of accim 1.1.0. 29 of them are the configurations with which accim 1.0.0 was checked against accim
0.8.2 (the migration guide, section 9.3, lists the differences); `b21` and `b22` came later, with the arguments of the
existing HVAC systems (`existing_hvac_*`), and `b23` and `b24` on 2026-12-10, when `AddAccis` got comfort standard 24
(INT Sun2026 SET): their golden files are the output IDFs of that day, with the objects of its hook and of the
feedback of the EMS (`tests/core/test_sun2026_add_accis.py` checks such output IDFs against the models of the two
steps, object by object and in EnergyPlus), and the other 31 golden files did not change; `b25` and `b26` came on
2026-12-23 with the changeover from the cooling to the windows of mixed mode, and went with it on 2026-12-28 (it was
never in a published version of accim); and on 2026-12-23 the golden files of the five configurations with the detailed outputs in mixed mode (`b02`,
`b10`, `b13`, `b22` and `s02`) were written again, with what the EMS reads of the HVAC system of each zone
(`accim.sim.outputs.HVAC_READING_OUTPUTS`, for check 2 of the verification: the program `ReadHVACSensors`, its
calling manager, its global variables and their outputs): they differ from those of before in the lines of those
objects only, all of them added; `b27` and `b28` came on 2026-12-24 with the HVAC system off while the windows are open
in mixed mode (`hvac_off_with_windows_open`, `accim.sim.ems.hvac_off`), which the other 35 configurations do not have:
their golden files did not change; and `s10` and `s11` came that day too, with the mixed mode of the setpoints based on
the PMV (`mixed_mode=True`, `accim.sim.pmv_mixed_mode`), an option that the other 37 configurations do not have: their
golden files did not change either (those of the setpoints based on the PMV without it, `b04`, `b05`, `b18`, `s06`,
`s07` and `s08`, among them). On 2026-12-26, the golden files of the four configurations with the setpoints of
`accim.sim.apmv` (`s07`, `s08`, `s10` and `s11`) were written again: one line of the program of each zone, which now
gives it its setpoints on the design days without occupants too; and `s11` lost the program
`CloseWindowsOnDesignDays`, since the mixed mode closes on those days the natural ventilation objects that it opens (the
design loads and two weeks of hourly results are the same with that program and without it). On 2026-12-27, with
`mixed_mode_control` (`accim.sim.ems.mixed_mode_control`), `b27` got its mode `'rule'` in one zone, and `b29` came with
that mode and an existing HVAC system; and the golden files of the other 20 configurations in mixed mode were written again for two fixes, after checking that only their lines
changed: the ventilation setpoint of comfort standards 4, 5 and 6 out of their limits (`SetVST`) and the difference
between the temperatures of the opening factor (`SetMyVOF_<window>`). `b30` and `b31` came on 2026-12-28 with the
automatic opening of the windows (`ventilation_control=4`, `accim.sim.ems.auto_opening`), which the other
configurations do not have: their golden files did not change, but `b27` and `b29`, those of the rule, whose programs got
the lines that start their state in the timesteps before the first environment. That day too, with the decisions of the
author about mixed mode and the static setpoints (`notes/decisions.md`), the golden files of 29 configurations were
written again, after checking, line by line, that only this changed: two lines more in the program `SetVST` of the 24
with mixed mode or natural ventilation (the ventilation setpoint of the static setpoints); the static setpoints of BRA
Rupp NV and AC (`SetAST_CS15_0` and `SetAST_CS16_0`) in the nine that have their code (`b01`, `b03`, `s01` to `s06` and
`s09`); what the rule compares while the windows are open (`ApplyWindowRule_<zone>` in `b27`, `b29` and `b31`); and the
programs of the mixed mode of the setpoints based on the PMV in `s10`, one of whose zones has the rule instead of a
changeover from the cooling to the windows, and in `s11`. `s12` came on 2026-12-29 with the automatic opening of the
windows in that mixed mode (`ventilation_control=4`), which `s10` and `s11` do not have: their golden files did not
change. They did when that opening became the default of that mixed mode, also that day: `s10` and `s11` give
`ventilation_control=2`, which they had by default, and the models say the one of each zone since then, so these files
got a line in the inputs of each zone (`set ventilation_control_<zone> = 2`) and its EMS global variable, and nothing
else. That day, some comfort standards got the outdoor mean, the limits and the hours of their papers
(`notes/comfort-standards-check-2026-12-22.md`), and IND Dhaka its comfort mode 0: the golden files of 27
configurations were written again, after checking, program by program, that only this changed. The output IDFs of comfort
standards 4, 5, 6, 13, 14, 15, 16 and 21 (in `b01`, `b02`, `b03` and `b09`) have the EMS code of their outdoor metric
(`SetOutdoorMetric`, `InitOutdoorMetric` and `SetOutdoorMetric_<zone>`, their calling managers, variables and outputs,
and the inputs `CustAST_metric`, `CustAST_alpha` and `CustAST_days`), which `SetComfTemp`, `CountHours_<zone>`, `SetVST`
and their subprograms `SetAST_CS<n>_<chunk>` read, and those of 3 (also in `b15`) read RMOT; their limits, the hours of
the static heating setpoint of 13 and 14, and the setpoints of category 85 of 7 and 8 (also in `b12`) changed; the models
with the code of all the comfort standards (`s01` to `s06` and `s09`) have all of it but the objects of the metric; the
program `SetVST` of every model in mixed mode loses the condition of comfort standards 4 to 6, whose two branches were
the same (four lines, and the only ones that change in 13 of the 27); and `b01` and `b03` have three output IDFs
more, those of that comfort mode. `SetOutdoorMetric` also calculates the mean of the design day for the zone sizing
calculations, in every model that has it. In `b08`, whose electric radiators cannot cool its zones, `ApplyAST_<zone>` and
`SetWindowOperation_<window>` are those of such zones (`accim.sim.hvac.existing.zones_without_cooling`). On 2026-12-31,
the golden files of the 24 configurations that have the program `SetVST` were written again, after checking that only
one line changed in each of the 222 output IDFs with it: the last branch of the hours of comfort standard 0 is `else` (it
was `elseif (CurrentTime < 24)`, without a value for the last timestep of the day). The comments that the programs lost
that day do not show here, since the canonical text has none. On the same day, the rule of the windows with ventilation controls 0 to 3 got what it forgets after 24 hours with
occupants and with them closed, and the least difference of temperatures with which it measures their effect
(`FORGETS_AFTER` and `LEAST_DIFFERENCE` of `accim.sim.ems.window_rule`): the golden files of the four configurations
with it (`b27`, `b29`, `b31` and `s10`) were written again, after checking that only this changed: in each zone with
it, one line of its program, twelve lines more, one more in `InitWindowRule` (or `init_mixed_mode`) and the EMS global
variable `WinShut_<zone>`. On 2027-01-01, the zones with a minimum or a maximum of their setpoints got in mixed mode the
program `ApplyLimitsVST_<zone>`, which keeps their ventilation setpoint between both setpoints
(`accim.sim.ems.setpoint_limits`): the golden file of `b24`, the only configuration with one, was written again, after
checking that its six output IDFs only got that program and the line that runs it, in each zone. Since accim 1.1.0,
`AddAccis` reads the models with eppy instead of besos, and eppy writes
some numbers of the input models in another way (`2.0` as `2`, `0.00000001` as `1e-08`), with the same values: the
golden files of the 19 `AddAccis` configurations whose numbers changed were written again then, after checking that
only these numbers changed and that EnergyPlus gives the same results (`b02`, `b11` and `b17`).
In accim 1.2.0, the models of the in-memory functions with the EMS code of all the comfort standards (`s01` to `s06`
and `s09`) got that of the new comfort standard JPN Aqilah 2025 (23, at the end of the chains): their golden files
were written again after checking that only its code was added (the output IDFs of `AddAccis`, which only have the
code of the comfort standards of their zones, did not change). Also in accim 1.2.0 (the decisions of 2026-11-12),
comfort standards 9 and 10, IND IMAC R 7DRM and 30DRM, read the running means of their comfort models: the golden files
of 21 configurations were written again after checking, line by line, that only this changed: the output IDFs of 9
(with the EMS code of its outdoor metric, the mean of the 7 previous days) and of 10 (PMOT instead of RMOT) in `b01`
(16 of 200 files) and `b03`, one line of the program `SetVST` of every model in mixed mode (its branch of INT EN16798
no longer names comfort standard 10: `b02`, `b03`, `b05`, `b07` to `b10`, `b12`, `b13`, `b15` to `b17` and `b22`), and
the models with the code of all the comfort standards (`s01` to `s06` and `s09`). And these seven were written again
once more when every zone of a model with the code of JPN Aqilah 2025 got the inputs of its static setpoints (finding
A24 of the self-audit of 2026-11-11): two lines more in each program `SetInputData_<zone>`, and nothing else. Since
2026-11-17, `runner.py` reads the models of the in-memory functions with `accim.sim.accis.load_idf` (eppy) instead of
`besos.eppy_funcs.get_building`, so that the golden master runs without besos: as with `AddAccis` in 1.1.0, eppy writes
some numbers of the input models in another way, and the golden files of `s01` to `s09` were written again after
checking, line by line, that only these numbers changed (7 to 18 lines in each file, the same values). Since 2026-11-19
(the decision of that day in `notes/decisions.md`), full air-conditioning closes the windows of the model on the design
days (`accim.sim.ems.design_days`): the golden files of the 10 configurations of `vrf_ac`, `ex_ac` and `add_vrf_system`
whose models have windows that open (`b01`, `b04`, `b06`, `b18` to `b20`, `s03`, `s05`, `s07` and `s08`) were written
again after checking that no line of them changed and that each output IDF only got the schedule `ACCIS Design Days`,
the sensor `DesignDay`, the actuators of its windows (6 of the AirflowNetwork, or 2 of the `ZoneVentilation` objects in
`s08`), and the program `CloseWindowsOnDesignDays` and its calling manager (75 or 43 lines; the CSV file of `s05` did
not change); the other 21 did not change (mixed mode, and the models without windows that open).

| File | What it holds |
| --- | --- |
| `configs.py` | The configurations: 29 of `AddAccis` (`b01` to `b31`, without `b25` and `b26`: all the script types, every comfort standard, category and comfort mode, PMV control, the existing HVAC systems (with the thermostats of the model in `b21`, and always available, with wider outdoor temperature limits and with backup ideal loads air systems in `b22`), comfort standard 24 (INT Sun2026 SET: next to INT EN16798 with its defaults in `b23`, and with its arguments in mixed mode in `b24`), the HVAC system off while the windows are open (with the VRF systems of accim in `b27`, in one of its two zones, with the rule of mixed mode in the other, and with an existing HVAC system in `b28`), that rule with an existing HVAC system (`b29`), the automatic opening of the windows (with the VRF systems of accim in `b30`, in one of its two zones with the rule, and with the rule and an existing HVAC system in `b31`), OpenStudio models, EnergyPlus 25.1 and 26.2, `People:Instance`, `output_take_dataframe`, tolerance ranges...) and 12 of the in-memory functions (`s01` to `s12`: `add_accis_to_idf`, `modify_accis`, `gen_outputs_df` and the aPMV setpoints, in mixed mode in `s10`, with the windows of an AirflowNetwork and `mixed_mode_control='rule'` in one of its zones, in `s11`, with the natural ventilation objects of a model without one, and in `s12`, with the automatic opening of the windows). With accim 0.8.2, `b10` gives no output IDF (its HVAC system has two kinds of heating coils). |
| `runner.py` | Runs a configuration and writes the canonical text of its outputs; also a command-line tool (below). |
| `inputs/` | The input models, compressed (`.idf.xz`): sample IDFs of `accim/sample_files/sample IDFs/input_IDFs`, updated to EnergyPlus 25.1 or 26.2 with `accim.utils.update_idf_version` (see `configs.INPUT_MODELS`); `vrf2zones262inst` has a `People:Definition` and a `People:Instance` object instead of each `People` object. |
| `golden/` | The canonical outputs of accim 1.1.0, one `.txt.xz` file for each configuration (about 0.4 MB in all). |

The canonical text of a configuration has each output file under a line `### <file name>`; the objects of an IDF
keep their order, with one field per line, without the comments and the spaces of the file.

## Running the test

```bash
python -m pytest tests/core/test_golden_master.py -q -p no:cacheprovider
```

It is part of `tests/core` and takes about a minute and a half. It needs EnergyPlus 25.1 and 26.2 (their IDD
files), and not besos: the configurations whose version is not installed are skipped. Each configuration runs in its own Python
process (`runner.py write`, four at a time), because eppy reads all the models of a process with the IDD of the
first one. A failing configuration shows the difference from its first different line (4000 lines at most, so that
the diff of the biggest outputs takes seconds) and the path of its whole output.

## After an intended change of the output IDFs

1. See what changed: write the outputs of the working tree and compare them with the golden files.

   ```bash
   python tests/core/golden_master/runner.py write OUT_DIR
   python tests/core/golden_master/runner.py compare OUT_DIR
   ```

   (Run it from the root of the repository with `PYTHONPATH` set to it, if another accim is installed.)
2. Write the golden files again, and commit them with the change:

   ```bash
   python -m pytest tests/core/test_golden_master.py -q -p no:cacheprovider --update-golden
   ```

## Comparing with another version of accim

`runner.py write` uses the accim that Python imports first, so `PYTHONPATH` chooses the version, for instance a
git worktree of another commit. With `--legacy`, it calls the functions of accim 0.x (`addAccis`,
`accis_single_idf_funcs`, `apmv_setpoints`) with the names of their arguments, and skips `b23` and `b24`, whose comfort
standard 24 accim 0.x does not have, and `b30`, `b31` and `s12`, whose ventilation control 4 it does not have either
(`compare` then gives them as missing); `compare --ignore-order` compares
the objects of each IDF in any order, as accim 0.x did not always write them in the same order. With accim 0.8.2
(the last commit of `master` before 1.0.0):

```bash
git worktree add --detach ../accim_0.8.2 master
PYTHONPATH=../accim_0.8.2 python tests/core/golden_master/runner.py write OUT_082 --legacy
python tests/core/golden_master/runner.py compare OUT_082 --ignore-order
git worktree remove ../accim_0.8.2
```

(In PowerShell, set `$env:PYTHONPATH = '..\accim_0.8.2'` first.) With accim 0.8.2, `s04` stops with a `NameError`
of accim 0.8.2, and the other configurations differ only in the corrections of the migration guide (section 9.3):
the output IDFs that accim 1.0.0 no longer writes (combinations without setpoints, natural ventilation with the
ventilation controls 2 and 3), the subprograms of ESP CTE and INT ISO7730, the unused coefficients of ESP CTE, the
averages of the occupied zones only, the calling managers of the programs of the input model, the sizing
calculations of the in-memory functions and the removed ideal loads systems. Since the operative temperature
control of the existing HVAC systems, the configurations with the OSM office and `ex_ac` or `ex_mm` (`b10`, `b11`,
`s04` and `b22`) also differ in its thermostats, which accim 0.x left controlling the air temperature. With
`--legacy`, the arguments of the existing HVAC systems (`existing_hvac_*`), which accim 0.x does not have, are left
out: `b21` is then the same configuration as `b11`, and its output with accim 0.x differs from its golden file only as
that of `b11` did before the operative temperature control. Since accim 1.1.0, the outputs of `AddAccis` of
accim 0.8.2 and 1.0.0 also differ in the numbers that eppy writes in another way (see above), and so do those of the
in-memory functions since 2026-11-17: with `--legacy`, `runner.py` reads their models with besos, as accim 0.x needs.
