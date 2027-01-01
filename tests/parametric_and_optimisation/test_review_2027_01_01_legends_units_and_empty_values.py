"""The legends of the figures of the parametric module with names as long as those of the models, the densities of the
groups with few simulations, the units of the columns whose zone has brackets in its name, and the rows without a value
in the clusters and in the choice of the best solutions.

Review of 2027-01-01 of accim.parametric_and_optimisation; nothing is simulated.
"""
import warnings

import matplotlib
import numpy as np
import pandas as pd
import pytest

matplotlib.use('Agg')

import matplotlib.pyplot as plt
import seaborn as sns
from matplotlib.colors import to_hex
from matplotlib.legend import Legend

from accim.parametric_and_optimisation.analysis import AnalysisMixin
from accim.parametric_and_optimisation.hourly import _default_aggregation
from accim.parametric_and_optimisation.hourly_plotting import _column_unit, _pretty_name
from accim.utils.outputs import read_csv_outputs

from .test_review_2026_12_29_analysis import _groups_of, _session, _two_groups
from .test_review_2026_12_29_parametric_figures import (  # noqa: F401 (closed is a fixture)
    COOL, HEAT, KWH, RMOT, _drawn_points, _last_figure, _optimisation, _Session, closed)
from .test_review_2026_12_31_figures_and_units import (  # noqa: F401 (small_images is a fixture)
    COLOURS, _contours, _legend, small_images)

#: The name of a model of the pages of the documentation, and another one like it
LONG = 'OSM_TestResidentialUnit_v01_onlygeometry_SchNatVent_v2520_high_performance'
NAMES = {'short': ['high', 'low'], 'long': [LONG, LONG.replace('high', 'low')], 'one long': [LONG]}


def _study(names):
    """Twenty simulations of each model with two weather files. Most of the heating is near zero, as in Seville: the
    room that the boxes leave to a legend is at the right or at the left, depending on the column."""
    rng = np.random.default_rng(0)
    frames = []
    for (m, name) in enumerate(names):
        for (e, epw) in enumerate(['Sydney', 'Seville']):
            slope = rng.uniform(0.3, 0.7, 20)
            frames.append(pd.DataFrame({
                'idf': name, 'epw': epw, 'slope': slope, 'offset': np.tile([1.0, 2.0, 3.0, 4.0], 5),
                HEAT: rng.exponential(0.04, 20) * (rng.uniform(size=20) < 0.5) * KWH,
                COOL: (30 + 20 * e + 8 * m + 60 * (0.7 - slope) + rng.normal(0, 3, 20)) * KWH}))
    return pd.concat(frames, ignore_index=True)


_FIGURES = {
    'boxplots': lambda s, y, **kws: s.plot_categorical_boxplots(y_vars=[y], hue='idf', **kws),
    'violins': lambda s, y, **kws: s.plot_parametric_distributions(x='epw', y_vars=[y], hue='idf', **kws),
    'boxes': lambda s, y, **kws: s.plot_parametric_distributions(x='epw', y_vars=[y], kind='box', hue='idf', **kws),
    'scatter': lambda s, y, **kws: s.plot_parametric_scatter(x='slope', y=y, hue='idf', **kws),
    'lines': lambda s, y, **kws: s.plot_parametric_lines(x='offset', y_vars=[y], hue='idf', errorbar=None, **kws),
    'ecdf': lambda s, y, **kws: s.plot_parametric_ecdf(x=y, hue='idf', **kws),
    'density': lambda s, y, **kws: s.plot_parametric_density_2d(x='slope', y=y, hue='idf', kind='kde', **kws)}


def _draw(name, names, tmp_path, y=COOL, **kws):
    _FIGURES[name](_Session(_study(NAMES[names])), y, out_dir=str(tmp_path), **kws)
    return _last_figure()


def _places(figure):
    """The width of each panel, the right side of what is drawn of them, and the sides of the legend, in inches."""
    (legend,) = figure.legends
    (box, dpi) = (legend.get_window_extent(), figure.dpi)
    return ([ax.bbox.width / dpi for ax in figure.axes], max(ax.get_tightbbox().x1 for ax in figure.axes) / dpi,
            box.x0 / dpi, box.x1 / dpi)


