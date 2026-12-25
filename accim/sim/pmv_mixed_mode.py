# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Mixed mode with the setpoints based on the PMV (those of the aPMV, of the ePMV and of the PMV with Fanger
thermostats, :mod:`accim.sim.pmv_index`): the windows that the EMS opens and closes, with neither heating nor cooling
while they are open, and the changeover from the cooling to the windows (asked by the author on 2026-12-24;
``notes/decisions.md`` and ``DEVLOG.md``, the entries of that day).

Without it (``mixed_mode=False``, the default of :func:`accim.sim.apmv.apply_apmv_setpoints`,
:func:`accim.sim.apmv.apply_epmv_setpoints`, :func:`accim.sim.apmv.apply_pmv_setpoints` and
:func:`accim.sim.pmv_index.apply_pmv_index_setpoints`), the models are those of before: fully air-conditioned, with
the windows under the control of the model, which nothing relates to the coils (in a year of the sample model in
Seville with the setpoints of the aPMV, its coils had load with the windows open 466 and 495 h in its two zones).

With ``mixed_mode=True``, the EMS takes the windows of the occupied zones (those that mixed mode takes in the ACCIS,
:mod:`accim.sim.windows`: the AirflowNetwork openings of their exterior surfaces, or their natural ventilation objects)
and each zone with windows gets a program, ``apply_mixed_mode_<zone>``, which runs at the beginning of each timestep
after the programs of the index (:func:`program_lines`). The windows of a zone are open in a timestep if:

- the zone is occupied, and the day is not a design day (on which the zones are air-conditioned with the windows
  closed, so that EnergyPlus sizes the HVAC systems so);
- its HVAC system neither heated nor cooled in the previous timestep: the coils of its VRF system of accim
  (:func:`accim.sim.apmv.add_vrf_system`) had no load or, with another HVAC system, its thermostat asked for none
  (the load to its setpoints);
- its index (the aPMV, the ePMV or the PMV of the zone, that of the previous timestep) is above its ventilation
  setpoint and below its cooling setpoint. The ventilation setpoint is the middle of the heating and cooling setpoints
  of the index of the timestep (with their tolerances), plus ``ventilation_setpoint_offset``: 0, neutral, with the
  defaults;
- the outdoor air is cooler than the zone (its operative temperature) and warmer than ``min_outdoor_temp``, and the
  wind speed is not above ``max_wind_speed``.

They open by the opening factor of the ACCIS with ventilation controls 2 and 3: 1 while the outdoor air is less than
``opening_factor_min_temp_diff`` cooler than the zone, ``min_opening_factor`` from ``opening_factor_max_temp_diff``,
and between them in a line (``min_opening_factor=1`` opens them fully in every case). In every timestep in which the
windows of a zone have an opening, its thermostat has no setpoints, so its HVAC system neither heats nor cools: the
schedules of its PMV setpoints have -100 and 100, those of a zone without occupants, and the EMS also sets its air
temperature setpoints to -100 and 100 °C (the actuators ``Zone Comfort Control``, which are Null in the other
timesteps: the thermostat has them back), since with the PMV setpoints alone a Fanger thermostat keeps the air between
its minimum and maximum dry-bulb temperatures, and its coil heated the zone that the open windows had cooled. It is
``hvac_off_with_windows_open`` of the ACCIS (:mod:`accim.sim.ems.hvac_off`), which is not an option here, since this
mixed mode has no earlier results to keep.

The changeover from the cooling to the windows (``changeover_temp_diff``; None for none) is that of the ACCIS
(:mod:`accim.sim.ems.changeover`) on the scale of the index: the windows of a zone also open when its coil cooled in the
previous timestep (and did not heat) and the outdoor air is cooler than the zone by that difference (K) or more, with
the other conditions above, and the cooling stops. Its coil holds a zone at its cooling setpoint or slightly above it,
so the changeover is tried with the index up to ``changeover_trial_tolerance`` above the cooling setpoint, and for
``changeover_trial_time`` the windows stay open with the index up to that tolerance above it; when the open windows
close because the index reaches the cooling setpoint, no changeover is tried for ``changeover_lock_time``; and with
``changeover_max_air_changes`` above 0 it is tried only if that number of air changes per hour of outdoor air could
take the load of the previous timestep. The tolerance is on the scale of the index, as the setpoints: the EMS does not
know the temperature that the Fanger thermostat gives to each PMV setpoint.

The inputs are lines of the program ``set_zone_input_data_<zone>`` of each zone (:data:`INPUTS`: ``mixed_mode_<zone>``,
1; 0 keeps its windows closed, as HVAC mode 0 of the ACCIS), which the parametric module changes
(:func:`set_mixed_mode_inputs`); those of the changeover, only in the zones that have it. :func:`set_mixed_mode_code`
writes the programs of the zones from them.

The outputs of each zone are those of its program (:func:`zone_outputs`: the hours with its windows open, its
ventilation setpoint, the opening factor and what the EMS read), the opening factors of its windows and the air changes
of its ventilation, and, at timestep frequency only, the air temperature setpoints that its thermostat follows
(:data:`THERMOSTAT_OUTPUTS`). Check 2 of :func:`accim.utils.verification.verify_accim_simulation` follows the rule
with them, and checks that the thermostat has no setpoints while the windows have an opening, that it has them back
afterwards, and that nothing heats nor cools the zone meanwhile.

