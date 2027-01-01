"""The outputs of the studies of several IDFs, from their selection to the results: each output is read once, whatever
the number of IDFs that have a row for it, and the simulations of an IDF that does not have one go on without it.

Until 2026-12-31, each row was a reader and all the simulations read all of them: the results had the columns
``Heating:Electricity`` and ``Heating:Electricity_1`` with the same values, and the simulations of a model without an
output of another one (its gas, or a zone with another name) failed.

The simulations are those of the worker and of the evaluators of besos, with made-up results instead of EnergyPlus.
"""
import pickle
import warnings
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation, SimulationBase
from accim.parametric_and_optimisation.objectives import return_time_series
from accim.parametric_and_optimisation.worker import _reader_for_idf

# After accim, which makes besos importable in the recent versions of Python
from besos.objectives import MeterReader
from besos.parameters import Parameter, RangeParameter

ELECTRICITY, GAS, TEMPERATURE = 'Electricity:Facility', 'NaturalGas:Facility', 'Zone Operative Temperature'
#: The outputs of the simulations of the models: b has gas, the zone of c has its own name, and d has those of a
RESULTS = {'a': {ELECTRICITY: [1.0, 2.0], f'Z1,{TEMPERATURE}': [24.0, 26.0]},
           'b': {ELECTRICITY: [3.0, 4.0], f'Z1,{TEMPERATURE}': [25.0, 27.0], GAS: [5.0, 6.0]},
           'c': {ELECTRICITY: [7.0, 8.0], f'LIVING ROOM,{TEMPERATURE}': [20.0, 21.0]}}
RESULTS['d'] = RESULTS['a']
#: The names of the outputs in the results of a study of a and b, and in those of one of a, b and c
OF_TWO = [ELECTRICITY, GAS, TEMPERATURE]
OF_THREE = [ELECTRICITY, GAS, f'{TEMPERATURE}_Z1', f'{TEMPERATURE}_Living room']


def largest(result):
    return result.data['Value'].max()


def _fails(result):
    raise ValueError(f"it cannot reduce {result.data['Value'].tolist()}")


class _Model(dict):
    """A model in the JSON format of EnergyPlus, which besos also evaluates: its readers add their outputs to it."""

    def __init__(self, path):
        super().__init__({'Output:Meter': {}, 'Output:Variable': {}})
        self.idfname = str(path)

    def savecopy(self, path):
        Path(path).write_text(Path(self.idfname).stem, encoding='utf-8')


def _results(name):
    return {(output, 'Hourly'): SimpleNamespace(data=pd.DataFrame({'Value': values}))
            for (output, values) in RESULTS[name].items()}


@pytest.fixture
def study(tmp_path, monkeypatch):
    """A study of some of the models, whose outputs are those of their simulations."""
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    # The model of a worker is the copy of that of the study
    monkeypatch.setattr('accim.utils.get_building', lambda path: _Model(Path(path).read_text(encoding='utf-8')))
    monkeypatch.setattr('besos.evaluator.eplus.run_building', lambda building, **kwargs: _results(
        Path(building.idfname).stem))
    (tmp_path / 'Seville.epw').write_text('', encoding='utf-8')

    def available(self, **kwargs):
        names = [Path(building.idfname).stem for building in self.buildings]
        rows = [(name, *output.replace('LIVING ROOM', 'Living room').rpartition(',')[::2], 'Hourly')
                for name in names for output in RESULTS[name]]
        rows = pd.DataFrame(rows, columns=['idf', 'key_value', 'name', 'frequency'])
        return {'meters': rows[rows['key_value'] == ''].drop(columns='key_value').rename(columns={'name': 'key_name'}),
                'variables': rows[rows['key_value'] != ''].rename(columns={'name': 'variable_name'}),
                'meta': {'source': 'testsimeplus'}}

    monkeypatch.setattr(SimulationBase, 'discover_available_outputs', available)

    def make(*names, study_class=ParametricSimulation):
        made = study_class(buildings=None, epws=[str(tmp_path / 'Seville.epw')], parameters_type=None,
                           bypass_add_accis=True)
        made.buildings = [_Model(f'{name}.idf') for name in names]
        made.building = made.buildings[0]
        made.parameters_list = [Parameter(value_descriptors=[RangeParameter(name='x', min_val=0, max_val=1)])]
        (made.descriptors_has_range, made.descriptors_has_options) = (True, False)
        return made

    return make


