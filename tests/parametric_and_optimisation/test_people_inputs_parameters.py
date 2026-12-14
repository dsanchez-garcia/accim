"""Tests for the parameters of the schedules of the People objects in the parameters types of the setpoints of a hook
(accim 1.2.0; ``params_dicts.people_inputs_params``): the clothing insulation, the activity level and the air velocity
of the occupants, for the whole year (``clothing_insulation``, ``activity_level`` and ``air_velocity``, the parameters
of 'apmv setpoints', with their modifiers) or for a season (``clothing_insulation_cooling_season``...), in the models
whose hook reads those inputs from the People objects.

Their modifiers (``param_apmv``) write the schedules with :func:`accim.sim.apmv.set_pmv_input_parameters`, those of a
season with the cooling season of the ACCIS of each zone, and make the sensors of the hook read them
(:func:`accim.sim.comfort_hooks.update_people_sensors`, ``tests/core/test_update_people_sensors.py``). The last test
simulates the sample model with EnergyPlus 25.1.

In an optimisation with several processes, each evaluation writes its parameters in a process that has read no model:
the last two tests are for the IDD of eppy there (2026-12-12), one of them with EnergyPlus.
"""
import copy
import json
import os
import pickle
import subprocess
import sys
import warnings
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip('besos')

from accim.parametric_and_optimisation import parameters, params_dicts, set_setpoints  # noqa: E402
from accim.parametric_and_optimisation.funcs_for_besos import param_apmv  # noqa: E402
from accim.sim import comfort_hooks as ch  # noqa: E402
from accim.sim.apmv import set_pmv_input_parameters  # noqa: E402
from accim.sim.ems.hook_arguments import hook_arguments  # noqa: E402
from accim.sim.ems.inputs import input_programs, set_inputs  # noqa: E402

