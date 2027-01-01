# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Mixed mode with the setpoints based on the PMV (those of the aPMV, of the ePMV and of the PMV with Fanger
thermostats, :mod:`accim.sim.pmv_index`): the windows that the EMS opens and closes, with neither heating nor cooling
while they are open (asked by the author on 2026-12-24; ``notes/decisions.md`` and ``DEVLOG.md``, the entries of that
day).

Without it (``mixed_mode=False``, the default of :func:`accim.sim.apmv.apply_apmv_setpoints`,
:func:`accim.sim.apmv.apply_epmv_setpoints`, :func:`accim.sim.apmv.apply_pmv_setpoints` and
:func:`accim.sim.pmv_index.apply_pmv_index_setpoints`), the models are those of before: fully air-conditioned, with
the windows under the control of the model, which nothing relates to the coils (in a year of the sample model in
Seville with the setpoints of the aPMV, its coils had load with the windows open 470 and 500 h in its two zones).

With ``mixed_mode=True``, the EMS takes the windows of the occupied zones (those that mixed mode takes in the ACCIS,
:mod:`accim.sim.windows`: the AirflowNetwork openings of their exterior surfaces, or their natural ventilation objects)
and each zone with windows gets a program, ``apply_mixed_mode_<zone>``, which runs at the beginning of each timestep
after the programs of the index (:func:`program_lines`). It never opens them in a zone without occupants, nor on the
design days (on which the zones are air-conditioned with the windows closed, so that EnergyPlus sizes the HVAC systems
so). When they open is what ``mixed_mode_control`` says, as in the ACCIS (:mod:`accim.sim.ems.mixed_mode_control`).

**With 'default'** (the default), the windows of a zone are open in a timestep if:

- its HVAC system neither heated nor cooled in the previous timestep: the coils of its VRF system of accim
  (:func:`accim.sim.apmv.add_vrf_system`) had no load or, with another HVAC system, its thermostat asked for none
  (the load to its setpoints);
- its index (the aPMV, the ePMV or the PMV of the zone, that of the previous timestep) is above its ventilation
  setpoint and below its cooling setpoint. The ventilation setpoint is the middle of the heating and cooling setpoints
  of the index of the timestep (with their tolerances), plus ``ventilation_setpoint_offset``: 0, neutral, with the
  defaults;
- the outdoor air is cooler than the zone (its operative temperature) and warmer than ``min_outdoor_temp``, and the
  wind speed is not above ``max_wind_speed``.

In a zone that nothing cools (its HVAC system, not one of accim, only heats, or there is none:
:func:`accim.sim.hvac.existing.zones_without_cooling`), only the heating counts as the HVAC system on, and the index can
be above its cooling setpoint too; and 'rule' does not ask whether the zone would stay below that setpoint. As in the
ACCIS, since 2026-12-29. Such a zone can be very far above its setpoints (up to 55 °C in a year of the sample model with
electric radiators in Seville), so its program also reads the aPMV beyond its scale (:func:`_beyond_the_scale_lines`)
and takes the heating setpoint of the rule from the thermostat (:func:`_low_temperature_lines`).

**With 'rule'** (since 2026-12-28, asked by the author), they are open if the rule of the ACCIS
(:func:`accim.sim.ems.window_rule.rule_lines`) expects that the zone stays within its setpoints with them, also when its
coil was cooling. The rule compares temperatures, and the setpoints here are on the scale of the index, so in every
timestep the program turns the three setpoints (heating, cooling and ventilation) into operative temperatures: that of
the zone, plus what is left of the index to each of them divided by how much the index grows for each kelvin. That
growth is the one of the Fanger thermostat of the zone: EnergyPlus calculates the air temperatures with which the PMV
would be that of each setpoint, which the EMS reads, and a kelvin of the air is half a kelvin of the operative
temperature. It is measured in every timestep in which the thermostat has the setpoints, and the last one is kept while
the windows are open; until the first one, it is :data:`INITIAL_GROWTH`. As the index of the timestep is the starting
point, that growth matters only for how far the setpoints are, not for whether the zone is beyond them.

Two things follow from it. The rule does not foresee what the outdoor air does to the index other than by the
temperature: its humidity and its speed. And the setpoints of an index are close to each other as temperatures (2 to
3 K with -0.5 and 0.5 in a year of the sample model in Seville, and 0.4 to 1.5 K in a house with the ePMV), so with a
narrow band the rule expects that the open windows would take the zone out of it, and opens them little or never. A
setpoint beyond the minimum or the maximum dry-bulb temperature of the thermostat (12.8 and 40 °C in the VRF systems of
accim) is that limit for the thermostat and for the rule.

How much they open is what ``ventilation_control`` says, with two of the codes of the ACCIS. **With 2**, by the opening
factor of its ventilation controls 2 and 3: 1 while the outdoor air is less than ``opening_factor_min_temp_diff`` cooler
than the zone, ``min_opening_factor`` from ``opening_factor_max_temp_diff``, and between them in a line
(``min_opening_factor=1`` opens them fully in every case).

**With 4** (the default, by the decision of the author of 2026-12-29), by the automatic opening of the ACCIS
(:mod:`accim.sim.ems.auto_opening`), which does not use those three arguments: in every timestep, what holds the zone at
its ventilation setpoint, from the heat balance of its air. The lines are those of the ACCIS
(:func:`accim.sim.ems.auto_opening.opening_lines`), and the ventilation setpoint, the operative temperature to which the
program turns that of the index, as for 'rule'. If the growth of the index is not exactly that one, the zone gets there
faster or slower, but to the same place: the temperature is that of the zone where its index is at the setpoint. The
mode says when, with other conditions than those of above:

- 'default': the windows open if the zone needs an opening to be held at its ventilation setpoint (of 0.3 % or more),
  and stay open while it needs one of 0.1 % or more, also at that setpoint; the index has to be below the cooling
  setpoint, and the HVAC system off, as with 2.
- 'rule': those of the ACCIS with this opening (:func:`accim.sim.ems.window_rule.automatic_rule_lines`), which expects
  how warm the zone would be with it. One of them is not that of the ACCIS: with the windows open, the zone has to be
  below its cooling setpoint too, but not in the first half an hour (:data:`JUST_OPEN`; a timestep, if it is longer). In
  its first timestep an opening counts on the largest flow of air of late, so the windows open about a third of what
  the zone needs, and it takes two or three timesteps to get to its ventilation setpoint; and a zone that its coil keeps
  at the cooling setpoint is about 1 K above the ventilation one, since these setpoints are close to each other, so it
  goes above the first one meanwhile. With that condition from the second timestep the windows closed then, the coil
  worked for a timestep, and they opened again: in a year of the sample model in Seville (-0.5 and 0.5), 363 and 365 of
  the 591 and 601 openings of its two zones lasted one timestep; now, 22 and 23 of 284 and 287. With 10 minutes there
  were 315 and 323 openings, and in two weeks of April with -0.2 and 0.2, 86 and 97 instead of 17 and 21. Without a
  limit, a zone whose windows give less than what is expected of them would stay above its cooling setpoint (the ACCIS
  has none, and expects less of the windows in a calm).

**EnergyPlus before 9.6** calculates the PMV of a timestep with the air temperature of the timestep before, and with the
radiant temperature of its own (measured on 2026-12-29 with 8.9, 9.0 and 9.4; not so with 9.6 and from 25.1 to 26.2). If
the setpoints of the index are taken from the operative temperature of the zone, the windows open too much and too
little by turns: in two weeks of April of the sample model in Seville with EnergyPlus 9.4, 'rule' and the automatic
opening, the aPMV of its two zones was 0.083 and 0.066 from its ventilation setpoint on average while the windows were
open a part, and 1.19 below it at most. So in the models of those versions (:func:`_has_older_air`) the program of a
zone with 'rule' or with the automatic opening starts from the operative temperature of the zone with the air of that
PMV, which the outputs of the People object tell (:func:`_temperature_lines`): 0.056 and 0.042, and 0.57 at most (0.036
and 0.028, and 0.19, with EnergyPlus 25.1). What is left of the difference is of the automatic opening, whose mean
radiant temperature is that of the timestep before in EnergyPlus 9.4, and that of the timestep that begins from 9.6 on:
with the former, EnergyPlus 25.1 gives 0.054 and 0.040.

In every timestep in which the windows of a zone have an opening, its thermostat has no setpoints, so its HVAC system
neither heats nor cools: the schedules of its PMV setpoints have -100 and 100, those of a zone without occupants, and
the EMS also sets its air temperature setpoints to -100 and 100 °C (the actuators ``Zone Comfort Control``, which are
Null in the other timesteps: the thermostat has them back), since with the PMV setpoints alone a Fanger thermostat keeps
the air between its minimum and maximum dry-bulb temperatures, and its coil heated the zone that the open windows had
cooled. It is ``hvac_off_with_windows_open`` of the ACCIS (:mod:`accim.sim.ems.hvac_off`), which is not an option here,
since this mixed mode has no earlier results to keep.

