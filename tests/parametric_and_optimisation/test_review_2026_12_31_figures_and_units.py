"""The units, the scales and the groups of the figures of the parametric module: small tables whose answer is known,
read back from the artists of each figure.

Review of 2026-12-31 of accim.parametric_and_optimisation; nothing is simulated.
"""
import warnings
from types import SimpleNamespace

import matplotlib
import numpy as np
import pandas as pd
import pytest

matplotlib.use('Agg')

import matplotlib.pyplot as plt
import seaborn as sns
from matplotlib.colors import to_hex, to_rgb
from matplotlib.figure import Figure
from matplotlib.markers import MarkerStyle
from matplotlib.patches import PathPatch

from accim.parametric_and_optimisation import plotting
from accim.parametric_and_optimisation.analysis import AnalysisMixin
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation
from accim.parametric_and_optimisation.summary import SummaryMixin

from .test_review_2026_12_29_parametric_figures import (  # noqa: F401 (closed is a fixture)
    COOL, HEAT, KWH, OPERATIVE, RMOT, _drawn_points, _front, _last_figure, _optimisation, _Session, closed)


@pytest.fixture(autouse=True)
def small_images(monkeypatch):
    """The images are saved with few pixels: what is read here are the artists."""
    save = Figure.savefig
    monkeypatch.setattr(Figure, 'savefig', lambda self, *args, **kwargs: save(self, *args, **{**kwargs, 'dpi': 40}))


# ------------------------------------------------------------------------------------ the unit of the loaded results

def _saved_and_loaded(sim, kind, path):
    """A new session with the results of another one, which were normalised and saved."""
    sim.normalize_outputs(df_types=[kind])
    new = OptimisationSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    new.building_floor_area = 100.0
    if kind == 'parametric':
        sim.outputs_param_simulation.to_csv(path, index=False)
        new.load_outputs_parametric(csv_path=str(path))
    else:
        sim.outputs_optimisation.to_csv(path, index=False)
        new.load_outputs_optimisation(csv_path=str(path), parameters_names=['x', 'z'], outputs_names=[HEAT, COOL])
    return new


@pytest.mark.parametrize('per_m2', [False, True])
def test_the_results_normalised_in_another_session_are_drawn_in_their_unit(per_m2, closed, tmp_path, capsys):
    """The state of the normalisation is not in the file, and the names of the columns are: 1 kWh/m2 was drawn as
    2.8e-07 kWh."""
    first = _optimisation(None)
    first.outputs_param_simulation = pd.DataFrame({
        'epw': 'Seville', 'setpoint': [20.0, 21.0], HEAT: [100 * KWH, 200 * KWH],
        f'{COOL} [J](Annual)': [300 * KWH, 400 * KWH]})
    sim = _saved_and_loaded(first, 'parametric', tmp_path / 'saved.csv')
    names = [f'{HEAT}_kWh/m2', f'{COOL} [kWh/m2](Annual)']
    assert list(sim.outputs_param_simulation)[-2:] == names
    # A column in J that the user adds to the table afterwards
    sim.outputs_param_simulation['Fans [J]'] = [500 * KWH, 600 * KWH]
    capsys.readouterr()
    drawn = {names[0]: ([1, 2], 'kWh/m2'), names[1]: ([3, 4], 'kWh/m2'),
             'Fans [J]': ([5, 6], 'kWh/m2') if per_m2 else ([500, 600], 'kWh')}
    for (name, (values, unit)) in drawn.items():
        grid = sim.plot_parametric_scatter(x='setpoint', y=name, normalize_per_m2=per_m2, out_dir=str(tmp_path))
        assert _drawn_points(grid.ax) == values and grid.ax.get_ylabel() == f'{name} ({unit})'
    assert capsys.readouterr().out.count('already normalized') == (2 if per_m2 else 0)
    # Normalised again: only the new column is converted
    sim.normalize_outputs(df_types=['parametric'])
    assert sim.outputs_param_simulation.iloc[:, -3:].to_numpy().tolist() == [[1, 3, 5], [2, 4, 6]]


