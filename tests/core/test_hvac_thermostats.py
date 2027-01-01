"""Tests of :mod:`accim.sim.hvac.thermostats` and of what replaces the thermostats of a model: the VRF systems of accim,
the setpoints based on the PMV and ``convert_standard_to_comfort_thermostats`` (since 2026-12-26):

- the objects that name a thermostat that they replace: its controls go with it, a demand manager is an error before
  anything changes, and a fault gets a warning (before, EnergyPlus stopped or ignored them without a word);
- the staged thermostats, whose setpoints EnergyPlus gives to their zones instead of those of the VRF systems;
- the thermostats of thermal comfort that are accim's own, and those of a ZoneList;
- the idle thermostats of the zones with HVAC equipment and without a thermostat, without which EnergyPlus 25.1 stops
  at random with the operative temperature control of the other zones (11 of 24 simulations of four models on
  2026-12-26, and none of 24 with them; the results of the others are exactly the same)."""
import subprocess
import warnings

import pandas as pd
import pytest

from accim.energyplus import find_energyplus
from accim.sim.hvac import thermostats as th

from .golden_master import runner
from .test_comfort_hooks import EPW, IDD_25_1, needs_idd
from .test_pmv_index import _model as _sample

pytestmark = needs_idd

OPERATIVE = 'ZoneControl:Thermostat:OperativeTemperature'
HUMIDITY = 'ZoneControl:Thermostat:TemperatureAndHumidity'
DUAL = 'ThermostatSetpoint:DualSetpoint'
ZONES = ['Block1:Zone2', 'Block1:Zone1']
SCHEDULES = {'PMV heating': -0.5, 'PMV cooling': 0.5, 'Comfort control': 4}
ACCIS = dict(output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
             setpoint_type='temperature', verbose=False)


def _ptac(tmp_path):
    """The model with PTACs of the golden master: two zones with a thermostat and an operative temperature control,
    and a third one without HVAC systems or occupants. Its thermostats have other names than those of accim."""
    from accim.sim.accis import load_idf

    idf = load_idf(runner.copy_input_model('exptac', tmp_path))
    names = {}
    for thermostat in idf.idfobjects[th.THERMOSTAT]:
        names[str(thermostat.Name).upper()] = f'T {str(thermostat.Zone_or_ZoneList_Name).split(":")[1]}'
        thermostat.Name = names[str(thermostat.Name).upper()]
    for control in idf.idfobjects[OPERATIVE]:
        control.Thermostat_Name = names[str(control.Thermostat_Name).upper()]
    for name, value in SCHEDULES.items():
        idf.newidfobject('Schedule:Constant', Name=name, Hourly_Value=value)
    return idf


def _apply(idf, flow):
    """One of the functions that replace the thermostats; the messages of its warnings."""
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf
    from accim.utils import convert_standard_to_comfort_thermostats

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        if flow == 'vrf':
            apmv.add_vrf_system(idf, verbose=False)
        elif flow == 'pmv':
            apmv.apply_pmv_setpoints(idf, verbose=False)
        elif flow == 'conversion':
            convert_standard_to_comfort_thermostats(idf, *SCHEDULES)
        elif flow == 'vrf_ac':
            add_accis_to_idf(idf, script_type='vrf_ac', supply_air_temp_input_method='temperature difference', **ACCIS)
        else:
            add_accis_to_idf(idf, script_type=flow, **ACCIS)
    return [str(warning.message) for warning in caught if warning.category is UserWarning]


def _values(idf):
    """The values of the objects of a model by their type, in any order: the idle thermostats are taken away and
    given again, so theirs are the last ones."""
    return {key: sorted(str(list(obj.fieldvalues)) for obj in objects)
            for key, objects in idf.idfobjects.items() if objects}


def _names(idf, object_type):
    return [str(obj.Name) for obj in idf.idfobjects[object_type]]


def _without_occupants(idf, zone):
    [people] = [people for people in idf.idfobjects['People'] if zone in people.fieldvalues]
    idf.removeidfobject(people)


# ----------------------------------------------------------------------------------------------------------
# What names a thermostat
# ----------------------------------------------------------------------------------------------------------

