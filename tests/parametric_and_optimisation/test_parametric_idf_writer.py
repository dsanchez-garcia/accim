"""How the parametric module writes its models with eppy (the argument ``idf_writer`` of ``ParametricSimulation`` and
``OptimisationSimulation``, since accim 1.2.0): BESOS writes the model of each simulation with eppy, and eppy 0.6 takes
half a minute to write the sample model with the ACCIS, so each of them is written in the context
:func:`accim.sim.accis.units_from_table` (the same file in a fraction of the time, ``tests/core/test_idf_writer.py``):
the backups, the copies of the test simulations and those that BESOS simulates, in this process, in those of the
parallel simulations and of platypus, and in the process of a simulation with the hook that a model keeps.
"""
import inspect
import os
import pickle
import shutil
import warnings
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

pytest.importorskip('besos')

import accim.parametric_and_optimisation.main as main_module  # noqa: E402
from accim.energyplus import default_energyplus_folder  # noqa: E402
from accim.parametric_and_optimisation import patches  # noqa: E402
from accim.parametric_and_optimisation.main import (  # noqa: E402
    OptimisationSimulation,
    ParametricSimulation,
    SimulationBase,
)
from accim.sim import accis  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
needs_idd = pytest.mark.skipif(
    not ((default_energyplus_folder('25.1') / 'Energy+.idd').exists() and SAMPLE_IDF.exists()),
    reason='needs EnergyPlus 25.1 and the sample IDF of the repository')


def _empty_simulation(cls=ParametricSimulation, **arguments):
    return cls(buildings=None, epws=['Test.epw'], parameters_type='accim predefined model', bypass_add_accis=True,
               **arguments)


def test_the_idf_writer_of_the_simulations():
    for cls in (SimulationBase, ParametricSimulation, OptimisationSimulation):
        assert inspect.signature(cls).parameters['idf_writer'].default == 'eppy_units_table' == cls.idf_writer
    assert inspect.signature(main_module._run_single_evaluation_worker).parameters[
               'idf_writer'].default == 'eppy_units_table'
    for cls in (ParametricSimulation, OptimisationSimulation):
        assert _empty_simulation(cls).idf_writer == 'eppy_units_table'
        assert _empty_simulation(cls, idf_writer='eppy').idf_writer == 'eppy'
        with pytest.raises(ValueError, match="'besos' is not a valid idf_writer"):
            _empty_simulation(cls, idf_writer='besos')
    # An object made without its constructor (or by an earlier version of accim) writes with the default
    assert ParametricSimulation.__new__(ParametricSimulation).idf_writer == 'eppy_units_table'


class _Building:
    """A model whose copies are not written: the ``idf_writer`` of the context in which each one is asked for."""

    def __init__(self, idfname):
        self.idfname = idfname
        self.copies = []

    def savecopy(self, path):
        self.copies.append((os.path.basename(path), accis.active_idf_writer()))


@pytest.mark.parametrize('idf_writer', accis.IDF_WRITERS)
def test_the_backups_and_the_copies_of_the_test_simulations(tmp_path, monkeypatch, idf_writer):
    monkeypatch.chdir(tmp_path)
    simulation = _empty_simulation(idf_writer=idf_writer)
    building = _Building(str(tmp_path / 'model.idf'))
    simulation.buildings = [building]
    backup = simulation._save_idf_backup(label='pre_parametric', out_dir=str(tmp_path / 'results'))
    assert os.path.basename(backup).startswith('accim_idf_backup_model_pre_parametric_')
    # The copy of the test simulations of the available outputs, which BESOS reads again
    monkeypatch.setattr('besos.eppy_funcs.get_building', lambda path: 'READ AGAIN')
    assert simulation._prepare_reduced_testsim_building(0, building, reduce_sim_time=False, force_temp_copy=True)[
               0] == 'READ AGAIN'
    assert [writer for _, writer in building.copies] == [idf_writer] * 2
    assert accis.active_idf_writer() == 'eppy_units_table'


@needs_idd
def test_the_workers_get_an_idf_writer_that_is_not_the_default(tmp_path, monkeypatch):
    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    monkeypatch.chdir(tmp_path)
    plan = pd.DataFrame({'setpoint_tolerance': [0.1, 0.2]})

    def tasks(simulation):
        return list(simulation._iter_parametric_task_blueprints(
            grouped_dfs={'model': plan}, epws=[str(EPW)], out_dir=str(tmp_path / 'out'),
            problem_names_inputs=['setpoint_tolerance'], problem_names_outputs=[], output_specs=[],
            add_output_specs=[], add_output_names=[], keep_dirs=False, keep_input=True))

    # The default of the workers is that of the simulations: they are not given it
    default = tasks(_empty_simulation())
    assert len(default) == 2 and all('idf_writer' not in task['worker_kwargs'] for task in default)
    other = tasks(_empty_simulation(idf_writer='eppy'))
    assert len(other) == 2 and all(task['worker_kwargs']['idf_writer'] == 'eppy' for task in other)
    pickle.dumps(other[0]['worker_kwargs'])
    # The same tasks, whose checkpoints do not depend on how eppy writes the models
    assert [task['signature'] for task in default] == [task['signature'] for task in other]


