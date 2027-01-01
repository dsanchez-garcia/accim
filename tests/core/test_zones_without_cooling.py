"""Tests of the zones that their existing HVAC systems cannot cool, in mixed mode (ScriptType 'ex_mm'): those that only
have radiators, baseboards, unit heaters... or nothing. Above their cooling setpoint nothing else than the windows cools
them, so since 2026-12-29 (accepted by the author) they open, and stay open, there too, while the outdoor air is cooler
than the zone, and only the heating counts as the HVAC system on. Until then they were closed for a cooling that nothing
gave: the zones of the model with electric radiators of the golden master were more than 1 K above their cooling
setpoint in 9 of every 10 occupied hours of a year in Seville.

Which zones they are (:func:`accim.sim.hvac.existing.zones_without_cooling`); their programs in the Erl interpreter of
accim, with ``mixed_mode_control`` 'default' and 'rule' and every ventilation control; those of the models, also of the
models that already had the ACCIS; the mixed mode of the setpoints based on the PMV; check 2 of
``verify_accim_simulation`` against the programs; and EnergyPlus.
"""
import re
import warnings
from collections import defaultdict
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from accim.constants import SUPPORTED_ENERGYPLUS_VERSIONS
from accim.energyplus import default_energyplus_folder
from accim.sim import pmv_mixed_mode as mm
from accim.sim.ems import auto_opening as ao
from accim.sim.ems import custom_regimes as cr
from accim.sim.ems import program_lines as pl
from accim.sim.ems import window_rule as wr
from accim.sim.ems.programs import programs_without_cooling, set_program_lines
from accim.sim.hvac import existing
from accim.sim.hvac.existing import zones_without_cooling

from . import test_auto_opening as automatic_tests
from . import test_mixed_mode_control as control_tests
from . import test_pmv_mixed_mode as pmv_tests
from . import test_window_rule as rule_tests
from ._mixed_mode import ACST, AHST, STEP, VST, erl_of, programs_of, run_timestep, zone_programs
from .test_comfort_hooks import needs_energyplus
from .test_custom_regimes import SCALAR, CustomRegime
from .test_existing_hvac import ARGUMENTS, IDD_25_1, INPUTS, _model

needs_inputs = pytest.mark.skipif(not (IDD_25_1.exists() and INPUTS.exists()),
                                  reason='needs EnergyPlus 25.1 and the input models of the golden master')
KEYS = ['Block1:Zone1', 'Block1:Zone2']
#: Their names in the EMS objects
ZONES = [key.replace(':', '_') for key in KEYS]
#: A cooling setpoint that no zone reaches
UNREACHABLE = 1000.0
#: Regimes of the custom model that ask whether the HVAC system is off
REGIMES = [CustomRegime(0.2, 20, 2.5, -2.5, 5, 35, 5, 35, 'hvac_off'),
           CustomRegime(0, 26, 1, -1, 5, 35, 5, 35, 'always')]


# Which zones --------------------------------------------------------------------------------------------------------

#: The types of the equipment of the zone equipment lists that cannot cool a zone, without what would cool in them
CANNOT_COOL = {
    'ZoneHVAC:Baseboard:Convective:Electric', 'ZoneHVAC:Baseboard:Convective:Water',
    'ZoneHVAC:Baseboard:RadiantConvective:Electric', 'ZoneHVAC:Baseboard:RadiantConvective:Steam',
    'ZoneHVAC:Baseboard:RadiantConvective:Water', 'ZoneHVAC:HighTemperatureRadiant',
    'ZoneHVAC:LowTemperatureRadiant:Electric', 'ZoneHVAC:LowTemperatureRadiant:ConstantFlow',
    'ZoneHVAC:LowTemperatureRadiant:VariableFlow', 'ZoneHVAC:UnitHeater', 'ZoneHVAC:Dehumidifier:DX',
    'ZoneHVAC:EnergyRecoveryVentilator', 'AirLoopHVAC:UnitarySystem', 'Fan:ZoneExhaust'}


def _equip(idf, *equipment, key=KEYS[0]):
    """Give a zone this equipment, (type, name) each one, instead of its own; its ZoneHVAC:EquipmentList."""
    [connections] = [obj for obj in idf.idfobjects['ZoneHVAC:EquipmentConnections'] if obj.Zone_Name == key]
    listed = idf.getobject('ZoneHVAC:EquipmentList', connections.Zone_Conditioning_Equipment_List_Name)
    del listed.obj[3:]                                              # (its type, its name and its scheme stay)
    for number, (object_type, name) in enumerate(equipment, start=1):
        setattr(listed, f'Zone_Equipment_{number}_Object_Type', object_type)
        setattr(listed, f'Zone_Equipment_{number}_Name', name)
    return listed


@needs_inputs
def test_each_kind_of_equipment(tmp_path):
    idf = _model(tmp_path, 'exrad')
    assert zones_without_cooling(idf, KEYS) == KEYS and zones_without_cooling(idf, KEYS[1:]) == KEYS[1:]
    # Every type that EnergyPlus allows in the lists
    types = _equip(idf).getfieldidd('Zone_Equipment_1_Object_Type')['key']
    assert CANNOT_COOL < set(types)
    for object_type in types:
        equipment = idf.newidfobject(object_type)
        setattr(equipment, equipment.fieldnames[1], 'Equipment')            # (its name: not Name in all of them)
        _equip(idf, (object_type, 'Equipment'))
        assert zones_without_cooling(idf, KEYS) == (KEYS if object_type in CANNOT_COOL else KEYS[1:]), object_type
    # What cools, in those that can have it (of a cooling coil, any of its fields)
    coil_type, coil = dict(Cooling_Coil_Object_Type='Coil:Cooling:DX:SingleSpeed'), dict(Cooling_Coil_Name='Coil')
    for number, (object_type, fields) in enumerate((
            ('ZoneHVAC:LowTemperatureRadiant:VariableFlow', dict(Cooling_Water_Inlet_Node_Name='Cold water')),
            ('ZoneHVAC:LowTemperatureRadiant:ConstantFlow', dict(Cooling_Water_Inlet_Node_Name='Cold water')),
            ('ZoneHVAC:EnergyRecoveryVentilator', dict(Controller_Name='Economizer')),
            ('AirLoopHVAC:UnitarySystem', {**coil_type, **coil}), ('AirLoopHVAC:UnitarySystem', coil_type),
            ('AirLoopHVAC:UnitarySystem', coil))):
        idf.newidfobject(object_type, Name=f'Cools {number}', **fields)
        _equip(idf, (object_type, f'Cools {number}'))
        assert zones_without_cooling(idf, KEYS) == KEYS[1:], object_type


@needs_inputs
def test_all_the_equipment_of_a_zone_counts(tmp_path):
    idf = _model(tmp_path, 'exrad')
    for object_type in ('ZoneHVAC:Baseboard:Convective:Electric', 'Fan:ZoneExhaust', 'ZoneHVAC:IdealLoadsAirSystem'):
        idf.newidfobject(object_type, Name=object_type)
    radiator, fan, cooled = [(object_type, object_type) for object_type in (
        'ZoneHVAC:Baseboard:Convective:Electric', 'Fan:ZoneExhaust', 'ZoneHVAC:IdealLoadsAirSystem')]
    _equip(idf, radiator, fan)
    assert zones_without_cooling(idf, KEYS) == KEYS
    for equipment in ((radiator, cooled), (cooled, radiator), (radiator, fan, cooled)):
        _equip(idf, *equipment)
        assert zones_without_cooling(idf, KEYS) == KEYS[1:]
    # The names of the objects and of the zones, as EnergyPlus compares them
    _equip(idf, ('ZONEHVAC:BASEBOARD:CONVECTIVE:ELECTRIC', 'zonehvac:baseboard:convective:electric'))
    assert zones_without_cooling(idf, ['BLOCK1:ZONE1']) == ['BLOCK1:ZONE1']
    # What is in the list and not in the model may cool, and so the zone of a list that is not there
    listed = _equip(idf, radiator, ('ZoneHVAC:UnitHeater', 'Another'))
    assert zones_without_cooling(idf, KEYS) == KEYS[1:]
    _equip(idf)                                                             # (an empty list: no equipment)
    assert zones_without_cooling(idf, KEYS) == KEYS
    listed.Name = 'Another list'
    assert zones_without_cooling(idf, KEYS) == KEYS[1:]


@needs_inputs
def test_the_zones_without_connections(tmp_path):
    # EnergyPlus stops with the thermostat of a zone without a ZoneHVAC:EquipmentConnections object, so the equipment of
    # such a zone comes after accim, and nothing is known of it: it may cool. Without a thermostat, the zone has none
    idf = _model(tmp_path, 'exrad')
    for connections in list(idf.idfobjects['ZoneHVAC:EquipmentConnections']):
        idf.removeidfobject(connections)
    assert zones_without_cooling(idf, KEYS) == zones_without_cooling(idf, []) == []
    for thermostat in list(idf.idfobjects['ZoneControl:Thermostat']):
        if thermostat.Zone_or_ZoneList_Name == KEYS[1]:
            thermostat.Zone_or_ZoneList_Name = 'The other one'
        else:
            idf.removeidfobject(thermostat)
    zone_list = idf.newidfobject('ZoneList', Name='The Other One', Zone_1_Name=KEYS[1].upper())
    assert zones_without_cooling(idf, KEYS) == KEYS[:1]
    zone_list.Zone_1_Name = 'Block1:Zone3'
    assert zones_without_cooling(idf, KEYS) == KEYS
    # ... but for the objects that EnergyPlus expands into its equipment
    idf.newidfobject('HVACTemplate:Zone:PTAC', Zone_Name=KEYS[0].upper())
    assert zones_without_cooling(idf, KEYS) == KEYS[1:]