def _with_readers(study, **kwargs):
    """The study with the readers of all the outputs of its models: those of ``select_outputs``."""
    selection = study.select_outputs(meters=[ELECTRICITY, GAS], variables=[TEMPERATURE], suggest=False)
    study.set_output_readers(df_output_meter=selection['meters'], df_output_variable=selection['variables'], **kwargs)
    return study


def _set_problem(study, **kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter('error')  # besos tells the names that it changes
        study.set_problem(**kwargs)


def _of(study):
    return [(reader.name, getattr(reader, '_accim_idfs', None)) for reader in study.sim_outputs]


# ---------------------------------------------------------------------------------------------- the readers of a study

def test_the_outputs_of_several_idfs_are_read_once(study, capsys):
    three = _with_readers(study('a', 'b', 'c'))
    assert _of(three) == [(ELECTRICITY, None), (GAS, ('b',)), (f'{TEMPERATURE}_Z1', ('a', 'b')),
                          (f'{TEMPERATURE}_Living room', ('c',))]
    _set_problem(three)
    assert three.problem.names('outputs') == OF_THREE
    told = capsys.readouterr().out
    assert f'are read once and have one column in the results: {ELECTRICITY}, {TEMPERATURE}_Z1. Since' in told
    assert f"such as '{ELECTRICITY}_1'" in told
    assert f'some of the IDFs for {GAS} (b), {TEMPERATURE}_Z1 (a, b), {TEMPERATURE}_Living room (c). If' in told

    # With the same outputs in all the IDFs, or with one of them, there is nothing of the others to tell
    for (names, repeated) in ((('a', 'd'), True), (('b',), False)):
        assert {idfs for (_, idfs) in _of(_with_readers(study(*names)))} == {None}
        told = capsys.readouterr().out
        assert ('read once' in told) is repeated and 'some of the IDFs' not in told


@pytest.mark.parametrize('columns, expected', [
    # One for each IDF, with the same function given in any way, or none
    ({}, [(ELECTRICITY, None)]),
    ({'func': largest}, [(ELECTRICITY, None)]),
    ({'func': [largest, f'{__name__}:largest']}, [(ELECTRICITY, None)]),
    ({'func': [None, float('nan')]}, [(ELECTRICITY, None)]),
    ({'name': [None, '']}, [(ELECTRICITY, None)]),
    # Other readers
    ({'func': [None, largest]}, [(ELECTRICITY, ('a',)), (ELECTRICITY, ('b',))]),
    ({'func': [lambda result: 1.0, lambda result: 2.0]}, [(ELECTRICITY, ('a',)), (ELECTRICITY, ('b',))]),
    ({'frequency': ['Hourly', 'Daily']}, [(ELECTRICITY, ('a',)), (ELECTRICITY, ('b',))]),
    ({'name': ['Of a', 'Of b']}, [('Of a', ('a',)), ('Of b', ('b',))]),
    # The rows without an IDF are of all of them, and so are those of an IDF that is not of the study
    ({'idf': ['a', None]}, [(ELECTRICITY, None)]),
    ({'idf': ['a', '']}, [(ELECTRICITY, None)]),
    ({'idf': ['a.idf', 'c']}, [(ELECTRICITY, None)]),
    ({'idf': ['b', 'b']}, [(ELECTRICITY, ('b',))]),
])
def test_the_rows_that_are_the_same_reader(study, columns, expected):
    table = pd.DataFrame({'idf': ['a', 'b'], 'key_name': ELECTRICITY, 'frequency': 'Hourly', **columns})
    before = table.copy()
    two = study('a', 'b')
    two.set_output_readers(df_output_meter=table)
    assert _of(two) == expected
    pd.testing.assert_frame_equal(table, before)


@pytest.mark.parametrize('empty', [None, float('nan'), ' '])
def test_an_empty_function_is_none(study, empty):
    """The cells of a column that the user filled in some rows are NaN, which was the function of those readers."""
    functions = [f'{__name__}:largest', empty]
    table = pd.DataFrame({'key_name': [ELECTRICITY, GAS], 'frequency': 'Hourly', 'func': functions})
    one = study('b')
    one.set_output_readers(df_output_meter=table)
    assert [reader(_results('b')) for reader in one.sim_outputs] == [4.0, 11.0]


# ---------------------------------------------------------------------------------- the simulations of each IDF

def test_a_parametric_study_of_idfs_with_other_outputs(study, tmp_path):
    three = _with_readers(study('a', 'b', 'c'))
    _set_problem(three)
    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)  # Those of the simulations that fail
        results = three.run_parametric_simulation(out_dir=str(tmp_path / 'out'), processes=1,
                                                  df=pd.DataFrame({'x': [0.5]}))
    assert results['idf'].tolist() == ['a', 'b', 'c'] and 'simulation_error' not in results.columns
    assert [column for column in results.columns if column not in ('x', 'output_dir', 'epw', 'idf')] == OF_THREE
    assert (results[OF_THREE].dtypes == float).all()
    np.testing.assert_array_equal(results[OF_THREE], [
        [3.0, np.nan, 50.0, np.nan], [7.0, 11.0, 52.0, np.nan], [15.0, np.nan, np.nan, 41.0]])


