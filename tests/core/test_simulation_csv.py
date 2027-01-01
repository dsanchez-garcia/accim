"""Tests for accim.data.postprocessing.simulation_csv: the CSV files of the simulations, their names, and their rows
at one frequency, with which Table reads them.

Before, Table took the rows of a CSV file as they were: the rows of the design days of the models that simulate
their sizing periods were part of its totals; a file with outputs at several frequencies gave rows without values;
the outputs in W were added up as if every row lasted one hour, so the energy of a file with outputs at each
timestep was as many times too high as timesteps an hour has; and the air changes per hour and the values of the
schedules were added up over time. The CSV files here have the names and dates that EnergyPlus writes, and
made-up values.
"""
import warnings

import pandas as pd
import pytest

from accim.data.postprocessing import simulation_csv
from accim.data.postprocessing.simulation_csv import (
    HOURS, aggregate_rows, check_frequencies, column_frequency, column_units, find_csv_files, name_fields,
    read_columns, read_simulation_csv, split_epw_name, split_units)

TEMPERATURE = 'BLOCK1:ZONE1:Zone Operative Temperature [C]'
COOLING = 'BLOCK1:ZONE1 VRF INDOOR UNIT DX COOLING COIL:Cooling Coil Total Cooling Rate [W]'
ELECTRICITY = 'VRF OUTDOOR UNIT_BLOCK1:ZONE1:VRF Heat Pump Cooling Electricity Energy [J]'
COMFORT_HOURS = 'EMS:Comfortable Hours_No Applicability_BLOCK1_ZONE1 [H]'
AIR_CHANGES = 'BLOCK1:ZONE1:AFN Zone Infiltration Air Change Rate [ach]'
SCHEDULE = 'AHST_SCH_BLOCK1_ZONE1:Schedule Value []'
FLOOR_AREA = 'EMS:Zone Floor Area_BLOCK1_ZONE1 [m2]'
OUTPUTS = [TEMPERATURE, COOLING, ELECTRICITY, COMFORT_HOURS, AIR_CHANGES, SCHEDULE, FLOOR_AREA]
NAME = 'Model[CS_INT EN16798[CA_3[CM_3[HM_0[VC_X[VO_X[MT_X[MW_X[AT_0.1[NS_X[Seville.csv'


def _stamps(days, timesteps_per_hour=1):
    """The dates of the rows of the timesteps (or hours) of some days, as EnergyPlus writes them: each row has the
    end of its timestep, so the last one of a day is 24:00."""
    stamps = []
    for month, day in days:
        for step in range(1, 24 * timesteps_per_hour + 1):
            minutes = step * 60 // timesteps_per_hour
            stamps.append(f' {month:02d}/{day:02d}  {minutes // 60:02d}:{minutes % 60:02d}:00')
    return stamps


def _write(path, stamps, columns):
    """Write a CSV file as EnergyPlus does: the dates and the columns, whose missing values are empty."""
    table = pd.DataFrame({'Date/Time': stamps, **columns})
    table.to_csv(path, index=False)
    return path


def _hourly_file(tmp_path, days=((1, 1), (1, 2)), name=NAME):
    stamps = _stamps(days)
    rows = len(stamps)
    return _write(tmp_path / name, stamps, {
        f'{TEMPERATURE}(Hourly)': [20.0 + (n % 24) for n in range(rows)],
        f'{COOLING}(Hourly)': [100.0] * rows,
        f'{ELECTRICITY}(Hourly)': [3600.0] * rows,
        f'{COMFORT_HOURS}(Hourly)': [1.0] * rows,
        f'{AIR_CHANGES}(Hourly)': [0.5] * rows,
        f'{SCHEDULE}(Hourly)': [21.0] * rows,
        f'{FLOOR_AREA}(Hourly)': [30.0] * rows,
    })