def _thermostat_of_a_list(idf):
    """One thermostat for both zones, of a ZoneList, with its operative temperature control."""
    idf.newidfobject('ZoneList', Name='Both', Zone_1_Name=ZONES[0], Zone_2_Name=ZONES[1])
    first, second = idf.idfobjects[th.THERMOSTAT]
    first.Name, first.Zone_or_ZoneList_Name = 'T', 'both'
    idf.removeidfobject(second)
    keep, other = idf.idfobjects[OPERATIVE]
    keep.Thermostat_Name = 'T'
    idf.removeidfobject(other)
    return first


def test_the_names_and_the_zones_of_a_thermostat(tmp_path):
    idf = _ptac(tmp_path)
    assert th.thermostat_names(idf, idf.idfobjects[th.THERMOSTAT]) == {'T ZONE2', 'T ZONE1'}
    assert th.zones_with_thermostats(idf) == ZONES
    thermostat = _thermostat_of_a_list(idf)
    lists = th.zone_lists(idf)
    assert lists == {'BOTH': ZONES} and th.zones_of(thermostat, lists) == ZONES
    # EnergyPlus gives the thermostat of a list one name per zone, with which other objects can name it
    assert th.thermostat_names(idf, [thermostat]) == {'T', 'BLOCK1:ZONE2 T', 'BLOCK1:ZONE1 T'}
    assert th.zones_with_thermostats(idf) == ZONES


@pytest.mark.parametrize('flow', ['vrf', 'vrf_ac', 'pmv', 'conversion'])
@pytest.mark.parametrize('of_a_list', [False, True], ids=['zones', 'zone list'])
def test_a_demand_manager_of_a_replaced_thermostat_is_an_error_before_anything_changes(tmp_path, flow, of_a_list):
    idf = _ptac(tmp_path)
    if of_a_list:
        _thermostat_of_a_list(idf)
    named = f'{ZONES[1]} T' if of_a_list else 'T Zone1'
    idf.newidfobject('DemandManager:Thermostats', Name='DM', Reset_Control='Fixed', Selection_Control='All',
                     Maximum_Heating_Setpoint_Reset=19, Maximum_Cooling_Setpoint_Reset=26, Thermostat_1_Name=named)
    before = _values(idf)
    if flow == 'pmv' and of_a_list:
        # The setpoints leave the thermostat of the list in the model, beside the new ones: nothing to stop for
        _apply(idf, flow)
        assert _names(idf, th.THERMOSTAT) == ['T']
        return
    with pytest.raises(ValueError, match=rf"The DemandManager:Thermostats object 'DM' resets the setpoints of the "
                                         rf"thermostats \['{named}'\], which .* EnergyPlus would stop with it"):
        _apply(idf, flow)
    assert _values(idf) == before


def test_the_existing_hvac_systems_keep_the_demand_managers(tmp_path):
    idf = _ptac(tmp_path)
    idf.newidfobject('DemandManager:Thermostats', Name='DM', Reset_Control='Fixed', Selection_Control='All',
                     Maximum_Heating_Setpoint_Reset=19, Maximum_Cooling_Setpoint_Reset=26, Thermostat_1_Name='T Zone1')
    _apply(idf, 'ex_ac')
    assert _names(idf, 'DemandManager:Thermostats') == ['DM'] and _names(idf, th.THERMOSTAT) == ['T Zone2', 'T Zone1']


@pytest.mark.parametrize('flow', ['vrf', 'vrf_ac'])
def test_the_controls_of_the_thermostats_that_the_vrf_systems_replace(tmp_path, flow):
    # The operative temperature controls of the model named thermostats that were not there any more, and EnergyPlus
    # stopped
    idf = _ptac(tmp_path)
    idf.newidfobject(HUMIDITY, Thermostat_Name='T Zone1')
    idf.newidfobject('FaultModel:ThermostatOffset', Name='Offset', Thermostat_Name='t zone2')
    messages = _apply(idf, flow)
    thermostats = [f'{zone} Thermostat' for zone in ZONES]
    assert _names(idf, th.THERMOSTAT) == thermostats and not idf.idfobjects[HUMIDITY]
    # The thermostats of the VRF systems have their own ones with the setpoint temperatures
    assert [str(control.Thermostat_Name) for control in idf.idfobjects[OPERATIVE]] \
        == (thermostats if flow == 'vrf_ac' else [])
    [message] = [message for message in messages if 'no longer act' in message]
    assert f"the {HUMIDITY} object of 'T Zone1', removed" in message
    assert "the FaultModel:ThermostatOffset object 'Offset' of 't zone2', which EnergyPlus ignores" in message
    assert OPERATIVE not in message


