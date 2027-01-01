"""Tests of the simulations that fail in run_parametric_simulation and run_optimisation.

A simulation that raises an error must not lose the results of the others: its row has empty outputs and the error in
``simulation_error``, a warning counts the failures, and a checkpoint lets a resume simulate only those. Every
simulation failing, or ``stop_at_first_failure=True``, raises an error.
"""
import concurrent.futures
import os
import warnings

import numpy as np
import pandas as pd
import pytest

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation import patches
from accim.parametric_and_optimisation.main import OptimisationSimulation

# After accim, which makes besos importable in the recent versions of Python
from besos.evaluator import AbstractEvaluator
from besos.objectives import MeterReader
from besos.parameters import Parameter, RangeParameter
from besos.problem import Problem

from .test_optimisation_checkpoint_resume import _make_lightweight_optimisation
from .test_parametric_batch_checkpoint import _fake_worker, _make_lightweight_parametric


@pytest.fixture(autouse=True)
def _without_excel(monkeypatch):
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)


def _worker_that_fails(failing, calls=None):
    def worker(*args, **kwargs):
        x = args[10]['x']
        if calls is not None:
            calls.append(x)
        if x in failing:
            raise ValueError(f'EnergyPlus stopped with x={x}')
        return _fake_worker(*args, **kwargs)
    return worker


def _session(xs):
    sim = _make_lightweight_parametric()
    sim.parameters_values_df = pd.DataFrame({'x': xs})
    return sim


# ----------------------------------------------------------------------------------------------- parametric

@pytest.mark.parametrize('batch_size', [None, 2])
def test_a_simulation_that_fails_keeps_the_results_of_the_others(tmp_path, monkeypatch, batch_size):
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker_that_fails({2}))
    sim = _session([1, 2, 3])

    with pytest.warns(UserWarning, match='1 of the 3 simulations failed.*EnergyPlus stopped with x=2'):
        results = sim.run_parametric_simulation(out_dir=str(tmp_path), processes=1, batch_size=batch_size)

    assert results['x'].tolist() == [1, 2, 3]
    np.testing.assert_array_equal(results['energy'], [10.0, np.nan, 30.0])
    assert pd.api.types.is_float_dtype(results['energy'])
    assert results['simulation_error'].isna().tolist() == [True, False, True]
    assert results['simulation_error'][1] == 'ValueError: EnergyPlus stopped with x=2'
    assert sim.simulation_summary['detected_category_columns'] == []


def test_a_resume_simulates_only_the_failed_simulations(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker_that_fails({2}))
    with pytest.warns(UserWarning, match='resume_from_checkpoint=True'):
        _session([1, 2, 3]).run_parametric_simulation(out_dir=str(tmp_path), processes=1)

    calls = []
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker_that_fails(set(), calls))
    results = _session([1, 2, 3]).run_parametric_simulation(
        out_dir=str(tmp_path), processes=1, resume_from_checkpoint=True)

    assert calls == [2]
    assert results['energy'].tolist() == [10.0, 20.0, 30.0]
    assert 'simulation_error' not in results.columns


def test_results_without_failures_have_no_error_column_nor_checkpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker_that_fails(set()))

    results = _session([1, 2]).run_parametric_simulation(out_dir=str(tmp_path), processes=1)

    assert 'simulation_error' not in results.columns
    assert not list(tmp_path.glob('*checkpoint*'))


def test_every_simulation_failing_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker_that_fails({1, 2}))

    with pytest.raises(RuntimeError, match=r'All the simulations \(2\) failed.*x=1') as raised:
        _session([1, 2]).run_parametric_simulation(out_dir=str(tmp_path), processes=1)

    assert isinstance(raised.value.__cause__, ValueError)


def test_stop_at_first_failure_raises_the_error_of_the_simulation(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker_that_fails({2}, calls))

    with pytest.raises(ValueError, match='EnergyPlus stopped with x=2'):
        _session([1, 2, 3]).run_parametric_simulation(out_dir=str(tmp_path), processes=1, stop_at_first_failure=True)

    assert calls == [1, 2]


