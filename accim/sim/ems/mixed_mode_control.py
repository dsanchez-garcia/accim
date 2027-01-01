# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The two ways of deciding when the windows take over from the HVAC system in mixed mode (``mixed_mode_control``, an
argument of :class:`accim.sim.accis.AddAccis`, of :func:`accim.sim.accis.modify_accis` and of ``zone_arguments``;
decided by the author on 2026-12-27, ``notes/decisions.md``). They act in HVAC mode 2 of the script types 'vrf_mm' and
'ex_mm':

- ``'default'``: the programs that accim always had. The windows of a zone open only if its HVAC system neither heated
  nor cooled in the previous timestep, so they stay closed while its coil holds the zone at its cooling setpoint. In
  a zone that its existing HVAC system cannot cool (:func:`accim.sim.hvac.existing.zones_without_cooling`), only the
  heating counts, and the windows open above the cooling setpoint too. The option ``hvac_off_with_windows_open``
  (:mod:`accim.sim.ems.hvac_off`) is of this mode.
- ``'rule'``: in every timestep the temperatures of the zone and of the outdoor air are compared to know whether the
  zone would stay within its setpoints with the windows open (:mod:`accim.sim.ems.window_rule`). It has no parameters,
  and the HVAC system of a zone neither heats nor cools while its windows are open, always: it is not an option there.

How much the windows open is the ventilation control (``ventilation_control``): in full with 0 and 1, by the difference
between the temperatures with 2 and 3, and as much as the zone needs to stay at its ventilation setpoint with 4
(:mod:`accim.sim.ems.auto_opening`), whose programs, sensors and outputs this module writes too.

The input of a zone is ``MixedModeCtrl`` (:data:`CONTROLS`) in its program SetInputData_<zone>, which the zones with
``'default'`` do not have: their programs, and so their output IDFs, are those of a model without the argument.
:func:`set_mixed_mode_control_code` writes the programs, the sensors and the outputs of each zone from its inputs, and
removes those of the mode that it no longer has.

The development of accim 1.2.0 had a third one from 2026-12-23 to 2026-12-28, the trial and lock (the changeover from
the cooling to the windows), which the author removed before the release: the rule keeps the zones within their setpoints
better, with less energy and without parameters (:func:`check_no_changeover` recognises the models that have it).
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
    'TIMESTEP_OUTPUTS',
    'check_arguments_of_zones',
    'check_control',
    'check_control_code',
    'check_no_changeover',
    'check_parameters',
    'control_inputs',
    'has_control',
    'has_control_code',
    'remove_mixed_mode_control',
    'resulting_control',
    'set_mixed_mode_control_code',
    'zones_with_control',
]

DEFAULT, RULE = 'default', 'rule'
#: The argument, and its input, with the code of each mode (the parametric module gives the codes)
ARGUMENT = 'mixed_mode_control'
INPUT = 'MixedModeCtrl'
CONTROLS = {DEFAULT: 0, RULE: 1}
#: The EMS sensors that the programs of the modes read besides those of accim (``<zone>_<suffix>``)
_SENSORS = {'AirT': 'Zone Mean Air Temperature', 'RadT': 'Zone Mean Radiant Temperature', **_OPENING_SENSORS}
#: The zones with ventilation control 4 (:mod:`accim.sim.ems.auto_opening`) have others: those with 'default', and those
#: with 'rule'
_OPENING, _OPENING_RULE = 'ventilation_control=4', f"ventilation_control=4 with {ARGUMENT}={RULE!r}"
_SENSORS_OF = {RULE: ('AirT', 'RadT'), _OPENING: tuple(_OPENING_SENSORS), _OPENING_RULE: tuple(_OPENING_SENSORS)}
#: The outputs of the EMS of the zones with 'rule' (``<output>_<zone>``): the EMS variable (``<variable>_<zone>``) and
#: its units. They are requested at timestep frequency only: their averages say nothing
OUTPUTS = {
    RULE: {
        'Window Decision': ('WinReason', ''),
        'Air Temperature Read by the EMS': ('AirTRead', 'C'),
        'Mean Radiant Temperature Read by the EMS': ('RadTRead', 'C'),
    },
}
_OUTPUTS_OF = {**OUTPUTS, _OPENING: _OPENING_OUTPUTS, _OPENING_RULE: {
    'Window Decision': OUTPUTS[RULE]['Window Decision'], **AUTOMATIC_OUTPUTS, **_OPENING_OUTPUTS}}
#: All of them: the outputs of the zones that are requested at timestep frequency only
TIMESTEP_OUTPUTS = tuple(dict.fromkeys(output for outputs in _OUTPUTS_OF.values() for output in outputs))


