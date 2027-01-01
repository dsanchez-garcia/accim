"""Tests of what a parametric study simulates and of what its tables of results keep.

They pin that the values of the parameters and the plan are those asked for, that each task gets its own model, that
the tables of results are not mixed, replaced or added up twice, that the parameters are never taken for energy, and
that the calls only delete the files that they made. No simulation is run.
"""
import os
import shutil
import warnings
from types import SimpleNamespace

import matplotlib
import numpy as np
import pandas as pd
import pytest

matplotlib.use('Agg')

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation import params_dicts
from accim.parametric_and_optimisation.hourly_plotting import _calendar
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation

# After accim, which makes besos importable in the recent versions of Python
from besos.objectives import MeterReader
from besos.parameters import CategoryParameter, Parameter, RangeParameter
from besos.problem import Problem

from .test_analysis_floor_area import DummySimulation, make_idf, obj
from .test_normalisation_multi_idf import _DummyProblem, _fake_building, _new_parametric
from .test_parametric_batch_checkpoint import _fake_worker, _make_lightweight_parametric


# ------------------------------------------------------------------------------------- the parameters and the plan

def test_the_options_of_the_parameters_are_not_rounded():
    sim = _new_parametric()

    sim.set_parameters(accis_params_dict={'custom_slope': [0.534, 0.3125], 'comfort_standard': [1, 2]})

    options = {p.value_descriptors[0].name: p.value_descriptors[0].options for p in sim.parameters_list}
    assert options == {'custom_slope': [0.534, 0.3125], 'comfort_standard': [1.0, 2.0]}


def _ranges_session(*descriptors):
    sim = _new_parametric()
    sim.epws = ['Seville.epw']
    sim.problem = Problem([Parameter(value_descriptors=d) for d in descriptors], ['out'])
    sim.descriptors_has_range = True
    return sim


def test_the_full_factorial_plan_goes_from_the_minimum_to_the_maximum():
    sim = _ranges_session(RangeParameter(0.1, 0.7, name='a'), RangeParameter(10, 20, name='b'))

    sim.sampling_full_factorial(level=3)

    plan = sim.parameters_values_df
    assert plan['a'].tolist() == pytest.approx([0.1, 0.4, 0.7] * 3)
    assert plan['b'].tolist() == [10.0] * 3 + [15.0] * 3 + [20.0] * 3
    assert plan['a'].max() == 0.7


def test_the_full_factorial_plan_has_each_option_of_a_category_once():
    sim = _ranges_session(RangeParameter(0, 1, name='a'), CategoryParameter(options=['x', 'y', 'z'], name='c'))

    sim.sampling_full_factorial(level=2)

    assert list(zip(sim.parameters_values_df['a'], sim.parameters_values_df['c'])) == [
        (0.0, 'x'), (1.0, 'x'), (0.0, 'y'), (1.0, 'y'), (0.0, 'z'), (1.0, 'z')]


@pytest.mark.parametrize('level', [1, 0, 2.5, True, None])
def test_the_full_factorial_plan_needs_two_levels(level):
    with pytest.raises(ValueError, match='2 or more'):
        _ranges_session(RangeParameter(0, 1, name='a')).sampling_full_factorial(level=level)


# ---------------------------------------------------------------------------------------- the model of each task

def test_each_task_gets_the_backup_of_its_own_idf(tmp_path, monkeypatch):
    models = {}

    def worker(*args, **kwargs):
        models[args[3]] = os.path.basename(args[0])
        return _fake_worker(*args, **kwargs)

    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', worker)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    names = ['new_office_v2', 'office_v2', 'office', 'office_pre_parametric']

    def building(name):
        def savecopy(path):
            with open(path, 'w', encoding='utf-8') as file:
                file.write('Version,9.6;\n')
        return SimpleNamespace(idfname=f'{name}.idf', savecopy=savecopy, idfobjects={})

    sim = _make_lightweight_parametric()
    sim.buildings = [building(name) for name in names]
    sim.building = sim.buildings[0]
    sim.parameters_values_df = pd.DataFrame({'x': [1] * 4, 'idf': names})

    sim.run_parametric_simulation(out_dir=str(tmp_path), processes=1, keep_dirs=False)

    assert set(models) == set(names)
    for name in names:
        assert models[name].startswith(f'accim_idf_backup_{name}_pre_parametric_2'), (name, models[name])


# ------------------------------------------------------------------------------------------ the tables of results

ENERGY = 'Heating:Electricity [J](Hourly)'


def _hourly(xs, values, days=1):
    hours = 24 * days
    return pd.concat([pd.DataFrame({
        'x': x, 'epw': 'Seville', 'hour': np.arange(1, hours + 1),
        'datetime': pd.date_range('2023-01-31 01:00', periods=hours, freq='h'), ENERGY: value,
    }) for x, value in zip(xs, values)], ignore_index=True)


def _session_with_hourly(xs, values, **kwargs):
    sim = _new_parametric()
    sim.parameters_list = [Parameter(value_descriptors=RangeParameter(0, 2, name='x'))]
    sim.outputs_param_simulation_hourly = _hourly(xs, values, **kwargs)
    return sim


