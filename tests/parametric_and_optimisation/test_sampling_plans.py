"""Tests for the sampling that the plans and the results of the parametric module say (accim 1.2.0), without EnergyPlus.

SALib analyses the results of a plan of Morris as those of one of Sobol, and the other way round, when the number of
rows fits, and those of a plan of Morris with another number of levels, without an error: the indices mean nothing.
So the sampling methods write which of them drew the plan, and with which arguments, in its attrs
(``plan.attrs['sampling']``), ``run_parametric_simulation`` copies it to its results, and ``run_sensitivity_analysis``
takes the method and the number of levels from it and refuses another analysis. ``sampling_morris`` and
``sampling_sobol`` take a seed, and the second one draws its plan with ``SALib.sample.sobol``.

pandas keeps the attrs of a table in the rows chosen from it, which say the sampling of a plan that they are not: a
plan of Sobol or of Morris tells its number of rows, with which accim takes such a plan as one that does not say its
sampling, and refuses the analysis of such results.

The outputs are a known function of the parameters: the sessions of the first tests have their results made by hand,
and those of the last ones, by ``run_parametric_simulation`` with a worker that simulates nothing.

The samplings and the analyses of Sobol and of Morris take the ranges of the parameters from the problem of the
session. A session that only loaded results lacks it, and is told so, with the way to give it to the session.

``setup.py`` asks for the first version of SALib whose functions take every argument that accim gives them.
"""
import ast
import inspect
import json
import os
import warnings
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip('besos')
pytest.importorskip('SALib')

from besos.parameters import CategoryParameter, Parameter, RangeParameter  # noqa: E402
from besos.problem import Problem  # noqa: E402
from packaging.requirements import Requirement  # noqa: E402
from SALib.analyze import morris as morris_analysis  # noqa: E402
from SALib.analyze import sobol as sobol_analysis  # noqa: E402
from SALib.sample import morris as morris_sampler  # noqa: E402
from SALib.sample import sobol as sobol_sampler  # noqa: E402

import accim.parametric_and_optimisation.analysis as analysis_module  # noqa: E402
import accim.parametric_and_optimisation.main as main_module  # noqa: E402
import accim.parametric_and_optimisation.sampling as sampling_module  # noqa: E402
from accim.parametric_and_optimisation import sampling_plans  # noqa: E402
from accim.parametric_and_optimisation.main import ParametricSimulation  # noqa: E402

#: The ranges of the three parameters
BOUNDS = {'x1': (0.0, 1.0), 'x2': (0.0, 2.0), 'x3': (-1.0, 1.0)}
SALIB_PROBLEM = {'num_vars': 3, 'names': list(BOUNDS), 'bounds': [list(limits) for limits in BOUNDS.values()]}
#: What a session without the problem that holds the ranges of its parameters is told
LACKS_THE_PROBLEM = r'this session lacks the problem that holds them: set_problem\(\) makes it'
SETUP_PY = Path(__file__).resolve().parents[2] / 'setup.py'
#: The functions of SALib that accim calls, by the names that its two modules give them
SALIB_CALLS = {('sobol_sampler', 'sample'): sobol_sampler.sample, ('morris_sampler', 'sample'): morris_sampler.sample,
               ('sobol', 'analyze'): sobol_analysis.analyze, ('morris', 'analyze'): morris_analysis.analyze}


def _output(plan):
    """The output of each row of a plan: the second parameter matters most, and the third one, the least."""
    return plan['x1'] + 4 * plan['x2'] + 0.5 * plan['x3'] ** 2


def _problem():
    """The problem of besos of the three ranges and one output."""
    return Problem(inputs=[Parameter(value_descriptors=RangeParameter(low, high, name=name))
                           for name, (low, high) in BOUNDS.items()],
                   outputs=['out'])


def _session():
    """A session with the three ranges as its parameters and one output, without a model."""
    session = ParametricSimulation.__new__(ParametricSimulation)
    session.problem = _problem()
    session.descriptors_has_range = True
    return session


def _results_of(session, plan=None, say_sampling=True):
    """The results of the plan of a session, made by hand: its rows with their output and, as those of
    ``run_parametric_simulation``, the sampling of the plan in their attrs (or without it)."""
    plan = session.parameters_values_df if plan is None else plan
    results = pd.DataFrame(plan.to_numpy(), columns=list(plan.columns))
    results['out'] = _output(results)
    if say_sampling and 'sampling' in plan.attrs:
        results.attrs['sampling'] = dict(plan.attrs['sampling'])
    session.outputs_param_simulation = results
    session.last_run_type = 'parametric'
    return results


