"""The readers of the outputs of a class of the user, their functions, the outputs that only some simulations of a
study have, and the problem of a study whose outputs or parameters were set again.

The simulations are those of the worker and of the evaluators of besos, with made-up results instead of EnergyPlus
(``study``).
"""
import pickle
import warnings

import pandas as pd
import pytest

import accim.parametric_and_optimisation.checkpoints as checkpoints
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation
from accim.parametric_and_optimisation.worker import (
    _check_readers_can_be_sent, _reader_from_spec, _resolve_output_func, _serialize_output_func,
)

# After accim, which makes besos importable in the recent versions of Python
from besos.IO_Objects import Objective
from besos.objectives import MeterReader, VariableReader
from besos.parameters import Parameter, RangeParameter

from .test_output_readers_of_several_idfs import (  # noqa: F401
    ELECTRICITY, GAS, RESULTS, _results, _set_problem, largest, study,
)


class Times(MeterReader):
    """A meter multiplied by a factor, which counts how many times it has read."""

    def __init__(self, *args, factor=2, **kwargs):
        super().__init__(*args, **kwargs)
        self.factor = factor
        self.read = 0

    def __call__(self, results):
        self.read += 1
        return self.factor * super().__call__(results) + 100 * (self.read - 1)


class Doubled(VariableReader):
    def __call__(self, results):
        return 2 * super().__call__(results)


class Ratio(Objective):
    """The ratio of two meters, which is not a reader of one output."""

    def setup(self, building):
        building['Output:Meter'].update({name: {'key_name': name} for name in (ELECTRICITY, GAS)})

    def __call__(self, results):
        (of_electricity, of_gas) = (results[(name, 'Hourly')].data['Value'].sum() for name in (ELECTRICITY, GAS))
        return of_electricity / of_gas


class Scale:
    def __init__(self, factor):
        self.factor = factor

    def scaled(self, result):
        return self.factor * result.data['Value'].sum()

    @classmethod
    def of_class(cls, result):
        return result.data['Value'].min()

    @staticmethod
    def of_nothing(result):
        return result.data['Value'].max()


smallest = lambda result: result.data['Value'].min()  # noqa: E731 (a function without a name of its own)


def _parametric(sim, tmp_path, **kwargs):
    plan = pd.DataFrame({'x': [0.25, 0.5]})
    return sim.run_parametric_simulation(out_dir=str(tmp_path / 'out'), **{'processes': 1, 'df': plan, **kwargs})