# ----------------------------------------------------------------------------------------------------------
# The staged thermostats
# ----------------------------------------------------------------------------------------------------------

def _staged(idf, zone):
    for name, value in (('Staged heating', 15), ('Staged cooling', 32)):
        if name not in _names(idf, 'Schedule:Constant'):
            idf.newidfobject('Schedule:Constant', Name=name, Hourly_Value=value)
    idf.newidfobject(th.STAGED_THERMOSTAT, Name=f'Staged {zone}', Zone_or_ZoneList_Name=zone,
                     Number_of_Heating_Stages=1, Heating_Temperature_Setpoint_Schedule_Name='Staged heating',
                     Heating_Throttling_Temperature_Range=1, Stage_1_Heating_Temperature_Offset=-0.5,
                     Number_of_Cooling_Stages=1, Cooling_Temperature_Setpoint_Base_Schedule_Name='Staged cooling',
                     Cooling_Throttling_Temperature_Range=1, Stage_1_Cooling_Temperature_Offset=0.5)


def test_the_staged_thermostats_of_the_model(tmp_path):
    # With them, the zones of the sample model with the VRF systems of accim had a cooling setpoint of 32 °C, theirs,
    # in two days of July in Seville
    for flow in ('vrf', 'vrf_ac'):
        (tmp_path / flow).mkdir()
        idf = _sample(tmp_path / flow)
        _staged(idf, ZONES[0])
        _apply(idf, flow)
        assert not idf.idfobjects[th.STAGED_THERMOSTAT]
        assert _names(idf, th.THERMOSTAT) == [f'{zone} Thermostat' for zone in ZONES]
    # The setpoints of the PMV keep the HVAC systems of the model, which those thermostats control
    idf = _ptac(tmp_path)
    _staged(idf, ZONES[1])
    [message] = [message for message in _apply(idf, 'pmv') if 'staged thermostats' in message]
    assert f"['Staged {ZONES[1]}']" in message and 'which EnergyPlus takes instead of those of these setpoints' in message
    assert _names(idf, th.STAGED_THERMOSTAT) == [f'Staged {ZONES[1]}']
    # EnergyPlus sizes the HVAC systems of a zone whose only thermostat is one of them
    for object_type in (th.THERMOSTAT, th.COMFORT_THERMOSTAT):
        idf.removeallidfobjects(object_type)
    assert th.zones_with_thermostats(idf) == [ZONES[1]]


# ----------------------------------------------------------------------------------------------------------
# The thermostats of thermal comfort
# ----------------------------------------------------------------------------------------------------------

def test_the_thermal_comfort_thermostats_of_accim_are_told_apart(tmp_path):
    idf = _sample(tmp_path)
    _apply(idf, 'vrf')
    own = idf.idfobjects[th.COMFORT_THERMOSTAT]
    assert _names(idf, th.COMFORT_THERMOSTAT) == [f'{zone} Comfort Control' for zone in ZONES]
    assert all(th.is_own_comfort_thermostat(idf, thermostat) for thermostat in own)
    # With the setpoints of the PMV, whose schedules they follow, too
    _apply(idf, 'pmv')
    assert all(th.is_own_comfort_thermostat(idf, thermostat) for thermostat in own)
    # One of the model with the same name and other setpoints is not; nor is that of a ZoneList
    first, second = own
    first.Thermal_Comfort_Control_1_Name = 'Setpoints of the model'
    idf.newidfobject('ZoneList', Name='Both', Zone_1_Name=ZONES[0], Zone_2_Name=ZONES[1])
    second.Zone_or_ZoneList_Name, second.Name = 'Both', 'Both Comfort Control'
    assert not any(th.is_own_comfort_thermostat(idf, thermostat) for thermostat in own)