def test_the_repeated_cases_are_not_added_up():
    sim = _session_with_hourly([1, 1, 2], [1.0, 1.0, 5.0], days=2)

    monthly = sim.get_monthly_df()
    total = sim.get_runperiod_df()

    # As in the table of results, one row for each repetition
    assert monthly[['x', ENERGY]].to_numpy().tolist() == [[1, 24.0], [1, 24.0], [1, 24.0], [1, 24.0],
                                                          [2, 120.0], [2, 120.0]]
    assert monthly['month'].astype(str).tolist() == ['2023-01', '2023-02'] * 3
    assert total[['x', ENERGY]].to_numpy().tolist() == [[1, 48.0], [1, 48.0], [2, 240.0]]
    assert list(total.columns) == ['x', 'epw', ENERGY]


def test_the_numbers_of_hours_are_added_up_and_the_ppd_is_averaged():
    columns = {
        'Z1:PPD Weighted Hours [H](Hourly)': 'sum',
        'Block1_Zone1_PPD Weighted Hours (h)': 'sum',
        'Facility Time Not Comfortable Rate [hr](Hourly)': 'sum',
        'Generated Electricity [J](Hourly)': 'sum',
        'Generated Electricity [kWh/m2](Hourly)': 'sum',
        'Z1:Zone Thermal Comfort Fanger Model PPD [%](Hourly)': 'mean',
        'Zone Operative Temperature [C](Hourly)': 'mean',
        'Cooling Rate [W](Hourly)': 'mean',
    }

    assert ParametricSimulation._build_default_aggregation_map(list(columns)) == columns


def test_what_the_ems_reads_and_the_opening_factors_are_averaged():
    # Outputs of the EMS programs of accim that are not sums over time. They were added up until 2026-12-24: the load
    # to the setpoints for its word "load", and the others for having no word that is known
    columns = {
        'EMS:Window Opening Factor_Block1_Zone1 [](Hourly)': 'mean',
        'BLOCK1:ZONE1_WALL_2_0_0_0_0_0_WIN:AFN Surface Venting Window or Door Opening Factor [](Hourly)': 'mean',
        'EMS:Wind Speed Read by the EMS_Block1_Zone1 [m/s](Hourly)': 'mean',
        'EMS:Load to Setpoint Read by the EMS_Block1_Zone1 [W](Hourly)': 'mean',
        'EMS:Cooling Coil Rate Read by the EMS_Block1_Zone1 [W](Hourly)': 'mean',
        'EMS:Operative Temperature Read by the EMS_Block1_Zone1 [C](Hourly)': 'mean',
        'BLOCK1:ZONE1:Zone Outdoor Air Wind Speed [m/s](Hourly)': 'mean',
        'Environment:Site Wind Speed [m/s](Hourly)': 'mean',
        # ... and until 2026-12-29 (the first one was a sum over the timesteps in the models of before)
        'EMS:People Occupant Count_Block1_Zone1 [](Hourly)': 'mean',
        'EMS:Window Decision_Block1_Zone1 [](Hourly)': 'mean',
        'EMS:CustomRegime_Block1_Zone1 [](Hourly)': 'mean',
        'EMS:z_test_ComfStand_Block1_Zone1 [](Hourly)': 'mean',
        'EMS:Zone Air Volume_Block1_Zone1 [m3](Hourly)': 'mean',
        'EMS:Zone Floor Area_Block1_Zone1 [m2](Hourly)': 'mean',
        'EMS:aPMV Ventilation Setpoint_Block1_Zone1 [](Hourly)': 'mean',
        'ACST_SCH_BLOCK1_ZONE1:Schedule Value [](Hourly)': 'mean',
        'VENT_SCH_FLOOR_1_ZONE:Schedule Value [](Hourly)': 'mean',
        'EMS:Expectancy Factor_Block1_Zone1 [](Hourly)': 'mean',
        'EMS:Metabolic Correction Factor_People Block1:Zone1 [](Hourly)': 'mean',
        'EMS:Corrected Activity Level_People Block1:Zone1 [W](Hourly)': 'mean',
        # ... and what is a sum over time is still added up: the hours with the windows open, the volumes of air
        # of the ventilation and the loads that are energy
        'EMS:Ventilation Hours_Block1_Zone1 [H](Hourly)': 'sum',
        'BLOCK1:ZONE1:Zone Ventilation Standard Density Volume [m3](Hourly)': 'sum',
        'BLOCK1:ZONE1:Zone Air System Sensible Cooling Energy [J](Hourly)': 'sum',
        'Zone Predicted Sensible Load [arb](Hourly)': 'sum',
    }

    assert ParametricSimulation._build_default_aggregation_map(list(columns)) == columns
    # The columns without a known word are still told of
    with pytest.warns(UserWarning, match='unclassified numeric columns') as caught:
        ParametricSimulation._build_default_aggregation_map(list(columns), warn_on_unclassified=True)
    [message] = [str(warning.message) for warning in caught]
    assert 'Zone Ventilation Standard Density Volume' in message and 'Opening Factor' not in message


