"""What the thermostats and the windows of the output IDFs of AddAccis do, without EnergyPlus: the combinations of
``accim.sim.generation`` in a model (``_eppy_idd.py``) whose EMS runs with the outputs of EnergyPlus that the tests give
(``_accis_run.py``)."""
import pytest

from ._accis_run import AccisRun
from ._eppy_idd import accis_model

ONE, TWO = 'Block1_Zone1', 'Block1_Zone2'
ZONE_1, ZONE_2 = 'Block1:Zone1', 'Block1:Zone2'
NEAR = dict(abs=1e-3)


@pytest.fixture(scope='module')
def mixed():
    return accis_model('vrf_mm')


def _output_idfs(idf, setpoint_type='temperature', zone_arguments=None, **arguments):
    """The combinations of some arguments of AddAccis, with the model as their output IDF has it."""
    from accim.sim.generation import GenerationArguments, combinations, set_combination

    args = GenerationArguments(**{**dict(comfort_standard=[1], category=[2], comfort_mode=[3]), **arguments})
    for combination in combinations(args, setpoint_type):
        set_combination(idf, args, combination, zone_arguments)
        yield combination, AccisRun(idf)


def test_the_cooling_season_by_default(mixed):
    """From 1 May to 30 September, with the static setpoints of EN 16798-1, category II: 23 and 26 °C in it, and 20 and
    25 °C out of it."""
    (_, run), = _output_idfs(mixed, comfort_mode=[0])
    for day, heating, cooling in ((120, 20.1, 24.9), (121, 23.1, 25.9), (273, 23.1, 25.9), (274, 20.1, 24.9)):
        thermostat = run.step(day=day).thermostat(ONE)
        assert (day, *thermostat) == (day, pytest.approx(heating, **NEAR), pytest.approx(cooling, **NEAR))


def test_each_output_idf_has_the_arguments_of_its_combination(mixed):
    """Mixed mode with the ventilation setpoint 23.75 °C (0.33 x 15 + 18.8), and a minimum outdoor temperature 5 K below
    the heating setpoint (19.75 °C, and the tolerance)."""
    found = {}
    for combination, run in _output_idfs(mixed, hvac_mode=[0, 1, 2], ventilation_control=[0],
                                         ventilation_setpoint_offset=[0, 2], min_outdoor_temp_offset=[5],
                                         max_wind_speed=[6], setpoint_tolerance_end=0.3, setpoint_tolerance_step=0.2):
        key = combination.hvac_mode, combination.ventilation_setpoint_offset, round(combination.setpoint_tolerance, 9)
        run.step(operative=21)
        found[key] = [run.step(operative=25, outdoor=18).thermostat(ONE), set(run.windows(ZONE_1)),
                      set(run.step(operative=25, outdoor=18, wind=7).windows(ZONE_1)),
                      set(run.step(operative=25, outdoor=14).windows(ZONE_1))]
    expected = {}
    for tolerance in (0.1, 0.3):
        setpoints = (pytest.approx(19.75 + tolerance, **NEAR), pytest.approx(26.75 - tolerance, **NEAR))
        expected[0, None, tolerance] = [setpoints, {0}, {0}, {0}]
        # (7 K are more than opening_factor_max_temp_diff, with which the windows open by min_opening_factor)
        expected[1, 0, tolerance] = [(-100, 100), {0.25}, {0}, {0}]
        expected[1, 2, tolerance] = [(-100, 100), {0}, {0}, {0}]
        expected[2, 0, tolerance] = [setpoints, {1}, {0}, {0}]
        expected[2, 2, tolerance] = [setpoints, {0}, {0}, {0}]
    assert found == expected


def test_the_coefficients_of_the_custom_model(mixed):
    """0.5 PMOT + 10 °C, + 3 and - 2 K, each setpoint with its own limits, out of which it is constant."""
    (_, run), = _output_idfs(
        mixed, comfort_standard=[99], category=[80], custom_slope=0.5, custom_intercept=10, custom_cooling_offset=3,
        custom_heating_offset=-2, custom_cooling_lower_limit=12, custom_cooling_upper_limit=30,
        custom_heating_lower_limit=14, custom_heating_upper_limit=28)
    for pmot, heating, cooling in ((20, 18, 23), (5, 15, 19), (40, 22, 28)):
        thermostat = run.step(pmot=pmot).thermostat(ONE)
        assert (pmot, *thermostat) == (pmot, pytest.approx(heating + 0.1, **NEAR), pytest.approx(cooling - 0.1, **NEAR))


