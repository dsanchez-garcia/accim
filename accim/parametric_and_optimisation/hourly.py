"""The hourly, daily, monthly and run period tables of the results of the simulations.

The mixin with ``get_hourly_df``, ``get_output_df`` and the methods that they call, a base of
:class:`accim.parametric_and_optimisation.main.SimulationBase`.
"""

import inspect
import os
import re
from datetime import datetime
from functools import lru_cache
from typing import Any, Iterable, List, Literal, Optional, Tuple, Union
import warnings
import numpy as np
import pandas as pd
from accim._stack_level import find_stack_level
from accim.parametric_and_optimisation import params_dicts
from accim.parametric_and_optimisation.utils import (
    expand_to_hourly_dataframe, identify_hourly_columns, is_empty_cell, names_of_the_values,
    _DEFAULT_HOURLY_START_DATE,
)


#: The units, in the names of the columns, of what is added up over time (energy and numbers of hours)...
_ADDED_UP_UNITS = frozenset((
    'j', 'kj', 'mj', 'gj', 'wh', 'kwh', 'mwh', 'j/m2', 'kj/m2', 'mj/m2', 'wh/m2', 'kwh/m2', 'h', 'hr', 'hours'))
#: ... and of what is averaged, whatever the words of the name say: temperatures, rates, flows, ratios, humidities...
#: Those of EnergyPlus are the units with which it adds up no output (SetupOutputVariables.csv, in the installation
#: folder of the versions 9.4 to 26.2), but for two air flows of the zones until EnergyPlus 25.1
_AVERAGED_UNITS = frozenset((
    'c', 'deltac', 'k', 'w', 'kw', 'w/m2', 'w/m2-k', 'w/m2-c', 'w/m-k', 'w/k', 'k/w', 'k/m', 'w/w', 'btu/h-w', '%',
    'm/s', 'm3/s', 'l/s', 'kg/s', 'kgwater/s', 'kg/m2-s', 'kmol/s', 'umol/m2-s', 'rev/min', 'ach', '1/hr', 'pa', 'kpa',
    'lux', 'cd/m2', 'lum/w', 'ppm', 'met', 'clo', 'kgwater/kgdryair', 'kgwater/kgair', 'kg/kg', 'j/kg', 'kj/kg',
    'j/kgwater', 'j/kg-k', 'kg/m3', 'deg', 'rad', 'm2', 'a', 'v', 'ah', 'min'))
_UNIT = re.compile(r'\[([^\[\]]*)\]')
#: The name '<output>_<zone>' that the output of a zone has by default in the tables of results, when that of the zone
#: ends with a letter or a number in brackets: 'Zone Air System Sensible Heating Energy_OFFICE [A]'
_OUTPUT_OF_A_ZONE = re.compile(
    r'[^_:\[]* (energy|temperature|humidity|rate|count|hours|time|pmv|ppd|factor|ratio)_[^\[]*\[([a-z]|\d+)\]'
    r'(?:_kwh/m2)?$', re.IGNORECASE)
#: The letters that are the unit of those outputs, and not a part of the name of the zone ('Heating energy_north [J]')
_LETTERS_OF_UNITS = {'energy': 'j', 'temperature': 'ck', 'rate': 'w', 'hours': 'h', 'time': 'hs'}
#: The words of the outputs of EnergyPlus that are the state of something, although their units are those of what is
#: added up: the charge of a battery ([J]), the refrigerant of a system ([kg]), the time since something began...
_STATE_WORDS = re.compile(r'charge state|energy stored|inventory mass|accumulation mass|storage tank volume|cumulative|'
                          r'elapsed time|start time before')
#: The words of the few outputs of EnergyPlus without a unit that are numbers of times (its other ones are averages)
_COUNT_WORDS = re.compile(r'iteration count|(?<![a-z])calls(?![a-z])|cycle on count|(?<![a-z])hours(?![a-z])')
#: The words of the numbers of hours, of what is averaged and of what is added up, in the names of the outputs whose
#: units do not say it. With '_' beside them too, as in 'PPD Weighted Hours_Block1_Zone1'
_HOURS_WORDS = re.compile(r'(?<![a-z])(?:hours|time)(?![a-z])')
_AVERAGED_WORDS = re.compile(
    r'temperature|pmv|ppd|coefficient|read by the ems|opening factor|wind speed|schedule value|expectancy factor|'
    r'correction factor|activity level|zone air volume|zone floor area|humidity|fraction|efficiency|setpoint|'
    # Outputs of the ACCIS without a unit: the occupants of a zone, and the numbers of a decision, a regime or a test
    r'occupant count|window decision|customregime|z_test_|'
    r'(?<![a-z])(?:(?:flow)?rate|ratio|s?cop|s?eer)(?![a-z])|'
    # Outputs of the options and the hooks of accim: temperatures and thermal sensation votes
    r't_rm_in|tout_metric|drift(?:target|applied)|tsv_|(?<![a-z])set[_ ]')
_ADDED_UP_WORDS = re.compile(
    r'heating|cooling|energy|electricity|gas(?![a-z])|facility|district|consumption|(?<![a-z])loads?(?![a-z])')


def _unit_match(column: Any) -> Optional[re.Match]:
    """The unit in brackets of the name of a column, as a match of ``_UNIT`` in it; None if it has none.

    The key can have brackets too: the unit is the last pair, that before the frequency (which can have the name of a
    schedule) in 'OFFICE [A]:Zone Operative Temperature [C](Hourly)', and that before the key in the tables made from an
    ESO file, 'Zone Operative Temperature [C] | OFFICE [A]'. The tables of results have names without units, and with
    the zone at their end (``_OUTPUT_OF_A_ZONE``).
    """
    name = str(column)
    of_a_zone = _OUTPUT_OF_A_ZONE.match(name)
    if of_a_zone and of_a_zone.group(2).lower() not in _LETTERS_OF_UNITS.get(of_a_zone.group(1).lower(), ''):
        return None
    output = name.partition(' | ')[0]
    if output.rstrip().endswith(']'):
        name = output
    units = list(_UNIT.finditer(name))
    return ([u for u in units if name[u.end():].lstrip()[:1] in ('', '(')] or units or [None])[-1]


def _default_aggregation(column: str) -> Optional[str]:
    """How the hourly values of a column are aggregated by default ('sum' or 'mean', see
    :meth:`HourlyTablesMixin._build_default_aggregation_map`), or None if neither its unit nor its words say it."""
    text = str(column).lower()
    unit = _unit_match(text)
    # 'key:output [unit](frequency)', or 'output [unit] | key' in the tables with one column for each output
    output, _, key = text.partition(' | ')
    if output.rstrip().endswith(']'):
        text, ems = output, key.strip() == 'ems'
    else:
        ems = text.startswith('ems:')
    if unit is not None:
        # The name of the output, without its key, whose words are those of a zone or a system. The outputs of the EMS
        # have the key 'EMS', and those that have a single word after the last colon are meters ('Electricity:Facility')
        text = text[:unit.start()].strip()
        if text.startswith('ems:'):
            text = text[len('ems:'):]
        elif ' ' in text.rpartition(':')[2].strip():
            text = text.rpartition(':')[2]
        symbol = unit.group(1).strip()
        if not ems and _STATE_WORDS.search(text):
            return 'mean'
        if symbol in _ADDED_UP_UNITS:
            return 'sum'
        if symbol in _AVERAGED_UNITS:
            return 'mean'
        if not symbol and not ems:
            return 'sum' if _COUNT_WORDS.search(text) else 'mean'
    if '(h)' in text or _HOURS_WORDS.search(text):
        return 'sum'
    if _AVERAGED_WORDS.search(text):
        return 'mean'
    return 'sum' if _ADDED_UP_WORDS.search(text) else None


#: The frequency at the end of the names of the columns of a CSV file of EnergyPlus, with the schedule of the output if
#: it has one ('(Hourly:ON)'). 'Each Call' is that of the outputs with the reporting frequency 'Detailed'
_COLUMN_FREQUENCY = re.compile(
    r'\((TimeStep|Each Call|Hourly|Daily|Monthly|RunPeriod|Annual)(?::[^()]*)?\)\s*$', re.IGNORECASE)
#: The frequencies whose values cannot be split in hours, from the shortest to the longest
_LONGER_THAN_AN_HOUR = ('daily', 'monthly', 'runperiod', 'annual')
#: What can be done with the files that only have outputs of those frequencies, for the messages
_WITHOUT_HOURS = (
    "The hourly tables need the outputs of each hour: write them hourly (output_frequencies=['hourly'], or the column "
    "'frequency' of the tables of the outputs) and simulate again. get_output_df() gives the tables of the days, "
    'months or run periods of these simulations (if others of the study have hourly outputs, with the '
    'simulation_indices of these ones only).')
#: The months, as the rows of the files with monthly outputs only name them (' January')
_MONTHS = ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october',
           'november', 'december')
#: Two columns of the tables made from the outputs of days, months and run periods, which only their aggregation uses:
#: the number of the simulation of each row (it tells apart those with the same parameters) and the hours that it lasts
_REPETITION, _HOURS = '_accim_repetition', '_accim_hours'
#: The records of an ESO file with the time of the values that come after them, by the frequency of these
_ESO_TIMES = {'3': 'daily', '4': 'monthly', '5': 'runperiod', '6': 'annual'}


class LongerOutputsError(ValueError):
    """The files of the simulations only have outputs of longer periods than those of the table: of days, months or run
    periods for an hourly table, for instance."""


#: The key of the attrs of the results with their hourly values that has the start date of each simulation
_START_DATES = 'start_dates_of_the_hourly_values'


class _HourlyOutputs(dict):
    """The hourly values of the outputs of a simulation, ``{name of the column: values}``, with the start date of its
    hourly table (:func:`_start_date_of`; None if its file does not say it, with the reason)."""
    start_date: Union[str, tuple, None] = None
    start_date_error: Optional[str] = None

    def read_start_date(self, stamps: pd.Series, path: str) -> '_HourlyOutputs':
        """Take the start date from the dates of the rows of the file."""
        try:
            self.start_date = _start_date_of(stamps)
        except (IndexError, ValueError) as error:
            self.start_date_error = f"'{path}' ({type(error).__name__}: {error})"
        return self


def _column_frequency(column: Any) -> Optional[str]:
    """The frequency of a column of a CSV file of EnergyPlus, in lower case, or None if its name does not say it."""
    match = _COLUMN_FREQUENCY.search(str(column))
    return match.group(1).lower() if match else None


def _date_column(columns: Any) -> Optional[str]:
    """The column with the dates of the rows of a CSV file of EnergyPlus ('Date/Time'), or None without it."""
    return next((column for column in columns if str(column).strip().lower() == 'date/time'), None)


def _ends_of_hours(stamps: pd.Series) -> pd.Series:
    """Which rows of a CSV file end an hour, from their dates (' 07/01  00:10:00' does not, ' 07/01  01:00:00' does)."""
    # Without the methods of the strings of pandas, slower than reading the file
    return pd.Series([':' not in text or text.rstrip().endswith(':00:00') for text in map(str, stamps.tolist())],
                     index=stamps.index, dtype=bool)


def _has_29_february(stamps: pd.Series) -> bool:
    """Whether the dates of the rows of a file have those of a 29 February."""
    return any(text.lstrip().startswith('02/29') for text in map(str, stamps.tolist()))


def _start_date_of(stamps: pd.Series) -> Union[str, tuple]:
    """The start date of the hourly table of a simulation, from the dates of the rows of its file, in the order of the
    simulation: the end of its first hour, with its year, if all the dates have it, or that of :func:`_ends_of_periods`.

    If its hours do not all follow each other (those of several run periods), it is the start date of each stretch of
    them and its number of hours: ``(('2023-07-01 01', 72), ('2023-12-28 01', 168))``.

    :raises ValueError: If the dates are not those of hours (' 07/01  01:00:00').
    """
    return _start_date_of_texts(tuple(map(str, stamps.tolist())))


@lru_cache(maxsize=8)  # (the simulations of a study have the same dates, and reading them took longer than the files)
def _start_date_of_texts(stamps: Tuple[str, ...]) -> Union[str, tuple]:
    """The start date of :func:`_start_date_of`, from the texts of the dates."""
    hours = [text.replace('T', ' ').split()
             for (text, ends) in zip(stamps, _ends_of_hours(pd.Series(stamps, dtype=object))) if ends]
    if not hours or any(len(hour) != 2 for hour in hours):
        raise ValueError(f'its first date is not that of an hour: {stamps[0]!r}' if stamps else 'it has no rows')
    first = [row for row in range(len(hours)) if row == 0 or hours[row][0] != hours[row - 1][0]]
    days = [tuple(int(part) for part in hours[row][0].replace('-', '/').split('/')) for row in first]
    if all(len(day) == 3 and day[0] > 0 for day in days):
        dates = [datetime(*day) for day in days]
    else:  # (in the files with the dates of ISO 8601, the year of the sizing periods is 0000)
        dates = _ends_of_periods([day[-2:] for day in days], [24] * len(days), None, in_order=True)
    dates = np.repeat(np.array(dates, dtype='datetime64[h]'), np.diff([*first, len(hours)])) \
        + np.array([int(time.split(':')[0]) for (_, time) in hours])
    starts = [0, *(np.flatnonzero(np.diff(dates).astype(int) != 1) + 1).tolist()]
    stretches = tuple((str(dates[start]).replace('T', ' '), end - start)
                      for (start, end) in zip(starts, [*starts[1:], len(hours)]))
    return stretches[0][0] if len(stretches) == 1 else stretches


def _start_date_of_environments(environments: Iterable) -> Union[str, tuple, None]:
    """The start date (:func:`_start_date_of`) of the hours of some environments of a simulation
    (``simulation_csv.Environment``), one after the other; None without environments."""
    from accim.data.postprocessing import simulation_csv

    environments = list(environments)
    stamps = [f'{month}/{day} {hour}:00:00' for environment in environments
              for (month, day) in simulation_csv.days_of(environment) for hour in range(1, 25)]
    years = simulation_csv.years_of(environments) or {}
    if stamps and len(years) == len(environments):
        stamps = _with_years(stamps, np.repeat(np.concatenate(list(years.values())), 24))
    return _start_date_of(pd.Series(stamps)) if stamps else None


def _with_years(stamps: Iterable, years: Any) -> List[str]:
    """The dates of the rows of several run periods, which have no year, with it ('2023/07/01  01:00:00').

    :param stamps: The dates, in the order of the simulation.
    :param years: The year of each one, counted from any (``simulation_csv.years_of``). That of the first one is the one
        of :func:`_first_year`.
    """
    (stamps, years) = ([str(stamp).strip() for stamp in stamps], np.asarray(years))
    first = _first_year([_month_and_day(stamp) for stamp in stamps], [24] * len(stamps), years - years[0]) - years[0]
    return [f'{first + year}/{stamp}' for (stamp, year) in zip(stamps, years.tolist())]


def _has_years(stamps: pd.Series) -> bool:
    """Whether the dates of the rows of a CSV file have the year (' 2022-07-01T01:00:00'): that with the ISO 8601 format
    of the object ``OutputControl:Timestamp`` (EnergyPlus 25.1 or later)."""
    return re.match(r'\s*\d{4}-', str(stamps.iloc[0])) is not None


