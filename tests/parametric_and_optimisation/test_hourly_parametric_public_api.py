import pandas as pd
import pytest

from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation


def _write_hourly_csv(sim_dir, offset):
    sim_dir.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(
        {
            'Date/Time': [
                '1/1  01:00:00',
                '1/1  02:00:00',
                '1/1  03:00:00',
                '1/1  04:00:00',
            ],
            'LIVING:Zone Operative Temperature [C](Hourly)': [
                21.0 + offset,
                21.5 + offset,
                22.0 + offset,
                22.5 + offset,
            ],
            'BEDROOM:Zone Operative Temperature [C](Hourly)': [
                20.5 + offset,
                21.0 + offset,
                21.5 + offset,
                22.0 + offset,
            ],
            'LIVING:Setpoint Temperature_No Tolerance [C](Hourly)': [
                20.0 + offset,
                20.0 + offset,
                20.5 + offset,
                20.5 + offset,
            ],
            'BEDROOM:Setpoint Temperature_No Tolerance [C](Hourly)': [
                19.5 + offset,
                19.5 + offset,
                20.0 + offset,
                20.0 + offset,
            ],
            'LIVING:Zone Thermal Comfort Fanger Model PMV [](Hourly)': [
                -0.2 + offset * 0.01,
                -0.1 + offset * 0.01,
                0.0 + offset * 0.01,
                0.1 + offset * 0.01,
            ],
            'BEDROOM:Zone Thermal Comfort Fanger Model PMV [](Hourly)': [
                -0.3 + offset * 0.01,
                -0.2 + offset * 0.01,
                -0.1 + offset * 0.01,
                0.0 + offset * 0.01,
            ],
            'LIVING:Running Average Outdoor Air Temperature [C](Hourly)': [
                17.0,
                17.2,
                17.4,
                17.6,
            ],
            'BEDROOM:Running Average Outdoor Air Temperature [C](Hourly)': [
                17.0,
                17.2,
                17.4,
                17.6,
            ],
        }
    )
    df.to_csv(sim_dir / 'eplusout.csv', index=False)


def _build_parametric_session_with_csv_outputs(tmp_path):
    seville_dir = tmp_path / 'sim_seville'
    sydney_dir = tmp_path / 'sim_sydney'
    _write_hourly_csv(seville_dir, offset=0.0)
    _write_hourly_csv(sydney_dir, offset=1.0)

    sim = ParametricSimulation(parameters_type=None)
    sim.outputs_param_simulation = pd.DataFrame(
        [
            {
                'custom_slope': 0.01,
                'custom_intercept': 5.0,
                'epw': 'Seville',
                'idf': 'idf_a',
                'output_dir': str(seville_dir),
            },
            {
                'custom_slope': 0.66,
                'custom_intercept': 17.0,
                'epw': 'Sydney',
                'idf': 'idf_a',
                'output_dir': str(sydney_dir),
            },
        ]
    )
    sim.outputs_param_simulation.attrs['parameters_names'] = ['custom_slope', 'custom_intercept']
    sim.last_run_type = 'parametric'
    return sim


def test_get_hourly_df_parametric_csv_with_filters(tmp_path):
    sim = _build_parametric_session_with_csv_outputs(tmp_path)

    hourly = sim.get_hourly_df_parametric(
        epw_filter='Seville',
        output_columns=[
            'Zone Operative Temperature',
            'Running Average Outdoor Air Temperature',
        ],
        skip_confirmation=True,
        start_date='2024-01-01 01',
    )

    assert hourly is not None
    assert len(hourly) == 4
    assert set(hourly['epw'].unique()) == {'Seville'}
    assert any('Zone Operative Temperature' in c for c in hourly.columns)
    assert any('Running Average Outdoor Air Temperature' in c for c in hourly.columns)
    assert len([c for c in hourly.columns if 'Zone Operative Temperature' in c]) >= 2


def _csv_hourly_columns(sim_dir):
    return [c for c in pd.read_csv(sim_dir / 'eplusout.csv', nrows=0).columns if c != 'Date/Time']


# The hourly columns used to be collected in a set, so their order followed string hashing,
# which changes with every Python process: the 8 columns of these files keep their order.
def test_get_hourly_df_parametric_keeps_csv_column_order(tmp_path):
    sim = _build_parametric_session_with_csv_outputs(tmp_path)
    csv_columns = _csv_hourly_columns(tmp_path / 'sim_seville')

    hourly = sim.get_hourly_df_parametric(skip_confirmation=True, start_date='2024-01-01 01')

    assert [c for c in hourly.columns if c in csv_columns] == csv_columns


