# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The outdoor temperature of reference of the custom comfort model, comfort standard 99 (proposal B1).

The custom model calculates its comfort temperature (``Tout_metric*m+n``), its setpoints and its applicability with
``Tout_metric``, the metric that its argument ``custom_outdoor_metric`` chooses (:data:`OUTDOOR_METRICS`, the input
``CustAST_metric`` of each zone). By default, ``'pmot'``, it is the running mean outdoor temperature of ASHRAE 55 that
EnergyPlus calculates (the sensor PMOT), as before accim 1.2.0; ``'rmot'`` is that of CEN 15251 (the sensor RMOT). The
EMS calculates the others from the outdoor dry-bulb temperature (the sensor OutT, *Site Outdoor Air Drybulb
Temperature*), without EnergyManagementSystem:TrendVariable, which the Python API backend does not support:

- The program ``SetOutdoorMetric`` (at the beginning of each timestep, before the programs of the zones) adds the
  hourly values of each day: those of the timesteps that end an hour (``Minute`` is 60 at the end of the timestep,
  EMS Application Guide; the built-in variable ``TimeStepsPerHour`` is 0 at this calling point in EnergyPlus 25.1),
  which are the values of the weather file. At the first timestep of each day, it keeps the daily mean of the previous
  day (``Tday_1``, ``Tday_2``... ``Tday_<n>``, those of the n previous days) and the mean of its maximum and minimum
  (``Tmid_1``, ``Tmid_2``, ``Tmid_3``). It does not add the warm-up days.
- 'te_ref_nl' needs the mean of the maximum and minimum of the day itself (T0, which the outdoor temperature of the day
  so far does not give; task H2 of the review of accim 1.2.0): with the weather file of the simulation (argument
  ``epw``), the model gets the Schedule:File object :data:`MID_RANGE_SCHEDULE`, whose CSV file has, for each hour, the
  mean of the maximum and minimum of its day of the weather file (:func:`mid_range_values`,
  :mod:`accim.sim.schedule_files`), and the EMS sensor :data:`MID_RANGE_SENSOR` of its *Schedule Value*, which the
  EMS reads at the beginning of each timestep with the value of the day of the timestep (from its first timestep, as
  EnergyPlus 25.1 gave it in the tests of accim); without it, T0 is that of the previous day (``Tmid_1``), with a
  warning.
- The program ``SetOutdoorMetric_<zone>`` (run by ``RunACCIS_<zone>`` after the inputs of the zone) updates the running
  mean of EN 16798-1 of the zone (``RMOTa_<zone>``, with its ``CustAST_alpha``) at the first timestep of each day, and
  sets ``Tout_metric`` (and ``Tout_metric_<zone>``, its EMS output variable).
- The program ``InitOutdoorMetric`` (at the beginning of each environment) restarts them. At the first timestep of the
  environment, if its day is the first day of the run period of the model when the ACCIS was added with a weather
  file (argument ``epw``), the daily values of the previous days and the running means of the zones are those of the
  weather file (:func:`initial_values`, the series of :func:`accim.sim.preview.outdoor_metrics`); otherwise, the native
  running mean of ASHRAE 55 (PMOT), as soon as EnergyPlus has calculated it (decision D3 of the brief of 1.2.0). The
  monthly means are those of the weather file, so ``'monthly_mean'`` needs it.

The regimes of the custom model can have their own outdoor metric (:mod:`accim.sim.ems.custom_regimes`, task H5 of
the review of accim 1.2.0): the program of each zone also calculates, in each timestep, that of each of its regimes
with one, ``ToutRegime_<regime>_<zone>`` (with its own running mean of EN 16798-1, ``RMOTr_<regime>_<zone>``, if it
has its own alpha), from the same daily values; the program of the regimes gives it to ``Tout_metric`` when the regime
applies.

A model has these EMS objects only if a zone has a metric other than ``'pmot'``, or a regime of its custom model has
its own (:func:`set_outdoor_metric_code`, which :func:`accim.sim.ems.programs.set_comfort_standard_code` calls); then
the programs of the custom model use ``Tout_metric`` instead of PMOT. Otherwise, the custom model uses PMOT and the
model is as with accim 1.1.0 (the output IDFs of the comfort standards and of ``'pmot'`` do not change).

JPN Rijal and JPN Aqilah 2025 (comfort standards 3 and 23) read the RMOT of EnergyPlus, whose first value in a run
period is lower than the running mean of EN 16798-1 (equation 19.82 of the Engineering Reference is not divided by 1 −
α⁷); with the weather file of the simulation (argument ``epw`` of AddAccis or modify_accis), their zones get these EMS
objects too, with the metric 'rmot_alpha' (α = 0.8) that begins with the values of the weather file, and their code
reads ``Tout_metric`` (finding B4-1 of the review of 1.2.0,
:data:`accim.sim.ems.standard_lines.WEATHER_FILE_METRICS`).

The papers of other built-in comfort standards have an outdoor mean that EnergyPlus does not calculate, such as the
arithmetic mean of the daily means of the 7 previous days of IND IMAC R 7DRM (9; Rawal et al., 2022, model A) or the
weighted mean of those 7 days of CHN Yang (6): their zones always get these EMS objects, with the metric, the alpha and
the days of :data:`accim.sim.ems.standard_lines.BUILT_IN_METRICS`, and their code reads ``Tout_metric``; without the
weather file, their means begin with PMOT, as those of the custom model, with the same warning.

