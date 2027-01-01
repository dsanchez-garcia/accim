"""Tests for the simulations of the files whose names have characters that are not ASCII (an accent, for instance), and
of those in a folder whose path has them. On Windows, EnergyPlus does not write all their output files with the names
asked for: 25.1 and later give them other names, and there are no CSV files. Until 2026-12-31, run_ep, the functions of
the backend of the API and the window warned of it, and the user had to rename the files; now EnergyPlus writes them
with other names in a folder of their own, with paths from the folder where it runs, and they get their names when it
ends (accim.energyplus: cannot_write, path_from and put_output_files).

EnergyPlus is a small Python program in the tests that do not need it, also on the systems where it writes any name; the
others simulate a day of the sample model with EnergyPlus 25.1.
"""
import _thread
import io
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import warnings
from concurrent.futures import Future
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from types import SimpleNamespace

import pytest

from accim.energyplus import cannot_write, file_to_open, folder_of_runs, opens, path_from, put_output_files
from accim.run import estimate_results_size, run
from accim.run._simulations import MissingCsvWarning, energyplus_command, say
from accim.sim.energyplus_api import runner
from accim.sim.schedule_files import absolute_schedule_files, relative_schedule_files, write_schedule_file

from .test_run_unattended import EPW, _day_model, needs_api, needs_energyplus

# Without the name of EnergyPlus in the reason, with which tests/conftest.py takes a test for one that needs it
on_windows = pytest.mark.skipif(sys.platform != 'win32', reason='it was measured on Windows')
BACKENDS = ['ems', pytest.param('api', marks=needs_api)]


def _folder(tmp_path, monkeypatch, *names, folder='José García'):
    """A working folder with IDF and EPW files, whose texts are 'model 0', 'model 1'... and 'weather 0'..."""
    path = tmp_path / folder
    path.mkdir(exist_ok=True)
    for ending, text in (('.idf', 'Version, 25.1;\n! model {}\n'), ('.epw', 'weather {}')):
        for number, name in enumerate(name for name in names if name.endswith(ending)):
            (path / name).write_text(text.format(number))
    monkeypatch.chdir(path)
    return path


def _write(folder, texts):
    for name, text in texts.items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_text(text)


def _texts(folder):
    """The texts of the files of a folder, and of its folders, by their paths."""
    return {path.relative_to(folder).as_posix(): path.read_text() for path in folder.rglob('*') if path.is_file()}


# --- Without EnergyPlus ---------------------------------------------------------------------------

@on_windows
def test_what_energyplus_cannot_write():
    assert opens('C:\\run\\Malaga.epw') and not opens('C:\\run\\Málaga.epw') and not opens('C:\\Łódź')
    assert not cannot_write('C:\\run\\Cadiz[x[Malaga')
    # '!' begins a comment in the file with the paths that ReadVarsESO gets: there were no CSV files
    for output in ('C:\\run\\Cádiz[x[Malaga', 'C:\\run\\model[x[Łódź', 'C:\\Año\\model[x[Seville',
                   'C:\\run\\model[x[Seville!'):
        assert cannot_write(output), output
    # The path with the longest ending has 259 characters at most
    assert not cannot_write('C:\\' + 'a' * 233) and cannot_write('C:\\' + 'a' * 234)


@on_windows
def test_the_paths_that_energyplus_gets():
    # Those that it opens, whatever the folder where it runs is, and the others from that folder
    assert path_from('C:\\run\\Seville.epw', 'D:\\José\\work\\run') == 'C:\\run\\Seville.epw'
    assert path_from('D:\\José\\work\\in.idf', 'D:\\José\\work\\run') == '..\\in.idf'
    assert path_from('D:\\José\\work', 'D:\\José\\work') == '.'


@on_windows
def test_the_folder_of_the_simulations():
    long, network = 'C:\\' + 'a' * 200, '\\\\server\\share'
    assert folder_of_runs(['D:\\José', 'C:\\Temp']) == 'D:\\José'
    # One that leaves no room for the paths of the output files, and one that the command prompt does not take
    assert folder_of_runs([long, network, 'C:\\Temp']) == 'C:\\Temp'
    assert folder_of_runs([long, network]) == long


def test_nothing_changes_on_the_systems_where_it_was_not_measured(monkeypatch):
    folder = os.path.abspath('Año')
    monkeypatch.setattr('platform.system', lambda: 'Linux')
    assert not cannot_write(os.path.join(folder, 'Cádiz[x[Málaga')) and folder_of_runs([folder, 'other']) == folder
    assert path_from('Año', 'other') == file_to_open('Año', 'copy.epw') == folder


def test_the_output_files_get_their_names(tmp_path):
    results, folder = tmp_path / 'results', tmp_path / 'Año'
    for path in (results, folder):
        path.mkdir()
    borefield = 'eplus_ghedesigner_outputs/Gfunction.csv'
    new = {'simulation.eso': 'new', 'simulation.csv': 'new', 'simulationTable.csv': 'new', borefield: 'new',
           'eplus_ghedesigner_input.json': 'new'}
    _write(results, new)
    os.utime(results / 'simulation.eso', (10 ** 9, 10 ** 9))
    mine = {'simulation.eso': 'mine', 'eplus_ghedesigner_outputs/mine.csv': 'mine', 'Cádiz[x 2050.csv': 'mine'}
    _write(folder, {**mine, 'Cádiz[x.eso': 'of before', 'Cádiz[x.sql': 'of before'})

    assert put_output_files(results, 'simulation', folder, 'Cádiz[x', failed=False) == ''

    right = {'Cádiz[x.eso': 'new', 'Cádiz[x.csv': 'new', 'Cádiz[xTable.csv': 'new', borefield: 'new',
             'eplus_ghedesigner_input.json': 'new', 'Cádiz[x.sql': 'of before', **mine}
    assert _texts(folder) == right and not _texts(results)
    assert (folder / 'Cádiz[x.eso').stat().st_mtime == 10 ** 9

    # The CSV files of a simulation that fails can be incomplete
    _write(results, {name: 'failed' for name in new})
    assert put_output_files(results, 'simulation', folder, 'Cádiz[x', failed=True) == ''
    assert _texts(folder) == {**right, 'Cádiz[x.eso': 'failed', borefield: 'failed',
                              'eplus_ghedesigner_input.json': 'failed'}
    assert not _texts(results)


