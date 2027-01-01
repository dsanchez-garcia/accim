"""Tests of the mixed mode of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`, asked by the author
on 2026-12-24): its arguments; the lines of the program of a zone in the Erl interpreter of accim, step by step, with
the coils of the VRF systems of accim and with the load to the setpoints, with ``mixed_mode_control`` 'default' and
'rule' (since 2026-12-28); the models that the functions of the setpoints write; and, with EnergyPlus, that no timestep
has a window open and a coil with load, with both backends. Their windows have the opening factor by the difference
between the temperatures (``ventilation_control=2``); the automatic opening, the default since 2026-12-29, is that of
``test_pmv_auto_opening.py``."""
import itertools
import shutil
import subprocess
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.sim import pmv_mixed_mode as mm
from accim.sim.ems import window_rule as wr

from ._mixed_mode import erl_of
from .test_pmv_index import SAMPLE_EPW, SAMPLE_IDF, ZONES, _energyplus_with_api, _erl, _model, _programs

STEP = 1 / 6
#: The mixed mode of the models: its default is the automatic opening
BY_TEMPERATURES = dict(mixed_mode=True, ventilation_control=2)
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


def _zone(load=False, rule=False, index='aPMV', cooling=True, automatic=False, step=STEP, older_air=False):
    """The interpreter of the program of a zone 'Z' with two windows and, with the rule or the automatic opening (in a
    zone of 100 m³), with the state that init_mixed_mode gives to it. ``older_air``: that of EnergyPlus before 9.6."""
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs

    programs = {'Zone': mm.program_lines(index, 'Z', WINDOWS, load=load, rule=rule, cooling=cooling,
                                         automatic=automatic, older_air=older_air)}
    if rule or automatic:
        programs[mm.INIT_PROGRAM] = mm.init_program_lines(['Z'], ['Z'] if automatic else [])
    names = set().union(*variables_in_programs(programs).values())
    actuators = [name for name in names if name.upper().endswith('_ACT_Z') or name.upper().startswith('VENTOPENFACT_')]
    erl = ErlProgramSet(programs, global_variables=names, actuators=actuators)
    erl.strict = True
    if automatic:
        erl.set('mm_air_volume_Z', 100.0)
        erl.set('ZoneTimeStep', step)
    if rule or automatic:
        erl.run(mm.INIT_PROGRAM)
    return erl


def _timestep(erl, index, operative=25.0, outdoor=20.0, cooling=0.0, heating=0.0, occupants=2.0, wind=3.0,
              design_day=0.0, mode=1.0, low=LOW, high=HIGH, offset=0.0, minimum_outdoor=-50.0, maximum_wind=50.0,
              widest=6.0, narrowest=1.0, minimum_factor=0.25, step=STEP, air=None, radiant=None,
              thermostat=(20.0, 26.4), name='aPMV', coefficient=0.293, gains=0.0,
              surfaces=0.0, zones=0.0, out=0.0, system=(0.0, 0.0), people=None):
    """Run the program of the zone for a timestep, after apply_<index>_<zone> gave the thermostat its PMV setpoints.
    The cooling and the heating are those of the coils of the VRF system, and the load to the setpoints of the
    thermostat of another HVAC system. The air of the zone and its surfaces are 1 K cooler and 1 K warmer than its
    operative temperature, if ``air`` and ``radiant`` do not say it; ``thermostat``, the air temperatures that its
    thermostat followed in the previous timestep: with the setpoints of the index at -0.4 and 0.4, the index grows 0.25
    for each kelvin of the operative temperature with the default ones. ``gains``, ``surfaces``, ``zones``, ``out`` and
    ``system``, for the automatic opening, are the heat (W) that the air got in the previous timestep from the people
    and the equipment, the surfaces, the other zones, the outdoor air and the HVAC system (with its air, and by
    convection). ``people``, for EnergyPlus before 9.6, are the air and radiant temperatures of the People object, with
    which its PMV was calculated (those of the zone, if it does not say them)."""
    air = operative - 1 if air is None else air
    radiant = operative + 1 if radiant is None else radiant
    of_people = people or (air, radiant)
    values = {
        'CoolCoil_Z': cooling, 'HeatCoil_Z': heating, 'LoadToSetpoint_Z': heating - cooling, 'OpT_Z': operative,
        'OutT_Z': outdoor, 'WindSpeed_Z': wind, 'People_Occupant_Count_Z': occupants, 'DesignDay': design_day,
        f'{name}_Z': index, f'{name}_H_SP_Z': low, f'{name}_C_SP_Z': high, 'mixed_mode_Z': mode,
        'vent_sp_offset_Z': offset, 'min_outdoor_temp_Z': minimum_outdoor, 'max_wind_speed_Z': maximum_wind,
        'vof_max_temp_diff_Z': widest, 'vof_min_temp_diff_Z': narrowest, 'vof_min_Z': minimum_factor,
        'adap_coeff_Z': coefficient, 'ZoneTimeStep': step, 'AirT_Z': air, 'AirEnd_Z': air,
        'RadT_Z': radiant, 'PmvOpT_Z': sum(of_people) / 2, 'PmvRadT_Z': of_people[1],
        'ThermostatHeating_Z': thermostat[0],
        'ThermostatCooling_Z': thermostat[1], 'HeatGains_Z': gains, 'HeatSurf_Z': surfaces, 'HeatZones_Z': zones,
        'HeatOut_Z': out, 'HeatSysAir_Z': system[0], 'HeatSysConv_Z': system[1],
        'PMV_H_SP_act_Z': PMV_LOW, 'PMV_C_SP_act_Z': PMV_HIGH, 'Air_H_SP_act_Z': 7.0, 'Air_C_SP_act_Z': 7.0,
    }
    for variable, value in values.items():
        if variable.upper() in erl.global_names:
            erl.set(variable, value)
    erl.run('Zone')
    return (erl.get(WINDOWS[0]), erl.get(WINDOWS[1]), erl.get('PMV_H_SP_act_Z'), erl.get('PMV_C_SP_act_Z'),
            erl.get('Air_H_SP_act_Z'), erl.get('Air_C_SP_act_Z'), erl.get('vent_hours_Z'))


