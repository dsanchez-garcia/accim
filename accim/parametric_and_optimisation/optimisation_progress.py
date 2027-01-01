"""Progress reporting for ACCIM optimisation runs.

Platypus algorithms evaluate solutions in batches (one batch per generation for
generational algorithms such as NSGA-II) through ``evaluator.evaluate_all``.
This module wraps the active Platypus evaluator so that, from the main process,
ACCIM can report how many simulations have finished, the current generation,
the expected total and an approximate ETA.

The final number of simulations is not strictly known in advance. For NSGA-II,
the default algorithm, it is the initial population plus whole generations of
offspring, which are created in pairs (see ``estimate_case_simulations``); this
count per IDF/EPW case is used as an estimate (prefixed with ``~``). Other
algorithms may evaluate batches of other sizes.

Usage
-----
Used internally by ``SimulationBase.run_optimisation``.

Examples
--------
reporter = OptimisationProgressReporter(total_cases=2, sims_per_case=30, total_expected_sims=60, processes=4)
evaluator = ProgressReportingEvaluator(inner=platypus.MapEvaluator(), reporter=reporter)
"""

import copy
import math
import time
import concurrent.futures

from accim._interruption import as_completed

try:  # pragma: no cover - depends on installed platypus version
    from platypus.evaluator import Evaluator as _PlatypusEvaluatorBase
except Exception:  # pragma: no cover
    _PlatypusEvaluatorBase = object


#: The number of the evaluation that this process is running, in the order in which the algorithm asked for them
_EVALUATION = None

#: What an evaluation writes in a solution of platypus
_LISTS_OF_A_SOLUTION = ('variables', 'objectives', 'constraints')
_VALUES_OF_A_SOLUTION = ('constraint_violation', 'feasible', 'evaluated')


def current_evaluation():
    """The number of the evaluation that this process is running, or None if nobody has numbered it.

    The processes of an optimisation write their evaluations each one in its own file, so the number is what tells in
    which order the algorithm asked for them.

    Examples
    --------
    number = current_evaluation()
    """
    return _EVALUATION


def _run_platypus_job(job, number=None):
    """Run a Platypus job and return it (picklable worker function).

    Parameters
    ----------
    job : Any
        Platypus job exposing ``run()``.
    number : int, optional
        The number of the evaluation (:func:`current_evaluation`).

    Returns
    -------
    Any
        The same job, after evaluation.

    Examples
    --------
    job = _run_platypus_job(job)
    """
    global _EVALUATION
    _EVALUATION = number
    try:
        job.run()
    finally:
        _EVALUATION = None
    return job


def _key_of(value):
    """The value of a parameter as part of a key of a dictionary (a list has none). ``True`` and 1 are not the same."""
    if isinstance(value, (list, tuple)):
        return tuple(_key_of(item) for item in value)
    return isinstance(value, bool), value


def _format_seconds(seconds: float) -> str:
    """Format a duration in seconds as ``H:MM:SS``.

    Parameters
    ----------
    seconds : float
        Duration in seconds.

    Returns
    -------
    str
        Formatted duration.

    Examples
    --------
    _format_seconds(3725)  # '1:02:05'
    """
    seconds = max(0, int(round(seconds)))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    return f'{hours}:{minutes:02d}:{secs:02d}'


def estimate_case_simulations(evaluations: int, population_size: int) -> tuple:
    """Estimate the simulations of one IDF/EPW case of an NSGA-II optimisation.

    Platypus evaluates the whole initial population, then one generation of
    offspring at a time until ``evaluations`` is reached, always finishing the
    current generation. The offspring are created in pairs (a crossover of two
    parents gives two children), so each generation after the first evaluates
    ``population_size`` rounded up to an even number.

    Parameters
    ----------
    evaluations : int
        Stopping criterion of the run (``evaluations`` of ``run_optimisation``).
    population_size : int
        Size of the population.

    Returns
    -------
    tuple
        ``(simulations, generations, offspring)``: simulations of the case,
        generations including the initial one, and simulations of each
        generation after the initial one.

    Examples
    --------
    estimate_case_simulations(evaluations=6, population_size=3)  # (7, 2, 4)
    """
    population_size = max(1, int(population_size))
    offspring = population_size + population_size % 2
    later_generations = max(0, math.ceil((int(evaluations) - population_size) / offspring))
    return (population_size + later_generations * offspring, 1 + later_generations, offspring)


