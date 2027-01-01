"""The HVAC systems that a model has when it gets the VRF systems of accim (:mod:`accim.sim.hvac.zone_systems`, decided by
the author on 2026-12-28): a model with loops of air or of water that serve its zones is refused before anything changes,
because the VRF systems would leave them cut and EnergyPlus stopped; and the equipment of the zones goes whole, with its
fans, coils, mixing boxes, faults and outdoor units, which stayed and gave severe errors, and with what controlled its
nodes (since 2026-12-29, from the review of the former)."""
import os
import shutil
import subprocess
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from accim.energyplus import default_energyplus_folder, find_energyplus
from accim.sim.hvac.zone_systems import check_loops, zone_systems

from .golden_master import runner
from .test_comfort_hooks import EPW, needs_idd

pytestmark = needs_idd

EXAMPLES = default_energyplus_folder('25.1') / 'ExampleFiles'
ACCIS = dict(supply_air_temp_input_method='temperature difference', output_type='standard',
             output_frequencies=['hourly'], keep_existing_outputs=False, setpoint_type='temperature', verbose=False)


def _model(tmp_path, name):
    """An input model of the golden master, or an example file of EnergyPlus 25.1."""
    from accim.sim.accis import load_idf

    if name.endswith('.idf'):
        shutil.copy(EXAMPLES / name, tmp_path / 'example.idf')
        return load_idf(tmp_path / 'example.idf')
    return load_idf(runner.copy_input_model(name, tmp_path))


def _apply(idf, flow):
    """The VRF systems, by one of the functions that add them; the messages of the warnings about the HVAC systems."""
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        if flow == 'vrf':
            apmv.set_pmv_input_parameters(idf)
            apmv.add_vrf_system(idf, verbose=False)
        else:
            add_accis_to_idf(idf, script_type=flow, **ACCIS)
    return [str(w.message) for w in caught if 'The VRF systems of accim replace' in str(w.message)]


def _values(idf):
    return {key: [list(obj.fieldvalues) for obj in objects] for key, objects in idf.idfobjects.items() if objects}


def _types(idf):
    return {key for key, objects in idf.idfobjects.items() if objects}


# ----------------------------------------------------------------------------------------------------------
# The loops
# ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('name, named', [
    # An air loop with the ideal chilled and hot water beams of its zones, and their water loop
    ('exbeams', ['AirLoopHVAC ', 'PlantLoop ']),
    # Five air loops: the water loop, of the domestic hot water, is not named
    ('osmofficeex', ['AirLoopHVAC ']),
])
def test_a_model_with_the_loops_of_its_zones_is_refused_before_it_changes(tmp_path, name, named):
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    idf = _model(tmp_path, name)
    before = _values(idf)
    for add in (lambda: apmv.add_vrf_system(idf, verbose=False),
                lambda: add_accis_to_idf(idf, script_type='vrf_ac', **ACCIS),
                lambda: add_accis_to_idf(idf, script_type='vrf_mm', **ACCIS)):
        with pytest.raises(ValueError, match='has HVAC systems that the VRF systems of accim cannot replace') as error:
            add()
        assert [kind for kind in ('AirLoopHVAC ', 'PlantLoop ') if kind in str(error.value)] == named
        assert "script_type 'ex_ac' or 'ex_mm'" in str(error.value)
        assert _values(idf) == before
    # The existing HVAC systems keep them
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='ex_ac', **ACCIS)


def test_addaccis_leaves_that_input_idf_out_and_goes_on_with_the_others(tmp_path, monkeypatch):
    from accim.sim.accis import AddAccis

    for name in ('exbeams', 'exptac'):
        runner.copy_input_model(name, tmp_path)
    monkeypatch.chdir(tmp_path)
    with pytest.warns(UserWarning, match=r"^exbeams: The model has HVAC systems .* No output IDFs are generated from it"):
        AddAccis(idfs=['exbeams.idf', 'exptac.idf'], script_type='vrf_ac', comfort_standard=[1], category=[2],
                 comfort_mode=[3], hvac_mode=[0], confirm=True, **ACCIS)
    outputs = [path.name for path in tmp_path.glob('*.idf') if '[' in path.name]
    assert outputs and all(name.startswith('exptac[') for name in outputs)


