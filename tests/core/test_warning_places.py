"""The line that the warnings of accim show: that of the user that called it (``accim._stack_level``).

Until 2026-12-31, most of them showed a line of accim: they had no ``stacklevel``, or a number that did not count the
decorator of the old names of the arguments (``accim._deprecation``) nor the other functions of accim in between.
"""
import ast
import importlib.util
import json
import shutil
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

import accim.sim.accis
from accim._deprecation import accepts_legacy_kwargs, deprecated_alias
from accim._stack_level import find_stack_level

from . import test_table_arguments as table_arguments
from .test_comfort_hooks import SAMPLE_IDF, _model, needs_idd

PACKAGE = Path(accim.__file__).parent

#: The warnings of the package that do not show the line of the user, by file and function ('' is the module), and why
OTHER_LINES = {
    # Those of an old name show the line that has it: Python only shows them by default if it is of the script or of
    # the notebook of the user, so nobody sees those of the old names that only accim uses
    ('_deprecation.py', 'warn_deprecated'): 'the line that has the old name (its argument stacklevel)',
    ('_deprecation.py', 'rename_legacy_kwargs'): 'the line that has the old name (its argument stacklevel)',
    ('sim/apmv_setpoints.py', ''): 'the line that imports the old module',
    **{('parametric_and_optimisation/idf_outputs.py', f'IdfOutputsMixin.{name}'): 'the line that calls the old method'
       for name in ('get_output_var_df_from_idf', 'get_output_meter_df_from_idf', 'set_output_var_df_to_idf',
                    'set_output_met_objects_to_idf', 'get_outputs_df_from_testsim', 'set_outputs_for_simulation')},
}


# The source of the package --------------------------------------------------------------------------------------------

def _warnings_of(tree):
    """The name of the function, the line and the ``stacklevel`` of each ``warnings.warn`` of a module."""
    found = []

    def visit(node, names):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.Call) and ast.unparse(child.func) in ('warnings.warn', 'warn'):
                level = [ast.unparse(argument.value) for argument in child.keywords if argument.arg == 'stacklevel']
                found.append(('.'.join(names), child.lineno, *(level or [None])))
            scope = isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            visit(child, [*names, child.name] if scope else names)

    visit(tree, [])
    return found


def test_every_warning_shows_the_line_of_the_user():
    wrong, without_import, other_lines = [], [], set()
    for path in sorted(PACKAGE.rglob('*.py')):
        file = path.relative_to(PACKAGE).as_posix()
        if file.startswith(('sample_files/', 'misc/')):
            continue
        tree = ast.parse(path.read_text(encoding='utf-8'))
        found = _warnings_of(tree)
        for function, line, level in found:
            if (file, function) in OTHER_LINES:
                other_lines.add((file, function))
            elif level != 'find_stack_level()':
                wrong.append(f'accim/{file}:{line} ({function or "the module"}): stacklevel={level}')
        # Without it, the call that warns would be a NameError
        if 'find_stack_level()' in [level for _, _, level in found] and not any(
                isinstance(node, ast.ImportFrom) and node.module == 'accim._stack_level' for node in tree.body):
            without_import.append(f'accim/{file}')

    assert not wrong, ('These warnings may show a line of accim. Give them stacklevel=find_stack_level() '
                       '(accim._stack_level), or put them in OTHER_LINES with the reason:\n' + '\n'.join(wrong))
    assert not without_import, f'These modules do not import find_stack_level: {without_import}'
    assert other_lines == set(OTHER_LINES), 'OTHER_LINES has functions without warnings'


def test_the_test_finds_the_warnings():
    tree = ast.parse('import warnings\nwarnings.warn("a")\nclass A:\n    def b(self):\n        def c():\n'
                     '            warnings.warn("b", UserWarning, stacklevel=2)\n'
                     '        warnings.warn("c", stacklevel=find_stack_level())\n')
    assert _warnings_of(tree) == [('', 2, None), ('A.b.c', 6, '2'), ('A.b', 7, 'find_stack_level()')]