def _file_with_four_frequencies(tmp_path, days=((7, 15), (7, 16)), timesteps_per_hour=2, name=NAME):
    """Two days with outputs at each timestep, hour and day, and of the run period: the longer ones have their
    values in the last row of each of their periods."""
    stamps = _stamps(days, timesteps_per_hour)
    rows = len(stamps)
    ends_hour = [(n + 1) % timesteps_per_hour == 0 for n in range(rows)]
    ends_day = [(n + 1) % (24 * timesteps_per_hour) == 0 for n in range(rows)]
    ends_run = [n == rows - 1 for n in range(rows)]

    def at(ends, value):
        return [value if end else None for end in ends]

    columns = {}
    for token, ends in (('TimeStep', [True] * rows), ('Hourly', ends_hour), ('Daily', ends_day),
                        ('RunPeriod', ends_run)):
        columns[f'{TEMPERATURE}({token})'] = at(ends, 24.0)
        columns[f'{COOLING}({token})'] = at(ends, 100.0)
        columns[f'{COMFORT_HOURS}({token})'] = at(ends, {'TimeStep': 1 / timesteps_per_hour, 'Hourly': 1.0,
                                                         'Daily': 24.0, 'RunPeriod': 24.0 * len(days)}[token])
    return _write(tmp_path / name, stamps, columns)


# The files and their names ---------------------------------------------------------------------------------------

def test_the_csv_files_of_a_folder_without_those_that_are_not_of_simulations(tmp_path):
    for name in (NAME, 'Other[Seville.csv', 'ModelTable.csv', 'ModelMeter.csv', 'ModelZsz.csv',
                 # Those of the models with air loops, illuminance maps or screens
                 'Model[SevilleSsz.csv', 'Model[SevilleSpsz.csv', 'Model[SevilleMap.csv', 'Model[SevilleScreen.csv',
                 'all[srcfreq-hourly[freq-hourly[frequency_agg_func-sum[standard_outputs-True[CSVconcatenated.csv',
                 'notes.txt'):
        (tmp_path / name).write_text('')

    files = find_csv_files(path=tmp_path)

    assert files == [str(tmp_path / NAME), str(tmp_path / 'Other[Seville.csv')]
    # The files asked for, in their order, also with their paths
    assert find_csv_files(['Other[Seville.csv', NAME], tmp_path) == [str(tmp_path / 'Other[Seville.csv'),
                                                                     str(tmp_path / NAME)]
    assert find_csv_files([tmp_path / NAME]) == [str(tmp_path / NAME)]


def test_a_file_that_is_given_twice_is_once_in_the_files(tmp_path, monkeypatch):
    # Its rows were read twice
    for name in (NAME, 'Other[Seville.csv'):
        (tmp_path / name).write_text('')
    monkeypatch.chdir(tmp_path)
    given = ['Other[Seville.csv', NAME, tmp_path / 'Other[Seville.csv', NAME]
    assert find_csv_files(given) == ['Other[Seville.csv', NAME]


def test_a_missing_file_and_a_folder_without_files_are_errors(tmp_path):
    with pytest.raises(FileNotFoundError, match=r"The CSV files \[.*missing\.csv'\] of datasets do not exist"):
        find_csv_files(['missing.csv'], tmp_path)
    with pytest.raises(ValueError, match='There are no CSV files of simulations to read'):
        find_csv_files(path=tmp_path)
    (tmp_path / 'ModelTable.csv').write_text('')
    with pytest.raises(ValueError, match='among those of datasets'):
        find_csv_files(['ModelTable.csv'], tmp_path)


def test_the_fields_of_the_names_of_the_simulations():
    assert name_fields(NAME) == ['Model', 'CS_INT EN16798', 'CA_3', 'CM_3', 'HM_0', 'VC_X', 'VO_X', 'MT_X', 'MW_X',
                                 'AT_0.1', 'NS_X', 'Seville.csv']
    # The simulations of other IDFs, such as those with the setpoints based on the PMV
    assert name_fields('TestModel_aPMV[Seville.csv') == ['TestModel_aPMV', 'CS_X', 'CA_X', 'CM_X', 'HM_X', 'VC_X',
                                                        'VO_X', 'MT_X', 'MW_X', 'AT_X', 'NS_X', 'Seville.csv']
    with pytest.raises(ValueError, match="'results.csv' is not that of a simulation of run_ep"):
        name_fields('results.csv')


