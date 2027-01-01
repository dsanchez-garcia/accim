"""The figures of the parametric and optimisation results show the data: small tables whose answer is known, read back
from the artists of each figure.

Review of 2026-12-29 of accim.parametric_and_optimisation.plotting; nothing is simulated.
"""
import matplotlib
import numpy as np
import pandas as pd
import pytest

matplotlib.use('Agg')

import matplotlib.pyplot as plt
from matplotlib.colors import to_hex, to_rgb
from matplotlib.patches import PathPatch

from accim.parametric_and_optimisation.main import OptimisationSimulation
from accim.parametric_and_optimisation.plotting import PlottingMixin

KWH = 3.6e6
HEAT, COOL = 'Heating:Electricity', 'Cooling:Electricity'
OPERATIVE = 'ZONE:Zone Operative Temperature [C](Hourly)'
RMOT = 'PEOPLE:Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air Temperature [C](Hourly)'


class _Session(PlottingMixin):
    def __init__(self, results=None, hourly=None, area=100.0):
        self.outputs_param_simulation = results
        self.outputs_param_simulation_hourly = hourly
        self.outputs_optimisation = self.outputs_optimisation_hourly = None
        self.building_floor_area = area


class _Problem:
    def __init__(self, inputs, outputs):
        self._names = {'inputs': list(inputs), 'outputs': list(outputs), 'constraints': []}
        self.minimize_outputs = [True] * len(outputs)

    def names(self, kind):
        return list(self._names[kind])


def _optimisation(results, inputs=('x', 'z'), outputs=(HEAT, COOL), area=100.0):
    sim = OptimisationSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    sim.last_run_type = 'optimisation'
    sim.building_floor_area = area
    sim.problem = _Problem(inputs, outputs)
    sim.outputs_optimisation = results
    return sim


def _front():
    return pd.DataFrame({
        'x': [0.1, 0.5, 0.9, 0.7], 'z': [1.0, 2.0, 3.0, 1.0], 'Comfort hours': [100.0, 50.0, 10.0, 120.0],
        HEAT: np.array([1.0, 2.0, 3.0, 4.0]) * KWH, COOL: np.array([9.0, 6.0, 3.0, 40.0]) * KWH,
        'pareto-optimal': [True, True, True, False], 'epw': 'Seville', 'idf': 'm',
        'share': [0.1, 0.4, 0.9, 1.0], 'hours': [100.0, 400.0, 900.0, 1000.0],
        'Total Energy': np.arange(1.0, 5.0) * KWH, 'text': ['a', 'b', 'c', 'd']})


@pytest.fixture()
def closed(monkeypatch):
    """The figures are not closed, so that they can be read; what the methods ask to close is in this list."""
    asked = []
    close = plt.close
    close('all')
    monkeypatch.setattr(plt, 'close', lambda fig=None: asked.append(fig))
    yield asked
    close('all')


def _last_figure():
    return plt.figure(plt.get_fignums()[-1])


def _colours_by_value(ax):
    """``{y: colour}`` of the points or the lines of a panel (seaborn adds lines without data for its legend)."""
    lines = [line for line in ax.lines if len(line.get_ydata())]
    if lines:
        return {round(float(np.mean(line.get_ydata()))): to_hex(line.get_color()) for line in lines}
    points = ax.collections[0]
    return {round(float(y)): to_hex(colour) for (_, y), colour in zip(points.get_offsets(), points.get_facecolors())}


# ------------------------------------------------------------------------------------ the colours of the facets

def _hourly():
    """Three offsets (the temperature is 20 °C plus the offset); each weather file has only two of them."""
    frames = []
    for offset, epw in ((1, 'A.epw'), (2, 'A.epw'), (2, 'B.epw'), (3, 'B.epw')):
        frames.append(pd.DataFrame({'offset': f'off{offset}', 'number': offset / 1, 'epw': epw, 'idf': 'm',
                                    'hour': np.arange(1, 25), RMOT: 10.0 + np.arange(24), OPERATIVE: 20.0 + offset,
                                    'datetime': pd.date_range('2023-01-01 01:00', periods=24, freq='h')}))
    return pd.concat(frames, ignore_index=True)