def test_the_arguments_of_the_mixed_mode():
    assert mm.ARGUMENTS == ('mixed_mode_control', 'ventilation_control', 'ventilation_setpoint_offset',
                            'min_outdoor_temp', 'max_wind_speed', 'opening_factor_max_temp_diff',
                            'opening_factor_min_temp_diff', 'min_opening_factor')
    # That of accim 'default', as AddAccis, with the automatic opening (since 2026-12-29), with no limit of the outdoor
    # temperature nor of the wind speed, and the opening factor of the ventilation control 2 of AddAccis
    assert mm.DEFAULTS == dict(
        mixed_mode_control='default', ventilation_control=4, ventilation_setpoint_offset=0, min_outdoor_temp=-50,
        max_wind_speed=50, opening_factor_max_temp_diff=6, opening_factor_min_temp_diff=1, min_opening_factor=0.25)
    assert [item.variable for item in mm.INPUTS] == [
        'mixed_mode', 'mixed_mode_control', 'ventilation_control', 'vent_sp_offset', 'min_outdoor_temp',
        'max_wind_speed', 'vof_max_temp_diff', 'vof_min_temp_diff', 'vof_min']

    mm.check_arguments({})
    mm.check_arguments(dict(mm.DEFAULTS, mixed_mode=True, mixed_mode_control='rule'))
    mm.check_arguments({'ventilation_setpoint_offset': -0.3, 'min_outdoor_temp': -12.5, 'mixed_mode': 0})
    # (the codes of the EMS, which the parametric module gives)
    for control in ('default', 'rule', 0, 1, 1.0):
        mm.check_arguments({'mixed_mode_control': control})
    for wrong in ('trial_and_lock', 2, 0.5, True):
        with pytest.raises(ValueError, match=r"mixed_mode_control must be 'default' or 'rule' .* \(zone 'Office'\)"):
            mm.check_arguments({'mixed_mode_control': wrong}, 'Office')
    numbers = mm.ARGUMENTS[2:]
    for name in numbers:
        for wrong in ('2', True, float('nan'), float('inf')):
            with pytest.raises(ValueError, match=name):
                mm.check_arguments({name: wrong})
    for name in set(numbers) - {'ventilation_setpoint_offset', 'min_outdoor_temp'}:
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
    # The rule is of the mixed mode
    for control in ('rule', 1, {'B': 'rule'}):
        with pytest.raises(ValueError, match="mixed_mode_control='rule' needs mixed_mode=True"):
            mm.check_call(False, dict(arguments, mixed_mode_control=control), keys)
        assert mm.check_call(True, dict(arguments, mixed_mode_control=control), keys)['mixed_mode_control'] == control
    # (None is the default of an argument: it is not one that was given)
    assert mm.check_call(False, dict(arguments, mixed_mode_control=None), keys)['mixed_mode_control'] is None
    # Each argument, a number or a dictionary by zone, whose values are checked with the name of their zone
    with pytest.raises(ValueError, match=r"max_wind_speed must be 0 or more \(zone 'B'\)"):
        mm.check_call(True, dict(arguments, max_wind_speed={'B': -1}), keys)
    with pytest.raises(ValueError, match=r"opening_factor_max_temp_diff \(6\) must not be below .* \(zone 'A'\)"):
        mm.check_call(True, dict(arguments, opening_factor_min_temp_diff={'A': 8}), keys)
    with pytest.warns(UserWarning, match=r"keys in 'min_outdoor_temp' were not found in the model .*\['C'\]"):
        checked = mm.check_call(True, dict(arguments, min_outdoor_temp={'C': 12, 'A': 10}), keys)
    # ... which it gives back without them, so that they are told of once
    assert checked == dict(arguments, min_outdoor_temp={'A': 10})

    # The zones missing in a dictionary take the default of the argument. That of the rule has its input only with it, as
    # in the ACCIS
    by_zone = mm._zone_arguments(dict(arguments, min_outdoor_temp={'A': 12}, mixed_mode_control={'B': 'rule'}), keys)
    assert (by_zone['A']['min_outdoor_temp'], by_zone['B']['min_outdoor_temp']) == (12, -50)
    assert (by_zone['A']['mixed_mode_control'], by_zone['B']['mixed_mode_control']) == ('default', 'rule')
    assert mm._input_lines('A', by_zone['A']) == [
        'set mixed_mode_A = 1', 'set ventilation_control_A = 4', 'set vent_sp_offset_A = 0',
        'set min_outdoor_temp_A = 12', 'set max_wind_speed_A = 50', 'set vof_max_temp_diff_A = 6',
        'set vof_min_temp_diff_A = 1', 'set vof_min_A = 0.25']
    assert mm._input_lines('B', dict(by_zone['B'], mixed_mode=0))[:4] == [
        'set mixed_mode_B = 0', 'set mixed_mode_control_B = 1', 'set ventilation_control_B = 4',
        'set vent_sp_offset_B = 0']


@pytest.mark.parametrize('load, rule', list(itertools.product([False, True], repeat=2)))
def test_the_lines_of_the_program_of_a_zone(load, rule):
    lines = mm.program_lines('ePMV', 'Z', WINDOWS, load=load, rule=rule, design_day='DesignDay_2')
    # What the HVAC system did: its coils, or the load to the setpoints of its thermostat
    assert ('set load_read_Z = LoadToSetpoint_Z' in lines) == load
    assert ('set cool_coil_read_Z = CoolCoil_Z' in lines) == (not load)
    # The index of the zone and its setpoints are those of the programs of the index
    for line in ('set mm_low = ePMV_H_SP_Z', 'set mm_high = ePMV_C_SP_Z', 'set mm_index = ePMV_Z',
                 'set ePMV_V_SP_Z = mm_mid + vent_sp_offset_Z'):
        assert line in lines
    closed = 'if (mixed_mode_Z == 0) || (People_Occupant_Count_Z == 0) || (DesignDay_2 == 1)'
    assert (closed in lines) == rule and (
        'if (mixed_mode_Z == 1) && (People_Occupant_Count_Z > 0) && (DesignDay_2 == 0)' in lines) == (not rule)
    # Each window gets the opening factor of its zone, and the thermostat has no setpoints while it is above 0
    position = lines.index('if vent_open_factor_Z > 0')
    assert lines[position - 2:position] == [f'set {window} = vent_open_factor_Z' for window in WINDOWS]
    assert lines[position + 1:] == [
        'set PMV_H_SP_act_Z = -100', 'set PMV_C_SP_act_Z = 100', 'set Air_H_SP_act_Z = -100',
        'set Air_C_SP_act_Z = 100', 'set vent_hours_Z = ZoneTimeStep', 'else', 'set Air_H_SP_act_Z = Null',
        'set Air_C_SP_act_Z = Null', 'set vent_hours_Z = 0', 'endif']
    # The lines of the rule of the ACCIS, with the names of this program, only with it
    assert any('WinReason_Z' in line or 'index_per_k_Z' in line for line in lines) == rule
    if rule:
        names = wr.RuleNames(
            zone='Z', operative='opt_read_Z', air='airt_read_Z', radiant='radt_read_Z', outdoor='outt_read_Z',
            heating_setpoint='mm_low_t_Z', cooling_setpoint='mm_high_t_Z', ventilation_setpoint='mm_vsp_t_Z',
            closed=closed[len('if '):], cooled='load_read_Z < 0' if load else 'cool_coil_read_Z > 0',
            not_cooled='load_read_Z >= 0' if load else 'cool_coil_read_Z <= 0',
            heated='load_read_Z > 0' if load else 'heat_coil_read_Z > 0', wind='wind_read_Z',
            max_wind='max_wind_speed_Z', min_outdoor='min_outdoor_temp_Z')
        own = wr.rule_lines(names, opened=['set vent_open_factor_Z = WinOpening'], closed=['set vent_open_factor_Z = 0'])
        first = lines.index(own[0])
        assert lines[first - 1] == 'set WinOpening = mm_vof' and lines[first:first + len(own)] == own
    # EnergyPlus allows five levels of nested IF blocks
    depth = most = 0
    for line in lines:
        word = line.split()[0].lower()
        depth += (word == 'if') - (word == 'endif')
        most = max(most, depth)
    assert depth == 0 and most <= 5
    # The state of the zones with the rule
    lines = mm.init_program_lines(['A', 'B'])
    assert lines[:len(mm.STATE)] == [*wr.init_program_lines(['A']), 'set index_per_k_A = 0.3', 'set mm_band_A = 0']
    assert [line.split()[1] for line in lines] == [f'{name}_{zone}' for zone in 'AB' for name in mm.STATE]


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


