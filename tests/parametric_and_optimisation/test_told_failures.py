"""Tests of the errors that the parametric module used to hide, and of its check of the version of besos.

Several steps ended with ``except Exception: pass``. Those whose error leaves the user without something (the date of
the hourly tables, an output, a file) now say it with a warning, and the others only catch the errors that they expect.
"""
import importlib.metadata
import os
import subprocess
import sys
import warnings
from types import SimpleNamespace

import pandas as pd
import pytest

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation import patches
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation

# After accim, which makes besos importable in the recent versions of Python
import besos.eplus_funcs as eplus_funcs
from besos.evaluator import AbstractEvaluator

from .test_normalisation_multi_idf import _DummyProblem, _fake_building, _new_parametric
from .test_optimisation_checkpoint_resume import _make_lightweight_optimisation

ENERGY = 'Heating:Electricity [J](Hourly)'


# --------------------------------------------------------------------------------- the date of the hourly tables

def _session_with_files(kind, tmp_path, dates):
    """A session with one simulation for each date: that of the first hour of its CSV file, or None without the file."""
    rows = []
    for number, date in enumerate(dates):
        folder = tmp_path / f'sim_{number}'
        folder.mkdir()
        if date is not None:
            pd.DataFrame({'Date/Time': [date] * 2, ENERGY: [1.0, 2.0]}).to_csv(folder / 'eplusout.csv', index=False)
        rows.append({'epw': 'Seville', 'output_dir': str(folder), 'pareto-optimal': True})
    results = pd.DataFrame(rows)
    if kind == 'parametric':
        sim = ParametricSimulation(parameters_type=None)
        sim.outputs_param_simulation = results
    else:
        sim = OptimisationSimulation(parameters_type=None)
        sim.outputs_optimisation = results
    sim.last_run_type = kind
    return sim


def _first_date(sim):
    table = sim.get_hourly_df(start_date=None, skip_confirmation=True)
    return pd.to_datetime(table['datetime']).min()


@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
def test_a_date_that_cannot_be_read_is_told(tmp_path, kind):
    sim = _session_with_files(kind, tmp_path, ['summer'])
    with pytest.warns(UserWarning, match=r'date of the first hour could not be read from .*sim_0.*start_date'):
        first = _first_date(sim)
    assert (first.month, first.day) == (1, 1)


@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
def test_the_date_is_that_of_the_first_simulation_with_its_file(tmp_path, kind):
    # The first simulation has no file: the table of the others used to start on 1 January in the parametric runs
    sim = _session_with_files(kind, tmp_path, [None, '07/21  01:00:00'])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        first = _first_date(sim)
    assert (first.month, first.day) == (7, 21)
    assert not [w for w in caught if 'date of the first hour' in str(w.message)]


def test_the_aggregation_does_not_hide_that_the_inputs_are_unknown(tmp_path):
    # Without the inputs, the rows of different simulations would be added up
    sim = _session_with_files('parametric', tmp_path, ['01/01  01:00:00'])
    hourly = sim.get_hourly_df(skip_confirmation=True)

    def names(kind):
        raise ValueError(f'{kind} names not available')
    sim.problem = SimpleNamespace(names=names)
    with pytest.raises(ValueError, match='inputs names not available'):
        sim._get_identifier_columns_for_aggregation(hourly)


# ------------------------------------------------------------------------------------------ the outputs of the IDFs

def test_the_outputs_of_people_objects_without_their_space_are_told(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main_module, 'print_available_outputs_mod', lambda *args, **kwargs: SimpleNamespace(
        meterreaderlist=[], variablereaderlist=[['OFFICE PEOPLE', 'People Occupant Count', 'hourly']]))
    monkeypatch.setattr('accim.utils.get_people_hierarchy', lambda building: {'Office People': {}})
    monkeypatch.setattr('accim.utils.get_people_instances', lambda building: [])
    sim = _new_parametric()
    sim.buildings = [_fake_building('office_a.idf')]
    monkeypatch.setattr(sim, '_prepare_reduced_testsim_building',
                        lambda **kwargs: (sim.buildings[0], None), raising=False)

    with pytest.warns(UserWarning, match=r"names of People objects \(\['OFFICE PEOPLE'\]\)"):
        outputs = sim.discover_available_outputs(refresh=True)
    assert len(outputs['variables']) == 1


