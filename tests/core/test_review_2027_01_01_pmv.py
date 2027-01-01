"""The setpoints based on the PMV and their mixed mode in a whole model, without EnergyPlus: what the thermostats and
the windows get from the EMS of the model, run with the outputs of EnergyPlus that the tests give (``_accis_run.py``;
the model, in ``_eppy_idd.py``)."""
import pytest

from ._accis_run import AccisRun
from ._eppy_idd import new_model, sample_model

ONE, TWO = 'Block1_Zone1', 'Block1_Zone2'
ZONE_1, ZONE_2 = 'Block1:Zone1', 'Block1:Zone2'
SUMMER, WINTER = 200, 20  # days of the year


def _model(index, **arguments):
    from accim.sim.pmv_index import apply_pmv_index_setpoints

    return apply_pmv_index_setpoints(sample_model(), index, verbose=False, **arguments)


def _setpoints(run, zone):
    """The PMV setpoints, of heating and cooling, of the thermostat of a zone."""
    return tuple(run.actuated(f'PMV_{side}_SP_{zone}') for side in 'HC')


# ----------------------------------------------------------------------------------------------------------
# The setpoints of the index
# ----------------------------------------------------------------------------------------------------------

def test_the_thermostats_get_the_pmv_whose_apmv_is_the_setpoint():
    """aPMV = PMV/(1 + λ PMV), with λ = 0.293 in the cooling season and -0.293 in the other one: the PMV of an aPMV of
    0.4 (the setpoint, 0.5, with its tolerance) is 0.4/(1 - 0.293 x 0.4) = 0.4531, and 0.3581 with the other λ."""
    run = AccisRun(_model('apmv', cooling_season_start='01/05', cooling_season_end='01/10'))
    for day, heating, cooling, apmv in ((120, -0.4531, 0.3581, 1.4144), (121, -0.3581, 0.4531, 0.7734),
                                        (273, -0.3581, 0.4531, 0.7734), (274, -0.4531, 0.3581, 1.4144)):
        run.step(day=day, pmv=1)
        for zone, name in ((ONE, ZONE_1), (TWO, ZONE_2)):
            assert (day, *_setpoints(run, name)) == (day, pytest.approx(heating, abs=1e-4),
                                                     pytest.approx(cooling, abs=1e-4))
            assert run.output(f'aPMV_{zone}') == pytest.approx(apmv, abs=1e-4)
    # None without occupants, but for the design days
    assert _setpoints(run.step(day=SUMMER, occupants=0), ZONE_1) == (-100, 100)
    assert _setpoints(run.step(day=SUMMER, occupants=0, design_day=1), ZONE_1)[1] == pytest.approx(0.4531, abs=1e-4)


def test_the_apmv_with_the_coefficient_of_the_sign_of_the_pmv():
    """Yao et al. (2009): that of warm sensations with a PMV of 0 or more, in any season."""
    run = AccisRun(_model('apmv', index_parameters=dict(
        adaptive_coefficient_by='pmv_sign', adaptive_coefficient_cooling=0.25, adaptive_coefficient_heating=-0.5)))
    for day in (SUMMER, WINTER):
        for pmv, apmv in ((1, 1 / 1.25), (-1, -1 / 1.5)):
            run.step(day=day, pmv=pmv)
            assert run.output(f'aPMV_{ONE}') == pytest.approx(apmv)
            assert _setpoints(run, ZONE_1) == pytest.approx((-0.4 / (1 - 0.5 * 0.4), 0.4 / (1 - 0.25 * 0.4)))


def test_the_arguments_of_a_zone_and_the_default_of_the_others():
    run = AccisRun(_model('pmv', pmv_cooling_setpoint={ZONE_2: 0.7}, default_pmv_cooling_setpoint=0.3,
                          cooling_setpoint_tolerance_heating_season=-0.2, heating_setpoint_tolerance_heating_season=0))
    assert _setpoints(run.step(day=SUMMER), ZONE_1) == pytest.approx((-0.4, 0.2))
    assert _setpoints(run, ZONE_2) == pytest.approx((-0.4, 0.6))
    assert _setpoints(run.step(day=WINTER), ZONE_2) == pytest.approx((-0.5, 0.5))


