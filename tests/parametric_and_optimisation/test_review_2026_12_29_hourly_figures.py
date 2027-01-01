"""The hourly figures show the data: small tables whose answer is known, read back from the artists of each figure.

Review of 2026-12-29 of accim.parametric_and_optimisation.hourly_plotting; nothing is simulated.
"""
import warnings

import matplotlib
import numpy as np
import pandas as pd
import pytest

matplotlib.use('Agg')

import matplotlib.dates as mdates
from matplotlib.cbook import is_math_text
from matplotlib.colors import to_hex
from matplotlib.text import Text

from accim.parametric_and_optimisation import hourly_plotting
from accim.parametric_and_optimisation.hourly_plotting import _colours, _match_label, _match_rows, _ordered
from accim.parametric_and_optimisation.plotting import PlottingMixin

T = 'ZONE:Zone Operative Temperature [C](Hourly)'
RM = 'PEOPLE:Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air Temperature [C](Hourly)'
E = 'Electricity:HVAC [J](Hourly)'
KWH = 3.6e6


class _Session(PlottingMixin):
    def __init__(self, area=100.0):
        self.outputs_param_simulation = self.outputs_param_simulation_hourly = None
        self.outputs_optimisation = self.outputs_optimisation_hourly = None
        self.building_floor_area = area


def _table(cases, values, n=8760, start='2023-01-01 01:00', freq='h'):
    """Long hourly table: ``values(case, times)`` gives the columns of each case; the times are those of the ends."""
    times = pd.date_range(start, periods=n, freq=freq)
    frames = []
    for case in cases:
        frame = pd.DataFrame({**{name: [value] * n for name, value in case.items()}, 'hour': np.arange(1, n + 1),
                              'datetime': times})
        for name, column in values(case, times).items():
            frame[name] = column
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


@pytest.fixture()
def out(tmp_path):
    return {'out_dir': str(tmp_path), 'filename': 'figure.png', 'dpi': 40}


def _legend(ax_or_fig):
    legend = ax_or_fig.legends[0] if hasattr(ax_or_fig, 'legends') and ax_or_fig.legends else ax_or_fig.get_legend()
    return [text.get_text() for text in legend.get_texts()]


# ------------------------------------------------------------------------------------ labels and colours

def test_a_name_that_contains_another_one_has_its_own_label():
    labels = {'Seville': 'Present', 'Seville_2050': '2050', 'Seville_2050_85': '2050 (8.5)'}
    assert _match_label('D:/x/Seville.epw', labels) == 'Present'
    assert _match_label('Seville_2050.epw', labels) == '2050'
    assert _match_label('Seville_2050_85.epw', labels) == '2050 (8.5)'
    assert _match_label(('AC', 'Seville_2050'), {('AC', 'Seville'): 'a', ('AC', 'Seville_2050'): 'b'}) == 'b'
    # Of two keys that are not a part of each other, the first one, as always
    assert _match_label('City_Present.epw', {'City': 'c', 'Present': 'p'}) == 'c'


def test_the_area_and_the_running_mean_are_those_of_the_building_and_the_weather_file():
    data = _table([{'idf': 'Office.idf', 'epw': 'Seville.epw'}, {'idf': 'Small_Office.idf', 'epw': 'Seville_2050.epw'}],
                  lambda case, t: {T: 25.0, E: KWH}, n=48)
    running_mean = {'Seville': np.full(48, 10.0), 'Seville_2050': np.full(48, 20.0)}
    indicators = _Session({'Office': 1000.0, 'Small_Office': 100.0}).compute_hourly_indicators(
        df=data, running_mean=running_mean, verbose=False)
    assert indicators['E_HVAC'].tolist() == pytest.approx([48 / 1000, 48 / 100])
    # Category II: 18.1-25.1 °C with a running mean of 10 °C and 21.4-28.4 °C with 20 °C; category I, 24.1 and 27.4 °C
    assert indicators['share_above_I'].tolist() == [1.0, 0.0]


def test_every_case_has_its_own_colour():
    names = [f'case {k}' for k in range(120)]
    colours = _colours(names)
    assert len({to_hex(c) for c in colours.values()}) == 120
    assert [colours[n] for n in names[:8]] == list(hourly_plotting.OKABE_ITO)
    # A colour given for one name is not that of another one, and the keys may be the values of the column
    given = _colours(['a', 'b', 'c'], {'a': hourly_plotting.OKABE_ITO[1]})
    assert len({to_hex(c) for c in given.values()}) == 3 and given['a'] == hourly_plotting.OKABE_ITO[1]
    assert _colours(['0', '1'], {0: 'red', 1: 'blue'}) == {'0': 'red', '1': 'blue'}


# ------------------------------------------------------------------------------------ the orders

ORDERS = [('plot_hourly_heatmaps', {'variables': {'T': T}}, 'case'),
          ('plot_hourly_period', {'variables': {'T': T}, 'start': 1, 'days': 2}, 'case'),
          ('plot_hourly_period', {'variables': {'T': T}, 'start': 1, 'days': 2}, 'col'),
          ('plot_hourly_binned_response', {'x': RM, 'y': E}, 'hue'),
          ('plot_hourly_binned_response', {'x': RM, 'y': E}, 'col'),
          ('plot_load_duration_curves', {}, 'panel'),
          ('plot_load_duration_curves', {}, 'hue'),
          ('plot_adaptive_comfort_chart', {}, 'row'),
          ('plot_adaptive_comfort_chart', {}, 'col'),
          ('plot_hourly_scatter_matrix', {'variables': {'T': T, 'rm': RM}}, 'hue'),
          ('plot_monthly_distributions', {}, 'panel'),
          ('plot_monthly_distributions', {}, 'compare'),
          ('plot_results_scatter_matrix', {'columns': ['x', 'y']}, 'hue'),
          ('plot_comfort_screening', {'x': 'x', 'y': 'y', 'color': None}, 'row'),
          ('plot_comfort_screening', {'x': 'x', 'y': 'y', 'color': None}, 'col')]


