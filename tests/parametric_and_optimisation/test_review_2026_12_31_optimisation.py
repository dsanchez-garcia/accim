"""Tests of what the review of 2026-12-31 of the parametric module found in the optimisations and in the checkpoints:
what stays between two runs, the folders with several processes, and what identifies a study in its checkpoint.

The studies are whole ones, with an evaluator of a function instead of EnergyPlus.
"""
import functools
import glob
import json
import os
import pickle
import random
import re
import subprocess
import time
import types
import warnings
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

import pandas as pd
import platypus
import pytest

import accim.energyplus
import accim.parametric_and_optimisation.main as main_module
import accim.parametric_and_optimisation.optimisation as optimisation_module
from accim.energyplus import find_energyplus
from accim.parametric_and_optimisation import patches
from accim.parametric_and_optimisation.checkpoints import _reads_signature, _value_signature
from accim.parametric_and_optimisation.file_cleanup import epw_label, normalize_sim_file_cleanup_options

# After accim, which makes besos importable in the recent versions of Python
import besos.eplus_funcs
import besos.eppy_funcs as eppy_funcs
from besos.evaluator import AbstractEvaluator
from besos.objectives import MeterReader
from besos.parameters import CategoryParameter, FieldSelector, Parameter, RangeParameter
from besos.problem import Problem

from .test_failed_simulations import _optimisation, _without_excel  # noqa: F401 (a fixture of every test)


class _Evaluator(AbstractEvaluator):
    """An evaluator of a function that names its folders as that of besos, and writes each evaluation in a file."""

    def __init__(self, problem, out_dir, fails_above=2.0, seconds=0.0):
        super().__init__(problem)
        self.out_dir = os.path.join(str(out_dir), 'BESOS_Output')
        self.calls = os.path.join(str(out_dir), 'calls')
        self.fails_above, self.seconds = fails_above, seconds
        self._building = None

    def eval_single(self, values, keep_dirs=False, **kwargs):
        (x,) = values
        os.makedirs(self.calls, exist_ok=True)
        Path(self.calls, f'{time.time_ns()}_{os.getpid()}').write_text(str(x), encoding='utf-8')
        time.sleep(self.seconds)
        if x > self.fails_above:
            raise ValueError(f'EnergyPlus stopped with x={x:.3f}')
        folder = (eppy_funcs.generate_dir(self.out_dir),) if keep_dirs else ()
        for path in folder:
            Path(path, 'eplusout.csv').write_text('result', encoding='utf-8')
        return (x ** 2, (x - 1) ** 2) + folder


def _study(monkeypatch, tmp_path, epws=('A.epw',), **kwargs):
    sim = _optimisation(monkeypatch, dict.fromkeys(epws, 2.0))
    sim.problem = Problem([Parameter(value_descriptors=RangeParameter(-1.0, 2.0, name='x'))], ['f1', 'f2'])
    monkeypatch.setattr(main_module.OptimisationSimulation, 'set_evaluator', lambda self, epw, out_dir, building=None:
                        _Evaluator(self.problem, out_dir, **kwargs))
    return sim


def _run(sim, tmp_path, evaluations=20, population_size=10, seed=1, **kwargs):
    random.seed(seed)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        results = sim.run_optimisation(out_dir=str(tmp_path), evaluations=evaluations, population_size=population_size,
                                       show_progress=False, **kwargs)
    return results, [str(w.message) for w in caught]


def _with_one_and_two_processes(monkeypatch, tmp_path, fails_above=2.0, **kwargs):
    """The tables of an optimisation with a parameter of seven options and two weather files, and what each one
    simulated."""
    (tables, simulated) = ([], [])
    for processes in (1, 2):
        folder = tmp_path / str(processes)
        sim = _study(monkeypatch, folder, epws=('A.epw', 'B.epw'), fails_above=fails_above)
        options = CategoryParameter([-1.0, -0.5, 0.0, 0.25, 0.5, 1.0, 2.0], name='x')
        sim.problem = Problem([Parameter(value_descriptors=options)], ['f1', 'f2'])
        table, _ = _run(sim, folder, evaluations=40, population_size=8, processes=processes, **kwargs)
        tables.append(table)
        simulated.append(sorted(float(path.read_text()) for path in (folder / 'calls').iterdir()))
    columns = ['x', 'f1', 'f2', 'epw', 'pareto-optimal']
    pd.testing.assert_frame_equal(tables[0][columns], tables[1][columns])
    return tables, simulated


