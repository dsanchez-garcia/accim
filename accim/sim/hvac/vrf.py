# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""VRF systems (ScriptType 'vrf_ac' and 'vrf_mm'): one VRF system for each occupied zone."""

import warnings
from typing import Dict, List, Mapping, Set, Tuple

from accim.sim.arguments import SUPPLY_AIR_TEMP_INPUT_METHODS
from accim.sim.ems.objects import add_sensor
from accim.sim.hvac import vrf_data
from accim.sim.hvac.schedules import (
    ALWAYS_ON_SCHEDULE,
    DUAL_SETPOINT_CONTROL_SCHEDULE,
    RADIATIVE_FRACTION_SCHEDULE,
    add_compact_schedule,
    add_radiative_fraction_schedule,
    has_schedule,
)
from accim.sim.model import AccimModel

__all__ = [
    'add_base_schedules',
    'add_coil_sensors',
    'add_curves',
    'add_operative_temperature_thermostats',
    'add_setpoint_schedules',
    'add_vrf_objects',
    'add_vrf_schedules',
    'add_vrf_system',
    'check_ventilation',
    'set_pmv_setpoints',
]

_VRF_SCHEDULES = {
    ALWAYS_ON_SCHEDULE: 'Until: 24:00,1',
    DUAL_SETPOINT_CONTROL_SCHEDULE: 'Until: 24:00,4',
    'Relative humidity setpoint schedule: Always 50.00': 'Until: 24:00,50',
    'Heating Fanger comfort setpoint: Always -0.5': 'Until: 24:00,-0.5',
    'Cooling Fanger comfort setpoint: Always  0.1': 'Until: 24:00, 0.1',
    'Zone CO2 setpoint: Always 900ppm': 'Until: 24:00, 900',
    'Min CO2 concentration: Always 600ppm': 'Until: 24:00, 600',
    'Generic contaminant setpoint: Always 0.5ppm': 'Until: 24:00, 0.5',
    'Air distribution effectiveness (always 1)': 'Until: 24:00, 1',
}
_FANGER_SETPOINTS = {
    'Cooling Fanger comfort setpoint: Always 0.5': '0.5',
    'Heating Fanger comfort setpoint: Always -0.5': '-0.5',
}
#: The control type schedule of the Fanger thermostats, which the models of DesignBuilder have
_COMFORT_CONTROL_SCHEDULE = 'Zone Comfort Control Type Sched'
#: The field with the zone (or the ZoneList) of the objects of a zone that the VRF systems replace
_ZONE_FIELDS = {'ZoneControl:Thermostat': 'Zone_or_ZoneList_Name', 'Sizing:Zone': 'Zone_or_ZoneList_Name',
                'ZoneHVAC:EquipmentConnections': 'Zone_Name'}


def _fields(template: Mapping, zone: str = '', **params) -> dict:
    """The fields of an object of vrf_data, for a zone and the arguments."""
    params['zone'] = zone
    fields = {}
    for key, value in template.items():
        if isinstance(value, vrf_data.Param):
            fields[key] = params[value.name]
        elif isinstance(value, str):
            fields[key] = value.replace('{zone}', zone)
        else:
            fields[key] = value
    return fields


def add_operative_temperature_thermostats(model: AccimModel) -> None:
    """Add a ZoneControl:Thermostat:OperativeTemperature object to each zone."""
    for zone in model.zones_orig:
        name = f'{zone} Thermostat'
        if model.idf.getobject('ZoneControl:Thermostat:OperativeTemperature', name) is not None:
            model.log(f'{name} already was in the model')
            continue
        model.idf.newidfobject('ZoneControl:Thermostat:OperativeTemperature', Thermostat_Name=name,
                               Radiative_Fraction_Input_Mode='Scheduled', Fixed_Radiative_Fraction='',
                               Radiative_Fraction_Schedule_Name=RADIATIVE_FRACTION_SCHEDULE)
        model.log(f'{name} has been added')