@pytest.mark.parametrize('method', ['plot_hourly_scatter', 'plot_hourly_lines'])
@pytest.mark.parametrize('hue', ['offset', 'number'])
def test_a_group_has_the_same_colour_in_every_facet_and_in_the_legend(method, hue, tmp_path):
    grid = getattr(_Session(hourly=_hourly()), method)(row='epw', col=None, hue=hue, value_tokens=['Operative'],
                                                        out_dir=str(tmp_path), filename='f.png')
    (first, second) = (_colours_by_value(ax) for ax in grid.axes.flat)
    assert set(first) == {21, 22} and set(second) == {22, 23}
    assert first[22] == second[22]
    assert len({*first.values(), *second.values()}) == 3
    if hue == 'offset':
        colours = [to_hex(handle.get_color() if hasattr(handle, 'get_color') else handle.get_facecolor())
                   for handle in grid._legend.legend_handles]
        legend = dict(zip([text.get_text() for text in grid._legend.get_texts()], colours))
        assert legend == {'off1': first[21], 'off2': first[22], 'off3': second[23]}


def test_the_values_that_an_order_leaves_out_go_last():
    table = _Session(hourly=_hourly()).prepare_hourly_long_df(
        value_tokens=['Operative'], extra_id_vars=['offset'], categorical_orders={'offset': ['off2', 'off1']})
    assert list(table['offset'].cat.categories) == ['off2', 'off1', 'off3']
    assert table['offset'].value_counts().to_dict() == {'off1': 24, 'off2': 48, 'off3': 24}


# ------------------------------------------------------------------------------------ boxplots and distributions

def _results():
    rows = []
    for k in range(12):
        rows.append({'epw': 'AB'[k % 2], 'mode': 'xyz'[k % 3], HEAT: (10.0 + k) * KWH, COOL: (100.0 + k) * KWH,
                     'Heating:NaturalGas': (500.0 + k) * KWH, 'Hours outside': 5000.0 + k, 'offset': float(k % 3),
                     'Zone Thermostat Heating Setpoint Temperature [C]': 20.0 + k})
    return pd.DataFrame(rows)


def _drawn_points(ax):
    """y of the points of a panel, without those that a figure has with no data."""
    return sorted(round(float(y), 6) for c in ax.collections if hasattr(c, 'get_offsets') for _, y in c.get_offsets()
                  if np.isfinite(y))


def test_the_boxplots_convert_energy_only_and_do_not_join_columns(tmp_path):
    session = _Session(_results())
    grid = session.plot_categorical_boxplots(y_vars=['Hours outside'], out_dir=str(tmp_path))
    assert _drawn_points(grid.ax) == [5000.0 + k for k in range(12)] and grid.ax.get_ylabel() == 'Hours outside'
    # The same column twice is converted once
    grid = session.plot_categorical_boxplots(y_vars=[HEAT, HEAT], out_dir=str(tmp_path))
    assert _drawn_points(grid.ax) == [10.0 + k for k in range(12)] and grid.ax.get_ylabel() == 'Energy (kWh)'
    # Electricity and gas are two boxes, with their names
    grid = session.plot_categorical_boxplots(y_vars=[HEAT, 'Heating:NaturalGas', COOL], out_dir=str(tmp_path))
    assert [text.get_text() for text in grid.ax.get_xticklabels()] == [HEAT, 'Heating:NaturalGas', 'Cooling']
    # Outputs of different units say them
    grid = session.plot_categorical_boxplots(y_vars=[HEAT, 'Hours outside'], normalize_per_m2=True,
                                             out_dir=str(tmp_path))
    assert [text.get_text() for text in grid.ax.get_xticklabels()] == ['Heating (kWh/m2)', 'Hours outside']
    assert grid.ax.get_ylabel() == 'Value' and _drawn_points(grid.ax)[0] == 0.1


def test_the_columns_taken_by_default_are_energy(tmp_path):
    """The first column with 'Heating' in its name is here a setpoint temperature."""
    results = _results()[['Zone Thermostat Heating Setpoint Temperature [C]', 'epw', 'mode', HEAT, COOL]]
    session = _Session(results)
    grid = session.plot_categorical_boxplots(out_dir=str(tmp_path))
    assert _drawn_points(grid.ax) == [*(10.0 + k for k in range(12)), *(100.0 + k for k in range(12))]
    assert list(session.plot_parametric_lines(x='mode', col=None, out_dir=str(tmp_path))) == [HEAT, COOL]
    assert list(session.plot_parametric_distributions(x='mode', out_dir=str(tmp_path))) == [HEAT, COOL]


