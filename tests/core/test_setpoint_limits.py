"""Tests for the minimum and maximum of the setpoints and the occupied hours below some temperatures (proposal B5,
:mod:`accim.sim.ems.setpoint_limits`).

EN 16798-1:2019, Annex B: Table B.2 gives the default design values of the indoor operative temperature (the minimum
for heating and the maximum for cooling, by type of building and category), which B.2.2 applies in winter also to the
buildings without mechanical cooling. ``heating_setpoint_minimum`` and ``cooling_setpoint_maximum`` bound the setpoints
of the ACCIS (with and without the tolerance; tasks G5 and H1 of the review of 1.2.0), whatever the comfort standard and
the comfort mode, and ``report_hours_below`` adds the occupied hours below some temperatures (section 5, B5, of the
proposals of 1.2.0). The setpoints based on the PMV have
neither minimum nor maximum (decision D5). The unit tests run the EMS programs with the Erl interpreter of accim
(compute_setpoints); the last tests simulate output IDFs of AddAccis with EnergyPlus 25.1 (a winter and a summer week,
verify_accim_simulation, and both backends).
"""
import re
import shutil
import subprocess
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from accim.constants import EN16798_TABLE_B2
from accim.energyplus import default_energyplus_folder, find_energyplus
from accim.sim.ems import program_lines as pl
from accim.sim.ems import setpoint_limits as sl
from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
from accim.sim.ems.setpoint_lines import ROUNDING
from accim.sim.preview import compute_setpoints
from accim.utils import get_setpoint_ems_code, get_setpoint_ems_programs, print_setpoint_ems_code

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
# An output IDF of accim 0.x (before SetAST_Master), with one program SetInputData for all the zones
LEGACY_IDF = next((REPO / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'runEp').glob('TestModel_V2510*.idf'), None)
IDD_25_1 = default_energyplus_folder('25.1') / 'Energy+.idd'
needs_idd = pytest.mark.skipif(not (IDD_25_1.exists() and SAMPLE_IDF.exists()),
                               reason='needs EnergyPlus 25.1 and the sample IDF of the repository')
ZONES = ['Block1_Zone1', 'Block1_Zone2']
STEPS = 6


def test_the_values_of_table_b2_of_en16798_1():
    # EN 16798-1:2019 (UNE-EN 16798-1:2020, page 49), Table B.2: living spaces of residential buildings and offices
    assert EN16798_TABLE_B2 == {
        ('residential', 1): (21.0, 25.5), ('residential', 2): (20.0, 26.0), ('residential', 3): (18.0, 27.0),
        ('residential', 4): (16.0, 28.0), ('office', 1): (21.0, 25.5), ('office', 2): (20.0, 26.0),
        ('office', 3): (19.0, 27.0), ('office', 4): (18.0, 28.0)}
    for minimum, maximum in EN16798_TABLE_B2.values():
        sl.check_setpoint_limits(minimum, maximum)


def test_the_minimum_and_maximum_are_checked():
    sl.check_setpoint_limits(None, None)
    sl.check_setpoint_limits(20, None)
    sl.check_setpoint_limits(None, 26.5)
    sl.check_setpoint_limits(np.float64(20), np.int64(26))
    with pytest.raises(ValueError, match=r'heating_setpoint_minimum must be a number \(°C\) or None, not \'20\''):
        sl.check_setpoint_limits('20', None)
    with pytest.raises(ValueError, match='cooling_setpoint_maximum must be a number'):
        sl.check_setpoint_limits(None, True)
    with pytest.raises(ValueError, match=r"heating_setpoint_minimum \(26\) must be lower than cooling_setpoint_maximum "
                                         r"\(26\) \(zone 'Zone1'\)"):
        sl.check_setpoint_limits(26, 26, where='Zone1')
    # With the tolerance of the setpoints (finding A19 of the self-audit of 2026-11-11): the thermostats get the minimum
    # plus the tolerance and the maximum minus it, so the maximum must be at least twice the tolerance above the minimum
    sl.check_setpoint_limits(20, 20.3, setpoint_tolerance=0.1)
    sl.check_setpoint_limits(20, 20.15, setpoint_tolerance=0)
    sl.check_setpoint_limits(20, 20.15, setpoint_tolerance=None)
    sl.check_setpoint_limits(20, None, setpoint_tolerance=5)
    with pytest.raises(ValueError, match=r"cooling_setpoint_maximum \(20.15\) must be at least twice the tolerance of "
                                         r"the setpoints \(0.1 K\) above heating_setpoint_minimum \(20\) \(zone "
                                         r"'Zone1'\)"):
        sl.check_setpoint_limits(20, 20.15, where='Zone1', setpoint_tolerance=0.1)
    with pytest.raises(ValueError, match='must be at least twice the tolerance'):
        sl.check_setpoint_limits(20, 20.3, setpoint_tolerance=-0.25)
    # Exactly twice the tolerance (2027-01-01): with the sums of the EMS, as EnergyPlus 25.1 does. The setpoints of the
    # thermostats of the sample model crossed with the first three, and not with the last one
    for minimum, maximum, tolerance in ((20, 20.2, 0.1), (24, 24.2, 0.1), (22.3, 22.9, 0.3)):
        with pytest.raises(ValueError, match=rf'cooling_setpoint_maximum \({maximum}\) must be more than twice the '
                                             rf'tolerance of the setpoints \({tolerance} K\) above .* \({minimum}\)'):
            sl.check_setpoint_limits(minimum, maximum, setpoint_tolerance=tolerance)
    sl.check_setpoint_limits(21, 21.5, setpoint_tolerance=0.25)


def test_the_limits_of_the_thermostats():
    # The setpoints that the thermostats get where the minimum and the maximum bound them: with the tolerances of the
    # zone (AHSTtol, and ACSTtol, its negative)
    assert sl.thermostat_limits(20, 26, 0.1, -0.1) == (20 + 0.1, 26 + -0.1)
    assert sl.thermostat_limits(20, None, 0.25, -0.25) == (20.25, None)
    assert sl.thermostat_limits(None, 26) == (None, 26.0)
    assert sl.thermostat_limits(20, 26, 'x', None) == (20.0, 26.0)


def test_the_temperatures_of_the_hours_below_are_checked():
    assert sl.check_hours_below(None) == [] and sl.check_hours_below([]) == []
    assert sl.check_hours_below(18) == [18]
    assert sl.check_hours_below((18, 17.5, -2)) == [18, 17.5, -2]
    for value in ('18', [18, 'x'], [True], {'T': 18}):
        with pytest.raises(ValueError, match='report_hours_below must be a list of temperatures'):
            sl.check_hours_below(value)
    with pytest.raises(ValueError, match='repeated temperatures'):
        sl.check_hours_below([18, 18.0])


def test_the_names_of_the_hours_below():
    assert sl.hours_below_variable(18, 'Zone1') == 'HoursBelow_18_Zone1'
    assert sl.hours_below_variable(18.0, 'Zone1') == 'HoursBelow_18_Zone1'
    assert sl.hours_below_variable(17.5, 'Zone1') == 'HoursBelow_17p5_Zone1'
    assert sl.hours_below_variable(-2.25, 'Zone1') == 'HoursBelow_m2p25_Zone1'


def test_the_lines_of_the_program_of_the_limits():
    # The thermostats get the minimum and the maximum with the tolerance of the setpoints (finding A19 of the self-audit
    # of 2026-11-11, decided on 2026-11-12): AHSTtol is the tolerance, and ACSTtol its negative
    minimum = ['if AHST < AHSTmin+AHSTtol', 'set AHST = AHSTmin+AHSTtol', 'endif']
    maximum = ['if ACST > ACSTmax+ACSTtol', 'set ACST = ACSTmax+ACSTtol', 'endif']
    # Those bounds are the rounded setpoints when they bound them (finding B5-2 of the review of 1.2.0)
    exact_floor = ['if AHST <= AHSTmin+AHSTtol', 'set roundedAHST = AHSTmin+AHSTtol', 'endif']
    exact = ['if ACST >= ACSTmax+ACSTtol', 'set roundedACST = ACSTmax+ACSTtol', 'endif']
    # The setpoints without the tolerance are bounded too (finding B5-1)
    floor_no_tolerance = ['if AHSTnoTol < AHSTmin', 'set AHSTnoTol = AHSTmin', 'endif']
    ceiling_no_tolerance = ['if ACSTnoTol > ACSTmax', 'set ACSTnoTol = ACSTmax', 'endif']
    # The bounds, and the rounding of the subprograms of SetAST again
    assert sl.limit_program_lines(True, False) == minimum + list(ROUNDING) + exact_floor + floor_no_tolerance
    assert sl.limit_program_lines(False, True) == maximum + list(ROUNDING) + exact + ceiling_no_tolerance
    assert sl.limit_program_lines(True, True) == (minimum + maximum + list(ROUNDING) + exact_floor + exact
                                                  + floor_no_tolerance + ceiling_no_tolerance)