# --------------------------------------------------------------------------------- what a run leaves for the next one

def test_a_seed_gives_the_same_candidates_whatever_happens_to_their_folders(tmp_path, monkeypatch):
    # besos drew the names of the folders with the random numbers of the algorithm: the folders that were not kept, or
    # that other processes named, changed the candidates of the second generation
    candidates = {}
    for keep_sim_files, processes in (('all', 1), ('none', 1), ('all', 2)):
        folder = tmp_path / f'{keep_sim_files}_{processes}'
        results, _ = _run(_study(monkeypatch, folder), folder, keep_sim_files=keep_sim_files, processes=processes)
        candidates[keep_sim_files, processes] = results['x'].tolist()
    assert len(candidates['all', 1]) == 20
    assert candidates['none', 1] == candidates['all', 1] == candidates['all', 2]
    # And their names are not those of the seed
    names = []
    for _ in range(2):
        random.seed(1)
        names.append(os.path.basename(eppy_funcs.generate_dir(str(tmp_path / 'folders'))))
        assert random.random() == pytest.approx(0.13436424411240122)
    assert names[0] != names[1]


@pytest.mark.parametrize('keep_sim_files', ['all', 'non-dominated', 'none'])
def test_a_repeated_candidate_is_simulated_once_with_several_processes(tmp_path, monkeypatch, keep_sim_files):
    # As with one process, in which the evaluator of besos remembers its results. The processes simulated them again:
    # 40 evaluations of 7 candidates
    (tables, simulated) = _with_one_and_two_processes(monkeypatch, tmp_path, keep_sim_files=keep_sim_files,
                                                      keep_sim_files_batch_size=4)
    assert len(tables[0]) == 80 and simulated[0] == simulated[1]
    # Each candidate once in each case, and its folder is that of all its rows
    assert len(simulated[1]) == len(tables[1].drop_duplicates(['epw', 'x'])) < 15
    for table in tables:
        kept = table[{'all': table['f1'] >= 0, 'non-dominated': table['pareto-optimal'], 'none': table['f1'] < 0}[
            keep_sim_files]]
        assert table['simulation_directory'].notna().tolist() == table.index.isin(kept.index).tolist()
        assert (kept.groupby(['epw', 'x'], observed=True)['simulation_directory'].nunique() == 1).all()
        assert all(os.path.isfile(os.path.join(path, 'eplusout.csv')) for path in kept['simulation_directory'])


def test_a_repeated_candidate_that_failed_is_simulated_again(tmp_path, monkeypatch):
    # With one process it was so, and it may be right the second time
    (tables, simulated) = _with_one_and_two_processes(monkeypatch, tmp_path, fails_above=0.8)
    assert simulated[0] == simulated[1]
    assert simulated[1].count(2.0) == (tables[1]['x'].astype(float) == 2.0).sum() > 2
    assert tables[1]['simulation_error'].notna().tolist() == (tables[1]['x'].astype(float) > 0.8).tolist()
    assert simulated[1].count(0.0) == 2


def test_the_processes_that_do_not_start_leave_besos_as_it_was(tmp_path, monkeypatch):
    # Windows does not take more than 61: the method of besos that accim replaces while it optimises stayed replaced
    def pool(processes):
        raise ValueError('max_workers must be <= 61')

    monkeypatch.setattr(optimisation_module, 'SimulationPool', pool)
    original = AbstractEvaluator.to_platypus
    with pytest.raises(ValueError, match='max_workers'):
        _run(_study(monkeypatch, tmp_path), tmp_path, processes=100)
    assert AbstractEvaluator.to_platypus is original


