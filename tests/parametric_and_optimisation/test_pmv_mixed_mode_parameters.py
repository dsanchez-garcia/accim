"""Tests for the parameters of the mixed mode of the setpoints based on the PMV of the parametric module
(:mod:`accim.sim.pmv_mixed_mode`, 2026-12-24): ``pmv_mixed_mode``, ``pmv_mixed_mode_control`` (what decides when the
windows open, 2026-12-28), ``pmv_ventilation_control`` (how much they open, 2026-12-29),
``pmv_ventilation_setpoint_offset``, ``pmv_min_outdoor_temp``, ``pmv_max_wind_speed``,
``pmv_opening_factor_max_temp_diff``, ``pmv_opening_factor_min_temp_diff`` and ``pmv_min_opening_factor``, with the
parameters types ``'apmv setpoints'`` and ``'epmv setpoints'``. tests/core/test_pmv_mixed_mode.py checks the mixed
mode."""
import copy
import inspect
import pickle
import shutil
import warnings
from pathlib import Path

import numpy as np
import pytest

from accim.energyplus import default_energyplus_folder
from accim.parametric_and_optimisation import parameters, params_dicts
from accim.parametric_and_optimisation.funcs_for_besos import param_apmv
from accim.parametric_and_optimisation.main import ParametricSimulation
from accim.sim import pmv_mixed_mode as mm

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
needs_idd = pytest.mark.skipif(
    not ((default_energyplus_folder('25.1') / 'Energy+.idd').exists() and SAMPLE_IDF.exists()),
    reason='needs EnergyPlus 25.1 and the sample IDF of the repository')
ZONES = ('Block1_Zone1', 'Block1_Zone2')
PREFIX = 'pmv_'
#: The parameters, in the order of the inputs of the mixed mode, with their modifiers and their wrapper classes
NAMES = {
    'pmv_mixed_mode': (param_apmv.change_pmv_mixed_mode_all_zones, parameters.PmvMixedMode),
    'pmv_mixed_mode_control': (param_apmv.change_pmv_mixed_mode_control_all_zones, parameters.PmvMixedModeControl),
    'pmv_ventilation_control': (param_apmv.change_pmv_ventilation_control_all_zones,
                                parameters.PmvVentilationControl),
    'pmv_ventilation_setpoint_offset': (param_apmv.change_pmv_ventilation_setpoint_offset_all_zones,
                                        parameters.PmvVentilationSetpointOffset),
    'pmv_min_outdoor_temp': (param_apmv.change_pmv_min_outdoor_temp_all_zones, parameters.PmvMinOutdoorTemp),
    'pmv_max_wind_speed': (param_apmv.change_pmv_max_wind_speed_all_zones, parameters.PmvMaxWindSpeed),
    'pmv_opening_factor_max_temp_diff': (param_apmv.change_pmv_opening_factor_max_temp_diff_all_zones,
                                         parameters.PmvOpeningFactorMaxTempDiff),
    'pmv_opening_factor_min_temp_diff': (param_apmv.change_pmv_opening_factor_min_temp_diff_all_zones,
                                         parameters.PmvOpeningFactorMinTempDiff),
    'pmv_min_opening_factor': (param_apmv.change_pmv_min_opening_factor_all_zones, parameters.PmvMinOpeningFactor),
}
#: A value of each parameter that is not the default of its argument
VALUES = {'pmv_mixed_mode': 0, 'pmv_mixed_mode_control': 1, 'pmv_ventilation_control': 2,
          'pmv_ventilation_setpoint_offset': -0.2, 'pmv_min_outdoor_temp': 12.5, 'pmv_max_wind_speed': 6,
          'pmv_opening_factor_max_temp_diff': 8, 'pmv_opening_factor_min_temp_diff': 2, 'pmv_min_opening_factor': 0.5}
#: Those of what decides when the windows open and of how much they open, with which the programs of the zones change
CONTROLS = ('pmv_mixed_mode_control', 'pmv_ventilation_control')
#: The functions of the setpoints of the aPMV and of the ePMV, and the names of their indices in the EMS objects
INDICES = (('apply_apmv_setpoints', 'aPMV'), ('apply_epmv_setpoints', 'ePMV'))


def _simulation(parameters_type):
    return ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=parameters_type,
                                bypass_add_accis=True)


