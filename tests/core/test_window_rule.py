"""Tests of the rule of mixed mode that compares temperatures (``mixed_mode_control='rule'``,
:mod:`accim.sim.ems.window_rule`, which the author asked for on 2026-12-26 and 2026-12-27): its lines in the Erl
interpreter of accim, condition by condition. The models with it, check 2 of ``verify_accim_simulation`` and EnergyPlus
are in ``test_mixed_mode_control.py``."""
import pytest

from accim.sim.ems import program_lines as pl
from accim.sim.ems import window_rule as wr

from ._mixed_mode import ACST, AHST, STEP, VST, erl_of

OPENED, CLOSED = (100.0, -100.0, STEP, 1.0), (ACST, AHST, 0.0, 0.0)


def _rule(existing_hvac=False, windows=('Z_Win',), cooling=True, **state):
    """The interpreter of the programs of a zone 'Z' with the rule, with the state of InitWindowRule, or ``state``."""
    programs = {'Rule': wr.rule_program_lines('Z', windows, existing_hvac, cooling),
                wr.INIT_PROGRAM: wr.init_program_lines(['Z'])}
    programs.update({f'MyVOF_{window}': pl.format_lines(pl.SET_MY_VOF, window=window) for window in windows})
    erl = erl_of(programs)
    erl.run(wr.INIT_PROGRAM)
    for name, value in state.items():
        erl.set(f'{name}_Z', value)
    return erl


def _timestep(erl, operative, outdoor, radiant, air, cooling=0.0, heating=0.0, before=None, occupants=2.0, wind=3.0,
              control=0.0, mode=2.0, design_day=0.0, minimum_factor=0.25, windows=('Z_Win',), high=ACST, hours=STEP):
    """Run the rule for a timestep (of ``hours``), after programs of accim that decided something else (55, -55, 9 and
    9); with ``before``, the operative temperature of the previous timestep (for the trend)."""
    values = dict(Z_OpT=operative, Z_OutT=outdoor, Z_RadT=radiant, Z_AirT=air, Z_WindSpeed=wind, Z_CoolCoil=cooling,
                  Z_HeatCoil=heating, Z_LoadToSetpoint=heating - cooling, Occ_count_Z=occupants, roundedACST=high,
                  roundedAHST=AHST, VST=VST, MinOutTemp=10.0, MaxWindSpeed=10.0, VentCtrl=control, HVACmode=mode,
                  DesignDay=design_day, ZoneTimeStep=hours, MultiplierVOF=minimum_factor, MinTempDiffVOF=1.0,
                  MaxTempDiffVOF=6.0, ACST_Act_Z=55.0, AHST_Act_Z=-55.0, VentHours_Z=9.0)
    for window in windows:
        values.update({f'{window}_OpT': operative, f'{window}_OutT': outdoor, f'{window}_VentOpenFact': 9.0})
    if before is not None:
        values['OpTPrev_Z'] = before
    for name, value in values.items():
        erl.set(name, value)
    for window in windows:
        erl.run(f'MyVOF_{window}')
    erl.run('Rule')
    return tuple(erl.get(name) for name in ('ACST_Act_Z', 'AHST_Act_Z', 'VentHours_Z',
                                            *(f'{window}_VentOpenFact' for window in windows)))


