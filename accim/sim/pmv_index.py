# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Setpoints based on indices derived from the predicted mean vote (PMV) of Fanger.

The thermal comfort thermostats of EnergyPlus (``ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint``) keep the PMV
of each zone between a heating and a cooling setpoint. :func:`apply_pmv_index_setpoints` adds these thermostats and the
EMS programs that, at each timestep, convert the setpoints of an index derived from the PMV into the PMV setpoints of
the thermostats, and report the index of each zone and the hours within its setpoints. The indices of
:data:`PMV_INDICES` share all the EMS objects; only these lines depend on the index (:class:`PmvIndex`): the
coefficient of the season, the inverse of the index (the PMV whose index is the setpoint) and the monitor (the index of
the PMV of the zone).

- ``'apmv'``: the adaptive PMV of Yao et al. (2009), aPMV = PMV/(1 + λ·PMV), with the adaptive coefficient λ of the
  season; the PMV setpoint is aPMV/(1 − λ·aPMV). With the option ``adaptive_coefficient_by='pmv_sign'``, λ is that
  of the side of the scale of the PMV of the previous timestep (warm sensations, PMV >= 0, or cool ones), as Yao et
  al. (2009) and GB/T 50785-2012 define it, and each PMV setpoint is converted with the λ of its side. The
  coefficients can be keys of :data:`accim.constants.APMV_ADAPTIVE_COEFFICIENTS` (:func:`get_adaptive_coefficients`).
- ``'epmv'``: the PMV with the expectancy factor e of Fanger and Toftum (2002), ePMV = e·PMV, in the cooling season
  and on the warm side of the scale (also on the cool side with the option ``apply_to_heating``); the PMV setpoint is
  ePMV/e. With the option ``metabolic_correction``, the activity level of the occupants is also reduced by 6.7 % for
  each unit of PMV above neutral (:func:`metabolic_correction_names`).
- ``'pmv'``: the PMV itself; the setpoints are PMV setpoints.

:func:`accim.sim.apmv.apply_apmv_setpoints`, :func:`accim.sim.apmv.apply_epmv_setpoints` and
:func:`accim.sim.apmv.apply_pmv_setpoints` apply them with the arguments of each index.

With ``report_ppd_weighted_hours=True`` (decision 5 of section 6 of the review of accim 1.2.0), each zone also counts
the PPD-weighted hours of Method C of CEN/TR 16798-2:2019, Annex D (:func:`ppd_weighted_hours_lines`), which the models
of the ACCIS with temperature setpoints do not calculate (they have no PMV): the output ``PPD Weighted Hours_<zone>``
(:data:`PPD_WEIGHTED_HOURS_OUTPUTS`), which the reducer
:func:`accim.parametric_and_optimisation.objectives.ppd_weighted_hours` reads.

