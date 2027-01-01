# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The minimum heating setpoint and the maximum cooling setpoint of the ACCIS, and the occupied hours below
some temperatures (proposal B5).

EN 16798-1:2019, Annex B: Table B.2 (B.2.1) gives the default design values of the indoor operative temperature of the
buildings with mechanical cooling systems (the minimum for heating, in winter, and the maximum for cooling, in summer,
:data:`accim.constants.EN16798_TABLE_B2`), and B.2.2 applies them in winter also to the buildings without mechanical
cooling systems, whose adaptive limits (Figure B.1) apply in summer and the mid-seasons. In accim, the applicability
limits change the equation of the setpoints (comfort modes 1, 2 and 3), but they do not bound them.

- ``heating_setpoint_minimum`` and ``cooling_setpoint_maximum`` (the inputs ``AHSTmin`` and ``ACSTmax`` of the program
  SetInputData_<zone>) are limits of the comfort band, that is, of the setpoints without the tolerance (AHSTnoTol and
  ACSTnoTol, with which the hour counters of the ACCIS, the long-term discomfort and the hours below some temperatures
  count; finding B5-1 of the review of 1.2.0), and the thermostats get them with the tolerance of the setpoints of the
  zone, as every other setpoint of the ACCIS and as those of the hooks (finding A19 of the self-audit of 2026-11-11,
  decided on 2026-11-12, ``notes/decisions.md``). The program ``ApplySetpointLimits_<zone>``, which RunACCIS_<zone>
  runs right after SetASTnoTol (so after SetAST, and after the program that gives the setpoints of a hook of the API
  backend to the zone, :mod:`accim.sim.ems.hook_setpoints`, if it has one), sets the heating setpoint AHST to AHSTmin +
  AHSTtol if it is lower, and the cooling setpoint ACST to ACSTmax + ACSTtol if it is higher (ACSTtol is the negative
  of the tolerance), and then rounds them again as the subprograms of SetAST do
  (:data:`accim.sim.ems.setpoint_lines.ROUNDING`, with SetpointAcc): the setpoints of the thermostats are those of
  bounding AHST and ACST before their rounding, whatever the comfort standard and the comfort mode are, as the
  proposal designs it. The rounding is strict (the cooling setpoint downwards and the heating setpoint upwards), so
  the program sets the rounded setpoints to those bounds when they bound them: otherwise, the cooling setpoint would be
  one step of SetpointAcc below its bound (25.9999 °C with a maximum of 26 °C, no tolerance and the default accuracy,
  10000: finding B5-2 of the review of 1.2.0), and the heating setpoint one step above a bound whose product by
  SetpointAcc is not exact in binary (19.11 °C with a minimum of 19.1 °C, no tolerance and an accuracy of 100). And it
  sets the setpoints without the tolerance to the minimum and the maximum themselves: AHSTnoTol = max(AHST − AHSTtol,
  AHSTmin) and ACSTnoTol = min(ACST − ACSTtol, ACSTmax), with the setpoints AHST and ACST of SetAST, while the
  thermostats get max(AHST, AHSTmin + AHSTtol) and min(ACST, ACSTmax + ACSTtol), rounded. So the distance between the
  setpoints with and without the tolerance is the tolerance also where the minimum or the maximum bounds them (before
  the decision of 2026-11-12, the thermostats got the minimum and the maximum themselves, so the operative temperature
  settled on the limit of the comfort band, and the hour counters and the hours below the temperature of the minimum
  counted the decimals of the control as discomfort); with ``setpoint_tolerance=0`` nothing changes. The thermostats
  stay within the limits: 0.1 K within them with the default tolerance. The ventilation setpoint (SetVST, in mixed
  mode) follows the minimum and maximum where it comes from the rounded setpoints
  (``(roundedACST+roundedAHST)/2+VSToffset``, ``roundedAHST+VSToffset``, and MinOutTemp, ``roundedAHST -
  MinOToffset``). Within the applicability limits, most comfort standards set it to the comfort temperature plus
  VSToffset (``ComfTemp+VSToffset``), and ESP CTE from 7 to 15 h (and the comfort mode 1 of INT EN16798 and INT
  ASHRAE55 then, out of their limits) to 22.5 °C plus VSToffset, which the minimum and the maximum do not bound (finding
  B5-3). Since 2027-01-01, where that temperature is not between the setpoints of the zone, the program
  ``ApplyLimitsVST_<zone>``, which RunACCIS_<zone> runs after SetVST, sets it to the middle of both, plus
  VSToffset, as that of the static setpoints (:func:`ventilation_program_lines`): with a comfort temperature above the
  cooling setpoint, as in 2,928 hours of a year in Seville with INT EN16798, category 2, and a maximum of 26 °C, the
  windows were closed in all but 18 of them at most. In the hours without cooling, whose cooling setpoint is 50 °C, it
  is 2.5 °C above the heating setpoint instead of that middle. The zones with the limiter of the drift have that
  program too (:mod:`accim.sim.ems.drift_limiter`). The minimum only bounds the heating setpoint and the maximum the
  cooling setpoint: with a minimum above the cooling setpoint of the comfort model (or a maximum below its heating
  setpoint), the heating setpoint is above the cooling setpoint; a minimum not lower than the maximum raises a
  ValueError (and so does a maximum less than twice the tolerance above the minimum, where the tolerance is known: the
  setpoints of the thermostats on them would cross, :func:`check_setpoint_limits`), and, given
  the weather file of the simulations, :func:`warn_crossed_setpoint_limits` warns of the zones whose minimum, as the
  thermostat gets it (plus the tolerance, :func:`thermostat_limits`), is at or above the cooling setpoint of their
  comfort model, or whose maximum is at or below its heating setpoint, in some timestep of the run period (with the
  setpoints of :func:`accim.sim.preview.compute_setpoints`; decision 19 of the review of 1.2.0, which replaced a
  comparison with the applicability limits of the outdoor metric, ACSTaul and AHSTall, which are not setpoints) or,
  without the weather file too, in the zone sizing calculations (2026-12-29), in the design days that the model
  simulates or in the warm-up days of its run period (2027-01-01): EnergyPlus stops with them. Only the zones with a
  minimum or a maximum have the program and the inputs, so the output IDFs without them do not change.
  During the development of 1.2.0, the arguments were ``heating_setpoint_floor`` and ``cooling_setpoint_ceiling``
  (the inputs ``AHSTfloor`` and ``ACSTceil``), names that could be read as a physical floor (decision 8 of block F,
  task H1 of the review of 1.2.0): the old names of the arguments keep working with a DeprecationWarning
  (:data:`accim.sim.arguments.DEPRECATED_ARGUMENT_NAMES`), and the models with the old inputs must be made again.