def test_the_lines_of_the_rule():
    lines = wr.rule_program_lines('Z', ['A', 'B'])
    assert lines[0] == 'if HVACmode == 2' and lines[-1] == 'endif'
    # EnergyPlus allows five levels of nested IF blocks
    depth = most = 0
    for line in lines:
        word = line.split()[0].lower()
        depth += (word == 'if') - (word == 'endif')
        most = max(most, depth)
    assert depth == 0 and most <= 5
    assert [line for line in lines if 'VentOpenFact' in line] == [
        'set A_VentOpenFact = WinOpening', 'set B_VentOpenFact = WinOpening',
        'set A_VentOpenFact = 0', 'set B_VentOpenFact = 0']
    # With the existing HVAC systems, the cooling is a negative load to the setpoints
    existing = wr.rule_program_lines('Z', ['A'], existing_hvac=True)
    assert not any('Coil' in line for line in existing)
    assert ({'if Z_LoadToSetpoint < 0', 'if Z_LoadToSetpoint >= 0'} <= set(existing)
            and any('(Z_LoadToSetpoint > 0)' in line for line in existing))
    assert wr.init_program_lines(['Z']) == [
        f"set {name}_Z = {dict(WinEffect=0.25, EffectAt=1).get(name, 0)}" for name in wr.STATE]


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_the_conditions_with_the_windows_closed(existing_hvac):
    def run(*args, state=None, **kwargs):
        erl = _rule(existing_hvac, **(state or {}))
        result = _timestep(erl, *args, **kwargs)
        reason = erl.get('WinReason_Z')
        assert result == (OPENED if reason == 1 else CLOSED)
        return reason

    # The coil held the zone at 28 °C, with its surfaces at 29 and its air at 27; the outdoor air at 22: opening
    # takes 1/4 of the 7 K between the surfaces and the outdoor air (27.25), and half of it with the air of the zone
    # as cool as the outdoor air (25.5)
    cooled = dict(cooling=800.0)
    assert run(28.0, 22.0, 29.0, 27.0, **cooled) == 1
    # [2] The outdoor air must be cooler than the air of the zone, not only than its operative temperature
    assert run(28.0, 27.0, 29.0, 27.0, **cooled) == 2 and run(28.0, 27.5, 29.0, 27.0, **cooled) == 2
    # [3] The zone, and its surfaces when the windows are open, above VST
    assert run(25.0, 22.0, 27.0, 26.0) == 3 and run(26.0, 22.0, 25.0, 26.0) == 3
    assert run(26.0, 22.0, 25.4, 26.0, state=dict(RadTDrop=0.4)) == 3
    assert run(26.0, 22.0, 25.5, 26.0, state=dict(RadTDrop=0.4)) == 1
    # [4] The zone with all of its air as cold as the outdoor air: (15 + 27)/2 = AHST
    assert run(27.0, 15.0, 27.0, 26.0) == 4 and run(27.0, 15.1, 27.0, 26.0) == 1
    assert run(27.0, 15.5, 27.0, 26.0, state=dict(RadTDrop=0.5)) == 4
    # [5] The warmest that it is expected to be: 30 - (30 - 22)/4 = 28 = ACST; and with what was measured, more or less
    assert run(28.0, 22.0, 30.0, 27.0, **cooled) == 5 and run(28.0, 21.9, 30.0, 27.0, **cooled) == 1
    assert run(28.0, 22.0, 30.0, 27.0, state=dict(WinEffect=0.3), **cooled) == 1
    assert run(28.0, 22.0, 29.0, 27.0, state=dict(WinEffect=0.1), **cooled) == 5
    # ... or with its air as much warmer than the outdoor air as in the last opening: (29 + 22 + 5)/2 = 28
    assert run(28.0, 22.0, 29.0, 27.0, state=dict(AirOver=5.0), **cooled) == 5
    assert run(28.0, 22.0, 29.0, 27.0, state=dict(AirOver=4.9), **cooled) == 1
    # ... but without cooling the zone does not get warmer than its own trend: 2 x 27 - 26.5 = 27.5, below ACST
    assert run(27.0, 22.0, 30.0, 26.5, before=26.5) == 1
    assert run(27.5, 22.0, 30.0, 26.5, before=27.0) == 5
    # [6] No heating, the wind and the minimum outdoor temperature
    assert run(26.0, 22.0, 27.0, 26.0, heating=100.0) == 6
    assert run(26.0, 22.0, 27.0, 26.0, wind=10.1) == 6 and run(26.0, 22.0, 27.0, 26.0, wind=10.0) == 1
    assert run(27.0, 10.0, 33.0, 26.0, before=26.9) == 6
    # ... and windows whose opening factor would be 0 (6 K or more cooler with a minimum factor of 0)
    assert run(27.0, 20.9, 28.0, 26.5, before=26.9, control=2.0, minimum_factor=0.0) == 6
    # (with the coil on, windows that would not open would not cool the zone: 28.5 °C, that of its surfaces)
    assert run(28.0, 21.0, 28.5, 27.0, control=2.0, minimum_factor=0.0, **cooled) == 5
    # Of the first one that is not true, in that order
    assert run(25.0, 27.0, 25.0, 26.0) == 2