def _of_kinds(method, kinds):
    """The table that a figure needs, with the values of a column 'kind'."""
    if method in ('plot_results_scatter_matrix', 'plot_comfort_screening'):
        return pd.DataFrame({'x': np.arange(6.0), 'y': np.arange(6.0) + 2, 'kind': list(kinds) * 2, 'epw': 'X'})
    return _table([{'kind': kind, 'epw': 'X'} for kind in kinds],
                  lambda case, t: {T: 20.0 + np.arange(48) % 24, RM: 15.0 + np.arange(48) % 9, E: KWH * (t.hour + 1)},
                  n=48)


@pytest.mark.parametrize('method, given, group', ORDERS, ids=[f'{method}-{group}' for method, _, group in ORDERS])
def test_a_misspelt_name_in_an_order_is_told(method, given, group, out):
    """Its group was left out of the figure without a message."""
    data = _of_kinds(method, 'abc')
    given = {**given, 'compare_by' if group == 'compare' else group: 'kind'}
    draw = getattr(_Session(), method)

    with pytest.warns(UserWarning) as caught:
        draw(df=data, **given, **{f'{group}_order': ['c', 'A', 'b']}, **out)
    assert [str(w.message) for w in caught if 'names that' in str(w.message)] == [
        f"{method}: {group}_order has names that the data do not have: ['A']. The figure is drawn without ['a'], which "
        f'the order does not have.']
    # An order without a misspelt name leaves out the others, as before, and one without any of the groups is an error
    with warnings.catch_warnings():
        warnings.filterwarnings('error', message='.*names that')
        draw(df=data, **given, **{f'{group}_order': ['c', 'b']}, **out)
    with pytest.raises(ValueError, match=rf"{method}: {group}_order=\['A'\] has none of the groups of the data: \['a'"):
        draw(df=data, **given, **{f'{group}_order': ['A']}, **out)


def test_the_names_of_an_order_are_the_labels_or_the_values_of_the_groups():
    labels = {'meets': 'Meets', 'warm': 'Too warm', 'cool': 'Too cool'}
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        # An outcome that no evaluation has is not a misspelt name: it has a label, and nothing is left out
        assert _ordered(['Meets', 'Too warm'], list(labels.values()), labels, 'hue_order') == ['Meets', 'Too warm']
        assert _ordered(['Meets', 'Too warm'], ['warm', 'meets'], labels, 'hue_order') == ['Too warm', 'Meets']
        # The numbers whatever their type, and the paths by the names of their files
        assert _ordered(['2.0', '3.5'], [3.5, 2], None, 'row_order') == ['3.5', '2.0']
        assert _ordered(['A', 'B'], ['D:/x/B.epw', 'A.epw'], None, 'col_order') == ['B', 'A']
    # The labels do not have that key, so the group has another name than that of the order
    with pytest.warns(UserWarning, match=r"names that the data do not have: \['Too cool'\].* without \['cold'\]"):
        assert _ordered(['Meets', 'cold'], ['Meets', 'Too cool'], labels, 'hue_order') == ['Meets']


# ------------------------------------------------------------------------------------ the texts

KINDS = ['_annex', 'cost $1 and $2', 'plain']
OTHER_NAMES = [
    ('plot_results_scatter_matrix', {'columns': ['x', 'y'], 'marker_by': 'kind'}),
    ('plot_comfort_screening', {'x': 'x', 'y': 'y', 'color': None, 'marker_by': 'kind'}),
    ('plot_hourly_scatter_matrix', {'variables': [T, RM], 'weather_variables': [RM], 'weather_by': 'kind'}),
    ('plot_adaptive_comfort_chart', {'annotate_by': 'kind'}),
    ('plot_load_duration_curves', {'peak_df': pd.DataFrame({'kind': KINDS, 'x': [1, 2, 3], 'y': [1, 2, 3]}),
                                   'peak_x': 'x', 'peak_y': 'y', 'peak_hue': 'kind', 'peak_marker_by': 'kind'}),
]


@pytest.mark.parametrize('method, given', [
    *((method, {**given, 'compare_by' if group == 'compare' else group: 'kind'}) for method, given, group in ORDERS),
    *OTHER_NAMES], ids=[*(f'{method}-{group}' for method, _, group in ORDERS), *(f'{m}-other' for m, _ in OTHER_NAMES)])
def test_the_names_of_the_groups_are_written_as_they_are(method, given, out):
    """The groups whose names begin with '_' were left out of the legend, and the text between two '$' was a formula."""
    figure = getattr(_Session(), method)(df=_of_kinds(method, KINDS), **given, **out)
    texts = [text.get_text() for text in figure.findobj(Text)]
    assert [text for text in texts if is_math_text(text)] == []
    for name in ('_annex', r'cost \$1 and \$2', 'plain'):
        assert any(name in text for text in texts), name
    assert not any(text.startswith(' ') for text in texts)


@pytest.mark.parametrize('method, given', [
    ('plot_results_scatter_matrix', {'columns': ['$x$', '$y$'], 'color_by': '$z$', 'upper': 'scatter'}),
    ('plot_comfort_screening', {'x': '$x$', 'y': '$y$', 'color': '$z$', 'y_as_percent': False}),
    ('plot_load_duration_curves', {'peak_x': '$x$', 'peak_y': '$y$'})],
    ids=lambda given: given if isinstance(given, str) else '')
def test_the_names_of_the_columns_are_written_as_they_are(method, given, out):
    results = pd.DataFrame({'$x$': np.arange(6.0), '$y$': np.arange(6.0) + 2, '$z$': np.arange(6.0) + 9, 'epw': 'X'})
    results.attrs['units'] = {'$x$': 'kWh', '$z$': 'K'}
    data = _of_kinds(method, 'a') if 'peak_x' in given else results
    figure = getattr(_Session(), method)(df=data, **given, **({'peak_df': results} if 'peak_x' in given else {}), **out)
    texts = {text.get_text() for text in figure.findobj(Text)}
    assert [text for text in texts if is_math_text(text)] == []
    assert {r'\$x\$ (kWh)', r'\$y\$'} <= texts
    if 'peak_x' in given:
        assert r'(b) \$y\$ against \$x\$' in texts
    else:
        assert (r'Upper panels: \$z\$' if 'color_by' in given else r'\$z\$ (K)') in texts


