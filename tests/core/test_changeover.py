"""Tests of the changeover from the cooling to the windows of mixed mode (:mod:`accim.sim.ems.changeover`, an option
that the author asked for on 2026-12-23): its arguments, its lines in the Erl interpreter of accim (step by step, with
the VRF systems of accim and with the existing HVAC systems), the models that ``modify_accis`` and ``AddAccis`` write,
and, with EnergyPlus, that its results are those of the rule ``ncchg2`` of ``tools/mixed_mode_rules.py``, the same
changeover as that script writes it, with which it was measured."""
import importlib.util
import itertools
import shutil
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from accim.sim.ems import changeover as ch
from accim.sim.ems import program_lines as pl

from .test_comfort_hooks import EPW, SAMPLE_IDF, ZONES, _model, needs_energyplus, needs_idd

REPO = Path(__file__).resolve().parents[2]
#: The setpoints of the zone of the programs: the windows are open between VST and ACST
VST, ACST, AHST = 25.0, 28.0, 21.0
OUTPUTS = ('ACST_Act_Z', 'AHST_Act_Z', 'VentHours_Z', 'Z_Win_VentOpenFact')
STEP = 1 / 6
#: The windows open (the thermostat without a cooling setpoint, and with the heating one that it had: -55 °C in
#: _timestep), and closed with the setpoints of the rule
OPENED, CLOSED = (100.0, -55.0, STEP, 0.4), (ACST, AHST, 0.0, 0.0)


def _erl(programs):
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs

    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    erl.strict = True
    return erl


def _changeover(existing_hvac=False, opening_factor=False):
    """The interpreter of the programs of a zone 'Z' and of its window 'Z_Win' with the changeover, with its state at
    0 (as InitChangeover leaves it). With ``opening_factor``, also the program SetMyVOF_<window> of accim, which
    :func:`_timestep` runs with ``narrowest_difference``."""
    programs = {'Zone': ch.zone_program_lines('Z', existing_hvac),
                'Window': ch.window_program_lines('Z_Win', 'Z', existing_hvac)}
    if opening_factor:
        programs['MyVOF'] = pl.format_lines(pl.SET_MY_VOF, window='Z_Win')
    erl = _erl(programs)
    for line in ch.init_program_lines(['Z']):
        erl.set(line.split()[1], 0.0)
    return erl


def _stock(existing_hvac=False):
    zone = pl.APPLY_AST_MIXED_MODE_EXISTING_HVAC if existing_hvac else pl.APPLY_AST_MIXED_MODE
    window = pl.SET_WINDOW_OPERATION_EXISTING_HVAC if existing_hvac else pl.SET_WINDOW_OPERATION
    return _erl({'Zone': pl.format_lines(zone, zone='Z'), 'Window': pl.format_lines(window, window='Z_Win')})


def _timestep(erl, operative, outdoor, cooling=0.0, heating=0.0, occupants=2.0, wind=3.0, control=2.0, mode=2.0,
              design_day=0.0, volume=300.0, step=STEP, difference=2.0, lock=60.0, trial=20.0, tolerance=0.5,
              air_changes=0.0, minimum_factor=0.25, widest_difference=6.0, narrowest_difference=None):
    """Run the programs for a timestep; the thermostat had 55 and -55 °C. The cooling and the heating are those of the
    coils of the VRF system, and the load to the setpoints of the thermostat of the existing HVAC system. The opening
    factor of the window by the difference between the temperatures (ventilation controls 2 and 3) is 0.4, or, with
    ``narrowest_difference`` (MinTempDiffVOF), that of the program SetMyVOF_<window> for the timestep."""
    values = dict(Z_OpT=operative, Z_OutT=outdoor, Z_WindSpeed=wind, Z_CoolCoil=cooling, Z_HeatCoil=heating,
                  Z_LoadToSetpoint=heating - cooling, Occ_count_Z=occupants, Z_Win_OpT=operative, Z_Win_OutT=outdoor,
                  Z_Win_WindSpeed=wind, Z_Win_CoolCoil=cooling, Z_Win_HeatCoil=heating,
                  Z_Win_LoadToSetpoint=heating - cooling, Z_Win_Occ_count=occupants, Z_Win_MyVOF=0.4,
                  roundedACST=ACST, roundedAHST=AHST, ACSTnoTol=ACST + 0.1, VST=VST, MinOutTemp=10.0, MaxWindSpeed=10.0,
                  VentCtrl=control, HVACmode=mode, DesignDay=design_day, ZoneTimeStep=step, ZoneAirVolume_Z=volume,
                  ChangeoverTempDiff=difference, ChangeoverLockTime=lock, ChangeoverTrialTime=trial,
                  ChangeoverTrialTol=tolerance, ChangeoverMaxACH=air_changes, MultiplierVOF=minimum_factor,
                  MaxTempDiffVOF=widest_difference,
                  ACST_Act_Z=55.0, AHST_Act_Z=-55.0, VentHours_Z=9.0, Z_Win_VentOpenFact=9.0)
    for name, value in values.items():
        erl.set(name, value)
    if narrowest_difference is not None:
        erl.set('MinTempDiffVOF', narrowest_difference)
        erl.run('MyVOF')
    erl.run('Zone')
    erl.run('Window')
    return tuple(erl.get(name) for name in OUTPUTS)


def test_the_arguments_of_the_changeover():
    assert ch.ARGUMENTS == ('changeover_temp_diff', 'changeover_lock_time', 'changeover_trial_time',
                            'changeover_trial_tolerance', 'changeover_max_air_changes')
    assert len(ch.INPUTS) == len(ch.ARGUMENTS) and set(ch.DEFAULTS) == set(ch.ARGUMENTS)
    # None, the default, is no changeover; the others have the values of the rule that was measured
    assert ch.DEFAULTS == dict(changeover_temp_diff=None, changeover_lock_time=60, changeover_trial_time=20,
                               changeover_trial_tolerance=0.5, changeover_max_air_changes=0)
    ch.check_changeover_arguments()
    ch.check_changeover_arguments(0, 0, 0, 0, 0)
    ch.check_changeover_arguments(changeover_temp_diff=1.5, changeover_lock_time=90)
    for name in ch.ARGUMENTS:
        for wrong in (-0.1, '2', True, float('nan'), float('inf')):
            with pytest.raises(ValueError, match=name):
                ch.check_changeover_arguments(**{name: wrong})
        # False, only of the difference: without the changeover (since 2026-12-26)
        if name != 'changeover_temp_diff':
            with pytest.raises(ValueError, match=f'{name} must be a number, not False'):
                ch.check_changeover_arguments(**{name: False})
    for without in (False, np.bool_(False)):
        ch.check_changeover_arguments(changeover_temp_diff=without)
        assert ch.takes_changeover_away({'changeover_temp_diff': without})
        assert not ch.gives_changeover({'changeover_temp_diff': without})
    for arguments, gives in (({}, False), ({'changeover_temp_diff': None}, False), ({'changeover_temp_diff': 0}, True),
                             ({'changeover_temp_diff': 2.5, 'changeover_lock_time': 0}, True),
                             ({'changeover_lock_time': 0}, False)):
        assert not ch.takes_changeover_away(arguments) and ch.gives_changeover(arguments) == gives
    with pytest.raises(ValueError, match=r"changeover_lock_time must be 0 or more \(zone 'Office'\)"):
        ch.check_changeover_arguments(changeover_lock_time=-5, where='Office')

    # The inputs of a zone: none without the difference; with it, those given, those of the zone, or the defaults
    assert ch.changeover_inputs({}) == {}
    assert ch.changeover_inputs({'changeover_lock_time': 30}) == {}
    assert ch.changeover_inputs({'changeover_temp_diff': 2}) == dict(
        ChangeoverTempDiff=2, ChangeoverLockTime=60, ChangeoverTrialTime=20, ChangeoverTrialTol=0.5, ChangeoverMaxACH=0)
    current = dict(ChangeoverTempDiff=3, ChangeoverLockTime=30, ChangeoverTrialTime=10, ChangeoverTrialTol=0.3,
                   ChangeoverMaxACH=8, HVACmode=2)
    assert ch.changeover_inputs({}, current) == {name: current[name] for name in ch.INPUTS}
    assert ch.changeover_inputs({'changeover_lock_time': 0, 'changeover_temp_diff': None}, current) == dict(
        {name: current[name] for name in ch.INPUTS}, ChangeoverLockTime=0)
    assert ch.changeover_inputs({'changeover_temp_diff': 0}, {'HVACmode': 2})['ChangeoverTempDiff'] == 0
    assert ch.changeover_inputs({'changeover_temp_diff': False}, current) == {}


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_the_lines_are_those_of_accim_with_those_of_the_changeover(existing_hvac):
    stock = pl.format_lines(pl.APPLY_AST_MIXED_MODE_EXISTING_HVAC if existing_hvac else pl.APPLY_AST_MIXED_MODE,
                            zone='Z')
    lines = ch.zone_program_lines('Z', existing_hvac)
    # Every line of the program of accim, in its order, but the one that compares the zone with its cooling setpoint,
    # which takes the tolerance of the trial
    changed = stock.index('if Z_OpT<roundedACST')
    assert 'if Z_OpT<ChangeoverHigh' in lines and stock[changed] not in lines
    rest = iter(lines)
    assert all(line in rest for line in stock[:changed] + stock[changed + 1:])
    assert len(lines) == len(stock) + 45
    # The cooling of the previous timestep: that of the coil of the VRF system, or the load to the cooling setpoint
    assert ('set ChangeoverCool = 0 - Z_LoadToSetpoint' in lines) == existing_hvac
    assert ('set ChangeoverCool = Z_CoolCoil' in lines) == (not existing_hvac)
    # The windows follow their zone; the other lines of their program are those of accim
    stock_window = pl.format_lines(pl.SET_WINDOW_OPERATION_EXISTING_HVAC if existing_hvac
                                   else pl.SET_WINDOW_OPERATION, window='Z_Win')
    window = ch.window_program_lines('Z_Win', 'Z', existing_hvac)
    control = stock_window.index('if VentCtrl == 0')
    assert window[0] == 'if (ChangeoverVent_Z == 1) && (Z_Win_Occ_count > 0)' and window[5:] == stock_window[control:]
    # EnergyPlus allows five levels of nested IF blocks
    for program in (lines, window):
        depth = most = 0
        for line in program:
            word = line.split()[0].lower()
            depth += (word == 'if') - (word == 'endif')
            most = max(most, depth)
        assert depth == 0 and most <= 5
    assert ch.init_program_lines(['A', 'B']) == [f'set {name}_{zone} = 0' for zone in 'AB' for name in ch.STATE]


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_out_of_the_changeover_the_rule_is_that_of_accim_but_for_the_thermostat(existing_hvac):
    # With a difference that the outdoor air never reaches, the programs with the changeover give what those of accim
    # give in every HVAC mode and ventilation control, but for the thermostat of HVAC mode 2 while the windows are
    # open: without a cooling setpoint, where accim leaves it as it was (as it leaves the heating one, here too)
    stock, changed = _stock(existing_hvac), _changeover(existing_hvac)
    cases = itertools.product(
        (22.0, 24.9, 25.0, 25.1, 27.0, 27.9, 28.0, 28.1),   # the operative temperature, around VST and ACST
        (5.0, 20.0, 24.9, 27.5, 30.0),                      # the outdoor air: below its minimum, cooler, warmer
        ((0.0, 0.0), (500.0, 0.0), (0.0, 500.0)),           # what the HVAC system cooled and heated
        (0.0, 2.0), (3.0, 12.0), (0.0, 1.0, 2.0, 3.0), (0.0, 1.0, 2.0), (0.0, 1.0))
    opened = 0
    for operative, outdoor, (cooling, heating), occupants, wind, control, mode, design_day in cases:
        if mode == 1 and control > 1:
            continue
        arguments = dict(cooling=cooling, heating=heating, occupants=occupants, wind=wind, control=control, mode=mode,
                         design_day=design_day)
        expected = _timestep(stock, operative, outdoor, **arguments)
        found = _timestep(changed, operative, outdoor, difference=1000.0, **arguments)
        if expected[:2] == (55.0, -55.0) and mode == 2:
            # accim left the thermostat as it was: the windows of mixed mode are open
            assert expected[2] == STEP and found == (100.0, -55.0, *expected[2:]), (operative, outdoor, arguments)
            opened += 1
        else:
            assert found == expected, (operative, outdoor, arguments)
    assert opened > 20