def test_the_highlighted_values_are_marked_without_facets_and_with_a_marker_each(tmp_path):
    grid = _Session(_results()).plot_categorical_boxplots(
        y_vars=[HEAT], show_points=False, highlight_dict={'epw': 'A', 'mode': ['x', 'y']}, out_dir=str(tmp_path))
    marked = [c for c in grid.ax.collections if len(c.get_offsets())]
    assert [sorted(c.get_offsets()[:, 1].round(6).tolist()) for c in marked] == [
        [10, 12, 14, 16, 18, 20], [10, 13, 16, 19], [11, 14, 17, 20]]
    handles = [handle for handle, text in zip(grid._legend.legend_handles, grid._legend.get_texts())
               if ': ' in text.get_text()]
    assert len({handle.get_marker() for handle in handles}) == len(handles) == 3


def test_more_groups_than_the_colours_of_the_palette(tmp_path):
    results = pd.concat([_results().assign(group=f'g{k}') for k in range(11)], ignore_index=True)
    grid = _Session(results).plot_categorical_boxplots(y_vars=[HEAT], hue='group', out_dir=str(tmp_path))
    assert len({to_hex(handle.get_facecolor()) for handle in grid._legend.legend_handles}) == 11


def test_the_points_of_the_distributions_are_on_the_box_of_their_group(closed, tmp_path):
    """The facet of B has no group x: its points stay on the boxes of y and z, and the legend stays."""
    results = _results()
    results = results[~((results['epw'] == 'B') & (results['mode'] == 'x'))].assign(place='here')
    _Session(results).plot_parametric_distributions(x='place', y_vars=[HEAT], kind='box', hue='mode', col='epw',
                                                    show_points=True, out_dir=str(tmp_path))
    figure = _last_figure()
    facet_b = figure.axes[1]
    assert 'epw = B' in facet_b.get_title()
    legends = [ax.get_legend() for ax in figure.axes if ax.get_legend()] + figure.legends
    assert [text.get_text() for text in legends[0].get_texts()] == ['x', 'y', 'z']
    # The boxes of y and z, from left to right (the other patches of the panel are those of the legend)
    boxes = sorted((x.min(), x.max()) for patch in facet_b.patches if isinstance(patch, PathPatch)
                   for x in [patch.get_path().vertices[:, 0]])
    assert len(boxes) == 2
    points = [c for c in facet_b.collections if len(c.get_offsets())]
    assert sum(len(c.get_offsets()) for c in points) == len(results[results['epw'] == 'B'])
    assert {to_hex(colour) for c in points for colour in c.get_facecolors()} == {'#4d4d4d'}
    for mode, (low, high) in zip('yz', boxes):
        group = results.loc[(results['epw'] == 'B') & (results['mode'] == mode), HEAT] / KWH
        on_the_box = [round(float(y), 6) for c in points for x, y in c.get_offsets() if low <= x <= high]
        assert sorted(on_the_box) == sorted(group)


_MARKED = dict(highlight_dict={'epw': 'A'})


@pytest.mark.parametrize('figure, kws', [
    ('plot_categorical_boxplots', dict(col='mode', **_MARKED)),
    ('plot_categorical_boxplots', dict(row='mode', **_MARKED)),
    ('plot_parametric_distributions', dict(x='mode', kind='box', show_points=True)),
    ('plot_parametric_distributions', dict(x='epw', col='mode', kind='box', show_points=True))])
def test_the_points_are_on_the_box_of_a_group_with_its_own_tick_or_subplot(figure, kws, closed, tmp_path):
    """Its box is on the tick, and its points were at a side, as if there were other groups there."""
    getattr(_Session(_results()), figure)(y_vars=[HEAT], hue='mode', out_dir=str(tmp_path), **kws)
    for ax in _last_figure().axes:
        centres = [(x.min() + x.max()) / 2 for patch in ax.patches if isinstance(patch, PathPatch)
                   for x in [patch.get_path().vertices[:, 0]]]
        points = [x for c in ax.collections for x in c.get_offsets()[:, 0]]
        assert centres == pytest.approx([round(x) for x in centres]) and points
        assert all(min(abs(x - centre) for centre in centres) < 0.101 for x in points)


@pytest.mark.parametrize('column', ['offset', 'mode'])
def test_the_points_of_the_distributions_are_on_their_category(column, closed, tmp_path):
    _Session(_results()).plot_parametric_distributions(x=column, y_vars=['Hours outside'], kind='box', hue='epw',
                                                       show_points=True, out_dir=str(tmp_path))
    ax = _last_figure().axes[0]
    drawn = sorted((round(float(x)), float(y)) for c in ax.collections for x, y in c.get_offsets())
    assert drawn == sorted((k % 3, 5000.0 + k) for k in range(12))


# ------------------------------------------------------------------------------------ scatter, lines, contour, density