def _comfort_thermostat(idf, name, zone, setpoints='Own setpoints'):
    if setpoints not in _names(idf, th.FANGER_DUAL_SETPOINT):
        idf.newidfobject(th.FANGER_DUAL_SETPOINT, Name=setpoints,
                         Fanger_Thermal_Comfort_Heating_Schedule_Name='PMV heating',
                         Fanger_Thermal_Comfort_Cooling_Schedule_Name='PMV cooling')
    return idf.newidfobject(th.COMFORT_THERMOSTAT, Name=name, Zone_or_ZoneList_Name=zone,
                            Averaging_Method='PeopleAverage',
                            Thermal_Comfort_Control_Type_Schedule_Name='Comfort control',
                            Thermal_Comfort_Control_1_Object_Type=th.FANGER_DUAL_SETPOINT,
                            Thermal_Comfort_Control_1_Name=setpoints)


def test_the_setpoints_of_the_pmv_and_the_thermal_comfort_thermostat_of_a_zone_list(tmp_path):
    # Each zone got a second one, with which EnergyPlus stops ("field previously assigned")
    idf = _ptac(tmp_path)
    idf.newidfobject('ZoneList', Name='Both', Zone_1_Name=ZONES[0], Zone_2_Name=ZONES[1])
    _comfort_thermostat(idf, 'Comfort', 'Both')
    _apply(idf, 'pmv')
    thermostats = idf.idfobjects[th.COMFORT_THERMOSTAT]
    assert [(str(t.Name), str(t.Zone_or_ZoneList_Name)) for t in thermostats] \
        == [(f'{zone} Comfort', zone) for zone in ZONES]
    # Each one with its own setpoints: both followed those of the last zone with a shared object
    setpoints = {str(s.Name): str(s.Fanger_Thermal_Comfort_Heating_Schedule_Name)
                 for s in idf.idfobjects[th.FANGER_DUAL_SETPOINT]}
    assert [setpoints[t.Thermal_Comfort_Control_1_Name] for t in thermostats] == [f'PMV_H_SP_{zone}' for zone in ZONES]


def test_two_zones_whose_thermal_comfort_thermostats_share_a_setpoint_object_get_one_each(tmp_path):
    # Both zones followed the setpoints and the occupants of the last one, without a word (until 2026-12-26)
    idf = _ptac(tmp_path)
    shared = [_comfort_thermostat(idf, f'Comfort {zone}', zone).Thermal_Comfort_Control_1_Name for zone in ZONES]
    assert len(set(shared)) == 1
    _apply(idf, 'pmv')
    named = [thermostat.Thermal_Comfort_Control_1_Name for thermostat in idf.idfobjects[th.COMFORT_THERMOSTAT]]
    assert len(set(named)) == 2
    for zone, name in zip(ZONES, named):
        setpoints = idf.getobject(th.FANGER_DUAL_SETPOINT, name)
        assert setpoints.fieldvalues[2:4] == [f'PMV_H_SP_{zone}', f'PMV_C_SP_{zone}']


def test_the_setpoints_of_the_pmv_are_the_only_control_of_a_thermal_comfort_thermostat(tmp_path):
    idf = _ptac(tmp_path)
    for zone in ZONES:
        thermostat = _comfort_thermostat(idf, f'Comfort {zone}', zone)
        thermostat.Thermal_Comfort_Control_4_Object_Type = th.FANGER_DUAL_SETPOINT
        thermostat.Thermal_Comfort_Control_4_Name = 'Own setpoints'
        thermostat.Thermal_Comfort_Control_1_Object_Type = 'ThermostatSetpoint:ThermalComfort:Fanger:SingleHeating'
    _apply(idf, 'pmv')
    for zone, thermostat in zip(ZONES, idf.idfobjects[th.COMFORT_THERMOSTAT]):
        # Without empty fields after it, with which EnergyPlus stops
        assert thermostat.fieldvalues[-2] == th.FANGER_DUAL_SETPOINT
        assert thermostat.fieldnames[len(thermostat.fieldvalues) - 1] == 'Thermal_Comfort_Control_1_Name'
        [setpoint] = [s for s in idf.idfobjects[th.FANGER_DUAL_SETPOINT] if s.Name == thermostat.fieldvalues[-1]]
        assert setpoint.Fanger_Thermal_Comfort_Cooling_Schedule_Name == f'PMV_C_SP_{zone}'


