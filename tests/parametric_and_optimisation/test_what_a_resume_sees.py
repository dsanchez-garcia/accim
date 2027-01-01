"""What a resume sees of a study: the functions and the classes of the user with what they use, the files that its
models and its plan name, and what it does with the results of a checkpoint that are not of the run.

Until 2026-12-31, a resume did not see these changes and gave the results of before, or saw a change where there was
none and simulated everything again. The simulations have made-up results instead of those of EnergyPlus.
"""
import builtins
import functools
import importlib
import json
import logging
import operator
import os
import subprocess
import sys
import types
import warnings
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from accim.parametric_and_optimisation import checkpoints
from accim.parametric_and_optimisation.checkpoints import _reader_signature, _value_signature
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation, SimulationBase

# After accim, which makes besos importable in the recent versions of Python
from besos.objectives import MeterReader
from besos.parameters import CategoryParameter, GenericSelector, Parameter, RangeParameter

from .test_output_readers_of_several_idfs import (  # noqa: F401 (study is a fixture)
    ELECTRICITY, GAS, _Model, _results, _set_problem, study,
)


def _signature(value):
    return json.dumps(_value_signature(value), sort_keys=True)


def _module(text, name='of_the_user'):
    """A module of the user with this code, as another session would import it."""
    module = types.ModuleType(name)
    exec(compile(text, f'{name}.py', 'exec'), module.__dict__)
    return module


# --------------------------------------------------------------------------------- the functions and what they use

class _WithSlots:
    __slots__ = ('p',)

    def __init__(self, p):
        self.p = p


class _Percentile:
    def __init__(self, p):
        self.p = p

    def __call__(self, result):
        return result.data['Value'].quantile(self.p)


@pytest.mark.parametrize('make, one, other', [
    (functools.partial(getattr, np), 'max', 'min'),
    (functools.partial(getattr, np), 'add', 'maximum'),
    (lambda name: getattr(np, name).reduce, 'maximum', 'minimum'),
    (functools.partial(getattr, builtins), 'max', 'min'),
    (functools.partial(getattr, pd.Series), 'max', 'min'),
    (lambda q: functools.partial(np.percentile, q=q), 95, 99),
    (operator.methodcaller, 'max', 'min'),
    (operator.itemgetter, 0, 1),
    (operator.attrgetter, 'data', 'other'),
    (_WithSlots, 1, 2),
    (_Percentile, 0.9, 0.95),
    (lambda p: _Percentile(p).__call__, 0.9, 0.95),
    (lambda value: {'a': value}.get, 1, 2),
    (lambda factor: np.vectorize(lambda value: factor * value), 1, 2),
    (lambda factor: functools.lru_cache(lambda value: factor * value), 1, 2),
    (np.arange, 3, 4),
    (lambda row: pd.DataFrame({'price': [0.1, 0.2]}, index=[0, row]), 1, 2),
    (lambda row: pd.Series([0.1, 0.2], index=[0, row]), 1, 2),
    (np.random.default_rng, 1, 2),
    (lambda value: value, 1, True),
])
def test_two_values_that_are_not_the_same(make, one, other):
    signature = _signature(make(one))
    assert signature == _signature(make(one)) != _signature(make(other))
    assert '0x' not in signature


CLASS = '''
class Scale:
    factor = 2
    def scaled(self, value):
        return value + 3
    @staticmethod
    def fixed(value):
        return value + 4
    @classmethod
    def of_class(cls, value):
        return value + 5
    @property
    def double(self):
        return 6
    def __call__(self, value):
        return value + 7
of_an_object = Scale()
def of_a_class(result):
    return Scale().scaled(result)
'''


@pytest.mark.parametrize('name', ['of_an_object', 'of_a_class'])
def test_a_class_of_the_user_is_its_code(name):
    signature = _signature(getattr(_module(CLASS), name))
    assert signature == _signature(getattr(_module(CLASS), name))
    for value in range(2, 8):
        changed = CLASS.replace(f' {value}\n', f' {value + 10}\n')
        assert changed != CLASS and _signature(getattr(_module(changed), name)) != signature, value


