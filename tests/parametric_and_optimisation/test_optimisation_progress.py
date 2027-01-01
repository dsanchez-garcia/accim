"""Tests for the optimisation progress reporting evaluator."""
import copy
import json
from types import SimpleNamespace

import pytest

platypus = pytest.importorskip('platypus')
from platypus.core import EvaluateSolution

from accim.parametric_and_optimisation.optimisation_progress import (
    OptimisationProgressReporter,
    ProgressReportingEvaluator,
    _format_seconds,
    current_evaluation,
)


def _schaffer(x):
    return [x[0] ** 2, (x[0] - 2) ** 2]


def _make_problem():
    problem = platypus.Problem(1, 2)
    problem.types[:] = platypus.Real(-10, 10)
    problem.function = _schaffer
    return problem


def _run(inner, evaluations=20, population_size=10):
    reporter = OptimisationProgressReporter(
        total_cases=1, sims_per_case=20, total_expected_sims=20, processes=1,
    )
    evaluator = ProgressReportingEvaluator(inner=inner, reporter=reporter)
    reporter.start_run('NSGAII', evaluations, population_size)
    reporter.start_case(1, 'model', 'weather')
    algorithm = platypus.NSGAII(_make_problem(), population_size=population_size, evaluator=evaluator)
    algorithm.run(evaluations)
    reporter.end_case()
    return reporter, algorithm


def test_sequential_progress(capsys):
    reporter, algorithm = _run(platypus.MapEvaluator())
    out = capsys.readouterr().out
    assert reporter.total_done == algorithm.nfe == 20
    assert reporter.generation == 2
    assert 'total 20/~20 (100.0%)' in out
    assert all(s.evaluated for s in algorithm.result)


def test_process_pool_progress(capsys):
    inner = platypus.ProcessPoolEvaluator(2)
    try:
        reporter, algorithm = _run(inner)
    finally:
        inner.close()
    out = capsys.readouterr().out
    assert reporter.total_done == algorithm.nfe == 20
    assert 'gen 2 sim 10/10' in out
    assert all(s.evaluated for s in algorithm.result)


class _Job:
    """A job that keeps the number of its evaluation."""

    def run(self):
        self.number = current_evaluation()


@pytest.mark.parametrize('processes', [1, 2])
def test_the_evaluations_are_numbered_as_the_algorithm_asks_for_them(processes):
    inner = platypus.MapEvaluator() if processes == 1 else platypus.ProcessPoolEvaluator(processes)
    try:
        # Without a reporter: run_optimisation(show_progress=False)
        evaluator = ProgressReportingEvaluator(inner)
        numbers = [[job.number for job in evaluator.evaluate_all([_Job() for _ in range(n)])] for n in (3, 0, 4)]
    finally:
        if processes > 1:
            inner.close()
    assert numbers == [[0, 1, 2], [], [3, 4, 5, 6]]
    assert current_evaluation() is None


def _two_values(x):
    return [float(x[0]), float(len(x[1]))]


def test_the_evaluations_of_the_same_values_run_once_in_the_processes():
    # The values of the parameters, and not how platypus writes them: an Integer has several forms of some of its values
    problem = platypus.Problem(2, 2)
    problem.types[:] = [platypus.Integer(0, 4), platypus.Subset(['a', 'b', 'c'], 2)]
    problem.function = _two_values

    def job(bits, letters, of_problem=problem):
        solution = platypus.Solution(of_problem)
        solution.variables[:] = [bits, letters]
        return EvaluateSolution(solution)

    (one, five) = ([False, False, True], [True, True, True])  # Five is beyond the range, so it is one
    assert [problem.types[0].decode(bits) for bits in (one, five)] == [1, 1]
    inner = platypus.ProcessPoolEvaluator(2)
    try:
        evaluator = ProgressReportingEvaluator(inner)
        jobs = [job(one, ['a', 'b']), job(five, ['a', 'b']), job(one, ['b', 'a']), job([False] * 3, ['a', 'b'])]
        results = evaluator.evaluate_all(jobs)
        assert evaluator.repeated == {1: 0}
        assert [list(result.solution.objectives) for result in results] == [[1, 2], [1, 2], [1, 2], [0, 2]]
        assert all(result.solution.evaluated and result.solution.feasible for result in results)
        # As platypus leaves them after an evaluation, and each solution with its own lists
        assert results[1].solution.variables[0] == one and results[1].solution is jobs[1].solution
        assert results[1].solution.variables[0] is not results[0].solution.variables[0]
        # Only the values are remembered: each solution comes back with a copy of the problem, which has the model
        kept = [value for _, evaluated in evaluator._evaluated.values() for value in evaluated.values()]
        assert len(kept) == 3 * 6 and all(isinstance(value, (list, bool, int, float)) for value in kept)
        # Those of the next generation too, and none of those of another problem
        evaluator.evaluate_all([job(one, ['b', 'a']), job([False, True, True], ['a', 'b'])])
        assert evaluator.repeated == {1: 0, 4: 2}
        evaluator.evaluate_all([job(one, ['b', 'a'], of_problem=copy.copy(problem))])
        assert evaluator.repeated == {}
    finally:
        inner.close()


