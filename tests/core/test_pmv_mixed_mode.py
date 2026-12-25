"""Tests of the mixed mode of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`, asked by the author
on 2026-12-24): its arguments; the lines of the program of a zone in the Erl interpreter of accim, step by step, with
the coils of the VRF systems of accim and with the load to the setpoints, with the changeover and without it; the
models that the functions of the setpoints write; and, with EnergyPlus, that no timestep has a window open and a coil
with load, with both backends."""
import itertools
import shutil
import subprocess
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from accim.sim import pmv_mixed_mode as mm

from .test_pmv_index import SAMPLE_EPW, SAMPLE_IDF, ZONES, _energyplus_with_api, _erl, _model, _programs

STEP = 1 / 6
WINDOWS = ['VentOpenFact_W1', 'VentOpenFact_W2']
#: The setpoints of the index of the zone of the programs (with their tolerances), as apply_<index>_<zone> sets them,
#: and the PMV setpoints that it gives to the thermostat
LOW, HIGH = -0.4, 0.4
PMV_LOW, PMV_HIGH = -0.45, 0.36
#: What a timestep returns: the opening factor of each window, the PMV setpoints and the air temperature setpoints of
#: the thermostat (None is Null: those of the thermostat), and the ventilation hours
CLOSED = (0.0, 0.0, PMV_LOW, PMV_HIGH, None, None, 0.0)


def _opened(factor=1.0):
    return (factor, factor, -100.0, 100.0, -100.0, 100.0, STEP)


def _zone(load=False, changeover=False, index='aPMV'):
    """The interpreter of the program of a zone 'Z' with two windows, with the state of its changeover at 0 (as
    init_mixed_mode leaves it)."""
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs

    programs = {'Zone': mm.program_lines(index, 'Z', WINDOWS, load=load, changeover=changeover)}
    names = set().union(*variables_in_programs(programs).values())
    actuators = [name for name in names if name.upper().endswith('_ACT_Z') or name.upper().startswith('VENTOPENFACT_')]
    erl = ErlProgramSet(programs, global_variables=names, actuators=actuators)
    erl.strict = True
    for line in mm.init_program_lines(['Z']) if changeover else []:
        erl.set(line.split()[1], 0.0)
    return erl


def _timestep(erl, index, operative=25.0, outdoor=20.0, cooling=0.0, heating=0.0, occupants=2.0, wind=3.0,
              design_day=0.0, mode=1.0, low=LOW, high=HIGH, offset=0.0, minimum_outdoor=-50.0, maximum_wind=50.0,
              widest=6.0, narrowest=1.0, minimum_factor=0.25, step=STEP, volume=300.0, difference=2.0, lock=60.0,
              trial=20.0, tolerance=0.1, air_changes=0.0, name='aPMV'):
    """Run the program of the zone for a timestep, after apply_<index>_<zone> gave the thermostat its PMV setpoints.
    The cooling and the heating are those of the coils of the VRF system, and the load to the setpoints of the
    thermostat of another HVAC system."""
    values = {
        'CoolCoil_Z': cooling, 'HeatCoil_Z': heating, 'LoadToSetpoint_Z': heating - cooling, 'OpT_Z': operative,
        'OutT_Z': outdoor, 'WindSpeed_Z': wind, 'People_Occupant_Count_Z': occupants, 'DesignDay': design_day,
        f'{name}_Z': index, f'{name}_H_SP_Z': low, f'{name}_C_SP_Z': high, 'mixed_mode_Z': mode,
        'vent_sp_offset_Z': offset, 'min_outdoor_temp_Z': minimum_outdoor, 'max_wind_speed_Z': maximum_wind,
        'vof_max_temp_diff_Z': widest, 'vof_min_temp_diff_Z': narrowest, 'vof_min_Z': minimum_factor,
        'ZoneTimeStep': step, 'mm_air_volume_Z': volume, 'changeover_temp_diff_Z': difference,
        'changeover_lock_time_Z': lock, 'changeover_trial_time_Z': trial, 'changeover_trial_tol_Z': tolerance,
        'changeover_max_ach_Z': air_changes,
        'PMV_H_SP_act_Z': PMV_LOW, 'PMV_C_SP_act_Z': PMV_HIGH, 'Air_H_SP_act_Z': 7.0, 'Air_C_SP_act_Z': 7.0,
    }
    for variable, value in values.items():
        if variable.upper() in erl.global_names:
            erl.set(variable, value)
    erl.run('Zone')
    return (erl.get(WINDOWS[0]), erl.get(WINDOWS[1]), erl.get('PMV_H_SP_act_Z'), erl.get('PMV_C_SP_act_Z'),
            erl.get('Air_H_SP_act_Z'), erl.get('Air_C_SP_act_Z'), erl.get('vent_hours_Z'))


def test_the_arguments_of_the_mixed_mode():
    assert mm.ARGUMENTS == ('ventilation_setpoint_offset', 'min_outdoor_temp', 'max_wind_speed',
                            'opening_factor_max_temp_diff', 'opening_factor_min_temp_diff', 'min_opening_factor')
    assert mm.CHANGEOVER_ARGUMENTS == ('changeover_temp_diff', 'changeover_lock_time', 'changeover_trial_time',
                                       'changeover_trial_tolerance', 'changeover_max_air_changes')
    # No limit of the outdoor temperature nor of the wind speed, and the opening factor of the ACCIS, as AddAccis; no
    # changeover, and those of the changeover of the ACCIS but the tolerance of the trial, on the scale of the index
    assert mm.DEFAULTS == dict(
        ventilation_setpoint_offset=0, min_outdoor_temp=-50, max_wind_speed=50, opening_factor_max_temp_diff=6,
        opening_factor_min_temp_diff=1, min_opening_factor=0.25, changeover_temp_diff=None, changeover_lock_time=60,
        changeover_trial_time=20, changeover_trial_tolerance=0.1, changeover_max_air_changes=0)
    assert [item.variable for item in mm.INPUTS] == [
        'mixed_mode', 'vent_sp_offset', 'min_outdoor_temp', 'max_wind_speed', 'vof_max_temp_diff', 'vof_min_temp_diff',
        'vof_min', 'changeover_temp_diff', 'changeover_lock_time', 'changeover_trial_time', 'changeover_trial_tol',
        'changeover_max_ach']

    mm.check_arguments({})
    mm.check_arguments(dict(mm.DEFAULTS, mixed_mode=True, changeover_temp_diff=0))
    mm.check_arguments({'ventilation_setpoint_offset': -0.3, 'min_outdoor_temp': -12.5, 'mixed_mode': 0})
    for name in mm.ARGUMENTS + mm.CHANGEOVER_ARGUMENTS:
        for wrong in ('2', True, float('nan'), float('inf')):
            with pytest.raises(ValueError, match=name):
                mm.check_arguments({name: wrong})
    for name in set(mm.ARGUMENTS + mm.CHANGEOVER_ARGUMENTS) - {'ventilation_setpoint_offset', 'min_outdoor_temp'}:
        with pytest.raises(ValueError, match=f'{name} must be 0 or more'):
            mm.check_arguments({name: -0.1})
    with pytest.raises(ValueError, match=r"min_opening_factor must be 1 or less \(zone 'Office'\)"):
        mm.check_arguments({'min_opening_factor': 1.2}, 'Office')
    with pytest.raises(ValueError, match='opening_factor_max_temp_diff .* must not be below'):
        mm.check_arguments({'opening_factor_max_temp_diff': 2, 'opening_factor_min_temp_diff': 3})
    with pytest.raises(ValueError, match='mixed_mode must be True or False'):
        mm.check_arguments({'mixed_mode': 2})
    with pytest.raises(ValueError, match="'hvac_mode' is not an argument of the mixed mode"):
        mm.check_arguments({'hvac_mode': 2})


def test_the_arguments_of_a_call():
    keys = ['A', 'B']
    arguments = dict(mm.DEFAULTS)
    assert mm.check_call(False, arguments, keys) == arguments and mm.check_call(True, arguments, keys) == arguments
    with pytest.raises(ValueError, match='mixed_mode must be True or False, not 1'):
        mm.check_call(1, arguments, keys)
    # The changeover is of the mixed mode
    with pytest.raises(ValueError, match='changeover_temp_diff .* needs mixed_mode=True'):
        mm.check_call(False, dict(arguments, changeover_temp_diff=2), keys)
    with pytest.raises(ValueError, match='changeover_temp_diff .* needs mixed_mode=True'):
        mm.check_call(False, dict(arguments, changeover_temp_diff={'B': 2}), keys)
    # The other arguments of the changeover without it are not used
    with pytest.warns(UserWarning, match=r"\['changeover_lock_time'\] are arguments of the changeover"):
        mm.check_call(True, dict(arguments, changeover_lock_time=30), keys)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        mm.check_call(True, dict(arguments, changeover_lock_time=30, changeover_temp_diff={'A': 1}), keys)
        # (None is the default of an argument: it is not one that was given)
        mm.check_call(True, dict(arguments, changeover_lock_time=None, changeover_max_air_changes=None), keys)
    # Each argument, a number or a dictionary by zone, whose values are checked with the name of their zone
    with pytest.raises(ValueError, match=r"max_wind_speed must be 0 or more \(zone 'B'\)"):
        mm.check_call(True, dict(arguments, max_wind_speed={'B': -1}), keys)
    with pytest.raises(ValueError, match=r"opening_factor_max_temp_diff \(6\) must not be below .* \(zone 'A'\)"):
        mm.check_call(True, dict(arguments, opening_factor_min_temp_diff={'A': 8}), keys)
    with pytest.warns(UserWarning, match=r"keys in 'min_outdoor_temp' were not found in the model .*\['C'\]"):
        checked = mm.check_call(True, dict(arguments, min_outdoor_temp={'C': 12, 'A': 10}), keys)
    # ... which it gives back without them, so that they are told of once
    assert checked == dict(arguments, min_outdoor_temp={'A': 10})

    # The zones missing in a dictionary take the default of the argument; those of the changeover, no changeover
    by_zone = mm._zone_arguments(dict(arguments, min_outdoor_temp={'A': 12}, changeover_temp_diff={'B': 1.5}), keys)
    assert (by_zone['A']['min_outdoor_temp'], by_zone['B']['min_outdoor_temp']) == (12, -50)
    assert (by_zone['A']['changeover_temp_diff'], by_zone['B']['changeover_temp_diff']) == (None, 1.5)
    assert mm._input_lines('A', by_zone['A']) == [
        'set mixed_mode_A = 1', 'set vent_sp_offset_A = 0', 'set min_outdoor_temp_A = 12', 'set max_wind_speed_A = 50',
        'set vof_max_temp_diff_A = 6', 'set vof_min_temp_diff_A = 1', 'set vof_min_A = 0.25']
    assert mm._input_lines('B', dict(by_zone['B'], mixed_mode=0))[:1] + mm._input_lines('B', by_zone['B'])[7:] == [
        'set mixed_mode_B = 0', 'set changeover_temp_diff_B = 1.5', 'set changeover_lock_time_B = 60',
        'set changeover_trial_time_B = 20', 'set changeover_trial_tol_B = 0.1', 'set changeover_max_ach_B = 0']


