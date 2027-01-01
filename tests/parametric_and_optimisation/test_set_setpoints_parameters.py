"""Tests for the parameters types 'set setpoints' and 'sun2026 setpoints' of the parametric module (accim 1.2.0): the
setpoints of the standard effective temperature (SET) of :func:`accim.sim.comfort_hooks.apply_set_setpoints` and those
of comfort standard 24, INT Sun2026 SET (``apply_sun2026_setpoints``), which a hook of the backend of the Python API of
EnergyPlus gives to the ACCIS.

The models keep the arguments of their hook (``tests/core/test_hook_arguments.py``), which the modifiers of the
parameters change; BESOS simulates the models that need the hook with the backend of the API and the hook made from
each file, in a new process (``_ensure_run_energyplus_runs_setpoint_hooks``), and the others (those with the fallback
of the EMS: that of comfort standard 24 here, and that of ``apply_set_setpoints`` in
``test_set_fallback_parameters.py``) with EnergyPlus as before. The last tests simulate the sample model with
EnergyPlus 25.1.
"""
import copy
import importlib
import os
import shutil
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip('besos')

from accim.energyplus import default_energyplus_folder, find_energyplus  # noqa: E402
from accim.parametric_and_optimisation import parameters, params_dicts, patches, set_setpoints  # noqa: E402
from accim.parametric_and_optimisation.funcs_for_besos import param_accis, param_set  # noqa: E402
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation  # noqa: E402
from accim.sim import comfort_hooks as ch  # noqa: E402
from accim.sim.ems.hook_arguments import hook_arguments  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
METERS = ['Heating:Electricity', 'Cooling:Electricity']
ZONES = ['Block1_Zone1', 'Block1_Zone2']
SET_ARGUMENTS = {'set_cooling_setpoint': 27, 'set_heating_setpoint': 21, 'met': 1.1, 'clo': 0.5, 'air_speed': 0.1}
SET_NAMES = ['set_cooling_setpoint', 'set_heating_setpoint', 'set_midpoint', 'set_band', 'set_met', 'set_clo',
             'set_air_speed', 'set_air_speed_heating', 'ems_relaxation', 'ems_slope']
SUN2026_NAMES = ['tsv_limit', 'set_offset', 'set_air_speed_heating', 'ems_relaxation', 'ems_slope']
needs_idd = pytest.mark.skipif(
    not ((default_energyplus_folder('25.1') / 'Energy+.idd').exists() and SAMPLE_IDF.exists()),
    reason='needs EnergyPlus 25.1 and the sample IDF of the repository')


def _pythermalcomfort():
    """Skip the test without the models of pythermalcomfort (with numba), which the hooks of the SET use."""
    try:
        return importlib.import_module('pythermalcomfort.models')
    except ImportError as error:
        pytest.skip(f'needs pythermalcomfort.models: {error}')


def _energyplus_with_api():
    folder = find_energyplus('25.1', required=False)
    ready = folder is not None and (folder / 'pyenergyplus').is_dir() and SAMPLE_IDF.exists() and EPW.exists()
    return folder if ready else None


needs_energyplus = pytest.mark.skipif(
    _energyplus_with_api() is None,
    reason='needs EnergyPlus 25.1 (with its Python API) and the sample files of the repository')


def _empty_simulation(parameters_type, **arguments):
    return ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=parameters_type,
                                bypass_add_accis=True, **arguments)


def _sample_model(folder, days=None):
    """The sample model, read by BESOS from a copy in ``folder`` (with ``days``, simulated from 15 July for them)."""
    from besos.eppy_funcs import get_building

    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    building = get_building(str(folder / 'model.idf'))
    if days is not None:
        run_period = building.idfobjects['RunPeriod'][0]
        run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
        run_period.End_Month, run_period.End_Day_of_Month = 7, 14 + days
    return building


def _accis_model(folder, days=None):
    """The sample model with the ACCIS (full air-conditioning, hourly outputs)."""
    from accim.sim.accis import add_accis_to_idf

    building = _sample_model(folder, days)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    return building


def _simulation(buildings, parameters_type, cls=ParametricSimulation, **arguments):
    arguments.setdefault('script_type', 'vrf_ac')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return cls(buildings=buildings, epws=[str(EPW)], parameters_type=parameters_type,
                   output_frequencies=['hourly'], verbose=False, **arguments)


# The parameters -----------------------------------------------------------------------------------------------------

def test_the_parameters_of_the_setpoints_of_the_set():
    simulation = _empty_simulation('set setpoints')
    assert simulation.is_set_setpoints and not simulation.is_sun2026_setpoints
    assert not (simulation.is_accim_predef_model or simulation.is_accim_custom_model
                or simulation.is_apmv_setpoints or simulation.is_epmv_setpoints)
    hook_names = list(params_dicts.hook_accis_params)
    # Between them, the parameters of the schedules of the People objects (test_people_inputs_parameters.py)
    people_names = list(params_dicts.people_inputs_params)
    assert simulation.get_available_parameters() == SET_NAMES + people_names + hook_names
    assert parameters.get_available_params_set_setpoints() == simulation.get_available_parameters()
    sun2026 = _empty_simulation('sun2026 setpoints')
    assert sun2026.is_sun2026_setpoints and not sun2026.is_set_setpoints
    assert sun2026.get_available_parameters() == SUN2026_NAMES + people_names + hook_names
    assert parameters.get_available_params_sun2026_setpoints() == sun2026.get_available_parameters()
    # The other parameters types do not have them
    for parameters_type in ('accim predefined model', 'accim custom model', 'apmv setpoints', 'epmv setpoints'):
        other = _empty_simulation(parameters_type)
        assert not (other.is_set_setpoints or other.is_sun2026_setpoints)
        assert not set(SET_NAMES + SUN2026_NAMES) & set(other.get_available_parameters())
    # The modifiers are those of param_set, and the parameters of the ACCIS that act on the setpoints of a hook have
    # those of the accim predefined models
    for name in SET_NAMES + SUN2026_NAMES:
        assert params_dicts.all_params[name].__module__ == param_set.__name__
    assert params_dicts.set_setpoints_params['set_met'] is param_set.modify_set_met
    assert params_dicts.sun2026_setpoints_params['tsv_limit'] is param_set.modify_tsv_limit
    for name in hook_names:
        assert params_dicts.hook_accis_params[name] is params_dicts.accim_predef_model_params[name]
    assert {'setpoint_tolerance', 'heating_setpoint_minimum', 'cooling_setpoint_maximum', 'hvac_mode',
            'ventilation_control', 'drift_mode'} <= set(hook_names)
    # The comfort standard, its category and its comfort mode do not act on the setpoints of a hook
    assert not {'comfort_standard', 'category', 'comfort_mode', 'category_cooling_offset',
                'static_cooling_setpoint'} & set(hook_names)
    # The names of the occupants of the SET are not those that an additional parameter of a study can have: the
    # modifier of each parameter is found by its name, whatever the parameters type is
    assert not {'met', 'clo', 'air_speed', 'air_speed_heating'} & set(params_dicts.all_params)