def test_the_hours_of_the_pmv_and_those_weighted_by_the_ppd():
    """CEN/TR 16798-2, method C: the hours out of the limits weigh PPD/PPD(limit): 26.1 % at a PMV of 1 and 10.2 % at
    0.5 (EN ISO 7730). The limits are those without the tolerance."""
    run = AccisRun(_model('pmv', report_ppd_weighted_hours=True))
    for pmv, warm, cold in ((1, 1, 0), (0.45, 0, 0), (-0.55, 0, 1)):
        run.step(day=SUMMER, pmv=pmv)
        for name, hours in (('Discomfortable Hours_Warm', warm), ('Discomfortable Hours_Cold', cold)):
            assert (pmv, name, run.output(_hours(run, name))) == (pmv, name, pytest.approx(hours / 6))
    run.step(day=SUMMER, pmv=1)
    weighted = [name for name in run.reported if 'PPD' in name.upper() and name.endswith(ONE)]
    assert max(run.output(name) for name in weighted) == pytest.approx(26.12 / 10.23 / 6, rel=2e-3)


def _hours(run, name):
    """The name of the hours of the first zone of a kind: that of the variable that counts them."""
    variable = {'Discomfortable Hours_Warm': 'discomfhour_heat', 'Discomfortable Hours_Cold': 'discomfhour_cold'}[name]
    return next(output for output, own in run.reported.items() if own.upper() == f'{variable}_{ONE}'.upper())


@pytest.mark.parametrize('pmv, people, factor', [
    ((2, 0.4), (1, 3), 1 - 0.067 * (2 * 1 + 0.4 * 3) / 4), ((2, 0.4), (0, 0), 1 - 0.067 * 1.2),
    ((-1, -2), (1, 1), 1)])
def test_the_metabolic_rate_of_occupants_in_two_zones(pmv, people, factor):
    """Fanger and Toftum (2002): 6.7 % less for each unit of the PMV above neutral, the mean of the occupants."""
    from accim.sim.ems.erl import ErlProgramSet
    from accim.sim.pmv_index import _metabolic_correction_lines, metabolic_correction_names

    names = metabolic_correction_names('Everybody')
    erl = ErlProgramSet({'Correct': _metabolic_correction_lines(names, ['A', 'B'])}, actuators=[names['actuator']],
                        global_variables=[names['factor'], names['base'], 'CoolingSeason', 'PMV_A', 'PMV_B',
                                          'People_Occupant_Count_A', 'People_Occupant_Count_B'])
    for season, expected in ((1, factor), (0, 1)):
        for name, value in ((names['base'], 120), ('CoolingSeason', season), ('PMV_A', pmv[0]), ('PMV_B', pmv[1]),
                            ('People_Occupant_Count_A', people[0]), ('People_Occupant_Count_B', people[1])):
            erl.set(name, value)
        erl.run('Correct')
        assert erl.get(names['actuator']) == pytest.approx(120 * expected)


def test_the_schedule_that_chooses_the_clothing_insulation():
    """1, the clothing insulation schedule; 2, the dynamic clothing model of ASHRAE 55. EnergyPlus stops with the
    Fanger thermostats if it is 2 on all the days of the run periods, whatever it is on the design days."""
    from accim.sim.people import set_clothing_method

    idf = _model('pmv')
    for name, days, value, other in (('Always 2', 'For: SummerDesignDay WinterDesignDay', 1, 2),
                                     ('Both', 'For: Weekdays SummerDesignDay', 1, 2),
                                     ('Others', 'For: Weekdays', 1, 3)):
        idf.newidfobject('Schedule:Compact', Name=name, Field_1='Through: 12/31', Field_2=days,
                         Field_3='Until: 24:00', Field_4=value, Field_5='For: AllOtherDays', Field_6='Until: 24:00',
                         Field_7=other)

    def choose(name):
        set_clothing_method(idf, 'CalculationMethodSchedule', calculation_method_schedule=name, verbose=False)
        return {people.Clothing_Insulation_Calculation_Method_Schedule_Name for people in idf.idfobjects['People']}

    for name, error in (('Always 2', 'EnergyPlus stops with the dynamic clothing model'),
                        ('Others', r'must have the values 1 .* not \[1.0, 3.0\]')):
        with pytest.raises(ValueError, match=error):
            choose(name)
    assert choose('Both') == {'Both'}