def test_the_parameters_of_the_mixed_mode():
    # The arguments of the mixed mode, in the order of its inputs, with the prefix
    assert list(NAMES) == list(VALUES) == [f'{PREFIX}{item.argument}' for item in mm.INPUTS]
    assert list(NAMES) == list(params_dicts.pmv_mixed_mode_params)
    assert list(NAMES)[1:] == [f'{PREFIX}{argument}' for argument in mm.ARGUMENTS]
    for name, (modifier, cls) in NAMES.items():
        for parameters_of_a_type in (params_dicts.pmv_mixed_mode_params, params_dicts.apmv_setpoints_params,
                                     params_dicts.epmv_setpoints_params, params_dicts.all_params):
            assert parameters_of_a_type[name] is modifier
        assert cls().name == name
        assert name in parameters.get_available_params_apmv_setpoints()
        assert name in parameters.get_available_params_epmv_setpoints()
        # The modifiers go to the processes of the simulations
        assert pickle.loads(pickle.dumps(modifier)) is modifier
        # They are neither of the accim models, whose mixed mode has its own parameters, nor of the setpoints of a hook
        for other in (params_dicts.accim_predef_model_params, params_dicts.accim_custom_model_params,
                      params_dicts.set_setpoints_params, params_dicts.sun2026_setpoints_params,
                      params_dicts.athb_setpoints_params, params_dicts.pmv_hook_setpoints_params):
            assert name not in other
    # After the other parameters of each parameters type
    for parameters_type, own in (('apmv setpoints', 9), ('epmv setpoints', 7)):
        available = _simulation(parameters_type).get_available_parameters()
        assert available[own:] == list(NAMES) and not set(available[:own]) & set(NAMES)
    # The prefix: all the parameters types share the names of their parameters, and seven of these arguments are
    # parameters of the ACCIS, with other modifiers (and, one of them, with other units)
    taken = [name[len(PREFIX):] for name in NAMES if name[len(PREFIX):] in params_dicts.all_params]
    assert taken == [name[len(PREFIX):] for name in NAMES if name not in ('pmv_mixed_mode', 'pmv_min_outdoor_temp')]
    for name in taken:
        assert params_dicts.all_params[name] is params_dicts.accim_predef_model_params[name]
        assert name not in params_dicts.apmv_setpoints_params and name not in params_dicts.epmv_setpoints_params
    # pmv_mixed_mode, pmv_mixed_mode_control and pmv_ventilation_control take their two values as options; the others,
    # also a range
    for name, options in (('pmv_mixed_mode', [0, 1]), ('pmv_mixed_mode_control', [0, 1]),
                          ('pmv_ventilation_control', [2, 4])):
        descriptor = parameters.accis_parameter(name, options).value_descriptors[0]
        assert descriptor.name == name and list(descriptor.options) == options
    descriptor = parameters.accis_parameter('pmv_max_wind_speed', (3.0, 8.0)).value_descriptors[0]
    assert (descriptor.name, descriptor.min, descriptor.max) == ('pmv_max_wind_speed', 3.0, 8.0)


def test_a_plan_with_the_parameters_of_the_mixed_mode():
    simulation = _simulation('epmv setpoints')
    simulation.set_parameters(accis_params_dict={'pmv_max_wind_speed': [1, 2.5], 'pmv_mixed_mode_control': [0, 1]})
    simulation.set_problem()
    simulation.sampling_full_set()
    names = [parameter.value_descriptors[0].name for parameter in simulation.problem.parameters]
    assert names == ['pmv_max_wind_speed', 'pmv_mixed_mode_control']
    # set_parameters makes floats of the options: those of pmv_mixed_mode_control are 0.0 and 1.0
    assert simulation.parameters_values_df[names].values.tolist() == [[1.0, 0.0], [1.0, 1.0], [2.5, 0.0], [2.5, 1.0]]
    simulation.set_parameters(accis_params_dict={'pmv_max_wind_speed': (3, 10), 'pmv_min_opening_factor': (0, 1)})
    assert simulation.descriptors_has_range and len(simulation.parameters_list) == 2
    # The names without the prefix are parameters of the ACCIS, not of these parameters types; and these, not of the
    # accim models
    for parameters_type in ('apmv setpoints', 'epmv setpoints'):
        with pytest.raises(ValueError, match=rf"not allowed in parameters_type {parameters_type}: "
                                             rf"\['mixed_mode_control', 'max_wind_speed'\]"):
            _simulation(parameters_type).set_parameters(
                accis_params_dict={'mixed_mode_control': [0, 1], 'pmv_mixed_mode': [0, 1], 'max_wind_speed': [5, 6]})
    with pytest.raises(ValueError, match=r"not allowed in parameters_type accim predefined model: "
                                         r"\['pmv_mixed_mode'\]"):
        _simulation('accim predefined model').set_parameters(accis_params_dict={'pmv_mixed_mode': [0, 1]})