def test_run_energyplus_of_besos_keeps_its_arguments_after_a_study(tmp_path, monkeypatch):
    # The second one is the folder of the results: the one of accim took it for the weather file, and gave besos an
    # argument that it does not have
    import inspect
    import besos.eplus_funcs as eplus_funcs

    calls = []

    def run_energyplus(building_path, out_dir=None, epw=None, err_dir=None, **kwargs):
        calls.append((building_path, out_dir, epw, err_dir, kwargs))

    monkeypatch.setattr(eplus_funcs, 'run_energyplus', run_energyplus)
    monkeypatch.setattr(eplus_funcs, '_accim_copy_in_idf_patched', False, raising=False)
    monkeypatch.setattr(eplus_funcs, '_accim_setpoint_hooks_patched', True, raising=False)
    patches._ensure_run_energyplus_copies_in_idf()
    assert inspect.signature(eplus_funcs.run_energyplus) == inspect.signature(run_energyplus)
    model = tmp_path / 'model.idf'
    model.write_text('Version,25.1;\n', encoding='utf-8')
    eplus_funcs.run_energyplus(str(model), str(tmp_path / 'one'), 'site.epw', 'errors', version='25.1')
    eplus_funcs.run_energyplus(str(model), epw='site.epw', out_dir=str(tmp_path / 'two'))
    eplus_funcs.run_energyplus(str(model))
    assert calls == [(str(model), str(tmp_path / 'one'), 'site.epw', 'errors', {'version': '25.1'}),
                     (str(model), str(tmp_path / 'two'), 'site.epw', None, {}), (str(model), None, None, None, {})]
    assert (tmp_path / 'one' / 'in.idf').exists() and (tmp_path / 'two' / 'in.idf').exists()


# --------------------------------------------------------------------------------- several processes

def test_the_folders_of_the_dominated_solutions_are_deleted_while_several_processes_run(tmp_path, monkeypatch):
    # They were all there until the end of the optimisation: no process has the evaluations of the others
    left = []
    remove = patches.remove_dominated_folders

    def spy(problem, records):
        remove(problem, records)
        left.append((len(records), len(glob.glob(str(tmp_path / 'BESOS_Output*' / '*')))))

    monkeypatch.setattr(patches, 'remove_dominated_folders', spy)
    results, _ = _run(_study(monkeypatch, tmp_path, fails_above=1.5), tmp_path, evaluations=30, processes=2,
                      keep_sim_files='non-dominated', keep_sim_files_batch_size=15)
    assert 0 < results['simulation_error'].notna().sum() < 10
    # With 20 evaluations: the 10 of the first generation are fewer than the batch
    [(evaluations, folders)] = left
    assert evaluations == 20 and folders < 15
    kept = {os.path.basename(path) for path in glob.glob(str(tmp_path / 'BESOS_Output*' / '*'))}
    assert kept == {os.path.basename(path) for path in
                    results.loc[results['pareto-optimal'], 'simulation_directory']}
    assert 0 < len(kept) < len(results)


def test_the_evaluations_of_the_processes_are_read_once(tmp_path, monkeypatch):
    # All of them were read again after each generation: with hourly outputs, hundreds of MB
    read, compared = [], []
    monkeypatch.setattr(patches, 'json',
                        types.SimpleNamespace(loads=lambda line: read.append(line) or json.loads(line)))
    monkeypatch.setattr(patches, 'remove_dominated_folders', lambda problem, records: compared.append(
        [record['sim_dir'] for record in records]))
    lines = [json.dumps({'results': [n, -n], 'sim_dir': str(n), 'add_outputs_values': [[0.0] * 5]}) + '\n'
             for n in range(6)]
    (first, second) = (tmp_path / 'log_1.jsonl', tmp_path / 'log_2.jsonl')
    folders = patches.FoldersOfDominated(None, str(tmp_path / 'log'), batch_size=2)
    folders()  # No process has written anything yet
    first.write_text(''.join(lines[:2]), encoding='utf-8')
    folders()
    second.write_text(lines[2], encoding='utf-8')
    folders()  # Fewer new ones than the batch
    with open(first, 'a', encoding='utf-8') as file:
        file.write(lines[3] + lines[4][:10])  # A process is writing the last one
    folders()
    with open(first, 'a', encoding='utf-8') as file:
        file.write(lines[4][10:] + lines[5])
    folders()
    assert compared == [['0', '1'], ['0', '1', '2', '3'], ['0', '1', '2', '3', '4', '5']]
    assert len(read) == 6 and set(folders.records[0]) == {'results', 'sim_dir'}