def test_the_minimum_and_maximum_are_the_rounded_setpoints_that_they_bound():
    # Finding B5-2 of the review of 1.2.0: the strict rounding gives one step below the maximum (25.9999 with 26 and
    # the default accuracy) and one step above a minimum whose product by the accuracy is not exact (19.1 * 100 is
    # 1910.0000000000002), but the program sets the rounded setpoints to the minimum and the maximum
    programs = {'Rounding': list(ROUNDING), 'Limits': sl.limit_program_lines(True, True)}
    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    erl.set('AHSTtol', 0)
    erl.set('ACSTtol', 0)
    for accuracy, minimum, maximum in ((10000, 20, 26), (100, 19.1, 26.1), (10, 18.6, 25.3)):
        for name, value in dict(AHST=minimum - 1, ACST=maximum + 1, AHSTmin=minimum, ACSTmax=maximum,
                                SetpointAcc=accuracy, AHSTnoTol=minimum - 1.1, ACSTnoTol=maximum + 1.1).items():
            erl.set(name, value)
        erl.run('Limits')
        assert (erl.get('roundedAHST'), erl.get('roundedACST')) == (minimum, maximum)
        assert (erl.get('AHSTnoTol'), erl.get('ACSTnoTol')) == (minimum, maximum)
        # With a tolerance (finding A19): the thermostats get the minimum plus it and the maximum minus it, whatever
        # the accuracy of the rounding, and the setpoints without the tolerance, the minimum and the maximum
        for tolerance in (0.1, 0.25):
            for name, value in dict(AHST=minimum - 1, ACST=maximum + 1, AHSTtol=tolerance, ACSTtol=-tolerance,
                                    AHSTnoTol=minimum - 1 - tolerance, ACSTnoTol=maximum + 1 + tolerance).items():
                erl.set(name, value)
            erl.run('Limits')
            assert (erl.get('roundedAHST'), erl.get('roundedACST')) == (minimum + tolerance, maximum + -tolerance)
            assert (erl.get('AHSTnoTol'), erl.get('ACSTnoTol')) == (minimum, maximum)
            assert sl.thermostat_limits(minimum, maximum, tolerance, -tolerance) == (minimum + tolerance,
                                                                                    maximum + -tolerance)
            # A setpoint of the comfort model between the minimum and the minimum plus the tolerance (its value without
            # the tolerance, below the minimum): the thermostat gets the minimum plus the tolerance too
            for name, value in dict(AHST=minimum + tolerance / 2, ACST=maximum - tolerance / 2,
                                    AHSTnoTol=minimum - tolerance / 2, ACSTnoTol=maximum + tolerance / 2).items():
                erl.set(name, value)
            erl.run('Limits')
            assert (erl.get('roundedAHST'), erl.get('roundedACST')) == (minimum + tolerance, maximum + -tolerance)
            assert (erl.get('AHSTnoTol'), erl.get('ACSTnoTol')) == (minimum, maximum)
        erl.set('AHSTtol', 0)
        erl.set('ACSTtol', 0)
        # As the rounding alone would give them
        erl.set('AHST', minimum)
        erl.set('ACST', maximum)
        erl.run('Rounding')
        if accuracy == 10000:
            assert erl.get('roundedACST') == pytest.approx(25.9999, rel=0, abs=1e-12)
        if (accuracy, minimum) == (100, 19.1):
            assert erl.get('roundedAHST') == pytest.approx(19.11, rel=0, abs=1e-12)
    # The setpoints that the minimum and the maximum do not bound are rounded as before
    for name, value in dict(AHST=21.234, ACST=24.567, AHSTmin=20, ACSTmax=26, SetpointAcc=100, AHSTnoTol=21.134,
                            ACSTnoTol=24.667).items():
        erl.set(name, value)
    erl.run('Limits')
    assert (erl.get('roundedAHST'), erl.get('roundedACST')) == pytest.approx((21.24, 24.56), rel=0, abs=1e-12)
    assert (erl.get('AHSTnoTol'), erl.get('ACSTnoTol')) == (21.134, 24.667)


@pytest.mark.parametrize('offset', [0, -1.5])
@pytest.mark.parametrize('control', [0, 1, 2, 3, 4])
def test_the_ventilation_setpoint_stays_between_the_setpoints(control, offset):
    # Since 2027-01-01: with INT EN16798, category 2, and a maximum of 26 °C, the comfort temperature is above the
    # cooling setpoint in 2,928 hours of a year in Seville, and the windows were closed in all but 18 of them at most
    programs = {'SetVST': pl.with_automatic_opening(list(pl.SET_VST), control == 4),
                'Limits': sl.ventilation_program_lines()}
    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))

    def ventilation_setpoints(comfort, heating, cooling, **inputs):
        """Without the limits and with them."""
        values = dict(ComfStand=1, ComfMod=3, VentCtrl=control, VSToffset=offset, MinOToffset=50, CurrentTime=12,
                      RMOT=20, PMOT=20, AHSTall=10, ACSTaul=30, ComfTemp=comfort, roundedAHST=heating,
                      roundedACST=cooling)
        for name, value in {**values, **inputs}.items():
            erl.set(name, value)
        erl.run('SetVST')
        before = erl.get('VST')
        erl.run('Limits')
        return pytest.approx((before - offset, erl.get('VST') - offset))

    if control in (1, 3):
        # They ventilate above the heating setpoint of the thermostat, which the minimum bounds already
        assert ventilation_setpoints(27.7, 23.8, 25.9) == (23.8, 23.8)
        return
    # Between both setpoints, the comfort temperature; at the cooling setpoint or above it (the maximum), and at the
    # heating setpoint or below it (the minimum), the middle of both
    assert ventilation_setpoints(25.8, 21.9, 25.9) == (25.8, 25.8)
    assert ventilation_setpoints(25.9, 22.0, 25.9) == (25.9, 23.95)
    assert ventilation_setpoints(27.7, 23.8, 25.9) == (27.7, 24.85)
    assert ventilation_setpoints(20.2, 20.1, 23.1) == (20.2, 20.2)
    assert ventilation_setpoints(20.1, 20.1, 23.0) == (20.1, 21.55)
    assert ventilation_setpoints(18.0, 20.1, 20.9) == (18.0, 20.5)
    # The 22.5 °C of ESP CTE from 7 to 15 h, with a maximum of 22.4 °C
    assert ventilation_setpoints(0, 20.1, 24.9, ComfStand=0) == (22.5, 22.5)
    assert ventilation_setpoints(0, 20.1, 22.3, ComfStand=0) == (22.5, 21.2)
    # Out of the applicability limits and with the static setpoints, it was the middle already
    assert ventilation_setpoints(18.0, 20.1, 25.0, RMOT=5) == (22.55, 22.55)
    assert ventilation_setpoints(27.7, 20.1, 25.0, ComfMod=0) == (22.55, 22.55)
    # The 22.5 °C of the hours without cooling of comfort mode 1, with a minimum of 22.3, 22.4 and 23 °C: 2.5 °C above
    # the heating setpoint, and not the middle of 23.1 and 50 °C. In January in Seville the zones got to 35.3 °C with it
    for heating, ventilation in ((20.1, 22.5), (22.4, 22.5), (22.5, 25), (23.1, 25.6)):
        for values in (dict(RMOT=5), dict(ComfStand=2, PMOT=5)):
            assert ventilation_setpoints(18.0, heating, 50, ComfMod=1, **values) == (22.5, ventilation)
    # and the middle with a maximum too, which cools them
    assert ventilation_setpoints(18.0, 23.1, 25.9, ComfMod=1, RMOT=5) == (22.5, 24.5)


def test_the_hours_below_in_the_erl_interpreter():
    lines = sl.hours_below_lines('Z', [18, 17.5])
    erl = ErlProgramSet({'CountHoursBelow_Z': lines}, global_variables=['Occ_count_Z', 'Z_OpT', 'HoursBelow_18_Z',
                                                                          'HoursBelow_17p5_Z'])
    erl.set('ZoneTimeStep', 0.25)
    for occupants, temperature, expected in ((2, 17, (0.25, 0.25)), (2, 17.5, (0.25, 0)), (2, 18, (0, 0)),
                                             (0, 17, (0, 0)), (1, -5, (0.25, 0.25))):
        erl.set('Occ_count_Z', occupants)
        erl.set('Z_OpT', temperature)
        erl.run('CountHoursBelow_Z')
        assert (erl.get('HoursBelow_18_Z'), erl.get('HoursBelow_17p5_Z')) == expected


# The setpoints ------------------------------------------------------------------------------------------------------

def _rounded_up(values, accuracy):
    """The heating setpoints as ROUNDING rounds them: up, to the accuracy."""
    return np.ceil(values * accuracy) / accuracy


def _rounded_down(values, accuracy):
    """The cooling setpoints as ROUNDING rounds them: down, strictly, to the accuracy."""
    return (np.ceil(values * accuracy) - 1) / accuracy


@pytest.mark.parametrize('comfort_standard, category, comfort_mode, minimum, maximum', [
    (1, 2, 3, 20, 26),      # INT EN16798, adaptive, both
    (2, 80, 2, 21.5, None),  # INT ASHRAE55, the minimum only
    (0, None, None, None, 24.5),  # ESP CTE, static setpoints, the maximum only
])
def test_the_setpoints_are_bounded_before_their_rounding(comfort_standard, category, comfort_mode, minimum, maximum):
    # The maximum is the cooling setpoint that it bounds, not one step of the accuracy below it (finding B5-2)
    # Without tolerance, the setpoints without the tolerance are those that SetAST calculates, before their rounding
    arguments = dict(frequency='timestep', start_date='01/07', setpoint_tolerance=0, setpoint_accuracy=10)
    reference = compute_setpoints(EPW, comfort_standard, category, comfort_mode, **arguments)
    bounded = compute_setpoints(EPW, comfort_standard, category, comfort_mode, heating_setpoint_minimum=minimum,
                                cooling_setpoint_maximum=maximum, **arguments)
    heating = reference['AHSTnoTol'].to_numpy()
    cooling = reference['ACSTnoTol'].to_numpy()
    assert np.array_equal(reference['AHST'], _rounded_up(heating, 10))
    assert np.array_equal(reference['ACST'], _rounded_down(cooling, 10))
    if minimum is not None:
        heating = np.maximum(heating, minimum)
        assert (reference['AHSTnoTol'] < minimum).any()
    if maximum is not None:
        cooling = np.minimum(cooling, maximum)
        assert (reference['ACSTnoTol'] > maximum).any()
    # The setpoints of the zone are those of bounding AHST and ACST before their rounding (as at the end of SetAST)
    assert np.array_equal(bounded['AHSTnoTol'], heating) and np.array_equal(bounded['ACSTnoTol'], cooling)
    assert np.array_equal(bounded['AHST'], _rounded_up(heating, 10))
    if maximum is None:
        assert np.array_equal(bounded['ACST'], _rounded_down(cooling, 10))
    else:
        assert np.array_equal(bounded['ACST'], np.where(cooling >= maximum, maximum, _rounded_down(cooling, 10)))
    if minimum is not None:
        assert bounded['AHST'].min() == minimum
    if maximum is not None:
        assert bounded['ACST'].max() == maximum
    # The other values do not change
    others = [column for column in reference.columns if column not in ('AHST', 'ACST', 'AHSTnoTol', 'ACSTnoTol')]
    pd.testing.assert_frame_equal(bounded[others], reference[others])


def _limit_near(values, quantile):
    """A multiple of 0.1 near a quantile of some setpoints without the tolerance that none of them, with or without the
    tolerance of 0.1 K, is equal to (so that whether the limit bounds them does not depend on rounding errors)."""
    start = float(np.quantile(values, quantile).round(1))
    for step in range(100):
        for candidate in (round(start + 0.1 * step, 1), round(start - 0.1 * step, 1)):
            if all(np.abs(values + shift - candidate).min() > 1e-6 for shift in (-0.1, 0, 0.1)):
                return candidate
    raise AssertionError('no limit found')


