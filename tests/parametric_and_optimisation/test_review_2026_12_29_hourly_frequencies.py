"""The hourly tables of the CSV and ESO files whose rows are not all hours of the run period, without EnergyPlus.

EnergyPlus writes a row for each period of the shortest frequency of the outputs of a file. The hourly tables took each
row for an hour from the date of the first one: with the outputs of each timestep, 4 days became 24, with a sixth of
their energy in each; with daily outputs, 4 days were 4 hours; and the design days that are simulated out of the run
period moved the dates of its hours. Nothing said it.
"""
import calendar
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.parametric_and_optimisation import main
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation
from accim.parametric_and_optimisation.utils import expand_to_hourly_dataframe

TEMPERATURE = 'BLOCK1:ZONE1:Zone Operative Temperature [C]'
ENERGY = 'Electricity:Facility [J]'
SEVILLE_JULY = '  Environment,SEVILLE,WeatherFileRunPeriod,07/01/2002,07/02/2002,Monday,2,Use RunPeriod Specified Day'
DESIGN_DAYS = ''.join(f' Environment,DESIGN DAY {date},SizingPeriod:DesignDay,{date},{date},SummerDesignDay,1\n'
                      for date in ('08/15', '01/15'))


def _stamps(days, step=60):
    """The dates of the rows of some days ('07/01'), as EnergyPlus writes them, with a row each ``step`` minutes."""
    return [f' {day}  {minute // 60:02d}:{minute % 60:02d}:00' for day in days for minute in range(step, 1441, step)]


def _write(folder, table, eio=None):
    folder.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(table).to_csv(folder / 'eplusout.csv', index=False)
    if eio is not None:
        (folder / 'eplusout.eio').write_text(eio, encoding='latin-1')
    return folder


def _session(folders, kind='parametric'):
    results = pd.DataFrame({'p': np.arange(len(folders), dtype=float), 'epw': 'Seville', 'pareto-optimal': True,
                            'output_dir': [str(folder) for folder in folders]})
    results.attrs['parameters_names'] = ['p']
    if kind == 'parametric':
        sim = ParametricSimulation(parameters_type=None)
        sim.outputs_param_simulation = results
    else:
        sim = OptimisationSimulation(parameters_type=None)
        sim.outputs_optimisation = results
    sim.last_run_type = kind
    return sim


def _timestep_table(days, step=10):
    """A temperature that rises 1 K in each hour and an energy of 6 J in each hour, at each timestep."""
    stamps = _stamps(days, step)
    per_hour = 60 // step
    return {'Date/Time': stamps,
            f'{TEMPERATURE}(TimeStep)': np.arange(len(stamps)) / per_hour,
            f'{ENERGY}(TimeStep)': [6 / per_hour] * len(stamps)}


@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
def test_the_outputs_of_each_timestep_give_the_values_of_each_hour(tmp_path, kind):
    sim = _session([_write(tmp_path / 'sim', _timestep_table(['01/30', '01/31', '02/01']))], kind)
    with pytest.warns(UserWarning, match='outputs of each timestep: in the hourly table'):
        hourly = sim.get_hourly_df(skip_confirmation=True)

    assert hourly['datetime'].tolist() == pd.date_range('2023-01-30 01:00', periods=72, freq='h').tolist()
    # The mean of the six timesteps of each hour: 2.5 timesteps after the first one
    assert hourly[f'{TEMPERATURE}(TimeStep)'].to_numpy() == pytest.approx(np.arange(72) + 2.5 / 6)
    assert hourly[f'{ENERGY}(TimeStep)'].to_numpy() == pytest.approx([6.0] * 72)
    monthly = sim.get_output_df(frequency='monthly')
    assert monthly['month'].astype(str).tolist() == ['2023-01', '2023-02']
    assert monthly[f'{ENERGY}(TimeStep)'].tolist() == pytest.approx([6 * 48, 6 * 24])


def test_the_hourly_outputs_of_a_file_with_those_of_each_timestep(tmp_path):
    table = _timestep_table(['07/01', '07/02'], step=30)
    ends = [stamp.endswith(':00:00') for stamp in table['Date/Time']]
    hourly_values = iter(range(100, 148))
    table[f'{TEMPERATURE}(Hourly)'] = [float(next(hourly_values)) if end else np.nan for end in ends]
    table[f'{ENERGY}(Daily)'] = [np.nan] * 47 + [1.5] + [np.nan] * 47 + [2.5]
    sim = _session([_write(tmp_path / 'sim', table)])
    with pytest.warns(UserWarning, match='outputs of each timestep'):
        hourly = sim.get_hourly_df_parametric(skip_confirmation=True)

    assert len(hourly) == 48
    assert hourly[f'{TEMPERATURE}(Hourly)'].tolist() == [float(value) for value in range(100, 148)]
    assert hourly[f'{ENERGY}(Daily)'].dropna().to_dict() == {23: 1.5, 47: 2.5}
    # Only the hourly output: nothing to say
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        alone = sim.get_hourly_df_parametric(output_columns=['(Hourly)'], skip_confirmation=True)
    assert alone[f'{TEMPERATURE}(Hourly)'].tolist() == hourly[f'{TEMPERATURE}(Hourly)'].tolist()


def test_the_detailed_outputs_are_left_out_and_told(tmp_path):
    # The rows of the timesteps of the HVAC system (07:07) are between those of the timesteps of the zones
    stamps = [' 07/01  00:30:00', ' 07/01  00:37:00', ' 07/01  01:00:00', ' 07/01  01:30:00', ' 07/01  02:00:00']
    table = {'Date/Time': stamps, f'{ENERGY}(Each Call)': [1.0] * 5,
             f'{TEMPERATURE}(TimeStep)': [20.0, np.nan, 22.0, 24.0, 26.0],
             f'{TEMPERATURE}(Hourly)': [np.nan, np.nan, 21.0, np.nan, 25.0]}
    sim = _session([_write(tmp_path / 'sim', table)])
    with pytest.warns(UserWarning, match='reporting frequency Detailed are left out'):
        hourly = sim.get_hourly_df_parametric(skip_confirmation=True)
    assert f'{ENERGY}(Each Call)' not in hourly.columns
    assert hourly[f'{TEMPERATURE}(TimeStep)'].tolist() == [21.0, 25.0]
    assert hourly[f'{TEMPERATURE}(Hourly)'].tolist() == [21.0, 25.0]
    with pytest.raises(ValueError, match='each call of EnergyPlus'):
        sim.get_hourly_df_parametric(output_columns=['Each Call'], skip_confirmation=True)


@pytest.mark.parametrize('stamps, frequency', [
    ([' 07/01  24:00:00', ' 07/02  24:00:00'], 'Daily'), (['July', 'August'], 'Monthly'), (['August'], 'RunPeriod')])