def test_the_changeover_step_by_step():
    erl = _changeover()

    # While the coil has load, the windows of accim stay closed; with the changeover they open when the outdoor air is
    # cooler than the zone by the difference or more, and the cooling stops
    assert _timestep(_stock(), 28.0, 20.0, cooling=800.0) == CLOSED
    assert _timestep(erl, 28.0, 26.1, cooling=800.0) == CLOSED                  # 1.9 K cooler
    assert _timestep(erl, 28.6, 20.0, cooling=800.0) == CLOSED                  # too far above the cooling setpoint
    assert _timestep(erl, 24.9, 20.0, cooling=800.0) == CLOSED                  # below the ventilation setpoint
    assert _timestep(erl, 28.2, 20.0, cooling=800.0, heating=50.0) == CLOSED    # the system also heated
    assert _timestep(erl, 28.2, 20.0, cooling=800.0, wind=12.0) == CLOSED       # too much wind
    assert _timestep(erl, 28.2, 5.0, cooling=800.0) == CLOSED                   # below the minimum outdoor temperature
    assert (erl.get('ChangeoverTrial_Z'), erl.get('ChangeoverLock_Z')) == (0, 0)
    assert _timestep(erl, 28.2, 26.0, cooling=800.0) == OPENED
    assert (erl.get('ChangeoverTrial_Z'), erl.get('ChangeoverLock_Z'), erl.get('ChangeoverOpen_Z')) == (2, 0, 1)
    # (with the windows open the thermostat has no cooling setpoint, and the heating one that it had: the heating is
    # as without the changeover, whose programs do not write the setpoints of the thermostat while the windows are open)
    assert OPENED[:2] == (100.0, -55.0) and _timestep(_stock(), 27.0, 20.0)[:2] == (55.0, -55.0)
    # For the 20 minutes of the trial (two timesteps of 10), the zone may be up to 0.5 K above the cooling setpoint;
    # then, below it
    assert _timestep(erl, 28.4, 26.0) == OPENED
    assert _timestep(erl, 28.3, 26.0) == OPENED
    assert _timestep(erl, 27.9, 26.0) == OPENED
    # The windows cannot keep it below the cooling setpoint: they close, the cooling comes back, and no changeover is
    # tried for the 60 minutes of the lock
    assert _timestep(erl, 28.1, 26.0) == CLOSED and erl.get('ChangeoverLock_Z') == 6
    for left in (5, 4, 3, 2, 1):
        assert _timestep(erl, 28.0, 20.0, cooling=800.0) == CLOSED and erl.get('ChangeoverLock_Z') == left
    assert _timestep(erl, 28.0, 20.0, cooling=800.0) == OPENED and erl.get('ChangeoverLock_Z') == 0
    # A changeover that fails within its trial (more than the tolerance above the cooling setpoint) sets the lock too
    assert _timestep(erl, 28.6, 20.0) == CLOSED and erl.get('ChangeoverLock_Z') == 6
    # The windows that close because the zone is cool leave no lock; nor a zone without occupants
    erl = _changeover()
    assert _timestep(erl, 27.0, 20.0) == OPENED
    assert _timestep(erl, 24.9, 20.0) == CLOSED and erl.get('ChangeoverLock_Z') == 0
    assert _timestep(erl, 28.2, 20.0, cooling=800.0, occupants=0.0) == (100.0, -100.0, 0.0, 0.0)
    assert erl.get('ChangeoverOpen_Z') == 0
    # On the design days the zones are air-conditioned with the windows closed, and in the other HVAC modes there is no
    # changeover
    erl = _changeover()
    assert _timestep(erl, 28.2, 20.0, cooling=800.0, design_day=1.0) == CLOSED and erl.get('ChangeoverOpen_Z') == 0
    assert _timestep(_changeover(), 28.2, 20.0, cooling=800.0, mode=0.0) == CLOSED
    assert _timestep(_changeover(), 28.2, 20.0, cooling=800.0, mode=1.0, control=0.0) == _timestep(
        _stock(), 28.2, 20.0, cooling=800.0, mode=1.0, control=0.0)


def test_the_times_of_the_changeover_are_whole_timesteps():
    quarter = dict(step=0.25, cooling=800.0)
    opened = (100.0, -55.0, 0.25, 0.4)

    # With timesteps of 15 minutes, the trial of 20 minutes is one timestep and the lock of 60, four
    erl = _changeover()
    assert _timestep(erl, 28.2, 20.0, **quarter) == opened and erl.get('ChangeoverTrial_Z') == 1
    assert _timestep(erl, 28.3, 20.0, step=0.25) == opened
    assert _timestep(erl, 28.3, 20.0, step=0.25) == CLOSED and erl.get('ChangeoverLock_Z') == 4
    # The lock that the user gives: 30 minutes are two timesteps of 15; and none
    erl = _changeover()
    assert _timestep(erl, 28.2, 20.0, lock=30.0, **quarter) == opened
    assert _timestep(erl, 28.6, 20.0, step=0.25, lock=30.0) == CLOSED and erl.get('ChangeoverLock_Z') == 2
    assert _timestep(erl, 28.2, 20.0, lock=30.0, **quarter) == CLOSED
    assert _timestep(erl, 28.2, 20.0, lock=30.0, **quarter) == opened
    assert _timestep(erl, 28.6, 20.0, step=0.25, lock=0.0) == CLOSED and erl.get('ChangeoverLock_Z') == 0
    assert _timestep(erl, 28.2, 20.0, lock=0.0, **quarter) == opened
    # Without a trial, the windows stay open only below the cooling setpoint; and without a tolerance, no changeover
    # with the zone at its cooling setpoint or above it
    erl = _changeover()
    assert _timestep(erl, 28.2, 20.0, cooling=800.0, trial=0.0) == OPENED and erl.get('ChangeoverTrial_Z') == 0
    assert _timestep(erl, 28.1, 20.0, trial=0.0) == CLOSED
    assert _timestep(_changeover(), 28.0, 20.0, cooling=800.0, tolerance=0.0) == CLOSED
    assert _timestep(_changeover(), 27.9, 20.0, cooling=800.0, tolerance=0.0) == OPENED
    # The difference that the user gives; 0 is any outdoor air cooler than the zone
    assert _timestep(_changeover(), 28.2, 27.3, cooling=800.0, difference=1.0) == CLOSED
    assert _timestep(_changeover(), 28.2, 27.2, cooling=800.0, difference=1.0) == OPENED
    assert _timestep(_changeover(), 28.2, 28.1, cooling=800.0, difference=0.0) == OPENED
    assert _timestep(_changeover(), 28.2, 28.2, cooling=800.0, difference=0.0) == CLOSED


