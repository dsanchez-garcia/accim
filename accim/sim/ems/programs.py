# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""EMS programs of ACCIS and their program calling managers.

Each occupied zone has a program SetInputData_<zone> with its arguments (see :mod:`accim.sim.ems.inputs`) and a
program RunACCIS_<zone>, which runs in each timestep: SetInputData_<zone>; SetAppLimits, ApplyCAT and SetComfTemp
(the applicability limits, the offsets of the category and the comfort temperature); SetAST (which runs
SetAST_Master and the subprograms of the comfort standard) and SetASTnoTol; CountHours_<zone> and
CountHoursNoApp_<zone> (the hour counters, with the setpoints of the timestep); in mixed mode, SetVST;
ApplyAST_<zone>; and, in mixed mode, the programs of the windows of the zone (and then ApplyHVACoff_<zone>, in the
zones with ``hvac_off_with_windows_open``, :mod:`accim.sim.ems.hvac_off`, and ApplyWindowRule_<zone>, in those with
``mixed_mode_control='rule'``, :mod:`accim.sim.ems.mixed_mode_control`; before them, SetAutoOpening_<zone> and
ApplyAutoOpening_<zone> in the zones with ventilation control 4, :mod:`accim.sim.ems.auto_opening`). This is the order
in which the programs of accim 0.x ran for all the zones at once, except that CountHours ran before SetAST, with the
setpoints of the previous timestep.

The programs that do not belong to a zone (SetAppLimits, ApplyCAT, SetComfTemp, SetAST, SetASTnoTol and SetVST) use
the variables of the zone that is running (ComfStand, ACST...). Some of these variables keep their value from one
timestep to the next, so RunACCIS_<zone> restores those of the zone before running these programs and stores them
after (``ACST_<zone>``...), together with the setpoints of the zone (``roundedACST_<zone>``...), which are its
outputs. A model whose zones have the same arguments gives the same setpoints as with the programs of accim 0.x.

The programs SetComfTemp, SetAppLimits, ApplyCAT, CountHours_<zone> and SetAST_Master, and the subprograms of
SetAST, have the code of every comfort standard, so that the comfort standard of a zone can be changed in its program
SetInputData_<zone> (as the parametric module does). The output IDFs of :class:`accim.sim.accis.AddAccis` only have
the code of the comfort standards of their zones (:func:`set_comfort_standard_code`); the functions that set the
comfort standard add its code if the model does not have it (:func:`add_comfort_standard_code`).