# ------------------------------------------------------------------------------------ the legends

@pytest.mark.parametrize('names', ['long', 'one long'])
@pytest.mark.parametrize('y', [HEAT, COOL])
@pytest.mark.parametrize('name', ['boxplots', 'violins', 'boxes'])
def test_a_long_name_in_the_legend_of_the_boxes(name, y, names, closed, tmp_path):
    """seaborn stopped with "left cannot be >= right", or the panel of the violins was a strip under the legend."""
    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)
        (widths, drawn, left, right) = _places(_draw(name, names, tmp_path, y=y))
    (short, _, _, _) = _places(_draw(name, 'short', tmp_path, y=y))
    assert widths == pytest.approx(short, abs=0.1) and min(widths) > 3.5
    assert drawn < left + 0.02 and right - left > 5


def test_the_legend_inside_the_distributions(closed, tmp_path):
    """With legend_out=False, a long name covers the boxes, but it does not take the room of the panel."""
    figure = _draw('violins', 'long', tmp_path, legend_out=False)
    assert not figure.legends and figure.axes[0].get_legend().get_window_extent().width / figure.dpi > 5
    assert figure.get_figwidth() == 4.8 and figure.axes[0].bbox.width / figure.dpi > 3.5


def test_the_next_subplots_do_not_hide_the_legend_inside_the_first_one(closed, tmp_path):
    """They were drawn over it: if matplotlib put it at the left of the first one, its long names were cut there."""
    (first, second) = _draw('violins', 'long', tmp_path, legend_out=False, col='epw').axes
    assert first.get_legend() and first.get_zorder() > second.get_zorder()


def _look(key):
    """The colour and the hatch, or the marker and the dashes, of a key of a legend."""
    if hasattr(key, 'get_hatch'):
        return to_hex(key.get_facecolor()), key.get_hatch()
    return to_hex(key.get_color()), key.get_marker(), key.get_linestyle()


_BY_GROUP = {
    **{name: lambda s, name=name, **kws: _FIGURES[name](s, COOL, **kws) for name in _FIGURES},
    'violins in several subplots': lambda s, **kws: _FIGURES['violins'](s, COOL, col='epw', **kws),
    'radar': lambda s, **kws: s.plot_parametric_radar(metrics=[COOL, HEAT, 'slope'], group_by='idf', **kws),
    'hourly scatter': lambda s, **kws: s.plot_hourly_scatter(x=COOL, y=HEAT, hue='idf', col='epw', **kws),
    'hourly lines': lambda s, **kws: s.plot_hourly_lines(x='offset', y=HEAT, hue='idf', col='epw', **kws)}


@pytest.fixture(params=['the legends of this matplotlib', 'those of matplotlib 3.9'])
def legends(request, monkeypatch):
    """Matplotlib 3.9 and the previous ones, which are those of Python 3.9, also leave out of a legend the names that
    begin with ``_`` when they are given to it, as seaborn does."""
    init = Legend.__init__
    if request.param == 'those of matplotlib 3.9' and matplotlib.__version_info__ >= (3, 10):
        def of_3_9(legend, parent, handles, labels, *args, **kwargs):
            kept = [(handle, label) for (handle, label) in zip(handles, labels) if not str(label).startswith('_')]
            init(legend, parent, [handle for (handle, _) in kept], [label for (_, label) in kept], *args, **kwargs)

        monkeypatch.setattr(Legend, '__init__', of_3_9)
        monkeypatch.setattr(matplotlib, '__version_info__', (3, 9, 4, 'final', 0))
    before = Legend.__init__
    yield
    assert Legend.__init__ is before  # the other figures of the user have the legends of their matplotlib