@needs_inputs
def test_the_templates(tmp_path):
    # EnergyPlus expands the HVACTemplate objects into the equipment and the plenums of the zones when it runs: until
    # then, their zones do not have any. The ACCIS refuses the models that have them, but not the setpoints based on the
    # PMV. Only the baseboards certainly cannot cool, if they come without the air of a dedicated outdoor air system
    idf = _model(tmp_path, 'exrad')
    for object_type in ('ZoneHVAC:EquipmentConnections', 'ZoneHVAC:EquipmentList', 'ZoneControl:Thermostat'):
        idf.removeallidfobjects(object_type)
    assert zones_without_cooling(idf, KEYS) == KEYS
    baseboard = idf.newidfobject('HVACTemplate:Zone:BaseboardHeat', Zone_Name=KEYS[0].upper())
    assert zones_without_cooling(idf, KEYS) == KEYS
    # (with a thermostat too, which in the other zone says that its equipment is to come)
    thermostats = [idf.newidfobject('ZoneControl:Thermostat', Name=f'Thermostat {key}', Zone_or_ZoneList_Name=key)
                   for key in KEYS]
    assert zones_without_cooling(idf, KEYS) == KEYS[:1]
    for thermostat in thermostats:
        idf.removeidfobject(thermostat)
    baseboard.Dedicated_Outdoor_Air_System_Name = 'Outdoor Air'
    assert zones_without_cooling(idf, KEYS) == KEYS[1:]
    baseboard.Dedicated_Outdoor_Air_System_Name = ''

    types = [object_type for object_type in idf.idfobjects if object_type.upper().startswith('HVACTEMPLATE:')]
    given, controls = set(), set()
    for object_type in types:
        template = idf.newidfobject(object_type)
        for field in template.fieldnames[1:]:
            if 'ZONE' not in (template.getfieldidd(field) or {}).get('validobjects', ()):
                continue
            # The zone of the template (which has a baseboard too), or one of its plenums; or a zone that its system
            # follows
            setattr(template, field, KEYS[0].upper())
            cannot = zones_without_cooling(idf, KEYS) == KEYS
            assert cannot or zones_without_cooling(idf, KEYS) == KEYS[1:], (object_type, field)
            (controls if cannot else given).add((object_type.upper(), field))
            setattr(template, field, '')
        idf.removeidfobject(template)
    zones = {object_type for object_type, field in given if field == 'Zone_Name'}
    assert len(zones) == 12 and zones | {'HVACTEMPLATE:ZONE:BASEBOARDHEAT'} == {
        object_type.upper() for object_type in types if object_type.upper().startswith('HVACTEMPLATE:ZONE:')}
    assert {field for _, field in given} - {'Zone_Name'} == {
        'Supply_Plenum_Name', 'Return_Plenum_Name', 'Cold_Supply_Plenum_Name', 'Hot_Supply_Plenum_Name'}
    assert ('HVACTEMPLATE:ZONE:BASEBOARDHEAT', 'Zone_Name') in controls and all(
        'Control' in field or 'Thermostat' in field for object_type, field in controls if field != 'Zone_Name')


@needs_inputs
def test_what_cools_a_zone_from_outside_of_its_list(tmp_path):
    idf = _model(tmp_path, 'exrad')

    def zones_with(object_type, **fields):
        """The zones that nothing cools in the model with another object, and with it only."""
        added = idf.newidfobject(object_type, **fields)
        found = zones_without_cooling(idf, KEYS)
        idf.removeidfobject(added)
        return found

    # Cooled air, for a zone or for a space of it
    space = idf.newidfobject('Space', Name='A Space', Zone_Name=KEYS[1])
    for where, others in ((KEYS[0].upper(), KEYS[1:]), ('A space', KEYS[:1]), ('Another space', KEYS)):
        assert zones_with('ZoneCoolTower:Shower', Name='Tower', Zone_or_Space_Name=where) == others
    idf.removeidfobject(space)
    assert zones_with('ZoneEarthtube', Zone_Name=KEYS[0]) == KEYS[1:]
    assert zones_with('AirLoopHVAC:SupplyPlenum', Name='Plenum', Zone_Name=KEYS[1]) == KEYS[:1]
    assert zones_with('AirLoopHVAC:ReturnPlenum', Name='Plenum', Zone_Name=KEYS[1]) == KEYS[:1]

    # A radiant system that another zone has in its list, and which cools a surface of these ones (as in the example
    # files RadLoTempHydrHeatCoolMultiZone and VentilatedSlab_SeriesSlabs of EnergyPlus), by itself or in a group
    floors = [f'{key}_GroundFloor_0_0_0' for key in KEYS]
    group = idf.newidfobject('ZoneHVAC:LowTemperatureRadiant:SurfaceGroup', Name='Both Floors')
    slabs = idf.newidfobject('ZoneHVAC:VentilatedSlab:SlabGroup', Name='Slabs', Zone_1_Name=KEYS[0],
                             Surface_1_Name=floors[0])
    for number, floor in enumerate(floors, start=1):
        setattr(group, f'Surface_{number}_Name', floor.upper())
    # (the partitions of the zone between them, which has no occupants: that with the zone 1, and that with the zone 2)
    partitions = 'Block1:Zone3_Partition_2_0_0', 'Block1:Zone3_Partition_4_0_10000'
    surface, cold = 'Surface_Name_or_Radiant_Surface_Group_Name', dict(Cooling_Water_Inlet_Node_Name='Cold water')
    for kind in ('VariableFlow', 'ConstantFlow'):
        radiant = f'ZoneHVAC:LowTemperatureRadiant:{kind}'
        for name, others in ((floors[0].upper(), KEYS[1:]), (floors[1], KEYS[:1]), ('BOTH FLOORS', []),
                             (partitions[0], KEYS[1:]), (partitions[1], KEYS[:1]),
                             ('Block1:Zone3_GroundFloor_0_0_0', KEYS), ('', KEYS)):
            fields = {'Name': 'Radiant', 'Zone_Name': 'Block1:Zone3', surface: name}
            assert zones_with(radiant, **fields, **cold) == others, name
            assert zones_with(radiant, **fields) == KEYS                    # (without cold water)
    assert zones_with('ZoneHVAC:LowTemperatureRadiant:Electric', Name='Radiant', **{surface: 'Both floors'}) == KEYS
    # The slabs of a group, which the list of one zone has, and the zone of each one of them (VentilatedSlab_SeriesSlabs
    # of the example files): by the zone, by the surface, and all of them
    for zone, floor, others in ((KEYS[0].upper(), 'Another', KEYS[1:]), ('Another', floors[0].upper(), KEYS[1:]),
                                ('Another', 'Another', KEYS), ('', '', KEYS)):
        slabs.Zone_1_Name, slabs.Surface_1_Name = zone, floor
        assert zones_with('ZoneHVAC:VentilatedSlab', Name='Slab', **{surface: 'SLABS'}) == others
    slabs.Zone_1_Name, slabs.Zone_10_Name = KEYS
    assert zones_with('ZoneHVAC:VentilatedSlab', Name='Slab', **{surface: 'Slabs'}) == []
    assert zones_without_cooling(idf, KEYS) == KEYS                         # (no slab is of the group)
    # ... or the zone next to it, if the model does not have its surface
    partition = idf.getobject('BuildingSurface:Detailed', partitions[0])
    [other_side] = [obj for obj in idf.idfobjects['BuildingSurface:Detailed']
                    if obj.Outside_Boundary_Condition_Object.upper() == partitions[0].upper()]
    idf.removeidfobject(other_side)
    partition.Outside_Boundary_Condition, partition.Outside_Boundary_Condition_Object = 'Zone', KEYS[0].upper()
    assert zones_with('ZoneHVAC:VentilatedSlab', Name='Slab', **{surface: partitions[0]}) == KEYS[1:]


