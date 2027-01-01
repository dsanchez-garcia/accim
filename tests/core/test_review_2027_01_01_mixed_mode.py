"""The windows and the thermostat of each zone in mixed mode, and the windows on the design days, without EnergyPlus:
the whole EMS of a model with the ACCIS, run with the outputs of EnergyPlus that the tests give (``_accis_run.py``; the
models, in ``_eppy_idd.py``). The tests of the modules check the programs of a zone by themselves; until 2027-01-01, no
test of GitHub noticed the windows of another zone, nor the option of a zone applied before its windows are decided."""
import pytest

from ._accis_run import AccisRun
from ._eppy_idd import accis_model

ONE, TWO = 'Block1_Zone1', 'Block1_Zone2'
ZONE_1, ZONE_2 = 'Block1:Zone1', 'Block1:Zone2'
NEAR = dict(abs=1e-3)
#: The thermostat of a zone that is neither heated nor cooled, and that of EN 16798-1 category II with a running mean of
#: 15 °C and the tolerance: 23.75 - 4 + 0.1 and 23.75 + 3 - 0.1. The ventilation setpoint is 23.75 °C
OFF, ON = (-100, 100), pytest.approx((19.85, 26.65), **NEAR)
#: The windows of these models open in full above the ventilation setpoint, in an occupied zone without heating nor
#: cooling and with cooler air outdoors
RULES = dict(comfort_standard=1, category=2, comfort_mode=3, hvac_mode=2, ventilation_control=0,
             mixed_mode_control='default', max_wind_speed=6)


def _run(script_type='vrf_mm', one=None, two=None, prepare=None, **arguments):
    from accim.sim.accis import modify_accis

    idf = accis_model(script_type, prepare)
    zones = {zone: own for zone, own in ((ONE, one), (TWO, two)) if own}
    modify_accis(idf, **{**RULES, **arguments}, zone_arguments=zones or None)
    return AccisRun(idf)


def _open(run, zone):
    """The opening factor of the windows of a zone, the same in all of them."""
    factors = set(run.windows(zone))
    assert len(factors) == 1, f'the windows of {zone}: {factors}'
    return factors.pop()


# ----------------------------------------------------------------------------------------------------------
# The windows and the thermostat of each zone
# ----------------------------------------------------------------------------------------------------------

def test_the_windows_and_the_thermostat_of_a_zone_follow_its_own_conditions():
    run = _run()
    run.step(operative={ZONE_1: 26, ZONE_2: 23}, outdoor=18)
    assert (_open(run, ZONE_1), _open(run, ZONE_2)) == (1, 0)
    assert run.thermostat(TWO) == ON
    assert [run.output(f'Ventilation Hours_{zone}') for zone in (ONE, TWO)] == pytest.approx([1 / 6, 0])
    for changed in (dict(occupants={ZONE_1: 0}), dict(wind={ZONE_1: 30}), dict(cooling={ZONE_1: 500}),
                    dict(heating={ZONE_1: 500}), dict(design_day=1), dict(operative={ZONE_1: 27, ZONE_2: 25})):
        run.step(**{**dict(operative={ZONE_1: 26, ZONE_2: 25}, outdoor=18), **changed})
        both = 0 if 'design_day' in changed else 1
        assert (changed, _open(run, ZONE_1), _open(run, ZONE_2)) == (changed, 0, both)


def test_the_minimum_outdoor_temperature_and_the_offset_of_the_ventilation_setpoint_of_a_zone():
    run = _run(one=dict(min_outdoor_temp_offset=3, ventilation_setpoint_offset=0.5),
               two=dict(min_outdoor_temp_offset=5))
    # 19.85 - 3 and 19.85 - 5 °C; the ventilation setpoints, 24.25 and 23.75 °C
    for outdoor, operative, expected in ((16.8, 25, (0, 1)), (16.9, 25, (1, 1)), (14.8, 25, (0, 0)), (17, 24.2, (0, 1)),
                                         (17, 24.3, (1, 1))):
        run.step(outdoor=outdoor, operative=operative)
        assert (outdoor, operative, _open(run, ZONE_1), _open(run, ZONE_2)) == (outdoor, operative, *expected)
    assert run.output(f'Minimum Outdoor Temperature for ventilation_{ONE}') == pytest.approx(16.85, **NEAR)
    assert run.output(f'Ventilation Setpoint Temperature_{ONE}') == pytest.approx(24.25, **NEAR)


def test_the_opening_factor_by_the_difference_between_the_temperatures():
    run = _run(ventilation_control=2, opening_factor_min_temp_diff=2, opening_factor_max_temp_diff=10,
               min_opening_factor=0.2)
    for outdoor, factor in ((24.5, 1), (22, 0.8), (18, 0.4), (16, 0.2), (5, 0.2)):
        run.step(outdoor=outdoor, operative=26)
        assert _open(run, ZONE_1) == pytest.approx(factor)


