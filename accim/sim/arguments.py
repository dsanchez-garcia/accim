# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Arguments of the functions that add the ACCIS: valid values, checks and old names."""

import math
import numbers
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from accim.constants import SUPPORTED_ENERGYPLUS_VERSIONS

__all__ = [
    'CustomRegime',
    'DEPRECATED_ARGUMENT_NAMES',
    'LEGACY_ARGUMENT_NAMES',
    'MAX_SETPOINT_ACCURACY',
    'METRIC_CONDITIONS',
    'MIXED_MODE_SCRIPT_TYPES',
    'NUMBER_ARGUMENTS',
    'OPENING_FACTOR_ARGUMENTS',
    'OUTPUT_FREQUENCIES',
    'OUTPUT_TYPES',
    'REGIME_CONDITIONS',
    'SCRIPT_TYPES',
    'SUPPLY_AIR_TEMP_INPUT_METHODS',
    'SETPOINT_TYPES',
    'as_numbers',
    'check_choice',
    'check_choices',
    'check_custom_limits',
    'check_custom_regimes',
    'check_opening_factor',
    'check_outdoor_limits',
    'check_regime_limits',
    'check_setpoint_accuracy',
    'crossed_custom_limits',
    'has_regime_always',
    'is_mixed_mode',
    'normalise_energyplus_version',
    'normalise_setpoint_type',
    'to_bool',
    'to_day_of_year',
]

#: 'vrf_ac' and 'vrf_mm' add a VRF system to each occupied zone, with full air-conditioning or mixed mode;
#: 'ex_ac' and 'ex_mm' use the existing HVAC systems of the model.
SCRIPT_TYPES = ('vrf_ac', 'vrf_mm', 'ex_mm', 'ex_ac')
MIXED_MODE_SCRIPT_TYPES = ('vrf_mm', 'ex_mm')
#: Supply air temperature input methods of the Sizing:Zone objects of the VRF systems, and their IDF values.
SUPPLY_AIR_TEMP_INPUT_METHODS = {
    'supply air temperature': 'SupplyAirTemperature',
    'temperature difference': 'TemperatureDifference',
}
OUTPUT_TYPES = ('standard', 'simplified', 'detailed', 'custom')
OUTPUT_FREQUENCIES = ('timestep', 'hourly', 'daily', 'monthly', 'runperiod')
#: The values of ``setpoint_type``: 'temperature' (or 'temp') for adaptive setpoint temperatures, 'pmv' for setpoints
#: based on the PMV of Fanger.
SETPOINT_TYPES = ('temperature', 'temp', 'pmv')
#: The arguments of the opening factor of the windows with ventilation controls 2 and 3, by the difference between the
#: temperatures of the zone and of the outdoor air (:func:`check_opening_factor`)
OPENING_FACTOR_ARGUMENTS = ('opening_factor_max_temp_diff', 'opening_factor_min_temp_diff', 'min_opening_factor')
#: The arguments of a zone that are one number and that accim writes in its EMS programs without another check
#: (:func:`as_numbers`)
NUMBER_ARGUMENTS = (
    'category_cooling_offset', 'category_heating_offset', 'setpoint_accuracy', 'custom_cooling_upper_limit',
    'custom_cooling_lower_limit', 'custom_heating_upper_limit', 'custom_heating_lower_limit', 'custom_slope',
    'custom_intercept', 'custom_cooling_offset', 'custom_heating_offset', *OPENING_FACTOR_ARGUMENTS,
    'ventilation_setpoint_offset', 'min_outdoor_temp_offset', 'max_wind_speed', 'setpoint_tolerance')

