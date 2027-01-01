"""Tests for the dates of the values of the CSV files (:mod:`accim.data.postprocessing.simulation_csv`): the years of
the run periods, the passes of the HVAC sizing simulation that the eio file does not list, and the outputs with a
schedule of their own that leaves values out.

Until 2026-12-31, a file whose dates have the year (OutputControl:Timestamp) was not read; the rows of the passes with
days of the weather file were taken for those of the run period, or the eio file for that of another simulation; and
the values of an output with a schedule were those of the CSV file, where they have the dates of others.

The files are written by :class:`._simulation_files.SimulationFiles`; two of the tests simulate a model with
EnergyPlus 25.1.
"""
import shutil
import subprocess
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.data.postprocessing.simulation_csv import (HOURS, Environment, aggregate_rows, read_energyplus_csv,
                                                      read_environments, read_simulation_csv, repeated_run_periods,
                                                      run_period_rows, years_of)
from accim.energyplus import find_energyplus

from . import test_simulation_csv_native as native
from ._simulation_files import DESIGN_DAY, PASS, RUN_PERIOD, SimulationFiles

#: Two design days, one of them on a day of the first run period, and three run periods: the second one goes back to
#: January of the same year, and the third one goes on in the next one
ENVIRONMENTS = [(DESIGN_DAY, '2022-12-21', 1), (DESIGN_DAY, '2022-07-02', 1), (RUN_PERIOD, '2022-07-01', 3),
                (RUN_PERIOD, '2022-01-14', 3), (RUN_PERIOD, '2022-12-29', 5)]


def _of_the_run_periods(simulation, name):
    """The periods of an output that are of the run periods: the value, the beginning and the end of each one."""
    frequency = next(frequency for output, frequency, _ in simulation.outputs if output == name)
    return [(value, begin, end)
            for (number, _, begin, end), value in zip(simulation.periods(frequency), simulation.values(name))
            if simulation.environments[number][0] == RUN_PERIOD]


# The files whose dates have the year ---------------------------------------------------------------------------------

@pytest.mark.parametrize('beginning', [False, True], ids=['end', 'beginning'])
@pytest.mark.parametrize('outputs', [
    ['TimeStep', 'Hourly', 'Monthly'], ['Hourly', 'Daily', 'Monthly', 'RunPeriod'], ['Monthly', 'Hourly'],
    ['Daily', 'Monthly', 'RunPeriod'], ['Monthly'], ['RunPeriod', 'Monthly'], ['RunPeriod']], ids=' '.join)
def test_the_files_whose_dates_have_the_year(tmp_path, outputs, beginning):
    """With the dates of the beginnings, EnergyPlus writes the values of a month and of a run period at 00:00:00 of
    their last day. They were looked for in the first one: an error, or a table with some of the months only."""
    simulation = SimulationFiles(ENVIRONMENTS, outputs)
    path = simulation.write(tmp_path, iso=True, beginning=beginning)
    for name, frequency, _ in simulation.outputs:
        rows = native._read(path, frequency.lower())
        periods = _of_the_run_periods(simulation, name)
        days = [max(begin, end - pd.Timedelta(days=1)) if beginning else end - pd.Timedelta(minutes=1)
                for _, begin, end in periods]
        assert rows.rows[name].tolist() == [value for value, _, _ in periods]
        assert rows.years.tolist() == [day.year for day in days]
        assert rows.rows[HOURS].tolist() == pytest.approx([(end - begin) / pd.Timedelta(hours=1)
                                                           for _, begin, end in periods])
        if 'Month/Day' in rows.rows.columns:
            assert rows.rows['Month/Day'].tolist() == [f'{day:%m/%d}' for day in days]
        # The rows of the sizing periods have the year 0000, so those of 2 July do not replace them
        assert rows.sizing_rows == len(simulation.periods(frequency)) - len(periods) and rows.notes == ()
        # The dates are given as in the other files
        assert not rows.rows['Date/Time'].str.contains('[-T]').any()
        with_sizing = native._read(path, frequency.lower(), only_run_period=False)
        assert len(with_sizing.rows) == len(simulation.periods(frequency)) and with_sizing.years is None


@pytest.mark.parametrize('eio', [True, False], ids=['eio', 'without eio'])
@pytest.mark.parametrize('dates', [{'iso': True}, {'beginning': True}, {'iso': True, 'beginning': True}], ids=str)
def test_the_rows_do_not_depend_on_the_dates_of_the_file(tmp_path, dates, eio):
    """They have the dates in which their values end. With the dates of the beginnings, they had those of the file, and
    Table took them for the ends: the first hour of each day was -1, and that of 23:00 to 24:00 was 22. And without the
    eio file, the design days, which are the environments of one whole day, were taken for a part of the run period."""
    simulation = SimulationFiles([(DESIGN_DAY, '2022-07-21', 1), (RUN_PERIOD, '2022-12-30', 4)],
                                 ['TimeStep', 'Hourly', 'Daily', 'Monthly', 'RunPeriod'])
    (tmp_path / 'usual').mkdir()
    usual, other = simulation.write(tmp_path / 'usual'), simulation.write(tmp_path, eio=eio, **dates)
    for _, frequency, _ in simulation.outputs:
        rows, expected = read_simulation_csv(other, frequency.lower()), read_simulation_csv(usual, frequency.lower())
        assert rows.sizing_rows == expected.sizing_rows > 0
        pd.testing.assert_frame_equal(rows.rows, expected.rows)
        assert rows.timesteps_per_hour == expected.timesteps_per_hour == 2
        for longer in ('hourly', 'daily', 'monthly', 'runperiod'):
            if frequency.lower() in ('timestep', 'hourly') and (frequency.lower(), longer) != ('hourly', 'hourly'):
                pd.testing.assert_frame_equal(aggregate_rows(rows, longer, 'mean'),
                                              aggregate_rows(expected, longer, 'mean'))
    hours = read_simulation_csv(other, 'hourly').rows
    assert hours['Date/Time'].tolist()[:2] + hours['Date/Time'].tolist()[-1:] == [
        ' 12/30  01:00:00', ' 12/30  02:00:00', ' 01/02  24:00:00']