The equations (section 11.4 of ``notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md``): EN 16798-1:2019, Annex B, formula
(B.1), Θrm = (1 − α)·{Θed−1 + α·Θed−2 + α²·Θed−3 + ...}, in its recursive form Θrm = (1 − α)·Θed−1 + α·Θrm−1, with α
recommended 0.8, and its approximate formula (B.2), (Θed−1 + 0.8·Θed−2 + 0.6·Θed−3 + 0.5·Θed−4 + 0.4·Θed−5 +
0.3·Θed−6 + 0.2·Θed−7)/3.8; ASHRAE 55-2020, 5.4.2.1, the arithmetic mean of the daily means of 7 to 30 previous days;
and van der Linden et al. (2006), Te,ref = (T0 + 0.8·T−1 + 0.4·T−2 + 0.2·T−3)/2.4, with Ti the mean of the maximum and
minimum of the day i ("calculated from the averages of the maximum and minimum outdoor (air) temperature of the day
under study and the three preceding days", v03 section 11; T0, that of the whole day of the weather file, or of the
previous day without it).
"""

import copy
import numbers
import os
import re
import warnings
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from accim._stack_level import find_stack_level
from accim.sim.ems.design_day_mean import (FIRST_TIMESTEP, INIT_LINE, SIZING_DONE, VARIABLE as DESIGN_DAY_MEAN,
                                           add_design_day_mean)
from accim.sim.ems.erl import format_number

__all__ = [
    'ALPHA_RANGE',
    'DAYS_RANGE',
    'DEFAULT_ALPHA',
    'DEFAULT_DAYS',
    'INIT_PROGRAM',
    'MID_RANGE_SCHEDULE',
    'MID_RANGE_SENSOR',
    'OUTDOOR_METRICS',
    'OUTPUT_PREFIX',
    'PROGRAM',
    'REGIME_METRIC_PREFIX',
    'ZONE_PROGRAM_PREFIX',
    'begins_with_weather_file',
    'building_program_lines',
    'check_outdoor_metric_arguments',
    'has_outdoor_metric_code',
    'init_program_lines',
    'initial_values',
    'metric_code',
    'metric_comfort_standards',
    'metric_name',
    'mid_range_file_name',
    'mid_range_values',
    'outdoor_metric_needed',
    'reads_mid_range',
    'regime_metric_variable',
    'ring_days',
    'set_outdoor_metric_code',
    'set_weather_file_lines',
    'standards_of_earlier_versions',
    'uses_outdoor_metric',
    'weather_file_zones',
    'zone_program_lines',
    'zone_regime_metrics',
]

#: The metrics of the custom comfort model and their codes (the values of ``CustAST_metric``): 'pmot', the running
#: mean of ASHRAE 55 of EnergyPlus (the default, as before accim 1.2.0); 'rmot', that of CEN 15251 of EnergyPlus;
#: 'rmot_alpha', EN 16798-1 (B.1) with ``custom_alpha``; 'rmot_7day', EN 16798-1 (B.2); 'daily_mean', the daily mean of
#: the previous day; 'ndrm', the arithmetic mean of the ``custom_days`` previous days (ASHRAE 55-2020, 5.4.2.1);
#: 'monthly_mean', the monthly mean of the weather file; 'te_ref_nl', the reference temperature of the Dutch ATG
#: (van der Linden et al., 2006)
OUTDOOR_METRICS = {'pmot': 0, 'rmot': 1, 'rmot_alpha': 2, 'rmot_7day': 3, 'daily_mean': 4, 'ndrm': 5,
                   'monthly_mean': 6, 'te_ref_nl': 7}
#: The alpha of 'rmot_alpha' by default, the value that EN 16798-1 recommends
DEFAULT_ALPHA = 0.8
#: The days of 'ndrm' by default, those of the running mean of ASHRAE 55 of EnergyPlus
DEFAULT_DAYS = 30
#: The ranges outside which alpha and the days warn (decision D7): the ratio between the weights of consecutive days of
#: ASHRAE 55-2020, 5.4.2.1, and its 7 to 30 days
ALPHA_RANGE = (0.6, 0.9)
DAYS_RANGE = (7, 30)
#: The names of the programs and of the EMS output variables of each zone (``<prefix><zone>``)
PROGRAM = 'SetOutdoorMetric'
ZONE_PROGRAM_PREFIX = 'SetOutdoorMetric_'
INIT_PROGRAM = 'InitOutdoorMetric'
OUTPUT_PREFIX = 'Tout_metric_'
#: The outdoor metric of a regime of the custom model with its own (task H5 of the review of accim 1.2.0):
#: ``ToutRegime_<regime>_<zone>``; and the running mean of EN 16798-1 of a regime with its own alpha,
#: ``RMOTr_<regime>_<zone>``
REGIME_METRIC_PREFIX = 'ToutRegime_'
_REGIME_RUNNING_MEAN_PREFIX = 'RMOTr_'
#: The Schedule:File object of the mean of the maximum and minimum of the day of each hour of the weather file (T0 of
#: 'te_ref_nl', task H2 of the review of accim 1.2.0), the end of the name of its CSV file
#: (:func:`mid_range_file_name`, in the folder of the model) and the EMS sensor of its Schedule Value
MID_RANGE_SCHEDULE = 'ACCIS Outdoor Mid Range'
MID_RANGE_FILE_SUFFIX = '_outdoor_mid_range'
MID_RANGE_SENSOR = 'OutdoorMidRangeToday'
#: The inputs of each zone (SetInputData_<zone>)
INPUTS = ('CustAST_metric', 'CustAST_alpha', 'CustAST_days')
#: The daily means that SetOutdoorMetric keeps, at least (those of 'ndrm' with the most days of ASHRAE 55)
_MIN_RING_DAYS = 30
#: The weights of the daily means of the 7 previous days of EN 16798-1 (B.2), whose sum is 3.8
_B2_WEIGHTS = (1, 0.8, 0.6, 0.5, 0.4, 0.3, 0.2)
_B2_DIVISOR = 3.8
#: The weights of the means of the maximum and minimum of the day and the 3 previous days of the ATG, whose sum is 2.4
_ATG_WEIGHTS = (1, 0.8, 0.4, 0.2)
_ATG_DIVISOR = 2.4
#: The first of the global variables of the programs, which identifies their EnergyManagementSystem:GlobalVariable
_FIRST_GLOBAL_VARIABLE = 'Tout_metric'
#: A variable of the programs of the development of accim 1.2.0 until 2026-12-29 (the mean of the design day was
#: theirs), which the model does not declare any more: those programs are written again
_FORMER_VARIABLE = 'OutdoorStarted'
#: The EMS output variable of the metric of the zone that runs last (as the comfort temperature of the whole model)
_OUTPUT = 'Tout_metric'
#: The metrics whose programs begin with the values of the weather file, or with PMOT without it: rmot_alpha,
#: rmot_7day, daily_mean, ndrm and te_ref_nl ('pmot' and 'rmot' are those of EnergyPlus; 'monthly_mean' needs the
#: weather file)
_NEEDS_INITIAL_VALUES = frozenset({2, 3, 4, 5, 7})
_DAILY_MEAN_LINE = re.compile(r'^set Tday_(\d+) = ')
_MONTHLY_MEAN = 'OutdoorMonthlyMean'
_COUNT_HOURS_PREFIX = 'CountHours_'
#: The values of initial_values already calculated (AddAccis writes the programs for each output IDF), by weather file
_INITIAL_VALUES: Dict[tuple, Dict[str, Any]] = {}


def metric_code(value: Any) -> int:
    """The code of a metric of :data:`OUTDOOR_METRICS`, from its name or its code (as the input ``CustAST_metric``).

    :raises ValueError: If it is not a metric.
    """
    if isinstance(value, str):
        if value.lower() in OUTDOOR_METRICS:
            return OUTDOOR_METRICS[value.lower()]
    elif isinstance(value, numbers.Real) and not isinstance(value, bool) and value in OUTDOOR_METRICS.values():
        return int(value)
    raise ValueError(f'custom_outdoor_metric must be one of {list(OUTDOOR_METRICS)} (or its code, 0 to 7), not '
                     f'{value!r}.')


def metric_name(code: Any) -> str:
    """The name of the metric of a code (or name) of :data:`OUTDOOR_METRICS`."""
    code = metric_code(code)
    return next(name for name, number in OUTDOOR_METRICS.items() if number == code)


def check_outdoor_metric_arguments(metric: Any, alpha: Any, days: Any, where: str = '') -> int:
    """Check the arguments of the outdoor metric of the custom model, and warn if alpha or the days are outside the
    ranges of ASHRAE 55-2020, 5.4.2.1 (decision D7).

    :param metric: ``custom_outdoor_metric``, a name or code of :data:`OUTDOOR_METRICS`.
    :param alpha: ``custom_alpha``, between 0 and 1 (not included).
    :param days: ``custom_days``, an integer of at least 1.
    :param where: The zone, for the messages.
    :return: The code of the metric.
    :raises ValueError: If a value is not valid.
    """
    code = metric_code(metric)
    suffix = f' (zone {where!r})' if where else ''
    if isinstance(alpha, bool) or not isinstance(alpha, numbers.Real) or not 0 < alpha < 1:
        raise ValueError(f'custom_alpha must be a number between 0 and 1 (not included){suffix}, not {alpha!r}.')
    if isinstance(days, bool) or not isinstance(days, numbers.Real) or days != int(days) or days < 1:
        raise ValueError(f'custom_days must be an integer of at least 1{suffix}, not {days!r}.')
    if code == OUTDOOR_METRICS['rmot_alpha'] and not ALPHA_RANGE[0] <= alpha <= ALPHA_RANGE[1]:
        warnings.warn(f'custom_alpha {alpha}{suffix} is outside {ALPHA_RANGE[0]} to {ALPHA_RANGE[1]}, the ratio '
                      f'between the weights of consecutive days of ASHRAE 55-2020 (5.4.2.1); EN 16798-1 recommends '
                      f'0.8.', stacklevel=find_stack_level())
    if code == OUTDOOR_METRICS['ndrm'] and not DAYS_RANGE[0] <= days <= DAYS_RANGE[1]:
        warnings.warn(f'custom_days {days}{suffix} is outside the {DAYS_RANGE[0]} to {DAYS_RANGE[1]} days of ASHRAE '
                      f'55-2020 (5.4.2.1).', stacklevel=find_stack_level())
    return code


def ring_days(days: Iterable[Any] = ()) -> int:
    """The daily means that SetOutdoorMetric keeps: 30, or more if a zone has more ``custom_days``."""
    return max([_MIN_RING_DAYS] + [int(d) for d in days if isinstance(d, numbers.Real) and not isinstance(d, bool)])


def _number(value: float) -> str:
    """A number as the programs of the outdoor metric write it: as :func:`repr` (20.0, 12.345), but never with an
    exponent (finding B1-2 of the review of accim 1.2.0)."""
    return format_number(value, keep_decimal=True)


def building_program_lines(ring: int, initial: Optional[Mapping[str, Any]] = None) -> List[str]:
    """The lines of the program SetOutdoorMetric.

    :param ring: The number of daily means kept (:func:`ring_days`).
    :param initial: The values of the weather file (:func:`initial_values`); None without a weather file.
    """
    lines = ['set OutdoorDayClosed = 0',
             # The first timestep of the environment: the values of the days before the run period
             'if OutdoorInit == -1']
    if initial is not None:
        lines.append(f"if DayOfYear == {int(initial['start_day'])}")
        lines += [f'set Tday_{k} = {_number(v)}' for k, v in enumerate(initial['daily_means'][:ring], start=1)]
        lines += [f'set Tmid_{k} = {_number(v)}' for k, v in enumerate(initial['mid_ranges'], start=1)]
        lines += ['set OutdoorInit = 1', 'else', 'set OutdoorInit = 0', 'endif']
    else:
        lines.append('set OutdoorInit = 0')
    lines.append('endif')
    # Otherwise, the running mean of ASHRAE 55 of EnergyPlus, once it has calculated it
    lines.append('if (OutdoorInit == 0) && (PMOT <> 0)')
    lines += [f'set Tday_{k} = PMOT' for k in range(1, ring + 1)]
    lines += [f'set Tmid_{k} = PMOT' for k in range(1, len(_ATG_WEIGHTS))]
    lines += ['set OutdoorInit = 2', 'endif',
              # The days of the simulation, not those of the warm-up
              'if WarmupFlag == 0',
              # The first timestep of a day: the daily values of the previous day, if it was simulated
              f'if {FIRST_TIMESTEP}',
              'if OutdoorHours == 24']
    lines += [f'set Tday_{k} = Tday_{k - 1}' for k in range(ring, 1, -1)]
    lines += ['set Tday_1 = OutdoorSum/24']
    lines += [f'set Tmid_{k} = Tmid_{k - 1}' for k in range(len(_ATG_WEIGHTS) - 1, 1, -1)]
    lines += ['set Tmid_1 = (OutdoorMax+OutdoorMin)/2', 'set OutdoorDayClosed = 1', 'endif',
              'set OutdoorSum = 0', 'set OutdoorHours = 0', 'endif',
              # The end of an hour: the hourly value of the weather file
              'if Minute > 59.5',
              'if OutdoorHours == 0', 'set OutdoorMax = OutT', 'set OutdoorMin = OutT', 'else',
              'set OutdoorMax = @Max OutdoorMax OutT', 'set OutdoorMin = @Min OutdoorMin OutT', 'endif',
              'set OutdoorSum = OutdoorSum+OutT', 'set OutdoorHours = OutdoorHours+1', 'endif',
              'endif']
    if initial is not None:
        # The monthly means of the weather file
        for month, value in enumerate(initial['monthly_means'], start=1):
            lines += [f"{'if' if month == 1 else 'elseif'} Month == {month}",
                      f'set OutdoorMonthlyMean = {_number(value)}']
        lines.append('endif')
    return lines


def zone_program_lines(zone: str, ring: int, initial_running_mean: Optional[float] = None,
                       monthly_means: bool = False, mid_range_sensor: bool = False,
                       regime_metrics: Optional[Mapping[int, tuple]] = None,
                       initial_regime_running_means: Optional[Mapping[int, float]] = None) -> List[str]:
    """The lines of the program SetOutdoorMetric_<zone>.

    :param zone: The name of the zone in the EMS objects.
    :param ring: The number of daily means kept (:func:`ring_days`).
    :param initial_running_mean: The running mean of EN 16798-1 (B.1) of the weather file on the first day of the run
        period, with the alpha of the zone (:func:`initial_values`); None without a weather file.
    :param monthly_means: True if SetOutdoorMetric has the monthly means of a weather file.
    :param mid_range_sensor: True if T0 of 'te_ref_nl' is the sensor :data:`MID_RANGE_SENSOR` (the model has the
        Schedule:File object of the weather file); False for the mean of the maximum and minimum of the previous day.
    :param regime_metrics: The outdoor metric of each regime of the custom model of the zone with its own,
        ``{regime: (code, alpha, days)}`` (:func:`accim.sim.ems.custom_regimes.regime_metrics`), whose values the
        program also calculates (``ToutRegime_<regime>_<zone>``); None for none.
    :param initial_regime_running_means: The running mean of EN 16798-1 of the weather file on the first day of the
        run period with the alpha of each regime with 'rmot_alpha' and its own alpha, ``{regime: value}``; None without
        a weather file.
    """
    running_mean, initialised = f'RMOTa_{zone}', f'OutdoorMetricInit_{zone}'
    own = _own_running_means(regime_metrics)
    lines = [f'if {initialised} == -1']
    if initial_running_mean is not None:
        lines += ['if OutdoorInit == 1', f'set {running_mean} = {_number(initial_running_mean)}']
        lines += [f'set {_regime_running_mean(number, zone)} = {_number(initial_regime_running_means[number])}'
                  for number, _ in own]
        lines += [f'set {initialised} = 1', 'elseif OutdoorInit == 2']
    else:
        lines.append('if OutdoorInit == 2')
    lines += [f'set {running_mean} = PMOT']
    lines += [f'set {_regime_running_mean(number, zone)} = PMOT' for number, _ in own]
    lines += [f'set {initialised} = 1', 'endif', 'endif',
              # EN 16798-1 (B.1), recursive, with the daily mean of the previous day
              'if OutdoorDayClosed == 1',
              f'set {running_mean} = (1-CustAST_alpha)*Tday_1+CustAST_alpha*{running_mean}']
    lines += [f'set {_regime_running_mean(number, zone)} = (1-{_number(alpha)})*Tday_1+{_number(alpha)}*'
              f'{_regime_running_mean(number, zone)}' for number, alpha in own]
    lines += ['endif',
              'if CustAST_metric == 1', 'set Tout_metric = RMOT',
              'elseif CustAST_metric == 2', f'set Tout_metric = {running_mean}',
              # EN 16798-1 (B.2)
              'elseif CustAST_metric == 3',
              'set Tout_metric = (' + '+'.join(f'{_weight(w)}Tday_{k}' for k, w in enumerate(_B2_WEIGHTS, 1))
              + f')/{_B2_DIVISOR}',
              'elseif CustAST_metric == 4', 'set Tout_metric = Tday_1',
              # ASHRAE 55-2020 (5.4.2.1): the arithmetic mean of the custom_days previous days
              'elseif CustAST_metric == 5', 'set OutdoorDaysSum = Tday_1']
    for k in range(2, ring + 1):
        lines += [f'if CustAST_days >= {k}', f'set OutdoorDaysSum = OutdoorDaysSum+Tday_{k}', 'endif']
    lines += ['set Tout_metric = OutdoorDaysSum/CustAST_days', 'elseif CustAST_metric == 6']
    # Without the monthly means of a weather file, EnergyPlus stops
    lines.append('set Tout_metric = OutdoorMonthlyMean' if monthly_means else 'set Tout_metric = @FatalHaltEp 6')
    # The ATG (van der Linden et al., 2006): T0 is the mean of the maximum and minimum of the whole day, that of the
    # weather file (the sensor of its Schedule:File), or that of the previous day without it (task H2 of the review)
    lines += ['elseif CustAST_metric == 7',
              f"set OutdoorMidRange = {MID_RANGE_SENSOR if mid_range_sensor else 'Tmid_1'}",
              'set Tout_metric = (OutdoorMidRange+'
              + '+'.join(f'{_weight(w)}Tmid_{k}' for k, w in enumerate(_ATG_WEIGHTS[1:], 1)) + f')/{_ATG_DIVISOR}',
              'else', 'set Tout_metric = PMOT', 'endif',
              # In the zone sizing calculations, EnergyPlus runs the programs before InitOutdoorMetric, and the daily
              # means have no value (finding RES-14 of the review of 2026-12-22: the systems were sized without
              # setpoints): the mean of the design day, which all the daily means of a design day would be, as RMOT and
              # PMOT are then (accim.sim.ems.design_day_mean)
              f'if {SIZING_DONE} == 1', f'set {SIZING_DONE} = 1',
              'elseif (CustAST_metric > 1) && (CustAST_metric <> 6)', f'set Tout_metric = {DESIGN_DAY_MEAN}',
              'endif',
              f'set {OUTPUT_PREFIX}{zone} = Tout_metric']
    # The outdoor metric of the regimes with their own (accim.sim.ems.custom_regimes)
    for number, spec in sorted((regime_metrics or {}).items()):
        lines += _regime_metric_lines(number, zone, spec, ring, monthly_means, mid_range_sensor)
    calculated = [number for number, (code, _, _) in sorted((regime_metrics or {}).items())
                  if code in _NEEDS_INITIAL_VALUES]
    if calculated:
        # As that of the zone, in the zone sizing calculations
        lines += [f'if {SIZING_DONE} == 1', f'set {SIZING_DONE} = 1', 'else']
        lines += [f'set {regime_metric_variable(number, zone)} = {DESIGN_DAY_MEAN}' for number in calculated]
        lines.append('endif')
    return lines


def _weight(weight: float) -> str:
    return '' if weight == 1 else f'{weight}*'


def _regime_lines_match(idf, zones: Sequence[str], regime_metrics: Mapping[str, Mapping[int, tuple]]) -> bool:
    """True if the programs SetOutdoorMetric_<zone> (and InitOutdoorMetric) of a model calculate the outdoor metrics
    of the regimes of each zone, ``{zone: {regime: (code, alpha, days)}}``, and no others, so that they can be kept
    with the values of the weather file with which they begin."""
    building = idf.getobject('EnergyManagementSystem:Program', PROGRAM)
    init = idf.getobject('EnergyManagementSystem:Program', INIT_PROGRAM)
    if building is None or init is None:
        return False
    ring, monthly, mid_range = _ring_of(building), _has_monthly_means(building), reads_mid_range(idf)
    init_lines = set(_program_lines(init))
    for zone in zones:
        program = idf.getobject('EnergyManagementSystem:Program', f'{ZONE_PROGRAM_PREFIX}{zone}')
        if program is None:
            return False
        lines = _program_lines(program)
        specs = (regime_metrics or {}).get(zone) or {}
        found = {line.split('=')[0][len('set '):].strip() for line in lines
                 if line.startswith(f'set {REGIME_METRIC_PREFIX}')}
        if found != {regime_metric_variable(number, zone) for number in specs}:
            return False
        expected = [line for number, spec in specs.items()
                    for line in _regime_metric_lines(number, zone, spec, ring, monthly, mid_range)]
        for number, alpha in _own_running_means(specs):
            running_mean = _regime_running_mean(number, zone)
            expected += [f'set {running_mean} = PMOT',
                         f'set {running_mean} = (1-{_number(alpha)})*Tday_1+{_number(alpha)}*{running_mean}']
            if f'set {running_mean} = 0' not in init_lines:
                return False
        if not set(expected) <= set(lines):
            return False
    return True


def regime_metric_variable(number: int, zone: str) -> str:
    """The EMS variable of the outdoor metric of a regime of the custom model of a zone, ``ToutRegime_<regime>_<zone>``
    (the number of the regime, from 1)."""
    return f'{REGIME_METRIC_PREFIX}{int(number)}_{zone}'


def _regime_running_mean(number: int, zone: str) -> str:
    return f'{_REGIME_RUNNING_MEAN_PREFIX}{int(number)}_{zone}'


def _own_running_means(regimes: Optional[Mapping[int, tuple]]) -> List[Tuple[int, float]]:
    """The regimes with the metric 'rmot_alpha' and their own alpha (their running means of EN 16798-1), and their
    alphas."""
    return [(number, alpha) for number, (code, alpha, _) in sorted((regimes or {}).items())
            if code == OUTDOOR_METRICS['rmot_alpha'] and alpha is not None]


def _regime_metric_lines(number: int, zone: str, spec: tuple, ring: int, monthly_means: bool,
                         mid_range_sensor: bool) -> List[str]:
    """The lines that set the outdoor metric of a regime, ``ToutRegime_<regime>_<zone>``, with the equations of the
    metrics of the zone (:func:`zone_program_lines`), the alpha and days of the regime (those of the zone, the inputs
    ``CustAST_alpha`` and ``CustAST_days``, if they are None)."""
    code, alpha, days = spec
    target = regime_metric_variable(number, zone)
    if code == OUTDOOR_METRICS['pmot']:
        return [f'set {target} = PMOT']
    if code == OUTDOOR_METRICS['rmot']:
        return [f'set {target} = RMOT']
    if code == OUTDOOR_METRICS['rmot_alpha']:
        return [f"set {target} = {_regime_running_mean(number, zone) if alpha is not None else f'RMOTa_{zone}'}"]
    if code == OUTDOOR_METRICS['rmot_7day']:
        return [f'set {target} = (' + '+'.join(f'{_weight(w)}Tday_{k}' for k, w in enumerate(_B2_WEIGHTS, 1))
                + f')/{_B2_DIVISOR}']
    if code == OUTDOOR_METRICS['daily_mean']:
        return [f'set {target} = Tday_1']
    if code == OUTDOOR_METRICS['ndrm']:
        if days is not None:
            return [f'set {target} = (' + '+'.join(f'Tday_{k}' for k in range(1, int(days) + 1)) + f')/{int(days)}']
        lines = ['set OutdoorDaysSum = Tday_1']
        for k in range(2, ring + 1):
            lines += [f'if CustAST_days >= {k}', f'set OutdoorDaysSum = OutdoorDaysSum+Tday_{k}', 'endif']
        return lines + [f'set {target} = OutdoorDaysSum/CustAST_days']
    if code == OUTDOOR_METRICS['monthly_mean']:
        return [f'set {target} = OutdoorMonthlyMean' if monthly_means else f'set {target} = @FatalHaltEp 6']
    return [f"set OutdoorMidRange = {MID_RANGE_SENSOR if mid_range_sensor else 'Tmid_1'}",
            f'set {target} = (OutdoorMidRange+'
            + '+'.join(f'{_weight(w)}Tmid_{k}' for k, w in enumerate(_ATG_WEIGHTS[1:], 1)) + f')/{_ATG_DIVISOR}']


def init_program_lines(zones: Sequence[str], ring: int = _MIN_RING_DAYS,
                       regime_metrics: Optional[Mapping[str, Mapping[int, tuple]]] = None) -> List[str]:
    """The lines of the program InitOutdoorMetric, at the beginning of each environment: the daily values and the
    running means are 0 (the value of PMOT before EnergyPlus calculates it) until SetOutdoorMetric begins them, and
    EnergyPlus has sized the systems (as InitASTvariables tells the other programs).

    :param zones: The names of the zones in the EMS objects.
    :param ring: The number of daily means kept (:func:`ring_days`).
    :param regime_metrics: The outdoor metrics of the regimes of each zone with their own (see
        :func:`zone_program_lines`), ``{zone: {regime: (code, alpha, days)}}``; None for none.
    """
    lines = ([INIT_LINE, 'set OutdoorInit = -1', 'set OutdoorDayClosed = 0', 'set OutdoorSum = 0',
              'set OutdoorHours = 0']
             + [f'set Tday_{k} = 0' for k in range(1, ring + 1)]
             + [f'set Tmid_{k} = 0' for k in range(1, len(_ATG_WEIGHTS))])
    for zone in zones:
        lines += [f'set OutdoorMetricInit_{zone} = -1', f'set RMOTa_{zone} = 0']
        lines += [f'set {_regime_running_mean(number, zone)} = 0'
                  for number, _ in _own_running_means((regime_metrics or {}).get(zone))]
    return lines


def global_variables(ring: int, zones: Sequence[str],
                     regime_metrics: Optional[Mapping[str, Mapping[int, tuple]]] = None) -> List[str]:
    """The EMS global variables of the programs (the inputs of the zones included, and the outdoor metrics of the
    regimes with their own, ``{zone: {regime: (code, alpha, days)}}``)."""
    names = [_FIRST_GLOBAL_VARIABLE, *INPUTS, 'OutdoorInit', 'OutdoorDayClosed', 'OutdoorSum', 'OutdoorHours',
             'OutdoorMax', 'OutdoorMin', 'OutdoorMonthlyMean']
    names += [f'Tday_{k}' for k in range(1, ring + 1)] + [f'Tmid_{k}' for k in range(1, len(_ATG_WEIGHTS))]
    for zone in zones:
        names += [f'RMOTa_{zone}', f'OutdoorMetricInit_{zone}', f'{OUTPUT_PREFIX}{zone}']
        regimes = (regime_metrics or {}).get(zone) or {}
        names += [regime_metric_variable(number, zone) for number in sorted(regimes)]
        names += [_regime_running_mean(number, zone) for number, _ in _own_running_means(regimes)]
    return names


def initial_values(epw: Union[str, Any], start_day: int, ring: int,
                   alphas: Mapping[str, float]) -> Dict[str, Any]:
    """The values of the weather file with which the programs begin on the first day of the run period (decision D3):
    the series of :func:`accim.sim.preview.outdoor_metrics`, whose first days take the last ones of the file.

    :param epw: The weather file.
    :param start_day: The first day of the run period (day of the year).
    :param ring: The number of daily means kept (:func:`ring_days`).
    :param alphas: The alpha of each zone.
    :return: ``start_day``; ``daily_means``, the daily means of the ``ring`` previous days (the previous one first);
        ``mid_ranges``, the means of the maximum and minimum of the 3 previous days; ``running_means``, the running
        mean of EN 16798-1 (B.1) of the day with the alpha of each zone, by zone; ``monthly_means``, those of the 12
        months.
    :raises ValueError: If the weather file does not have the 12 months (finding B1-2 of the review of accim 1.2.0).
    """
    try:
        status = os.stat(epw)
        key = (os.path.abspath(epw), status.st_mtime_ns, status.st_size, int(start_day), int(ring),
               tuple(sorted((str(zone), float(alpha)) for zone, alpha in alphas.items())))
    except (OSError, TypeError, ValueError):
        key = None
    if key is not None and key in _INITIAL_VALUES:
        return copy.deepcopy(_INITIAL_VALUES[key])
    values = _initial_values(epw, start_day, ring, alphas)
    if key is not None:
        _INITIAL_VALUES[key] = copy.deepcopy(values)
    return values


def _initial_values(epw: Union[str, Any], start_day: int, ring: int,
                    alphas: Mapping[str, float]) -> Dict[str, Any]:
    from accim.sim.preview import outdoor_metrics

    daily = outdoor_metrics(epw, frequency='daily')
    number_of_days = len(daily)
    first = (int(start_day) - 1) % number_of_days
    mean = daily['daily_mean'].to_numpy()
    mid_range = ((daily['daily_max'] + daily['daily_min']) / 2).to_numpy()
    running_means: Dict[str, float] = {}
    by_alpha: Dict[float, float] = {}
    for zone, alpha in alphas.items():
        if alpha not in by_alpha:
            by_alpha[alpha] = float(outdoor_metrics(epw, alpha=float(alpha), frequency='daily')['RMOT'].iloc[first])
        running_means[zone] = by_alpha[alpha]
    monthly = daily.groupby(daily['date'].dt.month)['daily_mean'].mean()
    missing = [month for month in range(1, 13) if month not in monthly.index]
    if missing:
        # The programs keep the monthly means of the 12 months: 'nan' would be the name of a variable in Erl (finding
        # B1-2 of the review of accim 1.2.0)
        raise ValueError(f'The weather file {epw} has no days of the months {missing}: the EMS programs of the '
                         f'outdoor metric keep the monthly means of the weather file, which must have the 12 months.')
    return {
        'start_day': first + 1,
        'daily_means': [float(mean[(first - k) % number_of_days]) for k in range(1, ring + 1)],
        'mid_ranges': [float(mid_range[(first - k) % number_of_days]) for k in range(1, len(_ATG_WEIGHTS))],
        'running_means': running_means,
        'monthly_means': [float(monthly.get(month, float('nan'))) for month in range(1, 13)],
    }


def mid_range_values(epw: Union[str, Any]) -> List[float]:
    """The mean of the maximum and minimum of the day of each hour of a weather file, T0 of 'te_ref_nl' (van der Linden
    et al., 2006): the values of the Schedule:File object :data:`MID_RANGE_SCHEDULE`, from the hour 1 of 1 January
    (8760 values, or 8784 with 29 February), with the maximum and minimum of the 24 hourly values of each day of
    :func:`accim.sim.preview.outdoor_metrics`.

    :param epw: The path of the weather file.
    :raises ValueError: If the weather file does not have the days of a whole year (365 or 366) from 1 January.
    """
    from accim.sim.preview import outdoor_metrics

    daily = outdoor_metrics(epw, frequency='daily')
    first = daily['date'].iloc[0]
    if len(daily) not in (365, 366) or (first.month, first.day) != (1, 1):
        raise ValueError(f"The outdoor metric 'te_ref_nl' needs a weather file of a whole year from 1 January (the "
                         f"hours of the Schedule:File object {MID_RANGE_SCHEDULE!r}), not {epw} ({len(daily)} days "
                         f"from {first.day:02d}/{first.month:02d}).")
    middle = (daily['daily_max'] + daily['daily_min']) / 2
    return [float(value) for value in middle for _ in range(24)]


def reads_mid_range(idf) -> bool:
    """True if the model has the EMS sensor :data:`MID_RANGE_SENSOR` of the Schedule:File object of the mean of the
    maximum and minimum of each day of a weather file (T0 of 'te_ref_nl')."""
    return idf.getobject('EnergyManagementSystem:Sensor', MID_RANGE_SENSOR) is not None


def mid_range_file_name(epw: Union[str, Any], values: Optional[Sequence[float]] = None) -> str:
    """The name of the CSV file of the Schedule:File object of T0 of 'te_ref_nl' of a weather file:
    ``<name of the weather file>_outdoor_mid_range_<hash>.csv``, with the first 8 characters of the SHA-1 of its values
    (:func:`mid_range_values`, or ``values``), as the CSV files of the clothing insulation of a function (task H6), so
    that two weather files with the same name in other folders (such as those of the present and of 2050) do not replace
    the file that the models of the other one read (finding A21 of the self-audit of 2026-11-11: before, the name was
    ``<name of the weather file>_outdoor_mid_range.csv``)."""
    import hashlib

    values = mid_range_values(epw) if values is None else values
    digest = hashlib.sha1(','.join(repr(float(value)) for value in values).encode('utf-8')).hexdigest()[:8]
    return f'{os.path.splitext(os.path.basename(os.fspath(epw)))[0]}{MID_RANGE_FILE_SUFFIX}_{digest}.csv'


def _set_mid_range_schedule(idf, epw: Union[str, Any]) -> None:
    """Give the model the Schedule:File object of the mean of the maximum and minimum of each day of a weather file, its
    CSV file (in the folder of the model, :func:`mid_range_file_name`) and the EMS sensor of its Schedule Value."""
    from accim.sim.schedule_files import write_schedule_file

    values = mid_range_values(epw)
    write_schedule_file(idf, MID_RANGE_SCHEDULE, values, mid_range_file_name(epw, values), epw=epw)
    if not reads_mid_range(idf):
        idf.newidfobject('EnergyManagementSystem:Sensor', Name=MID_RANGE_SENSOR,
                         OutputVariable_or_OutputMeter_Index_Key_Name=MID_RANGE_SCHEDULE,
                         OutputVariable_or_OutputMeter_Name='Schedule Value')


def _remove_mid_range_schedule(idf) -> None:
    """Remove the Schedule:File object of the mean of the maximum and minimum of each day and its EMS sensor (the CSV
    file stays: other models can read it)."""
    from accim.sim.schedule_files import remove_schedule_file

    sensor = idf.getobject('EnergyManagementSystem:Sensor', MID_RANGE_SENSOR)
    if sensor is not None:
        idf.removeidfobject(sensor)
    remove_schedule_file(idf, MID_RANGE_SCHEDULE)


def has_outdoor_metric_code(idf) -> bool:
    """True if the model has the programs of the outdoor metric of the custom model."""
    return idf.getobject('EnergyManagementSystem:Program', PROGRAM) is not None


def begins_with_weather_file(idf) -> bool:
    """True if the programs of the outdoor metric of the custom model of a model begin with the values of a weather
    file (``epw`` of :func:`set_outdoor_metric_code`), and False if they begin with PMOT (or the model has none)."""
    program = idf.getobject('EnergyManagementSystem:Program', PROGRAM)
    return program is not None and any(line.startswith('if DayOfYear ==') for line in _program_lines(program))


def standards_of_earlier_versions(idf) -> set:
    """The built-in comfort standards of :data:`accim.sim.ems.standard_lines.BUILT_IN_METRICS` and
    :data:`accim.sim.ems.standard_lines.WEATHER_FILE_METRICS` whose EMS code, in a model, is that of accim 1.0 or 1.1,
    which reads the running mean of ASHRAE 55 of EnergyPlus (PMOT) instead of the mean outdoor temperature of their
    comfort models. :func:`accim.sim.accis.modify_accis` keeps the code of the comfort standards that a model has, so
    their zones need neither the EMS code of the outdoor metric nor its inputs, which nothing would read. The code of
    this version always has a line with that mean in the subprograms of each of them. Empty in the models without
    subprograms (:func:`accim.sim.ems.programs.set_comfort_standard_code` removes them before it writes them)."""
    from accim.sim.ems.setast import subprogram_comfort_standard
    from accim.sim.ems.standard_lines import BUILT_IN_METRICS, WEATHER_FILE_METRICS

    reads: Dict[int, bool] = {}
    for program in idf.idfobjects['EnergyManagementSystem:Program']:
        number = subprogram_comfort_standard(program.Name)
        if number in BUILT_IN_METRICS or number in WEATHER_FILE_METRICS:
            reads[number] = reads.get(number, False) or any(
                _FIRST_GLOBAL_VARIABLE in line or 'RMOT' in line for line in _program_lines(program))
    return {number for number, found in reads.items() if not found}


def uses_outdoor_metric(idf) -> bool:
    """True if a zone of the model has an outdoor metric other than 'pmot' (``CustAST_metric`` is not 0 in its program
    SetInputData_<zone>), so that its custom model needs the EMS code of :func:`set_outdoor_metric_code`. The zones of
    the comfort standards of :data:`accim.sim.ems.standard_lines.WEATHER_FILE_METRICS` (JPN Rijal and JPN Aqilah 2025)
    do not count:
    their inputs are those of their outdoor metric with the weather file (:func:`outdoor_metric_needed`). The zones of
    the comfort standards of the registry with regimes count, whatever their outdoor metric: their code reads
    Tout_metric (:func:`accim.sim.ems.standard_lines.uses_regimes`); and so do those of the built-in comfort standards
    whose outdoor metric the EMS calculates (:data:`accim.sim.ems.standard_lines.BUILT_IN_METRICS`), whatever their
    inputs, unless their code is that of an earlier version (:func:`standards_of_earlier_versions`)."""
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.ems.standard_lines import BUILT_IN_METRICS, WEATHER_FILE_METRICS, regime_standards

    always = regime_standards() | (set(BUILT_IN_METRICS) - standards_of_earlier_versions(idf))
    for program in input_programs(idf).values():
        inputs = read_inputs(program)
        comfort_standard = _number_or_none(inputs.get('ComfStand'))
        if comfort_standard in always:
            return True
        if inputs.get(INPUTS[0], 0) != 0 and comfort_standard not in WEATHER_FILE_METRICS:
            return True
    # The regimes of the custom model with their own outdoor metric (task H5 of the review of accim 1.2.0)
    return bool(zone_regime_metrics(idf))


def zone_regime_metrics(idf) -> Dict[str, Dict[int, tuple]]:
    """The outdoor metrics of the regimes of the custom model of the zones of a model with their own: ``{zone:
    {regime: (code, alpha, days)}}``, read from the programs SelectCustomRegime_<zone>
    (:func:`accim.sim.ems.custom_regimes.custom_regimes_of`); only the zones with such regimes."""
    from accim.sim.ems.custom_regimes import custom_regimes_of, regime_metrics

    found = {zone: regime_metrics(regimes) for zone, regimes in custom_regimes_of(idf).items()}
    return {zone: metrics for zone, metrics in found.items() if metrics}


def _number_or_none(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def weather_file_zones(idf) -> List[str]:
    """The zones of a model whose comfort standard is one of
    :data:`accim.sim.ems.standard_lines.WEATHER_FILE_METRICS` (JPN Rijal and JPN Aqilah 2025), whose outdoor metric is
    another one with the values of the weather file of the simulation (not those whose code is that of an earlier
    version of accim, :func:`standards_of_earlier_versions`)."""
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.ems.standard_lines import WEATHER_FILE_METRICS

    standards = set(WEATHER_FILE_METRICS) - standards_of_earlier_versions(idf)
    return [zone for zone, program in input_programs(idf).items()
            if _number_or_none(read_inputs(program).get('ComfStand')) in standards]


def outdoor_metric_needed(idf, comfort_standards: Optional[Iterable[int]] = None, epw: Union[str, Any, None] = None
                          ) -> bool:
    """True if a model needs the EMS code of the outdoor metric (:func:`set_outdoor_metric_code`): if it has the EMS
    code of the custom model, or of a comfort standard of the registry whose outdoor metric the EMS calculates, and a
    zone has an outdoor metric other than 'pmot' (:func:`uses_outdoor_metric`); or if it has the EMS code of JPN Rijal
    or JPN Aqilah 2025 (:data:`accim.sim.ems.standard_lines.WEATHER_FILE_METRICS`) and a zone of them, and the weather
    file of the simulation is given (``epw``) or the programs of the outdoor metric of the model already begin with its
    values.

    :param comfort_standards: The comfort standards whose EMS code the model has, or None for all of them.
    :param epw: The weather file given to the function that writes the code, or None.
    """
    from accim.sim.ems.standard_lines import WEATHER_FILE_METRICS

    standards = None if comfort_standards is None else {int(n) for n in comfort_standards}
    with_metric = metric_comfort_standards() - standards_of_earlier_versions(idf)
    if (standards is None or bool(standards & with_metric)) and uses_outdoor_metric(idf):
        return True
    if standards is not None and not standards & set(WEATHER_FILE_METRICS):
        return False
    return bool(weather_file_zones(idf)) and (epw is not None or begins_with_weather_file(idf))


def initial_running_means(idf) -> Dict[str, Tuple[Any, str]]:
    """The alpha of each zone of a model (its input ``CustAST_alpha``) and the value of the weather file with which its
    running mean begins (in its program SetOutdoorMetric_<zone>); none in the models whose programs of the outdoor
    metric do not begin with the values of a weather file. See :func:`set_initial_running_means`."""
    from accim.sim.ems.inputs import input_programs, read_inputs

    if not begins_with_weather_file(idf):
        return {}
    found = {}
    for zone, inputs in input_programs(idf).items():
        program = idf.getobject('EnergyManagementSystem:Program', f'{ZONE_PROGRAM_PREFIX}{zone}')
        lines = [] if program is None else _program_lines(program)
        index = _initial_running_mean_line(lines, zone)
        if index is not None:
            found[zone] = read_inputs(inputs).get('CustAST_alpha'), lines[index]
    return found


def _initial_running_mean_line(lines: Sequence[str], zone: str) -> Optional[int]:
    """The line of SetOutdoorMetric_<zone> that gives its running mean the value of the weather file, or None."""
    for index, line in enumerate(lines[1:], start=1):
        if lines[index - 1] == 'if OutdoorInit == 1' and line.startswith(f'set RMOTa_{zone} = '):
            return index
    return None


def set_initial_running_means(idf, before: Mapping[str, Tuple[Any, str]]) -> None:
    """Give the running mean of EN 16798-1 of the zones whose alpha has changed, in a model whose programs begin with
    the values of a weather file and that keeps them, the value for its new alpha: until 2026-12-29 it began with that
    of the previous one (the 0.8 of a zone that then got BRA Rupp NV, 15, with its 0.6, for instance), a difference
    that disappears in some days.

    The value is calculated from the daily means of the days before the run period that the program SetOutdoorMetric
    keeps (30 of them at least), without the weather file: their weighted mean, which is less than 0.01 K from that of
    the whole file up to α = 0.8, whose weights add up to 0.001 beyond the 30 days.

    :param before: What :func:`initial_running_means` gave before the changes. The zones whose program begins with
        another value since then (written again with a weather file) keep it.
    """
    from accim.sim.ems.programs import set_program_lines

    changed = [(zone, alpha) for zone, (alpha, line) in initial_running_means(idf).items()
               if zone in before and before[zone][1] == line and before[zone][0] != alpha]
    if not changed:
        return
    means: Dict[int, float] = {}
    for line in _program_lines(idf.getobject('EnergyManagementSystem:Program', PROGRAM)):
        match = _DAILY_MEAN_LINE.match(line)
        if match and int(match.group(1)) not in means:
            means[int(match.group(1))] = float(line[match.end():])
    for zone, alpha in changed:
        weights = {day: float(alpha) ** (day - 1) for day in means}
        value = sum(weights[day] * mean for day, mean in means.items()) / sum(weights.values())
        program = idf.getobject('EnergyManagementSystem:Program', f'{ZONE_PROGRAM_PREFIX}{zone}')
        lines = _program_lines(program)
        lines[_initial_running_mean_line(lines, zone)] = f'set RMOTa_{zone} = {_number(value)}'
        set_program_lines(program, lines)


def set_weather_file_lines(idf, enabled: bool) -> None:
    """Write the code of the comfort standards of :data:`accim.sim.ems.standard_lines.WEATHER_FILE_METRICS` in the
    programs of a model with the outdoor metric of the weather file, Tout_metric (``enabled``), or with RMOT
    (:func:`accim.sim.ems.standard_lines.weather_file_lines`)."""
    from accim.sim.ems.programs import set_program_lines
    from accim.sim.ems.standard_lines import weather_file_lines

    for program in idf.idfobjects['EnergyManagementSystem:Program']:
        lines = _program_lines(program)
        new = weather_file_lines(program.Name, lines, enabled)
        if new != lines:
            set_program_lines(program, new)


def _set_weather_file_inputs(zone_programs: Mapping[str, Any]) -> None:
    """Give the inputs of the outdoor metric of the weather file (``CustAST_metric``, ``CustAST_alpha`` and
    ``CustAST_days``) to the zones of the comfort standards of
    :data:`accim.sim.ems.standard_lines.WEATHER_FILE_METRICS`."""
    from accim.sim.ems.inputs import read_inputs, set_inputs
    from accim.sim.ems.programs import set_program_lines
    from accim.sim.ems.standard_lines import weather_file_inputs

    for program in zone_programs.values():
        values = weather_file_inputs(read_inputs(program).get('ComfStand'))
        if values is None:
            continue
        missing = set_inputs(program, values)
        if missing:
            set_program_lines(program, _program_lines(program) + [f'set {name} = {values[name]}' for name in missing])


def _set_built_in_metric_inputs(zone_programs: Mapping[str, Any], earlier: Iterable[int] = ()) -> None:
    """Give the inputs of their outdoor metric (``CustAST_metric``, ``CustAST_alpha`` and ``CustAST_days``) to the
    zones of the built-in comfort standards whose outdoor metric the EMS calculates
    (:data:`accim.sim.ems.standard_lines.BUILT_IN_METRICS`; IND IMAC R 7DRM, 9, for instance: the arithmetic mean of the
    7 previous days), whatever the inputs that they had (those of the outdoor metric of the custom model, or of another
    comfort standard).

    :param earlier: The comfort standards of the model whose code is that of an earlier version of accim
        (:func:`standards_of_earlier_versions`), whose zones keep their inputs.
    """
    from accim.sim.ems.inputs import read_inputs, set_inputs
    from accim.sim.ems.programs import set_program_lines
    from accim.sim.ems.standard_lines import built_in_metric, own_metric_inputs

    for program in zone_programs.values():
        comfort_standard = read_inputs(program).get('ComfStand')
        if built_in_metric(comfort_standard) is None or _number_or_none(comfort_standard) in earlier:
            continue
        values = own_metric_inputs(comfort_standard)
        missing = set_inputs(program, values)
        if missing:
            set_program_lines(program, _program_lines(program) + [f'set {name} = {values[name]}' for name in missing])


def _of_built_in_standards(values: Mapping[str, Mapping[str, Any]], earlier: Iterable[int] = ()) -> str:
    """The end of the warning of the outdoor metrics that begin with PMOT: the built-in comfort standards of the zones
    of the model whose outdoor metric the EMS calculates, which are not the custom model that the name of the argument
    says.

    :param values: The inputs of each zone.
    :param earlier: The comfort standards whose code is that of an earlier version of accim, which reads PMOT
        (:func:`standards_of_earlier_versions`).
    """
    from accim.sim.ems.standard_lines import built_in_metric
    from accim.sim.standards import COMFORT_STANDARDS

    numbers = sorted({int(own['ComfStand']) for own in values.values()
                      if built_in_metric(own.get('ComfStand')) is not None} - set(earlier))
    if not numbers:
        return 'also the outdoor metric of the comfort standard of a zone'
    texts = [f'{COMFORT_STANDARDS[number].label} ({number}): {_metric_words(*built_in_metric(number))}'
             for number in numbers]
    return f"the outdoor metric of the comfort standard of a zone: {'; '.join(texts)}"


def _metric_words(name: str, alpha: float, days: int) -> str:
    """An outdoor metric in the messages: its name, and its alpha or its days if it uses them."""
    if name == 'rmot_alpha':
        return f"'{name}' with alpha {alpha}"
    return f"'{name}' with {days} days" if name == 'ndrm' else f"'{name}'"


def metric_comfort_standards() -> set:
    """The comfort standards that use the EMS code of the outdoor metric: the custom model (99), the registered
    comfort standards whose outdoor metric EnergyPlus does not calculate (:mod:`accim.sim.standards`), and the built-in
    ones whose outdoor metric the EMS calculates (:data:`accim.sim.ems.standard_lines.BUILT_IN_METRICS`)."""
    from accim.sim.ems.setast import CUSTOM_COMFORT_STANDARD
    from accim.sim.ems.standard_lines import outdoor_metric_standards

    return {CUSTOM_COMFORT_STANDARD} | outdoor_metric_standards()


def _remove(idf, objects) -> None:
    for obj in list(objects):
        idf.removeidfobject(obj)


def _program_lines(program) -> List[str]:
    return [str(value).strip() for value in program.fieldvalues[2:]]


def _zone_frequencies(idf, zones: Sequence[str]) -> List[str]:
    """The frequencies of the Output:Variable objects of the comfort temperature of the zones (those with which the
    outputs of the metric of the zones are added)."""
    names = {f'COMFORT TEMPERATURE_{zone}'.upper() for zone in zones} | {'COMFORT TEMPERATURE'}
    frequencies = []
    for output in idf.idfobjects['Output:Variable']:
        if str(output.Variable_Name).upper() in names and output.Reporting_Frequency not in frequencies:
            frequencies.append(output.Reporting_Frequency)
    return frequencies


def _ring_of(program) -> int:
    """The number of daily means that a program SetOutdoorMetric keeps."""
    return max((int(match.group(1)) for line in _program_lines(program) if (match := _DAILY_MEAN_LINE.match(line))),
               default=0)


def _has_monthly_means(program) -> bool:
    """True if a program SetOutdoorMetric has the monthly means of a weather file."""
    return any(line.startswith(f'set {_MONTHLY_MEAN} =') for line in _program_lines(program))


def _set_custom_model_lines(idf, enabled: bool) -> None:
    """Write the programs of the custom model of a model (those of accim 1.0.0 or later) with its outdoor metric,
    Tout_metric (``enabled``), or with the running mean of ASHRAE 55 of EnergyPlus, PMOT, as before accim 1.2.0:
    the comfort temperature (SetComfTemp), the subprograms of its setpoints (SetAST_CS99_<chunk>), the hour counters
    (CountHours_<zone>, where it gets a branch of its own), the ventilation setpoint (SetVST, in mixed mode) and the
    conditions of its regimes (SelectCustomRegime_<zone>, :mod:`accim.sim.ems.custom_regimes`). The programs whose
    lines are not those of accim (of the comfort standards of the model) do not change. Those of an earlier version keep
    what they do for the other comfort standards: they only get the branch of the custom model."""
    from accim.sim.ems import program_lines as pl
    from accim.sim.ems.custom_regimes import PROGRAM_PREFIX as REGIME_PROGRAM_PREFIX
    from accim.sim.ems.programs import set_program_lines
    from accim.sim.ems.setast import CUSTOM_COMFORT_STANDARD

    def replace(program, lines: Sequence[str]) -> None:
        if list(lines) != _program_lines(program):
            set_program_lines(program, lines)

    variable = pl.OUTDOOR_METRIC_VARIABLE
    old, new = ('PMOT', variable) if enabled else (variable, 'PMOT')
    comfort_temperature = {False: 'set ComfTemp = PMOT*m+n', True: f'set ComfTemp = {variable}*m+n'}
    subprogram = re.compile(rf'^SetAST_CS{CUSTOM_COMFORT_STANDARD}_\d+$', re.IGNORECASE)
    word = re.compile(rf'\b{old}\b')
    for program in idf.idfobjects['EnergyManagementSystem:Program']:
        name = str(program.Name)
        if name.upper() == 'SETCOMFTEMP':
            replace(program, [comfort_temperature[enabled] if line == comfort_temperature[not enabled] else line
                              for line in _program_lines(program)])
        elif subprogram.match(name) or name.upper().startswith(REGIME_PROGRAM_PREFIX.upper()):
            replace(program, [word.sub(new, line) for line in _program_lines(program)])
        elif name.upper().startswith(_COUNT_HOURS_PREFIX.upper()):
            zone = name[len(_COUNT_HOURS_PREFIX):]
            lines = _program_lines(program)
            # Those of the built-in comfort standards, or with the branches of the registered ones
            # (accim.sim.standards), and those of accim 1.0 and 1.1
            for base_lines, variant_lines in (
                    (pl.COUNT_HOURS, pl.COUNT_HOURS_OUTDOOR_METRIC),
                    (pl.count_hours_lines(False), pl.count_hours_lines(True)),
                    [(pl.COUNT_HOURS_CONDITION_OF_EARLIER_VERSIONS, *own[1:])
                     for own in (pl.COUNT_HOURS, pl.COUNT_HOURS_OUTDOOR_METRIC)]):
                base, variant = (pl.format_lines(base_lines, zone=zone), pl.format_lines(variant_lines, zone=zone))
                source, target = (base, variant) if enabled else (variant, base)
                if lines == source:
                    replace(program, target)
                    break
            else:
                try:
                    standards = pl.chain_comfort_standards(lines)
                except ValueError:
                    continue
                # The hour counters of some comfort standards only (the output IDFs of AddAccis)
                base = pl.format_lines(pl.count_hours_lines(False), zone=zone)
                variant = pl.format_lines(pl.count_hours_lines(True), zone=zone)
                source, target = (base, variant) if enabled else (variant, base)
                if (standards is not None and CUSTOM_COMFORT_STANDARD in standards
                        and lines == pl.for_comfort_standards(source, standards)):
                    replace(program, pl.for_comfort_standards(target, standards))
        elif name.upper() == 'SETVST':
            lines = _program_lines(program)
            # The condition of the automatic opening of the windows stays (accim.sim.ems.auto_opening)
            automatic = pl.VST_AT_THE_CENTRE_AUTOMATIC in lines
            present = pl.registered_standards_in(lines)
            # As this version writes them, or an earlier one
            sources, targets = (
                [list(pl.set_vst_lines(metric, present)), *pl.vst_lines_of_earlier_versions(metric, present)]
                for metric in (not enabled, enabled))
            own = pl.with_automatic_opening(lines, False)
            if own in sources:
                replace(program, pl.with_automatic_opening(targets[sources.index(own)], automatic))


def _remove_outdoor_metric_code(idf, zone_programs: Mapping[str, Any]) -> None:
    """Remove the EMS objects of the outdoor metric of the custom model, and its inputs."""
    from accim.sim.ems.inputs import RUN_PROGRAM_PREFIX
    from accim.sim.ems.programs import set_program_lines

    zones = list(zone_programs)
    own_programs = {PROGRAM.upper(), INIT_PROGRAM.upper()} | {f'{ZONE_PROGRAM_PREFIX}{z}'.upper() for z in zones}
    outputs = {_OUTPUT.upper()} | {f'{OUTPUT_PREFIX}{zone}'.upper() for zone in zones}
    _remove(idf, [p for p in idf.idfobjects['EnergyManagementSystem:Program'] if p.Name.upper() in own_programs])
    _remove(idf, [m for m in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']
                  if m.Name.upper() in own_programs])
    _remove(idf, [g for g in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                  if str(g.fieldvalues[1]).strip() == _FIRST_GLOBAL_VARIABLE])
    _remove(idf, [o for o in idf.idfobjects['EnergyManagementSystem:OutputVariable'] if o.Name.upper() in outputs])
    _remove(idf, [o for o in idf.idfobjects['Output:Variable'] if str(o.Variable_Name).upper() in outputs])
    _remove_mid_range_schedule(idf)
    for zone, program in zone_programs.items():
        lines = _program_lines(program)
        kept = [line for line in lines if line.split('=')[0].replace('set', '', 1).strip() not in INPUTS]
        if kept != lines:
            set_program_lines(program, kept)
        run_program = idf.getobject('EnergyManagementSystem:Program', f'{RUN_PROGRAM_PREFIX}{zone}')
        if run_program is not None:
            run_line = f'run {ZONE_PROGRAM_PREFIX}{zone}'
            lines = _program_lines(run_program)
            if run_line in lines:
                set_program_lines(run_program, [line for line in lines if line != run_line])


def _run_period_dates(idf) -> List[str]:
    """The first days (dd/mm) of the RunPeriod objects of a model, without those repeated."""
    return list(dict.fromkeys(f'{int(run_period.Begin_Day_of_Month):02d}/{int(run_period.Begin_Month):02d}'
                              for run_period in idf.idfobjects['RunPeriod']))


def _run_period_start(idf) -> int:
    """The first day (of the year) of the first RunPeriod of a model."""
    from accim.sim.arguments import to_day_of_year

    dates = _run_period_dates(idf)
    if not dates:
        raise ValueError('The model has no RunPeriod: the outdoor metric of the custom model cannot begin with the '
                         'values of the weather file.')
    return to_day_of_year(dates[0], 'the first day of the RunPeriod')


def set_outdoor_metric_code(idf, enabled: bool, epw: Union[str, Any, None] = None, rewrite: bool = False) -> None:
    """Add (or update) the EMS objects of the outdoor metric of the custom model to a model with the ACCIS, or remove
    them.

    With ``enabled``:

    - the inputs ``CustAST_metric``, ``CustAST_alpha`` and ``CustAST_days`` in each program SetInputData_<zone> (with
      their default values if they are missing);
    - the programs SetOutdoorMetric (with a program calling manager at BeginTimestepBeforePredictor, before those of
      the zones), SetOutdoorMetric_<zone> (which RunACCIS_<zone> runs after SetInputData_<zone>) and InitOutdoorMetric
      (at BeginNewEnvironment), and their global variables;
    - the EMS output variables ``Tout_metric`` (of the zone that runs last, as the comfort temperature) and
      ``Tout_metric_<zone>``, with Output:Variable objects at the frequencies of those of the comfort temperature;
    - the programs of the custom model with its outdoor metric, Tout_metric, instead of PMOT: SetComfTemp, the
      subprograms SetAST_CS99_<chunk>, CountHours_<zone>, in mixed mode SetVST, and the programs of its regimes
      (SelectCustomRegime_<zone>, :mod:`accim.sim.ems.custom_regimes`).

    The daily means kept are those of :func:`ring_days` for the ``CustAST_days`` of the zones. With a weather file,
    the programs begin with its values on the first day of the first RunPeriod of the model (:func:`initial_values`);
    without it, and in the run periods that begin on other days, with the running mean of ASHRAE 55 of EnergyPlus (PMOT,
    decision D3), with a warning in both cases if a zone has a metric that EnergyPlus does not calculate.

    If a zone has 'te_ref_nl', with a weather file the model also gets the Schedule:File object
    :data:`MID_RANGE_SCHEDULE` (its CSV file in the folder of the model) and the sensor :data:`MID_RANGE_SENSOR`, with
    which T0 is the mean of the maximum and minimum of the day itself; without it, T0 is that of the previous day, with
    a warning (task H2 of the review of accim 1.2.0). The programs read the sensor if and only if they begin with the
    values of a weather file and a zone had 'te_ref_nl' when they were written: if a zone gets 'te_ref_nl' without the
    weather file in a model whose programs begin with the values of one and do not read it, they are written again,
    beginning with PMOT. Without a weather file and ``rewrite``, a model that already has the programs keeps them (and
    the values of the weather file with which they begin) if they keep enough daily means (and the monthly means, if a
    zone needs them).

    Without ``enabled``, all of them are removed, and the programs of the custom model use PMOT: the model is as
    before accim 1.2.0. :func:`accim.sim.ems.programs.set_comfort_standard_code` calls this function with
    ``enabled`` if the model has the code of the custom model and a zone has a metric other than 'pmot', or the code
    of JPN Rijal or JPN Aqilah 2025, a zone of them and the values of a weather file (:func:`outdoor_metric_needed`).

    JPN Rijal and JPN Aqilah 2025 (comfort standards 3 and 23,
    :data:`accim.sim.ems.standard_lines.WEATHER_FILE_METRICS`): when the programs begin with the values of a weather
    file (``epw``, or those of the programs of the model), their zones get the inputs of the running mean of EN 16798-1
    with α = 0.8 ('rmot_alpha'), and their code (their branches of SetComfTemp, CountHours_<zone> and SetVST, and their
    subprograms) reads Tout_metric instead of RMOT (finding B4-1 of the review of 1.2.0,
    :func:`accim.sim.ems.standard_lines.weather_file_lines`); otherwise their code reads RMOT, and the inputs of the
    outdoor metric of their zones are not used.

    :param idf: The model (eppy), with the ACCIS of accim 1.0.0 or later (programs SetInputData_<zone>).
    :param enabled: True to add or update them, False to remove them.
    :param epw: The weather file with which the programs begin; None for the running mean of ASHRAE 55 of
        EnergyPlus.
    :param rewrite: True to write the programs again even if the model has them (without ``epw``, they begin with
        PMOT).
    :raises ValueError: If a zone has the metric 'monthly_mean' and the programs do not have the monthly means of a
        weather file (decision D3), the model has no RunPeriod (with ``epw``), or the model already declares the EMS
        global variable Tout_metric.
    """
    from accim.sim.ems.inputs import INPUT_VARIABLES, RUN_PROGRAM_PREFIX, input_programs, read_inputs
    from accim.sim.ems.programs import add_program, set_program_lines

    zone_programs = input_programs(idf)
    zones = list(zone_programs)
    # The code of JPN Rijal and JPN Aqilah 2025 with RMOT, as accim writes the chains of the programs, until the end
    set_weather_file_lines(idf, False)
    if not enabled:
        _remove_outdoor_metric_code(idf, zone_programs)
        _set_custom_model_lines(idf, False)
        return

    # 1. The inputs of the zones
    began = initial_running_means(idf)
    defaults = {item.variable: item.default for item in INPUT_VARIABLES if item.variable in INPUTS}
    for zone, program in zone_programs.items():
        inputs = read_inputs(program)
        missing = [name for name in INPUTS if name not in inputs]
        if missing:
            set_program_lines(program, _program_lines(program) + [f'set {name} = {defaults[name]}' for name in missing])
    # The zones of the built-in comfort standards whose outdoor metric the EMS calculates have its inputs (IND IMAC R
    # 7DRM, 9, for instance: the arithmetic mean of the 7 previous days)
    earlier = standards_of_earlier_versions(idf)
    _set_built_in_metric_inputs(zone_programs, earlier)
    # The zones of JPN Rijal and JPN Aqilah 2025 have the inputs of their outdoor metric with the values of the weather
    # file; without them, their code reads RMOT, and their inputs are not used
    weather_zones = set(weather_file_zones(idf))
    with_weather_file = epw is not None or begins_with_weather_file(idf)
    if with_weather_file and weather_zones:
        _set_weather_file_inputs(zone_programs)
    values: Dict[str, Dict[str, Any]] = {zone: read_inputs(program) for zone, program in zone_programs.items()}
    # The outdoor metrics of the regimes of the custom model with their own (task H5 of the review of accim 1.2.0)
    regime_metrics = {zone: specs for zone, specs in zone_regime_metrics(idf).items() if zone in zone_programs}
    regime_days = [days for specs in regime_metrics.values() for _, _, days in specs.values() if days is not None]
    ring = ring_days([values[zone]['CustAST_days'] for zone in zones] + regime_days)
    metrics = {metric_code(values[zone]['CustAST_metric']) for zone in zones
               if with_weather_file or zone not in weather_zones}
    metrics |= {code for specs in regime_metrics.values() for code, _, _ in specs.values()}
    monthly = OUTDOOR_METRICS['monthly_mean'] in metrics
    te_ref = OUTDOOR_METRICS['te_ref_nl'] in metrics

    # 2. The programs: those of the model stay if they can (without a weather file); those that begin with the values
    # of a weather file read T0 of 'te_ref_nl' from its Schedule:File object, or are written again
    existing = idf.getobject('EnergyManagementSystem:Program', PROGRAM)
    # The lines of the programs depend on the outdoor metrics of the regimes, so they stay if they calculate them
    keep = (epw is None and not rewrite and _regime_lines_match(idf, zones, regime_metrics)
            and existing is not None and _ring_of(existing) >= ring
            and not any(_FORMER_VARIABLE in line for line in _program_lines(existing))
            and (not monthly or _has_monthly_means(existing))
            and not (te_ref and begins_with_weather_file(idf) and not reads_mid_range(idf))
            and all(idf.getobject('EnergyManagementSystem:Program', f'{ZONE_PROGRAM_PREFIX}{zone}') is not None
                    for zone in zones)
            and idf.getobject('EnergyManagementSystem:Program', INIT_PROGRAM) is not None)
    if keep:
        ring = _ring_of(existing)
        # The zones whose alpha is another one now (that of their comfort standard) begin with their running mean
        set_initial_running_means(idf, began)
    else:
        if regime_metrics and epw is None and begins_with_weather_file(idf):
            warnings.warn('The programs of the outdoor metric of the custom model are written again with the outdoor '
                          'metrics of its regimes, beginning with the running mean of ASHRAE 55 of EnergyPlus (PMOT), '
                          'without the weather file of the simulation (argument epw): give it to begin with its '
                          'values.', stacklevel=find_stack_level())
        if monthly and epw is None:
            raise ValueError("custom_outdoor_metric 'monthly_mean' needs the weather file of the simulation (argument "
                             "epw), whose monthly means the EMS programs keep (also the outdoor metric of a regime of "
                             "the custom model).")
        initial = None
        if epw is not None:
            alphas = {zone: values[zone]['CustAST_alpha'] for zone in zones}
            # The running means of the regimes with their own alpha
            alphas.update({f'{zone}#{number}': alpha for zone, specs in regime_metrics.items()
                           for number, alpha in _own_running_means(specs)})
            initial = initial_values(epw, _run_period_start(idf), ring, alphas)
            # The values are those of one day of the year: the other run periods begin as without the weather file
            first, *others = _run_period_dates(idf)
            if others and metrics & _NEEDS_INITIAL_VALUES:
                names = sorted(metric_name(code) for code in metrics & _NEEDS_INITIAL_VALUES)
                warnings.warn(f'The outdoor metric {names} begins with the values of the weather file (argument epw) '
                              f'only on the first day of the first RunPeriod of the model ({first}, dd/mm). In the '
                              f'run periods that begin on {others}, it begins with the running mean of ASHRAE 55 that '
                              f'EnergyPlus calculates (PMOT, the mean of 30 days), which can be some degrees away '
                              f'from it for a week or more: use one model for each run period '
                              f'({_of_built_in_standards(values, earlier)}).', stacklevel=find_stack_level())
        # T0 of 'te_ref_nl', from the weather file
        mid_range = epw is not None and te_ref
        if mid_range:
            _set_mid_range_schedule(idf, epw)
        else:
            _remove_mid_range_schedule(idf)
        # Written without a weather file, the programs begin with PMOT, and the code of the zones of JPN Rijal and JPN
        # Aqilah 2025 reads RMOT again: their outdoor metric is not used, so it is not one of those that begin with PMOT
        # (finding A25 of the self-audit of 2026-11-11; accim.sim.accis.modify_accis gives the warning of RMOT)
        started: set = set()
        if epw is None:
            started = {metric_code(values[zone]['CustAST_metric']) for zone in zones if zone not in weather_zones}
            started |= {code for specs in regime_metrics.values() for code, _, _ in specs.values()}
        if started & _NEEDS_INITIAL_VALUES:
            names = sorted(metric_name(code) for code in started & _NEEDS_INITIAL_VALUES)
            # The outdoor metric of the custom model, of a comfort standard defined by its data or of a built-in one of
            # accim.sim.ems.standard_lines.BUILT_IN_METRICS
            warnings.warn(f'The outdoor metric {names} begins with the running mean of ASHRAE 55 that EnergyPlus '
                          f'calculates (PMOT, the mean of 30 days), without a weather file (argument epw): give the '
                          f'weather file of the simulation to begin with its values '
                          f'({_of_built_in_standards(values, earlier)}).', stacklevel=find_stack_level())

        def write(name: str, lines: List[str]) -> None:
            program = idf.getobject('EnergyManagementSystem:Program', name)
            if program is None:
                add_program(idf, name, lines)
            else:
                set_program_lines(program, lines)

        write(PROGRAM, building_program_lines(ring, initial))
        for zone in zones:
            specs = regime_metrics.get(zone)
            regime_means = None
            if initial is not None and specs:
                regime_means = {number: initial['running_means'][f'{zone}#{number}']
                                for number, _ in _own_running_means(specs)}
            write(f'{ZONE_PROGRAM_PREFIX}{zone}',
                  zone_program_lines(zone, ring, None if initial is None else initial['running_means'][zone],
                                     initial is not None, mid_range_sensor=mid_range, regime_metrics=specs,
                                     initial_regime_running_means=regime_means))
        write(INIT_PROGRAM, init_program_lines(zones, ring, regime_metrics))
    if te_ref and not reads_mid_range(idf):
        warnings.warn("The outdoor metric 'te_ref_nl' takes as T0 the mean of the maximum and minimum of the previous "
                      "day without the weather file of the simulation (argument epw): give it to take that of the day "
                      "itself, as van der Linden et al. (2006) define it.", stacklevel=find_stack_level())

    # 3. RunACCIS_<zone> runs SetOutdoorMetric_<zone> after the inputs of the zone
    for zone in zones:
        run_program = idf.getobject('EnergyManagementSystem:Program', f'{RUN_PROGRAM_PREFIX}{zone}')
        if run_program is None:
            continue
        run_line = f'run {ZONE_PROGRAM_PREFIX}{zone}'
        lines = _program_lines(run_program)
        if run_line not in lines:
            index = next((n + 1 for n, line in enumerate(lines) if line.lower().startswith('run setinputdata_')), 0)
            set_program_lines(run_program, lines[:index] + [run_line] + lines[index:])

    # 4. The program calling managers: SetOutdoorMetric before the programs of the zones, and SetDesignDayMean, which a
    # model of accim 1.0 or 1.1 does not have, before all of them
    managers = idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']
    names = {m.Name.upper() for m in managers}
    if PROGRAM.upper() not in names:
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=PROGRAM,
                         EnergyPlus_Model_Calling_Point='BeginTimestepBeforePredictor', Program_Name_1=PROGRAM)
        managers = idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']
        position = next((n for n, m in enumerate(managers)
                         if str(m.Program_Name_1).upper().startswith(('SETGEOVAR', RUN_PROGRAM_PREFIX.upper()))
                         and str(m.EnergyPlus_Model_Calling_Point).upper() == 'BEGINTIMESTEPBEFOREPREDICTOR'), None)
        if position is not None:
            managers.insert(position, managers.pop(len(managers) - 1))
    if INIT_PROGRAM.upper() not in names:
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=INIT_PROGRAM,
                         EnergyPlus_Model_Calling_Point='BeginNewEnvironment', Program_Name_1=INIT_PROGRAM)
    add_design_day_mean(idf)

    # 5. The global variables, in one object
    _remove(idf, [g for g in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                  if str(g.fieldvalues[1]).strip() == _FIRST_GLOBAL_VARIABLE])
    declared = {str(name).strip().upper() for g in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                for name in g.fieldvalues[1:] if str(name).strip()}
    names = [name for name in global_variables(ring, zones, regime_metrics) if name.upper() not in declared]
    if names and names[0] != _FIRST_GLOBAL_VARIABLE:
        raise ValueError(f'The model already declares the EMS global variable {_FIRST_GLOBAL_VARIABLE}.')
    idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                     **{f'Erl_Variable_{n}_Name': name for n, name in enumerate(names, start=1)})

    # 6. The EMS output variables, and their Output:Variable objects
    frequencies = _zone_frequencies(idf, zones)
    requested = {(str(o.Variable_Name).upper(), str(o.Reporting_Frequency).upper())
                 for o in idf.idfobjects['Output:Variable']}
    for name, variable in [(_OUTPUT, _FIRST_GLOBAL_VARIABLE)] + [(f'{OUTPUT_PREFIX}{zone}',) * 2 for zone in zones]:
        if idf.getobject('EnergyManagementSystem:OutputVariable', name) is None:
            idf.newidfobject('EnergyManagementSystem:OutputVariable', Name=name, EMS_Variable_Name=variable,
                             Type_of_Data_in_Variable='Averaged', Update_Frequency='ZoneTimestep',
                             EMS_Program_or_Subroutine_Name='', Units='C')
        for frequency in frequencies:
            if (name.upper(), str(frequency).upper()) not in requested:
                idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name,
                                 Reporting_Frequency=frequency, Schedule_Name='')

    # 7. The programs of the custom model with Tout_metric, and those of JPN Rijal and JPN Aqilah 2025 if they begin
    # with the values of a weather file
    _set_custom_model_lines(idf, True)
    set_weather_file_lines(idf, begins_with_weather_file(idf))
