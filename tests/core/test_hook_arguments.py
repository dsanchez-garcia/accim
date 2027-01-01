"""Tests for the arguments of the hooks of the setpoints that the models keep (since accim 1.2.0:
:mod:`accim.sim.ems.hook_arguments`, and ``hook_from_model``, ``hook_from_file``, ``modify_set_setpoints``,
``modify_athb_setpoints`` and ``modify_pmv_hook_setpoints`` of :mod:`accim.sim.comfort_hooks`): those of the SET and of
comfort standard 24, and those of the ATHB and of the PMV; and for the simulations with the hook that a model keeps
(:func:`accim.sim.energyplus_api.run_kept_hook_simulation`), with which the parametric module simulates the models of
its parameters types 'set setpoints' and 'sun2026 setpoints'
(``tests/parametric_and_optimisation/test_set_setpoints_parameters.py``), and 'athb setpoints' and 'pmv hook
setpoints' (``tests/parametric_and_optimisation/test_hook_setpoints_parameters.py``).

The model keeps the arguments as the lines of an EMS program that nothing runs, ``HookArguments``; the last tests
simulate the sample model with EnergyPlus 25.1.
"""
import json
import os
import shutil
import subprocess
import warnings
from pathlib import Path

import pandas as pd
import pytest

from accim.sim import comfort_hooks as ch
from accim.sim.ems import hook_arguments as ha

from ._optional import pythermalcomfort_models
from .test_comfort_hooks import EPW, ZONES, _model, needs_energyplus, needs_idd

#: The attributes of a hook of the SET that the hook made again from its model has too
COMMON = ('zones', 'set_cooling_setpoint', 'set_heating_setpoint', 'met', 'clo', 'air_speed', 'air_speed_heating',
          'position', 'tolerance_k', 'max_iterations', 'temperature_range', 'method', 'tr_mode', 'clothing_sources',
          'keys', 'people', 'table')
SUN2026 = COMMON + ('comfort_mode', 'category', 'tsv_limit', 'set_offset', 'band', 'heating_minimums')
#: Those of the hook of the PMV (a hook of the SET by bisection, with its setpoints of the PMV), and of that of the ATHB
PMV_HOOK = COMMON + ('pmv_cooling_setpoint', 'pmv_heating_setpoint', 'relative_air_speed')
ATHB = ('zones', 'athb_cooling_setpoint', 'athb_heating_setpoint', 'met', 'air_speed', 'clo', 'tolerance_k',
        'max_iterations', 'temperature_range', 'people')
SET_ARGUMENTS = dict(set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1)


def _same(hook, other, names):
    assert type(hook) is type(other)
    for name in names:
        assert getattr(hook, name) == getattr(other, name), name


def _new_model(tmp_path, name, **arguments):
    (tmp_path / name).mkdir()
    return _model(tmp_path / name, **arguments)


# The program of the arguments ---------------------------------------------------------------------------------------

def test_the_lines_of_the_kept_arguments():
    # One line for each argument that is not None, with the numbers as accim writes those of the EMS programs (the
    # shortest digits that give the same float)
    assert ha.program_lines({'kind': 1, 'set_cooling_setpoint': 27, 'met': 1.1, 'clo': None, 'tolerance_k': 0.05,
                             'ems_fallback': True, 'limit': 3.1 / 0.11}) == [
        'set HookArg_kind = 1', 'set HookArg_set_cooling_setpoint = 27', 'set HookArg_met = 1.1',
        'set HookArg_tolerance_k = 0.05', 'set HookArg_ems_fallback = 1', f'set HookArg_limit = {3.1 / 0.11!r}']
    assert ha.program_lines({'met': None}) == []
    for name in ('a b', 'a-b', ''):
        with pytest.raises(ValueError, match='is not a valid name for an argument that a model keeps'):
            ha.program_lines({name: 1})
    for value in ('light', float('nan'), float('inf'), [1.1]):
        with pytest.raises(ValueError, match='The arguments that a model keeps are finite numbers'):
            ha.program_lines({'met': value})


def test_the_kept_arguments_of_the_text_of_a_file(tmp_path):
    # Read without eppy, whatever the EnergyPlus version of the model is; the comments are not arguments
    path = tmp_path / 'model.idf'
    path.write_text('\n'.join([
        'Version,25.1;',
        '',
        'EnergyManagementSystem:Program,',
        '    Other,                   !- Name',
        '    set HookArg_met = 9;     !- Program Line 1',
        '',
        '!- EnergyManagementSystem:Program, HookArguments, set HookArg_met = 8;',
        'ENERGYMANAGEMENTSYSTEM:PROGRAM,',
        '    HookArguments,           !- Name',
        '    set HookArg_kind = 1,    !- Program Line 1 (set HookArg_clo = 7,)',
        '    set HookArg_set_cooling_setpoint = 27.5,    !- Program Line 2',
        '    set NotAnArgument = 3,   !- Program Line 3',
        '    set HookArg_met = 1.1;   !- Program Line 4',
        '']), encoding='utf-8')
    assert ha.hook_arguments_of_file(path) == {'kind': 1, 'set_cooling_setpoint': 27.5, 'met': 1.1}
    # None without the program (a program with another name is not it), or without the file
    path.write_text('Version,25.1;\n\nEnergyManagementSystem:Program,\n    HookArgumentsOfOther,\n'
                    '    set HookArg_met = 1.1;\n', encoding='utf-8')
    assert ha.hook_arguments_of_file(path) is None
    assert ha.hook_arguments_of_file(tmp_path / 'missing.idf') is None
    assert ch.hook_from_file(path) is None and ch.hook_from_file(tmp_path / 'missing.idf') is None


@needs_idd
def test_nothing_runs_the_program_of_the_kept_arguments(tmp_path):
    pythermalcomfort_models()
    idf = _model(tmp_path)
    global_variables = len(idf.idfobjects['EnergyManagementSystem:GlobalVariable'])
    ch.apply_set_setpoints(idf, **SET_ARGUMENTS)
    program = idf.getobject('EnergyManagementSystem:Program', ha.PROGRAM)
    assert [str(line) for line in program.fieldvalues[2:]] == ha.program_lines(ha.hook_arguments(idf))
    # No program calling manager and no program runs it, and its variables are not global: EnergyPlus never sets them
    for manager in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']:
        assert ha.PROGRAM.upper() not in [str(value).upper() for value in manager.fieldvalues[2:]]
    for other in idf.idfobjects['EnergyManagementSystem:Program']:
        assert not any(str(line).strip().upper() == f'RUN {ha.PROGRAM.upper()}' for line in other.fieldvalues[2:])
    declared = {str(name).upper() for variables in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                for name in variables.fieldvalues[1:]}
    assert not any(name.startswith(ha.PREFIX.upper()) for name in declared)
    # The global variables of the hook (two objects for each zone, and HookMissing, that of the program that tells that
    # the hook is missing), as before the models kept the arguments
    assert len(idf.idfobjects['EnergyManagementSystem:GlobalVariable']) == global_variables + 2 * len(ZONES) + 1
    assert 'HOOKMISSING' in declared
    # The arguments are kept in place of those that the model keeps: the program is written again
    ha.set_hook_arguments(idf, {'kind': 1, 'met': 1.3, 'clo': None})
    assert ha.hook_arguments(idf) == {'kind': 1, 'met': 1.3}
    assert len([p for p in idf.idfobjects['EnergyManagementSystem:Program'] if p.Name == ha.PROGRAM]) == 1
    with pytest.raises(ValueError, match='There are no arguments to keep in the model'):
        ha.set_hook_arguments(idf, {'met': None})
    assert ha.hook_arguments(idf) == {'kind': 1, 'met': 1.3}


# The hooks made again from their models -------------------------------------------------------------------------------

