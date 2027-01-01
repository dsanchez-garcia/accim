"""Tests of what the review of 2026-12-31 of the parametric module found in the readers of the outputs and in the
problem of the studies: the frequency and the key with which they look for their outputs, the outputs that only the
simulations with some options have, the cell of a notebook that is run again, the names of the columns, the problem of
the user, and what the other processes receive.

The simulations are those of the worker and of the evaluators of besos, with made-up results instead of EnergyPlus
(``study``), but for the last test.
"""
import functools
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from accim._besos_compat import _with_the_name_of
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation
from accim.parametric_and_optimisation.objectives import SetComfort, WorstPeriodDeviation
from accim.parametric_and_optimisation.worker import (
    _options_of_output, _reader_for_idf, _tell_what_is_of_the_session,
)

# After accim, which makes besos importable in the recent versions of Python
from besos.objectives import MeterReader, VariableReader
from besos.parameters import GenericSelector, Parameter, RangeParameter
from besos.problem import EPProblem

from .test_output_readers_of_several_idfs import (  # noqa: F401
    ELECTRICITY, GAS, RESULTS, TEMPERATURE, _fails, _results, _set_problem, largest, study,
)
from .test_set_setpoints_parameters import EPW, _sample_model, _simulation, needs_energyplus

BOTH_STUDIES = pytest.mark.parametrize('study_class', [ParametricSimulation, OptimisationSimulation])