@pytest.mark.parametrize('keep_sim_files', ['all', 'non-dominated', 'none'])
def test_the_empty_folder_of_besos_does_not_stay(tmp_path, monkeypatch, keep_sim_files):
    # besos makes it with its evaluator, and accim simulates in one for each process
    class _WithFolder(_Evaluator):
        def __init__(self, problem, out_dir):
            super().__init__(problem, out_dir)
            os.makedirs(self.out_dir, exist_ok=True)

    def folders(out_dir):
        sim = _study(monkeypatch, out_dir)
        monkeypatch.setattr(main_module.OptimisationSimulation, 'set_evaluator',
                            lambda self, epw, out_dir, building=None: _WithFolder(self.problem, out_dir))
        _run(sim, out_dir, keep_sim_files=keep_sim_files)
        return {path.name.replace(str(os.getpid()), 'pid') for path in out_dir.glob('BESOS_Output*')}

    own = set() if keep_sim_files == 'none' else {'BESOS_Output_pid'}
    assert folders(tmp_path / 'new') == own
    # That of another session stays
    (tmp_path / 'old' / 'BESOS_Output').mkdir(parents=True)
    assert folders(tmp_path / 'old') == own | {'BESOS_Output'}


@pytest.mark.parametrize('of_the_session', [True, False])
def test_the_error_of_a_process_that_dies(tmp_path, monkeypatch, of_the_session):
    # It was that of the pool, which does not say anything of a function of a notebook, the usual cause
    def _dies(*_args, **_kwargs):
        raise BrokenProcessPool('A process in the process pool was terminated abruptly')

    sim = _study(monkeypatch, tmp_path)
    monkeypatch.setattr(main_module.optimizer, 'NSGAII', _dies)
    told = 'The functions or classes of some outputs (peak) are defined in a notebook. ' if of_the_session else ''
    monkeypatch.setattr(optimisation_module, '_tell_what_is_of_the_session', lambda specs: told)
    with pytest.raises(BrokenProcessPool, match='some outputs .peak. are defined in a notebook'
                       if of_the_session else 'It may be the lack of memory') as raised:
        _run(sim, tmp_path, processes=2)
    assert 'With checkpoint_every_case=True, the cases that finish are not lost' in str(raised.value)


def test_the_first_failure_cancels_the_simulations_that_wait_for_a_process(tmp_path, monkeypatch):
    # The whole generation ran before the error
    sim = _study(monkeypatch, tmp_path, fails_above=-2.0, seconds=0.3)
    with pytest.raises(ValueError, match='EnergyPlus stopped'):
        _run(sim, tmp_path, evaluations=40, population_size=40, processes=2, stop_at_first_failure=True)
    assert 0 < len(os.listdir(tmp_path / 'calls')) < 40


def test_without_simulation_files_the_folders_of_another_session_stay(tmp_path, monkeypatch):
    # Whatever appeared in out_dir while the optimisation ran was deleted
    other = tmp_path / 'BESOS_Output_99999999' / 'run'
    evaluate = _Evaluator.eval_single

    def of_both(self, values, **kwargs):
        other.mkdir(parents=True, exist_ok=True)
        own = Path(f'{self.out_dir}')
        own.mkdir(parents=True, exist_ok=True)
        assert own.name == f'BESOS_Output_{os.getpid()}'
        return evaluate(self, values, **kwargs)

    monkeypatch.setattr(_Evaluator, 'eval_single', of_both)
    _run(_study(monkeypatch, tmp_path), tmp_path, keep_sim_files='none')
    assert other.exists() and [path.name for path in tmp_path.glob('BESOS_Output*')] == ['BESOS_Output_99999999']
    assert not list(tmp_path.glob('*.jsonl'))


# --------------------------------------------------------------------------------- the weather files

def test_the_name_of_a_weather_file_ends_at_its_extension(tmp_path, monkeypatch):
    assert [epw_label(name) for name in ('Seville.epw', 'my.epws/A.epw', 'A.epw.epw', 'none')] == [
        'Seville', 'my.epws/A', 'A.epw', 'none']
    # All the files of that folder had one name: the second one was not optimised
    results, _ = _run(_study(monkeypatch, tmp_path, epws=('my.epws/A.epw', 'my.epws/B.epw')), tmp_path)
    assert results['epw'].value_counts().to_dict() == {'my.epws/A': 20, 'my.epws/B': 20}


# --------------------------------------------------------------------------------- the files that are kept

@pytest.mark.parametrize('token', ['*', '*.*', '.*'])
def test_every_file_is_not_an_extension(token):
    # No file has it, so 'keep' deleted them all
    with pytest.raises(ValueError, match='which is every file'):
        normalize_sim_file_cleanup_options([token], 'keep')