def test_the_loaded_results_of_an_optimisation_are_drawn_in_their_unit(closed, tmp_path, capsys):
    sim = _saved_and_loaded(_optimisation(_front()), 'optimisation', tmp_path / 'saved.csv')
    of_front = [[0.01, 0.09], [0.02, 0.06], [0.03, 0.03]]
    capsys.readouterr()
    sim.plot_pareto_front(color_by=f'{HEAT}_kWh/m2', normalize_per_m2=True, out_dir=str(tmp_path))
    assert capsys.readouterr().out.count('already normalized') == 1
    (ax, colour_bar) = _last_figure().axes
    assert np.allclose(ax.collections[1].get_offsets(), of_front)
    assert (ax.get_xlabel(), ax.get_ylabel()) == (
        'Annual Heating Electricity (kWh/m2)', 'Annual Cooling Electricity (kWh/m2)')
    assert colour_bar.get_ylabel() == f'{HEAT}_kWh/m2 (kWh/m2)' and colour_bar.get_ylim() == pytest.approx((0.01, 0.03))
    sim.plot_best_compromise_solutions(mcdm_configs=[{'method': 'topsis'}], out_dir=str(tmp_path))
    ax = _last_figure().axes[0]
    assert np.allclose(ax.collections[1].get_offsets(), of_front)
    assert (ax.get_xlabel(), ax.get_ylabel()) == (f'{HEAT}_kWh/m2 (kWh/m2)', f'{COOL}_kWh/m2 (kWh/m2)')
    sim.plot_pairwise_scatter_matrix(out_dir=str(tmp_path))
    colour_bar = _last_figure().axes[-1]
    assert colour_bar.get_ylabel() == 'Total HVAC Energy (kWh/m2)'
    assert colour_bar.get_ylim() == pytest.approx((0.06, 0.1))


# ------------------------------------------------------------------------------------ the meters that are not energy

@pytest.mark.parametrize('names, energy', [
    # In m3, kg or L, as the .mtd files of the example files of EnergyPlus say
    (['Water:Facility', 'Water:Plant', 'Cooling:Water', 'General:Heating:MainsWater', 'RainWater:OnSiteWater',
      'Water Heater:WaterSystems:Water', 'CO2:Facility', 'Carbon Equivalent:Facility', 'ElectricityEmissions:CO2',
      'NaturalGasEmissions:PM2.5', 'Nuclear High:Facility', 'Water:Facility_time series'], False),
    (['Environmental Impact Electricity CO2 Emissions Mass', 'Cooling Tower Make Up Water Volume'], False),
    # In J
    (['Electricity:Facility', 'Heating:EnergyTransfer:Zone:OFFICE', 'WaterSystems:Electricity', 'FuelOilNo1:Facility',
      'Water Heater:WaterSystems:NaturalGas', 'ExteriorEquipment:Diesel', 'Diesel:Plant', 'SolarAir:HVAC',
      'Heating:DistrictHeatingWater', 'Electricity:Facility_time series'], True)])
def test_the_resource_of_a_meter_says_whether_it_is_energy(names, energy):
    assert {name: AnalysisMixin._is_energy_column(name) for name in names} == dict.fromkeys(names, energy)
    if ':' in names[0]:
        assert SummaryMixin()._detect_energy_columns_from_numeric(names) == (names if energy else [])


def test_the_water_and_the_emissions_are_drawn_and_saved_in_their_unit(closed, tmp_path):
    """30 m3 of water were drawn as 8.3e-06 kWh, and normalize_outputs() renamed them to kWh/m2."""
    sim = _optimisation(None)
    others = {'Water:Facility': [30.0, 40.0], 'CO2:Facility': [500.0, 600.0], 'Cooling:Water': [3.0, 4.0]}
    sim.outputs_param_simulation = pd.DataFrame(
        {'epw': 'Seville', 'setpoint': [20.0, 21.0], **others, COOL: [KWH, 2 * KWH]})
    for (name, values) in others.items():
        grid = sim.plot_parametric_scatter(x='setpoint', y=name, normalize_per_m2=True, out_dir=str(tmp_path))
        assert _drawn_points(grid.ax) == values and grid.ax.get_ylabel() == name
    # The first column of cooling is that of its electricity
    assert list(sim.plot_parametric_lines(x='setpoint', hue=None, col=None, out_dir=str(tmp_path))) == [COOL]
    sim.normalize_outputs(df_types=['parametric'])
    assert list(sim.outputs_param_simulation) == ['epw', 'setpoint', *others, f'{COOL}_kWh/m2']
    assert sim.outputs_param_simulation[list(others)].to_dict('list') == others


# ------------------------------------------------------------------------------------ the scales of colours

def test_the_colours_of_the_front_go_from_its_lowest_to_its_highest_value(closed, tmp_path):
    """The dominated solutions are grey: with one of 2000 h, the whole front was purple."""
    _optimisation(_front().assign(hours=[30.0, 33.5, 37.0, 2000.0])).plot_pareto_front(
        color_by='hours', out_dir=str(tmp_path))
    (ax, colour_bar) = _last_figure().axes
    assert colour_bar.get_ylim() == (30.0, 37.0)
    assert [to_hex(colour) for colour in ax.collections[1].get_facecolors()] == [
        to_hex(plt.get_cmap('viridis')(place)) for place in (0.0, 0.5, 1.0)]


