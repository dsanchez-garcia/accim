"""Tests for the optimisation algorithms of run_optimisation.

run_optimisation runs the algorithms of platypus (through besos.optimizer) with ``population_size`` and
``algorithm_options``. Before, two of them could never run: PAES evolves one solution and has no population
size (platypus 1.4: "got multiple values for argument 'population_size'"), and ParticleSwarm is the abstract
base class of the particle swarms of platypus, without a fitness function ("'NoneType' object is not
callable"). Now PAES runs without population_size, PAES and EvolutionaryStrategy (one parent for each solution)
get a mutation as their variator instead of the crossover of besos, ParticleSwarm is rejected with a clear
error, and the settings that the others need are checked before the
optimisation starts (before, they failed in the first case, with the errors of platypus). Also, platypus
ignored population_size for OMOPSO, SMPSO and CMAES, and GeneticAlgorithm and EvolutionaryStrategy took it only
as the initial population, so they evaluated 100 solutions in each generation; now it is their swarm or
offspring.
"""
import random
from types import SimpleNamespace

import platypus
import pandas as pd
import pytest

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation.main import OptimisationSimulation, _check_optimisation_algorithm
from accim.parametric_and_optimisation.optimisation_algorithms import (
    ScaledChebyshev, algorithm_arguments, algorithm_types,
)

from .test_optimisation_checkpoint_resume import (
    _DummyEvaluator,
    _fake_build_full_outputs_df,
    _make_lightweight_optimisation,
)


class _Problem:
    """A besos problem with the objectives and the platypus types of its parameters."""

    def __init__(self, n_objectives=2, types=None, directions=None, n_constraints=0):
        self.n_objectives = len(directions) if directions else n_objectives
        self.types = types or [platypus.Real(0, 1)]
        self.directions = directions
        self.n_constraints = n_constraints

    def to_platypus(self):
        problem = platypus.Problem(len(self.types), self.n_objectives, self.n_constraints)
        problem.types[:] = self.types
        if self.directions:
            problem.directions[:] = self.directions
        return problem


class _Category(platypus.Subset):
    """The platypus type of the categorical parameters of besos."""

    def __init__(self, options):
        super().__init__(options, 1)


def test_the_models_of_eppy_are_an_error():
    # Before 2026-12-26, that of BESOS: "Cannot find a valid mode for <eppy.modeleditor.IDF object at 0x...>"
    from eppy.modeleditor import IDF

    simulation = object.__new__(OptimisationSimulation)
    with pytest.raises(TypeError, match=r'this one is of the type eppy.modeleditor.IDF: .*read its file with get_building'):
        simulation.set_evaluator(epw='any.epw', out_dir='any', building=IDF.__new__(IDF))


@pytest.mark.parametrize('algorithm, options, population_size', [
    ('NSGAII', {}, 2), ('GDE3', {}, 2), ('MOEAD', {}, 2), ('IBEA', {}, 2), ('PESA2', {}, 2), ('PAES', {}, 2),
    ('EpsMOEA', {'epsilons': [0.01, 0.01]}, 2), ('OMOPSO', {'epsilons': [0.01, 0.01]}, 2),
    ('EpsNSGAII', {'epsilons': [0.01, 0.01]}, 2), ('NSGAIII', {'divisions_outer': 4}, 2), ('SPEA2', {}, 3),
    ('SPEA2', {'k': 2}, 4), ('SMPSO', {}, 2), ('CMAES', {}, 2),
])
def test_valid_settings(algorithm, options, population_size):
    _check_optimisation_algorithm(algorithm, options, population_size, _Problem())


