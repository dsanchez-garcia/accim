"""The results of a study whose folder is not where it was: moved, or copied from another computer, perhaps with another
operating system. The results say the whole path of the folder of each simulation and of the backups of the IDFs, so the
hourly tables of the loaded ones did not find the files (and advised to simulate again), and a resumed study mixed the
folders of both places."""
import itertools
import json
import os
import pathlib
import shutil
import warnings

import pandas as pd
import pytest

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation.file_cleanup import find_moved_simulations, paths_beside
from accim.parametric_and_optimisation.hourly_plotting import _match_rows
from accim.parametric_and_optimisation.main import (
    OptimisationSimulation, ParametricSimulation, compare_simulation_instances)
from accim.utils import load_session, save_session

from .test_optimisation_checkpoint_resume import (
    _fake_build_full_outputs_df, _fake_set_evaluator, _make_fake_nsgaii, _make_lightweight_optimisation)
from .test_parametric_batch_checkpoint import _make_lightweight_parametric

CSV_FILE = 'Date/Time,Electricity:Facility [J](Hourly)\n' + ''.join(
    f' 01/01  {hour:02d}:00:00,{{value}}\n' for hour in range(1, 25))
OTHER_SYSTEM = pathlib.PosixPath if os.name == 'nt' else pathlib.WindowsPath


class _PathOfAnotherSystem:
    """In a pickle file, a path of the operating system that is not this one."""

    def __init__(self, *parts):
        self.parts = parts

    def __reduce__(self):
        return OTHER_SYSTEM, self.parts


def _simulation(folder, number):
    """The folder of a simulation, as besos makes it, with the hours of a day: all with the number of the simulation."""
    path = folder / 'BESOS_Output_12' / f'SIMULATION{number}'
    path.mkdir(parents=True)
    (path / 'eplusout.csv').write_text(CSV_FILE.format(value=number), encoding='utf-8')
    return path


def _saved_results(folder, kind, file):
    """The results of three simulations in a folder, in a file of the type that is given, which a session loads."""
    simulations = [_simulation(folder, number) for number in (1, 2, 3)]
    backups = [str(folder / f'accim_idf_backup_{name}_pre_parametric_20270101_000000.idf') for name in ('a', 'b')]
    for path in backups:
        pathlib.Path(path).write_text('Version,25.1;', encoding='utf-8')
    table = pd.DataFrame({'x': [1.0, 2.0, 3.0], 'energy': [1.0, 2.0, 3.0], 'epw': 'Seville', 'idf': 'a'})
    if kind == 'parametric':
        table['output_dir'] = simulations
    else:
        table['simulation_directory'] = [str(path) for path in simulations]
        table['simulation_output_csv_path'] = [str(path / 'eplusout.csv') for path in simulations]
        table['pareto-optimal'] = [True, False, True]
    table.attrs.update(parameters_names=['x'], outputs_names=['energy'], idf_backup_path=backups)
    path = folder / f'results.{file}'
    if file == 'pkl':
        table.to_pickle(path)
    elif file == 'csv':
        table.to_csv(path, index=False)
    else:
        path.write_text(json.dumps({'attrs': table.attrs, 'data': table.to_dict(orient='list'),
                                    'idf_backup_path': backups}, default=str), encoding='utf-8')
    return path