@pytest.mark.parametrize('arguments, end', [
    ({'color_by': HEAT}, '_c_Heating_Electricity'),
    ({'color_by': HEAT, 'size_by': COOL}, '_c_Heating_Electricity_s_Cooling_Electricity'),
    ({'size_by': f'{HEAT}_kWh/m2'}, '_s_Heating_Electricity_kWh_m2')])
def test_the_image_of_a_front_coloured_by_a_meter_has_its_name(arguments, end, tmp_path):
    """With the ':' of a meter, Windows wrote an empty file without extension and hid the image in it, and with two of
    them it was an error; the '/' of a normalised column was taken for a folder."""
    _optimisation(_front().assign(**{f'{HEAT}_kWh/m2': [1.0, 2.0, 3.0, 4.0]})).plot_pareto_front(
        **arguments, out_dir=str(tmp_path))
    (image,) = tmp_path.iterdir()
    assert image.name == f'plot_pareto_front_Seville{end}.png' and image.read_bytes()[1:4] == b'PNG'


def _hexagons(ax):
    """``{count: colour}`` and the shape of the hexagons of a panel."""
    hexagons = ax.collections[0]
    return (dict(zip(hexagons.get_array().tolist(), map(to_hex, hexagons.get_facecolors()))),
            np.ptp(hexagons.get_paths()[0].vertices, axis=0))


def _two_clouds():
    """Hexagons of 8, 2 and 1 simulations in Oslo, and of 2 and 1 in Seville, whose values are nearer each other."""
    points = [('Oslo', 0, 0, 8), ('Oslo', 5, 5, 2), ('Oslo', 10, 10, 1), ('Seville', 0, 0, 2), ('Seville', 5, 5, 1)]
    return pd.DataFrame([{'epw': epw, 'u': float(u), 'v': float(v)} for (epw, u, v, n) in points for _ in range(n)])


def test_the_panels_of_hexagons_have_one_scale(closed, tmp_path):
    """The two simulations of the hexagon of Seville had the colour of the eight of that of Oslo."""
    _Session(_two_clouds()).plot_parametric_density_2d('u', 'v', col='epw', out_dir=str(tmp_path))
    figure = _last_figure()
    (oslo, seville, colour_bar) = figure.axes
    ((of_oslo, size), (of_seville, other_size)) = (_hexagons(oslo), _hexagons(seville))
    assert set(of_oslo) == {1, 2, 8} and of_seville == {count: of_oslo[count] for count in (1, 2)}
    assert size == pytest.approx(other_size)
    assert colour_bar.get_ylabel() == 'Count' and colour_bar.get_ylim() == (1, 8)
    assert all(tick == round(tick) for tick in colour_bar.get_yticks())
    # The bar is at the right of the panels, not over them
    assert min(colour_bar.get_position().x0 - ax.get_position().x1 for ax in (oslo, seville)) > 0


def test_the_panels_of_hexagons_can_have_a_scale_each(closed, tmp_path):
    _Session(_two_clouds()).plot_parametric_density_2d(
        'u', 'v', col='epw', share_color_scale=False, out_dir=str(tmp_path))
    (oslo, seville, *colour_bars) = _last_figure().axes
    assert [bar.get_ylim() for bar in colour_bars] == [(1, 8), (1, 2)]
    ((of_oslo, size), (of_seville, other_size)) = (_hexagons(oslo), _hexagons(seville))
    assert of_seville[2] == of_oslo[8] and size == pytest.approx(2 * other_size)


# ------------------------------------------------------------------------------------ the colours of the groups

# What a reader sees of a colour in linear RGB (Machado, Oliveira and Fernandes 2009, severity 1), and linear RGB to
# OKLab (Ottosson 2020)
_VISIONS = {
    'normal': np.eye(3),
    'protanopia': [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
    'deuteranopia': [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
    'tritanopia': [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]]}
_LMS = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
                 [0.0883024619, 0.2817188376, 0.6299787005]])
_OKLAB = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
                   [0.0259040371, 0.7827717662, -0.8086757660]])


def _distances(colours):
    """``{vision: (the smallest distance between neighbours, that between any two colours)}`` in OKLab, times 100."""
    rgb = np.array([to_rgb(colour) for colour in colours])
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    out = {}
    for (vision, matrix) in _VISIONS.items():
        lab = 100 * np.cbrt(np.clip(linear @ np.transpose(matrix), 0, 1) @ _LMS.T) @ _OKLAB.T
        distances = np.linalg.norm(lab[:, None] - lab[None], axis=2)
        out[vision] = (np.diagonal(distances, offset=1).min(), distances[np.triu_indices(len(rgb), 1)].min())
    return out