def _hot_water(idf, component='WaterUse:Connections'):
    """The objects of a water loop that name others: its demand side has the component given."""
    idf.newidfobject('Branch', Name='Taps branch', Component_1_Object_Type=component, Component_1_Name='The component',
                     Component_1_Inlet_Node_Name='Taps inlet', Component_1_Outlet_Node_Name='Taps outlet')
    idf.newidfobject('BranchList', Name='Taps branches', Branch_1_Name='Taps branch')
    idf.newidfobject('PlantLoop', Name='Hot water', Plant_Side_Branch_List_Name='Heater branches',
                     Demand_Side_Branch_List_Name='Taps Branches')
    idf.newidfobject('NodeList', Name='Hot water setpoint nodes', Node_1_Name='Heater outlet')
    idf.newidfobject('SetpointManager:Scheduled', Name='Hot water setpoint', Schedule_Name='On',
                     Setpoint_Node_or_NodeList_Name='HOT WATER SETPOINT NODES')


def test_the_loop_of_the_domestic_hot_water_stays_with_the_node_list_of_its_setpoints(tmp_path):
    idf = _model(tmp_path, 'vrf2zones')
    _hot_water(idf)
    assert check_loops(idf) is None
    loop = {key: _values(idf)[key] for key in ('PLANTLOOP', 'BRANCHLIST', 'BRANCH', 'SETPOINTMANAGER:SCHEDULED')}
    assert _apply(idf, 'vrf_ac') == []
    assert {key: _values(idf)[key] for key in loop} == loop
    names = [str(nodes.Name) for nodes in idf.idfobjects['NodeList']]
    # Before 2026-12-28, it went with all the others, and EnergyPlus stopped
    assert 'Hot water setpoint nodes' in names and len(names) == 5


def test_a_water_loop_is_of_the_zones_if_it_has_a_part_of_their_equipment(tmp_path):
    # A reheat coil of water of a unit heater: the coil is of the zone, and it is on the loop
    idf = _model(tmp_path, 'exptac')
    _hot_water(idf, component='Coil:Heating:Water')
    idf.newidfobject('Coil:Heating:Water', Name='THE COMPONENT')
    assert check_loops(idf) is None
    ptac = idf.idfobjects['ZoneHVAC:PackagedTerminalAirConditioner'][0]
    ptac.Heating_Coil_Object_Type, ptac.Heating_Coil_Name = 'Coil:Heating:Water', 'The component'
    with pytest.raises(ValueError, match=r"cannot replace: PlantLoop 'Hot water'\. "):
        check_loops(idf)


def test_the_equipment_of_a_zone_that_serves_other_systems_is_refused(tmp_path):
    # A heat pump water heater that takes the air of the zone, without a loop: with it, its tank would go
    idf = _model(tmp_path, 'exptac')
    idf.newidfobject('WaterHeater:Mixed', Name='Tank')
    idf.newidfobject('WaterHeater:HeatPump:PumpedCondenser', Name='Heat pump', Tank_Object_Type='WaterHeater:Mixed',
                     Tank_Name='Tank')
    # One that takes the outdoor air is not in the equipment lists of the zones
    assert check_loops(idf) is None
    equipment = idf.idfobjects['ZoneHVAC:EquipmentList'][0]
    equipment.Zone_Equipment_2_Object_Type = 'WaterHeater:HeatPump:PumpedCondenser'
    equipment.Zone_Equipment_2_Name = 'HEAT PUMP'
    with pytest.raises(ValueError, match=r"cannot replace: WaterHeater:HeatPump:PumpedCondenser 'Heat pump'\. "):
        check_loops(idf)