def test_nobody_the_design_days_and_the_other_hvac_modes():
    erl = _rule()
    assert _timestep(erl, 28.0, 22.0, 29.0, 27.0, occupants=0.0) == (100.0, -100.0, 0.0, 0.0)
    assert erl.get('WinReason_Z') == 0
    assert _timestep(_rule(), 28.0, 22.0, 29.0, 27.0, design_day=1.0) == CLOSED
    assert _timestep(_rule(), 28.0, 22.0, 29.0, 27.0, occupants=0.0, design_day=1.0) == CLOSED
    # In the other HVAC modes, what the programs of accim decided
    for mode in (0.0, 1.0):
        assert _timestep(_rule(), 28.0, 22.0, 29.0, 27.0, mode=mode) == (55.0, -55.0, 9.0, 9.0)


def test_the_windows_stay_open_by_the_trend_of_the_zone():
    def opened(outdoor=22.0):
        erl = _rule()
        assert _timestep(erl, 28.0, outdoor, 29.0, 27.0, cooling=800.0) == OPENED
        assert (erl.get('WinSteps_Z'), erl.get('WinFrom_Z')) == (1, 2)
        return erl

    # The trend, 2 x OpT - its previous value, below ACST...
    erl = opened()
    assert _timestep(erl, 27.0, 22.0, 28.8, 24.5) == OPENED and erl.get('WinSteps_Z') == 2
    assert _timestep(erl, 27.4, 22.0, 28.8, 24.5) == OPENED         # 27.8
    assert _timestep(erl, 27.7, 22.0, 28.8, 24.5) == CLOSED         # 28.0
    assert erl.get('WinReason_Z') == 5 and erl.get('WinSteps_Z') == 0
    # ... and above AHST, but in the first timestep, whose change is that of the opening: OpT itself
    erl = opened(14.0)
    assert _timestep(erl, 24.4, 14.0, 28.0, 20.0) == OPENED         # 20.8, below AHST
    assert _timestep(erl, 22.6, 14.0, 28.0, 20.0) == CLOSED and erl.get('WinReason_Z') == 4
    erl = opened(14.0)
    assert _timestep(erl, 21.0, 14.0, 28.0, 20.0) == CLOSED and erl.get('WinReason_Z') == 4
    # They close when the surfaces are at VST, not when the zone is
    erl = opened()
    assert _timestep(erl, 24.8, 22.0, 25.1, 23.0) == OPENED
    assert _timestep(erl, 24.7, 22.0, 25.0, 23.0) == CLOSED and erl.get('WinReason_Z') == 3


def test_the_outdoor_air_is_compared_with_the_air_of_the_zone_of_the_same_moment():
    # With the windows open, the air of the zone that the program reads is that of the previous timestep: it is
    # compared with the outdoor air of that timestep (that of the opening here, 22 °C), and not with that of now
    def after_opening(air, outdoor):
        erl = _rule()
        assert _timestep(erl, 28.0, 22.0, 29.0, 27.0, cooling=800.0) == OPENED
        result = _timestep(erl, 26.0, outdoor, 27.0, air)
        assert result == (OPENED if erl.get('WinReason_Z') == 1 else CLOSED)
        return erl.get('WinReason_Z')

    assert after_opening(22.3, 22.0) == 1
    # A morning that warms by 0.4 K in the timestep, with the air of the zone 0.3 K warmer than the outdoor air: that of
    # now is above the air of the zone of then, and the windows closed until 2026-12-28, and opened again
    assert after_opening(22.3, 22.4) == 1
    # Heat that came in with the outdoor air: it was not cooler than the air of the zone
    assert after_opening(22.0, 21.5) == after_opening(21.9, 22.5) == 2
    # With the windows closed the outdoor air is that of now, whatever it was: that which would come in
    erl = _rule()
    assert _timestep(erl, 28.0, 30.0, 29.0, 27.0, cooling=800.0) == CLOSED and erl.get('WinReason_Z') == 2
    assert _timestep(erl, 28.0, 22.0, 29.0, 27.0, cooling=800.0) == OPENED
    erl = _rule()
    assert _timestep(erl, 28.0, 26.9, 29.0, 27.0, cooling=800.0) == CLOSED and erl.get('WinReason_Z') == 5
    assert _timestep(erl, 28.0, 27.1, 29.0, 27.0, cooling=800.0) == CLOSED and erl.get('WinReason_Z') == 2


