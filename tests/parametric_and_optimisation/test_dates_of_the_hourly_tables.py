"""The dates of the hourly, daily and monthly tables of the parametric module, without EnergyPlus: the years of several
run periods, the files whose dates have the year (OutputControl:Timestamp), the passes of the HVAC sizing simulation
that the eio file does not list, and the outputs with a schedule of their own that leaves values out.

Until 2026-12-31, a run period that begins before the end of the one before it was of the next year, also if the model
says that both are of the same winter; the files whose dates have the year gave a table from 1 January, or none; and
the hours of the passes were hours of the run period.
"""
import warnings

import pandas as pd
import pytest

from accim.parametric_and_optimisation import main

from ..core._simulation_files import DESIGN_DAY, PASS, RUN_PERIOD, SimulationFiles
from .test_review_2026_12_29_hourly_frequencies import _session

#: Two design days before the run periods, one of them on a day of a summer
DESIGN_DAYS = [(DESIGN_DAY, '2022-12-21', 1), (DESIGN_DAY, '2022-07-02', 1)]
#: The run periods of some models, and the years between those of their first days and 2023, that of the tables
RUN_PERIODS = {
    'the same winter': [('2021-12-28', 7), ('2021-12-30', 3)],
    'one within the other': [('2022-01-10', 6), ('2022-01-11', 3)],
    'back in the year': [('2022-07-01', 3), ('2022-01-14', 3)],
    'three years later': [('2019-07-01', 3), ('2022-07-01', 3)]}


def _simulation(run_periods, outputs, before=DESIGN_DAYS):
    return SimulationFiles([*before, *((RUN_PERIOD, *one) for one in run_periods)], outputs)


def _of_the_run_periods(simulation, name):
    """The value, the beginning and the end of each period of an output in the run periods."""
    frequency = next(frequency for output, frequency, _ in simulation.outputs if output == name)
    return [(value, begin, end)
            for (number, _, begin, end), value in zip(simulation.periods(frequency), simulation.values(name))
            if simulation.environments[number][0] == RUN_PERIOD]


def _in_2023(simulation):
    """The dates of the simulation in the tables, whose first one is of 2023."""
    first = next(first for kind, first, _ in simulation.environments if kind == RUN_PERIOD)
    return lambda date: date + pd.DateOffset(years=2023 - first.year)


def _read_by_readvarseso(simulation):
    """What read_eso_using_readvarseso() gives of the ESO file: its environments, one after the other."""
    def read(only_run_period=True, **arguments):
        hourly = 'Hourly' in [frequency for _, frequency, _ in simulation.outputs]
        data = {}
        for name, frequency, _ in simulation.outputs:
            rows = [(simulation.date(number, begin, end) if hourly else
                     f' {begin:%m/%d}' if frequency == 'Daily' else f'{begin:%B}', value)
                    for (number, _, begin, end), value in zip(simulation.periods(frequency), simulation.values(name))
                    if not only_run_period or number == len(simulation.environments) - 1]
            dates, values = zip(*rows)
            key, variable = name[:name.index(' [')].split(':')
            data.setdefault(frequency, {'dates': dates})[(key, variable, 'C')] = values
        return {'data': {frequency: pd.DataFrame({name: values for name, values in columns.items() if name != 'dates'},
                                                 index=pd.Index(columns['dates'], name='Date/Time'))
                         for frequency, columns in data.items()}}
    return read


def _eso_session(simulation, folder, monkeypatch, **options):
    simulation.write(folder, **options).unlink()
    monkeypatch.setattr(main, 'read_eso_using_readvarseso', _read_by_readvarseso(simulation))
    return _session([folder])


ESO_COLUMN = 'Zone Mean Air Temperature [C] | ZONE 0'


def _rows_of_the_table(simulation, name):
    """The date in the table and the value of each day or month of an output, in the order of the tables of days and
    months: that of the dates or, if several run periods have some, that of the run periods."""
    in_2023 = _in_2023(simulation)
    rows = [(number, in_2023(begin), value) for (number, _, begin, _), value in
            zip(simulation.periods(name[name.rindex('(') + 1:-1]), simulation.values(name))
            if simulation.environments[number][0] == RUN_PERIOD]
    dates = [day for number, (kind, first, days) in enumerate(simulation.environments) if kind == RUN_PERIOD
             for day in pd.date_range(first, periods=days)]
    repeated = len(set(dates)) < len(dates)
    return [(date, value) for _, date, value in sorted(rows, key=lambda row: (row[0] if repeated else 0, row[1]))]