def test_a_model_whose_airflow_network_has_the_exhaust_fans_of_its_zones_is_refused(tmp_path):
    # The surface of the AirflowNetwork that names the fan would stay without it: EnergyPlus ended without a message
    idf = _model(tmp_path, 'vrf2zones')
    equipment = idf.idfobjects['ZoneHVAC:EquipmentList'][0]
    equipment.Zone_Equipment_2_Object_Type, equipment.Zone_Equipment_2_Name = 'Fan:ZoneExhaust', 'BATH FAN'
    idf.newidfobject('Fan:ZoneExhaust', Name='Bath fan')
    assert check_loops(idf) is None
    idf.newidfobject('AirflowNetwork:MultiZone:Component:ZoneExhaustFan', Name='Bath Fan')
    with pytest.raises(ValueError, match=r"replace: AirflowNetwork:MultiZone:Component:ZoneExhaustFan 'Bath Fan'\. "):
        check_loops(idf)
    # EnergyPlus does not look at it if the model does not use its AirflowNetwork: the fan goes with the equipment
    idf.idfobjects['AirflowNetwork:SimulationControl'][0].AirflowNetwork_Control = 'NoMultizoneOrDistribution'
    assert check_loops(idf) is None
    assert _apply(idf, 'vrf_ac') == [] and not idf.idfobjects['Fan:ZoneExhaust']


# ----------------------------------------------------------------------------------------------------------
# The equipment of the zones
# ----------------------------------------------------------------------------------------------------------

#: The parts of a packaged terminal air conditioner
PARTS = {'ZONEHVAC:PACKAGEDTERMINALAIRCONDITIONER', 'FAN:ONOFF', 'COIL:COOLING:DX:SINGLESPEED', 'COIL:HEATING:ELECTRIC',
         'OUTDOORAIR:MIXER'}


@pytest.mark.parametrize('flow', ['vrf', 'vrf_ac', 'vrf_mm'])
def test_the_equipment_of_the_zones_goes_with_its_parts(tmp_path, flow):
    idf = _model(tmp_path, 'exptac')
    assert PARTS <= _types(idf)
    # A fault of one of them goes with it (EnergyPlus stops with a fault whose coil it does not find)
    coil = idf.idfobjects['Coil:Heating:Electric'][0]
    idf.newidfobject('FaultModel:Fouling:AirFilter', Name='Dirty filter', Fan_Object_Type='Fan:OnOff',
                     Fan_Name=str(idf.idfobjects['Fan:OnOff'][0].Name).upper())
    # And a coil that is not of any zone stays
    idf.newidfobject('Coil:Heating:Electric', Name='Another coil')
    assert coil in zone_systems(idf)
    assert _apply(idf, flow) == []
    assert _types(idf) & PARTS == {'COIL:HEATING:ELECTRIC'} and not idf.idfobjects['FaultModel:Fouling:AirFilter']
    assert [str(coil.Name) for coil in idf.idfobjects['Coil:Heating:Electric']] == ['Another coil']
    # What they name stays: the curves of the coils
    assert idf.idfobjects['Curve:Quadratic']
    # The systems of accim are among those that a second call replaces, but their outdoor units, which stay
    units = [obj.fieldvalues[0] for obj in zone_systems(idf)]
    assert sorted(set(units)) == ['COIL:COOLING:DX:VARIABLEREFRIGERANTFLOW', 'COIL:HEATING:DX:VARIABLEREFRIGERANTFLOW',
                                  'FAN:CONSTANTVOLUME', 'ZONEHVAC:TERMINALUNIT:VARIABLEREFRIGERANTFLOW']


def test_the_objects_of_the_ems_that_name_what_went_are_told(tmp_path):
    idf = _model(tmp_path, 'exptac')
    fan = idf.idfobjects['Fan:OnOff'][0]
    idf.newidfobject('EnergyManagementSystem:Sensor', Name='FanPower', OutputVariable_or_OutputMeter_Index_Key_Name=fan.Name,
                     OutputVariable_or_OutputMeter_Name='Fan Electricity Rate')
    idf.newidfobject('EnergyManagementSystem:Sensor', Name='SupplyT',
                     OutputVariable_or_OutputMeter_Index_Key_Name=str(fan.Air_Outlet_Node_Name).lower(),
                     OutputVariable_or_OutputMeter_Name='System Node Temperature')
    [message] = _apply(idf, 'vrf_ac')
    assert f"Fan:OnOff '{fan.Name}' (named by EnergyManagementSystem:Sensor 'FanPower')" in message
    assert f"Node '{str(fan.Air_Outlet_Node_Name).lower()}' (named by EnergyManagementSystem:Sensor 'SupplyT')" in message