#: What each HVAC object of the IDD of EnergyPlus that names a zone, or a space of one, may do with it if it is not in
#: the list of the zone (the versions 9.4 to 26.2; the HVACTemplate objects are in test_the_templates)
NAME_A_ZONE = {kind: types.split() for kind, types in {
    'cools it': '''
        AirLoopHVAC:ReturnPlenum AirLoopHVAC:SupplyPlenum AirTerminal:SingleDuct:ParallelPIU:Reheat
        ZoneCoolTower:Shower ZoneEarthtube ZoneHVAC:VentilatedSlab:SlabGroup''',
    # (but for the surfaces that the radiant systems and the slabs have in other zones)
    'nothing: it needs the list of the zone': '''
        SpaceHVAC:EquipmentConnections SpaceHVAC:ZoneEquipmentMixer SpaceHVAC:ZoneEquipmentSplitter
        SpaceHVAC:ZoneReturnMixer WaterHeater:HeatPump:PumpedCondenser WaterHeater:HeatPump:WrappedCondenser
        ZoneHVAC:EquipmentConnections ZoneHVAC:HighTemperatureRadiant ZoneHVAC:LowTemperatureRadiant:ConstantFlow
        ZoneHVAC:LowTemperatureRadiant:Electric ZoneHVAC:LowTemperatureRadiant:VariableFlow ZoneHVAC:OutdoorAirUnit
        ZoneHVAC:RefrigerationChillerSet ZoneHVAC:VentilatedSlab''',
    'nothing: it controls something by the zone, or sizes it': '''
        AirConditioner:VariableRefrigerantFlow AirLoopHVAC:Unitary:Furnace:HeatCool AirLoopHVAC:Unitary:Furnace:HeatOnly
        AirLoopHVAC:UnitaryHeatCool AirLoopHVAC:UnitaryHeatOnly AirLoopHVAC:UnitaryHeatPump:AirToAir
        AirLoopHVAC:UnitaryHeatPump:AirToAir:MultiSpeed AirLoopHVAC:UnitaryHeatPump:WaterToAir AirLoopHVAC:UnitarySystem
        AirflowNetwork:ZoneControl:PressureController AvailabilityManager:HybridVentilation
        AvailabilityManager:NightCycle AvailabilityManager:NightVentilation AvailabilityManager:OptimumStart
        Controller:MechanicalVentilation Controller:OutdoorAir DesignSpecification:OutdoorAir:SpaceList
        PlantEquipmentOperation:ChillerHeaterChangeover SetpointManager:SingleZone:Cooling
        SetpointManager:SingleZone:Heating SetpointManager:SingleZone:OneStageCooling
        SetpointManager:SingleZone:OneStageHeating SetpointManager:SingleZone:Reheat Sizing:Zone
        ZoneControl:ContaminantController ZoneControl:Humidistat ZoneControl:Thermostat
        ZoneControl:Thermostat:StagedDualSetpoint ZoneControl:Thermostat:ThermalComfort
        ZoneHVAC:EnergyRecoveryVentilator:Controller ZoneHVAC:TerminalUnit:VariableRefrigerantFlow''',
    'it takes to it the air of outdoors or of another zone, or takes its own away': '''
        AirflowNetwork:IntraZone:Linkage AirflowNetwork:IntraZone:Node AirflowNetwork:MultiZone:Zone
        ZoneAirBalance:OutdoorAir ZoneCrossMixing ZoneHVAC:ExhaustControl ZoneInfiltration:DesignFlowRate
        ZoneInfiltration:EffectiveLeakageArea ZoneInfiltration:FlowCoefficient ZoneMixing ZoneRefrigerationDoorMixing
        ZoneThermalChimney ZoneVentilation:DesignFlowRate ZoneVentilation:WindandStackOpenArea''',
    # EnergyPlus takes it as an internal gain, which may be negative
    'it is there for another purpose, and leaves it its heat or its cold': '''
        AirTerminal:SingleDuct:UserDefined AirflowNetwork:Distribution:Linkage Chiller:Electric:ASHRAE205
        Coil:Cooling:DX Coil:Cooling:DX:MultiSpeed Coil:Cooling:DX:SingleSpeed Coil:Cooling:DX:TwoSpeed
        Coil:Heating:DX:MultiSpeed Coil:Heating:DX:SingleSpeed Coil:UserDefined Duct:Loss:Conduction
        ElectricLoadCenter:Distribution ElectricLoadCenter:Inverter:FunctionOfPower
        ElectricLoadCenter:Inverter:LookUpTable ElectricLoadCenter:Inverter:Simple ElectricLoadCenter:Storage:Battery
        ElectricLoadCenter:Storage:Converter ElectricLoadCenter:Storage:LiIonNMCBattery
        ElectricLoadCenter:Storage:Simple ElectricLoadCenter:Transformer Fan:SystemModel
        Generator:FuelCell:AuxiliaryHeater Generator:FuelCell:PowerModule Generator:MicroCHP
        HeaderedPumps:ConstantSpeed HeaderedPumps:VariableSpeed
        Pipe:Indoor PlantComponent:UserDefined Pump:ConstantSpeed Pump:VariableSpeed Pump:VariableSpeed:Condensate
        Refrigeration:Case Refrigeration:CompressorRack Refrigeration:Condenser:AirCooled Refrigeration:SecondarySystem
        Refrigeration:System Refrigeration:TranscriticalSystem Refrigeration:WalkIn ThermalStorage:ChilledWater:Mixed
        ThermalStorage:ChilledWater:Stratified ThermalStorage:HotWater:Stratified WaterHeater:Mixed
        WaterHeater:Stratified WaterUse:Equipment WaterUse:Storage ZoneHVAC:ForcedAir:UserDefined'''}.items()}
#: The groups of the IDD with the building, its internal gains (among them, ZoneBaseboard:OutdoorTemperatureControlled,
#: which only heats) and its models of the air
NOT_HVAC = {'Thermal Zones and Surfaces', 'Advanced Construction, Surface, Zone Concepts', 'Internal Gains',
            'Room Air Models', 'Daylighting', 'Simulation Parameters', 'Hybrid Model', 'HVAC Templates'}


def _name_a_zone(idd):
    """The fields of the HVAC objects of an IDD that name a zone, a space or a list of them, by the types of these."""
    from eppy.bunchhelpers import makefieldname

    group = object_type = ''
    fields, zones, named = [], set(), {}
    for line in idd.read_text(encoding='latin-1').splitlines():
        if line.startswith('!'):
            continue
        if re.match(r'[A-Za-z][\w:-]+\s*,', line) and not re.match(r'[AN]\d+\s*,', line):
            object_type = line.split(',')[0].strip()
        found = re.search(r'\\(group|field|object-list|reference)\s+(.*)', line)
        if not found:
            continue
        key, value = found.group(1), found.group(2).strip()
        if key == 'group':
            group = value
        elif key == 'field':
            fields.append((group, object_type, value, set()))
        elif key == 'object-list':
            fields[-1][-1].add(value)
        elif object_type in ('Zone', 'ZoneList', 'Space', 'SpaceList'):
            zones.add(value)                                        # (the lists of names in which these are)
    for group, object_type, field, lists in fields:
        if group not in NOT_HVAC and (lists & zones or re.search(r'\b(Zone|Space)( \d+)? Name\b', field)):
            named.setdefault(object_type, []).append(makefieldname(field))
    return named


def test_every_object_that_names_a_zone_is_known():
    # A type of another version of EnergyPlus that is not in the table is one whose effect nobody has looked at: it may
    # cool a zone that has nothing in its list, as those of the first kind, which zones_without_cooling reads
    idds = {version: default_energyplus_folder(version) / 'Energy+.idd' for version in SUPPORTED_ENERGYPLUS_VERSIONS}
    installed = {version: idd for version, idd in idds.items() if idd.exists()}
    if not installed:
        pytest.skip('needs an EnergyPlus')
    known = {object_type for types in NAME_A_ZONE.values() for object_type in types}
    assert len(known) == sum(map(len, NAME_A_ZONE.values()))
    for version, idd in installed.items():
        named = _name_a_zone(idd)
        assert len(named) > 80 and not set(named) - known, (version, sorted(set(named) - known))


@needs_inputs
def test_what_the_objects_that_name_a_zone_do(tmp_path):
    # An object of each type of the table that names the first zone, which only has a radiator in its list
    idf, named = _model(tmp_path, 'exrad'), _name_a_zone(IDD_25_1)
    idf.newidfobject('ZoneHVAC:VentilatedSlab', Name='Slab', Surface_Name_or_Radiant_Surface_Group_Name='An Object')
    count = 0
    for kind, types in NAME_A_ZONE.items():
        for object_type in set(types) & set(named) - {'ZoneHVAC:EquipmentConnections'}:
            added = idf.newidfobject(object_type)
            setattr(added, added.fieldnames[1], 'An object')
            for field in named[object_type]:
                setattr(added, field, KEYS[0].upper())
            assert zones_without_cooling(idf, KEYS) == (KEYS[1:] if kind == 'cools it' else KEYS), object_type
            idf.removeidfobject(added)
            count += 1
    assert count > 90
    # The air of the loop that leaks from a terminal into another zone, which the terminals have since EnergyPlus 26.1
    terminal = SimpleNamespace(Backdraft_Damper_Leakage_Zone_Name=KEYS[0])
    objects = {'AirTerminal:SingleDuct:ParallelPIU:Reheat': [terminal]}
    assert existing._cooled_without_a_list(SimpleNamespace(idfobjects=defaultdict(list, objects))) == {
        '', KEYS[0].upper()}


@needs_inputs
def test_the_central_air(tmp_path):
    idf = _model(tmp_path, 'exrad')
    unit = idf.newidfobject('ZoneHVAC:AirDistributionUnit', Name='Unit',
                            Air_Terminal_Object_Type='AirTerminal:SingleDuct:ConstantVolume:NoReheat')
    _equip(idf, ('ZoneHVAC:AirDistributionUnit', 'Unit'))
    # An air distribution unit without an air loop: not certain
    assert zones_without_cooling(idf, KEYS) == KEYS[1:]

    def loop(name, *components):
        """An air loop with a branch of these components."""
        idf.newidfobject('AirLoopHVAC', Name=name, Branch_List_Name=f'{name} branches')
        idf.newidfobject('BranchList', Name=f'{name} branches', Branch_1_Name=f'{name} branch')
        branch = idf.newidfobject('Branch', Name=f'{name} branch')
        for number, component in enumerate(components, start=1):
            for field, value in (('Object_Type', component), ('Name', component), ('Inlet_Node_Name', f'In {number}'),
                                 ('Outlet_Node_Name', f'Out {number}')):
                setattr(branch, f'Component_{number}_{field}', value)
        return branch

    branch = loop('Heating', 'Fan:ConstantVolume', 'Coil:Heating:Fuel', 'CoilSystem:Heating:DX')
    assert zones_without_cooling(idf, KEYS) == KEYS
    heats = {'AirLoopHVAC:UnitaryHeatOnly', 'AirLoopHVAC:Unitary:Furnace:HeatOnly', 'Fan:SystemModel',
             'Coil:Heating:Water'}
    for component in heats | {'Coil:Cooling:DX:SingleSpeed', 'CoilSystem:Cooling:DX', 'AirLoopHVAC:UnitarySystem',
                              'AirLoopHVAC:OutdoorAirSystem', 'EvaporativeCooler:Direct:CelDekPad', 'Coil:UserDefined',
                              'AirLoopHVAC:Unitary:Furnace:HeatCool', 'HeatExchanger:AirToAir:SensibleAndLatent'}:
        branch.Component_2_Object_Type = component
        assert zones_without_cooling(idf, KEYS) == (KEYS if component in heats else KEYS[1:]), component
    branch.Component_2_Object_Type = 'Coil:Heating:Fuel'
    # ... in any of its branches (as in those with two ducts)
    idf.getobject('BranchList', 'Heating branches').Branch_2_Name = 'Another duct'
    assert zones_without_cooling(idf, KEYS) == KEYS[1:]                     # (which is not in the model)
    duct = idf.newidfobject('Branch', Name='Another duct', Component_1_Object_Type='Coil:Cooling:Water',
                            Component_1_Name='Coil')
    assert zones_without_cooling(idf, KEYS) == KEYS[1:]
    duct.Component_1_Object_Type = 'Coil:Heating:Water'
    assert zones_without_cooling(idf, KEYS) == KEYS
    # The air terminals that take the air of the loop to the zone as it is, or heat it
    for terminal, cannot in (('SingleDuct:VAV:Reheat', True), ('SingleDuct:ConstantVolume:Reheat', True),
                             ('SingleDuct:ConstantVolume:CooledBeam', False), ('SingleDuct:Mixer', False),
                             ('SingleDuct:ConstantVolume:FourPipeInduction', False), ('DualDuct:VAV', False)):
        unit.Air_Terminal_Object_Type = f'AirTerminal:{terminal}'
        assert zones_without_cooling(idf, KEYS) == (KEYS if cannot else KEYS[1:]), terminal
    unit.Air_Terminal_Object_Type = 'AirTerminal:SingleDuct:VAV:NoReheat'
    # All the air loops of the model, since the zone may be of any of them; and a branch that is not in the model
    other = loop('Cooling', 'Coil:Cooling:Water')
    assert zones_without_cooling(idf, KEYS) == KEYS[1:]
    other.Component_1_Object_Type = 'Coil:Heating:Water'
    assert zones_without_cooling(idf, KEYS) == KEYS
    other.Name = 'Another branch'
    assert zones_without_cooling(idf, KEYS) == KEYS[1:]