class OptimisationProgressReporter:
    """Keep track of optimisation progress and print status lines.

    Parameters
    ----------
    total_cases : int
        Total number of IDF/EPW cases in the run (including resumed ones).
    sims_per_case : int
        Estimated number of simulations per case.
    total_expected_sims : int
        Estimated number of simulations to run (excluding resumed cases).
    processes : int
        Number of parallel processes used.
    prefix : str
        Prefix for printed lines.

    Examples
    --------
    reporter = OptimisationProgressReporter(total_cases=1, sims_per_case=10, total_expected_sims=10, processes=1)
    """

    def __init__(self, total_cases: int, sims_per_case: int, total_expected_sims: int,
                 processes: int = 1, prefix: str = '[run_optimisation]'):
        self.total_cases = int(total_cases)
        self.sims_per_case = int(sims_per_case)
        self.total_expected_sims = int(total_expected_sims)
        self.processes = int(processes)
        self.prefix = prefix
        self.run_start = time.time()
        self.total_done = 0
        self.case_idx = 0
        self.case_label = ''
        self.case_done = 0
        self.case_start = None
        self.generation = 0

    def _print(self, msg: str):
        print(f'{self.prefix} {msg}', flush=True)

    def start_run(self, algorithm: str, evaluations: int, population_size: int, resumed_cases: int = 0):
        """Print the run header with the estimated number of simulations."""
        self.run_start = time.time()
        pending_cases = max(0, self.total_cases - int(resumed_cases))
        (_, gens, offspring) = estimate_case_simulations(evaluations, population_size)
        self._print(
            f'Starting optimisation ({algorithm}): {self.total_cases} case(s) '
            f'({pending_cases} to run, {resumed_cases} resumed) | '
            f'~{self.sims_per_case} sims/case ({gens} generation(s): {population_size} initial + '
            f'{gens - 1} x {offspring} offspring, evaluations={evaluations}) | '
            f'~{self.total_expected_sims} sims in total | {self.processes} process(es)'
        )

    def start_case(self, case_idx: int, idf: str, epw: str):
        """Mark the beginning of a new IDF/EPW case."""
        self.case_idx = int(case_idx)
        self.case_label = f'idf={idf}, epw={epw}'
        self.case_done = 0
        self.generation = 0
        self.case_start = time.time()
        self._print(
            f'Case {self.case_idx}/{self.total_cases} started ({self.case_label}); '
            f'~{self.sims_per_case} simulation(s) expected.'
        )

    def skip_case(self, case_idx: int, idf: str, epw: str):
        """Report a case reused from checkpoint."""
        self._print(f'Case {int(case_idx)}/{self.total_cases} reused from checkpoint (idf={idf}, epw={epw}).')

    def end_case(self):
        """Report the end of the current case."""
        elapsed = time.time() - (self.case_start or time.time())
        self._print(
            f'Case {self.case_idx}/{self.total_cases} completed ({self.case_label}): '
            f'{self.case_done} simulation(s), {self.generation} generation(s) in {_format_seconds(elapsed)}.'
        )

    def start_generation(self, n_jobs: int):
        """Report the beginning of a new evaluation batch (generation)."""
        self.generation += 1
        self._print(
            f'Case {self.case_idx}/{self.total_cases} | generation {self.generation}: '
            f'evaluating {n_jobs} individual(s)...'
        )

    def job_done(self, gen_done: int, gen_total: int):
        """Report one completed simulation."""
        self.case_done += 1
        self.total_done += 1
        elapsed = time.time() - self.run_start
        remaining = max(0, self.total_expected_sims - self.total_done)
        eta = (elapsed / self.total_done) * remaining if self.total_done else 0.0
        pct = 100.0 * self.total_done / self.total_expected_sims if self.total_expected_sims else 0.0
        self._print(
            f'Case {self.case_idx}/{self.total_cases} | gen {self.generation} sim {gen_done}/{gen_total} | '
            f'case {self.case_done}/~{self.sims_per_case} | '
            f'total {self.total_done}/~{self.total_expected_sims} ({pct:.1f}%) | '
            f'elapsed {_format_seconds(elapsed)} | ETA ~{_format_seconds(eta)}'
        )