def _model(folder, apply='apply_apmv_setpoints', **arguments):
    """The sample model with the VRF system of accim and the setpoints of an index (those of the aPMV by default; None
    for none), without the mixed mode unless the arguments give it."""
    from accim.sim import apmv
    from accim.sim.accis import load_idf

    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    building = load_idf(folder / 'model.idf')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
        if apply is not None:
            getattr(apmv, apply)(building, output_frequencies=['hourly'], verbose=False, **arguments)
    return building


def _objects(building):
    """The objects of a model, by type and in their order, as lists of the texts of their fields: two models with the
    same ones are the same model (their text, which eppy writes slowly, is the same)."""
    return {key: [[str(value) for value in obj.fieldvalues] for obj in building.idfobjects[key]]
            for key in building.idfobjects if len(building.idfobjects[key])}


def _programs(building):
    return {str(program.Name): [str(line).strip() for line in program.fieldvalues[2:]]
            for program in building.idfobjects['EnergyManagementSystem:Program']}


def _outputs(building):
    return [(str(output.Key_Value), str(output.Variable_Name), str(output.Reporting_Frequency))
            for output in building.idfobjects['Output:Variable']]


def _defaults():
    """The inputs of a zone in mixed mode with the defaults of its arguments (a zone with 'default' does not have that of
    what decides when the windows open)."""
    return {'mixed_mode': 1, **{argument: mm.DEFAULTS[argument] for argument in mm.ARGUMENTS
                                if argument != 'mixed_mode_control'}}


@needs_idd
@pytest.mark.parametrize('apply, index', INDICES)
def test_the_parameters_set_the_inputs_of_all_the_zones(tmp_path, apply, index):
    # A model in mixed mode (that of the function of the setpoints): each parameter sets its input in all the zones,
    # and keeps the others
    building = _model(tmp_path, apply, mixed_mode=True)
    expected = _defaults()
    assert mm.mixed_mode_zones(building) == {zone: expected for zone in ZONES}
    # (a study can remove outputs of the mixed mode from its model: here, that of the opening factor of each zone)
    removed = [output for output in building.idfobjects['Output:Variable']
               if str(output.Variable_Name).startswith('Window Opening Factor_')]
    assert len(removed) == len(ZONES)
    for output in removed:
        building.removeidfobject(output)
    outputs = _outputs(building)
    for name, value in VALUES.items():
        # The wrapper class, which calls the modifier
        NAMES[name][1]().modify(building, value)
        expected[name[len(PREFIX):]] = value
        assert mm.mixed_mode_zones(building) == {zone: expected for zone in ZONES}, name
    # The lines of the inputs, after those of the index, and the programs of the zones, which read that index and have
    # the lines of the rule and no longer those of the automatic opening
    programs = _programs(building)
    for zone in ZONES:
        assert programs[f'set_zone_input_data_{zone}'][-len(mm.INPUTS):] == [
            f'set {item.variable}_{zone} = {VALUES[PREFIX + item.argument]}' for item in mm.INPUTS]
        program = programs[f'{mm.PROGRAM_PREFIX}{zone}']
        windows = [line.split()[1] for line in program if line.startswith(f'set {mm.ACTUATOR_PREFIX}')]
        assert len(windows) == 3 and program == mm.program_lines(index, zone, windows, rule=True)
    in_the_model = list(mm.mixed_mode_zones(building))
    assert sorted(in_the_model) == sorted(ZONES)
    assert programs[mm.INIT_PROGRAM] == mm.init_program_lines(in_the_model)
    # ... which come back with 4
    NAMES['pmv_ventilation_control'][0](building, 4)
    programs = _programs(building)
    for zone in ZONES:
        program = programs[f'{mm.PROGRAM_PREFIX}{zone}']
        windows = [line.split()[1] for line in program if line.startswith(f'set {mm.ACTUATOR_PREFIX}')]
        assert program == mm.program_lines(index, zone, windows, rule=True, automatic=True)
    assert programs[mm.INIT_PROGRAM] == mm.init_program_lines(in_the_model, ZONES)
    # The outputs that were removed do not come back with the parameters, and there are no new ones: those that the rule
    # and the automatic opening add are at timestep frequency only, which this model does not have
    assert _outputs(building) == outputs