def test_the_files_without_hours_are_refused(tmp_path, stamps, frequency):
    table = {'Date/Time': stamps, f'{ENERGY}({frequency})': [1.0] * len(stamps)}
    sim = _session([_write(tmp_path / 'sim', table)])
    with pytest.raises(ValueError, match=f'{frequency.lower()} outputs only.*write them hourly') as refused:
        sim.get_hourly_df_parametric(skip_confirmation=True)
    # The files are there: the storage options of the run have nothing to do with it
    assert 'storage options' not in str(refused.value)


# ------------------------------------------------------------------ the outputs of days, months and run periods

SUMMER = pd.date_range('2023-06-28 00:30', '2023-08-10 23:30', freq='h')
#: The design days of a model: two of them in the months of SUMMER, one of these a day of it
SIZING = ('2023-07-15', '2023-08-15', '2023-09-15', '2023-01-15')


def _periods(frequency, seed, times=SUMMER, sizing=()):
    """The mean temperature and the energy of each period of a simulation with several reporting frequencies
    ('Daily+Monthly'), the design days first: the number of the environment, the frequency, the number of the last day
    of the period in the environment, its last hour and its values."""
    environments = [pd.date_range(f'{day} 00:30', periods=24, freq='h') for day in sizing] + [times]
    for (number, hours) in enumerate(environments):
        random = np.random.default_rng([seed, len(sizing) - number])
        values = pd.DataFrame({TEMPERATURE: random.uniform(18, 32, len(hours)),
                               ENERGY: random.uniform(0, 9e6, len(hours))}, index=hours)
        for name in frequency.split('+'):
            keys = [0] * len(hours) if name == 'RunPeriod' else \
                hours.to_period({'Hourly': 'h', 'Daily': 'D', 'Monthly': 'M'}[name])
            for (_, period) in values.groupby(keys):
                end = period.index[-1]
                yield number, name, (end - hours[0]).days + 1, end, {TEMPERATURE: period[TEMPERATURE].mean(),
                                                                     ENERGY: period[ENERGY].sum()}


def _file_of(frequency, seed, times=SUMMER, sizing=()):
    """The table of the CSV file of :func:`_periods`, as EnergyPlus writes it: a row for each period of the shortest
    frequency, in the order of the dates in which they end, whatever their environment; the values of a run period
    replace those of a design day that ends in the same row; and the months are only named (' July')."""
    rows = {}
    for (_, name, _, end, values) in _periods(frequency, seed, times, sizing):
        rows.setdefault((end.month, end.day, end.hour + 1), {}).update(
            {f'{output}({name})': value for (output, value) in values.items()})
    with_days = frequency.startswith(('Hourly', 'Daily'))
    return pd.DataFrame([
        {'Date/Time': f' {month:02d}/{day:02d}  {hour:02d}:00:00' if with_days else f' {calendar.month_name[month]}',
         **rows[month, day, hour]} for (month, day, hour) in sorted(rows)])


def _eio_of(times=SUMMER, sizing=()):
    lines = [f' Environment,DAY,SizingPeriod:DesignDay,{day:%m/%d},{day:%m/%d},SummerDesignDay,1'
             for day in map(pd.Timestamp, sizing)]
    lines.append(f' Environment,SEVILLE,WeatherFileRunPeriod,{times[0]:%m/%d/%Y},{times[-1]:%m/%d/%Y},Friday,'
                 f'{len(times) // 24},Use RunPeriod Specified Day')
    return '\n'.join(lines)


def _study(folder, frequency, kind='parametric', times=SUMMER, sizing=(), with_eio=True):
    return _session([_write(folder / frequency / str(seed), _file_of(frequency, seed, times, sizing),
                            eio=_eio_of(times, sizing) if with_eio else None) for seed in (1, 2)], kind)


@pytest.mark.parametrize('kind, sizing', [('parametric', ()), ('parametric', SIZING), ('optimisation', SIZING)])
@pytest.mark.parametrize('source, frequency', [
    ('Daily', 'daily'), ('Daily', 'monthly'), ('Daily', 'runperiod'), ('Monthly', 'monthly'), ('Monthly', 'runperiod'),
    ('RunPeriod', 'runperiod')])
def test_the_outputs_of_days_months_and_run_periods_give_the_same_as_the_hourly_ones(tmp_path, kind, sizing, source,
                                                                                     frequency):
    expected = _study(tmp_path, 'Hourly', kind).get_output_df(frequency=frequency, skip_confirmation=True)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        table = _study(tmp_path, source, kind, sizing=sizing).get_output_df(frequency=frequency, skip_confirmation=True)
    assert len(table) == {'daily': 88, 'monthly': 6, 'runperiod': 2}[frequency]
    # The mean of the three months has the weights of their days (3, 31 and 10), as that of the hours
    pd.testing.assert_frame_equal(table.rename(columns=lambda name: name.replace(f'({source})', '(Hourly)')), expected)


@pytest.mark.parametrize('frequency', ['Monthly+RunPeriod', 'RunPeriod'])
def test_the_months_of_the_design_days_without_the_eio_file(tmp_path, frequency):
    """Without the eio file, ' July' may be a design day or the run period: only what is known for sure is read."""
    with pytest.raises(ValueError, match=r"of several environments (.|\n)*keep the '\.eio' files"):
        _study(tmp_path / 'sizing', frequency, sizing=SIZING, with_eio=False).get_output_df(frequency='runperiod')
    expected = _study(tmp_path / 'with', frequency).get_output_df(frequency='runperiod')
    without = _study(tmp_path / 'without', frequency, with_eio=False)
    if frequency == 'RunPeriod':
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            table = without.get_output_df(frequency='runperiod')
    else:
        with pytest.warns(UserWarning, match='each of the rows 0, 1 was read, but .* each month is taken as whole'):
            table = without.get_output_df(frequency='runperiod')
    energy = [column for column in table if ENERGY in column]
    pd.testing.assert_frame_equal(table[energy], expected[energy])


def test_an_output_of_a_longer_period_is_in_the_row_in_which_it_ends(tmp_path):
    sim = _study(tmp_path, 'Daily+Monthly+RunPeriod')
    daily = sim.get_output_df(frequency='daily', simulation_indices=[0]).set_index('day')
    assert len(daily) == 44
    alone = _study(tmp_path, 'Monthly').get_output_df(simulation_indices=[0]).set_index('month')
    monthly = daily[f'{ENERGY}(Monthly)'].dropna()
    assert monthly.index.astype(str).tolist() == ['2023-06-30', '2023-07-31', '2023-08-10']
    assert monthly.tolist() == pytest.approx(alone[f'{ENERGY}(Monthly)'].tolist())
    assert daily[f'{ENERGY}(RunPeriod)'].dropna().index.astype(str).tolist() == ['2023-08-10']
    # The three frequencies of each output have the same value in the run period
    whole = sim.get_output_df(frequency='runperiod').iloc[0]
    for output in (TEMPERATURE, ENERGY):
        assert whole[f'{output}(Monthly)'] == pytest.approx(whole[f'{output}(Daily)'])
        assert whole[f'{output}(RunPeriod)'] == pytest.approx(whole[f'{output}(Daily)'])
    assert sim.outputs_param_simulation_hourly is None