@pytest.mark.parametrize('name', _BY_GROUP)
def test_the_legend_has_the_names_that_begin_with_an_underscore(name, legends, closed, tmp_path):
    """Matplotlib leaves them out: the legends of the violins and of the radar had no names, and those of the hourly
    figures, which are said to write the names as they are, had only the others. With matplotlib 3.9, those that seaborn
    draws had only the others too."""
    looks = []
    for names in (['first', 'second', 'third'], ['[1] é', '_second', '_third']):
        results = _study(names)
        session = _Session(results)
        kws = dict(df_long=results) if 'hourly' in name else {}
        _BY_GROUP[name](session, out_dir=str(tmp_path), **kws)
        keys = _legend(_last_figure())
        assert list(keys) == names
        looks.append([_look(key) for key in keys.values()])
    assert looks[0] == looks[1] and len(set(looks[1])) == 3


def test_the_looks_that_the_user_gives_to_the_groups_of_an_hourly_figure(closed, tmp_path):
    """They have the names of the data, and the legend writes as they are those that matplotlib takes for a formula."""
    names = ['_first', 'h$i$', 'third']
    results = _study(names)
    looks = dict(hue_order=names[::-1], palette=dict(zip(names, ['red', 'green', 'blue'])), style='idf',
                 markers=dict(zip(names, 'oXs')))
    _Session(results).plot_hourly_scatter(
        x=COOL, y=HEAT, hue='idf', col='epw', df_long=results, scatter_kws=looks, out_dir=str(tmp_path))
    keys = _legend(_last_figure())
    assert [(name, *_look(key)[:2]) for (name, key) in keys.items()] == [
        ('third', to_hex('blue'), 's'), (r'h\$i\$', to_hex('green'), 'X'), ('_first', to_hex('red'), 'o')]


@pytest.mark.parametrize('name', ['boxplots', 'violins', 'scatter', 'lines', 'ecdf'])
def test_the_legend_of_a_figure_whose_size_is_given(name, closed, tmp_path):
    """Its room was that of the figure of seaborn, not enough in a narrower one: it was over the panels."""
    figure = _draw(name, 'short', tmp_path, col='epw', figsize=(6, 4))
    (widths, drawn, left, right) = _places(figure)
    assert tuple(figure.get_size_inches()) == (6, 4)
    assert drawn < left + 0.02 and right < 6 and min(widths) > 1.5
    figure = _draw(name, 'long', tmp_path, col='epw', figsize=(6, 4))
    (widths, drawn, left, right) = _places(figure)
    assert drawn < left and right > 8 and min(widths) > 2  # (the image, which has all that is drawn, is wider)


@pytest.mark.parametrize('names', ['short', 'long'])
def test_the_density_has_one_legend_at_its_right(names, closed, tmp_path):
    """It was inside each panel, on the density: with the names of two models, over half of the figure."""
    figure = _draw('density', names, tmp_path, col='epw')
    assert not any(ax.get_legend() for ax in figure.axes)
    (widths, drawn, left, _) = _places(figure)
    assert drawn < left and min(widths) > 4
    assert list(_legend(figure)) == NAMES[names]


@pytest.mark.parametrize('figsize', [(8, 8), (5, 5)])
def test_the_legend_of_the_radar_hides_nothing(figsize, closed, tmp_path):
    """It was over the names of the metrics and, with long names of the groups, over the lines."""
    results = _study(NAMES['long']).rename(columns={'slope': 'Annual mean operative temperature FLOOR_1_ZONE',
                                                    'offset': 'Annual mean operative temperature FLOOR_2_ZONE'})
    results['offset'] = np.arange(len(results))
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', message='Tight layout not applied')
        _Session(results).plot_parametric_radar(metrics=[COOL, HEAT, 'offset', *results.columns[2:4]], group_by='idf',
                                                figsize=figsize, out_dir=str(tmp_path))
    (_, drawn, left, _) = _places(_last_figure())
    assert drawn < left + 0.02


# ------------------------------------------------------------------------------------ the densities of few simulations

def _points_of(ax):
    """``{colour: points}`` of the simulations drawn as points in a panel."""
    return {to_hex(points.get_facecolor()[0]): points.get_offsets().tolist() for points in ax.collections
            if len(points.get_offsets()) and points.get_offsets().any()}


