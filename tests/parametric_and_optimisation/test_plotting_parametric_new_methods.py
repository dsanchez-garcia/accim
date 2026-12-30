import os
import warnings

import matplotlib
import pandas as pd
import pytest
import seaborn as sns

matplotlib.use('Agg')

from accim.parametric_and_optimisation.main import ParametricSimulation
from accim.parametric_and_optimisation.plotting import PlottingMixin


class _DummyPlotSession(PlottingMixin):
    def __init__(self):
        self.outputs_normalized = False
        self.building_floor_area = 150.0
        self.epw_mapping_rules = {
            'city': {
                'seville': ['sev'],
                'sydney': ['syd'],
            }
        }
        self.idf_mapping_rules = {
            'building_type': {
                'residential': ['idf_A'],
                'office': ['idf_B'],
            }
        }
        self.outputs_param_simulation = self._build_df()
        self.outputs_optimisation = self.outputs_param_simulation.copy()

    @staticmethod
    def _build_df() -> pd.DataFrame:
        rows = []
        for idf_name in ['idf_A', 'idf_B']:
            building_type = 'residential' if idf_name == 'idf_A' else 'office'
            for epw_name in ['Seville.epw', 'Sydney.epw']:
                city = 'seville' if epw_name == 'Seville.epw' else 'sydney'
                for comf_stand in [0, 1, 2, 3]:
                    for hvac_mode in [0, 1, 2]:
                        rows.append(
                            {
                                'idf': idf_name,
                                'building_type': building_type,
                                'epw': epw_name,
                                'city': city,
                                'comfort_standard': comf_stand,
                                'hvac_mode': hvac_mode,
                                'performance': 'high' if comf_stand <= 1 else 'low',
                                'category': 80 + comf_stand,
                                'Heating:Electricity [J]': (
                                    12_000_000
                                    + 350_000 * comf_stand
                                    + 180_000 * hvac_mode
                                    + (200_000 if idf_name == 'idf_B' else 0)
                                ),
                                'Cooling:Electricity [J]': (
                                    9_000_000
                                    + 500_000 * comf_stand
                                    + 220_000 * hvac_mode
                                    + (300_000 if epw_name == 'Sydney.epw' else 0)
                                ),
                            }
                        )
        return pd.DataFrame(rows)


def test_plot_parametric_scatter_generates_png(tmp_path):
    sim = _DummyPlotSession()
    grid = sim.plot_parametric_scatter(
        x='comfort_standard',
        y='Heating:Electricity [J]',
        df_source='parametric',
        hue='epw',
        col='idf',
        add_trend='linear',
        normalize_per_m2=True,
        out_dir=str(tmp_path),
    )

    assert grid is not None
    assert any(tmp_path.glob('plot_parametric_scatter_*.png'))


def test_plot_parametric_scatter_filename_template_with_mapping_placeholders(tmp_path):
    sim = _DummyPlotSession()
    grid = sim.plot_parametric_scatter(
        x='comfort_standard',
        y='Heating:Electricity [J]',
        df_source='parametric',
        out_dir=str(tmp_path),
        filename_template='scatter_type-{building_type}_city-{city}.png',
        data_filter={
            'include': {
                'building_type': ['residential'],
                'city': ['seville'],
            }
        },
    )

    expected_path = tmp_path / 'scatter_type-residential_city-seville.png'
    assert grid is not None
    assert expected_path.exists()


def test_plot_parametric_lines_generates_pngs(tmp_path):
    sim = _DummyPlotSession()
    saved = sim.plot_parametric_lines(
        x='comfort_standard',
        y_vars=['Heating:Electricity [J]', 'Cooling:Electricity [J]'],
        df_source='parametric',
        hue='epw',
        col='idf',
        estimator='mean',
        errorbar=('ci', 95),
        normalize_per_m2=True,
        out_dir=str(tmp_path),
    )

    assert set(saved.keys()) == {'Heating:Electricity [J]', 'Cooling:Electricity [J]'}
    for output_path in saved.values():
        assert os.path.exists(output_path)


