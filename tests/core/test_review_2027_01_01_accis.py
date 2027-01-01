"""What the EMS programs of a model with the ACCIS do together, without EnergyPlus: the tests give the outputs that the
sensors of the model read, and see what its actuators set (``_accis_run.py``; the models, in ``_eppy_idd.py``).

The tests of each module check its lines, and only those with EnergyPlus ran them in the order of the model, after the
inputs of each zone: until 2027-01-01, a program that ran before what it reads, or with the values of another zone,
passed all the tests of GitHub."""
import pytest

from ._accis_run import AccisRun
from ._eppy_idd import accis_model

ONE, TWO = 'Block1_Zone1', 'Block1_Zone2'
ZONES = {ONE: 'Block1:Zone1', TWO: 'Block1:Zone2'}
NEAR = dict(abs=1e-3)  # the setpoints are rounded to four decimals


def _model(script_type='vrf_ac', one=None, two=None, prepare=None, **arguments):
    """The model with some arguments in all its zones, and others in each of them."""
    from accim.sim.accis import modify_accis

    idf = accis_model(script_type, prepare)
    zones = {zone: own for zone, own in ((ONE, one), (TWO, two)) if own}
    modify_accis(idf, **{**dict(comfort_standard=1, category=2, comfort_mode=3), **arguments},
                 zone_arguments=zones or None)
    return idf


# ----------------------------------------------------------------------------------------------------------
# The setpoints
# ----------------------------------------------------------------------------------------------------------

def test_each_zone_has_the_setpoints_of_its_own_comfort_standard():
    run = AccisRun(_model(two=dict(comfort_standard=2, category=80)))
    run.step(rmot=20, pmot=15)
    # EN 16798-1, category II: 0.33 RMOT + 18.8, +3 and -4 K; ASHRAE 55, 80 %: 0.31 PMOT + 17.8 ± 3.5 K. The tolerance,
    # 0.1 K, is to the inner side of both
    assert run.thermostat(ONE) == pytest.approx((25.4 - 4 + 0.1, 25.4 + 3 - 0.1), **NEAR)
    assert run.thermostat(TWO) == pytest.approx((22.45 - 3.5 + 0.1, 22.45 + 3.5 - 0.1), **NEAR)
    for zone, neutral in ((ONE, 25.4), (TWO, 22.45)):
        assert run.output(f'Comfort Temperature_{zone}') == pytest.approx(neutral, **NEAR)


def test_each_zone_has_its_own_cooling_season():
    """SetAST_Master does not set the season of a zone whose season begins and ends on the same day."""
    run = AccisRun(_model(comfort_mode=0, one=dict(cooling_season_start=121, cooling_season_end=274),
                          two=dict(cooling_season_start=121, cooling_season_end=121)))
    summer, winter = pytest.approx((23.1, 25.9), **NEAR), pytest.approx((20.1, 24.9), **NEAR)
    for day, expected in ((120, winter), (121, summer), (273, summer), (274, winter)):
        run.step(day=day)
        assert (day, run.thermostat(ONE)) == (day, expected)
        assert (day, run.thermostat(TWO)) == (day, winter)


def test_the_limits_of_the_setpoints_of_a_zone():
    run = AccisRun(_model(one=dict(heating_setpoint_minimum=22, cooling_setpoint_maximum=27)))
    run.step(rmot=20, operative={ZONES[ONE]: 27.5, ZONES[TWO]: 27.5})
    assert run.thermostat(ONE) == pytest.approx((22.1, 26.9), **NEAR)
    assert run.thermostat(TWO) == pytest.approx((21.5, 28.3), **NEAR)
    # The comfort hours are those of the setpoints without the tolerance, with the limits too
    hours = [run.output(f'Comfortable Hours_No Applicability_{zone}') for zone in (ONE, TWO)]
    assert hours == pytest.approx([0, 1 / 6])
    run.step(rmot=20, operative={ZONES[ONE]: 26.95, ZONES[TWO]: 21.9})
    hours = [run.output(f'Comfortable Hours_No Applicability_{zone}') for zone in (ONE, TWO)]
    assert hours == pytest.approx([1 / 6, 1 / 6])


def test_the_occupied_hours_below_some_temperatures():
    from accim.sim.ems.setpoint_limits import set_hours_below_code

    idf = _model()
    set_hours_below_code(idf, [18, 17.5, 17.2], ['hourly'])
    run = AccisRun(idf)
    run.step(operative={ZONES[ONE]: 17.4, ZONES[TWO]: 17.4}, occupants={ZONES[ONE]: 2, ZONES[TWO]: 0})
    hours = {name: value for name in ('18', '17p5', '17p2') for zone in (ONE, TWO)
             if (value := run.output(f'HoursBelow_{name}_{zone}'))}
    assert hours == pytest.approx({'18': 1 / 6, '17p5': 1 / 6})
    assert run.output(f'HoursBelow_18_{TWO}') == 0