# The programs -------------------------------------------------------------------------------------------------------

def test_the_lines():
    # The programs of a zone that nothing cools are those of the others without some of their lines, but for these: the
    # load to the setpoints that says that it was heated, the conditions without the cooling setpoint and, with the
    # setpoints of the PMV, the aPMV beyond its scale and the heating setpoint of the thermostat, for the rule
    windows, heated = ['A', 'B'], 'if Z_LoadToSetpoint <= 0'
    default = {'if (load_read_Z <= 0) && (mm_outdoor == 1)', 'if mm_index > mm_vsp'}
    scale = {'if (adap_coeff_Z*mm_index) > 1', 'set mm_index = 0 - mm_index'}
    thermostat = {'if mm_band_Z > 0', 'set mm_low_t_Z = (ThermostatHeating_Z + radt_read_Z)/2'}
    kinds = [(pl.format_lines(pl.APPLY_AST_MIXED_MODE_EXISTING_HVAC, zone='Z'),
              pl.format_lines(pl.APPLY_AST_MIXED_MODE_WITHOUT_COOLING, zone='Z'), {heated}),
             (pl.format_lines(pl.SET_WINDOW_OPERATION_EXISTING_HVAC, window='A'),
              pl.format_lines(pl.SET_WINDOW_OPERATION_WITHOUT_COOLING, window='A'), {'if A_LoadToSetpoint <= 0'})]
    for lines, arguments, changed in (
            (wr.rule_program_lines, ('Z', windows, True), set()),
            (wr.automatic_rule_program_lines, ('Z', windows, True), set()),
            (ao.default_program_lines, ('Z', windows, True),
             {heated, 'if (Z_OutT < Z_OpT) && (Z_OutT > MinOutTemp)'}),
            (ao.opening_program_lines, ('Z', True), {heated}),
            (mm.program_lines, ('PMV', 'Z', windows, True, False), default),
            (mm.program_lines, ('aPMV', 'Z', windows, True, False), default | scale),
            (mm.program_lines, ('ePMV', 'Z', windows, True, True), thermostat),
            (mm.program_lines, ('aPMV', 'Z', windows, True, True), scale | thermostat)):
        assert lines(*arguments) == lines(*arguments, cooling=True)
        kinds.append((lines(*arguments), lines(*arguments, cooling=False), changed))
    for usual, own, changed in kinds:
        # (three lines each one of those two blocks)
        assert set(own) - set(usual) == changed and own != usual
        assert len(own) <= len(usual) + 3 * len(changed & (scale | thermostat)) // 2
        # A negative load to the setpoints is a cooling that nothing gives: no line looks for it
        assert not any(f'{load} {sign} 0' in line for line in own for load in ('LoadToSetpoint', 'load_read_Z')
                       for sign in ('==', '<', '>='))
        assert not any(name in line for line in own for name in ('HotIfOpen', 'WinFrom', 'WinReason_Z = 5'))
        # EnergyPlus allows five levels of nested IF blocks
        depth = most = 0
        for line in own:
            word = line.split()[0].lower()
            depth += (word == 'if') - (word == 'endif')
            most = max(most, depth)
        assert depth == 0 and most <= 5
    # The regimes of the custom model with 'hvac_off' or 'hvac_on' begin as ApplyAST_<zone>
    first = pl.format_lines(pl.HEATING_OFF_FROM_LOAD, zone='Z')
    assert first == [heated, *pl.format_lines(pl.HVAC_OFF_FROM_LOAD, zone='Z')[1:]] == kinds[0][1][:len(first)]


@pytest.mark.parametrize('control', [0, 1, 2, 3])
def test_default_is_that_of_a_zone_that_never_reaches_its_cooling_setpoint(control):
    # The programs of a zone that nothing cools, against those of the other zones without the cooling that its
    # thermostat asks for and with a cooling setpoint that it does not reach, in the three HVAC modes
    rng = np.random.default_rng(20261229 + control)
    modes = [0.0, 1.0, 2.0, 2.0, 2.0] if control in (0, 1) else [0.0, 2.0, 2.0, 2.0]
    own, usual = (erl_of(zone_programs(existing_hvac=True, opening_factor=True, cooling=cooling))
                  for cooling in (False, True))
    above = {True: 0, False: 0}
    for _ in range(4000):
        operative, outdoor, cooling = rng.uniform(20, 36), rng.uniform(5, 34), 0.0
        heating = 300.0 if rng.random() < 0.15 else 0.0
        if operative > ACST:
            cooling, heating = rng.choice([0.0, 900.0]), 0.0
        given = dict(heating=heating, occupants=float(rng.integers(0, 4)), wind=rng.uniform(0, 11),
                     control=float(control), mode=rng.choice(modes), design_day=float(rng.random() < 0.05),
                     narrowest_difference=1.0)
        found = run_timestep(own, operative, outdoor, cooling=cooling, **given)
        expected = run_timestep(usual, operative, outdoor, high=UNREACHABLE, **given)
        assert found == tuple(ACST if value == UNREACHABLE else value for value in expected), given
        if operative > ACST and given['mode'] == 2:
            above[found[3] > 0] += 1
    assert above[True] > 400 and above[False] > 400


def test_when_the_windows_open_with_default():
    erl = erl_of(zone_programs(existing_hvac=True, cooling=False))
    opened, closed = (55.0, -55.0, STEP, 0.4), (ACST, AHST, 0.0, 0.0)
    # Above the cooling setpoint, with the cooling that the thermostat asks for, and with none
    for operative in (ACST, 31.0, 45.0):
        assert run_timestep(erl, operative, 24.0, cooling=2000.0) == opened, operative
        assert run_timestep(erl, operative, 24.0) == opened, operative
    # What it always was: warmer than its ventilation setpoint, the outdoor air cooler than the zone and above its
    # minimum temperature, the wind, the occupants, the design days, and no heating
    assert run_timestep(erl, 25.1, 24.0) == opened and run_timestep(erl, VST, 24.0) == closed
    assert run_timestep(erl, 31.0, 31.0) == closed and run_timestep(erl, 31.0, 30.9) == opened
    assert run_timestep(erl, 31.0, 10.0) == closed and run_timestep(erl, 31.0, 10.1) == opened
    assert run_timestep(erl, 31.0, 24.0, wind=10.1) == closed
    assert run_timestep(erl, 31.0, 24.0, occupants=0.0) == (100.0, -100.0, 0.0, 0.0)
    assert run_timestep(erl, 31.0, 24.0, design_day=1.0) == closed
    assert run_timestep(erl, 26.0, 24.0, heating=100.0) == closed
    # With the programs of the other zones they are closed at the cooling setpoint and while it asks for cooling
    usual = erl_of(zone_programs(existing_hvac=True))
    assert run_timestep(usual, ACST, 24.0) == run_timestep(usual, 27.0, 24.0, cooling=100.0) == closed


def _drift(steps, seed):
    """The temperatures of a zone that drifts around and above its setpoints, and of the outdoor air."""
    rng = np.random.default_rng(seed)
    operative, outdoor = np.empty(steps), np.empty(steps)
    level, air = 28.0, 20.0
    for step in range(steps):
        level = operative[step] = float(np.clip(level + rng.uniform(-0.6, 0.6), 20.5, 34.0))
        air = outdoor[step] = float(np.clip(air + 0.02 * (20 - air) + rng.uniform(-1.2, 1.2), 6.0, 34.0))
    return rng, operative, outdoor


@pytest.mark.parametrize('control', [0, 2])
def test_the_rule_is_that_of_a_zone_that_never_reaches_its_cooling_setpoint(control):
    # The same in 5000 timesteps in a row, whose state is that of the timesteps before
    steps = 5000
    rng, operative, outdoor = _drift(steps, 20261229 + control)
    radiant = operative + rng.uniform(-0.8, 1.6, steps)
    own, usual = rule_tests._rule(True, cooling=False), rule_tests._rule(True)
    reasons = np.empty(steps)
    for step in range(steps):
        heating = 300.0 if rng.random() < 0.1 else 0.0
        given = dict(operative=operative[step], outdoor=outdoor[step], radiant=radiant[step],
                     air=2 * operative[step] - radiant[step], heating=heating, occupants=float(rng.random() < 0.95),
                     wind=rng.uniform(0, 10.6), control=float(control), design_day=float(rng.random() < 0.01))
        cooling = 900.0 if operative[step] > ACST and not heating else 0.0
        found = rule_tests._timestep(own, cooling=cooling, **given)
        expected = rule_tests._timestep(usual, high=UNREACHABLE, **given)
        assert found == tuple(ACST if value == UNREACHABLE else value for value in expected), step
        reasons[step] = own.get('WinReason_Z')
        assert reasons[step] == usual.get('WinReason_Z') != 5, step
    assert set(reasons) == {0, 1, 2, 3, 4, 6}
    assert ((reasons == 1) & (operative > ACST)).sum() > 500