def _last_values(cell: Any, number: int, total: Optional[int]) -> Any:
    """The last values of a cell with a list or its text ('[1.0, 2.0]'), if it has the total, or whatever it has if this
    is None; or the cell as it is."""
    if isinstance(cell, str):
        values = cell.strip()[1:-1].split(',')
        return f"[{','.join(values[-number:])}]" if len(values) == (total or len(values)) else cell
    return cell if is_empty_cell(cell) or len(cell) != (total or len(cell)) else cell[-number:]


def _without_sizing_periods(table: pd.DataFrame, csv_path: str) -> pd.DataFrame:
    """The rows of the run periods of the table of a CSV file of EnergyPlus, in the order of their dates, without those
    of its sizing periods (``Run Simulation for Sizing Periods`` of the ``SimulationControl``).

    EnergyPlus writes the rows of a file in the order of their dates, so the design days out of the run period are
    before and after it, January is before October in a run period that goes over the end of the year, and the run
    periods are not in the order of the simulation. The eio file of the simulation, beside the CSV file, says which
    environments were simulated; without it, the design days are told from the rows, if their hours do not follow each
    other (:func:`accim.data.postprocessing.simulation_csv.run_period_rows`). A file without outputs of hours or
    timesteps, which gives no hourly table, is returned as it is.

    The dates of several run periods are returned with their years (:func:`_with_years`), if the eio file says them. A
    file whose dates have the year (:func:`_has_years`) has that of the sizing periods, 0000, in rows of their own.
    """
    from accim.data.postprocessing import simulation_csv

    dates = _date_column(table.columns)
    if dates is None or table.empty or {_column_frequency(column) for column in table.columns
                                        if column != dates} <= set(_LONGER_THAN_AN_HOUR):
        return table
    eio_path = os.path.splitext(csv_path)[0] + '.eio'
    environments = simulation_csv.read_environments(eio_path) if os.path.isfile(eio_path) else []
    with_years = _has_years(table[dates])
    run_periods = [environment for environment in environments if not environment.sizing]
    if environments and not with_years:
        extra = [sizing for sizing in environments if sizing.sizing
                 and not any(run.start <= sizing.start <= sizing.end <= run.end for run in run_periods)]
        with_periods = any(_column_frequency(column) in ('monthly', 'runperiod', 'annual') for column in table.columns)
        # (the eio file may be that of another simulation)
        in_order = len(run_periods) == 1 and run_periods[0].start <= run_periods[0].end \
            and not simulation_csv.repeats_dates(run_periods[0]) and _are_its_days(table[dates], run_periods[0])
        if in_order and not extra and not (with_periods and len(run_periods) < len(environments)):
            # No design days, or their rows have the values of the run period, simulated after them
            return table
    elif not environments and not with_years and _hours_follow_each_other(table[dates]):
        return table
    kept = simulation_csv.run_period_rows(table[dates], environments,
                                          left_out=simulation_csv.have_schedules(table.columns))
    if len(kept) == 0 or (environments and not run_periods):
        warnings.warn(f"The model of '{csv_path}' does not simulate its run period (Run Simulation for Weather "
                      "File Run Periods, in its SimulationControl): the hourly table has its sizing periods.",
                      UserWarning, stacklevel=find_stack_level())
        return table
    if not environments and np.array_equal(kept.index, np.arange(len(table))):
        return table
    _tell_the_notes(kept, csv_path)
    table = table.iloc[kept.index.to_numpy()].reset_index(drop=True)
    if 'year' in kept.columns and not with_years:
        table[dates] = _with_years(table[dates], kept['year'])
    # A design day on a day of the run period leaves the values of its month and of its run period in the file
    for (ends, frequencies) in (('ends_month', ('monthly',)), ('ends_run_period', ('runperiod', 'annual'))):
        columns = [column for column in table.columns if _column_frequency(column) in frequencies]
        if columns:
            table.loc[~kept[ends].to_numpy(), columns] = np.nan
    return table


def _are_its_days(stamps: pd.Series, environment: Any) -> bool:
    """Whether the first and the last rows of a file, in the order of the dates, are of the first and the last days of
    an environment; True if their dates are not read."""
    days = [_month_and_day(stamps.iloc[position]) for position in (0, -1)]
    return any(None in day for day in days) or days == [environment.start, environment.end]


def _tell_the_notes(rows: pd.DataFrame, path: str) -> None:
    """Tell what could not be found out about the rows of the run periods of a file (``run_period_rows()``)."""
    if rows.attrs.get('notes'):
        warnings.warn(f"The hourly table has the rows of the run periods of '{path}', but "
                      f"{'; '.join(rows.attrs['notes'])}.", UserWarning, stacklevel=find_stack_level())


def _several_run_periods(path: str) -> list:
    """The environments of the simulation of an ESO file (``simulation_csv.Environment``), from the eio file beside it,
    if several of them are run periods; or an empty list."""
    from accim.data.postprocessing import simulation_csv

    eio_path = os.path.splitext(path)[0] + '.eio'
    environments = simulation_csv.read_environments(eio_path) if os.path.isfile(eio_path) else []
    return environments if sum(not environment.sizing for environment in environments) > 1 else []


def _rows_of_the_run_periods(outputs: pd.DataFrame, environments: list, path: str) -> pd.DataFrame:
    """The outputs of the run periods of an ESO file, one after the other, from those of all the environments of its
    simulation, whose index has the dates of the rows; with their years (:func:`_with_years`), if the eio file says
    them."""
    from accim.data.postprocessing import simulation_csv

    kept = simulation_csv.run_period_rows(outputs.index, environments,
                                          left_out=simulation_csv.have_schedules(outputs.columns))
    _tell_the_notes(kept, path)
    outputs = outputs.iloc[kept.index.to_numpy()]
    if 'year' in kept.columns and len(outputs):
        outputs = outputs.set_axis(_with_years(outputs.index, kept['year']), axis=0)
    return outputs


def _hours_follow_each_other(stamps: pd.Series) -> bool:
    """Whether the rows of a file that end an hour are as many as the hours from its first date to its last one; True
    if they are not dates of hours."""
    ends = _ends_of_hours(stamps)
    parts = [re.match(r'\s*(\d{1,2})/(\d{1,2})\s+(\d{1,2}):', str(stamps.iloc[position])) for position in (0, -1)]
    if not all(parts):
        return True
    try:
        (first, last) = [pd.Timestamp(2024, int(part.group(1)), int(part.group(2))) for part in parts]
    except ValueError:
        return True
    days = (last - first).days
    # 28 February is followed by 1 March in the years that are not leap years
    if first <= pd.Timestamp(2024, 2, 28) and last >= pd.Timestamp(2024, 3, 1) and not _has_29_february(stamps):
        days -= 1
    first_hour = int(parts[0].group(3)) + (0 if ends.iloc[0] else 1)
    return int(ends.sum()) == days * 24 + int(parts[1].group(3)) - first_hour + 1


def _hourly_values(table: pd.DataFrame, columns: List[str], what: str) -> pd.DataFrame:
    """The values of each hour of some columns of the table of a file of EnergyPlus, with its dates.

    EnergyPlus writes a row for each period of the shortest frequency of the outputs of a file, and the values of the
    outputs with a longer one in the last row of each of their periods. So the rows of a file with the outputs of each
    timestep are not hours: those of each hour give one, with the sum of the energy and of the numbers of hours, the
    average of the other outputs of each timestep (:func:`_default_aggregation`) and the values of the outputs of
    each hour, day, month or run period that end in it. Until 2026-12-29 each row was taken for an hour, whatever it
    was. If the dates of the file are those in which each value begins (``OutputControl:Timestamp``), the row of each
    hour is its first one, and the values of a day, and those of a month or a run period on its last day, are in the
    first row of the day: here they are in its last hour, as those of the other files (:func:`_weight_the_averages`
    counts the hours that they last from there).

    :param what: The file, for the messages.
    :raises ValueError: If the file has no values of hours nor of timesteps.
    """
    from accim.data.postprocessing import simulation_csv

    dates = _date_column(table.columns)
    frequencies = {column: _column_frequency(column) for column in table.columns if column != dates}
    if frequencies and set(frequencies.values()) <= set(_LONGER_THAN_AN_HOUR):
        raise LongerOutputsError(
            f"{what} has the values of {', '.join(sorted(set(frequencies.values())))} outputs only, which cannot be "
            f'split in hours. {_WITHOUT_HOURS}')
    if dates is None or table.empty:
        return table
    ends = _ends_of_hours(table[dates])
    at_beginning = simulation_csv.are_beginnings(table[dates])
    of_days = [column for column in columns if frequencies.get(column) in _LONGER_THAN_AN_HOUR]
    if ends.all():
        return table.assign(**table[of_days].shift(23)) if at_beginning else table
    detailed = [column for column in columns if frequencies.get(column) == 'each call']
    timestep = [column for column in columns if frequencies.get(column) in (None, 'timestep')]
    longer = [column for column in columns if column not in detailed and column not in timestep]
    if detailed:
        if len(detailed) == len(columns):
            raise ValueError(f'{what} has the outputs of each call of EnergyPlus (the reporting frequency Detailed) '
                             f'only, whose rows do not last the same: write them hourly and simulate again.')
        warnings.warn(f'The outputs with the reporting frequency Detailed are left out of the hourly table, since '
                      f'their rows do not last the same: {detailed[:5]}{"..." if len(detailed) > 5 else ""}.',
                      UserWarning, stacklevel=find_stack_level())
    if timestep:
        warnings.warn(
            'The files have outputs of each timestep: in the hourly table, those outputs have the values of each hour '
            '(the sum of the energy and of the numbers of hours, and the average of the others).', UserWarning,
            stacklevel=find_stack_level())
    hours = table.groupby((ends if at_beginning else ends.shift(fill_value=False)).cumsum().to_numpy(), sort=False)
    added_up = [column for column in timestep if (_default_aggregation(column) or 'sum') == 'sum']
    averaged = [column for column in timestep if column not in added_up]
    parts = [hours[[dates, *longer]].first() if at_beginning else hours[[dates, *longer]].last()]
    if at_beginning:
        parts[0][of_days] = parts[0][of_days].shift(23)
    if added_up:
        parts.append(hours[added_up].sum(min_count=1))
    if averaged:
        parts.append(hours[averaged].mean())
    return pd.concat(parts, axis=1).reset_index(drop=True)


def _month_and_day(stamp: Any) -> Tuple[Optional[int], Optional[int]]:
    """The month and the day in which a period ends, from the date of its row: (7, 31) for ' 07/31  24:00:00' and for
    ' 07/31', (7, None) for ' July', and (None, None) for 'simdays=365' (a run period, in the files of ReadVarsESO)."""
    match = re.match(r'\s*(?:\d{4}[/-])?(\d{1,2})[/-](\d{1,2})', str(stamp))
    if match:
        return int(match.group(1)), int(match.group(2))
    name = str(stamp).strip().lower()
    return (_MONTHS.index(name) + 1 if name in _MONTHS else None), None


def _first_year(days: list, hours: Any, years: Any) -> int:
    """The year of the first date of a file without years: the first of 2023, 2022, 2021 and 2024 with which the years
    of the simulation with a 29 February are leap years, and those that go from 28 February to 1 March are not (2023 if
    none is so).

    :param days: The month and the day of each row (:func:`_month_and_day`), and ``hours``, those that it lasts.
    :param years: The year of each row, counted from that of the first one.
    """
    leap = {}
    for (row, ((month, day), length, number)) in enumerate(zip(days, hours, years)):
        if month == 2 and (day == 29 or (day is None and length == 29 * 24)):
            leap[number] = True
        elif month == 3 and row and days[row - 1] in ((2, 28), (2, None)):
            # In the year after that of the beginning, EnergyPlus counts 29 February with March
            leap.setdefault(number, day is None and length == 32 * 24)
    return next((first for first in (2023, 2022, 2021, 2024)
                 if all(((first + number) % 4 == 0) == has_it for (number, has_it) in leap.items())), 2023)


def _ends_of_periods(days: list, hours: Any, year: Optional[int], in_order: bool,
                     years: Any = None) -> List[pd.Timestamp]:
    """The dates in which some periods end, from their months and days (:func:`_month_and_day`) and the hours that they
    last: the files have no years.

    The first date is of the year given or, without it, of that of :func:`_first_year`. The others are of the ``years``
    given, counted from that one; without them, if the rows are ``in_order``, there is another year after each December.
    """
    days = [(month or 12, day) for (month, day) in days]
    if years is None:
        years = [0] * len(days)
        for row in range(1, len(days)):
            (month, day), (month_before, day_before) = days[row], days[row - 1]
            next_year = in_order and (month, day or 31) < (month_before, day_before or 31)
            years[row] = years[row - 1] + int(next_year)
    if year is None:
        year = _first_year(days, hours, years)
    ends = []
    for ((month, day), number) in zip(days, years):
        first = pd.Timestamp(year + number, month, 1)
        if day is not None and day > first.days_in_month:
            raise ValueError(f'The simulation has a 29 February, and {first.year} (from start_date) has not: give the '
                             f'start_date of a leap year, or none.')
        ends.append(first + pd.Timedelta(days=(day or first.days_in_month) - 1))
    return ends


def _ends_of_shorter_periods(days: list, shorter: list) -> Optional[List[pd.Timestamp]]:
    """The dates in which some periods end, from those of the periods of a shorter frequency of the same file (each with
    its month and day, and its date), since they end with one of them; None if they do not."""
    ends, position = [], len(shorter)
    for (month, day) in reversed(days):
        for position in range(position - 1, -1, -1):
            ((other_month, other_day), end) = shorter[position]
            if month is None or (month == other_month and (day is None or other_day in (day, None))):
                ends.append(end)
                break
        else:
            return None
    return ends[::-1]


def _months_by_environment(table: pd.DataFrame, csv_path: str,
                           only_run_period: bool) -> Tuple[pd.DataFrame, Optional[list]]:
    """The rows of a CSV file with the outputs of months or of run periods only, and the environments of its simulation;
    the table of another file, and None.

    EnergyPlus writes the rows of a file in the order of the days in which their periods end, whatever their
    environment, and in these files it only names the month: a design day of 15 July is a row ' July' before the ' July'
    of the run period. The eio file of the simulation, beside the CSV file, says which days they are
    (:func:`accim.data.postprocessing.simulation_csv.read_simulation_csv`); without it, the months of a run period that
    goes over the end of the year are put in their order.

    :raises ValueError: If the rows are of several environments and there is not such an eio file.
    """
    from accim.data.postprocessing import simulation_csv

    dates = _date_column(table.columns)
    days = [_month_and_day(stamp) for stamp in table[dates]] if dates is not None else []
    if not days or any(month is None or day is not None for (month, day) in days):
        return table, None
    months = [month for (month, _) in days]
    eio_path = os.path.splitext(csv_path)[0] + '.eio'
    environments = simulation_csv.read_environments(eio_path) if os.path.isfile(eio_path) else []
    if environments and simulation_csv.are_the_environments(table[dates], environments):
        return table, environments
    gaps = [row for row in range(len(months)) if months[row] != months[row - 1] % 12 + 1]
    run_periods = max((table[column].count() for column in table.columns if _column_frequency(column) == 'runperiod'),
                      default=0)
    if only_run_period and (len(set(months)) < len(months) or len(gaps) > 1 or run_periods > 1):
        raise ValueError(
            f"The rows of the CSV file '{csv_path}' are of several environments (the design days that the model "
            'simulates, or several run periods), which are not told apart without the eio file of its simulation, '
            "beside it: keep the '.eio' files (sim_files_extensions), write daily outputs, or do not simulate the "
            'sizing periods (SimulationControl).')
    if len(gaps) == 1:
        # A run period that goes over the end of the year, whose last months are the first rows
        table = pd.concat([table.iloc[gaps[0]:], table.iloc[:gaps[0]]])
    return table, environments