def _optimise(sim, tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return sim.run_optimisation(out_dir=str(tmp_path / 'optim'), evaluations=2, population_size=2, processes=1,
                                    show_progress=False, keep_sim_files='none')


# --------------------------------------------------------------------------------------- the readers and the functions

def test_the_readers_of_a_class_of_the_user_read_in_their_own_way(study, tmp_path):  # noqa: F811
    """A parametric run read the output of a subclass of MeterReader as MeterReader does, without a warning, and could
    not read that of any other class."""
    readers = [Times(ELECTRICITY, name='twice'), Times(ELECTRICITY, factor=3, name='three times'), Ratio(name='ratio')]
    sim = study('b')
    sim.set_output_readers(df_output_meter=pd.DataFrame({'key_name': [GAS], 'frequency': 'Hourly'}), readers=readers)
    _set_problem(sim)
    results = _parametric(sim, tmp_path)
    assert results[[GAS, 'twice', 'three times', 'ratio']].to_numpy().tolist() == [[11.0, 14.0, 21.0, 7 / 11]] * 2
    # Each simulation has a copy of them, as those of several processes, and the study can go on
    assert [reader.read for reader in readers[:2]] == [0, 0]
    assert _parametric(sim, tmp_path)['twice'].tolist() == [14.0, 14.0]

    # What the other processes receive
    specs = pickle.loads(pickle.dumps(sim._serialize_problem_outputs()))
    assert [_reader_from_spec(spec, 'b')(_results('b')) for spec in specs] == [11.0, 14.0, 21.0, 7 / 11]


def test_the_optimisations_read_them_in_the_same_way(study, tmp_path):  # noqa: F811
    sim = study('b', study_class=OptimisationSimulation)
    sim.set_output_readers(readers=[Ratio(name='ratio')])
    _set_problem(sim, minimize_outputs=[True])
    assert set(_optimise(sim, tmp_path)['ratio']) == {7 / 11}


@pytest.mark.parametrize('function, by_name, value', [
    (largest, True, 4.0), (Scale.of_nothing, True, 4.0), (Scale.of_class, True, 3.0),
    # Their names give back another function, or none: all the simulations failed
    (Scale(10).scaled, False, 70.0), (smallest, False, 3.0),
])
def test_the_functions_of_the_outputs(study, tmp_path, function, by_name, value):  # noqa: F811
    sent = _serialize_output_func(function)
    assert isinstance(sent, str) is by_name and _resolve_output_func(sent) == function
    sim = study('b')
    sim.set_output_readers(df_output_meter=pd.DataFrame(
        {'key_name': [ELECTRICITY], 'frequency': 'Hourly', 'func': [function]}))
    _set_problem(sim)
    results = _parametric(sim, tmp_path)
    assert 'simulation_error' not in results.columns and results[ELECTRICITY].tolist() == [value] * 2


@pytest.mark.parametrize('columns, readers', [({'func': [smallest]}, []), ({}, [Times(ELECTRICITY, func=smallest)])])
def test_what_the_other_processes_cannot_receive(study, tmp_path, columns, readers):  # noqa: F811
    """Each batch was tried three times, and the message said that it could be a transient error."""
    sim = study('b')
    table = pd.DataFrame({'key_name': [GAS], 'frequency': 'Hourly', **columns})
    sim.set_output_readers(df_output_meter=table, readers=readers)
    _set_problem(sim)
    with pytest.raises(ValueError, match='cannot be sent to parallel processes') as error:
        _parametric(sim, tmp_path, processes=2)
    assert (GAS if columns else ELECTRICITY) in str(error.value) and 'processes=1' in str(error.value)
    assert 'simulation_error' not in _parametric(sim, tmp_path).columns
    # Those that they can
    _check_readers_can_be_sent([{'func': f'{__name__}:largest'}, {'func': None}, {'func': Scale(10).scaled},
                                {'reader': Times(ELECTRICITY)}])


OPENING, TRIED = 'Automatic Opening Factor_Z1', 'Window Decision_Z1'


@pytest.fixture
def study_with_openings(study, monkeypatch):  # noqa: F811
    """A study in which only the simulations of the model b have the automatic opening of the windows."""
    monkeypatch.setitem(RESULTS, 'b', {**RESULTS['b'], f'EMS,{OPENING}': [0.0, 1.0]})

    def make(study_class=ParametricSimulation, readers=None):
        sim = study('a', 'b', study_class=study_class)
        table = pd.DataFrame({'key_value': 'EMS', 'variable_name': [OPENING, TRIED], 'frequency': 'Hourly'})
        sim.set_output_readers(df_output_meter=pd.DataFrame({'key_name': [ELECTRICITY], 'frequency': 'Hourly'}),
                               df_output_variable=None if readers else table, readers=readers)
        return sim

    return make


def test_the_outputs_that_only_some_options_have(study_with_openings, tmp_path):
    """The simulations without the automatic opening, such as those of hvac_mode=1, failed and lost all their outputs if
    the study read the opening of the windows, which the available outputs of its model have."""
    sim = study_with_openings()
    _set_problem(sim)
    with pytest.warns(UserWarning) as told:
        results = _parametric(sim, tmp_path)
    [text] = [str(warning.message) for warning in told if 'Empty outputs' in str(warning.message)]
    assert f"'{OPENING}' (in 2 of the 4 simulations); '{TRIED}' (in 4 of the 4 simulations)" in text
    assert 'simulation_error' not in results.columns and results['idf'].tolist() == ['a', 'a', 'b', 'b']
    assert results[ELECTRICITY].tolist() == [3.0, 3.0, 7.0, 7.0]
    assert results[OPENING].fillna(-1).tolist() == [-1, -1, 1.0, 1.0] and results[TRIED].isna().all()


def test_those_of_an_optimisation_are_not_objectives(study_with_openings, tmp_path):
    def optimise(objective):
        sim = study_with_openings(OptimisationSimulation)
        names = [reader.name for reader in sim.sim_outputs]
        _set_problem(sim, minimize_outputs=[True if name == objective else None for name in names])
        return _optimise(sim, tmp_path).set_index('idf')

    results = optimise(ELECTRICITY)
    assert 'simulation_error' not in results.columns and results.loc['a', OPENING].isna().all()
    assert set(results.loc['b', OPENING]) == {1.0}
    assert optimise(OPENING).loc['a', 'simulation_error'].str.contains(OPENING).all()


def test_those_of_a_reader_of_the_user(study_with_openings, tmp_path):
    for study_class in (ParametricSimulation, OptimisationSimulation):
        sim = study_with_openings(study_class, readers=[Doubled('EMS', OPENING, frequency='Hourly', name='opening')])
        _set_problem(sim, minimize_outputs=[True, None])
        results = (_optimise if study_class is OptimisationSimulation else _parametric)(sim, tmp_path).set_index('idf')
        assert 'simulation_error' not in results.columns and results.loc['a', 'opening'].isna().all()
        assert set(results.loc['b', 'opening']) == {2.0}


def test_the_signature_of_a_reader_of_the_user():
    """Two readers of the same class and name could read in two ways, and a resume took one for the other."""
    class Other(Times):
        def __call__(self, results):
            return 1 + super().__call__(results)

    def signature(cls, **arguments):
        return checkpoints._reader_signature(cls(ELECTRICITY, name='energy', **arguments))

    signatures = [signature(Times), signature(Times, factor=3), signature(Other), signature(MeterReader)]
    assert all(one != other for (number, one) in enumerate(signatures) for other in signatures[:number])
    assert signatures[:2] == [signature(Times), signature(Times, factor=3)]


# ------------------------------------------------------------------------------------------- a problem that is not up to date

def _parameters(highest):
    return [Parameter(value_descriptors=[RangeParameter(name='x', min_val=0, max_val=highest)])]


@pytest.mark.parametrize('study_class', [ParametricSimulation, OptimisationSimulation])
def test_the_outputs_that_are_set_again_after_the_problem(study, tmp_path, study_class):  # noqa: F811
    """A parametric run gave the values of the new outputs under the names of the old ones."""
    def set_readers(*names):
        sim.set_output_readers(df_output_meter=pd.DataFrame({'key_name': names, 'frequency': 'Hourly'}))

    run = _parametric if study_class is ParametricSimulation else _optimise
    sim = study('b', study_class=study_class)
    set_readers(ELECTRICITY)
    _set_problem(sim)
    assert set(run(sim, tmp_path)[ELECTRICITY]) == {7.0}
    for names in ([GAS], [ELECTRICITY, GAS]):
        set_readers(*names)
        with pytest.raises(ValueError, match=r'set_output_readers\(\) was called again after set_problem\(\)'):
            run(sim, tmp_path)
    # A plan does not depend on the outputs, and the same ones again are not others
    sim.sampling_full_factorial(level=2)
    set_readers(ELECTRICITY)
    assert set(run(sim, tmp_path)[ELECTRICITY]) == {7.0}
    set_readers(GAS)
    _set_problem(sim)
    assert set(run(sim, tmp_path)[GAS]) == {11.0}


@pytest.mark.parametrize('sampling, arguments', [
    ('sampling_full_factorial', {'level': 2}), ('sampling_lhs', {'num_samples': 4}),
    ('sampling_sobol', {'num_samples': 2}), ('sampling_morris', {'num_samples': 2})])
def test_the_parameters_that_are_set_again_after_the_problem(study, tmp_path, sampling, arguments):  # noqa: F811
    """The samplings drew their plans in the ranges of before."""
    sim = study('b')
    sim.set_output_readers(df_output_meter=pd.DataFrame({'key_name': [ELECTRICITY], 'frequency': 'Hourly'}))
    _set_problem(sim)
    sim.parameters_list = _parameters(1)
    getattr(sim, sampling)(**arguments)
    assert sim.parameters_values_df['x'].max() <= 1
    sim.parameters_list = _parameters(10)
    for method in (lambda: getattr(sim, sampling)(**arguments), lambda: _parametric(sim, tmp_path)):
        with pytest.raises(ValueError, match=r'set_parameters\(\) was called again after set_problem\(\)'):
            method()
    _set_problem(sim)
    getattr(sim, sampling)(**arguments)
    assert sim.parameters_values_df['x'].max() > 1


def _of(meter, name=None, **kwargs):
    return MeterReader(meter, name=name or meter, frequency='Hourly', **kwargs)


@pytest.mark.parametrize('study_class', [ParametricSimulation, OptimisationSimulation])
@pytest.mark.parametrize('shown, constraint, expected', [
    # The reading of another column is there already
    (_of(ELECTRICITY), None, {ELECTRICITY: 7.0}),
    (_of(GAS), _of(GAS), {ELECTRICITY: 7.0, GAS: 11.0}),
    # Another one with its name took its place without a message, or stopped the optimisation at its end
    (_of(ELECTRICITY, func=largest), None, ELECTRICITY),
    (_of(GAS, func=largest), _of(GAS), GAS),
    (_of(GAS, name='x'), None, 'x'),
    (_of(GAS, name='epw'), None, 'epw'),
    (_of(GAS, name='another'), None, {ELECTRICITY: 7.0, 'another': 11.0}),
], ids=['the same', 'the constraint', 'another function', 'not the constraint', 'parameter', 'epw', 'another name'])
def test_the_outputs_with_the_name_of_another_column(study, tmp_path, study_class, shown, constraint, expected):  # noqa: F811
    sim = study('b', study_class=study_class)
    sim.sim_outputs = [_of(ELECTRICITY)]
    given = dict(add_outputs=[shown], **(dict(constraints=[constraint], constraint_bounds=['<=100']) if constraint else {}))
    if study_class is ParametricSimulation and constraint is not None:
        # Its results do not have the constraints, so nothing else has their names
        expected = {ELECTRICITY: 7.0, GAS: 6.0 if expected == GAS else 11.0}
    if isinstance(expected, str):
        with pytest.raises(ValueError, match=rf"The outputs \['{expected}'\] have the name of another column"):
            sim.set_problem(**given)
        assert getattr(sim, 'problem', None) is None
        return
    _set_problem(sim, **given)
    results = _optimise(sim, tmp_path) if study_class is OptimisationSimulation else _parametric(sim, tmp_path)
    assert {name: set(results[name]) for name in expected} == {name: {value} for (name, value) in expected.items()}


def test_the_outputs_with_the_name_of_a_column_of_accim(study):  # noqa: F811
    sim = study('b')
    sim.sim_outputs = [_of(ELECTRICITY, name='idf')]
    with pytest.raises(ValueError, match=r"The outputs \['idf'\] have the name of another column"):
        sim.set_problem()


def test_a_problem_of_the_user_is_not_compared(study, tmp_path):  # noqa: F811
    from besos.problem import EPProblem

    sim = study('b')
    sim.set_output_readers(df_output_meter=pd.DataFrame({'key_name': [ELECTRICITY], 'frequency': 'Hourly'}))
    _set_problem(sim)
    sim.problem = EPProblem(inputs=_parameters(5), outputs=sim.sim_outputs)
    sim.parameters_list = _parameters(10)
    assert _parametric(sim, tmp_path)[ELECTRICITY].tolist() == [7.0, 7.0]