def _rule_state(erl):
    return erl.get('WinReason_Z'), tuple(erl.get(f'mm_{level}_t_Z') for level in ('low', 'high', 'vsp'))


def test_the_setpoints_of_the_index_as_operative_temperatures():
    erl = _zone(rule=True)
    # Before the thermostat says how much the index grows, 0.3 for each kelvin of the operative temperature: the zone is
    # at 25 °C with an index of 0.3, 0.1 below its cooling setpoint, 0.7 above the heating one and 0.3 above the middle
    assert _timestep(erl, 0.3, outdoor=30.0) == CLOSED
    assert erl.get('index_per_k_Z') == 0.3
    assert _rule_state(erl) == (2, pytest.approx((25 - 0.7 / 0.3, 25 + 0.1 / 0.3, 25 - 0.3 / 0.3)))
    # Then, by the air temperatures to which the thermostat turned its setpoints in the previous timestep: 20 and
    # 26.4 °C are 3.2 K of the operative temperature for 0.8 of the index
    assert _timestep(erl, 0.3, outdoor=30.0) == CLOSED
    assert erl.get('index_per_k_Z') == pytest.approx(0.25)
    assert _rule_state(erl) == (2, pytest.approx((22.2, 25.4, 23.8)))
    # The index of the timestep is where they start: at a setpoint, that is the temperature of the zone, whatever the
    # index grows; the ventilation setpoint has its offset
    _timestep(erl, 0.4, outdoor=30.0, operative=26.1, thermostat=(21.0, 25.0), offset=0.2)
    assert erl.get('index_per_k_Z') == pytest.approx(0.4)
    assert _rule_state(erl) == (2, pytest.approx((24.1, 26.1, 25.6)))
    # A cooling setpoint below neutral is 0 in the thermostat
    _timestep(erl, 0.2, outdoor=30.0, high=-0.1, thermostat=(20.0, 23.2))
    assert _rule_state(erl)[1] == pytest.approx((25 - 0.6 / 0.5, 25 - 0.2 / 0.5, 25 - 0.4 / 0.5))
    # What the thermostat had without occupants (its setpoints are -100 and 100 then), or with the windows open, says
    # nothing of the index: the last value stays
    _timestep(erl, 0.2, outdoor=30.0, occupants=0.0)
    kept = erl.get('index_per_k_Z')
    _timestep(erl, 0.2, outdoor=30.0, thermostat=(12.8, 40.0))
    assert erl.get('index_per_k_Z') == kept == pytest.approx(2 * 0.4 / 6.4)
    assert _timestep(erl, 0.3, outdoor=22.0, cooling=500.0) == pytest.approx(_opened(0.7))
    assert erl.get('index_per_k_Z') == pytest.approx(0.25) and erl.get('mm_band_Z') == 0
    _timestep(erl, 0.2, outdoor=22.0, thermostat=(-100.0, 100.0))
    assert erl.get('index_per_k_Z') == pytest.approx(0.25)


def test_the_rule_opens_the_windows_of_a_zone_that_is_cooled():
    def first(**arguments):
        erl = _zone(rule=True)
        # (a timestep without occupants before, which leaves the zone with what the index grows by itself: 0.3)
        erl.set('index_per_k_Z', 0.25)
        result = _timestep(erl, **dict(dict(index=0.35, cooling=900.0, outdoor=22.0, minimum_factor=1.0), **arguments))
        reason = erl.get('WinReason_Z')
        assert (result == pytest.approx(_opened(1.0))) == (reason == 1) and (result == CLOSED) == (reason != 1)
        return reason

    # The coil keeps the zone at 25 °C, 0.2 K below its cooling setpoint, with its air at 24 and its surfaces at 26: with
    # the windows open, 25 °C at most. 'default' keeps them closed
    assert first() == 1 and _timestep(_zone(), 0.35, cooling=900.0, outdoor=22.0) == CLOSED
    # 2, 3, 4, 5 and 6, as in the ACCIS: an outdoor air as warm as that of the zone; no need of the windows; an outdoor
    # air with which the zone could be cold (its heating setpoint is at 22 °C); windows that would not keep it below its
    # cooling setpoint (25.2 °C); and the limits of the outdoor temperature and of the wind, a heated zone, and an
    # opening factor of 0 (with surfaces below the cooling setpoint)
    assert first(outdoor=24.0) == 2 and first(index=0.0) == 3
    assert first(outdoor=17.9) == 4 and first(outdoor=18.1) == 1
    assert first(outdoor=22.9) == 5 and first(outdoor=22.7) == 1
    assert first(minimum_outdoor=22.0) == first(wind=8.0, maximum_wind=7.0) == first(heating=100.0) == 6
    assert first(outdoor=19.5, minimum_factor=0.0, widest=5.0, radiant=25.1, air=24.9) == 6
    # Nobody in the zone, the design days, and an input of 0, which keeps them closed
    assert first(occupants=0.0) == first(design_day=1.0) == first(mode=0.0) == 0
    # With an opening factor of 0.7 the rule expects less of them, and they stay closed
    assert first(minimum_factor=0.25) == 5
    # The windows stay open while the zone goes on within its setpoints; and they close when it is about to go above the
    # cooling one, with the setpoints back in the thermostat
    erl = _zone(rule=True)
    assert _timestep(erl, 0.35, cooling=900.0, outdoor=22.0, minimum_factor=1.0) == _opened()
    assert _timestep(erl, 0.30, operative=24.8, outdoor=22.0) == pytest.approx(_opened(0.73))
    assert _timestep(erl, 0.38, operative=25.0, outdoor=22.0) == CLOSED and erl.get('WinReason_Z') == 5
    # The cooling is also the load to the cooling setpoint that the thermostat of another HVAC system asked for
    erl = _zone(load=True, rule=True)
    assert _timestep(erl, 0.35, heating=300.0, outdoor=22.0, minimum_factor=1.0) == CLOSED
    assert erl.get('WinReason_Z') == 6
    assert _timestep(erl, 0.35, cooling=300.0, outdoor=22.0, minimum_factor=1.0) == _opened()
    assert erl.get('load_read_Z') == -300.0


def _random_zone(count, seed):
    """Random values of a zone that drifts around the middle of its setpoints, timestep by timestep, as :func:`_timestep`
    takes them (with occupants in most of them), with what its thermostat followed in the previous timestep."""
    random = np.random.default_rng(seed)
    operative, outdoor = np.empty(count), np.empty(count)
    level, out = 25.0, 20.0
    for row in range(count):
        level = operative[row] = level + 0.08 * (24.9 - level) + random.uniform(-0.45, 0.45)
        out = outdoor[row] = out + 0.05 * (20.5 - out) + random.uniform(-1.2, 1.2)
    radiant = operative + random.uniform(-0.6, 0.9, count)
    cooling = np.where((operative > 24.8) & (random.random(count) < 0.6), 800.0, 0.0)
    heating = np.where((cooling == 0) & (random.random(count) < 0.08), 300.0, 0.0)
    growth = random.uniform(0.22, 0.36, count)
    middle = random.uniform(21.0, 24.0, count)
    return dict(
        index=(operative - 24.5) * 0.28 + random.uniform(-0.05, 0.05, count), operative=operative, outdoor=outdoor,
        radiant=radiant, air=2 * operative - radiant, cooling=cooling, heating=heating,
        wind=random.choice([2.0, 6.0, 7.0], count, p=[0.8, 0.15, 0.05]),
        occupants=random.choice([0.0, 2.0], count, p=[0.04, 0.96]),
        design_day=random.choice([0.0, 1.0], count, p=[0.98, 0.02]),
        thermostat=np.column_stack([middle - (HIGH - LOW) / growth, middle + (HIGH - LOW) / growth]))


