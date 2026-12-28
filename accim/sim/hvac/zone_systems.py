# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The HVAC systems that the zones of a model have when it gets the VRF systems of accim (:mod:`accim.sim.hvac.vrf`;
since 2026-12-28, decided by the author that day).

The VRF systems give the occupied zones their thermostats, equipment lists and nodes, in place of those of the model,
so nothing connects the zones to the HVAC systems that they had:

- **The equipment of the zones** goes, with the fans, coils, mixing boxes... that it names, the faults of all these
  (FaultModel objects, with which EnergyPlus would stop) and the outdoor units of its VRF systems
  (:func:`zone_systems`). Before, only the ideal loads air systems and the fans of constant volume went, and EnergyPlus
  gave severe errors for the others ("Node Connection Error", "Orphaned ZoneHVAC object found").
- **The loops that serve it**, of air (AirLoopHVAC) and of water (PlantLoop and CondenserLoop), cannot go by themselves,
  because they may serve something else, and cannot stay, because they would be cut: EnergyPlus stopped ("No Setpoint
  Manager Defined for Node"). A model with them is a ValueError, before anything changes (:func:`check_loops`). The
  other loops stay, as those of the domestic hot water, with the node lists of their setpoint managers.
"""

from typing import Any, Dict, List, Set, Tuple

from accim.sim.hvac.existing import _object_name, _object_type

__all__ = ['check_loops', 'node_lists_of_setpoint_managers', 'nodes_of', 'zone_systems']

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
_LISTED_NAMES = 5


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


def nodes_of(obj: Any) -> List[str]:
    """The nodes that an object names, in upper case."""
    return [_key(value) for field, value in zip(obj.fieldnames, obj.fieldvalues)
            if 'Node_Name' in field and str(value).strip()]


def check_loops(idf: Any) -> None:
    """Stop if the model has loops that the VRF systems of accim would cut: the air loops, and the water loops with a
    component that is equipment of the zones, or part of it (:func:`zone_systems`). And if some of that equipment is part
    of another system: the heat pump water heaters and the refrigeration systems with the air of a zone.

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


def node_lists_of_setpoint_managers(idf: Any) -> Set[str]:
    """The names (in upper case) that the setpoint managers of the model give, among them those of the node lists that
    they control: with the loops that stay (those of the domestic hot water), they stay."""
    return {_key(value) for key in idf.idfobjects if key.startswith('SETPOINTMANAGER:')
            for obj in idf.idfobjects[key] for value in obj.fieldvalues[2:] if str(value).strip()}