def test_the_changeover_with_the_existing_hvac_systems():
    erl = _changeover(existing_hvac=True)

    # The thermostat asked for cooling (a negative load to the setpoints): accim keeps the windows closed, and the
    # changeover opens them; not when it asked for heating
    assert _timestep(_stock(existing_hvac=True), 28.2, 20.0, cooling=800.0) == CLOSED
    assert _timestep(erl, 28.2, 20.0, heating=800.0) == CLOSED
    assert _timestep(erl, 28.2, 26.3, cooling=800.0) == CLOSED
    assert _timestep(erl, 28.2, 20.0, cooling=800.0) == OPENED and erl.get('ChangeoverTrial_Z') == 2
    assert _timestep(erl, 27.5, 20.0) == OPENED
    assert _timestep(erl, 27.5, 20.0) == OPENED
    assert _timestep(erl, 28.0, 20.0) == CLOSED and erl.get('ChangeoverLock_Z') == 6


def test_no_changeover_to_windows_that_would_stay_shut():
    # With ventilation controls 2 and 3 the windows open by the factor of SetMyVOF_<window>, which is the minimum
    # opening factor (MultiplierVOF) when the outdoor air is MaxTempDiffVOF cooler than the zone or more: with a
    # minimum of 0 they are shut, and no changeover is tried (the cooling would stop for windows that do not open)
    shut = dict(cooling=800.0, minimum_factor=0.0)
    for control in (2.0, 3.0):
        assert _timestep(_changeover(), 28.2, 20.0, control=control, **shut) == CLOSED     # 8.2 K cooler, above 6
        assert _timestep(_changeover(), 28.0, 22.0, control=control, **shut) == CLOSED     # 6 K: their factor is 0
        assert _timestep(_changeover(), 28.2, 22.5, control=control, **shut) == OPENED     # 5.7 K: they open
        assert _timestep(_changeover(), 28.2, 20.0, control=control, cooling=800.0) == OPENED     # a minimum of 0.25
        assert _timestep(_changeover(), 28.2, 20.0, control=control, widest_difference=9.0, **shut) == OPENED
    # With ventilation controls 0 and 1 the windows open fully, whatever those inputs
    for control in (0.0, 1.0):
        assert _timestep(_changeover(), 28.2, 20.0, control=control, **shut) == (100.0, -55.0, STEP, 1.0)


def test_the_cooling_setpoint_stays_while_the_open_windows_have_an_opening_factor_of_0():
    # With the changeover a zone has no cooling setpoint while its windows are open. With ventilation controls 2 and 3
    # and a minimum opening factor of 0, the windows that the program of the zone has open are shut when the outdoor
    # air is 6 K cooler than the zone or more: in those timesteps the zone has its cooling setpoint, as with its
    # windows closed (the third review of 2026-12-23: a zone whose windows the cooler outdoor air shut in the
    # timestep after a changeover went 1.9 K above its cooling setpoint, with neither windows nor cooling). The
    # opening factors are those of the program SetMyVOF_<window>: 1 up to 1 K, and from there to the minimum at 6 K
    def run(erl, operative, outdoor, cooling=0.0, control=2.0, minimum_factor=0.0):
        return _timestep(erl, operative, outdoor, cooling=cooling, control=control, minimum_factor=minimum_factor,
                         narrowest_difference=1.0)

    for control in (2.0, 3.0):
        # An opening of the rule of accim (the HVAC system off, the zone between its setpoints, 7 K cooler outdoors)
        assert run(_changeover(opening_factor=True), 26.5, 19.5, control=control) == (ACST, -55.0, STEP, 0.0)
        assert run(_changeover(opening_factor=True), 26.5, 19.5, control=control,
                   minimum_factor=0.25) == (100.0, -55.0, STEP, 0.25)
        # A changeover with the outdoor air 5.5 K cooler (an opening factor of 0.1): no cooling...
        erl = _changeover(opening_factor=True)
        assert run(erl, 28.2, 22.7, cooling=800.0, control=control) == pytest.approx((100.0, -55.0, STEP, 0.1))
        # ... and in its trial the outdoor air gets 6.1 K cooler than the zone: the windows shut, and the cooling
        # setpoint is back; the zone still counts as ventilated, and the heating setpoint is not written
        assert run(erl, 28.3, 22.2, control=control) == (ACST, -55.0, STEP, 0.0)
        # ... and 5.9 K cooler in the next timestep, the last one of the trial: they open again, without cooling
        assert run(erl, 28.3, 22.4, control=control) == pytest.approx((100.0, -55.0, STEP, 0.02))
        # At 6 K the opening factor is 0 too (but for the rounding of its line, which gives -2e-16)
        assert run(_changeover(opening_factor=True), 26.5, 20.5, control=control) == pytest.approx(
            (ACST, -55.0, STEP, 0.0), abs=1e-12)
    # With ventilation controls 0 and 1 the windows open fully, so there is no cooling whatever the difference
    for control in (0.0, 1.0):
        assert run(_changeover(opening_factor=True), 26.5, 19.5, control=control) == (100.0, -55.0, STEP, 1.0)


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_the_changeover_of_the_loads_that_some_air_changes_can_take(existing_hvac):
    # 3 kW with the outdoor air 3 K cooler, in 300 m3, need 3000 x 3600 / (1206 x 3 x 300) = 9.95 air changes per hour
    assert ch.AIR_HEAT_CAPACITY == 1206
    for cooling, expected in ((3000.0, OPENED), (3100.0, CLOSED)):
        assert _timestep(_changeover(existing_hvac), 28.0, 25.0, cooling=cooling, air_changes=10.0) == expected
    # Without the condition (0, the default), whatever the load; and in a larger zone the same air changes take more
    assert _timestep(_changeover(existing_hvac), 28.0, 25.0, cooling=9000.0) == OPENED
    assert _timestep(_changeover(existing_hvac), 28.0, 25.0, cooling=3100.0, air_changes=10.0, volume=400.0) == OPENED