@pytest.mark.parametrize('algorithm, options, population_size, error, match', [
    ('ParticleSwarm', {}, 2, ValueError, 'use OMOPSO'),
    ('Simplex', {}, 2, KeyError, 'not found'),
    ('EpsMOEA', {}, 2, ValueError, "'epsilons'"),
    ('OMOPSO', {}, 2, ValueError, "'epsilons'"),
    ('EpsNSGAII', {}, 2, ValueError, "'epsilons'"),
    ('NSGAIII', {}, 2, ValueError, "'divisions_outer'"),
    ('SPEA2', {}, 2, ValueError, 'at least 3'),
    ('SPEA2', {'k': 2}, 3, ValueError, 'at least 4'),
    # (found by the review of 2026-12-31: obscure errors of platypus, or a front with one end)
    ('GDE3', {}, 1, ValueError, 'population_size has to be a whole number of at least 2 with GDE3'),
    ('CMAES', {}, 1, ValueError, 'population_size has to be a whole number of at least 2 with CMAES'),
    ('IBEA', {}, 1, ValueError, 'population_size has to be a whole number of at least 2 with IBEA'),
    ('NSGAII', {}, 0, ValueError, 'population_size has to be a whole number of at least 1'),
    ('NSGAII', {}, 2.5, ValueError, 'Got: 2.5'),
    ('EpsMOEA', {'epsilons': [0.0, 0.01]}, 2, ValueError, 'have to be above 0'),
    ('OMOPSO', {'epsilons': -1}, 2, ValueError, 'have to be above 0'),
    ('NSGAIII', {'divisions_outer': 0}, 2, ValueError, "'divisions_outer' has to be a whole number of at least 1"),
])
def test_invalid_settings(algorithm, options, population_size, error, match):
    with pytest.raises(error, match=match):
        _check_optimisation_algorithm(algorithm, options, population_size, _Problem())


@pytest.mark.parametrize('evaluations', [0, -5, 2.5, True, '10'])
def test_the_evaluations_are_a_whole_number(evaluations):
    # None was simulated, or as many as with the next whole number
    with pytest.raises(ValueError, match='evaluations has to be a whole number of at least 1'):
        _check_optimisation_algorithm('NSGAII', {}, 2, _Problem(), evaluations)


def test_settings_that_depend_on_the_problem():
    categorical = _Problem(types=[_Category([1, 2, 3]), platypus.Real(0, 1)])
    for algorithm, options in [('OMOPSO', {'epsilons': [0.01, 0.01]}), ('SMPSO', {}), ('CMAES', {})]:
        with pytest.raises(ValueError, match='numeric ranges'):
            _check_optimisation_algorithm(algorithm, options, 2, categorical)
    _check_optimisation_algorithm('NSGAII', {}, 2, categorical)

    for algorithm in ['GeneticAlgorithm', 'EvolutionaryStrategy']:
        with pytest.raises(ValueError, match='single-objective'):
            _check_optimisation_algorithm(algorithm, {}, 2, _Problem(n_objectives=2))
        _check_optimisation_algorithm(algorithm, {}, 2, _Problem(n_objectives=1))

    maximised = _Problem(directions=[platypus.Problem.MINIMIZE, platypus.Problem.MAXIMIZE])
    for algorithm, options in (('NSGAIII', {'divisions_outer': 4}), ('MOEAD', {})):
        with pytest.raises(ValueError, match=f'{algorithm} only minimises: set minimize_outputs to True'):
            _check_optimisation_algorithm(algorithm, options, 2, maximised)
    _check_optimisation_algorithm('NSGAII', {}, 2, maximised)
    # CMAES with one objective sorts the solutions by its values alone: it looked for the minimum of an objective to
    # maximise, and did not look at the constraints
    _check_optimisation_algorithm('CMAES', {}, 2, maximised)
    _check_optimisation_algorithm('CMAES', {}, 2, _Problem(n_constraints=1))
    _check_optimisation_algorithm('CMAES', {}, 2, _Problem(n_objectives=1))
    with pytest.raises(ValueError, match='CMAES only minimises when there is one objective'):
        _check_optimisation_algorithm('CMAES', {}, 2, _Problem(directions=[platypus.Problem.MAXIMIZE]))
    with pytest.raises(ValueError, match='CMAES does not take constraints when there is one objective.*Genetic'):
        _check_optimisation_algorithm('CMAES', {}, 2, _Problem(n_objectives=1, n_constraints=1))
    # IBEA stopped once a solution did not meet them
    with pytest.raises(ValueError, match='IBEA does not take constraints, and the problem has 2.*NSGAII'):
        _check_optimisation_algorithm('IBEA', {}, 2, _Problem(n_constraints=2))

    # Without a problem that platypus can take (such as a loaded one), the settings of the problem are not checked
    _check_optimisation_algorithm('SMPSO', {}, 2, None)