@pytest.mark.parametrize('as_text', ['', 'b', 'abc'])
def test_the_hourly_values_of_an_output_that_only_one_idf_has(study, tmp_path, capsys, as_text):
    """The hourly tables only took the columns with values in all their cells. The cells of the models of ``as_text``
    are those of the CSV files of the results."""
    three = study('a', 'b', 'c')
    zones = three.select_outputs(variables=[TEMPERATURE], suggest=False)['variables']
    zones['func'] = return_time_series
    three.set_output_readers(df_output_variable=zones)
    _set_problem(three)
    # (the first cell of the first column is empty)
    results = three.run_parametric_simulation(out_dir=str(tmp_path / 'out'), processes=1,
                                              df=pd.DataFrame({'x': 0.5, 'idf': ['c', 'a', 'b']}))
    names = OF_THREE[2:]
    for name in names:
        results[name] = [str(cell) if idf in as_text and not isinstance(cell, float) else cell
                         for (idf, cell) in zip(results['idf'], results[name])]
    three.outputs_param_simulation = results

    assert three.get_hourly_df_columns() == names
    capsys.readouterr()
    hourly = three.get_hourly_df(skip_confirmation=True)
    assert 'Hourly steps per sim : 2\n' in capsys.readouterr().out
    assert hourly['idf'].tolist() == ['c', 'c', 'a', 'a', 'b', 'b'] and hourly['hour'].tolist() == [1, 2] * 3
    np.testing.assert_array_equal(hourly[names], [
        [np.nan, 20.0], [np.nan, 21.0], [24.0, np.nan], [26.0, np.nan], [25.0, np.nan], [27.0, np.nan]])