@pytest.mark.parametrize('source, columns, frequency, message', [
    ('Monthly', None, 'daily', r'monthly outputs only.*cannot be split in days'),
    ('RunPeriod', None, 'monthly', r'runperiod outputs only.*cannot be split in months'),
    ('Daily+Monthly', ['(Monthly)'], 'daily', r'monthly outputs only.*cannot be split in days')])
def test_the_outputs_of_periods_longer_than_those_of_the_table_are_refused(tmp_path, source, columns, frequency,
                                                                          message):
    sim = _study(tmp_path, source)
    with pytest.raises(ValueError, match=message):
        sim.get_output_df(frequency=frequency, output_columns=columns)


def test_the_simulations_with_the_same_parameters_and_the_functions_of_the_user(tmp_path):
    sim = _study(tmp_path, 'Monthly')
    sim.outputs_param_simulation['p'] = 1.0
    column = f'{TEMPERATURE}(Monthly)'
    files = [_file_of('Monthly', seed)[column] for seed in (1, 2)]
    assert sim.get_output_df(frequency='runperiod', agg_funcs={column: 'max'})[column].tolist() == \
        pytest.approx([values.max() for values in files])  # (pandas 2 reads the last digit of a CSV file otherwise)
    several = sim.get_output_df(frequency='runperiod', agg_funcs={column: ['mean', 'max']})
    means = [np.average(values, weights=[3, 31, 10]) for values in files]
    assert several[(column, 'mean')].tolist() == pytest.approx(means)
    without = sim.get_output_df(frequency='runperiod', include_summary_columns=False, output_columns=[column])
    assert list(without.columns) == [column] and len(without) == 2


@pytest.mark.parametrize('kind, sizing', [('parametric', ()), ('optimisation', SIZING)])
def test_the_averages_of_the_longer_outputs_of_a_file_with_hours(tmp_path, kind, sizing):
    """The average of a monthly output in the run period was the plain mean of its months: the 3 days of June and the 10
    of August counted as much as the whole July (0.11 and 0.06 K here)."""
    sim = _study(tmp_path, 'Hourly+Daily+Monthly+RunPeriod', kind, sizing=sizing)
    whole = sim.get_output_df(frequency='runperiod', skip_confirmation=True)
    for output in (TEMPERATURE, ENERGY):
        for frequency in ('Daily', 'Monthly', 'RunPeriod'):
            assert whole[f'{output}({frequency})'].tolist() == pytest.approx(whole[f'{output}(Hourly)'].tolist())


def test_the_functions_of_the_user_and_the_longer_outputs_of_a_file_with_hours(tmp_path):
    (temperature, energy) = (f'{TEMPERATURE}(Monthly)', f'{ENERGY}(Monthly)')
    files = [_file_of('Monthly', seed) for seed in (1, 2)]
    means = [np.average(file[temperature], weights=[3, 31, 10]) for file in files]
    for frequency in ('Hourly+Monthly', 'Monthly'):
        sim = _study(tmp_path, frequency)
        sim.outputs_param_simulation['p'] = 1.0  # (both simulations have the same parameters)
        table = sim.get_output_df(frequency='runperiod', output_columns=['(Monthly)'], agg_funcs={
            temperature: ['mean', 'min', 'max'], energy: ['sum', 'mean']})
        assert table[(temperature, 'mean')].tolist() == pytest.approx(means)
        assert table[(temperature, 'min')].tolist() == pytest.approx([file[temperature].min() for file in files])
        assert table[(temperature, 'max')].tolist() == pytest.approx([file[temperature].max() for file in files])
        assert table[(energy, 'sum')].tolist() == pytest.approx([file[energy].sum() for file in files])
        # The mean energy of a month: its total between its months, whatever they last
        assert table[(energy, 'mean')].tolist() == pytest.approx([file[energy].mean() for file in files])
        alone = sim.get_output_df(frequency='runperiod', include_summary_columns=False, simulation_indices=[1])
        assert alone[temperature].tolist() == pytest.approx(means[1:])


@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
def test_a_daily_output_with_a_schedule_of_its_own(tmp_path, kind):
    """An output with the field Schedule Name of its object has no values in the days in which that is 0: the day after
    a weekend has one day of the average of its month, and not three (until 2027-01-01)."""
    times = pd.date_range('2023-01-02 00:30', '2023-02-28 23:30', freq='h')
    table = _file_of('Hourly+Daily', 1, times)
    work_days = pd.date_range('2023-01-02', '2023-02-28', freq='D').day_of_week < 5
    column = f'{TEMPERATURE}(Daily:WORK DAYS)'
    table = table.rename(columns={f'{TEMPERATURE}(Daily)': column}).drop(columns=f'{ENERGY}(Daily)')
    table.loc[np.flatnonzero(table[column].notna())[~work_days], column] = np.nan
    assert table[column].count() == work_days.sum() == 42
    sim = _session([_write(tmp_path / 'sim', table, _eio_of(times))], kind)
    sim.get_hourly_df(skip_confirmation=True)

    expected = [table[column][:30 * 24].mean(), table[column][30 * 24:].mean()]
    assert sim.get_output_df(frequency='monthly')[column].tolist() == pytest.approx(expected)
    assert sim.get_output_df(frequency='runperiod')[column].tolist() == pytest.approx([table[column].mean()])


def test_a_file_whose_outputs_all_have_a_schedule(tmp_path):
    """ReadVarsESO writes no rows for the days in which all of them are 0: with the eio file, the design days are told
    from the run period without them (until 2027-01-01, they were in the hourly table)."""
    times = pd.date_range('2023-07-01 00:30', '2023-07-10 23:30', freq='h')
    sizing = ('2023-08-15', '2023-01-15')
    table = _file_of('Hourly', 1, times, sizing)
    table.columns = [str(name).replace('(Hourly)', '(Hourly:WORK DAYS)') for name in table.columns]
    # Its rows are in the order of the simulation, the design days first
    table = pd.concat([table[table['Date/Time'].str.startswith(f' {day}')] for day in ('08/15', '01/15', '07/')])
    hour = table['Date/Time'].str[8:10].astype(int)
    table = table[~table['Date/Time'].str.contains('07/(?:01|02|08|09) ') & (hour > 8) & (hour <= 18)]
    sim = _session([_write(tmp_path / 'sim', table, _eio_of(times, sizing))])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        hourly = sim.get_hourly_df(skip_confirmation=True)
    of_july = table.loc[table['Date/Time'].str.startswith(' 07/'), f'{TEMPERATURE}(Hourly:WORK DAYS)']
    assert len(hourly) == 6 * 10
    assert hourly[of_july.name].tolist() == pytest.approx(of_july.tolist(), rel=1e-12)
    assert not [item for item in caught if '.eio' in str(item.message)], [str(item.message) for item in caught]


