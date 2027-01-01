"""Core workflows for ACCIM parametric and optimisation simulations.

This module defines simulation session classes, worker helpers, and utility
functions for running EnergyPlus evaluations and post-processing results.

The methods of the classes are in the modules ``idf_outputs``, ``sampling``,
``categories``, ``summary``, ``checkpoints``, ``preflight``, ``optimisation``,
``comparison``, ``hourly``, ``csv_filter``, ``analysis`` and ``plotting``, as
mixins, and the function of the worker processes in ``worker``. The functions of
those modules that were in this one are still imported from it.

Usage
-----
Instantiate `ParametricSimulation` or `OptimisationSimulation` and run the
corresponding simulation methods.

Examples
--------
sim = ParametricSimulation(buildings=[idf], epws=['Seville.epw'], parameters_type='accim custom model')
sim.set_output_readers(df_output_meter=meters)      # a table with the columns key_name and frequency
sim.set_parameters(accis_params_dict={'custom_slope': (0.2, 0.4)}, use_default_values=True)
sim.set_problem()
sim.sampling_lhs(num_samples=10)
results = sim.run_parametric_simulation(out_dir='results')
"""

import os
import ntpath
import re
import hashlib
import importlib
import glob as pyglob
import gc
from typing import Literal, List, Union, Optional, Any, Sequence
import warnings
import functools
import itertools
import difflib
import numpy as np
import pandas as pd
import besos
from besos import sampling
from besos.evaluator import EvaluatorEP
import besos.optimizer as optimizer
from besos.parameters import RangeParameter, CategoryParameter
from besos.problem import EPProblem
from besos.objectives import VariableReader, MeterReader
from besos.IO_Objects import Objective
from besos import IDF_class
from accim.utils import print_available_outputs_mod, modify_timesteps, set_occupancy_to_always, remove_accents_in_idf, reduce_runtime, read_eso_using_readvarseso
from accim.utils.outputs import _outputs_without_schedule
from accim.parametric_and_optimisation.utils import (
    expand_to_hourly_dataframe,
    identify_hourly_columns,
    names_of_the_values,
    only_loaded_results,
    _DEFAULT_HOURLY_START_DATE,
    _auto_year_start_date,
)
from accim._deprecation import accepts_legacy_kwargs, warn_deprecated
from accim._interruption import SimulationPool, as_completed
from accim._stack_level import find_stack_level
import accim.sim.accis as accis
import accim.sim.apmv as apmv
from accim.sim.design_days import warn_mild_design_days
from accim.sim.ems.own_names import check_own_ems_names
from accim.sim.standards import registered_comfort_standards
import accim.parametric_and_optimisation.funcs_for_besos.param_accis as bf_accim
import accim.parametric_and_optimisation.funcs_for_besos.param_apmv as bf_apmv
import accim.parametric_and_optimisation.parameters as params
from accim.parametric_and_optimisation.analysis import AnalysisMixin
from accim.parametric_and_optimisation.plotting import PlottingMixin
from accim.parametric_and_optimisation.patches import (GlobalAllCapsDict, _error_text, without_failed_solutions, _ensure_run_building_writes_all_digits,
                                                       _ensure_run_energyplus_copies_in_idf,
                                                       _ensure_run_energyplus_runs_setpoint_hooks, _patched_eval_func,
                                                       _patched_to_platypus, _register_comfort_standards,
                                                       _without_setpoint_hooks)
from accim.parametric_and_optimisation.mn_filter import MNFilter, MNFilterMapping
from accim.parametric_and_optimisation.file_cleanup import (
    created_since, epw_label, find_moved_simulations, normalize_sim_file_cleanup_options, paths_beside, paths_in,
    prune_simulation_output_files, remove_paths, sim_file_policy_will_remove_extension)
from accim.parametric_and_optimisation._pareto import non_dominated_mask
from accim.parametric_and_optimisation.results_files import check_checkpoint, read_hourly_table, read_results
import accim.parametric_and_optimisation.params_dicts as params_dicts
import accim.parametric_and_optimisation.set_setpoints as set_setpoints
import accim.parametric_and_optimisation.sampling_plans as sampling_plans
# The parts of this module that have their own. Their names, and those imported above that only they use, stay here:
# other modules, the notebooks and the tests import them from main (tests/.../test_main_public_names.py)
from accim.parametric_and_optimisation.comparison import (
    compare_simulation_instances, _collect_pickle_files, _order_pickle_files, _resolve_reference_pickle,
    compare_latest_pickles_in_folders, compare_multiple_pickles_with_reference, ComparisonSessionMixin,
    ComparisonMixin,
)
from accim.parametric_and_optimisation.csv_filter import CsvFilterMixin
from accim.parametric_and_optimisation.hourly import HourlyTablesMixin
from accim.parametric_and_optimisation.categories import CategoriesMixin
from accim.parametric_and_optimisation.summary import SummaryMixin
from accim.parametric_and_optimisation.preflight import preflight_report, PreflightMixin
from accim.parametric_and_optimisation.sampling import _full_factorial_plan, SamplingMixin
from accim.parametric_and_optimisation.worker import (
    _check_parameters_can_be_sent, _check_readers_can_be_sent, _options_of_output, _serialize_output_func,
    _resolve_output_func, _readers_with_model_state, _problem_for_evaluator, _set_up_add_outputs,
    _tell_what_is_of_the_session, _restores_warning_filters, _run_single_evaluation_worker,
)
from accim.parametric_and_optimisation.idf_outputs import (
    get_rdd_file_as_df, parse_mtd_file, get_mdd_file_as_df, _readers_of_eso, IdfOutputsMixin,
)
from accim.parametric_and_optimisation.checkpoints import (
    _READER_SIGNATURE_FIELDS, _reader_signature, _reads_signature, _problem_signature, _signature_digest,
    CheckpointsMixin,
)
from accim.parametric_and_optimisation.optimisation import (
    _OPTIMISATION_ALGORITHMS, _REQUIRED_ALGORITHM_OPTIONS, _GENERATION_SIZE_OPTIONS, _NUMERIC_ONLY_ALGORITHMS,
    _MUTATION_ALGORITHMS, _check_optimisation_algorithm, MockProblem, OptimisationMixin,
)
allowed_output_freqs = Literal['timestep', 'hourly', 'daily', 'monthly', 'runperiod']

#: The columns that accim adds to the results of the parametric runs, whose names an output cannot have
_COLUMNS_OF_PARAMETRIC_RUNS = ('epw', 'idf', 'output_dir', 'simulation_error')
#: Those that accim and besos add to the results of the optimisations, besides them
_COLUMNS_OF_OPTIMISATIONS = ('pareto-optimal', 'simulation_directory', 'simulation_output_csv_path', 'violation')
# Default coefficients of the custom comfort model (comfort_standard 99), those of ASHRAE 55 with 80 % acceptability:
# the baseline of 'accim custom model' takes those that the parameters do not set, and AccimPredefModelsParamSim all.
# The keys are the names of the parameters (and of the arguments of accim.sim.accis.modify_accis).
_CUSTOM_MODEL_DEFAULTS = {'custom_slope': 0.31, 'custom_intercept': 17.8, 'custom_cooling_offset': 3.5,
                          'custom_heating_offset': -3.5, 'custom_cooling_upper_limit': 33.5,
                          'custom_cooling_lower_limit': 10, 'custom_heating_upper_limit': 33.5,
                          'custom_heating_lower_limit': 10}
# The parameters of the custom model that set the cooling and heating coefficients at once
_CUSTOM_MODEL_COMBINED_PARAMETERS = {name: params_dicts.COMBINED_PARAMETERS[name]
                                     for name in ('custom_offset', 'custom_upper_limit', 'custom_lower_limit')}


def _zones_without_coefficients(not_set: dict) -> str:
    """What ``set_parameters`` says of the zones without some coefficients of the custom model, if they are not all the
    zones of the study, or do not lack the same ones: '' otherwise.

    :param not_set: The coefficients that the zones of each model do not have, ``{model: {zone: [names]}}`` (the zone
        '' is all those of a model of accim 0.x).
    """
    if len({tuple(names) for zones in not_set.values() for names in zones.values()}) < 2:
        return ''
    every = {name for zones in not_set.values() for names in zones.values() for name in names}
    said = []
    for model, zones in not_set.items():
        with_the_same = {}
        for zone, names in zones.items():
            if names:
                with_the_same.setdefault(tuple(names), []).append(zone)
        said += [('all the zones' if own == [''] else f'the zones {own}') + f' of {model}'
                 + ('' if set(missing) == every else f" (only {', '.join(missing)})")
                 for missing, own in with_the_same.items()]
    return f". Only in {'; '.join(said)}: the other coefficients of the zones stay"


#: The names of the arguments of the classes in accim 0.x -> their names since accim 1.0.0 (those of accim.sim). The
#: old names keep working, with a DeprecationWarning.
_LEGACY_ARGUMENTS = {
    'output_keep_existing': 'keep_existing_outputs',
    'output_freqs': 'output_frequencies',
    'ScriptType': 'script_type',
    'SupplyAirTempInputMethod': 'supply_air_temp_input_method',
    'make_averages': 'add_building_averages',
    'debugging': 'debug_ems',
    'verbosemode': 'verbose',
    'Output_take_dataframe': 'outputs_dataframe',
    'EnergyPlus_version': 'energyplus_version',
    'VRFschedule': 'vrf_availability_schedule',
    'eer': 'vrf_eer',
    'cop': 'vrf_cop',
    'bypass_addAccis': 'bypass_add_accis',
    'use_dflt_values': 'use_default_values',
}
#: The names of the attributes of the classes in accim 0.x -> their names since accim 1.0.0 (deprecated aliases)
_LEGACY_ATTRIBUTES = {
    'ScriptType': 'script_type',
    'temp_ctrl': 'setpoint_type',
    'SupplyAirTempInputMethod': 'supply_air_temp_input_method',
    'output_keep_existing': 'keep_existing_outputs',
    'make_averages': 'add_building_averages',
    'output_freqs': 'output_frequencies',
    'bypass_addAccis': 'bypass_add_accis',
}


def _strip_idf_extension(file_name: str) -> str:
    """Return ``file_name`` without its '.idf' extension, whatever its case ('model.IDF' -> 'model')."""
    return file_name[:-len('.idf')] if file_name.lower().endswith('.idf') else file_name


def _backup_of_idf(backup_paths: Sequence, idf_basename: str) -> Optional[str]:
    """The backup (``SimulationBase._save_idf_backup``) of an IDF, or None if there is not one.

    The whole name of the IDF is compared, not a part of it: the backup of 'office_v2' is not one of 'office'. The
    files with another pattern of name are only taken if one alone contains the name of the IDF.

    Parameters
    ----------
    backup_paths : Sequence
        Paths of the backups of the loaded IDFs.
    idf_basename : str
        Name of the IDF, without folder.

    Returns
    -------
    str or None
        The path of the backup of the IDF.

    Usage
    -----
    Called by ``SimulationBase._iter_parametric_task_blueprints``.

    Examples
    --------
    path = _backup_of_idf(['out/accim_idf_backup_office_pre_parametric_20260101_120000.idf'], 'office')
    """
    name = re.escape(_strip_idf_extension(str(idf_basename)))
    # With the label of the runs first: without it, 'a_pre_parametric' would be the name of an IDF in the backup of 'a'
    for label in ('_pre_(parametric|optimisation)', ''):
        pattern = re.compile(rf'accim_idf_backup_{name}{label}_\d{{8}}_\d{{6}}\.idf', flags=re.IGNORECASE)
        named = [path for path in backup_paths if pattern.fullmatch(os.path.basename(path))]
        if named:
            return named[0]
    others = [path for path in backup_paths
              if not os.path.basename(path).lower().startswith('accim_idf_backup_')
              and re.search(rf'_{name}[_.]', os.path.basename(path), flags=re.IGNORECASE)]
    return others[0] if len(others) == 1 else None


class SimulationComparisonSession(ComparisonSessionMixin):
    """Stateful helper to compare simulation outputs and inspect reports via attributes.
    
    This class wraps the functional API and stores the latest comparison artifacts
    (inputs, outputs, reference matching, attrs and full report) for quick inspection.
    
    Usage
    -----
    Use `SimulationComparisonSession` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    obj = SimulationComparisonSession()
    """

    def __init__(
        self,
        input_columns: Optional[list[str]] = None,
        output_columns: Optional[list[str]] = None,
        ignore_columns: Optional[list[str]] = None,
        compare_attrs: bool = True,
        ignore_attr_keys: Optional[list[str]] = None,
        inputs_mismatch_strategy: Literal['strict', 'auto', 'nearest', 'row_order'] = 'auto',
        reference_columns: Optional[list[str]] = None,
        reference_max_distance: Optional[float] = None,
        equal_mode: Literal['strict', 'relaxed'] = 'strict',
        numeric_atol: float = 1e-6,
        numeric_rtol: float = 1e-5,
        max_examples: int = 5,
    ):
        """Initialize a stateful comparison session with reusable defaults.

        Parameters
        ----------
        input_columns : Optional[list[str]]
            Columns treated as simulation inputs for equality checks.
        output_columns : Optional[list[str]]
            Columns treated as simulation outputs for comparison.
        ignore_columns : Optional[list[str]]
            Columns excluded from comparison operations.
        compare_attrs : bool
            Whether to compare dataframe/object attrs in reports.
        ignore_attr_keys : Optional[list[str]]
            Attr keys excluded when `compare_attrs` is enabled (by default, `'idf_backup_path'`, `'sampling'`,
            `'constraints_names'` and `'constraint_bounds'`).
        inputs_mismatch_strategy : Literal['strict', 'auto', 'nearest', 'row_order']
            Strategy used when input rows are not aligned.
        reference_columns : Optional[list[str]]
            Optional columns used for row matching and diagnostics.
        reference_max_distance : Optional[float]
            Optional threshold for nearest-reference matching.
        equal_mode : Literal['strict', 'relaxed']
            Equality policy for comparison checks.
        numeric_atol : float
            Absolute tolerance for numeric relaxed comparisons.
        numeric_rtol : float
            Relative tolerance for numeric relaxed comparisons.
        max_examples : int
            Maximum mismatch examples stored in reports.

        Returns
        -------
        None
            Initializes session state and empty history containers.

        Usage
        -----
        Create one session and reuse it across multiple comparisons.

        Examples
        --------
        session = SimulationComparisonSession(equal_mode='relaxed')
        """
        self.input_columns = input_columns
        self.output_columns = output_columns
        self.ignore_columns = ignore_columns
        self.compare_attrs = compare_attrs
        self.ignore_attr_keys = ignore_attr_keys
        self.inputs_mismatch_strategy = inputs_mismatch_strategy
        self.reference_columns = reference_columns
        self.reference_max_distance = reference_max_distance
        self.equal_mode = equal_mode
        self.numeric_atol = numeric_atol
        self.numeric_rtol = numeric_rtol
        self.max_examples = max_examples

        self.last_operation: Optional[str] = None
        self.last_report: Optional[dict] = None
        self.last_comparison: Optional[dict] = None
        self.last_schema: Optional[dict] = None
        self.last_inputs: Optional[dict] = None
        self.last_outputs: Optional[dict] = None
        self.last_reference: Optional[dict] = None
        self.last_attrs: Optional[dict] = None
        self.last_report_path: Optional[str] = None
        self.last_left_source: Optional[str] = None
        self.last_right_source: Optional[str] = None
        self._last_left_input: Optional[Union[Any, pd.DataFrame, str, os.PathLike]] = None
        self._last_right_input: Optional[Union[Any, pd.DataFrame, str, os.PathLike]] = None
        self.last_output_changes: Optional[dict] = None
        self.last_output_changes_by_case: Optional[pd.DataFrame] = None
        self.last_output_changes_by_categories: Optional[pd.DataFrame] = None
        self.history: list[dict] = []