def _setpoints(idf, name, node):
    idf.newidfobject('SetpointManager:Scheduled', Name=name, Control_Variable='Temperature', Schedule_Name='On 24/7',
                     Setpoint_Node_or_NodeList_Name=node)


def _availability(idf, name, node):
    """An availability manager that reads a node, in a list with its name."""
    idf.newidfobject('AvailabilityManager:LowTemperatureTurnOff', Name=name, Sensor_Node_Name=node, Temperature=5)
    idf.newidfobject('AvailabilityManagerAssignmentList', Name=f'{name} list', Availability_Manager_1_Name=name,
                     Availability_Manager_1_Object_Type='AvailabilityManager:LowTemperatureTurnOff')


def _sensor(idf, name, key, variable):
    idf.newidfobject('EnergyManagementSystem:Sensor', Name=name, OutputVariable_or_OutputMeter_Index_Key_Name=key,
                     OutputVariable_or_OutputMeter_Name=variable)


def _controlled(idf):
    """Give what controls their nodes to the packaged terminal air conditioners of a model: a setpoint manager with a
    node, two with a list of nodes (one of them, that of the inlet nodes of a zone, whose name accim uses), and an
    availability manager that reads the air node of a zone. The latter is not called as accim calls it, as in the models
    that are not of DesignBuilder."""
    first, second = [idf.getobject('ZoneHVAC:PackagedTerminalAirConditioner', f'{zone} PTAC')
                     for zone in ('Block1:Zone1', 'Block1:Zone2')]
    _setpoints(idf, 'Of a unit', str(first.Air_Outlet_Node_Name).upper())
    _setpoints(idf, 'Of a zone', 'Block1:Zone2 Air Inlet Node List')
    idf.newidfobject('NodeList', Name='Outlets', Node_1_Name=first.Air_Outlet_Node_Name,
                     Node_2_Name=second.Air_Outlet_Node_Name)
    _setpoints(idf, 'Of both units', 'OUTLETS')
    [connections] = [obj for obj in idf.idfobjects['ZoneHVAC:EquipmentConnections'] if obj.Zone_Name == 'Block1:Zone1']
    connections.Zone_Air_Node_Name = 'Node 7'
    _availability(idf, 'Of the zone', 'NODE 7')
    first.Availability_Manager_List_Name = 'Of the zone list'


def _names(idf, object_type):
    return [str(obj.Name) for obj in idf.idfobjects[object_type]]


@pytest.mark.parametrize('flow', ['vrf', 'vrf_ac', 'vrf_mm'])
def test_what_controlled_the_nodes_of_the_equipment_goes_with_them(tmp_path, flow):
    # EnergyPlus stopped with a setpoint manager or an availability manager whose node no other object has
    idf = _model(tmp_path, 'exptac')
    _hot_water(idf)
    _controlled(idf)
    _availability(idf, 'Of the loop', 'Heater outlet')
    [loop] = idf.idfobjects['PlantLoop']
    loop.Availability_Manager_List_Name = 'Of the loop list'
    assert _apply(idf, flow) == []
    # Those of the loop of the domestic hot water stay
    assert _names(idf, 'SetpointManager:Scheduled') == ['Hot water setpoint']
    assert _names(idf, 'AvailabilityManager:LowTemperatureTurnOff') == ['Of the loop']
    assert _names(idf, 'AvailabilityManagerAssignmentList') == ['Of the loop list']
    assert 'Hot water setpoint nodes' in _names(idf, 'NodeList') and 'Outlets' not in _names(idf, 'NodeList')


def test_the_control_of_the_nodes_that_the_zones_still_have_stays(tmp_path):
    # The air node of a zone of DesignBuilder has the name that accim gives it: what reads it goes on reading it
    idf = _model(tmp_path, 'exptac')
    _availability(idf, 'Of the zone', 'Block1:Zone1 Zone Air Node')
    assert _apply(idf, 'vrf_ac') == []
    assert _names(idf, 'AvailabilityManager:LowTemperatureTurnOff') == ['Of the zone']