#: New name of each argument of accim 0.x (``accis.addAccis``, ``accis_single_idf_funcs.addAccis``,
#: ``modifyAccis``...), renamed in accim 1.0.0 to follow PEP 8 and to say what each argument is.
LEGACY_ARGUMENT_NAMES = {
    'ScriptType': 'script_type',
    'SupplyAirTempInputMethod': 'supply_air_temp_input_method',
    'Output_type': 'output_type',
    'Output_freqs': 'output_frequencies',
    'Output_keep_existing': 'keep_existing_outputs',
    'Output_gen_dataframe': 'make_outputs_dataframe',
    'Output_take_dataframe': 'outputs_dataframe',
    'EnergyPlus_version': 'energyplus_version',
    'TempCtrl': 'setpoint_type',
    'VRFschedule': 'vrf_availability_schedule',
    'ComfStand': 'comfort_standard',
    'CAT': 'category',
    'CATcoolOffset': 'category_cooling_offset',
    'CATheatOffset': 'category_heating_offset',
    'ComfMod': 'comfort_mode',
    'SetpointAcc': 'setpoint_accuracy',
    'CustAST_ACSTaul': 'custom_cooling_upper_limit',
    'CustAST_ACSTall': 'custom_cooling_lower_limit',
    'CustAST_AHSTaul': 'custom_heating_upper_limit',
    'CustAST_AHSTall': 'custom_heating_lower_limit',
    'CustAST_m': 'custom_slope',
    'CustAST_n': 'custom_intercept',
    'CustAST_ACSToffset': 'custom_cooling_offset',
    'CustAST_AHSToffset': 'custom_heating_offset',
    'CoolSeasonStart': 'cooling_season_start',
    'CoolSeasonEnd': 'cooling_season_end',
    'HVACmode': 'hvac_mode',
    'VentCtrl': 'ventilation_control',
    'MaxTempDiffVOF': 'opening_factor_max_temp_diff',
    'MinTempDiffVOF': 'opening_factor_min_temp_diff',
    'MultiplierVOF': 'min_opening_factor',
    'VSToffset': 'ventilation_setpoint_offset',
    'MinOToffset': 'min_outdoor_temp_offset',
    'MaxWindSpeed': 'max_wind_speed',
    'ASTtol_start': 'setpoint_tolerance_start',
    'ASTtol_end_input': 'setpoint_tolerance_end',
    'ASTtol_steps': 'setpoint_tolerance_step',
    'ASTtol': 'setpoint_tolerance',
    'NameSuffix': 'name_suffix',
    'verboseMode': 'verbose',
    'confirmGen': 'confirm',
    # The names of accim 0.x that 1.0.0 also renames
    'make_averages': 'add_building_averages',
    'debugging': 'debug_ems',
    'eer': 'vrf_eer',
    'cop': 'vrf_cop',
}
#: New name of each argument renamed during the development of accim 1.2.0, before its release: the minimum heating
#: setpoint and the maximum cooling setpoint (proposal B5; decision 8 of block F, ``heating_setpoint_floor`` could be
#: read as a physical floor). The old names keep working with a DeprecationWarning (since accim 1.2.0).
DEPRECATED_ARGUMENT_NAMES = {
    'heating_setpoint_floor': 'heating_setpoint_minimum',
    'cooling_setpoint_ceiling': 'cooling_setpoint_maximum',
}


def is_mixed_mode(script_type: str) -> bool:
    """True for the script types with natural ventilation (mixed mode)."""
    return script_type in MIXED_MODE_SCRIPT_TYPES


def _number_of(value: Any) -> Any:
    """The number of a text ('0.5'), of a Decimal or of an array of numpy without dimensions; another value as it is."""
    if isinstance(value, numbers.Real) or getattr(value, 'shape', ()):
        return value
    for kind in (int, float) if isinstance(value, str) else (float,):
        try:
            return kind(value)
        except (TypeError, ValueError):
            pass
    return value


def as_numbers(values: Mapping[str, Any], where: str = '') -> Dict[str, Any]:
    """The numbers of some arguments that are one number (``{name: value}``): those that are given as numbers, as they
    are, and those of a text ('0.5'), a Decimal or an array of numpy without dimensions.

    :param where: The zone, for the message.
    :raises ValueError: If one is not a number. accim would write it as it is in the model, and EnergyPlus would stop:
        with a list of one value, for instance, as those of the arguments of :class:`accim.sim.accis.AddAccis` with an
        output IDF for each value.
    """
    found = {name: _number_of(value) for name, value in values.items()}
    for name, number in found.items():
        if not _is_number(number):
            raise ValueError(f'{name} must be a number{_of_zone(where)}, not {values[name]!r}.')
    return found