class _PoolWithoutProcesses:
    """The part of ProcessPoolExecutor that run_parametric_simulation uses, in this process."""

    def __init__(self, max_workers=None, **options):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def shutdown(self, wait=True, cancel_futures=False):
        pass

    def submit(self, function, *args, **kwargs):
        future = concurrent.futures.Future()
        try:
            future.set_result(function(*args, **kwargs))
        except Exception as exc:
            future.set_exception(exc)
        return future


def test_parallel_simulations_that_fail_keep_the_results_of_the_others(tmp_path, monkeypatch):
    monkeypatch.setattr(concurrent.futures, 'ProcessPoolExecutor', _PoolWithoutProcesses)
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker_that_fails({1}))

    with pytest.warns(UserWarning, match='1 of the 3 simulations failed'):
        results = _session([1, 2, 3]).run_parametric_simulation(out_dir=str(tmp_path), processes=2)

    np.testing.assert_array_equal(results['energy'], [np.nan, 20.0, 30.0])

    with pytest.raises(ValueError, match='x=1'):
        _session([1, 2, 3]).run_parametric_simulation(
            out_dir=str(tmp_path), processes=2, stop_at_first_failure=True)


def _the_dead_ones_first(futures):
    """``as_completed`` in its worst order: the simulations whose process died before those that finished (the real one
    gives the simulations that have already finished in any order)."""
    return iter(sorted(futures, key=lambda future: not isinstance(
        future.exception(), concurrent.futures.process.BrokenProcessPool)))


def test_a_process_that_always_dies_loses_only_its_simulation(tmp_path, monkeypatch):
    calls = []

    def worker(*args, **kwargs):
        calls.append(args[10]['x'])
        if args[10]['x'] == 2:
            raise concurrent.futures.process.BrokenProcessPool('a process died')
        return _fake_worker(*args, **kwargs)

    monkeypatch.setattr(concurrent.futures, 'ProcessPoolExecutor', _PoolWithoutProcesses)
    monkeypatch.setattr(main_module, 'as_completed', _the_dead_ones_first)
    monkeypatch.setattr('time.sleep', lambda seconds: None)
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', worker)

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        results = _session([1, 2, 3]).run_parametric_simulation(out_dir=str(tmp_path), processes=2)
    np.testing.assert_array_equal(results['energy'], [10.0, np.nan, 30.0])
    # The simulations that had finished when the pool broke are not repeated
    assert sorted(calls) == [1, 2, 2, 2, 3]

    # Without any result, it is not one simulation that fails but the pool (a script without its main guard)
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', lambda *args, **kwargs: worker(
        *args[:10], {'x': 2}, *args[11:], **kwargs))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        with pytest.raises(concurrent.futures.process.BrokenProcessPool):
            _session([1, 2, 3]).run_parametric_simulation(out_dir=str(tmp_path / 'b'), processes=2)


def test_a_simulation_that_fails_beside_a_process_that_dies_keeps_its_own_error(tmp_path, monkeypatch):
    calls = []

    def worker(*args, **kwargs):
        calls.append(args[10]['x'])
        if args[10]['x'] == 2:
            raise concurrent.futures.process.BrokenProcessPool('a process died')
        return _worker_that_fails({3})(*args, **kwargs)

    monkeypatch.setattr(concurrent.futures, 'ProcessPoolExecutor', _PoolWithoutProcesses)
    monkeypatch.setattr(main_module, 'as_completed', _the_dead_ones_first)
    monkeypatch.setattr('time.sleep', lambda seconds: None)
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', worker)

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        results = _session([1, 2, 3]).run_parametric_simulation(out_dir=str(tmp_path / 'a'), processes=2)
    assert calls.count(3) == 1
    assert results['simulation_error'][2] == 'ValueError: EnergyPlus stopped with x=3'
    assert results['simulation_error'][1].startswith('BrokenProcessPool')

    # and with stop_at_first_failure that error stops the run
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        with pytest.raises(ValueError, match='EnergyPlus stopped with x=3'):
            _session([1, 2, 3]).run_parametric_simulation(
                out_dir=str(tmp_path / 'b'), processes=2, stop_at_first_failure=True)