@pytest.mark.parametrize('policy, left', [('keep', {'a.tar.gz', 'b.TAR.GZ'}), ('delete', {'c.gz', 'd.csv'})])
def test_the_extensions_of_several_parts(tmp_path, policy, left):
    for name in ('a.tar.gz', 'b.TAR.GZ', 'c.gz', 'd.csv'):
        (tmp_path / name).write_text('x', encoding='utf-8')
    patches.prune_simulation_output_files(sim_dir=str(tmp_path), sim_files_extensions=('.tar.gz',),
                                          sim_files_policy=policy)
    assert set(os.listdir(tmp_path)) == left


# --------------------------------------------------------------------------------- the resume of an optimisation

def test_the_checkpoint_of_another_study_is_kept(tmp_path, monkeypatch):
    # The new one took its place, and the first study could not be resumed
    path = tmp_path / 'outputs_optimisation_checkpoint_latest.pkl'
    _run(_study(monkeypatch, tmp_path), tmp_path, checkpoint_every_case=True)
    first = path.read_bytes()
    results, messages = _run(_study(monkeypatch, tmp_path), tmp_path, evaluations=30, resume_from_checkpoint=True)
    assert len(results) == 30
    [message] = [message for message in messages if 'Checkpoint found' in message]
    [kept] = [name for name in glob.glob(str(tmp_path / '*checkpoint*.pkl')) if name != str(path)]
    assert Path(kept).read_bytes() == first and kept in message and os.path.exists(f'{kept}.meta.json')
    # Each one is resumed with its own
    for evaluations, checkpoint in ((30, True), (20, kept)):
        calls = len(os.listdir(tmp_path / 'calls'))
        results, messages = _run(_study(monkeypatch, tmp_path), tmp_path, evaluations=evaluations,
                                 resume_from_checkpoint=checkpoint)
        assert len(results) == evaluations and len(os.listdir(tmp_path / 'calls')) == calls
        assert not [message for message in messages if 'heckpoint' in message]


def test_a_resume_with_fewer_weather_files_keeps_the_cases_of_the_others(tmp_path, monkeypatch):
    def simulated(*epws, **kwargs):
        calls = len(os.listdir(tmp_path / 'calls')) if (tmp_path / 'calls').exists() else 0
        results, _ = _run(_study(monkeypatch, tmp_path, epws=epws), tmp_path, **kwargs)
        assert sorted(results['epw'].unique()) == [epw_label(epw) for epw in epws]
        return len(os.listdir(tmp_path / 'calls')) - calls

    assert simulated('A.epw', 'B.epw', checkpoint_every_case=True) == 40
    assert simulated('A.epw', resume_from_checkpoint=True) == 0
    assert simulated('A.epw', 'B.epw', resume_from_checkpoint=True) == 0
    assert simulated('A.epw', 'C.epw', resume_from_checkpoint=True, checkpoint_every_case=True) == 20
    assert simulated('A.epw', 'B.epw', 'C.epw', resume_from_checkpoint=True) == 0


def test_the_pareto_groups_and_the_rows_that_are_kept_do_not_simulate_again(tmp_path, monkeypatch):
    # They are only applied to the results of the cases
    _run(_study(monkeypatch, tmp_path), tmp_path, checkpoint_every_case=True)
    results, _ = _run(_study(monkeypatch, tmp_path), tmp_path, resume_from_checkpoint=True, keep_df='non-dominated',
                      pareto_separate_by_epw=False)
    assert len(os.listdir(tmp_path / 'calls')) == 20 and results['pareto-optimal'].all()


# --------------------------------------------------------------------------------- what identifies a function

def _signature(value):
    return json.dumps(_value_signature(value), sort_keys=True)


def _module(text):
    """A module of the user with this code, as another session would import it."""
    module = types.ModuleType('of_the_user')
    exec(compile(text, 'of_the_user.py', 'exec'), module.__dict__)
    return module


FUNCTION = '''
LIMIT = 25
def above(values):
    return max(value for value in values if value in {'a', 'b', 25})
def hours(values, factor=1):
    return sum(value > LIMIT for value in values) * factor + above(values)
'''


