"""Tests for the fallback of the EMS of the setpoints of the SET of
:func:`accim.sim.comfort_hooks.apply_set_setpoints` (``ems_fallback=True``, since 2026-12-10): the feedback of
:mod:`accim.sim.ems.set_feedback` on the SET of the Pierce model of EnergyPlus, which comfort standard 24 had already
(``tests/core/test_sun2026_set.py``), for the hook of the SET that reads the occupants from the People objects with
the mean radiant temperature of each zone. With it, the model also runs with EnergyPlus alone.

The unit tests use the Erl interpreter of accim and the sample model with the ACCIS; the last tests simulate it with
EnergyPlus 25.1 and compare the setpoints of the fallback with those of the hook (the differences measured on
2026-12-29 are in :mod:`accim.sim.ems.set_feedback`; the tests reproduce them), and with EnergyPlus 9.6, whose Python
API cannot run the hooks.
"""
import shutil
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.sim import comfort_hooks as ch
from accim.sim.ems import hook_arguments as ha
from accim.sim.ems import hook_setpoints as hs
from accim.sim.ems import set_feedback as sf

from ._optional import pythermalcomfort_models
from .test_comfort_hooks import EPW, SAMPLE_IDF, ZONES, _model, needs_energyplus, needs_idd

#: The arguments of the hook that the fallback needs: the occupants of the People objects (met, clo and air_speed
#: None), by bisection, with the mean radiant temperature of each zone
FALLBACK = dict(method='bisection', tr_mode='zone', ems_fallback=True)
PIERCE_SET = 'Zone Thermal Comfort Pierce Model Standard Effective Temperature'
CAUSAL = ('TSV_causal', 'HoursInCausalBand')


def _program(idf, name):
    return [str(line).strip() for line in idf.getobject('EnergyManagementSystem:Program', name).fieldvalues[2:]]


def _new_model(tmp_path, name):
    (tmp_path / name).mkdir()
    return _model(tmp_path / name)


def test_the_program_of_the_feedback_without_the_causal_band():
    # The setpoints of the SET of apply_set_setpoints have no causal TSV: without a band, the program sets neither
    # TSV_causal_<zone> nor HoursInCausalBand_<zone>
    lines = sf.program_lines('Z', 21.0, 27.0, None, 0.5, 1.0, (10.0, 40.0), None, None, activity='SET_Act_Z')
    assert lines == [
        'if HookSetpoints_Z == 0',
        'if SET_Pierce_Z > 0 && SET_Act_Z > 0',
        'set EstimateAHST = Z_OpT+(21.0-SET_Pierce_Z)/1.0',
        'set EstimateACST = Z_OpT+(27.0-SET_Pierce_Z)/1.0',
        'if HookAHST_Z == 0 && HookACST_Z == 0',
        'set HookAHST_Z = EstimateAHST',
        'set HookACST_Z = EstimateACST',
        'else',
        'set HookAHST_Z = HookAHST_Z+0.5*(EstimateAHST-HookAHST_Z)',
        'set HookACST_Z = HookACST_Z+0.5*(EstimateACST-HookACST_Z)',
        'endif',
        'set SETsaturated_Z = 0',
        'if HookAHST_Z < 10.0', 'set HookAHST_Z = 10.0', 'set SETsaturated_Z = ZoneTimeStep',
        'elseif HookAHST_Z > 40.0', 'set HookAHST_Z = 40.0', 'set SETsaturated_Z = ZoneTimeStep', 'endif',
        'if HookACST_Z < 10.0', 'set HookACST_Z = 10.0', 'set SETsaturated_Z = ZoneTimeStep',
        'elseif HookACST_Z > 40.0', 'set HookACST_Z = 40.0', 'set SETsaturated_Z = ZoneTimeStep', 'endif',
        'set HookSetpoints_Z = 1',
        'set SET_Z = SET_Pierce_Z',
        'else',
        'set SETsaturated_Z = 0',
        'endif',
        'endif']
    assert not [line for line in lines if any(name in line for name in CAUSAL) or 'Occ_count' in line]
    # With a band (comfort standard 24), the same lines with those of the causal TSV, as before
    causal = ['set TSV_causal_Z = 0.11*SET_Pierce_Z+(-2.6)',
              'if Occ_count_Z > 0 && SET_Pierce_Z >= 19.5 && SET_Pierce_Z <= 28.5',
              'set HoursInCausalBand_Z = ZoneTimeStep', 'else', 'set HoursInCausalBand_Z = 0', 'endif']
    assert sf.program_lines('Z', 21.0, 27.0, (19.5, 28.5), 0.5, 1.0, (10.0, 40.0), 0.11, -2.6,
                            activity='SET_Act_Z') == (lines[:28] + causal + lines[28:30]
                                                      + ['set HoursInCausalBand_Z = 0'] + lines[30:])
    # Its relaxation, slope and range, and the feedback that does not read the activity level
    other = sf.program_lines('Z', 20.5, 26.5, None, 0.4, 0.8, (12.0, 38.0), None, None)
    assert other[1:4] == ['if SET_Pierce_Z > 0', 'set EstimateAHST = Z_OpT+(20.5-SET_Pierce_Z)/0.8',
                          'set EstimateACST = Z_OpT+(26.5-SET_Pierce_Z)/0.8']
    assert 'set HookACST_Z = HookACST_Z+0.4*(EstimateACST-HookACST_Z)' in other
    assert 'if HookAHST_Z < 12.0' in other and 'elseif HookACST_Z > 38.0' in other
    # With the outputs of the setpoints of the SET of the zone (since 2026-12-23), the program sets them to the
    # setpoints of its estimates where no hook ran, before anything else: two lines more, and the others as they were
    reported = sf.program_lines('Z', 21.0, 27.0, None, 0.5, 1.0, (10.0, 40.0), None, None, activity='SET_Act_Z',
                                setpoints=('SET_H_SP_Z', 'SET_C_SP_Z'))
    assert reported == lines[:1] + ['set SET_H_SP_Z = 21.0', 'set SET_C_SP_Z = 27.0'] + lines[1:]


