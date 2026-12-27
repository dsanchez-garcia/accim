# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The three ways of deciding when the windows take over from the HVAC system in mixed mode (``mixed_mode_control``, an
argument of :class:`accim.sim.accis.AddAccis`, of :func:`accim.sim.accis.modify_accis` and of ``zone_arguments``;
decided by the author on 2026-12-27, ``notes/decisions.md``). They act in HVAC mode 2 of the script types 'vrf_mm' and
'ex_mm':

- ``'default'``: the programs that accim always had. The windows of a zone open only if its HVAC system neither heated
  nor cooled in the previous timestep, so they stay closed while its coil holds the zone at its cooling setpoint. The
  option ``hvac_off_with_windows_open`` (:mod:`accim.sim.ems.hvac_off`) is of this mode.
- ``'rule'``: in every timestep the temperatures of the zone and of the outdoor air are compared to know whether the
  zone would stay within its setpoints with the windows open (:mod:`accim.sim.ems.window_rule`). It has no parameters.
- ``'trial_and_lock'``: the coil lowers the zone to its ventilation setpoint, the windows are tried from there, and no
  other changeover is tried for some time if they fail (:mod:`accim.sim.ems.changeover`). Its parameters are the five
  arguments ``changeover_...``, which are an error with the other two.

With ``'rule'`` and ``'trial_and_lock'`` the HVAC system of a zone neither heats nor cools while its windows are open,
always: it is not an option there.