def test_the_signature_of_a_function_has_its_code():
    # With its name alone, two lambdas of a module, two partials and a function that has changed were the same one
    signature = _signature(_module(FUNCTION).hours)
    assert signature == _signature(_module(FUNCTION).hours) and '0x' not in signature
    for old, new in (('LIMIT = 25', 'LIMIT = 26'), ('value > LIMIT', 'value >= LIMIT'), ('factor=1', 'factor=2'),
                     ("'b', 25}", "'b', 26}")):
        assert old in FUNCTION and _signature(_module(FUNCTION.replace(old, new)).hours) != signature, new
    first, second = (lambda values: sum(values)), (lambda values: max(values))
    assert _signature(first) != _signature(second)
    partials = [functools.partial(first, factor=factor) for factor in (1, 1, 2)]
    assert _signature(partials[0]) == _signature(partials[1]) != _signature(partials[2])

    def above(limit):
        return lambda values: sum(value > limit for value in values)

    assert _signature(above(1)) == _signature(above(1)) != _signature(above(2))
    # Those of accim and of the packages that it uses, by their names
    assert _value_signature(epw_label) == 'accim.parametric_and_optimisation.file_cleanup:epw_label'
    assert _value_signature(max) == 'builtins:max'


def test_the_signature_of_an_object_has_its_attributes_and_not_its_address():
    # The operators of algorithm_options: with their addresses, the study was never resumed
    operators = [platypus.GAOperator(platypus.SBX(probability), platypus.PM()) for probability in (0.9, 0.9, 1.0)]
    assert _signature(operators[0]) == _signature(operators[1]) != _signature(operators[2])
    assert '0x' not in _signature(operators[0])
    itself = {'a': 1}
    itself['itself'] = itself
    assert _value_signature(itself) == {'a': 1, 'itself': 'builtins:dict'}


def test_an_optimisation_is_resumed_with_the_same_operators(tmp_path, monkeypatch):
    def simulated(probability, **kwargs):
        calls = len(os.listdir(tmp_path / 'calls')) if (tmp_path / 'calls').exists() else 0
        operator = platypus.GAOperator(platypus.SBX(probability), platypus.PM())
        _run(_study(monkeypatch, tmp_path), tmp_path, algorithm_options={'variator': operator}, **kwargs)
        return len(os.listdir(tmp_path / 'calls')) - calls

    assert simulated(0.9, checkpoint_every_case=True) == 20
    assert simulated(0.9, resume_from_checkpoint=True) == 0
    assert simulated(0.5, resume_from_checkpoint=True) == 20


def test_the_signature_of_what_a_parametric_study_reads_and_writes():
    # The tasks of a parametric checkpoint had the names of the outputs only: those of another function, another meter
    # or another field with the same names gave their old results
    def signature(func=sum, meter='Electricity:HVAC', field='Thickness', values=(0.1, 0.2)):
        problem = Problem([Parameter(selector=FieldSelector('Material', 'Wall', field),
                                     value_descriptors=RangeParameter(*values, name='x'))],
                          [MeterReader(meter, func=func, name='energy')])
        return json.dumps(_reads_signature(problem), sort_keys=True)

    assert signature() == signature() and '0x' not in signature()
    others = {signature(func=lambda data: data.sum()), signature(func=lambda data: data.max()),
              signature(meter='Gas:HVAC'), signature(field='Conductivity')}
    assert len(others | {signature()}) == 5
    # Other values are other tasks, and the ones that both studies have are the same
    assert signature(values=(0.1, 0.3)) == signature()
    assert _reads_signature(None) == {}


class _OwnReader(MeterReader):
    def __call__(self, results):
        return 2 * super().__call__(results)


def test_the_signature_of_a_reader_of_the_user_has_its_class():
    signatures = [json.dumps(main_module._reader_signature(cls('Electricity:HVAC', name='energy')), sort_keys=True)
                  for cls in (MeterReader, _OwnReader, _OwnReader)]
    assert signatures[0] != signatures[1] == signatures[2]


# --------------------------------------------------------------------------------- the merge

def _front(table):
    values = table[['f1', 'f2']].astype(float).to_numpy()
    return [not any((other <= row).all() and (other < row).any() for other in values) for row in values]