def test_what_the_rule_measures_in_an_opening():
    erl = _rule()
    assert _timestep(erl, 28.0, 22.0, 29.0, 27.0, cooling=800.0) == OPENED
    # After its first timestep: the surfaces fell 0.2 K; opening took (28.8 - 26.8)/(28.8 - 22) of what separates the
    # surfaces from the outdoor air; and the air of the zone was 2.5 K warmer than it
    assert _timestep(erl, 26.8, 22.5, 28.8, 24.5) == OPENED
    assert erl.get('RadTDrop_Z') == pytest.approx(0.2) and erl.get('AirOver_Z') == pytest.approx(2.5)
    assert erl.get('WinEffect_Z') == pytest.approx(2.0 / 6.8) and erl.get('EffectAt_Z') == 1
    # In the next ones, the smallest effect of those with the surfaces farther from the outdoor air than the band
    # between the setpoints (7 K); and the last excess
    assert _timestep(erl, 26.4, 22.5, 28.6, 24.0) == OPENED
    assert erl.get('WinEffect_Z') == pytest.approx(2.0 / 6.8) and erl.get('AirOver_Z') == pytest.approx(1.5)
    assert _timestep(erl, 26.9, 21.5, 28.6, 24.0) == OPENED         # 1.7/6.1, but only 6.1 K
    assert erl.get('WinEffect_Z') == pytest.approx(2.0 / 6.8) and erl.get('RadTDrop_Z') == pytest.approx(0.2)
    assert _timestep(erl, 27.0, 22.5, 28.6, 24.0) == OPENED         # 1.6/7.1
    assert erl.get('WinEffect_Z') == pytest.approx(1.6 / 7.1) and erl.get('AirOver_Z') == pytest.approx(2.5)
    # Not with the outdoor air as close to the surfaces as the air of the zone (28.6 - 25.2 = 2 x (28.6 - 26.9))
    assert _timestep(erl, 26.9, 25.2, 28.6, 27.0) == OPENED
    assert _timestep(erl, 26.95, 25.2, 28.6, 27.0) == OPENED and erl.get('WinEffect_Z') == pytest.approx(1.6 / 7.1)
    # An opening that did not follow the cooling measures it only if the surfaces are farther from the outdoor air than
    # that band; the drop and the excess, always
    erl = _rule()
    assert _timestep(erl, 26.0, 22.0, 28.0, 25.5, before=26.0) == OPENED and erl.get('WinFrom_Z') == 1
    assert _timestep(erl, 25.8, 20.9, 27.9, 24.0) == OPENED
    assert erl.get('WinEffect_Z') == 0.25 and erl.get('WinFrom_Z') == 1 and erl.get('AirOver_Z') == 2.0
    assert _timestep(erl, 25.7, 20.5, 27.95, 24.0) == OPENED
    assert erl.get('WinEffect_Z') == pytest.approx(2.25 / 7.05) and erl.get('WinFrom_Z') == 0


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_a_bad_measurement_does_not_keep_the_windows_closed_for_ever(existing_hvac):
    # The rule measures with the windows open, so what keeps them closed was never measured again until 2026-12-31: in a
    # sample house in Seville, an opening of ten minutes on a windy 13 January, in which its surfaces fell 4 K, kept
    # them closed for the rest of the year. After some hours with occupants and the windows closed, no less is expected
    # of them than at the beginning
    cooled = 28.0, 22.0, 29.0, 27.0
    hours = round(wr.FORGETS_AFTER / STEP)
    for state, reason in ((dict(RadTDrop=4.0), 3), (dict(AirOver=5.9), 5), (dict(WinEffect=-0.04), 5),
                          (dict(WinEffect=0.05, EffectAt=0.25), 5),
                          (dict(RadTDrop=4.0, AirOver=5.9, WinEffect=-0.04, OpenPrev=1.0), 3)):
        erl = _rule(existing_hvac, **state)
        for step in range(hours):
            assert _timestep(erl, *cooled, cooling=800.0) == CLOSED and erl.get('WinReason_Z') == reason, (state, step)
        assert _timestep(erl, *cooled, cooling=800.0) == OPENED, state
        assert (erl.get('WinEffect_Z'), erl.get('EffectAt_Z')) == (0.25, 1) and erl.get('WinShut_Z') == 0
    # The hours without occupants and the design days do not count, since the windows are closed in them whatever the
    # rule expects: an office does not forget on Monday what it measured on Friday
    erl = _rule(existing_hvac, RadTDrop=4.0)
    for step in range(hours - 1):
        assert _timestep(erl, *cooled, cooling=800.0) == CLOSED
    for step in range(2 * hours):
        assert _timestep(erl, *cooled, occupants=0.0) == (100.0, -100.0, 0.0, 0.0)
        assert _timestep(erl, *cooled, design_day=1.0)[2:] == (0.0, 0.0)
    assert erl.get('RadTDrop_Z') == 4.0 and _timestep(erl, *cooled, cooling=800.0) == CLOSED
    assert erl.get('RadTDrop_Z') == 0 and _timestep(erl, *cooled, cooling=800.0) == OPENED
    # The count begins again when the windows open
    assert _timestep(erl, 24.0, 22.0, 24.6, 23.0) == CLOSED and erl.get('RadTDrop_Z') == pytest.approx(4.4)
    for step in range(hours - 2):
        _timestep(erl, *cooled, cooling=800.0)
    assert erl.get('RadTDrop_Z') == pytest.approx(4.4) and _timestep(erl, *cooled, cooling=800.0) == CLOSED
    assert erl.get('RadTDrop_Z') == 0 and _timestep(erl, *cooled, cooling=800.0) == OPENED