def _grouped(n=3):
    """Twelve simulations of each group, with the energy in kWh and two columns ('u', 'v') of random numbers."""
    rng = np.random.default_rng(1)
    return pd.DataFrame([
        {'epw': 'Seville', 'group': f'g{g:02d}', 'place': 'ab'[k % 2], 'offset': float(k % 4),
         'u': 3 * g + rng.normal(), 'v': rng.normal(), HEAT: (10 * g + k) * KWH, COOL: (100 - g + k) * KWH}
        for g in range(n) for k in range(12)])


def _grouped_hours(n=3):
    """A day of each group, with one temperature."""
    return pd.concat([pd.DataFrame({
        'group': f'g{g:02d}', 'epw': 'Seville', 'idf': 'm', 'hour': np.arange(1, 25), RMOT: 10.0 + np.arange(24),
        OPERATIVE: 20.0 + g + np.arange(24) / 48, 'datetime': pd.date_range('2023-01-01 01:00', periods=24, freq='h')})
        for g in range(n)], ignore_index=True)


def _legend(figure):
    """``{name of the group: its key}``"""
    legends = [*figure.legends, *(ax.get_legend() for ax in figure.axes if ax.get_legend())]
    return dict(zip([text.get_text() for text in legends[0].get_texts()], legends[0].legend_handles))


_HOURLY = dict(row=None, col=None, hue='group', value_tokens=['Operative'], filename='f.png')
_FIGURES = {
    'scatter': lambda session, **kws: session.plot_parametric_scatter(x='offset', y=HEAT, hue='group', **kws),
    'lines': lambda session, **kws: session.plot_parametric_lines(
        x='offset', y_vars=[HEAT], hue='group', col=None, errorbar=None, **kws),
    'ecdf': lambda session, **kws: session.plot_parametric_ecdf(x=HEAT, hue='group', **kws),
    'radar': lambda session, **kws: session.plot_parametric_radar(metrics=[HEAT, COOL, 'u'], group_by='group', **kws),
    'density': lambda session, **kws: session.plot_parametric_density_2d(
        'u', 'v', kind='kde', hue='group', levels=[0.2, 0.5, 0.8], **kws),
    'distributions': lambda session, **kws: session.plot_parametric_distributions(
        x='place', y_vars=[HEAT], hue='group', **kws),
    'boxplots': lambda session, **kws: session.plot_categorical_boxplots(y_vars=[HEAT], hue='group', **kws),
    'hourly scatter': lambda session, **kws: session.plot_hourly_scatter(**_HOURLY, **kws),
    'hourly lines': lambda session, **kws: session.plot_hourly_lines(**_HOURLY, **kws)}


def _draw(name, tmp_path, n=3, **kws):
    """The figure ``name`` of ``n`` groups."""
    _FIGURES[name](_Session(_grouped(n), _grouped_hours(n)), out_dir=str(tmp_path), **kws)
    return _last_figure()


COLOURS, MARKERS, DASHES = ['#0072b2', '#e69f00', '#009e73'], ['o', 's', '^'], [None, (4, 1.5), (1, 1)]
FILLS, HATCHES = [to_hex([0.2 + 0.8 * part for part in to_rgb(colour)]) for colour in COLOURS], [None, '//', '..']


@pytest.mark.parametrize('n', [4, 8, 12])
@pytest.mark.parametrize('name, normal, neighbours, any_two', [
    ('lines', 13.5, 9.5, 7.5), ('distributions', 11.8, 7.3, 4.6)])
def test_every_reader_tells_the_colours_of_the_groups_apart(name, normal, neighbours, any_two, n, closed, tmp_path):
    """The second and the third colour of before were at 0.7 from each other for a reader with protanopia, and with more
    than ten groups, neighbours at 4.5 for everyone. (The boxes and the violins have 20 % of white, and hatches.)"""
    keys = _legend(_draw(name, tmp_path, n))
    assert len(keys) == n
    distances = _distances([key.get_facecolor()[:3] if hasattr(key, 'get_facecolor') else key.get_color()
                            for key in keys.values()])
    assert distances['normal'][0] > 15.9 and distances['normal'][1] > normal
    for vision in ('protanopia', 'deuteranopia', 'tritanopia'):
        assert distances[vision][0] > neighbours and distances[vision][1] > any_two, vision


