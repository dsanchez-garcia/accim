"""Tests of ``accim.utils.convert_standard_to_comfort_thermostats``, which replaces the dual setpoint thermostats of a
model with thermal comfort (Fanger) ones. Until 2026-12-26 it stopped with a TypeError in any model with one of them
(it gave the Fanger setpoint object two fields that it has not), and no test called it with a model."""
import subprocess
import warnings

import pandas as pd
import pytest

from accim.utils import convert_standard_to_comfort_thermostats

from .golden_master import runner
from .test_comfort_hooks import EPW, IDD_25_1, needs_idd

pytestmark = needs_idd

COMFORT = 'ZoneControl:Thermostat:ThermalComfort'
FANGER = 'ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint'
DUAL = 'ThermostatSetpoint:DualSetpoint'
SCHEDULES = ('PMV heating', 'PMV cooling', 'Comfort control')
ZONES = ['Block1:Zone2', 'Block1:Zone1']


@pytest.fixture
def idf(tmp_path):
    """A model with packaged terminal air conditioners and a dual setpoint thermostat in each of its two zones, with
    the operative temperature, and the three schedules of the new thermostats."""
    from accim.sim.accis import load_idf

    model = load_idf(runner.copy_input_model('exptac', tmp_path))
    for name, value in zip(SCHEDULES, (-0.5, 0.5, 4)):
        model.newidfobject('Schedule:Constant', Name=name, Hourly_Value=value)
    return model


def _convert(idf, schedules=SCHEDULES):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        converted = convert_standard_to_comfort_thermostats(idf, *schedules)
    return converted, [str(warning.message) for warning in caught if warning.category is UserWarning]


def _values(idf):
    return {key: [list(obj.fieldvalues) for obj in objects] for key, objects in idf.idfobjects.items() if objects}


def _thermostats_that_stay(idf):
    """The names of the ZoneControl:Thermostat objects of a model whose zone Block1:Zone1 has been converted, but
    for the idle one that the zone has got (accim.sim.hvac.thermostats): the other zone keeps its operative
    temperature control, with which EnergyPlus 25.1 stops at random if a zone with HVAC equipment has none."""
    names = [str(thermostat.Name) for thermostat in idf.idfobjects['ZoneControl:Thermostat']]
    assert names[-1] == 'Block1:Zone1 Idle Thermostat'
    return names[:-1]


def test_the_thermostats_of_the_zones_are_replaced(idf):
    assert _convert(idf) == (ZONES, [])
    # The old ones go, with their operative temperature controls and their setpoints
    for object_type in ('ZoneControl:Thermostat', 'ZoneControl:Thermostat:OperativeTemperature', DUAL):
        assert not list(idf.idfobjects[object_type])
    for thermostat, setpoint, zone in zip(idf.idfobjects[COMFORT], idf.idfobjects[FANGER], ZONES):
        assert thermostat.fieldvalues[1:] == [f'Comfort Control {zone}', zone, 'PeopleAverage', '', 12.0, 40.0,
                                              'Comfort control', FANGER, f'Fanger Setpoint {zone}']
        assert setpoint.fieldvalues[1:] == [f'Fanger Setpoint {zone}', 'PMV heating', 'PMV cooling']
    # EnergyPlus calculates the PMV of the People objects with the Fanger model only
    for people in idf.idfobjects['People']:
        assert 'Fanger' in people.fieldvalues
    # Again, there is nothing to replace
    before = _values(idf)
    assert _convert(idf) == ([], [])
    assert _values(idf) == before


def test_the_zones_that_cannot_have_them(idf):
    first, second = idf.idfobjects['ZoneControl:Thermostat']
    # Both thermostats with the same setpoints, which stay while one of them uses them
    [kept, other] = idf.idfobjects[DUAL]
    second.Control_1_Name = str(first.Control_1_Name).upper()
    idf.removeidfobject(idf.idfobjects['People'][0])
    converted, messages = _convert(idf)
    assert converted == ['Block1:Zone1']
    assert messages == ["The thermostats ['Block1:Zone2 Thermostat'] have not been replaced: they have zones without "
                        "occupants (People objects), whose PMV EnergyPlus cannot calculate."]
    [operative] = idf.idfobjects['ZoneControl:Thermostat:OperativeTemperature']
    assert _thermostats_that_stay(idf) == [operative.Thermostat_Name] == ['Block1:Zone2 Thermostat']
    assert [setpoint.Name for setpoint in idf.idfobjects[DUAL]] == [kept.Name, other.Name,
                                                                   'Idle thermostats Dual SP']


def test_a_thermostat_with_another_first_control_stays_with_a_warning(idf):
    # (without a word until 2026-12-26: EnergyPlus takes the control that its schedule says, which can be the second)
    first, _ = idf.idfobjects['ZoneControl:Thermostat']
    first.Control_2_Object_Type, first.Control_2_Name = first.Control_1_Object_Type, first.Control_1_Name
    first.Control_1_Object_Type, first.Control_1_Name = 'ThermostatSetpoint:SingleHeating', 'Heating only'
    converted, messages = _convert(idf)
    assert converted == ['Block1:Zone1']
    assert messages == ["The thermostats ['Block1:Zone2 Thermostat'] have not been replaced: their first control is "
                        "not a ThermostatSetpoint:DualSetpoint object."]
    assert _thermostats_that_stay(idf) == ['Block1:Zone2 Thermostat']