TOOLS = '''
LIMIT = 25
def inner(value):
    return value * 2
def peak(value):
    return inner(value) > LIMIT
def not_used(value):
    return value * 3
'''
#: What a session that imports the module and calls the function of the study does
NAMES = [f'v{number}' for number in range(300)]


def _function_of_a_package(folder, monkeypatch, imports, call, tools, inside):
    """The function of a study in a package of the user whose module ``tools`` has this code, in a new session."""
    monkeypatch.syspath_prepend(str(folder))
    monkeypatch.setattr(sys, 'dont_write_bytecode', True)
    for name in [name for name in sys.modules if name.split('.')[0] == 'package_of_the_user']:
        monkeypatch.delitem(sys.modules, name)
    (folder / 'package_of_the_user').mkdir(exist_ok=True)
    (folder / 'package_of_the_user' / '__init__.py').write_text('')
    (folder / 'package_of_the_user' / 'tools.py').write_text(tools)
    # (with so many names, the instructions of the import have more than one byte for theirs)
    names = ''.join(f'{name} = 0\n' for name in NAMES) if inside else ''
    lines = [f'({", ".join(NAMES)})', imports, f'return {call}(result)'] if inside else [f'return {call}(result)']
    (folder / 'package_of_the_user' / 'study.py').write_text(
        f"{names if inside else imports}\ndef reduce(result):\n    " + '\n    '.join(lines) + '\n')
    importlib.invalidate_caches()
    return importlib.import_module('package_of_the_user.study').reduce


@pytest.mark.parametrize('inside', [False, True])
@pytest.mark.parametrize('imports, call', [
    ('import package_of_the_user.tools', 'package_of_the_user.tools.peak'),
    ('import package_of_the_user.tools as tools', 'tools.peak'),
    ('from package_of_the_user import tools', 'tools.peak'),
    ('from package_of_the_user.tools import peak', 'peak'),
    ('from . import tools', 'tools.peak'),
    ('from .tools import peak', 'peak'),
])
def test_the_modules_of_the_user_are_followed(tmp_path, monkeypatch, imports, call, inside):
    """The user guide says to put the functions in a module: a change in what they call there was not seen."""
    of_session = functools.partial(_function_of_a_package, tmp_path, monkeypatch, imports, call, inside=inside)
    function = of_session(TOOLS)
    signature = _signature(function)
    assert function(20) is True and _signature(function) == signature == _signature(of_session(TOOLS))
    for (old, new, is_seen) in (('value * 2', 'value * 4', True), ('LIMIT = 25', 'LIMIT = 26', True),
                                ('value * 3', 'value * 5', False)):
        assert (_signature(of_session(TOOLS.replace(old, new))) != signature) is is_seen, new


def test_a_function_that_calls_another_one_many_times_over():
    """The functions were followed ten values deep, those of their calls among them."""
    text = 'def f0(value):\n    return value * 2\n' + ''.join(
        f'def f{number}(value):\n    return f{number - 1}(value)\n' for number in range(1, 12))
    assert _signature(_module(text).f11) != _signature(_module(text.replace('* 2', '* 3')).f11)


@pytest.mark.skipif(sys.version_info < (3, 11), reason='it is in the instructions of the function')
def test_what_a_try_has_inside():
    first, second = (_module(f'def reduce(result):\n{lines}    except ValueError: return 0\n    return 1\n').reduce
                     for lines in ('    try: one(result); two(result)\n', '    one(result)\n    try: two(result)\n'))
    assert first.__code__.co_code == second.__code__.co_code
    assert _signature(first) != _signature(second)


# --------------------------------------------------------------------------------- what is the same

def test_the_variables_with_the_name_of_an_attribute():
    """``result.data`` is not the variable ``data`` of a notebook, whose change simulated everything again."""
    module = _module("data = 1\ndef reduce(result):\n    return result.data['Value'].sum()\n")
    signature = _signature(module.reduce)
    module.data = pd.DataFrame({'a': [1, 2]})
    assert _signature(module.reduce) == signature