def test_the_wrappers_and_the_descriptors_of_the_setpoints_of_the_set():
    for cls, name in ((parameters.SetCoolingSetpoint, 'set_cooling_setpoint'),
                      (parameters.SetHeatingSetpoint, 'set_heating_setpoint'),
                      (parameters.SetMidpoint, 'set_midpoint'), (parameters.SetBand, 'set_band'),
                      (parameters.SetMet, 'set_met'),
                      (parameters.SetClo, 'set_clo'), (parameters.SetAirSpeed, 'set_air_speed'),
                      (parameters.SetAirSpeedHeating, 'set_air_speed_heating'), (parameters.TsvLimit, 'tsv_limit'),
                      (parameters.SetOffset, 'set_offset'), (parameters.EmsRelaxation, 'ems_relaxation'),
                      (parameters.EmsSlope, 'ems_slope')):
        assert cls().name == name and name in params_dicts.all_params
    # A range with a tuple, options with a list
    descriptor = parameters.accis_parameter('set_cooling_setpoint', (25, 28)).value_descriptors[0]
    assert (descriptor.name, descriptor.min, descriptor.max) == ('set_cooling_setpoint', 25, 28)
    descriptor = parameters.accis_parameter('tsv_limit', [0.5, 0.7, 1.0]).value_descriptors[0]
    assert descriptor.name == 'tsv_limit' and list(descriptor.options) == [0.5, 0.7, 1.0]
    # Their names are case-insensitive, and they have no names of accim 0.x
    assert params_dicts.resolve_parameter_name('SET_Cooling_Setpoint') == 'set_cooling_setpoint'
    assert not {new for new in params_dicts.LEGACY_PARAMETER_NAMES.values()} & set(SET_NAMES + SUN2026_NAMES)


def test_the_arguments_of_the_setpoints_are_those_of_their_function():
    check = set_setpoints.check_setpoints_arguments
    assert check('set setpoints', None) == {} and check('accim predefined model', None) == {} == check(None, None)
    arguments = {'set_cooling_setpoint': 27, 'set_heating_setpoint': 21, 'method': 'bisection', 'tr_mode': 'zone'}
    assert check('set setpoints', arguments) == arguments and check('set setpoints', arguments) is not arguments
    assert check('sun2026 setpoints', {'comfort_mode': 2, 'set_offset': 2, 'ems_fallback': True}) == {
        'comfort_mode': 2, 'set_offset': 2, 'ems_fallback': True}
    with pytest.raises(ValueError, match="in setpoints_arguments: with the parameters type 'set setpoints', they are "
                                         "the arguments of apply_set_setpoints: set_cooling_setpoint, "):
        check('set setpoints', {'tsv_limit': 0.7})
    # apply_set_setpoints has the fallback of the EMS too, since 2026-12-10
    assert check('set setpoints', dict(arguments, ems_fallback=True, ems_slope=0.8)) == dict(
        arguments, ems_fallback=True, ems_slope=0.8)
    with pytest.raises(ValueError, match='comfort_mode, building in setpoints_arguments'):
        check('set setpoints', {'comfort_mode': 2, 'building': None})
    with pytest.raises(ValueError, match='the arguments of apply_sun2026_setpoints: comfort_mode, category'):
        check('sun2026 setpoints', {'set_cooling_setpoint': 27})
    with pytest.raises(ValueError, match='give them in output_frequencies, not in setpoints_arguments'):
        check('sun2026 setpoints', {'output_frequencies': ['hourly']})
    with pytest.raises(TypeError, match='must be a dictionary with the arguments of apply_set_setpoints'):
        check('set setpoints', [27, 21])
    # They are the arguments of these parameters types only
    for parameters_type in ('accim predefined model', 'accim custom model', 'apmv setpoints', 'epmv setpoints', None):
        with pytest.raises(ValueError, match="setpoints_arguments are the arguments of the setpoints of the "
                                             r"parameters types \['set setpoints', 'sun2026 setpoints', 'athb "
                                             r"setpoints', 'pmv hook setpoints'\], not of "):
            _empty_simulation(parameters_type, setpoints_arguments={'met': 1.1})
    assert _empty_simulation('set setpoints', setpoints_arguments=dict(SET_ARGUMENTS)).setpoints_arguments == (
        SET_ARGUMENTS)
    assert OptimisationSimulation(buildings=None, epws=['Test.epw'], parameters_type='sun2026 setpoints',
                                  bypass_add_accis=True,
                                  setpoints_arguments={'ems_fallback': True}).setpoints_arguments == {
        'ems_fallback': True}
    with pytest.raises(KeyError, match='"epmv setpoints", "set setpoints", "sun2026 setpoints", "athb setpoints" or '
                                       '"pmv hook setpoints"'):
        _empty_simulation('set')


# The models ---------------------------------------------------------------------------------------------------------