def test_the_labels_that_the_user_writes_may_have_formulas(out):
    figure = _Session().plot_hourly_binned_response(
        x=RM, y=E, df=_of_kinds('', KINDS), hue='kind', hue_labels={'_annex': '$T_{a}$'}, col='kind',
        col_labels={'plain': '$x^2$'}, **out)
    assert _legend(figure.axes[0]) == ['$T_{a}$', r'cost \$1 and \$2', 'plain']
    assert [ax.get_title(loc='left') for ax in figure.axes] == ['(a) _annex', r'(b) cost \$1 and \$2', '(c) $x^2$']


@pytest.mark.parametrize('kinds, middle, x', [(KINDS, 1, 0.5), (KINDS[:2], 0, 1.04), (KINDS[:1], 0, 0.5)])
def test_the_label_of_the_monthly_distributions_is_written_once_if_it_is_wide(kinds, middle, x, out):
    """The labels of the panels ran into one another."""
    data = _of_kinds('', kinds)
    figure = _Session().plot_monthly_distributions(df=data, panel='kind', **out)
    wide = ['Zone Operative Temperature (°C)' if k == middle else '' for k in range(len(kinds))]
    assert [ax.get_xlabel() for ax in figure.axes] == wide
    label, first, last = figure.axes[middle].xaxis.label, figure.axes[0].bbox, figure.axes[-1].bbox
    assert label.get_position()[0] == x
    figure.canvas.draw()
    extent = label.get_window_extent()
    assert (extent.x0 + extent.x1) / 2 == pytest.approx((first.x0 + last.x1) / 2, abs=1)
    figure = _Session().plot_monthly_distributions(df=data, panel='kind', xlabel='Top (°C)', **out)
    assert [ax.get_xlabel() for ax in figure.axes] == ['Top (°C)'] * len(kinds)


# ------------------------------------------------------------------------------------ the dates

def test_the_months_are_those_of_each_simulation(out):
    """Hours 9 to 18 of the day only, and a simulation of July beside one of January: the value is the month."""
    def values(case, t):
        return {T: (t - pd.Timedelta(hours=1)).month.astype(float)}

    year = _table([{'epw': 'A'}], values)
    working_hours = year[year['datetime'].dt.hour.between(9, 18)]
    figure = _Session().plot_monthly_distributions('Operative', df=working_hours, **out)
    assert figure.summary.set_index('month')['median'].to_dict() == {m: float(m) for m in range(1, 13)}

    both = pd.concat([_table([{'epw': 'A'}], values, n=31 * 24),
                      _table([{'epw': 'B'}], values, n=31 * 24, start='2023-07-01 01:00')], ignore_index=True)
    figure = _Session().plot_monthly_distributions('Operative', df=both, **out)
    assert figure.summary[['compare', 'month', 'median']].values.tolist() == [['A', 1, 1.0], ['B', 7, 7.0]]


def test_a_heat_map_has_each_value_at_its_day_and_hour(out):
    def values(case, t):
        start = t - pd.Timedelta(hours=1)
        return {T: start.dayofyear + start.hour / 100}

    whole = _table([{'case': 'whole'}], values, n=72)
    part = whole[whole['datetime'].dt.hour.between(9, 18)].assign(case='hours 9 to 18')
    both = pd.concat([whole, part], ignore_index=True)
    figure = _Session().plot_hourly_heatmaps({'T': T}, df=both, case='case', **out)
    complete, filtered = (np.ma.filled(ax.images[0].get_array().astype(float), np.nan) for ax in figure.axes[:2])
    assert complete.shape == (24, 3) and complete[13, 1] == pytest.approx(2.13)
    # The hour that ends at 9:00 is that of 8:00 to 9:00
    assert np.flatnonzero(np.isfinite(filtered[:, 0])).tolist() == list(range(8, 18))
    assert filtered[13, 1] == pytest.approx(2.13)
    # Half-hourly rows have two rows of cells per hour
    halves = _table([{'case': 'half'}], lambda case, t: {T: np.arange(96.0)}, n=96, start='2023-01-01 00:30',
                    freq='30min')
    grid = _Session().plot_hourly_heatmaps({'T': T}, df=halves, case='case', **out).axes[0].images[0].get_array()
    assert grid.shape == (48, 2) and grid[3, 1] == 51.0


def test_the_heat_maps_of_two_periods_share_the_days_of_the_axis(out):
    january = _table([{'case': 'January'}], lambda case, t: {T: 20.0}, n=48)
    march = _table([{'case': 'March'}], lambda case, t: {T: 21.0}, n=48, start='2023-03-01 01:00')
    both = pd.concat([january, march], ignore_index=True)
    figure = _Session().plot_hourly_heatmaps({'T': T}, df=both, case='case', **out)
    assert [ax.images[0].get_extent()[:2] for ax in figure.axes[:2]] == [[0.5, 2.5], [59.5, 61.5]]
    assert figure.axes[0].get_xlim() == (0.5, 61.5)


def test_a_period_is_that_date_in_every_simulation(out):
    def values(case, t):
        start = t - pd.Timedelta(hours=1)
        return {T: start.month + start.day / 100}

    january = _table([{'epw': 'A', 'case': 'year'}], values)
    july = _table([{'epw': 'A', 'case': 'July'}], values, n=31 * 24, start='2023-07-01 01:00')
    figure = _Session().plot_hourly_period({'T': T}, df=pd.concat([january, july], ignore_index=True), case='case',
                                           start='07-10', days=1, **out)
    assert [set(np.round(ax.lines[0].get_ydata(), 2)) for ax in figure.axes] == [{7.1}, {7.1}]
    # A day that only one of them has: the other panel is empty, not that of another date
    figure = _Session().plot_hourly_period({'T': T}, df=pd.concat([january, july], ignore_index=True), case='case',
                                           start='01-10', days=1, **out)
    year_panel, july_panel = (ax.lines[0].get_ydata() for ax in figure.axes)
    assert set(np.round(year_panel, 2)) == {1.1} and np.isnan(july_panel).all()


