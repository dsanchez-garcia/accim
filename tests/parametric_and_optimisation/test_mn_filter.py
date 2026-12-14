"""Tests for the m-n filter of custom adaptive models (set_mn_filter, MNFilter)."""

import os

import matplotlib
import numpy as np
import pandas as pd
import pytest

matplotlib.use('Agg')

from accim.parametric_and_optimisation.main import ParametricSimulation
from accim.parametric_and_optimisation.mn_filter import (
    _REVIEW_MODELS,
    MNFilter,
    MNFilterMapping,
    review_models,
)
from besos.parameters import Parameter, RangeParameter
from besos.problem import Problem


def test_review_models_band():
    models = review_models()
    assert len(models) == 56
    band = MNFilter.from_data()
    assert band.slope == pytest.approx(-0.041317, abs=1e-6)
    assert band.intercept == pytest.approx(1.061322, abs=1e-6)
    # The bounds pass through the models farthest below (Li et al. [61]) and above (Ge et al. [62]).
    assert band.offset_lower == pytest.approx(0.1516, abs=1e-4)
    assert band.offset_upper == pytest.approx(0.1631, abs=1e-4)
    assert band.contains(models['m'], models['n']).all()


def test_symmetric_offset_on_grid():
    band = MNFilter.from_data(offset=0.17)
    grid = pd.DataFrame(
        [(m, n) for m in np.round(np.arange(0.0, 0.71, 0.1), 2) for n in np.arange(5.0, 22.6, 2.5)],
        columns=['m', 'n'],
    )
    inside = band.contains(grid['m'], grid['n'])
    assert inside.sum() == 26
    assert band.contains(m=0.7, n=5.0)
    assert not band.contains(m=0.7, n=22.5)
    assert not band.contains(m=0.0, n=5.0)


def test_offset_tuple_and_errors():
    band = MNFilter.from_data(offset=(0.1, 0.2))
    assert (band.offset_lower, band.offset_upper) == (0.1, 0.2)
    with pytest.raises(ValueError):
        MNFilter.from_data(offset='widest')
    with pytest.raises(ValueError):
        MNFilter.from_data(data=pd.DataFrame({'m': [0.3, 0.4]}))


def test_n_bounds_match_m_bounds():
    band = MNFilter.from_data()
    m = np.linspace(0.0, 0.7, 15)
    n_low, n_high = band.n_bounds(m)
    m_lower_at_n_low, _ = band.m_bounds(n_low)
    _, m_upper_at_n_high = band.m_bounds(n_high)
    assert np.allclose(m_lower_at_n_low, m)
    assert np.allclose(m_upper_at_n_high, m)


def test_mapping_keeps_every_candidate_inside():
    band = MNFilter.from_data()
    band.check_ranges(0.0, 0.7, 5.0, 22.5)
    mapping = MNFilterMapping(band.to_dict(), m_index=0, n_index=1, n_min=5.0, n_max=22.5)
    rng = np.random.default_rng(1)
    for m, n_raw in zip(rng.uniform(0.0, 0.7, 500), rng.uniform(5.0, 22.5, 500)):
        mapped = mapping.map_inputs([m, n_raw, 3.0])
        assert mapped[0] == m and mapped[2] == 3.0
        assert 5.0 - 1e-9 <= mapped[1] <= 22.5 + 1e-9
        assert band.contains(m, mapped[1])
    low, high = band.feasible_n_interval(0.35, 5.0, 22.5)
    assert band.map_n(0.35, 5.0, 5.0, 22.5) == pytest.approx(float(low))
    assert band.map_n(0.35, 22.5, 5.0, 22.5) == pytest.approx(float(high))
    assert band.map_n(0.35, 10.0, 5.0, 22.5) < band.map_n(0.35, 12.0, 5.0, 22.5)


def test_check_ranges_rejects_empty_band():
    band = MNFilter.from_data()
    with pytest.raises(ValueError):
        band.check_ranges(0.0, 0.7, 5.0, 8.0)


