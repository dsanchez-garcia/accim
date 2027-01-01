# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""VRF systems (ScriptType 'vrf_ac' and 'vrf_mm'): one VRF system for each occupied zone."""

import warnings
from typing import Any, Dict, List, Mapping, Set, Tuple

from accim._stack_level import find_stack_level
from accim.sim.arguments import SUPPLY_AIR_TEMP_INPUT_METHODS
from accim.sim.ems.objects import add_sensor
from accim.sim.hvac import vrf_data
from accim.sim.hvac.comfort_averages import follow_one_group
from accim.sim.hvac.existing import _object_name, _object_type
from accim.sim.hvac.schedules import (
    ALWAYS_ON_SCHEDULE,
    DUAL_SETPOINT_CONTROL_SCHEDULE,
    RADIATIVE_FRACTION_SCHEDULE,
    add_compact_schedule,
    add_radiative_fraction_schedule,
    has_schedule,
)
from accim.sim.hvac.thermostats import (
    STAGED_THERMOSTAT,
    THERMOSTAT,
    THERMOSTAT_CONTROLS,
    check_demand_managers,
    faults_of,
    is_own_comfort_thermostat,
    objects,
    remove_controls,
    remove_idle_thermostats,
    thermostat_names,
)
from accim.sim.hvac.zone_systems import (
    controls_of_nodes,
    node_lists,
    node_lists_in_use,
    nodes_of,
    outdoor_air_lists_in_use,
    pointers,
    zone_systems,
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
    'check_availability_schedule',
    'check_replaced_thermostats',
    'check_ventilation',
    'remove_comfort_thermostats',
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
_COMFORT_THERMOSTAT = 'ZoneControl:Thermostat:ThermalComfort'
#: The schedules of _VRF_SCHEDULES that the objects of the VRF systems use: the others stay in the models without use
_USED_SCHEDULES = (ALWAYS_ON_SCHEDULE, DUAL_SETPOINT_CONTROL_SCHEDULE)
#: The heating and the cooling season, which the VRF systems do not use either
_SEASONS_SCHEDULE = 'VRF Heating Cooling (Northern Hemisphere)'
#: The control type schedule of the Fanger thermostats, which the models of DesignBuilder have
_COMFORT_CONTROL_SCHEDULE = 'Zone Comfort Control Type Sched'
#: The field with the zone (or the ZoneList) of the objects of a zone that the VRF systems replace
_ZONE_FIELDS = {'ZoneControl:Thermostat': 'Zone_or_ZoneList_Name', STAGED_THERMOSTAT: 'Zone_or_ZoneList_Name',
                'Sizing:Zone': 'Zone_or_ZoneList_Name', 'ZoneHVAC:EquipmentConnections': 'Zone_Name'}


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


def check_replaced_thermostats(idf) -> None:
    """Stop, before anything changes, if a DemandManager:Thermostats object names a thermostat that the VRF systems
    take away: they give each occupied zone the thermostat ``<zone> Thermostat`` in place of those of the model, so
    those with that name stay for the objects that name them, and the others do not (until 2026-12-26, EnergyPlus
    stopped then, without a word of accim).

    :raises ValueError: If there is one.
    """
    from accim.sim.targets import resolve_targets

    own = {f'{target.zone_name} Thermostat'.upper() for target in resolve_targets(idf)}
    check_demand_managers(idf, thermostat_names(idf, objects(idf, THERMOSTAT)) - own,
                          "the VRF systems of accim replace with their own ('<zone> Thermostat', of the occupied "
                          "zones)")


def _remove_references(model: AccimModel, names: Set[str]) -> None:
    """Remove the objects that modify the thermostats that the VRF systems have taken away
    (:func:`accim.sim.hvac.thermostats.remove_controls`), with which EnergyPlus would stop, and say in a warning which
    ones of the model no longer act: the humidity controls, and the faults of those thermostats, which EnergyPlus
    ignores (the operative temperature controls are not told: the thermostats of these systems have theirs).

    :param names: The names of the thermostats that the model had and has no longer.
    """
    idf = model.idf
    without = []
    for object_type, name in remove_controls(idf, names):
        model.log(f'{name} {object_type} has been removed')
        if object_type != THERMOSTAT_CONTROLS[0]:
            without.append(f'the {object_type} object of {name!r}, removed')
    without += [f'the FaultModel:ThermostatOffset object {str(fault.Name)!r} of {str(fault.Thermostat_Name)!r}, which '
                f'EnergyPlus ignores' for fault in faults_of(idf, names)]
    if without:
        warnings.warn(f'The VRF systems of accim replace the thermostats of the model {model.name} with their own, so '
                      f'these objects of the thermostats replaced no longer act: {"; ".join(without)}.',
                      stacklevel=find_stack_level())


def remove_comfort_thermostats(model: AccimModel) -> List[str]:
    """Remove the thermal comfort thermostats (ZoneControl:Thermostat:ThermalComfort) of the model, as its other
    thermostats, which the VRF systems replace (:func:`add_vrf_objects`), with a warning that names them; return their
    names (since 2026-12-26; before, they stayed).

    EnergyPlus follows them instead of the temperature thermostats while their control type schedules are not 0, so the
    zones would not follow the setpoint temperatures of the ACCIS; and with ``setpoint_type='pmv'``, with which the VRF
    systems give each zone one, it stops with two in a zone ("field previously assigned"). With
    ``setpoint_type='pmv'``, those that the VRF systems gave to these zones in an earlier call
    (:func:`accim.sim.hvac.thermostats.is_own_comfort_thermostat`) stay, also with the setpoints of
    :mod:`accim.sim.apmv` that they may have got since then.
    """
    removed = []
    equipped = {zone.upper() for zone in model.zones_orig}
    for thermostat in list(model.idf.idfobjects[_COMFORT_THERMOSTAT]):
        if (model.setpoint_type == 'pmv' and is_own_comfort_thermostat(model.idf, thermostat)
                and str(thermostat.Zone_or_ZoneList_Name).strip().upper() in equipped):
            continue
        removed.append(str(thermostat.Name))
        model.idf.removeidfobject(thermostat)
        model.log(f'{removed[-1]} {_COMFORT_THERMOSTAT} has been removed')
    if removed:
        reason = ('the VRF systems of accim give the zones their own, and EnergyPlus would stop with two in a zone'
                  if model.setpoint_type == 'pmv' else
                  'EnergyPlus would control their zones with their thermal comfort setpoints instead of the setpoint '
                  'temperatures of the ACCIS')
        warnings.warn(f"The thermal comfort thermostats {removed[:4]}{'...' if len(removed) > 4 else ''} of the model "
                      f"{model.name} have been removed: {reason}.", stacklevel=find_stack_level())
    return removed


def set_pmv_setpoints(model: AccimModel) -> None:
    """Control the zones with Fanger PMV setpoints (-0.5 and 0.5) instead of operative temperature."""
    idf = model.idf
    idf.removeallidfobjects('ZoneControl:Thermostat:OperativeTemperature')
    for name, value in _FANGER_SETPOINTS.items():
        add_compact_schedule(model, name, 'Through: 12/31', 'For: AllDays', 'Until: 24:00,' + value)
    # 4 is ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint
    add_compact_schedule(model, _COMFORT_CONTROL_SCHEDULE, 'Through: 12/31', 'For: AllDays', 'Until: 24:00,4')
    for zone in model.zones_orig:
        control = f'{zone} Comfort Control'
        if idf.getobject(_COMFORT_THERMOSTAT, control) is not None:
            model.log(f'{control} ZoneControl:Thermostat:ThermalComfort already was in the model')
        else:
            idf.newidfobject(
                _COMFORT_THERMOSTAT,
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
    # (not with the average of the zones with several groups of occupants, which EnergyPlus 22.2 to 26.2 miscalculates)
    follow_one_group(idf)


def add_base_schedules(model: AccimModel) -> None:
    """Add the schedules 'On' and 'TypOperativeTempControlSch' if they are not in the model."""
    add_compact_schedule(model, 'On', 'Through: 12/31', 'For: AllDays', 'Until: 24:00,1')
    add_radiative_fraction_schedule(model)


def add_vrf_schedules(model: AccimModel) -> None:
    """Add the schedules of the VRF systems (except the setpoint schedules)."""
    for name, until in _VRF_SCHEDULES.items():
        add_compact_schedule(model, name, 'Through: 12/31', 'For: AllDays', until,
                             any_values=name not in _USED_SCHEDULES)
    add_compact_schedule(model, _SEASONS_SCHEDULE,
                         'Through: 31 Mar', 'For: AllDays', 'Until: 24:00, 0',
                         'Through: 30 Sep', 'For: AllDays', 'Until: 24:00, 1',
                         'Through: 31 Dec', 'For: AllDays', 'Until: 24:00, 0', any_values=True)


def check_availability_schedule(model: AccimModel, schedule: Any) -> None:
    """Check ``vrf_availability_schedule``: the name of a schedule of the model, or of one of those that accim adds with
    the VRF systems, such as 'On 24/7'. EnergyPlus stops with another one.

    :raises ValueError: If it is not.
    """
    if not isinstance(schedule, str) or not schedule.strip():
        raise ValueError(f'vrf_availability_schedule must be the name of a schedule, not {schedule!r}.')
    added = {name.upper() for name in (*_VRF_SCHEDULES, 'On', RADIATIVE_FRACTION_SCHEDULE, _SEASONS_SCHEDULE)}
    if schedule.strip().upper() not in added and not has_schedule(model.idf, schedule):
        raise ValueError(f'vrf_availability_schedule {schedule!r} is not a schedule of the model {model.name}: give '
                         f'the name of one of its schedules, or {ALWAYS_ON_SCHEDULE!r}, which accim adds (always 1).')


def add_curves(model: AccimModel) -> None:
    """Add the performance curves of the VRF systems if they are not in the model."""
    for object_type, fields in vrf_data.CURVES:
        name = fields['Name']
        if model.idf.getobject(object_type, name) is not None:
            model.log(f'{name} {object_type} Object already was in the model')
            continue
        model.idf.newidfobject(object_type, **fields)
        model.log(f'{name} {object_type} Object has been added')


def _remove_zone_systems(model: AccimModel, removed: List[Tuple[str, str, List[str]]]) -> Set[str]:
    """Remove the HVAC systems of the zones of the model (:func:`accim.sim.hvac.zone_systems.zone_systems`), and add
    them to ``removed``; return the names of their nodes and of those of the zones."""
    lists = node_lists(model.idf)
    nodes: Set[str] = set()
    for connections in model.idf.idfobjects['ZoneHVAC:EquipmentConnections']:
        nodes |= nodes_of(connections, lists)
    for obj in zone_systems(model.idf):
        object_type, name = _object_type(obj), _object_name(obj).strip()
        removed.append((object_type, name, []))
        nodes |= nodes_of(obj, lists)
        model.idf.removeidfobject(obj)
        model.log(f'{name} {object_type} Object has been removed')
    return nodes


def _remove_all(idf, object_type: str, removed: List[Tuple[str, str, List[str]]], kept: Set[str] = frozenset()) -> None:
    """Remove all the objects of a type but those with the names in ``kept`` (in upper case), and add the type, the name
    and the zones (if it has a field for them) of each one to ``removed``."""
    members = {str(z.Name).strip().upper(): [str(m).strip() for m in z.fieldvalues[2:] if str(m).strip()]
               for z in idf.idfobjects['ZoneList']}
    for obj in list(idf.idfobjects[object_type]):
        if kept and str(obj.fieldvalues[1]).strip().upper() in kept:
            continue
        zones = []
        if object_type in _ZONE_FIELDS:
            zone = str(getattr(obj, _ZONE_FIELDS[object_type])).strip()
            zones = members.get(zone.upper(), [zone])
        # The first field is the name of the object (or its zone, or the first node of OutdoorAir:NodeList)
        removed.append((object_type, str(obj.fieldvalues[1]).strip() if len(obj.fieldvalues) > 1 else '', zones))
        if kept:
            idf.removeidfobject(obj)
    if not kept:
        idf.removeallidfobjects(object_type)


def _remove_controls(model: AccimModel, removed: List[Tuple[str, str, List[str]]], nodes: Set[str],
                     former_lists: Mapping[str, Set[str]]) -> Tuple[Set[str], Dict[str, str]]:
    """Remove what controlled the nodes that went with the HVAC systems of the zones
    (:func:`accim.sim.hvac.zone_systems.controls_of_nodes`), and return those nodes, which are those of ``nodes`` that
    neither the VRF systems, which the model has already, nor the outdoor air have; and the types of what has been
    removed, by its name in upper case.

    :param former_lists: The node lists that the model had before the VRF systems.
    """
    idf = model.idf
    lists = node_lists(idf)
    gone = nodes - {str(node.Name).strip().upper() for node in idf.idfobjects['OutdoorAir:Node']}
    # (a node list that stays does not give its nodes: an object that has it does)
    for object_type in {object_type for object_type, _, _ in removed} - {'NodeList'} | {'OutdoorAir:NodeList'}:
        for obj in idf.idfobjects[object_type]:
            gone -= nodes_of(obj, lists)
    controls = {}
    for obj in controls_of_nodes(idf, gone, {**lists, **former_lists}):
        object_type, name = _object_type(obj), _object_name(obj).strip()
        controls[name.upper()] = object_type
        idf.removeidfobject(obj)
        model.log(f'{name} {object_type} Object has been removed')
    return gone, controls


def _warn_removed(model: AccimModel, removed: List[Tuple[str, str, List[str]]], nodes: Set[str],
                  controls: Mapping[str, str], former_lists: Mapping[str, Set[str]]) -> None:
    """Warn of the HVAC objects that the VRF systems do not replace: those of the zones that do not get a VRF system
    (the zones without occupants), which are left without HVAC system, and those that other objects of the model still
    name, with which EnergyPlus would stop. So it would with what names the nodes that went with them (``nodes``) or
    what controlled these (``controls``): the objects of the EMS and of the external interface, and a setpoint manager
    of several nodes of which some stay (those that its node list had, ``former_lists``)."""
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
                      f"model, use script_type 'ex_ac' or 'ex_mm'.", stacklevel=find_stack_level())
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
    if not types and not nodes:
        return
    named = []
    for obj, name in pointers(idf):
        kinds = types.get(name.upper(), set()) if name not in obj.fieldvalues[2:] else set()   # (the others, below)
        kinds = kinds | ({'Node'} if name.upper() in nodes else set()) | {controls.get(name.upper(), '')} - {''}
        if kinds:
            named.append(f'{"/".join(sorted(kinds))} {name!r} (named by {_object_type(obj)} '
                         f'{str(obj.fieldvalues[1]).strip()!r})')
    lists = node_lists(idf)
    for key in idf.idfobjects:
        # (the lists of accim have the names of those of DesignBuilder, with other nodes)
        own_lists = {**lists, **former_lists} if key.startswith('SETPOINTMANAGER:') else lists
        for obj in idf.idfobjects[key]:
            if key != 'NODELIST':
                named += [f'Node {node!r} (named by {_object_type(obj)} {str(obj.fieldvalues[1]).strip()!r})'
                          for node in sorted(nodes_of(obj, own_lists) & nodes)]
            # From the second field: the first one is the name of the object, not a reference
            for value in obj.fieldvalues[2:]:
                kinds = types.get(str(value).strip().upper())
                if kinds:
                    named.append(f'{"/".join(sorted(kinds))} {str(value).strip()!r} (named by {_object_type(obj)} '
                                 f'{str(obj.fieldvalues[1]).strip()!r})')
    if named:
        warnings.warn(f'The VRF systems of accim replace the HVAC objects of the model {model.name}, and other objects '
                      f'that stay in it name some of those removed, so EnergyPlus may stop: {"; ".join(named)}. Remove '
                      f"the HVAC systems of the model before adding the VRF systems, or use script_type 'ex_ac' or "
                      f"'ex_mm' to keep them.", stacklevel=find_stack_level())


def _warn_kept_outdoor_units(model: AccimModel, units: List, params: Mapping) -> None:
    """Warn of the outdoor units that the model already had with the names of those of accim (those of an earlier call,
    which the model may have changed since then) if their EER, COP or availability schedule are not those of the call:
    the units stay as they are, so the arguments of the call do nothing in them."""
    fields = {key: value.name for key, value in vrf_data.OUTDOOR_UNIT.items()
              if isinstance(value, vrf_data.Param) and value.name.startswith('vrf_')}

    def same(value, given) -> bool:
        try:
            return abs(float(value) - float(given)) < 1e-9
        except (TypeError, ValueError):
            return str(value).strip().upper() == str(given).strip().upper()

    others = {}
    for unit in units:
        values = {argument: getattr(unit, key) for key, argument in fields.items()}
        found = ', '.join(f'{argument} {value!r}' for argument, value in values.items()
                          if not same(value, params[argument]))
        if found:
            others[str(unit.fieldvalues[1])] = found
    if others:
        given = ', '.join(f'{argument} {params[argument]!r}' for argument in fields.values())
        warnings.warn(f'The model {model.name} already has the outdoor units of the VRF systems of accim, which stay '
                      f'as they are: {"; ".join(f"{name} ({found})" for name, found in others.items())}. The '
                      f'arguments of the call ({given}) do nothing in them: change those AirConditioner:'
                      f'VariableRefrigerantFlow objects, or remove them from the model before the call.',
                      stacklevel=find_stack_level())


def add_vrf_objects(
    model: AccimModel,
    supply_air_temp_input_method: str,
    vrf_eer: float = 2,
    vrf_cop: float = 2.1,
    vrf_availability_schedule: str = 'On 24/7',
) -> None:
    """Add the outdoor unit, indoor unit, thermostat, sizing and node objects of the VRF system of each zone.

    The objects of these types that the model had are removed, also those of the zones that do not get a VRF system
    (the zones without occupants), with a warning that names them (:func:`_warn_removed`), and so are the HVAC systems
    of its zones, with their parts (:func:`accim.sim.hvac.zone_systems.zone_systems`): the ideal loads air systems, and
    since 2026-12-28 any others. So are its staged thermostats (ZoneControl:Thermostat:StagedDualSetpoint, since
    2026-12-26), whose setpoints EnergyPlus gives to the systems of their zones instead of those of the new thermostats,
    and the objects that modify the thermostats replaced (:func:`_remove_references`), and since 2026-12-29 what
    controlled the nodes of the equipment replaced (:func:`_remove_controls`). The node lists of the setpoint managers
    of the loops that stay (:func:`accim.sim.hvac.zone_systems.check_loops`), and the outdoor air nodes of what stays,
    also of the objects of the EMS and of the external interface, stay with them. The outdoor units with the names of
    those of accim stay as they are (those of an earlier call), with a warning if their EER, COP or availability
    schedule are not those of the call.
    """
    idf = model.idf
    remove_idle_thermostats(idf)
    former_thermostats = thermostat_names(idf, objects(idf, THERMOSTAT))
    removed: List[Tuple[str, str, List[str]]] = []
    former_lists = node_lists(idf)
    nodes = _remove_zone_systems(model, removed)
    params = dict(vrf_eer=vrf_eer, vrf_cop=vrf_cop, vrf_availability_schedule=vrf_availability_schedule,
                  supply_air_temp_input_method=SUPPLY_AIR_TEMP_INPUT_METHODS[supply_air_temp_input_method])
    # The fields of the outdoor temperature limits were renamed in EnergyPlus 22.2: a new object of this type, removed
    # at once, has the names of the IDD of the model
    probe = idf.newidfobject('AirConditioner:VariableRefrigerantFlow')
    condenser_inlet = 'Minimum_Condenser_Inlet_Node_Temperature_in_Cooling_Mode' in probe.fieldnames
    idf.removeidfobject(probe)
    limits = vrf_data.OUTDOOR_UNIT_CONDENSER_INLET if condenser_inlet else vrf_data.OUTDOOR_UNIT_OUTDOOR_TEMPERATURE

    kept = []
    for zone in model.zones_orig:
        name = f'VRF Outdoor Unit_{zone}'
        # The first field of the outdoor units is their name (Heat Pump Name)
        unit = idf.getobject('AirConditioner:VariableRefrigerantFlow', name)
        if unit is not None:
            model.log(f'{name} AirConditioner:VariableRefrigerantFlow Object already was in the model')
            kept.append(unit)
            continue
        idf.newidfobject('AirConditioner:VariableRefrigerantFlow',
                         **_fields(vrf_data.OUTDOOR_UNIT, zone, **params), **limits)
        model.log(f'{name} AirConditioner:VariableRefrigerantFlow Object has been added')

    _warn_kept_outdoor_units(model, kept, params)

    _remove_all(idf, 'OutdoorAir:NodeList', removed, kept=outdoor_air_lists_in_use(idf))
    _remove_all(idf, 'ZoneTerminalUnitList', removed)
    outdoor_air = set().union(*(nodes_of(obj, former_lists) for obj in idf.idfobjects['OutdoorAir:NodeList']))
    for zone in model.zones_orig:
        # (the units of an earlier call have theirs already)
        fields = _fields(vrf_data.OUTDOOR_AIR_NODE_LIST, zone)
        if not {str(node).upper() for node in fields.values()} <= outdoor_air:
            idf.newidfobject('OutdoorAir:NodeList', **fields)
            model.log(f'VRF Outdoor Unit_{zone} Outdoor Air Node Object has been added')
        idf.newidfobject('ZoneTerminalUnitList', **_fields(vrf_data.ZONE_TERMINAL_UNIT_LIST, zone))
        model.log(f'VRF Outdoor Unit_{zone} Zone List Object has been added')

    _remove_all(idf, STAGED_THERMOSTAT, removed)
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
    # The node lists of the model with the names of those of accim go in any case: they are those of its zones
    own_lists = {_fields(template, zone)['Name'].upper() for template in vrf_data.NODE_LISTS
                 for zone in model.zones_orig}
    for object_type, templates, message in per_zone:
        _remove_all(idf, object_type, removed,
                    kept=node_lists_in_use(idf) - own_lists if object_type == 'NodeList' else frozenset())
        for zone in model.zones_orig:
            for template in templates:
                idf.newidfobject(object_type, **_fields(template, zone, **params))
            if message:
                model.log(f'{zone} {message} has been added')
    _remove_references(model, former_thermostats - thermostat_names(idf, objects(idf, THERMOSTAT)))
    gone, controls = _remove_controls(model, removed, nodes, former_lists)
    _warn_removed(model, removed, gone, controls, former_lists)


def add_setpoint_schedules(model: AccimModel) -> None:
    """Add the setpoint schedules of each zone (AHST_Sch_<zone>, ACST_Sch_<zone>), which the EMS actuates,
    and the ThermostatSetpoint:DualSetpoint objects that use them (instead of those of the model)."""
    idf = model.idf
    for ems_name in model.ems_names:
        for setpoint, value in (('AHST', 20), ('ACST', 24)):
            add_compact_schedule(model, f'{setpoint}_Sch_{ems_name}', 'Through: 12/31', 'For: AllDays',
                                 f'Until: 24:00,{value}', any_values=True)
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
    """Add a VRF system to each zone, with operative temperature or PMV thermostats (``model.setpoint_type``) in place
    of those of the model (:func:`remove_comfort_thermostats`, :func:`add_vrf_objects`).

    :raises ValueError: If ``vrf_availability_schedule`` is not a schedule of the model, nor one that accim adds
        (:func:`check_availability_schedule`).
    """
    check_availability_schedule(model, vrf_availability_schedule)
    remove_comfort_thermostats(model)
    if model.setpoint_type == 'pmv':
        set_pmv_setpoints(model)
    else:
        add_operative_temperature_thermostats(model)
    add_base_schedules(model)
    add_vrf_schedules(model)
    add_curves(model)
    add_vrf_objects(model, supply_air_temp_input_method, vrf_eer=vrf_eer, vrf_cop=vrf_cop,
                    vrf_availability_schedule=vrf_availability_schedule)
