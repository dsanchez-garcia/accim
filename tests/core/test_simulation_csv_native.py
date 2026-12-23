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
from accim.data.postprocessing.simulation_csv import (HOURS, Environment, aggregate_rows, read_environments,
                                                      read_simulation_csv)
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
        environment replace those of the ones before it; or, without timestep, hourly or daily outputs, a row for
        each month."""
        timed = self._timed()
        rows = {}
        for _, key, frequency, rate, temperature in self._records():
            key = key if timed else (key[0],)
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
    assert Simulation(DESIGN_DAYS_AND_MARCH, ['runperiod']).energyplus()['Date/Time'].tolist() == [
        ' January', ' March', ' July']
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
    # July, and February in the file of ReadVarsESO (in that of EnergyPlus it has the values of the run period)
    assert monthly.sizing_rows == (1 if program == 'EnergyPlus' else 2)

    # Without it: whole months, the design days among them, and a run period of days that are not known
    path = simulation.write(tmp_path / 'without', program, eio=False)
    monthly, run_period = read_simulation_csv(path, 'monthly'), read_simulation_csv(path, 'runperiod')
    assert len(monthly.rows) == (4 if program == 'EnergyPlus' else 5) and monthly.sizing_rows == 0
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

def test_dates_that_are_not_read_are_an_error(tmp_path):
    path = tmp_path / 'Model[Seville.csv'
    pd.DataFrame({'Date/Time': ['2017-01-01T01:00:00', '2017-01-01T02:00:00'],
                  f'{RATE}(Hourly)': [1.0, 2.0]}).to_csv(path, index=False)

    with pytest.raises(ValueError, match="2 rows with values whose dates are not\\s+read, such as "
                                         "'2017-01-01T01:00:00'.*ISO 8601"):
        read_simulation_csv(path, 'hourly')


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
        Environment('UNTITLED (01-01:31-12)', 'WeatherFileRunPeriod', (12, 28), (1, 3), 7)]
    assert [environment.sizing for environment in environments] == [True, False]

    eio.write_text('Environment,A RUN PERIOD,WeatherFileRunPeriod,some day,another one,Monday,3\n')
    assert read_environments(eio) == []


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