@needs_idd
def test_the_simulations_prepare_the_models_for_the_setpoints_of_the_set(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    # A model without the ACCIS gets it, and then the setpoints, with the arguments given and the frequencies of the
    # outputs of the simulation
    building = _sample_model(tmp_path / 'a')
    simulation = _simulation([building], 'set setpoints',
                             setpoints_arguments=dict(SET_ARGUMENTS, air_speed_heating=0.1))
    kept = hook_arguments(building)
    assert kept['kind'] == 1 and {name: kept[name] for name in SET_ARGUMENTS} == SET_ARGUMENTS
    assert kept['air_speed_heating'] == 0.1 and kept['method'] == 1
    assert building.getobject('EnergyManagementSystem:Program', 'ApplyHookSetpoints_Block1_Zone1') is not None
    requested = {(o.Variable_Name, o.Reporting_Frequency.capitalize()) for o in building.idfobjects['Output:Variable']}
    assert all((f'SETsaturated_{zone}', 'Hourly') in requested for zone in ZONES)
    assert simulation.setpoint_type == 'temperature' and simulation.script_type == 'vrf_ac'
    assert set_setpoints.needs_hook_backend(building)
    # Its two setpoints have no defaults: they are asked for before the model is changed
    building = _sample_model(tmp_path / 'b')
    for arguments in (None, {'set_cooling_setpoint': 27}, {'met': 1.1, 'set_heating_setpoint': 21}):
        with pytest.raises(ValueError, match='The setpoints of the SET have no defaults: give set_'):
            _simulation([building], 'set setpoints', setpoints_arguments=arguments)
    assert len(building.idfobjects['EnergyManagementSystem:Program']) == 0
    # The errors of the function that prepares the models are those of the constructor
    with pytest.raises(ValueError, match='must be lower'):
        _simulation([_sample_model(tmp_path / 'c')], 'set setpoints',
                    setpoints_arguments={'set_cooling_setpoint': 21, 'set_heating_setpoint': 27, 'met': 1.1,
                                         'clo': 0.5, 'air_speed': 0.1})
    # Comfort standard 24 needs no arguments; with the fallback of the EMS, its models need no hook
    building = _sample_model(tmp_path / 'd')
    _simulation([building], 'sun2026 setpoints')
    assert hook_arguments(building)['kind'] == 2 and set_setpoints.needs_hook_backend(building)
    building = _sample_model(tmp_path / 'e')
    simulation = _simulation([building], 'sun2026 setpoints', cls=OptimisationSimulation,
                             setpoints_arguments={'ems_fallback': True, 'ems_slope': 1.2})
    kept = hook_arguments(building)
    assert (kept['kind'], kept['ems_fallback'], kept['ems_slope']) == (2, 1, 1.2)
    assert not set_setpoints.needs_hook_backend(building)
    assert set_setpoints.check_hook_backend(simulation.buildings) == []


@needs_idd
def test_the_models_that_already_have_the_accis_or_the_setpoints(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    # With bypass_add_accis, a model with the ACCIS gets the setpoints
    building = _accis_model(tmp_path / 'accis')
    programs = len(building.idfobjects['EnergyManagementSystem:Program'])
    _simulation([building], 'set setpoints', bypass_add_accis=True, setpoints_arguments=dict(SET_ARGUMENTS))
    assert hook_arguments(building)['set_cooling_setpoint'] == 27
    assert len(building.idfobjects['EnergyManagementSystem:Program']) > programs
    # A model with the setpoints (as apply_set_setpoints prepared it) is simulated as it is
    prepared = _accis_model(tmp_path / 'prepared')
    ch.apply_set_setpoints(prepared, set_cooling_setpoint=26.5, set_heating_setpoint=20.5, met=1.2, clo=0.6,
                           air_speed=0.2)
    kept = hook_arguments(prepared)
    simulation = _simulation([prepared, building], 'set setpoints', bypass_add_accis=True)
    assert hook_arguments(prepared) == kept
    assert set_setpoints.check_hook_backend(simulation.buildings) == [1, 2]
    # ... not with other arguments, nor without bypass_add_accis (the ACCIS would be added again), nor with another
    # parameters type of these
    with pytest.raises(ValueError, match=r'already has the setpoints of apply_set_setpoints: give '
                                         r'setpoints_arguments=None'):
        _simulation([prepared], 'set setpoints', bypass_add_accis=True, setpoints_arguments=dict(SET_ARGUMENTS))
    with pytest.raises(ValueError, match='already has the setpoints of a hook: give bypass_add_accis=True'):
        _simulation([prepared], 'set setpoints')
    with pytest.raises(ValueError, match=r'has the setpoints of another hook \(kind 1 of '
                                         r'accim.sim.ems.hook_arguments\), not those of apply_sun2026_setpoints'):
        _simulation([prepared], 'sun2026 setpoints', bypass_add_accis=True)
    assert hook_arguments(prepared) == kept
    # The models of the other hooks (that of the ATHB, whose arguments the models keep too, kind 3) cannot be those of
    # these parameters types...
    other = _accis_model(tmp_path / 'athb')
    ch.apply_athb_setpoints(other)
    with pytest.raises(ValueError, match=r'has the setpoints of another hook \(kind 3 of '
                                         r'accim.sim.ems.hook_arguments\), not those of apply_set_setpoints'):
        _simulation([other], 'set setpoints', bypass_add_accis=True)
    with pytest.raises(ValueError, match='already has the setpoints of a hook: give bypass_add_accis=True'):
        _simulation([other], 'set setpoints', setpoints_arguments=dict(SET_ARGUMENTS))
    # ... nor those of a hook whose arguments they do not keep (a model prepared for a hook before accim kept them)
    other.removeidfobject(other.getobject('EnergyManagementSystem:Program', 'HookArguments'))
    assert hook_arguments(other) is None
    for bypass in (True, False):
        with pytest.raises(ValueError, match='already has the setpoints of a hook whose arguments it does not keep'):
            _simulation([other], 'set setpoints', bypass_add_accis=bypass, setpoints_arguments=dict(SET_ARGUMENTS))
    # A model without the ACCIS and bypass_add_accis: the error of the function that prepares it
    with pytest.raises(ValueError):
        _simulation([_sample_model(tmp_path / 'raw')], 'set setpoints', bypass_add_accis=True,
                    setpoints_arguments=dict(SET_ARGUMENTS))


def test_what_the_simulations_with_the_hook_need(tmp_path, monkeypatch):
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

    models = [Model('25.1'), Model('23.2'), Model('24.2')]
    monkeypatch.setattr(set_setpoints, 'needs_hook_backend', lambda building: building is not models[2])
    monkeypatch.setattr(set_setpoints, 'importlib', Importlib)
    # The Python API of EnergyPlus runs the EMS programs of the models of EnergyPlus 24.2 or later
    assert set_setpoints.check_hook_backend([models[0], models[2]]) == [1]
    with pytest.raises(ValueError, match=r'The model 2 \(model.idf\) is of EnergyPlus 23.2, and the hook of the '
                                         r'setpoints of the SET runs with the Python API of EnergyPlus 24.2 or later'):
        set_setpoints.check_hook_backend(models)
    # The model that needs no hook is not checked
    assert set_setpoints.check_hook_backend([models[2]]) == []
    monkeypatch.setattr(set_setpoints, 'needs_hook_backend', lambda building: True)
    assert set_setpoints.check_hook_backend([models[2]]) == [1]
    # pythermalcomfort calculates the SET of the hook
    Importlib.installed = False
    with pytest.raises(ImportError, match=r'pip install accim\[comfort\]'):
        set_setpoints.check_hook_backend(models[:1])
    assert set_setpoints.check_hook_backend([]) == []


# set_parameters, the samples and the plan -----------------------------------------------------------------------------

@needs_idd
def test_set_parameters_tries_the_parameters_of_the_set_in_the_models(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _accis_model(tmp_path / 'numbers')
    simulation = _simulation([building], 'set setpoints', bypass_add_accis=True,
                             setpoints_arguments=dict(SET_ARGUMENTS))
    kept = hook_arguments(building)
    simulation.set_parameters(accis_params_dict={'set_met': [1.0, 1.2], 'set_clo': [0.5, 1.0],
                                                 'set_air_speed_heating': [0.1], 'setpoint_tolerance': [0.1, 0.25]})
    assert [p.value_descriptors[0].name for p in simulation.parameters_list] == [
        'set_met', 'set_clo', 'set_air_speed_heating', 'setpoint_tolerance']
    # The models are not changed
    assert hook_arguments(building) == kept
    # The parameters of the other parameters types are not allowed
    for name in ('comfort_standard', 'tsv_limit', 'pmv_setpoint', 'custom_slope'):
        with pytest.raises(ValueError, match=f'not allowed in parameters_type set setpoints: .*{name}'):
            simulation.set_parameters(accis_params_dict={name: [1, 2]})
    # A setpoint that is a parameter must not cross the other one, which the model keeps (27 °C)
    with pytest.raises(ValueError, match=r'The parameter set_heating_setpoint cannot take the value 28.0 in the model '
                                         r'1 .*must be lower'):
        simulation.set_parameters(accis_params_dict={'set_heating_setpoint': [20, 28]})
    simulation.set_parameters(accis_params_dict={'set_heating_setpoint': (18.0, 22.0)})
    with pytest.raises(ValueError, match='The parameter set_cooling_setpoint cannot take the value 21.0'):
        simulation.set_parameters(accis_params_dict={'set_cooling_setpoint': (21.0, 28.0)})
    with pytest.raises(ValueError, match='The parameter set_clo cannot take the value -1.0'):
        simulation.set_parameters(accis_params_dict={'set_clo': [0.5, -1]})
    assert hook_arguments(building) == kept
    # Both setpoints: a warning if their values overlap, and the full set without the combinations that cross
    with pytest.warns(UserWarning, match=r'The values of set_heating_setpoint \(up to 26.0\) and of '
                                         r'set_cooling_setpoint \(from 25.0\) overlap'):
        simulation.set_parameters(accis_params_dict={'set_heating_setpoint': [20, 26],
                                                     'set_cooling_setpoint': [25, 28]})
    simulation.sampling_full_set()
    plan = simulation.parameters_values_df
    assert sorted(zip(plan['set_heating_setpoint'], plan['set_cooling_setpoint'])) == [(20, 25), (20, 28), (26, 28)]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        simulation.set_parameters(accis_params_dict={'set_heating_setpoint': [19, 21],
                                                     'set_cooling_setpoint': [25, 28]})
    assert not [item for item in caught if 'overlap' in str(item.message)]
    simulation.sampling_full_set()
    assert len(simulation.parameters_values_df) == 4
    # In a model whose hook reads the occupants from the People objects, these are not its parameters (those of the
    # schedules of the People objects are: test_people_inputs_parameters.py)
    people = _accis_model(tmp_path / 'people')
    simulation = _simulation([people], 'set setpoints', bypass_add_accis=True,
                             setpoints_arguments={'set_cooling_setpoint': 27, 'set_heating_setpoint': 21,
                                                  'method': 'bisection'})
    for name in ('set_met', 'set_clo', 'set_air_speed'):
        with pytest.raises(ValueError, match=rf'The parameter {name} cannot take the value 1.0 in the model 1 .*This '
                                             rf'model reads it from the schedules of its People objects'):
            simulation.set_parameters(accis_params_dict={name: [1.0, 1.2]})
    simulation.set_parameters(accis_params_dict={'set_air_speed_heating': [0.1, 0.2]})


@needs_idd
def test_the_setpoints_of_the_set_by_their_midpoint_and_band_cannot_cross(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _accis_model(tmp_path / 'model')
    simulation = _simulation([building], 'set setpoints', bypass_add_accis=True,
                             setpoints_arguments=dict(SET_ARGUMENTS))
    kept = hook_arguments(building)
    # Ranges that would overlap as setpoints (a midpoint of 20 to 28 °C of SET and a band of 1 to 8 K): no warning
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        simulation.set_parameters(accis_params_dict={'set_midpoint': (20.0, 28.0), 'set_band': (1.0, 8.0)})
    assert not [item for item in caught if 'overlap' in str(item.message)]
    assert [p.value_descriptors[0].name for p in simulation.parameters_list] == ['set_midpoint', 'set_band']
    assert hook_arguments(building) == kept
    # Every sample of a Latin hypercube has a heating setpoint below the cooling one: the plan is valid, and the hook
    # of each row can be made
    simulation.set_problem()
    simulation.sampling_lhs(num_samples=12)
    plan = simulation.parameters_values_df
    assert len(plan) == 12 and set_setpoints.check_plan(plan, [building]) is None
    for _, row in plan.iterrows():
        trial = copy.deepcopy(building)
        for parameter in simulation.parameters_list:
            name = parameter.value_descriptors[0].name
            parameter.selector.set(trial, row[name])
        hook = ch.hook_from_model(trial)
        midpoint, band = float(row['set_midpoint']), float(row['set_band'])
        assert (hook.set_heating_setpoint, hook.set_cooling_setpoint) == (midpoint - band / 2, midpoint + band / 2)
        assert hook.set_heating_setpoint < hook.set_cooling_setpoint
    assert hook_arguments(building) == kept
    # One of them alone: the other one is that of the setpoints of the models (21 and 27 °C of SET)
    simulation.set_parameters(accis_params_dict={'set_band': [2, 4, 6]})
    trial = copy.deepcopy(building)
    simulation.parameters_list[0].selector.set(trial, np.int64(4))
    assert (hook_arguments(trial)['set_heating_setpoint'], hook_arguments(trial)['set_cooling_setpoint']) == (22, 26)
    # A band that is not greater than 0, and the setpoints with their midpoint or band in the same study
    with pytest.raises(ValueError, match=r'The parameter set_band cannot take the value 0.0 in the model 1 .*must be '
                                         r'greater than 0'):
        simulation.set_parameters(accis_params_dict={'set_midpoint': (22.0, 26.0), 'set_band': (0.0, 6.0)})
    for others in ({'set_cooling_setpoint': [26, 28]}, {'set_heating_setpoint': [19, 21]}):
        with pytest.raises(ValueError, match='by themselves .* or by their midpoint and the width of their band .*, '
                                             'not by both'):
            simulation.set_parameters(accis_params_dict={'set_midpoint': [23, 25], **others})
    assert hook_arguments(building) == kept
    # Comfort standard 24 has its own band
    sun2026 = _simulation([_accis_model(tmp_path / 'sun2026')], 'sun2026 setpoints', bypass_add_accis=True)
    with pytest.raises(ValueError, match='not allowed in parameters_type sun2026 setpoints: .*set_band'):
        sun2026.set_parameters(accis_params_dict={'set_band': [4, 6]})


@needs_idd
def test_set_parameters_tries_the_parameters_of_comfort_standard_24(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _accis_model(tmp_path / 'hook')
    simulation = _simulation([building], 'sun2026 setpoints', bypass_add_accis=True)
    kept = hook_arguments(building)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        simulation.set_parameters(accis_params_dict={'tsv_limit': [0.5, 0.7, 1.0],
                                                     'set_air_speed_heating': [0.1, 0.3],
                                                     'heating_setpoint_minimum': [16, 18]})
    assert hook_arguments(building) == kept
    for accis_params_dict, message in (
            ({'tsv_limit': [0.5, 0.6]}, 'The parameter tsv_limit cannot take the value 0.6'),
            ({'ems_relaxation': [0.5, 1.0]}, 'ems_relaxation is an argument of the fallback of the EMS, which this '
                                             'model has not'),
            ({'ems_slope': (0.5, 2.0)}, 'The parameter ems_slope cannot take the value 0.5'),
            ({'set_cooling_setpoint': [27, 28]}, 'not allowed in parameters_type sun2026 setpoints'),
            ({'set_met': [1.0, 1.2]}, 'not allowed in parameters_type sun2026 setpoints')):
        with pytest.raises(ValueError, match=message):
            simulation.set_parameters(accis_params_dict=accis_params_dict)
    assert hook_arguments(building) == kept
    # With the fallback of the EMS and comfort mode 2: its parameters, and not the air speed of the heating setpoint
    fallback = _accis_model(tmp_path / 'fallback')
    simulation = _simulation([fallback], 'sun2026 setpoints', bypass_add_accis=True,
                             setpoints_arguments={'comfort_mode': 2, 'set_offset': 2, 'ems_fallback': True})
    programs = {zone: list(fallback.getobject('EnergyManagementSystem:Program', f'SetSETFeedback_{zone}').fieldvalues)
                for zone in ZONES}
    simulation.set_parameters(accis_params_dict={'set_offset': (1.0, 4.0), 'ems_relaxation': (0.2, 1.0),
                                                 'ems_slope': (0.5, 2.0)})
    with pytest.raises(ValueError, match='The parameter ems_relaxation cannot take the value 1.5'):
        simulation.set_parameters(accis_params_dict={'ems_relaxation': (0.2, 1.5)})
    with pytest.raises(ValueError, match='The parameter set_air_speed_heating cannot take the value 0.1 .*it cannot '
                                         'take air_speed_heating'):
        simulation.set_parameters(accis_params_dict={'set_air_speed_heating': [0.1]})
    # The models, with the programs of their feedback, are not changed
    assert {zone: list(fallback.getobject('EnergyManagementSystem:Program', f'SetSETFeedback_{zone}').fieldvalues)
            for zone in ZONES} == programs


def test_the_full_sets_leave_out_the_setpoints_of_the_set_that_cross():
    plan = pd.DataFrame({'set_heating_setpoint': [20.0, 26.0, 25.0, 21.0],
                         'set_cooling_setpoint': [25.0, 25.0, 25.0, 28.0],
                         'setpoint_tolerance': [0.1, 0.1, 0.1, 0.25]})
    kept = param_accis.drop_invalid_param_combinations(plan)
    assert kept.index.tolist() == [0, 3] and list(kept.columns) == list(plan.columns)
    # One of the setpoints only: there is nothing to compare
    assert len(param_accis.drop_invalid_param_combinations(plan[['set_heating_setpoint']])) == 4
    # The windows of mixed mode, as in the accim predefined models: they are closed with hvac_mode 0, so of the two rows
    # of the same model one stays (until 2026-12-29, only the one of ventilation_control 0 could)
    mixed = pd.DataFrame({'set_cooling_setpoint': [27.0] * 3, 'hvac_mode': [0, 0, 2], 'ventilation_control': [1, 0, 1]})
    assert param_accis.drop_invalid_param_combinations(mixed).index.tolist() == [0, 2]


def test_the_plan_of_the_simulations_is_checked_before_them(tmp_path, monkeypatch):
    kept = [{'kind': 1, 'set_cooling_setpoint': 27, 'set_heating_setpoint': 21}]
    monkeypatch.setattr('accim.sim.ems.hook_arguments.hook_arguments', lambda building: building)
    both = pd.DataFrame({'set_heating_setpoint': [20.0, 26.0, 25.0], 'set_cooling_setpoint': [25.0, 25.0, 25.0]})
    with pytest.raises(ValueError, match=r'2 of the 3 rows of the plan have a heating setpoint of the SET that is not '
                                         r"lower than the cooling one .*\{'set_heating_setpoint': 26.0, "
                                         r"'set_cooling_setpoint': 25.0\}"):
        set_setpoints.check_plan(both, kept)
    assert set_setpoints.check_plan(both.iloc[:1], kept) is None
    # The setpoint that is not a column is that which the models keep
    with pytest.raises(ValueError, match='1 of the 2 rows of the plan .*the one that is not a column is that of the '
                                         'models'):
        set_setpoints.check_plan(pd.DataFrame({'set_heating_setpoint': [20.0, 27.0]}), kept)
    with pytest.raises(ValueError, match='1 of the 2 rows of the plan'):
        set_setpoints.check_plan(pd.DataFrame({'set_cooling_setpoint': [21.0, 25.0]}), kept)
    for plan in (pd.DataFrame({'set_heating_setpoint': [20.0, 26.9]}), pd.DataFrame({'set_met': [1.0, 1.2]}),
                 pd.DataFrame(), both.iloc[:0]):
        assert set_setpoints.check_plan(plan, kept) is None
    # run_parametric_simulation checks it before it simulates or writes anything
    simulation = _empty_simulation('set setpoints')
    simulation.buildings = kept
    calls = []
    monkeypatch.setattr(simulation, '_resolve_results_out_dir', lambda **arguments: calls.append(arguments))
    with pytest.raises(ValueError, match='2 of the 3 rows of the plan'):
        simulation.run_parametric_simulation(df=both, out_dir=str(tmp_path / 'results'))
    assert calls == [] and not (tmp_path / 'results').exists()


# The modifiers ------------------------------------------------------------------------------------------------------

@needs_idd
def test_the_modifiers_change_the_arguments_that_the_models_keep(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _accis_model(tmp_path / 'set')
    ch.apply_set_setpoints(building, air_speed_heating=0.1, **SET_ARGUMENTS)
    # The parameters of BESOS write their values with the modifiers (the numbers of numpy of the plans too)
    for name, value, kept_name in (('set_cooling_setpoint', np.float64(28.5), 'set_cooling_setpoint'),
                                   ('set_heating_setpoint', 19, 'set_heating_setpoint'),
                                   ('set_met', np.float64(1.3), 'met'), ('set_clo', 0.7, 'clo'),
                                   ('set_air_speed', np.float32(0.25), 'air_speed'),
                                   ('set_air_speed_heating', 0.15, 'air_speed_heating')):
        parameters.accis_parameter(name, [float(value)]).selector.set(building, value)
        kept = hook_arguments(building)[kept_name]
        assert kept == pytest.approx(float(value)) and type(kept) in (int, float), name
    hook = ch.hook_from_model(building)
    assert (hook.set_cooling_setpoint, hook.set_heating_setpoint, hook.met, hook.clo) == (28.5, 19, 1.3, 0.7)
    # One at a time, the setpoints can cross each other on the way: the hook checks them when it is made
    param_set.modify_set_heating_setpoint(building, 30)
    with pytest.raises(ValueError, match='must be lower'):
        ch.hook_from_model(building)
    param_set.modify_set_cooling_setpoint(building, 32)
    assert ch.hook_from_model(building).set_cooling_setpoint == 32
    # The wrappers of accim.parametric_and_optimisation.parameters
    parameters.SetClo().modify(building, 0.9)
    assert hook_arguments(building)['clo'] == 0.9
    # Comfort standard 24 with the fallback of the EMS: the programs of the feedback are written again
    fallback = _accis_model(tmp_path / 'fallback')
    ch.apply_sun2026_setpoints(fallback, comfort_mode=2, set_offset=2, ems_fallback=True)
    program = [str(line) for line in
               fallback.getobject('EnergyManagementSystem:Program', 'SetSETFeedback_Block1_Zone1').fieldvalues]
    param_set.modify_set_offset(fallback, 3)
    param_set.modify_ems_relaxation(fallback, 0.8)
    param_set.modify_ems_slope(fallback, np.float64(1.5))
    kept = hook_arguments(fallback)
    assert (kept['set_offset'], kept['ems_relaxation'], kept['ems_slope']) == (3, 0.8, 1.5)
    changed = [str(line) for line in
               fallback.getobject('EnergyManagementSystem:Program', 'SetSETFeedback_Block1_Zone1').fieldvalues]
    assert changed != program and any(f'({ch.SUN2026_NEUTRAL_SET + 3!r}-SET_Pierce_Block1_Zone1)/1.5' in line
                                      for line in changed)
    with pytest.warns(UserWarning, match='linear extrapolation of the causal SET model'):
        parameters.TsvLimit().modify(fallback, 0.7)
    assert hook_arguments(fallback)['tsv_limit'] == 0.7
    # The models without the arguments of a hook of the SET
    with pytest.raises(ValueError, match='The model keeps no arguments of the setpoints of the SET'):
        param_set.modify_set_cooling_setpoint(_accis_model(tmp_path / 'accis'), 27)


# The simulations of BESOS -------------------------------------------------------------------------------------------

HOOK_ZONE = ('EnergyManagementSystem:Program,\n    ApplyHookSetpoints_Zone1,  !- Name\n'
             '    set HookSetpoints_Zone1 = 0;  !- Program Line 1\n\n')
KEPT_ARGUMENTS = ('EnergyManagementSystem:Program,\n    HookArguments,  !- Name\n    set HookArg_kind = 1,\n'
                  '    set HookArg_set_cooling_setpoint = 27;\n\n')
FEEDBACK = ('EnergyManagementSystem:Program,\n    SetSETFeedback_Zone1,  !- Name\n'
            '    set EstimateAHST = 20;  !- Program Line 1\n\n')


@pytest.fixture
def besos_runs(monkeypatch):
    """BESOS with a ``run_energyplus`` that records its calls instead of running EnergyPlus, patched by accim, and the
    simulations with the hook of the model recorded too; the patches of this process are restored after the test."""
    import besos.eplus_funcs as eplus_funcs

    from accim.sim.energyplus_api import model_hooks
    from accim.sim.energyplus_api.runner import SimulationResult

    calls = {'besos': [], 'hook': [], 'result': {}}

    def run_energyplus(building_path, out_dir=None, epw=None, **arguments):
        calls['besos'].append((os.fspath(building_path), out_dir, epw, arguments))

    def run_kept_hook_simulation(idf, epw=None, **arguments):
        calls['hook'].append((os.fspath(idf), epw, arguments))
        return SimulationResult(str(idf), epw, str(arguments.get('output_directory')), 'eplus',
                                **calls['result'])

    calls['result'].update(exit_code=0)
    monkeypatch.setattr(eplus_funcs, 'run_energyplus', run_energyplus)
    monkeypatch.setattr(eplus_funcs, '_accim_setpoint_hooks_patched', False, raising=False)
    monkeypatch.setattr(eplus_funcs, '_accim_copy_in_idf_patched', False, raising=False)
    monkeypatch.setattr(model_hooks, 'run_kept_hook_simulation', run_kept_hook_simulation)
    patches._ensure_run_energyplus_runs_setpoint_hooks()
    assert eplus_funcs.run_energyplus is not run_energyplus
    # Once in each process
    patched = eplus_funcs.run_energyplus
    patches._ensure_run_energyplus_runs_setpoint_hooks()
    assert eplus_funcs.run_energyplus is patched
    return calls


def test_besos_simulates_the_models_that_need_a_hook_with_it(tmp_path, besos_runs, capsys):
    import besos.eplus_funcs as eplus_funcs

    paths = {}
    for name, text in (('plain', 'Version,25.1;\n'), ('hook', HOOK_ZONE + KEPT_ARGUMENTS),
                       ('fallback', HOOK_ZONE + KEPT_ARGUMENTS + FEEDBACK), ('unkept', HOOK_ZONE)):
        paths[name] = tmp_path / name / 'in.idf'
        paths[name].parent.mkdir()
        paths[name].write_text(text, encoding='utf-8')
    assert patches._setpoint_hook_zones(paths['hook']) == ['Zone1'] == patches._setpoint_hook_zones(paths['unkept'])
    assert patches._setpoint_hook_zones(paths['plain']) == [] == patches._setpoint_hook_zones(paths['fallback'])
    assert patches._setpoint_hook_zones(tmp_path / 'hook' / 'in.epJSON') == []
    # The models without zones that need a hook (those of the fallback of the EMS too), as before
    for name in ('plain', 'fallback'):
        eplus_funcs.run_energyplus(paths[name], out_dir=tmp_path / 'out', epw='site.epw', error_mode='Silent')
    assert [call[0] for call in besos_runs['besos']] == [str(paths['plain']), str(paths['fallback'])]
    # (accim keeps the folder of a simulation that fails, so besos is told not to)
    assert besos_runs['besos'][0][1:] == (tmp_path / 'out', 'site.epw', {'error_mode': 'Silent', 'err_dir': None})
    assert besos_runs['hook'] == []
    # The model that needs a hook, with the backend of the API and the hook that it keeps, with the names of the
    # output files of BESOS and without the CSV files
    capsys.readouterr()
    assert eplus_funcs.run_energyplus(paths['hook'], out_dir=tmp_path / 'out', epw='site.epw', err_dir=tmp_path / 'err',
                                      error_mode='Silent', ep_path='/energyplus', expand_objects=True) is None
    assert len(besos_runs['besos']) == 2
    assert besos_runs['hook'] == [(str(paths['hook']), 'site.epw', {
        'raise_errors': False, 'energyplus_dir': '/energyplus', 'output_directory': str(tmp_path / 'out'),
        'output_prefix': 'eplus', 'output_suffix': 'L', 'readvars': False, 'expand_objects': True, 'verbose': False})]
    assert 'Running EnergyPlus with its Python API and the setpoints hook of the model' in capsys.readouterr().out
    # The arguments by position, as run_energyplus takes them (out_dir, epw...), and its output with stdout_mode
    eplus_funcs.run_energyplus(paths['hook'], tmp_path / 'other', 'other.epw', stdout_mode='Verbose')
    assert besos_runs['hook'][-1][1] == 'other.epw'
    assert (besos_runs['hook'][-1][2]['output_directory'], besos_runs['hook'][-1][2]['verbose'],
            besos_runs['hook'][-1][2]['expand_objects']) == (str(tmp_path / 'other'), True, False)
    assert 'Running EnergyPlus with its Python API' not in capsys.readouterr().out
    # The model that keeps no arguments of its hook (one prepared for a hook without them) is not simulated without it
    with pytest.raises(ValueError, match='it does not keep the arguments of the hook, so the parametric module cannot '
                                         'make it'):
        eplus_funcs.run_energyplus(paths['unkept'], out_dir=tmp_path / 'out', epw='site.epw')
    assert len(besos_runs['besos']) == 2 and len(besos_runs['hook']) == 2
    # The simulations whose results are not read (the test simulation of the available outputs) run as before
    with patches._without_setpoint_hooks():
        eplus_funcs.run_energyplus(paths['hook'], out_dir=tmp_path / 'out', epw='site.epw')
        eplus_funcs.run_energyplus(paths['unkept'], out_dir=tmp_path / 'out', epw='site.epw')
    assert [call[0] for call in besos_runs['besos'][2:]] == [str(paths['hook']), str(paths['unkept'])]
    assert len(besos_runs['hook']) == 2
    eplus_funcs.run_energyplus(paths['hook'], out_dir=tmp_path / 'out', epw='site.epw')
    assert len(besos_runs['hook']) == 3


def test_the_failed_simulations_with_the_hook_are_those_of_besos(tmp_path, besos_runs, capsys):
    import besos.eplus_funcs as eplus_funcs

    path = tmp_path / 'in.idf'
    path.write_text(HOOK_ZONE + KEPT_ARGUMENTS, encoding='utf-8')
    out_dir, err_dir = tmp_path / 'out', tmp_path / 'err'
    out_dir.mkdir()
    (out_dir / 'eplusout.err').write_text('** Severe  ** the error of EnergyPlus\n', encoding='utf-8')
    err_dir.mkdir()
    (err_dir / 'old.txt').write_text('of an earlier simulation', encoding='utf-8')
    besos_runs['result'].update(exit_code=1, error='ValueError: set_heating_setpoint must be lower')
    # As run_energyplus of BESOS: the .err file is printed (unless error_mode is 'Silent'), the output folder is copied
    # to err_dir, and an error is raised
    with pytest.raises(RuntimeError, match='the setpoints hook of the model failed: ValueError: set_heating_setpoint '
                                           'must be lower'):
        eplus_funcs.run_energyplus(path, out_dir=out_dir, epw='site.epw', err_dir=err_dir, error_mode='Print')
    assert 'the error of EnergyPlus' in capsys.readouterr().out
    assert sorted(item.name for item in err_dir.iterdir()) == ['eplusout.err']
    with pytest.raises(RuntimeError, match='the setpoints hook of the model failed'):
        eplus_funcs.run_energyplus(path, out_dir=out_dir, epw='site.epw', err_dir=err_dir, error_mode='Silent')
    assert 'the error of EnergyPlus' not in capsys.readouterr().out


def test_the_copy_of_the_model_is_kept_for_the_simulations_with_the_hook(tmp_path, besos_runs):
    import besos.eplus_funcs as eplus_funcs

    # The patch that copies in.idf to the output folder wraps that of the hooks, in whatever order they are asked for
    patches._ensure_run_energyplus_copies_in_idf()
    path = tmp_path / 'besos' / 'in.idf'
    path.parent.mkdir()
    path.write_text(HOOK_ZONE + KEPT_ARGUMENTS, encoding='utf-8')
    eplus_funcs.run_energyplus(path, out_dir=str(tmp_path / 'out'), epw='site.epw')
    assert (tmp_path / 'out' / 'in.idf').read_text(encoding='utf-8') == HOOK_ZONE + KEPT_ARGUMENTS
    assert len(besos_runs['hook']) == 1 and besos_runs['besos'] == []


@needs_idd
def test_the_test_simulation_of_the_available_outputs_runs_without_the_hook(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _accis_model(tmp_path / 'model', days=1)
    simulation = _simulation([building], 'set setpoints', bypass_add_accis=True,
                             setpoints_arguments=dict(SET_ARGUMENTS))
    bypassed = []

    class Outputs:
        variablereaderlist = []
        meterreaderlist = [['Cooling:Electricity', 'Hourly']]

    def available_outputs(*args, **kwargs):
        bypassed.append(patches._SETPOINT_HOOKS_BYPASSED)
        return Outputs()

    monkeypatch.setattr('accim.parametric_and_optimisation.main.print_available_outputs_mod', available_outputs)
    assert not patches._SETPOINT_HOOKS_BYPASSED
    # Only the names of its outputs are read, the same without the hook: EnergyPlus alone runs it
    available = simulation.discover_available_outputs()
    assert bypassed == [True] and not patches._SETPOINT_HOOKS_BYPASSED
    assert available['meters']['key_name'].tolist() == ['Cooling:Electricity']

    # And so the test simulation that writes the RDD and MDD files (which this one does not write)
    def run_building(*args, **kwargs):
        bypassed.append(patches._SETPOINT_HOOKS_BYPASSED)

    monkeypatch.setattr('besos.eplus_funcs.run_building', run_building)
    with pytest.raises(RuntimeError, match='Failed to generate'):
        simulation.discover_available_outputs(prefer='rdd_mdd', refresh=True)
    assert bypassed == [True, True] and not patches._SETPOINT_HOOKS_BYPASSED


# EnergyPlus ---------------------------------------------------------------------------------------------------------

def _run(simulation, parameters_values, out_dir):
    simulation.set_output_meters_to_idf(output_meters=METERS, validate=False)
    simulation.set_output_readers(df_output_meter=pd.DataFrame({'key_name': METERS, 'frequency': ['Hourly'] * 2}))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        simulation.set_parameters(accis_params_dict=parameters_values)
    simulation.set_problem()
    simulation.sampling_full_set()
    return simulation.run_parametric_simulation(out_dir=str(out_dir), processes=1, keep_dirs=True, keep_input=True)


def _column(results, start):
    [name] = [column for column in results.columns if column.startswith(start)]
    return results[name]


@needs_energyplus
def test_a_parametric_simulation_of_the_setpoints_of_the_set_in_energyplus(tmp_path, monkeypatch, capfd):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _sample_model(tmp_path / 'model', days=1)
    simulation = _simulation([building], 'set setpoints', setpoints_arguments=dict(SET_ARGUMENTS))
    results = _run(simulation, {'set_cooling_setpoint': [25, 28]}, tmp_path / 'results')
    assert 'Running EnergyPlus with its Python API and the setpoints hook of the model' in capfd.readouterr().out
    assert results['set_cooling_setpoint'].tolist() == [25, 28]
    assert results[METERS].notna().all().all() and (results['Heating:Electricity'] == 0).all()
    # The cooling setpoint of the SET of 28 °C needs less energy than that of 25 °C
    low, high = results['Cooling:Electricity']
    assert 0 < high < 0.9 * low
    for value, folder in zip((25, 28), results['output_dir']):
        # The model simulated keeps the value of the parameter, and its other arguments
        kept = ch.hook_from_file(Path(folder) / 'in.idf')
        assert (kept.set_cooling_setpoint, kept.set_heating_setpoint, kept.met) == (value, 21, 1.1)
        # The setpoints of the zones are those of its hook (their table, by the relative humidity), not those of the
        # comfort standard of the ACCIS
        outputs = pd.read_csv(Path(folder) / 'eplusout.csv')
        limits = sorted(kept.setpoints_of_humidity(humidity)[1] for humidity in (0, 100))
        for zone in ZONES:
            cooling = _column(outputs, f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [')
            assert limits[0] - 1e-6 <= cooling.min() <= cooling.max() <= limits[1] + 1e-6
            assert cooling.max() - cooling.min() > 0.1
            assert _column(outputs, f'EMS:SETsaturated_{zone} [').sum() == 0


@needs_energyplus
def test_a_parametric_simulation_of_comfort_standard_24_with_the_fallback_of_the_ems(tmp_path, monkeypatch, capfd):
    _pythermalcomfort()
    from accim.sim.energyplus_api import model_hooks

    monkeypatch.chdir(tmp_path)
    building = _sample_model(tmp_path / 'model', days=1)
    simulation = _simulation([building], 'sun2026 setpoints', setpoints_arguments={'ems_fallback': True})

    def not_called(*args, **kwargs):
        raise AssertionError('The models with the fallback of the EMS need no hook')

    monkeypatch.setattr(model_hooks, 'run_kept_hook_simulation', not_called)
    results = _run(simulation, {'tsv_limit': [0.5, 1.0]}, tmp_path / 'results')
    # EnergyPlus alone simulates them, as the models of the other parameters types
    assert 'Running EnergyPlus with its Python API' not in capfd.readouterr().out
    assert results['tsv_limit'].tolist() == [0.5, 1.0] and results[METERS].notna().all().all()
    narrow, wide = results['Cooling:Electricity']
    assert 0 < wide < 0.9 * narrow
    for limit, folder in zip((0.5, 1.0), results['output_dir']):
        outputs = pd.read_csv(Path(folder) / 'eplusout.csv')
        for zone in ZONES:
            # After the first hours, in which the feedback begins, the causal TSV of the zone stays below the limit of
            # the band of each simulation (the cooling setpoint), within the tolerance of the feedback
            tsv = _column(outputs, f'EMS:TSV_causal_{zone} [').iloc[6:]
            assert tsv.max() <= limit + 0.1, (limit, zone, tsv.max())
        assert _column(outputs, 'EMS:TSV_causal_Block1_Zone1 [').max() > limit - 0.2
