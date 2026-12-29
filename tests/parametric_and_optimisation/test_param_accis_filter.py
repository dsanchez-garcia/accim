"""Tests for drop_invalid_param_combinations, which removes the rows of a full-set plan of the predefined models
that the ACCIS cannot simulate, or that would repeat a simulation.

Each rule is checked when the plan has its columns. Before, a missing column (or a comfort_standard without valid
categories and comfort modes in the table, such as 99) skipped all the remaining rules of the row, so a plan
without category kept every row, including invalid comfort modes and ventilation_control 1 with hvac_mode 0.
"""
import numpy as np
import pandas as pd

from accim.parametric_and_optimisation.funcs_for_besos import param_accis
from accim.parametric_and_optimisation.funcs_for_besos.param_accis import drop_invalid_param_combinations
from accim.parametric_and_optimisation.utils import make_all_combinations


def test_each_rule_is_checked_when_the_plan_has_its_columns():
    plan = pd.DataFrame({
        'comfort_standard': [1, 1, 1, 99, 99],
        'comfort_mode': [3, 3, 7, 3, 3],
        'hvac_mode': [2, 0, 2, 2, 0],
        'ventilation_control': [0, 1, 0, 0, 1],
    })

    cleaned = drop_invalid_param_combinations(plan)

    # Without category: row 1 has ventilation_control 1 with hvac_mode 0, row 2 a comfort mode that comfort_standard 1 does not have,
    # and row 4 (comfort_standard 99, not in the table) ventilation_control 1 with hvac_mode 0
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

    # Row 1: category 80 is not a category of comfort_standard 1; rows 3 and 5: INT ISO7730 keeps only the first comfort
    # mode of the plan (3), since its setpoints do not depend on it; row 5 also has ventilation_setpoint_offset with
    # hvac_mode 0 (the plan has no ventilation_control)
    assert list(cleaned.index) == [0, 2, 4]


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
    assert 'does not depend on the category, so they repeat a model (1)' in capsys.readouterr().out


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
    plan = pd.DataFrame({'comfort_standard': [0, 0], 'category': [1, 2], 'ventilation_control': [1, 0],
                         'hvac_mode': [0, 0]})
    assert drop_invalid_param_combinations(plan).index.tolist() == [1]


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
