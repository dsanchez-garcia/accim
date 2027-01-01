"""The thermostats, schedules, averages and equipment of the zones (:mod:`accim.sim.hvac`), with models that the tests
read without EnergyPlus (``_eppy_idd.py``): until 2027-01-01 the tests of these modules needed its IDD, so those of
GitHub did not run them, and a setpoint schedule given to the wrong side or zone passed there."""
import warnings
from types import SimpleNamespace

import pytest

from ._eppy_idd import accis_model, new_model

ON, OFF = 'Until: 24:00,1', 'Until: 24:00,0'


def _by_days(schedule):
    """The value of each ``For:`` of a Schedule:Compact with one value a day."""
    values, days = {}, None
    for token in (token.strip() for field in schedule.fieldvalues[3:] for token in str(field).split(',')):
        if token.upper().startswith('FOR:'):
            days = token[4:].strip()
        elif token and not token.upper().startswith(('THROUGH', 'UNTIL')):
            values[days] = float(token)
    return values


# ----------------------------------------------------------------------------------------------------------
# The schedules
# ----------------------------------------------------------------------------------------------------------

def _days(idf):
    """Four schedules of a day, of the three types: working days at 1, free ones at 0, and those of the design days and
    of the summer with values that no other has."""
    idf.newidfobject('Schedule:Day:Hourly', Name='Work', **{f'Hour_{hour}': 1 for hour in range(1, 25)})
    idf.newidfobject('Schedule:Day:Interval', Name='Free', Interpolate_to_Timestep='No', Time_1='12:00',
                     Value_Until_Time_1=0, Time_2='24:00', Value_Until_Time_2=0)
    idf.newidfobject('Schedule:Day:List', Name='Design', Interpolate_to_Timestep='No', Minutes_per_Item=1440, Value_1=7)
    idf.newidfobject('Schedule:Day:List', Name='Summer', Interpolate_to_Timestep='No', Minutes_per_Item=1440, Value_1=3)


WEEK = ('Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday')


def test_the_values_of_a_schedule_year_are_those_of_all_its_days_but_the_design_days():
    from accim.sim.hvac.schedules import is_always_on, schedule_values

    idf = new_model()
    _days(idf)
    week = {f'{day}_ScheduleDay_Name': 'Work' for day in (*WEEK, 'CustomDay1', 'CustomDay2')}
    idf.newidfobject('Schedule:Week:Daily', Name='Winter week', Holiday_ScheduleDay_Name='Free',
                     SummerDesignDay_ScheduleDay_Name='Design', WinterDesignDay_ScheduleDay_Name='Design', **week)
    idf.newidfobject('Schedule:Week:Compact', Name='Summer week', DayType_List_1='For: Weekdays SummerDesignDay',
                     ScheduleDay_Name_1='Summer', DayType_List_2='For: WinterDesignDay', ScheduleDay_Name_2='Design',
                     DayType_List_3='For: AllOtherDays', ScheduleDay_Name_3='Work')
    idf.newidfobject('Schedule:Year', Name='Year', ScheduleWeek_Name_1='Winter week', Start_Month_1=1, Start_Day_1=1,
                     End_Month_1=6, End_Day_1=30)
    assert schedule_values(idf, 'YEAR') == {0, 1}                               # the holidays too
    assert is_always_on(idf, 'Year') is False                                   # with 1 on most of the days
    year = idf.getobject('Schedule:Year', 'Year')
    year.ScheduleWeek_Name_2, year.Start_Month_2, year.Start_Day_2 = 'Summer week', 7, 1
    year.End_Month_2, year.End_Day_2 = 12, 31
    assert schedule_values(idf, 'Year') == {0, 1, 3}                            # the second week, and its weekdays


def test_the_values_of_a_compact_schedule_and_the_systems_always_available():
    from accim.sim.hvac.schedules import is_always_on, schedule_values

    idf = new_model()
    for name, fields in (
            ('Weekdays', ('For: Weekdays SummerDesignDay', ON, 'For: AllOtherDays', OFF)),
            ('But the design days', ('For: SummerDesignDay WinterDesignDay', OFF, 'For: AllOtherDays', ON))):
        idf.newidfobject('Schedule:Compact', Name=name, **{
            f'Field_{number}': field for number, field in enumerate(('Through: 12/31', *fields), start=1)})
    assert schedule_values(idf, 'Weekdays') == {0, 1}
    assert is_always_on(idf, 'Weekdays') is False
    assert is_always_on(idf, 'But the design days') is True
    assert is_always_on(idf, '') is True                                        # EnergyPlus takes none as always 1