@pytest.mark.parametrize('load, changeover', list(itertools.product([False, True], repeat=2)))
def test_the_lines_of_the_program_of_a_zone(load, changeover):
    lines = mm.program_lines('ePMV', 'Z', WINDOWS, load=load, changeover=changeover, design_day='DesignDay_2')
    # What the HVAC system did: its coils, or the load to the setpoints of its thermostat
    assert ('set load_read_Z = LoadToSetpoint_Z' in lines) == load
    assert ('set cool_coil_read_Z = CoolCoil_Z' in lines) == (not load)
    # The index of the zone and its setpoints are those of the programs of the index
    for line in ('set mm_low = ePMV_H_SP_Z', 'set mm_high = ePMV_C_SP_Z', 'set mm_index = ePMV_Z',
                 'set ePMV_V_SP_Z = mm_mid + vent_sp_offset_Z'):
        assert line in lines
    assert 'if (mixed_mode_Z == 1) && (People_Occupant_Count_Z > 0) && (DesignDay_2 == 0)' in lines
    # Each window gets the opening factor of its zone, and the thermostat has no setpoints while it is above 0
    position = lines.index('if vent_open_factor_Z > 0')
    assert lines[position - 2:position] == [f'set {window} = vent_open_factor_Z' for window in WINDOWS]
    assert lines[position + 1:] == [
        'set PMV_H_SP_act_Z = -100', 'set PMV_C_SP_act_Z = 100', 'set Air_H_SP_act_Z = -100',
        'set Air_C_SP_act_Z = 100', 'set vent_hours_Z = ZoneTimeStep', 'else', 'set Air_H_SP_act_Z = Null',
        'set Air_C_SP_act_Z = Null', 'set vent_hours_Z = 0', 'endif']
    # The lines of the changeover, only with it
    assert any('changeover' in line or 'mm_lock' in line or 'mm_trial' in line for line in lines) == changeover
    assert len(lines) == len(mm.program_lines('ePMV', 'Z', WINDOWS, load=load)) + (30 if changeover else 0)
    # EnergyPlus allows five levels of nested IF blocks
    depth = most = 0
    for line in lines:
        word = line.split()[0].lower()
        depth += (word == 'if') - (word == 'endif')
        most = max(most, depth)
    assert depth == 0 and most == (5 if changeover else 2)
    assert mm.init_program_lines(['A', 'B']) == [f'set {name}_{zone} = 0' for zone in 'AB' for name in mm.STATE]


@pytest.mark.parametrize('load', [False, True])
def test_the_windows_open_with_the_hvac_system_off_and_the_index_between_its_setpoints(load):
    erl = _zone(load)
    # Above the ventilation setpoint (the middle of the setpoints, 0) and below the cooling setpoint, with the outdoor
    # air 5 K cooler: open by the opening factor of that difference, and the thermostat without setpoints
    factor = 1 - 0.75 * (5 - 1) / (6 - 1)
    assert _timestep(erl, 0.2) == pytest.approx(_opened(factor))
    assert erl.get('aPMV_V_SP_Z') == 0 and erl.get('vent_open_factor_Z') == pytest.approx(factor)
    # Each condition that fails keeps them closed, with the setpoints that the thermostat had and its own air
    # temperature setpoints (Null)
    for changed in (dict(index=0.0), dict(index=-0.2), dict(index=0.4), dict(index=0.7), dict(cooling=500.0),
                    dict(heating=500.0), dict(occupants=0.0), dict(design_day=1.0), dict(mode=0.0),
                    dict(outdoor=25.0), dict(outdoor=26.0), dict(minimum_outdoor=20.0), dict(minimum_outdoor=22.0),
                    dict(wind=6.0, maximum_wind=5.0)):
        arguments = dict(index=0.2)
        arguments.update(changed)
        assert _timestep(erl, **arguments) == CLOSED, changed
    # At the limits that are part of the open range
    assert _timestep(erl, 0.2, wind=5.0, maximum_wind=5.0) == pytest.approx(_opened(factor))
    assert _timestep(erl, 0.2, minimum_outdoor=19.99) == pytest.approx(_opened(factor))
    # The ventilation setpoint moves with its offset, and with the setpoints of the index
    assert _timestep(erl, 0.2, offset=0.25) == CLOSED and erl.get('aPMV_V_SP_Z') == 0.25
    assert _timestep(erl, -0.3, offset=-0.35) == pytest.approx(_opened(factor))
    assert _timestep(erl, 0.2, low=-0.2, high=0.7) == CLOSED and erl.get('aPMV_V_SP_Z') == pytest.approx(0.25)
    assert _timestep(erl, 0.6, low=-0.2, high=0.7) == pytest.approx(_opened(factor))


def test_the_setpoints_that_the_thermostat_follows_are_neutral_at_most():
    # A cooling setpoint below 0, or a heating one above it, is 0 in the thermostat (apply_<index>_<zone>): the
    # windows are compared with it
    erl = _zone()
    assert _timestep(erl, -0.1, low=-0.6, high=-0.2) == pytest.approx(_opened(0.4))
    assert erl.get('aPMV_V_SP_Z') == pytest.approx(-0.3)
    assert _timestep(erl, 0.0, low=-0.6, high=-0.2) == CLOSED
    assert _timestep(erl, 0.3, low=0.2, high=0.6) == CLOSED and erl.get('aPMV_V_SP_Z') == pytest.approx(0.3)
    assert _timestep(erl, 0.35, low=0.2, high=0.6) == pytest.approx(_opened(0.4))


def test_the_opening_factor_by_the_temperature_difference():
    erl = _zone()
    # Fully open up to the narrowest difference, the minimum factor from the widest one, and a line between them
    for cooler, factor in ((0.5, 1.0), (1.0, 1.0), (2.0, 0.85), (3.5, 0.625), (6.0, 0.25), (15.0, 0.25)):
        assert _timestep(erl, 0.2, operative=25.0, outdoor=25.0 - cooler) == pytest.approx(_opened(factor)), cooler
    # A minimum factor of 1 opens them fully in every case, and the same difference in both arguments is a step
    assert _timestep(erl, 0.2, outdoor=5.0, minimum_factor=1.0) == pytest.approx(_opened(1.0))
    assert _timestep(erl, 0.2, outdoor=22.1, widest=3.0, narrowest=3.0) == pytest.approx(_opened(1.0))
    assert _timestep(erl, 0.2, outdoor=22.0, widest=3.0, narrowest=3.0) == pytest.approx(_opened(0.25))
    # With a minimum factor of 0, the windows that the rule has open are shut from the widest difference: the zone
    # has then its setpoints, as with its windows closed
    assert _timestep(erl, 0.2, outdoor=19.0, minimum_factor=0.0) == CLOSED
    assert _timestep(erl, 0.2, outdoor=22.0, minimum_factor=0.0) == pytest.approx(_opened(0.6))


def test_the_changeover_step_by_step():
    erl = _zone(changeover=True)
    # 1. The coil cools and the outdoor air is 3 K cooler: the windows open although it had load, with the index up
    # to the tolerance above the cooling setpoint, and the cooling stops
    assert _timestep(erl, 0.45, operative=26.0, outdoor=23.0, cooling=900.0) == pytest.approx(_opened(0.7))
    assert (erl.get('mm_trial_Z'), erl.get('mm_lock_Z'), erl.get('mm_open_Z')) == (2, 0, 1)
    # 2 and 3. The trial: for 20 minutes they stay open with the index up to that tolerance above it
    assert _timestep(erl, 0.48, operative=26.0, outdoor=23.0) == pytest.approx(_opened(0.7))
    assert _timestep(erl, 0.46, operative=26.0, outdoor=23.0) == pytest.approx(_opened(0.7))
    assert erl.get('mm_trial_Z') == 0
    # 4. After it, below the cooling setpoint, as in any other opening
    assert _timestep(erl, 0.39, operative=26.0, outdoor=23.0) == pytest.approx(_opened(0.7))
    # 5. They could not keep the zone below it: closed, the thermostat has its setpoints again, and the lock is set
    assert _timestep(erl, 0.41, operative=26.0, outdoor=23.0) == CLOSED
    assert (erl.get('mm_lock_Z'), erl.get('mm_open_Z')) == (6, 0)
    # 6 to 10. No changeover while the lock lasts, although the coil cools with the outdoor air cooler
    for left in (5, 4, 3, 2, 1):
        assert _timestep(erl, 0.42, operative=26.0, outdoor=22.0, cooling=900.0) == CLOSED
        assert erl.get('mm_lock_Z') == left
    # 11. The lock ends in this timestep: the next changeover
    assert _timestep(erl, 0.42, operative=26.0, outdoor=22.0, cooling=900.0) == pytest.approx(_opened(0.55))
    assert (erl.get('mm_lock_Z'), erl.get('mm_trial_Z')) == (0, 2)


