# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The CSV files of the simulations: which files they are, what their names say, and their rows at one frequency.

A simulation has one CSV file, with a column for each output at each frequency
(``BLOCK1:ZONE1:Zone Operative Temperature [C](Hourly)``) and a row for each period of its shortest frequency; the
outputs of the longer frequencies have their values in the last row of each of their periods. There are two kinds
of file, and both are read:

- **That which EnergyPlus writes** (EnergyPlus 9.4 or later, with ``Output CSV`` set in ``OutputControl:Files``, as
  the models of AddAccis have it; :func:`accim.run.run_ep` leaves this one). Its rows are in the order of their
  dates, whatever the order in which the environments were simulated: the rows of a design day are among those of
  the run period, and where both have a value for the same date and output, that of the run period, simulated
  later, replaces that of the design day. So a design day on a day of the run period leaves no row of its own,
  but it leaves the values of its "month" and of its "run period" in the row of its last timestep. A file with the
  outputs of the months and of the run periods only has a row for each day in which a month of an environment ends,
  named after the month, with a blank before it (' January').
- **That of ReadVarsESO** (EnergyPlus 9.3 or earlier, or models without ``Output CSV``). It has one environment
  after the other, in the order in which they were simulated: the sizing periods first. Its daily rows are named
  ' 01/31', those of a file with the outputs of the months 'January', without the blank, and those of a file with the
  outputs of the run periods only, 'simdays=365'.