def check_control(value: Any, where: str = '') -> str:
    """The mode of a value of ``mixed_mode_control``: its name, or its code (0 or 1, as the parametric module gives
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
    raise ValueError(f"{ARGUMENT} must be 'default' or 'rule' (or their codes, 0 and 1){suffix}, not {value!r}.")


def resulting_control(arguments: Mapping[str, Any], current: Optional[Mapping[str, Any]] = None) -> str:
    """The mode that a zone has with some arguments (None is not given): that given, or else that of its inputs
    (``current``), or else 'default'."""
    value = arguments.get(ARGUMENT)
    if value is None:
        value = (current or {}).get(INPUT, CONTROLS[DEFAULT])
    return check_control(value)


def control_inputs(arguments: Mapping[str, Any], current: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """The input of the mode of a zone, ``MixedModeCtrl`` (none with 'default')."""
    control = resulting_control(arguments, current)
    return {} if control == DEFAULT else {INPUT: CONTROLS[control]}


def check_arguments_of_zones(arguments: Mapping[str, Any], zone_arguments: Mapping[Any, Mapping[str, Any]]) -> None:
    """Check ``mixed_mode_control`` in the arguments of a call (None is not given) and in its ``zone_arguments``.

    :raises ValueError: If a value is not one of the modes.
    """
    resulting_control(arguments)
    for zone, own in zone_arguments.items():
        if own.get(ARGUMENT) is not None:
            check_control(own[ARGUMENT], where=str(zone))


def _gives(parameters: Mapping[str, Any], name: str, value: int) -> bool:
    """True if a parameter of a study has a value among its options, or in its range."""
    if name not in parameters:
        return False
    values = parameters[name]
    if isinstance(values, tuple) and len(values) == 2:
        return min(values) <= value <= max(values)
    return value in (list(values) if isinstance(values, (list, tuple)) else [values])


def check_parameters(buildings: Iterable[Any], parameters: Mapping[str, Any]) -> None:
    """Look at the parameters of a study of the parametric module when they are set, so that what no simulation could
    do is found then: natural ventilation (HVAC mode 1) with a ventilation control of mixed mode (2, 3 or 4), with which
    EnergyPlus stops, because the study has one of the two parameters and a model has the other. Not a study with the
    HVAC mode and a model with ventilation control 4, the default of mixed mode: its simulations with natural ventilation
    have 0 (:func:`accim.parametric_and_optimisation.funcs_for_besos.param_accis.modify_HVACmode`). Nor a study with
    both parameters, some of whose combinations are valid: the full set leaves the others out
    (:func:`accim.parametric_and_optimisation.funcs_for_besos.param_accis.drop_invalid_param_combinations`), and the
    simulations of the plans of the user and of the optimisations that ask for one of them stop before EnergyPlus
    (:func:`accim.parametric_and_optimisation.funcs_for_besos.param_accis.check_setpoint_pairs`). And a model with the
    changeover of a development version (:func:`check_no_changeover`).

    :param buildings: The models of the study (what is not a model is left out: a study can be planned without
        them).
    :param parameters: Its parameters of accim, ``{name: options or range}``.
    :raises ValueError: In those cases.
    """
    from accim.sim.ems.auto_opening import AUTOMATIC_OPENING
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.generation import VENTILATION_CONTROLS

    models = [model for model in buildings if hasattr(model, 'idfobjects')]
    for model in models:
        check_no_changeover(model)
    mode, opening = 'hvac_mode', 'ventilation_control'
    if (mode in parameters) == (opening in parameters):
        return
    of_mixed_mode = [control for control in VENTILATION_CONTROLS if control not in (0, 1)]
    given, values, other, variable, not_valid = (
        (mode, [1], opening, 'VentCtrl', [control for control in of_mixed_mode if control != AUTOMATIC_OPENING])
        if mode in parameters else (opening, of_mixed_mode, mode, 'HVACmode', [1]))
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


def zones_with_control(idf, control: str) -> Dict[str, Dict[str, Any]]:
    """The inputs of the zones of a model with a mode that is not 'default' (by the names of the zones in the EMS
    objects)."""
    from accim.sim.ems.inputs import input_programs, read_inputs

    inputs = {zone: read_inputs(program) for zone, program in input_programs(idf).items()}
    return {zone: own for zone, own in inputs.items() if own.get(INPUT) == CONTROLS[control]}


def has_control(idf) -> bool:
    """True if a zone of the model has the mode 'rule'."""
    return bool(zones_with_control(idf, RULE))


def has_control_code(idf) -> bool:
    """True if :func:`set_mixed_mode_control_code` has something to write in a model, or to take away from it: a zone
    has the mode 'rule', the option ``hvac_off_with_windows_open`` or ventilation control 4 (or still has its programs).
    The programs of the other models are those of 'default'."""
    from accim.sim.ems.auto_opening import has_automatic_opening
    from accim.sim.ems.hvac_off import has_hvac_off

    return has_control(idf) or has_hvac_off(idf) or has_automatic_opening(idf)


def check_no_changeover(idf) -> None:
    """Raise a ValueError if a zone has the changeover from the cooling to the windows of the development of accim 1.2.0
    (from 2026-12-23 to 2026-12-28), or the inputs that its parameters left in it, which this version cannot take away:
    that of the ACCIS (``mixed_mode_control='trial_and_lock'`` from 2026-12-27), whose programs would stay without
    their inputs, with which EnergyPlus would stop; or that of the mixed mode of the setpoints based on the PMV
    (:mod:`accim.sim.pmv_mixed_mode`, ``changeover_temp_diff``), whose inputs would stay without their programs."""
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.pmv_mixed_mode import INPUT_PROGRAM_PREFIX

    def error(zone: str, argument: str, again: str) -> ValueError:
        return ValueError(f"The zone {zone!r} has the changeover from the cooling to the windows ({argument}) of a "
                          f"development version of accim 1.2.0, which accim no longer has and cannot take away. "
                          f"{again} with this version to the model without it.")

    for zone, program in input_programs(idf).items():
        inputs = read_inputs(program)
        if (any(str(name).startswith('Changeover') for name in inputs)
                or inputs.get(INPUT, CONTROLS[DEFAULT]) not in CONTROLS.values()):
            raise error(zone, f"{ARGUMENT}='trial_and_lock'", 'Add the ACCIS')
    for program in idf.idfobjects['EnergyManagementSystem:Program']:
        name = str(program.Name)
        if (name.upper().startswith(INPUT_PROGRAM_PREFIX.upper())
                and any(str(variable).upper().startswith('CHANGEOVER_') for variable in read_inputs(program))):
            raise error(name[len(INPUT_PROGRAM_PREFIX):], 'changeover_temp_diff, with the setpoints based on the PMV',
                        'Apply those setpoints')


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
    :raises ValueError: If a zone with 'rule' or ventilation control 4 is not in mixed mode, or its programs are not
        those of this version of accim, a zone has the changeover of a development version, or the model has an EMS
        sensor of its own with the name of one of these.
    """
    from accim.sim.ems.auto_opening import check_auto_opening_code
    from accim.sim.ems.window_rule import check_rule_code

    automatic = list(automatic)
    check_no_changeover(idf)
    check_auto_opening_code(idf, automatic)
    check_rule_code(idf, [zone for zone, control in controls.items() if control == RULE])
    for zone, control in _what_the_zones_have(controls, automatic).items():
        for suffix in _SENSORS_OF[control]:
            sensor = idf.getobject('EnergyManagementSystem:Sensor', f'{zone}_{suffix}')
            if sensor is not None and (str(sensor.OutputVariable_or_OutputMeter_Name).strip().lower()
                                       != _SENSORS[suffix].lower()):
                argument = f'{ARGUMENT}={control!r}' if control in CONTROLS else control
                raise ValueError(f'The model has an EMS sensor {zone}_{suffix} that reads another output than '
                                 f"'{_SENSORS[suffix]}', which {argument} needs. Rename it"
                                 f"{'.' if control in CONTROLS else ', or give another ventilation_control (0 to 3).'}")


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
    from accim.sim.ems.hvac_off import set_hvac_off_code
    from accim.sim.ems.programs import zone_windows
    from accim.sim.ems.window_rule import set_rule_code

    controls = dict.fromkeys(zones_with_control(idf, RULE), RULE)
    automatic = zones_with_automatic_opening(idf)
    check_control_code(idf, controls, automatic)
    set_auto_opening_code(idf)
    set_hvac_off_code(idf)
    set_rule_code(idf)
    # A zone without windows that accim opens has nothing to change over to: the programs of 'default'
    zones = {zone: control for zone, control in _what_the_zones_have(controls, automatic).items()
             if zone_windows(idf, zone)}
    _remove_objects(idf, zones)
    _add_sensors(idf, zones)
    _add_outputs(idf, zones, frequencies)


def remove_mixed_mode_control(idf) -> bool:
    """Give the mode 'default' to all the zones of a model, which is then as before it had another.

    :return: True if a zone had another.
    :raises ValueError: If the programs of a zone are not those of this version of accim. Nothing changes then.
    """
    from accim.sim.ems.auto_opening import zones_with_automatic_opening
    from accim.sim.ems.inputs import input_programs, remove_inputs

    zones = zones_with_control(idf, RULE)
    check_control_code(idf, dict.fromkeys(zones, RULE), zones_with_automatic_opening(idf))
    if zones:
        for program in input_programs(idf).values():
            remove_inputs(program, [INPUT])
        set_mixed_mode_control_code(idf)
    return bool(zones)