def test_a_zone_with_a_thermal_comfort_thermostat_keeps_it(idf):
    # That of a ZoneList is one of each of its zones; EnergyPlus stops with two in a zone
    idf.newidfobject('ZoneList', Name='Offices', Zone_1_Name='BLOCK1:ZONE2')
    idf.newidfobject(COMFORT, Name='Mine', Zone_or_ZoneList_Name='offices', Averaging_Method='PeopleAverage')
    converted, messages = _convert(idf)
    assert converted == ['Block1:Zone1']
    [message] = messages
    assert message.startswith("The thermostats ['Block1:Zone2 Thermostat'] have not been replaced: their zones "
                              "already have a thermal comfort thermostat")
    assert [str(thermostat.Name) for thermostat in idf.idfobjects[COMFORT]] == ['Mine', 'Comfort Control Block1:Zone1']


def test_the_thermostat_of_a_zone_list(idf):
    first, second = idf.idfobjects['ZoneControl:Thermostat']
    idf.newidfobject('ZoneList', Name='All', Zone_1_Name=ZONES[0], Zone_2_Name=ZONES[1])
    first.Zone_or_ZoneList_Name = 'ALL'
    idf.removeidfobject(second)
    # An object of the model that has the name of the new setpoints already is not theirs
    idf.newidfobject(FANGER, Name='Fanger Setpoint ALL')
    assert _convert(idf) == (ZONES, [])
    [thermostat] = idf.idfobjects[COMFORT]
    assert (thermostat.Zone_or_ZoneList_Name, thermostat.Thermal_Comfort_Control_1_Name) \
        == ('ALL', 'Fanger Setpoint ALL 2')


def test_nothing_changes_if_it_cannot_be_done(idf):
    idf.newidfobject('DemandManager:Thermostats', Name='Peaks', Thermostat_1_Name='BLOCK1:ZONE1 THERMOSTAT')
    before = _values(idf)
    with pytest.raises(ValueError, match=r"The DemandManager:Thermostats object 'Peaks' resets the setpoints of the "
                                         r"thermostats \['BLOCK1:ZONE1 THERMOSTAT'\], which "
                                         r"convert_standard_to_comfort_thermostats\(\) replaces with thermal comfort"):
        _convert(idf)
    assert _values(idf) == before
    # A People object without an empty field for the Fanger model
    idf.removeidfobject(idf.idfobjects['DemandManager:Thermostats'][0])
    people = idf.idfobjects['People'][0]
    for field in [field for field in people.fieldnames if field.startswith('Thermal_Comfort_Model_')]:
        people[field] = 'Pierce'
    before = _values(idf)
    with pytest.raises(ValueError):
        _convert(idf)
    assert _values(idf) == before


def test_a_warning_names_the_schedules_that_the_model_has_not(idf):
    converted, messages = _convert(idf, ('pmv HEATING', 'My schedule', 'Another'))
    assert converted == ZONES
    assert messages == ["The model has not the schedules ['My schedule', 'Another'] of the thermal comfort "
                        "thermostats: add them before simulating it, or EnergyPlus stops."]


@pytest.mark.skipif(not EPW.exists(), reason='needs the weather file of the repository')
def test_energyplus_keeps_the_pmv_between_the_schedules(idf, tmp_path):
    from accim.sim.accis import units_from_table

    # One thermostat for a list of the two zones
    first, second = idf.idfobjects['ZoneControl:Thermostat']
    idf.newidfobject('ZoneList', Name='All', Zone_1_Name=ZONES[0], Zone_2_Name=ZONES[1])
    first.Zone_or_ZoneList_Name = 'All'
    [operative] = [control for control in idf.idfobjects['ZoneControl:Thermostat:OperativeTemperature']
                   if control.Thermostat_Name == second.Name]
    for obj in (operative, second):
        idf.removeidfobject(obj)
    assert _convert(idf) == (ZONES, [])
    period = idf.idfobjects['RunPeriod'][0]
    period.Begin_Month, period.Begin_Day_of_Month, period.End_Month, period.End_Day_of_Month = 7, 15, 7, 15
    idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name='Zone Thermal Comfort Fanger Model PMV',
                     Reporting_Frequency='Timestep')
    with units_from_table():
        idf.saveas(str(tmp_path / 'run.idf'))
    executable = next(path for path in (IDD_25_1.parent / 'energyplus.exe', IDD_25_1.parent / 'energyplus')
                      if path.exists())
    done = subprocess.run([str(executable), '-r', '-w', str(EPW), '-d', str(tmp_path / 'out'),
                           str(tmp_path / 'run.idf')], capture_output=True, text=True, cwd=str(tmp_path))
    assert done.returncode == 0, (tmp_path / 'out' / 'eplusout.err').read_text(errors='replace')[-3000:]
    results = pd.read_csv(tmp_path / 'out' / 'eplusout.csv')
    pmv = results[[column for column in results if 'Fanger Model PMV' in column]].dropna()
    # The two zones are occupied all day: cooled to 0.5 (more than 0.52 in a few timesteps, as the gains change)
    assert pmv.shape[1] == 2 and len(pmv) == 144
    assert (pmv.quantile(0.95) < 0.52).all() and (pmv.max() < 0.6).all()
    assert (pmv.max() > 0.48).all() and (pmv.min() > -0.5).all()
