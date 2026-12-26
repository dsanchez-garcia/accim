# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The changeover from the cooling to the windows in mixed mode (asked by the author on 2026-12-23, after the
comparison of ``tools/mixed_mode_rules.py``; ``notes/decisions.md`` and ``DEVLOG.md``, the entries of that day).

In HVAC mode 2, the windows of an occupied zone open only if its HVAC system neither heated nor cooled in the previous
timestep (:data:`accim.sim.ems.program_lines.APPLY_AST_MIXED_MODE`). A zone that its coil holds at its cooling setpoint
has load in every timestep, so its windows stay closed although the outdoor air is cooler than the zone, and the
cooling goes on for the night. The changeover is an option of the ACCIS for each zone, which the zones without it do
not have (their programs, and so their output IDFs and their results, are those of before):

- ``changeover_temp_diff`` (K; the input ``ChangeoverTempDiff`` of the program SetInputData_<zone>): None (the
  default) for no changeover. With a number, 0 or more, the windows of the zone open although its coil cooled in the
  previous timestep (and did not heat) if the outdoor air is cooler than the zone by this difference or more, with the
  other conditions of the windows of mixed mode (the zone is occupied, above its ventilation setpoint, the outdoor air
  above its minimum and the wind below its maximum). The cooling stops: with the changeover, the thermostat of the zone
  has no cooling setpoint (100 °C) in every timestep with its windows open (with an opening factor above 0: below),
  also in the openings that are not a changeover (without it, the thermostat keeps the setpoints of the last timestep
  with the windows closed, and the coil can cool with them open). The heating is as without the changeover: the
  thermostat keeps the heating setpoint of the last timestep with the windows closed, and the coil can heat with them
  open; another option, ``hvac_off_with_windows_open`` (:mod:`accim.sim.ems.hvac_off`), takes both setpoints away while
  the windows are open.
- ``changeover_trial_time`` (minutes, 20 by default; ``ChangeoverTrialTime``) and ``changeover_trial_tolerance`` (K,
  0.5 by default; ``ChangeoverTrialTol``): a zone that its coil holds at its cooling setpoint is at it or slightly
  above it, not below it, so the changeover is tried with the zone up to the tolerance above the cooling setpoint, and
  for the time of the trial the windows stay open with the zone up to the tolerance above it.
- ``changeover_lock_time`` (minutes, 60 by default; ``ChangeoverLockTime``): when the open windows of the zone close
  because it reaches its cooling setpoint (they could not keep it below it), no changeover is tried for this time,
  so that the zone does not alternate between the windows and the cooling in every timestep; 0 for no lock. It is set
  whenever the open windows close at the cooling setpoint, also after an opening that was not a changeover.
- ``changeover_max_air_changes`` (air changes per hour; ``ChangeoverMaxACH``): 0 (the default) for no condition.
  With a number above 0, the changeover is tried only if that number of air changes per hour of outdoor air could take
  the load that the coil had in the previous timestep: load x 3600 <= air changes x 1206 J/m3K x the difference between
  the temperatures x the volume of the zone. For the buildings whose windows cannot take the place of their coils,
  where the changeover is tried and fails again and again without it.

The times are rounded to whole timesteps (``@Round`` of the time by the length of the timestep). The changeover acts
in HVAC mode 2 only, and on the design days the zones are air-conditioned with the windows closed, as without it. With
ventilation controls 2 and 3 and a minimum opening factor of 0 (``min_opening_factor``), the windows are shut when the
outdoor air is ``opening_factor_max_temp_diff`` cooler than the zone or more (SetMyVOF_<window>): no changeover is
tried then, and in the timesteps in which the windows that the program of the zone has open are shut so, the zone
has its cooling setpoint, as with its windows closed. A lock of one timestep is as none: another changeover needs a
timestep with the coil cooling first.

With the VRF systems of accim (``vrf_mm``) the load is the total cooling rate of the coil of the zone
(``<zone>_CoolCoil``), and it cooled if that rate was above 0 and that of its heating coil was 0. With the existing
HVAC systems (``ex_mm``) it is the load to the cooling setpoint that the thermostat of the zone asked for
(``<zone>_LoadToSetpoint``, which is negative for cooling: the sensible load).