def test_the_files_of_expandobjects_are_not_results(tmp_path):
    # With the API, they were put in the folder of the results, in place of the input files that a user has there for
    # the programs Slab and Basement
    results, folder = tmp_path / 'results', tmp_path / 'run'
    mine = {'GHTIn.idf': 'mine', 'BasementGHTIn.idf': 'mine'}
    _write(results, {'model[x.err': 'new', 'GHTIn.idf': 'of ExpandObjects', 'BasementGHTIn.idf': ''})
    _write(folder, mine)
    assert put_output_files(results, 'model[x', folder, 'model[x', failed=False) == ''
    assert _texts(folder) == {'model[x.err': 'new', **mine}


@pytest.mark.parametrize('suffix, out', [('C', ''), ('L', 'out'), ('D', '-out')])
def test_the_files_without_values(tmp_path, suffix, out):
    # EnergyPlus deletes these ones, also those of a simulation of before, when it writes in their folder. They stayed,
    # as the results of the new simulation, with accents and with the API
    results, folder = tmp_path / 'results', tmp_path / 'Año'
    before = {f'Cádiz[x{out}{ending}': 'of before' for ending in ('.eso', '.mtr', '.dbg', '.sql')}
    mine = {f'Cádiz[x 2050{out}.eso': 'mine', 'simulation.eso': 'mine'}
    _write(results, {f'simulation{out}.err': 'new', f'simulation{out}.mtr': 'new'})
    _write(folder, {**before, **mine})
    # Not if the simulation fails
    assert put_output_files(results, 'simulation', folder, 'Cádiz[x', failed=True, suffix=suffix) == ''
    new = {f'Cádiz[x{out}.err': 'new', f'Cádiz[x{out}.mtr': 'new'}
    assert _texts(folder) == {**before, **mine, **new}
    _write(results, {f'simulation{out}.err': 'new', f'simulation{out}.mtr': 'new'})
    # Nor a folder with one of those names
    (folder / f'Cádiz[x{out}.dbg').unlink()
    _write(folder, {f'Cádiz[x{out}.dbg/mine.txt': 'mine'})
    assert put_output_files(results, 'simulation', folder, 'Cádiz[x', failed=False, suffix=suffix) == ''
    assert _texts(folder) == {f'Cádiz[x{out}.sql': 'of before', f'Cádiz[x{out}.dbg/mine.txt': 'mine', **mine, **new}


def test_the_time_of_the_copies_does_not_count(tmp_path, monkeypatch):
    # A copy of an ESO file of some GB, or in a network folder, can take longer than the time to wait for the files that
    # are in use: a file that was in use for a moment after it made the simulation fail
    results, folder = tmp_path / 'results', tmp_path / 'run'
    _write(results, {'simulation.eso': 'new', 'simulation.mtr': 'new'})
    _write(folder, {'Cádiz[x.eso': 'of before'})
    clock, tries, copy2, replace = SimpleNamespace(now=0.0), {}, shutil.copy2, os.replace

    def copy(source, target):
        clock.now += 60
        return copy2(source, target)

    def replace_in_use(source, target):
        name = os.path.basename(target)
        tries[name] = tries.get(name, 0) + 1
        if tries[name] < in_use:
            raise PermissionError(13, 'It is in use')
        replace(source, target)

    def sleep(seconds):
        clock.now += seconds

    monkeypatch.setattr('accim.energyplus.time', SimpleNamespace(monotonic=lambda: clock.now, sleep=sleep))
    monkeypatch.setattr(shutil, 'copy2', copy)
    monkeypatch.setattr(os, 'replace', replace_in_use)
    in_use = 20
    assert put_output_files(results, 'simulation', folder, 'Cádiz[x', failed=False) == ''
    assert _texts(folder) == {'Cádiz[x.eso': 'new', 'Cádiz[x.mtr': 'new'} and set(tries.values()) == {20}

    # Once one has been in use for all that time, the others are tried once: none is put in a folder that is read-only
    _write(results, {'simulation.eso': 'newer', 'simulation.mtr': 'newer'})
    in_use = 1000
    tries.clear()
    message = put_output_files(results, 'simulation', folder, 'Cádiz[x', failed=False)
    assert 'Cádiz[x.eso (It is in use), Cádiz[x.mtr (It is in use)' in message
    assert 25 < tries['Cádiz[x.eso'] < 40 and tries['Cádiz[x.mtr'] == 2
    assert _texts(folder) == {'Cádiz[x.eso': 'new', 'Cádiz[x.mtr': 'new'}