@needs_idd
def test_the_models_keep_the_arguments_of_the_hook_of_the_set(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'table')
    assert ha.hook_arguments(idf) is None and ch.hook_from_model(idf) is None
    hook = ch.apply_set_setpoints(idf, **SET_ARGUMENTS)
    kept = ha.hook_arguments(idf)
    # The arguments that are None are not kept (air_speed_heating, and the posture, which is that of the metabolic rate)
    assert kept == {'kind': 1, 'set_cooling_setpoint': 27, 'set_heating_setpoint': 21, 'met': 1.1, 'clo': 0.5,
                    'air_speed': 0.1, 'tolerance_k': 0.1, 'max_iterations': 20, 'temperature_low': 10,
                    'temperature_high': 40, 'method': 1, 'tr_mode': 1}
    assert kept == {name: value for name, value in hook.kept_arguments().items() if value is not None}
    again = ch.hook_from_model(idf)
    _same(hook, again, COMMON)
    assert again is not hook and again.position == 'sitting' and again.keys == {
        'Block1_Zone1': 'Block1:Zone1', 'Block1_Zone2': 'Block1:Zone2'}
    _same(hook, ch.SetSetpointHook.from_model(idf), COMMON)
    # From the file of the model, as the processes of the simulations make it
    idf.save()
    assert ha.hook_arguments_of_file(tmp_path / 'table' / 'model.idf') == kept
    _same(hook, ch.hook_from_file(tmp_path / 'table' / 'model.idf'), COMMON)
    # The hook of the model is not that of comfort standard 24
    with pytest.raises(ValueError, match='are those of SetSetpointHook, not those of Sun2026SetpointHook'):
        ch.Sun2026SetpointHook.from_model(idf)
    # By bisection, with the inputs of the People objects (which are not kept: the model has their schedules) and the
    # other arguments
    idf = _new_model(tmp_path, 'bisection')
    hook = ch.apply_set_setpoints(idf, set_cooling_setpoint=27.5, set_heating_setpoint=20.5, method='bisection',
                                  tr_mode='zone', air_speed_heating=0.1, temperature_range=(12, 35), tolerance_k=0.05,
                                  max_iterations=25, position='standing')
    assert ha.hook_arguments(idf) == {
        'kind': 1, 'set_cooling_setpoint': 27.5, 'set_heating_setpoint': 20.5, 'air_speed_heating': 0.1,
        'position': 2, 'tolerance_k': 0.05, 'max_iterations': 25, 'temperature_low': 12, 'temperature_high': 35,
        'method': 2, 'tr_mode': 2}
    again = ch.hook_from_model(idf)
    _same(hook, again, COMMON)
    assert (again.met, again.clo, again.air_speed) == (None, None, None) and sorted(again.people) == ZONES
    assert isinstance(again.max_iterations, int)


@needs_idd
def test_the_models_keep_the_arguments_of_comfort_standard_24(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'hook')
    hook = ch.apply_sun2026_setpoints(idf)
    assert ha.hook_arguments(idf) == {'kind': 2, 'tolerance_k': 0.05, 'max_iterations': 20, 'temperature_low': 10,
                                      'temperature_high': 40, 'tr_mode': 2, 'comfort_mode': 1, 'category': 80,
                                      'tsv_limit': 0.5}
    again = ch.hook_from_model(idf)
    _same(hook, again, SUN2026)
    _same(hook, ch.Sun2026SetpointHook.from_model(idf), SUN2026)
    # The minimum heating setpoints of the zones are read from the model when the hook is made
    from accim.sim.accis import modify_accis

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(idf, zone_arguments={'Block1:Zone1': {'heating_setpoint_minimum': 18.0}})
    assert ch.hook_from_model(idf).heating_minimums == {'Block1_Zone1': 18.0, 'Block1_Zone2': None} != (
        hook.heating_minimums)
    # With the fallback of the EMS, its arguments too
    idf = _new_model(tmp_path, 'fallback')
    hook = ch.apply_sun2026_setpoints(idf, comfort_mode=2, set_offset=2.5, ems_fallback=True, ems_slope=1.2)
    kept = ha.hook_arguments(idf)
    assert {name: kept.get(name) for name in ('kind', 'comfort_mode', 'set_offset', 'tsv_limit', 'ems_fallback',
                                              'ems_relaxation', 'ems_slope')} == {
        'kind': 2, 'comfort_mode': 2, 'set_offset': 2.5, 'tsv_limit': 0.5, 'ems_fallback': 1, 'ems_relaxation': 0.5,
        'ems_slope': 1.2}
    _same(hook, ch.hook_from_model(idf), SUN2026)
    idf.save()
    _same(hook, ch.hook_from_file(tmp_path / 'fallback' / 'model.idf'), SUN2026)


@needs_idd
def test_the_models_keep_the_arguments_of_the_hook_of_the_athb(tmp_path):
    # Until 2026-12-09 the models of the hooks of the ATHB and of the PMV kept no arguments, and this module had a
    # test of that (test_the_models_of_the_other_hooks_keep_no_arguments); they keep them as those of the SET do
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'numbers')
    hook = ch.apply_athb_setpoints(idf)
    kept = ha.hook_arguments(idf)
    # The clothing insulation of the behavioural adaptation ('adaptive') is not kept: the model keeps one that is given
    assert kept == {'kind': 3, 'athb_cooling_setpoint': 0.5, 'athb_heating_setpoint': -0.5, 'met': 1.1,
                    'air_speed': 0.1, 'tolerance_k': 0.1, 'max_iterations': 20, 'temperature_low': 10,
                    'temperature_high': 30}
    assert kept == {name: value for name, value in hook.kept_arguments().items() if value is not None}
    again = ch.hook_from_model(idf)
    _same(hook, again, ATHB)
    assert again is not hook and again.clo == 'adaptive' and again.people == {} and sorted(again.zones) == ZONES
    _same(hook, ch.AthbSetpointHook.from_model(idf), ATHB)
    # From the file of the model, as the processes of the simulations make it
    idf.save()
    assert ha.hook_arguments_of_file(tmp_path / 'numbers' / 'model.idf') == kept
    _same(hook, ch.hook_from_file(tmp_path / 'numbers' / 'model.idf'), ATHB)
    # The hook of the model is not one of the SET, nor that of the PMV
    for other in (ch.SetSetpointHook, ch.Sun2026SetpointHook, ch.PmvSetpointHook):
        with pytest.raises(ValueError, match=f'are those of AthbSetpointHook, not those of {other.__name__}'):
            other.from_model(idf)
    # With the inputs of the People objects (which are not kept: the model has their schedules), a clothing insulation
    # and the other arguments
    idf = _new_model(tmp_path, 'people')
    hook = ch.apply_athb_setpoints(idf, athb_cooling_setpoint=0.7, athb_heating_setpoint=-0.2, met=None,
                                   air_speed=None, clo=0.7, tolerance_k=0.05, max_iterations=25,
                                   temperature_range=(12, 32))
    assert ha.hook_arguments(idf) == {
        'kind': 3, 'athb_cooling_setpoint': 0.7, 'athb_heating_setpoint': -0.2, 'clo': 0.7, 'tolerance_k': 0.05,
        'max_iterations': 25, 'temperature_low': 12, 'temperature_high': 32}
    again = ch.hook_from_model(idf)
    _same(hook, again, ATHB)
    assert (again.met, again.air_speed, again.clo) == (None, None, 0.7) and sorted(again.people) == ZONES
    assert isinstance(again.max_iterations, int)