class ProgressReportingEvaluator(_PlatypusEvaluatorBase):
    """Platypus evaluator wrapper that numbers the evaluations, in the order in which the algorithm asks for them
    (:func:`current_evaluation`), and reports per-simulation progress.

    Parameters
    ----------
    inner : Any
        Wrapped Platypus evaluator (e.g. ``MapEvaluator`` or ``SubmitEvaluator``).
    reporter : OptimisationProgressReporter, optional
        Reporter receiving progress events. Without it, the evaluations are numbered only.

    Attributes
    ----------
    after_generation : callable, optional
        What is called, without arguments, once all the jobs of each batch have run.
    repeated : dict
        The numbers of the evaluations of the last problem that had the values of an earlier one, with the number of
        this one. With several processes, they have its results without running again. With one process there are none:
        the evaluator of besos remembers what it has evaluated, which the processes do not tell each other.

    Examples
    --------
    PlatypusConfig.default_evaluator = ProgressReportingEvaluator(inner, reporter)
    """

    def __init__(self, inner, reporter: OptimisationProgressReporter = None):
        self._inner = inner
        self._reporter = reporter
        self._evaluations = 0
        self.after_generation = None
        self.repeated = {}
        self._problem = None
        self._evaluated = {}

    def __getattr__(self, name):
        return getattr(self.__dict__['_inner'], name)

    def evaluate_all(self, jobs, **kwargs):
        """Evaluate jobs preserving order while reporting each completion."""
        results = self._evaluate_all(jobs, **kwargs)
        if self.after_generation is not None:
            self.after_generation()
        return results

    def _evaluate_all(self, jobs, **kwargs):
        jobs = list(jobs)
        n_jobs = len(jobs)
        if n_jobs == 0:
            return []
        numbers = range(self._evaluations, self._evaluations + n_jobs)
        self._evaluations += n_jobs
        if self._reporter is not None:
            self._reporter.start_generation(n_jobs)

        def job_done(done):
            if self._reporter is not None:
                self._reporter.job_done(done, n_jobs)

        submit_func = getattr(self._inner, 'submit_func', None)
        map_func = getattr(self._inner, 'map_func', None)

        if callable(submit_func):
            return self._evaluate_in_processes(jobs, numbers, submit_func, job_done)

        if map_func is None or map_func is map:
            results = []
            for i, (job, number) in enumerate(zip(jobs, numbers), start=1):
                results.append(_run_platypus_job(job, number))
                job_done(i)
            return results

        # Unknown evaluator: delegate and report the whole batch at once.
        results = list(self._inner.evaluate_all(jobs, **kwargs))
        for i in range(1, n_jobs + 1):
            job_done(i)
        return results

    def _evaluate_in_processes(self, jobs, numbers, submit_func, job_done):
        """Evaluate jobs in other processes, each candidate once."""
        from accim.parametric_and_optimisation.patches import FAILED_OBJECTIVE

        results = [None] * len(jobs)
        candidates = [self._candidate_of(job) for job in jobs]
        done = 0

        def run(indices):
            nonlocal done
            futures = [submit_func(_run_platypus_job, jobs[i], numbers[i]) for i in indices]
            in_order_of_end = (as_completed(futures)
                               if all(isinstance(future, concurrent.futures.Future) for future in futures) else futures)
            for future in in_order_of_end:
                future.result()
                done += 1
                job_done(done)
            for (i, future) in zip(indices, futures):
                results[i] = future.result()
                # Those that fail run again if they are repeated, as with one process
                solution = results[i].solution if candidates[i] is not None else None
                if solution is not None and all(abs(value) < FAILED_OBJECTIVE for value in solution.objectives):
                    # The values, and not the solution: it came back with a copy of the problem, with the whole model
                    self._evaluated.setdefault(candidates[i], (numbers[i], {
                        **{name: list(getattr(solution, name)) for name in _LISTS_OF_A_SOLUTION},
                        **{name: getattr(solution, name) for name in _VALUES_OF_A_SOLUTION}}))

        (first, repeated) = ({}, [])
        for (i, candidate) in enumerate(candidates):
            if candidate is not None and (candidate in self._evaluated or candidate in first):
                repeated.append(i)
            else:
                first[i if candidate is None else candidate] = i
        run(list(first.values()))
        run([i for i in repeated if candidates[i] not in self._evaluated])
        for i in repeated:
            if results[i] is not None:
                continue
            (self.repeated[numbers[i]], evaluated) = self._evaluated[candidates[i]]
            for name in _LISTS_OF_A_SOLUTION:
                getattr(jobs[i].solution, name)[:] = copy.deepcopy(evaluated[name])
            for name in _VALUES_OF_A_SOLUTION:
                setattr(jobs[i].solution, name, evaluated[name])
            results[i] = jobs[i]
            done += 1
            job_done(done)
        return results

    def _candidate_of(self, job):
        """The values of the parameters of the solution of a job, or None if they cannot be compared with others."""
        solution = getattr(job, 'solution', None)
        problem = getattr(solution, 'problem', None)
        if problem is not self._problem:
            # That of another case of the study
            (self._problem, self._evaluated, self.repeated) = (problem, {}, {})
        if problem is None:
            return None
        candidate = _key_of([kind.decode(value) for (kind, value) in zip(problem.types, solution.variables)])
        try:
            hash(candidate)
        except TypeError:
            return None
        return candidate

    def close(self):
        """Close the wrapped evaluator when supported."""
        close = getattr(self._inner, 'close', None)
        if callable(close):
            close()