@pytest.mark.parametrize('name', ['Block1:Zone2 Air Inlet Node List', 'BLOCK1:ZONE1 AIR EXHAUST NODE LIST'])
def test_a_setpoint_manager_on_a_node_list_with_the_name_of_those_of_accim(tmp_path, name):
    # The node lists of DesignBuilder have the names of those of accim: both were in the model, and EnergyPlus stopped
    idf = _model(tmp_path, 'exptac')
    lists = sorted(_names(idf, 'NodeList'))
    _setpoints(idf, 'Of the unit', name)
    assert _apply(idf, 'vrf_ac') == []
    assert not idf.idfobjects['SetpointManager:Scheduled'] and sorted(_names(idf, 'NodeList')) == lists
    nodes = {str(node) for obj in idf.idfobjects['NodeList'] for node in obj.fieldvalues[2:]}
    assert len(nodes) == 4 and all(' VRF Indoor Unit ' in node for node in nodes)
    # One on the same list of accim, afterwards, stays in a second call: its nodes are there again
    _setpoints(idf, 'Of the unit', name)
    assert _apply(idf, 'vrf_ac') == []
    assert _names(idf, 'SetpointManager:Scheduled') == ['Of the unit'] and sorted(_names(idf, 'NodeList')) == lists


def test_what_stays_and_names_a_node_that_went_is_told(tmp_path):
    idf = _model(tmp_path, 'exptac')
    _hot_water(idf)
    outlet = str(idf.idfobjects['ZoneHVAC:PackagedTerminalAirConditioner'][0].Air_Outlet_Node_Name).upper()
    # A setpoint manager with a node of a loop that stays too, and an availability manager of that loop
    [nodes] = [nodes for nodes in idf.idfobjects['NodeList'] if nodes.Name == 'Hot water setpoint nodes']
    nodes.Node_2_Name = outlet
    _availability(idf, 'Of the loop', outlet)
    idf.idfobjects['PlantLoop'][0].Availability_Manager_List_Name = 'Of the loop list'
    [message] = _apply(idf, 'vrf_ac')
    assert f"Node '{outlet}' (named by SetpointManager:Scheduled 'Hot water setpoint')" in message
    assert f"Node '{outlet}' (named by AvailabilityManager:LowTemperatureTurnOff 'Of the loop')" in message
    assert message.count('named by') == 2


def test_the_objects_of_the_ems_and_of_the_external_interface_that_name_what_controlled_them_are_told(tmp_path):
    idf = _model(tmp_path, 'exptac')
    unit = idf.idfobjects['ZoneHVAC:PackagedTerminalAirConditioner'][0]
    outlet, fan = str(unit.Air_Outlet_Node_Name), str(unit.Supply_Air_Fan_Name)
    _availability(idf, 'Frost', outlet)
    unit.Availability_Manager_List_Name = 'Frost list'
    _sensor(idf, 'Status', 'FROST', 'Availability Manager Low Temperature Turn Off Control Status')
    idf.newidfobject('ExternalInterface:Actuator', Name='Setpoint', Actuated_Component_Unique_Name=outlet,
                     Actuated_Component_Type='System Node Setpoint',
                     Actuated_Component_Control_Type='Temperature Setpoint')
    # (its first field is not its name, but that of the fan)
    variable = idf.newidfobject('ExternalInterface:FunctionalMockupUnitImport:From:Variable')
    variable[variable.fieldnames[1]] = fan
    [message] = _apply(idf, 'vrf_ac')
    assert ("AvailabilityManager:LowTemperatureTurnOff 'FROST' (named by EnergyManagementSystem:Sensor 'Status')"
            in message)
    assert f"Node '{outlet}' (named by ExternalInterface:Actuator 'Setpoint')" in message
    assert f"Fan:OnOff '{fan}' (named by ExternalInterface:FunctionalMockupUnitImport:From:Variable '{fan}')" in message
    assert message.count('named by') == 3