def _of_zone(where: str) -> str:
    return f' (zone {where!r})' if where else ''


#: The largest accuracy of the setpoints (steps of 1e-7 K), with which the EMS rounds setpoints up to 214 °C
MAX_SETPOINT_ACCURACY = 10000000


def check_setpoint_accuracy(value: Any, where: str = '') -> None:
    """Raise a ValueError if the accuracy of the setpoints, a number, is not above 0 (the EMS divides by it, and
    EnergyPlus stops with 0), or if it is above 10000000: the EMS rounds the setpoints multiplied by it, and ``@Round``
    gives integers of 32 bits. With 1e8, the cooling setpoint of two days of July was -21.47 °C in the outputs of
    EnergyPlus, without a message, and in mixed mode, whose thermostats get the rounded setpoints, EnergyPlus stopped
    (measured on 2026-12-29)."""
    if value <= 0:
        raise ValueError(f'setpoint_accuracy must be a number greater than 0{_of_zone(where)}, not {value!r}.')
    if value > MAX_SETPOINT_ACCURACY:
        raise ValueError(f'setpoint_accuracy must be {MAX_SETPOINT_ACCURACY} at most{_of_zone(where)}, not {value!r}: '
                         f'the EMS rounds the setpoints multiplied by it to integers of 32 bits, which would not hold '
                         f'them.')


def check_opening_factor(values: Mapping[str, Any], where: str = '') -> None:
    """Raise a ValueError if the arguments of the opening factor of the windows by the difference between the
    temperatures (:data:`OPENING_FACTOR_ARGUMENTS`) do not give one: they are numbers, the largest difference is above
    the smallest one, and the factor is between 0 and 1, as the prompts ask for them. With the two differences equal,
    the EMS divides by zero and EnergyPlus stops, whatever the ventilation control is.

    :param values: Those arguments, by name (it may have others).
    :param where: The zone, for the message.
    """
    largest, smallest, factor = as_numbers({name: values[name] for name in OPENING_FACTOR_ARGUMENTS}, where).values()
    if largest <= smallest:
        raise ValueError(f'opening_factor_max_temp_diff ({largest}) must be above opening_factor_min_temp_diff '
                         f'({smallest}){_of_zone(where)}.')
    if not 0 <= factor <= 1:
        raise ValueError(f'min_opening_factor must be between 0 and 1{_of_zone(where)}, not {factor}.')


def check_outdoor_limits(values: Mapping[str, Any], where: str = '') -> None:
    """Raise a ValueError if the limits of the outdoor air with which the windows open, ``min_outdoor_temp_offset`` and
    ``max_wind_speed``, are negative (since accim 1.2.0): with a negative wind speed no window opens, and the offset is
    how much the outdoor temperature may be below the heating setpoint, so that -5 would only open them 5 K above it.

    :param values: Those arguments, by name: a number or a list of them each (it may have others, or not have them).
    :param where: The zone, for the message.
    """
    for name in ('min_outdoor_temp_offset', 'max_wind_speed'):
        value = values.get(name)
        numbers_given = value if isinstance(value, (list, tuple)) else [value]
        negative = [v for v in numbers_given if isinstance(v, numbers.Real) and v < 0]
        if negative:
            raise ValueError(f'{name} must be 0 or more{_of_zone(where)}, not {", ".join(str(v) for v in negative)}.')


#: What the limits of the custom model that cross each other do, for the messages
CROSSED_LIMITS_EFFECT = ('a setpoint of the custom model follows the outdoor temperature from its lower limit to its '
                         'upper one, so with these it never would')