The input of a zone is ``MixedModeCtrl`` (:data:`CONTROLS`) in its program SetInputData_<zone>, which the zones with
``'default'`` do not have: their programs, and so their output IDFs, are those of a model without the argument.
:func:`set_mixed_mode_control_code` writes the programs, the sensors and the outputs of each zone from its inputs, and
removes those of the modes that it no longer has.
"""

import numbers
from typing import Any, Dict, Iterable, List, Mapping, Optional

import numpy as np

__all__ = [
    'ARGUMENT',
    'CONTROLS',
    'DEFAULT',
    'INPUT',
    'OUTPUTS',
    'RULE',
    'TRIAL_AND_LOCK',
    'check_arguments_of_zones',
    'check_control',
    'check_control_code',
    'check_earlier_changeover',
    'check_parameters',
    'control_inputs',
    'has_control',
    'remove_mixed_mode_control',
    'resulting_control',
    'set_mixed_mode_control_code',
    'zones_with_control',
]

DEFAULT, RULE, TRIAL_AND_LOCK = 'default', 'rule', 'trial_and_lock'
#: The argument, and its input, with the code of each mode (the parametric module gives the codes)
ARGUMENT = 'mixed_mode_control'
INPUT = 'MixedModeCtrl'
CONTROLS = {DEFAULT: 0, RULE: 1, TRIAL_AND_LOCK: 2}
#: The EMS sensors that the programs of the modes read besides those of accim (``<zone>_<suffix>``)
_SENSORS = {'AirT': 'Zone Mean Air Temperature', 'RadT': 'Zone Mean Radiant Temperature'}
_SENSORS_OF = {RULE: ('AirT', 'RadT'), TRIAL_AND_LOCK: ('RadT',)}
#: The outputs of the EMS of the zones of each mode (``<output>_<zone>``): the EMS variable (``<variable>_<zone>``) and
#: its units. They are requested at timestep frequency only: their averages say nothing
OUTPUTS = {
    RULE: {
        'Window Decision': ('WinReason', ''),
        'Air Temperature Read by the EMS': ('AirTRead', 'C'),
        'Mean Radiant Temperature Read by the EMS': ('RadTRead', 'C'),
    },
    TRIAL_AND_LOCK: {
        'Lowered to the Ventilation Setpoint': ('ToVST', ''),
        'Mean Radiant Temperature Read by the EMS': ('RadTRead', 'C'),
    },
}


def check_control(value: Any, where: str = '') -> str:
    """The mode of a value of ``mixed_mode_control``: its name, or its code (0, 1 or 2, as the parametric module gives
    it).

    :param where: The zone, for the message.
    :raises ValueError: If it is not one of them.
    """
    if isinstance(value, str) and value in CONTROLS:
        return value
    if isinstance(value, numbers.Real) and not isinstance(value, (bool, np.bool_)):
        for name, code in CONTROLS.items():
            if value == code:
                return name
    suffix = f' (zone {where!r})' if where else ''
    raise ValueError(f"{ARGUMENT} must be 'default', 'rule' or 'trial_and_lock' (or their codes, 0, 1 and 2){suffix}, "
                     f'not {value!r}.')


def resulting_control(arguments: Mapping[str, Any], current: Optional[Mapping[str, Any]] = None) -> str:
    """The mode that a zone has with some arguments (None is not given): that given, or else that of its inputs
    (``current``), or else 'default'."""
    value = arguments.get(ARGUMENT)
    if value is None:
        value = (current or {}).get(INPUT, CONTROLS[DEFAULT])
    return check_control(value)


def control_inputs(arguments: Mapping[str, Any], current: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """The inputs of the mode of a zone: ``MixedModeCtrl`` (none with 'default') and, with 'trial_and_lock', those of
    :func:`accim.sim.ems.changeover.changeover_inputs`."""
    from accim.sim.ems.changeover import changeover_inputs

    control = resulting_control(arguments, current)
    if control == DEFAULT:
        return {}
    return {INPUT: CONTROLS[control], **changeover_inputs(arguments, current)}


def check_arguments_of_zones(arguments: Mapping[str, Any], zone_arguments: Mapping[Any, Mapping[str, Any]],
                             current: Optional[Mapping[str, Mapping[str, Any]]] = None) -> None:
    """Check ``mixed_mode_control`` and the arguments ``changeover_...`` of a call (None is not given) and of its
    ``zone_arguments``: that they are valid, and that those of the trial and lock are given with it only.

    :param current: The inputs of every zone of the model, for :func:`accim.sim.accis.modify_accis`, whose zones keep
        what the call does not give; None for :class:`accim.sim.accis.AddAccis`.
    :raises ValueError: If an argument is not valid, or one of the trial and lock is given and no zone (or not that
        zone, in ``zone_arguments``) has 'trial_and_lock'.
    """
    from accim.sim.ems.changeover import ARGUMENTS, check_changeover_arguments

    def of_the_trial(own: Mapping[str, Any]) -> Dict[str, Any]:
        return {name: own[name] for name in ARGUMENTS if own.get(name) is not None}

    def refuse(names: Iterable[str], where: str) -> None:
        raise ValueError(f"{', '.join(names)}: only {ARGUMENT}='trial_and_lock' has these arguments, and {where}. The "
                         f"other modes ('default' and 'rule') have none.")

    shared = resulting_control(arguments)
    check_changeover_arguments(**of_the_trial(arguments))
    inputs = dict(current or {})
    controls = [] if inputs else [shared]
    for zone, own in zone_arguments.items():
        if own.get(ARGUMENT) is not None:
            check_control(own[ARGUMENT], where=str(zone))
        check_changeover_arguments(**of_the_trial(own), where=str(zone))
        control = resulting_control({ARGUMENT: arguments.get(ARGUMENT), **own}, inputs.get(zone))
        controls.append(control)
        if of_the_trial(own) and control != TRIAL_AND_LOCK:
            refuse(of_the_trial(own), f'the zone {str(zone)!r} has {control!r}')
    controls += [resulting_control(arguments, own) for zone, own in inputs.items() if zone not in zone_arguments]
    if of_the_trial(arguments) and TRIAL_AND_LOCK not in controls:
        refuse(of_the_trial(arguments), 'no zone has it')


def check_parameters(buildings: Iterable[Any], parameters: Mapping[str, Any]) -> None:
    """Look at the parameters of a study of the parametric module when they are set: the parameters ``changeover_...``
    do nothing if neither ``mixed_mode_control`` has 2 (the trial and lock) among its options (or in its range) nor,
    without that parameter, a zone of the models has it.

    :param buildings: The models of the study (what is not a model is left out: a study can be planned without
        them).
    :param parameters: Its parameters of accim, ``{name: options or range}``.
    :raises ValueError: If a parameter ``changeover_...`` would do nothing.
    """
    from accim.sim.ems.changeover import ARGUMENTS

    given = [name for name in ARGUMENTS if name in parameters]
    if not given:
        return
    models = [building for building in buildings if hasattr(building, 'idfobjects')]
    if ARGUMENT in parameters:
        values = parameters[ARGUMENT]
        if isinstance(values, tuple) and len(values) == 2:
            some = min(values) <= CONTROLS[TRIAL_AND_LOCK] <= max(values)
        else:
            some = CONTROLS[TRIAL_AND_LOCK] in (list(values) if isinstance(values, (list, tuple)) else [values])
    else:
        some = not models or any(zones_with_control(building, TRIAL_AND_LOCK) for building in models)
    if not some:
        raise ValueError(f"The parameters {given} are of mixed_mode_control 2 (the trial and lock), which no "
                         f"simulation of the study would have: add '{ARGUMENT}' with 2 among its options, or leave "
                         f"them out.")


def zones_with_control(idf, control: str) -> Dict[str, Dict[str, Any]]:
    """The inputs of the zones of a model with one of the modes 'rule' and 'trial_and_lock' (by the names of the zones
    in the EMS objects)."""
    from accim.sim.ems.inputs import input_programs, read_inputs

    inputs = {zone: read_inputs(program) for zone, program in input_programs(idf).items()}
    return {zone: own for zone, own in inputs.items() if own.get(INPUT) == CONTROLS[control]}


def has_control(idf) -> bool:
    """True if a zone of the model has the mode 'rule' or 'trial_and_lock'."""
    return any(zones_with_control(idf, control) for control in (RULE, TRIAL_AND_LOCK))


def check_earlier_changeover(idf) -> None:
    """Raise a ValueError if a zone has the changeover of the development of accim 1.2.0 from 2026-12-23 to 2026-12-27
    (the inputs of the changeover without that of the mode, and a program that is not that of accim), which this
    version cannot take away: its programs would stay without their inputs, and EnergyPlus would stop."""
    from accim.sim.ems.changeover import INPUTS, _APPLY_PREFIX, _kind, _lines
    from accim.sim.ems.inputs import input_programs, read_inputs

    programs = {str(program.Name).upper(): program for program in idf.idfobjects['EnergyManagementSystem:Program']}
    for zone, program in input_programs(idf).items():
        inputs = read_inputs(program)
        apply = programs.get(f'{_APPLY_PREFIX}{zone}'.upper())
        if INPUTS[0] in inputs and INPUT not in inputs and apply is not None and _kind(_lines(apply), zone) is None:
            raise ValueError(f'The zone {zone!r} has the changeover from the cooling to the windows of an earlier '
                             f'development version of accim 1.2.0, which this version does not take away. Add the '
                             f'ACCIS with this version to the model without it.')


def check_control_code(idf, controls: Mapping[str, str]) -> None:
    """Raise the ValueError that :func:`set_mixed_mode_control_code` would raise for a model whose zones have the modes
    of ``controls``, before anything of the model changes.

    :param controls: The mode of each zone (by its name in the EMS objects).
    :raises ValueError: If a zone with 'rule' or 'trial_and_lock' is not in mixed mode, or its programs are not those
        of this version of accim, a zone has the changeover of an
        earlier development version, or the model has an EMS sensor of its own with the name of one of these.
    """
    from accim.sim.ems.changeover import check_changeover_code
    from accim.sim.ems.window_rule import check_rule_code

    check_earlier_changeover(idf)
    check_changeover_code(idf, [zone for zone, control in controls.items() if control == TRIAL_AND_LOCK])
    check_rule_code(idf, [zone for zone, control in controls.items() if control == RULE])
    for zone, control in controls.items():
        for suffix in _SENSORS_OF.get(control, ()):
            sensor = idf.getobject('EnergyManagementSystem:Sensor', f'{zone}_{suffix}')
            if sensor is not None and (str(sensor.OutputVariable_or_OutputMeter_Name).strip().lower()
                                       != _SENSORS[suffix].lower()):
                raise ValueError(f'The model has an EMS sensor {zone}_{suffix} that reads another output than '
                                 f"'{_SENSORS[suffix]}', which {ARGUMENT}={control!r} needs. Rename it.")


def _add_sensors(idf, zones: Mapping[str, str]) -> None:
    for zone, control in zones.items():
        key = idf.getobject('EnergyManagementSystem:Sensor', f'{zone}_OpT').OutputVariable_or_OutputMeter_Index_Key_Name
        for suffix in _SENSORS_OF[control]:
            if idf.getobject('EnergyManagementSystem:Sensor', f'{zone}_{suffix}') is None:
                idf.newidfobject('EnergyManagementSystem:Sensor', Name=f'{zone}_{suffix}',
                                 OutputVariable_or_OutputMeter_Index_Key_Name=key,
                                 OutputVariable_or_OutputMeter_Name=_SENSORS[suffix])


def _remove_objects(idf, zones: Mapping[str, str]) -> None:
    """Remove the sensors, the outputs and the copies of the sensors of the modes that the zones do not have."""
    from accim.sim.ems.inputs import input_programs
    from accim.sim.ems.objects import remove_ems_objects

    needed = {name for zone, control in zones.items() for name in _names_of(zone, control)}
    every = {name for zone in input_programs(idf) for control in OUTPUTS for name in _names_of(zone, control)}
    unused = every - needed
    # The two with a copy of a sensor: AirTRead_<zone> and RadTRead_<zone>
    remove_ems_objects(idf, outputs=[name for kind, name in unused if kind == 'output'],
                       variables=[name for kind, name in unused if kind == 'copy'])
    read = {word.upper() for program in idf.idfobjects['EnergyManagementSystem:Program']
            for line in program.fieldvalues[2:] for word in _words(line)}
    for kind, name in unused:
        if kind == 'sensor' and name.upper() not in read:
            sensor = idf.getobject('EnergyManagementSystem:Sensor', name)
            if (sensor is not None and str(sensor.OutputVariable_or_OutputMeter_Name).strip()
                    == _SENSORS[name.rsplit('_', 1)[1]]):
                idf.removeidfobject(sensor)


def _words(line: Any) -> List[str]:
    return ''.join(letter if letter.isalnum() or letter == '_' else ' ' for letter in str(line)).split()


def _names_of(zone: str, control: str) -> set:
    return ({('sensor', f'{zone}_{suffix}') for suffix in _SENSORS_OF[control]}
            | {('copy', f'{suffix}Read_{zone}') for suffix in _SENSORS_OF[control]}
            | {('output', f'{output}_{zone}') for output in OUTPUTS[control]})


def _add_outputs(idf, zones: Mapping[str, str], frequencies: Iterable[str]) -> None:
    wanted = any(str(frequency).strip().lower() == 'timestep' for frequency in frequencies)
    requested = {str(output.Variable_Name).strip().upper() for output in idf.idfobjects['Output:Variable']
                 if str(output.Reporting_Frequency).strip().lower() == 'timestep'}
    for zone, control in zones.items():
        for output, (variable, units) in OUTPUTS[control].items():
            name = f'{output}_{zone}'
            if idf.getobject('EnergyManagementSystem:OutputVariable', name) is None:
                idf.newidfobject('EnergyManagementSystem:OutputVariable', Name=name,
                                 EMS_Variable_Name=f'{variable}_{zone}', Type_of_Data_in_Variable='Averaged',
                                 Update_Frequency='ZoneTimestep', EMS_Program_or_Subroutine_Name='', Units=units)
            if wanted and name.upper() not in requested:
                idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name,
                                 Reporting_Frequency='Timestep', Schedule_Name='')


def set_mixed_mode_control_code(idf, frequencies: Iterable[str] = ()) -> None:
    """Write the EMS code of the mode of each zone of a model from its inputs (see the module), with its sensors and its
    outputs, and that of ``hvac_off_with_windows_open``; and remove that of the modes that the zones no longer have, so
    that the zones with 'default' have the programs of a model without the argument.

    :param frequencies: The reporting frequencies of the outputs of the model: those of the modes are requested if one
        of them is 'Timestep'.
    :raises ValueError: As :func:`check_control_code`.
    """
    from accim.sim.ems.changeover import _zone_windows, set_changeover_code
    from accim.sim.ems.hvac_off import set_hvac_off_code
    from accim.sim.ems.window_rule import set_rule_code

    zones = {zone: control for control in (RULE, TRIAL_AND_LOCK) for zone in zones_with_control(idf, control)}
    check_control_code(idf, zones)
    set_changeover_code(idf)
    set_hvac_off_code(idf)
    set_rule_code(idf)
    # A zone without windows that accim opens has nothing to change over to: the programs of 'default'
    zones = {zone: control for zone, control in zones.items() if _zone_windows(idf, zone)}
    _remove_objects(idf, zones)
    _add_sensors(idf, zones)
    _add_outputs(idf, zones, frequencies)


def remove_mixed_mode_control(idf) -> bool:
    """Give the mode 'default' to all the zones of a model, which is then as before it had another.

    :return: True if a zone had another.
    :raises ValueError: If the programs of a zone are not those of this version of accim. Nothing changes then.
    """
    from accim.sim.ems.changeover import INPUTS as CHANGEOVER_INPUTS
    from accim.sim.ems.inputs import input_programs, remove_inputs

    had = has_control(idf)
    check_control_code(idf, {zone: control for control in (RULE, TRIAL_AND_LOCK)
                             for zone in zones_with_control(idf, control)})
    # (also the arguments of the trial and lock that the parametric module left waiting in a zone without it)
    for program in input_programs(idf).values():
        remove_inputs(program, [INPUT, *CHANGEOVER_INPUTS])
    if had:
        set_mixed_mode_control_code(idf)
    return had
