# Development tools

Scripts for the developers of accim; they are not part of the package.

| Script | What it does |
| --- | --- |
| `compare_backends.py` | Simulates a model with the EMS of EnergyPlus and with the Python API backend of accim (`accim.sim.energyplus_api`), and compares their hourly CSV files column by column (exit code 0 when they are the same, or within `--tolerance`). Needs EnergyPlus 24.2 or later. |
| `indoor_adaptation_study.py` | Makes and simulates the cases of the validation study of block F (task F3 of accim 1.2.0, `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §4, with the choices of `notes/decisions.md` of 2026-11-12) from a model with the ACCIS: fixed setpoints of 20 and 26 °C, the adaptive setpoints of EN 16798-1 and ASHRAE 55, the causal SET model (comfort standard 24) with the clothing insulation by season or the dynamic clothing model and elevated air speeds, and the limiter of the drift of the setpoints at three rates (`--list` lists them). It writes `indicators.csv`: the energy, the long-term discomfort with the seasonal range of EN 16798-1, and the hours within the causal band with the reference SET and with the Pierce SET. Needs EnergyPlus 24.2 or later and pythermalcomfort; a year of a case of the causal SET model takes hours, so try a week first. |
| `mixed_mode_rules.py` | Simulates the models of the cases of `indoor_adaptation_study.py` in mixed mode (the VRF systems of accim, HVAC mode 2) with the rule with which the ACCIS switches between the windows and the air conditioning and with candidates to replace it, with the same setpoints, and compares them. The candidates are written in the EMS programs of the models of the script only (`--list` lists them): what the thermostat of a zone does while its windows are open (it keeps its setpoints, as now, takes those of the rule, stops, or stops its cooling only), a changeover from the cooling to the windows when the outdoor air is cooler than the zone by some difference (with a lock after a changeover that fails, and optionally only for the loads that some air changes could take), and a hysteresis below the ventilation setpoint. It writes `indicators.csv`, a row for each case and rule, from the outputs at timestep frequency: the electricity of the HVAC system, the energy of the coils, the hours with the windows open, with cooling and with both, those with cooling while the outdoor air is 2 K cooler or more, the times that the windows open and the coil starts, the longest run of cooling, and the hours above and below the limits of the setpoints. A study for the author to choose a rule from (`TODO.md`): it changes nothing in the package. The rule `present` is the present one as the script writes it again, and must give the results of `stock`, the model as accim writes it (`tests/core/test_mixed_mode_rules_study.py`). The rules `accim_chg2`, `accim_chg2_lock18` and `accim_chg2_ach10` are not of the script: they are the changeover that accim has since 1.2.0 (`changeover_temp_diff` of `modify_accis`, section 4.2.8 of the detailed use), and must give the results of `ncchg2`, `ncchg2_lock18` and `ncchg2_ach10`, which are the same changeover as the script writes it (`tests/core/test_changeover.py`; the models of the script have a minimum opening factor of 0.25, so what accim does besides with the windows that an opening factor of 0 shuts, no changeover to them and the cooling setpoint of their zone kept, does not show in them). The rules `accim_off` and `accim_off_chg2` are the other option of accim, neither heating nor cooling while the windows are open (`hvac_off_with_windows_open`, section 4.2.9), alone and with that changeover, and must give the results of `off` and `chg2`. Needs EnergyPlus 24.2 or later. |

```bash
PYTHONPATH=. python tools/compare_backends.py "MODEL[CS_INT EN16798[...].idf" WEATHER.epw OUT_DIR --days 6 --start 7/1
PYTHONPATH=. python tools/indoor_adaptation_study.py OUT_DIR --epw Seville_Present.epw --begin 7/15 --end 7/21
PYTHONPATH=. python tools/mixed_mode_rules.py OUT_DIR --epw Seville_Present.epw --begin 7/6 --end 7/10 --rules stock,present,off,chg2
```

To check the backends on many models, run it on the output IDFs of the golden master
(`python tests/core/golden_master/runner.py write OUT_DIR` writes their canonical text; the IDFs themselves come
from `AddAccis` or `add_accis_to_idf` on the models of `tests/core/golden_master/inputs`). For accim 1.0.0, the
CSV files of both backends were identical for the 10 model types of accim (EnergyPlus 25.1, 25.2 and 26.2) and for
9 of the 11 EMS examples of EnergyPlus (`DEVLOG.md`, 2026-10-30).

The golden master of the output IDFs, with its own command-line tool to compare two versions of accim, is in
`tests/core/golden_master` (see its `README.md`).
