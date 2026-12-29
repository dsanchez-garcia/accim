"""Tests of what the figures of Table show, against tables whose values are known (review of 2026-12-29).

Each figure is drawn with the Agg backend, and its points, lines, limits and ticks are read back. The value of X of
each row is the number of its day plus 100 for the second city, and that of Y, 10 for the second city, 1 for the second
comfort mode and the number of the day.
"""
import copy

import matplotlib
matplotlib.use('Agg')
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from accim.data.postprocessing.main import Table

NAMES = ['Model', 'ComfStand', 'CAT', 'ComfMod', 'HVACmode', 'VentCtrl', 'VSToffset', 'MinOToffset', 'MaxWindSpeed',
         'ASTtol', 'NameSuffix', 'EPW', 'Source']
X = 'Outdoor Temperature (°C)'
Y = 'Heating Energy Demand (kWh/m2)'
Z = 'Cooling Energy Demand (kWh/m2)'
TOTAL = f'Total {Y}'

pytestmark = pytest.mark.filterwarnings('ignore:FigureCanvasAgg is non-interactive:UserWarning')


@pytest.fixture(autouse=True)
def _close_the_figures():
    yield
    plt.close('all')


def _values(city: int, mode: int, day: int) -> dict:
    return {X: 100. * city + day, Y: 10. * city + mode + day, Z: 5. * day}


def _table(cities=('Oslo', 'Seville'), modes=('CM_0', 'CM_3'), days=4, values=_values, frequency='daily') -> Table:
    """A Table with a row for each city, comfort mode and day."""
    rows = []
    for a, city in enumerate(cities):
        for b, mode in enumerate(modes):
            for day in range(days):
                row = {name: name for name in NAMES}
                row.update(EPW=city, ComfMod=mode, Month='01', Day=f'{day + 1:02d}')
                row.update({'Date/time': f'01/{day + 1:02d}', **values(a, b, day)})
                rows.append(row)
    table = object.__new__(Table)
    table.frequency, table.df, table.available_vars_to_gather = frequency, pd.DataFrame(rows), NAMES
    return table


def _scatter(table, y=Y, x=X, **kwargs):
    return table.scatter_plot(**{**dict(
        vars_to_gather_rows=['ComfMod'], vars_to_gather_cols=['EPW'], data_on_x_axis=x,
        data_on_y_main_axis=[['Energy', [y]]], colorlist_y_main_axis=[['Energy', ['b']]], show=False), **kwargs})


def _baseline(table, baseline='CM_0', y=Y, **kwargs):
    return table.scatter_plot_with_baseline(**{**dict(
        vars_to_gather_rows=['EPW'], vars_to_gather_cols=['ComfMod'], data_on_y_axis_baseline_plot=[y],
        baseline=baseline, colorlist_baseline_plot_data=['r'], show=False), **kwargs})


def _time(table, y=Y, **kwargs):
    return table.time_plot(**{**dict(
        vars_to_gather_rows=['ComfMod'], vars_to_gather_cols=['EPW'], data_on_y_main_axis=[['Energy', [y]]],
        colorlist_y_main_axis=[['Energy', ['b']]], show=False), **kwargs})


def _points(ax) -> list:
    """The points of the first data of a subplot that are drawn."""
    points = np.ma.filled(np.ma.asarray(ax.collections[0].get_offsets(), dtype=float), np.nan)
    return points[~np.isnan(points).any(axis=1)].tolist()


def _line(line) -> list:
    return np.column_stack([line.get_xdata(), line.get_ydata()]).astype(float).round(9).tolist()


# Which data each subplot has -----------------------------------------------------------------------------------------

def test_a_subplot_has_no_data_of_the_categories_whose_names_contain_its_name():
    """'Seville_2050' contains 'Seville': the subplot of Seville had the points of both."""
    table = _table(('Seville', 'Seville_2050'))

    figure = _scatter(table)
    assert [ax.get_title() for ax in figure.axes[:2]] == ['Seville', 'Seville_2050']
    assert _points(figure.axes[0]) == [[day, day] for day in range(4)]
    assert _points(figure.axes[1]) == [[100 + day, 10 + day] for day in range(4)]

    figure = _time(table)
    assert [[line.get_ydata().tolist() for line in ax.lines] for ax in figure.axes[:2]] == [
        [[day for day in range(4)]], [[10 + day for day in range(4)]]]

    figure = _baseline(table)
    assert [_points(ax) for ax in figure.axes] == [[[day, day + 1] for day in range(4)],
                                                   [[10 + day, 11 + day] for day in range(4)]]


def test_a_baseline_whose_name_contains_that_of_the_other_category():
    """The columns of MT_5 were those of MT_5 and of MT_50."""
    figure = _baseline(_table(('Seville',), ('MT_5', 'MT_50')), baseline='MT_50')

    assert _points(figure.axes[0]) == [[day + 1, day] for day in range(4)]


