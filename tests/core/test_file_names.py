"""Tests for the characters that are not ASCII (an accent, for instance) in the names of the files of the simulations
and in the path of their folder. EnergyPlus 25.1 and later give other names to the results of those files, and write no
CSV file of their outputs, without an error. Until 2026-12-29, accim only told it once the simulations had ended; now
run_ep, the functions of the backend of the API and the window tell it before (accim.energyplus.file_names_message).

What EnergyPlus does was measured on Windows with the code page 1252, so nothing is told on other systems.
"""
import os
import re
import shutil
import sys
import tempfile
import warnings

import pytest

from accim.energyplus import FileNamesWarning, file_names_message, folder_of_runs
from accim.run import estimate_results_size, run
from accim.sim.energyplus_api import runner

from .test_run_unattended import EPW, _day_model, needs_api, needs_energyplus

on_windows = pytest.mark.skipif(sys.platform != 'win32', reason='what EnergyPlus does was measured on Windows')
IDF = 'Version, 25.1;\n'


@pytest.fixture
def told():
    """The messages of the warnings of the names of the files, as they are given."""
    messages = []
    with warnings.catch_warnings():
        warnings.simplefilter('always')
        warnings.showwarning = lambda message, category, *args, **kwargs: (
            messages.append(str(message)) if issubclass(category, FileNamesWarning) else None)
        yield messages


def _folder(tmp_path, monkeypatch, *names, folder='run'):
    path = tmp_path / folder
    path.mkdir(exist_ok=True)
    for name in names:
        (path / name).write_text(IDF)
    monkeypatch.chdir(path)
    return path


@on_windows
def test_the_names_that_each_version_changes():
    names = ['model[x.idf', 'Cádiz[x.idf', 'Cádiz[x.idf', 'Seville.epw', 'Łódź.epw']
    for version in ('25.1', '26.2', '22.1'):
        message = file_names_message(names, 'C:/run', version)
        assert ': Cádiz[x.idf, Łódź.epw. EnergyPlus gives other names' in message and 'no CSV file' in message
        assert 'folder' not in message
    # The versions of before take the names in the code page of Windows, which has the accents
    message = file_names_message(names, 'C:/run', '9.6')
    assert ': Łódź.epw. EnergyPlus gives other names' in message and 'or stops' in message
    for version, effect in (('9.4', 'EnergyPlus stops there'),
                            ('25.1', 'EnergyPlus writes no CSV file of the outputs')):
        message = file_names_message(['model[x.idf'], 'C:/Año', version)
        assert message.startswith('The path of the folder where EnergyPlus runs, C:/Año, has') and effect in message
        assert not file_names_message(['model[x.idf', 'Seville.epw'], 'C:/run', version)
    # The output IDFs of a model can be many
    assert 'á4 and 3 more.' in file_names_message([f'á{number}' for number in range(8)], prefixes=True)


def test_nothing_is_told_where_it_was_not_measured(monkeypatch):
    monkeypatch.setattr('platform.system', lambda: 'Linux')
    assert file_names_message(['Cádiz[x.idf'], '/home/año', '25.1') == ''


@on_windows
@pytest.mark.parametrize('backend', run.BACKENDS)
def test_run_ep_names_the_files_before_it_asks(tmp_path, monkeypatch, told, backend):
    _folder(tmp_path, monkeypatch, 'Cádiz[x.idf', 'model[x.idf', 'Málaga.epw', 'Seville.epw')
    before_asking = []
    monkeypatch.setattr(run, '_confirm', lambda confirm, number: before_asking.extend(told))

    assert not run.run_ep(backend=backend)

    [message] = before_asking
    assert ': Cádiz[x.idf, Málaga.epw. EnergyPlus' in message and 'rename them before' in message
    assert told == before_asking


@on_windows
def test_the_folder_counts_where_energyplus_runs_in_it(tmp_path, monkeypatch, told):
    folder = _folder(tmp_path, monkeypatch, 'model[x.idf', 'Seville.epw', folder='Año')
    run.run_ep(confirm=False)
    [message] = told
    assert f'EnergyPlus runs, {folder}, has' in message and 'rename' not in message
    # The backend of the API runs in the folder of the temporary files, unless its path has an accent too
    told.clear()
    assert tempfile.gettempdir().isascii()
    run.run_ep(confirm=False, backend='api')
    assert not told and folder_of_runs(folder) == tempfile.gettempdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(folder))
    run.run_ep(confirm=False, backend='api')
    assert told == [message] and folder_of_runs(tmp_path) == str(tmp_path)


def test_there_is_nothing_to_tell_without_simulations(tmp_path, monkeypatch, told):
    _folder(tmp_path, monkeypatch, 'Cádiz[x.idf')
    for backend in run.BACKENDS:
        run.run_ep(confirm=False, backend=backend)
    assert not told