The inputs are lines of the program ``set_zone_input_data_<zone>`` of each zone (:data:`INPUTS`: ``mixed_mode_<zone>``,
1; 0 keeps its windows closed, as HVAC mode 0 of the ACCIS), which the parametric module changes
(:func:`set_mixed_mode_inputs`). :func:`set_mixed_mode_code` writes the programs of the zones from them. A zone always
has that of its ventilation control; in the models that accim wrote until 2026-12-29, a zone without it has 2, which was
the default then (:func:`mixed_mode_zones`).

The outputs of each zone are those of its program (:func:`zone_outputs`: the hours with its windows open, its
ventilation setpoint, the opening factor and what the EMS read; with 'rule', what the rule decided; with the automatic
opening, the opening that the zone needs and the two heats that it is the quotient of; and with either of them, the
setpoints as operative temperatures and the growth of the index, and in the models of EnergyPlus before 9.6 the
operative temperature from which they start), the opening factors of its windows and the air changes of its ventilation,
and, at timestep frequency only, the air temperature setpoints that its thermostat follows (:data:`THERMOSTAT_OUTPUTS`).
Check 2 of :func:`accim.utils.verification.verify_accim_simulation` follows both modes with them, and checks that the
thermostat has no setpoints while the windows have an opening, that it has them back afterwards, and that nothing heats
nor cools the zone meanwhile.

The windows are those of the model, with their geometry: the EMS gives them an opening factor, and EnergyPlus the
airflow. The program ``CloseWindowsOnDesignDays`` of :func:`accim.sim.apmv.add_vrf_system`
(:mod:`accim.sim.ems.design_days`) no longer closes the windows that this mixed mode takes, which closes them itself:
two EMS actuators of a window would undo each other. It goes on closing (since 2026-12-26, also if the model had it
not) those of the zones with thermostats without occupants, which this mixed mode leaves to the model and whose HVAC
systems EnergyPlus also sizes.

From 2026-12-24 to 2026-12-28 (never in a published version) it had a changeover from the cooling to the windows, with a
trial and a lock (``changeover_temp_diff``...), whose place the rule has taken.
"""

import itertools
import numbers
import os
import re
import warnings
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from accim._stack_level import find_stack_level
from accim.sim.arguments import OPENING_FACTOR_ARGUMENTS
from accim.sim.ems import auto_opening
from accim.sim.ems.auto_opening import (
    AUTOMATIC_OPENING,
    OpeningNames,
    opening_lines,
    openings_out_of_proportion,
    warn_openings_out_of_proportion,
)
from accim.sim.ems.mixed_mode_control import CONTROLS, RULE, _gives, check_control, check_no_changeover
from accim.sim.ems.own_names import check_own_ems_names
from accim.sim.ems.window_rule import AUTOMATIC_OUTPUTS as _RULE_AUTOMATIC_OUTPUTS
from accim.sim.ems.window_rule import STATE as _RULE_STATE
from accim.sim.ems.window_rule import RuleNames, automatic_rule_lines, rule_lines, start_lines
from accim.sim.ems.window_rule import init_program_lines as _init_rule_lines

__all__ = [
    'ACTUATOR_PREFIX',
    'ARGUMENTS',
    'AUTOMATIC_OUTPUTS',
    'AUTOMATIC_STATE',
    'DEFAULTS',
    'FIRST_VERSION_WITH_PRESENT_AIR',
    'INITIAL_GROWTH',
    'INIT_PROGRAM',
    'INPUTS',
    'INPUT_PROGRAM_PREFIX',
    'JUST_OPEN',
    'MixedModeInput',
    'OLDER_AIR_OUTPUTS',
    'PROGRAM_PREFIX',
    'RULE_OUTPUTS',
    'STATE',
    'THERMOSTAT_OUTPUTS',
    'TIMESTEP_OUTPUTS',
    'VENTILATION_CONTROLS',
    'add_mixed_mode',
    'check_arguments',
    'check_call',
    'check_parameters',
    'has_mixed_mode',
    'init_program_lines',
    'mixed_mode_zones',
    'program_lines',
    'program_with_older_air',
    'program_without_cooling',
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
    """

    argument: str
    variable: str
    default: Any


#: The ventilation control of the opening factor by the difference between the indoor and outdoor temperatures, with
#: the code of the ACCIS. It was the default until 2026-12-29, and its input was not written then: it is that of the
#: zones that do not say it (:func:`mixed_mode_zones`)
_BY_TEMPERATURES = 2
#: The ventilation controls of this mixed mode (``ventilation_control``): that one, and the automatic opening (4, the
#: default)
VENTILATION_CONTROLS = (_BY_TEMPERATURES, AUTOMATIC_OPENING)
#: The inputs, in the order of their lines in ``set_zone_input_data_<zone>``. The defaults of the windows are those of
#: AddAccis (no limit of the outdoor temperature nor of the wind speed, and its opening factor for ventilation control
#: 2; provisional choices of 2026-12-24, ``notes/decisions.md``), with the automatic opening. ``mixed_mode_control``
#: has its code there (:data:`accim.sim.ems.mixed_mode_control.CONTROLS`)
INPUTS = (
    MixedModeInput('mixed_mode', 'mixed_mode', 1),
    MixedModeInput('mixed_mode_control', 'mixed_mode_control', 'default'),
    MixedModeInput('ventilation_control', 'ventilation_control', AUTOMATIC_OPENING),
    MixedModeInput('ventilation_setpoint_offset', 'vent_sp_offset', 0),
    MixedModeInput('min_outdoor_temp', 'min_outdoor_temp', -50),
    MixedModeInput('max_wind_speed', 'max_wind_speed', 50),
    MixedModeInput('opening_factor_max_temp_diff', 'vof_max_temp_diff', 6),
    MixedModeInput('opening_factor_min_temp_diff', 'vof_min_temp_diff', 1),
    MixedModeInput('min_opening_factor', 'vof_min', 0.25),
)
#: The arguments of the mixed mode (without ``mixed_mode`` itself), and their defaults
ARGUMENTS = tuple(item.argument for item in INPUTS[1:])
DEFAULTS = {item.argument: item.default for item in INPUTS[1:]}
_BY_ARGUMENT = {item.argument: item for item in INPUTS}

#: The program with the inputs of each zone (those of the setpoints too) is this prefix and the name of the zone in the
#: EMS objects
INPUT_PROGRAM_PREFIX = 'set_zone_input_data_'
#: The program of each zone in mixed mode is this prefix and the name of the zone in the EMS objects
PROGRAM_PREFIX = 'apply_mixed_mode_'
#: The program that sets the state of the zones with 'rule' or with the automatic opening at the beginning of each
#: environment
INIT_PROGRAM = 'init_mixed_mode'
#: The EMS actuator of the opening of a window or door is this prefix and its name in the EMS objects
ACTUATOR_PREFIX = 'VentOpenFact_'
#: What the index grows for each kelvin of the operative temperature until the thermostat of the zone says it (that of
#: the PMV of a person with 1.2 met, 0.5 clo and 0.1 m/s at 25 °C; 0.22 with 1 clo at 22 °C)
INITIAL_GROWTH = 0.3
#: What the setpoints as operative temperatures keep of each zone: what the index grows for each kelvin, and the
#: difference between its setpoints if the thermostat had them in the previous timestep (0 if it had none)
_GROWTH_STATE = ('index_per_k', 'mm_band')
#: The variables that each zone with 'rule' keeps (``<variable>_<zone>``): those of the rule
#: (:data:`accim.sim.ems.window_rule.STATE`) and those of the growth of the index
STATE = (*_RULE_STATE, *_GROWTH_STATE)
#: And those of each zone with the automatic opening, with 'default' or with 'rule': those of
#: :data:`accim.sim.ems.auto_opening.STATE` in the place of those of the rule
AUTOMATIC_STATE = (*auto_opening.STATE, *_GROWTH_STATE)
#: With 'rule' and the automatic opening, what is left of the time in which the windows have just opened (hours; set
#: when they open), and that time: half an hour, or a timestep if it is longer (see the module)
_JUST_OPEN = 'mm_just_open'
JUST_OPEN = 0.5

#: The outputs of the setpoints as operative temperatures, of the zones with 'rule' or with the automatic opening
_TEMPERATURE_OUTPUTS = {
    'Mean Radiant Temperature Read by the EMS': ('radt_read', 'C'),
    'Heating Setpoint as an Operative Temperature': ('mm_low_t', 'C'),
    'Cooling Setpoint as an Operative Temperature': ('mm_high_t', 'C'),
    'Ventilation Setpoint as an Operative Temperature': ('mm_vsp_t', 'C'),
    'Growth of the Index per Kelvin': ('index_per_k', '1/K'),
}
#: The outputs of the zones with 'rule' (:func:`zone_outputs`), requested at timestep frequency only, as those of the
#: ACCIS (:data:`accim.sim.ems.mixed_mode_control.OUTPUTS`): their averages say nothing
RULE_OUTPUTS = {
    'Window Decision': ('WinReason', ''),
    'Air Temperature Read by the EMS': ('airt_read', 'C'),
    **_TEMPERATURE_OUTPUTS,
}
#: Those of the zones with the automatic opening, also at timestep frequency only: the opening and the two heats that it
#: is the quotient of (:data:`accim.sim.ems.auto_opening.OUTPUTS`). With 'rule' they have ``Window Decision`` too, and
#: ``Operative Temperature with the Windows Open`` (:data:`accim.sim.ems.window_rule.AUTOMATIC_OUTPUTS`)
AUTOMATIC_OUTPUTS = {
    **_TEMPERATURE_OUTPUTS,
    **{output: own for output, own in auto_opening.OUTPUTS.items() if output not in _TEMPERATURE_OUTPUTS},
}
#: And that of the zones with 'rule' or with the automatic opening in the models of EnergyPlus before 9.6, whose PMV has
#: the air temperature of a timestep before (:data:`FIRST_VERSION_WITH_PRESENT_AIR`)
OLDER_AIR_OUTPUTS = {'Operative Temperature of the Index': ('mm_index_t', 'C')}
#: Every output that is requested at timestep frequency only
TIMESTEP_OUTPUTS = {**RULE_OUTPUTS, **AUTOMATIC_OUTPUTS, **_RULE_AUTOMATIC_OUTPUTS, **OLDER_AIR_OUTPUTS}