@pytest.mark.parametrize('comfort_standard, category, comfort_mode', [(1, 2, 3), (2, 80, 2)])
def test_the_minimum_and_maximum_bound_the_setpoints_without_the_tolerance(comfort_standard, category, comfort_mode):
    # Finding B5-1 of the review of 1.2.0: with a tolerance of 0.1 K, the setpoints without the tolerance (the limits
    # of the comfort band of the hour counters) are bounded by the minimum and the maximum themselves, not by the
    # minimum minus the tolerance (and the maximum plus it); the thermostats get the bounded setpoints with the
    # tolerance: the minimum plus the tolerance, or the maximum minus it, where they bound them (finding A19 of the
    # self-audit of 2026-11-11, decided on 2026-11-12; before, the minimum and the maximum themselves)
    arguments = dict(frequency='timestep', start_date='01/07', setpoint_tolerance=0.1, setpoint_accuracy=10)
    reference = compute_setpoints(EPW, comfort_standard, category, comfort_mode, **arguments)
    heating, cooling = reference['AHSTnoTol'].to_numpy(), reference['ACSTnoTol'].to_numpy()
    minimum, maximum = _limit_near(heating, 0.3), _limit_near(cooling, 0.7)
    bounded = compute_setpoints(EPW, comfort_standard, category, comfort_mode, heating_setpoint_minimum=minimum,
                                cooling_setpoint_maximum=maximum, **arguments)
    np.testing.assert_array_equal(bounded['AHSTnoTol'], np.maximum(heating, minimum))
    np.testing.assert_array_equal(bounded['ACSTnoTol'], np.minimum(cooling, maximum))
    assert bounded['AHSTnoTol'].min() == minimum and bounded['ACSTnoTol'].max() == maximum
    # Some setpoints without the tolerance were between the minimum minus the tolerance and the minimum (and between the
    # maximum and the maximum plus the tolerance), which the minimum and the maximum did not bound before
    near_floor = (heating > minimum - 0.1) & (heating < minimum)
    near_ceiling = (cooling < maximum + 0.1) & (cooling > maximum)
    assert near_floor.any() or near_ceiling.any()
    # The setpoints of the thermostats, with the tolerance: where the minimum bounds the setpoint without the tolerance,
    # the minimum plus the tolerance (and the maximum minus it), also for the setpoints that were between the limit and
    # the limit with the tolerance
    np.testing.assert_array_equal(bounded['AHST'], np.where(heating < minimum, minimum + 0.1, reference['AHST']))
    np.testing.assert_array_equal(bounded['ACST'], np.where(cooling > maximum, maximum + -0.1, reference['ACST']))
    assert bounded['AHST'].min() == minimum + 0.1 and bounded['ACST'].max() == maximum + -0.1
    assert (bounded['AHST'] >= bounded['AHSTnoTol']).all() and (bounded['ACST'] <= bounded['ACSTnoTol']).all()
    # The tolerance is kept where they bound them: the thermostat is 0.1 K within the limit of the comfort band
    bound_heating, bound_cooling = (heating < minimum), (cooling > maximum)
    assert bound_heating.any() and bound_cooling.any()
    np.testing.assert_allclose((bounded['AHST'] - bounded['AHSTnoTol'])[bound_heating], 0.1, rtol=0, atol=1e-12)
    np.testing.assert_allclose((bounded['ACSTnoTol'] - bounded['ACST'])[bound_cooling], 0.1, rtol=0, atol=1e-12)
    others = [column for column in reference.columns if column not in ('AHST', 'ACST', 'AHSTnoTol', 'ACSTnoTol')]
    pd.testing.assert_frame_equal(bounded[others], reference[others])


def test_the_setpoint_ems_code_with_the_minimum_and_maximum():
    code = get_setpoint_ems_code(1, 2, 3)
    assert 'AHSTmin' not in code and 'ApplySetpointLimits' not in code
    code = get_setpoint_ems_code(1, 2, 3, heating_setpoint_minimum=20)
    assert 'set AHSTmin = 20' in code and 'if AHST < AHSTmin+AHSTtol' in code
    assert 'set ACSTmax' not in code and 'if ACST > ACSTmax' not in code
    assert '! --- ApplySetpointLimits_<zone>: after SetASTnoTol, the minimum heating setpoint' in code
    assert code.index('! --- SetASTnoTol') < code.index('! --- ApplySetpointLimits_<zone>')
    programs = get_setpoint_ems_programs(1, 2, 3, heating_setpoint_minimum=20, cooling_setpoint_maximum=26.5)
    names = list(programs)
    assert names[-2:] == ['SetASTnoTol', 'ApplySetpointLimits_<zone>']
    assert programs['ApplySetpointLimits_<zone>'] == sl.limit_program_lines(True, True)
    assert {'set AHSTmin = 20', 'set ACSTmax = 26.5'} <= set(programs['SetInputData_<zone>'])
    # The limiter of the drift can leave the same temperature for both setpoints, which the rounding would cross
    programs = get_setpoint_ems_programs(1, 2, 3, heating_setpoint_minimum=20, drift_mode='window')
    assert programs['ApplySetpointLimits_<zone>'] == sl.limit_program_lines(True, False, limiter=True)
    with pytest.raises(ValueError, match='must be lower than'):
        get_setpoint_ems_code(1, 2, 3, heating_setpoint_minimum=27, cooling_setpoint_maximum=26)
    # With the tolerance of the setpoints (0.1 K by default): the thermostats on the minimum and the maximum would cross
    with pytest.raises(ValueError, match=r'must be at least twice the tolerance of the setpoints \(0.1 K\)'):
        get_setpoint_ems_code(1, 2, 3, heating_setpoint_minimum=26, cooling_setpoint_maximum=26.1)
    assert 'set ACSTmax = 26.1' in get_setpoint_ems_code(1, 2, 3, heating_setpoint_minimum=26,
                                                         cooling_setpoint_maximum=26.1, setpoint_tolerance=0.05)
    assert 'AHSTmin+AHSTtol and ACSTmax+ACSTtol' in code


def test_the_names_of_the_development_of_accim_1_2_0():
    # Task H1 of the review of 1.2.0 (decision 8 of block F): heating_setpoint_floor and cooling_setpoint_ceiling,
    # renamed before the release, are deprecated aliases of heating_setpoint_minimum and cooling_setpoint_maximum
    from accim.sim.arguments import DEPRECATED_ARGUMENT_NAMES

    assert DEPRECATED_ARGUMENT_NAMES == {'heating_setpoint_floor': 'heating_setpoint_minimum',
                                         'cooling_setpoint_ceiling': 'cooling_setpoint_maximum'}
    assert sl.INPUTS == ('AHSTmin', 'ACSTmax')
    new = get_setpoint_ems_code(1, 2, 3, heating_setpoint_minimum=20, cooling_setpoint_maximum=26)
    with pytest.warns(DeprecationWarning, match=r'The argument names heating_setpoint_floor, cooling_setpoint_ceiling '
                                                r'of get_setpoint_ems_code\(\) are deprecated since accim 1\.2\.0; use '
                                                r'the new names \(heating_setpoint_floor -> heating_setpoint_minimum; '
                                                r'cooling_setpoint_ceiling -> cooling_setpoint_maximum\)'):
        old = get_setpoint_ems_code(1, 2, 3, heating_setpoint_floor=20, cooling_setpoint_ceiling=26)
    assert old == new and 'set AHSTmin = 20' in new and 'set ACSTmax = 26' in new and 'floor' not in new.lower()
    with pytest.warns(DeprecationWarning, match='get_setpoint_ems_programs'):
        assert (get_setpoint_ems_programs(1, 2, 3, heating_setpoint_floor=20)
                == get_setpoint_ems_programs(1, 2, 3, heating_setpoint_minimum=20))
    with pytest.raises(TypeError, match="got the argument 'heating_setpoint_minimum' twice"):
        get_setpoint_ems_code(1, 2, 3, heating_setpoint_floor=20, heating_setpoint_minimum=20)
    with pytest.warns(DeprecationWarning, match='compute_setpoints'):
        old = compute_setpoints(EPW, 1, 2, 3, start_date='01/12', cooling_setpoint_ceiling=26)
    pd.testing.assert_frame_equal(old, compute_setpoints(EPW, 1, 2, 3, start_date='01/12',
                                                         cooling_setpoint_maximum=26))
    with pytest.warns(DeprecationWarning, match='print_setpoint_ems_code'):
        print_setpoint_ems_code(1, 2, 3, heating_setpoint_floor=20)


# The models ---------------------------------------------------------------------------------------------------------

def _add_accis(folder, monkeypatch, **arguments):
    from accim.sim.accis import AddAccis

    folder.mkdir(exist_ok=True)
    shutil.copy(SAMPLE_IDF, folder / 'TestModel.idf')
    monkeypatch.chdir(folder)
    values = dict(script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='standard',
                  output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto',
                  setpoint_type='temperature', comfort_standard=[1, 2], category=[1, 80], comfort_mode=[3],
                  hvac_mode=[2], ventilation_control=[0], confirm=True, verbose=False)
    values.update(arguments)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        AddAccis(**values)
    return {path.name: path for path in folder.glob('TestModel[[]*.idf')}


def _programs(idf):
    return {p.Name: [str(line).strip() for line in p.fieldvalues[2:]]
            for p in idf.idfobjects['EnergyManagementSystem:Program']}


def _global_variables(idf):
    return [[str(name).strip() for name in g.fieldvalues[1:] if str(name).strip()]
            for g in idf.idfobjects['EnergyManagementSystem:GlobalVariable']]


