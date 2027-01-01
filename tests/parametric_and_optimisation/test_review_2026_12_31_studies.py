"""Tests of what the review of 2026-12-31 of the parametric module found in the definition of the studies."""
import numpy as np
import pandas as pd
import pytest

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation import sampling_plans
from accim.parametric_and_optimisation.main import ParametricSimulation, SimulationBase
from accim.parametric_and_optimisation.parameters import accis_parameter

# After accim, which makes besos importable in the recent versions of Python
from besos.objectives import MeterReader
from besos.parameters import CategoryParameter, FieldSelector, GenericSelector, Parameter, RangeParameter
from besos.problem import EPProblem

from .test_parametric_plan import _FakeIDF, _make_lightweight_parametric


# --------------------------------------------------------------------------------- the parameters

def _thickness(descriptor):
    return Parameter(selector=FieldSelector('Material', 'Wall', 'Thickness'), value_descriptors=descriptor)


@pytest.mark.parametrize('descriptor, options', [(CategoryParameter([0.1, 0.2], name='thickness'), True),
                                                 (RangeParameter(0.1, 0.2, name='thickness'), False)])
@pytest.mark.parametrize('of_accim', [None, {}])
def test_a_study_with_its_own_parameters_only(descriptor, options, of_accim):
    # "All Descriptors are not CategoryParameters or RangeParameters", although they were
    sim = _make_lightweight_parametric()
    parameter = _thickness(descriptor)
    sim.set_parameters(of_accim, additional_params=[parameter])
    assert sim.parameters_list == [parameter]
    assert (sim.descriptors_has_options, sim.descriptors_has_range) == (options, not options)


@pytest.mark.parametrize('of_accim, descriptor', [
    ({'cooling_offset': [0, 1]}, RangeParameter(0.1, 0.2, name='thickness')),
    ({'cooling_offset': (0, 1)}, CategoryParameter([0.1, 0.2], name='thickness')),
    ({'cooling_offset': (0, 1), 'heating_offset': [0, 1]}, None),
])
def test_the_options_and_the_ranges_do_not_mix(of_accim, descriptor):
    additional = None if descriptor is None else [_thickness(descriptor)]
    with pytest.raises(TypeError, match='give options to every parameter'):
        _make_lightweight_parametric().set_parameters(of_accim, additional_params=additional)


def test_a_study_without_parameters():
    for additional in (None, []):
        sim = _make_lightweight_parametric()
        sim.set_parameters(additional_params=additional)
        assert sim.parameters_list == [] and not sim.descriptors_has_options and not sim.descriptors_has_range


# --------------------------------------------------------------------------------- the plan

@pytest.mark.parametrize('column', ['epw', 'idf'])
def test_a_plan_with_an_empty_weather_file_or_model(column):
    # "'float' object has no attribute 'split'", or a simulation of a model called 'nan'
    sim = _make_lightweight_parametric()
    sim.buildings = [_FakeIDF('a.idf'), _FakeIDF('b.idf')]
    plan = pd.DataFrame({'x': [1, 2, 3], 'epw': 'Test.epw', 'idf': ['a', 'b', 'a']})
    plan.loc[1, column] = np.nan
    with pytest.raises(ValueError, match=rf"The column '{column}' of df is empty in 1 of its rows .*\[1\]"):
        sim._prepare_dataframe_for_buildings(df=plan, epws=['Test.epw'])


def test_the_column_of_the_model_is_not_needed_with_one():
    sim = ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=None, bypass_add_accis=True)
    sim.problem = _make_lightweight_parametric().problem
    sim.buildings = [_FakeIDF('a.idf')]
    sim.building = sim.buildings[0]
    grouped = sim._prepare_dataframe_for_buildings(df=pd.DataFrame({'x': [1, 2], 'idf': ['a', None]}),
                                                   epws=['Test.epw'])
    assert [list(table['x']) for table in grouped.values()] == [[1, 2]]