def _at(values, row):
    return {name: (tuple(value[row]) if value.ndim == 2 else float(value[row])) for name, value in values.items()}


@pytest.mark.parametrize('load', [False, True])
def test_the_rule_is_that_of_the_accis_with_the_setpoints_as_temperatures(load):
    # The program of a zone with the setpoints of the index and that of a zone of the ACCIS whose setpoint temperatures
    # are those to which the first one turns them, with ventilation control 2, in 4000 timesteps in a row
    zone = _zone(load, rule=True)
    accis = erl_of({'Rule': wr.rule_program_lines('Z', ['Z_Win'], existing_hvac=load),
                    wr.INIT_PROGRAM: wr.init_program_lines(['Z'])})
    accis.run(wr.INIT_PROGRAM)
    values, reasons = _random_zone(4000, 20261228), []
    for row in range(4000):
        own = _at(values, row)
        result = _timestep(zone, maximum_wind=6.0, minimum_outdoor=10.0, **own)
        reason, (low, high, middle) = _rule_state(zone)
        for name, value in dict(
                Z_OpT=own['operative'], Z_OutT=own['outdoor'], Z_RadT=own['radiant'], Z_AirT=own['air'],
                Z_WindSpeed=own['wind'], Z_CoolCoil=own['cooling'], Z_HeatCoil=own['heating'],
                Z_LoadToSetpoint=own['heating'] - own['cooling'], Occ_count_Z=own['occupants'], roundedAHST=low,
                roundedACST=high, VST=middle, MinOutTemp=10.0, MaxWindSpeed=6.0, VentCtrl=2.0, HVACmode=2.0,
                DesignDay=own['design_day'], ZoneTimeStep=STEP, Z_Win_MyVOF=zone.get('mm_vof')).items():
            accis.set(name, value)
        accis.run('Rule')
        assert reason == accis.get('WinReason_Z') and result[0] == accis.get('Z_Win_VentOpenFact'), row
        assert all(zone.get(f'{name}_Z') == accis.get(f'{name}_Z') for name in wr.STATE), row
        reasons.append(reason)
    assert set(reasons) == {0, 1, 2, 3, 4, 5, 6} and reasons.count(1) > 200