- ``report_hours_below``: the occupied hours with the operative temperature below each of some temperatures, the EMS
  outputs ``HoursBelow_<T>_<zone>`` (the program ``CountHoursBelow_<zone>``, which RunACCIS_<zone> runs after
  CountHoursNoApp_<zone>): in each timestep, the length of the timestep if the zone has occupants and its operative
  temperature is below T, and 0 otherwise. As in the other hour counters of the ACCIS, the EMS reads at the beginning of
  the timestep the occupants of the timestep and the operative temperature of the previous one.

The setpoints based on the PMV (:mod:`accim.sim.pmv_index`) have neither minimum nor maximum (decision D5 of the brief
of 1.2.0): their thermostats have setpoints of the PMV, not of the temperature.
"""

import numbers
import warnings
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from accim._stack_level import find_stack_level
from accim.sim.ems.erl import format_number
from accim.sim.ems.setpoint_lines import ROUNDING

__all__ = [
    'HOURS_BELOW_PREFIX',
    'HOURS_BELOW_PROGRAM_PREFIX',
    'INPUTS',
    'NO_COOLING_SETPOINT',
    'PROGRAM_PREFIX',
    'VENTILATION_ABOVE_HEATING',
    'VENTILATION_PROGRAM_PREFIX',
    'check_hours_below',
    'check_setpoint_limits',
    'has_setpoint_limits',
    'hours_below_lines',
    'hours_below_variable',
    'limit_program_lines',
    'remove_hours_below',
    'set_hours_below_code',
    'set_setpoint_limits_code',
    'thermostat_limits',
    'ventilation_program_lines',
    'warn_crossed_setpoint_limits',
    'zone_limits',
]

#: The inputs of the minimum heating setpoint and the maximum cooling setpoint (SetInputData_<zone>)
INPUTS = ('AHSTmin', 'ACSTmax')
#: The program of the setpoint limits of each zone is this prefix and the name of the zone
PROGRAM_PREFIX = 'ApplySetpointLimits_'
#: In mixed mode, the program that keeps the ventilation setpoint of each zone with a minimum, a maximum or the limiter
#: of the drift between its setpoints is this prefix and the name of the zone
VENTILATION_PROGRAM_PREFIX = 'ApplyLimitsVST_'
#: The program of mixed mode that sets the ventilation setpoint, after which ApplyLimitsVST_<zone> runs
_VENTILATION_SETPOINT_PROGRAM = 'SetVST'
#: The cooling setpoint (°C) from which ApplyLimitsVST_<zone> takes a zone for one that is not cooled: that of the
#: static setpoints without cooling is 50 °C
NO_COOLING_SETPOINT = 45
#: How much the ventilation setpoint that it gives those zones is above their heating setpoint (°C): SetVST gives
#: 22.5 °C to those static setpoints, whose heating setpoint is 20 °C
VENTILATION_ABOVE_HEATING = 2.5
#: The program of the hours below some temperatures of each zone
HOURS_BELOW_PROGRAM_PREFIX = 'CountHoursBelow_'
#: The EMS variables (and outputs) of the hours below a temperature T of a zone are HoursBelow_<T>_<zone>
HOURS_BELOW_PREFIX = 'HoursBelow_'
_RUN_PREFIX = 'run '
#: What EnergyPlus does with crossed setpoints ('Effective heating set-point higher than effective cooling set-point')
_CROSSED = ('its heating setpoint is then at or above its cooling setpoint, and EnergyPlus stops with a heating '
            'setpoint above the cooling one')
#: How much the temperature of a design day is below its maximum at the end of each of its hours, as a part of its daily
#: range, with the profile that EnergyPlus gives it by default (Input Output Reference, SizingPeriod:DesignDay,
#: DefaultMultipliers: those of the ASHRAE Handbook of Fundamentals of 2009, which a simulation of its design days also
#: gives, interpolated in the timesteps)
_DESIGN_DAY_HOURS = (0.88, 0.92, 0.95, 0.98, 1.0, 0.98, 0.91, 0.74, 0.55, 0.38, 0.23, 0.13, 0.05, 0.0, 0.0, 0.06, 0.14,
                     0.24, 0.39, 0.50, 0.59, 0.68, 0.75, 0.82)


def check_setpoint_limits(minimum: Any, maximum: Any, where: str = '', setpoint_tolerance: Any = None) -> None:
    """Check a minimum heating setpoint and a maximum cooling setpoint: numbers (in °C) or None, the minimum lower than
    the maximum and, given the tolerance of the setpoints, at least twice the tolerance between them: the thermostats
    get the minimum plus the tolerance and the maximum minus it (finding A19 of the self-audit of 2026-11-11), so their
    setpoints would cross (the heating one above the cooling one) where both bound them, as with a window of the
    limiter of the drift narrower than twice the tolerance
    (:func:`accim.sim.ems.drift_limiter.check_window_width`). With exactly twice the tolerance, they also cross if the
    decimals are not exact in binary: with 20 and 20.2 °C and 0.1 K, 20.1 and 20.099999999999998 °C, and EnergyPlus
    stops (since 2027-01-01, with the sums of the EMS; 21 and 21.5 °C with 0.25 K do not cross).

    :param where: The zone, for the messages.
    :param setpoint_tolerance: The tolerance of the setpoints of the zone (K), or None not to check it.
    :raises ValueError: If they are not valid.
    """
    suffix = f' (zone {where!r})' if where else ''
    for name, value in (('heating_setpoint_minimum', minimum), ('cooling_setpoint_maximum', maximum)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, numbers.Real)):
            raise ValueError(f'{name} must be a number (°C) or None{suffix}, not {value!r}.')
    if minimum is not None and maximum is not None and not minimum < maximum:
        raise ValueError(f'heating_setpoint_minimum ({minimum}) must be lower than cooling_setpoint_maximum '
                         f'({maximum}){suffix}.')
    if minimum is not None and maximum is not None and setpoint_tolerance is not None:
        tolerance = abs(float(setpoint_tolerance))
        # The sums of the EMS (AHSTmin+AHSTtol and ACSTmax+ACSTtol)
        heating, cooling = float(minimum) + tolerance, float(maximum) - tolerance
        if heating > cooling:
            # (1e-9: 20.2 - 20 is 0.1999999999999993)
            exactly_twice = float(maximum) - float(minimum) > 2 * tolerance - 1e-9
            (least, both) = ('more than', f' ({heating} and {cooling} °C)') if exactly_twice else ('at least', '')
            raise ValueError(f'cooling_setpoint_maximum ({maximum}) must be {least} twice the tolerance of the '
                             f'setpoints ({tolerance:g} K) above heating_setpoint_minimum ({minimum}){suffix}: the '
                             f'thermostats get the minimum plus the tolerance and the maximum minus it{both}, so their '
                             f'setpoints cross where both bound them.')


def check_hours_below(thresholds: Any) -> List[float]:
    """Check the temperatures of ``report_hours_below``: a list of different numbers (°C), or None (or an empty list)
    for none.

    :return: The temperatures (an empty list for none).
    :raises ValueError: If they are not valid.
    """
    if thresholds is None:
        return []
    if isinstance(thresholds, numbers.Real) and not isinstance(thresholds, bool):
        thresholds = [thresholds]
    values = list(thresholds) if isinstance(thresholds, (list, tuple, set)) else None
    if values is None or any(isinstance(v, bool) or not isinstance(v, numbers.Real) for v in values):
        raise ValueError(f'report_hours_below must be a list of temperatures (°C), such as [18, 17, 16], or None, '
                         f'not {thresholds!r}.')
    names = [hours_below_variable(value, '') for value in values]
    if len(set(names)) != len(names):
        raise ValueError(f'report_hours_below has repeated temperatures: {values}.')
    return values


def hours_below_variable(threshold: float, zone: str) -> str:
    """The EMS variable (and output) of the occupied hours of a zone below a temperature: ``HoursBelow_18_<zone>``,
    and ``HoursBelow_17p5_<zone>`` for 17.5 (the names of the EMS cannot have dots)."""
    if float(threshold) == int(threshold):
        text = str(int(threshold))
    else:
        text = repr(float(threshold)).replace('.', 'p')
    return f"{HOURS_BELOW_PREFIX}{text.replace('-', 'm')}_{zone}"


def limit_program_lines(minimum: bool, maximum: bool, limiter: bool = False) -> List[str]:
    """The lines of the program ApplySetpointLimits_<zone> (run after SetASTnoTol): the minimum heating setpoint
    and the maximum cooling setpoint (those of the zone) plus the tolerance of the setpoints of the zone on the
    setpoints with the tolerance, which the thermostats get (AHSTmin + AHSTtol and ACSTmax + ACSTtol: finding A19 of
    the self-audit of 2026-11-11, decided on 2026-11-12), the rounding of the setpoints, those values as the rounded
    setpoints when they bound them (the rounding is strict, so the maximum would otherwise be one step of SetpointAcc
    below it, and a minimum whose product by SetpointAcc is not exact in binary, such as 19.1 °C with an accuracy of
    100, one step above it: finding B5-2 of the review of 1.2.0), and the minimum and the maximum themselves on the
    setpoints without the tolerance (the comfort band of the hour counters: finding B5-1).

    :param limiter: Whether the zone has the limiter of the drift (:mod:`accim.sim.ems.drift_limiter`), which can leave
        the same temperature for both setpoints: they stay the same after the rounding, which would take the heating one
        up and the cooling one down.
    """
    lines: List[str] = []
    if minimum:
        lines += ['if AHST < AHSTmin+AHSTtol', 'set AHST = AHSTmin+AHSTtol', 'endif']
    if maximum:
        lines += ['if ACST > ACSTmax+ACSTtol', 'set ACST = ACSTmax+ACSTtol', 'endif']
    lines += list(ROUNDING)
    if minimum:
        lines += ['if AHST <= AHSTmin+AHSTtol', 'set roundedAHST = AHSTmin+AHSTtol', 'endif']
    if maximum:
        lines += ['if ACST >= ACSTmax+ACSTtol', 'set roundedACST = ACSTmax+ACSTtol', 'endif']
    if limiter:
        lines += ['if (AHST <= ACST) && (roundedAHST > roundedACST)', 'set roundedAHST = (AHST+ACST)/2',
                  'set roundedACST = roundedAHST', 'endif']
    if minimum:
        lines += ['if AHSTnoTol < AHSTmin', 'set AHSTnoTol = AHSTmin', 'endif']
    if maximum:
        lines += ['if ACSTnoTol > ACSTmax', 'set ACSTnoTol = ACSTmax', 'endif']
    return lines


def ventilation_program_lines() -> List[str]:
    """The lines of the program ApplyLimitsVST_<zone> of mixed mode (run after SetVST), which each zone with a minimum
    or a maximum has, and each one with the limiter of the drift (:mod:`accim.sim.ems.drift_limiter`): where the
    temperature above which the windows open, without its offset, is not between the setpoints of the thermostat, it is
    the middle of both, as that of the static setpoints (decision of the author of 2026-12-28) and that of the hooks
    (:func:`accim.sim.ems.hook_setpoints.ventilation_program_lines`). Without it, the windows almost never open with a
    comfort temperature above the maximum, and they open below the heating setpoint with one below the minimum. The
    ventilation controls 1 and 3 begin with the heating setpoint itself.

    The middle would keep the windows closed in the hours without cooling, those of the comfort mode 1 of INT EN16798
    and INT ASHRAE55 out of their limits from 7 to 15 h: with a minimum of 23 °C and no maximum, up to 36.6 °C, and in
    January in Seville the zones got to 35.3 °C. Where the cooling setpoint is :data:`NO_COOLING_SETPOINT` or more, the
    ventilation setpoint is thus the heating setpoint plus :data:`VENTILATION_ABOVE_HEATING`."""
    return ['if (VentCtrl <> 1) && (VentCtrl <> 3)',
            'if (VST-VSToffset >= roundedACST) || (VST-VSToffset <= roundedAHST)',
            f'if roundedACST < {NO_COOLING_SETPOINT}',
            'set VST = (roundedACST+roundedAHST)/2+VSToffset',
            'else',
            f'set VST = roundedAHST+{VENTILATION_ABOVE_HEATING}+VSToffset',
            'endif', 'endif', 'endif']


def hours_below_lines(zone: str, thresholds: Sequence[float]) -> List[str]:
    """The lines of the program CountHoursBelow_<zone>: the occupied hours below each temperature."""
    names = [(threshold, hours_below_variable(threshold, zone)) for threshold in thresholds]
    lines = [f'if Occ_count_{zone} > 0']
    for threshold, name in names:
        lines += [f'if {zone}_OpT < {_number(threshold)}', f'set {name} = 1*ZoneTimeStep', 'else', f'set {name} = 0',
                  'endif']
    lines.append('else')
    lines += [f'set {name} = 0' for _, name in names]
    lines.append('endif')
    return lines


def _number(value: float) -> str:
    return format_number(value)


def _program_lines(program) -> List[str]:
    return [str(value).strip() for value in program.fieldvalues[2:]]


def _insert_run_line(idf, zone: str, line: str, after: str, move: bool = False) -> None:
    """Make RunACCIS_<zone> run a program right after another one (that it runs); with ``move``, a line that it
    has somewhere else is moved there."""
    from accim.sim.ems.inputs import RUN_PROGRAM_PREFIX
    from accim.sim.ems.programs import set_program_lines

    run_program = idf.getobject('EnergyManagementSystem:Program', f'{RUN_PROGRAM_PREFIX}{zone}')
    if run_program is None:
        return
    lines = _program_lines(run_program)
    if line in lines:
        position = lines.index(line)
        if not move or (position and lines[position - 1].lower() == after.lower()):
            return
        lines = [existing for existing in lines if existing != line]
    index = next((n + 1 for n, existing in enumerate(lines) if existing.lower() == after.lower()), None)
    if index is None:
        raise ValueError(f'The program {RUN_PROGRAM_PREFIX}{zone} does not run {after.split(" ", 1)[1]}.')
    set_program_lines(run_program, lines[:index] + [line] + lines[index:])


def _after_setpoints(idf, zone: str) -> str:
    """The line of RunACCIS_<zone> after which ApplySetpointLimits_<zone> runs: that of SetASTnoTol, which runs after
    SetAST and after the program that gives the setpoints of a hook to the zone (:mod:`accim.sim.ems.hook_setpoints`,
    if it has one), so that the minimum and maximum also bound the setpoints of the hook and those without the
    tolerance."""
    return 'run SetASTnoTol'


def _remove_run_line(idf, zone: str, line: str) -> None:
    from accim.sim.ems.inputs import RUN_PROGRAM_PREFIX
    from accim.sim.ems.programs import set_program_lines

    run_program = idf.getobject('EnergyManagementSystem:Program', f'{RUN_PROGRAM_PREFIX}{zone}')
    if run_program is not None:
        lines = _program_lines(run_program)
        if line in lines:
            set_program_lines(run_program, [existing for existing in lines if existing != line])


def _declared(idf) -> set:
    return {str(name).strip().upper() for g in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
            for name in g.fieldvalues[1:] if str(name).strip()}


def has_setpoint_limits(idf) -> bool:
    """True if a zone of the model has a minimum heating setpoint or a maximum cooling setpoint."""
    return any(p.Name.upper().startswith(PROGRAM_PREFIX.upper())
               for p in idf.idfobjects['EnergyManagementSystem:Program'])


def set_setpoint_limits_code(idf) -> None:
    """Write the programs ApplySetpointLimits_<zone> of the zones of a model (of accim 1.0.0 or later) with the inputs
    ``AHSTmin`` or ``ACSTmax`` in their programs SetInputData_<zone>, with the lines of the inputs that they have
    (and the line that runs them in RunACCIS_<zone>, right after SetASTnoTol), and remove those of the other zones; the
    EMS global variables AHSTmin and ACSTmax are declared if a zone has them. In mixed mode (a model with the program
    SetVST), also the programs ApplyLimitsVST_<zone> of those zones and of those with the limiter of the drift, which
    run after SetVST."""
    from accim.sim.ems.drift_limiter import DRIFT_MODES
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.ems.programs import add_program, set_program_lines

    any_limits = False
    mixed_mode = idf.getobject('EnergyManagementSystem:Program', _VENTILATION_SETPOINT_PROGRAM) is not None
    for zone, program in input_programs(idf).items():
        inputs = read_inputs(program)
        minimum, maximum = (name in inputs for name in INPUTS)
        limited = minimum or maximum
        any_limits = any_limits or limited
        # (a study can give a zone DriftMode 0, none)
        limiter = inputs.get('DriftMode') in DRIFT_MODES.values()
        ventilation = mixed_mode and (limited or limiter)
        for prefix, lines, after in (
                (PROGRAM_PREFIX, limit_program_lines(minimum, maximum, limiter) if limited else None,
                 _after_setpoints(idf, zone)),
                (VENTILATION_PROGRAM_PREFIX, ventilation_program_lines() if ventilation else None,
                 f'{_RUN_PREFIX}{_VENTILATION_SETPOINT_PROGRAM}')):
            name = f'{prefix}{zone}'
            run_line = f'{_RUN_PREFIX}{name}'
            existing = idf.getobject('EnergyManagementSystem:Program', name)
            if lines is None:
                if existing is not None:
                    idf.removeidfobject(existing)
                _remove_run_line(idf, zone, run_line)
                continue
            if existing is None:
                add_program(idf, name, lines)
            elif _program_lines(existing) != lines:
                set_program_lines(existing, lines)
            # The programs of the limits of accim 1.2.0 before its finding B5-1 ran right after SetAST: they are moved
            _insert_run_line(idf, zone, run_line, after, move=prefix == PROGRAM_PREFIX)
    variables = [g for g in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                 if [str(v).strip() for v in g.fieldvalues[1:] if str(v).strip()] == list(INPUTS)]
    if any_limits and not variables and not set(INPUTS) <= _declared(idf):
        idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                         **{f'Erl_Variable_{n}_Name': name for n, name in enumerate(INPUTS, start=1)})
    elif not any_limits:
        for variable in variables:
            idf.removeidfobject(variable)


def set_hours_below_code(idf, thresholds: Iterable[float], frequencies: Sequence[str] = ()) -> None:
    """Add to a model with the ACCIS (of accim 1.0.0 or later) the occupied hours of each zone below some temperatures
    (``report_hours_below``): the program CountHoursBelow_<zone> (run by RunACCIS_<zone> after CountHoursNoApp_<zone>),
    the EMS global variables and the EMS output variables ``HoursBelow_<T>_<zone>`` (summed, in hours), with
    Output:Variable objects at the frequencies given. Without temperatures, nothing is added.

    :param thresholds: The temperatures (°C).
    :param frequencies: The reporting frequencies of their Output:Variable objects ('Hourly'...); none by default (the
        standard outputs of AddAccis add those of all the EMS output variables).
    :raises ValueError: If the temperatures are not valid, or the model has them already.
    """
    from accim.sim.ems.inputs import input_programs
    from accim.sim.ems.programs import add_program

    thresholds = check_hours_below(list(thresholds))
    if not thresholds:
        return
    zones = list(input_programs(idf))
    if any(idf.getobject('EnergyManagementSystem:Program', f'{HOURS_BELOW_PROGRAM_PREFIX}{zone}') is not None
           for zone in zones):
        raise ValueError('The model already has the hours below some temperatures (programs CountHoursBelow_<zone>).')
    declared = _declared(idf)
    for zone in zones:
        names = [hours_below_variable(threshold, zone) for threshold in thresholds]
        add_program(idf, f'{HOURS_BELOW_PROGRAM_PREFIX}{zone}', hours_below_lines(zone, thresholds))
        _insert_run_line(idf, zone, f'{_RUN_PREFIX}{HOURS_BELOW_PROGRAM_PREFIX}{zone}', f'run CountHoursNoApp_{zone}')
        new = [name for name in names if name.upper() not in declared]
        if new:
            idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                             **{f'Erl_Variable_{n}_Name': name for n, name in enumerate(new, start=1)})
        for name in names:
            idf.newidfobject('EnergyManagementSystem:OutputVariable', Name=name, EMS_Variable_Name=name,
                             Type_of_Data_in_Variable='Summed', Update_Frequency='ZoneTimestep', Units='H')
            for frequency in frequencies:
                idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name,
                                 Reporting_Frequency=frequency, Schedule_Name='')


def remove_hours_below(idf) -> bool:
    """Take away from a model the hours below some temperatures of :func:`set_hours_below_code`: their programs (and
    the lines that run them), their EMS global variables and their outputs (with the Output:Variable objects that
    request them).

    :return: True if it had them.
    """
    from accim.sim.ems.objects import remove_ems_objects

    prefix, output_prefix = HOURS_BELOW_PROGRAM_PREFIX.upper(), HOURS_BELOW_PREFIX.upper()
    programs = [str(p.Name) for p in idf.idfobjects['EnergyManagementSystem:Program']
                if str(p.Name).upper().startswith(prefix)]
    if not programs:
        return False
    # The name of each output is that of its variable, HoursBelow_<T>_<zone>
    names = [str(o.Name) for o in idf.idfobjects['EnergyManagementSystem:OutputVariable']
             if str(o.Name).upper().startswith(output_prefix)]
    remove_ems_objects(idf, programs, names, names)
    return True


def zone_limits(idf) -> Dict[str, Dict[str, Optional[float]]]:
    """The minimum and maximum of each zone of a model: ``{zone: {'AHSTmin': ..., 'ACSTmax': ...}}`` (None if the
    zone has none)."""
    from accim.sim.ems.inputs import input_programs, read_inputs

    return {zone: {name: read_inputs(program).get(name) for name in INPUTS}
            for zone, program in input_programs(idf).items()}


def _run_period(idf) -> Optional[Tuple[str, int]]:
    """The first day of the first RunPeriod of a model ('dd/mm') and the number of its days, with those of the next
    years if it goes on in them, and without 29 February, as :func:`accim.sim.preview.compute_setpoints` counts them; or
    None if the model has no RunPeriod."""
    from accim.sim.results_size import _leap_days, _period

    run_periods = idf.idfobjects['RunPeriod']
    if not run_periods:
        return None
    run_period = run_periods[0]
    days = _period(run_period, with_years=True).days - _leap_days(run_period)
    return f'{int(run_period.Begin_Day_of_Month):02d}/{int(run_period.Begin_Month):02d}', days


def _days(count: int) -> str:
    return f'{count} day' if count == 1 else f'{count} days'


def thermostat_limits(minimum: Optional[float], maximum: Optional[float], heating_tolerance: Any = 0,
                      cooling_tolerance: Any = 0) -> Tuple[Optional[float], Optional[float]]:
    """The setpoints that the thermostats of a zone get where its minimum heating setpoint and its maximum cooling
    setpoint bound them: the minimum plus the tolerance of the heating setpoint (``AHSTtol``) and the maximum plus that
    of the cooling setpoint (``ACSTtol``, the negative of the tolerance), as the program ApplySetpointLimits_<zone>
    sets them (:func:`limit_program_lines`; finding A19 of the self-audit of 2026-11-11); None without a limit.

    :param heating_tolerance: The input ``AHSTtol`` of the zone (0 if it is not a number).
    :param cooling_tolerance: The input ``ACSTtol`` of the zone (0 if it is not a number).
    """
    def bound(limit, tolerance):
        if limit is None:
            return None
        if isinstance(tolerance, bool) or not isinstance(tolerance, numbers.Real):
            tolerance = 0
        return float(limit) + float(tolerance)

    return bound(minimum, heating_tolerance), bound(maximum, cooling_tolerance)


def _crossing_message(zone: str, minimum: Optional[float], maximum: Optional[float], setpoints,
                      timesteps_per_hour: int, epw, heating_tolerance: Any = 0,
                      cooling_tolerance: Any = 0) -> Optional[str]:
    """The warning of a zone whose minimum heating setpoint, as its thermostat gets it (with the tolerance,
    :func:`thermostat_limits`), is at or above the cooling setpoint of its comfort model, or whose maximum cooling
    setpoint is at or below its heating setpoint, in some timestep of ``setpoints`` (those of
    :func:`accim.sim.preview.compute_setpoints` by timestep), or None if they do not cross."""
    import os

    import pandas as pd

    # The day of each timestep (the datetime is the end of the timestep, 24:00 for the last one of the day)
    days = (setpoints['datetime'] - pd.Timedelta(minutes=60 / timesteps_per_hour)).dt.normalize()
    heating, cooling = thermostat_limits(minimum, maximum, heating_tolerance, cooling_tolerance)
    parts = []
    for limit, thermostat, column, crossed_of, text in (
            (minimum, heating, 'ACST', lambda values: values <= heating, 'its minimum heating setpoint ({limit}) is at '
             'or above the cooling setpoint of its comfort model (as low as {extreme} °C)'),
            (maximum, cooling, 'AHST', lambda values: values >= cooling, 'its maximum cooling setpoint ({limit}) is at '
             'or below the heating setpoint of its comfort model (as high as {extreme} °C)')):
        if limit is None:
            continue
        values = setpoints[column].to_numpy(dtype=float)
        crossed = crossed_of(values)
        if not crossed.any():
            continue
        crossed_days = days[crossed]
        extreme = values[crossed].min() if column == 'ACST' else values[crossed].max()
        parts.append(f'{text.format(limit=_limit_text(limit, thermostat), extreme=_number(extreme))} on '
                     f'{_days(crossed_days.nunique())}, the first {crossed_days.iloc[0]:%d/%m}')
    if not parts:
        return None
    return (f'In the zone {zone}, with the weather file {os.path.basename(str(epw))}, {"; and ".join(parts)}: '
            f'{_CROSSED}.')


def _limit_text(limit: float, thermostat: float) -> str:
    """A minimum or a maximum in the warnings, and the setpoint of the thermostat on it if the tolerance changes it."""
    if thermostat == limit:
        return f'{_number(limit)} °C'
    return f'{_number(limit)} °C, {_number(round(thermostat, 10))} °C in its thermostat with the tolerance'


def _design_days(idf, timesteps_per_hour: Optional[int] = None,
                 simulated: bool = False) -> List[Tuple[str, int, int, Optional[float]]]:
    """The name, the month, the day and the mean outdoor temperature of the design days of a model
    (SizingPeriod:DesignDay): that of the profile that EnergyPlus gives them by default, or None if a schedule gives
    another one.

    :param timesteps_per_hour: Those of the model, to have the temperature of the first timestep of each design day
        instead of its mean. The EMS takes it for the mean on the first of the days in which EnergyPlus repeats the
        design day (:mod:`accim.sim.ems.design_day_mean`). Only the design days with a known profile and a daily range,
        with a text in their names that says it.
    :param simulated: True for what EnergyPlus takes for that mean when it simulates the design days after the sizing
        calculations: the middle of their maximum and minimum temperatures.
    """
    below_maximum = 0.5 if simulated else sum(_DESIGN_DAY_HOURS) / len(_DESIGN_DAY_HOURS)
    if timesteps_per_hour:
        # Between the last hour of the day (the previous one is the same design day) and the first one
        below_maximum = _DESIGN_DAY_HOURS[-1] + (_DESIGN_DAY_HOURS[0] - _DESIGN_DAY_HOURS[-1]) / timesteps_per_hour
    design_days = []
    for design_day in idf.idfobjects['SizingPeriod:DesignDay']:
        try:
            month, day = int(float(design_day.Month)), int(float(design_day.Day_of_Month))
            maximum = float(design_day.Maximum_DryBulb_Temperature)
            daily_range = float(design_day.Daily_DryBulb_Temperature_Range or 0)
        except (TypeError, ValueError):  # Without a date or a maximum, EnergyPlus does not run it
            continue
        profile = str(design_day.DryBulb_Temperature_Range_Modifier_Type).strip().upper()
        mean = maximum - below_maximum * daily_range if profile in ('', 'DEFAULTMULTIPLIERS') else None
        name = str(design_day.Name)
        if timesteps_per_hour:
            if mean is None or not daily_range:
                continue
            name += ' (the first of the days in which it is repeated, with the temperature of its first timestep)'
        design_days.append((name, month, day, mean))
    return design_days


def _sizing_setpoints(zone: str, programs: Mapping[str, Sequence[str]], sensors: Iterable[str],
                      design_days: Sequence[Tuple[str, int, int, Optional[float]]],
                      environment: bool = False) -> List[Tuple[str, float, float]]:
    """The setpoints that the comfort model of a zone gives in the zone sizing calculations of EnergyPlus: the name of
    each design day, its lowest cooling setpoint and its highest heating setpoint (with the tolerance, rounded).

    The EMS programs of the model that RunACCIS_<zone> runs until SetAST run with the Erl interpreter of accim
    (:mod:`accim.sim.ems.erl`) as in those calculations: the mean outdoor temperatures that they read are those of
    ``design_days``, or 0 °C in the models whose systems are not sized with them
    (:mod:`accim.sim.ems.design_day_mean`) and in those of accim 1.0 and 1.1; the other sensors are 0. The design days
    whose mean is not known are left out, unless it does not change the setpoints.

    :param programs: The lines of the EMS programs and subroutines of the model, by name in upper case.
    :param sensors: The names of its EMS sensors.
    :param design_days: Those of :func:`_design_days`.
    :param environment: True for the days that EnergyPlus simulates after those calculations, each one in an environment
        of its own: the running means that it gives the EMS are 0 °C in the warm-up days and in the first timestep, and
        then the temperature of ``design_days`` for that of ASHRAE 55 (PMOT) and 0.8 of it for that of CEN 15251
        (RMOT), as EnergyPlus 25.1 gives them on a design day.
    """
    from datetime import date

    from accim.sim.ems.design_day_mean import PROGRAM as DESIGN_DAY_PROGRAM
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
    from accim.sim.ems.inputs import RUN_PROGRAM_PREFIX
    from accim.sim.ems.outdoor_metric import INIT_PROGRAM as METRIC_INIT_PROGRAM, PROGRAM as METRIC_PROGRAM
    from accim.sim.preview import SETPOINT_EMS_VARIABLES

    # The programs of the beginning of an environment
    begin = [name.upper() for name in ('InitASTvariables', METRIC_INIT_PROGRAM)
             if environment and name.upper() in programs]
    order = [name.upper() for name in (DESIGN_DAY_PROGRAM, METRIC_PROGRAM) if name.upper() in programs]
    for line in programs[f'{RUN_PROGRAM_PREFIX}{zone}'.upper()]:
        words = line.upper().split()
        if len(words) == 2 and words[0] == 'RUN':
            order.append(words[1])
            if words[1] == 'SETAST':
                break
    # Those programs, and the ones that they run
    needed, pending = {}, begin + order
    while pending:
        name = pending.pop()
        if name not in needed:
            needed[name] = programs[name]
            pending += [words[1] for words in (line.upper().split() for line in programs[name])
                        if len(words) == 2 and words[0] == 'RUN']
    names = {name.upper() for name in set().union(*variables_in_programs(needed).values())}

    def setpoints(month: int, day: int, mean: float) -> Optional[Tuple[float, float]]:
        erl = ErlProgramSet(needed, global_variables=names)
        # An error of an expression does not stop EnergyPlus in the sizing
        erl.strict = False
        for name in sensors:
            erl.set(name, 0)
        for program in begin:
            erl.run(program)
        cooling, heating = [], []
        day_of_year = date(2023, month, min(day, 28) if month == 2 else day).timetuple().tm_yday
        # (RMOT and PMOT are 0 in the sizing calculations, or what the program SetDesignDayMean gives them)
        for warm_up, running_mean in ((1, 0), (0, mean)) if environment else ((1, None),):
            if running_mean is not None:
                erl.set('PMOT', running_mean)
                erl.set('RMOT', 0.8 * running_mean)
            for hour in range(1, 25 if 'CURRENTTIME' in names else 2):
                for name, value in (('DayOfYear', day_of_year), ('Month', month), ('DayOfMonth', day),
                                    ('Hour', hour - 1), ('ZoneTimeStep', 1), ('Minute', 60), ('CurrentTime', hour),
                                    ('OutT', mean), ('CurrentEnvironment', 1), ('WarmupFlag', warm_up)):
                    erl.set(name, value)
                for program in order:
                    erl.run(program)
                cooling.append(erl.get(SETPOINT_EMS_VARIABLES['ACST']))
                heating.append(erl.get(SETPOINT_EMS_VARIABLES['AHST']))
        return None if None in cooling or None in heating else (min(cooling), max(heating))

    result = []
    for design_day, month, day, mean in design_days:
        found = {setpoints(month, day, value) for value in ((mean,) if mean is not None else (0, 10, 20, 30, 40))}
        if len(found) == 1 and None not in found:
            result.append((design_day, *found.pop()))
    return result


def _sizing_crossing_message(zone: str, minimum: Optional[float], maximum: Optional[float],
                             setpoints: Sequence[Tuple[str, float, float]], heating_tolerance: Any = 0,
                             cooling_tolerance: Any = 0, when: str = 'when EnergyPlus sizes the HVAC systems',
                             where: str = 'on the design day {}') -> Optional[str]:
    """The warning of a zone whose minimum heating setpoint or maximum cooling setpoint crosses the setpoints of its
    comfort model (:func:`_crossing_message`) in the zone sizing calculations of EnergyPlus, with those of
    :func:`_sizing_setpoints`, or None if they do not cross.

    :param when: What EnergyPlus does then.
    :param where: The day of the crossing, with the name of the design day in {}.
    """
    heating, cooling = thermostat_limits(minimum, maximum, heating_tolerance, cooling_tolerance)
    parts = []
    if minimum is not None:
        crossed = [(value, name) for name, value, _ in setpoints if value <= heating]
        if crossed:
            extreme, name = min(crossed)
            parts.append(f'its minimum heating setpoint ({_limit_text(minimum, heating)}) is at or above the cooling '
                         f'setpoint of its comfort model ({_number(extreme)} °C) {where.format(name)}')
    if maximum is not None:
        crossed = [(-value, name) for name, _, value in setpoints if value >= cooling]
        if crossed:
            extreme, name = min(crossed)
            parts.append(f'its maximum cooling setpoint ({_limit_text(maximum, cooling)}) is at or below the heating '
                         f'setpoint of its comfort model ({_number(-extreme)} °C) {where.format(name)}')
    if not parts:
        return None
    return f'In the zone {zone}, {when}, {"; and ".join(parts)}: {_CROSSED}.'


def _without_the_weather_file(idf, timesteps_per_hour: Optional[int],
                              period: Optional[Tuple[str, int]]) -> List[Tuple[str, str, list, bool, bool]]:
    """What EnergyPlus calculates or simulates whose setpoints do not depend on the weather file, for
    :func:`warn_crossed_setpoint_limits`: the two texts of the warning (:func:`_sizing_crossing_message`), the days,
    whether they are environments of their own (:func:`_sizing_setpoints`), and whether they are design days, on which
    the thermostats of the zones in natural ventilation have setpoints too."""
    from accim.sim.ems.outdoor_metric import reads_mid_range
    from accim.sim.results_size import _field, _yes

    controls = list(idf.idfobjects['SimulationControl'])

    def simulates(field):
        # (Yes is the default, and what EnergyPlus does without the object)
        return _yes(_field(controls[0], field) if controls else '', True)

    days = []
    # The zone sizing calculations, which every simulation begins with if the model has them
    if any(str(control.Do_Zone_Sizing_Calculation).strip().upper() == 'YES' for control in controls):
        # (without a Timestep object, EnergyPlus takes 6 timesteps per hour)
        days.append(('when EnergyPlus sizes the HVAC systems', 'on the design day {}',
                     _design_days(idf) + _design_days(idf, timesteps_per_hour or 6), False, True))
    # (a metric of the custom model reads the weather file on the date of these days)
    if not reads_mid_range(idf):
        if simulates('Run_Simulation_for_Sizing_Periods'):
            days.append(('when EnergyPlus simulates the design days of the model', 'on the design day {}',
                         _design_days(idf, simulated=True), True, True))
        if period is not None and simulates('Run_Simulation_for_Weather_File_Run_Periods'):
            day, month = (int(number) for number in period[0].split('/'))
            days.append(('when EnergyPlus simulates the run period of the model', 'in its warm-up days, whose mean '
                         'outdoor temperature is 0 °C for the EMS', [('', month, day, 0.0)], True, False))
    return [stage for stage in days if stage[2]]


def warn_crossed_setpoint_limits(idf, epw=None) -> List[str]:
    """Warn about the zones of a model whose minimum heating setpoint is at or above the cooling setpoint of their
    comfort model, or whose maximum cooling setpoint is at or below its heating setpoint, with the weather file of the
    simulations (decision 19 of the review of accim 1.2.0, option (ii): ``notes/decisions.md``, 2026-11-11), in the
    zone sizing calculations of EnergyPlus (2026-12-29), in the design days that it simulates, or in the warm-up days of
    the run period (2027-01-01).

    The minimum only bounds the heating setpoint and the maximum the cooling setpoint, so, where the heating setpoint
    of the thermostat on the minimum (the minimum plus the tolerance of the setpoints of the zone,
    :func:`thermostat_limits`: finding A19 of the self-audit of 2026-11-11, decided on 2026-11-12) is at or above the
    cooling setpoint of the comfort model of the zone (or the cooling setpoint of the thermostat on the maximum, the
    maximum minus the tolerance, at or below its heating setpoint), the heating setpoint of its thermostats is at or
    above their cooling setpoint, and EnergyPlus stops where it is above it ("Effective heating set-point higher than
    effective cooling set-point"). The setpoints of the comfort model of each zone with a minimum or a maximum are those
    of
    :func:`accim.sim.preview.compute_setpoints` with the arguments of the zone (its program SetInputData_<zone>, without
    the minimum and maximum; and the regimes of its program SelectCustomRegime_<zone> in the custom model) in each
    timestep of the weather file, with the timesteps per hour of the model, from the first day of its first RunPeriod
    to its last day, also in the next years if it goes on in them (since 2027-01-01: until then, to the end of the first
    one), and the outdoor metric of the custom model beginning as its programs begin: the setpoints that the
    thermostats get from the comfort model
    (``ACST`` and ``AHST``, with the tolerance, rounded), also in the first timestep of the run period, in which the EMS
    reads running means of 0, as in EnergyPlus (the setpoints of a running mean below the applicability limits). The
    warning of a zone gives the limit (and the setpoint of the thermostat on it, if the tolerance is not 0), the extreme
    setpoint of the comfort model with which it crosses, the number of days with a crossing and the first of them. A
    minimum not lower than the maximum is a ValueError (:func:`check_setpoint_limits`).

    The setpoints of the comfort models also cross in the zone sizing calculations of EnergyPlus, which do not depend on
    the weather file: the mean outdoor temperature is that of each design day of the model in them, or 0 °C if its
    systems are not sized with it (:func:`_sizing_setpoints`). EnergyPlus repeats each design day until the building
    converges, and on the first of those days the EMS does not know the mean yet: it takes the temperature of its first
    timestep, and the setpoints of that day are compared too (since 2027-01-01). The zones without a crossing in the run
    period, or all of them without the weather file (``epw`` None), have the warning of those calculations, if the
    model does them (``Do Zone Sizing Calculation`` of its SimulationControl). GB/T 50785 (4 and 5), for example, whose
    cooling setpoint is 20 °C (category I) or 18 °C (II) in the cold, stops EnergyPlus with a minimum of 20 or 18 °C if
    the mean of the winter design day is below about 10.5 °C (4) or 14 °C (5) in category I, or 4 °C (4) or 7.5 °C (5)
    in category II.

    And they cross in what EnergyPlus simulates afterwards, whatever the weather file is (since 2027-01-01). If the
    model simulates its design days (``Run Simulation for Sizing Periods`` of its SimulationControl, Yes by default, as
    in the models of OpenStudio), the running means that EnergyPlus gives the EMS are not those of the sizing: the
    middle of the maximum and minimum temperatures of the design day for that of ASHRAE 55, and 0.8 of it for that of
    CEN 15251 (31.7 °C instead of 0 °C, in a model with its own HVAC systems and a design day of 39.9 °C: a maximum that
    the run period of January never reached stopped EnergyPlus). And in the warm-up days of the run period both are
    0 °C, so a minimum above the cooling setpoint of the comfort model at 0 °C stops EnergyPlus in any climate. The
    thermostats of the zones in natural ventilation (HVAC mode 1) have setpoints on the design days only.

    The zones that :func:`accim.sim.preview.compute_setpoints` does not cover are left out with a
    debug message of the logger of this module: the zones whose setpoints a hook of the API backend gives
    (:mod:`accim.sim.ems.hook_setpoints`), the zones with the limiter of the drift of the setpoints
    (:mod:`accim.sim.ems.drift_limiter`, whose setpoints depend on the indoor temperature of the simulation), and those
    whose arguments compute_setpoints rejects (the conditions 'hvac_off' and 'hvac_on' of the regimes of the custom
    model, a weather file that is not of 365 days...); and so are all the zones of a model without a RunPeriod or a
    Timestep object, in the comparison with the weather file.

    :param idf: The model (eppy), with the ACCIS.
    :param epw: The path of the weather file of the simulations, or None.
    :return: The messages, which are also given as warnings (one for each zone at most).
    """
    import logging

    from accim.sim.ems.custom_regimes import PROGRAM_PREFIX as REGIME_PROGRAM_PREFIX, parse_regime_program
    from accim.sim.ems.drift_limiter import INPUTS as DRIFT_INPUTS
    from accim.sim.ems.hook_setpoints import hook_zones
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.ems.outdoor_metric import begins_with_weather_file

    zones = {}
    for zone, program in input_programs(idf).items():
        inputs = read_inputs(program)
        if any(inputs.get(name) is not None for name in INPUTS):
            zones[zone] = inputs
    if not zones:
        return []
    from accim.sim.energyplus_api.idf import read_ems
    from accim.sim.preview import compute_setpoints
    from accim.utils.verification import _compute_setpoints_arguments, _timesteps_per_hour

    logger = logging.getLogger(__name__)
    period = _run_period(idf)
    timesteps_per_hour = _timesteps_per_hour(idf, None)
    stages = _without_the_weather_file(idf, timesteps_per_hour, period)
    if epw is not None and (period is None or timesteps_per_hour is None):
        logger.debug('The minimum and maximum of the setpoints are not compared with the setpoints of the comfort '
                     'models: the model has no RunPeriod or no Timestep object.')
        epw = None
    start_date, number_of_days = period or (None, None)
    ems = read_ems(idf) if stages else None
    setpoints = {}
    hooked = {zone.upper() for zone in hook_zones(idf)}
    metric_start = 'epw' if begins_with_weather_file(idf) else 'pmot'
    mixed_mode = idf.getobject('EnergyManagementSystem:Program', _VENTILATION_SETPOINT_PROGRAM) is not None
    previews = {}
    messages = []
    for zone, inputs in zones.items():
        if zone.upper() in hooked:
            logger.debug('The minimum and maximum of the setpoints of the zone %s are not compared with the setpoints '
                         'of its comfort model: a hook of the API backend gives its setpoints.', zone)
            continue
        if any(name in inputs for name in DRIFT_INPUTS):
            logger.debug('The minimum and maximum of the setpoints of the zone %s are not compared with the setpoints '
                         'of its comfort model: the limiter of the drift of the setpoints changes them with the indoor '
                         'temperature of the simulation.', zone)
            continue
        limits = [inputs.get(name) for name in INPUTS]
        tolerances = inputs.get('AHSTtol', 0), inputs.get('ACSTtol', 0)
        regime_program = idf.getobject('EnergyManagementSystem:Program', f'{REGIME_PROGRAM_PREFIX}{zone}')
        message = None
        natural_ventilation = mixed_mode and inputs.get('HVACmode') == 1
        if epw is not None and not natural_ventilation:
            try:
                arguments = _compute_setpoints_arguments(inputs)
                for name in ('heating_setpoint_minimum', 'cooling_setpoint_maximum'):
                    arguments.pop(name, None)
                if regime_program is not None and arguments.get('comfort_standard') == 99:
                    arguments['custom_regimes'] = parse_regime_program(regime_program.fieldvalues[2:], zone)
                key = repr(sorted(arguments.items()))
                if key not in previews:
                    previews[key] = compute_setpoints(epw, timesteps_per_hour=timesteps_per_hour, start_date=start_date,
                                                      number_of_days=number_of_days, frequency='timestep',
                                                      outdoor_metric_start=metric_start, **arguments)
                message = _crossing_message(zone, *limits, previews[key], timesteps_per_hour, epw, *tolerances)
            except (ValueError, TypeError) as error:
                logger.debug('The minimum and maximum of the setpoints of the zone %s are not compared with the '
                             'setpoints of its comfort model: %s', zone, error)
        # The zones with the same inputs (and the same regimes) have the same setpoints
        regimes = [] if regime_program is None else regime_program.fieldvalues[2:]
        key = repr((sorted((name, value) for name, value in inputs.items() if name not in INPUTS),
                    [str(line).upper().replace(zone.upper(), '') for line in regimes]))
        for number, (when, where, days, environment, design_days) in enumerate(stages):
            if message is not None:
                break
            if natural_ventilation and not design_days:
                continue
            if (key, number) not in setpoints:
                setpoints[key, number] = _sizing_setpoints(zone, ems.programs, [sensor[0] for sensor in ems.sensors],
                                                           days, environment)
            message = _sizing_crossing_message(zone, *limits, setpoints[key, number], *tolerances, when, where)
        if message is not None:
            messages.append(message)
    for message in messages:
        warnings.warn(message, stacklevel=find_stack_level())
    return messages