@on_windows
def test_the_simulations_of_the_api_have_one_warning(tmp_path, monkeypatch, told):
    folder = _folder(tmp_path, monkeypatch, 'Cádiz[x.idf', 'model[x.idf', 'Málaga.epw')
    ran = []

    def simulate(idf, epw, **kwargs):
        prefix = kwargs.get('output_prefix') or os.path.splitext(idf)[0]
        # The real one also warns, for those that call it
        runner._warn_of_file_names([(prefix, folder)], stacklevel=2)
        ran.append(prefix)
        return runner.SimulationResult(idf, epw, str(folder), prefix, 0)

    monkeypatch.setattr(runner, 'run_simulation', simulate)
    runner.run_simulations([('Cádiz[x.idf', None), ('model[x.idf', None, {'output_prefix': 'año'}),
                            ('model[x.idf', 'Málaga.epw')], processes=0)
    [message] = told
    assert message.startswith('The prefixes of these output files') and ': Cádiz[x, año. EnergyPlus' in message
    assert ran == ['Cádiz[x', 'año', 'model[x']

    # run_ep names the files, and run_simulations does not repeat it with the prefixes
    told.clear()
    run.run_ep(confirm=True, backend='api', processes=0)
    assert len(told) == 1 and ': Cádiz[x.idf, Málaga.epw. EnergyPlus' in told[0]
    assert ran[3:] == ['Cádiz[x[Málaga', 'model[x[Málaga']


@on_windows
@needs_energyplus
@pytest.mark.parametrize('names, folder', [(('Cádiz[x.idf', 'Málaga.epw'), 'run'),
                                           (('model[x.idf', 'Seville.epw'), 'Año')])
def test_what_energyplus_does(tmp_path, monkeypatch, told, names, folder):
    # If a version writes these results as it should, the warning has to go
    folder = _folder(tmp_path, monkeypatch, folder=folder)
    _day_model(folder / names[0])
    shutil.copy(EPW, folder / names[1])

    run.run_ep(confirm=True, processes=0)

    assert len(told) == 1
    written = {file.name for file in folder.iterdir()} - set(names)
    prefix = f'{names[0][:-4]}[{names[1][:-4]}'
    assert prefix + '.csv' not in written and not any(name.endswith('Meter.csv') for name in written)
    if folder.name == 'run':
        assert prefix.encode('utf-8').decode('cp1252') + '.eso' in written
        assert not any(name.startswith(prefix) for name in written)
    else:
        assert prefix + '.eso' in written


@on_windows
@needs_energyplus
@needs_api
def test_the_prefix_of_run_simulation(tmp_path, monkeypatch, told):
    # The IDF and the EPW can have any name if the prefix of the output files is in ASCII
    folder = _folder(tmp_path, monkeypatch)
    _day_model(folder / 'Cádiz[x.idf')
    shutil.copy(EPW, folder / 'Málaga.epw')
    result = runner.run_simulation('Cádiz[x.idf', 'Málaga.epw', output_prefix='day')
    assert result.success and result.wrote_csv and (folder / 'day.csv').is_file() and not told


@needs_energyplus
def test_the_size_measured_in_a_simulation(tmp_path, monkeypatch):
    # Until 2026-12-29, the CSV file of the outputs, and the memory to read it, were 0 if the path of the folder of the
    # temporary files had an accent, as in that of a user whose name has one
    folder = _folder(tmp_path, monkeypatch)
    _day_model(folder / 'model[x.idf')
    shutil.copy(EPW, folder / 'Málaga.epw')
    right = estimate_results_size(simulate=True, verbose=False)
    temporary = tmp_path / 'José'
    temporary.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(temporary))
    measured = estimate_results_size(simulate=True, verbose=False)
    assert measured['source'].tolist() == ['simulation'] and measured['csv_mb'].iloc[0] > 0
    for column in ('eso_mb', 'csv_mb', 'csv_memory_mb'):
        assert measured[column].tolist() == right[column].tolist()
    assert set(os.listdir(folder)) == {'model[x.idf', 'Málaga.epw'} and not os.listdir(temporary)
    if sys.platform != 'win32':
        return
    # With an accent in the name of the IDF, EnergyPlus would write no CSV file: the warning says why it is an estimate
    (folder / 'model[x.idf').rename(folder / 'Cádiz[x.idf')
    with pytest.warns(UserWarning, match=re.escape('of Cádiz[x.idf failed, so the size of its results is estimated '
                                                   'from its outputs: The names of these files have characters')):
        estimate = estimate_results_size(simulate=True, verbose=False)
    assert estimate['source'].tolist() == ['estimate (the simulation failed)'] and estimate['csv_mb'].iloc[0] > 0