@pytest.mark.parametrize('name, factor', [
    (Y, 1),  # its own column, and not that of the total, whose name contains it
    ('total heating', 1000),  # a part of the name of one column, in any case
])
def test_the_data_are_those_of_the_column_with_that_name(name, factor):
    def values(city, mode, day):
        row = _values(city, mode, day)
        return {**row, TOTAL: 1000 * row[Y]}

    table = _table(values=values)

    assert _points(_scatter(table, y=name).axes[0]) == [[day, factor * day] for day in range(4)]
    assert _time(table, y=name).axes[0].lines[0].get_ydata().tolist() == [factor * day for day in range(4)]
    figure = _baseline(table, y=name)
    assert _points(figure.axes[0]) == [[factor * day, factor * (day + 1)] for day in range(4)]
    assert table.max_value == factor * 14


@pytest.mark.parametrize('draw', [_scatter, _baseline, _time])
def test_a_name_that_the_table_does_not_have_is_an_error(draw):
    """The time plot was drawn without its data."""
    with pytest.raises(ValueError, match=r"has no columns with these names.*\['Heatin Energy'\]"):
        draw(_table(), y='Heatin Energy')


# The rows without a value --------------------------------------------------------------------------------------------

def _without_the_third_day(city, mode, day):
    return {**_values(city, mode, day), **({Y: np.nan} if day == 2 else {})}


def test_the_rows_without_a_value_are_not_drawn_as_zeros():
    table = _table(values=_without_the_third_day)
    before = table.df.copy()

    figure = _scatter(table, best_fit_deg_y_main_axis=[['Energy', [1]]])

    assert _points(figure.axes[0]) == [[0, 0], [1, 1], [3, 3]]
    # The fit is that of the points drawn, y = x (with the zero, it was not)
    assert _line(figure.axes[0].lines[0]) == [[0, 0], [1, 1], [3, 3]]
    # The table of the user keeps its missing values: they were 0 from then on
    pd.testing.assert_frame_equal(table.df, before)


def test_the_best_fit_with_a_baseline_and_rows_without_a_value():
    """It stopped with 'Input X contains NaN'."""
    figure = _baseline(_table(values=_without_the_third_day), best_fit_deg=[1])

    assert _points(figure.axes[0]) == [[0, 1], [1, 2], [3, 4]]
    # After the five lines of the values that are the same, the double...
    assert _line(figure.axes[0].lines[5]) == [[0, 1], [1, 2], [3, 4]]


def test_the_best_fit_of_an_output_without_values_is_not_drawn():
    table = _table(values=lambda city, mode, day: {**_values(city, mode, day), **({Y: np.nan} if city == 0 else {})})

    figure = _scatter(table, best_fit_deg_y_main_axis=[['Energy', [1]]])

    assert [len(ax.lines) for ax in figure.axes] == [0, 1, 0, 1]


def test_the_scatter_plot_of_a_table_in_a_custom_order():
    """The zeros could not be put in the categories of custom_order: TypeError."""
    table = _table(values=_without_the_third_day)
    table.df['EPW'] = pd.Categorical(table.df['EPW'], ['Seville', 'Oslo'], ordered=True)

    assert _points(_scatter(table).axes[0]) == [[0, 0], [1, 1], [3, 3]]


# The best fit lines --------------------------------------------------------------------------------------------------

def _curve(city, mode, day):
    """Points of y = x^2 that are not from left to right."""
    x = (3., 0., 2., 1., 4.)[day]
    return {X: x, Y: x ** 2, Z: (1 + mode) * x}


def test_the_curves_go_from_left_to_right():
    """They were drawn in the order of the rows: a scribble."""
    table = _table(('Oslo',), days=5, values=_curve)

    figure = _scatter(table, best_fit_deg_y_main_axis=[['Energy', [2]]],
                      data_on_y_sec_axis=[['Energy', [Y]]], colorlist_y_sec_axis=[['Energy', ['g']]],
                      best_fit_deg_y_sec_axis=[['Energy', [2]]])
    main, secondary = figure.axes[0], figure.axes[2]
    assert _line(main.lines[0]) == _line(secondary.lines[0]) == [[x, x ** 2] for x in range(5)]

    figure = _baseline(table, y=Z, best_fit_deg=[2])
    assert _line(figure.axes[0].lines[5]) == [[x, 2 * x] for x in range(5)]


def test_the_degrees_given_are_not_changed():
    """True and False were replaced with 1 and 0 in the lists of the user."""
    main, secondary, baseline = [['Energy', [True]]], [['Energy', [False]]], [True]
    given = copy.deepcopy((main, secondary, baseline))

    _scatter(_table(), best_fit_deg_y_main_axis=main, best_fit_deg_y_sec_axis=secondary,
             data_on_y_sec_axis=[['Energy', [Z]]], colorlist_y_sec_axis=[['Energy', ['g']]])
    _baseline(_table(), best_fit_deg=baseline)

    assert repr((main, secondary, baseline)) == repr(given)