@pytest.mark.parametrize('fill', [True, False])
def test_the_simulations_of_a_group_without_a_density_are_points(fill, closed, tmp_path, capsys):
    """The legend had the name of the group and the figure nothing: seaborn draws no density of two simulations, nor of
    those that are in a line, and its message does not say of which group."""
    results = _study(['high', 'low', 'zero'])
    few = (results['idf'] == 'low') & (results['epw'] == 'Seville')
    results = results[~few | (few.cumsum() <= 2)].reset_index(drop=True)
    results.loc[results['idf'] == 'zero', COOL] = 0.0
    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)
        _Session(results).plot_parametric_density_2d(
            x='slope', y=COOL, hue='idf', col='epw', kind='kde', fill=fill, out_dir=str(tmp_path))
    figure = _last_figure()
    kwh = results.assign(**{COOL: results[COOL] / KWH})
    of_group = {(idf, epw): rows[['slope', COOL]].values.tolist() for ((idf, epw), rows) in kwh.groupby(['idf', 'epw'])}
    (sydney, seville) = figure.axes
    assert _points_of(sydney) == {COLOURS[2]: pytest.approx(np.array(of_group['zero', 'Sydney']))}
    assert _points_of(seville) == {COLOURS[1]: pytest.approx(np.array(of_group['low', 'Seville'])),
                                   COLOURS[2]: pytest.approx(np.array(of_group['zero', 'Seville']))}
    assert [ax.get_title() for ax in figure.axes] == ['epw=Sydney', 'epw=Seville']
    said = [line for line in capsys.readouterr().out.splitlines() if 'no density' in line]
    assert len(said) == 1 and said[0].endswith(
        "are drawn as points: 'zero' in epw=Sydney (20 simulations), 'low' in epw=Seville (2 simulations), "
        "'zero' in epw=Seville (20 simulations).")


def test_a_panel_without_any_density(closed, tmp_path, capsys):
    """Its points had one colour for all the groups."""
    results = _study(['high', 'low']).groupby(['idf', 'epw']).head(2)
    _Session(results).plot_parametric_density_2d(
        x='slope', y=COOL, hue='idf', col='epw', kind='kde', out_dir=str(tmp_path))
    for ax in _last_figure().axes:
        assert ax.get_title().endswith('\nFallback scatter (no density for these points)')
        assert {colour: len(points) for (colour, points) in _points_of(ax).items()} == dict.fromkeys(COLOURS[:2], 2)
    # Levels that matplotlib refuses: the message says why there is no density
    _Session(_study(['high', 'low'])).plot_parametric_density_2d(
        x='slope', y=COOL, hue='idf', kind='kde', levels=[0.05], out_dir=str(tmp_path))
    assert "'high' (Filled contours require at least 2 levels.)" in capsys.readouterr().out


@pytest.mark.parametrize('fill', [True, False])
def test_the_densities_of_the_groups_that_are_numbers(fill, closed, tmp_path, capsys):
    """A group with too few simulations was not in the figure; the others are as seaborn draws them."""
    results = _study(['high'])
    results = results[(results['offset'] != 3) | (results.index < 4)].reset_index(drop=True)
    results[COOL] /= KWH
    results['offset'] *= 1.5
    session = _Session(results.rename(columns={COOL: 'cooling_kWh/m2'}))
    session.plot_parametric_density_2d(x='slope', y='cooling_kWh/m2', hue='offset', kind='kde', levels=[0.2, 0.5, 0.8],
                                       fill=fill, out_dir=str(tmp_path))
    figure = _last_figure()
    reference = plt.figure().add_subplot()
    sns.kdeplot(data=results, x='slope', y=COOL, hue='offset', levels=[0.2, 0.5, 0.8], fill=fill, common_norm=False,
                ax=reference, warn_singular=False)
    assert _contours(reference) and _contours(reference) <= _contours(figure.axes[0])
    (colours, expected) = ({name: to_hex(key.get_facecolor() if fill else key.get_color()) for (name, key) in keys}
                           for keys in (_legend(figure).items(), _legend(reference.figure).items()))
    assert list(colours) == ['1.5', '3.0', '4.5', '6.0'] and {name: colours[name] for name in expected} == expected
    assert _points_of(figure.axes[0]) == {
        colours['4.5']: pytest.approx(results.loc[results['offset'] == 4.5, ['slope', COOL]].to_numpy())}
    assert "are drawn as points: '4.5' (1 simulation)." in capsys.readouterr().out


