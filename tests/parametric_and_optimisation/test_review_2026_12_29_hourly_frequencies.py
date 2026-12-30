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
        [values.max() for values in files]
    several = sim.get_output_df(frequency='runperiod', agg_funcs={column: ['mean', 'max']})
    means = [np.average(values, weights=[3, 31, 10]) for values in files]
    assert several[(column, 'mean')].tolist() == pytest.approx(means)
    without = sim.get_output_df(frequency='runperiod', include_summary_columns=False, output_columns=[column])
    assert list(without.columns) == [column] and len(without) == 2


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


def test_a_study_whose_models_have_other_frequencies(tmp_path):
    folders = [_write(tmp_path / name, _file_of(name, 1), eio=_eio_of()) for name in ('Hourly', 'Daily', 'Monthly')]
    sim = _session(folders)
    with pytest.warns(UserWarning, match=r'left out of the hourly table(.|\n)*with the simulation_indices of these'):
        assert len(sim.get_output_df(frequency='daily')) == 44
    with pytest.warns(UserWarning, match=r'left out of the daily table(.|\n)*row 2(.|\n)*cannot be split in days'):
        table = sim.get_output_df(frequency='daily', simulation_indices=[1, 2])
    assert table['p'].tolist() == [1.0] * 44


@pytest.mark.parametrize('with_eio', [True, False])
def test_the_design_days_are_left_out_of_the_hourly_table(tmp_path, with_eio):
    # As EnergyPlus writes them, in the order of the dates: the design days are before and after the run period
    days = ['01/15', '07/01', '07/02', '08/15']
    table = {'Date/Time': _stamps(days), f'{ENERGY}(Hourly)': np.repeat([1000.0, 1.0, 2.0, 1000.0], 24),
             f'{ENERGY}(Monthly)': [np.nan] * 23 + [24000.0] + [np.nan] * 47 + [72.0] + [np.nan] * 23 + [24000.0]}
    sim = _session([_write(tmp_path / 'sim', table, eio=DESIGN_DAYS + SEVILLE_JULY if with_eio else None)])
    hourly = sim.get_hourly_df_parametric(skip_confirmation=True)

    assert hourly['datetime'].tolist() == pd.date_range('2023-07-01 01:00', periods=48, freq='h').tolist()
    assert hourly[f'{ENERGY}(Hourly)'].tolist() == [1.0] * 24 + [2.0] * 24
    assert hourly[f'{ENERGY}(Monthly)'].dropna().tolist() == [72.0]
    # All the rows, as they are in the file
    every_row = sim.get_hourly_df_parametric(skip_confirmation=True, only_run_period=False)
    assert len(every_row) == 96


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