def test_the_static_setpoints_of_the_zones_of_aqilah():
    from accim.sim.accis import modify_accis
    from accim.sim.ems.inputs import input_programs, set_inputs

    idf = _model(comfort_mode=0, one=dict(comfort_standard=23, category=80, static_heating_setpoint=19,
                                          static_cooling_setpoint=27))
    assert AccisRun(idf).step().thermostat(ONE) == pytest.approx((19.1, 26.9), **NEAR)
    # The arguments that a later call does not give stay
    modify_accis(idf, zone_arguments={ONE: dict(static_cooling_setpoint=26)})
    assert AccisRun(idf).step().thermostat(ONE) == pytest.approx((19.1, 25.9), **NEAR)
    # The comfort standard of a zone can be changed in its program, and then it has the default ones
    set_inputs(input_programs(idf)[TWO], {'ComfStand': 23})
    assert AccisRun(idf).step().thermostat(TWO) == pytest.approx((20.1, 27.9), **NEAR)


# ----------------------------------------------------------------------------------------------------------
# The limiter of the drift of the setpoints
# ----------------------------------------------------------------------------------------------------------

def _cooling(run, day, **outputs):
    """The cooling setpoint without the tolerance that each zone has at noon on a day, and its limited hours of it."""
    run.steps([day], **outputs)
    return {zone: round(run.thermostat(zone)[1] + 0.1, 3) for zone in ZONES}


def test_the_limiter_of_the_drift_by_its_rate():
    run = AccisRun(_model(one=dict(drift_mode='rate', max_drift_rate=0.5)), timesteps=1)
    warm = dict(rmot=lambda day, hour: 15 if day == 10 else 20, occupants=lambda day, hour: 8 < hour <= 18)
    found = [_cooling(run, day, **warm) for day in range(10, 15)]
    # 26.75 °C on the first day and 28.4 °C on the others, at 0.5 K a day in the zone with the limiter
    assert [zones[ONE] for zones in found] == pytest.approx([26.75, 27.25, 27.75, 28.25, 28.4])
    assert [zones[TWO] for zones in found] == pytest.approx([26.75, 28.4, 28.4, 28.4, 28.4])


def test_the_hours_limited_by_the_limiter_of_the_drift_are_those_with_occupants():
    run = AccisRun(_model(one=dict(drift_mode='rate', max_drift_rate=0.5)), timesteps=2)
    run.steps([10], rmot=15)
    for occupants, hours in ((1, 0.5), (0, 0)):
        run.step(day=11, rmot=20, occupants=occupants)
        assert run.output(f'DriftLimitedHours_{ONE}') == hours


def test_the_limiter_of_the_drift_by_its_window():
    window = dict(drift_mode='window', delta_cool=1.5, delta_heat=0.5, alpha_indoor=0.75)
    run = AccisRun(_model(one=window, two={**window, 'initial_T_rm_in': 26}), timesteps=1)
    indoor = {10: 24, 11: 22, 12: 22}

    def setpoints(day):
        # Without occupants, the zones are at 15 °C: their temperature does not count
        run.steps([day], rmot=20, occupants=lambda day, hour: hour > 8,
                  operative=lambda day, hour: indoor[day] if hour > 8 else 15)
        return [pytest.approx(run.thermostat(zone), **NEAR) for zone in (ONE, TWO)]

    # The setpoints of the comfort model, 21.5 and 28.3 °C, within T_rm - 0.5 and T_rm + 1.5 K (and the tolerance)
    first, other = setpoints(10)
    assert first == (21.5, 28.3) and other == (25.6, 27.4)          # T_rm: none yet, and the initial one, 26
    first, other = setpoints(11)
    assert first == (23.6, 25.4)                                    # T_rm = 24, the mean of the occupied hours
    assert other == (25.1, 26.9)                                    # 0.25*24 + 0.75*26 = 25.5
    first, other = setpoints(12)
    assert first == (23.1, 24.9)                                    # 0.25*22 + 0.75*24 = 23.5


# ----------------------------------------------------------------------------------------------------------
# The sizing of the systems, and the outdoor metrics
# ----------------------------------------------------------------------------------------------------------

def _design_day(run, day, warm, cold):
    """A day at two temperatures, half of it at each one, with the running means of the sizing: 0."""
    return run.steps([day], outdoor=lambda day, hour: warm if hour <= 12 else cold, rmot=0, pmot=0, design_day=1)


