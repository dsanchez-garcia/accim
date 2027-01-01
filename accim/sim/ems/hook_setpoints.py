# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The setpoints that a hook of the backend of the Python API of EnergyPlus gives to the ACCIS: those of the adaptive
thermal heat balance (ATHB) and of the standard effective temperature (SET) of :mod:`accim.sim.comfort_hooks` (task G1
of the review of accim 1.2.0, finding A4/A6-1 of ``notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md``).

The hooks run at the beginning of each timestep before the EMS programs (``before_programs`` of
:func:`accim.sim.energyplus_api.run_simulation`, as :func:`accim.run.run_ep` passes them), with the values of the
sensors of the timestep, and set for each zone the EMS global variables ``HookAHST_<zone>`` and ``HookACST_<zone>``
(their heating and cooling setpoints, the limits of their comfort band: setpoints without the tolerance) and
``HookSetpoints_<zone>`` (1; the hooks of the SET set it to -1 in the timesteps in which they give the zone no
setpoints, without the values of their sensors, so that the fallback of the EMS of the setpoints of the SET does
nothing in them, :mod:`accim.sim.ems.set_feedback`). The program ``ApplyHookSetpoints_<zone>``, which
``RunACCIS_<zone>`` runs right after SetAST, then sets the setpoints of the ACCIS to them as the subprograms of SetAST
set the adaptive ones:
``AHST = HookAHST_<zone> + AHSTtol`` and ``ACST = HookACST_<zone> + ACSTtol`` (with the tolerance of the setpoints of
the zone), rounded with SetpointAcc (:data:`accim.sim.ems.setpoint_lines.ROUNDING`), and sets ``HookSetpoints_<zone>``
back to 0.
So everything that the ACCIS does after SetAST follows the setpoints of the hook: the minimum and maximum of the
setpoints (:mod:`accim.sim.ems.setpoint_limits`, whose program runs after this one), the setpoints without the tolerance
(SetASTnoTol: those of the hook), the hour counters (CountHours_<zone>, CountHoursNoApp_<zone>, and those of
:mod:`accim.sim.ems.long_term_discomfort`), the thermostats (ApplyAST_<zone>) and the outputs of the setpoints of the zone
(``Adaptive Cooling Setpoint Temperature_<zone>``, with and without the tolerance...). The comfort temperature
(``Comfort Temperature_<zone>``) and the applicability limits with which CountHours_<zone> splits its hours stay those of
the comfort standard of the zone. Without the hook (the EMS backend, or the backend of the API without it),
``HookSetpoints_<zone>`` is 0 (the program ``InitHookSetpoints`` sets it at the beginning of each environment), and the
setpoints are those of the ACCIS, but in the zones with the fallback of the EMS of the setpoints of the SET
(``apply_set_setpoints`` or ``apply_sun2026_setpoints`` with ``ems_fallback=True``), whose program
``SetSETFeedback_<zone>`` gives them, as a hook, right before ``ApplyHookSetpoints_<zone>``: those zones need no hook
(``zones_needing_a_hook`` of :mod:`accim.sim.ems.set_feedback`, with which :func:`accim.run.run_ep` and the backend of
the API leave them out of their error and their warning).

In mixed mode (the models with the program SetVST, script types 'vrf_mm' and 'ex_mm'; decision of the author of
2026-11-24, ``notes/decisions.md``), the windows follow the setpoints of the hook too. SetVST, which runs after these
programs, already takes them for the minimum outdoor temperature (``roundedAHST - MinOToffset``) and, with the
ventilation controls 1 and 3, for the ventilation setpoint (``roundedAHST + VSToffset``), and the programs of the
windows compare the operative temperature with ``roundedACST``. With the ventilation controls 0, 2 and 4, SetVST sets
the ventilation setpoint to the comfort temperature of the comfort standard of the zone, which is not that of the hook:
in the timesteps in which the hook has given its setpoints, ``ApplyHookSetpoints_<zone>`` sets the global variable
``HookVST_<zone>`` to 1 (0 otherwise), and the program ``ApplyHookVST_<zone>``, which ``RunACCIS_<zone>`` runs right
after SetVST, sets the ventilation setpoint to the midpoint of the setpoints of the zone,
``(roundedACST + roundedAHST)/2 + VSToffset``, as SetVST does with the static setpoints of comfort standard 0 and out
of the applicability limits. The programs of the models with full air-conditioning do not change.