def _quiet(function, *args, **kwargs):
    """The result of a call, without the warnings of besos and of SALib."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return function(*args, **kwargs)


# The plans say their sampling ---------------------------------------------------------------------------------------

def test_the_plans_say_their_sampling():
    session = _session()
    _quiet(session.sampling_sobol, num_samples=8, seed=3)
    assert session.parameters_values_df.attrs['sampling'] == {
        'method': 'sobol', 'num_samples': 8, 'calc_second_order': True, 'seed': 3}
    _quiet(session.sampling_morris, num_samples=4, num_levels=6, seed=5)
    morris = session.parameters_values_df
    assert morris.attrs['sampling'] == {'method': 'morris', 'num_samples': 4, 'num_levels': 6, 'seed': 5}
    assert sampling_plans.sampling_of(morris) == morris.attrs['sampling'] and sampling_plans.is_sensitivity_plan(morris)
    # Without a seed, the plan says so
    _quiet(session.sampling_morris, num_samples=2)
    assert session.parameters_values_df.attrs['sampling'] == {
        'method': 'morris', 'num_samples': 2, 'num_levels': 4, 'seed': None}
    # The other samplings say theirs too, and their plans are not those of a sensitivity analysis
    _quiet(session.sampling_lhs, num_samples=10)
    assert session.parameters_values_df.attrs['sampling'] == {'method': 'lhs', 'num_samples': 10}
    assert not sampling_plans.is_sensitivity_plan(session.parameters_values_df)
    _quiet(session.sampling_full_factorial, level=2)
    assert session.parameters_values_df.attrs['sampling'] == {'method': 'full_factorial', 'level': 2}
    # A plan given by the user keeps what it says: that of another sampling method, its sampling; a list, nothing
    session.sampling_custom(morris)
    assert session.parameters_values_df.attrs['sampling'] == morris.attrs['sampling']
    session.sampling_custom([{'x1': 0.5, 'x2': 1.0, 'x3': 0.0}])
    assert sampling_plans.sampling_of(session.parameters_values_df) is None
    assert sampling_plans.sampling_of(None) is None and sampling_plans.sampling_of(pd.DataFrame()) is None


def test_the_plan_of_all_the_combinations_says_its_sampling():
    session = ParametricSimulation.__new__(ParametricSimulation)
    session.parameters_list = [Parameter(value_descriptors=CategoryParameter(options=[1, 2], name='a')),
                               Parameter(value_descriptors=CategoryParameter(options=[5, 6, 7], name='b'))]
    session.descriptors_has_options = True
    session.is_accim_predef_model = session.is_accim_custom_model = False
    session.sampling_full_set()
    assert len(session.parameters_values_df) == 6
    assert session.parameters_values_df.attrs['sampling'] == {'method': 'full_set'}


# The seeds, and the sampler of Sobol --------------------------------------------------------------------------------

def test_a_seed_gives_the_same_plan_of_morris():
    session = _session()

    def plan(**arguments):
        _quiet(session.sampling_morris, num_samples=4, num_levels=4, **arguments)
        return session.parameters_values_df

    seeded = plan(seed=11)
    assert seeded.equals(plan(seed=11)) and not seeded.equals(plan(seed=12))
    # It is the plan of SALib with that seed
    assert np.array_equal(seeded.to_numpy(), morris_sampler.sample(SALIB_PROBLEM, N=4, num_levels=4, seed=11))
    # Without a seed, another plan in each call, as before
    assert not plan().equals(plan())


def test_the_plan_of_sobol_is_that_of_the_sampler_of_sobol_of_salib():
    session = _session()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        session.sampling_sobol(num_samples=8, seed=11)
    # SALib.sample.saltelli, which accim used before, says that SALib will remove it
    assert not [str(warning.message) for warning in caught if 'saltelli' in str(warning.message)]
    seeded = session.parameters_values_df
    # N x (2 x parameters + 2) rows, those of the second-order indices among them, within the ranges
    assert len(seeded) == 8 * (2 * 3 + 2)
    for name, (low, high) in BOUNDS.items():
        assert seeded[name].between(low, high).all()
    assert np.array_equal(seeded.to_numpy(),
                          sobol_sampler.sample(SALIB_PROBLEM, 8, calc_second_order=True, seed=11))
    _quiet(session.sampling_sobol, num_samples=8, seed=11)
    assert seeded.equals(session.parameters_values_df)
    _quiet(session.sampling_sobol, num_samples=8, seed=12)
    assert not seeded.equals(session.parameters_values_df)
    # Its sequences are scrambled: without a seed, another plan in each call
    _quiet(session.sampling_sobol, num_samples=8)
    unseeded = session.parameters_values_df
    _quiet(session.sampling_sobol, num_samples=8)
    assert not unseeded.equals(session.parameters_values_df)


def test_the_seed_can_be_an_integer_of_numpy():
    session = _session()
    # An integer of numpy (that of a table of seeds, or of a loop over numpy.arange) is the seed of that of Python
    for draw in (lambda seed: session.sampling_morris(num_samples=4, num_levels=4, seed=seed),
                 lambda seed: session.sampling_sobol(num_samples=8, seed=seed)):
        _quiet(draw, 7)
        plan = session.parameters_values_df
        _quiet(draw, np.int64(7))
        assert session.parameters_values_df.equals(plan)
        assert type(session.parameters_values_df.attrs['sampling']['seed']) is int
    assert type(sampling_plans.seed_of_call(np.int64(7))) is int and sampling_plans.seed_of_call(None) is None
    # Another kind of seed is given to SALib as it is
    generator = np.random.default_rng(1)
    assert sampling_plans.seed_of_call(generator) is generator


# The analysis is that of the sampling of the plan -------------------------------------------------------------------

def test_the_results_of_a_plan_of_morris_are_analysed_as_such():
    session = _session()
    # 4 trajectories of 3 parameters: 16 rows, which are also those of a plan of Sobol of 2 samples
    _quiet(session.sampling_morris, num_samples=4, num_levels=6, seed=1)
    plan = session.parameters_values_df
    results = _results_of(session)
    assert len(results) == 16 == 2 * (2 * 3 + 2)
    expected = _quiet(morris_analysis.analyze, SALIB_PROBLEM, plan.to_numpy(), results['out'].to_numpy(),
                      num_levels=6, seed=1)
    # Without a method or a number of levels, those of the plan
    for arguments in ({}, {'method': 'morris'}, {'num_levels': 6}, {'method': 'morris', 'num_levels': 6}):
        analysis = _quiet(session.run_sensitivity_analysis, seed=1, **arguments)['out']
        assert np.array_equal(analysis['mu_star'], expected['mu_star']), arguments
        assert np.array_equal(analysis['sigma'], expected['sigma']), arguments
    assert list(analysis['names']) == list(BOUNDS) and analysis['mu_star'][1] > analysis['mu_star'][0]
    # SALib analyses those 16 rows as a plan of Sobol without an error (and with another number of levels, with the
    # effects on another scale): accim refuses both
    assert _quiet(sobol_analysis.analyze, SALIB_PROBLEM, results['out'].to_numpy(), seed=1)['S1'].shape == (3,)
    with pytest.raises(ValueError, match=r"drawn with sampling_morris\(\): their sensitivity analysis is that of "
                                         r"method='morris', not that of method='sobol'"):
        session.run_sensitivity_analysis(method='sobol')
    with pytest.raises(ValueError, match=r'drawn with sampling_morris\(num_levels=6\): their analysis needs that '
                                         r'number of levels, not num_levels=4'):
        session.run_sensitivity_analysis(num_levels=4)
    with pytest.raises(ValueError, match='Unknown sensitivity analysis method: fast'):
        session.run_sensitivity_analysis(method='fast')


def test_the_results_of_a_plan_of_sobol_are_analysed_as_such():
    session = _session()
    _quiet(session.sampling_sobol, num_samples=64, seed=1)
    results = _results_of(session)
    expected = _quiet(sobol_analysis.analyze, SALIB_PROBLEM, results['out'].to_numpy(), calc_second_order=True, seed=1)
    for arguments in ({}, {'method': 'sobol'}, {'calc_second_order': True}):
        analysis = _quiet(session.run_sensitivity_analysis, seed=1, **arguments)['out']
        assert np.array_equal(analysis['S1'], expected['S1']) and np.array_equal(analysis['ST'], expected['ST'])
        assert np.array_equal(analysis['S2'], expected['S2'], equal_nan=True)
    assert analysis['ST'][1] > analysis['ST'][0] > analysis['ST'][2]
    # SALib analyses its 512 rows as trajectories of Morris without an error: accim refuses it, and the indices of a
    # plan without the rows of the second-order ones
    assert _quiet(morris_analysis.analyze, SALIB_PROBLEM, session.parameters_values_df.to_numpy(),
                  results['out'].to_numpy(), num_levels=4)['mu_star'].shape == (3,)
    with pytest.raises(ValueError, match=r"drawn with sampling_sobol\(\): their sensitivity analysis is that of "
                                         r"method='sobol', not that of method='morris'"):
        session.run_sensitivity_analysis(method='morris')
    with pytest.raises(ValueError, match=r'drawn with sampling_sobol\(\), with the rows of the second-order indices: '
                                         r'their analysis needs calc_second_order=True'):
        session.run_sensitivity_analysis(calc_second_order=False)


def test_the_results_of_the_other_samplings_are_refused():
    session = _session()
    for draw, name in ((lambda: session.sampling_lhs(num_samples=16), 'lhs'),
                       (lambda: session.sampling_full_factorial(level=2), 'full_factorial')):
        _quiet(draw)
        _results_of(session)
        for method in (None, 'sobol', 'morris'):
            with pytest.raises(ValueError, match=rf'drawn with sampling_{name}\(\): the sensitivity analysis needs the '
                                                 r'results of a plan of sampling_sobol\(\) or of sampling_morris\(\)'):
                session.run_sensitivity_analysis(method=method)


def test_the_results_that_do_not_say_their_sampling_take_the_arguments_of_the_call():
    session = _session()
    # A plan of Morris of 6 levels made with SALib, or the results of a CSV file: nothing says its sampling
    plan = pd.DataFrame(morris_sampler.sample(SALIB_PROBLEM, N=4, num_levels=6, seed=1), columns=list(BOUNDS))
    results = _results_of(session, plan)
    assert sampling_plans.sampling_of(results) is None
    expected = _quiet(morris_analysis.analyze, SALIB_PROBLEM, plan.to_numpy(), results['out'].to_numpy(),
                      num_levels=6, seed=1)
    analysis = _quiet(session.run_sensitivity_analysis, method='morris', num_levels=6, seed=1)['out']
    assert np.array_equal(analysis['mu_star'], expected['mu_star'])
    # As before: the method of a call without one is that of Sobol, and the number of levels, 4
    default = _quiet(session.run_sensitivity_analysis, seed=1)['out']
    assert 'S1' in default and 'mu_star' not in default
    four = _quiet(session.run_sensitivity_analysis, method='morris', seed=1)['out']
    assert np.array_equal(four['mu_star'], _quiet(morris_analysis.analyze, SALIB_PROBLEM, plan.to_numpy(),
                                                  results['out'].to_numpy(), num_levels=4, seed=1)['mu_star'])
    # The same results with the sampling of their plan: the analysis is that of the plan
    plan.attrs['sampling'] = {'method': 'morris', 'num_samples': 4, 'num_levels': 6, 'seed': 1}
    _results_of(session, plan)
    assert np.array_equal(_quiet(session.run_sensitivity_analysis, seed=1)['out']['mu_star'], expected['mu_star'])


def test_the_analysis_of_each_weather_file_is_that_of_the_plan(tmp_path):
    import matplotlib

    matplotlib.use('Agg')
    session = _session()
    _quiet(session.sampling_sobol, num_samples=64, seed=1)
    plan = session.parameters_values_df
    frames = []
    for epw, factor in (('Seville', 1.0), ('Warmer', 2.0)):
        frame = pd.DataFrame(plan.to_numpy(), columns=list(plan.columns))
        frame['out'] = factor * _output(frame)
        frame['epw'] = epw
        frames.append(frame)
    results = pd.concat(frames, ignore_index=True)
    results.attrs['sampling'] = dict(plan.attrs['sampling'])
    session.outputs_param_simulation = results
    session.last_run_type = 'parametric'
    # Without a method, that of the plan (before, that of Morris)
    by_epw = _quiet(session.run_sensitivity_analysis_by_epw, out_dir=str(tmp_path / 'sobol'), seed=1)
    assert sorted(by_epw) == ['Seville', 'Warmer'] and session.outputs_param_simulation is results
    for epw in by_epw:
        assert 'ST' in by_epw[epw]['out']
        table = pd.read_csv(tmp_path / 'sobol' / f'results_sa_sobol_{epw}.csv')
        assert list(table['parameter']) == list(BOUNDS)
        assert (tmp_path / 'sobol' / f'plot_sa_sobol_{epw}.png').exists()
    with pytest.raises(ValueError, match=r"drawn with sampling_sobol\(\): their sensitivity analysis is that of "
                                         r"method='sobol', not that of method='morris'"):
        session.run_sensitivity_analysis_by_epw(method='morris', out_dir=str(tmp_path / 'other'))
    assert not (tmp_path / 'other').exists()
    # The results that do not say their sampling: the method of a call without one is that of Morris, as before
    morris = pd.DataFrame(morris_sampler.sample(SALIB_PROBLEM, N=4, num_levels=4, seed=1), columns=list(BOUNDS))
    bare = _results_of(session, morris)
    bare['epw'] = 'Seville'
    by_epw = _quiet(session.run_sensitivity_analysis_by_epw, out_dir=str(tmp_path / 'morris'), seed=1)
    assert 'mu_star' in by_epw['Seville']['out'] and (tmp_path / 'morris' / 'results_sa_morris_Seville.csv').exists()


def test_the_arguments_of_the_analysis_of_each_sampling():
    arguments = sampling_plans.sensitivity_arguments
    morris = {'method': 'morris', 'num_samples': 4, 'num_levels': 6, 'seed': None}
    sobol = {'method': 'sobol', 'num_samples': 8, 'calc_second_order': True, 'seed': 1}
    assert arguments(morris) == ('morris', 6, True) and arguments(morris, 'morris', 6) == ('morris', 6, True)
    assert arguments(sobol) == ('sobol', 4, True) and arguments(sobol, 'sobol') == ('sobol', 4, True)
    # The method of a call without one, for the results that do not say their sampling: that of each function
    assert arguments(None) == ('sobol', 4, True) and arguments(None, default_method='morris') == ('morris', 4, True)
    assert arguments(None, 'morris', 8, False) == ('morris', 8, False)
    # A record of a plan of Morris without its number of levels (not one of accim) takes that of the call
    assert arguments({'method': 'morris'}, num_levels=8) == ('morris', 8, True)
    assert arguments({'method': 'morris'}) == ('morris', 4, True)
    for sampling, call in ((morris, {'method': 'sobol'}), (morris, {'num_levels': 4}), (sobol, {'method': 'morris'}),
                           (sobol, {'calc_second_order': False}), ({'method': 'lhs', 'num_samples': 5}, {}),
                           (None, {'method': 'fast'})):
        with pytest.raises(ValueError):
            arguments(sampling, **call)


def test_the_sampling_of_two_tables_of_results_put_together():
    def table(**sampling):
        frame = pd.DataFrame({'x1': [0.0]})
        if sampling:
            frame.attrs['sampling'] = sampling
        return frame

    merged = sampling_plans.merged_sampling
    first = table(method='morris', num_samples=4, num_levels=4, seed=1)
    # The rows of two plans of Morris with the same number of levels are those of plans of Morris of those levels,
    # with the number of samples and the seed of neither...
    assert merged(first, table(method='morris', num_samples=8, num_levels=4, seed=None)) == {
        'method': 'morris', 'num_levels': 4}
    assert merged(first, table(method='morris', num_samples=4, num_levels=4, seed=2)) == {
        'method': 'morris', 'num_levels': 4}
    # ... also when the two say the same: two calls without a seed draw two plans, and so do two sessions with other
    # ranges; the rows of both are not those of the plan of either
    unseeded = table(method='morris', num_samples=4, num_levels=4, seed=None)
    assert merged(unseeded, table(**unseeded.attrs['sampling'])) == {'method': 'morris', 'num_levels': 4}
    assert merged(first, table(**first.attrs['sampling'])) == {'method': 'morris', 'num_levels': 4}
    assert merged(first, table(method='morris', num_samples=4, num_levels=6, seed=1)) is None
    assert merged(first, table(method='lhs', num_samples=4)) is None and merged(first, table()) is None
    assert merged(table(), table()) is None and merged(table(), first) is None
    sobol = table(method='sobol', num_samples=8, calc_second_order=True, seed=1)
    assert merged(sobol, table(method='sobol', num_samples=8, calc_second_order=True, seed=2)) == {
        'method': 'sobol', 'calc_second_order': True}
    assert merged(sobol, first) is None
    lhs = table(method='lhs', num_samples=4)
    assert merged(lhs, table(method='lhs', num_samples=9)) == {'method': 'lhs'}
    assert merged(lhs, table(method='lhs', num_samples=4)) == {'method': 'lhs'}
    # The arguments of the analysis of the merged results are still those of the plans
    assert sampling_plans.sensitivity_arguments({'method': 'morris', 'num_levels': 4}) == ('morris', 4, True)
    # The seed of the record: the integer, None, or the text of another kind of seed
    assert sampling_plans.seed_of_record(np.int64(7)) == 7 and sampling_plans.seed_of_record(None) is None
    assert isinstance(sampling_plans.seed_of_record(np.random.default_rng(1)), str)
    # The numbers of numpy of a record are those of Python, which the JSON file of the results keeps as numbers
    record = sampling_plans.record_sampling(table(), 'morris', num_samples=np.int64(4), num_levels=np.int64(6),
                                            seed=None).attrs['sampling']
    assert record == {'method': 'morris', 'num_samples': 4, 'num_levels': 6, 'seed': None}
    assert json.loads(json.dumps(record)) == record and type(record['num_levels']) is int


def test_the_merged_results_of_two_sessions_say_what_their_samplings_share():
    def session_with(draw):
        session = _session()
        _quiet(draw, session)
        _results_of(session)
        return session

    first = session_with(lambda session: session.sampling_morris(num_samples=4, num_levels=4, seed=1))
    # The same sampling with another seed: the rows of both are a plan of Morris of 4 levels, and are analysed as such
    merged = first.merge(session_with(lambda session: session.sampling_morris(num_samples=4, num_levels=4, seed=2)))
    assert len(merged.outputs_param_simulation) == 32
    assert merged.outputs_param_simulation.attrs['sampling'] == {'method': 'morris', 'num_levels': 4}
    assert np.allclose(_quiet(merged.run_sensitivity_analysis, seed=1)['out']['mu_star'], [1.0, 8.0, 2 / 3])
    with pytest.raises(ValueError, match='drawn with sampling_morris'):
        merged.run_sensitivity_analysis(method='sobol')
    # merge() leaves the session as it was
    assert len(first.outputs_param_simulation) == 16 and first.outputs_param_simulation.attrs['sampling']['seed'] == 1
    # The same call in the two sessions, without a seed: two plans that say the same, and the merged results do not
    # say the number of samples of one of them for the rows of both
    unseeded = [session_with(lambda session: session.sampling_morris(num_samples=4, num_levels=4)) for _ in range(2)]
    assert unseeded[0].outputs_param_simulation.attrs == unseeded[1].outputs_param_simulation.attrs
    both = unseeded[0].merge(unseeded[1]).outputs_param_simulation
    assert len(both) == 32 and both.attrs['sampling'] == {'method': 'morris', 'num_levels': 4}
    # Plans of another number of levels, or of another sampling: their rows together are not a plan of either
    for other in (session_with(lambda session: session.sampling_morris(num_samples=4, num_levels=6, seed=1)),
                  session_with(lambda session: session.sampling_sobol(num_samples=2, seed=1))):
        assert 'sampling' not in first.merge(other).outputs_param_simulation.attrs


# The rows of the plan that a table says -----------------------------------------------------------------------------

def _rows_of(table, rows):
    """Some rows of a table with its attrs, as pandas makes them (``table[mask]``, ``table.nsmallest``...)."""
    chosen = table.iloc[rows].copy()
    chosen.attrs.update(table.attrs)
    return chosen


def test_the_rows_of_the_plan_of_a_sampling():
    rows = sampling_plans.plan_rows
    morris = {'method': 'morris', 'num_samples': 4, 'num_levels': 4, 'seed': 1}
    sobol = {'method': 'sobol', 'num_samples': 8, 'calc_second_order': True, 'seed': 1}
    # They are those of the plans of SALib
    assert rows(morris, 3) == 16 == len(morris_sampler.sample(SALIB_PROBLEM, N=4, num_levels=4, seed=1))
    assert rows(sobol, 3) == 64 == len(sobol_sampler.sample(SALIB_PROBLEM, 8, calc_second_order=True, seed=1))
    assert rows({**sobol, 'calc_second_order': False}, 3) == 40 == len(
        sobol_sampler.sample(SALIB_PROBLEM, 8, calc_second_order=False, seed=1))
    # The records that do not tell them: those of the other samplings, those of the merged results, and none
    for sampling in ({'method': 'lhs', 'num_samples': 5}, {'method': 'morris', 'num_levels': 4},
                     {'method': 'sobol', 'num_samples': True}, None):
        assert rows(sampling, 3) is None

    plan = pd.DataFrame(morris_sampler.sample(SALIB_PROBLEM, N=4, num_levels=4, seed=1), columns=list(BOUNDS))
    plan.attrs['sampling'] = morris
    has_rows = sampling_plans.has_the_rows_of_its_plan
    assert sampling_plans.rows_of_each_group(plan) == [16] and has_rows(plan, 3)
    # The rows chosen from the plan say its sampling and are not the plan, and neither is the plan twice
    assert not has_rows(_rows_of(plan, slice(None, None, 2)), 3)
    assert not has_rows(_rows_of(plan, list(range(16)) * 2), 3)
    # The rows are those of each building and weather file
    two = pd.concat([plan.assign(epw=epw) for epw in ('Seville', 'Warmer')], ignore_index=True)
    two.attrs['sampling'] = morris
    assert sampling_plans.rows_of_each_group(two) == [16, 16] and has_rows(two, 3)
    assert not has_rows(_rows_of(two, slice(1, None)), 3) and not has_rows(_rows_of(two, slice(0, 16)), 4)
    four = pd.concat([two.assign(idf=idf) for idf in ('one', 'other')], ignore_index=True)
    four.attrs['sampling'] = morris
    assert sampling_plans.rows_of_each_group(four) == [16] * 4 and has_rows(four, 3)
    assert not has_rows(_rows_of(four, slice(0, 48)).assign(idf='one'), 3)
    # ... and those of the values that a categorical column has in the table, not of all its categories
    one = _rows_of(two, slice(0, 16))
    one['epw'] = pd.Categorical(one['epw'], categories=['Seville', 'Warmer'])
    assert sampling_plans.rows_of_each_group(one) == [16] and has_rows(one, 3)
    # The parameters of a session are the inputs of its problem but for the building and the weather file
    assert sampling_plans.number_of_parameters(list(BOUNDS)) == 3
    assert sampling_plans.number_of_parameters([*BOUNDS, 'idf']) == 3
    # A table that does not say its sampling, or one whose record does not tell its rows, has nothing to check
    half = _rows_of(plan, slice(None, None, 2))
    half.attrs['sampling'] = {'method': 'morris', 'num_levels': 4}
    assert has_rows(half, 3) and has_rows(pd.DataFrame(half.to_numpy(), columns=list(BOUNDS)), 3)
    sampling_plans.check_rows_of_results(plan, 3)
    with pytest.raises(ValueError, match=r'These results say that sampling_morris\(num_samples=4\) drew their plan, '
                                         r'which has 16 rows for each building and weather file, but they have 15, '
                                         r'16: rows were removed or added'):
        sampling_plans.check_rows_of_results(_rows_of(two, slice(1, None)), 3)


def test_the_results_without_the_rows_of_their_plan_are_refused():
    session = _session()
    _quiet(session.sampling_morris, num_samples=4, num_levels=4, seed=1)
    results = _results_of(session)
    # The 8 best results, as pandas gives them: they say the sampling of the plan, of which they are a part, and
    # SALib analyses them as two trajectories of Morris without an error
    best = _rows_of(results, list(results['out'].argsort()[:8]))
    assert _quiet(morris_analysis.analyze, SALIB_PROBLEM, best[list(BOUNDS)].to_numpy(), best['out'].to_numpy(),
                  num_levels=4)['mu_star'].shape == (3,)
    for chosen, found in ((best, 8), (_rows_of(results, slice(1, None)), 15),
                          (_rows_of(results, list(range(16)) * 2), 32)):
        session.outputs_param_simulation = chosen
        with pytest.raises(ValueError, match=r'These results say that sampling_morris\(num_samples=4\) drew their '
                                             r'plan, which has 16 rows for each building and weather file, but they '
                                             rf'have {found}: rows were removed or added') as refusal:
            _quiet(session.run_sensitivity_analysis)
        assert "delete attrs['sampling'] from them" in str(refusal.value)
        assert session.outputs_param_simulation is chosen
    # The same rows without the sampling are analysed with the arguments of the call, as before
    session.outputs_param_simulation = pd.DataFrame(best.to_numpy(), columns=list(best.columns))
    assert 'mu_star' in _quiet(session.run_sensitivity_analysis, method='morris')['out']
    # ... and the whole results, as those of the plan
    session.outputs_param_simulation = results
    assert 'mu_star' in _quiet(session.run_sensitivity_analysis)['out']
    # The first trajectories of the plan are rows that SALib can analyse on their own: they are refused while they
    # say the sampling of the plan and, without it (as the error tells), analysed with the arguments of the call
    first = _rows_of(results, slice(0, 8))
    session.outputs_param_simulation = first
    with pytest.raises(ValueError, match='but they have 8: rows were removed or added'):
        _quiet(session.run_sensitivity_analysis)
    del first.attrs['sampling']
    expected = _quiet(morris_analysis.analyze, SALIB_PROBLEM, first[list(BOUNDS)].to_numpy(), first['out'].to_numpy(),
                      num_levels=4, seed=1)
    assert np.allclose(_quiet(session.run_sensitivity_analysis, method='morris', seed=1)['out']['mu_star'],
                       expected['mu_star'])


def test_the_analysis_of_each_weather_file_needs_the_rows_of_the_plan(tmp_path):
    import matplotlib

    matplotlib.use('Agg')
    session = _session()
    _quiet(session.sampling_sobol, num_samples=8, seed=1)
    plan = session.parameters_values_df
    frames = []
    for epw in ('Seville', 'Warmer'):
        frame = pd.DataFrame(plan.to_numpy(), columns=list(plan.columns))
        frame['out'] = _output(frame)
        frame['epw'] = epw
        frames.append(frame)
    results = pd.concat(frames, ignore_index=True)
    results.attrs['sampling'] = dict(plan.attrs['sampling'])
    session.outputs_param_simulation = results
    session.last_run_type = 'parametric'
    # A filter that leaves the results of one weather file leaves the rows of the plan
    by_epw = _quiet(session.run_sensitivity_analysis_by_epw, out_dir=str(tmp_path / 'one'), seed=1,
                    data_filter={'include': {'epw': ['Seville']}})
    assert sorted(by_epw) == ['Seville'] and session.outputs_param_simulation is results
    # One that removes some of them is refused before any file is written, and so are the results without a row
    with pytest.raises(ValueError, match=r'These results say that sampling_sobol\(num_samples=8\) drew their plan, '
                                         r'which has 64 rows for each building and weather file, but they have '
                                         r'\d+: rows were removed or added'):
        session.run_sensitivity_analysis_by_epw(out_dir=str(tmp_path / 'filtered'), data_filter={'query': 'x1 > 0.3'})
    assert not (tmp_path / 'filtered').exists() and session.outputs_param_simulation is results
    short = _rows_of(results, slice(0, -1))
    session.outputs_param_simulation = short
    with pytest.raises(ValueError, match='but they have 63, 64: rows were removed or added'):
        session.run_sensitivity_analysis_by_epw(out_dir=str(tmp_path / 'short'))
    assert not (tmp_path / 'short').exists() and session.outputs_param_simulation is short
    # The results that do not say their sampling, with a weather file without a row: the error is that of SALib for
    # that file, and the results of the session are still those of all the files (before, those of that file)
    bare = pd.DataFrame(short.to_numpy(), columns=list(short.columns))
    session.outputs_param_simulation = bare
    with pytest.raises(RuntimeError, match='Incorrect number of samples'):
        _quiet(session.run_sensitivity_analysis_by_epw, method='sobol', out_dir=str(tmp_path / 'bare'), seed=1)
    assert session.outputs_param_simulation is bare
    assert (tmp_path / 'bare' / 'results_sa_sobol_Seville.csv').exists()


# run_parametric_simulation copies the sampling of the plan to its results -------------------------------------------

def _worker(idf_path, epw, epwname, idf_basename, out_dir, problem_names_inputs, problem_names_outputs, output_specs,
            add_output_specs, add_output_names, row_dict, keep_dirs, keep_input, sim_files_extensions=None,
            sim_files_policy='keep', **arguments):
    """A worker of the parametric simulations that simulates nothing."""
    result = {'out': float(_output(row_dict)), 'epw': epwname, 'idf': idf_basename}
    if keep_input:
        result.update(row_dict)
    return result


@pytest.fixture
def study(monkeypatch):
    """A session whose simulations are those of the worker above."""
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    session = ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=None, bypass_add_accis=True)
    session.problem = _problem()
    session.descriptors_has_range = True
    return session


def _run(session, folder, **arguments):
    return _quiet(session.run_parametric_simulation, out_dir=str(folder), processes=1, keep_dirs=False,
                  keep_input=True, **arguments)


def test_the_results_of_a_parametric_simulation_say_the_sampling_of_their_plan(tmp_path, study):
    _quiet(study.sampling_morris, num_samples=4, num_levels=6, seed=1)
    plan = study.parameters_values_df.copy()
    results = _run(study, tmp_path / 'morris')
    assert len(results) == 16 and np.allclose(results[list(BOUNDS)].astype(float), plan[list(BOUNDS)])
    record = {'method': 'morris', 'num_samples': 4, 'num_levels': 6, 'seed': 1}
    assert results.attrs['sampling'] == record and study.outputs_param_simulation is results
    expected = _quiet(morris_analysis.analyze, SALIB_PROBLEM, plan[list(BOUNDS)].to_numpy(),
                      _output(plan).to_numpy(), num_levels=6, seed=1)
    assert np.allclose(_quiet(study.run_sensitivity_analysis, seed=1)['out']['mu_star'], expected['mu_star'])
    with pytest.raises(ValueError, match='drawn with sampling_morris'):
        study.run_sensitivity_analysis(method='sobol')
    # The Pickle and JSON files of the results keep it; the CSV file has no place for it
    files = {os.path.splitext(name)[1]: tmp_path / 'morris' / name for name in os.listdir(tmp_path / 'morris')
             if name.startswith('outputs_param_simulation_2')}
    assert json.loads(files['.json'].read_text(encoding='utf-8'))['attrs']['sampling'] == record
    for argument, extension, kept in (('pickle_path', '.pkl', record), ('json_path', '.json', record),
                                      ('csv_path', '.csv', None)):
        _quiet(study.load_outputs_parametric, **{argument: str(files[extension])})
        assert sampling_plans.sampling_of(study.outputs_param_simulation) == kept, extension
    # The results of the CSV file are analysed with the arguments of the call, as before
    assert np.allclose(_quiet(study.run_sensitivity_analysis, method='morris', num_levels=6, seed=1)['out']['mu_star'],
                       expected['mu_star'])
    # A plan given to the simulation says its sampling as that of the session does, and the results of a plan that
    # does not say it have none (not that of the plan before)
    study.epws = ['Test.epw']  # the results of the CSV file do not say theirs
    _quiet(study.sampling_sobol, num_samples=8, seed=1)
    sobol = study.parameters_values_df
    _quiet(study.sampling_lhs, num_samples=4)
    assert _run(study, tmp_path / 'sobol', df=sobol).attrs['sampling']['method'] == 'sobol'
    assert len(study.outputs_param_simulation) == 64 and 'ST' in _quiet(study.run_sensitivity_analysis, seed=1)['out']
    bare = pd.DataFrame(sobol.to_numpy(), columns=list(sobol.columns))
    assert 'sampling' not in _run(study, tmp_path / 'bare', df=bare).attrs


def test_a_resumed_simulation_says_the_sampling_of_the_plan_of_its_checkpoint(tmp_path, study):
    _quiet(study.sampling_morris, num_samples=4, num_levels=4, seed=1)
    first = study.parameters_values_df.copy()
    _run(study, tmp_path / 'results', batch_size=8, checkpoint_every_batch=True)
    # Another session draws another plan, with another sampling, which is not that of the checkpoint
    _quiet(study.sampling_lhs, num_samples=16)
    with pytest.raises(ValueError, match='none of the 16 rows'):
        _run(study, tmp_path / 'results', resume_from_checkpoint=True)
    # Asked to, the simulation goes on with that of the checkpoint, and its results say the sampling of the plan that
    # was simulated
    with pytest.warns(UserWarning, match='does not match the sampling plan'):
        results = study.run_parametric_simulation(out_dir=str(tmp_path / 'results'), processes=1, keep_dirs=False,
                                                  keep_input=True, batch_size=8, checkpoint_every_batch=True,
                                                  resume_from_checkpoint=True, resume_plan_source='checkpoint')
    assert np.allclose(results[list(BOUNDS)].astype(float), first[list(BOUNDS)])
    assert results.attrs['sampling'] == {'method': 'morris', 'num_samples': 4, 'num_levels': 4, 'seed': 1}
    assert 'mu_star' in _quiet(study.run_sensitivity_analysis)['out']
    # The same plan read from a CSV file, which has not its attrs: its sampling is that of the checkpoint
    first.to_csv(tmp_path / 'plan.csv', index=False)
    again = _run(study, tmp_path / 'results', df=pd.read_csv(tmp_path / 'plan.csv'), batch_size=8,
                 checkpoint_every_batch=True, resume_from_checkpoint=True)
    assert again.attrs['sampling']['method'] == 'morris'
    # ... and the checkpoint that this run writes, with that plan, still says it for the next one
    once_more = _run(study, tmp_path / 'results', df=pd.read_csv(tmp_path / 'plan.csv'), batch_size=8,
                     checkpoint_every_batch=True, resume_from_checkpoint=True)
    assert once_more.attrs['sampling'] == {'method': 'morris', 'num_samples': 4, 'num_levels': 4, 'seed': 1}


def test_the_rows_chosen_from_a_plan_do_not_say_its_sampling(tmp_path, study):
    _quiet(study.sampling_morris, num_samples=4, num_levels=4, seed=1)
    plan = study.parameters_values_df.copy()
    record = {'method': 'morris', 'num_samples': 4, 'num_levels': 4, 'seed': 1}
    # Every other row of the plan, as pandas gives them: with the attrs of the plan, which they are not
    chosen = _rows_of(plan, slice(None, None, 2))
    assert len(chosen) == 8 and chosen.attrs['sampling'] == record
    warning = (r'{}: the plan says that sampling_morris\(num_samples=4\) drew it, but it has 8 rows for each '
               r'building and weather file, not the 16 of that plan')
    # As a custom plan, it is one that does not say its sampling, and the table of the user is left as it was
    with pytest.warns(UserWarning, match=warning.format('sampling_custom')):
        study.sampling_custom(chosen)
    assert len(study.parameters_values_df) == 8 and 'sampling' not in study.parameters_values_df.attrs
    assert chosen.attrs['sampling'] == record
    # ... and so are its results, whether it is given to the simulation or it is the plan of the session
    for arguments in ({'df': chosen}, {}):
        study.parameters_values_df = chosen
        with pytest.warns(UserWarning, match=warning.format('run_parametric_simulation')):
            results = study.run_parametric_simulation(out_dir=str(tmp_path / f'chosen_{len(arguments)}'),
                                                      processes=1, keep_dirs=False, keep_input=True, **arguments)
        assert len(results) == 8 and 'sampling' not in results.attrs
        assert np.allclose(results[list(BOUNDS)].astype(float), chosen[list(BOUNDS)])
    # The whole plan says its sampling, without a warning
    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)
        study.sampling_custom(plan)
    assert study.parameters_values_df.attrs['sampling'] == record
    assert _run(study, tmp_path / 'whole').attrs['sampling'] == record
    # A session that does not know its parameters yet cannot count the rows of the plan: the table keeps what it says
    bare = ParametricSimulation.__new__(ParametricSimulation)
    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)
        bare.sampling_custom(chosen)
    assert bare.parameters_values_df.attrs['sampling'] == record


class _Building:
    """A building of a session that simulates nothing: its name, and a file for its backup."""

    def __init__(self, name):
        self.idfname = name

    def savecopy(self, path):
        with open(path, 'w') as file:
            file.write(f'Version,{self.idfname};\n')


def test_the_rows_of_a_session_loaded_from_the_results_of_two_buildings(tmp_path, study):
    study.buildings = [_Building('A.idf'), _Building('B.idf')]
    study.building = study.buildings[0]
    _quiet(study.sampling_morris, num_samples=4, num_levels=4, seed=1)
    plan = study.parameters_values_df.copy()
    record = {'method': 'morris', 'num_samples': 4, 'num_levels': 4, 'seed': 1}
    # The plan and the results have the rows of the plan of Morris for each building
    assert sampling_plans.rows_of_each_group(plan) == [16, 16] and plan.attrs['sampling'] == record
    results = _run(study, tmp_path / 'two')
    assert sampling_plans.rows_of_each_group(results) == [16, 16] and results.attrs['sampling'] == record
    assert 'mu_star' in _quiet(study.run_sensitivity_analysis)['out']
    # The problem of a session that is loaded from those results has the building among its inputs, and it is not a
    # parameter: the plan and the results have the rows of their sampling for that session too
    (pickle_file,) = [name for name in os.listdir(tmp_path / 'two')
                      if name.startswith('outputs_param_simulation_2') and name.endswith('.pkl')]
    loaded = ParametricSimulation.__new__(ParametricSimulation)
    loaded.buildings = []
    _quiet(loaded.load_outputs_parametric, pickle_path=str(tmp_path / 'two' / pickle_file))
    assert list(loaded.problem.names('inputs')) == [*BOUNDS, 'idf']
    assert loaded.outputs_param_simulation.attrs['sampling'] == record
    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)
        loaded.sampling_custom(plan)
    assert loaded.parameters_values_df.attrs['sampling'] == record
    # The analysis of each weather file does not stop for the rows of those results: it stops for the ranges of the
    # parameters, which a session that only loaded results lacks, and with the problem of the study in the session
    # it analyses the results of the two buildings
    import matplotlib

    matplotlib.use('Agg')
    with pytest.raises(ValueError, match=LACKS_THE_PROBLEM):
        _quiet(loaded.run_sensitivity_analysis_by_epw, out_dir=str(tmp_path / 'by_epw'))
    assert not (tmp_path / 'by_epw').exists()
    loaded.problem = _problem()
    by_epw = _quiet(loaded.run_sensitivity_analysis_by_epw, out_dir=str(tmp_path / 'by_epw'), seed=1)
    assert list(by_epw) == ['Test'] and len(by_epw['Test']['out']['mu_star']) == 3
    assert (tmp_path / 'by_epw' / 'results_sa_morris_Test.csv').exists()


# The ranges of the parameters, which a session that only loaded results lacks -----------------------------------------

def test_a_session_that_only_loaded_results_is_told_what_its_analysis_lacks(tmp_path, study):
    import matplotlib

    matplotlib.use('Agg')
    study.epws = ['Seville.epw', 'Warmer.epw']
    _quiet(study.sampling_morris, num_samples=4, num_levels=4, seed=1)
    results = _run(study, tmp_path / 'results')
    assert sampling_plans.rows_of_each_group(results) == [16, 16]
    expected = _quiet(study.run_sensitivity_analysis, seed=1)['out']
    expected_by_epw = _quiet(study.run_sensitivity_analysis_by_epw, out_dir=str(tmp_path / 'first'), seed=1)
    assert sorted(expected_by_epw) == ['Seville', 'Warmer']
    files = {os.path.splitext(name)[1]: tmp_path / 'results' / name for name in os.listdir(tmp_path / 'results')
             if name.startswith('outputs_param_simulation_2')}
    # A session as the documentation loads the results. With their Pickle and JSON files it has the names of the
    # parameters and of the outputs, in a stand-in for its problem; with their CSV file, which keeps no names, it
    # has no problem; and the results of that file, which do not say their sampling, need the arguments of the call
    for argument, extension, names, arguments in (
            ('pickle_path', '.pkl', list(BOUNDS), {}), ('json_path', '.json', list(BOUNDS), {}),
            ('csv_path', '.csv', None, {'method': 'morris', 'num_levels': 4})):
        loaded = ParametricSimulation()
        _quiet(loaded.load_outputs_parametric, **{argument: str(files[extension])})
        table = loaded.outputs_param_simulation
        assert len(table) == 32 and loaded.last_run_type == 'parametric', extension
        assert (list(loaded.problem.names('inputs')) if hasattr(loaded, 'problem') else None) == names, extension
        # Neither analysis stops for an attribute that the session has not: the error says what the session lacks
        # and the three methods that give it to the session
        with pytest.raises(ValueError, match=LACKS_THE_PROBLEM) as refusal:
            loaded.run_sensitivity_analysis(**arguments)
        for method in ('set_parameters()', 'set_output_readers()', 'set_problem()', 'load_outputs_parametric()'):
            assert method in str(refusal.value), method
        assert refusal.value.__cause__ is None and refusal.value.__suppress_context__
        # ... and that of each weather file, before it makes its folder; the session keeps its results
        refused = tmp_path / f'refused{extension}'
        with pytest.raises(ValueError, match=LACKS_THE_PROBLEM):
            loaded.run_sensitivity_analysis_by_epw(out_dir=str(refused), **arguments)
        assert not refused.exists() and loaded.outputs_param_simulation is table
        # With the problem of the study in that session, its results are analysed as in the session that simulated
        loaded.problem = _problem()
        analysis = _quiet(loaded.run_sensitivity_analysis, seed=1, **arguments)['out']
        for index in ('mu', 'mu_star', 'sigma'):
            assert np.allclose(analysis[index], expected[index]), (extension, index)
        by_epw = _quiet(loaded.run_sensitivity_analysis_by_epw, out_dir=str(tmp_path / f'analysed{extension}'),
                        seed=1, **arguments)
        assert sorted(by_epw) == ['Seville', 'Warmer']
        for epw in by_epw:
            assert np.allclose(by_epw[epw]['out']['mu_star'], expected_by_epw[epw]['out']['mu_star']), (extension, epw)
            assert (tmp_path / f'analysed{extension}' / f'results_sa_morris_{epw}.csv').exists()


def test_the_samplings_of_a_session_without_its_problem_are_told_what_it_lacks():
    # A session with its parameters, as ranges, and without the problem that set_problem makes from them
    session = ParametricSimulation.__new__(ParametricSimulation)
    samplings = ((session.sampling_sobol, {'num_samples': 4}), (session.sampling_morris, {'num_samples': 4}),
                 (session.sampling_lhs, {'num_samples': 4}), (session.sampling_full_factorial, {'level': 2}))
    for ranges in (None, True):  # Also a session without parameters, as one that only loaded results
        if ranges is not None:
            session.descriptors_has_range = ranges
        for (sampling, arguments) in samplings:
            with pytest.raises(ValueError, match=LACKS_THE_PROBLEM):
                sampling(**arguments)
    session.descriptors_has_range = False
    for (sampling, arguments) in samplings:
        with pytest.raises(KeyError, match=f'{sampling.__name__} method can only be used with range descriptors'):
            sampling(**arguments)
    assert not hasattr(session, 'parameters_values_df')
    session.descriptors_has_range = True
    # ... and with it, they draw their plans
    session.problem = _problem()
    _quiet(session.sampling_morris, num_samples=4, seed=1)
    assert len(session.parameters_values_df) == 16


# The comparators of two runs ----------------------------------------------------------------------------------------

def test_the_comparison_of_two_runs_is_not_that_of_their_samplings(tmp_path, study):
    # The plan of a Latin hypercube kept in a CSV file to repeat it, as the documentation advises: the results of
    # the repeat are the same, and do not say the sampling, which the file does not keep
    _quiet(study.sampling_lhs, num_samples=6)
    study.parameters_values_df.to_csv(tmp_path / 'plan.csv', index=False)
    first = _run(study, tmp_path / 'first')
    again = _run(study, tmp_path / 'again', df=pd.read_csv(tmp_path / 'plan.csv', float_precision='round_trip'))
    assert first.attrs['sampling'] == {'method': 'lhs', 'num_samples': 6} and 'sampling' not in again.attrs
    columns = list(BOUNDS) + ['out']
    assert np.array_equal(first[columns].to_numpy(float), again[columns].to_numpy(float))
    for mode in ('strict', 'relaxed'):
        report = main_module.compare_simulation_instances(first, again, equal_mode=mode)
        assert report['equal'] is True and report['attrs']['equal'] is True, mode
    # The comparison of the samplings too is asked for with the keys of the attrs that are not compared
    report = main_module.compare_simulation_instances(first, again, ignore_attr_keys=['idf_backup_path'])
    assert report['equal'] is False and report['attrs']['keys_only_left'] == ['sampling']


# The version of SALib that setup.py asks for ------------------------------------------------------------------------

def _keywords_of_the_calls_to_salib():
    """The keyword arguments that the code of accim gives to each function of SALib, read from its two modules."""
    keywords = {}
    for module in (sampling_module, analysis_module):
        for node in ast.walk(ast.parse(Path(module.__file__).read_text(encoding='utf-8'))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and isinstance(node.func.value, ast.Name) and (node.func.value.id, node.func.attr) in SALIB_CALLS:
                call = (node.func.value.id, node.func.attr)
                keywords.setdefault(call, set()).update(keyword.arg for keyword in node.keywords)
    return keywords


def test_setup_asks_for_the_salib_whose_functions_take_the_arguments_of_accim():
    # setup.py asks for SALib 1.5.2 or later, the oldest SALib with which the tests of the sensitivity analysis pass
    # with NumPy 2 and pandas 3 (run on 2026-12-22: SALib 1.4.8 uses np.NAN and ndarray.ptp, which NumPy 2 has not, and
    # SALib 1.5.0 and 1.5.1 give a list to pandas.unique, which pandas 3 refuses). The functions of SALib take every
    # argument that accim gives them since SALib 1.4.8 (read in the repository of SALib, at its tags v1.4.5 to v1.4.8):
    # SALib.sample.sobol is of SALib 1.4.6, and the argument scaled of SALib.analyze.morris.analyze, of SALib 1.4.8
    install_requires = None
    for node in ast.walk(ast.parse(SETUP_PY.read_text(encoding='utf-8'))):
        if isinstance(node, ast.keyword) and node.arg == 'install_requires':
            install_requires = ast.literal_eval(node.value)
    (salib,) = [requirement for requirement in map(Requirement, install_requires)
                if requirement.name.lower() == 'salib']
    assert str(salib.specifier) == '>=1.5.2' and salib.marker is None
    # The installed SALib is one of those versions ...
    assert salib.specifier.contains(version('SALib'))
    # ... and its functions take the arguments that the code of accim gives them in its four calls, the argument
    # scaled of the analysis of Morris and the seed of the sampler of Sobol among them
    keywords = _keywords_of_the_calls_to_salib()
    assert sorted(keywords) == sorted(SALIB_CALLS)
    assert 'scaled' in keywords[('morris', 'analyze')] and 'seed' in keywords[('sobol_sampler', 'sample')]
    for call, function in SALIB_CALLS.items():
        missing = sorted(keywords[call] - set(inspect.signature(function).parameters))
        assert not missing, (call, missing)