def test_more_groups_than_colours_and_markers(closed, tmp_path):
    keys = _legend(_draw('scatter', tmp_path, 30))
    assert len({to_hex(key.get_markerfacecolor()) for key in keys.values()}) == len(keys) == 30


# ------------------------------------------------------------------------------------ the second cue of the groups

def _dashes(artist):
    """The dashes of a line or of the edge of a box, in widths of the line; None if it is solid."""
    pattern = artist._unscaled_dash_pattern[1]
    return pattern and tuple(pattern)


def _look(line):
    """Colour, marker and dashes of a line."""
    marker = line.get_marker()
    return to_hex(line.get_color()), None if marker in ('None', '', None) else marker, _dashes(line)


@pytest.mark.parametrize('name, kws, markers, dashes', [
    ('lines', {}, MARKERS, [None] * 3), ('lines', {'dashes': True}, MARKERS, DASHES),
    ('lines', {'dashes': True, 'markers': False}, [None] * 3, DASHES), ('hourly lines', {}, [None] * 3, DASHES),
    ('ecdf', {}, [None] * 3, DASHES), ('radar', {}, MARKERS, [None] * 3)])
def test_the_lines_of_the_groups_have_a_marker_or_a_dash(name, kws, markers, dashes, closed, tmp_path):
    figure = _draw(name, tmp_path, **kws)
    expected = list(zip(COLOURS, markers, dashes))
    assert [_look(key) for key in _legend(figure).values()] == expected
    drawn = [_look(line) for line in figure.axes[0].lines if len(line.get_xdata())]
    assert len(drawn) == 3 and set(drawn) == set(expected)


@pytest.mark.parametrize('name, kws, number', [('scatter', {}, 12), ('hourly scatter', {'marker_size': 9}, 24)])
def test_the_points_of_the_groups_have_a_marker(name, kws, number, closed, tmp_path):
    figure = _draw(name, tmp_path, **kws)
    keys = _legend(figure).values()
    assert [(to_hex(key.get_markerfacecolor()), key.get_marker()) for key in keys] == list(zip(COLOURS, MARKERS))
    points = figure.axes[0].collections[0]
    for (colour, marker) in zip(COLOURS, map(MarkerStyle, MARKERS)):
        shape = marker.get_path().transformed(marker.get_transform()).vertices
        of_group = [k for (k, face) in enumerate(points.get_facecolors()) if to_hex(face) == colour]
        assert len(of_group) == number
        assert all(np.array_equal(points.get_paths()[k].vertices, shape) for k in of_group)


@pytest.mark.parametrize('name, kws, boxes', [
    ('distributions', {'kind': 'box'}, 2), ('distributions', {'kind': 'violin'}, 2),
    ('distributions', {'kind': 'boxen'}, 2), ('boxplots', {}, 1)])
def test_the_boxes_of_the_groups_have_a_hatch(name, kws, boxes, closed, tmp_path):
    figure = _draw(name, tmp_path, **kws)
    keys = _legend(figure).values()
    assert [(to_hex(key.get_facecolor()), key.get_hatch()) for key in keys] == list(zip(FILLS, HATCHES))
    ax = figure.axes[0]
    for (fill, hatch) in zip(FILLS, HATCHES):
        of_group = [artist for artist in [*ax.patches, *ax.collections] if any(
            np.allclose(face[:3], to_rgb(fill), atol=0.005) for face in np.atleast_2d(artist.get_facecolor()))]
        assert len(of_group) >= boxes and {artist.get_hatch() for artist in of_group} == {hatch}


@pytest.mark.parametrize('names', [(0.1, 0.25, 0.5), (1, 2, 3), (False, True)])
@pytest.mark.parametrize('kws', [{}, {'highlight_dict': {'place': 'a'}}])
def test_the_groups_that_are_numbers_have_their_key_in_the_boxplots(names, kws, closed, tmp_path):
    """The most usual parameters are numbers (the category, the comfort mode...), and seaborn left their keys blank."""
    results = _grouped(len(names))
    results['group'] = results['group'].map(dict(zip(results['group'].unique(), names)))
    grid = _Session(results).plot_categorical_boxplots(y_vars=[HEAT], hue='group', out_dir=str(tmp_path), **kws)
    keys = list(_legend(_last_figure()).items())[:len(names)]
    assert [name for (name, _) in keys] == [str(name) for name in names]
    assert [(to_hex(key.get_facecolor(), keep_alpha=True), key.get_hatch()) for (_, key) in keys] == [
        (f'{fill}ff', hatch) for (fill, hatch) in zip(FILLS, HATCHES[:len(names)])]
    boxes = [patch for patch in grid.ax.patches if isinstance(patch, PathPatch)]
    assert [(to_hex(box.get_facecolor()), box.get_hatch()) for box in boxes] == list(zip(FILLS, HATCHES))[:len(names)]