# ----------------------------------------------------------------------------------------------------------
# The mixed mode
# ----------------------------------------------------------------------------------------------------------

def _mixed(**arguments):
    """By default, the windows open in full unless the outdoor air is 20 K cooler than the zone."""
    return _model('pmv', **{**dict(mixed_mode=True, mixed_mode_control='default', ventilation_control=2,
                                   opening_factor_min_temp_diff=20, opening_factor_max_temp_diff=30), **arguments})


def _open(run, zone):
    factors = set(run.windows(zone))
    assert len(factors) == 1, f'the windows of {zone}: {factors}'
    return factors.pop()


def test_the_windows_of_a_zone_open_above_its_ventilation_setpoint():
    """The middle of the setpoints, a PMV of 0, and its offset; and the zone has no setpoints then."""
    run = AccisRun(_mixed(ventilation_setpoint_offset={ZONE_1: 0.1}, min_outdoor_temp=14, max_wind_speed=6))
    warm = dict(pmv=0.2, operative=25, outdoor=18, day=SUMMER)
    run.step(**{**warm, 'pmv': {ZONE_1: 0.05, ZONE_2: 0.05}})
    assert (_open(run, ZONE_1), _open(run, ZONE_2)) == (0, 1)
    assert _setpoints(run, ZONE_1) == pytest.approx((-0.4, 0.4)) and _setpoints(run, ZONE_2) == (-100, 100)
    for changed, factor in ((dict(), 1), (dict(pmv=0.45), 0), (dict(outdoor=26), 0), (dict(outdoor=13), 0),
                            (dict(wind=7), 0), (dict(occupants=0), 0), (dict(design_day=1), 0), (dict(load=-100), 0),
                            (dict(load=100), 0)):
        run.step(**{**warm, **changed})
        assert (changed, _open(run, ZONE_1)) == (changed, factor)


def test_the_opening_factor_of_the_windows_by_the_difference_between_the_temperatures():
    run = AccisRun(_mixed(ventilation_control=2, opening_factor_min_temp_diff=2, opening_factor_max_temp_diff=10,
                          min_opening_factor=0.2))
    for outdoor, factor in ((24, 1), (21, 0.8), (17, 0.4), (15, 0.2), (5, 0.2)):
        run.step(day=SUMMER, pmv=0.2, operative=25, outdoor=outdoor)
        assert _open(run, ZONE_1) == pytest.approx(factor)


@pytest.mark.parametrize('control', ['default', 'rule'])
def test_the_automatic_opening_with_the_setpoints_of_the_pmv(control):
    run = AccisRun(_mixed(ventilation_control=4, mixed_mode_control=control))
    warm = dict(day=SUMMER, pmv=0.25, operative=25, radiant=25, air=25, outdoor=14, heat_gains=500)
    run.step(**warm)
    factor = _open(run, ZONE_1)
    assert 0 < factor < 1 and _setpoints(run, ZONE_1) == (-100, 100)
    for changed in (dict(pmv=-0.1, heat_gains=0), dict(occupants=0), dict(design_day=1), dict(load=100)):
        run.step(**{**warm, **changed})
        assert (changed, _open(run, ZONE_1)) == (changed, 0)


def test_an_input_of_the_mixed_mode_changes_and_the_others_stay():
    from accim.sim.pmv_mixed_mode import set_mixed_mode_inputs

    idf = _mixed(min_outdoor_temp=14, max_wind_speed=6)
    set_mixed_mode_inputs(idf, max_wind_speed=3)
    run = AccisRun(idf)
    for changed, factor in ((dict(), 1), (dict(wind=4), 0), (dict(outdoor=13), 0)):
        run.step(**{**dict(day=SUMMER, pmv=0.2, operative=25, outdoor=18), **changed})
        assert (changed, _open(run, ZONE_1)) == (changed, factor)


@pytest.mark.parametrize('version, older', [('9.5', True), ('9.6', False), ('25.1', False), ('9.4.0.002', True)])
def test_the_versions_whose_pmv_has_the_air_of_the_timestep_before(version, older):
    """Until EnergyPlus 9.6 (found in its simulations on 2026-12-29)."""
    from accim.sim.pmv_mixed_mode import _has_older_air

    idf = new_model()
    idf.idfobjects['Version'][0].Version_Identifier = version
    assert _has_older_air(idf) is older