def set_pmv_setpoints(model: AccimModel) -> None:
    """Control the zones with Fanger PMV setpoints (-0.5 and 0.5) instead of operative temperature."""
    idf = model.idf
    idf.removeallidfobjects('ZoneControl:Thermostat:OperativeTemperature')
    for name, value in _FANGER_SETPOINTS.items():
        add_compact_schedule(model, name, 'Through: 12/31', 'For: AllDays', 'Until: 24:00,' + value)
    if not has_schedule(idf, _COMFORT_CONTROL_SCHEDULE):
        # 4 is ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint
        add_compact_schedule(model, _COMFORT_CONTROL_SCHEDULE, 'Through: 12/31', 'For: AllDays', 'Until: 24:00,4')
    for zone in model.zones_orig:
        control = f'{zone} Comfort Control'
        if idf.getobject('ZoneControl:Thermostat:ThermalComfort', control) is not None:
            model.log(f'{control} ZoneControl:Thermostat:ThermalComfort already was in the model')
        else:
            idf.newidfobject(
                'ZoneControl:Thermostat:ThermalComfort',
                Name=control,
                Zone_or_ZoneList_Name=zone,
                Averaging_Method='PeopleAverage',
                Minimum_DryBulb_Temperature_Setpoint=12.8,
                Maximum_DryBulb_Temperature_Setpoint=40.0,
                Thermal_Comfort_Control_Type_Schedule_Name=_COMFORT_CONTROL_SCHEDULE,
                Thermal_Comfort_Control_1_Object_Type='ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint',
                Thermal_Comfort_Control_1_Name=f'{zone} Dual Comfort Setpoint',
            )
            model.log(f'{control} ZoneControl:Thermostat:ThermalComfort has been added')
        setpoint = f'{zone} Dual Comfort Setpoint'
        if idf.getobject('ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint', setpoint) is not None:
            model.log(f'{setpoint} ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint already was in the model')
        else:
            idf.newidfobject(
                'ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint',
                Name=setpoint,
                Fanger_Thermal_Comfort_Heating_Schedule_Name='Heating Fanger comfort setpoint: Always -0.5',
                Fanger_Thermal_Comfort_Cooling_Schedule_Name='Cooling Fanger comfort setpoint: Always 0.5',
            )
            model.log(f'{setpoint} ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint has been added')


def add_base_schedules(model: AccimModel) -> None:
    """Add the schedules 'On' and 'TypOperativeTempControlSch' if they are not in the model."""
    add_compact_schedule(model, 'On', 'Through: 12/31', 'For: AllDays', 'Until: 24:00,1')
    add_radiative_fraction_schedule(model)


def add_vrf_schedules(model: AccimModel) -> None:
    """Add the schedules of the VRF systems (except the setpoint schedules)."""
    for name, until in _VRF_SCHEDULES.items():
        add_compact_schedule(model, name, 'Through: 12/31', 'For: AllDays', until)
    add_compact_schedule(model, 'VRF Heating Cooling (Northern Hemisphere)',
                         'Through: 31 Mar', 'For: AllDays', 'Until: 24:00, 0',
                         'Through: 30 Sep', 'For: AllDays', 'Until: 24:00, 1',
                         'Through: 31 Dec', 'For: AllDays', 'Until: 24:00, 0')


def add_curves(model: AccimModel) -> None:
    """Add the performance curves of the VRF systems if they are not in the model."""
    for object_type, fields in vrf_data.CURVES:
        name = fields['Name']
        if model.idf.getobject(object_type, name) is not None:
            model.log(f'{name} {object_type} Object already was in the model')
            continue
        model.idf.newidfobject(object_type, **fields)
        model.log(f'{name} {object_type} Object has been added')


def _remove_all(idf, object_type: str, removed: List[Tuple[str, str, List[str]]]) -> None:
    """Remove all the objects of a type, and add the type, the name and the zones (if it has a field for them) of each
    one to ``removed``."""
    members = {str(z.Name).strip().upper(): [str(m).strip() for m in z.fieldvalues[2:] if str(m).strip()]
               for z in idf.idfobjects['ZoneList']}
    for obj in idf.idfobjects[object_type]:
        zones = []
        if object_type in _ZONE_FIELDS:
            zone = str(getattr(obj, _ZONE_FIELDS[object_type])).strip()
            zones = members.get(zone.upper(), [zone])
        # The first field is the name of the object (or its zone, or the first node of OutdoorAir:NodeList)
        removed.append((object_type, str(obj.fieldvalues[1]).strip() if len(obj.fieldvalues) > 1 else '', zones))
    idf.removeallidfobjects(object_type)