def test_a_schedule_of_the_model_with_the_name_of_one_of_accim():
    from accim.sim.hvac.schedules import give_schedule

    idf = new_model()
    fields = ('Through: 12/31', 'For: AllDays', ON)
    assert give_schedule(idf, 'Own', *fields) is True
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        assert give_schedule(idf, 'OWN', *fields) is False                      # the same values
        assert give_schedule(idf, 'Own', 'Through: 12/31', 'For: AllDays', OFF, any_values=True) is False
    with pytest.warns(UserWarning, match=r'takes the values 1 .* that is always 0\.'):
        give_schedule(idf, 'Own', 'Through: 12/31', 'For: AllDays', OFF)
    assert len(idf.idfobjects['Schedule:Compact']) == 1


def test_the_schedules_of_the_design_days_and_of_the_operative_temperature():
    from accim.sim.hvac import schedules

    model = SimpleNamespace(idf=new_model(), log=lambda *lines: None)
    schedules.add_design_day_schedule(model)
    schedules.add_radiative_fraction_schedule(model)
    design_days, radiative = (_by_days(model.idf.getobject('Schedule:Compact', name)) for name in (
        schedules.DESIGN_DAY_SCHEDULE, schedules.RADIATIVE_FRACTION_SCHEDULE))
    assert design_days == {'SummerDesignDay WinterDesignDay': 1, 'AllOtherDays': 0}
    # The thermostats control the operative temperature (half of it radiant) in the run periods, and the air temperature
    # in the sizing calculations
    assert radiative == {'SummerDesignDay WinterDesignDay': 0, 'AllOtherDays': 0.5}


# ----------------------------------------------------------------------------------------------------------
# The thermostats
# ----------------------------------------------------------------------------------------------------------

def _three_zones():
    """Three zones with equipment; the thermostat of the first two is of their list, with its operative temperature
    control, and the third one has none."""
    idf = new_model()
    for zone in 'ABC':
        idf.newidfobject('Zone', Name=f'Zone {zone}')
        idf.newidfobject('ZoneHVAC:EquipmentConnections', Zone_Name=f'Zone {zone}',
                         Zone_Conditioning_Equipment_List_Name=f'Zone {zone} equipment')
    idf.newidfobject('ZoneList', Name='Offices', Zone_1_Name='Zone A', Zone_2_Name='Zone B')
    idf.newidfobject('ZoneControl:Thermostat', Name='Thermostat', Zone_or_ZoneList_Name='OFFICES')
    for name in ('Zone B Thermostat', 'Another'):
        idf.newidfobject('ZoneControl:Thermostat:OperativeTemperature', Thermostat_Name=name)
    return idf


def test_the_zones_without_a_thermostat_get_one_that_controls_nothing():
    from accim.sim.hvac.schedules import schedule_values
    from accim.sim.hvac.thermostats import give_idle_thermostats, is_idle_thermostat, zones_with_thermostats

    idf = _three_zones()
    assert zones_with_thermostats(idf) == ['Zone A', 'Zone B']
    assert give_idle_thermostats(idf) == ['Zone C']
    [idle] = [thermostat for thermostat in idf.idfobjects['ZoneControl:Thermostat'] if is_idle_thermostat(thermostat)]
    assert idle.Zone_or_ZoneList_Name == 'Zone C'
    assert zones_with_thermostats(idf) == ['Zone A', 'Zone B']                  # it does not condition its zone
    # No control (0) on all the days but those of a type that no run period has, and setpoints that nothing reaches
    assert _by_days(idf.getobject('Schedule:Compact', idle.Control_Type_Schedule_Name)) == {
        'CustomDay2': 4, 'AllOtherDays': 0}
    setpoints = idf.getobject('ThermostatSetpoint:DualSetpoint', idle.Control_1_Name)
    assert schedule_values(idf, setpoints.Heating_Setpoint_Temperature_Schedule_Name) == {-100}
    assert schedule_values(idf, setpoints.Cooling_Setpoint_Temperature_Schedule_Name) == {100}