def test_two_run_periods_in_the_same_month(tmp_path):
    """Their two values of July are one in the monthly table, which has the 10 days of the first and the 4 of the
    second."""
    runs = [pd.date_range(f'2023-07-{day} 00:30', periods=24 * days, freq='h')
            for (day, days) in (('01', 10), ('20', 4))]
    table = pd.concat([_file_of('Hourly+Monthly', seed, times) for (seed, times) in enumerate(runs)])
    sim = _session([_write(tmp_path / 'sim', table, eio='\n'.join(map(_eio_of, runs)))])
    for frequency in ('monthly', 'runperiod'):
        row = sim.get_output_df(frequency=frequency)
        for output in (TEMPERATURE, ENERGY):
            assert row[f'{output}(Monthly)'].tolist() == pytest.approx(row[f'{output}(Hourly)'].tolist())


@pytest.mark.parametrize('with_eio', [True, False])
@pytest.mark.parametrize('times, start_date, expected', [
    # A run period that goes on in the next year (January is before December in its files), one with a 29 February, and
    # the year that the user gives
    (pd.date_range('2023-11-28 00:30', '2024-01-02 23:30', freq='h'), None, ['2023-11', '2023-12', '2024-01']),
    (pd.date_range('2024-02-01 00:30', '2024-03-01 23:30', freq='h'), None, ['2024-02', '2024-03']),
    (pd.date_range('2023-02-27 00:30', '2023-03-01 23:30', freq='h'), '2017-02-27 01', ['2017-02', '2017-03'])])
def test_the_years_of_the_outputs_of_each_day(tmp_path, times, start_date, expected, with_eio):
    arguments = dict(start_date=start_date, simulation_indices=[0])
    sim = _study(tmp_path, 'Daily+Monthly+RunPeriod', times=times, with_eio=with_eio)
    monthly = sim.get_output_df(frequency='monthly', **arguments)
    assert monthly['month'].astype(str).tolist() == expected
    assert monthly[f'{ENERGY}(Monthly)'].tolist() == pytest.approx(monthly[f'{ENERGY}(Daily)'].tolist())
    assert monthly[f'{ENERGY}(RunPeriod)'].isna().tolist() == [True] * (len(expected) - 1) + [False]
    daily = sim.get_output_df(frequency='daily', **arguments)
    assert daily['day'].is_monotonic_increasing and len(daily) == len(times) / 24
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')  # the months are taken as whole without the eio file
        sim = _study(tmp_path, 'Monthly', times=times, with_eio=with_eio)
        only = sim.get_output_df(frequency='monthly', **arguments)
    if with_eio:  # (without it, February has 28 days)
        assert only['month'].astype(str).tolist() == expected
    assert only['month'].dt.month.tolist() == monthly['month'].dt.month.tolist()
    assert only[f'{ENERGY}(Monthly)'].tolist() == pytest.approx(monthly[f'{ENERGY}(Monthly)'].tolist())


@pytest.mark.parametrize('with_eio', [True, False])
@pytest.mark.parametrize('sizing', [(), ('2023-07-15',), ('2023-01-01',)])
def test_the_hourly_table_of_a_run_period_over_the_end_of_the_year(tmp_path, sizing, with_eio):
    """EnergyPlus writes January before December, so the table went from 1 January to 4 January, and so did those of its
    days and months."""
    times = pd.date_range('2023-12-30 00:30', '2024-01-02 23:30', freq='h')
    sim = _study(tmp_path, 'Hourly', times=times, sizing=sizing, with_eio=with_eio)
    hourly = sim.get_hourly_df(skip_confirmation=True, simulation_indices=[0])
    assert [str(date) for date in hourly['datetime'].iloc[[0, -1]]] == ['2023-12-30 01:00:00', '2024-01-03 00:00:00']
    assert hourly['datetime'].is_monotonic_increasing and len(hourly) == 96
    daily = sim.get_output_df(frequency='daily', simulation_indices=[0])
    expected = _study(tmp_path, 'Daily', times=times).get_output_df(frequency='daily', simulation_indices=[0])
    pd.testing.assert_frame_equal(daily, expected.rename(columns=lambda name: name.replace('(Daily)', '(Hourly)')))


def _ends(*runs):
    """The dates of the hourly table of some run periods: the ends of their hours."""
    return [hour + pd.Timedelta(minutes=30) for hours in runs for hour in hours]


def _hourly_file(folder, *runs, sizing=(), with_eio=True):
    """The file of EnergyPlus of some run periods, whose energy is the number of each hour in them, one after the other
    (that of the design days is negative): a row for each date, with its last value, in the order of the dates."""
    days = [pd.date_range(f'{day} 00:30', periods=24, freq='h') for day in sizing]
    hours = [hour for period in (*days, *runs) for hour in period]
    table = pd.DataFrame({'Date/Time': [f' {hour:%m/%d}  {hour.hour + 1:02d}:00:00' for hour in hours],
                          f'{ENERGY}(Hourly)': np.arange(len(hours), dtype=float) - 24 * len(days)})
    table = table.drop_duplicates('Date/Time', keep='last').sort_values('Date/Time')
    eio = '\n'.join([_eio_of(runs[0], sizing), *map(_eio_of, runs[1:])])
    return _write(folder, table, eio=eio if with_eio else None)


@pytest.mark.parametrize('with_eio', [True, False])
@pytest.mark.parametrize('first, last', [('2022-12-30', '2023-03-02'), ('2023-12-30', '2024-03-02'),
                                         ('2021-12-30', '2022-02-28'), ('2023-12-30', '2024-02-29')])
def test_the_february_of_the_second_year_of_a_run_period(tmp_path, first, last, with_eio):
    """The files have no years, and that of the first date was the only one that was looked for: the hours from 1 March
    of an ordinary year were those from 29 February, and those from 29 February, those from 1 March."""
    times = pd.date_range(f'{first} 00:30', f'{last} 23:30', freq='h')
    # (a run period that does not say if its February has 28 or 29 days begins in 2023)
    years = pd.DateOffset(years=2023 - times[0].year if last == '2022-02-28' else 0)
    sim = _session([_hourly_file(tmp_path / 'sim', times, with_eio=with_eio)])
    hourly = sim.get_hourly_df(skip_confirmation=True)
    assert hourly['datetime'].tolist() == _ends(times + years)
    assert hourly[f'{ENERGY}(Hourly)'].tolist() == list(range(len(times)))
    for (frequency, column, unit) in (('daily', 'day', 'D'), ('monthly', 'month', 'M')):
        table = sim.get_output_df(frequency=frequency)
        assert table[column].astype(str).tolist() == (times + years).to_period(unit).unique().astype(str).tolist()


@pytest.mark.parametrize('kind, sizing', [('parametric', ()), ('optimisation', SIZING)])
@pytest.mark.parametrize('first, second, months', [
    ('2023-07-01', '2023-12-30', ['2023-07', '2023-12', '2024-01']),
    ('2023-12-30', '2024-07-01', ['2023-12', '2024-01', '2024-07']),
    # The second one begins on the day after the end of the first one
    ('2023-12-28', '2024-01-01', ['2023-12', '2024-01'])])
