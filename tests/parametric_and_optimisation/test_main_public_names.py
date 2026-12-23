"""Tests of the names of ``accim.parametric_and_optimisation.main``.

The module was split into smaller ones (``comparison``, ``hourly``, ``checkpoints``...), and the notebooks, the GUI,
the tests and the code of the users import its names from ``main``. So each of them must still be there, and those that
moved must be the same objects as in their new modules. The methods of ``SimulationBase`` went to its bases, and no two
of them may define the same method, since the order of the bases would then say which one works.
"""
import importlib
import inspect
import pickle

import pytest

import accim.parametric_and_optimisation.main as main_module

PACKAGE = 'accim.parametric_and_optimisation'

#: The names of main.py before it was split (2026-12-22), without the modules and the names of other libraries
NAMES = [
    'AccimPredefModelsParamSim', 'AnalysisMixin', 'GlobalAllCapsDict', 'MNFilter', 'MNFilterMapping',
    'OptimisationSimulation', 'ParametricSimulation', 'PlottingMixin', 'SimulationBase',
    'SimulationComparisonSession', '_CUSTOM_MODEL_COMBINED_PARAMETERS', '_CUSTOM_MODEL_DEFAULTS',
    '_DEFAULT_HOURLY_START_DATE', '_GENERATION_SIZE_OPTIONS', '_LEGACY_ARGUMENTS', '_LEGACY_ATTRIBUTES',
    '_MUTATION_ALGORITHMS', '_NUMERIC_ONLY_ALGORITHMS', '_OPTIMISATION_ALGORITHMS', '_READER_SIGNATURE_FIELDS',
    '_REQUIRED_ALGORITHM_OPTIONS', '_auto_year_start_date', '_backup_of_idf', '_check_optimisation_algorithm',
    '_collect_pickle_files', '_ensure_run_building_writes_all_digits', '_ensure_run_energyplus_copies_in_idf',
    '_ensure_run_energyplus_runs_setpoint_hooks', '_error_text', '_full_factorial_plan', '_legacy_attribute',
    '_order_pickle_files', '_outputs_without_schedule', '_patched_eval_func', '_patched_to_platypus',
    '_problem_for_evaluator', '_problem_signature', '_reader_signature', '_readers_with_model_state',
    '_register_comfort_standards', '_resolve_output_func', '_resolve_reference_pickle',
    '_restores_warning_filters', '_run_single_evaluation_worker', '_serialize_output_func',
    '_strip_idf_extension', '_without_setpoint_hooks', 'accepts_legacy_kwargs', 'accis', 'allowed_output_freqs',
    'apmv', 'bf_accim', 'bf_apmv', 'compare_latest_pickles_in_folders',
    'compare_multiple_pickles_with_reference', 'compare_simulation_instances', 'created_since',
    'expand_to_hourly_dataframe', 'get_mdd_file_as_df', 'get_rdd_file_as_df', 'identify_hourly_columns',
    'modify_timesteps', 'non_dominated_mask', 'normalize_sim_file_cleanup_options', 'params', 'params_dicts',
    'parse_mtd_file', 'paths_in', 'preflight_report', 'print_available_outputs_mod',
    'prune_simulation_output_files', 'read_eso_using_readvarseso', 'reduce_runtime',
    'registered_comfort_standards', 'remove_accents_in_idf', 'remove_paths', 'sampling_plans',
    'set_occupancy_to_always', 'set_setpoints', 'sim_file_policy_will_remove_extension', 'warn_deprecated',
    'without_failed_solutions',
]

#: The names that went from main.py to another module of the package, which main imports
MOVED = {
    'checkpoints': ['_READER_SIGNATURE_FIELDS', '_reader_signature', '_problem_signature'],
    'comparison': ['compare_simulation_instances', '_collect_pickle_files', '_order_pickle_files',
                   '_resolve_reference_pickle', 'compare_latest_pickles_in_folders',
                   'compare_multiple_pickles_with_reference'],
    'idf_outputs': ['get_rdd_file_as_df', 'parse_mtd_file', 'get_mdd_file_as_df'],
    'optimisation': ['_OPTIMISATION_ALGORITHMS', '_REQUIRED_ALGORITHM_OPTIONS', '_GENERATION_SIZE_OPTIONS',
                     '_NUMERIC_ONLY_ALGORITHMS', '_MUTATION_ALGORITHMS', '_check_optimisation_algorithm'],
    'preflight': ['preflight_report'],
    'sampling': ['_full_factorial_plan'],
    'worker': ['_serialize_output_func', '_resolve_output_func', '_readers_with_model_state',
               '_problem_for_evaluator', '_restores_warning_filters', '_run_single_evaluation_worker'],
}

#: The bases with the methods that were in the body of a class of main.py, and the module of each one
BASES = {
    'SimulationBase': {
        'CategoriesMixin': 'categories',
        'CheckpointsMixin': 'checkpoints',
        'ComparisonMixin': 'comparison',
        'CsvFilterMixin': 'csv_filter',
        'HourlyTablesMixin': 'hourly',
        'IdfOutputsMixin': 'idf_outputs',
        'OptimisationMixin': 'optimisation',
        'PreflightMixin': 'preflight',
        'SamplingMixin': 'sampling',
        'SummaryMixin': 'summary',
    },
    'SimulationComparisonSession': {
        'ComparisonSessionMixin': 'comparison',
    },
}


@pytest.mark.parametrize('name', NAMES)
def test_the_names_of_main_are_still_in_main(name):
    assert hasattr(main_module, name)


@pytest.mark.parametrize('module_name', list(MOVED))
def test_the_names_that_moved_are_the_same_objects_in_main(module_name):
    module = importlib.import_module(f'{PACKAGE}.{module_name}')
    for name in MOVED[module_name]:
        assert name in NAMES
        assert getattr(main_module, name) is getattr(module, name), name


@pytest.mark.parametrize('class_name', list(BASES))
def test_no_two_bases_define_the_same_method(class_name):
    cls = getattr(main_module, class_name)
    defined = {}
    for base in cls.__mro__[:-1]:
        for name in vars(base):
            if not name.startswith('__'):
                defined.setdefault(name, []).append(base.__name__)
    assert {name: bases for name, bases in defined.items() if len(bases) > 1} == {}
    names = [base.__name__ for base in cls.__mro__]
    for base_name, module_name in BASES[class_name].items():
        base = getattr(importlib.import_module(f'{PACKAGE}.{module_name}'), base_name)
        assert base.__module__ == f'{PACKAGE}.{module_name}' and base in cls.__mro__
        if class_name == 'SimulationBase':
            # Before the mixins that were already its bases, as the methods of the body of the class were
            assert names.index(base_name) < names.index('AnalysisMixin')


@pytest.mark.parametrize('name', ['SimulationBase', 'ParametricSimulation', 'OptimisationSimulation',
                                  'AccimPredefModelsParamSim', 'SimulationComparisonSession'])
def test_the_classes_of_the_pickles_are_still_those_of_main(name):
    # A pickle names the class of each object by its module: the files written before the split must open
    cls = getattr(main_module, name)
    assert inspect.isclass(cls) and cls.__module__ == f'{PACKAGE}.main'
    assert pickle.loads(f'c{PACKAGE}.main\n{name}\n.'.encode()) is cls
