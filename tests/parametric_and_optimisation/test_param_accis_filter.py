"""Tests for drop_invalid_param_combinations, which removes the rows of a full-set plan of the predefined models
that the ACCIS cannot simulate, or that would repeat a simulation.

Each rule is checked when the plan has its columns. Before, a missing column (or a comfort_standard without valid
categories and comfort modes in the table, such as 24) skipped all the remaining rules of the row, so a plan
without category kept every row, including invalid comfort modes.
"""
import copy
import itertools
import subprocess
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from accim.energyplus import find_energyplus
from accim.parametric_and_optimisation import params_dicts
from accim.parametric_and_optimisation.funcs_for_besos import param_accis
from accim.parametric_and_optimisation.funcs_for_besos.param_accis import drop_invalid_param_combinations
from accim.parametric_and_optimisation.utils import make_all_combinations
from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
from accim.sim.ems.setast import has_setpoints


def test_each_rule_is_checked_when_the_plan_has_its_columns():
    plan = pd.DataFrame({
        'comfort_standard': [1, 1, 1, 24, 24],
        'comfort_mode': [3, 3, 7, 1, 1],
        'hvac_mode': [2, 1, 2, 2, 1],
        'ventilation_control': [0, 2, 0, 0, 2],
    })

    cleaned = drop_invalid_param_combinations(plan)

    # Without category: row 1 has ventilation_control 2 with hvac_mode 1, row 2 a comfort mode that comfort_standard 1
    # does not have, and row 4 (comfort_standard 24, not in the table) ventilation_control 2 with hvac_mode 1
    assert list(cleaned.index) == [0, 3]
    assert list(cleaned.columns) == list(plan.columns)


def test_the_ventilation_controls_of_each_hvac_mode(capsys):
    # Natural ventilation (hvac_mode 1) has the ventilation controls 0 and 1 only: EnergyPlus stops with the others.
    # Until 2026-12-28 their rows stayed, and their simulations failed. The automatic opening (4) is not used in full
    # air-conditioning (0), as the others
    plan = make_all_combinations({'hvac_mode': [0, 1, 2], 'ventilation_control': [0, 1, 2, 3, 4]})
    cleaned = drop_invalid_param_combinations(plan)
    assert cleaned.values.tolist() == [[0, 0], [1, 0], [1, 1], [2, 0], [2, 1], [2, 2], [2, 3], [2, 4]]
    assert 'ventilation_control other than 0 and 1 with hvac_mode 1 (3)' in capsys.readouterr().out

    # The two modes of mixed mode have all of them
    plan = make_all_combinations({'mixed_mode_control': [0, 1], 'ventilation_control': [0, 2, 4]})
    assert drop_invalid_param_combinations(plan).values.tolist() == plan.values.tolist()
    # Without one of the two parameters there is nothing to look at
    assert len(drop_invalid_param_combinations(pd.DataFrame({'ventilation_control': [0, 2, 4]}))) == 3


def test_rules_of_the_categories_and_the_offsets():
    plan = pd.DataFrame({
        'comfort_standard': [1, 1, 2, 22, 22, 22],
        'category': [3, 80, 80, 2, 2, 2],
        'comfort_mode': [3, 3, 3, 0, 3, 0],
        'hvac_mode': [2, 2, 2, 2, 2, 0],
        'ventilation_setpoint_offset': [0, 0, 0, 0, 0, 1],
    })

    cleaned = drop_invalid_param_combinations(plan)

    # Row 1: category 80 is not a category of comfort_standard 1; row 3: INT ISO7730 keeps only the first comfort mode
    # of the plan (3), since its setpoints do not depend on it. Row 5 is the only one of hvac_mode 0, which does not use
    # its ventilation_setpoint_offset: it was dropped until 2026-12-29
    assert list(cleaned.index) == [0, 2, 4, 5]


