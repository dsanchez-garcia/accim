"""The values that the parameters of a study write, which besos calls their value descriptors.

besos 2 deprecates ``Problem.inputs`` and ``Parameter.name``, with a warning that Python hides, and will remove them. A
parameter of ``additional_params`` can write several values, and then has no name: the plans and the tables took the
first one alone, or stopped.
"""
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.parametric_and_optimisation.main import ParametricSimulation

from besos.objectives import MeterReader
from besos.parameters import CategoryParameter, GenericSelector, Parameter, RangeParameter
from besos.problem import EPProblem

from .test_review_2026_12_29_hourly_frequencies import _stamps, _write

TEMPERATURE = 'BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly)'


def _nothing(building, *values):
    """A selector that writes nothing."""


@pytest.fixture(autouse=True)
def _nothing_deprecated():
    with warnings.catch_warnings():
        warnings.filterwarnings('error', message='(?s).*(Problem.inputs|descriptor|nameable)',
                                category=DeprecationWarning)
        yield


def _session(two, options=False, names=('x', 'y', 'custom_slope', 'custom_intercept')):
    """A study whose first parameter writes the first name or, with ``two``, the first two."""
    ranges = {'custom_slope': (0.1, 0.3), 'custom_intercept': (10.0, 30.0)}
    values = [CategoryParameter(options=[1, 2], name=name) if options else
              RangeParameter(*ranges.get(name, (0.0, 1.0)), name=name) for name in names]
    session = ParametricSimulation(buildings=None, epws=['a.epw'], parameters_type=None, bypass_add_accis=True)
    session.parameters_list = [Parameter(selector=GenericSelector(set=_nothing), value_descriptors=descriptors)
                               for descriptors in ([values[:2]] if two else [values[0]]) + values[2:]]
    session.descriptors_has_options, session.descriptors_has_range = options, not options
    session.problem = EPProblem(inputs=session.parameters_list,
                                outputs=[MeterReader('Electricity:Facility', name='energy')])
    return session, ([*names] if two else [names[0], *names[2:]])


@pytest.mark.parametrize('two', [False, True])
def test_the_plans_have_all_the_values_of_each_parameter(two):
    (session, names) = _session(two, options=True)
    session.sampling_full_set()
    assert session.parameters_values_df.columns.tolist() == [*names, 'epw']
    assert len(session.parameters_values_df) == 2 ** len(names)

    for (method, arguments) in (('sampling_sobol', {'num_samples': 2, 'seed': 1}), ('sampling_lhs', {'num_samples': 8}),
                                ('sampling_morris', {'num_samples': 2, 'seed': 1}),
                                ('sampling_full_factorial', {'level': 2})):
        (session, names) = _session(two)
        getattr(session, method)(**arguments)
        plan = session.parameters_values_df
        assert plan.columns.tolist() == [*names, 'epw'], method
        assert plan['custom_intercept'].between(10, 30).all() and plan['x'].between(0, 1).all(), method
        assert plan['x'].nunique() > 1 and plan[names[1]].nunique() > 1, method


@pytest.mark.parametrize('two', [False, True])
def test_the_filter_of_the_slope_and_the_intercept_finds_its_values(two):
    (session, _) = _session(two)
    session.set_mn_filter()
    session.sampling_lhs(num_samples=64)
    assert session._build_mn_filter_mapping() is not None


@pytest.mark.parametrize('two', [False, True])
@pytest.mark.parametrize('problem', [False, True])
def test_the_tables_have_all_the_values_of_each_parameter(tmp_path, two, problem):
    (session, names) = _session(two, names=('x', 'y', 'p'))
    if not problem:
        del session.problem
    assert session._get_problem_input_names() == names
    session.outputs_param_simulation = pd.DataFrame({
        'x': [1, 1], 'y': [3, 4], 'p': [5, 6], 'epw': 'a',
        'output_dir': [str(_write(tmp_path / name, {'Date/Time': _stamps(['01/01']),
                                                    TEMPERATURE: start + np.arange(24.0)}))
                       for (name, start) in (('a', 0.0), ('b', 100.0))]})
    session.last_run_type = 'parametric'
    hourly = session.get_hourly_df_parametric(skip_confirmation=True)
    monthly = session.get_output_df(frequency='monthly')
    for table in (hourly, monthly):
        assert [column for column in table.columns if column in ('x', 'y', 'p')] == names
    assert monthly[TEMPERATURE].tolist() == [11.5, 111.5]
