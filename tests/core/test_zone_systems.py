"""The HVAC systems that a model has when it gets the VRF systems of accim (:mod:`accim.sim.hvac.zone_systems`, decided by
the author on 2026-12-28): a model with loops of air or of water that serve its zones is refused before anything changes,
because the VRF systems would leave them cut and EnergyPlus stopped; and the equipment of the zones goes whole, with its
fans, coils, mixing boxes, faults and outdoor units, which stayed and gave severe errors."""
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
    }
    folders = []
    for i, (name, flow) in enumerate(names.items()):
        folder = tmp_path / str(i)
        folder.mkdir()
        idf = _model(folder, name)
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