def test_esp_cte_and_int_iso7730_keep_one_row_for_each_combination_of_the_other_parameters():
    # The setpoints of ESP CTE depend neither on the category nor on the comfort mode, and those of INT ISO7730 not on
    # the comfort mode: their rows keep the first value of these parameters in the plan. Before, the rows of ESP CTE
    # were dropped when the plan had category or comfort_mode, and those of INT ISO7730 kept only comfort_mode 0
    plan = make_all_combinations({'comfort_standard': [1, 0, 22], 'category': [2, 1, 3], 'comfort_mode': [3, 0],
                                  'hvac_mode': [0, 2]})

    cleaned = drop_invalid_param_combinations(plan)

    by_standard = {standard: rows for standard, rows in cleaned.groupby('comfort_standard')}
    assert len(by_standard[1]) == 3 * 2 * 2
    assert by_standard[0][['category', 'comfort_mode', 'hvac_mode']].values.tolist() == [[2, 3, 0], [2, 3, 2]]
    assert sorted(by_standard[22][['category', 'hvac_mode']].values.tolist()) == [[1, 0], [1, 2], [2, 0], [2, 2],
                                                                                  [3, 0], [3, 2]]
    assert set(by_standard[22]['comfort_mode']) == {3}


def test_esp_cte_without_category_or_comfort_mode_in_the_plan():
    with_cat = pd.DataFrame({'comfort_standard': [0, 0, 1], 'category': [1, 2, 1]})
    without_cat = pd.DataFrame({'comfort_standard': [0, 1], 'hvac_mode': [2, 2]})

    assert list(drop_invalid_param_combinations(with_cat).index) == [0, 2]
    assert list(drop_invalid_param_combinations(without_cat).index) == [0, 1]


def test_the_filter_drops_the_comfort_modes_without_setpoints(capsys):
    # EnergyPlus stops in the first timestep of the models of CHN Yang (6) with the comfort modes 0 and 1. The filter
    # had a table of its own, which still had them. (IND Dhaka, 11, had no setpoints with 0 until 2026-12-29)
    plan = pd.DataFrame([(standard, 80, mode) for standard in (1, 6, 11) for mode in (0, 1, 2, 3)],
                        columns=['comfort_standard', 'category', 'comfort_mode'])
    plan.loc[plan['comfort_standard'] == 1, 'category'] = 1

    cleaned = drop_invalid_param_combinations(plan)

    kept = {standard: rows['comfort_mode'].tolist() for standard, rows in cleaned.groupby('comfort_standard')}
    assert kept == {1: [0, 1, 2, 3], 6: [2, 3], 11: [0, 1, 2, 3]}
    said = capsys.readouterr().out
    assert '2 of the 12 rows of the plan are not valid' in said
    assert 'has no setpoints for the comfort mode (2)' in said


def test_the_filter_takes_the_options_with_the_noise_of_the_floats(capsys):
    modes = [float(mode) for mode in np.arange(1.1, 1.6, 0.1)]
    assert 1.2 not in modes and len(modes) == 5
    plan = pd.DataFrame({'comfort_standard': 13.0, 'category': 80.0, 'comfort_mode': modes})

    cleaned = drop_invalid_param_combinations(plan)

    # as the EMS of the models has them, which compares them
    assert cleaned['comfort_mode'].tolist() == [1.1, 1.2, 1.3, 1.4, 1.5]
    assert plan['comfort_mode'].tolist() == modes
    assert 'not valid' not in capsys.readouterr().out
    # but not other numbers
    assert drop_invalid_param_combinations(plan.assign(comfort_mode=1.25)).empty


