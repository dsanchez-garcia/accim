"""The run of an optimisation, and its results.

The algorithms of platypus with their options, and the mixin with ``run_optimisation``,
``load_outputs_optimisation`` and the methods that go with them, a base of
:class:`accim.parametric_and_optimisation.main.SimulationBase`.
"""

import os
import re
import json
import hashlib
import glob as pyglob
from typing import Literal, Union, Optional, Sequence
import warnings
import numpy as np
import pandas as pd
from besos.evaluator import EvaluatorEP
import besos.optimizer as optimizer
from accim.sim.standards import registered_comfort_standards
from accim.parametric_and_optimisation.patches import (
    GlobalAllCapsDict, without_failed_solutions, _from_besos, _patched_to_platypus,
)
from accim.parametric_and_optimisation.file_cleanup import (
    created_since, normalize_sim_file_cleanup_options, paths_in, remove_paths,
)
from accim.parametric_and_optimisation._pareto import non_dominated_mask
import accim.parametric_and_optimisation.params_dicts as params_dicts
from accim.parametric_and_optimisation.checkpoints import _problem_signature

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


def _check_optimisation_algorithm(algorithm: str, algorithm_options: dict, population_size: int, problem=None) -> None:
    """Raise a clear error, before the optimisation starts, if platypus cannot run the algorithm with these settings.

    :param problem: the besos problem, to check the number of objectives and the types of the parameters.
    :raises KeyError: if the algorithm is not available.
    :raises ValueError: if it needs other settings.
    """
    if algorithm == 'ParticleSwarm':
        raise ValueError("ParticleSwarm is the abstract base class of the particle swarm algorithms of platypus, without "
                         "a fitness function, so it cannot run: use OMOPSO (with algorithm_options={'epsilons': [...]}) "
                         "or SMPSO.")
    if algorithm not in _OPTIMISATION_ALGORITHMS:
        raise KeyError(f'Input algorithm {algorithm} not found. Available algorithms are: {_OPTIMISATION_ALGORITHMS}')
    option = _REQUIRED_ALGORITHM_OPTIONS.get(algorithm)
    if option is not None and option not in algorithm_options:
        example = '[0.01, 0.01] (one value per objective)' if option == 'epsilons' else '4'
        raise ValueError(f"{algorithm} needs the option {option} of platypus: for instance, "
                         f"algorithm_options={{'{option}': {example}}}.")
    if algorithm == 'SPEA2':
        k = algorithm_options.get('k', 1)
        if population_size < k + 2:
            raise ValueError(f'SPEA2 needs a population_size of at least {k + 2} (k + 2, where k is the nearest '
                             f'neighbour of its density estimate, {k}).')
    try:
        platypus_problem = problem.to_platypus()
        n_objectives, types = platypus_problem.nobjs, list(platypus_problem.types)
        directions = list(platypus_problem.directions)
    except Exception:
        return
    if algorithm in ('GeneticAlgorithm', 'EvolutionaryStrategy') and n_objectives != 1:
        raise ValueError(f'{algorithm} is a single-objective algorithm, and the problem has {n_objectives} objectives.')
    if algorithm in _NUMERIC_ONLY_ALGORITHMS and not all(hasattr(t, 'min_value') and hasattr(t, 'max_value')
                                                         for t in types):
        raise ValueError(f'{algorithm} only works with numeric ranges (tuples), and some parameters are categorical '
                         f'(lists).')
    if algorithm == 'NSGAIII':
        import platypus
        minimize = getattr(platypus, 'Direction', platypus.Problem).MINIMIZE
        if any(getattr(d, 'value', d) != getattr(minimize, 'value', minimize) for d in directions):
            raise ValueError('NSGAIII only minimises: set minimize_outputs to True for every objective in '
                             'set_problem().')


