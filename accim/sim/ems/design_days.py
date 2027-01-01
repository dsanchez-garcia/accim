# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The windows and doors of the models in full air-conditioning on the design days.

In full air-conditioning (ScriptTypes 'vrf_ac' and 'ex_ac', the VRF systems of
:func:`accim.sim.apmv.add_vrf_system` and, since 2026-12-26, the setpoints based on the PMV of
:mod:`accim.sim.pmv_index` without their mixed mode), the windows and doors of the model keep its own control, its
natural ventilation, except on the design days (the decision of 2026-11-19, ``notes/decisions.md``): there, those that
the EMS of mixed mode would open and close (see :mod:`accim.sim.windows`) are closed, as mixed mode does, so that
EnergyPlus sizes the HVAC systems for the setpoints with the windows closed. Before, the windows that the model opens on
its design days were open while EnergyPlus sized the systems: the venting setpoint of the windows of the sample model of
accim is 0 °C on its winter design day, so its VRF systems were sized for the outdoor air at −4 °C through its open
windows, about 100 times too big (design heating loads of 303 and 357 kW, which are 1.5 and 1.7 kW with the windows
closed).

The program ``CloseWindowsOnDesignDays``, which EnergyPlus runs at the beginning of each timestep
(``BeginTimestepBeforePredictor``, also while it sizes the systems), sets an actuator of each window or door to 0 on the
design days (the sensor ``DesignDay`` of :data:`accim.sim.hvac.schedules.DESIGN_DAY_SCHEDULE`) and to Null on the other
days, which gives the window back to the control of the model: EnergyPlus does not release the actuators between the
sizing periods while it sizes the zones, so the program releases them itself. The actuators are:

- with an AirflowNetwork that simulates the multizone airflows (:func:`accim.sim.windows.uses_airflow_network`), the
  venting opening factor (``AirFlow Network Window/Door Opening``, ``Venting Opening Factor``) of each window, door and
  glass door of the exterior surfaces of the zones with an opening (:func:`accim.sim.windows.afn_openings`),
  ``<window>_DesignDayVOF``, which replaces its venting control and its availability schedule;
- otherwise, the flow rate (``Zone Ventilation``, ``Air Exchange Flow Rate``) of each instance of the natural
  ventilation objects of the zones (:func:`accim.sim.windows.ventilation_instances`), ``<instance>_DesignDayFlow``,
  which replaces their schedules and limits.

The zones are the occupied ones, those of mixed mode, and with the existing HVAC systems ('ex_ac') also the zones with
thermostats without occupants, whose systems EnergyPlus also sizes. In mixed mode with the existing HVAC systems
('ex_mm', and since 2026-12-26 the setpoints based on the PMV with ``mixed_mode=True``), which takes the windows of the
occupied zones and closes them on the design days itself, they are the latter only: until that day their windows were
open on the design days (design heating load of such a zone of a model of the tests of accim: 493 kW, which is 3.9 kW
with them closed). The names of the actuators that would not begin with a letter (a window named '3F South Win') begin
with ``Win_`` or ``Vent_``, since EnergyPlus stops with such names of EMS variables; the sensor is ``DesignDay_2``... if
the model has another EMS variable named ``DesignDay``.

A model can already have the program, from an earlier call of accim: each call leaves in it the windows and doors that
it would have without the earlier one, so it adds those that the program lacks and takes away, with their actuators,
those that it no longer closes (since 2026-12-26; before, the program stayed as it was). They are those that a mixed
mode added later opens (that of the ACCIS, or that of the setpoints based on the PMV, :mod:`accim.sim.pmv_mixed_mode`),
which closes them on the design days itself; the instances of the natural ventilation objects of a list of zones, which
a mixed mode replaces with one object per zone, whose instances have other names; and the windows of the zones that lose
their HVAC systems (those without occupants, with the VRF systems). A mixed mode takes the windows of an AirflowNetwork
away from the program before anything else (:func:`release_windows`): two EMS actuators of a window would undo each
other.