def test_the_zones_of_the_templates_with_a_thermostat():
    from accim.sim.hvac.thermostats import zones_with_thermostats

    idf = _three_zones()
    idf.newidfobject('HVACTemplate:Zone:IdealLoadsAirSystem', Zone_Name='Zone C', Template_Thermostat_Name='All')
    idf.newidfobject('HVACTemplate:Zone:IdealLoadsAirSystem', Zone_Name='Zone D', Template_Thermostat_Name='')
    assert zones_with_thermostats(idf) == ['Zone A', 'Zone B', 'Zone C']


def test_the_names_of_the_thermostat_of_a_list_are_those_that_energyplus_gives_it():
    from accim.sim.hvac.thermostats import check_demand_managers, remove_controls, thermostat_names

    idf = _three_zones()
    names = thermostat_names(idf, idf.idfobjects['ZoneControl:Thermostat'])
    assert names == {'THERMOSTAT', 'ZONE A THERMOSTAT', 'ZONE B THERMOSTAT'}
    idf.newidfobject('DemandManager:Thermostats', Name='Demand', Thermostat_1_Name='Zone A Thermostat')
    with pytest.raises(ValueError, match=r"\['Zone A Thermostat'\]"):
        check_demand_managers(idf, names, 'are replaced')
    assert [name for _, name in remove_controls(idf, names)] == ['Zone B Thermostat']
    assert [control.Thermostat_Name for control in idf.idfobjects['ZoneControl:Thermostat:OperativeTemperature']] == [
        'Another']


def test_the_comfort_thermostat_of_a_list_becomes_one_of_each_of_its_zones():
    from accim.sim.hvac.thermostats import split_comfort_thermostats

    idf = _three_zones()
    idf.newidfobject('ZoneControl:Thermostat:ThermalComfort', Name='Comfort', Zone_or_ZoneList_Name='Offices')
    assert split_comfort_thermostats(idf, ['Zone C']) == []
    assert split_comfort_thermostats(idf, ['ZONE A']) == ['Comfort']            # a zone of the list is enough
    assert [(thermostat.Name, thermostat.Zone_or_ZoneList_Name) for thermostat in
            idf.idfobjects['ZoneControl:Thermostat:ThermalComfort']] == [
        ('Zone A Comfort', 'Zone A'), ('Zone B Comfort', 'Zone B')]


# ----------------------------------------------------------------------------------------------------------
# The group of occupants that a thermal comfort thermostat follows
# ----------------------------------------------------------------------------------------------------------

def _box(idf, zone, length=5, width=4, height=3, **fields):
    """A zone that is a box of 5 m x 4 m, with its floor, one wall and its roof."""
    idf.newidfobject('Zone', Name=zone, **fields)
    for kind, corners in (('Floor', ((0, width, 0), (length, width, 0), (length, 0, 0), (0, 0, 0))),
                          ('Roof', ((0, 0, height), (length, 0, height), (length, width, height), (0, width, height))),
                          ('Wall', ((0, 0, height), (0, 0, 0), (length, 0, 0), (length, 0, height)))):
        surface = idf.newidfobject('BuildingSurface:Detailed', Name=f'{zone} {kind}', Surface_Type=kind, Zone_Name=zone,
                                   Number_of_Vertices=4)
        for number, corner in enumerate(corners, start=1):
            for axis, value in zip('XYZ', corner):
                surface[f'Vertex_{number}_{axis}coordinate'] = value