@pytest.mark.parametrize('steps', [1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30, 60])
def test_it_forgets_after_24_hours_with_every_timestep(steps):
    # A timestep of a third of an hour is not a binary number: the sum of 24 hours of them is not exactly 24
    cooled = dict(operative=28.0, outdoor=22.0, radiant=29.0, air=27.0, cooling=800.0, hours=1 / steps)
    erl = _rule(RadTDrop=4.0)
    for step in range(24 * steps - 1):
        assert _timestep(erl, **cooled) == CLOSED and erl.get('RadTDrop_Z') == 4.0, step
    assert _timestep(erl, **cooled) == CLOSED and erl.get('RadTDrop_Z') == 0
    assert _timestep(erl, **cooled) == (100.0, -100.0, 1 / steps, 1.0)


def test_what_opens_the_windows_is_not_forgotten():
    # An effect larger than the initial one, for the opening with which it was measured, is kept: if it was too large,
    # the opening that it brings measures it again
    for effect, opening, left in ((0.4, 1.0, (0.4, 1.0)), (0.1, 0.25, (0.1, 0.25)), (0.25, 1.0, (0.25, 1.0)),
                                  (0.24, 1.0, (0.25, 1.0)), (0.06, 0.25, (0.25, 1.0))):
        erl = _rule(WinEffect=effect, EffectAt=opening, WinShut=wr.FORGETS_AFTER)
        assert _timestep(erl, 24.0, 22.0, 24.0, 24.0) == CLOSED
        assert (erl.get('WinEffect_Z'), erl.get('EffectAt_Z')) == left
    # In a zone that nothing cools the rule has the drop only
    lines = wr.rule_program_lines('Z', ['A'], True, cooling=False)
    assert 'set RadTDrop_Z = 0' in lines and not any('WinEffect_Z' in line or 'AirOver_Z' in line for line in lines)


def test_the_effect_needs_a_difference_of_temperatures():
    # With the outdoor air at nearly the temperature of the surfaces, the effect is a quotient of two small numbers that
    # are not of the same moment: in a heavy building in Tampa, -0.15 with a difference of 0.18 K kept the windows
    # closed for 158 hours of June (until 2026-12-31)
    for difference, measured in ((0.18, False), (0.99, False), (1.01, True), (3.0, True)):
        erl = _rule(WinSteps=1, WinFrom=2, WinEffect=0.4, EffectAt=1.0, OpenPrev=1.0, OutTPrev=27.0 - difference,
                    OpTPrev=27.0, RadTPrev=27.0)
        assert _timestep(erl, 27.02, 27.0 - difference, 27.0, 27.0) == OPENED
        assert erl.get('WinEffect_Z') == pytest.approx(-0.02 / difference if measured else 0.4)
        assert erl.get('WinFrom_Z') == (0 if measured else 2)