def test_the_units_of_an_output_come_before_the_words_of_its_name_and_of_its_key():
    # Until the review of 2026-12-26 the words of the whole column decided, but for some units of energy: a COP of 4
    # was 192 in two days for its word 'Cooling', the relative humidity of a zone named 'Loading dock' was added up, and
    # the volume of air of one named 'Corporate office' (corpo-rate) was averaged
    columns = {
        'HEATING ROOM:Zone Mean Air Temperature [C](Hourly)': 'mean',
        'LOADING DOCK:Zone Air Relative Humidity [%](Hourly)': 'mean',
        'CORPORATE OFFICE:Zone Infiltration Volume [m3](Hourly)': 'sum',
        'TEMPERATURE LAB COIL:Cooling Coil Total Cooling Energy [J](Hourly)': 'sum',
        'COOLING COIL:Cooling Coil Total Cooling Rate [W](Hourly)': 'mean',
        'VRF OUTDOOR UNIT:VRF Heat Pump Cooling COP [W/W](Hourly)': 'mean',
        'VRF OUTDOOR UNIT:VRF Heat Pump Part Load Ratio [](Hourly)': 'mean',
        'COIL 1:Cooling Coil Runtime Fraction [](Hourly)': 'mean',
        'Electricity:Facility [J](Hourly)': 'sum',
        'Cooling:Electricity [kWh](Hourly)': 'sum',
        'BLOCK1:ZONE1:Zone Ventilation Air Change Rate [ach](Hourly)': 'mean',
        # In the tables with one column for each output
        'Zone Mean Air Temperature [C] | Heating room': 'mean',
        'Zone Air System Sensible Heating Energy [kWh/m2] | Temperature lab': 'sum',
        # Without a unit that says it, the words of the name of the output, not those of its key
        'HEATING ROOM:Zone Thermal Comfort Fanger Model PMV [](Hourly)': 'mean',
        'COOLING TIME:Schedule Value [](Hourly)': 'mean',
        # Outputs of the options and the hooks of accim, and columns without their units
        'EMS:T_rm_in_Block1_Zone1 [](Hourly)': 'mean',
        'EMS:DriftTargetACST_Block1_Zone1 [](Hourly)': 'mean',
        'SET_Block1_Zone1': 'mean',
        'PPD Weighted Hours_Block1_Zone1': 'sum',
    }
    assert ParametricSimulation._build_default_aggregation_map(list(columns)) == columns


def test_the_unit_is_that_of_the_output_and_the_states_and_the_outputs_without_a_unit_are_averaged():
    # The third review of 2026-12-26: the first brackets of a column could be those of the name of its zone, and some
    # averages had the words or the units of a sum
    columns = {
        'OFFICE [A]:Zone Operative Temperature [C](Hourly)': 'mean',
        'ZONE [H]:Cooling Coil Total Cooling Rate [W](Hourly)': 'mean',
        'ROOM [M2] (NORTH):Zone Air System Sensible Cooling Energy [J](Hourly)': 'sum',
        'ZONE 1:Zone Mean Air Temperature [C](Hourly:SCHEDULE [1])': 'mean',
        'Zone Mean Air Temperature [C] | Office [H]': 'mean',
        'Zone Air System Sensible Cooling Energy [J] | Office [A]': 'sum',
        'Comfortable Hours_Block1_Zone1 [H] | EMS': 'sum',
        'WIN 1:Surface Shading Device Is On Time Fraction [](Hourly)': 'mean',
        'Environment:Site Daylight Saving Time Status [](Hourly)': 'mean',
        'HX 1:Heat Exchanger Defrost Time Fraction [](Hourly)': 'mean',
        'ZONE 1:Hybrid Ventilation Control Natural Ventilation Elapsed Time [min](Hourly)': 'mean',
        'TOWER:Cooling Tower Fan Speed Level [](Hourly)': 'mean',
        'COIL 1:Heating Coil U Factor Times Area Value [W/K](Hourly)': 'mean',
        'BATTERY:Electric Storage Simple Charge State [J](Hourly)': 'mean',
        'ZONE 1:Zone People Occupant Count [](Hourly)': 'mean',
        'LOOP:Plant Solver Sub Iteration Count [](Hourly)': 'sum',
        'ZONE 1:Zone Cooling Setpoint Not Met Time [hr](Hourly)': 'sum',
    }
    assert ParametricSimulation._build_default_aggregation_map(list(columns)) == columns
    with pytest.warns(UserWarning, match='unclassified numeric columns') as caught:
        aggregation = ParametricSimulation._build_default_aggregation_map(
            [*columns, 'EMS:My variable_Block1_Zone1 [](Hourly)'], warn_on_unclassified=True)
    # That of the EMS of the user without a unit can be a sum: told of, as before
    assert aggregation['EMS:My variable_Block1_Zone1 [](Hourly)'] == 'sum'
    assert "Columns: ['EMS:My variable_Block1_Zone1 [](Hourly)']" in str(caught[0].message)


#: The outputs to which EnergyPlus gives, in some version, another type than that of their units: energy as an average,
#: air flows as a sum. And the number of iterations of a solver
NOT_AS_ENERGYPLUS = ('Load to Humidistat Setpoint Heat T', 'Surface Heat Transfer Energy per Area',
                     'Zone Combined Outdoor Air', 'Green Roof Cumulative', 'Window Model Solver Iteration Count')