def test_the_energy_of_the_legend_is_in_the_unit_of_the_axes(tmp_path):
    grid = _Session(_results()).plot_parametric_scatter(x='offset', y=COOL, hue=HEAT, out_dir=str(tmp_path))
    texts = [text.get_text() for text in grid._legend.get_texts()]
    assert grid._legend.get_title().get_text() == f'{HEAT} (kWh)'
    assert all(9 <= float(text) <= 22 for text in texts)


def test_a_trend_that_is_not_drawn_is_not_in_the_title(tmp_path, capsys):
    grid = _Session(_results()).plot_parametric_scatter(x='mode', y=HEAT, add_trend='linear', out_dir=str(tmp_path))
    assert not grid.ax.lines and 'Trend' not in grid.figure.get_suptitle()
    assert 'no trend line' in capsys.readouterr().out
    grid = _Session(_results()).plot_parametric_scatter(x='offset', y=HEAT, add_trend='linear', out_dir=str(tmp_path))
    assert grid.ax.lines and grid.figure.get_suptitle().endswith('Trend: linear')


@pytest.mark.parametrize('errorbar, bands', [(None, 0), (('ci', 95), 1)])
def test_the_lines_without_error_band(errorbar, bands, closed, tmp_path):
    _Session(_results()).plot_parametric_lines(x='offset', y_vars=[HEAT], hue=None, col=None, errorbar=errorbar,
                                               out_dir=str(tmp_path))
    assert len(_last_figure().axes[0].collections) == bands


def test_the_contour_is_that_of_the_mean_of_each_point(closed, tmp_path, capsys):
    """Two weather files with 10 and 90 at every point: neither of them, but 50, as in the heat map."""
    points = pd.DataFrame([(x, y) for x in (0.0, 1.0, 2.0) for y in (0.0, 1.0, 2.0)], columns=['x', 'y'])
    results = pd.concat([points.assign(z=10.0 + points['x'], epw='A'), points.assign(z=90.0 + points['x'], epw='B')],
                        ignore_index=True)
    _Session(results).plot_parametric_contour(x='x', y='y', z='z', out_dir=str(tmp_path))
    colour_bar = _last_figure().axes[1]
    assert 49 < colour_bar.get_ylim()[0] < 51 and 51 < colour_bar.get_ylim()[1] < 53
    assert '18 rows in 9 points' in capsys.readouterr().out
    # A panel for each one has no message and its own values
    _Session(results).plot_parametric_contour(x='x', y='y', z='z', col='epw', out_dir=str(tmp_path))
    assert 'rows in' not in capsys.readouterr().out
    assert [ax.get_title() for ax in _last_figure().axes[:2]] == ['epw=A', 'epw=B']


def _two_climates():
    """A grid of two parameters whose heating is 4 times higher in the first weather file (40 to 56, and 10 to 14)."""
    return pd.DataFrame([{'x': x, 'y': y, 'epw': epw, 'idf': 'm', HEAT: scale * (10 + x + y) * KWH, 'one': 5.0}
                         for epw, scale in (('Oslo', 4), ('Seville', 1)) for x in (0.0, 1.0, 2.0)
                         for y in (0.0, 1.0, 2.0)])


def _scale(ax):
    """Lowest and highest value of the colours of a panel, and the colour that a value has in it."""
    drawn = ax.collections[0]
    return (drawn.norm.vmin, drawn.norm.vmax), to_hex(drawn.to_rgba(12.0))


@pytest.mark.parametrize('method', ['plot_parametric_heatmap', 'plot_parametric_contour'])
def test_the_facets_have_one_colour_scale(method, closed, tmp_path):
    """Each facet had its own: the heating of Seville had the colours of that of Oslo, 4 times higher."""
    plot = getattr(_Session(_two_climates()), method)
    common = dict(x='x', y='y', z=HEAT, out_dir=str(tmp_path))

    plot(col='epw', **common)
    (oslo, seville, colour_bar) = _last_figure().axes
    assert (oslo.get_title(), seville.get_title()) == ('epw=Oslo', 'epw=Seville')
    assert _scale(oslo) == _scale(seville)
    ((low, high), _) = _scale(oslo)
    assert 5 <= low <= 10 and 56 <= high <= 60
    assert colour_bar.get_ylabel() == f'{HEAT} (kWh)' and colour_bar.get_ylim() == (low, high)
    # The bar is at the right of the panels, over none of them
    assert colour_bar.get_position().x0 > seville.get_position().x1

    plot(col='epw', share_color_scale=False, **common)
    figure = _last_figure()
    ranges = {ax.get_title(): _scale(ax)[0] for ax in figure.axes if 'epw=' in ax.get_title()}
    assert len(figure.axes) == 4  # each panel with its bar
    assert ranges['epw=Oslo'][0] >= 38 and ranges['epw=Seville'][1] <= 15

    # A panel without data (Oslo in the second row) does not count, and one panel only is drawn as with its own scale
    results = pd.concat([_two_climates(), _two_climates().query("epw == 'Seville'").assign(idf='n')])
    session = _Session(results)
    getattr(session, method)(col='epw', row='idf', **common)
    figure = _last_figure()
    assert len(figure.axes) == 5 and len({_scale(ax) for ax in figure.axes[:4] if ax.collections}) == 1
    getattr(session, method)(data_filter={'include': {'epw': 'Seville'}}, **common)
    assert len(_last_figure().axes) == 2 and _scale(_last_figure().axes[0])[0][1] <= 15