@pytest.mark.parametrize('name, country, city, scenario_year, scenario, year', [
    ('Spain_Seville_Present', 'Spain', 'Seville', 'Present', 'Present', 'Present'),
    ('Spain_Seville_RCP85-2100', 'Spain', 'Seville', 'RCP85-2100', 'RCP85', '2100'),
    ('United-Kingdom_Aberdeen_RCP26-2050', 'United-Kingdom', 'Aberdeen', 'RCP26-2050', 'RCP26', '2050'),
    # The scenario and the year as two parts, without the country
    ('Seville_ssp245_2050', '', 'Seville', 'ssp245-2050', 'ssp245', '2050'),
    ('Spain_Seville_ssp585_2080', 'Spain', 'Seville', 'ssp585-2080', 'ssp585', '2080'),
    ('Seville_Present', '', 'Seville', 'Present', 'Present', 'Present'),
    # The future files that morph_epws makes from a file of the present
    ('Spain_Seville_Present_ssp245_2050', 'Spain', 'Seville', 'ssp245-2050', 'ssp245', '2050'),
    ('Spain_Seville_Present_RCP85-2100', 'Spain', 'Seville', 'RCP85-2100', 'RCP85', '2100'),
    ('Seville_Present_ssp585_2080', '', 'Seville', 'ssp585-2080', 'ssp585', '2080'),
    ('Seville', '', 'Seville', 'Present', 'Present', 'Present'),
    # A city of several parts
    ('Spain_Jerez_de_la_Frontera_RCP45-2050', 'Spain', 'Jerez_de_la_Frontera', 'RCP45-2050', 'RCP45', '2050'),
    # Three parts whose last one is not a known scenario: it is taken as the scenario, as before
    ('Japan_Asahikawa_Sample', 'Japan', 'Asahikawa', 'Sample', 'Sample', 'Present'),
])
def test_the_parts_of_the_names_of_the_epw_files(name, country, city, scenario_year, scenario, year):
    assert split_epw_name(name) == {'EPW_Country_name': country, 'EPW_City_or_subcountry': city,
                                    'EPW_Scenario-Year': scenario_year, 'EPW_Scenario': scenario, 'EPW_Year': year}


def test_the_frequency_and_the_units_of_a_column():
    assert column_frequency(f'{TEMPERATURE}(Hourly)') == 'hourly'
    assert column_frequency(f'{TEMPERATURE}(TimeStep) ') == 'timestep'
    # An output with a schedule of its own
    assert column_frequency(f'{TEMPERATURE}(Hourly:ON)') == 'hourly'
    assert column_frequency('Date/Time') is None
    assert column_units(f'{TEMPERATURE}(Hourly)') == 'C'
    assert column_units(f'{SCHEDULE}(RunPeriod)') == ''
    assert column_units('Date/Time') is None
    assert column_units('OFFICE [A:Zone Mean Air Temperature [C](Hourly)') == 'C'
    # A zone may have other brackets in its name
    assert split_units('OFFICE [A]:Zone Mean Air Temperature [C](Hourly)') == ('OFFICE [A]:Zone Mean Air Temperature',
                                                                               ' [C](Hourly)')
    assert split_units('EMS:APMV_BLOCK1:[W] [](HOURLY)') == ('EMS:APMV_BLOCK1:[W]', ' [](HOURLY)')
    assert split_units('BLOCK1:OFFICE [A]_aPMV') == ('BLOCK1:OFFICE [A]_aPMV', '')