def test_plot_parametric_lines_filename_template_with_placeholders(tmp_path):
    sim = _DummyPlotSession()
    saved = sim.plot_parametric_lines(
        x='comfort_standard',
        y_vars=['Heating:Electricity [J]'],
        df_source='parametric',
        out_dir=str(tmp_path),
        filename_template='lines_{y_var}_{building_type}_{city}.png',
        data_filter={
            'include': {
                'building_type': ['office'],
                'city': ['sydney'],
            }
        },
    )

    expected_path = tmp_path / 'lines_Heating_Electricity_J_office_sydney.png'
    assert saved['Heating:Electricity [J]'] == str(expected_path)
    assert expected_path.exists()


def test_plot_parametric_lines_filename_template_duplicate_output_raises(tmp_path):
    sim = _DummyPlotSession()

    with pytest.raises(ValueError, match='duplicate output path'):
        sim.plot_parametric_lines(
            x='comfort_standard',
            y_vars=['Heating:Electricity [J]', 'Cooling:Electricity [J]'],
            df_source='parametric',
            out_dir=str(tmp_path),
            filename_template='lines_same_{building_type}_{city}.png',
            data_filter={
                'include': {
                    'building_type': ['residential'],
                    'city': ['seville'],
                }
            },
        )


def test_plot_parametric_heatmap_generates_png(tmp_path):
    sim = _DummyPlotSession()
    path = sim.plot_parametric_heatmap(
        x='comfort_standard',
        y='hvac_mode',
        z='Heating:Electricity [J]',
        df_source='parametric',
        col='idf',
        row='epw',
        normalize_per_m2=True,
        out_dir=str(tmp_path),
    )

    assert os.path.exists(path)


def test_plot_parametric_contour_generates_png(tmp_path):
    sim = _DummyPlotSession()
    path = sim.plot_parametric_contour(
        x='comfort_standard',
        y='hvac_mode',
        z='Cooling:Electricity [J]',
        df_source='parametric',
        col='idf',
        row='epw',
        normalize_per_m2=True,
        out_dir=str(tmp_path),
    )

    assert os.path.exists(path)


def test_plot_parametric_distributions_violin_and_boxen(tmp_path):
    sim = _DummyPlotSession()

    violin_saved = sim.plot_parametric_distributions(
        x='hvac_mode',
        y_vars=['Heating:Electricity [J]'],
        kind='violin',
        df_source='parametric',
        hue='epw',
        col='idf',
        normalize_per_m2=True,
        out_dir=str(tmp_path),
    )
    assert os.path.exists(violin_saved['Heating:Electricity [J]'])

    boxen_saved = sim.plot_parametric_distributions(
        x='hvac_mode',
        y_vars=['Cooling:Electricity [J]'],
        kind='boxen',
        df_source='parametric',
        hue='epw',
        col='idf',
        normalize_per_m2=True,
        out_dir=str(tmp_path),
    )
    assert os.path.exists(boxen_saved['Cooling:Electricity [J]'])


def test_plot_parametric_ecdf_generates_png(tmp_path):
    sim = _DummyPlotSession()
    path = sim.plot_parametric_ecdf(
        x='Heating:Electricity [J]',
        df_source='parametric',
        hue='epw',
        col='idf',
        normalize_per_m2=True,
        out_dir=str(tmp_path),
    )

    assert os.path.exists(path)


def test_plot_parametric_density2d_generates_pngs(tmp_path):
    sim = _DummyPlotSession()

    hexbin_path = sim.plot_parametric_density_2d(
        x='Heating:Electricity [J]',
        y='Cooling:Electricity [J]',
        kind='hexbin',
        df_source='parametric',
        col='idf',
        normalize_per_m2=True,
        out_dir=str(tmp_path),
    )
    assert os.path.exists(hexbin_path)

    kde_path = sim.plot_parametric_density_2d(
        x='Heating:Electricity [J]',
        y='Cooling:Electricity [J]',
        kind='kde',
        df_source='parametric',
        hue='epw',
        col='idf',
        normalize_per_m2=True,
        out_dir=str(tmp_path),
    )
    assert os.path.exists(kde_path)