@pytest.mark.parametrize('script_type', ['ex_ac', 'ex_mm'])
def test_the_zones_with_only_a_thermal_comfort_thermostat_get_one_of_temperature(tmp_path, script_type):
    # The ACCIS took their only thermostat away, and nothing asked their HVAC systems for heating or cooling
    idf = _ptac(tmp_path)
    for object_type in (th.THERMOSTAT, OPERATIVE):
        idf.removeallidfobjects(object_type)
    for zone in ZONES:
        _comfort_thermostat(idf, f'Comfort {zone}', zone)
    [message] = [message for message in _apply(idf, script_type) if 'have been removed' in message]
    assert f"The zones '{ZONES[0]}', '{ZONES[1]}', which had no other thermostat, have got one" in message
    assert not idf.idfobjects[th.COMFORT_THERMOSTAT]
    names = [f'{zone} Thermostat' for zone in ZONES]
    assert _names(idf, th.THERMOSTAT) == [str(c.Thermostat_Name) for c in idf.idfobjects[OPERATIVE]] == names
    schedules = {str(d.Name): str(d.Cooling_Setpoint_Temperature_Schedule_Name) for d in idf.idfobjects[DUAL]}
    for zone, thermostat in zip(ZONES, idf.idfobjects[th.THERMOSTAT]):
        assert schedules[thermostat.Control_1_Name] == f'ACST_Sch_{zone.replace(":", "_")}'


def test_the_averages_of_the_building_have_the_zones_that_get_their_thermostat_in_the_call(tmp_path):
    """They were those of the zones that had one before: the same call on its own output averaged the others too (the
    third review of 2026-12-26)."""
    from accim.sim.accis import add_accis_to_idf

    idf = _ptac(tmp_path)
    for object_type in (th.THERMOSTAT, OPERATIVE):
        [obj] = [o for o in idf.idfobjects[object_type] if 'T Zone1' in o.fieldvalues]
        idf.removeidfobject(obj)
    _comfort_thermostat(idf, 'Comfort', ZONES[1])
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        model = add_accis_to_idf(idf, script_type='ex_ac', add_building_averages=True, **ACCIS)
    assert model.zones_orig == [zone.upper() for zone in ZONES]
    program = idf.getobject('EnergyManagementSystem:Program', 'MakeOpTempBuildAvg')
    lines = [str(line).strip() for line in program.fieldvalues[2:] if str(line).strip()]
    assert 'set OpTempBuildAvgDen = 2' in lines
    sensors = {str(s.Name): str(s.OutputVariable_or_OutputMeter_Index_Key_Name).upper()
               for s in idf.idfobjects['EnergyManagementSystem:Sensor']}
    assert {sensors[name] for name in lines[0].partition(' = ')[2].split('+')} == {zone.upper() for zone in ZONES}


# ----------------------------------------------------------------------------------------------------------
# The idle thermostats
# ----------------------------------------------------------------------------------------------------------

def _extractor(idf, zone='Block1:Zone3'):
    """An extractor fan, the only HVAC equipment of a zone without a thermostat (a toilet, for instance), in the model
    without its AirflowNetwork, which would need it too."""
    for object_type in list(idf.idfobjects):
        if object_type.upper().startswith('AIRFLOWNETWORK'):
            for obj in list(idf.idfobjects[object_type]):
                idf.removeidfobject(obj)
    idf.newidfobject('Schedule:Constant', Name='Always', Hourly_Value=1)
    idf.newidfobject('Fan:ZoneExhaust', Name='Extractor', Availability_Schedule_Name='Always', Fan_Total_Efficiency=0.5,
                     Pressure_Rise=100, Maximum_Flow_Rate=0.02, Air_Inlet_Node_Name='Extractor inlet',
                     Air_Outlet_Node_Name='Extractor outlet')
    idf.newidfobject('ZoneHVAC:EquipmentList', Name='Extractor list', Zone_Equipment_1_Object_Type='Fan:ZoneExhaust',
                     Zone_Equipment_1_Name='Extractor', Zone_Equipment_1_Cooling_Sequence=1,
                     Zone_Equipment_1_Heating_or_NoLoad_Sequence=1)
    idf.newidfobject('ZoneHVAC:EquipmentConnections', Zone_Name=zone, Zone_Air_Node_Name='Extractor zone',
                     Zone_Conditioning_Equipment_List_Name='Extractor list',
                     Zone_Air_Exhaust_Node_or_NodeList_Name='Extractor inlet')