def test_the_frequency_of_the_table_cannot_be_shorter_than_that_of_the_outputs():
    check_frequencies('timestep', 'runperiod')
    check_frequencies('daily', 'daily')
    with pytest.raises(ValueError, match="frequency='hourly' is shorter than source_frequency='daily'.*"
                                         r"\['daily', 'monthly', 'runperiod'\]"):
        check_frequencies('daily', 'hourly')
    with pytest.raises(ValueError, match=r"source_frequency='weekly' is not valid.*'timestep', 'hourly'"):
        check_frequencies('weekly', 'monthly')
    with pytest.raises(ValueError, match="frequency=None is not valid"):
        check_frequencies('hourly', None)


# The rows --------------------------------------------------------------------------------------------------------

def test_the_rows_of_an_hourly_file(tmp_path):
    simulation = read_simulation_csv(_hourly_file(tmp_path), 'hourly')

    rows = simulation.rows
    assert list(rows.columns) == ['Date/Time', 'Month/Day', 'Month', 'Day', 'Hour', 'Minute', 'Second',
                                  *[f'{output}(Hourly)' for output in OUTPUTS], HOURS]
    assert len(rows) == 48
    assert rows.iloc[0][['Date/Time', 'Month/Day', 'Month', 'Day', 'Hour', 'Minute', 'Second']].tolist() == \
        [' 01/01  01:00:00', '01/01', '01', '01', '01', '00', '00']
    assert rows.iloc[-1][['Month/Day', 'Hour']].tolist() == ['01/02', '24']
    assert rows[HOURS].tolist() == [1.0] * 48
    assert (simulation.frequency, simulation.timesteps_per_hour, simulation.sizing_rows) == ('hourly', 1, 0)


@pytest.mark.parametrize('frequency, rows, hours, first_date', [
    ('timestep', 96, 0.5, ' 07/15  00:30:00'),
    ('hourly', 48, 1.0, ' 07/15  01:00:00'),
    ('daily', 2, 24.0, '07/15'),
    ('runperiod', 1, 48.0, ' 07/16  24:00:00'),
])
def test_each_frequency_of_a_file_with_several(tmp_path, frequency, rows, hours, first_date):
    simulation = read_simulation_csv(_file_with_four_frequencies(tmp_path), frequency)

    table = simulation.rows
    # Only the outputs of the frequency, and only the rows that have them
    assert [column for column in table.columns if '[' in column] == [
        f'{output}({simulation_csv.FREQUENCY_TOKENS[frequency]})' for output in (TEMPERATURE, COOLING, COMFORT_HOURS)]
    assert len(table) == rows
    assert not table.isna().any().any()
    assert table[HOURS].tolist() == pytest.approx([hours] * rows)
    assert table['Date/Time'].iloc[0] == first_date
    assert simulation.timesteps_per_hour == 2
    if frequency == 'daily':
        assert table[['Month/Day', 'Month', 'Day']].values.tolist() == [['07/15', '07', '15'], ['07/16', '07', '16']]


def test_the_rows_of_the_design_days_are_left_out(tmp_path):
    # A summer and a winter design day, and then two days of the run period
    path = _hourly_file(tmp_path, days=((7, 21), (1, 21), (1, 1), (1, 2)))

    simulation = read_simulation_csv(path, 'hourly')

    assert len(simulation.rows) == 48
    assert simulation.sizing_rows == 48
    assert sorted(set(simulation.rows['Month/Day'])) == ['01/01', '01/02']
    # Every row, when asked
    everything = read_simulation_csv(path, 'hourly', only_run_period=False)
    assert (len(everything.rows), everything.sizing_rows) == (96, 0)


def test_run_periods_are_kept(tmp_path):
    # Two run periods of two days each, of January and of July: neither lasts one day
    path = _hourly_file(tmp_path, days=((1, 1), (1, 2), (7, 1), (7, 2)))

    simulation = read_simulation_csv(path, 'hourly')

    assert (len(simulation.rows), simulation.sizing_rows) == (96, 0)
    # The last environment is kept although it lasts one day
    assert len(read_simulation_csv(_hourly_file(tmp_path, days=((7, 21), (1, 1))), 'hourly').rows) == 24