@needs_idd
def test_the_models_keep_the_arguments_of_the_hook_of_the_pmv(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'people')
    hook = ch.apply_pmv_hook_setpoints(idf)
    kept = ha.hook_arguments(idf)
    # Without the arguments that this hook has not (air_speed_heating, the posture and the method), and with
    # relative_air_speed as 1 or 0; the inputs of the People objects are not kept
    assert kept == {'kind': 4, 'pmv_cooling_setpoint': 0.5, 'pmv_heating_setpoint': -0.5, 'tolerance_k': 0.05,
                    'max_iterations': 20, 'temperature_low': 10, 'temperature_high': 30, 'tr_mode': 2,
                    'relative_air_speed': 1}
    assert kept == {name: value for name, value in hook.kept_arguments().items() if value is not None}
    again = ch.hook_from_model(idf)
    _same(hook, again, PMV_HOOK)
    assert again is not hook and sorted(again.people) == ZONES and again.keys == {
        'Block1_Zone1': 'Block1:Zone1', 'Block1_Zone2': 'Block1:Zone2'}
    # The class of the hooks of the SET makes the hook of the kind that the model keeps
    _same(hook, ch.PmvSetpointHook.from_model(idf), PMV_HOOK)
    _same(hook, ch.SetSetpointHook.from_model(idf), PMV_HOOK)
    idf.save()
    assert ha.hook_arguments_of_file(tmp_path / 'people' / 'model.idf') == kept
    _same(hook, ch.hook_from_file(tmp_path / 'people' / 'model.idf'), PMV_HOOK)
    for other in (ch.Sun2026SetpointHook, ch.AthbSetpointHook):
        with pytest.raises(ValueError, match=f'are those of PmvSetpointHook, not those of {other.__name__}'):
            other.from_model(idf)
    # With numbers of the occupants and the other arguments
    idf = _new_model(tmp_path, 'numbers')
    hook = ch.apply_pmv_hook_setpoints(idf, pmv_cooling_setpoint=0.2, pmv_heating_setpoint=-0.7, met=1.2, clo=0.6,
                                       air_speed=0.15, tr_mode='equal_air', tolerance_k=0.1, max_iterations=25,
                                       temperature_range=(15, 28), relative_air_speed=False)
    assert ha.hook_arguments(idf) == {
        'kind': 4, 'pmv_cooling_setpoint': 0.2, 'pmv_heating_setpoint': -0.7, 'met': 1.2, 'clo': 0.6,
        'air_speed': 0.15, 'tolerance_k': 0.1, 'max_iterations': 25, 'temperature_low': 15, 'temperature_high': 28,
        'tr_mode': 1, 'relative_air_speed': 0}
    again = ch.hook_from_model(idf)
    _same(hook, again, PMV_HOOK)
    assert again.relative_air_speed is False and again.people == {} and isinstance(again.max_iterations, int)
    # A relative_air_speed that is not 1 or 0 is not that of a hook
    ha.set_hook_arguments(idf, {**ha.hook_arguments(idf), 'relative_air_speed': 2})
    with pytest.raises(ValueError, match=r'The relative_air_speed that the model keeps is 2, not 1 \(True\) or 0'):
        ch.hook_from_model(idf)


@needs_idd
@pytest.mark.parametrize('apply', [ch.apply_athb_setpoints, ch.apply_pmv_hook_setpoints, ch.apply_sun2026_setpoints])
def test_the_models_that_keep_no_arguments_of_their_hook(tmp_path, apply):
    # The models prepared for a hook before they kept its arguments: here, without the program of the arguments
    pythermalcomfort_models()
    idf = _model(tmp_path)
    apply(idf)
    idf.removeidfobject(idf.getobject('EnergyManagementSystem:Program', ha.PROGRAM))
    assert ha.hook_arguments(idf) is None and ch.hook_from_model(idf) is None
    idf.save()
    assert ch.hook_from_file(tmp_path / 'model.idf') is None
    for kind in (ch.SetSetpointHook, ch.AthbSetpointHook, ch.PmvSetpointHook):
        with pytest.raises(ValueError, match='The model keeps no arguments of a hook'):
            kind.from_model(idf)
    for modify, of in ((ch.modify_set_setpoints, 'the SET'), (ch.modify_athb_setpoints, 'the ATHB'),
                       (ch.modify_pmv_hook_setpoints, 'the PMV of the hook')):
        with pytest.raises(ValueError, match=f'The model keeps no arguments of the setpoints of {of}'):
            modify(idf, tolerance_k=0.1)


@needs_idd
def test_the_kind_of_the_kept_arguments_is_that_of_a_hook(tmp_path):
    pythermalcomfort_models()
    assert {kind: hook.__name__ for kind, hook in ch._KEPT_HOOKS.items()} == {
        1: 'SetSetpointHook', 2: 'Sun2026SetpointHook', 3: 'AthbSetpointHook', 4: 'PmvSetpointHook'}
    assert all(hook.kept_kind == kind for kind, hook in ch._KEPT_HOOKS.items())
    idf = _model(tmp_path)
    ch.apply_athb_setpoints(idf)
    ha.set_hook_arguments(idf, {**ha.hook_arguments(idf), 'kind': 9})
    with pytest.raises(ValueError, match='are kind 9, not those of SetSetpointHook'):
        ch.hook_from_model(idf)
    with pytest.raises(ValueError, match='are kind 9, not those of AthbSetpointHook'):
        ch.AthbSetpointHook.from_model(idf)
    # A model of the ATHB without the zones of its hook (its sensors)
    ha.set_hook_arguments(idf, {**ha.hook_arguments(idf), 'kind': 3})
    for sensor in [s for s in idf.idfobjects['EnergyManagementSystem:Sensor'] if str(s.Name).startswith('ATHB_RH_')]:
        idf.removeidfobject(sensor)
    with pytest.raises(ValueError, match=r'has not the zones of the hook whose arguments it keeps \(the programs '
                                         r'SetInputData_<zone> of the ACCIS and the sensors ATHB_RH_<zone> of '
                                         r'apply_athb_setpoints\)'):
        ch.hook_from_model(idf)

    # A hook of another class whose arguments the models do not keep (the hooks of accim all have a kind)
    class Other(ch.SetSetpointHook):
        kept_kind = None

    with pytest.raises(ValueError, match='The models do not keep the arguments of Other'):
        Other(ZONES, met=1.1, clo=0.5, air_speed=0.1, set_cooling_setpoint=27, set_heating_setpoint=21,
              method='bisection').kept_arguments()


# modify_set_setpoints -----------------------------------------------------------------------------------------------