def test_the_windows_that_would_open_less_than_when_they_were_measured():
    # With ventilation control 2 the opening factor goes from 1 (1 K cooler outdoors) to 0.25 (6 K cooler): what
    # opening is expected to take falls in proportion, and the excess grows
    state = dict(WinEffect=0.3, EffectAt=1.0, OpenPrev=1.0, AirOver=1.0)
    arguments = (27.9, 21.9, 29.0, 27.0)        # 6 K cooler: a factor of 0.25
    # 29 - 0.3 x 7.1 = 26.87 with the windows of the measurement; 29 - 0.075 x 7.1 = 28.47 with these
    assert _timestep(_rule(**state), *arguments, cooling=800.0) == OPENED
    erl = _rule(**state)
    assert _timestep(erl, *arguments, cooling=800.0, control=2.0) == CLOSED and erl.get('WinReason_Z') == 5
    # Measured with the same opening: no correction
    assert _timestep(_rule(**dict(state, EffectAt=0.25, OpenPrev=0.25)), *arguments, cooling=800.0,
                     control=2.0) == pytest.approx((100.0, -100.0, STEP, 0.25))
    # The excess: (29 + 21.9 + 1 x 1/0.25)/2 = 27.45; with 2 K, 29.45
    state.update(EffectAt=0.25)
    assert _timestep(_rule(**state), *arguments, cooling=800.0, control=2.0)[0] == 100.0
    assert _timestep(_rule(**dict(state, AirOver=2.0)), *arguments, cooling=800.0, control=2.0) == CLOSED


def test_the_initial_effect_is_that_of_windows_open_in_full():
    # Before the first opening, windows that would open little cool the zone little (the review of 2026-12-27: the
    # first opening with a small minimum opening factor took a zone 2 K above its cooling setpoint)
    lines = wr.init_program_lines(['Z'])
    assert 'set WinEffect_Z = 0.25' in lines and 'set EffectAt_Z = 1' in lines
    assert len(lines) == len(wr.STATE) and all(
        line.endswith(' = 0') for line in lines if not line.startswith(('set WinEffect_', 'set EffectAt_')))


def test_the_timesteps_before_the_first_environment():
    # Before BeginNewEnvironment, which is when InitWindowRule runs, EnergyPlus runs two timesteps of the first day,
    # and EnergyPlus 26.1 stops there if a program does operations with variables that nothing has set (its comparisons
    # take them as 0): the rule sets the state itself. It did not until 2026-12-28, and stopped that version
    erl, expected = _rule(), _rule()
    for name in wr.STATE:
        erl.set(f'{name}_Z', 0.0)
    arguments = 28.0, 22.0, 29.0, 27.0
    assert _timestep(erl, *arguments, cooling=800.0) == _timestep(expected, *arguments, cooling=800.0) == OPENED
    assert {name: erl.get(f'{name}_Z') for name in wr.STATE} == {
        name: expected.get(f'{name}_Z') for name in wr.STATE}
    # ... and does not touch it from then on
    assert erl.get('WinSteps_Z') == 1 and _timestep(erl, 26.5, 22.0, 27.5, 25.5, before=26.6) == OPENED
    assert erl.get('WinSteps_Z') == 2
    lines = wr.rule_program_lines('Z', ['A'])
    assert lines[1:5] == ['if EffectAt_Z > 0', 'else', 'run InitWindowRule', 'endif']


def test_all_the_windows_of_the_zone_open_together():
    windows = ('A', 'B')
    erl = _rule(windows=windows)
    assert _timestep(erl, 28.0, 25.5, 29.0, 27.0, cooling=800.0, control=2.0, windows=windows) == pytest.approx(
        (ACST, AHST, 0.0, 0.0, 0.0))
    found = _timestep(erl, 26.0, 23.0, 26.5, 26.0, before=26.0, control=2.0, windows=windows)
    assert found == pytest.approx((100.0, -100.0, STEP, 0.7, 0.7))