@pytest.mark.parametrize('before', [[], DESIGN_DAYS], ids=['', 'design days'])
@pytest.mark.parametrize('run_periods', RUN_PERIODS.values(), ids=list(RUN_PERIODS))
def test_the_years_of_the_run_periods_of_an_eso_file(tmp_path, monkeypatch, run_periods, before):
    """It has all the hours of each run period, also those with the dates of others, and each one is of its year."""
    simulation = _simulation(run_periods, ['Hourly'], before)
    sim = _eso_session(simulation, tmp_path / 'hourly', monkeypatch)
    in_2023, periods = _in_2023(simulation), _of_the_run_periods(simulation, simulation.outputs[0][0])
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        hourly = sim.get_hourly_df(file_source='eso', skip_confirmation=True)
        daily = sim.get_output_df(frequency='daily', file_source='eso', skip_confirmation=True)
        monthly = sim.get_output_df(frequency='monthly', file_source='eso', skip_confirmation=True)
        whole = sim.get_output_df(frequency='runperiod', file_source='eso', skip_confirmation=True)
    assert hourly['datetime'].tolist() == [in_2023(end) for _, _, end in periods]
    values = [value for value, _, _ in periods]
    assert hourly[ESO_COLUMN].tolist() == values
    assert whole[ESO_COLUMN].tolist() == pytest.approx([sum(values) / len(values)])

    # A row for each day and for each month of each run period, those with the same dates too; and the outputs of each
    # day and of each month give the same rows
    for table, column, unit in ((daily, 'day', 'D'), (monthly, 'month', 'M')):
        frequency = 'Daily' if column == 'day' else 'Monthly'
        simulation = _simulation(run_periods, [frequency], before)
        rows = _rows_of_the_table(simulation, simulation.outputs[0][0])
        assert table[column].tolist() == [date.to_period(unit) for date, _ in rows]
        means = {}
        for value, begin, _ in periods:
            means.setdefault((value // 1e5, in_2023(begin).to_period(unit)), []).append(value)
        means = {key: sum(of_period) / len(of_period) for key, of_period in means.items()}
        assert table[ESO_COLUMN].tolist() == pytest.approx([
            means[value // 1e5, date.to_period(unit)] for date, value in rows])
        sim = _eso_session(simulation, tmp_path / column, monkeypatch)
        alone = sim.get_output_df(frequency=frequency.lower(), file_source='eso', skip_confirmation=True)
        assert alone[column].tolist() == table[column].tolist()
        assert alone[ESO_COLUMN].tolist() == [value for _, value in rows]


def test_the_years_that_energyplus_chooses_are_not_those_of_the_model(tmp_path, monkeypatch):
    """The eio file of a model that does not give them has, for each run period, one in which it begins on its day of
    the week, or 2017: a run period that begins before the end of the other one is of the next year, as without them."""
    for number, run_periods in enumerate(([('2013-07-01', 3), ('2014-01-14', 3)],
                                          [('2017-07-01', 3), ('2017-01-14', 3)],
                                          [('2011-07-01', 3), ('2010-07-02', 3)])):
        simulation = _simulation(run_periods, ['Hourly'])
        sim = _eso_session(simulation, tmp_path / str(number), monkeypatch)
        hourly = sim.get_hourly_df(file_source='eso', skip_confirmation=True)
        years = hourly['datetime'].sub(pd.Timedelta(hours=1)).dt.year.iloc[::24]
        assert years.tolist() == [2023] * 3 + [2024] * 3


@pytest.mark.parametrize('with_years', [True, False])
def test_the_years_of_the_run_periods_of_a_csv_file(tmp_path, with_years):
    simulation = _simulation(RUN_PERIODS['back in the year'], ['Hourly', 'Daily', 'Monthly'])
    path = simulation.write(tmp_path / 'sim', with_years=with_years)
    sim = _session([path.parent])
    hourly = sim.get_hourly_df(skip_confirmation=True)
    name = simulation.outputs[0][0]
    periods = _of_the_run_periods(simulation, name)
    # The eio files of EnergyPlus 8.9 have no years: January is after July
    years = [0] * 72 + [0 if with_years else 1] * 72
    assert hourly['datetime'].tolist() == [_in_2023(simulation)(end) + pd.DateOffset(years=year)
                                           for (_, _, end), year in zip(periods, years)]
    assert hourly[name].tolist() == [value for value, _, _ in periods]
    monthly = sim.get_output_df(frequency='monthly')
    assert monthly['month'].astype(str).tolist() == (['2023-01', '2023-07'] if with_years else ['2023-07', '2024-01'])
    # The hours follow the first one that the user gives one after the other
    given = sim.get_hourly_df(skip_confirmation=True, start_date='2019-07-01 01')
    assert given['datetime'].tolist() == pd.date_range('2019-07-01 01:00', periods=144, freq='h').tolist()


@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
def test_the_run_periods_of_a_csv_file_that_only_has_the_last_time_of_each_date(tmp_path, kind):
    """The days of the first one that are left are before and after those of the second one: each run period has its
    rows in the tables, with their dates."""
    simulation = _simulation(RUN_PERIODS['one within the other'], ['Hourly'])
    sim = _session([simulation.write(tmp_path / 'sim').parent], kind)
    with pytest.warns(UserWarning, match='simulate some dates more than once'):
        hourly = sim.get_hourly_df(skip_confirmation=True)
    name = simulation.outputs[0][0]
    of_file = set(simulation.table()[name])
    kept = [(value, end) for value, _, end in _of_the_run_periods(simulation, name) if value in of_file]
    assert hourly['datetime'].tolist() == [_in_2023(simulation)(end) for _, end in kept]
    assert hourly[name].tolist() == [value for value, _ in kept]
    # (from the same hourly table)
    daily = sim.get_output_df(frequency='daily')
    assert daily['day'].astype(str).tolist() == [f'2023-01-{day}' for day in range(10, 16)]
    assert daily[name].tolist() == pytest.approx([
        sum(value for value, _ in kept[24 * day:24 * day + 24]) / 24 for day in (0, 3, 4, 5, 1, 2)])


@pytest.mark.parametrize('shortest', [['Hourly'], ['TimeStep'], ['TimeStep', 'Hourly']], ids=' '.join)
@pytest.mark.parametrize('beginning', [False, True], ids=['end', 'beginning'])
def test_the_longer_outputs_of_the_files_whose_dates_have_the_year(tmp_path, beginning, shortest):
    """Each value counts the hours of its day, month or run period in the averages of the months and of the run period,
    also in the files whose dates are the beginnings: until 2026-12-31, they had the value of the first day for one
    hour, and those of the months and of the run periods had none."""
    simulation = _simulation([('2022-01-14', 40)], [*shortest, 'Daily', 'Monthly', 'RunPeriod'])
    sim = _session([simulation.write(tmp_path / 'sim', iso=True, beginning=beginning).parent])
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        warnings.filterwarnings('ignore', 'The files have outputs of each timestep')
        tables = {frequency: sim.get_output_df(frequency=frequency) for frequency in ('daily', 'monthly', 'runperiod')}
        hourly = sim.get_hourly_df(skip_confirmation=True)
    of_days, of_months, of_run_period = [name for name, _, _ in simulation.outputs[-3:]]
    days, months, whole = [[value for value, _, _ in _of_the_run_periods(simulation, name)]
                           for name in (of_days, of_months, of_run_period)]
    # (18 days of January and 22 of February)
    assert (len(days), len(months), len(whole)) == (40, 2, 1)
    assert tables['daily'][of_days].tolist() == days
    assert tables['monthly'][of_days].tolist() == pytest.approx([sum(days[:18]) / 18, sum(days[18:]) / 22], rel=1e-12)
    assert tables['monthly'][of_months].tolist() == months
    for name, value in ((of_days, sum(days) / 40), (of_months, (18 * months[0] + 22 * months[1]) / 40),
                        (of_run_period, whole[0])):
        assert tables['runperiod'][name].tolist() == pytest.approx([value], rel=1e-12)
    # In the hourly table, each one is in the last hour of its period
    for name, values, last in ((of_days, days, range(23, 960, 24)), (of_months, months, (18 * 24 - 1, 959)),
                               (of_run_period, whole, (959,))):
        assert dict(hourly[name].reset_index(drop=True).dropna()) == dict(zip(last, values))


@pytest.mark.parametrize('beginning', [False, True], ids=['end', 'beginning'])
@pytest.mark.parametrize('kind, eio', [('parametric', True), ('optimisation', True), ('parametric', False)])
def test_the_files_whose_dates_have_the_year(tmp_path, kind, eio, beginning):
    """Those of the hours are the ends of their intervals, as in the other files, or their beginnings."""
    simulation = _simulation(RUN_PERIODS['back in the year'], ['Hourly', 'Daily', 'Monthly'])
    path = simulation.write(tmp_path / 'sim', iso=True, beginning=beginning, eio=eio)
    sim = _session([path.parent], kind)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        hourly = sim.get_hourly_df(skip_confirmation=True)
        daily = sim.get_output_df(frequency='daily')
        monthly = sim.get_output_df(frequency='monthly')
    name, of_days, of_months = [name for name, _, _ in simulation.outputs]
    periods = _of_the_run_periods(simulation, name)
    if not eio:  # (without the eio file, they are in the order of their dates)
        periods = sorted(periods, key=lambda period: period[2])
    assert hourly['datetime'].tolist() == [begin if beginning else end for _, begin, end in periods]
    assert hourly[name].tolist() == [value for value, _, _ in periods]
    # Those of the days and of the months are in the order of their dates
    for table, column, output in ((daily, 'day', of_days), (monthly, 'month', of_months)):
        rows = sorted(_of_the_run_periods(simulation, output), key=lambda period: period[1])
        assert table[column].astype(str).tolist() == [str(begin.to_period(column[0].upper())) for _, begin, _ in rows]
        assert table[output].tolist() == [value for value, _, _ in rows]


@pytest.mark.parametrize('iso', [False, True])
def test_the_hours_of_the_timesteps_whose_dates_are_their_beginnings(tmp_path, iso):
    """The timesteps of 08:00 and 08:30 and the hourly value of 08:00 are of the same hour. Each hour had the second
    half of one and the first half of the next one."""
    simulation = _simulation([('2022-07-01', 2)], ['TimeStep', 'Hourly', 'Daily'])
    sim = _session([simulation.write(tmp_path / 'sim', iso=iso, beginning=True).parent])
    with pytest.warns(UserWarning, match='outputs of each timestep'):
        hourly = sim.get_hourly_df(skip_confirmation=True)
    of_steps, of_hours, of_days = [name for name, _, _ in simulation.outputs]
    steps, hours = [[value for value, _, _ in _of_the_run_periods(simulation, name)] for name in (of_steps, of_hours)]
    assert hourly['datetime'].tolist() == pd.date_range(f'{2022 if iso else 2023}-07-01', periods=48, freq='h').tolist()
    assert hourly[of_hours].tolist() == hours
    assert hourly[of_steps].tolist() == [(first + second) / 2 for first, second in zip(steps[::2], steps[1::2])]
    # In the last hour of each day, as in the other files, and not in the first one, where EnergyPlus writes it: the
    # averages of the months count the hours of the day up to there
    assert hourly[of_days].dropna().index.tolist() == [23, 47]


@pytest.mark.parametrize('beginning', [False, True], ids=['end', 'beginning'])
@pytest.mark.parametrize('frequency', ['Daily', 'Monthly', 'RunPeriod'])
def test_the_files_whose_dates_have_the_year_without_hours(tmp_path, frequency, beginning):
    """They were refused: their dates were not read."""
    simulation = _simulation([('2022-07-01', 3), ('2022-12-30', 5)], [frequency])
    sim = _session([simulation.write(tmp_path / 'sim', iso=True, beginning=beginning).parent])
    name = simulation.outputs[0][0]
    values = [value for value, _, _ in _of_the_run_periods(simulation, name)]
    if frequency == 'Daily':
        daily = sim.get_output_df(frequency='daily')
        assert daily['day'].astype(str).tolist() == ['2022-07-01', '2022-07-02', '2022-07-03', '2022-12-30',
                                                     '2022-12-31', '2023-01-01', '2023-01-02', '2023-01-03']
        assert daily[name].tolist() == values
    if frequency == 'Monthly':
        monthly = sim.get_output_df(frequency='monthly')
        assert monthly['month'].astype(str).tolist() == ['2022-07', '2022-12', '2023-01']
        assert monthly[name].tolist() == values
    # The mean of the days, of the months and of the run periods, each one with its hours
    hours = [(end - begin) / pd.Timedelta(hours=1) for _, begin, end in _of_the_run_periods(simulation, name)]
    whole = sim.get_output_df(frequency='runperiod')
    assert whole[name].tolist() == pytest.approx([sum(map(lambda value, weight: value * weight, values, hours))
                                                  / sum(hours)])


@pytest.mark.parametrize('source', ['csv', 'eso'])
def test_the_passes_that_the_eio_file_does_not_list(tmp_path, monkeypatch, source):
    """The HVAC sizing simulation of a model whose sizing periods are days of the weather file: their hours were taken
    for those of the run period, with a warning that the eio file could be that of another simulation."""
    passes = [(PASS, '2022-01-08', 7), (PASS, '2022-07-15', 7)]
    simulation = _simulation([('2022-07-19', 5)], ['Hourly'], passes)
    if source == 'csv':
        sim = _session([simulation.write(tmp_path / 'sim').parent])
        name = simulation.outputs[0][0]
    else:
        sim, name = _eso_session(simulation, tmp_path / 'sim', monkeypatch), ESO_COLUMN
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        hourly = sim.get_hourly_df(skip_confirmation=True, file_source=source)
        every_hour = sim.get_hourly_df(skip_confirmation=True, file_source=source, only_run_period=False)
    periods = _of_the_run_periods(simulation, simulation.outputs[0][0])
    assert hourly['datetime'].tolist() == [_in_2023(simulation)(end) for _, _, end in periods]
    assert hourly[name].tolist() == [value for value, _, _ in periods]
    # With them, each hour is on its day; the CSV file only has the last time of each date
    days = every_hour['datetime'].sub(pd.Timedelta(hours=1)).dt.strftime('%m-%d').iloc[::24].tolist()
    of_passes = [f'{day:%m-%d}' for _, first, length in passes for day in pd.date_range(first, periods=length)]
    of_run_period = [f'{day:%m-%d}' for day in pd.date_range('2022-07-19', periods=5)]
    assert sorted(days) == sorted(of_passes + of_run_period if source == 'eso' else {*of_passes, *of_run_period})


def test_the_hourly_values_of_the_cells(tmp_path):
    """The function return_time_series leaves in the cells the hourly values in the order of the simulation."""
    folders, cells, dates = [], [], []
    for number, name in enumerate(('the same winter', 'back in the year')):
        simulation = _simulation(RUN_PERIODS[name], ['Hourly'])
        folders.append(simulation.write(tmp_path / str(number)).parent)
        cells.append(simulation.values(simulation.outputs[0][0]))
        dates.append([_in_2023(simulation)(end)
                      for _, _, end in _of_the_run_periods(simulation, simulation.outputs[0][0])])
    sim = _session(folders)
    sim.outputs_param_simulation['series'] = cells
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')  # (the file does not have all of them)
        hourly = sim.get_hourly_df(skip_confirmation=True)
    for number in range(2):
        rows = hourly[hourly['p'] == number]
        assert rows['datetime'].tolist() == dates[number]
        assert rows['series'].tolist() == cells[number][48:]


@pytest.mark.parametrize('kind', ['parametric', 'optimisation'])
def test_the_outputs_with_a_schedule_of_their_own(tmp_path, kind):
    """The CSV file has their values one after another from the first row: those of the ESO file are read, if it is
    there."""
    simulation = _simulation([('2022-07-01', 3), ('2022-12-30', 5)], ['Hourly*', 'Hourly', 'Daily*', 'Monthly'])
    path = simulation.write(tmp_path / 'sim')
    sim = _session([path.parent], kind)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        hourly = sim.get_hourly_df(skip_confirmation=True)
        daily = sim.get_output_df(frequency='daily')
    names = [name for name, _, _ in simulation.outputs]
    for name in names[:2]:
        expected = pd.Series([value for value, _, _ in _of_the_run_periods(simulation, name)], name=name)
        pd.testing.assert_series_equal(hourly[name], expected)
    expected = pd.Series([value for value, _, _ in _of_the_run_periods(simulation, names[2])], name=names[2])
    pd.testing.assert_series_equal(daily[names[2]], expected)
    assert hourly[names[2]].iloc[23::24].reset_index(drop=True).equals(expected)

    path.with_suffix('.eso').unlink()
    with pytest.warns(UserWarning, match='The ESO file of the simulation has their dates'):
        without = sim.get_hourly_df(skip_confirmation=True)
    pd.testing.assert_series_equal(without['datetime'], hourly['datetime'])
    assert not without[names[0]].equals(hourly[names[0]])