@pytest.mark.parametrize('names', [('Office.idf', 'office.idf'), ('a/OFFICE.idf', 'b/office.idf')])
def test_two_models_whose_names_differ_in_the_case_of_their_letters(names):
    # On Windows, both rows of a study had the results of the second one
    sim = _make_lightweight_parametric()
    sim.buildings = [_FakeIDF(name) for name in names]
    with pytest.raises(ValueError, match='only differ in the case of their letters'):
        sim._get_buildings_by_idf()


@pytest.mark.parametrize('name', ['air_velocity', 'Category'])
def test_a_parameter_of_the_user_with_the_name_of_one_of_accim(name):
    # The parametric simulations wrote that of accim, and never this one, without a message
    own = _thickness(RangeParameter(0.1, 0.2, name=name))
    with pytest.raises(ValueError, match=f"The parameter '{name}' of additional_params has the name of one of accim"):
        _make_lightweight_parametric().set_parameters({'custom_slope': (0, 1)}, additional_params=[own])
    # Also in a problem that the user makes
    sim = _make_lightweight_parametric()
    sim.problem = type('Problem', (), {'parameters': [own]})()
    with pytest.raises(ValueError, match='has the name of one of accim'):
        sim._get_additional_problem_parameters()


def test_the_parameters_of_accim_can_be_additional_ones():
    parameter = accis_parameter('air_velocity', (0.1, 0.9))
    sim = _make_lightweight_parametric()
    sim.set_parameters(additional_params=[parameter])
    assert sim.parameters_list == [parameter] and sim._get_additional_problem_parameters() == []


def test_the_results_of_a_csv_file_do_not_take_the_weather_files_of_the_session(tmp_path):
    pd.DataFrame({'x': [1.0], 'energy': [2.0], 'epw': ['Test']}).to_csv(tmp_path / 'results.csv', index=False)
    sim = _make_lightweight_parametric()
    sim.load_outputs_parametric(csv_path=str(tmp_path / 'results.csv'))
    assert sim.epws == ['Test.epw']


# --------------------------------------------------------------------------------- the resumes

def _sampled(ranges, tmp_path, monkeypatch, sampling='sampling_lhs', **kwargs):
    """A study of two parameters in the given ranges, with its plan drawn, and the values that it simulates."""
    simulated = []

    def worker(*args, **kwargs):
        simulated.append(args[10]['x'])
        return {'energy': args[10]['x'], 'epw': args[2], 'idf': args[3], **args[10]}

    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', worker)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.chdir(tmp_path)
    sim = _make_lightweight_parametric()
    sim.parameters_list = [_parameter_of_nothing(name, lowest, highest) for name, (lowest, highest) in ranges.items()]
    sim.descriptors_has_range, sim.descriptors_has_options = True, False
    sim.problem = EPProblem(inputs=sim.parameters_list, outputs=[MeterReader('Electricity:Facility', name='energy')])
    getattr(sim, sampling)(num_samples=4, **kwargs)
    return sim, simulated


def _parameter_of_nothing(name, lowest, highest):
    return Parameter(selector=GenericSelector(set=_nothing), value_descriptors=RangeParameter(lowest, highest, name=name))


def _nothing(building, value):
    pass


def _run_and_keep(sim, tmp_path, resume):
    return sim.run_parametric_simulation(out_dir=str(tmp_path / 'out'), processes=1, checkpoint_every_batch=True,
                                         resume_from_checkpoint=resume, keep_dirs=False)


@pytest.mark.parametrize('sampling', ['sampling_lhs', 'sampling_sobol', 'sampling_morris'])
def test_a_resume_with_other_ranges_does_not_take_the_plan_of_the_checkpoint(tmp_path, monkeypatch, sampling):
    # It went on with the values of the ranges of before, and simulated none of the new ones
    first, _ = _sampled({'x': (0, 1), 'y': (0, 1)}, tmp_path, monkeypatch, sampling)
    _run_and_keep(first, tmp_path, resume=False)
    again, simulated = _sampled({'x': (0, 1), 'y': (0, 1)}, tmp_path, monkeypatch, sampling)
    with pytest.warns(UserWarning, match='ORIGINAL sampling plan stored in the checkpoint'):
        results = _run_and_keep(again, tmp_path, resume=True)
    assert simulated == [] and results['x'].tolist() == first.outputs_param_simulation['x'].tolist()
    other, simulated = _sampled({'x': (5, 6), 'y': (0, 1)}, tmp_path, monkeypatch, sampling)
    with pytest.raises(ValueError, match='the ranges of the parameters or the m-n filter'):
        _run_and_keep(other, tmp_path, resume=True)
    assert simulated == []