def test_plot_parametric_radar_generates_png_and_returns_df(tmp_path):
    sim = _DummyPlotSession()
    agg_df = sim.plot_parametric_radar(
        metrics=['Heating:Electricity [J]', 'Cooling:Electricity [J]', 'comfort_standard'],
        group_by='performance',
        df_source='parametric',
        normalize_per_m2=True,
        out_dir=str(tmp_path),
    )

    assert not agg_df.empty
    assert any(tmp_path.glob('plot_parametric_radar_*.png'))


@pytest.mark.parametrize('hue_var', ['epw', 'idf'])
def test_plot_categorical_boxplots_hue_id_vars_regression(tmp_path, hue_var):
    sim = _DummyPlotSession()
    grid = sim.plot_categorical_boxplots(
        df_source='parametric',
        y_vars=['Heating:Electricity [J]'],
        hue=hue_var,
        show_points=False,
        out_dir=str(tmp_path),
    )

    assert grid is not None
    assert any(tmp_path.glob('plot_categorical_boxplots_*.png'))


def test_plot_categorical_boxplots_custom_col_order_without_row_order(tmp_path):
    sim = _DummyPlotSession()
    desired_city_order = ['sydney', 'seville']

    grid = sim.plot_categorical_boxplots(
        df_source='parametric',
        y_vars=['Heating:Electricity [J]'],
        col='city',
        row='building_type',
        hue='performance',
        show_points=False,
        out_dir=str(tmp_path),
        subplot_order_mode='custom',
        subplot_order_custom={'col': desired_city_order},
    )

    expected_row_order = (
        sim.outputs_param_simulation['building_type']
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    assert grid is not None
    assert list(grid.col_names) == desired_city_order
    assert list(grid.row_names) == expected_row_order


def test_plot_categorical_boxplots_filename_template_with_mapping_placeholders(tmp_path):
    sim = _DummyPlotSession()

    grid = sim.plot_categorical_boxplots(
        df_source='parametric',
        y_vars=['Heating:Electricity [J]'],
        row='building_type',
        col='city',
        show_points=False,
        out_dir=str(tmp_path),
        filename_template='boxplot_type-{building_type}_city-{city}.png',
        data_filter={
            'include': {
                'building_type': ['residential'],
                'city': ['seville'],
            }
        },
    )

    expected_path = tmp_path / 'boxplot_type-residential_city-seville.png'
    assert grid is not None
    assert expected_path.exists()


def test_plot_categorical_boxplots_without_hue_passes_no_palette_without_hue(tmp_path):
    # seaborn 0.13 deprecates a palette without hue (FutureWarning, removed in 0.14).
    sim = _DummyPlotSession()

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        grid = sim.plot_categorical_boxplots(
            df_source='parametric',
            col='city',
            show_points=True,
            highlight_dict={'hvac_mode': [2]},
            out_dir=str(tmp_path),
        )

    assert not [w for w in caught if 'palette' in str(w.message)]
    # Each energy type keeps its own colour of the palette, as before.
    box_colours = {tuple(patch.get_facecolor()) for patch in grid.axes.flat[0].patches}
    assert len(box_colours) == 2


def _record_saved_grids(monkeypatch):
    """List of the seaborn grids that the plotting methods save."""
    saved = []
    original_savefig = sns.FacetGrid.savefig

    def savefig(self, *args, **kwargs):
        saved.append(self)
        return original_savefig(self, *args, **kwargs)

    monkeypatch.setattr(sns.FacetGrid, 'savefig', savefig)
    return saved


def _suptitle_gap(grid):
    """Pixels between the top of the facet titles and the bottom of the suptitle (< 0: overlap)."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    fig = grid.figure
    # The plotting methods close their figures, and matplotlib 3.11 leaves a closed figure without the canvas of
    # its backend ('FigureCanvasBase' has no renderer): it gets one to measure its texts
    FigureCanvasAgg(fig)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    facet_titles_top = max(ax.title.get_window_extent(renderer).y1 for ax in grid.axes.flat if ax.get_title())
    return fig._suptitle.get_window_extent(renderer).y0 - facet_titles_top


# A fixed subplots_adjust(top=0.9) left too little room above one short row of facets.
@pytest.mark.parametrize(
    ('method', 'kwargs'),
    [
        ('plot_categorical_boxplots', {'y_vars': ['Heating:Electricity [J]', 'Cooling:Electricity [J]'], 'hue': 'performance', 'show_points': False}),
        ('plot_parametric_scatter', {'x': 'comfort_standard', 'y': 'Heating:Electricity [J]', 'hue': 'performance'}),
        ('plot_parametric_lines', {'x': 'comfort_standard', 'y_vars': ['Heating:Electricity [J]'], 'hue': 'performance'}),
        ('plot_parametric_distributions', {'x': 'hvac_mode', 'y_vars': ['Heating:Electricity [J]']}),
        ('plot_parametric_ecdf', {'x': 'Heating:Electricity [J]', 'hue': 'performance'}),
    ],
)
def test_grid_plots_suptitle_does_not_overlap_facet_titles(tmp_path, monkeypatch, method, kwargs):
    saved = _record_saved_grids(monkeypatch)
    sim = _DummyPlotSession()

    getattr(sim, method)(df_source='parametric', col='city', height=3, out_dir=str(tmp_path), **kwargs)

    assert len(saved) == 1
    assert _suptitle_gap(saved[0]) > 0


def test_plot_categorical_boxplots_highlight_legend_keeps_subplots_right(tmp_path):
    sim = _DummyPlotSession()

    grid = sim.plot_categorical_boxplots(
        df_source='parametric',
        y_vars=['Heating:Electricity [J]', 'Cooling:Electricity [J]'],
        col='city',
        hue='performance',
        highlight_dict={'hvac_mode': [2]},
        subplots_right=0.75,
        show_points=False,
        height=3,
        out_dir=str(tmp_path),
    )

    assert grid.figure.subplotpars.right == pytest.approx(0.75)
    assert _suptitle_gap(grid) > 0


def test_plot_methods_resolve_column_renamed_by_normalize_outputs(tmp_path):
    """Reproduces the user-reported KeyError.

    After `normalize_outputs()` renames an energy column (e.g.
    'Electricity:HVAC' -> 'Electricity:HVAC_kWh/m2'), plotting calls that
    still reference the ORIGINAL column name must keep working thanks to
    `PlottingMixin._resolve_plot_axis_column`, instead of raising KeyError.
    """
    sim = ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=None, bypass_add_accis=True)
    sim.building_floor_area = 100.0
    sim.outputs_param_simulation = pd.DataFrame({
        'custom_offset': [1.0, 2.0, 3.0, 4.0],
        'Electricity:HVAC': [10_000_000.0, 12_000_000.0, 9_000_000.0, 11_000_000.0],
        'epw': ['Present', 'Present', 'Future', 'Future'],
        'idf': ['bldg'] * 4,
    })

    assert 'Electricity:HVAC' in sim.outputs_param_simulation.columns

    sim.normalize_outputs(df_types=['parametric'])

    # normalize_outputs() renamed the column: this is what caused the
    # KeyError when the rest of the script kept using the original name.
    assert 'Electricity:HVAC' not in sim.outputs_param_simulation.columns
    assert 'Electricity:HVAC_kWh/m2' in sim.outputs_param_simulation.columns

    # groupby with the resolved name still works (sanity check on the data).
    described = sim.outputs_param_simulation.groupby('epw')['Electricity:HVAC_kWh/m2'].describe()
    assert len(described) == 2

    # Plotting methods called with the ORIGINAL (pre-normalization) column
    # name must resolve it automatically instead of raising KeyError.
    grid = sim.plot_parametric_scatter(
        x='custom_offset', y='Electricity:HVAC', df_source='parametric',
        hue='epw', out_dir=str(tmp_path),
    )
    assert grid is not None

    ecdf_path = sim.plot_parametric_ecdf(
        x='Electricity:HVAC', df_source='parametric', out_dir=str(tmp_path),
    )
    assert ecdf_path

    saved = sim.plot_parametric_distributions(
        x='epw', y_vars=['Electricity:HVAC'], df_source='parametric',
        out_dir=str(tmp_path),
    )
    assert len(saved) > 0