def _idle(idf):
    return [str(t.Zone_or_ZoneList_Name) for t in idf.idfobjects[th.THERMOSTAT] if th.is_idle_thermostat(t)]


@pytest.mark.parametrize('script_type', ['ex_ac', 'ex_mm'])
def test_the_accis_gives_an_idle_thermostat_to_a_zone_with_equipment_and_without_one(tmp_path, script_type):
    from accim.sim.accis import load_idf, units_from_table

    idf = _ptac(tmp_path)
    _extractor(idf)
    _apply(idf, script_type)
    assert _idle(idf) == ['Block1:Zone3']
    [thermostat] = [t for t in idf.idfobjects[th.THERMOSTAT] if th.is_idle_thermostat(t)]
    assert thermostat.Name == 'Block1:Zone3 Idle Thermostat'
    # It controls nothing: the control type 0 in every day but those of a type that no day of the model has, since
    # EnergyPlus reports a schedule of zeros as a severe error, and setpoints that no temperature reaches in them
    schedule = idf.getobject('Schedule:Compact', thermostat.Control_Type_Schedule_Name)
    assert schedule.fieldvalues[2:] == ['Any Number', 'Through: 12/31', 'For: CustomDay2', 'Until: 24:00', 4,
                                        'For: AllOtherDays', 'Until: 24:00', 0]
    setpoints = idf.getobject(DUAL, thermostat.Control_1_Name)
    assert [idf.getobject('Schedule:Compact', name).fieldvalues[-1] for name in setpoints.fieldvalues[2:4]] == [-100, 100]
    # It has no operative temperature control, and nothing takes its zone for one with a thermostat
    assert len(idf.idfobjects[OPERATIVE]) == 2 and th.zones_with_thermostats(idf) == ZONES
    # The same model if the ACCIS is added again, and none in the VRF systems, which have a thermostat in each zone
    before = _values(idf)
    _apply(idf, script_type)
    assert _values(idf) == before
    if script_type == 'ex_ac':
        with units_from_table():
            idf.saveas(str(tmp_path / 'saved.idf'))
        idf = load_idf(tmp_path / 'saved.idf')
        _apply(idf, 'vrf_ac')
        assert not _idle(idf) and th.IDLE_CONTROL_SCHEDULE not in _names(idf, 'Schedule:Compact')


def test_the_models_that_do_not_need_idle_thermostats_do_not_get_them(tmp_path):
    # Without an operative temperature control, EnergyPlus does not read the thermostats of all the zones
    idf = _ptac(tmp_path)
    _extractor(idf)
    idf.removeallidfobjects(OPERATIVE)
    before = _values(idf)
    assert th.give_idle_thermostats(idf) == [] and _values(idf) == before
    # Nor do those whose zones with HVAC equipment have a thermostat, their own or that of a ZoneList
    idf.newidfobject(OPERATIVE, Thermostat_Name='T Zone1', Fixed_Radiative_Fraction=0.5)
    [thermostat] = [t for t in idf.idfobjects[th.THERMOSTAT] if t.Name == 'T Zone2']
    idf.newidfobject('ZoneList', Name='Others', Zone_1_Name=ZONES[0], Zone_2_Name='Block1:Zone3')
    thermostat.Zone_or_ZoneList_Name = 'OTHERS'
    before = _values(idf)
    assert th.give_idle_thermostats(idf) == [] and _values(idf) == before
    # Those that are not needed any more go, with their setpoints and schedules
    thermostat.Zone_or_ZoneList_Name = ZONES[0]
    before = _values(idf)
    assert th.give_idle_thermostats(idf) == ['Block1:Zone3'] == _idle(idf)
    added = _values(idf)
    assert th.give_idle_thermostats(idf) == ['Block1:Zone3'] and _values(idf) == added
    th.remove_idle_thermostats(idf)
    assert _values(idf) == before


