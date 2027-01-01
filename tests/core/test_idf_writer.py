"""How accim writes the models with eppy (the argument ``idf_writer``, since accim 1.2.0): eppy 0.6 writes the units of
each field in its comment, and takes some 0.4 s (0.8 s on Windows with Python 3.14) to write each Schedule:Compact
object, since it looks every field of its IDD object up to write one object; in the context
:func:`accim.sim.accis.units_from_table`, in which accim writes its models by default, eppy reads the units from a
table, and writes the same files in a fraction of the time (decided by the author on 2026-12-09).

The tests of the files run in new processes, with a version of eppy that writes the units (0.6.1 or later) and with
one that does not (0.5.69): that of this environment, and the one of the folder of the environment variable
``ACCIM_OTHER_EPPY``, if it is set (as ``pip install --target <folder> --no-deps eppy==0.6.7`` makes it). The others
do not depend on the version of eppy.
"""
import contextlib
import inspect
import json
import os
import shutil
import subprocess
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace

import pytest

from accim.sim import accis

from .test_comfort_hooks import EPW, SAMPLE_IDF, _model, needs_energyplus, needs_idd

REPO = Path(__file__).resolve().parents[2]


# The versions of eppy -----------------------------------------------------------------------------------------------

def _other_eppy():
    """The folder of the other version of eppy (``ACCIM_OTHER_EPPY``) and whether that eppy writes the units of the
    fields (it has ``getunits``); (None, None) without it."""
    folder = os.environ.get('ACCIM_OTHER_EPPY', '')
    if not os.path.isdir(os.path.join(folder, 'eppy')):
        return None, None
    paths = [folder] + ([os.environ['PYTHONPATH']] if os.environ.get('PYTHONPATH') else [])
    result = subprocess.run([sys.executable, '-c', 'import eppy.bunch_subclass as b; print(hasattr(b, "getunits"))'],
                            capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)))
    return folder, {'True': True, 'False': False}.get(result.stdout.strip())


def _eppy_folders():
    """Whether an eppy writes the units of the fields -> the folder to put first in the paths of the modules of a new
    process to import it ('' for the eppy of this environment)."""
    import eppy.bunch_subclass as bunch_subclass

    folders = {hasattr(bunch_subclass, 'getunits'): ''}
    other, writes_units = _other_eppy()
    if writes_units is not None:
        folders.setdefault(writes_units, other)
    return folders


EPPY = _eppy_folders()
needs_eppy_with_units = pytest.mark.skipif(
    True not in EPPY or not SAMPLE_IDF.exists(),
    reason='needs an eppy that writes the units of the fields (0.6.1 or later): that of this environment, or the one '
           'of the folder of the environment variable ACCIM_OTHER_EPPY')
needs_eppy_without_units = pytest.mark.skipif(
    False not in EPPY or not SAMPLE_IDF.exists(),
    reason='needs an eppy that does not write the units of the fields (0.5.69): that of this environment, or the one '
           'of the folder of the environment variable ACCIM_OTHER_EPPY')


def _run_script(script, writes_units, *arguments, timeout=1800):
    """Run a script in a new process whose eppy writes the units of the fields, or not."""
    paths = [EPPY[writes_units]] if EPPY[writes_units] else []
    paths += [str(REPO)] + ([os.environ['PYTHONPATH']] if os.environ.get('PYTHONPATH') else [])
    result = subprocess.run([sys.executable, '-c', script, *(str(argument) for argument in arguments)],
                            capture_output=True, text=True, timeout=timeout,
                            env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)))
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    return result.stdout


#: The sample model with the ACCIS, as the scripts below make it
_ACCIS_MODEL = """
import shutil
import sys
import time
import warnings
from pathlib import Path

import eppy.bunch_subclass as bunch_subclass

from accim.sim import accis
from accim.sim.accis import AddAccis, add_accis_to_idf, load_idf, units_from_table

folder, sample = Path(sys.argv[1]), sys.argv[2]
ARGUMENTS = dict(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['hourly'], keep_existing_outputs=False, setpoint_type='temperature',
                 verbose=False)
shutil.copy(sample, folder / 'model.idf')
idf = load_idf(folder / 'model.idf')
with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    add_accis_to_idf(idf, **ARGUMENTS)
"""