def test_the_feedback_of_the_set_in_the_erl_interpreter():
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs

    programs = {'SetSETFeedback_Z': sf.program_lines('Z', 21.0, 27.0, None, 0.5, 1.0, (10.0, 40.0), None, None,
                                                     activity='SET_Act_Z', setpoints=('SET_H_SP_Z', 'SET_C_SP_Z')),
                'ApplyHookSetpoints_Z': hs.program_lines('Z')}
    variables = set().union(*variables_in_programs(programs).values())
    # It has no variables of the causal TSV, which the models of apply_set_setpoints have not
    assert not [name for name in variables if any(causal in name for causal in CAUSAL) or 'Occ_count' in name]
    erl = ErlProgramSet(programs, global_variables=variables)
    erl.strict = True

    def timestep(flag, activity, pierce=24.0, operative=25.0, given=(20.0, 27.0)):
        # The outputs of the setpoints of the SET as a hook with other numbers would have left them
        for name, value in dict(HookSetpoints_Z=flag, HookAHST_Z=given[0], HookACST_Z=given[1], SET_Pierce_Z=pierce,
                                SET_Act_Z=activity, Z_OpT=operative, ZoneTimeStep=0.25, SETsaturated_Z=0.25,
                                SET_Z=23.0, AHST=18.0, ACST=26.0, AHSTtol=0.0, ACSTtol=0.0, SetpointAcc=10.0,
                                SET_H_SP_Z=1.0, SET_C_SP_Z=2.0).items():
            erl.set(name, value)
        erl.run('SetSETFeedback_Z')
        flag = erl.get('HookSetpoints_Z')
        given = (erl.get('HookAHST_Z'), erl.get('HookACST_Z'))
        erl.run('ApplyHookSetpoints_Z')
        return flag, given, (erl.get('AHST'), erl.get('ACST')), erl.get('HookSetpoints_Z')

    # No hook (EnergyPlus alone): the feedback moves the setpoints half the way to its estimates, the operative
    # temperatures whose SET would be 21 and 27 °C with a slope of 1 K per K (25 + 21 - 24 and 25 + 27 - 24), and
    # ApplyHookSetpoints_<zone> gives them to the ACCIS as those of a hook
    flag, given, applied, reset = timestep(0.0, 110.7)
    assert flag == 1 and given == pytest.approx((20.0 + 0.5 * (22.0 - 20.0), 27.0 + 0.5 * (28.0 - 27.0)))
    assert applied == pytest.approx(given, abs=0.051) and reset == 0
    assert (erl.get('SET_Z'), erl.get('SETsaturated_Z')) == (24.0, 0.0)
    # And it sets the outputs of the setpoints of the SET, those of its estimates (since 2026-12-23)
    assert (erl.get('SET_H_SP_Z'), erl.get('SET_C_SP_Z')) == (21.0, 27.0)
    # In the first timestep of an environment with the SET (InitHookSetpoints sets the setpoints to 0), the estimates
    flag, given, applied, reset = timestep(0.0, 110.7, given=(0.0, 0.0))
    assert flag == 1 and given == pytest.approx((22.0, 28.0)) and applied == pytest.approx(given, abs=0.051)
    # The setpoints stay within the range, with its hours
    flag, given, applied, reset = timestep(0.0, 110.7, pierce=12.0, operative=38.0, given=(39.0, 39.5))
    assert given == (40.0, 40.0) and erl.get('SETsaturated_Z') == 0.25
    # A hook that gave the setpoints (1), or that gave none (-1): the feedback does nothing
    flag, given, applied, reset = timestep(1.0, 110.7)
    assert (flag, given, applied, reset) == (1, (20.0, 27.0), (20.0, 27.0), 0)
    assert (erl.get('SET_Z'), erl.get('SETsaturated_Z')) == (23.0, 0.25)
    # (the outputs of the setpoints of the SET are then those of the hook)
    assert (erl.get('SET_H_SP_Z'), erl.get('SET_C_SP_Z')) == (1.0, 2.0)
    flag, given, applied, reset = timestep(-1.0, 110.7)
    assert (flag, given, applied, reset) == (-1, (20.0, 27.0), (18.0, 26.0), 0)
    assert (erl.get('SET_Z'), erl.get('SETsaturated_Z')) == (23.0, 0.25)
    assert (erl.get('SET_H_SP_Z'), erl.get('SET_C_SP_Z')) == (1.0, 2.0)
    # Without the SET of EnergyPlus, or with an activity level of 0 (as the hook): the setpoints of the ACCIS, and no
    # hours at a limit of the range; the outputs of the setpoints of the SET are its numbers all the same (they are
    # averaged outputs, and the first timestep of each environment has no SET yet)
    for activity, pierce in ((0.0, 24.0), (110.7, 0.0)):
        flag, given, applied, reset = timestep(0.0, activity, pierce=pierce)
        assert (flag, given, applied, reset) == (0, (20.0, 27.0), (18.0, 26.0), 0)
        assert (erl.get('SET_Z'), erl.get('SETsaturated_Z')) == (23.0, 0.0)
        assert (erl.get('SET_H_SP_Z'), erl.get('SET_C_SP_Z')) == (21.0, 27.0)