def test_the_conditions_of_the_changeover():
    def first(**arguments):
        return _timestep(_zone(changeover=True), **dict(dict(index=0.42, operative=26.0, outdoor=23.0, cooling=900.0),
                                                        **arguments))

    assert first() == pytest.approx(_opened(0.7))
    # The outdoor air is not cooler by the difference, the coil heats too, or did not work; the index is above the
    # tolerance of the trial, or not above the ventilation setpoint; nobody is in the zone; a design day; no mixed mode
    for changed in (dict(difference=3.5), dict(heating=100.0), dict(index=0.5), dict(index=0.51), dict(index=0.0),
                    dict(occupants=0.0), dict(design_day=1.0), dict(mode=0.0), dict(minimum_outdoor=23.0),
                    dict(wind=8.0, maximum_wind=7.0)):
        assert first(**changed) == CLOSED, changed
    # A coil that did not work is the rule without the changeover: open below the cooling setpoint only
    assert first(cooling=0.0, index=0.39) == pytest.approx(_opened(0.7)) and first(cooling=0.0) == CLOSED
    assert first(difference=3.0) == pytest.approx(_opened(0.7)) and first(tolerance=0.0) == CLOSED
    # The condition on the load: 10 air changes of 300 m3 of air 3 K cooler take 10*1206*3*300/3600 = 3015 W
    assert first(air_changes=10.0, cooling=3015.0) == pytest.approx(_opened(0.7))
    assert first(air_changes=10.0, cooling=3016.0) == CLOSED
    assert first(air_changes=10.0, cooling=3016.0, volume=301.0) == pytest.approx(_opened(0.7))
    # No changeover to windows that an opening factor of 0 would shut, and no trial then
    erl = _zone(changeover=True)
    assert _timestep(erl, 0.42, operative=26.0, outdoor=19.0, cooling=900.0, minimum_factor=0.0) == CLOSED
    assert erl.get('mm_trial_Z') == 0
    # The times are rounded to whole timesteps: 20 minutes are one timestep of 15, and a lock of 0 is none
    erl = _zone(changeover=True)
    _timestep(erl, 0.42, operative=26.0, outdoor=23.0, cooling=900.0, step=0.25)
    assert erl.get('mm_trial_Z') == 1
    erl = _zone(changeover=True)
    _timestep(erl, 0.3, operative=26.0, outdoor=23.0, lock=0.0)
    assert _timestep(erl, 0.45, operative=26.0, outdoor=23.0, lock=0.0) == CLOSED and erl.get('mm_lock_Z') == 0
    assert _timestep(erl, 0.45, operative=26.0, outdoor=23.0, cooling=500.0, lock=0.0) == pytest.approx(_opened(0.7))


def test_the_changeover_with_the_load_to_the_setpoints():
    # With another HVAC system, the cooling is the load to the cooling setpoint that its thermostat asked for
    erl = _zone(load=True, changeover=True)
    assert _timestep(erl, 0.42, operative=26.0, outdoor=23.0, heating=300.0) == CLOSED
    assert _timestep(erl, 0.42, operative=26.0, outdoor=23.0, cooling=300.0) == pytest.approx(_opened(0.7))
    assert erl.get('load_read_Z') == -300.0


def test_out_of_the_changeover_the_rule_is_that_without_it():
    # With a difference that the outdoor air never reaches, the program with the changeover gives what that without
    # it gives, in every combination of the conditions
    with_it, without = _zone(changeover=True), _zone()
    cases = itertools.product((-0.2, 0.1, 0.39, 0.45), (22.0, 25.0, 27.0), (0.0, 400.0), (0.0, 400.0), (0.0, 2.0),
                              (0.0, 1.0), (0.0, 1.0))
    for index, outdoor, cooling, heating, occupants, design_day, mode in cases:
        arguments = dict(index=index, outdoor=outdoor, cooling=cooling, heating=heating, occupants=occupants,
                         design_day=design_day, mode=mode)
        assert _timestep(with_it, difference=40.0, **arguments) == _timestep(without, **arguments), arguments


@pytest.mark.parametrize('load, changeover', list(itertools.product([False, True], repeat=2)))
def test_check_2_expects_what_the_program_gives(load, changeover):
    # The opening factor that check 2 of verify_accim_simulation expects from the values that the program reports is
    # that of the program itself, in a thousand timesteps in a row of random values near its limits
    from accim.utils.verification import _pmv_mixed_mode_opening

    random = np.random.default_rng(20261224 + 2 * load + changeover)
    count = 1000
    inputs = dict(mixed_mode=1.0, ventilation_setpoint_offset=0.05, min_outdoor_temp=18.0, max_wind_speed=6.0,
                  opening_factor_max_temp_diff=5.0, opening_factor_min_temp_diff=1.5, min_opening_factor=0.0,
                  changeover_temp_diff=2.0, changeover_lock_time=30.0, changeover_trial_time=20.0,
                  changeover_trial_tolerance=0.1, changeover_max_air_changes=8.0)
    values = dict(
        index=random.choice([-0.2, 0.06, 0.2, 0.39, 0.41, 0.45, 0.52], count), low=np.full(count, LOW),
        high=np.full(count, HIGH), operative=random.choice([24.0, 25.0, 26.0], count),
        outdoor=random.choice([17.0, 19.5, 21.0, 23.0, 24.5, 27.0], count),
        wind=random.choice([2.0, 6.0, 7.0], count), occupied=random.choice([0.0, STEP], count, p=[0.1, 0.9]),
        design_day=random.choice([0.0, 1.0], count, p=[0.95, 0.05]))
    cooling = random.choice([0.0, 400.0, 2500.0], count, p=[0.5, 0.35, 0.15])
    heating = random.choice([0.0, 300.0], count, p=[0.9, 0.1])
    values['hvac_off'] = (heating - cooling == 0) if load else ((cooling == 0) & (heating == 0))
    cooled = np.clip(cooling - heating, 0, None) if load else np.where(heating > 0, 0.0, cooling)

    erl = _zone(load, changeover)
    given, setpoints = [], []
    for row in range(count):
        result = _timestep(erl, values['index'][row], operative=values['operative'][row],
                           outdoor=values['outdoor'][row], cooling=cooling[row], heating=heating[row],
                           occupants=values['occupied'][row] * 12, wind=values['wind'][row],
                           design_day=values['design_day'][row], offset=0.05, minimum_outdoor=18.0,
                           maximum_wind=6.0, widest=5.0, narrowest=1.5, minimum_factor=0.0, difference=2.0, lock=30.0,
                           trial=20.0, tolerance=0.1, air_changes=8.0, volume=250.0)
        given.append(result[0])
        setpoints.append(erl.get('aPMV_V_SP_Z'))
    given = np.array(given)
    state = None
    if changeover:
        # A run without warm-up days: the state is known from its first timestep
        starts = np.zeros(count, dtype=bool)
        state = dict(cooled=cooled, step=10.0, volume=250.0, starts=starts, found=given)
    expected, setpoint = _pmv_mixed_mode_opening(values, inputs, state)
    assert np.allclose(setpoint, setpoints)
    assert np.isfinite(expected).all() and np.allclose(expected, given)
    # Open, closed, and shut by an opening factor of 0, all of them
    assert 0.02 < (given > 0).mean() < 0.6 and len(set(np.round(given, 3))) > 3
    if changeover:
        # After the first timestep of an environment the state is that which the warm-up days left: the timesteps
        # are not checked until it cannot matter, and what is checked is what the program gave
        state['starts'] = np.arange(count) == 400
        expected, _ = _pmv_mixed_mode_opening(values, inputs, state)
        unknown = ~np.isfinite(expected)
        assert unknown[400] and not unknown[:400].any() and 1 <= unknown.sum() < 200
        # (from the timestep after the state is known again, the program went on with its own state, which is that
        # of the rule: the same openings)
        assert np.allclose(expected[~unknown], given[~unknown])


def _mixed_mode_model(tmp_path, apply='apply_apmv_setpoints', vrf=True, **arguments):
    from accim.sim import apmv

    tmp_path.mkdir(parents=True, exist_ok=True)
    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        if vrf:
            apmv.add_vrf_system(building, verbose=False)
        getattr(apmv, apply)(building, output_frequencies=['timestep'], verbose=False, **arguments)
    return building


def _names(building, object_type):
    return [str(obj.Name) for obj in building.idfobjects[object_type]]


def _objects(building):
    """The objects of a model, by type, in their order, as lists of the texts of their fields: two models with the
    same ones are the same model (their text, which eppy writes slowly, is the same)."""
    return {key: [[str(value) for value in obj.fieldvalues] for obj in building.idfobjects[key]]
            for key in building.idfobjects if len(building.idfobjects[key])}


def test_the_models_without_mixed_mode_are_those_of_before(tmp_path):
    plain = _mixed_mode_model(tmp_path / 'a')
    explicit = _mixed_mode_model(tmp_path / 'b', mixed_mode=False, min_outdoor_temp=12, max_wind_speed=9)
    assert _objects(plain) == _objects(explicit)
    assert not mm.has_mixed_mode(plain) and mm.mixed_mode_zones(plain) == {}
    assert not [name for name in _names(plain, 'EnergyManagementSystem:Program') if 'mixed_mode' in name]
    # The windows keep the control of the model, but on the design days
    assert 'CloseWindowsOnDesignDays' in _names(plain, 'EnergyManagementSystem:Program')


@pytest.mark.parametrize('apply, name', [('apply_apmv_setpoints', 'aPMV'), ('apply_epmv_setpoints', 'ePMV'),
                                         ('apply_pmv_setpoints', 'PMV')])