def test_when_the_windows_open_with_the_rule():
    def reason(operative, outdoor, cooling=900.0, cooled=False, **others):
        erl = rule_tests._rule(True, cooling=cooled)
        result = rule_tests._timestep(erl, operative, outdoor, operative + 1, operative - 1, cooling=cooling, **others)
        assert (result == rule_tests.OPENED) == (erl.get('WinReason_Z') == 1)
        return erl.get('WinReason_Z')

    # A zone at 31 °C, with outdoor air at 24 °C: the windows would not bring it below its cooling setpoint (5)
    assert reason(31.0, 24.0, cooled=True) == 5 and reason(31.0, 24.0) == 1
    # The other conditions are the same: an outdoor air that is not cooler than that of the zone (2); no need of them
    # (3); a zone that would be cold with all of its air from outdoors (4), although it is above its cooling setpoint;
    # and the heating, the minimum outdoor temperature and the wind (6)
    assert reason(31.0, 30.0) == 2 and reason(31.0, 29.9) == 1
    assert reason(25.0, 22.0, cooling=0.0) == 3
    assert reason(29.0, 12.0) == 4 and reason(29.0, 12.1) == 1
    assert reason(26.0, 22.0, cooling=0.0, heating=100.0) == 6 and reason(31.0, 24.0, wind=10.1) == 6
    assert reason(31.0, 24.0, occupants=0.0) == reason(31.0, 24.0, design_day=1.0) == 0
    # They stay open while the zone gets warmer
    erl = rule_tests._rule(True, cooling=False)
    for operative in (27.5, 28.5, 29.5, 31.0):
        result = rule_tests._timestep(erl, operative, 24.0, operative + 1, operative - 1, cooling=900.0)
        assert result == rule_tests.OPENED, operative


@pytest.mark.parametrize('mode', ['default', 'rule'])
def test_the_automatic_opening_is_that_of_a_zone_that_never_reaches_its_cooling_setpoint(mode):
    # Ventilation control 4, in a zone whose air follows its heat balance (that of the tests of the automatic opening)
    steps = 4000
    rng = np.random.default_rng(20261229)

    def drift(low, high, step):
        return (low + high) / 2 + (high - low) / 2 * np.sin(np.cumsum(rng.uniform(-step, step, steps)))

    drifts = dict(radiant=drift(20.0, 36.0, 0.3), gains=drift(-300.0, 3500.0, 0.5), changes=drift(10.0, 200.0, 0.3),
                  outdoor=drift(6.0, 34.0, 0.3), leak=drift(0.0, 2.0, 0.3))
    own, usual = (automatic_tests._Room(automatic_tests._zone(mode, True, cooling=cooling),
                                        radiant=drifts['radiant'][0]) for cooling in (False, True))
    above = {True: 0, False: 0}
    for step in range(steps):
        for name, values in drifts.items():
            setattr(own, name, values[step])
            setattr(usual, name, values[step])
        heating = 300.0 if rng.random() < 0.05 else 0.0
        given = dict(heating=heating, occupants=float(rng.random() < 0.95), wind=rng.uniform(0, 10.4),
                     design_day=float(rng.random() < 0.01), system=(rng.uniform(0, 80), 0.0))
        operative = own.operative
        assert operative == usual.operative, step
        # (the load to the setpoints is what the cooling and the heating coils give in these programs)
        opening = own.step(cooling=900.0 if operative > ACST and not heating else 0.0, **given)
        assert opening == usual.step(high=UNREACHABLE, **given), step
        if mode == 'rule':
            assert own.erl.get('WinReason_Z') == usual.erl.get('WinReason_Z') != 5, step
        if operative > ACST:
            above[opening > 0] += 1
    assert above[True] > 400 and above[False] > 100


# The models ---------------------------------------------------------------------------------------------------------

def _add(idf, **arguments):
    """The ACCIS of 'ex_mm' in a model."""
    from accim.sim.accis import add_accis_to_idf

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return add_accis_to_idf(idf, script_type='ex_mm', **dict(ARGUMENTS, **arguments))


def _modify(idf, **arguments):
    from accim.sim.accis import modify_accis

    modify_accis(idf, **dict(dict(comfort_standard=1, category=2, comfort_mode=3, hvac_mode=2), **arguments))


def _assert_notes(lines, again):
    """That the summary of check 2 says that the first zone, which nothing cools, has the programs of the zones that are
    cooled, and the second one, which is cooled, those of the others."""
    first, second = [line for line in lines if 'Note: the HVAC systems' in line]
    assert f"'{ZONES[0]}' cannot cool them, but their windows close at the cooling setpoint" in first
    assert f"'{ZONES[1]}' can cool them, but their windows open above the cooling setpoint too" in second
    assert again in first and again in second


def _give_ideal_loads(idf, *keys):
    """An ideal loads air system in some zones: the backup of accim, after their radiators."""
    existing.add_ideal_loads_backups(SimpleNamespace(idf=idf, ems_zones=keys, ideal_loads_backups=[],
                                                     log=lambda text: None))


def _expected(idf, zone, cooling, mode='default', automatic=False):
    """The programs that decide when the windows of a zone open, by name."""
    windows = control_tests._windows(programs_of(idf), zone)
    assert len(windows) == 3
    zone_lines, window_lines = (
        (pl.APPLY_AST_MIXED_MODE_EXISTING_HVAC, pl.SET_WINDOW_OPERATION_EXISTING_HVAC) if cooling
        else (pl.APPLY_AST_MIXED_MODE_WITHOUT_COOLING, pl.SET_WINDOW_OPERATION_WITHOUT_COOLING))
    programs = {f'ApplyAST_{zone}': pl.format_lines(zone_lines, zone=zone)}
    programs.update({f'SetWindowOperation_{window}': pl.format_lines(window_lines, window=window)
                     for window in windows})
    if automatic:
        programs[f'SetAutoOpening_{zone}'] = ao.opening_program_lines(zone, True, cooling)
    if automatic and mode == 'default':
        programs[f'ApplyAutoOpening_{zone}'] = ao.default_program_lines(zone, windows, True, cooling)
    if mode == 'rule':
        lines = wr.automatic_rule_program_lines if automatic else wr.rule_program_lines
        programs[f'ApplyWindowRule_{zone}'] = lines(zone, windows, True, cooling)
    return programs


def _assert_programs(idf, cooled=(), mode='default', automatic=False):
    """That the programs of each zone are those of its equipment, and that there are no others of the modes."""
    programs = programs_of(idf)
    expected = {}
    for zone in ZONES:
        assert programs_without_cooling(idf, zone) == (zone not in cooled)
        expected.update(_expected(idf, zone, zone in cooled, mode, automatic))
    for name, lines in expected.items():
        assert programs[name] == lines, name
    prefixes = ('ApplyAST_', 'SetWindowOperation_', ao.OPENING_PREFIX, ao.APPLY_PREFIX, wr.PROGRAM_PREFIX)
    assert {name for name in programs if name.startswith(prefixes)} == set(expected)


@needs_inputs
def test_the_programs_of_a_model_with_both_kinds_of_zones(tmp_path):
    # The model with electric radiators, with an ideal loads air system in one of its zones: whatever the ventilation
    # control and the mode that modify_accis gives to the ACCIS that the model already has, the programs of each zone
    # are those of its equipment
    idf = _model(tmp_path, 'exrad')
    _give_ideal_loads(idf, KEYS[1])
    assert zones_without_cooling(idf, KEYS) == KEYS[:1]
    _add(idf)
    _modify(idf, ventilation_control=0)
    _assert_programs(idf, ZONES[1:])
    stock = programs_of(idf)
    for mode in ('rule', 'default'):
        for control in (0, 4, 2, 1, 4, 3):
            _modify(idf, ventilation_control=control, mixed_mode_control=mode)
            _assert_programs(idf, ZONES[1:], mode, control == 4)
    # ... with nothing left of the others
    assert programs_of(idf).keys() == stock.keys()
    # The option of 'default' is the same in both
    _modify(idf, hvac_off_with_windows_open=True)
    _assert_programs(idf, ZONES[1:])
    assert all(f'ApplyHVACoff_{zone}' in programs_of(idf) for zone in ZONES)


@needs_inputs
def test_the_parameters_of_a_study(tmp_path):
    # The same with the functions of the parametric module, which change the options of the models of a study
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis

    idf = _model(tmp_path, 'exrad')
    _give_ideal_loads(idf, KEYS[1])
    _add(idf)
    _assert_programs(idf, ZONES[1:])
    for mode, control in (('rule', 0), ('rule', 4), ('default', 4), ('default', 2)):
        param_accis.modify_MixedModeCtrl(idf, mode)
        param_accis.modify_VentCtrl(idf, control)
        _assert_programs(idf, ZONES[1:], mode, control == 4)


@needs_inputs
def test_the_zones_without_equipment(tmp_path):
    # The occupied zones of a model in mixed mode with its HVAC systems that have none have the same programs as the
    # others, so they are zones that nothing cools
    idf = _model(tmp_path, 'exptac')
    for object_type in ('ZoneHVAC:EquipmentConnections', 'ZoneControl:Thermostat',
                        'ZoneControl:Thermostat:OperativeTemperature'):
        for obj in list(idf.idfobjects[object_type]):
            if KEYS[0] in str(obj.fieldvalues[1:3]):
                idf.removeidfobject(obj)
    _add(idf)
    _modify(idf, ventilation_control=4, mixed_mode_control='rule')
    _assert_programs(idf, ZONES[1:], 'rule', True)


