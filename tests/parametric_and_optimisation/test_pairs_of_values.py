"""The values of a study that have to agree with each other, looked at in the model of each simulation, when it has all
the parameters and before EnergyPlus runs it (param_accis.check_setpoint_pairs), when the parameters are set
(warn_of_pairs), and in the full set (drop_invalid_param_combinations): the HVAC mode and the ventilation control, the
opening factor of the windows, the window of the limiter of the drift, and the limits of the custom model. And the
limits of the outdoor air, which each simulation refuses by themselves; and the comfort standard, the category and the
comfort mode, told before the first simulation (param_accis.check_combinations).
test_setpoint_limit_parameters.py has those of the setpoints."""
import copy
import pickle
import re
import warnings

import pandas as pd
import pytest

from accim.parametric_and_optimisation import params_dicts
from accim.parametric_and_optimisation.funcs_for_besos import param_accis
from accim.sim.arguments import CustomRegime
from accim.sim.ems import auto_opening as ao
from accim.sim.ems.inputs import input_programs, read_inputs, set_inputs
from accim.sim.ems.programs import get_program_lines, set_program_lines

from .test_setpoint_limit_parameters import (  # noqa: F401 (without_energyplus is a fixture)
    SAMPLE_IDF, _optimisation, _parametric, _Simulated, _simulation, without_energyplus)

needs_idd = pytest.mark.skipif(not SAMPLE_IDF.exists(), reason='needs the sample IDF of the repository')
LEGACY_IDF = next((SAMPLE_IDF.parents[2] / 'jupyter_notebooks' / 'runEp').glob('TestModel_V2510*.idf'), None)
MODE, CONTROL = 'hvac_mode', 'ventilation_control'


@pytest.fixture(scope='module')
def model(tmp_path_factory):
    """The sample model in mixed mode with the automatic opening of the windows, as the studies make it."""
    from accim.parametric_and_optimisation.main import ParametricSimulation
    from accim.sim.accis import load_idf, units_from_table
    from accim.utils import get_building

    path = tmp_path_factory.mktemp('pairs') / 'model.idf'
    path.write_bytes(SAMPLE_IDF.read_bytes())
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        study = ParametricSimulation(buildings=[load_idf(path)], epws=['Seville.epw'], script_type='vrf_mm',
                                     parameters_type='accim predefined model', output_frequencies=['hourly'],
                                     verbose=False)
    with units_from_table():
        study.building.saveas(str(path))
    return get_building(str(path))


def _inputs(idf, *variables):
    [values] = {tuple(read_inputs(program).get(variable) for variable in variables)
                for program in input_programs(idf).values()}
    return values


def _give(program, values):
    """Give a zone the values of some inputs, with a line for those that it does not have."""
    missing = set_inputs(program, values)
    set_program_lines(program, [*get_program_lines(program), *(f'set {name} = {values[name]}' for name in missing)])


def _apply(idf, values):
    """Apply the parameters of a study to a model, as its simulations do, and look at the pairs."""
    for name, value in values.items():
        of_regime = params_dicts.custom_regime_parameter(name) is not None
        modifier = params_dicts.custom_regime_modifier(name) if of_regime else params_dicts.study_modifier(name)
        modifier(idf, value)
    param_accis.check_setpoint_pairs(idf)


# --------------------------------------------------------------------------- the HVAC mode and the ventilation control

ORDERS = [(MODE, CONTROL), (CONTROL, MODE)]


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('evaluate', [_parametric, _optimisation])
@pytest.mark.parametrize('names', ORDERS, ids=['mode first', 'control first'])
@pytest.mark.parametrize('control', [2, 3, 4])
def test_natural_ventilation_with_a_control_of_mixed_mode_is_not_simulated(model, without_energyplus, evaluate, names,
                                                                           control):
    # With the control first, 4 was simulated as 0, without a message: the results of the row were those of another one
    assert _inputs(model, 'HVACmode', 'VentCtrl') == (2, 4)
    values = {MODE: 1, CONTROL: control}
    with pytest.raises(ValueError, match=rf'hvac_mode 1.*ventilation_control {control}(\.0)? .*zone'):
        evaluate(model, {name: values[name] for name in names})


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('evaluate', [_parametric, _optimisation])
@pytest.mark.parametrize('names', ORDERS, ids=['mode first', 'control first'])
@pytest.mark.parametrize('mode, control', [(1, 0), (1, 1), (2, 3), (2, 4), (0, 4)])
def test_the_other_combinations_are_simulated_as_they_are(model, without_energyplus, evaluate, names, mode, control):
    values = {MODE: mode, CONTROL: control}
    with pytest.raises(_Simulated) as simulated:
        evaluate(model, {name: values[name] for name in names})
    [lines] = simulated.value.args
    assert (lines.count(f'set HVACmode = {mode}'), lines.count(f'set VentCtrl = {control}')) == (2, 2)
    assert any(line.startswith(ao.OPENING_PREFIX) for line in lines) == (control == 4)


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('evaluate', [_parametric, _optimisation])
def test_a_study_without_the_control_has_the_default_of_natural_ventilation(model, without_energyplus, evaluate):
    # As before: the models have 4, the default of mixed mode, and natural ventilation does not have it
    with pytest.raises(_Simulated) as simulated:
        evaluate(model, {MODE: 1})
    [lines] = simulated.value.args
    assert (lines.count('set HVACmode = 1'), lines.count('set VentCtrl = 0')) == (2, 2)
    assert not any(line.startswith(ao.OPENING_PREFIX) for line in lines)