#: The EMS sensors of each zone (``<sensor>_<zone>``) and the outputs of the zone that they read
_ZONE_SENSORS = {'OpT': 'Zone Operative Temperature', 'OutT': 'Zone Outdoor Air Drybulb Temperature',
                 'WindSpeed': 'Zone Outdoor Air Wind Speed'}
#: Those of the air temperatures that the thermostat of a zone follows, from which its setpoints are turned into
#: operative temperatures
_THERMOSTAT_SENSORS = {'ThermostatHeating': 'Zone Thermostat Heating Setpoint Temperature',
                       'ThermostatCooling': 'Zone Thermostat Cooling Setpoint Temperature'}
#: And those of the zones with 'rule', and of the zones with the automatic opening (with either control)
_RULE_SENSORS = {'AirT': 'Zone Mean Air Temperature', 'RadT': 'Zone Mean Radiant Temperature', **_THERMOSTAT_SENSORS}
_AUTOMATIC_SENSORS = {**auto_opening.SENSORS, **_THERMOSTAT_SENSORS}
#: The first version of EnergyPlus (of those tried: 8.9, 9.0, 9.4, 9.6 and from 25.1 to 26.2) that calculates the PMV of
#: a timestep with the air temperature of that timestep. The former ones do it with that of the timestep before, and
#: with the radiant temperature of its own (see the module)
FIRST_VERSION_WITH_PRESENT_AIR = (9, 6)
#: The EMS sensors with which the zones with 'rule' or with the automatic opening know, in the models of the versions
#: before it, the air temperature of their index: those of the People object whose PMV the EMS reads. They have that of
#: the air temperature of the zone too (``AirT_<zone>``), with which it is compared
_OLDER_AIR_SENSORS = {'PmvOpT': 'Zone Thermal Comfort Operative Temperature',
                      'PmvRadT': 'Zone Thermal Comfort Mean Radiant Temperature'}
#: The EMS internal variable of a zone with the automatic opening, the volume of its air (its own: that of the ACCIS,
#: which a model with full air-conditioning has, is ``ZAV_<zone>``)
_VOLUME = 'mm_air_volume_{zone}'
_VOLUME_TYPE = 'Zone Air Volume'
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
    """Check the arguments of the mixed mode of a zone (those that are not None): ``mixed_mode_control``, 'default' or
    'rule' (or their codes, 0 and 1); ``ventilation_control``, 2 or 4 (:data:`VENTILATION_CONTROLS`); and numbers:
    ``max_wind_speed`` and the temperature differences of the opening factor, 0 or more; ``min_opening_factor``, between
    0 and 1; and ``opening_factor_max_temp_diff`` not below ``opening_factor_min_temp_diff`` (if both are given).
    ``mixed_mode`` is True or False, or 1 or 0.

    :param arguments: ``{'ventilation_setpoint_offset': 0.1, 'mixed_mode_control': 'rule'...}``.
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
        elif name == 'mixed_mode_control':
            check_control(value, where)
        elif name == 'ventilation_control':
            _check_ventilation_control(value, suffix)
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


def _check_ventilation_control(value: Any, suffix: str) -> None:
    """Stop with a ventilation control that this mixed mode does not have. The other ones of the ACCIS are other
    arguments of it."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or value not in VENTILATION_CONTROLS:
        raise ValueError(f'ventilation_control must be 2 (the opening factor of the windows depends on the difference '
                         f'between the indoor and outdoor temperatures) or {AUTOMATIC_OPENING} (their automatic '
                         f'opening){suffix}, not {value!r}. Of the other ventilation controls of the ACCIS, 0 is '
                         f'min_opening_factor=1 here, and 1 and 3 are 0 and 2 with a ventilation_setpoint_offset of '
                         f'minus half the difference between the cooling and the heating setpoint.')


