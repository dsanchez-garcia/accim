"""The selection of the outputs, how they are written in each IDF, and their readers, without EnergyPlus."""
import warnings
from types import SimpleNamespace

import pandas as pd
import pytest

from accim.parametric_and_optimisation import main as main_module
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation, SimulationBase

# After accim, which makes besos importable in the recent versions of Python
from besos.parameters import Parameter, RangeParameter

from .test_analysis_floor_area import obj

TEMPERATURE, ENERGY = 'Zone Operative Temperature', 'Zone Total Cooling Energy'


class _Outputs(dict):
    """A model whose objects can be added and removed, as those of eppy."""

    def __init__(self, name):
        super().__init__({'Output:Variable': [], 'Output:Meter': [], 'OutputControl:Files': []})
        self.idfname = f'{name}.idf'
        self.idfobjects = self

    def newidfobject(self, key, **fields):
        key = {'OUTPUT:METER': 'Output:Meter'}.get(key, key)
        self[key].append(obj(**{'Key_Name': '', 'Key_Value': '', 'Variable_Name': '', 'Schedule_Name': '', **fields}))

    def removeidfobject(self, removed):
        for objects in self.values():
            objects[:] = [one for one in objects if one is not removed]


def _session(*names):
    session = ParametricSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    session.buildings = [_Outputs(name) for name in names]
    session.building = session.buildings[0]
    session.output_frequencies = ['hourly']
    return session


def _written(session):
    return {building.idfname[:-4]: (
        sorted((o.Key_Value, o.Variable_Name, o.Reporting_Frequency) for o in building['Output:Variable']),
        sorted((o.Key_Name, o.Reporting_Frequency) for o in building['Output:Meter']))
        for building in session.buildings}


@pytest.fixture
def selector(monkeypatch):
    variables = pd.DataFrame([(key, name, 'Hourly') for name in (TEMPERATURE, ENERGY) for key in ('Z1', 'Z2')],
                             columns=['key_value', 'variable_name', 'frequency'])
    meters = pd.DataFrame({'key_name': ['Heating:Electricity', 'Cooling:Electricity'], 'frequency': 'Hourly'})
    monkeypatch.setattr(SimulationBase, 'discover_available_outputs', lambda self, **kwargs: {
        'meters': meters, 'variables': variables, 'meta': {'source': 'testsimeplus'}})
    return SimulationBase.__new__(SimulationBase)


@pytest.mark.parametrize('variables, expected', [
    # Nothing was selected with a tuple or a text, without a message, although on_missing was 'raise'
    ((TEMPERATURE,), [('Z1', TEMPERATURE), ('Z2', TEMPERATURE)]),
    (TEMPERATURE, [('Z1', TEMPERATURE), ('Z2', TEMPERATURE)]),
    # A pair beside a name was taken for the name "('Z1', 'Zone Total Cooling Energy')"
    ([TEMPERATURE, ('Z1', ENERGY)], [('Z1', ENERGY), ('Z1', TEMPERATURE), ('Z2', TEMPERATURE)]),
    # The key of the Output:Variable objects of all the zones
    ([('*', TEMPERATURE)], [('Z1', TEMPERATURE), ('Z2', TEMPERATURE)]),
    ([('Z2', TEMPERATURE)], [('Z2', TEMPERATURE)]),
])
def test_the_variables_of_a_selection(selector, variables, expected):
    selection = selector.select_outputs(variables=variables, on_missing='raise')
    pairs = selection['variables'][['key_value', 'variable_name']]
    assert sorted(pairs.itertuples(index=False, name=None)) == sorted(expected)


def test_the_meters_of_a_selection_and_what_is_not_a_name(selector):
    # The text was split in letters
    for meters in ('heating:electricity', ('Heating:Electricity',)):
        assert selector.select_outputs(meters=meters, on_missing='raise')['meters']['key_name'].tolist() == [
            'Heating:Electricity']
    with pytest.raises(ValueError, match='Missing variables'):
        selector.select_outputs(variables=[('*', 'Other')], on_missing='raise')
    with pytest.raises(ValueError, match='must be a name or a pair'):
        selector.select_outputs(variables=[('Z1', TEMPERATURE, 'Hourly')])