class OptimisationMixin:
    """The run of an optimisation and its results (a base of ``SimulationBase``)."""

    def run_optimisation(
            self,
            epws: list = None,
            out_dir: str = 'optim_results',
            evaluations: int = 2,
            population_size: int = 2,
            algorithm: str = 'NSGAII',
            processes: int = 1,
            keep_sim_files: Literal['all', 'non-dominated', 'none'] = 'all',
            keep_sim_files_batch_size: int = 50,
            sim_files_extensions: Optional[Union[str, Sequence[str]]] = None,
            sim_files_policy: Literal['keep', 'delete'] = 'keep',
            keep_df: Literal['all', 'non-dominated'] = 'all',
            algorithm_options: dict = None,
            pareto_separate_by_epw: bool = True,
            pareto_separate_by_idf: bool = False,
            checkpoint_every_case: bool = False,
            resume_from_checkpoint: Union[bool, str] = False,
            export_summary_json: bool = False,
            summary_json_path: Optional[str] = None,
            accim_results_root: Optional[str] = None,
            show_progress: bool = True,
            stop_at_first_failure: bool = False,
    ) -> pd.DataFrame:
        """Runs the optimisation.
        
        This method refreshes ``self.simulation_summary`` for ``df_source='optimisation'``
        once the final outputs DataFrame is generated.
        
        :param epws: a list of .epw filenames
        :param out_dir: the directory name to save the outputs
        :param evaluations: the algorithm will be stopped once it uses more than this many
            evaluations (i.e. EnergyPlus simulations).  Because the algorithm always completes
            the current generation before stopping, the actual number of simulations per EPW
            can be larger: with NSGA-II, the initial population plus whole generations of
            offspring, which are created in pairs (``population_size`` rounded up to an even
            number per generation).
            Use :meth:`estimate_optimisation_sims` to preview the count before running.
        :param population_size: number of individuals in each generation; each individual
            corresponds to one EnergyPlus simulation (with an odd ``population_size``,
            NSGA-II evaluates one more offspring in each generation after the first). It is also the
            swarm of OMOPSO and SMPSO and the offspring of CMAES, GeneticAlgorithm and
            EvolutionaryStrategy (unless ``algorithm_options`` gives ``swarm_size`` or
            ``offspring_size``); NSGAIII takes its population from ``divisions_outer`` (the number of
            reference points, rounded up to a multiple of 4), and PAES evaluates one solution in each
            iteration.
        :param algorithm: the optimisation algorithm of platypus; default is 'NSGAII'. 'NSGAII', 'GDE3', 'MOEAD',
            'IBEA' and 'PESA2' need no other settings (IBEA stops, with "objective with empty range", when all the
            solutions of a generation have the same objectives, which is likely with small populations and few
            categorical options). 'EpsMOEA', 'EpsNSGAII' and 'OMOPSO' need
            ``algorithm_options={'epsilons': [...]}`` (one value per objective), and 'NSGAIII'
            ``algorithm_options={'divisions_outer': ...}`` and objectives that are all minimised. 'SPEA2' needs a
            ``population_size`` of at least 3 (k + 2, with its option k, 1 by default). 'OMOPSO', 'SMPSO' and
            'CMAES' only work with numeric ranges (tuples), not with categorical parameters (lists).
            'GeneticAlgorithm' and 'EvolutionaryStrategy' are single-objective. 'PAES' evolves one solution, so
            ``population_size`` does not apply to it. The variator of 'PAES' and 'EvolutionaryStrategy', which
            evolve each solution from one parent, is a mutation (unless ``algorithm_options`` gives one).
            'ParticleSwarm', the abstract base class of the particle swarms of platypus, cannot run: use 'OMOPSO'
            or 'SMPSO'. These requirements are checked before the optimisation starts.
        :param processes: number of CPU cores to use for parallel evaluation of individuals
            within each generation.  Uses ``platypus.ProcessPoolEvaluator`` internally.
            Default is 1 (sequential).  Values > 1 are useful when ``population_size`` is
            large and each simulation is independent.
        :param keep_sim_files: specifies which simulation results directories to keep:
            'all' (keeps everything), 'non-dominated' (deletes directories of dominated solutions to save space),
            or 'none' (keeps no simulation files).
        :param keep_sim_files_batch_size: number of evaluations per worker to wait before running the local pareto batch cleanup.
        :param sim_files_extensions: optional extension selector applied inside each
            kept simulation subdirectory generated by BESOS (typically inside
            ``BESOS_Output*``). Accepts one string or a list/tuple of strings.
            Supported token formats per extension are ``'csv'``, ``'.csv'`` and
            ``'*.csv'`` (case-insensitive). When ``None`` (default), no per-file
            cleanup is performed.
        :param sim_files_policy: cleanup mode used with ``sim_files_extensions``.
            ``'keep'`` preserves only the listed extensions and removes all others.
            ``'delete'`` removes only the listed extensions and keeps the rest.
        :param keep_df: specifies which evaluations to keep in the outputs_optimisation DataFrame:
            'all' (keeps dominated and non-dominated) or 'non-dominated'.
        :param algorithm_options: optional dictionary with BESOS/Platypus algorithm-specific
            keyword arguments. For example, use ``{'variator': my_variator}`` for algorithms
            that accept a custom variator, or ``{'epsilons': [0.01, 0.01]}`` for the epsilon algorithms.
        :param pareto_separate_by_epw: when True, Pareto optimality is computed independently
            inside each EPW subset. When False, EPW is ignored in Pareto grouping.
        :param pareto_separate_by_idf: when True, Pareto optimality is computed independently
            inside each IDF subset. When False, IDF is ignored in Pareto grouping.
        :param checkpoint_every_case: when True, persist an optimisation checkpoint after each
            IDF/EPW case so already completed cases can be reused after interruptions.
        :param resume_from_checkpoint: False (default) runs all cases from scratch. Use True
            to resume from the default checkpoint path, or provide an explicit checkpoint path.
        :param export_summary_json: when True, exports ``self.simulation_summary``
            automatically to a JSON file at the end of the run.
        :param summary_json_path: optional path for the summary JSON export. Ignored
            unless ``export_summary_json=True``.
        :param accim_results_root: optional root folder used to resolve ``out_dir``
            when ``out_dir`` is provided as a relative path.
        :param show_progress: when True (default), prints progress information while
            simulations run: current IDF/EPW case, generation, completed simulations
            within the generation, the case and the whole run, elapsed time and ETA.
            The total number of simulations is an estimate (the NSGA-II count of
            :meth:`estimate_optimisation_sims` per case), hence it is shown prefixed with ``~``.
        :param stop_at_first_failure: what to do when a simulation fails. False (default) goes on: the algorithm
            takes that candidate for one much worse than the others (which does not meet the constraints), and
            its row of the results has empty outputs (NaN) and the error in the column ``simulation_error``
            (which the results only have if some simulation failed), with a warning at the end. True raises
            the error of the first simulation that fails.
        :return: a pandas DataFrame
        :raises RuntimeError: if every simulation failed
        
        Notes::
        
            - If ``keep_sim_files='none'``, simulation directories are removed and
              ``sim_files_extensions``/``sim_files_policy`` are ignored.
            - If ``keep_sim_files='non-dominated'``, dominated directories may be
              deleted entirely; extension cleanup is then applied only to remaining
              directories.
            - This cleanup only touches files inside each simulation subdirectory;
              it does **not** remove IDF backups such as ``accim_idf_backup_*``
              stored in the run root ``out_dir``.
        
        Example::
        
            sim.run_optimisation(
                out_dir='optim_results',
                keep_sim_files='all',
                sim_files_extensions=['csv', '*.idf'],
                sim_files_policy='keep',
            )
        
        Usage
        -----
        Use `SimulationBase.run_optimisation` within ACCIM parametric and optimisation workflows.
        """
        algorithm_options = {} if algorithm_options is None else dict(algorithm_options)
        if epws is None:
            epws = getattr(self, 'epws', [])
        if not epws:
            raise ValueError("No EPWs provided and no default EPWs found in class instance.")
        if not getattr(self, 'buildings', None):
            raise ValueError('No buildings were configured in this simulation instance.')
        _check_optimisation_algorithm(algorithm, algorithm_options, population_size, getattr(self, 'problem', None))
        self.epws = epws

        (sim_files_extensions_normalized, sim_files_policy_normalized) = normalize_sim_file_cleanup_options(
            sim_files_extensions=sim_files_extensions,
            sim_files_policy=sim_files_policy,
        )
        if sim_files_extensions_normalized is not None:
            if keep_sim_files == 'none':
                warnings.warn(
                    "sim_files_extensions/sim_files_policy were provided but keep_sim_files='none'. "
                    'Per-file cleanup is ignored because simulation directories are removed entirely.',
                    UserWarning,
                )
            else:
                self._warn_if_sim_file_cleanup_can_remove_csv(
                    sim_files_extensions=sim_files_extensions_normalized,
                    sim_files_policy=sim_files_policy_normalized,
                    context='run_optimisation',
                )

        out_dir = self._resolve_results_out_dir(
            out_dir=out_dir,
            accim_results_root=accim_results_root,
        )

        resume_signature_payload = {
            'algorithm': str(algorithm),
            'evaluations': int(evaluations),
            'population_size': int(population_size),
            'algorithm_options': algorithm_options,
            'pareto_separate_by_epw': bool(pareto_separate_by_epw),
            'pareto_separate_by_idf': bool(pareto_separate_by_idf),
            'keep_df': str(keep_df),
        }
        if getattr(self, 'mn_filter', None) is not None:
            resume_signature_payload['mn_filter'] = self.mn_filter.to_dict()
        # The problem too: a resume with other objectives, constraints or parameters starts from scratch
        resume_signature_payload.update(_problem_signature(getattr(self, 'problem', None)))
        resume_signature = hashlib.sha1(
            json.dumps(resume_signature_payload, sort_keys=True, ensure_ascii=True, default=str).encode('utf-8')
        ).hexdigest()

        checkpoint_path = self._default_optimisation_checkpoint_path(out_dir=out_dir)
        if isinstance(resume_from_checkpoint, str):
            checkpoint_text = resume_from_checkpoint.strip()
            if len(checkpoint_text) == 0:
                raise ValueError("Argument 'resume_from_checkpoint' cannot be an empty string.")
            checkpoint_path = os.path.abspath(checkpoint_text)

        resume_requested = bool(resume_from_checkpoint)
        checkpoint_cases = {}
        if resume_requested:
            if os.path.exists(checkpoint_path):
                checkpoint_payload = self._load_optimisation_checkpoint(checkpoint_path=checkpoint_path)
                checkpoint_cases = checkpoint_payload.get('cases', {}) if isinstance(checkpoint_payload, dict) else {}
                checkpoint_cases = checkpoint_cases if isinstance(checkpoint_cases, dict) else {}
                checkpoint_signature = checkpoint_payload.get('resume_signature') if isinstance(checkpoint_payload, dict) else None
                if checkpoint_signature is None:
                    warnings.warn(
                        'Checkpoint found but it does not contain a compatibility signature. '
                        'For safety, this optimisation run will start from scratch.',
                        UserWarning,
                    )
                    checkpoint_cases = {}
                elif checkpoint_signature != resume_signature:
                    warnings.warn(
                        'Checkpoint found but optimisation settings do not match this run. '
                        'For safety, this optimisation run will start from scratch.',
                        UserWarning,
                    )
                    checkpoint_cases = {}
                else:
                    print(
                        '[run_optimisation] Resuming from checkpoint: '
                        f'{len(checkpoint_cases)} completed case(s) detected.'
                    )
            elif isinstance(resume_from_checkpoint, str):
                raise FileNotFoundError(f'Checkpoint file not found: {checkpoint_path}')
            else:
                warnings.warn(
                    f'resume_from_checkpoint=True but no checkpoint was found at {checkpoint_path}. '
                    'Starting a fresh optimisation run.',
                    UserWarning,
                )

        outputs_dict = {}
        full_outputs_dict = {}
        evaluators = {}
        pareto_group_by = []
        if pareto_separate_by_epw:
            pareto_group_by.append('epw')
        if pareto_separate_by_idf:
            pareto_group_by.append('idf')
        os.makedirs(out_dir, exist_ok=True)
        # The simulation folders of other runs in out_dir are not deleted at the end
        simulation_folders = os.path.join(pyglob.escape(out_dir), 'BESOS_Output*')
        existing_paths = paths_in(*pyglob.glob(simulation_folders))
        log_bases = []
        first_error = None
        self._warn_if_out_dir_too_long_for_energyplus(out_dir, 'run_optimisation')
        # Save an IDF backup into the results folder before starting
        self._save_idf_backup(label='pre_optimisation', out_dir=out_dir)
        mn_filter_mapping = self._build_mn_filter_mapping()
        from besos.evaluator import AbstractEvaluator
        if not hasattr(AbstractEvaluator, '_original_to_platypus'):
            AbstractEvaluator._original_to_platypus = _from_besos(AbstractEvaluator, 'to_platypus')
            _from_besos(AbstractEvaluator, 'package_for_platypus')  # used by the patch in each evaluation
        AbstractEvaluator.to_platypus = _patched_to_platypus
        platypus_evaluator = None
        original_evaluator = None
        PlatypusConfig = None
        progress_reporter = None
        if processes > 1 or show_progress:
            import platypus
            from platypus.config import PlatypusConfig
            original_evaluator = PlatypusConfig.default_evaluator
            if processes > 1:
                platypus_evaluator = platypus.ProcessPoolEvaluator(processes)
                PlatypusConfig.default_evaluator = platypus_evaluator
        total_cases = 0
        try:
            buildings_by_idf = self._get_buildings_by_idf()
            total_cases = int(len(buildings_by_idf) * len(epws))
            planned_case_ids = {
                f"{idf_basename}::{epw.split('.epw')[0]}"
                for idf_basename in buildings_by_idf.keys()
                for epw in epws
            }
            if len(checkpoint_cases) > 0:
                checkpoint_cases = {
                    case_id: case_payload
                    for (case_id, case_payload) in checkpoint_cases.items()
                    if case_id in planned_case_ids
                }
            if show_progress:
                from accim.parametric_and_optimisation.optimisation_progress import (
                    OptimisationProgressReporter,
                    ProgressReportingEvaluator,
                    estimate_case_simulations,
                )
                pop = max(1, int(population_size))
                (sims_per_case, _, _) = estimate_case_simulations(evaluations, pop)
                resumed_cases = len(checkpoint_cases)
                progress_reporter = OptimisationProgressReporter(
                    total_cases=total_cases,
                    sims_per_case=sims_per_case,
                    total_expected_sims=sims_per_case * max(0, total_cases - resumed_cases),
                    processes=processes,
                )
                PlatypusConfig.default_evaluator = ProgressReportingEvaluator(
                    inner=PlatypusConfig.default_evaluator,
                    reporter=progress_reporter,
                )
                progress_reporter.start_run(
                    algorithm=str(algorithm),
                    evaluations=int(evaluations),
                    population_size=pop,
                    resumed_cases=resumed_cases,
                )
            case_counter = 0
            for (idf_basename, b) in buildings_by_idf.items():
                for epw in epws:
                    case_counter += 1
                    epwname = epw.split('.epw')[0]
                    key = f"{idf_basename}_{epwname}" if len(self.buildings) > 1 else epwname
                    case_id = f'{idf_basename}::{epwname}'

                    resumed_case = checkpoint_cases.get(case_id)
                    if isinstance(resumed_case, dict):
                        resumed_non_dominated = resumed_case.get('outputs_non_dominated')
                        resumed_full = resumed_case.get('outputs_full')
                        if isinstance(resumed_non_dominated, pd.DataFrame) and isinstance(resumed_full, pd.DataFrame):
                            resumed_non_dominated = resumed_non_dominated.copy()
                            resumed_full = resumed_full.copy()
                            if 'epw' not in resumed_non_dominated.columns:
                                resumed_non_dominated['epw'] = epwname
                            if 'idf' not in resumed_non_dominated.columns:
                                resumed_non_dominated['idf'] = idf_basename
                            if 'epw' not in resumed_full.columns:
                                resumed_full['epw'] = epwname
                            if 'idf' not in resumed_full.columns:
                                resumed_full['idf'] = idf_basename
                            outputs_dict.update({key: resumed_non_dominated})
                            full_outputs_dict.update({key: resumed_full})
                            evaluators.update({key: None})
                            print(f'[run_optimisation] Reused checkpoint case: {case_id}')
                            if progress_reporter is not None:
                                progress_reporter.skip_case(case_counter, idf_basename, epwname)
                            continue

                        warnings.warn(
                            f'Checkpoint case {case_id} is invalid and will be recomputed.',
                            UserWarning,
                        )

                    if progress_reporter is not None:
                        progress_reporter.start_case(case_counter, idf_basename, epwname)
                    evaluator = self.set_evaluator(epw=epw, out_dir=out_dir, building=b)
                    evaluator._keep_sim_files = keep_sim_files
                    evaluator._mn_filter_map = mn_filter_mapping
                    evaluator._keep_sim_files_batch_size = keep_sim_files_batch_size
                    evaluator._keep_dirs = False if keep_sim_files == 'none' else True
                    evaluator._sim_files_extensions = sim_files_extensions_normalized
                    evaluator._sim_files_policy = sim_files_policy_normalized
                    evaluator._accim_stop_at_first_failure = stop_at_first_failure
                    evaluator._optimisation_eval_records = []
                    evaluator._store_optimisation_records_in_memory = bool(keep_sim_files == 'non-dominated')
                    # The comfort standards defined by their data of this process (accim.sim.standards), for the
                    # processes of platypus (_patched_eval_func registers them)
                    evaluator._accim_comfort_standards = list(registered_comfort_standards().values())
                    # EPWs given as paths ('D:\\...\\Seville') cannot be part of a file name
                    log_tag = re.sub(r'[^A-Za-z0-9_.-]+', '_', f'{idf_basename}_{epwname}')
                    evaluator._optimisation_log_base = os.path.join(out_dir, f'optim_eval_log_{log_tag}_{os.getpid()}')
                    log_bases.append(evaluator._optimisation_log_base)
                    for log_file in pyglob.glob(f'{pyglob.escape(evaluator._optimisation_log_base)}_*.jsonl'):
                        try:
                            os.remove(log_file)
                        except OSError:
                            pass
                    if processes > 1 and hasattr(evaluator, '_building') and hasattr(evaluator._building, 'idfobjects'):
                        evaluator._building.idfobjects = GlobalAllCapsDict(evaluator._building.idfobjects)
                    options = {}
                    if algorithm != 'PAES':
                        # PAES evolves one solution, so it has no population size
                        options['population_size'] = population_size
                        if algorithm in _GENERATION_SIZE_OPTIONS:
                            options[_GENERATION_SIZE_OPTIONS[algorithm]] = population_size
                    if algorithm in _MUTATION_ALGORITHMS:
                        options['variator'] = optimizer.get_operator(evaluator.to_platypus(), mutation=True)
                    options.update(algorithm_options)
                    algorithm_error = None
                    try:
                        outputs_optimisation = getattr(optimizer, algorithm)(evaluator, evaluations=evaluations, **options)
                    except Exception as exc:
                        if stop_at_first_failure:
                            raise
                        algorithm_error = exc
                    full_outputs_optimisation = self._build_full_optimisation_outputs_df(evaluator=evaluator, epwname=epwname)
                    full_outputs_optimisation['idf'] = idf_basename
                    case_failed = (
                        'simulation_error' in full_outputs_optimisation.columns
                        and full_outputs_optimisation['simulation_error'].notna().all()
                    )
                    first_error = first_error or getattr(evaluator, '_accim_first_error', None)
                    if algorithm_error is not None:
                        # An algorithm may stop without any valid candidate; its other errors are not of a simulation
                        if not case_failed:
                            raise algorithm_error
                        outputs_optimisation = pd.DataFrame(
                            columns=self.problem.names('inputs') + self.problem.names('outputs'))
                    if mn_filter_mapping is not None and len(outputs_optimisation) > 0:
                        outputs_optimisation = mn_filter_mapping.map_dataframe(outputs_optimisation)
                    outputs_optimisation = without_failed_solutions(
                        outputs_optimisation, self.problem.names('outputs'))
                    outputs_optimisation['epw'] = epwname
                    outputs_optimisation['idf'] = idf_basename
                    outputs_dict.update({key: outputs_optimisation})
                    full_outputs_dict.update({key: full_outputs_optimisation})
                    evaluators.update({key: evaluator})
                    if progress_reporter is not None:
                        progress_reporter.end_case()

                    if case_failed:
                        # A resume runs it again
                        continue
                    checkpoint_cases[case_id] = {
                        'idf': idf_basename,
                        'epw': epwname,
                        'key': key,
                        'outputs_non_dominated': outputs_optimisation.copy(),
                        'outputs_full': full_outputs_optimisation.copy(),
                    }
                    if checkpoint_every_case:
                        saved_cases = self._save_optimisation_checkpoint(
                            checkpoint_cases=checkpoint_cases,
                            checkpoint_path=checkpoint_path,
                            total_cases=total_cases,
                            completed_cases=len(checkpoint_cases),
                            resume_signature=resume_signature,
                        )
                        print(
                            '[run_optimisation] Checkpoint saved '
                            f'({saved_cases} case(s), {len(checkpoint_cases)}/{total_cases}).'
                        )
        finally:
            if platypus_evaluator is not None:
                platypus_evaluator.close()
            if PlatypusConfig is not None:
                PlatypusConfig.default_evaluator = original_evaluator
            if hasattr(AbstractEvaluator, '_original_to_platypus'):
                AbstractEvaluator.to_platypus = AbstractEvaluator._original_to_platypus
        if checkpoint_every_case or resume_requested:
            self._save_optimisation_checkpoint(
                checkpoint_cases=checkpoint_cases,
                checkpoint_path=checkpoint_path,
                total_cases=total_cases,
                completed_cases=len(checkpoint_cases),
                resume_signature=resume_signature,
            )

        if len(outputs_dict) == 0 or len(full_outputs_dict) == 0:
            warnings.warn(
                'No optimisation evaluation results were produced. The resulting DataFrame is empty.',
                UserWarning,
            )
            outputs_optimisation_non_dominated = pd.DataFrame()
            outputs_optimisation = pd.DataFrame()
        else:
            outputs_optimisation_non_dominated = pd.concat([df for df in outputs_dict.values()])
            if len(epws) > 1 or len(self.buildings) > 1:
                outputs_optimisation_non_dominated = outputs_optimisation_non_dominated.reset_index(drop=True)
            outputs_optimisation = pd.concat([df for df in full_outputs_dict.values()])
            if len(epws) > 1 or len(self.buildings) > 1:
                outputs_optimisation = outputs_optimisation.reset_index(drop=True)
        outputs_optimisation = self._report_failed_simulations(outputs_optimisation, first_error=first_error)
        outputs_optimisation = self._annotate_pareto_status(
            outputs_optimisation_full=outputs_optimisation,
            outputs_optimisation=outputs_optimisation_non_dominated,
            group_by=pareto_group_by,
        )
        if keep_sim_files == 'non-dominated':
            import shutil
            for (idx, row) in outputs_optimisation[~outputs_optimisation['pareto-optimal']].iterrows():
                sim_dir = row.get('simulation_directory')
                if isinstance(sim_dir, (str, os.PathLike)) and os.path.exists(sim_dir):
                    try:
                        shutil.rmtree(sim_dir)
                    except OSError:
                        # Best-effort clean-up (a file open in another program, for instance): what is left of the
                        # folder stays on the disk
                        pass
                outputs_optimisation.at[idx, 'simulation_directory'] = pd.NA
                outputs_optimisation.at[idx, 'simulation_output_csv_path'] = pd.NA
        elif keep_sim_files == 'none':
            remove_paths(created_since(existing_paths, *pyglob.glob(simulation_folders)))
            log_files = [log_file for log_base in log_bases
                         for log_file in pyglob.glob(f'{pyglob.escape(log_base)}_*.jsonl')]
            for log_file in log_files:
                try:
                    os.remove(log_file)
                except OSError:
                    pass
            outputs_optimisation['simulation_directory'] = pd.NA
            outputs_optimisation['simulation_output_csv_path'] = pd.NA

        if (
            keep_sim_files != 'none'
            and sim_files_extensions_normalized is not None
            and 'simulation_directory' in outputs_optimisation.columns
        ):
            cleanup_stats = self._cleanup_simulation_output_directories(
                sim_dirs=outputs_optimisation['simulation_directory'].tolist(),
                sim_files_extensions=sim_files_extensions_normalized,
                sim_files_policy=sim_files_policy_normalized,
            )
            if cleanup_stats['removed_files'] > 0:
                print(
                    '[run_optimisation] Simulation file cleanup applied '
                    f"(dirs={cleanup_stats['processed_dirs']}, removed_files={cleanup_stats['removed_files']}, "
                    f"errors={cleanup_stats['remove_errors']})."
                )

        if keep_df == 'non-dominated':
            outputs_optimisation = outputs_optimisation[outputs_optimisation['pareto-optimal']].copy()
            if len(epws) > 1:
                outputs_optimisation = outputs_optimisation.reset_index(drop=True)
        self._set_optimisation_outputs(outputs_optimisation_full=outputs_optimisation, outputs_optimisation_non_dominated=outputs_optimisation_non_dominated)
        self.outputs_optimisation.attrs['pareto_group_by'] = pareto_group_by
        self.outputs_optimisation.attrs['pareto_separate_by_epw'] = pareto_separate_by_epw
        self.outputs_optimisation.attrs['pareto_separate_by_idf'] = pareto_separate_by_idf
        if checkpoint_every_case or resume_requested:
            self.outputs_optimisation.attrs['checkpoint_path'] = checkpoint_path
        self._save_outputs_optimisation_full(out_dir=out_dir)
        self.epws = self.outputs_optimisation.attrs.get('epws', [])
        self.last_run_type = 'optimisation'
        self.evaluators = evaluators
        # Auto-apply category mapping if rules were previously set
        if getattr(self, 'epw_mapping_rules', {}) or getattr(self, 'idf_mapping_rules', {}):
            self.apply_category_mapping(df_types=['optimisation'])

        self._refresh_simulation_summary_after_results_change(
            df_source='optimisation',
            context='run_optimisation',
        )

        if export_summary_json:
            try:
                self.export_simulation_summary_json(
                    json_path=summary_json_path,
                    df_source='optimisation',
                    refresh=False,
                )
            except Exception as exc:
                warnings.warn(
                    f'Could not export optimisation simulation_summary JSON: {exc}',
                    UserWarning,
                )

        return self.outputs_optimisation

    def _build_full_optimisation_outputs_df(self, evaluator: EvaluatorEP, epwname: str) -> pd.DataFrame:
        """Build full optimisation-history dataframe from evaluator records/logs.

        Parameters
        ----------
        evaluator : EvaluatorEP
            Evaluator containing optimisation evaluation records.
        epwname : str
            EPW label assigned to produced rows.

        Returns
        -------
        pd.DataFrame
            Full evaluation-history dataframe including inputs, outputs,
            constraints, add_outputs, and simulation paths.

        Usage
        -----
        Internal helper used by `run_optimisation` to reconstruct full history.

        Examples
        --------
        full_df = self._build_full_optimisation_outputs_df(evaluator, epwname='Seville')
        """
        records = getattr(evaluator, '_optimisation_eval_records', [])
        if len(records) == 0:
            log_base = getattr(evaluator, '_optimisation_log_base', None)
            if log_base is not None:
                log_files = pyglob.glob(f'{pyglob.escape(log_base)}_*.jsonl')
                for log_file in log_files:
                    with open(log_file, 'r', encoding='utf-8') as logfile:
                        for line in logfile:
                            payload = json.loads(line)
                            records.append({
                                'inputs': tuple(payload['inputs']),
                                'results': tuple(payload['results']),
                                'sim_dir': payload['sim_dir'],
                                'add_outputs_values': tuple(payload.get('add_outputs_values', [])),
                                'error': payload.get('error'),
                            })
        input_names = evaluator.problem.names('inputs')
        output_names = evaluator.problem.names('outputs')
        constraint_names = evaluator.problem.names('constraints')
        add_output_names = [obj.name for obj in getattr(evaluator.problem, 'add_outputs', [])]
        rows = []
        for record in records:
            row = {}
            for (idx, input_name) in enumerate(input_names):
                row[input_name] = record['inputs'][idx]
            for (idx, output_name) in enumerate(output_names):
                row[output_name] = record['results'][idx]
            for (idx, constraint_name) in enumerate(constraint_names):
                row[constraint_name] = record['results'][len(output_names) + idx]
            add_values = list(record.get('add_outputs_values', ()))
            for (idx, add_output_name) in enumerate(add_output_names):
                row[add_output_name] = add_values[idx] if idx < len(add_values) else np.nan
            if record.get('error') is not None:
                row['simulation_error'] = record['error']
            if record['sim_dir'] is not None:
                row['simulation_directory'] = os.fspath(record['sim_dir'])
                row['simulation_output_csv_path'] = os.path.join(record['sim_dir'], 'eplusout.csv')
            else:
                row['simulation_directory'] = None
                row['simulation_output_csv_path'] = None
            row['epw'] = epwname
            rows.append(row)
        full_df = pd.DataFrame(rows)
        required_columns = ['simulation_directory', 'simulation_output_csv_path', 'epw']
        for col in required_columns:
            if col not in full_df.columns:
                full_df[col] = pd.Series(dtype=object)

        # Backward-compatible fallback for single-process paths where BESOS has
        # add_outputs_list available in-memory but eval records do not include them.
        try:
            if add_output_names and any(name not in full_df.columns for name in add_output_names) and getattr(evaluator.problem, 'add_outputs_list', None) is not None:
                full_df = evaluator.problem.overwrite_df(full_df)
        except (IndexError, KeyError, TypeError, ValueError) as error:
            # Never fail optimisation post-processing because add_outputs merge failed.
            missing = [name for name in add_output_names if name not in full_df.columns]
            warnings.warn(
                f"The additional outputs {missing} of the optimisation with the EPW '{epwname}' could not be added to "
                f'its results ({type(error).__name__}: {error}).',
                UserWarning,
            )
        return full_df

    @staticmethod
    def _make_match_key(df: pd.DataFrame, match_columns: list) -> pd.Series:
        """Build row-wise stable matching keys from selected columns.

        Parameters
        ----------
        df : pd.DataFrame
            Dataframe used to derive match keys.
        match_columns : list
            Column names used to compose the key.

        Returns
        -------
        pd.Series
            Pipe-joined normalized key for each dataframe row.

        Usage
        -----
        Internal helper for matching/merging optimisation result rows.

        Examples
        --------
        key = SimulationBase._make_match_key(df, ['epw', 'idf'])
        """
        key_df = df[match_columns].copy()
        for column in match_columns:
            if pd.api.types.is_numeric_dtype(key_df[column]):
                key_df[column] = key_df[column].astype(float).round(12)
            key_df[column] = key_df[column].astype(str)
        return key_df.apply(lambda row: '|'.join(row.values.tolist()), axis=1)

    def _annotate_pareto_status(
        self,
        outputs_optimisation_full: pd.DataFrame,
        outputs_optimisation: pd.DataFrame,
        group_by: Optional[list[str]] = None,
    ) -> pd.DataFrame:
        """Recomputes the Pareto front from scratch on the full evaluation history, grouped per EPW (or by
        ``group_by``), with the constraints of the problem.

        This approach is more reliable than matching against the final NSGA-II
        population (which only contains the last generation), avoiding both
        false negatives caused by points evaluated in earlier generations that
        are genuinely non-dominated, and floating-point matching issues.

        The evaluations are compared as Platypus does (see ``_pareto.non_dominated_mask``): an evaluation that
        meets the constraints dominates any that does not (a smaller total violation dominates a larger one), and
        the objectives decide between evaluations with the same violation. The evaluations whose objectives or
        constraints are not finite numbers are not pareto-optimal.

        Parameters
        ----------
        outputs_optimisation_full : pd.DataFrame
            All the evaluations, with a column for each objective and each constraint.
        outputs_optimisation : pd.DataFrame
            The non-dominated evaluations of the algorithm (not used: the front is computed again).
        group_by : list of str, optional
            The columns whose values make the groups with a front each ('epw' by default, if present).

        Returns
        -------
        pd.DataFrame
            ``outputs_optimisation_full`` with the column 'pareto-optimal'.

        Examples
        --------
        result = self._annotate_pareto_status(outputs_optimisation_full=..., outputs_optimisation=..., group_by=...)
        """
        if outputs_optimisation_full.empty:
            outputs_optimisation_full['pareto-optimal'] = pd.Series(dtype=bool)
            return outputs_optimisation_full
        output_names = list(self.problem.names('outputs'))
        constraint_names = list(self.problem.names('constraints'))
        missing = [name for name in constraint_names if name not in outputs_optimisation_full.columns]
        if missing:
            warnings.warn(f'The Pareto status ignores the constraints {missing}, which are not in the results.',
                          UserWarning)
            constraint_names = []
        if group_by is None:
            group_by = ['epw'] if 'epw' in outputs_optimisation_full.columns and outputs_optimisation_full['epw'].notna().any() else []
        group_by = [col for col in group_by if col in outputs_optimisation_full.columns]
        # By position, not by label: the index of the results may repeat labels
        working = outputs_optimisation_full.reset_index(drop=True)
        groups = working.groupby(group_by, sort=False, dropna=False) if group_by else [(None, working)]
        pareto_mask = np.zeros(len(working), dtype=bool)
        for (_, group) in groups:
            constraints = group[constraint_names].to_numpy() if constraint_names else None
            pareto_mask[group.index.to_numpy()] = non_dominated_mask(
                self.problem, group[output_names].to_numpy(), constraints)
        outputs_optimisation_full['pareto-optimal'] = pareto_mask
        return outputs_optimisation_full

    def _set_optimisation_outputs(self, outputs_optimisation_full: pd.DataFrame, outputs_optimisation_non_dominated: pd.DataFrame=None):
        """Store optimisation outputs and refresh derived path-index attributes.

        Parameters
        ----------
        outputs_optimisation_full : pd.DataFrame
            Full optimisation dataframe (dominated + non-dominated rows).
        outputs_optimisation_non_dominated : pd.DataFrame, optional
            Optional non-dominated subset used as fallback metadata source.

        Returns
        -------
        None
            Updates optimisation attributes on the simulation instance.

        Usage
        -----
        Internal helper called after optimisation run/load workflows.

        Examples
        --------
        self._set_optimisation_outputs(full_df, pareto_df)
        """
        if 'pareto-optimal' not in outputs_optimisation_full.columns:
            raise KeyError("Column 'pareto-optimal' is required in outputs_optimisation_full.")
        if 'simulation_output_csv_path' not in outputs_optimisation_full.columns:
            outputs_optimisation_full['simulation_output_csv_path'] = pd.NA
        if 'epw' not in outputs_optimisation_full.columns:
            outputs_optimisation_full['epw'] = pd.NA
        if outputs_optimisation_non_dominated is not None and 'epw' in outputs_optimisation_non_dominated.columns and outputs_optimisation_full['epw'].isna().all() and (len(outputs_optimisation_non_dominated['epw'].dropna().unique()) == 1):
            outputs_optimisation_full['epw'] = outputs_optimisation_non_dominated['epw'].dropna().iloc[0]
        if outputs_optimisation_full.empty and outputs_optimisation_non_dominated is not None:
            fallback_full = outputs_optimisation_non_dominated.copy()
            if 'pareto-optimal' not in fallback_full.columns:
                fallback_full['pareto-optimal'] = True
            if 'simulation_output_csv_path' not in fallback_full.columns:
                fallback_full['simulation_output_csv_path'] = pd.NA
            if 'simulation_directory' not in fallback_full.columns:
                fallback_full['simulation_directory'] = pd.NA
            outputs_optimisation_full = fallback_full
        if hasattr(self, 'problem') and hasattr(self.problem, 'names'):
            outputs_optimisation_full.attrs['parameters_names'] = self._get_all_input_names()
            outputs_optimisation_full.attrs['outputs_names'] = self.problem.names('outputs')
            outputs_optimisation_full.attrs['minimize_outputs'] = getattr(self.problem, 'minimize_outputs', [])
        elif hasattr(self, 'parameters_names') and hasattr(self, 'outputs_names'):
            outputs_optimisation_full.attrs['parameters_names'] = self.parameters_names + self._get_external_input_names()
            outputs_optimisation_full.attrs['outputs_names'] = self.outputs_names
            outputs_optimisation_full.attrs['minimize_outputs'] = getattr(self.problem, 'minimize_outputs', []) if hasattr(self, 'problem') else []
        self.outputs_optimisation = outputs_optimisation_full
        # New or loaded results are in J, even if the previous ones were normalised.
        self._invalidate_normalized_df_types(df_types=['optimisation'])
        self._discard_time_series_tables('optimisation')
        if 'epw' not in self.outputs_optimisation.columns:
            self.outputs_optimisation['epw'] = pd.NA
        self.optimisation_csv_paths_non_dominated = self.outputs_optimisation[self.outputs_optimisation['pareto-optimal']]['simulation_output_csv_path'].dropna().drop_duplicates().tolist()
        self.optimisation_csv_paths_non_dominated_by_epw = {}
        self.optimisation_csv_paths_dominated_by_epw = {}
        if 'epw' in outputs_optimisation_full.columns:
            non_dominated_df = outputs_optimisation_full[outputs_optimisation_full['pareto-optimal']].copy()
            dominated_df = outputs_optimisation_full[~outputs_optimisation_full['pareto-optimal']].copy()
            epws = sorted({str(epw) for epw in outputs_optimisation_full['epw'].dropna().unique().tolist()})
            for epw in epws:
                self.optimisation_csv_paths_non_dominated_by_epw[epw] = non_dominated_df.loc[non_dominated_df['epw'].astype(str) == epw, 'simulation_output_csv_path'].dropna().drop_duplicates().tolist()
                self.optimisation_csv_paths_dominated_by_epw[epw] = dominated_df.loc[dominated_df['epw'].astype(str) == epw, 'simulation_output_csv_path'].dropna().drop_duplicates().tolist()
        self.optimisation_csv_paths_dominated = outputs_optimisation_full[~outputs_optimisation_full['pareto-optimal']]['simulation_output_csv_path'].dropna().drop_duplicates().tolist()

    def _save_outputs_optimisation_full(self, out_dir: str):
        """Persist optimisation outputs to CSV/XLSX/PKL/JSON artifacts.

        Parameters
        ----------
        out_dir : str
            Destination directory for exported optimisation artifacts.

        Returns
        -------
        None
            Writes files and updates `self.outputs_optimisation_filepath`.

        Usage
        -----
        Internal helper used at the end of optimisation workflows.

        Examples
        --------
        self._save_outputs_optimisation_full(out_dir='optim_results')
        """
        import json
        import datetime
        timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        os.makedirs(out_dir, exist_ok=True)
        # Update the IDF backup with the exact building state used for this optimisation run
        self._save_idf_backup(label='pre_optimisation', out_dir=out_dir)
        # Embed the backup path and epws in attrs so they survive pickle serialisation
        self.outputs_optimisation.attrs['idf_backup_path'] = self.idf_backup_path
        self.outputs_optimisation.attrs['epws'] = getattr(self, 'epws', [])
        full_results_filename = f'outputs_optimisation_{timestamp}'
        full_results_path = os.path.join(out_dir, f'{full_results_filename}.csv')
        self.outputs_optimisation.to_csv(full_results_path, index=False)
        self.outputs_optimisation.to_excel(os.path.join(out_dir, f'{full_results_filename}.xlsx'), index=False)
        self.outputs_optimisation.to_pickle(os.path.join(out_dir, f'{full_results_filename}.pkl'))
        json_payload = {
            'attrs': self.outputs_optimisation.attrs,
            'data': self.outputs_optimisation.to_dict(orient='list'),
            'idf_backup_path': self.idf_backup_path,
        }
        with open(os.path.join(out_dir, f'{full_results_filename}.json'), 'w', encoding='utf-8') as f:
            json.dump(json_payload, f, indent=2, default=str)
        self.outputs_optimisation_filepath = full_results_path

    def load_outputs_optimisation(self, csv_path: str=None, pickle_path: str=None, json_path: str=None, hourly_csv_path: str=None, hourly_pickle_path: str=None, parameters_names: list=None, outputs_names: list=None, minimize_outputs: list=None) -> pd.DataFrame:
        """Loads full optimisation outputs (dominated + non-dominated) from a CSV, Pickle, or JSON file
        previously generated by :meth:`run_optimisation`, and rebuilds the related
        internal attributes without rerunning simulations.
        It also refreshes ``self.simulation_summary`` for quick inspection.
        
        :param csv_path: path to a CSV file with full optimisation outputs.
        :param pickle_path: path to a Pickle file with full optimisation outputs (recommended).
        :param json_path: path to a JSON file with full optimisation outputs (human-readable).
        :param hourly_csv_path: path to a CSV file with hourly optimisation outputs.
        :param hourly_pickle_path: path to a Pickle file with hourly optimisation outputs.
        :param parameters_names: optional list of parameter names to reconstruct the internal problem object.
        :param outputs_names: optional list of output names to reconstruct the internal problem object.
        :param minimize_outputs: optional list of booleans indicating if outputs should be minimized.
        :return: pandas DataFrame containing full optimisation outputs (dominated + non-dominated)
        
        Usage
        -----
        Use `SimulationBase.load_outputs_optimisation` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.load_outputs_optimisation(csv_path=..., pickle_path=..., json_path=..., ...)
        """
        target_path = pickle_path or json_path or csv_path or self.outputs_optimisation_filepath
        if target_path is None:
            raise ValueError('No path was provided and no previous outputs_optimisation file is available. Run run_optimisation first or provide a valid csv_path/pickle_path/json_path.')
        if pickle_path or str(target_path).endswith('.pkl') or str(target_path).endswith('.pickle'):
            outputs_optimisation = pd.read_pickle(target_path)
            # Restore idf_backup_path from attrs if it was embedded at save time
            _ibp = outputs_optimisation.attrs.get('idf_backup_path')
            if _ibp:
                self.idf_backup_path = _ibp
                print(f'  [info] idf_backup_path restored: {self.idf_backup_path}')
        elif json_path or str(target_path).endswith('.json'):
            import json
            with open(target_path, 'r', encoding='utf-8') as f:
                payload = json.load(f)
            outputs_optimisation = pd.DataFrame(payload['data'])
            for (k, v) in payload.get('attrs', {}).items():
                outputs_optimisation.attrs[k] = v
            # Restore the IDF backup path stored at save time
            if payload.get('idf_backup_path'):
                self.idf_backup_path = payload['idf_backup_path']
                print(f'  [info] idf_backup_path restored: {self.idf_backup_path}')
        else:
            outputs_optimisation = pd.read_csv(target_path)
        # The results of accim 0.x have the parameter names of accim 0.x, which are renamed
        outputs_optimisation = params_dicts.rename_legacy_parameter_columns(
            outputs_optimisation, 'The loaded results', category=UserWarning)
        if 'pareto-optimal' not in outputs_optimisation.columns:
            raise KeyError("Column 'pareto-optimal' not found in the provided file. Please load a file generated from outputs_optimisation.")
        self.outputs_optimisation_filepath = target_path
        self._set_optimisation_outputs(outputs_optimisation_full=outputs_optimisation)
        if hourly_pickle_path:
            self.outputs_optimisation_hourly = pd.read_pickle(hourly_pickle_path)
        elif hourly_csv_path:
            self.outputs_optimisation_hourly = pd.read_csv(hourly_csv_path)
        if hourly_pickle_path or hourly_csv_path:
            self.outputs_optimisation_hourly = params_dicts.rename_legacy_parameter_columns(
                self.outputs_optimisation_hourly, 'The loaded hourly results', category=UserWarning)
            self._invalidate_normalized_df_types(df_types=['optimisation_hourly'])
            # The groups that split_by stored for the replaced hourly table do not describe the new one.
            self.outputs_optimisation_hourly_by_category = None
        if parameters_names:
            parameters_names = [params_dicts.resolve_parameter_name(n) for n in parameters_names]
        parameters_names = parameters_names or outputs_optimisation.attrs.get('parameters_names')
        outputs_names = outputs_names or outputs_optimisation.attrs.get('outputs_names')
        minimize_outputs = minimize_outputs or outputs_optimisation.attrs.get('minimize_outputs')
        if parameters_names and outputs_names and not (hasattr(self, 'problem') and type(self.problem).__name__ != 'MockProblem'):

            class MockProblem:

                def __init__(self, inputs, outputs, minimize_flags):
                    self._inputs = inputs
                    self._outputs = outputs
                    self.minimize_outputs = minimize_flags

                def names(self, typ):
                    if typ == 'inputs':
                        return self._inputs
                    elif typ == 'outputs':
                        return self._outputs
            self.problem = MockProblem(parameters_names, outputs_names, minimize_outputs)
            self.parameters_names = parameters_names
            self.outputs_names = outputs_names
        self.epws = self.outputs_optimisation.attrs.get('epws', [])
        self.last_run_type = 'optimisation'
        # Re-apply category mapping if rules are already set on this instance
        if getattr(self, 'epw_mapping_rules', {}) or getattr(self, 'idf_mapping_rules', {}):
            self.apply_category_mapping(df_types=['optimisation'])
        # Re-apply epw_suffix_categories stored in attrs at add_epw_suffix_category time
        _suffix_cats = self.outputs_optimisation.attrs.get('epw_suffix_categories', {})
        if _suffix_cats:
            self.epw_suffix_categories = _suffix_cats
            if 'epw' in self.outputs_optimisation.columns:
                for _col, _rule in _suffix_cats.items():
                    _smap = _rule['suffix_map']
                    _fb   = _rule.get('fallback', 'historical')
                    self.outputs_optimisation[_col] = (
                        self.outputs_optimisation['epw'].apply(
                            lambda v: _smap.get(str(v).rsplit('_', 1)[-1], _fb)
                        )
                    )
            print(f'  [info] epw_suffix_categories restored: {list(_suffix_cats.keys())}')

        self._refresh_simulation_summary_after_results_change(
            df_source='optimisation',
            context='load_outputs_optimisation',
        )
        return self.outputs_optimisation