@needs_idd
@pytest.mark.filterwarnings('ignore')
def test_only_the_simulations_of_a_study_know_that_it_has_the_control(model, without_energyplus):
    with pytest.raises(ValueError, match='hvac_mode 1'):
        _optimisation(model, {CONTROL: 4, MODE: 1})
    # Neither the model of the user nor the modifiers in a script
    changed = copy.deepcopy(model)
    param_accis.modify_VentCtrl(changed, 4)
    param_accis.modify_HVACmode(changed, 1)
    assert _inputs(changed, 'HVACmode', 'VentCtrl') == (1, 0)
    # The modifier of the study goes to the processes of the simulations
    simulated = copy.deepcopy(model)
    pickle.loads(pickle.dumps(params_dicts.study_modifier(CONTROL)))(simulated, 4)
    param_accis.modify_HVACmode(simulated, 1)
    assert _inputs(simulated, 'HVACmode', 'VentCtrl') == (1, 4)
    with pytest.raises(ValueError, match='ventilation_control 4'):
        param_accis.check_setpoint_pairs(simulated)


@needs_idd
@pytest.mark.parametrize('own, values', [
    (dict(VentCtrl=2), {MODE: 1}), (dict(VentCtrl=3), {MODE: 1}), (dict(HVACmode=1, VentCtrl=0), {CONTROL: 2}),
    (dict(HVACmode=1, VentCtrl=0), {CONTROL: 4})])
def test_one_of_the_two_can_be_that_of_a_zone_of_the_model(model, own, values):
    changed = copy.deepcopy(model)
    param_accis.modify_VentCtrl(changed, 0)
    zone, program = list(input_programs(changed).items())[-1]
    set_inputs(program, own)
    control = values.get(CONTROL, own['VentCtrl'])
    with pytest.raises(ValueError, match=rf"hvac_mode 1.*ventilation_control {control} with it \(zone '{zone}'\)"):
        _apply(changed, values)


# ---------------------------------------------------------------------------------------- the limits of the outdoor air

OUTDOOR = [('max_wind_speed', 'MaxWindSpeed', -1.0), ('min_outdoor_temp_offset', 'MinOToffset', -5.0)]


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('name, variable, value', OUTDOOR)
def test_a_negative_limit_of_the_outdoor_air_is_not_simulated(model, without_energyplus, name, variable, value):
    # No window opened in mixed mode with these, without a message
    for evaluate in (_parametric, _optimisation):
        with pytest.raises(ValueError, match=rf'^{name} must be 0 or more, not {value}\.$'):
            evaluate(model, {name: value})
    # A model that has one goes on: accim took them until 1.1.0, and the study does not say anything of them
    changed = copy.deepcopy(model)
    for program in input_programs(changed).values():
        set_inputs(program, {variable: value})
    with pytest.raises(_Simulated) as simulated:
        _optimisation(changed, {CONTROL: 0})
    [lines] = simulated.value.args
    assert lines.count(f'set {variable} = {value}') == 2


@pytest.mark.parametrize('name', [name for name, _, _ in OUTDOOR])
def test_the_full_set_leaves_out_the_negative_limits_of_the_outdoor_air(capsys, name):
    plan = pd.DataFrame({MODE: [2, 2, 1, 1, 0, 0], name: [-1, 0, -1, 0, -1, 0]})
    assert param_accis.drop_invalid_param_combinations(plan).index.tolist() == [1, 3, 5]
    assert f'{name} is negative (3)' in capsys.readouterr().out
    assert param_accis.drop_invalid_param_combinations(pd.DataFrame({name: [-1, 0, 1]})).index.tolist() == [1, 2]


# --------------------------------------------------------------- the opening factor and the window of the drift limiter

def _opening(mode, control, largest, smallest):
    return dict(HVACmode=mode, VentCtrl=control, MaxTempDiffVOF=largest, MinTempDiffVOF=smallest, DriftMode=0)


def _window(mode, cool, drift_mode=2):
    return {**_opening(mode, 0, 6, 1), 'DriftMode': drift_mode, 'DeltaHeat': 0.1, 'DeltaCool': cool, 'AHSTtol': 0.1,
            'ACSTtol': -0.1}


NOT_ABOVE = r'opening_factor_max_temp_diff \({}\) must be above opening_factor_min_temp_diff \({}\) \(zone'
NARROW = r"With drift_mode='window', delta_heat \+ delta_cool \(0.15 K\) must be at least twice .* \(0.1 K\) \(zone"


@needs_idd
def test_the_opening_factor_and_the_window_of_the_drift_limiter_of_each_simulation(model, monkeypatch):
    from accim.sim.ems import programs

    changed = copy.deepcopy(model)
    zone, program = list(input_programs(changed).items())[-1]

    def check(values):
        _give(program, values)
        param_accis.check_setpoint_pairs(changed)

    # Two equal differences: the EMS of a zone with windows divides by zero whatever the zone does
    equal = [_opening(mode, control, 3, 3) for mode, control in ((0, 0), (0, 4), (1, 0), (2, 1), (2, 4))]
    # The other way round, they change something in the modes and controls with the opening factor
    swapped = [_opening(mode, control, 1, 6) for mode, control in ((1, 0), (1, 1), (2, 2), (2, 3))]
    for values, message in [*((values, NOT_ABOVE.format(3, 3)) for values in equal),
                            *((values, NOT_ABOVE.format(1, 6)) for values in swapped),
                            *((_window(mode, 0.05), NARROW) for mode in (0, 2))]:
        with pytest.raises(ValueError, match=message) as error:
            check(values)
        assert zone in str(error.value)
    # ... and nothing in the others, whose results are the same; natural ventilation has no thermostats that cross
    for values in [*(_opening(mode, control, 1, 6) for mode, control in ((0, 0), (0, 3), (2, 0), (2, 1), (2, 4))),
                   _opening(2, 2, 6, 1), _window(1, 0.05), _window(2, 0.1), _window(2, 0.05, drift_mode=1)]:
        check(values)
    # What the user wrote in the program and only EnergyPlus knows
    check({**_opening(2, 2, 1, 6), 'MinTempDiffVOF': 'MyVariable'})
    check({**_window(2, 0.05), 'DeltaHeat': 'MyVariable'})

    # A zone without windows, and full air-conditioning, have the inputs and do not use them
    monkeypatch.setattr(programs, 'zone_windows', lambda idf, name: [])
    check(_opening(2, 2, 3, 3))
    monkeypatch.undo()
    with pytest.raises(ValueError, match=NOT_ABOVE.format(3, 3)):
        param_accis.check_setpoint_pairs(changed)
    changed.removeidfobject(changed.getobject('EnergyManagementSystem:Program', 'SetVST'))
    check(_opening(2, 2, 3, 3))
    check(_opening(1, 4, 6, 1))