@pytest.mark.parametrize('method', ['plot_parametric_heatmap', 'plot_parametric_contour'])
def test_one_value_has_one_colour_in_all_the_facets(method, closed, tmp_path):
    getattr(_Session(_two_climates()), method)(x='x', y='y', z='one', col='epw', out_dir=str(tmp_path))
    figure = _last_figure()
    figure.canvas.draw()
    colours = {to_hex(colour) for ax in figure.axes[:2] for colour in ax.collections[0].to_rgba([5.0])}
    assert len(figure.axes) == 3 and len(colours) == 1
    (low, high) = figure.axes[2].get_ylim()
    assert low < 5 < high and high - low == pytest.approx(1.0, abs=0.2)


def test_the_limits_of_the_colours_given_by_the_user(closed, tmp_path):
    session = _Session(_two_climates())
    session.plot_parametric_heatmap(x='x', y='y', z=HEAT, col='epw', vmin=0, vmax=100, out_dir=str(tmp_path))
    assert [_scale(ax)[0] for ax in _last_figure().axes[:2]] == [(0, 100)] * 2
    assert _last_figure().axes[2].get_ylim() == (0, 100)
    session.plot_parametric_contour(x='x', y='y', z=HEAT, col='epw', levels=[0, 20, 40, 60], out_dir=str(tmp_path))
    assert [_scale(ax)[0] for ax in _last_figure().axes[:2]] == [(0, 60)] * 2


def test_the_density_of_the_same_group_and_of_a_single_value(closed, tmp_path):
    rng = np.random.default_rng(0)
    frames = [pd.DataFrame({'x': rng.normal(k, 1, 40), 'y': rng.normal(k, 1, 40), 'group': group, 'epw': epw})
              for k, (group, epw) in enumerate([('g1', 'A'), ('g2', 'A'), ('g2', 'B'), ('g3', 'B')])]
    frames.append(pd.DataFrame({'x': [1.0] * 5, 'y': [2.0] * 5, 'group': 'g1', 'epw': 'C'}))
    results = pd.concat(frames, ignore_index=True)
    _Session(results).plot_parametric_density_2d(x='x', y='y', kind='kde', hue='group', col='epw', fill=False,
                                                 out_dir=str(tmp_path))
    (legend,) = _last_figure().legends  # (that of all the panels)
    legend = {text.get_text(): to_hex(handle.get_color()) for text, handle in
              zip(legend.get_texts(), legend.legend_handles)}
    drawn = [{to_hex(contour.get_edgecolor()[0]) for contour in ax.collections} for ax in _last_figure().axes[:2]]
    assert len(set(legend.values())) == 3
    assert drawn == [{legend['g1'], legend['g2']}, {legend['g2'], legend['g3']}]
    single = _last_figure().axes[2]
    assert single.get_title() == 'epw=C\nFallback scatter (no density for these points)'
    assert single.collections[0].get_offsets().tolist() == [[1.0, 2.0]] * 5


def test_the_radar_with_more_groups_than_colours(closed, tmp_path):
    rng = np.random.default_rng(0)
    results = pd.DataFrame(rng.random((13, 3)), columns=['a', 'b', 'c']).assign(epw=[f'w{k}' for k in range(13)])
    _Session(results).plot_parametric_radar(metrics=['a', 'b', 'c'], out_dir=str(tmp_path))
    assert len({to_hex(line.get_color()) for line in _last_figure().axes[0].lines}) == 13