from .test_hook_setpoints_parameters import ATHB_NAMES, PMV_ARGUMENTS, PMV_HOOK_NAMES  # noqa: E402
from .test_set_setpoints_parameters import (  # noqa: E402
    EPW,
    REPO,
    METERS,
    SET_NAMES,
    SUN2026_NAMES,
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

INPUTS = ('clothing_insulation', 'activity_level', 'air_velocity')
PEOPLE_NAMES = [name for pmv_input in INPUTS
                for name in (pmv_input, f'{pmv_input}_heating_season', f'{pmv_input}_cooling_season')]
#: The hook of the ATHB never reads the clothing insulation of the People objects
ATHB_PEOPLE_NAMES = [name for name in PEOPLE_NAMES if not name.startswith('clothing_insulation')]
PEOPLE = {'Block1_Zone1': 'People_Block1_Zone1', 'Block1_Zone2': 'People_Block1_Zone2'}
SET_SETPOINTS = {'set_cooling_setpoint': 27, 'set_heating_setpoint': 21, 'method': 'bisection'}


def _sensors(building, prefix):
    """The schedule that the sensor of a prefix reads in each zone."""
    return {sensor.Name[len(prefix) + 1:]: sensor.OutputVariable_or_OutputMeter_Index_Key_Name
            for sensor in building.idfobjects['EnergyManagementSystem:Sensor'] if sensor.Name.startswith(f'{prefix}_')}


def _value(building, name, day_of_year):
    """The value of a Schedule:Compact object on a day of a year that is not a leap year."""
    day = date(2007, 1, 1) + timedelta(days=day_of_year - 1)
    tokens = [token.strip() for field in building.getobject('Schedule:Compact', name).fieldvalues[3:]
              for token in str(field).split(',') if token.strip()]
    for through, value in zip(tokens[0::4], tokens[3::4]):
        month, day_of_month = (int(number) for number in through.replace('Through:', '').split('/'))
        if (day.month, day.day) <= (month, day_of_month):
            return float(value)
    raise AssertionError(f'{name} has no value for the day {day_of_year}')


def _hook_model(folder, apply=ch.apply_pmv_hook_setpoints, **arguments):
    """The sample model with the ACCIS and the setpoints of a hook (by default, those of the PMV, whose hook reads its
    occupants from the People objects)."""
    building = _accis_model(folder)
    apply(building, **arguments)
    return building


# The parameters -----------------------------------------------------------------------------------------------------

def test_the_parameters_of_the_schedules_of_the_people_objects():
    assert list(params_dicts.people_inputs_params) == PEOPLE_NAMES
    hook_names = list(params_dicts.hook_accis_params)
    # After the parameters of each hook and before those of the ACCIS that act on its setpoints
    for parameters_type, own, people_names, get_names in (
            ('set setpoints', SET_NAMES, PEOPLE_NAMES, parameters.get_available_params_set_setpoints),
            ('sun2026 setpoints', SUN2026_NAMES, PEOPLE_NAMES, parameters.get_available_params_sun2026_setpoints),
            ('athb setpoints', ATHB_NAMES, ATHB_PEOPLE_NAMES, parameters.get_available_params_athb_setpoints),
            ('pmv hook setpoints', PMV_HOOK_NAMES, PEOPLE_NAMES, parameters.get_available_params_pmv_hook_setpoints)):
        simulation = _empty_simulation(parameters_type)
        assert simulation.get_available_parameters() == own + people_names + hook_names
        assert get_names() == simulation.get_available_parameters()
    # Those of the whole year are the parameters of the setpoints based on the PMV, with their modifiers; those of a
    # season are parameters of the setpoints of a hook only
    for name in INPUTS:
        assert params_dicts.people_inputs_params[name] is params_dicts.apmv_setpoints_params[name]
        assert params_dicts.people_inputs_params[name] is params_dicts.epmv_setpoints_params[name]
    seasons = [name for name in PEOPLE_NAMES if name not in INPUTS]
    for parameters_type in ('accim predefined model', 'accim custom model', 'apmv setpoints', 'epmv setpoints'):
        assert not set(seasons) & set(_empty_simulation(parameters_type).get_available_parameters())
    for name in PEOPLE_NAMES:
        modifier = params_dicts.all_params[name]
        assert modifier is params_dicts.people_inputs_params[name] and modifier.__module__ == param_apmv.__name__
    assert params_dicts.all_params['clothing_insulation_cooling_season'] is (
        param_apmv.change_clothing_insulation_cooling_season_all_zones)
    assert params_dicts.all_params['air_velocity_heating_season'] is (
        param_apmv.change_air_velocity_heating_season_all_zones)
    # Their names are case-insensitive, and they have no names of accim 0.x
    assert params_dicts.resolve_parameter_name('Clothing_Insulation_Cooling_Season') == (
        'clothing_insulation_cooling_season')
    assert not set(params_dicts.LEGACY_PARAMETER_NAMES.values()) & set(seasons)


def test_the_wrappers_and_the_descriptors_of_the_people_inputs_by_season():
    for cls, name in ((parameters.Clo, 'clothing_insulation'),
                      (parameters.CloHeatingSeason, 'clothing_insulation_heating_season'),
                      (parameters.CloCoolingSeason, 'clothing_insulation_cooling_season'),
                      (parameters.Met, 'activity_level'),
                      (parameters.MetHeatingSeason, 'activity_level_heating_season'),
                      (parameters.MetCoolingSeason, 'activity_level_cooling_season'),
                      (parameters.AirVelocity, 'air_velocity'),
                      (parameters.AirVelocityHeatingSeason, 'air_velocity_heating_season'),
                      (parameters.AirVelocityCoolingSeason, 'air_velocity_cooling_season')):
        assert cls().name == name and name in params_dicts.all_params
    descriptor = parameters.accis_parameter('clothing_insulation_cooling_season', (0.3, 0.7)).value_descriptors[0]
    assert (descriptor.name, descriptor.min, descriptor.max) == ('clothing_insulation_cooling_season', 0.3, 0.7)
    descriptor = parameters.accis_parameter('activity_level_heating_season', [110, 130]).value_descriptors[0]
    assert descriptor.name == 'activity_level_heating_season' and list(descriptor.options) == [110, 130]


# The modifiers ------------------------------------------------------------------------------------------------------

@needs_idd
def test_the_modifiers_of_the_whole_year_in_the_model_of_a_hook(tmp_path):
    _pythermalcomfort()
    building = _hook_model(tmp_path / 'model')
    kept = hook_arguments(building)
    assert ch.kept_people_inputs(building) == ['met', 'clo', 'air_speed']
    param_apmv.change_clothing_insulation_all_zones(building, 0.7)
    param_apmv.change_activity_level_all_zones(building, 126)
    parameters.AirVelocity().modify(building, 0.2)
    for zone in ZONES:
        people = building.getobject('People', f'People {zone.replace("_", ":")}')
        for field, short, value in (('Clothing_Insulation_Schedule_Name', 'Clo', 0.7),
                                    ('Activity_Level_Schedule_Name', 'Act', 126),
                                    ('Air_Velocity_Schedule_Name', 'Vel', 0.2)):
            assert getattr(people, field) == f'Sch_{short}_{PEOPLE[zone]}'
            assert [_value(building, f'Sch_{short}_{PEOPLE[zone]}', day) for day in (1, 200, 365)] == [value] * 3
        # The People objects keep the adaptive models of the ACCIS, and get that of Fanger
        assert [str(getattr(people, f'Thermal_Comfort_Model_{number}_Type')) for number in range(1, 4)] == [
            'AdaptiveASH55', 'AdaptiveCEN15251', 'Fanger']
    # The sensors of the hook read the new schedules, and the model keeps the arguments of its hook
    for prefix, short in (('SET_Clo', 'Clo'), ('SET_Act', 'Act'), ('SET_Vel', 'Vel')):
        assert _sensors(building, prefix) == {zone: f'Sch_{short}_{PEOPLE[zone]}' for zone in ZONES}
    assert hook_arguments(building) == kept
    hook = ch.hook_from_model(building)
    assert {zone: values['clothing'] for zone, values in hook.people.items()} == {
        zone: f'Sch_Clo_{PEOPLE[zone]}' for zone in ZONES}


@needs_idd
def test_the_modifiers_of_a_season_take_the_cooling_season_of_the_accis(tmp_path):
    _pythermalcomfort()
    building = _hook_model(tmp_path / 'model')
    # The activity level and air velocity schedules of the sample model have one value for the year (110.7 W/person
    # and 0.137 m/s): that of the other season. The cooling season of the ACCIS by default: from the day 121 (1 May)
    # to the day 273 (30 September)
    param_apmv.change_activity_level_cooling_season_all_zones(building, 100)
    parameters.AirVelocityHeatingSeason().modify(building, 0.1)
    days = (120, 121, 273, 274)
    for zone in ZONES:
        assert [_value(building, f'Sch_Act_{PEOPLE[zone]}', day) for day in days] == [110.7, 100, 100, 110.7]
        assert [_value(building, f'Sch_Vel_{PEOPLE[zone]}', day) for day in days] == [0.1, 0.137, 0.137, 0.1]
    assert _sensors(building, 'SET_Act') == {zone: f'Sch_Act_{PEOPLE[zone]}' for zone in ZONES}
    assert _sensors(building, 'SET_Vel') == {zone: f'Sch_Vel_{PEOPLE[zone]}' for zone in ZONES}
    # The other season of a schedule of these modifiers is kept too, whatever the order
    param_apmv.change_activity_level_heating_season_all_zones(building, 120)
    param_apmv.change_air_velocity_cooling_season_all_zones(building, 0.3)
    for zone in ZONES:
        assert [_value(building, f'Sch_Act_{PEOPLE[zone]}', day) for day in days] == [120, 100, 100, 120]
        assert [_value(building, f'Sch_Vel_{PEOPLE[zone]}', day) for day in days] == [0.1, 0.3, 0.3, 0.1]
    # The clothing insulation schedules of the sample model change on other days (2 April and 1 October), so they do
    # not give the value of the other season with the cooling season of the ACCIS: the model does not change
    before = building.idfstr()
    with pytest.raises(ValueError, match=r"clothing_insulation_cooling_season: A dictionary of clothing_insulation "
                                         r"with 'cooling_season' only keeps the value of the other season.*"
                                         r"\(Clothing Schedule \d+\) is not one that this function writes.*For this "
                                         r"parameter, set them in the model before the study, with "
                                         r"accim.sim.apmv.set_pmv_input_parameters and the days of the cooling "
                                         r"season of the ACCIS \(cooling_season_start=121, cooling_season_end=274\)"):
        param_apmv.change_clothing_insulation_cooling_season_all_zones(building, 0.6)
    assert building.idfstr() == before
    # With them set so, they are parameters
    set_pmv_input_parameters(building, clothing_insulation={'heating_season': 1.0, 'cooling_season': 0.5},
                             verbose=False)
    parameters.CloCoolingSeason().modify(building, 0.6)
    parameters.CloHeatingSeason().modify(building, 0.9)
    for zone in ZONES:
        assert [_value(building, f'Sch_Clo_{PEOPLE[zone]}', day) for day in days] == [0.9, 0.6, 0.6, 0.9]
    assert _sensors(building, 'SET_Clo') == {zone: f'Sch_Clo_{PEOPLE[zone]}' for zone in ZONES}


@needs_idd
def test_the_cooling_season_of_each_zone(tmp_path):
    _pythermalcomfort()
    # The cooling season of the ACCIS on the days of the clothing insulation schedules of the sample model in a zone
    # (from 2 April, the day 92), and that of the other zone from 1 June to 31 August (the days 152 and 244)
    building = _accis_model(tmp_path / 'model')
    programs = input_programs(building)
    set_inputs(programs['Block1_Zone1'], {'CoolSeasonStart': 92, 'CoolSeasonEnd': 274})
    set_inputs(programs['Block1_Zone2'], {'CoolSeasonStart': 152, 'CoolSeasonEnd': 244})
    assert param_apmv._cooling_seasons(building) == {(92, 274): ['Block1:Zone1'], (152, 244): ['Block1:Zone2']}
    ch.apply_pmv_hook_setpoints(building)
    param_apmv.change_activity_level_cooling_season_all_zones(building, 100)
    days = (91, 92, 151, 152, 243, 244, 273, 274)
    assert [_value(building, 'Sch_Act_People_Block1_Zone1', day) for day in days] == [
        110.7, 100, 100, 100, 100, 100, 100, 110.7]
    assert [_value(building, 'Sch_Act_People_Block1_Zone2', day) for day in days] == [
        110.7, 110.7, 110.7, 100, 100, 110.7, 110.7, 110.7]
    # The schedule of the model of the first zone gives its heating season (1 clo); that of the second zone does not,
    # with its days, and the model does not change (the schedule of the first zone neither)
    before = building.idfstr()
    with pytest.raises(ValueError, match=r"clothing_insulation_cooling_season: .*'People Block1:Zone2' \(Clothing "
                                         r"Schedule \d+\) is not one that this function writes.*"
                                         r"cooling_season_start=152, cooling_season_end=244"):
        param_apmv.change_clothing_insulation_cooling_season_all_zones(building, 0.6)
    assert building.idfstr() == before
    set_inputs(programs['Block1_Zone2'], {'CoolSeasonStart': 92, 'CoolSeasonEnd': 274})
    param_apmv.change_clothing_insulation_cooling_season_all_zones(building, 0.6)
    for zone in ZONES:
        assert [_value(building, f'Sch_Clo_{PEOPLE[zone]}', day) for day in (91, 92, 273, 274)] == [1, 0.6, 0.6, 1]
    # A model without the ACCIS has no cooling season
    plain = _sample_model(tmp_path / 'plain')
    with pytest.raises(ValueError, match='The model has not the ACCIS'):
        param_apmv.change_activity_level_cooling_season_all_zones(plain, 100)
    # ... but the parameters of the whole year are those of the setpoints based on the PMV, as before
    param_apmv.change_activity_level_all_zones(plain, 100)
    assert _value(plain, 'Sch_Act_People_Block1_Zone1', 200) == 100


@needs_idd
def test_the_hooks_of_the_set_of_comfort_standard_24_and_of_the_athb(tmp_path):
    _pythermalcomfort()
    # A hook of the SET that reads the metabolic rate and the air speed from the People objects
    building = _hook_model(tmp_path / 'set', ch.apply_set_setpoints, **SET_SETPOINTS, clo=0.5)
    param_apmv.change_activity_level_all_zones(building, 126)
    assert _sensors(building, 'SET_Act') == {zone: f'Sch_Act_{PEOPLE[zone]}' for zone in ZONES}
    assert not _sensors(building, 'SET_Clo')
    before = building.idfstr()
    with pytest.raises(ValueError, match='The hook of the setpoints of this model does not read the clothing '
                                         'insulation from the People objects, so clothing_insulation_heating_season '
                                         'would not change its setpoints: the parameter of the clothing insulation '
                                         'of the hook is set_clo'):
        param_apmv.change_clothing_insulation_heating_season_all_zones(building, 0.9)
    assert building.idfstr() == before
    # Comfort standard 24 always reads its occupants from the People objects; with the fallback of the EMS, its
    # programs go on reading the sensor of the activity level
    building = _hook_model(tmp_path / 'sun2026', ch.apply_sun2026_setpoints, ems_fallback=True)
    programs = '\n'.join(str(field) for program in building.idfobjects['EnergyManagementSystem:Program']
                         for field in program.fieldvalues)
    assert all(f'SET_Act_{zone}' in programs for zone in ZONES)
    for name, value in (('clothing_insulation', 0.6), ('activity_level', 120), ('air_velocity', 0.3)):
        params_dicts.sun2026_setpoints_params[name](building, value)
    for prefix, short in (('SET_Clo', 'Clo'), ('SET_Act', 'Act'), ('SET_Vel', 'Vel')):
        assert _sensors(building, prefix) == {zone: f'Sch_{short}_{PEOPLE[zone]}' for zone in ZONES}
    # The hook of the ATHB reads the metabolic rate and the air speed from the People objects when it is asked to,
    # never the clothing insulation
    building = _hook_model(tmp_path / 'athb', ch.apply_athb_setpoints, met=None)
    param_apmv.change_activity_level_cooling_season_all_zones(building, 100)
    assert _sensors(building, 'ATHB_Act') == {zone: f'Sch_Act_{PEOPLE[zone]}' for zone in ZONES}
    for modifier, name, parameter in (
            (param_apmv.change_air_velocity_all_zones, 'the air speed', 'athb_air_speed'),
            (param_apmv.change_clothing_insulation_all_zones, 'the clothing insulation', 'athb_clo')):
        with pytest.raises(ValueError, match=f'does not read {name} from the People objects.*the parameter of '
                                             f'{name} of the hook is {parameter}'):
            modifier(building, 0.5)


@needs_idd
def test_the_modifiers_refuse_what_would_not_change_the_setpoints(tmp_path):
    _pythermalcomfort()
    # A model that keeps numbers of the occupants of its hook: their parameters are those of the numbers
    building = _hook_model(tmp_path / 'numbers', **PMV_ARGUMENTS)
    assert ch.kept_people_inputs(building) == []
    before = building.idfstr()
    for name, value, what, parameter in (
            ('clothing_insulation', 0.5, 'the clothing insulation', 'pmv_hook_clo'),
            ('activity_level_cooling_season', 120, 'the metabolic rate', 'pmv_hook_met'),
            ('air_velocity_heating_season', 0.2, 'the air speed', 'pmv_hook_air_speed')):
        with pytest.raises(ValueError, match=f'The hook of the setpoints of this model does not read {what} from '
                                             f'the People objects, so {name} would not change its setpoints: the '
                                             f'parameter of {what} of the hook is {parameter}'):
            params_dicts.pmv_hook_setpoints_params[name](building, value)
    assert building.idfstr() == before
    # The values are numbers of at least 0, with the warnings of the parameters of the setpoints based on the PMV
    building = _hook_model(tmp_path / 'people')
    for name in ('clothing_insulation', 'clothing_insulation_cooling_season'):
        for value in (-0.1, '0.5', True, None):
            with pytest.raises(ValueError, match=f'{name} must be a number of at least 0'):
                params_dicts.all_params[name](building, value)
    with pytest.warns(UserWarning, match=r'activity_level_cooling_season 60(\.0)? W/person is outside 82.8 to 417.6 '
                                         r'W/person'):
        param_apmv.change_activity_level_cooling_season_all_zones(building, 60)
    with pytest.warns(UserWarning, match=r'air_velocity_heating_season 1\.5 m/s is outside 0\.0 to 1\.0 m/s'):
        param_apmv.change_air_velocity_heating_season_all_zones(building, 1.5)
    with pytest.warns(UserWarning, match=r'clothing_insulation 1\.8 clo is above 1\.5 clo'):
        param_apmv.change_clothing_insulation_all_zones(building, 1.8)
    # A zone with several People objects: each one would get its schedule, and the hook reads one of each zone
    building = _accis_model(tmp_path / 'several')
    second = building.copyidfobject(building.getobject('People', 'People Block1:Zone1'))
    second.Name = 'More people Block1:Zone1'
    ch.apply_pmv_hook_setpoints(building)
    before = building.idfstr()
    with pytest.raises(ValueError, match=r'activity_level gives a schedule to each People object, and the hook of '
                                         r'the setpoints reads one schedule of each zone: these zones have several '
                                         r"People objects \(\{'Block1_Zone1': \['More people Block1:Zone1', 'People "
                                         r"Block1:Zone1'\]\}\)"):
        param_apmv.change_activity_level_all_zones(building, 126)
    assert building.idfstr() == before


# The studies --------------------------------------------------------------------------------------------------------

@needs_idd
def test_set_parameters_tries_the_parameters_of_the_people_objects_in_the_models(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    # By default, the hook of the PMV reads its occupants from the People objects: their schedules are parameters
    building = _accis_model(tmp_path / 'people')
    simulation = _simulation([building], 'pmv hook setpoints', bypass_add_accis=True)
    before = building.idfstr()
    simulation.set_parameters(accis_params_dict={'clothing_insulation': [0.5, 1.0], 'activity_level': [110, 130],
                                                 'air_velocity': [0.1, 0.3], 'pmv_hook_cooling_setpoint': [0.2, 0.5]})
    assert [p.value_descriptors[0].name for p in simulation.parameters_list] == [
        'clothing_insulation', 'activity_level', 'air_velocity', 'pmv_hook_cooling_setpoint']
    simulation.set_parameters(accis_params_dict={'activity_level_heating_season': (100, 130),
                                                 'activity_level_cooling_season': (100, 130),
                                                 'air_velocity_cooling_season': (0.1, 0.5)})
    # The models are not changed
    assert building.idfstr() == before
    # The parameter of the whole year of an input, or those of its seasons
    with pytest.raises(ValueError, match='The parameter activity_level sets its value in the whole year, and '
                                         'activity_level_heating_season and activity_level_cooling_season that of a '
                                         'season: a study takes the parameter of the whole year or those of the '
                                         'seasons, not both'):
        simulation.set_parameters(accis_params_dict={'activity_level_heating_season': [100, 130],
                                                     'activity_level': [110, 130],
                                                     'activity_level_cooling_season': [100, 130]})
    simulation.set_parameters(accis_params_dict={'activity_level': [110, 130], 'air_velocity_cooling_season': [0.1]})
    # The clothing insulation schedules of the sample model do not give the value of the other season
    with pytest.raises(ValueError, match=r'The parameter clothing_insulation_cooling_season cannot take the value 0.5 '
                                         r'in the model 1 .*is not one that this function writes.*set them in the '
                                         r'model before the study'):
        simulation.set_parameters(accis_params_dict={'clothing_insulation_cooling_season': [0.5, 0.7]})
    with pytest.raises(ValueError, match='The parameter air_velocity cannot take the value -0.1 in the model 1 .*'
                                         'air_velocity must be a number of at least 0'):
        simulation.set_parameters(accis_params_dict={'air_velocity': [-0.1, 0.3]})
    assert building.idfstr() == before
    # With the values of both seasons in the model, those of the clothing insulation are parameters too: each one is
    # tried after the other, as in the model of a simulation
    prepared = _accis_model(tmp_path / 'prepared')
    set_pmv_input_parameters(prepared, clothing_insulation={'heating_season': 1.0, 'cooling_season': 0.5},
                             verbose=False)
    simulation = _simulation([prepared], 'pmv hook setpoints', bypass_add_accis=True)
    simulation.set_parameters(accis_params_dict={'clothing_insulation_heating_season': [0.8, 1.2],
                                                 'clothing_insulation_cooling_season': [0.4, 0.6]})
    # The same with a model that gets them before the simulation object adds the ACCIS and the setpoints to it
    plain = _sample_model(tmp_path / 'plain')
    set_pmv_input_parameters(plain, clothing_insulation={'heating_season': 1.0, 'cooling_season': 0.5},
                             verbose=False)
    simulation = _simulation([plain], 'pmv hook setpoints')
    assert ch.kept_people_inputs(plain) == ['met', 'clo', 'air_speed']
    assert _sensors(plain, 'SET_Clo') == {zone: f'Sch_Clo_{PEOPLE[zone]}' for zone in ZONES}
    simulation.set_parameters(accis_params_dict={'clothing_insulation_cooling_season': [0.4, 0.5, 0.6],
                                                 'clothing_insulation_heating_season': [0.9, 1.0, 1.1],
                                                 'air_velocity': [0.1, 0.3]})
    # In a model that keeps numbers of them, they are not parameters
    numbers = _accis_model(tmp_path / 'numbers')
    simulation = _simulation([numbers], 'pmv hook setpoints', bypass_add_accis=True,
                             setpoints_arguments=dict(PMV_ARGUMENTS))
    with pytest.raises(ValueError, match=r'The parameter clothing_insulation cannot take the value 0.5 in the model '
                                         r'1 .*does not read the clothing insulation from the People objects.*the '
                                         r'parameter of the clothing insulation of the hook is pmv_hook_clo'):
        simulation.set_parameters(accis_params_dict={'clothing_insulation': [0.5, 1.0]})
    simulation.set_parameters(accis_params_dict={'pmv_hook_clo': [0.5, 1.0]})
    # The hook of the ATHB has not the parameters of the clothing insulation of the People objects
    athb = _accis_model(tmp_path / 'athb')
    simulation = _simulation([athb], 'athb setpoints', bypass_add_accis=True,
                             setpoints_arguments={'met': None, 'air_speed': None})
    simulation.set_parameters(accis_params_dict={'activity_level': [110, 130], 'air_velocity_cooling_season': [0.3]})
    for name in ('clothing_insulation', 'clothing_insulation_cooling_season'):
        with pytest.raises(ValueError, match=f'not allowed in parameters_type athb setpoints: .*{name}'):
            simulation.set_parameters(accis_params_dict={name: [0.5, 1.0]})


@needs_idd
def test_check_parameters_takes_the_people_inputs_of_the_models_of_the_set(tmp_path):
    _pythermalcomfort()
    building = _hook_model(tmp_path / 'set', ch.apply_set_setpoints, **SET_SETPOINTS)
    other = _hook_model(tmp_path / 'numbers', ch.apply_set_setpoints, **SET_SETPOINTS, met=1.1)
    before = building.idfstr(), other.idfstr()
    set_setpoints.check_parameters([building], {'activity_level': [110, 130], 'set_cooling_setpoint': (25, 28)})
    # The second model keeps a number of the metabolic rate
    with pytest.raises(ValueError, match=r'The parameter activity_level cannot take the value 110 in the model 2 .*'
                                         r'the parameter of the metabolic rate of the hook is set_met'):
        set_setpoints.check_parameters([building, other], {'activity_level': [110, 130]})
    set_setpoints.check_parameters([building, other], {'air_velocity': (0.1, 0.5)})
    assert (building.idfstr(), other.idfstr()) == before
    # A copy of the model takes the parameters, so the model of each simulation does
    trial = copy.deepcopy(building)
    param_apmv.change_activity_level_all_zones(trial, 130)
    assert _sensors(trial, 'SET_Act') == {zone: f'Sch_Act_{PEOPLE[zone]}' for zone in ZONES}
    assert not any(key.startswith('Sch_Act_') for key in _sensors(building, 'SET_Act').values())


# EnergyPlus ---------------------------------------------------------------------------------------------------------

@needs_energyplus
def test_a_parametric_simulation_of_the_activity_level_of_the_cooling_season_in_energyplus(tmp_path, monkeypatch):
    """A parametric simulation of two rows of the activity level of the cooling season, with the setpoints of the PMV
    of a hook that reads its occupants from the People objects (15 July of the sample model in Seville).

    The first row has the activity level of the model (110.7 W/person): its results are, digit by digit, those of the
    model of the simulation without the parameter. The second one, 140 W/person, has lower cooling setpoints in every
    hour: its hook reads the new schedules of the People objects.

    Measured on 2026-12-10 (EnergyPlus 25.1, pythermalcomfort 4.8.1; the setpoints of the PMV of -0.5 and 0.5, and
    the clothing insulation and the air velocity of the model, 0.5 clo and 0.137 m/s): with 110.7 W/person (1.06 met),
    the cooling setpoints of the two zones were 27.1 to 27.7 °C, and the electricity for cooling 140.9 MJ; with
    140 W/person (1.34 met), 26.1 to 27.0 °C (0.55 to 1.07 K lower in every hour), and 154.0 MJ.
    """
    _pythermalcomfort()
    from accim.sim.accis import load_idf
    from accim.sim.energyplus_api import run_simulations

    monkeypatch.chdir(tmp_path)
    building = _sample_model(tmp_path / 'model', days=1)
    simulation = _simulation([building], 'pmv hook setpoints')
    values = [110.7, 140.0]
    results = _run(simulation, {'activity_level_cooling_season': values}, tmp_path / 'results')
    assert results['activity_level_cooling_season'].tolist() == values
    assert results[METERS].notna().all().all()
    setpoints = []
    for value, folder in zip(values, results['output_dir']):
        # The model of each row: the schedules of its People objects, with the value of the row from 1 May to 30
        # September, and the sensors of its hook, which read them
        model = load_idf(Path(folder) / 'in.idf')
        for zone in ZONES:
            assert [_value(model, f'Sch_Act_{PEOPLE[zone]}', day) for day in (120, 121, 273, 274)] == [
                110.7, value, value, 110.7]
        assert _sensors(model, 'SET_Act') == {zone: f'Sch_Act_{PEOPLE[zone]}' for zone in ZONES}
        outputs = pd.read_csv(Path(folder) / 'eplusout.csv')
        setpoints.append({zone: _column(outputs, f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [')
                          for zone in ZONES})
        for zone in ZONES:
            assert _column(outputs, f'EMS:HookPMVsaturated_{zone} [').sum() == 0
    for zone in ZONES:
        assert (setpoints[1][zone] < setpoints[0][zone] - 0.3).all()
    assert results['Cooling:Electricity'][1] > 1.05 * results['Cooling:Electricity'][0]
    # The model of the simulation, without the parameter, with the hook that it keeps
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        copy.deepcopy(simulation.buildings[0]).saveas(str(tmp_path / 'base.idf'))
    [result] = run_simulations([(tmp_path / 'base.idf', EPW, {
        'output_directory': tmp_path / 'base', 'output_prefix': 'eplus', 'output_suffix': 'L', 'kept_hook': True})],
        processes=1)
    assert result.success, result.error
    # Its results are those of the first row (the ESO files number their variables in another order, with the two
    # schedules more of the row, so the values of the CSV files are compared, digit by digit)
    base = pd.read_csv(tmp_path / 'base' / 'eplusout.csv')
    first, second = (pd.read_csv(Path(folder) / 'eplusout.csv') for folder in results['output_dir'])
    assert sorted(first.columns) == sorted(base.columns) == sorted(second.columns)
    columns = sorted(base.columns)
    pd.testing.assert_frame_equal(first[columns], base[columns], check_exact=True)
    assert not second[columns].equals(base[columns])


# The processes of an optimisation -----------------------------------------------------------------------------------

#: A process that has read no model: it loads the model of an evaluator as the processes of platypus do (pickled),
#: makes eppy read its IDD as accim does there, and writes a parameter of the People objects
OTHER_PROCESS = '''
import json
import pickle
import sys

from accim.parametric_and_optimisation import params_dicts
from accim.parametric_and_optimisation.patches import _ensure_idd_of_model

data = open(sys.argv[1], 'rb').read()
building, iddname = pickle.loads(data)
state = {'idd before': type(building).idd_info is not None}
try:
    params_dicts.all_params['air_velocity_cooling_season'](building, 0.4)
    state['without the IDD'] = 'written'
except Exception as error:
    state['without the IDD'] = f'{type(error).__name__}: {error}'
# The model again, as it came
building, iddname = pickle.loads(data)
_ensure_idd_of_model(building, iddname)
state['idd after'] = type(building).idd_info is not None
params_dicts.all_params['air_velocity_cooling_season'](building, 0.4)
# Nothing to do the second time
idd = type(building).idd_info
_ensure_idd_of_model(building, iddname)
state['read once'] = type(building).idd_info is idd
open(sys.argv[2], 'w', encoding='utf-8', newline='').write(building.idfstr())
print(json.dumps(state))
'''


@needs_idd
def test_the_modifiers_of_the_people_objects_in_a_process_that_has_read_no_model(tmp_path):
    _pythermalcomfort()
    from accim.parametric_and_optimisation.patches import GlobalAllCapsDict, _ensure_idd_of_model

    building = _hook_model(tmp_path / 'model')
    iddname = type(building).iddname
    assert iddname is not None and building.idd_info is not None
    # In this process, which has read the model, there is nothing to do: neither with the model of an epJSON file (a
    # dictionary), nor without the path of the IDD
    before = type(building).idd_info
    for model, path in ((building, iddname), ({}, iddname), (building, None)):
        _ensure_idd_of_model(model, path)
    assert type(building).idd_info is before
    # The model as run_optimisation gives it to the processes of platypus
    building.idfobjects = GlobalAllCapsDict(building.idfobjects)
    (tmp_path / 'model.pickle').write_bytes(pickle.dumps((building, iddname)))
    (tmp_path / 'other_process.py').write_text(OTHER_PROCESS, encoding='utf-8')
    environment = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [str(REPO)] + [path for path in os.environ.get('PYTHONPATH', '').split(os.pathsep) if path]))

    run = subprocess.run([sys.executable, 'other_process.py', 'model.pickle', 'written.idf'], cwd=tmp_path,
                         env=environment, capture_output=True, text=True, encoding='utf-8', errors='replace')

    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-4000:]
    state = json.loads(run.stdout.strip().split('\n')[-1])
    # eppy had no IDD there, and could not add the schedules to the model (a TypeError of eppy 0.5.69 and 0.6.7);
    # with the IDD, which it reads once, it writes them
    assert state.pop('without the IDD') != 'written'
    assert state == {'idd before': False, 'idd after': True, 'read once': True}
    # The model written there is that of this process with the same parameter, character by character
    param_apmv.change_air_velocity_cooling_season_all_zones(building, 0.4)
    assert (tmp_path / 'written.idf').read_bytes().decode('utf-8') == building.idfstr()
    for zone in ZONES:
        assert [_value(building, f'Sch_Vel_{PEOPLE[zone]}', day) for day in (121, 273)] == [0.4, 0.4]


@needs_energyplus
def test_an_optimisation_of_the_air_velocity_of_the_cooling_season_in_two_processes(tmp_path, monkeypatch):
    """An optimisation of comfort standard 24 with the fallback of the EMS (EnergyPlus alone runs its models), whose
    parameters are the offset of the setpoints of the SET and the air velocity of the People objects in the cooling
    season, with two processes: 15 July of the sample model in Seville.

    Until 2026-12-12, every evaluation of such a study failed (``TypeError: 'NoneType' object is not subscriptable``):
    the modifier of the air velocity adds the schedules of the People objects to the model, and eppy had no IDD in the
    processes of platypus. The results of an evaluation are, digit by digit, those of a parametric simulation of its
    values, whose process reads its model from a file.
    """
    _pythermalcomfort()
    from accim.parametric_and_optimisation.main import OptimisationSimulation

    monkeypatch.chdir(tmp_path)
    arguments = {'comfort_mode': 2, 'set_offset': 2, 'ems_fallback': True}
    ranges = {'set_offset': (1.0, 4.0), 'air_velocity_cooling_season': (0.1, 0.8)}
    readers = pd.DataFrame({'key_name': METERS, 'frequency': ['Hourly'] * 2})
    optimisation = _simulation([_sample_model(tmp_path / 'model', days=1)], 'sun2026 setpoints',
                               cls=OptimisationSimulation, setpoints_arguments=dict(arguments))
    optimisation.set_output_meters_to_idf(output_meters=METERS, validate=False)
    optimisation.set_output_readers(df_output_meter=readers)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        optimisation.set_parameters(accis_params_dict=dict(ranges))
    optimisation.set_problem(minimize_outputs=[True, True])

    results = optimisation.run_optimisation(out_dir=str(tmp_path / 'optimisation'), algorithm='NSGAII',
                                            evaluations=4, population_size=4, processes=2, keep_sim_files='none')

    assert len(results) == 4
    for name, (low, high) in ranges.items():
        assert results[name].between(low, high).all() and results[name].nunique() == 4
    assert results[METERS].notna().all().all() and (results['Cooling:Electricity'] > 0).all()
    assert results['Cooling:Electricity'].nunique() == 4
    # The evaluation with the widest band of the setpoints, in a parametric simulation of one row
    row = results.loc[results['set_offset'].idxmax()]
    parametric = _simulation([_sample_model(tmp_path / 'other', days=1)], 'sun2026 setpoints',
                             setpoints_arguments=dict(arguments))
    parametric.set_output_meters_to_idf(output_meters=METERS, validate=False)
    parametric.set_output_readers(df_output_meter=readers)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        parametric.set_parameters(accis_params_dict=dict(ranges))
    parametric.set_problem()
    plan = pd.DataFrame({name: [float(row[name])] for name in ranges})
    one = parametric.run_parametric_simulation(out_dir=str(tmp_path / 'parametric'), df=plan, processes=1,
                                               keep_dirs=True, keep_input=True)
    assert len(one) == 1 and [float(one[name][0]) for name in ranges] == [float(row[name]) for name in ranges]
    assert [float(one[meter][0]) for meter in METERS] == [float(row[meter]) for meter in METERS]
    # Its model has the air velocity of the evaluation in the cooling season of the ACCIS, and that of the model out
    # of it
    from accim.sim.accis import load_idf

    model = load_idf(Path(one['output_dir'][0]) / 'in.idf')
    for zone in ZONES:
        values = [_value(model, f'Sch_Vel_{PEOPLE[zone]}', day) for day in (120, 121, 273, 274)]
        assert values[1] == values[2] == float(row['air_velocity_cooling_season']) and values[0] == values[3]
        assert values[0] != values[1]