def test_the_filter_drops_the_numbers_that_stop_energyplus(capsys):
    # The EMS divides by the accuracy, and by the difference between the two temperatures of the opening factor. The
    # accuracy of 0 was kept until 2026-12-29
    plan = pd.DataFrame({'setpoint_accuracy': [-1, 0, 0.5, 100, 2e7], 'opening_factor_min_temp_diff': [1, 1, 1, 6, 1],
                         'opening_factor_max_temp_diff': [6, 6, 6, 6, 6]})
    assert drop_invalid_param_combinations(plan).index.tolist() == [2]
    said = capsys.readouterr().out
    assert 'setpoint_accuracy is not greater than 0 (2)' in said
    assert 'setpoint_accuracy is above 10000000 (1)' in said
    assert 'opening_factor_min_temp_diff is not lower than opening_factor_max_temp_diff (1)' in said


def test_the_filter_says_that_it_drops_the_rows_that_repeat_a_model(capsys):
    plan = pd.DataFrame({'comfort_standard': [0, 0], 'category': [1, 2], 'comfort_mode': [3, 3]})
    assert len(drop_invalid_param_combinations(plan)) == 1
    assert 'with comfort_standard 0, category changes nothing, so they repeat a model (1)' in capsys.readouterr().out


def test_a_plan_of_the_user_keeps_the_rows_that_repeat_no_model(capsys):
    # The rows of ESP CTE (0) and of INT ISO7730 (22) were dropped as those that repeat a model if they had not the
    # category and the comfort mode of the first row of the plan, although no other row had their model
    plan = pd.DataFrame([(1, 1, 0, 2), (0, 2, 3, 0), (22, 2, 3, 0), (22, 3, 3, 0), (0, 1, 1, 2), (0, 2, 0, 2)],
                        columns=['comfort_standard', 'category', 'comfort_mode', 'hvac_mode'])
    cleaned = drop_invalid_param_combinations(plan)
    # Row 5 is the model of row 4, which has the category of the first row
    assert cleaned.index.tolist() == [0, 1, 2, 3, 4]
    assert '1 of the 6 rows of the plan are not valid' in capsys.readouterr().out


def test_the_row_kept_of_those_that_repeat_a_model_is_valid():
    # The first one cannot be simulated for another reason
    plan = pd.DataFrame({'comfort_standard': [0, 0], 'category': [1, 2], 'ventilation_control': [2, 0],
                         'hvac_mode': [1, 1]})
    assert drop_invalid_param_combinations(plan).index.tolist() == [1]


# -------------------------------------------------------- the parameters that change nothing with some values of others