@needs_idd
def test_apply_set_setpoints_with_the_fallback_of_the_ems(tmp_path):
    from accim.sim.ems.inputs import RUN_PROGRAM_PREFIX

    building = _new_model(tmp_path, 'fallback')
    hook = ch.apply_set_setpoints(building, 27, 21, output_frequencies=['timestep', 'hourly'], **FALLBACK)
    assert isinstance(hook, ch.SetSetpointHook) and not isinstance(hook, ch.Sun2026SetpointHook)
    assert (hook.method, hook.tr_mode, hook.met, hook.clo, hook.air_speed) == ('bisection', 'zone', None, None, None)
    people = {str(p.Zone_or_ZoneList_or_Space_or_SpaceList_Name).replace(':', '_'): p
              for p in building.idfobjects['People']}
    requested = {(str(o.Key_Value), str(o.Variable_Name), str(o.Reporting_Frequency).capitalize())
                 for o in building.idfobjects['Output:Variable']}
    declared = {str(name) for declaration in building.idfobjects['EnergyManagementSystem:GlobalVariable']
                for name in declaration.fieldvalues[1:]}
    for zone in ZONES:
        # The feedback reads the SET of the Pierce model of the People object of the zone, which the model reports
        sensor = building.getobject('EnergyManagementSystem:Sensor', f'SET_Pierce_{zone}')
        assert sensor.OutputVariable_or_OutputMeter_Name == PIERCE_SET
        assert sensor.OutputVariable_or_OutputMeter_Index_Key_Name == people[zone].Name
        assert 'Pierce' in [str(value) for value in people[zone].fieldvalues]
        assert {(str(people[zone].Name), PIERCE_SET, frequency) for frequency in ('Timestep', 'Hourly')} <= requested
        # Its program runs right after SetAST and right before that which gives the setpoints of a hook to the ACCIS
        lines = _program(building, f'{RUN_PROGRAM_PREFIX}{zone}')
        position = lines.index('run SetAST')
        assert lines[position + 1:position + 3] == [f'run SetSETFeedback_{zone}', f'run ApplyHookSetpoints_{zone}']
        # With the setpoints of the SET, the defaults of the relaxation and of the slope and the range of the hook,
        # skipping the timesteps with an activity level of 0 as the hook, and without the causal TSV
        # (and with the outputs of the setpoints of the SET, since 2026-12-23)
        assert _program(building, f'SetSETFeedback_{zone}') == sf.program_lines(
            zone, 21, 27, None, sf.DEFAULT_RELAXATION, sf.DEFAULT_SLOPE, ch.SET_TEMPERATURE_RANGE, None, None,
            activity=f'SET_Act_{zone}', setpoints=(f'SET_H_SP_{zone}', f'SET_C_SP_{zone}'))
        assert not [name for name in declared if any(name == f'{causal}_{zone}' for causal in CAUSAL)]
        assert {f'SET_{zone}', f'SET_H_SP_{zone}', f'SET_C_SP_{zone}', f'SETsaturated_{zone}',
                f'HookRH_{zone}'} <= declared
        assert {('*', f'{output}_{zone}', frequency) for output in ch.SET_SETPOINT_OUTPUTS
                for frequency in ('Timestep', 'Hourly')} <= requested
    assert sorted(sf.feedback_zones(building)) == sorted(hs.hook_zones(building)) == ZONES
    # The model keeps the arguments of its hook and those of the feedback
    kept = ha.hook_arguments(building)
    assert {name: kept.get(name) for name in ('kind', 'set_cooling_setpoint', 'set_heating_setpoint', 'method',
                                              'tr_mode', 'ems_fallback', 'ems_relaxation', 'ems_slope', 'met', 'clo',
                                              'air_speed', 'air_speed_heating')} == {
        'kind': 1, 'set_cooling_setpoint': 27, 'set_heating_setpoint': 21, 'method': 2, 'tr_mode': 2,
        'ems_fallback': 1, 'ems_relaxation': 0.5, 'ems_slope': 1.0, 'met': None, 'clo': None, 'air_speed': None,
        'air_speed_heating': None}
    # The hook made from the model is that of the function, which those arguments of the feedback do not change
    again = ch.hook_from_model(building)
    assert type(again) is ch.SetSetpointHook and again.kept_arguments() == hook.kept_arguments()
    assert (again.zones, again.method, again.tr_mode) == (hook.zones, 'bisection', 'zone')
    building.saveas(str(tmp_path / 'fallback.idf'))
    assert sf.feedback_zones_of_file(tmp_path / 'fallback.idf') == hs.hook_zones_of_file(tmp_path / 'fallback.idf')
    assert sf.zones_needing_a_hook(hs.hook_zones_of_file(tmp_path / 'fallback.idf'),
                                   sf.feedback_zones_of_file(tmp_path / 'fallback.idf')) == []
    assert ha.hook_arguments_of_file(tmp_path / 'fallback.idf') == kept

    # The same model without the fallback: it has neither its objects nor its arguments, and its zones need the hook
    plain = _new_model(tmp_path, 'plain')
    ch.apply_set_setpoints(plain, 27, 21, output_frequencies=['timestep', 'hourly'], method='bisection',
                           tr_mode='zone')
    assert sf.feedback_zones(plain) == [] and sorted(sf.zones_needing_a_hook(hs.hook_zones(plain), [])) == ZONES
    assert not {'ems_fallback', 'ems_relaxation', 'ems_slope'} & set(ha.hook_arguments(plain))
    assert {name: value for name, value in kept.items() if not name.startswith('ems_')} == ha.hook_arguments(plain)
    for kind in ('EnergyManagementSystem:Program', 'EnergyManagementSystem:Sensor'):
        # The model without the fallback also has the program that tells that the hook is missing
        missing = 1 if kind == 'EnergyManagementSystem:Program' else 0
        assert len(building.idfobjects[kind]) == len(plain.idfobjects[kind]) + len(ZONES) - missing, kind
    assert building.getobject('EnergyManagementSystem:Program', 'WarnMissingHook') is None
    assert plain.getobject('EnergyManagementSystem:Program', 'WarnMissingHook') is not None
    assert not [o for o in plain.idfobjects['Output:Variable'] if str(o.Variable_Name) == PIERCE_SET]

    # Its relaxation and its slope
    other = _new_model(tmp_path, 'other')
    ch.apply_set_setpoints(other, 26.5, 20.5, temperature_range=(12, 38), ems_relaxation=0.4, ems_slope=0.8,
                           **FALLBACK)
    kept = ha.hook_arguments(other)
    assert (kept['ems_fallback'], kept['ems_relaxation'], kept['ems_slope']) == (1, 0.4, 0.8)
    for zone in ZONES:
        assert _program(other, f'SetSETFeedback_{zone}') == sf.program_lines(
            zone, 20.5, 26.5, None, 0.4, 0.8, (12, 38), None, None, activity=f'SET_Act_{zone}',
            setpoints=(f'SET_H_SP_{zone}', f'SET_C_SP_{zone}'))