@needs_idd
def test_the_outputs_of_the_rule_and_of_the_automatic_opening_that_their_parameters_give(tmp_path):
    building = _model(tmp_path, mixed_mode=True, ventilation_control=2)
    for output in [output for output in building.idfobjects['Output:Variable']
                   if str(output.Variable_Name).startswith('Occupied hours_')]:
        building.newidfobject('Output:Variable', Key_Value=output.Key_Value, Variable_Name=output.Variable_Name,
                              Reporting_Frequency='Timestep')
    outputs = _outputs(building)
    NAMES['pmv_mixed_mode_control'][0](building, 1)
    given = [output for output in _outputs(building) if output not in outputs]
    assert {frequency for _, _, frequency in given} == {'Timestep'}
    assert sorted({variable for _, variable, _ in given}) == sorted(
        f'{output}_{zone}' for zone in ZONES for output in mm.RULE_OUTPUTS)
    # ... and that of 'default' takes them back
    NAMES['pmv_mixed_mode_control'][0](building, 'default')
    assert _outputs(building) == outputs
    # So does the parameter of how much the windows open
    NAMES['pmv_ventilation_control'][0](building, 4)
    given = [output for output in _outputs(building) if output not in outputs]
    assert {frequency for _, _, frequency in given} == {'Timestep'}
    assert sorted({variable for _, variable, _ in given}) == sorted(
        f'{output}_{zone}' for zone in ZONES for output in mm.AUTOMATIC_OUTPUTS)
    NAMES['pmv_ventilation_control'][0](building, 2)
    assert _outputs(building) == outputs


@needs_idd
@pytest.mark.parametrize('name, apply', [(name, INDICES[position % 2][0]) for position, name in enumerate(NAMES)])
def test_a_parameter_gives_the_mixed_mode_to_a_model_without_it(tmp_path, name, apply):
    # Each parameter alone, in a model without the mixed mode (with the setpoints of the aPMV and of the ePMV, in
    # turns): the model gets it with the defaults of its arguments, and then the input of the parameter
    building = _model(tmp_path, apply)
    assert not mm.has_mixed_mode(building)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        NAMES[name][0](building, VALUES[name])
    expected = dict(_defaults(), **{name[len(PREFIX):]: VALUES[name]})
    assert mm.mixed_mode_zones(building) == {zone: expected for zone in ZONES}
    # The zones have the state of the automatic opening, their default, but with ventilation control 2
    assert (mm.INIT_PROGRAM in _programs(building)) == (name != 'pmv_ventilation_control')


@needs_idd
@pytest.mark.parametrize('before, control', [(dict(), 2), (dict(mixed_mode=True, ventilation_control=2), 4)])
def test_the_parameters_of_the_rule_and_of_the_automatic_opening_come_in_any_order(tmp_path, before, control):
    # Before the parameters of the windows, among them and after them: the same objects, with the sensors, the global
    # variables and the outputs of the EMS in another order. The automatic opening goes from the zones, which had it by
    # default, and comes to those that did not have it
    others = [name for name in NAMES if name not in CONTROLS]
    values = dict(VALUES, pmv_ventilation_control=control)
    expected = {name[len(PREFIX):]: value for name, value in values.items()}
    models = []
    for position, both in ((0, CONTROLS), (3, CONTROLS[::-1]), (len(others), CONTROLS)):
        building = _model(tmp_path / str(position), 'apply_epmv_setpoints', **before)
        for name in [*others[:position], *both, *others[position:]]:
            NAMES[name][0](building, values[name])
        assert mm.mixed_mode_zones(building) == {zone: expected for zone in ZONES}
        models.append(_objects(building))
    for kind in ('SENSOR', 'GLOBALVARIABLE', 'OUTPUTVARIABLE'):
        for model in models:
            model[f'ENERGYMANAGEMENTSYSTEM:{kind}'].sort(key=str)
    assert models[0] == models[1] == models[2]