def _periods_of_the_csv_file(table: pd.DataFrame, csv_path: str, columns: List[str],
                             only_run_period: bool) -> Tuple[list, List[str]]:
    """The values of some outputs of days, months and run periods of a CSV file of EnergyPlus, for
    :func:`_rows_of_periods`, and what could not be known about its rows.

    The outputs with the reporting frequency Annual are read as those of the run period.

    :param table: The table of the file.
    :param csv_path: The file, whose eio file, beside it, says which environments were simulated.
    :param columns: The outputs.
    :raises ValueError: If the dates of the rows are not read, or if they are of sizing periods only.
    """
    from accim.data.postprocessing import simulation_csv

    (table, environments) = _months_by_environment(table, csv_path, only_run_period)
    dates = _date_column(table.columns)
    parts, notes = [], []
    for frequency in _LONGER_THAN_AN_HOUR:
        outputs = [column for column in columns if _column_frequency(column) == frequency]
        if not outputs:
            continue
        source_frequency = 'runperiod' if frequency == 'annual' else frequency
        numbers = {column: f'{number}({source_frequency})' for (number, column) in enumerate(outputs)}
        simulation = simulation_csv.read_simulation_csv(
            csv_path, source_frequency, only_run_period=only_run_period, environments=environments,
            table=table[([] if dates is None else [dates]) + outputs].rename(columns={dates: 'Date/Time', **numbers}))
        hours = simulation.rows[simulation_csv.HOURS]
        if source_frequency != 'runperiod' or hours.notna().all():
            notes.extend(simulation.notes)  # (those of a run period whose days are not known do not change its values)
        parts.append((simulation.rows['Date/Time'].tolist(), hours.tolist(),
                      simulation.rows[list(numbers.values())].set_axis(outputs, axis=1),
                      simulation.years, simulation.run_periods))
    return parts, list(dict.fromkeys(notes))


def _periods_of_the_eso_file(frames: dict, eso_path: str, only_run_period: bool) -> list:
    """The values of the outputs of days, months and run periods of an ESO file, for :func:`_rows_of_periods`.

    The file says the environment and the days of each value. The values of an environment come after its record
    (``1,<name>...``), the last one that of the run period (the eio file beside it says if there are others); and those
    of each day, month or run period, after a record with the number of its last day in the environment (``4,34, 7``, a
    month that ends on the 34th day).

    :param frames: The outputs by frequency, with the dates of their rows in the index, of all the environments.
    :raises ValueError: If the outputs do not have a value for each period of the file.
    """
    from accim.data.postprocessing import simulation_csv

    periods = {frequency: [] for frequency in _ESO_TIMES.values()}
    (environment, in_data, last_days) = (-1, False, {})
    with open(eso_path, encoding='latin-1') as lines:
        for line in lines:
            if not in_data:
                in_data = line.startswith('End of Data Dictionary')
                continue
            fields = line.split(',', 2)
            if fields[0] == '1':
                (environment, last_days) = (environment + 1, {})
            elif fields[0] in _ESO_TIMES:
                frequency = _ESO_TIMES[fields[0]]
                # (the record of the annual outputs has the year)
                last_day = 365 if frequency == 'annual' else int(fields[1])
                periods[frequency].append((environment, 24.0 * (last_day - last_days.get(frequency, 0)), last_day))
                last_days[frequency] = last_day
    environments = _several_run_periods(eso_path) if only_run_period else []
    (years, repeated) = (None, {})
    if len(environments) == environment + 1:
        kept = {number for (number, each) in enumerate(environments) if not each.sizing}
        (years, repeated) = (simulation_csv.years_of(environments), simulation_csv.repeated_run_periods(environments))
    else:
        kept = {environment} if only_run_period else set(range(environment + 1))
    parts = []
    for (frequency, frame) in frames.items():
        if len(frame) != len(periods[frequency]):
            raise ValueError(f"The {frequency} outputs of the ESO file '{eso_path}' have {len(frame)} values, and it "
                             f'has {len(periods[frequency])} periods: they may have a schedule of their own. Read the '
                             f"CSV file (file_source='csv').")
        rows = [row for (row, (number, *_)) in enumerate(periods[frequency]) if number in kept]
        (numbers, hours, last_days) = zip(*(periods[frequency][row] for row in rows)) if rows else ((), (), ())
        parts.append((
            [str(stamp) for stamp in frame.index[rows]], hours, frame.iloc[rows],
            years and np.array([years[number][min(day, len(years[number])) - 1]
                                for (number, day) in zip(numbers, last_days)]),
            np.array(numbers) if repeated else None))
    return parts


def _rows_of_periods(parts: list, year: Optional[int] = None, in_order: bool = True) -> pd.DataFrame:
    """The outputs of days, months and run periods of a file of EnergyPlus in one table: a row for each day, for each
    month and for each run period, with the date in which it ends ('datetime'), the hours that it lasts and, if some
    dates are of several run periods, its run period (``_REPETITION``; 0 otherwise).

    :param parts: For each frequency, from the shortest to the longest, the dates of its rows as the file has them, the
        hours that each one lasts (NaN if they are not known), the values, and the year and the run period of each one,
        or None (``years`` and ``run_periods`` of ``simulation_csv.SimulationRows``).
    :param year: The year of the first row, or None: that of the file or, without it, that of :func:`_first_year`.
    :param in_order: Whether the rows are in the order of the time (without those of the design days).
    """
    tables, shorter, first = [], [], None
    for (stamps, hours, values, years, run_periods) in parts:
        days = [_month_and_day(stamp) for stamp in stamps]
        if years is not None and len(years):
            if first is None:
                first = int(years[0])
                if year is None:
                    # (the dates of ISO 8601 have their year; the others are counted from that of the first run period)
                    year = first if first > 1000 else _first_year(days, hours, years - first)
            ends = _ends_of_periods(days, hours, year, in_order=in_order, years=(years - first).tolist())
        else:
            ends = _ends_of_shorter_periods(days, shorter) if shorter else None
            if ends is None:
                ends = _ends_of_periods(days, hours, year, in_order=in_order)
        shorter = shorter or list(zip(days, ends))
        rows = values.reset_index(drop=True)
        rows.insert(0, _HOURS, pd.Series(hours, dtype=float).fillna(1.0))
        rows.insert(0, 'datetime', ends)
        rows.insert(0, _REPETITION, 0 if run_periods is None else run_periods)
        tables.append(rows)
    return pd.concat([rows for rows in tables if len(rows)] or tables, ignore_index=True)


def _weight_the_averages(aggregated: pd.DataFrame, table: pd.DataFrame, aggregation_map: dict, simulations: List[str],
                         rows: np.ndarray) -> None:
    """Give each value of the outputs of days, months and run periods the weight of the hours that it lasts, in the
    averages of an aggregated table: their plain mean takes the 3 days of June of a run period for a month like July.

    The tables made from those outputs alone have the hours of each row (``_HOURS``). In an hourly table, the value of a
    longer period is in the last of its hours, so it lasts the rows of its simulation after the previous value (that of
    a day, 24 at most: an output with a schedule of its own has no values in the days in which that is 0). The averages
    of the outputs that are added up (the mean energy of a month, with ``agg_funcs``) stay as they are.

    :param aggregated: The aggregated table, before its groups become columns, which is changed in place.
    :param table: The table that it was made from.
    :param aggregation_map: How each column was aggregated.
    :param simulations: The columns of the table that tell its simulations apart.
    :param rows: The position, in the aggregated table, of the group of each row.
    """
    with_hours = _HOURS in table.columns
    averages = [(column if aggregated.columns.nlevels == 1 else (column, 'mean'), column)
                for (column, how) in aggregation_map.items()
                if (how == 'mean' or (isinstance(how, (list, tuple)) and 'mean' in how))
                and (with_hours or _column_frequency(column) in _LONGER_THAN_AN_HOUR)
                and _default_aggregation(column) != 'sum']
    if not averages:
        return
    # The rows of each simulation one after another, in the order of their dates, and the first one of each simulation
    simulation = table.groupby(simulations, dropna=False, observed=True).ngroup().to_numpy() if simulations \
        else np.zeros(len(table), dtype=int)
    order = np.argsort(table['datetime'].to_numpy(), kind='stable')
    order = order[np.argsort(simulation[order], kind='stable')]
    (simulation, rows) = (simulation[order], rows[order])
    first = np.searchsorted(simulation, simulation)
    for (name, column) in averages:
        values = table[column].to_numpy()[order]
        ends = np.flatnonzero(pd.notna(values))
        hours = table[_HOURS].to_numpy()[order][ends] if with_hours \
            else ends - np.maximum(np.append(-1, ends[:-1]), first[ends] - 1)
        if not with_hours and _column_frequency(column) == 'daily':
            hours = np.minimum(hours, 24)
        groups = pd.DataFrame({'hours': hours, 'total': values[ends] * hours}).groupby(rows[ends])
        # (the plain mean of values that last the same is right, to the last digit)
        sums = groups.sum()[groups['hours'].nunique() > 1]
        aggregated.iloc[sums.index, aggregated.columns.get_loc(name)] = (sums['total'] / sums['hours']).to_numpy()


