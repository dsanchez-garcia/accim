# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Neither heating nor cooling in a zone while its windows are open, in mixed mode (asked by the author on 2026-12-24;
``notes/decisions.md`` and ``DEVLOG.md``, the entries of that day).

In HVAC mode 2, the windows of an occupied zone open only if its HVAC system neither heated nor cooled in the previous
timestep. In the timesteps with the windows open, the program ApplyAST_<zone> writes no setpoints
(:data:`accim.sim.ems.program_lines.APPLY_AST_MIXED_MODE`): the thermostat of the zone keeps those of the last timestep
with the windows closed, which can be hours old. So the coil heats or cools with the windows open when the zone reaches
one of them, and the windows close in the next timestep, because the coil had load, even if the zone is well within the
setpoints of that moment. ``hvac_off_with_windows_open`` is an option of the ACCIS for each zone, which the zones
without it do not have (their programs, and so their output IDFs and their results, are those of before). It is of
``mixed_mode_control='default'`` (:mod:`accim.sim.ems.mixed_mode_control`): with 'rule' and 'trial_and_lock' the zones
have neither heating nor cooling while their windows are open whatever it says.

- False (the default): the programs of accim, as above.
- True (the input ``HVACoffVent`` = 1 of the program SetInputData_<zone>): in every timestep in which a window of the
  zone is open, its thermostat has the setpoints of a zone without occupants, 100 °C for cooling and -100 °C for
  heating, so its HVAC system neither heats nor cools; in the other timesteps in which it is occupied, those of the
  comfort standard, as always.

A window is open if the opening factor that accim gives it in the timestep (``<window>_VentOpenFact``) is above 0, so
the HVAC system is off with the windows open whatever opens them. With
ventilation controls 2 and 3 and a minimum opening factor of 0 (``min_opening_factor``), the windows that the program
of the zone has open are shut when the outdoor air is ``opening_factor_max_temp_diff`` cooler than the zone or more
(SetMyVOF_<window>): the zone then has the setpoints of the comfort standard, as with its windows closed.

The option does not change when the windows open or close (they may stay open longer, since the coil no longer closes
them), and each zone looks at its own windows only: a zone with its windows closed is heated and cooled although those
of another zone are open. It acts in HVAC mode 2 (in mode 1 the thermostats have no setpoints at all, and in mode 0 the
windows do not open), and on the design days the zones are air-conditioned with the windows closed, as without it.
What it takes away is the heating and the cooling, not the air flow: the fan of a VRF system of accim keeps running as
its schedules say. With the existing HVAC systems (``ex_mm``), it stops what follows the thermostat of the zone or its
setpoint schedules (the radiant systems too, with ``existing_hvac_radiant_setpoints``), not the equipment with setpoints
of its own.

What it costs: the windows open above the ventilation setpoint, but nothing closes them within a timestep, so in cold
weather a zone can cool below its heating setpoint before they close, which the heating prevented in part. The minimum
outdoor temperature (``min_outdoor_temp_offset``, whose default, 50 K below the heating setpoint, never acts) and a
lower ``min_opening_factor`` limit it.

Measured (a year in Seville of the model of the validation study, with ``tools/mixed_mode_rules.py``, whose rule
``off`` is this one as that script writes it): with the setpoints of the causal band, 19.0 h of cooling and 2.5 h of
heating with the windows open went to 0, and the electricity of the HVAC system was 1.2 % lower, with 0.2 h below the
heating limit, by 0.1 K at most; with those of the PMV, 3.2 h of cooling and 286 h of heating went to 0, and it was
8.2 % lower, with 244 h below the heating limit instead of 32 h, by 3.7 K at most.

It acts through the setpoint temperatures of the zone, which a thermal comfort (Fanger) thermostat does not follow:
since 2026-12-26 accim refuses the option in a zone with such a thermostat, and such a thermostat in a zone with the
option (:mod:`accim.sim.ems.thermal_comfort_zones`). The setpoints based on the PMV have a mixed mode of their own,
in which the thermostat never has setpoints while the windows are open (:mod:`accim.sim.pmv_mixed_mode`).