class _EvaluatorWithProblem(_DummyEvaluator):
    def to_platypus(self):
        return _Problem(types=[_Category([1, 2, 3]), platypus.Real(0, 1)]).to_platypus()


def _run(monkeypatch, tmp_path, algorithm, fake, **kwargs):
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kw: None, raising=False)
    monkeypatch.setattr(OptimisationSimulation, 'set_evaluator',
                        lambda self, epw, out_dir, building=None: _EvaluatorWithProblem(epw=epw, out_dir=out_dir))
    monkeypatch.setattr(OptimisationSimulation, '_build_full_optimisation_outputs_df', _fake_build_full_outputs_df)
    if fake is not None:
        monkeypatch.setattr(main_module.optimizer, algorithm, fake)
    sim = _make_lightweight_optimisation(epws=['A.epw'])
    return sim.run_optimisation(out_dir=str(tmp_path / 'optim'), algorithm=algorithm, evaluations=2,
                                population_size=2, processes=1, show_progress=False, **kwargs)


def _recorder(calls):
    def fake(evaluator, evaluations, **kwargs):
        calls.append(kwargs)
        return pd.DataFrame([{'x': 1.0, 'obj': 1.0}])

    return fake


@pytest.mark.parametrize('algorithm, size_options', [
    ('PAES', {}), ('EvolutionaryStrategy', {'population_size': 2, 'offspring_size': 2}),
])
def test_one_parent_algorithms_get_a_mutation_as_their_variator(tmp_path, monkeypatch, algorithm, size_options):
    # PAES evolves one solution (it has no population size) and EvolutionaryStrategy each solution from one parent;
    # besos gives every algorithm a crossover, which takes two ("unexpected number of offspring, expected 2,
    # received 1" once they iterate)
    calls = []
    results = _run(monkeypatch, tmp_path, algorithm, _recorder(calls))

    assert len(results) == 1
    variator = calls[0].pop('variator')
    assert calls[0] == size_options
    # The categorical parameter is mutated with Replace, and the numeric one with PM
    assert isinstance(variator, platypus.CompoundMutation)
    assert variator.arity == 1


def test_one_parent_algorithms_keep_the_variator_of_the_algorithm_options(tmp_path, monkeypatch):
    calls = []
    variator = platypus.CompoundMutation(platypus.Replace(), platypus.PM())
    _run(monkeypatch, tmp_path, 'PAES', _recorder(calls), algorithm_options={'variator': variator, 'capacity': 50})

    assert calls[0] == {'variator': variator, 'capacity': 50}


def test_the_other_algorithms_get_the_population_size(tmp_path, monkeypatch):
    calls = []
    _run(monkeypatch, tmp_path, 'GDE3', _recorder(calls))

    assert calls == [{'population_size': 2}]


# --------------------------------------------------------------------------------- what accim gives to each algorithm

def _search(algorithm, function, ranges, evaluations, options=(), seed=1):
    """The parameters and the objectives of the evaluations of an optimisation of a function, as run_optimisation makes
    it."""
    from besos.evaluator import EvaluatorGeneric
    from besos.parameters import Parameter, RangeParameter
    from besos.problem import Problem

    evaluated = []

    class Evaluator(EvaluatorGeneric):
        def to_platypus(self):
            problem = super().to_platypus()
            problem.types[:] = algorithm_types(algorithm, problem.types)
            run = problem.function

            def recorded(values):
                results = run(values)
                evaluated.append((list(values), [float(value) for value in results]))
                return results
            problem.function = recorded
            return problem

    problem = Problem([Parameter(value_descriptors=RangeParameter(first, last, name=f'x{i}'))
                       for i, (first, last) in enumerate(ranges)], ['f1', 'f2'])
    evaluator = Evaluator(lambda values: (function(values), ()), problem)
    random.seed(seed)
    getattr(main_module.optimizer, algorithm)(evaluator, evaluations=evaluations, **algorithm_arguments(
        algorithm, dict(options), 20, evaluator))
    return [values for values, _ in evaluated], [results for _, results in evaluated]