#: With an eppy that writes the units of the fields: the files written with the table and by eppy alone
_THE_SAME_FILES = _ACCIS_MODEL + """
eppy_getunits = bunch_subclass.getunits
assert len(idf.idfobjects['Schedule:Compact']) > 30

# eppy alone, outside the contexts of accim
start = time.perf_counter()
idf.saveas(str(folder / 'eppy.idf'))
eppy_time = time.perf_counter() - start
# With the table of the units of the fields: eppy asks it instead of its own function, only in the context
start = time.perf_counter()
with units_from_table():
    assert isinstance(bunch_subclass.getunits, accis._UnitsTable)
    assert bunch_subclass.getunits.eppy_getunits is eppy_getunits
    idf.saveas(str(folder / 'table.idf'))
table_time = time.perf_counter() - start
assert bunch_subclass.getunits is eppy_getunits
# The same file, byte by byte, with the units in the comments of the fields
written = (folder / 'eppy.idf').read_bytes()
assert (folder / 'table.idf').read_bytes() == written
assert b'{W}' in written and b'{m}' in written
# In a fraction of the time (34 s and 0.4 s, measured on 2026-12-09 with eppy 0.6.7, Python 3.14 and Windows)
assert eppy_time > 3 * table_time, (eppy_time, table_time)

# 'eppy' is eppy as it is, also inside a context of the table
with units_from_table('eppy'):
    assert bunch_subclass.getunits is eppy_getunits
with units_from_table():
    with units_from_table('eppy'):
        assert bunch_subclass.getunits is eppy_getunits
    assert isinstance(bunch_subclass.getunits, accis._UnitsTable)
assert bunch_subclass.getunits is eppy_getunits

# The table answers for all the fields of the IDD objects of the model: eppy's own function is not asked while the
# model is written, and it is asked for the fields that an IDD object has not (None, as eppy answers)
asked = []


def counting(bunch, fieldname):
    asked.append(fieldname)
    return eppy_getunits(bunch, fieldname)


bunch_subclass.getunits = counting
try:
    with units_from_table():
        idf.saveas(str(folder / 'counted.idf'))
        assert asked == []
        zone = idf.idfobjects['Zone'][0]
        assert zone.getunits('Not_A_Field') is None and asked == ['Not_A_Field']
        # The units of the fields of an object of each IDD object of the model: those that eppy gives
        units = set()
        for objects in idf.idfobjects.values():
            for bunch in objects[:1]:
                for fieldname in bunch.objls[:60]:
                    assert bunch.getunits(fieldname) == eppy_getunits(bunch, fieldname), (bunch.key, fieldname)
                    units.add(eppy_getunits(bunch, fieldname))
        assert {None, 'm', 'W'} <= units
    assert bunch_subclass.getunits is counting
finally:
    bunch_subclass.getunits = eppy_getunits
assert (folder / 'counted.idf').read_bytes() == written

# The output IDFs of AddAccis, with the table (the default) and with eppy as it is
import os
outputs = {}
for idf_writer in accis.IDF_WRITERS:
    (folder / idf_writer).mkdir()
    shutil.copy(sample, folder / idf_writer / 'TestModel.idf')
    os.chdir(folder / idf_writer)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        added = AddAccis(energyplus_version='auto', comfort_standard=[1], category=[3], comfort_mode=[3],
                         confirm=True, **ARGUMENTS, **({} if idf_writer == 'eppy_units_table'
                                                       else {'idf_writer': idf_writer}))
    assert added.arguments['idf_writer'] == idf_writer
    [path] = (folder / idf_writer).glob('TestModel[[]*.idf')
    outputs[idf_writer] = path.read_bytes()
    assert bunch_subclass.getunits is eppy_getunits
assert outputs['eppy_units_table'] == outputs['eppy'] and b'{W}' in outputs['eppy']
print('THE SAME FILES', len(written), round(eppy_time, 2), round(table_time, 2))
"""