def test_the_model_in_mixed_mode(tmp_path, apply, name):
    plain = _mixed_mode_model(tmp_path / 'a', apply)
    building = _mixed_mode_model(tmp_path / 'b', apply, mixed_mode=True)
    assert mm.has_mixed_mode(building) and sorted(mm.mixed_mode_zones(building)) == sorted(ZONES)
    programs, plain_programs = _programs(building), _programs(plain)
    for zone in ZONES:
        # The inputs, after those of the index; the program, after those of the index, with its calling manager
        inputs = programs[f'set_zone_input_data_{zone}']
        assert inputs[:len(plain_programs[f'set_zone_input_data_{zone}'])] == plain_programs[
            f'set_zone_input_data_{zone}']
        assert inputs[-7:] == mm._input_lines(zone, dict(mm.DEFAULTS, mixed_mode=1))
        program = programs[f'apply_mixed_mode_{zone}']
        windows = [line.split()[1] for line in program if line.startswith('set VentOpenFact_')]
        assert len(windows) == 3 and all(zone in window for window in windows)
        assert program == mm.program_lines(name, zone, windows)
        # Its sensors and its actuators
        sensors = {str(s.Name): (str(s.OutputVariable_or_OutputMeter_Index_Key_Name),
                                 str(s.OutputVariable_or_OutputMeter_Name))
                   for s in building.idfobjects['EnergyManagementSystem:Sensor']}
        raw = zone.replace('_', ':')
        assert sensors[f'OpT_{zone}'] == (raw, 'Zone Operative Temperature')
        assert sensors[f'OutT_{zone}'] == (raw, 'Zone Outdoor Air Drybulb Temperature')
        assert sensors[f'WindSpeed_{zone}'] == (raw, 'Zone Outdoor Air Wind Speed')
        assert sensors[f'CoolCoil_{zone}'] == (f'{raw} VRF Indoor Unit DX Cooling Coil',
                                               'Cooling Coil Total Cooling Rate')
        assert sensors[f'HeatCoil_{zone}'] == (f'{raw} VRF Indoor Unit DX Heating Coil', 'Heating Coil Heating Rate')
        actuators = {str(a.Name): (str(a.Actuated_Component_Unique_Name), str(a.Actuated_Component_Type),
                                   str(a.Actuated_Component_Control_Type))
                     for a in building.idfobjects['EnergyManagementSystem:Actuator']}
        assert actuators[f'Air_H_SP_act_{zone}'] == (raw, 'Zone Comfort Control', 'Heating Setpoint')
        assert actuators[f'Air_C_SP_act_{zone}'] == (raw, 'Zone Comfort Control', 'Cooling Setpoint')
        for window in windows:
            component, kind, control = actuators[window]
            assert (kind, control) == ('AirFlow Network Window/Door Opening', 'Venting Opening Factor')
            assert component.startswith(raw) and component.endswith('_Win')
        # Its outputs, at the frequency of those of the index
        for output in mm.zone_outputs(name):
            assert f'{output}_{zone}' in _names(building, 'EnergyManagementSystem:OutputVariable')
            assert [o for o in building.idfobjects['Output:Variable']
                    if o.Variable_Name == f'{output}_{zone}' and o.Reporting_Frequency == 'Timestep']
        # ... and, at timestep frequency, the air temperature setpoints that its thermostat follows, for check 2
        for output in mm.THERMOSTAT_OUTPUTS:
            assert [(o.Key_Value, o.Reporting_Frequency) for o in building.idfobjects['Output:Variable']
                    if o.Variable_Name == output] == [(z.replace('_', ':'), 'Timestep')
                                                      for z in mm.mixed_mode_zones(building)]
    managers = [(str(m.Name), str(m.EnergyPlus_Model_Calling_Point))
                for m in building.idfobjects['EnergyManagementSystem:ProgramCallingManager']]
    assert [m[0] for m in managers][-2:] == [f'apply_mixed_mode_{zone}'
                                             for zone in mm.mixed_mode_zones(building)]
    assert {m[1] for m in managers[-2:]} == {'BeginTimestepBeforePredictor'}
    # The program of the design days of the VRF systems no longer closes these windows, which the mixed mode closes;
    # the sensor of the design days stays
    assert 'CloseWindowsOnDesignDays' not in _names(building, 'EnergyManagementSystem:Program')
    assert 'CloseWindowsOnDesignDays' not in _names(building, 'EnergyManagementSystem:ProgramCallingManager')
    assert not [a for a in _names(building, 'EnergyManagementSystem:Actuator') if a.endswith('_DesignDayVOF')]
    assert 'DesignDay' in _names(building, 'EnergyManagementSystem:Sensor')
    # No changeover: no program of its state
    assert mm.INIT_PROGRAM not in _names(building, 'EnergyManagementSystem:Program')
    # Nothing else of the model changed: the objects of the model without mixed mode are in it, in their order, but
    # the program of the design days with its actuators and calling manager, and the programs of the inputs
    def unchanged(fields):
        name = fields[1].upper() if len(fields) > 1 else ''
        return not (name == 'CLOSEWINDOWSONDESIGNDAYS' or name.endswith('_DESIGNDAYVOF')
                    or name.startswith('SET_ZONE_INPUT_DATA_'))

    after = _objects(building)
    for key, objects in _objects(plain).items():
        kept = [fields for fields in objects if unchanged(fields)]
        rest = iter(after.get(key, []))
        assert all(fields in rest for fields in kept), key


def test_the_programs_of_the_model_run_in_the_interpreter(tmp_path):
    building = _mixed_mode_model(tmp_path, mixed_mode=True, changeover_temp_diff={'Block1:Zone1': 2})
    assert set(mm.mixed_mode_zones(building)['Block1_Zone1']) == {item.argument for item in mm.INPUTS}
    assert 'changeover_temp_diff' not in mm.mixed_mode_zones(building)['Block1_Zone2']
    programs = _programs(building)
    assert programs[mm.INIT_PROGRAM] == mm.init_program_lines(['Block1_Zone1'])
    assert any('changeover_temp_diff_Block1_Zone1' in line for line in programs['apply_mixed_mode_Block1_Zone1'])
    assert not any('changeover' in line for line in programs['apply_mixed_mode_Block1_Zone2'])
    assert building.getobject('EnergyManagementSystem:InternalVariable', 'mm_air_volume_Block1_Zone1') is not None
    assert building.getobject('EnergyManagementSystem:InternalVariable', 'mm_air_volume_Block1_Zone2') is None
    [manager] = [m for m in building.idfobjects['EnergyManagementSystem:ProgramCallingManager']
                 if m.Name == mm.INIT_PROGRAM]
    assert manager.EnergyPlus_Model_Calling_Point == 'BeginNewEnvironment'

    erl, called = _erl(building)
    erl.run(mm.INIT_PROGRAM)
    values = {'DayOfYear': 200, 'ZoneTimeStep': STEP, 'DesignDay': 0, 'mm_air_volume_Block1_Zone1': 300.0}
    for zone in ZONES:
        values.update({f'PMV_{zone}': 0.2, f'People_Occupant_Count_{zone}': 2.0, f'OpT_{zone}': 25.0,
                       f'OutT_{zone}': 22.0, f'WindSpeed_{zone}': 2.0, f'CoolCoil_{zone}': 0.0,
                       f'HeatCoil_{zone}': 0.0})

    def timestep(**changed):
        for variable, value in dict(values, **changed).items():
            erl.set(variable, value)
        for program in called:
            erl.run(program)
        return {zone: (erl.get(f'vent_open_factor_{zone}'), erl.get(f'PMV_H_SP_act_{zone}'),
                       erl.get(f'PMV_C_SP_act_{zone}'), erl.get(f'Air_H_SP_act_{zone}'),
                       erl.get(f'Air_C_SP_act_{zone}')) for zone in ZONES}

    # The first timestep: the index of the zones is that of the PMV that their monitors read in it
    opened = (pytest.approx(0.7), -100, 100, -100, 100)
    assert timestep() == {zone: opened for zone in ZONES}
    for zone in ZONES:
        assert erl.get(f'aPMV_{zone}') == pytest.approx(0.2 / (1 + 0.293 * 0.2))
        assert erl.get(f'aPMV_V_SP_{zone}') == pytest.approx(0)
        for window in [w for w in erl.actuators if w.startswith('VENTOPENFACT_') and zone.upper() in w]:
            assert erl.get(window) == pytest.approx(0.7)
    # With the coils cooling at the cooling setpoint, only the zone with the changeover opens its windows
    cooling = {**{f'PMV_{zone}': 0.45 for zone in ZONES}, **{f'CoolCoil_{zone}': 800.0 for zone in ZONES}}
    result = timestep(**cooling)
    setpoint = 0.4 / (1 - 0.293 * 0.4)
    assert result['Block1_Zone1'] == opened
    assert result['Block1_Zone2'] == (0, pytest.approx(-0.4 / (1 + 0.293 * 0.4)), pytest.approx(setpoint), None, None)
    # Without occupants, closed, and the thermostat as apply_aPMV_<zone> leaves it
    empty = {f'People_Occupant_Count_{zone}': 0.0 for zone in ZONES}
    assert timestep(**empty) == {zone: (0, -100, 100, None, None) for zone in ZONES}


