"""Tests for the files that the objects of a model read with relative paths, and for the modules of its Python plugins
(:func:`accim.sim.schedule_files.absolute_schedule_files`): the runners of accim simulate copies of the models in other
folders, where EnergyPlus does not find them. Only those of the Schedule:File objects were looked for.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from accim.energyplus import default_energyplus_folder, find_energyplus, path_from
from accim.run import results_size, run_ep
from accim.run._simulations import SimulationsFailed
from accim.sim import accis
from accim.sim import schedule_files as sf
from accim.sim.energyplus_api import runner
from accim.sim.energyplus_api.idf import EmsDefinition

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
UPDATER_26_2 = default_energyplus_folder('26.2') / 'PreProcess' / 'IDFVersionUpdater'
needs_energyplus = pytest.mark.skipif(
    find_energyplus('25.1', required=False) is None or not (SAMPLE_IDF.exists() and EPW.exists()),
    reason='needs EnergyPlus 25.1 and the sample files of the repository')


def _model(folder, **objects):
    """A model in a folder, with the objects of each type."""
    return SimpleNamespace(idfname=str(folder / 'model.idf'), idfobjects={
        object_type.replace('_', ':'): items for object_type, items in objects.items()})


def _table(name, path):
    return SimpleNamespace(Name=name, External_File_Name=path)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """The folder of a model, which is not the current one, with its files."""
    folder = tmp_path / 'models'
    (folder / 'data').mkdir(parents=True)
    for name in ('own.csv', 'data/own.csv'):
        (folder / name).write_text(name)
    monkeypatch.chdir(tmp_path)
    return folder


@pytest.mark.skipif(not UPDATER_26_2.is_dir(), reason='needs the IDDs of the versions of EnergyPlus 26.2')
def test_the_table_has_the_files_of_all_the_idds():
    # Each object ends with a ';', and its type is the first name that is not in a comment
    found = set()
    idds = [idd for idd in UPDATER_26_2.glob('V*-Energy+.idd')
            if int(re.match(r'V(\d+)', idd.name).group(1)) >= 9]
    for idd in [*idds, default_energyplus_folder('26.2') / 'Energy+.idd']:
        object_type = ''
        for line in idd.read_text(encoding='latin-1').splitlines():
            if re.match(r'[A-Za-z]', line):
                object_type = re.match(r'[^,;\\]+', line).group().strip()
            field = re.search(r'\\field (.*File Name)\s*$', line)
            if field:
                found.add((object_type, field.group(1).strip().replace(' ', '_')))
    assert len(idds) >= 16 and found == set(sf.FILE_FIELDS.items())


@pytest.mark.parametrize('object_type, field', sf.FILE_FIELDS.items())
def test_each_type_of_object_gets_the_absolute_paths(folder, object_type, field):
    paths = ['own.csv', 'data/own.csv', 'data\\own.csv', str(folder / 'own.csv'), 'other.csv']
    items = [SimpleNamespace(Name=f'Object {number}', **{field: path}) for number, path in enumerate(paths)]
    model = _model(folder, **{object_type: items})
    message = sf.missing_files_message(model)
    changed = sf.absolute_schedule_files(model)
    own, below = str(folder / 'own.csv'), str(folder / 'data' / 'own.csv')
    assert [getattr(item, field) for item in items] == [own, below, below, own, 'other.csv']
    # Those of the schedules keep their names
    before = '' if object_type == 'Schedule:File' else f'{object_type} '
    assert changed == {f'{before}Object 0': own, f'{before}Object 1': below, f'{before}Object 2': below}
    assert message == (f'These files of the model were not found: other.csv ({object_type} Object 4). The relative '
                       f'paths were looked for in {folder.parent} and in {folder}.')


def test_a_window_without_the_name_of_its_file(folder):
    # EnergyPlus reads this one
    window, schedule = SimpleNamespace(Name='Double', File_Name=''), SimpleNamespace(Name='S', File_Name='')
    model = _model(folder, Construction_WindowDataFile=[window], Schedule_File=[schedule])
    assert sf.absolute_schedule_files(model) == {} and window.File_Name == ''
    assert 'not found: Window5DataFile.dat (Construction:WindowDataFile Double).' in sf.missing_files_message(model)
    (folder / 'Window5DataFile.dat').write_text('')
    assert sf.missing_files_message(model) == ''
    path = str(folder / 'Window5DataFile.dat')
    assert sf.absolute_schedule_files(model) == {'Construction:WindowDataFile Double': path} == {
        'Construction:WindowDataFile Double': window.File_Name}


def test_the_copies_of_the_files_of_a_folder_with_a_comma(tmp_path, monkeypatch):
    folder = tmp_path / 'House 1, Seville'
    copies = folder / 'work'
    copies.mkdir(parents=True)
    for name in ('own.csv', 'unit.fmu'):
        (folder / name).write_text(name)
    monkeypatch.chdir(folder)

    def model():
        return _model(
            folder, Schedule_File=[SimpleNamespace(Name='S', File_Name='own.csv')],
            Table_Lookup=[_table('T', 'own.csv')],
            # The objects of a functional mock-up unit name it by its path
            ExternalInterface_FunctionalMockupUnitImport=[SimpleNamespace(FMU_File_Name='unit.fmu')],
            ExternalInterface_FunctionalMockupUnitImport_To_Schedule=[SimpleNamespace(FMU_File_Name='unit.fmu')])

    given = model()
    values, unit = os.path.join('..', 'file_0.csv'), os.path.join('..', 'file_1.fmu')
    assert sf.absolute_schedule_files(given, copies=copies, run_folder=copies / 'run') == {
        'S': values, 'Table:Lookup T': values, 'ExternalInterface:FunctionalMockupUnitImport': unit,
        'ExternalInterface:FunctionalMockupUnitImport:To:Schedule': unit}
    assert {path.name: path.read_text() for path in copies.iterdir()} == {'file_0.csv': 'own.csv',
                                                                         'file_1.fmu': 'unit.fmu'}
    given = model()
    del given.idfobjects['Schedule:File']
    with pytest.raises(ValueError, match='^A Table:Lookup object cannot read '):
        sf.absolute_schedule_files(given)


def test_the_files_of_the_folder_where_energyplus_runs(tmp_path, monkeypatch):
    # That of the studies is the current one, where EnergyPlus finds the files. No model can have the absolute paths of
    # these ones
    here, models = tmp_path / 'House 1, Seville', tmp_path / 'House 2, Seville'
    for path in (here / 'own.csv', models / 'other.csv'):
        path.parent.mkdir()
        path.write_text('')
    monkeypatch.chdir(here)
    own, other = (_model(models, Table_Lookup=[_table('T', path)]) for path in ('own.csv', 'other.csv'))
    assert sf.absolute_schedule_files(own, run_folder=here) == {}
    assert own.idfobjects['Table:Lookup'][0].External_File_Name == 'own.csv'
    for model, run_folder in ((own, None), (other, here)):
        with pytest.raises(ValueError, match='^A Table:Lookup object cannot read '):
            sf.absolute_schedule_files(model, run_folder=run_folder)


@pytest.mark.parametrize('encoding', ['cp1252', 'utf-8'])
def test_the_letters_of_the_files_of_the_folder_where_energyplus_runs(tmp_path, monkeypatch, encoding):
    # eppy reads those of an IDF file in UTF-8 as others, which went to the copy that besos simulates: on Windows,
    # EnergyPlus did not find the file, and it did if the study was called from another folder
    monkeypatch.setattr(sf, '_ENCODING_OF_PATHS', 'cp1252')
    here = tmp_path / 'House 1, Seville'
    (here / 'datos').mkdir(parents=True)
    (here / 'datos' / 'ocupación ñ.csv').write_text('')
    monkeypatch.chdir(here)
    path = 'datos/ocupación ñ.csv'
    model = _model(here, Table_Lookup=[_table('T', path.encode(encoding).decode('iso-8859-2'))])
    sf.absolute_schedule_files(model, run_folder=here)
    written = model.idfobjects['Table:Lookup'][0].External_File_Name.encode(accis.IDF_ENCODING)
    assert written.replace(b'\\', b'/') == path.encode('cp1252')


@pytest.mark.parametrize('encoding, letters', [('cp1252', 'ñ'), ('utf-8', 'ñ'), ('cp1254', 'ı ğ'), ('cp1250', 'ą')])
def test_the_paths_have_the_bytes_with_which_the_system_opens_them(tmp_path, monkeypatch, encoding, letters):
    # eppy saves the letters with those of Western Europe on Windows: on Linux and macOS, where they are in UTF-8, and
    # with another code page of Windows, EnergyPlus would not find the file, or eppy would not save the model
    monkeypatch.setattr(sf, '_ENCODING_OF_PATHS', encoding)
    folder = tmp_path / letters
    folder.mkdir()
    (folder / 'own.csv').write_text('')
    model = _model(folder, Table_Lookup=[_table('T', 'own.csv')])
    path = str(folder / 'own.csv')
    assert sf.absolute_schedule_files(model) == {'Table:Lookup T': path}
    text = model.idfobjects['Table:Lookup'][0].External_File_Name
    assert text.encode(accis.IDF_ENCODING) == path.encode(encoding)
    assert (text == path) == (encoding == 'cp1252')


def test_the_message_of_the_files_that_are_not_there(folder):
    absolute = str(folder / 'table.csv')
    tables = [_table(f'T{number}', 'table.csv') for number in range(7)] + [_table('Own', 'own.csv')]
    windows = [SimpleNamespace(Name='W', File_Name='Año.dat'.encode('utf-8').decode('iso-8859-2'))]
    message = sf.missing_files_message(_model(folder, Table_Lookup=tables, Construction_WindowDataFile=windows))
    assert message == (
        'These files of the model were not found: Año.dat (Construction:WindowDataFile W), table.csv (Table:Lookup '
        'T0, Table:Lookup T1, Table:Lookup T2, Table:Lookup T3, Table:Lookup T4 and 2 more). The relative paths were '
        f'looked for in {folder.parent} and in {folder}.')
    # Once for the same folder; and not for an absolute path
    assert sf.missing_files_message(_model(folder, Table_Lookup=tables), [folder, folder]).endswith(f' in {folder}.')
    assert sf.missing_files_message(_model(folder, Table_Lookup=[_table('T', absolute)])) == (
        f'These files of the model were not found: {absolute} (Table:Lookup T).')
    assert sf.missing_files_message(_model(folder, Table_Lookup=tables[-1:])) == ''
    assert sf.missing_files_message(SimpleNamespace()) == ''


# --- The modules of the Python plugins ------------------------------------------------------------

class _SearchPaths(SimpleNamespace):
    fieldnames = ['key', 'Name', *sf._SEARCHED_FOLDERS, *(f'Search_Path_{number}' for number in range(1, 11))]

    @property
    def fieldvalues(self):
        values = ['PythonPlugin:SearchPaths'] + [getattr(self, name, '') for name in self.fieldnames[1:]]
        while not values[-1]:
            values.pop()
        return values

    @property
    def paths(self):
        return self.fieldvalues[4:]


def _plugins(folder, current='Yes', of_the_idf='Yes', paths=None):
    """A model with Python plugins, and with a PythonPlugin:SearchPaths object if it has paths."""
    model = _model(folder, PythonPlugin_Instance=[SimpleNamespace(Python_Module_Name='own')])

    def newidfobject(object_type, **fields):
        model.idfobjects[object_type] = [_SearchPaths(**fields)]
        return model.idfobjects[object_type][0]

    model.newidfobject = newidfobject
    if paths is not None:
        newidfobject('PythonPlugin:SearchPaths', **dict(zip(sf._SEARCHED_FOLDERS, (current, of_the_idf))),
                     **{f'Search_Path_{number}': path for number, path in enumerate(paths, start=1)})
    return model


@pytest.mark.parametrize('current, of_the_idf, paths, searched', [
    ('Yes', 'Yes', None, ['{here}', '{folder}']),
    ('Yes', 'Yes', [], ['{here}', '{folder}']),
    ('No', '', ['C:/plugins'], ['{folder}', 'C:/plugins']),
    ('YES', 'NO', ['{here}'], ['{here}']),
    # From the current folder, as EnergyPlus
    ('No', 'No', ['models\\data', 'data'], [os.path.join('{folder}', 'data'), 'data']),
])
def test_the_folders_of_the_plugins(folder, current, of_the_idf, paths, searched):
    def given(texts):
        return [text.format(here=folder.parent, folder=folder) for text in texts]

    model = _plugins(folder, current, of_the_idf, None if paths is None else given(paths))
    changed = sf.absolute_schedule_files(model)
    [search] = model.idfobjects['PythonPlugin:SearchPaths']
    assert search.paths == given(searched)
    assert changed == ({} if paths == searched else {'PythonPlugin:SearchPaths': os.pathsep.join(given(searched))})
    assert sf.absolute_schedule_files(model) == {} and search.paths == given(searched)


def test_the_folders_of_the_plugins_that_cannot_be_in_a_field(tmp_path, monkeypatch):
    folder = tmp_path / 'House 1, Seville'
    (folder / 'plugins').mkdir(parents=True)
    monkeypatch.chdir(folder)
    model = _plugins(folder, paths=['plugins'])
    assert sf.absolute_schedule_files(model) == {}
    sf.absolute_schedule_files(model, copies=folder / 'work', run_folder=folder / 'work' / 'run')
    [search] = model.idfobjects['PythonPlugin:SearchPaths']
    above = os.path.join('..', '..')
    assert search.paths == [above, os.path.join(above, 'plugins')]
    # A model without plugins does not get them
    model = _model(folder)
    assert sf.absolute_schedule_files(model) == {} and not model.idfobjects


@pytest.mark.parametrize('version, encoding', [
    ('25.1', 'cp1252'), ('26.2', 'cp1252'), ('9.6', 'utf-8'), ('9.4.0.002', 'utf-8'),
    # Not measured: as it is in the model
    ('24.2', None)])
def test_the_letters_of_the_folders_of_the_plugins(tmp_path, monkeypatch, version, encoding):
    # run_ep() left them as they were, from another folder: EnergyPlus did not find the modules that it finds alone.
    # Those are the letters with which each version finds them on Windows
    if sys.platform != 'win32':
        encoding = 'utf-8'
    monkeypatch.setattr(sf, '_ENCODING_OF_PATHS', 'cp1252' if sys.platform == 'win32' else 'utf-8')
    folder = tmp_path / 'Año'
    (folder / 'módulos ñ').mkdir(parents=True)

    def paths_of(model, **folders):
        model.idfobjects['Version'] = [SimpleNamespace(Version_Identifier=version)]
        sf.absolute_schedule_files(model, **folders)
        [search] = model.idfobjects['PythonPlugin:SearchPaths']
        return [path.encode(accis.IDF_ENCODING) for path in search.paths]

    # In a folder of their own, in an IDF file in the code page of Windows
    monkeypatch.chdir(folder)
    written = 'módulos ñ'.encode('cp1252')
    model = _plugins(folder, 'No', 'No', [written.decode('iso-8859-2')])
    run_folder = folder / 'work' / 'run'
    path = path_from(folder / 'módulos ñ', run_folder, field=True)
    assert paths_of(model, copies=folder / 'work', run_folder=run_folder) == [
        written if encoding is None else path.encode(encoding)]
    # Beside the IDF, in a study called from another folder
    monkeypatch.chdir(tmp_path)
    assert paths_of(_plugins(folder), run_folder=tmp_path) == [
        os.fsencode(tmp_path), *([] if encoding is None else [str(folder).encode(encoding)])]


# --- The runners ----------------------------------------------------------------------------------

def test_the_error_of_the_backend_of_the_api_names_the_files(tmp_path, monkeypatch):
    class Runtime:
        def __getattr__(self, name):
            return lambda *args: 1

    (tmp_path / 'model.idf').write_text('Version, 25.1;\n')
    model = _model(tmp_path, Table_Lookup=[_table('Curve', 'curve.csv')])
    model.saveas = lambda path: Path(path).write_text('')
    api = SimpleNamespace(runtime=Runtime(), exchange=None, state_manager=Runtime())
    monkeypatch.setattr(accis, 'load_idf', lambda path, version=None: model)
    monkeypatch.setattr(runner, 'load_energyplus_api', lambda version: api)
    monkeypatch.setattr(runner, 'prepare_for_api', lambda model: EmsDefinition())
    monkeypatch.chdir(tmp_path)
    result = runner.run_simulation('model.idf', raise_errors=False)
    assert result.error == (f'EnergyPlus ended with exit code 1; see {tmp_path / "model.err"}. These files of the '
                            f'model were not found: curve.csv (Table:Lookup Curve). The relative paths were looked '
                            f'for in {tmp_path}.')


#: A table whose values are in a file, a window that is in another one (that which EnergyPlus reads if it has no name)
#: and a plugin, which writes in its output
_OBJECTS = """
Table:IndependentVariable, Load, Linear, Constant, 0, 2, 1, Dimensionless, data/curve.csv, 1, 2;
Table:IndependentVariableList, Loads, Load;
Table:Lookup, Curve, Loads, None, 1, 0, 2, Dimensionless, data/curve.csv, 2, 2;
Construction:WindowDataFile, DoubleClear, ;
"""
_PLUGIN = """
PythonPlugin:Instance, Own, No, own_plugin, Own;
PythonPlugin:SearchPaths, Paths, Yes, No, No, plugins;
"""


def _write_model(folder, text):
    """The sample model for 1 July, with an hourly output and with other objects, and their files."""
    path = folder / 'model.idf'
    shutil.copy(SAMPLE_IDF, path)
    model = accis.load_idf(path)
    period = model.idfobjects['RunPeriod'][0]
    period.Begin_Month, period.Begin_Day_of_Month, period.End_Month, period.End_Day_of_Month = 7, 1, 7, 1
    model.newidfobject('Output:Variable', Key_Value='*', Variable_Name='Zone Operative Temperature',
                       Reporting_Frequency='Hourly')
    with accis.units_from_table():
        model.save()
    with open(path, 'a', encoding='latin-1') as file:
        file.write(text)
    shutil.copy(EPW, folder / 'Seville.epw')
    (folder / 'data').mkdir()
    (folder / 'data' / 'curve.csv').write_text('load,value\n0,1\n1,1\n2,1\n')
    shutil.copy(find_energyplus('25.1') / 'DataSets' / 'Window5DataFile.dat', folder)
    (folder / 'plugins').mkdir()
    (folder / 'plugins' / 'own_plugin.py').write_text(
        'from pyenergyplus.plugin import EnergyPlusPlugin\n\n\nclass Own(EnergyPlusPlugin):\n'
        '    def on_begin_new_environment(self, state) -> int:\n        return 0\n')


@needs_energyplus
@pytest.mark.parametrize('backend', ['ems', 'api'])
def test_run_ep_simulates_a_model_with_files_of_relative_paths(tmp_path, monkeypatch, backend):
    # The backend of the API does not simulate the models with plugins
    _write_model(tmp_path, _OBJECTS + (_PLUGIN if backend == 'ems' else ''))
    monkeypatch.chdir(tmp_path)
    program = find_energyplus('25.1') / ('energyplus.exe' if sys.platform == 'win32' else 'energyplus')
    alone = subprocess.run([str(program), '-r', '-x', '-w', 'Seville.epw', '-d', 'alone', 'model.idf'],
                           capture_output=True, text=True, errors='replace')
    assert alone.returncode == 0, alone.stderr[-2000:]
    run_ep(only_accim_idfs=False, confirm=True, processes=1, backend=backend)
    assert Path('model[Seville.csv').read_bytes() == Path('alone', 'eplusout.csv').read_bytes()
    (tmp_path / 'data' / 'curve.csv').unlink()
    message = re.escape(f'not found: data/curve.csv (Table:Lookup Curve, Table:IndependentVariable Load). The '
                        f'relative paths were looked for in {tmp_path}.')
    if backend == 'ems':
        with pytest.raises(SimulationsFailed, match=message):
            run_ep(only_accim_idfs=False, confirm=True, processes=1, backend=backend)
    else:
        with pytest.warns(RuntimeWarning, match=message):
            run_ep(only_accim_idfs=False, confirm=True, processes=1, backend=backend)


@needs_energyplus
def test_the_copy_of_a_model_whose_size_is_measured(tmp_path):
    # Its path has an accent, and no Schedule:File object
    folder, work = tmp_path / 'models', tmp_path / 'work'
    for path in (folder, work):
        path.mkdir()
    _write_model(folder, _OBJECTS)
    shutil.move(folder / 'model.idf', folder / 'modèle.idf')
    copy = results_size._copy_model(str(folder / 'modèle.idf'), str(work / 'in.idf'), [os.getcwd(), str(folder)])
    text = Path(copy).read_text(encoding='latin-1')
    assert text.count(str(folder / 'data' / 'curve.csv')) == 2 and str(folder / 'Window5DataFile.dat') in text