@pytest.mark.parametrize('options, kept', [
    # Full air-conditioning (0) uses none of the arguments of the windows. The mixed mode of the study of hvac_mode 0
    # and 2 simulated the same model of 0 twice until 2026-12-29
    ({'hvac_mode': [0, 2], 'mixed_mode_control': [0, 1]}, [[0, 0], [2, 0], [2, 1]]),
    ({'hvac_mode': [0, 2], 'hvac_off_with_windows_open': [1, 0]}, [[0, 1], [2, 1], [2, 0]]),
    ({'hvac_mode': [0, 2], 'ventilation_control': [0, 2], 'min_opening_factor': [0.25, 0.5]},
     [[0, 0, 0.25], [2, 0, 0.25], [2, 2, 0.25], [2, 2, 0.5]]),
    # Without a 0 among the options of the ventilation, the rows of hvac_mode 0 were all lost
    ({'hvac_mode': [0, 2], 'ventilation_control': [2, 3]}, [[0, 2], [2, 2], [2, 3]]),
    ({'hvac_mode': [2, 0], 'min_outdoor_temp_offset': [7, 50], 'max_wind_speed': [6]},
     [[2, 7, 6], [2, 50, 6], [0, 7, 6]]),
    ({'hvac_mode': [0, 2], 'ventilation_setpoint_offset': [-1, 1]}, [[0, -1], [2, -1], [2, 1]]),
    # Natural ventilation (1) has no HVAC system to turn off, and opens the windows above the cooling setpoint with
    # ventilation_control 1
    ({'hvac_mode': [1], 'mixed_mode_control': [0, 1], 'hvac_off_with_windows_open': [0, 1]}, [[1, 0, 0]]),
    ({'hvac_mode': [1], 'ventilation_control': [0, 1], 'ventilation_setpoint_offset': [0, 2]},
     [[1, 0, 0], [1, 0, 2], [1, 1, 0]]),
    ({'hvac_mode': [1], 'ventilation_control': [0], 'min_opening_factor': [0.25, 0.5]}, [[1, 0, 0.25], [1, 0, 0.5]]),
    # Mixed mode: ventilation_control 2 and 3 have an opening factor
    ({'hvac_mode': [2], 'ventilation_control': [4, 3, 1], 'opening_factor_max_temp_diff': [6, 10]},
     [[2, 4, 6], [2, 3, 6], [2, 3, 10], [2, 1, 6]]),
    ({'mixed_mode_control': [0, 1], 'hvac_off_with_windows_open': [0, 1]}, [[0, 0], [0, 1], [1, 0]]),
    # The limiter of the drift
    ({'drift_mode': [0, 1, 2], 'max_drift_rate': [0.5, 1], 'delta_cool': [1, 2]},
     [[0, 0.5, 1], [1, 0.5, 1], [1, 1, 1], [2, 0.5, 1], [2, 0.5, 2]]),
    ({'drift_mode': [0, 1], 'alpha_indoor': [0.8, 0.9]}, [[0, 0.8], [1, 0.8], [1, 0.9]]),
    # The custom model (99) has no categories. Its comfort mode is 3: EnergyPlus stops with the others, and until
    # 2026-12-29 their rows stayed
    ({'comfort_standard': [2, 99], 'category': [80, 90], 'comfort_mode': [2, 3]},
     [[2, 80, 2], [2, 80, 3], [2, 90, 2], [2, 90, 3], [99, 80, 3]]),
    # The static setpoints are those of JPN Aqilah 2025, in comfort modes 0 and 1
    ({'comfort_standard': [2, 23], 'static_heating_setpoint': [18, 20]}, [[2, 18], [23, 18], [23, 20]]),
    ({'comfort_standard': [23], 'comfort_mode': [1, 3], 'static_cooling_setpoint': [26, 28]},
     [[23, 1, 26], [23, 1, 28], [23, 3, 26]]),
    # The offsets of the category are in the adaptive setpoints, and not in those of 0, 4, 5, 6 and 22
    ({'comfort_mode': [0, 3], 'category_cooling_offset': [0, 1]}, [[0, 0], [3, 0], [3, 1]]),
    ({'comfort_standard': [1, 4], 'comfort_mode': [3], 'category_heating_offset': [-1, 0]},
     [[1, 3, -1], [1, 3, 0], [4, 3, -1]]),
    # The static setpoints of 17 to 20 and 23 are those of both categories. The row of the valid one stays
    ({'comfort_standard': [2, 17], 'category': [1, 80, 90], 'comfort_mode': [0]},
     [[2, 80, 0], [2, 90, 0], [17, 80, 0]]),
    # Without the parameter that decides, nothing is known
    ({'mixed_mode_control': [0], 'hvac_off_with_windows_open': [0, 1], 'max_wind_speed': [6, 50]},
     [[0, 0, 6], [0, 0, 50], [0, 1, 6], [0, 1, 50]]),
], ids=str)
def test_a_parameter_that_changes_nothing_does_not_repeat_the_model(options, kept):
    assert drop_invalid_param_combinations(make_all_combinations(options)).values.tolist() == kept