@needs_idd
def test_the_differences_of_the_opening_factor_come_in_any_order(tmp_path):
    widest, narrowest = (NAMES[f'pmv_opening_factor_{end}_temp_diff'][0] for end in ('max', 'min'))

    def pair(building):
        return {(inputs['opening_factor_max_temp_diff'], inputs['opening_factor_min_temp_diff'])
                for inputs in mm.mixed_mode_zones(building).values()}

    # Both below the 1 K of the minimum difference of the model (its maximum one is 6 K): the maximum one, given first,
    # crosses it on the way. Both orders give the model of the pair, that of the function of the setpoints with it
    given = dict(mixed_mode=True, ventilation_control=2)
    first, second = _model(tmp_path / 'first', **given), _model(tmp_path / 'second', **given)
    widest(first, 0.5)
    assert pair(first) == {(0.5, 1)}
    narrowest(first, 0.2)
    narrowest(second, 0.2)
    widest(second, 0.5)
    written = _model(tmp_path / 'written', opening_factor_max_temp_diff=0.5, opening_factor_min_temp_diff=0.2, **given)
    assert _objects(first) == _objects(second) == _objects(written) and pair(first) == {(0.5, 0.2)}
    # Both above the maximum difference that the models have now: the minimum one, given first, crosses it on the way
    narrowest(first, 8)
    assert pair(first) == {(0.5, 8)}
    widest(first, 10)
    widest(second, 10)
    narrowest(second, 8)
    assert _objects(first) == _objects(second) and pair(first) == {(10, 8)}
    # A pair that stays crossed is taken as it is: the opening factor is then a step at the maximum difference
    widest(first, 3)
    assert pair(first) == {(3, 8)}


@needs_idd
def test_the_model_of_a_value_does_not_depend_on_the_model_before(tmp_path):
    change = param_apmv.change_pmv_mixed_mode_all_zones
    # 1 in a model without the mixed mode: the model that the function of the setpoints writes with mixed_mode=True
    fresh = _model(tmp_path / 'fresh')
    plain = _objects(fresh)
    direct = _model(tmp_path / 'direct', mixed_mode=True)
    change(fresh, 1)
    assert _objects(fresh) == _objects(direct) and _objects(fresh) != plain
    # and that of 1 after 1 and 0
    again = _model(tmp_path / 'again')
    for value in (1, 0, 1):
        change(again, value)
    assert _objects(again) == _objects(fresh)
    # 0 is the same model from one without the mixed mode and from that of the function of the setpoints: a model
    # prepared for the mixed mode, with its windows closed, which is not the model without the mixed mode
    change(again, 0)
    change(direct, 0)
    assert _objects(again) == _objects(direct) and _objects(again) != plain
    assert mm.mixed_mode_zones(again) == {zone: dict(_defaults(), mixed_mode=0) for zone in ZONES}
    # The models of 1 and of 0 only differ in that input of each zone
    one, none = _objects(fresh), _objects(again)
    programs = 'ENERGYMANAGEMENTSYSTEM:PROGRAM'
    assert [key for key in one if one[key] != none.get(key)] == [programs] and set(one) == set(none)
    assert [len(fields) for fields in one[programs]] == [len(fields) for fields in none[programs]]
    different = [(first.strip(), second.strip()) for with_one, with_none in zip(one[programs], none[programs])
                 for first, second in zip(with_one, with_none) if first != second]
    assert sorted(different) == [(f'set mixed_mode_{zone} = 1', f'set mixed_mode_{zone} = 0') for zone in ZONES]
    # The rule that its parameter gives is that of the function of the setpoints: the same objects, with those that the
    # rule adds (EMS global variables, sensors and outputs) in another place among those of their types
    param_apmv.change_pmv_mixed_mode_control_all_zones(fresh, 1)
    given = _objects(fresh)
    written = _objects(_model(tmp_path / 'rule', mixed_mode=True, mixed_mode_control='rule'))
    moved = {key for key in given if given[key] != written.get(key)}
    assert moved <= {'ENERGYMANAGEMENTSYSTEM:GLOBALVARIABLE', 'ENERGYMANAGEMENTSYSTEM:OUTPUTVARIABLE',
                     'ENERGYMANAGEMENTSYSTEM:SENSOR', 'OUTPUT:VARIABLE'} and set(given) == set(written)
    assert all(sorted(given[key]) == sorted(written[key]) for key in moved)
    # ... and that of 'default', after it, the model of before
    param_apmv.change_pmv_mixed_mode_control_all_zones(fresh, 0)
    assert _objects(fresh) == one
    # So is the ventilation control 2 that its parameter gives, and the automatic opening after it, whose objects are
    # then the last ones of their types
    param_apmv.change_pmv_ventilation_control_all_zones(fresh, 2)
    assert _objects(fresh) == _objects(_model(tmp_path / 'opening factor', mixed_mode=True, ventilation_control=2))
    param_apmv.change_pmv_ventilation_control_all_zones(fresh, 4)
    given = _objects(fresh)
    moved = {key for key in given if given[key] != one.get(key)}
    assert moved <= {'ENERGYMANAGEMENTSYSTEM:GLOBALVARIABLE', 'ENERGYMANAGEMENTSYSTEM:OUTPUTVARIABLE',
                     'ENERGYMANAGEMENTSYSTEM:SENSOR', 'OUTPUT:VARIABLE'} and set(given) == set(one)
    assert all(sorted(given[key]) == sorted(one[key]) for key in moved)


