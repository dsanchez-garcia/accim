"""The report, before a run, of its number of simulations, its time and the disk and memory that it needs.

The function ``preflight_report`` and the mixin with the methods that it calls, a base of
:class:`accim.parametric_and_optimisation.main.SimulationBase`.
"""

import os
from typing import Literal, Optional, Any
import pandas as pd


def preflight_report(
    simulation: Any,
    mode: Optional[Literal['auto', 'parametric', 'optimisation']] = 'auto',
    **kwargs,
) -> dict:
    """Convenience wrapper for interactive preflight diagnostics.
    
    Example::
    
        report = preflight_report(sim)  # auto mode
        print(report['recommendation'])
    
    Parameters
    ----------
    simulation : Any
        Session with the method preflight_report_parametric or preflight_report_optimisation.
    kwargs : Any
        Additional keyword arguments forwarded internally.
    
    Usage
    -----
    Use `preflight_report` within ACCIM parametric and optimisation workflows.
    """
    if simulation is None:
        raise TypeError('preflight_report expects a valid simulation instance.')

    mode_value = str(mode or 'auto').strip().lower()
    if mode_value not in {'auto', 'parametric', 'optimisation'}:
        raise ValueError("Argument 'mode' must be one of: 'auto', 'parametric', 'optimisation'.")

    supports_parametric = hasattr(simulation, 'preflight_report_parametric')
    supports_optimisation = hasattr(simulation, 'preflight_report_optimisation')

    if mode_value == 'parametric':
        if not supports_parametric:
            raise TypeError(
                "preflight_report(mode='parametric') expects an instance that "
                "implements 'preflight_report_parametric(...)'."
            )
        return simulation.preflight_report_parametric(**kwargs)

    if mode_value == 'optimisation':
        if not supports_optimisation:
            raise TypeError(
                "preflight_report(mode='optimisation') expects an instance that "
                "implements 'preflight_report_optimisation(...)'."
            )
        return simulation.preflight_report_optimisation(**kwargs)

    simulation_class_name = type(simulation).__name__.strip().lower()
    if supports_optimisation and ('optim' in simulation_class_name):
        return simulation.preflight_report_optimisation(**kwargs)
    if supports_parametric:
        return simulation.preflight_report_parametric(**kwargs)
    if supports_optimisation:
        return simulation.preflight_report_optimisation(**kwargs)

    raise TypeError(
        "preflight_report expects a simulation instance that implements "
        "'preflight_report_parametric(...)' or 'preflight_report_optimisation(...)'."
    )