def test_the_thermostats_follow_the_group_with_the_most_occupants_of_each_zone():
    from accim.sim.hvac.comfort_averages import follow_one_group

    idf = new_model()
    _box(idf, 'Small')
    _box(idf, 'Large', Floor_Area=100)                                         # its own area, and not that of its floor
    idf.newidfobject('ZoneList', Name='Both', Zone_1_Name='Small', Zone_2_Name='Large')
    idf.newidfobject('People', Name='Visitors', Zone_or_ZoneList_Name='Both', Number_of_People=3)
    # A person each 10 m2: two in the first zone, and ten in the second one
    idf.newidfobject('People', Name='Staff', Zone_or_ZoneList_Name='Both', Number_of_People=0,
                     Number_of_People_Calculation_Method='Area/Person', Zone_Floor_Area_per_Person=10)
    for zone in ('Small', 'Large'):
        idf.newidfobject('ZoneControl:Thermostat:ThermalComfort', Name=f'{zone} comfort', Zone_or_ZoneList_Name=zone,
                         Averaging_Method='PeopleAverage')
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        assert follow_one_group(idf) == {}                                      # EnergyPlus 9.2 averages them well
    idf.idd_version = (22, 2, 0)                                                # the first version that does not
    with pytest.warns(UserWarning, match='the group with the most occupants'):
        assert follow_one_group(idf) == {'Small': 'Small Visitors', 'Large': 'Large Staff'}
    assert [(thermostat.Averaging_Method, thermostat.Specific_People_Name) for thermostat in
            idf.idfobjects['ZoneControl:Thermostat:ThermalComfort']] == [
        ('SpecificObject', 'Small Visitors'), ('SpecificObject', 'Large Staff')]


def test_the_occupants_of_a_zone_are_shared_by_its_spaces_by_their_area():
    from accim.sim.hvac.comfort_averages import _design_occupants

    people = SimpleNamespace(key='People', Number_of_People_Calculation_Method='People', Number_of_People=10)
    areas = {'ZONE': 50.0}, {'OFFICE': 40.0, 'HALL': 10.0}
    for space, assignment, occupants in (('Office', 'Zone', 8), ('Hall', 'ZoneList', 2), ('Hall', 'Space', 10)):
        group = dict(object=people, zone='Zone', space=space, assignment=assignment)
        assert _design_occupants(None, group, *areas, spaces=2) == pytest.approx(occupants)


# ----------------------------------------------------------------------------------------------------------
# The systems of the zones, which the VRF systems replace
# ----------------------------------------------------------------------------------------------------------

def _system():
    """An occupied zone with the outdoor unit of accim and another one, both with a terminal unit."""
    idf = new_model()
    _box(idf, 'Zone A')
    idf.newidfobject('People', Name='People', Zone_or_ZoneList_Name='Zone A', Number_of_People=1)
    idf.newidfobject('ZoneHVAC:EquipmentConnections', Zone_Name='Zone A', Zone_Conditioning_Equipment_List_Name='List',
                     Zone_Air_Inlet_Node_or_NodeList_Name='Supply nodes', Zone_Air_Node_Name='Zone node')
    idf.newidfobject('NodeList', Name='Supply nodes', Node_1_Name='Supply 1', Node_2_Name='Supply 2')
    idf.newidfobject('ZoneHVAC:EquipmentList', Name='List', Zone_Equipment_1_Object_Type='ZoneHVAC:WaterToAirHeatPump',
                     Zone_Equipment_1_Name='Unit')
    idf.newidfobject('ZoneHVAC:WaterToAirHeatPump', Name='Unit', Cooling_Coil_Name='Cooling coil',
                     Cooling_Coil_Object_Type='Coil:Cooling:WaterToAirHeatPump:EquationFit')
    idf.newidfobject('Coil:Cooling:WaterToAirHeatPump:EquationFit', Name='Cooling coil',
                     Water_Inlet_Node_Name='Water inlet', Water_Outlet_Node_Name='Water outlet')
    for name in ('VRF Outdoor Unit_Zone A', 'Outdoor unit of the model'):
        idf.newidfobject('AirConditioner:VariableRefrigerantFlow', Heat_Pump_Name=name)
    return idf


def test_the_systems_of_the_zones_are_those_that_their_lists_name_and_not_the_outdoor_units_of_accim():
    from accim.sim.hvac.zone_systems import node_lists, nodes_of, pointers, zone_systems

    idf = _system()
    assert {str(obj.fieldvalues[1]) for obj in zone_systems(idf)} == {
        'Unit', 'Cooling coil', 'Outdoor unit of the model'}
    connections, = idf.idfobjects['ZoneHVAC:EquipmentConnections']
    assert nodes_of(connections, node_lists(idf)) == {'SUPPLY 1', 'SUPPLY 2', 'ZONE NODE'}
    actuator = idf.newidfobject('EnergyManagementSystem:Actuator', Name='Act', Actuated_Component_Unique_Name='Unit')
    assert pointers(idf) == [(actuator, 'Unit')]