@on_windows
def test_an_output_file_of_before_that_is_open_in_another_program(tmp_path):
    results, folder = tmp_path / 'results', tmp_path / 'run'
    _write(results, {'simulation.eso': 'new', 'simulation.err': 'new'})
    _write(folder, {'Cádiz[x.eso': 'of before', 'Cádiz[x.err': 'of before'})
    with open(folder / 'Cádiz[x.eso'):
        message = put_output_files(results, 'simulation', folder, 'Cádiz[x', failed=False, seconds=0.2)
        assert _texts(folder) == {'Cádiz[x.eso': 'of before', 'Cádiz[x.err': 'new'}
    assert message.startswith(f'These output files could not be put in {folder} (') and ': Cádiz[x.eso (' in message
    assert message.endswith(f'They are in {os.path.realpath(results)}.') and _texts(results) == {'Cádiz[x.eso': 'new'}

    # It waits for the program that closes it
    _write(results, {'simulation.err': 'newer'})
    file = open(folder / 'Cádiz[x.err')
    closing = threading.Timer(0.5, file.close)
    closing.start()
    try:
        assert put_output_files(results, 'simulation', folder, 'Cádiz[x', failed=False) == ''
    finally:
        closing.join()
    assert _texts(folder) == {'Cádiz[x.eso': 'new', 'Cádiz[x.err': 'newer'} and not _texts(results)


@on_windows
def test_the_weather_files_that_energyplus_opens(tmp_path):
    names, copy = ('Málaga.epw', 'Málaga.stat', 'Seville.epw', 'Seville.stat', 'Łódź.epw'), tmp_path / 'copy.epw'
    _write(tmp_path, {name: name.encode('unicode_escape').decode() for name in names})
    assert file_to_open(tmp_path / 'Seville.epw', copy) == str(tmp_path / 'Seville.epw') and not copy.exists()
    # Without a .stat file, first
    assert file_to_open(tmp_path / 'Łódź.epw', copy) == str(copy)
    assert copy.read_text() == '\\u0141\\xf3d\\u017a.epw' and not copy.with_suffix('.stat').exists()
    assert file_to_open(tmp_path / 'Málaga.epw', copy) == str(copy) and copy.read_text() == 'M\\xe1laga.epw'
    # EnergyPlus reads this one too, for the climate of some tables
    assert copy.with_suffix('.stat').read_text() == 'M\\xe1laga.stat'


@on_windows
def test_the_files_of_the_schedules_that_energyplus_opens(tmp_path, monkeypatch):
    folder, copies = _folder(tmp_path, monkeypatch, folder='Łódź'), tmp_path / 'Łódź' / 'work' / 'idf_0'
    (copies / 'run').mkdir(parents=True)
    # EnergyPlus reads a file after its extension
    _write(folder, {'values.csv': 'values', 'Año.txt': 'year'})
    (tmp_path / 'values.csv').write_text('right')
    paths = ['values.csv', str(folder / 'values.csv'), 'Año.txt', str(tmp_path / 'values.csv'), 'missing.csv',
             str(folder / 'missing.csv')]
    model = SimpleNamespace(idfname=None, idfobjects={'Schedule:File': [
        SimpleNamespace(Name=str(number), File_Name=path) for number, path in enumerate(paths)]})

    changed = absolute_schedule_files(model, copies=copies, run_folder=copies / 'run')

    given = [schedule.File_Name for schedule in model.idfobjects['Schedule:File']]
    # One copy of each file, and the others as they are
    assert given == ['..\\file_0.csv', '..\\file_0.csv', '..\\file_1.txt'] + paths[3:]
    assert changed == {'0': given[0], '1': given[1], '2': given[2]}
    assert _texts(copies) == {'file_0.csv': 'values', 'file_1.txt': 'year'}


@pytest.mark.parametrize('encoding', ['cp1252', 'utf-8'])
def test_the_files_of_the_schedules_with_the_letters_that_eppy_reads(tmp_path, monkeypatch, encoding):
    # eppy reads all the IDF files as ISO-8859-2, which has not the 'ñ': in an IDF file of DesignBuilder it is 'ń' in
    # the model, and in one in UTF-8, two other letters. The file was not found
    folder, copies = _folder(tmp_path, monkeypatch, folder='Diseño'), tmp_path / 'copies'
    copies.mkdir()
    _write(folder, {'Año.csv': 'year', 'horario/día à.csv': 'day'})

    def model(*paths):
        texts = [path.encode(encoding).decode('iso-8859-2') for path in paths]
        assert all(text != path for text, path in zip(texts, paths))
        return SimpleNamespace(idfname=str(folder / 'model.idf'), idfobjects={'Schedule:File': [
            SimpleNamespace(Name=str(number), File_Name=text) for number, text in enumerate(texts)]})

    absolute = [str(folder / 'Año.csv'), str(folder / 'horario' / 'día à.csv')]
    assert absolute_schedule_files(model('Año.csv', 'horario/día à.csv', 'Not ñ.csv')) == {
        '0': absolute[0], '1': absolute[1]}
    changed = absolute_schedule_files(model('Año.csv', absolute[1]), copies=copies, run_folder=copies)
    if sys.platform == 'win32':
        assert [Path(path).name for path in changed.values()] == ['file_0.csv', 'file_1.csv']
        assert _texts(copies) == {'file_0.csv': 'year', 'file_1.csv': 'day'}
    # The relative path has the letters of the file too, and there was a warning that said that it was in another folder
    given = model(*absolute, str(tmp_path / 'other ñ.csv'))
    with pytest.warns(UserWarning, match='^The files of the Schedule:File objects 2 ') as caught:
        assert list(relative_schedule_files(given)) == ['0', '1']
    assert len(caught) == 1
    assert [schedule.File_Name.encode('iso-8859-2').decode(encoding)
            for schedule in given.idfobjects['Schedule:File'][:2]] == ['Año.csv', 'horario/día à.csv']