def _warn_removed(model: AccimModel, removed: List[Tuple[str, str, List[str]]]) -> None:
    """Warn of the HVAC objects that the VRF systems do not replace: those of the zones that do not get a VRF system
    (the zones without occupants), which are left without HVAC system, and those that other objects of the model still
    name, with which EnergyPlus would stop."""
    equipped = {zone.upper() for zone in model.zones_orig}
    without: Dict[str, List[str]] = {}
    for object_type, name, zones in removed:
        for zone in zones:
            if zone.upper() not in equipped:
                without.setdefault(zone, []).append(f'{object_type} {name!r}')
    if without:
        details = '; '.join(f'{zone} ({", ".join(objects)})' for zone, objects in without.items())
        warnings.warn(f'The VRF systems of accim replace all the HVAC objects of the zones of the model {model.name}, '
                      f'but only the occupied zones get one. These zones without occupants are left without the HVAC '
                      f"objects that they had, so they are not conditioned: {details}. To keep the HVAC systems of the "
                      f"model, use script_type 'ex_ac' or 'ex_mm'.", stacklevel=4)
    types: Dict[str, Set[str]] = {}
    for object_type, name, _ in removed:
        if object_type not in _ZONE_FIELDS and object_type != 'OutdoorAir:NodeList' and name:
            types.setdefault(name.upper(), set()).add(object_type)
    idf = model.idf
    for object_type in {object_type for object_type, _, _ in removed}:
        for obj in idf.idfobjects[object_type]:
            types.pop(str(obj.fieldvalues[1]).strip().upper(), None)
    # An object with the name of a zone (DesignBuilder names so the design specifications of the outdoor air): the other
    # objects with that name refer to the zone
    for object_type in ('Zone', 'ZoneList', 'Space', 'SpaceList'):
        for obj in idf.idfobjects.get(object_type.upper(), []):
            types.pop(str(obj.Name).strip().upper(), None)
    if not types:
        return
    named = []
    for key in idf.idfobjects:
        for obj in idf.idfobjects[key]:
            # From the second field: the first one is the name of the object, not a reference
            for value in obj.fieldvalues[2:]:
                kinds = types.get(str(value).strip().upper())
                if kinds:
                    named.append(f'{"/".join(sorted(kinds))} {str(value).strip()!r} (named by {obj.fieldvalues[0]} '
                                 f'{str(obj.fieldvalues[1]).strip()!r})')
    if named:
        warnings.warn(f'The VRF systems of accim replace the HVAC objects of the model {model.name}, and other objects '
                      f'that stay in it name some of those removed, so EnergyPlus may stop: {"; ".join(named)}. Remove '
                      f"the HVAC systems of the model before adding the VRF systems, or use script_type 'ex_ac' or "
                      f"'ex_mm' to keep them.", stacklevel=4)