def test_the_systems_are_sized_with_the_mean_of_the_design_day():
    run = AccisRun(_model(two=dict(comfort_standard=2, category=80)), timesteps=4, sizing=True)
    _design_day(run, 200, 30, 20)                                   # of a mean of 25 °C: EnergyPlus repeats it
    _design_day(run, 200, 30, 20)
    assert run.thermostat(ONE)[1] == pytest.approx(0.33 * 25 + 18.8 + 3 - 0.1, **NEAR)
    assert run.thermostat(TWO)[1] == pytest.approx(0.31 * 25 + 17.8 + 3.5 - 0.1, **NEAR)
    # The other design day is another environment: its first day has the temperature of its first timestep
    run.environment += 1
    run.step(day=20, hour=0, outdoor=12, rmot=0, pmot=0, design_day=1)
    run.step(day=20, hour=1, outdoor=14, rmot=0, pmot=0, design_day=1)
    assert run.thermostat(ONE)[1] == pytest.approx(0.33 * 12 + 18.8 + 3 - 0.1, **NEAR)
    # Afterwards, the running means are those of EnergyPlus
    run.begin()
    run.step(day=1, rmot=20, outdoor=5)
    assert run.thermostat(ONE)[1] == pytest.approx(0.33 * 20 + 18.8 + 3 - 0.1, **NEAR)


def test_the_systems_sized_with_a_supply_air_temperature_keep_the_mean_of_0_degrees():
    idf = accis_model('vrf_ac', supply_air_temp_input_method='supply air temperature')
    from accim.sim.accis import modify_accis

    modify_accis(idf, comfort_standard=2, category=80, comfort_mode=3)
    run = AccisRun(idf, timesteps=1, sizing=True)
    _design_day(run, 200, 30, 20)
    _design_day(run, 200, 30, 20)
    # Out of the limits of ASHRAE 55: the setpoints of 10 °C
    assert run.thermostat(ONE)[1] == pytest.approx(0.31 * 10 + 17.8 + 3.5 - 0.1, **NEAR)


#: The outdoor temperature of ten days: each one at two temperatures for the same time, the first half at the first one
DAYS = [(10, 4), (12, 6), (14, 4), (18, 8), (16, 12), (20, 12), (24, 10), (22, 16), (26, 18), (24, 14)]


@pytest.mark.parametrize('one, two', [
    (dict(custom_outdoor_metric='rmot_alpha', custom_alpha=0.7), dict(custom_outdoor_metric='ndrm', custom_days=8)),
    (dict(custom_outdoor_metric='rmot_7day'), dict(custom_outdoor_metric='daily_mean')),
    (dict(custom_outdoor_metric='te_ref_nl'), dict(custom_outdoor_metric='rmot'))])
def test_the_outdoor_metrics_of_the_custom_model(one, two):
    first = 100
    run = AccisRun(_model(
        one=one, two=two, comfort_standard=99, comfort_mode=3, category=80, custom_slope=0.5, custom_intercept=10,
        custom_cooling_offset=3, custom_heating_offset=-3, custom_cooling_upper_limit=33,
        custom_cooling_lower_limit=5, custom_heating_upper_limit=33, custom_heating_lower_limit=5), timesteps=2)
    run.steps(range(first, first + len(DAYS)), rmot=9, pmot=11,
              outdoor=lambda day, hour: DAYS[day - first][0 if hour <= 12 else 1])
    run.step(day=first + len(DAYS), hour=0, rmot=9, pmot=11, outdoor=0)
    means = [sum(day) / 2 for day in DAYS][::-1]                    # the previous day first
    running_mean = 11                                               # that of EnergyPlus until the first day ends
    for mean in reversed(means):
        running_mean = 0.3 * mean + 0.7 * running_mean
    weights = (1, 0.8, 0.6, 0.5, 0.4, 0.3, 0.2)
    expected = {
        'rmot': 9,
        'rmot_alpha': running_mean,                                 # EN 16798-1, B.1
        'rmot_7day': sum(w * mean for w, mean in zip(weights, means)) / 3.8,        # and B.2
        'daily_mean': means[0],
        'ndrm': sum(means[:8]) / 8,                                 # ASHRAE 55
        # The ATG: of the day, for which that of the previous one stands without the weather file, and the previous ones
        'te_ref_nl': (means[0] + 0.8 * means[0] + 0.4 * means[1] + 0.2 * means[2]) / 2.4}
    for zone, own in ((ONE, one), (TWO, two)):
        metric = expected[own['custom_outdoor_metric']]
        assert run.output(f'Tout_metric_{zone}') == pytest.approx(metric)
        assert run.thermostat(zone) == pytest.approx((0.5 * metric + 7.1, 0.5 * metric + 12.9), **NEAR)