@needs_idd
def test_a_study_of_the_opening_factor_without_the_ventilation_control_that_uses_it(tmp_path, monkeypatch):
    # The automatic opening, the default since 2026-12-29, does not use the three parameters of the opening factor: the
    # simulations of a study that varies them in models with it would be the same one, and it is told when they are set
    monkeypatch.chdir(tmp_path)

    def warned(simulation, **given):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            simulation.set_parameters(accis_params_dict=given)
        messages = [str(warning.message) for warning in caught]
        return [message for message in messages if 'change nothing in the simulations' in message]

    def study(building):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            return ParametricSimulation(buildings=[building], epws=['Test.epw'], parameters_type='apmv setpoints',
                                        output_frequencies=['hourly'], bypass_add_accis=True, verbose=False)

    factors = dict(pmv_min_opening_factor=[0.25, 1], pmv_opening_factor_max_temp_diff=[4, 6])
    # A model without the mixed mode gets it with the default from any parameter; one with it can have it
    for simulation in (study(_model(tmp_path / 'without')), study(_model(tmp_path / 'default', mixed_mode=True))):
        [message] = warned(simulation, **factors)
        assert message.startswith("The parameters ['pmv_opening_factor_max_temp_diff', 'pmv_min_opening_factor'] "
                                  'change nothing in the simulations of this study: they are those of ventilation '
                                  'control 2 ')
        assert "Add the parameter 'pmv_ventilation_control' with 2" in message
        assert len(warned(simulation, pmv_ventilation_control=[4], pmv_min_opening_factor=[0.25, 1])) == 1
        # Not with 2 among the values of its parameter, nor without those of the opening factor
        assert not warned(simulation, pmv_ventilation_control=[2, 4], **factors)
        assert not warned(simulation, pmv_ventilation_control=[2], **factors)
        assert not warned(simulation, pmv_max_wind_speed=[5, 6], pmv_ventilation_control=[4])
    # Nor if a zone of the model has ventilation control 2, also one written before 2026-12-29, without its line
    building = _model(tmp_path / 'of a zone', mixed_mode=True, ventilation_control={'Block1:Zone1': 2})
    assert not warned(study(building), **factors)
    program = building.getobject('EnergyManagementSystem:Program', 'set_zone_input_data_Block1_Zone1')
    program.obj[2:] = [line for line in program.fieldvalues[2:] if 'ventilation_control' not in str(line)]
    assert not warned(study(building), **factors)
    assert len(warned(study(building), pmv_ventilation_control=[4], **factors)) == 1
    # A plan without models says nothing
    assert not warned(_simulation('epmv setpoints'), **factors)


