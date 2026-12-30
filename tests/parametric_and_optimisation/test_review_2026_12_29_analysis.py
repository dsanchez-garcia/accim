"""The normalisation by the floor area, the sensitivity analysis and the clustering, with small tables."""
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.parametric_and_optimisation.analysis import AnalysisMixin

from .test_normalisation_multi_idf import _DummyProblem, _new_parametric


def _session(results, last_run_type='parametric', outputs=('Heating:Electricity',)):
    session = _new_parametric()
    results.attrs['parameters_names'] = ['x']
    setattr(session, 'outputs_param_simulation' if last_run_type == 'parametric' else 'outputs_optimisation', results)
    session.problem = _DummyProblem(inputs=['x'], outputs=list(outputs))
    session.last_run_type = last_run_type
    session.building_floor_area = 50.0
    return session


def test_only_the_energy_is_divided_by_the_floor_area():
    energy = ['Heating:Electricity', 'Electricity:Facility', 'NaturalGas:Facility', 'HVAC Energy Demand',
              'Cooling Coil Total Cooling Energy', 'Heating consumption', 'Cooling',
              'Cooling energy in the occupied hours', 'Electricity with a setpoint of 26',
              # In small letters they were left in J, beside the others in kWh/m2
              'HVAC energy', 'heating', 'cooling demand', 'natural gas of the boiler', 'HVAC ENERGY']
    others = ['Zone Thermostat Cooling Setpoint Temperature', 'Adaptive Cooling Setpoint_No Tolerance_Block1_Zone1',
              'Cooling Coil Total Cooling Rate', 'Facility Total HVAC Electricity Demand Rate',
              'Hours outside Heating season', 'SET Heating Setpoint_Block1_Zone1', 'Occupied Hours (Cooling season)',
              'Facility Heating Setpoint Not Met Time', 'Heating Coil Runtime Fraction', 'Cooling SEER',
              'cooling setpoint', 'heating hours', 'Total energy (kWh)', 'heating_kwh', 'energy ratio',
              # The zone of an output, in capitals, is not its magnitude
              'People Occupant Count_HEATING ROOM', 'Air Changes per Hour_LAS VEGAS SUITE']
    results = pd.DataFrame({'x': [1.0, 2.0], 'epw': 'Seville', **{name: [1.8e8, 3.6e8] for name in energy + others}})
    session = _session(results)

    session.normalize_outputs(df_types=['parametric'])

    after = session.outputs_param_simulation
    assert list(after.columns) == ['x', 'epw'] + [f'{name}_kWh/m2' for name in energy] + others
    assert after[[f'{name}_kWh/m2' for name in energy]].values.tolist() == [[1.0] * len(energy), [2.0] * len(energy)]
    assert after[others].values.tolist() == [[1.8e8] * len(others), [3.6e8] * len(others)]


@pytest.mark.parametrize('names', [('Heating:Electricity', 'Temperature'),
                                   ('Heating:Electricity [J](Hourly)', 'Temperature')])
def test_the_sensitivity_analysis_of_normalised_results(tmp_path, names):
    # The outputs that normalize_outputs renames were left out ("not found... Skipping"), and the result was empty
    pytest.importorskip('SALib')
    from SALib.sample import morris

    problem = {'num_vars': 2, 'names': ['x', 'y'], 'bounds': [[0, 1], [0, 1]]}
    plan = pd.DataFrame(morris.sample(problem, 10, num_levels=4, seed=1), columns=['x', 'y'])
    results = plan.assign(**{names[0]: 1.8e8 * (plan['x'] + 4 * plan['y']), names[1]: 20 + plan['x']}, epw='Seville')
    session = _session(results, outputs=names)
    session.problem = _DummyProblem(inputs=['x', 'y'], outputs=list(names))
    session._get_salib_problem = lambda: problem
    session.normalize_outputs(df_types=['parametric'])
    assert names[0] not in session.outputs_param_simulation.columns

    indices = session.run_sensitivity_analysis(method='morris', seed=1)

    assert list(indices) == list(names)
    assert list(indices[names[0]]['mu_star']) == pytest.approx([1.0, 4.0])
    assert list(indices[names[1]]['mu_star']) == pytest.approx([1.0, 0.0])
    by_epw = session.run_sensitivity_analysis_by_epw(method='morris', seed=1, out_dir=str(tmp_path))
    assert list(by_epw['Seville'][names[0]]['mu_star']) == pytest.approx([1.0, 4.0])

    session.outputs_param_simulation = plan.assign(epw='Seville')
    with pytest.raises(ValueError, match='none of the outputs of the problem'):
        session.run_sensitivity_analysis(method='morris')


def _two_groups(index=None):
    """Two groups of 4 rows for each weather file, by x and by the energy."""
    x = np.tile([0.0, 0.1, 0.2, 0.1, 5.0, 5.1, 5.2, 5.1], 2)
    return pd.DataFrame({'x': x, 'epw': ['Seville'] * 8 + ['Oslo'] * 8, 'Heating:Electricity': 1.8e8 * (x + 1)},
                        index=index)


def _groups_of(clusters):
    return [sorted(group.groupby('Cluster_ID')['x'].agg(['min', 'max']).values.tolist())
            for (_, group) in clusters.groupby('epw', sort=False)]


@pytest.mark.parametrize('cluster_by', ['parameters', 'objectives'])
def test_the_clusters_of_the_results_of_a_parametric_run(tmp_path, cluster_by):
    # An AttributeError: it always read the results of an optimisation. And the objectives converted to kWh/m2 were
    # not found (a KeyError)
    pytest.importorskip('sklearn')
    session = _session(_two_groups())
    session.normalize_outputs(df_types=['parametric'])
    clusters = session.run_clustering(n_clusters=2, cluster_by=cluster_by, pareto_only=False, out_dir=str(tmp_path))
    assert _groups_of(clusters) == [[[0.0, 0.2], [5.0, 5.2]]] * 2
    assert 'Cluster_ID' not in session.outputs_param_simulation.columns
    session.outputs_param_simulation = None
    with pytest.raises(ValueError, match='no results to cluster in outputs_param_simulation'):
        session.run_clustering(pareto_only=False, out_dir=str(tmp_path))


def test_the_clusters_of_results_with_repeated_labels(tmp_path):
    # Those of two sessions put together with pd.concat: the clusters of a weather file replaced those of the other one
    pytest.importorskip('sklearn')
    results = _two_groups(index=[0, 1, 2, 3, 4, 5, 6, 7, 0, 4, 1, 5, 2, 6, 3, 7])
    results['pareto-optimal'] = True
    session = _session(results, last_run_type='optimisation')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        clusters = session.run_clustering(n_clusters=2, cluster_by='parameters', out_dir=str(tmp_path))
    assert _groups_of(clusters) == [[[0.0, 0.2], [5.0, 5.2]]] * 2


@pytest.mark.parametrize('column, expected', [
    ('Heating:Electricity [J](Hourly)', 'Heating:Electricity [kWh/m2](Hourly)'), ('Cooling', 'Cooling_kWh/m2')])
def test_the_name_of_a_normalised_column(column, expected):
    assert AnalysisMixin._normalised_name(column) == expected