def _zone_arguments(arguments: Mapping[str, Any], keys: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """The arguments of each zone, from those of the call: each one a value for all the zones, or a dictionary
    {zone: value} whose missing zones take the default of the argument; None is the default too. The keys that are not
    zones of the model are ignored, with a warning, as in the other arguments of the setpoints.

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
                              f"{dropped} (the names of its zones are {list(keys)})",
                              stacklevel=find_stack_level())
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
    :param arguments: The arguments of the mixed mode of the call, by name: values or dictionaries {zone: value}.
    :param keys: The keys of the zones of the model.
    :param building: The model, to stop with ``mixed_mode=True`` if it has the ACCIS in mixed mode, and in any case if
        it has the changeover of a development version of accim.
    :return: The arguments, as given, without the keys of their dictionaries that are not zones of the model (which
        get their warning here, once).
    :raises ValueError: If ``mixed_mode`` is not a boolean, an argument is not valid (:func:`check_arguments`),
        ``mixed_mode_control='rule'`` or ``ventilation_control=2``, which are not the defaults, are given without
        ``mixed_mode=True``, the model has the ACCIS in mixed mode, or it has that changeover
        (:func:`accim.sim.ems.mixed_mode_control.check_no_changeover`).
    """
    if not isinstance(mixed_mode, bool):
        raise ValueError(f'mixed_mode must be True or False, not {mixed_mode!r}.')
    if building is not None:
        check_no_changeover(building)
        if mixed_mode:
            _check_accis(building)
    by_zone = _zone_arguments(arguments, keys)
    if not mixed_mode:
        # (what is not the default: the defaults are in every call, also in those without mixed mode)
        for given, name in ((any(_control(values) == RULE for values in by_zone.values()), "mixed_mode_control='rule'"),
                            (any(not _automatic(values) for values in by_zone.values()),
                             f'ventilation_control={_BY_TEMPERATURES}')):
            if given:
                raise ValueError(f'{name} needs mixed_mode=True: without it, the EMS does not open the windows of the '
                                 f'model.')
    known = set(keys)
    return {name: ({key: own for key, own in value.items() if key in known}
                   if isinstance(value, Mapping) else value)
            for name, value in arguments.items()}


def _control(values: Mapping[str, Any]) -> str:
    """The mode of ``mixed_mode_control`` ('default' or 'rule') of the arguments or of the inputs of a zone."""
    value = values.get('mixed_mode_control')
    return check_control(DEFAULTS['mixed_mode_control'] if value is None else value)


def _automatic(values: Mapping[str, Any]) -> bool:
    """True if the arguments, or the inputs, of a zone give it the automatic opening (those that a model has are
    those of :func:`mixed_mode_zones`, which always say it)."""
    value = values.get('ventilation_control')
    return (DEFAULTS['ventilation_control'] if value is None else value) == AUTOMATIC_OPENING


def _warn_unused_opening_factor(arguments: Mapping[str, Any], by_zone: Mapping[str, Mapping[str, Any]]) -> None:
    """Warn of the arguments of the opening factor of the windows (those of ventilation control 2) that a call gives to
    zones with the automatic opening, the default, which does not use them: other values than their defaults, for all
    the zones if none of them has ventilation control 2, or for a zone with the automatic opening.

    :param arguments: The arguments of the call, by name.
    :param by_zone: Those of each zone (:func:`_zone_arguments`).
    """
    automatic = [key for key, values in by_zone.items() if _automatic(values)]
    unused: Dict[str, List[str]] = {}
    for name in OPENING_FACTOR_ARGUMENTS:
        # (one value for all the zones is for those of them that use it)
        if isinstance(arguments[name], Mapping) or len(automatic) == len(by_zone):
            zones = [key for key in automatic if by_zone[key][name] != DEFAULTS[name]]
            if zones:
                unused[name] = zones
    if unused:
        zones = [key for key in automatic if any(key in given for given in unused.values())]
        warnings.warn(f'The arguments {list(unused)} are not used in the zones {zones}: they are those of '
                      f'ventilation_control={_BY_TEMPERATURES} (the opening factor of the windows by the difference '
                      f'between the indoor and outdoor temperatures), and these zones have '
                      f'ventilation_control={AUTOMATIC_OPENING}, the automatic opening, which is the default. Give '
                      f'them ventilation_control={_BY_TEMPERATURES} to use them.', UserWarning,
                      stacklevel=find_stack_level())


def _input_lines(suffix: str, values: Mapping[str, Any]) -> List[str]:
    """The lines of the inputs of the mixed mode of a zone in its program ``set_zone_input_data_<zone>`` (a zone with
    'default' does not have that of ``mixed_mode_control``, as in the ACCIS)."""
    lines = []
    for item in INPUTS:
        value = values.get(item.argument)
        value = item.default if value is None else value
        if item.argument == 'mixed_mode':
            value = 1 if value else 0
        elif item.argument == 'mixed_mode_control':
            value = CONTROLS[check_control(value)]
            if not value:
                continue
        lines.append(f'set {item.variable}_{suffix} = {_text(value)}')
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

def _state(rule: bool, automatic: bool, cooling: bool = True) -> Tuple[str, ...]:
    """The variables that a zone keeps from a timestep to the next one (``<variable>_<zone>``)."""
    if automatic:
        return (*AUTOMATIC_STATE, _JUST_OPEN) if rule and cooling else AUTOMATIC_STATE
    return STATE if rule else ()


def zone_outputs(index_name: str, load: bool = False, rule: bool = False, automatic: bool = False,
                 older_air: bool = False) -> Dict[str, Tuple[str, str, str]]:
    """The EMS output variables that the mixed mode reports for each zone, ``<output>_<zone>``: the hours with its
    windows open, the ventilation setpoint of the index, the opening factor that the EMS gives to its windows, and what
    the EMS read at the beginning of the timestep (check 2 of
    :func:`accim.utils.verification.verify_accim_simulation` takes them): the operative temperature of the zone, the
    outdoor air temperature and the wind speed at it, and what its coils cooled and heated in the last system timestep
    of the previous timestep (or the load to the setpoints of its thermostat). With 'rule', also what the rule decided
    (``Window Decision``: the values of ``WinReason_<zone>``, :mod:`accim.sim.ems.window_rule`), the other temperatures
    that it read, the setpoints of the index as operative temperatures, and what the index grows for each kelvin. With
    the automatic opening, these setpoints and that growth, and the opening that the zone needs with the two heats that
    it is the quotient of (:mod:`accim.sim.ems.auto_opening`). And with either of them in the models of EnergyPlus
    before 9.6, the operative temperature from which the setpoints are turned into others (:data:`OLDER_AIR_OUTPUTS`).

    :param index_name: The name of the index in the EMS objects ('aPMV', 'ePMV' or 'PMV').
    :param load: True for a zone whose HVAC system is not a VRF system of accim.
    :param rule: True for a zone with ``mixed_mode_control='rule'``.
    :param automatic: True for a zone with the automatic opening (``ventilation_control=4``).
    :param older_air: True if the PMV of the zone has the air temperature of the timestep before.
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
    own = dict(RULE_OUTPUTS) if rule and not automatic else {}
    if automatic:
        own = {**AUTOMATIC_OUTPUTS, **_RULE_AUTOMATIC_OUTPUTS} if rule else AUTOMATIC_OUTPUTS
        own = {**({'Window Decision': RULE_OUTPUTS['Window Decision']} if rule else {}), **own}
    if older_air and (rule or automatic):
        own = {**own, **OLDER_AIR_OUTPUTS}
    outputs.update({output: (variable, units, 'Averaged') for output, (variable, units) in own.items()})
    return outputs


def _index_variable(index_name: str, zone: str) -> str:
    """The EMS variable of the index of a zone: that of its monitor, or the PMV of the zone with the PMV."""
    return f'{index_name}_{zone}'


def program_lines(index_name: str, zone: str, windows: Sequence[str], load: bool = False, rule: bool = False,
                  design_day: str = 'DesignDay', cooling: bool = True, automatic: bool = False,
                  older_air: bool = False) -> List[str]:
    """The lines of ``apply_mixed_mode_<zone>``, which runs at the beginning of each timestep after the programs of
    the index of the zone (see the module): it reads what its HVAC system did in the previous timestep, sets the
    ventilation setpoint and the opening factor of the windows, decides whether they are open, gives them their opening
    factor and, while they have an opening, takes the setpoints of the thermostat away (the actuators of the schedules
    of its PMV setpoints, which ``apply_<index>_<zone>`` has just set).

    The setpoints of the index with which the windows are compared are those that the thermostat follows: 0 instead of
    a heating setpoint above 0 or of a cooling setpoint below it, as in ``apply_<index>_<zone>``.

    :param index_name: The name of the index in the EMS objects ('aPMV', 'ePMV' or 'PMV').
    :param zone: The name of the zone in the EMS objects.
    :param windows: The EMS actuators of the opening of its windows.
    :param load: True if the HVAC system of the zone is read from the load to the setpoints of its thermostat (the
        sensor ``LoadToSetpoint_<zone>``); False, from the coils of its VRF system of accim (``CoolCoil_<zone>`` and
        ``HeatCoil_<zone>``).
    :param rule: True for ``mixed_mode_control='rule'``; False for 'default'.
    :param design_day: The EMS sensor of the schedule of the design days.
    :param cooling: False if the HVAC system of the zone cannot cool it (with ``load``).
    :param automatic: True for the automatic opening (``ventilation_control=4``): the windows open what
        :func:`accim.sim.ems.auto_opening.opening_lines` calculates.
    :param older_air: True if the PMV of the zone has the air temperature of the timestep before, that of EnergyPlus
        before 9.6 (:func:`_temperature_lines`): with ``rule`` or ``automatic``, the program reads which one.
    """
    if load:
        lines = [f'set load_read_{zone} = {_LOAD_SENSOR}_{zone}']
        # (the load to the cooling setpoint is negative)
        off = f"(load_read_{zone} {'==' if cooling else '<='} 0)"
        cooled, not_cooled = (f'load_read_{zone} < 0', f'load_read_{zone} >= 0') if cooling else ('', '')
        heated = f'load_read_{zone} > 0'
    else:
        lines = [f'set cool_coil_read_{zone} = CoolCoil_{zone}', f'set heat_coil_read_{zone} = HeatCoil_{zone}']
        off = f'(cool_coil_read_{zone} == 0) && (heat_coil_read_{zone} == 0)'
        cooled, not_cooled = f'cool_coil_read_{zone} > 0', f'cool_coil_read_{zone} <= 0'
        heated = f'heat_coil_read_{zone} > 0'
    lines += [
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
        f'set mm_index = {_index_variable(index_name, zone)}',
        *(() if cooling else _beyond_the_scale_lines(index_name, zone)),
    ]
    cooler = f'set mm_cooler = opt_read_{zone} - outt_read_{zone}'
    if automatic:
        # The opening factor of the windows that holds the zone at its ventilation setpoint
        lines += _automatic_opening_lines(zone, off, cooling, older_air)
        lines += [] if rule else [cooler]
        opening, wanted = f'AutoOpening_{zone}', f'AutoOpening_{zone} > 0'
    else:
        opening, wanted = 'mm_vof', 'mm_index > mm_vsp'
        lines += [
            # The opening factor of the windows, by how much cooler than the zone the outdoor air is
            cooler,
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
        ]
    if rule:
        lines += _rule_lines(zone, cooled, not_cooled, heated, design_day, automatic, older_air)
    else:
        lines += [
            # What the outdoor air allows
            'set mm_outdoor = 0',
            f'if (mm_cooler > 0) && (outt_read_{zone} > min_outdoor_temp_{zone})',
            f'if wind_read_{zone} <= max_wind_speed_{zone}',
            'set mm_outdoor = 1',
            'endif',
            'endif',
            # The windows open if the HVAC system was off, and the index is between the ventilation setpoint and the
            # cooling setpoint (above the first one, in a zone that nothing cools); with the automatic opening, if the
            # zone needs an opening to be held at the first one, and the index is below the second one
            'set mm_vent = 0',
            f'if {off} && (mm_outdoor == 1)',
            f'if ({wanted}) && (mm_index < mm_high)' if cooling else f'if {wanted}',
            'set mm_vent = 1',
            'endif',
            'endif',
            # Only in mixed mode, with occupants, and not on the design days
            f'if (mixed_mode_{zone} == 1) && (People_Occupant_Count_{zone} > 0) && ({design_day} == 0)',
            'set mm_open = mm_vent',
            'else',
            'set mm_open = 0',
            'endif',
            'if mm_open == 1',
            f'set vent_open_factor_{zone} = {opening}',
            'else',
            f'set vent_open_factor_{zone} = 0',
            'endif',
        ]
        if automatic:
            # The state for the next timestep, that 'rule' sets with its decision
            lines += [f'set AutoOpenPrev_{zone} = vent_open_factor_{zone}',
                      f'set AutoOutTPrev_{zone} = outt_read_{zone}',
                      *_band_lines(zone)]
    lines += [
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


def _beyond_the_scale_lines(index_name: str, zone: str) -> List[str]:
    """The lines with which the program of a zone that nothing cools reads an aPMV beyond its scale. PMV/(1 + λ·PMV)
    changes its sign where λ·PMV goes below -1: with the λ of the heating season by default, -0.293, with a PMV above
    3.4. These zones can be that hot, and their aPMV is then that of a very cold zone (-9 at 40 °C), which would keep
    their windows closed. λ·aPMV is above 1 only there, and the program takes that aPMV with the opposite sign."""
    if index_name != 'aPMV':
        return []
    return [f'if (adap_coeff_{zone}*mm_index) > 1', 'set mm_index = 0 - mm_index', 'endif']


def _low_temperature_lines(zone: str) -> List[str]:
    """The lines with which the program of a zone that nothing cools takes its heating setpoint as an operative
    temperature (``mm_low_t_<zone>``) from its thermostat, if it had the setpoints in the previous timestep: that of the
    air temperature to which EnergyPlus turned that setpoint, with the surfaces of the zone as they are. The index of
    these zones can be very far above its setpoints, where the aPMV grows much less for each kelvin than between them:
    the straight line from the index put the heating setpoint of a zone at 53 °C at 45 °C (the model with electric
    radiators), and the rule kept the windows closed because the zone would be cold with them (its decision 4)."""
    return [f'if mm_band_{zone} > 0',
            f'set mm_low_t_{zone} = (ThermostatHeating_{zone} + radt_read_{zone})/2',
            'endif']


def _temperature_lines(zone: str, cooling: bool = True, older_air: bool = False) -> List[str]:
    """The lines that turn the setpoints of the index into operative temperatures (``mm_low_t_<zone>``,
    ``mm_high_t_<zone>`` and ``mm_vsp_t_<zone>``), with which 'rule' and the automatic opening are calculated: that of
    the zone, plus what is left of the index to each of them divided by what the index grows for each kelvin (see the
    module). They need :func:`_band_lines` at the end of the program. ``cooling`` is False in a zone that nothing cools,
    whose heating setpoint is that of its thermostat (:func:`_low_temperature_lines`).

    With ``older_air``, the operative temperature from which they start is the one with which EnergyPlus calculated the
    index (``mm_index_t_<zone>``): that of the zone, but with the air temperature of the People object. It is that of
    the zone where the PMV has the air temperature of the timestep, so the program is right too in a model that is
    updated to a later version of EnergyPlus."""
    of_index = f'mm_index_t_{zone}' if older_air else f'opt_read_{zone}'
    return [
        # What the index grows for each kelvin of the operative temperature, if the thermostat had the setpoints in the
        # previous timestep: from the air temperatures to which it turned them (half a kelvin of the operative
        # temperature for each kelvin of the air)
        f'set mm_t_span = ThermostatCooling_{zone} - ThermostatHeating_{zone}',
        f'if (mm_band_{zone} > 0) && (mm_t_span > 0)',
        f'set index_per_k_{zone} = 2*mm_band_{zone}/mm_t_span',
        'endif',
        # The operative temperature with which the index was calculated: that of the zone, and half of what the air
        # temperature of the People object is above that of the zone. The former comes from its operative and its
        # radiant temperature, which can be another one than that of the zone (its mean radiant temperature calculation
        # type). Not from the radiant temperature that the EMS reads: from EnergyPlus 9.6, it is that of the timestep
        # that begins, and all the others are those of the one before
        *([f'set {of_index} = opt_read_{zone} + (PmvOpT_{zone} - ((PmvRadT_{zone} + AirT_{zone})/2))']
          if older_air else ()),
        # The setpoints of the index as operative temperatures
        *(f'set {level}_t_{zone} = {of_index} + ({level} - mm_index)/index_per_k_{zone}'
          for level in ('mm_low', 'mm_high', 'mm_vsp')),
        *(() if cooling else _low_temperature_lines(zone)),
    ]


def _band_lines(zone: str) -> List[str]:
    """The lines that say to the next timestep whether the thermostat has the setpoints in this one, and how far they
    are on the scale of the index (:func:`_temperature_lines`)."""
    return [
        f'set mm_band_{zone} = 0',
        f'if (vent_open_factor_{zone} == 0) && (People_Occupant_Count_{zone} > 0)',
        f'set mm_band_{zone} = mm_high - mm_low',
        'endif',
    ]


def _automatic_opening_lines(zone: str, off: str, cooling: bool, older_air: bool) -> List[str]:
    """The lines of ``apply_mixed_mode_<zone>`` that calculate the automatic opening of its windows
    (``AutoOpening_<zone>``), after those that set the setpoints of the index: the setpoints as operative temperatures,
    and the lines of the ACCIS with the ventilation one (:func:`accim.sim.ems.auto_opening.opening_lines`).

    :param off: The condition that the HVAC system of the zone neither heated nor cooled in the previous timestep.
    :param cooling: False in a zone that nothing cools (:func:`_temperature_lines`).
    :param older_air: True if the PMV has the air temperature of the timestep before (:func:`_temperature_lines`).
    """
    return [
        *auto_opening.start_lines(zone, INIT_PROGRAM),
        f'set radt_read_{zone} = RadT_{zone}',
        *_temperature_lines(zone, cooling, older_air),
        *opening_lines(OpeningNames(
            zone=zone, operative=f'opt_read_{zone}', radiant=f'radt_read_{zone}', outdoor=f'outt_read_{zone}',
            ventilation_setpoint=f'mm_vsp_t_{zone}', volume=_VOLUME.format(zone=zone), hvac_off=off,
            sensor='{name}_{zone}')),
    ]


def _rule_lines(zone: str, cooled: str, not_cooled: str, heated: str, design_day: str, automatic: bool,
                older_air: bool) -> List[str]:
    """The lines of ``apply_mixed_mode_<zone>`` with 'rule' that give its opening factor to the windows
    (``vent_open_factor_<zone>``), after those that set the setpoints of the index and the opening factor that the
    windows would have (``mm_vof``, or ``AutoOpening_<zone>`` with ``automatic``): the setpoints as operative
    temperatures, and the rule of the ACCIS with them (:func:`accim.sim.ems.window_rule.rule_lines`, or
    :func:`accim.sim.ems.window_rule.automatic_rule_lines`; ``cooled`` and ``not_cooled`` are '' if nothing cools the
    zone)."""
    names = RuleNames(
        zone=zone, operative=f'opt_read_{zone}', air='' if automatic else f'airt_read_{zone}',
        radiant=f'radt_read_{zone}', outdoor=f'outt_read_{zone}', heating_setpoint=f'mm_low_t_{zone}',
        cooling_setpoint=f'mm_high_t_{zone}', ventilation_setpoint=f'mm_vsp_t_{zone}',
        closed=f'(mixed_mode_{zone} == 0) || (People_Occupant_Count_{zone} == 0) || ({design_day} == 1)',
        cooled=cooled, not_cooled=not_cooled, heated=heated, wind=f'wind_read_{zone}',
        max_wind=f'max_wind_speed_{zone}', min_outdoor=f'min_outdoor_temp_{zone}')
    if automatic:
        # (what is left of the time in which the windows have just opened, which only the decision 5 reads)
        just_open = [f'if AutoOpenPrev_{zone} <= 0',
                     f'set {_JUST_OPEN}_{zone} = @Max ZoneTimeStep {JUST_OPEN}',
                     'else',
                     f'set {_JUST_OPEN}_{zone} = {_JUST_OPEN}_{zone} - ZoneTimeStep',
                     'endif'] if cooled else []
        return [
            *automatic_rule_lines(names, opened=[f'set vent_open_factor_{zone} = AutoOpening_{zone}', *just_open,
                                                 f'set AutoOpenPrev_{zone} = AutoOpening_{zone}'],
                                  closed=[f'set vent_open_factor_{zone} = 0', f'set AutoOpenPrev_{zone} = 0'],
                                  just_open=f'{_JUST_OPEN}_{zone} > 0.01'),
            *_band_lines(zone),
        ]
    return [
        *start_lines(zone, INIT_PROGRAM),
        f'set airt_read_{zone} = AirT_{zone}',
        f'set radt_read_{zone} = RadT_{zone}',
        *_temperature_lines(zone, bool(cooled), older_air),
        'set WinOpening = mm_vof',
        *rule_lines(names, opened=[f'set vent_open_factor_{zone} = WinOpening'],
                    closed=[f'set vent_open_factor_{zone} = 0']),
        *_band_lines(zone),
    ]


def init_program_lines(zones: Iterable[str], automatic: Iterable[str] = ()) -> List[str]:
    """The lines of the program ``init_mixed_mode``, run at the beginning of each environment: the state of the zones
    with 'rule' or with the automatic opening, whose windows are closed, with nothing measured
    (:func:`accim.sim.ems.window_rule.init_program_lines`, :func:`accim.sim.ems.auto_opening.init_program_lines` and
    :data:`INITIAL_GROWTH`).

    :param zones: These zones.
    :param automatic: Those of them with the automatic opening.
    """
    automatic = set(automatic)
    return [line for zone in zones for line in (
        *(auto_opening.init_program_lines([zone], _VOLUME) if zone in automatic else _init_rule_lines([zone])),
        f'set index_per_k_{zone} = {INITIAL_GROWTH}', f'set mm_band_{zone} = 0')]


# ------------------------------------------------------------------------------------------------------------------
# The model
# ------------------------------------------------------------------------------------------------------------------

def _lines(program) -> List[str]:
    return [str(value).strip() for value in program.fieldvalues[2:]]


def _programs(building: IDF) -> Dict[str, Any]:
    return {str(program.Name).upper(): program for program in building.idfobjects['EnergyManagementSystem:Program']}


def program_without_cooling(building: IDF, zone: str) -> bool:
    """True if the program ``apply_mixed_mode_<zone>`` of a zone of a model is that of a zone that nothing cools
    (``cooling=False`` in :func:`program_lines`): with 'default' it does not compare the index with the cooling
    setpoint, and with 'rule' it has not the decision 5. Check 2 of
    :func:`accim.utils.verification.verify_accim_simulation` asks it: the models that accim made before 2026-12-29 have
    the other program in all their zones."""
    program = _programs(building).get(f'{PROGRAM_PREFIX}{zone}'.upper())
    lines = [] if program is None else _lines(program)
    decision = f'set WinReason_{zone} = '
    if f'{decision}6' in lines:
        return f'{decision}5' not in lines
    return 'if mm_index > mm_vsp' in lines or f'if AutoOpening_{zone} > 0' in lines


def program_with_older_air(building: IDF, zone: str) -> bool:
    """True if the program ``apply_mixed_mode_<zone>`` of a zone of a model starts from the operative temperature with
    which its index was calculated (``older_air=True`` in :func:`program_lines`). Check 2 of
    :func:`accim.utils.verification.verify_accim_simulation` asks it: the models of EnergyPlus before 9.6 that accim
    made until 2026-12-29 do not have it, and those updated to a later version keep it."""
    program = _programs(building).get(f'{PROGRAM_PREFIX}{zone}'.upper())
    start = f'set mm_index_t_{zone} ='.upper()
    return program is not None and any(line.upper().startswith(start) for line in _lines(program))


def _has_older_air(building: IDF) -> bool:
    """True if EnergyPlus calculates the PMV of a model with the air temperature of the timestep before, by the version
    of the model (:data:`FIRST_VERSION_WITH_PRESENT_AIR`)."""
    versions = building.idfobjects['VERSION']
    # ('9.4.0.002', in the IDFs of DesignBuilder)
    parts = re.findall(r'\d+', str(versions[0].Version_Identifier)) if versions else []
    version = parts if len(parts) > 1 else building.idd_version
    return tuple(int(part) for part in version[:2]) < FIRST_VERSION_WITH_PRESENT_AIR


def _index_zones(building: IDF) -> Dict[str, str]:
    """The zones of a model with the setpoints of an index (by their names in the EMS objects, those of their
    programs ``set_zone_input_data_<zone>``), and the name of the index in the EMS objects (that of their programs
    ``apply_<index>_<zone>``)."""
    programs = _programs(building)
    zones = {}
    for key, program in programs.items():
        if not key.startswith(INPUT_PROGRAM_PREFIX.upper()):
            continue
        zone = str(program.Name)[len(INPUT_PROGRAM_PREFIX):]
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
    ``set_zone_input_data_<zone>``. Those with 'default' do not have that of ``mixed_mode_control``. All of them have
    that of ``ventilation_control``: it is 2 in the zones whose programs do not say it, those of the models that accim
    wrote until 2026-12-29, when 2 was the default and its line was left out."""
    programs = _programs(building)
    zones = {}
    for zone in _index_zones(building):
        inputs = _zone_inputs(programs[f'{INPUT_PROGRAM_PREFIX}{zone}'.upper()], zone)
        if 'mixed_mode' in inputs:
            inputs.setdefault('ventilation_control', _BY_TEMPERATURES)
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


def _warn_openings(building: IDF) -> None:
    """Warn of the openings with which the automatic opening does not settle, in the zones that have it
    (:func:`accim.sim.ems.auto_opening.openings_out_of_proportion`)."""
    programs = _programs(building)
    warn_openings_out_of_proportion(openings_out_of_proportion(building, [
        window for zone, inputs in mixed_mode_zones(building).items() if _automatic(inputs)
        for window in _zone_windows(programs[f'{PROGRAM_PREFIX}{zone}'.upper()])]).values())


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


def _remove_former(building: IDF, index_name: str, zone: str, variables: Iterable[str],
                   outputs: Iterable[str]) -> None:
    """Remove from a model what the mixed mode of a zone no longer has, after :func:`add_mixed_mode` or
    :func:`set_mixed_mode_inputs` gave it again with 'default' in place of 'rule', without the automatic opening, or
    with the load to the setpoints of its thermostat in place of its coils: the EMS output variables of the other case
    (``Window Decision_<zone>``, ``Cooling Coil Rate Read by the EMS_<zone>``...), which would report variables that no
    program sets, with their outputs; and the EMS global variables that no program of the mixed mode uses any more
    (those declared alone in their objects, as :func:`set_mixed_mode_code` declares them). Only what the mixed mode
    made: the outputs with those names that report other EMS variables (``Window Decision_<zone>`` of the ACCIS) stay.

    :param variables: The EMS global variables of the zone, as it is now.
    :param outputs: Its outputs (:func:`zone_outputs`), as it is now.
    """
    every = {}
    for case in itertools.product((True, False), repeat=4):
        every.update(zone_outputs(index_name, *case))
    kept = set(outputs)
    for output, (variable, _, _) in every.items():
        if output in kept:
            continue
        name = f'{output}_{zone}'
        former = building.getobject('EnergyManagementSystem:OutputVariable', name)
        if former is None or str(former.EMS_Variable_Name).strip().upper() != f'{variable}_{zone}'.upper():
            continue
        building.removeidfobject(former)
        for request in [request for request in building.idfobjects['Output:Variable']
                        if str(request.Variable_Name).strip().upper() == name.upper()]:
            building.removeidfobject(request)
    own = {f'{item.variable}_{zone}'.upper() for item in INPUTS}
    own |= {f'{variable}_{zone}'.upper() for variable, _, _ in every.values()}
    own |= {f'{variable}_{zone}'.upper() for case in itertools.product((True, False), repeat=2)
            for variable in _state(*case)}
    unused = own - {variable.upper() for variable in variables}
    for declared in list(building.idfobjects['EnergyManagementSystem:GlobalVariable']):
        names = [str(name).strip().upper() for name in declared.fieldvalues[1:] if str(name).strip()]
        if names and all(name in unused for name in names):
            building.removeidfobject(declared)


def _own_sensors(rule: bool, automatic: bool, older_air: bool) -> Dict[str, str]:
    """The EMS sensors that only the zones with 'rule', or with the automatic opening, have."""
    if not rule and not automatic:
        return {}
    return {**(_AUTOMATIC_SENSORS if automatic else _RULE_SENSORS),
            **({'AirT': _RULE_SENSORS['AirT'], **_OLDER_AIR_SENSORS} if older_air else {})}


def _people_of_the_index(sensors: Mapping[str, Any], zone: str) -> str:
    """The key of the EMS sensor of the PMV of a zone (its People object, or an instance of it): of the first one, in a
    zone with several, whose PMVs have the same air temperature."""
    names = (f'PMV_{zone}'.upper(), f'PMV_{zone}_1'.upper())
    return next((str(sensors[name].OutputVariable_or_OutputMeter_Index_Key_Name) for name in names if name in sensors),
                '')


def _remove_former_sensors(building: IDF, kept: Mapping[str, Iterable[str]]) -> None:
    """Remove the EMS sensors, and the EMS internal variable of the volume, that the zones have no longer (those of
    'rule' and of the automatic opening), unless another program reads them.

    :param kept: What each zone in mixed mode has of them, by its name in the EMS objects.
    """
    read = {word.upper() for program in building.idfobjects['EnergyManagementSystem:Program']
            for line in _lines(program) for word in re.findall(r'\w+', line)}
    for zone, own in kept.items():
        for sensor, variable in {**_RULE_SENSORS, **_AUTOMATIC_SENSORS, **_OLDER_AIR_SENSORS}.items():
            former = building.getobject('EnergyManagementSystem:Sensor', f'{sensor}_{zone}')
            if (former is not None and sensor not in own and f'{sensor}_{zone}'.upper() not in read
                    and str(former.OutputVariable_or_OutputMeter_Name).strip().upper() == variable.upper()):
                building.removeidfobject(former)
        volume = _VOLUME.format(zone=zone)
        former = building.getobject('EnergyManagementSystem:InternalVariable', volume)
        if former is not None and volume.upper() not in read:
            building.removeidfobject(former)


def set_mixed_mode_code(building: IDF, windows: Optional[Mapping[str, Sequence[str]]] = None,
                        output_frequencies: Optional[Sequence[str]] = None) -> List[str]:
    """Write the EMS code of the mixed mode of the zones of a model whose programs ``set_zone_input_data_<zone>`` have
    its inputs (see the module): the program ``apply_mixed_mode_<zone>`` of each one, that of 'default' or that of
    'rule', with the automatic opening or without it, and its program calling manager, after those of the index; its EMS
    global variables and outputs; and, if a zone has 'rule' or the automatic opening, the sensors that only they read
    (and the EMS internal variable of the volume of the zone, for the automatic opening) and the program
    ``init_mixed_mode``, with its program calling manager at the beginning of each environment. :func:`add_mixed_mode`
    calls it, and so do the modifiers of the parametric module after they change the inputs.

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
    from accim.sim.hvac.existing import zones_without_cooling

    index_names = _index_zones(building)
    zones = mixed_mode_zones(building)
    programs = _programs(building)
    sensors = _sensors(building)
    design_day = _design_day_sensor_name(building)
    with_rule = [zone for zone, inputs in zones.items() if _control(inputs) == RULE]
    with_opening = [zone for zone, inputs in zones.items() if _automatic(inputs)]
    # The zones that nothing cools: of those whose HVAC systems are read from the load to the setpoints of their
    # thermostats (the VRF systems of accim, whose coils are read, cool theirs)
    keys = {zone: str(sensors[f'OpT_{zone}'.upper()].OutputVariable_or_OutputMeter_Index_Key_Name) for zone in zones
            if f'{_LOAD_SENSOR}_{zone}'.upper() in sensors and f'OpT_{zone}'.upper() in sensors}
    without_cooling = set(zones_without_cooling(building, keys.values()))
    older_air = _has_older_air(building)
    for zone, inputs in zones.items():
        index_name = index_names[zone]
        name = f'{PROGRAM_PREFIX}{zone}'
        existing = programs.get(name.upper())
        zone_windows = list((windows or {}).get(zone) or (_zone_windows(existing) if existing is not None else []))
        load = f'{_LOAD_SENSOR}_{zone}'.upper() in sensors
        needed = ([f'{_LOAD_SENSOR}_{zone}'] if load else [f'{sensor}_{zone}' for sensor in _COIL_SENSORS])
        needed += [f'{sensor}_{zone}' for sensor in _ZONE_SENSORS]
        rule, automatic = zone in with_rule, zone in with_opening
        people = _people_of_the_index(sensors, zone)
        if older_air and (rule or automatic) and not people:
            needed.append(f'PMV_{zone}')
        missing = [sensor for sensor in needed if sensor.upper() not in sensors]
        missing += [f'{actuator}_{zone}' for actuator, _ in _AIR_ACTUATORS
                    if building.getobject('EnergyManagementSystem:Actuator', f'{actuator}_{zone}') is None]
        if not zone_windows or missing or design_day is None:
            raise ValueError(f'The zone {zone!r} has the inputs of the mixed mode of the setpoints based on the PMV '
                             f'and not its EMS objects (the actuators of its windows and of the setpoints of its '
                             f'thermostat, the sensors {needed} and that of the schedule of the design days): add the '
                             f'mixed mode with accim.sim.pmv_mixed_mode.add_mixed_mode().')
        key = str(sensors[f'OpT_{zone}'.upper()].OutputVariable_or_OutputMeter_Index_Key_Name)
        for sensor, variable in _own_sensors(rule, automatic, older_air).items():
            _add_sensor(building, f'{sensor}_{zone}', people if sensor in _OLDER_AIR_SENSORS else key, variable)
        volume = _VOLUME.format(zone=zone)
        if automatic and building.getobject('EnergyManagementSystem:InternalVariable', volume) is None:
            building.newidfobject('EnergyManagementSystem:InternalVariable', Name=volume,
                                  Internal_Data_Index_Key_Name=key, Internal_Data_Type=_VOLUME_TYPE)
        # The variables of the zone, before the programs that use them
        cooling = keys.get(zone) not in without_cooling
        outputs = zone_outputs(index_name, load, rule, automatic, older_air)
        variables = [f'{item.variable}_{zone}' for item in INPUTS if item.argument in inputs]
        variables += [f'{variable}_{zone}' for variable, _, _ in outputs.values()]
        variables += [f'{variable}_{zone}' for variable in _state(rule, automatic, cooling)
                      if f'{variable}_{zone}' not in variables]
        _declare(building, variables)
        _remove_former(building, index_name, zone, variables, outputs)
        lines = program_lines(index_name, zone, zone_windows, load=load, rule=rule, design_day=design_day,
                              cooling=cooling, automatic=automatic, older_air=older_air)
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
                    frequency = str(frequency).capitalize()
                    if output not in TIMESTEP_OUTPUTS or frequency == 'Timestep':
                        _add_output(building, '*', f'{output}_{zone}', frequency)
    # The state of the rule and of the automatic opening, set at the beginning of each environment
    init = building.getobject('EnergyManagementSystem:Program', INIT_PROGRAM)
    manager = building.getobject('EnergyManagementSystem:ProgramCallingManager', INIT_PROGRAM)
    with_state = [zone for zone in zones if zone in with_rule or zone in with_opening]
    if not with_state:
        for existing in (init, manager):
            if existing is not None:
                building.removeidfobject(existing)
    else:
        lines = init_program_lines(with_state, with_opening)
        if init is None:
            add_program(building, INIT_PROGRAM, lines)
        elif _lines(init) != lines:
            set_program_lines(init, lines)
        if manager is None:
            building.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=INIT_PROGRAM,
                                  EnergyPlus_Model_Calling_Point='BeginNewEnvironment', Program_Name_1=INIT_PROGRAM)
    # (with all the programs as they are now, that of the state too)
    _remove_former_sensors(building, {zone: _own_sensors(zone in with_rule, zone in with_opening, older_air)
                                      for zone in zones})
    return list(zones)


def set_mixed_mode_inputs(building: IDF, **arguments: Any) -> List[str]:
    """Change the inputs of the mixed mode of all the zones of a model that have it (the lines of their programs
    ``set_zone_input_data_<zone>``), and write its EMS code again (:func:`set_mixed_mode_code`): for the modifiers of
    the parametric module, which give the parameters of a simulation one after the other, in any order. The two
    temperature differences of the opening factor are checked against each other only if both are given: one of them
    alone can cross that which the zones have, and with the maximum difference below the minimum one the opening factor
    is a step at the maximum one (1 below it, and ``min_opening_factor`` from it).

    :param building: The eppy or besos IDF object, in mixed mode with the setpoints of an index.
    :param arguments: The arguments (those of :data:`INPUTS`), one value of each for all the zones; None keeps it.
    :return: The zones in mixed mode.
    :raises ValueError: If an argument is not valid, or the model has no zones in mixed mode, or it has the changeover
        of a development version of accim. Nothing changes then.
    """
    given = {name: value for name, value in arguments.items() if value is not None}
    check_arguments(arguments)
    check_no_changeover(building)
    zones = mixed_mode_zones(building)
    if not zones:
        raise ValueError('The model has no zones in mixed mode with the setpoints based on the PMV: add it with '
                         'mixed_mode=True in the function of the setpoints, or with '
                         'accim.sim.pmv_mixed_mode.add_mixed_mode().')
    programs = _programs(building)
    for zone, inputs in zones.items():
        _write_inputs(programs[f'{INPUT_PROGRAM_PREFIX}{zone}'.upper()], zone, {**inputs, **given})
    return set_mixed_mode_code(building)


def check_parameters(buildings: Iterable[Any], parameters: Mapping[str, Any]) -> None:
    """Look at the parameters of a study of the parametric module when they are set, and warn of those of the opening
    factor of the windows (``pmv_opening_factor_max_temp_diff``, ``pmv_opening_factor_min_temp_diff`` and
    ``pmv_min_opening_factor``) if no zone would use them in any simulation, with which all their values are the same
    one: neither the parameter ``pmv_ventilation_control`` nor the zones of the models have ventilation control 2. A
    model without the mixed mode gets it with the automatic opening, the default. The modifiers cannot tell: they set
    the parameters of a simulation one after the other, in any order.

    :param buildings: The models of the study (what is not a model is left out: a study can be planned without
        them).
    :param parameters: Its parameters, ``{name: options or range}``.
    """
    names = [f'pmv_{name}' for name in OPENING_FACTOR_ARGUMENTS if f'pmv_{name}' in parameters]
    models = [model for model in buildings if hasattr(model, 'idfobjects')]
    if not names or not models:
        return
    if 'pmv_ventilation_control' in parameters:
        used = _gives(parameters, 'pmv_ventilation_control', _BY_TEMPERATURES)
    else:
        used = any(not _automatic(inputs) for model in models for inputs in mixed_mode_zones(model).values())
    if not used:
        warnings.warn(f'The parameters {names} change nothing in the simulations of this study: they are those of '
                      f'ventilation control {_BY_TEMPERATURES} of the mixed mode of the setpoints based on the PMV '
                      f'(the opening factor of the windows by the difference between the indoor and outdoor '
                      f'temperatures), and its zones have the automatic opening ({AUTOMATIC_OPENING}), which is the '
                      f"default. Add the parameter 'pmv_ventilation_control' with {_BY_TEMPERATURES}, or give "
                      f'ventilation_control={_BY_TEMPERATURES} to the function of the setpoints of the model.',
                      UserWarning, stacklevel=find_stack_level())


def _sets_one_of(line: str, names: Iterable[str]) -> bool:
    match = re.match(r'^\s*set\s+([A-Za-z0-9_]+)\s*=', line, re.IGNORECASE)
    return bool(match) and match.group(1).upper() in names


def _write_inputs(program, zone: str, values: Mapping[str, Any]) -> None:
    """Write the inputs of the mixed mode of a zone at the end of its program ``set_zone_input_data_<zone>``, in place
    of those that it has (see :func:`_input_lines`)."""
    from accim.sim.ems.programs import set_program_lines

    own = {f'{item.variable}_{zone}'.upper() for item in INPUTS}
    kept = [line for line in _lines(program) if not _sets_one_of(line, own)]
    set_program_lines(program, kept + _input_lines(zone, values))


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
        mixed_mode_control: Any = DEFAULTS['mixed_mode_control'],
        ventilation_control: Any = DEFAULTS['ventilation_control'],
        ventilation_setpoint_offset: Any = DEFAULTS['ventilation_setpoint_offset'],
        min_outdoor_temp: Any = DEFAULTS['min_outdoor_temp'],
        max_wind_speed: Any = DEFAULTS['max_wind_speed'],
        opening_factor_max_temp_diff: Any = DEFAULTS['opening_factor_max_temp_diff'],
        opening_factor_min_temp_diff: Any = DEFAULTS['opening_factor_min_temp_diff'],
        min_opening_factor: Any = DEFAULTS['min_opening_factor'],
        output_frequencies: Optional[Sequence[str]] = None,
        hvac_sensors: Optional[str] = None,
        verbose: bool = True,
) -> List[str]:
    """Add the mixed mode to a model with the setpoints of an index derived from the PMV (see the module): the EMS
    opens and closes the windows of its occupied zones, whose thermostats have no setpoints while their windows have an
    opening. The functions of the setpoints call it with ``mixed_mode=True``
    (:func:`accim.sim.apmv.apply_apmv_setpoints`...); it also takes a model that already has the setpoints, or the
    mixed mode: its inputs are then those of this call (a zone with 'rule', or with ventilation control 2, that is not
    in it goes back to the defaults), and its windows, sensors and outputs stay.

    The windows are those that mixed mode takes in the ACCIS (:mod:`accim.sim.windows`), and the model changes as
    there: the occupant ventilation controls of the AirflowNetwork windows and the hybrid ventilation managers are
    removed, and the natural ventilation objects open with a schedule of their zone, without their own limits. A zone
    without windows is only air-conditioned, with a warning. Besides the outputs of the programs, the model gets those
    of the opening factors of the windows and of the air changes of the ventilation and, at timestep frequency, those
    of the air temperature setpoints of the thermostats of the zones in mixed mode (:data:`THERMOSTAT_OUTPUTS`).

    Each argument is one value for all the zones, or a dictionary {zone: value} (the keys of
    :func:`accim.sim.apmv.get_available_target_names`), whose missing zones take the default of the argument.

    :param building: The eppy or besos IDF object, with the setpoints of an index.
    :param mixed_mode_control: What decides when the windows open: 'default' (the default), only if the HVAC system of
        the zone neither heated nor cooled in the previous timestep; or 'rule', the rule of the ACCIS that compares the
        temperatures of the zone and of the outdoor air in every timestep (:mod:`accim.sim.ems.window_rule`), also while
        the zone is cooled. Or their codes, 0 and 1.
    :param ventilation_control: How much the windows open, with the codes of the ACCIS: 4 (the default), the automatic
        opening, that which holds the zone at its ventilation setpoint, calculated from its heat balance in every
        timestep (:mod:`accim.sim.ems.auto_opening`); or 2, the opening factor that depends on the difference between
        the indoor and outdoor temperatures (the last three arguments of the windows, which 4 does not use: with it,
        other values than their defaults give a warning).
    :param ventilation_setpoint_offset: What is added to the middle of the heating and cooling setpoints of the index
        (with their tolerances) for the ventilation setpoint, above which the windows open; on the scale of the index.
    :param min_outdoor_temp: The outdoor air temperature (°C) at or below which the windows stay closed. The default,
        -50, is no limit.
    :param max_wind_speed: The wind speed (m/s) above which the windows stay closed. The default, 50, is no limit.
    :param opening_factor_max_temp_diff: With ``ventilation_control=2``, the difference between the temperatures of the
        zone and of the outdoor air (K) from which the windows open by ``min_opening_factor``.
    :param opening_factor_min_temp_diff: With ``ventilation_control=2``, the difference (K) up to which the windows
        open fully.
    :param min_opening_factor: With ``ventilation_control=2``, the opening factor of the windows from
        ``opening_factor_max_temp_diff``, between 0 and 1; 1 opens them fully in every case, and with 0 they are shut
        from that difference.
    :param output_frequencies: The reporting frequencies of the outputs of the mixed mode; None for those of the
        outputs of the index of each zone.
    :param hvac_sensors: None (the default) to read the HVAC system of each zone from the coils of its VRF system of
        accim if it has one, and from the load to the setpoints of its thermostat otherwise (in a model that has the
        mixed mode already, from what its programs read); 'load' for the load in every zone, also in the zones of a
        model in mixed mode that read their coils.
    :param verbose: True to print what is added.
    :return: The zones in mixed mode (their names in the EMS objects): those with windows.
    :raises ValueError: If an argument is not valid, the model has no setpoints of an index, or it has the ACCIS in
        mixed mode, whose programs open and close its windows, the changeover of a development version of accim, or
        EMS objects of its own whose names it cannot share with those of the mixed mode
        (:mod:`accim.sim.ems.own_names`, since 2026-12-29). Nothing changes then.
    """
    call = dict(locals())
    from accim.sim.ems.design_days import _design_day_sensor
    from accim.sim.hvac.schedules import find_schedule
    from accim.sim.model import AccimModel
    from accim.sim.pmv_index import _resolve_targets

    if hvac_sensors not in (None, 'load'):
        raise ValueError(f"hvac_sensors must be None or 'load', not {hvac_sensors!r}.")
    arguments = dict(
        mixed_mode_control=mixed_mode_control, ventilation_control=ventilation_control,
        ventilation_setpoint_offset=ventilation_setpoint_offset, min_outdoor_temp=min_outdoor_temp,
        max_wind_speed=max_wind_speed, opening_factor_max_temp_diff=opening_factor_max_temp_diff,
        opening_factor_min_temp_diff=opening_factor_min_temp_diff, min_opening_factor=min_opening_factor)
    targets = _resolve_targets(building)
    by_key = _zone_arguments(arguments, [target['df_key'] for target in targets])
    index_names = _index_zones(building)
    without = [target['df_key'] for target in targets if target['ems_suffix'] not in index_names]
    if without or not targets:
        raise ValueError(f'The zones {without} have no setpoints of an index derived from the PMV, which the mixed '
                         f'mode needs: apply them first (accim.sim.apmv.apply_apmv_setpoints, apply_epmv_setpoints or '
                         f'apply_pmv_setpoints), or give mixed_mode=True to them.')
    _check_accis(building)
    check_no_changeover(building)
    check_own_ems_names(building, lambda model: add_mixed_mode(**{**call, 'building': model, 'verbose': False}))
    _warn_unused_opening_factor(arguments, by_key)
    programs = _programs(building)
    existing = mixed_mode_zones(building)
    if existing:
        # A model that has it already: its inputs are those of this call, and its programs follow them. With
        # hvac_sensors='load', the zones that read their coils read the load to the setpoints of their thermostats from
        # now on
        for target in targets:
            suffix = target['ems_suffix']
            if suffix not in existing:
                continue
            _write_inputs(programs[f'{INPUT_PROGRAM_PREFIX}{suffix}'.upper()], suffix,
                          dict(by_key[target['df_key']], mixed_mode=1))
            if hvac_sensors == 'load':
                for sensor in _COIL_SENSORS:
                    coil = building.getobject('EnergyManagementSystem:Sensor', f'{sensor}_{suffix}')
                    if coil is not None:
                        building.removeidfobject(coil)
                _add_sensor(building, f'{_LOAD_SENSOR}_{suffix}', target['zone_name'], _LOAD_OUTPUT)
        written = set_mixed_mode_code(building, output_frequencies=output_frequencies)
        _warn_openings(building)
        return written

    # 1. The windows: those of the occupied zones, which the EMS takes (the program CloseWindowsOnDesignDays of the
    # model gives them up when accim scans it: accim.sim.model.AccimModel)
    had_limits = building.getobject('ScheduleTypeLimits', 'Fractional') is not None
    model = AccimModel(building, 'vrf_mm', 'pmv', verbose=verbose, name=_model_name(building),
                       ems_names_begin_with_zone=False)
    suffix_of_zone = {target['zone_name'].upper(): target['ems_suffix'] for target in targets}
    windows: Dict[str, List[str]] = {}
    for window, original, zone in zip(model.windows, model.windows_orig, model.window_zones):
        actuator = f'{ACTUATOR_PREFIX}{window}'
        if building.getobject('EnergyManagementSystem:Actuator', actuator) is None:
            if model.natural_ventilation_type == 'Scheduled':
                component, control = model.scheduled_ventilation[original], 'Schedule Value'
                kind = find_schedule(building, component)[0]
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
                      'The model stays fully air-conditioned.', UserWarning, stacklevel=find_stack_level())
        # (as it was: without the limits of the schedules of the windows, which the scan of the model adds)
        limits = building.getobject('ScheduleTypeLimits', 'Fractional')
        if limits is not None and not had_limits:
            building.removeidfobject(limits)
        return []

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
        _write_inputs(programs[f'{INPUT_PROGRAM_PREFIX}{suffix}'.upper()], suffix,
                      dict(by_key[target['df_key']], mixed_mode=1))

    # 4. The programs, with their variables, calling managers and outputs; and the outputs of the windows
    written = set_mixed_mode_code(building, windows, output_frequencies)
    _warn_openings(building)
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