def _two_ends(widths=(1.0, 1.0), units=(1.0, 1.0)):
    """Two objectives in conflict, with their best values in 0.3 and 0.7 of the ranges."""
    def function(values):
        x = [value / width for value, width in zip(values, widths)]
        return [unit * sum((value - best) ** 2 for value in x) for unit, best in zip(units, (0.3, 0.7))]
    return function


def test_gde3_gets_its_differential_evolution(tmp_path, monkeypatch):
    # besos gives the crossover of two parents to every algorithm, with which GDE3 is another one: 500 evaluations of
    # the problem ZDT1 of the literature gave a front worse than that of NSGA-II (a hypervolume of 3.81 and 3.94), and
    # with its own operator a better one (4.03)
    evaluator = _EvaluatorWithProblem(epw='A.epw', out_dir='.')
    assert algorithm_arguments('GDE3', {}, 20, evaluator) == {'population_size': 20}  # (a categorical parameter)
    evaluator.to_platypus = _Problem(types=[platypus.Real(0, 1)] * 2).to_platypus
    assert algorithm_arguments('GDE3', {}, 3, evaluator) == {'population_size': 3}  # (it takes four parents)
    assert isinstance(algorithm_arguments('GDE3', {}, 4, evaluator)['variator'], platypus.DifferentialEvolution)
    mine = platypus.SBX()
    assert algorithm_arguments('GDE3', {'variator': mine}, 4, evaluator)['variator'] is mine
    values, _ = _search('GDE3', _two_ends(), [(0.0, 1.0)] * 2, 60)
    assert len(values) == 60


def test_cmaes_searches_the_whole_range_of_each_parameter():
    # Its first steps had 0.5 of the units of the parameters: with an infiltration between 0 and 0.01 it did not find a
    # candidate in the range and never ended, and with a range of 50 it only looked at a part of it
    for widths in ((0.01, 50.0), (1.0, 1.0)):
        values, _ = _search('CMAES', _two_ends(widths), [(0.0, width) for width in widths], 60)
        assert len(values) == 60
        for i, width in enumerate(widths):
            of_parameter = [value[i] / width for value in values]
            assert 0 <= min(of_parameter) < 0.25 and 0.75 < max(of_parameter) <= 1
    # The first point of the user is in the units of the parameters
    evaluator = _EvaluatorWithProblem(epw='A.epw', out_dir='.')
    problem = _Problem(types=algorithm_types('CMAES', [platypus.Real(10, 20), platypus.Real(0, 0.01)]))
    evaluator.to_platypus = problem.to_platypus
    arguments = algorithm_arguments('CMAES', {'initial_search_point': [15, 0.0025], 'sigma': 0.2}, 4, evaluator)
    assert arguments == {'population_size': 4, 'offspring_size': 4, 'initial_search_point': [0.5, 0.25], 'sigma': 0.2}
    assert [of.decode(value) for of, value in zip(problem.types, (0.5, 1.0))] == [15, 0.01]
    # Only for it
    types = [platypus.Real(10, 20)]
    assert algorithm_types('NSGAII', types) == types


def test_cmaes_with_one_parameter():
    # It stopped after the first generation, with the error "list index out of range" of platypus, which looks for the
    # eigenvectors of a covariance of one number
    for width in (0.01, 50.0):
        values, results = _search('CMAES', _two_ends((width,)), [(0.0, width)], 100)
        assert len(values) == 100
        best = [min(zip(results, values), key=lambda pair: pair[0][objective])[1][0] for objective in (0, 1)]
        assert [value / width for value in best] == pytest.approx([0.3, 0.7], abs=0.02)