def test_the_outputs_that_cannot_be_removed_are_told_and_not_counted():
    kept, removed = SimpleNamespace(name='kept'), SimpleNamespace(name='removed')

    def remove(obj):
        if obj is kept:
            raise ValueError('list.remove(x): x not in list')
        building.idfobjects['OUTPUT:TABLE:MONTHLY'].remove(obj)
    building = SimpleNamespace(idfobjects={'OUTPUT:TABLE:MONTHLY': [kept, removed]}, idfname='office_a.idf',
                               removeidfobject=remove)
    sim = _new_parametric()
    sim.buildings = [building]

    with pytest.warns(UserWarning, match='1 of the 2 objects OUTPUT:TABLE:MONTHLY of the IDF .*office_a'):
        report = sim.clear_outputs(mode='all')
    (building_report,) = report['buildings'].values()
    assert building_report['removed'] == {'OUTPUT:TABLE:MONTHLY': 1}
    assert building.idfobjects['OUTPUT:TABLE:MONTHLY'] == [kept]


def test_the_additional_outputs_that_cannot_be_added_are_told():
    problem = _DummyProblem(inputs=['x'], outputs=['energy'])
    problem.add_outputs = [SimpleNamespace(name='hours')]
    problem.add_outputs_list = [[1.0]]

    def overwrite_df(df):
        raise ValueError('Length of values (1) does not match length of index (0)')
    problem.overwrite_df = overwrite_df
    evaluator = SimpleNamespace(problem=problem, _optimisation_eval_records=[])

    with pytest.warns(UserWarning, match=r"additional outputs \['hours'\].*EPW 'Seville'.*Length of values"):
        table = _make_lightweight_optimisation(['Seville.epw'])._build_full_optimisation_outputs_df(evaluator, epwname='Seville')
    assert 'hours' not in table.columns


# --------------------------------------------------------------------------------------------- the patches of besos

@pytest.fixture
def unpatched(monkeypatch):
    """besos.eplus_funcs with a run_energyplus and a run_building that simulate nothing, and without the patches."""
    for name in ('_accim_setpoint_hooks_patched', '_accim_copy_in_idf_patched', '_accim_all_digits_patched'):
        monkeypatch.setattr(eplus_funcs, name, False, raising=False)
    monkeypatch.setattr(eplus_funcs, 'run_energyplus', lambda building_path, *args, **kwargs: 'simulated')
    monkeypatch.setattr(eplus_funcs, 'run_building', lambda *args, **kwargs: 'simulated')
    monkeypatch.setattr(patches, '_SETPOINT_HOOKS_BYPASSED', True)
    return eplus_funcs


def test_the_model_that_cannot_be_copied_is_told_and_simulated(tmp_path, unpatched):
    patches._ensure_run_energyplus_copies_in_idf()
    with pytest.warns(UserWarning, match=r"missing\.idf' could not be copied to .*in\.idf"):
        assert unpatched.run_energyplus(str(tmp_path / 'missing.idf'), out_dir=str(tmp_path / 'out')) == 'simulated'

    # The model that is already the in.idf of the folder is not an error
    model = tmp_path / 'in.idf'
    model.write_text('Version,25.1;', encoding='utf-8')
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        assert unpatched.run_energyplus(str(model), out_dir=str(tmp_path)) == 'simulated'


@pytest.mark.parametrize('version', ['3.0.0', None])
def test_another_version_of_besos_is_told_once(monkeypatch, version):
    def fake_version(name):
        assert name == 'besos'
        if version is None:
            raise importlib.metadata.PackageNotFoundError(name)
        return version
    monkeypatch.setattr(importlib.metadata, 'version', fake_version)
    monkeypatch.setattr(patches, '_BESOS_VERSION_CHECKED', False)

    with pytest.warns(UserWarning, match=rf"besos is {version or 'unknown'}, .*only tested with 2\.2\.3"):
        patches.check_besos_version()
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        patches.check_besos_version()


@pytest.mark.parametrize('version', patches.TESTED_BESOS_VERSIONS)
def test_the_tested_versions_of_besos_have_no_warning(monkeypatch, version):
    monkeypatch.setattr(importlib.metadata, 'version', lambda name: version)
    monkeypatch.setattr(patches, '_BESOS_VERSION_CHECKED', False)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        patches.check_besos_version()