def test_the_radar_leaves_out_the_metrics_that_do_not_tell_the_groups_apart(closed, tmp_path, capsys):
    """Those without values were drawn as 0, and those with the same value in all the groups as 0.5."""
    results = pd.DataFrame({'epw': ['A', 'B', 'C'], 'heating': [1.0, 2.0, 3.0], 'cooling': [3.0, 1.0, 2.0],
                            'hours': [10.0, 30.0, np.nan], 'gas': np.nan, 'slope': [0.3, 0.1 + 0.2, 0.3]})
    session = _Session(results)

    table = session.plot_parametric_radar(metrics=['heating', 'gas', 'cooling', 'slope', 'hours'],
                                          out_dir=str(tmp_path))

    ax = _last_figure().axes[0]
    assert [text.get_text() for text in ax.get_xticklabels()] == ['heating\n(kWh)', 'cooling\n(kWh)', 'hours']
    np.testing.assert_allclose([line.get_ydata() for line in ax.lines],
                               [[0, 1, 0, 0], [0.5, 0, 1, 0.5], [1, 0.5, np.nan, 1]])
    assert "'gas' (without values), 'slope' (0.3 in all the groups)" in capsys.readouterr().out
    # They stay in the table that the method returns
    assert list(table.columns) == ['epw', 'heating', 'gas', 'cooling', 'slope', 'hours']
    with pytest.raises(ValueError, match=r"at least 3 metrics .* 'slope' \(0.3 in all the groups\)"):
        session.plot_parametric_radar(metrics=['heating', 'cooling', 'slope'], out_dir=str(tmp_path))
    session.outputs_param_simulation = results.iloc[:1]
    with pytest.raises(ValueError, match=r"in the groups of 'epw' \(1\)"):
        session.plot_parametric_radar(metrics=['heating', 'cooling', 'hours'], out_dir=str(tmp_path))


def test_the_default_metrics_of_the_radar_leave_out_the_variable_of_the_groups(closed, tmp_path):
    """Until 2026-12-31 pandas stopped the figure: "cannot insert custom_offset, already exists"."""
    rng = np.random.default_rng(2)
    results = pd.DataFrame({'custom_offset': [2.0, 2.0, 3.0, 3.0], 'epw': list('abab'), HEAT: rng.random(4) * KWH,
                            COOL: rng.random(4) * KWH, 'hours': [1.0, 2.0, 3.0, 5.0], 'peak': rng.random(4)})
    session = _Session(results)
    # With fewer than 3 columns of energy, the numeric ones, and one of them is that of the groups
    table = session.plot_parametric_radar(group_by='custom_offset', out_dir=str(tmp_path))
    assert list(table.columns) == ['custom_offset', HEAT, COOL, 'hours', 'peak']
    assert table['custom_offset'].tolist() == [2.0, 3.0] and table['hours'].tolist() == [1.5, 4.0]
    # With 3 or more, those of energy: the same with one of them
    session.outputs_param_simulation = results.assign(**{f'Electricity:{k}': rng.random(4) * KWH for k in 'ab'})
    table = session.plot_parametric_radar(group_by=HEAT, out_dir=str(tmp_path))
    assert list(table.columns) == [HEAT, COOL, 'Electricity:a', 'Electricity:b'] and len(table) == 4
    with pytest.raises(ValueError, match=r"'hours' is the variable of the groups \(group_by\)"):
        session.plot_parametric_radar(metrics=[HEAT, COOL, 'hours'], group_by='hours', out_dir=str(tmp_path))


@pytest.mark.parametrize('number', [3, 4, 5, 8])
def test_the_names_of_the_metrics_of_the_radar_are_outside_the_circle(number, closed, tmp_path):
    names = [f'Hours outside the comfort zone {k}' for k in range(number)]
    results = pd.DataFrame(np.random.default_rng(1).random((3, number)), columns=names).assign(epw=['A', 'B', 'C'])
    _Session(results).plot_parametric_radar(metrics=names, out_dir=str(tmp_path))
    figure = _last_figure()
    figure.canvas.draw()
    ax = figure.axes[0]
    (centre, edge) = ax.transData.transform([(0, 0), (0, 1)])
    title = ax.title.get_window_extent()
    for label in ax.get_xticklabels():
        box = label.get_window_extent()
        nearest = np.clip(centre, box.min, box.max)
        assert np.hypot(*(nearest - centre)) > np.hypot(*(edge - centre))
        assert not box.overlaps(title)


# ------------------------------------------------------------------------------------ the optimisation

