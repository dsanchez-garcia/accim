"""The comparison of two results: a part of the rows, inputs without a value, repeated inputs and repeated labels."""
import numpy as np
import pandas as pd
import pytest

from accim.parametric_and_optimisation.comparison import compare_simulation_instances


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