def test_each_idf_gets_its_meters_and_its_variables():
    session = _session('model_a', 'model_b')
    meters = pd.DataFrame([('Heating:Electricity', 'hourly', 'model_a'), ('Cooling:Electricity', 'hourly', 'model_b'),
                           ('Cooling:Electricity', 'monthly', 'model_a')], columns=['key_name', 'frequency', 'idf'])
    variables = pd.DataFrame([('Z1', TEMPERATURE, 'hourly', 'model_a')],
                             columns=['key_value', 'variable_name', 'frequency', 'idf'])

    # The meters were given to all the IDFs, and the variables of the list, which have no IDF, to none
    session.set_output_meters_to_idf(meters, output_meters=['Fans:Electricity'], validate=False)
    session.set_output_variables_to_idf(variables, output_variables=[ENERGY], validate=False)

    written = _written(session)
    assert [(name, frequency.lower()) for (name, frequency) in written['model_a'][1]] == [
        ('COOLING:ELECTRICITY', 'monthly'), ('FANS:ELECTRICITY', 'hourly'), ('HEATING:ELECTRICITY', 'hourly')]
    assert [name for (name, _) in written['model_b'][1]] == ['COOLING:ELECTRICITY', 'FANS:ELECTRICITY']
    assert written['model_a'][0] == [('*', ENERGY, 'Hourly'), ('Z1', TEMPERATURE, 'Hourly')]
    assert written['model_b'][0] == [('*', ENERGY, 'Hourly')]


def test_the_preflight_compares_each_idf_with_its_outputs():
    session = _session('model_a', 'model_b')
    meters = pd.DataFrame([('Heating:Electricity', 'hourly', 'model_a'), ('Cooling:Electricity', 'hourly', 'model_b')],
                          columns=['key_name', 'frequency', 'idf'])
    report = session.apply_outputs_preflight(df_meters_sel=meters, validate_before_apply=False)
    for name in ('model_a', 'model_b'):
        found = report['verification']['meters']['by_idf'][name]
        assert (found['actual'], found['missing_in_idf'], found['extra_in_idf']) == (1, [], [])
    # It left the outputs of the IDFs, without a message
    with pytest.raises(ValueError, match="clean_mode must be 'none', 'meters_vars' or 'all', not 'variables'"):
        session.apply_outputs_preflight(df_meters_sel=meters, clean_mode='variables', validate_before_apply=False)


def test_an_empty_replacement_removes_the_outputs():
    session = _session('model_a')
    session.set_output_meters_to_idf(output_meters=['Fans:Electricity'], validate=False)
    session.set_output_variables_to_idf(output_variables=[ENERGY], validate=False)
    with pytest.warns(UserWarning, match='removed all existing Output:Variable'):
        session.set_output_variables_to_idf(output_variables=[], mode='replace')
    with pytest.warns(UserWarning, match='removed all existing Output:Meter'):
        session.set_output_meters_to_idf(output_meters=[], mode='replace')
    assert _written(session) == {'model_a': ([], [])}


@pytest.mark.parametrize('scope, told', [('all', True), ('first', False)])
def test_the_list_of_the_rdd_file_is_that_of_one_model(tmp_path, monkeypatch, scope, told):
    monkeypatch.chdir(tmp_path)

    def simulate(*args, out_dir, **kwargs):
        (tmp_path / out_dir).mkdir()
        for name in ('eplusout.rdd', 'eplusout.mdd'):
            (tmp_path / out_dir / name).write_text('new', encoding='utf-8')

    monkeypatch.setattr('besos.eplus_funcs.run_building', simulate)
    monkeypatch.setattr(main_module, 'get_rdd_file_as_df', lambda out_dir: pd.DataFrame(
        {'key_value': ['*'], 'variable_name': [TEMPERATURE], 'frequency': ['Hourly']}))
    monkeypatch.setattr(main_module, 'get_mdd_file_as_df', lambda out_dir: pd.DataFrame(
        {'meter_name': ['Heating:Electricity'], 'frequency': ['Hourly']}))
    session = _session('a', 'b')
    monkeypatch.setattr(session, '_prepare_reduced_testsim_building', lambda **kwargs: (session.buildings[0], None))
    monkeypatch.setattr(session, '_ensure_output_variable_dictionary_for_building', lambda **kwargs: None)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        found = session.discover_available_outputs(prefer='rdd_mdd', idf_scope=scope, refresh=True)

    assert found['variables']['variable_name'].tolist() == [TEMPERATURE]
    assert any('only the first of the 2 IDFs' in str(warning.message) for warning in caught) is told