@pytest.mark.parametrize('script_type', ['vrf_mm', 'ex_mm'])
@pytest.mark.parametrize('ventilation_control', [0, 2])
def test_check_2_expects_the_opening_of_the_programs_with_the_changeover(script_type, ventilation_control):
    # The programs of a zone of accim with the changeover, run by the Erl interpreter for 6000 timesteps of 15 minutes
    # with values that drift as those of a zone do, against the opening factor that check 2 of verify_accim_simulation
    # expects from them, timestep by timestep: the changeover has a state, which the check follows
    from types import SimpleNamespace

    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
    from accim.sim.ems.inputs import input_lines, input_values
    from accim.sim.ems.programs import accis_programs
    from accim.utils.verification import _window_opening

    window, existing_hvac = 'Zone1_Win', script_type == 'ex_mm'
    model = SimpleNamespace(script_type=script_type, ems_names=['Zone1'], ems_zones=['Zone1'], is_mixed_mode=True,
                            windows=[window], window_zones=['Zone1'])
    programs = dict(accis_programs(model))
    programs['ApplyAST_Zone1'] = ch.zone_program_lines('Zone1', existing_hvac)
    programs[f'SetWindowOperation_{window}'] = ch.window_program_lines(window, 'Zone1', existing_hvac)
    programs[ch.INIT_PROGRAM] = ch.init_program_lines(['Zone1'])
    inputs = dict(changeover_temp_diff=1.5, changeover_lock_time=45, changeover_trial_time=30,
                  changeover_trial_tolerance=0.4, changeover_max_air_changes=12)
    arguments = dict(comfort_standard=1, category=2, comfort_mode=3, hvac_mode=2, setpoint_tolerance=0.1,
                     ventilation_control=ventilation_control, max_wind_speed=4.0, **inputs)
    programs['SetInputData_Zone1'] = input_lines(input_values(arguments), mixed_mode=True)
    assert all(f'set {name} = {value}' in programs['SetInputData_Zone1']
               for name, value in zip(ch.INPUTS, inputs.values()))
    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    erl.strict = True
    erl.run('InitASTvariables')
    erl.run(ch.INIT_PROGRAM)
    steps, volume = 6000, 250.0
    rng = np.random.default_rng(20261223)
    read = {name: np.empty(steps) for name in (
        'operative', 'outdoor', 'wind', 'occupants', 'cooling_setpoint', 'cooling_setpoint_no_tolerance',
        'ventilation_setpoint', 'minimum_outdoor', 'design_day')}
    read['hvac_off'] = np.empty(steps, dtype=bool)
    found, cooled, locks, trials = (np.empty(steps) for _ in range(4))
    operative, outdoor = 27.0, 24.0
    for step in range(steps):
        operative = float(np.clip(operative + rng.uniform(-0.5, 0.5), 24.0, 30.0))
        outdoor = float(np.clip(outdoor + rng.uniform(-0.8, 0.8), 18.0, 33.0))
        wind, occupants = rng.uniform(0, 4.4), float(rng.random() < 0.9)
        design_day = float(rng.random() < 0.01)
        # A negative load to the setpoints is a cooling coil that cools, and a positive one a heating coil that heats
        load = float(rng.choice([0.0, 0.0, -400.0, -2500.0, -9000.0, 300.0]))
        for name in ('Zone1', window):
            for suffix, value in (('_OpT', operative), ('_OutT', outdoor), ('_WindSpeed', wind),
                                  ('_LoadToSetpoint', load), ('_CoolCoil', max(-load, 0.0)),
                                  ('_HeatCoil', max(load, 0.0))):
                erl.set(name + suffix, value)
        for name, value in dict(RMOT=20.0, PMOT=20.0, DayOfYear=180.0, CurrentTime=12.0, ZoneTimeStep=0.25,
                                Occ_count_Zone1=occupants, Zone1_Win_Occ_count=occupants, DesignDay=design_day,
                                ZoneAirVolume_Zone1=volume).items():
            erl.set(name, value)
        erl.run('RunACCIS_Zone1')
        found[step] = erl.get(f'{window}_VentOpenFact')
        locks[step], trials[step] = erl.get('ChangeoverLock_Zone1'), erl.get('ChangeoverTrial_Zone1')
        for name, variable in (('cooling_setpoint', 'roundedACST'), ('cooling_setpoint_no_tolerance', 'ACSTnoTol'),
                               ('ventilation_setpoint', 'VST'), ('minimum_outdoor', 'MinOutTemp')):
            read[name][step] = erl.get(variable)
        for name, value in (('operative', operative), ('outdoor', outdoor), ('wind', wind), ('occupants', occupants),
                            ('design_day', design_day), ('hvac_off', load == 0)):
            read[name][step] = value
        cooled[step] = max(-load, 0.0)
    for name in ('MaxWindSpeed', 'MultiplierVOF', 'MinTempDiffVOF', 'MaxTempDiffVOF'):
        read[name] = float(erl.get(name))
    changeover = dict(difference=1.5, lock=45.0, trial=30.0, tolerance=0.4, air_changes=12.0, cooled=cooled,
                      volume=volume, step=15.0)

    np.testing.assert_array_equal(_window_opening(2, ventilation_control, read, changeover), found)
    # The timesteps have changeovers (windows that open in a timestep in which the program reads that the coil
    # cooled), trials of two timesteps and locks of three; and none of a load that 12 air changes per hour could not
    # take
    changeovers = np.flatnonzero((found > 0) & (cooled > 0))
    assert len(changeovers) > 30 and trials.max() == 2 and locks.max() == 3 and (locks > 0).sum() > 30
    cooler = read['operative'][changeovers] - read['outdoor'][changeovers]
    assert cooler.min() >= 1.5
    assert (cooled[changeovers] * 3600 / (ch.AIR_HEAT_CAPACITY * cooler * volume)).max() <= 12
    assert 0 < (cooled[changeovers] == 9000.0).sum() < (cooled[changeovers] == 400.0).sum()
    # Without the changeover in the check, it would not expect those openings
    stock = _window_opening(2, ventilation_control, read)
    assert (stock[changeovers] == 0).all() and (stock != found).sum() > 30
    # The state of the first timesteps of an environment is that which its warm-up days left, which the outputs have
    # not. As if each run period began at a timestep of those above, with the state that the programs have there (a
    # trial, a lock, the windows open): the check leaves the timesteps unchecked until that state cannot matter (as
    # many timesteps in a row as the longer of the lock and the trial, and one more, without a changeover that could
    # be tried nor a lock that could be set), and from then on it expects what the programs do, in every run period
    unchecked = []
    for first in range(1, steps - 1500, 37):
        last = first + 1500
        period = {name: (value[first:last].copy() if isinstance(value, np.ndarray) else value)
                  for name, value in read.items()}
        period['operative'][0] = np.nan
        for with_found in (True, False):
            state = dict(changeover, cooled=cooled[first:last], **({'found': found[first:last]} if with_found else {}))
            expected = _window_opening(2, ventilation_control, period, state)
            checked = np.isfinite(expected)
            # (the first timestep and four more at least; on a design day the windows are closed whatever the state)
            assert not (checked[:1 + 4] & (period['design_day'][:1 + 4] != 1)).any(), first
            np.testing.assert_array_equal(expected[checked], found[first:last][checked], err_msg=str(first))
            unchecked.append(int((~checked).sum()))
    # ... which it does within a few timesteps (by the opening factors of the window, or without them)
    assert len(unchecked) > 200 and max(unchecked) < 400 and np.median(unchecked) < 40


def test_the_fields_of_the_changeover_in_the_graphical_user_interface(tmp_path):
    from accim.gui import forms

    # The fields of the tab of AddAccis are its arguments, with their defaults, and the parameters of the tab of the
    # parametric study
    assert list(forms.CHANGEOVER_FIELDS) == list(ch.ARGUMENTS) and forms.CHANGEOVER_PARAMETERS == ch.ARGUMENTS
    assert forms.ADD_ACCIS_DEFAULTS['changeover_temp_diff'] == ''
    assert all(float(forms.ADD_ACCIS_DEFAULTS[name]) == ch.DEFAULTS[name] for name in ch.ARGUMENTS[1:])
    form = dict(forms.ADD_ACCIS_DEFAULTS, folder=str(tmp_path), idfs=['model.idf'], script_type='vrf_mm')
    # Without the difference, no changeover (the other fields are not used)
    assert forms.changeover_arguments(form) == {}
    assert not set(ch.ARGUMENTS) & set(forms.add_accis_arguments(form))
    form.update(changeover_temp_diff=' 1.5 ', changeover_lock_time='0', changeover_max_air_changes='')
    expected = dict(changeover_temp_diff=1.5, changeover_lock_time=0, changeover_trial_time=20,
                    changeover_trial_tolerance=0.5)
    assert forms.changeover_arguments(form) == expected
    arguments = forms.add_accis_arguments(form)
    # (an empty field is left to the default of AddAccis)
    assert {name: arguments.get(name) for name in ch.ARGUMENTS} == dict(expected, changeover_max_air_changes=None)
    existing = forms.add_accis_arguments(dict(form, script_type='ex_mm'))
    assert {name: existing.get(name) for name in ch.ARGUMENTS} == dict(expected, changeover_max_air_changes=None)
    # A form with numbers (not the texts of the window): 0 is a value, not an empty field
    assert forms.changeover_arguments(dict(form, changeover_temp_diff=0, changeover_lock_time=0)) == dict(
        changeover_temp_diff=0, changeover_lock_time=0, changeover_trial_time=20, changeover_trial_tolerance=0.5)
    # It is of mixed mode: the other script types do not get it, whatever its fields say
    for script_type in ('vrf_ac', 'ex_ac'):
        assert not set(ch.ARGUMENTS) & set(forms.add_accis_arguments(dict(form, script_type=script_type)))
    for values, message in ((dict(setpoint_type='pmv'), 'the PMV-based setpoints have no changeover'),
                            (dict(changeover_temp_diff='-1'), 'changeover_temp_diff must be 0 or more'),
                            (dict(changeover_lock_time='x'), "changeover_lock_time: 'x' is not a number")):
        with pytest.raises(forms.FormError, match=message):
            forms.changeover_arguments(dict(form, **values))