The changeover acts through the cooling setpoint temperature of the zone, which a thermal comfort (Fanger)
thermostat does not follow: since 2026-12-26 accim refuses it in a zone with such a thermostat, and such a
thermostat in a zone with the changeover (:mod:`accim.sim.ems.thermal_comfort_zones`).

Measured (a year in Seville of the model of the validation study, with ``tools/mixed_mode_rules.py``, whose rule
``ncchg2`` is this one with the defaults and 2 K, as that script writes it): without the changeover, 24 to 51 % of the
hours with cooling had outdoor air 2 K cooler than the zone or more; with it at 2 K, the electricity of the HVAC
system of the year was 28, 8.4 and 23 % lower (the causal band, EN 16798-1 and the setpoints of the PMV), with 2.5 to
8.3 h above the cooling limit, by 0.5 K at most. In the sample model, whose surfaces are far warmer than its air, the
windows could not take the place of the coil in most of the changeovers without the condition on the load.

The programs: ``ApplyAST_<zone>`` and the ``SetWindowOperation_<window>`` of the windows of the zone (those that
RunACCIS_<zone> runs) are written again from those of accim, with the lines of the changeover
(:func:`zone_program_lines` and :func:`window_program_lines`); the windows follow what the program of their zone
decides (``ChangeoverVent_<zone>``), since the changeover has a state (the timesteps left of the trial and of the
lock, and whether the windows were open). ``InitChangeover`` sets that state to 0 at the beginning of each
environment. :func:`remove_changeover` takes all of it away (``changeover_temp_diff=False`` of
:func:`accim.sim.accis.modify_accis`).
"""

import numbers
import warnings
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

import numpy as np

from accim.sim.ems import program_lines as pl

__all__ = [
    'AIR_HEAT_CAPACITY',
    'ARGUMENTS',
    'DEFAULTS',
    'INIT_PROGRAM',
    'INPUTS',
    'STATE',
    'changeover_inputs',
    'check_changeover_arguments',
    'check_changeover_code',
    'gives_changeover',
    'has_changeover',
    'init_program_lines',
    'remove_changeover',
    'set_changeover_code',
    'takes_changeover_away',
    'window_program_lines',
    'zone_program_lines',
]

#: The arguments of the changeover (of AddAccis, modify_accis and zone_arguments), and their inputs
ARGUMENTS = ('changeover_temp_diff', 'changeover_lock_time', 'changeover_trial_time', 'changeover_trial_tolerance',
             'changeover_max_air_changes')
INPUTS = ('ChangeoverTempDiff', 'ChangeoverLockTime', 'ChangeoverTrialTime', 'ChangeoverTrialTol',
          'ChangeoverMaxACH')
#: The defaults of the arguments (provisional choices of 2026-12-23, ``notes/decisions.md``: the lock and the trial
#: of the rule that was measured)
DEFAULTS = {'changeover_temp_diff': None, 'changeover_lock_time': 60, 'changeover_trial_time': 20,
            'changeover_trial_tolerance': 0.5, 'changeover_max_air_changes': 0}
#: The variables that each zone with the changeover keeps (``<variable>_<zone>``): whether its windows may be open in
#: the timestep, whether they were in the previous one, and the timesteps left of the lock and of the trial
STATE = ('ChangeoverVent', 'ChangeoverOpen', 'ChangeoverLock', 'ChangeoverTrial')
#: The program that sets the state of the zones to 0 at the beginning of each environment
INIT_PROGRAM = 'InitChangeover'
#: The heat that a cubic metre of air takes for each kelvin (J/m3 K), for the air changes that a load needs
AIR_HEAT_CAPACITY = 1206

_APPLY_PREFIX = 'ApplyAST_'
_WINDOW_PREFIX = 'SetWindowOperation_'
_RUN_PREFIX = 'run '

#: What the coil of the zone cooled in the previous timestep (W; 0 if it heated), with the VRF systems of accim and
#: with the existing HVAC systems (the load to the cooling setpoint is negative)
_COOLING_FROM_COILS = (
    'set ChangeoverCool = {zone}_CoolCoil',
    'if {zone}_HeatCoil > 0',
    'set ChangeoverCool = 0',
    'endif',
)
_COOLING_FROM_LOAD = (
    'set ChangeoverCool = 0 - {zone}_LoadToSetpoint',
    'if ChangeoverCool < 0',
    'set ChangeoverCool = 0',
    'endif',
)
#: Whether the windows of the zone have an opening when its program has them open: with ventilation controls 2 and
#: 3 and a minimum opening factor of 0, they are shut when the outdoor air is MaxTempDiffVOF cooler than the zone or
#: more (SetMyVOF_<window>)
_HAVE_AN_OPENING = 'if (VentCtrl < 2) || (MultiplierVOF > 0) || (ChangeoverCooler < MaxTempDiffVOF)'
#: The cooling setpoint below which the windows are open (the tolerance above it during a trial), the timesteps left
#: of the trial and of the lock, and how much cooler than the zone the outdoor air is
_TIMERS = (
    'set ChangeoverStep = ZoneTimeStep*60',
    'set ChangeoverHigh = roundedACST',
    'if ChangeoverTrial_{zone} > 0',
    'set ChangeoverHigh = roundedACST + ChangeoverTrialTol',
    'set ChangeoverTrial_{zone} = ChangeoverTrial_{zone} - 1',
    'endif',
    'if ChangeoverLock_{zone} > 0',
    'set ChangeoverLock_{zone} = ChangeoverLock_{zone} - 1',
    'endif',
    'set ChangeoverCooler = {zone}_OpT - {zone}_OutT',
)
#: The changeover (after the lines that set Ventilates_HVACmode2_<zone>), and the lock when the open windows close at
#: the cooling setpoint
_CHANGEOVER = (
    'if (Ventilates_HVACmode2_{zone} == 0) && (ChangeoverCool > 0) && (ChangeoverLock_{zone} == 0)',
    'set ChangeoverLimit = roundedACST + ChangeoverTrialTol',
    'if ({zone}_WindSpeed <= MaxWindSpeed) && ({zone}_OutT > MinOutTemp) && (ChangeoverCooler > 0)',
    'if (ChangeoverCooler >= ChangeoverTempDiff) && ({zone}_OpT > VST) && ({zone}_OpT < ChangeoverLimit)',
    'set ChangeoverLoad = ChangeoverCool*3600',
    'set ChangeoverAir = ChangeoverMaxACH*' + str(AIR_HEAT_CAPACITY) + '*ChangeoverCooler*ZoneAirVolume_{zone}',
    'if (ChangeoverMaxACH == 0) || (ChangeoverLoad <= ChangeoverAir)',
    # (no changeover to windows that would be shut)
    _HAVE_AN_OPENING,
    'set Ventilates_HVACmode2_{zone} = 1',
    'set ChangeoverSteps = ChangeoverTrialTime/ChangeoverStep',
    'set ChangeoverTrial_{zone} = @Round ChangeoverSteps',
    'endif',
    'endif',
    'endif',
    'endif',
    'endif',
    'if (ChangeoverOpen_{zone} == 1) && (Ventilates_HVACmode2_{zone} == 0) && ({zone}_OpT >= ChangeoverHigh)',
    'set ChangeoverSteps = ChangeoverLockTime/ChangeoverStep',
    'set ChangeoverLock_{zone} = @Round ChangeoverSteps',
    'endif',
)
#: No cooling while the windows are open (after the line that counts the ventilation hours of HVAC mode 2); the
#: heating setpoint is not written, as in the programs of accim: the thermostat keeps that of the last timestep with
#: the windows closed. (With the heating off too, measured on 2026-12-23 in a year of the sample model in Seville: 53
#: to 76 % less electricity for heating, most of which heats with the windows open, and 18 to 175 h of the occupants
#: 0.5 K or more below the heating setpoint, 2 to 44 without the changeover; ``DEVLOG.md``.) In the timesteps in which
#: the windows that the program has open are shut by an opening factor of 0, the zone has its cooling setpoint, as
#: with its windows closed (the third review of that day: without it, a zone whose windows the cooler outdoor air
#: shut after a changeover went 1.9 K above its cooling setpoint in a timestep).
_NO_COOLING = (
    _HAVE_AN_OPENING,
    'set ACST_Act_{zone} = 100',
    'else',
    'set ACST_Act_{zone} = roundedACST',
    'endif',
)
#: What the windows of the zone do in the timestep, and what they did for the next one (at the end of the program)
_STATE_LINES = (
    'if (HVACmode == 2) && (Occ_count_{zone} > 0) && (DesignDay == 0)',
    'set ChangeoverVent_{zone} = Ventilates_HVACmode2_{zone}',
    'else',
    'set ChangeoverVent_{zone} = 0',
    'endif',
    'set ChangeoverOpen_{zone} = ChangeoverVent_{zone}',
)
#: The window follows its zone (in place of the lines of SetWindowOperation_<window> before those of VentCtrl)
_WINDOW_FOLLOWS = (
    'if (ChangeoverVent_{zone} == 1) && ({window}_Occ_count > 0)',
    'set Ventilates_HVACmode2_{window} = 1',
    'else',
    'set Ventilates_HVACmode2_{window} = 0',
    'endif',
)


def _number(name: str, value: Any, where: str = '') -> float:
    suffix = f' (zone {where!r})' if where else ''
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f'{name} must be a number{suffix}, not {value!r}.')
    if not 0 <= value < float('inf'):
        # (not a negative number, nor NaN, nor infinity, which EnergyPlus would read as the name of a variable)
        raise ValueError(f'{name} must be 0 or more{suffix}, not {value!r}.')
    return float(value)


def takes_changeover_away(arguments: Mapping[str, Any]) -> bool:
    """Whether the arguments of a zone (or of all of them) leave it without the changeover:
    ``changeover_temp_diff=False``."""
    value = arguments.get(ARGUMENTS[0])
    return isinstance(value, (bool, np.bool_)) and not value


def gives_changeover(arguments: Mapping[str, Any]) -> bool:
    """Whether the arguments of a zone (or of all of them) give it the changeover: ``changeover_temp_diff`` is neither
    None (not given) nor False (:func:`takes_changeover_away`)."""
    return arguments.get(ARGUMENTS[0]) is not None and not takes_changeover_away(arguments)


def check_changeover_arguments(changeover_temp_diff: Any = None, changeover_lock_time: Any = None,
                               changeover_trial_time: Any = None, changeover_trial_tolerance: Any = None,
                               changeover_max_air_changes: Any = None, where: str = '') -> None:
    """Check the arguments of the changeover (those that are not None): numbers, 0 or more (``changeover_temp_diff`` and
    ``changeover_trial_tolerance`` in K, ``changeover_lock_time`` and ``changeover_trial_time`` in minutes, and
    ``changeover_max_air_changes`` in air changes per hour). ``changeover_temp_diff`` can be False too: without the
    changeover (since 2026-12-26).

    :param where: The zone, for the messages.
    :raises ValueError: If they are not valid.
    """
    for name, value in zip(ARGUMENTS, (changeover_temp_diff, changeover_lock_time, changeover_trial_time,
                                       changeover_trial_tolerance, changeover_max_air_changes)):
        if value is not None and not (name == ARGUMENTS[0] and takes_changeover_away({name: value})):
            _number(name, value, where)


def changeover_inputs(arguments: Mapping[str, Any], current: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """The inputs of the changeover of a zone: none if it has no ``changeover_temp_diff`` (given in ``arguments``, or
    its input in ``current``, the inputs that the zone has) or it is False; otherwise, those of the arguments given, or
    those of the zone, or the defaults.

    :param arguments: The arguments of the zone (``{'changeover_temp_diff': 2, 'changeover_lock_time': 30...}``; None
        is not given).
    :param current: The inputs that the zone has (:func:`accim.sim.ems.inputs.read_inputs`).
    """
    current = dict(current or {})
    if takes_changeover_away(arguments) or (arguments.get(ARGUMENTS[0]) is None and INPUTS[0] not in current):
        return {}
    values = {}
    for argument, variable in zip(ARGUMENTS, INPUTS):
        value = arguments.get(argument)
        if value is None:
            value = current.get(variable, DEFAULTS[argument])
        values[variable] = value
    return values


def _stock_zone_lines(existing_hvac: bool) -> List[str]:
    return list(pl.APPLY_AST_MIXED_MODE_EXISTING_HVAC if existing_hvac else pl.APPLY_AST_MIXED_MODE)


def _stock_window_lines(existing_hvac: bool) -> List[str]:
    return list(pl.SET_WINDOW_OPERATION_EXISTING_HVAC if existing_hvac else pl.SET_WINDOW_OPERATION)


def zone_program_lines(zone: str, existing_hvac: bool = False) -> List[str]:
    """The lines of ApplyAST_<zone> of a zone in mixed mode with the changeover: those of accim
    (:data:`accim.sim.ems.program_lines.APPLY_AST_MIXED_MODE`, or ``APPLY_AST_MIXED_MODE_EXISTING_HVAC``), with the
    lines of the changeover (see the module).

    :param zone: The name of the zone in the EMS objects.
    :param existing_hvac: True with the existing HVAC systems ('ex_mm'), whose cooling is read from the load to the
        setpoints of the thermostat of the zone.
    """
    stock = _stock_zone_lines(existing_hvac)
    base = stock.index('if {zone}_OpT<roundedACST')
    ventilates = stock.index('if (NoH_NoC_reqs == 1) && (meets_base_reqs == 1)')
    control = stock.index('if VentCtrl == 0')
    modes = stock.index('if HVACmode == 0')
    open_hours = stock.index('if Ventilates_HVACmode2_{zone} == 1', modes) + 1
    design_day = stock.index('if DesignDay == 1')
    if not (base < ventilates < control < modes < open_hours < design_day
            and stock[open_hours] == 'set VentHours_{zone} = 1*ZoneTimeStep'):
        raise ValueError('The lines of ApplyAST_<zone> of mixed mode are not those that the changeover is written in.')
    lines = (stock[:base] + list(_COOLING_FROM_LOAD if existing_hvac else _COOLING_FROM_COILS) + list(_TIMERS)
             + ['if {zone}_OpT<ChangeoverHigh'] + stock[base + 1:control] + list(_CHANGEOVER)
             + stock[control:open_hours + 1] + list(_NO_COOLING) + stock[open_hours + 1:]
             + list(_STATE_LINES))
    return pl.format_lines(tuple(lines), zone=zone)


def window_program_lines(window: str, zone: str, existing_hvac: bool = False) -> List[str]:
    """The lines of SetWindowOperation_<window> of a window of a zone with the changeover: the window is open, in HVAC
    mode 2, when the program of its zone says so (``ChangeoverVent_<zone>``) and its zone is occupied; the other lines
    are those of accim (:data:`accim.sim.ems.program_lines.SET_WINDOW_OPERATION`).

    :param window: The name of the window in the EMS objects.
    :param zone: That of its zone.
    """
    stock = _stock_window_lines(existing_hvac)
    control = stock.index('if VentCtrl == 0')
    lines = [line.replace('{zone}', zone) for line in _WINDOW_FOLLOWS] + stock[control:]
    return pl.format_lines(tuple(lines), window=window)


def init_program_lines(zones) -> List[str]:
    """The lines of the program InitChangeover, run at the beginning of each environment: the state of the zones with
    the changeover is 0 (their windows closed, and neither trial nor lock)."""
    return [f'set {variable}_{zone} = 0' for zone in zones for variable in STATE]


def _lines(program) -> List[str]:
    return [str(value).strip() for value in program.fieldvalues[2:]]


def _zones_with_changeover(idf) -> Dict[str, Dict[str, Any]]:
    from accim.sim.ems.inputs import input_programs, read_inputs

    zones = {}
    for zone, program in input_programs(idf).items():
        inputs = read_inputs(program)
        if INPUTS[0] in inputs:
            zones[zone] = inputs
    return zones


def has_changeover(idf) -> bool:
    """True if a zone of the model has the changeover (the input ``ChangeoverTempDiff``)."""
    return bool(_zones_with_changeover(idf))


def _zone_windows(idf, zone: str) -> List[str]:
    """The windows of a zone: those whose programs SetWindowOperation_<window> its program RunACCIS_<zone> runs."""
    from accim.sim.ems.inputs import RUN_PROGRAM_PREFIX

    run_program = idf.getobject('EnergyManagementSystem:Program', f'{RUN_PROGRAM_PREFIX}{zone}')
    if run_program is None:
        return []
    start = f'{_RUN_PREFIX}{_WINDOW_PREFIX}'.lower()
    return [line[len(start):] for line in _lines(run_program) if line.lower().startswith(start)]


def _stock_zone_program(zone: str, existing_hvac: bool) -> List[str]:
    return pl.format_lines(tuple(_stock_zone_lines(existing_hvac)), zone=zone)


def _stock_window_program(window: str, existing_hvac: bool) -> List[str]:
    return pl.format_lines(tuple(_stock_window_lines(existing_hvac)), window=window)


def _kind(lines: List[str], zone: str) -> Optional[bool]:
    """Whether the lines of ApplyAST_<zone> are those of the existing HVAC systems (True) or of the VRF systems of
    accim (False), as accim writes them or with the changeover; None if they are neither."""
    for existing_hvac in (False, True):
        if lines in (_stock_zone_program(zone, existing_hvac), zone_program_lines(zone, existing_hvac)):
            return existing_hvac
    return None


def _plan(idf, wanted) -> Tuple[List[Tuple[Any, List[str]]], List[str], List[str]]:
    """What :func:`set_changeover_code` writes in a model whose zones ``wanted`` have the changeover, without changing
    anything: the programs with the lines that they get (those that already have them are left out), the zones that
    get the changeover, and those with it and without windows that accim opens.

    :raises ValueError: If a zone of ``wanted`` is not in mixed mode, or its programs are not those of this version of
        accim.
    """
    from accim.sim.ems.inputs import input_programs

    mixed_mode = idf.getobject('EnergyManagementSystem:Program', 'SetVST') is not None
    programs, written, without_windows = [], [], []
    for zone in input_programs(idf):
        program = idf.getobject('EnergyManagementSystem:Program', f'{_APPLY_PREFIX}{zone}')
        if zone not in wanted and (program is None or not mixed_mode):
            continue
        if program is None or not mixed_mode:
            raise ValueError(f'The changeover from the cooling to the windows (changeover_temp_diff) is of mixed mode '
                             f"(the script types 'vrf_mm' and 'ex_mm'): the zone {zone!r} has no windows that accim "
                             f'opens.')
        existing_hvac = _kind(_lines(program), zone)
        if existing_hvac is None:
            if zone not in wanted:
                continue
            raise ValueError(f'The program {_APPLY_PREFIX}{zone} is not that of mixed mode of this version of accim: '
                             f'the changeover cannot be written in it. Add the ACCIS with this version of accim to '
                             f'the model without it.')
        windows = _zone_windows(idf, zone)
        changeover = zone in wanted and bool(windows)
        if zone in wanted and not windows:
            without_windows.append(zone)
        # The programs of the zone and of its windows: those of accim, or with the changeover
        own = [(program, zone_program_lines(zone, existing_hvac) if changeover
                else _stock_zone_program(zone, existing_hvac))]
        for window in windows:
            window_program = idf.getobject('EnergyManagementSystem:Program', f'{_WINDOW_PREFIX}{window}')
            stock = _stock_window_program(window, existing_hvac)
            changed = window_program_lines(window, zone, existing_hvac)
            if window_program is None or _lines(window_program) not in (stock, changed):
                if zone not in wanted:
                    # A zone without the changeover whose programs are not those of accim: they are left as they are
                    own = []
                    break
                raise ValueError(f'The program {_WINDOW_PREFIX}{window} is not that of mixed mode of this version of '
                                 f'accim: the changeover cannot be written in it. Add the ACCIS with this version of '
                                 f'accim to the model without it.')
            own.append((window_program, changed if changeover else stock))
        programs += [(found, lines) for found, lines in own if _lines(found) != lines]
        if changeover:
            written.append(zone)
    return programs, written, without_windows


def check_changeover_code(idf, zones) -> None:
    """Raise the ValueError that :func:`set_changeover_code` would raise for a model whose zones ``zones`` are to have
    the changeover (besides those that have it), before anything of the model changes: ``modify_accis`` and the
    modifiers of the parametric module call it before they write the inputs of the zones.

    :param zones: The names of the zones in the EMS objects (those of the programs SetInputData_<zone>).
    :raises ValueError: If a zone is not in mixed mode, or its programs are not those of this version of accim.
    """
    _plan(idf, set(_zones_with_changeover(idf)) | set(zones))


def set_changeover_code(idf) -> None:
    """Write the EMS code of the changeover of the zones of a model (of this version of accim) with the input
    ``ChangeoverTempDiff`` in their programs SetInputData_<zone> (see the module): their programs ApplyAST_<zone> and
    the programs SetWindowOperation_<window> of their windows, the EMS global variables of the inputs and of the state
    of each zone, and the program InitChangeover with its program calling manager at the beginning of each
    environment. The zones without the input keep (or get back) the programs of accim, and a model without it gets
    nothing. Nothing is written if it raises a ValueError.

    A zone without windows that accim controls keeps its programs, with a warning: it has nothing to change over to.

    :raises ValueError: If a zone with the input is not in mixed mode, or its programs are not those of this version
        of accim.
    """
    from accim.sim.ems.programs import add_program, set_program_lines
    from accim.sim.ems.setpoint_limits import _declared

    programs, written, without_windows = _plan(idf, _zones_with_changeover(idf))
    for program, lines in programs:
        set_program_lines(program, lines)
    if without_windows:
        warnings.warn(f'The zones {without_windows} have the changeover from the cooling to the windows '
                      f'(changeover_temp_diff) and no windows that accim opens: their programs do not change.',
                      UserWarning, stacklevel=3)
    init = idf.getobject('EnergyManagementSystem:Program', INIT_PROGRAM)
    manager = idf.getobject('EnergyManagementSystem:ProgramCallingManager', INIT_PROGRAM)
    if not written:
        for existing in (init, manager):
            if existing is not None:
                idf.removeidfobject(existing)
        return
    declared = _declared(idf)
    new = [name for name in INPUTS if name.upper() not in declared]
    new += [f'{variable}_{zone}' for zone in written for variable in STATE
            if f'{variable}_{zone}'.upper() not in declared]
    for start in range(0, len(new), 10):
        idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                         **{f'Erl_Variable_{n}_Name': name for n, name in enumerate(new[start:start + 10], start=1)})
    if init is None:
        add_program(idf, INIT_PROGRAM, init_program_lines(written))
    elif _lines(init) != init_program_lines(written):
        set_program_lines(init, init_program_lines(written))
    if manager is None:
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=INIT_PROGRAM,
                         EnergyPlus_Model_Calling_Point='BeginNewEnvironment', Program_Name_1=INIT_PROGRAM)


def remove_changeover(idf, zones: Optional[Iterable[str]] = None) -> bool:
    """Take the changeover away from some zones of a model: their inputs, the lines that it has in their programs
    ApplyAST_<zone> and SetWindowOperation_<window> (which are those of accim again) and, once no zone has it, the
    program InitChangeover and the EMS global variables, so that the model is as before it had it.

    :param zones: The zones, by their names in the EMS objects; None for all of them.
    :return: True if one of them had it.
    :raises ValueError: If a program with the changeover is not that of this version of accim, whose lines are not
        known (the model does not change then).
    """
    from accim.sim.ems.inputs import input_programs, remove_inputs
    from accim.sim.ems.objects import remove_ems_objects

    programs = input_programs(idf)
    chosen = {str(zone).upper() for zone in (programs if zones is None else zones)}
    having = _zones_with_changeover(idf)
    taken = [zone for zone in having if zone.upper() in chosen]
    if taken:
        # Raises the ValueError before anything changes
        _plan(idf, having)
        for zone in taken:
            remove_inputs(programs[zone], INPUTS)
        set_changeover_code(idf)
    if any(zone not in taken for zone in having):
        variables = [f'{variable}_{zone}' for zone in taken for variable in STATE]
    else:
        variables = [*INPUTS, *(f'{variable}_{zone}' for zone in programs for variable in STATE)]
    remove_ems_objects(idf, variables=variables)
    return bool(taken)