With ``mixed_mode=True`` (asked by the author on 2026-12-24), the EMS also opens and closes the windows of the occupied
zones, whose thermostats have no setpoints while their windows are open, when ``mixed_mode_control`` says:
:mod:`accim.sim.pmv_mixed_mode`. Without it, the default, the models are those of before: fully air-conditioned, with
the windows under the control of the model.
"""

import numbers
import warnings
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import pandas as pd

from accim._stack_level import find_stack_level
from accim.constants import EPMV_EXPECTANCY_RANGES, EPMV_MET_REDUCTION_PER_PMV
from accim.sim.ems.own_names import check_own_ems_names, names_checked
from accim.sim.ems.programs import add_program
from accim.sim.ems.setast import COOLING_SEASON_LINES
from accim.sim.hvac.schedules import find_schedule, give_schedule
from accim.sim.hvac.thermostats import (
    COMFORT_THERMOSTAT,
    FANGER_DUAL_SETPOINT,
    STAGED_THERMOSTAT,
    THERMOSTAT,
    check_demand_managers,
    faults_of,
    give_idle_thermostats,
    objects as _objects,
    remove_controls,
    remove_idle_thermostats,
    split_comfort_thermostats,
    thermostat_names,
    zone_lists,
    zones_of,
)
from accim.sim.outputs import only_at_timestep
from accim.sim.pmv_mixed_mode import DEFAULTS as _MIXED_MODE
from accim.sim.targets import resolve_targets, sanitize_ems_name
from accim.utils.people import get_people_objects

__all__ = [
    'ADAPTIVE_COEFFICIENT_BY',
    'APMV_DEFAULT_COEFFICIENTS',
    'IndexParameter',
    'METABOLIC_CORRECTION_OUTPUTS',
    'PMV_INDICES',
    'PMV_SETPOINT_SCHEDULES',
    'PPD_WEIGHTED_HOURS_OUTPUTS',
    'PPD_WEIGHTED_HOURS_PROGRAM',
    'PmvIndex',
    'apply_pmv_index_setpoints',
    'arguments_table',
    'both_adaptive_coefficients',
    'check_pmv_sign_setpoints',
    'get_adaptive_coefficients',
    'get_pmv_index',
    'metabolic_correction_names',
    'ppd_weighted_hours_lines',
    'program_names',
    'resolve_adaptive_coefficients',
    'zone_outputs',
]

#: The eppy or besos IDF object of a model
IDF = Any
#: The value of an argument of the setpoints: one number for all the zones, or a dictionary {zone: number}
ZoneValue = Union[float, Dict[str, float]]

#: The tolerances of the setpoints: the argument, the prefix of its EMS variable, and its default value
_TOLERANCES = (
    ('cooling_setpoint_tolerance_cooling_season', 'tolerance_cooling_sp_cooling_season', -0.1),
    ('cooling_setpoint_tolerance_heating_season', 'tolerance_cooling_sp_heating_season', -0.1),
    ('heating_setpoint_tolerance_cooling_season', 'tolerance_heating_sp_cooling_season', 0.1),
    ('heating_setpoint_tolerance_heating_season', 'tolerance_heating_sp_heating_season', 0.1),
)
#: The hour counters of each zone: the name of the EMS output variable and the prefix of its EMS variable
_COUNTERS = (
    ('Comfortable Hours', 'comfhour'),
    ('Discomfortable Hot Hours', 'discomfhour_heat'),
    ('Discomfortable Cold Hours', 'discomfhour_cold'),
    ('Discomfortable Total Hours', 'discomfhour'),
    ('Occupied hours', 'occupied_hour'),
)
#: The schedules of the PMV setpoints of the thermal comfort thermostats, ``<prefix>_<zone>`` (with the raw name of the
#: zone), heating and cooling, which the EMS sets at each timestep
PMV_SETPOINT_SCHEDULES = ('PMV_H_SP', 'PMV_C_SP')
#: The EMS output variables of the metabolic correction of the ePMV, ``<output>_<People>`` (one per People object), and
#: their units: the factor of the activity level and the corrected activity level (W/person)
METABOLIC_CORRECTION_OUTPUTS = (('Metabolic Correction Factor', ''), ('Corrected Activity Level', 'W'))
#: The EMS output of Method C of CEN/TR 16798-2:2019, Annex D, of each zone (``report_ppd_weighted_hours``), as in
#: :func:`zone_outputs`: {output: (prefix of its EMS variable, units, type of data)}
PPD_WEIGHTED_HOURS_OUTPUTS = {'PPD Weighted Hours': ('PpdWeightedHours', 'H', 'Summed')}
#: The program of Method C of each zone is this prefix and the suffix of the zone
PPD_WEIGHTED_HOURS_PROGRAM = 'count_ppd_weighted_hours_'


@dataclass(frozen=True)
class IndexParameter:
    """An argument of an index with a value for each zone, which the EMS program ``set_zone_input_data_<zone>`` sets.

    :ivar argument: The name of the argument (and of its column in :func:`arguments_table`).
    :ivar variable: The prefix of its EMS global variable (``<variable>_<zone>``).
    :ivar default: Its default value.
    :ivar default_for_missing: Its default value for the zones missing in a dictionary (the argument
        ``default_<argument>``).
    """

    argument: str
    variable: str
    default: float
    default_for_missing: float


def _identity(side: str, setpoint: str, suffix: str, options: Mapping[str, Any]) -> str:
    return setpoint


def _always(options: Mapping[str, Any]) -> bool:
    return True


@dataclass(frozen=True)
class PmvIndex:
    """An index derived from the PMV, and the Erl code that depends on it.

    :ivar key: The key of the index in :data:`PMV_INDICES` ('apmv').
    :ivar name: Its name in the EMS objects ('aPMV'): ``<name>_<zone>`` is the index of the zone, ``<name>_H_SP_<zone>``
        and ``<name>_C_SP_<zone>`` its setpoints, and ``apply_<name>_<zone>``, ``monitor_<name>_<zone>`` and
        ``count_<name>_comfort_hours_<zone>`` its programs.
    :ivar description: What the index is, with its source.
    :ivar parameters: Its arguments with a value for each zone.
    :ivar coefficient: The EMS variable of the coefficient of the current season (``<coefficient>_<zone>``), if the
        index has one, and ``coefficient_output`` the name of its EMS output variable.
    :ivar cooling_season_coefficient: The value of the coefficient in the cooling season, an Erl expression in which
        ``{s}`` is the suffix of the zone; and ``heating_season_coefficient``, in the heating season.
    :ivar global_variables: The prefixes of the EMS global variables of the coefficient and the parameters, in the
        order in which they are declared.
    :ivar inverse: The Erl expression of the PMV setpoint of the thermostat from a setpoint of the index,
        ``inverse(side, setpoint, suffix, options)``: ``side`` is 'H' (heating) or 'C' (cooling), and ``setpoint`` the
        Erl variable of the setpoint of the index.
    :ivar monitor: The Erl lines that set the index of the zone (``<name>_<zone>``) from its PMV (``PMV_<zone>``),
        ``monitor(suffix, options)``; None if the index is the PMV.
    :ivar options: The other parameters of the index (one value for all the zones), with their default values.
    :ivar validate: A function that checks the parameters and options, ``validate(values, options)``, where
        ``values`` has the value of each parameter and of its ``default_<argument>``.
    :ivar add_objects: A function that adds the EMS objects of the index besides those of the engine,
        ``add_objects(building, target_data, options, verbose)``, and returns the names of their programs, which run
        at each timestep after those of the zones; None if the index has none.
    :ivar resolve: A function that gives the values of the parameters to use from those given,
        ``resolve(values)`` (the keys of :data:`accim.constants.APMV_ADAPTIVE_COEFFICIENTS` of the aPMV, replaced by
        their coefficients); None if the values are used as given.
    :ivar seasonal_coefficient: Whether the program ``apply_<name>_<zone>`` sets the coefficient of the season,
        ``seasonal_coefficient(options)``; if not, the monitor sets it (the aPMV with
        ``adaptive_coefficient_by='pmv_sign'``).
    """

    key: str
    name: str
    description: str
    parameters: Tuple[IndexParameter, ...] = ()
    coefficient: Optional[str] = None
    coefficient_output: Optional[str] = None
    cooling_season_coefficient: Optional[str] = None
    heating_season_coefficient: Optional[str] = None
    global_variables: Tuple[str, ...] = ()
    inverse: Callable[[str, str, str, Mapping[str, Any]], str] = _identity
    monitor: Optional[Callable[[str, Mapping[str, Any]], List[str]]] = None
    options: Mapping[str, Any] = field(default_factory=dict)
    validate: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = None
    add_objects: Optional[Callable[[Any, List[Dict[str, Any]], Mapping[str, Any], bool], List[str]]] = None
    resolve: Optional[Callable[[Mapping[str, Any]], Dict[str, Any]]] = None
    seasonal_coefficient: Callable[[Mapping[str, Any]], bool] = _always


#: The ways of choosing the adaptive coefficient λ of the aPMV: by the season of the calendar (``'season'``, the
#: coefficients of the cooling and heating seasons), or by the sign of the PMV of the previous timestep
#: (``'pmv_sign'``, the λ of warm sensations, PMV >= 0, and that of cool sensations, PMV < 0, as Yao et al., 2009, and
#: GB/T 50785-2012 define them)
ADAPTIVE_COEFFICIENT_BY = ('season', 'pmv_sign')
#: The adaptive coefficients λ of the aPMV by default (cooling and heating), which have no source of their own: a key
#: of the catalogue on one side only leaves the other side with them, with a warning (verdict #3 of the review of 1.2.0)
APMV_DEFAULT_COEFFICIENTS = {'adaptive_coefficient_cooling': 0.293, 'adaptive_coefficient_heating': -0.293}


def _by_pmv_sign(options: Mapping[str, Any]) -> bool:
    return options.get('adaptive_coefficient_by', 'season') == 'pmv_sign'


def _apmv_seasonal_coefficient(options: Mapping[str, Any]) -> bool:
    return not _by_pmv_sign(options)


def _apmv_inverse(side: str, setpoint: str, suffix: str, options: Mapping[str, Any]) -> str:
    # The PMV whose aPMV = PMV/(1 + lambda*PMV) is the setpoint, PMV = aPMV/(1 - lambda*aPMV) (Yao et al., 2009): with
    # the coefficient of the season, or, by the sign of the PMV, with that of the side of the scale of the setpoint
    # (the heating setpoint is negative, and the cooling one positive, where they are converted)
    coefficient = f'adap_coeff_{suffix}'
    if _by_pmv_sign(options):
        coefficient = f'adap_coeff_{"cooling" if side == "C" else "heating"}_{suffix}'
    return f'{setpoint}/(1-{coefficient}*{setpoint})'


def _apmv_monitor(suffix: str, options: Mapping[str, Any]) -> List[str]:
    lines = []
    if _by_pmv_sign(options):
        # The coefficient of the side of the scale of the PMV of the zone, that of the previous timestep (Yao et al.,
        # 2009; GB/T 50785-2012)
        lines = [f'if PMV_{suffix} >= 0', f'set adap_coeff_{suffix} = adap_coeff_cooling_{suffix}', 'else',
                 f'set adap_coeff_{suffix} = adap_coeff_heating_{suffix}', 'endif']
    return lines + [f'set aPMV_{suffix} = PMV_{suffix}/(1+adap_coeff_{suffix}*PMV_{suffix})']


def _apmv_validate(values: Mapping[str, Any], options: Mapping[str, Any]) -> None:
    if options['adaptive_coefficient_by'] not in ADAPTIVE_COEFFICIENT_BY:
        raise ValueError(f"adaptive_coefficient_by must be one of {list(ADAPTIVE_COEFFICIENT_BY)}, not "
                         f"{options['adaptive_coefficient_by']!r}.")


def get_adaptive_coefficients(key: str) -> Dict[str, Any]:
    """The adaptive coefficients λ of the aPMV of a key of :data:`accim.constants.APMV_ADAPTIVE_COEFFICIENTS`.

    :param key: The key, such as 'yao2009_chongqing_classrooms' or 'gbt50785_cold_general'.
    :return: A copy of its entry: ``cooling`` (the λ of warm sensations, PMV >= 0), ``heating`` (that of cool
        sensations, PMV < 0; None if the source gives none), ``grade``, ``source`` and ``notes``.
    :raises ValueError: If the key is not in the catalogue.
    """
    from accim.constants import APMV_ADAPTIVE_COEFFICIENTS

    if key not in APMV_ADAPTIVE_COEFFICIENTS:
        raise ValueError(f'{key!r} is not a key of accim.constants.APMV_ADAPTIVE_COEFFICIENTS: '
                         f'{list(APMV_ADAPTIVE_COEFFICIENTS)}.')
    return dict(APMV_ADAPTIVE_COEFFICIENTS[key])


def _adaptive_coefficient(value: Any, side: str, name: str, warned: set) -> Any:
    """The adaptive coefficient of an argument of the aPMV: a number, a dictionary {zone: number}, or a key of the
    catalogue (also as a value of the dictionary), replaced by its coefficient of the side ('cooling' or 'heating')."""
    if isinstance(value, Mapping):
        return {zone: _adaptive_coefficient(number, side, name, warned) for zone, number in value.items()}
    if not isinstance(value, str):
        return value
    entry = get_adaptive_coefficients(value)
    if entry[side] is None:
        raise ValueError(f'{name}: the adaptive coefficients {value!r} have no {side} coefficient ({entry["source"]}).')
    if entry['grade'] == 'literature' and value not in warned:
        warned.add(value)
        warnings.warn(f"The adaptive coefficients {value!r} are of the grade 'literature' ({entry['source']}): many of "
                      f"the coefficients of Zhang, Yao and Li (2024) saturate at the limit +/-0.66 of their fit, and "
                      f"some signs contradict the adaptive mechanism (a negative lambda of warm sensations in Cfb, "
                      f"Csc, Dfb and Dwa; a positive lambda of cool sensations in Af and Cfa): check them before "
                      f"using them.", stacklevel=find_stack_level())
    return entry[side]


def resolve_adaptive_coefficients(values: Mapping[str, Any]) -> Dict[str, Any]:
    """The values of the arguments of the aPMV with the keys of :data:`accim.constants.APMV_ADAPTIVE_COEFFICIENTS`
    replaced by their coefficients: those of ``adaptive_coefficient_cooling`` and
    ``default_adaptive_coefficient_cooling`` by the λ of warm sensations, and those of the heating arguments by that of
    cool sensations. A key of the grade 'literature' warns, and so does a key on one side when the other side has its
    numeric default (0.293 or −0.293, which has no source: the catalogue is made of pairs, verdict #3 of the review of
    1.2.0; ``adaptive_coefficients`` of :func:`accim.sim.apmv.apply_apmv_setpoints` sets both sides).

    :param values: The arguments (numbers, dictionaries {zone: number or key} or keys); the others are kept.
    :raises ValueError: If a key is not in the catalogue, or its entry has no coefficient of that side.
    """
    resolved = dict(values)
    for side, other in (('adaptive_coefficient_cooling', 'adaptive_coefficient_heating'),
                        ('adaptive_coefficient_heating', 'adaptive_coefficient_cooling')):
        if (side in resolved and other in resolved and _has_key(resolved[side])
                and _is_default_coefficient(resolved[other], other)):
            warnings.warn(f'{side} is a key of the catalogue of the adaptive coefficients, and {other} is its default, '
                          f'{APMV_DEFAULT_COEFFICIENTS[other]}, which has no source: give the key to '
                          f'adaptive_coefficients to use both coefficients of its entry, or give {other} too.',
                          stacklevel=find_stack_level())
    warned: set = set()
    for name, side in (('adaptive_coefficient_cooling', 'cooling'), ('adaptive_coefficient_heating', 'heating'),
                       ('default_adaptive_coefficient_cooling', 'cooling'),
                       ('default_adaptive_coefficient_heating', 'heating')):
        if name in resolved:
            resolved[name] = _adaptive_coefficient(resolved[name], side, name, warned)
    return resolved


def _has_key(value: Any) -> bool:
    """True if the value of an adaptive coefficient is a key of the catalogue, or a dictionary with one."""
    if isinstance(value, Mapping):
        return any(isinstance(item, str) for item in value.values())
    return isinstance(value, str)


def _is_default_coefficient(value: Any, name: str) -> bool:
    return (isinstance(value, numbers.Real) and not isinstance(value, bool)
            and float(value) == APMV_DEFAULT_COEFFICIENTS[name])


def both_adaptive_coefficients(key: str, cooling: Any = None, heating: Any = None) -> Tuple[str, str]:
    """The adaptive coefficients of both sides of a key of :data:`accim.constants.APMV_ADAPTIVE_COEFFICIENTS` (the
    argument ``adaptive_coefficients`` of :func:`accim.sim.apmv.apply_apmv_setpoints`), as the keys of each side.

    :param key: The key, whose entry must have both coefficients.
    :param cooling: The value of ``adaptive_coefficient_cooling``, which must be its default (0.293), or None.
    :param heating: The value of ``adaptive_coefficient_heating``, which must be its default (−0.293), or None.
    :raises ValueError: If the key is not in the catalogue or has no coefficient of a side, or the coefficients of the
        sides are given too (other numbers, keys or dictionaries).
    """
    if not isinstance(key, str):
        raise ValueError(f'adaptive_coefficients must be a key of accim.constants.APMV_ADAPTIVE_COEFFICIENTS, not '
                         f'{key!r}.')
    for name, value in (('adaptive_coefficient_cooling', cooling), ('adaptive_coefficient_heating', heating)):
        if value is not None and not _is_default_coefficient(value, name):
            raise ValueError(f'adaptive_coefficients ({key!r}) sets both coefficients: {name} cannot be given too '
                             f'({value!r}).')
    entry = get_adaptive_coefficients(key)
    missing = [side for side in ('cooling', 'heating') if entry[side] is None]
    if missing:
        raise ValueError(f'adaptive_coefficients: the adaptive coefficients {key!r} have no {missing[0]} coefficient '
                         f'({entry["source"]}); give the coefficient of that side as a number.')
    return key, key


def check_pmv_sign_setpoints(setpoints: Mapping[str, Any]) -> None:
    """Check the signs of the setpoints of the aPMV with ``adaptive_coefficient_by='pmv_sign'`` (finding A3-2 of the
    review of 1.2.0, verdict #4): the cooling setpoint is on the warm side of the scale (≥ 0), converted with the λ of
    warm sensations, and the heating setpoint on the cool side (≤ 0), with that of cool sensations.

    :param setpoints: The setpoints by argument (``pmv_cooling_setpoint``, ``default_pmv_cooling_setpoint``,
        ``pmv_heating_setpoint``, ``default_pmv_heating_setpoint``): numbers or dictionaries {zone: number}.
    :raises ValueError: If a cooling setpoint is negative or a heating setpoint positive.
    """
    for name, value in setpoints.items():
        cooling = 'cooling' in name
        for zone, number in (value.items() if isinstance(value, Mapping) else [(None, value)]):
            if isinstance(number, numbers.Real) and (number < 0 if cooling else number > 0):
                where = f' (zone {zone!r})' if zone is not None else ''
                raise ValueError(f"{name} must be {'>= 0' if cooling else '<= 0'} with adaptive_coefficient_by="
                                 f"'pmv_sign'{where}, not {number}: it is converted into the PMV setpoint of the "
                                 f"thermostat with the adaptive coefficient of the "
                                 f"{'warm' if cooling else 'cool'} sensations.")


# ------------------------------------------------------------------------------------------------------------------
# ePMV (Fanger and Toftum, 2002)
# ------------------------------------------------------------------------------------------------------------------

#: The highest PMV with which the metabolic correction of the ePMV reduces the activity level: the end of the scale of
#: thermal sensation
_MAX_METABOLIC_PMV = 3
#: The schedule objects that can be the activity level schedule of a People object, and the EMS actuators of their
#: values ('Schedule Value')
_SCHEDULE_TYPES = ('Schedule:Compact', 'Schedule:Constant', 'Schedule:Year', 'Schedule:File')


def _epmv_inverse(side: str, setpoint: str, suffix: str, options: Mapping[str, Any]) -> str:
    # ePMV = e*PMV on the warm side of the scale (also on the cool side with apply_to_heating), so the PMV setpoint is
    # the setpoint divided by e, which is 1 in the heating season
    if side == 'C' or options['apply_to_heating']:
        return f'{setpoint}/e_{suffix}'
    return setpoint


def _epmv_monitor(suffix: str, options: Mapping[str, Any]) -> List[str]:
    if options['apply_to_heating']:
        return [f'set ePMV_{suffix} = e_{suffix}*PMV_{suffix}']
    # The expectancy factor only applies to warm sensations (the upper limit of the comfort zone)
    return [
        f'if PMV_{suffix} > 0',
        f'set ePMV_{suffix} = e_{suffix}*PMV_{suffix}',
        'else',
        f'set ePMV_{suffix} = PMV_{suffix}',
        'endif',
    ]


def _epmv_validate(values: Mapping[str, Any], options: Mapping[str, Any]) -> None:
    low = min(limits[0] for limits in EPMV_EXPECTANCY_RANGES.values())
    high = max(limits[1] for limits in EPMV_EXPECTANCY_RANGES.values())
    for name in ('expectancy_factor', 'default_expectancy_factor'):
        value = values[name]
        for number in (value.values() if isinstance(value, Mapping) else [value]):
            if isinstance(number, bool) or not isinstance(number, numbers.Real) or not low <= number <= high:
                raise ValueError(f'{name} must be between {low} and {high}, as the expectancy factor of Fanger and '
                                 f'Toftum (2002), not {number!r}.')
    for name in ('apply_to_heating', 'metabolic_correction'):
        if not isinstance(options[name], bool):
            raise ValueError(f'{name} must be True or False, not {options[name]!r}.')
    if options['apply_to_heating']:
        warnings.warn('Fanger and Toftum (2002) apply the expectancy factor of the ePMV only to the upper limit of the '
                      'comfort zone (warm sensations); with apply_to_heating=True, it also divides the heating '
                      'setpoint and multiplies the PMV of cool sensations.', stacklevel=find_stack_level())


def metabolic_correction_names(people_name: str) -> Dict[str, str]:
    """The names of the EMS objects of the metabolic correction of the ePMV of a People (or People:Instance) object.

    :param people_name: The name of the People object.
    :return: ``schedule``: the activity level schedule of the People object, which the EMS sets (a copy of its
        activity level schedule, which stays in the model as the activity level without the correction);
        ``base``: the sensor of the activity level without the correction; ``actuator``; ``program``; ``factor``:
        the global variable of the factor of the activity level (1 - 0.067·PMV); ``pmv``: the local variable of the
        PMV that reduces it.
    """
    suffix = sanitize_ems_name(people_name)
    return {
        'schedule': f'ePMV_Activity_{suffix}',
        'base': f'Activity_base_{suffix}',
        'actuator': f'Activity_act_{suffix}',
        'program': f'correct_activity_{suffix}',
        'factor': f'metabolic_factor_{suffix}',
        'pmv': f'metabolic_PMV_{suffix}',
    }


def _find_schedule(building: IDF, name: str) -> Tuple[Optional[str], Any]:
    """The type and the object of a schedule of the model whose value an EMS actuator can set ((None, None) if there
    is none of that name)."""
    for schedule_type in _SCHEDULE_TYPES:
        schedule = building.getobject(schedule_type, name)
        if schedule is not None:
            return schedule_type, schedule
    return None, None


def _metabolic_correction_lines(names: Mapping[str, str], suffixes: Sequence[str]) -> List[str]:
    """The Erl lines that set the activity level of a People object whose occupants are in the zones of ``suffixes``.

    The PMV that reduces it is that of the zone, or, if the People object applies to several zones, the mean PMV of
    its occupants in them (the simple mean while the zones are unoccupied).
    """
    pmv = names['pmv']
    if len(suffixes) == 1:
        mean = [f'set {pmv} = PMV_{suffixes[0]}']
    else:
        weighted, occupants, total = (f'{pmv}_{part}' for part in ('wsum', 'occupants', 'sum'))
        mean = [f'set {weighted} = 0', f'set {occupants} = 0', f'set {total} = 0']
        for suffix in suffixes:
            mean += [
                f'set {weighted} = {weighted} + PMV_{suffix}*People_Occupant_Count_{suffix}',
                f'set {occupants} = {occupants} + People_Occupant_Count_{suffix}',
                f'set {total} = {total} + PMV_{suffix}',
            ]
        mean += [f'if {occupants} > 0', f'set {pmv} = {weighted}/{occupants}', 'else',
                 f'set {pmv} = {total}/{len(suffixes)}', 'endif']
    return [
        # The PMV of the previous timestep, in the cooling season (the ePMV is the PMV in the heating season)
        'if CoolingSeason == 1',
        *mean,
        'else',
        f'set {pmv} = 0',
        'endif',
        # Only the warm sensations reduce the activity level, up to the end of the scale
        f'if {pmv} < 0',
        f'set {pmv} = 0',
        f'elseif {pmv} > {_MAX_METABOLIC_PMV}',
        f'set {pmv} = {_MAX_METABOLIC_PMV}',
        'endif',
        f'set {names["factor"]} = 1-{EPMV_MET_REDUCTION_PER_PMV}*{pmv}',
        f'set {names["actuator"]} = {names["base"]}*{names["factor"]}',
    ]


def _add_metabolic_correction(building: IDF, target_data: List[Dict[str, Any]], options: Mapping[str, Any],
                              verbose: bool) -> List[str]:
    """Add the metabolic correction of the ePMV, if ``options['metabolic_correction']``: in the cooling season, the
    activity level of the occupants is reduced by 6.7 % for each unit of PMV above neutral (Fanger and Toftum, 2002),
    with the PMV of the previous timestep.

    The activity level schedule of each People object becomes a copy of it that the EMS sets
    (:func:`metabolic_correction_names`), and the original schedule is the activity level without the correction.

    :return: The names of the programs, one for each People object.
    :raises ValueError: If the activity level schedule of a People object is not in the model.
    """
    if not options['metabolic_correction']:
        return []
    people_objects = {str(people.Name).upper(): people for people in get_people_objects(building)}
    suffixes_by_people: Dict[str, List[str]] = {}
    for target in target_data:
        for people_name in target['people_names']:
            suffixes_by_people.setdefault(people_name.upper(), []).append(target['ems_suffix'])

    programs = []
    for people_key, suffixes in suffixes_by_people.items():
        people = people_objects[people_key]
        names = metabolic_correction_names(people.Name)
        programs.append(names['program'])
        if building.getobject('EnergyManagementSystem:Program', names['program']) is not None:
            warnings.warn(f"The activity level of the People object '{people.Name}' already has the metabolic "
                          f"correction. Skipping.", stacklevel=find_stack_level())
            continue
        base_name = str(people.Activity_Level_Schedule_Name).strip()
        schedule_type, base = _find_schedule(building, base_name)
        if base is None:
            raise ValueError(f"The activity level schedule '{base_name}' of the People object '{people.Name}' is not "
                             f"a {', '.join(_SCHEDULE_TYPES)} object of the model, which the metabolic correction "
                             f"needs.")
        if len(suffixes) > 1:
            warnings.warn(f"The People object '{people.Name}' applies to several zones ({', '.join(suffixes)}), and "
                          f"it has one activity level: the metabolic correction reduces it with the mean PMV of its "
                          f"occupants in these zones.", stacklevel=find_stack_level())
        # 1. The activity level schedule that the EMS sets: a copy of that of the People object, so that it is the
        # same before the first timestep of each environment
        schedule = building.copyidfobject(base)
        schedule.Name = names['schedule']
        people.Activity_Level_Schedule_Name = names['schedule']
        # 2. The activity level without the correction, the actuator and the factor
        building.newidfobject('EnergyManagementSystem:Sensor', Name=names['base'],
                              OutputVariable_or_OutputMeter_Index_Key_Name=base_name,
                              OutputVariable_or_OutputMeter_Name='Schedule Value')
        building.newidfobject('EnergyManagementSystem:Actuator', Name=names['actuator'],
                              Actuated_Component_Unique_Name=names['schedule'], Actuated_Component_Type=schedule_type,
                              Actuated_Component_Control_Type='Schedule Value')
        building.newidfobject('EnergyManagementSystem:GlobalVariable', Erl_Variable_1_Name=names['factor'])
        # 3. The program
        add_program(building, names['program'], _metabolic_correction_lines(names, suffixes))
        # 4. The outputs: the factor and the corrected activity level (W/person)
        suffix = sanitize_ems_name(people.Name)
        for (output, units), variable in zip(METABOLIC_CORRECTION_OUTPUTS, (names['factor'], names['actuator'])):
            building.newidfobject('EnergyManagementSystem:OutputVariable', Name=f'{output}_{suffix}',
                                  EMS_Variable_Name=variable, Type_of_Data_in_Variable='Averaged',
                                  Update_Frequency='ZoneTimestep', Units=units)
        if verbose:
            print(f"Added the metabolic correction of the activity level of the People object '{people.Name}': "
                  f"{names['schedule']}, {names['base']}, {names['actuator']}, {names['program']}")
    return programs


#: The indices derived from the PMV, by key.
PMV_INDICES: Dict[str, PmvIndex] = {
    'apmv': PmvIndex(
        key='apmv',
        name='aPMV',
        description='adaptive predicted mean vote (Yao et al., 2009): aPMV = PMV/(1 + lambda*PMV)',
        parameters=(
            IndexParameter('adaptive_coefficient_cooling', 'adap_coeff_cooling',
                           APMV_DEFAULT_COEFFICIENTS['adaptive_coefficient_cooling'], 0.4),
            IndexParameter('adaptive_coefficient_heating', 'adap_coeff_heating',
                           APMV_DEFAULT_COEFFICIENTS['adaptive_coefficient_heating'], -0.4),
        ),
        coefficient='adap_coeff',
        coefficient_output='Adaptive Coefficient',
        cooling_season_coefficient='adap_coeff_cooling_{s}',
        heating_season_coefficient='adap_coeff_heating_{s}',
        global_variables=('adap_coeff', 'adap_coeff_heating', 'adap_coeff_cooling'),
        inverse=_apmv_inverse,
        monitor=_apmv_monitor,
        options={'adaptive_coefficient_by': 'season'},
        validate=_apmv_validate,
        resolve=resolve_adaptive_coefficients,
        seasonal_coefficient=_apmv_seasonal_coefficient,
    ),
    'epmv': PmvIndex(
        key='epmv',
        name='ePMV',
        description='PMV with the expectancy factor of Fanger and Toftum (2002): ePMV = e*PMV, in the cooling season',
        parameters=(IndexParameter('expectancy_factor', 'expectancy_factor', 0.8, 0.8),),
        coefficient='e',
        coefficient_output='Expectancy Factor',
        cooling_season_coefficient='expectancy_factor_{s}',
        heating_season_coefficient='1',
        global_variables=('e', 'expectancy_factor'),
        inverse=_epmv_inverse,
        monitor=_epmv_monitor,
        options={'apply_to_heating': False, 'metabolic_correction': False},
        validate=_epmv_validate,
        add_objects=_add_metabolic_correction,
    ),
    'pmv': PmvIndex(
        key='pmv',
        name='PMV',
        description='predicted mean vote (Fanger, 1970), as ISO 7730 and EN 16798-1',
    ),
}


def get_pmv_index(index: str) -> PmvIndex:
    """The index derived from the PMV of a key of :data:`PMV_INDICES` (in upper or lower case).

    :raises ValueError: If the key is not that of an index.
    """
    pmv_index = PMV_INDICES.get(str(index).lower())
    if pmv_index is None:
        raise ValueError(f'{index!r} is not an index derived from the PMV; the indices are {list(PMV_INDICES)}.')
    return pmv_index


def zone_outputs(pmv_index: PmvIndex, ppd_weighted_hours: bool = False) -> Dict[str, Tuple[str, str, str]]:
    """The EMS output variables that the setpoints of an index report for each zone, ``<output>_<zone>``: the
    coefficient of the season (if the index has one), the index of the zone, its setpoints with and without the
    tolerances, and the hour counters.

    :param pmv_index: The index (:data:`PMV_INDICES`).
    :param ppd_weighted_hours: True to add that of Method C, :data:`PPD_WEIGHTED_HOURS_OUTPUTS`
        (``report_ppd_weighted_hours``).
    :return: A dictionary {output: (prefix of its EMS variable, units, type of data)}, in the order in which they are
        added to the model.
    """
    name = pmv_index.name
    outputs = {}
    if pmv_index.coefficient is not None:
        outputs[pmv_index.coefficient_output] = (pmv_index.coefficient, '', 'Averaged')
    outputs.update({
        name: (name, '', 'Averaged'),
        f'{name} Heating Setpoint': (f'{name}_H_SP', '', 'Averaged'),
        f'{name} Cooling Setpoint': (f'{name}_C_SP', '', 'Averaged'),
        f'{name} Heating Setpoint No Tolerance': (f'{name}_H_SP_noTol', '', 'Averaged'),
        f'{name} Cooling Setpoint No Tolerance': (f'{name}_C_SP_noTol', '', 'Averaged'),
    })
    outputs.update({output: (variable, 'H', 'Summed') for output, variable in _COUNTERS})
    if ppd_weighted_hours:
        outputs.update(PPD_WEIGHTED_HOURS_OUTPUTS)
    return outputs


def _ppd_lines(pmv: str, ppd: str, suffix: str) -> List[str]:
    """The Erl lines that set ``ppd`` to the PPD of the PMV ``pmv`` (Erl variables), PPD = 100 − 95·exp(−0.03353·PMV⁴
    − 0.2179·PMV²) (ISO 7730:2025, clause 5, formula (5), as
    :func:`accim.data.postprocessing.long_term_discomfort.ppd_from_pmv`), with local variables: Erl evaluates the
    operators by groups ('*' before '-' and '+') and rejects a minus sign after '*', so the exponent is built in
    steps."""
    square, fourth, exponent = (f'ppd_{part}_{suffix}' for part in ('pmv2', 'pmv4', 'exp'))
    return [
        f'set {square} = {pmv}*{pmv}',
        f'set {fourth} = {square}*{square}',
        f'set {exponent} = 0.03353*{fourth}+0.2179*{square}',
        f'set {exponent} = 0-{exponent}',
        f'set {exponent} = @Exp {exponent}',
        f'set {ppd} = 100-95*{exponent}',
    ]


def ppd_weighted_hours_lines(pmv_index: PmvIndex, suffix: str, options: Mapping[str, Any]) -> List[str]:
    """The lines of the program ``count_ppd_weighted_hours_<zone>``: the PPD-weighted hours of the zone in the
    timestep, Method C of CEN/TR 16798-2:2019, Annex D, as
    :func:`accim.data.postprocessing.long_term_discomfort.ppd_weighted_hours` calculates them (decision 5 of section 6
    of the review of accim 1.2.0).

    The range is that of the setpoints of the index without the tolerances (``<index>_H_SP_noTol_<zone>`` and
    ``<index>_C_SP_noTol_<zone>``, ``pmv_heating_setpoint`` and ``pmv_cooling_setpoint``) on the scale of the PMV: the
    PMV whose index is each setpoint, the inverse of the index (:attr:`PmvIndex.inverse`, with which the thermostats
    get their PMV setpoints; the setpoints themselves with the PMV), so that the PMV of the zone (``PMV_<zone>``, the
    PMV that the EMS reads, of the previous timestep) is outside it when the index is outside the setpoints. In each
    timestep with occupants, the weighting factor is wf = PPD(PMV)/PPD(PMVlimit) (ISO 7730:2025, formula (5)) in the
    warm period, PMV ≥ PMVlimit,upper, and in the cold period, PMV < PMVlimit,lower, and 0 within the range (a PMV equal
    to the upper limit is outside it, with wf = 1, as the literal text of Annex D writes it, verdict #20 of the
    review); ``PpdWeightedHours_<zone>`` is wf times the length of the timestep (``ZoneTimeStep``), and 0 without
    occupants.

    :param pmv_index: The index of the setpoints (:data:`PMV_INDICES`).
    :param suffix: The suffix of the zone in the EMS objects.
    :param options: The options of the index (the inverse of the aPMV with ``adaptive_coefficient_by='pmv_sign'``
        takes the coefficient of each side of the scale).
    """
    name = pmv_index.name
    counter = f'{PPD_WEIGHTED_HOURS_OUTPUTS["PPD Weighted Hours"][0]}_{suffix}'
    ppd, ppd_limit, lower, upper = (f'ppd_{part}_{suffix}' for part in ('pmv', 'limit', 'lower', 'upper'))
    return [
        f'set {counter} = 0',
        f'if People_Occupant_Count_{suffix} > 0',
        *_ppd_lines(f'PMV_{suffix}', ppd, suffix),
        f'set {upper} = {pmv_index.inverse("C", f"{name}_C_SP_noTol_{suffix}", suffix, options)}',
        f'if PMV_{suffix} >= {upper}',
        *_ppd_lines(upper, ppd_limit, suffix),
        f'set {counter} = {ppd}/{ppd_limit}*ZoneTimeStep',
        'endif',
        f'set {lower} = {pmv_index.inverse("H", f"{name}_H_SP_noTol_{suffix}", suffix, options)}',
        f'if PMV_{suffix} < {lower}',
        *_ppd_lines(lower, ppd_limit, suffix),
        f'set {counter} = {counter}+{ppd}/{ppd_limit}*ZoneTimeStep',
        'endif',
        'endif',
    ]


def _resolve_targets(building: IDF) -> List[Dict[str, Any]]:
    """The targets of the EMS (see :func:`accim.sim.targets.resolve_targets`), as dictionaries."""
    return [target.as_dict() for target in resolve_targets(building)]


def _index_values(pmv_index: PmvIndex, index_parameters: Optional[Mapping[str, Any]]
                  ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """The values of the parameters of an index (with their ``default_<argument>``) and of its options."""
    given = dict(index_parameters or {})
    valid = ([p.argument for p in pmv_index.parameters] + [f'default_{p.argument}' for p in pmv_index.parameters]
             + list(pmv_index.options))
    unknown = [name for name in given if name not in valid]
    if unknown:
        raise ValueError(f'{unknown} are not parameters of the index {pmv_index.key!r}, whose parameters are '
                         f'{valid or "none"}.')
    values = {}
    for parameter in pmv_index.parameters:
        values[parameter.argument] = given.get(parameter.argument, parameter.default)
        values[f'default_{parameter.argument}'] = given.get(f'default_{parameter.argument}',
                                                             parameter.default_for_missing)
    if pmv_index.resolve is not None:
        values = pmv_index.resolve(values)
    options = {name: given.get(name, default) for name, default in pmv_index.options.items()}
    if pmv_index.validate is not None:
        pmv_index.validate(values, options)
    return values, options


def _check_other_indices(building: IDF, pmv_index: PmvIndex, suffixes: Sequence[str]) -> None:
    """Stop if the model has the setpoints of another index: both would actuate the same thermostats."""
    programs = {str(p.Name).upper() for p in building.idfobjects['EnergyManagementSystem:Program']}
    for other in PMV_INDICES.values():
        if other.key == pmv_index.key:
            continue
        zones = [suffix for suffix in suffixes if f'APPLY_{other.name}_{suffix}'.upper() in programs]
        if zones:
            raise ValueError(f'The model already has the setpoints of the {other.name} in {zones}: the setpoints of '
                             f'the {pmv_index.name} would actuate the same thermostats. Apply them to a model without '
                             f'the setpoints of other indices.')


def _skipped_output_message(building: IDF, name: str, variable: str) -> str:
    """The warning of an EMS output variable of the setpoints that is not added, since the model has one with its name:
    also if that one is of another EMS variable, and why. EnergyPlus does not tell the upper and lower case of the
    names apart, so a model with the ACCIS, whose zones have the output ``Occupied Hours_<zone>``, cannot have the
    ``Occupied hours_<zone>`` of the setpoints: both are the length of the timesteps in which the zone is occupied
    (until 2026-12-26 the warning only said that it was skipped)."""
    message = f"EMS Output Variable '{name}' already exists"
    found = building.getobject('EnergyManagementSystem:OutputVariable', name)
    found_variable = str(found.EMS_Variable_Name).strip()
    if found_variable.upper() == variable.upper():
        return f'{message}. Skipping.'
    zone = variable[len('occupied_hour_'):]
    accis = found_variable.upper() == f'OccHours_{zone}'.upper() and variable.startswith('occupied_hour_')
    same = ('which counts the occupied hours of the zone too, in the ACCIS: the values are the same' if accis
            else 'whose values are those that the outputs will have')
    return (f"{message}, as '{str(found.Name).strip()}' (EnergyPlus does not tell the upper and lower case apart), with "
            f"the EMS variable {found_variable}, {same}. Skipping.")


def _give_fanger_models(building: IDF, verbose: bool) -> None:
    """Give the Fanger model to the People objects that have not it (to the People:Definition objects of the
    People:Instance objects, in EnergyPlus 26.2), in their first empty field Thermal Comfort Model n Type and beside
    the models that they have (:func:`accim.sim.people.add_thermal_comfort_model`).

    EnergyPlus calculates the PMV of the occupants with that model only: without it, the model with these setpoints
    stops ("Invalid Output:Variable or Output:Meter Name = ZONE THERMAL COMFORT FANGER MODEL PMV", for the EMS sensor
    of each zone). Until 2026-12-24 these functions left the People objects as they were: add_vrf_system() gives the
    model to them, and set_pmv_input_parameters() to those that get a schedule from it, so a model with its own HVAC
    systems whose People objects had their schedules stopped. The inputs of the Fanger model (the schedules of the
    work efficiency, the clothing insulation and the air velocity) stay as they are: EnergyPlus names those that a
    People object lacks.

    :raises ValueError: Before changing anything, if a People object has no empty field for the model, or a
        People:Instance object references a People:Definition object that is not in the model.
    """
    from accim.sim.people import add_thermal_comfort_model

    add_thermal_comfort_model(building, 'Fanger', verbose=verbose)


def _replaced_thermostats(building: IDF, unique_zones: Sequence[str]) -> List[Any]:
    """The ZoneControl:Thermostat objects that the setpoints replace with thermal comfort ones
    (:func:`_ensure_infrastructure`): those of the zones of the setpoints without a thermal comfort thermostat, theirs
    or of a ZoneList. That of a ZoneList stays, since it can be of other zones too: EnergyPlus follows the thermal
    comfort thermostat that each zone of the setpoints gets."""
    lists = zone_lists(building)
    comfort = {zone.upper() for thermostat in _objects(building, COMFORT_THERMOSTAT)
               for zone in zones_of(thermostat, lists)}
    zones = {str(zone).strip().upper() for zone in unique_zones} - comfort
    return [thermostat for thermostat in _objects(building, THERMOSTAT)
            if str(thermostat.Zone_or_ZoneList_Name).strip().upper() in zones]


def _check_replaced_thermostats(building: IDF, thermostats: Sequence[Any],
                                replaced_by: str = 'these setpoints replace') -> None:
    """Look, before anything changes, at the other objects that name some thermostats that thermal comfort ones
    replace (:mod:`accim.sim.hvac.thermostats`): those that modify their control go with them, a
    ``DemandManager:Thermostats`` object is an error, and a ``FaultModel:ThermostatOffset`` object gets a warning.

    :param thermostats: The ZoneControl:Thermostat objects.
    :param replaced_by: Who replaces them, with its verb, for the messages.
    :raises ValueError: If a DemandManager:Thermostats object names one of those thermostats.
    """
    names = thermostat_names(building, thermostats)
    check_demand_managers(building, names, f'{replaced_by} with thermal comfort ones')
    for fault in faults_of(building, names):
        warnings.warn(f"The FaultModel:ThermostatOffset object '{fault.Name}' is of the thermostat "
                      f"'{fault.Thermostat_Name}', which {replaced_by} with a thermal comfort one: "
                      f"EnergyPlus no longer applies it.", UserWarning, stacklevel=find_stack_level())


def _warn_setpoints_kept(building: IDF, pmv_index: PmvIndex, suffixes: Sequence[str]) -> None:
    """Say, in one warning, that the model already has the setpoints of the index in some zones, whose EMS programs
    are not written again: the setpoints, the tolerances, the parameters of the index and the cooling season of the
    call are not applied to them. (Each object that is there gets its own warning afterwards, as before 2026-12-24,
    none of which said what it means.)"""
    programs = {str(p.Name).upper() for p in building.idfobjects['EnergyManagementSystem:Program']}
    zones = [suffix for suffix in suffixes if f'APPLY_{pmv_index.name}_{suffix}'.upper() in programs]
    if zones:
        warnings.warn(f'The model already has the setpoints of the {pmv_index.name} in {zones}: this call does not '
                      f'write their EMS programs again, so its setpoints, its tolerances, its parameters of the index '
                      f'and its cooling season are not applied to them (the model keeps those that it has). To change '
                      f'them, apply the setpoints to the model without them, or use the modifiers of '
                      f'accim.parametric_and_optimisation.funcs_for_besos.param_apmv, which change the setpoints and '
                      f'the coefficients of a model that has them.', UserWarning, stacklevel=find_stack_level())


def _warn_zones_without_hvac(building: IDF, unique_zones: Sequence[str]) -> None:
    """Say which zones of the setpoints have no HVAC systems: neither a ZoneHVAC:EquipmentConnections object nor an
    HVACTemplate:Zone object, which EnergyPlus expands into one. It stops with their thermal comfort thermostats ("has
    specified a Comfort control but is not a controlled zone")."""
    connected = {str(connections.Zone_Name).strip().upper()
                 for connections in _objects(building, 'ZoneHVAC:EquipmentConnections')}
    for object_type in building.idfobjects:
        if str(object_type).upper().startswith('HVACTEMPLATE:ZONE:'):
            connected.update(str(getattr(template, 'Zone_Name', '')).strip().upper()
                             for template in building.idfobjects[object_type])
    without = [zone for zone in unique_zones if str(zone).strip().upper() not in connected]
    if without:
        warnings.warn(f'The zones {without} have no HVAC systems (ZoneHVAC:EquipmentConnections objects), and '
                      f'EnergyPlus stops with the thermal comfort thermostat of a zone without them: add them to the '
                      f'model before these setpoints (accim.sim.apmv.add_vrf_system() adds a VRF system to each '
                      f'occupied zone).', UserWarning, stacklevel=find_stack_level())


def _warn_staged_thermostats(building: IDF, unique_zones: Sequence[str]) -> None:
    """Say which zones of the setpoints have a staged thermostat (ZoneControl:Thermostat:StagedDualSetpoint), whose
    setpoint temperatures EnergyPlus gives to the systems of the zone instead of those of its thermal comfort
    thermostat."""
    lists, zones = zone_lists(building), {str(zone).strip().upper() for zone in unique_zones}
    staged = [str(thermostat.Name) for thermostat in _objects(building, STAGED_THERMOSTAT)
              if any(zone.upper() in zones for zone in zones_of(thermostat, lists))]
    if staged:
        warnings.warn(f'The staged thermostats {staged} (ZoneControl:Thermostat:StagedDualSetpoint) control occupied '
                      f'zones with their own setpoint temperatures, which EnergyPlus takes instead of those of these '
                      f'setpoints: remove them from the model for its zones to follow the PMV.', UserWarning,
                      stacklevel=find_stack_level())


def _check_ems_names(target_data: Sequence[Mapping[str, Any]]) -> None:
    """Stop if two zones of the setpoints would have the same name in the EMS objects of accim, as the ACCIS does:
    the objects of the second one would not be added, since the model already has them, and its setpoint schedules
    would keep their constant value.

    :raises ValueError: If there are two such zones.
    """
    keys: Dict[str, str] = {}
    for target in target_data:
        other = keys.setdefault(str(target['ems_suffix']).upper(), target['df_key'])
        if other != target['df_key']:
            raise ValueError(f"The zones {other!r} and {target['df_key']!r} would have the same name in the EMS "
                             f"objects of accim ({target['ems_suffix']!r}: every character but letters, digits and "
                             f"'_' becomes '_'), so they would share them: rename one of them in the model.")


def _windows_of_a_mixed_mode(building: IDF) -> bool:
    """True if the EMS programs of a mixed mode open and close the windows of a model, and close them on the design days
    themselves: that of the ACCIS or that of these setpoints."""
    from accim.sim.pmv_mixed_mode import PROGRAM_PREFIX

    return any(str(program.Name).strip().upper().startswith((PROGRAM_PREFIX.upper(), 'SETWINDOWOPERATION_'))
               for program in building.idfobjects['EnergyManagementSystem:Program'])


# ==============================================================================
# MAIN FUNCTION
# ==============================================================================

def apply_pmv_index_setpoints(
        building: IDF,
        index: str = 'apmv',
        index_parameters: Optional[Mapping[str, Any]] = None,
        output_frequencies: Sequence[str] = ('hourly',),
        other_pmv_related_outputs: bool = True,
        pmv_cooling_setpoint: ZoneValue = 0.5,
        pmv_heating_setpoint: ZoneValue = -0.5,
        cooling_setpoint_tolerance_cooling_season: ZoneValue = -0.1,
        cooling_setpoint_tolerance_heating_season: ZoneValue = -0.1,
        heating_setpoint_tolerance_cooling_season: ZoneValue = 0.1,
        heating_setpoint_tolerance_heating_season: ZoneValue = 0.1,
        cooling_season_start: Union[float, str] = 121,
        cooling_season_end: Union[float, str] = 274,
        default_pmv_cooling_setpoint: float = 0.5,
        default_pmv_heating_setpoint: float = -0.5,
        default_cooling_setpoint_tolerance_cooling_season: float = -0.1,
        default_cooling_setpoint_tolerance_heating_season: float = -0.1,
        default_heating_setpoint_tolerance_cooling_season: float = 0.1,
        default_heating_setpoint_tolerance_heating_season: float = 0.1,
        verbose: bool = True,
        report_ppd_weighted_hours: bool = False,
        mixed_mode: bool = False,
        mixed_mode_control: Union[str, int, Mapping[str, Union[str, int]]] = _MIXED_MODE['mixed_mode_control'],
        ventilation_control: Union[int, Mapping[str, int]] = _MIXED_MODE['ventilation_control'],
        ventilation_setpoint_offset: ZoneValue = _MIXED_MODE['ventilation_setpoint_offset'],
        min_outdoor_temp: ZoneValue = _MIXED_MODE['min_outdoor_temp'],
        max_wind_speed: ZoneValue = _MIXED_MODE['max_wind_speed'],
        opening_factor_max_temp_diff: ZoneValue = _MIXED_MODE['opening_factor_max_temp_diff'],
        opening_factor_min_temp_diff: ZoneValue = _MIXED_MODE['opening_factor_min_temp_diff'],
        min_opening_factor: ZoneValue = _MIXED_MODE['min_opening_factor'],
) -> IDF:
    """
    Applies setpoints based on an index derived from the PMV of Fanger (see :data:`PMV_INDICES`).

    Each occupied zone gets a thermal comfort thermostat (Fanger, dual setpoint) whose PMV setpoints are schedules
    (``PMV_H_SP_<zone>`` and ``PMV_C_SP_<zone>``) that EMS programs set at each timestep: while the zone is occupied,
    the PMV whose index is the setpoint of the index (with its tolerance), and -100 and 100 otherwise. The EMS programs
    also report the index of each zone and count the hours within its setpoints. The model needs an HVAC system in
    each zone (see :func:`accim.sim.apmv.add_vrf_system`): a warning names those without one.

    On the design days (since 2026-12-26), the zones have their setpoints whether they are occupied or not, as those of
    the ACCIS (decision of the author of 2026-11-07), so that EnergyPlus sizes the HVAC systems for them: the occupancy
    of most models is 0 on their winter design day, so their heating was sized to little or nothing. Without the mixed
    mode, the windows of the model are also closed then (:mod:`accim.sim.ems.design_days`), as in full
    air-conditioning.

    It supports both legacy EnergyPlus versions (Zone-based) and modern versions (Space-based), resolving the
    hierarchy of the model (see :func:`accim.sim.targets.resolve_targets`); a zone with several occupant instances
    is controlled as a whole, with the PMV of its occupants averaged (weighted by their number).

    :param building: The eppy or besos IDF object to be modified.
    :param index: The key of the index in :data:`PMV_INDICES`: 'apmv', 'epmv' or 'pmv'.
    :param index_parameters: The parameters of the index (:attr:`PmvIndex.parameters`, each with its
        ``default_<argument>``, and :attr:`PmvIndex.options`); those not given take their default values.
    :param output_frequencies: The reporting frequencies of the outputs (e.g., ['hourly', 'timestep']).
    :param other_pmv_related_outputs: If True, adds other outputs of the comfort of the zones (Fanger PMV and PPD,
        operative and air temperatures).
    :param pmv_cooling_setpoint: The cooling setpoint, on the scale of the index: one number, or a dict
        {zone: number} (see :func:`accim.sim.apmv.get_available_target_names`).
    :param pmv_heating_setpoint: The heating setpoint, on the scale of the index. Number or dict. The thermostat heats
        up to neutral at most, and cools down to neutral at most: a heating setpoint that is above 0 with its tolerance,
        or a cooling setpoint below 0, is 0 in the thermostat, with a warning.
    :param cooling_setpoint_tolerance_cooling_season: The tolerance added to the cooling setpoint in the cooling
        season. Number or dict.
    :param cooling_setpoint_tolerance_heating_season: The tolerance added to the cooling setpoint in the heating
        season. Number or dict.
    :param heating_setpoint_tolerance_cooling_season: The tolerance added to the heating setpoint in the cooling
        season. Number or dict.
    :param heating_setpoint_tolerance_heating_season: The tolerance added to the heating setpoint in the heating
        season. Number or dict.
    :param cooling_season_start: The first day of the cooling season: the day of the year or 'dd/mm'.
    :param cooling_season_end: The day after the last day of the cooling season: the day of the year or 'dd/mm'. With
        the same day in both, there is no cooling season.
    :param default_pmv_cooling_setpoint: The cooling setpoint of the zones missing in the dict of
        ``pmv_cooling_setpoint`` (and the other ``default_*`` arguments, for the other arguments).
    :param verbose: If True, prints the objects that are added. The warnings are always issued.
    :param report_ppd_weighted_hours: True to count the PPD-weighted hours of each zone, Method C of CEN/TR
        16798-2:2019, Annex D, with the setpoints of the index without the tolerances as the range (the program
        ``count_ppd_weighted_hours_<zone>``, :func:`ppd_weighted_hours_lines`, and the summed output
        ``PPD Weighted Hours_<zone>``, in hours); False (the default) for none, as before accim 1.2.0.
    :param mixed_mode: True for mixed mode (:mod:`accim.sim.pmv_mixed_mode`): the EMS opens and closes the windows of
        the occupied zones, whose thermostats have no setpoints (neither heating nor cooling) while their windows have
        an opening. The windows of an occupied zone open if its HVAC system neither heated nor cooled in the previous
        timestep, the zone needs an opening to be held at its ventilation setpoint (with ``ventilation_control=2``, its
        index is above it), its index is below its cooling setpoint (or also above this one, if nothing can cool the
        zone: :func:`accim.sim.hvac.existing.zones_without_cooling`), the outdoor air is cooler than the zone and
        warmer than ``min_outdoor_temp``, and the wind speed is not above ``max_wind_speed``; on the design days they
        are closed. False (the default) for the models of before: fully air-conditioned, with the windows under the
        control of the model. The arguments below are those of the mixed mode: each one, a value for all the zones or a
        dict {zone: value} whose missing zones take the default of the argument.
    :param mixed_mode_control: What decides when the windows open, as in :class:`accim.sim.accis.AddAccis`:
        ``'default'`` (the default), the conditions above; or ``'rule'``, the rule of the ACCIS
        (:mod:`accim.sim.ems.window_rule`), which compares the temperatures of the zone and of the outdoor air in every
        timestep, also while the zone is cooled, with the setpoints of the index turned into operative temperatures. Or
        their codes, 0 and 1. ``'rule'`` needs ``mixed_mode=True`` (a ``ValueError`` otherwise).
    :param ventilation_control: How much the windows open, with the codes of :class:`accim.sim.accis.AddAccis`: 4 (the
        default), the automatic opening (:mod:`accim.sim.ems.auto_opening`): in every timestep, the opening factor that
        holds the zone at its ventilation setpoint, calculated from the heat balance of its air; or 2, the opening
        factor that depends on the difference between the indoor and outdoor temperatures (the last three arguments,
        which 4 does not use: other values than their defaults give a warning with it). 2 needs ``mixed_mode=True`` (a
        ``ValueError`` otherwise).
    :param ventilation_setpoint_offset: What is added to the middle of the heating and cooling setpoints (with their
        tolerances) for the ventilation setpoint, on the scale of the index.
    :param min_outdoor_temp: The outdoor air temperature (°C) at or below which the windows stay closed; the default,
        -50, is no limit.
    :param max_wind_speed: The wind speed (m/s) above which the windows stay closed; the default, 50, is no limit.
    :param opening_factor_max_temp_diff: With ``ventilation_control=2``, the difference between the temperatures of the
        zone and of the outdoor air (K) from which the windows open by ``min_opening_factor``.
    :param opening_factor_min_temp_diff: With ``ventilation_control=2``, the difference (K) up to which the windows
        open fully.
    :param min_opening_factor: With ``ventilation_control=2``, the opening factor of the windows from
        ``opening_factor_max_temp_diff`` (between 0 and 1; 1 opens them fully in every case).
    :return: The modified IDF object.
    :raises ValueError: If the index or its parameters are not valid, ``report_ppd_weighted_hours`` or ``mixed_mode``
        is not a boolean, an argument of the mixed mode is not valid or ``mixed_mode_control='rule'`` or
        ``ventilation_control=2`` is given without ``mixed_mode=True``, the model has the setpoints of another index,
        or, with the aPMV and ``adaptive_coefficient_by='pmv_sign'``, a cooling setpoint is negative or a heating
        setpoint positive (:func:`check_pmv_sign_setpoints`); or if a zone of the model has
        ``hvac_off_with_windows_open``, or ``mixed_mode_control`` 'rule', of the ACCIS, which act through its setpoint
        temperatures (:mod:`accim.sim.ems.thermal_comfort_zones`); or if the model has EMS objects of its own whose
        names it cannot share with those of the setpoints (:mod:`accim.sim.ems.own_names`, since 2026-12-29). The
        model is not changed then.
    """
    call = dict(locals())
    pmv_index = get_pmv_index(index)
    if not isinstance(report_ppd_weighted_hours, bool):
        raise ValueError(f'report_ppd_weighted_hours must be True or False, not {report_ppd_weighted_hours!r}.')
    values, options = _index_values(pmv_index, index_parameters)
    if pmv_index.key == 'apmv' and _by_pmv_sign(options):
        # Each setpoint is converted with the coefficient of its side of the scale (verdict #4 of the review of 1.2.0)
        check_pmv_sign_setpoints({'pmv_cooling_setpoint': pmv_cooling_setpoint,
                                  'default_pmv_cooling_setpoint': default_pmv_cooling_setpoint,
                                  'pmv_heating_setpoint': pmv_heating_setpoint,
                                  'default_pmv_heating_setpoint': default_pmv_heating_setpoint})

    # --- 1. RESOLVE TARGETS ---
    # The zones that the EMS controls, from the People objects of the model (and its People:Instance objects, in
    # EnergyPlus 26.2):
    # - ems_suffixes: the names of the zones in the EMS objects (e.g., "Space1_People1").
    # - df_keys: the names of the zones in the dictionaries of arguments (e.g., "Space1 People1").
    # - instance_counts: the number of occupant instances of the zones with several, whose PMV is averaged.
    target_data = _resolve_targets(building)
    ems_suffixes = [t['ems_suffix'] for t in target_data]
    df_keys = [t['df_key'] for t in target_data]
    instance_counts = {t['ems_suffix']: len(t['instance_keys']) for t in target_data if len(t['instance_keys']) > 1}
    # The schedules and thermostats belong to the zones, even if the comfort is calculated for each space
    unique_zones = list(dict.fromkeys(t['zone_name'] for t in target_data))
    _check_ems_names(target_data)
    _check_other_indices(building, pmv_index, ems_suffixes)
    _warn_setpoints_kept(building, pmv_index, ems_suffixes)
    _warn_zones_without_hvac(building, unique_zones)
    _warn_staged_thermostats(building, unique_zones)
    # The arguments of the mixed mode, before anything of the model changes
    from accim.sim import pmv_mixed_mode

    mixed_mode_arguments = pmv_mixed_mode.check_call(mixed_mode, dict(
        mixed_mode_control=mixed_mode_control, ventilation_control=ventilation_control,
        ventilation_setpoint_offset=ventilation_setpoint_offset, min_outdoor_temp=min_outdoor_temp,
        max_wind_speed=max_wind_speed,
        opening_factor_max_temp_diff=opening_factor_max_temp_diff,
        opening_factor_min_temp_diff=opening_factor_min_temp_diff, min_opening_factor=min_opening_factor),
        df_keys, building)

    # The arguments of each zone, before anything of the model changes too: a table with a row for each zone and a
    # column for each argument
    arguments = [(p.argument, values[p.argument], values[f'default_{p.argument}']) for p in pmv_index.parameters]
    arguments += [
        ('pmv_cooling_setpoint', pmv_cooling_setpoint, default_pmv_cooling_setpoint),
        ('pmv_heating_setpoint', pmv_heating_setpoint, default_pmv_heating_setpoint),
        ('cooling_setpoint_tolerance_cooling_season', cooling_setpoint_tolerance_cooling_season,
         default_cooling_setpoint_tolerance_cooling_season),
        ('cooling_setpoint_tolerance_heating_season', cooling_setpoint_tolerance_heating_season,
         default_cooling_setpoint_tolerance_heating_season),
        ('heating_setpoint_tolerance_cooling_season', heating_setpoint_tolerance_cooling_season,
         default_heating_setpoint_tolerance_cooling_season),
        ('heating_setpoint_tolerance_heating_season', heating_setpoint_tolerance_heating_season,
         default_heating_setpoint_tolerance_heating_season),
    ]
    df_arguments = arguments_table(df_keys, ems_suffixes, arguments)
    _warn_setpoints_across_neutral(df_arguments)
    if pmv_index.key == 'apmv':
        _warn_setpoints_beyond_the_apmv(df_arguments, options)

    # --- 2. PREPARE DATA ---
    # The dates 'dd/mm' as days of the year (e.g., "01/05" is 121)
    from accim.sim.arguments import to_day_of_year

    cooling_season_start = to_day_of_year(cooling_season_start, 'cooling_season_start')
    cooling_season_end = to_day_of_year(cooling_season_end, 'cooling_season_end')

    # --- 3. ENSURE INFRASTRUCTURE ---
    # What names the thermostats that the thermal comfort ones replace, before anything changes
    _check_replaced_thermostats(building, _replaced_thermostats(building, unique_zones))
    # ... and the zones of the ACCIS with hvac_off_with_windows_open or mixed_mode_control, which act through its
    # setpoint temperatures: the thermal comfort thermostats of these setpoints do not follow them (decided by the
    # author on 2026-12-26; until then the setpoints replaced their thermostats without a word)
    from accim.sim.ems.thermal_comfort_zones import (
        check_dynamic_clothing,
        check_thermostats,
        zones_with_dynamic_clothing,
    )

    check_thermostats(building, 'the setpoints based on the PMV', unique_zones)
    check_dynamic_clothing('the setpoints based on the PMV', zones_with_dynamic_clothing(building), unique_zones)
    # ... and the EMS objects of its own whose names the model cannot share with those of the setpoints
    check_own_ems_names(building, lambda model: apply_pmv_index_setpoints(
        **{**call, 'building': model, 'verbose': False}))
    # The Fanger model of the occupants, whose PMV the thermostats control and the EMS sensors read (it stops here,
    # before anything changes, if an object of the occupants has no field for it)
    _give_fanger_models(building, verbose)
    # The setpoint schedules that the EMS actuates, and the thermal comfort thermostats (Fanger, dual setpoint)
    _ensure_infrastructure(building, unique_zones, verbose)

    # --- 4. EMS OBJECTS ---
    # A. Sensors: the PMV ('Zone Thermal Comfort Fanger Model PMV') and the occupants ('People Occupant Count').
    _add_sensors(building, target_data, verbose)
    # ... and the design days, on which the zones have their setpoints whether they are occupied or not
    from accim.sim.ems.design_days import ModelWithOwnHvac, _design_day_sensor, close_windows_on_design_days

    model = ModelWithOwnHvac(building, pmv_mixed_mode._model_name(building), unique_zones, bool(mixed_mode), verbose)
    design_day = _design_day_sensor(model)
    # B. Global variables: the arguments, the setpoints, the index, the hour counters...
    _add_global_variables(building, pmv_index, ems_suffixes, verbose, list(instance_counts),
                          report_ppd_weighted_hours)
    # C. Actuators: the values of the setpoint schedules of each zone.
    _add_actuators(building, target_data, verbose)
    # D. Programs: the cooling season, the arguments of each zone, its setpoints, its index and its hours (and its
    # PPD-weighted hours).
    _add_programs(building, pmv_index, options, ems_suffixes, df_arguments, cooling_season_start, cooling_season_end,
                  verbose, instance_counts, report_ppd_weighted_hours, design_day)
    # The EMS objects of the index itself (the metabolic correction of the ePMV), whose programs run after those of
    # the zones
    index_programs = program_names(pmv_index, ems_suffixes, instance_counts, report_ppd_weighted_hours)
    if pmv_index.add_objects is not None:
        index_programs += pmv_index.add_objects(building, target_data, options, verbose)
    # E. Program calling managers: the programs run at the beginning of each timestep (BeginTimestepBeforePredictor).
    _add_program_calling_managers(building, verbose, index_programs)
    # F. Outputs: the EMS variables and the standard variables.
    _add_outputs(building, pmv_index, output_frequencies, other_pmv_related_outputs, ems_suffixes, unique_zones,
                 verbose, report_ppd_weighted_hours)
    # G. Mixed mode: the windows of the zones, which the EMS opens and closes after the programs above.
    if mixed_mode:
        with names_checked(building):
            pmv_mixed_mode.add_mixed_mode(building, **mixed_mode_arguments, output_frequencies=output_frequencies,
                                          verbose=verbose)
    if mixed_mode or not _windows_of_a_mixed_mode(building):
        # ... or, in full air-conditioning, those of the model, closed on the design days (after add_vrf_system or the
        # ACCIS, the program is there already); also in mixed mode those of the zones with thermostats that it does not
        # take, the ones without occupants, whose HVAC systems EnergyPlus sizes too
        close_windows_on_design_days(model)

    return building


# ==============================================================================
# ARGUMENTS
# ==============================================================================

def _warn_setpoints_across_neutral(df_arguments: pd.DataFrame) -> None:
    """Warn of the zones whose heating setpoint is above 0 with its tolerance, or whose cooling setpoint is below 0, in
    some season: the program apply_<index>_<zone> gives 0 (neutral) to the thermostat instead, since the inverse of the
    index converts each setpoint with the coefficient of its side of the scale, while the hour counters keep the
    setpoints given (finding RES-16 of the review of 2026-12-22)."""
    for side, sign, position in (('heating', 1, 'above'), ('cooling', -1, 'below')):
        tolerances = [f'{side}_setpoint_tolerance_{season}_season' for season in ('cooling', 'heating')]
        zones = [zone for zone, row in df_arguments.iterrows()
                 if any(round(sign * (row[f'pmv_{side}_setpoint'] + row[name]), 9) > 0 for name in tolerances)]
        if zones:
            warnings.warn(f'The {side} setpoint (pmv_{side}_setpoint) of the zones {zones} is {position} 0 with its '
                          f'tolerance in some season: the thermostat gets 0 (neutral) then, not that setpoint, while '
                          f'the hour counters use the setpoint given.', UserWarning, stacklevel=find_stack_level())


def _warn_setpoints_beyond_the_apmv(df_arguments: pd.DataFrame, options: Mapping[str, Any]) -> None:
    """Warn of the zones with a setpoint of the aPMV that no PMV has. With a coefficient λ above 0, the aPMV, PMV/(1 +
    λ·PMV), stays below 1/λ however warm the zone is (and above 1/λ with one below 0, however cold it is). From there
    on, the PMV setpoint that the thermostat gets, setpoint/(1 - λ·setpoint), is on the other side of the scale. A zone
    that was to have no control, with setpoints of 100 and -100 and the λ of 0.4 of the zones missing in a dictionary,
    got -2.56 for cooling: EnergyPlus 25.1 had it at 19 °C in June, in Seville (measured on 2027-01-01)."""
    by_sign = _by_pmv_sign(options)
    for side, sign in (('heating', -1), ('cooling', 1)):
        found: Dict[Any, Tuple[float, float]] = {}
        for season in ('cooling', 'heating'):
            coefficients = df_arguments[f'adaptive_coefficient_{side if by_sign else season}']
            tolerances = df_arguments[f'{side}_setpoint_tolerance_{season}_season']
            setpoints = df_arguments[f'pmv_{side}_setpoint'] + tolerances
            for zone, setpoint, coefficient in zip(df_arguments.index, setpoints, coefficients):
                # A setpoint of the other side of the scale is not converted (_warn_setpoints_across_neutral)
                if sign * setpoint > 0 and coefficient * setpoint >= 1:
                    found.setdefault(zone, (setpoint, coefficient))
        if found:
            zone, (setpoint, coefficient) = next(iter(found.items()))
            rest = 1 - coefficient * setpoint
            pmv = f'{setpoint / rest:.2f}' if rest else 'a division by zero, with which EnergyPlus stops,'
            warnings.warn(f'The {side} setpoint (pmv_{side}_setpoint) of the zones {list(found)} is an aPMV that no '
                          f'PMV has with their adaptive coefficients (lambda): the aPMV stays '
                          f'{"below" if sign > 0 else "above"} 1/lambda, {1 / coefficient:.3g} in {zone!r}. The PMV '
                          f'setpoint that their thermostats get, setpoint/(1 - lambda*setpoint), is on the other side '
                          f'of the scale ({pmv} in {zone!r}). For a zone without heating nor cooling, give setpoints '
                          f'of -100 and 100 with adaptive coefficients of 0.',
                          UserWarning, stacklevel=find_stack_level())


def arguments_table(target_keys: Sequence[str], ems_suffixes: Sequence[str],
                    arguments: Sequence[Tuple[str, Any, Any]]) -> pd.DataFrame:
    """
    The value of each argument of the setpoints in each zone: a table with a row for each zone (indexed by its key)
    and a column for each argument, and the column 'underscore_zonename' with the suffix of the zone in the EMS
    objects.

    :param target_keys: The keys of the zones (see :func:`accim.sim.apmv.get_available_target_names`).
    :param ems_suffixes: The suffixes of the zones in the EMS objects, in the same order.
    :param arguments: (name, value, default) of each argument: the value is one number for all the zones, or a dict
        {zone key: number} whose missing zones take the default. The keys that are not zones of the model are
        ignored, with a warning.
    :return: The table, as a pandas DataFrame.
    :raises ValueError: If a value is not a number (a text with a number, '0.5', is one, as in the arguments of
        :class:`accim.sim.accis.AddAccis`).
    """
    from accim.sim.arguments import as_numbers

    space_ppl_names = list(target_keys)

    def process_arg(arg_val, arg_name, default_val):
        """Normalise a number or a dict into a Series indexed by the keys of the zones."""
        data = {}
        if isinstance(arg_val, dict):
            dropped = [k for k in arg_val if k not in space_ppl_names]
            if dropped:
                warnings.warn(f"The following keys in '{arg_name}' were not found in the model and will be "
                              f"ignored: {dropped} (the names of its zones are {space_ppl_names})",
                              stacklevel=find_stack_level())
            for k in space_ppl_names:
                [data[k]] = (as_numbers({arg_name: arg_val[k]}, k) if k in arg_val
                             else as_numbers({f'default_{arg_name}': default_val})).values()
        else:
            [number] = as_numbers({arg_name: arg_val}).values()
            data = dict.fromkeys(space_ppl_names, number)
        return pd.Series(data, name=arg_name)

    df_arguments = pd.concat([process_arg(value, name, default) for name, value, default in arguments], axis=1)
    suffix_map = dict(zip(target_keys, ems_suffixes))
    df_arguments['underscore_zonename'] = df_arguments.index.map(suffix_map)
    return df_arguments


# ==============================================================================
# INFRASTRUCTURE HELPERS
# ==============================================================================

def _ensure_infrastructure(building: IDF, unique_zones: List[str], verbose: bool):
    """
    Ensures that the necessary standard EnergyPlus objects exist for the target zones.
    Specifically, it creates or verifies:

    1. Schedule:Compact objects for Heating and Cooling setpoints.
    2. ZoneControl:Thermostat objects configured for 'ThermalComfort' control.

    IMPORTANT: These objects must use the RAW Zone Name (e.g., "Zone 1") to correctly
    link with the Zone object in the IDF.

    :param building: The BESOS/eppy IDF object to be modified.
    :param unique_zones: A list of RAW zone names (strings) derived from the targets.
    :param verbose: If True, prints success messages for created objects. Warnings are always printed.
    """
    # 1. Create Schedules (Using RAW Zone Name)
    # These are the "dummy" schedules that EMS will overwrite (Actuate) at every timestep.
    # We create one for Heating (PMV_H_SP) and one for Cooling (PMV_C_SP).
    for i in PMV_SETPOINT_SCHEDULES:
        for zone in unique_zones:
            sch_name = f'{i}_{zone}'
            # Default value (will be overwritten by EMS)
            if give_schedule(building, sch_name, 'Through: 12/31', 'For: AllDays', 'Until: 24:00,1', any_values=True):
                if verbose:
                    print(f"Added Schedule: {sch_name}")
            else:
                # Warning is issued regardless of verbose
                warnings.warn(f"Schedule '{sch_name}' already exists. Skipping creation.",
                              stacklevel=find_stack_level())

    # 2. Ensure Thermostats
    # We need to ensure every target zone has a thermostat capable of Fanger PMV control.

    # The thermostats that control nothing are given again at the end, to the zones that need them then
    remove_idle_thermostats(building)

    # A thermal comfort thermostat of a ZoneList: one per zone, since each zone gets its own setpoints
    for name in split_comfort_thermostats(building, unique_zones):
        if verbose:
            print(f"Replaced the Thermal Comfort Thermostat {name} of a ZoneList with one per zone")

    # Map existing thermostats for quick lookup
    existing_thermostats = {}
    for t in building.idfobjects['ZoneControl:Thermostat']:
        existing_thermostats[t.Zone_or_ZoneList_Name.upper()] = t

    existing_tc_thermostats = {}
    for t in building.idfobjects['ZoneControl:Thermostat:ThermalComfort']:
        existing_tc_thermostats[t.Zone_or_ZoneList_Name.upper()] = t

    for zone in unique_zones:
        z_upper = zone.upper()

        # Case A: No thermostat exists at all.
        # Action: Create a new Thermal Comfort Thermostat.
        if z_upper not in existing_thermostats and z_upper not in existing_tc_thermostats:
            _create_tc_thermostat(building, zone, verbose)

        # Case B: A Standard Thermostat exists (e.g., DualSetpoint).
        # Action: Remove the old standard thermostat and replace it with a Thermal Comfort one.
        # We replace it because a zone cannot have two active thermostat objects.
        elif z_upper in existing_thermostats and z_upper not in existing_tc_thermostats:
            _remove_thermostat(building, existing_thermostats[z_upper], zone, verbose)
            _create_tc_thermostat(building, zone, verbose)

        # Case C: A Thermal Comfort Thermostat already exists.
        # Action: Ensure it points to a Fanger DualSetpoint object and update that object
        # to use our new EMS-controlled schedules.
        elif z_upper in existing_tc_thermostats:
            tc_t = existing_tc_thermostats[z_upper]
            # That of add_vrf_system(), or of a previous call, is there for these setpoints. Until 2027-01-01 each one
            # gave a warning, in the sequence that the guide gives
            replaced = _setpoints_of_the_model(building, tc_t, zone)
            if replaced:
                # Warning is issued regardless of verbose
                warnings.warn(f"The zone '{zone}' has a thermal comfort thermostat already, whose setpoints {replaced} "
                              f"are replaced with these.", stacklevel=find_stack_level())
            elif verbose:
                print(f"The thermal comfort thermostat of the zone {zone} gets these setpoints")

            # Ensure the control type schedule exists and is linked correctly.
            sch_name = _ensure_tc_control_schedule(building, zone, verbose)
            tc_t.Thermal_Comfort_Control_Type_Schedule_Name = sch_name

            # Ensure the control type is Fanger DualSetpoint, the only one that the control type schedule asks for, and
            # the only control: with a second one of that type, which one EnergyPlus follows is not said. Their fields
            # go, since EnergyPlus stops with empty ones ("Thermal Comfort Control 2 Object Type cannot be empty")
            if tc_t.Thermal_Comfort_Control_1_Object_Type != FANGER_DUAL_SETPOINT:
                tc_t.Thermal_Comfort_Control_1_Object_Type = FANGER_DUAL_SETPOINT
            del tc_t.obj[tc_t.fieldnames.index('Thermal_Comfort_Control_2_Object_Type'):]

            # Reuse the currently referenced Fanger object when present (and no other zone uses it).
            # Some input files use names like "<Zone> Dual Comfort Setpoint",
            # and updating a different object would leave active control unchanged.
            fanger_name = _own_fanger_setpoint(building, tc_t, zone)
            tc_t.Thermal_Comfort_Control_1_Name = fanger_name

            # Update the referenced Fanger object
            _update_fanger_object(building, fanger_name, zone, verbose)

    # EnergyPlus 22.2 to 26.2 miscalculates the average of the zones with several groups of occupants
    from accim.sim.hvac.comfort_averages import follow_one_group

    follow_one_group(building)

    # The zones whose thermostat has gone, if others keep an operative temperature control: EnergyPlus 25.1 stops at
    # random without one
    for zone in give_idle_thermostats(building):
        if verbose:
            print(f"Added a thermostat that controls nothing to the zone {zone}")


def _setpoints_of_the_model(building: IDF, thermostat: Any, zone: str) -> List[str]:
    """The setpoints of a thermal comfort thermostat that are of the model, not of accim: the names of the schedules (or
    of the control, if it is not a Fanger dual setpoint)."""
    from accim.sim.hvac.vrf import _FANGER_SETPOINTS

    name = str(getattr(thermostat, 'Thermal_Comfort_Control_1_Name', '') or '').strip()
    fanger = None
    if str(thermostat.Thermal_Comfort_Control_1_Object_Type).strip().upper() == FANGER_DUAL_SETPOINT.upper():
        fanger = building.getobject(FANGER_DUAL_SETPOINT, name)
    if fanger is None:
        return [name] if name else []
    of_accim = {schedule.upper() for schedule in (*_FANGER_SETPOINTS,
                                                  *(f'{prefix}_{zone}' for prefix in PMV_SETPOINT_SCHEDULES))}
    schedules = [str(schedule).strip() for schedule in (fanger.Fanger_Thermal_Comfort_Heating_Schedule_Name,
                                                        fanger.Fanger_Thermal_Comfort_Cooling_Schedule_Name)]
    return [schedule for schedule in schedules if schedule and schedule.upper() not in of_accim]


def _own_fanger_setpoint(building: IDF, thermostat: Any, zone: str) -> str:
    """The name of the Fanger dual setpoint object of a thermal comfort thermostat: that of its first control, unless
    another thermostat names it too. Two zones that shared one got the same setpoint schedules, those of the last
    zone, and its occupancy (until 2026-12-26): the zone gets its own then, ``Fanger Setpoint <zone>`` (or another
    name that no other thermostat uses)."""
    fields = [f'Thermal_Comfort_Control_{number}_Name' for number in range(1, 5)]
    used = {str(getattr(other, field_name, '') or '').strip().upper()
            for other in _objects(building, COMFORT_THERMOSTAT) if other.obj is not thermostat.obj
            for field_name in fields}
    current = str(getattr(thermostat, 'Thermal_Comfort_Control_1_Name', '') or '').strip()
    if current and current.upper() not in used:
        return current
    base = f'Fanger Setpoint {zone}'
    name, number = base, 1
    while name.upper() in used:
        number += 1
        name = f'{base} {number}'
    return name


def _remove_thermostat(building: IDF, thermostat: Any, zone: str, verbose: bool) -> None:
    """Remove a ZoneControl:Thermostat object, and the controls that modify it, by its name (its operative temperature
    control, as in the models of AddAccis with setpoint_type='temperature' and in many models with their own HVAC
    systems): EnergyPlus stops with one whose thermostat the model has not (until 2026-12-24 they stayed, and until
    2026-12-26 those that name the thermostat of a zone of a ZoneList, ``<zone> <thermostat>``)."""
    names = thermostat_names(building, [thermostat])
    building.removeidfobject(thermostat)
    if verbose:
        print(f"Removed existing Standard Thermostat for zone: {zone}")
    for object_type, _ in remove_controls(building, names):
        if verbose:
            print(f"Removed the {object_type} of that thermostat for zone: {zone}")


def _create_tc_thermostat(building: IDF, zone: str, verbose: bool):
    """
    Creates a new ZoneControl:Thermostat:ThermalComfort object and its dependencies.

    :param building: The BESOS/eppy IDF object.
    :param zone: The RAW zone name.
    :param verbose: If True, prints success messages.
    """
    # 1. Create the Control Type Schedule (Type 4 = Thermal Comfort)
    sch_name = _ensure_tc_control_schedule(building, zone, verbose)

    # 2. Create the Thermostat Object linking the zone to the Fanger object
    building.newidfobject(
        'ZoneControl:Thermostat:ThermalComfort',
        Name=f'Thermostat Setpoint Dual Setpoint {zone}',
        Zone_or_ZoneList_Name=zone,
        Thermal_Comfort_Control_Type_Schedule_Name=sch_name,
        Thermal_Comfort_Control_1_Object_Type='ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint',
        Thermal_Comfort_Control_1_Name=f'Fanger Setpoint {zone}'
    )
    if verbose:
        print(f"Added Thermal Comfort Thermostat for zone: {zone}")

    # 3. Create the Fanger Setpoint object
    _update_fanger_object(building, f'Fanger Setpoint {zone}', zone, verbose)


def _ensure_tc_control_schedule(building: IDF, zone: str, verbose: bool) -> str:
    """Ensure thermal comfort control schedule exists for a zone and return its name."""
    sch_name = f'Thermal Comfort Control Type Schedule Name {zone}'
    # 4 maps to 'Thermal Comfort' control type in E+
    if give_schedule(building, sch_name, 'Through: 12/31', 'For: AllDays', 'Until: 24:00,4') and verbose:
        print(f"Added Control Type Schedule: {sch_name}")
    return sch_name


def _update_fanger_object(building: IDF, obj_name: str, zone: str, verbose: bool):
    """
    Creates or updates the 'ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint' object.
    This object links the thermostat logic to the specific Heating/Cooling schedules.

    :param building: The BESOS/eppy IDF object.
    :param obj_name: Name of the Fanger object.
    :param zone: The RAW zone name used to find the correct schedules.
    :param verbose: If True, prints success messages.
    """
    # Create the object if it is not in the model
    fanger_obj = building.getobject('ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint', obj_name)
    if fanger_obj is None:
        fanger_obj = building.newidfobject(
            'ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint',
            Name=obj_name
        )
        if verbose:
            print(f"Added Fanger DualSetpoint Object: {obj_name}")

    # Link the object to the EMS-controlled schedules we created in _ensure_infrastructure
    fanger_obj.Fanger_Thermal_Comfort_Heating_Schedule_Name = f'PMV_H_SP_{zone}'
    fanger_obj.Fanger_Thermal_Comfort_Cooling_Schedule_Name = f'PMV_C_SP_{zone}'


# ==============================================================================
# EMS GENERATORS
# ==============================================================================

def _add_sensors(building: IDF, target_data: List[Dict], verbose: bool):
    """
    Adds EnergyManagementSystem:Sensor objects to the IDF.
    Sensors allow the EMS to read data from EnergyPlus Output:Variables during the simulation.

    We need two sensors per target (that of the design days is one for the model, see
    :func:`accim.sim.ems.design_days._design_day_sensor`):

    1. PMV: To read the current 'Zone Thermal Comfort Fanger Model PMV'.
    2. Occupant Count: To determine if the space is occupied ('People Occupant Count').

    In a zone with several occupant instances, the Occupant Count sensor reads the
    'Zone People Occupant Count' of the zone, and each instance gets a PMV sensor and an
    Occupant Count sensor, numbered after the target suffix (e.g., "PMV_Zone1_2"), from which a
    program calculates the PMV of the zone (see _add_programs).

    :param building: The BESOS/eppy IDF object.
    :param target_data: List of target dictionaries resolved earlier.
    :param verbose: If True, prints success messages. Warnings are always printed.
    """
    def add_sensor(name, key, variable):
        if building.getobject('EnergyManagementSystem:Sensor', name) is None:
            building.newidfobject(
                'EnergyManagementSystem:Sensor',
                Name=name,
                OutputVariable_or_OutputMeter_Index_Key_Name=key,
                OutputVariable_or_OutputMeter_Name=variable
            )
            if verbose:
                print(f"Added Sensor: {name}")
        else:
            warnings.warn(f"Sensor '{name}' already exists. Skipping.", stacklevel=find_stack_level())

    for target in target_data:
        suffix = target['ems_suffix']
        instance_keys = target['instance_keys']

        # 1. PMV Sensor (in zones with several instances, one per instance, with its occupant count)
        if len(instance_keys) == 1:
            add_sensor(f'PMV_{suffix}', target['sensor_key'], 'Zone Thermal Comfort Fanger Model PMV')
        else:
            for n, key in enumerate(instance_keys, start=1):
                add_sensor(f'PMV_{suffix}_{n}', key, 'Zone Thermal Comfort Fanger Model PMV')
                add_sensor(f'People_Occupant_Count_{suffix}_{n}', key, 'People Occupant Count')

        # 2. Occupant Count Sensor
        add_sensor(f'People_Occupant_Count_{suffix}', target['occupancy_key'], target['occupancy_variable'])


def _add_actuators(building: IDF, target_data: List[Dict], verbose: bool):
    """
    Adds EnergyManagementSystem:Actuator objects.

    The Actuator is the bridge between the EMS logic (which might run per Space/People)
    and the physical HVAC control (which runs per Zone Schedule). It allows the EMS
    to overwrite the value of the schedules created in the infrastructure step (Schedule:Compact objects), or of those
    that the model already had with those names, with the type that they have.

    :param building: The BESOS/eppy IDF object.
    :param target_data: List of target dictionaries resolved earlier.
    :param verbose: If True, prints success messages. Warnings are always printed.
    """
    for target in target_data:
        suffix = target['ems_suffix']  # Sanitized name (e.g., "Space1_People1")
        zone = target['zone_name']  # Raw name (e.g., "Zone 1")

        for i in ['H', 'C']:
            # Actuator Name: Must be unique and sanitized for EMS.
            # We use the suffix derived from the specific target (Space/People).
            act_name = f'PMV_{i}_SP_act_{suffix}'

            # Target Object: The Schedule we want to overwrite.
            # This schedule is named using the RAW Zone Name.
            sch_name = f'PMV_{i}_SP_{zone}'

            if building.getobject('EnergyManagementSystem:Actuator', act_name) is None:
                building.newidfobject(
                    'EnergyManagementSystem:Actuator',
                    Name=act_name,
                    # We actuate the 'Schedule Value' of the schedule, with its type
                    Actuated_Component_Unique_Name=sch_name,
                    Actuated_Component_Type=find_schedule(building, sch_name)[0] or 'Schedule:Compact',
                    Actuated_Component_Control_Type='Schedule Value',
                )
                if verbose:
                    print(f"Added Actuator: {act_name}")
            else:
                warnings.warn(f"Actuator '{act_name}' already exists. Skipping creation.",
                              stacklevel=find_stack_level())


def _add_global_variables(building: IDF, pmv_index: PmvIndex, suffixes: List[str], verbose: bool,
                          averaged_suffixes: Optional[List[str]] = None, ppd_weighted_hours: bool = False):
    """
    Adds EnergyManagementSystem:GlobalVariable objects.
    These variables store intermediate calculation results (like the index of each zone)
    and parameters (like tolerance or adaptive coefficients) that change dynamically.

    :param building: The BESOS/eppy IDF object.
    :param pmv_index: The index of the setpoints.
    :param suffixes: List of sanitized suffixes for unique naming per target.
    :param verbose: If True, prints success messages. Warnings are always printed.
    :param averaged_suffixes: Suffixes of the targets of zones with several occupant instances,
        whose PMV is a global variable calculated from the PMV of the instances.
    :param ppd_weighted_hours: True to add the counters of Method C (``PpdWeightedHours_<zone>``).
    """
    # The prefixes of the variables of each zone (the names of the EMS variables of the aPMV keep those of accim 0.x).
    # The index of the zone is a global variable unless it is the PMV, which is the sensor PMV_<zone>.
    name = pmv_index.name
    prefixes = [
        'tolerance_cooling_sp', 'tolerance_cooling_sp_cooling_season', 'tolerance_cooling_sp_heating_season',
        'tolerance_heating_sp', 'tolerance_heating_sp_cooling_season', 'tolerance_heating_sp_heating_season',
        *pmv_index.global_variables,
        'pmv_heating_sp', 'pmv_cooling_sp', *([name] if pmv_index.monitor is not None else []),
        'comfhour', 'discomfhour', 'discomfhour_heat', 'discomfhour_cold', 'occupied_hour',
        f'{name}_H_SP', f'{name}_C_SP', f'{name}_H_SP_noTol', f'{name}_C_SP_noTol'
    ]

    # Every name of every object, whatever its case: EnergyPlus stops with a variable declared twice, and the ACCIS
    # declares several in each object. A model of AddAccis with setpoint_type='pmv' has those of the cooling season
    # already (before 2026-12-24 only the first name of each object was looked at, and they were declared again)
    existing = {str(declared).strip().upper()
                for gv in building.idfobjects['EnergyManagementSystem:GlobalVariable']
                for declared in gv.fieldvalues[1:] if str(declared).strip()}

    # 1. Global Season Variables (Shared across the whole building)
    for gv in ['CoolingSeason', 'CoolSeasonEnd', 'CoolSeasonStart']:
        if gv.upper() not in existing:
            building.newidfobject('EnergyManagementSystem:GlobalVariable', Erl_Variable_1_Name=gv)
            existing.add(gv.upper())
            if verbose:
                print(f"Added Global Variable: {gv}")
        else:
            warnings.warn(f"Global Variable '{gv}' already exists. Skipping.", stacklevel=find_stack_level())

    # 2. Per-Target Variables (Specific to each Zone/Space), and the PMV of the zones with several instances
    per_target = [f'{prefix}_{suffix}' for prefix in prefixes for suffix in suffixes]
    per_target += [f'PMV_{suffix}' for suffix in (averaged_suffixes or [])]
    if ppd_weighted_hours:
        per_target += [f'{variable}_{suffix}' for variable, _, _ in PPD_WEIGHTED_HOURS_OUTPUTS.values()
                       for suffix in suffixes]
    for gv in per_target:
        if gv.upper() not in existing:
            building.newidfobject('EnergyManagementSystem:GlobalVariable', Erl_Variable_1_Name=gv)
            existing.add(gv.upper())
            if verbose:
                print(f"Added Global Variable: {gv}")
        else:
            warnings.warn(f"Global Variable '{gv}' already exists. Skipping.", stacklevel=find_stack_level())


def _add_programs(building: IDF, pmv_index: PmvIndex, options: Mapping[str, Any], suffixes: List[str],
                  df_arguments: pd.DataFrame, cool_start: int, cool_end: int, verbose: bool,
                  instance_counts: Optional[Dict[str, int]] = None, ppd_weighted_hours: bool = False,
                  design_day: str = 'DesignDay'):
    """
    Adds EnergyManagementSystem:Program objects.
    This contains the actual Erl (EnergyPlus Runtime Language) code that executes the control logic.

    :param building: The BESOS/eppy IDF object.
    :param pmv_index: The index of the setpoints, which gives the lines that depend on it.
    :param options: The options of the index.
    :param suffixes: List of sanitized suffixes.
    :param df_arguments: DataFrame containing user inputs (coeffs, setpoints) mapped to targets.
    :param cool_start: Integer representing the start day of cooling season.
    :param cool_end: Integer representing the end day of cooling season.
    :param verbose: If True, prints success messages. Warnings are always printed.
    :param instance_counts: Number of occupant instances of the targets of zones with several
        ({suffix: number}). The PMV of these zones is the average of the PMV of their instances,
        weighted by their occupants (the simple average while the zone is unoccupied), as the
        PeopleAverage method of the Fanger thermostats.
    :param ppd_weighted_hours: True to add the programs of Method C (:func:`ppd_weighted_hours_lines`), after the
        hour counters of each zone.
    :param design_day: The EMS sensor of the schedule of the design days (1 on them).
    """
    instance_counts = instance_counts or {}
    name = pmv_index.name

    def add(program_name: str, lines: Sequence[str]) -> None:
        if building.getobject('EnergyManagementSystem:Program', program_name) is not None:
            warnings.warn(f"Program '{program_name}' already exists. Skipping.", stacklevel=find_stack_level())
            return
        add_program(building, program_name, lines)
        if verbose:
            print(f"Added Program: {program_name}")

    # --- PROGRAM 1: Initialize Season Dates ---
    add('set_cooling_season_input_data', [f'set CoolSeasonStart = {cool_start}', f'set CoolSeasonEnd = {cool_end}'])

    # --- PROGRAM 2: Determine Current Season (also when it goes on into the next year, e.g., Dec to Feb) ---
    # With the same first and last day there is no cooling season, as in the ACCIS, but those lines set nothing then:
    # EnergyPlus stopped until 2026-12-31 ("Variable = 'COOLINGSEASON' used in expression has not been initialized!")
    add('set_cooling_season', [*(['set CoolingSeason = 0'] if cool_start == cool_end else []), *COOLING_SEASON_LINES])

    # --- PER-TARGET PROGRAMS ---
    for suffix in suffixes:
        # Retrieve parameters for this specific target from the DataFrame
        try:
            row_idx = df_arguments[df_arguments['underscore_zonename'] == suffix].index[0]
        except IndexError:
            continue  # Skip if data not found
        row = df_arguments.loc[row_idx]

        # --- PROGRAM 3: Initialize Zone Parameters (the EMS variables keep the names of the arguments in accim 0.x) ---
        add(f'set_zone_input_data_{suffix}', [
            *[f'set {p.variable}_{suffix} = {row[p.argument]}' for p in pmv_index.parameters],
            f'set pmv_cooling_sp_{suffix} = {row["pmv_cooling_setpoint"]}',
            f'set pmv_heating_sp_{suffix} = {row["pmv_heating_setpoint"]}',
            *[f'set {variable}_{suffix} = {row[argument]}' for argument, variable, _ in _TOLERANCES],
        ])

        # --- PROGRAM 4: Apply the setpoints of the index (The Core Logic) ---
        act_h = f'PMV_H_SP_act_{suffix}'  # Actuator for Heating Schedule
        act_c = f'PMV_C_SP_act_{suffix}'  # Actuator for Cooling Schedule
        sp_h = f'{name}_H_SP_{suffix}'
        sp_c = f'{name}_C_SP_{suffix}'
        cooling_coefficient, heating_coefficient = [], []
        if pmv_index.coefficient is not None and pmv_index.seasonal_coefficient(options):
            cooling_coefficient = [f'set {pmv_index.coefficient}_{suffix} = '
                                   f'{pmv_index.cooling_season_coefficient.format(s=suffix)}']
            heating_coefficient = [f'set {pmv_index.coefficient}_{suffix} = '
                                   f'{pmv_index.heating_season_coefficient.format(s=suffix)}']
        add(f'apply_{name}_{suffix}', [
            # 1. Select coefficients based on season
            'if CoolingSeason == 1',
            *cooling_coefficient,
            f'set tolerance_cooling_sp_{suffix} = tolerance_cooling_sp_cooling_season_{suffix}',
            f'set tolerance_heating_sp_{suffix} = tolerance_heating_sp_cooling_season_{suffix}',
            'elseif CoolingSeason == 0',
            *heating_coefficient,
            f'set tolerance_cooling_sp_{suffix} = tolerance_cooling_sp_heating_season_{suffix}',
            f'set tolerance_heating_sp_{suffix} = tolerance_heating_sp_heating_season_{suffix}',
            'endif',
            # 2. The setpoints: pmv_heating_sp and pmv_cooling_sp are on the scale of the index
            f'set {name}_H_SP_noTol_{suffix} = pmv_heating_sp_{suffix}',
            f'set {name}_C_SP_noTol_{suffix} = pmv_cooling_sp_{suffix}',
            # 3. Apply Tolerance
            f'set {sp_h} = {name}_H_SP_noTol_{suffix}+tolerance_heating_sp_{suffix}',
            f'set {sp_c} = {name}_C_SP_noTol_{suffix}+tolerance_cooling_sp_{suffix}',
            # 4. Actuate Schedules (only if occupied, or on the design days, on which EnergyPlus sizes the HVAC
            # systems: many models have no occupants on their winter design day). The Fanger thermostat controls the
            # PMV, so each setpoint is converted with the inverse of the index: the PMV whose index is the setpoint. The
            # inverse is only valid on the side of the scale of the setpoint (the coefficients of the aPMV are those of
            # the cool or warm sensations), so a heating setpoint of 0 or more, or a cooling one of 0 or less, is 0
            # (neutral): _warn_setpoints_across_neutral warns of it.
            f'if (People_Occupant_Count_{suffix} > 0) || ({design_day} == 1)',
            # Heating Logic
            f'if {sp_h} < 0',
            f'set {act_h} = {pmv_index.inverse("H", sp_h, suffix, options)}',
            'else',
            f'set {act_h} = 0',
            'endif',
            # Cooling Logic
            f'if {sp_c} > 0',
            f'set {act_c} = {pmv_index.inverse("C", sp_c, suffix, options)}',
            'else',
            f'set {act_c} = 0',
            'endif',
            # 5. Unoccupied Logic
            'else',
            f'set {act_h} = -100',
            f'set {act_c} = 100',
            'endif',
        ])

        # --- PROGRAM 5a: PMV of a zone with several occupant instances ---
        if suffix in instance_counts:
            n_instances = instance_counts[suffix]
            lines = [f'set PMV_wsum_{suffix} = 0', f'set Occ_sum_{suffix} = 0', f'set PMV_sum_{suffix} = 0']
            for n in range(1, n_instances + 1):
                lines += [
                    f'set PMV_wsum_{suffix} = PMV_wsum_{suffix} + PMV_{suffix}_{n}*People_Occupant_Count_{suffix}_{n}',
                    f'set Occ_sum_{suffix} = Occ_sum_{suffix} + People_Occupant_Count_{suffix}_{n}',
                    f'set PMV_sum_{suffix} = PMV_sum_{suffix} + PMV_{suffix}_{n}',
                ]
            lines += [
                f'if Occ_sum_{suffix} > 0',
                f'set PMV_{suffix} = PMV_wsum_{suffix}/Occ_sum_{suffix}',
                'else',
                f'set PMV_{suffix} = PMV_sum_{suffix}/{n_instances}',
                'endif',
            ]
            add(f'average_PMV_{suffix}', lines)

        # --- PROGRAM 5: Monitor the index (the PMV needs none) ---
        if pmv_index.monitor is not None:
            add(f'monitor_{name}_{suffix}', pmv_index.monitor(suffix, options))

        # --- PROGRAM 6: Count Comfort Hours ---
        add(f'count_{name}_comfort_hours_{suffix}', [
            f'if {name}_{suffix} < {name}_H_SP_noTol_{suffix}',
            f'set comfhour_{suffix} = 0',
            f'set discomfhour_cold_{suffix} = 1*ZoneTimeStep',
            f'set discomfhour_heat_{suffix} = 0',
            f'elseif {name}_{suffix} > {name}_C_SP_noTol_{suffix}',
            f'set comfhour_{suffix} = 0',
            f'set discomfhour_cold_{suffix} = 0',
            f'set discomfhour_heat_{suffix} = 1*ZoneTimeStep',
            'else',
            f'set comfhour_{suffix} = 1*ZoneTimeStep',
            f'set discomfhour_cold_{suffix} = 0',
            f'set discomfhour_heat_{suffix} = 0',
            'endif',
            f'if People_Occupant_Count_{suffix} > 0',
            f'set occupied_hour_{suffix} = 1*ZoneTimeStep',
            'else',
            f'set occupied_hour_{suffix} = 0',
            'endif',
            f'set discomfhour_{suffix} = discomfhour_cold_{suffix} + discomfhour_heat_{suffix}',
        ])

        # --- PROGRAM 7: The PPD-weighted hours (Method C of CEN/TR 16798-2) ---
        if ppd_weighted_hours:
            add(f'{PPD_WEIGHTED_HOURS_PROGRAM}{suffix}', ppd_weighted_hours_lines(pmv_index, suffix, options))


def program_names(pmv_index: PmvIndex, suffixes: Sequence[str],
                  instance_counts: Optional[Mapping[str, int]] = None, ppd_weighted_hours: bool = False) -> List[str]:
    """The names of the EMS programs of the setpoints of an index (those of :func:`apply_pmv_index_setpoints`, without
    those of :attr:`PmvIndex.add_objects`).

    :param pmv_index: The index (see :func:`get_pmv_index`).
    :param suffixes: The suffixes of the zones in the EMS objects.
    :param instance_counts: The number of occupant instances of the zones with several, by suffix.
    :param ppd_weighted_hours: True with the programs of Method C (``report_ppd_weighted_hours``).
    """
    name = pmv_index.name
    names = ['set_cooling_season_input_data', 'set_cooling_season']
    for suffix in suffixes:
        names += [f'set_zone_input_data_{suffix}', f'apply_{name}_{suffix}']
        if suffix in (instance_counts or {}):
            names.append(f'average_PMV_{suffix}')
        if pmv_index.monitor is not None:
            names.append(f'monitor_{name}_{suffix}')
        names.append(f'count_{name}_comfort_hours_{suffix}')
        if ppd_weighted_hours:
            names.append(f'{PPD_WEIGHTED_HOURS_PROGRAM}{suffix}')
    return names


def _add_program_calling_managers(building: IDF, verbose: bool, index_programs: Sequence[str]):
    """
    Adds EnergyManagementSystem:ProgramCallingManager objects.
    These objects tell EnergyPlus WHEN to execute the programs defined above.

    :param building: The BESOS/eppy IDF object.
    :param verbose: If True, prints success messages. Warnings are always printed.
    :param index_programs: The names of the programs of the setpoints: only these get a calling manager, in the
        order of the programs of the IDF (before, every program of the model without a calling manager of its name,
        the user's ones included, got one).
    """
    index_programs = set(index_programs)
    programlist = [p.Name for p in building.idfobjects['EnergyManagementSystem:Program'] if p.Name in index_programs]
    pcmlist = [pcm.Name for pcm in building.idfobjects['EnergyManagementSystem:ProgramCallingManager']]

    for prog in programlist:
        if prog not in pcmlist:
            building.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=prog,
                                  EnergyPlus_Model_Calling_Point="BeginTimestepBeforePredictor", Program_Name_1=prog)
            if verbose:
                print(f"Added ProgramCallingManager for: {prog}")
        else:
            warnings.warn(f"ProgramCallingManager for '{prog}' already exists. Skipping.",
                          stacklevel=find_stack_level())


def _add_outputs(building: IDF, pmv_index: PmvIndex, output_frequencies: Sequence[str],
                 other_pmv_related_outputs: bool, suffixes: List[str], unique_zones: List[str], verbose: bool,
                 ppd_weighted_hours: bool = False):
    """
    Adds Output:Variable objects to report EMS calculations and standard results.

    :param building: The BESOS/eppy IDF object.
    :param pmv_index: The index of the setpoints.
    :param output_frequencies: List of frequencies (e.g., ['hourly']).
    :param other_pmv_related_outputs: Boolean to add extra comfort outputs.
    :param suffixes: List of sanitized suffixes for EMS variables.
    :param unique_zones: List of RAW zone names for Schedule outputs.
    :param verbose: If True, prints success messages. Warnings are always printed.
    :param ppd_weighted_hours: True with the output of Method C (``PPD Weighted Hours_<zone>``).
    """
    # 1. Define EMS Output Variables (Mapping internal vars to output names)
    for key, val in zone_outputs(pmv_index, ppd_weighted_hours).items():
        for suffix in suffixes:
            out_name = f'{key}_{suffix}'
            if building.getobject('EnergyManagementSystem:OutputVariable', out_name) is None:
                building.newidfobject('EnergyManagementSystem:OutputVariable', Name=out_name,
                                      EMS_Variable_Name=f'{val[0]}_{suffix}', Type_of_Data_in_Variable=val[2],
                                      Update_Frequency='ZoneTimestep', Units=val[1])
                if verbose:
                    print(f"Added EMS Output Variable: {out_name}")
            else:
                warnings.warn(_skipped_output_message(building, out_name, f'{val[0]}_{suffix}'),
                              stacklevel=find_stack_level())

    def _norm(value: Any) -> str:
        return '' if value is None else str(value).strip().upper()

    def _var_key(key_value: Any, variable_name: Any, frequency: Any) -> Tuple[str, str, str]:
        return (_norm(key_value), _norm(variable_name), _norm(frequency))

    # 2. Add Standard Output:Variables for reporting
    for freq in output_frequencies:
        freq_cap = str(freq).capitalize()
        existing_output_keys = {
            _var_key(getattr(o, 'Key_Value', ''), getattr(o, 'Variable_Name', ''), getattr(o, 'Reporting_Frequency', ''))
            for o in building.idfobjects['Output:Variable']
        }

        # Add all EMS variables created above
        for outvar in [v.Name for v in building.idfobjects['EnergyManagementSystem:OutputVariable']]:
            if freq_cap != 'Timestep' and only_at_timestep(outvar):
                continue
            key = _var_key('*', outvar, freq_cap)
            if key not in existing_output_keys and not outvar.startswith("WIP"):
                building.newidfobject('Output:Variable', Key_Value='*', Variable_Name=outvar,
                                      Reporting_Frequency=freq_cap)
                existing_output_keys.add(key)
                if verbose:
                    print(f"Added Output:Variable for {outvar} ({freq})")
            elif key in existing_output_keys:
                warnings.warn(f"Output:Variable already exists for '{outvar}' ({freq_cap}). Skipping.",
                              stacklevel=find_stack_level())

        # Add Schedule Values (using RAW zone names)
        for i in PMV_SETPOINT_SCHEDULES:
            for zone in unique_zones:
                sch_name = f'{i}_{zone}'
                key = _var_key(sch_name, 'Schedule Value', freq_cap)
                if key not in existing_output_keys:
                    building.newidfobject('Output:Variable', Key_Value=sch_name, Variable_Name='Schedule Value',
                                          Reporting_Frequency=freq_cap)
                    existing_output_keys.add(key)
                    if verbose:
                        print(f"Added Output:Variable for Schedule {sch_name} ({freq})")
                else:
                    warnings.warn(f"Output:Variable already exists for Schedule '{sch_name}' ({freq_cap}). Skipping.",
                                  stacklevel=find_stack_level())

        # Add additional comfort outputs if requested
        if other_pmv_related_outputs:
            additional = ['Zone Operative Temperature', 'Zone Thermal Comfort Fanger Model PMV',
                          'Zone Thermal Comfort Fanger Model PPD', 'Zone Mean Air Temperature']
            for item in additional:
                key = _var_key('*', item, freq_cap)
                if key not in existing_output_keys:
                    building.newidfobject('Output:Variable', Key_Value='*', Variable_Name=item,
                                          Reporting_Frequency=freq_cap)
                    existing_output_keys.add(key)
                    if verbose:
                        print(f"Added Output:Variable for {item} ({freq})")
                else:
                    warnings.warn(f"Output:Variable already exists for '{item}' ({freq_cap}). Skipping.",
                                  stacklevel=find_stack_level())

    # 3. Add Output:Meter objects
    meter_objects = [
        'EnergyTransfer:HVAC',
        'Heating:EnergyTransfer',
        'Cooling:EnergyTransfer',
        'Heating:Electricity',
        'Cooling:Electricity',
        'Electricity:HVAC',
        'DistrictHeating:Facility',
        'DistrictCooling:Facility'
    ]

    for freq in output_frequencies:
        # Get existing meters for this frequency to avoid duplicates
        # Note: Key_Name is the field for the meter name
        current_meters = [
            m.Key_Name for m in building.idfobjects['Output:Meter']
            if m.Reporting_Frequency.upper() == freq.upper()
        ]

        for meter in meter_objects:
            if meter not in current_meters:
                building.newidfobject(
                    'Output:Meter',
                    Key_Name=meter,
                    Reporting_Frequency=freq.capitalize()
                )
                if verbose:
                    print(f"Added Output:Meter for {meter} ({freq})")
            else:
                warnings.warn(f"Output:Meter '{meter}' ({freq}) already exists. Skipping.",
                              stacklevel=find_stack_level())

    # 4. Ensure OutputControl:Files is present (EnergyPlus 9.1 to 9.3 have no such object, and always write the ESO and
    # MTR files)
    controls = building.idfobjects.get('OUTPUTCONTROL:FILES')
    if controls is None:
        if verbose:
            print("OutputControl:Files object not added: this version of EnergyPlus does not have it")
    elif not controls:
        building.newidfobject('OutputControl:Files', Output_CSV='Yes', Output_MTR='Yes', Output_ESO='Yes')
        if verbose:
            print("Added OutputControl:Files object")
    else:
        # Update existing object
        obj = controls[0]
        obj.Output_CSV = 'Yes'
        obj.Output_MTR = 'Yes'
        obj.Output_ESO = 'Yes'
        if verbose:
            print("Updated existing OutputControl:Files object")