The lines of the programs are indented inside the blocks IF and WHILE (:func:`indent_lines`).
"""

import functools
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from accim.sim.ems import program_lines as pl
from accim.sim.ems.inputs import INPUT_PROGRAM_PREFIX, RUN_PROGRAM_PREFIX, input_lines
from accim.sim.ems.setast import (CUSTOM_COMFORT_STANDARD, HOOK_COMFORT_MODES, master_program_lines,
                                  subprogram_comfort_standard, subprogram_comfort_standards, subprograms)
from accim.sim.model import AccimModel

__all__ = [
    'INDENTATION',
    'ZONE_RESULT_VARIABLES',
    'ZONE_STATE_VARIABLES',
    'accis_programs',
    'add_comfort_standard_code',
    'add_program',
    'add_program_calling_managers',
    'add_programs',
    'changes_of_the_code',
    'code_comfort_standards',
    'indent_lines',
    'indent_programs',
    'programs_without_cooling',
    'set_comfort_standard_code',
    'set_program_lines',
    'standards_with_other_setpoints',
    'standards_with_other_ventilation_setpoint',
    'standards_without_setpoints',
    'windows_by_zone',
    'zone_variables',
]

#: Variables of the programs that do not belong to a zone that keep their value from one timestep to the next: the
#: static setpoints of some comfort standards keep their value at the end of the day, SetComfTemp does not set the
#: comfort temperature of some comfort standards, and SetAST_Master does not set the cooling season if it starts and
#: ends on the same day. Their values at the beginning of each environment: the setpoints are Null, so that a comfort
#: standard without setpoints for the comfort mode of the zone stops EnergyPlus (as when they were not set), instead
#: of using those of another zone; Null is reported as 0, as the variables that are not set.
ZONE_STATE_VARIABLES = {'ACST': 'Null', 'AHST': 'Null', 'ComfTemp': 'Null', 'CoolingSeason': '0'}
#: The other variables that each zone keeps, for its outputs (VST and MinOutTemp, in mixed mode only).
ZONE_RESULT_VARIABLES = ('ACSTnoTol', 'AHSTnoTol', 'roundedACST', 'roundedAHST', 'VST', 'MinOutTemp')
#: The number of ZONE_RESULT_VARIABLES of the models with full air-conditioning.
_AIR_CONDITIONED_RESULTS = 4
#: The programs of ACCIS with a calling manager at BeginTimestepBeforePredictor, in their order (as prefixes); the
#: other programs are run by RunACCIS_<zone>. The first one is that of accim.sim.ems.design_day_mean, which the others
#: need.
_CALLED_PREFIXES = ('SetDesignDayMean', 'SetGeoVar', RUN_PROGRAM_PREFIX)
#: Programs that initialise variables once, at the beginning of each environment.
_NEW_ENVIRONMENT_PROGRAMS = ('InitASTvariables',)
_WINDOW_PROGRAM_PREFIXES = ('SetMyVOF_', 'SetWindowOperation_')
#: The spaces before a line of an EMS program for each block IF or WHILE that contains it.
INDENTATION = '    '
_OPENING_KEYWORDS = ('IF', 'ELSEIF', 'ELSE', 'WHILE')
_CLOSING_KEYWORDS = ('ELSEIF', 'ELSE', 'ENDIF', 'ENDWHILE')
#: The programs whose lines are a chain ``if ComfStand == ... endif`` (and CountHours_<zone>, of each zone), with the
#: branches of the registered comfort standards (accim.sim.standards)
_COMFORT_STANDARD_PROGRAMS = {'SetComfTemp': pl.set_comf_temp_lines, 'SetAppLimits': pl.set_app_limits_lines,
                              'ApplyCAT': pl.apply_cat_lines}
_COUNT_HOURS_PREFIX = 'CountHours_'


def indent_lines(lines: Iterable[str]) -> List[str]:
    """The lines of an EMS program, indented inside the blocks IF ... ELSEIF ... ELSE ... ENDIF and
    WHILE ... ENDWHILE.

    EnergyPlus ignores the spaces at the beginning of each line: they only show where each block begins and ends.
    """
    indented = []
    level = 0
    for line in lines:
        line = str(line).strip()
        keyword = line.split(' ', 1)[0].upper()
        if keyword in _CLOSING_KEYWORDS:
            level = max(level - 1, 0)
        indented.append(INDENTATION * level + line)
        if keyword in _OPENING_KEYWORDS:
            level += 1
    return indented


def add_program(idf, name: str, lines: Iterable[str]):
    """Add an EMS program with its lines (the fields Program_Line_1, Program_Line_2... of eppy), indented."""
    fields = {f'Program_Line_{number}': line for number, line in enumerate(indent_lines(lines), start=1)}
    return idf.newidfobject('EnergyManagementSystem:Program', Name=name, **fields)


def set_program_lines(program, lines: Iterable[str]) -> None:
    """Replace the lines of an EMS program, which are the values of its fields after its name, indented."""
    del program.fieldvalues[2:]
    for number, line in enumerate(indent_lines(lines), start=1):
        program[f'Program_Line_{number}'] = line


def get_program_lines(program) -> List[str]:
    """The lines of an EMS program, without their indentation."""
    return [str(line).strip() for line in program.fieldvalues[2:]]


def indent_programs(idf) -> None:
    """Indent the lines of all the EMS programs and subroutines of a model.

    eppy removes the spaces at the beginning of the fields when it reads an IDF, so the programs of a model read from
    a file have no indentation.
    """
    for object_type in ('EnergyManagementSystem:Program', 'EnergyManagementSystem:Subroutine'):
        for program in idf.idfobjects[object_type]:
            program.fieldvalues[2:] = indent_lines(program.fieldvalues[2:])


def set_comfort_standard_code(idf, comfort_standards: Optional[Iterable[int]] = None, epw=None) -> None:
    """Write in the EMS programs of ACCIS of a model the code of some comfort standards only (of all of them with
    None).

    These are the programs that depend on the comfort standard: SetComfTemp, SetAppLimits, ApplyCAT and
    CountHours_<zone> keep their branches of these comfort standards (see
    :func:`accim.sim.ems.program_lines.for_comfort_standards`), SetAST_Master runs their subprograms, and the model has
    the subprograms SetAST_CS<n>_<chunk> of these comfort standards only (at the end of its programs). A program that
    has nothing to do for these comfort standards only returns (SetComfTemp and ApplyCAT with ESP CTE and INT ISO7730,
    which use neither the comfort temperature nor the offsets of the categories). With these comfort standards, the
    programs do the same as with the code of all of them; with another one, they do not set its setpoints, and
    EnergyPlus stops.

    The model has the EMS code of the outdoor metric of the custom model (comfort standard 99) only if it has the code
    of the custom model and a zone has an outdoor metric other than 'pmot' (``CustAST_metric``), or a zone has a comfort
    standard whose outdoor metric the EMS calculates (:data:`accim.sim.ems.standard_lines.BUILT_IN_METRICS`), or the
    code of JPN Rijal or JPN Aqilah 2025, a zone of them and the values of the weather file of the simulation (``epw``,
    or those of the programs of the model: :func:`accim.sim.ems.outdoor_metric.outdoor_metric_needed`); then the
    programs of the custom model use its outdoor metric instead of PMOT, and those of JPN Rijal and JPN Aqilah 2025,
    with the values of a weather file, the running mean of EN 16798-1 with α = 0.8 instead of RMOT (see
    :func:`accim.sim.ems.outdoor_metric.set_outdoor_metric_code`). Otherwise, the model has neither that code nor the
    inputs of the outdoor metric, as before accim 1.2.0. The models with the code of JPN Aqilah 2025 declare the EMS
    global variables of its static setpoints, StaticAHST and StaticACST (:mod:`accim.sim.ems.static_setpoints`).

    :param epw: The weather file with which the outdoor metric of the custom model (and those of the comfort standards
        that have one) begins (see :func:`accim.sim.ems.outdoor_metric.set_outdoor_metric_code`); None to begin with the
        running mean of ASHRAE 55 of EnergyPlus, or to keep the programs of the outdoor metric of the model.
    """
    from accim.sim.ems.inputs import input_programs
    from accim.sim.ems.outdoor_metric import (begins_with_weather_file, outdoor_metric_needed, set_outdoor_metric_code,
                                              set_weather_file_lines)
    from accim.sim.ems.static_setpoints import set_static_setpoint_variables

    if comfort_standards is not None:
        # The models can have them as numbers with decimals (set ComfStand = 1.0)
        comfort_standards = {int(n) for n in comfort_standards}
    programs = idf.idfobjects['EnergyManagementSystem:Program']
    master = idf.getobject('EnergyManagementSystem:Program', 'SetAST_Master')
    removed = []
    if master is not None:
        # The subprograms are written again below. They go before the outdoor metric, whose functions tell by them the
        # models with the code of an earlier version (accim.sim.ems.outdoor_metric.standards_of_earlier_versions)
        for program in [p for p in programs if p.Name.upper().startswith('SETAST_CS')]:
            removed.append((program.Name, get_program_lines(program)))
            idf.removeidfobject(program)
    # The objects of the outdoor metric first, so that the subprograms are the last programs of the model whatever
    # the output IDF is
    outdoor_metric = False
    if input_programs(idf):
        try:
            outdoor_metric = outdoor_metric_needed(idf, comfort_standards, epw)
            set_outdoor_metric_code(idf, outdoor_metric, epw)
        except Exception:
            # A weather file that cannot be used, a model without RunPeriod...: the model keeps its setpoints
            for name, lines in removed:
                add_program(idf, name, lines)
            raise
    # The chains as accim writes them (JPN Rijal and JPN Aqilah 2025 with RMOT), until the end
    set_weather_file_lines(idf, False)

    def lines_for(lines) -> List[str]:
        if comfort_standards is None:
            return list(lines)
        return pl.for_comfort_standards(lines, comfort_standards) or ['return']

    for name, lines_of in _COMFORT_STANDARD_PROGRAMS.items():
        program = idf.getobject('EnergyManagementSystem:Program', name)
        if program is not None:
            lines = lines_of(outdoor_metric) if name == 'SetComfTemp' else lines_of()
            set_program_lines(program, lines_for(lines))
    count_hours = pl.count_hours_lines(outdoor_metric)
    for program in programs:
        if program.Name.upper().startswith(_COUNT_HOURS_PREFIX.upper()):
            zone = program.Name[len(_COUNT_HOURS_PREFIX):]
            set_program_lines(program, lines_for(pl.format_lines(count_hours, zone=zone)))
    _set_vst_registered_branches(idf, outdoor_metric, comfort_standards)
    if master is not None:
        set_program_lines(master, master_program_lines(comfort_standards))
        for name, lines in subprograms(comfort_standards, outdoor_metric).items():
            add_program(idf, name, lines)
    # The static setpoints of JPN Aqilah 2025, and those of INT Sun2026 SET, are inputs of their zones
    # (accim.sim.ems.static_setpoints)
    set_static_setpoint_variables(idf)
    # With the values of a weather file, the code of JPN Rijal and JPN Aqilah 2025 reads its outdoor metric (finding
    # B4-1 of 1.2.0)
    set_weather_file_lines(idf, outdoor_metric and begins_with_weather_file(idf))


def _set_vst_registered_branches(idf, outdoor_metric: bool, comfort_standards: Optional[Set[int]]) -> None:
    """Write the program SetVST of a model in mixed mode with the branches of the registered comfort standards
    (:mod:`accim.sim.standards`) of the model only (of all of them with None), if its lines are those of accim (of this
    version, or of an earlier one, :func:`_earlier_vst_lines`: its ventilation setpoint goes with the code of the
    comfort standards)."""
    program = idf.getobject('EnergyManagementSystem:Program', 'SetVST')
    if program is None:
        return
    lines = [str(value).strip() for value in program.fieldvalues[2:]]
    # The condition of the automatic opening of the windows stays, if a zone has it (accim.sim.ems.auto_opening)
    automatic = pl.VST_AT_THE_CENTRE_AUTOMATIC in lines
    present = pl.registered_standards_in(lines)
    if pl.with_automatic_opening(lines, False) not in [list(pl.set_vst_lines(metric, present))
                                                       for metric in (False, True)] + _earlier_vst_lines(present):
        return
    target = pl.with_automatic_opening(pl.set_vst_lines(outdoor_metric, comfort_standards), automatic)
    if target != lines:
        set_program_lines(program, target)


def _earlier_vst_lines(comfort_standards: Set[int]) -> List[List[str]]:
    """SetVST as earlier versions of accim write it: 1.0 and 1.1, and the development of 1.2.0 until 2026-12-29 and
    until 2026-12-31 (without and with the outdoor metric of the custom model, and with the branches of some
    registered comfort standards)."""
    return [lines for metric in (False, True) for lines in pl.vst_lines_of_earlier_versions(metric, comfort_standards)]


def add_comfort_standard_code(idf, comfort_standards: Iterable[int], epw=None) -> None:
    """Add to the EMS programs of ACCIS of a model the code of some comfort standards, if it does not have it (the
    output IDFs of :class:`accim.sim.accis.AddAccis` only have that of the comfort standards of their zones), and keep
    that of the others (see :func:`set_comfort_standard_code`, which takes ``epw``). A comfort standard whose code does
    not set the setpoints of a zone with it (:func:`standards_without_setpoints`) is one without code."""
    with_code = subprogram_comfort_standards(idf)
    wanted = {int(n) for n in comfort_standards}
    if not wanted <= with_code - standards_without_setpoints(idf):
        set_comfort_standard_code(idf, with_code | wanted, epw)


def standards_without_setpoints(idf, inputs: Optional[Iterable[Mapping[str, Any]]] = None) -> Set[int]:
    """The comfort standards of the zones of a model whose EMS code, in the model, does not set the setpoints of the
    category and the comfort mode of a zone, with which EnergyPlus stops, and that of this version does. So it is in the
    models of accim 1.0 and 1.1 with those that accim 1.2.0 added: the comfort mode 0 of IND Dhaka (11), and the
    category 85 of IND IMAC C (7 and 8) in comfort mode 2.

    :param inputs: The inputs of the zones (``ComfStand``, ``CAT``, ``ComfMod``...; those of the programs
        SetInputData_<zone> by default).
    """
    from accim.sim.ems.inputs import input_programs, read_inputs

    if inputs is None:
        inputs = [read_inputs(program) for program in input_programs(idf).values()]
    code: Dict[int, List[Tuple[str, Tuple[str, ...]]]] = {}
    for program in idf.idfobjects['EnergyManagementSystem:Program']:
        number = subprogram_comfort_standard(program.Name)
        if number is not None:
            code.setdefault(number, []).append((program.Name, tuple(get_program_lines(program))))
    found = set()
    for own in inputs:
        number = int(own['ComfStand'])
        numbers_of_zone = tuple((name, own[name]) for name in ('ComfStand', 'CAT', 'ComfMod')
                                if isinstance(own.get(name), (int, float)))
        if (number in code and not _set_setpoints(tuple(code[number]), numbers_of_zone)
                and _set_setpoints(tuple((name, tuple(lines)) for name, lines in subprograms({number}).items()),
                                   numbers_of_zone)):
            found.add(number)
    return found


@functools.lru_cache(maxsize=None)
def _set_setpoints(code: Tuple[Tuple[str, Tuple[str, ...]], ...], inputs: Tuple[Tuple[str, float], ...]) -> bool:
    """True if the subprograms of a comfort standard (their names and lines) set the setpoints with the category and the
    comfort mode of a zone: they run with the Erl interpreter of accim, with the mean outdoor temperature below, within
    and above the limits, in and out of the cooling season, and with any value of the other variables."""
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs

    programs = {name: list(lines) for name, lines in code}
    setpoints = ('ACST', 'AHST')
    names = {name.upper() for name in set().union(*variables_in_programs(programs).values())}.union(setpoints)
    erl = ErlProgramSet(programs, global_variables=names)
    erl.strict = False
    for outdoor in (-100, 15, 100):
        for cooling_season in (0, 1):
            for name in names:
                erl.set(name, 15)
            for name in {'RMOT', 'PMOT', pl.OUTDOOR_METRIC_VARIABLE.upper()} & names:
                erl.set(name, outdoor)
            for name, value in (*inputs, ('CoolingSeason', cooling_season), *((name, None) for name in setpoints)):
                erl.set(name, value)
            for name in programs:
                erl.run(name)
            if any(erl.get(name) is None for name in setpoints):
                return False
    return True


def standards_with_other_setpoints(idf, comfort_modes: Mapping[int, Iterable[float]]) -> Set[int]:
    """The comfort standards whose EMS code in a model is not that of this version of accim, among the built-in ones of
    ``comfort_modes``, which has the comfort modes that matter of each one: the lines of the setpoints of those comfort
    modes, its applicability limits or the offsets of its categories are others. So it is in the models of accim 1.0
    and 1.1, whose code :func:`accim.sim.accis.modify_accis` keeps until :func:`add_comfort_standard_code` writes it
    again.

    The custom model, the comfort standards of a hook and those defined by their data are never among them: their lines
    depend on other arguments of the model.
    """
    from accim.sim.ems.standard_lines import WEATHER_FILE_METRICS

    def code(programs: Mapping[str, List[str]], number: int, comfort_mode: float) -> List[str]:
        lines = []
        for name in ('SetAppLimits', 'ApplyCAT'):
            chain = programs.get(name.upper(), ['return'])
            lines += [] if chain == ['return'] else pl.for_comfort_standards(chain, {number})
        for name, subprogram in programs.items():
            if subprogram_comfort_standard(name) == number:
                lines += pl.for_comfort_mode(subprogram, comfort_mode)
        if number in WEATHER_FILE_METRICS:
            # They read RMOT, or the same mean calculated by the EMS, with the weather file
            lines = [line.replace(pl.OUTDOOR_METRIC_VARIABLE, 'RMOT') for line in lines]
        return lines

    of_model = {program.Name.upper(): get_program_lines(program)
                for program in idf.idfobjects['EnergyManagementSystem:Program']}
    found = set()
    for number in sorted(int(number) for number in comfort_modes):
        if number >= CUSTOM_COMFORT_STANDARD or number in HOOK_COMFORT_MODES:
            continue
        of_this_version = {'SETAPPLIMITS': list(pl.set_app_limits_lines()), 'APPLYCAT': list(pl.apply_cat_lines()),
                           **subprograms({number})}
        for comfort_mode in comfort_modes[number]:
            try:
                same = code(of_model, number, comfort_mode) == code(of_this_version, number, comfort_mode)
            except ValueError:
                same = False  # Programs that the user has changed
            if not same:
                found.add(number)
    return found


def standards_with_other_ventilation_setpoint(idf, comfort_modes: Mapping[int, Iterable[float]]) -> Set[int]:
    """The comfort standards of ``comfort_modes`` (the comfort modes that matter of each one) whose ventilation setpoint
    of mixed mode, in a model with the program SetVST of an earlier version (:func:`_earlier_vst_lines`), is not that of
    this one with the ventilation controls that take the comfort temperature or the middle of the setpoints (0, 2, 4):
    the static setpoints (comfort mode 0) and CHN GBT50785 and CYM (4 to 6) have the middle of both, the comfort mode 1
    of INT EN16798 and INT ASHRAE55 has 22.5 °C from 7 to 15 h out of their limits, and other comfort standards compare
    another outdoor temperature with their limits. SetVST is written again with the code of the comfort standards
    (:func:`set_comfort_standard_code`). The custom model and those of the registry are never among them, nor ESP CTE
    (0), of which only the last timestep of each day changes, and only next to a zone with another ventilation setpoint
    (:data:`accim.sim.ems.program_lines.VST_LAST_HOUR_OF_EARLIER_VERSIONS`)."""
    program = idf.getobject('EnergyManagementSystem:Program', 'SetVST')
    if program is None:
        return set()
    lines = pl.with_automatic_opening(get_program_lines(program), False)
    if lines not in _earlier_vst_lines(pl.registered_standards_in(lines)):
        return set()
    lines = ['else' if line == pl.VST_LAST_HOUR_OF_EARLIER_VERSIONS else line for line in lines]
    found = set()
    for number in {int(number) for number in comfort_modes if int(number) < CUSTOM_COMFORT_STANDARD}:
        of_this_version = pl.set_vst_lines(True, {number})
        if any(pl.ventilation_setpoint_lines(lines, number, mode)
               != pl.ventilation_setpoint_lines(of_this_version, number, mode) for mode in comfort_modes[number]):
            found.add(number)
    return found


def changes_of_the_code(idf, comfort_modes: Mapping[int, Iterable[float]],
                        ventilated: Mapping[int, Iterable[float]]) -> str:
    """What changes in the setpoints of the zones of a model of an earlier version of accim when the code of its comfort
    standards is written again with this one, for the warnings ('' if nothing).

    :param comfort_modes: The comfort modes that matter of each comfort standard.
    :param ventilated: Those of the zones in mixed mode with the ventilation controls 0, 2 and 4.
    """
    from accim.sim.standards import COMFORT_STANDARDS

    def names(numbers: Iterable[int]) -> str:
        return ', '.join(f'{COMFORT_STANDARDS[number].label} ({number})' for number in sorted(numbers))

    text = ''
    setpoints = standards_with_other_setpoints(idf, comfort_modes)
    if setpoints:
        text += (f' That of {names(setpoints)} is not the same (its mean outdoor temperature, its applicability limits '
                 f'or its static setpoints: section 9.5 of the migration guide), so the setpoints of the other zones '
                 f'with it can change.')
    ventilation = standards_with_other_ventilation_setpoint(idf, ventilated)
    if ventilation:
        text += (f' The ventilation setpoint of the zones of {names(ventilation)} is not the same either: with the '
                 f'static setpoints, it is now the middle of both, and no longer the comfort temperature; with the '
                 f'comfort mode 1 out of the limits, 22.5 °C from 7 to 15 h (or another mean outdoor temperature '
                 f'decides it), so their windows can open at other hours.')
    return text


def code_comfort_standards(idf) -> Optional[Set[int]]:
    """The comfort standards whose EMS code a model has (see :func:`set_comfort_standard_code`): None for the models
    with the code of all of them as :func:`accim.sim.accis.add_accis_to_idf` writes it (whose SetComfTemp is the
    whole chain of comfort standards), or those of the subprograms SetAST_CS<n>_<chunk> of the model."""
    program = idf.getobject('EnergyManagementSystem:Program', 'SetComfTemp')
    if program is not None:
        lines = [str(value).strip() for value in program.fieldvalues[2:]]
        if lines in (list(pl.SET_COMF_TEMP), list(pl.SET_COMF_TEMP_OUTDOOR_METRIC), list(pl.set_comf_temp_lines()),
                     list(pl.set_comf_temp_lines(True))):
            return None
    return subprogram_comfort_standards(idf)


def zone_variables(mixed_mode: bool) -> Tuple[str, ...]:
    """The variables that each zone keeps as ``<variable>_<zone>`` (global variables of the EMS)."""
    results = ZONE_RESULT_VARIABLES if mixed_mode else ZONE_RESULT_VARIABLES[:_AIR_CONDITIONED_RESULTS]
    return tuple(ZONE_STATE_VARIABLES) + results


def windows_by_zone(model: AccimModel) -> Dict[Optional[str], List[str]]:
    """The windows and doors that open in each zone (mixed mode), by the name of the zone in the EMS objects.

    The windows whose zone is not an occupied zone (which accim does not find) are under the key None: their
    programs keep their own calling managers.
    """
    ems_names = {zone.upper(): name for zone, name in zip(model.ems_zones, model.ems_names)}
    windows: Dict[Optional[str], List[str]] = {}
    for window, zone in zip(model.windows, model.window_zones):
        windows.setdefault(ems_names.get(zone.upper()), []).append(window)
    return windows


def zone_windows(idf, zone: str) -> List[str]:
    """The windows that accim opens in a zone of a model with the ACCIS (by their names, and that of the zone, in the
    EMS objects): those whose programs SetWindowOperation_<window> its program RunACCIS_<zone> runs."""
    run_program = idf.getobject('EnergyManagementSystem:Program', f'{RUN_PROGRAM_PREFIX}{zone}')
    if run_program is None:
        return []
    start = f'run {_WINDOW_PROGRAM_PREFIXES[-1]}'.lower()
    return [line[len(start):] for line in get_program_lines(run_program) if line.lower().startswith(start)]


def programs_without_cooling(idf, zone: str) -> bool:
    """True if the programs of mixed mode of a zone (by its name in the EMS objects) are those of the zones that their
    existing HVAC systems cannot cool (:func:`accim.sim.hvac.existing.zones_without_cooling`): ApplyAST_<zone> only
    asks whether they heat (:data:`accim.sim.ems.program_lines.HEATING_OFF_FROM_LOAD`).

    It is where the rest of the ACCIS looks: the programs of ``mixed_mode_control`` and of the automatic opening, which
    can be written later, and check 2 of :func:`accim.utils.verification.verify_accim_simulation`. The models that
    accim made before it had these programs have those of the other zones, and stay as they are."""
    program = idf.getobject('EnergyManagementSystem:Program', f'ApplyAST_{zone}')
    start = pl.format_lines(pl.HEATING_OFF_FROM_LOAD, zone=zone)
    return program is not None and get_program_lines(program)[:len(start)] == start


def _existing_hvac_programs(model: AccimModel) -> Dict[str, Dict[str, List[List[str]]]]:
    """The programs ApplyAST_<zone> and SetWindowOperation_<window> of each zone (its name in capitals) of a model in
    mixed mode with its existing HVAC systems ('ex_mm'), by their names: the lines of each one, and those that it would
    have if the equipment of the zone, which can or cannot cool it
    (:func:`accim.sim.hvac.existing.zones_without_cooling`), were of the other kind."""
    from accim.sim.hvac.existing import zones_without_cooling

    programs: Dict[str, Dict[str, List[List[str]]]] = {}
    for zone, name in zip(model.ems_zones, model.ems_names):
        programs.setdefault(zone.upper(), {})[f'ApplyAST_{name}'] = [pl.format_lines(lines, zone=name) for lines in (
            pl.APPLY_AST_MIXED_MODE_EXISTING_HVAC, pl.APPLY_AST_MIXED_MODE_WITHOUT_COOLING)]
    for zone, name in zip(model.window_zones, model.windows):
        programs.setdefault(zone.upper(), {})[f'SetWindowOperation_{name}'] = [
            pl.format_lines(lines, window=name) for lines in (
                pl.SET_WINDOW_OPERATION_EXISTING_HVAC, pl.SET_WINDOW_OPERATION_WITHOUT_COOLING)]
    idf = getattr(model, 'idf', None)
    for zone in zones_without_cooling(idf, programs) if idf is not None else ():
        for kinds in programs[zone].values():
            kinds.reverse()
    return programs


def _run_program_lines(zone: str, windows: List[str], mixed_mode: bool) -> List[str]:
    """Lines of RunACCIS_<zone>, which runs the ACCIS of a zone."""
    lines = [f'run {INPUT_PROGRAM_PREFIX}{zone}']
    lines += [f'set {variable} = {variable}_{zone}' for variable in ZONE_STATE_VARIABLES]
    lines += ['run SetAppLimits', 'run ApplyCAT', 'run SetComfTemp', 'run SetAST', 'run SetASTnoTol',
              f'run CountHours_{zone}', f'run CountHoursNoApp_{zone}']
    if mixed_mode:
        lines.append('run SetVST')
    lines.append(f'run ApplyAST_{zone}')
    for window in windows:
        lines += [f'run {prefix}{window}' for prefix in _WINDOW_PROGRAM_PREFIXES]
    lines += [f'set {variable}_{zone} = {variable}' for variable in zone_variables(mixed_mode)]
    return lines


def _init_program_lines(zones: List[str]) -> List[str]:
    """Lines of InitASTvariables, which initialises the variables that each zone keeps, at each new environment, and
    tells that EnergyPlus has sized the zones (:mod:`accim.sim.ems.design_day_mean`)."""
    from accim.sim.ems.design_day_mean import INIT_LINE

    return [INIT_LINE] + [f'set {variable}_{zone} = {value}' for zone in zones
                          for variable, value in ZONE_STATE_VARIABLES.items()]


def accis_programs(model: AccimModel) -> List[Tuple[str, List[str]]]:
    """Name and lines of the EMS programs of ACCIS for a model, in the order accim adds them, with the code of all the
    comfort standards.

    The programs SetAST_Master and SetAST_CS<n>_<chunk> are subprograms, which SetAST runs. SetInputData_<zone> has
    the default arguments of :func:`accim.sim.accis.add_accis_to_idf`.
    """
    from accim.sim.ems import design_day_mean

    zones = model.ems_names
    mixed_mode = model.is_mixed_mode
    idf = getattr(model, 'idf', None)
    design_days = idf is None or design_day_mean.sized_with_the_design_days(idf)
    programs = [(design_day_mean.PROGRAM, design_day_mean.program_lines(design_days))]
    programs += [('SetComfTemp', list(pl.set_comf_temp_lines()))]
    programs += [(f'CountHours_{z}', pl.format_lines(pl.count_hours_lines(), zone=z)) for z in zones]
    programs += [('SetAppLimits', list(pl.set_app_limits_lines())), ('ApplyCAT', list(pl.apply_cat_lines()))]
    programs += [('SetAST_Master', master_program_lines())]
    programs += list(subprograms().items())
    programs += [('SetAST', list(pl.SET_AST)), ('SetASTnoTol', list(pl.SET_AST_NO_TOL)),
                 ('InitASTvariables', _init_program_lines(zones))]
    for z in zones:
        programs += [(f'CountHoursNoApp_{z}', pl.format_lines(pl.COUNT_HOURS_NO_APP, zone=z)),
                     (f'SetGeoVar{z}', pl.format_lines(pl.SET_GEO_VAR, zone=z))]
    programs += [(f'{INPUT_PROGRAM_PREFIX}{z}', input_lines(mixed_mode=mixed_mode)) for z in zones]
    windows: Dict[Optional[str], List[str]] = {}
    if mixed_mode:
        # The existing HVAC systems (ex_mm) are off when the thermostat of the zone asks for no load (for heating, if
        # they cannot cool it); the VRF systems of accim (vrf_mm), when their coils are off
        if getattr(model, 'script_type', None) == 'ex_mm':
            operation = {name: lines for own in _existing_hvac_programs(model).values()
                         for name, (lines, _) in own.items()}
        else:
            operation = {f'ApplyAST_{z}': pl.format_lines(pl.APPLY_AST_MIXED_MODE, zone=z) for z in zones}
            operation.update((f'SetWindowOperation_{w}', pl.format_lines(pl.SET_WINDOW_OPERATION, window=w))
                             for w in model.windows)
        programs += [('SetVST', list(pl.set_vst_lines()))]
        programs += [(f'ApplyAST_{z}', operation[f'ApplyAST_{z}']) for z in zones]
        for w in model.windows:
            programs += [(f'SetMyVOF_{w}', pl.format_lines(pl.SET_MY_VOF, window=w)),
                         (f'SetWindowOperation_{w}', operation[f'SetWindowOperation_{w}'])]
        windows = windows_by_zone(model)
    else:
        programs += [(f'ApplyAST_{z}', pl.format_lines(pl.APPLY_AST_AIR_CONDITIONED, zone=z)) for z in zones]
    programs += [(f'{RUN_PROGRAM_PREFIX}{z}', _run_program_lines(z, windows.get(z, []), mixed_mode)) for z in zones]
    return programs


def add_programs(model: AccimModel) -> None:
    """Add the EMS programs of ACCIS that the model does not have yet. Those that it has are not written again, but for
    what its existing HVAC systems changed (:func:`_follow_equipment`) and the line of InitASTvariables without which
    the program of the mean of the design day (:mod:`accim.sim.ems.design_day_mean`) would stop EnergyPlus: a model with
    the ACCIS of the development of accim 1.2.0 until 2026-12-29 does not have either."""
    from accim.sim.ems.design_day_mean import add_design_day_mean

    idf = model.idf
    # SetAST, its master program and subprograms are added together
    master_existed = idf.getobject('EnergyManagementSystem:Program', 'SetAST_Master') is not None
    if idf.getobject('EnergyManagementSystem:Program', 'InitASTvariables') is not None:
        add_design_day_mean(idf)
    for name, lines in accis_programs(model):
        is_setast = name in ('SetAST', 'SetAST_Master') or name.startswith('SetAST_CS')
        if (is_setast and master_existed) or idf.getobject('EnergyManagementSystem:Program', name) is not None:
            model.log(f'Not added - {name} Program')
            continue
        add_program(idf, name, lines)
        model.log(f'Added - {name} Program')
    if model.script_type == 'ex_mm':
        _follow_equipment(model)


def _follow_equipment(model: AccimModel) -> None:
    """Give the zones of a model that already had the ACCIS, in mixed mode with its existing HVAC systems, the programs
    of the equipment that they have now, if it was of the other kind when they were written
    (:func:`_existing_hvac_programs`): a zone with electric radiators is cooled since it has a backup ideal loads air
    system (``existing_hvac_ideal_loads_backup``), and its windows would stay open above its cooling setpoint. Also
    those of its options that have the same conditions. A zone keeps its programs if one of them is not of accim.
    """
    from accim.sim.ems.custom_regimes import custom_regimes_of, set_zone_custom_regimes, uses_hvac_conditions
    from accim.sim.ems.mixed_mode_control import has_control_code, set_mixed_mode_control_code

    idf = model.idf
    changed = False
    for own in _existing_hvac_programs(model).values():
        programs = {name: idf.getobject('EnergyManagementSystem:Program', name) for name in own}
        present = {name: get_program_lines(program) for name, program in programs.items()}
        if all(present[name] in kinds for name, kinds in own.items()):
            for name, (lines, _) in own.items():
                if present[name] != lines:
                    set_program_lines(programs[name], lines)
                    changed = True
                    model.log(f'Modified - {name} Program, for the equipment that its zone has now')
    if not changed:
        return
    if has_control_code(idf):
        set_mixed_mode_control_code(idf)
    for zone, regimes in custom_regimes_of(idf).items():
        if uses_hvac_conditions(regimes):
            set_zone_custom_regimes(idf, zone, regimes)


def _priority(name: str) -> int:
    for index, prefix in enumerate(_CALLED_PREFIXES):
        if name.startswith(prefix):
            return index
    return len(_CALLED_PREFIXES)


def _called_programs(model: AccimModel) -> set:
    """The names (in upper case) of the programs of ACCIS that have calling managers: SetDesignDayMean, SetGeoVar<zone>,
    RunACCIS_<zone>, InitASTvariables and the programs of the windows that are not in an occupied zone."""
    from accim.sim.ems.design_day_mean import PROGRAM

    names = {name for zone in model.ems_names for name in (f'SetGeoVar{zone}', f'{RUN_PROGRAM_PREFIX}{zone}')}
    names.add(PROGRAM)
    names.update(_NEW_ENVIRONMENT_PROGRAMS)
    if model.is_mixed_mode:
        names.update(f'{prefix}{window}' for window in windows_by_zone(model).get(None, [])
                     for prefix in _WINDOW_PROGRAM_PREFIXES)
    return {name.upper() for name in names}


def add_program_calling_managers(model: AccimModel) -> None:
    """Add a program calling manager for each program of ACCIS that is run by EnergyPlus and has none.

    EnergyPlus runs SetDesignDayMean, SetGeoVar<zone> and then RunACCIS_<zone> of each zone at the beginning of each
    timestep, and InitASTvariables at the beginning of each environment; RunACCIS_<zone> runs the other programs. The
    programs of the model are not changed: those that have calling managers keep them, whatever their names. The calling
    managers of the same calling point run in the order of the IDF.
    """
    idf = model.idf
    called_programs = _called_programs(model)
    programs = [p.Name for p in idf.idfobjects['EnergyManagementSystem:Program'] if p.Name.upper() in called_programs]
    managers = list(idf.idfobjects['EnergyManagementSystem:ProgramCallingManager'])
    manager_names = {m.Name.upper() for m in managers}
    called = {str(value).upper() for m in managers for value in m.fieldvalues[3:] if value}
    for name in sorted(programs, key=_priority):
        if name.upper() in manager_names or name.upper() in called:
            model.log(f'Not added - {name} Program Calling Manager')
            continue
        calling_point = 'BeginNewEnvironment' if name in _NEW_ENVIRONMENT_PROGRAMS else 'BeginTimestepBeforePredictor'
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=name,
                         EnergyPlus_Model_Calling_Point=calling_point, Program_Name_1=name)
        model.log(f'Added - {name} Program Calling Manager')