def test_an_object_is_named_with_its_type_only_if_the_field_before_has_one():
    from accim.sim.hvac.zone_systems import _named

    idf = new_model()
    unit = idf.newidfobject('ZoneHVAC:PackagedTerminalHeatPump', Name='Unit', Air_Inlet_Node_Name='Return',
                            Air_Outlet_Node_Name='Supply', Supply_Air_Fan_Object_Type='Fan:OnOff',
                            Supply_Air_Fan_Name='Fan')
    named = _named(idf, unit)
    assert ('FAN:ONOFF', 'FAN') in named and ('', 'SUPPLY') in named


@pytest.mark.parametrize('loop', ['PlantLoop', 'CondenserLoop', 'AirLoopHVAC'])
def test_a_model_whose_zones_are_on_a_loop_is_refused(loop):
    from accim.sim.hvac.zone_systems import check_loops

    idf = _system()
    check_loops(idf)
    idf.newidfobject('Branch', Name='Branch', Component_1_Name='Cooling coil',
                     Component_1_Object_Type='Coil:Cooling:WaterToAirHeatPump:EquationFit')
    idf.newidfobject('BranchList', Name='Branches', Branch_1_Name='Branch')
    check_loops(idf)
    lists = {'PlantLoop': 'Demand_Side_Branch_List_Name', 'CondenserLoop': 'Condenser_Demand_Side_Branch_List_Name',
             'AirLoopHVAC': 'Branch_List_Name'}
    idf.newidfobject(loop, Name='The loop', **{lists[loop]: 'Branches'})
    with pytest.raises(ValueError, match=f"cannot replace: {loop} 'The loop'"):
        check_loops(idf)


def test_what_controls_a_node_that_stays_stays():
    from accim.sim.hvac.zone_systems import controls_of_nodes, node_lists

    idf = _system()
    for name, nodes in (('Of the unit', 'Supply nodes'), ('Of a loop', 'Loop outlet')):
        idf.newidfobject('SetpointManager:Scheduled', Name=name, Setpoint_Node_or_NodeList_Name=nodes)
    for name, loop in (('Low temperature of the unit', ''), ('Low temperature of the loop', 'Loop')):
        idf.newidfobject('AvailabilityManager:LowTemperatureTurnOff', Name=name, Sensor_Node_Name='Supply 1')
        idf.newidfobject('AvailabilityManagerAssignmentList', Name=f'{name} list',
                         Availability_Manager_1_Object_Type='AvailabilityManager:LowTemperatureTurnOff',
                         Availability_Manager_1_Name=name)
        if loop:
            idf.newidfobject('PlantLoop', Name=loop, Availability_Manager_List_Name=f'{name} list')

    def controls(*gone):
        return {str(obj.fieldvalues[1]) for obj in controls_of_nodes(idf, set(gone), node_lists(idf))}

    of_the_unit = {'Low temperature of the unit', 'Low temperature of the unit list'}
    assert controls('SUPPLY 1') == of_the_unit                                  # a node of its list stays
    assert controls('SUPPLY 1', 'SUPPLY 2') == of_the_unit | {'Of the unit', 'Supply nodes'}


# ----------------------------------------------------------------------------------------------------------
# The VRF systems
# ----------------------------------------------------------------------------------------------------------

def _setpoints_of_the_zones(idf):
    """What the thermostat of each zone does: its control type, and the names of its two setpoint schedules."""
    from accim.sim.hvac.schedules import schedule_values

    found = {}
    for thermostat in idf.idfobjects['ZoneControl:Thermostat']:
        control = schedule_values(idf, thermostat.Control_Type_Schedule_Name)
        dual = idf.getobject(thermostat.Control_1_Object_Type, thermostat.Control_1_Name)
        found[thermostat.Zone_or_ZoneList_Name] = (control, dual.Heating_Setpoint_Temperature_Schedule_Name,
                                                   dual.Cooling_Setpoint_Temperature_Schedule_Name)
    return found


ZONES = {'Block1:Zone1': 'BLOCK1_ZONE1', 'Block1:Zone2': 'BLOCK1_ZONE2'}