def test_the_sensitivity_analysis_leaves_out_the_outputs_that_a_model_does_not_have(study, tmp_path):
    """SALib gives zeros for an output without values (Sobol), as if none of the parameters changed it."""
    two = _with_readers(study('a', 'b'))
    _set_problem(two)
    two.sampling_sobol(num_samples=2)
    two.run_parametric_simulation(out_dir=str(tmp_path / 'out'), processes=1)
    rows = len(two.outputs_param_simulation)

    def analysed(idf):
        by_epw = two.run_sensitivity_analysis_by_epw(method='sobol', num_resamples=2, out_dir=str(tmp_path / 'out'),
                                                     data_filter={'include': {'idf': idf}})
        return [output for indices in by_epw.values() for output in indices]

    with pytest.warns(UserWarning, match=f"leaves out the output '{GAS}', which is empty in {rows // 2} of the {rows}"):
        assert list(two.run_sensitivity_analysis(num_resamples=2)) == [ELECTRICITY, TEMPERATURE]
    with pytest.warns(UserWarning, match=f"leaves out the output '{GAS}'"):
        assert analysed('a') == [ELECTRICITY, TEMPERATURE]
    assert analysed('b') == OF_TWO

    # Without any other output, there is nothing to analyse
    two.outputs_param_simulation = two.outputs_param_simulation.query("idf == 'a'").assign(
        **{ELECTRICITY: np.nan, TEMPERATURE: np.nan})
    with pytest.warns(UserWarning), pytest.raises(ValueError, match='there is nothing to analyse'):
        two.run_sensitivity_analysis(num_resamples=2)


def test_a_resumed_run_has_only_the_columns_of_its_outputs(study, tmp_path, capsys):
    """The checkpoints of the runs until 2026-12-31 have the columns with a number, which stayed in the results of the
    run that resumed them, without values."""
    def run(names, resume):
        two = study('a', 'b')
        two.set_output_readers(df_output_meter=pd.DataFrame(
            {'idf': ['a', 'b'], 'key_name': ELECTRICITY, 'frequency': 'Hourly', 'name': names}))
        _set_problem(two)
        results = two.run_parametric_simulation(
            out_dir=str(tmp_path / 'out'), processes=1, df=pd.DataFrame({'x': [0.5]}), keep_input=False,
            keep_dirs=False, checkpoint_every_batch=True, resume_from_checkpoint=resume)
        told = capsys.readouterr().out
        return results.drop(columns='epw').to_dict('list'), told

    former = {ELECTRICITY: [3.0, 7.0], f'{ELECTRICITY}_1': [3.0, 7.0], 'idf': ['a', 'b']}
    assert run([ELECTRICITY, f'{ELECTRICITY}_1'], False)[0] == former
    (results, told) = run([None, None], True)
    assert results == {ELECTRICITY: [3.0, 7.0], 'idf': ['a', 'b']}
    assert '2 of the 2 tasks of the checkpoint are not tasks of this run' in told
    # A run with the outputs of its checkpoint has them all, without simulating them again
    (results, told) = run([None, None], True)
    assert results == {ELECTRICITY: [3.0, 7.0], 'idf': ['a', 'b']} and '2/2 tasks already completed' in told


def test_an_output_that_its_own_idf_does_not_have_is_still_an_error(study, tmp_path):
    table = pd.DataFrame({'idf': ['a', 'b'], 'key_name': [GAS, ELECTRICITY], 'frequency': 'Hourly'})
    two = study('a', 'b')
    two.set_output_readers(df_output_meter=table)
    _set_problem(two)
    with pytest.warns(UserWarning, match='1 of the 2 simulations failed'):
        results = two.run_parametric_simulation(out_dir=str(tmp_path / 'out'), processes=1,
                                                df=pd.DataFrame({'x': [0.5]}))
    assert results['simulation_error'].isna().tolist() == [False, True] and GAS in results['simulation_error'][0]
    # The simulation of b has both
    assert results.loc[1, [GAS, ELECTRICITY]].tolist() == [11.0, 7.0]