# ------------------------------------------------------------------------------------ the units of the columns

SENSIBLE = 'Zone Air System Sensible Heating Energy'


@pytest.mark.parametrize('column, energy, normalised, unit, name', [
    (f'OFFICE [A]:{SENSIBLE} [J](Hourly)', True, f'OFFICE [A]:{SENSIBLE} [kWh/m2](Hourly)', 'J', SENSIBLE),
    # The tenth office: its temperature was energy, and its name was changed
    (f'OFFICE [J]:{SENSIBLE} [J](Hourly)', True, f'OFFICE [J]:{SENSIBLE} [kWh/m2](Hourly)', 'J', SENSIBLE),
    ('OFFICE [J]:Zone Operative Temperature [C](Hourly)', False, None, '°C', 'Zone Operative Temperature'),
    ('OFFICE [A]:Zone Operative Temperature [C](Hourly:ON)', False, None, '°C', 'Zone Operative Temperature'),
    ('OFFICE [A] CLOTHING:Schedule Value [](Hourly)', False, None, '', 'OFFICE [A] CLOTHING'),
    ('Heating:EnergyTransfer:Zone:OFFICE [A] [J](Hourly)', True,
     'Heating:EnergyTransfer:Zone:OFFICE [A] [kWh/m2](Hourly)', 'J', 'Heating:EnergyTransfer:Zone:OFFICE [A]'),
    # The names of the tables made from an ESO file
    (f'{SENSIBLE} [J] | OFFICE [A]', True, f'{SENSIBLE} [kWh/m2] | OFFICE [A]', 'J', SENSIBLE),
    ('Zone Operative Temperature [C] | BLOCK1:ZONE1', False, None, '°C', 'Zone Operative Temperature'),
    ('Facility [J] | Electricity', True, 'Facility [kWh/m2] | Electricity', 'J', 'Electricity:Facility'),
    # Those of the tables of results, without units: the brackets are those of the zone
    (f'{SENSIBLE}_OFFICE [A]', True, f'{SENSIBLE}_OFFICE [A]_kWh/m2', '', f'{SENSIBLE}_OFFICE [A]'),
    (f'{SENSIBLE}_Office [12]', True, f'{SENSIBLE}_Office [12]_kWh/m2', '', f'{SENSIBLE}_Office [12]'),
    (f'{SENSIBLE}_OFFICE [A]_kWh/m2', False, None, 'kWh/m²', f'{SENSIBLE}_OFFICE [A]'),
    ('Zone Operative Temperature_OFFICE [J]', False, None, '', 'Zone Operative Temperature_OFFICE [J]'),
    # Those of the user that have a unit, as before
    ('heating_energy [J]', True, 'heating_energy [kWh/m2]', 'J', 'heating_energy'),
    ('Heating energy_north [J]', True, 'Heating energy_north [kWh/m2]', 'J', 'Heating energy_north'),
    ('HVAC energy_north [kWh]', False, None, 'kWh', 'HVAC energy_north'),
    ('Cooling rate_north [W]', False, None, 'W', 'Cooling rate_north')])
def test_the_unit_of_a_column_is_not_in_the_brackets_of_its_zone(column, energy, normalised, unit, name):
    assert AnalysisMixin._is_energy_column(column) is energy
    if energy:
        assert AnalysisMixin._normalised_name(column) == normalised
    assert (_column_unit(column), _pretty_name(column)) == (unit, name)
    if 'kWh' not in unit:
        assert _default_aggregation(column) == ('sum' if energy else 'mean')