def test_the_rows_that_repeat_a_model_are_told_with_their_parameters(capsys):
    plan = make_all_combinations({'hvac_mode': [0, 2], 'ventilation_control': [0, 4], 'mixed_mode_control': [0, 1],
                                  'max_wind_speed': [6, 50], 'min_opening_factor': [0.25, 0.5], 'idf': ['a', 'b']})
    cleaned = drop_invalid_param_combinations(plan)
    # A row of hvac_mode 0 and 8 of hvac_mode 2 for each model
    assert cleaned.groupby(['idf', 'hvac_mode']).size().tolist() == [1, 8, 1, 8]
    said = capsys.readouterr().out
    assert '46 of the 64 rows of the plan' in said
    assert ('with hvac_mode 0, ventilation_control, max_wind_speed, min_opening_factor and mixed_mode_control change '
            'nothing, so they repeat a model (30)') in said
    assert ('with hvac_mode 2 and ventilation_control 0, 1 or 4, min_opening_factor changes nothing, so they repeat a '
            'model (16)') in said


def test_the_rows_that_repeat_a_model_in_a_plan_of_the_user():
    # With the names of the modes, a name of accim 0.x and options that are lists: row 2 is the model of row 0, and row
    # 4 that of row 3
    plan = pd.DataFrame({'HVACmode': [2, 2, 2, 0, 0],
                         'mixed_mode_control': ['rule', 'default', 'rule', 'rule', 'default'],
                         'hvac_off_with_windows_open': [0, 1, 1, 0, 0], 'other': [[1], [1], [1], [2], [2]]})
    assert drop_invalid_param_combinations(plan).index.tolist() == [0, 1, 3]
    # The same row twice stays, as before: it is what the user wrote
    twice = pd.DataFrame({'hvac_mode': [0, 0, 0], 'ventilation_control': [2, 0, 2]})
    assert drop_invalid_param_combinations(twice).index.tolist() == [0, 2]


REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
needs_energyplus = pytest.mark.skipif(
    find_energyplus('25.1', required=False) is None or not (SAMPLE_IDF.exists() and EPW.exists()),
    reason='needs EnergyPlus 25.1 and the sample files of the repository')

#: Models that have, together, all the conditions of the table of the parameters that change nothing
CONDITIONS = [
    {'comfort_standard': 0, 'hvac_mode': 0, 'drift_mode': 0},
    {'comfort_standard': 22, 'hvac_mode': 1, 'ventilation_control': 1, 'drift_mode': 1},
    {'comfort_standard': 23, 'comfort_mode': 0, 'category': 80, 'static_cooling_setpoint': 25, 'hvac_mode': 2,
     'ventilation_control': 4, 'mixed_mode_control': 1, 'drift_mode': 2},
    {'comfort_standard': 23, 'comfort_mode': 3, 'category': 80, 'hvac_mode': 2, 'ventilation_control': 0,
     'drift_mode': 1},
    {'comfort_standard': 99, 'comfort_mode': 3, 'hvac_mode': 2, 'ventilation_control': 1, 'drift_mode': 0},
]
#: Other values of those parameters than those of the sample model
OTHERS = {'category': 90, 'comfort_mode': 3, 'category_cooling_offset': 1, 'category_heating_offset': -1,
          'static_heating_setpoint': 15, 'static_cooling_setpoint': 35, 'ventilation_control': 4,
          'ventilation_setpoint_offset': 1.5, 'min_outdoor_temp_offset': 3, 'max_wind_speed': 2,
          'opening_factor_max_temp_diff': 10, 'opening_factor_min_temp_diff': 3,
          'min_opening_factor': 0.75, 'mixed_mode_control': 1, 'hvac_off_with_windows_open': 1, 'max_drift_rate': 0.2,
          'alpha_indoor': 0.5, 'delta_cool': 0.4, 'delta_heat': 0.4, 'initial_T_rm_in': 20}


@pytest.fixture(scope='module')
def model():
    from accim.sim.accis import add_accis_to_idf, load_idf

    idf = load_idf(SAMPLE_IDF)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    # Two working days of October in Seville: in mixed mode, the zones are heated, ventilated and cooled in the first
    [run_period] = idf.idfobjects['RunPeriod']
    run_period.Begin_Month = run_period.End_Month = 10
    run_period.Begin_Day_of_Month, run_period.End_Day_of_Month = 5, 6
    run_period.Begin_Year = run_period.End_Year = ''
    run_period.Day_of_Week_for_Start_Day = 'Monday'
    return idf