@needs_idd
def test_add_accis_adds_the_minimum_and_maximum(tmp_path, monkeypatch):
    from accim.sim.accis import load_idf

    reference = _add_accis(tmp_path / 'reference', monkeypatch)
    # With None, the output IDFs are those without the arguments (those of 1.1.0)
    same = _add_accis(tmp_path / 'none', monkeypatch, heating_setpoint_minimum=None, cooling_setpoint_maximum=None,
                      report_hours_below=None)
    assert sorted(same) == sorted(reference) and len(reference) == 2
    assert all(same[name].read_bytes() == reference[name].read_bytes() for name in reference)
    outputs = _add_accis(tmp_path / 'limits', monkeypatch, heating_setpoint_minimum=20, cooling_setpoint_maximum=26)
    assert sorted(outputs) == sorted(reference)
    for name in reference:
        idf, before = load_idf(outputs[name]), load_idf(reference[name])
        programs, programs_before = _programs(idf), _programs(before)
        added = [f'{prefix}_{zone}' for prefix in ('ApplySetpointLimits', 'ApplyLimitsVST') for zone in ZONES]
        assert set(programs) - set(programs_before) == set(added)
        # The same programs, in the same order, but the inputs of the zones and the lines that run the new programs
        assert [p for p in programs if p not in added] == list(programs_before)
        for zone in ZONES:
            assert programs[f'ApplySetpointLimits_{zone}'] == sl.limit_program_lines(True, True)
            # The inputs, in the order of accim.sim.ems.inputs.INPUT_VARIABLES
            inputs = programs[f'SetInputData_{zone}']
            new = ['set AHSTmin = 20', 'set ACSTmax = 26']
            assert inputs[inputs.index(new[0]):inputs.index(new[0]) + 2] == new
            assert [line for line in inputs if line not in new] == programs_before[f'SetInputData_{zone}']
            run = programs[f'RunACCIS_{zone}']
            assert run[run.index('run SetASTnoTol') + 1] == f'run ApplySetpointLimits_{zone}'
            assert programs[f'ApplyLimitsVST_{zone}'] == sl.ventilation_program_lines()
            assert run[run.index('run SetVST') + 1] == f'run ApplyLimitsVST_{zone}'
            assert [line for line in run if line not in (f'run ApplySetpointLimits_{zone}',
                                                         f'run ApplyLimitsVST_{zone}')] == programs_before[
                f'RunACCIS_{zone}']
        changed = {f'SetInputData_{zone}' for zone in ZONES} | {f'RunACCIS_{zone}' for zone in ZONES} | set(added)
        assert all(programs[p] == programs_before[p] for p in programs if p not in changed)
        assert _global_variables(idf) == _global_variables(before) + [['AHSTmin', 'ACSTmax']]
        assert sl.zone_limits(idf) == {zone: {'AHSTmin': 20, 'ACSTmax': 26} for zone in ZONES}


@needs_idd
def test_the_minimum_and_maximum_of_some_zones(tmp_path, monkeypatch):
    from accim.sim.accis import load_idf

    outputs = _add_accis(tmp_path, monkeypatch, comfort_standard=[1], category=[1],
                         zone_arguments={'Block1:Zone2': {'heating_setpoint_minimum': 21}})
    [idf] = [load_idf(path) for path in outputs.values()]
    programs = _programs(idf)
    for prefix in ('ApplySetpointLimits', 'ApplyLimitsVST'):
        assert f'{prefix}_Block1_Zone1' not in programs and f'{prefix}_Block1_Zone2' in programs
        assert f'run {prefix}_Block1_Zone1' not in programs['RunACCIS_Block1_Zone1']
    assert programs['ApplySetpointLimits_Block1_Zone2'] == sl.limit_program_lines(True, False)
    assert sl.zone_limits(idf) == {'Block1_Zone1': {'AHSTmin': None, 'ACSTmax': None},
                                   'Block1_Zone2': {'AHSTmin': 21, 'ACSTmax': None}}
    # The zone takes the maximum of all the zones, and its own minimum
    outputs = _add_accis(tmp_path / 'both', monkeypatch, comfort_standard=[1], category=[1],
                         cooling_setpoint_maximum=26, zone_arguments={'Block1:Zone2': {'heating_setpoint_minimum': 21}})
    [idf] = [load_idf(path) for path in outputs.values()]
    assert sl.zone_limits(idf) == {'Block1_Zone1': {'AHSTmin': None, 'ACSTmax': 26},
                                   'Block1_Zone2': {'AHSTmin': 21, 'ACSTmax': 26}}


@needs_idd
def test_add_accis_checks_the_minimum_and_maximum(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match='must be lower than'):
        _add_accis(tmp_path, monkeypatch, heating_setpoint_minimum=26, cooling_setpoint_maximum=25)
    with pytest.raises(ValueError, match=r"must be lower than cooling_setpoint_maximum \(21\) \(zone 'Block1:Zone1'\)"):
        _add_accis(tmp_path, monkeypatch, heating_setpoint_minimum=22,
                   zone_arguments={'Block1:Zone1': {'cooling_setpoint_maximum': 21}})
    with pytest.raises(ValueError, match='must be a number'):
        _add_accis(tmp_path, monkeypatch, cooling_setpoint_maximum='26')
    # The thermostats get them with the tolerance (finding A19 of the self-audit of 2026-11-11): the maximum must be
    # at least twice the largest tolerance of the output IDFs (or that of the zone) above the minimum
    with pytest.raises(ValueError, match=r'cooling_setpoint_maximum \(20.3\) must be at least twice the tolerance of '
                                         r'the setpoints \(0.2 K\) above heating_setpoint_minimum \(20\)'):
        _add_accis(tmp_path, monkeypatch, heating_setpoint_minimum=20, cooling_setpoint_maximum=20.3,
                   setpoint_tolerance_start=0.1, setpoint_tolerance_end=0.2, setpoint_tolerance_step=0.1)
    with pytest.raises(ValueError, match=r"must be at least twice the tolerance of the setpoints \(0.3 K\) above "
                                         r"heating_setpoint_minimum \(20\) \(zone 'Block1:Zone1'\)"):
        _add_accis(tmp_path, monkeypatch, heating_setpoint_minimum=20, cooling_setpoint_maximum=20.5,
                   zone_arguments={'Block1:Zone1': {'setpoint_tolerance': 0.3}})
    # The PMV-based setpoints have neither minimum nor maximum (decision D5)
    with pytest.raises(ValueError, match="need setpoint_type 'temperature'"):
        _add_accis(tmp_path, monkeypatch, setpoint_type='pmv', heating_setpoint_minimum=20)
    with pytest.raises(ValueError, match='report_hours_below must be a list of temperatures'):
        _add_accis(tmp_path, monkeypatch, report_hours_below='18')
    assert not list(tmp_path.glob('TestModel[[]*.idf'))


@needs_idd
@pytest.mark.parametrize('output_type', ['standard', 'simplified'])
def test_add_accis_adds_the_hours_below(tmp_path, monkeypatch, output_type):
    from accim.sim.accis import load_idf

    outputs = _add_accis(tmp_path, monkeypatch, comfort_standard=[1], category=[1], output_type=output_type,
                         output_frequencies=['hourly', 'daily'], report_hours_below=[18, 17.5])
    [idf] = [load_idf(path) for path in outputs.values()]
    programs = _programs(idf)
    ems_outputs = {o.Name: o for o in idf.idfobjects['EnergyManagementSystem:OutputVariable']}
    requested = {(o.Variable_Name, o.Reporting_Frequency) for o in idf.idfobjects['Output:Variable']}
    declared = {name for names in _global_variables(idf) for name in names}
    for zone in ZONES:
        assert programs[f'CountHoursBelow_{zone}'] == sl.hours_below_lines(zone, [18, 17.5])
        run = programs[f'RunACCIS_{zone}']
        assert run[run.index(f'run CountHoursNoApp_{zone}') + 1] == f'run CountHoursBelow_{zone}'
        for name in (f'HoursBelow_18_{zone}', f'HoursBelow_17p5_{zone}'):
            assert name in declared
            output = ems_outputs[name]
            assert (output.EMS_Variable_Name, output.Type_of_Data_in_Variable, output.Update_Frequency,
                    output.Units) == (name, 'Summed', 'ZoneTimestep', 'H')
            assert {(name, 'Hourly'), (name, 'Daily')} <= requested
    # Without setpoints of the temperature too (the counters only need the occupants and the operative temperature)
    outputs = _add_accis(tmp_path / 'pmv', monkeypatch, setpoint_type='pmv', report_hours_below=[20])
    [idf] = [load_idf(path) for path in outputs.values()]
    assert 'set HoursBelow_20_Block1_Zone1 = 1*ZoneTimeStep' in _programs(idf)['CountHoursBelow_Block1_Zone1']


@needs_idd
def test_modify_accis_adds_and_keeps_the_minimum_and_maximum(tmp_path):
    from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis

    def model():
        shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
        idf = load_idf(tmp_path / 'model.idf')
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            add_accis_to_idf(idf, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                             output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                             setpoint_type='temperature', verbose=False)
        return idf

    idf = model()
    modify_accis(idf, heating_setpoint_minimum=20)
    assert sl.zone_limits(idf) == {zone: {'AHSTmin': 20, 'ACSTmax': None} for zone in ZONES}
    assert _programs(idf)['ApplySetpointLimits_Block1_Zone1'] == sl.limit_program_lines(True, False)
    # The arguments that are None keep their values
    modify_accis(idf, cooling_setpoint_maximum=26.5, zone_arguments={'Block1:Zone2': {'heating_setpoint_minimum': 18}})
    modify_accis(idf, setpoint_tolerance=0.2)
    assert sl.zone_limits(idf) == {'Block1_Zone1': {'AHSTmin': 20, 'ACSTmax': 26.5},
                                   'Block1_Zone2': {'AHSTmin': 18, 'ACSTmax': 26.5}}
    programs = _programs(idf)
    for zone in ZONES:
        assert programs[f'ApplySetpointLimits_{zone}'] == sl.limit_program_lines(True, True)
        for prefix in ('ApplySetpointLimits', 'ApplyLimitsVST'):
            assert programs[f'RunACCIS_{zone}'].count(f'run {prefix}_{zone}') == 1
    assert _global_variables(idf).count(['AHSTmin', 'ACSTmax']) == 1
    with pytest.raises(ValueError, match=r"heating_setpoint_minimum \(27\) must be lower than cooling_setpoint_maximum "
                                         r"\(26.5\)"):
        modify_accis(idf, heating_setpoint_minimum=27)
    # The limits that the zones keep, with the tolerance of the setpoints of each call (finding A19 of the self-audit
    # of 2026-11-11): the thermostats on the minimum (20 + 4) and the maximum (26.5 - 4) would cross
    with pytest.raises(ValueError, match=r"cooling_setpoint_maximum \(26.5\) must be at least twice the tolerance of "
                                         r"the setpoints \(4 K\) above heating_setpoint_minimum \(20\) \(zone "
                                         r"'Block1_Zone1'\)"):
        modify_accis(idf, setpoint_tolerance=4)
    assert sl.zone_limits(idf)['Block1_Zone1'] == {'AHSTmin': 20, 'ACSTmax': 26.5}
    # The parametric module sets them in all the zones, as modify_accis does (it needs besos)
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis

    other = model()
    param_accis.modify_AHSTmin(other, 20)
    param_accis.modify_ACSTmax(other, 26.5)
    reference = model()
    modify_accis(reference, heating_setpoint_minimum=20, cooling_setpoint_maximum=26.5, ventilation_control=0)
    assert sl.zone_limits(other) == sl.zone_limits(reference)
    programs, reference_programs = _programs(other), _programs(reference)
    for zone in ZONES:
        for name in (f'ApplySetpointLimits_{zone}', f'ApplyLimitsVST_{zone}', f'RunACCIS_{zone}'):
            assert programs[name] == reference_programs[name]
    assert _global_variables(other) == _global_variables(reference)
    with pytest.raises(ValueError, match=r"heating_setpoint_minimum \(27\) must be lower than "
                                         r"cooling_setpoint_maximum"):
        param_accis.modify_AHSTmin(other, 27)
    # With the tolerance of the setpoints of the zones (0.25 K in the models of add_accis_to_idf)
    with pytest.raises(ValueError, match=r'must be at least twice the tolerance of the setpoints \(0.25 K\)'):
        param_accis.modify_ACSTmax(other, 20.4)