def test_moead_gives_the_same_candidates_with_the_objectives_in_other_units():
    # The function of platypus compares the objectives as they are: with an energy in J and a number of hours, only the
    # energy counted, and the front had one end
    fronts = [_search('MOEAD', _two_ends(units=units), [(0.0, 1.0)] * 2, 100) for units in ((1, 1), (2.0 ** 33, 1),
                                                                                            (1, 2.0 ** 33))]
    assert fronts[0][0] == fronts[1][0] == fronts[2][0]
    best = [min(range(len(fronts[0][1])), key=lambda i: fronts[0][1][i][objective]) for objective in (0, 1)]
    # Each one near its objective, which are 0.4 apart: how much depends on the seed (0.1 at most in 40 of them) and on
    # the version of platypus
    assert [sum(fronts[0][0][i]) / 2 for i in best] == pytest.approx([0.3, 0.7], abs=0.2)
    # The objectives of a simulation that failed (1e30) do not count for the ranges
    compare = ScaledChebyshev()
    for objectives in ([1e30, 1e30], [0.0, 10.0], [4.0, 0.0]):
        failed = compare(SimpleNamespace(objectives=objectives), [0.0, 0.0], [0.5, 0.5])
    assert (compare.lowest, compare.highest, failed) == ([0.0, 0.0], [4.0, 10.0], 0.5)


def test_moead_takes_the_ranges_of_the_solutions_that_no_other_one_dominates():
    # With the ranges of all of them, a few very bad ones made an objective hardly count (a hypervolume of 3.35 with 5 %
    # of the candidates 1000 worse, and of 3.64 with those of the front; 300 evaluations of zdt1, 20 seeds)
    compare = ScaledChebyshev()

    def value(*objectives):
        return compare(SimpleNamespace(objectives=list(objectives)), [0.0, 0.0], [0.5, 0.5])

    assert value(4.0, 1000.0) == 0.5 * 1000  # The first one: there are no ranges, so it is as platypus does
    assert value(4.0, 0.0) == pytest.approx(0.5 * 4)
    assert value(2.0, 500.0) == pytest.approx(0.5)  # It is in the front: the ranges are 2 and 500
    assert value(0.0, 10.0) == pytest.approx(0.5)  # It dominates the last one: 4 and 10
    assert value(4.0, 1000.0) == pytest.approx(0.5 * 1000 / 10) and compare.ranges == [4.0, 10.0]
    # While the front is one solution, the ranges are those of all of them
    compare = ScaledChebyshev()
    value(3.0, 30.0)
    assert value(1.0, 10.0) == pytest.approx(0.5 * 10 / 20) and compare.front == [(1.0, 10.0)]


@pytest.mark.parametrize('algorithm, options, size_option', [
    ('GeneticAlgorithm', {}, 'offspring_size'), ('EvolutionaryStrategy', {}, 'offspring_size'),
    ('OMOPSO', {'epsilons': [0.01]}, 'swarm_size'), ('SMPSO', {}, 'swarm_size'), ('CMAES', {}, 'offspring_size'),
])
def test_the_population_size_is_the_size_of_each_generation(tmp_path, monkeypatch, algorithm, options, size_option):
    # platypus ignores population_size for the swarms and CMA-ES, and these algorithms evaluated 100 solutions in
    # each generation (the default of their own option), whatever the population_size of run_optimisation
    calls = []
    _run(monkeypatch, tmp_path, algorithm, _recorder(calls), algorithm_options=options)
    calls[0].pop('variator', None)  # EvolutionaryStrategy also gets a mutation
    assert calls == [{'population_size': 2, size_option: 2, **options}]

    # Unless the algorithm options give it
    calls.clear()
    _run(monkeypatch, tmp_path, algorithm, _recorder(calls), algorithm_options={**options, size_option: 10})
    calls[0].pop('variator', None)
    assert calls == [{'population_size': 2, size_option: 10, **options}]


@pytest.mark.parametrize('algorithm, error', [('ParticleSwarm', ValueError), ('Simplex', KeyError),
                                              ('NSGAIII', ValueError)])
def test_invalid_algorithms_stop_before_the_optimisation(tmp_path, monkeypatch, algorithm, error):
    with pytest.raises(error):
        _run(monkeypatch, tmp_path, algorithm, None)

    # Nothing was written (before, the folder and the backup of the IDF were)
    assert not (tmp_path / 'optim').exists()