@pytest.mark.parametrize('n_of_year', [8760, 8784])
def test_a_series_of_a_year_is_attached_by_date(n_of_year):
    year = pd.date_range('2023-01-01' if n_of_year == 8760 else '2024-01-01', periods=n_of_year, freq='h')
    by_date = np.asarray(year.month * 100.0 + year.day + year.hour / 100)
    july = _table([{'epw': 'Seville.epw'}], lambda case, t: {T: 20.0}, n=48, start='2023-07-01 01:00')
    attached = _Session().attach_hourly_series_by_epw('rm', {'Seville': by_date}, df=july)['rm']
    assert attached.iloc[[0, 23, 47]].tolist() == [701.0, 701.23, 702.23]
    # With a value for each hour of the simulation, those
    own = _Session().attach_hourly_series_by_epw('rm', {'Seville': np.arange(48.0)}, df=july)['rm']
    assert own.tolist() == list(range(48))
    with pytest.raises(ValueError, match='24 values and the simulation 48 hours'):
        _Session().attach_hourly_series_by_epw('rm', {'Seville': np.arange(24.0)}, df=july)


def test_a_series_of_a_year_in_a_leap_year_is_not_moved_by_a_day():
    year = pd.date_range('2023-01-01', periods=8760, freq='h')
    leap = _table([{'epw': 'A'}], lambda case, t: {T: 20.0}, n=8784, start='2024-01-01 01:00')
    attached = _Session().attach_hourly_series_by_epw('rm', {'A': year.month * 100.0 + year.day}, df=leap)
    start = attached['datetime'] - pd.Timedelta(hours=1)
    leap_day = (start.dt.month == 2) & (start.dt.day == 29)
    assert attached.loc[leap_day, 'rm'].isna().all() and leap_day.sum() == 24
    assert (attached['rm'] == start.dt.month * 100 + start.dt.day)[~leap_day].all()


# ------------------------------------------------------------------------------------ energy per m² and units

def test_the_energy_per_m2_is_that_of_the_building_of_each_panel(out):
    data = _table([{'idf': 'big', 'epw': 'A'}, {'idf': 'small', 'epw': 'A'}], lambda case, t: {E: KWH, T: 20.0}, n=8760)
    session = _Session({'big': 1000.0, 'small': 100.0})
    figure = session.plot_hourly_heatmaps({'E': E}, df=data, case='idf', **out)
    assert figure.summary['text'].tolist() == ['8.8 kWh/m² per year', '87.6 kWh/m² per year']
    figure = session.plot_hourly_period({'T': T}, df=data, case='idf', start='01-10', days=2, energy_variable=E, **out)
    assert figure.summary['energy_per_m2'].tolist() == pytest.approx([0.048, 0.48])
    assert [ax.get_title(loc='left').split(': ')[1] for ax in figure.axes[::2]] == ['0.05 kWh/m² in the period',
                                                                                    '0.48 kWh/m² in the period']


def test_the_heat_maps_per_m2_and_of_a_part_of_the_year(out):
    data = _table([{'epw': 'A'}], lambda case, t: {E: 2 * KWH}, n=31 * 24, start='2023-07-01 01:00')
    figure = _Session().plot_hourly_heatmaps({'E': E}, df=data, normalize_per_m2=True, **out)
    assert figure.axes[0].images[0].get_array().max() == pytest.approx(0.02)
    assert figure.axes[1].get_xlabel() == 'Electricity:HVAC (kWh/m²)'
    assert figure.summary['text'].tolist() == ['14.9 kWh/m² in the period']
    assert _Session().plot_hourly_heatmaps({'E': E}, df=data, **out).axes[0].images[0].get_array().max() == 2.0


def test_the_energy_indicators_are_in_their_units():
    """1 kW during the whole year on 100 m²: 8760 kWh, 87.6 kWh/m², as energy, as power and already per m²."""
    def of(column, value, **kwargs):
        data = _table([{'epw': 'A'}, {'epw': 'B'}], lambda case, t: {T: 20.0, column: value})
        ind = _Session().compute_hourly_indicators(df=data, energy={'e': column}, running_mean=None, verbose=False,
                                                   **kwargs)
        names = ('e', 'e_peak')
        return [round(ind[name].iloc[0], 6) for name in names], [ind.attrs['units'][name] for name in names]

    for column, value in ((E, KWH), ('COIL:Cooling Coil Total Cooling Rate [W](Hourly)', 1000.0)):
        assert of(column, value) == ([87.6, 1.0], ['kWh/m²', 'kWh'])
        assert of(column, value, normalize_per_m2=False) == ([8760.0, 1.0], ['kWh', 'kWh'])
    assert of('Electricity:HVAC_kWh/m2', 0.01) == ([87.6, 0.01], ['kWh/m²', 'kWh/m²'])