The hooks also report the relative humidity that their sensor read at the beginning of each timestep (since accim
1.2.0): the EMS global variable ``HookRH_<zone>`` (%), an output of the models prepared for a hook, which is 0 in the
timesteps in which the hook did not have the values of the sensors of the zone, and in the simulations without the
hook. The output *Zone Air Relative Humidity* of EnergyPlus cannot tell it: it is the mean of the system timesteps of
each timestep, while the sensor reads the value of the last one of the previous timestep, which differs when
EnergyPlus shortens them. With it, check 4 of :func:`accim.utils.verification.verify_accim_simulation` calculates the
setpoints of the hook that the model keeps again (:mod:`accim.sim.ems.hook_arguments`), and tells the simulations in
which no hook ran.
"""

import os
import re
from typing import List, Sequence, Tuple, Union

from accim.sim.ems.setpoint_lines import ROUNDING

__all__ = [
    'FLAG_PREFIX',
    'HEATING_PREFIX',
    'COOLING_PREFIX',
    'HUMIDITY_PREFIX',
    'INIT_PROGRAM',
    'MISSING_HOOK_CODE',
    'MISSING_HOOK_MESSAGE',
    'MISSING_HOOK_PROGRAM',
    'MISSING_HOOK_VARIABLE',
    'MissingHookWarning',
    'PROGRAM_PREFIX',
    'VENTILATION_FLAG_PREFIX',
    'VENTILATION_PROGRAM_PREFIX',
    'hook_zones',
    'hook_zones_of_file',
    'init_program_lines',
    'missing_hook_message',
    'missing_hook_program_lines',
    'program_lines',
    'set_hook_setpoints_code',
    'set_missing_hook_code',
    'ventilation_program_lines',
    'zone_variables',
    'zones_of_programs_of_file',
]

#: The program of each zone that gives the setpoints of the hook to the ACCIS is this prefix and the name of the zone
PROGRAM_PREFIX = 'ApplyHookSetpoints_'
#: The program that sets the variables of the hooks to 0 at the beginning of each environment
INIT_PROGRAM = 'InitHookSetpoints'
#: The EMS global variable of each zone that is 1 when the hook has given the setpoints of the timestep
FLAG_PREFIX = 'HookSetpoints_'
#: The EMS global variables of each zone with the heating and cooling setpoints of the hook (without the tolerance)
HEATING_PREFIX = 'HookAHST_'
COOLING_PREFIX = 'HookACST_'
#: The EMS global variable of each zone with the relative humidity (%) that the sensor of the hook read at the
#: beginning of the timestep (0 in the timesteps in which the hook did not have the values of the sensors of the zone,
#: and without the hook): an output of the models prepared for a hook since accim 1.2.0 (see the module)
HUMIDITY_PREFIX = 'HookRH_'
#: In mixed mode, the program of each zone that sets its ventilation setpoint with the setpoints of the hook is this
#: prefix and the name of the zone
VENTILATION_PROGRAM_PREFIX = 'ApplyHookVST_'
#: In mixed mode, the EMS global variable of each zone that is 1 in the timesteps in which the hook has given its
#: setpoints (HookSetpoints_<zone> is set back to 0 before SetVST runs)
VENTILATION_FLAG_PREFIX = 'HookVST_'
#: The program of mixed mode that sets the ventilation setpoint, after which ApplyHookVST_<zone> runs
_VENTILATION_SETPOINT_PROGRAM = 'SetVST'
_RUN_PREFIX = 'run '


#: The program that writes a severe error in the .err file of EnergyPlus when no hook runs before the EMS programs (see
#: :func:`set_missing_hook_code`), its EMS global variable (not 0 once it has written it in the environment), and the
#: error code of the message, the only text of it that the EMS can choose
MISSING_HOOK_PROGRAM = 'WarnMissingHook'
MISSING_HOOK_VARIABLE = 'HookMissing'
MISSING_HOOK_CODE = 404
#: What those models say of their hook to who reads them, in an object Output:PreprocessorMessage of accim, whose lines
#: EnergyPlus writes at the beginning of the .err file of each simulation, with the hook and without it. They were
#: comments of the program until 2026-12-31: the compressed format of eppy writes the model in one line, in which a '!'
#: comments out the rest of it, and the models read from a file lose them
MISSING_HOOK_MESSAGE = (
    'The setpoints of this model are those of a hook of the Python API of EnergyPlus:',
    "it has to be simulated with accim: accim.run.run_ep(backend='api').",
    'Without the hook its setpoints are those of the comfort standard of the zones',
    f'and the .err file has a severe error of the EMS with the code {MISSING_HOOK_CODE}.',
)
_MESSAGE_OBJECT = 'Output:PreprocessorMessage'
_MESSAGE_OF_ACCIM = 'accim'


def zone_variables(zone: str) -> Tuple[str, str, str]:
    """The EMS global variables of the hook of a zone: (flag, heating setpoint, cooling setpoint)."""
    return f'{FLAG_PREFIX}{zone}', f'{HEATING_PREFIX}{zone}', f'{COOLING_PREFIX}{zone}'


def program_lines(zone: str, mixed_mode: bool = False) -> List[str]:
    """The lines of the program ApplyHookSetpoints_<zone>: the setpoints of the ACCIS are those of the hook, with the
    tolerance of the setpoints of the zone and rounded, if the hook has given them in this timestep. With
    ``mixed_mode``, it also tells ApplyHookVST_<zone> whether it has (``HookVST_<zone>``, 1 or 0)."""
    flag, heating, cooling = zone_variables(zone)
    lines = [f'if {flag} == 1', f'set AHST = {heating}+AHSTtol', f'set ACST = {cooling}+ACSTtol'] + list(ROUNDING)
    if mixed_mode:
        lines += [f'set {VENTILATION_FLAG_PREFIX}{zone} = 1', 'else', f'set {VENTILATION_FLAG_PREFIX}{zone} = 0']
    return lines + ['endif', f'set {flag} = 0']


def ventilation_program_lines(zone: str, automatic: bool = False) -> List[str]:
    """The lines of the program ApplyHookVST_<zone> of mixed mode: with the ventilation controls 0 and 2 (and 4, if the
    zone has it: ``automatic``, :mod:`accim.sim.ems.auto_opening`), the ventilation setpoint is the midpoint of the
    setpoints of the zone (those of the hook) plus its offset, if the hook has given them in this timestep (see the
    module)."""
    controls = '(VentCtrl == 0) || (VentCtrl == 2)' + (' || (VentCtrl == 4)' if automatic else '')
    return [f'if {VENTILATION_FLAG_PREFIX}{zone} == 1', f'if {controls}',
            'set VST = (roundedACST+roundedAHST)/2+VSToffset', 'endif', 'endif']


def init_program_lines(zones: Sequence[str], mixed_mode: bool = False) -> List[str]:
    """The lines of the program InitHookSetpoints, run at the beginning of each environment."""
    lines = [f'set {name} = 0' for zone in zones for name in zone_variables(zone)]
    if mixed_mode:
        lines += [f'set {VENTILATION_FLAG_PREFIX}{zone} = 0' for zone in zones]
    return lines


def missing_hook_program_lines(zone: str) -> List[str]:
    """The lines of the program WarnMissingHook: once in each environment, after its warm-up days, a severe error in the
    .err file if no hook has run before the EMS programs of the timestep (the hooks set the flag of the zone to 1, or to
    -1 if they give it no setpoints)."""
    flag = zone_variables(zone)[0]
    return [f'if ({flag} == 0) && ({MISSING_HOOK_VARIABLE} == 0) && (WarmupFlag == 0)',
            f'set {MISSING_HOOK_VARIABLE} = @SevereWarnEP {MISSING_HOOK_CODE}', 'endif']


def set_missing_hook_code(idf) -> None:
    """Make a model prepared for the setpoints of a hook say it when EnergyPlus simulates it without the hook (EnergyPlus
    alone, EP-Launch, DesignBuilder...), which gives results with the setpoints of the comfort standard of its zones and
    ends without errors otherwise (finding ROB-11 of the review of 2026-12-22): the program WarnMissingHook, which
    RunACCIS_<zone> of the first zone that needs a hook runs right before ApplyHookSetpoints_<zone>, writes a severe
    error in the .err file (EnergyPlus goes on: the test simulations of the parametric module, and the backend of the
    API, which warns, run these models without their hook on purpose). An object Output:PreprocessorMessage of the model
    says what the code of that error means (:data:`MISSING_HOOK_MESSAGE`). The models whose zones have all the fallback
    of the EMS (:mod:`accim.sim.ems.set_feedback`) need no hook: they have neither, or lose them."""
    from accim.sim.ems.programs import add_program, set_program_lines
    from accim.sim.ems.set_feedback import feedback_zones, zones_needing_a_hook
    from accim.sim.ems.setpoint_limits import _insert_run_line

    run_line = f'{_RUN_PREFIX}{MISSING_HOOK_PROGRAM}'
    init_line = f'set {MISSING_HOOK_VARIABLE} = 0'
    programs = idf.idfobjects['EnergyManagementSystem:Program']

    def without(program, line: str) -> List[str]:
        return [text for text in (str(value).strip() for value in program.fieldvalues[2:]) if text != line]

    # Written again from the start: the zones that need a hook may be others
    for program in list(programs):
        name = str(program.Name).upper()
        if name == MISSING_HOOK_PROGRAM.upper():
            idf.removeidfobject(program)
        elif name.startswith('RUNACCIS_') and run_line in [str(v).strip() for v in program.fieldvalues[2:]]:
            set_program_lines(program, without(program, run_line))
        elif name == INIT_PROGRAM.upper() and init_line in [str(v).strip() for v in program.fieldvalues[2:]]:
            set_program_lines(program, without(program, init_line))
    for variable in list(idf.idfobjects['EnergyManagementSystem:GlobalVariable']):
        if str(variable.Erl_Variable_1_Name).upper() == MISSING_HOOK_VARIABLE.upper():
            idf.removeidfobject(variable)
    for message in list(idf.idfobjects[_MESSAGE_OBJECT]):
        if str(message.Preprocessor_Name).strip().lower() == _MESSAGE_OF_ACCIM:
            idf.removeidfobject(message)
    zones = zones_needing_a_hook(hook_zones(idf), feedback_zones(idf))
    if not zones:
        return
    zone = zones[0]
    # An object of its own, which goes with the program
    idf.newidfobject('EnergyManagementSystem:GlobalVariable', Erl_Variable_1_Name=MISSING_HOOK_VARIABLE)
    add_program(idf, MISSING_HOOK_PROGRAM, missing_hook_program_lines(zone))
    idf.newidfobject(_MESSAGE_OBJECT, Preprocessor_Name=_MESSAGE_OF_ACCIM, Error_Severity='Information',
                     **{f'Message_Line_{n}': line for n, line in enumerate(MISSING_HOOK_MESSAGE, start=1)})
    _insert_run_line(idf, zone, run_line, 'run SetAST')
    init = idf.getobject('EnergyManagementSystem:Program', INIT_PROGRAM)
    set_program_lines(init, without(init, init_line) + [init_line])


def hook_zones(idf) -> List[str]:
    """The zones of a model whose setpoints a hook can set (those with the program ApplyHookSetpoints_<zone>)."""
    prefix = PROGRAM_PREFIX.upper()
    return [str(p.Name)[len(PROGRAM_PREFIX):] for p in idf.idfobjects['EnergyManagementSystem:Program']
            if str(p.Name).upper().startswith(prefix)]


class MissingHookWarning(UserWarning):
    """A model prepared for the setpoints of a hook is simulated with the backend of the Python API of EnergyPlus
    without a hook that runs before its EMS programs (finding A4 of the self-audit of 2026-11-11)."""


#: The comments of an IDF file
_COMMENT = re.compile(r'!.*')


def zones_of_programs_of_file(path: Union[str, os.PathLike], prefix: str) -> List[str]:
    """The zones of the EMS programs ``<prefix><zone>`` of the model of an IDF file, read from its text, without eppy,
    whatever its layout is (the compressed format of eppy has the whole model in one line); none if the file cannot be
    read."""
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as file:
            text = file.read()
    except OSError:
        return []
    # The name of the program follows the type of its object, which begins the file or follows the end of another one
    return re.findall(rf'(?:\A|;)\s*EnergyManagementSystem:Program\s*,\s*{re.escape(prefix)}([^,;\s]+)\s*,',
                      _COMMENT.sub('', text), re.IGNORECASE)


def hook_zones_of_file(path: Union[str, os.PathLike]) -> List[str]:
    """The zones of the model of an IDF file whose setpoints a hook can set (those with the program
    ApplyHookSetpoints_<zone>, as :func:`hook_zones`), read from the text of the file, without eppy, so whatever its
    EnergyPlus version is; none if the file cannot be read.

    :param path: The path of the IDF file.
    """
    return zones_of_programs_of_file(path, PROGRAM_PREFIX)


def missing_hook_message(models: Sequence[str], backend: str) -> str:
    """The message of the error of the EMS backend, or of the warning of the backend of the API, for the models
    prepared for the setpoints of a hook that are simulated without it (finding A4 of the self-audit of 2026-11-11,
    decided on 2026-11-12): without the hook, the model runs with the setpoints of the comfort standard of its zones,
    and the outputs of the hook (``SET_<zone>``, ``ATHB_PMV_<zone>``, ``HoursInCausalBand_<zone>``...) are 0.

    :param models: The names of the IDF files.
    :param backend: 'ems' (the models cannot be simulated) or 'api' (they are, without the setpoints of the hook).
    """
    names = ', '.join(str(model) for model in models)
    prepared = (f'prepared for the setpoints of a hook of the backend of the Python API of EnergyPlus (the programs '
                f'{PROGRAM_PREFIX}<zone> of accim.sim.comfort_hooks: apply_athb_setpoints, apply_pmv_hook_setpoints, '
                f'apply_set_setpoints or apply_sun2026_setpoints)')
    effect = ('the setpoints of the comfort standard of their zones (those of the names of the output IDFs) and the '
              'outputs of the hook at 0')
    # The models keep the arguments of their hooks (accim.sim.ems.hook_arguments), with which run_ep makes them
    how = ("run_ep(backend='api'), which runs each model with the hook of the arguments that it keeps; or, for the "
           "models that keep none (those prepared before accim kept them, which can be prepared again), with "
           "run_ep(backend='api', hooks=[hook]), with the hook that the function that prepared each model returned")
    # The models of the setpoints of the SET can have a fallback in their EMS, with which they need no hook
    fallback = ("Those of the setpoints of the SET can also be prepared with the fallback of the EMS, which gives the "
                "setpoints without the hook: apply_sun2026_setpoints(..., ems_fallback=True), or "
                "apply_set_setpoints(..., method='bisection', tr_mode='zone', ems_fallback=True), with the hook that "
                "reads the occupants from the People objects.")
    if backend == 'ems':
        return (f'These models are {prepared}, which the EMS backend cannot run: {names}. They would be simulated '
                f'with {effect}. Simulate them with {how}. {fallback}')
    return (f'These models are {prepared}, and no hook runs before their EMS programs: {names}. They are simulated '
            f'with {effect}. Simulate them with {how} (the arguments kept_hook and before_programs of run_simulation '
            f'and run_simulations). {fallback}')


def set_hook_setpoints_code(idf, zones: Sequence[str]) -> None:
    """Add to a model with the ACCIS (of accim 1.0.0 or later) the EMS objects with which a hook gives its setpoints to
    some zones (see the module): the global variables of each zone, its program ApplyHookSetpoints_<zone> and the line
    that runs it in RunACCIS_<zone> right after SetAST (before the program of the minimum and maximum of the setpoints,
    if the zone has it), and the program InitHookSetpoints with its program calling manager at the beginning of each
    environment. The objects that the model has already are kept (written again), so the hooks of the ATHB and of the
    SET share them. In mixed mode (a model with the program SetVST), also the global variable ``HookVST_<zone>`` and
    the program ApplyHookVST_<zone> of each zone, with the line that runs it in RunACCIS_<zone> right after SetVST
    (see the module).

    :param zones: The zones, by their names in the EMS objects (``Block1_Zone1``...).
    :raises ValueError: If the program RunACCIS_<zone> of a zone does not run SetAST.
    """
    from accim.sim.ems.auto_opening import zones_with_automatic_opening
    from accim.sim.ems.programs import add_program, set_program_lines
    from accim.sim.ems.setpoint_limits import _declared, _insert_run_line

    zones = list(zones)
    declared = _declared(idf)
    mixed_mode = idf.getobject('EnergyManagementSystem:Program', _VENTILATION_SETPOINT_PROGRAM) is not None
    automatic = zones_with_automatic_opening(idf)
    for zone in zones:
        names = list(zone_variables(zone)) + ([f'{VENTILATION_FLAG_PREFIX}{zone}'] if mixed_mode else [])
        new = [name for name in names if name.upper() not in declared]
        if new:
            idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                             **{f'Erl_Variable_{n}_Name': name for n, name in enumerate(new, start=1)})
        name = f'{PROGRAM_PREFIX}{zone}'
        existing = idf.getobject('EnergyManagementSystem:Program', name)
        if existing is None:
            add_program(idf, name, program_lines(zone, mixed_mode))
        else:
            set_program_lines(existing, program_lines(zone, mixed_mode))
        _insert_run_line(idf, zone, f'{_RUN_PREFIX}{name}', 'run SetAST')
        if mixed_mode:
            name = f'{VENTILATION_PROGRAM_PREFIX}{zone}'
            existing = idf.getobject('EnergyManagementSystem:Program', name)
            lines = ventilation_program_lines(zone, automatic=zone in automatic)
            if existing is None:
                add_program(idf, name, lines)
            else:
                set_program_lines(existing, lines)
            _insert_run_line(idf, zone, f'{_RUN_PREFIX}{name}', f'{_RUN_PREFIX}{_VENTILATION_SETPOINT_PROGRAM}')
    all_zones = hook_zones(idf)
    init = idf.getobject('EnergyManagementSystem:Program', INIT_PROGRAM)
    if init is None:
        add_program(idf, INIT_PROGRAM, init_program_lines(all_zones, mixed_mode))
    else:
        set_program_lines(init, init_program_lines(all_zones, mixed_mode))
    if idf.getobject('EnergyManagementSystem:ProgramCallingManager', INIT_PROGRAM) is None:
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=INIT_PROGRAM,
                         EnergyPlus_Model_Calling_Point='BeginNewEnvironment', Program_Name_1=INIT_PROGRAM)
    set_missing_hook_code(idf)