def test_any_module_of_accim_can_import_it():
    tree = ast.parse((PACKAGE / '_stack_level.py').read_text(encoding='utf-8'))
    imported = [ast.unparse(node) for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert imported == ['import sys']


# The function ---------------------------------------------------------------------------------------------------------

def _of(name, code):
    """The functions of a module with that name, which is only for the test: its lines are of the file ``<name>``."""
    module = {'__name__': name, 'warnings': warnings, 'pd': pd, 'find_stack_level': find_stack_level}
    exec(compile(code, f'<{name}>', 'exec'), module)
    return SimpleNamespace(**module)


ours = _of('accim.of_the_tests', '''
def warns(*args, **kwargs):
    warnings.warn('.', stacklevel=find_stack_level())

def calls(function=warns):
    return function()

def warns_in_a_comprehension():
    return [warns() for _ in range(1)]

def warns_in_a_generator():
    return list(warns() for _ in range(1))

def warns_in_a_function_given_to_pandas():
    return pd.Series([1]).map(warns)

def evaluates(values):
    warns()
    return (float(list(values)[0]),)

class Base:
    def run(self):
        self.step()

    def step(self):
        warns()
''')
CALLS_BACK = 'def calls(function):\n    return function()\n'


def _place(call):
    """The file and the line of the only warning of a call."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        call()
    [warning] = caught
    return warning.filename, warning.lineno


def _here(call, lines=0):
    """The place of a function of this file (its first line, or one after it)."""
    return __file__, call.__code__.co_firstlineno + lines


@pytest.mark.parametrize('call', [
    lambda: ours.warns(),
    lambda: ours.calls(),
    lambda: ours.warns_in_a_comprehension(),
    lambda: ours.warns_in_a_generator(),
    lambda: ours.Base().run(),
    lambda: accepts_legacy_kwargs({'old': 'function'})(ours.calls)(),
    # Another package between two calls of accim, or between that of the user and that of accim
    lambda: ours.warns_in_a_function_given_to_pandas(),
    lambda: _of('eppy.modeleditor', CALLS_BACK).calls(ours.calls),
    lambda: _of('seaborn.axisgrid', CALLS_BACK).calls(ours.calls),
    lambda: pd.Series([1]).map(ours.warns),
    lambda: pd.DataFrame({'a': [1]}).apply(ours.warns, axis=1),
])
def test_the_line_of_the_user(call):
    assert _place(call) == _here(call)


def test_the_evaluations_of_a_study():
    pytest.importorskip('besos')
    import accim.parametric_and_optimisation.main  # noqa: F401 (besos with the patches of accim)
    from besos.evaluator import EvaluatorGeneric
    from besos.optimizer import NSGAII
    from besos.parameters import Parameter, RangeParameter
    from besos.problem import Problem

    problem = Problem([Parameter(value_descriptors=RangeParameter(0.0, 1.0, name='x'))], ['obj'])
    evaluator = EvaluatorGeneric(ours.evaluates, problem)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        evaluator.df_apply(pd.DataFrame({'x': [0.1, 0.2]}))  # besos, and pandas
        NSGAII(evaluator, evaluations=4, population_size=4)  # besos, and platypus
    places = [warning.filename for warning in caught if str(warning.message) == '.']
    assert places == [__file__] * 6


def test_the_code_of_the_user_between_two_calls_of_accim():
    class OfTheUser(ours.Base):
        def step(self):
            super().step()

    def hook():
        ours.warns()

    assert _place(lambda: OfTheUser().run()) == _here(OfTheUser.step, 1)
    assert _place(lambda: ours.calls(hook)) == _here(hook, 1)


def test_a_warning_of_a_module_while_it_is_imported(tmp_path):
    path = tmp_path / 'imported.py'
    path.write_text('import warnings\n\nfrom accim._stack_level import find_stack_level\n\n'
                    'warnings.warn(".", stacklevel=find_stack_level())\n')
    spec = importlib.util.spec_from_file_location('accim.imported', path)
    module = importlib.util.module_from_spec(spec)

    def imports():
        spec.loader.exec_module(module)

    assert _place(imports) == _here(imports, 1)


def test_a_thread_of_accim_shows_the_line_that_warns():
    def in_a_thread():
        thread = threading.Thread(target=ours.calls)
        thread.start()
        thread.join()

    def in_a_pool():
        with ThreadPoolExecutor(1) as pool:
            pool.submit(ours.calls).result()

    # As Python does without a stacklevel: a line of threading or of concurrent.futures would say nothing
    assert _place(in_a_thread) == _place(in_a_pool) == ('<accim.of_the_tests>', 3)


def test_an_old_name_shows_the_line_that_has_it():
    old_name = deprecated_alias(lambda: None, 'accim.old()', 'accim.new()')
    old_argument = accepts_legacy_kwargs({'old': 'new'})(lambda new: None)

    def of_the_user():
        old_name()

    assert _place(of_the_user) == _here(of_the_user, 1)
    assert _place(lambda: old_argument(old=1))[0] == __file__
    # Of accim: Python does not show it to the user, who can do nothing about it
    assert _place(lambda: ours.calls(old_name))[0] == '<accim.of_the_tests>'


# The public functions -------------------------------------------------------------------------------------------------

def _files(caught):
    return {warning.filename for warning in caught}


def test_add_accis():
    # An error of an argument stops it before it reads a model, so this needs no EnergyPlus
    with pytest.warns() as caught, pytest.raises(ValueError, match='script_type'):
        accim.sim.accis.AddAccis(
            idfs=['model.idf', 'notes.txt'], hvac_zone_map={'Zone': 'Coil'}, max_drift_rate=1,
            zone_arguments={'Zone': {'heating_setpoint_floor': 20}}, script_type='other',
            supply_air_temp_input_method='temperature difference', output_type='standard',
            output_frequencies=['hourly'], keep_existing_outputs=False, setpoint_type='temperature')

    # The file left out, hvac_zone_map, the old name of the minimum and the limiter of the drift, which is not used
    assert [warning.category for warning in caught] == [UserWarning, DeprecationWarning, DeprecationWarning,
                                                        UserWarning]
    assert _files(caught) == {__file__}


@needs_idd
def test_the_functions_that_change_a_model(tmp_path):
    from accim.sim.accis import load_idf, modify_accis
    from accim.sim.apmv import apply_apmv_setpoints

    idf = _model(tmp_path, script_type='vrf_mm')
    with pytest.warns(UserWarning, match='opening factor') as caught:
        modify_accis(idf, opening_factor_max_temp_diff=12)
    assert _files(caught) == {__file__}

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    idf = load_idf(tmp_path / 'model.idf')
    apply_apmv_setpoints(idf, verbose=False)
    with pytest.warns(UserWarning) as caught:
        apply_apmv_setpoints(idf, verbose=False)
    # Each object that the model already has
    assert len(caught) > 20 and _files(caught) == {__file__}


def test_table(tmp_path, monkeypatch):
    from accim.data.postprocessing.main import Table

    model = table_arguments.DESIGNBUILDER
    table_arguments._write(tmp_path, [' January', ' February'], table_arguments._columns(model, token='Monthly'))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(accim.sim.accis, 'load_idf', lambda path: model['building'])
    # What the rows of the file are, and the floor areas, which another file has
    with pytest.warns(UserWarning) as caught:
        table = Table(datasets=[table_arguments.CSV_NAME], source_frequency='monthly', frequency='monthly',
                      frequency_agg_func='sum', standard_outputs=True, level=['block'], level_agg_func=['sum'],
                      block_zone_hierarchy=model['hierarchy'], idf_path='model.idf')
        table.custom_order(['Oslo'], 'EPW')
    assert len(caught) == 3 and _files(caught) == {__file__}


def test_the_warnings_of_the_process_of_a_simulation(tmp_path, monkeypatch):
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.patches import _run_energyplus_with_kept_hook
    from accim.sim.energyplus_api import model_hooks

    # What the new process prints: its result, with a warning that accim gives again in this one
    result = json.dumps({'exit_code': 0, 'warnings': [['RuntimeWarning', 'Of the simulation.']]})
    monkeypatch.setattr(model_hooks, 'run_program', lambda *args, **kwargs: SimpleNamespace(
        stdout=model_hooks._RESULT_MARK + result, stderr='', returncode=0))
    model = tmp_path / 'in.idf'
    model.write_text('EnergyManagementSystem:Program,\n    HookArguments,\n    set HookArg_kind = 1;\n')
    with pytest.warns(RuntimeWarning, match='Of the simulation') as caught:
        _run_energyplus_with_kept_hook(model)
    assert _files(caught) == {__file__}


def test_a_parametric_study(tmp_path):
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.main import ParametricSimulation

    results = pd.DataFrame({'ComfStand': [1, 2], 'epw': ['Test', 'Test'], 'Heating': [1., 2.]})
    results.attrs.update(parameters_names=['ComfStand'], outputs_names=['Heating'], epws=['Test'])
    results.to_pickle(tmp_path / 'results.pkl')
    study = ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type='accim predefined model',
                                 bypass_add_accis=True)
    with pytest.warns() as recorded:
        study.set_parameters({'ComfStand': [1, 2]}, use_dflt_values=True)
        study.sampling_custom(pd.DataFrame({'ComfStand': [1, 2]}))
        study.load_outputs_parametric(pickle_path=str(tmp_path / 'results.pkl'))
    # The old names of an argument, of a parameter, of a column of the plan, and of one of the results of a file
    # (besos has its own warnings)
    caught = [warning for warning in recorded if 'accim' in str(warning.message)]
    assert [warning.category for warning in caught] == [DeprecationWarning] * 3 + [UserWarning]
    assert _files(caught) == {__file__}
