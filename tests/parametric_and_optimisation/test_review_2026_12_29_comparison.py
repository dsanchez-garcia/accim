"""The comparison of two results: a part of the rows, inputs without a value, repeated inputs, repeated labels and
results without outputs in common."""
import numpy as np
import pandas as pd
import pytest

from accim.parametric_and_optimisation.comparison import (
    compare_multiple_pickles_with_reference, compare_simulation_instances)
from accim.parametric_and_optimisation.main import SimulationComparisonSession


def _results(**columns):
    results = pd.DataFrame(columns)
    results.attrs['parameters_names'] = ['comfort_standard', 'category']
    results.attrs['outputs_names'] = [name for name in columns if name not in ('comfort_standard', 'category', 'epw')]
    return results


@pytest.mark.parametrize('strategy', ['auto', 'row_order', 'nearest'])
def test_results_with_a_part_of_the_simulations_of_the_others(strategy):
    # ValueError: Cannot set a DataFrame with multiple columns to the single column __sort_key__
    whole = _results(comfort_standard=[1, 1, 2], category=[1, 2, 80], energy=[1e9, 2e9, 3e9])
    part = whole.iloc[:2].copy()

    report = compare_simulation_instances(whole, part, inputs_mismatch_strategy=strategy)

    assert (report['equal'], report['equal_relaxed']) == (False, False)
    assert (report['inputs']['missing_in_right_count'], report['inputs']['missing_in_left_count']) == (1, 0)
    assert report['inputs']['missing_in_right_examples'] == [{'comfort_standard': 2, 'category': 80}]
    assert (report['reference']['pairs_compared'], report['reference']['unpaired_left_count']) == (0, 1)
    report = compare_simulation_instances(part, whole, inputs_mismatch_strategy=strategy)
    assert (report['inputs']['missing_in_right_count'], report['inputs']['missing_in_left_count']) == (0, 1)


def test_simulations_with_an_input_without_a_value():
    # With pandas 3, TypeError: sequence item 1: expected str instance, float found
    left = _results(comfort_standard=[1, 1, 2], category=[1, np.nan, 80], energy=[1e9, 2e9, 3e9])
    right = _results(comfort_standard=[1, 3, 2], category=[1, np.nan, 80], energy=[1e9, 2e9, 3e9])

    report = compare_simulation_instances(left, right)

    assert (report['equal'], report['equal_relaxed']) == (False, True)
    assert report['reference']['pairs_compared'] == 1


def test_the_tolerances_with_repeated_inputs():
    left = _results(comfort_standard=[1, 1, 1], category=[1, 1, 2], energy=[1e9, 2e9, 3e9], hours=[5.0, np.nan, 7.0])
    right = _results(comfort_standard=[1, 1, 1], category=[1, 1, 2], energy=[2e9 + 1, 1e9 - 1, 3e9 + 1],
                     hours=[np.nan, 5.0, 7.0])

    report = compare_simulation_instances(left, right)

    assert report['outputs']['comparison_mode'] == 'multiset_per_input'
    assert (report['equal'], report['outputs']['mismatched_rows_count']) == (True, 0)
    # Out of the tolerance (1e-5 of the value by default)
    right.loc[1, 'energy'] = 1.0001e9
    report = compare_simulation_instances(left, right)
    assert (report['equal'], report['outputs']['mismatched_rows_count']) == (False, 1)
    assert report['outputs']['mismatched_rows_examples'] == [
        {'comfort_standard': 1, 'category': 1, 'left_rows_for_input': 2, 'right_rows_for_input': 2}]
    assert compare_simulation_instances(left, right, numeric_rtol=1e-3)['equal'] is True
    # Two rows of one source with only one of the other
    report = compare_simulation_instances(left, right.iloc[1:], numeric_rtol=1e-3)
    assert (report['equal'], report['outputs']['mismatched_rows_count']) == (False, 1)


def test_repeated_labels_in_the_index():
    # As in the results joined with pd.concat
    left = _results(comfort_standard=[1, 2, 3, 4], category=[1, 2, 3, 4], energy=[1e9, 1e9, 1e9, 1e9])
    right = _results(comfort_standard=[5, 6, 7, 8], category=[1, 2, 3, 4], energy=[1e9, 1e9, 1e9, 1e9])
    expected = compare_simulation_instances(left, right)
    assert (expected['equal_relaxed'], expected['reference']['pairs_compared']) == (True, 4)
    left.index = right.index = [0, 1, 0, 1]

    assert compare_simulation_instances(left, right) == expected


