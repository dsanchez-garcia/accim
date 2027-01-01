"""Tests for the rows of the CSV files as EnergyPlus writes them, and for the same simulations as ReadVarsESO writes
them (:mod:`accim.data.postprocessing.simulation_csv`).

With ``Output CSV`` in ``OutputControl:Files``, as the models of AddAccis have it, EnergyPlus 9.4 or later writes the
CSV file itself, and that is the file that ``run_ep`` leaves: its rows are in the order of their dates, so the design
days are among the days of the run period, and where both have a value for the same date that of the run period
replaces that of the design day; the values of the "month" and of the "run period" of a design day stay in the row of
its last timestep. ReadVarsESO writes one environment after the other. The first version of the module (2026-12-22)
read the second kind only: with the first one, a model that simulates its sizing periods gave the table of a design
day, daily files gave a 24th of their energy, and the hours of a run period through the end of the year were wrong
(found by an independent review, with simulations of both kinds).

The files of these tests are written by :class:`Simulation`, which follows what both programs were seen to write in
those simulations; the last test simulates the sample model with EnergyPlus and compares the rows with its ESO file.
"""
import calendar
import re
import shutil
import subprocess
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from accim.data.postprocessing import simulation_csv
from accim.data.postprocessing.simulation_csv import (HOURS, Environment, aggregate_rows, days_of,
                                                      read_energyplus_csv, read_environments, read_simulation_csv)
from accim.energyplus import find_energyplus

from . import test_table_arguments as table_arguments

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'

TOKENS = {'timestep': 'TimeStep', 'hourly': 'Hourly', 'daily': 'Daily', 'monthly': 'Monthly',
          'runperiod': 'RunPeriod'}
RATE = 'Whole Building:Facility Total HVAC Electricity Demand Rate [W]'
TEMPERATURE = 'Environment:Site Outdoor Air Drybulb Temperature [C]'
DESIGN_DAY, RUN_PERIOD = 'SizingPeriod:DesignDay', 'WeatherFileRunPeriod'
MONTHS = [calendar.month_name[number] for number in range(1, 13)]
LENGTHS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def _days(start, count):
    """The dates (month, day) of some days in a row, in a year that is not a leap year."""
    month, day = start
    dates = []
    for _ in range(count):
        dates.append((month, day))
        day += 1
        if day > LENGTHS[month - 1]:
            month, day = month % 12 + 1, 1
    return dates


class Simulation:
    """The outputs of a simulation of some environments, and its files as EnergyPlus and ReadVarsESO write them.

    Each environment is ``(type, first day, days, W)``: its rate has that value in every row, and its temperature is
    the number of the day in the environment (0 on the first one) in every timestep, so the values of the days, of the
    months and of the run period are known. The environments are simulated in the order given.
    """

    def __init__(self, environments, frequencies, timesteps=1):
        self.environments = environments
        self.frequencies = list(frequencies)
        self.timesteps = timesteps

    def eio(self):
        lines = ['! <Environment>,Environment Name,Environment Type, Start Date, End Date, Start DayOfWeek, '
                 'Duration {#days}, Source:Start DayOfWeek,  Use Daylight Saving']
        for number, (kind, start, count, _) in enumerate(self.environments):
            first, last = _days(start, count)[0], _days(start, count)[-1]
            year = '/2017' if kind == RUN_PERIOD else ''
            lines.append(f'Environment,ENVIRONMENT {number},{kind},{first[0]:02d}/{first[1]:02d}{year},'
                         f'{last[0]:02d}/{last[1]:02d}{year},Monday,{count},N/A,N/A')
        return '\n'.join(lines) + '\n'

    def _records(self):
        """The values that each environment reports: ``(environment, key of the row, frequency, W, C)``, with the key
        (month, day, hour, minute) of the last timestep of each period."""
        records = []
        for number, (_, start, count, rate) in enumerate(self.environments):
            dates = _days(start, count)
            month_days = {}
            for position, (month, day) in enumerate(dates):
                for hour in range(1, 25):
                    for step in range(1, self.timesteps + 1):
                        minute = 60 * step // self.timesteps
                        key = (month, day, hour - 1, minute) if minute < 60 else (month, day, hour, 0)
                        records.append((number, key, 'timestep', rate, float(position)))
                    records.append((number, (month, day, hour, 0), 'hourly', rate, float(position)))
                records.append((number, (month, day, 24, 0), 'daily', rate, float(position)))
                # The months of the environment, in their order (a month may come twice)
                if position == 0 or dates[position - 1][0] != month:
                    month_days[len(month_days)] = []
                month_days[len(month_days) - 1].append(position)
            for positions in month_days.values():
                month, day = dates[positions[-1]]
                records.append((number, (month, day, 24, 0), 'monthly', rate, float(np.mean(positions))))
            records.append((number, (*dates[-1], 24, 0), 'runperiod', rate, (count - 1) / 2))
        return [record for record in records if record[2] in self.frequencies]

    def _table(self, rows, stamp):
        columns = [f'{name}({TOKENS[frequency]})' for frequency in self.frequencies for name in (RATE, TEMPERATURE)]
        table = pd.DataFrame([values for _, values in rows], columns=columns)
        table.insert(0, 'Date/Time', [stamp(key) for key, _ in rows])
        return table

    def _timed(self):
        return any(frequency in self.frequencies for frequency in ('timestep', 'hourly', 'daily'))

    def energyplus(self):
        """The file that EnergyPlus writes: a row for each date and time, in their order, where the values of an
        environment replace those of the ones before it. Without timestep, hourly or daily outputs, the rows are those
        of the days in which a month or an environment ends, and they only say their month."""
        timed = self._timed()
        rows = {}
        for _, key, frequency, rate, temperature in self._records():
            values = rows.setdefault(key, {})
            values[f'{RATE}({TOKENS[frequency]})'] = rate
            values[f'{TEMPERATURE}({TOKENS[frequency]})'] = temperature
        ordered = sorted(rows.items())
        if timed:
            return self._table(ordered, lambda key: f' {key[0]:02d}/{key[1]:02d}  {key[2]:02d}:{key[3]:02d}:00')
        return self._table(ordered, lambda key: f' {MONTHS[key[0] - 1]}')

    def readvars(self):
        """The file of ReadVarsESO: one environment after the other, with a row for each period of the shortest
        frequency."""
        shortest = self.frequencies[0]
        rows = []
        for number, (_, _, count, _) in enumerate(self.environments):
            of_environment = {}
            for environment, key, frequency, rate, temperature in self._records():
                if environment != number:
                    continue
                if shortest == 'runperiod':
                    key = (count,)
                values = of_environment.setdefault(key, {})
                values[f'{RATE}({TOKENS[frequency]})'] = rate
                values[f'{TEMPERATURE}({TOKENS[frequency]})'] = temperature
            # In the order in which the environment reports them, which is that of its days
            rows += list(of_environment.items())
        if shortest in ('timestep', 'hourly'):
            return self._table(rows, lambda key: f' {key[0]:02d}/{key[1]:02d}  {key[2]:02d}:{key[3]:02d}:00')
        if shortest == 'daily':
            return self._table(rows, lambda key: f' {key[0]:02d}/{key[1]:02d}')
        if shortest == 'monthly':
            return self._table(rows, lambda key: MONTHS[key[0] - 1])
        return self._table(rows, lambda key: f'simdays={key[0]}')

    def write(self, folder, program, eio=True, name='Model[Seville.csv'):
        folder.mkdir(parents=True, exist_ok=True)
        table = self.energyplus() if program == 'EnergyPlus' else self.readvars()
        table.to_csv(folder / name, index=False)
        if eio:
            (folder / name.replace('.csv', '.eio')).write_text(self.eio(), encoding='latin-1')
        return folder / name


def read_environments_of(simulation):
    """The environments of a simulation of these tests, as :func:`read_environments` reads them from its eio file."""
    environments = []
    for number, (kind, start, count, _) in enumerate(simulation.environments):
        environments.append(Environment(f'ENVIRONMENT {number}', kind, start, _days(start, count)[-1], count))
    return environments


