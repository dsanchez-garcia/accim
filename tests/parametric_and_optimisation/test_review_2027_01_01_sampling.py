"""The samples of the studies: those of the custom model stay in the m-n band, and each one has its model and its
weather file."""
from types import SimpleNamespace

import pytest

from accim.parametric_and_optimisation.main import ParametricSimulation

pytestmark = pytest.mark.filterwarnings('ignore:Call to deprecated function:DeprecationWarning')  # besos


def _study(**parameters):
    """A study of the custom model with one output, without a model."""
    from besos.problem import Problem

    study = ParametricSimulation(buildings=None, epws=['Seville.epw', 'London.epw'],
                                 parameters_type='accim custom model', bypass_add_accis=True, verbose=False)
    study.set_parameters(accis_params_dict=parameters)
    study.problem = Problem(inputs=study.parameters_list, outputs=['Energy'])
    return study


def test_all_the_combinations_of_the_custom_model_are_those_of_the_band():
    """The m-n filter also leaves out the pairs of ``sampling_full_set``: no published model has a slope of 0.7 with an
    intercept of 22.5 °C."""
    study = _study(custom_slope=[0.31, 0.7], custom_intercept=[17.8, 22.5])
    study.sampling_full_set()
    assert len(study.parameters_values_df) == 8
    study.set_mn_filter(verbose=False)
    study.sampling_full_set()
    rows = study.parameters_values_df
    assert (0.7, 22.5) not in set(zip(rows['custom_slope'], rows['custom_intercept']))
    assert {(0.31, 17.8, epw) for epw in study.epws} <= set(
        zip(rows['custom_slope'], rows['custom_intercept'], rows['epw']))


def test_the_pairs_of_a_latin_hypercube_cover_their_ranges():
    """One of 40 samples is in each fortieth of the area of the band between the limits of the ranges."""
    study = _study(custom_slope=(0.2, 0.5), custom_intercept=(10.0, 20.0))
    study.set_mn_filter(verbose=False)
    study.sampling_lhs(num_samples=40)
    slopes, intercepts = study.parameters_values_df['custom_slope'], study.parameters_values_df['custom_intercept']
    assert study.mn_filter.contains(slopes, intercepts).all()
    assert 0.2 <= slopes.min() < 0.23 and 0.47 < slopes.max() <= 0.5
    assert 10 <= intercepts.min() and intercepts.max() <= 20


def test_the_plan_of_morris_has_the_levels_of_the_call():
    """Six levels of a range from 0 to 1 are the multiples of 0.2."""
    pytest.importorskip('SALib')
    study = _study(custom_slope=(0.0, 1.0), custom_intercept=(10.0, 20.0))
    study.sampling_morris(num_samples=20, num_levels=6, seed=1)
    assert sorted(set(study.parameters_values_df['custom_slope'].round(9))) == [0, 0.2, 0.4, 0.6, 0.8, 1]


def test_each_sample_has_its_model_and_its_weather_file():
    study = _study(custom_slope=(0.2, 0.5), custom_intercept=(10.0, 20.0))
    study.buildings = [SimpleNamespace(idfname=f'C:/models/{name}.idf') for name in ('One', 'Two')]
    study.sampling_full_factorial(level=2)
    rows = study.parameters_values_df
    assert len(rows) == 2 * 2 * 4 and rows.groupby(['idf', 'epw']).size().tolist() == [4] * 4
    assert sorted(rows['idf'].unique()) == ['One', 'Two']