@pytest.mark.parametrize('file', ['pkl', 'json', 'csv'])
@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
def test_the_simulations_of_the_loaded_results_are_beside_them(tmp_path, capsys, kind, file):
    (tmp_path / 'home').mkdir()
    name = _saved_results(tmp_path / 'home', kind, file).name
    shutil.move(tmp_path / 'home', tmp_path / 'other')
    session = {'parametric': ParametricSimulation, 'optimisation': OptimisationSimulation}[kind](
        buildings=None, epws=None, parameters_type=None, bypass_add_accis=True)
    load = session.load_outputs_parametric if kind == 'parametric' else session.load_outputs_optimisation
    results = load(**{f"{'pickle' if file == 'pkl' else file}_path": str(tmp_path / 'other' / name),
                      'parameters_names': ['x'], 'outputs_names': ['energy']})
    folders = [str(tmp_path / 'other' / 'BESOS_Output_12' / f'SIMULATION{number}') for number in (1, 2, 3)]
    assert 'The folders of 3 simulations are not where the results say, but in ' in capsys.readouterr().out
    assert [str(path) for path in results['output_dir' if kind == 'parametric' else 'simulation_directory']] == folders
    if file == 'csv':
        assert session.idf_backup_path is None
    else:
        assert all(os.path.isfile(path) for path in session.idf_backup_path) and len(session.idf_backup_path) == 2
        assert results.attrs['idf_backup_path'] == session.idf_backup_path
    if kind == 'optimisation':
        assert session.optimisation_csv_paths_dominated == [os.path.join(folders[1], 'eplusout.csv')]
        hours = session.get_hourly_df_optimisation(only_pareto_optimal=False, skip_confirmation=True)
    else:
        hours = session.get_hourly_df_parametric(skip_confirmation=True)
    assert hours.groupby('x')['Electricity:Facility [J](Hourly)'].agg(['min', 'max', 'size']).to_numpy().tolist() \
        == [[number, number, 24] for number in (1, 2, 3)]


def test_the_paths_that_are_right_stay(tmp_path):
    (home, other) = (tmp_path / 'home', tmp_path / 'other')
    kept = _simulation(home, 1)
    shutil.copytree(home, other)
    moved = _simulation(other, 2)
    (moved / 'eplusout.csv').unlink()  # As sim_files_extensions may do
    (other / 'model.idf').write_text('', encoding='utf-8')
    old = home / 'BESOS_Output_12' / 'SIMULATION2'
    given = [str(kept), kept / 'eplusout.csv', old, str(old / 'eplusout.csv'), str(home / 'model.idf'),
             str(home / 'BESOS_Output_12' / 'SIMULATION3'), str(home / 'other.idf'), None, float('nan'), '', 7]
    found = paths_beside(given, other)
    assert found[:5] == [str(kept), kept / 'eplusout.csv', moved, str(moved / 'eplusout.csv'), str(other / 'model.idf')]
    assert found[5:8] == given[5:8] and found[8] is given[8] and found[9:] == given[9:]
    # Those of any system, also in a folder with the name that besos gives
    shutil.move(other, tmp_path / 'BESOS_Output')
    other = tmp_path / 'BESOS_Output'
    for path in (r'D:\study\BESOS_Output_12\SIMULATION2', '/home/me/BESOS_Output_12/SIMULATION2',
                 r'\\server\BESOS_Output\x\BESOS_Output_12\SIMULATION2', 'BESOS_Output_12/SIMULATION2'):
        assert paths_beside([path], other) == [str(other / 'BESOS_Output_12' / 'SIMULATION2')]
    # A table without anything to change keeps its values and their types
    table = pd.DataFrame({'output_dir': [str(other / 'BESOS_Output_12' / 'SIMULATION2'), None], 'x': [1, 2]})
    before = table.copy()
    assert find_moved_simulations(table, tmp_path) == 0
    pd.testing.assert_frame_equal(table, before)
    table.loc[0, 'output_dir'] = r'D:\study\BESOS_Output_12\SIMULATION2'
    assert find_moved_simulations(table, other) == 1
    pd.testing.assert_frame_equal(table, before)


def _simulation_of_a_task(idf_path, epw, epwname, idf_basename, out_dir, names_inputs, names_outputs, output_specs,
                          add_output_specs, add_output_names, row_dict, keep_dirs, keep_input, *files, **more):
    """In place of a simulation: it fails with x = 3 while there is a file 'fails'."""
    if row_dict['x'] == 3 and os.path.exists(os.path.join(os.path.dirname(out_dir), 'fails')):
        raise RuntimeError('made-up failure')
    folder = _simulation(pathlib.Path(out_dir), row_dict['x'])
    return {'energy': row_dict['x'] * 10.0, 'epw': epwname, 'idf': idf_basename, **row_dict, 'output_dir': folder}