def test_the_indicators_of_the_files_are_those_of_the_hours_of_the_run_period(tmp_path):
    """Each row of a file was an hour from 1 January, also those of the design days, in the order of the dates: the
    values of a design day were part of the totals, and January was before December."""
    hours = pd.date_range('2023-12-30 00:30', periods=96, freq='h').append(
        pd.date_range('2023-07-15 00:30', periods=24, freq='h'))
    file = pd.DataFrame({'Date/Time': [f' {hour:%m/%d}  {hour.hour + 1:02d}:00:00' for hour in hours],
                         T: [*np.linspace(15, 25, 96), *[40.0] * 24], RM: [*np.linspace(12, 8, 96), *[29.0] * 24],
                         E: [*np.arange(96) * KWH, *[1000 * KWH] * 24]}).sort_values('Date/Time')
    file.to_csv(tmp_path / 'eplusout.csv', index=False)
    (tmp_path / 'eplusout.eio').write_text(
        ' Environment,SEVILLE SUMMER,SizingPeriod:DesignDay,07/15,07/15,SummerDesignDay,1\n'
        ' Environment,A WINTER,WeatherFileRunPeriod,12/30/2023,01/02/2024,Saturday,4,Use RunPeriod Specified Day\n')
    session = _Session()
    session.outputs_param_simulation = pd.DataFrame({'epw': ['Seville.epw'], 'output_dir': [str(tmp_path)]})
    table = _table([{'epw': 'Seville.epw'}], lambda case, times: {column: file.loc[range(96), column].to_numpy()
                                                                  for column in (T, RM, E)}, 96, '2023-12-30 01:00')
    for occupied in (None, lambda calendar: calendar['month'] == 12):
        arguments = dict(occupied=occupied, temperature_thresholds=[24], verbose=False)
        indicators = session.compute_hourly_indicators(**arguments).drop(columns='output_dir')
        expected = session.compute_hourly_indicators(df=table, **arguments)
        pd.testing.assert_frame_equal(indicators, expected, check_exact=False)
        assert indicators['n_hours'].tolist() == [96 if occupied is None else 48]
    # The numbers of the file are read from its text, and before pandas 3 (the pandas of Python 3.9) the reader of CSV
    # files gives some of them with another last digit (11.957894736842103 for 11.957894736842105): the same hours in
    # the same order, to 12 digits (an exact comparison failed in the job of Python 3.9 of the workflow of GitHub)
    series = session.get_hourly_series_by_epw(RM, df_source='parametric')['Seville']
    np.testing.assert_allclose(np.asarray(series, dtype=float), table[RM].to_numpy(dtype=float), rtol=1e-12, atol=0)


def test_the_indicators_of_a_file_with_the_outputs_of_each_timestep(tmp_path):
    """Each of its rows was an hour: 48 hours in a day, with a peak of half the energy of an hour."""
    (temperature, energy) = (name.replace('Hourly', 'TimeStep') for name in (T, E))
    pd.DataFrame({'Date/Time': [f' 07/01  {half // 2:02d}:{half % 2 * 30:02d}:00' for half in range(1, 49)],
                  temperature: [20.0, 30.0] * 24, energy: KWH / 2, 'FAN:Fan Speed [W](Each Call)': 1.0,
                  }).to_csv(tmp_path / 'eplusout.csv', index=False)
    session = _Session()
    session.outputs_param_simulation = pd.DataFrame({'epw': ['Seville.epw'], 'output_dir': [str(tmp_path)]})
    with pytest.warns(UserWarning, match='outputs of each timestep'):
        indicators = session.compute_hourly_indicators(energy={'E': 'Electricity:HVAC'}, cooling_rate='Fan Speed',
                                                       running_mean=None, normalize_per_m2=False, verbose=False)
    names = ['n_hours', 'T_mean', 'T_max', 'E', 'E_peak']
    assert indicators[names].iloc[0].tolist() == pytest.approx([24, 25, 25, 24, 1])
    # (the outputs of each call of EnergyPlus have no hours)
    assert 'hours_cooling' not in indicators


@pytest.mark.parametrize('first, days', [('2023-01-01', 365), ('2022-07-01', 365), ('2023-12-28', 7)])
def test_the_running_mean_of_the_weather_file_is_that_of_the_date_of_each_hour(tmp_path, first, days):
    """It was that of 1 January for the first hour of the simulation: a run period from July to June, whose hours are
    also those of a whole year, had the band of January in July without a message, and another one an error."""
    year = pd.date_range('2023-01-01', periods=8760, freq='h')
    outdoor = 18 - 10 * np.cos(2 * np.pi * (year.day_of_year - 15) / 365)
    epw = tmp_path / 'Seville.epw'
    epw.write_text('\n'.join(['a header'] * 8 + [f'2023,1,1,1,0,?,{value}' for value in outdoor]), encoding='utf-8')
    hours = pd.date_range(f'{first} 00:30', periods=24 * days, freq='h')
    running_mean = pd.Series(hourly_plotting.running_mean_outdoor_temperature(outdoor), year.strftime('%m/%d %H'))
    # The temperature of the middle of the band of each date (0.33 Trm + 18.8), which no hour leaves
    comfort = 0.33 * running_mean[hours.strftime('%m/%d %H')].clip(10, 30).to_numpy() + 18.8
    file = pd.DataFrame({'Date/Time': [f' {hour:%m/%d}  {hour.hour + 1:02d}:00:00' for hour in hours], T: comfort})
    file.sort_values('Date/Time').to_csv(tmp_path / 'eplusout.csv', index=False)
    (tmp_path / 'eplusout.eio').write_text(
        f' Environment,A RUN PERIOD,WeatherFileRunPeriod,{hours[0]:%m/%d/%Y},{hours[-1]:%m/%d/%Y},Friday,{days},None\n')
    session = _Session()
    session.outputs_param_simulation = pd.DataFrame({'epw': [str(epw)], 'output_dir': [str(tmp_path)]})
    table = _table([{'epw': str(epw)}], lambda case, times: {T: comfort}, len(hours), f'{first} 01:00')
    for df in (None, table):
        indicators = session.compute_hourly_indicators(df=df, energy={}, verbose=False)
        assert indicators[['n_hours', 'share_outside_I']].iloc[0].tolist() == [len(hours), 0]


def test_the_hourly_table_of_one_simulation_is_an_hourly_table():
    data = _table([{'epw': 'Seville.epw'}], lambda case, t: {T: 20.0, E: KWH}, n=48)
    assert len(_Session().compute_hourly_indicators(df=data, running_mean=None, verbose=False)) == 1
    assert _Session().get_hourly_series_by_epw('Operative', df=data)['Seville'].tolist() == [20.0] * 48


# ------------------------------------------------------------------------------------ the figure of a period

