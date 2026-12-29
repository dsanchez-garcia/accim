"""The hourly, daily, monthly and run period tables of the results of the simulations.

The mixin with ``get_hourly_df``, ``get_output_df`` and the methods that they call, a base of
:class:`accim.parametric_and_optimisation.main.SimulationBase`.
"""

import inspect
import os
import re
from typing import Literal, List, Union, Optional, Any
import warnings
import numpy as np
import pandas as pd
from accim.parametric_and_optimisation.utils import (
    expand_to_hourly_dataframe, identify_hourly_columns, _DEFAULT_HOURLY_START_DATE, _auto_year_start_date,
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
    r'(?<![a-z])(?:(?:flow)?rate|ratio|s?cop|s?eer)(?![a-z])|'
    # Outputs of the options and the hooks of accim: temperatures and thermal sensation votes
    r't_rm_in|tout_metric|drift(?:target|applied)|tsv_|(?<![a-z])set[_ ]')
_ADDED_UP_WORDS = re.compile(
    r'heating|cooling|energy|electricity|gas(?![a-z])|facility|district|consumption|(?<![a-z])loads?(?![a-z])')


def _default_aggregation(column: str) -> Optional[str]:
    """How the hourly values of a column are aggregated by default ('sum' or 'mean', see
    :meth:`HourlyTablesMixin._build_default_aggregation_map`), or None if neither its unit nor its words say it."""
    text = str(column).lower()
    # 'key:output [unit](frequency)', or 'output [unit] | key' in the tables with one column for each output
    output, _, key = text.partition(' | ')
    if output.rstrip().endswith(']'):
        text, ems = output, key.strip() == 'ems'
    else:
        ems = text.startswith('ems:')
    # The key can have brackets too ('OFFICE [A]:Zone Operative Temperature [C](Hourly)'): the unit is the last pair,
    # that before the frequency (which can have the name of a schedule)
    units = list(_UNIT.finditer(text))
    unit = ([u for u in units if text[u.end():].lstrip()[:1] in ('', '(')] or units or [None])[-1]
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
#: The frequencies whose values cannot be split in hours
_LONGER_THAN_AN_HOUR = frozenset(('daily', 'monthly', 'runperiod', 'annual'))


#: The key of the attrs of the results with their hourly values that has the start date of each simulation
_START_DATES = 'start_dates_of_the_hourly_values'


class _HourlyOutputs(dict):
    """The hourly values of the outputs of a simulation, ``{name of the column: values}``, with the start date of its
    hourly table (the end of its first hour; None if its file does not say it, with the reason)."""
    start_date: Optional[str] = None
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


def _start_date_of(stamps: pd.Series) -> str:
    """The start date of the hourly table of a simulation, from the dates of the rows of its file: the end of its first
    hour.

    :raises ValueError: If the first date is not that of an hour (' 07/01  01:00:00').
    """
    ends = _ends_of_hours(stamps).to_numpy()
    (month_day, time) = str(stamps.iloc[int(ends.argmax()) if ends.any() else 0]).split()
    (month, day) = month_day.split('/')
    hour = int(time.split(':')[0])
    start_date = _auto_year_start_date(int(month), int(day), 0 if hour == 24 else hour)
    if _has_29_february(stamps):
        # A run period of a leap year: its year is kept (a text, whose year is not chosen by the length)
        return ''.join(start_date)
    return start_date