def test_the_model_can_get_the_mixed_mode_afterwards_and_again(tmp_path):
    building = _mixed_mode_model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        assert sorted(mm.add_mixed_mode(building, min_outdoor_temp=12, verbose=False)) == sorted(ZONES)
    direct = _mixed_mode_model(tmp_path / 'direct', mixed_mode=True, min_outdoor_temp=12)
    assert _objects(building) == _objects(direct)
    # Again, with other arguments: only its inputs change, without a warning
    before = _objects(building)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        mm.add_mixed_mode(building, min_outdoor_temp=12, verbose=False)
        assert _objects(building) == before
        mm.add_mixed_mode(building, max_wind_speed={'Block1:Zone2': 8}, verbose=False)
    zones = mm.mixed_mode_zones(building)
    assert (zones['Block1_Zone1']['max_wind_speed'], zones['Block1_Zone2']['max_wind_speed']) == (50, 8)
    assert zones['Block1_Zone1']['min_outdoor_temp'] == -50
    # The inputs of all the zones, for the parametric module: the changeover comes with its program and its state
    mm.set_mixed_mode_inputs(building, changeover_temp_diff=1.5, changeover_lock_time=30)
    zones = mm.mixed_mode_zones(building)
    for zone in ZONES:
        assert (zones[zone]['changeover_temp_diff'], zones[zone]['changeover_lock_time'],
                zones[zone]['changeover_trial_time']) == (1.5, 30, 20)
        assert any('mm_lock' in line for line in _programs(building)[f'apply_mixed_mode_{zone}'])
    assert _programs(building)[mm.INIT_PROGRAM] == mm.init_program_lines(mm.mixed_mode_zones(building))
    # The other arguments keep what each zone has; 0 keeps the windows of the zones closed
    mm.set_mixed_mode_inputs(building, mixed_mode=0, ventilation_setpoint_offset=0.1)
    zones = mm.mixed_mode_zones(building)
    assert [(z['mixed_mode'], z['vent' 'ilation_setpoint_offset'], z['changeover_temp_diff'], z['max_wind_speed'])
            for z in (zones['Block1_Zone1'], zones['Block1_Zone2'])] == [(0, 0.1, 1.5, 50), (0, 0.1, 1.5, 8)]
    with pytest.raises(ValueError, match='max_wind_speed must be 0 or more'):
        mm.set_mixed_mode_inputs(building, max_wind_speed=-1)
    with pytest.raises(ValueError, match='has no zones in mixed mode'):
        mm.set_mixed_mode_inputs(_mixed_mode_model(tmp_path / 'none'), min_outdoor_temp=10)
    # The setpoints applied again without mixed_mode leave the mixed mode that the model has
    from accim.sim import apmv

    zones, programs = mm.mixed_mode_zones(building), _programs(building)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_apmv_setpoints(building, output_frequencies=['timestep'], verbose=False)
    assert mm.mixed_mode_zones(building) == zones and _programs(building) == programs
    # ... and with mixed_mode=True, its inputs are those of that call: the model of the mixed mode given so at first
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_apmv_setpoints(building, output_frequencies=['timestep'], mixed_mode=True, max_wind_speed=9,
                                  verbose=False)
    direct = _mixed_mode_model(tmp_path / 'again', mixed_mode=True, max_wind_speed=9)
    assert {key: sorted(objects) for key, objects in _objects(building).items()} == {
        key: sorted(objects) for key, objects in _objects(direct).items()}


def _sorted_objects(building):
    """The objects of a model by type, whatever their order among those of their type."""
    return {key: sorted(objects) for key, objects in _objects(building).items()}


def test_what_a_zone_no_longer_has_goes_with_it(tmp_path):
    # The mixed mode given again without the changeover that the zones had: the model is that of the mixed mode
    # without it (no output of the air volume, which no program would set; no variable of its state nor of its inputs)
    plain = _mixed_mode_model(tmp_path / 'plain', mixed_mode=True, min_outdoor_temp=12)
    building = _mixed_mode_model(tmp_path / 'a', mixed_mode=True, min_outdoor_temp=12, changeover_temp_diff=2,
                                 changeover_lock_time=30)
    assert [o for o in building.idfobjects['Output:Variable'] if o.Variable_Name.startswith('Zone Air Volume_')]
    assert _names(building, 'EnergyManagementSystem:InternalVariable')
    mm.add_mixed_mode(building, min_outdoor_temp=12, verbose=False)
    assert _sorted_objects(building) == _sorted_objects(plain)
    assert all('changeover_temp_diff' not in inputs for inputs in mm.mixed_mode_zones(building).values())
    # ... and in one zone only: the other keeps its changeover, and the program of its state
    building = _mixed_mode_model(tmp_path / 'b', mixed_mode=True, changeover_temp_diff=2)
    one = _mixed_mode_model(tmp_path / 'c', mixed_mode=True, changeover_temp_diff={'Block1:Zone1': 2})
    mm.add_mixed_mode(building, changeover_temp_diff={'Block1:Zone1': 2}, verbose=False)
    assert _sorted_objects(building) == _sorted_objects(one)
    assert _programs(building)[mm.INIT_PROGRAM] == mm.init_program_lines(['Block1_Zone1'])
    # The load to the setpoints of the thermostats in place of the coils, in a model in mixed mode that reads them:
    # the model is that of the mixed mode given with hvac_sensors='load' from the beginning
    load = _mixed_mode_model(tmp_path / 'd')
    mm.add_mixed_mode(load, hvac_sensors='load', verbose=False)
    building = _mixed_mode_model(tmp_path / 'e', mixed_mode=True)
    assert 'CoolCoil_Block1_Zone1' in _names(building, 'EnergyManagementSystem:Sensor')
    mm.add_mixed_mode(building, hvac_sensors='load', verbose=False)
    assert _sorted_objects(building) == _sorted_objects(load)
    sensors = _names(building, 'EnergyManagementSystem:Sensor')
    assert 'LoadToSetpoint_Block1_Zone1' in sensors and 'CoolCoil_Block1_Zone1' not in sensors
    assert not [o for o in building.idfobjects['Output:Variable'] if 'Coil Rate Read by the EMS' in o.Variable_Name]
    for zone in ZONES:
        windows = mm._zone_windows(building.getobject('EnergyManagementSystem:Program', f'apply_mixed_mode_{zone}'))
        assert _programs(building)[f'apply_mixed_mode_{zone}'] == mm.program_lines('aPMV', zone, windows, load=True)
    # (None keeps what the programs of a model in mixed mode read)
    before = _objects(building)
    mm.add_mixed_mode(building, verbose=False)
    assert _objects(building) == before


def test_the_inputs_can_be_given_one_after_the_other_in_any_order(tmp_path):
    # The parameters of a simulation of the parametric module come one after the other
    building = _mixed_mode_model(tmp_path / 'a', mixed_mode=True)
    # 1. An argument of the changeover before its difference waits in the programs of the zones, without a changeover
    mm.set_mixed_mode_inputs(building, changeover_lock_time=30)
    mm.set_mixed_mode_inputs(building, changeover_max_air_changes=8)
    for zone in ZONES:
        inputs = mm.mixed_mode_zones(building)[zone]
        assert (inputs['changeover_lock_time'], inputs['changeover_max_air_changes']) == (30, 8)
        assert 'changeover_temp_diff' not in inputs and 'changeover_trial_time' not in inputs
        assert _programs(building)[f'apply_mixed_mode_{zone}'] == mm.program_lines(
            'aPMV', zone, mm._zone_windows(building.getobject('EnergyManagementSystem:Program',
                                                             f'apply_mixed_mode_{zone}')))
    assert mm.INIT_PROGRAM not in _names(building, 'EnergyManagementSystem:Program')
    # (the other inputs do not lose them)
    mm.set_mixed_mode_inputs(building, max_wind_speed=9)
    assert mm.mixed_mode_zones(building)['Block1_Zone1']['changeover_lock_time'] == 30
    # 2. The difference then gives the changeover with them, and the defaults of the others
    mm.set_mixed_mode_inputs(building, changeover_temp_diff=2)
    after = _mixed_mode_model(tmp_path / 'b', mixed_mode=True, max_wind_speed=9, changeover_temp_diff=2,
                              changeover_lock_time=30, changeover_max_air_changes=8)
    # (the same objects: those of the changeover, added later here, are in another place among those of their type;
    # the programs run in the same order)
    first, second = _objects(building), _objects(after)
    assert {key: sorted(objects) for key, objects in first.items()} == {
        key: sorted(objects) for key, objects in second.items()}
    for key in ('ENERGYMANAGEMENTSYSTEM:PROGRAM', 'ENERGYMANAGEMENTSYSTEM:PROGRAMCALLINGMANAGER'):
        assert first[key] == second[key]
    assert mm.mixed_mode_zones(building)['Block1_Zone2']['changeover_trial_time'] == 20
    # 3. The two differences of the opening factor are checked against each other only if both are given: one of them
    # alone can cross that of the model, whatever the order in which a valid pair comes
    before = _objects(building)
    with pytest.raises(ValueError, match='opening_factor_max_temp_diff .* must not be below'):
        mm.set_mixed_mode_inputs(building, opening_factor_max_temp_diff=7, opening_factor_min_temp_diff=8)
    assert _objects(building) == before
    mm.set_mixed_mode_inputs(building, opening_factor_min_temp_diff=8)
    mm.set_mixed_mode_inputs(building, opening_factor_max_temp_diff=10)
    inputs = mm.mixed_mode_zones(building)['Block1_Zone1']
    assert (inputs['opening_factor_min_temp_diff'], inputs['opening_factor_max_temp_diff']) == (8, 10)
    mm.set_mixed_mode_inputs(building, opening_factor_max_temp_diff=6, opening_factor_min_temp_diff=1)
    assert _objects(building) == before
    # 4. The outputs that a study removed are not requested again when an input changes
    wanted = 'Window Opening Factor_Block1_Zone1'
    for output in [o for o in building.idfobjects['Output:Variable'] if o.Variable_Name == wanted]:
        building.removeidfobject(output)
    mm.set_mixed_mode_inputs(building, min_outdoor_temp=11)
    assert not [o for o in building.idfobjects['Output:Variable'] if o.Variable_Name == wanted]


def test_the_opening_factor_with_its_differences_crossed():
    # With the maximum difference below the minimum one, a step at the maximum one: fully open below it
    erl = _zone()
    assert _timestep(erl, 0.2, outdoor=22.5, widest=3.0, narrowest=5.0) == pytest.approx(_opened(1.0))
    assert _timestep(erl, 0.2, outdoor=22.0, widest=3.0, narrowest=5.0) == pytest.approx(_opened(0.25))
    assert _timestep(erl, 0.2, outdoor=19.0, widest=3.0, narrowest=5.0) == pytest.approx(_opened(0.25))