@pytest.mark.parametrize('script_type', ['vrf_ac', 'vrf_mm', 'ex_ac', 'ex_mm'])
def test_the_thermostat_of_each_zone_follows_the_setpoints_of_that_zone(script_type):
    from accim.sim.hvac.schedules import schedule_values

    idf = accis_model(script_type)
    assert {zone: (control, heating.upper(), cooling.upper())
            for zone, (control, heating, cooling) in _setpoints_of_the_zones(idf).items()} == {
        # 4: two setpoints with a deadband between them
        zone: ({4}, f'AHST_SCH_{name}', f'ACST_SCH_{name}') for zone, name in ZONES.items()}
    for name in ZONES.values():                                                 # until the EMS gives the first ones
        assert schedule_values(idf, f'AHST_Sch_{name}') == {20} and schedule_values(idf, f'ACST_Sch_{name}') == {24}


def test_the_windows_of_the_vrf_systems_and_the_sensors_of_their_coils():
    idf = accis_model('vrf_mm')
    windows = [surface for surface in idf.idfobjects['AirflowNetwork:MultiZone:Surface']
               if surface.Surface_Name.endswith('_Win')]
    assert windows and {window.Ventilation_Control_Mode for window in windows} == {'Temperature'}
    sensors = {sensor.Name.upper(): (sensor.OutputVariable_or_OutputMeter_Index_Key_Name,
                                     sensor.OutputVariable_or_OutputMeter_Name)
               for sensor in idf.idfobjects['EnergyManagementSystem:Sensor']}
    for zone, name in ZONES.items():
        assert sensors[f'{name}_COOLCOIL'] == (f'{zone} VRF Indoor Unit DX Cooling Coil',
                                               'Cooling Coil Total Cooling Rate')
        assert sensors[f'{name}_HEATCOIL'] == (f'{zone} VRF Indoor Unit DX Heating Coil', 'Heating Coil Heating Rate')


def test_the_efficiencies_of_the_vrf_systems_and_their_limits_of_outdoor_temperature():
    idf = accis_model('vrf_ac', vrf_eer=3, vrf_cop=4)
    units = idf.idfobjects['AirConditioner:VariableRefrigerantFlow']
    assert [(unit.Gross_Rated_Cooling_COP, unit.Gross_Rated_Heating_COP) for unit in units] == [(3, 4)] * 2
    assert {(unit.Minimum_Outdoor_Temperature_in_Cooling_Mode, unit.Maximum_Outdoor_Temperature_in_Cooling_Mode,
             unit.Minimum_Outdoor_Temperature_in_Heating_Mode, unit.Maximum_Outdoor_Temperature_in_Heating_Mode)
            for unit in units} == {(-20, 80, -20, 80)}


def test_the_zones_and_the_node_lists_of_the_model_when_the_vrf_systems_replace_its_own():
    def prepare(idf):
        [people] = [people for people in idf.idfobjects['People'] if people.fieldvalues[2] == 'Block1:Zone2']
        idf.removeidfobject(people)
        for name in ('In use', 'Of nothing'):
            idf.newidfobject('NodeList', Name=name, Node_1_Name=f'{name} node')
        idf.newidfobject('SetpointManager:Scheduled', Name='Manager', Setpoint_Node_or_NodeList_Name='In use')

    with pytest.warns(UserWarning, match=r'These zones without occupants are left without the HVAC objects that they '
                                         r'had, so they are not conditioned: Block1:Zone2 \('):
        idf = accis_model('vrf_ac', prepare)
    names = [nodes.Name for nodes in idf.idfobjects['NodeList']]
    assert 'In use' in names and 'Of nothing' not in names
    assert [thermostat.Zone_or_ZoneList_Name for thermostat in idf.idfobjects['ZoneControl:Thermostat']] == [
        'Block1:Zone1']


def test_the_setpoints_of_the_pmv_of_the_vrf_systems():
    from accim.sim.hvac.schedules import schedule_values
    from accim.sim.hvac.vrf import set_pmv_setpoints

    idf = new_model()
    idf.newidfobject('ZoneControl:Thermostat:OperativeTemperature', Thermostat_Name='Zone A Thermostat')
    set_pmv_setpoints(SimpleNamespace(idf=idf, zones_orig=['Zone A'], log=lambda *lines: None))
    [thermostat] = idf.idfobjects['ZoneControl:Thermostat:ThermalComfort']
    setpoints = idf.getobject(thermostat.Thermal_Comfort_Control_1_Object_Type,
                              thermostat.Thermal_Comfort_Control_1_Name)
    assert schedule_values(idf, setpoints.Fanger_Thermal_Comfort_Heating_Schedule_Name) == {-0.5}
    assert schedule_values(idf, setpoints.Fanger_Thermal_Comfort_Cooling_Schedule_Name) == {0.5}
    assert len(idf.idfobjects['ZoneControl:Thermostat:OperativeTemperature']) == 0