@pytest.mark.parametrize('version', ['9.4', '9.6', '25.1', '26.2'])
def test_the_outputs_of_energyplus_are_aggregated_as_it_does(version):
    """Every output of the list of an EnergyPlus version (SetupOutputVariables.csv), with its type: added up or
    averaged over each interval. Until 2026-12-26, accim did otherwise with about 500 of its 2,800 to 3,100 outputs, 95
    to 111 of them without a warning."""
    import csv
    import re

    from accim.energyplus import default_energyplus_folder

    path = default_energyplus_folder(version) / 'SetupOutputVariables.csv'
    if not path.exists():
        pytest.skip(f'needs the list of the outputs of EnergyPlus {version}')
    units = {'None': '', 'Perc': '%', 'kgWater_kgDryAir': 'kgWater/kgDryAir', 'umol_m2s': 'umol/m2-s',
             'kg_m2s': 'kg/m2-s', 'W_m2K': 'W/m2-K', 'W_m2C': 'W/m2-C', 'J_kgK': 'J/kg-K', 'W_mK': 'W/m-K',
             'Btu_h_W': 'Btu/h-W'}
    types = {'Sum': 'sum', 'Summed': 'sum', 'NonState': 'sum', 'Average': 'mean', 'State': 'mean'}
    expected = {}
    with open(path, newline='', encoding='utf-8', errors='replace') as file:
        for row in csv.reader(file):
            # The number of columns changes with the version: the name is before the unit, and the type after it
            cells = [cell.strip().strip('"') for cell in row]
            unit = next((n for n, cell in enumerate(cells) if re.fullmatch(r'(?:\w+::)*Units?::\w+', cell)), None)
            stores = [types[last] for cell in cells for last in [cell.rpartition('::')[2]] if last in types]
            if unit is None or not stores:
                continue
            name = next(cell for cell in reversed(cells[:unit]) if cell)
            symbol = cells[unit].rpartition('::')[2]
            if '(' not in name:
                expected[f'KEY:{name} [{units.get(symbol, symbol.replace("_", "/"))}](Hourly)'] = stores[0]
    assert len(expected) > 2500

    with pytest.warns(UserWarning, match='unclassified numeric columns') as caught:
        aggregation = ParametricSimulation._build_default_aggregation_map(list(expected), warn_on_unclassified=True)

    told = str(caught[0].message)
    different = [column for column, how in expected.items() if aggregation[column] != how]
    assert not [column for column in different
                if repr(column) not in told and not any(words in column for words in NOT_AS_ENERGYPLUS)]
    assert len(different) < 15


def test_a_new_run_discards_the_hourly_table_of_the_previous_one(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _fake_worker)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    sim = _make_lightweight_parametric()
    sim.outputs_param_simulation_hourly = _hourly([1], [1.0])
    sim.get_monthly_df()
    sim.parameters_values_df = pd.DataFrame({'x': [7]})

    sim.run_parametric_simulation(out_dir=str(tmp_path), processes=1)

    assert sim.outputs_param_simulation_hourly is None and sim.outputs_param_simulation_monthly is None
    with pytest.raises(ValueError):
        sim.get_monthly_df()


def test_loading_results_discards_the_hourly_table_unless_it_is_loaded_too(tmp_path):
    results, hourly = tmp_path / 'results.csv', tmp_path / 'hourly.pkl'
    pd.DataFrame({'x': [7], 'epw': 'Seville', 'energy': [1.0]}).to_csv(results, index=False)
    _hourly([7], [2.0]).to_pickle(hourly)

    for arguments, expected in (({}, None), ({'hourly_pickle_path': str(hourly)}, 7)):
        sim = _make_lightweight_parametric()
        sim.outputs_param_simulation_hourly = _hourly([1], [1.0])
        sim.get_monthly_df()
        sim.load_outputs_parametric(csv_path=str(results), **arguments)
        assert sim.outputs_param_simulation_monthly is None
        if expected is None:
            assert sim.outputs_param_simulation_hourly is None
        else:
            assert sim.outputs_param_simulation_hourly['x'].unique().tolist() == [expected]


def test_the_optimisation_results_discard_the_hourly_table_of_the_previous_ones():
    sim = OptimisationSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    sim.problem = _DummyProblem(['x'], ['energy'])
    sim.outputs_optimisation_hourly = _hourly([1], [1.0])

    sim._set_optimisation_outputs(pd.DataFrame({'x': [2], 'energy': [1.0], 'pareto-optimal': [True]}))

    assert sim.outputs_optimisation_hourly is None


def test_the_category_mapping_keeps_the_results_in_their_file(tmp_path):
    sim = _session_with_hourly([1], [1.0])
    sim.outputs_param_simulation = pd.DataFrame({'x': [1], 'epw': 'Seville', 'energy': [3.0]})
    sim.outputs_param_simulation_filepath = str(tmp_path / 'results.csv')
    pickle_path = tmp_path / 'results.pkl'
    sim.outputs_param_simulation.to_pickle(pickle_path)
    sim.set_category_mapping(epw_mapping_rules={'climate': {'warm': ['Seville']}})

    sim.apply_category_mapping()

    stored = pd.read_pickle(pickle_path)
    assert stored['energy'].tolist() == [3.0] and stored['climate'].tolist() == ['warm']
    assert 'datetime' not in stored.columns