def test_a_function_is_the_same_after_it_is_used():
    module = _module("import re\nimport logging\nfrom re import search\nlog = logging.getLogger('of_the_user')\n"
                     "def with_a_logger(result):\n    log.info('%s', result)\n    return result\n"
                     "def with_the_library(result):\n    return search('a', str(result)) is None\n"
                     "def with_the_study(result):\n    return result / sim.floor_area\n")
    module.sim = ParametricSimulation(buildings=None, epws=['A.epw'], parameters_type=None, bypass_add_accis=True)
    module.sim.floor_area = 50.0
    functions = [module.with_a_logger, module.with_the_library, module.with_the_study]
    signatures = [_signature(function) for function in functions]
    for _ in range(3000):  # (Python changes the instructions of the functions that are used often)
        for function in functions:
            function(1.0)
    # What a run leaves in the study, and what logging leaves in its loggers
    module.sim.idf_backup_path = ['a_20261231.idf']
    module.log.isEnabledFor(logging.INFO)
    assert [_signature(function) for function in functions] == signatures
    module.sim.floor_area = 60.0
    assert [_signature(function) != signature for (function, signature) in zip(functions, signatures)] == [
        False, False, True]


def test_the_functions_of_the_installed_packages_are_their_names_and_their_version():
    """Their code was followed too: 14 s for each 1,000 rows of a plan with scipy.stats.trim_mean."""
    assert _value_signature(np.median) != _value_signature(np.mean)
    (name, digest) = _value_signature(json.dumps).split()
    assert name == 'json:dumps' and digest == SimulationBase._content_digest(json.__file__)
    assert _value_signature(pd.concat) == f'{pd.concat.__module__}:concat'


def test_a_function_that_numba_compiles():
    """pythermalcomfort, which accim uses, needs numba. After its first use, the function was another one."""
    pytest.importorskip('numba')
    text = 'import numba\n@numba.njit\ndef reduce(value):\n    return value * 2\n'
    function = _module(text).reduce
    signature = _signature(function)
    assert function(2.0) == 4.0 and _signature(function) == signature
    assert _signature(_module(text.replace('* 2', '* 3')).reduce) != signature


def test_what_cannot_be_looked_into_does_not_stop_the_study():
    class Broken:
        __slots__ = ()

        def __repr__(self):
            raise RuntimeError('there is nothing to see')

    with pytest.warns(UserWarning, match='cannot look into .*Broken .RuntimeError.'):
        assert _value_signature([Broken()]) == [f'{__name__}:{Broken.__qualname__}']


SESSION = '''
import functools, json, operator, sys
import numpy as np
sys.path.insert(0, sys.argv[1])
import study_of_the_user as user
from accim.parametric_and_optimisation.checkpoints import _value_signature
print('SIGNATURE', json.dumps([_value_signature(value) for value in user.VALUES], sort_keys=True))
'''