def test_the_hours_of_two_run_periods(tmp_path, kind, sizing, first, second, months):
    """EnergyPlus writes their rows in the order of the dates, whatever their run period, and the hourly table dated
    them one after the other from the first one: the days of December were those that followed 4 July."""
    runs = [pd.date_range(f'{day} 00:30', periods=96, freq='h') for day in (first, second)]
    sim = _session([_hourly_file(tmp_path / 'sim', *runs, sizing=sizing)], kind)
    hourly = sim.get_hourly_df(skip_confirmation=True)
    assert hourly['datetime'].tolist() == _ends(*runs)
    assert hourly[f'{ENERGY}(Hourly)'].tolist() == list(range(192))
    daily = sim.get_output_df(frequency='daily')
    assert daily['day'].astype(str).tolist() == [str(hour.date()) for hours in runs for hour in hours[::24]]
    assert daily[f'{ENERGY}(Hourly)'].tolist() == [sum(range(24 * day, 24 * day + 24)) for day in range(8)]
    assert sim.get_output_df(frequency='monthly')['month'].astype(str).tolist() == months


def test_the_hours_of_a_run_period_longer_than_a_year(tmp_path):
    """EnergyPlus writes a row for each date, so its file only has the last time that each one was simulated: those
    values had the dates of the first year, and nothing said it."""
    times = pd.date_range('2023-01-01 00:30', '2024-01-31 23:30', freq='h')
    sim = _session([_hourly_file(tmp_path / 'sim', times)])
    with pytest.warns(UserWarning, match='simulate some dates more than once.*the ESO file has them all'):
        hourly = sim.get_hourly_df(skip_confirmation=True)
    assert hourly['datetime'].tolist() == _ends(times[-8760:])
    assert hourly[f'{ENERGY}(Hourly)'].tolist() == list(range(31 * 24, 396 * 24))


def test_the_days_of_a_run_period_that_a_later_one_simulates_too(tmp_path):
    """The file has the values of the last run period with each date: of a year with 29 February, only that day is left
    after another one without it. It was taken for a day of the second one."""
    first = pd.date_range('2024-01-07 00:30', periods=365 * 24, freq='h')
    second = pd.date_range('2022-11-25 00:30', periods=366 * 24, freq='h')
    sim = _session([_hourly_file(tmp_path / 'sim', first, second)])
    with pytest.warns(UserWarning, match='simulate some dates more than once'):
        hourly = sim.get_hourly_df(skip_confirmation=True)
    leap_day = np.flatnonzero((first.month == 2) & (first.day == 29))
    assert hourly[f'{ENERGY}(Hourly)'].tolist() == [*leap_day, *range((365 + 1) * 24, (365 + 366) * 24)]
    days = (hourly['datetime'] - pd.Timedelta(hours=1)).dt.strftime('%m/%d').iloc[::24].tolist()
    assert days == ['02/29', *second[24::24].strftime('%m/%d')]


@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
def test_a_leap_year_and_an_ordinary_one_in_a_study(tmp_path, kind):
    """Both had the year of the longest series, 2024: 1 March of the ordinary one was 29 February."""
    years = [pd.date_range(f'{year}-01-01 00:30', f'{year}-12-31 23:30', freq='h') for year in (2024, 2023)]
    sim = _session([_hourly_file(tmp_path / str(times[0].year), times) for times in years], kind)
    hourly = sim.get_hourly_df(skip_confirmation=True)
    for (number, times) in enumerate(years):
        assert hourly.loc[hourly['p'] == number, 'datetime'].tolist() == _ends(times)


@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
@pytest.mark.parametrize('as_text', [False, True])
def test_the_dates_of_the_hourly_values_of_the_cells(tmp_path, kind, as_text):
    """The function ``return_time_series`` leaves in the cells the hourly values of the simulation, in their order: they
    had the dates of the CSV file, from 1 January, and those of the design days, the first ones, were taken for the
    first days of the run period."""
    times = pd.date_range('2023-12-30 00:30', '2024-01-02 23:30', freq='h')
    summer = pd.date_range('2023-07-01 00:30', periods=96, freq='h')
    # The second simulation has no design days, and the third one has other dates
    sim = _session([_hourly_file(tmp_path / '0', times, sizing=SIZING), _hourly_file(tmp_path / '1', times),
                    _hourly_file(tmp_path / '2', summer)], kind)
    results = sim.outputs_param_simulation if kind == 'parametric' else sim.outputs_optimisation
    cells = [[float(value) for value in range(first, 96)] for first in (-96, 0, 0)]
    results['series'] = [str(cell) for cell in cells] if as_text else cells
    # An output that only some of the models of the study have is empty in the others (since 2026-12-31)
    results['of the first'] = [results['series'][0], np.nan, np.nan]
    results['of the others'] = [np.nan, *results['series'][1:]]

    hourly = sim.get_hourly_df(skip_confirmation=True)
    assert hourly['datetime'].tolist() == _ends(times, times, summer)
    assert hourly['series'].tolist() == [*range(96)] * 3
    first = hourly['p'] == 0
    assert hourly['of the first'].equals(hourly['series'].where(first))
    assert hourly['of the others'].equals(hourly['series'].where(~first))
    if kind == 'optimisation':  # (that table also has the outputs of the file, in the order of their dates)
        return
    # With the design days, each one with its date (they are simulated before the run period)
    every_hour = sim.get_hourly_df(skip_confirmation=True, simulation_indices=[0], only_run_period=False)
    assert every_hour['series'].tolist() == [*range(-96, 96)]
    days = [f'{date:%m-%d}' for date in (every_hour['datetime'] - pd.Timedelta(hours=1)).iloc[::24]]
    assert days == [day[5:] for day in SIZING] + ['12-30', '12-31', '01-01', '01-02']


def test_the_dates_of_the_hourly_values_of_the_cells_without_the_eio_file(tmp_path):
    times = pd.date_range('2023-12-30 00:30', '2024-01-02 23:30', freq='h')
    sim = _session([_hourly_file(tmp_path / str(number), times, with_eio=False) for number in range(2)])
    sim.outputs_param_simulation['series'] = [[float(value) for value in range(96)]] * 2
    hourly = sim.get_hourly_df(skip_confirmation=True)
    assert hourly['datetime'].tolist() == _ends(times, times)


@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
def test_a_month_with_a_design_day_after_the_run_period(tmp_path, program):
    """The files of both programs have the months January, July and July, in another order (that of EnergyPlus writes a
    blank before them): in that of ReadVarsESO, the month of the run period was that of the design day."""
    times = pd.date_range('2023-07-01 00:30', '2023-07-07 23:30', freq='h')
    file = _file_of('Monthly', 1, times, sizing=('2023-01-21', '2023-07-21'))
    if program == 'ReadVarsESO':
        file = file.iloc[[0, 2, 1]].assign(**{'Date/Time': ['January', 'July', 'July']})
    sim = _session([_write(tmp_path / 'sim', file, eio=_eio_of(times, ('2023-01-21', '2023-07-21')))])
    expected = _file_of('Monthly', 1, times)
    for frequency in ('monthly', 'runperiod'):
        table = sim.get_output_df(frequency=frequency)
        for output in (TEMPERATURE, ENERGY):
            assert table[f'{output}(Monthly)'].tolist() == pytest.approx(expected[f'{output}(Monthly)'].tolist())