def _accis_model(folder, script_type='vrf_mm'):
    """The sample model with the ACCIS of this version (INT EN16798, category 3, comfort mode 3, by default)."""
    from accim.sim.accis import add_accis_to_idf, load_idf

    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    idf = load_idf(folder / 'model.idf')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type=script_type, supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    return idf


@needs_idd
def test_the_program_of_the_ventilation_setpoint_is_of_mixed_mode_with_limits(tmp_path):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.inputs import input_programs
    from accim.sim.ems.programs import set_program_lines

    # Full air-conditioning has no ventilation setpoint
    idf = _accis_model(tmp_path, 'vrf_ac')
    modify_accis(idf, cooling_setpoint_maximum=26)
    assert sl.has_setpoint_limits(idf)
    assert not [name for name in _programs(idf) if name.startswith(sl.VENTILATION_PROGRAM_PREFIX)]
    idf = _accis_model(tmp_path)
    modify_accis(idf)
    before = _programs(idf)
    modify_accis(idf, cooling_setpoint_maximum=26)
    with_limits = _programs(idf)
    for zone in ZONES:
        run = with_limits[f'RunACCIS_{zone}']
        assert run[run.index('run SetVST') + 1] == f'run ApplyLimitsVST_{zone}'
    # Written again, they are the same; without the inputs, the model is as it was
    sl.set_setpoint_limits_code(idf)
    assert _programs(idf) == with_limits
    for program in input_programs(idf).values():
        set_program_lines(program, [line for line in _programs(idf)[program.Name] if 'ACSTmax' not in line])
    sl.set_setpoint_limits_code(idf)
    assert _programs(idf) == before


@needs_idd
def test_the_program_of_the_ventilation_setpoint_is_of_the_zones_with_the_limiter_of_the_drift_too(tmp_path):
    # Since 2027-01-01. With the window, the comfort temperature was at or below the heating setpoint in 13,536 of the
    # 18,720 occupied timesteps of a year in Seville, and with the rate and a band of 4 K (MEX Oropeza DryTropic, 90 %),
    # above the cooling one in 360
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis
    from accim.sim.accis import modify_accis

    def with_the_program(idf):
        programs = _programs(idf)
        names = {name for name in programs if name.startswith(sl.VENTILATION_PROGRAM_PREFIX)}
        for zone in ZONES:
            run = programs[f'RunACCIS_{zone}']
            name = f'{sl.VENTILATION_PROGRAM_PREFIX}{zone}'
            assert run.count(f'run {name}') == (name in names)
            if name in names:
                assert run[run.index('run SetVST') + 1] == f'run {name}'
                assert programs[name] == sl.ventilation_program_lines()
        return sorted(name[len(sl.VENTILATION_PROGRAM_PREFIX):] for name in names)

    def change(function, *values, **arguments):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            function(idf, *values, **arguments)
        return with_the_program(idf)

    idf = _accis_model(tmp_path)
    assert change(modify_accis, zone_arguments={'Block1:Zone2': {'drift_mode': 'window'}}) == ['Block1_Zone2']
    assert not sl.has_setpoint_limits(idf)
    assert change(modify_accis, drift_mode='rate') == ZONES
    # A study with and without the limiter: without it, the zones are as those that never had it
    assert change(param_accis.modify_DriftMode, 0) == [] and change(param_accis.modify_DriftMode, 'window') == ZONES
    for function, value, limiter in ((param_accis.modify_ACSTmax, 26, True), (param_accis.modify_DriftMode, 0, False)):
        assert change(function, value) == ZONES
        assert _programs(idf)[f'ApplySetpointLimits_{ZONES[0]}'] == sl.limit_program_lines(False, True, limiter)
    # Full air-conditioning has no ventilation setpoint
    (tmp_path / 'ac').mkdir()
    idf = _accis_model(tmp_path / 'ac', 'vrf_ac')
    assert change(modify_accis, drift_mode='window') == []


@needs_idd
def test_the_names_of_the_development_of_accim_1_2_0_in_the_models(tmp_path, monkeypatch):
    # Task H1: the old names in AddAccis, modify_accis and zone_arguments give the models of the new ones
    from accim.sim.accis import AddAccis, modify_accis

    new = _add_accis(tmp_path / 'new', monkeypatch, heating_setpoint_minimum=20, cooling_setpoint_maximum=26,
                     zone_arguments={'Block1:Zone2': {'heating_setpoint_minimum': 21}})
    (tmp_path / 'old').mkdir()
    shutil.copy(SAMPLE_IDF, tmp_path / 'old' / 'TestModel.idf')
    monkeypatch.chdir(tmp_path / 'old')
    with pytest.warns(DeprecationWarning) as caught:
        AddAccis(script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', comfort_standard=[1, 2], category=[1, 80], comfort_mode=[3],
                 hvac_mode=[2], ventilation_control=[0], confirm=True, verbose=False, heating_setpoint_floor=20,
                 cooling_setpoint_ceiling=26, zone_arguments={'Block1:Zone2': {'heating_setpoint_floor': 21}})
    messages = [str(warning.message) for warning in caught if warning.category is DeprecationWarning]
    assert any('of AddAccis() are deprecated since accim 1.2.0' in message for message in messages)
    assert any("The argument 'heating_setpoint_floor' of zone_arguments is deprecated since accim 1.2.0" in message
               for message in messages)
    old = {path.name: path for path in (tmp_path / 'old').glob('TestModel[[]*.idf')}
    assert sorted(old) == sorted(new) and all(old[name].read_bytes() == new[name].read_bytes() for name in new)
    idf = _accis_model(tmp_path)
    with pytest.warns(DeprecationWarning, match='modify_accis'):
        modify_accis(idf, heating_setpoint_floor=19, cooling_setpoint_ceiling=27)
    assert sl.zone_limits(idf) == {zone: {'AHSTmin': 19, 'ACSTmax': 27} for zone in ZONES}
    with pytest.raises(ValueError, match="have 'heating_setpoint_floor' and 'heating_setpoint_minimum', two names of "
                                         "the same argument"):
        modify_accis(idf, zone_arguments={'Block1:Zone1': {'heating_setpoint_floor': 18,
                                                           'heating_setpoint_minimum': 18}})


@needs_idd
def test_the_program_of_the_limits_runs_after_the_setpoints_without_the_tolerance(tmp_path):
    from accim.sim.ems.programs import set_program_lines

    idf = _accis_model(tmp_path)
    sl.set_setpoint_limits_code(idf)
    assert not sl.has_setpoint_limits(idf)
    from accim.sim.accis import modify_accis

    modify_accis(idf, heating_setpoint_minimum=20, cooling_setpoint_maximum=26)
    for zone in ZONES:
        run = _programs(idf)[f'RunACCIS_{zone}']
        assert run[run.index('run SetASTnoTol') + 1] == f'run ApplySetpointLimits_{zone}'
        # The models of accim 1.2.0 before its finding B5-1 ran it right after SetAST: it is moved
        old = [line for line in run if line != f'run ApplySetpointLimits_{zone}']
        old.insert(old.index('run SetAST') + 1, f'run ApplySetpointLimits_{zone}')
        set_program_lines(idf.getobject('EnergyManagementSystem:Program', f'RunACCIS_{zone}'), old)
    sl.set_setpoint_limits_code(idf)
    for zone in ZONES:
        run = _programs(idf)[f'RunACCIS_{zone}']
        assert run.count(f'run ApplySetpointLimits_{zone}') == 1
        assert run[run.index('run SetASTnoTol') + 1] == f'run ApplySetpointLimits_{zone}'


#: The tolerance of the setpoints of the models of these tests (the default of modify_accis and compute_setpoints)
TOLERANCE = 0.1