@needs_idd
def test_modify_set_setpoints_changes_the_kept_arguments(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'table')
    hook = ch.apply_set_setpoints(idf, **SET_ARGUMENTS)
    objects = {kind: len(items) for kind, items in idf.idfobjects.items() if items}
    assert ch.modify_set_setpoints(idf, set_cooling_setpoint=28.5, met=1.3, air_speed_heating=0.1,
                                   position='standing', temperature_range=(12, 38)) is None
    changed = ch.hook_from_model(idf)
    assert (changed.set_cooling_setpoint, changed.met, changed.air_speed_heating, changed.position,
            changed.temperature_range) == (28.5, 1.3, 0.1, 'standing', (12, 38))
    # The other arguments, and the objects of the model, do not change; nor does the hook made before
    assert (changed.set_heating_setpoint, changed.clo, changed.air_speed, changed.method) == (21, 0.5, 0.1, 'table')
    assert {kind: len(items) for kind, items in idf.idfobjects.items() if items} == objects
    assert (hook.set_cooling_setpoint, hook.met) == (27, 1.1)
    # None: no air speed of the heating setpoint, the posture of the metabolic rate and the default range
    ch.modify_set_setpoints(idf, position=None, air_speed_heating=None, temperature_range=None)
    changed = ch.hook_from_model(idf)
    assert (changed.position, changed.air_speed_heating, changed.temperature_range) == (
        'standing', None, ch.SET_TEMPERATURE_RANGE)
    ch.modify_set_setpoints(idf, met=1.1)
    assert ch.hook_from_model(idf).position == 'sitting'
    # What it cannot change, and the arguments that are not valid: nothing changes then
    for arguments, message in (
            ({'method': 'bisection'}, 'cannot change method'),
            ({'tr_mode': 'zone'}, 'cannot change tr_mode'),
            ({'tsv_limit': 0.7}, 'cannot change tsv_limit'),
            # Since 2026-12-10 the models of apply_set_setpoints can have the fallback of the EMS; this one has not
            ({'ems_slope': 2}, 'ems_slope is an argument of the fallback of the EMS, which this model has not'),
            ({'ems_fallback': True}, 'cannot change ems_fallback'),
            ({'met': None}, 'whether the hook reads it from the People objects cannot be changed'),
            ({'set_heating_setpoint': 30}, 'must be lower'),
            ({'set_cooling_setpoint': 28, 'set_heating_setpoint': 28}, 'must be lower'),
            ({'position': 'lying'}, "position must be 'standing', 'sitting' or None"),
            ({'temperature_range': (30, 20)}, 'temperature_range'),
            ({'temperature_range': 25}, 'temperature_range must be'),
            ({'max_iterations': 0}, 'max_iterations'),
            ({'clo': 'light'}, 'clo')):
        before = ha.hook_arguments(idf)
        with pytest.raises(ValueError, match=message):
            ch.modify_set_setpoints(idf, **arguments)
        assert ha.hook_arguments(idf) == before, arguments
    # Without the check of the setpoints, which can cross each other while they are changed one at a time (as the
    # parameters of a parametric simulation are): the hook raises it when it is made
    ch.modify_set_setpoints(idf, check=False, set_heating_setpoint=30)
    with pytest.raises(ValueError, match='must be lower'):
        ch.hook_from_model(idf)
    ch.modify_set_setpoints(idf, check=False, set_cooling_setpoint=32)
    changed = ch.hook_from_model(idf)
    assert (changed.set_heating_setpoint, changed.set_cooling_setpoint) == (30, 32)
    # The other checks are always made
    with pytest.raises(ValueError, match='max_iterations'):
        ch.modify_set_setpoints(idf, check=False, max_iterations=0)
    # The inputs that the hook reads from the People objects stay so
    idf = _new_model(tmp_path, 'bisection')
    ch.apply_set_setpoints(idf, set_cooling_setpoint=27, set_heating_setpoint=21, method='bisection')
    with pytest.raises(ValueError, match='This model reads it from the schedules of its People objects'):
        ch.modify_set_setpoints(idf, met=1.2)
    ch.modify_set_setpoints(idf, set_heating_setpoint=20)
    assert ch.hook_from_model(idf).set_heating_setpoint == 20


@needs_idd
def test_modify_set_setpoints_takes_the_midpoint_and_the_band_of_the_setpoints(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'model')
    ch.apply_set_setpoints(idf, **SET_ARGUMENTS)
    kept = ha.hook_arguments(idf)
    assert 'set_midpoint' not in kept and 'set_band' not in kept
    # One of them: the other one is that of the setpoints of the model (21 and 27 °C of the SET: 24 °C and 6 K)
    ch.modify_set_setpoints(idf, set_band=4)
    kept = ha.hook_arguments(idf)
    assert (kept['set_heating_setpoint'], kept['set_cooling_setpoint'], kept['set_midpoint'], kept['set_band']) == (
        22, 26, 24, 4)
    ch.modify_set_setpoints(idf, set_midpoint=25.5)
    hook = ch.hook_from_model(idf)
    assert (hook.set_heating_setpoint, hook.set_cooling_setpoint) == (23.5, 27.5)
    # The setpoints are the midpoint minus and plus half the band, with the numbers given, in whichever order both
    # are changed (the model keeps them): numbers whose sums are not exact
    midpoint, band = 24.3, 5.7
    orders = []
    for number, order in enumerate((('set_midpoint', 'set_band'), ('set_band', 'set_midpoint'))):
        other = _new_model(tmp_path, f'order{number}')
        ch.apply_set_setpoints(other, set_cooling_setpoint=27.1, set_heating_setpoint=20.9, met=1.1, clo=0.5,
                               air_speed=0.1)
        for name in order:
            ch.modify_set_setpoints(other, check=False, **{name: {'set_midpoint': midpoint, 'set_band': band}[name]})
        orders.append(ha.hook_arguments(other))
    together = _new_model(tmp_path, 'together')
    ch.apply_set_setpoints(together, set_cooling_setpoint=27.1, set_heating_setpoint=20.9, met=1.1, clo=0.5,
                           air_speed=0.1)
    ch.modify_set_setpoints(together, set_midpoint=midpoint, set_band=band)
    assert orders[0] == orders[1] == ha.hook_arguments(together)
    assert (orders[0]['set_heating_setpoint'], orders[0]['set_cooling_setpoint']) == (midpoint - band / 2,
                                                                                    midpoint + band / 2)
    # The hook is that of a model prepared with those setpoints
    prepared = _new_model(tmp_path, 'prepared')
    ch.apply_set_setpoints(prepared, set_cooling_setpoint=midpoint + band / 2,
                           set_heating_setpoint=midpoint - band / 2, met=1.1, clo=0.5, air_speed=0.1)
    _same(ch.hook_from_model(together), ch.hook_from_model(prepared), COMMON)
    # The setpoints changed by themselves afterwards: the model no longer keeps their midpoint and band
    ch.modify_set_setpoints(together, set_cooling_setpoint=28)
    kept = ha.hook_arguments(together)
    assert 'set_midpoint' not in kept and 'set_band' not in kept
    assert (kept['set_heating_setpoint'], kept['set_cooling_setpoint']) == (midpoint - band / 2, 28)
    # so the band of the next change is that of the setpoints
    ch.modify_set_setpoints(together, set_midpoint=25)
    kept = ha.hook_arguments(together)
    assert kept['set_band'] == 28 - (midpoint - band / 2)
    assert kept['set_cooling_setpoint'] - kept['set_heating_setpoint'] == pytest.approx(kept['set_band'], abs=1e-12)
    # What is not valid: nothing changes then
    for arguments, message in (
            ({'set_band': 0}, 'set_band, the width of the band of the setpoints of the SET'),
            ({'set_band': -2}, 'must be greater than 0'),
            ({'set_band': 1e-20}, 'both setpoints would be the same number'),
            ({'set_band': 'wide'}, 'set_band must be a number'),
            ({'set_midpoint': None}, 'set_midpoint must be a number'),
            ({'set_midpoint': 24, 'set_cooling_setpoint': 27}, 'not by both'),
            ({'set_band': 4, 'set_heating_setpoint': 21}, 'not by both')):
        before = ha.hook_arguments(together)
        with pytest.raises(ValueError, match=message):
            ch.modify_set_setpoints(together, **arguments)
        assert ha.hook_arguments(together) == before, arguments
    # Comfort standard 24 has its own band (tsv_limit, or set_offset)
    sun = _new_model(tmp_path, 'sun2026')
    ch.apply_sun2026_setpoints(sun)
    with pytest.raises(ValueError, match='cannot change set_midpoint'):
        ch.modify_set_setpoints(sun, set_midpoint=24)