def test_the_hourly_table_of_the_design_days_alone_is_told(tmp_path):
    table = {'Date/Time': _stamps(['01/15', '08/15']), f'{ENERGY}(Hourly)': [1.0] * 48}
    sim = _session([_write(tmp_path / 'sim', table, eio=DESIGN_DAYS)])
    with pytest.warns(UserWarning, match='does not simulate its run period'):
        hourly = sim.get_hourly_df(skip_confirmation=True)
    assert hourly['datetime'].iloc[[0, 24]].tolist() == [pd.Timestamp('2023-01-15 01:00'),
                                                         pd.Timestamp('2023-08-15 01:00')]


def test_a_study_whose_models_have_other_frequencies(tmp_path):
    folders = [_write(tmp_path / name, _file_of(name, 1), eio=_eio_of()) for name in ('Hourly', 'Daily', 'Monthly')]
    sim = _session(folders)
    with pytest.warns(UserWarning, match=r'left out of the hourly table(.|\n)*with the simulation_indices of these'):
        assert len(sim.get_output_df(frequency='daily')) == 44
    with pytest.warns(UserWarning, match=r'left out of the daily table(.|\n)*row 2(.|\n)*cannot be split in days'):
        table = sim.get_output_df(frequency='daily', simulation_indices=[1, 2])
    assert table['p'].tolist() == [1.0] * 44


@pytest.mark.parametrize('eio', [DESIGN_DAYS + SEVILLE_JULY, SEVILLE_JULY, None])
def test_the_design_days_are_left_out_of_the_hourly_table(tmp_path, eio):
    # As EnergyPlus writes them, in the order of the dates: the design days are before and after the run period. The eio
    # file does not have those of the HVAC sizing simulation if the model does not simulate its sizing periods
    days = ['01/15', '07/01', '07/02', '08/15']
    table = {'Date/Time': _stamps(days), f'{ENERGY}(Hourly)': np.repeat([1000.0, 1.0, 2.0, 1000.0], 24),
             f'{ENERGY}(Monthly)': [np.nan] * 23 + [24000.0] + [np.nan] * 47 + [72.0] + [np.nan] * 23 + [24000.0]}
    sim = _session([_write(tmp_path / 'sim', table, eio=eio)])
    hourly = sim.get_hourly_df_parametric(skip_confirmation=True)

    assert hourly['datetime'].tolist() == pd.date_range('2023-07-01 01:00', periods=48, freq='h').tolist()
    assert hourly[f'{ENERGY}(Hourly)'].tolist() == [1.0] * 24 + [2.0] * 24
    assert hourly[f'{ENERGY}(Monthly)'].dropna().tolist() == [72.0]
    # All the rows, as they are in the file
    every_row = sim.get_hourly_df_parametric(skip_confirmation=True, only_run_period=False)
    assert len(every_row) == 96
    # (with their dates, and not those that follow 15 January)
    assert [f'{date:%m/%d}' for date in every_row['datetime'].iloc[::24]] == days


def test_the_hourly_table_of_a_file_with_one_output(tmp_path):
    """EnergyPlus 9.6 or later writes one empty field too many before each of its values: the dates were not read, so
    the table had also the design days and began on 1 January."""
    stamps = _stamps(['01/15', '07/01', '07/02', '08/15'])
    folder = tmp_path / 'sim'
    folder.mkdir()
    (folder / 'eplusout.csv').write_text(f'Date/Time,{ENERGY}(Hourly)\n' + ''.join(
        f'{stamp},,{hour}\n' for hour, stamp in enumerate(stamps)))
    (folder / 'eplusout.eio').write_text(DESIGN_DAYS + SEVILLE_JULY)
    sim = _session([folder])
    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)
        hourly = sim.get_hourly_df(skip_confirmation=True)
        monthly = sim.get_output_df(frequency='monthly')

    assert hourly['datetime'].tolist() == pd.date_range('2023-07-01 01:00', periods=48, freq='h').tolist()
    assert hourly[f'{ENERGY}(Hourly)'].tolist() == list(range(24, 72))
    assert monthly[f'{ENERGY}(Hourly)'].tolist() == [sum(range(24, 72))]


@pytest.mark.parametrize('first', ['TimeStep', 'Each Call'])
@pytest.mark.parametrize('late', [True, False], ids=['9.6 to 26.2', '9.4'])
def test_an_output_of_each_step_before_the_hourly_one(tmp_path, first, late):
    """EnergyPlus 9.6 or later writes the values of the first output that are alone in their row in the column of the
    second one, and EnergyPlus 9.4 in its own. A last step of the systems at 07:59 leaves the hourly value alone."""
    stamps = _stamps(['07/01', '07/02'], step=30)
    empty = ',' if late else ''
    rows = []
    for number, stamp in enumerate(stamps):
        hour = number // 2
        if number % 2 == 0:
            rows.append(f'{stamp},{empty}{1000 + hour}')
        elif first == 'Each Call' and hour % 5 == 2:
            rows += [f'{stamp[:-8]}{hour % 24:02d}:59:00,{empty}{2000 + hour}', f'{stamp},,{hour}']
        else:
            rows.append(f'{stamp},{2000 + hour},{hour}')
    folder = tmp_path / 'sim'
    folder.mkdir()
    path = folder / 'eplusout.csv'
    path.write_text('\n'.join([f'Date/Time,{TEMPERATURE}({first}),{ENERGY}(Hourly)', *rows]) + '\n')
    (folder / 'eplusout.eio').write_text(SEVILLE_JULY)
    sim = _session([folder])

    hours = pd.date_range('2023-07-01 01:00', periods=48, freq='h').tolist()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)  # (the outputs of each timestep give the mean of each hour)
        hourly = sim.get_hourly_df(skip_confirmation=True)
    assert hourly['datetime'].tolist() == hours
    assert hourly[f'{ENERGY}(Hourly)'].tolist() == list(range(48))
    if first == 'TimeStep':
        assert hourly[f'{TEMPERATURE}(TimeStep)'].tolist() == [1500.0 + hour for hour in range(48)]
    # What the figures and the indicators read, and the filtered copies
    assert sim._hp_read_csv_columns(str(path), ['Electricity'])[f'{ENERGY}(Hourly)'].tolist() == list(range(48))
    for name, count in (('Electricity', 48), ('Operative', 96)):
        report = sim.filter_simulation_output_csvs(keep_columns=[name], csv_paths=[str(path)], verbose=False,
                                                   output_dir=tmp_path / name)
        copy = pd.read_csv(report['destination_path'].iloc[0])
        values = copy.iloc[:, 1].dropna()
        assert len(values) == count and (values < 100).all() == (name == 'Electricity')