def test_the_signature_is_the_same_in_another_session(tmp_path, monkeypatch):
    """With another PYTHONHASHSEED: the sets give their values in another order."""
    (tmp_path / 'study_of_the_user.py').write_text(
        "import functools, operator\nimport numpy as np\nZONES = {'Living', 'Bedroom', 'Kitchen', ('Bath', 1)}\n"
        + CLASS + TOOLS +
        "def of_zones(result):\n"
        "    from operator import mul\n"
        "    return [mul(peak(zone), LIMIT) for zone in result if zone in ZONES or zone in {'a', 'b', 'c', 25}]\n"
        "VALUES = [of_zones, of_an_object, of_a_class, functools.partial(np.percentile, q=95), np.maximum.reduce,\n"
        "          operator.methodcaller('max'), lambda result: of_zones(result), {str: of_zones, 'zones': ZONES}]\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    signatures = []
    for seed in ('1', '2'):
        environment = {**os.environ, 'PYTHONHASHSEED': seed}
        session = subprocess.run([sys.executable, '-c', SESSION, str(tmp_path)], env=environment, text=True,
                                 capture_output=True, timeout=300, cwd=Path(checkpoints.__file__).parents[2])
        assert session.returncode == 0, session.stderr
        signatures += [line for line in session.stdout.splitlines() if line.startswith('SIGNATURE')]
    assert len(signatures) == 2 and signatures[0] == signatures[1] and '0x' not in signatures[0]


# --------------------------------------------------------------------------------- the readers of the user

READER = '''
from besos.objectives import MeterReader
class Times(MeterReader):
    factor = 2
    limits = [3]
    @staticmethod
    def fixed(value):
        return value * 4
    def __call__(self, results):
        return self.fixed(super().__call__(results)) * self.factor
'''


def test_a_reader_of_the_user_is_all_the_code_of_its_class():
    def signature(text, **kwargs):
        reader = _module(text).Times(ELECTRICITY, name='energy', **kwargs)
        return json.dumps(_reader_signature(reader), sort_keys=True)

    assert signature(READER) == signature(READER)
    for old, new in (('factor = 2', 'factor = 5'), ('[3]', '[5]'), ('value * 4', 'value * 5')):
        assert old in READER and signature(READER.replace(old, new)) != signature(READER), new
    functions = [operator.methodcaller(name) for name in ('max', 'max', 'min')]
    signatures = [signature(READER, func=function) for function in functions]
    assert signatures[0] == signatures[1] != signatures[2]


# --------------------------------------------------------------------------------- the models of the session

class _ModelOfIdf(_Model):
    """A model whose copies have its objects, as those of an IDF."""

    def savecopy(self, path):
        Path(path).write_text(json.dumps([self.idfname, self]), encoding='utf-8')


class OfModel(MeterReader):
    """A reader of the user that keeps something of the model with which it is set up."""

    def setup(self, building):
        super().setup(building)
        self.kept = Path(building.idfname).stem

    def __call__(self, results):
        return super().__call__(results) * len(self.kept)


@pytest.fixture
def session(study, tmp_path, monkeypatch):  # noqa: F811
    """A study of the model b, which has none of the outputs of its problem; its simulations give those that their model
    has, and a parameter prepares the model when it is set up."""
    def simulate(building, **kwargs):
        made.simulated += 1
        names = {output['key_name'] for output in building['Output:Meter'].values()}
        assert building['ready'] is True
        return {output: values for (output, values) in _results('b').items() if output[0] in names}

    def read(path):
        (name, objects) = json.loads(Path(path).read_text(encoding='utf-8'))
        model = _ModelOfIdf(name)
        model.update(objects)
        return model

    monkeypatch.setattr('accim.utils.get_building', read)
    monkeypatch.setattr('besos.evaluator.eplus.run_building', simulate)

    def made(study_class):
        sim = study('b', study_class=study_class)
        sim.building = _ModelOfIdf('b.idf')
        sim.buildings = [sim.building]
        sim.parameters_list = [Parameter(
            selector=GenericSelector(set=lambda building, value: None,
                                     setup=lambda building: building.update(ready=True)),
            value_descriptors=[RangeParameter(name='x', min_val=0, max_val=1)])]
        sim.sim_outputs = [OfModel(ELECTRICITY, name='electricity', frequency='Hourly')]
        _set_problem(sim, add_outputs=[OfModel(GAS, name='shown', frequency='Hourly')], **(
            dict(constraints=[GAS], constraint_bounds=['<=100']) if study_class is OptimisationSimulation else {}))
        return sim

    made.simulated = 0
    return made


def _messages(function, **kwargs):
    with warnings.catch_warnings(record=True) as told:
        warnings.simplefilter('always')
        results = function(**kwargs)
    return results, [str(warning.message) for warning in told if 'checkpoint' in str(warning.message).lower()]


def test_an_optimisation_resumed_in_its_session_has_the_same_models(session, tmp_path):
    """besos adds to the model of its evaluator the outputs that it lacks, those of a constraint for instance, and the
    parameters can change it: with the models of the session, the same call run again took them for others, and
    optimised all its cases again. The readers that keep something of their model were others too."""
    sim = session(OptimisationSimulation)
    arguments = dict(out_dir=str(tmp_path / 'out'), evaluations=2, population_size=2, processes=1, show_progress=False,
                     keep_sim_files='none', checkpoint_every_case=True)
    (results, _) = _messages(sim.run_optimisation, **arguments)
    assert [set(results[name]) for name in ('electricity', GAS, 'shown')] == [{7.0}, {11.0}, {11.0}]
    assert session.simulated == len(results) > 0 and sim.building == _Model('b.idf')
    assert not hasattr(sim.sim_outputs[0], 'kept')

    sims = session.simulated
    for resumed in (sim, session(OptimisationSimulation)):
        (again, messages) = _messages(resumed.run_optimisation, resume_from_checkpoint=True, **arguments)
        assert messages == [] and session.simulated == sims
        assert again['electricity'].tolist() == results['electricity'].tolist()

    # Nor does the analysis of the robustness of its solutions change them (it stopped after all the simulations if the
    # problem had constraints, whose columns had a number for a name)
    robustness = sim.run_robustness_analysis(
        results, [str(tmp_path / 'Seville.epw')], out_dir=str(tmp_path / 'robustness'))
    assert robustness[['electricity', GAS]].to_numpy().tolist() == [[7.0, 11.0]] * len(results)
    assert sim.building == _Model('b.idf')


def test_the_outputs_of_a_parametric_study_that_are_only_shown_and_its_model_lacks(session, tmp_path):
    """besos only adds to the model those of the objectives: all the simulations failed with the others."""
    sim = session(ParametricSimulation)
    plan = pd.DataFrame({'x': [0.25, 0.5]})
    for resume in (False, True):
        results = sim.run_parametric_simulation(df=plan, out_dir=str(tmp_path / 'out'), processes=1,
                                                checkpoint_every_batch=True, resume_from_checkpoint=resume)
        assert results[['electricity', 'shown']].to_numpy().tolist() == [[7.0, 11.0]] * 2
        assert session.simulated == 2


# --------------------------------------------------------------------------------- the results that are not of the run

def total(result):
    return result.data['Value'].sum()


def twice(result):
    return 2 * result.data['Value'].sum()


@pytest.fixture
def run(study, tmp_path, monkeypatch):  # noqa: F811
    """Runs a study of the model b with its checkpoint, and gives how many simulations it makes and its results."""
    simulations = []

    def _simulate(building, **kwargs):
        simulations.append(building.idfname)
        return _results('b')

    monkeypatch.setattr('besos.evaluator.eplus.run_building', _simulate)
    for name in ('A', 'B', 'C'):
        (tmp_path / f'{name}.epw').write_text(name, encoding='utf-8')

    def _run(function=total, epws='A', plan=(0.25, 0.5), files=None, parameters=None, **kwargs):
        sim = study('b')
        sim.building.idfobjects = files or {}
        if parameters:
            sim.parameters_list = parameters
        sim.set_output_readers(df_output_meter=pd.DataFrame(
            {'key_name': [ELECTRICITY], 'frequency': 'Hourly', 'func': [function]}))
        _set_problem(sim)
        simulations.clear()
        plan = plan if isinstance(plan, pd.DataFrame) else pd.DataFrame({'x': plan})
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            results = sim.run_parametric_simulation(
                epws=[str(tmp_path / f'{name}.epw') for name in epws], df=plan, out_dir=str(tmp_path / 'out'),
                processes=1, batch_size=1, checkpoint_every_batch=True, **kwargs)
        _run.messages = [str(warning.message) for warning in caught if 'checkpoint' in str(warning.message)]
        return len(simulations), results[ELECTRICITY].tolist()

    return _run


def _checkpoints(tmp_path):
    return sorted(path.name for path in (tmp_path / 'out').glob('*checkpoint*.pkl'))


def test_two_studies_by_turns_in_a_folder(run, tmp_path):
    """The checkpoint of each one was written over that of the other, whose simulations were lost."""
    assert run(total) == (2, [7.0, 7.0])
    [name] = _checkpoints(tmp_path)
    assert run(twice, resume_from_checkpoint=True) == (2, [14.0, 14.0])
    [message] = run.messages
    [kept] = [other for other in _checkpoints(tmp_path) if other != name]
    assert f'is now {tmp_path / "out" / kept}: to resume that study' in message
    assert (tmp_path / 'out' / f'{kept}.meta.json').exists()
    # Each one is resumed with its own
    assert run(twice, resume_from_checkpoint=True) == (0, [14.0, 14.0]) and run.messages == []
    assert run(total, resume_from_checkpoint=str(tmp_path / 'out' / kept)) == (0, [7.0, 7.0]) and run.messages == []
    assert len(_checkpoints(tmp_path)) == 2


def test_a_resume_with_fewer_weather_files_keeps_the_results_of_the_others(run, tmp_path):
    """As in the optimisations: those of the weather files that the call did not have were simulated again."""
    assert run(epws='AB')[0] == 4
    assert run(epws='A', resume_from_checkpoint=True) == (0, [7.0, 7.0])
    assert run(epws='AB', resume_from_checkpoint=True) == (0, [7.0] * 4)
    assert run(epws='AC', resume_from_checkpoint=True)[0] == 2
    assert run(epws='ABC', resume_from_checkpoint=True) == (0, [7.0] * 6)
    # Also when those of the call were lost
    for path in (tmp_path / 'out').rglob('*batch*.pkl'):
        if {Path(epw).stem for epw in pd.read_pickle(path)['epw']} == {'A'}:
            path.unlink()
    assert run(epws='A', resume_from_checkpoint=True)[0] == 2
    assert run(epws='ABC', resume_from_checkpoint=True) == (0, [7.0] * 6)
    assert len(_checkpoints(tmp_path)) == 1


# --------------------------------------------------------------------------------- the files

@pytest.mark.parametrize('kind, field', [
    ('SCHEDULE:FILE', 'File_Name'), ('SCHEDULE:FILE:SHADING', 'File_Name'), ('TABLE:LOOKUP', 'External_File_Name'),
    ('TABLE:INDEPENDENTVARIABLE', 'External_File_Name'), ('CONSTRUCTION:WINDOWDATAFILE', 'File_Name'),
    ('CHILLER:ELECTRIC:ASHRAE205', 'Representation_File_Name'),
    ('EXTERNALINTERFACE:FUNCTIONALMOCKUPUNITIMPORT', 'FMU_File_Name'),
])
def test_the_files_that_a_model_names(run, tmp_path, kind, field):
    """Only those of the Schedule:File objects were seen: with another table, a resume gave the results of before."""
    path = tmp_path / 'own.csv'
    files = {kind: [SimpleNamespace(**{field: str(path)})]}
    path.write_text('1\n')
    assert run(files=files)[0] == 2
    assert run(files=files, resume_from_checkpoint=True)[0] == 0
    path.write_text('2\n')
    assert run(files=files, resume_from_checkpoint=True)[0] == 2


@pytest.mark.parametrize('encoding', ['utf-8', 'cp1252'])
def test_a_file_whose_path_eppy_reads_with_other_letters(run, tmp_path, encoding):
    """eppy reads the IDF files as ISO-8859-2: the file of 'Diseño' was not found, so no change of it was seen."""
    path = tmp_path / 'Diseño.csv'
    read = str(path).encode(encoding).decode('iso-8859-2')
    assert read != str(path)
    files = {'SCHEDULE:FILE': [SimpleNamespace(File_Name=read)]}
    path.write_text('1\n')
    assert run(files=files)[0] == 2
    assert run(files=files, resume_from_checkpoint=True)[0] == 0
    path.write_text('2\n')
    assert run(files=files, resume_from_checkpoint=True)[0] == 2


def test_the_modules_of_the_plugins_of_a_model(tmp_path, monkeypatch):
    """EnergyPlus looks for them in the current folder and in the folders of the PythonPlugin:SearchPaths object."""
    fields = {'Name': 'Paths', 'Add_Current_Working_Directory_to_Search_Path': 'Yes', 'Search_Path_1': '',
              'Search_Path_2': str(tmp_path / 'plugins')}
    building = SimpleNamespace(idfobjects={
        'PYTHONPLUGIN:SEARCHPATHS': [SimpleNamespace(fieldnames=list(fields), fieldvalues=list(fields.values()))],
        'PYTHONPLUGIN:INSTANCE': [SimpleNamespace(Python_Module_Name=name) for name in ('setpoint', 'of.windows')]})
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'plugins' / 'of').mkdir(parents=True)

    def digests():
        return [digest for (_, digest) in SimulationBase._schedule_files_digests(building).get('schedule_files')]

    assert digests() == [None, None]
    (tmp_path / 'plugins' / 'setpoint.py').write_text('T = 25')
    (tmp_path / 'plugins' / 'of' / 'windows.py').write_text('T = 26')
    (first, second) = digests()
    assert None not in (first, second)
    (tmp_path / 'setpoint.py').write_text('T = 27')
    assert digests()[0] not in (None, first) and digests()[1] == second