@needs_idd
def test_the_values_and_the_models_that_the_parameters_do_not_take(tmp_path):
    # A value that is not valid, before anything changes: a model without the mixed mode does not get it
    building = _model(tmp_path / 'values')
    before = _objects(building)
    for name, value, message in (
            ('pmv_mixed_mode', 2, 'mixed_mode must be True or False, not 2'),
            ('pmv_mixed_mode', 0.5, 'mixed_mode must be True or False, not 0.5'),
            ('pmv_mixed_mode', np.float64('nan'), 'mixed_mode must be True or False, not nan'),
            ('pmv_mixed_mode', 'yes', "mixed_mode must be True or False, not 'yes'"),
            ('pmv_mixed_mode', None, 'mixed_mode must be True or False, not None'),
            ('pmv_ventilation_setpoint_offset', float('nan'), 'ventilation_setpoint_offset must be a number, not nan'),
            ('pmv_min_outdoor_temp', float('-inf'), 'min_outdoor_temp must be a number, not -inf'),
            ('pmv_max_wind_speed', -1, 'max_wind_speed must be 0 or more, not -1'),
            ('pmv_max_wind_speed', None, 'max_wind_speed must be a number, not None'),
            ('pmv_max_wind_speed', '3', "max_wind_speed must be a number, not '3'"),
            ('pmv_max_wind_speed', np.bool_(True), 'max_wind_speed must be a number, not True'),
            ('pmv_opening_factor_max_temp_diff', -1, 'opening_factor_max_temp_diff must be 0 or more'),
            ('pmv_opening_factor_min_temp_diff', np.float64(-0.5), 'opening_factor_min_temp_diff must be 0 or more'),
            ('pmv_min_opening_factor', 1.2, 'min_opening_factor must be 1 or less, not 1.2'),
            ('pmv_min_opening_factor', -0.1, 'min_opening_factor must be 0 or more'),
            ('pmv_mixed_mode_control', 2, "mixed_mode_control must be 'default' or 'rule'"),
            ('pmv_mixed_mode_control', 0.5, "mixed_mode_control must be 'default' or 'rule'"),
            ('pmv_mixed_mode_control', None, "mixed_mode_control must be 'default' or 'rule'"),
            ('pmv_mixed_mode_control', 'trial_and_lock', "mixed_mode_control must be 'default' or 'rule'"),
            ('pmv_ventilation_control', 0, 'ventilation_control must be 2 .* or 4 .*, not 0'),
            ('pmv_ventilation_control', 3.0, 'ventilation_control must be 2 .* or 4 .*, not 3.0'),
            ('pmv_ventilation_control', '4', "ventilation_control must be 2 .* or 4 .*, not '4'"),
            ('pmv_ventilation_control', None, 'ventilation_control must be 2 or 4, not None')):
        with pytest.raises(ValueError, match=message):
            NAMES[name][0](building, value)
        assert _objects(building) == before, (name, value)
    assert not mm.has_mixed_mode(building)

    # A model without the setpoints of an index derived from the PMV
    without = _model(tmp_path / 'setpoints', apply=None)
    before = _objects(without)
    for name, value in (('pmv_mixed_mode', 1), ('pmv_mixed_mode_control', 1), ('pmv_ventilation_control', 4)):
        with pytest.raises(ValueError, match='have no setpoints of an index derived from the PMV'):
            NAMES[name][0](without, value)
    assert _objects(without) == before
    # A model whose windows the EMS cannot open (without the AirflowNetwork): no zone gets the mixed mode, also with 0,
    # and the model stays as it was
    closed = _model(tmp_path / 'windows')
    for key in list(closed.idfobjects):
        if key.upper().startswith('AIRFLOWNETWORK'):
            closed.removeallidfobjects(key)
    before = _objects(closed)
    for value in (1, 0):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            with pytest.raises(ValueError, match='The model has no zones in mixed mode with the setpoints based on '
                                                 'the PMV'):
                param_apmv.change_pmv_mixed_mode_all_zones(closed, value)
        assert [warning for warning in caught
                if 'The EMS cannot open the windows of the model in mixed mode' in str(warning.message)]
    assert not mm.has_mixed_mode(closed) and _objects(closed) == before


@needs_idd
def test_no_modifier_changes_a_model_with_the_changeover_of_a_development_version(tmp_path):
    # From 2026-12-24 to 2026-12-28 (never in a published version) the mixed mode could have a changeover from the
    # cooling to the windows, which this version does not know: until 2026-12-29 the modifiers of the setpoints and of
    # the inputs of the PMV changed those models without a word (all of them are here: a new one must refuse them too)
    building = _model(tmp_path / 'a', mixed_mode=True)
    program = building.getobject('EnergyManagementSystem:Program', 'set_zone_input_data_Block1_Zone2')
    program.obj[2:] = [*program.fieldvalues[2:], 'set changeover_temp_diff_Block1_Zone2 = 2']
    before = _objects(building)
    modifiers = {name: function for name, function in vars(param_apmv).items()
                 if name.startswith('change_') and inspect.isfunction(function)}
    assert len(modifiers) > 20
    for name, modify in modifiers.items():
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            with pytest.raises(ValueError, match=r"'Block1_Zone2' has the changeover .* of a development version"):
                modify(building, 4 if name == 'change_pmv_ventilation_control_all_zones' else 1)
        assert _objects(building) == before, name