@pytest.mark.parametrize('fill', [True, False])
def test_the_density_of_a_group_without_values(fill, closed, tmp_path):
    """seaborn said that it "cannot be estimated (0 variance or perfect covariance)", which is not so."""
    results = _grouped()
    results.loc[results['group'] == 'g01', 'u'] = np.nan
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        _Session(results).plot_parametric_density_2d(
            'u', 'v', kind='kde', hue='group', fill=fill, out_dir=str(tmp_path))
    assert not [str(w.message) for w in caught if 'cannot be estimated' in str(w.message)]
    assert list(_legend(_last_figure())) == ['g00', 'g01', 'g02']


@pytest.mark.parametrize('name, in_the_file', [('wall: insulation', 'wall_ insulation'), ('U [W/m2K]', 'U [W_m2K]')])
def test_the_file_of_the_boxplots_of_a_parameter_of_the_user(name, in_the_file, closed, tmp_path):
    """With a ':' in its name, Windows hid the image in an empty file; with a '/', it was in a new folder."""
    _Session(_grouped().rename(columns={'group': name})).plot_categorical_boxplots(
        y_vars=[HEAT], hue=name, out_dir=str(tmp_path))
    [file] = tmp_path.iterdir()
    assert file.name == f'plot_categorical_boxplots_parametric__hue_{in_the_file}.png' and file.stat().st_size > 0


def test_the_boxplots_of_a_category_without_rows(closed, tmp_path):
    """The figure stopped with "list.index(x): x not in list"."""
    results = _grouped()
    results['group'] = pd.Categorical(results['group'])
    _Session(results).plot_categorical_boxplots(
        y_vars=[HEAT], hue='group', data_filter={'exclude': {'group': 'g01'}}, out_dir=str(tmp_path))
    figure = _last_figure()
    assert list(_legend(figure)) == ['g00', 'g02'] and len(_drawn_points(figure.axes[0])) == 24


def test_the_keys_of_a_legend_in_older_versions_of_matplotlib():
    assert plotting._legend_keys(SimpleNamespace(legendHandles=['key'])) == ['key']
    assert plotting._legend_keys(SimpleNamespace(legend_handles=['key'])) == ['key']
    assert plotting._legend_keys(None) == []


def test_the_groups_of_the_axis_have_no_hatch(closed, tmp_path):
    """The axis already gives their names."""
    figure = _draw('boxplots', tmp_path)
    assert any(patch.get_hatch() for patch in figure.axes[0].patches)
    _Session(_grouped()).plot_parametric_distributions(
        x='group', y_vars=[HEAT], hue='group', kind='box', out_dir=str(tmp_path))
    patches = _last_figure().axes[0].patches
    assert {to_hex(patch.get_facecolor()) for patch in patches} == set(FILLS)
    assert not any(patch.get_hatch() for patch in patches)


def _contours(ax):
    """Middle of each contour of a panel."""
    return {tuple(path.vertices.mean(axis=0).round(9)) for contour in ax.collections for path in contour.get_paths()
            if len(path.vertices)}


@pytest.mark.parametrize('fill', [False, True])
def test_the_densities_of_the_groups_have_a_dash(fill, closed, tmp_path):
    """That of their contours or, if they are filled, that of a dark outline; the contours are those of seaborn."""
    figure = _draw('density', tmp_path, fill=fill)
    ax = figure.axes[0]
    keys = _legend(figure).values()
    assert [to_hex(key.get_facecolor() if fill else key.get_color()) for key in keys] == COLOURS
    lines = [contour for contour in ax.collections if not fill or '#262626' in map(to_hex, contour.get_edgecolor())]
    drawn = [(contour.get_linestyle()[0][1], contour.get_linewidth()[0]) for contour in lines]
    assert [pattern and tuple(np.divide(pattern, width).round(6)) for (pattern, width) in drawn] == DASHES
    assert [_dashes(key) for key in keys] == DASHES
    reference = plt.figure().add_subplot()
    sns.kdeplot(data=_grouped(), x='u', y='v', hue='group', levels=[0.2, 0.5, 0.8], fill=fill, common_norm=False,
                ax=reference)
    assert _contours(reference) and _contours(reference) <= _contours(ax)