# The axes ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('lowest, limits, ends', [
    (0, (0, 4), [[0, 0], [4, 4]]),
    (-3, (-3, 1), [[-3, -3], [1, 1]]),  # the limits were 0 and 1: only the last point could be seen
    (-9, (-9, 0), [[-9, -9], [0, 0]]),  # all of them below 0: the axes were upside down
])
def test_the_limits_of_the_plot_with_a_baseline_have_all_its_points(lowest, limits, ends):
    figure = _baseline(_table(('Oslo',), values=lambda city, mode, day: {Y: float(lowest + day + mode)}))
    ax = figure.axes[0]

    assert _points(ax) == [[lowest + day, lowest + day + 1] for day in range(4)]
    assert (ax.get_xlim(), ax.get_ylim()) == (limits, limits)
    # The line of the values that are the same goes from one corner to the other
    same = next(child for child in ax.get_children() if isinstance(child, matplotlib.lines.Line2D))
    assert _line(same) == ends


@pytest.mark.parametrize('draw', [_scatter, _time])
@pytest.mark.parametrize('names', [['S1'], ['S1', 'S2']])
def test_the_secondary_axes_have_their_ticks(draw, names):
    """With two secondary axes and several columns, none of the secondary axes had ticks: the figure did not say the
    values of their data. They are in the last column of subplots."""
    outputs = {'S1': [Z], 'S2': [Y]}
    figure = draw(_table(), data_on_y_sec_axis=[[name, outputs[name]] for name in names],
                  colorlist_y_sec_axis=[[name, ['g']] for name in names], figsize=3)
    figure.canvas.draw()

    labels = [[tick.label2.get_text() for tick in ax.yaxis.get_major_ticks() if tick.label2.get_visible()]
              for ax in figure.axes[4:]]
    of_the_last_column = [labels[n] for n in range(len(labels)) if (n // len(names)) % 2 == 1]
    assert len(of_the_last_column) == 2 * len(names) and all(len(texts) > 2 for texts in of_the_last_column)
    if len(names) == 2:
        assert all(texts == [] for n, texts in enumerate(labels) if (n // 2) % 2 == 0)


def _dates_of(figure) -> list:
    """The texts of the dates that can be read in the last of two rows of subplots, with the dates of their ticks."""
    figure.canvas.draw()
    ax = figure.axes[1]
    low, high = ax.get_xlim()
    return [(tick.label1.get_text(), mdates.num2date(tick.get_loc()).strftime('%d/%m %H:%M'))
            for tick in ax.xaxis.get_major_ticks() if low <= tick.get_loc() <= high]


@pytest.mark.parametrize('month, days, secondary, expected', [
    ('07', range(10, 14), False, ['10/07', '11/07', '12/07', '13/07']),  # there were no ticks at all
    ('07', range(10, 14), True, ['10/07', '11/07', '12/07', '13/07']),
    ('07', range(10, 12), False, ['10/07 00:00', '11/07 00:00']),
])
def test_the_time_plot_of_some_days_has_dates(month, days, secondary, expected):
    table = _table(('Oslo',), days=len(days), values=lambda city, mode, day: {
        **_values(city, mode, day), 'Month': month, 'Day': f'{days[day]}'})
    kwargs = dict(data_on_y_sec_axis=[['S1', [Z]]], colorlist_y_sec_axis=[['S1', ['g']]]) if secondary else {}

    dates = _dates_of(_time(table, figsize=3, **kwargs))

    texts = [text for text, _ in dates]
    assert [text for text in texts if text in expected] == expected
    # Each text is the date of its tick, and none is twice
    assert all(day.startswith(text) for text, day in dates) and len(set(texts)) == len(texts)


@pytest.mark.parametrize('secondary', [False, True])
def test_the_time_plot_of_some_months_has_the_first_day_of_each_one(secondary):
    """As before, with and without a secondary axis: only the periods with less than two of them have other ticks."""
    days = pd.date_range('1900-02-10', '1900-05-20')
    table = _table(('Oslo',), days=len(days), values=lambda city, mode, day: {
        **_values(city, mode, day), 'Month': f'{days[day]:%m}', 'Day': f'{days[day]:%d}'})
    kwargs = dict(data_on_y_sec_axis=[['S1', [Z]]], colorlist_y_sec_axis=[['S1', ['g']]]) if secondary else {}

    assert _dates_of(_time(table, figsize=3, **kwargs)) == [
        ('01/03', '01/03 00:00'), ('01/04', '01/04 00:00'), ('01/05', '01/05 00:00')]