@pytest.mark.parametrize('character', [',', ';', '!'])
def test_the_files_of_the_schedules_in_a_folder_whose_path_cannot_be_in_a_model(tmp_path, monkeypatch, character):
    # A comma ended the field of the path in the copy that run_ep simulates, and EnergyPlus stopped
    folder = _folder(tmp_path, monkeypatch, folder=f'House 1{character} Seville')
    copies = folder / 'work' / 'idf_0'
    (copies / 'run').mkdir(parents=True)
    _write(folder, {'values.csv': 'values'})

    def model():
        return SimpleNamespace(idfname=str(folder / 'model.idf'), idfobjects={
            'Schedule:File': [SimpleNamespace(Name='Values', File_Name='values.csv')]})

    changed = absolute_schedule_files(model(), copies=copies, run_folder=copies / 'run')
    assert changed == {'Values': os.path.join('..', 'file_0.csv')}
    assert _texts(copies) == {'file_0.csv': 'values'}
    # Without a folder for the copy (the parametric module), and in the models that accim writes
    message = re.escape(f'cannot read {folder / "values.csv"}: a path with a comma, a semicolon or an exclamation mark')
    with pytest.raises(ValueError, match=message):
        absolute_schedule_files(model())
    (folder / 'values.csv').unlink()
    with pytest.raises(ValueError, match=message):
        write_schedule_file(model(), 'Values', [1.0] * 8760, 'values.csv')
    assert not (folder / 'values.csv').exists()


def test_the_names_that_the_output_does_not_have(monkeypatch):
    # That of a script redirected to a file has the characters of the code page: run_ep stopped with UnicodeEncodeError
    output = io.TextIOWrapper(io.BytesIO(), encoding='cp1252')
    monkeypatch.setattr(sys, 'stdout', output)
    say('Łódź[x[Málaga')
    say('Cádiz[x[Málaga')
    assert output.buffer.getvalue().decode('cp1252').split() == ['\\u0141ód\\u017a[x[Málaga', 'Cádiz[x[Málaga']


# --- run_ep with a program instead of EnergyPlus --------------------------------------------------

#: It writes the texts of the model and of the weather file that it gets in each of its output files
_ENERGYPLUS = """
import sys
from pathlib import Path
folder, prefix, epw, idf = sys.argv[1:]
text = Path(idf).read_text() + Path(epw).read_text()
for ending in ('.eso', '.err', '.csv', 'Table.csv'):
    Path(folder, prefix + ending).write_text(text)
"""
_FAILS = """
import sys
from pathlib import Path
folder, prefix, epw, idf = sys.argv[1:]
Path(folder, prefix + '.err').write_text('** Severe  ** the cause')
Path(folder, prefix + '.csv').write_text('not complete')
raise SystemExit(1)
"""
#: That of the second weather file does not end
_DOES_NOT_END = _ENERGYPLUS + """
import time
if text.endswith('1'):
    Path(folder, prefix + '.err').rename(Path(folder, prefix + '.begun'))
    time.sleep(120)
"""


class _Model:
    """The model of an IDF file for run_ep, without eppy."""

    setiddname = staticmethod(lambda path: None)

    def __init__(self, idf):
        self.idfname = self.path = idf
        self.idfobjects = {'version': [type('Version', (), {'Version_Identifier': '25.1'})]}

    def saveas(self, path):
        shutil.copyfile(self.path, path)


@pytest.fixture
def program(tmp_path, monkeypatch):
    """Make run_ep run a Python program (by default, _ENERGYPLUS) instead of EnergyPlus, which cannot write any of the
    output files with their names. The function returned changes the program."""
    installation = tmp_path / 'EnergyPlus'
    installation.mkdir()
    (installation / 'Energy+.idd').write_text('!IDD_Version 25.1.0\n')
    monkeypatch.setenv('ACCIM_ENERGYPLUS_DIR', str(installation))
    monkeypatch.setattr(run, 'IDF', _Model)
    monkeypatch.setattr(run, 'cannot_write', lambda output: True)
    monkeypatch.setattr('accim.sim.schedule_files.absolute_schedule_files', lambda model, **kwargs: {})

    def use(code):
        def command(*args):
            _, _, epw, _, folder, _, prefix, *_, idf = energyplus_command(*args)
            return [sys.executable, '-c', code, folder, prefix, epw, idf]

        monkeypatch.setattr(run, 'energyplus_command', command)

    use(_ENERGYPLUS)
    return use


def _folders(folder):
    return sorted(path.name for path in folder.iterdir() if path.is_dir())


@pytest.mark.parametrize('processes', [0, 2])
def test_each_simulation_has_its_files(tmp_path, monkeypatch, program, processes):
    # Names that would be the same in ASCII, and files of the user with those that EnergyPlus writes
    idfs, epws = ['Cadiz[x.idf', 'Càdiz[x.idf', 'Cádiz[x.idf', 'Łódź[x.idf'], ['Malaga.epw', 'Málaga.epw']
    folder = _folder(tmp_path, monkeypatch, *idfs, *epws)
    _write(folder, {'simulation.csv': 'mine', 'results/simulation.csv': 'mine', 'Cádiz[x[Málaga.csv': 'of before'})
    given = _texts(folder)

    run.run_ep(confirm=True, processes=processes)

    right = {f'{idf[:-4]}[{epw[:-4]}{ending}': given[idf] + given[epw]
             for idf in idfs for epw in epws for ending in ('.eso', '.err', '.csv', 'Table.csv')}
    assert _texts(folder) == {**given, **right} and _folders(folder) == ['results']


