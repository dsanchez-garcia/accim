"""Tests for the parameters types 'athb setpoints' and 'pmv hook setpoints' of the parametric module (accim 1.2.0): the
setpoints of the adaptive thermal heat balance (ATHB) of :func:`accim.sim.comfort_hooks.apply_athb_setpoints` and those
of the PMV of Fanger as temperature setpoints (``apply_pmv_hook_setpoints``), which a hook of the backend of the Python
API of EnergyPlus gives to the ACCIS, as those of the SET (``test_set_setpoints_parameters.py``).

The models keep the arguments of these hooks too (``tests/core/test_hook_arguments.py``), which the modifiers of
``param_hooks`` change, and BESOS simulates them with the hook made from each file, in a new process. The last tests
simulate the sample model with EnergyPlus 25.1: each row of a parametric simulation gives the results, digit by digit,
of the simulation of its model with the hook made with the values of the row.
"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip('besos')

from accim.parametric_and_optimisation import parameters, params_dicts, set_setpoints  # noqa: E402
from accim.parametric_and_optimisation.funcs_for_besos import param_accis, param_hooks  # noqa: E402
from accim.parametric_and_optimisation.main import OptimisationSimulation  # noqa: E402
from accim.sim import comfort_hooks as ch  # noqa: E402
from accim.sim.ems.hook_arguments import hook_arguments  # noqa: E402

from .test_set_setpoints_parameters import (  # noqa: E402
    EPW,
    METERS,
    SET_ARGUMENTS,
    ZONES,
    _accis_model,
    _column,
    _empty_simulation,
    _pythermalcomfort,
    _run,
    _sample_model,
    _simulation,
    needs_energyplus,
    needs_idd,
)

ATHB_NAMES = ['athb_cooling_setpoint', 'athb_heating_setpoint', 'athb_met', 'athb_air_speed', 'athb_clo']
PMV_HOOK_NAMES = ['pmv_hook_cooling_setpoint', 'pmv_hook_heating_setpoint', 'pmv_hook_met', 'pmv_hook_clo',
                  'pmv_hook_air_speed']
#: The occupants of the PMV of the hook as numbers (by default, the hook reads them from the People objects)
PMV_ARGUMENTS = {'met': 1.2, 'clo': 0.6, 'air_speed': 0.1}
#: The pairs of setpoints of the two parameters types: the parameters (heating, cooling) and what the messages call them
PAIRS = ((('athb_heating_setpoint', 'athb_cooling_setpoint'), 'the ATHB'),
         (('pmv_hook_heating_setpoint', 'pmv_hook_cooling_setpoint'), 'the PMV'))


# The parameters -----------------------------------------------------------------------------------------------------

def test_the_parameters_of_the_setpoints_of_the_athb_and_of_the_pmv():
    hook_names = list(params_dicts.hook_accis_params)
    # Between them, the parameters of the schedules of the People objects (test_people_inputs_parameters.py): the
    # hook of the ATHB never reads the clothing insulation of the People objects
    people_names = list(params_dicts.people_inputs_params)
    athb = _empty_simulation('athb setpoints')
    assert athb.is_athb_setpoints and athb.is_hook_setpoints and not athb.is_pmv_hook_setpoints
    assert athb.get_available_parameters() == ATHB_NAMES + [
        name for name in people_names if not name.startswith('clothing_insulation')] + hook_names
    assert parameters.get_available_params_athb_setpoints() == athb.get_available_parameters()
    pmv = _empty_simulation('pmv hook setpoints')
    assert pmv.is_pmv_hook_setpoints and pmv.is_hook_setpoints and not pmv.is_athb_setpoints
    assert pmv.get_available_parameters() == PMV_HOOK_NAMES + people_names + hook_names
    assert parameters.get_available_params_pmv_hook_setpoints() == pmv.get_available_parameters()
    for simulation in (athb, pmv):
        # Their setpoints are temperature setpoints of the ACCIS, as those of the SET
        assert simulation.setpoint_type == 'temperature'
        assert not (simulation.is_set_setpoints or simulation.is_sun2026_setpoints or simulation.is_accim_predef_model
                    or simulation.is_accim_custom_model or simulation.is_apmv_setpoints or simulation.is_epmv_setpoints)
    # The other parameters types do not have them, and those of the SET are also those of a hook
    for parameters_type in ('accim predefined model', 'accim custom model', 'apmv setpoints', 'epmv setpoints',
                            'set setpoints', 'sun2026 setpoints'):
        other = _empty_simulation(parameters_type)
        assert not (other.is_athb_setpoints or other.is_pmv_hook_setpoints)
        assert other.is_hook_setpoints == (parameters_type in ('set setpoints', 'sun2026 setpoints'))
        assert not set(ATHB_NAMES + PMV_HOOK_NAMES) & set(other.get_available_parameters())
    assert not set(ATHB_NAMES) & set(pmv.get_available_parameters())
    assert not set(PMV_HOOK_NAMES) & set(athb.get_available_parameters())
    # The modifiers are those of param_hooks, found by the name of the parameter whatever the parameters type is: so
    # the parameters of the PMV of the hook are not pmv_cooling_setpoint and pmv_heating_setpoint, those of the
    # setpoints of the aPMV and of the ePMV
    for name in ATHB_NAMES + PMV_HOOK_NAMES:
        assert params_dicts.all_params[name] is getattr(param_hooks, f'modify_{name}')
    for name in ('pmv_cooling_setpoint', 'pmv_heating_setpoint'):
        assert params_dicts.all_params[name].__module__ != param_hooks.__name__
        assert name in _empty_simulation('apmv setpoints').get_available_parameters()
    assert params_dicts.athb_setpoints_params['athb_met'] is param_hooks.modify_athb_met
    assert params_dicts.pmv_hook_setpoints_params['pmv_hook_clo'] is param_hooks.modify_pmv_hook_clo
    # The parameters of the ACCIS that act on the setpoints of a hook are those of the parameters types of the SET
    for parameters_dictionary in (params_dicts.athb_setpoints_params, params_dicts.pmv_hook_setpoints_params):
        for name in hook_names:
            assert parameters_dictionary[name] is params_dicts.hook_accis_params[name]


def test_the_wrappers_and_the_descriptors_of_the_athb_and_of_the_pmv():
    for cls, name in ((parameters.AthbCoolingSetpoint, 'athb_cooling_setpoint'),
                      (parameters.AthbHeatingSetpoint, 'athb_heating_setpoint'),
                      (parameters.AthbMet, 'athb_met'), (parameters.AthbAirSpeed, 'athb_air_speed'),
                      (parameters.AthbClo, 'athb_clo'),
                      (parameters.PmvHookCoolingSetpoint, 'pmv_hook_cooling_setpoint'),
                      (parameters.PmvHookHeatingSetpoint, 'pmv_hook_heating_setpoint'),
                      (parameters.PmvHookMet, 'pmv_hook_met'), (parameters.PmvHookClo, 'pmv_hook_clo'),
                      (parameters.PmvHookAirSpeed, 'pmv_hook_air_speed')):
        assert cls().name == name and name in params_dicts.all_params
    # A range with a tuple, options with a list
    descriptor = parameters.accis_parameter('athb_cooling_setpoint', (0.2, 0.8)).value_descriptors[0]
    assert (descriptor.name, descriptor.min, descriptor.max) == ('athb_cooling_setpoint', 0.2, 0.8)
    descriptor = parameters.accis_parameter('pmv_hook_clo', [0.5, 1.0]).value_descriptors[0]
    assert descriptor.name == 'pmv_hook_clo' and list(descriptor.options) == [0.5, 1.0]
    # Their names are case-insensitive, and they have no names of accim 0.x
    assert params_dicts.resolve_parameter_name('ATHB_Cooling_Setpoint') == 'athb_cooling_setpoint'
    assert params_dicts.resolve_parameter_name('PMV_Hook_Met') == 'pmv_hook_met'
    assert not set(params_dicts.LEGACY_PARAMETER_NAMES.values()) & set(ATHB_NAMES + PMV_HOOK_NAMES)


def test_the_arguments_of_the_setpoints_of_the_athb_and_of_the_pmv():
    check = set_setpoints.check_setpoints_arguments
    assert check('athb setpoints', None) == {} == check('pmv hook setpoints', None)
    arguments = {'athb_cooling_setpoint': 0.6, 'met': 1.2, 'clo': 'adaptive', 'air_speed': None}
    assert check('athb setpoints', arguments) == arguments and check('athb setpoints', arguments) is not arguments
    arguments = {'pmv_heating_setpoint': -0.7, 'relative_air_speed': False, 'tr_mode': 'zone', **PMV_ARGUMENTS}
    assert check('pmv hook setpoints', arguments) == arguments
    # The arguments are those of the function of each parameters type
    with pytest.raises(ValueError, match="pmv_cooling_setpoint in setpoints_arguments: with the parameters type 'athb "
                                         "setpoints', they are the arguments of apply_athb_setpoints: "
                                         "athb_cooling_setpoint, athb_heating_setpoint, met, air_speed, clo, "):
        check('athb setpoints', {'pmv_cooling_setpoint': 0.5})
    with pytest.raises(ValueError, match='the arguments of apply_pmv_hook_setpoints: pmv_cooling_setpoint, '
                                         'pmv_heating_setpoint, met, clo, air_speed, tr_mode, '):
        check('pmv hook setpoints', {'athb_cooling_setpoint': 0.5})
    for parameters_type, of in (('athb setpoints', 'the ATHB'), ('pmv hook setpoints', 'the PMV'),
                                ('set setpoints', 'the SET')):
        with pytest.raises(ValueError, match=f'The outputs of the setpoints of {of} have the frequencies of the '
                                             f'simulation: give them in output_frequencies, not in '):
            check(parameters_type, {'output_frequencies': ['hourly']})
    with pytest.raises(TypeError, match='must be a dictionary with the arguments of apply_athb_setpoints'):
        check('athb setpoints', [0.5, -0.5])
    assert _empty_simulation('athb setpoints', setpoints_arguments={'met': 1.2}).setpoints_arguments == {'met': 1.2}
    assert OptimisationSimulation(buildings=None, epws=['Test.epw'], parameters_type='pmv hook setpoints',
                                  bypass_add_accis=True,
                                  setpoints_arguments=dict(PMV_ARGUMENTS)).setpoints_arguments == PMV_ARGUMENTS


# The models ---------------------------------------------------------------------------------------------------------

@needs_idd
def test_the_models_of_the_athb_and_of_the_pmv(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    # The simulation adds the ACCIS and the setpoints to its models, which keep the arguments of their hook
    building = _sample_model(tmp_path / 'athb')
    simulation = _simulation([building], 'athb setpoints', setpoints_arguments={'met': 1.2, 'clo': 0.7})
    kept = hook_arguments(building)
    assert (kept['kind'], kept['athb_cooling_setpoint'], kept['athb_heating_setpoint'], kept['met'], kept['clo'],
            kept['air_speed']) == (3, 0.5, -0.5, 1.2, 0.7, 0.1)
    hook = ch.hook_from_model(building)
    assert type(hook) is ch.AthbSetpointHook and len(hook.zones) == len(ZONES)
    assert set_setpoints.needs_hook_backend(building)
    assert set_setpoints.check_hook_backend(simulation.buildings, 'athb setpoints') == [1]
    building = _sample_model(tmp_path / 'pmv')
    simulation = _simulation([building], 'pmv hook setpoints', setpoints_arguments=dict(PMV_ARGUMENTS))
    kept = hook_arguments(building)
    assert (kept['kind'], kept['pmv_cooling_setpoint'], kept['pmv_heating_setpoint'], kept['met'], kept['clo'],
            kept['air_speed'], kept['relative_air_speed']) == (4, 0.5, -0.5, 1.2, 0.6, 0.1, 1)
    hook = ch.hook_from_model(building)
    assert type(hook) is ch.PmvSetpointHook and len(hook.zones) == len(ZONES)
    assert set_setpoints.check_hook_backend(simulation.buildings, 'pmv hook setpoints') == [1]
    # With bypass_add_accis, the models that the function has prepared are simulated as they are, and those with the
    # ACCIS alone get the setpoints
    prepared = _accis_model(tmp_path / 'prepared')
    ch.apply_athb_setpoints(prepared, athb_cooling_setpoint=0.7, clo=0.6)
    kept = hook_arguments(prepared)
    plain = _accis_model(tmp_path / 'plain')
    simulation = _simulation([prepared, plain], 'athb setpoints', bypass_add_accis=True)
    assert hook_arguments(prepared) == kept and kept['athb_cooling_setpoint'] == 0.7
    assert (hook_arguments(plain)['kind'], hook_arguments(plain)['athb_cooling_setpoint']) == (3, 0.5)
    assert set_setpoints.check_hook_backend(simulation.buildings, 'athb setpoints') == [1, 2]
    # ... not with other arguments, nor without bypass_add_accis (the ACCIS would be added again), nor with the
    # parameters type of another hook
    with pytest.raises(ValueError, match=r'already has the setpoints of apply_athb_setpoints: give '
                                         r'setpoints_arguments=None to simulate it as it is \(change its arguments '
                                         r'with accim.sim.comfort_hooks.modify_athb_setpoints\)'):
        _simulation([prepared], 'athb setpoints', bypass_add_accis=True, setpoints_arguments={'met': 1.2})
    with pytest.raises(ValueError, match='already has the setpoints of a hook: give bypass_add_accis=True'):
        _simulation([prepared], 'athb setpoints')
    for parameters_type, function in (('pmv hook setpoints', 'apply_pmv_hook_setpoints'),
                                      ('set setpoints', 'apply_set_setpoints'),
                                      ('sun2026 setpoints', 'apply_sun2026_setpoints')):
        with pytest.raises(ValueError, match=rf'has the setpoints of another hook \(kind 3 of '
                                             rf'accim.sim.ems.hook_arguments\), not those of {function}, which the '
                                             rf"parameters type '{parameters_type}' takes"):
            _simulation([prepared], parameters_type, bypass_add_accis=True)
    assert hook_arguments(prepared) == kept
    # The models of the PMV of the hook and of the SET are not those of the ATHB, nor those of each other
    of_pmv = _accis_model(tmp_path / 'of_pmv')
    ch.apply_pmv_hook_setpoints(of_pmv)
    with pytest.raises(ValueError, match=r'another hook \(kind 4 of accim.sim.ems.hook_arguments\), not those of '
                                         r'apply_athb_setpoints'):
        _simulation([of_pmv], 'athb setpoints', bypass_add_accis=True)
    with pytest.raises(ValueError, match=r'already has the setpoints of apply_pmv_hook_setpoints: .*'
                                         r'accim.sim.comfort_hooks.modify_pmv_hook_setpoints'):
        _simulation([of_pmv], 'pmv hook setpoints', bypass_add_accis=True, setpoints_arguments=dict(PMV_ARGUMENTS))
    assert _simulation([of_pmv], 'pmv hook setpoints', bypass_add_accis=True).is_pmv_hook_setpoints
    of_set = _accis_model(tmp_path / 'of_set')
    ch.apply_set_setpoints(of_set, **SET_ARGUMENTS)
    for parameters_type, function in (('athb setpoints', 'apply_athb_setpoints'),
                                      ('pmv hook setpoints', 'apply_pmv_hook_setpoints')):
        with pytest.raises(ValueError, match=rf'another hook \(kind 1 of accim.sim.ems.hook_arguments\), not those of '
                                             rf'{function}'):
            _simulation([of_set], parameters_type, bypass_add_accis=True)
    # The model of a hook whose arguments it does not keep (one prepared for a hook before accim kept them)
    of_pmv.removeidfobject(of_pmv.getobject('EnergyManagementSystem:Program', 'HookArguments'))
    for parameters_type in ('athb setpoints', 'pmv hook setpoints'):
        with pytest.raises(ValueError, match='already has the setpoints of a hook whose arguments it does not keep'):
            _simulation([of_pmv], parameters_type, bypass_add_accis=True)


def test_what_the_simulations_with_the_hooks_of_the_athb_and_of_the_pmv_need(monkeypatch):
    class Version:
        def __init__(self, identifier):
            self.Version_Identifier = identifier

    class Model:
        idfname = 'model.idf'

        def __init__(self, version):
            self.idfobjects = {'VERSION': [Version(version)]}

    class Importlib:
        # In place of importlib in the module: whether pythermalcomfort is installed
        installed = True

        class util:
            @staticmethod
            def find_spec(name):
                assert name == 'pythermalcomfort'
                return object() if Importlib.installed else None

    models = [Model('25.1'), Model('23.2')]
    monkeypatch.setattr(set_setpoints, 'needs_hook_backend', lambda building: True)
    monkeypatch.setattr(set_setpoints, 'importlib', Importlib)
    for parameters_type, of in (('athb setpoints', 'the ATHB'), ('pmv hook setpoints', 'the PMV')):
        assert set_setpoints.check_hook_backend(models[:1], parameters_type) == [1]
        # The Python API of EnergyPlus runs the EMS programs of the models of EnergyPlus 24.2 or later (the fallback
        # of the EMS that the message of the SET names is of the setpoints of the SET only)
        with pytest.raises(ValueError, match=rf'The model 2 \(model.idf\) is of EnergyPlus 23.2, and the hook of the '
                                             rf'setpoints of {of} runs with the Python API of EnergyPlus 24.2 or '
                                             rf'later: update the model \(accim.utils.update_idf_version\)\.$'):
            set_setpoints.check_hook_backend(models, parameters_type)
    with pytest.raises(ValueError, match=r"or use the fallback of the EMS, which EnergyPlus runs alone "
                                         r"\(setpoints_arguments with 'ems_fallback': True: with the parameters type "
                                         r"'sun2026 setpoints', or with 'set setpoints' and the hook that reads the "
                                         r"occupants from the People objects, 'method': 'bisection' and 'tr_mode': "
                                         r"'zone'\)\.$"):
        set_setpoints.check_hook_backend(models, 'set setpoints')
    # pythermalcomfort calculates the PMV of these hooks too
    Importlib.installed = False
    for parameters_type, of in (('athb setpoints', 'the ATHB'), ('pmv hook setpoints', 'the PMV'), (None, 'the SET')):
        with pytest.raises(ImportError, match=rf'The setpoints of {of} are calculated with pythermalcomfort, which is '
                                              rf'not installed: install it with "pip install accim\[comfort\]"'):
            set_setpoints.check_hook_backend(models[:1], parameters_type)


# set_parameters, the samples and the plan -----------------------------------------------------------------------------

@needs_idd
def test_set_parameters_tries_the_parameters_of_the_athb_in_the_models(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _accis_model(tmp_path / 'numbers')
    simulation = _simulation([building], 'athb setpoints', bypass_add_accis=True)
    kept = hook_arguments(building)
    simulation.set_parameters(accis_params_dict={'athb_met': [1.0, 1.2], 'athb_clo': [0.5, 1.0],
                                                 'athb_air_speed': [0.1, 0.3], 'setpoint_tolerance': [0.1, 0.25]})
    assert [p.value_descriptors[0].name for p in simulation.parameters_list] == [
        'athb_met', 'athb_clo', 'athb_air_speed', 'setpoint_tolerance']
    # The models are not changed
    assert hook_arguments(building) == kept
    # The parameters of the other parameters types are not allowed
    for name in ('comfort_standard', 'set_cooling_setpoint', 'tsv_limit', 'pmv_hook_cooling_setpoint',
                 'pmv_cooling_setpoint'):
        with pytest.raises(ValueError, match=f'not allowed in parameters_type athb setpoints: .*{name}'):
            simulation.set_parameters(accis_params_dict={name: [1, 2]})
    # A setpoint that is a parameter must not cross the other one, which the model keeps (0.5 and -0.5)
    with pytest.raises(ValueError, match=r'The parameter athb_heating_setpoint cannot take the value 0.6 in the model '
                                         r'1 .*athb_heating_setpoint \(0.6\) must be lower than athb_cooling_setpoint '
                                         r'\(0.5\)'):
        simulation.set_parameters(accis_params_dict={'athb_heating_setpoint': [-0.3, 0.6]})
    simulation.set_parameters(accis_params_dict={'athb_heating_setpoint': (-0.8, 0.2)})
    with pytest.raises(ValueError, match='The parameter athb_cooling_setpoint cannot take the value -0.5'):
        simulation.set_parameters(accis_params_dict={'athb_cooling_setpoint': (-0.5, 0.8)})
    with pytest.raises(ValueError, match='The parameter athb_clo cannot take the value -1.0'):
        simulation.set_parameters(accis_params_dict={'athb_clo': [0.5, -1]})
    # The values of the parameters of a study are numbers: the clothing of the behavioural adaptation ('adaptive',
    # the default of apply_athb_setpoints) is that of the models of the studies without athb_clo
    with pytest.raises(ValueError, match="options of the parameter 'athb_clo' must be numbers, not 'adaptive'"):
        simulation.set_parameters(accis_params_dict={'athb_clo': ['adaptive', 0.5]})
    assert hook_arguments(building) == kept and 'clo' not in kept
    # Both setpoints: a warning if their values overlap, and the full set without the combinations that cross
    with pytest.warns(UserWarning, match=r'The values of athb_heating_setpoint \(up to 0.3\) and of '
                                         r'athb_cooling_setpoint \(from 0.2\) overlap: the heating setpoint of the '
                                         r'ATHB must be lower'):
        simulation.set_parameters(accis_params_dict={'athb_heating_setpoint': [-0.5, 0.3],
                                                     'athb_cooling_setpoint': [0.2, 0.5]})
    simulation.sampling_full_set()
    plan = simulation.parameters_values_df
    assert sorted(zip(plan['athb_heating_setpoint'], plan['athb_cooling_setpoint'])) == [
        (-0.5, 0.2), (-0.5, 0.5), (0.3, 0.5)]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        simulation.set_parameters(accis_params_dict={'athb_heating_setpoint': [-0.5, -0.2],
                                                     'athb_cooling_setpoint': [0.2, 0.5]})
    assert not [item for item in caught if 'overlap' in str(item.message)]
    simulation.sampling_full_set()
    assert len(simulation.parameters_values_df) == 4
    # In a model whose hook reads the occupants from the People objects, athb_met and athb_air_speed are not its
    # parameters (those of the schedules of the People objects are: test_people_inputs_parameters.py); athb_clo is
    people = _accis_model(tmp_path / 'people')
    simulation = _simulation([people], 'athb setpoints', bypass_add_accis=True,
                             setpoints_arguments={'met': None, 'air_speed': None})
    for name in ('athb_met', 'athb_air_speed'):
        with pytest.raises(ValueError, match=rf'The parameter {name} cannot take the value 1.0 in the model 1 .*This '
                                             rf'model reads it from the schedules of its People objects'):
            simulation.set_parameters(accis_params_dict={name: [1.0, 1.2]})
    simulation.set_parameters(accis_params_dict={'athb_clo': [0.5, 1.0]})


@needs_idd
def test_set_parameters_tries_the_parameters_of_the_pmv_of_the_hook_in_the_models(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    # By default, the hook of the PMV reads the occupants from the People objects: these are not its parameters then
    # (those of the schedules of the People objects are: test_people_inputs_parameters.py)
    people = _accis_model(tmp_path / 'people')
    simulation = _simulation([people], 'pmv hook setpoints', bypass_add_accis=True)
    for name in ('pmv_hook_met', 'pmv_hook_clo', 'pmv_hook_air_speed'):
        with pytest.raises(ValueError, match=rf'The parameter {name} cannot take the value 1.0 in the model 1 .*This '
                                             rf'model reads it from the schedules of its People objects'):
            simulation.set_parameters(accis_params_dict={name: [1.0, 1.2]})
    simulation.set_parameters(accis_params_dict={'pmv_hook_cooling_setpoint': [0.2, 0.5]})
    # With numbers of them (setpoints_arguments), they are
    building = _accis_model(tmp_path / 'numbers')
    simulation = _simulation([building], 'pmv hook setpoints', bypass_add_accis=True,
                             setpoints_arguments=dict(PMV_ARGUMENTS))
    kept = hook_arguments(building)
    simulation.set_parameters(accis_params_dict={'pmv_hook_met': [1.0, 1.2], 'pmv_hook_clo': [0.5, 1.0],
                                                 'pmv_hook_air_speed': [0.1, 0.3], 'setpoint_tolerance': [0.1, 0.25]})
    assert [p.value_descriptors[0].name for p in simulation.parameters_list] == [
        'pmv_hook_met', 'pmv_hook_clo', 'pmv_hook_air_speed', 'setpoint_tolerance']
    for name in ('comfort_standard', 'set_met', 'athb_cooling_setpoint', 'pmv_cooling_setpoint', 'pmv_setpoint'):
        with pytest.raises(ValueError, match=f'not allowed in parameters_type pmv hook setpoints: .*{name}'):
            simulation.set_parameters(accis_params_dict={name: [1, 2]})
    # The setpoint that is a parameter, against the other one that the model keeps, whose argument has another name
    with pytest.raises(ValueError, match=r'The parameter pmv_hook_heating_setpoint cannot take the value 0.6 in the '
                                         r'model 1 .*pmv_heating_setpoint \(0.6\) must be lower than '
                                         r'pmv_cooling_setpoint \(0.5\)'):
        simulation.set_parameters(accis_params_dict={'pmv_hook_heating_setpoint': [-0.3, 0.6]})
    with pytest.raises(ValueError, match='The parameter pmv_hook_cooling_setpoint cannot take the value -0.5'):
        simulation.set_parameters(accis_params_dict={'pmv_hook_cooling_setpoint': (-0.5, 0.8)})
    with pytest.raises(ValueError, match='The parameter pmv_hook_met cannot take the value -1.0'):
        simulation.set_parameters(accis_params_dict={'pmv_hook_met': [-1, 1.2]})
    with pytest.warns(UserWarning, match=r'The values of pmv_hook_heating_setpoint \(up to 0.3\) and of '
                                         r'pmv_hook_cooling_setpoint \(from 0.2\) overlap: the heating setpoint of the '
                                         r'PMV must be lower'):
        simulation.set_parameters(accis_params_dict={'pmv_hook_heating_setpoint': (-0.7, 0.3),
                                                     'pmv_hook_cooling_setpoint': (0.2, 0.8)})
    assert hook_arguments(building) == kept


def test_the_full_sets_leave_out_the_setpoints_of_the_athb_and_of_the_pmv_that_cross():
    for (heating, cooling), _ in PAIRS:
        plan = pd.DataFrame({heating: [-0.5, 0.3, 0.2, -0.2], cooling: [0.2, 0.2, 0.2, 0.5],
                             'setpoint_tolerance': [0.1, 0.1, 0.1, 0.25]})
        kept = param_accis.drop_invalid_param_combinations(plan)
        assert kept.index.tolist() == [0, 3] and list(kept.columns) == list(plan.columns)
        # One of the setpoints only: there is nothing to compare
        assert len(param_accis.drop_invalid_param_combinations(plan[[heating]])) == 4
        # The windows of mixed mode, as in the accim predefined models: they are closed with hvac_mode 0, so of the two
        # rows of the same model one stays (until 2026-12-29, only the one of ventilation_control 0 could)
        mixed = pd.DataFrame({cooling: [0.5] * 3, 'hvac_mode': [0, 0, 2], 'ventilation_control': [1, 0, 1]})
        assert param_accis.drop_invalid_param_combinations(mixed).index.tolist() == [0, 2]


def test_the_plan_of_the_setpoints_of_the_athb_and_of_the_pmv_is_checked(tmp_path, monkeypatch):
    monkeypatch.setattr('accim.sim.ems.hook_arguments.hook_arguments', lambda building: building)
    # The arguments that the models keep: those of the PMV of the hook have not the names of its parameters
    models = {'the ATHB': [{'kind': 3, 'athb_cooling_setpoint': 0.5, 'athb_heating_setpoint': -0.5}],
              'the PMV': [{'kind': 4, 'pmv_cooling_setpoint': 0.5, 'pmv_heating_setpoint': -0.5}]}
    for (heating, cooling), of in PAIRS:
        kept = models[of]
        both = pd.DataFrame({heating: [-0.5, 0.3, 0.2], cooling: [0.2, 0.2, 0.2]})
        with pytest.raises(ValueError, match=rf'2 of the 3 rows of the plan have a heating setpoint of {of} that is '
                                             rf'not lower than the cooling one \({heating} and {cooling}\), for '
                                             rf"instance \[\{{'{heating}': 0.3, '{cooling}': 0.2\}}"):
            set_setpoints.check_plan(both, kept)
        assert set_setpoints.check_plan(both.iloc[:1], kept) is None
        # The setpoint that is not a column is that which the models keep
        with pytest.raises(ValueError, match='1 of the 2 rows of the plan .*the one that is not a column is that of '
                                             'the models'):
            set_setpoints.check_plan(pd.DataFrame({heating: [-0.6, 0.5]}), kept)
        with pytest.raises(ValueError, match='1 of the 2 rows of the plan'):
            set_setpoints.check_plan(pd.DataFrame({cooling: [-0.5, 0.2]}), kept)
        for plan in (pd.DataFrame({heating: [-0.6, 0.4]}), pd.DataFrame({'setpoint_tolerance': [0.1, 0.2]}),
                     pd.DataFrame(), both.iloc[:0]):
            assert set_setpoints.check_plan(plan, kept) is None
        # The models of another hook keep no setpoint of the pair to compare a column with
        of_set = [{'kind': 1, 'set_cooling_setpoint': 27, 'set_heating_setpoint': 21}]
        assert set_setpoints.check_plan(pd.DataFrame({heating: [0.9]}), of_set) is None
    # run_parametric_simulation checks the plan before it simulates or writes anything
    for parameters_type, ((heating, cooling), of) in zip(('athb setpoints', 'pmv hook setpoints'), PAIRS):
        simulation = _empty_simulation(parameters_type)
        simulation.buildings = models[of]
        calls = []
        monkeypatch.setattr(simulation, '_resolve_results_out_dir', lambda **arguments: calls.append(arguments))
        with pytest.raises(ValueError, match=f'1 of the 2 rows of the plan have a heating setpoint of {of}'):
            simulation.run_parametric_simulation(df=pd.DataFrame({heating: [-0.6, 0.5]}),
                                                 out_dir=str(tmp_path / 'results'))
        assert calls == [] and not (tmp_path / 'results').exists()


# The modifiers ------------------------------------------------------------------------------------------------------

@needs_idd
def test_the_modifiers_change_the_arguments_of_the_athb_and_of_the_pmv(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _accis_model(tmp_path / 'athb')
    ch.apply_athb_setpoints(building)
    # The parameters of BESOS write their values with the modifiers (the numbers of numpy of the plans too)
    for name, value, kept_name in (('athb_cooling_setpoint', np.float64(0.7), 'athb_cooling_setpoint'),
                                   ('athb_heating_setpoint', -0.2, 'athb_heating_setpoint'),
                                   ('athb_met', np.float64(1.3), 'met'), ('athb_clo', 0.8, 'clo'),
                                   ('athb_air_speed', np.float32(0.25), 'air_speed')):
        parameters.accis_parameter(name, [float(value)]).selector.set(building, value)
        kept = hook_arguments(building)[kept_name]
        assert kept == pytest.approx(float(value)) and type(kept) in (int, float), name
    hook = ch.hook_from_model(building)
    assert (hook.athb_cooling_setpoint, hook.athb_heating_setpoint, hook.met, hook.clo, hook.air_speed) == (
        0.7, -0.2, 1.3, 0.8, 0.25)
    # The modifier of the clothing, called by itself, also takes that of the behavioural adaptation
    param_hooks.modify_athb_clo(building, 'adaptive')
    assert 'clo' not in hook_arguments(building) and ch.hook_from_model(building).clo == 'adaptive'
    # One at a time, the setpoints can cross each other on the way: the hook checks them when it is made
    param_hooks.modify_athb_heating_setpoint(building, 0.9)
    with pytest.raises(ValueError, match='must be lower'):
        ch.hook_from_model(building)
    param_hooks.modify_athb_cooling_setpoint(building, 1.2)
    assert ch.hook_from_model(building).athb_cooling_setpoint == 1.2
    # The wrappers of accim.parametric_and_optimisation.parameters
    parameters.AthbClo().modify(building, 0.9)
    assert hook_arguments(building)['clo'] == 0.9
    # The PMV of the hook, whose arguments of the setpoints have not the names of its parameters
    other = _accis_model(tmp_path / 'pmv')
    ch.apply_pmv_hook_setpoints(other, **PMV_ARGUMENTS)
    for name, value, kept_name in (('pmv_hook_cooling_setpoint', np.float64(0.3), 'pmv_cooling_setpoint'),
                                   ('pmv_hook_heating_setpoint', -0.3, 'pmv_heating_setpoint'),
                                   ('pmv_hook_met', np.float64(1.0), 'met'), ('pmv_hook_clo', 0.9, 'clo'),
                                   ('pmv_hook_air_speed', np.float32(0.25), 'air_speed')):
        parameters.accis_parameter(name, [float(value)]).selector.set(other, value)
        kept = hook_arguments(other)[kept_name]
        assert kept == pytest.approx(float(value)) and type(kept) in (int, float), name
    hook = ch.hook_from_model(other)
    assert (hook.pmv_cooling_setpoint, hook.pmv_heating_setpoint, hook.met, hook.clo, hook.air_speed) == (
        0.3, -0.3, 1.0, 0.9, 0.25)
    param_hooks.modify_pmv_hook_heating_setpoint(other, 0.9)
    with pytest.raises(ValueError, match='must be lower'):
        ch.hook_from_model(other)
    parameters.PmvHookHeatingSetpoint().modify(other, -0.4)
    assert ch.hook_from_model(other).pmv_heating_setpoint == -0.4
    # Each modifier changes the arguments of its hook only: not those of the other one, of the SET or of a model
    # without the setpoints of a hook
    of_set = _accis_model(tmp_path / 'set')
    ch.apply_set_setpoints(of_set, **SET_ARGUMENTS)
    for model in (other, of_set, _accis_model(tmp_path / 'accis')):
        with pytest.raises(ValueError, match='The model keeps no arguments of the setpoints of the ATHB'):
            param_hooks.modify_athb_met(model, 1.2)
    for model in (building, of_set, _accis_model(tmp_path / 'accis2')):
        with pytest.raises(ValueError, match='The model keeps no arguments of the setpoints of the PMV of the hook'):
            param_hooks.modify_pmv_hook_met(model, 1.2)


# With EnergyPlus ----------------------------------------------------------------------------------------------------

def _eso(path):
    """The lines of an ESO file after its first one (the version of EnergyPlus and the date of the simulation)."""
    return Path(path).read_text(encoding='latin-1').splitlines()[1:]


@needs_energyplus
@pytest.mark.parametrize('parameters_type, arguments, parameter, values, apply, argument, saturated, higher', [
    ('athb setpoints', {}, 'athb_cooling_setpoint', [0.2, 0.5], ch.apply_athb_setpoints, 'athb_cooling_setpoint',
     'EMS:ATHB_saturated_', 1),
    ('pmv hook setpoints', PMV_ARGUMENTS, 'pmv_hook_clo', [0.5, 1.0], ch.apply_pmv_hook_setpoints, 'clo',
     'EMS:HookPMVsaturated_', 0),
], ids=['athb', 'pmv'])
def test_a_parametric_simulation_of_the_setpoints_of_the_athb_and_of_the_pmv_in_energyplus(
        tmp_path, monkeypatch, capfd, parameters_type, arguments, parameter, values, apply, argument, saturated,
        higher):
    """A parametric simulation of two rows of each parameters type (15 July of the sample model in Seville, in two
    processes): ``higher`` is the row whose cooling setpoints are the higher ones.

    Measured on 2026-12-10 (EnergyPlus 25.1, pythermalcomfort 4.8.1). With the cooling setpoint of the ATHB of 0.2 and
    0.5 (1.1 met and 0.1 m/s, the clothing insulation of the adaptation), the cooling setpoints of the two zones were
    24.90 to 25.82 °C and 27.07 to 28.03 °C, and the cooling energy 171.7 and 141.7 MJ (no heating). With the PMV of
    the hook (setpoints of -0.5 and 0.5, 1.2 met and 0.1 m/s) and a clothing insulation of 0.5 and 1.0 clo, 26.42 to
    26.98 °C and 23.98 to 24.41 °C, and 150.7 and 214.2 MJ (with 0.5 clo, 10.8 MJ of heating too, with heating
    setpoints of 23.7 to 24.2 °C in a zone whose windows open in some hours of the day).
    """
    _pythermalcomfort()
    from accim.sim.energyplus_api import run_simulations

    monkeypatch.chdir(tmp_path)
    building = _sample_model(tmp_path / 'model', days=1)
    simulation = _simulation([building], parameters_type, setpoints_arguments=dict(arguments))
    results = _run(simulation, {parameter: values}, tmp_path / 'results')
    assert 'Running EnergyPlus with its Python API and the setpoints hook of the model' in capfd.readouterr().out
    assert results[parameter].tolist() == values
    assert results[METERS].notna().all().all()
    # The row with the higher cooling setpoints needs less cooling energy
    energy = results['Cooling:Electricity'].tolist()
    assert 0 < energy[higher] < 0.9 * energy[1 - higher]
    # The model of each row keeps the value of its parameter, and its other arguments; and its results are, digit by
    # digit, those of the simulation of that model with the hook that the function makes with the value of the row
    tasks = []
    for value, folder in zip(values, results['output_dir']):
        kept = ch.hook_from_file(Path(folder) / 'in.idf')
        assert getattr(kept, argument) == value
        hook = apply(_accis_model(tmp_path / f'hook_{value}', days=1), **{**arguments, argument: value})
        for name in ('met', 'clo', 'air_speed'):
            assert getattr(kept, name) == getattr(hook, name)
        tasks.append((Path(folder) / 'in.idf', EPW, {
            'output_directory': tmp_path / f'direct_{value}', 'output_prefix': 'eplus', 'output_suffix': 'L',
            'readvars': False, 'before_programs': [hook]}))
    setpoints = []
    for result, value, folder in zip(run_simulations(tasks, processes=2), values, results['output_dir']):
        assert result.success, result.error
        assert _eso(Path(folder) / 'eplusout.eso') == _eso(tmp_path / f'direct_{value}' / 'eplusout.eso')
        outputs = pd.read_csv(Path(folder) / 'eplusout.csv')
        setpoints.append({zone: _column(outputs, f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [')
                          for zone in ZONES})
        # No setpoint at a limit of the range of the bisection
        for zone in ZONES:
            assert _column(outputs, f'{saturated}{zone} [').sum() == 0
    # The setpoints of the two rows are others: in every hour, those of one row are more than 1 K above the other's
    for zone in ZONES:
        assert setpoints[higher][zone].min() > setpoints[1 - higher][zone].max() + 1
    first_folder, second_folder = results['output_dir']
    assert _eso(Path(first_folder) / 'eplusout.eso') != _eso(Path(second_folder) / 'eplusout.eso')
