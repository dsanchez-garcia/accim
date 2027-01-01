# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The HVAC systems that the zones of a model have when it gets the VRF systems of accim (:mod:`accim.sim.hvac.vrf`;
since 2026-12-28, decided by the author that day).

The VRF systems give the occupied zones their thermostats, equipment lists and nodes, in place of those of the model,
so nothing connects the zones to the HVAC systems that they had:

- **The equipment of the zones** goes, with the fans, coils, mixing boxes... that it names, the faults of all these
  (FaultModel objects, with which EnergyPlus would stop) and the outdoor units of its VRF systems
  (:func:`zone_systems`), and with what controlled its nodes (:func:`controls_of_nodes`: the setpoint managers, and the
  availability managers that read them), with which EnergyPlus would stop too. Before, only the ideal loads air systems
  and the fans of constant volume went, and EnergyPlus gave severe errors for the others ("Node Connection Error",
  "Orphaned ZoneHVAC object found").
- **The loops that serve it**, of air (AirLoopHVAC) and of water (PlantLoop and CondenserLoop), cannot go by themselves,
  because they may serve something else, and cannot stay, because they would be cut: EnergyPlus stopped ("No Setpoint
  Manager Defined for Node"). A model with them is a ValueError, before anything changes (:func:`check_loops`), and so
  is one whose AirflowNetwork has the exhaust fans of its zones. The other loops stay, as those of the domestic hot
  water, with the node lists of their setpoint managers and their outdoor air nodes.
"""

import re
from typing import Any, Dict, List, Mapping, Set, Tuple

from accim.sim.hvac.existing import _object_name, _object_type
from accim.sim.windows import uses_airflow_network

__all__ = ['check_loops', 'controls_of_nodes', 'node_lists', 'node_lists_in_use', 'nodes_of',
           'outdoor_air_lists_in_use', 'pointers', 'zone_systems']

#: What the types of the equipment of a zone, and of the parts that it names, begin with: those with nodes of air or of
#: water. What else they name (schedules, curves, design specifications, availability managers...) stays, unused
_COMPONENTS = ('ZONEHVAC:', 'AIRLOOPHVAC:', 'AIRTERMINAL:', 'AIRCONDITIONER:VARIABLEREFRIGERANTFLOW', 'FAN:', 'COIL:',
               'COILSYSTEM:', 'OUTDOORAIR:MIXER', 'HEATEXCHANGER:', 'EVAPORATIVECOOLER:', 'DEHUMIDIFIER:',
               'HUMIDIFIER:', 'WATERHEATER:')
#: The objects that connect each zone, which the VRF systems write again
_CONNECTIONS = ('ZONEHVAC:EQUIPMENTLIST', 'ZONEHVAC:EQUIPMENTCONNECTIONS')
#: The equipment of the zones that is part of a system that serves something else, although it has no loop
_OF_OTHER_SYSTEMS = ('WATERHEATER:HEATPUMP', 'ZONEHVAC:REFRIGERATIONCHILLERSET')
_OUTDOOR_UNITS = 'AIRCONDITIONER:VARIABLEREFRIGERANTFLOW'
_EXHAUST_FANS = 'AirflowNetwork:MultiZone:Component:ZoneExhaustFan'
_LISTED_NAMES = 5
#: The fields with a node or a node list: Air_Inlet_Node_Name, Zone_Air_Inlet_Node_or_NodeList_Name, Node_1_Name,
#: Node_or_NodeList_Name_1, Coil_Air_Inlet_Node, Air_Inlet_Node_Name_or_Zone_Name (the refrigeration condensers)...
_NODE_FIELD = re.compile(r'Node(_or_NodeList)?(_\d+)?(_Name(_\d+)?(_or_Zone_Name)?)?$')
#: The objects of the EMS and of the external interface that read or act on something of the model (a node, a fan, an
#: availability manager...), and the place of the field with its name, whose type they do not say
_POINTERS = {
    'EnergyManagementSystem:Sensor': 2,
    'EnergyManagementSystem:Actuator': 2,
    'ExternalInterface:Actuator': 2,
    'ExternalInterface:FunctionalMockupUnitImport:From:Variable': 1,
    'ExternalInterface:FunctionalMockupUnitImport:To:Actuator': 2,
    'ExternalInterface:FunctionalMockupUnitExport:From:Variable': 1,
    'ExternalInterface:FunctionalMockupUnitExport:To:Actuator': 2,
}


def _key(value: Any) -> str:
    return str(value).strip().upper()


def _identity(obj: Any) -> Tuple[str, str]:
    """The type and the name of an object, in upper case."""
    return _key(obj.fieldvalues[0]), _key(_object_name(obj))


def _named(idf: Any, obj: Any) -> List[Tuple[str, str]]:
    """The type and the name of what an object may name, from its second field on, in upper case: the type is '' if the
    field before the name is not a type of objects."""
    values = [_key(value) for value in obj.fieldvalues]
    return [(values[i - 1] if i > 2 and values[i - 1] in idf.idfobjects else '', values[i])
            for i in range(2, len(values)) if values[i]]


def zone_systems(idf: Any) -> List[Any]:
    """The objects of the HVAC systems of the zones of a model that the VRF systems of accim replace: the equipment of
    its zones (all the ZoneHVAC objects, and what the equipment lists name), the parts that it names, the outdoor units
    of its VRF systems, and the faults of all these. The outdoor units of accim for its occupied zones are not among
    them: they stay as they are (:func:`accim.sim.hvac.vrf.add_vrf_objects`)."""
    from accim.sim.targets import resolve_targets

    own = {f'VRF Outdoor Unit_{target.zone_name}'.upper() for target in resolve_targets(idf)}
    components: Dict[str, List[Any]] = {}
    pending: List[Any] = []
    for key in idf.idfobjects:
        if key in _CONNECTIONS or not key.startswith(_COMPONENTS):
            continue
        for obj in idf.idfobjects[key]:
            name = _identity(obj)[1]
            components.setdefault(name, []).append(obj)
            if key.startswith(('ZONEHVAC:', 'AIRLOOPHVAC:')) or key.startswith(_OUTDOOR_UNITS) and name not in own:
                pending.append(obj)

    def add(named: List[Tuple[str, str]]) -> None:
        for object_type, name in named:
            pending.extend(obj for obj in components.get(name, []) if object_type in ('', _identity(obj)[0]))

    for equipment in idf.idfobjects['ZoneHVAC:EquipmentList']:
        add(_named(idf, equipment))
    found: Dict[Tuple[str, str], Any] = {}
    while pending:
        obj = pending.pop(0)
        identity = _identity(obj)
        if identity not in found:
            found[identity] = obj
            # (the outdoor units name no part of theirs)
            if not identity[0].startswith(_OUTDOOR_UNITS):
                add(_named(idf, obj))
    names = {name for _, name in found}
    faults = [fault for key in idf.idfobjects if key.startswith('FAULTMODEL:') for fault in idf.idfobjects[key]
              if any((object_type, name) in found if object_type else name in names
                     for object_type, name in _named(idf, fault))]
    return list(found.values()) + faults


def node_lists(idf: Any) -> Dict[str, Set[str]]:
    """The nodes of each node list of a model, all of them in upper case."""
    return {_identity(nodes)[1]: {_key(node) for node in nodes.fieldvalues[2:] if str(node).strip()}
            for nodes in idf.idfobjects['NodeList']}


def nodes_of(obj: Any, lists: Mapping[str, Set[str]]) -> Set[str]:
    """The nodes that an object names, by themselves or with a node list (``lists``, :func:`node_lists`), in upper
    case."""
    found: Set[str] = set()
    for field, value in zip(obj.fieldnames, obj.fieldvalues):
        if _NODE_FIELD.search(field) and str(value).strip():
            found |= lists.get(_key(value), {_key(value)})
    return found


def pointers(idf: Any) -> List[Tuple[Any, str]]:
    """The objects of the EMS and of the external interface of a model that read or act on something of it, with the
    name that they give, as it is written."""
    return [(obj, str(obj.fieldvalues[place]).strip()) for object_type, place in _POINTERS.items()
            for obj in idf.idfobjects.get(object_type.upper(), []) if len(obj.fieldvalues) > place]


def _of_types(idf: Any, prefix: str) -> List[Any]:
    """The objects of a model of the types that begin with ``prefix`` (in upper case)."""
    return [obj for key in idf.idfobjects if key.startswith(prefix) for obj in idf.idfobjects[key]]


def controls_of_nodes(idf: Any, gone: Set[str], lists: Mapping[str, Set[str]]) -> List[Any]:
    """What controlled the nodes that went with the systems of the zones, with which EnergyPlus would stop
    ("Setpoint node did not find a matching node"): the setpoint managers all of whose nodes went, with the node lists
    that no other one has; and the availability managers that read one of them, with the lists that have them, but those
    of the loops that stay.

    :param gone: Those nodes, in upper case.
    :param lists: The node lists that the managers name (:func:`node_lists`), as they were before the VRF systems of
        accim, whose lists have the names of those of DesignBuilder.
    """
    managers, freed, used = [], set(), set()
    for manager in _of_types(idf, 'SETPOINTMANAGER:'):
        # (those of the return temperature have no such field: their nodes are of loops)
        controlled = _key(getattr(manager, 'Setpoint_Node_or_NodeList_Name', ''))
        if controlled and lists.get(controlled, {controlled}) <= gone:
            managers.append(manager)
            freed.add(controlled)
        else:
            used.add(controlled)
    managers += [nodes for nodes in idf.idfobjects['NodeList']
                 if _identity(nodes)[1] in freed - used and nodes_of(nodes, {}) <= gone]

    of_loops = {_key(loop.Availability_Manager_List_Name) for loop in idf.idfobjects['PlantLoop']}
    assignments = {_identity(obj)[1]: obj for obj in idf.idfobjects['AvailabilityManagerAssignmentList']}
    for manager in _of_types(idf, 'AVAILABILITYMANAGER:'):
        if nodes_of(manager, lists) & gone:
            names = {name for name, obj in assignments.items() if _identity(manager) in _named(idf, obj)}
            if not names & of_loops:
                managers += [manager, *(assignments.pop(name) for name in sorted(names))]
    return managers


def check_loops(idf: Any) -> None:
    """Stop if the model has loops that the VRF systems of accim would cut: the air loops, and the water loops with a
    component that is equipment of the zones, or part of it (:func:`zone_systems`). And if some of that equipment is
    part of another system: the heat pump water heaters and the refrigeration systems with the air of a zone, and the
    exhaust fans that are components of the AirflowNetwork of the model, whose surfaces name them (EnergyPlus ended
    without a message with the surface of a fan that was gone).

    :raises ValueError: If there is one, with their names.
    """
    systems = {_identity(obj): obj for obj in zone_systems(idf)}
    cut = {_identity(branch)[1] for branch in idf.idfobjects['Branch']
           if any(named in systems for named in _named(idf, branch))}
    lists = {_identity(branches)[1]: {_key(branch) for branch in branches.fieldvalues[2:]}
             for branches in idf.idfobjects['BranchList']}
    served = list(idf.idfobjects['AirLoopHVAC'])
    for object_type in ('PlantLoop', 'CondenserLoop'):
        served += [loop for loop in idf.idfobjects[object_type]
                   if any(lists.get(_key(value), set()) & cut for value in loop.fieldvalues[2:])]
    served += [obj for (object_type, _), obj in systems.items() if object_type.startswith(_OF_OTHER_SYSTEMS)]
    if uses_airflow_network(idf):
        served += [fan for fan in idf.idfobjects[_EXHAUST_FANS] if ('FAN:ZONEEXHAUST', _identity(fan)[1]) in systems]
    if not served:
        return
    shown = ', '.join(f'{_object_type(obj)} {_object_name(obj)!r}' for obj in served[:_LISTED_NAMES])
    if len(served) > _LISTED_NAMES:
        shown += f' and {len(served) - _LISTED_NAMES} more'
    raise ValueError(f'The model has HVAC systems that the VRF systems of accim cannot replace: {shown}. The VRF systems '
                     f'give the zones new thermostats, equipment and nodes, so these systems would be left without '
                     f'their zones, and EnergyPlus would stop. Remove the HVAC systems from the model before adding '
                     f'the VRF systems (the loops of the domestic hot water can stay), or keep them and do not add the '
                     f"VRF systems: with script_type 'ex_ac' or 'ex_mm', or with the setpoints of accim.sim.apmv on "
                     f'the thermostats of the model.')


def node_lists_in_use(idf: Any) -> Set[str]:
    """The names (in upper case) that the setpoint managers of the model and its OutdoorAir:NodeList objects give, among
    them those of their node lists: with the loops that stay (those of the domestic hot water), they stay."""
    return {_key(value) for obj in [*_of_types(idf, 'SETPOINTMANAGER:'), *idf.idfobjects['OutdoorAir:NodeList']]
            for value in obj.fieldvalues[1:] if str(value).strip()}


def outdoor_air_lists_in_use(idf: Any) -> Set[str]:
    """The first nodes (in upper case) of the OutdoorAir:NodeList objects that have a node of something that stays when
    the equipment of the zones is gone: a water heater that is outdoors, for instance, with which EnergyPlus gave severe
    errors without it ("Outdoor Air Node not on OutdoorAir:NodeList"), or a sensor of the EMS, with which it stopped."""
    lists = node_lists(idf)
    others = ('OUTDOORAIR:NODE', 'NODELIST', 'ZONEHVAC:')
    used = {node for key in idf.idfobjects if not key.startswith(others)
            for obj in idf.idfobjects[key] for node in nodes_of(obj, lists)}
    used |= {_key(name) for _, name in pointers(idf)}
    return {_identity(nodes)[1] for nodes in idf.idfobjects['OutdoorAir:NodeList'] if nodes_of(nodes, lists) & used}