def test_the_outputs_that_an_optimisation_shows_and_its_objectives(study, tmp_path):
    def optimise(objective, folder):
        two = _with_readers(study('a', 'b', study_class=OptimisationSimulation))
        _set_problem(two, minimize_outputs=[True if name == objective else None for name in OF_TWO])
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            results = two.run_optimisation(out_dir=str(tmp_path / folder), evaluations=2, population_size=2,
                                           processes=1, show_progress=False, keep_sim_files='none')
        return results.set_index('idf')

    results = optimise(ELECTRICITY, 'shown')
    assert 'simulation_error' not in results.columns
    assert (results[OF_TWO].dtypes == float).all()
    np.testing.assert_array_equal(results[OF_TWO].drop_duplicates(), [[3.0, np.nan, 50.0], [7.0, 11.0, 52.0]])

    # An objective without a value is an error, that of besos: the algorithm would take NaN for a result
    results = optimise(GAS, 'objective')
    assert results.loc['a', 'simulation_error'].str.contains(GAS).all()
    assert results.loc['b', 'simulation_error'].isna().all() and (results.loc['b', GAS] == 11.0).all()


def test_the_evaluators_of_a_study(study):
    """Those of ``run_robustness_analysis`` too. The problem of the study keeps its own readers."""
    for (study_class, empty) in ((ParametricSimulation, True), (OptimisationSimulation, False)):
        two = _with_readers(study('a', 'b', study_class=study_class))
        _set_problem(two)
        readers = list(two.problem.outputs)
        evaluators = {name: two.set_evaluator(epw=two.epws[0], out_dir=None, building=building)
                      for (name, building) in zip('ab', two.buildings)}
        assert evaluators['b'].problem is two.problem and evaluators['b']([0.5]) == (7.0, 11.0, 52.0)
        if empty:
            # Also in another process, which receives the evaluator pickled
            for evaluator in (evaluators['a'], pickle.loads(pickle.dumps(evaluators['a']))):
                np.testing.assert_array_equal(evaluator([0.5]), [3.0, np.nan, 50.0])
        else:
            with pytest.raises(KeyError, match=GAS):
                evaluators['a']([0.5])
        assert all(one is other for (one, other) in zip(two.problem.outputs, readers))


def test_only_a_missing_output_is_empty():
    def reader_of(*idfs, **arguments):
        reader = MeterReader(name='gas', **{'key_name': GAS, 'frequency': 'Hourly', **arguments})
        reader._accim_idfs = idfs or None
        return reader

    for reader in (reader_of(), reader_of('b'), reader_of('a', 'b')):
        assert _reader_for_idf(reader, 'b') is reader
    other = _reader_for_idf(reader_of('b'), 'a')
    assert other.name == 'gas' and np.isnan(other(_results('a'))) and other(_results('b')) == 11.0
    assert np.isnan(_reader_for_idf(reader_of('b', frequency='Daily'), 'a')(_results('b')))
    without_frequency = _reader_for_idf(reader_of('b', frequency=None), 'a')
    assert np.isnan(without_frequency(_results('a'))) and without_frequency(_results('b')) == 11.0
    # Neither an error of the function of the user nor a simulation whose results besos could not read
    with pytest.raises(ValueError, match='it cannot reduce'):
        _reader_for_idf(reader_of('b', func=_fails), 'a')(_results('b'))
    with pytest.raises(TypeError):
        _reader_for_idf(reader_of('b'), 'a')(None)


def test_minimize_outputs_has_a_value_for_each_output(study):
    two = _with_readers(study('a', 'b', study_class=OptimisationSimulation))
    # Those of a study with an output for each row: besos said that they must have the same length
    with pytest.raises(ValueError, match='minimize_outputs has 5 values and there are 3 outputs') as error:
        two.set_problem(minimize_outputs=[True] * 5)
    assert str(OF_TWO) in str(error.value)
    # besos takes an empty list for none
    for given in (None, [], [True] * 3):
        _set_problem(two, minimize_outputs=given)
        assert two.problem.minimize_outputs == [True] * 3