class _Evaluator:
    """An evaluator of BESOS that simulates nothing: the ``idf_writer`` of the context of each evaluation."""
    out_dir = None
    evaluations = []

    def __init__(self, problem=None, building=None, epw=None, out_dir=None):
        self.problem = SimpleNamespace(add_outputs_list=None) if problem is None else problem

    def __call__(self, values, keep_dirs=False):
        type(self).evaluations.append(accis.active_idf_writer())
        return (1.0,)

    def df_apply(self, df, keep_input=False, keep_dirs=False, processes=1):
        type(self).evaluations.append(accis.active_idf_writer())
        return pd.DataFrame({'setpoint_tolerance': [0.1], 'output': [1.0]})

    def package_for_platypus(self, results):
        return results


@pytest.fixture
def evaluations(monkeypatch):
    monkeypatch.setattr(_Evaluator, 'evaluations', [])
    return _Evaluator.evaluations


def test_a_worker_writes_its_model_as_the_simulation_says(tmp_path, monkeypatch, evaluations):
    monkeypatch.setattr('accim.utils.get_building', lambda path: 'BUILDING')
    monkeypatch.setattr('besos.evaluator.EvaluatorEP', _Evaluator)

    def worker(**arguments):
        # A parameter that is not one of accim: the evaluator of BESOS would apply it
        with warnings.catch_warnings():
            return main_module._run_single_evaluation_worker(
                str(tmp_path / 'model.idf'), 'Test.epw', 'Test', 'model', None, ['thickness'], ['output'],
                None, None, [], {'thickness': 0.1}, False, True, None, 'keep', **arguments)

    result = worker()
    assert (result['output'], result['thickness'], result['idf']) == (1.0, 0.1, 'model')
    worker(idf_writer='eppy')
    assert evaluations == ['eppy_units_table', 'eppy'] and accis.active_idf_writer() == 'eppy_units_table'
    with pytest.raises(ValueError, match="'besos' is not a valid idf_writer"):
        worker(idf_writer='besos')


def test_the_evaluations_of_an_optimisation_write_as_the_simulation_says(monkeypatch, evaluations):
    # set_evaluator gives the evaluator the idf_writer of the simulation, which the processes of platypus receive with
    # it (pickled), and each evaluation runs in its context
    monkeypatch.setattr(main_module, 'EvaluatorEP', _Evaluator)
    monkeypatch.setattr(main_module, '_problem_for_evaluator', lambda problem, **arguments: problem)
    for idf_writer in accis.IDF_WRITERS:
        simulation = _empty_simulation(OptimisationSimulation, idf_writer=idf_writer)
        simulation.problem = SimpleNamespace(add_outputs=None, add_outputs_list=None)
        # A model of BESOS, the only ones that set_evaluator takes (since 2026-12-26)
        building = object.__new__(main_module.IDF_class.IDF)
        evaluator = simulation.set_evaluator(epw='Test.epw', out_dir='out', building=building)
        assert evaluator._accim_idf_writer == idf_writer
        assert patches._patched_eval_func(pickle.loads(pickle.dumps(evaluator)), [0.1]) == (1.0,)
    # The evaluators that are not those of set_evaluator, with the default
    patches._patched_eval_func(_Evaluator(), [0.1])
    assert evaluations == ['eppy_units_table', 'eppy', 'eppy_units_table']
    assert accis.active_idf_writer() == 'eppy_units_table'


def test_the_robustness_analysis_writes_as_the_simulation_says(tmp_path, monkeypatch, evaluations):
    simulation = _empty_simulation(idf_writer='eppy')
    simulation.last_run_type = 'parametric'
    simulation.problem = SimpleNamespace(names=lambda kind: ['setpoint_tolerance'])
    monkeypatch.setattr(simulation, 'set_evaluator', lambda epw, out_dir, building: _Evaluator())
    results = simulation.run_robustness_analysis(pd.DataFrame({'setpoint_tolerance': [0.1]}), ['Other.epw'],
                                                 out_dir=str(tmp_path))
    assert results['Robustness_EPW'].tolist() == ['Other'] and evaluations == ['eppy']


@pytest.fixture
def eppy_getunits(monkeypatch):
    """A ``getunits`` in ``eppy.bunch_subclass``, whatever the version of eppy is (eppy 0.5.69 has none)."""
    import eppy.bunch_subclass as bunch_subclass

    def getunits(bunch, fieldname):
        return 'eppy'

    monkeypatch.setattr(bunch_subclass, 'getunits', getunits, raising=False)
    return getunits