def test_check_2_and_the_state_that_the_warm_up_days_leave():
    # The check starts each environment without the state of the changeover (a lock, a trial, the windows open: what
    # the warm-up days left, which EnergyPlus does not report), and a state of its own that is not that of the
    # programs can outlast any fixed number of timesteps: here the programs begin the run period in a trial with the
    # windows open, fail and set a lock in its second timestep; a check that began from zeros would try changeovers of
    # its own while the programs are locked, fail later than them and be locked when they try again (the tenth
    # timestep after the first one, with a lock of six and a trial of two). So the timesteps are not checked until
    # the state cannot matter: seven in a row (the lock, and one more) in which no changeover could be tried and no
    # lock could be set
    from accim.utils.verification import _window_opening

    erl = _changeover()
    assert _timestep(erl, 28.2, 20.0, cooling=800.0, control=0.0)[3] == 1.0     # the last timestep of the warm-up
    rows = ([(28.4, 20.0, 0.0), (28.7, 20.0, 0.0)]                  # open in the trial; then it fails: the lock
            + [(28.2, 20.0, 800.0)] * 4 + [(28.6, 20.0, 800.0)]     # the programs are locked; the zone gets warmer
            + [(28.2, 27.0, 800.0)] * 3                             # the outdoor air is only 1.2 K cooler
            + [(28.2, 20.0, 800.0)]                                 # the changeover of the programs, after their lock
            + [(27.5, 20.0, 0.0)] * 7                               # the windows keep the zone below its setpoint
            + [(28.1, 20.0, 0.0)] + [(28.2, 20.0, 800.0)] * 7 + [(27.5, 20.0, 0.0)] * 3)
    found = np.array([_timestep(erl, operative, outdoor, cooling=cooling, control=0.0)[3]
                      for operative, outdoor, cooling in rows])
    operative, outdoor, cooled = (np.array(column, dtype=float) for column in zip(*rows))
    assert found[:11].tolist() == [1.0] + [0.0] * 9 + [1.0] and found[11:18].all()
    count = len(rows)
    values = dict(operative=operative.copy(), outdoor=outdoor, wind=np.full(count, 3.0), occupants=np.full(count, 2.0),
                  cooling_setpoint=np.full(count, ACST), cooling_setpoint_no_tolerance=np.full(count, ACST + 0.1),
                  ventilation_setpoint=np.full(count, VST), minimum_outdoor=np.full(count, 10.0),
                  design_day=np.zeros(count), hvac_off=cooled == 0, MaxWindSpeed=10.0, MultiplierVOF=0.25,
                  MinTempDiffVOF=1.0, MaxTempDiffVOF=6.0)
    values['operative'][0] = np.nan                                 # the first timestep of the environment
    changeover = dict(difference=2.0, lock=60.0, trial=20.0, tolerance=0.5, air_changes=0.0, cooled=cooled,
                      volume=300.0, step=10.0)
    for state in (dict(changeover, found=found), changeover):
        expected = _window_opening(2, 0, values, state)
        checked = np.isfinite(expected)
        # Not the changeover of the programs of the eleventh timestep, which a state from zeros would not expect...
        assert not checked[:18].any() and found[10] == 1.0
        # ... and, once the windows have kept the zone below its setpoint for seven timesteps, every timestep: the
        # windows that close at the cooling setpoint, the lock of six timesteps and the changeover after it
        assert checked[18:].all() and (expected[18:] == found[18:]).all()
    assert found[18:].tolist() == [0.0] * 6 + [1.0] * 5


def test_check_2_of_a_zone_that_its_coil_holds_at_its_setpoint_with_a_minimum_opening_factor_of_0():
    # With ventilation controls 2 and 3 and a minimum opening factor of 0, an open window has an opening factor of 0
    # when the outdoor air is MaxTempDiffVOF cooler than the zone or more, so a shut window cannot be told from an
    # open one by its outputs in those timesteps. In the others it can: and a window is closed for sure when the
    # outdoor air is not cooler than the zone, or nobody is in it. A zone that its coil holds at its cooling setpoint
    # for days was never checked (found by the second review of 2026-12-23): it is, after the timesteps of the lock
    from accim.utils.verification import _window_opening

    erl = _changeover()
    shut = dict(control=2.0, minimum_factor=0.0)
    assert _timestep(erl, 28.2, 20.0, cooling=800.0, **shut) == CLOSED          # 8.2 K cooler: no changeover
    rows = ([(28.0, 30.0, 800.0)] * 12                              # the coil holds the zone; warmer outdoors
            + [(28.0, 20.0, 800.0)] * 6                             # 8 K cooler: their opening factor would be 0
            + [(28.0, 25.0, 800.0)] + [(27.6, 25.0, 0.0)] * 3       # 3 K cooler: the changeover, and the windows hold
            + [(28.0, 30.0, 0.0)] + [(28.0, 30.0, 800.0)] * 9)
    found = np.array([_timestep(erl, operative, outdoor, cooling=cooling, **shut)[3]
                      for operative, outdoor, cooling in rows])
    operative, outdoor, cooled = (np.array(column, dtype=float) for column in zip(*rows))
    count = len(rows)
    assert found.tolist() == [0.0] * 18 + [0.4] * 4 + [0.0] * 10
    values = dict(operative=operative.copy(), outdoor=outdoor, wind=np.full(count, 3.0), occupants=np.full(count, 2.0),
                  cooling_setpoint=np.full(count, ACST), cooling_setpoint_no_tolerance=np.full(count, ACST + 0.1),
                  ventilation_setpoint=np.full(count, VST), minimum_outdoor=np.full(count, 10.0),
                  design_day=np.zeros(count), hvac_off=cooled == 0, MaxWindSpeed=10.0, MultiplierVOF=0.0,
                  MinTempDiffVOF=1.0, MaxTempDiffVOF=6.0)
    values['operative'][0] = np.nan
    changeover = dict(difference=2.0, lock=60.0, trial=20.0, tolerance=0.5, air_changes=0.0, cooled=cooled,
                      volume=300.0, step=10.0, found=found)
    expected = _window_opening(2, 2, values, changeover)
    checked = np.isfinite(expected)
    # Known after the timestep that tells that the windows are closed (the outdoor air is warmer than the zone) and
    # seven more like it (the lock of six, and one more)...
    assert not checked[:9].any() and checked[9:].all()
    # ... and from then on the windows of the programs: shut while they would have no opening, open by the changeover
    # (with the opening factor of SetMyVOF, which this interpreter gets as 0.4), and closed with the lock afterwards
    opened = found > 0
    assert ((expected[9:] > 0) == opened[9:]).all() and opened[18:22].all() and not opened[22:].any()


def test_check_2_with_windows_that_an_opening_factor_of_0_shuts():
    # The lines of the replay of check 2 that no test pinned (the third review of 2026-12-23: a variant of each passed
    # every test; four of them give a false mismatch in the sequences 1 to 4, which are its counterexamples, and the
    # other two would leave unchecked what 5 and 6 check). The programs are those of a zone and of its window with
    # the changeover and SetMyVOF_<window>, with ventilation control 2: with a minimum opening factor of 0, a window
    # is shut when the outdoor air is 6 K cooler than its zone or more, also when the program of its zone has it open
    from accim.utils.verification import _window_opening

    def replay(rows, minimum_factor=0.0):
        erl = _changeover(opening_factor=True)
        rows = [(*row, 2.0)[:4] for row in rows]                    # two occupants, unless the row says otherwise
        found = np.array([_timestep(erl, operative, outdoor, cooling=cooling, occupants=occupants,
                                    minimum_factor=minimum_factor, narrowest_difference=1.0)[3]
                          for operative, outdoor, cooling, occupants in rows])
        operative, outdoor, cooled, occupants = (np.array(column, dtype=float) for column in zip(*rows))
        count = len(rows)
        values = dict(operative=operative.copy(), outdoor=outdoor, wind=np.full(count, 3.0),
                      occupants=occupants, cooling_setpoint=np.full(count, ACST),
                      cooling_setpoint_no_tolerance=np.full(count, ACST + 0.1),
                      ventilation_setpoint=np.full(count, VST), minimum_outdoor=np.full(count, 10.0),
                      design_day=np.zeros(count), hvac_off=cooled == 0, MaxWindSpeed=10.0,
                      MultiplierVOF=minimum_factor, MinTempDiffVOF=1.0, MaxTempDiffVOF=6.0)
        values['operative'][0] = np.nan                             # the first timestep of the environment
        changeover = dict(difference=2.0, lock=60.0, trial=20.0, tolerance=0.5, air_changes=0.0, cooled=cooled,
                          volume=300.0, step=10.0, found=found)
        expected = _window_opening(2, 2, values, changeover)
        checked = np.isfinite(expected)
        # No false mismatch: what is checked is what the programs gave
        assert np.allclose(expected[checked], found[checked], rtol=0, atol=1e-9), (expected.tolist(), found.tolist())
        return found.tolist(), checked

    closed = (24.5, 25.5, 0.0)          # below the ventilation setpoint and warmer outdoors: closed whatever the state
    # 1. No changeover when the outdoor air is 6 K cooler exactly (the opening factor is 0 there too): a check that
    # tried one would give the zone the tolerance of a trial, and expect the window open in the next timestep, with
    # the zone at its cooling setpoint
    found, checked = replay([closed] * 8 + [(26.5, 20.5, 800.0), (28.0, 27.875, 0.0)])
    assert found == [0.0] * 10 and not checked[:8].any() and checked[8:].all()
    # 2. A shut window may be an open one with an opening factor of 0 (7 K cooler outdoors, the HVAC system off): the
    # program of the zone has it open, sets its lock when the zone reaches its cooling setpoint, and tries no
    # changeover while it lasts. A check that took the shut window as a closed one would know nothing of that lock
    locked = [(26.5, 24.5, 800.0)] * 7  # 2 K cooler outdoors and the coil cooling: a changeover, but for the lock
    found, checked = replay([closed] * 6 + [(26.5, 19.5, 0.0), (28.0, 29.0, 0.0)] + locked)
    assert found[:13] == [0.0] * 13 and found[13] == pytest.approx(0.8) and not checked.any()
    # 3. And a window found open in a timestep whose state is not known was open: the same lock
    found, checked = replay([closed] * 6 + [(26.5, 26.375, 0.0), (28.0, 29.0, 0.0)] + locked)
    assert found[:13] == [0.0] * 6 + [1.0] + [0.0] * 6 and found[13] == pytest.approx(0.8) and not checked.any()
    # 4. A negative minimum opening factor (modify_accis accepts it) shuts the windows too: no changeover either
    found, checked = replay([closed] * 8 + [(26.5, 19.5, 800.0)] * 2, minimum_factor=-0.1)
    assert found == [0.0] * 10 and checked[8:].all()
    # 5. A shut window that would have an opening above 0 if it were open is a closed one: with the zone at its
    # cooling setpoint and the outdoor air 1 K cooler (no changeover: less than 2 K) no lock can be set, so the state
    # is known after seven timesteps, and the changeover that comes then (3 K cooler) is checked
    changeover = [(28.2, 25.2, 800.0)] * 2
    found, checked = replay([(28.2, 27.2, 800.0)] * 9 + changeover)
    assert found[:9] == [0.0] * 9 and found[9:] == pytest.approx([0.6, 0.6])
    assert not checked[:9].any() and checked[9:].all()
    # 6. And the windows of a zone without occupants are closed whatever its state (8 K cooler outdoors here: an open
    # window would be shut too, so its opening factor does not tell)
    found, checked = replay([(28.2, 20.2, 0.0, 0.0)] * 9 + changeover)
    assert found[:9] == [0.0] * 9 and found[9:] == pytest.approx([0.6, 0.6])
    assert not checked[:9].any() and checked[9:].all()


