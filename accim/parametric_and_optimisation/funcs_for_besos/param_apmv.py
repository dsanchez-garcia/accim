# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2025 Daniel Sánchez-García

# accim is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# any later version.

# accim is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Helpers to modify APMV EMS program lines across all zones.

These functions locate ``set_zone_input_data_*`` EMS programs in an IDF and
rewrite the lines that set the adaptive coefficients, the expectancy factors
and the PMV setpoints, found by the names of their variables, so that the PMV
setpoints can be changed in the models with the setpoints of any index derived
from the PMV (:mod:`accim.sim.pmv_index`). Since accim 1.2.0, they also set the
inputs of the PMV of the occupants (the clothing insulation, the activity level
and the air velocity, with :func:`accim.sim.apmv.set_pmv_input_parameters`).

Those inputs are the schedules of the People objects, so their modifiers are
also those of the models prepared for the setpoints of a hook that reads the
occupants from the People objects (:mod:`accim.sim.comfort_hooks`: the
parameters types ``'set setpoints'``, ``'sun2026 setpoints'``,
``'athb setpoints'`` and ``'pmv hook setpoints'``), whose sensors they keep on
the new schedules. For those models there are also the modifiers of the value
of each season (``change_clothing_insulation_cooling_season_all_zones``...),
which keep the value of the other season and take the cooling season of the
ACCIS.