@pytest.mark.parametrize('beginning', [False, True], ids=['end', 'beginning'])
def test_a_run_period_that_ends_on_the_first_day_of_a_month(tmp_path, beginning):
    """The rows of its last two months are of two days in a row, as those of a file with daily outputs."""
    simulation = SimulationFiles([(RUN_PERIOD, '2022-05-31', 63)], ['Monthly', 'RunPeriod'])
    path = simulation.write(tmp_path, iso=True, beginning=beginning)
    rows = native._read(path, 'monthly')
    assert rows.rows['Month'].tolist() == ['05', '06', '07', '08']
    assert rows.rows[HOURS].tolist() == [24.0, 24.0 * 30, 24.0 * 31, 24.0]
    # Without the eio file, nothing says the days of each month
    path.with_suffix('.eio').unlink()
    with pytest.raises(ValueError, match=r'if the eio file of the simulation is beside it'):
        read_simulation_csv(path, 'monthly')


@pytest.mark.parametrize('dates', [{}, {'beginning': True}, {'iso': True, 'beginning': True}], ids=str)
def test_the_hours_of_the_timesteps(tmp_path, dates):
    """Those of 08:00 and 08:30 are of the hour of 08:00 if the dates are the beginnings: each one was of the next hour,
    as those of 08:30 and 09:00 are if the dates are the ends."""
    simulation = SimulationFiles([(RUN_PERIOD, '2022-07-01', 2)], ['TimeStep', 'Hourly'])
    path = simulation.write(tmp_path, **dates)
    hours = aggregate_rows(read_simulation_csv(path, 'timestep'), 'hourly', 'mean')
    assert hours[simulation.outputs[0][0]].tolist() == [1e7 + 2 * hour + 0.5 for hour in range(48)]
    of_the_hourly_output = read_simulation_csv(path, 'hourly').rows
    assert hours[['Date/Time', 'Hour']].equals(of_the_hourly_output[['Date/Time', 'Hour']])


def test_the_files_whose_dates_have_the_year_without_the_eio_file(tmp_path):
    """The year 0000 is that of the sizing periods, also if they last a week as the run period."""
    simulation = SimulationFiles([('SizingPeriod:WeatherFileDays', '2022-07-01', 7), (RUN_PERIOD, '2022-07-01', 7)],
                                 ['Hourly', 'Daily'])
    path = simulation.write(tmp_path, iso=True, eio=False)
    for name, frequency, _ in simulation.outputs:
        rows = native._read(path, frequency.lower())
        assert rows.rows[name].tolist() == [value for value, _, _ in _of_the_run_periods(simulation, name)]
        assert rows.sizing_rows == len(rows.rows) and set(rows.years) == {2022}


# The years of the run periods ----------------------------------------------------------------------------------------

@pytest.mark.parametrize('run_periods, years, repeated', [
    # The years of the model: January of the same year, and the July of three years later
    ([('2022-07-01', 3), ('2022-01-14', 3)], [0, 0], {}), ([('2019-07-01', 3), ('2022-07-01', 3)], [0, 3], {}),
    ([('2022-12-20', 22), ('2022-12-25', 12)], [0, 0], {1: 0}),
    # EnergyPlus gives each one a year in which it begins on its day of the week, or 2017: they are not those of the
    # model. The second one is after the first one, as in the files without years
    ([('2013-07-01', 3), ('2014-01-14', 3)], None, {}), ([('2017-07-01', 3), ('2017-01-14', 3)], None, {}),
    ([('2016-02-29', 2), ('2013-07-01', 3)], None, {}), ([('2016-02-28', 2), ('2013-07-01', 3)], [0, -3], {}),
    # ... but they say that some of them have the same dates
    ([('2017-01-10', 11), ('2017-01-15', 11), ('2017-01-01', 3)], [0, 0, 1], {1: 0}),
    ([('2017-12-20', 22), ('2017-07-01', 3), ('2017-12-25', 12)], [0, 1, 0], {2: 0}),
    # One run period
    ([('2022-07-01', 3)], None, {})])
def test_the_years_of_the_run_periods(tmp_path, run_periods, years, repeated):
    simulation = SimulationFiles([(DESIGN_DAY, '2022-07-15', 1), *((RUN_PERIOD, *one) for one in run_periods)],
                                 ['Hourly'])
    eio = tmp_path / 'model.eio'
    eio.write_text(simulation.eio())
    environments = read_environments(eio)
    assert repeated_run_periods(environments) == {number + 1: other + 1 for number, other in repeated.items()}
    found = years_of(environments)
    if years is None:
        assert found is None
    else:
        assert list(found) == list(range(1, len(run_periods) + 1))
        for first, (begin, days), of_days in zip(years, run_periods, found.values()):
            dates = pd.date_range(begin, periods=days)
            assert of_days.tolist() == (first + dates.year - dates[0].year).tolist()

    # The eio files of EnergyPlus 8.9 have no years
    eio.write_text(simulation.eio(with_years=False))
    environments = read_environments(eio)
    assert years_of(environments) is None and repeated_run_periods(environments) == {}