def test_the_energy_of_a_zone_with_brackets_in_its_name_is_normalised():
    """It was left in J without a message, and the temperature of the zone [J] was divided by the floor area."""
    (energy, temperature) = ([f'{SENSIBLE}_OFFICE [{zone}]' for zone in 'AB'], 'Zone Operative Temperature_OFFICE [J]')
    results = pd.DataFrame({'x': [1.0, 2.0], 'epw': 'Seville', energy[0]: [1.8e8, 3.6e8], energy[1]: [3.6e8, 5.4e8],
                            temperature: [20.0, 21.0]})
    session = _session(results, last_run_type='optimisation', outputs=energy)
    session.normalize_outputs(df_types=['optimisation'])
    after = session.outputs_optimisation
    assert list(after.columns) == ['x', 'epw', *(f'{name}_kWh/m2' for name in energy), temperature]
    assert after.iloc[:, 2:].values.tolist() == [[1.0, 2.0, 20.0], [2.0, 3.0, 21.0]]
    # ... and each output is found in its column, not in that of another zone
    assert session._resolve_output_columns(energy, list(after.columns)) == [f'{name}_kWh/m2' for name in energy]
    hourly = [f'OFFICE [{zone}]:{SENSIBLE} [{unit}](Hourly)' for unit in ('J', 'kWh/m2') for zone in 'BA']
    assert session._resolve_output_columns(hourly[1::-1], hourly[2:]) == hourly[:1:-1]


def test_the_indicators_of_a_zone_with_brackets_in_its_name(closed, tmp_path):
    """Its energy was in 'A', with its values in J, and the label of its temperature had that unit, or the name of the
    zone too with the names of a table made from an ESO file."""
    hours = pd.DataFrame({
        'epw': 'Seville', 'idf': 'm', 'hour': np.arange(1, 25),
        'datetime': pd.date_range('2023-01-01 01:00', periods=24, freq='h'),
        f'OFFICE [A]:{SENSIBLE} [J](Hourly)': KWH, RMOT: np.linspace(10.0, 20.0, 24),
        'OFFICE [A]:Zone Operative Temperature [C](Hourly)': 25.0})
    indicators = _Session(hourly=hours).compute_hourly_indicators(
        df_source='parametric_hourly', energy={'E_heating': SENSIBLE}, normalize_per_m2=False, verbose=False)
    assert indicators['E_heating'].tolist() == pytest.approx([24.0])  # (kWh)
    of_eso = hours.rename(columns={'OFFICE [A]:Zone Operative Temperature [C](Hourly)':
                                   'Zone Operative Temperature [C] | OFFICE [A]'})
    for table in (hours, of_eso):
        figure = _Session(hourly=table).plot_hourly_heatmaps(
            ['Zone Operative Temperature'], case='idf', out_dir=str(tmp_path), close=False)
        assert figure.axes[-1].get_xlabel() == 'Zone Operative Temperature (°C)'


@pytest.mark.parametrize('form', ['{}:Zone Operative Temperature [C](Hourly)', 'Zone Operative Temperature [C] | {}'])
def test_two_zones_in_the_hourly_figures(form, closed, small_images, tmp_path):
    """With the names of the CSV files, plot_hourly_period() drew one zone of the two of a list, without a message, and
    the other figures gave both the same name. With those of the tables made from an ESO file, the mean of the two zones
    had the name of the first one."""
    zones = [form.format(f'BLOCK1:ZONE{k}') for k in (1, 2)]
    hours = pd.DataFrame({
        'epw': 'Seville', 'idf': 'm', 'datetime': pd.date_range('2023-01-01 01:00', periods=48, freq='h'),
        zones[0]: np.linspace(20.0, 21.0, 48), zones[1]: np.linspace(25.0, 27.0, 48)})
    session = _Session(hourly=hours)
    kws = dict(out_dir=str(tmp_path), close=False)
    (name, with_unit) = ('Zone Operative Temperature', 'Zone Operative Temperature (°C)')

    figure = session.plot_hourly_period(zones, start='01-02', days=1, **kws)
    assert [line.get_ydata().tolist() for line in figure.axes[0].lines] == [hours[z].tolist()[24:] for z in zones]
    assert [text.get_text() for text in figure.legends[0].get_texts()] == [f'BLOCK1:ZONE{k}: {name}' for k in (1, 2)]

    figure = session.plot_hourly_heatmaps(zones, case='idf', **kws)
    assert [ax.get_title() for ax in figure.axes[:2]] == [f'({n}) BLOCK1:ZONE{k}:\n{name}' for (n, k) in ('a1', 'b2')]
    assert [ax.get_xlabel() for ax in figure.axes[2:]] == [f'BLOCK1:ZONE{k}:\n{with_unit}' for k in (1, 2)]
    figure = session.plot_hourly_scatter_matrix(zones, hue='idf', **kws)
    labels = [ax.get_xlabel() for ax in figure.axes]
    assert [label for label in labels if label] == [f'BLOCK1:ZONE{k}:\n{with_unit}' for k in (1, 2)]

    # One zone, and the mean of both, have the name of the output
    for variable in (zones[0], name):
        figure = session.plot_hourly_heatmaps([variable], case='idf', **kws)
        assert (figure.axes[0].get_title(), figure.axes[1].get_xlabel()) == (f'(a) {name}', with_unit)