def test_a_design_day_on_a_day_of_the_run_period_leaves_its_month_out(tmp_path):
    days = [f'07/{day:02d}' for day in range(14, 18)]
    table = {'Date/Time': _stamps(days), f'{ENERGY}(Hourly)': [1.0] * 96,
             f'{ENERGY}(Monthly)': [np.nan] * 47 + [5000.0] + [np.nan] * 47 + [96.0]}
    eio = DESIGN_DAYS.replace('08/15', '07/15').replace('01/15', '07/15') \
        + SEVILLE_JULY.replace('07/01/2002,07/02/2002,Monday,2', '07/14/2002,07/17/2002,Monday,4')
    sim = _session([_write(tmp_path / 'sim', table, eio=eio)])
    hourly = sim.get_hourly_df_parametric(skip_confirmation=True)
    assert len(hourly) == 96
    assert hourly['datetime'].iloc[0] == pd.Timestamp('2023-07-14 01:00')
    assert hourly[f'{ENERGY}(Monthly)'].dropna().tolist() == [96.0]


def test_a_file_with_more_than_100_outputs(tmp_path):
    # pandas warned (PerformanceWarning) for each output after the first 100, and the standard outputs of two zones are
    # 110
    table = {'Date/Time': _stamps(['07/01']), **{f'Output {i} [J](Hourly)': [float(i)] * 24 for i in range(120)}}
    sim = _session([_write(tmp_path / 'sim', table)])

    with warnings.catch_warnings():
        warnings.simplefilter('error', pd.errors.PerformanceWarning)
        hourly = sim.get_hourly_df_parametric(skip_confirmation=True)

    assert len(hourly) == 24
    assert hourly[[f'Output {i} [J](Hourly)' for i in range(120)]].iloc[0].tolist() == list(range(120))


@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
@pytest.mark.parametrize('days', [['01/10', '01/11'], ['01/10']])
def test_each_simulation_has_the_dates_of_its_run_period(tmp_path, kind, days):
    # Two models with other run periods: the second one had the dates of the first
    folders = [_write(tmp_path / name, {'Date/Time': _stamps(dates), f'{ENERGY}(Hourly)': [1.0] * 24 * len(dates)})
               for (name, dates) in (('july', ['07/01', '07/02']), ('january', days))]
    sim = _session(folders, kind)
    hourly = sim.get_hourly_df(skip_confirmation=True)
    first = hourly.groupby('p')['datetime'].min()
    assert first.tolist() == [pd.Timestamp('2023-07-01 01:00'), pd.Timestamp('2023-01-10 01:00')]
    monthly = sim.get_output_df(frequency='monthly')
    assert monthly.sort_values('p')['month'].astype(str).tolist() == ['2023-07', '2023-01']


@pytest.mark.parametrize('frequencies', [['Timestep'], ['Timestep', 'Daily']])
def test_the_timesteps_of_an_eso_file_give_hours(tmp_path, monkeypatch, frequencies):
    def frame(stamps, value):
        table = pd.DataFrame({('BLOCK1:ZONE1', 'Zone Operative Temperature', 'C'): value,
                              ('Electricity', 'Facility', 'J'): 2.0}, index=pd.Index(stamps, name='Date/Time'))
        return table

    data = {'Timestep': frame(_stamps(['07/01'], step=30), np.arange(48.0)), 'Daily': frame(['07/01'], 1.0)}
    monkeypatch.setattr(main, 'read_eso_using_readvarseso',
                        lambda **arguments: {'data': {name: data[name] for name in frequencies}})
    folder = _write(tmp_path / 'sim', {'x': [1.0]})
    (folder / 'eplusout.eso').write_text('', encoding='utf-8')
    (folder / 'eplusout.csv').unlink()
    sim = _session([folder])
    with pytest.warns(UserWarning, match='outputs of each timestep'):
        hourly = sim.get_hourly_df_parametric(file_source='eso', skip_confirmation=True)
    assert hourly['datetime'].tolist() == pd.date_range('2023-07-01 01:00', periods=24, freq='h').tolist()
    assert hourly['Zone Operative Temperature [C] | BLOCK1:ZONE1'].tolist() == [2 * hour + 0.5 for hour in range(24)]
    assert hourly['Facility [J] | Electricity'].tolist() == [4.0] * 24
    data['Timestep'] = data['Timestep'].iloc[0:0]
    if 'Daily' in frequencies:
        with pytest.raises(ValueError, match='has no hourly outputs, only Daily ones'):
            sim.get_hourly_df_parametric(file_source='eso', skip_confirmation=True)