@pytest.mark.parametrize('elsewhere', [True, False])
def test_names_that_end_with_a_dot_or_a_blank(tmp_path, monkeypatch, program, elsewhere):
    # Windows takes them off the end of a path that it makes absolute: the results of 'Seville .epw' had the names of
    # those of 'Seville.epw', which were lost
    monkeypatch.setattr(run, 'cannot_write', lambda output: elsewhere)
    epws = ['Seville.epw', 'Seville .epw', 'Seville..epw']
    folder = _folder(tmp_path, monkeypatch, 'Cádiz[x.idf', *epws)
    given = _texts(folder)
    with warnings.catch_warnings():
        warnings.simplefilter('error', MissingCsvWarning)
        run.run_ep(confirm=True)
    right = {f'Cádiz[x[{epw[:-4]}{ending}': given['Cádiz[x.idf'] + given[epw]
             for epw in epws for ending in ('.eso', '.err', '.csv', 'Table.csv')}
    assert _texts(folder) == {**given, **right}


def test_the_simulations_with_the_same_name(tmp_path, monkeypatch, program):
    # 'a[b.idf' with 'c.epw' and 'a.idf' with 'b[c.epw': the results of one were lost without a message
    _folder(tmp_path, monkeypatch, 'a.idf', 'a[b.idf', 'c.epw', 'b[c.epw')
    with pytest.warns(RuntimeWarning) as caught:
        run.run_ep(only_accim_idfs=False, confirm=True)
    [warning] = caught
    assert ('only those of the last one that ends will stay: a.idf with b[c.epw, a[b.idf with c.epw. Rename one of '
            'their files') in str(warning.message)


def test_the_simulations_whose_files_have_right_names_do_not_change(tmp_path, monkeypatch, program):
    folder = _folder(tmp_path, monkeypatch, 'model[x.idf', 'Seville.epw', folder='run')
    ran = []
    monkeypatch.setattr(run, 'run_all', lambda simulations, total, processes: ran.extend(simulations))
    run.run_ep(confirm=True)
    monkeypatch.setattr(run, 'cannot_write', cannot_write)
    run.run_ep(confirm=True)
    elsewhere, direct = ran
    assert elsewhere.elsewhere and Path(elsewhere.err_file).parts[-3:] == ('epw_0', 'results', 'simulation.err')
    assert not direct.elsewhere and direct.err_file == str(folder / 'model[x[Seville.err')
    assert direct.command[3:6] == [str(folder), 'model[x[Seville', str(folder / 'Seville.epw')]
    assert elsewhere.output == direct.output == str(folder / 'model[x[Seville')
    assert elsewhere.csv_files == direct.csv_files


@on_windows
def test_a_folder_that_energyplus_does_not_open(tmp_path, monkeypatch, program):
    monkeypatch.setattr(run, 'cannot_write', cannot_write)
    ran = []
    monkeypatch.setattr(run, 'run_all', lambda simulations, total, processes: ran.extend(simulations))
    _folder(tmp_path, monkeypatch, 'model[x.idf', 'Seville.epw', folder='Łódź 北京')
    run.run_ep(confirm=True)
    [simulation] = ran
    # The paths from the folder where it runs, all of them in ASCII
    assert simulation.command[3:] == ['..\\results', 'simulation', '..\\..\\..\\weather_0.epw', '..\\in.idf']
    assert Path(simulation.folder).parts[-3:] == ('idf_0', 'epw_0', 'run')


def test_a_simulation_that_fails(tmp_path, monkeypatch, program):
    folder = _folder(tmp_path, monkeypatch, 'Cádiz[x.idf', 'Málaga.epw')
    _write(folder, {'Cádiz[x[Málaga.csv': 'of before', 'Cádiz[x[MálagaTable.csv': 'of before', 'mine.csv': 'mine'})
    program(_FAILS)
    with pytest.raises(RuntimeError) as raised:
        run.run_ep(confirm=True)
    assert f'The end of {folder / "Cádiz[x[Málaga.err"}:\n** Severe  ** the cause' in str(raised.value)
    # Without the CSV files, which are not complete or not its results
    assert set(_texts(folder)) == {'Cádiz[x.idf', 'Málaga.epw', 'mine.csv', 'Cádiz[x[Málaga.err'}
    assert (folder / 'Cádiz[x[Málaga.err').read_text() == '** Severe  ** the cause' and not _folders(folder)


def test_the_error_names_the_files_that_the_model_does_not_find(tmp_path, monkeypatch, program):
    # EnergyPlus does not name the object of a table, and the folders in its message are those of the copy
    class Model(_Model):
        def __init__(self, idf):
            super().__init__(idf)
            self.idfobjects['Table:Lookup'] = [SimpleNamespace(Name='Curve', External_File_Name='curve.csv')]

    folder = _folder(tmp_path, monkeypatch, 'model[x.idf', 'Seville.epw')
    monkeypatch.setattr(run, 'IDF', Model)
    run.run_ep(confirm=True)
    program(_FAILS)
    with pytest.raises(RuntimeError) as raised:
        run.run_ep(confirm=True)
    assert (f'EnergyPlus ended with exit code 1. These files of the model were not found: curve.csv (Table:Lookup '
            f'Curve). The relative paths were looked for in {folder}. The end of ') in str(raised.value)