def test_sampling_plan_is_filtered():
    sim = ParametricSimulation.__new__(ParametricSimulation)
    sim.mn_filter = MNFilter.from_data()
    sim.parameters_values_df = pd.DataFrame({
        'custom_slope': [0.31, 0.7, 0.0, 0.5],
        'custom_intercept': [17.8, 22.5, 5.0, 12.0],
        'custom_offset': [2.0, 2.0, 2.0, 2.0],
    })
    sim._apply_mn_filter_to_samples('test')
    assert sim.parameters_values_df[['custom_slope', 'custom_intercept']].values.tolist() == [[0.31, 17.8], [0.5, 12.0]]
    assert len(sim.mn_filter_excluded_df) == 2
    with pytest.raises(ValueError):
        sim._filter_plan_by_mn_filter(
            pd.DataFrame({'custom_slope': [0.7], 'custom_intercept': [22.5]}), context='test',
        )


def test_review_models_ids_and_copies():
    models = review_models()
    assert models.index.name == 'id'
    assert list(models.index) == list(range(56))
    models.loc[0, 'm'] = 99.0  # Editing the copy leaves the review list unchanged.
    assert review_models().loc[0, 'm'] == pytest.approx(0.534)
    assert len(_REVIEW_MODELS) == 56
    band = MNFilter.from_data()
    assert set(band.data['origin']) == {'review'} and band.removed_data.empty


def test_drop_models_by_id_and_author():
    band = MNFilter.from_data(drop_models=[17, 'rijal et al. [78]'])
    assert sorted(band.removed_data.index) == [12, 13, 14, 17]
    assert 17 not in band.data.index and len(band.data) == 52
    # Li et al. [61] was the model farthest below the line, so the band narrows below.
    assert band.offset_lower < MNFilter.from_data().offset_lower
    expected = MNFilter.from_data(data=review_models().drop(index=[12, 13, 14, 17]))
    assert band.slope == pytest.approx(expected.slope)
    assert band.intercept == pytest.approx(expected.intercept)
    assert band.offset_lower == pytest.approx(expected.offset_lower)
    assert band.offset_upper == pytest.approx(expected.offset_upper)
    assert '4 removed' in band.source
    assert 'Models removed: 12: Rijal et al. [78]' in band.describe()
    assert MNFilter.from_data(drop_models=17).removed_data.index.tolist() == [17]
    with pytest.raises(ValueError):
        MNFilter.from_data(drop_models=[56])
    with pytest.raises(ValueError):
        MNFilter.from_data(drop_models=['Rijal et al.'])
    with pytest.raises(TypeError):
        MNFilter.from_data(drop_models=[True])


def test_add_models_formats():
    band = MNFilter.from_data(add_models=[
        {'author': 'Model A', 'year': 2024, 'mode': 'MM', 'm': 0.33, 'n': 18.8},
        (0.5, 13.0),
        ('Model C', 2025, 'NV', 0.6, 11.0),
    ])
    added = band.data[band.data['origin'] == 'added']
    assert list(added.index) == [56, 57, 58]
    assert list(added['author']) == ['Model A', 'Added model 2', 'Model C']
    assert len(band.data) == 59 and band.removed_data.empty
    m = np.r_[review_models()['m'].to_numpy(), [0.33, 0.5, 0.6]]
    n = np.r_[review_models()['n'].to_numpy(), [18.8, 13.0, 11.0]]
    slope, intercept = np.polyfit(n, m, 1)
    assert band.slope == pytest.approx(slope)
    assert band.intercept == pytest.approx(intercept)
    single = MNFilter.from_data(add_models={'m': 0.33, 'n': 18.8})
    frame = MNFilter.from_data(add_models=pd.DataFrame({'m': [0.33], 'n': [18.8]}))
    assert single.slope == pytest.approx(frame.slope)
    assert 'Models added: 56: Added model 1' in single.describe()
    assert MNFilter.from_data(add_models=[], drop_models=[]).describe() == MNFilter.from_data().describe()
    with pytest.raises(ValueError):
        MNFilter.from_data(add_models=[{'m': 0.3}])
    with pytest.raises(ValueError):
        MNFilter.from_data(add_models=[(0.3, 18.0, 2.0)])
    with pytest.raises(ValueError):
        MNFilter.from_data(add_models=[{'m': 'high', 'n': 18.0}])