def _programs(idf):
    return {str(program.Name): [str(line).strip() for line in program.fieldvalues[2:]]
            for program in idf.idfobjects['EnergyManagementSystem:Program']}


def _inputs(idf, zone):
    from accim.sim.ems.inputs import input_programs, read_inputs

    return {name: value for name, value in read_inputs(input_programs(idf)[zone]).items() if name in ch.INPUTS}


def _values(idf):
    """The objects of a model, without the comments and the order of the inputs."""
    return {object_type: sorted([str(value).strip() for value in obj.fieldvalues] for obj in objects)
            for object_type, objects in idf.idfobjects.items() if len(objects)}


@needs_idd
def test_modify_accis_takes_the_changeover_away_from_the_zones(tmp_path):
    # changeover_temp_diff=False, since 2026-12-26 (until then, the changeover could not be taken away: a model whose
    # zones had it had to be made again to get the setpoints based on the PMV)
    from accim.sim.accis import modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, hvac_mode=2, ventilation_control=2, category=2)
    before = _values(idf)
    # In a model without it, nothing changes
    modify_accis(idf, changeover_temp_diff=False)
    assert _values(idf) == before
    # From one of the zones: the other keeps its own
    modify_accis(idf, changeover_temp_diff=2)
    of_one = _programs(idf)
    modify_accis(idf, zone_arguments={ZONES[0]: {'changeover_temp_diff': False}})
    assert _inputs(idf, ZONES[0]) == {} and _inputs(idf, ZONES[1])['ChangeoverTempDiff'] == 2
    after = _programs(idf)
    assert after[f'ApplyAST_{ZONES[0]}'] != of_one[f'ApplyAST_{ZONES[0]}']
    assert after[f'ApplyAST_{ZONES[1]}'] == of_one[f'ApplyAST_{ZONES[1]}']
    assert after[ch.INIT_PROGRAM] == ch.init_program_lines([ZONES[1]])
    # In the same call, one zone gets it and the other loses it; and the other arguments of the call are written
    modify_accis(idf, changeover_lock_time=30, category=1, zone_arguments={
        ZONES[0]: {'changeover_temp_diff': 1}, ZONES[1]: {'changeover_temp_diff': False}})
    assert _inputs(idf, ZONES[1]) == {}
    assert all('set CAT = 1' in _programs(idf)[f'SetInputData_{zone}'] for zone in ZONES)
    assert _inputs(idf, ZONES[0]) == dict(ChangeoverTempDiff=1, ChangeoverLockTime=30, ChangeoverTrialTime=20,
                                          ChangeoverTrialTol=0.5, ChangeoverMaxACH=0)
    assert _programs(idf)[ch.INIT_PROGRAM] == ch.init_program_lines([ZONES[0]])
    # An argument of the changeover for a model that is left without it asks for nothing: refused, and nothing changes
    held = _values(idf)
    with pytest.raises(ValueError, match='need changeover_temp_diff: no zone has the changeover, nor gets it'):
        modify_accis(idf, changeover_temp_diff=False, changeover_lock_time=10)
    assert _values(idf) == held
    # From all of them: the model of before, with its programs, its variables and its calling managers
    modify_accis(idf, changeover_temp_diff=False, category=2)
    assert not ch.has_changeover(idf) and _values(idf) == before


@needs_idd
def test_modify_accis_takes_no_changeover_away_from_programs_that_are_not_those_of_accim(tmp_path):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.programs import set_program_lines

    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, hvac_mode=2, ventilation_control=2, changeover_temp_diff=2)
    program = idf.getobject('EnergyManagementSystem:Program', f'ApplyAST_{ZONES[0]}')
    set_program_lines(program, _programs(idf)[f'ApplyAST_{ZONES[0]}'] + ['set Mine = 1'])
    before = _values(idf)
    with pytest.raises(ValueError, match=f'ApplyAST_{ZONES[0]} is not that of mixed mode of this version of accim'):
        modify_accis(idf, changeover_temp_diff=False, category=1)
    assert _values(idf) == before


@needs_idd
def test_the_changeover_is_taken_away_from_a_model_that_cannot_have_it(tmp_path):
    # A model without mixed mode has no changeover to take away: as hvac_off_with_windows_open=False, nothing to refuse
    from accim.sim.accis import modify_accis

    idf = _model(tmp_path, script_type='vrf_ac')
    modify_accis(idf, category=2)
    before = _values(idf)
    modify_accis(idf, changeover_temp_diff=False)
    assert _values(idf) == before
    with pytest.raises(ValueError, match='needs a model in mixed mode'):
        modify_accis(idf, changeover_temp_diff=2)