def test_a_pool_that_breaks_while_it_is_given_the_simulations_keeps_those_that_finished(tmp_path, monkeypatch):
    calls = []

    def worker(*args, **kwargs):
        calls.append(args[10]['x'])
        return _fake_worker(*args, **kwargs)

    class Pool(_PoolWithoutProcesses):
        broken = 0

        def submit(self, function, *args, **kwargs):
            if args[10]['x'] == 2 and Pool.broken == 0:
                Pool.broken += 1
                raise concurrent.futures.process.BrokenProcessPool('a process died')
            return super().submit(function, *args, **kwargs)

    monkeypatch.setattr(concurrent.futures, 'ProcessPoolExecutor', Pool)
    monkeypatch.setattr('time.sleep', lambda seconds: None)
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', worker)

    with pytest.warns(UserWarning, match=r'Retrying the 2 pending task'):
        results = _session([1, 2, 3]).run_parametric_simulation(out_dir=str(tmp_path), processes=2)
    assert results['energy'].tolist() == [10.0, 20.0, 30.0] and sorted(calls) == [1, 2, 3]


def test_the_hourly_tables_leave_the_failed_simulations_out(tmp_path):
    csv = tmp_path / 'ok' / 'eplusout.csv'
    csv.parent.mkdir()
    pd.DataFrame({'Date/Time': [f' 03/01  {h:02d}:00:00' for h in range(1, 25)],
                  'Heating:Electricity [J](Hourly)': np.arange(24.0)}).to_csv(csv, index=False)
    sim = _session([1, 2])
    sim.outputs_param_simulation = pd.DataFrame({
        'x': [1, 2], 'epw': 'Test', 'idf': 'a', 'energy': [np.nan, 1.0],
        'output_dir': [np.nan, str(csv.parent)], 'simulation_error': ['ValueError: stopped', np.nan]})

    with warnings.catch_warnings():
        warnings.simplefilter('error')
        hourly = sim.get_hourly_df(skip_confirmation=True, start_date=None)

    assert hourly['x'].unique().tolist() == [2] and len(hourly) == 24
    assert hourly['datetime'].iloc[0].month == 3


def test_the_sensitivity_analysis_refuses_results_with_failed_simulations(monkeypatch):
    sim = _session([1])
    sim.last_run_type = 'parametric'
    sim.outputs_param_simulation = pd.DataFrame({
        'x': [0.0, 1.0], 'energy': [np.nan, 1.0], 'simulation_error': ['ValueError: stopped', None]})
    monkeypatch.setattr(sim, '_get_salib_problem',
                        lambda: {'num_vars': 1, 'names': ['x'], 'bounds': [[0, 1]]}, raising=False)

    with pytest.raises(ValueError, match='1 of the 2 simulations failed.*first one: ValueError: stopped.*fail again'):
        sim.run_sensitivity_analysis(method='morris')


# ----------------------------------------------------------------------------------------------- optimisation

class _Evaluator(AbstractEvaluator):
    """An evaluator of a function: the objective is x, and the x greater than ``limit`` fail."""

    def __init__(self, problem, out_dir, limit):
        super().__init__(problem)
        self.out_dir = os.path.join(str(out_dir), 'BESOS_Output')
        self.limit = limit
        self.count = 0
        self._building = None

    def eval_single(self, values, keep_dirs=False, **kwargs):
        (x,) = values
        if x > self.limit:
            raise ValueError(f'EnergyPlus stopped with x={x:.3f}')
        self.count += 1
        folder = self.out_dir if not keep_dirs else os.path.join(self.out_dir, f'run{self.count}')
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, 'eplusout.csv'), 'w', encoding='utf-8') as file:
            file.write('result')
        results = (x,) + ((x,) if self.problem.num_constraints else ())
        if self.problem.add_outputs_list is not None:
            self.problem.add_outputs_list.append([x, 100 * x])
        from pathlib import Path
        return results + ((Path(folder),) if keep_dirs else ())


