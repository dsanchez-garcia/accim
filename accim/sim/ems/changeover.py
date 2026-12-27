# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The trial and lock of mixed mode (``mixed_mode_control='trial_and_lock'``,
:mod:`accim.sim.ems.mixed_mode_control`): the changeover from the cooling to the windows, tried at the ventilation
setpoint of the zone (asked by the author on 2026-12-23, after the comparison of ``tools/mixed_mode_rules.py``; moved
from the cooling setpoint to the ventilation setpoint, at the author's request, on 2026-12-27, ``notes/decisions.md``).

In HVAC mode 2, with ``mixed_mode_control='default'``, the windows of an occupied zone open only if its HVAC system
neither heated nor cooled in the previous timestep (:data:`accim.sim.ems.program_lines.APPLY_AST_MIXED_MODE`). A zone
that its coil holds at its cooling setpoint has load in every timestep, so its windows stay closed although the outdoor
air is cooler than the zone, and the cooling goes on for the night. With 'trial_and_lock':

1. *The coil lowers the zone.* While the coil cools, if the outdoor air is ``changeover_temp_diff`` (2 K by default)
   cooler than the ventilation setpoint (VST) or more, it is above its minimum, the wind is below its maximum and there
   is no lock, the cooling setpoint of the zone is VST (``ToVST_<zone>``, the output ``Lowered to the Ventilation
   Setpoint_<zone>``; not below its heating setpoint).
2. *The trial.* When the zone is at VST (up to :data:`AT_THE_SETPOINT` above it), the windows open and the coil stops:
   for ``changeover_trial_time`` (20 minutes) they stay open with the zone up to ``changeover_trial_tolerance``
   (0.5 K) above or below VST, and never above its cooling setpoint. After the trial, they are open while the zone is
   between VST and its cooling setpoint.
3. *The lock.* If the windows cannot keep the zone below that limit (that of the trial, or its cooling setpoint after
   it), they close, and no other changeover is tried for ``changeover_lock_time`` (60 minutes; 0 for no lock). It also
   comes if the coil has not lowered the zone to VST in that time.

``changeover_max_air_changes`` (air changes per hour, 0 by default, for no condition): the zone begins to be lowered
only if that number of air changes per hour of outdoor air could take the load that the coil had in the previous
timestep: load x 3600 <= air changes x 1206 J/m3K x the difference between the temperatures of the zone and of the
outdoor air x the volume of the zone. For the buildings whose windows cannot take the place of their coils.

There is no changeover while VST is not below the cooling setpoint of the zone (with a large
``ventilation_setpoint_offset``, or a ``cooling_setpoint_maximum`` near the comfort temperature, which does not move
VST).

No window opens if the zone would be at its heating setpoint or below even if all of its air were outdoor air:
(outdoor temperature + mean radiant temperature of the zone)/2 must be above it. The windows also open, as with
'default', when the HVAC system neither heated nor cooled and the zone is between VST and its cooling setpoint. While
they are open, the thermostat of the zone has no setpoints (100 and -100 °C), so nothing heats nor cools it: the
program ``ApplyHVACoff_<zone>`` (:mod:`accim.sim.ems.hvac_off`) of every zone with this mode does it, whatever
``hvac_off_with_windows_open`` says.

Why at VST: at the cooling setpoint a trial fails if the zone warms at all, and at VST there is the distance between
both for it. Measured (2026-12-27; a year of the sample model in Seville, EN 16798-1 category II with VST in the middle
of the band): of the 1,267 and 966 changes from the cooling to the windows tried at the cooling setpoint with
ventilation controls 0 and 2, 148 and 371 took the zone above it, by up to 1.86 K; of the 1,240 and 970 tried at VST,
none did, nor in the other ten cases of six climates. It has a cost: the coil removes the heat between both
setpoints, so it used 7,437 and 7,776 kWh, against 6,076 and 6,420 kWh at the cooling setpoint
(:mod:`accim.sim.ems.window_rule` has those of the other modes); and where the outdoor air stays warmer than about
VST - 2 K for days the zone is lowered seldom, or in vain.

The times are rounded to whole timesteps (``@Round`` of the time by the length of the timestep). The mode acts in HVAC
mode 2 only, and on the design days the zones are air-conditioned with the windows closed, as without it. With
ventilation controls 2 and 3 and a minimum opening factor of 0 (``min_opening_factor``), the windows are shut when the
outdoor air is ``opening_factor_max_temp_diff`` cooler than the zone or more (SetMyVOF_<window>): no changeover is
tried then, and in the timesteps in which the windows that the program of the zone has open are shut so, the zone
has its setpoints, as with its windows closed. A lock of one timestep is as none: another changeover needs a timestep
with the coil cooling first.

With the VRF systems of accim (``vrf_mm``) the load is the total cooling rate of the coil of the zone
(``<zone>_CoolCoil``), and it cooled if that rate was above 0 and that of its heating coil was 0. With the existing
HVAC systems (``ex_mm``) it is the load to the cooling setpoint that the thermostat of the zone asked for
(``<zone>_LoadToSetpoint``, which is negative for cooling: the sensible load).

The programs: ``ApplyAST_<zone>`` and the ``SetWindowOperation_<window>`` of the windows of the zone (those that
RunACCIS_<zone> runs) are written again from those of accim, with the lines of the changeover
(:func:`zone_program_lines` and :func:`window_program_lines`); the windows follow what the program of their zone
decides (``ChangeoverVent_<zone>``), since the changeover has a state (:data:`STATE`). ``InitChangeover`` sets it to 0
at the beginning of each environment.

The mixed mode of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`) has a changeover of its own, whose
trial is at the cooling setpoint.
"""

import numbers
import warnings
from typing import Any, Dict, List, Mapping, Optional, Tuple

from accim.sim.ems import program_lines as pl

__all__ = [
    'AIR_HEAT_CAPACITY',
    'ARGUMENTS',
    'AT_THE_SETPOINT',
    'DEFAULTS',
    'INIT_PROGRAM',
    'INPUTS',
    'STATE',
    'changeover_inputs',
    'check_changeover_arguments',
    'check_changeover_code',
    'has_changeover',
    'init_program_lines',
    'set_changeover_code',
    'window_program_lines',
    'zone_program_lines',
]

#: The arguments of the changeover (of AddAccis, modify_accis and zone_arguments), and their inputs
ARGUMENTS = ('changeover_temp_diff', 'changeover_lock_time', 'changeover_trial_time', 'changeover_trial_tolerance',
             'changeover_max_air_changes')
INPUTS = ('ChangeoverTempDiff', 'ChangeoverLockTime', 'ChangeoverTrialTime', 'ChangeoverTrialTol',
          'ChangeoverMaxACH')
#: The defaults of the arguments in the zones with this mode (those with which it was measured)
DEFAULTS = {'changeover_temp_diff': 2, 'changeover_lock_time': 60, 'changeover_trial_time': 20,
            'changeover_trial_tolerance': 0.5, 'changeover_max_air_changes': 0}
#: The variables that each zone with the changeover keeps (``<variable>_<zone>``): whether its windows may be open in
#: the timestep, whether they were in the previous one, the timesteps left of the lock and of the trial, whether its
#: coil is lowering it to its ventilation setpoint, and for how many timesteps it has been
STATE = ('ChangeoverVent', 'ChangeoverOpen', 'ChangeoverLock', 'ChangeoverTrial', 'ToVST', 'DownSteps')
#: The program that sets the state of the zones to 0 at the beginning of each environment
INIT_PROGRAM = 'InitChangeover'
#: The heat that a cubic metre of air takes for each kelvin (J/m3 K), for the air changes that a load needs
AIR_HEAT_CAPACITY = 1206
#: How far above its ventilation setpoint a zone that its coil lowers to it is taken to be at it (K): the coil holds
#: the zone at the setpoint or slightly above it
AT_THE_SETPOINT = 0.1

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
#: The setpoint below which the windows are open (the cooling setpoint or, during a trial, the tolerance above the
#: ventilation setpoint), the timesteps left of the trial and of the lock, and how much cooler than the zone the outdoor
#: air is; and a copy of the mean radiant temperature that the program reads, for its output
_TIMERS = (
    'set ChangeoverStep = ZoneTimeStep*60',
    'set RadTRead_{zone} = {zone}_RadT',
    'set InTrial = 0',
    'set ChangeoverHigh = roundedACST',
    'if ChangeoverTrial_{zone} > 0',
    'set InTrial = 1',
    'set ChangeoverHigh = VST + ChangeoverTrialTol',
    # (never above the cooling setpoint, which a narrow band, an offset or a maximum can leave near VST or below it)
    'set ChangeoverHigh = @Min ChangeoverHigh roundedACST',
    'set ChangeoverTrial_{zone} = ChangeoverTrial_{zone} - 1',
    'endif',
    'if ChangeoverLock_{zone} > 0',
    'set ChangeoverLock_{zone} = ChangeoverLock_{zone} - 1',
    'endif',
    'set ChangeoverCooler = {zone}_OpT - {zone}_OutT',
)
#: Whether the zone would be above its heating setpoint even if all of its air were outdoor air (the operative
#: temperature is the mean of those of the air and of the surfaces)
_WARM_ENOUGH = '((({zone}_OutT + {zone}_RadT)/2) > roundedAHST)'
#: The changeover (after the lines that set Ventilates_HVACmode2_<zone>): the coil lowers the zone to its ventilation
#: setpoint, the trial begins there, and the lock comes when the windows fail, or when the coil does not reach it
_CHANGEOVER = (
    'set WasDown = ToVST_{zone}',
    'set ToVST_{zone} = 0',
    # (only where the coil can lower it: VST below the cooling setpoint)
    'if (Ventilates_HVACmode2_{zone} == 0) && (ChangeoverCool > 0) && (ChangeoverLock_{zone} == 0) && '
    '(VST < roundedACST) && (HVACmode == 2) && (DesignDay == 0) && (Occ_count_{zone} > 0)',
    'if ({zone}_WindSpeed <= MaxWindSpeed) && ({zone}_OutT > MinOutTemp) && ((VST - {zone}_OutT) >= ChangeoverTempDiff)'
    ' && ' + _WARM_ENOUGH,
    'set ChangeoverLoad = ChangeoverCool*3600',
    'set ChangeoverAir = ChangeoverMaxACH*' + str(AIR_HEAT_CAPACITY) + '*ChangeoverCooler*ZoneAirVolume_{zone}',
    # (the load of a zone that is being lowered is not that of holding it at its cooling setpoint)
    'if (WasDown == 1) || (ChangeoverMaxACH == 0) || (ChangeoverLoad <= ChangeoverAir)',
    # (no changeover to windows that would be shut)
    _HAVE_AN_OPENING,
    'if ({zone}_OpT <= (VST + ' + str(AT_THE_SETPOINT) + ')) && ({zone}_OpT < roundedACST)',
    'set Ventilates_HVACmode2_{zone} = 1',
    'set ChangeoverSteps = ChangeoverTrialTime/ChangeoverStep',
    'set ChangeoverTrial_{zone} = @Round ChangeoverSteps',
    'elseif (ChangeoverLockTime > 0) && ((DownSteps_{zone}*ChangeoverStep) >= ChangeoverLockTime)',
    'set ChangeoverSteps = ChangeoverLockTime/ChangeoverStep',
    'set ChangeoverLock_{zone} = @Round ChangeoverSteps',
    'else',
    'set ToVST_{zone} = 1',
    'endif',
    'endif',
    'endif',
    'endif',
    'endif',
    'if ToVST_{zone} == 1',
    'set DownSteps_{zone} = DownSteps_{zone} + 1',
    'else',
    'set DownSteps_{zone} = 0',
    'endif',
    # During the trial, the windows stay open down to the tolerance below the ventilation setpoint
    'if (Ventilates_HVACmode2_{zone} == 0) && (ChangeoverOpen_{zone} == 1) && (InTrial == 1) && (NoH_NoC_reqs == 1)'
    ' && (meets_base_reqs == 1)',
    'if ({zone}_OpT > (VST - ChangeoverTrialTol)) && ({zone}_OpT > roundedAHST)',
    'set Ventilates_HVACmode2_{zone} = 1',
    'endif',
    'endif',
    # No opening, a changeover or not, with which the zone could be cold
    'if (Ventilates_HVACmode2_{zone} == 1) && (ChangeoverOpen_{zone} == 0) && ((({zone}_OutT + {zone}_RadT)/2) <= '
    'roundedAHST)',
    'set Ventilates_HVACmode2_{zone} = 0',
    'endif',
    'if (ChangeoverOpen_{zone} == 1) && (Ventilates_HVACmode2_{zone} == 0) && ({zone}_OpT >= ChangeoverHigh)',
    'set ChangeoverSteps = ChangeoverLockTime/ChangeoverStep',
    'set ChangeoverLock_{zone} = @Round ChangeoverSteps',
    'endif',
)
#: No cooling while the windows are open (after the line that counts the ventilation hours of HVAC mode 2). The program
#: ApplyHVACoff_<zone> (accim.sim.ems.hvac_off), which every zone with this mode has and which runs after those of the
#: windows, then takes the heating setpoint away too. In the timesteps in which the windows that the program has open
#: are shut by an opening factor of 0, the zone has its cooling setpoint, as with its windows closed.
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


def check_changeover_arguments(changeover_temp_diff: Any = None, changeover_lock_time: Any = None,
                               changeover_trial_time: Any = None, changeover_trial_tolerance: Any = None,
                               changeover_max_air_changes: Any = None, where: str = '') -> None:
    """Check the arguments of the trial and lock (those that are not None): numbers, 0 or more
    (``changeover_temp_diff`` and ``changeover_trial_tolerance`` in K, ``changeover_lock_time`` and
    ``changeover_trial_time`` in minutes, and ``changeover_max_air_changes`` in air changes per hour).

    :param where: The zone, for the messages.
    :raises ValueError: If they are not valid.
    """
    for name, value in zip(ARGUMENTS, (changeover_temp_diff, changeover_lock_time, changeover_trial_time,
                                       changeover_trial_tolerance, changeover_max_air_changes)):
        if value is not None:
            _number(name, value, where)


def changeover_inputs(arguments: Mapping[str, Any], current: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """The inputs of the trial and lock of a zone: none if its ``mixed_mode_control`` (given in ``arguments`` or, if it
    is not, that of its inputs, ``current``) is not 'trial_and_lock'; otherwise, those of the arguments given, or those
    of the zone, or the defaults.

    :param arguments: The arguments of the zone (``{'mixed_mode_control': 'trial_and_lock', 'changeover_lock_time':
        30...}``; None is not given).
    :param current: The inputs that the zone has (:func:`accim.sim.ems.inputs.read_inputs`).
    """
    from accim.sim.ems.mixed_mode_control import TRIAL_AND_LOCK, resulting_control

    current = dict(current or {})
    if resulting_control(arguments, current) != TRIAL_AND_LOCK:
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
    from accim.sim.ems.mixed_mode_control import TRIAL_AND_LOCK, zones_with_control

    return zones_with_control(idf, TRIAL_AND_LOCK)


def has_changeover(idf) -> bool:
    """True if a zone of the model has the trial and lock (its input ``MixedModeCtrl`` is 2)."""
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
            raise ValueError(f"mixed_mode_control='trial_and_lock' is of mixed mode "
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
    the changeover, before anything of the model changes: ``modify_accis`` and the
    modifiers of the parametric module call it before they write the inputs of the zones.

    :param zones: The names of the zones in the EMS objects (those of the programs SetInputData_<zone>).
    :raises ValueError: If a zone is not in mixed mode, or its programs are not those of this version of accim.
    """
    _plan(idf, set(zones))


def _remove_state(idf, written: List[str]) -> None:
    """Remove the EMS global variables of the state of the zones without the changeover (all but ``written``), and
    those of its inputs if no zone has it."""
    from accim.sim.ems.inputs import input_programs
    from accim.sim.ems.objects import remove_ems_objects

    variables = [f'{variable}_{zone}' for zone in input_programs(idf) if zone not in written for variable in STATE]
    remove_ems_objects(idf, variables=variables + ([] if written else list(INPUTS)))


def set_changeover_code(idf) -> None:
    """Write the EMS code of the changeover of the zones of a model (of this version of accim) with the input
    ``MixedModeCtrl`` = 2 in their programs SetInputData_<zone> (see the module): their programs ApplyAST_<zone> and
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
        warnings.warn(f"The zones {without_windows} have mixed_mode_control='trial_and_lock' "
                      f'and no windows that accim opens: their programs do not change.',
                      UserWarning, stacklevel=3)
    init = idf.getobject('EnergyManagementSystem:Program', INIT_PROGRAM)
    manager = idf.getobject('EnergyManagementSystem:ProgramCallingManager', INIT_PROGRAM)
    _remove_state(idf, written)
    if not written:
        for existing in (init, manager):
            if existing is not None:
                idf.removeidfobject(existing)
        return
    declared = _declared(idf)
    new = [name for name in INPUTS if name.upper() not in declared]
    new += [f'{variable}_{zone}' for zone in written for variable in (*STATE, 'RadTRead')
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