#: With an eppy that does not write the units of the fields: nothing changes
_NOTHING_CHANGES = _ACCIS_MODEL + """
assert not hasattr(bunch_subclass, 'getunits')
before = dict(vars(bunch_subclass))


def unchanged():
    now = dict(vars(bunch_subclass))
    return now.keys() == before.keys() and all(now[name] is before[name] for name in before)


idf.saveas(str(folder / 'eppy.idf'))
written = (folder / 'eppy.idf').read_bytes()
assert b'!- Name' in written and b'{W}' not in written
for idf_writer in accis.IDF_WRITERS:
    with units_from_table(idf_writer):
        # eppy as it is, with the functions that it has
        assert unchanged() and accis.active_idf_writer() == idf_writer
        idf.saveas(str(folder / f'{idf_writer}.idf'))
    assert unchanged() and accis.active_idf_writer() == 'eppy_units_table'
    assert (folder / f'{idf_writer}.idf').read_bytes() == written
print('NOTHING CHANGES', len(written))
"""

#: A model with an object that has more values than fields in the IDD (``_long_object``), read once and written
_LONG_OBJECT = _ACCIS_MODEL + """
long = idf.getobject('Table:IndependentVariable', 'Long')
# eppy has given a name to all its values when it has read them, and the IDD ends before
assert len(long.obj) == len(long.objls) == 111 > len(long.objidd)
with units_from_table():
    idf.saveas(str(folder / 'written.idf'))
again = load_idf(folder / 'written.idf').getobject('Table:IndependentVariable', 'Long')
assert [str(value) for value in again.obj] == [str(value) for value in long.obj]
print('WRITTEN', len(again.obj))
"""


@needs_idd
@needs_eppy_with_units
def test_eppy_writes_the_same_files_with_the_table_of_the_units(tmp_path):
    # The files written with the table and by eppy alone, byte by byte (the answer of the author of 2026-12-09: "the
    # result should be the same"): the sample model with the ACCIS, and an output IDF of AddAccis
    assert 'THE SAME FILES' in _run_script(_THE_SAME_FILES, True, tmp_path, SAMPLE_IDF)


@needs_idd
@needs_eppy_without_units
def test_nothing_changes_with_an_eppy_that_writes_no_units(tmp_path):
    # eppy 0.5.69, the version of the environment of the author, has no getunits: the context replaces nothing, and
    # the files are those of eppy
    assert 'NOTHING CHANGES' in _run_script(_NOTHING_CHANGES, False, tmp_path, SAMPLE_IDF)


@needs_idd
@pytest.mark.parametrize('writes_units', [pytest.param(True, marks=needs_eppy_with_units),
                                          pytest.param(False, marks=needs_eppy_without_units)])
def test_an_object_with_more_values_than_fields_in_the_idd_is_written(tmp_path, writes_units):
    """eppy 0.6 stops with it ("list index out of range", without the name of the object): it looks for the units of
    all the values in the IDD, which ends before. A Table:Lookup of ``LookupTables.idf``, of the examples of EnergyPlus
    25.1, has 2,700 values. In a new process, since eppy knows those fields once it has read the model twice, as
    AddAccis does."""
    model = tmp_path / 'long.idf'
    values = ', '.join(str(value / 2) for value in range(100))
    model.write_text(SAMPLE_IDF.read_text(encoding='latin-1') + '\nTable:IndependentVariable, Long, Linear, Constant, '
                     f', , , Dimensionless, , , , {values};\n', encoding='latin-1')
    assert 'WRITTEN 111' in _run_script(_LONG_OBJECT, writes_units, tmp_path, model)


# The table ----------------------------------------------------------------------------------------------------------

def test_the_values_of_idf_writer():
    assert accis.IDF_WRITERS == ('eppy_units_table', 'eppy')
    for idf_writer in accis.IDF_WRITERS:
        assert accis.check_idf_writer(idf_writer) == idf_writer
    for value in ('besos', 'EPPY', '', None, 1, ['eppy']):
        with pytest.raises(ValueError,
                           match=r"is not a valid idf_writer\. Valid values: \['eppy_units_table', 'eppy'\]"):
            accis.check_idf_writer(value)
        with pytest.raises(ValueError, match='is not a valid idf_writer'):
            with accis.units_from_table(value):
                pytest.fail('the context of a value that is not valid')
    assert accis._ACTIVE_IDF_WRITERS == []