@pytest.mark.parametrize('numbered', [True, False])
def test_the_rows_of_several_processes_are_in_the_order_of_the_evaluations(tmp_path, numbered):
    # Each process writes its evaluations in its own file. Without the numbers (the files of an earlier version), they
    # are read one after another, as before
    for process, evaluations in (('11', [1, 2, 5]), ('9', [0, 3, 4])):
        records = [{'inputs': [float(number)], 'results': [10.0 * number], 'sim_dir': None,
                    **({'evaluation': number} if numbered else {})} for number in evaluations]
        (tmp_path / f'log_{process}.jsonl').write_text(''.join(json.dumps(record) + '\n' for record in records))
    names = {'inputs': ['x'], 'outputs': ['y'], 'constraints': []}
    evaluator = SimpleNamespace(_optimisation_log_base=str(tmp_path / 'log'),
                                problem=SimpleNamespace(names=names.get, add_outputs=[]))
    table = _lightweight_optimisation()._build_full_optimisation_outputs_df(evaluator, epwname='Seville')
    assert (table['y'] == 10 * table['x']).all() and sorted(table['x']) == [0, 1, 2, 3, 4, 5]
    assert (list(table['x']) == [0, 1, 2, 3, 4, 5]) == numbered


def test_format_seconds():
    assert _format_seconds(3725) == '1:02:05'
    assert _format_seconds(-3) == '0:00:00'


# NSGA-II evaluates the initial population, then one generation of offspring at a time. The
# offspring come in pairs, so with an odd population each later generation evaluates one more.

def _lightweight_optimisation():
    from accim.parametric_and_optimisation.main import OptimisationSimulation
    return OptimisationSimulation(buildings=None, epws=['A.epw'], parameters_type=None, bypass_add_accis=True)


def test_estimate_counts_the_extra_offspring_of_odd_populations(capsys):
    sim = _lightweight_optimisation()

    assert sim.estimate_optimisation_sims(evaluations=6, population_size=3, epws=['A.epw', 'B.epw']) == 14
    assert 'sims per EPW   : 7' in capsys.readouterr().out
    assert sim.estimate_optimisation_sims(evaluations=8, population_size=4, epws=['A.epw']) == 8
    assert sim.estimate_optimisation_sims(evaluations=2, population_size=3, epws=['A.epw']) == 3
    # Those of every model, without changing the study: it counted one, and its weather files stayed in the session
    assert 'IDFs' not in capsys.readouterr().out
    sim.buildings, last_run_type = [object(), object()], sim.last_run_type
    assert sim.estimate_optimisation_sims(evaluations=2, population_size=3, epws=['B.epw', 'C.epw']) == 12
    assert 'IDFs           : 2' in capsys.readouterr().out
    assert sim.epws == ['A.epw'] and sim.last_run_type == last_run_type
    assert sim.estimate_optimisation_sims(evaluations=2, population_size=3) == 6
    sim.epws = None
    assert sim.estimate_optimisation_sims(evaluations=2, population_size=3, epws=['B.epw']) == 6
    assert sim.epws == ['B.epw']


@pytest.mark.parametrize(('population_size', 'evaluations'), [(3, 6), (5, 12), (4, 8), (3, 2)])
def test_estimate_matches_the_evaluations_of_nsga2(population_size, evaluations, capsys):
    expected = _lightweight_optimisation().estimate_optimisation_sims(
        evaluations=evaluations, population_size=population_size, epws=['A.epw'],
    )
    reporter = OptimisationProgressReporter(
        total_cases=1, sims_per_case=expected, total_expected_sims=expected, processes=1,
    )
    evaluator = ProgressReportingEvaluator(inner=platypus.MapEvaluator(), reporter=reporter)
    reporter.start_run('NSGAII', evaluations, population_size)
    reporter.start_case(1, 'model', 'weather')
    algorithm = platypus.NSGAII(_make_problem(), population_size=population_size, evaluator=evaluator)
    algorithm.run(evaluations)
    reporter.end_case()

    out = capsys.readouterr().out
    assert algorithm.nfe == reporter.total_done == expected
    assert f'total {expected}/~{expected} (100.0%)' in out


class _DummyBuilding:
    def __init__(self, idfname):
        self.idfname = idfname
        self.idfobjects = {}

    def savecopy(self, backup_path):
        with open(backup_path, 'w', encoding='utf-8') as handle:
            handle.write('Version,9.6;\n')


class _StopBeforeSimulating(Exception):
    pass


def test_run_optimisation_progress_counts_the_extra_offspring(monkeypatch, tmp_path, capsys):
    sim = _lightweight_optimisation()
    sim.buildings = [_DummyBuilding('idf_a.idf')]
    sim.building = sim.buildings[0]

    def _set_evaluator(*args, **kwargs):
        raise _StopBeforeSimulating()

    monkeypatch.setattr(sim, 'set_evaluator', _set_evaluator)

    with pytest.raises(_StopBeforeSimulating):
        sim.run_optimisation(
            epws=['A.epw'], out_dir=str(tmp_path / 'optim'), evaluations=6, population_size=3,
            show_progress=True,
        )

    out = capsys.readouterr().out
    assert '~7 sims/case (2 generation(s): 3 initial + 1 x 4 offspring, evaluations=6)' in out
    assert '~7 sims in total' in out
    assert '~7 simulation(s) expected' in out