@pytest.mark.parametrize('loaded', [False, True])
def test_the_merge_of_two_optimisations_finds_the_optimal_candidates_of_both(tmp_path, monkeypatch, capsys, loaded):
    # Each session kept its own ones, so a candidate that one of the other session dominated stayed as optimal
    sessions = []
    for seed in (1, 2):
        sim = _study(monkeypatch, tmp_path / str(seed))
        _run(sim, tmp_path / str(seed), seed=seed)
        if loaded:
            [results] = [path for path in (tmp_path / str(seed)).glob('outputs_optimisation_*.pkl')]
            sim = main_module.OptimisationSimulation(buildings=None, epws=['A.epw'], parameters_type=None,
                                                     bypass_add_accis=True)
            sim.load_outputs_optimisation(pickle_path=str(results))
        sessions.append(sim)
    own = sum(int(session.outputs_optimisation['pareto-optimal'].sum()) for session in sessions)
    capsys.readouterr()
    merged = sessions[0].merge(sessions[1])
    table = merged.outputs_optimisation
    assert len(table) == sum(len(session.outputs_optimisation) for session in sessions)
    assert table['pareto-optimal'].tolist() == _front(table)
    assert table['pareto-optimal'].sum() < own
    assert f'now {len(table)} evaluations of optimisations' in capsys.readouterr().out
    # The sessions stay as they were
    assert own == sum(int(session.outputs_optimisation['pareto-optimal'].sum()) for session in sessions)


def test_the_merge_of_two_optimisations_with_other_objectives(tmp_path, monkeypatch):
    first, second = _study(monkeypatch, tmp_path / '1'), _study(monkeypatch, tmp_path / '2')
    _run(first, tmp_path / '1')
    _run(second, tmp_path / '2')
    second.outputs_optimisation = second.outputs_optimisation.rename(columns={'f2': 'g'})
    second.outputs_optimisation.attrs['outputs_names'] = ['f1', 'g']
    with pytest.warns(UserWarning, match="'pareto-optimal' is still that of each session"):
        merged = first.merge(second)
    assert merged.outputs_optimisation['pareto-optimal'].tolist() == (
        first.outputs_optimisation['pareto-optimal'].tolist() + second.outputs_optimisation['pareto-optimal'].tolist())


# --------------------------------------------------------------------------------- the simulations of BESOS

def _refuses(errors):
    """run_energyplus of besos when EnergyPlus fails, with that .err file."""
    def run_energyplus(building_path, out_dir=None, err_dir=None, **_others):
        assert err_dir is None  # accim copies the folder: another process could be doing it
        if errors is not None:
            (Path(out_dir) / 'eplusout.err').write_text(errors)
        raise subprocess.CalledProcessError(1, ['energyplus.exe', building_path])
    return run_energyplus


SEVERE = """Program Version,EnergyPlus, Version 25.1.0
   ** Warning ** something without importance
   ** Severe  ** <root>[Lights][Lights 1] - Value "-5" is less than the minimum
   **  Fatal  ** Errors occurred on processing input file
"""


def test_the_error_of_a_simulation_is_that_of_energyplus(tmp_path):
    # It had the command only, with a folder that no longer existed
    out_dir, err_dir = tmp_path / 'out', tmp_path / 'errors'
    out_dir.mkdir()
    with pytest.raises(subprocess.CalledProcessError) as raised:
        patches._in_its_own_folder(_refuses(SEVERE))('in.idf', out_dir=str(out_dir), err_dir=str(err_dir))
    error = pickle.loads(pickle.dumps(raised.value))  # as the processes of a study send it
    for text in (str(raised.value), str(error)):
        assert text == ('EnergyPlus ended with exit code 1. The first errors of its .err file: ** Severe ** '
                        '<root>[Lights][Lights 1] - Value "-5" is less than the minimum ** Fatal ** Errors occurred on '
                        'processing input file')
    assert (error.returncode, error.cmd) == (1, ['energyplus.exe', 'in.idf'])
    assert (err_dir / 'eplusout.err').read_text() == SEVERE
    # Without an .err file, or without severe errors in it
    for errors in ('   ** Warning ** something\n', None):
        (out_dir / 'eplusout.err').unlink(missing_ok=True)
        with pytest.raises(patches.EnergyPlusFailed, match='wrote no severe error in .*eplusout.err'):
            patches._in_its_own_folder(_refuses(errors))('in.idf', out_dir=str(out_dir), err_dir=None)