def test_the_units_of_the_fields_of_an_idd_object():
    # As eppy.bunch_subclass.getunits gives them: the units of the first field of each name (list.index), the first
    # of its units in the IDD, and None without them
    fields = ['key', 'Name', 'Thickness', 'Field_1', 'Thickness', 'Roughness']
    idd = [{'idfobj': ['Material']}, {'field': ['Name']}, {'field': ['Thickness'], 'units': ['m', 'ft']},
           {'units': []}, {'units': ['W']}, {}]
    assert accis._units_of_fields(fields, idd) == {'key': None, 'Name': None, 'Thickness': 'm', 'Field_1': None,
                                                   'Roughness': None}
    # The fields without an IDD (an object with more values than fields in the IDD) are not in the table
    assert accis._units_of_fields(fields, idd[:3]) == {'key': None, 'Name': None, 'Thickness': 'm'}
    assert accis._units_of_fields([], []) == {}


def test_the_table_answers_what_it_has_and_eppy_the_rest():
    asked = []

    def eppy_getunits(bunch, fieldname):
        asked.append(fieldname)
        return 'eppy'

    material_idd = [{}, {'units': ['m']}, {'units': ['W/m-K']}]
    zone_idd = [{}, {'units': ['deg']}]
    material = {'objls': ['key', 'Thickness', 'Conductivity'], 'objidd': material_idd}
    other_material = {'objls': ['key', 'Thickness', 'Conductivity'], 'objidd': material_idd}
    zone = {'objls': ['key', 'Direction_of_Relative_North'], 'objidd': zone_idd}
    getunits = accis._UnitsTable(eppy_getunits)
    assert getunits.eppy_getunits is eppy_getunits and getunits.tables == {}
    assert [getunits(material, name) for name in material['objls']] == [None, 'm', 'W/m-K']
    assert getunits(other_material, 'Conductivity') == 'W/m-K'
    assert getunits(zone, 'Direction_of_Relative_North') == 'deg'
    # A table for each IDD object (the objects of an IDD object have the same list), made once
    assert asked == [] and len(getunits.tables) == 2
    assert getunits.tables[id(material_idd)][0] is material_idd
    # What the table lacks: a field that the IDD object has not, or a name that is not text
    assert getunits(material, 'Not_A_Field') == 'eppy' and getunits(zone, ['Name']) == 'eppy'
    assert asked == ['Not_A_Field', ['Name']]
    # The table is that of the list of the object: another list (an IDD object that eppy has extended) has its own
    extended = {'objls': ['key', 'Thickness', 'Conductivity', 'Density'],
                'objidd': material_idd + [{'units': ['kg/m3']}]}
    assert getunits(extended, 'Density') == 'kg/m3' and len(getunits.tables) == 3


@pytest.fixture
def eppy_getunits(monkeypatch):
    """A ``getunits`` in ``eppy.bunch_subclass``, whatever the version of eppy is (eppy 0.5.69 has none), restored
    after the test."""
    import eppy.bunch_subclass as bunch_subclass

    def getunits(bunch, fieldname):
        return 'eppy'

    monkeypatch.setattr(bunch_subclass, 'getunits', getunits, raising=False)
    return getunits