def add_vrf_objects(
    model: AccimModel,
    supply_air_temp_input_method: str,
    vrf_eer: float = 2,
    vrf_cop: float = 2.1,
    vrf_availability_schedule: str = 'On 24/7',
) -> None:
    """Add the outdoor unit, indoor unit, thermostat, sizing and node objects of the VRF system of each zone.

    The objects of these types that the model had are removed, also those of the zones that do not get a VRF system
    (the zones without occupants), with a warning that names them (:func:`_warn_removed`), and so are its ZoneHVAC:IdealLoadsAirSystem
    objects, which no zone equipment list refers to once the VRF systems replace them.
    """
    idf = model.idf
    for system in list(idf.idfobjects['ZoneHVAC:IdealLoadsAirSystem']):
        idf.removeidfobject(system)
        model.log(f'{system.Name} ZoneHVAC:IdealLoadsAirSystem Object has been removed')
    params = dict(vrf_eer=vrf_eer, vrf_cop=vrf_cop, vrf_availability_schedule=vrf_availability_schedule,
                  supply_air_temp_input_method=SUPPLY_AIR_TEMP_INPUT_METHODS[supply_air_temp_input_method])
    # The fields of the outdoor temperature limits were renamed in EnergyPlus 22.2: a new object of this type, removed
    # at once, has the names of the IDD of the model
    probe = idf.newidfobject('AirConditioner:VariableRefrigerantFlow')
    condenser_inlet = 'Minimum_Condenser_Inlet_Node_Temperature_in_Cooling_Mode' in probe.fieldnames
    idf.removeidfobject(probe)
    limits = vrf_data.OUTDOOR_UNIT_CONDENSER_INLET if condenser_inlet else vrf_data.OUTDOOR_UNIT_OUTDOOR_TEMPERATURE

    for zone in model.zones_orig:
        name = f'VRF Outdoor Unit_{zone}'
        # The first field of the outdoor units is their name (Heat Pump Name)
        if idf.getobject('AirConditioner:VariableRefrigerantFlow', name) is not None:
            model.log(f'{name} AirConditioner:VariableRefrigerantFlow Object already was in the model')
            continue
        idf.newidfobject('AirConditioner:VariableRefrigerantFlow',
                         **_fields(vrf_data.OUTDOOR_UNIT, zone, **params), **limits)
        model.log(f'{name} AirConditioner:VariableRefrigerantFlow Object has been added')

    removed: List[Tuple[str, str, List[str]]] = []
    _remove_all(idf, 'OutdoorAir:NodeList', removed)
    _remove_all(idf, 'ZoneTerminalUnitList', removed)
    for zone in model.zones_orig:
        idf.newidfobject('OutdoorAir:NodeList', **_fields(vrf_data.OUTDOOR_AIR_NODE_LIST, zone))
        model.log(f'VRF Outdoor Unit_{zone} Outdoor Air Node Object has been added')
        idf.newidfobject('ZoneTerminalUnitList', **_fields(vrf_data.ZONE_TERMINAL_UNIT_LIST, zone))
        model.log(f'VRF Outdoor Unit_{zone} Zone List Object has been added')

    per_zone = [
        ('ZoneControl:Thermostat', (vrf_data.THERMOSTAT,), None),
        ('Sizing:Zone', (vrf_data.SIZING_ZONE,), 'Sizing:Zone Object'),
        ('DesignSpecification:OutdoorAir', (vrf_data.DESIGN_SPECIFICATION_OUTDOOR_AIR,),
         'Design Specification Outdoor Air Object'),
        ('DesignSpecification:ZoneAirDistribution', (vrf_data.DESIGN_SPECIFICATION_ZONE_AIR_DISTRIBUTION,),
         'Design Specification Zone Air Distribution Object'),
        ('NodeList', vrf_data.NODE_LISTS, 'Nodelist Objects'),
        ('ZoneHVAC:EquipmentConnections', (vrf_data.EQUIPMENT_CONNECTIONS,), 'ZoneHVAC:EquipmentConnections Objects'),
        ('ZoneHVAC:EquipmentList', (vrf_data.EQUIPMENT_LIST,), 'ZoneHVAC:EquipmentList Objects'),
        ('ZoneHVAC:TerminalUnit:VariableRefrigerantFlow', (vrf_data.TERMINAL_UNIT,),
         'ZoneHVAC:TerminalUnit:VariableRefrigerantFlow Object'),
        ('Coil:Cooling:DX:VariableRefrigerantFlow', (vrf_data.COOLING_COIL,),
         'Coil:Cooling:DX:VariableRefrigerantFlow Object'),
        ('Coil:Heating:DX:VariableRefrigerantFlow', (vrf_data.HEATING_COIL,),
         'Coil:Heating:DX:VariableRefrigerantFlow Object'),
        ('Fan:ConstantVolume', (vrf_data.SUPPLY_FAN,), 'Fan:ConstantVolume Object'),
    ]
    for object_type, templates, message in per_zone:
        _remove_all(idf, object_type, removed)
        for zone in model.zones_orig:
            for template in templates:
                idf.newidfobject(object_type, **_fields(template, zone, **params))
            if message:
                model.log(f'{zone} {message} has been added')
    _warn_removed(model, removed)