class Remembers(MeterReader):
    """A meter that keeps what it has read, also in its copies."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.read = []

    def __call__(self, results):
        self.read.append(super().__call__(results))
        return self.read[-1]


class Scale:
    def scaled(self, result):
        return 10 * result.data['Value'].sum()


smallest = lambda result: result.data['Value'].min()  # noqa: E731 (Python cannot send it to another process)


def _meters(*names, **columns):
    return pd.DataFrame({'key_name': names, 'frequency': 'Hourly', **columns})


def _run(sim, tmp_path, processes=1):
    if isinstance(sim, ParametricSimulation):
        return sim.run_parametric_simulation(out_dir=str(tmp_path / 'out'), processes=processes,
                                             df=pd.DataFrame({'x': [0.25, 0.5]}))
    return sim.run_optimisation(out_dir=str(tmp_path / 'out'), evaluations=2, population_size=2, processes=processes,
                                show_progress=False, keep_sim_files='none')


def _values(results, *names):
    return {name: set(results[name]) for name in names}


# ----------------------------------------------------------------------- the frequency and the key of the outputs

@BOTH_STUDIES
@pytest.mark.parametrize('frequency, of_the_eso', [
    ('hourly', 'Hourly'), (' HOURLY ', 'Hourly'), ('Timestep', 'TimeStep'), ('daily', 'Daily'), ('MONTHLY', 'Monthly'),
    ('Runperiod', 'RunPeriod'), ('Environment', 'RunPeriod'), ('annual', 'Annual'),
    # That of an output with a schedule of its own, as besos reads it
    ('Hourly,ON', 'Hourly,ON')])
def test_the_frequencies_as_accim_and_the_models_write_them(  # noqa: F811
        study, tmp_path, monkeypatch, study_class, frequency, of_the_eso):
    """besos looks for the exact word of the ESO file: the study failed after all its simulations with 'hourly', as in
    the argument output_frequencies and in the table of discover_available_outputs(prefer='rdd_mdd'), or with 'Timestep'
    and 'Runperiod', as in those of the outputs of the model."""
    monkeypatch.setattr('besos.evaluator.eplus.run_building', lambda building, **kwargs: {
        (output, of_the_eso): result for ((output, _), result) in _results(Path(building.idfname).stem).items()})
    readers = [MeterReader(ELECTRICITY, frequency=frequency, name='given'),
               VariableReader('Z1', TEMPERATURE, frequency=frequency, name='shown', func=largest),
               MeterReader(GAS, frequency=frequency, name='constraint', func=largest)]
    sim = study('b', study_class=study_class)
    sim.set_output_readers(df_output_meter=_meters(GAS, frequency=[frequency]), readers=readers[:1])
    _set_problem(sim, add_outputs=[readers[1]], constraints=[readers[2]], constraint_bounds=['<=100'])
    expected = {GAS: {11.0}, 'given': {7.0}, 'shown': {27.0}}
    if study_class is OptimisationSimulation:
        expected['constraint'] = {6.0}
    assert _values(_run(sim, tmp_path), *expected) == expected
    # The objects of the user stay as they were
    assert {reader.frequency for reader in readers} == {frequency}


@BOTH_STUDIES
def test_the_frequency_of_one_reader_without_a_list(study, tmp_path, study_class):  # noqa: F811
    """besos takes one constraint and one additional output so."""
    sim = study('b', study_class=study_class)
    sim.set_output_readers(df_output_meter=_meters(ELECTRICITY))
    _set_problem(sim, add_outputs=MeterReader(GAS, frequency='hourly', name='shown'), constraint_bounds=['<=100'],
                 constraints=MeterReader(GAS, frequency='hourly', name='constraint', func=largest))
    expected = {'shown': {11.0}, **({'constraint': {6.0}} if study_class is OptimisationSimulation else {})}
    assert _values(_run(sim, tmp_path), *expected) == expected
    with pytest.raises(ValueError, match=f"the output '{GAS}' is 'Detailed'"):
        sim.set_problem(add_outputs=MeterReader(GAS, frequency='Detailed'))


@BOTH_STUDIES
def test_the_names_of_the_outputs_in_any_capitals(study, tmp_path, study_class):  # noqa: F811
    """EnergyPlus takes them so, and writes its own in the ESO file: until 2027-01-01, besos looked for the exact name,
    and the study failed after all its simulations."""
    readers = [MeterReader(ELECTRICITY.lower(), frequency='hourly', name='given'),
               VariableReader('z1', TEMPERATURE.upper(), name='shown', func=largest),
               MeterReader(GAS.upper(), frequency='hourly', name='constraint', func=largest)]
    sim = study('b', study_class=study_class)
    sim.set_output_readers(df_output_meter=_meters(GAS.lower()), readers=readers[:1])
    _set_problem(sim, add_outputs=[readers[1]], constraints=[readers[2]], constraint_bounds=['<=100'])
    # The columns have the names of the user, and the readers (with which a run is resumed) too
    assert [reader.key_name for reader in sim.sim_outputs] == [GAS.lower(), ELECTRICITY.lower()]
    expected = {GAS.lower(): {11.0}, 'given': {7.0}, 'shown': {27.0}}
    if study_class is OptimisationSimulation:
        expected['constraint'] = {6.0}
    assert _values(_run(sim, tmp_path), *expected) == expected


def test_the_name_of_a_reader_among_the_results():
    results = _results('b')
    assert _with_the_name_of(MeterReader(GAS, frequency='Hourly'), results) is results
    assert list(_with_the_name_of(VariableReader('z1', TEMPERATURE.lower()), results)) == [
        (ELECTRICITY, 'Hourly'), (f'Z1,{TEMPERATURE.lower()}', 'Hourly'), (GAS, 'Hourly')]
    assert VariableReader('*', TEMPERATURE.lower())(results) == [52.0]
    for reader in (MeterReader(TEMPERATURE), VariableReader('Z2', TEMPERATURE), VariableReader('Z1', ELECTRICITY)):
        with pytest.raises(ValueError, match='No meter with name'):
            reader(results)


@pytest.mark.parametrize('empty', [None, float('nan'), '', ' '])
def test_an_empty_frequency_is_that_of_the_first_output(study, tmp_path, empty):  # noqa: F811
    sim = study('b')
    sim.set_output_readers(df_output_meter=_meters(ELECTRICITY, GAS, frequency=['Hourly', empty]))
    assert [reader.frequency for reader in sim.sim_outputs] == ['Hourly', None]
    _set_problem(sim)
    assert _values(_run(sim, tmp_path), ELECTRICITY, GAS) == {ELECTRICITY: {7.0}, GAS: {11.0}}


def test_two_words_of_a_frequency_are_one_reading(study):  # noqa: F811
    sim = study('b')
    sim.set_output_readers(df_output_meter=_meters(ELECTRICITY, ELECTRICITY, frequency=['hourly', 'Hourly']))
    assert [(reader.name, reader.frequency) for reader in sim.sim_outputs] == [(ELECTRICITY, 'Hourly')]


@pytest.mark.parametrize('frequency', ['horly', 'run period', 'Detailed'])
def test_a_frequency_that_cannot_be_read_stops_the_call(study, frequency):  # noqa: F811
    """The study simulated everything before. EnergyPlus has 'Detailed', and besos cannot read an ESO file with it."""
    reader = VariableReader('Z1', TEMPERATURE, frequency=frequency)
    table = pd.DataFrame({'key_value': 'Z1', 'variable_name': [TEMPERATURE], 'frequency': frequency})
    sim = study('b')
    error = f"the output '{TEMPERATURE}' is '{frequency}', .* are TimeStep, Hourly, Daily, Monthly, RunPeriod, Annual"
    for arguments in ({'df_output_variable': table}, {'readers': [reader]}):
        with pytest.raises(ValueError, match=error):
            sim.set_output_readers(**arguments)
    sim.set_output_readers(df_output_meter=_meters(GAS))
    for arguments in ({'add_outputs': [reader]}, {'constraints': [reader], 'constraint_bounds': ['<=1']}):
        with pytest.raises(ValueError, match=error):
            sim.set_problem(**arguments)


def test_the_key_of_all_the_zones_stops_the_call(study):  # noqa: F811
    """That of the tables of the outputs of a model: besos reads that of one key, and all the simulations failed."""
    sim = study('b')
    table = pd.DataFrame({'key_value': '*', 'variable_name': [TEMPERATURE], 'frequency': 'Hourly'})
    reader = VariableReader('*', TEMPERATURE, frequency='hourly')
    for arguments in ({'df_output_variable': table}, {'readers': [reader]}):
        with pytest.raises(ValueError, match=rf"The output '{TEMPERATURE}' has the key '\*'"):
            sim.set_output_readers(**arguments)
    # Without a frequency, it gives a list with the value of each zone
    sim.set_output_readers(df_output_variable=table.assign(frequency=None))
    assert sim.sim_outputs[0](_results('b')) == [52.0]


def test_the_readers_with_a_way_of_their_own_are_left_as_they_are(study):  # noqa: F811
    readers = [Remembers(ELECTRICITY, frequency='hourly'), WorstPeriodDeviation(), SetComfort(frequency='timestep')]
    sim = study('b', study_class=OptimisationSimulation)
    sim.set_output_readers(readers=readers)
    assert all(one is other for (one, other) in zip(sim.sim_outputs, readers))


# ------------------------------------------------------------------------ the outputs that only some options have

OPENING = 'Automatic Opening Factor_Z1'


@BOTH_STUDIES
@pytest.mark.parametrize('output, option', [
    (OPENING, 'ventilation_control, or pmv_ventilation_control, 4'), ('DriftLimitedHours_Z1', 'drift_mode'),
    ('Tout_metric_Z1', 'comfort_standard'), ('Tout_metric', 'comfort_standard')])
def test_the_simulations_without_the_option_of_an_output(  # noqa: F811
        study, tmp_path, monkeypatch, study_class, output, option):
    """Those of drift_mode=0 or of the comfort standards without a mean of their own lost all their outputs, as those
    without the automatic opening of the windows."""
    monkeypatch.setitem(RESULTS, 'b', {**RESULTS['b'], f'EMS,{output}': [0.0, 1.0]})
    sim = study('a', 'b', study_class=study_class)
    sim.set_output_readers(df_output_meter=_meters(ELECTRICITY), df_output_variable=pd.DataFrame(
        {'key_value': 'EMS', 'variable_name': [output], 'frequency': 'Hourly'}))
    _set_problem(sim, minimize_outputs=[True, None])
    with pytest.warns(UserWarning, match=f"Empty outputs .*'{output}' .*{option}"):
        results = _run(sim, tmp_path).set_index('idf')
    assert 'simulation_error' not in results.columns and results.loc['a', output].isna().all()
    assert _values(results.loc['a'], ELECTRICITY) == {ELECTRICITY: {3.0}}
    assert _values(results.loc['b'], ELECTRICITY, output) == {ELECTRICITY: {7.0}, output: {1.0}}


def test_the_other_outputs_are_of_all_the_simulations():
    readers = [VariableReader('EMS', name) for name in ('Occupied Hours_Z1', 'Tout_metrics', 'Drift_Z1')]
    assert [_options_of_output(reader) for reader in (*readers, MeterReader(OPENING))] == [''] * 4


def test_an_output_of_some_options_that_the_simulation_has_in_another_way():
    """It was empty in all of them, and the message blamed the options."""
    results = {(f'EMS,{OPENING}', 'TimeStep'): result for result in _results('b').values()}

    def read(key='EMS', results=results, **arguments):
        return _reader_for_idf(VariableReader(key, OPENING, **arguments), 'b')(results)

    assert read(frequency='TimeStep') == read() == read('ems') == 11.0 and np.isnan(read(results={}))
    assert np.isnan(read('Z1', frequency='TimeStep'))
    for (key, frequency) in (('EMS', 'Hourly'), ('*', 'TimeStep')):
        with pytest.raises(KeyError, match=rf"'{frequency}'\) is not among .* which has .*{OPENING}', 'TimeStep'"):
            read(key, frequency=frequency)
    # The error of its function is that one, also if it reads all the keys or its name has other capitals
    for key in ('EMS', '*'):
        with pytest.raises(ValueError, match='it cannot reduce'):
            read(key, func=_fails)
    other = VariableReader('EMS', OPENING.lower(), frequency='TimeStep', func=_fails)
    with pytest.raises(ValueError, match='it cannot reduce'):
        _reader_for_idf(other, 'b')(results)


# ---------------------------------------------------------------------------------- the same cell of a notebook again

@BOTH_STUDIES
def test_the_same_outputs_again_with_the_names_that_besos_numbers(study, tmp_path, study_class):  # noqa: F811
    """They were others for the run, which stopped: besos changes the name of the second reader (X_1) in the problem."""
    def set_readers(*functions):
        sim.set_output_readers(df_output_meter=_meters(ELECTRICITY, ELECTRICITY, func=functions))

    sim = study('b', study_class=study_class)
    set_readers(None, largest)
    with pytest.warns(RuntimeWarning, match='Duplicate names'):
        sim.set_problem()
    set_readers(None, largest)
    names = (ELECTRICITY, f'{ELECTRICITY}_1')
    assert _values(_run(sim, tmp_path), *names) == {names[0]: {7.0}, names[1]: {4.0}}
    set_readers(largest, None)
    with pytest.raises(ValueError, match=r'set_output_readers\(\) was called again after set_problem\(\)'):
        _run(sim, tmp_path)


@BOTH_STUDIES
def test_a_reader_that_changes_while_it_reads_again(study, tmp_path, study_class):  # noqa: F811
    sim = study('b', study_class=study_class)
    sim.set_output_readers(readers=[Remembers(ELECTRICITY, name='energy')])
    _set_problem(sim)
    for _ in range(2):
        assert _values(_run(sim, tmp_path), 'energy') == {'energy': {7.0}}
        sim.set_output_readers(readers=[Remembers(ELECTRICITY, name='energy')])
    sim.set_output_readers(readers=[Remembers(GAS, name='energy')])
    with pytest.raises(ValueError, match=r'set_output_readers\(\) was called again after set_problem\(\)'):
        _run(sim, tmp_path)


class OfASession:
    """An object of the user with its session, which counts its calls."""

    def __init__(self, sim):
        self.sim, self.calls = sim, 0

    def per_area(self, result):
        self.calls += 1
        return result.data['Value'].sum() / self.sim.area


@BOTH_STUDIES
@pytest.mark.parametrize('function', ['per_area', 'partial(per_area, digits=1)', 'PerArea(sim)', 'shared.per_area'])
def test_a_cell_whose_function_uses_the_session_again(study, tmp_path, study_class, function):  # noqa: F811
    """It was another function for the run, which stopped: the session has other outputs, and changes with each run."""
    cell = f'''
def per_area(result, digits=3):
    return round(result.data['Value'].sum() / sim.area, digits)

class PerArea:
    def __init__(self, sim):
        self.sim = sim

    def __call__(self, result):
        return result.data['Value'].sum() / self.sim.area

sim.set_output_readers(df_output_meter=table.assign(func=[{function}]))
'''
    sim = study('b', study_class=study_class)
    (sim.area, shared) = (2, OfASession(sim))
    notebook = {'__name__': '__main__', 'sim': sim, 'table': _meters(GAS), 'shared': shared,
                'partial': functools.partial}
    exec(cell, notebook)
    # The session, which has the models, is not copied
    shared_copy = sim._copies_of_the_parts()['set_output_readers()'][0][1]._process
    assert function != 'shared.per_area' or shared_copy.__self__ is not shared and shared_copy.__self__.sim is sim
    _set_problem(sim)
    for _ in range(2):
        assert _values(_run(sim, tmp_path), GAS) == {GAS: {5.5}}
        exec(cell, notebook)
    if function == 'per_area':
        exec(cell.replace('sum()', 'max()'), notebook)
        with pytest.raises(ValueError, match=r'set_output_readers\(\) was called again after set_problem\(\)'):
            _run(sim, tmp_path)


@BOTH_STUDIES
def test_a_parameter_whose_function_uses_the_session_again(study, tmp_path, study_class):  # noqa: F811
    """The same, with set_parameters()."""
    cell = '''
def write(building, value):
    building['written'] = value * sim.area

sim.set_parameters(additional_params=[Parameter(
    selector=GenericSelector(set=write), value_descriptors=[RangeParameter(name='x', min_val=0, max_val=1)])])
'''
    sim = study('b', study_class=study_class)
    sim.area = 2
    notebook = {'__name__': '__main__', 'sim': sim, 'GenericSelector': GenericSelector, 'Parameter': Parameter,
                'RangeParameter': RangeParameter}
    exec(cell, notebook)
    sim.set_output_readers(df_output_meter=_meters(GAS))
    _set_problem(sim)
    for _ in range(2):
        assert _values(_run(sim, tmp_path), GAS) == {GAS: {11.0}}
        exec(cell, notebook)
    exec(cell.replace('* sim.area', '+ sim.area'), notebook)
    with pytest.raises(ValueError, match=r'set_parameters\(\) was called again after set_problem\(\)'):
        _run(sim, tmp_path)


def test_the_checkpoint_of_an_optimisation_of_an_earlier_version(study, tmp_path):  # noqa: F811
    """Its signature is another one with the same settings, and the message only spoke of these."""
    sim = study('b', study_class=OptimisationSimulation)
    sim.set_output_readers(df_output_meter=_meters(GAS))
    _set_problem(sim)
    _run(sim, tmp_path)
    arguments = dict(out_dir=str(tmp_path / 'out'), evaluations=2, population_size=2, show_progress=False)
    sim.run_optimisation(checkpoint_every_case=True, **arguments)
    checkpoint = tmp_path / 'out' / 'outputs_optimisation_checkpoint_latest.pkl'
    pd.to_pickle({**pd.read_pickle(checkpoint), 'resume_signature': 'that of accim 1.1.0'}, checkpoint)
    with pytest.warns(UserWarning, match=r'settings do not match this run \(or an earlier version of accim wrote it\)'):
        sim.run_optimisation(resume_from_checkpoint=True, **arguments)


# ------------------------------------------------------------------------- the names and the readers of the problem

@BOTH_STUDIES
def test_the_columns_of_each_kind_of_study(study, tmp_path, study_class):  # noqa: F811
    """A parametric study does not have those of the optimisations, and its outputs could not have their names."""
    def with_names(*names):
        sim = study('b', study_class=study_class)
        sim.set_output_readers(df_output_meter=_meters(*[ELECTRICITY] * len(names), name=names))
        _set_problem(sim)
        return _run(sim, tmp_path)

    of_optimisations = ['pareto-optimal', 'simulation_directory', 'simulation_output_csv_path', 'violation']
    refused = ['epw', 'idf', 'output_dir', 'simulation_error']
    if study_class is OptimisationSimulation:
        refused += of_optimisations
    else:
        assert _values(with_names(*of_optimisations), *of_optimisations) == {name: {7.0} for name in of_optimisations}
    for name in refused:
        with pytest.raises(ValueError, match=rf"The outputs \['{name}'\] have the name of another column"):
            with_names(name)


@BOTH_STUDIES
@pytest.mark.parametrize('of_the_session', [[ELECTRICITY], [ELECTRICITY, GAS], []])
def test_a_problem_of_the_user_has_its_own_readers(study, tmp_path, study_class, of_the_session):  # noqa: F811
    """The parametric runs gave the values of the outputs of set_output_readers() under the names of those of a problem
    made with besos, or read the meters with those names."""
    sim = study('b', study_class=study_class)
    if of_the_session:
        sim.set_output_readers(df_output_meter=_meters(*of_the_session))
    inputs = [Parameter(value_descriptors=[RangeParameter(name='x', min_val=0, max_val=1)])]
    sim.problem = EPProblem(inputs=inputs, outputs=[MeterReader(GAS), MeterReader(ELECTRICITY, name='E', func=largest)])
    assert _values(_run(sim, tmp_path), GAS, 'E') == {GAS: {11.0}, 'E': {4.0}}
    sim.problem = EPProblem(inputs=inputs, outputs=[GAS])
    assert _values(_run(sim, tmp_path), GAS) == {GAS: {11.0}}


# --------------------------------------------------------------------------------- what the other processes receive

def test_what_the_other_processes_may_not_find(monkeypatch):
    """The errors of the other processes did not name the class of a reader of a notebook, and the functions of the
    modules that have no name of their own there (a partial, the method of an object) gave the warning too."""
    def of_a_notebook(result):
        return 1.0

    class Tenfold(MeterReader):
        pass

    for part in (of_a_notebook, Tenfold):
        part.__module__, part.__qualname__ = '__main__', part.__name__
        monkeypatch.setattr(sys.modules['__main__'], part.__name__, part, raising=False)
    with pytest.warns(UserWarning, match=r'some outputs \(of_a_notebook, Tenfold\) are defined in a notebook') as told:
        text = _tell_what_is_of_the_session([
            {'func': functools.partial(of_a_notebook)}, {'func': largest, 'reader': Tenfold(GAS)}])
    assert text == f'{told[0].message} '
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        assert _tell_what_is_of_the_session([
            {'func': functools.partial(largest)}, {'func': Scale().scaled}, {'func': f'{__name__}:largest'},
            {'func': None, 'reader': Remembers(GAS)}]) == ''


@pytest.mark.parametrize('part', ['outputs', 'constraints', 'add_outputs'])
def test_what_an_optimisation_cannot_send_to_the_other_processes(study, tmp_path, part):  # noqa: F811
    """Its error did not name the output, or the run did not end."""
    reader = MeterReader(GAS, name='smallest gas', func=smallest)
    sim = study('b', study_class=OptimisationSimulation)
    sim.set_output_readers(df_output_meter=_meters(ELECTRICITY), readers=[reader] if part == 'outputs' else None)
    _set_problem(sim, **({'constraint_bounds': ['<=9']} if part == 'constraints' else {}),
                 **({part: [reader]} if part != 'outputs' else {}))
    with pytest.raises(ValueError, match="function of the output 'smallest gas' cannot be sent to parallel processes"):
        _run(sim, tmp_path, processes=2)
    assert _values(_run(sim, tmp_path), 'smallest gas') == {'smallest gas': {5.0}}


# ------------------------------------------------------------------------------------------------------ with EnergyPlus

@needs_energyplus
def test_the_energy_of_a_simulation_at_all_the_frequencies(tmp_path):
    """The ESO file of EnergyPlus has the words with which the readers look for their outputs, however the study writes
    them: the sum of the values of each frequency is the energy of the run period. And EnergyPlus takes for the same
    output those that the readers add to the model with other capitals."""
    from besos.evaluator import EvaluatorEP

    # ('annual' has no values in the run periods that do not reach the end of a year)
    frequencies = ['timestep', 'hourly', 'daily', 'monthly', 'runperiod', 'environment']
    sim = _simulation([_sample_model(tmp_path / 'model', days=2)], None, bypass_add_accis=True)
    sim.set_output_readers(df_output_meter=_meters(
        *['Electricity:Facility', 'electricity:facility', 'ELECTRICITY:facility'] * 2, frequency=frequencies,
        name=frequencies))
    evaluator = EvaluatorEP(problem=EPProblem(inputs=[], outputs=sim.sim_outputs), building=sim.buildings[0],
                            epw=str(EPW), out_dir=str(tmp_path / 'out'))
    energy = evaluator.eval_single([])
    assert energy[0] > 0 and energy == pytest.approx([energy[0]] * len(frequencies))