def _two_columns(case, t):
    start = t - pd.Timedelta(hours=1)
    factor = 1.0 if case['epw'] == 'A' else 20.0
    window = np.isin(start.hour, [14, 15, 16]) if case['epw'] == 'A' else start.hour == 23
    return {T: np.full(len(t), 20.0 if case['epw'] == 'A' else 40.0) + start.hour / 10, E: factor * KWH,
            'WIN:Opening [](Hourly)': window.astype(float)}


def test_the_panels_of_a_row_of_the_period_have_the_same_scale(out):
    data = _table([{'epw': 'A'}, {'epw': 'B'}], _two_columns, n=96)
    figure = _Session().plot_hourly_period({'T': T}, df=data, start='01-02', days=1, energy_variable=E, **out)
    upper_a, lower_a, upper_b, lower_b = figure.axes
    assert upper_a.get_ylim() == upper_b.get_ylim() and lower_a.get_ylim() == lower_b.get_ylim()
    assert upper_a.get_ylim()[1] > 42 and lower_a.get_ylim()[1] >= 20
    # The first panel keeps its tick labels, and the second one has none
    figure.canvas.draw()
    assert any(label.get_visible() and label.get_text() for label in upper_a.get_yticklabels())
    assert not any(tick.label1.get_visible() for tick in upper_b.yaxis.get_major_ticks())


def test_the_shaded_hours_and_the_energy_last_a_whole_hour(out):
    data = _table([{'epw': 'A'}, {'epw': 'B'}], _two_columns, n=96)
    figure = _Session().plot_hourly_period({'T': T}, df=data, start='01-02', days=1, energy_variable=E,
                                           shade=('Opening', 'open'), **out)
    upper_a, lower_a, upper_b, lower_b = figure.axes

    def hours(collection):
        x = np.concatenate([path.vertices[:, 0] for path in collection.get_paths()])
        return [mdates.num2date(v).strftime('%d %H:%M') for v in (x.min(), x.max())]

    assert hours(upper_a.collections[0]) == ['02 14:00', '02 17:00']
    assert hours(upper_b.collections[0]) == ['02 23:00', '03 00:00']
    assert hours(lower_a.collections[0]) == ['02 00:00', '03 00:00']
    assert figure.summary['shaded_hours'].tolist() == [3, 1]


def test_the_colours_the_axis_and_the_panels_of_the_period(out):
    data = _table([{'epw': 'A', 'case': 1}, {'epw': 'B', 'case': 1}, {'epw': 'A', 'case': 2}], _two_columns, n=48)
    figure = _Session().plot_hourly_period({'Operative': T, 'Energy': E}, df=data, case='case', start='01-01', days=1,
                                           colors={T: 'red', 'Energy': 'blue'}, linestyles={T: '--'}, **out)
    first, _, _, empty = figure.axes
    assert [to_hex(line.get_color()) for line in first.lines] == [to_hex('red'), to_hex('blue')]
    assert first.lines[0].get_linestyle() == '--'
    assert first.get_ylabel() == '°C, kWh'
    # The case without a simulation in that weather file is an empty panel
    assert all(np.isnan(line.get_ydata()).all() for line in empty.lines)
    only_energy = _Session().plot_hourly_period([E], df=data, case='case', start='01-01', days=1, **out)
    assert only_energy.axes[0].get_ylabel() == 'Electricity:HVAC (kWh)'
    assert _Session().plot_hourly_period([T], df=data, case='case', start='01-01', days=1,
                                         **out).axes[0].get_ylabel() == 'Temperature (°C)'


def test_the_period_with_most_energy_with_a_missing_hour(out):
    energy = np.ones(96)
    energy[24:48] = 5.0
    energy[60] = np.nan
    data = _table([{'epw': 'A'}], lambda case, t: {T: 20.0, E: energy * KWH}, n=96)
    figure = _Session().plot_hourly_period({'T': T}, df=data, days=1, energy_variable=E,
                                           select={'method': 'max', 'variable': E}, **out)
    assert figure.summary['start'].tolist() == ['01-02'] and figure.summary['energy'].tolist() == [120.0]


# ------------------------------------------------------------------------------------ binned values and curves

def test_the_hours_at_the_lowest_edge_of_the_bins_count(out):
    data = _table([{'epw': 'A'}], lambda case, t: {'Radiation [W/m2](Hourly)': np.where(np.arange(240) % 2, 0.0, 75.0),
                                                   E: np.where(np.arange(240) % 2, 1.0, 3.0) * KWH}, n=240)
    figure = _Session().plot_hourly_binned_response('Radiation', E, df=data, bins=[0, 50, 100], **out)
    bins = figure.summary['bins'].iloc[0]
    assert bins[['mid', 'n', 'stat']].values.tolist() == [[25.0, 120.0, 1.0], [75.0, 120.0, 3.0]]


def test_the_legend_has_the_groups_that_the_first_panel_does_not_have(out):
    data = _table([{'epw': 'A', 'mode': 'x'}, {'epw': 'B', 'mode': 'x'}, {'epw': 'B', 'mode': 'y'}],
                  lambda case, t: {T: 20.0 + np.arange(480) % 5, E: KWH}, n=480)
    figure = _Session().plot_hourly_binned_response('Operative', E, df=data, hue='mode', col='epw', **out)
    assert _legend(figure.axes[0]) == ['x', 'y']
    figure = _Session().plot_load_duration_curves(E, df=data, panel='epw', hue='mode', **out)
    assert _legend(figure.axes[0]) == ['x', 'y']


def test_the_load_duration_curve_with_missing_hours(out):
    energy = np.arange(48.0)
    energy[5] = np.nan
    data = _table([{'epw': 'A'}], lambda case, t: {E: energy * KWH}, n=48)
    figure = _Session().plot_load_duration_curves(E, df=data, hours_in_thousands=False, **out)
    curve = figure.axes[0].lines[0].get_ydata()
    assert curve[0] == 47 and len(curve) == 47 and figure.summary['peak'].tolist() == [47.0]
    assert figure.get_supxlabel() == 'Hours, sorted'