@needs_idd
def test_the_pairs_come_in_any_order_and_against_the_values_of_the_model(model):
    # The model has 6 and 1 °C: the first value of each new pair is on the wrong side of the old second one
    for values in ({'opening_factor_max_temp_diff': 0.5, 'opening_factor_min_temp_diff': 0.2},
                   {'opening_factor_min_temp_diff': 8, 'opening_factor_max_temp_diff': 12},
                   {'setpoint_tolerance': 1, 'drift_mode': 2, 'delta_heat': 1, 'delta_cool': 1},
                   {'comfort_standard': 99, 'comfort_mode': 3, 'custom_upper_limit': 5, 'custom_lower_limit': -5},
                   {'custom_lower_limit': 40, 'custom_upper_limit': 45, 'comfort_mode': 3, 'comfort_standard': 99}):
        _apply(copy.deepcopy(model), {CONTROL: 2, **values})
    for values, message in (({'opening_factor_max_temp_diff': 0.5}, NOT_ABOVE.format('0.5', 1)),
                            ({'opening_factor_min_temp_diff': 8}, NOT_ABOVE.format(6, 8)),
                            ({'comfort_standard': 99, 'comfort_mode': 3, 'custom_cooling_upper_limit': 5},
                             r'custom_cooling_lower_limit \(10\) must not be above custom_cooling_upper_limit \(5\)')):
        with pytest.raises(ValueError, match=message):
            _apply(copy.deepcopy(model), {CONTROL: 2, **values})


# --------------------------------------------------------------------------------------- the limits of the custom model

def _custom(cooling=(10, 33.5), heating=(10, 33.5), slope=0.31, standard=99):
    return dict(ComfStand=standard, CAT=80, ComfMod=3, m=slope, n=17.8, CustAST_ACSTall=cooling[0],
                CustAST_ACSTaul=cooling[1], CustAST_AHSTall=heating[0], CustAST_AHSTaul=heating[1])


@needs_idd
def test_the_limits_of_the_custom_model_of_each_simulation(model):
    changed = copy.deepcopy(model)
    zone, program = list(input_programs(changed).items())[-1]
    for values, message in (
            (_custom(cooling=(33.5, 10)), 'custom_cooling_lower_limit (33.5) must not be above '
                                          'custom_cooling_upper_limit (10) ('),
            (_custom(heating=(40, 33.5)), 'custom_heating_lower_limit (40) must not be above '
                                          'custom_heating_upper_limit (33.5) (')):
        set_inputs(program, values)
        with pytest.raises(ValueError) as error:
            param_accis.check_setpoint_pairs(changed)
        assert str(error.value).startswith(f"{message}zone '{zone}'): a setpoint of the custom model follows")
    # Two equal limits give a constant setpoint, as a user may want; without a slope they change nothing; and the other
    # comfort standards do not read them
    for values in (_custom(), _custom(cooling=(20, 20), heating=(20, 20)), _custom(cooling=(33.5, 10), slope=0),
                   _custom(cooling=(33.5, 10), standard=2), _custom(cooling=('MyVariable', 10))):
        set_inputs(program, values)
        param_accis.check_setpoint_pairs(changed)


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('names', [('custom_lower_limit', 'custom_upper_limit'),
                                   ('custom_upper_limit', 'custom_lower_limit')])
def test_the_limits_that_cross_each_other_are_not_simulated(model, without_energyplus, names):
    # The models of the studies of the custom model have 10 and 33.5 °C
    message = (r'custom_cooling_lower_limit \(30.0\) must not be above custom_cooling_upper_limit \(20.0\), and '
               r'custom_heating_lower_limit \(30.0\) must not be above custom_heating_upper_limit \(20.0\)')
    crossed = {'comfort_standard': 99, 'comfort_mode': 3, 'custom_slope': 0.31,
               **{name: {'custom_lower_limit': 30.0, 'custom_upper_limit': 20.0}[name] for name in names}}
    with pytest.raises(ValueError, match=message):
        _parametric(model, crossed)
    with pytest.raises(_Simulated):
        _parametric(model, {**crossed, 'custom_upper_limit': 35.0})


REGIME = dict(slope=0.31, intercept=17.8, cooling_offset=3.5, heating_offset=-3.5, cooling_lower_limit=10,
              cooling_upper_limit=33.5, heating_lower_limit=10, heating_upper_limit=33.5)


@needs_idd
def test_the_limits_of_the_regimes_of_each_simulation(model):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.custom_regimes import PROGRAM_PREFIX

    changed = copy.deepcopy(model)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(changed, comfort_standard=99, category=80, comfort_mode=3, custom_slope=0.31,
                     custom_intercept=17.8, custom_cooling_lower_limit=10, custom_cooling_upper_limit=33.5,
                     custom_heating_lower_limit=10, custom_heating_upper_limit=33.5,
                     custom_regimes=[CustomRegime(**REGIME, condition=condition)
                                     for condition in (('metric_below', 15), 'always')])
    # One coefficient after the other, as the other pairs
    _apply(copy.deepcopy(changed), {'custom_regime_2_heating_lower_limit': 40,
                                    'custom_regime_2_heating_upper_limit': 45})
    with pytest.raises(ValueError, match=r"In the regime 2 of custom_regimes \(zone '.*'\), heating_lower_limit \(40\) "
                                         r'must not be above heating_upper_limit \(33.5\)'):
        _apply(copy.deepcopy(changed), {'custom_regime_2_heating_lower_limit': 40})
    # The scalar limits never apply after a regime 'always'
    _apply(changed, {'custom_lower_limit': 40})
    # The regimes of a program that somebody has edited cannot be read, and only EnergyPlus knows what they do
    for program in changed.idfobjects['EnergyManagementSystem:Program']:
        if str(program.Name).startswith(PROGRAM_PREFIX):
            set_program_lines(program, ['set MyVariable = 1', *get_program_lines(program)])
    param_accis.check_setpoint_pairs(changed)