def test_besos_writes_the_copies_of_the_models_in_the_context(monkeypatch, eppy_getunits):
    import besos.eplus_funcs as eplus_funcs
    import eppy.bunch_subclass as bunch_subclass

    written = []

    def run_building(building, **arguments):
        written.append((accis.active_idf_writer(), bunch_subclass.getunits))

    monkeypatch.setattr(eplus_funcs, 'run_building', run_building)
    monkeypatch.setattr(eplus_funcs, '_accim_all_digits_patched', False, raising=False)
    patches._ensure_run_building_writes_all_digits()
    assert eplus_funcs.run_building is not run_building
    # By default, with the table of the units of the fields, also outside the contexts of accim
    eplus_funcs.run_building('BUILDING')
    assert written[0][0] == 'eppy_units_table' and isinstance(written[0][1], accis._UnitsTable)
    assert written[0][1].eppy_getunits is eppy_getunits
    # And as the context in which BESOS is called says (that of the idf_writer of the simulation)
    with accis.units_from_table('eppy'):
        eplus_funcs.run_building('BUILDING')
    with accis.units_from_table():
        eplus_funcs.run_building('BUILDING')
    assert written[1] == ('eppy', eppy_getunits)
    assert written[2][0] == 'eppy_units_table' and isinstance(written[2][1], accis._UnitsTable)
    assert bunch_subclass.getunits is eppy_getunits


HOOK_MODEL = ('EnergyManagementSystem:Program,\n    ApplyHookSetpoints_Zone1,  !- Name\n'
              '    set HookSetpoints_Zone1 = 0;  !- Program Line 1\n\n'
              'EnergyManagementSystem:Program,\n    HookArguments,  !- Name\n    set HookArg_kind = 1,\n'
              '    set HookArg_set_cooling_setpoint = 27;\n\n')


def test_the_process_of_a_simulation_with_the_kept_hook_writes_as_this_one(tmp_path, monkeypatch):
    import besos.eplus_funcs as eplus_funcs

    from accim.sim.energyplus_api import model_hooks
    from accim.sim.energyplus_api.runner import SimulationResult

    calls = []

    def run_kept_hook_simulation(idf, epw=None, **arguments):
        calls.append(arguments.get('idf_writer'))
        return SimulationResult(str(idf), epw, str(arguments.get('output_directory')), 'eplus', 0)

    monkeypatch.setattr(eplus_funcs, 'run_energyplus', lambda *args, **kwargs: pytest.fail('EnergyPlus alone'))
    monkeypatch.setattr(eplus_funcs, '_accim_setpoint_hooks_patched', False, raising=False)
    monkeypatch.setattr(model_hooks, 'run_kept_hook_simulation', run_kept_hook_simulation)
    patches._ensure_run_energyplus_runs_setpoint_hooks()
    path = tmp_path / 'in.idf'
    path.write_text(HOOK_MODEL, encoding='utf-8')
    # The new process writes its copy of the model with its default, the table, unless the context in which BESOS
    # simulates the model (that of the idf_writer of the simulation) is that of eppy as it is
    eplus_funcs.run_energyplus(path, out_dir=tmp_path / 'out', epw='site.epw')
    with accis.units_from_table('eppy'):
        eplus_funcs.run_energyplus(path, out_dir=tmp_path / 'out', epw='site.epw')
    with accis.units_from_table():
        eplus_funcs.run_energyplus(path, out_dir=tmp_path / 'out', epw='site.epw')
    assert calls == [None, 'eppy', None]


@needs_idd
def test_the_test_simulations_of_the_outputs_write_as_the_simulation_says(tmp_path, monkeypatch):
    from besos.eppy_funcs import get_building

    from accim.utils.outputs import identify_variable_key_pattern, print_available_outputs_mod

    written = []

    def run_building(building, **arguments):
        written.append(accis.active_idf_writer())
        return {}

    monkeypatch.setattr('besos.eplus_funcs.run_building', run_building)
    monkeypatch.chdir(tmp_path)
    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    building = get_building(str(tmp_path / 'model.idf'))
    # The functions of accim.utils that simulate a model with BESOS
    print_available_outputs_mod(building)
    print_available_outputs_mod(building, idf_writer='eppy')
    assert identify_variable_key_pattern(str(tmp_path / 'model.idf'), 'Zone Mean Air Temperature', str(EPW),
                                         idf_writer='eppy').startswith('Error')
    assert written == ['eppy_units_table', 'eppy', 'eppy']
    # And the test simulations of the available outputs of the parametric module
    written.clear()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        simulation = ParametricSimulation(buildings=[building], epws=[str(EPW)], script_type='vrf_ac',
                                          parameters_type='accim predefined model', output_frequencies=['hourly'],
                                          verbose=False, idf_writer='eppy')
    simulation.discover_available_outputs()
    with pytest.raises(RuntimeError, match='Failed to generate'):
        simulation.discover_available_outputs(prefer='rdd_mdd', refresh=True)
    assert written == ['eppy', 'eppy'] and accis.active_idf_writer() == 'eppy_units_table'