@needs_inputs
def test_a_second_call_follows_the_equipment(tmp_path):
    # The model with radiators that gets the backup ideal loads air systems in a later call: its zones can be cooled, so
    # the programs that it had are those of the other zones then, and so are those of its options and the regimes of its
    # custom model with the condition 'hvac_off'
    options = dict(ventilation_control=4, mixed_mode_control='rule')

    def regime_lines(idf, zone):
        return programs_of(idf)[f'SelectCustomRegime_{zone}']

    def with_options(idf):
        from accim.sim.accis import modify_accis

        modify_accis(idf, comfort_standard=99, category=80, comfort_mode=3, hvac_mode=2, custom_regimes=REGIMES,
                     **options, **SCALAR)
        return idf

    (tmp_path / 'a').mkdir()
    idf = _model(tmp_path / 'a', 'exrad')
    _add(idf)
    with_options(idf)
    _assert_programs(idf, (), 'rule', True)
    for zone in ZONES:
        assert cr.hvac_off_lines(idf, zone) == pl.format_lines(pl.HEATING_OFF_FROM_LOAD, zone=zone)
        assert set(cr.hvac_off_lines(idf, zone)) <= set(regime_lines(idf, zone))
        assert cr.custom_regimes_of(idf)[zone] == tuple(REGIMES)
    before = programs_of(idf)
    _add(idf)                                                   # (the same equipment: nothing changes)
    assert programs_of(idf) == before
    _add(idf, existing_hvac_ideal_loads_backup=True)
    _assert_programs(idf, ZONES, 'rule', True)
    for zone in ZONES:
        assert cr.hvac_off_lines(idf, zone) == pl.format_lines(pl.HVAC_OFF_FROM_LOAD, zone=zone)
        assert f'if {zone}_LoadToSetpoint == 0' in regime_lines(idf, zone)
        assert f'if {zone}_LoadToSetpoint <= 0' not in regime_lines(idf, zone)
        assert cr.custom_regimes_of(idf)[zone] == tuple(REGIMES)
    # ... which are those of the model that got everything at once
    (tmp_path / 'b').mkdir()
    once = _model(tmp_path / 'b', 'exrad')
    _add(once, existing_hvac_ideal_loads_backup=True)
    assert programs_of(with_options(once)) == programs_of(idf)

    # The other way round, without the ideal loads: also if a program of a zone is already of its kind (that of a window
    # that the model did not have, for instance)
    for key in KEYS:
        [connections] = [obj for obj in idf.idfobjects['ZoneHVAC:EquipmentConnections'] if obj.Zone_Name == key]
        listed = idf.getobject('ZoneHVAC:EquipmentList', connections.Zone_Conditioning_Equipment_List_Name)
        listed.Zone_Equipment_2_Object_Type = listed.Zone_Equipment_2_Name = ''
    cooled = programs_of(idf)
    window = control_tests._windows(cooled, ZONES[0])[0]
    set_program_lines(idf.getobject('EnergyManagementSystem:Program', f'SetWindowOperation_{window}'),
                      before[f'SetWindowOperation_{window}'])
    # ... and the zone in which a program is not that of accim keeps all of its own
    apply_ast = idf.getobject('EnergyManagementSystem:Program', f'ApplyAST_{ZONES[1]}')
    own = [*cooled[f'ApplyAST_{ZONES[1]}'], 'set Mine = 1']
    set_program_lines(apply_ast, own)
    _add(idf)
    found = programs_of(idf)
    assert found == {name: own if name == f'ApplyAST_{ZONES[1]}' else (cooled if ZONES[1] in name else before)[name]
                     for name in before}
    set_program_lines(apply_ast, own[:-1])
    _add(idf)
    assert programs_of(idf) == before


@needs_inputs
def test_the_models_made_before(tmp_path):
    # A model that accim made before 2026-12-29 has the programs of the zones that can be cooled in all its zones:
    # modify_accis gives it the options of those, which are the ones that it had, until the ACCIS is added to it again
    idf = _model(tmp_path, 'exrad')
    _add(idf)
    for zone in ZONES:
        for name, lines in _expected(idf, zone, cooling=True).items():
            set_program_lines(idf.getobject('EnergyManagementSystem:Program', name), lines)
    for mode, control in (('default', 4), ('rule', 0), ('rule', 4)):
        _modify(idf, ventilation_control=control, mixed_mode_control=mode)
        _assert_programs(idf, ZONES, mode, control == 4)
    _add(idf)
    _assert_programs(idf, (), 'rule', True)


# The setpoints based on the PMV ---------------------------------------------------------------------------------------

def test_the_programs_of_the_pmv():
    # 'default': above the cooling setpoint of the index (0.4), with the cooling that the thermostat asks for
    erl, usual = pmv_tests._zone(load=True, cooling=False), pmv_tests._zone(load=True)
    opened, closed = pytest.approx(pmv_tests._opened(0.4)), pmv_tests.CLOSED
    for index in (0.2, 0.4, 1.5):
        assert pmv_tests._timestep(erl, index, cooling=900.0) == opened
        assert pmv_tests._timestep(usual, index, cooling=900.0) == closed
    assert pmv_tests._timestep(erl, 0.0) == pmv_tests._timestep(erl, 0.7, heating=300.0) == closed
    assert pmv_tests._timestep(erl, 0.7, outdoor=25.0) == pmv_tests._timestep(erl, 0.7, occupants=0.0) == closed
    assert pmv_tests._timestep(erl, 0.7, design_day=1.0) == pmv_tests._timestep(erl, 0.7, mode=0.0) == closed
    # The aPMV of a PMV of 5 is -10.8 with the λ of the heating season by default: beyond the scale, with the sign of a
    # cold zone (-2.0 is that of a PMV of -5)
    for pmv, given in ((5.0, opened), (-5.0, closed)):
        for zone, expected in ((erl, given), (usual, closed)):
            assert pmv_tests._timestep(zone, pmv / (1 - 0.293 * pmv), coefficient=-0.293) == expected
    for index, cooling in (('ePMV', False), ('PMV', False), ('aPMV', True)):
        assert 'adap_coeff' not in str(mm.program_lines(index, 'Z', pmv_tests.WINDOWS, load=True, cooling=cooling))

    # 'rule': the zone at 25 °C, with an index of 0.7 that is 1 K above its cooling setpoint (0.3 for each kelvin until
    # the thermostat says it). The windows would not bring it below (5)
    def reason(can_cool=False, **others):
        erl = pmv_tests._zone(load=True, rule=True, cooling=can_cool)
        pmv_tests._timestep(erl, **dict(dict(index=0.7, outdoor=22.0, cooling=900.0, minimum_factor=1.0), **others))
        return erl.get('WinReason_Z')

    assert reason(can_cool=True) == 5 and reason() == 1
    assert reason(outdoor=24.0) == 2 and reason(index=-0.1) == 3 and reason(outdoor=16.0) == 4
    assert reason(cooling=0.0, heating=300.0) == 6
    assert reason(occupants=0.0) == reason(design_day=1.0) == 0
    assert reason(index=-10.8, coefficient=-0.293) == 1 and reason(index=-2.0, coefficient=-0.293) == 3

    # Far above the setpoints (45 °C, with an aPMV of 2.3 in the cooling season), the straight line from the index puts
    # the heating setpoint at 36 °C, and the zone would be cold with the windows open (4). The thermostat, which turned
    # it to 2 °C of the air with the surfaces at 46, says that it is 24 °C, and they open in the next timestep
    erl = pmv_tests._zone(load=True, rule=True, cooling=False)
    for decision, setpoint in ((4, 36.0), (1, 24.0), (1, 45 - 2.7 / 0.25)):
        pmv_tests._timestep(erl, 2.3, operative=45.0, cooling=900.0, thermostat=(2.0, 8.4))
        assert erl.get('WinReason_Z') == decision and erl.get('mm_low_t_Z') == pytest.approx(setpoint)


@pytest.mark.parametrize('rule', [False, True])
def test_check_2_of_the_pmv_expects_what_the_program_gives(rule):
    from accim.utils.verification import _pmv_mixed_mode_opening, _pmv_setpoint_temperatures

    count = 4000
    inputs = dict(mixed_mode=1.0, ventilation_setpoint_offset=0.05, min_outdoor_temp=12.0, max_wind_speed=6.0,
                  opening_factor_max_temp_diff=5.0, opening_factor_min_temp_diff=1.5, min_opening_factor=0.0,
                  mixed_mode_control=float(rule))
    given = pmv_tests._random_zone(count, 20261229 + rule)
    erl = pmv_tests._zone(True, rule, cooling=False)
    names = ['vent_open_factor_Z', *(['WinReason_Z', 'mm_low_t_Z', 'mm_high_t_Z', 'mm_vsp_t_Z', 'index_per_k_Z']
                                     if rule else [])]
    found = {name: np.empty(count) for name in names}
    for row in range(count):
        pmv_tests._timestep(erl, offset=0.05, minimum_outdoor=12.0, maximum_wind=6.0, widest=5.0, narrowest=1.5,
                            minimum_factor=0.0, **pmv_tests._at(given, row))
        for name in names:
            found[name][row] = erl.get(name)
    opening = found['vent_open_factor_Z']
    load = given['heating'] - given['cooling']
    values = dict(
        given, low=np.full(count, pmv_tests.LOW), high=np.full(count, pmv_tests.HIGH), without_cooling=True,
        occupied=given['occupants'] * STEP, hvac_off=load <= 0, cooled=given['cooling'], heated=given['heating'],
        found=opening, hours=STEP)
    if rule:
        values.update(low_temperature=found['mm_low_t_Z'], high_temperature=found['mm_high_t_Z'],
                      ventilation_temperature=found['mm_vsp_t_Z'])
    starts = np.zeros(count, dtype=bool)
    expected, setpoint, reasons = _pmv_mixed_mode_opening(values, inputs, starts)
    known = np.isfinite(expected)
    np.testing.assert_allclose(expected[known], opening[known], atol=1e-9)
    assert known.mean() > 0.97
    if rule:
        said = np.isfinite(reasons)
        np.testing.assert_array_equal(reasons[said], found['WinReason_Z'][said])
        assert set(reasons[said]) == {0, 1, 2, 3, 4, 6}
        # The setpoints as temperatures: the heating one, that of the thermostat of the previous timestep if it had it
        values.update(growth=found['index_per_k_Z'], thermostat=[
            np.r_[given['thermostat'][1:, side], np.nan] for side in (0, 1)])
        _, temperatures = _pmv_setpoint_temperatures(values, setpoint, starts)
        for name, variable in (('low_temperature', 'mm_low_t_Z'), ('high_temperature', 'mm_high_t_Z'),
                               ('ventilation_temperature', 'mm_vsp_t_Z')):
            np.testing.assert_allclose(temperatures[name][1:], found[variable][1:])
        assert np.isnan(temperatures['low_temperature'][0])
        line = _pmv_setpoint_temperatures(dict(values, without_cooling=False), setpoint, starts)[1]['low_temperature']
        assert (np.abs(line - found['mm_low_t_Z'])[1:] > 0.1).mean() > 0.2
        unknown = _pmv_setpoint_temperatures(dict(values, thermostat=None), setpoint, starts)[1]['low_temperature']
        np.testing.assert_allclose(unknown[np.isfinite(unknown)], line[np.isfinite(unknown)])
        assert 0 < np.isfinite(unknown).mean() < 0.8
    # Open above the cooling setpoint too, which the programs of the other zones do not do with 'default'
    above = given['index'] > pmv_tests.HIGH
    assert (above & (opening > 0)).sum() > 50
    others = _pmv_mixed_mode_opening(dict(values, without_cooling=False), inputs, starts)[0]
    assert (np.abs(others[known] - opening[known]) > 0.1).any()