def test_the_clustering_does_not_change_the_stored_results(tmp_path):
    sim = OptimisationSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    sim.problem = _DummyProblem(['x'], ['energy'])
    sim.last_run_type = 'optimisation'
    sim.outputs_optimisation = pd.DataFrame({'x': np.arange(6.0), 'energy': np.arange(6.0), 'epw': 'Seville',
                                             'pareto-optimal': [True] * 4 + [False] * 2})
    before = sim.outputs_optimisation.copy()

    clusters = sim.run_clustering(n_clusters=2, out_dir=str(tmp_path))

    assert len(clusters) == 4 and clusters['Cluster_ID'].nunique() == 2
    pd.testing.assert_frame_equal(sim.outputs_optimisation, before)

    # The simulations that failed have no objectives to cluster
    sim.outputs_optimisation = before.assign(energy=[*range(5), np.nan], simulation_error=[None] * 5 + ['ValueError'])
    clusters = sim.run_clustering(n_clusters=2, cluster_by='objectives', pareto_only=False, out_dir=str(tmp_path))
    assert clusters.index.tolist() == [0, 1, 2, 3, 4]


def test_a_resume_after_moving_the_results_folder(tmp_path, monkeypatch):
    calls = []

    def worker(*args, **kwargs):
        calls.append(args[10]['x'])
        return _fake_worker(*args, **kwargs)

    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', worker)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)

    def run(out_dir, **kwargs):
        sim = _make_lightweight_parametric()
        sim.parameters_values_df = pd.DataFrame({'x': [1, 2, 3]})
        return sim.run_parametric_simulation(out_dir=str(out_dir), processes=1, batch_size=1, **kwargs)

    run(tmp_path / 'a', checkpoint_every_batch=True)
    (tmp_path / 'a').rename(tmp_path / 'b')
    calls.clear()
    assert run(tmp_path / 'b', resume_from_checkpoint=True)['energy'].tolist() == [10.0, 20.0, 30.0]
    assert calls == []

    # A batch that was lost is simulated again
    batches = [path for path in (tmp_path / 'b').rglob('*batch_00002*.pkl')]
    assert len(batches) == 1
    batches[0].unlink()
    with pytest.warns(UserWarning, match='missing batch pickle'):
        results = run(tmp_path / 'b', resume_from_checkpoint=True)
    assert results['energy'].tolist() == [10.0, 20.0, 30.0]
    assert calls == [2]


# ------------------------------------------------------------------------------- the outputs that are only shown

def _optimisation_session():
    sim = OptimisationSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    sim.parameters_list = [Parameter(value_descriptors=RangeParameter(0, 1, name='x'))]
    sim.sim_outputs = [MeterReader('Heating:Electricity', name='heating'),
                       MeterReader('Cooling:Electricity', name='cooling')]
    return sim


def test_an_output_that_is_neither_minimised_nor_maximised_is_not_an_objective():
    sim = _optimisation_session()

    sim.set_problem(minimize_outputs=[None, False])

    assert sim.problem.names('outputs') == ['cooling'] and sim.problem.minimize_outputs == [False]
    assert [reader.name for reader in sim.problem.add_outputs] == ['heating']
    assert [spec['key_name'] for spec in sim._serialize_problem_outputs()] == ['Cooling:Electricity']


def test_an_optimisation_needs_an_objective():
    with pytest.raises(ValueError, match='no objective'):
        _optimisation_session().set_problem(minimize_outputs=[None, None])


def test_a_parametric_study_reports_all_its_outputs():
    sim = _new_parametric()
    sim.parameters_list = [Parameter(value_descriptors=RangeParameter(0, 1, name='x'))]
    sim.sim_outputs = _optimisation_session().sim_outputs

    sim.set_problem(minimize_outputs=[None, None])

    assert sim.problem.names('outputs') == ['heating', 'cooling']


# ------------------------------------------------------------------------------------ parameters are never energy

@pytest.mark.parametrize('attribute', ['accim', 'problem', 'attrs'])
def test_the_parameters_are_never_energy(attribute):
    name = 'adaptive_coefficient_cooling' if attribute == 'accim' else 'Heating system Gas share'
    sim = _new_parametric()
    sim.building_floor_area = 100.0
    df = pd.DataFrame({name: [0.5, 1.0], 'Heating:Electricity': [3.6e8, 7.2e8], 'epw': 'Seville'})
    if attribute == 'problem':
        sim.problem = _DummyProblem([name], ['Heating:Electricity'])
    elif attribute == 'attrs':
        df.attrs['parameters_names'] = [name]

    plotted, units = sim._normalise_plot_columns(
        df.copy(), [name, 'Heating:Electricity'], normalize_per_m2=True, df_source='parametric')

    assert units == {name: None, 'Heating:Electricity': 'kWh/m2'}
    assert plotted[name].tolist() == [0.5, 1.0]
    assert plotted['Heating:Electricity'].tolist() == [1.0, 2.0]

    sim.outputs_param_simulation = df
    sim.normalize_outputs(df_types=['parametric'])
    assert sim.outputs_param_simulation[name].tolist() == [0.5, 1.0]
    assert sim.outputs_param_simulation['Heating:Electricity_kWh/m2'].tolist() == [1.0, 2.0]