def test_the_context_replaces_the_function_that_eppy_asks(eppy_getunits):
    import eppy.bunch_subclass as bunch_subclass

    bunch = {'objls': ['key', 'Thickness'], 'objidd': [{}, {'units': ['m']}]}
    assert accis.active_idf_writer() == 'eppy_units_table'
    with accis.units_from_table():
        table = bunch_subclass.getunits
        assert isinstance(table, accis._UnitsTable) and table.eppy_getunits is eppy_getunits
        assert table(bunch, 'Thickness') == 'm' and table(bunch, 'Other') == 'eppy'
        assert accis.active_idf_writer() == 'eppy_units_table'
        # 'eppy' inside it: eppy's own function, and the table again afterwards
        with accis.units_from_table('eppy'):
            assert bunch_subclass.getunits is eppy_getunits and accis.active_idf_writer() == 'eppy'
            # And a table inside it, whose tables are its own, with eppy's own function for the rest
            with accis.units_from_table('eppy_units_table'):
                inner = bunch_subclass.getunits
                assert isinstance(inner, accis._UnitsTable) and inner is not table
                assert inner.eppy_getunits is eppy_getunits and accis.active_idf_writer() == 'eppy_units_table'
            assert bunch_subclass.getunits is eppy_getunits and accis.active_idf_writer() == 'eppy'
        assert bunch_subclass.getunits is table
    assert bunch_subclass.getunits is eppy_getunits and accis._ACTIVE_IDF_WRITERS == []
    # 'eppy' alone changes nothing
    with accis.units_from_table('eppy'):
        assert bunch_subclass.getunits is eppy_getunits and accis.active_idf_writer() == 'eppy'
    # eppy's function comes back after an error too
    with pytest.raises(RuntimeError, match='while writing'):
        with accis.units_from_table():
            raise RuntimeError('while writing')
    assert bunch_subclass.getunits is eppy_getunits and accis._ACTIVE_IDF_WRITERS == []


def test_the_context_replaces_nothing_in_an_eppy_without_getunits(monkeypatch):
    # eppy 0.5.69 and earlier write no units: accim gives them no getunits
    import eppy.bunch_subclass as bunch_subclass

    monkeypatch.delattr(bunch_subclass, 'getunits', raising=False)
    for idf_writer in accis.IDF_WRITERS:
        with accis.units_from_table(idf_writer):
            assert not hasattr(bunch_subclass, 'getunits') and accis.active_idf_writer() == idf_writer
        assert not hasattr(bunch_subclass, 'getunits') and accis._ACTIVE_IDF_WRITERS == []


# The functions and classes that write models -------------------------------------------------------------------------

def test_the_default_of_the_functions_that_write_models():
    from accim.run import run_ep
    from accim.sim.chile_funcs import apply_heating_activation_time_sch
    from accim.sim.energyplus_api import run_simulation
    from accim.sim.schedule_files import absolute_schedule_files, relative_schedule_files
    from accim.utils.editing import modify_timesteps_path, set_occupancy_to_always_path, set_operative_temp_control
    from accim.utils.outputs import identify_variable_key_pattern, print_available_outputs_mod

    for function in (accis.AddAccis, accis.units_from_table, run_ep, run_simulation,
                     apply_heating_activation_time_sch, absolute_schedule_files, relative_schedule_files,
                     modify_timesteps_path, set_occupancy_to_always_path, set_operative_temp_control,
                     identify_variable_key_pattern, print_available_outputs_mod):
        assert inspect.signature(function).parameters['idf_writer'].default == 'eppy_units_table', function


@pytest.fixture
def written(monkeypatch):
    """The values of ``idf_writer`` of the contexts in which accim writes its models, in their order. The models are
    written with the table whatever the value is (with eppy 0.6, eppy as it is takes half a minute for each one)."""
    values = []
    units_from_table = accis.units_from_table

    @contextlib.contextmanager
    def recorded(idf_writer='eppy_units_table'):
        values.append(accis.check_idf_writer(idf_writer))
        with units_from_table():
            yield

    monkeypatch.setattr(accis, 'units_from_table', recorded)
    return values


ADD_ACCIS = dict(energyplus_version='auto', script_type='vrf_ac', output_type='standard',
                 supply_air_temp_input_method='temperature difference', output_frequencies=['hourly'],
                 keep_existing_outputs=False, setpoint_type='temperature', comfort_standard=[1], category=[3],
                 comfort_mode=[3], confirm=True, verbose=False)