@needs_inputs
def test_the_model_of_the_pmv(tmp_path):
    # The model with electric radiators, with an ideal loads air system in a zone
    from accim.sim import apmv

    idf = _model(tmp_path, 'exrad')
    _give_ideal_loads(idf, KEYS[1])
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.set_pmv_input_parameters(idf, clothing_insulation=0.6, activity_level=120, air_velocity=0.1, verbose=False)
        apmv.apply_apmv_setpoints(idf, output_frequencies=['timestep'], mixed_mode=True, ventilation_control=2,
                                  verbose=False)
    for mode in ('default', 'rule', 'default'):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            mm.set_mixed_mode_inputs(idf, mixed_mode_control=mode)
        programs = programs_of(idf)
        for zone in ZONES:
            windows = [line.split()[1] for line in programs[f'apply_mixed_mode_{zone}']
                       if line.startswith('set VentOpenFact_')]
            cooling = zone == ZONES[1]
            assert programs[f'apply_mixed_mode_{zone}'] == mm.program_lines(
                'aPMV', zone, windows, load=True, rule=mode == 'rule', design_day='DesignDay', cooling=cooling)
            assert mm.program_without_cooling(idf, zone) == (not cooling)
    assert not mm.program_without_cooling(idf, 'Another')

    # Check 2 reads the kind of each zone there. With the outputs of a day made up, the windows of both are closed while
    # the zones are empty (19 and 29: a load needs the windows closed in the timestep before), after a load of heating
    # (30) and with a cold zone (50); above the cooling setpoint (10), after a load of cooling (20) and with an aPMV
    # beyond its scale (40), only those of the zone that can be cooled
    from accim.utils.verification import _pmv_window_mismatches

    from .test_verification import _frame, _timestamps

    timestamps = _timestamps(begin='05/07', days=1)
    rows = len(timestamps)

    def check(closed, without=''):
        columns = {}
        for zone in ZONES:
            index, load, occupied, found = np.full(rows, 0.25), np.zeros(rows), np.ones(rows), np.ones(rows)
            index[[10, 40, 50]], load[20], load[30] = [0.7, -10.8, -2.0], -900.0, 300.0
            occupied[[19, 29]] = found[[19, 29, 30, 50, *closed[zone]]] = 0.0
            for output, values in {
                    'aPMV': index, 'Adaptive Coefficient': -0.293, 'aPMV Heating Setpoint': -0.5,
                    'aPMV Cooling Setpoint': 0.5,
                    'aPMV Ventilation Setpoint': 0.0, 'Operative Temperature Read by the EMS': 25.0,
                    'Outdoor Air Temperature Read by the EMS': 24.5, 'Wind Speed Read by the EMS': 3.0,
                    'Occupied hours': occupied, 'Load to Setpoint Read by the EMS': load,
                    'Window Opening Factor': found}.items():
                if output != without:
                    columns[('EMS', f'{output}_{zone}', '')] = np.full(rows, values)
        mismatches, lines = _pmv_window_mismatches(idf, {'Timestep': _frame(timestamps, columns)}, 1e-3)
        return sorted((row['zone_or_window'], row['timestep']) for row in mismatches), sorted(lines)

    mismatches, lines = check({ZONES[0]: [], ZONES[1]: [10, 20, 40]})
    assert not mismatches and not any('Note: the HVAC systems' in line for line in lines)
    assert [', that of a zone that nothing cools)' in line for line in lines if 'the EMS program of its zone' in line
            and f': 0 mismatch(es) in {rows} timesteps' in line] == [True, False]
    mismatches, _ = check({ZONES[0]: [10, 20, 40], ZONES[1]: []})
    assert mismatches == [(zone, timestamps[row].strip()) for zone in ZONES for row in (10, 20, 40)]
    # Without λ, it does not know which aPMV are beyond the scale
    mismatches, lines = check({ZONES[0]: [10, 20, 40], ZONES[1]: [10, 20, 40]}, without='Adaptive Coefficient')
    assert not mismatches
    assert [line for line in lines if f"'{ZONES[0]}': not checked, without the outputs "
            f"'Adaptive Coefficient_{ZONES[0]}' at timestep frequency" in line]
    # With the programs of the other kind, which it follows, it says that they are not those of their equipment
    for zone in ZONES:
        program = idf.getobject('EnergyManagementSystem:Program', f'apply_mixed_mode_{zone}')
        windows = [line.split()[1] for line in programs[program.Name] if line.startswith('set VentOpenFact_')]
        set_program_lines(program, mm.program_lines('aPMV', zone, windows, load=True, cooling=zone == ZONES[0]))
    mismatches, lines = check({ZONES[0]: [10, 20, 40], ZONES[1]: []})
    assert not mismatches
    _assert_notes(lines, 'set_mixed_mode_inputs')
    mm.set_mixed_mode_inputs(idf)
    mismatches, lines = check({ZONES[0]: [], ZONES[1]: [10, 20, 40]})
    assert not mismatches and not any('Note: the HVAC systems' in line for line in lines)


@needs_inputs
def test_the_equipment_that_comes_after_the_setpoints_of_the_pmv(tmp_path):
    # The functions of the setpoints based on the PMV take the zones without equipment: EnergyPlus expands their
    # HVACTemplate objects when it runs (the ACCIS refuses the models that have them), or the user adds it later, as a
    # warning says. With the programs of the zones that nothing cools, the windows of a zone with ideal loads would be
    # open in all the occupied hours of a warm week, and nothing would cool it
    from accim.sim import apmv

    idf = _model(tmp_path, 'exrad')
    for object_type in ('ZoneHVAC:EquipmentConnections', 'ZoneHVAC:EquipmentList', 'ZoneControl:Thermostat',
                        'ZoneControl:Thermostat:OperativeTemperature'):
        idf.removeallidfobjects(object_type)
    idf.newidfobject('HVACTemplate:Thermostat', Name='Both', Constant_Heating_Setpoint=20, Constant_Cooling_Setpoint=26)
    idf.newidfobject('HVACTemplate:Zone:IdealLoadsAirSystem', Zone_Name=KEYS[0], Template_Thermostat_Name='Both')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        apmv.set_pmv_input_parameters(idf, clothing_insulation=0.6, activity_level=120, air_velocity=0.1, verbose=False)
        apmv.apply_apmv_setpoints(idf, output_frequencies=['timestep'], mixed_mode=True, ventilation_control=2,
                                  verbose=False)
    assert [str(warning.message) for warning in caught if 'have no HVAC systems' in str(warning.message)
            and KEYS[1] in str(warning.message) and KEYS[0] not in str(warning.message)]
    for rule in (False, True):
        mm.set_mixed_mode_inputs(idf, mixed_mode_control='rule' if rule else 'default')
        for zone in ZONES:
            lines = programs_of(idf)[f'apply_mixed_mode_{zone}']
            windows = [line.split()[1] for line in lines if line.startswith('set VentOpenFact_')]
            assert lines == mm.program_lines('aPMV', zone, windows, load=True, rule=rule, design_day='DesignDay')
            assert not mm.program_without_cooling(idf, zone)


# Check 2 of verify_accim_simulation -----------------------------------------------------------------------------------

def _values(operative, outdoor, load, **others):
    """What check 2 reads of a zone that nothing cools, from the values of each timestep."""
    count = len(operative)
    values = dict(operative=operative.copy(), outdoor=outdoor, hvac_off=load <= 0, without_cooling=True,
                  cooling_setpoint=np.full(count, ACST), heating_setpoint=np.full(count, AHST),
                  cooling_setpoint_no_tolerance=np.full(count, ACST + 0.1), ventilation_setpoint=np.full(count, VST),
                  minimum_outdoor=np.full(count, 10.0), MaxWindSpeed=10.0, MultiplierVOF=0.25, MinTempDiffVOF=1.0,
                  MaxTempDiffVOF=6.0, **others)
    values['operative'][0] = np.nan                 # the first timestep of an environment, which is not checked
    return values


@pytest.mark.parametrize('control', [0, 1, 2, 3])
@pytest.mark.parametrize('mode', ['default', 'rule'])
def test_check_2_expects_what_the_programs_decide(mode, control):
    from accim.utils.verification import _factor_if_open, _rule_ventilates, _window_opening

    steps = 3000
    rng, operative, outdoor = _drift(steps, 20261229)
    radiant = operative + rng.uniform(-0.8, 1.6, steps)
    air = 2 * operative - radiant
    wind, occupants = rng.uniform(0, 10.6, steps), (rng.random(steps) < 0.95).astype(float)
    design_day = (rng.random(steps) < 0.01).astype(float)
    load = np.where(operative > ACST, -900.0, np.where(rng.random(steps) < 0.1, 300.0, 0.0))
    erl = (rule_tests._rule(True, cooling=False) if mode == 'rule'
           else erl_of(zone_programs(existing_hvac=True, opening_factor=True, cooling=False)))
    found = np.empty(steps)
    for step in range(steps):
        given = dict(operative=operative[step], outdoor=outdoor[step], cooling=max(-load[step], 0.0),
                     heating=max(load[step], 0.0), occupants=occupants[step], wind=wind[step], control=float(control),
                     design_day=design_day[step])
        found[step] = (rule_tests._timestep(erl, radiant=radiant[step], air=air[step], **given) if mode == 'rule'
                       else run_timestep(erl, narrowest_difference=1.0, **given))[3]
    values = _values(operative, outdoor, load, wind=wind, occupants=occupants, design_day=design_day, radiant=radiant,
                     air=air)
    decided = None
    if mode == 'rule':
        decided = _rule_ventilates(values, wind <= 10.0, dict(
            cooled=np.clip(-load, 0, None), heated=np.clip(load, 0, None), found=found,
            factor=_factor_if_open(control, values), hours=STEP))[:2]
    opening = _window_opening(2, control, values, decided)
    checked = np.isfinite(opening)
    assert not checked[0] and checked.mean() > 0.98
    np.testing.assert_allclose(opening[checked], found[checked], atol=1e-12)
    assert ((found > 0) & (operative > ACST)).sum() > 300
    # With the programs of the other zones they would be closed there
    if mode == 'default':
        others = _window_opening(2, control, dict(values, without_cooling=False, hvac_off=load == 0))
        assert not np.nansum(others[operative >= ACST]) and np.nansum(others) > 0