def test_a_study_resumed_in_another_folder_has_all_its_simulations_there(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _simulation_of_a_task)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    (tmp_path / 'fails').write_text('', encoding='utf-8')
    plan = pd.DataFrame({'x': [1, 2, 3, 4]})
    with pytest.warns(UserWarning, match='1 of the 4 simulations failed'):
        _make_lightweight_parametric().run_parametric_simulation(
            df=plan, out_dir=str(tmp_path / 'home'), keep_dirs=True, checkpoint_every_batch=True, batch_size=2)
    (tmp_path / 'fails').unlink()
    # In another computer, with another operating system: also the paths of its batches
    checkpoint = tmp_path / 'home' / 'outputs_param_simulation_checkpoint_latest.pkl'
    payload = pd.read_pickle(checkpoint)
    assert len(payload['batch_pickles']) == 2
    payload['batch_pickles'] = ['D:\\study\\outputs_param_simulation_batches\\' + os.path.basename(path)
                                for path in payload['batch_pickles']]
    pd.to_pickle(payload, checkpoint)
    shutil.move(tmp_path / 'home', tmp_path / 'other')
    results = _make_lightweight_parametric().run_parametric_simulation(
        df=plan, out_dir=str(tmp_path / 'other'), keep_dirs=True, resume_from_checkpoint=True)
    assert results['energy'].tolist() == [10.0, 20.0, 30.0, 40.0]
    assert [str(path) for path in results['output_dir']] == [
        str(tmp_path / 'other' / 'BESOS_Output_12' / f'SIMULATION{number}') for number in (1, 2, 3, 4)]


def _weather_files(folder, names=('Seville', 'Madrid')):
    """The paths of some weather files of a study, which are made the first time."""
    (folder / 'weather').mkdir(parents=True, exist_ok=True)
    paths = [folder / 'weather' / f'{name}.epw' for name in names]
    for path in paths:
        if not path.exists():
            path.write_text(f'LOCATION,{path.stem}', encoding='utf-8')
    return [str(path) for path in paths]


@pytest.fixture
def moved_study(tmp_path, monkeypatch):
    """Runs a parametric study with its weather files in a folder, and gives its table and the simulations it made."""
    (simulated, numbers) = ([], itertools.count())

    def _simulate(idf_path, epw, epwname, idf_basename, out_dir, names_inputs, names_outputs, output_specs,
                  add_output_specs, add_output_names, row_dict, *files, **more):
        simulated.append((os.path.basename(epwname), row_dict['x']))
        folder = _simulation(pathlib.Path(out_dir), next(numbers))
        return {'energy': row_dict['x'] * 10.0, 'epw': epwname, 'idf': idf_basename, **row_dict, 'output_dir': folder}

    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _simulate)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)

    def _run(folder, xs, names=('Seville', 'Madrid'), column=False, **arguments):
        epws = _weather_files(folder, names)
        plan = pd.DataFrame({'x': xs})
        if column:  # As the plans of the samplings have it
            plan = plan.merge(pd.DataFrame({'epw': epws}), how='cross')
        simulated.clear()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            table = _make_lightweight_parametric().run_parametric_simulation(
                df=plan, epws=epws, out_dir=str(folder / 'results'), keep_dirs=True, processes=1, batch_size=1,
                checkpoint_every_batch=True, **arguments)
        _run.messages = [str(warning.message) for warning in caught]
        assert table.groupby('epw')['x'].agg(list).to_dict() == {epw[:-len('.epw')]: list(xs) for epw in epws}
        assert table['energy'].tolist() == (table['x'] * 10.0).tolist()
        assert all(pathlib.Path(path).parents[1] == folder / 'results' for path in table['output_dir'])
        return sorted(simulated)

    return _run