@needs_idd
def test_addaccis_writes_its_output_idfs_in_the_context(tmp_path, monkeypatch, written):
    shutil.copy(SAMPLE_IDF, tmp_path / 'TestModel.idf')
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="'besos' is not a valid idf_writer"):
        accis.AddAccis(idf_writer='besos', **ADD_ACCIS)
    assert written == [] and list(tmp_path.glob('TestModel[[]*.idf')) == []
    for idf_writer, arguments in (('eppy_units_table', {}), ('eppy', {'idf_writer': 'eppy'})):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            added = accis.AddAccis(**ADD_ACCIS, **arguments)
        # The text of the model with the ACCIS, and its output IDF
        assert written == [idf_writer] * 2 and added.arguments['idf_writer'] == idf_writer
        assert len(list(tmp_path.glob('TestModel[[]*.idf'))) == 1
        written.clear()


@pytest.fixture
def run_folder(tmp_path, monkeypatch):
    (tmp_path / 'model[CS_INT EN16798[NS_X.idf').write_text('Version, 25.1;\n')
    (tmp_path / 'Seville.epw').write_text('')
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_run_ep_writes_the_copies_in_the_context(run_folder, monkeypatch):
    from accim.run import run

    ran = []

    class FakeIDF:
        def __init__(self, idf):
            self.idfname = idf
            self.idfobjects = {'version': [SimpleNamespace(Version_Identifier='25.1')]}

        def saveas(self, path):
            ran.append((kinds[-1], accis.active_idf_writer()))
            Path(path).write_text('Version, 25.1;\n')

    kinds = []

    def run_all(simulations, total, processes):
        kinds.append('pool' if processes else 'current')
        assert [simulation.error for simulation in simulations] == [None] * total

    monkeypatch.setattr(run, 'run_all', run_all)
    monkeypatch.setattr(run, 'IDF', FakeIDF)
    monkeypatch.setattr(run, 'find_energyplus', lambda version: run_folder)
    monkeypatch.setattr(run, 'get_iddfile_from_idfs', lambda names: None)
    monkeypatch.setattr('accim.sim.schedule_files.absolute_schedule_files', lambda model, **kwargs: {})
    # The copies are written in this process, with threads that run EnergyPlus or without them
    run.run_ep(only_accim_idfs=True, confirm=True, processes=2, energyplus_version='auto')
    run.run_ep(only_accim_idfs=True, confirm=True, processes=0, energyplus_version='auto', idf_writer='eppy')
    run.run_ep(only_accim_idfs=True, confirm=True, processes=2, energyplus_version='auto', idf_writer='eppy')
    assert ran == [('pool', 'eppy_units_table'), ('current', 'eppy'), ('pool', 'eppy')]
    assert accis.active_idf_writer() == 'eppy_units_table'
    for backend in ('ems', 'api'):
        with pytest.raises(ValueError, match="'table' is not a valid idf_writer"):
            run.run_ep(only_accim_idfs=True, confirm=True, energyplus_version='auto', backend=backend,
                       idf_writer='table')
    assert len(ran) == 3


def test_run_ep_gives_the_idf_writer_to_the_processes_of_the_api_backend(run_folder, monkeypatch):
    import accim.sim.energyplus_api as energyplus_api
    from accim.run import run

    calls = []
    monkeypatch.setattr(energyplus_api, 'run_simulations',
                        lambda jobs, processes=2, **kwargs: calls.append(kwargs) or [])

    def hook(controller, calling_point):
        return None

    # The default is that of run_simulation: only another one is given to the processes
    run.run_ep(only_accim_idfs=True, confirm=True, backend='api')
    run.run_ep(only_accim_idfs=True, confirm=True, backend='api', idf_writer='eppy')
    run.run_ep(only_accim_idfs=True, confirm=True, backend='api', idf_writer='eppy', hooks=[hook])
    assert calls == [{}, {'idf_writer': 'eppy'},
                     {'idf_writer': 'eppy', 'before_programs': [], 'after_programs': [hook]}]