def test_the_reader_of_the_csv_files_and_a_zone_with_brackets_in_its_name(tmp_path):
    """The unit was 'A', and the zone lost its brackets: OFFICE [A] and OFFICE [B] were the same one."""
    columns = {f'OFFICE [{zone}]:Zone Mean Air Temperature [C](Hourly)': [20.0 + k, 21.0]
               for (k, zone) in enumerate('AB')}
    path = tmp_path / 'eplusout.csv'
    pd.DataFrame({'Date/Time': [' 01/01  01:00:00', ' 01/01  02:00:00'], **columns,
                  'OFFICE [A] PEOPLE:People Occupant Count [](Hourly)': 1.0,
                  'Electricity:Facility [J](Hourly)': 5.0}).to_csv(path, index=False)
    hourly = read_csv_outputs(str(path), only_run_period=False)['data']['Hourly']
    assert list(hourly.columns) == [
        ('OFFICE [A]', 'Zone Mean Air Temperature', 'C'), ('OFFICE [B]', 'Zone Mean Air Temperature', 'C'),
        ('OFFICE [A] PEOPLE', 'People Occupant Count', ''), ('Electricity', 'Facility', 'J')]
    assert hourly.iloc[0].tolist() == [20.0, 21.0, 1.0, 5.0]


# ------------------------------------------------------------------------------------ the rows without a value

@pytest.mark.parametrize('last_run_type', ['parametric', 'optimisation'])
def test_the_clusters_leave_out_the_rows_without_a_value(last_run_type, tmp_path):
    """scikit-learn stopped with "Input X contains NaN", and the simulations that failed were left out in silence."""
    pytest.importorskip('sklearn')
    results = _two_groups(index=[0, 1, 2, 3] * 4)
    results['Cooling:Electricity'] = [np.nan, *[1.0] * 13, np.inf, np.nan]
    results['simulation_error'] = [None] * 15 + ['ValueError']
    session = _session(results, last_run_type=last_run_type, outputs=('Heating:Electricity', 'Cooling:Electricity'))
    kws = dict(n_clusters=2, pareto_only=False, out_dir=str(tmp_path))
    with pytest.warns(UserWarning, match='leaves out') as caught:
        clusters = session.run_clustering(cluster_by='objectives', **kws)
    assert [str(warning.message) for warning in caught] == [
        "run_clustering leaves out 3 of the 16 rows of the results: 1 whose simulation failed (see the column "
        "simulation_error) and 2 without a value of ['Cooling:Electricity']."]
    assert caught[0].filename == __file__
    assert clusters['x'].tolist() == results['x'].tolist()[1:14] and set(clusters['Cluster_ID']) == {0, 1}
    assert _groups_of(clusters) == [[[0.1, 0.2], [5.0, 5.2]], [[0.0, 0.2], [5.0, 5.1]]]
    assert len(pd.read_csv(tmp_path / 'results_clustering.csv')) == 13
    # The parameters have all their values: only the simulation that failed is left out
    with pytest.warns(UserWarning, match='leaves out 1 of the 16 rows of the results: 1 whose simulation failed .see'):
        assert len(session.run_clustering(**kws)) == 15

    results['Cooling:Electricity'] = np.nan
    with pytest.raises(ValueError, match="nothing to cluster in the 16 rows .* 15 without a value of "):
        session.run_clustering(cluster_by='objectives', **kws)


