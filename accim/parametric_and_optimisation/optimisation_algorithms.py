"""The algorithms of platypus that ``run_optimisation`` runs: what each one needs, and what accim gives it.

BESOS runs them all in the same way: the problem of the evaluator, the crossover of two parents of platypus and the
default values of their other options. Some of them need something else to work with the problems of accim, whose
parameters and objectives have very different magnitudes (:func:`algorithm_arguments`), and others cannot solve some
problems, which is said before the optimisation starts (:func:`_check_optimisation_algorithm`).
"""

import math
import numbers
from typing import Any, Dict, List

import besos.optimizer as optimizer
import platypus

from accim.parametric_and_optimisation.patches import FAILED_OBJECTIVE

__all__ = ['ScaledChebyshev', 'UnitRange', 'algorithm_arguments', 'algorithm_types']

# The algorithms of platypus that run_optimisation runs (through besos.optimizer)
_OPTIMISATION_ALGORITHMS = ['GeneticAlgorithm', 'EvolutionaryStrategy', 'NSGAII', 'EpsMOEA', 'GDE3', 'SPEA2', 'MOEAD',
                            'NSGAIII', 'OMOPSO', 'SMPSO', 'CMAES', 'IBEA', 'PAES', 'PESA2', 'EpsNSGAII']

# Options of algorithm_options without a default in platypus
_REQUIRED_ALGORITHM_OPTIONS = {'EpsMOEA': 'epsilons', 'OMOPSO': 'epsilons', 'EpsNSGAII': 'epsilons',
                               'NSGAIII': 'divisions_outer'}

# Options with the number of solutions that these algorithms evaluate in each generation (100 by default), which
# platypus takes instead of population_size (it ignores population_size for the swarms and CMA-ES)
_GENERATION_SIZE_OPTIONS = {'GeneticAlgorithm': 'offspring_size', 'EvolutionaryStrategy': 'offspring_size',
                            'OMOPSO': 'swarm_size', 'SMPSO': 'swarm_size', 'CMAES': 'offspring_size'}

# Algorithms that only work with numeric ranges: they move the parameters, which categorical ones cannot do
_NUMERIC_ONLY_ALGORITHMS = ('OMOPSO', 'SMPSO', 'CMAES')

# Algorithms that evolve each solution from one parent, so their variator is a mutation (besos gives every algorithm
# a crossover, which takes two)
_MUTATION_ALGORITHMS = ('EvolutionaryStrategy', 'PAES')

# Algorithms that take another solution of their population for each one (GDE3), or the best half of it (CMAES), or that
# divide by the range of the objectives in it (IBEA)
_SMALLEST_POPULATIONS = {'GDE3': 2, 'CMAES': 2, 'IBEA': 2}

# The parents of each solution in the differential evolution
_PARENTS_OF_DIFFERENTIAL_EVOLUTION = 4


def _check_whole_number(name: str, value: Any, smallest: int = 1, why: str = '') -> None:
    """Raise a ValueError if a setting is not a whole number, or is below the smallest one that it can be."""
    if isinstance(value, bool) or not isinstance(value, numbers.Integral) or value < smallest:
        raise ValueError(f'{name} has to be a whole number of at least {smallest}{why}. Got: {value!r}.')