class HourlyTablesMixin:
    """The tables of the hourly results and their aggregations (a base of ``SimulationBase``)."""

    @staticmethod
    def _format_split_group_key(value: Any) -> str:
        try:
            if pd.isna(value):
                return 'uncategorized'
        except (TypeError, ValueError):
            pass
        text = str(value).strip()
        return text if len(text) > 0 else 'uncategorized'

    def _discard_time_series_tables(
        self,
        source: Literal['parametric', 'optimisation'],
        keep_hourly: bool = False,
    ) -> None:
        """Discard the hourly table of the previous results, and the tables aggregated from it.

        ``get_output_df`` (and the monthly, daily and run period methods) aggregates the hourly table that it finds:
        that of other results would be taken for that of the new ones.

        :param source: 'parametric' or 'optimisation', the results that were replaced.
        :param keep_hourly: True when the hourly table was replaced too, so only the aggregated ones are discarded.
        """
        prefix = 'outputs_param_simulation' if source == 'parametric' else 'outputs_optimisation'
        frequencies = ['monthly', 'daily', 'runperiod'] + ([] if keep_hourly else ['hourly'])
        for frequency in frequencies:
            setattr(self, f'{prefix}_{frequency}', None)
        if not keep_hourly:
            setattr(self, f'{prefix}_hourly_by_category', None)
        setattr(self, f'{prefix}_aggregated_by_category', {})
        self._invalidate_normalized_df_types(df_types=[f'{source}_{frequency}' for frequency in frequencies])

    @staticmethod
    def _hourly_selection(**arguments) -> dict:
        """The arguments that choose the content of an hourly table, so that two selections can be compared."""
        selection = {}
        for name, value in arguments.items():
            if value is not None and name in ('epw_filter', 'simulation_indices', 'output_columns'):
                value = [value] if isinstance(value, str) else list(value)
            selection[name] = value
        return selection

    def _note_hourly_selection(self, source: Literal['parametric', 'optimisation'], selection: dict) -> None:
        """Keep the selection of the hourly table that has just been made, with the table that it is of."""
        name = 'outputs_param_simulation_hourly' if source == 'parametric' else 'outputs_optimisation_hourly'
        notes = dict(getattr(self, '_hourly_table_notes', None) or {})
        notes[source] = {'table': getattr(self, name), 'selection': selection, 'made_to_aggregate': False}
        self._hourly_table_notes = notes

    def _simulations_of_the_table(
        self,
        source: Literal['parametric', 'optimisation'],
        epw_filter: Union[str, List[str]] = None,
        simulation_indices: Optional[List[int]] = None,
        only_pareto_optimal: bool = False,
    ) -> pd.DataFrame:
        """The rows of the results of the simulations that the filters of a table choose, without those that failed.

        :raises ValueError: If the filters leave none.
        """
        results = self.outputs_param_simulation if source == 'parametric' else self.outputs_optimisation
        source_df = self._without_failed_simulations(results).copy()
        if simulation_indices is not None:
            source_df = source_df.loc[simulation_indices]
        else:
            if only_pareto_optimal and 'pareto-optimal' in source_df.columns:
                source_df = source_df[source_df['pareto-optimal']]
            if epw_filter is not None:
                if isinstance(epw_filter, str):
                    epw_filter = [epw_filter]
                epw_mask = source_df['epw'].astype(str).apply(
                    lambda x: any((f.lower() in x.lower() for f in epw_filter)))
                source_df = source_df[epw_mask]
        if source_df.empty:
            filters = 'epw_filter or simulation_indices' if source == 'parametric' \
                else 'only_pareto_optimal, epw_filter, or simulation_indices'
            raise ValueError(f'The applied filters resulted in an empty selection. Relax {filters}.')
        return source_df

    def _names_of_the_parameters(self, source: Literal['parametric', 'optimisation']) -> Optional[list]:
        """The names of the parameters of some results: those of the study of the session or, if the results are of
        another one, those that they say. None if nothing says them, as in a session that only loaded a CSV file."""
        results = getattr(self, 'outputs_param_simulation' if source == 'parametric' else 'outputs_optimisation', None)
        said = (getattr(results, 'attrs', None) or {}).get('parameters_names')
        of_session = None
        if getattr(self, 'parameters_list', None) is not None:
            of_session = names_of_the_values(self.parameters_list)
        elif hasattr(getattr(self, 'problem', None), 'names'):
            # An error is not hidden: without the inputs, the aggregation would mix the simulations
            of_session = self.problem.names('inputs')
        if said is not None and (of_session is None or set(of_session) != set(said) - {'idf'}):
            return list(said)
        return None if of_session is None else list(of_session)

    def _parameters_of_results_without_names(self, source_df: pd.DataFrame) -> list:
        """The parameters of accim in some parametric results that do not say which of their columns are the
        parameters, with a warning that says which columns the tables leave out."""
        known = params_dicts.study_parameter_names(self, source_df)
        # (the tables have 'epw', 'idf', 'pareto-optimal' and the categories, and the others are of the simulations)
        others = {'epw', 'idf', 'pareto-optimal', 'output_dir', 'simulation_directory', 'simulation_output_csv_path',
                  'simulation_error', 'violation', *identify_hourly_columns(source_df),
                  *self._get_configured_category_columns()}
        names = [column for column in source_df.columns if column in known]
        left_out = [column for column in source_df.columns if column not in known | others]
        if left_out:
            shown = f"{left_out[:10]}{' and others' if len(left_out) > 10 else ''}"
            of_accim = f'those with the names of parameters of accim ({names})' if names else 'none of them'
            warnings.warn(
                'The results do not say which of their columns are the parameters, as those of a CSV file: the table '
                f'has {of_accim}, and leaves out {shown}. If some of these are parameters, load the results with '
                'load_outputs_parametric(..., parameters_names=[...]), with the names of all the parameters, or from '
                'their pickle (.pkl) or JSON file, which say them.',
                UserWarning,
                stacklevel=find_stack_level(),
            )
        return names

    def _summary_columns_of_the_table(self, source: Literal['parametric', 'optimisation'],
                                      source_df: pd.DataFrame) -> list:
        """The columns of the results that a table repeats in each row (``include_summary_columns``): the parameters,
        'epw', 'idf', 'pareto-optimal' and the categories. All of them, in the results of an optimisation that do not
        say which of their columns are the parameters."""
        names = self._names_of_the_parameters(source)
        if names is None and source == 'parametric':
            names = self._parameters_of_results_without_names(source_df)
        if names is not None:
            columns = [c for c in names if c in source_df.columns]
        else:
            _known_non_param = {'epw', 'pareto-optimal', 'simulation_output_csv_path', 'simulation_directory'}
            columns = [c for c in source_df.columns if c not in _known_non_param
                       and (not source_df[c].apply(lambda x: isinstance(x, (list, tuple))).any())]
        for extra_col in ['epw', 'idf', 'pareto-optimal']:
            if extra_col in source_df.columns and extra_col not in columns:
                columns.append(extra_col)
        for category_col in self._get_configured_category_columns():
            if category_col in source_df.columns and category_col not in columns:
                columns.append(category_col)
        return columns

    def _hourly_table_to_aggregate(
        self,
        source: Literal['parametric', 'optimisation'],
        selection: dict,
        build: Any,
    ) -> Optional[pd.DataFrame]:
        """The hourly table that ``get_output_df`` aggregates: the one that is there, if it is what the call asks for,
        or one made with the selection of the call.

        The table that the user made (``get_hourly_df``), loaded or assigned answers the calls without filters and those
        with its filters. For other filters, another table is made, and that of the user is left as it was. The one that
        an earlier aggregation made only answers the calls with the same arguments.

        :param source: 'parametric' or 'optimisation'.
        :param selection: the selection of the call, from ``_hourly_selection``.
        :param build: function that makes the hourly table of the selection; its argument says whether in kWh/m2.
        """
        prefix = 'outputs_param_simulation' if source == 'parametric' else 'outputs_optimisation'
        name = f'{prefix}_hourly'
        table = getattr(self, name, None)
        note = (getattr(self, '_hourly_table_notes', None) or {}).get(source)
        if note is not None and note['table'] is not table:
            note = None  # of an earlier table
        made_to_aggregate = note is not None and note['made_to_aggregate']
        if table is not None:
            if made_to_aggregate:
                answers = note['selection'] == selection
            else:
                method = HourlyTablesMixin.get_output_df if source == 'parametric' \
                    else HourlyTablesMixin.get_output_df_optimisation
                parameters = inspect.signature(method).parameters
                asked = {key: value for key, value in selection.items() if value != parameters[key].default}
                if note is None:
                    # Nothing is known of the table but its content: only the filters say that it is not what is asked
                    answers = not set(asked) & {'epw_filter', 'simulation_indices', 'output_columns',
                                                'only_pareto_optimal', 'only_run_period'}
                else:
                    answers = all(note['selection'][key] == value for key, value in asked.items())
            if answers:
                return table

        by_category = getattr(self, f'{prefix}_hourly_by_category', None)
        normalized = table is not None and self._is_df_type_normalized(f'{source}_hourly')
        built = None
        setattr(self, name, None)
        try:
            build(normalized)
            built = getattr(self, name)
        finally:
            if table is not None and (built is None or not made_to_aggregate):
                setattr(self, name, table)
                setattr(self, f'{prefix}_hourly_by_category', by_category)
                self._invalidate_normalized_df_types(df_types=[f'{source}_hourly'])
                if normalized:
                    self._get_normalized_output_df_types().add(f'{source}_hourly')
                self._refresh_outputs_normalized_flag()
                self._hourly_table_notes = {**(self.__dict__.get('_hourly_table_notes') or {}), source: note}
            elif built is not None:
                self._hourly_table_notes[source]['made_to_aggregate'] = True
        return built

    def _get_identifier_columns_for_aggregation(
        self,
        df_hourly: pd.DataFrame,
        source: Literal['parametric', 'optimisation'] = 'parametric',
    ) -> list[str]:
        """Resolve identifier columns to preserve when aggregating/splitting hourly data: the parameters, 'epw', 'idf',
        'pareto-optimal' and the categories. If nothing says which are the parameters, all the columns that the hourly
        table repeats from the results (until 2027-01-01, they were added up as if they were hourly values)."""
        names = self._names_of_the_parameters(source)
        if names is None:
            results = getattr(
                self, 'outputs_param_simulation' if source == 'parametric' else 'outputs_optimisation', None)
            hourly = [] if results is None else identify_hourly_columns(results)
            names = [] if results is None else [
                name for name in results.columns if name in df_hourly.columns and name not in hourly
                and df_hourly[name].isin(results[name]).all()]
        identifier_columns: list[str] = [name for name in dict.fromkeys(names) if name in df_hourly.columns]

        for extra_col in ['epw', 'idf', 'pareto-optimal']:
            if extra_col in df_hourly.columns and extra_col not in identifier_columns:
                identifier_columns.append(extra_col)

        for category_col in self._get_configured_category_columns():
            if category_col in df_hourly.columns and category_col not in identifier_columns:
                identifier_columns.append(category_col)

        return identifier_columns

    def _split_dataframe_by_category(
        self,
        df: pd.DataFrame,
        split_by: str,
        source: Literal['parametric', 'optimisation'] = 'parametric',
        drop_all_empty_output_columns: bool = True,
    ) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
        """Split a dataframe by category and optionally drop all-empty output columns per group."""
        (df_with_category, category_col) = self._ensure_grouping_category_column(df=df, split_by=split_by)
        protected_cols = set(self._get_identifier_columns_for_aggregation(df_with_category, source=source))
        protected_cols.update({'datetime', 'hour', 'day', 'month', category_col})

        grouped: dict[str, pd.DataFrame] = {}
        for group_value, subset in df_with_category.groupby(category_col, dropna=False, sort=False):
            subset_df = subset.copy().reset_index(drop=True)
            if drop_all_empty_output_columns:
                cols_to_drop = [
                    c for c in subset_df.columns
                    if c not in protected_cols and subset_df[c].isna().all()
                ]
                if len(cols_to_drop) > 0:
                    subset_df = subset_df.drop(columns=cols_to_drop)
            grouped[self._format_split_group_key(group_value)] = subset_df

        return df_with_category, grouped

    @staticmethod
    def _build_default_aggregation_map(
        data_columns: list[str],
        agg_funcs: Optional[dict] = None,
        warn_on_unclassified: bool = False,
    ) -> dict:
        """Build default aggregation functions and apply user overrides.

        The unit of a column says it, if its name has one: the energy ([J], [kWh]...) and the numbers of hours are
        added up, but for the outputs that are a state (the charge of a battery); and the temperatures, the rates
        ([W], [W/m2]), the flows, the speeds, the humidities and the ratios ([%], [W/W]) are averaged, as are the
        outputs of EnergyPlus without a unit ([]: fractions, factors, statuses...), but for the numbers of iterations.
        With another unit ([m3]), without brackets, or without a unit in the outputs of the EMS, the words of the name
        of the output say it, not those of its key (the name of a zone, 'LOADING DOCK:...'): 'hours' is added up; what
        is not a sum over time is averaged (temperatures, setpoints, the indices of comfort, rates, coefficients,
        ratios, fractions, the coefficients of performance, the opening factors of the windows, the values of the
        schedules, what the EMS read at the beginning of each timestep, the factors of the ePMV and of its metabolic
        correction, and the air volume and the floor area of the zones, which are constants); and what has a word of an
        extensive quantity ('heating', 'energy', 'load'...) is added up. So are the others, with a warning if asked for.

        Since 2026-12-26 the units decide first. Until then only the words of the whole name did, but for the energy
        and the hours, so some averages were added up without a word: the coefficients of performance ('VRF Heat Pump
        Cooling COP [W/W]': 4 became 2,880 in a month) and the part load ratios, for their words 'cooling' or 'load',
        and the setpoints of the SET hooks; and others with the warning (relative humidities, and temperatures of accim
        without that word in their names, such as ``T_rm_in_<zone>``).
        """
        default_agg = {}
        unclassified_columns = []

        for col in data_columns:
            how = _default_aggregation(col)
            default_agg[col] = how or 'sum'
            if how is None:
                unclassified_columns.append(col)

        if agg_funcs:
            default_agg.update(agg_funcs)
            overridden_columns = set(agg_funcs.keys())
            unclassified_columns = [
                col for col in unclassified_columns
                if col not in overridden_columns
            ]

        if warn_on_unclassified and len(unclassified_columns) > 0:
            warnings.warn(
                "Default aggregation assigned 'sum' to unclassified numeric columns. "
                "Provide agg_funcs to override if these are intensive variables. "
                f"Columns: {unclassified_columns}",
                UserWarning,
                stacklevel=find_stack_level(),
            )

        return default_agg

    @staticmethod
    def _normalize_aggregation_frequency(frequency: str = 'monthly') -> Literal['daily', 'monthly', 'runperiod']:
        """Normalize user frequency aliases to the internal aggregation tokens."""
        token = 'monthly' if frequency is None else str(frequency).strip().lower()
        aliases = {
            'd': 'daily',
            'day': 'daily',
            'daily': 'daily',
            'm': 'monthly',
            'month': 'monthly',
            'monthly': 'monthly',
            'rp': 'runperiod',
            'runperiod': 'runperiod',
            'run_period': 'runperiod',
            'run-period': 'runperiod',
            'annual': 'runperiod',
        }
        if token not in aliases:
            raise ValueError(
                "frequency must be one of: 'daily', 'monthly', 'runperiod' "
                "(aliases: 'D', 'M', 'RP', 'run_period', 'annual')."
            )
        return aliases[token]

    @staticmethod
    def _interval_reference_times(datetimes: pd.Series) -> pd.Series:
        """Times used to assign hourly or timestep values to their day and month.

        EnergyPlus labels each hourly or timestep value with the end of its interval (01:00 to
        24:00, or 00:15 to 24:00), so the value labelled 00:00 belongs to the previous day. These
        labels are moved back one second before grouping. Series whose first label is at midnight
        (labels at the start of each interval) or whose step is longer than one hour (daily or
        monthly values) are grouped as they are.
        """
        unique_times = pd.Series(pd.unique(datetimes.dropna())).sort_values()
        if unique_times.empty or unique_times.iloc[0] == unique_times.iloc[0].normalize():
            return datetimes
        steps = unique_times.diff().dropna()
        if not steps.empty and steps.min() > pd.Timedelta(hours=1):
            return datetimes
        return datetimes - pd.Timedelta(seconds=1)

    @staticmethod
    def _numbers_of_the_run_periods(table: pd.DataFrame, frequency: str, repetition: pd.Series) -> pd.Series:
        """A number for the rows of an hourly table that are aggregated together, besides their parameters and dates:
        the times that these are repeated (``repetition``) or, if a simulation has run periods with the same dates, that
        of the simulation and, for the tables of days and months, of its run period."""
        if 'hour' not in table.columns:
            return repetition
        first_hour = table['hour'].diff().le(0)  # (the hours of each simulation are counted from 1)
        simulation = first_hour.cumsum()
        repeated = table.groupby([simulation.rename('simulation'), 'datetime']).cumcount().gt(0)
        if not repeated.any():
            return repetition
        if frequency == 'runperiod':
            return simulation
        goes_back = table['datetime'].diff().le(pd.Timedelta(0)) & repeated.groupby(simulation).transform('any')
        return (first_hour | goes_back).cumsum()

    def _aggregate_hourly_dataframe(
        self,
        df_hourly: pd.DataFrame,
        source: Literal['parametric', 'optimisation'] = 'parametric',
        frequency: str = 'monthly',
        agg_funcs: Optional[dict] = None,
    ) -> pd.DataFrame:
        """Aggregate an hourly dataframe to daily/monthly/runperiod frequency."""
        if 'datetime' not in df_hourly.columns:
            raise ValueError("Hourly dataframe must contain a 'datetime' column for aggregation.")

        freq_token = self._normalize_aggregation_frequency(frequency)
        identifier_columns = self._get_identifier_columns_for_aggregation(df_hourly=df_hourly, source=source)
        exclude_cols = set(identifier_columns + ['datetime', 'hour', 'day', 'month', _REPETITION, _HOURS])
        data_columns = [c for c in df_hourly.columns if c not in exclude_cols]
        aggregation_map = self._build_default_aggregation_map(
            data_columns=data_columns,
            agg_funcs=agg_funcs,
            warn_on_unclassified=True,
        )

        df_work = df_hourly.copy()
        groupby_cols = list(identifier_columns)

        # Simulations with the same identifiers (repeated rows of the plan, or candidates of an optimisation) have
        # the same times: each keeps a row of its own, instead of adding up their values.
        repetition_col = _REPETITION
        has_repetitions = repetition_col in df_work.columns
        if not has_repetitions:
            repetition = df_work.groupby(identifier_columns + ['datetime'], dropna=False).cumcount()
            has_repetitions = bool((repetition > 0).any())
            if has_repetitions:
                df_work[repetition_col] = self._numbers_of_the_run_periods(df_work, freq_token, repetition)
        if has_repetitions:
            groupby_cols.append(repetition_col)
        simulation_cols = list(groupby_cols)

        if freq_token == 'daily':
            df_work['day'] = self._interval_reference_times(df_work['datetime']).dt.to_period('D')
            groupby_cols.append('day')
        elif freq_token == 'monthly':
            df_work['month'] = self._interval_reference_times(df_work['datetime']).dt.to_period('M')
            groupby_cols.append('month')

        # A sum without any value is left empty, not 0: the outputs that a simulation does not
        # report (zones or meters of another model) stay empty, as in the hourly table.
        sum_columns = [col for (col, func) in aggregation_map.items() if func == 'sum']
        # dropna=False keeps the simulations with a missing identifier, such as a category that no rule matches. Without
        # any column to tell the rows apart (one simulation, without its parameters), all of them are one group.
        grouped = df_work.groupby(groupby_cols or np.zeros(len(df_work), dtype=int), dropna=False, observed=True)
        aggregated = grouped.agg(aggregation_map)
        # Lists of functions in agg_funcs give two levels of columns, which are left as they are.
        if sum_columns and aggregated.columns.nlevels == 1:
            has_values = grouped[sum_columns].count() > 0
            empty_sums = [col for col in sum_columns if not has_values[col].all()]
            if empty_sums:
                aggregated[empty_sums] = aggregated[empty_sums].where(has_values[empty_sums])
        _weight_the_averages(aggregated, df_work, aggregation_map, simulation_cols, grouped.ngroup().to_numpy())
        # Copied: pandas 3 warns of a table of hundreds of columns when the others are put back in it
        aggregated = aggregated.copy().reset_index(drop=not groupby_cols)
        if has_repetitions:
            aggregated = aggregated.drop(columns=repetition_col, level=0 if aggregated.columns.nlevels > 1 else None)
        return aggregated

    def _with_the_dates_of_the_cells(self, source_df: pd.DataFrame, only_run_period: bool) -> pd.DataFrame:
        """The results with the start date of the hourly values that they have in their cells (``return_time_series``),
        for :meth:`_start_date_of_simulation_files`, and without the values of the design days if ``only_run_period``.

        Those values are in the order of the simulation: first, those of the design days that the model simulates (until
        2026-12-31, they had the dates of the first days of the run period). The eio file of each simulation says of
        which days they are; without any, the cells are left as they are.
        """
        from accim.data.postprocessing import simulation_csv

        columns = [column for column in identify_hourly_columns(source_df)
                   if source_df[column].map(
                       lambda cell: isinstance(cell, (str, list, tuple, np.ndarray)) or is_empty_cell(cell)).all()]
        (starts, errors, known) = ([], [], {})
        cells = {column: source_df[column].tolist() for column in columns}
        for (position, (_, row)) in enumerate(source_df.iterrows() if columns else ()):
            try:
                eio_path = os.path.splitext(self._resolve_simulation_file_path(row=row, file_source='csv'))[0] + '.eio'
            except ValueError:
                eio_path = ''  # This simulation has no path of its files
            environments = tuple(simulation_csv.read_environments(eio_path)) if os.path.isfile(eio_path) else ()
            if environments not in known:
                kept = [environment for environment in environments if not (only_run_period and environment.sizing)]
                (hours, total) = (24 * sum(len(simulation_csv.days_of(environment)) for environment in group)
                                  for group in (kept, environments))
                if not all(environment.dated for environment in environments):
                    total = None  # The first values are those of an HVAC sizing simulation of days that are not known
                known[environments] = (_start_date_of_environments(kept), hours, total)
            (start, hours, total) = known[environments]
            if total is None and not only_run_period:
                start = _DEFAULT_HOURLY_START_DATE
                errors.append(f"'{eio_path}' (it does not have the days of the HVAC sizing simulation)")
            elif start is not None and (total is None or hours < total):
                for values in cells.values():
                    values[position] = _last_values(values[position], hours, total)
            starts.append(start)
        first = next((start for start in starts if start is not None), None)
        if first is None:
            return source_df
        table = source_df.copy()
        for (column, values) in cells.items():
            table[column] = pd.Series(values, index=table.index, dtype=object)
        table.attrs[_START_DATES] = ([first if start is None else start for start in starts], errors)
        return table

    def _start_date_of_simulation_files(self, source_df: pd.DataFrame) -> Union[str, list]:
        """The date and hour of the first value of the simulations: that of the files that
        :meth:`_attach_hourly_outputs_from_simulation_files` read (one for each simulation, if they are not the
        same) or, for the results with the hourly values in their cells, that of their eio files
        (:meth:`_with_the_dates_of_the_cells`) or, without any, that of the first CSV file that is there.

        Without any file, 1 January; if a file does not say it, 1 January too, with a warning.
        """
        from accim.data.postprocessing import simulation_csv

        (starts, errors) = source_df.attrs.get(_START_DATES, ([], []))
        if errors:
            others = f' (and {len(errors) - 1} more files)' if len(errors) > 1 else ''
            warnings.warn(
                f'The date of the first hour could not be read from {errors[0]}{others}, so the hourly table starts on '
                '1 January. If the run period starts on another date, give it with start_date.',
                UserWarning,
                stacklevel=find_stack_level(),
            )
        known = [start for start in starts if start is not None]
        if known and not errors and isinstance(known[0], str) and all(start == known[0] for start in known):
            return known[0]
        if known or errors:
            # Models with other run periods: each simulation has its own dates (until 2026-12-29, those of the first)
            return [_DEFAULT_HOURLY_START_DATE if start is None else start for start in starts]
        for (_, row) in source_df.iterrows():
            try:
                csv_path = self._resolve_simulation_file_path(row=row, file_source='csv')
            except ValueError:
                continue  # This simulation has no path of its files
            if not os.path.exists(csv_path):
                continue
            try:
                date_col = _date_column(pd.read_csv(csv_path, nrows=0).columns)
                if date_col is None:
                    raise KeyError('Date/Time')
                stamps = simulation_csv.read_energyplus_csv(csv_path, usecols=[date_col])[date_col]
                # The rows of the run periods in their order, as far as the file says it without the eio file
                start = _start_date_of(stamps.iloc[simulation_csv.run_period_rows(stamps).index])
                return start if isinstance(start, str) else [start] * len(source_df)
            except (IndexError, KeyError, OSError, ValueError) as error:
                warnings.warn(
                    f"The date of the first hour could not be read from '{csv_path}' ({type(error).__name__}: "
                    f'{error}), so the hourly table starts on 1 January. If the run period starts on another date, '
                    'give it with start_date.',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )
                break
        return _DEFAULT_HOURLY_START_DATE

    def get_hourly_df_parametric(
            self,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso', 'auto'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Expands parametric results to hourly frequency and saves the result in
        ``outputs_param_simulation_hourly``.
        Default behavior reads hourly values from simulation output files (CSV),
        which is usually lighter in memory during the simulation run.
        
        When ``output_columns`` is provided for CSV sources, each requested item
        can be an exact name or a partial substring. Partial matches may resolve
        to one or many CSV columns (for example, multiple zones reporting the
        same variable).

        The files must have hourly outputs. Those of the outputs of each timestep give the values of each hour (the
        sum of the energy and of the numbers of hours, and the average of the others), with a warning; and a file with
        the outputs of days, months or run periods only is refused (since 2026-12-29: each of its rows was taken for an
        hour).
        
        Parameters
        ----------
        epw_filter : Any
            Text or list of texts: only the simulations whose EPW name has one of them, without regard to case. None
            (default) takes all.
        simulation_indices : Any
            Labels of the index of outputs_param_simulation of the simulations to take; it replaces epw_filter.
        include_summary_columns : Any
            If True (default), the table has the parameters, 'epw', 'idf' and the categories of each simulation.
        file_source : Any
            'csv' (default), 'eso', or 'auto' (the hourly values in the cells of the results if there are any, and
            otherwise the CSV files).
        eplus_install_dir : Any
            Path-like value used by this routine.
        only_run_period : Any
            If True (default), only the values of the run period are read, without those of the design days that
            the model simulates (in the CSV files too since 2026-12-29).
        start_date : Any
            Start of the hourly index ('YYYY-MM-DD HH', the end of the first hour), with its year; the
            other hours follow it one after the other. When None, the hours of each simulation have
            the dates of its file. If it has no years, the first one is of 2023, or of the year (2022,
            2021 or 2024) with which only the years with a 29 February in the file are leap years. The
            years of the other run periods are counted from it as the model says them; if it does not,
            a run period that goes back in the calendar is of the next year, unless it has dates of an
            earlier one in the years that EnergyPlus gives them.
        skip_confirmation : Any
            If True, the method does not ask before making the table of every simulation and column (False by
            default).
        normalize_per_m2 : Any
            Boolean or mode flag controlling behaviour.
        split_by : Any
            Optional category column name used to return a dict of DataFrames by group.
        drop_all_empty_output_columns : Any
            Boolean or mode flag controlling behaviour.
        
        Usage
        -----
        Use `SimulationBase.get_hourly_df_parametric` within ACCIM parametric and optimisation workflows.
        """
        if file_source not in {'csv', 'eso', 'auto'}:
            raise ValueError("file_source must be one of: 'csv', 'eso', 'auto'.")
        if getattr(self, 'outputs_param_simulation', None) is None or self.outputs_param_simulation.empty:
            raise ValueError('No parametric simulation data available to expand hourly.')
        selection = self._hourly_selection(
            epw_filter=epw_filter, simulation_indices=simulation_indices, output_columns=output_columns,
            include_summary_columns=include_summary_columns, file_source=file_source,
            only_run_period=only_run_period, start_date=start_date)
        _using_defaults = epw_filter is None and output_columns is None and (simulation_indices is None)
        source_df = self._simulations_of_the_table('parametric', epw_filter, simulation_indices)
        source_df = self._with_the_dates_of_the_cells(source_df, only_run_period)
        parameter_columns = (self._summary_columns_of_the_table('parametric', source_df)
                             if include_summary_columns else [])
        effective_file_source = file_source
        if file_source == 'auto':
            hourly_cols = identify_hourly_columns(source_df)
            if len(hourly_cols) > 0 and output_columns is None:
                expanded_source_df = source_df
                effective_file_source = 'embedded'
            else:
                effective_file_source = 'csv'
                try:
                    expanded_source_df = self._attach_hourly_outputs_from_simulation_files(
                        df=source_df,
                        file_source='csv',
                        file_output_columns=output_columns,
                        eplus_install_dir=eplus_install_dir,
                        only_run_period=only_run_period,
                    )
                except KeyError as e:
                    raise ValueError(f'Failed to resolve requested output_columns: {e}') from e
                hourly_cols = identify_hourly_columns(expanded_source_df)
        else:
            try:
                expanded_source_df = self._attach_hourly_outputs_from_simulation_files(
                    df=source_df,
                    file_source=file_source,
                    file_output_columns=output_columns,
                    eplus_install_dir=eplus_install_dir,
                    only_run_period=only_run_period,
                )
            except KeyError as e:
                raise ValueError(f'Failed to resolve requested output_columns: {e}') from e
            hourly_cols = identify_hourly_columns(expanded_source_df)
        if len(hourly_cols) == 0:
            raise ValueError(
                'No hourly columns were detected to expand. '
                'Check keep_dirs/keep_sim_files settings and output_columns names.'
            )
        if start_date is None:
            start_date = self._start_date_of_simulation_files(expanded_source_df)
        sample = next((cell for cell in expanded_source_df[hourly_cols[0]] if not is_empty_cell(cell)), None)
        n_steps = 8760
        if isinstance(sample, (list, tuple, np.ndarray)):
            n_steps = len(sample)
        elif isinstance(sample, str):
            try:
                import ast
                parsed = ast.literal_eval(sample.strip())
                if isinstance(parsed, (list, tuple, np.ndarray)):
                    n_steps = len(parsed)
            except (SyntaxError, ValueError):
                pass  # Not the text of a list: the size that is printed is that of a whole year
        n_rows = len(expanded_source_df)
        n_hourly = len(hourly_cols)
        total_rows = n_rows * n_steps
        total_cols = len(parameter_columns) + n_hourly + 2
        approx_mb = total_rows * total_cols * 8 / 1000000.0
        size_msg = (
            f"\n  Simulations selected : {n_rows}"
            f"\n  Hourly steps per sim : {n_steps}"
            f"\n  Hourly output columns: {n_hourly}  -> {hourly_cols[:5]}{('...' if n_hourly > 5 else '')}"
            f"\n  Source              : {effective_file_source}"
            f"\n  Expanded shape       : ~{total_rows:,} rows x {total_cols} cols"
            f"\n  Approx. memory       : ~{approx_mb:.1f} MB"
        )
        if _using_defaults and (not skip_confirmation):
            print(f'[get_hourly_df_parametric] Estimated output size:{size_msg}')
            answer = input('\nProceed with expansion? [y/N]: ').strip().lower()
            if answer != 'y':
                print('Expansion cancelled. Use epw_filter, output_columns or simulation_indices to reduce the size.')
                return None
        else:
            print(f'[get_hourly_df_parametric] Expanding...{size_msg}')
        self._invalidate_normalized_df_types(df_types=['parametric_hourly'])
        self.outputs_param_simulation_hourly = expand_to_hourly_dataframe(
            df=expanded_source_df,
            parameter_columns=parameter_columns,
            start_date=start_date,
            hourly_columns=hourly_cols,
        )
        self.outputs_param_simulation_hourly_by_category = None
        if normalize_per_m2:
            if self._is_df_type_normalized('parametric_hourly'):
                print('[!] Warning: parametric hourly outputs are already normalized. The argument normalize_per_m2=True will have no effect to prevent double normalization.')
            else:
                self.normalize_outputs(df_types=['parametric_hourly'])
        if split_by is not None:
            (df_with_category, grouped) = self._split_dataframe_by_category(
                df=self.outputs_param_simulation_hourly,
                split_by=split_by,
                source='parametric',
                drop_all_empty_output_columns=drop_all_empty_output_columns,
            )
            self.outputs_param_simulation_hourly = df_with_category
            self.outputs_param_simulation_hourly_by_category = grouped
            self._note_hourly_selection('parametric', selection)
            return grouped
        self._note_hourly_selection('parametric', selection)
        return self.outputs_param_simulation_hourly

    def get_hourly_df(
            self,
            start_date: Optional[str] = None,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso', 'auto'] = 'auto',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            skip_confirmation: bool = True,
    ):
        """Backward-compatible wrapper for parametric hourly expansion.
        This preserves the previous behavior: use embedded hourly list-columns when
        available, otherwise fall back to reading simulation CSV outputs.
        
        Parameters
        ----------
        start_date : Any
            Start of the hourly index ('YYYY-MM-DD HH', the end of the first hour), with its year; the
            other hours follow it one after the other. By default (None), the hours have the dates of
            the files of the simulations, or start on 1 January without them. If the files have no
            years, the first hour is of 2023, or of the year (2022, 2021 or 2024) with which only the
            years with a 29 February in the file are leap years. The years of the other run periods are
            counted from it as the model says them; if it does not, a run period that goes back in the
            calendar is of the next year, unless it has dates of an earlier one in the years that
            EnergyPlus gives them.
        normalize_per_m2 : Any
            Boolean or mode flag controlling behaviour.
        split_by : Any
            Optional category column name used to return a dict of DataFrames by group.
        drop_all_empty_output_columns : Any
            Boolean or mode flag controlling behaviour.
        
        Usage
        -----
        Use `SimulationBase.get_hourly_df` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.get_hourly_df(start_date=..., normalize_per_m2=...)
        """
        return self.get_hourly_df_parametric(
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            start_date=start_date,
            skip_confirmation=skip_confirmation,
            normalize_per_m2=normalize_per_m2,
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
        )

    def get_output_df(
            self,
            agg_funcs: dict = None,
            start_date: Optional[str] = None,
            normalize_per_m2: bool = False,
            frequency: Literal['daily', 'monthly', 'runperiod'] = 'monthly',
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso', 'auto'] = 'auto',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            skip_confirmation: bool = True,
    ):
        """Aggregate parametric hourly results by daily, monthly or runperiod frequency.

        The energy and the numbers of hours are added up, and the other outputs averaged (``agg_funcs`` changes it, with
        ``{'<column>': 'max'}``). The hourly table is that of ``get_hourly_df``, if there is one that has what is asked
        for, or it is made with the same arguments.

        The files without hourly outputs give the table too (since 2026-12-29; until then, a ``ValueError``): from their
        daily, monthly and run period outputs, with their names (``'Electricity:Facility [J](Daily)'``). The daily ones
        are aggregated to months and to the run period, and the monthly ones to the run period. An output cannot be
        split: a ``ValueError`` is raised if all of them are of longer periods than those of the table, and the value of
        one of them is in the row in which its period ends, as in the files of EnergyPlus. ``start_date`` only gives the
        year of those files.

        In the averages, the value of each month has the weight of the days of the month in the run period, also in the
        files with hourly outputs (since 2026-12-31 in these; until then, all the months counted the same). The other
        functions are those of the values as they are: ``'max'`` of a monthly temperature is that of the warmest month,
        and ``'mean'`` of a monthly energy, the mean energy of a month.
        """
        freq_token = self._normalize_aggregation_frequency(frequency)
        (aggregated_df, normalized_already) = self._aggregated_outputs(
            source='parametric',
            frequency=freq_token,
            agg_funcs=agg_funcs,
            eplus_install_dir=eplus_install_dir,
            selection=self._hourly_selection(
                epw_filter=epw_filter, simulation_indices=simulation_indices, output_columns=output_columns,
                include_summary_columns=include_summary_columns, file_source=file_source,
                only_run_period=only_run_period, start_date=start_date),
            build=lambda normalized: self.get_hourly_df(
                start_date=start_date,
                normalize_per_m2=normalized,
                split_by=None,
                drop_all_empty_output_columns=drop_all_empty_output_columns,
                epw_filter=epw_filter,
                simulation_indices=simulation_indices,
                output_columns=output_columns,
                include_summary_columns=include_summary_columns,
                file_source=file_source,
                eplus_install_dir=eplus_install_dir,
                only_run_period=only_run_period,
                skip_confirmation=skip_confirmation,
            ),
        )
        if freq_token == 'monthly':
            target_df_type = 'parametric_monthly'
        elif freq_token == 'daily':
            target_df_type = 'parametric_daily'
        else:
            target_df_type = 'parametric_runperiod'

        self._invalidate_normalized_df_types(df_types=[target_df_type])

        if freq_token == 'monthly':
            self.outputs_param_simulation_monthly = aggregated_df
        elif freq_token == 'daily':
            self.outputs_param_simulation_daily = aggregated_df
        else:
            self.outputs_param_simulation_runperiod = aggregated_df
        if normalized_already:
            # Aggregated from an hourly table already in kWh/m2: it must not be normalised again.
            self._get_normalized_output_df_types().add(target_df_type)
        self._refresh_outputs_normalized_flag()

        grouped = None
        if split_by is not None:
            (aggregated_df, grouped) = self._split_dataframe_by_category(
                df=aggregated_df,
                split_by=split_by,
                source='parametric',
                drop_all_empty_output_columns=drop_all_empty_output_columns,
            )
            if freq_token == 'monthly':
                self.outputs_param_simulation_monthly = aggregated_df
            elif freq_token == 'daily':
                self.outputs_param_simulation_daily = aggregated_df
            else:
                self.outputs_param_simulation_runperiod = aggregated_df

        if not hasattr(self, 'outputs_param_simulation_aggregated_by_category') or self.outputs_param_simulation_aggregated_by_category is None:
            self.outputs_param_simulation_aggregated_by_category = {}
        self.outputs_param_simulation_aggregated_by_category[freq_token] = grouped

        if normalize_per_m2:
            if self._is_df_type_normalized(target_df_type):
                print(f"[!] Warning: {target_df_type} outputs are already normalized. The argument normalize_per_m2=True will have no effect to prevent double normalization.")
            else:
                self.normalize_outputs(df_types=[target_df_type])
                if split_by is not None:
                    normalized_df = (
                        self.outputs_param_simulation_monthly if freq_token == 'monthly'
                        else self.outputs_param_simulation_daily if freq_token == 'daily'
                        else self.outputs_param_simulation_runperiod
                    )
                    (_, grouped) = self._split_dataframe_by_category(
                        df=normalized_df,
                        split_by=split_by,
                        source='parametric',
                        drop_all_empty_output_columns=drop_all_empty_output_columns,
                    )
                    self.outputs_param_simulation_aggregated_by_category[freq_token] = grouped

        return grouped if split_by is not None else aggregated_df

    def get_monthly_df(
            self,
            agg_funcs: dict = None,
            start_date: Optional[str] = None,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso', 'auto'] = 'auto',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            skip_confirmation: bool = True,
    ):
        """Monthly wrapper kept for backward compatibility.

        For non-monthly aggregation, use `get_output_df(frequency=...)`.
        """
        return self.get_output_df(
            agg_funcs=agg_funcs,
            start_date=start_date,
            normalize_per_m2=normalize_per_m2,
            frequency='monthly',
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            skip_confirmation=skip_confirmation,
        )

    def get_daily_df(
            self,
            agg_funcs: dict = None,
            start_date: Optional[str] = None,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso', 'auto'] = 'auto',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            skip_confirmation: bool = True,
    ):
        """Convenience wrapper for daily aggregation of parametric hourly results."""
        return self.get_output_df(
            agg_funcs=agg_funcs,
            start_date=start_date,
            normalize_per_m2=normalize_per_m2,
            frequency='daily',
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            skip_confirmation=skip_confirmation,
        )

    def get_runperiod_df(
            self,
            agg_funcs: dict = None,
            start_date: Optional[str] = None,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso', 'auto'] = 'auto',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            skip_confirmation: bool = True,
    ):
        """Convenience wrapper for runperiod aggregation of parametric hourly results."""
        return self.get_output_df(
            agg_funcs=agg_funcs,
            start_date=start_date,
            normalize_per_m2=normalize_per_m2,
            frequency='runperiod',
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            skip_confirmation=skip_confirmation,
        )

    @staticmethod
    def _resolve_simulation_file_path(row: pd.Series, file_source: Literal['csv', 'eso']) -> str:
        """Resolve the simulation output file path for one result row.

        Parameters
        ----------
        row : pd.Series
            Row containing simulation path metadata.
        file_source : Literal['csv', 'eso']
            Requested output file type.

        Returns
        -------
        str
            Resolved path to the requested simulation output file.

        Usage
        -----
        Internal helper used by hourly extraction routines.

        Examples
        --------
        path = SimulationBase._resolve_simulation_file_path(row, file_source='csv')
        """
        error_msg = (
            f"{file_source.upper()} path cannot be resolved for this simulation. "
            "If you used keep_sim_files='non-dominated' and this is a dominated simulation, "
            "the files were deleted to save space. Also check whether sim_files_extensions/"
            "sim_files_policy removed this file extension. To analyze this simulation, re-run "
            'keeping the required files.'
        )
        if file_source == 'csv':
            if pd.notna(row.get('simulation_output_csv_path', pd.NA)):
                return str(row['simulation_output_csv_path'])
            if pd.notna(row.get('simulation_directory', pd.NA)):
                return os.path.join(str(row['simulation_directory']), 'eplusout.csv')
            # Parametric runs store the BESOS output dir in 'output_dir'
            if pd.notna(row.get('output_dir', pd.NA)):
                return os.path.join(str(row['output_dir']), 'eplusout.csv')
            raise ValueError(error_msg)
        if file_source == 'eso':
            if pd.notna(row.get('simulation_directory', pd.NA)):
                return os.path.join(str(row['simulation_directory']), 'eplusout.eso')
            if pd.notna(row.get('simulation_output_csv_path', pd.NA)):
                csv_path = str(row['simulation_output_csv_path'])
                return os.path.join(os.path.dirname(csv_path), 'eplusout.eso')
            # Parametric runs store the BESOS output dir in 'output_dir'
            if pd.notna(row.get('output_dir', pd.NA)):
                return os.path.join(str(row['output_dir']), 'eplusout.eso')
            raise ValueError(error_msg)
        raise ValueError(f"Unsupported file_source '{file_source}'. Use 'csv' or 'eso'.")

    @staticmethod
    def _flatten_eso_column_name(col: tuple) -> str:
        """Convert multi-index ESO columns into flat readable labels.

        Parameters
        ----------
        col : tuple
            ESO column tuple `(area, variable, units)`.

        Returns
        -------
        str
            Flattened label used in dataframe columns.

        Usage
        -----
        Internal helper used while transforming ESO results.

        Examples
        --------
        name = SimulationBase._flatten_eso_column_name(('ZONE1', 'Temp', 'C'))
        """
        (area, variable, units) = col
        return f'{variable} [{units}] | {area}'

    @staticmethod
    def _requested_csv_columns(output_cols: List[str], requested_columns: List[str], path: str) -> List[str]:
        """The columns of a CSV file that some names, or parts of names, ask for (``output_columns``).

        :raises KeyError: If there is none.
        """
        selected_cols = []
        missing = []
        lower_exact_map = {c.lower(): c for c in output_cols}
        for requested in requested_columns:
            if requested in output_cols:
                selected_cols.append(requested)
                continue
            requested_lower = requested.lower()
            if requested_lower in lower_exact_map:
                selected_cols.append(lower_exact_map[requested_lower])
                continue
            contains_matches = [c for c in output_cols if requested_lower in c.lower()]
            if len(contains_matches) == 0:
                missing.append(requested)
            else:
                selected_cols.extend(contains_matches)
        selected_cols = list(dict.fromkeys(selected_cols))
        if missing and len(selected_cols) == 0:
            sample_cols = [c for c in output_cols if ':Zone Operative Temperature' in c
                           or 'VRF Heat Pump Cooling Electricity Energy' in c]
            raise KeyError(f"Requested CSV columns not found in '{path}': {missing}. "
                           f'Example available columns: {sample_cols[:8]}')
        if missing and len(selected_cols) > 0:
            warnings.warn(
                f"Some requested CSV columns were not found in '{path}': {missing}. "
                f"Continuing with {len(selected_cols)} matched columns.",
                UserWarning,
                stacklevel=find_stack_level(),
            )
        return selected_cols

    def _extract_hourly_outputs_from_file(self, row: pd.Series, file_source: Literal['csv', 'eso'], file_output_columns: Optional[List[str]]=None, eplus_install_dir: Optional[str]=None, only_run_period: bool=True) -> dict:
        """Extract hourly output series from one simulation CSV/ESO file.

        Parameters
        ----------
        row : pd.Series
            Result row with file path metadata.
        file_source : Literal['csv', 'eso']
            Source file type used for extraction.
        file_output_columns : Optional[List[str]]
            Optional requested output columns/patterns.
        eplus_install_dir : Optional[str]
            EnergyPlus installation directory (used for ESO parsing).
        only_run_period : bool
            Whether to keep only the values of the run period, without those of the design days.

        Returns
        -------
        dict
            Dictionary mapping output names to hourly value lists.

        Usage
        -----
        Internal helper used before expanding optimisation outputs to hourly rows.

        Examples
        --------
        values = self._extract_hourly_outputs_from_file(row, file_source='csv')
        """
        from accim.data.postprocessing.simulation_csv import read_energyplus_csv
        # Looked up in main at each call: the tests replace them there
        from accim.parametric_and_optimisation.main import read_eso_using_readvarseso
        path = self._resolve_simulation_file_path(row=row, file_source=file_source)
        if not os.path.exists(path):
            raise FileNotFoundError(f'Simulation output file not found: {path}')
        if file_source == 'csv':
            df_file = read_energyplus_csv(path)
            if only_run_period:
                df_file = _without_sizing_periods(df_file, path)
            dates = _date_column(df_file.columns)
            output_cols = [c for c in df_file.columns if c != dates]
            if file_output_columns is None:
                selected_cols = [c for c in output_cols if pd.api.types.is_numeric_dtype(df_file[c])]
            else:
                selected_cols = self._requested_csv_columns(output_cols, file_output_columns, path)
            values = _hourly_values(df_file, selected_cols, f"The CSV file '{path}'")
            outputs = _HourlyOutputs({c: values[c].tolist() for c in selected_cols if c in values.columns})
            return outputs if dates is None else outputs.read_start_date(values[dates], path)
        # read_eso_using_readvarseso() gives the last run period only: the eio file says if there are others
        environments = _several_run_periods(path) if only_run_period else []
        eso_results = read_eso_using_readvarseso(eso_file_path=path, eplus_install_dir=eplus_install_dir,
                                                 only_run_period=only_run_period and not environments, cleanup=True)
        data_by_freq = eso_results.get('data', {})
        if environments:
            # (the outputs of longer periods only say here that the file has no hourly ones)
            data_by_freq = {frequency: _rows_of_the_run_periods(outputs, environments, path)
                            if frequency in ('Hourly', 'Timestep') else outputs
                            for (frequency, outputs) in data_by_freq.items()}
        hourly_df = data_by_freq.get('Hourly')
        if hourly_df is None or hourly_df.empty:
            non_empty = {frequency: df for (frequency, df) in data_by_freq.items()
                         if isinstance(df, pd.DataFrame) and (not df.empty)}
            if len(non_empty) == 0:
                raise ValueError(f'No readable data found in ESO file: {path}')
            if 'Timestep' not in non_empty:
                raise LongerOutputsError(f"The ESO file '{path}' has no hourly outputs, only {', '.join(non_empty)} "
                                         f'ones. {_WITHOUT_HOURS}')
            timestep_df = non_empty['Timestep']
            timestep_values = pd.DataFrame({self._flatten_eso_column_name(col): timestep_df[col].to_numpy()
                                            for col in timestep_df.columns})
            names = list(timestep_values.columns)
            timestep_values.insert(0, 'Date/Time', [str(stamp) for stamp in timestep_df.index])
            timestep_values = _hourly_values(timestep_values, names, f"The ESO file '{path}'")
            stamps = timestep_values['Date/Time']
            flattened_map = _HourlyOutputs({name: timestep_values[name].tolist() for name in names})
        else:
            stamps = pd.Series([str(stamp) for stamp in hourly_df.index])
            flattened_map = _HourlyOutputs({self._flatten_eso_column_name(col): hourly_df[col].tolist()
                                            for col in hourly_df.columns})
        if stamps.str.contains('/', regex=False).any():
            flattened_map.read_start_date(stamps, path)
        if file_output_columns is None:
            return flattened_map
        missing = [c for c in file_output_columns if c not in flattened_map]
        if missing and len(flattened_map) == 0:
            raise KeyError(f"Requested ESO columns not found in '{path}': {missing}")
        if missing and len(flattened_map) > 0:
            warnings.warn(
                f"Some requested ESO columns were not found in '{path}': {missing}. "
                f"Continuing with available matches.",
                UserWarning,
                stacklevel=find_stack_level(),
            )
        requested_map = _HourlyOutputs({c: flattened_map[c] for c in file_output_columns if c in flattened_map})
        requested_map.start_date = flattened_map.start_date
        requested_map.start_date_error = flattened_map.start_date_error
        return requested_map

    #: Storage options that remove, or do not keep, the simulation files read by the hourly methods.
    _SIMULATION_FILES_STORAGE_HINT = (
        'The files may not have been kept by the storage options of the run: keep_dirs '
        '(run_parametric_simulation), keep_sim_files (run_optimisation), and sim_files_extensions/'
        "sim_files_policy, which must keep the '.csv' files ('.eso' with file_source='eso'). Re-run "
        'the simulations keeping these files to analyse their hourly values. If their folder is now in another place, '
        'they are not needed again: load the results from that folder (load_outputs_parametric, '
        'load_outputs_optimisation).'
    )

    @staticmethod
    def _describe_simulation_file_failures(failures: list, max_items: int = 5) -> str:
        """Readable list of ``(row index, error message)`` pairs, the rows with the same error together."""
        rows_by_message = {}
        for (idx, message) in failures:
            rows_by_message.setdefault(message, []).append(idx)
        groups = list(rows_by_message.items())
        lines = []
        for (message, rows) in groups[:max_items]:
            shown = ', '.join(str(row) for row in rows[:10]) + (', ...' if len(rows) > 10 else '')
            lines.append(f"  - {'row' if len(rows) == 1 else 'rows'} {shown}: {message}")
        if len(groups) > max_items:
            remaining = sum(len(rows) for (_, rows) in groups[max_items:])
            lines.append(f'  - ... and {remaining} more simulations')
        return '\n'.join(lines)

    def _tell_simulation_file_failures(self, failures: list, number: int, file_source: str, table: str,
                                       values: str) -> None:
        """Tell the simulations whose files gave no values: with a warning, or with a ValueError if they are all of
        them.

        :param failures: The label of the row of each one, and its error.
        :param number: The number of simulations of the table.
        :param table: The table that they are left out of, and ``values``, what was looked for, for the message.
        """
        if not failures:
            return
        details = self._describe_simulation_file_failures([(label, str(error)) for (label, error) in failures])
        longer = [isinstance(error, LongerOutputsError) for (_, error) in failures]
        # The storage options do not explain what the files that are there have
        hint = '' if all(longer) else f'\n{self._SIMULATION_FILES_STORAGE_HINT}'
        if len(failures) == number:
            raise (LongerOutputsError if any(longer) else ValueError)(
                f'The {file_source.upper()} files of the selected simulations cannot be read, so there are '
                f'no {values}:\n{details}{hint}'
            )
        warnings.warn(
            f'Simulations left out of the {table} because their {file_source.upper()} file cannot '
            f'be read ({len(failures)} of {number}):\n{details}{hint}',
            UserWarning,
            stacklevel=find_stack_level(),
        )

    @staticmethod
    def _tell_files_without_the_outputs(without: list, number: int, file_source: str, table: str) -> None:
        """Tell the simulations whose files have none of the outputs asked for (``output_columns``), such as those of
        natural ventilation if they are the ones of the automatic opening of the windows: with a warning or, if no file
        has them, with the error of the first one.

        :param without: The label of the row of each one, and its error.
        :param number: The number of simulations whose files could be read.
        :param table: The table that they are left out of.
        """
        if not without:
            return
        if len(without) == number:
            raise without[0][1]
        shown = ', '.join(str(label) for (label, _) in without[:10]) + (', ...' if len(without) > 10 else '')
        warnings.warn(f'Simulations left out of the {table} because their {file_source.upper()} files have none of the '
                      f'outputs asked for ({len(without)} of {number}; rows: {shown}).', UserWarning,
                      stacklevel=find_stack_level())

    def _attach_hourly_outputs_from_simulation_files(self, df: pd.DataFrame, file_source: Literal['csv', 'eso'], file_output_columns: Optional[List[str]]=None, eplus_install_dir: Optional[str]=None, only_run_period: bool=True) -> pd.DataFrame:
        """Attach per-row hourly output lists extracted from simulation files.

        Rows whose file cannot be found or read, or has none of the outputs asked for, are left
        without hourly values, with a warning that names them; if no row has a readable file, a
        ValueError explains why, and if no file has the outputs, a KeyError.

        Parameters
        ----------
        df : pd.DataFrame
            Base dataframe with simulation metadata rows.
        file_source : Literal['csv', 'eso']
            Source file type used for extraction.
        file_output_columns : Optional[List[str]]
            Optional output columns/patterns to extract.
        eplus_install_dir : Optional[str]
            EnergyPlus installation directory for ESO parsing.
        only_run_period : bool
            Whether to keep only the values of the run period, without those of the design days.

        Returns
        -------
        pd.DataFrame
            Copy of input dataframe with appended list-valued hourly columns.

        Usage
        -----
        Internal helper for `get_hourly_df_parametric` and `get_hourly_df_optimisation`.

        Examples
        --------
        augmented = self._attach_hourly_outputs_from_simulation_files(df, file_source='csv')
        """
        df_augmented = df.copy()
        per_row_outputs = []
        # A dict keeps the order of the files (a set follows string hashing, which changes
        # with every Python process).
        all_output_cols = {}
        (failures, without) = ([], [])
        for (idx, row) in df_augmented.iterrows():
            try:
                row_outputs = self._extract_hourly_outputs_from_file(row=row, file_source=file_source, file_output_columns=file_output_columns, eplus_install_dir=eplus_install_dir, only_run_period=only_run_period)
            except (ValueError, FileNotFoundError) as e:
                failures.append((idx, e))
                row_outputs = {}
            except KeyError as e:
                without.append((idx, e))
                row_outputs = {}
            per_row_outputs.append(row_outputs)
            all_output_cols.update(dict.fromkeys(row_outputs))
        if len(failures) + len(without) == len(df_augmented) \
                and any(isinstance(error, LongerOutputsError) for (_, error) in failures):
            # No file has hourly values, but some have outputs of days or months, which get_output_df() reads then
            (failures, without) = (failures + without, [])
        self._tell_simulation_file_failures(failures, len(df_augmented), file_source, 'hourly table',
                                            'hourly values to expand')
        self._tell_files_without_the_outputs(without, len(df_augmented) - len(failures), file_source, 'hourly table')
        new_columns = {}
        for col in all_output_cols:
            target_col = f'{col}__from_{file_source}' if col in df_augmented.columns else col
            new_columns[target_col] = [row_outputs.get(col, []) for row_outputs in per_row_outputs]
        # (all at once: pandas warns for each column added one by one to a table of more than 100)
        attrs = dict(df_augmented.attrs)
        df_augmented = pd.concat([df_augmented, pd.DataFrame(new_columns, index=df_augmented.index)], axis=1)
        df_augmented.attrs.update(attrs)
        read = [row_outputs for row_outputs in per_row_outputs if isinstance(row_outputs, _HourlyOutputs)]
        df_augmented.attrs[_START_DATES] = (
            [getattr(row_outputs, 'start_date', None) for row_outputs in per_row_outputs],
            [row_outputs.start_date_error for row_outputs in read if row_outputs.start_date_error is not None])
        return df_augmented

    def _extract_longer_outputs_from_file(
        self,
        row: pd.Series,
        file_source: Literal['csv', 'eso'],
        frequency: Literal['daily', 'monthly', 'runperiod'],
        output_columns: Optional[List[str]] = None,
        eplus_install_dir: Optional[str] = None,
        only_run_period: bool = True,
        year: Optional[int] = None,
    ) -> Tuple[pd.DataFrame, List[str]]:
        """The daily, monthly and run period outputs of the file of a simulation (:func:`_rows_of_periods`), for a table
        of the given frequency, and what could not be known about its rows.

        Their names are those that the hourly table gives them. Those of an ESO file do not say the frequency, so an
        output that it has at several ones is taken at the shortest.

        :raises KeyError: If the file has none of the outputs asked for.
        :raises LongerOutputsError: If all of them have a longer frequency than that of the table.
        """
        from accim.data.postprocessing.simulation_csv import read_energyplus_csv
        # Looked up in main at each call: the tests replace it there
        from accim.parametric_and_optimisation.main import read_eso_using_readvarseso
        path = self._resolve_simulation_file_path(row=row, file_source=file_source)
        if not os.path.exists(path):
            raise FileNotFoundError(f'Simulation output file not found: {path}')
        if file_source == 'csv':
            table = read_energyplus_csv(path).rename(columns=lambda name: str(name).strip())
            columns = [column for column in table.columns if _column_frequency(column) in _LONGER_THAN_AN_HOUR
                       and pd.api.types.is_numeric_dtype(table[column])]
            if output_columns is not None:
                columns = self._requested_csv_columns(columns, [name.strip() for name in output_columns], path)
            frequencies = {_column_frequency(column) for column in columns}
        else:
            # (of all the environments, which _periods_of_the_eso_file tells apart)
            data = read_eso_using_readvarseso(eso_file_path=path, eplus_install_dir=eplus_install_dir,
                                              only_run_period=False, cleanup=True).get('data', {})
            columns, frames = [], {}
            for source_frequency in _LONGER_THAN_AN_HOUR:
                frame = data.get(source_frequency.capitalize())
                if frame is None or frame.empty:
                    continue
                frame = frame.set_axis([self._flatten_eso_column_name(col) for col in frame.columns], axis=1)
                new = [name for name in frame.columns if name not in columns]
                columns.extend(new)
                asked = [name for name in new if output_columns is None or name in output_columns]
                if asked:
                    frames[source_frequency] = frame[asked]
            if not columns:
                raise ValueError(f'No readable data found in ESO file: {path}')
            missing = [name for name in output_columns or [] if name not in columns]
            if missing and not frames:
                raise KeyError(f"Requested ESO columns not found in '{path}': {missing}")
            if missing:
                warnings.warn(f"Some requested ESO columns were not found in '{path}': {missing}. "
                              f'Continuing with available matches.', UserWarning, stacklevel=find_stack_level())
            columns = [name for frame in frames.values() for name in frame.columns]
            frequencies = set(frames)
        frequencies = [name for name in _LONGER_THAN_AN_HOUR if name in frequencies]
        if frequency != 'runperiod' and frequencies \
                and _LONGER_THAN_AN_HOUR.index(frequencies[0]) > _LONGER_THAN_AN_HOUR.index(frequency):
            raise LongerOutputsError(
                f"The {file_source.upper()} file '{path}' has the values of {', '.join(frequencies)} outputs only, "
                f"which cannot be split in {'days' if frequency == 'daily' else 'months'}: ask for a longer frequency, "
                f'or write the outputs at a shorter one and simulate again.')
        if file_source == 'csv':
            (parts, notes) = _periods_of_the_csv_file(table, path, columns, only_run_period)
        else:
            (parts, notes) = (_periods_of_the_eso_file(frames, path, only_run_period), [])
        rows = _rows_of_periods(parts, year=year, in_order=only_run_period) if parts else pd.DataFrame()
        if rows.empty:
            raise ValueError(f"The {file_source.upper()} file '{path}' has no values.")
        return rows[[_REPETITION, 'datetime', _HOURS] + columns], notes

    def _table_of_longer_outputs(
        self,
        source: Literal['parametric', 'optimisation'],
        frequency: Literal['daily', 'monthly', 'runperiod'],
        selection: dict,
        eplus_install_dir: Optional[str] = None,
    ) -> pd.DataFrame:
        """The table that ``get_output_df`` aggregates for the simulations without hourly outputs: that of their daily,
        monthly and run period outputs, with a row for each of their periods.

        :param frequency: That of the table of ``get_output_df``.
        :param selection: The selection of the call, from ``_hourly_selection``.
        """
        file_source = 'eso' if selection['file_source'] == 'eso' else 'csv'
        source_df = self._simulations_of_the_table(source, selection['epw_filter'], selection['simulation_indices'],
                                                   selection.get('only_pareto_optimal', False))
        summary = self._summary_columns_of_the_table(source, source_df) if selection['include_summary_columns'] else []
        start_date = selection['start_date']
        tables, positions, failures, without, doubts = [], [], [], [], {}
        for (position, (label, row)) in enumerate(source_df.iterrows()):
            try:
                (rows, notes) = self._extract_longer_outputs_from_file(
                    row, file_source=file_source, frequency=frequency, output_columns=selection['output_columns'],
                    eplus_install_dir=eplus_install_dir, only_run_period=selection['only_run_period'],
                    year=None if start_date is None else datetime.strptime(start_date, '%Y-%m-%d %H').year)
            except KeyError as error:
                without.append((label, error))
                continue
            except (ValueError, FileNotFoundError) as error:
                failures.append((label, error))
                continue
            # A number for each simulation and, in the tables of days and months, for each one of its run periods, if
            # some dates are of several of them
            numbers = 0 if frequency == 'runperiod' else pd.factorize(rows[_REPETITION], sort=True)[0]
            rows[_REPETITION] = numbers + (tables[-1][_REPETITION].max() + 1 if tables else 0)
            tables.append(rows)
            positions.extend([position] * len(rows))
            for note in notes:
                doubts.setdefault(note, []).append(label)
        self._tell_simulation_file_failures(failures, len(source_df), file_source, f'{frequency} table', 'values')
        try:
            self._tell_files_without_the_outputs(without, len(source_df) - len(failures), file_source,
                                                 f'{frequency} table')
        except KeyError as error:
            raise ValueError(f'Failed to resolve requested output_columns: {error}') from error
        for (note, labels) in doubts.items():
            shown = ', '.join(str(label) for label in labels[:10]) + (', ...' if len(labels) > 10 else '')
            warnings.warn(f"The {file_source.upper()} file of {'the row' if len(labels) == 1 else 'each of the rows'} "
                          f'{shown} was read, but {note}.', UserWarning, stacklevel=find_stack_level())
        outputs = pd.concat(tables, ignore_index=True)
        return pd.concat([source_df[summary].iloc[positions].reset_index(drop=True), outputs], axis=1)

    def _aggregated_outputs(
        self,
        source: Literal['parametric', 'optimisation'],
        frequency: Literal['daily', 'monthly', 'runperiod'],
        agg_funcs: Optional[dict],
        selection: dict,
        build: Any,
        eplus_install_dir: Optional[str] = None,
    ) -> Tuple[pd.DataFrame, bool]:
        """The table of ``get_output_df``, and whether it is in kWh/m2 already: from the hourly table, or from the
        daily, monthly and run period outputs of the files if they have no hourly ones.

        :param selection: The selection of the call, from ``_hourly_selection``.
        :param build: The function that makes the hourly table (see ``_hourly_table_to_aggregate``).
        """
        try:
            table = self._hourly_table_to_aggregate(source=source, selection=selection, build=build)
            hourly = True
        except LongerOutputsError:
            hourly = False
        if not hourly:
            table = self._table_of_longer_outputs(source, frequency, selection, eplus_install_dir)
        elif table is None:
            raise ValueError('Failed to generate hourly dataframe for '
                             + ('the parametric simulation.' if source == 'parametric' else 'optimisation.'))
        aggregated = self._aggregate_hourly_dataframe(df_hourly=table, source=source, frequency=frequency,
                                                      agg_funcs=agg_funcs)
        return aggregated, hourly and self._is_df_type_normalized(f'{source}_hourly')

    def get_hourly_df_optimisation(
            self,
            only_pareto_optimal: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Expands optimisation results to hourly frequency and saves the result
        in ``outputs_optimisation_hourly``.
        
        The method reads hourly values directly from the simulation output files
        (CSV or ESO), giving you full control over which simulations and which
        outputs are expanded to avoid memory saturation with large batches.
        
        When ``epw_filter`` and ``output_columns`` are both left as None (defaults),
        an automatic size estimate is printed and you will be asked to confirm before
        the expansion proceeds. Use ``skip_confirmation=True`` to bypass this prompt.
        
        :param only_pareto_optimal: if True (default), only Pareto-optimal (non-dominated)
            solutions are expanded. Set to False to include dominated solutions too.
        :param epw_filter: EPW name or list of EPW names to limit the expansion to
            specific climates. Partial strings are accepted (substring match).
            If None (default), all available EPWs are included.
            Example: ``'Seville'`` or ``['Seville', 'Sydney']``.
        :param simulation_indices: optional list of integer row indices (0-based, from
            ``outputs_optimisation``) to select exactly which simulations to expand.
            This is the most direct way to expand specific runs.
            Overrides ``only_pareto_optimal`` and ``epw_filter`` when provided.
        
            Example – expand only the 3rd and 7th rows::
        
                parametric.get_hourly_df_optimisation(simulation_indices=[2, 6])
        
            Example – expand only the Pareto-optimal rows with index < 10::
        
                pareto_idx = parametric.outputs_optimisation[
                    parametric.outputs_optimisation['pareto-optimal']
                ].index[:10].tolist()
                parametric.get_hourly_df_optimisation(simulation_indices=pareto_idx)
        
        :param output_columns: list of column names (or partial names) to extract from
            the simulation output file. If None (default), all numeric hourly columns
            are used. Use ``get_hourly_df_columns()`` first to discover available names.
            Example: ``['Zone Operative Temperature', 'VRF Heat Pump Cooling']``.
        :param include_summary_columns: if True (default), the parameter columns
            (e.g. ``custom_slope``, ``custom_intercept`` …), ``epw`` and ``pareto-optimal`` are
            preserved as identifier columns in the expanded DataFrame.
        :param file_source: source file to read hourly values from: ``'csv'`` (default)
            or ``'eso'``.
        :param eplus_install_dir: EnergyPlus installation directory, only required
            when ``file_source='eso'``.
        :param only_run_period: keep only the values of the run period, without those of the design days that the
            model simulates (True by default; in the CSV files too since 2026-12-29).
        :param start_date: start date and time for the hourly index in
            ``'YYYY-MM-DD HH'`` format, with its year; the other hours follow it one after
            the other. When None (default), the hours of each simulation have the dates of
            its file. If it has no years, the first one is of 2023, or of the year (2022,
            2021 or 2024) with which only the years with a 29 February in the file are
            leap years. The years of the other run periods are counted from it as the model
            says them; if it does not, a run period that goes back in the calendar is of the
            next year, unless it has dates of an earlier one in the years that EnergyPlus
            gives them.
        :param skip_confirmation: if True, skips the interactive size-confirmation
            prompt that is shown when ``epw_filter`` and ``output_columns`` are both
            left at their defaults. Useful for running in non-interactive environments
            (scripts, notebooks, CI pipelines).
        
        Parameters
        ----------
        normalize_per_m2 : Any
            Boolean or mode flag controlling behaviour.
        split_by : Any
            Optional category column name used to return a dict of DataFrames by group.
        drop_all_empty_output_columns : Any
            Boolean or mode flag controlling behaviour.
        
        Usage
        -----
        Use `SimulationBase.get_hourly_df_optimisation` within ACCIM parametric and optimisation workflows.
        """
        if getattr(self, 'last_run_type', None) != 'optimisation':
            raise ValueError('This method requires optimisation outputs. Please run run_optimisation() or load_outputs_optimisation() first.')
        if getattr(self, 'outputs_optimisation', None) is None or self.outputs_optimisation.empty:
            raise ValueError('No optimisation data available to expand hourly.')
        selection = self._hourly_selection(
            epw_filter=epw_filter, simulation_indices=simulation_indices, output_columns=output_columns,
            include_summary_columns=include_summary_columns, file_source=file_source,
            only_run_period=only_run_period, start_date=start_date,
            only_pareto_optimal=only_pareto_optimal)
        _using_defaults = epw_filter is None and output_columns is None and (simulation_indices is None)
        source_df = self._simulations_of_the_table('optimisation', epw_filter, simulation_indices, only_pareto_optimal)
        source_df = self._with_the_dates_of_the_cells(source_df, only_run_period)
        source_df = self._attach_hourly_outputs_from_simulation_files(df=source_df, file_source=file_source, file_output_columns=output_columns, eplus_install_dir=eplus_install_dir, only_run_period=only_run_period)
        if start_date is None:
            start_date = self._start_date_of_simulation_files(source_df)
        param_cols = self._summary_columns_of_the_table('optimisation', source_df) if include_summary_columns else []
        hourly_cols = identify_hourly_columns(source_df)
        n_rows = len(source_df)
        n_hourly = len(hourly_cols)
        if n_hourly > 0:
            sample = next((cell for cell in source_df[hourly_cols[0]] if not is_empty_cell(cell)), None)
            n_steps = len(sample) if isinstance(sample, (list, tuple)) else 8760
        else:
            n_steps = 8760
        total_rows = n_rows * n_steps
        total_cols = len(param_cols) + n_hourly + 2
        approx_mb = total_rows * total_cols * 8 / 1000000.0
        size_msg = (
            f"\n  Simulations selected : {n_rows}"
            f"\n  Hourly steps per sim : {n_steps}"
            f"\n  Hourly output columns: {n_hourly}  -> {hourly_cols[:5]}{('...' if n_hourly > 5 else '')}"
            f"\n  Expanded shape       : ~{total_rows:,} rows x {total_cols} cols"
            f"\n  Approx. memory       : ~{approx_mb:.1f} MB"
        )
        if _using_defaults and (not skip_confirmation):
            print(f'[get_hourly_df_optimisation] Estimated output size:{size_msg}')
            answer = input('\nProceed with expansion? [y/N]: ').strip().lower()
            if answer != 'y':
                print('Expansion cancelled. Use epw_filter, output_columns or simulation_indices to reduce the size.')
                return None
        else:
            print(f'[get_hourly_df_optimisation] Expanding...{size_msg}')
        self._invalidate_normalized_df_types(df_types=['optimisation_hourly'])
        self.outputs_optimisation_hourly = expand_to_hourly_dataframe(df=source_df, parameter_columns=param_cols, start_date=start_date)
        self.outputs_optimisation_hourly_by_category = None
        if normalize_per_m2:
            if self._is_df_type_normalized('optimisation_hourly'):
                print('[!] Warning: optimisation hourly outputs are already normalized. The argument normalize_per_m2=True will have no effect to prevent double normalization.')
            else:
                self.normalize_outputs(df_types=['optimisation_hourly'])
        if split_by is not None:
            (df_with_category, grouped) = self._split_dataframe_by_category(
                df=self.outputs_optimisation_hourly,
                split_by=split_by,
                source='optimisation',
                drop_all_empty_output_columns=drop_all_empty_output_columns,
            )
            self.outputs_optimisation_hourly = df_with_category
            self.outputs_optimisation_hourly_by_category = grouped
            self._note_hourly_selection('optimisation', selection)
            return grouped
        self._note_hourly_selection('optimisation', selection)
        return self.outputs_optimisation_hourly

    def get_output_df_optimisation(
            self,
            agg_funcs: dict = None,
            only_pareto_optimal: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            frequency: Literal['daily', 'monthly', 'runperiod'] = 'monthly',
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Aggregate optimisation hourly results by daily, monthly or runperiod frequency.

        See :meth:`get_output_df`: the files without hourly outputs give the table too, from their daily, monthly and
        run period ones.
        """
        freq_token = self._normalize_aggregation_frequency(frequency)
        (aggregated_df, normalized_already) = self._aggregated_outputs(
            source='optimisation',
            frequency=freq_token,
            agg_funcs=agg_funcs,
            eplus_install_dir=eplus_install_dir,
            selection=self._hourly_selection(
                epw_filter=epw_filter, simulation_indices=simulation_indices, output_columns=output_columns,
                include_summary_columns=include_summary_columns, file_source=file_source,
                only_run_period=only_run_period, start_date=start_date, only_pareto_optimal=only_pareto_optimal),
            build=lambda normalized: self.get_hourly_df_optimisation(
                only_pareto_optimal=only_pareto_optimal,
                epw_filter=epw_filter,
                simulation_indices=simulation_indices,
                output_columns=output_columns,
                include_summary_columns=include_summary_columns,
                file_source=file_source,
                eplus_install_dir=eplus_install_dir,
                only_run_period=only_run_period,
                start_date=start_date,
                skip_confirmation=skip_confirmation,
                normalize_per_m2=normalized,
            ),
        )
        if freq_token == 'monthly':
            target_df_type = 'optimisation_monthly'
        elif freq_token == 'daily':
            target_df_type = 'optimisation_daily'
        else:
            target_df_type = 'optimisation_runperiod'

        self._invalidate_normalized_df_types(df_types=[target_df_type])

        if freq_token == 'monthly':
            self.outputs_optimisation_monthly = aggregated_df
        elif freq_token == 'daily':
            self.outputs_optimisation_daily = aggregated_df
        else:
            self.outputs_optimisation_runperiod = aggregated_df
        if normalized_already:
            # Aggregated from an hourly table already in kWh/m2: it must not be normalised again.
            self._get_normalized_output_df_types().add(target_df_type)
        self._refresh_outputs_normalized_flag()

        grouped = None
        if split_by is not None:
            (aggregated_df, grouped) = self._split_dataframe_by_category(
                df=aggregated_df,
                split_by=split_by,
                source='optimisation',
                drop_all_empty_output_columns=drop_all_empty_output_columns,
            )
            if freq_token == 'monthly':
                self.outputs_optimisation_monthly = aggregated_df
            elif freq_token == 'daily':
                self.outputs_optimisation_daily = aggregated_df
            else:
                self.outputs_optimisation_runperiod = aggregated_df

        if not hasattr(self, 'outputs_optimisation_aggregated_by_category') or self.outputs_optimisation_aggregated_by_category is None:
            self.outputs_optimisation_aggregated_by_category = {}
        self.outputs_optimisation_aggregated_by_category[freq_token] = grouped

        if normalize_per_m2:
            if self._is_df_type_normalized(target_df_type):
                print(f"[!] Warning: {target_df_type} outputs are already normalized. The argument normalize_per_m2=True will have no effect to prevent double normalization.")
            else:
                self.normalize_outputs(df_types=[target_df_type])
                if split_by is not None:
                    normalized_df = (
                        self.outputs_optimisation_monthly if freq_token == 'monthly'
                        else self.outputs_optimisation_daily if freq_token == 'daily'
                        else self.outputs_optimisation_runperiod
                    )
                    (_, grouped) = self._split_dataframe_by_category(
                        df=normalized_df,
                        split_by=split_by,
                        source='optimisation',
                        drop_all_empty_output_columns=drop_all_empty_output_columns,
                    )
                    self.outputs_optimisation_aggregated_by_category[freq_token] = grouped

        return grouped if split_by is not None else aggregated_df

    def get_monthly_df_optimisation(
            self,
            agg_funcs: dict = None,
            only_pareto_optimal: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Monthly wrapper kept for backward compatibility.

        For non-monthly aggregation, use `get_output_df_optimisation(frequency=...)`.
        """
        return self.get_output_df_optimisation(
            agg_funcs=agg_funcs,
            only_pareto_optimal=only_pareto_optimal,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            start_date=start_date,
            skip_confirmation=skip_confirmation,
            normalize_per_m2=normalize_per_m2,
            frequency='monthly',
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
        )

    def get_daily_df_optimisation(
            self,
            agg_funcs: dict = None,
            only_pareto_optimal: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Convenience wrapper for daily aggregation of optimisation hourly results."""
        return self.get_output_df_optimisation(
            agg_funcs=agg_funcs,
            only_pareto_optimal=only_pareto_optimal,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            start_date=start_date,
            skip_confirmation=skip_confirmation,
            normalize_per_m2=normalize_per_m2,
            frequency='daily',
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
        )

    def get_runperiod_df_optimisation(
            self,
            agg_funcs: dict = None,
            only_pareto_optimal: bool = True,
            epw_filter: Union[str, List[str]] = None,
            simulation_indices: Optional[List[int]] = None,
            output_columns: Optional[List[str]] = None,
            include_summary_columns: bool = True,
            file_source: Literal['csv', 'eso'] = 'csv',
            eplus_install_dir: Optional[str] = None,
            only_run_period: bool = True,
            start_date: Optional[str] = None,
            skip_confirmation: bool = False,
            normalize_per_m2: bool = False,
            split_by: Optional[str] = None,
            drop_all_empty_output_columns: bool = True,
    ):
        """Convenience wrapper for runperiod aggregation of optimisation hourly results."""
        return self.get_output_df_optimisation(
            agg_funcs=agg_funcs,
            only_pareto_optimal=only_pareto_optimal,
            epw_filter=epw_filter,
            simulation_indices=simulation_indices,
            output_columns=output_columns,
            include_summary_columns=include_summary_columns,
            file_source=file_source,
            eplus_install_dir=eplus_install_dir,
            only_run_period=only_run_period,
            start_date=start_date,
            skip_confirmation=skip_confirmation,
            normalize_per_m2=normalize_per_m2,
            frequency='runperiod',
            split_by=split_by,
            drop_all_empty_output_columns=drop_all_empty_output_columns,
        )

    def get_hourly_df_columns(self):
        """Identifies the columns which contain hourly values, and save the names in a list, saved in the
        internal variable named outputs_hourly_columns. Supports both parametric and optimisation runs.
        
        Usage
        -----
        Use `SimulationBase.get_hourly_df_columns` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.get_hourly_df_columns()
        """
        import os
        import pandas as pd
        if getattr(self, 'last_run_type', None) == 'optimisation':
            if getattr(self, 'outputs_optimisation', None) is None or self.outputs_optimisation.empty:
                raise ValueError('Optimisation outputs not found. Run or load optimisation first.')
            self.outputs_hourly_columns = self._hourly_columns_from_first_readable_csv(self.outputs_optimisation, label='')
            return self.outputs_hourly_columns
        elif getattr(self, 'last_run_type', None) == 'parametric':
            if getattr(self, 'outputs_param_simulation', None) is None or self.outputs_param_simulation.empty:
                raise ValueError('Parametric outputs not found. Run or load parametric simulation first.')
            self.outputs_hourly_columns = identify_hourly_columns(self.outputs_param_simulation)
            if len(self.outputs_hourly_columns) > 0:
                return self.outputs_hourly_columns
            self.outputs_hourly_columns = self._hourly_columns_from_first_readable_csv(
                self.outputs_param_simulation, label='parametric ',
            )
            return self.outputs_hourly_columns
        else:
            raise ValueError('No previous simulation run type detected. Please run parametric or optimisation first.')

    def _hourly_columns_from_first_readable_csv(self, df: pd.DataFrame, label: str) -> list:
        """Numeric columns of the first readable simulation CSV of ``df``.

        Raises a FileNotFoundError that lists the CSV files checked (or why their paths are
        unknown) and the storage options of the run when no file can be read.
        """
        failures = []
        for (idx, row) in df.iterrows():
            path = None
            try:
                path = self._resolve_simulation_file_path(row=row, file_source='csv')
                if not os.path.exists(path):
                    failures.append((idx, f'Simulation output file not found: {path}'))
                    continue
                df_file = pd.read_csv(path, nrows=5)
                excluded_columns = {'Date/Time', 'date/time'}
                return [c for c in df_file.columns if c not in excluded_columns and pd.api.types.is_numeric_dtype(df_file[c])]
            except Exception as exc:
                failures.append((idx, str(exc) if path is None else f'Could not read {path}: {exc}'))
        raise FileNotFoundError(
            f'Could not find any valid {label}simulation output CSV files to infer hourly columns:\n'
            f'{self._describe_simulation_file_failures(failures)}\n{self._SIMULATION_FILES_STORAGE_HINT}'
        )