def test_the_error_of_a_simulation_while_another_process_writes_in_the_folder_of_errors(tmp_path, monkeypatch):
    out_dir = tmp_path / 'out'
    out_dir.mkdir()

    def _copytree(*_args, **_kwargs):
        raise FileExistsError('another process has just made it')

    monkeypatch.setattr(patches.shutil, 'copytree', _copytree)
    with pytest.raises(patches.EnergyPlusFailed, match='less than the minimum'):
        patches._in_its_own_folder(_refuses(SEVERE))('in.idf', out_dir=str(out_dir), err_dir=str(tmp_path / 'errors'))


def test_the_templates_are_expanded_in_a_folder_of_each_simulation(tmp_path, monkeypatch):
    # EnergyPlus expanded them in the working folder, which all the processes of a study share
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'in.idf').write_text('! a file of the user\n')
    model = tmp_path / 'model.idf'
    model.write_text('Version,25.1;\n')
    ran = []

    def _expand(path, output, version=None, energyplus_dir=None):
        Path(output).write_text(f'! {Path(path).name} expanded by {Path(energyplus_dir).name}\n')
        return Path(output)

    def _run(building_path, **arguments):
        ran.append((Path(building_path), Path(building_path).read_text(), arguments))

    monkeypatch.setattr(accim.energyplus, 'expand_objects', _expand)
    monkeypatch.setattr(besos.eplus_funcs, 'get_ep_path', lambda version, path: ('exe', f'EnergyPlus-{version}'))
    run = patches._in_its_own_folder(_run)
    # By position, as besos accepts them: out_dir, epw, err_dir, schema_file, error_mode, version, ep_path, expand_objects
    run(model, str(tmp_path / 'out'), 'a.epw', None, None, 'Silent', '25.1', None, True, stdout_mode='Silent')
    [(simulated, text, arguments)] = ran
    assert text == '! model.idf expanded by EnergyPlus-25.1\n'
    assert simulated.parent not in (tmp_path, tmp_path / 'out') and not simulated.parent.exists()
    assert (arguments['expand_objects'], arguments['epw'], arguments['version']) == (False, 'a.epw', '25.1')
    # Where EnergyPlus leaves the expanded model
    assert (tmp_path / 'out' / 'eplusout.expidf').read_text() == text
    assert (tmp_path / 'in.idf').read_text() == '! a file of the user\n'
    run(model, out_dir=str(tmp_path / 'out'), epw='a.epw', expand_objects=False)
    assert ran[1][0] == model and ran[1][2]['expand_objects'] is False


@pytest.mark.skipif(find_energyplus('25.1', required=False) is None, reason='EnergyPlus 25.1 is not installed')
def test_simulations_with_templates_at_the_same_time(tmp_path, monkeypatch):
    # With 2 processes, 1 of 30 rows of a study had the results of another one, and 11 failed
    folder = find_energyplus('25.1')
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'in.idf').write_text('! a file of the user\n')
    text = (folder / 'ExampleFiles' / 'HVACTemplate-5ZonePurchAir.idf').read_text(encoding='latin-1')
    # The design days, instead of the year
    text, found = re.subn(r'No, ( *!- Run Simulation for Sizing Periods\n *)Yes,( *!- Run Simulation for Weather)',
                          r'Yes,\1No, \2', text)
    assert found == 1
    epw = next((folder / 'WeatherData').glob('*.epw'))
    run_energyplus = besos.eplus_funcs.run_energyplus
    while hasattr(run_energyplus, '__wrapped__'):  # (without the patches of the tests before this one)
        run_energyplus = run_energyplus.__wrapped__
    run = patches._in_its_own_folder(run_energyplus)

    def _simulate(number):
        model = tmp_path / f'model_{number}' / 'in.idf'
        model.parent.mkdir()
        model.write_text(text.replace('SPACE1-1', f'SPACE{number}-1'), encoding='latin-1')
        run(str(model), out_dir=str(model.parent / 'out'), epw=str(epw), err_dir=None, version='25.1',
            expand_objects=True)
        return {found for name in ('eplusout.expidf', 'eplusout.eio')
                for found in re.findall(r'SPACE(\d+)-1', (model.parent / 'out' / name).read_text('latin-1'), re.I)}

    numbers = [11, 12, 13]
    with ThreadPoolExecutor(len(numbers)) as pool:
        assert list(pool.map(_simulate, numbers)) == [{str(number), '2', '3', '4', '5'} for number in numbers]
    assert (tmp_path / 'in.idf').read_text() == '! a file of the user\n'