def _check_optimisation_algorithm(algorithm: str, algorithm_options: dict, population_size: int, problem=None,
                                  evaluations: int = 1) -> None:
    """Raise a clear error, before the optimisation starts, if platypus cannot run the algorithm with these settings.

    :param problem: the besos problem, to check its objectives, its constraints and the types of the parameters.
    :param evaluations: the number of evaluations of ``run_optimisation``.
    :raises KeyError: if the algorithm is not available.
    :raises ValueError: if it needs other settings, or if it cannot solve the problem.
    """
    if algorithm == 'ParticleSwarm':
        raise ValueError("ParticleSwarm is the abstract base class of the particle swarm algorithms of platypus, "
                         "without a fitness function, so it cannot run: use OMOPSO (with "
                         "algorithm_options={'epsilons': [...]}) or SMPSO.")
    if algorithm not in _OPTIMISATION_ALGORITHMS:
        raise KeyError(f'Input algorithm {algorithm} not found. Available algorithms are: {_OPTIMISATION_ALGORITHMS}')
    _check_whole_number('evaluations', evaluations)
    _check_whole_number('population_size', population_size)
    option = _REQUIRED_ALGORITHM_OPTIONS.get(algorithm)
    if option is not None and option not in algorithm_options:
        example = '[0.01, 0.01] (one value per objective)' if option == 'epsilons' else '4'
        raise ValueError(f"{algorithm} needs the option {option} of platypus: for instance, "
                         f"algorithm_options={{'{option}': {example}}}.")
    if option == 'divisions_outer':
        _check_whole_number("The option 'divisions_outer'", algorithm_options[option])
    epsilons = algorithm_options.get('epsilons')
    if epsilons is not None and not all(value > 0 for value in (epsilons if hasattr(epsilons, '__iter__')
                                                                else [epsilons])):
        raise ValueError(f"The values of the option 'epsilons' have to be above 0. Got: {epsilons}.")
    generation_size = algorithm_options.get(_GENERATION_SIZE_OPTIONS.get(algorithm), population_size)
    if algorithm in _SMALLEST_POPULATIONS:
        _check_whole_number('population_size', generation_size, _SMALLEST_POPULATIONS[algorithm], f' with {algorithm}')
    if algorithm == 'SPEA2':
        k = algorithm_options.get('k', 1)
        if population_size < k + 2:
            raise ValueError(f'SPEA2 needs a population_size of at least {k + 2} (k + 2, where k is the nearest '
                             f'neighbour of its density estimate, {k}).')
    try:
        platypus_problem = problem.to_platypus()
        n_objectives, types = platypus_problem.nobjs, list(platypus_problem.types)
        directions = list(platypus_problem.directions)
        n_constraints = platypus_problem.nconstrs
    except Exception:
        return
    if algorithm in ('GeneticAlgorithm', 'EvolutionaryStrategy') and n_objectives != 1:
        raise ValueError(f'{algorithm} is a single-objective algorithm, and the problem has {n_objectives} objectives.')
    if algorithm in _NUMERIC_ONLY_ALGORITHMS and not all(hasattr(t, 'min_value') and hasattr(t, 'max_value')
                                                         for t in types):
        raise ValueError(f'{algorithm} only works with numeric ranges (tuples), and some parameters are categorical '
                         f'(lists).')
    # CMAES sorts the solutions of a problem with one objective by its values, from the lowest one, without looking at
    # its direction nor at the constraints. With several objectives, by their dominance, which has both
    alone = algorithm == 'CMAES' and n_objectives == 1
    if algorithm in ('NSGAIII', 'MOEAD') or alone:
        minimize = getattr(platypus, 'Direction', platypus.Problem).MINIMIZE
        if any(getattr(d, 'value', d) != getattr(minimize, 'value', minimize) for d in directions):
            raise ValueError(f"{algorithm} only minimises{' when there is one objective' if alone else ''}: set "
                             "minimize_outputs to True for every objective in set_problem(), or use another "
                             "algorithm.")
    if n_constraints and (algorithm == 'IBEA' or alone):
        raise ValueError(f"{algorithm} does not take constraints{' when there is one objective' if alone else ''}, and "
                         f"the problem has {n_constraints}: use another algorithm, such as "
                         f"{'GeneticAlgorithm' if alone else 'NSGAII'}.")


class UnitRange(platypus.Real):
    """A numeric range that the algorithm sees as going from 0 to 1.

    The steps of CMA-ES are the same number for all the parameters, 0.5 at the beginning. In the units of the
    parameters, it is 50 times the width of an infiltration between 0 and 0.01, of which it did not find a value within
    its range in 40 s (it draws them until one is), and a hundredth of a range of 50, of which it only looked at a
    fifth to two fifths in 100 evaluations.

    :param of: the range of the parameter (a ``platypus.Real``).
    """

    def __init__(self, of: platypus.Real):
        super().__init__(0, 1)
        self.first, self.last = of.min_value, of.max_value

    def decode(self, value: float) -> float:
        """The value of the parameter."""
        return min(max(self.first + value * (self.last - self.first), self.first), self.last)

    def encode(self, value: float) -> float:
        """The value that the algorithm sees, from 0 to 1."""
        return (value - self.first) / ((self.last - self.first) or 1.0)