def _optimisation(monkeypatch, limits, constraints=False, minimize=True, add_outputs=None):
    problem = Problem([Parameter(value_descriptors=RangeParameter(0.0, 1.0, name='x'))], ['obj'],
                      ['g'] if constraints else None, add_outputs, constraint_bounds=['<=0.9'] if constraints else None,
                      minimize_outputs=[minimize])
    monkeypatch.setattr(OptimisationSimulation, 'set_evaluator', lambda self, epw, out_dir, building=None:
                        _Evaluator(problem, out_dir, limits[epw]))
    sim = _make_lightweight_optimisation(epws=list(limits))
    sim.problem = problem
    return sim


def _run(sim, tmp_path, **kwargs):
    import random
    random.seed(1)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        results = sim.run_optimisation(out_dir=str(tmp_path), evaluations=12, population_size=4, show_progress=False,
                                       **kwargs)
    return results, [str(w.message) for w in caught]


@pytest.mark.parametrize('constraints', [False, True])
@pytest.mark.parametrize('minimize', [True, False])
@pytest.mark.parametrize('keep_sim_files', ['all', 'non-dominated', 'none'])
def test_an_optimisation_goes_on_after_a_simulation_that_fails(tmp_path, monkeypatch, constraints, minimize,
                                                              keep_sim_files):
    sim = _optimisation(monkeypatch, {'A.epw': 0.5}, constraints, minimize)

    results, messages = _run(sim, tmp_path, keep_sim_files=keep_sim_files)

    failed = results['simulation_error'].notna()
    assert 0 < failed.sum() < len(results)
    assert (results['x'] > 0.5).equals(failed)
    assert results.loc[failed, 'obj'].isna().all() and not results.loc[failed, 'pareto-optimal'].any()
    assert results.loc[~failed, 'obj'].tolist() == results.loc[~failed, 'x'].tolist()
    best = results.loc[results['pareto-optimal'], 'x']
    assert best.iloc[0] == (results.loc[~failed, 'x'].min() if minimize else results.loc[~failed, 'x'].max())
    assert any(f'{failed.sum()} of the {len(results)} simulations failed' in message for message in messages)


def test_a_case_without_any_result_does_not_lose_the_other_cases(tmp_path, monkeypatch):
    sim = _optimisation(monkeypatch, {'A.epw': 2.0, 'B.epw': -1.0})

    results, _ = _run(sim, tmp_path, checkpoint_every_case=True)

    assert results.groupby('epw')['obj'].count().loc['A'] > 0
    assert results.loc[results['epw'] == 'B', 'simulation_error'].notna().all()
    # A resume runs the case without results again, and only it
    checkpoint = pd.read_pickle(tmp_path / 'outputs_optimisation_checkpoint_latest.pkl')
    assert [case['epw'] for case in checkpoint['cases'].values()] == ['A']


def test_an_optimisation_whose_simulations_all_fail_is_an_error(tmp_path, monkeypatch):
    sim = _optimisation(monkeypatch, {'A.epw': -1.0})

    with pytest.raises(RuntimeError, match='All the simulations .* failed.*EnergyPlus stopped') as raised:
        _run(sim, tmp_path)
    assert isinstance(raised.value.__cause__, ValueError)

    with pytest.raises(ValueError, match='EnergyPlus stopped'):
        _run(sim, tmp_path, stop_at_first_failure=True)


def test_the_candidates_that_fail_do_not_meet_the_constraints():
    problem = Problem(1, 2, 3, minimize_outputs=[True, False], constraint_bounds=['<=5', '>=5', '==5'])

    results = patches._results_of_a_failure(problem)

    from platypus import Constraint
    assert results[:2] == (1e30, -1e30)
    assert all(Constraint(bound)(value) > 0 for bound, value in zip(problem.constraint_bounds, results[2:]))