def test_the_hvac_system_of_a_zone_is_off_while_its_windows_are_open():
    run = _run(one=dict(hvac_off_with_windows_open=True))
    run.step(operative=23, outdoor=18)
    assert (run.thermostat(ONE), run.thermostat(TWO)) == (ON, ON)
    run.step(operative=26, outdoor=18)
    assert (_open(run, ZONE_1), _open(run, ZONE_2)) == (1, 1)
    assert run.thermostat(ONE) == OFF and run.thermostat(TWO) == ON             # the other one keeps the last ones
    run.step(operative=23, outdoor=18, occupants=0)
    assert run.thermostat(ONE) == OFF
    run.step(operative=23, outdoor=18)
    assert run.thermostat(ONE) == ON


def test_the_hvac_system_is_not_off_with_an_opening_factor_of_0():
    run = _run(hvac_off_with_windows_open=True, ventilation_control=2, min_opening_factor=0,
               opening_factor_min_temp_diff=1, opening_factor_max_temp_diff=6)
    for outdoor, factor, expected in ((22, 0.4, OFF), (18, 0, ON)):
        run.step(outdoor=outdoor, operative=26)
        assert (_open(run, ZONE_1), run.thermostat(ONE)) == (pytest.approx(factor), expected)


def test_natural_ventilation_has_no_setpoints_with_that_option_too():
    run = _run(hvac_mode=1, hvac_off_with_windows_open=True)
    for operative, factor in ((26, 1), (23, 0)):
        run.step(operative=operative, outdoor=18)
        assert (_open(run, ZONE_1) > 0, run.thermostat(ONE)) == (factor > 0, OFF)


# ----------------------------------------------------------------------------------------------------------
# The rule of temperatures and the automatic opening
# ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('control', ['default', 'rule'])
def test_the_automatic_opening_holds_a_zone_at_its_ventilation_setpoint(control):
    run = _run(ventilation_control=4, mixed_mode_control=control, hvac_off_with_windows_open=control == 'default')
    warm = dict(operative=25, radiant=25, air=25, outdoor=15, heat_gains=1000)
    run.step(**warm)
    factor = _open(run, ZONE_1)
    # Less than half open, since the air is 10 K cooler outdoors, and with the HVAC system off in the same timestep
    assert 0 < factor < 0.5 and run.thermostat(ONE) == OFF
    run.step(**{**warm, 'operative': 23, 'radiant': 23, 'air': 23, 'heat_gains': 0})
    assert _open(run, ZONE_1) == 0 and run.thermostat(ONE) == ON
    for changed in (dict(occupants=0), dict(wind=30), dict(design_day=1), dict(heating=500),
                    dict(outdoor=26, heat_gains=0)):
        run.step(**{**warm, **changed})
        assert (changed, _open(run, ZONE_1)) == (changed, 0)


def test_the_rule_opens_the_windows_while_the_system_cools_and_the_default_waits():
    run = _run(ventilation_control=4, one=dict(mixed_mode_control='rule'), two=dict(mixed_mode_control='default'))
    for _ in range(2):
        run.step(operative=25, radiant=25, air=25, outdoor=15, heat_gains=1000, cooling=500)
        assert _open(run, ZONE_1) > 0 and run.thermostat(ONE) == OFF
        assert _open(run, ZONE_2) == 0 and run.thermostat(TWO) == ON


def _only_heated(idf):
    """A baseboard instead of the ideal loads system of the first zone."""
    for equipment in idf.idfobjects['ZoneHVAC:EquipmentList']:
        if ZONE_1.upper() in str(equipment.Name).upper():
            equipment.Zone_Equipment_1_Object_Type = 'ZoneHVAC:Baseboard:Convective:Electric'
            equipment.Zone_Equipment_1_Name = 'Baseboard'
    idf.newidfobject('ZoneHVAC:Baseboard:Convective:Electric', Name='Baseboard')


@pytest.mark.parametrize('control, ventilation', [('rule', 0), ('rule', 4), ('default', 4), ('default', 0)])
def test_a_zone_that_nothing_cools_opens_its_windows_above_its_cooling_setpoint(control, ventilation):
    run = _run('ex_mm', prepare=_only_heated, mixed_mode_control=control, ventilation_control=ventilation)
    # 2 K above the cooling setpoint, with the outdoor air 2 K cooler: the load is that of the thermostat of the zone
    warm = dict(operative=28.65, radiant=28.65, air=28.65, outdoor=26.65, heat_gains=1000)
    run.step(**warm, load=-2000)
    assert _open(run, ZONE_1) > 0 and _open(run, ZONE_2) == 0
    run.step(**warm, load=2000)
    assert _open(run, ZONE_1) == 0