def test_the_summary_of_the_results_takes_no_parameter_of_accim_for_energy():
    sim = _new_parametric()
    sim.outputs_param_simulation = pd.DataFrame(
        {**{name: [1.0] for name in params_dicts.all_params}, 'custom_regime_1_cooling_offset': [1.0],
         'Heating:Electricity': [1.0]})

    assert sim.build_simulation_summary(df_source='parametric')['energy_columns'] == ['Heating:Electricity']


# --------------------------------------------------------------------------------------- the files of other calls

def _write_rdd_mdd(folder):
    os.makedirs(folder, exist_ok=True)
    for name in ('eplusout.rdd', 'eplusout.mdd', 'eplusout.eso'):
        with open(os.path.join(folder, name), 'w', encoding='utf-8') as file:
            file.write('new')


@pytest.mark.parametrize('existing', [True, False])
def test_the_discovery_of_the_outputs_keeps_the_files_that_were_there(tmp_path, monkeypatch, existing):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / 'available_outputs'
    if existing:
        (folder / 'notes').mkdir(parents=True)
        (folder / 'notes' / 'mine.txt').write_text('mine', encoding='utf-8')
        (folder / 'mine.csv').write_text('mine', encoding='utf-8')
        (folder / 'eplusout.rdd').write_text('old', encoding='utf-8')
    monkeypatch.setattr('besos.eplus_funcs.run_building', lambda *args, **kwargs: _write_rdd_mdd(kwargs['out_dir']))
    monkeypatch.setattr(main_module, 'get_rdd_file_as_df', lambda out_dir: pd.DataFrame(
        {'key_value': ['*'], 'variable_name': [open(f'{out_dir}/eplusout.rdd').read()], 'frequency': ['hourly']}))
    monkeypatch.setattr(main_module, 'get_mdd_file_as_df', lambda out_dir: pd.DataFrame(
        {'meter_name': ['Heating:Electricity'], 'frequency': ['hourly']}))
    sim = _new_parametric()
    sim.buildings = [_fake_building('office_a.idf')]
    monkeypatch.setattr(sim, '_prepare_reduced_testsim_building',
                        lambda **kwargs: (sim.buildings[0], None), raising=False)
    monkeypatch.setattr(sim, '_ensure_output_variable_dictionary_for_building', lambda **kwargs: None, raising=False)
    monkeypatch.setattr(main_module, '_outputs_without_schedule', lambda building: warnings.catch_warnings())

    outputs = sim.discover_available_outputs(prefer='rdd_mdd', refresh=True)

    assert outputs['variables']['variable_name'].tolist() == ['new']
    if existing:
        assert (folder / 'mine.csv').exists() and (folder / 'notes' / 'mine.txt').exists()
        assert not (folder / 'eplusout.eso').exists()
    else:
        assert not folder.exists()