def test_get_hourly_df_parametric_keeps_requested_column_order(tmp_path):
    sim = _build_parametric_session_with_csv_outputs(tmp_path)
    csv_columns = _csv_hourly_columns(tmp_path / 'sim_seville')

    hourly = sim.get_hourly_df_parametric(
        output_columns=['BEDROOM', 'LIVING'],
        skip_confirmation=True,
        start_date='2024-01-01 01',
    )

    expected = [c for c in csv_columns if c.startswith('BEDROOM')] + [c for c in csv_columns if c.startswith('LIVING')]
    assert [c for c in hourly.columns if c in csv_columns] == expected


def test_get_hourly_df_optimisation_keeps_csv_column_order(tmp_path):
    sim_dir = tmp_path / 'sim_seville'
    _write_hourly_csv(sim_dir, offset=0.0)
    sim = OptimisationSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    sim.outputs_optimisation = pd.DataFrame(
        [
            {
                'custom_slope': 0.01,
                'epw': 'Seville',
                'pareto-optimal': True,
                'simulation_output_csv_path': str(sim_dir / 'eplusout.csv'),
            },
        ]
    )
    sim.last_run_type = 'optimisation'
    csv_columns = _csv_hourly_columns(sim_dir)

    hourly = sim.get_hourly_df_optimisation(skip_confirmation=True, start_date='2024-01-01 01')

    assert [c for c in hourly.columns if c in csv_columns] == csv_columns


def test_get_hourly_df_parametric_simulation_indices_override_filter(tmp_path):
    sim = _build_parametric_session_with_csv_outputs(tmp_path)

    hourly = sim.get_hourly_df_parametric(
        epw_filter='Seville',
        simulation_indices=[1],
        output_columns=['Zone Operative Temperature'],
        skip_confirmation=True,
        start_date='2024-01-01 01',
    )

    assert hourly is not None
    assert len(hourly) == 4
    assert set(hourly['epw'].unique()) == {'Sydney'}


def test_get_hourly_df_parametric_partial_missing_output_columns_warns(tmp_path):
    sim = _build_parametric_session_with_csv_outputs(tmp_path)

    with pytest.warns(UserWarning, match='Some requested CSV columns were not found'):
        hourly = sim.get_hourly_df_parametric(
            output_columns=[
                'Zone Operative Temperature',
                'Running Average Outdoor Air Temperature',
                'Definitely Missing Output Pattern',
            ],
            skip_confirmation=True,
            start_date='2024-01-01 01',
        )

    assert hourly is not None
    assert len(hourly) == 8
    assert len([c for c in hourly.columns if 'Zone Operative Temperature' in c]) >= 2


def test_get_hourly_df_parametric_all_missing_output_columns_raises(tmp_path):
    sim = _build_parametric_session_with_csv_outputs(tmp_path)

    with pytest.raises(ValueError, match='Failed to resolve requested output_columns'):
        sim.get_hourly_df_parametric(
            output_columns=['Definitely Missing Output Pattern'],
            skip_confirmation=True,
            start_date='2024-01-01 01',
        )


def test_get_hourly_df_wrapper_supports_embedded_list_columns():
    sim = ParametricSimulation(parameters_type=None)
    sim.outputs_param_simulation = pd.DataFrame(
        {
            'custom_slope': [0.01, 0.66],
            'epw': ['Seville', 'Sydney'],
            'idf': ['idf_a', 'idf_a'],
            'Zone Operative Temperature': [[20.0, 21.0, 22.0], [23.0, 24.0, 25.0]],
            'Running Average Outdoor Air Temperature': [[16.0, 16.0, 16.0], [17.0, 17.0, 17.0]],
        }
    )
    sim.outputs_param_simulation.attrs['parameters_names'] = ['custom_slope']
    sim.last_run_type = 'parametric'

    hourly = sim.get_hourly_df(start_date='2024-01-01 01')

    assert hourly is not None
    assert len(hourly) == 6
    assert 'datetime' in hourly.columns
    assert 'hour' in hourly.columns


def test_get_hourly_df_columns_parametric_fallback_to_csv(tmp_path):
    sim = _build_parametric_session_with_csv_outputs(tmp_path)

    cols = sim.get_hourly_df_columns()

    assert isinstance(cols, list)
    assert len(cols) > 0
    assert any('Zone Operative Temperature' in c for c in cols)
    assert 'Date/Time' not in cols



# The aggregated tables take the selection of the call, not that of the hourly table that is already there ---------

TEMPERATURES = ['LIVING:Zone Operative Temperature [C](Hourly)', 'BEDROOM:Zone Operative Temperature [C](Hourly)']


def _climates(table):
    return sorted({'Seville' if 'seville' in str(epw).lower() else 'Sydney' for epw in table['epw']})