@needs_idd
def test_modify_accis_gives_the_changeover_to_the_zones(tmp_path):
    from accim.sim.accis import load_idf, modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    # (the first call of modify_accis gives every zone the initial values of the arguments that nobody gave)
    modify_accis(idf, hvac_mode=2, ventilation_control=2)
    before = _programs(idf)
    assert not ch.has_changeover(idf) and ch.INIT_PROGRAM not in before
    # Its arguments without the difference, in a model without it: nothing to change
    with pytest.raises(ValueError, match='need changeover_temp_diff: no zone has the changeover'):
        modify_accis(idf, changeover_lock_time=30)
    with pytest.raises(ValueError, match='changeover_temp_diff must be 0 or more'):
        modify_accis(idf, changeover_temp_diff=-1)
    assert _programs(idf) == before

    # One zone gets it: its programs and those of its windows, its inputs, its state and the program that starts it
    modify_accis(idf, zone_arguments={ZONES[0]: {'changeover_temp_diff': 2}})
    after = _programs(idf)
    windows = {zone: [line[len('run SetWindowOperation_'):] for line in after[f'RunACCIS_{zone}']
                      if line.startswith('run SetWindowOperation_')] for zone in ZONES}
    assert all(windows.values())
    assert after[f'ApplyAST_{ZONES[0]}'] == ch.zone_program_lines(ZONES[0])
    assert all(after[f'SetWindowOperation_{window}'] == ch.window_program_lines(window, ZONES[0])
               for window in windows[ZONES[0]])
    assert after[ch.INIT_PROGRAM] == ch.init_program_lines([ZONES[0]])
    assert _inputs(idf, ZONES[0]) == dict(ChangeoverTempDiff=2, ChangeoverLockTime=60, ChangeoverTrialTime=20,
                                          ChangeoverTrialTol=0.5, ChangeoverMaxACH=0)
    # The other zone keeps the programs of accim, and no input
    assert _inputs(idf, ZONES[1]) == {}
    changed = {name for name in after if before.get(name) != after[name]}
    assert changed == {f'ApplyAST_{ZONES[0]}', f'SetInputData_{ZONES[0]}', ch.INIT_PROGRAM,
                       *(f'SetWindowOperation_{window}' for window in windows[ZONES[0]])}
    declared = {str(value) for variable in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                for value in variable.fieldvalues[1:]}
    assert set(ch.INPUTS) <= declared and {f'{name}_{ZONES[0]}' for name in ch.STATE} <= declared
    assert not any(name.endswith(ZONES[1]) and name.startswith('Changeover') for name in declared)
    [manager] = [m for m in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager'] if m.Name == ch.INIT_PROGRAM]
    assert manager.EnergyPlus_Model_Calling_Point == 'BeginNewEnvironment'

    # Then all of them, with other values: those given, and those that each zone had
    modify_accis(idf, changeover_temp_diff=1.5, changeover_max_air_changes=10,
                 zone_arguments={ZONES[1]: {'changeover_lock_time': 0}})
    assert _inputs(idf, ZONES[0]) == dict(ChangeoverTempDiff=1.5, ChangeoverLockTime=60, ChangeoverTrialTime=20,
                                          ChangeoverTrialTol=0.5, ChangeoverMaxACH=10)
    assert _inputs(idf, ZONES[1]) == dict(ChangeoverTempDiff=1.5, ChangeoverLockTime=0, ChangeoverTrialTime=20,
                                          ChangeoverTrialTol=0.5, ChangeoverMaxACH=10)
    after = _programs(idf)
    assert all(after[f'ApplyAST_{zone}'] == ch.zone_program_lines(zone) for zone in ZONES)
    assert after[ch.INIT_PROGRAM] == ch.init_program_lines(ZONES) or sorted(after[ch.INIT_PROGRAM]) == sorted(
        ch.init_program_lines(ZONES))
    # The arguments alone change the zones that have it, and the other arguments of the ACCIS leave it as it is
    modify_accis(idf, changeover_trial_time=30, ventilation_control=2)
    assert all(_inputs(idf, zone)['ChangeoverTrialTime'] == 30 for zone in ZONES)
    assert _programs(idf)[f'ApplyAST_{ZONES[0]}'] == ch.zone_program_lines(ZONES[0])
    # Writing it again changes nothing, and the model is read with it
    text = _programs(idf)
    ch.set_changeover_code(idf)
    assert _programs(idf) == text
    idf.saveas(str(tmp_path / 'changeover.idf'))
    again = load_idf(tmp_path / 'changeover.idf')
    of_the_zones = ('ApplyAST_', 'SetWindowOperation_', 'SetInputData_', ch.INIT_PROGRAM)
    assert ({name: lines for name, lines in _programs(again).items() if name.startswith(of_the_zones)}
            == {name: lines for name, lines in text.items() if name.startswith(of_the_zones)})
    assert ch.has_changeover(again)
    modify_accis(again, changeover_temp_diff=3)
    assert _inputs(again, ZONES[0])['ChangeoverTempDiff'] == 3

    # A program of mixed mode that is not that of accim is not written over
    idf = _model(tmp_path / 'other' if (tmp_path / 'other').mkdir() is None else None, script_type='vrf_mm')
    from accim.sim.ems.programs import set_program_lines

    program = idf.getobject('EnergyManagementSystem:Program', f'ApplyAST_{ZONES[0]}')
    stock = _programs(idf)[f'ApplyAST_{ZONES[0]}']
    set_program_lines(program, stock + ['set Mine = 1'])
    before = _programs(idf)
    with pytest.raises(ValueError, match=f'ApplyAST_{ZONES[0]} is not that of mixed mode of this version of accim'):
        modify_accis(idf, changeover_temp_diff=2)
    # ... and the call that cannot write it leaves the model as it was: no input of the changeover in any zone, and
    # the programs of the other zone as they were (the model is checked before anything is written)
    assert _programs(idf) == before and not ch.has_changeover(idf)
    assert all(_inputs(idf, zone) == {} for zone in ZONES)
    # The same with the program of a window of the second zone, when the first one could have been written
    set_program_lines(program, stock)
    window = [line[len('run SetWindowOperation_'):] for line in before[f'RunACCIS_{ZONES[1]}']
              if line.startswith('run SetWindowOperation_')][-1]
    window_program = idf.getobject('EnergyManagementSystem:Program', f'SetWindowOperation_{window}')
    set_program_lines(window_program, before[f'SetWindowOperation_{window}'] + ['set Mine = 1'])
    before = _programs(idf)
    with pytest.raises(ValueError, match=f'SetWindowOperation_{window} is not that of mixed mode'):
        modify_accis(idf, changeover_temp_diff=2)
    with pytest.raises(ValueError, match=f'SetWindowOperation_{window} is not that of mixed mode'):
        ch.check_changeover_code(idf, ZONES)
    assert _programs(idf) == before and not ch.has_changeover(idf)
    # The zone whose programs are those of accim can still get it, and the other one keeps its own
    modify_accis(idf, zone_arguments={ZONES[0]: {'changeover_temp_diff': 2}})
    after = _programs(idf)
    assert after[f'ApplyAST_{ZONES[0]}'] == ch.zone_program_lines(ZONES[0])
    assert after[f'SetWindowOperation_{window}'] == before[f'SetWindowOperation_{window}']
    assert after[f'ApplyAST_{ZONES[1]}'] == before[f'ApplyAST_{ZONES[1]}']


@needs_idd
def test_the_changeover_is_of_mixed_mode(tmp_path):
    from accim.sim.accis import modify_accis

    idf = _model(tmp_path, script_type='vrf_ac')
    before = _programs(idf)
    with pytest.raises(ValueError, match="needs a model in mixed mode"):
        modify_accis(idf, changeover_temp_diff=2)
    assert _programs(idf) == before and not ch.has_changeover(idf)
    ch.set_changeover_code(idf)
    assert _programs(idf) == before


@needs_idd
def test_addaccis_writes_the_changeover_in_its_output_idfs(tmp_path, monkeypatch):
    from accim.sim.accis import AddAccis, load_idf

    arguments = dict(script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                     output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                     energyplus_version='auto', setpoint_type='temperature', comfort_standard=[1], category=[2],
                     comfort_mode=[3], hvac_mode=[2], ventilation_control=[2], confirm=True, verbose=False)
    texts = {}
    for name, changeover in (('none', {}), ('all', dict(changeover_temp_diff=2, changeover_lock_time=90)),
                             ('one', dict(zone_arguments={'Block1:Zone1': {'changeover_temp_diff': 1}})),
                             ('all but one', dict(changeover_temp_diff=1, zone_arguments={
                                 'Block1:Zone2': {'changeover_temp_diff': False}})),
                             ('false', dict(changeover_temp_diff=False))):
        folder = tmp_path / name
        folder.mkdir()
        shutil.copy(SAMPLE_IDF, folder / 'model.idf')
        monkeypatch.chdir(folder)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            AddAccis(**arguments, **changeover)
        [path] = folder.glob('model[[]*.idf')
        texts[name] = _programs(load_idf(path)), load_idf(path)
    programs, idf = texts['all']
    assert all(programs[f'ApplyAST_{zone}'] == ch.zone_program_lines(zone) for zone in ZONES)
    assert all(_inputs(idf, zone) == dict(ChangeoverTempDiff=2, ChangeoverLockTime=90, ChangeoverTrialTime=20,
                                          ChangeoverTrialTol=0.5, ChangeoverMaxACH=0) for zone in ZONES)
    # Without it, the output IDF has none of its objects: the programs of before
    stock, idf = texts['none']
    assert not ch.has_changeover(idf) and ch.INIT_PROGRAM not in stock
    assert all(stock[f'ApplyAST_{zone}'] == pl.format_lines(pl.APPLY_AST_MIXED_MODE, zone=zone) for zone in ZONES)
    assert not any('Changeover' in line for lines in stock.values() for line in lines)
    # For one zone, with zone_arguments
    programs, idf = texts['one']
    assert _inputs(idf, ZONES[0])['ChangeoverTempDiff'] == 1 and _inputs(idf, ZONES[1]) == {}
    assert programs[f'ApplyAST_{ZONES[1]}'] == stock[f'ApplyAST_{ZONES[1]}']
    assert programs[f'ApplyAST_{ZONES[0]}'] == ch.zone_program_lines(ZONES[0])
    # ... or for all of them but one: False (since 2026-12-26) is a zone without it; and False for all of them, none
    assert texts['all but one'][0] == programs
    assert texts['false'][0] == stock

    # It needs mixed mode; and its other arguments without it are not used
    folder = tmp_path / 'wrong'
    folder.mkdir()
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    monkeypatch.chdir(folder)
    with pytest.raises(ValueError, match='changeover_temp_diff .* needs mixed mode'):
        AddAccis(**dict(arguments, script_type='vrf_ac', hvac_mode=[0], ventilation_control=[0]),
                 changeover_temp_diff=2)
    with pytest.raises(ValueError, match='changeover_trial_tolerance must be 0 or more'):
        AddAccis(**arguments, changeover_temp_diff=2, changeover_trial_tolerance=-1)
    with pytest.warns(UserWarning, match=r"changeover from the cooling to the windows \['changeover_lock_time'\] are "
                                         r"not used"):
        AddAccis(**arguments, changeover_lock_time=30)


def _study():
    spec = importlib.util.spec_from_file_location('mixed_mode_rules', REPO / 'tools' / 'mixed_mode_rules.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@needs_energyplus
def test_the_changeover_in_energyplus(tmp_path):
    # Measured on 2026-12-23 (EnergyPlus 25.1; the sample model in Seville, 6 to 8 July, EN 16798-1, HVAC mode 2 and
    # ventilation control 0): without the changeover the windows do not open in these days, and the coils cool in
    # every occupied timestep; with it (2 K, and the defaults) the windows take over from the coils, which have no load
    # in any timestep with them open, and its results are those of the rule ncchg2 of tools/mixed_mode_rules.py (the
    # same changeover as that script writes it, with which it was measured in a year), in every column and row
    from accim.sim.accis import load_idf, modify_accis
    from accim.sim.energyplus_api import run_simulations

    rules = _study()
    model = _model(tmp_path, script_type='vrf_mm')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 6
    run_period.End_Month, run_period.End_Day_of_Month = 7, 8
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(model, min_outdoor_temp_offset=50, max_wind_speed=50)
    rules.add_timestep_outputs(model)
    zones = rules.mixed_mode_zones(model)
    model.saveas(str(tmp_path / 'base.idf'))
    for name in ('stock', 'changeover', 'ncchg2'):
        model = load_idf(tmp_path / 'base.idf')
        if name == 'changeover':
            modify_accis(model, changeover_temp_diff=2)
        elif name == 'ncchg2':
            rules.apply_rule(model, thermostat='no_cooling', changeover=2.0)
        model.saveas(str(tmp_path / f'{name}.idf'))
    jobs = [(tmp_path / f'{name}.idf', EPW, {'output_directory': tmp_path / f'{name}_run', 'output_prefix': 'run'})
            for name in ('stock', 'changeover', 'ncchg2')]
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        results = run_simulations(jobs, processes=3)
    assert all(result.success for result in results), [result.error for result in results]
    for name in ('stock', 'changeover', 'ncchg2'):
        assert '** Severe' not in (tmp_path / f'{name}_run' / 'run.err').read_text(errors='replace')
    package, script = (pd.read_csv(tmp_path / f'{name}_run' / 'run.csv') for name in ('changeover', 'ncchg2'))
    common = [column for column in package.columns if column != 'Date/Time']
    assert len(common) > 100 and set(common) <= set(script.columns)
    for column in common:
        assert np.array_equal(package[column].to_numpy(dtype=float), script[column].to_numpy(dtype=float),
                              equal_nan=True), column
    rows = {name: rules.indicators(tmp_path / f'{name}_run' / 'run.csv', zones, 6) for name in ('stock', 'changeover')}
    both = ('Windows open and cooling (h)', 'Windows open and heating (h)')
    # (measured: 3.8 h with the windows open in 7 openings, none without the changeover; cooling in 20.2 h instead of
    # 24, and 94 kWh of the coils instead of 113; no heating in these days)
    assert rows['stock']['Windows open (h)'] == 0 and rows['changeover']['Windows open (h)'] > 2
    assert [rows['changeover'][name] for name in both] == [0, 0]
    assert rows['changeover']['Cooling (h)'] < rows['stock']['Cooling (h)'] - 2
    assert rows['changeover']['Cooling coils (kWh)'] < 0.9 * rows['stock']['Cooling coils (kWh)']


@needs_energyplus
def test_check_2_of_a_simulation_with_the_changeover(tmp_path, capsys):
    # Measured on 2026-12-23 (EnergyPlus 25.1 alone, with its EMS; an output IDF of AddAccis of the sample model with
    # the changeover at 2 K in one of its two zones, EN 16798-1, HVAC mode 2 and ventilation control 2, the detailed
    # outputs at timestep frequency; 6 to 8 July in Seville): check 2 of verify_accim_simulation expects the opening
    # factor of every window in every timestep that it checks, also in those in which the windows of the zone with
    # the changeover open after its coil cooled; and it checks the windows of the other zone by the rule without it
    # (the inputs of the changeover are those of each zone: found by the review of that day)
    import re

    from accim.utils.verification import verify_accim_simulation

    from .test_verification import _add_accis, _energyplus, _run_energyplus, _window_surfaces

    building = _add_accis(tmp_path, 'timestep', {'Block1:Zone1': {'changeover_temp_diff': 2}}, script_type='vrf_mm',
                          output_type='detailed', comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2],
                          ventilation_control=[2])
    assert ch.has_changeover(building) and _inputs(building, ZONES[1]) == {}
    surfaces = _window_surfaces(building)
    eso, model = _run_energyplus(tmp_path, building, (7, 6), (7, 8))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    output = capsys.readouterr().out
    assert '** Severe' not in (tmp_path / 'out' / 'run.err').read_text(errors='replace')
    assert result.empty and len(surfaces) == 6
    outputs = pd.read_csv(tmp_path / 'out' / 'run.csv')
    outputs.columns = [column.strip() for column in outputs.columns]
    changeovers, with_changeover = 0, 0
    for window, surface in surfaces.items():
        factor = outputs[f'{surface.upper()}:AFN Surface Venting Window or Door Opening Factor [](TimeStep)']
        zone = surface.upper().split('_WALL')[0]
        [coil] = [column for column in outputs.columns
                  if column.startswith(f'{zone} VRF INDOOR UNIT DX COOLING COIL:Cooling Coil Total Cooling Rate')
                  and column.endswith('(TimeStep)')]
        cooled = outputs[coil].shift(1).to_numpy(dtype=float) > 0
        opened = factor.to_numpy(dtype=float) > 0
        [line] = [line for line in output.splitlines() if line.startswith(f"  '{window}' Check2_OpeningFactor")]
        checked = int(re.search(r': 0 mismatch\(es\) in (\d+) timesteps; open in (\d+)$', line).group(1))
        assert line.endswith(f'open in {opened.sum()}')
        if zone.endswith('ZONE1'):
            # The first timestep is not checked, nor those after it until the state of the changeover is known: the
            # longer of its lock and its trial (6 timesteps), and one more, without a changeover that could be tried
            assert 'with the changeover from the cooling to the windows of its zone' in line and 300 < checked <= 424
            with_changeover += 1
            changeovers += int((opened & cooled & ~np.roll(opened, 1)).sum())
            # No cooling coil with load in a timestep with its windows open
            assert not (opened & (outputs[coil].to_numpy(dtype=float) > 0)).any()
        else:
            # The zone without the changeover: the rule of accim, in every timestep but the first one
            assert 'changeover' not in line and checked == 431
    assert with_changeover == 3 and changeovers >= 3


@needs_energyplus
def test_check_2_says_which_windows_it_could_not_check(tmp_path, capsys):
    # A lock longer than the run (three days, in a run of one): the state of the changeover that the warm-up days
    # leave may matter in every timestep, so check 2 has no timestep of the windows of that zone to compare. Its
    # summary read "0 mismatch(es) in 0 timesteps" for them, which is no line of the summary of what was left
    # unchecked (found by the second review of 2026-12-23): it says that they are not checked, and why
    from accim.utils.verification import verify_accim_simulation

    from .test_verification import _add_accis, _energyplus, _run_energyplus, _window_surfaces

    building = _add_accis(tmp_path, 'timestep', {'Block1:Zone1': {'changeover_temp_diff': 2,
                                                                  'changeover_lock_time': 3 * 24 * 60}},
                          script_type='vrf_mm', output_type='detailed', comfort_standard=[1], category=[2],
                          comfort_mode=[3], hvac_mode=[2], ventilation_control=[2])
    surfaces = _window_surfaces(building)
    eso, model = _run_energyplus(tmp_path, building, (7, 6), (7, 6))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    output = capsys.readouterr().out
    assert '** Severe' not in (tmp_path / 'out' / 'run.err').read_text(errors='replace')
    assert result.empty and result.attrs['compared'] and len(surfaces) == 6
    unchecked = [line for line in result.attrs['not_checked'] if 'the state of the changeover of its zone' in line]
    with_changeover = [window for window, surface in surfaces.items()
                       if surface.upper().split('_WALL')[0].endswith('ZONE1')]
    assert len(with_changeover) == 3 and len(unchecked) == 3
    for window in surfaces:
        lines = [line for line in output.splitlines() if line.startswith(f"  '{window}'")]
        if window in with_changeover:
            assert len(lines) == 1 and lines[0].startswith(f"  '{window}': not checked, the state of the changeover")
            assert lines[0].strip() in unchecked
        else:
            # The windows of the other zone are checked as before
            assert any(' Check2_OpeningFactor' in line and ': 0 mismatch(es) in 143 timesteps' in line
                       for line in lines)
    assert 'not everything was checked' in output and 'mismatch(es) in 0 timesteps' not in output
    # AccimSimulationVerifier, which has the same check, does not end its summary as if the windows had passed
    from accim.utils.verification import AccimSimulationVerifier

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        verifier = AccimSimulationVerifier(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    capsys.readouterr()
    assert verifier.violations['window'].empty and verifier.summary.splitlines()[-1] == (
        '0 mismatch(es) of the operation of the windows in what was checked: 3 line(s) above say what was not, and '
        'why.')