def test_the_colours_of_the_peaks_are_those_of_their_legend(out):
    data = _table([{'epw': 'Present'}, {'epw': '2050'}], lambda case, t: {E: KWH}, n=48)
    peaks = pd.DataFrame({'epw': ['Present', '2080', '2050', '2100'], 'E_HVAC': [1.0, 2.0, 3.0, 4.0],
                          'E_HVAC_peak': [1.0, 2.0, 3.0, 4.0]})
    figure = _Session().plot_load_duration_curves(E, df=data, peak_df=peaks, **out)
    curves, points = figure.axes[0], figure.axes[-1]
    colours = [to_hex(collection.get_facecolor()[0]) for collection in points.collections]
    assert len(set(colours)) == 4
    assert [colours[0], colours[2]] == [to_hex(line.get_color()) for line in curves.lines]
    assert colours == [to_hex(handle.get_color()) for handle in points.get_legend().legend_handles]


# ------------------------------------------------------------------------------------ the comfort chart

def _comfort_table():
    def values(case, t):
        return {RM: 20.0, T: 24.0 + case['mode'], 'CLOTHING [](Hourly)': 0.5 * (case['mode'] - 1)}

    return _table([{'epw': 'A', 'mode': 1}, {'epw': 'B', 'mode': 1}, {'epw': 'B', 'mode': 2}], values, n=48)


def test_the_comfort_chart_with_a_panel_without_data_and_repeated_row_labels(out):
    data = _comfort_table()
    figure = _Session().plot_adaptive_comfort_chart(df=data, row='mode', row_order=[2, 1], hue='mode', **out)
    assert _legend(figure) == ['EN16798-1 Cat. II limits', '1', '2']
    empty = figure.axes[0]
    assert not empty.texts and sum(len(c.get_offsets()) for c in empty.collections) == 0
    # Rows whose labels repeat, as after joining two tables: only those of the filter are drawn
    joined = pd.concat([_comfort_table().iloc[:48], _comfort_table().iloc[48:96].reset_index(drop=True)])
    figure = _Session().plot_adaptive_comfort_chart(df=joined, scatter_filter={'include': {'epw': 'A'}}, **out)
    assert [sum(len(c.get_offsets()) for c in ax.collections) for ax in figure.axes] == [48, 0]


def test_the_values_at_the_lowest_edge_of_the_hue_bins_have_their_colour(out):
    figure = _Session().plot_adaptive_comfort_chart(df=_comfort_table(), hue='CLOTHING', hue_bins=[0, 0.25, 2],
                                                    hue_labels={0: 'summer', 1: 'winter'}, **out)
    assert _legend(figure)[1:] == ['summer', 'winter']


# ------------------------------------------------------------------------------------ the matrices

def test_the_upper_panels_of_the_weather_have_their_own_axes(out):
    data = _table([{'epw': 'A'}], lambda case, t: {'tout [C]': 10 + 10 * np.arange(8760) / 8760,
                                                   'rm [C]': 110 + 10 * np.arange(8760) / 8760})
    figure = _Session().plot_hourly_scatter_matrix({'tout': 'tout', 'rm': 'rm'}, df=data, upper='scatter', n_sample=500,
                                                   weather_variables=['tout', 'rm'], **out)
    upper = figure.axes[1]
    points = upper.collections[0].get_offsets()
    assert points[:, 0].min() >= 110 and points[:, 1].max() <= 20
    assert np.ptp(points[:, 0]) > 9  # a sample of the year, not its first hours


@pytest.mark.parametrize('colors', [None, {'w0': 'red'}])
def test_the_weather_files_of_the_matrix_have_their_own_grey(colors, out):
    data = _table([{'epw': f'w{k}'} for k in range(7)], lambda case, t: {'tout [C]': np.arange(48.0), T: 20.0}, n=48)
    figure = _Session().plot_hourly_scatter_matrix({'tout': 'tout', 'top': T}, df=data, weather_variables=['tout'],
                                                   weather_colors=colors, **out)
    colours = {to_hex(handle.get_color()) for handle in figure.legends[0].legend_handles[1:]}
    assert len(colours) == 7


def test_the_histograms_of_the_matrices_have_their_last_bin(out):
    values = np.r_[np.zeros(10), np.full(30, 10.0)]
    results = pd.DataFrame({'a': values, 'b': values})
    figure = _Session().plot_results_scatter_matrix(['a', 'b'], df=results, limits={'a': (0, 10)}, bins=5, **out)
    line = figure.axes[-2].lines[0]
    assert line.get_xdata()[-1] == 10 and line.get_ydata()[-1] == pytest.approx(0.75)


def _evaluations():
    return pd.DataFrame({'x': np.arange(12.0), 'y': np.arange(12.0) ** 2, 'kind': ['a', 'b', 'c'] * 4,
                         'method': ['s', None, 'o', np.nan] * 3}, index=[0, 1, 2, 3, 4, 5] * 2)


@pytest.mark.parametrize('color_by', [None, 'y'])
def test_the_matrix_of_results_with_repeated_labels_and_some_groups(color_by, out):
    figure = _Session().plot_results_scatter_matrix(['x', 'y'], df=_evaluations(), hue='kind', hue_order=['a', 'c'],
                                                    upper='scatter', color_by=color_by, **out)
    lower, upper = figure.axes[2], figure.axes[1]
    in_lower = sorted(x for c in lower.collections for x in c.get_offsets()[:, 0])
    in_upper = sorted(y for c in upper.collections for y in c.get_offsets()[:, 1])
    assert in_lower == in_upper == [0, 2, 3, 5, 6, 8, 9, 11]


def test_the_evaluations_without_a_value_of_the_marker_column(out):
    figure = _Session().plot_results_scatter_matrix(['x', 'y'], df=_evaluations(), marker_by='method', **out)
    assert sum(len(c.get_offsets()) for c in figure.axes[2].collections) == 12
    assert _legend(figure) == ['s: 3', 'o: 3', 'n/a: 6']