def test_the_nearest_simulations_of_two_plans():
    left = _results(comfort_standard=[1.0, 2.0, np.nan], category=['a', 'b', 'a'], energy=[1e9, 2e9, 3e9])
    right = _results(comfort_standard=[2.1, np.nan, 1.1, 3.0], category=['b', 'a', 'a', 'c'],
                     energy=[2e9, 3e9, 1e9, 9e9])

    report = compare_simulation_instances(left, right, inputs_mismatch_strategy='nearest')

    reference = report['reference']
    assert (reference['pairs_compared'], reference['mismatched_pairs_count']) == (2, 0)
    assert (reference['unpaired_left_count'], reference['unpaired_right_count']) == (0, 1)
    # The row whose comfort standard has no value and whose category is 'a' is in both
    assert report['outputs']['rows_compared'] == 1
    # The distances are the half of (0.1 of a range of 2 K in both columns)
    report = compare_simulation_instances(left, right, inputs_mismatch_strategy='nearest', reference_max_distance=0.02)
    assert report['reference']['pairs_compared'] == 0


def _from_csv(results, folder, name):
    results.to_csv(folder / name, index=False)
    return folder / name


INPUTS = dict(comfort_standard=[1, 1, 2], category=[1, 2, 80], epw=['Seville'] * 3)
HEATING = _results(**INPUTS, **{'Heating:Electricity': [1e9, 2e9, 3e9]})
COOLING = _results(**INPUTS, **{'Cooling:Electricity': [1e9, 2e9, 3e9]})
NORMALISED = HEATING.rename(columns={'Heating:Electricity': 'Heating:Electricity_kWh/m2'})
WITHOUT_VALUES = HEATING.assign(**{'Heating:Electricity': np.nan})


@pytest.mark.parametrize('left, right, arguments, why', [
    (HEATING, COOLING, {'compare_attrs': False}, 'no output is in both sources'),
    (HEATING, NORMALISED, {}, 'no output is in both sources'),
    (WITHOUT_VALUES, WITHOUT_VALUES, {}, 'no output is in both sources with values'),
    (HEATING.iloc[:0], HEATING.iloc[:0], {}, 'no simulation is in both sources'),
    (HEATING, HEATING, {'output_columns': ['Heatin']}, "none of ['Heatin'] is in both sources"),
])
def test_results_are_not_equal_when_no_output_could_be_compared(left, right, arguments, why):
    """equal was True, and only a message of the report told it (none if the outputs had no values or the results no
    rows)."""
    session = SimulationComparisonSession()

    report = session.compare(left, right, **arguments)

    assert (report['equal'], report['equal_strict'], report['equal_relaxed']) == (None, None, None)
    assert (report['outputs']['compared'], report['outputs']['same_for_common_inputs']) == (False, None)
    assert why in report['messages'][-1] and 'equal is None' in report['messages'][-1]
    summary = session.get_last_summary()
    assert summary['equal'] is None and summary['messages'] == report['messages']
    assert session.history[-1]['equal'] is None


def test_the_results_of_csv_files_without_outputs_in_common(tmp_path):
    """A CSV file does not say which of its columns are outputs: the parameters were compared as such."""
    heating, cooling = _from_csv(HEATING, tmp_path, 'heating.csv'), _from_csv(COOLING, tmp_path, 'cooling.csv')

    assert compare_simulation_instances(heating, cooling)['equal'] is None
    report = SimulationComparisonSession().compare_latest_sources_in_folders(tmp_path, tmp_path, 'heating.csv')
    assert report['equal'] is True and report['comparison']['outputs']['compared'] is True
    # Without the column of the weather file, all the columns are compared as inputs
    left, right = (table.drop(columns='epw').set_axis(['comfort_standard', 'category', 'energy'], axis=1)
                   for table in (HEATING, HEATING.assign(**{'Heating:Electricity': [1e9, 2e9, 4e9]})))
    for table in (left, right):
        table.attrs.clear()
    assert compare_simulation_instances(left, left)['equal'] is True
    assert compare_simulation_instances(left, right)['equal'] is False
    assert compare_simulation_instances(left, left.rename(columns={'energy': 'other'}))['equal'] is None


def test_a_difference_is_told_although_no_output_could_be_compared():
    # The names of the outputs that the results say, and the simulations
    assert compare_simulation_instances(HEATING, COOLING)['equal'] is False
    assert compare_simulation_instances(HEATING, NORMALISED.iloc[1:])['equal'] is False


def test_the_files_whose_outputs_could_not_be_compared_with_the_reference(tmp_path):
    for (name, table) in (('a', HEATING), ('b', HEATING), ('c', NORMALISED)):
        table.to_pickle(tmp_path / f'{name}.pkl')

    def compared(*names):
        report = compare_multiple_pickles_with_reference(pickle_paths=[tmp_path / f'{name}.pkl' for name in names],
                                                         reference='a.pkl')
        return tuple(report[key] for key in ('equal_count', 'different_count', 'unknown_count', 'equal_all'))

    assert compared('a', 'b') == (1, 0, 0, True)
    assert compared('a', 'b', 'c') == (1, 0, 1, None)
    assert compared('a') == (0, 0, 0, None)
    HEATING.assign(**{'Heating:Electricity': 0.0}).to_pickle(tmp_path / 'd.pkl')
    assert compared('a', 'b', 'c', 'd') == (1, 1, 1, False)