def add_setpoint_schedules(model: AccimModel) -> None:
    """Add the setpoint schedules of each zone (AHST_Sch_<zone>, ACST_Sch_<zone>), which the EMS actuates,
    and the ThermostatSetpoint:DualSetpoint objects that use them (instead of those of the model)."""
    idf = model.idf
    for ems_name in model.ems_names:
        add_compact_schedule(model, f'AHST_Sch_{ems_name}', 'Through: 12/31', 'For: AllDays', 'Until: 24:00,20')
        add_compact_schedule(model, f'ACST_Sch_{ems_name}', 'Through: 12/31', 'For: AllDays', 'Until: 24:00,24')
    idf.removeallidfobjects('ThermostatSetpoint:DualSetpoint')
    for zone, ems_name in zip(model.ems_zones, model.ems_names):
        idf.newidfobject('ThermostatSetpoint:DualSetpoint', Name=f'{zone} Dual SP',
                         Heating_Setpoint_Temperature_Schedule_Name=f'AHST_Sch_{ems_name}',
                         Cooling_Setpoint_Temperature_Schedule_Name=f'ACST_Sch_{ems_name}')


def check_ventilation(model: AccimModel) -> None:
    """Make the AirflowNetwork windows ('_Win') and doors ('_Door') open with the EMS (mixed mode)."""
    idf = model.idf
    add_compact_schedule(model, 'Vent_SP_temp', 'Through: 12/31', 'For: AllDays', 'Until: 24:00,24')
    openings = idf.idfobjects['AirflowNetwork:MultiZone:Component:DetailedOpening']
    surfaces = idf.idfobjects['AirflowNetwork:MultiZone:Surface']
    for window in [w for w in openings if w.Name.endswith('_Win')]:
        window.Height_Factor_for_Opening_Factor_1 = 1
        window.Start_Height_Factor_for_Opening_Factor_1 = 0
        window.Width_Factor_for_Opening_Factor_2 = 1
        window.Height_Factor_for_Opening_Factor_2 = 1
        window.Start_Height_Factor_for_Opening_Factor_2 = 0
    for surface in [s for s in surfaces if s.Surface_Name.endswith('_Win')]:
        surface.Ventilation_Control_Mode = 'Temperature'
        surface.Ventilation_Control_Zone_Temperature_Setpoint_Schedule_Name = 'Vent_SP_temp'
        surface.Venting_Availability_Schedule_Name = 'On'
    # The internal doors are always open
    for door in [d for d in openings if d.Name.endswith('_Door')]:
        door.Width_Factor_for_Opening_Factor_2 = 1
    for surface in [s for s in surfaces if s.Surface_Name.endswith('_Door')]:
        surface.Venting_Availability_Schedule_Name = 'On'


def add_coil_sensors(model: AccimModel) -> None:
    """Add the EMS sensors of the cooling and heating coils of the VRF system of each zone (and window)."""
    for ems_name, zone in zip(model.ems_names, model.ems_zones):
        add_sensor(model, f'{ems_name}_CoolCoil', f'{zone} VRF Indoor Unit DX Cooling Coil',
                   'Cooling Coil Total Cooling Rate')
        add_sensor(model, f'{ems_name}_HeatCoil', f'{zone} VRF Indoor Unit DX Heating Coil',
                   'Heating Coil Heating Rate')
    if model.script_type == 'vrf_mm':
        for window, zone in zip(model.windows, model.window_zones):
            add_sensor(model, f'{window}_CoolCoil', f'{zone} VRF Indoor Unit DX Cooling Coil',
                       'Cooling Coil Total Cooling Rate')
            add_sensor(model, f'{window}_HeatCoil', f'{zone} VRF Indoor Unit DX Heating Coil',
                       'Heating Coil Heating Rate')


def add_vrf_system(
    model: AccimModel,
    supply_air_temp_input_method: str = 'supply air temperature',
    vrf_eer: float = 2,
    vrf_cop: float = 2.1,
    vrf_availability_schedule: str = 'On 24/7',
) -> None:
    """Add a VRF system to each zone, with operative temperature or PMV thermostats (``model.setpoint_type``)."""
    if model.setpoint_type == 'pmv':
        set_pmv_setpoints(model)
    else:
        add_operative_temperature_thermostats(model)
    add_base_schedules(model)
    add_vrf_schedules(model)
    add_curves(model)
    add_vrf_objects(model, supply_air_temp_input_method, vrf_eer=vrf_eer, vrf_cop=vrf_cop,
                    vrf_availability_schedule=vrf_availability_schedule)