def test_the_readers_of_tables_put_together():
    # The labels of the index of two tables put together with pd.concat are repeated: "The truth value of a Series is
    # ambiguous"
    variables = pd.concat([pd.DataFrame({'key_value': [key], 'variable_name': [TEMPERATURE], 'frequency': ['Hourly'],
                                         'name': [f'{TEMPERATURE} {key}']}) for key in ('Z1', 'Z2')])
    meters = pd.concat([pd.DataFrame({'key_name': [name], 'frequency': ['Hourly'], 'func': [sum]})
                        for name in ('Heating:Electricity', 'Cooling:Electricity')])
    session = _session('model_a')
    session.set_output_readers(df_output_variable=variables, df_output_meter=meters)
    assert [reader.name for reader in session.sim_outputs] == [
        'Heating:Electricity', 'Cooling:Electricity', f'{TEMPERATURE} Z1', f'{TEMPERATURE} Z2']
    assert variables.index.tolist() == [0, 0] and 'output_name' not in variables.columns


# ------------------------------------------------------------------------------ the names of the outputs of the zones

def _of_two_zones(session, minimize_outputs=None, **columns):
    """The names of the outputs of the results, with the temperature of two zones and the energy of one of them."""
    variables = pd.DataFrame({'key_value': ['BLOCK1:ZONE1', 'BLOCK1:ZONE2', 'BLOCK1:ZONE1'],
                              'variable_name': [TEMPERATURE, TEMPERATURE, ENERGY], 'frequency': 'Hourly', **columns})
    meters = pd.DataFrame({'key_name': ['Heating:Electricity'], 'frequency': 'Hourly'})
    session.set_output_readers(df_output_variable=variables, df_output_meter=meters)
    session.parameters_list = [Parameter(value_descriptors=[RangeParameter(name='x', min_val=0, max_val=1)])]
    with warnings.catch_warnings():
        warnings.simplefilter('error')  # besos tells the names that it changes
        session.set_problem(minimize_outputs=minimize_outputs)
    return session.problem.names('outputs') + [reader.name for reader in session.problem.add_outputs]


@pytest.mark.parametrize('columns, expected', [
    # The two temperatures were 'Zone Operative Temperature' and 'Zone Operative Temperature_1'
    ({}, ['Heating:Electricity', f'{TEMPERATURE}_BLOCK1:ZONE1', f'{TEMPERATURE}_BLOCK1:ZONE2', ENERGY]),
    # Only the outputs without a name get one, and only if theirs is repeated
    ({'name': ['T of the living room', None, 'E']}, ['Heating:Electricity', 'T of the living room', TEMPERATURE, 'E']),
    ({'name': [TEMPERATURE, float('nan'), '']},
     ['Heating:Electricity', TEMPERATURE, f'{TEMPERATURE}_BLOCK1:ZONE2', ENERGY]),
])
def test_the_same_variable_of_two_zones_has_the_name_of_each_zone(columns, expected):
    assert _of_two_zones(_session('model_a'), **columns) == expected


def test_the_same_variable_of_two_zones_that_an_optimisation_only_shows():
    """besos does not number the names of the outputs that are not objectives: the second zone replaced the first."""
    session = OptimisationSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    shown = [f'{TEMPERATURE}_BLOCK1:ZONE1', f'{TEMPERATURE}_BLOCK1:ZONE2']
    assert _of_two_zones(session, minimize_outputs=[True, None, None, True]) == ['Heating:Electricity', ENERGY, *shown]
    evaluator = SimpleNamespace(problem=session.problem, _optimisation_eval_records=[
        {'inputs': (0.5,), 'results': (10.0, 30.0), 'sim_dir': None, 'add_outputs_values': (21.0, 25.0)}])
    results = session._build_full_optimisation_outputs_df(evaluator, epwname='Seville')
    assert results[shown].values.tolist() == [[21.0, 25.0]]