@pytest.mark.skipif(LEGACY_IDF is None, reason='needs the output IDF of accim 0.x of the repository')
def test_the_pairs_of_the_models_of_accim_0_x(tmp_path):
    from accim.utils import get_building

    (tmp_path / 'legacy.idf').write_bytes(LEGACY_IDF.read_bytes())
    legacy = get_building(str(tmp_path / 'legacy.idf'))
    assert not input_programs(legacy)
    param_accis.check_setpoint_pairs(legacy)
    for values, message in (
            ({MODE: 1, CONTROL: 2}, r'hvac_mode 1.*ventilation_control 2 with it: 2, 3 and 4'),
            ({MODE: 2, CONTROL: 2, 'opening_factor_max_temp_diff': 1, 'opening_factor_min_temp_diff': 6},
             r'opening_factor_max_temp_diff \(1\) must be above opening_factor_min_temp_diff \(6\)\.'),
            ({'comfort_standard': 99, 'custom_slope': 0.31, 'custom_upper_limit': 10, 'custom_lower_limit': 33.5},
             r'custom_cooling_lower_limit \(33.5\) must not be above custom_cooling_upper_limit \(10\), and custom_h')):
        with pytest.raises(ValueError, match=message):
            _apply(copy.deepcopy(legacy), values)
    _apply(legacy, {MODE: 2, CONTROL: 2, 'opening_factor_max_temp_diff': 6, 'opening_factor_min_temp_diff': 1,
                    'comfort_standard': 99, 'custom_slope': 0.31, 'custom_upper_limit': 33.5, 'custom_lower_limit': 10})


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('prefer', ['testsimeplus', 'rdd_mdd'])
def test_the_test_simulation_of_the_outputs_does_not_look_at_the_pairs(model, without_energyplus, capsys, prefer):
    # It comes before the parameters of the study, which can give the model the values that agree
    changed = copy.deepcopy(model)
    for program in input_programs(changed).values():
        set_inputs(program, {**_opening(2, 2, 1, 6), **_custom(cooling=(33.5, 10))})
    study = _simulation('accim predefined model')
    study.buildings, study.building, study.epws = [changed], changed, ['Seville.epw']
    with pytest.raises((_Simulated, RuntimeError)) as simulated:
        study.discover_available_outputs(prefer=prefer, reduce_sim_time=False)
    [lines] = (simulated.value if prefer == 'testsimeplus' else simulated.value.__cause__).args
    assert lines.count('set MinTempDiffVOF = 6') == 2
    with pytest.raises(ValueError, match=NOT_ABOVE.format(1, 6)):
        _optimisation(changed, {'comfort_mode': 3})


# --------------------------------------------------------------------------------------------------------- the full set

LOWER, UPPER = 'custom_lower_limit', 'custom_upper_limit'


@pytest.mark.parametrize('plan, kept', [
    ({LOWER: [10, 20, 30], UPPER: [20, 20, 20]}, [0, 1]),
    ({'custom_cooling_lower_limit': [10, 30], 'custom_cooling_upper_limit': [20, 20]}, [0]),
    ({'custom_heating_lower_limit': [10, 30], 'custom_heating_upper_limit': [20, 20]}, [0]),
    # The parameter of one setpoint comes after that of both, so its value is the one of the model
    ({LOWER: [10, 10], UPPER: [15, 15], 'custom_heating_lower_limit': [12, 18]}, [0]),
    ({LOWER: [30, 30], UPPER: [20, 35], 'custom_cooling_lower_limit': [10, 10]}, [1]),
    # One limit of each setpoint, or only one: the others are those of the models
    ({'custom_cooling_lower_limit': [30], 'custom_heating_upper_limit': [20]}, [0]),
    ({LOWER: [40]}, [0]),
    # They change no setpoint without a slope, nor with another comfort standard
    ({'custom_slope': [0, 0.31], LOWER: [30, 30], UPPER: [20, 20]}, [0]),
    ({'comfort_standard': [2, 99], LOWER: [30, 30], UPPER: [20, 20]}, [0]),
    # Those of each regime
    ({'custom_regime_1_cooling_lower_limit': [10, 30], 'custom_regime_1_cooling_upper_limit': [20, 20],
      'custom_regime_2_cooling_upper_limit': [5, 5]}, [0]),
    # The names of accim 0.x
    ({'CustAST_ASTall': [10, 30], 'CustAST_ASTaul': [20, 20]}, [0]),
    ({'CustAST_ACSTall': [10, 30], 'CustAST_ACSTaul': [20, 20]}, [0]),
])
def test_the_full_set_leaves_out_the_limits_that_cross_each_other(capsys, plan, kept):
    plan = pd.DataFrame(plan)
    result = param_accis.drop_invalid_param_combinations(plan.copy())
    assert result.index.tolist() == kept and list(result.columns) == list(plan.columns)
    assert ('_limit is above custom_' in capsys.readouterr().out) == (len(kept) < len(plan))


# ------------------------------------------------------------------------------ the warning when the parameters are set

def _set_parameters(model, parameters, parameters_type='accim custom model', **changes):
    """The messages of the pairs when a study with a copy of the model gets its parameters."""
    changed = copy.deepcopy(model)
    for program in input_programs(changed).values():
        _give(program, changes)
    study = _simulation(parameters_type)
    study.buildings, study.building = [changed], changed
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        study.set_parameters(parameters)
    return [str(w.message) for w in caught if 'do not agree' in str(w.message)]