@needs_idd
def test_modify_set_setpoints_with_comfort_standard_24(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'hook')
    ch.apply_sun2026_setpoints(idf)
    with pytest.warns(UserWarning, match='linear extrapolation of the causal SET model'):
        ch.modify_set_setpoints(idf, tsv_limit=0.7)
    # The hook made from the model warns too, as that of apply_sun2026_setpoints with that limit
    with pytest.warns(UserWarning, match='linear extrapolation of the causal SET model'):
        changed = ch.hook_from_model(idf)
        assert changed.tsv_limit == 0.7
        assert (changed.set_heating_setpoint, changed.set_cooling_setpoint) == ch.sun2026_set_setpoints(tsv_limit=0.7)
    # None for the band of the paper; comfort mode 2 with its offset
    ch.modify_set_setpoints(idf, tsv_limit=None, comfort_mode='SET neutral +/- offset', set_offset=3)
    changed = ch.hook_from_model(idf)
    assert (changed.comfort_mode, changed.tsv_limit, changed.set_offset) == (2, 0.5, 3)
    assert (changed.set_heating_setpoint, changed.set_cooling_setpoint) == (ch.SUN2026_NEUTRAL_SET - 3,
                                                                           ch.SUN2026_NEUTRAL_SET + 3)
    ch.modify_set_setpoints(idf, air_speed_heating=0.1)
    assert ch.hook_from_model(idf).air_speed_heating == 0.1
    for arguments, message in (({'set_offset': None}, 'set_offset'),
                               ({'ems_slope': 2},
                                'is an argument of the fallback of the EMS, which this model has not'),
                               ({'ems_relaxation': 0.4}, 'which this model has not'),
                               ({'set_cooling_setpoint': 27}, 'cannot change set_cooling_setpoint'),
                               ({'met': 1.2}, 'cannot change met'),
                               ({'tsv_limit': 0.6}, 'tsv_limit must be 0.5'),
                               ({'comfort_mode': 3}, 'comfort_mode must be one of 1')):
        before = ha.hook_arguments(idf)
        with pytest.raises(ValueError, match=message):
            ch.modify_set_setpoints(idf, **arguments)
        assert ha.hook_arguments(idf) == before, arguments


def _program(idf, name):
    return [str(line).strip() for line in idf.getobject('EnergyManagementSystem:Program', name).fieldvalues[2:]]


@needs_idd
def test_modify_set_setpoints_writes_the_feedback_of_the_ems_again(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'changed')
    ch.apply_sun2026_setpoints(idf, ems_fallback=True)
    before = {zone: _program(idf, f'SetSETFeedback_{zone}') for zone in ZONES}
    # With the same setpoints, the same lines
    ch.modify_set_setpoints(idf, tolerance_k=0.04)
    assert {zone: _program(idf, f'SetSETFeedback_{zone}') for zone in ZONES} == before
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        ch.modify_set_setpoints(idf, tsv_limit=1.0, ems_relaxation=0.4, ems_slope=1.3, temperature_range=(12, 38))
        # The model prepared with those arguments has the same programs of the feedback, and the same kept arguments
        other = _new_model(tmp_path, 'prepared')
        ch.apply_sun2026_setpoints(other, tsv_limit=1.0, ems_fallback=True, ems_relaxation=0.4, ems_slope=1.3,
                                   temperature_range=(12, 38), tolerance_k=0.04)
    for zone in ZONES:
        assert _program(idf, f'SetSETFeedback_{zone}') == _program(other, f'SetSETFeedback_{zone}') != before[zone]
        # The program of the zone still runs it once
        assert _program(idf, f'RunACCIS_{zone}').count(f'run SetSETFeedback_{zone}') == 1
    assert ha.hook_arguments(idf) == ha.hook_arguments(other)
    assert len(idf.idfobjects['EnergyManagementSystem:Program']) == len(
        other.idfobjects['EnergyManagementSystem:Program'])
    # None for the defaults of the fallback (and the band of the paper again, without its warning)
    ch.modify_set_setpoints(idf, tsv_limit=None, ems_relaxation=None, ems_slope=None)
    kept = ha.hook_arguments(idf)
    assert (kept['tsv_limit'], kept['ems_relaxation'], kept['ems_slope']) == (0.5, 0.5, 1.0)
    for arguments, message in (({'air_speed_heating': 0.1}, 'it cannot take air_speed_heating'),
                               ({'ems_relaxation': 1.5}, 'ems_relaxation must be greater than 0 and not greater'),
                               ({'ems_slope': 0}, 'ems_slope must be greater than 0')):
        programs = {zone: _program(idf, f'SetSETFeedback_{zone}') for zone in ZONES}
        with pytest.raises(ValueError, match=message):
            ch.modify_set_setpoints(idf, **arguments)
        assert ha.hook_arguments(idf) == kept, arguments
        assert {zone: _program(idf, f'SetSETFeedback_{zone}') for zone in ZONES} == programs


# modify_athb_setpoints and modify_pmv_hook_setpoints -----------------------------------------------------------------

@needs_idd
def test_modify_athb_setpoints_changes_the_kept_arguments(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'changed')
    hook = ch.apply_athb_setpoints(idf)
    objects = {name: len(items) for name, items in idf.idfobjects.items()}
    ch.modify_athb_setpoints(idf, athb_cooling_setpoint=0.7, athb_heating_setpoint=-0.2, met=1.2, air_speed=0.2,
                             clo=0.8, tolerance_k=0.05, max_iterations=30, temperature_range=(12, 32))
    # Only the program of the kept arguments changes: no object more or less
    assert {name: len(items) for name, items in idf.idfobjects.items()} == objects
    changed = ch.hook_from_model(idf)
    assert (changed.athb_cooling_setpoint, changed.athb_heating_setpoint, changed.met, changed.air_speed,
            changed.clo, changed.tolerance_k, changed.max_iterations, changed.temperature_range) == (
        0.7, -0.2, 1.2, 0.2, 0.8, 0.05, 30, (12.0, 32.0))
    # The hook made before is not changed
    assert (hook.athb_cooling_setpoint, hook.met, hook.clo) == (0.5, 1.1, 'adaptive')
    # The model prepared with those arguments keeps the same ones
    other = _new_model(tmp_path, 'prepared')
    ch.apply_athb_setpoints(other, athb_cooling_setpoint=0.7, athb_heating_setpoint=-0.2, met=1.2, air_speed=0.2,
                            clo=0.8, tolerance_k=0.05, max_iterations=30, temperature_range=(12, 32))
    assert ha.hook_arguments(idf) == ha.hook_arguments(other)
    _same(changed, ch.hook_from_model(other), ATHB)
    # The clothing insulation of the behavioural adaptation again, and the default range
    ch.modify_athb_setpoints(idf, clo='adaptive', temperature_range=None)
    kept = ha.hook_arguments(idf)
    assert 'clo' not in kept and (kept['temperature_low'], kept['temperature_high']) == ch.ATHB_TEMPERATURE_RANGE
    assert ch.hook_from_model(idf).clo == 'adaptive'
    # The setpoints can cross each other on the way, when they are changed one at a time (check=False): the hook of the
    # crossed ones cannot be made
    with pytest.raises(ValueError, match=r'athb_heating_setpoint \(0\.9\) must be lower than athb_cooling_setpoint'):
        ch.modify_athb_setpoints(idf, athb_heating_setpoint=0.9)
    assert ha.hook_arguments(idf) == kept
    ch.modify_athb_setpoints(idf, check=False, athb_heating_setpoint=0.9)
    with pytest.raises(ValueError, match=r'athb_heating_setpoint \(0\.9\) must be lower than athb_cooling_setpoint'):
        ch.hook_from_model(idf)
    ch.modify_athb_setpoints(idf, check=False, athb_cooling_setpoint=1.0)
    assert ch.hook_from_model(idf).athb_heating_setpoint == 0.9
    ch.modify_athb_setpoints(idf, athb_heating_setpoint=-0.2, athb_cooling_setpoint=0.7)
    assert ha.hook_arguments(idf) == kept


