# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2025 Daniel Sánchez-García

# accim is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# any later version.

# accim is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Utility helpers for parametric and optimisation workflows.

This module centralises dataframe expansion, filter-mask construction,
and subplot ordering utilities used by analysis and plotting routines.

Usage
-----
Import these helpers from parametric/optimisation sessions when preparing
results for post-processing.

Examples
--------
filtered_df, report = apply_data_filter(df=my_df, data_filter=None)
order = resolve_subplot_order(values=['B', 'A'], mode='alphabetical')
"""


import numpy as np
from typing import Any, Literal, Optional, Union


def names_of_the_values(parameters) -> list:
    """The names of the values of some parameters of besos, which are the columns of the plans and of the results: those
    of their value descriptors. A parameter of a study can write several values (``additional_params``), each with its
    descriptor; besos 2 deprecates ``Parameter.name``, which is an error in those.

    :param parameters: The parameters (``parameters_list``, or ``problem.parameters``), or None.
    """
    return list(dict.fromkeys(descriptor.name for parameter in parameters or ()
                              for descriptor in parameter.value_descriptors))


def only_loaded_results(session) -> bool:
    """Whether a session has no problem of its own (``set_problem()``): at most, the stand-in of the results that it
    loaded (``MockProblem``)."""
    return type(getattr(session, 'problem', None)).__name__ in ('NoneType', 'MockProblem')


def names_in_the_results(session, part: Literal['inputs', 'outputs'], source: Literal['parametric', 'optimisation'],
                         method: str) -> list:
    """The names of the parameters or of the outputs of the results of a session, for a method that needs them: those
    of its problem or, in a session that only loaded results, those that the results say.

    :param part: 'inputs' (the parameters) or 'outputs'.
    :param source: The results: 'parametric' or 'optimisation'.
    :param method: The name of the method, for the error.
    :raises ValueError: If nothing says them, as in a session that only loaded a CSV file without them.
    """
    argument = {'inputs': 'parameters_names', 'outputs': 'outputs_names'}[part]
    results = getattr(session, 'outputs_param_simulation' if source == 'parametric' else 'outputs_optimisation', None)
    names = (getattr(results, 'attrs', None) or {}).get(argument) if only_loaded_results(session) else None
    if names is None and hasattr(getattr(session, 'problem', None), 'names'):
        names = session.problem.names(part)
    if names is None:
        raise ValueError(f"{method}() needs to know which columns of the results are the "
                         f"{'parameters' if part == 'inputs' else 'outputs'}, and the results do not say it, as those "
                         f"of a CSV file. Load them with load_outputs_{source}(..., {argument}=[...]), or from their "
                         f"pickle (.pkl) or JSON file, which say it.")
    return list(names)


def descriptor_has_options(values):
    """Validate whether descriptor values define options or a numeric range.

    Parameters
    ----------
    values : Any
        Descriptor values provided by the user. Accepted forms are
        ``list[int|float]`` for explicit options or ``tuple(min, max)``.

    Returns
    -------
    bool
        ``True`` when ``values`` is an explicit options list; ``False`` when
        ``values`` is a two-value numeric range tuple.

    Usage
    -----
    Use this validation before building BESOS parameter descriptors.

    Examples
    --------
    has_options = descriptor_has_options([18, 20, 22])
    """
    #Checking value entered is a list containing floats or a tuple containing the minimum and maximum values

    descriptor_has_options = False
    if type(values) == tuple and len(values) == 2 and all([type(i) == float or type(i) == int or type(i) == np.float64 for i in values]):
        pass
    elif type(values) == list and all(type(j) == float or type(j) == int or type(j) == np.float64 for j in values):
        descriptor_has_options = True
    else:
        raise ValueError('values argument must be, FOR ALL CASES, '
                         'a list containing int or float, '
                         'or a tuple which contains the minimum and maximum values for the range')
    return descriptor_has_options


import pandas as pd
import ast
from datetime import datetime
from functools import lru_cache


class _AutoYearStartDate(str):
    """Hourly start date whose year is chosen from the length of the series.

    EnergyPlus output files have no year. The default start_date of the hourly methods and
    the start dates read from the simulation files are instances of this class, and
    expand_to_hourly_dataframe() replaces their year with _hourly_series_year(), so that a
    standard 8760-hour year has no 29 February. Any other start_date keeps its year.
    """


#: Default start_date of the hourly methods: 1 January at 01:00 (the end of the first hour).
#: It is equal to '2024-01-01 01', but its year is chosen from the length of the series.
_DEFAULT_HOURLY_START_DATE = _AutoYearStartDate('2024-01-01 01')


def _hourly_series_year(n_steps: int) -> int:
    """Year used to label an hourly series without year: a leap year only for 8784 values."""
    return 2024 if int(n_steps) == 8784 else 2023


def _auto_year_start_date(month: int, day: int, hour: int) -> str:
    """Start date read from a simulation file, whose year is chosen by expand_to_hourly_dataframe()."""
    return _AutoYearStartDate(f'2024-{int(month):02d}-{int(day):02d} {int(hour):02d}')


def expand_to_hourly_dataframe(
        df: pd.DataFrame,
        parameter_columns: list,
        start_date: Union[str, list] = _DEFAULT_HOURLY_START_DATE,
        hourly_columns: list = None,
):
    """Expands a dataframe with hourly data columns into an hourly dataframe.
    
    Parameters
    ----------
    df : pd.DataFrame
        The input dataframe containing parameters and hourly data columns.
    parameter_columns : list
        The list of column names that contain input parameters.
    start_date : str
        The start date and time in the format 'YYYY-MM-DD HH'. EnergyPlus labels
        each hourly value with the end of its hour, so the first value of a run starting on
        1 January is labelled '01'. With the default start_date, the year is a leap year only
        when the series has 8784 hourly values (2024), otherwise 2023; an explicit start_date
        keeps its year. A list has the start date of each row (since 2026-12-29) or, for a row whose
        hours do not all follow each other (those of several run periods), the start date of each
        stretch of them and its number of hours: (('2023-07-01 01', 72), ('2023-12-28 01', 168)).
    hourly_columns : Any
        Names of the columns with a list of hourly values in each cell; None (default) finds them.
    
    Returns
    -------
    pd.DataFrame
        The expanded dataframe with an additional datetime column.
    
    Usage
    -----
    Use `expand_to_hourly_dataframe` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = expand_to_hourly_dataframe(df=..., parameter_columns=..., start_date=..., ...)
    """

    # Identify columns with hourly data
    if hourly_columns is None:
        hourly_columns = identify_hourly_columns(df)
    if len(hourly_columns) == 0:
        raise ValueError(
            'No hourly columns were detected to expand. If the hourly values are read from the '
            'simulation output files, check the output_columns names (see get_hourly_df_columns()) '
            'and that the files were kept (keep_dirs / keep_sim_files / sim_files_extensions / '
            'sim_files_policy).'
        )

    # print(f"Hourly columns identified: {hourly_columns}")

    # Keep only parameter columns and hourly columns
    df_subset = df[parameter_columns + hourly_columns].copy()

    # Convert string representations of lists into actual lists
    for col in hourly_columns:
        # print(f"Processing column: {col}")
        if any(isinstance(value, str) for value in df_subset[col]):
            print(f"The cells of '{col}' are strings. Attempting evaluation...")
            evaluated_values = []
            for value in df_subset[col]:
                if not isinstance(value, str):  # A list, or an empty cell
                    evaluated_values.append(value)
                    continue
                try:
                    evaluated_values.append(ast.literal_eval(value.strip()))
                except (ValueError, TypeError, SyntaxError, Exception) as e:
                    print(f"Error evaluating in column '{col}': '{value}' - {e}")
                    evaluated_values.append(None)
            df_subset[col] = evaluated_values
        else:
            continue
            # print(f"First element of '{col}' is not a string. Assuming it's already a list.")


    def _as_hourly_series(value):
        if isinstance(value, np.ndarray):
            return value.tolist()
        if isinstance(value, (list, tuple)):
            return list(value)
        return []

    df_subset = df_subset.reset_index(drop=True)
    n_rows = len(df_subset)

    # Pre-extract every hourly series once (avoids re-parsing/re-checking types
    # per row inside the slow fallback path below).
    row_series = {col: [_as_hourly_series(v) for v in df_subset[col]] for col in hourly_columns}
    row_lengths = []
    for i in range(n_rows):
        lengths_i = [len(row_series[col][i]) for col in hourly_columns if len(row_series[col][i]) > 0]
        row_lengths.append(max(lengths_i) if lengths_i else 0)

    # The start of each row, whose year, if the file that says it has none, is chosen from the length of the series
    start_dates = [start_date] * n_rows if isinstance(start_date, str) else list(start_date)
    if len(start_dates) != n_rows:
        raise ValueError(f'start_date must be a date, or a list with that of each of the {n_rows} rows of the table; '
                         f'it has {len(start_dates)}.')
    series_year = _hourly_series_year(max(row_lengths, default=0))

    def _start_datetime(text):
        start_datetime = datetime.strptime(text, '%Y-%m-%d %H')
        if isinstance(text, _AutoYearStartDate):
            leap_day = (start_datetime.month, start_datetime.day) == (2, 29)
            start_datetime = start_datetime.replace(year=2024 if leap_day else series_year)
        return start_datetime

    @lru_cache(maxsize=None)
    def _datetimes(stretches, num_hours):
        """The dates of the hours of a row, from the start and the number of hours of each stretch of them; the last
        one goes on until the last value."""
        (parts, left) = ([], num_hours)
        for (number, (start, hours)) in enumerate(stretches, 1):
            hours = left if number == len(stretches) else min(hours, left)
            parts.append(pd.date_range(start=start, periods=hours, freq='h').to_numpy())
            left -= hours
        return np.concatenate(parts)

    row_stretches = [tuple((_start_datetime(text), hours) for (text, hours) in
                           ([(start, None)] if isinstance(start, str) else start)) for start in start_dates]

    # FAST PATH (vectorised): triggers for the common case where every row
    # reports the same number of hourly steps (e.g. 8760 for a full-year run)
    # and every hourly column has that exact length in every row. This avoids
    # pandas' row-wise .apply(axis=1) (which builds one small DataFrame per
    # row via a Python-level loop), which scales very poorly (minutes to hours)
    # for large batches of parametric/optimisation simulations.
    is_regular = (
        n_rows > 0
        and len(set(row_lengths)) == 1
        and row_lengths[0] > 0
        and all(len(row_series[col][i]) == row_lengths[0] for col in hourly_columns for i in range(n_rows))
    )

    if is_regular:
        num_hours = row_lengths[0]
        hours = np.arange(1, num_hours + 1)

        data = {}
        for col in parameter_columns:
            data[col] = np.repeat(df_subset[col].to_numpy(), num_hours)
        data['hour'] = np.tile(hours, n_rows)
        data['datetime'] = np.concatenate([_datetimes(stretches, num_hours) for stretches in row_stretches])
        for col in hourly_columns:
            data[col] = np.concatenate([
                np.asarray(row_series[col][i], dtype=float) for i in range(n_rows)
            ])

        return pd.DataFrame(data)

    # FALLBACK PATH (row-by-row): required to correctly support sparse/variable
    # hourly outputs (e.g. different zone counts across IDFs), where some rows
    # or columns have a different length and must be padded with NaN. See
    # CHANGELOG entry "Sparse Hourly Expansion with Variable Output Columns".
    def expand_hourly_data(row):
        hourly_values = {col: _as_hourly_series(row[col]) for col in hourly_columns}
        lengths = [len(vals) for vals in hourly_values.values() if len(vals) > 0]
        if len(lengths) == 0:
            return pd.DataFrame(columns=parameter_columns + ['hour', 'datetime'] + hourly_columns)

        num_hours = max(lengths)
        expanded_rows = {col: [row[col]] * num_hours for col in parameter_columns}
        expanded_rows['hour'] = list(range(1, num_hours + 1))
        # (the index of df_subset is the position of each row)
        expanded_rows['datetime'] = _datetimes(row_stretches[row.name], num_hours)

        for col in hourly_columns:
            values = hourly_values[col]
            if len(values) == num_hours:
                expanded_rows[col] = values
            elif len(values) == 0:
                expanded_rows[col] = [np.nan] * num_hours
            elif len(values) < num_hours:
                expanded_rows[col] = values + [np.nan] * (num_hours - len(values))
            else:
                expanded_rows[col] = values[:num_hours]

        return pd.DataFrame(expanded_rows)

    # Apply the function to each row and concatenate the results. The empty frames of the rows
    # without values are left out: with pandas >= 3 they would turn 'datetime' into an object column.
    expanded_frames = [frame for frame in df_subset.apply(expand_hourly_data, axis=1).to_list() if not frame.empty]
    if not expanded_frames:
        return pd.DataFrame(columns=parameter_columns + ['hour', 'datetime'] + hourly_columns)
    expanded_df = pd.concat(expanded_frames, ignore_index=True)

    return expanded_df


def is_empty_cell(cell: Any) -> bool:
    """Whether a cell of a column with hourly values has none (NaN or None), such as that of an output in the
    simulations of an IDF that does not have it."""
    return bool(pd.api.types.is_scalar(cell) and pd.isna(cell))


def first_column_with(columns, text: str) -> Optional[str]:
    """The first column with a text in its name, or None: one with the capitals of the text or, without any, one with
    other capitals, since the columns have the names of the outputs as the user writes them
    ('heating:electricity')."""
    found = [column for column in columns if text.lower() in str(column).lower()]
    return next((column for column in found if text in str(column)), found[0] if found else None)


def identify_hourly_columns(df):
    """Identifies the columns which contains strings representing lists. Some of their cells can be empty.
    
    :param df: the pandas DataFrame
    :return: the list of column names
    
    Usage
    -----
    Use `identify_hourly_columns` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = identify_hourly_columns(df=...)
    """
    def _is_hourly_value(value):
        if isinstance(value, str):

            stripped = value.strip()
            return stripped.startswith('[') and stripped.endswith(']')
        if isinstance(value, (list, tuple, np.ndarray)):
            return True
        return False


    hourly_columns = []
    for col in df.columns:
        cells = [cell for cell in df[col] if not is_empty_cell(cell)]
        if cells and all(_is_hourly_value(cell) for cell in cells):
            hourly_columns.append(col)


    if not hourly_columns:
        # str(x) instead of astype(str): with pandas >= 3, astype(str) keeps missing values as NaN.
        hourly_columns = [
            col for col in df.columns if
            df[col].map(lambda x: str(x).strip().startswith('[') and str(x).strip().endswith(']')).all()
        ]

    return hourly_columns

def make_all_combinations(parameters_values_dict: dict) -> pd.DataFrame:
    """Takes all values from all the parameters and return a pandas DataFrame with all possible combinations.
    
    :param parameters_values_dict: a dictionary in the format {'parameter name': list_of_values}
    :return: a pandas DataFrame with all possible combinations
    
    Usage
    -----
    Use `make_all_combinations` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = make_all_combinations(parameters_values_dict=...)
    """

    from itertools import product
    combinations = list(product(*parameters_values_dict.values()))
    parameters_values_df = pd.DataFrame(combinations, columns=parameters_values_dict.keys())
    return parameters_values_df


SUBPLOT_ORDER_MODES = ('auto', 'alphabetical', 'ascending', 'descending', 'custom')
DATA_FILTER_EMPTY_MODES = ('error', 'warn', 'ignore')


def _subplot_sort_key(value, case_sensitive: bool = False):
    """Build a deterministic sort key for subplot labels.

    Parameters
    ----------
    value : Any
        Label value to convert into a sort key.
    case_sensitive : bool, optional
        Whether sorting should preserve case.

    Returns
    -------
    str
        Sort key used by subplot ordering helpers.

    Usage
    -----
    Called internally by subplot ordering functions.

    Examples
    --------
    key = _subplot_sort_key('Cooling', case_sensitive=False)
    """
    text = str(value)
    return text if case_sensitive else text.casefold()


def _subplot_custom_match_key(value, case_sensitive: bool = False):
    """Normalize labels used in custom subplot matching.

    Parameters
    ----------
    value : Any
        Raw label value from data or user custom order.
    case_sensitive : bool, optional
        Whether matching should preserve case.

    Returns
    -------
    Any
        Comparable value used to match custom labels against data labels.

    Usage
    -----
    Used internally by custom subplot ordering logic.

    Examples
    --------
    match_key = _subplot_custom_match_key('Office', case_sensitive=False)
    """
    if isinstance(value, str):
        return value if case_sensitive else value.casefold()
    return value


def _can_sort_subplot_values_numerically(values: list) -> bool:
    """Check whether subplot values can be safely sorted as numbers.

    Parameters
    ----------
    values : list
        Sequence of subplot labels.

    Returns
    -------
    bool
        ``True`` when every value can be converted to a finite float.

    Usage
    -----
    Used internally to decide between numeric and lexical ordering.

    Examples
    --------
    numeric = _can_sort_subplot_values_numerically(['1', '2', '3'])
    """
    if len(values) == 0:
        return False
    for value in values:
        if value is None:
            return False
        try:
            numeric_value = float(value)
        except (TypeError, ValueError):
            return False
        if np.isnan(numeric_value):
            return False
    return True
def _is_data_filter_sequence(value: Any) -> bool:
    """Determine whether a filter value is a supported sequence type.

    Parameters
    ----------
    value : Any
        Filter condition candidate.

    Returns
    -------
    bool
        ``True`` when the value is list-like and supported by filter logic.

    Usage
    -----
    Used internally by data-filter helpers to branch scalar vs sequence logic.

    Examples
    --------
    is_sequence = _is_data_filter_sequence(['A', 'B'])
    """
    if isinstance(value, (str, bytes, dict)):
        return False
    return isinstance(value, (list, tuple, set, np.ndarray, pd.Index, pd.Series))


def _casefold_if_needed(value: Any, case_sensitive: bool = False):
    """Case-fold text values when case-insensitive comparisons are requested.

    Parameters
    ----------
    value : Any
        Value to normalise.
    case_sensitive : bool, optional
        Whether string values should keep original case.

    Returns
    -------
    Any
        Original value or case-folded string.

    Usage
    -----
    Used by filtering utilities for consistent text matching.

    Examples
    --------
    normalized = _casefold_if_needed('Office', case_sensitive=False)
    """
    if case_sensitive or not isinstance(value, str):
        return value
    return value.casefold()


def _normalise_series_for_text(series: pd.Series, case_sensitive: bool = False) -> pd.Series:
    """Normalise a Series for text-based comparisons.

    Parameters
    ----------
    series : pd.Series
        Series to convert for textual matching.
    case_sensitive : bool, optional
        Whether strings should preserve original case.

    Returns
    -------
    pd.Series
        String-converted Series, optionally case-folded.

    Usage
    -----
    Used by scalar and sequence condition matching helpers.

    Examples
    --------
    text_series = _normalise_series_for_text(df['epw'], case_sensitive=False)
    """
    series_text = series.astype(str)
    return series_text if case_sensitive else series_text.str.casefold()


def _match_scalar_condition(series: pd.Series, condition: Any, case_sensitive: bool = False) -> pd.Series:
    """Build a boolean mask for scalar filter conditions.

    Parameters
    ----------
    series : pd.Series
        Series to evaluate.
    condition : Any
        Scalar condition value.
    case_sensitive : bool, optional
        Whether string matching should preserve case.

    Returns
    -------
    pd.Series
        Boolean mask where rows satisfy the scalar condition.

    Usage
    -----
    Used internally by `apply_data_filter` mask construction.

    Examples
    --------
    mask = _match_scalar_condition(df['epw'], 'Seville.epw', case_sensitive=False)
    """
    if isinstance(condition, str):
        lhs = _normalise_series_for_text(series, case_sensitive=case_sensitive)
        rhs = _casefold_if_needed(condition, case_sensitive=case_sensitive)
        return lhs == rhs
    return series == condition


def _match_sequence_condition(series: pd.Series, condition_values: list, case_sensitive: bool = False) -> pd.Series:
    """Build a boolean mask for sequence-based filter conditions.

    Parameters
    ----------
    series : pd.Series
        Series to evaluate.
    condition_values : list
        Accepted values for inclusion checks.
    case_sensitive : bool, optional
        Whether string matching should preserve case.

    Returns
    -------
    pd.Series
        Boolean mask where rows match one of the provided values.

    Usage
    -----
    Used internally by include/exclude filter operations.

    Examples
    --------
    mask = _match_sequence_condition(df['epw'], ['Seville.epw', 'Sydney.epw'])
    """
    if len(condition_values) == 0:
        return pd.Series(False, index=series.index)
    if all(isinstance(v, str) for v in condition_values):
        lhs = _normalise_series_for_text(series, case_sensitive=case_sensitive)
        rhs_values = [_casefold_if_needed(v, case_sensitive=case_sensitive) for v in condition_values]
        return lhs.isin(rhs_values)
    return series.isin(condition_values)
def _numeric_compare_series(series: pd.Series, op: str, value: Any, context: str) -> pd.Series:
    """Apply a numeric comparison operator to a pandas Series.

    Parameters
    ----------
    series : pd.Series
        Series to compare numerically.
    op : str
        Operator name (``gt``, ``ge``, ``lt``, ``le``).
    value : Any
        Threshold value converted to float.
    context : str
        Context label used in error messages.

    Returns
    -------
    pd.Series
        Boolean mask from the numeric comparison.

    Usage
    -----
    Used internally by `_build_filter_mask` for operator dictionaries.

    Examples
    --------
    mask = _numeric_compare_series(df['Energy'], 'lt', 1000, context='apply_data_filter')
    """
    numeric_series = pd.to_numeric(series, errors='coerce')
    try:
        numeric_value = float(value)
    except (TypeError, ValueError) as err:
        raise ValueError(f"{context}: operator '{op}' expects a numeric value.") from err
    if op == 'gt':
        return numeric_series > numeric_value
    if op == 'ge':
        return numeric_series >= numeric_value
    if op == 'lt':
        return numeric_series < numeric_value
    if op == 'le':
        return numeric_series <= numeric_value
    raise ValueError(f"{context}: unsupported numeric operator '{op}'.")
def _build_filter_mask(series: pd.Series, condition: Any, case_sensitive: bool = False, context: str = 'data_filter') -> pd.Series:
    """Build a row-selection mask from scalar, sequence, or operator rules.

    Parameters
    ----------
    series : pd.Series
        Series to evaluate.
    condition : Any
        Filter condition, either scalar, sequence, or operator dictionary.
    case_sensitive : bool, optional
        Whether string matching should preserve case.
    context : str, optional
        Context label used in validation/error messages.

    Returns
    -------
    pd.Series
        Boolean mask identifying rows that satisfy the condition.

    Usage
    -----
    Used internally by `apply_data_filter` for include/exclude operations.

    Examples
    --------
    mask = _build_filter_mask(df['building_type'], {'in': ['office', 'residential']})
    """
    if isinstance(condition, dict):
        if len(condition) == 0:
            raise ValueError(f'{context}: empty condition dict is not allowed.')
        combined_mask = pd.Series(True, index=series.index)
        for (raw_op, op_value) in condition.items():
            op = str(raw_op).strip().lower()
            if op in ('in', 'values'):
                if not _is_data_filter_sequence(op_value):
                    raise ValueError(f"{context}: operator '{raw_op}' expects a list-like value.")
                part = _match_sequence_condition(
                    series=series,
                    condition_values=list(op_value),
                    case_sensitive=case_sensitive,
                )
            elif op == 'between':
                if not _is_data_filter_sequence(op_value) or len(list(op_value)) != 2:
                    raise ValueError(f"{context}: operator 'between' expects two values [min, max].")
                (lo, hi) = list(op_value)
                lo_num = pd.to_numeric(pd.Series([lo]), errors='coerce').iloc[0]
                hi_num = pd.to_numeric(pd.Series([hi]), errors='coerce').iloc[0]
                if pd.notna(lo_num) and pd.notna(hi_num):
                    numeric_series = pd.to_numeric(series, errors='coerce')
                    part = numeric_series.between(float(lo_num), float(hi_num), inclusive='both')
                else:
                    part = series.between(lo, hi, inclusive='both')
            elif op in ('gt', 'ge', 'lt', 'le'):
                part = _numeric_compare_series(series=series, op=op, value=op_value, context=context)
            elif op in ('eq', 'ne'):
                part = _match_scalar_condition(series=series, condition=op_value, case_sensitive=case_sensitive)
                if op == 'ne':
                    part = ~part
            elif op == 'contains':
                values = [op_value] if isinstance(op_value, str) else list(op_value) if _is_data_filter_sequence(op_value) else None
                if values is None:
                    raise ValueError(f"{context}: operator 'contains' expects a string or list of strings.")
                part = pd.Series(False, index=series.index)
                lhs = series.astype(str)
                for token in values:
                    if not isinstance(token, str):
                        raise ValueError(f"{context}: operator 'contains' only supports string tokens.")
                    part |= lhs.str.contains(token, case=case_sensitive, regex=False, na=False)
            elif op == 'regex':
                if not isinstance(op_value, str):
                    raise ValueError(f"{context}: operator 'regex' expects a pattern string.")
                part = series.astype(str).str.contains(op_value, case=case_sensitive, regex=True, na=False)
            elif op == 'isna':
                part = series.isna() if bool(op_value) else ~series.isna()
            else:
                raise ValueError(
                    f"{context}: unsupported operator '{raw_op}'. Supported operators are: "
                    "in, values, between, gt, ge, lt, le, eq, ne, contains, regex, isna."
                )
            combined_mask &= part.fillna(False)
        return combined_mask
    if _is_data_filter_sequence(condition):
        return _match_sequence_condition(series=series, condition_values=list(condition), case_sensitive=case_sensitive)
    return _match_scalar_condition(series=series, condition=condition, case_sensitive=case_sensitive)
def apply_data_filter(
        df: pd.DataFrame,
        data_filter: Optional[dict] = None,
        case_sensitive: bool = False,
        strict: bool = True,
        on_empty: Literal['error', 'warn', 'ignore'] = 'error',
        context: str = 'apply_data_filter',
) -> tuple[pd.DataFrame, dict]:
    """Apply include/exclude/query row filtering and return (filtered_df, report).
    
    Parameters
    ----------
    df : Any
        Input dataframe used by this routine.
    data_filter : Any
        Rows to keep: a dict with any of the keys 'include' and 'exclude' ({column: value, list of values or dict of
        operators such as 'between', 'ge' or 'contains'}) and 'query' (one or several expressions of DataFrame.query).
        None (default) keeps all.
    case_sensitive : Any
        If True, the texts of data_filter must match the case of the data (False by default).
    strict : Any
        Boolean or mode flag controlling behaviour.
    on_empty : Any
        What to do if no row is left: 'error' (default, a ValueError), 'warn' (a printed message) or 'ignore'.
    context : Any
        Label or identifier used for diagnostics and reporting.
    
    Usage
    -----
    Use `apply_data_filter` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = apply_data_filter(df=..., data_filter=..., case_sensitive=..., ...)
    """
    if on_empty not in DATA_FILTER_EMPTY_MODES:
        raise ValueError(f"{context}: on_empty must be one of {DATA_FILTER_EMPTY_MODES}.")
    filtered_df = df.copy()
    rows_before = len(filtered_df)
    report = {
        'rows_before': rows_before,
        'rows_after': rows_before,
        'rows_removed': 0,
        'applied_rules': [],
        'missing_columns': [],
    }
    if data_filter is None:
        return (filtered_df, report)
    if not isinstance(data_filter, dict):
        raise TypeError(f'{context}: data_filter must be a dict or None.')
    allowed_keys = {'include', 'exclude', 'query'}
    unknown_keys = [k for k in data_filter.keys() if k not in allowed_keys]
    if unknown_keys:
        raise ValueError(f"{context}: unsupported data_filter keys {unknown_keys}. Allowed keys: {sorted(allowed_keys)}.")
    for block_name in ('include', 'exclude'):
        block = data_filter.get(block_name, None)
        if block is None:
            continue
        if not isinstance(block, dict):
            raise TypeError(f"{context}: data_filter['{block_name}'] must be a dict.")
        mask = pd.Series(True, index=filtered_df.index)
        for (column, condition) in block.items():
            if column not in filtered_df.columns:
                missing_msg = (
                    f"{context}: column '{column}' from data_filter['{block_name}'] was not found. "
                    f'Available columns: {list(filtered_df.columns)}'
                )
                if strict:
                    raise KeyError(missing_msg)
                report['missing_columns'].append(column)
                continue
            column_mask = _build_filter_mask(
                series=filtered_df[column],
                condition=condition,
                case_sensitive=case_sensitive,
                context=f"{context} ({block_name}.{column})",
            )
            if block_name == 'include':
                mask &= column_mask.fillna(False)
            else:
                mask &= ~column_mask.fillna(False)
            report['applied_rules'].append(f'{block_name}:{column}')
        filtered_df = filtered_df.loc[mask].copy()
    queries = data_filter.get('query', None)
    if queries is not None:
        query_list = [queries] if isinstance(queries, str) else list(queries)
        for query_expr in query_list:
            if not isinstance(query_expr, str) or len(query_expr.strip()) == 0:
                raise ValueError(f'{context}: each query expression must be a non-empty string.')
            try:
                filtered_df = filtered_df.query(query_expr, engine='python').copy()
            except Exception as err:
                raise ValueError(f"{context}: invalid query expression '{query_expr}'. {err}") from err
            report['applied_rules'].append(f'query:{query_expr}')
    rows_after = len(filtered_df)
    report['rows_after'] = rows_after
    report['rows_removed'] = rows_before - rows_after
    if rows_after == 0:
        empty_msg = f"{context}: filtering returned zero rows."
        if on_empty == 'error':
            raise ValueError(empty_msg)
        if on_empty == 'warn':
            print(f'[!] Warning: {empty_msg}')
    return (filtered_df, report)
def resolve_subplot_order(
        values: list,
        mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
        custom_values: Optional[list] = None,
        case_sensitive: bool = False,
) -> list:
    """Resolve ordered subplot labels for one subplot dimension.
    
    Parameters
    ----------
    values : Any
        Values of the row or the column of subplots, in the order of the data.
    mode : Any
        Order: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending' (numeric if all the
        values are numbers) or 'custom' (that of custom_values).
    custom_values : Any
        Only with mode='custom': the values in order; the values that it leaves out go last, and one that is not in
        the data raises a ValueError.
    case_sensitive : Any
        If True, the case of the texts counts when they are sorted or matched with custom_values (False by default).
    
    Usage
    -----
    Use `resolve_subplot_order` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = resolve_subplot_order(values=..., mode=..., custom_values=..., ...)
    """
    values_list = list(values)
    if mode not in SUBPLOT_ORDER_MODES:
        raise ValueError(f"subplot_order_mode must be one of: {', '.join(SUBPLOT_ORDER_MODES)}")
    if mode == 'auto':
        return values_list
    if mode == 'alphabetical':
        return sorted(values_list, key=lambda x: _subplot_sort_key(x, case_sensitive=case_sensitive))
    if mode in ('ascending', 'descending'):
        reverse = mode == 'descending'
        if _can_sort_subplot_values_numerically(values_list):
            return sorted(values_list, key=lambda x: float(x), reverse=reverse)
        return sorted(
            values_list,
            key=lambda x: _subplot_sort_key(x, case_sensitive=case_sensitive),
            reverse=reverse,
        )
    if custom_values is None:
        raise ValueError("subplot_order_mode='custom' requires custom values for the active subplot dimension.")
    custom_list = list(custom_values)
    available_by_key = {}
    for value in values_list:
        key = _subplot_custom_match_key(value, case_sensitive=case_sensitive)
        if key not in available_by_key:
            available_by_key[key] = value
    invalid_values = []
    seen_keys = set()
    ordered_values = []
    for value in custom_list:
        key = _subplot_custom_match_key(value, case_sensitive=case_sensitive)
        if key not in available_by_key:
            invalid_values.append(value)
            continue
        if key in seen_keys:
            continue
        ordered_values.append(available_by_key[key])
        seen_keys.add(key)
    if invalid_values:
        raise ValueError(
            'Custom subplot order contains values that are not present in the data. '
            f'Invalid values: {invalid_values}. Available values: {values_list}'
        )
    # Preserve any remaining categories not explicitly listed in custom_values.
    for value in values_list:
        key = _subplot_custom_match_key(value, case_sensitive=case_sensitive)
        if key not in seen_keys:
            ordered_values.append(value)
            seen_keys.add(key)
    return ordered_values
def resolve_subplot_orders(
        dimension_values: dict,
        mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
        custom: Optional[dict] = None,
        case_sensitive: bool = False,
        context: str = 'Subplot ordering',
) -> dict:
    """Resolve ordered subplot labels for multiple subplot dimensions (e.g., row/col).
    
    Parameters
    ----------
    dimension_values : Any
        Dict with the values of each dimension ('row', 'col'); those with None are not used.
    mode : Any
        Order of the subplots: 'auto' (default, that of the data), 'alphabetical', 'ascending', 'descending' (numeric
        if all the values are numbers) or 'custom' (that of custom).
    custom : Any
        Only with mode='custom': dict with the values in order of one or more of the dimensions.
    case_sensitive : Any
        If True, the case of the texts counts when they are sorted or matched with custom (False by default).
    context : Any
        Label or identifier used for diagnostics and reporting.
    
    Usage
    -----
    Use `resolve_subplot_orders` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = resolve_subplot_orders(dimension_values=..., mode=..., custom=..., ...)
    """
    if mode not in SUBPLOT_ORDER_MODES:
        raise ValueError(f"subplot_order_mode must be one of: {', '.join(SUBPLOT_ORDER_MODES)}")
    if custom is not None and not isinstance(custom, dict):
        raise TypeError('subplot_order_custom must be a dictionary or None.')
    active_dimensions = {
        dim_name: list(values)
        for (dim_name, values) in (dimension_values or {}).items()
        if values is not None
    }
    if mode != 'auto' and len(active_dimensions) == 0:
        raise ValueError(
            f"{context}: subplot_order_mode='{mode}' was requested but there are no active subplot dimensions."
        )
    if mode != 'custom' and custom is not None:
        raise ValueError("subplot_order_custom can only be used when subplot_order_mode='custom'.")
    if mode == 'custom':
        if custom is None:
            raise ValueError("subplot_order_mode='custom' requires subplot_order_custom.")
        invalid_dims = [dim for dim in custom.keys() if dim not in active_dimensions]
        if invalid_dims:
            raise ValueError(
                f"{context}: subplot_order_custom includes dimensions not active in this plot: {invalid_dims}. "
                f'Active dimensions: {list(active_dimensions.keys())}'
            )
    resolved = {}
    for (dim_name, values) in active_dimensions.items():
        try:
            if mode == 'custom' and dim_name not in custom:
                # Allow partial custom configuration: unspecified dimensions preserve current order.
                resolved[dim_name] = resolve_subplot_order(
                    values=values,
                    mode='auto',
                    custom_values=None,
                    case_sensitive=case_sensitive,
                )
                continue
            resolved[dim_name] = resolve_subplot_order(
                values=values,
                mode=mode,
                custom_values=custom.get(dim_name) if mode == 'custom' else None,
                case_sensitive=case_sensitive,
            )
        except Exception as err:
            raise ValueError(
                f"{context}: invalid subplot order for dimension '{dim_name}'. {err}"
            ) from err
    return resolved