def test_the_default_discovery_of_the_outputs_keeps_the_files_that_were_there(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / 'available_outputs'
    folder.mkdir()
    (folder / 'mine.csv').write_text('mine', encoding='utf-8')

    def list_outputs(building, out_dir, keep_out_dir, idf_writer):
        _write_rdd_mdd(out_dir)
        if not keep_out_dir:
            shutil.rmtree(out_dir)
        return SimpleNamespace(meterreaderlist=[], variablereaderlist=[])

    monkeypatch.setattr(main_module, 'print_available_outputs_mod', list_outputs)
    sim = _new_parametric()
    sim.buildings = [_fake_building('office_a.idf')]
    monkeypatch.setattr(sim, '_prepare_reduced_testsim_building',
                        lambda **kwargs: (sim.buildings[0], None), raising=False)

    sim.discover_available_outputs(refresh=True)

    assert [path.name for path in folder.iterdir()] == ['mine.csv']


# ------------------------------------------------------------------------ robustness, sensitivity and floor areas

def _robustness_session(monkeypatch):
    def set_evaluator(self, epw, out_dir, building=None):
        os.makedirs(os.path.join(out_dir, 'BESOS_Output'), exist_ok=True)
        factor = {'office_a': 1.0, 'office_b': 10.0}[self._get_floor_area_idf_name(building or self.building, 0)]

        def df_apply(df, keep_input, keep_dirs):
            return df.assign(**{'Heating:Electricity': factor * df['x'] * 3.6e6, 'Cooling:Electricity': 0.0})
        return SimpleNamespace(df_apply=df_apply)

    monkeypatch.setattr(ParametricSimulation, 'set_evaluator', set_evaluator)
    sim = _new_parametric()
    sim.buildings = [_fake_building('office_a.idf'), _fake_building('office_b.idf')]
    sim.building = sim.buildings[0]
    sim.problem = _DummyProblem(['x'], ['Heating:Electricity', 'Cooling:Electricity'])
    sim.last_run_type = 'parametric'
    return sim


def test_the_robustness_analysis_simulates_each_solution_with_its_model(tmp_path, monkeypatch):
    earlier = tmp_path / 'BESOS_Output_12'
    earlier.mkdir()
    (earlier / 'eplusout.csv').write_text('result', encoding='utf-8')
    sim = _robustness_session(monkeypatch)
    solutions = pd.DataFrame({'x': [1.0, 1.0, 2.0], 'idf': ['office_a', 'office_b', 'office_b']})

    robustness = sim.run_robustness_analysis(solutions, ['Oslo.epw'], out_dir=str(tmp_path))

    assert robustness[['Solution_ID', 'idf', 'Total_Energy_kWh']].to_numpy().tolist() == [
        ['Sol_0', 'office_a', 1.0], ['Sol_1', 'office_b', 10.0], ['Sol_2', 'office_b', 20.0]]
    # The folder of the evaluators is deleted, and that of an earlier run is not
    assert (earlier / 'eplusout.csv').exists() and not (tmp_path / 'BESOS_Output').exists()

    with pytest.raises(ValueError, match=r"not loaded: \['office_z'\]"):
        sim.run_robustness_analysis(solutions.assign(idf='office_z'), ['Oslo.epw'], out_dir=str(tmp_path))
    # Also with one IDF: the solutions of another one, as after a merge, were simulated with it until 2027-01-01
    sim.buildings = sim.buildings[:1]
    with pytest.raises(ValueError, match=r"not loaded: \['office_b'\]"):
        sim.run_robustness_analysis(solutions, ['Oslo.epw'], out_dir=str(tmp_path))
    sim.outputs_param_simulation = solutions
    with pytest.raises(ValueError, match=r"not loaded: \['office_b'\]"):
        sim.run_robustness_analysis(solutions.iloc[1:], ['Oslo.epw'], out_dir=str(tmp_path))
    robustness = sim.run_robustness_analysis(solutions.iloc[:1], ['Oslo.epw'], out_dir=str(tmp_path))
    assert robustness['Total_Energy_kWh'].tolist() == [1.0] and 'idf' not in robustness.columns


def test_a_simulation_of_the_robustness_analysis_that_fails_does_not_stop_the_others(tmp_path, monkeypatch):
    # Until 2027-01-01, its error stopped the analysis, and the results of the other simulations were lost
    sim = _robustness_session(monkeypatch)
    set_evaluator = ParametricSimulation.set_evaluator

    def with_a_failure(self, epw, out_dir, building=None):
        evaluator = set_evaluator(self, epw, out_dir, building)

        def df_apply(df, **kwargs):
            if epw == 'Oslo.epw' and df['x'].tolist() == [2.0] or epw == 'Bergen.epw':
                raise RuntimeError('made-up failure')
            return evaluator.df_apply(df, **kwargs)
        return SimpleNamespace(df_apply=df_apply)

    monkeypatch.setattr(ParametricSimulation, 'set_evaluator', with_a_failure)
    solutions = pd.DataFrame({'x': [1.0, 2.0, 3.0]})
    with pytest.warns(UserWarning, match=r"1 of the 6 simulations failed: .*'simulation_error'.*made-up failure"):
        robustness = sim.run_robustness_analysis(solutions, ['Oslo.epw', 'Lima.epw'], out_dir=str(tmp_path))
    written = pd.read_csv(tmp_path / 'results_robustness.csv')
    for table in (robustness, written):
        assert table['Total_Energy_kWh'].fillna(-1).tolist() == [1.0, -1.0, 3.0, 1.0, 2.0, 3.0]
        assert table['simulation_error'].fillna('').tolist() == ['', 'RuntimeError: made-up failure', '', '', '', '']
        assert table['Solution_ID'].tolist() == ['Sol_0', 'Sol_1', 'Sol_2'] * 2
    assert not (tmp_path / 'BESOS_Output').exists()

    with pytest.raises(RuntimeError, match=r'All the simulations \(3\) failed.*made-up failure'):
        sim.run_robustness_analysis(solutions, ['Bergen.epw'], out_dir=str(tmp_path))


def test_the_robustness_analysis_tells_apart_its_climates_and_its_solutions(tmp_path, monkeypatch):
    sim = _robustness_session(monkeypatch)
    # The solutions of two tables put together, with the same labels, which were one solution in the figure
    front = pd.DataFrame({'x': [1.0, 2.0]})
    solutions = pd.concat([front.assign(idf='office_a'), front.assign(idf='office_b')])
    # The files of two folders with the same name, which were one climate
    robustness = sim.run_robustness_analysis(
        solutions, ['now/Oslo.epw', 'then/Oslo.epw', 'then/Lima.epw'], out_dir=str(tmp_path))

    assert robustness['Robustness_EPW'].tolist() == ['now/Oslo'] * 4 + ['then/Oslo'] * 4 + ['Lima'] * 4
    assert robustness['Solution_ID'].tolist() == ['Sol_0', 'Sol_1', 'Sol_2', 'Sol_3'] * 3
    assert robustness['Total_Energy_kWh'].tolist() == [1.0, 2.0, 10.0, 20.0] * 3
    # The labels of the table name the solutions
    robustness = sim.run_robustness_analysis(solutions.iloc[[1, 2]], ['Oslo.epw'], out_dir=str(tmp_path))
    assert robustness['Solution_ID'].tolist() == ['Sol_1', 'Sol_0']


def test_the_robustness_analysis_of_loaded_results_needs_the_problem(tmp_path, monkeypatch):
    # Until 2027-01-01, that of besos: "'MockProblem' object is not iterable"
    sim = _robustness_session(monkeypatch)
    sim.problem = main_module.MockProblem(['x'], ['Heating:Electricity', 'Cooling:Electricity'])
    with pytest.raises(ValueError, match=r'only has loaded results: .*set_problem\(\)'):
        sim.run_robustness_analysis(pd.DataFrame({'x': [1.0]}), ['Oslo.epw'], out_dir=str(tmp_path))


def test_the_sensitivity_analysis_warns_about_the_results_of_several_cases(monkeypatch):
    from SALib.sample import morris

    plan = {'num_vars': 2, 'names': ['x', 'y'], 'bounds': [[0, 1], [0, 1]]}
    samples = pd.DataFrame(morris.sample(plan, 4, seed=1), columns=['x', 'y'])
    sim = _new_parametric()
    sim.last_run_type = 'parametric'
    sim.problem = _DummyProblem(['x', 'y'], ['energy'])
    monkeypatch.setattr(sim, '_get_salib_problem', lambda: plan, raising=False)
    cases = [samples.assign(epw=epw, idf='a', energy=samples['x']) for epw in ('Oslo', 'Seville')]

    sim.outputs_param_simulation = pd.concat(cases, ignore_index=True)
    with pytest.warns(UserWarning, match=r"several values of \['epw'\]"):
        sim.run_sensitivity_analysis(method='morris')

    sim.outputs_param_simulation = cases[0]
    with warnings.catch_warnings():
        warnings.filterwarnings('error', message='.*several values.*')
        sim.run_sensitivity_analysis(method='morris')


@pytest.mark.parametrize('mode, expected', [('all', 20.0 + 60.0 + 30.0), ('list', 60.0)])
def test_the_floor_area_has_the_multipliers_of_the_zones(mode, expected):
    idf = make_idf('a.idf', zones=['Z1', 'Z2', 'Z3'], floors={'Z1': 20.0, 'Z2': 10.0, 'Z3': 10.0})
    idf.idfobjects['ZONE'] = [obj(Name='Z1', Multiplier=''), obj(Name='Z2', Multiplier=2),
                              obj(Name='Z3', Multiplier=1)]
    idf.idfobjects['ZONELIST'] = [obj(Name='Floors', Zone_1_Name='Z2', Zone_2_Name='Z3')]
    idf.idfobjects['ZONEGROUP'] = [obj(Name='Group', Zone_List_Name='Floors', Zone_List_Multiplier=3)]

    area = DummySimulation([idf]).set_building_floor_area(mode=mode, zones_list=['Z2'] if mode == 'list' else None)

    assert area == pytest.approx(expected)


# ------------------------------------------------------------------------------------ the calendar of the hours

def test_the_calendar_of_the_hours_is_that_of_the_simulations():
    leap = pd.DataFrame({'datetime': pd.date_range('2024-01-01 01:00', periods=8784, freq='h')})
    summer = pd.DataFrame({'datetime': pd.date_range('2023-07-01 01:00', periods=48, freq='h')})

    calendar = _calendar(8784, leap)
    assert calendar['month'].iloc[-1] == 12 and calendar['day_of_year'].iloc[-1] == 366
    assert (calendar['month'] == 2).sum() == 29 * 24
    assert _calendar(48, summer)['month'].unique().tolist() == [7]
    assert _calendar(48, summer)['hour_of_day'].tolist() == list(range(24)) * 2
    # Without times, those of a standard year
    assert _calendar(8760)[['month', 'day_of_year', 'hour_of_day']].iloc[-1].tolist() == [12, 365, 23]


def test_the_warning_filters_of_a_simulation_end_with_it(monkeypatch):
    monkeypatch.setattr('accim.utils.get_building', lambda path: (_ for _ in ()).throw(ValueError('no model')))
    before = list(warnings.filters)

    with pytest.raises(ValueError, match='no model'):
        main_module._run_single_evaluation_worker('a.idf', 'a.epw', 'a', 'a', '.', ['x'], ['y'], [], [], [], {'x': 1},
                                                  False, True, None, 'keep')

    assert warnings.filters == before


def test_the_valid_combinations_have_only_the_comfort_modes_with_setpoints():
    # CHN Yang (6) has setpoints for the comfort modes 2 and 3 only: before, its other comfort modes were given as
    # valid, and EnergyPlus stopped in the first timestep of their simulations (as with the comfort mode 0 of IND Dhaka,
    # 11, which has setpoints since 2026-12-29)
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis
    from accim.sim.ems.setast import has_setpoints
    from accim.sim.generation import valid_values

    valid = param_accis.get_valid_param_combinations()

    assert valid[6] == [[80, 90], [2, 3]]
    assert valid[11] == [[80, 90], [0, 1, 2, 3]]
    assert valid[1] == [[1, 2, 3], [0, 1, 2, 3]] and valid[0] == [['n/a'], ['n/a']]
    for comfort_standard, (categories, comfort_modes) in valid.items():
        if comfort_standard in range(1, 24):
            assert comfort_modes and all(has_setpoints(comfort_standard, mode) for mode in comfort_modes)
            # As AddAccis, which generates no output IDF for the others
            assert [categories, comfort_modes] == list(valid_values(comfort_standard)), comfort_standard

