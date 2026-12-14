"""Tests for the sensitivity analysis of the parametric module with the parameters types of the setpoints of the SET
(accim 1.2.0): the plans of ``sampling_sobol`` and ``sampling_morris`` with the ranges of the parameters of ``'set
setpoints'`` and ``'sun2026 setpoints'``, and ``run_sensitivity_analysis`` and ``run_sensitivity_analysis_by_epw`` with
their results.

The setpoints of the SET given by their midpoint and the width of their band (``set_midpoint`` and ``set_band``) cannot
cross each other, so every row of those plans can be simulated; with the two setpoints as ranges that overlap, the
plans have rows whose heating setpoint is not lower than the cooling one, which ``run_parametric_simulation`` refuses
before simulating. The indices are checked with outputs that are a known function of the parameters (a worker that
simulates nothing), and the last tests simulate the sample model with EnergyPlus 25.1: with the hook that each model
keeps, in two processes, and with the fallback of the EMS of comfort standard 24.
"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip('besos')
pytest.importorskip('SALib')

import accim.parametric_and_optimisation.main as main_module  # noqa: E402
from accim.parametric_and_optimisation import set_setpoints  # noqa: E402
from accim.sim import comfort_hooks as ch  # noqa: E402

from .test_set_setpoints_parameters import (  # noqa: E402
    EPW,
    METERS,
    SET_ARGUMENTS,
    _pythermalcomfort,
    _sample_model,
    _simulation,
    needs_energyplus,
    needs_idd,
)

#: The ranges of a sensitivity analysis of the setpoints of the SET: where their band is, how wide, and the clothing
RANGES = {'set_midpoint': (22.0, 26.0), 'set_band': (2.0, 8.0), 'set_clo': (0.4, 1.0)}


def _study(folder, parameters, parameters_type='set setpoints', setpoints_arguments=None, days=1, epws=None):
    """A parametric simulation of the sample model with the setpoints of the SET, its two meters as outputs, and the
    parameters of a study (with the weather file of Seville of the repository, or with those given)."""
    building = _sample_model(folder / 'model', days=days)
    arguments = dict(SET_ARGUMENTS) if setpoints_arguments is None else dict(setpoints_arguments)
    simulation = _simulation([building], parameters_type, setpoints_arguments=arguments)
    if epws is not None:
        simulation.epws = list(epws)
    simulation.set_output_meters_to_idf(output_meters=METERS, validate=False)
    simulation.set_output_readers(df_output_meter=pd.DataFrame({'key_name': METERS, 'frequency': ['Hourly'] * 2}))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        simulation.set_parameters(accis_params_dict=parameters)
    simulation.set_problem()
    return simulation


def _within(values, limits) -> bool:
    """Whether the values of a column of a plan are within the limits of its range (the levels of Morris are
    calculated: the highest one can be the limit plus a rounding error)."""
    low, high = limits
    return bool(((values >= low - 1e-9) & (values <= high + 1e-9)).all())


def _setpoints(plan):
    """The heating and cooling setpoints of the SET of the rows of a plan of ``set_midpoint`` and ``set_band``."""
    return plan['set_midpoint'] - plan['set_band'] / 2, plan['set_midpoint'] + plan['set_band'] / 2


# The plans ----------------------------------------------------------------------------------------------------------

@needs_idd
def test_the_plans_of_sobol_and_morris_with_the_midpoint_and_the_band(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    simulation = _study(tmp_path, RANGES)
    assert simulation._get_salib_problem() == {
        'num_vars': 3, 'names': list(RANGES), 'bounds': [list(limits) for limits in RANGES.values()]}
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        simulation.sampling_sobol(num_samples=8)
    sobol = simulation.parameters_values_df
    # N x (2 x parameters + 2) rows, within the ranges
    assert len(sobol) == 8 * (2 * 3 + 2)
    simulation.sampling_morris(num_samples=4, num_levels=4)
    morris = simulation.parameters_values_df
    # N x (parameters + 1) rows, on the four levels of each range
    assert len(morris) == 4 * (3 + 1)
    for name, (low, high) in RANGES.items():
        assert _within(sobol[name], (low, high)) and _within(morris[name], (low, high))
        levels = low + (high - low) * np.arange(4) / 3
        assert all(np.isclose(levels, value).any() for value in morris[name])
    for plan in (sobol, morris):
        # Whatever the values of both are, the heating setpoint of the SET is lower than the cooling one: the plan can
        # be simulated
        heating, cooling = _setpoints(plan)
        assert (cooling - heating >= 2.0 - 1e-9).all()
        set_setpoints.check_plan(plan, simulation.buildings)


@needs_idd
def test_the_plans_of_sobol_and_morris_with_the_two_setpoints_can_cross(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    crossing = {'set_heating_setpoint': (20.0, 28.0), 'set_cooling_setpoint': (22.0, 30.0)}
    simulation = _study(tmp_path, crossing)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        # The plan of a seed: without it, another one in each run (the sequences of SALib.sample.sobol are scrambled)
        simulation.sampling_sobol(num_samples=16, seed=1)
    plan = simulation.parameters_values_df
    crossed = int((plan['set_heating_setpoint'] >= plan['set_cooling_setpoint']).sum())
    assert 0 < crossed < len(plan) == 16 * (2 * 2 + 2)
    # The simulations of those rows would fail (their hook cannot be made): nothing is simulated
    with pytest.raises(ValueError, match=rf'{crossed} of the {len(plan)} rows of the plan have a heating setpoint of '
                                         rf'the SET that is not lower than the cooling one'):
        simulation.run_parametric_simulation(out_dir=str(tmp_path / 'results'), processes=1)
    assert not (tmp_path / 'results').exists() or not list((tmp_path / 'results').glob('*.idf'))
    # With ranges that do not overlap, the plan of the two setpoints is valid
    apart = _study(tmp_path / 'apart', {'set_heating_setpoint': (19.0, 22.0), 'set_cooling_setpoint': (24.0, 28.0)})
    apart.sampling_morris(num_samples=3, num_levels=4)
    set_setpoints.check_plan(apart.parameters_values_df, apart.buildings)


# The indices, with outputs that are a known function of the parameters ---------------------------------------------------

#: The outputs of the worker below, by the setpoints of the SET and the clothing of each row: the cooling energy falls
#: with the cooling setpoint and grows with the clothing, and the heating energy grows with the heating setpoint
COOLING = {'constant': 4000.0, 'cooling_setpoint': -100.0, 'clo': 50.0}
HEATING = {'constant': 0.0, 'heating_setpoint': 10.0}


def _linear_worker(idf_path, epw, epwname, idf_basename, out_dir, problem_names_inputs, problem_names_outputs,
                   output_specs, add_output_specs, add_output_names, row_dict, keep_dirs, keep_input,
                   sim_files_extensions=None, sim_files_policy='keep', **arguments):
    """A worker of the parametric simulations that simulates nothing."""
    _linear_worker.rows.append(dict(row_dict, epw=epwname))
    heating_setpoint = row_dict['set_midpoint'] - row_dict['set_band'] / 2
    cooling_setpoint = row_dict['set_midpoint'] + row_dict['set_band'] / 2
    # Another climate, other energies
    factor = 2.0 if epwname.startswith('Warmer') else 1.0
    values = {
        'Cooling:Electricity': factor * (COOLING['constant'] + COOLING['cooling_setpoint'] * cooling_setpoint
                                         + COOLING['clo'] * row_dict['set_clo']),
        'Heating:Electricity': HEATING['constant'] + HEATING['heating_setpoint'] * heating_setpoint,
    }
    result = {name: values[name] for name in problem_names_outputs}
    result.update(epw=epwname, idf=idf_basename)
    if keep_input:
        result.update(row_dict)
    return result


@pytest.fixture
def linear_worker(monkeypatch):
    _linear_worker.rows = []
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _linear_worker)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    return _linear_worker


def _span(name):
    low, high = RANGES[name]
    return high - low


@needs_idd
def test_the_indices_of_morris_of_the_setpoints_of_the_set(tmp_path, monkeypatch, linear_worker):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    simulation = _study(tmp_path, RANGES)
    simulation.sampling_morris(num_samples=6, num_levels=4)
    plan = simulation.parameters_values_df.copy()
    results = simulation.run_parametric_simulation(out_dir=str(tmp_path / 'results'), processes=1, keep_dirs=False,
                                                   keep_input=True)
    # A result for each row of the plan, in its order (the repeated rows are simulated once)
    assert len(results) == len(plan) == 6 * (3 + 1)
    for name in RANGES:
        assert np.allclose(results[name].astype(float), plan[name].astype(float))
    assert len(linear_worker.rows) == len(plan.drop_duplicates(subset=list(RANGES)))
    analysis = simulation.run_sensitivity_analysis(method='morris', num_levels=4)
    assert set(analysis) == set(METERS) and simulation.sensitivity_results is analysis
    # The elementary effects of a linear output are its coefficients by the ranges of the parameters, without
    # interactions: those of the cooling energy with the cooling setpoint (the midpoint, and half the band)...
    cooling = dict(zip(analysis['Cooling:Electricity']['names'], zip(analysis['Cooling:Electricity']['mu'],
                                                                     analysis['Cooling:Electricity']['mu_star'],
                                                                     analysis['Cooling:Electricity']['sigma'])))
    expected = {'set_midpoint': COOLING['cooling_setpoint'] * _span('set_midpoint'),
                'set_band': COOLING['cooling_setpoint'] * _span('set_band') / 2,
                'set_clo': COOLING['clo'] * _span('set_clo')}
    for name, effect in expected.items():
        mu, mu_star, sigma = cooling[name]
        assert mu == pytest.approx(effect, rel=1e-9) and mu_star == pytest.approx(abs(effect), rel=1e-9)
        assert sigma == pytest.approx(0.0, abs=1e-6)
    # ... and those of the heating energy with the heating setpoint, which falls with the width of the band, and not
    # with the clothing
    heating = dict(zip(analysis['Heating:Electricity']['names'], analysis['Heating:Electricity']['mu']))
    assert heating['set_midpoint'] == pytest.approx(HEATING['heating_setpoint'] * _span('set_midpoint'), rel=1e-9)
    assert heating['set_band'] == pytest.approx(-HEATING['heating_setpoint'] * _span('set_band') / 2, rel=1e-9)
    assert heating['set_clo'] == pytest.approx(0.0, abs=1e-9)


@needs_idd
def test_the_indices_of_sobol_of_the_setpoints_of_the_set(tmp_path, monkeypatch, linear_worker):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    simulation = _study(tmp_path, RANGES)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        # The plan of a seed, as above: the indices below are those of that plan in every run
        simulation.sampling_sobol(num_samples=128, seed=1)
    plan = simulation.parameters_values_df
    results = simulation.run_parametric_simulation(out_dir=str(tmp_path / 'results'), processes=1, keep_dirs=False,
                                                   keep_input=True)
    assert len(results) == len(plan) == 128 * (2 * 3 + 2)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        analysis = simulation.run_sensitivity_analysis(method='sobol', seed=1)
    # The share of the variance of a linear output of each parameter (those of a uniform distribution in its range),
    # without interactions: the total indices are the first-order ones
    variances = {'set_midpoint': (COOLING['cooling_setpoint'] * _span('set_midpoint')) ** 2 / 12,
                 'set_band': (COOLING['cooling_setpoint'] * _span('set_band') / 2) ** 2 / 12,
                 'set_clo': (COOLING['clo'] * _span('set_clo')) ** 2 / 12}
    total = sum(variances.values())
    cooling = analysis['Cooling:Electricity']
    for index, name in enumerate(RANGES):
        assert cooling['S1'][index] == pytest.approx(variances[name] / total, abs=0.08), name
        assert cooling['ST'][index] == pytest.approx(variances[name] / total, abs=0.08), name
    # The clothing does not change the heating energy, which the midpoint and the band share by their ranges
    heating = analysis['Heating:Electricity']
    shares = {'set_midpoint': _span('set_midpoint') ** 2, 'set_band': (_span('set_band') / 2) ** 2}
    assert heating['ST'][2] == pytest.approx(0.0, abs=1e-6)
    assert heating['S1'][0] == pytest.approx(shares['set_midpoint'] / sum(shares.values()), abs=0.08)
    assert heating['S1'][1] == pytest.approx(shares['set_band'] / sum(shares.values()), abs=0.08)


@needs_idd
def test_the_sensitivity_analysis_of_each_weather_file(tmp_path, monkeypatch, linear_worker):
    _pythermalcomfort()
    import matplotlib

    matplotlib.use('Agg')
    monkeypatch.chdir(tmp_path)
    for name in ('Seville.epw', 'Warmer.epw'):
        (tmp_path / name).write_text('', encoding='utf-8')
    simulation = _study(tmp_path, RANGES, epws=['Seville.epw', 'Warmer.epw'])
    simulation.sampling_morris(num_samples=4, num_levels=4)
    results = simulation.run_parametric_simulation(out_dir=str(tmp_path / 'results'), processes=1, keep_dirs=False,
                                                   keep_input=True)
    assert results['epw'].tolist() == ['Seville'] * 16 + ['Warmer'] * 16
    by_epw = simulation.run_sensitivity_analysis_by_epw(method='morris', out_dir=str(tmp_path / 'analysis'),
                                                        num_levels=4)
    assert sorted(by_epw) == ['Seville', 'Warmer'] and simulation.outputs_param_simulation is results
    effect = COOLING['cooling_setpoint'] * _span('set_midpoint')
    for epw, factor in (('Seville', 1.0), ('Warmer', 2.0)):
        cooling = by_epw[epw]['Cooling:Electricity']
        assert dict(zip(cooling['names'], cooling['mu']))['set_midpoint'] == pytest.approx(factor * effect, rel=1e-9)
        # A table and a figure for each weather file
        table = pd.read_csv(tmp_path / 'analysis' / f'results_sa_morris_{epw}.csv')
        assert sorted(set(table['parameter'])) == sorted(RANGES) and sorted(set(table['output'])) == sorted(METERS)
        row = table[(table['output'] == 'Cooling:Electricity') & (table['parameter'] == 'set_midpoint')].iloc[0]
        assert row['mu'] == pytest.approx(factor * effect) and row['sigma'] == pytest.approx(0.0, abs=1e-3)
        assert list((tmp_path / 'analysis').glob(f'*{epw}*.png'))


@needs_idd
@pytest.mark.filterwarnings('ignore:Call to deprecated function:DeprecationWarning')  # besos, of Problem.inputs
def test_the_sensitivity_analysis_of_the_results_loaded_in_another_session(tmp_path, monkeypatch, linear_worker):
    _pythermalcomfort()
    import matplotlib

    matplotlib.use('Agg')
    monkeypatch.chdir(tmp_path)
    for name in ('Seville.epw', 'Warmer.epw'):
        (tmp_path / name).write_text('', encoding='utf-8')
    simulation = _study(tmp_path, RANGES, epws=['Seville.epw', 'Warmer.epw'])
    simulation.sampling_morris(num_samples=4, num_levels=4, seed=1)
    simulation.run_parametric_simulation(out_dir=str(tmp_path / 'results'), processes=1, keep_dirs=False,
                                         keep_input=True)
    expected = simulation.run_sensitivity_analysis()
    expected_by_epw = simulation.run_sensitivity_analysis_by_epw(out_dir=str(tmp_path / 'first'))
    (pickle_file,) = (tmp_path / 'results').glob('outputs_param_simulation_2*.pkl')
    readers = pd.DataFrame({'key_name': METERS, 'frequency': ['Hourly'] * 2})

    def same(analysis, reference):
        return all(np.allclose(analysis[meter][index], reference[meter][index])
                   for meter in METERS for index in ('mu', 'mu_star', 'sigma'))

    def same_by_epw(analysis):
        return sorted(analysis) == ['Seville', 'Warmer'] and all(same(analysis[epw], expected_by_epw[epw])
                                                                 for epw in analysis)

    # A session as the documentation loads the results has the names of their parameters, and not their ranges: its
    # analyses say what it lacks, and that of each weather file writes nothing
    loaded = main_module.ParametricSimulation()
    loaded.load_outputs_parametric(pickle_path=str(pickle_file))
    as_loaded = loaded.outputs_param_simulation.copy()
    lacks = r'this session lacks the problem that holds them: set_problem\(\) makes it'
    with pytest.raises(ValueError, match=lacks):
        loaded.run_sensitivity_analysis()
    with pytest.raises(ValueError, match=lacks):
        loaded.run_sensitivity_analysis_by_epw(out_dir=str(tmp_path / 'refused'))
    assert not (tmp_path / 'refused').exists() and loaded.outputs_param_simulation.equals(as_loaded)
    # ... and with the parameters, the outputs and the problem of the study, set in it with the three methods that
    # the error names, the results that it loaded stay, and they are analysed as in the session that simulated
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        loaded.set_parameters(accis_params_dict=RANGES)
    loaded.set_output_readers(df_output_meter=readers)
    loaded.set_problem()
    assert len(as_loaded) == 32 and loaded.outputs_param_simulation.equals(as_loaded)
    assert same(loaded.run_sensitivity_analysis(), expected)
    assert same_by_epw(loaded.run_sensitivity_analysis_by_epw(out_dir=str(tmp_path / 'loaded')))
    # A session made as that of the study keeps its problem when it loads the results, and analyses them
    again = _study(tmp_path / 'again', RANGES, epws=['Seville.epw', 'Warmer.epw'])
    again.load_outputs_parametric(pickle_path=str(pickle_file))
    assert same(again.run_sensitivity_analysis(), expected)
    assert same_by_epw(again.run_sensitivity_analysis_by_epw(out_dir=str(tmp_path / 'again_analysis')))
    # ... and so does one that loads them first and is given its parameters and its problem afterwards
    later = _simulation([_sample_model(tmp_path / 'later' / 'model', days=1)], 'set setpoints',
                        setpoints_arguments=dict(SET_ARGUMENTS))
    later.epws = ['Seville.epw', 'Warmer.epw']
    later.load_outputs_parametric(pickle_path=str(pickle_file))
    with pytest.raises(ValueError, match=lacks):
        later.run_sensitivity_analysis()
    later.set_output_meters_to_idf(output_meters=METERS, validate=False)
    later.set_output_readers(df_output_meter=readers)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        later.set_parameters(accis_params_dict=RANGES)
    later.set_problem()
    assert same(later.run_sensitivity_analysis(), expected)


# The parameters that cannot be ranges -----------------------------------------------------------------------------------

@needs_idd
def test_the_parameters_of_comfort_standard_24_of_a_sensitivity_analysis(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    # The half-width of the band of TSV takes three values only: it cannot be a range, whose samples between them
    # could not be simulated
    with pytest.raises(ValueError, match=r'tsv_limit takes some values only \(0\.5, 0\.7 and 1\.0\): give them as a '
                                         r'list of options, not as a range'):
        _study(tmp_path / 'range', {'tsv_limit': (0.5, 1.0)}, 'sun2026 setpoints', {})
    # As a list of options it is a parameter of the other samplings, not of the plans of Sobol and Morris
    options = _study(tmp_path / 'options', {'tsv_limit': [0.5, 0.7, 1.0]}, 'sun2026 setpoints', {})
    options.sampling_full_set()
    assert options.parameters_values_df['tsv_limit'].tolist() == [0.5, 0.7, 1.0]
    with pytest.raises(KeyError, match='sampling_sobol method can only be used with range descriptors'):
        options.sampling_sobol(num_samples=8)
    # The offset of the setpoints of the SET of comfort mode 2 and the parameters of the fallback of the EMS are
    # ranges
    ranges = {'set_offset': (1.0, 4.0), 'ems_relaxation': (0.3, 0.9), 'ems_slope': (0.8, 1.5)}
    simulation = _study(tmp_path / 'ranges', ranges, 'sun2026 setpoints',
                        {'comfort_mode': 2, 'set_offset': 2.0, 'ems_fallback': True})
    simulation.sampling_morris(num_samples=2, num_levels=4)
    plan = simulation.parameters_values_df
    assert len(plan) == 2 * (3 + 1) and all(_within(plan[name], limits) for name, limits in ranges.items())


# EnergyPlus ---------------------------------------------------------------------------------------------------------

@needs_energyplus
def test_a_sensitivity_analysis_of_the_setpoints_of_the_set_in_energyplus(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    ranges = {'set_midpoint': (23.0, 26.0), 'set_band': (2.0, 6.0)}
    simulation = _study(tmp_path, ranges)
    # The plan of Morris is that of a seed, the same in every run (sampling_morris takes one since 2026-12-13; before,
    # the plan was another one in each run). Its rows are points of a grid of 4 x 4, which was simulated whole on
    # 2026-12-09: what is checked below held for the 32 trajectories that SALib can draw on it, and for every pair of
    # them
    simulation.sampling_morris(num_samples=2, num_levels=4, seed=1)
    plan = simulation.parameters_values_df.copy()
    # Each row with the backend of the API and the hook that its model keeps, two at a time
    results = simulation.run_parametric_simulation(out_dir=str(tmp_path / 'results'), processes=2, keep_dirs=True,
                                                   keep_input=True)
    assert len(results) == len(plan) == 2 * (2 + 1)
    assert np.allclose(results['set_midpoint'], plan['set_midpoint'])
    assert np.allclose(results['set_band'], plan['set_band'])
    # The results of the simulations of the two processes say the sampling of their plan
    assert results.attrs['sampling'] == {'method': 'morris', 'num_samples': 2, 'num_levels': 4, 'seed': 1}
    assert results[METERS].notna().all().all() and (results['Cooling:Electricity'] > 0).all()
    for _, row in results.iterrows():
        # The model of each simulation keeps the setpoints of the SET of its row
        kept = ch.hook_from_file(Path(row['output_dir']) / 'in.idf')
        assert kept.set_heating_setpoint == pytest.approx(row['set_midpoint'] - row['set_band'] / 2)
        assert kept.set_cooling_setpoint == pytest.approx(row['set_midpoint'] + row['set_band'] / 2)
    # On 15 July in Seville, the cooling energy falls with the cooling setpoint of the SET in every step of the plan:
    # with the midpoint of the setpoints, and with the width of their band
    steps = results.assign(cooling_setpoint=results['set_midpoint'] + results['set_band'] / 2)
    for trajectory in (steps.iloc[:3], steps.iloc[3:]):
        ordered = trajectory.sort_values('cooling_setpoint')
        assert ordered['Cooling:Electricity'].is_monotonic_decreasing
    # The analysis of the plan: its method and its number of levels are those that the results say
    analysis = simulation.run_sensitivity_analysis()
    cooling = analysis['Cooling:Electricity']
    assert 'mu_star' in cooling and 'S1' not in cooling
    with pytest.raises(ValueError, match=r"drawn with sampling_morris\(\): their sensitivity analysis is that of "
                                         r"method='morris', not that of method='sobol'"):
        simulation.run_sensitivity_analysis(method='sobol')
    effects = dict(zip(cooling['names'], zip(cooling['mu'], cooling['mu_star'])))
    for name in ranges:
        mu, mu_star = effects[name]
        assert mu < 0 and mu_star == pytest.approx(-mu)
    # The heating setpoint of the SET of a narrow or high band is high enough to need heating on that day in the sample
    # model, whose windows open above 24 °C (in a run of 2026-12-09, 116 MJ with setpoints of 25 and 27 °C of SET, 20 MJ
    # with a heating setpoint of 23 °C of SET, and none with 20 °C): the midpoint raises it and the width of the band
    # lowers it, so the heating energy never falls with the first one, nor grows with the second one
    assert (results['Heating:Electricity'] >= 0).all()
    heating = dict(zip(analysis['Heating:Electricity']['names'], analysis['Heating:Electricity']['mu']))
    assert heating['set_midpoint'] >= 0 >= heating['set_band']


@needs_energyplus
def test_a_sensitivity_analysis_of_comfort_standard_24_with_the_fallback_of_the_ems(tmp_path, monkeypatch, capfd):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    ranges = {'set_offset': (1.0, 4.0), 'ems_relaxation': (0.4, 0.8)}
    simulation = _study(tmp_path, ranges, 'sun2026 setpoints',
                        {'comfort_mode': 2, 'set_offset': 2.0, 'ems_fallback': True})
    # The plan of a seed, as in the test above: with the 16 points of its grid simulated on 2026-12-09, what is checked
    # below held for every pair of trajectories (the effect of the relaxation, below 1 % of that of the offset)
    simulation.sampling_morris(num_samples=2, num_levels=4, seed=1)
    results = simulation.run_parametric_simulation(out_dir=str(tmp_path / 'results'), processes=1, keep_dirs=False,
                                                   keep_input=True)
    # EnergyPlus alone simulates the models of the fallback of the EMS
    assert 'Running EnergyPlus with its Python API' not in capfd.readouterr().out
    assert len(results) == 2 * (2 + 1) and (results['Cooling:Electricity'] > 0).all()
    analysis = simulation.run_sensitivity_analysis(method='morris', num_levels=4)
    cooling = analysis['Cooling:Electricity']
    effects = dict(zip(cooling['names'], zip(cooling['mu'], cooling['mu_star'])))
    # A larger offset from the neutral SET is a higher cooling setpoint: less cooling energy; the relaxation of the
    # feedback changes how the setpoints are reached, much less than where they are
    assert effects['set_offset'][0] < 0 and effects['set_offset'][1] == pytest.approx(-effects['set_offset'][0])
    assert effects['ems_relaxation'][1] < 0.2 * effects['set_offset'][1]