Since 2026-12-24, they also set the inputs of the mixed mode of the setpoints
based on the PMV (:mod:`accim.sim.pmv_mixed_mode`), with
:func:`accim.sim.pmv_mixed_mode.set_mixed_mode_inputs`: whether the EMS opens
the windows of the zones (``change_pmv_mixed_mode_all_zones``), their
ventilation setpoint, the limits of the outdoor air and their opening factor,
and the changeover from the cooling to the windows
(``change_pmv_changeover_temp_diff_all_zones``...). They are the modifiers of
the parameters ``pmv_mixed_mode``, ``pmv_max_wind_speed``... of the parameters
types ``'apmv setpoints'`` and ``'epmv setpoints'``. A model without the mixed
mode gets it from any of them, with the defaults of its arguments
(:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`), before its input is set, so
the model that a modifier leaves does not depend on whether it had the mixed
mode. The parameters of a simulation are applied one after the other, and
these can come in any order: those of the changeover other than
``pmv_changeover_temp_diff`` wait for it in the zones without the changeover
(which have none until it comes), and each of the two temperature differences
of the opening factor is set without checking it against the other one, which
another parameter can change afterwards (with the maximum difference below the
minimum one, the opening factor is a step at the maximum one).

Usage
-----
Use these helpers as BESOS parameter modifiers when building parametric or
optimisation problems for APMV and ePMV controls.

Examples
--------
change_adaptive_coeff_all_zones(idf, 0.3)
change_pmv_setpoint_all_zones(idf, 0.5)
change_expectancy_factor_all_zones(idf, 0.7)
change_clothing_insulation_all_zones(idf, 0.5)
change_clothing_insulation_cooling_season_all_zones(idf, 0.5)
change_pmv_mixed_mode_all_zones(idf, 1)
change_pmv_changeover_temp_diff_all_zones(idf, 2)
"""

import copy
import re

import besos


def _get_apmv_input_programs_by_target(idf: besos.IDF_class):
    """Build a ``{suffix: program}`` mapping for APMV input EMS programs.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object containing EMS Program objects.

    Returns
    -------
    dict[str, Any]
        Mapping from target suffix to EMS program object.

    Usage
    -----
    Used by modifier functions to access a program directly by zone suffix.

    Examples
    --------
    programs = _get_apmv_input_programs_by_target(idf)
    """
    prefix = 'set_zone_input_data_'
    programs = {}
    for program in idf.idfobjects['EnergyManagementSystem:Program']:
        name = getattr(program, 'Name', '')
        if name.lower().startswith(prefix):
            programs[name[len(prefix):]] = program
    return programs


def _set_input_line(program, variable: str, value) -> None:
    """Replace the line ``set <variable> = ...`` of a ``set_zone_input_data_*`` program.

    Parameters
    ----------
    program : Any
        EMS program object (eppy).
    variable : str
        Name of the EMS variable (e.g. ``adap_coeff_cooling_Block1_Zone1``).
    value : float
        Value assigned to the variable.

    Raises
    ------
    ValueError
        If the program has no line that sets the variable (for instance, the
        adaptive coefficients of a model without aPMV setpoints).
    """
    pattern = re.compile(rf'^\s*set\s+{re.escape(variable)}\s*=', re.IGNORECASE)
    for number, line in enumerate(program.fieldvalues[2:], start=1):
        if pattern.match(str(line)):
            program[f'Program_Line_{number}'] = f'set {variable} = {value}'
            return
    raise ValueError(f'The EMS program {program.Name} has no line "set {variable} = ...": the model does not have '
                     f'the setpoints that this parameter changes.')


def change_adaptive_coeff_all_zones(idf: besos.IDF_class, value: float):
    """Set both adaptive coefficients for all detected APMV zone programs.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object where EMS program lines will be updated.
    value : float
        Value assigned to ``adap_coeff_cooling_*`` and
        ``adap_coeff_heating_*``.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use when cooling and heating adaptive coefficients must be synchronized
    across all zones.

    Examples
    --------
    change_adaptive_coeff_all_zones(idf, 0.4)
    """
    for zonename, program in _get_apmv_input_programs_by_target(idf).items():
        _set_input_line(program, f'adap_coeff_cooling_{zonename}', value)
        _set_input_line(program, f'adap_coeff_heating_{zonename}', value)


def change_adaptive_coeff_cooling_all_zones(idf: besos.IDF_class, value: float):
    """Set cooling adaptive coefficient for all detected APMV zone programs.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object where EMS program lines will be updated.
    value : float
        Value assigned to ``adap_coeff_cooling_*`` lines.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use when only cooling adaptation should be tuned globally.

    Examples
    --------
    change_adaptive_coeff_cooling_all_zones(idf, 0.35)
    """
    for zonename, program in _get_apmv_input_programs_by_target(idf).items():
        _set_input_line(program, f'adap_coeff_cooling_{zonename}', value)


def change_adaptive_coeff_heating_all_zones(idf: besos.IDF_class, value: float):
    """Set heating adaptive coefficient for all detected APMV zone programs.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object where EMS program lines will be updated.
    value : float
        Value assigned to ``adap_coeff_heating_*`` lines.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use when only heating adaptation should be tuned globally.

    Examples
    --------
    change_adaptive_coeff_heating_all_zones(idf, 0.25)
    """
    for zonename, program in _get_apmv_input_programs_by_target(idf).items():
        _set_input_line(program, f'adap_coeff_heating_{zonename}', value)


def change_pmv_setpoint_all_zones(idf: besos.IDF_class, value: float):
    """Set symmetric PMV cooling/heating setpoints for all zone programs.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object where EMS program lines will be updated.
    value : float
        Absolute PMV target. Cooling setpoint receives ``value`` and heating
        setpoint receives ``-value``.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use when PMV setpoints should remain symmetric around zero across zones.

    Examples
    --------
    change_pmv_setpoint_all_zones(idf, 0.6)
    """
    for zonename, program in _get_apmv_input_programs_by_target(idf).items():
        _set_input_line(program, f'pmv_cooling_sp_{zonename}', value)
        _set_input_line(program, f'pmv_heating_sp_{zonename}', -value)


def change_pmv_cooling_setpoint_all_zones(idf: besos.IDF_class, value: float):
    """Set PMV cooling setpoint for all detected APMV zone programs.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object where EMS program lines will be updated.
    value : float
        Value assigned to ``pmv_cooling_sp_*`` lines.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use when only cooling PMV thresholds should be changed.

    Examples
    --------
    change_pmv_cooling_setpoint_all_zones(idf, 0.7)
    """
    for zonename, program in _get_apmv_input_programs_by_target(idf).items():
        _set_input_line(program, f'pmv_cooling_sp_{zonename}', value)


def change_pmv_heating_setpoint_all_zones(idf: besos.IDF_class, value: float):
    """Set PMV heating setpoint for all detected APMV zone programs.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object where EMS program lines will be updated.
    value : float
        Value assigned to ``pmv_heating_sp_*`` lines.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use when only heating PMV thresholds should be changed.

    Examples
    --------
    change_pmv_heating_setpoint_all_zones(idf, -0.7)
    """
    for zonename, program in _get_apmv_input_programs_by_target(idf).items():
        _set_input_line(program, f'pmv_heating_sp_{zonename}', value)


def change_expectancy_factor_all_zones(idf: besos.IDF_class, value: float):
    """Set the expectancy factor of the ePMV setpoints for all detected zone programs.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the ePMV setpoints (:func:`accim.sim.apmv.apply_epmv_setpoints`), whose EMS program lines
        will be updated.
    value : float
        Value assigned to ``expectancy_factor_*`` lines, between 0.5 and 1 (Fanger and Toftum, 2002).

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not between 0.5 and 1, or the model has no ePMV setpoints.

    Usage
    -----
    Use as the modifier of the parameter ``expectancy_factor`` of the parameters type ``'epmv setpoints'``.

    Examples
    --------
    change_expectancy_factor_all_zones(idf, 0.7)
    """
    from accim.constants import EPMV_EXPECTANCY_RANGES

    low = min(limits[0] for limits in EPMV_EXPECTANCY_RANGES.values())
    high = max(limits[1] for limits in EPMV_EXPECTANCY_RANGES.values())
    if not low <= float(value) <= high:
        raise ValueError(f'The expectancy factor must be between {low} and {high}, not {value}.')
    for zonename, program in _get_apmv_input_programs_by_target(idf).items():
        _set_input_line(program, f'expectancy_factor_{zonename}', value)


_PMV_INPUT_UNITS = {'activity_level': 'W/person', 'clothing_insulation': 'clo', 'air_velocity': 'm/s'}


def _check_pmv_input(name: str, value, pmv_input=None) -> float:
    """Check the value of a parameter of the inputs of the PMV (a number), and warn if it is outside the range in which
    ISO 7730:2025 (section 4) uses the PMV (:data:`accim.constants.PMV_INPUT_RANGES`), or, for the clothing
    insulation, above the limit of ASHRAE 55-2020 (:data:`accim.constants.ASHRAE55_MAX_CLOTHING_INSULATION`).

    :param name: The parameter, for the messages.
    :param pmv_input: The input of the PMV of the parameter (``clothing_insulation``, ``activity_level`` or
        ``air_velocity``), if the parameter is that of a season; None (the default) if it is the parameter.
    :raises ValueError: If the value is not a number, or is negative.
    """
    import numbers
    import warnings

    from accim.constants import ASHRAE55_MAX_CLOTHING_INSULATION, PMV_INPUT_RANGES

    if isinstance(value, bool) or not isinstance(value, numbers.Real) or value < 0:
        raise ValueError(f'{name} must be a number of at least 0, not {value!r}.')
    pmv_input = name if pmv_input is None else pmv_input
    low, high = PMV_INPUT_RANGES[pmv_input]
    units = _PMV_INPUT_UNITS[pmv_input]
    if not low <= value <= high:
        warnings.warn(f'{name} {value} {units} is outside {round(low, 1)} to {round(high, 1)} {units}, the range in '
                      f'which ISO 7730:2025 (section 4) uses the PMV.')
    elif pmv_input == 'clothing_insulation' and value > ASHRAE55_MAX_CLOTHING_INSULATION:
        warnings.warn(f'{name} {value} clo is above {ASHRAE55_MAX_CLOTHING_INSULATION} clo, with which '
                      f'ASHRAE 55-2020 does not use the PMV.')
    return float(value)


#: The input of the occupants that the hooks of :mod:`accim.sim.comfort_hooks` read from the schedule of the People
#: objects of each input of the PMV, what the messages call it, and the beginning of the parameter of that input of
#: the hook of each kind (in the models that keep a number of it; that of comfort standard 24, kind 2, keeps none)
_HOOK_INPUTS = {'activity_level': ('met', 'the metabolic rate'),
                'clothing_insulation': ('clo', 'the clothing insulation'),
                'air_velocity': ('air_speed', 'the air speed')}
_HOOK_PARAMETERS = {1: 'set', 3: 'athb', 4: 'pmv_hook'}


def _cooling_seasons(idf) -> dict:
    """The targets of a model with the ACCIS (the keys of the values by target of
    :func:`accim.sim.apmv.set_pmv_input_parameters`) by the cooling season of the ACCIS of their zones:
    ``{(cooling_season_start, cooling_season_end): [targets]}``, with the days of the year of the inputs
    ``CoolSeasonStart`` and ``CoolSeasonEnd`` of their programs ``SetInputData_<zone>`` (the arguments
    ``cooling_season_start`` and ``cooling_season_end`` of the ACCIS: 121 and 274 by default, 1 May and 1 October; the
    cooling season goes from the first to the day before the second).

    The People objects of the zones without the ACCIS have no cooling season, and are not among them.

    :raises ValueError: If the model has not the ACCIS of accim 1.0.0 or later, with the days of its cooling season.
    """
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.targets import resolve_targets

    programs = {str(zone).upper(): program for zone, program in input_programs(idf).items()}
    seasons = {}
    for target in resolve_targets(idf):
        program = programs.get(target.ems_suffix.upper())
        if program is not None:
            inputs = read_inputs(program)
            days = (inputs.get('CoolSeasonStart'), inputs.get('CoolSeasonEnd'))
            if None not in days:
                seasons.setdefault(days, []).append(target.df_key)
    if not seasons:
        raise ValueError('The model has not the ACCIS (accim 1.0.0 or later), whose cooling season '
                         '(cooling_season_start and cooling_season_end) is that of the values by season of the '
                         'schedules of the People objects.')
    return seasons


def _set_pmv_input(idf, name: str, value, season=None) -> None:
    """Set an input of the PMV of the occupants in the schedules of all the People objects of a model, with
    :func:`accim.sim.apmv.set_pmv_input_parameters`: its value for the whole year, or that of a season (``season``:
    'heating_season' or 'cooling_season'), which keeps the value of the other season and has the cooling season of the
    ACCIS of each zone (:func:`_cooling_seasons`).

    In a model prepared for the setpoints of a hook (:mod:`accim.sim.comfort_hooks`), the hook must read that input
    from the People objects (:func:`accim.sim.comfort_hooks.kept_people_inputs`), and its sensors are made to read the
    new schedules (:func:`accim.sim.comfort_hooks.update_people_sensors`).

    :raises ValueError: Before changing the model, if the value is not valid (:func:`_check_pmv_input`), the hook of
        the model does not read the input from the People objects (the parameter would not change its setpoints), a
        zone of the hook has several People objects (each would get its schedule, and the hook reads one of each
        zone), or, for a season, the model has not the ACCIS or the schedule of a People object is not one of those of
        :func:`accim.sim.apmv.set_pmv_input_parameters` with one value for the year, or with one for each season and
        the cooling season of its zone.
    """
    from accim.sim.apmv import set_pmv_input_parameters
    from accim.sim.comfort_hooks import _kept_hook_zones, kept_people_inputs, update_people_sensors

    parameter = name if season is None else f'{name}_{season}'
    value = _check_pmv_input(parameter, value, name)
    read = kept_people_inputs(idf)
    if read is not None:
        from accim.sim.ems.hook_arguments import hook_arguments
        from accim.sim.targets import resolve_targets

        hook_input, what = _HOOK_INPUTS[name]
        kind = hook_arguments(idf).get('kind')
        if hook_input not in read:
            prefix = _HOOK_PARAMETERS.get(kind)
            raise ValueError(f'The hook of the setpoints of this model does not read {what} from the People objects, '
                             f'so {parameter} would not change its setpoints'
                             + (f': the parameter of {what} of the hook is {prefix}_{hook_input}.' if prefix else '.'))
        zones = {str(zone).upper() for zone in _kept_hook_zones(idf, kind)}
        several = {target.ems_suffix: sorted(set(target.people_names)) for target in resolve_targets(idf)
                   if target.ems_suffix.upper() in zones and len(set(target.people_names)) > 1}
        if several:
            raise ValueError(f'{parameter} gives a schedule to each People object, and the hook of the setpoints '
                             f'reads one schedule of each zone: these zones have several People objects ({several}).')
    if season is None:
        set_pmv_input_parameters(idf, verbose=False, **{name: value})
    else:
        seasons = _cooling_seasons(idf)
        # set_pmv_input_parameters raises its errors before changing the model. In a model whose zones have different
        # cooling seasons it is called once for each of them, so a copy takes the values first
        for model in ([copy.deepcopy(idf)] if len(seasons) > 1 else []) + [idf]:
            for (start, end), targets in seasons.items():
                try:
                    set_pmv_input_parameters(model, verbose=False, cooling_season_start=start, cooling_season_end=end,
                                             **{name: {target: {season: value} for target in targets}})
                except ValueError as error:
                    if 'only keeps the value of the other season' not in str(error):
                        raise
                    raise ValueError(f'{parameter}: {error} For this parameter, set them in the model before the '
                                     f'study, with accim.sim.apmv.set_pmv_input_parameters and the days of the '
                                     f'cooling season of the ACCIS (cooling_season_start={start}, '
                                     f'cooling_season_end={end}).') from error
    if read:
        update_people_sensors(idf)


def change_clothing_insulation_all_zones(idf: besos.IDF_class, value: float):
    """Set the clothing insulation of all the People objects (the schedules ``Sch_Clo_<people>`` of
    :func:`accim.sim.apmv.set_pmv_input_parameters`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints based on the PMV, whose People objects will be updated; or with the setpoints of
        a hook that reads the clothing insulation from the People objects (``clo`` None,
        :mod:`accim.sim.comfort_hooks`), whose sensors are made to read the new schedules
        (:func:`accim.sim.comfort_hooks.update_people_sensors`).
    value : float
        The clothing insulation (clo). It warns outside 0 to 2 clo (ISO 7730:2025, section 4) and above 1.5 clo
        (ASHRAE 55-2020).

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model keeps the arguments of a hook that does not read the
        clothing insulation from the People objects (the parameter would not change its setpoints) or has a zone with
        several People objects.

    Usage
    -----
    Use as the modifier of the parameter ``clothing_insulation`` of the parameters types ``'apmv setpoints'`` and
    ``'epmv setpoints'``, and of those of the setpoints of a hook (``'set setpoints'``, ``'sun2026 setpoints'`` and
    ``'pmv hook setpoints'``).

    Examples
    --------
    change_clothing_insulation_all_zones(idf, 0.5)
    """
    _set_pmv_input(idf, 'clothing_insulation', value)


def change_activity_level_all_zones(idf: besos.IDF_class, value: float):
    """Set the activity level of all the People objects (the schedules ``Sch_Act_<people>`` of
    :func:`accim.sim.apmv.set_pmv_input_parameters`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints based on the PMV, whose People objects will be updated (not those with the
        metabolic correction of the ePMV, whose activity level is set before the setpoints); or with the setpoints of
        a hook that reads the metabolic rate from the People objects (``met`` None, :mod:`accim.sim.comfort_hooks`),
        whose sensors are made to read the new schedules (:func:`accim.sim.comfort_hooks.update_people_sensors`).
    value : float
        The activity level (W/person, as in EnergyPlus). It warns outside 82.8 to 417.6 W/person: the metabolic rates
        of 46 to 232 W/m² (0.8 to 4 met) of ISO 7730:2025 (section 4), with a body surface area of 1.8 m².

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model keeps the arguments of a hook that does not read the
        metabolic rate from the People objects (the parameter would not change its setpoints) or has a zone with
        several People objects.

    Usage
    -----
    Use as the modifier of the parameter ``activity_level`` of the parameters types ``'apmv setpoints'`` and
    ``'epmv setpoints'``, and of those of the setpoints of a hook (``'set setpoints'``, ``'sun2026 setpoints'``,
    ``'athb setpoints'`` and ``'pmv hook setpoints'``).

    Examples
    --------
    change_activity_level_all_zones(idf, 126)
    """
    _set_pmv_input(idf, 'activity_level', value)


def change_air_velocity_all_zones(idf: besos.IDF_class, value: float):
    """Set the air velocity of all the People objects (the schedules ``Sch_Vel_<people>`` of
    :func:`accim.sim.apmv.set_pmv_input_parameters`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints based on the PMV, whose People objects will be updated; or with the setpoints of
        a hook that reads the air speed from the People objects (``air_speed`` None, :mod:`accim.sim.comfort_hooks`),
        whose sensors are made to read the new schedules (:func:`accim.sim.comfort_hooks.update_people_sensors`).
    value : float
        The air velocity (m/s). It warns outside 0 to 1 m/s (ISO 7730:2025, section 4).

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model keeps the arguments of a hook that does not read the
        air speed from the People objects (the parameter would not change its setpoints) or has a zone with several
        People objects.

    Usage
    -----
    Use as the modifier of the parameter ``air_velocity`` of the parameters types ``'apmv setpoints'`` and
    ``'epmv setpoints'``, and of those of the setpoints of a hook (``'set setpoints'``, ``'sun2026 setpoints'``,
    ``'athb setpoints'`` and ``'pmv hook setpoints'``).

    Examples
    --------
    change_air_velocity_all_zones(idf, 0.2)
    """
    _set_pmv_input(idf, 'air_velocity', value)


def change_clothing_insulation_heating_season_all_zones(idf: besos.IDF_class, value: float):
    """Set the clothing insulation of the heating season of all the People objects (the schedules ``Sch_Clo_<people>``
    of :func:`accim.sim.apmv.set_pmv_input_parameters`), keeping that of the cooling season.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the ACCIS, whose cooling season (``cooling_season_start`` and ``cooling_season_end`` of each
        zone: from 1 May to 30 September by default) is that of the schedules. The clothing insulation schedules of
        its People objects must be those that :func:`accim.sim.apmv.set_pmv_input_parameters` writes, with one value
        for the year or with one for each season and that cooling season. In a model with the setpoints of a hook
        (:mod:`accim.sim.comfort_hooks`), the hook must read the clothing insulation from the People objects (``clo``
        None).
    value : float
        The clothing insulation (clo). It warns outside 0 to 2 clo (ISO 7730:2025, section 4) and above 1.5 clo
        (ASHRAE 55-2020).

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, the model has not the ACCIS, a schedule is not one of those, or
        the model keeps the arguments of a hook that does not read the clothing insulation from the People objects or
        has a zone with several People objects.

    Usage
    -----
    Use as the modifier of the parameter ``clothing_insulation_heating_season`` of the parameters types of the
    setpoints of a hook (``'set setpoints'``, ``'sun2026 setpoints'`` and ``'pmv hook setpoints'``).

    Examples
    --------
    change_clothing_insulation_heating_season_all_zones(idf, 0.5)
    """
    _set_pmv_input(idf, 'clothing_insulation', value, 'heating_season')


def change_clothing_insulation_cooling_season_all_zones(idf: besos.IDF_class, value: float):
    """Set the clothing insulation of the cooling season of all the People objects (the schedules ``Sch_Clo_<people>``
    of :func:`accim.sim.apmv.set_pmv_input_parameters`), keeping that of the heating season.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the ACCIS, whose cooling season (``cooling_season_start`` and ``cooling_season_end`` of each
        zone: from 1 May to 30 September by default) is that of the schedules. The clothing insulation schedules of
        its People objects must be those that :func:`accim.sim.apmv.set_pmv_input_parameters` writes, with one value
        for the year or with one for each season and that cooling season. In a model with the setpoints of a hook
        (:mod:`accim.sim.comfort_hooks`), the hook must read the clothing insulation from the People objects (``clo``
        None).
    value : float
        The clothing insulation (clo). It warns outside 0 to 2 clo (ISO 7730:2025, section 4) and above 1.5 clo
        (ASHRAE 55-2020).

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, the model has not the ACCIS, a schedule is not one of those, or
        the model keeps the arguments of a hook that does not read the clothing insulation from the People objects or
        has a zone with several People objects.

    Usage
    -----
    Use as the modifier of the parameter ``clothing_insulation_cooling_season`` of the parameters types of the
    setpoints of a hook (``'set setpoints'``, ``'sun2026 setpoints'`` and ``'pmv hook setpoints'``).

    Examples
    --------
    change_clothing_insulation_cooling_season_all_zones(idf, 0.5)
    """
    _set_pmv_input(idf, 'clothing_insulation', value, 'cooling_season')


def change_activity_level_heating_season_all_zones(idf: besos.IDF_class, value: float):
    """Set the activity level of the heating season of all the People objects (the schedules ``Sch_Act_<people>`` of
    :func:`accim.sim.apmv.set_pmv_input_parameters`), keeping that of the cooling season.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the ACCIS, whose cooling season (``cooling_season_start`` and ``cooling_season_end`` of each
        zone: from 1 May to 30 September by default) is that of the schedules. The activity level schedules of its
        People objects must be those that :func:`accim.sim.apmv.set_pmv_input_parameters` writes, with one value for
        the year or with one for each season and that cooling season. In a model with the setpoints of a hook
        (:mod:`accim.sim.comfort_hooks`), the hook must read the metabolic rate from the People objects (``met``
        None).
    value : float
        The activity level (W/person, as in EnergyPlus). It warns outside 82.8 to 417.6 W/person: the metabolic rates
        of 46 to 232 W/m² (0.8 to 4 met) of ISO 7730:2025 (section 4), with a body surface area of 1.8 m².

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, the model has not the ACCIS, a schedule is not one of those, or
        the model keeps the arguments of a hook that does not read the metabolic rate from the People objects or has a
        zone with several People objects.

    Usage
    -----
    Use as the modifier of the parameter ``activity_level_heating_season`` of the parameters types of the setpoints of
    a hook (``'set setpoints'``, ``'sun2026 setpoints'``, ``'athb setpoints'`` and ``'pmv hook setpoints'``).

    Examples
    --------
    change_activity_level_heating_season_all_zones(idf, 126)
    """
    _set_pmv_input(idf, 'activity_level', value, 'heating_season')


def change_activity_level_cooling_season_all_zones(idf: besos.IDF_class, value: float):
    """Set the activity level of the cooling season of all the People objects (the schedules ``Sch_Act_<people>`` of
    :func:`accim.sim.apmv.set_pmv_input_parameters`), keeping that of the heating season.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the ACCIS, whose cooling season (``cooling_season_start`` and ``cooling_season_end`` of each
        zone: from 1 May to 30 September by default) is that of the schedules. The activity level schedules of its
        People objects must be those that :func:`accim.sim.apmv.set_pmv_input_parameters` writes, with one value for
        the year or with one for each season and that cooling season. In a model with the setpoints of a hook
        (:mod:`accim.sim.comfort_hooks`), the hook must read the metabolic rate from the People objects (``met``
        None).
    value : float
        The activity level (W/person, as in EnergyPlus). It warns outside 82.8 to 417.6 W/person: the metabolic rates
        of 46 to 232 W/m² (0.8 to 4 met) of ISO 7730:2025 (section 4), with a body surface area of 1.8 m².

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, the model has not the ACCIS, a schedule is not one of those, or
        the model keeps the arguments of a hook that does not read the metabolic rate from the People objects or has a
        zone with several People objects.

    Usage
    -----
    Use as the modifier of the parameter ``activity_level_cooling_season`` of the parameters types of the setpoints of
    a hook (``'set setpoints'``, ``'sun2026 setpoints'``, ``'athb setpoints'`` and ``'pmv hook setpoints'``).

    Examples
    --------
    change_activity_level_cooling_season_all_zones(idf, 126)
    """
    _set_pmv_input(idf, 'activity_level', value, 'cooling_season')


def change_air_velocity_heating_season_all_zones(idf: besos.IDF_class, value: float):
    """Set the air velocity of the heating season of all the People objects (the schedules ``Sch_Vel_<people>`` of
    :func:`accim.sim.apmv.set_pmv_input_parameters`), keeping that of the cooling season.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the ACCIS, whose cooling season (``cooling_season_start`` and ``cooling_season_end`` of each
        zone: from 1 May to 30 September by default) is that of the schedules. The air velocity schedules of its
        People objects must be those that :func:`accim.sim.apmv.set_pmv_input_parameters` writes, with one value for
        the year or with one for each season and that cooling season. In a model with the setpoints of a hook
        (:mod:`accim.sim.comfort_hooks`), the hook must read the air speed from the People objects (``air_speed``
        None).
    value : float
        The air velocity (m/s). It warns outside 0 to 1 m/s (ISO 7730:2025, section 4).

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, the model has not the ACCIS, a schedule is not one of those, or
        the model keeps the arguments of a hook that does not read the air speed from the People objects or has a zone
        with several People objects.

    Usage
    -----
    Use as the modifier of the parameter ``air_velocity_heating_season`` of the parameters types of the setpoints of a
    hook (``'set setpoints'``, ``'sun2026 setpoints'``, ``'athb setpoints'`` and ``'pmv hook setpoints'``).

    Examples
    --------
    change_air_velocity_heating_season_all_zones(idf, 0.2)
    """
    _set_pmv_input(idf, 'air_velocity', value, 'heating_season')


def change_air_velocity_cooling_season_all_zones(idf: besos.IDF_class, value: float):
    """Set the air velocity of the cooling season of all the People objects (the schedules ``Sch_Vel_<people>`` of
    :func:`accim.sim.apmv.set_pmv_input_parameters`), keeping that of the heating season.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the ACCIS, whose cooling season (``cooling_season_start`` and ``cooling_season_end`` of each
        zone: from 1 May to 30 September by default) is that of the schedules. The air velocity schedules of its
        People objects must be those that :func:`accim.sim.apmv.set_pmv_input_parameters` writes, with one value for
        the year or with one for each season and that cooling season. In a model with the setpoints of a hook
        (:mod:`accim.sim.comfort_hooks`), the hook must read the air speed from the People objects (``air_speed``
        None).
    value : float
        The air velocity (m/s). It warns outside 0 to 1 m/s (ISO 7730:2025, section 4).

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, the model has not the ACCIS, a schedule is not one of those, or
        the model keeps the arguments of a hook that does not read the air speed from the People objects or has a zone
        with several People objects.

    Usage
    -----
    Use as the modifier of the parameter ``air_velocity_cooling_season`` of the parameters types of the setpoints of a
    hook (``'set setpoints'``, ``'sun2026 setpoints'``, ``'athb setpoints'`` and ``'pmv hook setpoints'``).

    Examples
    --------
    change_air_velocity_cooling_season_all_zones(idf, 0.2)
    """
    _set_pmv_input(idf, 'air_velocity', value, 'cooling_season')


def _set_mixed_mode_input(idf, argument: str, value) -> None:
    """Set an input of the mixed mode of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`) in all the
    zones of a model that have it, with :func:`accim.sim.pmv_mixed_mode.set_mixed_mode_inputs`, which writes the EMS
    programs of the mixed mode again.

    A model with the setpoints of an index derived from the PMV and without the mixed mode gets it first, with the
    defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`), whatever the argument and its value
    are: the model that a modifier leaves does not depend on whether the model had the mixed mode.

    The inputs can be set in any order, as the parameters of a simulation come: an argument of the changeover other
    than ``changeover_temp_diff`` waits for it in the zones without the changeover, and a temperature difference of the
    opening factor is not checked against the other one of the zones.

    The numbers of numpy (``numpy.float64``, ``numpy.int64``, ``numpy.bool_``..., as the plans of the simulations have
    them) are made numbers of Python.

    :param argument: The argument of the mixed mode (one of those of :data:`accim.sim.pmv_mixed_mode.INPUTS`).
    :raises ValueError: Before changing the model, if the value is not valid for the argument
        (:func:`accim.sim.pmv_mixed_mode.check_arguments`), or is None (which keeps the input in
        ``set_mixed_mode_inputs``, and is not a value of a parameter). Those of the functions of the mixed mode are
        let through, and leave the model as it was: a model without the setpoints of an index, or with the ACCIS in
        mixed mode, or whose windows the EMS cannot open.
    """
    from accim.sim.pmv_mixed_mode import add_mixed_mode, check_arguments, has_mixed_mode, set_mixed_mode_inputs

    item = getattr(value, 'item', None)
    if callable(item):
        value = item()
    if value is None:
        raise ValueError(f"{argument} must be {'True or False' if argument == 'mixed_mode' else 'a number'}, not None.")
    check_arguments({argument: value})
    if not has_mixed_mode(idf):
        add_mixed_mode(idf, verbose=False)
    set_mixed_mode_inputs(idf, **{argument: value})


def change_pmv_mixed_mode_all_zones(idf: besos.IDF_class, value: int):
    """Set whether the zones are in mixed mode with the setpoints based on the PMV (``mixed_mode``, the inputs
    ``mixed_mode_<zone>`` of :mod:`accim.sim.pmv_mixed_mode`), in all the zones whose windows the EMS opens.

    With 1, the EMS opens and closes the windows of the occupied zones, whose thermostats have no setpoints (neither
    heating nor cooling) while their windows have an opening. With 0, the EMS keeps them closed, so the zones are
    air-conditioned only, as with HVAC mode 0 of the ACCIS. The model with 0 is prepared for the mixed mode (it has its
    EMS programs, with which 1 opens the windows again): it is not the model without the mixed mode
    (``mixed_mode=False`` in the function of the setpoints), whose windows keep the control of the model and can be
    open while the HVAC system works.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV (:func:`accim.sim.apmv.apply_apmv_setpoints`,
        :func:`accim.sim.apmv.apply_epmv_setpoints` or :func:`accim.sim.apmv.apply_pmv_setpoints`). A model without
        the mixed mode gets it first, with the defaults of its arguments
        (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`), also with 0: the model with each value is the same one
        whether it had the mixed mode or not.
    value : int
        1 (or True) for mixed mode, or 0 (or False) for the windows closed.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is another one, or the model cannot have the mixed mode: it has no setpoints of an index derived
        from the PMV, it has the ACCIS in mixed mode, or the EMS cannot open its windows.

    Usage
    -----
    Use as the modifier of the parameter ``pmv_mixed_mode`` of the parameters types ``'apmv setpoints'`` and
    ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_mixed_mode_all_zones(idf, 1)
    """
    _set_mixed_mode_input(idf, 'mixed_mode', value)


def change_pmv_ventilation_setpoint_offset_all_zones(idf: besos.IDF_class, value: float):
    """Set the offset of the ventilation setpoint of the mixed mode of the setpoints based on the PMV
    (``ventilation_setpoint_offset``, the inputs ``vent_sp_offset_<zone>`` of :mod:`accim.sim.pmv_mixed_mode`) of all
    the zones in mixed mode: what is added to the middle of the heating and cooling setpoints of the index (with their
    tolerances) for the ventilation setpoint, above which the windows open.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`).
    value : float
        The offset, on the scale of the index (not K, as that of the ACCIS), of any sign; 0 by default.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_ventilation_setpoint_offset`` of the parameters types
    ``'apmv setpoints'`` and ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_ventilation_setpoint_offset_all_zones(idf, 0.1)
    """
    _set_mixed_mode_input(idf, 'ventilation_setpoint_offset', value)


def change_pmv_min_outdoor_temp_all_zones(idf: besos.IDF_class, value: float):
    """Set the outdoor air temperature at or below which the windows stay closed, of the mixed mode of the setpoints
    based on the PMV (``min_outdoor_temp``, the inputs ``min_outdoor_temp_<zone>`` of
    :mod:`accim.sim.pmv_mixed_mode`), of all the zones in mixed mode.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`).
    value : float
        The temperature (°C), of any sign; -50 by default, which is no limit.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_min_outdoor_temp`` of the parameters types ``'apmv setpoints'`` and
    ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_min_outdoor_temp_all_zones(idf, 12)
    """
    _set_mixed_mode_input(idf, 'min_outdoor_temp', value)


def change_pmv_max_wind_speed_all_zones(idf: besos.IDF_class, value: float):
    """Set the wind speed above which the windows stay closed, of the mixed mode of the setpoints based on the PMV
    (``max_wind_speed``, the inputs ``max_wind_speed_<zone>`` of :mod:`accim.sim.pmv_mixed_mode`), of all the zones in
    mixed mode.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`).
    value : float
        The wind speed (m/s), 0 or more; 50 by default, which is no limit.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_max_wind_speed`` of the parameters types ``'apmv setpoints'`` and
    ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_max_wind_speed_all_zones(idf, 6)
    """
    _set_mixed_mode_input(idf, 'max_wind_speed', value)


def change_pmv_opening_factor_max_temp_diff_all_zones(idf: besos.IDF_class, value: float):
    """Set the difference between the temperatures of a zone and of the outdoor air from which its windows open by the
    minimum opening factor, of the mixed mode of the setpoints based on the PMV (``opening_factor_max_temp_diff``, the
    inputs ``vof_max_temp_diff_<zone>`` of :mod:`accim.sim.pmv_mixed_mode`), of all the zones in mixed mode.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`).
    value : float
        The difference (K), 0 or more; 6 by default. It is not checked against ``opening_factor_min_temp_diff`` of the
        zones, which another parameter of the simulation can set before or after this one: with this difference below
        that one, the opening factor is a step at this one (the windows open fully below it, and by the minimum opening
        factor from it).

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_opening_factor_max_temp_diff`` of the parameters types
    ``'apmv setpoints'`` and ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_opening_factor_max_temp_diff_all_zones(idf, 8)
    """
    _set_mixed_mode_input(idf, 'opening_factor_max_temp_diff', value)


def change_pmv_opening_factor_min_temp_diff_all_zones(idf: besos.IDF_class, value: float):
    """Set the difference between the temperatures of a zone and of the outdoor air up to which its windows open fully,
    of the mixed mode of the setpoints based on the PMV (``opening_factor_min_temp_diff``, the inputs
    ``vof_min_temp_diff_<zone>`` of :mod:`accim.sim.pmv_mixed_mode`), of all the zones in mixed mode.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`).
    value : float
        The difference (K), 0 or more; 1 by default. It is not checked against ``opening_factor_max_temp_diff`` of the
        zones, which another parameter of the simulation can set before or after this one: with this difference above
        that one, the opening factor is a step at that one (the windows open fully below it, and by the minimum opening
        factor from it), and this one has no effect.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_opening_factor_min_temp_diff`` of the parameters types
    ``'apmv setpoints'`` and ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_opening_factor_min_temp_diff_all_zones(idf, 2)
    """
    _set_mixed_mode_input(idf, 'opening_factor_min_temp_diff', value)


def change_pmv_min_opening_factor_all_zones(idf: besos.IDF_class, value: float):
    """Set the opening factor of the windows from the difference ``opening_factor_max_temp_diff`` between the
    temperatures of their zone and of the outdoor air, of the mixed mode of the setpoints based on the PMV
    (``min_opening_factor``, the inputs ``vof_min_<zone>`` of :mod:`accim.sim.pmv_mixed_mode`), of all the zones in
    mixed mode.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`).
    value : float
        The opening factor, between 0 and 1 (0.25 by default): 1 opens the windows fully in every case, and with 0
        they are shut from that difference.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number between 0 and 1, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_min_opening_factor`` of the parameters types ``'apmv setpoints'`` and
    ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_min_opening_factor_all_zones(idf, 0.5)
    """
    _set_mixed_mode_input(idf, 'min_opening_factor', value)


def change_pmv_changeover_temp_diff_all_zones(idf: besos.IDF_class, value: float):
    """Set the difference between the temperatures of a zone and of the outdoor air from which its windows take over
    from its cooling coil, of the changeover from the cooling to the windows of the mixed mode of the setpoints based
    on the PMV (``changeover_temp_diff``, the inputs ``changeover_temp_diff_<zone>`` of
    :mod:`accim.sim.pmv_mixed_mode`), of all the zones in mixed mode. It gives the changeover to the zones without it,
    with the inputs of its other arguments that wait in them (the other parameters of the changeover, if they came
    before this one) and the defaults of the rest; the zones that have it keep theirs.

    With it, the windows of a zone also open when its coil cooled in the previous timestep (and did not heat) and the
    outdoor air is cooler than the zone by this difference or more, with the other conditions of the windows, and the
    cooling stops. No value takes the changeover away from a model: a difference that the outdoor air never reaches
    (100, say) leaves the windows as without it.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`).
    value : float
        The difference (K), 0 or more.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_changeover_temp_diff`` of the parameters types ``'apmv setpoints'`` and
    ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_changeover_temp_diff_all_zones(idf, 2)
    """
    _set_mixed_mode_input(idf, 'changeover_temp_diff', value)


def change_pmv_changeover_lock_time_all_zones(idf: besos.IDF_class, value: float):
    """Set the time without another changeover after the open windows of a zone close because its index reaches its
    cooling setpoint, of the changeover from the cooling to the windows of the mixed mode of the setpoints based on the
    PMV (``changeover_lock_time``, the inputs ``changeover_lock_time_<zone>`` of :mod:`accim.sim.pmv_mixed_mode`), of
    all the zones in mixed mode.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`). In the zones without the
        changeover, the input waits for the parameter ``pmv_changeover_temp_diff``, which can come before or after this
        one: without it they have no changeover, and this parameter has no effect.
    value : float
        The time (minutes), 0 or more (0 for no lock; 60 by default). The EMS rounds it to whole timesteps.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_changeover_lock_time`` of the parameters types ``'apmv setpoints'`` and
    ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_changeover_lock_time_all_zones(idf, 30)
    """
    _set_mixed_mode_input(idf, 'changeover_lock_time', value)


def change_pmv_changeover_trial_time_all_zones(idf: besos.IDF_class, value: float):
    """Set the time after a changeover in which the windows of a zone stay open with its index up to the tolerance of
    the trial above its cooling setpoint, of the changeover from the cooling to the windows of the mixed mode of the
    setpoints based on the PMV (``changeover_trial_time``, the inputs ``changeover_trial_time_<zone>`` of
    :mod:`accim.sim.pmv_mixed_mode`), of all the zones in mixed mode.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`). In the zones without the
        changeover, the input waits for the parameter ``pmv_changeover_temp_diff``, which can come before or after this
        one: without it they have no changeover, and this parameter has no effect.
    value : float
        The time (minutes), 0 or more; 20 by default. The EMS rounds it to whole timesteps.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_changeover_trial_time`` of the parameters types ``'apmv setpoints'``
    and ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_changeover_trial_time_all_zones(idf, 30)
    """
    _set_mixed_mode_input(idf, 'changeover_trial_time', value)


def change_pmv_changeover_trial_tolerance_all_zones(idf: besos.IDF_class, value: float):
    """Set how far above its cooling setpoint the index of a zone can be for a changeover to be tried, and during its
    trial, of the changeover from the cooling to the windows of the mixed mode of the setpoints based on the PMV
    (``changeover_trial_tolerance``, the inputs ``changeover_trial_tol_<zone>`` of :mod:`accim.sim.pmv_mixed_mode`), of
    all the zones in mixed mode.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`). In the zones without the
        changeover, the input waits for the parameter ``pmv_changeover_temp_diff``, which can come before or after this
        one: without it they have no changeover, and this parameter has no effect.
    value : float
        The tolerance, on the scale of the index (not K, as that of the ACCIS), 0 or more; 0.1 by default.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_changeover_trial_tolerance`` of the parameters types
    ``'apmv setpoints'`` and ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_changeover_trial_tolerance_all_zones(idf, 0.05)
    """
    _set_mixed_mode_input(idf, 'changeover_trial_tolerance', value)


def change_pmv_changeover_max_air_changes_all_zones(idf: besos.IDF_class, value: float):
    """Set the air changes per hour of outdoor air that must be able to take the load that the coil of a zone had in
    the previous timestep for a changeover to be tried, of the changeover from the cooling to the windows of the mixed
    mode of the setpoints based on the PMV (``changeover_max_air_changes``, the inputs ``changeover_max_ach_<zone>`` of
    :mod:`accim.sim.pmv_mixed_mode`), of all the zones in mixed mode.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of an index derived from the PMV. A model without the mixed mode gets it first,
        with the defaults of its arguments (:func:`accim.sim.pmv_mixed_mode.add_mixed_mode`). In the zones without the
        changeover, the input waits for the parameter ``pmv_changeover_temp_diff``, which can come before or after this
        one: without it they have no changeover, and this parameter has no effect.
    value : float
        The air changes per hour, 0 or more; 0, the default, for no condition.

    Returns
    -------
    None
        The IDF is modified in place.

    Raises
    ------
    ValueError
        If the value is not a number of at least 0, or the model cannot have the mixed mode (see
        :func:`change_pmv_mixed_mode_all_zones`).

    Usage
    -----
    Use as the modifier of the parameter ``pmv_changeover_max_air_changes`` of the parameters types
    ``'apmv setpoints'`` and ``'epmv setpoints'``.

    Examples
    --------
    change_pmv_changeover_max_air_changes_all_zones(idf, 10)
    """
    _set_mixed_mode_input(idf, 'changeover_max_air_changes', value)