@needs_idd
def test_set_parameters_tells_the_ranges_that_overlap(model, capsys):
    [message] = _set_parameters(model, {'custom_slope': (0.2, 0.6), LOWER: (5, 25), UPPER: (20, 35)})
    assert ('custom_cooling_lower_limit (25) must not be above custom_cooling_upper_limit (20), and '
            'custom_heating_lower_limit (25)' in message and 'sensitivity analysis' in message)
    # Only one of the two, with the value of the models (10 and 33.5 °C, those of ASHRAE 55, if they have none)
    [message] = _set_parameters(model, {'custom_heating_upper_limit': [5, 30]})
    assert 'custom_heating_lower_limit (10) must not be above custom_heating_upper_limit (5' in message
    [message] = _set_parameters(model, {'opening_factor_min_temp_diff': [0.5, 7]}, 'accim predefined model',
                                HVACmode=2, VentCtrl=2)
    assert 'opening_factor_max_temp_diff (6) must be above opening_factor_min_temp_diff (7' in message
    [message] = _set_parameters(model, {'heating_setpoint_minimum': (18, 24), 'cooling_setpoint_maximum': (23, 28)})
    assert 'heating_setpoint_minimum (24) must be lower than cooling_setpoint_maximum (23)' in message
    [message] = _set_parameters(model, {'setpoint_tolerance': [0.1, 0.5]}, 'accim predefined model', DriftMode=2,
                                DeltaHeat=0.3, DeltaCool=0.3)
    assert 'delta_heat + delta_cool (0.6 K) must be at least twice the tolerance of the setpoints (0.5 K)' in message


REGIMES = [CustomRegime(0.31, 17.8, 3.5, -3.5, 10, 33.5, 10, 33.5, condition=('metric_below', 10)),
           CustomRegime(0.33, 18.8, 2, -3, 10, 30, 10, 30)]


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('parameters, changes, wrong, said', [
    # The study has the control, or the HVAC mode, with which the windows use the opening factor (the models have 4)
    ({CONTROL: [2, 3], 'opening_factor_min_temp_diff': [0.5, 7]}, {}, (2, 7.0),
     'opening_factor_max_temp_diff (6) must be above opening_factor_min_temp_diff (7.0)'),
    ({MODE: [0, 1], 'opening_factor_max_temp_diff': [0.5, 6]}, {}, (1, 0.5),
     'opening_factor_max_temp_diff (0.5) must be above opening_factor_min_temp_diff (1)'),
    # It has the window of the limiter of the drift, with the defaults of the other arguments of the limiter
    ({'drift_mode': [0, 2], 'setpoint_tolerance': [0.1, 1.5]}, {}, (2, 1.5),
     'delta_heat + delta_cool (2 K) must be at least twice the tolerance of the setpoints (1.5 K)'),
    # Options of several values, of which the full set cannot leave out these ones: another value is that of the models
    ({'setpoint_tolerance': [0.1, 0.5], 'delta_heat': [0.1, 1]}, {'DriftMode': 2, 'DeltaHeat': 1, 'DeltaCool': 0.5},
     (0.5, 0.1), 'delta_heat + delta_cool (0.6 K) must be at least twice the tolerance of the setpoints (0.5 K)'),
    ({'custom_cooling_lower_limit': [10, 35], 'custom_heating_upper_limit': [30, 40]}, {}, (35.0, 40.0),
     'custom_cooling_lower_limit (35.0) must not be above custom_cooling_upper_limit (33.5) (zone'),
    ({LOWER: [10, 35], 'custom_heating_upper_limit': [30, 40]}, {}, (35.0, 40.0),
     'custom_cooling_lower_limit (35.0) must not be above custom_cooling_upper_limit (33.5) (zone'),
    # Options of the two limits of the setpoints that do not cross each other, so the full set keeps them, but closer
    # than twice the tolerance of the models, or than the largest one of the study
    ({'heating_setpoint_minimum': [20, 24], 'cooling_setpoint_maximum': [24.1, 26]}, {}, (24.0, 24.1),
     'cooling_setpoint_maximum (24.1) must be at least twice the tolerance of the setpoints (0.1 K) above '
     'heating_setpoint_minimum (24.0)'),
    ({'heating_setpoint_minimum': [20, 24], 'cooling_setpoint_maximum': [23, 25], 'setpoint_tolerance': [0.1, 0.6]},
     {}, (24.0, 25.0, 0.6), 'cooling_setpoint_maximum (25.0) must be at least twice the tolerance of the setpoints '
                            '(0.6 K) above heating_setpoint_minimum (24.0)'),
    # The two differences of the opening factor that are equal, which stop any simulation, are not those that cross each
    # other: the automatic opening of the models does not use them
    ({'opening_factor_min_temp_diff': [1, 6, 7]}, {}, (6.0,),
     'opening_factor_max_temp_diff (6) must be above opening_factor_min_temp_diff (6.0)'),
    ({'opening_factor_max_temp_diff': [6, 1, 0.5]}, {}, (1.0,),
     'opening_factor_max_temp_diff (1.0) must be above opening_factor_min_temp_diff (1)'),
    # The static setpoints, of which the full set only leaves out those that cross each other, with the comfort standard
    # and the comfort mode with which the thermostats get them; and the tolerance alone, with those of the models
    ({'comfort_standard': [1, 23], 'category': [2, 80], 'comfort_mode': [3, 0], 'static_heating_setpoint': [20, 24],
      'static_cooling_setpoint': [24.1, 26]}, {}, (23, 80, 0, 24.0, 24.1),
     'static_cooling_setpoint (24.1) is too close to static_heating_setpoint (24.0) (zone'),
    ({'setpoint_tolerance': [0.1, 4]}, {'ComfStand': 23, 'CAT': 80, 'ComfMod': 0, 'StaticAHST': 20, 'StaticACST': 28},
     (4.0,), 'static_cooling_setpoint (28) is too close to static_heating_setpoint (20) (zone'),
    # The limits of the custom model that the models have and that cross each other mean nothing until the study gives
    # them a slope, or the custom model
    ({'custom_slope': [0, 0.31]}, _custom(cooling=(33.5, 10), slope=0), (0.31,),
     'custom_cooling_lower_limit (33.5) must not be above custom_cooling_upper_limit (10) (zone'),
    ({'comfort_standard': [2, 99], 'category': [80], 'comfort_mode': [3]}, _custom(heating=(40, 33.5), standard=2),
     (99, 80, 3), 'custom_heating_lower_limit (40) must not be above custom_heating_upper_limit (33.5) (zone'),
    # The limits of a regime of the custom model
    ({'custom_regime_1_cooling_lower_limit': (5, 25), 'custom_regime_1_cooling_upper_limit': (20, 35)}, REGIMES,
     (25, 20), 'cooling_lower_limit (25) must not be above cooling_upper_limit (20)'),
    ({'custom_regime_2_heating_upper_limit': [5, 30]}, REGIMES, (5.0,),
     'heating_lower_limit (10) must not be above heating_upper_limit (5'),
])
def test_set_parameters_tells_the_values_that_do_not_agree_with_those_of_the_models(model, capsys, parameters, changes,
                                                                                    wrong, said):
    from accim.sim.accis import modify_accis

    changed = copy.deepcopy(model)
    if changes is REGIMES:
        modify_accis(changed, comfort_standard=99, category=80, comfort_mode=3, custom_regimes=REGIMES)
    else:
        for program in input_programs(changed).values():
            _give(program, changes)
    study = _simulation('accim custom model' if any(name.startswith('custom') for name in parameters)
                        else 'accim predefined model')
    study.buildings, study.building = [changed], changed
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        study.set_parameters(parameters)
    [message] = [str(w.message) for w in caught if 'do not agree' in str(w.message)]
    assert said in message
    # And so say the simulations with them
    with pytest.raises(ValueError, match=re.escape(said)):
        _apply(changed, dict(zip(parameters, wrong)))