@pytest.mark.parametrize('declared', ['OutdoorAir:Node', 'OutdoorAir:NodeList', 'NodeList'])
def test_the_outdoor_air_node_of_what_stays_stays(tmp_path, declared):
    # EnergyPlus gave severe errors for a water heater outdoors whose node was in an OutdoorAir:NodeList, which went
    idf = _model(tmp_path, 'exptac')
    before = len(idf.idfobjects['OutdoorAir:NodeList'])
    _outdoor_heater(idf, declared)
    # ... also if a unit takes the air of the same node: the node does not go with it, and nothing is told
    idf.idfobjects['OutdoorAir:Mixer'][0].Outdoor_Air_Stream_Node_Name = 'Heater air'
    assert _apply(idf, 'vrf_ac') == []
    lists = [str(nodes.fieldvalues[1]) for nodes in idf.idfobjects['OutdoorAir:NodeList']]
    units = [f'VRF Outdoor Unit_{zone} Outdoor Air Node' for zone in ('Block1:Zone1', 'Block1:Zone2')]
    kept = {'OutdoorAir:Node': [], 'OutdoorAir:NodeList': ['Heater air'], 'NodeList': ['Air of the heater']}[declared]
    assert before == 2 and sorted(lists) == sorted(units + kept)
    assert ('Air of the heater' in _names(idf, 'NodeList')) == (declared == 'NodeList')
    # A second call leaves the same ones
    assert _apply(idf, 'vrf_ac') == []
    assert sorted(str(nodes.fieldvalues[1]) for nodes in idf.idfobjects['OutdoorAir:NodeList']) == sorted(lists)


def _condenser(idf, node):
    """The condenser of a refrigeration system, outdoors: the name of the field of its node says that it can be a
    zone."""
    idf.newidfobject('Refrigeration:Condenser:AirCooled', Name='Condenser', Air_Inlet_Node_Name_or_Zone_Name=node)


def _outdoor_actuator(idf, node):
    idf.newidfobject('ExternalInterface:Actuator', Name='Outdoor air', Actuated_Component_Unique_Name=node,
                     Actuated_Component_Type='Outdoor Air System Node',
                     Actuated_Component_Control_Type='Drybulb Temperature')


@pytest.mark.parametrize('user', [
    _condenser, _outdoor_actuator, lambda idf, node: _sensor(idf, 'Weather', node, 'System Node Temperature')])
def test_the_outdoor_air_node_of_a_condenser_of_the_ems_and_of_an_external_interface_stays(tmp_path, user):
    # Their node went if it was in an OutdoorAir:NodeList, without a word, and EnergyPlus stopped
    idf = _model(tmp_path, 'exptac')
    idf.newidfobject('OutdoorAir:NodeList', Node_or_NodeList_Name_1='Roof air')
    user(idf, 'ROOF AIR')
    for _ in range(2):
        assert _apply(idf, 'vrf_ac') == []
        assert 'Roof air' in [str(nodes.fieldvalues[1]) for nodes in idf.idfobjects['OutdoorAir:NodeList']]
        assert len(idf.idfobjects['OutdoorAir:NodeList']) == 3


def test_an_outdoor_unit_of_accim_keeps_the_node_that_the_model_gives_it(tmp_path):
    # The units of an earlier call stay as they are, so what is changed in them stays too, with their outdoor air node
    idf = _model(tmp_path, 'vrf2zones')
    _apply(idf, 'vrf_ac')
    before = sorted(str(nodes.fieldvalues[1]) for nodes in idf.idfobjects['OutdoorAir:NodeList'])
    unit = idf.idfobjects['AirConditioner:VariableRefrigerantFlow'][0]
    unit.Condenser_Inlet_Node_Name = 'Roof air'
    idf.newidfobject('OutdoorAir:NodeList', Node_or_NodeList_Name_1='Roof air')
    assert _apply(idf, 'vrf_ac') == []
    assert unit.Condenser_Inlet_Node_Name == 'Roof air'
    assert sorted(str(nodes.fieldvalues[1]) for nodes in idf.idfobjects['OutdoorAir:NodeList']) == \
        sorted([*before, 'Roof air'])