# ----------------------------------------------------------------------------------------------------------
# The design days with full air-conditioning
# ----------------------------------------------------------------------------------------------------------

def test_the_windows_that_mixed_mode_does_not_take_are_closed_on_the_design_days():
    """And only then: on the other days they are as the model opens them (an actuator with Null releases them)."""
    run = AccisRun(accis_model('ex_ac'))
    windows = run.windows(ZONE_1) + run.windows(ZONE_2)
    assert windows and set(windows) == {None}
    assert set(run.step(design_day=1).windows('')) == {0}
    assert set(run.step(design_day=0).windows('')) == {None}


def test_the_windows_of_a_zone_without_occupants_are_closed_on_the_design_days():
    """With the HVAC systems of the model, that zone has a system to size too; with those of accim, it has none."""
    def empty(idf):
        for people in list(idf.idfobjects['People']):
            if people.Zone_or_ZoneList_Name.upper() == ZONE_2.upper():
                idf.removeidfobject(people)

    run = AccisRun(accis_model('ex_ac', prepare=empty)).step(design_day=1)
    assert (set(run.windows(ZONE_1)), set(run.windows(ZONE_2))) == ({0}, {0})
    run = AccisRun(accis_model('vrf_ac', prepare=empty)).step(design_day=1)
    assert (set(run.windows(ZONE_1)), run.windows(ZONE_2)) == ({0}, [])


def test_the_ventilation_objects_give_no_air_on_the_design_days():
    """In a model without an airflow network: those of a zone, and those of a list of zones in each of them."""
    def without_network(idf):
        for name in [name for name in idf.idfobjects if name.startswith('AIRFLOWNETWORK')]:
            for obj in list(idf.idfobjects[name]):
                idf.removeidfobject(obj)
        idf.newidfobject('ZoneList', Name='Both', Zone_1_Name=ZONE_1, Zone_2_Name=ZONE_2)
        for name, zones in (('Vents', 'Both'), ('Vent', ZONE_1)):
            idf.newidfobject('ZoneVentilation:DesignFlowRate', Name=name, Zone_or_ZoneList_Name=zones,
                             Schedule_Name='On', Air_Changes_per_Hour=5,
                             Design_Flow_Rate_Calculation_Method='AirChanges/Hour')

    run = AccisRun(accis_model('ex_ac', prepare=without_network))
    vents = [f'{ZONE_1} Vents', f'{ZONE_2} Vents', 'Vent']
    for design_day, air in ((1, 0), (0, None)):
        run.step(design_day=design_day)
        assert [run.actuated(vent) for vent in vents] == [air] * 3


def test_the_windows_of_mixed_mode_have_one_actuator():
    idf = accis_model('ex_mm')
    windows = [actuator.Actuated_Component_Unique_Name.upper()
               for actuator in idf.idfobjects['EnergyManagementSystem:Actuator']
               if actuator.Actuated_Component_Type == 'AirFlow Network Window/Door Opening']
    assert windows and len(windows) == len(set(windows))


def test_the_windows_that_the_model_controls_itself_are_left_to_it():
    def prepare(idf):
        ventilated = [surface for surface in idf.idfobjects['AirflowNetwork:MultiZone:Surface']
                      if surface.Ventilation_Control_Mode != 'NoVent' and surface.Surface_Name.endswith('_Win')]
        taken['occupants'], taken['ems'] = (surface.Surface_Name for surface in ventilated[:2])
        idf.newidfobject('AirflowNetwork:OccupantVentilationControl', Name='Occupants')
        ventilated[0].Occupant_Ventilation_Control_Name = 'Occupants'
        idf.newidfobject('EnergyManagementSystem:Actuator', Name='MyWindow',
                         Actuated_Component_Unique_Name=taken['ems'],
                         Actuated_Component_Type='AirFlow Network Window/Door Opening',
                         Actuated_Component_Control_Type='Venting Opening Factor')

    taken = {}
    with pytest.warns(UserWarning) as caught:
        idf = accis_model('ex_ac', prepare)
    messages = ' '.join(str(warning.message) for warning in caught)
    assert taken['occupants'] in messages and 'occupant ventilation control' in messages
    assert taken['ems'] in messages and 'MyWindow' in messages
    components = [actuator.Actuated_Component_Unique_Name for actuator in
                  idf.idfobjects['EnergyManagementSystem:Actuator']]
    assert components.count(taken['ems']) == 1 and taken['occupants'] not in components