def test_models_table_residuals():
    band = MNFilter.from_data(drop_models=['Ge et al. [62]'], add_models=[(0.33, 18.8)])
    table = band.models_table()
    assert len(table) == 57 and int((~table['used']).sum()) == 1
    used = table[table['used']]
    assert band.offset_lower == pytest.approx(-used['residual'].min())
    assert band.offset_upper == pytest.approx(used['residual'].max())
    # Ge et al. [62] set the upper bound; once removed, it lies above the new band.
    assert not band.contains(table.loc[23, 'm'], table.loc[23, 'n'])


def test_set_mn_filter_add_and_drop_models(tmp_path):
    sim = ParametricSimulation.__new__(ParametricSimulation)
    band = sim.set_mn_filter(drop_models=[55], add_models=[(0.33, 18.8)], verbose=False)
    assert band is sim.mn_filter
    assert band.removed_data.index.tolist() == [55]
    assert band.data.loc[56, 'origin'] == 'added'
    assert review_models().shape == (56, 5)
    path = sim.plot_mn_filter(out_dir=str(tmp_path))
    assert os.path.isfile(path)
    path_hidden = sim.plot_mn_filter(out_dir=str(tmp_path / 'hidden'), show_removed_models=False)
    assert os.path.isfile(path_hidden)


def test_sample_inside_is_uniform_over_the_band():
    band = MNFilter.from_data()
    rng = np.random.default_rng(3)
    u = rng.uniform(size=(20000, 2))
    m, n = band.sample_inside(u[:, 0], u[:, 1], 0.0, 0.7, 5.0, 22.5)
    assert band.contains(m, n).all()
    assert m.min() >= 0.0 and m.max() <= 0.7
    assert n.min() >= 5.0 - 1e-9 and n.max() <= 22.5 + 1e-9
    # Same distribution as drawing in the ranges and discarding the pairs outside the band.
    box = rng.uniform(size=(200000, 2)) * [0.7, 17.5] + [0.0, 5.0]
    kept = box[band.contains(box[:, 0], box[:, 1])]
    assert m.mean() == pytest.approx(kept[:, 0].mean(), abs=0.01)
    assert n.mean() == pytest.approx(kept[:, 1].mean(), abs=0.1)
    assert np.mean(m < 0.2) == pytest.approx(np.mean(kept[:, 0] < 0.2), abs=0.015)
    assert np.mean(n > 20.0) == pytest.approx(np.mean(kept[:, 1] > 20.0), abs=0.015)
    # The corners of the unit square go to the ends of the band within the ranges.
    m_end, n_end = band.sample_inside([0.0, 1.0], [0.0, 1.0], 0.0, 0.7, 5.0, 22.5)
    assert band.contains(m_end, n_end).all()
    with pytest.raises(ValueError):
        band.sample_inside([0.5], [0.5], 0.0, 0.1, 5.0, 8.0)  # The band does not reach this box.


def _custom_model_session(m_range=(0.0, 0.7), n_range=(5.0, 22.5)):
    sim = ParametricSimulation.__new__(ParametricSimulation)
    sim.problem = Problem(inputs=[
        Parameter(value_descriptors=RangeParameter(*m_range, name='custom_slope')),
        Parameter(value_descriptors=RangeParameter(*n_range, name='custom_intercept')),
        Parameter(value_descriptors=RangeParameter(1.0, 5.0, name='custom_offset')),
    ], outputs=['out'])
    sim.descriptors_has_range = True
    return sim


def test_sampling_lhs_draws_inside_the_band():
    sim = _custom_model_session()
    sim.set_mn_filter(verbose=False)
    sim.sampling_lhs(num_samples=40)
    df = sim.parameters_values_df
    assert len(df) == 40 and len(sim.mn_filter_excluded_df) == 0
    assert sim.mn_filter.contains(df['custom_slope'], df['custom_intercept']).all()
    # The other parameters keep the Latin hypercube: one sample per stratum.
    strata = np.floor((df['custom_offset'].to_numpy() - 1.0) / 4.0 * 40).astype(int)
    assert sorted(strata) == list(range(40))
    sim.sampling_lhs(num_samples=40, mn_filter_mode='exclude')
    assert len(sim.parameters_values_df) + len(sim.mn_filter_excluded_df) == 40
    assert len(sim.mn_filter_excluded_df) > 0
    with pytest.raises(ValueError):
        sim.sampling_lhs(num_samples=5, mn_filter_mode='other')