def crossed_custom_limits(values: Mapping[str, Any], prefix: str = 'custom_') -> Dict[str, Tuple[str, str]]:
    """The setpoints of the custom comfort model (comfort standard 99) whose limits of the outdoor temperature cross
    each other: the lower one is above the upper one. Such a setpoint has two values only, those of the two limits.
    With those of ASHRAE 55 the other way round (33.5 and 10 °C), for instance, the cooling setpoint was 31.685 °C and
    the heating one 24.685 °C from 1 May to 15 July in Seville, without a message, instead of 25.97 to 29.22 °C and
    18.97 to 22.22 °C (EnergyPlus 25.1, measured on 2026-12-31).

    None if the slope is 0, since the limits change neither the heating nor the cooling setpoint then, or if one of
    these values is not a number (an expression that somebody has written in the EMS program). Two limits that are
    equal do not cross each other: they are a way to have a constant setpoint.

    :param values: The slope and the limits, by name (it may have others, or not have some of them).
    :param prefix: What their names begin with: '' for the coefficients of a :class:`CustomRegime`.
    :return: ``{'cooling': ('custom_cooling_lower_limit (33.5)', 'custom_cooling_upper_limit (10)'), 'heating': ...}``,
        for the messages, with the setpoints whose limits cross only.
    """
    slope, crossed = values.get(f'{prefix}slope'), {}
    if not _is_number(slope) or not slope:
        return crossed
    for setpoint in ('cooling', 'heating'):
        names = [f'{prefix}{setpoint}_{limit}_limit' for limit in ('lower', 'upper')]
        lower, upper = (values.get(name) for name in names)
        if _is_number(lower) and _is_number(upper) and lower > upper:
            crossed[setpoint] = (f'{names[0]} ({lower})', f'{names[1]} ({upper})')
    return crossed


def check_custom_limits(values: Mapping[str, Any], where: str = '', hint: str = '') -> None:
    """Raise a ValueError if the limits of a setpoint of the custom comfort model cross each other
    (:func:`crossed_custom_limits`), since 2026-12-31.

    :param values: ``custom_slope`` and the four limits, by name (it may have others).
    :param where: The zone, for the message.
    :param hint: What else the message says, at its end.
    """
    crossed = crossed_custom_limits(values)
    if crossed:
        pairs = ', and '.join(f'{lower} must not be above {upper}' for lower, upper in crossed.values())
        raise ValueError(f'{pairs}{_of_zone(where)}: {CROSSED_LIMITS_EFFECT}.{f" {hint}" if hint else ""}')


def check_choice(name: str, value: Any, choices: Iterable, hint: str = '') -> None:
    """Raise a ValueError if value is not one of the choices."""
    choices = list(choices)
    if value not in choices:
        raise ValueError(f'{value!r} is not a valid {name}. {hint}Valid values: {choices}.')


def check_choices(name: str, values: Sequence, choices: Iterable) -> None:
    """Raise a ValueError if values is not a list whose items are all in choices."""
    choices = list(choices)
    if isinstance(values, str) or not isinstance(values, (list, tuple)):
        raise ValueError(f'{name} must be a list, for instance {choices[:2]}. Valid values: {choices}.')
    invalid = [v for v in values if v not in choices]
    if invalid:
        raise ValueError(f'{invalid} are not valid {name}. Valid values: {choices}.')


def normalise_setpoint_type(setpoint_type: str) -> str:
    """Return 'temperature' or 'pmv'."""
    check_choice('setpoint_type', setpoint_type.lower() if isinstance(setpoint_type, str) else setpoint_type,
                 SETPOINT_TYPES)
    return 'pmv' if setpoint_type.lower() == 'pmv' else 'temperature'


def normalise_energyplus_version(energyplus_version: Optional[str]) -> str:
    """Return a supported EnergyPlus version ('9.1'...'26.2') or 'auto' (None means 'auto')."""
    if energyplus_version is None or str(energyplus_version).lower() == 'auto':
        return 'auto'
    version = str(energyplus_version)
    check_choice('energyplus_version', version, list(SUPPORTED_ENERGYPLUS_VERSIONS) + ['auto'])
    return version