@needs_idd
def test_a_range_that_is_not_of_numbers_has_the_message_of_before(model, capsys):
    with pytest.raises(ValueError, match='values argument must be, FOR ALL CASES'):
        _set_parameters(model, {LOWER: ('5', 25), UPPER: (20, 35)})


@needs_idd
@pytest.mark.parametrize('parameters', [
    {LOWER: (5, 20), UPPER: (20, 35)},
    # Those of the models are 10 and 33.5 °C
    {LOWER: (5, 20), 'custom_cooling_offset': (2, 4)},
    {'custom_slope': (0.2, 0.6), 'custom_offset': (2, 4)},
    {UPPER: (10, 40)},
    # The full set leaves out the combinations of two lists of options that are not valid
    {LOWER: [5, 25], UPPER: [20, 35]},
    # They change no setpoint without a slope
    {'custom_slope': [0], LOWER: [40]},
])
def test_set_parameters_tells_nothing_if_every_simulation_can_be_made(model, capsys, parameters):
    assert _set_parameters(model, parameters) == []


@needs_idd
@pytest.mark.parametrize('parameters', [
    # The automatic opening of the windows, that of the model, does not use the opening factor
    {'opening_factor_min_temp_diff': [0.5, 7]},
    # A full set
    {MODE: [0, 1, 2], CONTROL: [0, 1, 2, 3, 4], 'opening_factor_max_temp_diff': [1, 6],
     'opening_factor_min_temp_diff': [1, 3]},
    # Of its combinations of the HVAC mode and the control, the full set only keeps that of mixed mode
    {MODE: [1, 2], CONTROL: [4], 'opening_factor_min_temp_diff': [0.5, 7]},
    # The thermostats do not have the setpoints in natural ventilation
    {MODE: [1], 'drift_mode': [2], 'setpoint_tolerance': [0.1, 1.5]},
    # The full set leaves out 24 °C with 23 °C, and the others are 2 K apart or more
    {'heating_setpoint_minimum': [20, 24], 'cooling_setpoint_maximum': [23, 26], 'setpoint_tolerance': [0.1, 1]},
    # The thermostats do not get the static setpoints with another comfort standard, nor in comfort mode 3
    {'static_heating_setpoint': [24], 'static_cooling_setpoint': [24.1]},
    {'comfort_standard': [1, 23], 'category': [2, 80], 'comfort_mode': [3], 'static_heating_setpoint': [24],
     'static_cooling_setpoint': [24.1]},
])
def test_set_parameters_tells_nothing_of_what_the_windows_do_not_use(model, parameters):
    assert _set_parameters(model, parameters, 'accim predefined model') == []


@needs_idd
@pytest.mark.parametrize('parameters, limits', [
    # The study gives the custom model neither a slope nor the comfort standard: the limits still mean nothing
    ({'custom_offset': [2, 4]}, _custom(cooling=(33.5, 10), slope=0)),
    ({'custom_slope': [0]}, _custom(cooling=(33.5, 10), slope=0)),
    ({'comfort_standard': [2], 'category': [80], 'comfort_mode': [3]}, _custom(cooling=(33.5, 10), standard=2)),
])
def test_set_parameters_tells_nothing_of_the_limits_that_change_nothing(model, capsys, parameters, limits):
    assert _set_parameters(model, parameters, 'accim custom model' if 'custom' in next(iter(parameters))
                           else 'accim predefined model', **limits) == []


# ----------------------------------------- the openings with which the automatic opening of the windows does not settle