@pytest.mark.parametrize('load, rule', list(itertools.product([False, True], repeat=2)))
def test_check_2_expects_what_the_program_gives(load, rule):
    # The opening factor that check 2 of verify_accim_simulation expects from the values that the program reports is
    # that of the program itself, in some thousands of timesteps in a row, and so are, with the rule, its decision, what
    # the index grows and the setpoints as temperatures
    from accim.utils.verification import _pmv_mixed_mode_opening, _pmv_setpoint_temperatures

    count = 4000
    inputs = dict(mixed_mode=1.0, ventilation_setpoint_offset=0.05, min_outdoor_temp=12.0, max_wind_speed=6.0,
                  opening_factor_max_temp_diff=5.0, opening_factor_min_temp_diff=1.5, min_opening_factor=0.0)
    if rule:
        inputs['mixed_mode_control'] = 1.0
    given = _random_zone(count, 20261224 + 2 * load + rule)
    erl = _zone(load, rule)
    names = ['vent_open_factor_Z', 'aPMV_V_SP_Z']
    if rule:
        names += ['WinReason_Z', 'mm_low_t_Z', 'mm_high_t_Z', 'mm_vsp_t_Z', 'index_per_k_Z']
    found = {name: np.empty(count) for name in names}
    for row in range(count):
        _timestep(erl, offset=0.05, minimum_outdoor=12.0, maximum_wind=6.0, widest=5.0, narrowest=1.5,
                  minimum_factor=0.0, **_at(given, row))
        for name in names:
            found[name][row] = erl.get(name)
    opening = found['vent_open_factor_Z']
    cooling, heating = given['cooling'], given['heating']
    # The thermostat that the outputs have is that of each timestep, which the program of the next one reads
    thermostat = [np.r_[given['thermostat'][1:, side], np.nan] for side in (0, 1)]
    values = dict(
        given, low=np.full(count, LOW), high=np.full(count, HIGH), occupied=given['occupants'] * STEP,
        hvac_off=(cooling == 0) & (heating == 0), cooled=cooling, heated=heating, found=opening, hours=STEP,
        thermostat=thermostat)
    if rule:
        values.update(low_temperature=found['mm_low_t_Z'], high_temperature=found['mm_high_t_Z'],
                      ventilation_temperature=found['mm_vsp_t_Z'], growth=found['index_per_k_Z'])
    # Without warm-up days, the state is known from the first timestep; with them, not until it cannot matter
    for first in (None, 1700):
        starts = np.arange(count) == first
        expected, setpoint, reasons = _pmv_mixed_mode_opening(values, inputs, starts)
        np.testing.assert_allclose(setpoint, found['aPMV_V_SP_Z'])
        known = np.isfinite(expected)
        np.testing.assert_allclose(expected[known], opening[known], atol=1e-9)
        assert known.all() if not rule else (known.mean() > 0.97 and not known[0])
        if not rule:
            assert reasons is None
            continue
        said = np.isfinite(reasons)
        np.testing.assert_array_equal(reasons[said], found['WinReason_Z'][said])
        assert said.mean() > 0.95 and not said[~known].any()
        # Where it does not know what the rule decides, the decision that the EMS reports: it checks every timestep
        reported = dict(values, decision=found['WinReason_Z'])
        np.testing.assert_allclose(_pmv_mixed_mode_opening(reported, inputs, starts)[0], opening, atol=1e-9)
        # ... and it sees a zone whose windows never open: in all the timesteps in which the rule opens them but a few,
        # where it takes them for closed in the previous one, as they are, and knows that it would not; and it expects
        # them open in a few others, since it forgets what kept them closed, and the program measured it again
        never = dict(values, found=np.zeros(count))
        alone = _pmv_mixed_mode_opening(never, inputs, starts)[0]
        expected = _pmv_mixed_mode_opening(dict(never, decision=found['WinReason_Z']), inputs, starts)[0]
        assert (expected > 0).sum() > 200
        np.testing.assert_allclose(expected[np.isnan(alone)], opening[np.isnan(alone)], atol=1e-9)
        assert (np.abs(expected - opening) > 1e-9).mean() < 0.05
        # ... and without that decision, once they have been closed for the hours after which the rule forgets what kept
        # them so
        closed = round(wr.FORGETS_AFTER / STEP)
        for start in (0, first or 0):
            assert not np.nansum(alone[start:start + closed])
        assert (alone > 0).sum() > 200
        growth, temperatures = _pmv_setpoint_temperatures(values, setpoint, starts)
        measured = np.isfinite(growth)
        np.testing.assert_allclose(growth[measured], found['index_per_k_Z'][measured])
        assert 0.4 < measured.mean() < 1 and (first is None or not measured[first])
        for name, variable in (('low_temperature', 'mm_low_t_Z'), ('high_temperature', 'mm_high_t_Z'),
                               ('ventilation_temperature', 'mm_vsp_t_Z')):
            np.testing.assert_allclose(temperatures[name], found[variable])
    # Open, closed, and with several opening factors
    assert 0.02 < (opening > 0).mean() < 0.6 and len(set(np.round(opening, 3))) > 3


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
    building = _mixed_mode_model(tmp_path / 'b', apply, **BY_TEMPERATURES)
    assert mm.has_mixed_mode(building) and sorted(mm.mixed_mode_zones(building)) == sorted(ZONES)
    programs, plain_programs = _programs(building), _programs(plain)
    for zone in ZONES:
        # The inputs, after those of the index; the program, after those of the index, with its calling manager
        inputs = programs[f'set_zone_input_data_{zone}']
        assert inputs[:len(plain_programs[f'set_zone_input_data_{zone}'])] == plain_programs[
            f'set_zone_input_data_{zone}']
        assert inputs[-8:] == mm._input_lines(zone, dict(mm.DEFAULTS, mixed_mode=1, ventilation_control=2))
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
    # With 'default', neither the program of the state of the rule nor the sensors that only the rule reads
    assert mm.INIT_PROGRAM not in _names(building, 'EnergyManagementSystem:Program')
    assert not [sensor for sensor in _names(building, 'EnergyManagementSystem:Sensor')
                if sensor.startswith(('AirT_', 'RadT_', 'ThermostatHeating_', 'ThermostatCooling_'))]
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
    building = _mixed_mode_model(tmp_path, **BY_TEMPERATURES, mixed_mode_control={'Block1:Zone1': 'rule'})
    assert mm.mixed_mode_zones(building)['Block1_Zone1']['mixed_mode_control'] == 1
    inputs = {item.argument for item in mm.INPUTS}
    assert set(mm.mixed_mode_zones(building)['Block1_Zone1']) == inputs
    assert set(mm.mixed_mode_zones(building)['Block1_Zone2']) == inputs - {'mixed_mode_control'}
    programs = _programs(building)
    assert programs[mm.INIT_PROGRAM] == mm.init_program_lines(['Block1_Zone1'])
    assert any('WinReason_Block1_Zone1' in line for line in programs['apply_mixed_mode_Block1_Zone1'])
    assert not any('WinReason' in line for line in programs['apply_mixed_mode_Block1_Zone2'])
    # The sensors that only the rule reads, in its zone: the temperatures of the air and of the surfaces, and the air
    # temperatures that the thermostat follows
    sensors = {str(sensor.Name): (str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name),
                                  str(sensor.OutputVariable_or_OutputMeter_Name))
               for sensor in building.idfobjects['EnergyManagementSystem:Sensor']}
    assert {name: sensors.get(f'{name}_Block1_Zone1') for name in mm._RULE_SENSORS} == {
        'AirT': ('Block1:Zone1', 'Zone Mean Air Temperature'),
        'RadT': ('Block1:Zone1', 'Zone Mean Radiant Temperature'),
        'ThermostatHeating': ('Block1:Zone1', mm.THERMOSTAT_OUTPUTS[0]),
        'ThermostatCooling': ('Block1:Zone1', mm.THERMOSTAT_OUTPUTS[1])}
    assert not [name for name in mm._RULE_SENSORS if f'{name}_Block1_Zone2' in sensors]
    [manager] = [m for m in building.idfobjects['EnergyManagementSystem:ProgramCallingManager']
                 if m.Name == mm.INIT_PROGRAM]
    assert manager.EnergyPlus_Model_Calling_Point == 'BeginNewEnvironment'

    erl, called = _erl(building)
    erl.run(mm.INIT_PROGRAM)
    values = {'DayOfYear': 200, 'ZoneTimeStep': STEP, 'DesignDay': 0, 'AirT_Block1_Zone1': 24.6,
              'RadT_Block1_Zone1': 25.4, 'ThermostatHeating_Block1_Zone1': 20.0,
              'ThermostatCooling_Block1_Zone1': 25.0}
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
    # With the coils cooling just below the cooling setpoint, only the zone with the rule has its windows open
    cooling = {**{f'PMV_{zone}': 0.35 for zone in ZONES}, **{f'CoolCoil_{zone}': 800.0 for zone in ZONES}}
    result = timestep(**cooling)
    setpoint = 0.4 / (1 - 0.293 * 0.4)
    assert result['Block1_Zone1'] == opened and erl.get('WinReason_Block1_Zone1') == 1
    assert result['Block1_Zone2'] == (0, pytest.approx(-0.4 / (1 + 0.293 * 0.4)), pytest.approx(setpoint), None, None)
    # ... and with an outdoor air warmer than that of the zone it closes them in the next timestep, in which the two are
    # of the same moment (with a difference of 0.2 K with its operative temperature, they are open in full)
    assert timestep(**cooling, OutT_Block1_Zone1=24.8)['Block1_Zone1'] == (1, *opened[1:])
    assert timestep(**cooling, OutT_Block1_Zone1=24.8)['Block1_Zone1'][0] == 0
    assert erl.get('WinReason_Block1_Zone1') == 2
    # Without occupants, closed, and the thermostat as apply_aPMV_<zone> leaves it
    empty = {f'People_Occupant_Count_{zone}': 0.0 for zone in ZONES}
    assert timestep(**empty) == {zone: (0, -100, 100, None, None) for zone in ZONES}


def test_the_model_can_get_the_mixed_mode_afterwards_and_again(tmp_path):
    building = _mixed_mode_model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        assert sorted(mm.add_mixed_mode(building, ventilation_control=2, min_outdoor_temp=12,
                                        verbose=False)) == sorted(ZONES)
    direct = _mixed_mode_model(tmp_path / 'direct', **BY_TEMPERATURES, min_outdoor_temp=12)
    assert _objects(building) == _objects(direct)
    # Again, with other arguments: only its inputs change, without a warning
    before = _objects(building)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        mm.add_mixed_mode(building, ventilation_control=2, min_outdoor_temp=12, verbose=False)
        assert _objects(building) == before
        mm.add_mixed_mode(building, ventilation_control=2, max_wind_speed={'Block1:Zone2': 8}, verbose=False)
    zones = mm.mixed_mode_zones(building)
    assert (zones['Block1_Zone1']['max_wind_speed'], zones['Block1_Zone2']['max_wind_speed']) == (50, 8)
    assert zones['Block1_Zone1']['min_outdoor_temp'] == -50
    # The inputs of all the zones, for the parametric module: the rule comes with its program and its state
    mm.set_mixed_mode_inputs(building, mixed_mode_control=1)
    zones = mm.mixed_mode_zones(building)
    for zone in ZONES:
        assert zones[zone]['mixed_mode_control'] == 1
        assert any('WinReason' in line for line in _programs(building)[f'apply_mixed_mode_{zone}'])
    assert _programs(building)[mm.INIT_PROGRAM] == mm.init_program_lines(mm.mixed_mode_zones(building))
    # The other arguments keep what each zone has; 0 keeps the windows of the zones closed
    mm.set_mixed_mode_inputs(building, mixed_mode=0, ventilation_setpoint_offset=0.1)
    zones = mm.mixed_mode_zones(building)
    assert [(z['mixed_mode'], z['ventilation_setpoint_offset'], z['mixed_mode_control'], z['max_wind_speed'])
            for z in (zones['Block1_Zone1'], zones['Block1_Zone2'])] == [(0, 0.1, 1, 50), (0, 0.1, 1, 8)]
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
        apmv.apply_apmv_setpoints(building, output_frequencies=['timestep'], **BY_TEMPERATURES, max_wind_speed=9,
                                  verbose=False)
    direct = _mixed_mode_model(tmp_path / 'again', **BY_TEMPERATURES, max_wind_speed=9)
    assert {key: sorted(objects) for key, objects in _objects(building).items()} == {
        key: sorted(objects) for key, objects in _objects(direct).items()}