@pytest.mark.parametrize('mode', ['default', 'rule'])
def test_check_2_expects_what_the_automatic_opening_decides(mode):
    from accim.utils.verification import _automatic_opening, _automatic_ventilates, _window_opening

    steps = 3000
    rng = np.random.default_rng(20261229)

    def drift(low, high, step):
        return (low + high) / 2 + (high - low) / 2 * np.sin(np.cumsum(rng.uniform(-step, step, steps)))

    drifts = dict(radiant=drift(20.0, 36.0, 0.3), gains=drift(-300.0, 3500.0, 0.5), changes=drift(10.0, 200.0, 0.3),
                  outdoor=drift(6.0, 34.0, 0.3), leak=drift(0.0, 2.0, 0.3))
    wind, occupants = rng.uniform(0, 10.4, steps), (rng.random(steps) < 0.95).astype(float)
    room = automatic_tests._Room(automatic_tests._zone(mode, True, cooling=False), radiant=drifts['radiant'][0])
    names = ('AutoHeat', 'AutoFull', 'OpTIfOpen')[:3 if mode == 'rule' else 2]
    found = {name: np.zeros(steps) for name in ('AutoHeat', 'AutoFull', 'OpTIfOpen', 'window')}
    operative, load = np.empty(steps), np.empty(steps)
    for step in range(steps):
        for name, values in drifts.items():
            setattr(room, name, values[step])
        operative[step] = room.operative
        load[step] = -900.0 if room.operative > ACST else 300.0 * (rng.random() < 0.05)
        found['window'][step] = room.step(cooling=max(-load[step], 0.0), heating=max(load[step], 0.0),
                                          occupants=occupants[step], wind=wind[step])
        for name in names:
            found[name][step] = room.erl.get(f'{name}_Z')
    values = _values(operative, drifts['outdoor'], load, radiant=drifts['radiant'], wind=wind, occupants=occupants,
                     design_day=np.zeros(steps), heat=found['AutoHeat'], full=found['AutoFull'],
                     if_open=found['OpTIfOpen'])
    was_open = np.r_[False, found['window'][:-1] > 0]
    values['automatic'] = _automatic_opening(values, was_open)
    decided = None if mode == 'default' else _automatic_ventilates(values, wind <= 10.0, was_open,
                                                                   np.clip(load, 0, None))[:2]
    opening = _window_opening(2, 4, values, decided)
    np.testing.assert_allclose(opening[1:], found['window'][1:], rtol=1e-9, atol=1e-12)
    assert ((found['window'] > 0) & (operative > ACST)).sum() > 200


@needs_inputs
def test_check_2_reads_the_kind_of_each_zone(tmp_path):
    # In its programs. With the outputs of a day made up, the windows of both zones are closed after a timestep in which
    # the thermostat asked for heating (30); after one above the cooling setpoint (10) or in which it asked for cooling
    # (20), only those of the zone that can be cooled
    from accim.utils.verification import _hvac_off_states, _Outputs, _window_mismatches

    from .test_verification import _frame, _timestamps, _window_surfaces, _zone_columns

    idf = _model(tmp_path, 'exrad')
    _give_ideal_loads(idf, KEYS[1])
    _add(idf)
    _modify(idf, ventilation_control=0)
    timestamps, surfaces = _timestamps(begin='05/07', days=1), _window_surfaces(idf)
    rows = len(timestamps)
    columns = _zone_columns(rows)
    for key, zone in zip(KEYS, ZONES):
        columns[(key.upper(), 'Zone Operative Temperature', 'C')][10] = 28.0
        load = columns[(key.upper(), existing.LOAD_TO_SETPOINT_OUTPUT, 'W')] = np.zeros(rows)
        load[20], load[30] = -900.0, 300.0
        columns[('EMS', f'{cr.OUTPUT_PREFIX}{zone}', '')] = np.full(rows, 2.0)

    def check(closed):
        for window, surface in surfaces.items():
            factor = np.ones(rows)
            factor[closed[window[:len(ZONES[0])]]] = 0.0
            columns[(surface.upper(), 'AFN Surface Venting Window or Door Opening Factor', '')] = factor
        mismatches, lines = _window_mismatches(idf, {'Timestep': _frame(timestamps, columns)}, 1e-3)
        return {(row['zone_or_window'], row['timestep']) for row in mismatches}, lines

    mismatches, lines = check({ZONES[0]: [31], ZONES[1]: [11, 21, 31]})
    assert not mismatches and not any('Note: the HVAC systems' in line for line in lines)
    lines = sorted(line for line in lines if f': 0 mismatch(es) in {rows - 1} timesteps' in line)
    assert [', those of a zone that nothing cools)' in line for line in lines] == [True] * 3 + [False] * 3
    mismatches, _ = check({ZONES[0]: [11, 21, 31], ZONES[1]: [31]})
    assert mismatches == {(window, timestamps[row].strip()) for window in surfaces for row in (11, 21)}

    # The conditions 'hvac_off' and 'hvac_on' of the regimes of the custom model (the second regime reported)
    outputs = _Outputs(_frame(timestamps, columns))
    for zone, on in zip(ZONES, ([31], [21, 31])):
        states, line = _hvac_off_states(idf, outputs, np.arange(1, rows), zone, REGIMES)
        assert [row + 1 for row in np.flatnonzero(~states)] == on
        assert ('nothing cools it' in line) == (zone == ZONES[0])

    # It follows the programs that the zones have, and says that they are not those of their equipment: the first one is
    # as in the models that accim made before 2026-12-29, and the second one as if it had got the ideal loads later
    for zone in ZONES:
        for name, lines in _expected(idf, zone, cooling=zone == ZONES[0]).items():
            set_program_lines(idf.getobject('EnergyManagementSystem:Program', name), lines)
    mismatches, lines = check({ZONES[0]: [11, 21, 31], ZONES[1]: [31]})
    assert not mismatches
    _assert_notes(lines, 'add the ACCIS to the model again')

    # In the other HVAC modes the windows of both kinds of zones have the same programs
    _modify(idf, hvac_mode=0)
    _, lines = check({ZONES[0]: [31], ZONES[1]: [31]})
    assert len([line for line in lines if 'Check2_OpeningFactor' in line]) == 6
    assert not any('nothing cools' in line or 'cannot cool' in line for line in lines)


# EnergyPlus -----------------------------------------------------------------------------------------------------------

@needs_energyplus
@needs_inputs
@pytest.mark.parametrize('mode, control', [('default', 0), ('rule', 0), ('default', 4), ('rule', 4)])
def test_a_model_with_both_kinds_of_zones_in_energyplus(tmp_path, capsys, mode, control):
    # The model with electric radiators and an ideal loads air system in its second zone, 7 to 9 May in Seville: the
    # windows of the first one are open while it is above its cooling setpoint and the outdoor air is cooler than it,
    # as those of the second one are not; and verify_accim_simulation finds no mismatch in either
    from accim.utils.verification import verify_accim_simulation

    from .test_verification import _energyplus, _run_energyplus

    idf = _model(tmp_path, 'exrad')
    _give_ideal_loads(idf, KEYS[1])
    _add(idf, output_type='detailed', output_frequencies=['timestep'])
    _modify(idf, ventilation_control=control, mixed_mode_control=mode)
    eso, model = _run_energyplus(tmp_path, idf, (5, 7), (5, 9))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    output = capsys.readouterr().out
    assert '** Severe' not in (tmp_path / 'out' / 'run.err').read_text(errors='replace')
    assert result.empty, output
    lines = [line for line in output.splitlines() if 'Check2_OpeningFactor' in line]
    assert len(lines) == 6 and all(': 0 mismatch(es) in ' in line for line in lines)
    assert [' those of a zone that nothing cools' in line for line in sorted(lines)] == [True] * 3 + [False] * 3

    frame = pd.read_csv(eso.with_suffix('.csv'))
    frame.columns = [column.strip().upper() for column in frame.columns]

    def column(name):
        [found] = [column for column in frame.columns if column.startswith(f'{name} ['.upper())]
        return frame[found].to_numpy(dtype=float)

    open_above = {}
    for zone, key in zip(ZONES, KEYS):
        factors = [name for name in frame.columns if name.startswith(f'{key}_WALL'.upper())
                   and 'VENTING WINDOW OR DOOR OPENING FACTOR' in name]
        assert len(factors) == 3
        # The programs read the temperature of the zone of the previous timestep
        operative = np.r_[np.nan, column(f'{key}:Zone Operative Temperature')[:-1]]
        above = ((column(f'EMS:People Occupant Count_{zone}') > 0)
                 & (operative > column(f'EMS:Adaptive Cooling Setpoint Temperature_{zone}') + 0.05)
                 & (column(f'{key}:Zone Outdoor Air Drybulb Temperature') < operative - 2))
        open_above[zone] = (int(above.sum()), int((above & (frame[factors] > 0).any(axis=1)).sum()))
    # The zone that nothing cools is above its cooling setpoint in all of the two days with occupants, with its windows
    # open. The other one only when they arrive: closed with 'default', and the rule may open them
    assert open_above[ZONES[0]] == (144, 144), open_above
    assert open_above[ZONES[1]][0] < 10 and open_above[ZONES[1]][1] <= 3 * (mode == 'rule'), open_above