def test_an_interruption_leaves_the_files_of_before(tmp_path, monkeypatch, program):
    folder = _folder(tmp_path, monkeypatch, 'Cádiz[x.idf', 'Malaga.epw', 'Málaga.epw')
    before = {f'Cádiz[x[Málaga{ending}': 'of before' for ending in ('.eso', '.err', '.csv', 'Table.csv')}
    _write(folder, before)
    given = _texts(folder)
    program(_DOES_NOT_END)

    def interrupt():
        # As Ctrl+C, once the second simulation has written its files
        limit = time.monotonic() + 60
        while not list(folder.rglob('*.begun')) and time.monotonic() < limit:
            time.sleep(0.05)
        _thread.interrupt_main()

    threading.Thread(target=interrupt, daemon=True).start()
    with pytest.raises(KeyboardInterrupt):
        run.run_ep(confirm=True, processes=1)
    right = {f'Cádiz[x[Malaga{ending}': given['Cádiz[x.idf'] + given['Malaga.epw']
             for ending in ('.eso', '.err', '.csv', 'Table.csv')}
    assert _texts(folder) == {**given, **right} and not _folders(folder)


def test_a_file_that_cannot_be_put_in_the_folder_is_not_lost(tmp_path, monkeypatch, program):
    folder = _folder(tmp_path, monkeypatch, 'Cádiz[x.idf', 'Malaga.epw', 'Málaga.epw')
    # In the place of a file, a folder, which no file replaces (nor one of before that is open in another program)
    (folder / 'Cádiz[x[Málaga.eso').mkdir()
    given = _texts(folder)
    with pytest.raises(RuntimeError, match='1 of 2 simulations failed:') as raised:
        run.run_ep(confirm=True)
    [left] = [path for path in folder.rglob('*.eso') if path.parent != folder]
    assert left.name == 'Cádiz[x[Málaga.eso' and left.read_text() == given['Cádiz[x.idf'] + given['Málaga.epw']
    message = str(raised.value)
    assert f'could not be put in {folder} (' in message and ': Cádiz[x[Málaga.eso (' in message
    assert f'They are in {os.path.realpath(left.parent)}.' in message
    # All the others, and nothing else, are in the folder
    files = {path.name for path in folder.iterdir() if path.is_file()} - set(given)
    assert len(files) == 7 and 'Cádiz[x[Málaga.csv' in files and 'Cádiz[x[Malaga.eso' in files
    [work] = [path for path in folder.iterdir() if path.name.startswith('accim_run_ep_')]
    assert [path for path in work.rglob('*') if path.is_file()] == [left]


def test_a_weather_file_that_cannot_be_copied(tmp_path, monkeypatch, program):
    folder = _folder(tmp_path, monkeypatch, 'Cádiz[x.idf', 'Malaga.epw', 'Málaga.epw')

    def copy(epw, path):
        if epw == 'Málaga.epw':
            raise PermissionError('it is not readable')
        return file_to_open(epw, path)

    monkeypatch.setattr(run, 'file_to_open', copy)
    with pytest.raises(RuntimeError, match=re.escape('1 of 2 simulations failed:\n\nCádiz[x[Málaga: the weather file '
                                                     'could not be copied: it is not readable')):
        run.run_ep(confirm=True)
    assert (folder / 'Cádiz[x[Malaga.csv').is_file() and not _folders(folder)


@on_windows
def test_output_files_with_long_paths(tmp_path, monkeypatch, program):
    # EnergyPlus stops if one of them has 260 characters or more
    folder = tmp_path / ('d' * (225 - len(str(tmp_path))))
    folder.mkdir()
    temporary = tmp_path / 'José'
    temporary.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(temporary))
    monkeypatch.setattr(run, 'cannot_write', cannot_write)
    _folder(tmp_path, monkeypatch, 'a[x.idf', 'm' * 24 + '[x.idf', 'Sevilla.epw', folder=folder.name)
    run.run_ep(confirm=True)
    # Windows only gives their names, and opens them, with this prefix
    written = {name for name in os.listdir(f'\\\\?\\{folder}') if '[Sevilla' in name}
    assert written == {f'{name}[x[Sevilla{ending}' for name in ('a', 'm' * 24)
                       for ending in ('.eso', '.err', '.csv', 'Table.csv')}
    longest = f'\\\\?\\{folder}\\{"m" * 24}[x[SevillaTable.csv'
    assert len(longest) > 264
    with open(longest) as file:
        assert file.read() == 'Version, 25.1;\n! model 1\nweather 0'
    assert not os.listdir(temporary) and not _folders(folder)


# --- The processes of the backend of the API ------------------------------------------------------

@pytest.fixture
def process(tmp_path, monkeypatch):
    """Make each process of run_simulations a function, which gets the folder where the simulation runs, with a file
    that EnergyPlus has written there. The function that is returned gives that function."""
    temporary = tmp_path / 'temporary'
    temporary.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(temporary))
    monkeypatch.setattr(runner, '_run_prefix', lambda run_folder, prefix: 'simulation')

    def use(simulate):
        class Pool:
            def __init__(self, initargs, **kwargs):
                self.folder = Path(*initargs)
                _write(self.folder, {'started': '', 'output/simulation.eso': 'new'})

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def submit(self, function, job):
                future = Future()
                try:
                    future.set_result(simulate(self.folder))
                except Exception as error:  # noqa: BLE001 (as the pool)
                    future.set_exception(error)
                return future

        monkeypatch.setattr(runner, 'ProcessPoolExecutor', Pool)
        return temporary

    return use


def test_an_interruption_of_the_api_leaves_the_files_of_before(tmp_path, monkeypatch, process):
    # Until 2026-12-31, run_simulations did not see it before one of its simulations ended, and moved the files of the
    # process that the window that is closed ends, which are not complete, in place of those of before
    folder = _folder(tmp_path, monkeypatch, 'Cádiz[x.idf')
    _write(folder, {'Cádiz[x.eso': 'of before', 'Cádiz[x.csv': 'of before'})
    given = _texts(folder)
    runs, stopped = threading.Event(), threading.Event()

    def simulate(run_folder):
        runs.set()
        stopped.wait(60)
        raise BrokenProcessPool('It was ended.')

    def interrupt():
        runs.wait(60)
        _thread.interrupt_main()
        time.sleep(1)
        stopped.set()

    temporary = process(simulate)
    monkeypatch.setattr(runner, '_WAIT', 0.05)
    threading.Thread(target=interrupt, daemon=True).start()
    with pytest.raises(KeyboardInterrupt):
        runner.run_simulations([('Cádiz[x.idf', None)], processes=1)
    assert _texts(folder) == given and not os.listdir(temporary)


