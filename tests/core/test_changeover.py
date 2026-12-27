"""Tests of the trial and lock of mixed mode (``mixed_mode_control='trial_and_lock'``, :mod:`accim.sim.ems.changeover`:
the changeover from the cooling to the windows that the author asked for on 2026-12-23, tried at the ventilation
setpoint since 2026-12-27): its arguments, and its lines in the Erl interpreter of accim, step by step, with the VRF
systems of accim and with the existing HVAC systems. The models with it, check 2 of ``verify_accim_simulation`` and
EnergyPlus are in ``test_mixed_mode_control.py``, with those of the rule."""
import importlib.util
import itertools
from pathlib import Path

import pytest

from accim.sim.ems import changeover as ch
from accim.sim.ems import hvac_off as off
from accim.sim.ems import program_lines as pl

REPO = Path(__file__).resolve().parents[2]
#: The setpoints of the zone of the programs: the windows are open between VST and ACST
VST, ACST, AHST = 25.0, 28.0, 21.0
OUTPUTS = ('ACST_Act_Z', 'AHST_Act_Z', 'VentHours_Z', 'Z_Win_VentOpenFact')
STEP = 1 / 6
#: The windows open (the thermostat without setpoints), closed, and closed while the coil lowers the zone to VST
OPENED, CLOSED, LOWERED = (100.0, -100.0, STEP, 0.4), (ACST, AHST, 0.0, 0.0), (VST, AHST, 0.0, 0.0)


def _erl(programs):
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs

    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    erl.strict = True
    return erl


def _changeover(existing_hvac=False, opening_factor=False):
    """The interpreter of the programs of a zone 'Z' and of its window 'Z_Win' with the trial and lock, with its state
    at 0 (as InitChangeover leaves it). With ``opening_factor``, also the program SetMyVOF_<window> of accim, which
    :func:`_timestep` runs with ``narrowest_difference``."""
    programs = {'Zone': ch.zone_program_lines('Z', existing_hvac),
                'Window': ch.window_program_lines('Z_Win', 'Z', existing_hvac),
                'Off': off.program_lines('Z', ['Z_Win'], trial_and_lock=True)}
    if opening_factor:
        programs['MyVOF'] = pl.format_lines(pl.SET_MY_VOF, window='Z_Win')
    erl = _erl(programs)
    for line in ch.init_program_lines(['Z']):
        erl.set(line.split()[1], 0.0)
    return erl


def _stock(existing_hvac=False):
    """That of the programs of accim ('default'), with those of ``hvac_off_with_windows_open``."""
    zone = pl.APPLY_AST_MIXED_MODE_EXISTING_HVAC if existing_hvac else pl.APPLY_AST_MIXED_MODE
    window = pl.SET_WINDOW_OPERATION_EXISTING_HVAC if existing_hvac else pl.SET_WINDOW_OPERATION
    erl = _erl({'Zone': pl.format_lines(zone, zone='Z'), 'Window': pl.format_lines(window, window='Z_Win'),
                'Off': off.program_lines('Z', ['Z_Win'])})
    erl.set('HVACoffVent', 1.0)
    return erl