@pytest.mark.parametrize('flow', ['pmv', 'conversion'])
def test_the_zones_with_a_new_thermal_comfort_thermostat_get_an_idle_one(tmp_path, flow):
    # One zone has no occupants, and keeps its thermostat with its operative temperature control: the other one is left
    # without a thermostat of temperature
    idf = _ptac(tmp_path)
    _without_occupants(idf, ZONES[0])
    _apply(idf, flow)
    [thermostat] = idf.idfobjects[th.COMFORT_THERMOSTAT]
    assert thermostat.Zone_or_ZoneList_Name == ZONES[1] and _idle(idf) == [ZONES[1]]
    assert _names(idf, th.THERMOSTAT) == ['T Zone2', f'{ZONES[1]} Idle Thermostat']
    assert set(th.zones_with_thermostats(idf)) == set(ZONES)
    # Again, the same (the conversion does not take it for a thermostat to convert)
    before = _values(idf)
    _apply(idf, flow)
    assert _values(idf) == before
    # With occupants in both zones, no operative temperature control is left
    (tmp_path / 'both').mkdir()
    idf = _ptac(tmp_path / 'both')
    _apply(idf, flow)
    assert not idf.idfobjects[OPERATIVE] and not idf.idfobjects[th.THERMOSTAT]


def test_set_operative_temp_control_gives_them_too(tmp_path, capsys):
    from accim.utils.editing import set_operative_temp_control

    idf = _ptac(tmp_path)
    _extractor(idf)
    idf.removeallidfobjects(OPERATIVE)
    for _ in range(2):
        set_operative_temp_control(idf_object=idf)
        assert [str(c.Thermostat_Name) for c in idf.idfobjects[OPERATIVE]] == ['T Zone2', 'T Zone1']
        assert _idle(idf) == ['Block1:Zone3']


@pytest.mark.skipif(find_energyplus('25.1', required=False) is None or not EPW.exists(),
                    reason='needs EnergyPlus 25.1 and the weather file of the repository')
def test_energyplus_takes_the_idle_thermostats(tmp_path):
    """A July day in Seville of the model whose third zone only has an extractor fan: the control type of that zone is
    0, as without a thermostat, and the others follow the setpoints of the ACCIS."""
    from accim.sim.accis import units_from_table

    idf = _ptac(tmp_path)
    _extractor(idf)
    _apply(idf, 'ex_ac')
    [period] = idf.idfobjects['RunPeriod']
    period.Begin_Month = period.End_Month = 7
    period.Begin_Day_of_Month = period.End_Day_of_Month = 8
    for variable in ('Zone Thermostat Control Type', 'Zone Thermostat Cooling Setpoint Temperature'):
        idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable, Reporting_Frequency='Hourly')
    with units_from_table():
        idf.saveas(str(tmp_path / 'run.idf'))
    executable = next(IDD_25_1.parent.glob('energyplus*'))
    done = subprocess.run([str(executable), '-r', '-w', str(EPW), '-d', str(tmp_path / 'out'), str(tmp_path / 'run.idf')],
                          capture_output=True, text=True, cwd=str(tmp_path), stdin=subprocess.DEVNULL)
    errors = (tmp_path / 'out' / 'eplusout.err').read_text(errors='replace')
    assert done.returncode == 0 and '** Severe' not in errors, errors[-3000:]
    table = pd.read_csv(tmp_path / 'out' / 'eplusout.csv')
    controls = {column.split(':Zone Thermostat')[0]: set(table[column]) for column in table.columns
                if 'Thermostat Control Type' in column}
    assert controls == {'BLOCK1:ZONE3': {0}, 'BLOCK1:ZONE2': {4}, 'BLOCK1:ZONE1': {4}}