@needs_idd
def test_modify_athb_setpoints_refuses_what_it_cannot_change(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'numbers')
    ch.apply_athb_setpoints(idf)
    for arguments, message in (
            ({'clo': None}, "clo must be 'adaptive' .* or a clothing insulation .*, not None"),
            ({'clo': 'light'}, "clo must be 'adaptive' .* or a clothing insulation .*, not 'light'"),
            ({'clo': -0.1}, 'clo must be between 0.0 and None'),
            ({'met': None}, 'met can be changed to another number .* Prepare the model again for that'),
            ({'met': 0}, 'met must be greater than 0'),
            ({'air_speed': 'still'}, 'air_speed must be a number'),
            ({'temperature_range': 5}, r'temperature_range must be \(lower, higher\), not 5'),
            ({'temperature_range': (30, 10)}, r'temperature_range must be \(lower, higher\)'),
            ({'max_iterations': 0}, 'max_iterations must be a positive integer'),
            ({'tolerance_k': 0}, 'tolerance_k must be greater than 0'),
            ({'tolerance_k': None}, 'have no tolerance_k'),
            ({'athb_cooling_setpoint': 'warm'}, 'athb_cooling_setpoint must be a number'),
            ({'athb_cooling_setpoint': -0.6}, 'must be lower than athb_cooling_setpoint'),
            ({'set_cooling_setpoint': 27}, 'modify_athb_setpoints cannot change set_cooling_setpoint in a model '
                                           'with the setpoints of AthbSetpointHook'),
            ({'pmv_cooling_setpoint': 0.2}, 'cannot change pmv_cooling_setpoint'),
            ({'relative_air_speed': False}, 'cannot change relative_air_speed')):
        before = ha.hook_arguments(idf)
        with pytest.raises(ValueError, match=message):
            ch.modify_athb_setpoints(idf, **arguments)
        assert ha.hook_arguments(idf) == before, arguments
    # The other functions do not change the arguments of this hook, and say which one does
    for modify, of in ((ch.modify_set_setpoints, 'the SET'), (ch.modify_pmv_hook_setpoints, 'the PMV of the hook')):
        with pytest.raises(ValueError, match=rf'The model keeps no arguments of the setpoints of {of} .* It keeps '
                                             rf'those of AthbSetpointHook, which modify_athb_setpoints changes'):
            modify(idf, tolerance_k=0.05)
    assert ha.hook_arguments(idf) == before
    # The inputs that the hook reads from the People objects stay so
    people = _new_model(tmp_path, 'people')
    ch.apply_athb_setpoints(people, met=None, air_speed=None)
    for name in ('met', 'air_speed'):
        with pytest.raises(ValueError, match=f'{name} can be changed to another number .* This model reads it from '
                                             f'the schedules of its People objects'):
            ch.modify_athb_setpoints(people, **{name: 1.2})


@needs_idd
def test_modify_pmv_hook_setpoints_changes_the_kept_arguments(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'changed')
    hook = ch.apply_pmv_hook_setpoints(idf, met=1.2, clo=0.6, air_speed=0.15)
    objects = {name: len(items) for name, items in idf.idfobjects.items()}
    ch.modify_pmv_hook_setpoints(idf, pmv_cooling_setpoint=0.2, pmv_heating_setpoint=-0.7, met=1.4, clo=0.9,
                                 air_speed=0.3, relative_air_speed=False, tolerance_k=0.1, max_iterations=25,
                                 temperature_range=(15, 28))
    assert {name: len(items) for name, items in idf.idfobjects.items()} == objects
    changed = ch.hook_from_model(idf)
    assert (changed.pmv_cooling_setpoint, changed.pmv_heating_setpoint, changed.met, changed.clo, changed.air_speed,
            changed.relative_air_speed, changed.tolerance_k, changed.max_iterations, changed.temperature_range) == (
        0.2, -0.7, 1.4, 0.9, 0.3, False, 0.1, 25, (15.0, 28.0))
    assert (hook.pmv_cooling_setpoint, hook.met, hook.relative_air_speed) == (0.5, 1.2, True)
    # The model prepared with those arguments keeps the same ones
    other = _new_model(tmp_path, 'prepared')
    ch.apply_pmv_hook_setpoints(other, pmv_cooling_setpoint=0.2, pmv_heating_setpoint=-0.7, met=1.4, clo=0.9,
                                air_speed=0.3, relative_air_speed=False, tolerance_k=0.1, max_iterations=25,
                                temperature_range=(15, 28))
    assert ha.hook_arguments(idf) == ha.hook_arguments(other)
    _same(changed, ch.hook_from_model(other), PMV_HOOK)
    # The default range, and the relative air speed again
    ch.modify_pmv_hook_setpoints(idf, temperature_range=None, relative_air_speed=True)
    kept = ha.hook_arguments(idf)
    assert (kept['temperature_low'], kept['temperature_high'], kept['relative_air_speed']) == (
        *ch.PMV_HOOK_TEMPERATURE_RANGE, 1)
    # The setpoints, one at a time (check=False)
    with pytest.raises(ValueError, match=r'pmv_heating_setpoint \(-0\.7\) must be lower than pmv_cooling_setpoint'):
        ch.modify_pmv_hook_setpoints(idf, pmv_cooling_setpoint=-0.8)
    assert ha.hook_arguments(idf) == kept
    ch.modify_pmv_hook_setpoints(idf, check=False, pmv_cooling_setpoint=-0.8)
    with pytest.raises(ValueError, match=r'pmv_heating_setpoint \(-0\.7\) must be lower than pmv_cooling_setpoint'):
        ch.hook_from_model(idf)
    ch.modify_pmv_hook_setpoints(idf, check=False, pmv_heating_setpoint=-1.0)
    assert ch.hook_from_model(idf).pmv_cooling_setpoint == -0.8


@needs_idd
def test_modify_pmv_hook_setpoints_refuses_what_it_cannot_change(tmp_path):
    pythermalcomfort_models()
    idf = _new_model(tmp_path, 'people')
    ch.apply_pmv_hook_setpoints(idf)
    for arguments, message in (
            ({'met': 1.2}, 'met can be changed to another number .* This model reads it from the schedules'),
            ({'clo': 0.5}, 'clo can be changed to another number'),
            ({'air_speed': 0.1}, 'air_speed can be changed to another number'),
            ({'relative_air_speed': 1}, 'relative_air_speed must be True or False, not 1'),
            ({'relative_air_speed': None}, 'relative_air_speed must be True or False, not None'),
            ({'tr_mode': 'equal_air'}, 'modify_pmv_hook_setpoints cannot change tr_mode in a model with the '
                                       'setpoints of PmvSetpointHook'),
            ({'air_speed_heating': 0.1}, 'cannot change air_speed_heating'),
            ({'position': 'standing'}, 'cannot change position'),
            ({'athb_cooling_setpoint': 0.2}, 'cannot change athb_cooling_setpoint'),
            ({'set_cooling_setpoint': 27}, 'cannot change set_cooling_setpoint'),
            ({'temperature_range': (28, 15)}, r'temperature_range must be \(lower, higher\)'),
            ({'max_iterations': 2.5}, 'max_iterations must be a positive integer'),
            ({'pmv_heating_setpoint': 0.5}, 'must be lower than pmv_cooling_setpoint')):
        before = ha.hook_arguments(idf)
        with pytest.raises(ValueError, match=message):
            ch.modify_pmv_hook_setpoints(idf, **arguments)
        assert ha.hook_arguments(idf) == before, arguments
    for modify, of in ((ch.modify_set_setpoints, 'the SET'), (ch.modify_athb_setpoints, 'the ATHB')):
        with pytest.raises(ValueError, match=rf'The model keeps no arguments of the setpoints of {of} .* It keeps '
                                             rf'those of PmvSetpointHook, which modify_pmv_hook_setpoints changes'):
            modify(idf, tolerance_k=0.05)
    # Nor does a function of them change those of the SET
    set_model = _new_model(tmp_path, 'set')
    ch.apply_set_setpoints(set_model, **SET_ARGUMENTS)
    for modify in (ch.modify_athb_setpoints, ch.modify_pmv_hook_setpoints):
        with pytest.raises(ValueError, match='It keeps those of SetSetpointHook, which modify_set_setpoints changes'):
            modify(set_model, tolerance_k=0.05)