def test_each_method_of_the_compromise_solutions_has_its_marker(closed, tmp_path):
    """The ninth method had the marker and the colour of the first."""
    front = pd.DataFrame({'x': 0.5, 'z': 1.0, HEAT: np.arange(1.0, 13.0) * KWH, COOL: np.arange(12.0, 0.0, -1.0) * KWH,
                          'pareto-optimal': True, 'epw': 'Seville', 'idf': 'm'})
    sim = _optimisation(front)
    solutions = iter(range(12))
    sim.get_best_compromise_solution = lambda **kws: front.iloc[[next(solutions)]]
    sim.plot_best_compromise_solutions(
        mcdm_configs=[{'method': 'topsis', 'label': f'method {k}'} for k in range(12)], out_dir=str(tmp_path))
    chosen = _last_figure().axes[0].collections[2:]
    assert [points.get_label() for points in chosen] == [f'method {k}' for k in range(12)]
    assert len({points.get_paths()[0].vertices.tobytes() for points in chosen}) == 12
    assert len({to_hex(points.get_facecolor()[0]) for points in chosen}) == 12


def test_the_climates_of_the_robustness_analysis_have_a_marker_and_a_place(closed, tmp_path):
    class Evaluator:
        def __init__(self, epw):
            self.kwh = {'A.epw': 1.0, 'B.epw': 2.0, 'C.epw': 3.0}[epw]

        def df_apply(self, table, **kws):
            return table.assign(**{HEAT: self.kwh * KWH, COOL: 10 * KWH})

    sim = _optimisation(_front())
    sim.set_evaluator = lambda epw, out_dir, **kws: Evaluator(epw)
    sim.run_robustness_analysis(_front().iloc[:2], ['A.epw', 'B.epw', 'C.epw'], out_dir=str(tmp_path))
    ax = _last_figure().axes[0]
    climates = {points.get_label(): points for points in ax.collections if len(points.get_offsets())}
    assert [name[0] for name in climates] == [name[0] for name in _legend(_last_figure())] == ['A', 'B', 'C']
    assert [to_hex(points.get_facecolor()[0]) for points in climates.values()] == COLOURS
    assert len({points.get_paths()[0].vertices.tobytes() for points in climates.values()}) == 3
    # At the left, in the middle and at the right of the box of each solution
    for (points, across, kwh) in zip(climates.values(), (-0.15, 0.0, 0.15), (11, 12, 13)):
        assert np.allclose(points.get_offsets(), [[across, kwh], [1 + across, kwh]])


@pytest.mark.parametrize('empty', [['A.epw'], ['A.epw', 'B.epw']])
def test_climates_without_values_in_the_robustness_analysis(empty, closed, tmp_path):
    """The figure stopped after all the simulations, whose results were not written nor returned."""
    sim = _optimisation(_front())
    sim.set_evaluator = lambda epw, out_dir, **kws: SimpleNamespace(
        df_apply=lambda table, **kws: table.assign(**{HEAT: np.nan if epw in empty else 2 * KWH, COOL: 10 * KWH}))
    assert len(sim.run_robustness_analysis(_front().iloc[:2], ['A.epw', 'B.epw'], out_dir=str(tmp_path))) == 4
    files = {file.name for file in tmp_path.iterdir()}
    if len(empty) == 2:
        assert files == {'results_robustness.csv'}  # there is nothing to draw
        return
    assert files == {'plot_robustness_analysis.png', 'results_robustness.csv'}
    assert [name[0] for name in _legend(_last_figure())] == ['A', 'B']
    [of_b] = [points for points in _last_figure().axes[0].collections if len(points.get_offsets())]
    assert np.allclose(of_b.get_offsets(), [[0.15, 12.0], [1.15, 12.0]])


def test_the_kinds_of_points_of_the_mn_filter_are_told_apart(closed, tmp_path):
    """The simulations included and the models had the same marker, and nearly the same colour with protanopia."""
    sim = ParametricSimulation.__new__(ParametricSimulation)
    sim.set_mn_filter(drop_models=[55], add_models=[(0.33, 18.8)], verbose=False)
    grid = pd.DataFrame([(m, n) for m in (0.0, 0.3, 0.6) for n in (5.0, 10.0, 15.0, 20.0)],
                        columns=['custom_slope', 'custom_intercept'])
    inside = sim.mn_filter.contains(grid['custom_slope'], grid['custom_intercept'])
    (sim.parameters_values_df, sim.mn_filter_excluded_df) = (grid[inside], grid[~inside])
    sim.last_run_type = 'parametric'
    sim.plot_mn_filter(out_dir=str(tmp_path))
    keys = {name: key for (name, key) in _legend(_last_figure()).items() if name.startswith(('Simulation', 'Models'))}
    assert len({key.get_marker() for key in keys.values()}) == len(keys) == 5
    distances = _distances([key.get_markerfacecolor() for key in keys.values()])
    assert distances['normal'][1] > 17 and min(any_two for (_, any_two) in distances.values()) > 7.5