def _outdoor_heater(idf, declared):
    """A water heater that is outdoors, without a loop, whose outdoor air node is in an object of the type given."""
    idf.newidfobject('Schedule:Constant', Name='Heater setpoint', Hourly_Value=60)
    idf.newidfobject(
        'WaterHeater:Mixed', Name='Heater', Tank_Volume=0.2, Setpoint_Temperature_Schedule_Name='Heater setpoint',
        Heater_Control_Type='Cycle', Heater_Maximum_Capacity=3000, Heater_Fuel_Type='Electricity',
        Heater_Thermal_Efficiency=1, Ambient_Temperature_Indicator='Outdoors',
        Ambient_Temperature_Outdoor_Air_Node_Name='Heater air', Off_Cycle_Loss_Coefficient_to_Ambient_Temperature=2,
        On_Cycle_Loss_Coefficient_to_Ambient_Temperature=2)
    if declared == 'OutdoorAir:Node':
        idf.newidfobject('OutdoorAir:Node', Name='HEATER AIR')
        return
    if declared == 'NodeList':
        idf.newidfobject('NodeList', Name='Air of the heater', Node_1_Name='Heater air')
    idf.newidfobject('OutdoorAir:NodeList',
                     Node_or_NodeList_Name_1='Air of the heater' if declared == 'NodeList' else 'Heater air')


@pytest.mark.skipif(not (find_energyplus('25.1', required=False) and EXAMPLES.exists() and EPW.exists()),
                    reason='needs EnergyPlus 25.1 with its example files, and the weather file of the repository')
def test_energyplus_takes_the_models_whose_equipment_was_replaced(tmp_path):
    from accim.sim.accis import units_from_table

    executable = Path(find_energyplus('25.1')) / ('energyplus.exe' if os.name == 'nt' else 'energyplus')
    names = {
        # Packaged terminal heat pumps: 6 severe errors until 2026-12-28
        'PackagedTerminalHeatPump.idf': 'vrf',
        # Evaporative coolers with a fault, electric baseboards: 20 severe errors
        'Fault_FoulingEvapCooler_StripMallZoneEvapCooler.idf': 'vrf_ac',
        # The outdoor unit of another VRF system: EnergyPlus stopped
        'VariableRefrigerantFlow_5Zone.idf': 'vrf_mm',
        # A VRF system and a ventilator with heat recovery, and the loop of the domestic hot water: it stopped
        'US+SF+CZ4A+hp+crawlspace+IECC_2006_VRF.idf': 'vrf_ac',
        # Ideal loads with a return plenum
        '5Zone_IdealLoadsAirSystems_ReturnPlenum.idf': 'vrf_ac',
        # What controls the nodes of packaged terminal air conditioners (it stopped), a water heater outdoors, and a
        # sensor of an outdoor air node
        'exptac': 'vrf_mm',
    }
    folders = []
    for i, (name, flow) in enumerate(names.items()):
        folder = tmp_path / str(i)
        folder.mkdir()
        idf = _model(folder, name)
        if name == 'exptac':
            _controlled(idf)
            _outdoor_heater(idf, 'NodeList')
            idf.newidfobject('OutdoorAir:NodeList', Node_or_NodeList_Name_1='Weather air')
            _sensor(idf, 'Weather', 'Weather air', 'System Node Temperature')
        _apply(idf, flow)
        for control in idf.idfobjects['SimulationControl']:
            control.Run_Simulation_for_Sizing_Periods = 'Yes'
            control.Run_Simulation_for_Weather_File_Run_Periods = 'No'
        with units_from_table():
            idf.saveas(str(folder / 'in.idf'))
        folders.append(folder)

    def run(folder):
        # (ExpandObjects, for the ground heat transfer of the fourth one)
        subprocess.run([str(executable), '-x', '-w', str(EPW), 'in.idf'], cwd=folder, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
        return (folder / 'eplusout.err').read_text(encoding='utf-8', errors='replace')

    with ThreadPoolExecutor(3) as executor:
        errors = dict(zip(names, executor.map(run, folders)))
    for name, text in errors.items():
        assert 'EnergyPlus Completed Successfully' in text and '0 Severe Errors; Elapsed' in text, (name, text[-2000:])