def test_the_files_that_the_plan_names(run, tmp_path):
    """A parameter can choose the file of a schedule; only the rows of the file that changes are simulated again."""
    paths = [str(tmp_path / name) for name in ('low.csv', 'high.csv')]
    for path in paths:
        Path(path).write_text('1\n')

    def study_of_files(**kwargs):
        parameters = [Parameter(value_descriptors=[CategoryParameter(paths, name='profile')])]
        return run(plan=pd.DataFrame({'profile': paths}), parameters=parameters, **kwargs)[0]

    assert study_of_files() == 2 and study_of_files(resume_from_checkpoint=True) == 0
    Path(paths[1]).write_text('2\n')
    assert study_of_files(resume_from_checkpoint=True) == 1


def test_the_files_that_an_optimisation_can_choose(tmp_path):
    path = tmp_path / 'high.csv'
    parameters = [Parameter(value_descriptors=[CategoryParameter([str(path), 'none'], name='profile')])]
    without = checkpoints._parameters_signature(parameters)
    path.write_text('1\n')
    first = checkpoints._parameters_signature(parameters)
    path.write_text('2\n')
    assert without != first != checkpoints._parameters_signature(parameters)


def test_the_files_and_the_functions_are_read_once(run, tmp_path, monkeypatch):
    """The outputs were part of the signature of each row: with a table of 8,760 rows and 6 columns that a function
    uses, 293 s for a plan of 1,000 rows."""
    paths = [str(tmp_path / name) for name in ('one.csv', 'two.csv')]
    for path in paths:
        Path(path).write_text('1\n')
    (reads, contents) = ([], [])
    content_digest, task_signature = SimulationBase._content_digest, SimulationBase._build_parametric_task_signature

    def _digest(path, idf=False):
        reads.append(str(path))
        return content_digest(path, idf=idf)

    def _task(**kwargs):
        contents.append(json.dumps(kwargs['content']))
        return task_signature(**kwargs)

    monkeypatch.setattr(SimulationBase, '_content_digest', staticmethod(_digest))
    monkeypatch.setattr(SimulationBase, '_build_parametric_task_signature', staticmethod(_task))
    prices = pd.Series(range(8760))
    schedules = [SimpleNamespace(File_Name=paths[0]) for _ in range(3)]
    plan = pd.DataFrame({'x': [0.1, 0.2, 0.3], 'profile': paths[1]})
    parameters = [Parameter(value_descriptors=[descriptor]) for descriptor in (
        RangeParameter(0, 1, name='x'), CategoryParameter(paths, name='profile'))]
    (simulations, _) = run(lambda result: total(result) * prices.max(), plan=plan, parameters=parameters,
                           files={'SCHEDULE:FILE': schedules})
    assert simulations == 3 and len(contents) == 6
    assert [reads.count(path) for path in (*paths, str(tmp_path / 'A.epw'))] == [1, 1, 1]
    assert max(map(len, contents)) < 5000