def test_an_evaluation_from_the_cache_of_besos_keeps_its_additional_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(patches, '_ensure_run_energyplus_copies_in_idf', lambda: None)
    monkeypatch.setattr(patches, '_ensure_run_building_writes_all_digits', lambda: None)
    problem = Problem([Parameter(value_descriptors=RangeParameter(0.0, 1.0, name='x'))], ['obj'],
                      add_outputs=[MeterReader('Cooling:Electricity', name='extra')])
    problem.pre_optimisation()
    evaluator = _Evaluator(problem, tmp_path, limit=2.0)

    for x in (0.25, 0.5, 0.25):
        patches._patched_eval_func(evaluator, [x])

    assert [record['add_outputs_values'] for record in evaluator._optimisation_eval_records] == [
        (25.0,), (50.0,), (25.0,)]


# --------------------------------------------------------------------------------- the folders of the simulations

def test_an_optimisation_without_simulation_files_deletes_only_its_own(tmp_path, monkeypatch):
    earlier = tmp_path / 'BESOS_Output_1' / 'run1'
    earlier.mkdir(parents=True)
    (earlier / 'eplusout.csv').write_text('result', encoding='utf-8')
    own_folder = tmp_path / f'BESOS_Output_{os.getpid()}'
    own_folder.mkdir()
    (own_folder / 'kept.txt').write_text('of an earlier run', encoding='utf-8')
    log = tmp_path / 'optim_eval_log_other_Z_1_1.jsonl'
    log.write_text('{}', encoding='utf-8')

    _run(_optimisation(monkeypatch, {'A.epw': 2.0}), tmp_path, keep_sim_files='none')

    assert (earlier / 'eplusout.csv').exists() and log.exists()
    assert [path.name for path in own_folder.iterdir()] == ['kept.txt']
    assert [path.name for path in tmp_path.glob('*.jsonl')] == [log.name]


def test_the_folders_of_the_dominated_solutions_are_deleted_with_one_process(tmp_path, monkeypatch):
    results, _ = _run(_optimisation(monkeypatch, {'A.epw': 2.0}), tmp_path, keep_sim_files='non-dominated')

    assert not results['pareto-optimal'].all()
    folders = {str(path) for path in tmp_path.glob('BESOS_Output*/run*')}
    assert folders == set(results.loc[results['pareto-optimal'], 'simulation_directory'])


def test_the_additional_outputs_of_the_candidates_that_fail_are_missing_numbers(tmp_path, monkeypatch):
    # One generation, whose failed candidates stay in the final population. Without a record of them, besos inserted a
    # column shorter than its table, and the optimisation ended in a ValueError without results
    sim = _optimisation(monkeypatch, {'A.epw': 0.5}, add_outputs=[MeterReader('Cooling:Electricity', name='extra')])
    import random
    random.seed(1)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        results = sim.run_optimisation(out_dir=str(tmp_path), evaluations=4, population_size=4, show_progress=False,
                                       processes=1)

    failed = results['simulation_error'].notna()
    assert 0 < failed.sum() < len(results) == 4
    # Numbers, so that normalize_outputs converts the column with the others (pd.NA made it one of objects)
    assert pd.api.types.is_float_dtype(results['extra'])
    np.testing.assert_allclose(results['extra'], np.where(failed, np.nan, 100 * results['x']))


def test_a_candidate_that_fails_twice_has_one_record_of_its_additional_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(patches, '_ensure_run_energyplus_copies_in_idf', lambda: None)
    monkeypatch.setattr(patches, '_ensure_run_building_writes_all_digits', lambda: None)
    problem = Problem([Parameter(value_descriptors=RangeParameter(0.0, 1.0, name='x'))], ['obj'],
                      add_outputs=[MeterReader('Cooling:Electricity', name='extra')])
    problem.pre_optimisation()
    evaluator = _Evaluator(problem, tmp_path, limit=0.5)
    evaluator._accim_stop_at_first_failure = False

    # besos keeps the results of an evaluation, not its error, so it simulates the candidate again
    for x in (0.25, 0.75, 0.75):
        patches._patched_eval_func(evaluator, [x])

    table = problem.overwrite_df(pd.DataFrame({'x': [0.75, 0.25], 'obj': [np.nan, 0.25]}))
    np.testing.assert_allclose(table['extra'], [np.nan, 25.0])