The windows are those of the model, with their geometry: the EMS gives them an opening factor, and EnergyPlus the
airflow. The program ``CloseWindowsOnDesignDays`` of :func:`accim.sim.apmv.add_vrf_system`
(:mod:`accim.sim.ems.design_days`) no longer closes the windows that this mixed mode takes, which closes them itself:
two EMS actuators of a window would undo each other. Without an AirflowNetwork, that program keeps its actuators of the
flow rates of the natural ventilation objects, which the mixed mode opens through their schedules (on the design days
the flow is 0 with both), but for those of the objects of a list of zones that the mixed mode replaces with one object
per zone, whose instances the model no longer has.
"""

import numbers
import os
import re
import warnings
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

__all__ = [
    'ACTUATOR_PREFIX',
    'AIR_HEAT_CAPACITY',
    'ARGUMENTS',
    'CHANGEOVER_ARGUMENTS',
    'DEFAULTS',
    'INIT_PROGRAM',
    'INPUTS',
    'MixedModeInput',
    'PROGRAM_PREFIX',
    'STATE',
    'THERMOSTAT_OUTPUTS',
    'add_mixed_mode',
    'check_arguments',
    'check_call',
    'has_mixed_mode',
    'init_program_lines',
    'mixed_mode_zones',
    'program_lines',
    'set_mixed_mode_code',
    'set_mixed_mode_inputs',
    'zone_outputs',
]

#: The eppy or besos IDF object of a model
IDF = Any


@dataclass(frozen=True)
class MixedModeInput:
    """An input of the mixed mode of the setpoints based on the PMV, which the program ``set_zone_input_data_<zone>``
    of each zone sets.

    :ivar argument: The argument of :func:`add_mixed_mode` (and of the functions of the setpoints) that sets it.
    :ivar variable: The prefix of its EMS global variable (``<variable>_<zone>``).
    :ivar default: Its default value.
    :ivar changeover: True for the inputs of the changeover, which only the zones with ``changeover_temp_diff`` have.
    """

    argument: str
    variable: str
    default: Optional[float]
    changeover: bool = False


#: The inputs, in the order of their lines in ``set_zone_input_data_<zone>``. The defaults of the windows are those of
#: AddAccis (no limit of the outdoor temperature nor of the wind speed, and the opening factor of ventilation control
#: 2); those of the changeover, those of the ACCIS, with the tolerance of the trial on the scale of the index
#: (provisional choices of 2026-12-24, ``notes/decisions.md``)
INPUTS = (
    MixedModeInput('mixed_mode', 'mixed_mode', 1),
    MixedModeInput('ventilation_setpoint_offset', 'vent_sp_offset', 0),
    MixedModeInput('min_outdoor_temp', 'min_outdoor_temp', -50),
    MixedModeInput('max_wind_speed', 'max_wind_speed', 50),
    MixedModeInput('opening_factor_max_temp_diff', 'vof_max_temp_diff', 6),
    MixedModeInput('opening_factor_min_temp_diff', 'vof_min_temp_diff', 1),
    MixedModeInput('min_opening_factor', 'vof_min', 0.25),
    MixedModeInput('changeover_temp_diff', 'changeover_temp_diff', None, changeover=True),
    MixedModeInput('changeover_lock_time', 'changeover_lock_time', 60, changeover=True),
    MixedModeInput('changeover_trial_time', 'changeover_trial_time', 20, changeover=True),
    MixedModeInput('changeover_trial_tolerance', 'changeover_trial_tol', 0.1, changeover=True),
    MixedModeInput('changeover_max_air_changes', 'changeover_max_ach', 0, changeover=True),
)
#: The arguments of the windows (without ``mixed_mode`` itself) and those of the changeover, and their defaults
ARGUMENTS = tuple(item.argument for item in INPUTS[1:] if not item.changeover)
CHANGEOVER_ARGUMENTS = tuple(item.argument for item in INPUTS if item.changeover)
DEFAULTS = {item.argument: item.default for item in INPUTS[1:]}
_BY_ARGUMENT = {item.argument: item for item in INPUTS}

#: The program of each zone in mixed mode is this prefix and the name of the zone in the EMS objects
PROGRAM_PREFIX = 'apply_mixed_mode_'
#: The program that sets the state of the changeover of the zones to 0 at the beginning of each environment
INIT_PROGRAM = 'init_mixed_mode'
#: The EMS actuator of the opening of a window or door is this prefix and its name in the EMS objects
ACTUATOR_PREFIX = 'VentOpenFact_'
#: The variables that each zone with the changeover keeps (``<variable>_<zone>``): whether its windows were open in the
#: previous timestep, and the timesteps left of the lock and of the trial
STATE = ('mm_open', 'mm_lock', 'mm_trial')
#: The heat that a cubic metre of air takes for each kelvin (J/m3 K), as in :mod:`accim.sim.ems.changeover`
AIR_HEAT_CAPACITY = 1206

#: The EMS sensors of each zone (``<sensor>_<zone>``) and the outputs of the zone that they read
_ZONE_SENSORS = {'OpT': 'Zone Operative Temperature', 'OutT': 'Zone Outdoor Air Drybulb Temperature',
                 'WindSpeed': 'Zone Outdoor Air Wind Speed'}
#: Those of the coils of the VRF system of accim of a zone, with the names of the coils (:mod:`accim.sim.hvac.vrf`)
_COIL_SENSORS = {'CoolCoil': ('{zone} VRF Indoor Unit DX Cooling Coil', 'Cooling Coil Total Cooling Rate',
                              'Coil:Cooling:DX:VariableRefrigerantFlow'),
                 'HeatCoil': ('{zone} VRF Indoor Unit DX Heating Coil', 'Heating Coil Heating Rate',
                              'Coil:Heating:DX:VariableRefrigerantFlow')}
#: And that of the load to the setpoints of the thermostat of a zone with another HVAC system
_LOAD_SENSOR = 'LoadToSetpoint'
_LOAD_OUTPUT = 'Zone Predicted Sensible Load to Setpoint Heat Transfer Rate'
#: The EMS actuators of the air temperature setpoints of the thermal comfort thermostat of each zone
#: (``<actuator>_<zone>``), and their control types ('Zone Comfort Control'): -100 and 100 °C while its windows have an
#: opening, and Null, which gives them back to the thermostat, otherwise. The PMV setpoints alone do not switch the HVAC
#: system off: with -100 and 100, those of a zone without occupants, the Fanger thermostat keeps the air between its
#: minimum and maximum dry-bulb temperatures (12.8 and 40 °C in the VRF systems of accim), so the coil of a zone whose
#: open windows cooled its air to 12.8 °C heated it (measured on 2026-12-24 in the sample model, in January)
_AIR_ACTUATORS = (('Air_H_SP_act', 'Heating Setpoint'), ('Air_C_SP_act', 'Cooling Setpoint'))
#: The outputs of the air temperature setpoints that the thermostat of a zone follows (EnergyPlus), which the mixed
#: mode requests at timestep frequency (see add_mixed_mode)
THERMOSTAT_OUTPUTS = ('Zone Thermostat Heating Setpoint Temperature', 'Zone Thermostat Cooling Setpoint Temperature')
_AIR_ACTUATOR_TYPE = 'Zone Comfort Control'
#: The EMS internal variable of the air volume of a zone, for the condition on the load of its changeover. Its name is
#: not that of the ACCIS (``ZAV_<zone>``), whose programs read theirs: a model can have both (the setpoints on a model
#: of AddAccis with setpoint_type='pmv'), and the mixed mode removes its own when a zone loses its changeover
_VOLUME_PREFIX = 'mm_air_volume_'
_INPUT_PROGRAM_PREFIX = 'set_zone_input_data_'
_INDEX_NAMES = ('aPMV', 'ePMV', 'PMV')
_SET_ACTUATOR = re.compile(rf'^set\s+({ACTUATOR_PREFIX}\S+)\s*=', re.IGNORECASE)
_CALLING_POINT = 'BeginTimestepBeforePredictor'


def _number(name: str, value: Any, where: str = '', minimum: Optional[float] = 0,
            maximum: Optional[float] = None) -> float:
    suffix = f' (zone {where!r})' if where else ''
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f'{name} must be a number{suffix}, not {value!r}.')
    # (neither NaN nor infinity, which EnergyPlus would read as the name of a variable)
    if not float('-inf') < value < float('inf'):
        raise ValueError(f'{name} must be a number{suffix}, not {value!r}.')
    if minimum is not None and value < minimum:
        raise ValueError(f'{name} must be {minimum:g} or more{suffix}, not {value!r}.')
    if maximum is not None and value > maximum:
        raise ValueError(f'{name} must be {maximum:g} or less{suffix}, not {value!r}.')
    return float(value)


def check_arguments(arguments: Mapping[str, Any], where: str = '') -> None:
    """Check the arguments of the mixed mode of a zone (those that are not None): numbers; ``max_wind_speed``, the
    temperature differences of the opening factor and the arguments of the changeover, 0 or more;
    ``min_opening_factor``, between 0 and 1; and ``opening_factor_max_temp_diff`` not below
    ``opening_factor_min_temp_diff`` (if both are given). ``mixed_mode`` is True or False, or 1 or 0.

    :param arguments: ``{'ventilation_setpoint_offset': 0.1, 'changeover_temp_diff': 2...}``.
    :param where: The zone, for the messages.
    :raises ValueError: If a name is not that of an argument, or a value is not valid.
    """
    suffix = f' (zone {where!r})' if where else ''
    for name, value in arguments.items():
        if name not in _BY_ARGUMENT:
            raise ValueError(f'{name!r} is not an argument of the mixed mode of the setpoints based on the PMV, which '
                             f'are {list(_BY_ARGUMENT)}.')
        if value is None:
            continue
        if name == 'mixed_mode':
            if not (isinstance(value, bool) or (isinstance(value, numbers.Real) and value in (0, 1))):
                raise ValueError(f'mixed_mode must be True or False{suffix}, not {value!r}.')
        elif name in ('ventilation_setpoint_offset', 'min_outdoor_temp'):
            _number(name, value, where, minimum=None)
        elif name == 'min_opening_factor':
            _number(name, value, where, maximum=1)
        else:
            _number(name, value, where)
    low, high = arguments.get('opening_factor_min_temp_diff'), arguments.get('opening_factor_max_temp_diff')
    if low is not None and high is not None and high < low:
        raise ValueError(f'opening_factor_max_temp_diff ({high!r}) must not be below opening_factor_min_temp_diff '
                         f'({low!r}){suffix}.')


def _zone_arguments(arguments: Mapping[str, Any], keys: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """The arguments of each zone, from those of the call: each one a number for all the zones, or a dictionary
    {zone: number} whose missing zones take the default of the argument (None, no changeover, for
    ``changeover_temp_diff``); None is the default too. The keys that are not zones of the model are ignored, with a
    warning, as in the other arguments of the setpoints.

    :param arguments: The arguments of the call, by name.
    :param keys: The keys of the zones (:func:`accim.sim.apmv.get_available_target_names`).
    :return: ``{key of the zone: {argument: value}}``, checked.
    :raises ValueError: If a value is not valid.
    """
    check_arguments({name: None for name in arguments})
    by_zone: Dict[str, Dict[str, Any]] = {key: {} for key in keys}
    for name, value in arguments.items():
        default = DEFAULTS[name]
        if isinstance(value, Mapping):
            dropped = [key for key in value if key not in by_zone]
            if dropped:
                warnings.warn(f"The following keys in '{name}' were not found in the model and will be ignored: "
                              f"{dropped}")
            for key in keys:
                given = value.get(key, default)
                by_zone[key][name] = default if given is None else given
        else:
            for key in keys:
                by_zone[key][name] = default if value is None else value
    for key, values in by_zone.items():
        check_arguments(values, key)
    return by_zone


def _check_accis(building: IDF) -> None:
    """Stop with a model that has the ACCIS in mixed mode (its program ``SetVST``)."""
    if 'SETVST' in _programs(building):
        raise ValueError('The model has the ACCIS in mixed mode, whose programs open and close its windows: the mixed '
                         'mode of the setpoints based on the PMV would give them another opening.')


def check_call(mixed_mode: Any, arguments: Mapping[str, Any], keys: Sequence[str],
               building: Optional[IDF] = None) -> Dict[str, Any]:
    """Check ``mixed_mode`` and the arguments of the mixed mode of a call of a function of the setpoints, before
    anything of the model changes.

    :param mixed_mode: True or False.
    :param arguments: The arguments of the mixed mode of the call, by name: numbers or dictionaries {zone: number}.
    :param keys: The keys of the zones of the model.
    :param building: The model, to stop with ``mixed_mode=True`` if it has the ACCIS in mixed mode.
    :return: The arguments, as given, without the keys of their dictionaries that are not zones of the model (which
        get their warning here, once).
    :raises ValueError: If ``mixed_mode`` is not a boolean, an argument is not valid (:func:`check_arguments`),
        ``changeover_temp_diff`` is given without ``mixed_mode=True``, or the model has the ACCIS in mixed mode.
    """
    if not isinstance(mixed_mode, bool):
        raise ValueError(f'mixed_mode must be True or False, not {mixed_mode!r}.')
    if mixed_mode and building is not None:
        _check_accis(building)
    by_zone = _zone_arguments(arguments, keys)
    changeover = any(values.get('changeover_temp_diff') is not None for values in by_zone.values())
    if changeover and not mixed_mode:
        raise ValueError('changeover_temp_diff (the changeover from the cooling to the windows) needs mixed_mode=True: '
                         'without it, the EMS does not open the windows of the model.')
    # (None is the default of an argument, as in _zone_arguments)
    given = [name for name in CHANGEOVER_ARGUMENTS[1:]
             if isinstance(arguments.get(name), Mapping)
             or (arguments.get(name) is not None and arguments[name] != DEFAULTS[name])]
    if mixed_mode and given and not changeover:
        warnings.warn(f'{given} are arguments of the changeover from the cooling to the windows, and no zone has '
                      f'changeover_temp_diff, so the model has no changeover.', UserWarning, stacklevel=4)
    known = set(keys)
    return {name: ({key: number for key, number in value.items() if key in known}
                   if isinstance(value, Mapping) else value)
            for name, value in arguments.items()}


def _input_lines(suffix: str, values: Mapping[str, Any], pending: Sequence[str] = ()) -> List[str]:
    """The lines of the inputs of the mixed mode of a zone in its program ``set_zone_input_data_<zone>``: those of the
    windows, and those of the changeover if ``changeover_temp_diff`` is not None; without it, only those of
    ``pending``, the other arguments of the changeover that wait in the program for it
    (:func:`set_mixed_mode_inputs`)."""
    changeover = values.get('changeover_temp_diff') is not None
    lines = []
    for item in INPUTS:
        if item.changeover and not changeover and not (item.argument in pending
                                                        and values.get(item.argument) is not None):
            continue
        value = values.get(item.argument, item.default)
        if item.argument == 'mixed_mode':
            value = 1 if value else 0
        lines.append(f'set {item.variable}_{suffix} = {_text(item.default if value is None else value)}')
    return lines


def _text(value: Any) -> str:
    """A number as the EMS programs have it: the integers without decimals."""
    if isinstance(value, bool):
        return str(int(value))
    if isinstance(value, numbers.Real) and float(value) == int(value) and abs(value) < 1e15:
        return str(int(value))
    return repr(float(value)) if isinstance(value, numbers.Real) else str(value)


# ------------------------------------------------------------------------------------------------------------------
# The programs
# ------------------------------------------------------------------------------------------------------------------

def zone_outputs(index_name: str, load: bool = False,
                 changeover: bool = False) -> Dict[str, Tuple[str, str, str]]:
    """The EMS output variables that the mixed mode reports for each zone, ``<output>_<zone>``: the hours with its
    windows open, the ventilation setpoint of the index, the opening factor that the EMS gives to its windows, and what
    the EMS read at the beginning of the timestep (check 2 of
    :func:`accim.utils.verification.verify_accim_simulation` takes them): the operative temperature of the zone, the
    outdoor air temperature and the wind speed at it, and what its coils cooled and heated in the last system timestep
    of the previous timestep (or the load to the setpoints of its thermostat); and, with the changeover, the air volume
    of the zone, of its condition on the load.

    :param index_name: The name of the index in the EMS objects ('aPMV', 'ePMV' or 'PMV').
    :param load: True for a zone whose HVAC system is not a VRF system of accim.
    :param changeover: True for a zone with the changeover from the cooling to the windows.
    :return: A dictionary {output: (prefix of its EMS variable, units, type of data)}, in the order in which they are
        added to the model.
    """
    outputs = {
        'Ventilation Hours': ('vent_hours', 'H', 'Summed'),
        f'{index_name} Ventilation Setpoint': (f'{index_name}_V_SP', '', 'Averaged'),
        'Window Opening Factor': ('vent_open_factor', '', 'Averaged'),
        'Operative Temperature Read by the EMS': ('opt_read', 'C', 'Averaged'),
        'Outdoor Air Temperature Read by the EMS': ('outt_read', 'C', 'Averaged'),
        'Wind Speed Read by the EMS': ('wind_read', 'm/s', 'Averaged'),
    }
    if load:
        outputs['Load to Setpoint Read by the EMS'] = ('load_read', 'W', 'Averaged')
    else:
        outputs['Cooling Coil Rate Read by the EMS'] = ('cool_coil_read', 'W', 'Averaged')
        outputs['Heating Coil Rate Read by the EMS'] = ('heat_coil_read', 'W', 'Averaged')
    if changeover:
        outputs['Zone Air Volume'] = ('zone_air_volume', 'm3', 'Averaged')
    return outputs


def _index_variable(index_name: str, zone: str) -> str:
    """The EMS variable of the index of a zone: that of its monitor, or the PMV of the zone with the PMV."""
    return f'{index_name}_{zone}'


def program_lines(index_name: str, zone: str, windows: Sequence[str], load: bool = False, changeover: bool = False,
                  design_day: str = 'DesignDay') -> List[str]:
    """The lines of ``apply_mixed_mode_<zone>``, which runs at the beginning of each timestep after the programs of
    the index of the zone (see the module): it reads what its HVAC system did in the previous timestep, sets the
    ventilation setpoint and the opening factor of the windows, decides whether they are open (with the changeover, if
    the zone has it), gives them their opening factor and, while they have an opening, takes the setpoints of the
    thermostat away (the actuators of the schedules of its PMV setpoints, which ``apply_<index>_<zone>`` has just set).

    The setpoints of the index with which the windows are compared are those that the thermostat follows: 0 instead of
    a heating setpoint above 0 or of a cooling setpoint below it, as in ``apply_<index>_<zone>``.

    :param index_name: The name of the index in the EMS objects ('aPMV', 'ePMV' or 'PMV').
    :param zone: The name of the zone in the EMS objects.
    :param windows: The EMS actuators of the opening of its windows.
    :param load: True if the HVAC system of the zone is read from the load to the setpoints of its thermostat (the
        sensor ``LoadToSetpoint_<zone>``); False, from the coils of its VRF system of accim (``CoolCoil_<zone>`` and
        ``HeatCoil_<zone>``).
    :param changeover: True with the lines of the changeover from the cooling to the windows.
    :param design_day: The EMS sensor of the schedule of the design days.
    """
    index = _index_variable(index_name, zone)
    if load:
        hvac = [
            f'set load_read_{zone} = {_LOAD_SENSOR}_{zone}',
            f'if load_read_{zone} == 0',
            'set mm_hvac_off = 1',
            'else',
            'set mm_hvac_off = 0',
            'endif',
            # (the load to the cooling setpoint is negative)
            f'set mm_cool = 0 - load_read_{zone}',
            'if mm_cool < 0',
            'set mm_cool = 0',
            'endif',
        ]
    else:
        hvac = [
            f'set cool_coil_read_{zone} = CoolCoil_{zone}',
            f'set heat_coil_read_{zone} = HeatCoil_{zone}',
            f'if (cool_coil_read_{zone} == 0) && (heat_coil_read_{zone} == 0)',
            'set mm_hvac_off = 1',
            'else',
            'set mm_hvac_off = 0',
            'endif',
            f'set mm_cool = cool_coil_read_{zone}',
            f'if heat_coil_read_{zone} > 0',
            'set mm_cool = 0',
            'endif',
        ]
    lines = hvac + [
        f'set opt_read_{zone} = OpT_{zone}',
        f'set outt_read_{zone} = OutT_{zone}',
        f'set wind_read_{zone} = WindSpeed_{zone}',
        # The setpoints of the index that the thermostat follows, and the ventilation setpoint between them
        f'set mm_low = {index_name}_H_SP_{zone}',
        'if mm_low > 0',
        'set mm_low = 0',
        'endif',
        f'set mm_high = {index_name}_C_SP_{zone}',
        'if mm_high < 0',
        'set mm_high = 0',
        'endif',
        'set mm_mid = mm_low + mm_high',
        'set mm_mid = mm_mid/2',
        f'set {index_name}_V_SP_{zone} = mm_mid + vent_sp_offset_{zone}',
        f'set mm_vsp = {index_name}_V_SP_{zone}',
        f'set mm_index = {index}',
        # The opening factor of the windows, by how much cooler than the zone the outdoor air is
        f'set mm_cooler = opt_read_{zone} - outt_read_{zone}',
        'set mm_vof = 1',
        f'if mm_cooler >= vof_max_temp_diff_{zone}',
        f'set mm_vof = vof_min_{zone}',
        f'elseif mm_cooler > vof_min_temp_diff_{zone}',
        f'set mm_span = vof_max_temp_diff_{zone} - vof_min_temp_diff_{zone}',
        f'set mm_part = mm_cooler - vof_min_temp_diff_{zone}',
        'set mm_part = mm_part/mm_span',
        f'set mm_drop = 1 - vof_min_{zone}',
        'set mm_drop = mm_drop*mm_part',
        'set mm_vof = 1 - mm_drop',
        'endif',
        # What the outdoor air allows
        'set mm_outdoor = 0',
        f'if (mm_cooler > 0) && (outt_read_{zone} > min_outdoor_temp_{zone})',
        f'if wind_read_{zone} <= max_wind_speed_{zone}',
        'set mm_outdoor = 1',
        'endif',
        'endif',
    ]
    if changeover:
        lines += [
            # The cooling setpoint below which the windows are open (the tolerance above it during a trial), and the
            # timesteps left of the trial and of the lock
            'set mm_step = ZoneTimeStep*60',
            'set mm_limit = mm_high',
            f'if mm_trial_{zone} > 0',
            f'set mm_limit = mm_high + changeover_trial_tol_{zone}',
            f'set mm_trial_{zone} = mm_trial_{zone} - 1',
            'endif',
            f'if mm_lock_{zone} > 0',
            f'set mm_lock_{zone} = mm_lock_{zone} - 1',
            'endif',
            f'set zone_air_volume_{zone} = {_VOLUME_PREFIX}{zone}',
        ]
    else:
        lines += ['set mm_limit = mm_high']
    lines += [
        # The windows of mixed mode: the HVAC system was off, and the index is between the ventilation setpoint and
        # the cooling setpoint
        'set mm_vent = 0',
        'if (mm_hvac_off == 1) && (mm_outdoor == 1)',
        'if (mm_index > mm_vsp) && (mm_index < mm_limit)',
        'set mm_vent = 1',
        'endif',
        'endif',
    ]
    if changeover:
        lines += [
            # The changeover: the coil cooled, and the outdoor air is cooler than the zone by the difference or more
            f'if (mm_vent == 0) && (mm_cool > 0) && (mm_lock_{zone} == 0)',
            f'set mm_top = mm_high + changeover_trial_tol_{zone}',
            f'if (mm_outdoor == 1) && (mm_cooler >= changeover_temp_diff_{zone})',
            'if (mm_index > mm_vsp) && (mm_index < mm_top)',
            'set mm_load = mm_cool*3600',
            f'set mm_air = changeover_max_ach_{zone}*{AIR_HEAT_CAPACITY}*mm_cooler*zone_air_volume_{zone}',
            f'if (changeover_max_ach_{zone} == 0) || (mm_load <= mm_air)',
            # (no changeover to windows that an opening factor of 0 would shut)
            'if mm_vof > 0',
            'set mm_vent = 1',
            f'set mm_steps = changeover_trial_time_{zone}/mm_step',
            f'set mm_trial_{zone} = @Round mm_steps',
            'endif',
            'endif',
            'endif',
            'endif',
            'endif',
            # The lock, when the open windows close because the index reaches the cooling setpoint
            f'if (mm_open_{zone} == 1) && (mm_vent == 0) && (mm_index >= mm_limit)',
            f'set mm_steps = changeover_lock_time_{zone}/mm_step',
            f'set mm_lock_{zone} = @Round mm_steps',
            'endif',
        ]
    lines += [
        # Only in mixed mode, with occupants, and not on the design days
        f'if (mixed_mode_{zone} == 1) && (People_Occupant_Count_{zone} > 0) && ({design_day} == 0)',
        'set mm_open = mm_vent',
        'else',
        'set mm_open = 0',
        'endif',
    ]
    if changeover:
        lines.append(f'set mm_open_{zone} = mm_open')
    lines += [
        'if mm_open == 1',
        f'set vent_open_factor_{zone} = mm_vof',
        'else',
        f'set vent_open_factor_{zone} = 0',
        'endif',
        *(f'set {window} = vent_open_factor_{zone}' for window in windows),
        # Neither heating nor cooling while the windows have an opening: the PMV setpoints of a zone without
        # occupants, and no air temperature setpoints either (the Fanger thermostat keeps the air between its minimum
        # and maximum dry-bulb temperatures whatever its PMV setpoints are)
        f'if vent_open_factor_{zone} > 0',
        f'set PMV_H_SP_act_{zone} = -100',
        f'set PMV_C_SP_act_{zone} = 100',
        f'set {_AIR_ACTUATORS[0][0]}_{zone} = -100',
        f'set {_AIR_ACTUATORS[1][0]}_{zone} = 100',
        f'set vent_hours_{zone} = ZoneTimeStep',
        'else',
        f'set {_AIR_ACTUATORS[0][0]}_{zone} = Null',
        f'set {_AIR_ACTUATORS[1][0]}_{zone} = Null',
        f'set vent_hours_{zone} = 0',
        'endif',
    ]
    return lines


def init_program_lines(zones: Iterable[str]) -> List[str]:
    """The lines of the program ``init_mixed_mode``, run at the beginning of each environment: the state of the zones
    with the changeover is 0 (their windows closed, and neither trial nor lock)."""
    return [f'set {variable}_{zone} = 0' for zone in zones for variable in STATE]


# ------------------------------------------------------------------------------------------------------------------
# The model
# ------------------------------------------------------------------------------------------------------------------

def _lines(program) -> List[str]:
    return [str(value).strip() for value in program.fieldvalues[2:]]


def _programs(building: IDF) -> Dict[str, Any]:
    return {str(program.Name).upper(): program for program in building.idfobjects['EnergyManagementSystem:Program']}


def _index_zones(building: IDF) -> Dict[str, str]:
    """The zones of a model with the setpoints of an index (by their names in the EMS objects, those of their
    programs ``set_zone_input_data_<zone>``), and the name of the index in the EMS objects (that of their programs
    ``apply_<index>_<zone>``)."""
    programs = _programs(building)
    zones = {}
    for key, program in programs.items():
        if not key.startswith(_INPUT_PROGRAM_PREFIX.upper()):
            continue
        zone = str(program.Name)[len(_INPUT_PROGRAM_PREFIX):]
        for index_name in _INDEX_NAMES:
            if f'APPLY_{index_name}_{zone}'.upper() in programs:
                zones[zone] = index_name
                break
    return zones


def _zone_inputs(program, zone: str) -> Dict[str, Any]:
    """The inputs of the mixed mode that the program ``set_zone_input_data_<zone>`` of a zone sets, by argument."""
    from accim.sim.ems.inputs import read_inputs

    found = {name.upper(): value for name, value in read_inputs(program).items()}
    return {item.argument: found[f'{item.variable}_{zone}'.upper()] for item in INPUTS
            if f'{item.variable}_{zone}'.upper() in found}


def mixed_mode_zones(building: IDF) -> Dict[str, Dict[str, Any]]:
    """The zones of a model in mixed mode with the setpoints based on the PMV (by their names in the EMS objects), and
    their inputs by argument: those with the input ``mixed_mode_<zone>`` in their programs
    ``set_zone_input_data_<zone>``. A zone has the changeover if it has the input ``changeover_temp_diff``; its other
    inputs of the changeover are those of the zones that have it, or wait for it in a zone without it
    (:func:`set_mixed_mode_inputs`)."""
    programs = _programs(building)
    zones = {}
    for zone in _index_zones(building):
        inputs = _zone_inputs(programs[f'{_INPUT_PROGRAM_PREFIX}{zone}'.upper()], zone)
        if 'mixed_mode' in inputs:
            zones[zone] = inputs
    return zones


def has_mixed_mode(building: IDF) -> bool:
    """True if a zone of the model has the mixed mode of the setpoints based on the PMV."""
    return bool(mixed_mode_zones(building))


def _sensors(building: IDF) -> Dict[str, Any]:
    return {str(sensor.Name).upper(): sensor for sensor in building.idfobjects['EnergyManagementSystem:Sensor']}


def _design_day_sensor_name(building: IDF) -> Optional[str]:
    """The EMS sensor of the schedule of the design days of a model (None if it has none)."""
    from accim.sim.hvac.schedules import DESIGN_DAY_SCHEDULE

    for sensor in building.idfobjects['EnergyManagementSystem:Sensor']:
        if (str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name).strip().upper() == DESIGN_DAY_SCHEDULE.upper()
                and str(sensor.OutputVariable_or_OutputMeter_Name).strip().upper() == 'SCHEDULE VALUE'):
            return str(sensor.Name)
    return None


def _zone_windows(program) -> List[str]:
    """The EMS actuators of the windows of a zone: those that its program ``apply_mixed_mode_<zone>`` sets."""
    return [match.group(1) for match in (_SET_ACTUATOR.match(line) for line in _lines(program)) if match]


def _declare(building: IDF, names: Iterable[str]) -> None:
    """Declare the EMS global variables that the model does not declare yet, one in each object, as those of the
    setpoints of the index."""
    from accim.sim.ems.setpoint_limits import _declared

    declared = _declared(building)
    for name in names:
        if name.upper() not in declared:
            building.newidfobject('EnergyManagementSystem:GlobalVariable', Erl_Variable_1_Name=name)
            declared.add(name.upper())


def _output_frequencies(building: IDF, index_name: str, zone: str) -> List[str]:
    """The reporting frequencies of the outputs of the index of a zone (those of its hour counters)."""
    wanted = f'Occupied hours_{zone}'.upper()
    return list(dict.fromkeys(str(output.Reporting_Frequency).strip()
                              for output in building.idfobjects['Output:Variable']
                              if str(output.Variable_Name).strip().upper() == wanted))


def _add_output(building: IDF, key: str, variable: str, frequency: str) -> None:
    for output in building.idfobjects['Output:Variable']:
        if (str(output.Variable_Name).strip().upper() == variable.upper()
                and str(output.Key_Value).strip().upper() in (key.upper(), '*')
                and str(output.Reporting_Frequency).strip().upper() == frequency.upper()):
            return
    building.newidfobject('Output:Variable', Key_Value=key, Variable_Name=variable, Reporting_Frequency=frequency)


def _remove_former(building: IDF, index_name: str, zone: str, variables: Iterable[str], outputs: Iterable[str],
                   changeover: bool) -> None:
    """Remove from a model what the mixed mode of a zone no longer has, after :func:`add_mixed_mode` gave it again
    without its changeover, or with the load to the setpoints of its thermostat in place of its coils: the EMS output
    variables of the other case (``Zone Air Volume_<zone>``, ``Cooling Coil Rate Read by the EMS_<zone>``...), which
    would report variables that no program sets, with their outputs; the EMS global variables that no program of the
    mixed mode uses any more (those declared alone in their objects, as :func:`set_mixed_mode_code` declares them);
    and, without the changeover, the EMS internal variable of the air volume of the zone. Only what the mixed mode
    made: the outputs with those names that report other EMS variables (``Zone Air Volume_<zone>`` of the ACCIS) and
    the internal variables of the ACCIS (``ZAV_<zone>``) are not its own, and stay.

    :param variables: The EMS global variables of the zone, as it is now.
    :param outputs: Its outputs (:func:`zone_outputs`), as it is now.
    """
    every = {**zone_outputs(index_name, True, True), **zone_outputs(index_name, False, True)}
    kept = set(outputs)
    for output, (variable, _, _) in every.items():
        if output in kept:
            continue
        name = f'{output}_{zone}'
        former = building.getobject('EnergyManagementSystem:OutputVariable', name)
        # Only those of the mixed mode, which report its EMS variables: a model with the ACCIS has an output
        # 'Zone Air Volume_<zone>' of its own, which the changeover takes as it is and which stays
        if former is None or str(former.EMS_Variable_Name).strip().upper() != f'{variable}_{zone}'.upper():
            continue
        building.removeidfobject(former)
        for request in [request for request in building.idfobjects['Output:Variable']
                        if str(request.Variable_Name).strip().upper() == name.upper()]:
            building.removeidfobject(request)
    own = {f'{item.variable}_{zone}'.upper() for item in INPUTS}
    own |= {f'{variable}_{zone}'.upper() for variable, _, _ in every.values()}
    own |= {f'{variable}_{zone}'.upper() for variable in STATE}
    unused = own - {variable.upper() for variable in variables}
    for declared in list(building.idfobjects['EnergyManagementSystem:GlobalVariable']):
        names = [str(name).strip().upper() for name in declared.fieldvalues[1:] if str(name).strip()]
        if names and all(name in unused for name in names):
            building.removeidfobject(declared)
    if not changeover:
        volume = building.getobject('EnergyManagementSystem:InternalVariable', f'{_VOLUME_PREFIX}{zone}')
        if volume is not None:
            building.removeidfobject(volume)


def set_mixed_mode_code(building: IDF, windows: Optional[Mapping[str, Sequence[str]]] = None,
                        output_frequencies: Optional[Sequence[str]] = None) -> List[str]:
    """Write the EMS code of the mixed mode of the zones of a model whose programs ``set_zone_input_data_<zone>`` have
    its inputs (see the module): the program ``apply_mixed_mode_<zone>`` of each one, with the lines of the changeover
    if the zone has the input ``changeover_temp_diff_<zone>``, and its program calling manager, after those of the
    index; its EMS global variables and outputs; and, if a zone has the changeover, the EMS internal variable of its
    air volume and the program ``init_mixed_mode``, with its program calling manager at the beginning of each
    environment. :func:`add_mixed_mode` calls it, and so do the modifiers of the parametric module after they change
    the inputs.

    :param building: The eppy or besos IDF object, with the setpoints of an index.
    :param windows: The EMS actuators of the windows of each zone, by the name of the zone in the EMS objects; None for
        those that the programs of the zones already set.
    :param output_frequencies: The reporting frequencies of the outputs; None for those of the outputs of the index of
        each zone.
    :return: The zones in mixed mode (their names in the EMS objects).
    :raises ValueError: If a zone with the inputs has no windows, or lacks the EMS sensors that its program reads
        (:func:`add_mixed_mode` adds them).
    """
    from accim.sim.ems.programs import add_program, set_program_lines

    index_names = _index_zones(building)
    zones = mixed_mode_zones(building)
    programs = _programs(building)
    sensors = _sensors(building)
    design_day = _design_day_sensor_name(building)
    with_changeover = [zone for zone, inputs in zones.items() if 'changeover_temp_diff' in inputs]
    for zone, inputs in zones.items():
        index_name = index_names[zone]
        name = f'{PROGRAM_PREFIX}{zone}'
        existing = programs.get(name.upper())
        zone_windows = list((windows or {}).get(zone) or (_zone_windows(existing) if existing is not None else []))
        load = f'{_LOAD_SENSOR}_{zone}'.upper() in sensors
        needed = ([f'{_LOAD_SENSOR}_{zone}'] if load else [f'{sensor}_{zone}' for sensor in _COIL_SENSORS])
        needed += [f'{sensor}_{zone}' for sensor in _ZONE_SENSORS]
        missing = [sensor for sensor in needed if sensor.upper() not in sensors]
        missing += [f'{actuator}_{zone}' for actuator, _ in _AIR_ACTUATORS
                    if building.getobject('EnergyManagementSystem:Actuator', f'{actuator}_{zone}') is None]
        if not zone_windows or missing or design_day is None:
            raise ValueError(f'The zone {zone!r} has the inputs of the mixed mode of the setpoints based on the PMV '
                             f'and not its EMS objects (the actuators of its windows and of the setpoints of its '
                             f'thermostat, the sensors {needed} and that of the schedule of the design days): add the '
                             f'mixed mode with accim.sim.pmv_mixed_mode.add_mixed_mode().')
        changeover = zone in with_changeover
        # The variables of the zone, before the programs that use them
        outputs = zone_outputs(index_name, load, changeover)
        variables = [f'{item.variable}_{zone}' for item in INPUTS if item.argument in inputs]
        variables += [f'{variable}_{zone}' for variable, _, _ in outputs.values()]
        if changeover:
            variables += [f'{variable}_{zone}' for variable in STATE]
            volume = f'{_VOLUME_PREFIX}{zone}'
            if building.getobject('EnergyManagementSystem:InternalVariable', volume) is None:
                key = str(sensors[f'OpT_{zone}'.upper()].OutputVariable_or_OutputMeter_Index_Key_Name)
                building.newidfobject('EnergyManagementSystem:InternalVariable', Name=volume,
                                      Internal_Data_Index_Key_Name=key, Internal_Data_Type='Zone Air Volume')
        _declare(building, variables)
        _remove_former(building, index_name, zone, variables, outputs, changeover)
        lines = program_lines(index_name, zone, zone_windows, load=load, changeover=changeover, design_day=design_day)
        if existing is None:
            add_program(building, name, lines)
        elif _lines(existing) != lines:
            set_program_lines(existing, lines)
        if building.getobject('EnergyManagementSystem:ProgramCallingManager', name) is None:
            building.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=name,
                                  EnergyPlus_Model_Calling_Point=_CALLING_POINT, Program_Name_1=name)
        # The outputs: each one is requested when its EMS output variable is added, and not again (a study that
        # removed some of them from its models keeps them out when the inputs change)
        frequencies = (list(output_frequencies) if output_frequencies is not None
                       else _output_frequencies(building, index_name, zone))
        for output, (variable, units, kind) in outputs.items():
            if building.getobject('EnergyManagementSystem:OutputVariable', f'{output}_{zone}') is None:
                building.newidfobject('EnergyManagementSystem:OutputVariable', Name=f'{output}_{zone}',
                                      EMS_Variable_Name=f'{variable}_{zone}', Type_of_Data_in_Variable=kind,
                                      Update_Frequency='ZoneTimestep', Units=units)
                for frequency in frequencies:
                    _add_output(building, '*', f'{output}_{zone}', str(frequency).capitalize())
    # The state of the changeover, 0 at the beginning of each environment
    init = building.getobject('EnergyManagementSystem:Program', INIT_PROGRAM)
    manager = building.getobject('EnergyManagementSystem:ProgramCallingManager', INIT_PROGRAM)
    if not with_changeover:
        for existing in (init, manager):
            if existing is not None:
                building.removeidfobject(existing)
    else:
        lines = init_program_lines(with_changeover)
        if init is None:
            add_program(building, INIT_PROGRAM, lines)
        elif _lines(init) != lines:
            set_program_lines(init, lines)
        if manager is None:
            building.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=INIT_PROGRAM,
                                  EnergyPlus_Model_Calling_Point='BeginNewEnvironment', Program_Name_1=INIT_PROGRAM)
    return list(zones)


def set_mixed_mode_inputs(building: IDF, **arguments: Any) -> List[str]:
    """Change the inputs of the mixed mode of all the zones of a model that have it (the lines of their programs
    ``set_zone_input_data_<zone>``), and write its EMS code again (:func:`set_mixed_mode_code`): for the modifiers of
    the parametric module, which give the parameters of a simulation one after the other, in any order.
    ``changeover_temp_diff`` gives the changeover to the zones, with the other arguments of the changeover given, those
    that the zones have, or the defaults; the other arguments of the changeover change those of the zones that have
    it, and in a zone without it they wait in its program for ``changeover_temp_diff``, which can come later (until
    then the zone has no changeover). The two temperature differences of the opening factor are checked against each
    other only if both are given: one of them alone can cross that which the zones have, and with the maximum
    difference below the minimum one the opening factor is a step at the maximum one (1 below it, and
    ``min_opening_factor`` from it).

    :param building: The eppy or besos IDF object, in mixed mode with the setpoints of an index.
    :param arguments: The arguments (those of :data:`INPUTS`), one value of each for all the zones; None keeps it.
    :return: The zones in mixed mode.
    :raises ValueError: If an argument is not valid, or the model has no zones in mixed mode. Nothing changes then.
    """
    given = {name: value for name, value in arguments.items() if value is not None}
    check_arguments(arguments)
    zones = mixed_mode_zones(building)
    if not zones:
        raise ValueError('The model has no zones in mixed mode with the setpoints based on the PMV: add it with '
                         'mixed_mode=True in the function of the setpoints, or with '
                         'accim.sim.pmv_mixed_mode.add_mixed_mode().')
    programs = _programs(building)
    for zone, inputs in zones.items():
        values = {**inputs, **given}
        pending = [name for name in CHANGEOVER_ARGUMENTS[1:] if name in values]
        _write_inputs(programs[f'{_INPUT_PROGRAM_PREFIX}{zone}'.upper()], zone, values, pending)
    return set_mixed_mode_code(building)


def _sets_one_of(line: str, names: Iterable[str]) -> bool:
    match = re.match(r'^\s*set\s+([A-Za-z0-9_]+)\s*=', line, re.IGNORECASE)
    return bool(match) and match.group(1).upper() in names


def _write_inputs(program, zone: str, values: Mapping[str, Any], pending: Sequence[str] = ()) -> None:
    """Write the inputs of the mixed mode of a zone at the end of its program ``set_zone_input_data_<zone>``, in place
    of those that it has (see :func:`_input_lines`)."""
    from accim.sim.ems.programs import set_program_lines

    own = {f'{item.variable}_{zone}'.upper() for item in INPUTS}
    kept = [line for line in _lines(program) if not _sets_one_of(line, own)]
    set_program_lines(program, kept + _input_lines(zone, values, pending))


def _release_design_day_actuators(building: IDF, component_type: str, gone: Callable[[str], bool]) -> List[str]:
    """Take some actuators away from the program ``CloseWindowsOnDesignDays`` of a model
    (:mod:`accim.sim.ems.design_days`), with their lines: those of a component type whose component ``gone`` says. The
    program and its calling manager are removed if it closes nothing else.

    :param component_type: 'AirFlow Network Window/Door Opening' or 'Zone Ventilation'.
    :param gone: The function that says whether the actuator of a component (its unique name, in upper case) goes.
    :return: The actuators removed.
    """
    from accim.sim.ems.design_days import PROGRAM
    from accim.sim.ems.programs import set_program_lines

    program = building.getobject('EnergyManagementSystem:Program', PROGRAM)
    if program is None:
        return []
    set_line = re.compile(r'^set\s+(\S+)\s*=', re.IGNORECASE)
    named = {match.group(1).upper() for match in (set_line.match(line) for line in _lines(program)) if match}
    removed = []
    for actuator in list(building.idfobjects['EnergyManagementSystem:Actuator']):
        if (str(actuator.Name).upper() in named
                and str(actuator.Actuated_Component_Type).strip().upper() == component_type.upper()
                and gone(str(actuator.Actuated_Component_Unique_Name).strip().upper())):
            removed.append(str(actuator.Name))
            building.removeidfobject(actuator)
    if not removed:
        return []
    gone = {name.upper() for name in removed}
    kept = [line for line in _lines(program)
            if not (set_line.match(line) and set_line.match(line).group(1).upper() in gone)]
    if any(set_line.match(line) for line in kept):
        set_program_lines(program, kept)
    else:
        building.removeidfobject(program)
        manager = building.getobject('EnergyManagementSystem:ProgramCallingManager', PROGRAM)
        if manager is not None:
            building.removeidfobject(manager)
    return removed


def _release_design_day_windows(building: IDF, components: Iterable[str]) -> List[str]:
    """Take some windows away from the program ``CloseWindowsOnDesignDays`` of a model, with their actuators: those
    that the mixed mode takes, which closes them on the design days itself (two EMS actuators of a window would undo
    each other).

    :param components: The names of the windows and doors (those of their AirflowNetwork surfaces).
    :return: The actuators removed.
    """
    taken = {component.upper() for component in components}
    return _release_design_day_actuators(building, 'AirFlow Network Window/Door Opening', taken.__contains__)


def _release_replaced_ventilation(building: IDF) -> List[str]:
    """Take away from the program ``CloseWindowsOnDesignDays`` of a model the actuators of the flow rates of the
    instances of natural ventilation objects that the model no longer has, with which EnergyPlus would stop: the mixed
    mode replaces an object of a ZoneList or SpaceList with one object per zone or space
    (:func:`accim.sim.windows.control_ventilation_objects`), and the instances of those of a ZoneList have other names
    where its zones have Space objects (EnergyPlus names those of the list after the spaces, ``<space> <name>``). The
    new objects are those of the occupied zones, which the mixed mode closes on the design days itself. The actuators
    of the other instances stay: the flow rate of an instance and the schedule with which the mixed mode opens it are
    two components, and on the design days the flow is 0 with both.

    :return: The actuators removed.
    """
    from accim.sim.windows import ventilation_instances

    zones = [str(zone.Name) for zone in building.idfobjects['Zone']]
    instances = {instance.upper() for instance, _, _ in ventilation_instances(building, zones)}
    return _release_design_day_actuators(building, 'Zone Ventilation', lambda component: component not in instances)


def _model_name(building: IDF) -> Optional[str]:
    """The name of the file of a model, for the messages (None if it was not read from a file)."""
    path = getattr(building, 'idfname', None)
    return os.path.basename(str(path)) if isinstance(path, (str, os.PathLike)) and str(path) else None


def _has_vrf_coils(building: IDF, zone: str) -> bool:
    """True if a zone has the coils of a VRF system of accim, whose rates the EMS reads."""
    return all(building.getobject(object_type, name.format(zone=zone)) is not None
               for name, _, object_type in _COIL_SENSORS.values())


def _add_sensor(building: IDF, name: str, key: str, variable: str) -> None:
    if building.getobject('EnergyManagementSystem:Sensor', name) is None:
        building.newidfobject('EnergyManagementSystem:Sensor', Name=name,
                              OutputVariable_or_OutputMeter_Index_Key_Name=key,
                              OutputVariable_or_OutputMeter_Name=variable)


def add_mixed_mode(
        building: IDF,
        ventilation_setpoint_offset: Any = DEFAULTS['ventilation_setpoint_offset'],
        min_outdoor_temp: Any = DEFAULTS['min_outdoor_temp'],
        max_wind_speed: Any = DEFAULTS['max_wind_speed'],
        opening_factor_max_temp_diff: Any = DEFAULTS['opening_factor_max_temp_diff'],
        opening_factor_min_temp_diff: Any = DEFAULTS['opening_factor_min_temp_diff'],
        min_opening_factor: Any = DEFAULTS['min_opening_factor'],
        changeover_temp_diff: Any = DEFAULTS['changeover_temp_diff'],
        changeover_lock_time: Any = DEFAULTS['changeover_lock_time'],
        changeover_trial_time: Any = DEFAULTS['changeover_trial_time'],
        changeover_trial_tolerance: Any = DEFAULTS['changeover_trial_tolerance'],
        changeover_max_air_changes: Any = DEFAULTS['changeover_max_air_changes'],
        output_frequencies: Optional[Sequence[str]] = None,
        hvac_sensors: Optional[str] = None,
        verbose: bool = True,
) -> List[str]:
    """Add the mixed mode to a model with the setpoints of an index derived from the PMV (see the module): the EMS
    opens and closes the windows of its occupied zones, whose thermostats have no setpoints while their windows have an
    opening. The functions of the setpoints call it with ``mixed_mode=True``
    (:func:`accim.sim.apmv.apply_apmv_setpoints`...); it also takes a model that already has the setpoints, or the
    mixed mode: its inputs are then those of this call (a zone without ``changeover_temp_diff`` in it loses its
    changeover, with its outputs), and its windows, sensors and outputs stay.

    The windows are those that mixed mode takes in the ACCIS (:mod:`accim.sim.windows`), and the model changes as
    there: the occupant ventilation controls of the AirflowNetwork windows and the hybrid ventilation managers are
    removed, and the natural ventilation objects open with a schedule of their zone, without their own limits. A zone
    without windows is only air-conditioned, with a warning. Besides the outputs of the programs, the model gets those
    of the opening factors of the windows and of the air changes of the ventilation and, at timestep frequency, those
    of the air temperature setpoints of the thermostats of the zones in mixed mode (:data:`THERMOSTAT_OUTPUTS`).

    Each argument is one number for all the zones, or a dictionary {zone: number} (the keys of
    :func:`accim.sim.apmv.get_available_target_names`), whose missing zones take the default of the argument.

    :param building: The eppy or besos IDF object, with the setpoints of an index.
    :param ventilation_setpoint_offset: What is added to the middle of the heating and cooling setpoints of the index
        (with their tolerances) for the ventilation setpoint, above which the windows open; on the scale of the index.
    :param min_outdoor_temp: The outdoor air temperature (°C) at or below which the windows stay closed. The default,
        -50, is no limit.
    :param max_wind_speed: The wind speed (m/s) above which the windows stay closed. The default, 50, is no limit.
    :param opening_factor_max_temp_diff: The difference between the temperatures of the zone and of the outdoor air (K)
        from which the windows open by ``min_opening_factor``.
    :param opening_factor_min_temp_diff: The difference (K) up to which the windows open fully.
    :param min_opening_factor: The opening factor of the windows from ``opening_factor_max_temp_diff``, between 0 and
        1; 1 opens them fully in every case, and with 0 they are shut from that difference.
    :param changeover_temp_diff: None (the default) for no changeover. With a number (K, 0 or more), the windows of a
        zone also open when its coil cooled in the previous timestep and the outdoor air is cooler than the zone by
        this difference or more, with the other conditions of the windows.
    :param changeover_lock_time: The time (minutes) without another changeover after the open windows of a zone close
        because its index reaches its cooling setpoint; 0 for no lock.
    :param changeover_trial_time: The time (minutes) after a changeover in which the windows stay open with the index
        up to ``changeover_trial_tolerance`` above the cooling setpoint.
    :param changeover_trial_tolerance: How far above its cooling setpoint the index of a zone can be for a changeover
        and during its trial, on the scale of the index.
    :param changeover_max_air_changes: 0 (the default) for no condition; with a number above 0 (air changes per hour),
        the changeover is tried only if that number of air changes of outdoor air could take the load that the coil had
        in the previous timestep.
    :param output_frequencies: The reporting frequencies of the outputs of the mixed mode; None for those of the
        outputs of the index of each zone.
    :param hvac_sensors: None (the default) to read the HVAC system of each zone from the coils of its VRF system of
        accim if it has one, and from the load to the setpoints of its thermostat otherwise (in a model that has the
        mixed mode already, from what its programs read); 'load' for the load in every zone, also in the zones of a
        model in mixed mode that read their coils.
    :param verbose: True to print what is added.
    :return: The zones in mixed mode (their names in the EMS objects): those with windows.
    :raises ValueError: If an argument is not valid, the model has no setpoints of an index, or it has the ACCIS in
        mixed mode, whose programs open and close its windows. Nothing changes then.
    """
    from accim.sim.ems.design_days import _design_day_sensor
    from accim.sim.model import AccimModel
    from accim.sim.pmv_index import _resolve_targets
    from accim.sim.windows import afn_openings, uses_airflow_network

    if hvac_sensors not in (None, 'load'):
        raise ValueError(f"hvac_sensors must be None or 'load', not {hvac_sensors!r}.")
    arguments = dict(
        ventilation_setpoint_offset=ventilation_setpoint_offset, min_outdoor_temp=min_outdoor_temp,
        max_wind_speed=max_wind_speed, opening_factor_max_temp_diff=opening_factor_max_temp_diff,
        opening_factor_min_temp_diff=opening_factor_min_temp_diff, min_opening_factor=min_opening_factor,
        changeover_temp_diff=changeover_temp_diff, changeover_lock_time=changeover_lock_time,
        changeover_trial_time=changeover_trial_time, changeover_trial_tolerance=changeover_trial_tolerance,
        changeover_max_air_changes=changeover_max_air_changes)
    targets = _resolve_targets(building)
    by_key = _zone_arguments(arguments, [target['df_key'] for target in targets])
    index_names = _index_zones(building)
    without = [target['df_key'] for target in targets if target['ems_suffix'] not in index_names]
    if without or not targets:
        raise ValueError(f'The zones {without} have no setpoints of an index derived from the PMV, which the mixed '
                         f'mode needs: apply them first (accim.sim.apmv.apply_apmv_setpoints, apply_epmv_setpoints or '
                         f'apply_pmv_setpoints), or give mixed_mode=True to them.')
    _check_accis(building)
    programs = _programs(building)
    existing = mixed_mode_zones(building)
    if existing:
        # A model that has it already: its inputs are those of this call, and its programs follow them (a zone without
        # changeover_temp_diff in this call loses its changeover). With hvac_sensors='load', the zones that read their
        # coils read the load to the setpoints of their thermostats from now on
        for target in targets:
            suffix = target['ems_suffix']
            if suffix not in existing:
                continue
            _write_inputs(programs[f'{_INPUT_PROGRAM_PREFIX}{suffix}'.upper()], suffix,
                          dict(by_key[target['df_key']], mixed_mode=1))
            if hvac_sensors == 'load':
                for sensor in _COIL_SENSORS:
                    coil = building.getobject('EnergyManagementSystem:Sensor', f'{sensor}_{suffix}')
                    if coil is not None:
                        building.removeidfobject(coil)
                _add_sensor(building, f'{_LOAD_SENSOR}_{suffix}', target['zone_name'], _LOAD_OUTPUT)
        return set_mixed_mode_code(building, output_frequencies=output_frequencies)

    # 1. The windows: those of the occupied zones, which the EMS takes (the program of the design days of the VRF
    # systems of accim gives them up first: its actuators would release them on the other days)
    zones = list(dict.fromkeys(target['zone_name'] for target in targets))
    if uses_airflow_network(building):
        released = _release_design_day_windows(building, [surface for surface, _ in afn_openings(building, zones)])
        if released and verbose:
            print(f'The windows of mixed mode are no longer closed by CloseWindowsOnDesignDays: the EMS actuators '
                  f'{released} have been removed.')
    had_limits = building.getobject('ScheduleTypeLimits', 'Fractional') is not None
    model = AccimModel(building, 'vrf_mm', 'pmv', verbose=verbose, name=_model_name(building),
                       ems_names_begin_with_zone=False)
    suffix_of_zone = {target['zone_name'].upper(): target['ems_suffix'] for target in targets}
    windows: Dict[str, List[str]] = {}
    for window, original, zone in zip(model.windows, model.windows_orig, model.window_zones):
        actuator = f'{ACTUATOR_PREFIX}{window}'
        if building.getobject('EnergyManagementSystem:Actuator', actuator) is None:
            if model.natural_ventilation_type == 'Scheduled':
                component, kind, control = model.scheduled_ventilation[original], 'Schedule:Constant', 'Schedule Value'
            else:
                component, kind, control = original, 'AirFlow Network Window/Door Opening', 'Venting Opening Factor'
            building.newidfobject('EnergyManagementSystem:Actuator', Name=actuator,
                                  Actuated_Component_Unique_Name=component, Actuated_Component_Type=kind,
                                  Actuated_Component_Control_Type=control)
        windows.setdefault(suffix_of_zone[zone.upper()], []).append(actuator)
    if not windows:
        warnings.warn('The EMS cannot open the windows of the model in mixed mode: its occupied zones have neither '
                      'exterior windows, doors or glass doors with AirflowNetwork openings (with an AirflowNetwork '
                      'that simulates the multizone airflows) nor natural ventilation objects '
                      '(ZoneVentilation:WindandStackOpenArea, or ZoneVentilation:DesignFlowRate of the type Natural). '
                      'The model stays fully air-conditioned.', UserWarning, stacklevel=3)
        # (as it was: without the limits of the schedules of the windows, which the scan of the model adds)
        limits = building.getobject('ScheduleTypeLimits', 'Fractional')
        if limits is not None and not had_limits:
            building.removeidfobject(limits)
        return []
    if model.natural_ventilation_type == 'Scheduled':
        released = _release_replaced_ventilation(building)
        if released and verbose:
            print(f'The EMS actuators {released} of CloseWindowsOnDesignDays have been removed: the mixed mode has '
                  f'replaced their natural ventilation objects of a list of zones with one object per zone.')

    # 2. The sensors of the zones with windows and the actuators of the setpoints of their thermostats, and the sensor
    # of the design days
    _design_day_sensor(model)
    for target in targets:
        suffix, zone = target['ems_suffix'], target['zone_name']
        if suffix not in windows:
            continue
        for sensor, variable in _ZONE_SENSORS.items():
            _add_sensor(building, f'{sensor}_{suffix}', zone, variable)
        if hvac_sensors is None and _has_vrf_coils(building, zone):
            for sensor, (name, variable, _) in _COIL_SENSORS.items():
                _add_sensor(building, f'{sensor}_{suffix}', name.format(zone=zone), variable)
        else:
            _add_sensor(building, f'{_LOAD_SENSOR}_{suffix}', zone, _LOAD_OUTPUT)
        for actuator, control in _AIR_ACTUATORS:
            if building.getobject('EnergyManagementSystem:Actuator', f'{actuator}_{suffix}') is None:
                building.newidfobject('EnergyManagementSystem:Actuator', Name=f'{actuator}_{suffix}',
                                      Actuated_Component_Unique_Name=zone, Actuated_Component_Type=_AIR_ACTUATOR_TYPE,
                                      Actuated_Component_Control_Type=control)

    # 3. The inputs of each zone with windows, in its program set_zone_input_data_<zone>
    for target in targets:
        suffix = target['ems_suffix']
        if suffix not in windows:
            continue
        _write_inputs(programs[f'{_INPUT_PROGRAM_PREFIX}{suffix}'.upper()], suffix,
                      dict(by_key[target['df_key']], mixed_mode=1))

    # 4. The programs, with their variables, calling managers and outputs; and the outputs of the windows
    written = set_mixed_mode_code(building, windows, output_frequencies)
    scheduled = model.natural_ventilation_type == 'Scheduled'
    zone_names = {target['ems_suffix']: target['zone_name'] for target in targets}
    for suffix in written:
        frequencies = (list(output_frequencies) if output_frequencies is not None
                       else _output_frequencies(building, index_names[suffix], suffix))
        for frequency in frequencies:
            frequency = str(frequency).capitalize()
            if frequency.upper() == 'TIMESTEP':
                # The air temperature setpoints that the thermostat follows, which the EMS sets while the windows
                # have an opening and gives back afterwards: at timestep frequency only, at which check 2 of
                # verify_accim_simulation looks at them (their means of an hour mix -100 or 100 °C with the others)
                for variable in THERMOSTAT_OUTPUTS:
                    _add_output(building, zone_names[suffix], variable, frequency)
            if scheduled:
                for schedule in model.scheduled_ventilation.values():
                    _add_output(building, schedule, 'Schedule Value', frequency)
                _add_output(building, '*', 'Zone Ventilation Standard Density Air Change Rate', frequency)
            else:
                _add_output(building, '*', 'AFN Surface Venting Window or Door Opening Factor', frequency)
                _add_output(building, '*', 'AFN Zone Ventilation Air Change Rate', frequency)
    if verbose:
        print(f'Added the mixed mode of the setpoints based on the PMV to the zones {written}: the programs '
              f'{[PROGRAM_PREFIX + zone for zone in written]}.')
    return written