def test_run_simulations_gives_the_idf_writer_to_each_simulation(tmp_path, monkeypatch):
    from accim.sim.energyplus_api import runner

    calls = []

    def run_simulation(idf, epw, **kwargs):
        calls.append(kwargs)
        return runner.SimulationResult(idf, epw, str(tmp_path), 'run', 0)

    monkeypatch.setattr(runner, 'run_simulation', run_simulation)
    (tmp_path / 'model.idf').write_text('Version, 25.1;\n')
    runner.run_simulations([(tmp_path / 'model.idf', None),
                            (tmp_path / 'model.idf', None, {'idf_writer': 'eppy', 'output_prefix': 'eppy'})],
                           processes=0)
    runner.run_simulations([(tmp_path / 'model.idf', None)], processes=0, idf_writer='eppy')
    assert [call.get('idf_writer') for call in calls] == [None, 'eppy', 'eppy']
    # Before the model is read, and before the library of the API of EnergyPlus is loaded
    monkeypatch.undo()
    with pytest.raises(ValueError, match="'besos' is not a valid idf_writer"):
        runner.run_simulation(tmp_path / 'model.idf', idf_writer='besos')


#: run_simulation, in a new process (the library of the API of EnergyPlus must stay out of that of the tests: see
#: tests/core/test_numbers_as_text.py), with the values of idf_writer of the contexts in which it writes
_RUN_SIMULATION = """
import contextlib
import sys

from accim.sim import accis
from accim.sim.energyplus_api import run_simulation

values, units_from_table = [], accis.units_from_table


@contextlib.contextmanager
def recorded(idf_writer='eppy_units_table'):
    values.append(idf_writer)
    with units_from_table():
        yield


accis.units_from_table = recorded
for idf_writer in ({}, {'idf_writer': 'eppy'}):
    result = run_simulation(sys.argv[1], sys.argv[2], output_directory=sys.argv[3], output_prefix='run',
                            design_day=True, **idf_writer)
    assert result.success, result.error
assert values == ['eppy_units_table', 'eppy'], values
print('WRITTEN IN THE CONTEXT')
"""


@needs_energyplus
def test_run_simulation_writes_its_copy_in_the_context(tmp_path):
    model = _model(tmp_path)
    with accis.units_from_table():
        model.save()
    assert 'WRITTEN IN THE CONTEXT' in _run_script(_RUN_SIMULATION, next(iter(EPPY)), tmp_path / 'model.idf', EPW,
                                                   tmp_path / 'out')


def test_the_new_process_of_a_simulation_with_the_kept_hook_gets_the_idf_writer(tmp_path, monkeypatch):
    from accim.sim.energyplus_api import model_hooks

    assert 'idf_writer' in model_hooks._RUN_ARGUMENTS
    commands = []

    def run(command, **kwargs):
        commands.append(json.loads(command[-1]))
        return subprocess.CompletedProcess(command, 0, stdout='', stderr='')

    monkeypatch.setattr(model_hooks, 'run_program', run)
    model = tmp_path / 'model.idf'
    model_hooks.run_kept_hook_simulation(model, raise_errors=False)
    model_hooks.run_kept_hook_simulation(model, raise_errors=False, idf_writer='eppy')
    assert [command.get('idf_writer') for command in commands] == [None, 'eppy']
    # Checked before the new process is started
    with pytest.raises(ValueError, match="'besos' is not a valid idf_writer"):
        model_hooks.run_kept_hook_simulation(model, idf_writer='besos')
    assert len(commands) == 2
    # The new process gives it to run_simulation, and so does the simulation in this process
    monkeypatch.undo()
    calls = []

    def run_simulation(idf, epw, **kwargs):
        calls.append(kwargs)
        return model_hooks.SimulationResult(str(idf), epw, str(tmp_path), 'run', 0)

    monkeypatch.setattr('accim.sim.energyplus_api.runner.run_simulation', run_simulation)
    assert model_hooks.main([json.dumps({'idf': str(model), 'epw': None, 'idf_writer': 'eppy'})]) == 0
    model_hooks.run_kept_hook_simulation(model, new_process=False, idf_writer='eppy')
    model_hooks.run_kept_hook_simulation(model, new_process=False)
    assert [call.get('idf_writer') for call in calls] == ['eppy', 'eppy', None]