def test_the_years_of_the_rows(tmp_path):
    simulation = SimulationFiles(ENVIRONMENTS, ['Hourly', 'Daily', 'Monthly', 'RunPeriod'])
    path = simulation.write(tmp_path)
    for name, frequency, _ in simulation.outputs:
        rows = native._read(path, frequency.lower())
        periods = _of_the_run_periods(simulation, name)
        assert rows.rows[name].tolist() == [value for value, _, _ in periods]
        assert rows.years.tolist() == [(end - pd.Timedelta(minutes=1)).year - 2022 for _, _, end in periods]
        assert rows.run_periods is None  # No date is of two run periods
        assert native._read(path, frequency.lower(), only_run_period=False).years is None
    kept = run_period_rows(simulation.table()['Date/Time'], read_environments(path.with_suffix('.eio')))
    assert kept['year'].tolist() == [0] * 24 * 9 + [1] * 24 * 2


def test_the_run_period_of_the_rows_with_the_same_dates(tmp_path):
    """Of the dates of two run periods, the CSV file only has the values of the second one: the first one has a day
    before them and two after them."""
    simulation = SimulationFiles([(RUN_PERIOD, '2022-01-10', 6), (RUN_PERIOD, '2022-01-11', 3)], ['Daily'])
    path = simulation.write(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        rows = read_simulation_csv(path, 'daily')
    assert rows.rows['Day'].tolist() == ['10', '14', '15', '11', '12', '13'] and rows.years.tolist() == [0] * 6
    assert rows.run_periods.tolist() == [0, 0, 0, 1, 1, 1]
    assert len(rows.notes) == 1 and 'simulate some dates more than once' in rows.notes[0]


@pytest.mark.parametrize('iso', [False, True])
@pytest.mark.parametrize('outputs', [['Hourly', 'Monthly', 'RunPeriod'], ['Daily', 'Monthly', 'RunPeriod'],
                                     ['Monthly', 'RunPeriod']], ids=' '.join)
@pytest.mark.parametrize('run_periods', [
    [('2021-12-28', 7), ('2021-12-30', 3)], [('2022-01-10', 6), ('2022-01-11', 3)], [('2022-01-05', 375)],
    [('2022-01-10', 6), ('2022-01-14', 40)], [('2022-06-01', 396)]], ids=str)
def test_the_hours_of_the_run_periods_with_the_same_dates(tmp_path, run_periods, outputs, iso):
    """The value of a month or of a run period is that of all its hours, also of those whose dates have in the file the
    values of a later one (until 2026-12-31, those were not counted, so the outputs in W gave less energy)."""
    simulation = SimulationFiles([(RUN_PERIOD, *one) for one in run_periods], outputs)
    path = simulation.write(tmp_path, iso=iso)
    for name, frequency, _ in simulation.outputs[-2:]:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            rows = native._read(path, frequency.lower()).rows
        hours = {value: (end - begin) / pd.Timedelta(hours=1)
                 for value, begin, end in _of_the_run_periods(simulation, name)}
        assert len(rows) and dict(zip(rows[name], rows[HOURS])) == {value: hours[value] for value in rows[name]}


# The passes of the HVAC sizing simulation ----------------------------------------------------------------------------

@pytest.mark.parametrize('program', ['EnergyPlus', 'ReadVarsESO'])
@pytest.mark.parametrize('design_days', [[], [(DESIGN_DAY, (1, 21), 1, 3000.0), (DESIGN_DAY, (7, 21), 1, 4000.0)]],
                         ids=['the passes only', 'design days before them'])
@pytest.mark.parametrize('frequencies', [['timestep', 'hourly'], ['hourly', 'daily', 'monthly', 'runperiod'],
                                         ['daily', 'monthly']], ids=' '.join)
@pytest.mark.parametrize('first, days', [((4, 1), 10), ((7, 10), 7), ((12, 28), 14), ((1, 1), 365)],
                         ids=['none', 'some', 'some of a winter', 'all'])
def test_the_passes_that_the_eio_file_does_not_list(tmp_path, program, design_days, frequencies, first, days):
    """The HVAC sizing simulation of a model whose sizing periods are days of the weather file simulates them, and only
    their warm-up days say it. A run period with none, some or all of their dates."""
    simulated = [*design_days, (PASS, (1, 8), 7, 1000.0), (PASS, (7, 15), 7, 2000.0), (RUN_PERIOD, first, days, 100.0)]
    path = native.Simulation(simulated, frequencies).write(tmp_path, program, eio=False)
    path.with_suffix('.eio').write_text(SimulationFiles(
        [(kind, pd.Timestamp(2022, *begin), length) for kind, begin, length, _ in simulated], ['Hourly']).eio())
    environments = read_environments(path.with_suffix('.eio'))
    assert [environment.dated for environment in environments] == [kind != PASS for kind, *_ in simulated]
    assert [environment.sizing for environment in environments] == [kind != RUN_PERIOD for kind, *_ in simulated]

    for frequency in frequencies:
        rows = native._read(path, frequency)
        assert (rows.rows[f'{native.RATE}({native.TOKENS[frequency]})'] == 100.0).all() and rows.notes == ()
        assert rows.rows[HOURS].sum() == pytest.approx(24.0 * days)
        assert len(rows.rows) == {'timestep': 24, 'hourly': 24, 'daily': 1}.get(frequency, 0) * days or (
            frequency in ('monthly', 'runperiod'))


def test_an_eio_file_of_another_simulation_with_passes(tmp_path):
    """The passes do not make those of the run period of any rows."""
    simulation = native.Simulation([(RUN_PERIOD, (4, 1), 10, 100.0)], ['hourly'])
    path = simulation.write(tmp_path, 'EnergyPlus', eio=False)
    path.with_suffix('.eio').write_text(
        SimulationFiles([(PASS, '2022-01-08', 7), (RUN_PERIOD, '2022-05-01', 10)], ['Hourly']).eio())
    rows = native._read(path, 'hourly')
    assert len(rows.rows) == 240 and 'its eio file does not have the environments of its rows' in rows.notes[0]


# The outputs with a schedule of their own ----------------------------------------------------------------------------

def _read_table(path, **options):
    return native._read_table(path, **options)


#: A design day on a day of two run periods that share dates
WITH_THE_SAME_DATES = [(DESIGN_DAY, '2022-07-02', 1), (RUN_PERIOD, '2022-06-28', 9), (RUN_PERIOD, '2022-06-30', 4)]


@pytest.mark.parametrize('late', [True, False], ids=['9.6 to 26.2', '9.4'])
@pytest.mark.parametrize('environments', [ENVIRONMENTS, WITH_THE_SAME_DATES], ids=['each date once', 'the same dates'])
@pytest.mark.parametrize('outputs', [
    ['Hourly*'], ['Daily*'], ['Hourly', 'Hourly*'], ['Hourly*', 'Hourly'], ['Hourly*', 'Hourly*', 'Daily*'],
    ['Hourly*', 'Daily**'], ['Hourly', 'Daily**'], ['Daily', 'Daily*'], ['Daily*', 'Hourly*', 'Monthly'],
    ['Monthly*', 'Hourly'], ['Monthly**', 'Hourly*'], ['Monthly**', 'RunPeriod'], ['Monthly', 'RunPeriod**'],
    ['RunPeriod*'], ['Daily', 'RunPeriod**'], ['RunPeriod**', 'Monthly', 'Hourly'], ['TimeStep*'],
    ['TimeStep*', 'Hourly*'], ['TimeStep', 'TimeStep**', 'Hourly'],
    ['TimeStep', 'TimeStep*', 'TimeStep', 'Hourly*'], ['Hourly', 'Daily', 'Hourly*', 'RunPeriod']], ids=' '.join)
def test_the_outputs_with_a_schedule_are_read_from_the_eso_file(tmp_path, outputs, environments, late):
    """EnergyPlus writes in the CSV file the values that their schedules do not leave out one after another from the
    first row. The ESO file has the date of each one, and it is beside it."""
    simulation = SimulationFiles(environments, outputs)
    path = simulation.write(tmp_path, late=late)
    expected = simulation.table()
    table, caught = _read_table(path)
    pd.testing.assert_frame_equal(table, expected)
    assert not caught
    for name in expected.columns[1:]:
        for usecols in ([name], ['Date/Time', name], lambda column: column == name):
            one, caught = _read_table(path, usecols=usecols)
            pd.testing.assert_frame_equal(one, expected[list(one.columns)])
            assert name in one.columns and not caught
    pd.testing.assert_frame_equal(_read_table(path, usecols=[0])[0], expected[['Date/Time']])

    # Without it, or without the eio file, those of the CSV file, with a warning, also if one is asked for alone
    text = path.with_suffix('.eso').read_text()
    path.with_suffix('.eso').unlink()
    table, caught = _read_table(path)
    assert not table.equals(expected)
    assert caught and all('read from it if it is beside the CSV file' in message for message in caught)
    for name in expected.columns[1:]:
        one, caught = _read_table(path, usecols=[name])
        assert caught or one[name].equals(expected[name])
    path.with_suffix('.eso').write_text(text)
    path.with_suffix('.eio').unlink()
    pd.testing.assert_frame_equal(_read_table(path)[0], table)


def test_the_second_output_alone_of_a_file_whose_first_one_has_its_schedule(tmp_path):
    """The values that the second one does not have, those of the first one that are alone in their rows, are in its
    column: it seemed to have all of them, and nothing said it if the first one was not read."""
    simulation = SimulationFiles([(RUN_PERIOD, '2022-07-01', 3)], ['Hourly', 'Hourly*'])
    path = simulation.write(tmp_path)
    first, second = [name for name, _, _ in simulation.outputs]
    expected = simulation.table()[['Date/Time', second]]
    table, caught = _read_table(path, usecols=['Date/Time', second])
    pd.testing.assert_frame_equal(table, expected)
    assert not caught
    path.with_suffix('.eso').unlink()
    table, caught = _read_table(path, usecols=['Date/Time', second])
    assert list(table.columns) == ['Date/Time', second] and table[second].notna().all()
    assert len(caught) == 1 and first in caught[0]


@pytest.mark.parametrize('outputs', [['Hourly', 'RunPeriod*'], ['RunPeriod*', 'Hourly'], ['RunPeriod*']], ids=' '.join)
def test_an_output_without_any_value_gives_no_warning(tmp_path, outputs):
    """Its schedule leaves out the only one, so its column is empty with the ESO file and without it."""
    simulation = SimulationFiles([(RUN_PERIOD, '2022-07-01', 3)], outputs)
    table, caught = _read_table(simulation.write(tmp_path, eso=False))
    pd.testing.assert_frame_equal(table, simulation.table())
    assert not caught


@pytest.mark.parametrize('outputs, late', [
    (['Hourly', 'Daily*', 'Hourly'], True), (['Daily*', 'Hourly', 'Hourly'], True),
    (['Hourly', 'Hourly*', 'Hourly'], True), (['Hourly', 'Hourly*'], False)], ids=str)
def test_the_outputs_that_are_not_asked_for_give_no_warning(tmp_path, outputs, late):
    """Of the first two outputs, the hour says of which one a value alone is if their frequencies are not the same. With
    the same one, no value is alone if there is another output of each hour, and EnergyPlus 9.4 writes it in its
    column."""
    simulation = SimulationFiles(ENVIRONMENTS, outputs)
    path = simulation.write(tmp_path, eso=False, late=late)
    for name, frequency, scheduled in simulation.outputs:
        table, caught = _read_table(path, usecols=['Date/Time', name])
        assert len(caught) == scheduled and all(name in message for message in caught)
        assert table.equals(simulation.table()[['Date/Time', name]]) == (not scheduled)


@pytest.mark.parametrize('change', [
    # A value of another simulation, two of them in other hours, a day less, an output that it does not have, a file
    # that is cut, and an empty one
    lambda text: text.replace('\n8,20500002.0\n', '\n8,20500002.5\n'),
    lambda text: text.replace('\n8,20500002.0\n', '\n8,x\n').replace(
        '\n8,20500003.0\n', '\n8,20500002.0\n').replace('\n8,x\n', '\n8,20500003.0\n'),
    lambda text: text[:text.index('\n2,3,')] + '\nEnd of Data\n',
    lambda text: text.replace('ZONE 1,', 'ZONE 9,'),
    lambda text: text[:text.rindex('\n8,') + 3],
    lambda text: ''], ids=['value', 'order', 'day', 'output', 'cut', 'empty'])
def test_the_eso_file_of_another_simulation(tmp_path, change):
    simulation = SimulationFiles([*ENVIRONMENTS[:2], (RUN_PERIOD, '2022-07-01', 3), (DESIGN_DAY, '2022-01-01', 1),
                                  (DESIGN_DAY, '2022-01-05', 1), (RUN_PERIOD, '2022-10-01', 3)], ['Hourly', 'Hourly*'])
    path = simulation.write(tmp_path)
    text = simulation.eso()
    assert change(text) != text
    path.with_suffix('.eso').write_text(change(text))
    table, caught = _read_table(path)
    pd.testing.assert_frame_equal(table, pd.read_csv(path))
    assert len(caught) == 1 and 'have no value in some rows of their frequency' in caught[0]
    path.with_suffix('.eso').write_text(text)
    table, caught = _read_table(path)
    pd.testing.assert_frame_equal(table, simulation.table())
    assert not caught


@pytest.mark.parametrize('outputs', [['Hourly', 'Monthly', 'RunPeriod'], ['TimeStep', 'Hourly', 'Monthly', 'Monthly']],
                         ids=' '.join)
def test_the_files_of_readvarseso_have_each_value_in_its_row(tmp_path, outputs):
    """It writes one environment after the other, so the dates of the design days are repeated in the run period. The
    days around them seemed to be the last ones of a run period, without the value of their month."""
    environments = [(DESIGN_DAY, '2022-01-15', 1), (DESIGN_DAY, '2022-07-15', 1), (RUN_PERIOD, '2022-01-01', 212)]
    parts = [SimulationFiles([environment], outputs) for environment in environments]
    path = SimulationFiles(environments, outputs).write(tmp_path, eso=False)
    table = pd.concat([part.table() for part in parts], ignore_index=True)
    assert not table['Date/Time'].is_unique
    table.to_csv(path, index=False)
    read, caught = _read_table(path)
    pd.testing.assert_frame_equal(read, table)
    assert not caught


@pytest.mark.parametrize('dates', [{'iso': True}, {'beginning': True}, {'iso': True, 'beginning': True}], ids=str)
def test_the_schedules_with_the_other_dates_of_energyplus(tmp_path, dates):
    # The ESO file has other dates than the CSV file: the values stay as they are, with the warning
    simulation = SimulationFiles(ENVIRONMENTS, ['Daily', 'Hourly', 'Hourly*'])
    path = simulation.write(tmp_path, **dates)
    table, caught = _read_table(path)
    pd.testing.assert_frame_equal(table, simulation.table(one_after_another=True, **dates))
    assert len(caught) == 1 and 'OutputControl:Timestamp' in caught[0]


def _with_each_call(simulation, folder, place):
    """The files of a simulation with an output of each call of the systems more, in a place among its columns, whose
    values are at 7 minutes of each hour and at the end of its two timesteps; without its lines in the ESO file."""
    path = simulation.write(folder)
    table = simulation.table(one_after_another=True)
    hours = [date for date in table['Date/Time'] if date.endswith(':00:00')]
    steps = [f'{date[:8]}{int(date[8:10]) - 1:02d}:{minute}:00' for date in hours for minute in ('07', '30')]
    name = 'SYSTEM:System Node Temperature [C](Each Call)'
    each_call = pd.DataFrame({'Date/Time': hours + steps, name: np.arange(3.0 * len(hours))})
    table = table.merge(each_call, how='outer', on='Date/Time').sort_values('Date/Time', ignore_index=True)
    names = [column for column in table.columns if column not in ('Date/Time', name)]
    names.insert(place, name)
    return native._write_table(table[['Date/Time', *names]], path, late=True), table[['Date/Time', *names]]


@pytest.mark.parametrize('place', [0, 1], ids=['first', 'second'])
def test_the_timesteps_of_a_file_with_an_output_of_each_call(tmp_path, place):
    """Each hour has two timesteps, of half an hour. The output of each call has a value at 7 minutes of the hour too,
    which was taken for a third one, and the energy of an output in W was two thirds of the right one."""
    simulation = SimulationFiles([(RUN_PERIOD, '2022-07-01', 2)], ['TimeStep', 'Hourly'])
    path, _ = _with_each_call(simulation, tmp_path, place)
    rows = read_simulation_csv(path, 'timestep')
    assert rows.timesteps_per_hour == 2
    assert rows.rows[HOURS].tolist() == [0.5] * 96


@pytest.mark.parametrize('beginning', [False, True], ids=['end', 'beginning'])
def test_a_design_day_beside_an_output_of_each_call_without_the_eio_file(tmp_path, beginning):
    """The steps of the systems end at other minutes than the hours, so the rows of the day are not at equal steps: it
    was taken for a day of the run period."""
    minutes = [0, 7, 33] if beginning else [7, 33, 60]
    times = [(day, 60 * hour + minute)
             for day in ('03/01', '03/02', '07/21') for hour in range(24) for minute in minutes]
    path = tmp_path / 'detailed.csv'
    pd.DataFrame({'Date/Time': [f' {day}  {time // 60:02d}:{time % 60:02d}:00' for day, time in times],
                  'A:Cooling Coil Total Cooling Rate [W](Hourly)': [None if time % 60 else 100.0 for _, time in times],
                  'A:Cooling Coil Total Cooling Rate [W](Each Call)': 100.0}).to_csv(path, index=False)
    rows = read_simulation_csv(path, 'hourly')
    assert rows.sizing_rows == 24
    assert rows.rows['Month/Day'].tolist() == ['03/01'] * 24 + ['03/02'] * 24


@pytest.mark.parametrize('beginning', [False, True], ids=['end', 'beginning'])
def test_the_timesteps_of_an_output_without_some_of_each_hour(tmp_path, beginning):
    """Its schedule leaves out the last two of the four timesteps of each hour: its values last 15 minutes."""
    minutes = [0, 15, 30, 45] if beginning else [15, 30, 45, 60]
    dates = [f' 07/01  {hour + minute // 60:02d}:{minute % 60:02d}:00' for hour in range(24) for minute in minutes]
    path = tmp_path / 'some.csv'
    values = [100.0, 100.0, None, None] * 24
    table = pd.DataFrame({'Date/Time': dates, 'A:Cooling Coil Total Cooling Rate [W](TimeStep)': values})
    table.to_csv(path, index=False)
    rows = read_simulation_csv(path, 'timestep')
    assert rows.timesteps_per_hour == 4 and rows.rows[HOURS].unique().tolist() == [0.25]
    assert rows.rows['Minute'].unique().tolist() == ['15', '30']


@pytest.mark.parametrize('place', [0, 1], ids=['first', 'second'])
@pytest.mark.parametrize('outputs', [['Hourly*', 'Hourly'], ['Hourly**', 'Daily*'], ['Daily*', 'Hourly'],
                                     ['TimeStep*', 'Hourly'], ['Hourly', 'Hourly*']], ids=' '.join)
def test_an_output_of_each_call_beside_one_with_a_schedule(tmp_path, outputs, place):
    """When the one with the schedule has no more values, those of each call are alone at the ends of its periods: the
    file does not say of which one they are, and the one with the schedule seems to have them all."""
    simulation = SimulationFiles([(RUN_PERIOD, '2022-06-28', 5)], outputs)
    path, table = _with_each_call(simulation, tmp_path, place)
    read, caught = _read_table(path)
    expected = table.set_index('Date/Time')
    for name, _, _ in simulation.outputs:
        expected[name] = simulation.table().set_index('Date/Time')[name]
    pd.testing.assert_frame_equal(read, expected.reset_index())
    assert not caught
    # With the ESO file of another simulation (here, with another last value of the one with the schedule), the table is
    # that of the CSV file, as without an ESO file
    text = path.with_suffix('.eso').read_text()
    code = 7 + next(place for place, output in enumerate(outputs) if '*' in output)
    start = text.rindex(f'\n{code},') + 1
    path.with_suffix('.eso').write_text(f'{text[:start]}{code},5{text[text.index(chr(10), start):]}')
    with_another_one = _read_table(path)[0]
    path.with_suffix('.eso').unlink()
    pd.testing.assert_frame_equal(with_another_one, _read_table(path)[0])
    assert not with_another_one.equals(read)


def test_the_outputs_of_each_call_beside_those_with_a_schedule(tmp_path):
    simulation = SimulationFiles([(RUN_PERIOD, '2022-07-01', 3)], ['Hourly', 'Hourly*'])
    path, table = _with_each_call(simulation, tmp_path / 'third', 2)
    read, caught = _read_table(path)
    assert not caught
    expected = table.set_index('Date/Time')
    for name, _, _ in simulation.outputs:
        expected[name] = simulation.table().set_index('Date/Time')[name]
    pd.testing.assert_frame_equal(read, expected.reset_index())

    # Without the ESO file, the first two cannot be told apart if one of them is of each call: they stay as they are
    path.with_suffix('.eso').unlink()
    read, caught = _read_table(path)
    pd.testing.assert_frame_equal(read, table)
    assert len(caught) == 1 and '1 of the 2 Hourly outputs' in caught[0]


def test_the_same_output_with_a_schedule_and_without_it(tmp_path):
    """The CSV file has one column for both, with the values of the one with a schedule; the ESO file, both."""
    path = SimulationFiles(ENVIRONMENTS, ['Hourly*']).write(tmp_path, eso=False)
    both = SimulationFiles(ENVIRONMENTS, ['Hourly', 'Hourly*']).eso().replace('8,1,ZONE 1,', '8,1,ZONE 0,').replace(
        '\n8,2', '\n8,1')
    # That with a schedule is after the other one in the dictionary, or before it
    for text in (both, both.replace('\n8,', '\n6,')):
        path.with_suffix('.eso').write_text(text)
        table, caught = _read_table(path)
        pd.testing.assert_frame_equal(table, SimulationFiles(ENVIRONMENTS, ['Hourly']).table())
        assert not caught
    # With two schedules, nothing says of which one the values are
    path.with_suffix('.eso').write_text(both.replace(' !Hourly\n', ' !Hourly,OTHER DAYS\n'))
    table, caught = _read_table(path)
    assert len(caught) == 1 and table.iloc[:, 1].count() < len(table)


def test_the_schedules_beside_an_eio_file_of_another_simulation(tmp_path):
    """Its months do not say that an output of the months has fewer values than it should."""
    simulation = SimulationFiles([(RUN_PERIOD, '2022-07-01', 3)], ['Hourly', 'Monthly', 'RunPeriod'])
    path = simulation.write(tmp_path, eio=False)
    path.with_suffix('.eio').write_text(SimulationFiles([(RUN_PERIOD, '2022-01-01', 365)], ['Hourly']).eio())
    table, caught = _read_table(path)
    pd.testing.assert_frame_equal(table, simulation.table())
    assert not caught


def test_the_schedules_beside_the_passes_that_the_eio_file_does_not_list(tmp_path):
    """Nothing says of which days the values of the passes are, so the table is that of the CSV file."""
    simulation = SimulationFiles([(PASS, '2022-01-08', 7), (RUN_PERIOD, '2022-07-01', 3)],
                                 ['Daily', 'Hourly', 'Hourly*'])
    table, caught = _read_table(simulation.write(tmp_path))
    pd.testing.assert_frame_equal(table, simulation.table(one_after_another=True))
    assert len(caught) == 1 and '1 of the 2 Hourly outputs' in caught[0]


def test_the_days_without_rows_of_a_file_of_readvarseso(tmp_path):
    """If every output has a schedule of its own, the days in which it is off have no rows. Until 2027-01-01, the design
    days were then part of the run period, and read_csv_outputs() gave only the rows after the last of those days."""
    from accim.utils.outputs import read_csv_outputs

    path = native.Simulation([(DESIGN_DAY, (7, 15), 1, 3000.0), (DESIGN_DAY, (1, 15), 1, 1000.0),
                              (RUN_PERIOD, (7, 2), 16, 100.0)],
                             ['hourly', 'daily', 'monthly', 'runperiod']).write(tmp_path, 'ReadVarsESO')
    table = pd.read_csv(path)
    # The run period begins on a Saturday and ends on a Sunday, whose last row has the values of the month and its own
    weekend = (table.index >= 48) & table['Date/Time'].str.contains('07/(?:02|03|09|10|16|17) ')
    table.loc[weekend, [name for name in table.columns if name.endswith(('(Hourly)', '(Daily)'))]] = np.nan
    table = table[~weekend | (table.index == len(table) - 1)]
    table.columns = ['Date/Time', *(name.replace(')', ':WORK DAYS)') for name in table.columns[1:])]
    table.to_csv(path, index=False)

    for frequency, count in {'hourly': 240, 'daily': 10, 'monthly': 1, 'runperiod': 1}.items():
        rows = native._read(path, frequency)
        assert len(rows.rows) == count and rows.sizing_rows == (48 if frequency == 'hourly' else 2)
        assert (rows.rows[f'{native.RATE}({native.TOKENS[frequency]}:WORK DAYS)'] == 100.0).all()
        assert len(rows.notes) == 1 and 'it has no rows in some days' in rows.notes[0]
    with pytest.warns(UserWarning, match='it has no rows in some days'):
        hourly = read_csv_outputs(str(path))['data']['Hourly']
    assert hourly.index.str.strip()[[0, -1]].tolist() == ['07/04  01:00:00', '07/15  24:00:00']
    assert len(hourly) == 240 and (hourly.iloc[:, 0] == 100.0).all()


def test_the_names_that_are_not_in_the_file_are_an_error(tmp_path):
    # As pandas does, also in the files whose first output is one column late
    path = SimulationFiles([(RUN_PERIOD, '2022-07-01', 1)], ['Daily', 'Hourly']).write(tmp_path)
    with pytest.raises(ValueError, match='columns expected but not found'):
        read_energyplus_csv(path, usecols=['Date/Time', 'another'])


# With EnergyPlus -----------------------------------------------------------------------------------------------------

OUTPUTS = [('Zone Mean Air Temperature', 'Hourly', 'Work'), ('Site Outdoor Air Drybulb Temperature', 'Hourly', ''),
           ('Site Outdoor Air Relative Humidity', 'Hourly', 'Work'), ('Zone Mean Air Temperature', 'Daily', 'Weekdays'),
           ('Site Outdoor Air Drybulb Temperature', 'Monthly', '')]


def _simulate(folder, iso, beginning='No'):
    """The sample model, without HVAC, with two design days and three run periods: a week of summer, another one of the
    winter before it, and three days of this one."""
    from accim.sim.accis import load_idf

    folder.mkdir()
    shutil.copy(native.SAMPLE_IDF, folder / 'model.idf')
    model = load_idf(str(folder / 'model.idf'))
    for kind in ('RunPeriod', 'Output:Variable', 'Output:Meter', 'OutputControl:Files'):
        while model.idfobjects[kind]:
            model.removeidfobject(model.idfobjects[kind][0])
    for name, first, last in (('SUMMER', (2022, 6, 28), (2022, 7, 4)), ('WINTER', (2021, 12, 28), (2022, 1, 3)),
                              ('AGAIN', (2021, 12, 30), (2022, 1, 1))):
        model.newidfobject('RunPeriod', Name=name, Begin_Year=first[0], Begin_Month=first[1],
                           Begin_Day_of_Month=first[2], End_Year=last[0], End_Month=last[1], End_Day_of_Month=last[2])
    model.idfobjects['SimulationControl'][0].Run_Simulation_for_Sizing_Periods = 'Yes'
    model.idfobjects['Timestep'][0].Number_of_Timesteps_per_Hour = 4
    for name, days in (('Work', ('AllDays', '08:00', 0, '18:00', 1, '24:00', 0)),
                       ('Weekdays', ('Weekdays', '24:00', 1, 'AllOtherDays', '24:00', 0))):
        fields = ['Through: 12/31'] + [f'For: {field}' if str(field)[0].isalpha() else
                                       f'Until: {field}' if ':' in str(field) else field for field in days]
        model.newidfobject('Schedule:Compact', Name=name, Schedule_Type_Limits_Name='Any Number',
                           **{f'Field_{place}': field for place, field in enumerate(fields, 1)})
    for variable, frequency, schedule in OUTPUTS:
        model.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable, Reporting_Frequency=frequency,
                           Schedule_Name=schedule)
    model.newidfobject('OutputControl:Files', Output_CSV='Yes', Output_ESO='Yes', Output_EIO='Yes')
    if iso:
        model.newidfobject('OutputControl:Timestamp', ISO_8601_Format='Yes',
                           Timestamp_at_Beginning_of_Interval=beginning)
    model.save()
    program = find_energyplus('25.1') / 'energyplus.exe'
    result = subprocess.run([str(program), '-d', str(folder), '-x', '-w', str(native.EPW), str(folder / 'model.idf')],
                            capture_output=True, text=True, timeout=600)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    return folder / 'eplusout.csv'