@needs_idd
def test_the_arguments_of_the_fallback_of_the_set_are_checked_before_the_model_changes(tmp_path):
    building = _new_model(tmp_path, 'model')
    objects = {kind: len(items) for kind, items in building.idfobjects.items() if items}
    comfort_models = [list(people.fieldvalues) for people in building.idfobjects['People']]
    needs = 'it needs the hook that reads them'
    # The SET of the fallback is that of EnergyPlus, with the schedules of the People objects and the mean radiant
    # temperature of each zone: the hook must be the one that reads them
    for arguments, given in (
            (dict(method='bisection', tr_mode='zone', met=1.1), 'not met=1.1'),
            (dict(method='bisection', tr_mode='zone', clo=0.5), 'not clo=0.5'),
            (dict(method='bisection', tr_mode='zone', air_speed=0.1), 'not air_speed=0.1'),
            (dict(method='bisection', tr_mode='zone', air_speed_heating=0.2), 'not air_speed_heating=0.2'),
            (dict(method='bisection'), "not tr_mode='equal_air'"),
            (dict(tr_mode='zone'), "not method='table'"),
            # The defaults of the function are those of the table: all of them in one message
            (dict(met=1.1, clo=0.5, air_speed=0.1),
             "not met=1.1, clo=0.5, air_speed=0.1, method='table', tr_mode='equal_air'")):
        with pytest.raises(ValueError, match=f"{needs} .*, {given}. accim.sim.apmv.set_pmv_input_parameters sets"):
            ch.apply_set_setpoints(building, 27, 21, ems_fallback=True, **arguments)
    for arguments, message in (
            (dict(ems_relaxation=1.5, **FALLBACK), 'ems_relaxation must be greater than 0 and not greater than 1'),
            (dict(ems_relaxation=0, **FALLBACK), 'ems_relaxation must be greater than 0 and not greater than 1'),
            (dict(ems_slope=0, **FALLBACK), 'ems_slope must be greater than 0'),
            (dict(ems_slope='steep', **FALLBACK), 'ems_slope must be a number'),
            # Without the fallback, its arguments are not taken
            (dict(method='bisection', tr_mode='zone', ems_slope=1.2), 'give them with ems_fallback=True'),
            (dict(met=1.1, clo=0.5, air_speed=0.1, ems_relaxation=0.4), 'give them with ems_fallback=True'),
            # The errors of the hook too
            (dict(FALLBACK, temperature_range=(30, 20)), 'temperature_range')):
        with pytest.raises(ValueError, match=message):
            ch.apply_set_setpoints(building, 27, 21, **arguments)
    with pytest.raises(ValueError, match='must be lower than set_cooling_setpoint'):
        ch.apply_set_setpoints(building, 21, 27, **FALLBACK)
    assert {kind: len(items) for kind, items in building.idfobjects.items() if items} == objects
    assert [list(people.fieldvalues) for people in building.idfobjects['People']] == comfort_models
    assert ha.hook_arguments(building) is None
    # The messages of comfort standard 24, whose hook always reads the occupants from the People objects, are kept
    with pytest.raises(ValueError, match="it needs tr_mode='zone'"):
        ch.apply_sun2026_setpoints(building, ems_fallback=True, tr_mode='equal_air')
    with pytest.raises(ValueError, match='it cannot take air_speed_heating'):
        ch.apply_sun2026_setpoints(building, ems_fallback=True, air_speed_heating=0.1)
    assert ha.hook_arguments(building) is None


@needs_idd
def test_the_model_with_the_fallback_is_prepared_without_pythermalcomfort(tmp_path, monkeypatch):
    import sys

    # EnergyPlus alone simulates the model, and neither the function that prepares it nor the one that changes its
    # arguments calculates a SET (the hook by bisection calculates it in the simulations): accim without its extra
    # 'comfort' prepares the model, which runs without the Python API of EnergyPlus too
    monkeypatch.setitem(sys.modules, 'pythermalcomfort', None)
    monkeypatch.setitem(sys.modules, 'pythermalcomfort.models', None)
    building = _new_model(tmp_path, 'model')
    hook = ch.apply_set_setpoints(building, 27, 21, **FALLBACK)
    ch.modify_set_setpoints(building, set_cooling_setpoint=28, ems_slope=0.8)
    kept = ha.hook_arguments(building)
    assert (kept['set_cooling_setpoint'], kept['ems_slope']) == (28, 0.8)
    assert sorted(sf.feedback_zones(building)) == ZONES
    assert ch.hook_from_model(building).set_cooling_setpoint == 28
    # The hook itself needs it for its simulations, in which it calculates the SET
    with pytest.raises(ImportError, match=r'pip install accim\[comfort\]'):
        hook.prepare()
    # And so does the hook of the table, which calculates it when it is made: the fallback is not for it
    with pytest.raises(ImportError, match=r'pip install accim\[comfort\]'):
        ch.apply_set_setpoints(_new_model(tmp_path, 'table'), 27, 21, met=1.1, clo=0.5, air_speed=0.1)