def _simulated(model, values, folder):
    """The outputs of a model with some parameters, but for those that repeat the arguments of the ventilation, of the
    limiter of the drift and of the comfort model."""
    idf = copy.deepcopy(model)
    for name, value in values.items():
        params_dicts.all_params[name](idf, value)
    folder.mkdir()
    idf.saveas(str(folder / 'in.idf'))
    result = subprocess.run([str(find_energyplus('25.1') / 'energyplus.exe'), '-d', str(folder), '-r', '-w', str(EPW),
                             str(folder / 'in.idf')], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]
    table = pd.read_csv(folder / 'eplusout.csv')
    repeated = ('z_test_', 'Ventilation Setpoint Temperature', 'for ventilation', 'for Ventilation Opening Factor',
                'T_rm_in_')
    return table[[column for column in table.columns if not any(text in column for text in repeated)]]


@needs_energyplus
def test_the_table_is_what_the_setpoints_of_the_ems_code_depend_on(model):
    """The EMS programs of the setpoints of a model, run by the interpreter of accim for all the comfort standards,
    categories and comfort modes of a study: the category, its offsets and the static setpoints change the setpoints
    (also that of the ventilation), or the table says that they do not."""
    programs = {program.Name: [line for line in program.obj[2:] if line != '']
                for kind in ('Program', 'Subroutine')
                for program in model.idfobjects[f'EnergyManagementSystem:{kind}']}
    inputs = next(name for name in programs if name.startswith('SetInputData_'))
    order = ['SetAppLimits', 'ApplyCAT', 'SetComfTemp', 'SetAST', 'SetASTnoTol', 'SetVST']
    programs = {name: lines for name, lines in programs.items() if name in (inputs, *order) or name[:7] == 'SetAST_'}
    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))

    def setpoints(**arguments):
        found = []
        # Outdoor means within the applicability limits of each comfort standard (10 or 20 °C), and out of them
        for mean, hour, day in itertools.product((2, 10, 20, 28, 38), (3.0, 10.0, 18.0, 23.5), (15, 200)):
            for name in ('RMOT', 'PMOT', 'Tout_metric'):
                erl.set(name, float(mean))
            erl.set('CurrentTime', hour)
            erl.set('DayOfYear', float(day))
            erl.run(inputs)
            for name, value in {'VentCtrl': 0, **arguments}.items():
                erl.set(name, float(value))
            for name in order:
                erl.run(name)
            found.append(tuple(erl.get(name) for name in ('ACST', 'AHST', 'ACSTnoTol', 'AHSTnoTol', 'VST')))
        return found

    changes = {'category_cooling_offset': {'CATcoolOffset': 1}, 'category_heating_offset': {'CATheatOffset': -1},
               'static_heating_setpoint': {'StaticAHST': 15}, 'static_cooling_setpoint': {'StaticACST': 35}}
    looked_at = 0
    for standard, (categories, modes) in param_accis.get_valid_param_combinations().items():
        for mode in [3] if modes == ['n/a'] else modes:
            of_each = {category: setpoints(ComfStand=standard, CAT=category, ComfMod=mode)
                       for category in ([80, 90] if categories == ['n/a'] else categories)}
            [first, reference], *_ = of_each.items()
            same = {name for name, values in changes.items()
                    if setpoints(ComfStand=standard, CAT=first, ComfMod=mode, **values) == reference}
            if all(others == reference for others in of_each.values()):
                same.add('category')
            table = param_accis._change_nothing({'comfort_standard': standard, 'comfort_mode': mode}.__getitem__)
            assert same == set(table) - {'comfort_mode'}, (standard, mode)
            looked_at += 1
    assert looked_at > 80
    for standard in param_accis.get_valid_param_combinations():
        category = 1 if standard in (1, 4, 5, 22) else 80
        modes = [mode for mode in (0, 1, 2, 3) if standard in (0, 22) or has_setpoints(standard, mode)]
        of_each = [setpoints(ComfStand=standard, CAT=category, ComfMod=mode) for mode in modes]
        assert ('comfort_mode' in param_accis._change_nothing({'comfort_standard': standard}.__getitem__)) == (
            len(modes) > 1 and all(others == of_each[0] for others in of_each)), standard