class PreflightMixin:
    """The reports before a run (a base of ``SimulationBase``)."""

    @staticmethod
    def _get_system_resource_snapshot() -> dict:
        """Best-effort system snapshot for CPU/RAM-based recommendations.
        
        Usage
        -----
        Use `SimulationBase._get_system_resource_snapshot` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._get_system_resource_snapshot()
        """
        snapshot = {
            'logical_cpus': int(os.cpu_count() or 1),
            'total_ram_gb': None,
            'available_ram_gb': None,
        }

        try:
            if os.name == 'nt':
                import ctypes

                class _MemoryStatus(ctypes.Structure):
                    _fields_ = [
                        ('dwLength', ctypes.c_ulong),
                        ('dwMemoryLoad', ctypes.c_ulong),
                        ('ullTotalPhys', ctypes.c_ulonglong),
                        ('ullAvailPhys', ctypes.c_ulonglong),
                        ('ullTotalPageFile', ctypes.c_ulonglong),
                        ('ullAvailPageFile', ctypes.c_ulonglong),
                        ('ullTotalVirtual', ctypes.c_ulonglong),
                        ('ullAvailVirtual', ctypes.c_ulonglong),
                        ('ullAvailExtendedVirtual', ctypes.c_ulonglong),
                    ]

                mem_status = _MemoryStatus()
                mem_status.dwLength = ctypes.sizeof(_MemoryStatus)
                ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem_status))
                snapshot['total_ram_gb'] = round(mem_status.ullTotalPhys / (1024 ** 3), 1)
                snapshot['available_ram_gb'] = round(mem_status.ullAvailPhys / (1024 ** 3), 1)
            elif hasattr(os, 'sysconf'):
                page_size = int(os.sysconf('SC_PAGE_SIZE'))
                total_pages = int(os.sysconf('SC_PHYS_PAGES'))
                available_pages = int(os.sysconf('SC_AVPHYS_PAGES'))
                snapshot['total_ram_gb'] = round((page_size * total_pages) / (1024 ** 3), 1)
                snapshot['available_ram_gb'] = round((page_size * available_pages) / (1024 ** 3), 1)
        except (AttributeError, ImportError, OSError, ValueError):
            # Keep None values when runtime cannot provide RAM stats.
            pass

        return snapshot

    def preflight_report_parametric(
        self,
        df: Optional[pd.DataFrame] = None,
        epws: Optional[list] = None,
        target_batches: int = 60,
        verbose: bool = True,
    ) -> dict:
        """Builds a lightweight preflight report before calling
        :meth:`run_parametric_simulation`.
        
        The report focuses on:

        - plan shape/validation (missing columns, nulls, unknown IDF/EPW labels),
        - estimated number of simulation tasks,
        - duplicate task signatures,
        - conservative recommendations for ``processes`` and ``batch_size``.
        
        Parameters
        ----------
        df : Any
            Input dataframe used by this routine.
        epws : Any
            EPW files of the run; None (default) takes those of the session.
        target_batches : Any
            Number of batches in which to divide the run, from which the size recommended for them comes (60 by
            default).
        verbose : Any
            If True (default), the report is also printed.
        
        Usage
        -----
        Use `SimulationBase.preflight_report_parametric` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.preflight_report_parametric(df=..., epws=..., target_batches=..., ...)
        """
        import math

        if target_batches <= 0:
            raise ValueError("Argument 'target_batches' must be a positive integer.")

        if df is None:
            df = getattr(self, 'parameters_values_df', None)
        if df is None:
            raise ValueError(
                "No DataFrame was provided and 'self.parameters_values_df' is empty. "
                "Run a sampling method first or pass 'df'."
            )
        if not isinstance(df, pd.DataFrame):
            raise TypeError("Argument 'df' must be a pandas DataFrame.")

        plan_df = df.copy()
        if epws is None:
            epws = list(getattr(self, 'epws', []) or [])
        elif isinstance(epws, list):
            epws = list(epws)
        else:
            epws = [epws]
        epws = [str(epw) for epw in epws]

        problem_names_inputs = self._get_problem_input_names()
        missing_required_columns = [
            column for column in problem_names_inputs
            if column not in plan_df.columns
        ]
        null_counts_required_inputs = {
            column: int(plan_df[column].isna().sum())
            for column in problem_names_inputs
            if column in plan_df.columns
        }

        epw_counts_in_plan = {}
        if 'epw' in plan_df.columns:
            epw_counts_in_plan = (
                plan_df['epw']
                .fillna('<NA>')
                .astype(str)
                .value_counts(dropna=False)
                .to_dict()
            )

        idf_counts_in_plan = {}
        if 'idf' in plan_df.columns:
            idf_counts_in_plan = (
                plan_df['idf']
                .fillna('<NA>')
                .astype(str)
                .value_counts(dropna=False)
                .to_dict()
            )

        unknown_epws_in_plan = []
        if 'epw' in plan_df.columns and len(epws) > 0:
            unknown_epws_in_plan = sorted(
                set(plan_df['epw'].dropna().astype(str)) - set(epws)
            )

        allowed_idfs = []
        if len(getattr(self, 'buildings', []) or []) > 0:
            try:
                allowed_idfs = list(self._get_buildings_by_idf().keys())
            except Exception:
                allowed_idfs = []

        unknown_idfs_in_plan = []
        if len(getattr(self, 'buildings', []) or []) > 1 and 'idf' in plan_df.columns:
            unknown_idfs_in_plan = sorted(
                set(plan_df['idf'].dropna().astype(str)) - set(allowed_idfs)
            )

        prepare_error = None
        grouped_dfs = {}
        estimated_total_tasks = None
        duplicate_task_signatures = None

        if len(epws) == 0:
            prepare_error = 'No EPWs provided (pass epws=... or set self.epws before running).'
        elif len(missing_required_columns) == 0:
            try:
                grouped_dfs = self._prepare_dataframe_for_buildings(df=plan_df, epws=epws)
                estimated_total_tasks = 0
                for (_, df_for_idf) in grouped_dfs.items():
                    if 'epw' in df_for_idf.columns:
                        for epw in df_for_idf['epw'].drop_duplicates().tolist():
                            estimated_total_tasks += int(len(df_for_idf.loc[df_for_idf['epw'] == epw]))
                    else:
                        estimated_total_tasks += int(len(df_for_idf) * len(epws))

                signatures_seen = set()
                duplicate_task_signatures = 0
                for (idf_basename, df_for_idf) in grouped_dfs.items():
                    epws_for_idf = df_for_idf['epw'].drop_duplicates().tolist() if 'epw' in df_for_idf.columns else epws
                    for epw in epws_for_idf:
                        if 'epw' in df_for_idf.columns:
                            evaluator_input_df = df_for_idf.loc[df_for_idf['epw'] == epw, problem_names_inputs]
                        else:
                            evaluator_input_df = df_for_idf[problem_names_inputs]
                        for (_, row) in evaluator_input_df.iterrows():
                            signature = self._build_parametric_task_signature(
                                idf_basename=idf_basename,
                                epw=epw,
                                problem_names_inputs=problem_names_inputs,
                                row_dict=row.to_dict(),
                            )
                            if signature in signatures_seen:
                                duplicate_task_signatures += 1
                            else:
                                signatures_seen.add(signature)
            except Exception as exc:
                prepare_error = str(exc)

        system_snapshot = self._get_system_resource_snapshot()
        logical_cpus = max(1, int(system_snapshot.get('logical_cpus') or 1))
        available_ram_gb = system_snapshot.get('available_ram_gb')

        cpu_cap = max(1, logical_cpus - 1)
        if available_ram_gb is None:
            recommended_processes = max(1, min(cpu_cap, 2))
            min_batch_size = 20
            max_batch_size = 80
        elif available_ram_gb < 4:
            recommended_processes = 1
            min_batch_size = 10
            max_batch_size = 20
        elif available_ram_gb < 8:
            recommended_processes = min(cpu_cap, 2)
            min_batch_size = 20
            max_batch_size = 40
        elif available_ram_gb < 12:
            recommended_processes = min(cpu_cap, 3)
            min_batch_size = 30
            max_batch_size = 60
        else:
            recommended_processes = min(cpu_cap, 4)
            min_batch_size = 40
            max_batch_size = 120

        if estimated_total_tasks is None or estimated_total_tasks == 0:
            recommended_batch_size = min_batch_size
            estimated_n_batches = None
        else:
            tasks_per_target_batch = max(1, math.ceil(estimated_total_tasks / target_batches))
            recommended_batch_size = min(
                max(tasks_per_target_batch, min_batch_size),
                max_batch_size,
            )
            estimated_n_batches = int(math.ceil(estimated_total_tasks / recommended_batch_size))

        issues = []
        if len(missing_required_columns) > 0:
            issues.append('missing_required_columns')
        if any(v > 0 for v in null_counts_required_inputs.values()):
            issues.append('null_values_in_required_inputs')
        if len(unknown_epws_in_plan) > 0:
            issues.append('unknown_epws_in_plan')
        if len(unknown_idfs_in_plan) > 0:
            issues.append('unknown_idfs_in_plan')
        if prepare_error is not None:
            issues.append('prepare_dataframe_failed')

        report = {
            'status': 'ok' if len(issues) == 0 else 'check',
            'issues': issues,
            'rows_in_df': int(len(plan_df)),
            'estimated_total_tasks': int(estimated_total_tasks) if estimated_total_tasks is not None else None,
            'target_batches': int(target_batches),
            'estimated_n_batches': estimated_n_batches,
            'required_input_columns': list(problem_names_inputs),
            'missing_required_columns': missing_required_columns,
            'null_counts_required_inputs': null_counts_required_inputs,
            'duplicate_task_signatures': duplicate_task_signatures,
            'epws_for_run': epws,
            'allowed_idfs_for_run': allowed_idfs,
            'epw_counts_in_plan': epw_counts_in_plan,
            'idf_counts_in_plan': idf_counts_in_plan,
            'unknown_epws_in_plan': unknown_epws_in_plan,
            'unknown_idfs_in_plan': unknown_idfs_in_plan,
            'prepare_error': prepare_error,
            'system': system_snapshot,
            'recommendation': {
                'processes': int(recommended_processes),
                'batch_size': int(recommended_batch_size),
                'checkpoint_every_batch': True,
                'resume_from_checkpoint': True,
            },
            'recommended_run_kwargs': {
                'processes': int(recommended_processes),
                'batch_size': int(recommended_batch_size),
                'checkpoint_every_batch': True,
                'resume_from_checkpoint': True,
            },
        }

        if verbose:
            print('[preflight_report_parametric]')
            print(f"  Rows in plan          : {report['rows_in_df']}")
            print(f"  Estimated total tasks : {report['estimated_total_tasks']}")
            print(f"  Missing input cols    : {report['missing_required_columns']}")
            print(f"  Nulls in inputs       : {report['null_counts_required_inputs']}")
            print(f"  Unknown EPWs          : {report['unknown_epws_in_plan']}")
            print(f"  Unknown IDFs          : {report['unknown_idfs_in_plan']}")
            print(f"  Duplicate tasks       : {report['duplicate_task_signatures']}")
            print(
                '  System snapshot       : '
                f"CPUs={system_snapshot.get('logical_cpus')}, "
                f"RAM(total/free GB)={system_snapshot.get('total_ram_gb')}/{system_snapshot.get('available_ram_gb')}"
            )
            print(
                '  Recommended run       : '
                f"processes={report['recommendation']['processes']}, "
                f"batch_size={report['recommendation']['batch_size']}, "
                'checkpoint_every_batch=True, resume_from_checkpoint=True'
            )
            if prepare_error is not None:
                print(f'  Prepare error         : {prepare_error}')

        return report

    def preflight_report_optimisation(
        self,
        epws: Optional[list] = None,
        evaluations: int = 20,
        population_size: int = 10,
        processes: Optional[int] = None,
        keep_sim_files: Literal['all', 'non-dominated', 'none'] = 'all',
        verbose: bool = True,
    ) -> dict:
        """Builds a lightweight preflight report before calling
        :meth:`run_optimisation`.
        
        The report focuses on:

        - simulation budget estimation,
        - basic input validation (EPWs/processes),
        - conservative recommendations for CPU/RAM usage,
        - checkpoint-resume flags for safer long runs.
        
        Parameters
        ----------
        evaluations : Any
            Number of evaluations of the optimisation, as in run_optimisation (20 by default).
        population_size : Any
            Number of solutions of each generation, as in run_optimisation (10 by default).
        keep_sim_files : Any
            Boolean or mode flag controlling behaviour.
        verbose : Any
            If True (default), the report is also printed.
        
        Examples
        --------
        result = self.preflight_report_optimisation(epws=..., evaluations=..., population_size=..., ...)
        """
        from accim.parametric_and_optimisation.optimisation_progress import estimate_case_simulations

        if evaluations <= 0:
            raise ValueError("Argument 'evaluations' must be a positive integer.")
        if population_size <= 0:
            raise ValueError("Argument 'population_size' must be a positive integer.")
        if processes is not None and processes <= 0:
            raise ValueError("Argument 'processes' must be a positive integer when provided.")

        if epws is None:
            epws = list(getattr(self, 'epws', []) or [])
        elif isinstance(epws, list):
            epws = list(epws)
        else:
            epws = [epws]
        epws = [str(epw) for epw in epws]

        idf_identifiers = []
        try:
            idf_identifiers = list(self._get_buildings_by_idf().keys())
        except Exception:
            idf_identifiers = []

        n_cases = int(len(idf_identifiers) * len(epws))
        (sims_per_case, generations, _) = estimate_case_simulations(evaluations, population_size)
        estimated_total_simulations = int(sims_per_case * n_cases)

        system_snapshot = self._get_system_resource_snapshot()
        logical_cpus = max(1, int(system_snapshot.get('logical_cpus') or 1))
        available_ram_gb = system_snapshot.get('available_ram_gb')
        cpu_cap = max(1, logical_cpus - 1)

        if available_ram_gb is None:
            recommended_processes = max(1, min(cpu_cap, 2, population_size))
            recommended_population_cap = max(8, population_size)
            recommended_keep_sim_files_batch_size = 40
        elif available_ram_gb < 4:
            recommended_processes = 1
            recommended_population_cap = 4
            recommended_keep_sim_files_batch_size = 20
        elif available_ram_gb < 8:
            recommended_processes = min(cpu_cap, 2, population_size)
            recommended_population_cap = 8
            recommended_keep_sim_files_batch_size = 30
        elif available_ram_gb < 12:
            recommended_processes = min(cpu_cap, 3, population_size)
            recommended_population_cap = 12
            recommended_keep_sim_files_batch_size = 40
        else:
            recommended_processes = min(cpu_cap, 4, population_size)
            recommended_population_cap = 24
            recommended_keep_sim_files_batch_size = 60

        recommended_population_size = int(max(1, min(population_size, recommended_population_cap)))
        recommended_keep_sim_files = keep_sim_files
        if available_ram_gb is not None and available_ram_gb < 8 and keep_sim_files == 'all':
            recommended_keep_sim_files = 'none'

        issues = []
        notes = []
        if len(epws) == 0:
            issues.append('no_epws_configured')
        if len(idf_identifiers) == 0:
            issues.append('no_buildings_configured')
        if processes is not None and processes > population_size:
            issues.append('processes_exceed_population_size')
        if processes is not None and processes > recommended_processes:
            notes.append(
                f"Requested processes={processes} is above conservative recommendation={recommended_processes} for current RAM snapshot."
            )
        if keep_sim_files == 'non-dominated':
            notes.append(
                "keep_sim_files='non-dominated' may retain extra in-memory evaluation history to perform local Pareto cleanup."
            )

        report = {
            'run_type': 'optimisation',
            'status': 'ok' if len(issues) == 0 else 'check',
            'issues': issues,
            'notes': notes,
            'epws_for_run': epws,
            'idf_cases_for_run': idf_identifiers,
            'estimated_cases': n_cases,
            'evaluations': int(evaluations),
            'population_size': int(population_size),
            'estimated_generations_per_case': generations,
            'estimated_simulations_per_case': sims_per_case,
            'estimated_total_simulations': estimated_total_simulations,
            'requested_processes': None if processes is None else int(processes),
            'system': system_snapshot,
            'recommendation': {
                'processes': int(recommended_processes),
                'population_size': int(recommended_population_size),
                'keep_sim_files': recommended_keep_sim_files,
                'keep_sim_files_batch_size': int(recommended_keep_sim_files_batch_size),
                'checkpoint_every_case': True,
                'resume_from_checkpoint': True,
            },
            'recommended_run_kwargs': {
                'processes': int(recommended_processes),
                'keep_sim_files': recommended_keep_sim_files,
                'keep_sim_files_batch_size': int(recommended_keep_sim_files_batch_size),
                'checkpoint_every_case': True,
                'resume_from_checkpoint': True,
                'evaluations': int(evaluations),
                'population_size': int(population_size),
            },
        }

        if verbose:
            print('[preflight_report_optimisation]')
            print(f"  Cases (IDF x EPW)     : {report['estimated_cases']}")
            print(f"  Evaluations requested : {report['evaluations']}")
            print(f"  Population size       : {report['population_size']}")
            print(f"  Generations/case      : {report['estimated_generations_per_case']}")
            print(f"  Sims per case         : {report['estimated_simulations_per_case']}")
            print(f"  Estimated total sims  : {report['estimated_total_simulations']}")
            print(
                '  System snapshot       : '
                f"CPUs={system_snapshot.get('logical_cpus')}, "
                f"RAM(total/free GB)={system_snapshot.get('total_ram_gb')}/{system_snapshot.get('available_ram_gb')}"
            )
            print(
                '  Recommended run       : '
                f"processes={report['recommendation']['processes']}, "
                f"keep_sim_files={report['recommendation']['keep_sim_files']}, "
                f"keep_sim_files_batch_size={report['recommendation']['keep_sim_files_batch_size']}, "
                'checkpoint_every_case=True, resume_from_checkpoint=True'
            )
            if len(issues) > 0:
                print(f"  Issues                : {issues}")
            if len(notes) > 0:
                print(f"  Notes                 : {notes}")

        return report

    def estimate_optimisation_sims(self, evaluations: int, population_size: int, epws: list = None) -> int:
        """Estimates the maximum number of EnergyPlus simulations that will be run by
        :meth:`run_optimisation` **before** launching it.
        
        NSGA-II, the default algorithm, evaluates the whole initial population and then
        one generation of offspring at a time.  The stopping criterion ``evaluations`` is
        checked **between** generations, so the algorithm always completes the current
        generation before stopping.  The offspring are created in pairs (a crossover of
        two parents gives two children), so each generation after the first evaluates
        ``population_size`` rounded up to an even number: one simulation more than
        ``population_size`` when it is odd.  Therefore:
        
        .. code-block:: text
        
            offspring    = population_size rounded up to an even number
            sims_per_epw = population_size + offspring × ⌈(evaluations − population_size) / offspring⌉
            total_sims   = sims_per_epw × len(epws) × number of models
        
        For example, with ``population_size=3`` and ``evaluations=6``, NSGA-II runs
        3 + 4 = 7 simulations per EPW.
        
        Special case: if ``evaluations <= population_size`` the initial generation
        already reaches the budget, but it is always completed in full, so
        ``sims_per_epw`` equals ``population_size``.  Other algorithms may evaluate
        a different number of solutions per generation.
        
        :param evaluations: same value you will pass to :meth:`run_optimisation`
        :param population_size: same value you will pass to :meth:`run_optimisation`
        :param epws: same list you will pass to :meth:`run_optimisation`; those of the study by default. If the
            study has none, it takes these.
        :return: estimated total number of EnergyPlus simulations
        
        Usage
        -----
        Use `SimulationBase.estimate_optimisation_sims` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.estimate_optimisation_sims(evaluations=..., population_size=..., epws=...)
        """
        from accim.parametric_and_optimisation.optimisation_progress import estimate_case_simulations
        epws = list(epws if epws is not None else self.epws or [])
        (sims_per_epw, generations, offspring) = estimate_case_simulations(evaluations, population_size)
        models = max(1, len(self.buildings or []))
        total = sims_per_epw * len(epws) * models
        print('Estimated simulations\n'
              f'  evaluations    : {evaluations}\n'
              f'  population_size: {population_size}\n'
              + (f'  IDFs           : {models}\n' if models > 1 else '')
              + f"  EPWs           : {len(epws)} ({', '.join(epws)})\n"
              f'  sims per EPW   : {sims_per_epw}  ({generations} generation(s): {population_size} initial + '
              f'{generations - 1} x {offspring} offspring)\n'
              f'  TOTAL          : {total}')
        if not self.epws:
            self.epws = epws
        return total