def test_the_files_that_a_process_of_the_api_could_not_put_in_the_folder(tmp_path, monkeypatch, process):
    folder = _folder(tmp_path, monkeypatch, 'Cádiz[x.idf')

    def simulate(run_folder):
        return runner.SimulationResult('Cádiz[x.idf', None, str(folder), 'Cádiz[x', 0, error='could not be put',
                                       files_left_in=str(run_folder / 'output'))

    process(simulate)
    with pytest.warns(RuntimeWarning, match='1 of 1 simulations failed: .*could not be put'):
        [result] = runner.run_simulations([('Cádiz[x.idf', None)], processes=1)
    assert _texts(Path(result.files_left_in)) == {'simulation.eso': 'new'}

    # Nor one that crashed
    def crash(run_folder):
        raise BrokenProcessPool('It crashed.')

    temporary = process(crash)
    (folder / 'Cádiz[x.eso').mkdir()
    with pytest.warns(RuntimeWarning, match='1 of 1 simulations failed: '):
        [result] = runner.run_simulations([('Cádiz[x.idf', None)], processes=1)
    assert 'ended without a result' in result.error and f'They are in {result.files_left_in}.' in result.error
    assert _texts(Path(result.files_left_in)) == {'Cádiz[x.eso': 'new'}
    (folder / 'Cádiz[x.eso').rmdir()
    for path in temporary.iterdir():
        shutil.rmtree(path)
    with pytest.warns(RuntimeWarning, match='1 of 1 simulations failed: '):
        [result] = runner.run_simulations([('Cádiz[x.idf', None)], processes=1)
    assert result.files_left_in is None and (folder / 'Cádiz[x.eso').read_text() == 'new' and not os.listdir(temporary)


# --- With EnergyPlus ------------------------------------------------------------------------------

def _model_with_files(path):
    """The model of a day with the values of two files of its folder: the Schedule:File object of the first one has its
    name, and that of the second one its path, as accim writes it."""
    from accim.sim.accis import load_idf, units_from_table

    _day_model(path)
    model = load_idf(path)
    for number, file in enumerate(('values.csv', str(path.parent / 'more values.csv'))):
        values = '\n'.join(str(hour % 24 + 100 * number) for hour in range(8760))
        (path.parent / file).write_text(f'values\n{values}\n')
        model.newidfobject('Schedule:File', Name=f'Values {number}', File_Name=file, Column_Number=1,
                           Rows_to_Skip_at_Top=1, Number_of_Hours_of_Data=8760, Column_Separator='Comma')
        model.newidfobject('Output:Variable', Key_Value=f'Values {number}', Variable_Name='Schedule Value',
                           Reporting_Frequency='Hourly')
    model.newidfobject('Output:SQLite', Option_Type='Simple')
    with units_from_table():
        model.save()


#: What changes from one simulation to another of the same files: the times, and the paths of the files of values
_CHANGES = re.compile(r'YMD=[\d.]+ [\d:]+|\d+hr\s+\d+min\s+[\d.]+sec|\d{4}-\d\d-\d\d\s+\d\d:\d\d:\d\d'
                      r'|\)=.*(values|file_\d)\.csv')


@needs_energyplus
@pytest.mark.parametrize('backend', BACKENDS)
def test_the_files_are_those_of_the_same_simulation_with_other_names(tmp_path, monkeypatch, backend):
    results = []
    for name, idf, epw in (('run', 'model[x', 'Seville'), ('Łódź', 'Cádiz[x', 'Málaga')):
        folder, temporary = _folder(tmp_path, monkeypatch, folder=name), tmp_path / f'Temp {name}'
        temporary.mkdir()
        monkeypatch.setattr(tempfile, 'tempdir', str(temporary))
        _model_with_files(folder / f'{idf}.idf')
        shutil.copy(EPW, folder / f'{epw}.epw')
        given = set(os.listdir(folder))
        with warnings.catch_warnings():
            warnings.simplefilter('error', MissingCsvWarning)
            run.run_ep(confirm=True, processes=0, backend=backend)
        written = [path for path in folder.iterdir() if path.name not in given]
        prefix = f'{idf}[{epw}'
        assert all(path.is_file() and path.name.startswith(prefix) for path in written)
        assert not os.listdir(temporary)
        results.append({path.name[len(prefix):]: _CHANGES.sub('', path.read_bytes().decode('latin-1'))
                        for path in written})
    right, others = results
    assert set(right) == set(others) and {'.csv', '.eso', '.eio', '.sql', 'Table.csv', '.end'} <= set(right)
    assert all(f',VALUES {number}:Schedule Value' in right['.csv'].partition('\n')[0] for number in (0, 1))
    # Those with the path of the folder where EnergyPlus wrote them, and a database, whose rows have the time
    different = {ending for ending, text in right.items() if text != others[ending]}
    assert different <= {'.rvaudit', 'Sqlite.err', '.sql'}