def _expected_crossings(setpoints, minimum=None, maximum=None, last_day=None):
    """The crossings of a minimum and a maximum with the setpoints of compute_setpoints by timestep, calculated here by
    day: (number of days, first day 'dd/mm', extreme setpoint) of the minimum and of the maximum (None without them).
    The thermostats get the minimum plus the tolerance and the maximum minus it (finding A19 of the self-audit of
    2026-11-11), so those are the values compared with the setpoints of the comfort model."""
    days = (setpoints['datetime'] - pd.Timedelta(minutes=60 // STEPS)).dt.normalize()
    if last_day is not None:
        inside = days <= days.iloc[0].replace(month=last_day[0], day=last_day[1])
        setpoints, days = setpoints[inside], days[inside]
    daily = setpoints.groupby(days.to_numpy())
    result = []
    for limit, column, sign in ((minimum, 'ACST', -1), (maximum, 'AHST', 1)):
        if limit is None:
            result.append(None)
            continue
        # The lowest cooling setpoint of each day at or below the minimum plus the tolerance, the highest heating
        # setpoint at or above the maximum minus it
        limit = limit + TOLERANCE if sign < 0 else limit + -TOLERANCE
        extremes = daily[column].min() if sign < 0 else daily[column].max()
        crossed = extremes <= limit if sign < 0 else extremes >= limit
        if not crossed.any():
            result.append(None)
            continue
        crossed_days = crossed.index[crossed.to_numpy()]
        extreme = extremes.min() if sign < 0 else extremes.max()
        result.append((len(crossed_days), f'{crossed_days[0]:%d/%m}', extreme))
    return result


#: The end of the warnings: EnergyPlus stops ("Effective heating set-point higher than effective cooling set-point")
CROSSED = ('its heating setpoint is then at or above its cooling setpoint, and EnergyPlus stops with a heating '
           'setpoint above the cooling one.')


def _sizing_warning(zone, limit, thermostat, setpoint, minimum=True, when='sizes the HVAC systems',
                    where='on the design day '):
    """The warning of a minimum (or a maximum) that crosses the setpoints of the comfort model in the zone sizing."""
    text = ('its minimum heating setpoint ({}) is at or above the cooling setpoint' if minimum else
            'its maximum cooling setpoint ({}) is at or below the heating setpoint')
    return (f'In the zone {zone}, when EnergyPlus {when}, '
            + text.format(f'{limit} °C, {thermostat} °C in its thermostat with the tolerance')
            + f' of its comfort model ({setpoint} °C) {where}')


def _warm_up_warning(zone, limit, thermostat, setpoint):
    """The warning of a minimum that crosses the cooling setpoint of the comfort model in the warm-up days."""
    return _sizing_warning(zone, limit, thermostat, setpoint, when='simulates the run period of the model',
                           where=f'in its warm-up days, whose mean outdoor temperature is 0 °C for the EMS: {CROSSED}')


def _crossing_warning(zone, minimum, maximum, crossings):
    parts = []
    for limit, thermostat, crossing, text in (
            (minimum, None if minimum is None else minimum + TOLERANCE, crossings[0],
             'its minimum heating setpoint ({} °C, {} °C in its thermostat with the tolerance) is at or above the '
             'cooling setpoint of its comfort model (as low as {} °C)'),
            (maximum, None if maximum is None else maximum - TOLERANCE, crossings[1],
             'its maximum cooling setpoint ({} °C, {} °C in its thermostat with the tolerance) is at or below the '
             'heating setpoint of its comfort model (as high as {} °C)')):
        if crossing is not None:
            days, first, extreme = crossing
            plural = '' if days == 1 else 's'
            parts.append(f'{text.format(sl._number(limit), sl._number(round(thermostat, 10)), sl._number(extreme))} '
                         f'on {days} day{plural}, the first {first}')
    return f'In the zone {zone}, with the weather file {EPW.name}, {"; and ".join(parts)}: {CROSSED}'


def _caught_crossings(caught):
    return [str(warning.message) for warning in caught if str(warning.message).startswith('In the zone ')]


@needs_idd
def test_no_warning_without_crossed_setpoints_and_that_of_the_sizing_without_the_weather_file(tmp_path):
    # Decision 19 of the review of 1.2.0 (task S1): the minimum and the maximum are compared with the setpoints of the
    # comfort model of each zone with the weather file, not with ACSTaul/AHSTall (applicability limits of the outdoor
    # metric). INT EN16798, category I, comfort mode 3 in Seville: cooling setpoints of 24 to 30.6 degC, heating
    # setpoints of 19.2 to 25.8 degC
    from accim.sim.accis import modify_accis

    idf = _accis_model(tmp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, comfort_standard=1, category=1, comfort_mode=3, heating_setpoint_minimum=20,
                     cooling_setpoint_maximum=26, epw=str(EPW))
    assert _caught_crossings(caught) == []
    assert sl.warn_crossed_setpoint_limits(idf, EPW) == []
    assert sl.warn_crossed_setpoint_limits(idf) == []
    # The limits that cross, without the weather file: EnergyPlus sizes the VRF systems with the mean outdoor
    # temperature of the design days of the model, whatever the climate is. The cooling setpoint of the comfort model is
    # its lowest one (24 degC) on that of winter, and its heating setpoint is 25.41 degC on that of July
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, heating_setpoint_minimum=24.5, cooling_setpoint_maximum=25.5)
    messages = sorted(_caught_crossings(caught))
    assert len(messages) == 2 and all(
        message.startswith(_sizing_warning(zone, 24.5, 24.6, 23.9999)) and message.endswith(f': {CROSSED}')
        and 'its maximum cooling setpoint (25.5 °C, 25.4 °C in its thermostat with the tolerance) is at or below the '
            'heating setpoint of its comfort model (25.4092 °C) on the design day ' in message
        for zone, message in zip(ZONES, messages))
    # In a model without the zone sizing calculations, the minimum crosses in the warm-up days of the run period, and
    # without the run period, nowhere
    [control] = idf.idfobjects['SimulationControl']
    control.Do_Zone_Sizing_Calculation = 'No'
    with warnings.catch_warnings(record=True):
        warnings.simplefilter('always')
        assert sorted(sl.warn_crossed_setpoint_limits(idf)) == [
            _warm_up_warning(zone, 24.5, 24.6, 23.9999) for zone in ZONES]
    control.Run_Simulation_for_Weather_File_Run_Periods = 'No'
    assert sl.warn_crossed_setpoint_limits(idf) == []
    control.Run_Simulation_for_Weather_File_Run_Periods = 'Yes'
    # The comparison does not change the model
    before = idf.idfstr()
    with warnings.catch_warnings(record=True):
        warnings.simplefilter('always')
        assert len(sl.warn_crossed_setpoint_limits(idf, EPW)) == 2
    assert idf.idfstr() == before


@needs_idd
def test_a_warning_if_the_minimum_or_maximum_crosses_the_setpoints_of_the_comfort_model(tmp_path):
    from accim.sim.accis import modify_accis

    setpoints = compute_setpoints(EPW, 1, 1, 3, frequency='timestep')
    crossings = _expected_crossings(setpoints, 24.5, 25.5)
    # In winter the cooling setpoints are below 24.5 degC, and in summer the heating setpoints above 25.5 degC
    assert crossings[0][1] == '01/01' and crossings[0][0] > 30 and crossings[1][0] > 0
    idf = _accis_model(tmp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, comfort_standard=1, category=1, comfort_mode=3, heating_setpoint_minimum=24.5,
                     cooling_setpoint_maximum=25.5, epw=str(EPW))
    # One warning for each zone, with both crossings
    assert sorted(_caught_crossings(caught)) == [_crossing_warning(zone, 24.5, 25.5, crossings) for zone in ZONES]
    # The minimum only, of one zone (the minimum of 24 degC is at the lowest cooling setpoint, 23.9999 degC)
    (tmp_path / 'other').mkdir()
    other = _accis_model(tmp_path / 'other')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(other, comfort_standard=1, category=1, comfort_mode=3, epw=str(EPW),
                     zone_arguments={'Block1:Zone2': {'heating_setpoint_minimum': 24}})
    assert _caught_crossings(caught) == [
        _crossing_warning('Block1_Zone2', 24, None, _expected_crossings(setpoints, minimum=24))]
    # The days of the run period of the model, from 1 June to 31 August: the minimum of 24 degC crosses only in its
    # first timestep, in which the EMS reads running means of 0, as in EnergyPlus (the setpoints out of the limits)
    run_period = other.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 6, 1
    run_period.End_Month, run_period.End_Day_of_Month = 8, 31
    modify_accis(other, cooling_setpoint_maximum=25.5)
    summer = compute_setpoints(EPW, 1, 1, 3, frequency='timestep', start_date='01/06')
    assert _expected_crossings(summer, minimum=24, last_day=(8, 31))[0][:2] == (1, '01/06')
    with warnings.catch_warnings(record=True):
        warnings.simplefilter('always')
        messages = sl.warn_crossed_setpoint_limits(other, EPW)
    assert messages == [
        _crossing_warning('Block1_Zone2', 24, 25.5, _expected_crossings(summer, 24, 25.5, last_day=(8, 31))),
        _crossing_warning('Block1_Zone1', None, 25.5, _expected_crossings(summer, maximum=25.5, last_day=(8, 31)))]


@needs_idd
def test_the_first_of_the_repeated_days_of_the_sizing_has_the_temperature_of_its_first_timestep(tmp_path):
    # EnergyPlus repeats each design day until the building converges, and on the first of those days the EMS does not
    # know its mean yet: it takes the outdoor temperature of its first timestep (accim.sim.ems.design_day_mean). Until
    # 2027-01-01 the warning looked only at the mean
    from accim.sim.accis import modify_accis

    idf = _accis_model(tmp_path, 'vrf_ac')
    assert [(month, round(mean, 4)) for _, month, _, mean in sl._design_days(idf)] == [
        (7, 28.8156), (8, 28.6692), (9, 25.891), (1, -4)]
    # Measured in EnergyPlus 25.1: it interpolates the temperatures of the hours, so they depend on the timestep. The
    # design day of winter has the same temperature all day, which is its mean
    for timesteps, temperatures in ((1, [22.8, 22.688, 20.116]), (4, [23.5875, 23.471, 20.872]),
                                    (6, [23.675, 23.558, 20.956]), (12, [23.7625, 23.645, 21.04])):
        found = sl._design_days(idf, timesteps)
        assert [mean for _, _, _, mean in found] == pytest.approx(temperatures, abs=1e-9)
        assert all(name.endswith('(the first of the days in which it is repeated, with the temperature of its first '
                                 'timestep)') for name, _, _, _ in found)
    # MEX Oropeza DryTropic (18), 80 %, comfort mode 3: on that of September, the cooling setpoint is 20.0199 degC on
    # the first day, below that of a thermostat on a minimum of 20 degC with a tolerance of 0.5 K, and above it with its
    # mean. EnergyPlus 25.1 stops there
    def warned(**arguments):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            modify_accis(idf, comfort_standard=18, setpoint_tolerance=0.5, heating_setpoint_minimum=20, **arguments)
        return sorted(_caught_crossings(caught))

    messages = warned(category=80, comfort_mode=3)
    assert len(messages) == 2 and all(
        message.startswith(_sizing_warning(zone, 20, 20.5, 20.0199))
        and message.endswith(f' Sep (the first of the days in which it is repeated, with the temperature of its first '
                             f'timestep): {CROSSED}') for zone, message in zip(ZONES, messages))
    # 90 %, comfort mode 2: it is 19.68 degC with the temperature of the first hour of August (22.688 degC), but 20.52
    # degC with that of the first of its 6 timesteps (23.558 degC): EnergyPlus simulates it, and there is no warning
    assert warned(category=90, comfort_mode=2) == []


@needs_idd
def test_the_run_periods_over_the_new_year_are_looked_at_whole(tmp_path):
    # Until 2027-01-01 they were looked at to the end of their first year
    from accim.sim.accis import modify_accis

    idf = _accis_model(tmp_path)
    [run_period] = idf.idfobjects['RunPeriod']

    def days(begin, end, begin_year='', end_year=''):
        run_period.Begin_Month, run_period.Begin_Day_of_Month = begin
        run_period.End_Month, run_period.End_Day_of_Month = end
        run_period.Begin_Year, run_period.End_Year = begin_year, end_year
        return sl._run_period(idf)

    assert days((1, 1), (12, 31)) == ('01/01', 365) and days((12, 30), (1, 2)) == ('30/12', 4)
    # With years: those of EnergyPlus 25.1, which has no 29 February with a weather file without it
    assert days((12, 30), (1, 2), 2002) == days((12, 30), (1, 2), 2002, 2003) == ('30/12', 4)
    assert days((1, 1), (12, 31), 2002, 2004) == ('01/01', 3 * 365) and days((2, 27), (3, 2), 2004) == ('27/02', 4)
    # From 1 October to 30 June in Seville: the heating setpoint of INT EN16798, category I, is above 24.4 degC in June
    # only (22.85 degC at most until the end of the first year)
    assert days((10, 1), (6, 30)) == ('01/10', 273)
    setpoints = compute_setpoints(EPW, 1, 1, 3, frequency='timestep', start_date='01/10', number_of_days=273)
    crossings = _expected_crossings(setpoints, maximum=24.5)
    assert crossings[0] is None and crossings[1][1].endswith('/06') and crossings[1][2] > 24.4
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, comfort_standard=1, category=1, comfort_mode=3, cooling_setpoint_maximum=24.5, epw=str(EPW))
    assert sorted(_caught_crossings(caught)) == [_crossing_warning(zone, None, 24.5, crossings) for zone in ZONES]