@needs_idd
def test_a_study_tells_the_openings_with_which_the_automatic_opening_does_not_settle(model, tmp_path):
    from accim.parametric_and_optimisation.main import OptimisationSimulation
    from accim.sim.accis import load_idf

    def said(call):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            call()
        return [str(w.message) for w in caught if 'does not settle with the openings' in str(w.message)]

    def give(idf, height):
        for component in idf.idfobjects['AirflowNetwork:MultiZone:Component:DetailedOpening']:
            component.Height_Factor_for_Opening_Factor_1 = height

    # The study adds the ACCIS: as AddAccis, once for all its models. Their windows do not have the names of
    # DesignBuilder: accim opens those in full with 'vrf_mm' (check_ventilation)
    (tmp_path / 'input.idf').write_bytes(SAMPLE_IDF.read_bytes())
    buildings = [load_idf(tmp_path / 'input.idf') for _ in range(2)]
    for idf in buildings:
        give(idf, 0.05)
        for surface in idf.idfobjects['AirflowNetwork:MultiZone:Surface']:
            surface.Leakage_Component_Name = str(surface.Leakage_Component_Name).replace('_Win', '_Window')
        for component in idf.idfobjects['AirflowNetwork:MultiZone:Component:DetailedOpening']:
            component.Name = component.Name.replace('_Win', '_Window')

    def study(script_type='vrf_mm'):
        OptimisationSimulation(buildings=buildings, epws=['Seville.epw'], parameters_type='accim predefined model',
                               script_type=script_type, output_frequencies=['hourly'], verbose=False)

    [message] = said(study)
    assert 'ventilation_control 4' in message and 'Give them the same height' in message
    # (now they have it)
    assert said(study) == []

    def told(parameters, height=0.05, **inputs):
        changed = copy.deepcopy(model)
        give(changed, height)
        param_accis.modify_VentCtrl(changed, inputs.get('VentCtrl', 4))
        for program in input_programs(changed).values():
            set_inputs(program, inputs)
        simulation = _simulation('accim predefined model')
        simulation.buildings, simulation.building = [changed], changed
        return len(said(lambda: simulation.set_parameters(parameters)))

    # The parameters, of the zones to which they give it
    full_in_mixed_mode, air_conditioning = dict(HVACmode=2, VentCtrl=0), dict(HVACmode=0, VentCtrl=0)
    for parameters, inputs, times in (
            ({CONTROL: [0, 4]}, full_in_mixed_mode, 1), ({CONTROL: [0, 1]}, full_in_mixed_mode, 0),
            # (they keep the 0, which warn_of_ventilation_controls says)
            ({MODE: [0, 2]}, full_in_mixed_mode, 0),
            # The default of mixed mode, and another control
            ({MODE: [0, 2]}, air_conditioning, 1), ({MODE: [0, 1]}, air_conditioning, 0),
            ({MODE: [0, 2], CONTROL: [0, 1]}, air_conditioning, 0),
            ({MODE: [0, 2], CONTROL: [0, 4]}, air_conditioning, 1),
            ({CONTROL: [4]}, air_conditioning, 0),
            # Those that have it already
            ({CONTROL: [0, 4]}, {}, 0), ({MODE: [0, 2]}, {}, 0)):
        assert told(parameters, **inputs) == times, (parameters, inputs)
    # With an area in proportion
    assert told({CONTROL: [0, 4]}, height=1, **full_in_mixed_mode) == 0


# ------------------------------------------------------------------- the options that an earlier model does not have

def _refused(model, parameters):
    """The messages of the options that a model cannot have, when a study gets its parameters."""
    study = _simulation('accim predefined model')
    study.buildings, study.building = [model], model
    before = [list(program.fieldvalues) for program in model.idfobjects['EnergyManagementSystem:Program']]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        study.set_parameters(parameters)
    # (they are tried in a copy)
    assert before == [list(program.fieldvalues) for program in model.idfobjects['EnergyManagementSystem:Program']]
    return [str(w.message) for w in caught if 'cannot have some values' in str(w.message)]


@needs_idd
def test_set_parameters_tells_the_options_that_a_model_of_accim_1_0_does_not_have(model, capsys):
    options = {CONTROL: [0, 3, 4], 'comfort_standard': [1], 'category': [1, 2], 'comfort_mode': [3]}
    assert _refused(copy.deepcopy(model), options) == []
    # As in accim 1.0: the programs of mixed mode without the sensor of the design days
    changed = copy.deepcopy(model)
    param_accis.modify_VentCtrl(changed, 0)
    changed.removeidfobject(changed.getobject('EnergyManagementSystem:Sensor', 'DesignDay'))
    [message] = _refused(changed, options)
    assert 'its parameters (ventilation_control 4): ' in message and 'candidates without objectives' in message
    with pytest.raises(ValueError) as error:
        params_dicts.study_modifier(CONTROL)(changed, 4)
    assert str(error.value) in message
    assert _refused(changed, {CONTROL: [0, 3]}) == []


@pytest.mark.skipif(LEGACY_IDF is None, reason='needs the output IDF of accim 0.x of the repository')
def test_set_parameters_tells_the_options_that_a_model_of_accim_0_x_does_not_have(tmp_path, capsys):
    from accim.utils import get_building

    (tmp_path / 'legacy.idf').write_bytes(LEGACY_IDF.read_bytes())
    legacy = get_building(str(tmp_path / 'legacy.idf'))
    messages = _refused(legacy, {CONTROL: [0, 4], 'drift_mode': [0, 1], 'heating_setpoint_minimum': [18, 20],
                                 'max_wind_speed': [5, 10]})
    assert [re.search(r'its parameters \((.*?)\): ', message)[1] for message in messages] == [
        'ventilation_control 4', 'drift_mode 1', 'heating_setpoint_minimum 18, 20']


# ------------------------------------------------------------- the comfort standard, the category and the comfort mode

COMBINATION = ('comfort_standard', 'category', 'comfort_mode')


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('evaluate', [_parametric, _optimisation])
@pytest.mark.parametrize('combination, message', [
    ((2, 1, 3), r'Comfort standard 2 \(INT ASHRAE55\) has no category 1 \(it has \[80, 90\]\), so the EMS has no '
                r'setpoints \(zone .*get_valid_param_combinations'),
    ((4.0, 1.0, 2.0), r'Comfort standard 4 \(CHN GBT50785 Cold\) has no comfort mode 2 \(it has \[3\]\)'),
    ((1, 80, 1.1), r'has no category 80 \(it has \[1, 2, 3\]\) and no comfort mode 1.1 \(it has \[0, 1, 2, 3\]\)'),
])
def test_a_combination_without_setpoints_is_not_simulated(model, without_energyplus, evaluate, combination, message):
    # EnergyPlus stopped at the first timestep with 'Problem found in EMS EnergyPlus Runtime Language'
    with pytest.raises(ValueError, match=message):
        evaluate(model, dict(zip(COMBINATION, combination)))


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('evaluate', [_parametric, _optimisation])
@pytest.mark.parametrize('combination', [
    (2, 80, 3),
    # Not in the table, but the EMS has setpoints with them, always or out of the applicability limits
    (10, 85, 0), (17, 85, 1),
    # The category and the comfort mode that these comfort standards do not use
    (0, 80, 1), (99, 1, 3),
    # That which the models of accim 0.x do not have
    (11, 80, 0),
])
def test_the_combinations_with_setpoints_are_simulated(model, without_energyplus, evaluate, combination):
    with pytest.raises(_Simulated):
        evaluate(model, dict(zip(COMBINATION, combination)))