@pytest.mark.parametrize('name, patch', [
    ('run_energyplus', patches._ensure_run_energyplus_runs_setpoint_hooks),
    ('run_energyplus', patches._ensure_run_energyplus_copies_in_idf),
    ('run_building', patches._ensure_run_building_writes_all_digits),
])
def test_a_function_that_besos_does_not_have_names_besos_and_its_version(monkeypatch, unpatched, name, patch):
    monkeypatch.setattr(importlib.metadata, 'version', lambda package: '3.0.0')
    monkeypatch.delattr(eplus_funcs, name)
    with pytest.raises(RuntimeError, match=rf"besos 3\.0\.0: 'besos\.eplus_funcs' has no '{name}'.*2\.2\.3"):
        patch()


def test_the_configuration_of_besos_is_checked_before_the_run(monkeypatch, unpatched):
    from besos import config
    monkeypatch.delattr(config, 'err_dir')
    with pytest.raises(RuntimeError, match="'besos.config' has no 'err_dir'"):
        patches._ensure_run_energyplus_runs_setpoint_hooks()


@pytest.mark.parametrize('name', ['to_platypus', 'package_for_platypus'])
def test_an_optimisation_with_a_besos_without_its_methods_names_besos(tmp_path, monkeypatch, name):
    monkeypatch.delattr(AbstractEvaluator, name)
    monkeypatch.setattr(AbstractEvaluator, '_original_to_platypus', None, raising=False)
    monkeypatch.delattr(AbstractEvaluator, '_original_to_platypus')
    with pytest.raises(RuntimeError, match=f"accim cannot patch besos .*'AbstractEvaluator' has no '{name}'"):
        _make_lightweight_optimisation(['Seville.epw']).run_optimisation(out_dir=str(tmp_path), evaluations=2, population_size=2)


def test_the_import_with_a_besos_that_lacks_a_name_of_the_other_patches(tmp_path):
    # Those of accim/_besos_compat.py are applied by the import of the package, so this needs another process
    code = ('import sys, types\n'
            "sys.modules.setdefault('imp', types.ModuleType('imp'))\n"
            'import besos.evaluator\n'
            'del besos.evaluator._freeze\n'
            'import accim.parametric_and_optimisation\n')
    done = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                          cwd=tmp_path, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    assert done.returncode != 0
    assert 'RuntimeError: accim cannot patch besos' in done.stderr and '_freeze' in done.stderr


# ------------------------------------------------------------------------- the default date of the parametric tables

@pytest.mark.parametrize('method', ['get_hourly_df', 'get_daily_df', 'get_monthly_df', 'get_runperiod_df',
                                    'get_output_df'])
def test_the_tables_of_a_run_of_july_are_dated_in_july_by_default(tmp_path, method):
    sim = _session_with_files('parametric', tmp_path, [' 07/01  01:00:00'])
    getattr(sim, method)()
    first = pd.to_datetime(sim.outputs_param_simulation_hourly['datetime']).min()
    assert (first.month, first.day, first.hour) == (7, 1, 1)
    if method in ('get_monthly_df', 'get_output_df'):
        assert '-07' in str(sim.outputs_param_simulation_monthly.to_string())


def test_the_plots_find_a_date_of_the_run_period(tmp_path):
    import matplotlib
    matplotlib.use('Agg')
    sim = _session_with_files('parametric', tmp_path, [' 07/01  01:00:00'])
    dates = pd.date_range('2023-07-01 01:00', periods=72, freq='h')
    pd.DataFrame({'Date/Time': dates.strftime(' %m/%d  %H:%M:%S'), ENERGY: range(72)}).to_csv(
        tmp_path / 'sim_0' / 'eplusout.csv', index=False)
    sim.get_hourly_df()
    sim.plot_hourly_period([ENERGY], start='07-02', days=1, out_dir=str(tmp_path))


def test_a_run_period_of_a_leap_year_keeps_its_29_february(tmp_path):
    sim = _session_with_files('parametric', tmp_path, ['02/27  01:00:00'])
    dates = pd.date_range('2024-02-27 01:00', periods=95, freq='h')
    pd.DataFrame({'Date/Time': dates.strftime(' %m/%d  %H:%M:%S'), ENERGY: range(95)}).to_csv(
        tmp_path / 'sim_0' / 'eplusout.csv', index=False)
    table = sim.get_hourly_df()
    assert pd.to_datetime(table['datetime']).tolist() == dates.tolist()


def test_the_tables_without_files_start_on_1_january():
    sim = ParametricSimulation(parameters_type=None)
    sim.outputs_param_simulation = pd.DataFrame({'epw': ['Seville'], ENERGY: [[1.0, 2.0]]})
    sim.last_run_type = 'parametric'
    first = pd.to_datetime(sim.get_hourly_df()['datetime']).min()
    assert (first.month, first.day, first.hour) == (1, 1, 1)