def _read(path, frequency, **kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        return read_simulation_csv(path, frequency, **kwargs)


ALL = ['timestep', 'hourly', 'daily', 'monthly', 'runperiod']
#: A winter design day, a run period of ten days of March with a design day on one of them, and a summer design day
DESIGN_DAYS_AND_MARCH = [(DESIGN_DAY, (7, 15), 1, 3000.0), (DESIGN_DAY, (3, 5), 1, 2000.0),
                         (DESIGN_DAY, (1, 15), 1, 1000.0), (RUN_PERIOD, (3, 1), 10, 100.0)]


# The emulation of the files ---------------------------------------------------------------------------------------

def test_the_files_written_for_the_tests_are_as_those_of_the_programs():
    simulation = Simulation(DESIGN_DAYS_AND_MARCH, ['hourly', 'monthly', 'runperiod'])
    energyplus, readvars = simulation.energyplus(), simulation.readvars()

    # EnergyPlus: in the order of the dates, without the rows of the design day of a day of the run period
    assert len(energyplus) == 24 * 12
    assert energyplus['Date/Time'].is_monotonic_increasing and energyplus['Date/Time'].is_unique
    assert energyplus['Date/Time'].iloc[[0, 24, -1]].tolist() == [' 01/15  01:00:00', ' 03/01  01:00:00',
                                                                 ' 07/15  24:00:00']
    monthly = energyplus[energyplus[f'{RATE}(Monthly)'].notna()]
    # The "month" of the design day of 5 March stays in the row of its last hour, with the hour of the run period
    assert monthly['Date/Time'].tolist() == [' 01/15  24:00:00', ' 03/05  24:00:00', ' 03/10  24:00:00',
                                             ' 07/15  24:00:00']
    assert monthly[f'{RATE}(Monthly)'].tolist() == [1000.0, 2000.0, 100.0, 3000.0]
    assert monthly[f'{RATE}(Hourly)'].tolist() == [1000.0, 100.0, 100.0, 3000.0]

    # ReadVarsESO: one environment after the other
    assert len(readvars) == 24 * 13
    assert readvars['Date/Time'].iloc[[0, 24, 48, 72, -1]].tolist() == [
        ' 07/15  01:00:00', ' 03/05  01:00:00', ' 01/15  01:00:00', ' 03/01  01:00:00', ' 03/10  24:00:00']
    assert Simulation(DESIGN_DAYS_AND_MARCH, ['daily']).readvars()['Date/Time'].iloc[0] == ' 07/15'
    assert Simulation(DESIGN_DAYS_AND_MARCH, ['runperiod']).readvars()['Date/Time'].tolist() == [
        'simdays=1', 'simdays=1', 'simdays=1', 'simdays=10']
    # The run periods of the design days (15 January, 5 March and 15 July), and that which ends on 10 March
    assert Simulation(DESIGN_DAYS_AND_MARCH, ['runperiod']).energyplus()['Date/Time'].tolist() == [
        ' January', ' March', ' March', ' July']
    assert Simulation(DESIGN_DAYS_AND_MARCH, ['monthly', 'runperiod']).readvars()['Date/Time'].tolist() == [
        'July', 'March', 'January', 'March']


# The run period among the design days ----------------------------------------------------------------------------

@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
@pytest.mark.parametrize('eio', [True, False])
@pytest.mark.parametrize('frequency', ALL)
def test_the_rows_of_the_run_period_of_a_file_with_every_frequency(tmp_path, program, eio, frequency):
    path = Simulation(DESIGN_DAYS_AND_MARCH, ALL, timesteps=6).write(tmp_path, program, eio)

    rows = _read(path, frequency)

    table = rows.rows
    expected = {'timestep': 1440, 'hourly': 240, 'daily': 10, 'monthly': 1, 'runperiod': 1}[frequency]
    assert len(table) == expected and rows.timesteps_per_hour == 6 and rows.notes == ()
    # The values of the run period, and its ten days
    assert (table[f'{RATE}({TOKENS[frequency]})'] == 100.0).all()
    assert table[HOURS].sum() == pytest.approx(240.0)
    assert table[HOURS].nunique() == 1
    if frequency in ('timestep', 'hourly', 'daily'):
        assert table['Month/Day'].iloc[[0, -1]].tolist() == ['03/01', '03/10']
        assert table[f'{TEMPERATURE}({TOKENS[frequency]})'].iloc[[0, -1]].tolist() == [0.0, 9.0]
    else:
        assert table[f'{TEMPERATURE}({TOKENS[frequency]})'].tolist() == [4.5]
    # The energy of the rate, whatever the frequency
    energy = aggregate_rows(rows, 'runperiod', rates=[f'{RATE}({TOKENS[frequency]})'])
    assert energy[f'{RATE}({TOKENS[frequency]})'].tolist() == pytest.approx([24000.0])


@pytest.mark.parametrize('program, left_out', [('EnergyPlus', {'hourly': 48, 'monthly': 3, 'runperiod': 3}),
                                               ('ReadVarsESO', {'hourly': 72, 'monthly': 3, 'runperiod': 3})])
def test_the_rows_of_the_sizing_periods_are_counted_and_kept_if_asked(tmp_path, program, left_out):
    path = Simulation(DESIGN_DAYS_AND_MARCH, ['hourly', 'monthly', 'runperiod']).write(tmp_path, program)

    for frequency, rows in left_out.items():
        assert _read(path, frequency).sizing_rows == rows
        everything = _read(path, frequency, only_run_period=False)
        assert everything.sizing_rows == 0
        assert len(everything.rows) == rows + {'hourly': 240, 'monthly': 1, 'runperiod': 1}[frequency]
    # In the file of EnergyPlus the hours of the design day of 5 March are those of the run period, and what is
    # left of it (its month and its run period) is taken as of one day
    everything = _read(path, 'monthly', only_run_period=False).rows
    assert sorted(everything[HOURS].tolist()) == [24.0, 24.0, 24.0, 240.0]


@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
@pytest.mark.parametrize('eio', [True, False])
def test_a_year_with_design_days_on_its_days(tmp_path, program, eio):
    environments = [(DESIGN_DAY, (7, 15), 1, 3000.0), (DESIGN_DAY, (1, 15), 1, 1000.0),
                    (RUN_PERIOD, (1, 1), 365, 100.0)]
    path = Simulation(environments, ['hourly', 'monthly', 'runperiod']).write(tmp_path, program, eio)

    hourly, monthly, run_period = (_read(path, frequency) for frequency in ('hourly', 'monthly', 'runperiod'))

    assert len(hourly.rows) == 8760 and (hourly.rows[f'{RATE}(Hourly)'] == 100.0).all()
    assert monthly.rows['Month'].tolist() == [f'{number:02d}' for number in range(1, 13)]
    assert monthly.rows[HOURS].tolist() == [24.0 * days for days in LENGTHS]
    assert (monthly.rows[f'{RATE}(Monthly)'] == 100.0).all()
    assert run_period.rows[HOURS].tolist() == [8760.0] and run_period.rows[f'{RATE}(RunPeriod)'].tolist() == [100.0]
    # The design days leave their months and run periods in the file of EnergyPlus, and all their rows in the other
    assert (monthly.sizing_rows, run_period.sizing_rows) == (2, 2)
    assert hourly.sizing_rows == (0 if program == 'EnergyPlus' else 48)


@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
@pytest.mark.parametrize('eio', [True, False])
def test_a_run_period_through_the_end_of_the_year(tmp_path, program, eio):
    environments = [(DESIGN_DAY, (7, 15), 1, 3000.0), (RUN_PERIOD, (12, 28), 7, 100.0)]
    path = Simulation(environments, ['hourly', 'daily', 'monthly', 'runperiod']).write(tmp_path, program, eio)

    hourly, daily, monthly, run_period = (_read(path, frequency)
                                          for frequency in ('hourly', 'daily', 'monthly', 'runperiod'))

    # In the order of the run period, although January comes first in the file of EnergyPlus
    assert daily.rows['Month/Day'].tolist() == ['12/28', '12/29', '12/30', '12/31', '01/01', '01/02', '01/03']
    assert daily.rows[f'{TEMPERATURE}(Daily)'].tolist() == [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    assert hourly.rows['Month/Day'].iloc[[0, -1]].tolist() == ['12/28', '01/03'] and len(hourly.rows) == 168
    assert monthly.rows['Month'].tolist() == ['12', '01'] and monthly.rows[HOURS].tolist() == [96.0, 72.0]
    assert run_period.rows[HOURS].tolist() == [168.0]
    assert run_period.rows[f'{TEMPERATURE}(RunPeriod)'].tolist() == [3.0]
    assert all(rows.notes == () for rows in (hourly, daily, monthly, run_period))


@pytest.mark.parametrize('last, hours', [((3, 3), [96, 744, 672, 96]), ((2, 29), [96, 744, 672, 24]),
                                         ((2, 28), [96, 744, 672])])
@pytest.mark.parametrize('with_days', [True, False])
def test_the_29_february_of_a_run_period_that_began_the_year_before(tmp_path, with_days, last, hours):
    """In the files of EnergyPlus (9.4 to 26.2), only the first year of a run period has a February of 29 days: in the
    others, the values of February are in the row of the 28th, and 29 February is counted with March, or as another
    February if it is the last day. The month of February was lost, or it had 29 days and March one day less."""
    days = pd.date_range('2023-12-28', pd.Timestamp(2024, *last))
    ends = list(dict.fromkeys([(12, 31), (1, 31), (2, 28), last]))
    table = pd.DataFrame({'day': [(day.month, day.day) for day in days], f'{TEMPERATURE}(Daily)': range(len(days))})
    table[f'{TEMPERATURE}(Monthly)'] = [float(ends.index(day)) if day in ends else np.nan for day in table['day']]
    table = table.sort_values('day')
    stamps = [f' {month:02d}/{day:02d}  24:00:00' for month, day in table['day']]
    if not with_days:
        table = table[table[f'{TEMPERATURE}(Monthly)'].notna()].drop(columns=f'{TEMPERATURE}(Daily)')
        stamps = [f' {MONTHS[month - 1]}' for month, _ in table['day']]
    path = tmp_path / 'Model[Seville.csv'
    table.drop(columns='day').assign(**{'Date/Time': stamps}).to_csv(path, index=False)
    path.with_suffix('.eio').write_text(f'Environment,A WINTER,{RUN_PERIOD},12/28/2023,{days[-1]:%m/%d/%Y},Thursday,'
                                        f'{len(days)},Use RunPeriod Specified Day\n')

    monthly = _read(path, 'monthly')

    assert monthly.rows[f'{TEMPERATURE}(Monthly)'].tolist() == list(range(len(hours)))
    assert monthly.rows[HOURS].tolist() == hours and monthly.notes == () and monthly.sizing_rows == 0


def test_a_run_period_longer_than_a_year(tmp_path):
    """EnergyPlus writes a row for each date, so the second time that a date is simulated replaces the first one: the
    file has the last 365 days of the run period, from 13 February, and they were taken for the first ones."""
    environments = [(DESIGN_DAY, (7, 15), 1, 3000.0), (RUN_PERIOD, (10, 30), 471, 100.0)]
    path = Simulation(environments, ['daily', 'monthly', 'runperiod']).write(tmp_path, 'EnergyPlus')
    daily, monthly, run_period = (_read(path, frequency) for frequency in ('daily', 'monthly', 'runperiod'))

    assert daily.rows['Month/Day'].iloc[[0, -1]].tolist() == ['02/13', '02/12']
    assert daily.rows[f'{TEMPERATURE}(Daily)'].tolist() == [float(day) for day in range(106, 471)]
    assert monthly.rows['Month'].tolist() == [f'{month:02d}' for month in (*range(2, 13), 1, 2)]
    assert run_period.rows[f'{TEMPERATURE}(RunPeriod)'].tolist() == [235.0]
    assert all(len(rows.notes) == 1 and 'simulate some dates more than once' in rows.notes[0]
               for rows in (daily, monthly, run_period))


@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
@pytest.mark.parametrize('kind', ['User Selected WeatherFile RunPeriod (Design)',
                                  'User Selected WeatherFile Typical/Extreme Period (Design)=SummerExtreme'])
def test_a_sizing_period_with_days_of_the_weather_file(tmp_path, program, kind):
    """The eio files of EnergyPlus (9.4 to 26.1) name so the type of a SizingPeriod:WeatherFileDays and of a
    SizingPeriod:WeatherFileConditionType, which were taken for run periods."""
    environments = [(DESIGN_DAY, (7, 15), 1, 3000.0), (kind, (12, 26), 4, 2000.0), (RUN_PERIOD, (12, 28), 7, 100.0)]
    path = Simulation(environments, ['hourly', 'monthly', 'runperiod']).write(tmp_path, program)
    hours = {'hourly': [1.0] * 168, 'monthly': [96.0, 72.0], 'runperiod': [168.0]}

    for frequency, expected in hours.items():
        rows = _read(path, frequency)
        assert rows.rows[HOURS].tolist() == expected and rows.notes == ()
        assert (rows.rows[f'{RATE}({TOKENS[frequency]})'] == 100.0).all()


@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
def test_a_design_day_on_the_eve_of_the_run_period_needs_the_eio_file(tmp_path, program):
    environments = [(DESIGN_DAY, (2, 28), 1, 3000.0), (RUN_PERIOD, (3, 1), 3, 100.0)]
    simulation = Simulation(environments, ['hourly', 'runperiod'])

    with_eio = _read(simulation.write(tmp_path / 'with', program), 'hourly')
    without = _read(simulation.write(tmp_path / 'without', program, eio=False), 'hourly')

    assert len(with_eio.rows) == 72 and (with_eio.rows[f'{RATE}(Hourly)'] == 100.0).all()
    # Without it, its rows follow those of the design day, which is taken for the first day of the run period
    assert len(without.rows) == 96 and without.sizing_rows == 0


def test_an_eio_file_of_another_simulation_is_not_believed(tmp_path):
    path = Simulation(DESIGN_DAYS_AND_MARCH, ['hourly']).write(tmp_path, 'EnergyPlus', eio=False)
    other = Simulation([(RUN_PERIOD, (1, 1), 365, 100.0)], ['hourly'])
    path.with_suffix('.eio').write_text(other.eio(), encoding='latin-1')

    rows = read_simulation_csv(path, 'hourly')

    # The year of that eio file would take every row for one of the run period
    assert len(rows.rows) == 240 and rows.sizing_rows == 48
    assert len(rows.notes) == 1 and 'eio file does not have the environments of its rows' in rows.notes[0]


def test_only_design_days_is_an_error_unless_they_are_asked_for(tmp_path):
    simulation = Simulation([(DESIGN_DAY, (7, 15), 1, 3000.0), (DESIGN_DAY, (1, 15), 1, 1000.0)], ['hourly'])
    path = simulation.write(tmp_path, 'EnergyPlus')

    with pytest.raises(ValueError, match='are of\\s+sizing periods.*sizing_periods=True'):
        read_simulation_csv(path, 'hourly')
    assert len(read_simulation_csv(path, 'hourly', only_run_period=False).rows) == 48


def test_all_the_environments_of_one_day_without_the_eio_file(tmp_path):
    simulation = Simulation([(DESIGN_DAY, (7, 15), 1, 3000.0), (RUN_PERIOD, (3, 1), 1, 100.0)], ['hourly'])

    readvars = read_simulation_csv(simulation.write(tmp_path / 'r', 'ReadVarsESO', eio=False), 'hourly')
    energyplus = read_simulation_csv(simulation.write(tmp_path / 'e', 'EnergyPlus', eio=False), 'hourly')

    # The last one is taken for the run period, which it is in the file of ReadVarsESO only: the note says so
    assert (readvars.rows[f'{RATE}(Hourly)'] == 100.0).all() and (energyplus.rows[f'{RATE}(Hourly)'] == 3000.0).all()
    assert all('cannot be told from the run period' in rows.notes[0] for rows in (readvars, energyplus))
    with_eio = _read(simulation.write(tmp_path / 'e2', 'EnergyPlus'), 'hourly')
    assert (with_eio.rows[f'{RATE}(Hourly)'] == 100.0).all()


def test_rows_that_are_not_whole_days_are_not_design_days(tmp_path):
    # Some hours of three days that do not follow each other, as in the tables of other tests
    stamps = [' 01/15  01:00:00', ' 01/15  02:00:00', ' 02/15  01:00:00', ' 07/15  13:00:00']
    path = tmp_path / 'Model[Seville.csv'
    pd.DataFrame({'Date/Time': stamps, f'{RATE}(Hourly)': [1.0, 2.0, 3.0, 4.0]}).to_csv(path, index=False)

    rows = _read(path, 'hourly')

    assert rows.rows[f'{RATE}(Hourly)'].tolist() == [1.0, 2.0, 3.0, 4.0] and rows.sizing_rows == 0


# Files without the rows of the hours ------------------------------------------------------------------------------

@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
@pytest.mark.parametrize('eio', [True, False])
def test_a_file_with_the_outputs_of_the_days_only(tmp_path, program, eio):
    environments = [(DESIGN_DAY, (7, 15), 1, 3000.0), (RUN_PERIOD, (1, 15), 65, 100.0)]
    path = Simulation(environments, ['daily']).write(tmp_path, program, eio)

    rows = _read(path, 'daily')

    assert len(rows.rows) == 65 and rows.sizing_rows == 1 and rows.timesteps_per_hour == 1
    assert (rows.rows[HOURS] == 24.0).all() and rows.rows['Date/Time'].iloc[[0, -1]].tolist() == ['01/15', '03/20']
    energy = aggregate_rows(rows, 'monthly', rates=[f'{RATE}(Daily)'])
    assert energy[f'{RATE}(Daily)'].tolist() == pytest.approx([100.0 * 24 * days for days in (17, 28, 20)])
    assert energy['count'].tolist() == [17, 28, 20]


@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
def test_a_file_with_the_outputs_of_the_months_only(tmp_path, program):
    environments = [(DESIGN_DAY, (7, 15), 1, 3000.0), (DESIGN_DAY, (2, 10), 1, 2000.0),
                    (RUN_PERIOD, (1, 15), 65, 100.0)]
    simulation = Simulation(environments, ['monthly', 'runperiod'])

    monthly = _read(simulation.write(tmp_path / 'with', program), 'monthly')
    run_period = _read(simulation.write(tmp_path / 'with', program), 'runperiod')

    # The days of the run period in each month, from the dates of the eio file
    assert monthly.rows['Month'].tolist() == ['01', '02', '03']
    assert monthly.rows[HOURS].tolist() == [24.0 * 17, 24.0 * 28, 24.0 * 20]
    assert (monthly.rows[f'{RATE}(Monthly)'] == 100.0).all() and monthly.notes == ()
    assert run_period.rows[HOURS].tolist() == [24.0 * 65] and run_period.rows[f'{RATE}(RunPeriod)'].tolist() == [100.0]
    # July and February: the design day of 10 February has its own row, before that of the 28th
    assert monthly.sizing_rows == 2 and run_period.sizing_rows == 2

    # Without it: whole months, the design days among them, and a run period of days that are not known
    path = simulation.write(tmp_path / 'without', program, eio=False)
    monthly, run_period = read_simulation_csv(path, 'monthly'), read_simulation_csv(path, 'runperiod')
    assert len(monthly.rows) == 5 and monthly.sizing_rows == 0
    assert set(monthly.rows[HOURS]) <= {24.0 * 31, 24.0 * 28}
    assert 'each month is taken as whole' in monthly.notes[0]
    assert run_period.rows[HOURS].isna().all() and 'cannot be turned into energy' in run_period.notes[-1]
    energy = aggregate_rows(run_period, 'runperiod', rates=[f'{RATE}(RunPeriod)'])
    assert energy[f'{RATE}(RunPeriod)'].isna().all()


@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
@pytest.mark.parametrize('eio', [True, False])
def test_a_file_with_the_outputs_of_the_run_periods_only(tmp_path, program, eio):
    environments = [(DESIGN_DAY, (7, 15), 1, 3000.0), (DESIGN_DAY, (1, 15), 1, 1000.0),
                    (RUN_PERIOD, (1, 1), 365, 100.0)]
    path = Simulation(environments, ['runperiod']).write(tmp_path, program, eio)

    if program == 'EnergyPlus' and not eio:
        # Rows named after a month, which do not say what they are
        rows = read_simulation_csv(path, 'runperiod')
        assert len(rows.rows) == 3 and rows.rows[HOURS].isna().all() and len(rows.notes) == 2
        return
    rows = _read(path, 'runperiod')

    assert rows.rows[f'{RATE}(RunPeriod)'].tolist() == [100.0] and rows.rows[HOURS].tolist() == [8760.0]
    assert rows.sizing_rows == 2 and rows.notes == ()


@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
@pytest.mark.parametrize('frequencies', [['monthly'], ['runperiod'], ['monthly', 'runperiod']])
def test_a_design_day_after_the_run_period_in_its_month_and_a_file_without_days(tmp_path, program, frequencies):
    """A week of July with the design days of the DDY files, of 21 January and 21 July. The files of both programs have
    the months January, July and July, and the run period is the second one in that of EnergyPlus and the last one in
    that of ReadVarsESO, which writes no blank before them: in the first one, the values were those of the design day
    with the hours of the week."""
    from accim.utils.outputs import read_csv_outputs

    environments = [(DESIGN_DAY, (1, 21), 1, 1000.0), (DESIGN_DAY, (7, 21), 1, 3000.0), (RUN_PERIOD, (7, 1), 7, 100.0)]
    simulation = Simulation(environments, frequencies)
    path = simulation.write(tmp_path, program)
    if program == 'EnergyPlus':
        assert simulation.energyplus()['Date/Time'].tolist() == [' January', ' July', ' July']

    outputs = read_csv_outputs(str(path))['data']
    for frequency in frequencies:
        rows = _read(path, frequency)
        assert rows.rows[f'{RATE}({TOKENS[frequency]})'].tolist() == [100.0]
        assert rows.rows[HOURS].tolist() == [168.0] and rows.sizing_rows == 2 and rows.notes == ()
        rate = ('Whole Building', 'Facility Total HVAC Electricity Demand Rate', 'W')
        assert outputs[frequency.capitalize()][rate].tolist() == [100.0]


def test_the_means_of_months_of_different_lengths_are_weighted(tmp_path):
    path = Simulation([(RUN_PERIOD, (1, 1), 59, 100.0)], ['monthly']).write(tmp_path, 'EnergyPlus')
    rows = _read(path, 'monthly')
    assert rows.rows[f'{TEMPERATURE}(Monthly)'].tolist() == [15.0, 44.5]

    table = aggregate_rows(rows, 'runperiod', rates=[f'{RATE}(Monthly)'])

    # That of the 59 days, not that of the two months: (15 + 44.5) / 2 = 29.75
    assert table[f'{TEMPERATURE}(Monthly)'].tolist() == pytest.approx([29.0])
    assert table[f'{RATE}(Monthly)'].tolist() == pytest.approx([100.0 * 24 * 59])


def test_the_means_of_rows_of_the_same_length_are_the_plain_ones(tmp_path):
    path = Simulation([(RUN_PERIOD, (1, 1), 3, 100.0)], ['hourly']).write(tmp_path, 'EnergyPlus')
    rows = _read(path, 'hourly')

    table = aggregate_rows(rows, 'daily', frequency_agg_func='sum')

    column = f'{TEMPERATURE}(Hourly)'
    assert table[column].tolist() == rows.rows.groupby('Month/Day', sort=False)[column].mean().tolist()


# The dates and the eio file ----------------------------------------------------------------------------------------

@pytest.mark.parametrize('frequency, dates', [
    ('hourly', ['1 January 01:00', '1 January 02:00']),
    # The last days of two months, without the eio file: they do not say in which day each one begins
    ('monthly', [' 2017-01-31T24:00:00', ' 2017-02-28T24:00:00'])])
def test_dates_that_are_not_read_are_an_error(tmp_path, frequency, dates):
    path = tmp_path / 'Model[Seville.csv'
    pd.DataFrame({'Date/Time': dates, f'{RATE}({TOKENS[frequency]})': [1.0, 2.0]}).to_csv(path, index=False)

    with pytest.raises(ValueError, match=f"2 rows with values whose dates are not\\s+read, such as '{dates[0]}'.*"
                                         "ISO 8601"):
        read_simulation_csv(path, frequency)


def test_a_date_that_does_not_exist_is_not_read(tmp_path):
    path = tmp_path / 'Model[Seville.csv'
    pd.DataFrame({'Date/Time': [' 13/01  01:00:00'], f'{RATE}(Hourly)': [1.0]}).to_csv(path, index=False)

    with pytest.raises(ValueError, match="dates are not\\s+read"):
        read_simulation_csv(path, 'hourly')


def test_the_environments_of_an_eio_file(tmp_path):
    eio = tmp_path / 'model.eio'
    eio.write_text(
        'Program Version,EnergyPlus, Version 25.1.0\n'
        '! <Environment>,Environment Name,Environment Type, Start Date, End Date, Start DayOfWeek, Duration {#days}\n'
        'Environment,SUMMER DESIGN DAY IN UNTITLED (01-01:31-12) JUL,SizingPeriod:DesignDay,07/15,07/15,'
        'SummerDesignDay,1,N/A,N/A,N/A,N/A,N/A,N/A,Clark and Allen\n'
        'Environment:WarmupDays,  7\n'
        'Environment,UNTITLED (01-01:31-12),WeatherFileRunPeriod,12/28/2017,01/03/2018,Thursday,7,Use RunPeriod '
        'Specified Day,No,No,Yes,Yes,Yes,Clark and Allen\n', encoding='latin-1')

    environments = read_environments(eio)

    assert environments == [
        Environment('SUMMER DESIGN DAY IN UNTITLED (01-01:31-12) JUL', 'SizingPeriod:DesignDay', (7, 15), (7, 15), 1),
        Environment('UNTITLED (01-01:31-12)', 'WeatherFileRunPeriod', (12, 28), (1, 3), 7, 2017)]
    assert [environment.sizing for environment in environments] == [True, False]

    eio.write_text('Environment,A RUN PERIOD,WeatherFileRunPeriod,some day,another one,Monday,3\n')
    assert read_environments(eio) == []


@pytest.mark.parametrize('first, days, leap_day', [
    ('2024-02-10', 400, True), ('2023-02-10', 400, True), ('2023-02-10', 800, True),
    # A weather file without 29 February ('LeapYear Observed' is No in its header)
    ('2024-01-01', 365, False), ('2024-02-10', 400, False)])
def test_the_leap_year_of_a_run_period_is_that_of_the_eio_file(tmp_path, first, days, leap_day):
    """A run period of more than a year has several Februaries, and it begins and ends on the same days whichever of
    them has 29: the last one was taken, and the days between both had the dates of the next ones."""
    dates = pd.date_range(first, periods=days + 1)
    dates = dates[:-1] if leap_day else dates[(dates.month != 2) | (dates.day != 29)]
    eio = tmp_path / 'model.eio'
    eio.write_text(f'Environment,A RUN PERIOD,{RUN_PERIOD},{dates[0]:%m/%d/%Y},{dates[-1]:%m/%d/%Y},Monday,{days}\n')
    (environment,) = read_environments(eio)
    assert len(dates) == days and days_of(environment) == [(day.month, day.day) for day in dates]


# The lines of the eio files of the HVAC sizing simulation of EnergyPlus 25.2: the list of the environments is there
# three times, and the warm-up days of each one after the time that it was simulated. Without the simulation of the
# sizing periods, the list has only the run period, and the warm-up days of the passes come after it.
HEATING, COOLING, YEAR = [
    f'Environment,{name},{kind},{first},{last},Sunday,{days}'
    for name, kind, first, last, days in (('HEATING', DESIGN_DAY, '01/21', '01/21', 1),
                                          ('COOLING', DESIGN_DAY, '07/21', '07/21', 1),
                                          ('THE YEAR', RUN_PERIOD, '01/01/2023', '12/31/2023', 365))]
PASSES = [line.replace(',SizingPeriod', ' HVAC Sizing Pass 1,SizingPeriod') for line in (HEATING, COOLING)]
WARM_UP = ['Environment:Daylight Saving,No,', 'Environment:WarmupDays,  6']
# The data of the design days, which are after the line of each one if the model simulates its sizing periods, and alone
# if it does not: EnergyPlus simulates them all the same
DAY_DATA = [f'Environment:Design Day Misc,{day},1229.0,0.1415,5.7310E-002,1.0' for day in (' 21', '202')]
SPECIAL_DAYS = ''.join(f'Environment:Special Days,{name},Holiday,InputFile,{day},  1'
                       for name, day in (('NEW YEARS DAY', '01/02'), ('CHRISTMAS', '12/25')))


@pytest.mark.parametrize(('lines', 'expected'), [
    ([HEATING, COOLING, YEAR, PASSES[0], *WARM_UP, PASSES[1], *WARM_UP, HEATING, COOLING, YEAR, *PASSES,
      HEATING, *WARM_UP, COOLING, *WARM_UP, YEAR, *WARM_UP, *PASSES],
     ['HEATING HVAC Sizing Pass 1', 'COOLING HVAC Sizing Pass 1', 'HEATING', 'COOLING', 'THE YEAR']),
    # The passes with days of the weather file have no line, nor any data: only their warm-up days
    ([YEAR, *WARM_UP, *WARM_UP, YEAR, YEAR, *WARM_UP], ['HVAC Sizing 0', 'HVAC Sizing 1', 'THE YEAR']),
    ([HEATING, YEAR, HEATING, YEAR], ['HEATING', 'THE YEAR']),
    # EnergyPlus 9.4 and 9.6 do not end the lines of the special days: the first pass is in that of the run period
    ([HEATING, COOLING, YEAR, WARM_UP[0], SPECIAL_DAYS + PASSES[0], *WARM_UP, PASSES[1], *WARM_UP, HEATING, COOLING,
      YEAR, *PASSES, HEATING, *WARM_UP, COOLING, *WARM_UP, YEAR, WARM_UP[0], SPECIAL_DAYS + WARM_UP[1], *PASSES],
     ['HEATING HVAC Sizing Pass 1', 'COOLING HVAC Sizing Pass 1', 'HEATING', 'COOLING', 'THE YEAR']),
    ([HEATING, DAY_DATA[0], *WARM_UP, COOLING, DAY_DATA[1], *WARM_UP, YEAR, *WARM_UP],
     ['HEATING', 'COOLING', 'THE YEAR']),
])
def test_the_environments_of_the_hvac_sizing_simulation(tmp_path, lines, expected):
    """Each environment is given once, in the order in which they were simulated. All the lines of the list were taken
    for environments that were simulated: the design days of the last one seemed to come after the run period, so their
    two days were left out of the table of the year (measured with 25.2: 8,712 rows of 8,760)."""
    eio = tmp_path / 'model.eio'
    eio.write_text('\n'.join(lines) + '\n')
    assert [environment.name for environment in read_environments(eio)] == expected

    hours = pd.date_range('2023-01-01', periods=8760, freq='h')
    pd.DataFrame({'Date/Time': [f' {hour:%m/%d}  {hour.hour + 1:02d}:00:00' for hour in hours],
                  f'{TEMPERATURE}(Hourly)': range(8760)}).to_csv(tmp_path / 'model.csv', index=False)
    rows = read_simulation_csv(tmp_path / 'model.csv', 'hourly').rows
    assert rows[f'{TEMPERATURE}(Hourly)'].tolist() == list(range(8760))


def test_the_design_days_that_the_list_of_the_eio_file_does_not_have(tmp_path):
    """With the HVAC sizing simulation of a model that does not simulate its sizing periods, only the data of the design
    days say that EnergyPlus simulated them, and their rows are in the file: a run period of one day had them in its
    table, and 15 days of April had 17 (with example files of EnergyPlus 25.2)."""
    eio = tmp_path / 'model.eio'
    eio.write_text('\n'.join([YEAR, WARM_UP[0], DAY_DATA[0], WARM_UP[1], DAY_DATA[1], WARM_UP[1],
                              *DAY_DATA, YEAR, *DAY_DATA, YEAR, *WARM_UP]) + '\n')
    environments = read_environments(eio)
    assert [(one.kind, one.start, one.end, one.days) for one in environments] == [
        (DESIGN_DAY, (1, 21), (1, 21), 1), (DESIGN_DAY, (7, 21), (7, 21), 1), (RUN_PERIOD, (1, 1), (12, 31), 365)]
    assert len({environment.name for environment in environments}) == 3

    # The last day of each month, for the design days
    eio.write_text(''.join(f'Environment:Design Day Misc,{day},1.0\n{WARM_UP[1]}\n'
                           for day in (1, 31, 32, 59, 60, 365)))
    assert [environment.start for environment in read_environments(eio)] == [
        (1, 1), (1, 31), (2, 1), (2, 28), (3, 1), (12, 31)]


# The first output alone ----------------------------------------------------------------------------------------------

#: The days of the files: two run periods over the end of a month, and a design day
FILE_DAYS = ('06/29', '06/30', '07/01', '07/30', '07/31', '08/01', '12/21')


def _dates_of(frequency, days, beginning=False):
    """The dates of the values of an output of a simulation of some days, with two timesteps in each hour. The last step
    of the systems in some hours, and in the last one of the second run period and of its first month, has the minute
    before; those of the zones ('Each Call of zones') are the timesteps."""
    if frequency in ('Daily', 'Monthly', 'RunPeriod'):
        last = {'Daily': days, 'Monthly': ('06/30', '07/01', '07/31', '08/01', '12/21'),
                'RunPeriod': ('07/01', '08/01', '12/21')}[frequency]
        return [f' {day}  {"00" if beginning else "24"}:00:00' for day in days if day in last]
    dates = []
    for day in days:
        for hour in range(1, 25):
            early = hour % 5 == 0 or (hour == 24 and day in ('07/31', '08/01'))
            minutes = {'Each Call': (7, 30, 59 if early else 60), 'Hourly': (60,)}.get(frequency, (30, 60))
            if beginning:
                minutes = [minute - 60 // len(minutes) for minute in minutes]
            dates += [f' {day}  {hour - (minute < 60):02d}:{minute % 60:02d}:00' for minute in minutes]
    return dates


def _table_of(*tokens, days=FILE_DAYS, beginning=False):
    """The table of the CSV file of EnergyPlus with an output of each frequency, whose values are 1, 2, 3... (those of
    the second output, 1001, 1002...). An output with an asterisk has a schedule of its own: half of its values (with
    two, a quarter), which EnergyPlus writes one after another from the first row."""
    outputs = {}
    for place, token in enumerate(tokens):
        dates = _dates_of(token.rstrip('*'), days, beginning)
        values = 1000.0 * place + np.arange(1, len(dates) + 1)
        if token.endswith('*'):
            values[len(values) // 2 ** token.count('*'):] = np.nan
        outputs[f'OUTPUT {place} [C]({token.rstrip("*").split(" of ")[0]})'] = pd.Series(values, index=dates)
    return pd.DataFrame(outputs).sort_index().rename_axis('Date/Time').reset_index()


def _write_table(table, path, late):
    """A CSV file without the empty fields at the end of its rows, as those of EnergyPlus: from 9.6 to 26.2, with one
    too many before the value of the first output where it is alone (late); 9.4 and ReadVarsESO, without it."""
    lines = [','.join(table.columns)]
    for date, *values in table.itertuples(index=False):
        fields = ['' if pd.isna(value) else repr(float(value)) for value in values]
        while any(fields) and not fields[-1]:
            fields.pop()
        if late and len(fields) == 1:
            fields.insert(0, '')
        lines.append(','.join([date, *fields]))
    path.write_text('\n'.join(lines) + '\n')
    return path


def _read_table(path, **options):
    """The table of a file, and the warnings of the outputs with a schedule of their own."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        table = read_energyplus_csv(path, **options)
    return table, [str(warning.message) for warning in caught]


@pytest.mark.parametrize('late', [True, False], ids=['9.6 to 26.2', '9.4'])
@pytest.mark.parametrize('tokens', [
    ['Hourly'], ['RunPeriod'], ['TimeStep', 'Hourly'], ['Hourly', 'Daily'], ['Daily', 'Monthly'],
    ['Hourly', 'RunPeriod', 'Monthly'], ['Monthly', 'RunPeriod'],
    ['Hourly', 'TimeStep'], ['Daily', 'Hourly'], ['Monthly', 'Daily'], ['RunPeriod', 'TimeStep', 'Hourly'],
    ['Hourly', 'Hourly'], ['Hourly', 'Hourly', 'Daily'],
    # The steps of the systems, whose dates may not be those in which the hour, the day or the month end
    ['Each Call', 'TimeStep'], ['Each Call', 'Hourly'], ['Each Call', 'Daily'], ['Each Call', 'Monthly'],
    ['Each Call', 'RunPeriod'], ['TimeStep', 'Each Call'], ['Hourly', 'Each Call'], ['Daily', 'Each Call'],
    ['Monthly', 'Each Call'], ['RunPeriod', 'Each Call'], ['Each Call', 'TimeStep', 'Hourly'],
    ['Hourly', 'Each Call', 'Each Call'],
    ['Hourly', 'Each Call', 'Each Call of zones'], ['Hourly', 'Each Call of zones', 'Each Call'],
    # An output with a schedule of its own, which has no value in the last rows
    ['Hourly*'], ['TimeStep*', 'Hourly'], ['Hourly*', 'Daily'], ['Hourly*', 'Monthly'], ['Daily*', 'RunPeriod'],
    ['Hourly*', 'TimeStep'], ['Hourly', 'TimeStep*'], ['Daily*', 'Hourly'], ['Daily', 'Hourly*'], ['Hourly', 'Daily*'],
    ['Monthly', 'Hourly*'], ['Monthly*', 'Hourly'], ['Hourly', 'Monthly*'], ['TimeStep*', 'Daily'],
    ['Hourly*', 'Daily', 'TimeStep'], ['Daily*', 'Monthly', 'Hourly'], ['TimeStep', 'Hourly', 'Each Call*'],
], ids=' '.join)
def test_each_value_of_a_file_of_energyplus_is_of_its_output(tmp_path, tokens, late):
    """In the rows where only the first output has a value, EnergyPlus 9.6 or later writes it in the next column. The
    tables of the files with one output did not have even their dates, and the monthly output of a file with a daily one
    before it had the values of the days (found with the example files of EnergyPlus 25.2). The text of the row is that
    of a value of the second output alone, which the first correction gave to the first one: it went by the names of the
    columns, and EnergyPlus 9.4 writes every value in its column (found by the review of it)."""
    table = _table_of(*tokens)
    path = _write_table(table, tmp_path / 'model.csv', late)

    read, caught = _read_table(path)
    pd.testing.assert_frame_equal(read, table)
    if not late:
        pd.testing.assert_frame_equal(read, pd.read_csv(path))
    assert len(caught) == sum(token.endswith('*') for token in tokens)
    for name in table.columns[1:]:
        expected = table[['Date/Time', name]]
        for usecols in (['Date/Time', name], lambda column: column in ('Date/Time', name)):
            pd.testing.assert_frame_equal(_read_table(path, usecols=usecols)[0], expected)
    pd.testing.assert_frame_equal(_read_table(path, usecols=[0])[0], table[['Date/Time']])


@pytest.mark.parametrize('tokens', [
    ['Hourly', 'Daily'], ['Hourly*', 'Daily'], ['Hourly*', 'Monthly'], ['Daily', 'Hourly*'], ['TimeStep*', 'Hourly'],
    ['Daily*', 'RunPeriod']], ids=' '.join)
@pytest.mark.parametrize('beginning', [False, True], ids=['end', 'beginning'])
@pytest.mark.parametrize('iso', [False, True], ids=['07/30  01:00:00', '2017-07-30T01:00:00'])
def test_the_values_with_the_other_dates_of_energyplus(tmp_path, tokens, beginning, iso):
    """OutputControl:Timestamp: the dates as in ISO 8601, and the beginning of each interval instead of its end."""
    table = _table_of(*tokens, beginning=beginning)
    if iso:
        table['Date/Time'] = [f' 2017-{date[1:3]}-{date[4:6]}T{date[-8:]}' for date in table['Date/Time']]
    path = _write_table(table, tmp_path / 'model.csv', late=True)
    pd.testing.assert_frame_equal(_read_table(path)[0], table)


@pytest.mark.parametrize('tokens', [['Each Call', 'RunPeriod'], ['RunPeriod', 'Each Call'], ['Each Call', 'Monthly'],
                                    ['Monthly', 'Each Call']], ids=' '.join)
def test_the_last_step_of_the_year_of_a_run_period_that_goes_on(tmp_path, tokens):
    """In the order of the dates, 31 December is the last day of a run period that goes on in January: its last step was
    taken for the value of the run period (measured with EnergyPlus 9.6 and 25.2, from 20 December to 10 January)."""
    days = ['01/01', '01/02', '12/30', '12/31']
    last = {'RunPeriod': [' 01/02  24:00:00'], 'Monthly': [' 01/02  24:00:00', ' 12/31  24:00:00']}
    outputs = {}
    for place, token in enumerate(tokens):
        dates = last.get(token) or _dates_of(token, days)
        if token == 'Each Call':  # The last step of the run period is at 23:59, as that of the hours before
            dates = [' 01/02  23:59:00' if date == ' 01/02  24:00:00' else date for date in dates]
        outputs[f'OUTPUT {place} [C]({token})'] = pd.Series(1000.0 * place + np.arange(1, len(dates) + 1), index=dates)
    table = pd.DataFrame(outputs).sort_index().rename_axis('Date/Time').reset_index()
    read, caught = _read_table(_write_table(table, tmp_path / 'model.csv', late=True))
    pd.testing.assert_frame_equal(read, table)
    assert not caught


@pytest.mark.parametrize('date', [' 13/45  12:00:00', 'x', ''], ids=['13/45', 'x', 'none'])
@pytest.mark.parametrize('tokens', [['Each Call', 'Monthly'], ['Hourly', 'Monthly'], ['TimeStep*', 'RunPeriod'],
                                    ['Monthly', 'Monthly']], ids=' '.join)
def test_a_date_that_cannot_be_read_does_not_stop_the_reader(tmp_path, tokens, date):
    table = _table_of(*tokens)
    path = _write_table(table, tmp_path / 'model.csv', late=True)
    text = path.read_text()
    path.write_text(text.replace(' 07/31  24:00:00' if tokens[0] == 'Monthly' else ' 07/01  12:00:00', date))
    assert path.read_text() != text
    read, _ = _read_table(path)
    assert read.iloc[:, 1:].equals(table.iloc[:, 1:])
    assert read['Date/Time'].isna().sum() == 1 if not date else date in read['Date/Time'].tolist()


@pytest.mark.parametrize('late', [True, False], ids=['9.6 to 26.2', '9.4'])
@pytest.mark.parametrize('tokens, fewer', [
    (['Hourly', 'Hourly*'], None), (['Hourly*', 'Hourly'], [0]), (['Hourly', 'Hourly', 'Hourly*'], [2]),
    (['Daily*', 'Daily*', 'Hourly'], [0, 1]), (['Hourly**', 'Hourly*', 'Daily'], [0, 1]), (['Hourly*'], [0]),
    (['TimeStep', 'TimeStep', 'TimeStep*'], [2]), (['TimeStep*'], [0]), (['Each Call*', 'Hourly'], [0]),
    (['Daily*', 'Hourly'], [0]), (['Monthly*', 'Hourly'], [0])])
def test_the_outputs_with_a_schedule_of_their_own_give_a_warning(tmp_path, tokens, fewer, late):
    """EnergyPlus writes their values one after another from the first row, with the dates of others, and does not say
    that they have a schedule. The values that it leaves alone in the other output of that frequency may be of any."""
    table = _table_of(*tokens)
    path = _write_table(table, tmp_path / 'model.csv', late)
    read, caught = _read_table(path)

    names = list(table.columns[1:])
    if fewer is None:  # The values of the first output alone are taken for those of the second one, but in 9.4
        fewer = [0] if late else [1]
        pd.testing.assert_frame_equal(read, pd.read_csv(path))
    else:
        pd.testing.assert_frame_equal(read, table)
    assert len(caught) == 1 and 'The ESO file of the simulation has their dates' in caught[0]
    assert f"({', '.join(repr(names[place]) for place in fewer)})" in caught[0]
    # Those of the other columns do not
    others = ['Date/Time', *(name for place, name in enumerate(names) if place not in fewer)]
    if late and fewer != [0]:
        assert not _read_table(path, usecols=others)[1]


def test_a_schedule_in_the_name_is_of_a_file_of_readvarseso(tmp_path):
    # It writes each value in its row and in its column, and the name of the schedule after the frequency
    table = _table_of('Hourly', 'Daily').rename(columns=lambda name: name.replace('(Hourly)', '(Hourly:ON)'))
    table = table[table['Date/Time'].str.endswith('24:00:00')].reset_index(drop=True)
    table.iloc[1:3, 1] = np.nan  # Two days with the value of the daily output alone, and none with the other one alone
    path = _write_table(table, tmp_path / 'model.csv', late=False)
    read, caught = _read_table(path)
    pd.testing.assert_frame_equal(read, table)
    assert not caught


@pytest.mark.parametrize('tokens', [['Hourly'], ['Daily', 'Monthly'], ['Hourly', 'Daily'], ['Each Call', 'Hourly'],
                                    ['Hourly', 'Each Call'], ['TimeStep', 'Hourly']], ids=' '.join)
def test_the_readers_take_the_values_of_each_output(tmp_path, tokens):
    from accim.utils.outputs import read_csv_outputs

    table = _table_of(*tokens, days=FILE_DAYS[3:-1])
    path = _write_table(table, tmp_path / 'model.csv', late=True)
    frames = read_csv_outputs(path)['data']
    for token, name in zip(tokens, table.columns[1:]):
        values = table[name].dropna().tolist()
        if token != 'Each Call':
            assert _read(path, token.lower()).rows[name].tolist() == values
            assert frames[token.replace('Step', 'step')].iloc[:, 0].dropna().tolist() == values


def test_the_environments_given_are_used_instead_of_the_eio_file(tmp_path):
    simulation = Simulation([(DESIGN_DAY, (2, 28), 1, 3000.0), (RUN_PERIOD, (3, 1), 3, 100.0)], ['hourly'])
    path = simulation.write(tmp_path, 'EnergyPlus', eio=False)

    rows = _read(path, 'hourly', environments=[Environment('Day', DESIGN_DAY, (2, 28), (2, 28), 1),
                                              Environment('Run', RUN_PERIOD, (3, 1), (3, 3), 3)])

    assert len(rows.rows) == 72 and rows.sizing_rows == 24


# The readers of every frequency at once -------------------------------------------------------------------------------

def test_the_rows_of_the_run_periods_of_a_file():
    simulation = Simulation([(DESIGN_DAY, (3, 5), 1, 2000.0), (RUN_PERIOD, (3, 1), 10, 100.0),
                             (RUN_PERIOD, (12, 30), 4, 200.0)], ['hourly', 'monthly', 'runperiod'])
    environments = read_environments_of(simulation)
    table = simulation.energyplus()

    rows = simulation_csv.run_period_rows(table['Date/Time'], environments)
    last = simulation_csv.run_period_rows(table['Date/Time'], environments, last_only=True)

    stamps = table['Date/Time'].to_numpy()
    assert len(rows) == 24 * 14 and rows.attrs['notes'] == ()
    assert stamps[rows.index[[0, 239, 240, -1]]].tolist() == [' 03/01  01:00:00', ' 03/10  24:00:00',
                                                               ' 12/30  01:00:00', ' 01/02  24:00:00']
    # The months and the run periods end in these rows, and not in that of the design day of 5 March
    assert stamps[rows.index[rows['ends_month']]].tolist() == [' 03/10  24:00:00', ' 12/31  24:00:00',
                                                               ' 01/02  24:00:00']
    assert stamps[rows.index[rows['ends_run_period']]].tolist() == [' 03/10  24:00:00', ' 01/02  24:00:00']
    assert stamps[last.index[[0, -1]]].tolist() == [' 12/30  01:00:00', ' 01/02  24:00:00'] and len(last) == 96


@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
@pytest.mark.parametrize('eio', [True, False])
def test_read_csv_outputs_gives_the_run_period_of_both_kinds_of_file(tmp_path, program, eio):
    from accim.utils.outputs import read_csv_outputs

    path = Simulation(DESIGN_DAYS_AND_MARCH, ['hourly', 'monthly', 'runperiod']).write(tmp_path, program, eio)

    data = read_csv_outputs(str(path))['data']

    rate = ('Whole Building', 'Facility Total HVAC Electricity Demand Rate', 'W')
    assert len(data['Hourly']) == 240 and (data['Hourly'][rate] == 100.0).all()
    assert [stamp.strip() for stamp in data['Hourly'].index[[0, -1]]] == ['03/01  01:00:00', '03/10  24:00:00']
    # Not the "month" nor the "run period" that the design day of 5 March leaves in the file of EnergyPlus
    assert data['Monthly'][rate].tolist() == [100.0] and data['Runperiod'][rate].tolist() == [100.0]
    assert len(read_csv_outputs(str(path), only_run_period=False)['data']['Hourly']) == (
        288 if program == 'EnergyPlus' else 312)


# Table -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('eio', [True, False])
def test_table_of_a_file_of_energyplus_with_design_days(tmp_path, monkeypatch, eio):
    model = table_arguments.DESIGNBUILDER
    # A design day of January, two days of March and a design day of July, in the order of their dates: the first
    # value of each output in the first two days, and the second one in the other two
    stamps = [f' {month:02d}/{day:02d}  {hour:02d}:00:00' for month, day in ((1, 15), (3, 1), (3, 2), (7, 15))
              for hour in range(1, 25)]
    columns = table_arguments._columns(model, repeat=48)
    table_arguments._write(tmp_path, stamps, columns)
    if eio:
        simulation = Simulation([(DESIGN_DAY, (7, 15), 1, 0.0), (DESIGN_DAY, (1, 15), 1, 0.0),
                                 (RUN_PERIOD, (3, 1), 2, 0.0)], ['hourly'])
        (tmp_path / table_arguments.CSV_NAME.replace('.csv', '.eio')).write_text(simulation.eio(), encoding='latin-1')

    table = table_arguments._table(tmp_path, monkeypatch, write=False, frequency='runperiod')
    with_them = table_arguments._table(tmp_path, monkeypatch, write=False, frequency='runperiod',
                                       sizing_periods=True)

    assert table.sizing_period_rows == {table_arguments.CSV_NAME: 48} and table.csv_notes == {}
    assert with_them.sizing_period_rows == {}
    energy = [column for column in table.df.columns if 'Building_Total_Cooling Energy Demand' in column][0]
    # Half of the rows of each value are of the two days of the run period
    assert table.df[energy].iloc[0] == pytest.approx(with_them.df[energy].iloc[0] / 2)
    assert table.df[energy].iloc[0] > 0


def test_table_says_what_it_could_not_find_out_about_a_file(tmp_path, monkeypatch):
    model = table_arguments.DESIGNBUILDER
    columns = table_arguments._columns(model, token='Monthly')
    table_arguments._write(tmp_path, [' January', ' February'], columns)

    with pytest.warns(UserWarning, match='could not find out everything.*each month is taken as whole'):
        table = table_arguments._table(tmp_path, monkeypatch, write=False, source_frequency='monthly',
                                       frequency='monthly')

    assert list(table.csv_notes) == [table_arguments.CSV_NAME]


# A simulation ------------------------------------------------------------------------------------------------------

def _eso_values(eso, variable='Site Outdoor Air Drybulb Temperature'):
    """The values of an output of the key Environment at each frequency, for each environment of an ESO file."""
    lines = Path(eso).read_text(encoding='latin-1').splitlines()
    end = lines.index('End of Data Dictionary')
    numbers = {}
    for line in lines[:end]:
        match = re.match(rf'(\d+),\d+,Environment,{variable} \[C\] !(\w+)', line)
        if match:
            numbers[match.group(1)] = match.group(2)
    environments = []
    for line in lines[end + 1:]:
        fields = line.split(',', 2)
        if fields[0] == '1':
            environments.append({token: [] for token in TOKENS.values()})
        elif fields[0] in numbers and environments:
            environments[-1][numbers[fields[0]]].append(float(fields[1]))
    return environments


@pytest.mark.skipif(find_energyplus('25.1', required=False) is None or not SAMPLE_IDF.exists() or not EPW.exists(),
                    reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_the_rows_of_a_simulation_with_design_days_are_those_of_its_run_period(tmp_path, monkeypatch):
    from accim.sim.accis import AddAccis, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'TestModel.idf')
    model = load_idf(str(tmp_path / 'TestModel.idf'))
    run_period = model.idfobjects['RunPeriod'][0]
    # A run period through a design day of the model (15 January), and others out of it
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 1, 13
    run_period.End_Month, run_period.End_Day_of_Month = 2, 2
    model.idfobjects['Timestep'][0].Number_of_Timesteps_per_Hour = 2
    model.idfobjects['SimulationControl'][0].Run_Simulation_for_Sizing_Periods = 'Yes'
    model.save()
    monkeypatch.chdir(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        AddAccis(script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=ALL, keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2],
                 ventilation_control=[0], confirm=True, verbose=False)
    idf = next(tmp_path.glob('TestModel[[]*.idf'))
    name = f'{idf.stem}[Seville_Present'
    program = find_energyplus('25.1') / 'energyplus.exe'
    result = subprocess.run([str(program), '-d', str(tmp_path), '-p', name, '-s', 'C', '-r', '-x', '-w', str(EPW),
                             str(idf)], capture_output=True, text=True, timeout=900)
    assert result.returncode == 0, result.stdout[-2000:]
    csv = tmp_path / f'{name}.csv'

    environments = read_environments(csv.with_suffix('.eio'))
    in_eso = _eso_values(csv.with_suffix('.eso'))
    assert [environment.sizing for environment in environments] == [True, True, True, True, False]
    assert len(in_eso) == 5 and environments[-1].days == 21

    column = 'Environment:Site Outdoor Air Drybulb Temperature [C]'
    for frequency, token in TOKENS.items():
        for with_eio in (True, False):
            rows = _read(csv, frequency, **({} if with_eio else {'environments': []}))
            assert rows.rows[f'{column}({token})'].tolist() == pytest.approx(in_eso[-1][token], abs=1e-9), frequency
            assert rows.rows[HOURS].sum() == pytest.approx(21 * 24), frequency
            assert rows.timesteps_per_hour == 2 and rows.notes == ()
    assert len(_read(csv, 'monthly').rows) == 2 and _read(csv, 'monthly').rows[HOURS].tolist() == [19 * 24, 2 * 24]


@pytest.mark.parametrize('frequency, names, values, days', [
    ('monthly', ['January', 'June', 'July', 'July', 'August', 'August', 'September'], [9, 1, 9, 2, 3, 9, 9],
     [(1, 3), (2, 31), (3, 10)]),
    ('runperiod', ['January', 'July', 'August', 'August', 'September'], [9, 9, 6, 9, 9], [(6, 44)])])
def test_the_months_of_the_design_days_in_a_file_with_longer_outputs_only(tmp_path, frequency, names, values, days):
    """EnergyPlus 25.1 writes a row for each month of each environment (or for each environment, with the outputs of the
    run periods only), in the order of the days in which they end, and only names their months: ' July' is the design
    day of 15 July, and the next ' July' the month of the run period."""
    column = f'Electricity:Facility [J]({frequency.capitalize()})'
    pd.DataFrame({'Date/Time': [f' {name}' for name in names], column: values}).to_csv(
        tmp_path / 'eplusout.csv', index=False)
    (tmp_path / 'eplusout.eio').write_text(''.join(
        f' Environment,DAY,SizingPeriod:DesignDay,{day},{day},SummerDesignDay,1\n'
        for day in ('07/15', '08/15', '09/15', '01/15'))
        + ' Environment,SEVILLE,WeatherFileRunPeriod,06/28/2023,08/10/2023,Wednesday,44,Use RunPeriod Specified Day\n')
    simulation = simulation_csv.read_simulation_csv(tmp_path / 'eplusout.csv', frequency)
    assert list(zip(simulation.rows[column], simulation.rows[simulation_csv.HOURS] / 24)) == days
    assert simulation.sizing_rows == 4 and not simulation.notes