@pytest.mark.skipif(LEGACY_IDF is None, reason='needs the output IDF of accim 0.x of the repository')
def test_the_combinations_of_the_models_of_accim_0_x(tmp_path):
    from accim.utils import get_building

    (tmp_path / 'legacy.idf').write_bytes(LEGACY_IDF.read_bytes())
    legacy = get_building(str(tmp_path / 'legacy.idf'))
    _apply(copy.deepcopy(legacy), {'category': 85, 'comfort_standard': 10, 'comfort_mode': 0})
    # The table has comfort standard 11 in comfort mode 0, and the EMS code of accim 0.x does not: EnergyPlus stopped in
    # the first timestep, and nothing was said before
    without = (r'omfort standard 11 \(.*\) has no comfort mode 0 in the EMS code of accim 0.x, that of the model \(add '
               r'the ACCIS with this version of accim')
    with pytest.raises(ValueError, match=rf'^C{without}.*\), so the EMS has no setpoints\. Those of each'):
        _apply(copy.deepcopy(legacy), {'category': 80, 'comfort_standard': 11, 'comfort_mode': 0})
    _apply(copy.deepcopy(legacy), {'category': 80, 'comfort_standard': 11, 'comfort_mode': 3})
    plan = pd.DataFrame([(11, 80, 0), (11, 90, 0), (11, 80, 3), (10, 80, 0)], columns=COMBINATION)
    [message] = _told([(legacy, plan)])
    assert message.startswith('2 of the 4 rows of the plan have') and re.search(f': c{without}', message)
    with pytest.raises(ValueError, match=f'No simulation of this study can be made: 2 of the 2 .*c{without}'):
        _told([(legacy, plan.iloc[:2])])
    with pytest.raises(ValueError, match=r'has no category 3 .*, so the EMS has no setpoints\. Those of each'):
        _apply(legacy, {'category': 3})


def _told(plans, *what):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        param_accis.check_combinations(plans, *what)
    return [str(w.message) for w in caught]


@needs_idd
def test_the_combinations_of_a_plan_are_told(model):
    plan = pd.DataFrame([(2, 80, 3), (2, 1, 3), (2, 1, 3), (10, 85, 0), (2, 90, 3), (17, 85, 1), (1, 80, 1.1)],
                        columns=COMBINATION).assign(max_wind_speed=6)
    never, sometimes, always = _told([(model, plan)])
    assert ('3 of the 7 rows of the plan have a category or a comfort mode that the comfort standard does not have: '
            'comfort standard 2 (INT ASHRAE55) has no category 1 (it has [80, 90]); comfort standard 1 (INT EN16798) '
            'has no category 80' in never and 'cannot simulate them' in never and 'simulation_error' in never)
    assert '1 of the 7 rows of the plan has' in sometimes and 'comfort standard 17' in sometimes
    assert 'EnergyPlus stops when' in sometimes and 'simulation_error' not in sometimes
    assert '1 of the 7' in always and 'comfort standard 10' in always and 'EnergyPlus simulates them' in always
    assert _told([(model, plan.iloc[[0, 4]])]) == []
    # What the plan does not have is that of the zones of the model: comfort standard 1, category 1 and comfort mode 2
    assert _inputs(model, 'ComfStand', 'CAT', 'ComfMod') == (1, 1, 2)
    [message] = _told([(model, pd.DataFrame({'category': [1, 80, 2]})), (None, pd.DataFrame({'category': [80]}))])
    assert ('1 of the 4 rows of the plan of the 2 IDFs' in message
            and 'comfort standard 1 (INT EN16798) has no category 80 (it has [1, 2, 3]). ' in message)
    assert _told([(model, pd.DataFrame({'max_wind_speed': [6]}))]) == []


@needs_idd
def test_a_study_without_simulations_does_not_begin(model, tmp_path, monkeypatch, capsys):
    from accim.parametric_and_optimisation.main import OptimisationSimulation

    monkeypatch.chdir(tmp_path)
    (tmp_path / 'Seville.epw').write_text('')
    options = {'comfort_standard': [2], 'category': [1, 2], 'comfort_mode': [3]}
    message = (r'No simulation of this study can be made: 2 of the 2 .*no category 1 .*; .*no category 2 .* and '
               r'EnergyPlus cannot simulate them\.$')
    for study, run in ((_simulation('accim predefined model'), 'run_parametric_simulation'),
                       (OptimisationSimulation(buildings=None, epws=['Seville.epw'], bypass_add_accis=True,
                                               parameters_type='accim predefined model'), 'run_optimisation')):
        study.buildings, study.building, study.epws = [model], model, ['Seville.epw']
        study.set_parameters(options)
        study.set_output_readers(df_output_meter=pd.DataFrame({'key_name': ['Electricity:HVAC'],
                                                               'frequency': ['hourly']}))
        study.set_problem()
        plan = {} if run == 'run_optimisation' else {'df': pd.DataFrame(
            [(2, 1, 3), (2, 2, 3)], columns=COMBINATION)}
        # (and not the RuntimeError of a study whose simulations have all failed)
        with pytest.raises(ValueError, match=message):
            getattr(study, run)(out_dir='results', **plan)