# ------------------------------------------------------------------------------------ what the user chooses

@pytest.mark.parametrize('marker_size, across', [(1.0, 4.0), (2.0, 8.0), (30.0, 8.0), (100.0, 10.0)])
def test_the_keys_of_the_hourly_scatter(marker_size, across, closed, tmp_path):
    """Four times the area of the points: with ``marker_size=30``, keys of 120 points covered the figure."""
    keys = _legend(_draw('hourly scatter', tmp_path, marker_size=marker_size)).values()
    assert [key.get_markersize() for key in keys] == [across] * 3
    # The points of less than 3 points across have no visible shape: a dot for all the groups, as before
    assert [key.get_marker() for key in keys] == (MARKERS if marker_size >= 9 else ['o'] * 3)


def test_the_style_of_the_user_is_kept(closed, tmp_path):
    keys = _legend(_draw('scatter', tmp_path, style='place'))
    assert [keys[name].get_marker() for name in ('g00', 'g01', 'g02')] == ['o'] * 3
    assert keys['a'].get_marker() != keys['b'].get_marker()
    # Of the hourly figures: the colours, the marker and the dash of the arguments for seaborn
    colours = ['#ff0000', '#00ff00', '#0000ff']
    keys = _legend(_draw('hourly scatter', tmp_path, marker_size=30, scatter_kws={'palette': colours, 'marker': 'D'}))
    assert [to_hex(key.get_markerfacecolor()) for key in keys.values()] == colours
    assert len({key.get_marker() for key in keys.values()}) == 1
    figure = _draw('hourly lines', tmp_path, line_kws={'palette': dict(zip(('g00', 'g01', 'g02'), colours)), 'ls': ':'})
    lines = [line for line in figure.axes[0].lines if len(line.get_xdata())]
    assert [to_hex(line.get_color()) for line in lines] == colours and {line.get_linestyle() for line in lines} == {':'}
    # A list with fewer colours than groups is completed, and does not begin again
    keys = _legend(_draw('hourly lines', tmp_path, line_kws={'palette': colours[:2]}))
    assert [to_hex(key.get_color()) for key in keys.values()][:2] == colours[:2]
    assert len({to_hex(key.get_color()) for key in keys.values()}) == 3
    # The colour cycle of matplotlib
    with plt.rc_context({'axes.prop_cycle': plt.cycler(color=colours)}):
        for name in ('lines', 'radar', 'ecdf'):
            assert [to_hex(key.get_color()) for key in _legend(_draw(name, tmp_path)).values()] == colours


@pytest.mark.parametrize('scatter_kws, names, markers', [
    ({'hue_order': ['g01', 'g00']}, ['g01', 'g00'], ['o'] * 2), ({'hue_order': None}, ['g00', 'g01', 'g02'], MARKERS),
    ({'hue_order': ['g02', 'g01', 'g00']}, ['g02', 'g01', 'g00'], MARKERS)])
def test_the_order_of_the_user_in_an_hourly_figure(scatter_kws, names, markers, closed, tmp_path):
    """Also one that leaves a group out, for which seaborn has no marker."""
    keys = _legend(_draw('hourly scatter', tmp_path, marker_size=30, scatter_kws=scatter_kws))
    assert list(keys) == names and [key.get_marker() for key in keys.values()] == markers


def test_a_single_group_and_a_scale_of_numbers_stay_as_they_were(closed, tmp_path):
    for (name, kws) in (('scatter', {}), ('lines', {}), ('hourly scatter', {'marker_size': 30}), ('hourly lines', {})):
        (key,) = _legend(_draw(name, tmp_path, 1, **kws)).values()
        assert to_hex(key.get_color() if 'lines' in name else key.get_markerfacecolor()) == '#1f77b4'
        assert key.get_linestyle() in ('-', 'None') and key.get_marker() in ('o', 'None', '')
    figure = _draw('distributions', tmp_path, 1, kind='box')
    assert not any(patch.get_hatch() for patch in figure.axes[0].patches)
    _Session(_grouped()).plot_parametric_scatter(x='u', y=HEAT, hue='offset', out_dir=str(tmp_path))
    points = _last_figure().axes[0].collections[0]
    assert len(points.get_paths()) == 1 and len({to_hex(colour) for colour in points.get_facecolors()}) == 4