def test_a_resume_with_other_ranges_and_a_checkpoint_that_does_not_say_them(tmp_path, monkeypatch):
    # That of an earlier version: its values say whether they can be of the ranges of now
    first, _ = _sampled({'x': (0, 1), 'y': (0, 1)}, tmp_path, monkeypatch)
    plan = first.parameters_values_df
    del plan.attrs[sampling_plans.DOMAIN_ATTR]
    for ranges, same in (({'x': (0, 1), 'y': (0, 1)}, True), ({'x': (0, 0.4), 'y': (0, 1)}, False)):
        sim, _ = _sampled(ranges, tmp_path, monkeypatch)
        assert sim._is_drawn_as(sim.parameters_values_df, plan) is same


def test_a_resume_with_another_mn_filter(tmp_path, monkeypatch):
    study = _sampled({'x': (0, 1)}, tmp_path, monkeypatch)[0]
    plan = study.parameters_values_df
    study.mn_filter = {'band': (0.1, 0.2)}
    study.parameters_values_df = plan.copy()
    study.parameters_values_df.attrs[sampling_plans.DOMAIN_ATTR] = study._domain_of_plan('inside')
    assert not study._is_drawn_as(study.parameters_values_df, plan)
    assert study._is_drawn_as(study.parameters_values_df, study.parameters_values_df.copy())


def test_the_files_of_the_schedules_are_part_of_a_simulation(tmp_path):
    # A resume took the results of before with another content of these files
    schedule = tmp_path / 'occupancy.csv'
    schedule.write_text('1\n0\n')
    building = _FakeIDF('a.idf')
    building.idfobjects = {'SCHEDULE:FILE': [type('Schedule', (), {'File_Name': str(schedule)})()]}
    before = SimulationBase._schedule_files_digests(building)
    [(name, digest)] = before['schedule_files']
    assert name == 'occupancy.csv' and digest
    schedule.write_text('1\n1\n')
    assert SimulationBase._schedule_files_digests(building) != before
    schedule.unlink()
    assert SimulationBase._schedule_files_digests(building) == {'schedule_files': [('occupancy.csv', None)]}
    # The signatures of the models without them are those of before
    building.idfobjects = {'SCHEDULE:FILE': []}
    assert SimulationBase._schedule_files_digests(building) == {}
    assert SimulationBase._schedule_files_digests(_FakeIDF('b.idf')) == {}


# --------------------------------------------------------------------------------- the merge

def _with_results(**tables):
    sim = _make_lightweight_parametric()
    for frequency, table in tables.items():
        setattr(sim, 'outputs_param_simulation' + ('' if frequency == 'results' else f'_{frequency}'), table)
    return sim


def _energy(*values, column='Electricity:Facility'):
    return pd.DataFrame({'x': range(len(values)), column: values, 'idf': 'a', 'epw': 'Test'})


@pytest.mark.parametrize('normalised', [0, 1])
@pytest.mark.parametrize('how', ['one', 'list', 'all'])
def test_the_merge_of_results_in_other_units(normalised, how):
    # The energy was in two columns, each one empty in the rows of the other session
    sessions = [_with_results(results=_energy(3.6e6, 7.2e6)) for _ in range(2)]
    for session in sessions:
        session.building_floor_area = 10.0
    sessions[normalised].normalize_outputs(df_types=['parametric'])
    with pytest.raises(ValueError, match='outputs_param_simulation to kWh/m2 in some of the sessions'):
        if how == 'all':
            ParametricSimulation.merge_all(sessions, inplace=True)
        else:
            sessions[0].merge(sessions[1] if how == 'one' else [sessions[1]], inplace=True)
    assert len(sessions[0].outputs_param_simulation) == 2
    sessions[1 - normalised].normalize_outputs(df_types=['parametric'])
    merged = sessions[0].merge(sessions[1])
    assert merged.outputs_param_simulation['Electricity:Facility_kWh/m2'].tolist() == pytest.approx([0.1, 0.2] * 2)
    assert merged._is_df_type_normalized('parametric')