# The simulations with the hook that the model keeps -------------------------------------------------------------------

def test_run_kept_hook_simulation_takes_the_hook_of_the_model_only(tmp_path):
    from accim.sim.energyplus_api import run_kept_hook_simulation

    for name in ('before_programs', 'after_programs', 'hooks'):
        with pytest.raises(ValueError, match=rf'not {name} \(the hook is that of the model\)'):
            run_kept_hook_simulation(tmp_path / 'model.idf', **{name: []})


def test_run_kept_hook_simulation_returns_the_errors_of_its_process(tmp_path):
    from accim.sim.energyplus_api import run_kept_hook_simulation

    # A file that keeps arguments and is not a model: its hook cannot be made in the new process
    path = tmp_path / 'model.idf'
    path.write_text('EnergyManagementSystem:Program,\n    HookArguments,\n    set HookArg_kind = 1;\n',
                    encoding='utf-8')
    result = run_kept_hook_simulation(path, raise_errors=False, output_directory=tmp_path / 'out')
    assert not result.success and result.exit_code == -1 and result.error
    assert (result.idf, result.output_directory) == (str(path.resolve()), str((tmp_path / 'out').resolve()))
    with pytest.raises(RuntimeError, match=r'The simulation of model\.idf with the hook of the model failed'):
        run_kept_hook_simulation(path)
    # The process that does not end in time is ended
    result = run_kept_hook_simulation(path, raise_errors=False, timeout=0.01)
    assert not result.success and 'did not end in 0.01 s' in result.error


def test_run_kept_hook_simulation_returns_the_whole_result_of_its_process(tmp_path, monkeypatch, capsys):
    # The process of the simulation gave neither whether there is a CSV file nor the folder of the files that could not
    # be put in that of the results, and the category of the warning of the first case was lost
    from accim.run._simulations import MissingCsvWarning
    from accim.sim.energyplus_api import model_hooks

    results = [model_hooks.SimulationResult('model.idf', None, 'folder', 'model', 0, 1, wrote_csv=False),
               model_hooks.SimulationResult('model.idf', None, 'folder', 'model', 0, 1, error='could not be put',
                                            wrote_csv=True, files_left_in='elsewhere')]

    def simulate(idf, epw, **kwargs):
        if result.wrote_csv is False:
            warnings.warn('no CSV file', MissingCsvWarning)
        return result

    def run(command, **kwargs):
        assert model_hooks.main([command[-1]]) == 0
        return subprocess.CompletedProcess(command, 0, stdout=capsys.readouterr().out, stderr='')

    monkeypatch.setattr(model_hooks, '_run', simulate)
    monkeypatch.setattr(model_hooks, 'run_program', run)
    # The folder of the simulation whose files could not be put stays
    monkeypatch.setattr('tempfile.tempdir', str(tmp_path))
    result = results[0]
    with pytest.warns(MissingCsvWarning, match='no CSV file'):
        assert model_hooks.run_kept_hook_simulation(tmp_path / 'model.idf') == result
    result = results[1]
    assert model_hooks.run_kept_hook_simulation(tmp_path / 'model.idf', raise_errors=False) == result


def test_the_files_of_a_kept_hook_simulation_that_gives_no_result(tmp_path, monkeypatch, capsys):
    # The process that is ended left the folder where it ran, with its ESO file, and the CSV files of a simulation of
    # before had the names of its results
    from accim.sim.energyplus_api import model_hooks, runner

    folders, names = [], ('model.csv', 'modelTable.csv', 'model.err')

    def run(command, **kwargs):
        folders.append(json.loads(command[-1])['run_folder'])
        (Path(folders[-1]) / 'output').mkdir()
        (Path(folders[-1]) / 'output' / 'simulation.eso').write_text('not complete')
        if isinstance(ended, BaseException):
            raise ended
        assert model_hooks.main([command[-1]]) == 0
        return subprocess.CompletedProcess(command, 0, stdout=capsys.readouterr().out, stderr='')

    def simulate(idf, epw, **kwargs):
        assert runner._GIVEN_RUN_FOLDER == folders[-1]
        if ended == 'an error':
            raise ValueError(ended)
        return model_hooks.SimulationResult('model.idf', None, str(tmp_path), 'model', 0, 1, error='could not be put',
                                            files_left_in=folders[-1])

    monkeypatch.setattr(model_hooks, 'run_program', run)
    monkeypatch.setattr(model_hooks, '_run', simulate)
    for ended, stay in ((subprocess.TimeoutExpired('python', 1), names[2:]), ('an error', names[2:]),
                        (KeyboardInterrupt(), names), ('files that could not be put', names)):
        for name in names:
            (tmp_path / name).write_text('of before')
        if isinstance(ended, KeyboardInterrupt):
            with pytest.raises(KeyboardInterrupt):
                model_hooks.run_kept_hook_simulation(tmp_path / 'model.idf')
        else:
            assert not model_hooks.run_kept_hook_simulation(tmp_path / 'model.idf', raise_errors=False).success
        assert sorted(path.name for path in tmp_path.iterdir()) == sorted(stay), ended
        assert os.path.isdir(folders[-1]) == (stay is names and isinstance(ended, str)), ended
        assert runner._GIVEN_RUN_FOLDER is None
    shutil.rmtree(folders[-1])


def _july_model(folder, days=1, apply=ch.apply_set_setpoints, **arguments):
    """The sample model with the ACCIS (full air-conditioning, hourly outputs) for 15 July (and the following days),
    prepared for the setpoints of the SET (``apply_set_setpoints``) or for those of the function given, saved; return
    its path and the hook."""
    from accim.sim.accis import add_accis_to_idf, load_idf

    from .test_comfort_hooks import SAMPLE_IDF

    folder.mkdir(parents=True)
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    idf = load_idf(folder / 'model.idf')
    run_period = idf.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
    run_period.End_Month, run_period.End_Day_of_Month = 7, 14 + days
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    hook = apply(idf, **arguments)
    idf.save()
    return folder / 'model.idf', hook


def _eso(path):
    """The lines of an ESO file after its first one (the version of EnergyPlus and the date of the simulation)."""
    return path.read_text(encoding='latin-1').splitlines()[1:]