def test_the_window_of_the_limiter_of_the_drift():
    """The cooling setpoint, 28.4 °C (0.33 x 20 + 21.8), is 1.5 K above the initial T_rm_in at most, and the heating
    setpoint, 21.4 °C, 0.5 K below it at least. The hours count with occupants, and a timestep has 10 minutes."""
    from accim.sim.ems.drift_limiter import set_drift_limiter_code

    idf = accis_model('vrf_ac')
    for _ in _output_idfs(idf, drift_mode='window', delta_cool=1.5, delta_heat=0.5, initial_T_rm_in=26):
        set_drift_limiter_code(idf, ['hourly'])
    run = AccisRun(idf)
    for occupants, hours in ((1, 1 / 6), (0, 0)):
        assert run.step(rmot=20, occupants=occupants).thermostat(ONE) == pytest.approx((25.6, 27.4), **NEAR)
        assert run.output(f'DriftLimitedHours_{ONE}') == pytest.approx(hours)


def test_a_zone_with_another_hvac_mode_has_the_first_arguments_of_the_ventilation(mixed):
    """The output IDFs of full air conditioning have none of them, and a zone in mixed mode needs them."""
    (_, run), = _output_idfs(mixed, hvac_mode=[0], ventilation_control=[0], ventilation_setpoint_offset=[0, 2],
                             min_outdoor_temp_offset=[5, 0], max_wind_speed=[6, 1],
                             zone_arguments={ONE: dict(hvac_mode=2)})
    run.step(operative=25, outdoor=18, wind=3)
    assert (set(run.windows(ZONE_1)), set(run.windows(ZONE_2))) == ({1}, {0})


def test_the_numbers_of_a_zone_that_are_texts():
    """As those of a table that the user reads; the dates are texts."""
    from accim.sim.ems.inputs import check_zone_arguments

    given = {ONE: dict(setpoint_tolerance='0.3', cooling_season_start='01/05')}
    assert check_zone_arguments(given) == {ONE: dict(setpoint_tolerance=0.3, cooling_season_start='01/05')}


def test_the_arguments_of_a_zone_are_those_of_all_the_output_idfs(mixed):
    zone_arguments = {ONE: dict(comfort_standard=22, category=1, comfort_mode=0),
                      TWO: dict(ventilation_setpoint_offset=2)}
    for combination, run in _output_idfs(mixed, zone_arguments=zone_arguments, category=[1, 3], hvac_mode=[2],
                                         ventilation_control=[0]):
        # ISO 7730, category A, in the cooling season: 24.5 ± 1 °C. EN 16798-1: +2/-3 K in category I, +4/-5 K in III
        run.step(day=200, operative=25, outdoor=26)
        assert run.thermostat(ONE) == pytest.approx((23.6, 25.4), **NEAR)
        above, below = {1: (2, 3), 3: (4, 5)}[combination.category]
        assert run.thermostat(TWO) == pytest.approx((23.75 - below + 0.1, 23.75 + above - 0.1), **NEAR)
        run.step(day=200, operative=25, outdoor=22)
        assert (set(run.windows(ZONE_1)), set(run.windows(ZONE_2))) == ({1}, {0})


def test_the_windows_stay_closed_with_the_setpoints_of_the_pmv():
    """With setpoint_type='pmv', the Fanger thermostats have the setpoints, and the HVAC mode is 0."""
    (combination, run), = _output_idfs(accis_model('vrf_mm', setpoint_type='pmv'), 'pmv')
    assert combination.is_pmv
    for operative in (22, 25, 28):
        run.step(operative=operative, outdoor=operative - 4, day=200)
        assert set(run.windows(ZONE_1)) | set(run.windows(ZONE_2)) == {0}