def _worker_without_energyplus(idf_path, epw, epwname, idf_basename, out_dir, problem_names_inputs,
                               problem_names_outputs, output_specs, add_output_specs, add_output_names, row_dict,
                               keep_dirs, keep_input, sim_files_extensions=None, sim_files_policy='keep', **arguments):
    """A worker of the parametric simulations that simulates nothing."""
    result = {'out': float(row_dict['custom_slope']) + 2 * float(row_dict['custom_offset']), 'epw': epwname,
              'idf': idf_basename}
    if keep_input:
        result.update(row_dict)
    return result


@pytest.mark.filterwarnings('ignore:Call to deprecated function:DeprecationWarning')  # besos, of Problem.inputs
@pytest.mark.parametrize('method, rows', [('sobol', 8 * (2 * 3 + 2)), ('morris', 4 * (3 + 1))])
def test_the_plans_of_sobol_and_morris_are_simulated_whole(tmp_path, monkeypatch, method, rows):
    """The plans of the sensitivity analysis are not filtered: not at their sampling, and neither when the filter is
    set after it, nor by run_parametric_simulation (which dropped their rows outside the band before accim 1.2.0, so
    that the results were not those of the plan)."""
    pytest.importorskip('SALib')
    import accim.parametric_and_optimisation.main as main_module

    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker_without_energyplus)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.chdir(tmp_path)
    sim = ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=None, bypass_add_accis=True)
    sim.problem = _custom_model_session().problem
    sim.descriptors_has_range = True

    def draw():
        if method == 'sobol':
            sim.sampling_sobol(num_samples=8, seed=1)
        else:
            sim.sampling_morris(num_samples=4, num_levels=4, seed=1)

    # The filter set before the sampling: the plan is whole, with a warning
    sim.set_mn_filter(verbose=False)
    with pytest.warns(UserWarning, match=f'sampling_{method}: the m-n filter is not applied'):
        draw()
    plan = sim.parameters_values_df.copy()
    pairs = ['custom_slope', 'custom_intercept']
    outside = int((~np.asarray(sim.mn_filter.contains(plan[pairs[0]], plan[pairs[1]]), dtype=bool)).sum())
    assert len(plan) == rows and 0 < outside < rows
    # The filter set after the sampling: the plan is still whole
    with pytest.warns(UserWarning, match=f'set_mn_filter: the m-n filter is not applied to the plan of '
                                         f'sampling_{method}'):
        sim.set_mn_filter(verbose=False)
    assert sim.parameters_values_df.equals(plan) and sim.mn_filter_excluded_df is None
    # ... and all its rows are simulated, those outside the band too
    with pytest.warns(UserWarning, match=f'run_parametric_simulation: the m-n filter is not applied to the plan of '
                                         f'sampling_{method}'):
        results = sim.run_parametric_simulation(out_dir=str(tmp_path / 'results'), processes=1, keep_dirs=False,
                                                keep_input=True)
    assert len(results) == rows and np.allclose(results[pairs].astype(float), plan[pairs])
    # Their sensitivity analysis is that of the plan: the intercept does not change the output
    indices = sim.run_sensitivity_analysis(seed=1)['out']
    importance = dict(zip(plan.columns[:3], indices['ST' if method == 'sobol' else 'mu_star']))
    assert importance['custom_offset'] > importance['custom_slope'] > importance['custom_intercept']
    assert importance['custom_intercept'] == pytest.approx(0.0, abs=1e-9)
    # The same rows as a plan that does not say its sampling are filtered, as those of the other plans
    bare = pd.DataFrame(plan.to_numpy(), columns=list(plan.columns))
    filtered = sim.run_parametric_simulation(out_dir=str(tmp_path / 'filtered'), df=bare, processes=1,
                                             keep_dirs=False, keep_input=True)
    assert len(filtered) == rows - outside
    assert sim.mn_filter.contains(filtered[pairs[0]].astype(float), filtered[pairs[1]].astype(float)).all()