def test_the_clusters_of_the_front_say_nothing_of_the_simulations_that_failed(tmp_path):
    """They are never Pareto-optimal, and the run told of them."""
    pytest.importorskip('sklearn')
    results = _two_groups()
    results['pareto-optimal'] = [True] * 15 + [False]
    results['simulation_error'] = [None] * 15 + ['ValueError']
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        clusters = _session(results, last_run_type='optimisation').run_clustering(n_clusters=2, out_dir=str(tmp_path))
    assert len(clusters) == 15


def _front(empty=()):
    """Nine solutions of a front, from the cheapest heating to the cheapest cooling; those of ``empty`` without the
    cooling."""
    k = np.arange(9.0)
    cooling = pd.Series((1 + (8 - k) ** 2) * KWH)
    cooling[list(empty)] = np.nan
    return pd.DataFrame({'x': k, 'z': 0.0, HEAT: (1 + 8 * k) * KWH, COOL: cooling, 'epw': 'Seville', 'idf': 'm',
                         'pareto-optimal': True})


@pytest.mark.parametrize('method, score', [('knee_point', 'distance_to_utopia'), ('topsis', 'topsis_score')])
def test_the_best_solution_of_a_front_with_an_empty_objective(method, score):
    """The first solution of the front was the best one, whatever it was, with an empty score."""
    sim = _optimisation(_front(empty=[0, 5]))
    with pytest.warns(UserWarning) as caught:
        best = sim.get_best_compromise_solution(method=method)
    assert [str(warning.message) for warning in caught] == [
        "The choice of the best compromise leaves out 2 of the 9 Pareto-optimal solutions, without a value of "
        f"['{COOL}']."]
    assert caught[0].filename == __file__
    expected = _optimisation(_front().drop(index=[0, 5])).get_best_compromise_solution(method=method)
    pd.testing.assert_frame_equal(best, expected)
    assert best['x'].tolist() != [0.0] and best[score].notna().all()

    sim.outputs_optimisation = _front(empty=range(9))
    with pytest.raises(ValueError, match='None of the 9 Pareto-optimal solutions has a value of all the objectives'):
        sim.get_best_compromise_solution(method=method)


def test_the_table_of_the_best_solutions_of_a_front_with_an_empty_objective(closed, tmp_path):
    with pytest.warns(UserWarning, match='leaves out 1 of the 9'):
        table = _optimisation(_front(empty=[0])).plot_best_compromise_solutions(out_dir=str(tmp_path))
    assert len(table) == 3 and table[COOL].notna().all() and (table['x'] > 0).all()


@pytest.mark.parametrize('failed', [True, False])
def test_the_best_solutions_when_a_weather_file_has_none(failed, closed, tmp_path, capsys):
    """If all the simulations of a weather file had failed, the figure of the others was an error ('No Pareto optimal
    solutions found')."""
    without = _front(empty=range(9)).assign(epw='Sydney', **{'pareto-optimal': not failed})
    results = pd.concat([_front(), without], ignore_index=True)
    table = _optimisation(results).plot_best_compromise_solutions(out_dir=str(tmp_path))
    assert '[epw=Sydney] Best compromise solutions:\n    [!] None: no Pareto-optimal' in capsys.readouterr().out
    assert len(_last_figure().axes) == 2
    expected = _optimisation(_front()).plot_best_compromise_solutions(out_dir=str(tmp_path))
    pd.testing.assert_frame_equal(table, expected)
    with pytest.raises(ValueError, match='Could not compute any best-compromise row'):
        _optimisation(without).plot_best_compromise_solutions(out_dir=str(tmp_path))