def test_the_two_objectives_of_the_compromise_solutions_are_drawn(closed, tmp_path):
    configs = [{'method': 'topsis'}]
    sim = _optimisation(_front(), outputs=('Comfort hours', HEAT))
    sim.plot_best_compromise_solutions(mcdm_configs=configs, out_dir=str(tmp_path))
    ax = _last_figure().axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == (f'{HEAT} (kWh)', 'Comfort hours')
    assert ax.collections[1].get_offsets().tolist() == [[1, 100], [2, 50], [3, 10]]
    assert configs == [{'method': 'topsis'}]


@pytest.mark.parametrize('column, areas', [('share', [30, 120, 270]), ('hours', [30, 120, 270]),
                                           ('Total Energy', [75, 150, 225])])
def test_the_sizes_of_the_front_are_those_of_its_legend(column, areas, closed, tmp_path):
    _optimisation(_front()).plot_pareto_front(color_by='Total Energy', size_by=column, out_dir=str(tmp_path))
    (ax, colour_bar) = _last_figure().axes
    points = ax.collections[1]
    assert points.get_sizes().tolist() == pytest.approx(areas)
    legend = [(text.get_text(), handle.get_markersize() ** 2) for text, handle in
              zip(ax.get_legend().get_texts(), ax.get_legend().legend_handles) if '=' in text.get_text()]
    assert [area for _, area in legend] == pytest.approx(areas)
    # Energy in the unit of the axes, from the lowest to the highest value of the front
    assert colour_bar.get_ylabel() == 'Total Energy (kWh)' and colour_bar.get_ylim() == (1.0, 3.0)
    assert points.get_array().tolist() == [1.0, 2.0, 3.0]
    if column == 'Total Energy':
        assert [text for text, _ in legend] == [f'Total Energy (kWh) = {k}.00' for k in (1, 2, 3)]


def test_the_front_does_not_announce_columns_that_it_does_not_use(closed, tmp_path, capsys):
    _optimisation(_front()).plot_pareto_front(color_by='text', size_by='missing', out_dir=str(tmp_path))
    assert '\n' not in _last_figure().axes[0].get_title()
    assert [path.name for path in tmp_path.iterdir()] == ['plot_pareto_front_Seville.png']
    assert capsys.readouterr().out.count('ignored, it is not a numeric column') == 2


def _luminance(colour, alpha=1.0):
    """Relative luminance of a colour drawn on white (WCAG)."""
    rgb = alpha * np.array(to_rgb(colour)) + (1 - alpha)
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4) @ [0.2126, 0.7152, 0.0722]


@pytest.mark.parametrize('method', ['plot_pareto_front', 'plot_best_compromise_solutions'])
def test_the_dominated_solutions_are_seen_behind_the_front(method, closed, tmp_path):
    """Their contrast with the white of the figure was 1.1 to 1."""
    getattr(_optimisation(_front()), method)(out_dir=str(tmp_path))
    ax = _last_figure().axes[0]
    (dominated, front) = ax.collections[:2]
    assert dominated.get_offsets().tolist() == [[4, 40]] and len(front.get_offsets()) == 3
    ((*colour, alpha),) = dominated.get_facecolors()
    assert 1.05 / (_luminance(colour, alpha) + 0.05) >= 3
    # The front is larger and over them, and it is not grey
    assert front.get_sizes().min() > 2 * dominated.get_sizes().max() and front.get_zorder() > dominated.get_zorder()
    assert np.ptp(front.get_facecolors()[0][:3]) > 0.3 > np.ptp(colour)
    legend = dict(zip([text.get_text() for text in ax.get_legend().get_texts()], ax.get_legend().legend_handles))
    handle = legend['Dominated']
    drawn = handle.get_markerfacecolor() if hasattr(handle, 'get_markerfacecolor') else handle.get_facecolor()[0]
    assert to_hex(drawn) == to_hex(colour) and 'Pareto-optimal' in legend


def test_the_dominated_lines_of_the_parallel_coordinates_are_seen_behind_the_front(closed, tmp_path):
    """The front is over them whatever the order of the rows, and the legend is not on the lines."""
    _optimisation(_front().iloc[::-1]).plot_parallel_coordinates(out_dir=str(tmp_path))
    figure = _last_figure()
    ax = figure.axes[0]
    (dominated, *front) = ax.lines
    assert 1.05 / (_luminance(dominated.get_color(), dominated.get_alpha()) + 0.05) >= 1.5
    assert all(line.get_zorder() > dominated.get_zorder() and line.get_linewidth() > dominated.get_linewidth()
               for line in front)
    figure.canvas.draw()
    assert not ax.get_legend().get_window_extent().overlaps(ax.get_window_extent())