@pytest.mark.parametrize('column', [False, True])
def test_a_study_goes_on_where_it_was_moved_with_its_weather_files(tmp_path, moved_study, column):
    """The signatures of its simulations have the paths of the weather files, which are absolute here: all of them were
    repeated or, with the column 'epw' of the samplings, its checkpoint was "of another plan"."""
    assert len(moved_study(tmp_path / 'home', [1, 2], column=column)) == 4
    shutil.move(tmp_path / 'home', tmp_path / 'other')
    assert moved_study(tmp_path / 'other', [1, 2], column=column, resume_from_checkpoint=True) == []
    assert moved_study.messages == []
    # Its checkpoint has now simulations of both folders, and of three
    assert moved_study(tmp_path / 'other', [1, 2, 3], column=column, resume_from_checkpoint=True) == [
        ('Madrid', 3), ('Seville', 3)]
    shutil.move(tmp_path / 'other', tmp_path / 'third')
    assert moved_study(tmp_path / 'third', [1, 2, 3], column=column, resume_from_checkpoint=True) == []
    # Another weather file with the same name is another one
    (tmp_path / 'third' / 'weather' / 'Madrid.epw').write_text('LOCATION,another', encoding='utf-8')
    assert moved_study(tmp_path / 'third', [1, 2, 3], column=column, resume_from_checkpoint=True) == [
        ('Madrid', 1), ('Madrid', 2), ('Madrid', 3)]
    assert len(list((tmp_path / 'third' / 'results').glob('*checkpoint*.pkl'))) == 1


def test_the_weather_files_with_the_same_name_in_two_folders(tmp_path, moved_study):
    """They are told apart by their content."""
    names = ('now/Seville', '2050/Seville')
    for name in names:
        (tmp_path / 'home' / 'weather' / name).parent.mkdir(parents=True)
    for (name, text) in zip(names, ('now', '2050')):
        (tmp_path / 'home' / 'weather' / f'{name}.epw').write_text(text, encoding='utf-8')
    assert moved_study(tmp_path / 'home', [1, 2], names) == [('Seville', 1), ('Seville', 1), ('Seville', 2),
                                                             ('Seville', 2)]
    shutil.move(tmp_path / 'home', tmp_path / 'other')
    assert moved_study(tmp_path / 'other', [1, 2], names, resume_from_checkpoint=True) == []


def test_an_optimisation_goes_on_where_it_was_moved_with_its_weather_files(tmp_path, monkeypatch):
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.setattr(OptimisationSimulation, 'set_evaluator', _fake_set_evaluator)
    monkeypatch.setattr(OptimisationSimulation, '_build_full_optimisation_outputs_df', _fake_build_full_outputs_df)

    def _run(folder, names=('Seville', 'Madrid'), **arguments):
        calls = []
        monkeypatch.setattr(main_module.optimizer, 'NSGAII', _make_fake_nsgaii(calls))
        epws = _weather_files(folder, names)
        table = _make_lightweight_optimisation(epws=epws).run_optimisation(
            out_dir=str(folder / 'results'), algorithm='NSGAII', evaluations=2, population_size=2, processes=1,
            checkpoint_every_case=True, **arguments)
        assert table['epw'].tolist() == [epw[:-len('.epw')] for epw in epws]
        return [os.path.basename(call['epw']) for call in calls]

    assert _run(tmp_path / 'home') == ['Seville.epw', 'Madrid.epw']
    shutil.move(tmp_path / 'home', tmp_path / 'other')
    assert _run(tmp_path / 'other', ('Seville', 'Madrid', 'Lisbon'), resume_from_checkpoint=True) == ['Lisbon.epw']
    shutil.move(tmp_path / 'other', tmp_path / 'third')
    (tmp_path / 'third' / 'weather' / 'Madrid.epw').write_text('LOCATION,another', encoding='utf-8')
    assert _run(tmp_path / 'third', ('Lisbon', 'Madrid', 'Seville'), resume_from_checkpoint=True) == ['Madrid.epw']