@needs_energyplus
def test_the_simulation_with_the_hook_that_the_model_keeps(tmp_path):
    from accim.sim.accis import load_idf, numbers_as_text
    from accim.sim.energyplus_api import run_kept_hook_simulation, run_simulations

    pythermalcomfort_models()
    model, hook = _july_model(tmp_path / 'model', **SET_ARGUMENTS)
    # In a new process, with the hook made from the file
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        kept = run_kept_hook_simulation(model, EPW, output_directory=tmp_path / 'kept', output_prefix='eplus',
                                        output_suffix='L', readvars=False)
    assert kept.success, kept.error
    assert (tmp_path / 'kept' / 'eplusout.eso').is_file()
    # The same results, digit by digit, as with the hook that prepared the model, and as those of the model without the
    # program of the kept arguments, which nothing runs (with that hook too). The copy without the program has the text
    # of the numbers of the file that eppy would write with 7 significant digits (the coefficients of the curves of the
    # VRF system, wider than 18 characters: accim.sim.accis.numbers_as_text), which would make it another model (the
    # results of the copy written without it differed by up to 2.7e-10 K in the zone temperatures and 1.1e-3 J in the
    # hourly energies, measured on 2026-12-09)
    with numbers_as_text(only_wide=True):
        without = load_idf(model)
    [program] = [p for p in without.idfobjects['EnergyManagementSystem:Program']
                 if str(p.Name).upper() == ha.PROGRAM.upper()]
    without.removeidfobject(program)
    without.saveas(str(tmp_path / 'model' / 'without.idf'))
    assert ha.hook_arguments_of_file(tmp_path / 'model' / 'without.idf') is None
    # And the model prepared with a cooling setpoint of the SET 2 K lower, with its hook
    lower_arguments = {**SET_ARGUMENTS, 'set_cooling_setpoint': 25}
    prepared_model, lower_hook = _july_model(tmp_path / 'prepared', **lower_arguments)
    given, bare, prepared = run_simulations(
        [(path, EPW, {'output_directory': tmp_path / name, 'output_prefix': 'eplus', 'output_suffix': 'L',
                      'readvars': False, 'before_programs': [programs]})
         for name, path, programs in (('given', model, hook), ('bare', tmp_path / 'model' / 'without.idf', hook),
                                      ('prepared', prepared_model, lower_hook))], processes=3)
    for result in (given, bare, prepared):
        assert result.success, result.error
    assert _eso(tmp_path / 'kept' / 'eplusout.eso') == _eso(tmp_path / 'given' / 'eplusout.eso')
    assert _eso(tmp_path / 'kept' / 'eplusout.eso') == _eso(tmp_path / 'bare' / 'eplusout.eso')
    assert _eso(tmp_path / 'kept' / 'eplusout.eso') != _eso(tmp_path / 'prepared' / 'eplusout.eso')
    # The arguments changed in the model are those of its next simulation, whose results are those of the model
    # prepared with them, digit by digit (the model read with the text of its wide numbers, as above)
    with numbers_as_text(only_wide=True):
        idf = load_idf(model)
    ch.modify_set_setpoints(idf, set_cooling_setpoint=25)
    idf.save()
    changed = run_kept_hook_simulation(model, EPW, output_directory=tmp_path / 'changed', output_prefix='eplus',
                                       output_suffix='L', readvars=False)
    assert changed.success, changed.error
    assert _eso(tmp_path / 'changed' / 'eplusout.eso') == _eso(tmp_path / 'prepared' / 'eplusout.eso')
    # The CSV files that EnergyPlus writes itself (the OutputControl:Files object of the ACCIS)
    results = pd.read_csv(tmp_path / 'changed' / 'eplusout.csv')
    before = pd.read_csv(tmp_path / 'kept' / 'eplusout.csv')
    [cooling] = [c for c in results.columns
                 if c.startswith('EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_Block1_Zone1 [')]
    lower = ch.hook_from_file(model)
    _same(lower, lower_hook, COMMON)
    assert (lower.set_cooling_setpoint, hook.set_cooling_setpoint) == (25, 27)
    # The setpoints of the table of the hook of 25 °C of SET (those of the relative humidities of the zone)...
    low = min(lower.setpoints_of_humidity(humidity)[1] for humidity in (0, 100))
    high = max(lower.setpoints_of_humidity(humidity)[1] for humidity in (0, 100))
    assert low - 1e-6 <= results[cooling].min() and results[cooling].max() <= high + 1e-6
    # ... which are more than 1 K below those of 27 °C of SET at the same relative humidity (1.46 to 2.46 K from 80 to
    # 20 %), and so were the hourly cooling setpoints of the zone (1.65 to 2.47 K, measured on 2026-12-09)
    assert all(lower.setpoints_of_humidity(h)[1] < hook.setpoints_of_humidity(h)[1] - 1 for h in (20, 40, 60, 80))
    assert len(results) == len(before) > 0
    assert (before[cooling] - results[cooling]).min() > 1


@needs_energyplus
@pytest.mark.parametrize('apply, modify, names, changed', [
    (ch.apply_athb_setpoints, ch.modify_athb_setpoints, ATHB, {'athb_cooling_setpoint': 0.2}),
    (ch.apply_pmv_hook_setpoints, ch.modify_pmv_hook_setpoints, PMV_HOOK, {'pmv_cooling_setpoint': 0.2}),
], ids=['athb', 'pmv'])
def test_the_simulation_with_the_kept_hook_of_the_athb_and_of_the_pmv(tmp_path, apply, modify, names, changed):
    # As test_the_simulation_with_the_hook_that_the_model_keeps, with the hooks of the ATHB and of the PMV (their
    # defaults: the ATHB with 1.1 met and 0.1 m/s, the PMV with the inputs of the People objects of the zones)
    from accim.sim.accis import load_idf, numbers_as_text
    from accim.sim.energyplus_api import run_kept_hook_simulation, run_simulations

    pythermalcomfort_models()
    model, hook = _july_model(tmp_path / 'model', apply=apply)
    # The negative setpoint of the index is a line of the program of the kept arguments, which EnergyPlus reads
    [name] = [n for n in ha.hook_arguments_of_file(model) if n.endswith('_heating_setpoint')]
    assert f'set {ha.PREFIX}{name} = -0.5' in model.read_text(encoding='latin-1')
    # In a new process, with the hook made from the file
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        kept = run_kept_hook_simulation(model, EPW, output_directory=tmp_path / 'kept', output_prefix='eplus',
                                        output_suffix='L', readvars=False)
    assert kept.success, kept.error
    # The same results, digit by digit, as with the hook that prepared the model; and the model prepared with a
    # cooling setpoint of the index 0.3 lower, with its hook
    prepared_model, lower_hook = _july_model(tmp_path / 'prepared', apply=apply, **changed)
    given, prepared = run_simulations(
        [(path, EPW, {'output_directory': tmp_path / folder, 'output_prefix': 'eplus', 'output_suffix': 'L',
                      'readvars': False, 'before_programs': [programs]})
         for folder, path, programs in (('given', model, hook), ('prepared', prepared_model, lower_hook))],
        processes=2)
    for result in (given, prepared):
        assert result.success, result.error
    assert _eso(tmp_path / 'kept' / 'eplusout.eso') == _eso(tmp_path / 'given' / 'eplusout.eso')
    assert _eso(tmp_path / 'kept' / 'eplusout.eso') != _eso(tmp_path / 'prepared' / 'eplusout.eso')
    # The argument changed in the model is that of its next simulation, whose results are those of the model prepared
    # with it, digit by digit (the model read with the text of its wide numbers, as in the test above)
    with numbers_as_text(only_wide=True):
        idf = load_idf(model)
    modify(idf, **changed)
    idf.save()
    _same(ch.hook_from_file(model), lower_hook, names)
    again = run_kept_hook_simulation(model, EPW, output_directory=tmp_path / 'changed', output_prefix='eplus',
                                     output_suffix='L', readvars=False)
    assert again.success, again.error
    assert _eso(tmp_path / 'changed' / 'eplusout.eso') == _eso(tmp_path / 'prepared' / 'eplusout.eso')
    # The hourly cooling setpoints of the zone are lower with the lower setpoint of the index: by 1.95 to 2.50 K with
    # that of the ATHB (27.07 to 28.00 °C with 0.5, 24.90 to 25.82 °C with 0.2), and by 0.68 to 0.94 K with that of
    # the PMV (27.07 to 27.70 °C, and 26.39 to 26.81 °C); measured on 2026-12-09
    results = pd.read_csv(tmp_path / 'changed' / 'eplusout.csv')
    before = pd.read_csv(tmp_path / 'kept' / 'eplusout.csv')
    [cooling] = [c for c in results.columns
                 if c.startswith('EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_Block1_Zone1 [')]
    assert len(results) == len(before) > 0
    assert (before[cooling] - results[cooling]).min() > 0.5
    # No setpoint at a limit of the range of the bisection, with either setpoint
    saturated = [c for c in results.columns if 'saturated_Block1_' in c]
    assert len(saturated) == len(ZONES)
    assert float(results[saturated].sum().sum()) == float(before[saturated].sum().sum()) == 0