class ScaledChebyshev:
    """How MOEA/D compares two solutions: the largest of the distances of its objectives to the best values, as the
    function ``chebyshev`` of platypus, with each distance divided by the range of the objective among the solutions
    that it has compared and that no other one dominates.

    That function takes the objectives as they are. With an energy in J (some 1e10) and a number of hours (some 1e3),
    only the energy counted, and the front had one end. The range among all the solutions compared gives worse fronts:
    a few very bad ones make it so wide that the objective hardly counts.
    """

    def __init__(self) -> None:
        self.front: List[tuple] = []
        self.lowest: List[float] = []
        self.highest: List[float] = []
        self.ranges: List[float] = []

    def _look_at(self, values: tuple) -> None:
        """Count a solution in the ranges of the objectives."""
        self.lowest = [min(pair) for pair in zip(self.lowest or values, values)]
        self.highest = [max(pair) for pair in zip(self.highest or values, values)]
        if not any(all(a <= b for (a, b) in zip(other, values)) for other in self.front):
            self.front = [other for other in self.front if not all(a <= b for (a, b) in zip(values, other))] + [values]
        # (among all of them while the front has one value of the objective)
        self.ranges = [(max(column) - min(column)) or (high - low) or 1.0
                       for (column, low, high) in zip(zip(*self.front), self.lowest, self.highest)]

    def __call__(self, solution: Any, ideal_point: List[float], weights: List[float],
                 min_weight: float = 0.0001) -> float:
        values = tuple(float(value) for value in solution.objectives)
        if all(abs(value) < FAILED_OBJECTIVE for value in values):  # (not those of a simulation that failed)
            self._look_at(values)
        return max(max(weight, min_weight) * (value - best) / width
                   for weight, value, best, width in zip(weights, values, ideal_point,
                                                         self.ranges or [1.0] * len(values)))


def algorithm_types(algorithm: str, types: List[Any]) -> List[Any]:
    """The types of the parameters that the algorithm sees: those of the problem, or ranges from 0 to 1 for CMAES."""
    return [UnitRange(of) for of in types] if algorithm == 'CMAES' else list(types)


def algorithm_arguments(algorithm: str, algorithm_options: dict, population_size: int,
                        evaluator: Any) -> Dict[str, Any]:
    """The arguments of an algorithm of platypus in ``run_optimisation``: its population, what it needs instead of the
    values that BESOS and platypus give it by default, and ``algorithm_options``, which replace any of them.

    :param algorithm: The name of the algorithm.
    :param algorithm_options: The options of the user.
    :param population_size: The size of the population of ``run_optimisation``.
    :param evaluator: The evaluator of BESOS of the case.
    """
    arguments = {}
    if algorithm != 'PAES':
        # PAES evolves one solution, so it has no population size
        arguments['population_size'] = population_size
        if algorithm in _GENERATION_SIZE_OPTIONS:
            arguments[_GENERATION_SIZE_OPTIONS[algorithm]] = population_size
    if algorithm in _MUTATION_ALGORITHMS:
        arguments['variator'] = optimizer.get_operator(evaluator.to_platypus(), mutation=True)
    elif algorithm == 'GDE3' and population_size >= _PARENTS_OF_DIFFERENTIAL_EVOLUTION and all(
            isinstance(of, platypus.Real) for of in evaluator.to_platypus().types):
        # The operator of its name, which only moves numbers, instead of the crossover of besos
        arguments['variator'] = platypus.DifferentialEvolution()
    elif algorithm == 'MOEAD':
        arguments['scalarizing_function'] = ScaledChebyshev()
    elif algorithm == 'CMAES' and len(evaluator.to_platypus().types) == 1:
        # The covariance of one parameter is its variance: always diagonal. Platypus looks for its eigenvectors, as
        # with several parameters, and stops after the first generation ("list index out of range")
        arguments['diagonal_iterations'] = math.inf
    arguments.update(algorithm_options)
    if algorithm == 'CMAES' and arguments.get('initial_search_point') is not None:
        types = evaluator.to_platypus().types
        arguments['initial_search_point'] = [of.encode(value) for of, value in
                                             zip(types, arguments['initial_search_point'])]
    return arguments