@pytest.mark.parametrize('first_type, kept', [('SizingPeriod:DesignDay', 24), ('WeatherFileRunPeriod', 48)])
def test_the_eio_file_says_which_environments_are_sizing_periods(tmp_path, first_type, kept):
    # Two environments of one day: whether the first one is a design day or a run period is in the eio file
    path = _hourly_file(tmp_path, days=((7, 21), (1, 1)))
    (tmp_path / NAME.replace('.csv', '.eio')).write_text(
        '! <Environment>,Environment Name,Environment Type, Start Date, End Date\n'
        f'Environment,FIRST,{first_type},07/21,07/21,SummerDesignDay,1\n'
        'Environment:Daylight Saving,No,SizingPeriod:DesignDay\n'
        ' Environment,RUN PERIOD 1,WeatherFileRunPeriod,01/01/2002,01/01/2002,Tuesday,1\n', encoding='latin-1')

    assert len(read_simulation_csv(path, 'hourly').rows) == kept


def test_files_with_the_outputs_of_the_days_of_the_months_and_of_the_run_period(tmp_path):
    daily = _write(tmp_path / 'daily.csv', ['07/21', '01/01', '01/02', '01/03'],
                   {f'{COOLING}(Daily)': [9.0, 1.0, 2.0, 3.0]})
    monthly = _write(tmp_path / 'monthly.csv', ['January', 'February', 'March'],
                     {f'{COOLING}(Monthly)': [1.0, 2.0, 3.0]})
    run_period = _write(tmp_path / 'runperiod.csv', ['simdays=1', 'simdays=1', 'simdays=365'],
                        {f'{COOLING}(RunPeriod)': [9.0, 9.0, 5.0]})

    days = read_simulation_csv(daily, 'daily').rows
    # The design day (one day, not the last environment) is left out
    assert days[['Date/Time', 'Month', 'Day', f'{COOLING}(Daily)', HOURS]].values.tolist() == [
        ['01/01', '01', '01', 1.0, 24.0], ['01/02', '01', '02', 2.0, 24.0], ['01/03', '01', '03', 3.0, 24.0]]
    months = read_simulation_csv(monthly, 'monthly').rows
    # The number of each month, and its hours (those of whole months, February with 28 days)
    assert months[['Date/Time', 'Month', HOURS]].values.tolist() == [
        ['January', '01', 744.0], ['February', '02', 672.0], ['March', '03', 744.0]]
    whole = read_simulation_csv(run_period, 'runperiod').rows
    assert whole[[f'{COOLING}(RunPeriod)', HOURS]].values.tolist() == [[5.0, 8760.0]]


def test_a_file_without_the_outputs_asked_for_says_which_it_has(tmp_path):
    path = _hourly_file(tmp_path)

    with pytest.raises(ValueError, match=r"has no outputs at the frequency 'daily' \(source_frequency\); it has "
                                         r"outputs at: \['hourly'\]"):
        read_simulation_csv(path, 'daily')
    (tmp_path / 'other.csv').write_text('a,b\n1,2\n')
    with pytest.raises(ValueError, match="has no column 'Date/Time'"):
        read_simulation_csv(tmp_path / 'other.csv', 'hourly')
    with pytest.raises(ValueError, match="source_frequency='yearly' is not valid"):
        read_simulation_csv(path, 'yearly')