def _without_sizing_periods(table: pd.DataFrame, csv_path: str) -> pd.DataFrame:
    """The rows of the run periods of the table of a CSV file of EnergyPlus, in the order of their dates, without those
    of its sizing periods (``Run Simulation for Sizing Periods`` of the ``SimulationControl``).

    EnergyPlus writes the rows of a file in the order of their dates, so the design days out of the run period are
    before and after it, and the hours of the table do not follow each other. The eio file of the simulation, beside
    the CSV file, says which environments were simulated; without it, the design days are told from the rows, if their
    hours do not follow each other (:func:`accim.data.postprocessing.simulation_csv.run_period_rows`).
    """
    from accim.data.postprocessing import simulation_csv

    dates = _date_column(table.columns)
    if dates is None or table.empty:
        return table
    eio_path = os.path.splitext(csv_path)[0] + '.eio'
    environments = simulation_csv.read_environments(eio_path) if os.path.isfile(eio_path) else []
    if environments:
        run_periods = [environment for environment in environments if not environment.sizing]
        extra = [sizing for sizing in environments if sizing.sizing
                 and not any(run.start <= sizing.start <= sizing.end <= run.end for run in run_periods)]
        with_periods = any(_column_frequency(column) in ('monthly', 'runperiod', 'annual') for column in table.columns)
        if not extra and not (with_periods and len(run_periods) < len(environments)):
            # No design days, or their rows have the values of the run period, simulated after them
            return table
    elif _hours_follow_each_other(table[dates]):
        return table
    kept = simulation_csv.run_period_rows(table[dates], environments)
    if len(kept) == 0 or (len(kept) == len(table) and not environments):
        return table
    if kept.attrs.get('notes'):
        warnings.warn(f"The rows of the sizing periods of '{csv_path}' are left out of the hourly table, but "
                      f"{'; '.join(kept.attrs['notes'])}.", UserWarning)
    table = table.iloc[kept.index.to_numpy()].reset_index(drop=True)
    # A design day on a day of the run period leaves the values of its month and of its run period in the file
    for (ends, frequencies) in (('ends_month', ('monthly',)), ('ends_run_period', ('runperiod', 'annual'))):
        columns = [column for column in table.columns if _column_frequency(column) in frequencies]
        if columns:
            table.loc[~kept[ends].to_numpy(), columns] = np.nan
    return table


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
    was.

    :param what: The file, for the messages.
    :raises ValueError: If the file has no values of hours nor of timesteps.
    """
    dates = _date_column(table.columns)
    frequencies = {column: _column_frequency(column) for column in table.columns if column != dates}
    if frequencies and set(frequencies.values()) <= _LONGER_THAN_AN_HOUR:
        raise ValueError(
            f"{what} has the values of {', '.join(sorted(set(frequencies.values())))} outputs only, which cannot be "
            "split in hours. The hourly tables, and the daily, monthly and run period tables made from them, need the "
            "outputs of each hour: write them hourly (output_frequencies=['hourly'], or the column 'frequency' of the "
            'tables of the outputs) and simulate again.')
    if dates is None or table.empty:
        return table
    ends = _ends_of_hours(table[dates])
    if ends.all():
        return table
    detailed = [column for column in columns if frequencies.get(column) == 'each call']
    timestep = [column for column in columns if frequencies.get(column) in (None, 'timestep')]
    longer = [column for column in columns if column not in detailed and column not in timestep]
    if detailed:
        if len(detailed) == len(columns):
            raise ValueError(f'{what} has the outputs of each call of EnergyPlus (the reporting frequency Detailed) '
                             f'only, whose rows do not last the same: write them hourly and simulate again.')
        warnings.warn(f'The outputs with the reporting frequency Detailed are left out of the hourly table, since '
                      f'their rows do not last the same: {detailed[:5]}{"..." if len(detailed) > 5 else ""}.',
                      UserWarning)
    if timestep:
        warnings.warn(
            'The files have outputs of each timestep: in the hourly table, those outputs have the values of each hour '
            '(the sum of the energy and of the numbers of hours, and the average of the others).', UserWarning)
    hours = table.groupby(ends.shift(fill_value=False).cumsum().to_numpy(), sort=False)
    added_up = [column for column in timestep if (_default_aggregation(column) or 'sum') == 'sum']
    averaged = [column for column in timestep if column not in added_up]
    parts = [hours[[dates]].last()]
    if longer:
        parts.append(hours[longer].last())
    if added_up:
        parts.append(hours[added_up].sum(min_count=1))
    if averaged:
        parts.append(hours[averaged].mean())
    return pd.concat(parts, axis=1).reset_index(drop=True)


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
        """Resolve identifier columns to preserve when aggregating/splitting hourly data."""
        identifier_columns: list[str] = []

        if hasattr(self, 'parameters_list'):
            for p in getattr(self, 'parameters_list', []):
                name = getattr(p, 'name', None)
                if isinstance(name, str) and name in df_hourly.columns and name not in identifier_columns:
                    identifier_columns.append(name)
        elif hasattr(self, 'problem') and hasattr(self.problem, 'names'):
            # An error is not hidden: without the inputs, the aggregation would mix the simulations
            for name in (self.problem.names('inputs') or []):
                if name in df_hourly.columns and name not in identifier_columns:
                    identifier_columns.append(name)
        else:
            source_df = getattr(self, 'outputs_param_simulation', None) if source == 'parametric' else getattr(self, 'outputs_optimisation', None)
            if source_df is not None and hasattr(source_df, 'attrs'):
                param_names = source_df.attrs.get('parameters_names', [])
                if isinstance(param_names, list):
                    for name in param_names:
                        if name in df_hourly.columns and name not in identifier_columns:
                            identifier_columns.append(name)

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
        exclude_cols = set(identifier_columns + ['datetime', 'hour', 'day', 'month'])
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
        repetition = df_work.groupby(identifier_columns + ['datetime'], dropna=False).cumcount()
        repetition_col = '_accim_repetition'
        has_repetitions = bool((repetition > 0).any())
        if has_repetitions:
            df_work[repetition_col] = repetition
            groupby_cols.append(repetition_col)

        if freq_token == 'daily':
            df_work['day'] = self._interval_reference_times(df_work['datetime']).dt.to_period('D')
            groupby_cols.append('day')
        elif freq_token == 'monthly':
            df_work['month'] = self._interval_reference_times(df_work['datetime']).dt.to_period('M')
            groupby_cols.append('month')

        # A sum without any value is left empty, not 0: the outputs that a simulation does not
        # report (zones or meters of another model) stay empty, as in the hourly table.
        sum_columns = [col for (col, func) in aggregation_map.items() if func == 'sum']
        if len(groupby_cols) == 0:
            aggregated = pd.DataFrame([df_work.agg(aggregation_map)])
            empty_sums = [col for col in sum_columns if df_work[col].count() == 0]
            if empty_sums:
                aggregated[empty_sums] = np.nan
            return aggregated
        # dropna=False keeps the simulations with a missing identifier, such as a category that no rule matches.
        grouped = df_work.groupby(groupby_cols, dropna=False)
        aggregated = grouped.agg(aggregation_map)
        # Lists of functions in agg_funcs give two levels of columns, which are left as they are.
        if sum_columns and aggregated.columns.nlevels == 1:
            has_values = grouped[sum_columns].count() > 0
            empty_sums = [col for col in sum_columns if not has_values[col].all()]
            if empty_sums:
                aggregated[empty_sums] = aggregated[empty_sums].where(has_values[empty_sums])
        aggregated = aggregated.reset_index()
        if has_repetitions:
            aggregated = aggregated.drop(columns=repetition_col, level=0 if aggregated.columns.nlevels > 1 else None)
        return aggregated

    def _start_date_of_simulation_files(self, source_df: pd.DataFrame) -> Union[str, List[str]]:
        """The date and hour of the first value of the simulations: that of the files that
        :meth:`_attach_hourly_outputs_from_simulation_files` read (one for each simulation, if they are not the
        same), or that of the first CSV file that is there, for the results with the hourly values in their cells.

        Without any file, 1 January; if a file does not say it, 1 January too, with a warning.
        """
        (starts, errors) = source_df.attrs.get(_START_DATES, ([], []))
        if errors:
            others = f' (and {len(errors) - 1} more files)' if len(errors) > 1 else ''
            warnings.warn(
                f'The date of the first hour could not be read from {errors[0]}{others}, so the hourly table starts at '
                f'{_DEFAULT_HOURLY_START_DATE}. If the run period starts on another date, give it with start_date.',
                UserWarning,
            )
        known = [start for start in starts if start is not None]
        if known and not errors and all(start == known[0] for start in known):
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
                return _start_date_of(pd.read_csv(csv_path, usecols=[date_col])[date_col])
            except (IndexError, KeyError, OSError, ValueError) as error:
                warnings.warn(
                    f"The date of the first hour could not be read from '{csv_path}' ({type(error).__name__}: "
                    f'{error}), so the hourly table starts at {_DEFAULT_HOURLY_START_DATE}. If the run period starts on '
                    'another date, give it with start_date.',
                    UserWarning,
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
            Start of the hourly index ('YYYY-MM-DD HH', the end of the first hour). When
            None, that of each simulation is read from its file; then, and with the default
            '2024-01-01 01', the year is a leap year only when the series has 8784 hourly
            values. An explicit date keeps its year.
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
        source_df = self._without_failed_simulations(self.outputs_param_simulation).copy()
        if simulation_indices is not None:
            source_df = source_df.loc[simulation_indices]
        elif epw_filter is not None:
            if isinstance(epw_filter, str):
                epw_filter = [epw_filter]
            epw_mask = source_df['epw'].astype(str).apply(lambda x: any((f.lower() in x.lower() for f in epw_filter)))
            source_df = source_df[epw_mask]
        if source_df.empty:
            raise ValueError('The applied filters resulted in an empty selection. Relax epw_filter or simulation_indices.')
        if include_summary_columns:
            if hasattr(self, 'parameters_list'):
                parameter_columns = [i.name for i in self.parameters_list if i.name in source_df.columns]
            elif hasattr(self, 'problem') and hasattr(self.problem, 'names'):
                parameter_columns = [c for c in self.problem.names('inputs') if c in source_df.columns]
            elif self.outputs_param_simulation.attrs.get('parameters_names'):
                parameter_columns = [c for c in self.outputs_param_simulation.attrs['parameters_names'] if c in source_df.columns]
            else:
                parameter_columns = []
            for extra_col in ['epw', 'idf', 'pareto-optimal']:
                if extra_col in source_df.columns and extra_col not in parameter_columns:
                    parameter_columns.append(extra_col)
            for category_col in self._get_configured_category_columns():
                if category_col in source_df.columns and category_col not in parameter_columns:
                    parameter_columns.append(category_col)
        else:
            parameter_columns = []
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
        sample = expanded_source_df[hourly_cols[0]].iloc[0]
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
            Start of the hourly index ('YYYY-MM-DD HH', the end of the first hour). By default
            (None), the date of the first row of the CSV files of the simulations, or 1 January
            without them; the year is a leap year only when the series has 8784 hourly values or
            the files have 29 February. An explicit date keeps its year.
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
        """Aggregate parametric hourly results by daily, monthly or runperiod frequency."""
        df_hourly = self._hourly_table_to_aggregate(
            source='parametric',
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
        if df_hourly is None:
            raise ValueError('Failed to generate hourly dataframe for the parametric simulation.')
        df_hourly = df_hourly.copy()
        freq_token = self._normalize_aggregation_frequency(frequency)
        aggregated_df = self._aggregate_hourly_dataframe(
            df_hourly=df_hourly,
            source='parametric',
            frequency=freq_token,
            agg_funcs=agg_funcs,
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
        if self._is_df_type_normalized('parametric_hourly'):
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
        # Looked up in main at each call: the tests replace them there
        from accim.parametric_and_optimisation.main import read_eso_using_readvarseso
        path = self._resolve_simulation_file_path(row=row, file_source=file_source)
        if not os.path.exists(path):
            raise FileNotFoundError(f'Simulation output file not found: {path}')
        if file_source == 'csv':
            df_file = pd.read_csv(path)
            if only_run_period:
                df_file = _without_sizing_periods(df_file, path)
            dates = _date_column(df_file.columns)
            output_cols = [c for c in df_file.columns if c != dates]
            if file_output_columns is None:
                selected_cols = [c for c in output_cols if pd.api.types.is_numeric_dtype(df_file[c])]
            else:
                selected_cols = []
                missing = []
                lower_exact_map = {c.lower(): c for c in output_cols}
                for requested in file_output_columns:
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
                    sample_cols = [c for c in df_file.columns if ':Zone Operative Temperature' in c or 'VRF Heat Pump Cooling Electricity Energy' in c]
                    raise KeyError(f"Requested CSV columns not found in '{path}': {missing}. Example available columns: {sample_cols[:8]}")
                if missing and len(selected_cols) > 0:
                    warnings.warn(
                        f"Some requested CSV columns were not found in '{path}': {missing}. "
                        f"Continuing with {len(selected_cols)} matched columns.",
                        UserWarning,
                    )
            values = _hourly_values(df_file, selected_cols, f"The CSV file '{path}'")
            outputs = _HourlyOutputs({c: values[c].tolist() for c in selected_cols if c in values.columns})
            return outputs if dates is None else outputs.read_start_date(values[dates], path)
        eso_results = read_eso_using_readvarseso(eso_file_path=path, eplus_install_dir=eplus_install_dir, only_run_period=only_run_period, cleanup=True)
        data_by_freq = eso_results.get('data', {})
        hourly_df = data_by_freq.get('Hourly')
        if hourly_df is None or hourly_df.empty:
            non_empty = {frequency: df for (frequency, df) in data_by_freq.items()
                         if isinstance(df, pd.DataFrame) and (not df.empty)}
            if len(non_empty) == 0:
                raise ValueError(f'No readable data found in ESO file: {path}')
            if 'Timestep' not in non_empty:
                raise ValueError(f"The ESO file '{path}' has no hourly outputs, only {', '.join(non_empty)} ones: "
                                 'write them hourly and simulate again.')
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
        'the simulations keeping these files to analyse their hourly values.'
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

    def _attach_hourly_outputs_from_simulation_files(self, df: pd.DataFrame, file_source: Literal['csv', 'eso'], file_output_columns: Optional[List[str]]=None, eplus_install_dir: Optional[str]=None, only_run_period: bool=True) -> pd.DataFrame:
        """Attach per-row hourly output lists extracted from simulation files.

        Rows whose file cannot be found or read are left without hourly values, with a warning
        that names them; if no row has a readable file, a ValueError explains why.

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
        failures = []
        for (idx, row) in df_augmented.iterrows():
            try:
                row_outputs = self._extract_hourly_outputs_from_file(row=row, file_source=file_source, file_output_columns=file_output_columns, eplus_install_dir=eplus_install_dir, only_run_period=only_run_period)
            except (ValueError, FileNotFoundError) as e:
                failures.append((idx, str(e)))
                row_outputs = {}
            per_row_outputs.append(row_outputs)
            all_output_cols.update(dict.fromkeys(row_outputs))
        if failures:
            details = self._describe_simulation_file_failures(failures)
            if len(failures) == len(df_augmented):
                raise ValueError(
                    f'The {file_source.upper()} files of the selected simulations cannot be read, so there are '
                    f'no hourly values to expand:\n{details}\n{self._SIMULATION_FILES_STORAGE_HINT}'
                )
            warnings.warn(
                f'Simulations left out of the hourly table because their {file_source.upper()} file cannot '
                f'be read ({len(failures)} of {len(df_augmented)}):\n{details}\n'
                f'{self._SIMULATION_FILES_STORAGE_HINT}',
                UserWarning,
            )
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
            ``'YYYY-MM-DD HH'`` format. When None (default), the date is inferred
            automatically from the file of each simulation, in a leap year only
            when the series has 8784 hourly values.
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
        source_df = self._without_failed_simulations(self.outputs_optimisation).copy()
        if simulation_indices is not None:
            source_df = source_df.loc[simulation_indices]
        else:
            if only_pareto_optimal and 'pareto-optimal' in source_df.columns:
                source_df = source_df[source_df['pareto-optimal']]
            if epw_filter is not None:
                if isinstance(epw_filter, str):
                    epw_filter = [epw_filter]
                epw_mask = source_df['epw'].astype(str).apply(lambda x: any((f.lower() in x.lower() for f in epw_filter)))
                source_df = source_df[epw_mask]
        if source_df.empty:
            raise ValueError('The applied filters resulted in an empty selection. Relax only_pareto_optimal, epw_filter, or simulation_indices.')
        source_df = self._attach_hourly_outputs_from_simulation_files(df=source_df, file_source=file_source, file_output_columns=output_columns, eplus_install_dir=eplus_install_dir, only_run_period=only_run_period)
        if start_date is None:
            start_date = self._start_date_of_simulation_files(source_df)
        if include_summary_columns:
            if hasattr(self, 'parameters_list'):
                param_cols = [i.name for i in self.parameters_list if i.name in source_df.columns]
            elif hasattr(self, 'problem') and hasattr(self.problem, 'names'):
                param_cols = [c for c in self.problem.names('inputs') if c in source_df.columns]
            elif self.outputs_optimisation.attrs.get('parameters_names'):
                param_cols = [c for c in self.outputs_optimisation.attrs['parameters_names'] if c in source_df.columns]
            else:
                _known_non_param = {'epw', 'pareto-optimal', 'simulation_output_csv_path', 'simulation_directory'}
                if hasattr(self, 'problem') and hasattr(self.problem, 'names'):
                    _known_non_param.update(self.problem.names('outputs') or [])
                param_cols = [c for c in source_df.columns if c not in _known_non_param and (not source_df[c].apply(lambda x: isinstance(x, (list, tuple))).any())]
            for extra_col in ['epw', 'idf', 'pareto-optimal']:
                if extra_col in source_df.columns and extra_col not in param_cols:
                    param_cols.append(extra_col)
            for category_col in self._get_configured_category_columns():
                if category_col in source_df.columns and category_col not in param_cols:
                    param_cols.append(category_col)
        else:
            param_cols = []
        from accim.parametric_and_optimisation.utils import identify_hourly_columns
        hourly_cols = identify_hourly_columns(source_df)
        n_rows = len(source_df)
        n_hourly = len(hourly_cols)
        if n_hourly > 0:
            sample = source_df[hourly_cols[0]].iloc[0]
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
        """Aggregate optimisation hourly results by daily, monthly or runperiod frequency."""
        df_hourly = self._hourly_table_to_aggregate(
            source='optimisation',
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
        if df_hourly is None:
            raise ValueError('Failed to generate hourly dataframe for optimisation.')

        df_hourly = df_hourly.copy()
        freq_token = self._normalize_aggregation_frequency(frequency)
        aggregated_df = self._aggregate_hourly_dataframe(
            df_hourly=df_hourly,
            source='optimisation',
            frequency=freq_token,
            agg_funcs=agg_funcs,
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
        if self._is_df_type_normalized('optimisation_hourly'):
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
