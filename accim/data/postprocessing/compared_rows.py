# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The rows that :meth:`accim.data.postprocessing.main.Table.wrangled_table` puts together and compares.

A wrangled table has a column for each category (each combination of the values of the gathered variables) and a row for
each combination of the values of the others, and compares the categories in each row. The comparison says something if
both categories have the same simulations there, of as many hours:

- :func:`index_variables` gives the variables that tell the rows apart;
- :func:`unlike_cells` finds the cells of two categories with other simulations or other hours, such as those of a
  combination that was not simulated with one of the weather files that the table adds up;
- :func:`apart` says why two categories do not meet in any row, or in any month if they are in the columns
  (:func:`with_months`);
- :func:`several_rows` says which variables change in the rows that should be only one.
"""

from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from accim.data.postprocessing.table_stages import _varies

__all__ = [
    'Apart',
    'DATES',
    'UnlikeCells',
    'apart',
    'apart_message',
    'index_variables',
    'several_rows',
    'unlike_cells',
    'with_months',
]

#: The columns of the dates of a table.
DATES = ('Date/time', 'Month', 'Day', 'Hour', 'Minute')
# The differences, or the categories, that a message has
_EXAMPLES = 3
# The helper columns, with names that no table has: the variables of the rows can have any other
_CATEGORY, _MONTH, _ROW, _FOUND = ' category', ' month', ' row', ' found'


def index_variables(rows: pd.DataFrame, variables: Sequence[str], gathered: Sequence[str] = (),
                    kept: Sequence[str] = (), repeated: Sequence[str] = ()) -> List[str]:
    """The variables that tell apart the rows of a wrangled table, besides those gathered in its columns.

    They are those that change in the rows (:func:`accim.data.postprocessing.table_stages._varies`), with two
    exceptions:

    - The ventilation control, when the HVAC modes are gathered and each mode has one ('VC_X', none, in HM_0), as with
      the defaults of :class:`accim.sim.accis.AddAccis`, VC_0 in HM_1 and VC_4 in HM_2. It would put each mode in a row
      of its own, where there is no other to compare it with, and it says nothing that the mode does not say.
    - Those that are not taken as changing, because they have one value besides that of the arguments that do not apply
      (the name suffixes 'NS_X' and 'NS_new') or because others say the same (``repeated``), but without which several
      rows would have the same names and dates.

    :param rows: The rows of the table.
    :param variables: The columns to choose from.
    :param gathered: The variables whose values are the columns of the wrangled table.
    :param kept: The variables that the caller asked for (``vars_to_keep``).
    :param repeated: The variables that others repeat, such as the name of the EPW file in a table that has its parts.
    :return: The variables, in the order of ``variables``.
    """
    changing = [name for name in variables
                if name not in gathered and name not in repeated and _varies(rows[name])]
    if 'HVACmode' in gathered and 'VentCtrl' in changing and 'VentCtrl' not in kept:
        if not rows[['HVACmode', 'VentCtrl']].drop_duplicates()['HVACmode'].duplicated().any():
            changing.remove('VentCtrl')

    others = [name for name in variables
              if name not in gathered and name not in changing and rows[name].nunique() > 1]
    if others:
        names = list(dict.fromkeys([*gathered, *changing, *(date for date in DATES if date in rows.columns)]))
        alike = rows[rows.duplicated(names, keep=False)] if names else rows
        for name in others:
            if len(alike) and _repeats(alike, [*names, name]) < _repeats(alike, names):
                names.append(name)
                changing.append(name)
    return [name for name in variables if name in changing]


def _repeats(rows: pd.DataFrame, names: Sequence[str]) -> int:
    """The number of rows with the values of a row above."""
    return int(rows.duplicated(names).sum()) if names else max(len(rows) - 1, 0)


class UnlikeCells(NamedTuple):
    """The cells of a wrangled table whose simulations, or their hours, are not those of the baseline in the same row.

    :ivar baseline: The category with which the others are compared.
    :ivar cells: For each of the others, an array of the rows of the table, the months (one, if they are not in the
        columns) and the value columns, True in those cells.
    :ivar examples: The first differences, as texts.
    """
    baseline: Optional[str]
    cells: Dict[str, np.ndarray]
    examples: List[str]

    def message(self, compared: bool, of: str = 'the wrangled table') -> Optional[str]:
        """The text that tells them, or None if there is none.

        :param compared: Whether the table has comparison columns.
        :param of: What has the categories.
        """
        if not self.examples:
            return None
        more = '; and others' if len(self.examples) > _EXAMPLES else ''
        return (f'Some categories of {of} do not have the same simulations, or the same hours, as '
                f'{self.baseline!r}: {"; ".join(self.examples[:_EXAMPLES])}{more}. '
                + ('They are not compared there: their comparison columns have no value (NaN).' if compared
                   else 'Their values cannot be compared there.'))


def unlike_cells(rows: pd.DataFrame, hours: pd.Series, val_cols: Sequence[str], index: Optional[pd.Index],
                 left_out: Sequence[str], category: pd.Series, month: Optional[pd.Series] = None,
                 baseline: Optional[str] = None) -> UnlikeCells:
    """Compare what the cells of each category of a wrangled table have with those of the baseline.

    A cell has the rows of a category, of a row of the wrangled table and of a month (if the months are in the columns).
    They are of several simulations if the table leaves out some variable that changes. Two cells are alike if they have
    as many hours of each simulation, or a day more or less in a February or in a run period (a leap year). Which hours
    they are is not looked at, nor whether each of them has a value: a simulation is only left out of the columns
    without any value in its hours, since the output of a user can have them in some hours only, such as the degrees
    above a limit.

    The simulations of the two categories are matched by the variables left out. Those of which the two categories have
    no value in common are not used, since they change with the category: the ventilation control of two HVAC modes, or
    the category of two comfort standards. The cells in which one of the two has no value are not told, since the table
    shows it: they have no comparison.

    :param rows: The rows of the table.
    :param hours: The hours of each row; NaN if they are not known, which only tells whether there are values.
    :param val_cols: The value columns.
    :param index: The rows of the wrangled table, whose names are the variables of them; None if it has only one.
    :param left_out: The variables that change in the rows and are neither in the rows nor in the columns.
    :param category: The category of each row.
    :param month: The month of each row, if the months are in the columns, which are in their order.
    :param baseline: The category to compare with; if it is not one of them, the one with the most hours.
    """
    val_cols = list(val_cols)
    of_row, categories = pd.factorize(category)
    categories = list(categories)
    if len(categories) < 2 or not val_cols:
        return UnlikeCells(baseline, {}, [])

    # The parts of the cells: the rows with the same names and month, whose values are taken as numbers
    names = [] if index is None else list(index.names)
    keys = pd.DataFrame({_CATEGORY: of_row, _MONTH: 0 if month is None else pd.factorize(month, sort=True)[0]})
    for name in (*names, *left_out):
        keys[name] = pd.factorize(rows[name])[0]
    group = keys.groupby(list(keys.columns), sort=False).ngroup().to_numpy()
    first = np.unique(group, return_index=True)[1]
    parts = keys.iloc[first].reset_index(drop=True)
    parts[_ROW] = 0 if index is None else _positions(index, rows[names].iloc[first])
    has_values = np.column_stack([np.bincount(group, weights=rows[name].notna()) > 0 for name in val_cols])
    of_part = np.where(has_values, np.bincount(group, weights=hours.to_numpy(dtype=float))[:, None], 0.0)
    leap = (np.ones(len(first), dtype=bool) if 'Month' not in rows.columns else
            (rows['Month'].iloc[first].astype(str) == '02').to_numpy())
    in_table = parts[_ROW].to_numpy() >= 0
    parts, first, of_part, leap = parts[in_table], first[in_table], of_part[in_table], leap[in_table]
    of_category = parts[_CATEGORY].to_numpy()
    if baseline not in categories:
        baseline = categories[max(range(len(categories)), key=lambda number: (
            np.nansum(of_part[of_category == number]), np.count_nonzero(of_part[of_category == number])))]

    cells: Dict[str, np.ndarray] = {}
    examples: Dict[str, None] = {}
    shape = (1 if index is None else len(index), 1 if month is None else month.nunique(), len(val_cols))
    # (arrays: with a table of pandas for each category, those of 500 categories took more than the wrangled table)
    numbers, of_baseline = {name: parts[name].to_numpy() for name in parts.columns}, categories.index(baseline)
    for number, other in enumerate(categories):
        if other == baseline:
            continue
        chosen = np.flatnonzero((of_category == of_baseline) | (of_category == number))
        is_base = of_category[chosen] != number
        matched = [name for name in left_out
                   if np.intersect1d(numbers[name][chosen[is_base]], numbers[name][chosen[~is_base]]).size]
        # Each simulation in each cell, and its hours in the two categories
        group, first_of = _groups(numbers[name][chosen] for name in (_ROW, _MONTH, *matched))
        base_hours = _added(group, np.where(is_base[:, None], of_part[chosen], 0.0))
        other_hours = _added(group, np.where(is_base[:, None], 0.0, of_part[chosen]))
        cell = (numbers[_ROW][chosen[first_of]], numbers[_MONTH][chosen[first_of]])
        in_both = np.ones(shape, dtype=bool)
        for part_hours in (base_hours, other_hours):
            with_values = np.zeros(shape, dtype=bool)
            np.logical_or.at(with_values, cell, part_hours != 0)
            in_both &= with_values
        unlike = ~_alike(base_hours, other_hours, leap[chosen][first_of]) & in_both[cell]
        cells[other] = np.zeros(shape, dtype=bool)
        np.logical_or.at(cells[other], cell, unlike)

        # What the message tells: each simulation once, whatever its months (one more than the message has, to know
        # whether there are others; what the baseline lacks is found again with each category)
        found = np.flatnonzero(unlike.any(axis=1))
        if not len(found) or len(examples) > _EXAMPLES:
            continue
        simulation = parts.iloc[chosen[first_of[found]]].assign(**{_FOUND: found})
        for _, those in simulation.groupby([_ROW, *matched], sort=False)[_FOUND]:
            if len(examples) > _EXAMPLES:
                break
            those = those.to_numpy()
            positions = first[chosen[first_of[those]]]
            examples[_difference(
                baseline, other, base_hours[those], other_hours[those], unlike[those], val_cols,
                simulation=_values(rows.iloc[positions[0]], matched), row=_values(rows.iloc[positions[0]], names),
                months=[] if month is None else sorted(month.iloc[positions].astype(str)))] = None
    return UnlikeCells(baseline, cells, list(examples))


def _positions(index: pd.Index, values: pd.DataFrame) -> np.ndarray:
    """The number of the row of a wrangled table that has some values, or -1 if it has none with them (the rows without
    one of the names, which 'pivot' leaves out)."""
    numbered = index.to_frame(index=False).assign(**{_ROW: np.arange(len(index))})
    return values.merge(numbered, on=list(index.names), how='left')[_ROW].fillna(-1).to_numpy(dtype=int)


def _groups(columns: Iterable[np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
    """The groups of the rows with the same values of some columns of whole numbers: the number of that of each row, in
    the order in which they appear, and the first row of each one."""
    group = None
    for column in columns:
        values, of_row = np.unique(column, return_inverse=True)
        # (numbered again after each column, so that the numbers do not grow beyond those of an integer)
        group = of_row if group is None else np.unique(group * len(values) + of_row, return_inverse=True)[1]
    first, group = np.unique(group, return_index=True, return_inverse=True)[1:]
    order = np.argsort(first)
    return np.argsort(order)[group], first[order]


def _added(group: np.ndarray, values: np.ndarray) -> np.ndarray:
    """The sums of the rows of ``values`` of each group (a number, from 0)."""
    return np.column_stack([np.bincount(group, weights=column) for column in values.T])


def _alike(base: np.ndarray, other: np.ndarray, leap: np.ndarray) -> np.ndarray:
    """Whether the hours of two categories are the same, or the ones that are known say nothing else."""
    difference = np.abs(base - other)
    a_leap_day = leap[:, None] & (difference < 24.001) & (np.minimum(base, other) > 28 * 24 - 0.001)
    return ((base != 0) == (other != 0)) & (~(difference > 0.001) | a_leap_day)


def _shown(names: Sequence[str]) -> List[str]:
    """Some variables, without the date and time if the month, the day or the hour say it too."""
    return [name for name in names if name != 'Date/time' or not set(DATES[1:]) & set(names)]


def _values(row: pd.Series, names: Sequence[str]) -> str:
    return ', '.join(f'{name}={row[name]}' for name in _shown(names))


def _difference(baseline: str, other: str, base_hours: np.ndarray, other_hours: np.ndarray, unlike: np.ndarray,
                val_cols: Sequence[str], simulation: str, row: str, months: Sequence[str]) -> str:
    """The text of a difference: the hours of a simulation in two categories of a row, in the months where they are
    not alike."""
    columns = unlike.any(axis=0)
    first = int(columns.argmax())
    of_base, of_other = base_hours[unlike[:, first], first].sum(), other_hours[unlike[:, first], first].sum()
    where = [text for text in (row, f'month {", ".join(months)}' if months else '',
                               '' if columns.all() else f'column {val_cols[first]!r}') if text]
    where = f' in {"; ".join(where)}' if where else ''
    if of_base == 0 or of_other == 0:
        return f'{baseline if of_base == 0 else other!r} lacks {simulation}{where}'
    of_simulation = f' of {simulation}' if simulation else ''
    return f'{other!r} has {of_other:g} h{of_simulation}{where}, and {baseline!r}, {of_base:g} h'


def with_months(index: Optional[pd.Index], months: Sequence[str]) -> pd.Index:
    """The rows of a wrangled table in each of the months that it has in its columns.

    :param index: The rows; None if there is only one, without variables.
    """
    rows = [()] if index is None else index.to_frame(index=False).itertuples(index=False, name=None)
    return pd.MultiIndex.from_tuples([(*row, month) for row in rows for month in months],
                                     names=[*([] if index is None else index.names), 'Month'])


class Apart(NamedTuple):
    """Why two categories of a wrangled table are in no row together.

    :ivar variables: The variables of the rows of which they have no value in common: none if they have some of each
        variable, but in other combinations.
    :ivar one_row: Whether each category has one row for each combination of the other variables of the rows, so that
        nothing is added up if the table leaves those out.
    """
    variables: List[str]
    one_row: bool


def apart(index: pd.Index, base: np.ndarray, other: np.ndarray) -> Optional[Apart]:
    """Why two categories of a wrangled table are in no row together.

    :param index: The rows of the table (:func:`with_months` if it has the months in its columns).
    :param base: Whether each row has some value of a category.
    :param other: The same, of another one.
    :return: None if some row has both, or if one of them has no values.
    """
    if not base.any() or not other.any() or (base & other).any():
        return None
    of_base, of_other = index[base].to_frame(index=False), index[other].to_frame(index=False)
    names = [name for name in index.names if not set(of_base[name]) & set(of_other[name])]
    rest = [name for name in index.names if name not in names]
    return Apart(names, not any(_repeats(of, rest) for of in (of_base, of_other)))


def apart_message(baseline: str, reasons: Dict[str, Optional[Apart]], index: Sequence[str],
                  gathered: Sequence[str], variables: Sequence[str]) -> Optional[str]:
    """The text that says which categories are not compared with the baseline in any row, and why.

    :param reasons: The answer of :func:`apart` for each category.
    :param index: The variables of the rows of the table.
    :param gathered: The gathered variables.
    :param variables: The columns that can be in the rows.
    """
    by_reason: Dict[Tuple[str, ...], List[str]] = {}
    for category, reason in reasons.items():
        if reason is not None:
            by_reason.setdefault(tuple(reason.variables), []).append(category)
    if not by_reason:
        return None
    texts = []
    for names, categories in by_reason.items():
        shown = ', '.join(repr(category) for category in categories[:_EXAMPLES])
        shown += f' and {len(categories) - _EXAMPLES} more' if len(categories) > _EXAMPLES else ''
        texts.append(f'{shown} (with other values of {", ".join(_shown(names))})' if names else
                     f'{shown} (in other combinations of {", ".join(_shown(index))})')
    text = (f'Nothing is compared in the wrangled table between {baseline!r}, the baseline, and {"; ".join(texts)}: '
            f'their comparison columns have no value (NaN).')
    changing = [name for name in index if any(name in names for names in by_reason)]
    # (without the dates, a month would be compared with another one)
    if changing and not set(changing) & set(DATES):
        text += f' To compare them, gather {", ".join(changing)} too (vars_to_gather={[*gathered, *changing]})'
        if all(reason is None or reason.one_row for reason in reasons.values()):
            # vars_to_keep needs a variable: any that does not change, if the rows have no other
            kept = [name for name in index if name not in changing] or [
                name for name in variables if name not in index and name not in gathered][:1]
            text += f', or leave {"it" if len(changing) == 1 else "them"} out of the rows (vars_to_keep={kept})'
        text += '.'
    return text


def several_rows(rows: pd.DataFrame, keys: Sequence[str], variables: Sequence[str]) -> Tuple[str, List[str]]:
    """What tells apart the rows with the same values of some columns.

    :param rows: The rows of the table.
    :param keys: The columns that should tell them apart.
    :param variables: The other columns of the names and of the dates.
    :return: The values of ``keys`` of the first of those rows, as a text, and the variables that change among the rows
        with the same ones: none if they have the same names and dates.
    """
    keys = list(keys)
    alike = rows[rows.duplicated(keys, keep=False)]
    groups = alike.groupby(keys, observed=True, sort=False)
    changing = [name for name in variables
                if name in rows.columns and name not in keys and (groups[name].nunique(dropna=False) > 1).any()]
    if any(name.startswith('EPW_') for name in changing):
        # The parts of the name of the EPW say it
        changing = [name for name in changing if name not in ('EPW', 'EPW_Scenario-Year')]
    return _values(alike.iloc[0], keys), changing