@needs_idd
def test_the_rows_of_a_plan_in_a_copy_of_the_model_of_a_study(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        simulation = ParametricSimulation(buildings=[building], epws=['Test.epw'], parameters_type='apmv setpoints',
                                          output_frequencies=['hourly'], bypass_add_accis=True, verbose=False)
    simulation.set_parameters(accis_params_dict={'pmv_max_wind_speed': [5], 'pmv_mixed_mode_control': [0, 1],
                                                 'pmv_mixed_mode': [0, 1]})
    simulation.set_problem()
    simulation.sampling_full_set()
    plan = simulation.parameters_values_df
    assert len(plan) == 4 and list(plan.columns[:3]) == [
        'pmv_max_wind_speed', 'pmv_mixed_mode_control', 'pmv_mixed_mode']
    # As BESOS does in each simulation: a copy of the model of the study, and the modifiers of the parameters in their
    # order, with the numbers of numpy of the row of the plan (here, two rows in the same copy)
    current = copy.deepcopy(simulation.building)
    for row, (control, mode) in ((3, (1, 1)), (0, (0, 0)), (2, (1, 0))):
        for parameter in simulation.problem.parameters:
            value = plan[parameter.value_descriptors[0].name].iloc[row]
            assert isinstance(value, np.float64)
            parameter.selector.set(current, value)
        # (the zones with 'default' do not have its input)
        expected = dict(_defaults(), mixed_mode=mode, max_wind_speed=5, **({'mixed_mode_control': 1} if control else {}))
        assert mm.mixed_mode_zones(current) == {zone: expected for zone in ZONES}
    # The model of the study is not changed: its simulations get the mixed mode from the parameters
    assert not mm.has_mixed_mode(simulation.building)
    # The other numbers of a plan: the options of pmv_mixed_mode are floats (set_parameters), and the plans can have
    # integers and booleans of numpy
    for name, value, kept in (('pmv_mixed_mode', 1.0, 1), ('pmv_mixed_mode', np.int64(0), 0),
                              ('pmv_mixed_mode', np.bool_(True), 1), ('pmv_mixed_mode', 0.0, 0),
                              ('pmv_mixed_mode', True, 1),
                              ('pmv_ventilation_setpoint_offset', np.float64(-0.25), -0.25),
                              ('pmv_min_outdoor_temp', np.int64(-5), -5), ('pmv_max_wind_speed', np.float32(7.5), 7.5),
                              ('pmv_min_opening_factor', np.float64(1.0), 1),
                              ('pmv_opening_factor_max_temp_diff', np.int32(7), 7),
                              ('pmv_mixed_mode_control', np.float64(1.0), 1),
                              ('pmv_mixed_mode_control', np.int64(1), 1),
                              ('pmv_ventilation_control', np.int64(2), 2),
                              ('pmv_ventilation_control', np.float64(4.0), 4)):
        parameters.accis_parameter(name, [float(value)]).selector.set(current, value)
        values = [inputs[name[len(PREFIX):]] for inputs in mm.mixed_mode_zones(current).values()]
        assert values == [kept] * len(ZONES) and {type(number) for number in values} <= {int, float}, (name, value)
    # The programs have all of them as numbers of Python
    assert _programs(current)['set_zone_input_data_Block1_Zone1'][-len(mm.INPUTS):] == [
        'set mixed_mode_Block1_Zone1 = 1', 'set mixed_mode_control_Block1_Zone1 = 1',
        'set ventilation_control_Block1_Zone1 = 4',
        'set vent_sp_offset_Block1_Zone1 = -0.25', 'set min_outdoor_temp_Block1_Zone1 = -5',
        'set max_wind_speed_Block1_Zone1 = 7.5', 'set vof_max_temp_diff_Block1_Zone1 = 7',
        'set vof_min_temp_diff_Block1_Zone1 = 1', 'set vof_min_Block1_Zone1 = 1']