def test_the_changeover_of_a_development_version_is_refused(tmp_path):
    # From 2026-12-24 to 2026-12-28 (never in a published version) the zones could have a changeover from the cooling to
    # the windows, with other inputs and variables: this version left them in the model without a word
    import pandas as pd

    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf
    from accim.sim.ems.mixed_mode_control import check_parameters

    building = _mixed_mode_model(tmp_path, mixed_mode=True)
    program = building.getobject('EnergyManagementSystem:Program', 'set_zone_input_data_Block1_Zone2')
    program.obj[2:] = [*program.fieldvalues[2:], 'set changeover_temp_diff_Block1_Zone2 = 2']
    before = _objects(building)
    for change in (lambda: apmv.apply_apmv_setpoints(building, mixed_mode=True, verbose=False),
                   lambda: apmv.apply_apmv_setpoints(building, mixed_mode=True, mixed_mode_control='rule',
                                                     verbose=False),
                   lambda: apmv.apply_apmv_setpoints(building, verbose=False),
                   lambda: mm.add_mixed_mode(building, verbose=False),
                   lambda: mm.set_mixed_mode_inputs(building, min_outdoor_temp=12),
                   lambda: apmv.change_adaptive_coeff(building, pd.DataFrame(
                       {'adaptive_coefficient_cooling': [0.3], 'adaptive_coefficient_heating': [-0.3],
                        'underscore_zonename': ['Block1_Zone1']})),
                   lambda: check_parameters([building], {'pmv_min_outdoor_temp': [5, 10]}),
                   # Without the ACCIS, those that add it, or its VRF systems, took it too
                   lambda: apmv.add_vrf_system(building, verbose=False),
                   *(lambda given=given: add_accis_to_idf(
                       building, supply_air_temp_input_method='temperature difference', output_type='standard',
                       output_frequencies=['hourly'], keep_existing_outputs=False, verbose=False, **given)
                     for given in (dict(script_type='vrf_ac', setpoint_type='pmv'),
                                   dict(script_type='vrf_ac', setpoint_type='temperature')))):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            with pytest.raises(ValueError, match=r"'Block1_Zone2' has the changeover .* of a development version"):
                change()
        assert _objects(building) == before


def test_a_second_call_requests_the_outputs_of_the_rule_at_timestep_frequency_only(tmp_path):
    # The functions of the setpoints request all the outputs of the EMS of the model, which has those of the rule in
    # the second call: until 2026-12-29 they requested them at the other frequencies too, whose averages say nothing
    from accim.sim import apmv

    rule = dict(BY_TEMPERATURES, mixed_mode_control='rule')
    building = _mixed_mode_model(tmp_path, **rule)

    def requested(frequency):
        return {str(output.Variable_Name) for output in building.idfobjects['Output:Variable']
                if str(output.Reporting_Frequency).lower() == frequency}

    of_rule = {f'{output}_{zone}' for output in mm.RULE_OUTPUTS for zone in ZONES}
    assert of_rule <= requested('timestep')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_apmv_setpoints(building, output_frequencies=['timestep', 'hourly'], verbose=False, **rule)
    assert of_rule <= requested('timestep') and not of_rule & requested('hourly')
    # The others are requested at both
    assert {f'aPMV_{zone}' for zone in ZONES} <= requested('timestep') & requested('hourly')


def _sorted_objects(building):
    """The objects of a model by type, whatever their order among those of their type."""
    return {key: sorted(objects) for key, objects in _objects(building).items()}


def test_what_a_zone_no_longer_has_goes_with_it(tmp_path):
    # The mixed mode given again with 'default' to zones that had the rule: the model is that of the mixed mode without
    # it (no output of its decision, which no program would set; no sensor of its own, no variable of its state)
    plain = _mixed_mode_model(tmp_path / 'plain', **BY_TEMPERATURES, min_outdoor_temp=12)
    building = _mixed_mode_model(tmp_path / 'a', **BY_TEMPERATURES, min_outdoor_temp=12, mixed_mode_control='rule')
    assert [o for o in building.idfobjects['Output:Variable'] if o.Variable_Name.startswith('Window Decision_')]
    assert 'RadT_Block1_Zone1' in _names(building, 'EnergyManagementSystem:Sensor')
    mm.add_mixed_mode(building, ventilation_control=2, min_outdoor_temp=12, verbose=False)
    assert _sorted_objects(building) == _sorted_objects(plain)
    assert all('mixed_mode_control' not in inputs for inputs in mm.mixed_mode_zones(building).values())
    # ... and in one zone only: the other keeps the rule, and the program of its state
    building = _mixed_mode_model(tmp_path / 'b', **BY_TEMPERATURES, mixed_mode_control='rule')
    one = _mixed_mode_model(tmp_path / 'c', **BY_TEMPERATURES, mixed_mode_control={'Block1:Zone1': 'rule'})
    mm.add_mixed_mode(building, mixed_mode_control={'Block1:Zone1': 'rule'}, ventilation_control=2, verbose=False)
    assert _sorted_objects(building) == _sorted_objects(one)
    assert _programs(building)[mm.INIT_PROGRAM] == mm.init_program_lines(['Block1_Zone1'])
    # A sensor of another program of the model with one of those names stays (here, one that reads that of the air)
    building = _mixed_mode_model(tmp_path / 'f', **BY_TEMPERATURES, mixed_mode_control='rule')
    building.newidfobject('EnergyManagementSystem:Program', Name='Own', Program_Line_1='set OwnValue = AirT_Block1_Zone1')
    mm.add_mixed_mode(building, ventilation_control=2, verbose=False)
    sensors = _names(building, 'EnergyManagementSystem:Sensor')
    assert 'AirT_Block1_Zone1' in sensors and 'AirT_Block1_Zone2' not in sensors and 'RadT_Block1_Zone1' not in sensors
    # The load to the setpoints of the thermostats in place of the coils, in a model in mixed mode that reads them:
    # the model is that of the mixed mode given with hvac_sensors='load' from the beginning
    load = _mixed_mode_model(tmp_path / 'd')
    mm.add_mixed_mode(load, ventilation_control=2, hvac_sensors='load', verbose=False)
    building = _mixed_mode_model(tmp_path / 'e', **BY_TEMPERATURES)
    assert 'CoolCoil_Block1_Zone1' in _names(building, 'EnergyManagementSystem:Sensor')
    mm.add_mixed_mode(building, ventilation_control=2, hvac_sensors='load', verbose=False)
    assert _sorted_objects(building) == _sorted_objects(load)
    sensors = _names(building, 'EnergyManagementSystem:Sensor')
    assert 'LoadToSetpoint_Block1_Zone1' in sensors and 'CoolCoil_Block1_Zone1' not in sensors
    assert not [o for o in building.idfobjects['Output:Variable'] if 'Coil Rate Read by the EMS' in o.Variable_Name]
    for zone in ZONES:
        windows = mm._zone_windows(building.getobject('EnergyManagementSystem:Program', f'apply_mixed_mode_{zone}'))
        assert _programs(building)[f'apply_mixed_mode_{zone}'] == mm.program_lines('aPMV', zone, windows, load=True)
    # (None keeps what the programs of a model in mixed mode read)
    before = _objects(building)
    mm.add_mixed_mode(building, ventilation_control=2, verbose=False)
    assert _objects(building) == before