:func:`read_simulation_csv` gives the rows of one frequency of the run periods, with the parts of their dates and
the hours that each row lasts, which :func:`aggregate_rows` aggregates to a longer frequency: the outputs that are
rates in W are turned into the energy of each row in Wh first (whatever the frequency of the file), the outputs that
are not amounts (temperatures, percentages, air changes, factors...: :func:`is_averaged`) are averaged, and the others
are added up or averaged as the caller asks. The eio file of the simulation, beside the CSV file, says which
environments were simulated and when (:func:`read_environments`).
"""

import csv
import glob
import os
import re
import warnings
from dataclasses import dataclass
from typing import Callable, Dict, FrozenSet, Iterable, Iterator, List, Optional, Sequence, Set, Tuple, Union

import numpy as np
import pandas as pd

__all__ = [
    'AUXILIARY_CSV',
    'Environment',
    'FREQUENCIES',
    'NAME_PARTS',
    'SimulationRows',
    'aggregate_rows',
    'check_frequencies',
    'column_frequency',
    'column_units',
    'find_csv_files',
    'is_averaged',
    'name_fields',
    'read_columns',
    'read_energyplus_csv',
    'read_environments',
    'read_simulation_csv',
    'run_period_rows',
    'split_epw_name',
]

PathLike = Union[str, os.PathLike]

#: The frequencies of the outputs, from the shortest to the longest.
FREQUENCIES = ('timestep', 'hourly', 'daily', 'monthly', 'runperiod')
#: How EnergyPlus writes each frequency at the end of the names of the columns.
FREQUENCY_TOKENS = {'timestep': 'TimeStep', 'hourly': 'Hourly', 'daily': 'Daily', 'monthly': 'Monthly',
                    'runperiod': 'RunPeriod'}
#: The ends of the names of the CSV files of EnergyPlus and of Table that are not the outputs of a simulation.
AUXILIARY_CSV = ('Table.csv', 'Meter.csv', 'Zsz.csv', '[CSVconcatenated.csv', '[Rows_not_corr_agg.csv',
                 '[Rows_with_NaNs.csv')
#: The parts of the names of the output IDFs of AddAccis between the name of the input IDF and that of the EPW, in the
#: names of the CSV files of their simulations:
#: ``<Model>[CS_...[CA_...[CM_...[HM_...[VC_...[VO_...[MT_...[MW_...[AT_...[NS_...[<EPW>.csv``
NAME_PARTS = ('CS', 'CA', 'CM', 'HM', 'VC', 'VO', 'MT', 'MW', 'AT', 'NS')
#: The columns with the parts of the dates of the rows of each frequency of the files, besides 'Date/Time'.
DATE_PARTS = {
    'timestep': ['Month/Day', 'Month', 'Day', 'Hour', 'Minute', 'Second'],
    'hourly': ['Month/Day', 'Month', 'Day', 'Hour', 'Minute', 'Second'],
    'daily': ['Month/Day', 'Month', 'Day'],
    'monthly': ['Month'],
    'runperiod': [],
}
#: The units of the outputs that are averaged over time whatever the caller asks for the others (in lower case): those
#: with which EnergyPlus adds up no output (SetupOutputVariables.csv, in its installation folder, in the versions 8.9 to
#: 26.2), but for two air flows of the zones until 25.1; without W, which Table turns into energy, and with 1/K, of the
#: EMS of accim.
INTENSIVE_UNITS = frozenset([
    'c', 'k', 'deltac', '%', 'ach', 'm/s', 'deg', 'pa', 'w/m2', 'w/m2-k', 'kg/s', 'm3/s', 'lux', 'ppm', 'clo',
    'kgwater/kgdryair', 'met', 'w/w', 'btu/h-w', 'lum/w', 'w/k', 'k/w', 'k/m', 'w/m-k', 'w/m2-c', '1/k', 'l/s',
    'kgwater/s', 'kg/m2-s', 'kmol/s', 'umol/m2-s', 'rev/min', '1/hr', 'kpa', 'cd/m2', 'kgwater/kgair', 'kg/kg', 'kg/m3',
    'j/kg', 'kj/kg', 'j/kgwater', 'j/kg-k', 'rad', 'm2', 'a', 'v', 'ah', 'min'])
#: The share of the columns of a file under which it is faster to read only them than to read them all (measured with
#: files of 100 and 388 columns and 8760 rows).
USECOLS_SHARE = 1 / 3
#: The name of the column with the hours that each row lasts.
HOURS = 'Row hours'

# 'BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly)', or '...(Hourly:ON)' for an output with a schedule of its own
_FREQUENCY = re.compile(r'\((TimeStep|Hourly|Daily|Monthly|RunPeriod)(?::[^()]*)?\)\s*$', re.IGNORECASE)
_UNITS = re.compile(r'\[([^\]]*)\]\s*\([^()]*\)\s*$')
# Every frequency at the end of the names of the columns, from the shortest one, and the schedule of an output with one
# (in the files of ReadVarsESO)
_ENDS = ('each call', 'timestep', 'hourly', 'daily', 'monthly', 'runperiod', 'annual')
_END = re.compile(rf'\(({"|".join(_ENDS)})(:[^()]*)?\)\s*$', re.IGNORECASE)
# The date of a row without its hour: '07/01  ' or '2017-07-01T'
_MONTH_AND_DAY = re.compile(r'(0[1-9]|1[0-2])[/-]([0-3]\d)[ T]*$')
# The hour of the row with the values of a day: at its beginning if the dates are so (OutputControl:Timestamp)
_ENDS_OF_A_DAY = ('24:00:00', '00:00:00')
# The outputs of EnergyPlus that are a state, which it averages, though their units are those of amounts: the charge of
# a battery ([J]), the refrigerant of a system ([kg]), the water of a tank ([m3]), a height ([m]), the time since
# something began ([s])
_STATES = re.compile(r'charge state|energy stored|inventory mass|accumulation mass|storage tank volume|cumulative|'
                     r'elapsed time|start time before|\bheight\b|\blength\b')
# The outputs of EnergyPlus without units that it adds up, 17 of the 395 to 489 of each version: numbers of times
_NUMBERS_OF_TIMES = re.compile(r'iteration count|cycle on count|\bcalls\b|\bhours\b')
# The outputs of the programs of a model, of which neither EnergyPlus nor the CSV file says what they are
_OF_PROGRAMS = re.compile(r'^ems:|:pythonplugin:outputvariable')
# The dates of the rows: ' 07/15  00:10:00' (timestep and hourly rows), '07/15' (daily), 'January' (monthly) and
# 'simdays=365' (run period)
_TIME_STAMP = re.compile(r'^\s*(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2}):(\d{2})\s*$')
_DAY_STAMP = re.compile(r'^\s*(\d{1,2})/(\d{1,2})\s*$')
_SIMDAYS = re.compile(r'^\s*simdays\s*=\s*(\d+)\s*$', re.IGNORECASE)
_MONTHS = ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october',
           'november', 'december')
_DAYS_IN_MONTH = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
# The first day of each month (0 for 1 January) in a leap year, so that 29 February has a day of its own
_LEAP_MONTH_STARTS = (0, 31, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335)
_LEAP_MONTH_STARTS_ARRAY = np.array(_LEAP_MONTH_STARTS)
# The day before the first one of each month in a year that is not a leap year
_MONTH_STARTS = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
# The dates of the environments in the eio file: '07/15' (a design day) or '03/01/2017' (a run period)
_EIO_DATE = re.compile(r'^(\d{1,2})/(\d{1,2})(?:/(\d{1,4}))?$')
# Where a line of the eio file begins in the previous one: 'Environment:Special Days,...,12/25,  1Environment,...'
_NEXT_ENVIRONMENT = re.compile(r'(?<=\d)(?=Environment[,:])')
# What could not be found out about the rows of a file (the notes of SimulationRows)
_NOTE_EIO = ('its eio file does not have the environments of its rows (it may be that of another simulation), so the '
             'design days are told from the rows')
_NOTE_REPEATED = ('its run periods simulate some dates more than once, and EnergyPlus writes one row for each date: it '
                  'only has the values of the last time (the ESO file has them all)')
_NOTE_ONE_DAY = ('all its environments last one day, so the design days cannot be told from the run period without '
                 'the eio file of the simulation: the last one is taken for the run period')
_NOTE_MONTHS = ('it has the outputs of the months or of the run periods only and no eio file of the simulation: each '
                'month is taken as whole, and the months of the design days, if the model simulates them, are not '
                'told from those of the run period')
_NOTE_DAYS = ('the days of its run period are not known without the eio file of the simulation, so its outputs in W '
              'cannot be turned into energy (they have no value)')
# 'Present', 'RCP85-2100', 'ssp245-2050', 'RCP8.5', 'SSP2-4.5'...
_SCENARIO = re.compile(r'^(present|rcp\s?\d(\.?\d)?|ssp\d{3}|ssp\d-\d\.\d|a1b|a2|b1)$', re.IGNORECASE)
_YEAR = re.compile(r'^(19|20|21)\d{2}$')


# The files and their names ---------------------------------------------------------------------------------------

def find_csv_files(datasets: Optional[Sequence[PathLike]] = None, path: Optional[PathLike] = None) -> List[str]:
    """The CSV files of the simulations to read.

    :param datasets: The files (names in ``path``, or paths); None or an empty list for every CSV file of ``path``.
    :param path: The folder of the files; None for the working folder.
    :return: Their paths, without the files that are not the outputs of a simulation (:data:`AUXILIARY_CSV`), in
        the order given, or by name.
    :raises FileNotFoundError: If a file of ``datasets`` does not exist.
    :raises ValueError: If there is no CSV file of a simulation to read.
    """
    folder = os.fspath(path) if path is not None else ''
    if datasets:
        files = [os.path.join(folder, os.fspath(name)) if folder and not os.path.isabs(os.fspath(name))
                 else os.fspath(name) for name in datasets]
        missing = [name for name in files if not os.path.isfile(name)]
        if missing:
            raise FileNotFoundError(f'The CSV files {missing} of datasets do not exist'
                                    + (f' in {folder!r}.' if folder else ' in the working folder.'))
    else:
        files = sorted(glob.glob(os.path.join(glob.escape(folder), '*.csv')))
    files = [name for name in files if not name.endswith(AUXILIARY_CSV)]
    if not files:
        where = repr(folder) if folder else 'the working folder'
        raise ValueError(f'There are no CSV files of simulations to read in {where}'
                         + (' among those of datasets.' if datasets else
                            ': give the folder with path, or the files with datasets.'))
    return files


def name_fields(source: str) -> List[str]:
    """The fields of the name of the CSV file of a simulation: the model, the arguments of AddAccis and the EPW.

    The names of the simulations of the output IDFs of AddAccis have their parts separated by '['
    ('<Model>[CS_...[CA_...[...[NS_...[<EPW>.csv'); those of other IDFs, such as the ones with the setpoints based on
    the PMV, which :func:`accim.run.run_ep` names '<IDF>[<EPW>.csv', give the name of the IDF, the arguments of
    AddAccis as not applicable ('CS_X', 'CA_X'... 'NS_X') and the name of the EPW.

    :param source: The name of the file, with its extension.
    :return: The model, the ten arguments (:data:`NAME_PARTS`) and the EPW (with the extension of the file).
    :raises ValueError: If the name has another number of parts.
    """
    parts = str(source).split('[')
    if len(parts) == len(NAME_PARTS) + 2:
        return parts
    if len(parts) == 2:
        return [parts[0], *[f'{part}_X' for part in NAME_PARTS], parts[1]]
    raise ValueError(f"The name of the CSV file '{source}' is not that of a simulation of run_ep: '<output IDF of "
                     f"AddAccis>[<EPW>.csv' ({len(NAME_PARTS) + 2} parts separated by '[') or '<IDF>[<EPW>.csv'. "
                     f"Leave it out with the argument datasets, or move it to another folder.")


def split_epw_name(name: str) -> Dict[str, str]:
    """The country, the city, the scenario and the year that the name of an EPW file says.

    The names that :func:`accim.data.preprocessing.rename_epw_files` gives are 'Country_City_Scenario-Year'
    ('Spain_Seville_RCP85-2100') or 'Country_City_Present'. Other names are read as far as they can be: the
    scenario and the year may be two parts ('Seville_ssp245_2050'), the country may be missing ('Seville_Present'),
    a name without a scenario is of the present ('Seville'), and the future file that
    :func:`accim.data.morphing.morph_epws` makes from a file of the present has the scenario and the year of the
    future ('Spain_Seville_Present_ssp245_2050').

    :param name: The name of the EPW file, without its extension.
    :return: ``{'EPW_Country_name': ..., 'EPW_City_or_subcountry': ..., 'EPW_Scenario-Year': ..., 'EPW_Scenario':
        ..., 'EPW_Year': ...}``; the year is 'Present' when the name has none, and the country or the city that the
        name does not have is ''.
    """
    parts = [part for part in str(name).split('_')]
    scenario, year = 'Present', 'Present'
    if len(parts) >= 2 and _YEAR.match(parts[-1]) and _SCENARIO.match(parts[-2]):
        # 'Seville_ssp245_2050'
        scenario, year = parts[-2], parts[-1]
        parts = parts[:-2]
    elif len(parts) >= 2 and '-' in parts[-1] and _YEAR.match(parts[-1].rsplit('-', 1)[1]):
        # 'Spain_Seville_RCP85-2100'
        scenario, year = parts[-1].rsplit('-', 1)
        parts = parts[:-1]
    elif len(parts) >= 2 and _SCENARIO.match(parts[-1]):
        # 'Spain_Seville_Present'
        scenario = parts[-1]
        parts = parts[:-1]
    elif len(parts) >= 3:
        # Three parts or more whose last one is not a known scenario: taken as the scenario, as before
        scenario, _, year = parts[-1].partition('-')
        year = year or 'Present'
        parts = parts[:-1]
    if scenario.lower() != 'present' and len(parts) >= 2 and parts[-1].lower() == 'present':
        # A future file made from a file of the present ('Spain_Seville_Present_ssp245_2050', as morph_epws names
        # them): the scenario is that of the future
        parts = parts[:-1]
    if len(parts) >= 2:
        country, city = parts[0], '_'.join(parts[1:])
    else:
        country, city = '', '_'.join(parts)
    scenario_year = scenario if year == 'Present' else f'{scenario}-{year}'
    return {'EPW_Country_name': country, 'EPW_City_or_subcountry': city, 'EPW_Scenario-Year': scenario_year,
            'EPW_Scenario': scenario, 'EPW_Year': year}


# The columns -----------------------------------------------------------------------------------------------------

def column_frequency(column: str) -> Optional[str]:
    """The frequency of a column of a CSV file of EnergyPlus ('hourly' for '... [C](Hourly)' and for
    '... [C](Hourly:ON)', an output with a schedule of its own), or None if its name does not end with one."""
    match = _FREQUENCY.search(str(column))
    return match.group(1).lower() if match else None


def column_units(column: str) -> Optional[str]:
    """The units of a column of a CSV file of EnergyPlus ('C' for '... [C](Hourly)', '' for '... [](Hourly)'), or
    None if its name has none."""
    match = _UNITS.search(str(column))
    return match.group(1).strip() if match else None


def check_frequencies(source_frequency: str, frequency: str) -> None:
    """Check the frequency of the outputs to read and that of the table.

    :raises ValueError: If one of them is not one of :data:`FREQUENCIES`, or if the frequency of the table is
        shorter than that of the outputs.
    """
    for name, value in (('source_frequency', source_frequency), ('frequency', frequency)):
        if value not in FREQUENCIES:
            raise ValueError(f'{name}={value!r} is not valid. The valid frequencies are: {list(FREQUENCIES)}.')
    if FREQUENCIES.index(frequency) < FREQUENCIES.index(source_frequency):
        longer = list(FREQUENCIES[FREQUENCIES.index(source_frequency):])
        raise ValueError(f'frequency={frequency!r} is shorter than source_frequency={source_frequency!r}: the rows '
                         f'cannot be split. With these outputs, the frequency of the table can be: {longer}.')


# The rows --------------------------------------------------------------------------------------------------------

@dataclass
class SimulationRows:
    """The rows of one frequency of the CSV file of a simulation.

    :ivar rows: The table: 'Date/Time', the parts of the date of each row (:data:`DATE_PARTS`), the outputs of the
        frequency (the rates in W as they are in the file) and :data:`HOURS`, the hours that each row lasts. The rows
        of each run period are in the order of their dates, from its first day.
    :ivar frequency: The frequency of the rows.
    :ivar timesteps_per_hour: The rows of each hour of the file (1 unless it has outputs at each timestep).
    :ivar sizing_rows: The rows of the file with values of the frequency that are of sizing periods and were left
        out.
    :ivar notes: What could not be found out about the rows of the file: an eio file that is not that of its rows,
        design days that cannot be told from the run period, a run period whose days are not known.
    """
    rows: pd.DataFrame
    frequency: str
    timesteps_per_hour: int = 1
    sizing_rows: int = 0
    notes: Tuple[str, ...] = ()


@dataclass(frozen=True)
class Environment:
    """An environment that EnergyPlus simulated: a sizing period (a design day, or some days of the weather file) or
    a run period, as the eio file of the simulation says it.

    :ivar name: Its name.
    :ivar kind: Its type ('SizingPeriod:DesignDay', 'WeatherFileRunPeriod', and, for the sizing periods with days of
        the weather file, 'User Selected WeatherFile RunPeriod (Design)' or 'User Selected WeatherFile Typical/Extreme
        Period (Design)=' and the name of the period).
    :ivar start: The month and the day of its first day.
    :ivar end: The month and the day of its last day.
    :ivar days: The days that it lasts; 0 if the eio file does not say it.
    :ivar year: The year of its first day; 0 if the eio file does not say it, as for the design days.
    """
    name: str
    kind: str
    start: Tuple[int, int]
    end: Tuple[int, int]
    days: int = 0
    year: int = 0

    @property
    def sizing(self) -> bool:
        """Whether it is a sizing period."""
        return self.kind.lower().startswith('sizingperiod') or '(design)' in self.kind.lower()


@dataclass
class _Written:
    """One of the times that EnergyPlus writes an environment in the eio file.

    :ivar environment: The environment.
    :ivar listed: Whether there is a line 'Environment' of it, or only the data of its design day.
    :ivar with_data: Whether the data of its design day were read.
    :ivar simulated: Whether its warm-up days come after it.
    """
    environment: Environment
    listed: bool = True
    with_data: bool = False
    simulated: bool = False


def _environment_lines(eio_path: PathLike) -> Iterator[List[str]]:
    """The fields of the lines of an eio file about its environments ('Environment', 'Environment:WarmupDays'...).

    EnergyPlus 9.4 to 9.6 does not end the lines of the special days of a run period, so the next one is in them.
    """
    with open(eio_path, 'r', encoding='latin-1') as lines:
        for line in lines:
            if line.lstrip().startswith('Environment'):
                for part in _NEXT_ENVIRONMENT.split(line):
                    yield [field.strip() for field in part.split(',')]


def read_environments(eio_path: PathLike) -> List[Environment]:
    """The environments that EnergyPlus simulated, in their order, from the lines 'Environment' of an eio file.

    With the HVAC sizing simulation of the model (``Do HVAC Sizing Simulation for Sizing Periods``), EnergyPlus goes
    through the list of environments several times, and writes it each time, but simulates each one once: the time that
    its warm-up days ('Environment:WarmupDays') are after it. The design days of that simulation come first. They are
    not in the list if the model does not simulate its sizing periods: only their data are, with the day of the year of
    each one ('Environment:Design Day Misc'). Those with days of the weather file are never in the file, nor here.

    :param eio_path: The eio file.
    :return: The environments; an empty list if the file has none, or if one of those lines cannot be read.
    """
    written: List[_Written] = []
    for fields in _environment_lines(eio_path):
        if fields[0] == 'Environment:WarmupDays' and written:
            written[-1].simulated = True
        elif fields[0] == 'Environment:Design Day Misc' and len(fields) > 1 and fields[1].isdigit():
            if written and written[-1].environment.sizing and not written[-1].with_data:
                written[-1].with_data = True
                continue
            month = int(np.searchsorted(_MONTH_STARTS, int(fields[1])))
            day = (month, int(fields[1]) - _MONTH_STARTS[month - 1])
            environment = Environment(f'HVAC Sizing {len(written)}', 'SizingPeriod:DesignDay', day, day, 1)
            written.append(_Written(environment, listed=False, with_data=True))
        elif fields[0] == 'Environment':
            dates = [_EIO_DATE.match(field) for field in fields[3:5]]
            if len(dates) < 2 or not all(dates):
                return []
            start, end = [(int(date.group(1)), int(date.group(2))) for date in dates]
            if not all(1 <= month <= 12 and 1 <= day <= 31 for month, day in (start, end)):
                return []
            days = int(fields[6]) if len(fields) > 6 and fields[6].isdigit() else 0
            written.append(_Written(Environment(fields[1], fields[2], start, end, days, int(dates[0].group(3) or 0))))
    last: Dict[Environment, int] = {}  # the time that each environment was simulated, or the last one without it
    for time, one in enumerate(written):
        if one.simulated or (one.listed and not written[last.get(one.environment, time)].simulated):
            last[one.environment] = time
    return [written[time].environment for time in sorted(last.values())]


def _eio_beside(csv_path: PathLike) -> Optional[str]:
    """The eio file of the simulation of a CSV file: that with its name, in its folder; None if there is none."""
    folder, name = os.path.split(os.fspath(csv_path))
    eio = os.path.join(folder, (name[:-len('.csv')] if name.lower().endswith('.csv') else name) + '.eio')
    return eio if os.path.isfile(eio) else None


def _parsed_stamps(stamps: pd.Series) -> pd.DataFrame:
    """The dates of the rows of a CSV file: their kind ('time', 'day', 'month', 'runperiod' or '' for those that are
    not read), month, day, hour, minute, second, for the rows of a run period of ReadVarsESO, its days, and whether
    there is a blank before the date."""
    text = stamps.astype(str)
    parsed = pd.DataFrame({'kind': '', 'month': 0, 'day': 0, 'hour': 0, 'minute': 0, 'second': 0, 'days': 0,
                           'blank': text.str.startswith(' ')}, index=stamps.index)
    time = text.str.extract(_TIME_STAMP)
    is_time = time[0].notna()
    if is_time.any():
        parsed.loc[is_time, 'kind'] = 'time'
        parsed.loc[is_time, ['month', 'day', 'hour', 'minute', 'second']] = time[is_time].astype(int).to_numpy()
    rest = ~is_time
    if rest.any():
        day = text[rest].str.extract(_DAY_STAMP)
        is_day = day[0].notna()
        if is_day.any():
            positions = is_day[is_day].index
            parsed.loc[positions, 'kind'] = 'day'
            parsed.loc[positions, ['month', 'day']] = day.loc[positions].astype(int).to_numpy()
        names = text[rest].str.strip().str.lower()
        is_month = names.isin(_MONTHS)
        if is_month.any():
            positions = is_month[is_month].index
            parsed.loc[positions, 'kind'] = 'month'
            parsed.loc[positions, 'month'] = [_MONTHS.index(name) + 1 for name in names[positions]]
        simdays = text[rest].str.extract(_SIMDAYS)
        is_run = simdays[0].notna()
        if is_run.any():
            positions = is_run[is_run].index
            parsed.loc[positions, 'kind'] = 'runperiod'
            parsed.loc[positions, 'days'] = simdays.loc[positions, 0].astype(int).to_numpy()
    # A date that does not exist is not read
    dated = parsed['kind'].isin(['time', 'day'])
    wrong = dated & ~(parsed['month'].between(1, 12) & parsed['day'].between(1, 31) & parsed['hour'].between(0, 24)
                      & parsed['minute'].between(0, 59) & parsed['second'].between(0, 59))
    parsed.loc[wrong, 'kind'] = ''
    return parsed


def _day_of_year(month, day):
    """The day of the year of a date, from 0, in a leap year (so that 29 February has a day of its own)."""
    return _LEAP_MONTH_STARTS_ARRAY[np.asarray(month) - 1] + np.asarray(day) - 1


def _is_next_day(before, after):
    """Whether a day of the year is the one after another (1 March after 28 February too)."""
    return ((after - before) % 366 == 1) | ((before == 58) & (after == 60))


def _span(environment: Environment) -> int:
    """The days of an environment: those of the eio file or, without them, those from its first day to its last one
    in a year that is not a leap year."""
    if environment.days > 0:
        return environment.days
    start = _MONTH_STARTS[environment.start[0] - 1] + environment.start[1]
    end = _MONTH_STARTS[environment.end[0] - 1] + environment.end[1]
    return (end - start) % 365 + 1


def _months(environment: Environment) -> List[Tuple[int, int, int]]:
    """The months of an environment, in their order: the number of each one, the last of its days that is of the
    environment, and how many are. One of its years has a 29 February if only so it ends on its last day: the leap year
    of the calendar, if it may be more than one (an environment of more than a year)."""
    first = None
    of_calendar = -environment.year % 4 + 1 if environment.year else 4
    for leap_year in (of_calendar, 4, 3, 2, 1):  # (4 is none, if the environment does not last so many years)
        months, left, year = [], _span(environment), 1
        month, day = environment.start
        while left > 0:
            length = 29 if month == 2 and (year - leap_year) % 4 == 0 else _DAYS_IN_MONTH[month - 1]
            days = max(min(length - day + 1, left), 1)
            months.append((month, day + days - 1, days))
            left -= days
            year += month == 12
            month, day = month % 12 + 1, 1
            if year > 1 and months[-1][:2] == (2, 29):
                # EnergyPlus (9.4 to 26.2) gives 29 days to the February of the first year only: in the others, it ends
                # the month on the 28th, and counts the 29th with March (or as another February, if it is the last day)
                months[-1] = (2, 28, days - 1)
                if left > 0:
                    left, day = left + 1, 0
                else:
                    months.append((2, 29, 1))
        if months[-1][:2] == environment.end:
            return months
        first = first or months
    return first


def days_of(environment: Environment) -> List[Tuple[int, int]]:
    """The days of an environment, in their order: the month and the day of each one."""
    # The 29 February that EnergyPlus counts with March (see _months) is the day before the first one
    return [(month, day) if day else (2, 29) for month, last, length in _months(environment)
            for day in range(last - length + 1, last + 1)]


def repeats_dates(environment: Environment) -> bool:
    """Whether an environment lasts more than a year, so that some of its dates are simulated more than once."""
    return environment.days > 366 or (environment.days == 366 and environment.start == environment.end)


def _days_in_order(environments: Sequence[Environment], days: np.ndarray) -> Optional[np.ndarray]:
    """The environment of each day of a file whose days are those of the environments one after the other, as
    ReadVarsESO writes them; None if they are not."""
    found = np.empty(len(days), dtype=int)
    position = 0
    for number, environment in enumerate(environments):
        span = _span(environment)
        chunk = days[position:position + span]
        if len(chunk) != span or chunk[0] != _day_of_year(*environment.start) \
                or chunk[-1] != _day_of_year(*environment.end) or not _is_next_day(chunk[:-1], chunk[1:]).all():
            return None
        found[position:position + span] = number
        position += span
    return found if position == len(days) else None


def _days_by_date(environments: Sequence[Environment], days: np.ndarray) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    """The environment of each day of a file whose rows are in the order of their dates, as EnergyPlus writes them, and
    its place among the days of the environment: a row has the values of the last environment with its date (the run
    periods are simulated after the design days), and those of the last time that it simulated it. None if the days are
    not those of the environments."""
    found, place, in_file = np.full(366, -1), np.zeros(366), np.zeros(366, dtype=bool)
    in_file[days] = True
    for number, environment in enumerate(environments):
        of_environment = _day_of_year(*np.transpose(days_of(environment)))
        found[of_environment] = number
        place[of_environment] = np.arange(len(of_environment))  # (that of the last time, if a day is repeated)
    run_periods = [number for number, environment in enumerate(environments) if not environment.sizing]
    if (found[days] == -1).any() or (np.isin(found, run_periods) & ~in_file).any():
        return None
    return found[days], place[days]


@dataclass
class _Units:
    """The periods of the rows of a file, each of one environment: the days of a file with timestep, hourly or daily
    rows; the months of a file with the outputs of the months and of the run periods only; or the run periods of a file
    of ReadVarsESO with their outputs only.

    :ivar of_row: The period of each row of the file, numbered in the order of the file; -1 for the rows without one.
    :ivar environment: The environment of each period.
    :ivar place: The place in time of each period among those of its environment.
    :ivar month: The month of each period, or its place among those of its environment (0 for the run periods of
        ReadVarsESO): the periods in a row with the same one are of the same month.
    :ivar days: The days of each period.
    :ivar sizing: Whether each environment is a sizing period.
    :ivar known: Whether the days of each environment are known (those of its periods are all of them).
    :ivar notes: What could not be found out.
    """
    of_row: np.ndarray
    environment: np.ndarray
    place: np.ndarray
    month: np.ndarray
    days: np.ndarray
    sizing: Dict[int, bool]
    known: Dict[int, bool]
    notes: List[str]


def _units_of_days(parsed: pd.DataFrame, rows: np.ndarray, environments: Sequence[Environment]) -> _Units:
    """The days of a file with timestep, hourly or daily rows (``rows``, their positions), and their environments."""
    kind = parsed['kind'].to_numpy()[rows]
    month, day = parsed['month'].to_numpy()[rows], parsed['day'].to_numpy()[rows]
    date = _day_of_year(month, day)
    time = np.where(kind == 'day', 86400, parsed['hour'].to_numpy()[rows] * 3600
                    + parsed['minute'].to_numpy()[rows] * 60 + parsed['second'].to_numpy()[rows])
    later = (date[1:] == date[:-1]) & (time[1:] > time[:-1])
    # A block: rows that follow each other in time. A day of a block: its rows of one date
    new_block = np.r_[True, ~(later | _is_next_day(date[:-1], date[1:]))]
    new_day = np.r_[True, ~later]
    of_row = np.full(len(parsed), -1)
    of_row[rows] = np.cumsum(new_day) - 1
    first = np.flatnonzero(new_day)
    last_row = np.r_[first[1:] - 1, len(date) - 1]
    days, block = date[first], (np.cumsum(new_block) - 1)[first]
    # A whole day: equal steps from its first row to 24:00
    whole = (time[last_row] == 86400) & ((last_row - first + 1) * time[first] == 86400)
    month_of_day = month[first]
    in_date_order = bool(((date[1:] > date[:-1]) | later).all())
    count = len(days)
    notes: List[str] = []

    found, place = None, np.arange(count, dtype=float)
    if environments:
        found = _days_in_order(environments, days)
        if found is None and in_date_order:
            by_date = _days_by_date(environments, days)
            if by_date is not None:
                found, place = by_date
                if any(environment.days > (found == number).sum() for number, environment in enumerate(environments)
                       if not environment.sizing):
                    notes.append(_NOTE_REPEATED)
        if found is None:
            notes.append(_NOTE_EIO)
    if found is not None:
        sizing = {number: environment.sizing for number, environment in enumerate(environments)}
    else:
        # Without the environments of the eio file: the blocks, and those of one whole day are design days
        found = block.copy()
        last = int(found[-1])
        if in_date_order and last > 0 and days[0] == 0 and days[-1] == 365:
            # Rows in the order of their dates from 1 January to 31 December, with a gap: a run period that goes
            # through the end of the year, whose last days are the first rows
            beginning = found == 0
            found[beginning] = last
            place[beginning] += count
        numbers = [int(number) for number in np.unique(found)]
        one_day = {number for number in numbers if int((found == number).sum()) == 1 and whole[found == number][0]}
        if len(numbers) == 1:
            one_day = set()
        elif len(one_day) == len(numbers):
            one_day.discard(last)
            notes.append(_NOTE_ONE_DAY)
        elif not in_date_order:
            # In the order of ReadVarsESO the run period is the last one, whatever it lasts
            one_day.discard(last)
        sizing = {number: number in one_day for number in numbers}
    for leap_day in np.flatnonzero(days == _day_of_year(2, 29)):
        of_environment = np.flatnonzero(found == found[leap_day])
        if days[of_environment[np.argmin(place[of_environment])]] > days[leap_day]:
            # The environment began in the year before: EnergyPlus counts the day with March (see _months)
            month_of_day[leap_day] = 3
    known = {number: True for number in sizing}
    return _Units(of_row, found, place, month_of_day, np.ones(count), sizing, known, notes)


def _units_of_months(parsed: pd.DataFrame, rows: np.ndarray, environments: Sequence[Environment]) -> _Units:
    """The months of a file with the outputs of the months and of the run periods only (``rows``, the positions of
    its rows), and their environments."""
    month = parsed['month'].to_numpy()[rows]
    count = len(month)
    of_row = np.full(len(parsed), -1)
    of_row[rows] = np.arange(count)
    notes: List[str] = []
    if environments:
        expected = [[(name, length) for name, _, length in _months(environment)] for environment in environments]
        sizing = {number: environment.sizing for number, environment in enumerate(environments)}
        known = {number: True for number in sizing}
        # The periods of the environments: the number of each one, its place, its month, its last day and its days
        months = [(number, place, *item) for number, environment in enumerate(environments)
                  for place, item in enumerate(_months(environment))]
        whole = [(number, 0, *environment.end, _span(environment)) for number, environment in enumerate(environments)]
        # As ReadVarsESO writes them, one environment after the other; and as EnergyPlus does: a row for each day in
        # which a month of an environment ends (or, in a file with the outputs of the run periods only, an environment),
        # in the order of those days, whatever their environment. A run period, simulated after the design days,
        # replaces the values of the one that ends on the same day
        orders = [(months, months)]
        for periods in (months, whole):
            by_day = {item[2:4]: item for item in periods}
            orders.append((periods, [by_day[day] for day in sorted(by_day)]))
        if parsed['blank'].to_numpy()[rows].any():
            # Both orders can give the same months (a design day of 21 July and a run period of 1 to 7 July), and only
            # EnergyPlus writes a blank before their names
            orders.append(orders.pop(0))
        for (periods, in_file) in orders:
            if [item[2] for item in in_file] == month.tolist():
                if sum(not sizing[item[0]] for item in in_file) < sum(not sizing[item[0]] for item in periods):
                    notes.append(_NOTE_REPEATED)
                # (each row is a month of its own, also the two in a row that February may be: see _months)
                place = np.array([item[1] for item in in_file])
                return _Units(of_row, np.array([item[0] for item in in_file]), place.astype(float), place,
                              np.array([item[4] for item in in_file], dtype=float), sizing, known, notes)
        if count == 1 or (month[1:] > month[:-1]).all():
            # In the order of the months, as EnergyPlus writes them: the month of a design day that is also of a run
            # period has the values of the run period
            found, days, place = np.full(count, -1), np.full(count, np.nan), np.zeros(count)
            # The sizing periods first: the run periods, simulated after them, replace their values
            for number in sorted(sizing, key=lambda number: (not sizing[number], number)):
                for position, (name, length) in enumerate(expected[number]):
                    here = month == name
                    found[here], days[here], place[here] = number, length, position
            complete = all(int((found == number).sum()) == len({name for name, _ in expected[number]})
                           for number in sizing if not sizing[number])
            if (found != -1).all() and complete:
                return _Units(of_row, found, place, month, days, sizing, known, notes)
            # A file with the outputs of the run periods only: one row for each environment, named after the month
            # of its last day
            found, days = np.full(count, -1), np.full(count, np.nan)
            for number in sorted(sizing, key=lambda number: (not sizing[number], number)):
                here = month == environments[number].end[0]
                found[here], days[here] = number, _span(environments[number])
            if (found != -1).all() and all(int((found == number).sum()) == 1
                                           for number in sizing if not sizing[number]):
                return _Units(of_row, found, np.zeros(count), month, days, sizing, known, notes)
        notes.append(_NOTE_EIO)
    # Without the environments of the eio file, the months of the design days cannot be told from those of a run
    # period, nor the month in which a run period ends from the others: every row is kept, each as a period of its
    # own
    found = np.arange(count)
    numbers = list(range(count))
    notes.append(_NOTE_MONTHS)
    return _Units(of_row, found, np.zeros(count), month,
                  np.array([_DAYS_IN_MONTH[name - 1] for name in month], dtype=float),
                  {number: False for number in numbers}, {number: False for number in numbers}, notes)


def _units_of_run_periods(parsed: pd.DataFrame, rows: np.ndarray, environments: Sequence[Environment]) -> _Units:
    """The run periods of a file of ReadVarsESO with their outputs only (``rows``, the positions of its rows): each
    row is an environment, with its days ('simdays=365')."""
    days = parsed['days'].to_numpy()[rows]
    count = len(days)
    of_row = np.full(len(parsed), -1)
    of_row[rows] = np.arange(count)
    notes: List[str] = []
    if len(environments) == count and all(not environment.days or environment.days == length
                                          for environment, length in zip(environments, days)):
        sizing = {number: environment.sizing for number, environment in enumerate(environments)}
    else:
        if environments:
            notes.append(_NOTE_EIO)
        sizing = {number: bool(length == 1 and number < count - 1) for number, length in enumerate(days)}
    return _Units(of_row, np.arange(count), np.zeros(count), np.zeros(count, dtype=int), days.astype(float), sizing,
                  {number: True for number in sizing}, notes)


def _units(parsed: pd.DataFrame, environments: Sequence[Environment]) -> Optional[_Units]:
    """The periods of the rows of a file and their environments; None if no row has a date that is read."""
    kind = parsed['kind'].to_numpy()
    for kinds, function in ((('time', 'day'), _units_of_days), (('month',), _units_of_months),
                            (('runperiod',), _units_of_run_periods)):
        rows = np.flatnonzero(np.isin(kind, kinds))
        if len(rows):
            return function(parsed, rows, environments)
    return None


def _two_digits(numbers: pd.Series) -> pd.Series:
    return numbers.astype(int).astype(str).str.zfill(2)


def _date_texts(dates: pd.Series) -> pd.Series:
    """The dates of the rows of a file as text, without the blanks around them; '' for a row without one, which
    ``astype(str)`` leaves empty with pandas 3 and makes 'nan' with pandas 2."""
    return dates.astype(str).where(dates.notna(), '').str.strip()


@dataclass(frozen=True)
class LateValues:
    """The values of a CSV file of EnergyPlus that are one column late (:func:`late_values`).

    :param names: The names with which its columns are read, without its header: those of the file, and an empty one for
        the values of its only output.
    :param dates: The dates of the rows with a value of the first output in the column of the second one; None if they
        are all the rows.
    """
    names: Tuple[str, ...]
    dates: Optional[FrozenSet[str]] = None

    def put_back(self, table: pd.DataFrame, empty=np.nan) -> pd.DataFrame:
        """The table with those values in the column of the first output.

        :param table: The rows of the file, or some of them, with its first three columns at least.
        :param empty: What the table has where there is no value.
        """
        date, first, second = self.names[:3]
        no_first, no_second = [(table[name].isna() | (table[name] == '')).to_numpy() for name in (first, second)]
        late = no_first & ~no_second
        if self.dates is not None:
            late &= _date_texts(table[date]).isin(self.dates).to_numpy()
        if late.any():
            table = table.copy()
            table[first] = table[first].where(~late, table[second])
            table[second] = table[second].where(~late, empty)
        return table


def _last_days(dates: Iterable[str], of_months: bool) -> Set[str]:
    """The days in which the run periods of a file of EnergyPlus end, from the dates of its rows ('07/01  24:00:00' or
    '2017-07-01T24:00:00'), without their hours: those before a day that the file does not have; or those in which their
    months end."""
    parts = {day: _MONTH_AND_DAY.search(day) for day in dict.fromkeys(date[:-8] for date in dates)}
    days = [day for day, part in parts.items() if part]
    months = [int(parts[day][1]) for day in days]
    numbers = [int(_day_of_year(month, int(parts[day][2]))) for month, day in zip(months, days)]
    last = [not _is_next_day(number, following) or (of_months and month != next_month)
            for number, following, month, next_month in zip(numbers, numbers[1:], months, months[1:])]
    return {day for day, is_last in zip(days, [*last, True]) if is_last}


def late_values(csv_path: PathLike, names: Sequence[str], encoding: Optional[str] = None) -> Optional[LateValues]:
    """The values of a CSV file of EnergyPlus that are one column late (:func:`read_energyplus_csv`), or None.

    The rows with a value of the second output only have the same text, so they are told apart by their dates. An output
    has a value wherever a period of its frequency ends: the one alone at 08:00 is of an hourly output, and not of the
    one of each step of the systems beside it, whose last step before may be at 07:59; and the one alone at 01:00 is not
    of a daily output. A row with the value of the first output alone in its own column says that no value of the file
    is late: ReadVarsESO wrote it, or EnergyPlus 9.4.

    If an output has a schedule of its own that leaves some values out, EnergyPlus writes the others in the first rows,
    one after another, and does not say here that it has a schedule. If that of the shortest frequency has no more
    values, those of the other one are alone after them. With two outputs of the same frequency there is no way to know
    of which one they are: they are left as they are, and :func:`read_energyplus_csv` warns.

    :param csv_path: The CSV file.
    :param names: The names of its columns.
    :param encoding: Its encoding; UTF-8 by default.
    """
    ends = [_END.search(str(name)) for name in names[1:]]
    if not ends or str(names[0]).strip() != 'Date/Time' or None in ends[:2] or any(end and end[2] for end in ends):
        return None  # (only ReadVarsESO writes the schedule of an output in its name)
    frequencies = [end[1].lower() for end in ends[:2]]
    dates, alone, without, others = [], [], [], []
    with open(csv_path, encoding=encoding or 'utf-8', newline='') as lines:
        next(lines, None)
        if len(ends) == 1:
            return LateValues((*names, '')) if next(lines, '').count(',') == 2 else None
        if frequencies[0] == frequencies[1]:
            return None
        for line in lines:
            date, *values = line.rstrip('\r\n,').split(',', 3)
            if len(values) == 1:
                return None
            date = date.strip()
            dates.append(date)
            if not any(values[:2]):
                without.append(date)
            elif len(values) == 2 and not values[0]:
                alone.append(date)
            else:
                others.append((date, values[:2]))
    shortest, longest = sorted(frequencies, key=_ENDS.index)
    ended = set()  # the dates of the values alone that are of the output with the longest frequency
    times = {date[-8:] for date in alone}.union(date[-8:] for date, values in others if all(values))
    if shortest == 'each call' or (shortest in ('timestep', 'hourly', 'daily')
                                   and any(date[-8:] in times for date in without)):
        if longest == 'timestep':
            minutes = {date[-5:] for date, values in others if values[frequencies.index(longest)]}
            ended = {date for date in alone if date[-5:] in minutes}
        elif longest == 'hourly':
            ended = {date for date in alone if date.endswith(':00:00')}
        else:
            ended = {date for date in alone if date[-8:] in _ENDS_OF_A_DAY}
            if ended and longest != 'daily':
                days = _last_days(dates, of_months=longest == 'monthly')
                ended = {date for date in ended if date[:-8] in days}
                if (shortest, longest) == ('each call', 'runperiod'):
                    # If the run period goes on after 31 December, the value is that of the last step, not at 23:59
                    ended = {date for date in ended if f'{date[:-8]}23:59:00' in dates}
    late = ended if frequencies[0] == longest else set(alone) - ended
    return LateValues(tuple(names), frozenset(late)) if late else None


def _warn_of_the_schedules(csv_path: PathLike, table: pd.DataFrame) -> None:
    """Warn if some outputs of a CSV file of EnergyPlus have no value in some rows of their frequency: a schedule of
    their own leaves them out, and EnergyPlus (9.4 to 26.2) writes the other values one after another from the first row
    of that frequency that was simulated, whatever their dates. (ReadVarsESO writes them in their rows, and the schedule
    in the name.)"""
    outputs = {}
    for name in table.columns:
        end = _END.search(str(name))
        if end and not end[2]:
            outputs.setdefault(end[1].lower(), []).append(name)
    dates = _date_texts(table['Date/Time']) if 'Date/Time' in table.columns else pd.Series(dtype=str)
    if not dates.is_unique:
        dates = dates[:0]  # ReadVarsESO, which writes each value in its row, repeats those of the design days
    for frequency, group in outputs.items():
        values = table[group].count()
        # An output without a schedule has as many values as the others of its frequency, and as many as periods end
        rows = 0 if frequency == 'each call' else values.max()  # (the steps of the zones are not those of the systems)
        if frequency == 'hourly':
            rows = max(rows, dates[dates.str.endswith(':00:00')].nunique())
        elif frequency == 'daily':
            rows = max(rows, dates[dates.str[-8:].isin(_ENDS_OF_A_DAY)].nunique())
        elif frequency == 'monthly':
            rows = max(rows, len(_last_days(dates, of_months=True)))
        without = values < rows
        if frequency in ('each call', 'timestep') and len(dates):
            # ... and one of each step has some value in each hour, whose rows are those after 07:00 up to 08:00
            hours = np.flatnonzero(np.r_[True, dates.str.endswith(':00:00').to_numpy()[:-1]])
            without |= ~np.logical_or.reduceat(table[group].notna().to_numpy(), hours).all(axis=0)
        fewer = [repr(str(name).strip()) for name in values.index[without]]
        if fewer:
            these = ', '.join(fewer[:3]) + (', ...' if len(fewer) > 3 else '')
            frequency = _END.search(str(group[0]))[1]  # As it is written
            warnings.warn(
                f'{len(fewer)} of the {len(group)} {frequency} outputs of {os.fspath(csv_path)!r} have no value in '
                f'some rows of their frequency ({these}). EnergyPlus writes so the outputs with a schedule of their '
                f'own that leaves values out: the others are one after another from the first row, with dates that are '
                f'not theirs, and those of the output beside them may be in their column. Read the ESO file, or '
                f'simulate the model without those schedules (Output:Variable).', stacklevel=3)


def read_energyplus_csv(csv_path: PathLike, usecols=None, **options) -> pd.DataFrame:
    """The table of the CSV file of a simulation, as :func:`pandas.read_csv` gives it, with each value in its column.

    In the rows where only the first output has a value, EnergyPlus 9.6 or later writes one empty field too many before
    it (`` 07/01  01:00:00,,17.075``; measured with 9.6 to 26.2, and not with 9.4), so the value is in the column of the
    next output (:func:`late_values`). They are all the rows of a file with one output, whose dates pandas did not even
    read, and those of the days of a file with a daily output before the monthly ones, for example.

    It warns of the outputs with a schedule of their own that leaves some values out: EnergyPlus writes the others with
    other dates.

    :param csv_path: The CSV file.
    :param usecols: The columns to read: their names, their positions or a function of their names, as in
        :func:`pandas.read_csv`; all of them by default.
    :param options: The other options of :func:`pandas.read_csv`, but for the names of the columns.
    :return: The table.
    """
    names = list(pd.read_csv(csv_path, nrows=0, encoding=options.get('encoding')).columns)
    late = late_values(csv_path, names, options.get('encoding'))
    if late is None:
        table = pd.read_csv(csv_path, usecols=usecols, **options)
    else:
        if usecols is None:
            wanted = names
        elif callable(usecols):
            wanted = [name for name in names if usecols(name)]
        else:
            wanted = [name for position, name in enumerate(names) if name in usecols or position in usecols]
        needed = [position for position, name in enumerate(late.names) if name in wanted or position < 3]
        table = pd.read_csv(csv_path, header=0, names=list(late.names), usecols=needed, **options)
        table = late.put_back(table)[wanted]
    _warn_of_the_schedules(csv_path, table)
    return table


def _outputs_of(columns: Sequence[str], source_frequency: str, csv_path: PathLike) -> List[str]:
    """The outputs of a frequency among the columns of a CSV file.

    :raises ValueError: If the frequency is not valid, or if there is no column 'Date/Time' or no output of the
        frequency.
    """
    if source_frequency not in FREQUENCIES:
        raise ValueError(f'source_frequency={source_frequency!r} is not valid. The valid frequencies are: '
                         f'{list(FREQUENCIES)}.')
    if 'Date/Time' not in columns:
        raise ValueError(f"The CSV file {os.fspath(csv_path)!r} has no column 'Date/Time': it is not the CSV file of "
                         f"the outputs of a simulation of EnergyPlus.")
    outputs = [column for column in columns if column_frequency(column) == source_frequency]
    if not outputs:
        found = sorted({frequency for frequency in map(column_frequency, columns) if frequency},
                       key=FREQUENCIES.index)
        raise ValueError(f'The CSV file {os.fspath(csv_path)!r} has no outputs at the frequency {source_frequency!r} '
                         f'(source_frequency); it has outputs at: {found}.')
    return outputs


def read_columns(csv_path: PathLike, source_frequency: str,
                 wanted: Optional[Callable[[List[str]], Iterable[str]]] = None) -> pd.DataFrame:
    """The dates and the outputs needed of the CSV file of a simulation, chosen from its header before it is read.

    Every row is read, whatever its frequency: :func:`read_simulation_csv` needs all the dates to tell the
    environments apart and to know the hours of each row. It also needs an output with a value in every row of the
    frequency, to find those rows: if all the outputs wanted have a schedule of their own ('...(Hourly:ON)'), which
    may leave rows without a value, the first output without one is read too.

    :param csv_path: The CSV file.
    :param source_frequency: The frequency of the outputs to read, one of :data:`FREQUENCIES`.
    :param wanted: The function that chooses the outputs to read from the names of those of the frequency; None to
        read them all.
    :return: The table, with the names of its columns without blanks around them, in the order of the file.
    :raises ValueError: If the file has no 'Date/Time' column or no outputs at that frequency.
    """
    with open(csv_path, encoding='utf-8-sig', newline='') as lines:
        names = [name.strip() for name in next(csv.reader(lines), [])]
    outputs = _outputs_of(names, source_frequency, csv_path)
    chosen = set(outputs if wanted is None else wanted(outputs)) & set(outputs)
    always_reported = [column for column in outputs if ':' not in column[column.rindex('('):]]
    if always_reported and not chosen.intersection(always_reported):
        chosen.add(always_reported[0])
    elif not chosen:
        chosen.update(outputs)
    chosen.add('Date/Time')
    # By position: the names in the file may have blanks around them, or be repeated
    positions = [position for position, name in enumerate(names) if name in chosen]
    # pandas reads all the columns of a file faster than it reads more than about a third of them with usecols
    usecols = positions if len(positions) < USECOLS_SHARE * len(names) else None
    # skip_blank_lines=False: with the default, pandas drops the leading space of a line that starts exactly at the
    # end of one of its 256 KiB read blocks (' 07/23  15:00:00')
    table = read_energyplus_csv(csv_path, skip_blank_lines=False, usecols=usecols)
    table = table.rename(columns=lambda name: str(name).strip())
    return table[[column for column in table.columns if column in chosen]]


def _periods(units: _Units) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """For each period of a file (a day, or a month): whether it ends a month of its environment, whether it ends
    its environment, the days of its month in its environment, the days of its environment (NaN if they are not
    known), and its place among all the periods by environment and date."""
    order = np.lexsort((units.place, units.environment))
    environment, month = units.environment[order], units.month[order]
    new_environment = np.r_[True, environment[1:] != environment[:-1]]
    new_month = new_environment | np.r_[True, month[1:] != month[:-1]]
    month_run, environment_run = np.cumsum(new_month) - 1, np.cumsum(new_environment) - 1
    count = len(order)
    ends_month, ends_environment = np.empty(count, dtype=bool), np.empty(count, dtype=bool)
    month_days, environment_days, rank = np.empty(count), np.empty(count), np.empty(count)
    ends_month[order] = np.r_[new_month[1:], True]
    ends_environment[order] = np.r_[new_environment[1:], True]
    month_days[order] = np.bincount(month_run, weights=units.days[order])[month_run]
    environment_days[order] = np.bincount(environment_run, weights=units.days[order])[environment_run]
    rank[order] = np.arange(count)
    environment_days[~np.array([units.known[int(number)] for number in units.environment])] = np.nan
    return ends_month, ends_environment, month_days, environment_days, rank


def _last_rows(of_row: np.ndarray) -> np.ndarray:
    """Which rows of a file are the last one of their period (:class:`_Units`)."""
    with_period = np.flatnonzero(of_row >= 0)
    last = np.zeros(len(of_row), dtype=bool)
    last[with_period] = np.r_[of_row[with_period][1:] != of_row[with_period][:-1], True]
    return last


def run_period_rows(stamps: Iterable, environments: Sequence[Environment] = (),
                    last_only: bool = False) -> pd.DataFrame:
    """The rows of the run periods of a CSV file with outputs at any frequency, from the dates of all its rows.

    For the readers that take every frequency of a file at once: the rows to keep, and those whose values of the
    months and of the run periods are of a run period (in the files that EnergyPlus writes, a design day on a day of
    a run period leaves its own in the row of its last timestep).

    :param stamps: The dates of the rows of the file (its column 'Date/Time'), in their order.
    :param environments: The environments of the simulation (:func:`read_environments`); without them, they are told
        from the rows (see :func:`read_simulation_csv`).
    :param last_only: True for the rows of the last run period only; every row of a file with the outputs of the months
        only and without the environments, which are not told from its rows.
    :return: A row for each row of the file that is of a run period, in the order of the dates of each one. Its
        index is the position of the row in the file, and its columns say whether the row ends a month of its run
        period ('ends_month') and the run period ('ends_run_period'). ``attrs['notes']`` has what could not be
        found out about the rows. Without any date that is read, every row, as ending nothing.
    """
    parsed = _parsed_stamps(pd.Series(list(stamps)))
    units = _units(parsed, environments)
    if units is None:
        rows = pd.DataFrame({'ends_month': False, 'ends_run_period': False}, index=np.arange(len(parsed)))
        rows.attrs['notes'] = ()
        return rows
    ends_month, ends_environment, _, _, rank = _periods(units)
    of_row = units.of_row
    period = np.where(of_row >= 0, of_row, 0)
    run_periods = [number for number, sizing in sorted(units.sizing.items()) if not sizing]
    last_only = last_only and all(units.known.values())
    wanted = np.isin(units.environment, run_periods[-1:] if last_only else run_periods)
    positions = np.flatnonzero((of_row >= 0) & wanted[period])
    positions = positions[np.lexsort((positions, rank[period[positions]]))]
    last = _last_rows(of_row)[positions]
    rows = pd.DataFrame({'ends_month': last & ends_month[period[positions]],
                         'ends_run_period': last & ends_environment[period[positions]]}, index=positions)
    rows.attrs['notes'] = tuple(units.notes)
    return rows


def are_the_environments(stamps: Iterable, environments: Sequence[Environment]) -> bool:
    """Whether some environments are those of the rows of a CSV file, from the dates of all its rows."""
    return _NOTE_EIO not in run_period_rows(stamps, environments).attrs['notes']


def read_simulation_csv(csv_path: PathLike, source_frequency: str, only_run_period: bool = True,
                        table: Optional[pd.DataFrame] = None,
                        environments: Optional[Sequence[Environment]] = None) -> SimulationRows:
    """The rows of one frequency of the CSV file of a simulation, with the parts of their dates and their hours.

    The file may have the outputs at several frequencies: only the columns of ``source_frequency`` are kept, and
    only the rows that have a value of one of them. Both kinds of file are read (see the module): that which
    EnergyPlus writes, with its rows in the order of their dates, and that of ReadVarsESO, with one environment after
    the other.

    **The environments.** The eio file of the simulation, beside the CSV file and with its name, says which
    environments were simulated, with their dates: the rows of the sizing periods are left out, and so are the values
    of the months and of the run periods that a design day leaves on a day of a run period in the files that EnergyPlus
    writes. Without the eio file (or if it is not that of the rows), the rows that follow each other in time are taken
    for an environment, and the environments of one day for design days: a design day on the eve of a run period, or
    on the day after it, is then taken for a part of it, and in a file with the outputs of the months only no month is
    taken for that of a design day. ``notes`` says what could not be found out.

    **The hours of each row** are those of its period: a timestep, an hour, a day, the days of the run period in the
    month, or the days of the run period. They are counted from the rows of the days if the file has them; in a file
    with the outputs of the months and of the run periods only, they come from the dates of the eio file, and without
    it each month is taken as whole (February with 28 days) and the hours of a run period are not known (NaN).

    The parts of the dates are texts of two digits ('01'), as in the file: 'Month/Day', 'Month', 'Day', 'Hour',
    'Minute' and 'Second' for the rows of the timesteps and of the hours, 'Month/Day', 'Month' and 'Day' for those of
    the days, and 'Month' (its number) for those of the months.

    :param csv_path: The CSV file.
    :param source_frequency: The frequency of the outputs to read, one of :data:`FREQUENCIES`.
    :param only_run_period: True to leave out the rows of the sizing periods; False to keep every row with a value
        (a value that a design day leaves on a day of a run period is then taken as that of one day).
    :param table: The table of the file, if it has been read already, with all its columns (as ``pandas.read_csv``
        returns it) or with some of them (:func:`read_columns`).
    :param environments: The environments of the simulation, instead of those of the eio file beside the CSV file
        (:func:`read_environments`); an empty list to tell them from the rows.
    :return: The :class:`SimulationRows`.
    :raises ValueError: If the file has no 'Date/Time' column or no outputs at that frequency, if a row with values
        has a date that is not read, or if all its rows are of sizing periods and ``only_run_period`` is True.
    """
    if table is None:
        table = read_columns(csv_path, source_frequency)
    table = table.rename(columns=lambda name: str(name).strip())
    columns = _outputs_of(table.columns, source_frequency, csv_path)
    table = table[table['Date/Time'].notna()].reset_index(drop=True)
    count = len(table)

    parsed = _parsed_stamps(table['Date/Time'])
    with_values = table[columns].notna().any(axis=1).to_numpy()
    if environments is None:
        eio = _eio_beside(csv_path)
        environments = read_environments(eio) if eio else []
    units = _units(parsed, environments)
    of_row = units.of_row if units is not None else np.full(count, -1)
    not_read = with_values & (of_row == -1)
    if not_read.any():
        example = table['Date/Time'].to_numpy()[np.flatnonzero(not_read)[0]]
        raise ValueError(
            f'The CSV file {os.fspath(csv_path)!r} has {int(not_read.sum())} rows with values whose dates are not '
            f"read, such as {example!r}. The dates that are read are those of EnergyPlus and of ReadVarsESO: "
            f"' 01/31  24:00:00', ' 01/31', 'January' and 'simdays=365'; not those of ISO 8601 of the object "
            f'OutputControl:Timestamp.')
    timesteps = int(parsed.loc[parsed['kind'] == 'time', 'minute'].nunique()) or 1
    if units is None:
        rows = table.loc[[], ['Date/Time'] + columns].copy()
        for part in DATE_PARTS[source_frequency]:
            rows[part] = pd.Series(dtype=object)
        rows[HOURS] = pd.Series(dtype=float)
        return SimulationRows(rows[['Date/Time'] + DATE_PARTS[source_frequency] + columns + [HOURS]], source_frequency,
                              timesteps)

    ends_month, ends_environment, month_days, environment_days, rank = _periods(units)
    of_sizing_period = np.array([units.sizing[int(number)] for number in units.environment])
    has_period = of_row >= 0
    period = np.where(has_period, of_row, 0)
    last_row = _last_rows(of_row)

    candidates = with_values & has_period
    if source_frequency == 'monthly':
        ends, hours = last_row & ends_month[period], 24.0 * month_days[period]
    elif source_frequency == 'runperiod':
        ends, hours = last_row & ends_environment[period], 24.0 * environment_days[period]
    else:
        ends = np.ones(count, dtype=bool)
        hours = np.full(count, {'timestep': 1.0 / timesteps, 'hourly': 1.0, 'daily': 24.0}[source_frequency])
    if only_run_period:
        # The values of the months and of the run periods in rows that do not end one are those that a design day
        # leaves on a day of a run period
        selected = candidates & ends & ~of_sizing_period[period]
        if candidates.any() and not selected.any():
            raise ValueError(
                f'All the rows of the CSV file {os.fspath(csv_path)!r} at the frequency {source_frequency!r} are of '
                f'sizing periods: the model does not simulate its run periods (SimulationControl), or the eio file '
                f'beside the CSV file is that of another simulation. sizing_periods=True makes the table of the '
                f'sizing periods.')
    else:
        selected = candidates
        hours = np.where(candidates & ~ends, 24.0, hours)
    notes = list(units.notes)
    if source_frequency == 'runperiod' and np.isnan(hours[selected]).any():
        notes.append(_NOTE_DAYS)

    # The rows of each environment, in the order of their dates
    positions = np.flatnonzero(selected)
    positions = positions[np.lexsort((positions, rank[period[positions]]))]
    rows = table.iloc[positions][['Date/Time'] + columns].copy()
    kept = parsed.iloc[positions]
    if source_frequency in ('timestep', 'hourly'):
        rows['Month/Day'] = _two_digits(kept['month']) + '/' + _two_digits(kept['day'])
        rows['Month'] = _two_digits(kept['month'])
        rows['Day'] = _two_digits(kept['day'])
        rows['Hour'] = _two_digits(kept['hour'])
        rows['Minute'] = _two_digits(kept['minute'])
        rows['Second'] = _two_digits(kept['second'])
    elif source_frequency == 'daily':
        rows['Month/Day'] = _two_digits(kept['month']) + '/' + _two_digits(kept['day'])
        rows['Month'] = _two_digits(kept['month'])
        rows['Day'] = _two_digits(kept['day'])
        rows['Date/Time'] = rows['Month/Day']
    elif source_frequency == 'monthly':
        rows['Month'] = _two_digits(kept['month'])
    rows[HOURS] = hours[positions]
    rows = rows[['Date/Time'] + DATE_PARTS[source_frequency] + columns + [HOURS]].reset_index(drop=True)
    return SimulationRows(rows, source_frequency, timesteps, int((candidates & ~selected).sum()), tuple(notes))


def is_averaged(column: str, averaged: Iterable[str] = ()) -> bool:
    """Whether an output is averaged over time whatever the caller asks for the others, because it is not an amount.

    It is so if it is one of ``averaged`` or the value of a schedule; if it has intensive units
    (:data:`INTENSIVE_UNITS`); if it is a state of EnergyPlus, such as the charge of a battery; or if it has no units
    (fractions, factors, statuses, numbers of occupants, the PMV...), but for the numbers of times, such as the
    iterations of the solvers. An output without units of the EMS (or of a Python plugin) may be an amount, such as a
    counter, and the CSV file does not say it: only those of ``averaged`` are averaged. The counters of hours of accim
    have units (H, and Kh the degree hours).

    :param column: The name of its column, in any case ('BLOCK1:ZONE1:Zone Operative Temperature [C](Hourly)').
    :param averaged: Names, or parts of names, of outputs to average.
    """
    name = str(column).lower()
    if any(part.lower() in name for part in averaged) or ':schedule value' in name:
        return True
    match = _UNITS.search(name)
    if match is None:
        return False
    units = match.group(1).strip()
    if units in INTENSIVE_UNITS:
        return True
    if _OF_PROGRAMS.search(name):
        return False
    # The name of the output, without that of its zone or system
    output = name[:match.start()].rpartition(':')[2]
    return bool(_STATES.search(output)) or (units in ('', 'unknown') and not _NUMBERS_OF_TIMES.search(output))


def _aggregation(column: str, averaged: Iterable[str], constant: Iterable[str], frequency_agg_func: str) -> str:
    if column in constant:
        return 'first'
    if is_averaged(column, averaged):
        return 'mean'
    return frequency_agg_func


def aggregate_rows(simulation: SimulationRows, frequency: str, frequency_agg_func: str = 'sum',
                   averaged: Iterable[str] = (), constant: Iterable[str] = (), rates: Iterable[str] = (),
                   ) -> pd.DataFrame:
    """Aggregate the rows of a simulation to a longer frequency (or leave them, at their own).

    Before aggregating, the outputs that are rates in W (``rates``) become the energy of each row in Wh: their
    value times the hours of the row. Then, for each period of ``frequency``:

    - the outputs whose names contain one of ``averaged`` and those that are not amounts (:func:`is_averaged`:
      temperatures, percentages, air changes per hour, speeds, factors, the values of the schedules...) are averaged,
      each row with the weight of its hours (the months do not last the same);
    - the outputs of ``constant`` (the floor area and the air volume of the zones) keep their first value;
    - the others are aggregated with ``frequency_agg_func``;
    - the date and its parts are those of the first row of the period, and 'count' is its number of rows.

    Timestep rows that are aggregated belong to the hour in which they end, as the hourly outputs of EnergyPlus
    ('00:10' to '01:00' are the hour that its hourly rows label '01:00:00'), and their periods take that label.

    :param simulation: The rows of :func:`read_simulation_csv`.
    :param frequency: The frequency of the table, not shorter than that of the rows.
    :param frequency_agg_func: 'sum' or 'mean'.
    :param averaged: Names, or parts of names, of the outputs to average.
    :param constant: The columns that have the same value in every row.
    :param rates: The columns in W to turn into Wh.
    :return: The table, without :data:`HOURS` and with 'count'.
    """
    check_frequencies(simulation.frequency, frequency)
    if frequency_agg_func not in ('sum', 'mean'):
        raise ValueError(f"frequency_agg_func={frequency_agg_func!r} is not valid: it can be 'sum' or 'mean'.")
    rows = simulation.rows.copy()
    source = simulation.frequency
    data = [column for column in rows.columns if column not in ['Date/Time', HOURS] + DATE_PARTS[source]]
    hours = rows[HOURS]
    for column in rates:
        if column in rows.columns:
            rows[column] = pd.to_numeric(rows[column], errors='coerce') * hours
    rows = rows.drop(columns=[HOURS])
    rows['count'] = 1

    if source == 'timestep' and frequency != 'timestep':
        # EnergyPlus labels each timestep with its end: those that do not end an hour are of the next one
        hour = pd.to_numeric(rows['Hour'], errors='coerce') + (pd.to_numeric(rows['Minute'], errors='coerce') > 0)
        rows['Hour'] = _two_digits(hour)
        rows['Date/Time'] = ' ' + rows['Month/Day'] + '  ' + rows['Hour'] + ':00:00'
    keys = {
        'hourly': ['Month', 'Day', 'Hour'],
        'daily': ['Month', 'Day'],
        'monthly': ['Month'],
        'runperiod': [],
    }.get(frequency)
    if frequency == source or keys is None:
        return rows

    averaged, constant = list(averaged), set(constant)
    how = {column: 'first' for column in ['Date/Time'] + DATE_PARTS[source] if column not in keys}
    how.update({column: _aggregation(column, averaged, constant, frequency_agg_func) for column in data})
    how['count'] = 'count'
    if keys:
        aggregated = rows.groupby(keys, sort=False, as_index=False).agg(how)
    else:
        # The whole run period: one group
        whole = pd.Series(0, index=rows.index)
        aggregated = rows.groupby(whole, sort=False).agg(how).reset_index(drop=True)
    if hours.nunique(dropna=False) > 1 and hours.notna().all():
        # Rows of different lengths (the months): the means over time are weighted with the hours of each row
        groups = [rows[key] for key in keys] if keys else pd.Series(0, index=rows.index)
        for column in data:
            if column not in constant and is_averaged(column, averaged):
                values = pd.to_numeric(rows[column], errors='coerce')
                total = (values * hours).groupby(groups, sort=False).sum(min_count=1)
                weight = hours.where(values.notna()).groupby(groups, sort=False).sum(min_count=1)
                aggregated[column] = (total / weight).to_numpy()
    if source == 'timestep' and frequency == 'hourly':
        # The rows of the hours, as those of the hourly outputs of EnergyPlus
        aggregated['Minute'] = '00'
        aggregated['Second'] = '00'
    return aggregated[list(rows.columns)].reset_index(drop=True)
