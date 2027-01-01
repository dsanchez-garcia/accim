# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The thermal comfort thermostats of the zones with several groups of occupants (since 2026-12-26).

A group is what EnergyPlus calls a People object at run time (:func:`accim.utils.people.get_people_instances`): a zone
has several if it has several People objects, or one that EnergyPlus splits among the spaces of the zone. By default
(``PeopleAverage``), a ZoneControl:Thermostat:ThermalComfort object gives such a zone the average of the air
temperatures at which each group has the PMV of the setpoint, weighted by the occupants of the groups.

EnergyPlus 22.2 to 26.2 calculates that average wrongly in every one of those zones but the first: it does not set the
counter of the occupants to 0 between one zone and the next (nor the counter of the groups, which ``ObjectAverage``
uses, and ``PeopleAverage`` too while the zone is empty), as EnergyPlus 22.1 and those before do
(``CalcZoneAirComfortSetPoints`` in the source code of EnergyPlus, ``ZoneTempPredictorCorrector.cc``). The setpoint
temperature of a zone is then divided by the occupants of the zones before it too. Measured with EnergyPlus 25.1 and
constant setpoints of -0.5 and 0.5, without any EMS program: 20.0 °C instead of 31.0 °C for cooling in a zone of 20
occupants that comes after one of 11 (example file ``5ZoneAirCooledWithSpaces.idf``), and in the sample model of accim
with two People objects in each of its two zones EnergyPlus stops ("Effective heating set-point higher than effective
cooling set-point"); EnergyPlus 9.4 and 9.6 are right.

``SpecificObject``, with which the thermostat follows the PMV of one group, does not use those counters, so
:func:`follow_one_group` gives it to those thermostats, with the group of each zone that has the most occupants. The
setpoint temperature is that of the average if the groups have the same activity level, clothing insulation, air
velocity and work efficiency, as those of a People object that EnergyPlus splits among the spaces of a zone (but for
the mean radiant temperature of each space).
"""

import warnings
from typing import Any, Dict, List, Tuple

from accim._stack_level import find_stack_level
from accim.sim.hvac.thermostats import objects
from accim.utils.people import get_energyplus_spaces, get_people_definition, get_people_instances, is_people_instance

__all__ = ['FIRST_WRONG_VERSION', 'follow_one_group']

#: The first version of EnergyPlus whose averages are wrong from the second zone with several groups on
FIRST_WRONG_VERSION = (22, 2)
_THERMOSTAT = 'ZoneControl:Thermostat:ThermalComfort'
_AVERAGES = ('', 'PEOPLEAVERAGE', 'OBJECTAVERAGE')
#: The floors that are not BuildingSurface:Detailed objects: with vertices, or with a length and a width
_FLOORS = ('Floor:Detailed', 'Floor:GroundContact', 'Floor:Adiabatic', 'Floor:Interzone')


def _key(name: Any) -> str:
    return str(name).strip().upper()


def _number(obj: Any, *fields: str) -> float:
    """The value of the first of some fields that an object has with a number, or 0."""
    for field in fields:
        try:
            return float(getattr(obj, field))
        except (AttributeError, TypeError, ValueError):
            continue
    return 0.0


def _floor_areas(idf: Any) -> Tuple[Dict[str, float], Dict[str, float]]:
    """The floor areas (m2) of the zones, and those of their spaces, by their names in upper case, as EnergyPlus takes
    them for the occupants (checked with EnergyPlus 25.1 and 26.2):

    - that of a space is the field 'Floor Area' of its Space object, if it has one, or else the sum of its floors; the
      floors that name no space are of the last one of their zone, the default space or ``<zone>-Remainder``;
    - that of a zone is its own field 'Floor Area', which the zones of DesignBuilder have, and then its spaces share it
      in proportion to their areas; without it, the sum of its spaces.
    """
    entries = get_energyplus_spaces(idf)
    floors: Dict[str, float] = {}
    for object_type in ('BuildingSurface:Detailed', *_FLOORS):
        for surface in objects(idf, object_type):
            if object_type == 'BuildingSurface:Detailed' and _key(surface.Surface_Type) != 'FLOOR':
                continue
            entry = entries.get(_key(surface.Zone_Name))
            if entry is None:
                continue
            space = _key(getattr(surface, 'Space_Name', '')) or _key(entry['spaces'][-1])
            area = (_number(surface, 'Length') * _number(surface, 'Width') if 'Length' in surface.fieldnames
                    else abs(float(surface.area)))
            floors[space] = floors.get(space, 0.0) + area
    fields = {_key(space.Name): _number(space, 'Floor_Area') for space in objects(idf, 'Space')}
    zone_fields = {_key(zone.Name): _number(zone, 'Floor_Area') for zone in objects(idf, 'Zone')}
    zones: Dict[str, float] = {}
    spaces: Dict[str, float] = {}
    for zone, entry in entries.items():
        members = {_key(space): fields.get(_key(space), 0.0) or floors.get(_key(space), 0.0)
                   for space in entry['spaces']}
        total = sum(members.values())
        zones[zone] = zone_fields.get(zone, 0.0) or total
        if len(members) == 1:
            members = dict.fromkeys(members, zones[zone])
        elif total > 0:
            members = {space: area * zones[zone] / total for space, area in members.items()}
        spaces.update(members)
    return zones, spaces


def _design_occupants(idf: Any, group: Dict[str, Any], zone_areas: Dict[str, float], space_areas: Dict[str, float],
                      spaces: int) -> float:
    """The design number of occupants of a group, by the calculation method of its People object: 0 if the model does
    not have what it takes.

    :param zone_areas: The floor areas of the zones, and ``space_areas`` those of their spaces (:func:`_floor_areas`).
    :param spaces: The number of spaces of the zone of the group.
    """
    people = get_people_definition(idf, group['object']) if is_people_instance(group['object']) else group['object']
    if people is None:
        return 0.0
    zone_area = zone_areas.get(_key(group['zone']), 0.0)
    area = zone_area if spaces == 1 else space_areas.get(_key(group['space']), 0.0)
    method = _key(getattr(people, 'Number_of_People_Calculation_Method', ''))
    if method == 'PEOPLE/AREA':
        return area * _number(people, 'People_per_Floor_Area', 'People_per_Zone_Floor_Area')
    if method == 'AREA/PERSON':
        area_per_person = _number(people, 'Floor_Area_per_Person', 'Zone_Floor_Area_per_Person')
        return area / area_per_person if area_per_person > 0 else 0.0
    occupants = _number(people, 'Number_of_People')
    if spaces > 1 and group['assignment'] in ('Zone', 'ZoneList') and zone_area > 0:
        # EnergyPlus splits the occupants of the zone among its spaces by their floor areas
        return occupants * area / zone_area
    return occupants


def follow_one_group(idf: Any) -> Dict[str, str]:
    """Give ``SpecificObject``, with the group that has the most occupants, to the thermal comfort thermostats whose
    averages EnergyPlus calculates wrongly (see the module): those of the zones with several groups of occupants, in
    the models of EnergyPlus 22.2 or later in which an average controls two or more of those zones. The other models
    do not change. A warning names the zones and the groups, and another one the thermostats of a ZoneList with such
    zones, which cannot follow a group of each zone.

    :param idf: The IDF object (eppy or besos).
    :return: The group that the thermostat of each changed zone follows: {zone: name of the group in EnergyPlus}.
    """
    if tuple(int(number) for number in idf.idd_version[:2]) < FIRST_WRONG_VERSION:
        return {}
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for instance in get_people_instances(idf):
        groups.setdefault(_key(instance['zone']), []).append(instance)
    several = {zone for zone, members in groups.items() if len(members) > 1}
    if len(several) < 2:
        return {}
    zone_lists = {_key(zone_list.Name): [_key(zone) for zone in zone_list.fieldvalues[2:] if str(zone).strip()]
                  for zone_list in idf.idfobjects['ZoneList']}
    single, of_lists = [], []
    controlled = 0
    for thermostat in idf.idfobjects[_THERMOSTAT]:
        if _key(thermostat.Averaging_Method) not in _AVERAGES:
            continue
        zone = _key(thermostat.Zone_or_ZoneList_Name)
        zones = [member for member in zone_lists.get(zone, [zone]) if member in several]
        controlled += len(zones)
        if zones:
            (of_lists if zone in zone_lists else single).append(thermostat)
    if controlled < 2:
        return {}

    zone_areas, space_areas = _floor_areas(idf)
    spaces = {zone: len(entry['spaces']) for zone, entry in get_energyplus_spaces(idf).items()}
    followed: Dict[str, str] = {}
    for thermostat in single:
        zone = _key(thermostat.Zone_or_ZoneList_Name)
        group = max(groups[zone], key=lambda member: _design_occupants(idf, member, zone_areas, space_areas,
                                                                       spaces.get(zone, 1)))
        thermostat.Averaging_Method = 'SpecificObject'
        thermostat.Specific_People_Name = group['name']
        followed[str(thermostat.Zone_or_ZoneList_Name)] = group['name']
    version = '.'.join(str(number) for number in idf.idd_version[:2])
    if followed:
        warnings.warn(f"The thermal comfort thermostats of the zones with several groups of occupants (several People "
                      f"objects, or one in several spaces) follow the PMV of the group with the most occupants "
                      f"('Averaging Method' = 'SpecificObject') instead of the average of the zone, since EnergyPlus "
                      f"{version} calculates that average wrongly in all of those zones but the first: {followed}. "
                      f"Both give the same setpoint temperature if the groups of a zone have the same activity level, "
                      f"clothing insulation, air velocity and work efficiency. To follow another group, change the "
                      f"field 'Specific People Name' of the thermostat.", UserWarning, stacklevel=find_stack_level())
    if of_lists:
        warnings.warn(f"The thermal comfort thermostats {[str(t.Name) for t in of_lists]} are of a ZoneList with zones "
                      f"that have several groups of occupants (several People objects, or one in several spaces): "
                      f"EnergyPlus {version} gives wrong setpoint temperatures to all of those zones but the first. "
                      f"Give each zone a thermostat of its own.", UserWarning, stacklevel=find_stack_level())
    return followed