# ----------------------------------------------------------------------------------------------------------
# The existing HVAC systems
# ----------------------------------------------------------------------------------------------------------

def _one_setpoint_object(idf):
    """Both thermostats with the same setpoint object, and more controls after it."""
    for thermostat in idf.idfobjects['ZoneControl:Thermostat']:
        thermostat.Control_1_Object_Type, thermostat.Control_1_Name = 'ThermostatSetpoint:DualSetpoint', 'Shared'
        for number in (2, 3, 4):
            thermostat[f'Control_{number}_Object_Type'] = 'ThermostatSetpoint:SingleHeating'
            thermostat[f'Control_{number}_Name'] = f'Heating {number}'
    idf.newidfobject('ThermostatSetpoint:DualSetpoint', Name='Shared')


def test_two_zones_that_share_a_setpoint_object_get_one_each():
    idf = accis_model('ex_ac', _one_setpoint_object)
    assert {zone: heating.upper() for zone, (_, heating, _) in _setpoints_of_the_zones(idf).items()} == {
        zone: f'AHST_SCH_{name}' for zone, name in ZONES.items()}
    for thermostat in idf.idfobjects['ZoneControl:Thermostat']:
        assert not any(str(thermostat[f'Control_{number}_{field}']).strip() for number in (2, 3, 4)
                       for field in ('Object_Type', 'Name'))


def test_the_thermostats_that_control_the_air_temperature_follow_the_setpoints_of_their_zones_too():
    idf = accis_model('ex_ac', existing_hvac_operative_temperature_control=False)
    assert {zone: (heating.upper(), cooling.upper())
            for zone, (_, heating, cooling) in _setpoints_of_the_zones(idf).items()} == {
        zone: (f'AHST_SCH_{name}', f'ACST_SCH_{name}') for zone, name in ZONES.items()}


def test_the_outdoor_temperature_limits_of_the_equipment_are_widened_and_never_narrowed():
    from accim.sim.hvac.existing import widen_outdoor_temperature_limits

    idf = new_model()
    limits = ('Minimum_Outdoor_Temperature_in_Cooling_Mode', 'Maximum_Outdoor_Temperature_in_Cooling_Mode')
    for name, values in (('Narrow', (-5, 43)), ('Wide', (-30, 90))):
        idf.newidfobject('AirConditioner:VariableRefrigerantFlow', Heat_Pump_Name=name, **dict(zip(limits, values)))
    widen_outdoor_temperature_limits(SimpleNamespace(idf=idf, log=lambda *lines: None))
    assert [tuple(unit[limit] for limit in limits) for unit in
            idf.idfobjects['AirConditioner:VariableRefrigerantFlow']] == [(-20, 80), (-30, 90)]


def _radiant(idf):
    """A radiant floor with cold water in each zone, listed in their equipment, with schedules of its own."""
    for zone in ZONES:
        name = f'{zone} floor'
        idf.newidfobject('ZoneHVAC:LowTemperatureRadiant:VariableFlow', Name=name, Zone_Name=zone,
                         Temperature_Control_Type='MeanAirTemperature', Cooling_Water_Inlet_Node_Name='Cold water',
                         Heating_Control_Temperature_Schedule_Name='Own',
                         Cooling_Control_Temperature_Schedule_Name='Own')
        connections = idf.getobject('ZoneHVAC:EquipmentConnections', zone)
        equipment = idf.getobject('ZoneHVAC:EquipmentList', connections.Zone_Conditioning_Equipment_List_Name)
        equipment.Zone_Equipment_2_Object_Type = 'ZoneHVAC:LowTemperatureRadiant:VariableFlow'
        equipment.Zone_Equipment_2_Name = name