The programs: ``ApplyHVACoff_<zone>``, which RunACCIS_<zone> runs right after those of the windows of the zone
(:func:`program_lines`), also in the zones with 'trial_and_lock', whose coil they also tell when to lower the zone to
its ventilation setpoint. No other program of the model changes.
"""

import numbers
import warnings
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

__all__ = [
    'ARGUMENT',
    'INPUT',
    'PROGRAM_PREFIX',
    'check_hvac_off',
    'has_hvac_off',
    'program_lines',
    'remove_hvac_off',
    'set_hvac_off_code',
    'set_hvac_off_input',
]

#: The argument (of AddAccis, modify_accis and zone_arguments), and its input: 1 in the zones with the option, which
#: the others do not have
ARGUMENT = 'hvac_off_with_windows_open'
INPUT = 'HVACoffVent'
#: The program of each zone with the option is this prefix and the name of the zone
PROGRAM_PREFIX = 'ApplyHVACoff_'

_RUN_PREFIX = 'run '
_WINDOW_PREFIX = 'SetWindowOperation_'


def check_hvac_off(value: Any, where: str = '') -> bool:
    """The value of ``hvac_off_with_windows_open`` as a boolean: True or False, or 1 or 0 (as in the EMS, and as the
    parametric module gives it).

    :param where: The zone, for the message.
    :raises ValueError: If it is not one of them.
    """
    if isinstance(value, (bool, np.bool_)) or (isinstance(value, numbers.Real) and value in (0, 1)):
        return bool(value)
    suffix = f' (zone {where!r})' if where else ''
    raise ValueError(f'{ARGUMENT} must be True or False{suffix}, not {value!r}.')


def program_lines(zone: str, windows: Sequence[str], trial_and_lock: bool = False) -> List[str]:
    """The lines of ApplyHVACoff_<zone>: with a window of the zone open in the timestep (the sum of the opening factors
    that the programs SetWindowOperation_<window> have just set is above 0), its thermostat has no setpoints; with all
    of them closed, those of the comfort standard, if it is occupied (ApplyAST_<zone> writes none in the timesteps in
    which it has the windows open, although an opening factor of 0 shuts them).

    :param zone: The name of the zone in the EMS objects.
    :param windows: Those of its windows.
    :param trial_and_lock: True for a zone with ``mixed_mode_control='trial_and_lock'``, which always has this program:
        it does not look at the input, and in the timesteps in which the coil lowers the zone to its ventilation
        setpoint (``ToVST_<zone>``, :mod:`accim.sim.ems.changeover`), that is its cooling setpoint.
    """
    return [
        'if HVACmode == 2' if trial_and_lock else f'if ({INPUT} == 1) && (HVACmode == 2)',
        'set HVACoffOpening = 0',
        *(f'set HVACoffOpening = HVACoffOpening + {window}_VentOpenFact' for window in windows),
        'if HVACoffOpening > 0',
        f'set ACST_Act_{zone} = 100',
        f'set AHST_Act_{zone} = -100',
        f'elseif Occ_count_{zone} > 0',
        f'set ACST_Act_{zone} = roundedACST',
        *((f'if (ToVST_{zone} == 1) && (DesignDay == 0)', f'set ACST_Act_{zone} = @Max VST roundedAHST', 'endif')
          if trial_and_lock else ()),
        f'set AHST_Act_{zone} = roundedAHST',
        'endif',
        'endif',
    ]


def _zones_with_option(idf) -> Dict[str, Mapping[str, Any]]:
    """The inputs of the zones of a model with the option (the input ``HVACoffVent`` in SetInputData_<zone>)."""
    from accim.sim.ems.inputs import input_programs, read_inputs

    zones = {zone: read_inputs(program) for zone, program in input_programs(idf).items()}
    return {zone: inputs for zone, inputs in zones.items() if INPUT in inputs}


def has_hvac_off(idf) -> bool:
    """True if a zone of the model has the option (the input ``HVACoffVent``)."""
    return bool(_zones_with_option(idf))


def set_hvac_off_input(program, value: bool) -> None:
    """Give the option to a zone, or take it away: the line of the input ``HVACoffVent`` of its program
    SetInputData_<zone> (:func:`set_hvac_off_code` then writes the programs)."""
    from accim.sim.ems.changeover import _lines
    from accim.sim.ems.inputs import remove_inputs, set_inputs
    from accim.sim.ems.programs import set_program_lines

    if not value:
        remove_inputs(program, [INPUT])
    elif set_inputs(program, {INPUT: 1}):
        set_program_lines(program, _lines(program) + [f'set {INPUT} = 1'])


def set_hvac_off_code(idf) -> None:
    """Write the programs ApplyHVACoff_<zone> of the zones of a model with the input ``HVACoffVent`` in their programs
    SetInputData_<zone> (see the module), and of those with ``mixed_mode_control='trial_and_lock'``, with the line that
    runs each one in RunACCIS_<zone>, right after the programs of the windows of the zone, and the EMS global variable
    of the input; and remove those of the other zones, so that a model without the option is as before it had it.

    A zone without windows that accim opens needs no program: it has nothing to be off with. If no zone with the option
    has any, a warning says so.

    :raises ValueError: If a zone has the option and the model is not in mixed mode (or has the ACCIS of an earlier
        version of accim). Nothing changes then.
    """
    from accim.sim.ems.auto_opening import APPLY_PREFIX
    from accim.sim.ems.changeover import _lines, _zone_windows
    from accim.sim.ems.inputs import RUN_PROGRAM_PREFIX, input_programs
    from accim.sim.ems.mixed_mode_control import TRIAL_AND_LOCK, zones_with_control
    from accim.sim.ems.programs import add_program, set_program_lines
    from accim.sim.ems.setpoint_limits import _declared, _insert_run_line, _remove_run_line

    wanted = _zones_with_option(idf)
    if wanted and idf.getobject('EnergyManagementSystem:Program', 'SetVST') is None:
        raise ValueError(f"{ARGUMENT} is of mixed mode (the script types 'vrf_mm' and 'ex_mm'): accim opens no windows "
                         f'in the zones {list(wanted)}.')
    trial = zones_with_control(idf, TRIAL_AND_LOCK)
    written = []
    for zone in input_programs(idf):
        name = f'{PROGRAM_PREFIX}{zone}'
        existing = idf.getobject('EnergyManagementSystem:Program', name)
        windows = _zone_windows(idf, zone) if zone in wanted or zone in trial else []
        if windows:
            written.append(zone)
            lines = program_lines(zone, windows, trial_and_lock=zone in trial)
            if existing is None:
                add_program(idf, name, lines)
            elif _lines(existing) != lines:
                set_program_lines(existing, lines)
            # After the programs that open the windows: also that of the automatic opening, if the zone has it
            after, opening = (f'{_RUN_PREFIX}{_WINDOW_PREFIX}{windows[-1]}', f'{_RUN_PREFIX}{APPLY_PREFIX}{zone}')
            if opening in _lines(idf.getobject('EnergyManagementSystem:Program', f'{RUN_PROGRAM_PREFIX}{zone}')):
                after = opening
            _insert_run_line(idf, zone, f'{_RUN_PREFIX}{name}', after, move=True)
        else:
            if existing is not None:
                idf.removeidfobject(existing)
            _remove_run_line(idf, zone, f'{_RUN_PREFIX}{name}')
    if wanted and not any(zone in written for zone in wanted):
        warnings.warn(f'The zones {list(wanted)} have {ARGUMENT} and no windows that accim opens: their programs do '
                      f'not change.', UserWarning, stacklevel=3)
    variables = [variable for variable in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                 if [str(value).strip() for value in variable.fieldvalues[1:] if str(value).strip()] == [INPUT]]
    if wanted and INPUT.upper() not in _declared(idf):
        idf.newidfobject('EnergyManagementSystem:GlobalVariable', Erl_Variable_1_Name=INPUT)
    elif not wanted:
        for variable in variables:
            idf.removeidfobject(variable)


def remove_hvac_off(idf) -> bool:
    """Take the option away from all the zones of a model, which is then as before it had it
    (:func:`set_hvac_off_input` and :func:`set_hvac_off_code`).

    :return: True if a zone had it.
    """
    from accim.sim.ems.inputs import input_programs

    zones = _zones_with_option(idf)
    if zones:
        for zone, program in input_programs(idf).items():
            if zone in zones:
                set_hvac_off_input(program, False)
        set_hvac_off_code(idf)
    return bool(zones)