class SimulationBase(ComparisonMixin, CsvFilterMixin, HourlyTablesMixin, CategoriesMixin, SummaryMixin,
                     PreflightMixin, SamplingMixin, IdfOutputsMixin, CheckpointsMixin, OptimisationMixin,
                     AnalysisMixin, PlottingMixin):
    """Base class for parametric simulations and multi-objective optimization.
    
    Contains shared functionality for managing buildings, EPWs, parameters, outputs,
    and IDF backup operations. Subclasses should override simulation-specific methods.
    
    .. versionadded:: 0.8.0
        Introduced as the shared base class for dedicated parametric and
        optimisation workflows.
    
    Usage
    -----
    Use `SimulationBase` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    obj = SimulationBase()
    """

    #: How eppy writes the models of the simulations (the argument ``idf_writer``; since accim 1.2.0)
    idf_writer = 'eppy_units_table'

    @accepts_legacy_kwargs(_LEGACY_ARGUMENTS)
    def __init__(
            self,
            buildings: Union[Any, List] = None,
            epws: list = None,
            parameters_type: Literal['accim custom model', 'accim predefined model', 'apmv setpoints', 'epmv setpoints',
                                     'set setpoints', 'sun2026 setpoints', 'athb setpoints', 'pmv hook setpoints',
                                     None] = None,
            output_type: Literal['standard', 'custom', 'detailed', 'simplified'] = 'standard',
            keep_existing_outputs: bool = True,
            output_frequencies: List[allowed_output_freqs] = ['hourly'],
            script_type: Literal['vrf_mm', 'vrf_ac', 'ex_ac'] = 'vrf_mm',
            supply_air_temp_input_method: Literal['temperature difference', 'supply air temperature'] = 'temperature difference',
            add_building_averages: bool = False,
            debug_ems: bool = False,
            verbose: bool = True,
            # Keep these defaults synchronized with the defaults of accis.add_accis_to_idf.
            outputs_dataframe: pd.DataFrame = None,
            energyplus_version: str = None,
            vrf_availability_schedule: str = 'On 24/7',
            vrf_eer: float = 2,
            vrf_cop: float = 2.1,
            hvac_zone_map: dict = None,
            bypass_add_accis: bool = False,
            building: Any = None,
            accim_results_root: Optional[str] = None,
            remove_output_tables: bool = True,
            existing_hvac_operative_temperature_control: bool = True,
            existing_hvac_availability_schedule: Optional[str] = None,
            existing_hvac_widen_outdoor_temperature_limits: bool = False,
            existing_hvac_ideal_loads_backup: bool = False,
            existing_hvac_radiant_setpoints: bool = True,
            report_long_term_discomfort: bool = False,
            long_term_range: Optional[Sequence[Any]] = None,
            setpoints_arguments: Optional[dict] = None,
            idf_writer: str = 'eppy_units_table',
    ):
        """Initialize the simulation base instance.
        
        :param buildings: the besos.IDF_class returned from method get_building(idfpath). The objects that read files
            with relative paths, such as those of a Schedule:File or of a Table:Lookup, get the absolute paths of those
            files, in the current folder or in that of the model, where EnergyPlus looks for them, since the simulations
            run copies of the models in other folders (:func:`accim.sim.schedule_files.absolute_schedule_files`; since
            accim 1.2.0; before, EnergyPlus stopped with an error such as ``Schedule:File="...", File Name: "..." not
            found``). Those of the current folder keep their relative paths if EnergyPlus may not open the absolute
            ones (with an accent or a comma): the simulations have to run from the same current folder. A warning names
            the files that are not there, with their objects.
        :param epws: a list of .epw filenames
        :param parameters_type: to specify the type of parameters that should be used: 'accim predefined model',
            'accim custom model', 'apmv setpoints', 'epmv setpoints' or, since accim 1.2.0, 'set setpoints' (the
            setpoints of the standard effective temperature, SET:
            :func:`accim.sim.comfort_hooks.apply_set_setpoints`), 'sun2026 setpoints' (comfort standard 24, INT
            Sun2026 SET: :func:`accim.sim.comfort_hooks.apply_sun2026_setpoints`), 'athb setpoints' (the setpoints
            of the adaptive thermal heat balance, ATHB: :func:`accim.sim.comfort_hooks.apply_athb_setpoints`) and
            'pmv hook setpoints' (the PMV of Fanger as temperature setpoints of the ACCIS:
            :func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`; the setpoints of the aPMV and of the ePMV of
            :mod:`accim.sim.apmv`, which need no hook, are those of 'apmv setpoints' and 'epmv setpoints'). With the
            last four, the models get
            the ACCIS, as with the accim predefined and custom models and with the same arguments, and then those
            setpoints, which a hook of the backend of the Python API of EnergyPlus gives to the ACCIS in each
            timestep: each of their simulations runs with that backend and the hook, in its own process, and takes
            longer than with EnergyPlus alone (1.7 times in a year of the sample model with 'set setpoints', and 13
            to 14 times with 'sun2026 setpoints'; they need pythermalcomfort and a model of EnergyPlus 24.2 or
            later). The models of 'sun2026 setpoints' and of 'set setpoints' prepared with the fallback of the EMS
            (``setpoints_arguments={'ems_fallback': True}``; with 'set setpoints', also ``'method': 'bisection'`` and
            ``'tr_mode': 'zone'``, with the occupants of the People objects) need no hook, and are simulated as those
            of the other parameters types. See :mod:`accim.parametric_and_optimisation.set_setpoints`.
        :param output_type: to specify the outputs that are going to be requested
        :param keep_existing_outputs: to keep or remove existing outputs
        :param output_frequencies: output frequency specification
        :param script_type: 'vrf_mm', 'vrf_ac', or 'ex_ac'
        :param supply_air_temp_input_method: supply air temperature input method
        :param add_building_averages: to make average outputs
        :param debug_ems: True to make EnergyPlus write the EDD file of the EMS (for debugging).
        :param verbose: True to print addAccis progress messages
        :param outputs_dataframe: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param energyplus_version: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_availability_schedule: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_eer: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_cop: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param hvac_zone_map: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param bypass_add_accis: True to skip the internal addAccis execution. With 'set setpoints', 'sun2026
            setpoints', 'athb setpoints' and 'pmv hook setpoints', the models then have the ACCIS already: those that
            also have the setpoints (prepared with ``apply_set_setpoints``, ``apply_sun2026_setpoints``,
            ``apply_athb_setpoints`` or ``apply_pmv_hook_setpoints`` of accim 1.2.0 or later, whose arguments they
            keep) are simulated as they are, and the others get the setpoints (``setpoints_arguments``).
        :param building: legacy alias for buildings, accepted for backward compatibility
        :param accim_results_root: optional base directory used to resolve relative
            out_dir paths for simulation outputs.
        :param remove_output_tables: when True, removes Output:Table:Monthly and
            Output:Table:Annual objects from each IDF during initialization.
        :param existing_hvac_operative_temperature_control: forwarded to ``accim.sim.accis.add_accis_to_idf``
            (script type 'ex_ac').
        :param existing_hvac_availability_schedule: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_widen_outdoor_temperature_limits: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_ideal_loads_backup: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_radiant_setpoints: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param report_long_term_discomfort: forwarded to ``accim.sim.accis.add_accis_to_idf``: True to add the outputs
            of the long-term discomfort of each zone and of the building (``Hours Above Upper Limit_<zone>``,
            ``Degree Hours Above Upper Limit_<zone>``..., :mod:`accim.sim.ems.long_term_discomfort`), which the
            reducers ``hours_outside_range`` and ``degree_hours`` of
            :mod:`accim.parametric_and_optimisation.objectives` read (accim predefined and custom models). With
            'apmv setpoints' and 'epmv setpoints', True adds the PPD-weighted hours of each zone instead, Method C of
            CEN/TR 16798-2 (``PPD Weighted Hours_<zone>``, ``report_ppd_weighted_hours`` of the functions of
            :mod:`accim.sim.apmv`), which the reducer ``ppd_weighted_hours`` reads.
        :param long_term_range: forwarded to ``accim.sim.accis.add_accis_to_idf``, with
            ``report_long_term_discomfort``: None (the default) for the range of the setpoints without the
            tolerance, or ``('en16798', category)`` or ``('en16798', category, building_type)`` for the constant
            limits of EN 16798-1:2019, Table B.2, the same for all the comfort standards of the plan, or
            `('en16798_seasonal', category, building_type)` for the ranges of the heating and cooling seasons of
            its Table B.5, by the running mean outdoor temperature of each timestep
            (:func:`accim.sim.ems.long_term_discomfort.long_term_limits`); a ``ValueError`` with 'apmv setpoints'
            and 'epmv setpoints', whose range is that of their setpoints.
        :param setpoints_arguments: with 'set setpoints', 'sun2026 setpoints', 'athb setpoints' and 'pmv hook
            setpoints' (since accim 1.2.0), a dictionary
            with the arguments of the function that prepares the models (``apply_set_setpoints``,
            ``apply_sun2026_setpoints``, ``apply_athb_setpoints`` or ``apply_pmv_hook_setpoints``, but for the model
            and ``output_frequencies``), the values of the models that
            the parameters of the study do not change: for instance ``{'set_cooling_setpoint': 27,
            'set_heating_setpoint': 21, 'met': 1.1, 'clo': 0.5, 'air_speed': 0.1}`` (the setpoints of 'set setpoints'
            have no defaults), ``{'comfort_mode': 1, 'ems_fallback': True}``, ``{'met': 1.2, 'clo': 0.7}`` (the
            occupants of the ATHB) or ``{'met': 1.2, 'clo': 0.6, 'air_speed': 0.1}`` (those of the PMV of the hook,
            which reads them from the People objects by default: the parameters ``pmv_hook_met``, ``pmv_hook_clo``
            and ``pmv_hook_air_speed`` need numbers of them). None (the default) for the defaults
            of the function, and, with ``bypass_add_accis=True``, for the models that already have the setpoints. A
            ``ValueError`` with the other parameters types.
        :param idf_writer: how eppy writes the models of the simulations (since accim 1.2.0): the copies that BESOS
            simulates, in this process and in those of the parallel simulations, their backups and the copies of the
            test simulations. 'eppy_units_table' (the default) writes them with the units of the fields read from a
            table, which with eppy 0.6 writes the same files in a fraction of the time
            (:func:`accim.sim.accis.units_from_table`: some 34 s less for each simulation of the sample model);
            'eppy', with eppy as it is.

        Usage
        -----
        Use `SimulationBase.__init__` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        obj = SimulationBase(buildings=..., epws=..., parameters_type=..., ...)
        """
        if buildings is None and building is not None:
            buildings = building

        if not isinstance(remove_output_tables, bool):
            raise TypeError("Argument 'remove_output_tables' must be a boolean value.")
        self.idf_writer = accis.check_idf_writer(idf_writer)

        self.building = buildings[0] if isinstance(buildings, list) and len(buildings) > 0 else buildings
        self.buildings = buildings if isinstance(buildings, list) else ([buildings] if buildings is not None else [])
        # The simulations run copies of the models in other folders, where EnergyPlus would not find the files of their
        # relative paths
        from accim.sim.schedule_files import absolute_schedule_files, missing_files_message
        for b in self.buildings:
            if hasattr(b, 'idfobjects'):
                missing_files = missing_files_message(b)
                if missing_files:
                    warnings.warn(f'{missing_files} The simulations fail if EnergyPlus does not find them.',
                                  UserWarning, stacklevel=find_stack_level())
                absolute_schedule_files(b, run_folder=os.getcwd())
        self.epws = epws if isinstance(epws, list) else ([epws] if epws is not None else [])
        # Copy to avoid sharing (and mutating) the default list across instances.
        self.output_frequencies = list(output_frequencies) if isinstance(output_frequencies, (list, tuple)) else output_frequencies
        self.parameters_type = parameters_type
        self.remove_output_tables = remove_output_tables
        # The output readers of the problem (set_output_readers); set_problem() also works without them
        self.sim_outputs = None
        self.outputs_inventory_initial_ = self.scan_output_objects(idf_scope='all') if len(self.buildings) > 0 else {}
        self.outputs_duplicates_initial_ = self.autocorrect_output_duplicates(idf_scope='all', warn=True) if len(self.buildings) > 0 else {}
            
        is_accim_predef_model = False
        is_accim_custom_model = False
        is_apmv_setpoints = False
        is_epmv_setpoints = False
        is_set_setpoints = False
        is_sun2026_setpoints = False
        is_athb_setpoints = False
        is_pmv_hook_setpoints = False
        if parameters_type == 'accim custom model':
            setpoint_type = 'temperature'
            is_accim_custom_model = True
        elif parameters_type == 'accim predefined model':
            setpoint_type = 'temperature'
            is_accim_predef_model = True
        elif parameters_type == 'apmv setpoints':
            setpoint_type = 'PMV'
            is_apmv_setpoints = True
        elif parameters_type == 'epmv setpoints':
            setpoint_type = 'PMV'
            is_epmv_setpoints = True
        elif parameters_type == 'set setpoints':
            # The setpoints of the SET are given to the ACCIS with temperature setpoints (since accim 1.2.0)
            setpoint_type = 'temperature'
            is_set_setpoints = True
        elif parameters_type == 'sun2026 setpoints':
            setpoint_type = 'temperature'
            is_sun2026_setpoints = True
        elif parameters_type == 'athb setpoints':
            # The setpoints of the ATHB and of the PMV of the hook are temperature setpoints of the ACCIS too
            setpoint_type = 'temperature'
            is_athb_setpoints = True
        elif parameters_type == 'pmv hook setpoints':
            setpoint_type = 'temperature'
            is_pmv_hook_setpoints = True
        elif parameters_type is None:
            setpoint_type = None
        else:
            raise KeyError(f'String {parameters_type} entered in argument parametric_simulation_type is not supported. Valid strings are: "accim custom model", "accim predefined model", "apmv setpoints", "epmv setpoints", "set setpoints", "sun2026 setpoints", "athb setpoints" or "pmv hook setpoints".')
        # The setpoints that a hook gives to the ACCIS: those of the SET and of comfort standard 24, and those of the
        # ATHB and of the PMV of the hook
        is_hook_setpoints = is_set_setpoints or is_sun2026_setpoints or is_athb_setpoints or is_pmv_hook_setpoints
        # The arguments of those setpoints (a ValueError if they are given with another parameters type)
        setpoints_arguments = set_setpoints.check_setpoints_arguments(parameters_type, setpoints_arguments)
        allowed_script_types = ['vrf_mm', 'vrf_ac', 'ex_ac']
        if script_type not in allowed_script_types:
            raise ValueError(f'Invalid script_type: {script_type}. Allowed values are: {allowed_script_types}')
        allowed_supply_air_temp_input_methods = ['temperature difference', 'supply air temperature']
        if supply_air_temp_input_method not in allowed_supply_air_temp_input_methods:
            raise ValueError(f'Invalid supply_air_temp_input_method: {supply_air_temp_input_method}. Allowed values are: {allowed_supply_air_temp_input_methods}')
        allowed_output_type = ['standard', 'custom', 'detailed', 'simplified']
        if output_type not in allowed_output_type:
            raise ValueError(f'Invalid output_type: {output_type}. Allowed values are: {allowed_output_type}')
        if is_hook_setpoints:
            # Before the models are changed: those that already have the setpoints of a hook, and the setpoints of
            # the SET that have no defaults
            set_setpoints.check_buildings(self.buildings, parameters_type, setpoints_arguments, bypass_add_accis)
        if is_accim_custom_model or is_accim_predef_model or is_hook_setpoints:
            self.script_type = script_type
            self.setpoint_type = setpoint_type
            self.supply_air_temp_input_method = supply_air_temp_input_method
            self.keep_existing_outputs = keep_existing_outputs
            self.output_type = output_type
            self.add_building_averages = add_building_averages
            keep_existing_on_init = True
            if keep_existing_outputs is False:
                warnings.warn(
                    'During class initialization, existing output objects are preserved by design. '
                    'Use clear_outputs(...) later if you want to remove them explicitly.', stacklevel=find_stack_level()
                )
            if not bypass_add_accis:
                def add_accis_and_defaults(model):
                    # (add_accis_to_idf keeps the arguments of a model that already has the ACCIS)
                    had_accis = bf_accim.has_accis(model)
                    accis.add_accis_to_idf(
                        model,
                        script_type=script_type,
                        supply_air_temp_input_method=supply_air_temp_input_method,
                        output_type=output_type,
                        output_frequencies=output_frequencies,
                        keep_existing_outputs=keep_existing_on_init,
                        outputs_dataframe=outputs_dataframe,
                        energyplus_version=energyplus_version,
                        setpoint_type=setpoint_type,
                        vrf_availability_schedule=vrf_availability_schedule,
                        verbose=verbose,
                        vrf_eer=vrf_eer,
                        vrf_cop=vrf_cop,
                        add_building_averages=add_building_averages,
                        debug_ems=debug_ems,
                        hvac_zone_map=hvac_zone_map,
                        existing_hvac_operative_temperature_control=existing_hvac_operative_temperature_control,
                        existing_hvac_availability_schedule=existing_hvac_availability_schedule,
                        existing_hvac_widen_outdoor_temperature_limits=existing_hvac_widen_outdoor_temperature_limits,
                        existing_hvac_ideal_loads_backup=existing_hvac_ideal_loads_backup,
                        existing_hvac_radiant_setpoints=existing_hvac_radiant_setpoints,
                        report_long_term_discomfort=report_long_term_discomfort,
                        long_term_range=long_term_range,
                    )
                    if not had_accis:
                        # The arguments that the parameters do not vary have the defaults of AddAccis (2026-12-29)
                        bf_accim.set_default_arguments(model)

                models = buildings if isinstance(buildings, list) else [buildings]
                without_accis = [b for b in models if not bf_accim.has_accis(b)]
                for b in models:
                    # Before the model changes: its own EMS objects with the names of those of accim, also of those of
                    # the defaults (the automatic opening of the windows), which add_accis_to_idf does not write
                    check_own_ems_names(b, add_accis_and_defaults)
                    add_accis_and_defaults(b)
                bf_accim.warn_of_openings(without_accis)
            if is_hook_setpoints:
                # The models with the ACCIS get the setpoints (those that already have them are left as they are)
                set_setpoints.apply_setpoints(self.buildings, parameters_type, setpoints_arguments,
                                              self.output_frequencies)
                # pythermalcomfort and the EnergyPlus version, before the simulations of the models that need the hook
                models_with_hook = set_setpoints.check_hook_backend(self.buildings, parameters_type)
                if models_with_hook and verbose:
                    print(f'The setpoints of {len(models_with_hook)} of the {len(self.buildings)} models are those of '
                          f'a hook of the Python API of EnergyPlus: each of their simulations runs with the API '
                          f'backend of accim in its own process, and takes longer than with EnergyPlus alone (time '
                          f'one simulation before a large study).')
        elif is_apmv_setpoints or is_epmv_setpoints:
            if long_term_range is not None:
                raise ValueError("long_term_range is the range of the temperature setpoints of the ACCIS: with "
                                 "'apmv setpoints' and 'epmv setpoints', report_long_term_discomfort=True counts the "
                                 "PPD-weighted hours (Method C) with their own setpoints.")
            apply_setpoints = apmv.apply_apmv_setpoints if is_apmv_setpoints else apmv.apply_epmv_setpoints
            # Method C of CEN/TR 16798-2 is the long-term discomfort of the setpoints based on the PMV
            report_ppd_weighted_hours = report_long_term_discomfort
            if not bypass_add_accis:
                # A model of the ACCIS whose zones have hvac_off_with_windows_open or mixed_mode_control cannot get
                # these setpoints (accim.sim.ems.thermal_comfort_zones, 2026-12-26): every model is looked at before the
                # first one changes
                from accim.sim.ems.thermal_comfort_zones import check_thermostats, model_label
                for b in (buildings if isinstance(buildings, list) else [buildings]):
                    if hasattr(b, 'idfobjects'):
                        check_thermostats(b, 'the setpoints based on the PMV', where=model_label(b))
                if isinstance(buildings, list):
                    for b in buildings:
                        apply_setpoints(building=b, output_frequencies=output_frequencies,
                                        report_ppd_weighted_hours=report_ppd_weighted_hours)
                else:
                    apply_setpoints(building=buildings, output_frequencies=output_frequencies,
                                    report_ppd_weighted_hours=report_ppd_weighted_hours)
            print('Arguments output_type, keep_existing_outputs, script_type, and supply_air_temp_input_method are only used in accim predefined and custom models, therefore these will not have any effect in this case.')
        elif parameters_type is None:
            self.script_type = None
            self.setpoint_type = None
            self.supply_air_temp_input_method = None
            self.keep_existing_outputs = None
            self.output_type = None
            self.add_building_averages = None
        self.is_accim_custom_model = is_accim_custom_model
        self.is_accim_predef_model = is_accim_predef_model
        self.is_apmv_setpoints = is_apmv_setpoints
        self.is_epmv_setpoints = is_epmv_setpoints
        self.is_set_setpoints = is_set_setpoints
        self.is_sun2026_setpoints = is_sun2026_setpoints
        self.is_athb_setpoints = is_athb_setpoints
        self.is_pmv_hook_setpoints = is_pmv_hook_setpoints
        self.is_hook_setpoints = is_hook_setpoints
        self.setpoints_arguments = dict(setpoints_arguments)
        self.bypass_add_accis = bypass_add_accis

        for b in self.buildings:
            self._ensure_output_control_files_for_building(b)
            if self.remove_output_tables:
                self._remove_tabular_outputs_for_building(b)

        self.outputs_inventory_after_injection_ = self.scan_output_objects(idf_scope='all') if len(self.buildings) > 0 else {}
        self.outputs_duplicates_after_injection_ = self.autocorrect_output_duplicates(idf_scope='all', warn=True) if len(self.buildings) > 0 else {}
        self.last_run_type = None
        self.simulation_summary: Optional[dict] = None
        # Save an initial IDF backup right after addAccis/apply_apmv_setpoints so the
        # modified IDF (with EMS scripts and outputs already injected) is always
        # recoverable, even if run_parametric_simulation / run_optimisation are not called yet.
        self.idf_backup_path: str = None
        self.accim_results_root = self._normalize_results_root_path(accim_results_root)
        # NOTE: IDF backup is deferred until run_parametric_simulation /
        # run_optimisation are called, so the backup is always written to the
        # results folder (out_dir) rather than creating a separate
        # 'accim_idf_backups' directory in the working directory.

    @staticmethod
    def _normalize_results_root_path(path_value: Optional[Union[str, os.PathLike]]) -> Optional[str]:
        """Normalize optional root paths used to resolve relative output directories.
        
        Parameters
        ----------
        path_value : Any
            Path-like value used by this routine.
        
        Usage
        -----
        Use `SimulationBase._normalize_results_root_path` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._normalize_results_root_path(path_value=...)
        """
        if path_value is None:
            return None
        if not isinstance(path_value, (str, os.PathLike)):
            raise TypeError(
                "Argument 'accim_results_root' must be a string/path-like value or None."
            )
        normalized = os.fspath(path_value).strip()
        if len(normalized) == 0:
            return None
        return os.path.abspath(normalized)

    def _resolve_results_out_dir(
        self,
        out_dir: Union[str, os.PathLike],
        accim_results_root: Optional[Union[str, os.PathLike]] = None,
    ) -> str:
        """Resolve output directory with the following precedence:
        1) absolute out_dir,
        2) explicit method accim_results_root,
        3) instance accim_results_root,
        4) ACCIM_RESULTS_ROOT environment variable,
        5) fallback to legacy relative out_dir behavior.
        
        Usage
        -----
        Use `SimulationBase._resolve_results_out_dir` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._resolve_results_out_dir(out_dir=..., accim_results_root=...)
        """
        if not isinstance(out_dir, (str, os.PathLike)):
            raise TypeError("Argument 'out_dir' must be a string/path-like value.")

        out_dir_text = os.fspath(out_dir).strip()
        if len(out_dir_text) == 0:
            raise ValueError("Argument 'out_dir' cannot be empty.")

        if os.path.isabs(out_dir_text):
            return os.path.abspath(out_dir_text)

        for candidate in (
            accim_results_root,
            getattr(self, 'accim_results_root', None),
            os.environ.get('ACCIM_RESULTS_ROOT'),
        ):
            normalized_root = self._normalize_results_root_path(candidate)
            if normalized_root is not None:
                return os.path.abspath(os.path.join(normalized_root, out_dir_text))

        return out_dir_text

    # Windows MAX_PATH limit honoured by EnergyPlus (not long-path aware).
    _ENERGYPLUS_MAX_PATH = 260
    # Worst-case suffix BESOS/EnergyPlus append to out_dir:
    # <sep>BESOS_Output_<pid><sep><20-char run id><sep>eplusout.audit
    _ENERGYPLUS_OUT_SUFFIX_LEN = len('\\BESOS_Output_123456\\' + 'X' * 20 + '\\eplusout.audit')

    @classmethod
    def _warn_if_out_dir_too_long_for_energyplus(cls, out_dir: str, context: str) -> None:
        """Warn when EnergyPlus output file paths would exceed Windows MAX_PATH.

        EnergyPlus (at least up to 9.x) cannot open output files whose full path
        is 260 characters or longer, even if Windows long paths are enabled. It
        then aborts with "EnergyPlus Terminated--Error(s) Detected" and no
        ``eplusout.err`` is written, which is hard to diagnose.

        Parameters
        ----------
        out_dir : str
            Results directory passed to BESOS.
        context : str
            Calling method name, used in the message.

        Examples
        --------
        self._warn_if_out_dir_too_long_for_energyplus(out_dir, 'run_optimisation')
        """
        if os.name != 'nt':
            return
        abs_out_dir = os.path.abspath(os.fspath(out_dir))
        estimated = len(abs_out_dir) + cls._ENERGYPLUS_OUT_SUFFIX_LEN
        if estimated >= cls._ENERGYPLUS_MAX_PATH:
            warnings.warn(
                f'[{context}] The results directory path is {len(abs_out_dir)} characters long; '
                f'EnergyPlus output files inside it will reach ~{estimated} characters, which exceeds '
                f'the Windows MAX_PATH limit ({cls._ENERGYPLUS_MAX_PATH}). EnergyPlus is likely to fail '
                '("EnergyPlus Terminated--Error(s) Detected") without writing eplusout.err. '
                f'Use a shorter out_dir (at most ~{cls._ENERGYPLUS_MAX_PATH - cls._ENERGYPLUS_OUT_SUFFIX_LEN - 1} '
                'characters), e.g. closer to the drive root. Note that Path.resolve() expands '
                f'junctions/symlinks to their (possibly longer) real path. out_dir: {abs_out_dir}',
                UserWarning,
                stacklevel=find_stack_level(),
            )

    @staticmethod
    def _warn_if_sim_file_cleanup_can_remove_csv(
        sim_files_extensions: Optional[tuple[str, ...]],
        sim_files_policy: str,
        context: str,
    ) -> None:
        """Warn when configured cleanup may delete CSV outputs.

        Parameters
        ----------
        sim_files_extensions : Optional[tuple[str, ...]]
            Extensions targeted by simulation-file cleanup.
        sim_files_policy : str
            Cleanup policy applied to extension filtering.
        context : str
            Context label used in the warning message.

        Returns
        -------
        None
            Emits a warning when CSV files are at risk.

        Usage
        -----
        Internal helper invoked before simulation runs with file cleanup enabled.

        Examples
        --------
        SimulationBase._warn_if_sim_file_cleanup_can_remove_csv(exts, 'keep', 'run')
        """
        if sim_files_extensions is None:
            return
        if sim_file_policy_will_remove_extension(
            sim_files_extensions=sim_files_extensions,
            sim_files_policy=sim_files_policy,
            extension='.csv',
        ):
            warnings.warn(
                "Configured sim_files_extensions/sim_files_policy may remove '.csv' files "
                f"during {context}. Methods that read hourly CSV outputs (for example "
                "get_hourly_df/get_monthly_df) may fail unless '.csv' is retained.",
                UserWarning,
                stacklevel=find_stack_level(),
            )

    @staticmethod
    def _cleanup_simulation_output_directories(
        sim_dirs: Sequence[Any],
        sim_files_extensions: Optional[tuple[str, ...]],
        sim_files_policy: str,
    ) -> dict:
        """Apply post-run cleanup policy to a sequence of simulation folders.

        Parameters
        ----------
        sim_dirs : Sequence[Any]
            Candidate simulation directories to process.
        sim_files_extensions : Optional[tuple[str, ...]]
            Extension policy used by cleanup helper.
        sim_files_policy : str
            Cleanup policy forwarded to pruning logic.

        Returns
        -------
        dict
            Aggregated cleanup statistics across processed directories.

        Usage
        -----
        Internal helper used after evaluator runs when directory retention is on.

        Examples
        --------
        stats = SimulationBase._cleanup_simulation_output_directories(sim_dirs, exts, policy)
        """
        stats = {
            'processed_dirs': 0,
            'removed_files': 0,
            'remove_errors': 0,
            'removed_empty_dirs': 0,
        }
        if sim_files_extensions is None:
            return stats

        seen_dirs = set()
        for sim_dir in sim_dirs:
            if sim_dir in (None, ''):
                continue
            try:
                if pd.isna(sim_dir):
                    continue
            except (TypeError, ValueError):
                # The array that pd.isna gives for a list has no truth value: it is not a missing value
                pass

            try:
                sim_dir_path = os.path.abspath(os.fspath(sim_dir))
            except TypeError:
                continue
            if sim_dir_path in seen_dirs:
                continue
            seen_dirs.add(sim_dir_path)

            cleanup_stats = prune_simulation_output_files(
                sim_dir=sim_dir_path,
                sim_files_extensions=sim_files_extensions,
                sim_files_policy=sim_files_policy,
            )
            stats['processed_dirs'] += int(cleanup_stats.get('processed', False))
            stats['removed_files'] += int(cleanup_stats.get('removed_files', 0))
            stats['remove_errors'] += int(cleanup_stats.get('remove_errors', 0))
            stats['removed_empty_dirs'] += int(cleanup_stats.get('removed_empty_dirs', 0))

        return stats

    # ------------------------------------------------------------------
    # IDF backup helpers
    # ------------------------------------------------------------------

    def _save_idf_backup(self, label: str = '', out_dir: str = None) -> str:
        """Saves a copy of ``self.buildings`` to disk as an IDF file and stores
        the path in ``self.idf_backup_path``.
        
        :param label: optional suffix to embed in the filename.
        :param out_dir: directory where the backup should be saved.  Must be
            provided; backups are always written inside the simulation results
            folder so that no extra ``accim_idf_backups`` directory is created
            in the working directory.
        :return: absolute path to the saved IDF.
        
        Usage
        -----
        Use `SimulationBase._save_idf_backup` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._save_idf_backup(label=..., out_dir=...)
        """
        import datetime
        timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        if out_dir is None:
            raise ValueError(
                "'out_dir' must be specified when saving an IDF backup. "
                "Pass the simulation results directory (e.g. 'param_results' "
                "or 'optim_results') so the backup lands there instead of "
                "creating a separate 'accim_idf_backups' folder."
            )
        from accim.sim.accis import numbers_with_all_digits, units_from_table

        backup_dir = out_dir
        os.makedirs(backup_dir, exist_ok=True)
        suffix = f'_{label}' if label else ''
        self.idf_backup_path = []
        for i, b in enumerate(self.buildings):
            idf_basename = _strip_idf_extension(os.path.basename(b.idfname)) if hasattr(b, 'idfname') and b.idfname else f'unknown_idf_{i}'
            filename = f'accim_idf_backup_{idf_basename}{suffix}_{timestamp}.idf'
            backup_path = os.path.join(backup_dir, filename)
            # The workers simulate the backups: eppy writes the numbers with all their digits (since accim 1.2.0),
            # and the units of the fields as idf_writer says
            with numbers_with_all_digits(), units_from_table(self.idf_writer):
                b.savecopy(backup_path)
            self.idf_backup_path.append(os.path.abspath(backup_path))
        if len(self.idf_backup_path) == 1:
            self.idf_backup_path = self.idf_backup_path[0]
        return self.idf_backup_path

    def _find_moved_results(self, results_path: str, backups: Union[str, list, None], table: pd.DataFrame) -> None:
        """Write where the simulations of some loaded results and the backups of their IDFs are now, beside the file of
        the results if their folder was moved or comes from another computer (``file_cleanup.paths_beside``).

        Parameters
        ----------
        results_path : str
            The file of the results.
        backups : str or list or None
            The backups of the IDFs, as the results say them: those of the session, if there are some.
        table : pd.DataFrame
            The results.

        Returns
        -------
        None

        Usage
        -----
        Internal helper of ``load_outputs_parametric`` and ``load_outputs_optimisation``.

        Examples
        --------
        self._find_moved_results(pickle_path, table.attrs.get('idf_backup_path'), table)
        """
        folder = os.path.dirname(os.path.abspath(results_path))
        if backups:
            found = paths_beside([backups] if isinstance(backups, str) else backups, folder)
            self.idf_backup_path = found[0] if isinstance(backups, str) else found
            table.attrs['idf_backup_path'] = self.idf_backup_path
            print(f'  [info] idf_backup_path restored: {self.idf_backup_path}')
        moved = find_moved_simulations(table, folder)
        if moved:
            print(f'  [info] The folders of {moved} simulations are not where the results say, but in {folder}: the '
                  'loaded results have their new paths.')

    def _get_idf_identifier(self, building: Any, index: int = None) -> str:
        """Build a stable identifier for an IDF object.

        Parameters
        ----------
        building : Any
            IDF object candidate.
        index : int, optional
            Fallback index used when the IDF has no filename.

        Returns
        -------
        str
            Identifier derived from `idfname` or a deterministic fallback name.

        Usage
        -----
        Used by IDF-scope and grouping utilities.

        Examples
        --------
        idf_name = self._get_idf_identifier(building, index=0)
        """
        if hasattr(building, 'idfname') and building.idfname:
            return _strip_idf_extension(os.path.basename(building.idfname))
        if index is not None:
            return f'unknown_idf_{index}'
        return 'unknown_idf'

    def _resolve_idf_scope(self, idf_scope: Any = 'all') -> list[tuple[int, Any]]:
        """Resolve an IDF scope into ``(index, building)`` pairs.
        
        Accepted values:

        - 'all' (default): every IDF in ``self.buildings``.
        - 'first': only the first IDF.
        - int: zero-based IDF index.
        - str: IDF identifier, file stem, or file name.
        - list/tuple/set: any mix of the previous selectors.
        
        Parameters
        ----------
        idf_scope : Any
            IDFs to use: 'all' (default), 'first', or the position (from 0) or the name of an IDF, or a list of them;
            an unknown one raises an error.
        
        Usage
        -----
        Use `SimulationBase._resolve_idf_scope` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._resolve_idf_scope(idf_scope=...)
        """
        if not getattr(self, 'buildings', None):
            return []

        indexed_buildings = list(enumerate(self.buildings))
        if idf_scope is None:
            idf_scope = 'all'

        if isinstance(idf_scope, str):
            scope_norm = idf_scope.strip().lower()
            if scope_norm in {'all', '*'}:
                return indexed_buildings
            if scope_norm in {'first', 'one', 'single', 'reference'}:
                return [indexed_buildings[0]]

        selectors = idf_scope if isinstance(idf_scope, (list, tuple, set)) else [idf_scope]

        names_to_buildings: dict[str, tuple[int, Any]] = {}
        for idx, building in indexed_buildings:
            names = {self._get_idf_identifier(building, idx)}
            idfname = getattr(building, 'idfname', None)
            if idfname:
                basename = os.path.basename(str(idfname))
                names.add(basename)
                names.add(os.path.splitext(basename)[0])
            for name in names:
                names_to_buildings.setdefault(str(name).strip().lower(), (idx, building))

        selected: list[tuple[int, Any]] = []
        seen_indices: set[int] = set()
        for selector in selectors:
            if isinstance(selector, int):
                if selector < 0 or selector >= len(indexed_buildings):
                    raise IndexError(f'idf_scope index out of range: {selector}')
                pair = indexed_buildings[selector]
            else:
                selector_key = str(selector).strip().lower()
                if selector_key in {'all', '*'}:
                    for pair in indexed_buildings:
                        if pair[0] not in seen_indices:
                            selected.append(pair)
                            seen_indices.add(pair[0])
                    continue
                if selector_key in {'first', 'one', 'single', 'reference'}:
                    pair = indexed_buildings[0]
                elif selector_key in names_to_buildings:
                    pair = names_to_buildings[selector_key]
                else:
                    available = [self._get_idf_identifier(b, i) for (i, b) in indexed_buildings]
                    raise ValueError(
                        f'Unknown idf_scope selector: {selector}. '
                        f'Available IDFs: {available}'
                    )

            if pair[0] not in seen_indices:
                selected.append(pair)
                seen_indices.add(pair[0])

        return selected

    def _idf_scope_label(self, idf_scope: Any = 'all') -> str:
        """Build a human-readable label representing a resolved IDF scope.

        Parameters
        ----------
        idf_scope : Any
            Scope selector accepted by `_resolve_idf_scope`.

        Returns
        -------
        str
            Pipe-separated IDF identifiers.

        Usage
        -----
        Used in scan/autocorrect reports for traceability.

        Examples
        --------
        label = self._idf_scope_label('all')
        """
        return '|'.join(
            self._get_idf_identifier(building, idx)
            for (idx, building) in self._resolve_idf_scope(idf_scope)
        )

    @staticmethod
    def _normalize_plan_idf_value(value: Any) -> Any:
        """Return the IDF identifier named by an ``idf`` value of a simulation plan.

        Parameters
        ----------
        value : Any
            IDF identifier, file name or path given in the ``idf`` column of a plan.

        Returns
        -------
        Any
            The file name without folder or ``.idf``, as built by ``_get_idf_identifier``;
            missing values are returned unchanged.

        Usage
        -----
        Internal helper used to match the ``idf`` column of a plan with the loaded IDFs.

        Examples
        --------
        self._normalize_plan_idf_value('models/office.idf')  # 'office'
        """
        if not isinstance(value, str):
            try:
                if pd.isna(value):
                    return value
            except (TypeError, ValueError):
                pass
        return _strip_idf_extension(os.path.basename(str(value).strip().replace('\\', '/')))

    def _get_buildings_by_idf(self) -> dict:
        """Map IDF identifiers to loaded building objects.

        Parameters
        ----------
        None
            This method uses `self.buildings`.

        Returns
        -------
        dict
            Dictionary mapping IDF identifier strings to building objects.

        Usage
        -----
        Internal helper for validating dataframe `idf` selectors.

        Examples
        --------
        by_idf = self._get_buildings_by_idf()
        """
        buildings_by_idf = {}
        same_name = {}
        for (idx, building) in enumerate(self.buildings):
            idf_name = self._get_idf_identifier(building=building, index=idx)
            # Without the case of the letters: the files of a study with the names of both would be the same on Windows
            other = same_name.setdefault(str(idf_name).casefold(), idf_name)
            if idf_name in buildings_by_idf or other != idf_name:
                raise ValueError(
                    f'Duplicate IDF identifier detected: {idf_name}'
                    + (f' and {other}, which only differ in the case of their letters' if other != idf_name else '')
                    + '. Please provide buildings with unique file names.'
                )
            buildings_by_idf[idf_name] = building
        return buildings_by_idf

    def _get_problem_input_names(self) -> list:
        """List input names defined by the active problem/parameter set.

        Parameters
        ----------
        None
            Uses instance attributes (`problem`, `parameters_list`).

        Returns
        -------
        list
            Input variable names expected by evaluators.

        Usage
        -----
        Internal helper for dataframe validation and ordering.

        Examples
        --------
        input_names = self._get_problem_input_names()
        """
        if hasattr(self, 'problem') and hasattr(self.problem, 'names'):
            return list(self.problem.names('inputs'))
        if hasattr(self, 'parameters_list'):
            return names_of_the_values(self.parameters_list)
        return []

    def _get_additional_problem_parameters(self) -> list:
        """List the BESOS parameters of the problem that are not accim parameters.

        Parameters
        ----------
        None
            Uses ``self.problem`` (or ``self.parameters_list`` before ``set_problem``).

        Returns
        -------
        list
            ``Parameter`` objects (for example with a ``FieldSelector``) whose names are not
            in ``params_dicts.all_params``; parametric workers apply them through BESOS.

        Usage
        -----
        Internal helper of ``run_parametric_simulation``.

        Examples
        --------
        additional = self._get_additional_problem_parameters()
        """
        problem = getattr(self, 'problem', None)
        parameters = getattr(problem, 'parameters', None)
        if not parameters:
            parameters = getattr(self, 'parameters_list', None) or []
        params_dicts.check_additional_parameters(parameters)
        accim_names = {str(name).lower() for name in params_dicts.all_params}
        additional = []
        for parameter in parameters:
            descriptor_names = [
                getattr(descriptor, 'name', None)
                for descriptor in (getattr(parameter, 'value_descriptors', None) or [])
            ]
            descriptor_names = [str(name) for name in descriptor_names if name]
            if descriptor_names and not any(name.lower() in accim_names for name in descriptor_names):
                additional.append(parameter)
        return additional

    def _get_external_input_names(self) -> list:
        """List extra evaluator input columns required by session context.

        Parameters
        ----------
        None
            Uses the count of loaded buildings.

        Returns
        -------
        list
            External input names (for example `idf` in multi-IDF sessions).

        Usage
        -----
        Internal helper for dataframe schema checks.

        Examples
        --------
        external_cols = self._get_external_input_names()
        """
        return ['idf'] if len(self.buildings) > 1 else []

    def _get_all_input_names(self) -> list:
        """List combined problem and external input column names.

        Parameters
        ----------
        None
            Uses helper methods from the current simulation instance.

        Returns
        -------
        list
            Concatenated input names required by evaluators.

        Usage
        -----
        Internal helper used while preparing evaluation dataframes.

        Examples
        --------
        all_inputs = self._get_all_input_names()
        """
        return self._get_problem_input_names() + self._get_external_input_names()

    def _prepare_dataframe_for_buildings(self, df: pd.DataFrame, epws: list = None) -> dict:
        """Validate and split an input dataframe per target building.

        Parameters
        ----------
        df : pd.DataFrame
            Input samples dataframe.
        epws : list, optional
            Allowed EPW labels used to validate optional `epw` column.

        Returns
        -------
        dict
            Mapping `{idf_name: dataframe_subset}` ready for evaluator dispatch.

        Usage
        -----
        Internal helper used by dataframe-driven simulation execution.

        Examples
        --------
        grouped = self._prepare_dataframe_for_buildings(df=samples_df, epws=self.epws)
        """
        if df is None:
            raise ValueError('Argument df must be a pandas DataFrame.')
        if not isinstance(df, pd.DataFrame):
            raise TypeError('Argument df must be a pandas DataFrame.')

        prepared_df = df.copy()
        for column in ('epw', 'idf') if len(self.buildings) > 1 else ('epw',):
            if column in prepared_df.columns and prepared_df[column].isna().any():
                empty = prepared_df.index[prepared_df[column].isna()].tolist()
                raise ValueError(f"The column '{column}' of df is empty in {len(empty)} of its rows (the first ones, "
                                 f'{empty[:5]}): give the {column.upper()} of every row, or leave the column out to '
                                 f'simulate each row with every {column.upper()} of the study.')
        buildings_by_idf = self._get_buildings_by_idf()
        input_names = self._get_problem_input_names()
        allowed_external_columns = self._get_external_input_names()
        if epws is not None:
            allowed_external_columns = allowed_external_columns + ['epw']

        if 'idf' in prepared_df.columns:
            # The plan may name each IDF by its identifier ('model') or by its file ('model.idf').
            prepared_df['idf'] = prepared_df['idf'].map(self._normalize_plan_idf_value)
            unknown_idfs = sorted(set(prepared_df['idf'].dropna().astype(str)) - set(buildings_by_idf.keys()))
            if unknown_idfs and len(buildings_by_idf) > 0:
                raise ValueError(
                    f'The following IDFs in df are not part of this {self.__class__.__name__} instance: '
                    f'{unknown_idfs}. Loaded IDFs: {list(buildings_by_idf.keys())}. Pass every IDF of the '
                    'plan in buildings=[...].'
                )

        if len(self.buildings) > 1:
            if 'idf' in prepared_df.columns:
                prepared_df['idf'] = prepared_df['idf'].astype(str)
            else:
                if len(prepared_df) == 0:
                    prepared_df = pd.DataFrame({'idf': list(buildings_by_idf.keys())})
                else:
                    prepared_df = pd.concat(
                        [prepared_df.assign(idf=idf_name) for idf_name in buildings_by_idf.keys()],
                        ignore_index=True,
                    )
        elif 'idf' in prepared_df.columns:
            # With one IDF, the column only names that IDF (checked above).
            prepared_df = prepared_df.drop(columns=['idf'])

        if 'epw' in prepared_df.columns:
            allowed_epws = {str(epw) for epw in epws or []}
            unknown_epws = sorted(set(prepared_df['epw'].dropna().astype(str)) - allowed_epws)
            if unknown_epws:
                raise ValueError(
                    f'The following EPWs in df are not part of the epws argument: {unknown_epws}'
                )
            prepared_df['epw'] = prepared_df['epw'].astype(str)

        missing_columns = [column for column in input_names if column not in prepared_df.columns]
        if missing_columns:
            raise ValueError(f'The following input columns are missing in df: {missing_columns}')

        extra_columns = [column for column in prepared_df.columns if column not in input_names + allowed_external_columns]
        if extra_columns:
            warnings.warn(
                f'The following columns in df are not used by the evaluator and will be ignored: {extra_columns}',
                UserWarning,
                stacklevel=find_stack_level(),
            )

        grouped = {}
        if len(self.buildings) > 1:
            for idf_name, subset in prepared_df.groupby('idf', sort=False):
                grouped[idf_name] = subset.reset_index(drop=True)
        else:
            grouped[self._get_idf_identifier(self.building, 0)] = prepared_df.reset_index(drop=True)

        return grouped

    def get_available_parameters(self) -> list:
        """Returns a list containing the available parameters depending on the parameters_type argument previously input.
        
        :return: a list containing the available parameters depending on the parameters_type argument previously input
        
        Usage
        -----
        Use `SimulationBase.get_available_parameters` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.get_available_parameters()
        """
        if self.is_accim_predef_model:
            available_params = [i for i in params_dicts.accim_predef_model_params.keys()]
        elif self.is_accim_custom_model:
            available_params = [i for i in params_dicts.accim_custom_model_params.keys()]
        elif self.is_apmv_setpoints:
            available_params = [i for i in params_dicts.apmv_setpoints_params.keys()]
        elif getattr(self, 'is_epmv_setpoints', False):
            available_params = [i for i in params_dicts.epmv_setpoints_params.keys()]
        elif getattr(self, 'is_set_setpoints', False):
            available_params = [i for i in params_dicts.set_setpoints_params.keys()]
        elif getattr(self, 'is_sun2026_setpoints', False):
            available_params = [i for i in params_dicts.sun2026_setpoints_params.keys()]
        elif getattr(self, 'is_athb_setpoints', False):
            available_params = [i for i in params_dicts.athb_setpoints_params.keys()]
        elif getattr(self, 'is_pmv_hook_setpoints', False):
            available_params = [i for i in params_dicts.pmv_hook_setpoints_params.keys()]
        else:
            available_params = []
        return available_params

    @accepts_legacy_kwargs(_LEGACY_ARGUMENTS)
    def set_parameters(self, accis_params_dict: dict = None, additional_params: list=None, use_default_values: bool=True):
        """Sets the parameters for the parametric analysis or optimisation.
        
        :param accis_params_dict: a dictionary containing the parameters names in the keys (those of
            ``get_available_parameters()``, which are the names of the arguments of accim.sim: comfort_standard,
            category, custom_slope...; the names of accim 0.x, such as ComfStand or CustAST_m, keep working with a
            DeprecationWarning; with the accim custom models, also the coefficients of the regimes of the custom model
            that the model has, ``custom_regime_<regime>_<field>`` such as custom_regime_1_slope), and in the values,
            the options or range of values using respectively a list or tuple with min and max values. The options
            are numbers; those of cooling_season_start and cooling_season_end can also be dates ('dd/mm'), and those
            of mixed_mode_control, drift_mode and custom_outdoor_metric their names. With the accim predefined
            models, give the parameters comfort_standard, category and comfort_mode that must agree: a ValueError
            says it if the comfort standards of the study have not the category or the comfort mode of the model
            (1 and 2).
        :param additional_params: any other additional parameter, as it would be added in besos. Its name cannot be
            that of a parameter of accim, whose values the simulations write in its place (a ValueError since
            2026-12-31; before, a parametric run did not apply it, without a message)
        :param use_default_values: only used in accim custom models: True to give the coefficients of the custom
            model that are not parameters and are not set yet (their value is 0) the default values (those of
            ASHRAE 55 with 80 % acceptability), False to ask whether to use them or to enter other values. The zones
            that had the custom model before the first call keep their coefficients. (Its name was use_dflt_values
            before accim 1.0.0.)
        
        Usage
        -----
        Use `SimulationBase.set_parameters` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.set_parameters(accis_params_dict={'comfort_mode': [2, 3]}, additional_params=...)
        """
        if accis_params_dict is None:
            accis_params_dict = {}
        # The names of the parameters (those of accim 0.x keep working, with a DeprecationWarning)
        accis_params_dict = {params_dicts.resolve_parameter_name(k): v for k, v in accis_params_dict.items()}
        params_dicts.check_additional_parameters(additional_params or [])
        # All of them have options, or all of them ranges: those of accim (lists or tuples) and the additional ones,
        # which can be the only ones of the study
        types_of_accim = [type(value) for value in accis_params_dict.values()]
        types_of_additional = [type(descriptor) for parameter in additional_params or []
                               for descriptor in parameter.value_descriptors]
        any_parameter = len(types_of_accim) + len(types_of_additional) > 0

        def _all_are(of_accim, of_besos):
            return any_parameter and all(kind == of_accim for kind in types_of_accim) \
                and all(kind == of_besos for kind in types_of_additional)

        descriptors_has_options = _all_are(list, CategoryParameter)
        descriptors_has_range = _all_are(tuple, RangeParameter)
        if descriptors_has_options:
            accis_params_dict = {k: bf_accim.option_numbers(k, v) for (k, v) in accis_params_dict.items()}
        if any_parameter and not descriptors_has_options and not descriptors_has_range:
            raise TypeError('All Descriptors are not CategoryParameters or RangeParameters: give options to every '
                            'parameter (lists, and CategoryParameter in additional_params) or a range to every one '
                            '(tuples, and RangeParameter).')
        parameters = [k for k in accis_params_dict.keys()]
        available_parameters = self.get_available_parameters()
        not_allowed_parameters = []
        for p in parameters:
            # The coefficients of the regimes of the custom model (custom_regime_<regime>_<field>) depend on the model
            if p not in available_parameters and not (self.is_accim_custom_model
                                                      and params_dicts.custom_regime_parameter(p) is not None):
                not_allowed_parameters.append(p)
        if len(not_allowed_parameters) > 0 and self.parameters_type is not None:
            raise ValueError(f'The following parameters are not allowed in parameters_type {self.parameters_type}: {not_allowed_parameters}')
        # The parameters of the study in the order in which the simulations apply them, with the additional ones
        study = dict(accis_params_dict)
        for descriptor in (d for parameter in additional_params or [] for d in parameter.value_descriptors):
            study.setdefault(descriptor.name, getattr(descriptor, 'options', None))
        params_dicts.check_order(study)
        # hvac_off_with_windows_open and mixed_mode_control act through the setpoint temperatures of the ACCIS, which
        # a zone with a thermal comfort (Fanger) thermostat does not follow: their modifiers refuse them there, and a
        # model that cannot take them is found now, before anything changes and not in the first simulation that
        # writes them (decided by the author on 2026-12-26)
        from accim.sim.ems.thermal_comfort_zones import OPTIONS as _FANGER_ZONE_OPTIONS
        if any(name in accis_params_dict for name in _FANGER_ZONE_OPTIONS):
            from accim.sim.ems.thermal_comfort_zones import check_parameters as check_options_of_fanger_zones
            check_options_of_fanger_zones(
                getattr(self, 'buildings', None) or [getattr(self, 'building', None)], accis_params_dict)
        if self.parameters_type in ('accim predefined model', 'accim custom model'):
            from accim.sim.ems.thermal_comfort_zones import warn_unused_parameters
            warn_unused_parameters(
                getattr(self, 'buildings', None) or [getattr(self, 'building', None)], accis_params_dict)
            # The running mean of CEN 15251 of EnergyPlus 9.5 and before is not that of the comfort standards
            from accim.sim.ems.running_mean import warn_running_mean_of_study
            warn_running_mean_of_study(
                getattr(self, 'buildings', None) or [getattr(self, 'building', None)], accis_params_dict)
        # Natural ventilation with a ventilation control of mixed mode, with which EnergyPlus stops
        from accim.sim.ems.mixed_mode_control import check_parameters as check_mixed_mode_parameters
        models = getattr(self, 'buildings', None) or [getattr(self, 'building', None)]
        check_mixed_mode_parameters(models, study)
        # The opening factor of the windows of the mixed mode of the setpoints based on the PMV, without the ventilation
        # control that uses it
        from accim.sim.pmv_mixed_mode import check_parameters as check_pmv_mixed_mode_parameters
        check_pmv_mixed_mode_parameters(models, study)
        # The options that do not exist, and the comfort standards without the category or the comfort mode of the model
        bf_accim.check_parameters(models, study)
        # The names of the EMS code of the parameters, which a model with EMS objects of its own could have
        params.check_own_ems_names(models, study)
        if self.is_accim_custom_model:
            # Every loaded IDF gets the baseline of the custom model: each IDF is simulated from
            # its own copy, so a value set only in the first one would not reach the others.
            custom_model_buildings = [b for b in (self.buildings or [self.building]) if b is not None]
            if getattr(self, '_own_custom_zones', None) is None:
                # The zones that have the custom model before the study gives it to them keep the coefficients that the
                # user chose (until 2026-12-29, the defaults replaced those that the study does not vary, and until
                # 2027-01-01, also if another zone of the model did not have it)
                self._own_custom_zones = [(b, bf_accim.custom_model_zones(b)) for b in custom_model_buildings]
            for building in custom_model_buildings:
                bf_accim.give_custom_model(building, next(
                    (zones for own, zones in self._own_custom_zones if own is building), ()))
            # The coefficients of the custom model that are not parameters (the parameters that set the cooling and
            # heating coefficients at once set both) and are not set yet (their value is 0), of each zone
            set_by_parameters = set(parameters)
            for combined, pair in _CUSTOM_MODEL_COMBINED_PARAMETERS.items():
                if combined in parameters:
                    set_by_parameters.update(pair)
            not_set = [{zone: [k for k in names if k not in set_by_parameters]
                        for zone, names in bf_accim.custom_model_arguments_not_set(building).items()}
                       for building in custom_model_buildings]
            parameters_to_be_defined = [k for k in _CUSTOM_MODEL_DEFAULTS
                                        if any(k in names for zones in not_set for names in zones.values())]
            if len(parameters_to_be_defined) > 0:
                print(f'The following parameters are not included in the parameters to be set, and have not been '
                      f'defined yet (i.e. the value is 0): {parameters_to_be_defined}'
                      + _zones_without_coefficients({
                          self._get_idf_identifier(building, n): zones
                          for n, (building, zones) in enumerate(zip(custom_model_buildings, not_set))}))
                dflt_values = dict(_CUSTOM_MODEL_DEFAULTS)

                def _emit_defaults_applied_warning(selected_params):
                    if len(selected_params) == 0:
                        return
                    selected_set = set(selected_params)
                    shown = set()
                    formatted_items = []
                    # Show compact aliases when both cooling/heating sides share the same default.
                    for combined, (cooling, heating) in _CUSTOM_MODEL_COMBINED_PARAMETERS.items():
                        if cooling in selected_set and heating in selected_set \
                                and dflt_values[cooling] == dflt_values[heating]:
                            formatted_items.append(f"{combined}={dflt_values[cooling]}")
                            shown.update({cooling, heating})
                    for p in selected_params:
                        if p in shown:
                            continue
                        formatted_items.append(f"{p}={dflt_values[p]}")
                    warning_text = ', '.join(formatted_items)
                    print(f"\033[93mWARNING: Default values applied -> {warning_text}\033[0m")

                def _apply_custast_values(values):
                    for building, zones in zip(custom_model_buildings, not_set):
                        bf_accim.set_custom_model_arguments(building, {
                            zone: {p: values[p] for p in names} for zone, names in zones.items()})

                if use_default_values:
                    _apply_custast_values(dflt_values)
                    _emit_defaults_applied_warning(parameters_to_be_defined)
                else:
                    print('If you want, default values can be set for these parameters. The default values are:')
                    for p in parameters_to_be_defined:
                        print(f'{p}: {dflt_values[p]}')
                    user_decision = input('Do you want to continue with default values? [y/n]: ')
                    if user_decision.lower() == 'y' or user_decision == '':
                        _apply_custast_values(dflt_values)
                        _emit_defaults_applied_warning(parameters_to_be_defined)
                    else:
                        user_values = {}
                        for p in parameters_to_be_defined:
                            value = float(input(f'Enter the value for argument {p}: '))
                            user_values.update({p: value})
                        _apply_custast_values(user_values)
        elif self.is_accim_predef_model and len(accis_params_dict) > 0:
            if descriptors_has_range:
                raise KeyError('Accim predefined models approach is only valid with options descriptors.')
        elif getattr(self, 'is_hook_setpoints', False):
            # The parameters of the setpoints of a hook (those of the SET, of the ATHB and of the PMV) are tried in a
            # copy of each model, so that those that a model cannot take are found now and not in the first
            # simulation (since accim 1.2.0)
            set_setpoints.check_parameters([b for b in (self.buildings or [self.building]) if b is not None],
                                           accis_params_dict)
        # The values that some simulations could not have together (the models already have the coefficients
        # of the custom model)
        bf_accim.warn_of_pairs(models, study)
        bf_accim.warn_of_refused_values(models, study)
        bf_accim.warn_of_ventilation_controls(models, study)
        bf_accim.warn_of_openings(models, study)
        if not (descriptors_has_options or descriptors_has_range):
            parameters_list = []
        else:
            parameters_list = [params.accis_parameter(k, v) for (k, v) in accis_params_dict.items()]
        if additional_params is not None:
            parameters_list.extend(additional_params)
        self.parameters_list = parameters_list
        self.descriptors_has_options = descriptors_has_options
        self.descriptors_has_range = descriptors_has_range

    def set_problem(
            self,
            minimize_outputs: list = None,
            constraints: list = None,
            constraint_bounds: list = None,
            add_outputs: Union[int, list] = None,
            converters: dict = None,
    ):
        """Sets the besos EPProblem class instance, using for inputs the parameters previously set in the set_parameters
        method, and for outputs, those set using the set_output_readers method.
        
        :param minimize_outputs: only used in optimisation; a list containing booleans to specify if the outputs must
            be minimized (True), maximized (False), or just show the output (None): in an optimisation, the outputs
            with None are not objectives and are reported as those of add_outputs; at least one must be an objective.
            One value for each output of set_output_readers, in their order (since 2026-12-31, an output with a row
            for each IDF in its tables is one).
        :param constraints: only used in optimisation;
            a list containing the Output:Meter key names to be considered as constraints
        :param constraint_bounds: only used in optimisation;
            a list containing the logical expressions for the constraints
        :param add_outputs: BESOS outputs that should be reported but not optimized. Each one needs a name of its own: a
            ValueError if it has that of another column of the results (since 2026-12-31), unless it is the same reading,
            which is reported once.
        :param converters: BESOS converters for outputs and constraints
        :raises ValueError: Also if no simulation can have the output of a constraint or of add_outputs, by its
            frequency or its key (as in set_output_readers).
        
        Usage
        -----
        Use `SimulationBase.set_problem` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.set_problem(minimize_outputs=..., constraints=..., constraint_bounds=..., ...)
        """
        outputs = self.sim_outputs
        if minimize_outputs and isinstance(outputs, (list, tuple)) and len(minimize_outputs) != len(outputs):
            names = [getattr(output, 'name', output) for output in outputs]
            raise ValueError(f'minimize_outputs has {len(minimize_outputs)} values and there are {len(names)} outputs, '
                             f'which need one each, in this order: {names}. The outputs with a row for each IDF in the '
                             f'tables of set_output_readers are one.')
        if minimize_outputs is not None and any(flag is None for flag in minimize_outputs):
            if isinstance(self, ParametricSimulation):
                # Nothing is optimised: every output is reported, whatever its flag
                minimize_outputs = [flag is not False for flag in minimize_outputs]
            elif all(flag is None for flag in minimize_outputs):
                raise ValueError('minimize_outputs has no objective: at least one output must be minimized (True) or '
                                 f'maximized (False), not {list(minimize_outputs)}.')
            elif isinstance(outputs, (list, tuple)) and len(outputs) == len(minimize_outputs):
                # BESOS would maximise the outputs with None
                shown = [output for (output, flag) in zip(outputs, minimize_outputs) if flag is None]
                outputs = [output for (output, flag) in zip(outputs, minimize_outputs) if flag is not None]
                minimize_outputs = [flag for flag in minimize_outputs if flag is not None]
                if add_outputs is None:
                    others = []
                elif isinstance(add_outputs, int):
                    others = [Objective(name=f'outputs_{i}') for i in range(add_outputs)]
                else:
                    others = list(add_outputs) if isinstance(add_outputs, (list, tuple)) else [add_outputs]
                add_outputs = shown + others
        parts = self._copies_of_the_parts()
        problem = EPProblem(
            inputs=self.parameters_list,
            outputs=outputs,
            minimize_outputs=minimize_outputs,
            constraints=_readers_of_eso(constraints),
            constraint_bounds=constraint_bounds,
            add_outputs=_readers_of_eso(add_outputs),
            converters=converters,
        )
        self._keep_the_columns_apart(problem)
        self.problem = problem
        # What it was made from: the runs and the samplings look at whether it is still that of the session
        self._problem_made_from = (problem, parts)

    def _keep_the_columns_apart(self, problem: Any) -> None:
        """Each output of a problem has a column of its own in the results. besos numbers the names that the parameters, the
        outputs and the constraints share, but not those of the outputs that are only shown (``add_outputs``), whose
        values took the place of those of the column with the same name, or stopped an optimisation at its end (until
        2026-12-31). One that is the reading of that column is left out, and any other one is an error.

        :param problem: the problem that ``set_problem`` has made; its ``add_outputs`` can change.
        :raises ValueError: if an output has the name of another one that it does not repeat, or that of a column that
            accim adds to the results.
        """
        # The results of a parametric study do not have the constraints, nor the columns of the optimisations (whose
        # studies can have parametric runs too)
        (parts, added) = (('outputs',), _COLUMNS_OF_PARAMETRIC_RUNS) if isinstance(self, ParametricSimulation) else (
            ('outputs', 'constraints'), (*_COLUMNS_OF_PARAMETRIC_RUNS, *_COLUMNS_OF_OPTIMISATIONS))
        columns = {name: None for name in (*added, *problem.names('inputs'))}
        (shown, repeated) = ([], [])
        for (part, reader) in ((part, reader) for part in (*parts, 'add_outputs')
                               for reader in (getattr(problem, part, None) or [])):
            if reader.name not in columns:
                columns[reader.name] = reader
                if part == 'add_outputs':
                    shown.append(reader)
            elif part != 'add_outputs' or type(reader) is Objective or columns[reader.name] is None \
                    or _reader_signature(reader) != _reader_signature(columns[reader.name]):
                repeated.append(reader.name)
        if repeated:
            raise ValueError(
                f'The outputs {sorted(set(repeated))} have the name of another column of the results: that of a '
                f'parameter, of another output or constraint, or one of those that accim adds '
                f"({', '.join(added)}). Give them another name, in the column name of the tables of "
                f'set_output_readers() or in the argument name of their readers.')
        if problem.add_outputs:
            problem.add_outputs = shown

    def set_evaluator(self, epw: str, out_dir: str, building: Any = None) -> besos.evaluator.EvaluatorEP:
        """Used internally for setting the evaluator in run_parametric_simulation and run_optimisation methods.
        
        :param epw: The epw file name
        :param out_dir: The name of the output directory to save the results.
        :param building: Optional building to evaluate (if multiple are simulated)
        :return: the besos.evaluator.EvaluatorEP class instance
        
        Usage
        -----
        Use `SimulationBase.set_evaluator` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.set_evaluator(epw=..., out_dir=..., building=...)
        """
        b = building if building is not None else self.building
        if not isinstance(b, (IDF_class.IDF, dict)):
            raise TypeError(
                f'BESOS evaluates the models of besos.eppy_funcs.get_building() (also in accim.utils), and this one is '
                f'of the type {type(b).__module__}.{type(b).__name__}: if it comes from accim.sim.accis.load_idf(), '
                f'save it (saveas()) and read its file with get_building().')
        # The copies that BESOS simulates keep all the digits of the numbers of the model (since accim 1.2.0)
        _ensure_run_building_writes_all_digits()
        # The models whose setpoints are those of a hook (those of the SET) are simulated with it (since accim 1.2.0)
        _ensure_run_energyplus_runs_setpoint_hooks()
        # The objectives of an optimisation need a value in every evaluation, and the other outputs do not
        problem = _problem_for_evaluator(
            self.problem, idf=self._get_idf_identifier(b),
            may_be_empty=('outputs', 'add_outputs') if isinstance(self, ParametricSimulation) else ('add_outputs',))
        evaluator = EvaluatorEP(problem=problem, building=b, epw=epw, out_dir=out_dir)
        # How eppy writes the models of its evaluations, also in the processes of platypus (_patched_eval_func)
        evaluator._accim_idf_writer = self.idf_writer
        # The IDD of the model, which eppy keeps in the class of the model of each process: those of platypus read it
        # (_patched_eval_func), for the modifiers that add objects to the model (the schedules of the People objects)
        evaluator._accim_iddname = getattr(type(b), 'iddname', None)
        # BESOS sets up the inputs, outputs and constraints of the problem with the model of the evaluator, not these
        _set_up_add_outputs(problem, b)
        return evaluator

    def _run_evaluator_df_apply(
        self,
        evaluator: EvaluatorEP,
        df: pd.DataFrame,
        keep_input: bool,
        keep_dirs: bool,
        processes: int,
    ) -> pd.DataFrame:
        """Run evaluator dataframe application with/without explicit inputs.

        Parameters
        ----------
        evaluator : EvaluatorEP
            BESOS evaluator configured for the target case.
        df : pd.DataFrame
            Input dataframe passed to evaluator execution.
        keep_input : bool
            Whether original input columns are included in returned rows.
        keep_dirs : bool
            Whether BESOS simulation folders are preserved.
        processes : int
            Number of processes used by `evaluator.df_apply` when applicable.

        Returns
        -------
        pd.DataFrame
            Evaluator outputs as a dataframe.

        Usage
        -----
        Internal helper used by parametric and optimisation execution paths.

        Examples
        --------
        outputs = self._run_evaluator_df_apply(evaluator, df, keep_input=True, keep_dirs=False, processes=1)
        """
        if len(self._get_problem_input_names()) > 0:
            with accis.units_from_table(self.idf_writer):
                return evaluator.df_apply(
                    df=df,
                    keep_input=keep_input,
                    keep_dirs=keep_dirs,
                    processes=processes,
                )

        rows = []
        output_names = evaluator.problem.names('outputs')
        for (_, row) in df.iterrows():
            with accis.units_from_table(self.idf_writer):
                result = evaluator(row, keep_dirs=keep_dirs)
            if not isinstance(result, (list, tuple)):
                result = (result,)
            result_dict = {
                output_names[idx]: result[idx]
                for idx in range(len(output_names))
            }
            if keep_dirs and len(result) > len(output_names):
                result_dict['output_dir'] = result[-1]
            if keep_input:
                result_dict.update(row.to_dict())
            rows.append(result_dict)
        return pd.DataFrame(rows)

    @staticmethod
    def _failed_evaluation_result(task: dict, error: Exception) -> dict:
        """The result of a task (``_iter_parametric_task_blueprints``) whose simulation raised an error: that of
        ``_run_single_evaluation_worker`` with empty outputs, and the error in ``simulation_error``."""
        (_, _, epwname, idf_basename, _, _, output_names, _, _, add_output_names, row_dict, _, keep_input) \
            = task['worker_args'][:13]
        result = {name: np.nan for name in list(output_names or []) + list(add_output_names or [])}
        if keep_input:
            result.update(row_dict)
        result.update({'epw': epwname, 'idf': idf_basename, 'simulation_error': _error_text(error)})
        return result

    @staticmethod
    def _report_failed_simulations(
        results: pd.DataFrame,
        first_error: Optional[Exception] = None,
        advice: str = '',
    ) -> pd.DataFrame:
        """Warn about the simulations of a table of results that failed (those with a ``simulation_error``).

        :param results: the table of results, with a row for each simulation.
        :param first_error: the exception of the first one, the cause of the error raised if all failed.
        :param advice: a sentence for the end of the warning.
        :return: the table, without the column ``simulation_error`` if none failed.
        :raises RuntimeError: if every simulation failed.
        """
        if 'simulation_error' not in results.columns:
            return results
        failed = results['simulation_error'].notna()
        if not failed.any():
            return results.drop(columns='simulation_error')
        first_text = results.loc[failed, 'simulation_error'].iloc[0]
        if failed.all():
            raise RuntimeError(f'All the simulations ({len(results)}) failed. The error of the first one: '
                               f'{first_text}') from first_error
        warnings.warn(
            f'{int(failed.sum())} of the {len(results)} simulations failed: their outputs are empty (NaN), and the '
            f"column 'simulation_error' of the results says why. The error of the first one: {first_text}. {advice}",
            UserWarning,
            stacklevel=find_stack_level(),
        )
        return results

    def _tell_empty_outputs(self, results: pd.DataFrame) -> None:
        """Warn about the outputs that only the simulations with some options have (:func:`_options_of_output`) and that
        are empty in some that did not fail.

        :param results: the table of results, with a row for each simulation.
        """
        done = self._without_failed_simulations(results)
        (empty, needed) = ({}, {})
        for part in ('outputs', 'add_outputs'):
            readers = getattr(getattr(self, 'problem', None), part, None)
            for reader in readers if isinstance(readers, (list, tuple)) else []:
                options = _options_of_output(reader)
                if options and reader.name in done.columns and done[reader.name].isna().any():
                    empty.setdefault(int(done[reader.name].isna().sum()), []).append(repr(reader.name))
                    needed[options] = None
        if empty:
            texts = [f"{', '.join(names[:3])}{' and others' if len(names) > 3 else ''} (in {number} of the {len(done)} "
                     f'simulations)' for (number, names) in empty.items()]
            warnings.warn(f"Empty outputs (NaN): {'; '.join(texts)}. Only the simulations with some options have them: "
                          f"{'; '.join(needed)}. The other outputs of those simulations are right. If one is empty in "
                          f'all of them, look at the name of its zone.', UserWarning, stacklevel=find_stack_level())

    @staticmethod
    def _without_failed_simulations(results: pd.DataFrame) -> pd.DataFrame:
        """The rows of a table of results whose simulation did not fail (they have no hourly values)."""
        if 'simulation_error' not in results.columns:
            return results
        return results[results['simulation_error'].isna()]

    def _iter_parametric_task_blueprints(
        self,
        grouped_dfs: dict,
        epws: list,
        out_dir: str,
        problem_names_inputs: list,
        problem_names_outputs: list,
        output_specs: list,
        add_output_specs: list,
        add_output_names: list,
        keep_dirs: bool,
        keep_input: bool,
        sim_files_extensions: Optional[tuple[str, ...]] = None,
        sim_files_policy: Literal['keep', 'delete'] = 'keep',
        additional_params: Optional[list] = None,
        digests: Optional[dict] = None,
        stored_signatures: Any = (),
        stored_epws: Any = (),
    ):
        """Yield parametric tasks lazily to avoid building the full plan in memory.
        
        Parameters
        ----------
        grouped_dfs : Any
            Dict with the rows of the plan of each IDF, by the name of the IDF.
        epws : Any
            Paths of the EPW files, used for the IDFs whose rows have no column 'epw'.
        out_dir : Any
            Path-like value used by this routine.
        problem_names_inputs : Any
            Names of the parameters: the columns of the plan given to each simulation.
        problem_names_outputs : Any
            Names of the outputs of the problem.
        output_specs : Any
            Specifications of the readers of the outputs, as _serialize_output_readers gives them to the workers.
        add_output_specs : Any
            Those of the readers of the additional outputs.
        add_output_names : Any
            Names of the additional outputs.
        keep_dirs : Any
            Boolean or mode flag controlling behaviour.
        keep_input : Any
            Boolean or mode flag controlling behaviour.
        sim_files_extensions : Any
            Extensions of the files that sim_files_policy keeps or deletes after each simulation; None (default)
            deletes nothing.
        sim_files_policy : Any
            'keep' (default, only the files with those extensions are kept) or 'delete' (they are the ones deleted).
        additional_params : Optional[list]
            BESOS parameters that are not accim parameters, passed to the worker as
            ``worker_kwargs``.
        digests : Optional[dict]
            The digests of the files already read: with the same dict, two calls read each file once and give the
            same signatures.
        stored_signatures : Any
            The signatures of the tasks of a checkpoint. A task that has there the signature of its weather file in
            another folder, with the same name and the same content, gets that one.
        stored_epws : Any
            The names of the weather files of the results of that checkpoint (epw_label).

        Usage
        -----
        Use `SimulationBase._iter_parametric_task_blueprints` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._iter_parametric_task_blueprints(grouped_dfs=..., epws=..., out_dir=..., ...)
        """
        backup_paths = []
        if hasattr(self, 'idf_backup_path') and self.idf_backup_path:
            backup_paths = self.idf_backup_path if isinstance(self.idf_backup_path, list) else [self.idf_backup_path]
        # The workers get the BESOS parameters that are not accim parameters, and the comfort standards defined by
        # their data of this process (accim.sim.standards), which a new process does not have
        worker_kwargs = {'additional_params': additional_params} if additional_params else {}
        if registered_comfort_standards():
            worker_kwargs['comfort_standards'] = list(registered_comfort_standards().values())
        # And how eppy writes the models, if it is not the default of the workers
        if self.idf_writer != accis.IDF_WRITERS[0]:
            worker_kwargs['idf_writer'] = self.idf_writer

        # What identifies the tasks besides their parameters, for the checkpoints: the contents of the IDF, of the files
        # that it names and of the EPW (each file is read once), the outputs and what the parameters write
        digests = {} if digests is None else digests
        output_names = list(problem_names_outputs or []) + list(add_output_names or [])
        reads = _reads_signature(getattr(self, 'problem', None))
        if reads:
            # One text for all the rows: the data that a function uses can be long
            reads = {'reads': _signature_digest(reads)}
        files_of_models = {name: self._schedule_files_digests(building, digests)
                           for (name, building) in self._get_buildings_by_idf().items()}

        for (idf_basename, df_for_idf) in grouped_dfs.items():
            idf_backup_file = _backup_of_idf(backup_paths, idf_basename)
            if not idf_backup_file:
                idf_backup_file = idf_basename if idf_basename.lower().endswith('.idf') else f'{idf_basename}.idf'

            epws_for_idf = df_for_idf['epw'].drop_duplicates().tolist() if 'epw' in df_for_idf.columns else epws
            for epw in epws_for_idf:
                epwname = epw_label(epw)
                if 'epw' in df_for_idf.columns:
                    evaluator_input_df = df_for_idf.loc[df_for_idf['epw'] == epw, problem_names_inputs]
                else:
                    evaluator_input_df = df_for_idf[problem_names_inputs]

                evaluator_df = evaluator_input_df.reset_index(drop=True).copy()
                content = {'idf': self._content_digest_once(idf_backup_file, digests, idf=True),
                           'epw': self._content_digest_once(epw, digests), 'outputs': output_names,
                           **reads, **files_of_models.get(idf_basename, {})}
                elsewhere = [name + epw[len(epwname):] for name in stored_epws
                             if name != epwname and ntpath.basename(name) == ntpath.basename(epwname)
                             ] if content['epw'] else []
                for (_, row) in evaluator_df.iterrows():
                    row_dict = row.to_dict()
                    files_of_row = self._files_digests(row_dict.values(), digests)
                    task_signature = self._build_parametric_task_signature(
                        idf_basename=idf_basename,
                        epw=epw,
                        problem_names_inputs=problem_names_inputs,
                        row_dict=row_dict,
                        content={**content, 'files': files_of_row} if files_of_row else content,
                    )
                    if elsewhere and task_signature not in stored_signatures:
                        before = (self._build_parametric_task_signature(
                            idf_basename=idf_basename,
                            epw=path,
                            problem_names_inputs=problem_names_inputs,
                            row_dict=row_dict,
                            content={**content, 'files': files_of_row} if files_of_row else content,
                        ) for path in elsewhere)
                        task_signature = next((name for name in before if name in stored_signatures), task_signature)
                    yield {
                        'signature': task_signature,
                        'worker_args': (
                            idf_backup_file,
                            epw,
                            epwname,
                            idf_basename,
                            out_dir,
                            problem_names_inputs,
                            problem_names_outputs,
                            output_specs,
                            add_output_specs,
                            add_output_names,
                            row_dict,
                            keep_dirs,
                            keep_input,
                            sim_files_extensions,
                            sim_files_policy,
                        ),
                        'worker_kwargs': dict(worker_kwargs),
                    }

    def run_parametric_simulation(
        self,
        epws: list = None,
        out_dir: str = 'param_results',
        df: pd.DataFrame = None,
        processes: int = 2,
        keep_input: bool = True,
        keep_dirs: bool = True,
        sim_files_extensions: Optional[Union[str, Sequence[str]]] = None,
        sim_files_policy: Literal['keep', 'delete'] = 'keep',
        batch_size: Optional[int] = None,
        checkpoint_every_batch: bool = False,
        resume_from_checkpoint: Union[bool, str] = False,
        resume_plan_source: Literal['auto', 'checkpoint', 'provided'] = 'auto',
        export_summary_json: bool = False,
        summary_json_path: Optional[str] = None,
        accim_results_root: Optional[str] = None,
        stop_at_first_failure: bool = False,
    ) -> pd.DataFrame:
        """Runs the parametric simulation.
        
        This method refreshes ``self.simulation_summary`` for ``df_source='parametric'``
        once the final outputs DataFrame is generated.

        Before the first simulation, a warning names the models whose design days are much milder than some of their
        weather files (:class:`accim.sim.design_days.DesignDaysWarning`, since 2027-01-01): EnergyPlus sizes the HVAC
        systems of a model with its design days, whatever the weather file is.

        :param epws: a list of .epw filenames
        :param out_dir: the name of the directory to store the outputs
        :param df: a pandas DataFrame which contains the values of the parameters to simulate
        :param processes: the number of CPUs to be used in simulation
        :param keep_input: True to keep the input DataFrame in the results
        :param keep_dirs: True to keep the simulation results
        :param sim_files_extensions: optional extension selector applied inside each
            per-simulation subdirectory generated by BESOS (typically inside
            ``BESOS_Output*``). Accepts one string or a list/tuple of strings.
            Supported token formats per extension are ``'csv'``, ``'.csv'`` and
            ``'*.csv'`` (case-insensitive). When ``None`` (default), no per-file
            cleanup is performed.
        :param sim_files_policy: cleanup mode used with ``sim_files_extensions``.
            ``'keep'`` preserves only the listed extensions and removes all others.
            ``'delete'`` removes only the listed extensions and keeps the rest.
        :param batch_size: optional number of evaluations to execute per batch.
            When None (default), all pending evaluations run in one batch.
        :param checkpoint_every_batch: when True, save a checkpoint pickle after each
            batch at ``<out_dir>/outputs_param_simulation_checkpoint_latest.pkl``.
        :param resume_from_checkpoint: False (default) runs from scratch. Use True to
            resume from the default checkpoint path, or provide a checkpoint pickle path. Another
            file, such as the results of a run, is a ``ValueError`` before anything is simulated.
            The tasks of the checkpoint are reused when they have the same IDF name, EPW and
            parameters, the same content of the IDF (its objects, after the setup of accim), of
            the files that its objects or the row of the plan name (such as that of a
            Schedule:File object) and of the EPW, and the same outputs (their names, what they
            read and their functions, with what these use); the others are simulated again. If
            none is reused, the checkpoint gets another name, with a warning that says it.
            The folder of the results may have been moved, or come from another computer, and
            the weather files and the files that the models read too: each one is known by its
            name and its content (since 2027-01-01; before, by its path), and the results have
            the path of this call. Only the files that a parameter has as a value need the same
            path.
        :param resume_plan_source: controls what happens when ``resume_from_checkpoint``
            finds a checkpoint whose stored sampling plan does not match the ``df``
            passed to this call (this typically happens when a non-deterministic
            sampler such as :meth:`sampling_lhs` was called again in a new session,
            producing different random values). ``'auto'`` (default) reuses the
            ORIGINAL plan stored in the checkpoint, with a warning, when both plans were
            drawn with the same random sampling method and arguments, in the same ranges
            and with the same m-n filter, so resume keeps working without any extra
            action; with any other plan, the provided ``df`` is used and the
            results of its rows that are in the checkpoint are taken from it, and a
            ``ValueError`` is raised if there are none. ``'checkpoint'`` always uses the
            plan of the checkpoint. A checkpoint with other parameters is always refused.
            ``'provided'`` always uses the newly provided ``df`` even if it differs
            from the checkpoint, emitting a warning that resume may re-run every
            task because signatures will not match. Ignored when there is no
            checkpoint to compare against (fresh runs, or checkpoints saved before
            this option existed).
        :param export_summary_json: when True, exports ``self.simulation_summary``
            automatically to a JSON file at the end of the run.
        :param summary_json_path: optional path for the summary JSON export. Ignored
            unless ``export_summary_json=True``.
        :param accim_results_root: optional root folder used to resolve ``out_dir``
            when ``out_dir`` is provided as a relative path.
        :param stop_at_first_failure: what to do when a simulation fails. False (default) keeps its row,
            with empty outputs (NaN) and the error in the column ``simulation_error`` (which the results only
            have if some simulation failed), goes on with the others and warns at the end. True raises the
            error of the first simulation that fails, which ends those in course with several processes, and the
            simulations of its batch are lost.
        :return: a pandas DataFrame
        :raises ValueError: with wrong arguments, or if EnergyPlus cannot simulate any row, because the comfort
            standards do not have the categories or the comfort modes of the rows (since 2027-01-01; if they are only
            some of the rows, a warning says it before the first simulation)
        :raises RuntimeError: if every simulation failed
        
        Notes::
        
            - When some simulation failed, a checkpoint is saved even with ``checkpoint_every_batch=False``:
              the same call with ``resume_from_checkpoint=True`` simulates only those that failed.
            - Per-file cleanup is applied only when ``keep_dirs=True``.
              If ``keep_dirs=False``, BESOS does not retain simulation folders and
              ``sim_files_extensions``/``sim_files_policy`` are ignored.
            - This cleanup only touches files inside each simulation subdirectory;
              it does **not** remove IDF backups such as ``accim_idf_backup_*``
              stored in the run root ``out_dir``.
            - The results have one row per row of ``df`` (per row and EPW when ``df`` has no
              ``epw`` column), in the order of the tasks, which is the same with one process
              or several: grouped by IDF and then by EPW, in the order of ``df`` within each
              group. Repeated rows (same IDF, EPW and parameter values) are simulated once,
              and each keeps its row.
            - An ``idf`` column in ``df`` may name each IDF by its identifier or file name; it
              must only name loaded IDFs (``buildings=[...]``).
            - Parameters that are not accim parameters (``additional_params`` of
              ``set_parameters``) are applied by BESOS in each simulation; with
              ``processes > 1`` they must be picklable.
            - Calling a random sampler again (e.g. ``sim.sampling_lhs(...)``) before a
              resumed call does not break the resume: the plan of the checkpoint takes its
              place, with a warning (``resume_plan_source='auto'``).
        
        Example::
        
            sim.run_parametric_simulation(
                out_dir='param_results',
                keep_dirs=True,
                sim_files_extensions=['.csv', '.idf'],
                sim_files_policy='keep',
            )
        
        Usage
        -----
        Use `SimulationBase.run_parametric_simulation` within ACCIM parametric and optimisation workflows.
        """
        if batch_size is not None and (not isinstance(batch_size, int) or batch_size <= 0):
            raise ValueError("Argument 'batch_size' must be a positive integer or None.")
        (sim_files_extensions_normalized, sim_files_policy_normalized) = normalize_sim_file_cleanup_options(
            sim_files_extensions=sim_files_extensions,
            sim_files_policy=sim_files_policy,
        )
        if sim_files_extensions_normalized is not None:
            if not keep_dirs:
                warnings.warn(
                    "sim_files_extensions/sim_files_policy were provided but keep_dirs=False. "
                    'Per-file cleanup is ignored because simulation directories are not kept.',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )
            else:
                self._warn_if_sim_file_cleanup_can_remove_csv(
                    sim_files_extensions=sim_files_extensions_normalized,
                    sim_files_policy=sim_files_policy_normalized,
                    context='run_parametric_simulation',
                )
        self._check_problem_is_that_of_the_session('run_parametric_simulation')
        if epws is None:
            epws = getattr(self, 'epws', [])
        if not epws:
            raise ValueError("No EPWs provided and no default EPWs found in class instance.")
        if df is None:
            df = getattr(self, 'parameters_values_df', None)
            if df is None:
                raise ValueError("Argument 'df' cannot be None if self.parameters_values_df is not populated. Run a sampling method first or provide 'df'.")
        else:
            # A plan with the parameter names of accim 0.x keeps working, with a DeprecationWarning
            df = params_dicts.rename_legacy_parameter_columns(df, "The plan 'df'")

        # The sampling of the plan, if it says it (since accim 1.2.0): the results keep it for the sensitivity analysis.
        # The rows chosen from a plan of Sobol or of Morris say its sampling too (pandas keeps the attrs) and are not
        # that plan: theirs is taken as one that does not say it
        df = self._drop_sampling_of_other_rows(df, context='run_parametric_simulation')
        plan_sampling = sampling_plans.sampling_of(df)
        df = self._filter_plan_by_mn_filter(df, context='run_parametric_simulation')
        if getattr(self, 'is_hook_setpoints', False):
            # The hook of the rows whose setpoints (those of the SET, of the ATHB or of the PMV) cross each other
            # cannot be made: they are found before the simulations, since theirs would fail after those of the rows
            # before them (since accim 1.2.0)
            set_setpoints.check_plan(df, self.buildings)

        out_dir = self._resolve_results_out_dir(
            out_dir=out_dir,
            accim_results_root=accim_results_root,
        )
        os.makedirs(out_dir, exist_ok=True)
        self._warn_if_out_dir_too_long_for_energyplus(out_dir, 'run_parametric_simulation')
        batches_dir = self._default_parametric_batches_dir(out_dir=out_dir)
        os.makedirs(batches_dir, exist_ok=True)

        checkpoint_path = self._default_parametric_checkpoint_path(out_dir=out_dir)
        if isinstance(resume_from_checkpoint, str):
            checkpoint_text = resume_from_checkpoint.strip()
            if len(checkpoint_text) == 0:
                raise ValueError("Argument 'resume_from_checkpoint' cannot be an empty string.")
            checkpoint_path = os.path.abspath(checkpoint_text)
            if os.path.exists(checkpoint_path):
                # Until 2027-01-01, another file (some results, the checkpoint of an optimisation) was lost: the run
                # started from scratch and wrote its checkpoint over it
                check_checkpoint(checkpoint_path, 'parametric')

        # Update the IDF backup with the exact building state used for this run
        self._save_idf_backup(label='pre_parametric', out_dir=out_dir)

        checkpoint_completed_signatures = set()
        checkpoint_batch_pickles = []
        legacy_checkpoint_seed_df = None
        checkpoint_input_plan = None
        resume_requested = bool(resume_from_checkpoint)
        if resume_requested:
            if os.path.exists(checkpoint_path):
                try:
                    checkpoint_state = self._load_parametric_checkpoint_state(checkpoint_path, epws=epws)
                except Exception as exc:
                    warnings.warn(
                        f'Could not read checkpoint at {checkpoint_path}: {exc}. Resume will start from scratch.',
                        UserWarning,
                        stacklevel=find_stack_level(),
                    )
                    checkpoint_state = {
                        'completed_signatures': set(),
                        'batch_pickles': [],
                        'legacy_results_df': None,
                        'input_plan': None,
                    }

                checkpoint_completed_signatures = set(
                    checkpoint_state.get('completed_signatures', set()) or set()
                )
                checkpoint_batch_pickles = []
                missing_batch_pickles = False
                # The results folder may have been moved: its batches are then beside the checkpoint
                moved_batches_dir = self._default_parametric_batches_dir(out_dir=os.path.dirname(checkpoint_path))
                for pickle_path in (checkpoint_state.get('batch_pickles', []) or []):
                    moved_path = os.path.join(moved_batches_dir, ntpath.basename(os.fspath(pickle_path)))
                    if os.path.exists(pickle_path):
                        checkpoint_batch_pickles.append(os.path.abspath(os.fspath(pickle_path)))
                    elif os.path.exists(moved_path):
                        checkpoint_batch_pickles.append(os.path.abspath(moved_path))
                    else:
                        missing_batch_pickles = True
                        warnings.warn(
                            f'Checkpoint references missing batch pickle: {pickle_path}. Its tasks are simulated '
                            'again.',
                            UserWarning,
                            stacklevel=find_stack_level(),
                        )
                if missing_batch_pickles:
                    # Only the tasks whose results can be read are completed
                    stored = self._merge_parametric_batch_pickles(batch_pickles=checkpoint_batch_pickles)
                    checkpoint_completed_signatures &= (
                        set(stored['_accim_task_signature']) if '_accim_task_signature' in stored.columns else set()
                    )

                legacy_checkpoint_seed_df = checkpoint_state.get('legacy_results_df')
                checkpoint_input_plan = checkpoint_state.get('input_plan')
            elif isinstance(resume_from_checkpoint, str):
                raise FileNotFoundError(
                    f"Checkpoint file not found: {checkpoint_path}"
                )
            else:
                warnings.warn(
                    f'resume_from_checkpoint=True but no checkpoint was found at {checkpoint_path}. '
                    'Starting a fresh run.',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )

        # Reconcile the provided 'df' with the sampling plan stored in the
        # checkpoint (if any). Samplers such as sampling_lhs() are NOT
        # deterministic: calling them again in a new session produces
        # different parameter values, so task signatures would never match
        # the checkpoint and resume_from_checkpoint would silently re-run
        # everything. 'resume_plan_source' controls which plan wins when
        # they differ (_plan_of_resume; default 'auto' reuses the checkpoint's
        # original plan if the sampler was called again, so resume keeps
        # working transparently across sessions).
        if (
            resume_requested
            and isinstance(checkpoint_input_plan, pd.DataFrame)
            and len(checkpoint_input_plan) > 0
        ):
            plans_match = self._parametric_plans_match(df, checkpoint_input_plan)
            if not plans_match:
                df = self._plan_of_resume(
                    plan=df,
                    checkpoint_plan=checkpoint_input_plan,
                    checkpoint_path=checkpoint_path,
                    resume_plan_source=resume_plan_source,
                )
                plan_sampling = sampling_plans.sampling_of(df)
            elif plan_sampling is None:
                # The same plan, read from a file that has not its attrs: its sampling is that of the checkpoint
                plan_sampling = sampling_plans.sampling_of(checkpoint_input_plan)

        if plan_sampling is not None and sampling_plans.sampling_of(df) != plan_sampling:
            # The plan of the checkpoints says its sampling too
            df = df.copy()
            df.attrs[sampling_plans.ATTR] = dict(plan_sampling)

        grouped_dfs = self._prepare_dataframe_for_buildings(df=df, epws=epws)
        # What the simulations of some rows cannot do is said before the first one, and not hours later
        buildings_by_idf = self._get_buildings_by_idf()
        bf_accim.check_combinations([(buildings_by_idf.get(idf), rows) for (idf, rows) in grouped_dfs.items()])
        warn_mild_design_days((idf, buildings_by_idf.get(idf), rows['epw'].unique() if 'epw' in rows.columns else epws)
                              for (idf, rows) in grouped_dfs.items())

        problem_names_inputs = self._get_problem_input_names()
        problem_names_outputs = self.problem.names('outputs') if hasattr(self, 'problem') and hasattr(self.problem, 'names') else getattr(self, 'outputs_names', [])
        output_specs = self._serialize_problem_outputs()
        add_output_specs = self._serialize_problem_add_outputs()
        add_output_names = self._get_problem_add_output_names()
        additional_params = self._get_additional_problem_parameters()
        # What the errors of the other processes say of the functions that they may not find
        of_the_session = ''
        if processes > 1:
            _check_readers_can_be_sent(output_specs + add_output_specs)
            of_the_session = _tell_what_is_of_the_session(output_specs + add_output_specs)
            _check_parameters_can_be_sent(additional_params)

        if isinstance(legacy_checkpoint_seed_df, pd.DataFrame) and len(legacy_checkpoint_seed_df) > 0:
            seed_pickle = self._save_parametric_batch_chunk(
                batch_results=legacy_checkpoint_seed_df,
                batches_dir=batches_dir,
                batch_idx=0,
                file_prefix='outputs_param_simulation_resume_seed',
            )
            if seed_pickle is not None:
                checkpoint_batch_pickles.append(seed_pickle)

        file_digests = {}

        def _tasks(**more):
            return self._iter_parametric_task_blueprints(
                grouped_dfs=grouped_dfs,
                epws=epws,
                out_dir=out_dir,
                problem_names_inputs=problem_names_inputs,
                problem_names_outputs=problem_names_outputs,
                output_specs=output_specs,
                add_output_specs=add_output_specs,
                add_output_names=add_output_names,
                keep_dirs=keep_dirs,
                keep_input=keep_input,
                sim_files_extensions=sim_files_extensions_normalized,
                sim_files_policy=sim_files_policy_normalized,
                digests=file_digests,
                **more,
            )

        # Signatures of the tasks in the order of the plan, repeated rows included, with the names of their weather
        # files: the results are returned in this order, whatever the order in which the simulations finish.
        task_order = [(task['signature'], task['worker_args'][2]) for task in _tasks()]
        task_signatures = {signature for (signature, _) in task_order}
        stored_tasks = {}
        if checkpoint_completed_signatures - task_signatures and task_signatures - checkpoint_completed_signatures:
            # The tasks of a study that was moved with its weather files have the signatures of the paths of before
            stored_tasks = {'stored_signatures': checkpoint_completed_signatures,
                            'stored_epws': self._weather_files_of_batches(checkpoint_batch_pickles)}
            task_order = [(task['signature'], task['worker_args'][2]) for task in _tasks(**stored_tasks)]
            task_signatures = {signature for (signature, _) in task_order}
        # Repeated rows of the plan (same IDF, EPW and parameter values) are simulated once.
        total_tasks = len(task_signatures)

        stored_signatures_count = len(checkpoint_completed_signatures)
        signatures_of_others = checkpoint_completed_signatures - task_signatures
        checkpoint_completed_signatures = checkpoint_completed_signatures.intersection(task_signatures)
        pending_tasks_count = len(task_signatures - checkpoint_completed_signatures)

        if resume_requested and signatures_of_others:
            print(
                f'[run_parametric_simulation] {len(signatures_of_others)} of the {stored_signatures_count} tasks of '
                'the checkpoint are not tasks of this run: another plan, IDF or EPW, or another content of these '
                'files, of those that they or the plan name or of the outputs (or a checkpoint of an earlier version '
                'of accim). Their results are not reused.'
            )
        if resume_requested and len(checkpoint_completed_signatures) > 0:
            print(
                '[run_parametric_simulation] Resuming from checkpoint: '
                f'{len(checkpoint_completed_signatures)}/{total_tasks} tasks already completed.'
            )

        if resume_requested:
            # The checkpoint that is resumed is not written over if it has results of another plan, or only of others
            resumed_path = checkpoint_path
            checkpoint_path = self._checkpoint_path_of_run(
                checkpoint_path=resumed_path, plan=df, task_signatures=task_signatures, resume_requested=True,
                epws=epws)
            if checkpoint_path != resumed_path:
                print(f'[run_parametric_simulation] The checkpoint at {resumed_path} has results of another plan and is '
                      f'kept: that of this run is {checkpoint_path}.')
            if checkpoint_path != resumed_path or not os.path.exists(resumed_path):
                signatures_of_others = set()  # They are in the checkpoint that is kept
            # The others of the same plan, such as those of an EPW that this run does not have, stay in its checkpoint
            if not checkpoint_completed_signatures and not signatures_of_others:
                checkpoint_batch_pickles = []

        completed_signatures = set(checkpoint_completed_signatures)
        batch_pickles = list(dict.fromkeys(checkpoint_batch_pickles))
        # The exceptions of the simulations that fail in this call, by task
        failures = {}
        any_success = bool(checkpoint_completed_signatures)

        def _failed_result(task: dict, error: Exception) -> dict:
            signature = str(task.get('signature'))
            failures[signature] = error
            if len(failures) == 5 and not any_success and total_tasks > 5:
                # The run goes on, since the other rows may be right, but it is told before it ends
                warnings.warn(
                    f'The first 5 simulations failed, out of {total_tasks}: if the cause is common to all of them, stop '
                    f'the run and correct it (stop_at_first_failure=True stops by itself). The last error: '
                    f'{_error_text(error)}',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )
            result = self._failed_evaluation_result(task=task, error=error)
            result['_accim_task_signature'] = signature
            return result

        if pending_tasks_count == 0 and total_tasks > 0:
            print('[run_parametric_simulation] No pending tasks to execute.')
        else:
            effective_batch_size = batch_size or max(1, pending_tasks_count)
            n_batches = max(1, (pending_tasks_count + effective_batch_size - 1) // effective_batch_size)
            from tqdm import tqdm

            batch_tasks = []
            batch_idx = 0

            def _run_parametric_batch(tasks_for_batch: list, current_batch_idx: int):
                nonlocal any_success
                if len(tasks_for_batch) == 0:
                    return []
                batch_results = []
                if processes > 1 and len(tasks_for_batch) > 1:
                    import concurrent.futures
                    import time as _time

                    max_retries = 2
                    remaining_tasks = list(tasks_for_batch)
                    attempt = 0
                    while remaining_tasks:
                        attempt += 1
                        completed_this_attempt = set()
                        futures = {}

                        def _keep_result(future):
                            """Keep what a finished future holds, the result or the error of its simulation."""
                            nonlocal any_success
                            task = futures[future]
                            task_signature = str(task.get('signature'))
                            try:
                                result = future.result()
                                result['_accim_task_signature'] = task_signature
                                any_success = True
                            except concurrent.futures.process.BrokenProcessPool:
                                raise
                            except Exception as exc:
                                if stop_at_first_failure:
                                    raise
                                result = _failed_result(task, exc)
                            batch_results.append(result)
                            completed_this_attempt.add(task_signature)

                        try:
                            # An interruption, or the first failure with stop_at_first_failure, ends the others
                            with SimulationPool(processes) as pool:
                                for task in remaining_tasks:
                                    future = pool.submit(
                                        _run_single_evaluation_worker,
                                        *task['worker_args'],
                                        **task.get('worker_kwargs', {}),
                                    )
                                    futures[future] = task
                                for future in tqdm(
                                    as_completed(futures),
                                    total=len(remaining_tasks),
                                    desc=f"Executing parametric simulations (batch {current_batch_idx}/{n_batches})",
                                    unit='row',
                                ):
                                    _keep_result(future)
                            # All tasks in this attempt finished without the pool breaking.
                            remaining_tasks = []
                        except concurrent.futures.process.BrokenProcessPool as exc:
                            # The simulations that had finished, and whose results were not read yet, are not repeated
                            for (future, task) in futures.items():
                                if str(task.get('signature')) in completed_this_attempt or not future.done():
                                    continue
                                if future.cancelled() or isinstance(
                                        future.exception(), concurrent.futures.process.BrokenProcessPool):
                                    continue
                                _keep_result(future)
                            remaining_tasks = [
                                task for task in remaining_tasks
                                if str(task.get('signature')) not in completed_this_attempt
                            ]
                            if not remaining_tasks:
                                break
                            if attempt > max_retries:
                                # Without any result in this batch, it is not one simulation that fails
                                stop = stop_at_first_failure or len(batch_results) == 0
                                warnings.warn(
                                    f"A worker process died unexpectedly (BrokenProcessPool) in batch "
                                    f"{current_batch_idx}/{n_batches} and the retry budget ({max_retries}) "
                                    f"was exhausted. {of_the_session}"
                                    + ("Re-raising so the caller can rely on "
                                       "checkpoint_every_batch/resume_from_checkpoint to resume later."
                                       if stop else
                                       f"Its {len(remaining_tasks)} pending task(s) are recorded as failed."),
                                    UserWarning,
                                    stacklevel=find_stack_level(),
                                )
                                if stop:
                                    raise
                                batch_results.extend(_failed_result(task, exc) for task in remaining_tasks)
                                break
                            warnings.warn(
                                "A worker process died unexpectedly (BrokenProcessPool), likely due to "
                                + ('the functions of the outputs' if of_the_session else
                                   'a transient OS/EnergyPlus crash') +
                                f", in batch {current_batch_idx}/{n_batches} (attempt {attempt}/{max_retries + 1}). "
                                f"{of_the_session}"
                                f"Retrying the {len(remaining_tasks)} pending task(s) in this batch with a "
                                "fresh process pool...",
                                UserWarning,
                                stacklevel=find_stack_level(),
                            )
                            _time.sleep(2)
                else:
                    for task in tqdm(
                        tasks_for_batch,
                        desc=f"Executing parametric simulations (batch {current_batch_idx}/{n_batches})",
                        unit='row',
                    ):
                        try:
                            result = _run_single_evaluation_worker(
                                *task['worker_args'],
                                **task.get('worker_kwargs', {}),
                            )
                            result['_accim_task_signature'] = str(task.get('signature'))
                            any_success = True
                        except Exception as exc:
                            if stop_at_first_failure:
                                raise
                            result = _failed_result(task, exc)
                        batch_results.append(result)

                return batch_results

            scheduled_signatures = set(checkpoint_completed_signatures)
            for task in _tasks(additional_params=additional_params, **stored_tasks):
                task_signature = str(task.get('signature'))
                if task_signature in scheduled_signatures:
                    continue
                scheduled_signatures.add(task_signature)
                task['signature'] = task_signature
                batch_tasks.append(task)
                if len(batch_tasks) < effective_batch_size:
                    continue

                batch_idx += 1
                batch_results = _run_parametric_batch(batch_tasks, batch_idx)
                batch_tasks = []

                completed_signatures.update(
                    result.get('_accim_task_signature')
                    for result in batch_results
                    if result.get('_accim_task_signature') not in failures
                )
                batch_pickle = self._save_parametric_batch_chunk(
                    batch_results=batch_results,
                    batches_dir=batches_dir,
                    batch_idx=batch_idx,
                )
                if batch_pickle is not None:
                    batch_pickles.append(batch_pickle)
                del batch_results
                gc.collect()

                if checkpoint_every_batch:
                    tracked_rows = self._save_parametric_checkpoint(
                        all_results=[],
                        checkpoint_path=checkpoint_path,
                        total_tasks=total_tasks,
                        completed_tasks=len(completed_signatures),
                        completed_signatures=completed_signatures | signatures_of_others,
                        batch_pickles=batch_pickles,
                        input_plan=df,
                    )
                    print(
                        '[run_parametric_simulation] Checkpoint saved '
                        f'({tracked_rows} tracked tasks, '
                        f'{len(completed_signatures)}/{total_tasks} tasks).'
                    )

            if len(batch_tasks) > 0:
                batch_idx += 1
                batch_results = _run_parametric_batch(batch_tasks, batch_idx)
                completed_signatures.update(
                    result.get('_accim_task_signature')
                    for result in batch_results
                    if result.get('_accim_task_signature') not in failures
                )
                batch_pickle = self._save_parametric_batch_chunk(
                    batch_results=batch_results,
                    batches_dir=batches_dir,
                    batch_idx=batch_idx,
                )
                if batch_pickle is not None:
                    batch_pickles.append(batch_pickle)
                del batch_results
                gc.collect()

                if checkpoint_every_batch:
                    tracked_rows = self._save_parametric_checkpoint(
                        all_results=[],
                        checkpoint_path=checkpoint_path,
                        total_tasks=total_tasks,
                        completed_tasks=len(completed_signatures),
                        completed_signatures=completed_signatures | signatures_of_others,
                        batch_pickles=batch_pickles,
                        input_plan=df,
                    )
                    print(
                        '[run_parametric_simulation] Checkpoint saved '
                        f'({tracked_rows} tracked tasks, '
                        f'{len(completed_signatures)}/{total_tasks} tasks).'
                    )

        batch_pickles = list(dict.fromkeys(batch_pickles))

        write_checkpoint = checkpoint_every_batch or resume_requested
        if failures and completed_signatures and not write_checkpoint:
            # So that a resume simulates only those that failed; never over the checkpoint of another study
            write_checkpoint = True
            checkpoint_path = self._checkpoint_path_of_run(
                checkpoint_path=checkpoint_path, plan=df, task_signatures=task_signatures, resume_requested=False)
        if write_checkpoint and total_tasks > 0:
            self._save_parametric_checkpoint(
                all_results=[],
                checkpoint_path=checkpoint_path,
                total_tasks=total_tasks,
                completed_tasks=len(completed_signatures),
                completed_signatures=completed_signatures | signatures_of_others,
                batch_pickles=batch_pickles,
                input_plan=df,
            )

        outputs_param_simulation = self._merge_parametric_batch_pickles(
            batch_pickles=batch_pickles,
            signatures=task_signatures,
        )

        if '_accim_task_signature' in outputs_param_simulation.columns:
            outputs_param_simulation = outputs_param_simulation[
                outputs_param_simulation['_accim_task_signature'].isin(task_signatures)
            ].copy()
            outputs_param_simulation = outputs_param_simulation.drop_duplicates(
                subset=['_accim_task_signature'],
                keep='last',
            )
            # One row per task, in the order of the plan (as with one process): parallel
            # simulations finish in any order, and repeated rows of the plan, simulated once,
            # keep a row each (the sensitivity analyses need one result per row of the sample).
            results_by_signature = outputs_param_simulation.set_index('_accim_task_signature', drop=False)
            in_order = [task for task in task_order if task[0] in results_by_signature.index]
            outputs_param_simulation = results_by_signature.loc[[signature for (signature, _) in in_order]].reset_index(
                drop=True)
            if 'epw' in outputs_param_simulation.columns:
                # Those of a checkpoint may have the path of another folder
                outputs_param_simulation['epw'] = [epwname for (_, epwname) in in_order]

        outputs_param_simulation = self._report_failed_simulations(
            outputs_param_simulation,
            first_error=next(iter(failures.values()), None),
            advice=(
                f'The call with resume_from_checkpoint=True (checkpoint: {checkpoint_path}) simulates only them.'
                if checkpoint_path == self._default_parametric_checkpoint_path(out_dir=out_dir) else
                f"The call with resume_from_checkpoint='{checkpoint_path}' simulates only them."
            ),
        )
        self._tell_empty_outputs(outputs_param_simulation)

        if total_tasks > 0 and len(outputs_param_simulation) == 0:
            warnings.warn(
                'No parametric evaluation results were produced. The resulting DataFrame is empty.',
                UserWarning,
                stacklevel=find_stack_level(),
            )

        if '_accim_task_signature' in outputs_param_simulation.columns:
            outputs_param_simulation = outputs_param_simulation.drop(
                columns=['_accim_task_signature']
            )
        
        if len(epws) > 1 or len(self.buildings) > 1:
            outputs_param_simulation = outputs_param_simulation.reset_index(drop=True)

        if keep_dirs and sim_files_extensions_normalized is not None and 'output_dir' in outputs_param_simulation.columns:
            cleanup_stats = self._cleanup_simulation_output_directories(
                sim_dirs=outputs_param_simulation['output_dir'].tolist(),
                sim_files_extensions=sim_files_extensions_normalized,
                sim_files_policy=sim_files_policy_normalized,
            )
            if cleanup_stats['removed_files'] > 0:
                print(
                    '[run_parametric_simulation] Simulation file cleanup applied '
                    f"(dirs={cleanup_stats['processed_dirs']}, removed_files={cleanup_stats['removed_files']}, "
                    f"errors={cleanup_stats['remove_errors']})."
                )
            
        outputs_param_simulation.attrs = getattr(outputs_param_simulation, 'attrs', {})
        if hasattr(self, 'problem') and hasattr(self.problem, 'names'):
            outputs_param_simulation.attrs['parameters_names'] = self._get_all_input_names()
            outputs_param_simulation.attrs['outputs_names'] = self.problem.names('outputs')
        elif hasattr(self, 'parameters_names') and hasattr(self, 'outputs_names'):
            outputs_param_simulation.attrs['parameters_names'] = self.parameters_names + self._get_external_input_names()
            outputs_param_simulation.attrs['outputs_names'] = self.outputs_names
        if plan_sampling is not None:
            # The sampling of the plan (since accim 1.2.0), which run_sensitivity_analysis reads from the results
            outputs_param_simulation.attrs[sampling_plans.ATTR] = dict(plan_sampling)
            
        self.outputs_param_simulation = outputs_param_simulation
        # The new results are in J, even if the previous ones were normalised.
        self._invalidate_normalized_df_types(df_types=['parametric'])
        self._discard_time_series_tables('parametric')
        self.evaluators = {} 
        
        import datetime
        timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        
        self.outputs_param_simulation.attrs['idf_backup_path'] = getattr(self, 'idf_backup_path', [])
        self.outputs_param_simulation.attrs['epws'] = epws
        if write_checkpoint:
            self.outputs_param_simulation.attrs['checkpoint_path'] = checkpoint_path
        
        _base = os.path.join(out_dir, f'outputs_param_simulation_{timestamp}')
        self.outputs_param_simulation.to_csv(f'{_base}.csv', index=False)
        self.outputs_param_simulation.to_excel(f'{_base}.xlsx', index=False)
        self.outputs_param_simulation.to_pickle(f'{_base}.pkl')
        
        import json as _json
        _json_payload = {
            'attrs': self.outputs_param_simulation.attrs,
            'data': self.outputs_param_simulation.to_dict(orient='list'),
            'idf_backup_path': getattr(self, 'idf_backup_path', []),
        }
        with open(f'{_base}.json', 'w', encoding='utf-8') as _f:
            _json.dump(_json_payload, _f, indent=2, default=str)
            
        self.outputs_param_simulation_filepath = f'{_base}.csv'
        self.epws = self.outputs_param_simulation.attrs.get('epws', [])
        self.last_run_type = 'parametric'
        
        if getattr(self, 'epw_mapping_rules', {}) or getattr(self, 'idf_mapping_rules', {}):
            self.apply_category_mapping(df_types=['parametric'])

        self._refresh_simulation_summary_after_results_change(
            df_source='parametric',
            context='run_parametric_simulation',
        )

        if export_summary_json:
            try:
                self.export_simulation_summary_json(
                    json_path=summary_json_path,
                    df_source='parametric',
                    refresh=False,
                )
            except Exception as exc:
                warnings.warn(
                    f'Could not export parametric simulation_summary JSON: {exc}',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )
        
        return self.outputs_param_simulation

    @staticmethod
    def _read_hourly_results(csv_path: Optional[str], pickle_path: Optional[str]) -> Optional[pd.DataFrame]:
        """The hourly table of the files that a load is given (``hourly_csv_path``, ``hourly_pickle_path``), or None."""
        if not csv_path and not pickle_path:
            return None
        return params_dicts.rename_legacy_parameter_columns(
            read_hourly_table(pickle_path or csv_path, 'pickle' if pickle_path else 'CSV'),
            'The loaded hourly results', category=UserWarning)

    def _note_names_of_loaded_results(self, table: pd.DataFrame, parameters_names: Optional[list],
                                      outputs_names: Optional[list], minimize_outputs: Optional[list] = None) -> None:
        """Write in the ``attrs`` of some loaded results what the call of the load says of them, which comes before what
        their file says. In a session without a problem of its own, a stand-in with the names of both takes its place
        (``MockProblem``).

        :param table: The loaded results.
        """
        (parameters_names, outputs_names) = ([names] if isinstance(names, str) else names
                                             for names in (parameters_names, outputs_names))
        attrs = table.attrs
        if parameters_names is not None:
            parameters_names = [params_dicts.resolve_parameter_name(name) for name in parameters_names]
            unknown = [name for name in parameters_names if name not in table.columns]
            if unknown:
                warnings.warn(f'parameters_names has names that are not columns of the loaded results: {unknown}. '
                              f'Their columns are {list(table.columns)}.', UserWarning, stacklevel=find_stack_level())
            if parameters_names or 'parameters_names' not in attrs:  # (an empty list: the results have no parameters)
                attrs['parameters_names'] = parameters_names
        if outputs_names:
            attrs['outputs_names'] = list(outputs_names)
        if minimize_outputs:
            attrs['minimize_outputs'] = list(minimize_outputs)
        if attrs.get('parameters_names') and attrs.get('outputs_names') and only_loaded_results(self):
            (self.parameters_names, self.outputs_names) = (attrs['parameters_names'], attrs['outputs_names'])
            self.problem = MockProblem(self.parameters_names, self.outputs_names, attrs.get('minimize_outputs'),
                                       attrs.get('constraints_names'), attrs.get('constraint_bounds'))

    def load_outputs_parametric(self, csv_path: str=None, pickle_path: str=None, json_path: str=None, hourly_csv_path: str=None, hourly_pickle_path: str=None, parameters_names: list=None, outputs_names: list=None) -> pd.DataFrame:
        """Loads outputs of a previous parametric simulation from a CSV, Pickle, or JSON file.
        This allows you to resume a parametric session without rerunning the simulations.
        It also refreshes ``self.simulation_summary`` for quick inspection.

        If the folder of the results was moved, or copied from another computer, the folders of the simulations
        (``output_dir``) and the backups of the IDFs are looked for beside the file that is loaded, and the results say
        their new paths (since 2027-01-01): load the file from that folder.

        The sensitivity analysis of the loaded results (``run_sensitivity_analysis`` and
        ``run_sensitivity_analysis_by_epw``) also needs the ranges of the parameters, which the results do not keep:
        give the session the parameters, the outputs and the problem of the study (``set_parameters``,
        ``set_output_readers`` and ``set_problem``, as before the simulations), before or after this method. In a
        session without them, the analysis raises a ``ValueError`` that says so.
        
        :param csv_path: path to the CSV file containing parametric simulation results.
        :param pickle_path: path to the Pickle file containing parametric simulation results (recommended).
        :param json_path: path to the JSON file containing parametric simulation results (human-readable).
        :param hourly_csv_path: path to the CSV file containing hourly parametric simulation results.
        :param hourly_pickle_path: path to the Pickle file containing hourly parametric simulation results.
        :param parameters_names: the names of the columns of the parameters. The pickle and the JSON files say them, and
            a CSV file does not: give them with it, for the hourly tables and those of days, months and run periods to
            have them (without them, these tables only have the parameters of accim, and a warning says so).
        :param outputs_names: the names of the outputs, which a CSV file does not say either.
        :return: pandas DataFrame containing the loaded parametric simulation outputs.
        :raises ValueError: If a file has no table of results, such as the checkpoint of a study (see
            ``resume_from_checkpoint`` in ``run_parametric_simulation``); the error says what it is. The session stays
            as it was.
        
        Usage
        -----
        Use `SimulationBase.load_outputs_parametric` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.load_outputs_parametric(csv_path=..., pickle_path=..., json_path=..., ...)
        """
        if not csv_path and (not pickle_path) and (not json_path):
            raise ValueError('A valid csv_path, pickle_path, or json_path must be provided.')
        results_path = pickle_path or json_path or csv_path
        # The results of accim 0.x have the parameter names of accim 0.x, which are renamed
        results = params_dicts.rename_legacy_parameter_columns(
            read_results(results_path, 'pickle' if pickle_path else 'JSON' if json_path else 'CSV'),
            'The loaded results', category=UserWarning)
        hourly_results = self._read_hourly_results(hourly_csv_path, hourly_pickle_path)
        # Nothing of the session has changed until here: a file that is not one of results leaves it as it was
        self.outputs_param_simulation = results
        if hourly_results is not None:
            self.outputs_param_simulation_hourly = hourly_results
            # The groups that split_by stored for the replaced hourly table do not describe the new one.
            self.outputs_param_simulation_hourly_by_category = None
        # (the backups of the IDFs, as the results said them when they were saved)
        self._find_moved_results(results_path, results.attrs.get('idf_backup_path'), self.outputs_param_simulation)
        # The loaded tables replace the previous ones, which may have been normalised.
        self._invalidate_normalized_df_types(
            df_types=['parametric', 'parametric_hourly'] if (hourly_pickle_path or hourly_csv_path) else ['parametric']
        )
        self._discard_time_series_tables('parametric', keep_hourly=bool(hourly_pickle_path or hourly_csv_path))
        # The file of the last run of this session has not the loaded results: it must not be updated with them
        self.outputs_param_simulation_filepath = None
        # What this call says of the results, with what their file does (until 2027-01-01, parameters_names was only
        # taken together with outputs_names)
        self._note_names_of_loaded_results(self.outputs_param_simulation, parameters_names, outputs_names)
        # A CSV file does not have them: the session keeps its own (since 2026-12-31; before, it lost them)
        self.epws = self.outputs_param_simulation.attrs.get('epws') or getattr(self, 'epws', None) or []
        self.last_run_type = 'parametric'
        # Restore category mapping rules saved in .attrs at apply_category_mapping time
        _epw_rules = self.outputs_param_simulation.attrs.get('epw_mapping_rules')
        _idf_rules = self.outputs_param_simulation.attrs.get('idf_mapping_rules')
        if _epw_rules or _idf_rules:
            self.epw_mapping_rules = _epw_rules or {}
            self.idf_mapping_rules = _idf_rules or {}
            print(f'  [info] Category mapping rules restored from pickle.')
        # Re-apply category mapping if rules are already set on this instance
        if getattr(self, 'epw_mapping_rules', {}) or getattr(self, 'idf_mapping_rules', {}):
            self.apply_category_mapping(df_types=['parametric'])
        # Re-apply epw_suffix_categories stored in attrs at add_epw_suffix_category time
        self._restore_epw_suffix_categories(self.outputs_param_simulation)

        self._refresh_simulation_summary_after_results_change(
            df_source='parametric',
            context='load_outputs_parametric',
        )
        return self.outputs_param_simulation

    def merge(
        self,
        other: 'Union[SimulationBase, List[SimulationBase]]',
        inplace: bool = False,
    ) -> 'SimulationBase':
        """Merges one or more simulation instances into this one by concatenating
        their result DataFrames, allowing you to combine multiple separate work
        sessions and analyse the full dataset together.
        
        The resulting instance inherits **all** metadata from ``self``
        (``building_floor_area``, ``epw_mapping_rules``, ``epw_suffix_categories``,
        etc.).  Scalar/dict metadata from ``other`` is merged only when
        ``self`` does not already have a value for that attribute.

        If the sessions have results of other IDFs, each IDF keeps the floor area that it
        has in its session, and ``set_building_floor_area()`` finds the models of all of
        them (until 2027-01-01, the area of one of them divided the energy of the others).
        
        ``other`` can be a **single instance** or a **list of instances**;
        in the list case they are merged sequentially into ``self``.
        
        For merging from a standalone list (without a pre-existing base instance)
        see the :meth:`merge_all` classmethod.

        Since 2026-12-31, ``pareto-optimal`` is computed again among the evaluations of
        all the sessions (each one kept its own, so a candidate that another session
        dominated stayed as optimal), the daily and run period tables are merged too, and
        sessions with results in J and in kWh/m2 are a ``ValueError``. If the objectives or
        the constraints of two sessions are not the same ones, or their results do not say
        them, each one keeps its own ``pareto-optimal``, with a warning, and so do those
        merged after them.
        
        Examples::
        
            # Two instances:
            sim_total = sim_a.merge(sim_b)
        
            # Many instances at once — all appended to sim_a:
            sim_total = sim_a.merge([sim_b, sim_c, sim_d])
        
            # In-place (mutates sim_a):
            sim_a.merge([sim_b, sim_c], inplace=True)
        
        :param other: A single :class:`SimulationBase` instance **or** a list of
            them whose data will be appended in order.
        :param inplace: If ``False`` (default), returns a **new** instance leaving
            all originals unchanged.  If ``True``, modifies ``self`` in-place and
            returns ``self``.
        :return: The merged simulation instance.
        :raises ValueError: If ``normalize_outputs()`` has converted a table of some of the
            sessions and not that of the others.
        
        Usage
        -----
        Use `SimulationBase.merge` within ACCIM parametric and optimisation workflows.
        """
        import copy
        import warnings

        # ── Handle list input — reduce sequentially ────────────────────────────
        if isinstance(other, list):
            if not other:
                return self if inplace else copy.deepcopy(self)
            for item in other:
                if not isinstance(item, SimulationBase):
                    raise TypeError(
                        f'merge() list elements must be SimulationBase instances, '
                        f'got {type(item).__name__}.'
                    )
            self._check_units_of_merge([self, *other])
            target = self if inplace else copy.deepcopy(self)
            for item in other:
                target._merge_one(item)
            return target

        # ── Single instance ────────────────────────────────────────────────────
        if not isinstance(other, SimulationBase):
            raise TypeError(
                f'merge() expects a SimulationBase instance or list, '
                f'got {type(other).__name__}.'
            )
        self._check_units_of_merge([self, other])
        target = self if inplace else copy.deepcopy(self)
        target._merge_one(other)
        return target

    @classmethod
    def _check_units_of_merge(cls, sessions: 'List[SimulationBase]') -> None:
        """Refuse the sessions that do not have a table of results in the same units: their rows would be in two
        columns, each one empty in the rows of the others.

        Parameters
        ----------
        sessions : list
            The instances to merge.

        Returns
        -------
        None

        Usage
        -----
        Internal helper of ``merge`` and ``merge_all``.

        Examples
        --------
        self._check_units_of_merge([self, other])
        """
        for (df_type, attr) in cls._normalizable_output_df_mapping().items():
            tables = [session for session in sessions
                      if isinstance(getattr(session, attr, None), pd.DataFrame) and not getattr(session, attr).empty]
            # (None: a table without energy has nothing in J)
            if len({session._is_table_in_kwh_per_m2(df_type) for session in tables} - {None}) > 1:
                raise ValueError(f'normalize_outputs() has converted {attr} to kWh/m2 in some of the sessions, and in '
                                 f'the others it is in J: convert it in all of them before the merge, or in none.')

    def _is_table_in_kwh_per_m2(self, df_type: str) -> Optional[bool]:
        """Whether the energy of a table of results is in kWh/m2.

        Parameters
        ----------
        df_type : str
            The table, as in ``normalize_outputs``.

        Returns
        -------
        Optional[bool]
            True if ``normalize_outputs`` converted it in this session, or in another one that saved it: it is a
            loaded table, and the names of all its columns of energy have the unit. None without energy.

        Usage
        -----
        Internal helper of ``_check_units_of_merge``.

        Examples
        --------
        self._is_table_in_kwh_per_m2('parametric')
        """
        if self._is_df_type_normalized(df_type):
            return True
        df = getattr(self, self._normalizable_output_df_mapping()[df_type])
        parameters = params_dicts.study_parameter_names(self, df)
        energy = [column for column in df.columns if column not in parameters and self._is_energy_like_column(column)
                  and pd.api.types.is_numeric_dtype(df[column])]
        return all(self._is_normalised_name(column) for column in energy) if energy else None

    def _pareto_of_merge(self, other: 'SimulationBase', merged_df: pd.DataFrame) -> pd.DataFrame:
        """``pareto-optimal`` of the evaluations of two sessions together.

        Parameters
        ----------
        other : SimulationBase
            The other session.
        merged_df : pd.DataFrame
            The rows of ``outputs_optimisation`` of both.

        Returns
        -------
        pd.DataFrame
            ``merged_df``, with the status of each row among all of them; if the objectives or the constraints of the
            sessions are not the same ones, with that of its own session, and a warning, which the attribute
            'pareto_of_each_session' of the table says for the next merges. If the results do not say their
            constraints (those of a CSV file), only the rows that were optimal in their own session are compared: those
            that meet the constraints, if any did.

        Usage
        -----
        Internal helper of ``_merge_one``.

        Examples
        --------
        merged_df = self._pareto_of_merge(other, merged_df)
        """
        if merged_df['pareto-optimal'].isna().any():
            return merged_df
        (objectives, constraints) = zip(*(self._goals_of_results(session) for session in (self, other)))
        columns = {self._column_of_output(name, merged_df.columns): name for (name, _) in objectives[0]}
        known = [value for value in constraints if value is not None]
        reason = None
        if any(session.outputs_optimisation.attrs.get('pareto_of_each_session') for session in (self, other)):
            # The constraints that its results say are those of the first of its sessions (until 2027-01-01, the front
            # was computed with them among the evaluations of all)
            reason = 'one of them is the merge of sessions that keep their own'
        elif not objectives[0] or objectives[0] != objectives[1] or None in columns:
            reason = ('their objectives are not the same ones or the results do not say them '
                      f'({objectives[0]}, {objectives[1]})')
        elif len(known) == 2 and known[0] != known[1]:
            reason = f'their constraints are not the same ones ({known[0]}, {known[1]})'
        elif known and any(name not in session.outputs_optimisation.columns
                           or session.outputs_optimisation[name].isna().all()
                           for (name, _) in known[0] for session in (self, other)):
            reason = f'the results of one of them do not have the constraints of the other ({known[0]}), or in kWh/m2'
        if reason is not None:
            warnings.warn("[merge] 'pareto-optimal' is still that of each session: it cannot be computed among the "
                          f'evaluations of both, because {reason}.', UserWarning, stacklevel=find_stack_level())
            merged_df.attrs['pareto_of_each_session'] = True
            return merged_df
        rows = merged_df.rename(columns=columns)
        bounds = dict(known[0]) if known else {}
        if not bounds and len(known) < 2:
            rows = rows[rows['pareto-optimal'].astype(bool)]
        problem = MockProblem(None, *zip(*objectives[0]), list(bounds), list(bounds.values()))
        status = self._annotate_pareto_status(rows.copy(), rows, group_by=merged_df.attrs.get('pareto_group_by'),
                                              problem=problem)
        merged_df['pareto-optimal'] = status['pareto-optimal'].reindex(merged_df.index, fill_value=False).astype(bool)
        return merged_df

    @staticmethod
    def _goals_of_results(session: 'SimulationBase') -> tuple:
        """The objectives and the constraints of the evaluations of a session.

        Parameters
        ----------
        session : SimulationBase
            A session with the results of an optimisation.

        Returns
        -------
        tuple
            The name of each objective with whether it is minimised, and the name of each constraint with its bound:
            what the results say or, if they do not, those of the problem of the session. The constraints are None if
            neither says them.

        Usage
        -----
        Internal helper of ``_pareto_of_merge``.

        Examples
        --------
        (objectives, constraints) = self._goals_of_results(other)
        """
        (attrs, problem) = (session.outputs_optimisation.attrs, getattr(session, 'problem', None))
        problem = problem if hasattr(problem, 'names') else MockProblem(None, None)
        names = attrs.get('outputs_names') or problem.names('outputs') or []
        minimised = attrs.get('minimize_outputs') or getattr(problem, 'minimize_outputs', None) or [True] * len(names)
        objectives = [(str(name), True if value is None else bool(value)) for (name, value) in zip(names, minimised)]
        said = 'constraints_names' in attrs
        names = attrs['constraints_names'] if said else problem.names('constraints')
        if names is None:
            return objectives, None
        bounds = (attrs.get('constraint_bounds') if said else getattr(problem, 'constraint_bounds', None)) or []
        return objectives, [(str(name), re.sub(r'\s+', '', str(bound))) for (name, bound) in zip(names, bounds)]

    def _merge_one(self, other: 'SimulationBase') -> None:
        """Internal helper: merges a single ``other`` instance into ``self`` in-place.
        
        Usage
        -----
        Use `SimulationBase._merge_one` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._merge_one(other=...)
        """
        import warnings

        idfs_of_each = [session._idfs_of_the_results() for session in (self, other)]

        # ── DataFrames to concatenate ──────────────────────────────────────────
        rows_of_each = {}
        for (df_type, attr) in self._normalizable_output_df_mapping().items():
            self_df  = getattr(self,  attr, None)
            other_df = getattr(other, attr, None)

            # Normalise: treat empty DataFrames the same as None
            if self_df  is not None and hasattr(self_df,  'empty') and self_df.empty:
                self_df = None
            if other_df is not None and hasattr(other_df, 'empty') and other_df.empty:
                other_df = None

            rows_of_each[df_type] = (0 if self_df is None else len(self_df), 0 if other_df is None else len(other_df))
            if self_df is None and other_df is None:
                continue
            elif self_df is None:
                setattr(self, attr, other_df.copy())
                if other._is_df_type_normalized(df_type):
                    self._get_normalized_output_df_types().add(df_type)
            elif other_df is None:
                pass  # keep self_df as-is
            else:
                merged_df = pd.concat([self_df, other_df], ignore_index=True)
                merged_df.attrs.update(self_df.attrs)   # self attrs win
                # ... but for the sampling of the plan (since accim 1.2.0): the rows of two plans are those of plans
                # of a sampling only if both were drawn with it, and are not those of the plan of either
                merged_df.attrs.pop(sampling_plans.ATTR, None)
                merged_sampling = sampling_plans.merged_sampling(self_df, other_df)
                if merged_sampling is not None:
                    merged_df.attrs[sampling_plans.ATTR] = merged_sampling
                for (key, joined) in (('epws', self._join_epws), ('idf_backup_path', self._join_idf_backups)):
                    if key in merged_df.attrs or key in other_df.attrs:
                        merged_df.attrs[key] = joined(self_df.attrs.get(key), other_df.attrs.get(key))
                if attr == 'outputs_optimisation':
                    merged_df = self._pareto_of_merge(other, merged_df)
                setattr(self, attr, merged_df)
                if other._is_df_type_normalized(df_type):  # the rows of this session are in kWh/m2 too
                    self._get_normalized_output_df_types().add(df_type)
        self._refresh_after_merge(rows_of_each)

        # ── Merge scalar / dict metadata ───────────────────────────────────────
        self.epws = self._join_epws(getattr(self, 'epws', None), getattr(other, 'epws', None))
        self.idf_backup_path = self._join_idf_backups(
            getattr(self, 'idf_backup_path', None), getattr(other, 'idf_backup_path', None))

        # building_floor_area: merge dicts; warn on incompatible scalars
        (self_area, other_area) = (getattr(session, 'building_floor_area', None) for session in (self, other))
        if all(idfs_of_each) and set(idfs_of_each[0]) != set(idfs_of_each[1]):
            # One area is that of the IDFs of its session, not of those that only the other one has
            (self_area, other_area) = (
                area if area is None or isinstance(area, dict) else dict.fromkeys(idfs, area)
                for (area, idfs) in zip((self_area, other_area), idfs_of_each))
        if self_area is None:
            self_area = other_area
        elif isinstance(self_area, dict) and isinstance(other_area, dict):
            self_area = {**other_area, **self_area}   # self wins
        elif other_area is not None and self_area != other_area:
            warnings.warn(
                f'[merge] building_floor_area differs between instances '
                f'(self={self_area!r}, other={other_area!r}). '
                f'Keeping self value.',
                UserWarning,
                stacklevel=find_stack_level(),
            )
        if self_area is not None:
            self.building_floor_area = self_area

        # epw_mapping_rules / idf_mapping_rules: self wins; warn if different
        for rule_attr in ('epw_mapping_rules', 'idf_mapping_rules'):
            self_rule  = getattr(self,  rule_attr, {})
            other_rule = getattr(other, rule_attr, {})
            if not self_rule and other_rule:
                setattr(self, rule_attr, other_rule)
            elif self_rule and other_rule and self_rule != other_rule:
                warnings.warn(
                    f'[merge] {rule_attr} differs between instances. '
                    f'Keeping self value.',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )

        # epw_suffix_categories: merge dicts; self keys take priority
        self_sc  = dict(getattr(self,  'epw_suffix_categories', {}) or {})
        other_sc = dict(getattr(other, 'epw_suffix_categories', {}) or {})
        self.epw_suffix_categories = {**other_sc, **self_sc}

        for (df_type, what) in (('parametric', 'parametric rows'), ('optimisation', 'evaluations of optimisations')):
            (n_self, n_other) = rows_of_each[df_type]
            if n_self + n_other > 0:
                print(f'  [info] merge: now {n_self + n_other} {what} (+{n_other} from other).')

    @staticmethod
    def _join_epws(own: Any, others: Any) -> list:
        """The weather files of two sessions, in their order and once each.

        Parameters
        ----------
        own, others : list or None
            Those of each session.

        Returns
        -------
        list

        Usage
        -----
        Internal helper of ``_merge_one``.

        Examples
        --------
        self._join_epws(['Seville.epw'], ['Seville.epw', 'Madrid.epw'])
        """
        return list(dict.fromkeys([*(own or []), *(others or [])]))

    def _join_idf_backups(self, own: Any, others: Any) -> Union[None, str, list]:
        """The copies of the models of two sessions: those of the first one, and of the other one, those of the IDFs
        that the first one does not have.

        Parameters
        ----------
        own, others : str, list or None
            ``idf_backup_path`` of each session.

        Returns
        -------
        None, str or list
            As ``idf_backup_path``: a path if there is one.

        Usage
        -----
        Internal helper of ``_merge_one``.

        Examples
        --------
        self._join_idf_backups('accim_idf_backup_a.idf', 'accim_idf_backup_b.idf')
        """
        (own, others) = ([paths] if isinstance(paths, str) else list(paths or []) for paths in (own, others))
        names = {self._normalise_floor_area_idf_name(path) for path in own}
        joined = own + [path for path in others if self._normalise_floor_area_idf_name(path) not in names]
        return (joined[0] if len(joined) == 1 else joined) if joined else None

    def _refresh_after_merge(self, rows_of_each: dict) -> None:
        """What a session derives from its tables of results, after the merge of those of another one.

        Parameters
        ----------
        rows_of_each : dict
            The rows of each table in this session and in the other, before the merge.

        Returns
        -------
        None

        Usage
        -----
        Internal helper of ``_merge_one``.

        Examples
        --------
        self._refresh_after_merge(rows_of_each)
        """
        for (source, prefix) in (('parametric', 'outputs_param_simulation'), ('optimisation', 'outputs_optimisation')):
            (own, others) = rows_of_each[source]
            if others == 0:
                continue
            # The groups of split_by are those of the rows of before, and the files, those of one of the sessions
            setattr(self, f'{prefix}_hourly_by_category', None)
            setattr(self, f'{prefix}_aggregated_by_category', {})
            setattr(self, f'{prefix}_filepath', None)
            partial = [f'{prefix}_{frequency}' for frequency in ('hourly', 'daily', 'monthly', 'runperiod')
                       if own > 0 and (rows_of_each[f'{source}_{frequency}'][0] > 0)
                       != (rows_of_each[f'{source}_{frequency}'][1] > 0)]
            if partial:
                warnings.warn(f'[merge] {", ".join(partial)} has only the simulations of one of the sessions, since the '
                              'other did not have that table: make it again to have those of both.',
                              UserWarning, stacklevel=find_stack_level())
            if source == 'optimisation' and hasattr(self, '_set_paths_of_the_optimisation'):
                self._set_paths_of_the_optimisation()
            self._refresh_simulation_summary_after_results_change(df_source=source, context='merge')
        self._refresh_outputs_normalized_flag()

    @classmethod
    def merge_all(
        cls,
        instances: 'List[SimulationBase]',
        inplace: bool = False,
    ) -> 'SimulationBase':
        """Merges a **list** of simulation instances into a single one by
        concatenating all result DataFrames in order.
        
        The first element of the list is used as the base (its metadata takes
        priority).  This is equivalent to ``instances[0].merge(instances[1:])``.
        
        Example::
        
            sims = []
            for pkl in ['session_a.pkl', 'session_b.pkl', 'session_c.pkl']:
                s = ParametricSimulation()
                s.load_outputs_parametric(pickle_path=pkl)
                sims.append(s)
        
            sim_total = ParametricSimulation.merge_all(sims)
            print(len(sim_total.outputs_param_simulation))
            # → sum of all rows across all sessions
        
        :param instances: Non-empty list of :class:`SimulationBase` instances
            (or subclasses) to merge in order.
        :param inplace: If ``True``, modifies ``instances[0]`` in-place instead
            of creating a deep copy as the base.
        :return: The merged simulation instance.
        :raises ValueError: If ``instances`` is empty, or if ``normalize_outputs()`` has converted a table of
            some of them and not that of the others.
        :raises TypeError: If any element is not a :class:`SimulationBase`.
        
        Usage
        -----
        Use `SimulationBase.merge_all` within ACCIM parametric and optimisation workflows.
        """
        import copy

        if not instances:
            raise ValueError('merge_all() requires a non-empty list of instances.')
        for i, item in enumerate(instances):
            if not isinstance(item, SimulationBase):
                raise TypeError(
                    f'merge_all() element at index {i} must be a SimulationBase '
                    f'instance, got {type(item).__name__}.'
                )
        cls._check_units_of_merge(instances)
        base = instances[0] if inplace else copy.deepcopy(instances[0])
        for other in instances[1:]:
            base._merge_one(other)
        return base


def _legacy_attribute(old: str, new: str) -> property:
    """A deprecated alias of an attribute of the simulations (its name in accim 0.x)."""
    def getter(self):
        warn_deprecated(f'The attribute {old}', new)
        return getattr(self, new)

    def setter(self, value):
        warn_deprecated(f'The attribute {old}', new)
        setattr(self, new, value)

    return property(getter, setter, doc=f'Deprecated alias of ``{new}`` (its name before accim 1.0.0).')


for _old, _new in _LEGACY_ATTRIBUTES.items():
    setattr(SimulationBase, _old, _legacy_attribute(_old, _new))


class ParametricSimulation(SimulationBase):
    """Specialization of SimulationBase for parametric simulations.
    
    This class handles parameter sampling, running multiple simulations with different
    parameter values, and collecting/analyzing parametric simulation results.
    
    Parameters specific to parametric simulations:

    - outputs_param_simulation: main results DataFrame
    - outputs_param_simulation_hourly: hourly-level expanded results
    - outputs_param_simulation_monthly: monthly-level aggregated results
    - outputs_param_simulation_filepath: path to saved results
    
    Methods specific to parametric simulations:

    - sampling_*(): parameter sampling strategies
    - run_parametric_simulation(): execute parametric simulation
    - load_outputs_parametric(): restore previous parametric results
    
    .. versionadded:: 0.8.0
        Introduced as the dedicated class for parametric workflows.
    
    Usage
    -----
    Use `ParametricSimulation` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    obj = ParametricSimulation()
    """

    @accepts_legacy_kwargs(_LEGACY_ARGUMENTS)
    def __init__(
            self,
            buildings: Union[Any, List] = None,
            epws: list = None,
            parameters_type: Literal['accim custom model', 'accim predefined model', 'apmv setpoints', 'epmv setpoints',
                                     'set setpoints', 'sun2026 setpoints', 'athb setpoints', 'pmv hook setpoints',
                                     None] = None,
            output_type: Literal['standard', 'custom', 'detailed', 'simplified'] = 'standard',
            keep_existing_outputs: bool = True,
            output_frequencies: List[allowed_output_freqs] = ['hourly'],
            script_type: Literal['vrf_mm', 'vrf_ac', 'ex_ac'] = 'vrf_mm',
            supply_air_temp_input_method: Literal['temperature difference', 'supply air temperature'] = 'temperature difference',
            add_building_averages: bool = False,
            debug_ems: bool = False,
            verbose: bool = True,
            outputs_dataframe: pd.DataFrame = None,
            energyplus_version: str = None,
            vrf_availability_schedule: str = 'On 24/7',
            vrf_eer: float = 2,
            vrf_cop: float = 2.1,
            hvac_zone_map: dict = None,
            bypass_add_accis: bool = False,
            building: Any = None,
            accim_results_root: Optional[str] = None,
            remove_output_tables: bool = True,
            existing_hvac_operative_temperature_control: bool = True,
            existing_hvac_availability_schedule: Optional[str] = None,
            existing_hvac_widen_outdoor_temperature_limits: bool = False,
            existing_hvac_ideal_loads_backup: bool = False,
            existing_hvac_radiant_setpoints: bool = True,
            report_long_term_discomfort: bool = False,
            long_term_range: Optional[Sequence[Any]] = None,
            setpoints_arguments: Optional[dict] = None,
            idf_writer: str = 'eppy_units_table',
    ):
        """Initialize a parametric simulation.
        
        :param buildings: one BESOS/eppy IDF object or a list of IDF objects.
        :param epws: one EPW filename or a list of EPW filenames.
        :param parameters_type: parameter workflow to prepare: accim custom model,
            accim predefined model, apmv setpoints, epmv setpoints, set setpoints, sun2026 setpoints, athb setpoints
            or pmv hook setpoints (the setpoints of the SET, of comfort standard 24, of the ATHB and of the PMV of a
            hook, since accim 1.2.0: see ``SimulationBase``), or None.
        :param output_type: output selection preset used by addAccis.
        :param keep_existing_outputs: keep existing IDF output objects when addAccis runs.
        :param output_frequencies: output frequencies requested from EnergyPlus.
        :param script_type: ACCIM script type: vrf_mm, vrf_ac, or ex_ac.
        :param supply_air_temp_input_method: ACCIM supply-air-temperature input mode.
        :param add_building_averages: create average outputs in addAccis.
        :param debug_ems: True to make EnergyPlus write the EDD file of the EMS (for debugging).
        :param verbose: print addAccis progress messages.
        :param outputs_dataframe: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param energyplus_version: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_availability_schedule: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_eer: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_cop: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param hvac_zone_map: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param bypass_add_accis: skip addAccis/apply_apmv_setpoints preparation (with set setpoints, sun2026
            setpoints, athb setpoints and pmv hook setpoints, the models then have the ACCIS, and those without the
            setpoints get them: see ``SimulationBase``).
        :param building: legacy alias for buildings, accepted for backward compatibility.
        :param accim_results_root: optional base directory used to resolve
            relative output directories.
        :param remove_output_tables: when True, removes Output:Table:Monthly and
            Output:Table:Annual objects from each IDF during initialization.
        :param existing_hvac_operative_temperature_control: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_availability_schedule: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_widen_outdoor_temperature_limits: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_ideal_loads_backup: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_radiant_setpoints: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param report_long_term_discomfort: forwarded to ``accim.sim.accis.add_accis_to_idf``: True to add the outputs
            of the long-term discomfort of each zone and of the building (``Hours Above Upper Limit_<zone>``,
            ``Degree Hours Above Upper Limit_<zone>``..., :mod:`accim.sim.ems.long_term_discomfort`), which the
            reducers ``hours_outside_range`` and ``degree_hours`` of
            :mod:`accim.parametric_and_optimisation.objectives` read (accim predefined and custom models). With
            'apmv setpoints' and 'epmv setpoints', True adds the PPD-weighted hours of each zone instead, Method C of
            CEN/TR 16798-2 (``PPD Weighted Hours_<zone>``, ``report_ppd_weighted_hours`` of the functions of
            :mod:`accim.sim.apmv`), which the reducer ``ppd_weighted_hours`` reads.
        :param long_term_range: forwarded to ``accim.sim.accis.add_accis_to_idf``, with
            ``report_long_term_discomfort``: None (the default) for the range of the setpoints without the
            tolerance, or ``('en16798', category)`` or ``('en16798', category, building_type)`` for the constant
            limits of EN 16798-1:2019, Table B.2, the same for all the comfort standards of the plan, or
            `('en16798_seasonal', category, building_type)` for the ranges of the heating and cooling seasons of
            its Table B.5, by the running mean outdoor temperature of each timestep
            (:func:`accim.sim.ems.long_term_discomfort.long_term_limits`); a ``ValueError`` with 'apmv setpoints'
            and 'epmv setpoints', whose range is that of their setpoints.
        :param setpoints_arguments: with 'set setpoints', 'sun2026 setpoints', 'athb setpoints' and 'pmv hook
            setpoints' (since accim 1.2.0), a dictionary with the arguments of
            ``accim.sim.comfort_hooks.apply_set_setpoints``, ``apply_sun2026_setpoints``, ``apply_athb_setpoints`` or
            ``apply_pmv_hook_setpoints`` (but
            for the model and ``output_frequencies``), the values of the models that the parameters of the study do
            not change, such as ``{'set_cooling_setpoint': 27, 'set_heating_setpoint': 21, 'met': 1.1, 'clo': 0.5,
            'air_speed': 0.1}`` or ``{'ems_fallback': True}``; None for the defaults of the function (see
            ``SimulationBase``).
        :param idf_writer: how eppy writes the models of the simulations (since accim 1.2.0): 'eppy_units_table'
            (the default), with the units of the fields read from a table, which with eppy 0.6 writes the same files
            in a fraction of the time (:func:`accim.sim.accis.units_from_table`), or 'eppy', eppy as it is (see
            ``SimulationBase``).

        Usage
        -----
        Use `ParametricSimulation.__init__` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        obj = ParametricSimulation(buildings=..., epws=..., parameters_type=..., ...)
        """
        super().__init__(
            buildings=buildings,
            epws=epws,
            parameters_type=parameters_type,
            output_type=output_type,
            keep_existing_outputs=keep_existing_outputs,
            output_frequencies=output_frequencies,
            script_type=script_type,
            supply_air_temp_input_method=supply_air_temp_input_method,
            add_building_averages=add_building_averages,
            debug_ems=debug_ems,
            verbose=verbose,
            outputs_dataframe=outputs_dataframe,
            energyplus_version=energyplus_version,
            vrf_availability_schedule=vrf_availability_schedule,
            vrf_eer=vrf_eer,
            vrf_cop=vrf_cop,
            hvac_zone_map=hvac_zone_map,
            bypass_add_accis=bypass_add_accis,
            building=building,
            accim_results_root=accim_results_root,
            remove_output_tables=remove_output_tables,
            existing_hvac_operative_temperature_control=existing_hvac_operative_temperature_control,
            existing_hvac_availability_schedule=existing_hvac_availability_schedule,
            existing_hvac_widen_outdoor_temperature_limits=existing_hvac_widen_outdoor_temperature_limits,
            existing_hvac_ideal_loads_backup=existing_hvac_ideal_loads_backup,
            existing_hvac_radiant_setpoints=existing_hvac_radiant_setpoints,
            report_long_term_discomfort=report_long_term_discomfort,
            long_term_range=long_term_range,
            setpoints_arguments=setpoints_arguments,
            idf_writer=idf_writer,
        )
        # Parametric-specific attributes
        self.outputs_param_simulation = None
        self.outputs_param_simulation_hourly = None
        self.outputs_param_simulation_hourly_by_category = None
        self.outputs_param_simulation_monthly = None
        self.outputs_param_simulation_daily = None
        self.outputs_param_simulation_runperiod = None
        self.outputs_param_simulation_aggregated_by_category = {}
        self.outputs_param_simulation_filepath = None

    @property
    def outputs_param_sim(self):
        """Backward-compatible alias for outputs_param_simulation.
        
        Usage
        -----
        Use `ParametricSimulation.outputs_param_sim` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.outputs_param_sim()
        """
        return self.outputs_param_simulation

    @outputs_param_sim.setter
    def outputs_param_sim(self, value):
        """Set the backward-compatible alias `outputs_param_simulation`.

        Parameters
        ----------
        value : Any
            Value assigned to `outputs_param_simulation`.

        Returns
        -------
        None
            Updates the canonical parametric outputs attribute.

        Usage
        -----
        Use for legacy code paths expecting the `outputs_param_sim` alias.

        Examples
        --------
        sim.outputs_param_sim = df
        """
        self.outputs_param_simulation = value


class OptimisationSimulation(SimulationBase):
    """Specialization of SimulationBase for multi-objective optimization.
    
    This class handles multi-objective optimization using various genetic/evolutionary
    algorithms (NSGA-II, EpsNSGAII, etc.), Pareto analysis, and optimization-specific
    output management.
    
    Parameters specific to optimization:

    - outputs_optimisation: complete evaluation history (dominated + non-dominated)
    - outputs_optimisation_filepath: path to saved results
    - optimisation_csv_paths_non_dominated: paths to non-dominated simulation outputs
    - optimisation_csv_paths_dominated: paths to dominated simulation outputs
    - optimisation_csv_paths_non_dominated_by_epw: non-dominated paths grouped by EPW
    - optimisation_csv_paths_dominated_by_epw: dominated paths grouped by EPW
    - evaluators: tracking of besos evaluators per IDF/EPW combination
    
    Methods specific to optimization:

    - run_optimisation(): execute multi-objective optimization
    - estimate_optimisation_sims(): preview expected run count
    - load_outputs_optimisation(): restore previous optimization results
    - get_hourly_df_optimisation(): retrieve hourly data from optimization
    - get_monthly_df_optimisation(): retrieve monthly data from optimization
    
    .. versionadded:: 0.8.0
        Introduced as the dedicated class for optimisation workflows.
    
    Usage
    -----
    Use `OptimisationSimulation` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    obj = OptimisationSimulation()
    """

    @accepts_legacy_kwargs(_LEGACY_ARGUMENTS)
    def __init__(
            self,
            buildings: Union[Any, List] = None,
            epws: list = None,
            parameters_type: Literal['accim custom model', 'accim predefined model', 'apmv setpoints', 'epmv setpoints',
                                     'set setpoints', 'sun2026 setpoints', 'athb setpoints', 'pmv hook setpoints',
                                     None] = None,
            output_type: Literal['standard', 'custom', 'detailed', 'simplified'] = 'standard',
            keep_existing_outputs: bool = True,
            output_frequencies: List[allowed_output_freqs] = ['hourly'],
            script_type: Literal['vrf_mm', 'vrf_ac', 'ex_ac'] = 'vrf_mm',
            supply_air_temp_input_method: Literal['temperature difference', 'supply air temperature'] = 'temperature difference',
            add_building_averages: bool = False,
            debug_ems: bool = False,
            verbose: bool = True,
            outputs_dataframe: pd.DataFrame = None,
            energyplus_version: str = None,
            vrf_availability_schedule: str = 'On 24/7',
            vrf_eer: float = 2,
            vrf_cop: float = 2.1,
            hvac_zone_map: dict = None,
            bypass_add_accis: bool = False,
            building: Any = None,
            accim_results_root: Optional[str] = None,
            remove_output_tables: bool = True,
            existing_hvac_operative_temperature_control: bool = True,
            existing_hvac_availability_schedule: Optional[str] = None,
            existing_hvac_widen_outdoor_temperature_limits: bool = False,
            existing_hvac_ideal_loads_backup: bool = False,
            existing_hvac_radiant_setpoints: bool = True,
            report_long_term_discomfort: bool = False,
            long_term_range: Optional[Sequence[Any]] = None,
            setpoints_arguments: Optional[dict] = None,
            idf_writer: str = 'eppy_units_table',
    ):
        """Initialize an optimisation simulation.
        
        :param buildings: one BESOS/eppy IDF object or a list of IDF objects.
        :param epws: one EPW filename or a list of EPW filenames.
        :param parameters_type: parameter workflow to prepare: accim custom model,
            accim predefined model, apmv setpoints, epmv setpoints, set setpoints, sun2026 setpoints, athb setpoints
            or pmv hook setpoints (the setpoints of the SET, of comfort standard 24, of the ATHB and of the PMV of a
            hook, since accim 1.2.0: see ``SimulationBase``), or None.
        :param output_type: output selection preset used by addAccis.
        :param keep_existing_outputs: keep existing IDF output objects when addAccis runs.
        :param output_frequencies: output frequencies requested from EnergyPlus.
        :param script_type: ACCIM script type: vrf_mm, vrf_ac, or ex_ac.
        :param supply_air_temp_input_method: ACCIM supply-air-temperature input mode.
        :param add_building_averages: create average outputs in addAccis.
        :param debug_ems: True to make EnergyPlus write the EDD file of the EMS (for debugging).
        :param verbose: print addAccis progress messages.
        :param outputs_dataframe: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param energyplus_version: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_availability_schedule: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_eer: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_cop: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param hvac_zone_map: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param bypass_add_accis: skip addAccis/apply_apmv_setpoints preparation (with set setpoints, sun2026
            setpoints, athb setpoints and pmv hook setpoints, the models then have the ACCIS, and those without the
            setpoints get them: see ``SimulationBase``).
        :param building: legacy alias for buildings, accepted for backward compatibility.
        :param accim_results_root: optional base directory used to resolve
            relative output directories.
        :param remove_output_tables: when True, removes Output:Table:Monthly and
            Output:Table:Annual objects from each IDF during initialization.
        :param existing_hvac_operative_temperature_control: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_availability_schedule: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_widen_outdoor_temperature_limits: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_ideal_loads_backup: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_radiant_setpoints: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param report_long_term_discomfort: forwarded to ``accim.sim.accis.add_accis_to_idf``: True to add the outputs
            of the long-term discomfort of each zone and of the building (``Hours Above Upper Limit_<zone>``,
            ``Degree Hours Above Upper Limit_<zone>``..., :mod:`accim.sim.ems.long_term_discomfort`), which the
            reducers ``hours_outside_range`` and ``degree_hours`` of
            :mod:`accim.parametric_and_optimisation.objectives` read (accim predefined and custom models). With
            'apmv setpoints' and 'epmv setpoints', True adds the PPD-weighted hours of each zone instead, Method C of
            CEN/TR 16798-2 (``PPD Weighted Hours_<zone>``, ``report_ppd_weighted_hours`` of the functions of
            :mod:`accim.sim.apmv`), which the reducer ``ppd_weighted_hours`` reads.
        :param long_term_range: forwarded to ``accim.sim.accis.add_accis_to_idf``, with
            ``report_long_term_discomfort``: None (the default) for the range of the setpoints without the
            tolerance, or ``('en16798', category)`` or ``('en16798', category, building_type)`` for the constant
            limits of EN 16798-1:2019, Table B.2, the same for all the comfort standards of the plan, or
            `('en16798_seasonal', category, building_type)` for the ranges of the heating and cooling seasons of
            its Table B.5, by the running mean outdoor temperature of each timestep
            (:func:`accim.sim.ems.long_term_discomfort.long_term_limits`); a ``ValueError`` with 'apmv setpoints'
            and 'epmv setpoints', whose range is that of their setpoints.
        :param setpoints_arguments: with 'set setpoints', 'sun2026 setpoints', 'athb setpoints' and 'pmv hook
            setpoints' (since accim 1.2.0), a dictionary with the arguments of
            ``accim.sim.comfort_hooks.apply_set_setpoints``, ``apply_sun2026_setpoints``, ``apply_athb_setpoints`` or
            ``apply_pmv_hook_setpoints`` (but
            for the model and ``output_frequencies``), the values of the models that the parameters of the study do
            not change, such as ``{'set_cooling_setpoint': 27, 'set_heating_setpoint': 21, 'met': 1.1, 'clo': 0.5,
            'air_speed': 0.1}`` or ``{'ems_fallback': True}``; None for the defaults of the function (see
            ``SimulationBase``).
        :param idf_writer: how eppy writes the models of the simulations (since accim 1.2.0): 'eppy_units_table'
            (the default), with the units of the fields read from a table, which with eppy 0.6 writes the same files
            in a fraction of the time (:func:`accim.sim.accis.units_from_table`), or 'eppy', eppy as it is (see
            ``SimulationBase``).

        Usage
        -----
        Use `OptimisationSimulation.__init__` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        obj = OptimisationSimulation(buildings=..., epws=..., parameters_type=..., ...)
        """
        super().__init__(
            buildings=buildings,
            epws=epws,
            parameters_type=parameters_type,
            output_type=output_type,
            keep_existing_outputs=keep_existing_outputs,
            output_frequencies=output_frequencies,
            script_type=script_type,
            supply_air_temp_input_method=supply_air_temp_input_method,
            add_building_averages=add_building_averages,
            debug_ems=debug_ems,
            verbose=verbose,
            outputs_dataframe=outputs_dataframe,
            energyplus_version=energyplus_version,
            vrf_availability_schedule=vrf_availability_schedule,
            vrf_eer=vrf_eer,
            vrf_cop=vrf_cop,
            hvac_zone_map=hvac_zone_map,
            bypass_add_accis=bypass_add_accis,
            building=building,
            accim_results_root=accim_results_root,
            remove_output_tables=remove_output_tables,
            existing_hvac_operative_temperature_control=existing_hvac_operative_temperature_control,
            existing_hvac_availability_schedule=existing_hvac_availability_schedule,
            existing_hvac_widen_outdoor_temperature_limits=existing_hvac_widen_outdoor_temperature_limits,
            existing_hvac_ideal_loads_backup=existing_hvac_ideal_loads_backup,
            existing_hvac_radiant_setpoints=existing_hvac_radiant_setpoints,
            report_long_term_discomfort=report_long_term_discomfort,
            long_term_range=long_term_range,
            setpoints_arguments=setpoints_arguments,
            idf_writer=idf_writer,
        )
        # Optimization-specific attributes
        self.outputs_optimisation = None
        self.outputs_optimisation_filepath = None
        self.outputs_optimisation_hourly = None
        self.outputs_optimisation_hourly_by_category = None
        self.outputs_optimisation_monthly = None
        self.outputs_optimisation_daily = None
        self.outputs_optimisation_runperiod = None
        self.outputs_optimisation_aggregated_by_category = {}
        self.optimisation_csv_paths_non_dominated = []
        self.optimisation_csv_paths_dominated = []
        self.optimisation_csv_paths_non_dominated_by_epw = {}
        self.optimisation_csv_paths_dominated_by_epw = {}
        self.evaluators = {}

    def get_hourly_df(
            self,
            only_pareto_optimal: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Unified alias for optimisation hourly expansion.

        Keeps API naming consistent with `ParametricSimulation.get_hourly_df`.
        """
        return self.get_hourly_df_optimisation(
            only_pareto_optimal=only_pareto_optimal,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            start_date=start_date,
            skip_confirmation=skip_confirmation,
            normalize_per_m2=normalize_per_m2,
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
        )

    def get_output_df(
            self,
            agg_funcs: dict = None,
            only_pareto_optimal: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            frequency: Literal['daily', 'monthly', 'runperiod'] = 'monthly',
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Unified alias for optimisation aggregation.

        Keeps API naming consistent with `ParametricSimulation.get_output_df`.
        """
        return self.get_output_df_optimisation(
            agg_funcs=agg_funcs,
            only_pareto_optimal=only_pareto_optimal,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            start_date=start_date,
            skip_confirmation=skip_confirmation,
            normalize_per_m2=normalize_per_m2,
            frequency=frequency,
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
        )

    def get_monthly_df(
            self,
            agg_funcs: dict = None,
            only_pareto_optimal: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Unified monthly alias for optimisation aggregation."""
        return self.get_monthly_df_optimisation(
            agg_funcs=agg_funcs,
            only_pareto_optimal=only_pareto_optimal,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            start_date=start_date,
            skip_confirmation=skip_confirmation,
            normalize_per_m2=normalize_per_m2,
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
        )

    def get_daily_df(
            self,
            agg_funcs: dict = None,
            only_pareto_optimal: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Unified daily alias for optimisation aggregation."""
        return self.get_daily_df_optimisation(
            agg_funcs=agg_funcs,
            only_pareto_optimal=only_pareto_optimal,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            start_date=start_date,
            skip_confirmation=skip_confirmation,
            normalize_per_m2=normalize_per_m2,
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
        )

    def get_runperiod_df(
            self,
            agg_funcs: dict = None,
            only_pareto_optimal: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Unified runperiod alias for optimisation aggregation."""
        return self.get_runperiod_df_optimisation(
            agg_funcs=agg_funcs,
            only_pareto_optimal=only_pareto_optimal,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            start_date=start_date,
            skip_confirmation=skip_confirmation,
            normalize_per_m2=normalize_per_m2,
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
        )


class AccimPredefModelsParamSim(ParametricSimulation):
    """Compatibility wrapper for predefined-model parametric simulations.

    This class keeps the historical constructor style while delegating to
    `ParametricSimulation` with `parameters_type='accim predefined model'`.
    The baseline of each IDF is the custom comfort model (comfort_standard 99, category 80,
    comfort_mode 3) with the default coefficients of 'accim custom model' (those of
    ASHRAE 55 with 80 % acceptability), which the parameters of the plan change, in mixed mode
    with the automatic opening of the windows (ventilation_control 4, since 2026-12-31; 0
    before) with script_type 'vrf_mm'. An IDF that already has the ACCIS keeps its arguments
    (since 2026-12-29).

    Usage
    -----
    Instantiate this wrapper when maintaining legacy scripts that still
    reference the predefined-model class name.

    Examples
    --------
    sim = AccimPredefModelsParamSim(buildings=[idf], epws=['Seville.epw'])
    """

    @accepts_legacy_kwargs(_LEGACY_ARGUMENTS)
    def __init__(
            self,
            buildings: Union[Any, List] = None,
            epws: list = None,
            output_type: Literal['standard', 'custom', 'detailed', 'simplified'] = 'standard',
            keep_existing_outputs: bool = True,
            output_frequencies: List[allowed_output_freqs] = ['hourly'],
            script_type: Literal['vrf_mm', 'vrf_ac', 'ex_ac'] = 'vrf_mm',
            supply_air_temp_input_method: Literal['temperature difference', 'supply air temperature'] = 'temperature difference',
            debug_ems: bool = False,
            outputs_dataframe: pd.DataFrame = None,
            energyplus_version: str = None,
            vrf_availability_schedule: str = 'On 24/7',
            vrf_eer: float = 2,
            vrf_cop: float = 2.1,
            hvac_zone_map: dict = None,
            building: Any = None,
            accim_results_root: Optional[str] = None,
            remove_output_tables: bool = True,
            existing_hvac_operative_temperature_control: bool = True,
            existing_hvac_availability_schedule: Optional[str] = None,
            existing_hvac_widen_outdoor_temperature_limits: bool = False,
            existing_hvac_ideal_loads_backup: bool = False,
            existing_hvac_radiant_setpoints: bool = True,
            report_long_term_discomfort: bool = False,
            long_term_range: Optional[Sequence[Any]] = None,
    ):
        """Initialize the predefined-model parametric wrapper.
        
        :param buildings: one BESOS/eppy IDF object or a list of IDF objects.
        :param epws: one EPW filename or a list of EPW filenames.
        :param output_type: output selection preset used by addAccis.
        :param keep_existing_outputs: keep existing IDF output objects when addAccis runs.
        :param output_frequencies: output frequencies requested from EnergyPlus.
        :param script_type: ACCIM script type: vrf_mm, vrf_ac, or ex_ac.
        :param supply_air_temp_input_method: ACCIM supply-air-temperature input mode.
        :param debug_ems: True to make EnergyPlus write the EDD file of the EMS (for debugging).
        :param outputs_dataframe: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param energyplus_version: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_availability_schedule: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_eer: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param vrf_cop: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param hvac_zone_map: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param building: legacy alias for buildings, accepted for backward compatibility.
        :param accim_results_root: optional base directory used to resolve
            relative output directories.
        :param remove_output_tables: when True, removes Output:Table:Monthly and
            Output:Table:Annual objects from each IDF during initialization.
        :param existing_hvac_operative_temperature_control: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_availability_schedule: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_widen_outdoor_temperature_limits: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_ideal_loads_backup: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param existing_hvac_radiant_setpoints: forwarded to ``accim.sim.accis.add_accis_to_idf``.
        :param report_long_term_discomfort: forwarded to ``accim.sim.accis.add_accis_to_idf``: True to add the outputs
            of the long-term discomfort of each zone and of the building (``Hours Above Upper Limit_<zone>``,
            ``Degree Hours Above Upper Limit_<zone>``..., :mod:`accim.sim.ems.long_term_discomfort`), which the
            reducers ``hours_outside_range`` and ``degree_hours`` of
            :mod:`accim.parametric_and_optimisation.objectives` read (accim predefined and custom models). With
            'apmv setpoints' and 'epmv setpoints', True adds the PPD-weighted hours of each zone instead, Method C of
            CEN/TR 16798-2 (``PPD Weighted Hours_<zone>``, ``report_ppd_weighted_hours`` of the functions of
            :mod:`accim.sim.apmv`), which the reducer ``ppd_weighted_hours`` reads.
        :param long_term_range: forwarded to ``accim.sim.accis.add_accis_to_idf``, with
            ``report_long_term_discomfort``: None (the default) for the range of the setpoints without the
            tolerance, or ``('en16798', category)`` or ``('en16798', category, building_type)`` for the constant
            limits of EN 16798-1:2019, Table B.2, the same for all the comfort standards of the plan, or
            `('en16798_seasonal', category, building_type)` for the ranges of the heating and cooling seasons of
            its Table B.5, by the running mean outdoor temperature of each timestep
            (:func:`accim.sim.ems.long_term_discomfort.long_term_limits`); a ``ValueError`` with 'apmv setpoints'
            and 'epmv setpoints', whose range is that of their setpoints.
        
        Usage
        -----
        Use `AccimPredefModelsParamSim.__init__` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        obj = AccimPredefModelsParamSim(buildings=..., epws=..., output_type=..., ...)
        """
        if buildings is None and building is not None:
            buildings = building
        with_accis = [b for b in (buildings if isinstance(buildings, list) else [buildings])
                      if hasattr(b, 'idfobjects') and bf_accim.has_accis(b)]
        super().__init__(
            buildings=buildings,
            epws=epws,
            parameters_type='accim predefined model',
            output_type=output_type,
            keep_existing_outputs=keep_existing_outputs,
            output_frequencies=output_frequencies,
            script_type=script_type,
            supply_air_temp_input_method=supply_air_temp_input_method,
            debug_ems=debug_ems,
            outputs_dataframe=outputs_dataframe,
            energyplus_version=energyplus_version,
            vrf_availability_schedule=vrf_availability_schedule,
            vrf_eer=vrf_eer,
            vrf_cop=vrf_cop,
            hvac_zone_map=hvac_zone_map,
            accim_results_root=accim_results_root,
            remove_output_tables=remove_output_tables,
            existing_hvac_operative_temperature_control=existing_hvac_operative_temperature_control,
            existing_hvac_availability_schedule=existing_hvac_availability_schedule,
            existing_hvac_widen_outdoor_temperature_limits=existing_hvac_widen_outdoor_temperature_limits,
            existing_hvac_ideal_loads_backup=existing_hvac_ideal_loads_backup,
            existing_hvac_radiant_setpoints=existing_hvac_radiant_setpoints,
            report_long_term_discomfort=report_long_term_discomfort,
            long_term_range=long_term_range,
        )
        # The baseline is the custom model with the default coefficients of 'accim custom model'. Without them, its
        # heating setpoint was above the cooling one, so EnergyPlus stopped in the test simulations of the outputs
        # and in the plans that do not set comfort_standard. The models that had the ACCIS keep what their user chose
        for b in self.buildings:
            if any(b is own for own in with_accis):
                continue
            accis.modify_accis(b, comfort_standard=99, comfort_mode=3, category=80, hvac_mode=2,
                               **_CUSTOM_MODEL_DEFAULTS)