def test_the_cases_of_an_optimisation_in_another_folder(tmp_path):
    simulations = [_simulation(tmp_path / 'home', number) for number in (1, 2)]
    table = pd.DataFrame({'x': [1, 2], 'simulation_directory': [str(path) for path in simulations],
                          'simulation_output_csv_path': [str(path / 'eplusout.csv') for path in simulations]})
    session = OptimisationSimulation(buildings=None, epws=None, parameters_type=None, bypass_add_accis=True)
    session._save_optimisation_checkpoint(
        checkpoint_cases={'a::Seville': {'idf': 'a', 'outputs_full': table, 'outputs_non_dominated': table[['x']]}},
        checkpoint_path=str(tmp_path / 'home' / 'checkpoint.pkl'), total_cases=1, completed_cases=1,
        resume_signature='signature')
    shutil.move(tmp_path / 'home', tmp_path / 'other')
    case = session._load_optimisation_checkpoint(str(tmp_path / 'other' / 'checkpoint.pkl'))['cases']['a::Seville']
    folders = [tmp_path / 'other' / 'BESOS_Output_12' / f'SIMULATION{number}' for number in (1, 2)]
    assert case['outputs_full']['simulation_directory'].tolist() == [str(path) for path in folders]
    assert case['outputs_full']['simulation_output_csv_path'].tolist() == [str(path / 'eplusout.csv')
                                                                          for path in folders]
    assert case['outputs_non_dominated']['x'].tolist() == [1, 2]


def test_the_rows_of_two_tables_match_wherever_the_simulations_are():
    """A selection of solutions that was saved before the folder was moved, and the results that are loaded now."""
    now = pd.DataFrame({'x': [1, 2],
                        'simulation_directory': [r'E:\new\BESOS_Output_1\AB', r'E:\new\BESOS_Output_1\CD']})
    saved = pd.DataFrame({'x': [2], 'simulation_directory': ['/home/me/BESOS_Output_1/CD']})
    assert _match_rows(now, saved).tolist() == [False, True]
    assert _match_rows(now.replace('BESOS_Output_1', 'folder', regex=True), saved).tolist() == [False, False]


def test_the_results_of_another_operating_system(tmp_path):
    """The folders of the simulations of a parametric study are paths of pathlib: "cannot instantiate 'PosixPath' on
    your system" in Windows, and the other way round."""
    folder = _simulation(tmp_path, 1)
    table = pd.DataFrame({'x': [1.0], 'energy': [10.0], 'epw': 'Seville', 'idf': 'a',
                          'output_dir': [_PathOfAnotherSystem('/', 'home', 'me', 'BESOS_Output_12', 'SIMULATION1')]})
    table.attrs.update(parameters_names=['x'], outputs_names=['energy'])
    table.to_pickle(tmp_path / 'results.pkl')
    with pytest.raises(NotImplementedError):
        pd.read_pickle(tmp_path / 'results.pkl')
    session = ParametricSimulation(buildings=None, epws=None, parameters_type=None, bypass_add_accis=True)
    results = session.load_outputs_parametric(pickle_path=str(tmp_path / 'results.pkl'))
    assert results['output_dir'].tolist() == [folder] and results.attrs['outputs_names'] == ['energy']
    # The comparisons read the files too, and the sessions of accim.utils
    own = tmp_path / 'own.pkl'
    results.to_pickle(own)
    report = compare_simulation_instances(str(own), str(tmp_path / 'results.pkl'))
    assert report['equal'] and report['outputs']['rows_compared'] == 1
    save_session(tmp_path / 'session', folder=_PathOfAnotherSystem('home', 'me'))
    assert load_session(tmp_path / 'session') == {'folder': pathlib.Path('home', 'me')}
    # The error of a file that cannot be read for another reason is that of pandas
    (tmp_path / 'missing.pkl').write_bytes(b'\x80\x04cmodule_that_is_not_here\nThing\n.')
    with pytest.raises(ModuleNotFoundError, match='module_that_is_not_here'):
        load_session(tmp_path / 'missing')