def _values_of_the_eso(path):
    """The values of the ESO file of a simulation, read here: for each environment, those of each output, by name, with
    the month, the day and the hour (24 for those of a day or a month) of each one."""
    text, records = path.with_suffix('.eso').read_text(encoding='latin-1').split('End of Data Dictionary\n')
    names = {}
    for line in text.splitlines()[7:]:
        code, _, rest = line.split(',', 2)
        variable, _, frequency = rest.partition(' !')
        names[code] = f"{variable.replace(',', ':', 1)}({frequency.split(',')[0].split(' ')[0]})"
    environments, day, hour = [], (), 0
    for line in records.splitlines():
        code, *fields = line.split(',')
        if code == '1':
            environments.append({name: {} for name in names.values()})
        elif code in ('2', '3'):
            day, hour = (int(fields[1]), int(fields[2])), int(fields[4]) if code == '2' else 24
        elif code == '4':
            hour = 24
        elif code in names:
            environments[-1][names[code]][(*day, hour)] = float(fields[0])
    return environments


needs_energyplus = pytest.mark.skipif(
    find_energyplus('25.1', required=False) is None or not native.SAMPLE_IDF.exists() or not native.EPW.exists(),
    reason='needs EnergyPlus 25.1 and the sample files of the repository')


@needs_energyplus
def test_the_dates_of_a_simulation_with_schedules_and_run_periods_of_the_same_winter(tmp_path):
    path = _simulate(tmp_path / 'simulation', iso=False)
    environments = _values_of_the_eso(path)
    assert len(environments) > 4
    *_, summer, winter, again = environments
    table, caught = _read_table(path)
    assert not caught and len(table.columns) == 1 + sum(1 for name in summer)
    # The last time that each date was simulated, for each frequency
    rows = {}
    for values in environments:
        for frequency in ('(Hourly)', '(Daily)', '(Monthly)'):
            names = [name for name in values if name.endswith(frequency)]
            for date in {date for name in names for date in values[name]} | (
                    {(*day, hour) for day in {date[:2] for name in names for date in values[name]}
                     for hour in range(1, 25)} if frequency == '(Hourly)' else set()):
                rows.setdefault(date, {}).update({name: values[name].get(date, np.nan) for name in names})
    dates = [(int(date[1:3]), int(date[4:6]), int(date[8:10])) for date in table['Date/Time']]
    assert dates == sorted(rows)
    for name in summer:
        expected = [rows[date].get(name, np.nan) for date in dates]
        np.testing.assert_allclose(table[name].to_numpy(), expected, rtol=1e-9, err_msg=name)
        # The schedules leave values out, and the other outputs have them all
        scheduled = any(variable in name and f'({frequency})' in name and schedule
                        for variable, frequency, schedule in OUTPUTS)
        ends = {'Hourly': len(dates), 'Daily': len(dates) // 24}.get(name[name.rindex('(') + 1:-1])
        assert ends is None or (table[name].count() < ends) == scheduled

    # January is of the year after that of December, which is the one before that of the summer. Of the dates of the
    # last two run periods, the file only has the values of the last one
    column = next(name for name in summer if 'Drybulb' in name and '(Hourly)' in name)
    read = read_simulation_csv(path, 'hourly')
    kept = [value for date, value in winter[column].items() if date not in again[column]]
    assert read.rows[column].tolist() == [*summer[column].values(), *kept, *again[column].values()]
    assert len(kept) == 24 * 4 and len(read.rows) == 24 * 14
    assert [read.years[row] for row in (0, 7 * 24, 7 * 24 + 48, 11 * 24, -1)] == [0, -1, 0, -1, 0]
    assert len(read.notes) == 1 and 'more than once' in read.notes[0]


@needs_energyplus
@pytest.mark.parametrize('beginning', ['No', 'Yes'], ids=['end', 'beginning'])
def test_the_dates_with_the_year_of_a_simulation(tmp_path, beginning):
    path = _simulate(tmp_path / 'simulation', iso=True, beginning=beginning)
    environments = _values_of_the_eso(path)
    *sizing, summer, winter, again = environments
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')  # (the outputs with a schedule stay as they are)
        column = next(name for name in summer if 'Drybulb' in name and '(Hourly)' in name)
        rows = read_simulation_csv(path, 'hourly')
        months = read_simulation_csv(path, 'monthly')
    kept = [value for date, value in winter[column].items() if date not in again[column]]
    assert rows.rows[column].tolist() == [*summer[column].values(), *kept, *again[column].values()]
    assert [rows.years[row] for row in (0, 7 * 24, 7 * 24 + 48, 11 * 24, -1)] == [2022, 2021, 2022, 2021, 2022]
    assert rows.sizing_rows == 24 * len(sizing)
    # The December of the second run period has the date of that of the third one, which replaces it
    column = next(name for name in summer if 'Drybulb' in name and '(Monthly)' in name)
    assert months.rows['Month'].tolist() == ['06', '07', '01', '12', '01']
    assert months.years.tolist() == [2022, 2022, 2022, 2021, 2022]
    assert months.rows[column].tolist() == [*summer[column].values(), list(winter[column].values())[1],
                                            *again[column].values()]
    assert months.rows[HOURS].tolist() == [72.0, 96.0, 72.0, 48.0, 24.0]


def test_the_environment_without_days():
    one = Environment('HVAC Sizing 1', 'SizingPeriod:WeatherFileDays', (0, 0), (0, 0))
    assert not one.dated and one.sizing