def to_bool(value: Any, name: str) -> bool:
    """Accept booleans and the strings 'true' and 'false' (which the prompts return)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in ('true', 'false'):
        return value.lower() == 'true'
    raise ValueError(f'{name} must be True or False, not {value!r}.')


def to_day_of_year(value: Any, name: str = 'day') -> int:
    """Day of the year of a date in 'dd/mm' format, or of a day of the year (1 to 366)."""
    message = f'{name} must be a date in dd/mm format or a day of the year, not {value!r}.'
    if isinstance(value, str):
        parts = value.split('/')
        try:
            if len(parts) == 1:
                day = int(parts[0])
            elif len(parts) == 2:
                day = date(2007, int(parts[1]), int(parts[0])).timetuple().tm_yday
            else:
                raise ValueError(message)
        except ValueError:
            raise ValueError(message) from None
    elif isinstance(value, bool) or not isinstance(value, numbers.Real) or not float(value).is_integer():
        raise ValueError(message)
    else:
        day = int(value)
    if not 1 <= day <= 366:
        raise ValueError(f'{name} must be between 1 and 366 (it is {day}).')
    return day


def as_list(value: Any) -> List:
    """A single value as a list of one value; lists and tuples as lists."""
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


#: The conditions of the regimes of the custom comfort model (:class:`CustomRegime`) without a value: 'always' (only
#: the last regime); 'cooling_season' and 'heating_season', the days of the cooling season of the zone (from
#: ``cooling_season_start`` to the day before ``cooling_season_end``, as CoolingSeason of the setpoints) and the other
#: days; 'hvac_off' and 'hvac_on', in mixed mode only, whether the HVAC system of the zone neither heated nor cooled in
#: the previous timestep (the condition with which the program ApplyAST_<zone> of mixed mode opens the windows) or it
#: did; in the zones that the existing HVAC systems cannot cool (:func:`accim.sim.hvac.existing.zones_without_cooling`),
#: whether it did not heat, or it did.
REGIME_CONDITIONS = ('always', 'cooling_season', 'heating_season', 'hvac_off', 'hvac_on')
#: The conditions with a value, which compare the outdoor metric of the custom model of the zone (PMOT, or that of
#: ``custom_outdoor_metric``): ``('metric_below', x)``, lower than x; ``('metric_above', x)``, higher than x;
#: ``('metric_between', (x1, x2))``, from x1 to x2, both included (as the applicability limits of the ACCIS).
METRIC_CONDITIONS = ('metric_below', 'metric_above', 'metric_between')
_REGIME_NUMBERS = ('slope', 'intercept', 'cooling_offset', 'heating_offset', 'cooling_lower_limit',
                   'cooling_upper_limit', 'heating_lower_limit', 'heating_upper_limit')


def _is_number(value: Any) -> bool:
    return isinstance(value, numbers.Real) and not isinstance(value, bool) and math.isfinite(value)


def _regime_condition(condition: Any) -> Union[str, Tuple[str, Any]]:
    """The condition of a regime, checked: a name of :data:`REGIME_CONDITIONS` (in lower case), or a tuple
    ``(name, value)`` of :data:`METRIC_CONDITIONS` (``(x1, x2)``, with x1 lower than x2, for 'metric_between')."""
    valid = (f"one of {list(REGIME_CONDITIONS)}, or ('metric_below', x), ('metric_above', x) or "
             f"('metric_between', (x1, x2))")
    if isinstance(condition, str):
        name = condition.strip().lower()
        if name in REGIME_CONDITIONS:
            return name
        if name in METRIC_CONDITIONS:
            raise ValueError(f'The condition {condition!r} of a regime of the custom model needs a value: {valid}.')
    elif isinstance(condition, (list, tuple)) and len(condition) == 2 and isinstance(condition[0], str):
        name, value = condition[0].strip().lower(), condition[1]
        if name in ('metric_below', 'metric_above') and _is_number(value):
            return name, value
        if name == 'metric_between':
            if (isinstance(value, (list, tuple)) and len(value) == 2 and all(_is_number(v) for v in value)
                    and value[0] < value[1]):
                return name, (value[0], value[1])
            raise ValueError(f"The condition 'metric_between' of a regime of the custom model needs two numbers, the "
                             f"lower first, such as ('metric_between', (10, 20)), not {value!r}.")
    raise ValueError(f'{condition!r} is not a condition of a regime of the custom model: {valid}.')


@dataclass(frozen=True)
class CustomRegime:
    """A regime of the custom comfort model (comfort standard 99), the argument ``custom_regimes`` of
    :class:`accim.sim.accis.AddAccis` and :func:`accim.sim.accis.modify_accis` (proposal B2 of accim 1.2.0): the
    coefficients of the custom model while its condition holds. In each timestep, the first regime of the list whose
    condition holds sets the inputs of the custom model of the zone (decision D6 of the brief of 1.2.0, see
    :mod:`accim.sim.ems.custom_regimes`); if none holds, those of the scalar arguments (``custom_slope``...) apply, so
    the last regime is 'always' or the scalar arguments are the last regime.

    :ivar slope: The slope m of the comfort temperature (m · outdoor metric + n), as ``custom_slope``.
    :ivar intercept: The intercept n, as ``custom_intercept``.
    :ivar cooling_offset: The offset of the cooling setpoint from the comfort temperature, as
        ``custom_cooling_offset``.
    :ivar heating_offset: The offset of the heating setpoint, as ``custom_heating_offset``.
    :ivar cooling_lower_limit: The lower applicability limit of the cooling setpoint (of the outdoor metric), as
        ``custom_cooling_lower_limit``.
    :ivar cooling_upper_limit: The upper applicability limit of the cooling setpoint, as
        ``custom_cooling_upper_limit``.
    :ivar heating_lower_limit: The lower applicability limit of the heating setpoint, as
        ``custom_heating_lower_limit``.
    :ivar heating_upper_limit: The upper applicability limit of the heating setpoint, as
        ``custom_heating_upper_limit``.
    :ivar condition: When the regime applies: a name of :data:`REGIME_CONDITIONS` ('always' by default) or a tuple of
        :data:`METRIC_CONDITIONS`, such as ``('metric_below', 10)``. The conditions of the outdoor metric compare that
        of the zone (``custom_outdoor_metric``), whatever the outdoor metric of the regimes.
    :ivar outdoor_metric: The outdoor metric of the comfort temperature, the setpoints and the applicability of the
        regime, a name (or code) of :data:`accim.sim.ems.outdoor_metric.OUTDOOR_METRICS`, kept as its name; None (the
        default) for that of the zone, ``custom_outdoor_metric`` (task H5 of the review of accim 1.2.0, decision 1 of
        its section 6: the EMS calculates the outdoor metric of each regime, :mod:`accim.sim.ems.custom_regimes`).
    :ivar alpha: The alpha of the outdoor metric 'rmot_alpha' of the regime; None (the default) for that of the zone,
        ``custom_alpha``.
    :ivar days: The days of the outdoor metric 'ndrm' of the regime; None (the default) for those of the zone,
        ``custom_days``.
    :raises ValueError: If a coefficient is not a number, the condition or the outdoor metric is not valid, or
        ``alpha`` or ``days`` is given without ``outdoor_metric`` (or is not valid).
    """

    slope: float
    intercept: float
    cooling_offset: float
    heating_offset: float
    cooling_lower_limit: float
    cooling_upper_limit: float
    heating_lower_limit: float
    heating_upper_limit: float
    condition: Union[str, Tuple[str, Any]] = 'always'
    outdoor_metric: Optional[str] = None
    alpha: Optional[float] = None
    days: Optional[int] = None

    def __post_init__(self):
        for name in _REGIME_NUMBERS:
            if not _is_number(getattr(self, name)):
                raise ValueError(f'{name} of a regime of the custom model must be a number, not '
                                 f'{getattr(self, name)!r}.')
        object.__setattr__(self, 'condition', _regime_condition(self.condition))
        if self.outdoor_metric is None:
            if self.alpha is not None or self.days is not None:
                raise ValueError('alpha and days of a regime of the custom model are those of its outdoor_metric: give '
                                 'it too (None, the default, for the outdoor metric of the zone, with its alpha and '
                                 'days).')
            return
        from accim.sim.ems.outdoor_metric import (DEFAULT_ALPHA, DEFAULT_DAYS, check_outdoor_metric_arguments,
                                                  metric_name)

        try:
            code = check_outdoor_metric_arguments(self.outdoor_metric,
                                                  DEFAULT_ALPHA if self.alpha is None else self.alpha,
                                                  DEFAULT_DAYS if self.days is None else self.days)
        except ValueError as error:
            raise ValueError(f'The outdoor metric of a regime of the custom model: {error}') from None
        object.__setattr__(self, 'outdoor_metric', metric_name(code))
        if self.days is not None:
            object.__setattr__(self, 'days', int(self.days))

    @property
    def metric_spec(self) -> Optional[Tuple[int, Optional[float], Optional[int]]]:
        """The outdoor metric of the regime, ``(code, alpha, days)`` (None for the alpha and days of the zone), or None
        for that of the zone."""
        if self.outdoor_metric is None:
            return None
        from accim.sim.ems.outdoor_metric import metric_code

        return metric_code(self.outdoor_metric), self.alpha, self.days


def check_custom_regimes(regimes: Any) -> Tuple[CustomRegime, ...]:
    """Check the argument ``custom_regimes``: a list of :class:`CustomRegime`, whose only regime with the condition
    'always' is the last one (the regimes after it would never apply); None (or an empty list) for none.

    :return: The regimes, as a tuple (empty for none).
    :raises ValueError: If it is not a list of regimes, or a regime 'always' is not the last one.
    """
    if regimes is None:
        return ()
    if isinstance(regimes, CustomRegime):
        regimes = [regimes]
    if not isinstance(regimes, (list, tuple)) or not all(isinstance(r, CustomRegime) for r in regimes):
        raise ValueError(f'custom_regimes must be a list of CustomRegime (accim.sim.arguments.CustomRegime), or '
                         f'None, not {regimes!r}.')
    always = [number for number, regime in enumerate(regimes, start=1) if regime.condition == 'always']
    if always and always[0] != len(regimes):
        raise ValueError(f"The regime {always[0]} of custom_regimes has the condition 'always', so the regimes after "
                         f"it would never apply: only the last regime can have it.")
    return tuple(regimes)


def has_regime_always(regimes: Optional[Sequence[CustomRegime]]) -> bool:
    """Whether the last regime of the custom model of a zone has the condition 'always': the scalar arguments
    (``custom_slope``, the limits...) never apply then."""
    return bool(regimes) and regimes[-1].condition == 'always'


def check_regime_limits(regimes: Iterable[CustomRegime], where: str = '') -> None:
    """Raise a ValueError if the limits of a setpoint of a regime of the custom model cross each other, as
    :func:`check_custom_limits` with those of the scalar arguments. Not in :class:`CustomRegime`, nor in
    :func:`check_custom_regimes`, which the models are read with, and which the parameters of a study use to change one
    coefficient after the other.

    :param regimes: The regimes, in their order.
    :param where: The zone, for the message.
    """
    for number, regime in enumerate(regimes, start=1):
        crossed = crossed_custom_limits(vars(regime), prefix='')
        if crossed:
            pairs = ', and '.join(f'{lower} must not be above {upper}' for lower, upper in crossed.values())
            raise ValueError(f'In the regime {number} of custom_regimes{_of_zone(where)}, {pairs}: '
                             f'{CROSSED_LIMITS_EFFECT}.')