def test_the_inputs_can_be_given_one_after_the_other_in_any_order(tmp_path):
    # The parameters of a simulation of the parametric module come one after the other
    building = _mixed_mode_model(tmp_path / 'a', **BY_TEMPERATURES)
    # 1. The rule before the other inputs, and after them: the same objects (those of the rule, added later than the
    # others, are in another place among those of their type; the programs run in the same order)
    mm.set_mixed_mode_inputs(building, mixed_mode_control=1)
    mm.set_mixed_mode_inputs(building, max_wind_speed=9)
    after = _mixed_mode_model(tmp_path / 'c', **BY_TEMPERATURES)
    mm.set_mixed_mode_inputs(after, max_wind_speed=9)
    mm.set_mixed_mode_inputs(after, mixed_mode_control='rule')
    direct = _mixed_mode_model(tmp_path / 'b', **BY_TEMPERATURES, max_wind_speed=9, mixed_mode_control='rule')
    first, second, third = _objects(building), _objects(after), _objects(direct)
    assert {key: sorted(objects) for key, objects in first.items()} == {
        key: sorted(objects) for key, objects in second.items()} == {
        key: sorted(objects) for key, objects in third.items()}
    for key in ('ENERGYMANAGEMENTSYSTEM:PROGRAM', 'ENERGYMANAGEMENTSYSTEM:PROGRAMCALLINGMANAGER'):
        assert first[key] == second[key] == third[key]
    # 2. 'default' takes the rule from the zones, with what is its own, and keeps the other inputs
    mm.set_mixed_mode_inputs(after, mixed_mode_control=0)
    default = _mixed_mode_model(tmp_path / 'd', **BY_TEMPERATURES, max_wind_speed=9)
    assert _sorted_objects(after) == _sorted_objects(default)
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
                               (dict(mixed_mode_control='rule'), 'needs mixed_mode=True'),
                               (dict(ventilation_control=2), 'ventilation_control=2 needs mixed_mode=True'),
                               (dict(mixed_mode=True, min_opening_factor=2), 'min_opening_factor must be 1 or less'),
                               (dict(mixed_mode=True, mixed_mode_control='trial_and_lock'),
                                "mixed_mode_control must be 'default' or 'rule'")):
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
    # The mixed mode closes them on the design days itself, with those schedules, so the program with which
    # add_vrf_system() did it is gone, with its actuators (until 2026-12-26 it stayed: the flow was 0 with both, and
    # the design loads are the same)
    assert 'CloseWindowsOnDesignDays' not in programs
    assert not [name for name, (_, kind, _) in actuators.items() if kind == 'Zone Ventilation']
    assert all('DesignDay' in ' '.join(programs[f'apply_mixed_mode_{zone}']) for zone in zones)


def test_the_natural_ventilation_object_of_a_zone_list_after_the_vrf_systems(tmp_path):
    # A natural ventilation object of a ZoneList, in a model whose zones have Space objects with other names:
    # EnergyPlus names its instances after the spaces ('<space> NatVent'), and add_vrf_system gives the program of the
    # design days an actuator of the flow rate of each one. The mixed mode replaces the object with one per zone
    # ('<zone> NatVent'), so the model no longer has those instances, with whose actuators EnergyPlus would stop; and
    # it closes the windows of its zones on the design days itself, so the program goes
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
    # In mixed mode, the two instances of the list are other ones, and the program and its actuators are gone
    building, before, instances, actuators = model(tmp_path / 'mixed', True)
    assert len(mm.mixed_mode_zones(building)) == 2
    gone = [name for name in before if name not in instances]
    assert len(gone) == 2 and all(name.endswith(' NatVent') for name in gone)
    assert actuators == {} and 'CloseWindowsOnDesignDays' not in _programs(building)
    # None of the removed actuators is left in the EMS programs of the model
    assert not [line for program in _programs(building).values() for line in program if '_DesignDayFlow' in line]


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


#: Setpoints of the index with which the rule opens the windows of the models of the tests in the days that they
#: simulate: with those of ±0.4 or ±0.5, a band of 1 to 3 K, it leaves them closed (the outdoor air would make the zone
#: cold, or the windows would not keep it below its cooling setpoint)
WIDE = dict(pmv_cooling_setpoint=0.7, pmv_heating_setpoint=-0.7)


@needs_energyplus
@pytest.mark.parametrize('arguments, begin, end, least', [
    # Four days of January, in which the open windows cool the air of the sample model below the minimum dry-bulb
    # temperature of its Fanger thermostats (12.8 °C): with the PMV setpoints of a zone without occupants alone, its
    # heating coil worked with the windows open (measured on 2026-12-24)
    (dict(), (1, 8), (1, 11), 20),
    # The rule, which opens them while the zone is cooled: four days of November
    (dict(WIDE, mixed_mode_control='rule'), (11, 13), (11, 16), 200)])
def test_no_window_is_open_with_a_coil_with_load_in_energyplus(tmp_path, arguments, begin, end, least):
    building = _mixed_mode_model(tmp_path, **BY_TEMPERATURES, **arguments)
    results, _ = _simulate(tmp_path, building, begin, end)
    opened = after_the_cooling = 0
    for zone in ZONES:
        key = zone.replace('_', ':').upper()
        factor = _column(results, f'Window Opening Factor_{zone}')
        cooling = _column(results, f'{key} VRF INDOOR UNIT DX COOLING COIL', 'Cooling Coil Total Cooling Rate')
        heating = _column(results, f'{key} VRF INDOOR UNIT DX HEATING COIL', 'Heating Coil Heating Rate')
        open_ = factor > 0
        opened += int(open_.sum())
        after_the_cooling += int((open_[1:].to_numpy() & (cooling[:-1] > 0).to_numpy()).sum())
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
    assert opened > least
    # Only the rule opens them in the timestep after one with cooling
    assert (after_the_cooling > 0) == ('mixed_mode_control' in arguments)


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

    found, heated, summary = verify(tmp_path / 'a', _mixed_mode_model(tmp_path / 'a', **BY_TEMPERATURES))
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

    building = _mixed_mode_model(tmp_path / 'b', **BY_TEMPERATURES)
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
    building = _mixed_mode_model(tmp_path / 'c', **BY_TEMPERATURES)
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
    # natural ventilation objects the EMS opens through a schedule of each zone), and the load to the setpoints of the
    # thermostats in place of the coils, with the rule. Four days of September
    from accim.sim import apmv
    from accim.sim.accis import load_idf
    from accim.utils.verification import verify_accim_simulation

    from .golden_master import runner

    tmp_path.mkdir(parents=True, exist_ok=True)
    building = load_idf(str(runner.copy_input_model('osmresschvent', tmp_path)))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
        apmv.set_pmv_input_parameters(building, clothing_insulation=0.6, activity_level=120, air_velocity=0.1,
                                      work_efficiency=0, verbose=False)
        apmv.apply_epmv_setpoints(building, output_frequencies=['timestep'], verbose=False, **WIDE)
        zones = mm.add_mixed_mode(building, hvac_sensors='load', mixed_mode_control='rule', ventilation_control=2,
                                  verbose=False)
    assert len(zones) == 2
    results, model = _simulate(tmp_path, building, (9, 25), (9, 28))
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
    assert opened > 40
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        found = verify_accim_simulation(str(tmp_path / 'ems' / 'run.eso'), str(model),
                                        eplus_install_dir=str(_energyplus_with_api('25.1')),
                                        calculation_tolerance=1e-6)
    assert found.empty and found.attrs['compared'] and not found.attrs['not_checked']