def _normalised(sim, tmp_path=None):
    """The session with its results in kWh/m2, or a new one that loads them from the CSV file of the first."""
    sim.building_floor_area = 10.0
    sim.normalize_outputs(df_types=['parametric'])
    if tmp_path is None:
        return sim
    sim.outputs_param_simulation.to_csv(tmp_path / 'saved.csv', index=False)
    loaded = _with_results()
    loaded.load_outputs_parametric(csv_path=str(tmp_path / 'saved.csv'))
    return loaded


@pytest.mark.parametrize('loaded_first', [False, True])
def test_the_merge_of_results_normalised_in_another_session(loaded_first, tmp_path):
    # The loaded ones were said to be in J, and converting them did nothing. The hourly values stay in J in both
    results = _energy(3.6e6, 7.2e6).assign(**{'Heating:Electricity [J](Hourly)': [[1.0] * 24] * 2})
    loaded = _normalised(_with_results(results=results.copy()), tmp_path)
    sessions = [_normalised(_with_results(results=results.copy())), loaded][::-1 if loaded_first else 1]
    merged = sessions[0].merge(sessions[1])
    assert merged.outputs_param_simulation['Electricity:Facility_kWh/m2'].tolist() == pytest.approx([0.1, 0.2] * 2)
    assert merged._is_df_type_normalized('parametric')
    # Those in J, before or after them, had the energy in two columns, each one empty in the rows of the other
    sessions = [_with_results(results=_energy(3.6e6)), loaded][::-1 if loaded_first else 1]
    with pytest.raises(ValueError, match='outputs_param_simulation to kWh/m2 in some of the sessions'):
        sessions[0].merge(sessions[1])
    # Nor are they in kWh/m2 with a column in J added to them
    loaded.outputs_param_simulation['Fans:Electricity'] = 3.6e6
    sessions = [_normalised(_with_results(results=_energy(3.6e6))), loaded][::-1 if loaded_first else 1]
    with pytest.raises(ValueError, match='outputs_param_simulation to kWh/m2 in some of the sessions'):
        sessions[0].merge(sessions[1])


@pytest.mark.parametrize('normalised_first', [False, True])
def test_the_merge_of_normalised_results_and_others_without_energy(normalised_first):
    # They were said to be in J, and normalize_outputs() has nothing to convert in them
    sessions = [_with_results(results=_energy(5.0, column='cost')), _normalised(_with_results(results=_energy(3.6e6)))]
    sessions = sessions[::-1 if normalised_first else 1]
    merged = sessions[0].merge(sessions[1])
    assert merged.outputs_param_simulation['Electricity:Facility_kWh/m2'].dropna().tolist() == pytest.approx([0.1])
    assert merged.outputs_param_simulation['cost'].dropna().tolist() == [5.0]
    assert merged._is_df_type_normalized('parametric')


def test_the_merge_has_the_tables_of_every_frequency(capsys):
    first = _with_results(results=_energy(1.0), daily=_energy(1.0, 2.0), monthly=_energy(5.0))
    second = _with_results(results=_energy(3.0, 4.0), daily=_energy(3.0))
    with pytest.warns(UserWarning, match='outputs_param_simulation_monthly has only the simulations of one of the'):
        merged = first.merge(second)
    assert merged.outputs_param_simulation['Electricity:Facility'].tolist() == [1.0, 3.0, 4.0]
    # It had those of the first session only
    assert merged.outputs_param_simulation_daily['Electricity:Facility'].tolist() == [1.0, 2.0, 3.0]
    assert '[info] merge: now 3 parametric rows (+2 from other).' in capsys.readouterr().out