The model is not changed otherwise. The EMS cannot close the windows and doors that an occupant ventilation control
opens and closes (AirflowNetwork:OccupantVentilationControl, which overrides it; mixed mode removes these controls),
and would release on the other days those that the EMS of the model actuates (EnergyPlus applies the actuators of a
window one after the other, and that of accim is the last one): they keep the control of the model also on the design
days, with a warning. EnergyPlus also applies the EMS actuators after the Python plugins and the external interfaces,
whose actuators accim cannot see, so a model with PythonPlugin:Instance objects or actuators of external interfaces
gets no program, with a warning (the windows that a script of the user with the Python API of EnergyPlus actuates
would be released too: accim cannot know them). The design days are the days of the types SummerDesignDay and
WinterDesignDay, as in mixed mode: in the sizing periods of the weather file of other types of day
(SizingPeriod:WeatherFileDays and SizingPeriod:WeatherFileConditionType), the windows keep the control of the model.
"""

import re
import warnings
from dataclasses import dataclass
from typing import Any, Callable, Iterable, List, Optional, Sequence, Set, Tuple, Union

from accim._stack_level import find_stack_level
from accim.sim.ems.objects import _add_actuator, add_sensor
from accim.sim.ems.own_names import taken_names
from accim.sim.ems.programs import add_program, set_program_lines
from accim.sim.hvac.schedules import DESIGN_DAY_SCHEDULE, add_design_day_schedule
from accim.sim.hvac.thermostats import zones_with_thermostats
from accim.sim.model import AccimModel
from accim.sim.targets import sanitize_ems_name
from accim.sim.windows import afn_openings, occupant_controlled_surfaces, uses_airflow_network, ventilation_instances

__all__ = [
    'PROGRAM',
    'ModelWithOwnHvac',
    'close_windows_on_design_days',
    'design_day_actuators',
    'design_day_zones',
    'release_windows',
]

#: The EMS program that closes the windows and doors on the design days, and its program calling manager.
PROGRAM = 'CloseWindowsOnDesignDays'
#: (component type, control type, prefix of the names that do not begin with a letter, suffix of the names) of the
#: actuators of the windows and doors of an AirflowNetwork, and of the instances of the natural ventilation objects.
_AFN_ACTUATOR = ('AirFlow Network Window/Door Opening', 'Venting Opening Factor', 'Win_', '_DesignDayVOF')
_VENTILATION_ACTUATOR = ('Zone Ventilation', 'Air Exchange Flow Rate', 'Vent_', '_DesignDayFlow')
#: The name of the sensor of the schedule of the design days (that of mixed mode), unless the model has another EMS
#: variable with that name.
_SENSOR = 'DesignDay'
#: The programs of the mixed modes of accim, which open the windows and close them on the design days: that of the
#: ACCIS and that of the setpoints based on the PMV (accim.sim.pmv_mixed_mode.PROGRAM_PREFIX)
_MIXED_MODE_PROGRAMS = ('SETWINDOWOPERATION_', 'APPLY_MIXED_MODE_')
_SET_LINE = re.compile(r'^\s*set\s+(\S+)\s*=', re.IGNORECASE)


@dataclass
class ModelWithOwnHvac:
    """What this module needs of a model that keeps its own HVAC systems, as an :class:`accim.sim.model.AccimModel`
    of the ScriptType 'ex_ac' or 'ex_mm' has it, for the setpoints based on the PMV (:mod:`accim.sim.pmv_index`): they
    have replaced the thermostats that an AccimModel scans.

    :ivar idf: The eppy or besos IDF object.
    :ivar name: The name of the model in the messages.
    :ivar occupied_zones_orig: The names of the occupied zones.
    :ivar is_mixed_mode: True if a mixed mode opens and closes the windows of the occupied zones.
    :ivar verbose: True to print what is added.
    """

    idf: Any
    name: Optional[str]
    occupied_zones_orig: Sequence[str]
    is_mixed_mode: bool = False
    verbose: bool = False
    script_type: str = 'ex_ac'

    def log(self, *lines) -> None:
        """Print the lines if verbose is True."""
        if self.verbose:
            print(*lines, sep='\n')


def _external_controls(idf) -> List[str]:
    """The classes of the objects of a model that actuate its components outside the EMS programs: Python plugins
    (PythonPlugin:Instance) and the actuators of the external interfaces (ExternalInterface:Actuator and those of the
    FMUs). EnergyPlus applies the EMS actuators after them, so an actuator of accim, Null on the days that are not
    design days, would release the windows that they open."""
    classes = []
    for key, objects in idf.idfobjects.items():
        name = str(key).upper()
        if len(objects) and (name == 'PYTHONPLUGIN:INSTANCE'
                             or (name.startswith('EXTERNALINTERFACE') and name.endswith('ACTUATOR'))):
            classes.append(objects[0].key if hasattr(objects[0], 'key') else str(key))
    return classes


def _erl_names(idf) -> Set[str]:
    """The names of the EMS sensors, actuators, internal variables and global variables of a model, in upper case."""
    names = taken_names(idf)
    for object_type in ('EnergyManagementSystem:Sensor', 'EnergyManagementSystem:Actuator',
                        'EnergyManagementSystem:InternalVariable'):
        names.update(str(obj.Name).strip().upper() for obj in idf.idfobjects[object_type])
    for variables in idf.idfobjects['EnergyManagementSystem:GlobalVariable']:
        names.update(str(name).strip().upper() for name in variables.fieldvalues[1:] if str(name).strip())
    return names


def design_day_zones(model: Union[AccimModel, ModelWithOwnHvac]) -> List[str]:
    """The zones whose windows and doors the program ``CloseWindowsOnDesignDays`` closes (see the module): the occupied
    ones, unless a mixed mode takes their windows, and with the existing HVAC systems also those with thermostats
    without occupants (those of ZoneLists, of staged thermostats and of HVACTemplate objects too, since 2026-12-26), as
    the VRF systems of accim leave them without HVAC systems."""
    occupied = list(model.occupied_zones_orig)
    zones = [] if model.is_mixed_mode else list(occupied)
    if not model.script_type.startswith('vrf'):
        known = {zone.upper() for zone in occupied}
        zones += [zone for zone in zones_with_thermostats(model.idf) if zone.upper() not in known]
    return zones


def design_day_actuators(model: Union[AccimModel, ModelWithOwnHvac]) -> List[Tuple[str, str, str, str]]:
    """The EMS actuators that close the windows and doors of a model on the design days: (name, component unique name,
    component type, control type) of each window, door or instance of a natural ventilation object, in their order (see
    the module). Those that the program ``CloseWindowsOnDesignDays`` of the model already sets keep their names.

    The windows and doors are those of :func:`design_day_zones`. The windows and doors with an occupant ventilation
    control and those that the EMS of the model actuates are left out, with a warning (without it, those that a mixed
    mode of accim opens and closes, on the design days too); and all of them if the model has Python plugins or
    actuators of external interfaces (see :func:`_external_controls`), which accim cannot see. The names of the
    actuators are valid names of the EMS (``Win_`` or ``Vent_`` before those that do not begin with a letter) that no
    other EMS object of the model has (with '_2', '_3'... if needed)."""
    idf = model.idf
    zones = design_day_zones(model)
    if not zones:
        return []
    external = _external_controls(idf)
    if external:
        warnings.warn(f'The model {model.name} has objects that can open and close its windows outside the EMS '
                      f'({sorted(set(external))}), which an actuator of accim would release on the days that are not '
                      f'design days, so accim does not close its windows on the design days: EnergyPlus sizes the HVAC '
                      f'systems with them as the model opens them.', stacklevel=find_stack_level())
        return []
    if uses_airflow_network(idf):
        component_type, control_type, prefix, suffix = _AFN_ACTUATOR
        openings = [surface for surface, _ in afn_openings(idf, zones)]
        controlled = occupant_controlled_surfaces(idf, openings)
        if controlled:
            warnings.warn(f'The windows and doors {controlled} of the model {model.name} have an occupant ventilation '
                          f'control (AirflowNetwork:OccupantVentilationControl), which overrides the EMS, so accim '
                          f'cannot close them on the design days: EnergyPlus sizes the HVAC systems with them as the '
                          f'control opens them.', stacklevel=find_stack_level())
            skipped = {surface.upper() for surface in controlled}
            openings = [surface for surface in openings if surface.upper() not in skipped]
    else:
        component_type, control_type, prefix, suffix = _VENTILATION_ACTUATOR
        openings = [instance for instance, _, _ in ventilation_instances(idf, zones)]
    # The actuators of the model on the same windows: that of accim would release them on the other days
    already = {str(actuator.Actuated_Component_Unique_Name).strip().upper(): str(actuator.Name)
               for actuator in _program_actuators(idf, component_type)}
    own = {str(actuator.Actuated_Component_Unique_Name).strip().upper(): str(actuator.Name)
           for actuator in idf.idfobjects['EnergyManagementSystem:Actuator']
           if str(actuator.Actuated_Component_Type).strip().upper() == component_type.upper()
           and str(actuator.Actuated_Component_Control_Type).strip().upper() == control_type.upper()
           and str(actuator.Name) not in already.values()}
    of_accim = _mixed_mode_actuators(idf)
    openings = [opening for opening in openings if own.get(opening.upper(), '').strip().upper() not in of_accim]
    actuated = [opening for opening in openings if opening.upper() in own]
    if actuated:
        warnings.warn(f'The EMS actuators {[own[opening.upper()] for opening in actuated]} of the model {model.name} '
                      f'give the opening of the windows and doors (or the flow rate of the ventilation objects) '
                      f'{actuated}, so accim does not close them on the design days: they keep the control of the EMS '
                      f'of the model.', stacklevel=find_stack_level())
        openings = [opening for opening in openings if opening.upper() not in own]
    used = _erl_names(idf)
    actuators = []
    for opening in openings:
        if opening.upper() in already:
            actuators.append((already[opening.upper()], opening, component_type, control_type))
            continue
        base = sanitize_ems_name(opening)
        # EnergyPlus stops with the names of EMS variables that do not begin with a letter
        base = (base if re.match('[A-Za-z]', base) else prefix + base) + suffix
        name, number = base, 1
        while name.upper() in used:
            number += 1
            name = f'{base}_{number}'
        used.add(name.upper())
        actuators.append((name, opening, component_type, control_type))
    return actuators


def _mixed_mode_actuators(idf) -> Set[str]:
    """The EMS actuators, in upper case, that the programs of a mixed mode of accim set."""
    return {match.group(1).upper() for program in idf.idfobjects['EnergyManagementSystem:Program']
            if str(program.Name).strip().upper().startswith(_MIXED_MODE_PROGRAMS)
            for match in (_SET_LINE.match(str(line).strip()) for line in program.fieldvalues[2:]) if match}


def _program_actuators(idf, *component_types: str) -> List[Any]:
    """The EMS actuators of some component types that the program ``CloseWindowsOnDesignDays`` of a model sets."""
    program = idf.getobject('EnergyManagementSystem:Program', PROGRAM)
    if program is None:
        return []
    lines = [str(line).strip() for line in program.fieldvalues[2:]]
    named = {match.group(1).upper() for match in map(_SET_LINE.match, lines) if match}
    types = {component_type.upper() for component_type in component_types}
    return [actuator for actuator in idf.idfobjects['EnergyManagementSystem:Actuator']
            if str(actuator.Name).strip().upper() in named
            and str(actuator.Actuated_Component_Type).strip().upper() in types]


def _release_actuators(idf, gone: Callable[[str, str], bool]) -> List[str]:
    """Take some actuators away from the program ``CloseWindowsOnDesignDays`` of a model, with their lines. The program
    and its calling manager are removed if it closes nothing else.

    :param gone: The function that says whether an actuator goes, from its component type and the unique name of its
        component, both in upper case.
    :return: The actuators removed.
    """
    removed = []
    for actuator in _program_actuators(idf, _AFN_ACTUATOR[0], _VENTILATION_ACTUATOR[0]):
        if gone(str(actuator.Actuated_Component_Type).strip().upper(),
                str(actuator.Actuated_Component_Unique_Name).strip().upper()):
            removed.append(str(actuator.Name))
            idf.removeidfobject(actuator)
    if not removed:
        return []
    program = idf.getobject('EnergyManagementSystem:Program', PROGRAM)
    lines = [str(line) for line in program.fieldvalues[2:] if str(line).strip()]
    names = {name.strip().upper() for name in removed}
    kept = [line for line in lines if not (_SET_LINE.match(line) and _SET_LINE.match(line).group(1).upper() in names)]
    if any(_SET_LINE.match(line) for line in kept):
        set_program_lines(program, kept)
    else:
        idf.removeidfobject(program)
        manager = idf.getobject('EnergyManagementSystem:ProgramCallingManager', PROGRAM)
        if manager is not None:
            idf.removeidfobject(manager)
    return removed


def release_windows(idf, components: Iterable[str]) -> List[str]:
    """Take some windows away from the program ``CloseWindowsOnDesignDays`` of a model, with their actuators: those
    that a mixed mode takes, which closes them on the design days itself (two EMS actuators of a window would undo each
    other).

    :param components: The names of the windows and doors (those of their AirflowNetwork surfaces).
    :return: The actuators removed.
    """
    taken = {component.upper() for component in components}
    return _release_actuators(idf, lambda component_type, component: component_type == _AFN_ACTUATOR[0].upper()
                              and component in taken)


def _design_day_sensor(model: Union[AccimModel, ModelWithOwnHvac]) -> str:
    """Add the schedule of the design days and the EMS sensor of its value, unless the model has one; return the name
    of the sensor: that of a sensor of the model that reads the schedule (``DesignDay``, as in mixed mode), or
    ``DesignDay`` if no other EMS variable of the model has that name, or ``DesignDay_2``, ``DesignDay_3``...
    otherwise."""
    idf = model.idf
    add_design_day_schedule(model)
    for sensor in idf.idfobjects['EnergyManagementSystem:Sensor']:
        if (str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name).strip().upper() == DESIGN_DAY_SCHEDULE.upper()
                and str(sensor.OutputVariable_or_OutputMeter_Name).strip().upper() == 'SCHEDULE VALUE'):
            return str(sensor.Name)
    used = _erl_names(idf)
    name, number = _SENSOR, 1
    while name.upper() in used:
        number += 1
        name = f'{_SENSOR}_{number}'
    add_sensor(model, name, DESIGN_DAY_SCHEDULE, 'Schedule Value')
    return name


def close_windows_on_design_days(model: Union[AccimModel, ModelWithOwnHvac]) -> List[str]:
    """Add to a model the EMS objects that close its windows and doors on the design days, but for those that a mixed
    mode opens and closes (see the module): the sensor ``DesignDay`` (and its schedule; see
    :func:`_design_day_sensor`), the actuators of :func:`design_day_actuators`, the program
    ``CloseWindowsOnDesignDays`` and its program calling manager. A model without such windows and doors does not
    change. In one that already has the program, those that it lacks are added, and those that it no longer has to close
    are taken away with their actuators.

    :return: The windows and doors (or the instances of the ventilation objects) that the program closes.
    """
    idf = model.idf
    actuators = design_day_actuators(model)
    wanted = {(component_type.upper(), component.upper()) for _, component, component_type, _ in actuators}
    released = _release_actuators(idf, lambda component_type, component: (component_type, component) not in wanted)
    if released:
        model.log(f'Removed - the EMS actuators {released}, of windows that {PROGRAM} no longer closes')
    if not actuators:
        return []
    closed = [actuator[1] for actuator in actuators]
    already = {str(actuator.Name).upper()
               for actuator in _program_actuators(idf, _AFN_ACTUATOR[0], _VENTILATION_ACTUATOR[0])}
    new = [actuator for actuator in actuators if actuator[0].upper() not in already]
    if not new:
        model.log(f'Not added - {PROGRAM} Program')
        return closed
    sensor = _design_day_sensor(model)
    for name, component, component_type, control_type in new:
        _add_actuator(model, name, component, component_type, control_type)
    names = [actuator[0] for actuator in actuators]
    lines = [f'if {sensor} == 1', *(f'set {name} = 0' for name in names), 'else',
             *(f'set {name} = Null' for name in names), 'endif']
    program = idf.getobject('EnergyManagementSystem:Program', PROGRAM)
    if program is None:
        add_program(idf, PROGRAM, lines)
        model.log(f'Added - {PROGRAM} Program')
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=PROGRAM,
                         EnergyPlus_Model_Calling_Point='BeginTimestepBeforePredictor', Program_Name_1=PROGRAM)
        model.log(f'Added - {PROGRAM} Program Calling Manager')
    else:
        set_program_lines(program, lines)
        model.log(f'Changed - {PROGRAM} Program')
    model.log(f'The windows and doors that are closed on the design days in the model {model.name} are:', *closed)
    return closed