@needs_energyplus
@pytest.mark.parametrize('values', CONDITIONS, ids=str)
def test_what_the_table_says_that_changes_nothing_in_energyplus(model, values, tmp_path):
    names = param_accis._change_nothing(values.__getitem__)
    first = _simulated(model, values, tmp_path / 'first')
    second = _simulated(model, {**values, **{name: OTHERS[name] for name in OTHERS if name in names}},
                        tmp_path / 'second')
    # The windows open but in full air-conditioning, and the HVAC system works but in natural ventilation
    assert (first.filter(like='Venting Window or Door Opening Factor').max().max() > 0) == (values['hvac_mode'] != 0)
    assert (first.filter(like='Cooling Coil Total Cooling Rate').max().max() > 0) == (values['hvac_mode'] != 1)
    both = [column for column in first.columns if column in second.columns]
    assert len(both) > 50
    assert [column for column in both if not first[column].equals(second[column])] == []


@needs_energyplus
def test_the_conditions_of_that_test_are_those_of_the_table_and_others_do_change_the_model(model, tmp_path):
    for conditions, names in param_accis._CHANGE_NOTHING:
        assert any(set(names) <= set(param_accis._change_nothing(values.__getitem__))
                   and all(param_accis._is_one_of(name, values.get(name), expected)
                           for name, expected in conditions.items()) for values in CONDITIONS), conditions
    # With ventilation_control 2, the opening factor is that of its arguments
    values = {'hvac_mode': 2, 'ventilation_control': 2}
    assert not param_accis._change_nothing(values.__getitem__)
    factor = {name: OTHERS[name] for name in param_accis._OPENING_FACTOR}
    first, second = (_simulated(model, changed, tmp_path / str(number))
                     for number, changed in enumerate((values, {**values, **factor})))
    assert any('Operative Temperature' in column and not first[column].equals(second[column])
               for column in first.columns)


def test_the_rows_without_a_value_are_told(capsys):
    plan = pd.DataFrame({'comfort_standard': [1, 1, 2], 'category': [1, np.nan, 80]})
    assert drop_invalid_param_combinations(plan).index.tolist() == [0, 2]
    assert 'they have no value for some parameter (1)' in capsys.readouterr().out


def test_a_plan_with_repeated_labels_in_its_index():
    # Two plans joined with pd.concat: a TypeError of pandas
    plan = pd.concat([pd.DataFrame({'comfort_standard': [1, 1], 'category': [1, 80]}),
                      pd.DataFrame({'comfort_standard': [2, 2], 'category': [80, 1]})])
    cleaned = drop_invalid_param_combinations(plan)
    assert cleaned.index.tolist() == [0, 0]
    assert cleaned.values.tolist() == [[1, 1], [2, 80]]


def test_the_comfort_mode_is_written_without_the_noise_of_the_floats(monkeypatch):
    written = []
    monkeypatch.setattr(param_accis, '_check_hook_standard_input', lambda *args: None)
    monkeypatch.setattr(param_accis, '_set_inputs', lambda idf, values: written.append(values['ComfMod']))
    monkeypatch.setattr(param_accis, '_add_missing_setpoints', lambda idf: None)
    for mode in (1.2000000000000002, 1.2, 3, 0.1):
        param_accis.modify_ComfMod(None, mode)
    assert written == [1.2, 1.2, 3, 0.1] and isinstance(written[2], int)
