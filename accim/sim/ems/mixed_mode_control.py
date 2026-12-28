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

How much the windows open is the ventilation control (``ventilation_control``): in full with 0 and 1, by the difference
between the temperatures with 2 and 3, and as much as the zone needs to stay at its ventilation setpoint with 4
(:mod:`accim.sim.ems.auto_opening`, with ``'default'`` and ``'rule'``), whose programs, sensors and outputs this module
writes too.

The input of a zone is ``MixedModeCtrl`` (:data:`CONTROLS`) in its program SetInputData_<zone>, which the zones with
``'default'`` do not have: their programs, and so their output IDFs, are those of a model without the argument.
:func:`set_mixed_mode_control_code` writes the programs, the sensors and the outputs of each zone from its inputs, and
removes those of the modes that it no longer has.
"""

import numbers
from typing import Any, Dict, Iterable, List, Mapping, Optional

import numpy as np

from accim.sim.ems.auto_opening import OUTPUTS as _OPENING_OUTPUTS
from accim.sim.ems.auto_opening import SENSORS as _OPENING_SENSORS
from accim.sim.ems.window_rule import AUTOMATIC_OUTPUTS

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
    'has_control_code',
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
_SENSORS = {'AirT': 'Zone Mean Air Temperature', 'RadT': 'Zone Mean Radiant Temperature', **_OPENING_SENSORS}
#: The zones with ventilation control 4 (:mod:`accim.sim.ems.auto_opening`) have others: those with 'default', and those
#: with 'rule'
_OPENING, _OPENING_RULE = 'ventilation_control=4', f"ventilation_control=4 with {ARGUMENT}={RULE!r}"
_SENSORS_OF = {RULE: ('AirT', 'RadT'), TRIAL_AND_LOCK: ('RadT',), _OPENING: tuple(_OPENING_SENSORS),
               _OPENING_RULE: tuple(_OPENING_SENSORS)}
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
_OUTPUTS_OF = {**OUTPUTS, _OPENING: _OPENING_OUTPUTS, _OPENING_RULE: {
    'Window Decision': OUTPUTS[RULE]['Window Decision'], **AUTOMATIC_OUTPUTS, **_OPENING_OUTPUTS}}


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


def _gives(parameters: Mapping[str, Any], name: str, value: int) -> bool:
    """True if a parameter of a study has a value among its options, or in its range."""
    if name not in parameters:
        return False
    values = parameters[name]
    if isinstance(values, tuple) and len(values) == 2:
        return min(values) <= value <= max(values)
    return value in (list(values) if isinstance(values, (list, tuple)) else [values])


def _check_openings(models: Iterable[Any], parameters: Mapping[str, Any]) -> None:
    """Raise a ValueError if a parameter of a study would give ventilation control 4 to the zones of a model with
    'trial_and_lock', or the other way round: each simulation writes the parameters in the order of the study, so the
    first of these two finds in the zones what the model has of the other."""
    from accim.sim.ems.auto_opening import AUTOMATIC_OPENING, WRONG_CONTROL, zones_with_automatic_opening

    opening = 'ventilation_control'
    first = next((name for name in parameters if name in (ARGUMENT, opening)), None)
    if first is None:
        return
    value, has_the_other = {
        opening: (AUTOMATIC_OPENING, lambda model: zones_with_control(model, TRIAL_AND_LOCK)),
        ARGUMENT: (CONTROLS[TRIAL_AND_LOCK], zones_with_automatic_opening)}[first]
    if _gives(parameters, first, value) and any(has_the_other(model) for model in models):
        other, it = (ARGUMENT, "'trial_and_lock'") if first == opening else (opening, AUTOMATIC_OPENING)
        raise ValueError(f"{WRONG_CONTROL}: the parameter '{first}' has {value} among its options, and a model of the "
                         f"study has zones with {other} {it}. Change it in the model, or give the parameter '{other}', "
                         f"without that value, before '{first}'.")


def _check_natural_ventilation(models: Iterable[Any], parameters: Mapping[str, Any]) -> None:
    """Raise a ValueError if a study would simulate natural ventilation (HVAC mode 1) with a ventilation control of
    mixed mode (2, 3 or 4), with which EnergyPlus stops, because it has one of the two parameters and a model has the
    other. The plans with both leave those combinations out
    (:func:`accim.parametric_and_optimisation.funcs_for_besos.param_accis.drop_invalid_param_combinations`)."""
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.generation import VENTILATION_CONTROLS

    mode, opening = 'hvac_mode', 'ventilation_control'
    if (mode in parameters) == (opening in parameters):
        return
    of_mixed_mode = [control for control in VENTILATION_CONTROLS if control not in (0, 1)]
    given, values, other, variable, not_valid = (
        (mode, [1], opening, 'VentCtrl', of_mixed_mode) if mode in parameters
        else (opening, of_mixed_mode, mode, 'HVACmode', [1]))
    values = [value for value in values if _gives(parameters, given, value)]
    if not values:
        return
    for model in models:
        # (in the models with full air-conditioning, neither means anything)
        if model.getobject('EnergyManagementSystem:Program', 'SetVST') is None:
            continue
        for zone, program in input_programs(model).items():
            value = read_inputs(program).get(variable)
            if value in not_valid:
                raise ValueError(f"Natural ventilation (hvac_mode 1) has the ventilation controls 0 and 1 only: the "
                                 f"parameter '{given}' has {values[0]} among its options, and the zone {zone!r} of a "
                                 f"model of the study has {other} {value}. Change it in the model, or add the "
                                 f"parameter '{other}' to the study.")


def check_parameters(buildings: Iterable[Any], parameters: Mapping[str, Any]) -> None:
    """Look at the parameters of a study of the parametric module when they are set, so that what no simulation could
    do is found then:

    - the parameters ``changeover_...`` do nothing if neither ``mixed_mode_control`` has 2 (the trial and lock) among
      its options (or in its range) nor, without that parameter, a zone of the models has it;
    - ``ventilation_control`` 4 (:mod:`accim.sim.ems.auto_opening`) cannot be given to zones with the trial and lock,
      nor this to zones with that ventilation control;
    - ``hvac_mode`` 1 (natural ventilation) cannot be given to zones with the ventilation controls 2, 3 and 4, nor these
      to zones with that HVAC mode.

    :param buildings: The models of the study (what is not a model is left out: a study can be planned without
        them).
    :param parameters: Its parameters of accim, ``{name: options or range}``, in their order.
    :raises ValueError: In these cases.
    """
    from accim.sim.ems.changeover import ARGUMENTS

    models = [building for building in buildings if hasattr(building, 'idfobjects')]
    _check_openings(models, parameters)
    _check_natural_ventilation(models, parameters)
    given = [name for name in ARGUMENTS if name in parameters]
    if not given:
        return
    if ARGUMENT in parameters:
        some = _gives(parameters, ARGUMENT, CONTROLS[TRIAL_AND_LOCK])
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


def has_control_code(idf) -> bool:
    """True if :func:`set_mixed_mode_control_code` has something to write in a model, or to take away from it: a zone
    has the mode 'rule' or 'trial_and_lock', the option ``hvac_off_with_windows_open`` or ventilation control 4 (or
    still has its programs). The programs of the other models are those of 'default'."""
    from accim.sim.ems.auto_opening import has_automatic_opening
    from accim.sim.ems.hvac_off import has_hvac_off

    return has_control(idf) or has_hvac_off(idf) or has_automatic_opening(idf)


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


def _what_the_zones_have(controls: Mapping[str, str], automatic: Iterable[str]) -> Dict[str, str]:
    """The zones with sensors and outputs besides those of accim, with what gives them to them: a key of
    :data:`_OUTPUTS_OF`.

    :param controls: The mode of the zones.
    :param automatic: The zones with ventilation control 4.
    """
    return {**{zone: control for zone, control in controls.items() if control in _OUTPUTS_OF},
            **{zone: _OPENING_RULE if controls.get(zone) == RULE else _OPENING for zone in automatic}}


def check_control_code(idf, controls: Mapping[str, str], automatic: Iterable[str] = ()) -> None:
    """Raise the ValueError that :func:`set_mixed_mode_control_code` would raise for a model whose zones have the modes
    of ``controls``, before anything of the model changes.

    :param controls: The mode of each zone (by its name in the EMS objects).
    :param automatic: The zones with ventilation control 4 (:mod:`accim.sim.ems.auto_opening`).
    :raises ValueError: If a zone with 'rule', 'trial_and_lock' or ventilation control 4 is not in mixed mode, or its
        programs are not those of this version of accim, a zone has both of the latter two or the changeover of an
        earlier development version, or the model has an EMS sensor of its own with the name of one of these.
    """
    from accim.sim.ems.auto_opening import check_auto_opening_code
    from accim.sim.ems.changeover import check_changeover_code
    from accim.sim.ems.window_rule import check_rule_code

    automatic = list(automatic)
    check_earlier_changeover(idf)
    check_auto_opening_code(idf, {zone: controls.get(zone, DEFAULT) for zone in automatic})
    check_changeover_code(idf, [zone for zone, control in controls.items() if control == TRIAL_AND_LOCK])
    check_rule_code(idf, [zone for zone, control in controls.items() if control == RULE])
    for zone, control in _what_the_zones_have(controls, automatic).items():
        for suffix in _SENSORS_OF[control]:
            sensor = idf.getobject('EnergyManagementSystem:Sensor', f'{zone}_{suffix}')
            if sensor is not None and (str(sensor.OutputVariable_or_OutputMeter_Name).strip().lower()
                                       != _SENSORS[suffix].lower()):
                argument = f'{ARGUMENT}={control!r}' if control in CONTROLS else control
                raise ValueError(f'The model has an EMS sensor {zone}_{suffix} that reads another output than '
                                 f"'{_SENSORS[suffix]}', which {argument} needs. Rename it.")


def _add_sensors(idf, zones: Mapping[str, str]) -> None:
    for zone, control in zones.items():
        key = idf.getobject('EnergyManagementSystem:Sensor', f'{zone}_OpT').OutputVariable_or_OutputMeter_Index_Key_Name
        for suffix in _SENSORS_OF[control]:
            if idf.getobject('EnergyManagementSystem:Sensor', f'{zone}_{suffix}') is None:
                idf.newidfobject('EnergyManagementSystem:Sensor', Name=f'{zone}_{suffix}',
                                 OutputVariable_or_OutputMeter_Index_Key_Name=key,
                                 OutputVariable_or_OutputMeter_Name=_SENSORS[suffix])


def _remove_objects(idf, zones: Mapping[str, str]) -> None:
    """Remove the sensors, the outputs and the copies of the sensors of what the zones do not have."""
    from accim.sim.ems.inputs import input_programs
    from accim.sim.ems.objects import remove_ems_objects

    needed = {name for zone, control in zones.items() for name in _names_of(zone, control)}
    every = {name for zone in input_programs(idf) for control in _OUTPUTS_OF for name in _names_of(zone, control)}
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
            | {('copy', f'{variable}_{zone}') for variable, _ in _OUTPUTS_OF[control].values()
               if variable.endswith('Read')}
            | {('output', f'{output}_{zone}') for output in _OUTPUTS_OF[control]})


def _add_outputs(idf, zones: Mapping[str, str], frequencies: Iterable[str]) -> None:
    wanted = any(str(frequency).strip().lower() == 'timestep' for frequency in frequencies)
    requested = {str(output.Variable_Name).strip().upper() for output in idf.idfobjects['Output:Variable']
                 if str(output.Reporting_Frequency).strip().lower() == 'timestep'}
    for zone, control in zones.items():
        for output, (variable, units) in _OUTPUTS_OF[control].items():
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
    outputs, and that of ``hvac_off_with_windows_open`` and of ventilation control 4; and remove that of what the zones
    no longer have, so that the zones with 'default' have the programs of a model without the argument.

    :param frequencies: The reporting frequencies of the outputs of the model: those of the modes are requested if one
        of them is 'Timestep'.
    :raises ValueError: As :func:`check_control_code`.
    """
    from accim.sim.ems.auto_opening import set_auto_opening_code, zones_with_automatic_opening
    from accim.sim.ems.changeover import _zone_windows, set_changeover_code
    from accim.sim.ems.hvac_off import set_hvac_off_code
    from accim.sim.ems.window_rule import set_rule_code

    controls = {zone: control for control in (RULE, TRIAL_AND_LOCK) for zone in zones_with_control(idf, control)}
    automatic = zones_with_automatic_opening(idf)
    check_control_code(idf, controls, automatic)
    set_changeover_code(idf)
    set_auto_opening_code(idf)
    set_hvac_off_code(idf)
    set_rule_code(idf)
    # A zone without windows that accim opens has nothing to change over to: the programs of 'default'
    zones = {zone: control for zone, control in _what_the_zones_have(controls, automatic).items()
             if _zone_windows(idf, zone)}
    _remove_objects(idf, zones)
    _add_sensors(idf, zones)
    _add_outputs(idf, zones, frequencies)


def remove_mixed_mode_control(idf) -> bool:
    """Give the mode 'default' to all the zones of a model, which is then as before it had another.

    :return: True if a zone had another.
    :raises ValueError: If the programs of a zone are not those of this version of accim. Nothing changes then.
    """
    from accim.sim.ems.auto_opening import zones_with_automatic_opening
    from accim.sim.ems.changeover import INPUTS as CHANGEOVER_INPUTS
    from accim.sim.ems.inputs import input_programs, remove_inputs

    had = has_control(idf)
    check_control_code(idf, {zone: control for control in (RULE, TRIAL_AND_LOCK)
                             for zone in zones_with_control(idf, control)}, zones_with_automatic_opening(idf))
    # (also the arguments of the trial and lock that the parametric module left waiting in a zone without it)
    for program in input_programs(idf).values():
        remove_inputs(program, [INPUT, *CHANGEOVER_INPUTS])
    if had:
        set_mixed_mode_control_code(idf)
    return had