@needs_energyplus
def test_the_mixed_mode_with_another_hvac_system_in_energyplus(tmp_path, capsys):
    # The model with PTACs of the golden master, whose thermostats have operative temperature controls: the setpoints
    # of the PMV in mixed mode with the rule, four days of December. The program reads the load to the setpoints of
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
        apmv.apply_pmv_setpoints(building, output_frequencies=['timestep'], mixed_mode_control='rule', verbose=False,
                                 **BY_TEMPERATURES, **WIDE)
    zones = mm.mixed_mode_zones(building)
    assert sorted(zones) == sorted(ZONES)
    assert all(f'LoadToSetpoint_{zone}' in _names(building, 'EnergyManagementSystem:Sensor') for zone in zones)
    results, model = _simulate(tmp_path, building, (12, 11), (12, 14))
    opened = 0
    for zone in zones:
        key = zone.replace('_', ':').upper()
        open_ = _column(results, f'Window Opening Factor_{zone}') > 0
        opened += int(open_.sum())
        coils = [c for c in results.columns if c.upper().startswith(f'{key} PTAC') and '(TimeStep)' in c
                 and ('Cooling Coil Total Cooling Rate' in c or 'Heating Coil Heating Rate' in c)]
        assert len(coils) == 2
        assert (results[coils].sum(axis=1) > 0).any() and not (open_ & (results[coils].sum(axis=1) > 0)).any()
    assert opened > 40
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
    # Three days of November with the rule in one zone: the EMS of EnergyPlus and the programs run in Python through its
    # API, Null of the actuators of the thermostat included
    def building(folder):
        return _mixed_mode_model(folder, mixed_mode_control={'Block1:Zone1': 'rule'}, **BY_TEMPERATURES, **WIDE)

    ems, _ = _simulate(tmp_path / 'a', building(tmp_path / 'a'), (11, 13), (11, 15))
    api, _ = _simulate(tmp_path / 'b', building(tmp_path / 'b'), (11, 13), (11, 15), backend='api')
    pd.testing.assert_frame_equal(api, ems, check_exact=True)
    # The windows of both zones open in those days
    for zone in ZONES:
        assert (_column(ems, f'Window Opening Factor_{zone}') > 0).sum() > 30


@needs_energyplus
def test_verify_accim_simulation_of_the_mixed_mode(tmp_path):
    # Check 2 of verify_accim_simulation: four days of November of a model with the rule in one zone, and the same
    # outputs against a model whose inputs were changed after the simulation
    from accim.utils.verification import verify_accim_simulation

    building = _mixed_mode_model(tmp_path, mixed_mode_control={'Block1:Zone1': 'rule'}, **BY_TEMPERATURES, **WIDE)
    run_period = building.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month, run_period.Begin_Year = 11, 13, 2002
    run_period.End_Month, run_period.End_Day_of_Month, run_period.End_Year = 11, 16, 2002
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
    # (the decision of the rule is checked with the setpoint temperatures that the EMS reports)
    for arguments, checks in (
            (dict(ventilation_setpoint_offset=0.2), {'Check2_VentilationSetpoint', 'Check2_SetpointTemperatures',
                                                     'Check2_OpeningFactor'}),
            (dict(min_opening_factor=0.5, opening_factor_max_temp_diff=3), {'Check2_OpeningFactor'}),
            (dict(min_outdoor_temp=17), {'Check2_OpeningFactor', 'Check2_WindowDecision'})):
        changed = _model_copy(model, tmp_path / 'changed.idf')
        mm.set_mixed_mode_inputs(changed, **arguments)
        changed.saveas(str(tmp_path / 'changed.idf'))
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            wrong = verify_accim_simulation(str(eso), str(tmp_path / 'changed.idf'),
                                            eplus_install_dir=str(energyplus), calculation_tolerance=1e-6)
        assert set(wrong['check']) == checks, arguments
        assert set(wrong['zone_or_window']) <= set(ZONES)

    # What is not checked is said as in the other checks (": not checked"), so that it counts: a zone without the output
    # of its opening factor; a window without its own
    from accim.utils import verification

    frame = verification.read_eso_using_readvarseso(eso_file_path=str(eso), eplus_install_dir=str(energyplus),
                                                    only_run_period=True, cleanup=False)['data']['Timestep']
    loaded = _model_copy(model, tmp_path / 'again.idf')
    _, lines = verification._pmv_window_mismatches(loaded, {'Timestep': frame}, 1e-6)
    assert not [line for line in lines if 'not checked' in line.lower()]
    air = [column for column in frame.columns if 'Air Temperature Read by the EMS_Block1_Zone1' in str(column[1])
           and 'Outdoor' not in str(column[1])]
    assert len(air) == 1
    _, lines = verification._pmv_window_mismatches(loaded, {'Timestep': frame.drop(columns=air)}, 1e-6)
    [line] = [line for line in lines if 'not checked' in line.lower()]
    assert line.startswith("  'Block1_Zone1': not checked, without the outputs 'Air Temperature Read by the EMS_")
    assert verification._NOT_CHECKED.search(line)
    assert [line for line in lines if line.startswith("  'Block1_Zone2' Check2_OpeningFactor")]
    window = [column for column in frame.columns
              if str(column[1]).strip() == 'AFN Surface Venting Window or Door Opening Factor'][0]
    _, lines = verification._pmv_window_mismatches(loaded, {'Timestep': frame.drop(columns=[window])}, 1e-6)
    [line] = [line for line in lines if 'not checked' in line.lower()]
    assert verification._NOT_CHECKED.search(line)
    assert line.upper().startswith(f"  '{str(window[0]).strip().upper()}': NOT CHECKED, WITHOUT ITS OUTPUT")
    # ... and the setpoints of a thermostat without their outputs, which the mixed mode requests: also what the index
    # grows for each kelvin, in the zone with the rule
    for zone, checks in (('BLOCK1:ZONE1', ['Check2_IndexGrowth', 'Check2_NoSetpoints']),
                         ('BLOCK1:ZONE2', ['Check2_NoSetpoints'])):
        setpoints = [column for column in frame.columns if str(column[1]).strip() == mm.THERMOSTAT_OUTPUTS[0]
                     and str(column[0]).strip().upper() == zone]
        assert len(setpoints) == 1
        _, lines = verification._pmv_window_mismatches(loaded, {'Timestep': frame.drop(columns=setpoints)}, 1e-6)
        lines = [line for line in lines if 'not checked' in line.lower()]
        assert [line.split(': not checked')[0].split()[-1] for line in lines] == checks
        assert all(verification._NOT_CHECKED.search(line) for line in lines)


def _model_copy(path, target):
    from accim.sim.accis import load_idf

    shutil.copy(path, target)
    return load_idf(target)