def test_the_models_that_cannot_have_it(tmp_path):
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    # Nothing changes with arguments that are not valid
    (tmp_path / 'a').mkdir()
    (tmp_path / 'b').mkdir()
    building = _model(tmp_path / 'a')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
    before = _objects(building)
    for arguments, message in ((dict(mixed_mode='yes'), 'mixed_mode must be True or False'),
                               (dict(changeover_temp_diff=2), 'needs mixed_mode=True'),
                               (dict(mixed_mode=True, min_opening_factor=2), 'min_opening_factor must be 1 or less'),
                               (dict(mixed_mode=True, changeover_temp_diff=-1), 'changeover_temp_diff must be 0')):
        with pytest.raises(ValueError, match=message):
            apmv.apply_apmv_setpoints(building, verbose=False, **arguments)
        assert _objects(building) == before
    # A model without the setpoints of an index
    with pytest.raises(ValueError, match='have no setpoints of an index derived from the PMV'):
        mm.add_mixed_mode(building, verbose=False)
    # A model whose windows the EMS cannot open: without the AirflowNetwork, and without natural ventilation objects
    for key in list(building.idfobjects):
        if key.upper().startswith('AIRFLOWNETWORK'):
            building.removeallidfobjects(key)
    plain = _model(tmp_path / 'b')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(plain, verbose=False)
        for key in list(plain.idfobjects):
            if key.upper().startswith('AIRFLOWNETWORK'):
                plain.removeallidfobjects(key)
        apmv.apply_apmv_setpoints(plain, verbose=False)
    with pytest.warns(UserWarning, match='The EMS cannot open the windows of the model in mixed mode') as caught:
        apmv.apply_apmv_setpoints(building, mixed_mode=True, min_outdoor_temp={'Nowhere': 12}, verbose=False)
    assert not mm.has_mixed_mode(building)
    messages = [str(warning.message) for warning in caught]
    # (a key that is not a zone is told of once in a call; the model is named by its file)
    assert len([message for message in messages if "keys in 'min_outdoor_temp' were not found" in message]) == 1
    [named] = [message for message in messages if 'so in mixed mode they are only air-conditioned' in message]
    assert 'of the model TestModel.idf have no' in named and 'object at 0x' not in named
    # ... and it is the model of the setpoints without mixed mode
    assert _objects(building) == _objects(plain)
    # A model with the ACCIS in mixed mode, whose programs open and close the windows
    (tmp_path / 'c').mkdir()
    with_accis = _model(tmp_path / 'c')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(with_accis, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], energyplus_version='25.1',
                         setpoint_type='pmv', verbose=False)
        apmv.apply_pmv_setpoints(with_accis, verbose=False)
    with pytest.raises(ValueError, match='The model has the ACCIS in mixed mode'):
        mm.add_mixed_mode(with_accis, verbose=False)
    # ... which the functions of the setpoints find before they change it
    before = _objects(with_accis)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        with pytest.raises(ValueError, match='The model has the ACCIS in mixed mode'):
            apmv.apply_pmv_setpoints(with_accis, mixed_mode=True, pmv_heating_setpoint=-0.7, verbose=False)
    assert _objects(with_accis) == before


def test_the_load_to_the_setpoints_and_the_windows_whose_names_begin_with_a_digit(tmp_path):
    # Another HVAC system than the VRF systems of accim: the sensor of the load to the setpoints of the thermostat
    building = _mixed_mode_model(tmp_path)
    for surface in building.idfobjects['AirflowNetwork:MultiZone:Surface']:
        if str(surface.Surface_Name) == 'Block1:Zone1_Wall_2_0_0_0_0_0_Win':
            for window in building.idfobjects['FenestrationSurface:Detailed']:
                if str(window.Name) == str(surface.Surface_Name):
                    window.Name = '2F Window'
            surface.Surface_Name = '2F Window'
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        mm.add_mixed_mode(building, hvac_sensors='load', verbose=False)
    sensors = _names(building, 'EnergyManagementSystem:Sensor')
    programs = _programs(building)
    for zone in ZONES:
        assert f'LoadToSetpoint_{zone}' in sensors and f'CoolCoil_{zone}' not in sensors
        assert 'set load_read_' + zone + ' = LoadToSetpoint_' + zone in programs[f'apply_mixed_mode_{zone}']
        assert f'Load to Setpoint Read by the EMS_{zone}' in _names(building, 'EnergyManagementSystem:OutputVariable')
    # The names of the EMS objects of the windows end with that of the window, so it can begin with a digit
    assert 'set VentOpenFact_2F_Window = vent_open_factor_Block1_Zone1' in programs['apply_mixed_mode_Block1_Zone1']
    with pytest.raises(ValueError, match="hvac_sensors must be None or 'load'"):
        mm.add_mixed_mode(building, hvac_sensors='coils', verbose=False)


def test_the_natural_ventilation_objects_of_a_model_without_an_airflow_network(tmp_path):
    # The sample residential model of OpenStudio with scheduled natural ventilation (that of the golden master): its
    # ventilation objects open with a schedule of each zone, which the EMS actuates as a window of the zone
    from accim.energyplus import find_energyplus
    from accim.sim import apmv
    from accim.sim.accis import load_idf
    from accim.sim.windows import VENTILATION_OBJECTS

    from .golden_master import runner

    if find_energyplus('25.1', required=False) is None:
        pytest.skip('needs EnergyPlus 25.1 (its IDD)')
    building = load_idf(str(runner.copy_input_model('osmresschvent', tmp_path)))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
        apmv.apply_apmv_setpoints(building, output_frequencies=['hourly'], mixed_mode=True, verbose=False)
    zones = mm.mixed_mode_zones(building)
    assert len(zones) == 2
    actuators = {str(a.Name): (str(a.Actuated_Component_Unique_Name), str(a.Actuated_Component_Type),
                               str(a.Actuated_Component_Control_Type))
                 for a in building.idfobjects['EnergyManagementSystem:Actuator']}
    programs = _programs(building)
    for zone in zones:
        [window] = [line.split()[1] for line in programs[f'apply_mixed_mode_{zone}']
                    if line.startswith('set VentOpenFact_')]
        schedule, kind, control = actuators[window]
        assert (kind, control) == ('Schedule:Constant', 'Schedule Value') and schedule.startswith('Vent_Sch_')
        assert window == f'VentOpenFact_{schedule[len("Vent_Sch_"):]}_Win'
        assert building.getobject('Schedule:Constant', schedule) is not None
        assert [o for o in building.idfobjects['Output:Variable']
                if o.Key_Value == schedule and o.Variable_Name == 'Schedule Value']
        # Its ventilation objects open with that schedule, without limits of their own
        vents = [vent for object_type, field in VENTILATION_OBJECTS for vent in building.idfobjects[object_type]
                 if getattr(vent, field) == schedule]
        assert vents and all(float(vent.Minimum_Indoor_Temperature) == -100 for vent in vents)
    # The program of the design days keeps its actuators of the flow rates of those objects, which are other
    # components than the schedules: on the design days the flow is 0 with both
    design_days = programs['CloseWindowsOnDesignDays']
    assert len([line for line in design_days if line.endswith('= 0')]) == 2
    assert all(actuators[line.split()[1]][1] == 'Zone Ventilation' for line in design_days if line.endswith('= 0'))


def test_the_natural_ventilation_object_of_a_zone_list_after_the_vrf_systems(tmp_path):
    # A natural ventilation object of a ZoneList, in a model whose zones have Space objects with other names:
    # EnergyPlus names its instances after the spaces ('<space> NatVent'), and add_vrf_system gives the program of the
    # design days an actuator of the flow rate of each one. The mixed mode replaces the object with one per zone
    # ('<zone> NatVent'), so the model no longer has those instances: their actuators, with which EnergyPlus would
    # stop, go with their lines, and the others stay
    from accim.energyplus import find_energyplus
    from accim.sim import apmv
    from accim.sim.accis import load_idf
    from accim.sim.windows import ventilation_instances

    from .golden_master import runner

    if find_energyplus('25.1', required=False) is None:
        pytest.skip('needs EnergyPlus 25.1 (its IDD)')

    def model(folder, mixed_mode):
        folder.mkdir()
        building = load_idf(str(runner.copy_input_model('osmresschvent', folder)))
        zones = [str(zone.Name) for zone in building.idfobjects['Zone']]
        building.newidfobject('ZoneList', Name='All Zones',
                              **{f'Zone_{number}_Name': zone for number, zone in enumerate(zones, start=1)})
        vent = building.newidfobject('ZoneVentilation:DesignFlowRate', Name='NatVent',
                                     Schedule_Name='Always On Discrete hvac_library',
                                     Design_Flow_Rate_Calculation_Method='AirChanges/Hour', Air_Changes_per_Hour=2,
                                     Ventilation_Type='Natural')
        setattr(vent, vent.fieldnames[2], 'All Zones')
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            apmv.add_vrf_system(building, verbose=False)
            before = [instance for instance, _, _ in ventilation_instances(building, zones)]
            apmv.apply_apmv_setpoints(building, output_frequencies=['hourly'], mixed_mode=mixed_mode, verbose=False)
        instances = [instance for instance, _, _ in ventilation_instances(building, zones)]
        actuators = {str(a.Name): str(a.Actuated_Component_Unique_Name)
                     for a in building.idfobjects['EnergyManagementSystem:Actuator']
                     if str(a.Actuated_Component_Type) == 'Zone Ventilation'}
        return building, before, instances, actuators

    # Without mixed mode, the object and the four actuators of the program stay
    building, before, instances, actuators = model(tmp_path / 'plain', False)
    assert instances == before and len(before) == 4 and sorted(actuators.values()) == sorted(before)
    assert len([name for name in before if name.endswith(' NatVent')]) == 2
    # In mixed mode, the two instances of the list are other ones, and the program keeps the actuators of the two
    # that the model still has
    building, before, instances, actuators = model(tmp_path / 'mixed', True)
    assert len(mm.mixed_mode_zones(building)) == 2
    gone = [name for name in before if name not in instances]
    assert len(gone) == 2 and all(name.endswith(' NatVent') for name in gone)
    assert sorted(actuators.values()) == sorted(name for name in before if name in instances)
    lines = _programs(building)['CloseWindowsOnDesignDays']
    assert lines == ['if DesignDay == 1', *(f'set {name} = 0' for name in actuators), 'else',
                     *(f'set {name} = Null' for name in actuators), 'endif']
    # Every actuator and sensor of the EMS programs of the model is declared (none of the removed ones is used)
    names = {str(a.Name).upper() for a in building.idfobjects['EnergyManagementSystem:Actuator']}
    used = {line.split()[1].upper() for program in _programs(building).values() for line in program
            if line.lower().startswith('set ') and line.split()[1].upper().endswith('_DESIGNDAYFLOW')}
    assert used <= names and len(used) == 2