def _timestep(erl, operative, outdoor, cooling=0.0, heating=0.0, occupants=2.0, wind=3.0, control=2.0, mode=2.0,
              design_day=0.0, volume=300.0, step=STEP, difference=2.0, lock=60.0, trial=20.0, tolerance=0.5,
              air_changes=0.0, minimum_factor=0.25, widest_difference=6.0, narrowest_difference=None, radiant=27.0,
              middle=VST, programs=('Zone', 'Window', 'Off')):
    """Run the programs for a timestep; the thermostat had 55 and -55 °C. The cooling and the heating are those of the
    coils of the VRF system, and the load to the setpoints of the thermostat of the existing HVAC system. The opening
    factor of the window by the difference between the temperatures (ventilation controls 2 and 3) is 0.4, or, with
    ``narrowest_difference`` (MinTempDiffVOF), that of the program SetMyVOF_<window> for the timestep."""
    values = dict(Z_OpT=operative, Z_OutT=outdoor, Z_RadT=radiant, Z_WindSpeed=wind, Z_CoolCoil=cooling,
                  Z_HeatCoil=heating, Z_LoadToSetpoint=heating - cooling, Occ_count_Z=occupants, Z_Win_OpT=operative,
                  Z_Win_OutT=outdoor, Z_Win_WindSpeed=wind, Z_Win_CoolCoil=cooling, Z_Win_HeatCoil=heating,
                  Z_Win_LoadToSetpoint=heating - cooling, Z_Win_Occ_count=occupants, Z_Win_MyVOF=0.4,
                  roundedACST=ACST, roundedAHST=AHST, ACSTnoTol=ACST + 0.1, VST=middle, MinOutTemp=10.0,
                  MaxWindSpeed=10.0,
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
    for program in programs:
        erl.run(program)
    return tuple(erl.get(name) for name in OUTPUTS)


def _programs(idf):
    return {str(program.Name): [str(line).strip() for line in program.fieldvalues[2:]]
            for program in idf.idfobjects['EnergyManagementSystem:Program']}


def _study():
    """The module of tools/mixed_mode_rules.py."""
    spec = importlib.util.spec_from_file_location('mixed_mode_rules', REPO / 'tools' / 'mixed_mode_rules.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _state(erl):
    return tuple(erl.get(f'{name}_Z') for name in ('ToVST', 'ChangeoverTrial', 'ChangeoverLock'))


def test_the_arguments_of_the_trial_and_lock():
    assert ch.ARGUMENTS == ('changeover_temp_diff', 'changeover_lock_time', 'changeover_trial_time',
                            'changeover_trial_tolerance', 'changeover_max_air_changes')
    assert len(ch.INPUTS) == len(ch.ARGUMENTS) and set(ch.DEFAULTS) == set(ch.ARGUMENTS)
    # The defaults are those with which it was measured
    assert ch.DEFAULTS == dict(changeover_temp_diff=2, changeover_lock_time=60, changeover_trial_time=20,
                               changeover_trial_tolerance=0.5, changeover_max_air_changes=0)
    ch.check_changeover_arguments()
    ch.check_changeover_arguments(0, 0, 0, 0, 0)
    ch.check_changeover_arguments(changeover_temp_diff=1.5, changeover_lock_time=90)
    for name in ch.ARGUMENTS:
        for wrong in (-0.1, '2', True, False, float('nan'), float('inf')):
            with pytest.raises(ValueError, match=name):
                ch.check_changeover_arguments(**{name: wrong})
    with pytest.raises(ValueError, match=r"changeover_lock_time must be 0 or more \(zone 'Office'\)"):
        ch.check_changeover_arguments(changeover_lock_time=-5, where='Office')

    # The inputs of a zone: none with another mode; with this one, those given, those of the zone, or the defaults
    mode = {'mixed_mode_control': 'trial_and_lock'}
    assert ch.changeover_inputs({}) == ch.changeover_inputs({'mixed_mode_control': 'rule'}) == {}
    assert ch.changeover_inputs(mode) == dict(
        ChangeoverTempDiff=2, ChangeoverLockTime=60, ChangeoverTrialTime=20, ChangeoverTrialTol=0.5, ChangeoverMaxACH=0)
    current = dict(ChangeoverTempDiff=3, ChangeoverLockTime=30, ChangeoverTrialTime=10, ChangeoverTrialTol=0.3,
                   ChangeoverMaxACH=8, HVACmode=2, MixedModeCtrl=2)
    assert ch.changeover_inputs({}, current) == {name: current[name] for name in ch.INPUTS}
    assert ch.changeover_inputs({'changeover_lock_time': 0, 'changeover_temp_diff': None}, current) == dict(
        {name: current[name] for name in ch.INPUTS}, ChangeoverLockTime=0)
    assert ch.changeover_inputs(dict(mode, changeover_temp_diff=0), {'HVACmode': 2})['ChangeoverTempDiff'] == 0
    assert ch.changeover_inputs({'mixed_mode_control': 'default'}, current) == {}


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_the_lines_are_those_of_accim_with_those_of_the_trial_and_lock(existing_hvac):
    stock = pl.format_lines(pl.APPLY_AST_MIXED_MODE_EXISTING_HVAC if existing_hvac else pl.APPLY_AST_MIXED_MODE,
                            zone='Z')
    lines = ch.zone_program_lines('Z', existing_hvac)
    # Every line of the program of accim, in its order, but the one that compares the zone with its cooling setpoint,
    # which takes the limit of the trial
    changed = stock.index('if Z_OpT<roundedACST')
    assert 'if Z_OpT<ChangeoverHigh' in lines and stock[changed] not in lines
    rest = iter(lines)
    assert all(line in rest for line in stock[:changed] + stock[changed + 1:])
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
    for program in (lines, window, off.program_lines('Z', ['Z_Win'], trial_and_lock=True)):
        depth = most = 0
        for line in program:
            word = line.split()[0].lower()
            depth += (word == 'if') - (word == 'endif')
            most = max(most, depth)
        assert depth == 0 and most <= 5
    assert ch.init_program_lines(['A', 'B']) == [f'set {name}_{zone} = 0' for zone in 'AB' for name in ch.STATE]


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_out_of_the_changeover_the_windows_are_those_of_accim(existing_hvac):
    # With a difference that the outdoor air never reaches, the programs give what those of accim with
    # hvac_off_with_windows_open give in every HVAC mode and ventilation control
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
        assert _timestep(changed, operative, outdoor, difference=1000.0, **arguments) == expected, (
            operative, outdoor, arguments)
        opened += mode == 2 and expected[3] > 0
    assert opened > 20
    # ... but where the zone could be cold with the windows open: (20 + 22)/2 is its heating setpoint
    assert _timestep(stock, 26.0, 20.0, radiant=22.0) == OPENED
    assert _timestep(_changeover(existing_hvac), 26.0, 20.0, radiant=22.0) == CLOSED
    assert _timestep(_changeover(existing_hvac), 26.0, 20.0, radiant=22.1) == OPENED


def test_the_trial_and_lock_step_by_step():
    erl = _changeover()

    # While the coil cools, if the outdoor air is 2 K cooler than VST or more, the coil lowers the zone to VST
    assert _timestep(erl, 28.0, 23.1, cooling=800.0) == CLOSED                  # 1.9 K cooler than VST
    assert _timestep(erl, 28.0, 20.0, cooling=800.0, heating=50.0) == CLOSED    # the system also heated
    assert _timestep(erl, 28.0, 20.0, cooling=800.0, wind=12.0) == CLOSED       # too much wind
    assert _timestep(erl, 28.0, 5.0, cooling=800.0, radiant=40.0) == CLOSED     # below the minimum outdoor temperature
    assert _timestep(erl, 28.0, 20.0, cooling=800.0, radiant=22.0) == CLOSED    # it could be cold: (20 + 22)/2 = AHST
    assert _state(erl) == (0, 0, 0)
    assert _timestep(erl, 28.0, 23.0, cooling=800.0) == LOWERED and _state(erl) == (1, 0, 0)
    assert _timestep(erl, 25.2, 20.0, cooling=800.0) == LOWERED
    # At VST, up to 0.1 K above it, the windows open and the coil stops: a trial of 20 minutes, two timesteps of 10
    assert _timestep(erl, 25.1, 20.0, cooling=800.0) == OPENED and _state(erl) == (0, 2, 0)
    # ... in which they stay open with the zone up to 0.5 K above or below VST; then, between VST and ACST
    assert _timestep(erl, 25.4, 20.0) == OPENED
    assert _timestep(erl, 24.6, 20.0) == OPENED and _state(erl) == (0, 0, 0)
    assert _timestep(erl, 27.9, 20.0) == OPENED
    # The windows that close because the zone is cool leave no lock
    assert _timestep(erl, 24.9, 20.0) == CLOSED and _state(erl) == (0, 0, 0)
    assert _timestep(erl, 25.1, 20.0) == OPENED
    # The windows cannot keep it below ACST: they close, the cooling comes back, and no other changeover is tried
    # for the 60 minutes of the lock
    assert _timestep(erl, 28.0, 20.0) == CLOSED and _state(erl) == (0, 0, 6)
    for left in (5, 4, 3, 2, 1):
        assert _timestep(erl, 28.0, 20.0, cooling=800.0) == CLOSED and _state(erl) == (0, 0, left)
    assert _timestep(erl, 28.0, 20.0, cooling=800.0) == LOWERED and _state(erl) == (1, 0, 0)
    # A trial that fails (0.5 K above VST) sets the lock too; and one that ends 0.5 K below VST, none
    assert _timestep(erl, 25.0, 20.0, cooling=800.0) == OPENED
    assert _timestep(erl, 25.5, 20.0) == CLOSED and _state(erl) == (0, 1, 6)
    erl = _changeover()
    assert _timestep(erl, 25.0, 20.0, cooling=800.0) == OPENED
    assert _timestep(erl, 24.5, 20.0) == CLOSED and _state(erl)[2] == 0
    # A coil that has not lowered the zone to VST in the time of the lock gives up for as long
    erl = _changeover()
    for _ in range(6):
        assert _timestep(erl, 27.0, 20.0, cooling=800.0) == LOWERED
    assert _timestep(erl, 27.0, 20.0, cooling=800.0) == CLOSED and _state(erl) == (0, 0, 6)
    # Nobody in the zone: no setpoints; and no changeover on the design days nor in the other HVAC modes
    assert _timestep(_changeover(), 28.0, 20.0, cooling=800.0, occupants=0.0) == (100.0, -100.0, 0.0, 0.0)
    assert _timestep(_changeover(), 28.0, 20.0, cooling=800.0, design_day=1.0) == CLOSED
    assert _timestep(_changeover(), 25.0, 20.0, cooling=800.0, design_day=1.0) == CLOSED
    assert _timestep(_changeover(), 28.0, 20.0, cooling=800.0, mode=0.0) == CLOSED
    assert _timestep(_changeover(), 25.0, 20.0, cooling=800.0, mode=0.0) == CLOSED
    assert _timestep(_changeover(), 26.0, 20.0, cooling=800.0, mode=1.0, control=0.0) == _timestep(
        _stock(), 26.0, 20.0, cooling=800.0, mode=1.0, control=0.0)


def test_the_zone_is_never_tried_above_its_cooling_setpoint():
    # VST does not follow cooling_setpoint_maximum, and an offset moves it: with VST at the cooling setpoint or above
    # it, a zone that its coil held there was at VST, and its windows opened with a limit above the setpoint (found by
    # the review of 2026-12-27)
    for middle in (ACST, ACST + 1.5):
        for operative in (ACST - 0.1, ACST, ACST + 0.05):
            erl = _changeover()
            assert _timestep(erl, operative, 20.0, cooling=800.0, middle=middle) == CLOSED
            assert _state(erl) == (0, 0, 0)
    # With VST just below it, the limit of the trial is the cooling setpoint, not VST + 0.5 K
    middle = ACST - 0.05
    erl = _changeover()
    assert _timestep(erl, ACST, 20.0, cooling=800.0, middle=middle)[2:] == CLOSED[2:] and _state(erl) == (1, 0, 0)
    assert _timestep(erl, ACST - 0.01, 20.0, cooling=800.0, middle=middle) == OPENED
    assert _timestep(erl, ACST + 0.1, 20.0, middle=middle) == CLOSED and _state(erl) == (0, 1, 6)


def test_the_output_of_the_lowering_is_of_the_timesteps_in_which_it_acts():
    # ... not without occupants, on a design day or in another HVAC mode (the same review)
    for case in (dict(mode=0.0), dict(mode=1.0, control=0.0), dict(design_day=1.0), dict(occupants=0.0)):
        erl = _changeover()
        _timestep(erl, 27.0, 20.0, cooling=800.0, **case)
        assert _state(erl) == (0, 0, 0), case


def test_the_times_of_the_trial_and_lock_are_whole_timesteps():
    quarter = dict(step=0.25, cooling=800.0)
    opened = (100.0, -100.0, 0.25, 0.4)

    # With timesteps of 15 minutes, the trial of 20 minutes is one timestep and the lock of 60, four
    erl = _changeover()
    assert _timestep(erl, 25.0, 20.0, **quarter) == opened and _state(erl) == (0, 1, 0)
    assert _timestep(erl, 25.5, 20.0, step=0.25) == CLOSED and _state(erl) == (0, 0, 4)
    # The lock that the user gives: 30 minutes are two timesteps of 15; and none
    erl = _changeover()
    assert _timestep(erl, 25.0, 20.0, lock=30.0, **quarter) == opened
    assert _timestep(erl, 25.5, 20.0, step=0.25, lock=30.0) == CLOSED and _state(erl)[2] == 2
    assert _timestep(erl, 25.0, 20.0, lock=30.0, **quarter) == CLOSED
    assert _timestep(erl, 25.0, 20.0, lock=30.0, **quarter) == opened
    assert _timestep(erl, 25.5, 20.0, step=0.25, lock=0.0) == CLOSED and _state(erl)[2] == 0
    assert _timestep(erl, 25.0, 20.0, lock=0.0, **quarter) == opened
    # ... with which the coil lowers the zone for as long as it takes
    erl = _changeover()
    assert all(_timestep(erl, 27.0, 20.0, cooling=800.0, lock=0.0) == LOWERED for _ in range(20))
    # Without a trial, the windows stay open only between VST and ACST
    erl = _changeover()
    assert _timestep(erl, 25.0, 20.0, cooling=800.0, trial=0.0) == OPENED and _state(erl) == (0, 0, 0)
    assert _timestep(erl, 24.9, 20.0, trial=0.0) == CLOSED
    # The difference that the user gives, from VST
    assert _timestep(_changeover(), 28.0, 24.1, cooling=800.0, difference=1.0) == CLOSED
    assert _timestep(_changeover(), 28.0, 24.0, cooling=800.0, difference=1.0) == LOWERED
    assert _timestep(_changeover(), 28.0, 25.0, cooling=800.0, difference=0.0) == LOWERED
    assert _timestep(_changeover(), 28.0, 25.1, cooling=800.0, difference=0.0) == CLOSED


def test_the_trial_and_lock_with_the_existing_hvac_systems():
    erl = _changeover(existing_hvac=True)

    # The thermostat asked for cooling (a negative load to the setpoints), and not for heating
    assert _timestep(erl, 28.0, 20.0, heating=800.0) == CLOSED
    assert _timestep(erl, 28.0, 20.0, cooling=800.0) == LOWERED
    assert _timestep(erl, 25.0, 20.0, cooling=800.0) == OPENED and _state(erl) == (0, 2, 0)
    assert _timestep(erl, 25.5, 20.0) == CLOSED and _state(erl)[2] == 6


def test_no_changeover_to_windows_that_would_stay_shut():
    # With ventilation controls 2 and 3 the windows open by the factor of SetMyVOF_<window>, which is the minimum
    # opening factor (MultiplierVOF) when the outdoor air is MaxTempDiffVOF cooler than the zone or more: with a
    # minimum of 0 they are shut, and the coil lowers no zone for them
    shut = dict(cooling=800.0, minimum_factor=0.0)
    for control in (2.0, 3.0):
        assert _timestep(_changeover(), 28.0, 20.0, control=control, **shut) == CLOSED     # 8 K cooler, above 6
        assert _timestep(_changeover(), 28.0, 22.0, control=control, **shut) == CLOSED     # 6 K: their factor is 0
        assert _timestep(_changeover(), 28.0, 22.5, control=control, **shut) == LOWERED
        assert _timestep(_changeover(), 28.0, 20.0, control=control, cooling=800.0) == LOWERED    # a minimum of 0.25
        assert _timestep(_changeover(), 28.0, 20.0, control=control, widest_difference=9.0, **shut) == LOWERED
    # With ventilation controls 0 and 1 the windows open fully, whatever those inputs
    for control in (0.0, 1.0):
        assert _timestep(_changeover(), 25.0, 15.0, control=control, radiant=40.0, **shut) == (100.0, -100.0, STEP, 1.0)


def test_the_setpoints_stay_while_the_open_windows_have_an_opening_factor_of_0():
    # With ventilation controls 2 and 3 and a minimum opening factor of 0, the windows that the program of the zone has
    # open are shut when the outdoor air is 6 K cooler than the zone or more: in those timesteps the zone has its
    # setpoints, as with its windows closed (the third review of 2026-12-23). The opening factors are those of the
    # program SetMyVOF_<window>: 1 up to 1 K, and from there to the minimum at 6 K
    def run(erl, operative, outdoor, cooling=0.0, control=2.0, minimum_factor=0.0):
        return _timestep(erl, operative, outdoor, cooling=cooling, control=control, minimum_factor=minimum_factor,
                         narrowest_difference=1.0)

    for control in (2.0, 3.0):
        # An opening of the rule of accim (the HVAC system off, the zone between its setpoints, 7 K cooler outdoors)
        assert run(_changeover(opening_factor=True), 26.5, 19.5, control=control) == (ACST, AHST, STEP, 0.0)
        assert run(_changeover(opening_factor=True), 26.5, 19.5, control=control,
                   minimum_factor=0.25) == (100.0, -100.0, STEP, 0.25)
        # A changeover with the outdoor air 5.5 K cooler: an opening factor of 0.1
        erl = _changeover(opening_factor=True)
        assert run(erl, 25.1, 19.6, cooling=800.0, control=control) == pytest.approx((100.0, -100.0, STEP, 0.1))
        # ... and in its trial the outdoor air gets 6.1 K cooler than the zone: the windows shut, and its setpoints
        # are back; and 5.9 K cooler in the next timestep, the last one of the trial: they open again
        assert run(erl, 25.4, 19.3, control=control) == (ACST, AHST, STEP, 0.0)
        assert run(erl, 25.4, 19.5, control=control) == pytest.approx((100.0, -100.0, STEP, 0.02))


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_the_changeover_of_the_loads_that_some_air_changes_can_take(existing_hvac):
    # 3 kW with the outdoor air 5 K cooler than the zone, in 300 m3, need 3000 x 3600 / (1206 x 5 x 300) = 5.97 air
    # changes per hour
    assert ch.AIR_HEAT_CAPACITY == 1206
    for cooling, expected in ((3000.0, LOWERED), (3100.0, CLOSED)):
        assert _timestep(_changeover(existing_hvac), 28.0, 23.0, cooling=cooling, air_changes=6.0) == expected
    # Without the condition (0, the default), whatever the load; and in a larger zone the same air changes take more
    assert _timestep(_changeover(existing_hvac), 28.0, 23.0, cooling=9000.0) == LOWERED
    assert _timestep(_changeover(existing_hvac), 28.0, 23.0, cooling=3100.0, air_changes=6.0, volume=400.0) == LOWERED
    # The load of a zone that is being lowered is another one, and does not stop it
    erl = _changeover(existing_hvac)
    assert _timestep(erl, 28.0, 23.0, cooling=3000.0, air_changes=6.0) == LOWERED
    assert _timestep(erl, 26.0, 23.0, cooling=9000.0, air_changes=6.0) == LOWERED
    assert _timestep(erl, 25.1, 23.0, cooling=9000.0, air_changes=6.0) == OPENED