@needs_idd
def test_modify_set_setpoints_writes_the_feedback_of_the_set_again(tmp_path):
    building = _new_model(tmp_path, 'changed')
    ch.apply_set_setpoints(building, 27, 21, **FALLBACK)
    before = {zone: _program(building, f'SetSETFeedback_{zone}') for zone in ZONES}
    # With the same setpoints of the SET, relaxation, slope and range, the same lines
    ch.modify_set_setpoints(building, tolerance_k=0.05, max_iterations=30)
    assert {zone: _program(building, f'SetSETFeedback_{zone}') for zone in ZONES} == before
    ch.modify_set_setpoints(building, set_cooling_setpoint=28.5, ems_relaxation=0.4, ems_slope=1.3,
                            temperature_range=(12, 38))
    # The model prepared with those arguments has the same programs of the feedback, and the same kept arguments
    other = _new_model(tmp_path, 'prepared')
    ch.apply_set_setpoints(other, 28.5, 21, tolerance_k=0.05, max_iterations=30, temperature_range=(12, 38),
                           ems_relaxation=0.4, ems_slope=1.3, **FALLBACK)
    for zone in ZONES:
        assert _program(building, f'SetSETFeedback_{zone}') == _program(other, f'SetSETFeedback_{zone}') != before[zone]
        assert f'set EstimateACST = {zone}_OpT+(28.5-SET_Pierce_{zone})/1.3' in _program(building,
                                                                                         f'SetSETFeedback_{zone}')
        # The program of the zone still runs it once
        assert _program(building, f'RunACCIS_{zone}').count(f'run SetSETFeedback_{zone}') == 1
    assert ha.hook_arguments(building) == ha.hook_arguments(other)
    assert {kind: len(items) for kind, items in building.idfobjects.items() if items} == {
        kind: len(items) for kind, items in other.idfobjects.items() if items}
    # None for the defaults of the fallback and of the range
    ch.modify_set_setpoints(building, ems_relaxation=None, ems_slope=None, temperature_range=None)
    kept = ha.hook_arguments(building)
    assert (kept['ems_relaxation'], kept['ems_slope']) == (sf.DEFAULT_RELAXATION, sf.DEFAULT_SLOPE)
    assert (kept['temperature_low'], kept['temperature_high']) == ch.SET_TEMPERATURE_RANGE
    # The setpoints by their midpoint and the width of their band
    ch.modify_set_setpoints(building, set_midpoint=24, set_band=5)
    kept = ha.hook_arguments(building)
    assert (kept['set_heating_setpoint'], kept['set_cooling_setpoint']) == (21.5, 26.5)
    for zone in ZONES:
        # The outputs of the setpoints of the SET (since 2026-12-23) and the estimates, with the new setpoints
        assert _program(building, f'SetSETFeedback_{zone}')[1:6] == [
            f'set SET_H_SP_{zone} = 21.5', f'set SET_C_SP_{zone} = 26.5',
            f'if SET_Pierce_{zone} > 0 && SET_Act_{zone} > 0',
            f'set EstimateAHST = {zone}_OpT+(21.5-SET_Pierce_{zone})/1.0',
            f'set EstimateACST = {zone}_OpT+(26.5-SET_Pierce_{zone})/1.0']
    # What the model with the fallback cannot take: nothing changes then
    for arguments, message in (({'air_speed_heating': 0.1}, 'it cannot take air_speed_heating'),
                               ({'ems_relaxation': 1.5}, 'ems_relaxation must be greater than 0 and not greater'),
                               ({'ems_slope': 0}, 'ems_slope must be greater than 0'),
                               ({'met': 1.2}, 'whether the hook reads it from the People objects cannot be changed'),
                               ({'ems_fallback': False}, 'cannot change ems_fallback'),
                               ({'tr_mode': 'equal_air'}, 'cannot change tr_mode'),
                               ({'set_heating_setpoint': 30}, 'must be lower')):
        programs = {zone: _program(building, f'SetSETFeedback_{zone}') for zone in ZONES}
        with pytest.raises(ValueError, match=message):
            ch.modify_set_setpoints(building, **arguments)
        assert ha.hook_arguments(building) == kept, arguments
        assert {zone: _program(building, f'SetSETFeedback_{zone}') for zone in ZONES} == programs
    # One argument at a time and without the check of the pair (the modifiers of the parametric module), the programs
    # have the setpoints that the model keeps, also while they cross each other; the hook refuses them when it is made
    ch.modify_set_setpoints(building, check=False, set_heating_setpoint=30)
    kept = ha.hook_arguments(building)
    assert (kept['set_heating_setpoint'], kept['set_cooling_setpoint']) == (30, 26.5)
    assert 'set_midpoint' not in kept and 'set_band' not in kept
    assert _program(building, f'SetSETFeedback_{ZONES[0]}')[4] == (
        f'set EstimateAHST = {ZONES[0]}_OpT+(30.0-SET_Pierce_{ZONES[0]})/1.0')
    assert _program(building, f'SetSETFeedback_{ZONES[0]}')[1] == f'set SET_H_SP_{ZONES[0]} = 30.0'
    with pytest.raises(ValueError, match=r'set_heating_setpoint \(30\) must be lower than set_cooling_setpoint'):
        ch.hook_from_model(building)
    ch.modify_set_setpoints(building, check=False, set_cooling_setpoint=32)
    assert ch.hook_from_model(building).set_cooling_setpoint == 32
    assert _program(building, f'SetSETFeedback_{ZONES[0]}')[1:3] + _program(
        building, f'SetSETFeedback_{ZONES[0]}')[4:6] == [
        f'set SET_H_SP_{ZONES[0]} = 30.0', f'set SET_C_SP_{ZONES[0]} = 32.0',
        f'set EstimateAHST = {ZONES[0]}_OpT+(30.0-SET_Pierce_{ZONES[0]})/1.0',
        f'set EstimateACST = {ZONES[0]}_OpT+(32.0-SET_Pierce_{ZONES[0]})/1.0']
    # A model prepared before 2026-12-23 has not the outputs of the setpoints of the SET: its programs of the feedback
    # are written again without their lines, which would set variables that the model does not declare
    old = _new_model(tmp_path, 'old')
    ch.apply_set_setpoints(old, 27, 21, **FALLBACK)
    names = {f'{prefix}_{zone}' for prefix in ch.SET_SETPOINT_OUTPUTS.values() for zone in ZONES}
    for declaration in list(old.idfobjects['EnergyManagementSystem:GlobalVariable']):
        declared = [str(name) for name in declaration.fieldvalues[1:]]
        if names & set(declared):
            old.removeidfobject(declaration)
            old.newidfobject('EnergyManagementSystem:GlobalVariable',
                             **{f'Erl_Variable_{n}_Name': name
                                for n, name in enumerate([d for d in declared if d not in names], start=1)})
    for output in [o for o in old.idfobjects['EnergyManagementSystem:OutputVariable']
                   if str(o.EMS_Variable_Name) in names]:
        old.removeidfobject(output)
    assert len(names) == 2 * len(ZONES) and not names & {
        str(name) for g in old.idfobjects['EnergyManagementSystem:GlobalVariable'] for name in g.fieldvalues[1:]}
    ch.modify_set_setpoints(old, set_cooling_setpoint=28)
    for zone in ZONES:
        assert _program(old, f'SetSETFeedback_{zone}') == sf.program_lines(
            zone, 21, 28, None, sf.DEFAULT_RELAXATION, sf.DEFAULT_SLOPE, ch.SET_TEMPERATURE_RANGE, None, None,
            activity=f'SET_Act_{zone}')
    # The parameters of the fallback, in a model of the SET without it
    plain = _new_model(tmp_path, 'plain')
    ch.apply_set_setpoints(plain, 27, 21, method='bisection', tr_mode='zone')
    kept = ha.hook_arguments(plain)
    for name in ('ems_relaxation', 'ems_slope'):
        with pytest.raises(ValueError, match=f'{name} is an argument of the fallback of the EMS, which this model '
                                             f'has not'):
            ch.modify_set_setpoints(plain, **{name: 0.8})
    assert ha.hook_arguments(plain) == kept
    # It still takes the air speed of the heating setpoint
    ch.modify_set_setpoints(plain, air_speed_heating=0.1)
    assert ch.hook_from_model(plain).air_speed_heating == 0.1