@on_windows
@needs_energyplus
def test_what_energyplus_does_with_the_names_asked_for(tmp_path, monkeypatch):
    # If a version writes these files as it should, accim need not do it
    monkeypatch.setattr(run, 'cannot_write', lambda output: False)
    monkeypatch.setattr('accim.run._simulations.path_from', lambda path, folder: os.path.abspath(path))
    for name, idf, epw in (('run', 'Cádiz[x', 'Málaga'), ('Año', 'model[x', 'Seville')):
        folder = _folder(tmp_path, monkeypatch, folder=name)
        _day_model(folder / f'{idf}.idf')
        shutil.copy(EPW, folder / f'{epw}.epw')
        given = set(os.listdir(folder))
        with pytest.warns(MissingCsvWarning, match='1 of 1 simulations ended without errors but wrote no CSV file'):
            run.run_ep(confirm=True, processes=0)
        written = set(os.listdir(folder)) - given
        # 'CÃ¡diz[x[MÃ¡laga', and 'model[x[Seville'
        prefix = f'{idf}[{epw}'.encode('utf-8').decode('cp1252')
        assert all(file.startswith(prefix) for file in written)
        assert f'{prefix}.eso' in written and f'{prefix}.csv' not in written


@needs_energyplus
@pytest.mark.parametrize('backend', BACKENDS)
def test_the_errors_of_energyplus_reach_the_user_with_their_name(tmp_path, monkeypatch, backend):
    folder = _folder(tmp_path, monkeypatch, folder='José García')
    _day_model(folder / 'Cádiz[x.idf', fatal=True)
    shutil.copy(EPW, folder / 'Málaga.epw')
    err_file = folder / 'Cádiz[x[Málaga.err'
    _write(folder, {err_file.name: 'of before', 'Cádiz[x[Málaga.csv': 'of before', 'Cádiz[x[Malaga.csv': 'mine'})
    if backend == 'api':
        with pytest.warns(RuntimeWarning, match='1 of 1 simulations failed'):
            [result] = run.run_ep(confirm=True, processes=0, backend='api')
        message = result.error
    else:
        with pytest.raises(RuntimeError, match='1 of 1 simulations failed') as raised:
            run.run_ep(confirm=True, processes=0)
        message = str(raised.value)
        assert 'No such construction' in message.upper().replace('NO SUCH CONSTRUCTION', 'No such construction')
    assert str(err_file) in message and 'NO SUCH CONSTRUCTION' in err_file.read_text(errors='replace')
    assert [path.name for path in folder.glob('*.csv')] == ['Cádiz[x[Malaga.csv'] and not _folders(folder)


@needs_energyplus
@needs_api
def test_an_interruption_in_the_process_of_the_api(tmp_path, monkeypatch):
    folder = _folder(tmp_path, monkeypatch)
    _day_model(folder / 'Cádiz[x.idf')
    shutil.copy(EPW, folder / 'Málaga.epw')
    _write(folder, {'Cádiz[x.eso': 'of before', 'Cádiz[x.csv': 'of before'})
    given = set(os.listdir(folder))

    def interrupt(controller, calling_point):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        runner.run_simulation('Cádiz[x.idf', 'Málaga.epw', after_programs=[interrupt])
    assert set(os.listdir(folder)) == given
    assert (folder / 'Cádiz[x.eso').read_text() == (folder / 'Cádiz[x.csv').read_text() == 'of before'


@needs_energyplus
@needs_api
def test_the_output_prefix_of_the_api(tmp_path, monkeypatch):
    folder, temporary = _folder(tmp_path, monkeypatch, folder='run'), tmp_path / 'temporary'
    temporary.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(temporary))
    _day_model(folder / 'model[x.idf')
    shutil.copy(EPW, folder / 'Seville.epw')
    result = runner.run_simulation('model[x.idf', 'Seville.epw', output_prefix='día', output_directory='Año')
    assert result.success and result.wrote_csv and result.files_left_in is None
    assert {'día.csv', 'día.eso', 'día.err'} <= set(os.listdir(folder / 'Año')) and not os.listdir(temporary)

    # A file that cannot be put there, since a folder has its name, is an error, which says where it is
    (folder / 'Año' / 'día.eso').unlink()
    (folder / 'Año' / 'día.eso').mkdir()
    with pytest.raises(RuntimeError, match=re.escape('The simulation of model[x.idf ended, but these output files')):
        runner.run_simulation('model[x.idf', 'Seville.epw', output_prefix='día', output_directory='Año')
    [left] = temporary.rglob('*.eso')
    assert left.name == 'día.eso' and left.stat().st_size > 1000


@needs_energyplus
def test_the_size_measured_in_a_simulation(tmp_path, monkeypatch):
    # Until 2026-12-29, the CSV file of the outputs, and the memory to read it, were 0 if the path of the folder of the
    # temporary files had an accent, as in that of a user whose name has one
    folder = _folder(tmp_path, monkeypatch, folder='run')
    _model_with_files(folder / 'model[x.idf')
    shutil.copy(EPW, folder / 'Málaga.epw')
    right = estimate_results_size(simulate=True, verbose=False)
    temporary = tmp_path / 'José'
    temporary.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(temporary))
    measured = [estimate_results_size(simulate=True, verbose=False)]
    # Nor was that of an IDF with an accent measured until 2026-12-31
    (folder / 'model[x.idf').rename(folder / 'Cádiz[x.idf')
    measured.append(estimate_results_size(simulate=True, verbose=False))
    for size in measured:
        assert size['source'].tolist() == ['simulation'] and size['csv_mb'].iloc[0] > 0
        for column in ('eso_mb', 'csv_mb', 'csv_memory_mb'):
            assert size[column].tolist() == right[column].tolist()
    assert set(os.listdir(folder)) == {'Cádiz[x.idf', 'Málaga.epw', 'values.csv', 'more values.csv'}
    assert not os.listdir(temporary)