def _session(kind, tmp_path):
    sim = _build_parametric_session_with_csv_outputs(tmp_path)
    if kind == 'parametric':
        return sim
    optimisation = OptimisationSimulation(parameters_type=None)
    optimisation.outputs_optimisation = sim.outputs_param_simulation.assign(
        **{'pareto-optimal': [True, False],
           'simulation_output_csv_path': [str(tmp_path / name / 'eplusout.csv') for name in ('sim_seville', 'sim_sydney')]})
    optimisation.last_run_type = 'optimisation'
    return optimisation


KINDS = {'parametric': {}, 'optimisation': {'only_pareto_optimal': False}}


@pytest.mark.parametrize('method', ['get_monthly_df', 'get_daily_df', 'get_runperiod_df', 'get_output_df'])
@pytest.mark.parametrize('kind', list(KINDS))
def test_each_aggregation_takes_its_own_filters(tmp_path, kind, method):
    sim = _session(kind, tmp_path)
    aggregate = getattr(sim, method)
    options = {'skip_confirmation': True, **KINDS[kind]}

    assert _climates(aggregate(epw_filter='Seville', **options)) == ['Seville']
    assert _climates(aggregate(epw_filter='Sydney', **options)) == ['Sydney']
    # Without the filter, every simulation: the table of the last call is not what was asked
    assert _climates(aggregate(**options)) == ['Seville', 'Sydney']
    one = aggregate(output_columns=TEMPERATURES[:1], **options)
    assert TEMPERATURES[0] in one.columns and TEMPERATURES[1] not in one.columns
    assert _climates(aggregate(simulation_indices=[1], **options)) == ['Sydney']


def test_the_aggregation_of_an_optimisation_takes_only_pareto_optimal(tmp_path):
    sim = _session('optimisation', tmp_path)
    assert _climates(sim.get_monthly_df(only_pareto_optimal=False, skip_confirmation=True)) == ['Seville', 'Sydney']
    assert _climates(sim.get_monthly_df(skip_confirmation=True)) == ['Seville']


@pytest.mark.parametrize('kind', list(KINDS))
def test_the_hourly_table_that_the_user_made_is_aggregated_and_kept(tmp_path, monkeypatch, kind):
    sim = _session(kind, tmp_path)
    name = 'outputs_param_simulation_hourly' if kind == 'parametric' else 'outputs_optimisation_hourly'
    hourly = sim.get_hourly_df(epw_filter='Seville', skip_confirmation=True)

    # Without filters, or with those of the table, it is the table that is aggregated: the files are not read again
    reading = pd.read_csv
    monkeypatch.setattr(pd, 'read_csv', lambda *args, **kwargs: pytest.fail('the files were read again'))
    assert _climates(sim.get_monthly_df(skip_confirmation=True)) == ['Seville']
    assert _climates(sim.get_monthly_df(epw_filter=['Seville'], skip_confirmation=True)) == ['Seville']
    monkeypatch.setattr(pd, 'read_csv', reading)

    # With others, those of the call, and the table of the user stays
    monthly = sim.get_monthly_df(epw_filter='Sydney', skip_confirmation=True, **KINDS[kind])
    assert _climates(monthly) == ['Sydney']
    assert getattr(sim, name) is hourly and _climates(hourly) == ['Seville']
    assert _climates(sim.get_monthly_df(skip_confirmation=True)) == ['Seville']


def test_an_aggregation_that_cannot_be_made_keeps_the_hourly_table(tmp_path):
    sim = _session('parametric', tmp_path)
    hourly = sim.get_hourly_df(epw_filter='Seville')
    with pytest.raises(ValueError, match='empty selection'):
        sim.get_monthly_df(epw_filter='Atlantis')
    assert sim.outputs_param_simulation_hourly is hourly


def test_the_filters_are_applied_to_an_hourly_table_given_by_the_user(tmp_path):
    # A table of which accim does not know the selection (assigned, or loaded with load_outputs_parametric)
    sim = _session('parametric', tmp_path)
    given = sim.get_hourly_df().copy()
    sim.outputs_param_simulation_hourly = given
    assert _climates(sim.get_monthly_df()) == ['Seville', 'Sydney']
    assert _climates(sim.get_monthly_df(epw_filter='Sydney')) == ['Sydney']
    assert sim.outputs_param_simulation_hourly is given


def test_the_filtered_aggregation_of_a_normalised_hourly_table_is_in_its_units(tmp_path, monkeypatch):
    sim = _session('parametric', tmp_path)
    sim.get_hourly_df(epw_filter='Seville')
    calls = []
    monkeypatch.setattr(sim, 'normalize_outputs', lambda df_types: (
        calls.append(df_types), sim._get_normalized_output_df_types().update(df_types)))
    sim.normalize_outputs(['parametric_hourly'])
    sim.get_monthly_df(epw_filter='Sydney')
    assert calls == [['parametric_hourly']] * 2
    assert {'parametric_hourly', 'parametric_monthly'} <= sim._get_normalized_output_df_types()