@pytest.mark.parametrize('step', [60, 30])
@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
def test_the_hours_of_two_run_periods_of_an_eso_file(tmp_path, monkeypatch, kind, step):
    """read_eso_using_readvarseso() gives the last run period only, and so did the hourly tables, without a message:
    those of the CSV file of the same simulation have both."""
    runs = [pd.date_range(f'{day} 00:30', periods=96, freq='h') for day in ('2023-07-01', '2023-12-30')]
    # A design day, simulated before them, and the energy of each hour: the number of its day
    days = ['07/15', *(f'{hour:%m/%d}' for hours in runs for hour in hours[::24])]
    values = np.repeat(np.arange(-1.0, 8.0), 1440 // step) * step / 60
    outputs = pd.DataFrame({('Electricity', 'Facility', 'J'): values},
                           index=pd.Index(_stamps(days, step), name='Date/Time'))

    def read(only_run_period, **arguments):
        last = outputs.iloc[-4 * 1440 // step:] if only_run_period else outputs
        return {'data': {'Hourly' if step == 60 else 'Timestep': last}}

    monkeypatch.setattr(main, 'read_eso_using_readvarseso', read)
    eio = '\n'.join([_eio_of(runs[0], ('2023-07-15',)), _eio_of(runs[1])])
    folder = _write(tmp_path / 'sim', {'x': [1.0]}, eio=eio)
    (folder / 'eplusout.eso').write_text('', encoding='utf-8')
    sim = _session([folder], kind)
    method = sim.get_hourly_df_parametric if kind == 'parametric' else sim.get_hourly_df_optimisation
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', message='The files have outputs of each timestep')
        hourly = method(file_source='eso', skip_confirmation=True)
        every_hour = method(file_source='eso', skip_confirmation=True, only_run_period=False)
    assert hourly['datetime'].tolist() == _ends(*runs)
    assert hourly['Facility [J] | Electricity'].tolist() == np.repeat(np.arange(8.0), 24).tolist()
    assert every_hour['Facility [J] | Electricity'].tolist() == np.repeat(np.arange(-1.0, 8.0), 24).tolist()


@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
def test_the_days_of_two_run_periods_of_an_eso_file(tmp_path, monkeypatch, kind):
    """Without hourly outputs, the ESO file has a record for each day of each environment: only the days of the last run
    period were read, and none at all when its hourly outputs were looked for in both of them."""
    runs = [pd.date_range(f'{day} 00:30', periods=96, freq='h') for day in ('2023-07-01', '2023-12-30')]
    days = [hour for hours in ([pd.Timestamp('2023-07-15')], *(hours[::24] for hours in runs)) for hour in hours]
    outputs = pd.DataFrame({('Electricity', 'Facility', 'J'): np.arange(-1.0, 8.0)},
                           index=pd.Index([f' {day:%m/%d}' for day in days], name='Date/Time'))
    monkeypatch.setattr(main, 'read_eso_using_readvarseso', lambda only_run_period, **arguments: {
        'data': {'Daily': outputs.iloc[-4:] if only_run_period else outputs}})
    eio = '\n'.join([_eio_of(runs[0], ('2023-07-15',)), _eio_of(runs[1])])
    folder = _write(tmp_path / 'sim', {'x': [1.0]}, eio=eio)
    records = [record for hours in (days[:1], days[1:5], days[5:]) for record in (
        '1,AN ENVIRONMENT', *(f'3,{number},{day:%m,%d}, 0,Monday' for (number, day) in enumerate(hours, 1)))]
    (folder / 'eplusout.eso').write_text('\n'.join(['End of Data Dictionary', *records]) + '\n', encoding='utf-8')

    sim = _session([folder], kind)
    daily = sim.get_output_df(frequency='daily', file_source='eso', skip_confirmation=True)
    assert daily['day'].astype(str).tolist() == [str(day.date()) for day in days[1:]]
    assert daily['Facility [J] | Electricity'].tolist() == list(range(8))
    with pytest.raises(ValueError, match='has no hourly outputs, only Daily ones'):
        sim.get_hourly_df(file_source='eso', skip_confirmation=True)


def _eso_of(frequency, seed, sizing):
    """The text of the ESO file of :func:`_periods`, without its values, and these as read_eso_using_readvarseso gives
    them, with the dates of ReadVarsESO: one environment after the other."""
    names = {TEMPERATURE: ('BLOCK1:ZONE1', 'Zone Operative Temperature', 'C'), ENERGY: ('Electricity', 'Facility', 'J')}
    (text, tables, last) = ('End of Data Dictionary\n', {}, None)
    for (number, name, day, end, values) in _periods(frequency, seed, sizing=sizing):
        if number != last:
            (text, last) = (text + '1,SEVILLE,  37.42,  -5.90,   1.00,  31.00\n', number)
        text += {'Daily': f'3,{day},{end:%m},{end:%d}, 1,Friday\n', 'Monthly': f'4,{day},{end:%m}\n',
                 'RunPeriod': f'5,{day}\n'}[name]
        date = f' {end:%m/%d}' if 'Daily' in frequency else f'{end:%B}' if 'Monthly' in frequency else f'simdays={day}'
        (dates, rows) = tables.setdefault(name.capitalize(), ([], []))
        dates.append(date)
        rows.append(list(values.values()))
    return text, {name: pd.DataFrame(rows, index=dates, columns=pd.MultiIndex.from_tuples(names.values()))
                  for (name, (dates, rows)) in tables.items()}


@pytest.mark.parametrize('sizing', [(), SIZING])
@pytest.mark.parametrize('frequency', ['Daily+Monthly', 'Monthly', 'Monthly+RunPeriod', 'RunPeriod'])
def test_the_outputs_of_days_and_months_of_an_eso_file(tmp_path, monkeypatch, frequency, sizing):
    """The ESO file says which values are of the run period, without the eio file; and its outputs have the same name at
    all their frequencies: that of the shortest one is taken."""
    (text, data) = _eso_of(frequency, 1, sizing)
    monkeypatch.setattr(main, 'read_eso_using_readvarseso', lambda **arguments: {'data': data})
    folder = _write(tmp_path / 'sim', {'x': [1.0]})
    (folder / 'eplusout.eso').write_text(text, encoding='utf-8')
    sim = _session([folder])
    names = {'Zone Operative Temperature [C] | BLOCK1:ZONE1': TEMPERATURE, 'Facility [J] | Electricity': ENERGY}
    table = 'runperiod' if frequency == 'RunPeriod' else 'monthly'
    alone = _file_of({'runperiod': 'RunPeriod', 'monthly': 'Monthly'}[table], 1)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        read = sim.get_output_df(frequency=table, file_source='eso')
        whole = sim.get_output_df(frequency='runperiod', file_source='eso', output_columns=list(names))
    if table == 'monthly':
        assert read['month'].astype(str).tolist() == ['2023-06', '2023-07', '2023-08']
    for (name, output) in names.items():
        assert read[name].tolist() == pytest.approx(alone.filter(like=output).iloc[:, 0].tolist())
        assert whole[name].tolist() == pytest.approx(_file_of('RunPeriod', 1)[f'{output}(RunPeriod)'].tolist())
    with pytest.raises(ValueError, match='Requested ESO columns not found'):
        sim.get_output_df(frequency='runperiod', file_source='eso', output_columns=['other'])
    shortest = frequency.split('+')[0].capitalize()
    if len(data[shortest]) > 1:
        data[shortest] = data[shortest].iloc[1:]
        with pytest.raises(ValueError, match='schedule of their own'):
            sim.get_output_df(frequency='runperiod', file_source='eso')


def test_the_column_of_the_dates_is_not_an_output(tmp_path):
    table = {'Date/Time': _stamps(['07/01']), f'{ENERGY}(Hourly)': [1.0] * 24, 'Occupied Time [hr](Hourly)': [0.5] * 24}
    sim = _session([_write(tmp_path / 'sim', table)])
    hourly = sim.get_hourly_df_parametric(output_columns=['time'], skip_confirmation=True)
    assert [column for column in hourly.columns if '(' in column] == ['Occupied Time [hr](Hourly)']


def test_a_start_date_for_each_row():
    table = pd.DataFrame({'p': [1, 2], 'x': [[1.0, 2.0], [3.0, 4.0, 5.0]]})
    dates = ['2023-07-01 01', '2024-01-01 05']
    expanded = expand_to_hourly_dataframe(table, ['p'], start_date=dates, hourly_columns=['x'])
    assert expanded['datetime'].tolist() == [pd.Timestamp(text) for text in (
        '2023-07-01 01:00', '2023-07-01 02:00', '2024-01-01 05:00', '2024-01-01 06:00', '2024-01-01 07:00')]
    assert expanded['x'].tolist() == [1.0, 2.0, 3.0, 4.0, 5.0]
    with pytest.raises(ValueError, match='each of the 2 rows'):
        expand_to_hourly_dataframe(table, ['p'], start_date=dates[:1], hourly_columns=['x'])


@pytest.mark.parametrize('values', [[[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0, 7.0]]])
def test_the_start_date_of_each_stretch_of_the_hours_of_a_row(values):
    table = pd.DataFrame({'p': [1, 2], 'x': values})
    dates = [(('2023-07-01 23', 2), ('2023-12-31 23', 1)), (('2023-02-28 23', 1), ('2024-02-28 23', 2))]
    expanded = expand_to_hourly_dataframe(table, ['p'], start_date=dates, hourly_columns=['x'])
    # The last stretch goes on until the last value
    assert expanded['datetime'].tolist() == [pd.Timestamp(text) for text in (
        '2023-07-01 23:00', '2023-07-02 00:00', '2023-12-31 23:00',
        '2023-02-28 23:00', '2024-02-28 23:00', '2024-02-29 00:00', '2024-02-29 01:00')][:len(expanded)]