needs_energyplus = pytest.mark.skipif(
    not (_energyplus_with_api('25.1') and SAMPLE_IDF.exists() and SAMPLE_EPW.exists()),
    reason='needs EnergyPlus 25.1 (with its Python API) and the sample files of the repository')


def _column(results, *fragments):
    columns = [c for c in results.columns if all(fragment.lower() in c.lower() for fragment in fragments)]
    assert len(columns) == 1, (fragments, columns)
    return results[columns[0]]


def _simulate(tmp_path, building, begin, end, backend='ems'):
    from accim.sim.energyplus_api import run_simulations

    run_period = building.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month, run_period.Begin_Year = begin[0], begin[1], 2002
    run_period.End_Month, run_period.End_Day_of_Month, run_period.End_Year = end[0], end[1], 2002
    for variable in ('Cooling Coil Total Cooling Rate', 'Heating Coil Heating Rate',
                     'Zone Thermostat Heating Setpoint Temperature', 'Zone Thermostat Cooling Setpoint Temperature'):
        building.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable,
                              Reporting_Frequency='Timestep')
    tmp_path.mkdir(parents=True, exist_ok=True)
    model = tmp_path / 'model.idf'
    building.saveas(str(model))
    if backend == 'ems':
        energyplus = _energyplus_with_api('25.1') / 'energyplus.exe'
        done = subprocess.run([str(energyplus), '-d', str(tmp_path / 'ems'), '-p', 'run', '-s', 'C', '-r', '-x',
                               '-w', str(SAMPLE_EPW), str(model)], capture_output=True, text=True, cwd=str(tmp_path))
        assert done.returncode == 0, done.stdout[-3000:]
        return pd.read_csv(tmp_path / 'ems' / 'run.csv'), model
    results = run_simulations([(model, SAMPLE_EPW, {'output_directory': tmp_path / 'api', 'output_prefix': 'run'})],
                              processes=1)
    assert results[0].success, results[0].error
    return pd.read_csv(tmp_path / 'api' / 'run.csv'), model


@needs_energyplus
def test_no_window_is_open_with_a_coil_with_load_in_energyplus(tmp_path):
    # Four days of January, in which the open windows cool the air of the sample model below the minimum dry-bulb
    # temperature of its Fanger thermostats (12.8 °C): with the PMV setpoints of a zone without occupants alone, its
    # heating coil worked with the windows open (measured on 2026-12-24)
    building = _mixed_mode_model(tmp_path, mixed_mode=True)
    results, _ = _simulate(tmp_path, building, (1, 8), (1, 11))
    opened = 0
    for zone in ZONES:
        key = zone.replace('_', ':').upper()
        factor = _column(results, f'Window Opening Factor_{zone}')
        cooling = _column(results, f'{key} VRF INDOOR UNIT DX COOLING COIL', 'Cooling Coil Total Cooling Rate')
        heating = _column(results, f'{key} VRF INDOOR UNIT DX HEATING COIL', 'Heating Coil Heating Rate')
        open_ = factor > 0
        opened += int(open_.sum())
        assert not (open_ & ((cooling > 0) | (heating > 0))).any()
        # The windows of the zone have the opening factor that the EMS gives them, and the thermostat no setpoints
        windows = [c for c in results.columns
                   if 'AFN Surface Venting Window or Door Opening Factor' in c and c.upper().startswith(key)]
        assert len(windows) == 3
        for window in windows:
            assert np.allclose(results[window], factor)
        heating_setpoint = _column(results, key, 'Zone Thermostat Heating Setpoint Temperature')
        cooling_setpoint = _column(results, key, 'Zone Thermostat Cooling Setpoint Temperature')
        assert np.allclose(heating_setpoint[open_], -100) and np.allclose(cooling_setpoint[open_], 100)
        assert (heating_setpoint[~open_] > 0).all() and (cooling_setpoint[~open_] < 50).all()
        assert np.allclose(_column(results, f'PMV_H_SP_{key}', 'Schedule Value')[open_], -100)
        hours = _column(results, f'Ventilation Hours_{zone}')
        assert np.allclose(hours, np.where(open_, STEP, 0.0))
    assert opened > 20


@needs_energyplus
def test_check_2_tells_of_a_coil_with_load_with_the_windows_open(tmp_path, capsys):
    # The same days of January, with the programs as they are and with those of the first version, which set only
    # the PMV setpoints of a zone without occupants (here, the lines of the air temperature setpoints are taken out):
    # the Fanger thermostat then keeps the air at its minimum dry-bulb temperature, and the heating coil works with
    # the windows open. Check 2 of verify_accim_simulation tells of it from what the EMS read after those timesteps,
    # which is among the outputs of the mixed mode (the review of 2026-12-24: it said that all the checks passed)
    from accim.sim.ems.programs import set_program_lines
    from accim.utils.verification import verify_accim_simulation

    energyplus = _energyplus_with_api('25.1')

    def verify(folder, building):
        results, model = _simulate(folder, building, (1, 8), (1, 11))
        capsys.readouterr()
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            found = verify_accim_simulation(str(folder / 'ems' / 'run.eso'), str(model),
                                            eplus_install_dir=str(energyplus))
        heated = 0
        for zone in ZONES:
            key = zone.replace('_', ':').upper()
            open_ = _column(results, f'Window Opening Factor_{zone}') > 0
            heating = _column(results, f'{key} VRF INDOOR UNIT DX HEATING COIL', 'Heating Coil Heating Rate')
            heated += int((open_ & (heating > 0)).sum())
        return found, heated, capsys.readouterr().out

    found, heated, summary = verify(tmp_path / 'a', _mixed_mode_model(tmp_path / 'a', mixed_mode=True))
    assert found.empty and found.attrs['compared'] and not found.attrs['not_checked'] and heated == 0
    thermostat = 'the heating setpoint of the air temperature of its thermostat (°C)'
    for zone in ZONES:
        # ... with what the EMS read after the timesteps with an opening, with the setpoints of the thermostat in the
        # timesteps with an opening and without it, and with the outputs of the coils, which this simulation has
        for line in (f"'{zone}' Check2_CoilsOff (the rates of its coils (W) that the EMS read after each timestep",
                     f"'{zone}' Check2_CoilsOff (the rates of its coils (W) while its windows have an opening)",
                     f"'{zone}' Check2_NoSetpoints ({thermostat} while its windows have an opening)",
                     f"'{zone}' Check2_NoSetpoints ({thermostat}, which is its own without an opening"):
            [text] = [text for text in summary.splitlines() if line in text]
            assert ': 0 mismatch(es) in ' in text and not text.endswith(' in 0 timesteps')

    building = _mixed_mode_model(tmp_path / 'b', mixed_mode=True)
    for zone in ZONES:
        lines = _programs(building)[f'apply_mixed_mode_{zone}']
        kept = [line for line in lines if not line.startswith(('set Air_H_SP_act_', 'set Air_C_SP_act_'))]
        assert len(kept) == len(lines) - 4
        set_program_lines(building.getobject('EnergyManagementSystem:Program', f'apply_mixed_mode_{zone}'), kept)
    found, heated, summary = verify(tmp_path / 'b', building)
    assert heated > 0
    assert set(found['check']) == {'Check2_CoilsOff', 'Check2_NoSetpoints'}
    read = found[found['description'].str.contains('that the EMS read after each timestep')]
    assert len(read) > 0 and set(read['zone_or_window']) <= set(ZONES) and (read['value_found'] > 0).all()
    assert 'All checks passed' not in summary

    # ... and with the programs that do not give the setpoints back to the thermostat (the two lines that set them to
    # Null taken out): after the first opening it has none, the HVAC system stays off, and check 2 tells of the
    # timesteps without an opening in which its air temperature setpoints are still -100 and 100 °C (the second review
    # of 2026-12-24: only the timesteps with an opening were looked at)
    building = _mixed_mode_model(tmp_path / 'c', mixed_mode=True)
    for zone in ZONES:
        lines = _programs(building)[f'apply_mixed_mode_{zone}']
        kept = [line for line in lines if line not in (f'set Air_H_SP_act_{zone} = Null',
                                                       f'set Air_C_SP_act_{zone} = Null')]
        assert len(kept) == len(lines) - 2
        set_program_lines(building.getobject('EnergyManagementSystem:Program', f'apply_mixed_mode_{zone}'), kept)
    found, _, summary = verify(tmp_path / 'c', building)
    assert set(found['check']) == {'Check2_NoSetpoints'}
    assert found['description'].str.contains('has not given its setpoints back to the thermostat').all()
    assert set(found['zone_or_window']) == set(ZONES) and set(found['value_found']) == {-100.0, 100.0}
    assert 'All checks passed' not in summary