def test_the_radiant_systems_follow_the_setpoints_of_their_zones_with_the_operative_temperature():
    idf = accis_model('ex_ac', _radiant)
    assert {floor.Zone_Name: (floor.Heating_Control_Temperature_Schedule_Name.upper(),
                              floor.Cooling_Control_Temperature_Schedule_Name.upper(), floor.Temperature_Control_Type)
            for floor in idf.idfobjects['ZoneHVAC:LowTemperatureRadiant:VariableFlow']} == {
        zone: (f'AHST_SCH_{name}', f'ACST_SCH_{name}', 'OperativeTemperature') for zone, name in ZONES.items()}


def test_a_design_object_of_the_radiant_systems_of_several_zones_gets_a_copy_for_each():
    from accim.sim.hvac.existing import _design_object

    # (the design objects are of later versions than the IDD of these models)
    designs = {'DESIGN': SimpleNamespace(Name='Design')}

    def copy(design):
        return SimpleNamespace(Name=design.Name)

    model = SimpleNamespace(log=lambda *lines: None, idf=SimpleNamespace(
        getobject=lambda object_type, name: designs.get(name.upper()), copyidfobject=copy))
    floor = SimpleNamespace(key='ZoneHVAC:LowTemperatureRadiant:VariableFlow', objidd=[], Design_Object='Design',
                            fieldnames=['key', 'Name', 'Design_Object'])
    assert _design_object(model, floor, 'Zone A', {'DESIGN': {'ZONE A'}}, {}) is designs['DESIGN']
    own = _design_object(model, floor, 'Zone A', {'DESIGN': {'ZONE A', 'ZONE B'}}, {})
    assert own is not designs['DESIGN'] and floor.Design_Object == own.Name


def test_the_zones_whose_equipment_only_heats_have_no_cooling():
    from accim.sim.hvac.existing import zones_without_cooling

    idf = new_model()
    heats = ('ZoneHVAC:Baseboard:Convective:Electric', 'Baseboard')
    for zone, equipment in (('Heated', [heats]), ('Both', [heats, ('ZoneHVAC:IdealLoadsAirSystem', 'Ideal loads')])):
        idf.newidfobject('Zone', Name=zone)
        idf.newidfobject('ZoneHVAC:EquipmentConnections', Zone_Name=zone, Zone_Conditioning_Equipment_List_Name=zone)
        idf.newidfobject('ZoneHVAC:EquipmentList', Name=zone, **{
            f'Zone_Equipment_{number}_{field}': value for number, listed in enumerate(equipment, start=1)
            for field, value in zip(('Object_Type', 'Name'), listed)})
    idf.newidfobject('ZoneHVAC:Baseboard:Convective:Electric', Name='Baseboard')
    idf.newidfobject('ZoneHVAC:IdealLoadsAirSystem', Name='Ideal loads')
    assert zones_without_cooling(idf, ['Heated', 'Both']) == ['Heated']


def test_the_zones_of_the_templates_that_only_heat_have_no_cooling():
    from accim.sim.hvac.existing import zones_without_cooling

    idf = new_model()
    idf.newidfobject('HVACTemplate:Zone:BaseboardHeat', Zone_Name='Heated', Template_Thermostat_Name='All')
    idf.newidfobject('HVACTemplate:Zone:IdealLoadsAirSystem', Zone_Name='Both', Template_Thermostat_Name='All')
    assert zones_without_cooling(idf, ['Heated', 'Both']) == ['Heated']


def test_the_availability_managers_that_can_switch_the_systems_off():
    from accim.sim.hvac.existing import availability_warning

    idf = new_model()
    for name, until in (('Always', ON), ('Never', OFF)):
        idf.newidfobject('Schedule:Compact', Name=name, Field_1='Through: 12/31', Field_2='For: AllDays', Field_3=until)
        idf.newidfobject('AvailabilityManager:Scheduled', Name=f'{name} manager', Schedule_Name=name)
    idf.newidfobject('AvailabilityManagerAssignmentList', Name='Managers', **{
        f'Availability_Manager_{number}_{field}': value
        for number, name in enumerate(('Always manager', 'Never manager'), start=1)
        for field, value in (('Object_Type', 'AvailabilityManager:Scheduled'), ('Name', name))})
    idf.newidfobject('AirLoopHVAC', Name='Loop', Availability_Manager_List_Name='Managers')
    message = availability_warning(SimpleNamespace(idf=idf, name='model'))
    assert "'AvailabilityManager:Scheduled Never manager'" in message and 'Always manager' not in message
