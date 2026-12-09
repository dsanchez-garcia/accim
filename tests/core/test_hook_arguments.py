"""Tests for the arguments of the hooks of the setpoints of the SET that the models keep (since accim 1.2.0:
:mod:`accim.sim.ems.hook_arguments`, and ``hook_from_model``, ``hook_from_file`` and ``modify_set_setpoints`` of
:mod:`accim.sim.comfort_hooks`), and for the simulations with the hook that a model keeps
(:func:`accim.sim.energyplus_api.run_kept_hook_simulation`), with which the parametric module simulates the models of
its parameters types 'set setpoints' and 'sun2026 setpoints'
(``tests/parametric_and_optimisation/test_set_setpoints_parameters.py``).

The model keeps the arguments as the lines of an EMS program that nothing runs, ``HookArguments``; the last tests
simulate the sample model with EnergyPlus 25.1.
"""
import shutil
import warnings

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
    # The global variables of the hook (two objects for each zone), as before the models kept the arguments
    assert len(idf.idfobjects['EnergyManagementSystem:GlobalVariable']) == global_variables + 2 * len(ZONES)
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
@pytest.mark.parametrize('apply', [ch.apply_athb_setpoints, ch.apply_pmv_hook_setpoints])
def test_the_models_of_the_other_hooks_keep_no_arguments(tmp_path, apply):
    pythermalcomfort_models()
    idf = _model(tmp_path)
    apply(idf)
    assert ha.hook_arguments(idf) is None and ch.hook_from_model(idf) is None
    idf.save()
    assert ch.hook_from_file(tmp_path / 'model.idf') is None
    with pytest.raises(ValueError, match='The model keeps no arguments of a hook'):
        ch.SetSetpointHook.from_model(idf)
    with pytest.raises(ValueError, match='The model keeps no arguments of the setpoints of the SET'):
        ch.modify_set_setpoints(idf, tolerance_k=0.1)
    with pytest.raises(ValueError, match='The models do not keep the arguments of PmvSetpointHook'):
        ch.PmvSetpointHook(ZONES, met=1.1, clo=0.5, air_speed=0.1).kept_arguments()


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
            ({'ems_slope': 2}, 'cannot change ems_slope'),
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


def _july_model(folder, days=1, **arguments):
    """The sample model with the ACCIS (full air-conditioning, hourly outputs) for 15 July (and the following days),
    prepared for the setpoints of the SET (``apply_set_setpoints``), saved; return its path and the hook."""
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
    hook = ch.apply_set_setpoints(idf, **arguments)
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