# The columns -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('others', [0, 60], ids=['few columns', 'many columns'])
def test_only_the_outputs_wanted_are_read(tmp_path, monkeypatch, others):
    path = _file_with_four_frequencies(tmp_path)
    table = pd.read_csv(path)
    for n in range(others):
        table[f'EMS:Other_{n} [](Hourly)'] = table[f'{COOLING}(Hourly)']
    table.to_csv(path, index=False)
    offered = []

    def wanted(columns):
        offered.extend(columns)
        return [column for column in columns if column.startswith(TEMPERATURE)] + ['Not in the file']

    read = []
    read_csv = pd.read_csv
    monkeypatch.setattr(pd, 'read_csv', lambda *args, **kwargs: read.append(kwargs) or read_csv(*args, **kwargs))
    chosen = read_columns(path, 'hourly', wanted)

    # Those of the frequency are offered, and the dates of every row are read
    assert offered[:3] == [f'{output}(Hourly)' for output in (TEMPERATURE, COOLING, COMFORT_HOURS)]
    assert len(offered) == 3 + others
    assert list(chosen.columns) == ['Date/Time', f'{TEMPERATURE}(Hourly)'] and len(chosen) == 96
    # A few of the columns of a wide file are read alone, and once (the names are read before, without any row)
    assert [arguments['usecols'] for arguments in read if arguments.get('nrows') != 0] == [[0, 4]]
    # The rows are those of the whole file
    whole = read_simulation_csv(path, 'hourly', table=read_csv(path))
    rows = read_simulation_csv(path, 'hourly', table=chosen)
    pd.testing.assert_frame_equal(rows.rows, whole.rows[list(rows.rows.columns)])
    assert rows.timesteps_per_hour == whole.timesteps_per_hour == 2


def test_all_the_columns_are_read_when_most_are_wanted(tmp_path):
    path = _hourly_file(tmp_path)

    pd.testing.assert_frame_equal(read_columns(path, 'hourly'), pd.read_csv(path))
    some = read_columns(path, 'hourly', lambda columns: columns[:4])
    assert list(some.columns) == ['Date/Time', *[f'{output}(Hourly)' for output in OUTPUTS[:4]]]


def test_the_rows_of_an_output_with_a_schedule_of_its_own_are_all_kept(tmp_path):
    # An output reported only from 08:00 to 18:00: the rows of the other hours have no value of it
    path = _hourly_file(tmp_path, days=((1, 1),))
    table = pd.read_csv(path)
    column = f'{AIR_CHANGES}(Hourly:OFFICE HOURS)'
    table[column] = [0.5 if 8 < hour <= 18 else None for hour in range(1, 25)]
    table.to_csv(path, index=False)

    chosen = read_columns(path, 'hourly', lambda columns: [column])

    assert list(chosen.columns) == ['Date/Time', f'{TEMPERATURE}(Hourly)', column]
    rows = read_simulation_csv(path, 'hourly', table=chosen).rows
    assert len(rows) == 24 and rows[column].notna().sum() == 10


def test_the_names_of_the_columns_with_blanks_around_them(tmp_path):
    # EnergyPlus writes a blank after the last name of some files
    (tmp_path / NAME).write_text(f'Date/Time,{TEMPERATURE}(Hourly),{COOLING}(Hourly) \n'
                                 ' 01/01  01:00:00,20,100\n', encoding='utf-8')

    table = read_columns(tmp_path / NAME, 'hourly', lambda columns: [f'{COOLING}(Hourly)'])

    assert table.values.tolist() == [[' 01/01  01:00:00', 100]]


# The aggregation -------------------------------------------------------------------------------------------------

def _aggregated(simulation, frequency, **kwargs):
    token = simulation_csv.FREQUENCY_TOKENS[simulation.frequency]
    arguments = dict(averaged=['Zone Operative Temperature'], constant=[f'{FLOOR_AREA}({token})'],
                     rates=[f'{COOLING}({token})'])
    arguments.update(kwargs)
    return aggregate_rows(simulation, frequency, **arguments)


def test_hourly_rows_at_their_own_frequency_are_not_aggregated(tmp_path):
    simulation = read_simulation_csv(_hourly_file(tmp_path), 'hourly')

    table = _aggregated(simulation, 'hourly')

    assert len(table) == 48 and table['count'].tolist() == [1] * 48
    assert HOURS not in table.columns
    # The rates in W are the energy of each hour in Wh
    assert table[f'{COOLING}(Hourly)'].tolist() == [100.0] * 48


