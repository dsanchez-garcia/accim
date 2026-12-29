"""The hourly tables of the CSV and ESO files whose rows are not all hours of the run period, without EnergyPlus.

EnergyPlus writes a row for each period of the shortest frequency of the outputs of a file. The hourly tables took each
row for an hour from the date of the first one: with the outputs of each timestep, 4 days became 24, with a sixth of
their energy in each; with daily outputs, 4 days were 4 hours; and the design days that are simulated out of the run
period moved the dates of its hours. Nothing said it.
"""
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
    with pytest.raises(ValueError, match=f'{frequency.lower()} outputs only.*write them hourly'):
        sim.get_hourly_df_parametric(skip_confirmation=True)
    with pytest.raises(ValueError, match='write them hourly'):
        sim.get_output_df(frequency='runperiod')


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