@pytest.mark.filterwarnings('ignore:Call to deprecated function:DeprecationWarning')  # besos, of Problem.inputs
def test_the_rows_chosen_from_a_plan_of_morris_are_filtered(tmp_path, monkeypatch):
    """pandas keeps the attrs of a plan in the rows chosen from it, which say its sampling and are not that plan: the
    filter is applied to them, as to the other plans of the user, and neither they nor their results say a sampling."""
    pytest.importorskip('SALib')
    import accim.parametric_and_optimisation.main as main_module

    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker_without_energyplus)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.chdir(tmp_path)
    sim = ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=None, bypass_add_accis=True)
    sim.problem = _custom_model_session().problem
    sim.descriptors_has_range = True
    sim.sampling_morris(num_samples=8, num_levels=4, seed=1)
    plan = sim.parameters_values_df.copy()
    with pytest.warns(UserWarning, match='set_mn_filter: the m-n filter is not applied to the plan of sampling_morris'):
        sim.set_mn_filter(verbose=False)
    # Every other row of the plan, as pandas gives them: with the attrs of the plan
    chosen = plan.iloc[::2].copy()
    chosen.attrs.update(plan.attrs)
    pairs = ['custom_slope', 'custom_intercept']
    outside = int((~np.asarray(sim.mn_filter.contains(chosen[pairs[0]], chosen[pairs[1]]), dtype=bool)).sum())
    assert len(chosen) == 16 and chosen.attrs['sampling']['method'] == 'morris' and 0 < outside < 16
    warning = r'{}: the plan says that sampling_morris\(num_samples=8\) drew it, but it has 16 rows'
    # As a custom plan
    with pytest.warns(UserWarning, match=warning.format('sampling_custom')):
        sim.sampling_custom(chosen)
    assert len(sim.parameters_values_df) == 16 - outside and len(sim.mn_filter_excluded_df) == outside
    assert 'sampling' not in sim.parameters_values_df.attrs
    # As the plan of the session when the filter is set
    sim.parameters_values_df = chosen
    with pytest.warns(UserWarning, match=warning.format('set_mn_filter')):
        sim.set_mn_filter(verbose=False)
    assert len(sim.parameters_values_df) == 16 - outside and 'sampling' not in sim.parameters_values_df.attrs
    # As the plan given to the simulation
    with pytest.warns(UserWarning, match=warning.format('run_parametric_simulation')):
        results = sim.run_parametric_simulation(out_dir=str(tmp_path / 'results'), df=chosen, processes=1,
                                                keep_dirs=False, keep_input=True)
    assert len(results) == 16 - outside and 'sampling' not in results.attrs
    assert sim.mn_filter.contains(results[pairs[0]].astype(float), results[pairs[1]].astype(float)).all()


@pytest.mark.filterwarnings('ignore:Call to deprecated function:DeprecationWarning')  # besos, of Problem.inputs
def test_the_excluded_rows_are_those_of_the_plan_of_the_session():
    """The rows that the filter excluded from a plan are not kept as those of the plan of Sobol or of Morris that comes
    after it, from which none is excluded (``plot_mn_filter`` draws them)."""
    pytest.importorskip('SALib')
    sim = _custom_model_session()
    sim.set_mn_filter(verbose=False)
    for draw in (lambda: sim.sampling_morris(num_samples=4, num_levels=4, seed=1),
                 lambda: sim.sampling_sobol(num_samples=8, seed=1)):
        sim.sampling_lhs(num_samples=40, mn_filter_mode='exclude')
        assert len(sim.mn_filter_excluded_df) > 0
        with pytest.warns(UserWarning, match='the m-n filter is not applied'):
            draw()
        assert sim.mn_filter_excluded_df is None
        # ... and neither as those of that plan given as a custom one
        whole = sim.parameters_values_df.copy()
        sim.sampling_lhs(num_samples=40, mn_filter_mode='exclude')
        assert len(sim.mn_filter_excluded_df) > 0
        with pytest.warns(UserWarning, match='sampling_custom: the m-n filter is not applied to the plan of sampling_'):
            sim.sampling_custom(whole)
        assert sim.mn_filter_excluded_df is None and sim.parameters_values_df.equals(whole)