@needs_energyplus
def test_the_epmv_with_natural_ventilation_objects_and_the_load_in_energyplus(tmp_path):
    # What the other simulations of this file do not have (the review of 2026-12-24 ran them by hand): the setpoints
    # of the ePMV, a model without an AirflowNetwork (the residential model of OpenStudio of the golden master, whose
    # natural ventilation objects the EMS opens through a schedule of each zone), the load to the setpoints of the
    # thermostats in place of the coils, and the changeover. Four days of May
    from accim.sim import apmv
    from accim.sim.accis import load_idf
    from accim.utils.verification import verify_accim_simulation

    from .golden_master import runner

    tmp_path.mkdir(parents=True, exist_ok=True)
    building = load_idf(str(runner.copy_input_model('osmresschvent', tmp_path)))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
        apmv.apply_epmv_setpoints(building, output_frequencies=['timestep'], verbose=False)
        zones = mm.add_mixed_mode(building, hvac_sensors='load', changeover_temp_diff=2, verbose=False)
    assert len(zones) == 2
    results, model = _simulate(tmp_path, building, (5, 19), (5, 22))
    opened = 0
    for zone in zones:
        open_ = _column(results, f'Window Opening Factor_{zone}') > 0
        opened += int(open_.sum())
        # The schedule of the natural ventilation of the zone ('Floor_1_Zone', of the space 'Floor_1_Residential...')
        # has the opening factor of the EMS
        floor = zone.split('_Residential')[0].upper()
        [schedule] = [c for c in results.columns if c.upper().startswith(f'VENT_SCH_{floor}')]
        assert np.allclose(results[schedule], _column(results, f'Window Opening Factor_{zone}'))
        # No coil of its VRF system has load in a timestep with an opening
        coils = [c for c in results.columns if c.upper().startswith(floor)
                 and ('Cooling Coil Total Cooling Rate' in c or 'Heating Coil Heating Rate' in c)]
        assert len(coils) == 2
        assert not (open_ & ((results[coils[0]] > 0) | (results[coils[1]] > 0))).any()
        assert np.allclose(_column(results, f'Load to Setpoint Read by the EMS_{zone}')[1:][open_.to_numpy()[:-1]], 0)
    assert opened > 10
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        found = verify_accim_simulation(str(tmp_path / 'ems' / 'run.eso'), str(model),
                                        eplus_install_dir=str(_energyplus_with_api('25.1')),
                                        calculation_tolerance=1e-6)
    assert found.empty and found.attrs['compared'] and not found.attrs['not_checked']


@needs_energyplus
def test_the_mixed_mode_with_another_hvac_system_in_energyplus(tmp_path, capsys):
    # The model with PTACs of the golden master, whose thermostats have operative temperature controls: the setpoints
    # of the PMV in mixed mode with the changeover, four days of May. The program reads the load to the setpoints of
    # the thermostats; the coils of the PTACs have no load with a window open, and check 2 finds no mismatch
    from accim.sim import apmv
    from accim.sim.accis import load_idf
    from accim.utils.verification import verify_accim_simulation

    from .golden_master import runner

    tmp_path.mkdir(parents=True, exist_ok=True)
    building = load_idf(str(runner.copy_input_model('exptac', tmp_path)))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.set_pmv_input_parameters(building, clothing_insulation=0.6, activity_level=120, air_velocity=0.1,
                                      verbose=False)
        apmv.apply_pmv_setpoints(building, output_frequencies=['timestep'], mixed_mode=True, changeover_temp_diff=2,
                                 verbose=False)
    zones = mm.mixed_mode_zones(building)
    assert sorted(zones) == sorted(ZONES)
    assert all(f'LoadToSetpoint_{zone}' in _names(building, 'EnergyManagementSystem:Sensor') for zone in zones)
    results, model = _simulate(tmp_path, building, (5, 19), (5, 22))
    opened = 0
    for zone in zones:
        key = zone.replace('_', ':').upper()
        open_ = _column(results, f'Window Opening Factor_{zone}') > 0
        opened += int(open_.sum())
        coils = [c for c in results.columns if c.upper().startswith(f'{key} PTAC') and '(TimeStep)' in c
                 and ('Cooling Coil Total Cooling Rate' in c or 'Heating Coil Heating Rate' in c)]
        assert len(coils) == 2
        assert (results[coils].sum(axis=1) > 0).any() and not (open_ & (results[coils].sum(axis=1) > 0)).any()
    assert opened > 10
    capsys.readouterr()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        found = verify_accim_simulation(str(tmp_path / 'ems' / 'run.eso'), str(model),
                                        eplus_install_dir=str(_energyplus_with_api('25.1')),
                                        calculation_tolerance=1e-6)
    assert found.empty and found.attrs['compared'] and not found.attrs['not_checked']
    # The lines of the load say what it cannot see: the equipment that does not follow the thermostat
    from accim.utils import verification

    coils = [line for line in capsys.readouterr().out.splitlines() if 'Check2_CoilsOff' in line]
    assert len(coils) == 2
    for line in coils:
        assert ('Check2_CoilsOff (the load to the setpoints of its thermostat (W) that the EMS read after each '
                'timestep in which its windows have an opening): 0 mismatch(es) in ') in line, line
        assert line.endswith(verification._LOAD_NOTE)


@needs_energyplus
def test_the_mixed_mode_gives_the_same_results_with_both_backends(tmp_path):
    # Three days of May with the changeover in one zone: the EMS of EnergyPlus and the programs run in Python through
    # its API, Null of the actuators of the thermostat included
    def building(folder):
        return _mixed_mode_model(folder, mixed_mode=True, changeover_temp_diff={'Block1:Zone1': 2})

    ems, _ = _simulate(tmp_path / 'a', building(tmp_path / 'a'), (5, 20), (5, 22))
    api, _ = _simulate(tmp_path / 'b', building(tmp_path / 'b'), (5, 20), (5, 22), backend='api')
    pd.testing.assert_frame_equal(api, ems, check_exact=True)
    # The windows of the zone with the changeover open in those days
    assert (_column(ems, 'Window Opening Factor_Block1_Zone1') > 0).sum() > 10


@needs_energyplus
def test_verify_accim_simulation_of_the_mixed_mode(tmp_path):
    # Check 2 of verify_accim_simulation: four days of May of a model with the changeover in one zone, and the same
    # outputs against a model whose inputs were changed after the simulation
    from accim.utils.verification import verify_accim_simulation

    building = _mixed_mode_model(tmp_path, mixed_mode=True, changeover_temp_diff={'Block1:Zone1': 2})
    run_period = building.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month, run_period.Begin_Year = 5, 19, 2002
    run_period.End_Month, run_period.End_Day_of_Month, run_period.End_Year = 5, 22, 2002
    for variable in ('Cooling Coil Total Cooling Rate', 'Heating Coil Heating Rate'):
        building.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable,
                              Reporting_Frequency='Timestep')
    model = tmp_path / 'model.idf'
    building.saveas(str(model))
    energyplus = _energyplus_with_api('25.1')
    done = subprocess.run([str(energyplus / 'energyplus.exe'), '-d', str(tmp_path / 'out'), '-p', 'run', '-s', 'C',
                           '-x', '-w', str(SAMPLE_EPW), str(model)], capture_output=True, text=True, cwd=str(tmp_path))
    assert done.returncode == 0, done.stdout[-3000:]
    eso = tmp_path / 'out' / 'run.eso'

    result = verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(energyplus),
                                     calculation_tolerance=1e-6)
    assert result.empty and result.attrs['compared'] and not result.attrs['not_checked']

    # The same outputs do not fit a model with another ventilation setpoint, nor one with other limits of the windows
    for arguments, checks in ((dict(ventilation_setpoint_offset=0.2), {'Check2_VentilationSetpoint',
                                                                       'Check2_OpeningFactor'}),
                              (dict(min_opening_factor=0.5, opening_factor_max_temp_diff=3), {'Check2_OpeningFactor'}),
                              (dict(changeover_temp_diff=9), {'Check2_OpeningFactor'})):
        changed = _model_copy(model, tmp_path / 'changed.idf')
        mm.set_mixed_mode_inputs(changed, **arguments)
        changed.saveas(str(tmp_path / 'changed.idf'))
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            wrong = verify_accim_simulation(str(eso), str(tmp_path / 'changed.idf'),
                                            eplus_install_dir=str(energyplus), calculation_tolerance=1e-6)
        assert set(wrong['check']) == checks, arguments
        assert set(wrong['zone_or_window']) <= set(ZONES)

    # What is not checked is said as in the other checks (": not checked"), so that it counts: in five timesteps, the
    # state of the changeover of a zone is not known in any of them; and a window without its output
    from accim.utils import verification

    frame = verification.read_eso_using_readvarseso(eso_file_path=str(eso), eplus_install_dir=str(energyplus),
                                                    only_run_period=True, cleanup=False)['data']['Timestep']
    loaded = _model_copy(model, tmp_path / 'again.idf')
    _, lines = verification._pmv_window_mismatches(loaded, {'Timestep': frame}, 1e-6)
    assert not [line for line in lines if 'not checked' in line.lower()]
    _, lines = verification._pmv_window_mismatches(loaded, {'Timestep': frame.iloc[:5]}, 1e-6)
    [line] = [line for line in lines if 'not checked' in line.lower()]
    assert line.startswith("  'Block1_Zone1': not checked, the state of its changeover")
    assert verification._NOT_CHECKED.search(line)
    assert [line for line in lines if line.startswith("  'Block1_Zone2' Check2_OpeningFactor")]
    window = [column for column in frame.columns
              if str(column[1]).strip() == 'AFN Surface Venting Window or Door Opening Factor'][0]
    _, lines = verification._pmv_window_mismatches(loaded, {'Timestep': frame.drop(columns=[window])}, 1e-6)
    [line] = [line for line in lines if 'not checked' in line.lower()]
    assert verification._NOT_CHECKED.search(line)
    assert line.upper().startswith(f"  '{str(window[0]).strip().upper()}': NOT CHECKED, WITHOUT ITS OUTPUT")
    # ... and the setpoints of a thermostat without their outputs, which the mixed mode requests
    setpoints = [column for column in frame.columns if str(column[1]).strip() == mm.THERMOSTAT_OUTPUTS[0]]
    assert len(setpoints) == 2
    _, lines = verification._pmv_window_mismatches(loaded, {'Timestep': frame.drop(columns=setpoints[:1])}, 1e-6)
    [line] = [line for line in lines if 'not checked' in line.lower()]
    assert verification._NOT_CHECKED.search(line) and 'Check2_NoSetpoints: not checked, without the output' in line


def _model_copy(path, target):
    from accim.sim.accis import load_idf

    shutil.copy(path, target)
    return load_idf(target)