@needs_idd
def test_the_functions_that_save_a_model_write_it_in_the_context(tmp_path, written):
    from accim.sim.chile_funcs import apply_heating_activation_time_sch
    from accim.sim.schedule_files import absolute_schedule_files, relative_schedule_files
    from accim.utils.editing import modify_timesteps_path, set_occupancy_to_always_path, set_operative_temp_control

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    path = str(tmp_path / 'model.idf')
    (tmp_path / 'schedule.csv').write_text('1\n' * 8760)

    def schedule_file(file_name):
        # A model with a Schedule:File object, whose path those functions change
        idf = accis.load_idf(path)
        for schedule in list(idf.idfobjects['Schedule:File']):
            idf.removeidfobject(schedule)
        idf.newidfobject('Schedule:File', Name='From a file', Schedule_Type_Limits_Name='Fraction',
                         File_Name=file_name, Column_Number=1, Rows_to_Skip_at_Top=0, Number_of_Hours_of_Data=8760)
        with accis.units_from_table():
            idf.save()

    calls = [
        (lambda **kwargs: modify_timesteps_path(path, 4, **kwargs), None),
        (lambda **kwargs: set_occupancy_to_always_path(path, **kwargs), None),
        (lambda **kwargs: set_operative_temp_control(idf_path=path, **kwargs), None),
        (lambda **kwargs: apply_heating_activation_time_sch(path, **kwargs), None),
        (lambda **kwargs: absolute_schedule_files(path, **kwargs), 'schedule.csv'),
        (lambda **kwargs: relative_schedule_files(path, **kwargs), str(tmp_path / 'schedule.csv')),
    ]
    for idf_writer, arguments in (('eppy_units_table', {}), ('eppy', {'idf_writer': 'eppy'})):
        for function, file_name in calls:
            if file_name is not None:
                schedule_file(file_name)
            (tmp_path / 'model_heat_act_time_added.idf').unlink(missing_ok=True)
            written.clear()
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                function(**arguments)
            assert written == [idf_writer], (function, written)
    # The models that are not read from a file are not saved
    written.clear()
    idf = accis.load_idf(path)
    assert set_operative_temp_control(idf_object=idf) is idf and relative_schedule_files(idf) == {}
    assert written == []
    with pytest.raises(ValueError, match="'besos' is not a valid idf_writer"):
        apply_heating_activation_time_sch(path, idf_writer='besos')


def test_the_task_of_the_apmv_setpoints_of_the_gui_writes_in_the_context(tmp_path, monkeypatch, written):
    from accim.gui import tasks
    from accim.sim import apmv

    saved = []
    building = SimpleNamespace(saveas=lambda path: saved.append((path, list(written))))
    monkeypatch.setattr(accis, 'load_idf', lambda idf, version: building)
    monkeypatch.setattr(apmv, 'apply_apmv_setpoints', lambda b, **kwargs: None)
    arguments = dict(index='apmv', idf='model.idf', energyplus_version='auto', always_occupied=False,
                     add_vrf_system=False, pmv_inputs={}, apmv={}, output_idf='model_aPMV.idf')
    assert tasks.apply_apmv(arguments) == 'model_aPMV.idf'
    # The interface writes with the default of accim
    assert saved == [('model_aPMV.idf', ['eppy_units_table'])]


# The objects that the output IDFs share (finding PERF-03 of the review of 2026-12-22) ----------------------------------

def test_the_texts_kept_are_those_that_eppy_writes():
    from eppy.bunch_subclass import EpBunch

    from accim.sim.accis import _texts_kept

    names = ['key', 'Name', 'Value']
    idd = [{'idfobj': 'Test'}, {'field': ['Name']}, {'field': ['Value'], 'units': ['C']}]
    objects = [EpBunch(['TEST', 'a', value], names, idd) for value in (1, 1.0, '1', '1.0', 1.5, 'x', '')]
    expected = [repr(obj) for obj in objects]
    write = EpBunch.__repr__
    texts = {}
    for _ in range(2):
        with _texts_kept(texts):
            assert [repr(obj) for obj in objects] == expected
    assert len(texts) == 7
    # A value that changes is written again
    objects[0].obj[2] = 7
    with _texts_kept(texts):
        assert '    7;' in repr(objects[0])
    assert EpBunch.__repr__ is write