def test_the_colours_of_the_front_do_not_depend_on_red_and_green(closed, tmp_path):
    """The red and the green of the ends of the former scale have the same luminance: one colour for many readers."""
    _optimisation(_front()).plot_pareto_front(color_by='Comfort hours', out_dir=str(tmp_path))
    cmap = _last_figure().axes[0].collections[1].get_cmap()
    luminance = [_luminance(cmap(value)[:3]) for value in np.linspace(0, 1, 11)]
    assert luminance == sorted(luminance) and luminance[-1] - luminance[0] > 0.5


def test_the_methods_that_choose_the_same_solution_share_a_marker(closed, tmp_path):
    """The star of the first one was under the diamond of the second one."""
    front = _front().iloc[:3].assign(**{HEAT: np.array([1.0, 1.5, 9.0]) * KWH, COOL: np.array([9.0, 1.5, 1.0]) * KWH})
    configs = [{'method': 'knee_point'}, {'method': 'topsis'}, {'method': 'topsis', 'weights': [0.0, 1.0]}]
    _optimisation(front).plot_best_compromise_solutions(mcdm_configs=configs, out_dir=str(tmp_path))
    ax = _last_figure().axes[0]
    chosen = [c.get_offsets().tolist() for c in ax.collections[2:]]
    assert chosen == [[[1.5, 1.5]], [[9.0, 1.0]]]
    # No solution is dominated, and the legend does not say so
    assert [text.get_text() for text in ax.get_legend().get_texts()] == [
        'Pareto-optimal', 'knee_point, topsis', 'topsis_2']


def test_the_line_of_the_front_goes_from_left_to_right(closed, tmp_path):
    """Buildings of 10 and 100 m²: the order of the energy per m² is not that of the energy."""
    front = pd.DataFrame({'x': 1.0, HEAT: np.array([100, 150, 200, 250]) * KWH,
                          COOL: np.array([300, 250, 100, 50]) * KWH, 'pareto-optimal': True, 'epw': 'Seville',
                          'idf': ['small', 'big', 'big', 'small']})
    sim = _optimisation(front, area={'small': 10.0, 'big': 100.0})
    sim.plot_pareto_front(normalize_per_m2=True, out_dir=str(tmp_path))
    assert _last_figure().axes[0].lines[0].get_xdata().tolist() == [1.5, 2.0, 10.0, 25.0]
    # With a front for each building, a line for each one
    sim.outputs_optimisation.attrs['pareto_separate_by_idf'] = True
    sim.plot_pareto_front(out_dir=str(tmp_path))
    lines = _last_figure().axes[0].lines
    assert sorted(line.get_xdata().tolist() for line in lines) == [[100, 250], [150, 200]]


def test_the_pairwise_matrix_without_energy_and_with_repeated_labels(closed, tmp_path):
    results = pd.concat([_front(), _front()])  # the labels of the rows repeat
    _optimisation(results).plot_pairwise_scatter_matrix(out_dir=str(tmp_path))
    assert any(ax.get_ylabel() == 'Total HVAC Energy (kWh)' for ax in _last_figure().axes)
    own = plt.figure()
    closed.clear()
    _optimisation(_front().drop(columns=HEAT), outputs=(COOL,)).plot_pairwise_scatter_matrix(out_dir=str(tmp_path))
    figure = _last_figure()
    assert figure is not own and closed == [figure]
    assert not any('Energy' in ax.get_ylabel() for ax in figure.axes) and len(figure.axes) == 6


@pytest.mark.parametrize('method', ['plot_parallel_coordinates', 'plot_pairwise_scatter_matrix'])
def test_the_figures_of_the_optimisation_after_a_parametric_run(method, tmp_path):
    sim = _optimisation(None)
    sim.last_run_type = 'parametric'
    with pytest.raises(ValueError, match='needs the results of an optimisation'):
        getattr(sim, method)(out_dir=str(tmp_path))


def test_the_parallel_coordinates_of_a_text_parameter(closed, tmp_path):
    _optimisation(_front(), inputs=('x', 'text')).plot_parallel_coordinates(out_dir=str(tmp_path))
    ax = _last_figure().axes[0]
    assert [line.get_ydata().tolist() for line in ax.lines] == [
        pytest.approx([0, 0]), pytest.approx([0.5, 1 / 3]), pytest.approx([1, 2 / 3]), pytest.approx([0.75, 1])]
    assert ax.get_xticklabels()[1].get_text() == 'text\n(from 0 to 1: a, b, c, d)'