# EnergyPlus ---------------------------------------------------------------------------------------------------------

def _set_model(folder, begin, end, heating=21, cooling=27, **arguments):
    """The sample model with the ACCIS (full air-conditioning, outputs at timestep frequency) from ``begin`` to ``end``
    ((month, day)), prepared for the setpoints of the SET of the hook that reads the occupants from the People objects
    with the mean radiant temperature of each zone (with the other arguments of ``apply_set_setpoints`` given), saved
    as ``set.idf``; return its path."""
    from accim.sim.accis import add_accis_to_idf, load_idf

    folder.mkdir(parents=True)
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    idf = load_idf(folder / 'model.idf')
    run_period = idf.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = begin
    run_period.End_Month, run_period.End_Day_of_Month = end
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['timestep'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    ch.apply_set_setpoints(idf, cooling, heating, method='bisection', tr_mode='zone', **arguments)
    idf.saveas(str(folder / 'set.idf'))
    (folder / 'model.idf').unlink()
    return folder / 'set.idf'


def _setpoints(frame, zone, kind):
    return frame[next(c for c in frame.columns
                      if c.startswith(f'EMS:Adaptive {kind} Setpoint Temperature_No Tolerance_{zone} ['))]


@needs_energyplus
def test_the_fallback_of_the_ems_of_the_set_in_energyplus(tmp_path, monkeypatch):
    # Measured on 2026-12-29 (EnergyPlus 25.1, pythermalcomfort 4.8.1; the sample model in Seville, 15 to 17 July,
    # setpoints of the SET of 21 and 27 °C, the People objects of the model: 1.06 met, 0.5 clo, 0.137 m/s): the model
    # with the fallback runs with the EMS backend, which gives the results of the backend of the API without the hook,
    # exactly; with the hook that the model keeps, the backend of the API gives those of the model without the
    # fallback, exactly (the hook gives the setpoints first, and the feedback does nothing); and the setpoints of the
    # feedback follow those of the hook: on 16 and 17 July, its cooling setpoints are 0.15 K above them on average
    # (0.22 and 0.23 K in absolute value), its heating setpoints 0.03 and 0.02 K below (0.08 and 0.16 K in absolute
    # value), the operative temperatures within 0.80 K of those of the hook, and the electricity for cooling of the
    # three days 8.8 % below (439.5 against 481.8 MJ), because EnergyPlus sizes the model with the setpoints of the
    # comfort standard of its zones, with cooling loads 10 % smaller than with the hook (with those of the hook, 2.6 %
    # below). In the timesteps with the cooling coil of a zone on in both simulations, its cooling setpoint is 0.06 K
    # below that of the hook on average (0.14 and 0.15 K at most): the SET of EnergyPlus is above that of the hook.
    # Until that day, with the systems sized with an outdoor mean of 0 °C (accim.sim.ems.design_day_mean), they were
    # 0.11 and 0.12 K above, 0.07 and 0.05 K below, 0.12 K below while cooled and 1.0 % above
    measured = {('Block1_Zone1', 'Cooling'): 0.147, ('Block1_Zone1', 'Heating'): -0.034,
                ('Block1_Zone2', 'Cooling'): 0.154, ('Block1_Zone2', 'Heating'): -0.016}
    while_cooled = {'Block1_Zone1': -0.061, 'Block1_Zone2': -0.059}
    from accim.run import run_ep
    from accim.sim.ems.hook_setpoints import MissingHookWarning
    from accim.sim.energyplus_api import run_simulations

    pythermalcomfort_models()
    hooked = _set_model(tmp_path / 'hook', (7, 15), (7, 17))
    model = _set_model(tmp_path / 'fallback', (7, 15), (7, 17), ems_fallback=True)
    shutil.copy(EPW, model.parent / 'Seville.epw')
    # The EMS backend runs it (the folder of the model is the working folder), without an error or a warning
    monkeypatch.chdir(model.parent)
    with warnings.catch_warnings():
        warnings.simplefilter('error', category=UserWarning)
        run_ep(only_accim_idfs=False, confirm=True, energyplus_version='auto', processes=0)
    ems = pd.read_csv(model.parent / 'set[Seville.csv')
    # The backend of the API without the hook, with the hook that the model keeps, and the model without the fallback
    # with its hook: each simulation in its own process
    jobs = [(model, EPW, {'output_directory': tmp_path / 'api', 'output_prefix': 'run'}),
            (model, EPW, {'output_directory': tmp_path / 'both', 'output_prefix': 'run', 'kept_hook': True}),
            (hooked, EPW, {'output_directory': tmp_path / 'hooked', 'output_prefix': 'run', 'kept_hook': True})]
    with warnings.catch_warnings():
        warnings.simplefilter('error', category=MissingHookWarning)
        results = run_simulations(jobs, processes=3)
    for result in results:
        assert result.success, result.error
    api, both, hook = (pd.read_csv(tmp_path / name / 'run.csv') for name in ('api', 'both', 'hooked'))
    pd.testing.assert_frame_equal(api, ems, check_exact=True)
    # The model with the fallback has the outputs of the SET of the Pierce model of its People objects too
    extra = [column for column in both.columns if column not in hook.columns]
    assert len(extra) == len(ZONES) and all(f'{PIERCE_SET} [' in column for column in extra)
    pd.testing.assert_frame_equal(both[list(hook.columns)], hook, check_exact=True)
    # The run period after its first day (the setpoints of the feedback begin with those of the comfort standard of the
    # zones, without the SET of a previous timestep)
    rows = ems['Date/Time'].str.strip().str.startswith(('07/16', '07/17'))
    assert rows.sum() == 2 * 24 * 6
    for zone in ZONES:
        for kind, limit in (('Cooling', 0.35), ('Heating', 0.2)):
            difference = _setpoints(ems, zone, kind)[rows] - _setpoints(hook, zone, kind)[rows]
            assert difference.mean() == pytest.approx(measured[zone, kind], abs=0.01), (zone, kind, difference.mean())
            assert difference.abs().mean() < limit, (zone, kind, difference.abs().mean())
        key = zone.replace('_', ':').upper()
        operative = next(c for c in ems.columns if c.startswith(f'{key}:Zone Operative '))
        assert (ems.loc[rows, operative] - hook.loc[rows, operative]).abs().max() < 0.9
        # The timesteps with the cooling coil of the zone on in both simulations (181 and 175 of the 288)
        coil = next(c for c in ems.columns if c.startswith(f'{key} ') and 'Cooling Coil Total Cooling Rate' in c)
        cooled = rows & (ems[coil] > 0) & (hook[coil] > 0)
        assert cooled.sum() > 150
        difference = (_setpoints(ems, zone, 'Cooling') - _setpoints(hook, zone, 'Cooling'))[cooled]
        assert difference.mean() == pytest.approx(while_cooled[zone], abs=0.01), (zone, difference.mean())
        assert difference.abs().max() < 0.3, (zone, difference.abs().max())
        # The SET that the model reports is that of EnergyPlus of the previous timestep; that of the hook, its own
        pierce = next(c for c in ems.columns if f'{PIERCE_SET} [' in c and key in c)
        reported = next(c for c in ems.columns if c.startswith(f'EMS:SET_{zone} ['))
        np.testing.assert_allclose(ems[reported].iloc[1:].to_numpy(), ems[pierce].shift(1).iloc[1:].to_numpy(),
                                   atol=1e-6)
        # No hook ran in the simulation of the EMS backend (the relative humidity that it would have read is 0)
        assert (ems[next(c for c in ems.columns if c.startswith(f'EMS:HookRH_{zone} ['))] == 0).all()
        assert (hook[next(c for c in hook.columns if c.startswith(f'EMS:HookRH_{zone} ['))].iloc[1:] > 0).all()
        # The outputs of the setpoints of the SET (since 2026-12-23) are the two numbers of the model in every
        # timestep of the run period, the first one too: those that the feedback sets, without a hook (EnergyPlus
        # alone), and those that the hook sets, with the fallback in the model or without it
        for frame in (ems, both, hook):
            for name, value in (('SET Heating Setpoint', 21.0), ('SET Cooling Setpoint', 27.0)):
                assert set(frame[next(c for c in frame.columns if c.startswith(f'EMS:{name}_{zone} [C]'))]) == {value}
    cooling = next(c for c in ems.columns if c.startswith('Cooling:Electricity'))
    assert ems[cooling].sum() / hook[cooling].sum() == pytest.approx(0.912, abs=0.005)


@needs_energyplus
def test_the_slope_of_the_fallback_of_the_set_in_winter(tmp_path):
    # Measured on 2026-12-29 (as above, 8 to 10 January, with the 1.0 clo of the People objects of the model in
    # winter): the zones float between the setpoints most of the time, far from the heating one, which is then an
    # extrapolation with the slope. With the default slope (1.0), on 9 and 10 January the heating setpoints of the
    # feedback are 1.0 K above those of the hook on average, and its cooling setpoints 0.6 K below; with a slope of
    # 0.78 K per K (ems_slope), 0.08 and 0.07 K below and within 0.01 K
    measured = {(1.0, 'Block1_Zone1', 'Cooling'): -0.620, (1.0, 'Block1_Zone1', 'Heating'): 0.989,
                (1.0, 'Block1_Zone2', 'Cooling'): -0.613, (1.0, 'Block1_Zone2', 'Heating'): 1.019,
                (0.78, 'Block1_Zone1', 'Cooling'): 0.003, (0.78, 'Block1_Zone1', 'Heating'): -0.081,
                (0.78, 'Block1_Zone2', 'Cooling'): -0.011, (0.78, 'Block1_Zone2', 'Heating'): -0.072}
    from accim.sim.energyplus_api import run_simulations

    pythermalcomfort_models()
    paths = {'hook': _set_model(tmp_path / 'hook', (1, 8), (1, 10)),
             1.0: _set_model(tmp_path / 'default', (1, 8), (1, 10), ems_fallback=True),
             0.78: _set_model(tmp_path / 'slope', (1, 8), (1, 10), ems_fallback=True, ems_slope=0.78)}
    jobs = [(path, EPW, {'output_directory': path.parent / 'out', 'output_prefix': 'run', 'kept_hook': name == 'hook'})
            for name, path in paths.items()]
    results = run_simulations(jobs, processes=3)
    for result in results:
        assert result.success, result.error
    frames = {name: pd.read_csv(path.parent / 'out' / 'run.csv') for name, path in paths.items()}
    rows = frames['hook']['Date/Time'].str.strip().str.startswith(('01/09', '01/10'))
    assert rows.sum() == 2 * 24 * 6
    for slope in (1.0, 0.78):
        for zone in ZONES:
            for kind in ('Cooling', 'Heating'):
                difference = _setpoints(frames[slope], zone, kind)[rows] - _setpoints(frames['hook'], zone, kind)[rows]
                assert difference.mean() == pytest.approx(measured[slope, zone, kind], abs=0.02), (
                    slope, zone, kind, difference.mean())
                # With the slope of the clothing of winter, both setpoints follow those of the hook
                assert difference.abs().mean() < (0.25 if slope == 0.78 else 1.2), (slope, zone, kind)


_OLDER_VERSION_SCRIPT = """
import os, shutil, sys, warnings
from pathlib import Path
from accim.run import run_ep
from accim.sim import comfort_hooks as ch
from accim.sim.accis import add_accis_to_idf, load_idf
folder, sample, epw = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
shutil.copy(sample, folder / 'model.idf')
shutil.copy(epw, folder / 'Seville.epw')
idf = load_idf(folder / 'model.idf')
run_period = idf.idfobjects['RunPeriod'][0]
run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
run_period.End_Month, run_period.End_Day_of_Month = 7, 16
with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    add_accis_to_idf(idf, script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                     output_type='standard', output_frequencies=['timestep'], keep_existing_outputs=False,
                     setpoint_type='temperature', verbose=False)
ch.apply_set_setpoints(idf, 27, 21, method='bisection', tr_mode='zone', ems_fallback=True)
idf.saveas(str(folder / 'set.idf'))
(folder / 'model.idf').unlink()
os.chdir(folder)
# The EMS backend runs the model, without the error or the warning of the models that need a hook
with warnings.catch_warnings():
    warnings.simplefilter('error', category=UserWarning)
    run_ep(only_accim_idfs=False, confirm=True, energyplus_version='auto', processes=0)
"""


def test_the_fallback_of_the_set_with_an_energyplus_version_before_24_2(tmp_path):
    # The Python API of the EnergyPlus versions before 24.2 cannot run the hooks, so their models had no setpoints of
    # the SET; with the fallback, EnergyPlus runs them alone. Tried on 2026-12-29 with the sample model of EnergyPlus
    # 9.6 (15 and 16 July in Seville, setpoints of the SET of 21 and 27 °C): EnergyPlus 9.6 runs it with the EMS backend
    # of run_ep; the cooling setpoints of 16 July go from 26.6 to 27.5 °C and from 26.4 to 27.5 °C; and with the
    # cooling coils on, the feedback stays at its fixed point, where the SET of the occupants at the cooling setpoint
    # (that of EnergyPlus of the timestep, plus the slope times the distance of the operative temperature to the
    # setpoint) is the setpoint of the SET, within 0.11 K. In a new Python session: eppy reads all the models of a
    # session with one IDD
    import os
    import subprocess
    import sys

    from accim.energyplus import find_energyplus

    from .test_comfort_hooks import REPO

    sample = SAMPLE_IDF.with_name('TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V960.idf')
    if find_energyplus('9.6', required=False) is None or not (sample.exists() and EPW.exists()):
        pytest.skip('needs EnergyPlus 9.6 and the sample files of the repository')
    pythonpath = [str(REPO)] + ([os.environ['PYTHONPATH']] if os.environ.get('PYTHONPATH') else [])
    result = subprocess.run([sys.executable, '-c', _OLDER_VERSION_SCRIPT, str(tmp_path), str(sample), str(EPW)],
                            capture_output=True, text=True, timeout=900,
                            env=dict(os.environ, PYTHONPATH=os.pathsep.join(pythonpath)))
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    report = (tmp_path / 'set[Seville.err').read_text(errors='replace')
    assert report.startswith('Program Version,EnergyPlus, Version 9.6.0')
    assert 'EnergyPlus Completed Successfully' in report and '; 0 Severe Errors; Elapsed' in report
    frame = pd.read_csv(tmp_path / 'set[Seville.csv')
    rows = frame['Date/Time'].str.strip().str.startswith('07/16')
    assert rows.sum() == 24 * 6
    for zone in ZONES:
        key = zone.replace('_', ':').upper()
        pierce = frame[next(c for c in frame.columns if f'{PIERCE_SET} [' in c and key in c)]
        reported = frame[next(c for c in frame.columns if c.startswith(f'EMS:SET_{zone} ['))]
        np.testing.assert_allclose(reported.iloc[1:].to_numpy(), pierce.shift(1).iloc[1:].to_numpy(), atol=1e-6)
        # No hook ran
        assert (frame[next(c for c in frame.columns if c.startswith(f'EMS:HookRH_{zone} ['))] == 0).all()
        cooling, heating = _setpoints(frame, zone, 'Cooling'), _setpoints(frame, zone, 'Heating')
        assert 26.2 < cooling[rows].min() < 26.7 and 27.3 < cooling[rows].max() < 27.7
        np.testing.assert_allclose((cooling - heating)[rows].to_numpy(), 6.0, atol=1e-6)
        # The timesteps of 16 July with the cooling coil of the zone on, as in the six timesteps before them
        coil = frame[next(c for c in frame.columns
                          if c.startswith(f'{key} ') and 'Cooling Coil Total Cooling Rate' in c)]
        steady = rows & (coil.rolling(7).min() > 0)
        assert steady.sum() > 60
        operative = frame[next(c for c in frame.columns if c.startswith(f'{key}:Zone Operative '))]
        at_the_setpoint = (pierce + (cooling - operative))[steady]
        assert (at_the_setpoint - 27).abs().max() < 0.2, (zone, (at_the_setpoint - 27).abs().max())