@pytest.mark.parametrize('frequency, rows, count', [('daily', 2, 24), ('monthly', 1, 48), ('runperiod', 1, 48)])
def test_hourly_rows_aggregated_to_longer_frequencies(tmp_path, frequency, rows, count):
    simulation = read_simulation_csv(_hourly_file(tmp_path), 'hourly')

    table = _aggregated(simulation, frequency)

    assert len(table) == rows and table['count'].tolist() == [count] * rows
    # The energy and the hours are added up; the temperature, the air changes and the schedule are averaged; the
    # floor area keeps its value
    assert table[f'{COOLING}(Hourly)'].tolist() == [100.0 * count] * rows
    assert table[f'{ELECTRICITY}(Hourly)'].tolist() == [3600.0 * count] * rows
    assert table[f'{COMFORT_HOURS}(Hourly)'].tolist() == [float(count)] * rows
    assert table[f'{TEMPERATURE}(Hourly)'].tolist() == pytest.approx([31.5] * rows)
    assert table[f'{AIR_CHANGES}(Hourly)'].tolist() == pytest.approx([0.5] * rows)
    assert table[f'{SCHEDULE}(Hourly)'].tolist() == pytest.approx([21.0] * rows)
    assert table[f'{FLOOR_AREA}(Hourly)'].tolist() == [30.0] * rows
    # The date of each period is that of its first row
    assert table['Date/Time'].iloc[0] == ' 01/01  01:00:00'
    if frequency == 'daily':
        assert table[['Month', 'Day']].values.tolist() == [['01', '01'], ['01', '02']]


@pytest.mark.parametrize('frequency, hours', [('hourly', [1.0] * 72), ('daily', [24.0] * 3), ('monthly', [48.0, 24.0]),
                                              ('runperiod', [72.0])])
def test_the_hours_of_the_rows_of_each_period(tmp_path, frequency, hours):
    simulation = read_simulation_csv(_hourly_file(tmp_path, days=((1, 30), (1, 31), (2, 1))), 'hourly')

    table = _aggregated(simulation, frequency, keep_hours=True)

    assert table.pop(HOURS).tolist() == hours
    # The rest of the table is the same without them
    pd.testing.assert_frame_equal(table, _aggregated(simulation, frequency))
    # Those of a period are not known if those of one of its rows are not
    simulation.rows.loc[5, HOURS] = float('nan')
    assert _aggregated(simulation, frequency, keep_hours=True)[HOURS].isna().sum() == (1 if frequency == 'hourly' else
                                                                                      len(hours))


@pytest.mark.parametrize('frequency, energy', [('daily', [None, 1200.0, 2400.0]), ('monthly', [1200.0, 2400.0]),
                                              ('runperiod', [3600.0])])
def test_a_period_without_values_of_an_output_has_no_sum(tmp_path, frequency, energy):
    # The output has no value in the first day, nor in half of the second one: the sum of no values was 0
    path = _hourly_file(tmp_path, days=((1, 30), (1, 31), (2, 1)))
    raw = pd.read_csv(path)
    raw.loc[:35, f'{COOLING}(Hourly)'] = float('nan')
    raw[f'{ELECTRICITY}(Hourly)'] = float('nan')
    raw.to_csv(path, index=False)

    table = _aggregated(read_simulation_csv(path, 'hourly'), frequency)

    assert table[f'{COOLING}(Hourly)'].tolist() == pytest.approx(
        [float('nan') if value is None else value for value in energy], nan_ok=True)
    assert table[f'{ELECTRICITY}(Hourly)'].isna().all()
    assert table[f'{COMFORT_HOURS}(Hourly)'].sum() == 72 and table['count'].sum() == 72