@needs_idd
def test_the_design_days_that_the_model_simulates_have_another_mean(tmp_path):
    # Measured in EnergyPlus 25.1: on the design days that it simulates (Run Simulation for Sizing Periods, Yes in the
    # models of OpenStudio), the running means of the EMS are the middle of the maximum and minimum temperatures (ASHRAE
    # 55) and 0.8 of it (CEN 15251), not the mean of the sizing calculations. Until 2027-01-01 the warning did not look
    # at them
    from accim.sim.accis import modify_accis
    from accim.sim.energyplus_api.idf import read_ems

    idf = _accis_model(tmp_path, 'vrf_ac')
    assert [(month, round(mean, 4)) for _, month, _, mean in sl._design_days(idf, simulated=True)] == [
        (7, 29.45), (8, 29.3), (9, 26.5), (1, -4)]
    [control] = idf.idfobjects['SimulationControl']

    def warned(simulated, **arguments):
        control.Run_Simulation_for_Sizing_Periods = simulated
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            modify_accis(idf, **arguments)
        return sorted(_caught_crossings(caught))

    # INT ASHRAE55, 80 %: the heating setpoint is 23.3329 degC at most in the sizing and 23.5296 degC on the design day
    # of July that the model simulates, and the thermostat on the maximum of 23.5 degC has 23.4 degC
    arguments = dict(comfort_standard=2, category=80, comfort_mode=3, cooling_setpoint_maximum=23.5)
    assert warned('No', **arguments) == []
    messages = warned('Yes', **arguments)
    assert len(messages) == 2 and all(
        message.startswith(_sizing_warning(zone, 23.5, 23.4, 23.5296, minimum=False,
                                           when='simulates the design days of the model'))
        and message.endswith(f' Jul: {CROSSED}') for zone, message in zip(ZONES, messages))
    # (Yes is the default of EnergyPlus)
    assert warned('', **arguments) == messages
    # INT EN16798, category II, which reads the running mean of CEN 15251: the heating setpoint is that of 23.56 degC in
    # July, and the cooling one is that of 0 degC in the warm-up days
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(idf, comfort_standard=1, category=2)
    ems = read_ems(idf)
    [(_, cooling, heating)] = sl._sizing_setpoints(
        ZONES[0], ems.programs, [sensor[0] for sensor in ems.sensors], [('July', 7, 21, 29.45)], environment=True)
    assert heating == pytest.approx(23.56 * 0.33 + 18.8 - 4 + 0.1, abs=2e-4)
    assert cooling == pytest.approx(10 * 0.33 + 18.8 + 3 - 0.1, abs=2e-4)


@needs_idd
def test_the_warm_up_days_of_the_run_period_have_a_mean_of_zero(tmp_path):
    # EnergyPlus 25.1 gives the EMS running means of 0 degC in the warm-up days of the run period, in July too, and it
    # stops in them with a minimum above the lowest cooling setpoint of the comfort model. Until 2027-01-01 the warning
    # did not look at them: here the winter design day is at 25 degC, so the sizing calculations do not cross
    from accim.sim.accis import modify_accis

    idf = _accis_model(tmp_path)
    for design_day in idf.idfobjects['SizingPeriod:DesignDay']:
        if int(design_day.Month) == 1:
            design_day.Maximum_DryBulb_Temperature = 25
    [run_period] = idf.idfobjects['RunPeriod']
    run_period.Begin_Month, run_period.End_Month, run_period.End_Day_of_Month = 7, 7, 3

    def warned(**arguments):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            modify_accis(idf, **arguments)
        return sorted(_caught_crossings(caught))

    messages = [_warm_up_warning(zone, 24.5, 24.6, 23.9999) for zone in ZONES]
    assert warned(comfort_standard=1, category=1, comfort_mode=3, heating_setpoint_minimum=24.5) == messages
    # With the weather file, the first timestep of the run period has those setpoints too
    assert all(f'with the weather file {EPW.name}' in message for message in warned(epw=str(EPW)))
    # Out of the applicability limits, those of the Spanish building code (comfort mode 1) change with the hour: 25 degC
    # from 15 to 23 h, which the weather file does not show, since the running mean is above 0 degC by then
    assert warned(category=2, comfort_mode=1, heating_setpoint_minimum=25, epw=str(EPW)) == [
        _warm_up_warning(zone, 25, 25.1, 24.8999) for zone in ZONES]
    # The thermostats of a zone in natural ventilation have no setpoints out of the design days
    assert warned(zone_arguments={'Block1:Zone2': {'hvac_mode': 1, 'ventilation_control': 0}}) == [
        _warm_up_warning('Block1_Zone1', 25, 25.1, 24.8999)]
    [message] = warned(category=1, comfort_mode=3, heating_setpoint_minimum=24.5, epw=str(EPW))
    assert 'Block1_Zone1' in message and f'with the weather file {EPW.name}' in message


@needs_idd
def test_the_warning_compares_the_setpoints_of_the_thermostats_on_the_limits(tmp_path):
    # Finding A19 of the self-audit of 2026-11-11 (decided on 2026-11-12): the thermostat on the minimum has the minimum
    # plus the tolerance, so a minimum of 23.95 degC, below the lowest cooling setpoint of the comfort model (23.9999
    # degC), crosses it with the tolerance of 0.1 K (24.05 degC)
    from accim.sim.accis import modify_accis

    idf = _accis_model(tmp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, comfort_standard=1, category=1, comfort_mode=3, heating_setpoint_minimum=23.95,
                     epw=str(EPW))
    messages = _caught_crossings(caught)
    setpoints = compute_setpoints(EPW, 1, 1, 3, frequency='timestep')
    assert setpoints['ACST'].min() == pytest.approx(23.9999, abs=1e-9)
    assert sorted(messages) == [_crossing_warning(zone, 23.95, None, _expected_crossings(setpoints, minimum=23.95))
                                for zone in ZONES]
    assert all('(23.95 °C, 24.05 °C in its thermostat with the tolerance)' in message for message in messages)
    # Without the tolerance, the thermostat gets the minimum itself, which is below the cooling setpoints of the
    # comfort model (24.0999 degC at least): no warning, and the message of a crossing names the limit only
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, setpoint_tolerance=0, epw=str(EPW))
    assert _caught_crossings(caught) == []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, setpoint_tolerance=0, heating_setpoint_minimum=24.5, epw=str(EPW))
    messages = _caught_crossings(caught)
    assert len(messages) == 2 and all('its minimum heating setpoint (24.5 °C) is at or above' in m for m in messages)


@needs_idd
def test_the_zones_that_compute_setpoints_does_not_cover_are_left_out(tmp_path, caplog):
    import logging

    from accim.sim.accis import modify_accis
    from accim.sim.ems.hook_setpoints import set_hook_setpoints_code

    idf = _accis_model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(idf, comfort_standard=1, category=1, comfort_mode=3, heating_setpoint_minimum=24.5,
                     zone_arguments={'Block1:Zone2': {'drift_mode': 'rate'}})
    set_hook_setpoints_code(idf, ['Block1_Zone1'])
    caplog.set_level(logging.DEBUG, logger=sl.__name__)
    assert sl.warn_crossed_setpoint_limits(idf, EPW) == []
    messages = sorted(record.getMessage() for record in caplog.records if record.name == sl.__name__)
    assert len(messages) == 2
    assert 'zone Block1_Zone1' in messages[0] and 'a hook of the API backend gives its setpoints' in messages[0]
    assert 'zone Block1_Zone2' in messages[1] and 'the limiter of the drift' in messages[1]
    # A model without a RunPeriod
    caplog.clear()
    for run_period in list(idf.idfobjects['RunPeriod']):
        idf.removeidfobject(run_period)
    assert sl.warn_crossed_setpoint_limits(idf, EPW) == []
    assert [record.getMessage() for record in caplog.records if record.name == sl.__name__][0] == (
        'The minimum and maximum of the setpoints are not compared with the setpoints of the comfort models: the model '
        'has no RunPeriod or no Timestep object.')