def test_four_evaluations_with_a_colour_map_have_the_colour_of_their_group(out):
    """An RGBA colour given as ``c`` for four points would be taken as their four values."""
    results = pd.DataFrame({'x': np.arange(8.0), 'y': np.arange(8.0), 'kind': ['a'] * 4 + ['b'] * 4})
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        figure = _Session().plot_results_scatter_matrix(['x', 'y'], df=results, hue='kind', palette='viridis', **out)
    first, second = figure.axes[2].collections
    assert len(first.get_facecolor()) == len(second.get_facecolor()) == 1
    assert first.get_array() is None and to_hex(first.get_facecolor()[0]) == '#440154'


# ------------------------------------------------------------------------------------ the monthly distributions

def test_the_lines_of_the_compared_cases_are_all_different(out):
    data = _table([{'epw': name} for name in 'ABCDEFGH'], lambda case, t: {T: 20.0 + np.arange(48) % 5, RM: 20.0}, n=48)
    figure = _Session().plot_monthly_distributions('Operative', df=data, band={'running_mean': 'auto'}, **out)
    handles = figure.legends[0].legend_handles
    styles = [(to_hex(h.get_color()), h.get_linestyle()) for h in handles[1:8]]
    bands = [(to_hex(h.get_color()), h.get_linestyle(), h.get_linewidth()) for h in handles[8:]]
    assert len(set(styles)) == 7 and len(set(bands)) == 8
    drawn = {(to_hex(line.get_color()), line.get_linestyle()) for line in figure.axes[0].lines
             if len(line.get_xdata()) > 2}
    assert drawn >= set(styles)


def test_the_band_of_an_own_model_needs_its_running_mean(out):
    data = _table([{'epw': 'A'}], lambda case, t: {T: 30.0, RM: 20.0}, n=48)
    model = {'slope': 0.33, 'intercept': 18.8, 'upper_offset': 3, 'lower_offset': 4}
    with pytest.raises(ValueError, match='give the column of the running mean'):
        _Session().plot_monthly_distributions('Operative', df=data, band={'standard': model}, **out)
    figure = _Session().plot_monthly_distributions(
        'Operative', df=data, band={'standard': model, 'category': 'custom', 'running_mean': RM}, **out)
    assert figure.summary['share_above'].tolist() == [1.0]


def test_the_shares_of_a_month_are_those_of_the_hours_with_a_band(out):
    """Running mean out of the limits of the model in half of the hours: they are not hours inside the band."""
    data = _table([{'epw': 'A'}], lambda case, t: {T: 35.0, RM: np.where(np.arange(48) < 24, 20.0, 40.0)}, n=48)
    figure = _Session().plot_monthly_distributions('Operative', df=data, band={'running_mean': 'auto',
                                                                               'applicability': 'exclude'}, **out)
    assert figure.summary['share_above'].tolist() == [1.0]


# ------------------------------------------------------------------------------------ the screening

def _screening_points(figure):
    return [tuple(np.round(point, 6)) for c in figure.axes[0].collections if len(c.get_offsets())
            for point in c.get_offsets()]


@pytest.mark.parametrize('column, factor, label', [
    ('share_outside_II', 100, 'Hours outside the band (%)'), ('share_above_II', 100, 'Hours above the band (%)'),
    ('Kh_outside_II', 1, 'Kh_outside_II (K·h)'), ('hours_above_28', 1, 'hours_above_28')])
def test_the_screening_draws_shares_as_percentages_and_nothing_else(column, factor, label, out):
    values = [0.02, 0.10] if factor == 100 else [500.0, 700.0]
    table = pd.DataFrame({'E_HVAC': [10.0, 20.0], column: values, 'T_mean': [20.0, 21.0], 'epw': 'A'})
    table.attrs['units'] = {'Kh_outside_II': 'K·h'}
    figure = _Session().plot_comfort_screening(df=table, y=column, threshold=None, **out)
    assert _screening_points(figure) == [(10.0, values[0] * factor), (20.0, values[1] * factor)]
    assert figure.axes[0].get_ylabel() == label


def test_the_screening_draws_every_evaluation(out):
    """An index with a name, evaluations without marker or colour value, and one without energy."""
    table = pd.DataFrame({'E_HVAC': [np.nan, 30.0, 20.0, 10.0], 'share_outside_II': [0.01, 0.01, 0.02, 0.5],
                          'T_mean': [20.0, np.nan, 21.0, 22.0], 'epw': 'A', 'kind': ['a', None, 'a', np.nan]},
                         index=pd.Index([10, 11, 12, 13], name='run'))
    figure = _Session().plot_comfort_screening(df=table, marker_by='kind', **out)
    points = [c for c in figure.axes[0].collections if c.get_array() is not None]
    drawn = [point for c in points for point in np.ma.filled(c.get_offsets(), np.nan)[:, 0] if np.isfinite(point)]
    assert sorted(drawn) == [10.0, 20.0, 30.0]
    # The one without a value of the colour is visible, in the colour of the missing values
    figure.canvas.draw()
    colours = {to_hex(colour) for c in points for colour in c.get_facecolor()}
    assert to_hex(hourly_plotting.NO_VALUE_COLOUR) in colours
    assert figure.summary[['best_x', 'best_index']].values.tolist() == [[20.0, 12]]


def test_the_selected_solutions_are_those_of_their_building():
    data = pd.DataFrame({'idf': ['a', 'b', 'a'], 'epw': 'A', 'ACSToffset': [1.0, 1.0, 2.0], 'E': [5.0, 6.0, 7.0]})
    assert _match_rows(data, data.iloc[[1]], parameter_names=['ACSToffset']).tolist() == [False, True, False]
    # Without a parameter in both tables, the other columns that they share
    selected = pd.DataFrame({'epw': ['A'], 'E': [6.0]})
    assert _match_rows(data, selected, parameter_names=['ACSToffset']).tolist() == [False, True, False]