@pytest.mark.parametrize('frequency', ['daily', 'monthly'])
def test_a_file_of_hundreds_of_outputs_is_aggregated_without_warnings(tmp_path, frequency):
    """pandas 3 gave a PerformanceWarning in each file of more than 100 outputs."""
    stamps = _stamps([(1, 1), (1, 2)])
    path = _write(tmp_path / NAME, stamps, {
        f'ZONE {number}:Zone Mean Air Temperature [C](Hourly)': [20.0 + number] * 48 for number in range(150)})
    with warnings.catch_warnings():
        warnings.simplefilter('error', pd.errors.PerformanceWarning)
        table = aggregate_rows(read_simulation_csv(path, 'hourly'), frequency, 'sum')
    assert len(table) == {'daily': 2, 'monthly': 1}[frequency]
    assert table['ZONE 149:Zone Mean Air Temperature [C](Hourly)'].tolist() == [169.0] * len(table)


def test_the_mean_of_the_outputs_that_are_not_averaged_anyway(tmp_path):
    simulation = read_simulation_csv(_hourly_file(tmp_path), 'hourly')

    table = _aggregated(simulation, 'daily', frequency_agg_func='mean')

    assert table[f'{COOLING}(Hourly)'].tolist() == [100.0, 100.0]
    assert table[f'{COMFORT_HOURS}(Hourly)'].tolist() == [1.0, 1.0]
    with pytest.raises(ValueError, match="frequency_agg_func='max' is not valid"):
        _aggregated(simulation, 'daily', frequency_agg_func='max')
    with pytest.raises(ValueError, match="frequency='timestep' is shorter than source_frequency='hourly'"):
        _aggregated(simulation, 'timestep')


@pytest.mark.parametrize('timesteps_per_hour', [2, 6])
def test_the_energy_of_timestep_rows_does_not_depend_on_the_timestep(tmp_path, timesteps_per_hour):
    path = _file_with_four_frequencies(tmp_path, timesteps_per_hour=timesteps_per_hour)
    simulation = read_simulation_csv(path, 'timestep')

    hourly = _aggregated(simulation, 'hourly')

    # 100 W for an hour are 100 Wh, whatever the number of timesteps (before, 100 Wh for each timestep)
    assert len(hourly) == 48
    assert hourly[f'{COOLING}(TimeStep)'].tolist() == pytest.approx([100.0] * 48)
    assert hourly[f'{COMFORT_HOURS}(TimeStep)'].tolist() == pytest.approx([1.0] * 48)
    assert hourly[f'{TEMPERATURE}(TimeStep)'].tolist() == pytest.approx([24.0] * 48)
    assert hourly['count'].tolist() == [timesteps_per_hour] * 48
    # The timesteps that end within an hour are of it: the rows are those of the hourly outputs of EnergyPlus
    assert hourly[['Date/Time', 'Hour', 'Minute', 'Second']].iloc[0].tolist() == [' 07/15  01:00:00', '01', '00',
                                                                                  '00']
    assert hourly['Hour'].iloc[23] == '24' and hourly['Day'].iloc[23] == '15'
    # At their own frequency, each row has the energy of its timestep
    steps = _aggregated(simulation, 'timestep')
    assert steps[f'{COOLING}(TimeStep)'].tolist() == pytest.approx([100.0 / timesteps_per_hour] * len(steps))
    daily = _aggregated(simulation, 'daily')
    assert daily[f'{COOLING}(TimeStep)'].tolist() == pytest.approx([2400.0, 2400.0])


@pytest.mark.parametrize('frequency, energy', [('daily', [2400.0, 2400.0]), ('runperiod', [4800.0])])
def test_the_energy_of_the_longer_outputs_of_a_file_with_several_frequencies(tmp_path, frequency, energy):
    # 100 W as the mean of each day and of the run period of two days
    simulation = read_simulation_csv(_file_with_four_frequencies(tmp_path), frequency)

    table = _aggregated(simulation, frequency)

    assert table[f'{COOLING}({simulation_csv.FREQUENCY_TOKENS[frequency]})'].tolist() == pytest.approx(energy)
