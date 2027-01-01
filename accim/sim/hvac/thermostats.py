# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The thermostats of a model for what replaces them (since 2026-12-26): the VRF systems of accim
(:mod:`accim.sim.hvac.vrf`), the setpoints based on the PMV (:mod:`accim.sim.pmv_index`) and
:func:`accim.utils.editing.convert_standard_to_comfort_thermostats`.

Four types of objects name a thermostat (ZoneControl:Thermostat; the object-list ZoneControlThermostaticNames of the
IDD). EnergyPlus gives the name ``<zone> <thermostat>`` to the thermostat of each zone of a ZoneList, and also takes
those names in these objects. Once the thermostat that they name is not in the model:

- ``ZoneControl:Thermostat:OperativeTemperature`` and ``ZoneControl:Thermostat:TemperatureAndHumidity``
  (:data:`THERMOSTAT_CONTROLS`) modify the control of their thermostat, and EnergyPlus stops with them ("invalid
  ZoneControl:Thermostat reference not found"): they go with it (:func:`remove_controls`).
- ``DemandManager:Thermostats`` resets the setpoints of the thermostats that it names, and EnergyPlus stops with one
  that is not in the model ("invalid Thermostat Name ... not found"). It is the user who knows what to do with it: a
  ValueError, before anything changes (:func:`check_demand_managers`).
- ``FaultModel:ThermostatOffset``: EnergyPlus ignores it without a word: said in a warning
  (:func:`faults_of`).

The thermostats of thermal comfort (ZoneControl:Thermostat:ThermalComfort) that the VRF systems give to the zones, and
those that follow the setpoints based on the PMV, are told apart from those of the model by
:func:`is_own_comfort_thermostat`.

**The idle thermostats.** If a model has an operative temperature control
(``ZoneControl:Thermostat:OperativeTemperature``) in any zone, EnergyPlus reads the thermostat of each zone with HVAC
equipment (a ZoneHVAC:EquipmentConnections object) in each timestep, also of the zones without a ZoneControl:Thermostat
object: those that only have an extractor fan, for instance, or a thermal comfort thermostat. It then reads outside of
its list of thermostats (its source code, from 9.4 to 26.2), and with EnergyPlus 25.1 about one in three simulations
stops at random, without a message, at "Initializing HVAC" (in Windows, the exit code 0xC0000005). The models without
an operative temperature control do not have that problem, and accim adds it to the thermostats of the existing HVAC
systems. So accim gives those zones a thermostat that controls nothing (:func:`give_idle_thermostats`), with which the
simulations that do not stop have exactly the same results.
"""

from typing import Any, Dict, Iterable, List, Sequence, Set, Tuple

__all__ = [
    'COMFORT_THERMOSTAT',
    'FANGER_DUAL_SETPOINT',
    'STAGED_THERMOSTAT',
    'THERMOSTAT',
    'THERMOSTAT_CONTROLS',
    'check_demand_managers',
    'faults_of',
    'give_idle_thermostats',
    'is_idle_thermostat',
    'is_own_comfort_thermostat',
    'objects',
    'remove_controls',
    'remove_idle_thermostats',
    'split_comfort_thermostats',
    'thermostat_names',
    'zone_lists',
    'zones_of',
    'zones_with_thermostats',
]

THERMOSTAT = 'ZoneControl:Thermostat'
COMFORT_THERMOSTAT = 'ZoneControl:Thermostat:ThermalComfort'
STAGED_THERMOSTAT = 'ZoneControl:Thermostat:StagedDualSetpoint'
FANGER_DUAL_SETPOINT = 'ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint'
#: The objects that modify a ZoneControl:Thermostat object, which they name (field 'Thermostat Name')
THERMOSTAT_CONTROLS = ('ZoneControl:Thermostat:OperativeTemperature', 'ZoneControl:Thermostat:TemperatureAndHumidity')

#: The control type schedule of the idle thermostats, by which they are told apart (0, no control)
IDLE_CONTROL_SCHEDULE = 'Control type schedule: Idle thermostats'
#: Their setpoints, which a thermostat needs, and which no temperature reaches
_IDLE_SETPOINTS = 'Idle thermostats Dual SP'
_IDLE_SETPOINT_SCHEDULES = (('Idle thermostats heating setpoint', -100), ('Idle thermostats cooling setpoint', 100))


def _key(name: Any) -> str:
    return str(name).strip().upper()


def objects(idf: Any, object_type: str) -> List[Any]:
    """The objects of a type, or none if the IDD of the model has not that type."""
    try:
        return list(idf.idfobjects[object_type])
    except KeyError:
        return []


def zone_lists(idf: Any) -> Dict[str, List[str]]:
    """The zones of each ZoneList, by its name in upper case (the values of its fields after its name)."""
    return {_key(zone_list.Name): [str(zone).strip() for zone in zone_list.fieldvalues[2:] if str(zone).strip()]
            for zone_list in objects(idf, 'ZoneList')}


def zones_of(thermostat: Any, lists: Dict[str, List[str]]) -> List[str]:
    """The zones of a thermostat, of any type: its zone, or those of its ZoneList (``lists``, of
    :func:`zone_lists`)."""
    name = str(thermostat.Zone_or_ZoneList_Name).strip()
    return lists.get(name.upper(), [name])


def thermostat_names(idf: Any, thermostats: Iterable[Any]) -> Set[str]:
    """The names, in upper case, with which other objects can name some thermostats: their own and, for those of a
    ZoneList, ``<zone> <thermostat>`` for each one of its zones."""
    lists, names = zone_lists(idf), set()
    for thermostat in thermostats:
        name = str(thermostat.Name).strip()
        names.add(name.upper())
        names.update(f'{zone} {name}'.upper() for zone in lists.get(_key(thermostat.Zone_or_ZoneList_Name), []))
    return names


def zones_with_thermostats(idf: Any) -> List[str]:
    """The zones of a model with a thermostat, whose HVAC systems EnergyPlus sizes: a ZoneControl:Thermostat, thermal
    comfort or staged thermostat of theirs or of a ZoneList, or the thermostat of an HVACTemplate:Zone object, which
    EnergyPlus expands into one. An idle thermostat (:func:`give_idle_thermostats`) is not one."""
    lists = zone_lists(idf)
    zones = [zone for object_type in (THERMOSTAT, COMFORT_THERMOSTAT, STAGED_THERMOSTAT)
             for thermostat in objects(idf, object_type) if not is_idle_thermostat(thermostat)
             for zone in zones_of(thermostat, lists)]
    for object_type in idf.idfobjects:
        if str(object_type).upper().startswith('HVACTEMPLATE:ZONE:'):
            zones += [str(template.Zone_Name).strip() for template in idf.idfobjects[object_type]
                      if str(getattr(template, 'Template_Thermostat_Name', '')).strip()]
    unique: Dict[str, str] = {}
    for zone in zones:
        unique.setdefault(zone.upper(), zone)
    return list(unique.values())


def remove_controls(idf: Any, names: Set[str]) -> List[Tuple[str, str]]:
    """Remove the objects that modify some thermostats (:data:`THERMOSTAT_CONTROLS`), by their names
    (:func:`thermostat_names`).

    :return: (type, name of its thermostat) of each object removed.
    """
    removed = []
    for object_type in THERMOSTAT_CONTROLS:
        for control in objects(idf, object_type):
            if _key(control.Thermostat_Name) in names:
                removed.append((object_type, str(control.Thermostat_Name).strip()))
                idf.removeidfobject(control)
    return removed


def check_demand_managers(idf: Any, names: Set[str], replaced_by: str) -> None:
    """Stop, before anything changes, if a DemandManager:Thermostats object names one of the thermostats that
    something replaces.

    :param names: The names of those thermostats (:func:`thermostat_names`).
    :param replaced_by: Who replaces them, with its verb, and with what, for the message.
    :raises ValueError: If a DemandManager:Thermostats object names one of them.
    """
    for manager in objects(idf, 'DemandManager:Thermostats'):
        named = [str(value) for value in manager.fieldvalues[2:] if _key(value) in names]
        if named:
            raise ValueError(f"The DemandManager:Thermostats object '{manager.Name}' resets the setpoints of the "
                             f"thermostats {named}, which {replaced_by}: EnergyPlus would stop with it. Remove it "
                             f"from the model, or those thermostats from it.")


def faults_of(idf: Any, names: Set[str]) -> List[Any]:
    """The FaultModel:ThermostatOffset objects of some thermostats, by their names (:func:`thermostat_names`)."""
    return [fault for fault in objects(idf, 'FaultModel:ThermostatOffset') if _key(fault.Thermostat_Name) in names]


def is_idle_thermostat(thermostat: Any) -> bool:
    """True if a thermostat, of any type, is one of those that accim gives to the zones without another one
    (:func:`give_idle_thermostats`): it controls nothing."""
    return _key(getattr(thermostat, 'Control_Type_Schedule_Name', '')) == IDLE_CONTROL_SCHEDULE.upper()


def remove_idle_thermostats(idf: Any) -> None:
    """Remove the idle thermostats of a model (:func:`give_idle_thermostats`), with their setpoints and schedules.
    What gives thermostats to the zones of a model calls it before, so that they are not taken for thermostats of the
    model."""
    idle = [thermostat for thermostat in objects(idf, THERMOSTAT) if is_idle_thermostat(thermostat)]
    if not idle:
        return
    for thermostat in idle:
        idf.removeidfobject(thermostat)
    for object_type, name in (('ThermostatSetpoint:DualSetpoint', _IDLE_SETPOINTS),
                              ('Schedule:Compact', IDLE_CONTROL_SCHEDULE),
                              *(('Schedule:Compact', name) for name, _ in _IDLE_SETPOINT_SCHEDULES)):
        for obj in objects(idf, object_type):
            if _key(obj.Name) == name.upper():
                idf.removeidfobject(obj)


def give_idle_thermostats(idf: Any) -> List[str]:
    """Give a thermostat that controls nothing, ``<zone> Idle Thermostat``, to each zone with HVAC equipment
    (ZoneHVAC:EquipmentConnections) and without a ZoneControl:Thermostat object, if the model has an operative
    temperature control: without it, EnergyPlus reads outside of its list of thermostats for those zones, and
    EnergyPlus 25.1 stops at random (see the module). What adds operative temperature controls or takes thermostats
    away calls it at its end; those of an earlier call that are not needed any more go.

    The control type of its schedule is 0 (no control, as a zone without a thermostat) in all the days but those of
    the type ``CustomDay2``, since EnergyPlus reports a schedule of zeros as a severe error; in them, its setpoints
    are -100 and 100 °C, which no temperature reaches.

    :return: The zones that have got one.
    """
    remove_idle_thermostats(idf)
    if not objects(idf, THERMOSTAT_CONTROLS[0]):
        return []
    lists, thermostats = zone_lists(idf), objects(idf, THERMOSTAT)
    known = {_key(zone) for thermostat in thermostats for zone in zones_of(thermostat, lists)}
    names = {_key(thermostat.Name) for thermostat in thermostats}
    zones = []
    for connections in objects(idf, 'ZoneHVAC:EquipmentConnections'):
        zone = str(connections.Zone_Name).strip()
        if zone and zone.upper() not in known:
            known.add(zone.upper())
            zones.append(zone)
    if not zones:
        return []
    # Without the type limits of the schedules of accim, EnergyPlus warns that it does not validate these ones
    limits = 'Any Number' if any(_key(obj.Name) == 'ANY NUMBER' for obj in objects(idf, 'ScheduleTypeLimits')) else ''
    idf.newidfobject('Schedule:Compact', Name=IDLE_CONTROL_SCHEDULE, Schedule_Type_Limits_Name=limits,
                     Field_1='Through: 12/31', Field_2='For: CustomDay2', Field_3='Until: 24:00', Field_4=4,
                     Field_5='For: AllOtherDays', Field_6='Until: 24:00', Field_7=0)
    for name, value in _IDLE_SETPOINT_SCHEDULES:
        idf.newidfobject('Schedule:Compact', Name=name, Schedule_Type_Limits_Name=limits, Field_1='Through: 12/31',
                         Field_2='For: AllDays', Field_3='Until: 24:00', Field_4=value)
    idf.newidfobject('ThermostatSetpoint:DualSetpoint', Name=_IDLE_SETPOINTS,
                     Heating_Setpoint_Temperature_Schedule_Name=_IDLE_SETPOINT_SCHEDULES[0][0],
                     Cooling_Setpoint_Temperature_Schedule_Name=_IDLE_SETPOINT_SCHEDULES[1][0])
    for zone in zones:
        name, number = f'{zone} Idle Thermostat', 1
        while name.upper() in names:
            number += 1
            name = f'{zone} Idle Thermostat {number}'
        names.add(name.upper())
        idf.newidfobject(THERMOSTAT, Name=name, Zone_or_ZoneList_Name=zone,
                         Control_Type_Schedule_Name=IDLE_CONTROL_SCHEDULE,
                         Control_1_Object_Type='ThermostatSetpoint:DualSetpoint', Control_1_Name=_IDLE_SETPOINTS)
    return zones


def is_own_comfort_thermostat(idf: Any, thermostat: Any) -> bool:
    """True if a thermal comfort thermostat is one that the VRF systems of accim give to a zone
    (:func:`accim.sim.hvac.vrf.set_pmv_setpoints`): ``<zone> Comfort Control``, of a zone (not of a ZoneList), with
    their setpoint object, ``<zone> Dual Comfort Setpoint``, or with another one that follows the setpoints based on
    the PMV of the zone (the schedules ``PMV_H_SP_<zone>`` and ``PMV_C_SP_<zone>``). A thermostat of the model can have
    that name too, with other setpoints."""
    zone = str(thermostat.Zone_or_ZoneList_Name).strip()
    if _key(thermostat.Name) != f'{zone} Comfort Control'.upper() or zone.upper() in zone_lists(idf):
        return False
    setpoint = str(thermostat.Thermal_Comfort_Control_1_Name).strip()
    if setpoint.upper() == f'{zone} Dual Comfort Setpoint'.upper():
        return True
    fanger = idf.getobject(FANGER_DUAL_SETPOINT, setpoint) if setpoint else None
    return fanger is not None and (
        _key(fanger.Fanger_Thermal_Comfort_Heating_Schedule_Name) == f'PMV_H_SP_{zone}'.upper()
        and _key(fanger.Fanger_Thermal_Comfort_Cooling_Schedule_Name) == f'PMV_C_SP_{zone}'.upper())


def split_comfort_thermostats(idf: Any, zones: Sequence[str]) -> List[str]:
    """Replace each thermal comfort thermostat of a ZoneList with some of the given zones with one per zone of the
    list, ``<zone> <thermostat>``, as EnergyPlus names them, with the same fields. The setpoints based on the PMV give
    each zone its own: they did not see the thermostat of the list, and gave each zone a second one, with which
    EnergyPlus stops ("field previously assigned").

    :return: The names of the thermostats replaced.
    """
    lists, wanted, replaced = zone_lists(idf), {_key(zone) for zone in zones}, []
    for thermostat in objects(idf, COMFORT_THERMOSTAT):
        members = lists.get(_key(thermostat.Zone_or_ZoneList_Name))
        if not members or not any(zone.upper() in wanted for zone in members):
            continue
        name = str(thermostat.Name).strip()
        for zone in members:
            copy = idf.copyidfobject(thermostat)
            copy.Name = f'{zone} {name}'
            copy.Zone_or_ZoneList_Name = zone
        idf.removeidfobject(thermostat)
        replaced.append(name)
    return replaced