@needs_idd
def test_add_accis_warns_of_the_crossed_setpoints_with_the_weather_file(tmp_path, monkeypatch):
    from accim.sim.accis import AddAccis

    def add_accis(folder, **arguments):
        folder.mkdir()
        shutil.copy(SAMPLE_IDF, folder / 'TestModel.idf')
        monkeypatch.chdir(folder)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            AddAccis(script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                     output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                     energyplus_version='auto', setpoint_type='temperature', comfort_standard=[1], category=[1],
                     comfort_mode=[3], hvac_mode=[2], ventilation_control=[0], confirm=True, verbose=False,
                     heating_setpoint_minimum=24.5, cooling_setpoint_maximum=25.5, **arguments)
        return _caught_crossings(caught), {path.name: path.read_bytes() for path in folder.glob('TestModel[[]*.idf')}

    warned, outputs = add_accis(tmp_path / 'epw', epw=str(EPW))
    crossings = _expected_crossings(compute_setpoints(EPW, 1, 1, 3, frequency='timestep'), 24.5, 25.5)
    assert sorted(warned) == [_crossing_warning(zone, 24.5, 25.5, crossings) for zone in ZONES]
    # Without the weather file, the warning of the minimum, which crosses when EnergyPlus sizes the HVAC systems, and
    # the same output IDFs
    warned, same = add_accis(tmp_path / 'no_epw')
    assert len(outputs) == 1 and same == outputs and len(warned) == 2
    assert all(message.startswith(_sizing_warning(zone, 24.5, 24.6, 23.9999))
               for zone, message in zip(ZONES, sorted(warned)))


@needs_idd
@pytest.mark.skipif(LEGACY_IDF is None, reason='needs the output IDF of accim 0.x of the repository')
def test_the_models_of_earlier_versions_have_no_minimum_nor_maximum(tmp_path):
    from accim.sim.accis import load_idf, modify_accis

    shutil.copy(LEGACY_IDF, tmp_path / 'legacy.idf')
    building = load_idf(tmp_path / 'legacy.idf')
    with pytest.raises(ValueError, match='whose setpoints have neither minimum nor maximum'):
        modify_accis(building, heating_setpoint_minimum=20)
    modify_accis(building, comfort_standard=99, comfort_mode=3)
    assert not sl.has_setpoint_limits(building)
    # The parametric module (it needs besos)
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis

    with pytest.raises(ValueError, match='whose setpoints have neither minimum\\s+nor maximum'):
        param_accis.modify_ACSTmax(building, 26)


# EnergyPlus ---------------------------------------------------------------------------------------------------------

def _energyplus_with_api():
    folder = find_energyplus('25.1', required=False)
    ready = folder is not None and (folder / 'pyenergyplus').is_dir() and SAMPLE_IDF.exists() and EPW.exists()
    return folder if ready else None


needs_energyplus = pytest.mark.skipif(
    _energyplus_with_api() is None,
    reason='needs EnergyPlus 25.1 (with its Python API) and the sample files of the repository')
THRESHOLDS = [26, 25, 24.5]


def _output_idf(folder, monkeypatch, begin, end, frequency, **arguments):
    """An output IDF of AddAccis of the sample model (INT EN16798, category II, full air-conditioning), whose input
    IDF has the run period given, with the operative temperature and the occupants of the zones as outputs."""
    from accim.sim.accis import AddAccis, load_idf

    folder.mkdir(parents=True)
    shutil.copy(SAMPLE_IDF, folder / 'TestModel.idf')
    model = load_idf(folder / 'TestModel.idf')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = begin
    run_period.End_Month, run_period.End_Day_of_Month = end
    model.save()
    monkeypatch.chdir(folder)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        AddAccis(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=[frequency], keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', comfort_standard=[1], category=[2], comfort_mode=[3], confirm=True,
                 verbose=False, **arguments)
    [path] = folder.glob('TestModel[[]*.idf')
    idf = load_idf(path)
    for variable in ('Zone Operative Temperature', 'Zone People Occupant Count'):
        idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable,
                         Reporting_Frequency=frequency.capitalize())
    idf.saveas(str(folder / 'model.idf'))
    return folder / 'model.idf'


def _run_energyplus(model, folder):
    energyplus = _energyplus_with_api() / 'energyplus.exe'
    result = subprocess.run([str(energyplus), '-d', str(folder), '-p', 'run', '-s', 'C', '-r', '-x', '-w', str(EPW),
                             str(model)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]
    return pd.read_csv(folder / 'run.csv')


@needs_energyplus
@pytest.mark.parametrize('week, begin, end', [('winter', (1, 1), (1, 7)), ('summer', (7, 15), (7, 21))])
def test_the_minimum_maximum_and_hours_below_in_energyplus(tmp_path, monkeypatch, capsys, week, begin, end):
    from accim.utils.verification import verify_accim_simulation

    model = _output_idf(tmp_path / week, monkeypatch, begin, end, 'timestep', heating_setpoint_minimum=20,
                        cooling_setpoint_maximum=26, report_hours_below=THRESHOLDS)
    results = _run_energyplus(model, tmp_path / week / 'out')
    assert len(results) == 7 * 24 * STEPS

    # The setpoints are those of compute_setpoints (check 4), within the minimum and the maximum (check 5)
    mismatches = verify_accim_simulation(str(tmp_path / week / 'out' / 'run.eso'), str(model), epw=str(EPW))
    output = capsys.readouterr().out
    assert len(mismatches) == 0 or not mismatches['check'].str.match('Check[45]').any()
    for zone in ZONES:
        for check in ('Check5_AHSTmin', 'Check5_ACSTmax', 'Check5_AHSTmin_noTol', 'Check5_ACSTmax_noTol',
                      'Check4_AHST', 'Check4_ACST'):
            assert re.search(rf"'{zone}' {check} \(.*\): 0 mismatch\(es\) in 1008 timesteps", output), (zone, check)
        heating = results[f'EMS:Adaptive Heating Setpoint Temperature_{zone} [C](TimeStep)']
        cooling = results[f'EMS:Adaptive Cooling Setpoint Temperature_{zone} [C](TimeStep)']
        # The thermostats get the minimum plus the tolerance (0.1 K) and the maximum minus it (finding A19 of the
        # self-audit of 2026-11-11, decided on 2026-11-12)
        assert heating.min() >= 20.1 - 1e-9 and cooling.max() <= 25.9 + 1e-9
        heating_no_tolerance = results[f'EMS:Adaptive Heating Setpoint Temperature_No Tolerance_{zone} [C](TimeStep)']
        cooling_no_tolerance = results[f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [C](TimeStep)']
        assert heating_no_tolerance.min() >= 20 and cooling_no_tolerance.max() <= 26
        # The minimum in winter and the maximum in summer bound the setpoints: those without the tolerance are exactly
        # the minimum and the maximum (findings B5-1 and B5-2 of the review of 1.2.0), and those of the thermostats,
        # exactly the minimum plus the tolerance and the maximum minus it
        if week == 'winter':
            assert np.allclose(heating, 20.1, rtol=0, atol=1e-9) and (heating_no_tolerance == 20).all()
        else:
            on_maximum = np.isclose(cooling, 25.9, rtol=0, atol=1e-9)
            assert on_maximum.sum() > 0.9 * len(cooling)
            assert (on_maximum <= (cooling_no_tolerance == 26)).all()

        # The occupied hours below each temperature: the length of the timestep when the zone has occupants and its
        # operative temperature of the previous timestep (that which the EMS reads) is below the temperature
        key = zone.replace('_', ':').upper()
        temperature = results[f'{key}:Zone Operative Temperature [C](TimeStep)'].to_numpy()
        occupied = results[f'{key}:Zone People Occupant Count [](TimeStep)'].to_numpy() > 0
        previous = np.r_[np.nan, temperature[:-1]]
        totals = []
        for threshold in THRESHOLDS:
            found = results[f'EMS:{sl.hours_below_variable(threshold, zone)} [H](TimeStep)'].to_numpy()
            expected = np.where(occupied & (previous < threshold), 1 / STEPS, 0.0)
            np.testing.assert_allclose(found[1:], expected[1:], rtol=0, atol=1e-12)
            totals.append(found.sum())
        # Fewer hours below a lower temperature, and some hours below the highest one
        assert totals == sorted(totals, reverse=True) and totals[0] > 0


@needs_energyplus
def test_the_ems_and_api_backends_give_the_same_minimum_maximum_and_hours_below(tmp_path, monkeypatch):
    from accim.sim.energyplus_api import run_simulations

    # 10 days of January, the minimum of each zone and the maximum of zone 2, hourly (the maximum is above the heating
    # setpoint of the summer design day, 24.4 degC, with which EnergyPlus sizes the systems)
    model = _output_idf(tmp_path / 'model', monkeypatch, (1, 1), (1, 10), 'hourly', heating_setpoint_minimum=21,
                        zone_arguments={'Block1:Zone2': {'cooling_setpoint_maximum': 25}},
                        report_hours_below=THRESHOLDS)
    ems_results = _run_energyplus(model, tmp_path / 'ems')
    results = run_simulations([(model, EPW, {'output_directory': tmp_path / 'api', 'output_prefix': 'run'})],
                              processes=1)
    assert results[0].success, results[0].error
    api_results = pd.read_csv(tmp_path / 'api' / 'run.csv')
    assert len(ems_results) == 10 * 24
    assert any(column.startswith('EMS:HoursBelow_24p5_Block1_Zone2 [') for column in ems_results.columns)
    # The thermostats get the minimum plus the tolerance (0.1 K) and the maximum minus it (finding A19 of the
    # self-audit of 2026-11-11, decided on 2026-11-12)
    assert (ems_results['EMS:Adaptive Heating Setpoint Temperature_Block1_Zone1 [C](Hourly)'] >= 21.1 - 1e-9).all()
    # The maximum bounds the cooling setpoint: without the tolerance it is the maximum where it bounds it (findings
    # B5-1 and B5-2 of the review of 1.2.0), and in the thermostat, the maximum minus the tolerance
    cooling = ems_results['EMS:Adaptive Cooling Setpoint Temperature_Block1_Zone2 [C](Hourly)']
    cooling_no_tolerance = ems_results[
        'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_Block1_Zone2 [C](Hourly)']
    assert (cooling <= 24.9 + 1e-9).all() and np.isclose(cooling, 24.9, rtol=0, atol=1e-9).any()
    assert (cooling_no_tolerance <= 25).all() and (cooling_no_tolerance == 25).any()
    pd.testing.assert_frame_equal(api_results, ems_results, check_exact=True)
