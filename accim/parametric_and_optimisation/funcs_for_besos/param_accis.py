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

"""ACCIS parameter-modifier helpers used by BESOS problem definitions.

This module provides:

- IDF EMS line modifiers (``modify_*``), which set an argument of the ACCIS in all the zones of a model (in the
  programs ``SetInputData_<zone>``, or in the programs of the models of earlier versions of accim), and
- utilities to validate/drop invalid combinations for ACCIS parameters.

Usage
-----
The simulations of a study call the function of each parameter with its value. The functions change the model in place.

Examples
--------
modify_ComfStand(idf, 2)
modify_CAT(idf, 80)
modify_HVACmode(idf, 2)
"""

import collections
import dataclasses
import functools
import itertools
import numbers
import re
import warnings
from types import SimpleNamespace

import besos.IDF_class
import pandas as pd

from accim._deprecation import deprecated_alias
from accim._stack_level import find_stack_level
from accim.sim.arguments import (MAX_SETPOINT_ACCURACY, _of_zone, check_custom_limits, check_opening_factor,
                                 check_outdoor_limits, check_regime_limits, has_regime_always)
from accim.sim.ems.drift_limiter import DEFAULTS as DRIFT_DEFAULTS, DRIFT_MODES, check_window_width
from accim.sim.ems.inputs import (INPUT_VARIABLES, input_programs, input_values, read_inputs, remove_inputs,
                                  set_inputs, zone_comfort_standards)
from accim.sim.ems.programs import add_comfort_standard_code, get_program_lines, set_program_lines
from accim.sim.ems.setpoint_limits import check_setpoint_limits, set_setpoint_limits_code
from accim.sim.ems.static_setpoints import (
    ARGUMENTS as STATIC_ARGUMENTS,
    COMFORT_STANDARDS as STATIC_COMFORT_STANDARDS,
    DEFAULTS as STATIC_DEFAULTS,
    INPUTS as STATIC_INPUTS,
    check_static_setpoints,
    check_thermostat_setpoints,
    has_static_setpoints,
)

#: The program, line and variable of each input of the ACCIS in the models of earlier versions of accim, which have
#: one program SetInputData for all the zones and other inputs in SetAST, ApplyCAT, SetAppLimits and
#: SetVOFinputData: {EMS variable of SetInputData_<zone>: (program, line number, variable of the line)}.
_EARLIER_VERSION_LINES = {
    'ComfStand': ('SetInputData', 1, 'ComfStand'),
    'CAT': ('SetInputData', 2, 'CAT'),
    'ComfMod': ('SetInputData', 3, 'ComfMod'),
    'HVACmode': ('SetInputData', 4, 'HVACmode'),
    'VentCtrl': ('SetInputData', 5, 'VentCtrl'),
    'VSToffset': ('SetInputData', 6, 'VSToffset'),
    'MinOToffset': ('SetInputData', 7, 'MinOToffset'),
    'MaxWindSpeed': ('SetInputData', 8, 'MaxWindSpeed'),
    'ACSTtol': ('SetInputData', 9, 'ACSTtol'),
    'AHSTtol': ('SetInputData', 10, 'AHSTtol'),
    'CoolSeasonStart': ('SetInputData', 11, 'CoolSeasonStart'),
    'CoolSeasonEnd': ('SetInputData', 12, 'CoolSeasonEnd'),
    'SetpointAcc': ('SetAST', 1, 'SetpointAcc'),
    'm': ('SetAST', 2, 'm'),
    'n': ('SetAST', 3, 'n'),
    'CATcoolOffset': ('ApplyCAT', 1, 'CATcoolOffset'),
    'CATheatOffset': ('ApplyCAT', 2, 'CATheatOffset'),
    'CustAST_ACSToffset': ('ApplyCAT', 4, 'ACSToffset'),
    'CustAST_AHSToffset': ('ApplyCAT', 5, 'AHSToffset'),
    'CustAST_ACSTaul': ('SetAppLimits', 2, 'ACSTaul'),
    'CustAST_ACSTall': ('SetAppLimits', 3, 'ACSTall'),
    'CustAST_AHSTaul': ('SetAppLimits', 4, 'AHSTaul'),
    'CustAST_AHSTall': ('SetAppLimits', 5, 'AHSTall'),
    'MaxTempDiffVOF': ('SetVOFinputData', 1, 'MaxTempDiffVOF'),
    'MinTempDiffVOF': ('SetVOFinputData', 2, 'MinTempDiffVOF'),
    'MultiplierVOF': ('SetVOFinputData', 3, 'MultiplierVOF'),
}
#: The coefficients of the custom comfort model: their parameter names -> (their EMS variables in the programs
#: SetInputData_<zone>, their names in the arguments that accim.utils.get_accim_args reads from the models of
#: earlier versions of accim)
CUSTOM_MODEL_VARIABLES = {
    'custom_slope': ('m', 'm'),
    'custom_intercept': ('n', 'n'),
    'custom_cooling_offset': ('CustAST_ACSToffset', 'ACSToffset'),
    'custom_heating_offset': ('CustAST_AHSToffset', 'AHSToffset'),
    'custom_cooling_upper_limit': ('CustAST_ACSTaul', 'ACSTaul'),
    'custom_cooling_lower_limit': ('CustAST_ACSTall', 'ACSTall'),
    'custom_heating_upper_limit': ('CustAST_AHSTaul', 'AHSTaul'),
    'custom_heating_lower_limit': ('CustAST_AHSTall', 'AHSTall'),
}
_OPENING_FACTOR = ('opening_factor_max_temp_diff', 'opening_factor_min_temp_diff', 'min_opening_factor')
#: The parameters whose values have to agree with each other in each simulation (:func:`check_setpoint_pairs`), and the
#: one of their options that agrees least with the others: :func:`drop_invalid_param_combinations` needs all those of an
#: item, but for the tolerance of the limits of the setpoints and of the static ones (:func:`_values_that_agree_least`).
#: The limits of the custom model and of its regimes are in :func:`warn_of_pairs`
_PAIRS_OF_PARAMETERS = (
    {'opening_factor_min_temp_diff': max, 'opening_factor_max_temp_diff': min},
    {'heating_setpoint_minimum': max, 'cooling_setpoint_maximum': min, 'setpoint_tolerance': max},
    {'static_heating_setpoint': max, 'static_cooling_setpoint': min, 'setpoint_tolerance': max},
    # (of the modes of the limiter of the drift, the window is the last one)
    {'drift_mode': max, 'setpoint_tolerance': max, 'delta_heat': min, 'delta_cool': min},
)
#: The attribute of the model of a simulation with the inputs of the ventilation that the parameters of the study have
#: given, and the values that its zones had before, ``{EMS variable: {zone: value}}``
#: (:func:`accim.parametric_and_optimisation.params_dicts.study_modifier`): what the zones get with another HVAC mode
#: depends on the values of the model, and does not replace those of the study (:func:`modify_HVACmode`)
_GIVEN_BY_THE_STUDY = '_accim_given_by_the_study'
_CATEGORY_OFFSETS = ('category_cooling_offset', 'category_heating_offset')
#: The parameters that change nothing with some values of others, ``({parameter: its values}, those that change
#: nothing)``: a full set would simulate the same model once for each of their values, so
#: :func:`drop_invalid_param_combinations` keeps one of the rows that only differ in them. ``'not'`` before the values
#: means any other value. Checked on 2026-12-29 with short simulations of two sample models (with calculated and with
#: scheduled natural ventilation): only the EMS outputs that repeat those arguments change, such as the ventilation
#: setpoint. What the setpoints depend on, also with the EMS code of all the comfort standards
_CHANGE_NOTHING = (
    # The setpoints of ESP CTE depend neither on the category nor on the comfort mode, those of INT ISO7730 not on the
    # comfort mode, and those of the custom model not on the category
    ({'comfort_standard': (0,)}, ('category', 'comfort_mode')),
    ({'comfort_standard': (22,)}, ('comfort_mode',)),
    ({'comfort_standard': (99,)}, ('category',)),
    # The offsets of the category are in the adaptive setpoints only, and those of CHN GB/T 50785 and CHN Yang (4, 5 and
    # 6) do not have them
    ({'comfort_standard': (0, 4, 5, 6, 22)}, _CATEGORY_OFFSETS),
    ({'comfort_mode': (0, 0.1, 0.2, 0.3, 0.4, 0.5)}, _CATEGORY_OFFSETS),
    # The comfort standards of Mexico and JPN Aqilah 2025 have the same static setpoints for both categories
    ({'comfort_standard': (17, 18, 19, 20, 23), 'comfort_mode': (0,)}, ('category',)),
    # The static setpoints of the arguments are those of JPN Aqilah 2025 in comfort modes 0 and 1 (and of INT Sun2026
    # SET)
    ({'comfort_standard': ('not', *sorted(STATIC_COMFORT_STANDARDS))}, STATIC_ARGUMENTS),
    ({'comfort_standard': (23,), 'comfort_mode': (2, 3)}, STATIC_ARGUMENTS),
    # Full air-conditioning: the windows are closed
    ({'hvac_mode': (0,)}, ('ventilation_control', 'ventilation_setpoint_offset', 'min_outdoor_temp_offset',
                           'max_wind_speed', *_OPENING_FACTOR, 'mixed_mode_control', 'hvac_off_with_windows_open')),
    # Natural ventilation: the HVAC system is off. With ventilation_control 1, the windows open above the cooling
    # setpoint
    ({'hvac_mode': (1,)}, ('mixed_mode_control', 'hvac_off_with_windows_open')),
    ({'hvac_mode': (1,), 'ventilation_control': (1,)}, ('ventilation_setpoint_offset',)),
    # Mixed mode: the windows open in full (0 and 1), or with the opening that the EMS calculates (4)
    ({'hvac_mode': (2,), 'ventilation_control': (0, 1, 4)}, _OPENING_FACTOR),
    # mixed_mode_control='rule' turns the HVAC system off while the windows are open by itself
    ({'mixed_mode_control': (1,)}, ('hvac_off_with_windows_open',)),
    # The limiter of the drift: none, 'rate' and 'window'
    ({'drift_mode': (0,)}, ('max_drift_rate', 'alpha_indoor', 'delta_cool', 'delta_heat', 'initial_T_rm_in')),
    ({'drift_mode': (1,)}, ('delta_cool', 'delta_heat')),
    ({'drift_mode': (2,)}, ('max_drift_rate',)),
)


def _change_nothing(value) -> dict:
    """The parameters that change nothing with the values of the others (:data:`_CHANGE_NOTHING`), with the values that
    make it so: ``{'comfort_mode': 'comfort_standard 22'}``.

    :param value: A function that gives the value of a parameter, or raises a KeyError if it is not known.
    """
    found = {}
    for conditions, names in _CHANGE_NOTHING:
        try:
            if not all(_is_one_of(name, value(name), values) for name, values in conditions.items()):
                continue
        except KeyError:
            continue
        what = ' and '.join(_values_text(name, values) for name, values in conditions.items())
        for name in names:
            found.setdefault(name, what)
    return found


def _is_one_of(name: str, value, values) -> bool:
    """Whether the value of a parameter is one of some values of :data:`_CHANGE_NOTHING` (or, after 'not', is not)."""
    if isinstance(value, str):
        try:
            # The names of the modes ('rule', 'window'...)
            [value] = option_numbers(name, [value])
        except ValueError:
            return False
    if values[0] == 'not':
        return _option_of(value, values[1:]) is None
    return _option_of(value, values) is not None


def _value_text(value) -> str:
    """The text of a value of a parameter in the messages: '4' for 4.0."""
    return f'{value:g}' if isinstance(value, numbers.Real) else repr(value)


def _values_text(name: str, values) -> str:
    """The text of a condition of :data:`_CHANGE_NOTHING`: 'ventilation_control 0, 1 or 4'."""
    negated = values[0] == 'not'
    *others, last = [str(value) for value in (values[1:] if negated else values)]
    text = f"{', '.join(others)} {'and' if negated else 'or'} {last}" if others else last
    return f'{name} other than {text}' if negated else f'{name} {text}'


def _check_hook_standard(idf, value) -> None:
    """Refuse to give a comfort standard whose setpoints a hook sets (24, INT Sun2026 SET:
    :data:`accim.sim.standards.HOOK_COMFORT_STANDARDS`) to a model whose zones do not have it: it needs the objects of
    the hook and of the feedback of the EMS, which changing the comfort standard does not add (since 2026-12-10; before,
    the zones got a comfort standard without EMS code, and EnergyPlus stopped at the first timestep).

    :raises ValueError: If ``value`` is such a comfort standard and a zone of the model has another one.
    """
    from accim.sim.standards import hook_comfort_standard_error

    reason = hook_comfort_standard_error(value)
    if reason is None:
        return
    zone_programs = input_programs(idf)
    if zone_programs and all(read_inputs(program).get('ComfStand') == value for program in zone_programs.values()):
        return
    raise ValueError(f"The parameter of the comfort standard cannot give comfort standard {value} to a model: {reason} "
                     f"(in the parametric module, with the parameters type 'sun2026 setpoints').")


def _check_hook_standard_input(idf, parameter: str, variable: str, value) -> None:
    """Refuse to change the category or the comfort mode of the zones of a comfort standard whose setpoints a hook
    sets (24, INT Sun2026 SET, in the output IDFs of AddAccis with it): they are those of the hook, which the inputs
    of the zones only repeat.

    :raises ValueError: If a zone of such a comfort standard would get another value.
    """
    from accim.sim.standards import COMFORT_STANDARDS, HOOK_COMFORT_STANDARDS

    for zone, program in input_programs(idf).items():
        current = read_inputs(program)
        standard = current.get('ComfStand')
        if standard in HOOK_COMFORT_STANDARDS and current.get(variable) != value:
            raise ValueError(f'The parameter {parameter} cannot change the {parameter.replace("_", " ")} of the zone '
                             f'{zone}, of comfort standard {standard} ({COMFORT_STANDARDS[standard].title}): it is '
                             f'that of its hook, which accim.sim.comfort_hooks.modify_set_setpoints changes.')


def _zone_programs(idf) -> dict:
    """The programs SetInputData_<zone> of a model that a parameter is about to change, by the names of the zones in
    the EMS objects (none in the models of accim 0.x).

    :raises ValueError: If the model has the changeover of a development version of accim
        (:func:`accim.sim.ems.mixed_mode_control.check_no_changeover`).
    """
    from accim.sim.ems.mixed_mode_control import check_no_changeover

    check_no_changeover(idf)
    return input_programs(idf)


def _set_inputs(idf, values: dict, of_study: bool = False) -> None:
    """Set some inputs of the ACCIS ({EMS variable: value}) in all the zones of a model: in its programs
    SetInputData_<zone> or, in the models of earlier versions of accim, in the lines where they are.

    :param of_study: True to keep in the model the values that its zones had: a parameter of a study gives the new ones
        (:data:`_GIVEN_BY_THE_STUDY`).
    :raises ValueError: If the model does not have one of these inputs (those of the venting opening factor without
        natural ventilation, for instance), or has the changeover of a development version of accim.
    """
    zone_programs = _zone_programs(idf)
    if of_study:
        given = getattr(idf, _GIVEN_BY_THE_STUDY, {})
        before = {zone: read_inputs(program) for zone, program in zone_programs.items()}
        for variable in values:
            given.setdefault(variable, {zone: inputs.get(variable) for zone, inputs in before.items()})
        setattr(idf, _GIVEN_BY_THE_STUDY, given)
    if zone_programs:
        missing = set(values)
        for program in zone_programs.values():
            missing &= set(set_inputs(program, values))
        if missing:
            raise ValueError(f'The ACCIS of the model has no inputs {sorted(missing)} (the models without natural '
                             f'ventilation have no inputs of the venting opening factor).')
        return
    programs = {p.Name: p for p in idf.idfobjects['EnergyManagementSystem:Program']}
    for variable, value in values.items():
        name, line, written = _EARLIER_VERSION_LINES[variable]
        if name not in programs:
            raise ValueError(f'The model has no EMS program {name}, which sets {variable} in the models of earlier '
                             f'versions of accim.')
        setattr(programs[name], f'Program_Line_{line}', f'set {written} = {value}')


def has_accis(idf) -> bool:
    """Whether a model has the ACCIS already, with the programs SetInputData_<zone> of accim 1.0.0 or later (an output
    IDF of :class:`accim.sim.accis.AddAccis`, or a model of :func:`accim.sim.accis.add_accis_to_idf`)."""
    return bool(input_programs(idf))


def set_default_arguments(idf) -> None:
    """Give all the zones of a model of :func:`accim.sim.accis.add_accis_to_idf` the defaults of
    :class:`accim.sim.accis.AddAccis` for the arguments in which both differ: a tolerance of the setpoints of 0.1 K
    (instead of 0.25 K), a minimum outdoor temperature offset of 50 K (instead of 7 K), a maximum wind speed of 50
    m/s (instead of 6 m/s) and, in mixed mode, the automatic opening of the windows (``ventilation_control`` 4 instead
    of 0, since 2026-12-31). The simulations of the parametric module call it with the models to which they add the
    ACCIS (since 2026-12-29), so that the arguments that a study does not vary are those of the output IDFs.

    Two differences stay. The coefficients of the custom model are those of ASHRAE 55 with 80 % acceptability, and not
    the zeros of ``AddAccis``, with which the heating setpoint is that of the cooling one and EnergyPlus stops. And
    the comfort standard (1), the category (1), the comfort mode (2) and the HVAC mode (2) are those of
    ``add_accis_to_idf``, since ``AddAccis`` has no defaults for them: it asks.
    """
    from accim.sim.accis import INITIAL_ARGUMENTS
    from accim.sim.ems.auto_opening import AUTOMATIC_OPENING

    modify_ASTtol(idf, INITIAL_ARGUMENTS['setpoint_tolerance'])
    modify_MinOToffset(idf, INITIAL_ARGUMENTS['min_outdoor_temp_offset'])
    modify_MaxWindSpeed(idf, INITIAL_ARGUMENTS['max_wind_speed'])
    if idf.getobject('EnergyManagementSystem:Program', 'SetVST') is not None:
        modify_VentCtrl(idf, AUTOMATIC_OPENING)


def get_custom_model_arguments(idf) -> dict:
    """The coefficients of the custom comfort model (comfort_standard 99) of a model, by their parameter names
    (``{'custom_slope': 0.31, 'custom_intercept': 17.8, 'custom_cooling_offset': 3.5...}``): those of its first
    zone, or those of the programs of the models of earlier versions of accim."""
    zone_programs = input_programs(idf)
    if zone_programs:
        values = read_inputs(next(iter(zone_programs.values())))
        return {name: values.get(variable, 0) for name, (variable, _) in CUSTOM_MODEL_VARIABLES.items()}
    from accim.utils import get_accim_args
    arguments = get_accim_args(idf).get('CustAST')
    if not isinstance(arguments, dict):
        return {name: 0 for name in CUSTOM_MODEL_VARIABLES}
    return {name: arguments.get(key, 0) for name, (_, key) in CUSTOM_MODEL_VARIABLES.items()}


def custom_model_zones(idf) -> set:
    """The zones of a model that have the custom comfort model (comfort_standard 99), by their names in the EMS objects
    ({''}, all of them, in the models of accim 0.x)."""
    return {zone for zone, inputs in _inputs_of_zones(idf).items() if inputs.get('ComfStand') == 99}


def give_custom_model(idf, own_zones=()) -> None:
    """Give the custom comfort model to all the zones of a model, as the studies of the parameters type 'accim custom
    model' do: comfort standard 99, comfort mode 3 and category 80. Its coefficients are 0, not set
    (:func:`custom_model_arguments_not_set`), but in the zones that keep theirs.

    :param own_zones: The zones that had the custom model before (:func:`custom_model_zones`).
    """
    modify_ComfStand(idf, 99)
    modify_ComfMod(idf, 3)
    modify_CAT(idf, 80)
    set_custom_model_arguments(idf, {zone: dict.fromkeys(CUSTOM_MODEL_VARIABLES, 0) for zone in _inputs_of_zones(idf)
                                     if zone not in own_zones})


def set_custom_model_arguments(idf, arguments: dict) -> None:
    """Set some coefficients of the custom comfort model in some zones of a model.

    :param arguments: The coefficients of each zone, by their parameter names, ``{zone: {'custom_slope': 0.31...}}``
        (those of ``''`` are those of all the zones of a model of accim 0.x).
    """
    zone_programs = _zone_programs(idf)
    for zone, given in arguments.items():
        values = {CUSTOM_MODEL_VARIABLES[name][0]: value for name, value in given.items()}
        if zone_programs:
            set_inputs(zone_programs[zone], values)
        else:
            _set_inputs(idf, values)


#: The coefficients of the custom comfort model that go together
_CUSTOM_MODEL_GROUPS = (
    ('custom_slope', 'custom_intercept'), ('custom_cooling_offset', 'custom_heating_offset'),
    ('custom_cooling_upper_limit', 'custom_cooling_lower_limit'),
    ('custom_heating_upper_limit', 'custom_heating_lower_limit'))


def custom_model_arguments_not_set(idf) -> dict:
    """The coefficients of the custom comfort model that each zone of a model does not have, by their parameter names,
    ``{zone: ['custom_slope', 'custom_intercept'...]}`` (all the zones of a model of accim 0.x are ``''``): the slope
    and the intercept, both offsets, or both limits of a setpoint, if the two are 0. One 0 is a value: a comfort
    temperature that does not depend on the outdoor one, or a lower limit of 0 °C."""
    not_set = {}
    for zone, inputs in _inputs_of_zones(idf).items():
        own = {name: inputs.get(variable) for name, (variable, _) in CUSTOM_MODEL_VARIABLES.items()}
        not_set[zone] = [name for group in _CUSTOM_MODEL_GROUPS if not any(own[name] for name in group)
                         for name in group]
    return not_set

# def modify_VSToffset(building, value):
#     import accim.sim.accis_single_idf_funcs as accis
#     accis.modifyAccis(
#         idf=building,
#         ComfStand=1,
#         CAT=3,
#         ComfMod=3,
#         # SetpointAcc=1000,
#         HVACmode=2,
#         VentCtrl=0,
#         CoolSeasonStart='01/02',
#         CoolSeasonEnd='01/03',
#         VSToffset=value,
#         # MinOToffset=50,
#         # MaxWindSpeed=50
#     )
#     return


def get_valid_param_combinations():
    """List the allowed `(category, comfort_mode)` options per `comfort_standard` value.

    `sampling_full_set` leaves out the other combinations, and the simulations of a plan of the user or of an
    optimisation with them are told before the first one (`check_combinations`): EnergyPlus cannot simulate most of
    them, since the EMS has no setpoints.

    Parameters
    ----------
    None
        This helper returns a static compatibility mapping.

    Returns
    -------
    dict
        Dictionary keyed by `comfort_standard` with two lists:
        `[valid_category_values, valid_comfort_mode_values]`.

    Usage
    -----
    Use this map to validate sampled parameter grids before simulation.

    Examples
    --------
    valid_map = get_valid_param_combinations()
    """

    # CS_CA_CM_list_dict = {
    #     0:{
    #         'name': '0 = ESP CTE',
    #         'CAT': ['n/a'],
    #         'ComfMod': ['n/a'],
    #     },
    #     0: {
    #         'name': ,
    #         'CAT': ,
    #         'ComfMod': ,
    #     },
    #
    # }
    #     '0 = ESP CTE': [, ],
    #     '1 = INT EN16798-1': [[1, 2, 3], [0, 1, 2, 3]],
    #     '2 = INT ASHRAE55': [[80, 90], [0, 1, 2, 3]],
    #     '3 = JPN Rijal': [[80, 90], [0, 1, 2, 3]],
    #     '4 = CHN GBT50785 Cold': [[1, 2], [3]],
    #     '5 = CHN GBT50785 HotMild': [[1, 2], [3]],
    #     '6 = CHN Yang': [[80, 90], [0, 1, 2, 3]],
    #     '7 = IND IMAC C NV': [[80, 85, 90], [0, 1, 2, 3]],
    #     '8 = IND IMAC C MM': [[80, 85, 90], [0, 1, 2, 3]],
    #     '9 = IND IMAC R 7DRM': [[80, 90], [0, 1, 2, 3]],
    #     '10 = IND IMAC R 30DRM': [[80, 90], [0, 1, 2, 3]],
    #     '11 = IND Dhaka': [[80, 90], [0, 1, 2, 3]],
    #     '12 = ROM Udrea': [[80, 90], [0, 1, 2, 3]],
    #     '13 = AUS Williamson': [[80, 90], [0.1, 0.2, 0.3, 0.4, 0.5, 1.1, 1.2, 1.3, 1.4, 1.5, 2, 3]],
    #     '14 = AUS DeDear': [[80, 90], [0.1, 0.2, 0.3, 0.4, 0.5, 1.1, 1.2, 1.3, 1.4, 1.5, 2, 3]],
    #     '15 = BRA Rupp NV': [[80, 90], [0, 1, 2, 3]],
    #     '16 = BRA Rupp AC': [[80, 90], [0, 1, 2, 3]],
    #     '17 = MEX Oropeza Arid': [[80, 90], [0, 1, 2, 3]],
    #     '18 = MEX Oropeza DryTropic': [[80, 90], [0, 1, 2, 3]],
    #     '19 = MEX Oropeza Temperate': [[80, 90], [0, 1, 2, 3]],
    #     '20 = MEX Oropeza HumTropic': [[80, 90], [0, 1, 2, 3]],
    #     '21 = CHL Perez-Fargallo': [[80, 90], [2, 3]],
    #     '22 = INT ISO7730': [[1, 2, 3], [0]],
    # }

    CS_CA_CM_list_dict = {
        0: [['n/a'], ['n/a']],
        1: [[1, 2, 3], [0, 1, 2, 3]],
        2: [[80, 90], [0, 1, 2, 3]],
        3: [[80, 90], [0, 1, 2, 3]],
        4: [[1, 2], [3]],
        5: [[1, 2], [3]],
        6: [[80, 90], [0, 1, 2, 3]],
        7: [[80, 85, 90], [0, 1, 2, 3]],
        8: [[80, 85, 90], [0, 1, 2, 3]],
        9: [[80, 90], [0, 1, 2, 3]],
        10: [[80, 90], [0, 1, 2, 3]],
        11: [[80, 90], [0, 1, 2, 3]],
        12: [[80, 90], [0, 1, 2, 3]],
        13: [[80, 90], [0.1, 0.2, 0.3, 0.4, 0.5, 1.1, 1.2, 1.3, 1.4, 1.5, 2, 3]],
        14: [[80, 90], [0.1, 0.2, 0.3, 0.4, 0.5, 1.1, 1.2, 1.3, 1.4, 1.5, 2, 3]],
        15: [[80, 90], [0, 1, 2, 3]],
        16: [[80, 90], [0, 1, 2, 3]],
        17: [[80, 90], [0, 1, 2, 3]],
        18: [[80, 90], [0, 1, 2, 3]],
        19: [[80, 90], [0, 1, 2, 3]],
        20: [[80, 90], [0, 1, 2, 3]],
        21: [[80, 90], [2, 3]],
        22: [[1, 2, 3], [0]],
        23: [[80, 90], [0, 1, 2, 3]],
        # The custom model (since 2026-12-29: with another comfort mode, EnergyPlus stops)
        99: [['n/a'], [3]],
    }
    # Only the comfort modes for which the comfort standard has setpoints: CHN Yang (6) has none for the comfort
    # modes 0 and 1, and EnergyPlus stops in the first timestep of a model with them
    from accim.sim.ems.setast import has_setpoints

    for comfort_standard, (_, comfort_modes) in CS_CA_CM_list_dict.items():
        if comfort_standard != 0:
            comfort_modes[:] = [mode for mode in comfort_modes if has_setpoints(comfort_standard, mode)]
    # The comfort standards defined by their data (accim.sim.standards): their categories and comfort modes
    CS_CA_CM_list_dict.update(_registered_param_combinations())

    return CS_CA_CM_list_dict


def _registered_param_combinations() -> dict:
    """The categories and comfort modes of the registered comfort standards (:mod:`accim.sim.standards`), as in
    :func:`get_valid_param_combinations`."""
    from accim.sim.standards import registered_comfort_standards

    return {number: [list(definition.standard.categories), list(definition.standard.comfort_modes)]
            for number, definition in registered_comfort_standards().items()}

def _option_of(value, options):
    """The option that a value is, without the noise of the floats (1.2000000000000002 is 1.2), or None if it is none
    of them."""
    for option in options:
        if value == option:
            return option
        if isinstance(value, numbers.Real) and isinstance(option, numbers.Real) \
                and abs(value - option) < 1e-9:
            return option
    return None


def drop_invalid_param_combinations(samples_df):
    """Filter sampled rows that violate ACCIS parameter compatibility rules.

    Some parameters change nothing with some values of others, so a full set would simulate the same model once for
    each of their values. Of the rows that only differ in them, the one with the first values of the plan is kept (or
    the first of them, if none has those values: until 2026-12-29, a plan made by the user could lose all of them):

    - `comfort_standard` 0 (ESP CTE): `category` and `comfort_mode`; 22 (INT ISO7730): `comfort_mode`; 99 (the custom
      model): `category`; 0, 4, 5, 6 and 22: `category_cooling_offset` and `category_heating_offset`; any one but 23 and
      24, and 23 (JPN Aqilah 2025) with `comfort_mode` 2 or 3: `static_heating_setpoint` and
      `static_cooling_setpoint`;
    - `comfort_mode` 0 (static setpoints, also 0.1 to 0.5): `category_cooling_offset` and `category_heating_offset`; and
      `category` with `comfort_standard` 17 to 20 or 23;
    - `hvac_mode` 0 (full air-conditioning): `ventilation_control`, `ventilation_setpoint_offset`,
      `min_outdoor_temp_offset`, `max_wind_speed`, the three arguments of the opening factor, `mixed_mode_control` and
      `hvac_off_with_windows_open`; 1 (natural ventilation): these last two, and `ventilation_setpoint_offset` with
      `ventilation_control` 1; 2 (mixed mode): the three arguments of the opening factor with `ventilation_control` 0,
      1 or 4;
    - `mixed_mode_control` 1 ('rule'): `hvac_off_with_windows_open`;
    - `drift_mode` 0 (none): the other arguments of the limiter; 1 ('rate'): `delta_cool` and `delta_heat`; 2
      ('window'): `max_drift_rate`.

    Until 2026-12-29, only those of the comfort standards 0 and 22 were looked at, and the rows of `hvac_mode` 0 with a
    `ventilation_control`, an offset or a wind speed other than 0 were dropped: a plan without a 0 among the options of
    `max_wind_speed`, for instance, lost all the rows of `hvac_mode` 0. Before accim 1.0.0, the rows of ESP CTE were
    dropped when the plan had `category` or `comfort_mode`, and those of INT ISO7730 kept only `comfort_mode` 0.

    Since accim 1.2.0, the rows whose minimum heating setpoint is not lower than the maximum cooling setpoint
    (`heating_setpoint_minimum` and `cooling_setpoint_maximum`, with which no model is simulated) are dropped too, and
    so are those whose static heating setpoint of JPN Aqilah 2025 is not lower than its static cooling setpoint
    (`static_heating_setpoint` and `static_cooling_setpoint`), and, since the self-audit of 2026-11-11 (finding A9),
    those whose window of the limiter of the drift of the setpoints (`drift_mode` 'window' or 2) is narrower than twice
    the tolerance of the setpoints (`delta_heat` + `delta_cool` < 2·`setpoint_tolerance`, which crosses the setpoints
    of the thermostats), and those whose heating setpoint of the SET is not lower than the cooling one
    (`set_heating_setpoint` and `set_cooling_setpoint` of the parameters type 'set setpoints', whose hook cannot be
    made with them), and the same with the setpoints of the ATHB (`athb_heating_setpoint` and `athb_cooling_setpoint`,
    'athb setpoints') and of the PMV of the hook (`pmv_hook_heating_setpoint` and `pmv_hook_cooling_setpoint`, 'pmv
    hook setpoints'); and, since 2026-12-28, those with which EnergyPlus stops: a `ventilation_control` other than 0
    and 1 with `hvac_mode` 1 (natural ventilation), and a `setpoint_accuracy` of 0 (before, only the negative ones), or
    above 10000000, which the modifiers reject; and, since 2026-12-31, those of the custom model whose lower limit of
    the outdoor temperature is above the upper one of the same setpoint (`custom_lower_limit` and `custom_upper_limit`,
    those of one setpoint, such as `custom_cooling_lower_limit`, or those of a regime), if the slope is not 0: that
    setpoint would not follow the outdoor temperature; and those with a negative `min_outdoor_temp_offset` or
    `max_wind_speed`, which the modifiers reject, as :class:`accim.sim.accis.AddAccis` does.

    The columns can have the names of accim 0.x and those of the development of accim 1.2.0 (`heating_setpoint_floor`
    and `cooling_setpoint_ceiling`, finding A23 of the same self-audit), which are kept.

    The rows without some value (NaN) are dropped too, since no model can be made from them. A message says how many
    rows are dropped, and why. The rows that are kept have their labels of the index, which can be repeated (as after
    joining two tables).

    Parameters
    ----------
    samples_df : pandas.DataFrame
        Dataframe with sampled ACCIS parameters (for example `comfort_standard`,
        `category`, `comfort_mode`, `hvac_mode`; the names of accim 0.x, such as
        `ComfStand`, are also accepted).

    Returns
    -------
    pandas.DataFrame
        Cleaned dataframe containing only valid parameter combinations.

    Usage
    -----
    Run this helper before dispatching batch simulations from sampled inputs.

    Examples
    --------
    samples_clean = drop_invalid_param_combinations(samples_df)
    """
    index = samples_df.index
    with_values = samples_df.notna().all(axis=1).to_numpy()
    # The labels of the rows can be repeated: here, the rows are named by their position
    samples_df = samples_df.reset_index(drop=True)[with_values]

    # The same table as get_valid_param_combinations, with only the comfort modes that have setpoints
    valid_params = get_valid_param_combinations()

    # The columns of the parameters: their names since accim 1.0.0, or those of accim 0.x
    legacy_names = {
        'comfort_standard': 'ComfStand', 'category': 'CAT', 'comfort_mode': 'ComfMod', 'hvac_mode': 'HVACmode',
        'ventilation_control': 'VentCtrl', 'ventilation_setpoint_offset': 'VSToffset',
        'min_outdoor_temp_offset': 'MinOToffset', 'max_wind_speed': 'MaxWindSpeed', 'setpoint_accuracy': 'SetpointAcc',
        'opening_factor_max_temp_diff': 'MaxTempDiffVOF', 'opening_factor_min_temp_diff': 'MinTempDiffVOF',
        'min_opening_factor': 'MultiplierVOF', 'category_cooling_offset': 'CATcoolOffset',
        'category_heating_offset': 'CATheatOffset',
        # The parameters of accim 1.2.0 have no names of accim 0.x, but those of its development renamed before its
        # release (finding A23 of the self-audit of 2026-11-11: before, their rule was skipped)
        'heating_setpoint_minimum': 'heating_setpoint_floor', 'cooling_setpoint_maximum': 'cooling_setpoint_ceiling',
        'static_heating_setpoint': 'static_heating_setpoint', 'static_cooling_setpoint': 'static_cooling_setpoint',
        'drift_mode': 'drift_mode', 'delta_heat': 'delta_heat', 'delta_cool': 'delta_cool',
        'max_drift_rate': 'max_drift_rate', 'alpha_indoor': 'alpha_indoor', 'initial_T_rm_in': 'initial_T_rm_in',
        'setpoint_tolerance': 'ASTtol', 'mixed_mode_control': 'mixed_mode_control',
        'hvac_off_with_windows_open': 'hvac_off_with_windows_open',
        # The setpoints of the SET (the parameters type 'set setpoints', accim 1.2.0)
        'set_heating_setpoint': 'set_heating_setpoint', 'set_cooling_setpoint': 'set_cooling_setpoint',
        # Those of the ATHB and of the PMV of the hook (the parameters types 'athb setpoints' and 'pmv hook setpoints')
        'athb_heating_setpoint': 'athb_heating_setpoint', 'athb_cooling_setpoint': 'athb_cooling_setpoint',
        'pmv_hook_heating_setpoint': 'pmv_hook_heating_setpoint',
        'pmv_hook_cooling_setpoint': 'pmv_hook_cooling_setpoint',
        # The slope and the limits of the custom model
        'custom_slope': 'CustAST_m', 'custom_lower_limit': 'CustAST_ASTall', 'custom_upper_limit': 'CustAST_ASTaul',
        'custom_cooling_lower_limit': 'CustAST_ACSTall', 'custom_cooling_upper_limit': 'CustAST_ACSTaul',
        'custom_heating_lower_limit': 'CustAST_AHSTall', 'custom_heating_upper_limit': 'CustAST_AHSTaul',
    }
    columns = {new: (old if old in samples_df.columns and new not in samples_df.columns else new)
               for new, old in legacy_names.items()}
    # The options of a list made with floats (1.2000000000000002, of numpy.arange) are written as the EMS has them
    options = {name: [option for combinations in valid_params.values() for option in combinations[position]]
               for name, position in (('category', 0), ('comfort_mode', 1))}
    for name, valid_options in options.items():
        if columns[name] in samples_df.columns:
            values = samples_df[columns[name]]
            cleaned = [value if (option := _option_of(value, valid_options)) is None or option == value else option
                       for value in values]
            if cleaned != values.tolist():
                samples_df[columns[name]] = cleaned

    def repeated_rows():
        """The rows that repeat the model of another one, ``{reason: rows}``: those that only differ in parameters that
        change nothing with the values of the others (:data:`_CHANGE_NOTHING`). Of each group, the row kept is the one
        with most of the first values of the plan in them (one row of each group, in a full set)."""
        position = {name: list(samples_df.columns).index(column) for name, column in columns.items()
                    if column in samples_df.columns}
        # The parameters whose values say which others change nothing
        deciding = [position[name] for name in dict.fromkeys(name for conditions, _ in _CHANGE_NOTHING
                                                             for name in conditions) if name in position]
        rows = dict(zip(samples_df.index, samples_df.itertuples(index=False, name=None)))
        unused_with, groups = {}, {}
        for i, row in rows.items():
            values = tuple(row[n] for n in deciding)
            if values not in unused_with:
                unused_with[values] = {name: what for name, what in _change_nothing(
                    lambda name: row[position[name]]).items() if name in position}
            unused = unused_with[values]
            if unused:
                left_out = {position[name] for name in unused}
                model = (*unused, *(value for n, value in enumerate(row) if n not in left_out))
                try:
                    hash(model)
                except TypeError:  # An option that is a list, for instance
                    model = repr(model)
                groups.setdefault(model, (unused, []))[1].append(i)
        rows_of, names_of = {}, {}
        for unused, group in groups.values():
            first = rows[samples_df.index[0]]
            kept = max(group, key=lambda i: sum(rows[i][position[name]] == first[position[name]] for name in unused))
            for name, what in unused.items():
                differ = [i for i in group if rows[i][position[name]] != rows[kept][position[name]]]
                if differ:
                    rows_of.setdefault(what, set()).update(differ)
                    names_of.setdefault(what, set()).add(name)
        reasons = {}
        for what, repeated in rows_of.items():
            *others, last = [name for name in legacy_names if name in names_of[what]]
            text = f"{', '.join(others)} and {last} change" if others else f'{last} changes'
            reasons[f'with {what}, {text} nothing, so they repeat a model'] = repeated
        return reasons

    def not_valid(name, position):
        def rule(v):
            standard = v('comfort_standard')
            if name in _change_nothing({'comfort_standard': standard}.__getitem__):
                return False
            return _option_of(v(name), valid_params[standard][position]) is None
        return rule

    def narrow_window(v):
        try:
            window = _drift_mode_code(v('drift_mode')) == 2
        except ValueError:
            return False
        return window and v('delta_heat') + v('delta_cool') < 2 * abs(v('setpoint_tolerance'))

    def crossed_limits(lower, upper, slope):
        def rule(v):
            # With a slope of 0, the limits change neither the heating nor the cooling setpoint
            used = ('comfort_standard' not in given or v('comfort_standard') == 99) and (slope not in given or v(slope))
            return used and v(lower) > v(upper)
        return f'{lower} is above {upper}', rule

    # The limits of each setpoint in the custom model and in its regimes. The parameter of one setpoint comes after that
    # of both (accim.parametric_and_optimisation.params_dicts.check_order), so its value is the one that the model has
    given = {name for name in (*columns, *samples_df.columns) if columns.get(name, name) in samples_df.columns}
    prefixes = {match.group() for match in (re.match(r'custom_regime_\d+_', str(name)) for name in given) if match}
    limits = []
    for prefix, setpoint in itertools.product(['custom_', *sorted(prefixes)], ('cooling', 'heating')):
        pair = [next((name for name in (f'{prefix}{setpoint}_{limit}_limit', f'{prefix}{limit}_limit')
                      if name in given), None) for limit in ('lower', 'upper')]
        if None not in pair:
            limits.append(crossed_limits(*pair, f'{prefix}slope'))

    # The rules that make a combination not valid: each one is checked if the plan has its columns (a missing column,
    # or a comfort_standard that is not in valid_params, such as 24, only skips that rule)
    rules = (
        ('the category is not of the comfort standard', not_valid('category', 0)),
        ('the comfort standard has no setpoints for the comfort mode', not_valid('comfort_mode', 1)),
        # Their programs open the windows in HVAC mode 2 only: EnergyPlus stops in HVAC mode 1 (until 2026-12-28 these
        # rows stayed, and their simulations failed)
        ('ventilation_control other than 0 and 1 with hvac_mode 1',
         lambda v: v('ventilation_control') not in (0, 1) and v('hvac_mode') == 1),
        ('setpoint_accuracy is not greater than 0',
         lambda v: v('setpoint_accuracy') <= 0),
        (f'setpoint_accuracy is above {MAX_SETPOINT_ACCURACY}',
         lambda v: v('setpoint_accuracy') > MAX_SETPOINT_ACCURACY),
        ('opening_factor_max_temp_diff is not positive',
         lambda v: v('opening_factor_max_temp_diff') <= 0),
        ('opening_factor_min_temp_diff is not positive',
         lambda v: v('opening_factor_min_temp_diff') <= 0),
        ('opening_factor_min_temp_diff is not lower than opening_factor_max_temp_diff',
         lambda v: v('opening_factor_min_temp_diff') >= v('opening_factor_max_temp_diff')),
        ('min_opening_factor is not between 0 and 1',
         lambda v: v('min_opening_factor') < 0 or v('min_opening_factor') > 1),
        ('heating_setpoint_minimum is not lower than cooling_setpoint_maximum',
         lambda v: v('heating_setpoint_minimum') >= v('cooling_setpoint_maximum')),
        ('static_heating_setpoint is not lower than static_cooling_setpoint',
         lambda v: v('static_heating_setpoint') >= v('static_cooling_setpoint')),
        # The setpoints of the SET that cross each other, with which their hook cannot be made
        ('set_heating_setpoint is not lower than set_cooling_setpoint',
         lambda v: v('set_heating_setpoint') >= v('set_cooling_setpoint')),
        # And those of the ATHB and of the PMV of the hook
        ('athb_heating_setpoint is not lower than athb_cooling_setpoint',
         lambda v: v('athb_heating_setpoint') >= v('athb_cooling_setpoint')),
        ('pmv_hook_heating_setpoint is not lower than pmv_hook_cooling_setpoint',
         lambda v: v('pmv_hook_heating_setpoint') >= v('pmv_hook_cooling_setpoint')),
        # The window of the limiter of the drift narrower than twice the tolerance of the setpoints (finding A9 of the
        # self-audit of 2026-11-11, accim.sim.ems.drift_limiter.check_window_width)
        ('the window of the drift limiter is narrower than twice setpoint_tolerance', narrow_window),
        ('min_outdoor_temp_offset is negative', lambda v: v('min_outdoor_temp_offset') < 0),
        ('max_wind_speed is negative', lambda v: v('max_wind_speed') < 0),
        *limits,
    )
    dropped = {}
    for i in samples_df.index:
        def value(name, i=i):
            return samples_df.at[i, columns.get(name, name)]

        for reason, rule in rules:
            try:
                if rule(value):
                    dropped.setdefault(reason, set()).add(i)
            except KeyError:
                pass
    # Among the valid rows, so that the row kept of those that repeat a model is one of them
    samples_df = samples_df[~samples_df.index.isin(set().union(*dropped.values()))]
    repeated = repeated_rows()
    dropped.update(repeated)
    samples_df = samples_df[~samples_df.index.isin(set().union(*repeated.values()))]
    if not with_values.all():
        dropped['they have no value for some parameter'] = set((~with_values).nonzero()[0])
    if dropped:
        reasons = '; '.join(f'{reason} ({len(rows)})' for reason, rows in dropped.items())
        print(f'[drop_invalid_param_combinations] {len(index) - len(samples_df)} of the {len(index)} rows '
              f'of the plan are not valid and are not simulated: {reasons}.')

    samples_df.index = index[samples_df.index]
    return samples_df


def option_numbers(name: str, values) -> list:
    """The options of a parameter of a study as numbers, which are what the plan has and the EMS compares: the dates
    of the cooling season ('dd/mm') as days of the year, and the names of the modes of ``mixed_mode_control`` and
    ``drift_mode`` and of the metrics of ``custom_outdoor_metric`` as their codes.

    :param name: The name of the parameter.
    :param values: Its options.
    :return: The options, as floats.
    :raises ValueError: If an option is neither a number nor one of those.
    """
    from accim.sim.arguments import to_day_of_year
    from accim.sim.ems.mixed_mode_control import CONTROLS, check_control
    from accim.sim.ems.outdoor_metric import metric_code

    numbers_of = {
        'cooling_season_start': lambda value: to_day_of_year(value, 'cooling_season_start'),
        'cooling_season_end': lambda value: to_day_of_year(value, 'cooling_season_end'),
        'mixed_mode_control': lambda value: CONTROLS[check_control(value)],
        'drift_mode': _drift_mode_code,
        'custom_outdoor_metric': metric_code,
    }
    options = []
    for value in values:
        try:
            options.append(float(value))
        except (TypeError, ValueError):
            if name not in numbers_of:
                raise ValueError(f'The options of the parameter {name!r} must be numbers, not {value!r}.') from None
            options.append(float(numbers_of[name](value)))
    return options


def _warn_unused_opening_factor(models, parameters) -> None:
    """Warn of the arguments of the venting opening factor that a study varies if no zone would use them in any
    simulation (:func:`accim.sim.generation.uses_opening_factor`), with which all their values are the same one: since
    2026-12-31, the models of the studies in mixed mode have the automatic opening of the windows unless the study or
    its user gives them another ventilation control. The modifiers cannot tell: they set the parameters of a simulation
    one after the other, in any order.

    :param models: The models of the study.
    :param parameters: Its parameters, ``{name: options or range}``.
    """
    from accim.sim.ems.mixed_mode_control import _gives
    from accim.sim.generation import OPENING_FACTOR_CONTROLS

    names = [name for name in _OPENING_FACTOR if name in parameters]
    zones = [read_inputs(program) for model in models for program in input_programs(model).values()] if names else []
    if not zones:
        return

    def possible(name, variable, value):
        if name in parameters:
            # (one without options is an additional parameter whose values are not known here)
            return parameters[name] is None or _gives(parameters, name, value)
        return any(inputs.get(variable) == value for inputs in zones)

    if possible('hvac_mode', 'HVACmode', 1) or (
            possible('hvac_mode', 'HVACmode', 2)
            and any(possible('ventilation_control', 'VentCtrl', control) for control in OPENING_FACTOR_CONTROLS)):
        return
    warnings.warn(f'The parameters {names} change nothing in the simulations of this study: they are for the windows '
                  f'that open by the difference between the indoor and outdoor temperatures, those of natural '
                  f'ventilation (HVAC mode 1) and those of mixed mode (2) with the ventilation controls 2 and 3, and '
                  f'no zone has them. In mixed mode, the default is 4, the automatic opening. Add the parameter '
                  f"'ventilation_control' with 2 or 3, or call modify_accis(building, ventilation_control=2) for each "
                  f'building.',
                  UserWarning, stacklevel=find_stack_level())


def check_parameters(buildings, parameters) -> None:
    """Look at the options of the comfort standard, the category, the comfort mode, the HVAC mode and the ventilation
    control of a study when its parameters are set, so that what no simulation could do is found then (since
    2026-12-29): EnergyPlus stops with a category or a comfort mode that the comfort standard does not have, with an
    error of the EMS that does not say it, or simulates another thing with an HVAC mode that does not exist.

    The full set of a plan leaves those combinations out (:func:`drop_invalid_param_combinations`) when it has the
    columns of the parameters that must agree. If the study has the comfort standard without the category or the comfort
    mode (or the other way round), the other value is that of the zones of the models: comfort standard 1, category 1
    and comfort mode 2 in the predefined models, with which the options ``'comfort_standard': [1, 2]`` alone stopped
    the simulations of ASHRAE 55 (2), whose categories are 80 and 90.

    :param buildings: The models of the study (what is not a model is left out).
    :param parameters: Its parameters, ``{name: options}`` (those that are not lists of options are left out).
    :raises ValueError: In those cases.
    """
    from accim.sim.generation import VENTILATION_CONTROLS
    from accim.sim.standards import COMFORT_STANDARDS

    text = _value_text
    buildings = [building for building in buildings if hasattr(building, 'idfobjects')]
    _warn_unused_opening_factor(buildings, parameters)
    options = {name: values for name, values in parameters.items() if isinstance(values, (list, tuple))}
    valid = get_valid_param_combinations()
    for name, choices in (('comfort_standard', sorted({*COMFORT_STANDARDS, *valid})), ('hvac_mode', [0, 1, 2]),
                          ('ventilation_control', list(VENTILATION_CONTROLS))):
        unknown = [value for value in options.get(name, ()) if _option_of(value, choices) is None]
        if unknown:
            raise ValueError(f"The parameter {name!r} has options that do not exist: "
                             f"{', '.join(text(value) for value in unknown)}. Valid values: {choices}.")
    if not any(name in options for name in ('comfort_standard', 'category', 'comfort_mode')):
        return
    for model in buildings:
        for standard in options.get('comfort_standard', ()):
            _check_hook_standard(model, standard)
        for zone, program in input_programs(model).items():
            inputs = read_inputs(program)
            for position, (name, variable) in enumerate((('category', 'CAT'), ('comfort_mode', 'ComfMod'))):
                if (name in options) == ('comfort_standard' in options):
                    continue
                given, missing = (name, 'comfort_standard') if name in options else ('comfort_standard', name)
                pairs = [(standard, value) for standard in options.get('comfort_standard', [inputs.get('ComfStand')])
                         for value in options.get(name, [inputs.get(variable)])]
                wrong = [(standard, value) for standard, value in pairs
                         if standard in valid and value is not None
                         and name not in _change_nothing({'comfort_standard': standard}.__getitem__)
                         and _option_of(value, valid[standard][position]) is None]
                if not wrong:
                    continue
                what = name.replace('_', ' ')
                (standard, value) = wrong[0]
                raise ValueError(
                    f"EnergyPlus would stop with some options of the parameter {given!r}: the comfort standard "
                    f"{text(standard)} has no {what} {text(value)} (it has {valid[standard][position]}), and "
                    f"{missing!r} is not a parameter of the study, so it is that of the zone {zone!r} of a model of "
                    f"the study. Add the parameter {missing!r} with the values that the options of {given!r} need "
                    f"(sampling_full_set leaves out the combinations that are not valid), or change it in the model.")


#: What the warnings of ``set_parameters`` say of the simulations of a study that fail before EnergyPlus runs
_WHAT_FAILS = ('The simulations with such values fail before EnergyPlus runs. In a parametric study, they are rows '
               'without results, with a message like this one in simulation_error, and a sensitivity analysis needs '
               'the results of all the rows. In an optimisation, they are candidates without objectives.')


def _values_that_agree_least(pair: dict, values_of: dict) -> list:
    """The values that a study gives to the parameters of an item of :data:`_PAIRS_OF_PARAMETERS`, or some of them, that
    agree least with each other or with those of the models, ``[{parameter: value}]``, of those that its simulations can
    have: ``sampling_full_set`` leaves out the combinations of options that :func:`drop_invalid_param_combinations`
    finds not valid.

    :param pair: The item.
    :param values_of: The options (a list) or the range (a tuple) of each parameter of the study.
    """
    given = {name: values_of[name] for name in pair if name in values_of}
    least = {name: pair[name](values) for name, values in given.items()}
    if not given or not all(isinstance(values, list) for values in given.values()):
        return [least] if given else []
    for setpoints in (('heating_setpoint_minimum', 'cooling_setpoint_maximum'), STATIC_ARGUMENTS):
        options = [given.get(name, []) for name in setpoints]
        if all(options):
            # The full set only leaves out those that cross each other, and the thermostats need twice the tolerance of
            # the setpoints between them: the closest ones that it keeps
            closest = min(((cooling - heating, heating, cooling) for heating, cooling in itertools.product(*options)
                           if heating < cooling), default=None)
            return [] if closest is None else [{**least, **dict(zip(setpoints, closest[1:]))}]
    if len(given) == len(pair):
        return []
    if 'opening_factor_min_temp_diff' in pair:
        # Two equal differences never agree, and those that are the other way round do with some ventilation controls:
        # any of the options can be the wrong one
        [(name, values)] = given.items()
        return [{name: value} for value in values]
    return [least]


def warn_of_pairs(buildings, parameters) -> None:
    """Warn, when the parameters of a study are set, of those with which some of its simulations would have two values
    that do not agree (:func:`check_setpoint_pairs`, which stops these simulations): ranges that overlap, such as a
    ``custom_lower_limit`` from 5 to 25 with a ``custom_upper_limit`` from 20 to 35, and values that do not agree with
    another one, which the models keep, with the HVAC modes, the ventilation controls and the comfort standards of the
    study. Not the values of a pair that are all options of the study, if ``sampling_full_set`` leaves out their
    combinations that are not valid: only the minimum of the heating setpoint and the maximum of the cooling one, and
    the two static setpoints, can be closer than the tolerance of the setpoints allows, which it does not know. Since
    2027-01-01, also the limits of the custom model that the models have, if the study gives only its slope, or only the
    comfort standard: the limits mean nothing with a slope of 0 or with another comfort standard.

    :param buildings: The models of the study (what is not a model is left out).
    :param parameters: Its parameters, ``{name: options or range}`` (what is not a list or a tuple of numbers is left
        out: the errors of ``set_parameters`` are for it).
    """
    from accim.parametric_and_optimisation.params_dicts import COMBINED_PARAMETERS, custom_regime_parameter

    # The values that the study gives to each argument of the ACCIS. A parameter that sets two of them comes before that
    # of one of the two (accim.parametric_and_optimisation.params_dicts.check_order), which has the last word
    values_of = {argument: values for name, values in parameters.items()
                 if isinstance(values, (list, tuple)) and values
                 and all(isinstance(value, (int, float)) for value in values)
                 for argument in COMBINED_PARAMETERS.get(name, (name,))}
    of_regimes = {name: custom_regime_parameter(name) for name in values_of if custom_regime_parameter(name)}
    limits = [{f'{prefix}{setpoint}_lower_limit': max, f'{prefix}{setpoint}_upper_limit': min}
              for prefix, setpoint in itertools.product(
                  ['custom_', *sorted({f'custom_regime_{number}_' for number, _ in of_regimes.values()})],
                  ('cooling', 'heating'))]
    groups = [limits, *([pair] for pair in _PAIRS_OF_PARAMETERS)]
    # The groups are looked at one by one, with the values of the others that agree best, the custom model if it is one
    # of the comfort standards, and a slope with which its limits change something
    agree = {name: (min if worst is max else max)(values_of[name]) for group in groups for pair in group
             for name, worst in pair.items() if name in values_of}
    agree.update({name: max(values, key=abs) for name, values in values_of.items() if name.endswith('_slope')})
    if 'comfort_standard' in values_of:
        agree['comfort_standard'] = max(values_of['comfort_standard'], key=lambda standard: standard == 99)
    # The comfort standard and the comfort mode with which the thermostats get the static setpoints, if it has them
    with_static = {name: max(values_of[name], key=lambda value, those=those: value in those)
                   for name, those in (('comfort_standard', STATIC_COMFORT_STANDARDS), ('comfort_mode', (0, 1)))
                   if name in values_of}
    looked_at = []
    for number, group in enumerate(groups):
        of_pairs = [_values_that_agree_least(pair, values_of) for pair in group]
        if group is limits:
            # The limits of the custom model are looked at together, and those of the models too if the study gives them
            # a slope, or the custom model
            together = {name: value for [one] in filter(None, of_pairs) for name, value in one.items()}
            if together or agree.get('comfort_standard') == 99 or any(name.endswith('_slope') for name in agree):
                looked_at.append((number, together))
            continue
        static = with_static if STATIC_ARGUMENTS[0] in group[0] else {}
        looked_at += [(number, {**static, **values}) for values in of_pairs[0]]
    found = {}
    for idf in buildings:
        if not hasattr(idf, 'idfobjects'):
            continue
        regimes_of_zones = _regimes_of_zones(idf)
        for (number, values), (zone, inputs) in itertools.product(looked_at, _inputs_of_zones(idf).items()):
            if number in found:
                continue
            values = {**agree, **values}
            regimes = regimes_of_zones.get(zone.upper(), ())
            for name, (regime, field) in of_regimes.items():
                if name in values and regimes is not None and regime <= len(regimes):
                    changed = dataclasses.replace(regimes[regime - 1], **{field: values[name]})
                    regimes = [*regimes[:regime - 1], changed, *regimes[regime:]]
            trial = {'DeltaHeat': DRIFT_DEFAULTS['delta_heat'], 'DeltaCool': DRIFT_DEFAULTS['delta_cool'], **inputs}
            trial.update({item.variable: -values[item.argument] if item.variable == 'ACSTtol' else values[item.argument]
                          for item in INPUT_VARIABLES if item.argument in values})
            controls = values_of.get('ventilation_control')
            for mode, control in itertools.product(values_of.get('hvac_mode', [inputs.get('HVACmode')]),
                                                   controls or [inputs.get('VentCtrl')]):
                if mode == 1 and control not in (0, 1):
                    if controls:  # (a combination that the full set leaves out)
                        continue
                    control = 0  # (that of the zones with 4: modify_HVACmode)
                try:
                    _check_zone_pairs(idf, {**trial, 'HVACmode': mode, 'VentCtrl': control}, regimes, zone)
                except ValueError as error:
                    found[number] = str(error)
                    break
    # (once each: two groups have the same one if the best values of another group do not agree either)
    for error in dict.fromkeys(found.values()):
        warnings.warn(f'Some values of the parameters of this study do not agree with each other, or with those of the '
                      f'models: {error} {_WHAT_FAILS}', UserWarning, stacklevel=find_stack_level())


def warn_of_refused_values(buildings, parameters) -> None:
    """Warn, when the parameters of a study are set, of their values that the models of earlier versions of accim cannot
    have, such as the automatic opening of the windows (``ventilation_control`` 4) in those of accim 0.x and 1.0: the
    modifiers refuse them in each simulation. They are tried in a copy of these models.

    :param buildings: The models of the study (what is not a model of eppy is left out: it cannot be copied).
    :param parameters: Its parameters, ``{name: options or range}``.
    """
    from accim.parametric_and_optimisation.params_dicts import all_params, study_modifier
    from accim.sim.ems.own_names import trial_copy

    refused = {}
    for idf in buildings:
        if not hasattr(idf, 'model') or not _of_accim_1_0_or_earlier(idf):
            continue
        trial = trial_copy(idf)
        for name in (name for name in parameters if name in all_params):
            for value in parameters[name] or ():
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter('ignore')
                        study_modifier(name)(trial, value)
                except ValueError as error:
                    refused.setdefault(str(error), {}).setdefault(name, {})[value] = None
    for error, values in refused.items():
        what = '; '.join(f'{name} {", ".join(map(_value_text, own))}' for name, own in values.items())
        warnings.warn(f'A model of this study cannot have some values of its parameters ({what}): {error} '
                      f'{_WHAT_FAILS}', UserWarning, stacklevel=find_stack_level())


#: The parameters that have to go together (:func:`get_valid_param_combinations`), and their EMS variables
COMBINATION = {'comfort_standard': 'ComfStand', 'category': 'CAT', 'comfort_mode': 'ComfMod'}
#: Where the messages say that the combinations that go together are
_VALID_COMBINATIONS = ('Those of each comfort standard are in '
                       'accim.parametric_and_optimisation.funcs_for_besos.param_accis.get_valid_param_combinations()')
#: What EnergyPlus does with a category or a comfort mode that the comfort standard does not have, by when the EMS has
#: setpoints with them (:func:`_when_it_has_setpoints`)
_WHEN_IT_HAS_SETPOINTS = {
    'never': 'The EMS has no setpoints with them, and EnergyPlus cannot simulate them.',
    'sometimes': 'The EMS only has setpoints with them while the mean outdoor temperature is out of the applicability '
                 'limits of the comfort standard: EnergyPlus stops when it is within them.',
    'always': 'The EMS has setpoints with them, and EnergyPlus simulates them.',
}


def check_combinations(plans, what: str = 'rows of the plan') -> None:
    """Tell, before the first simulation of a study, which of its combinations of comfort standard, category and comfort
    mode do not go together (since 2027-01-01). ``sampling_full_set`` leaves them out, but a plan of the user and an
    optimisation can have them. EnergyPlus cannot simulate most of them, since the EMS has no setpoints: their
    simulations fail before it runs (:func:`check_setpoint_pairs`), and the others go on.

    :param plans: The models of the study with the values of the parameters of their simulations, ``[(model,
        DataFrame)]``. The values of the parameters that are not columns are those of the zones of the models.
    :param what: What the rows are, for the messages.
    :raises ValueError: If EnergyPlus cannot simulate any of them.
    """
    valid = get_valid_param_combinations()
    total, wrong = 0, {when: {} for when in _WHEN_IT_HAS_SETPOINTS}
    for idf, rows in plans:
        total += len(rows)
        if not getattr(idf, 'idfobjects', {}).get('ENERGYMANAGEMENTSYSTEM:PROGRAM'):
            continue  # A model without EMS programs does not have the ACCIS
        names = [name for name in COMBINATION if name in rows.columns]
        combinations = rows[names].itertuples(index=False, name=None) if names else [()] * len(rows)
        zones = {tuple(map(inputs.get, COMBINATION.values())): inputs for inputs in _inputs_of_zones(idf).values()}
        for values, count in collections.Counter(combinations).items():
            given = {COMBINATION[name]: value for name, value in zip(names, values)}
            found = {}
            for inputs in zones.values():
                error, when = _combination_without_setpoints(idf, {**inputs, **given}, valid)
                if error:
                    found.setdefault(when, error)
            when = next((when for when in wrong if when in found), None)
            if when is not None:
                wrong[when][found[when]] = wrong[when].get(found[when], 0) + count
    if len(plans) > 1:
        what += f' of the {len(plans)} IDFs'
    for when, errors in wrong.items():
        if not errors:
            continue
        number = sum(errors.values())
        more = f'; and {len(errors) - 5} more' if len(errors) > 5 else ''
        message = (f"{number} of the {total} {what} {'has' if number == 1 else 'have'} a category or a comfort mode "
                   f"that the comfort standard does not have: {'; '.join(list(errors)[:5])}{more}. "
                   f'{_VALID_COMBINATIONS}. {_WHEN_IT_HAS_SETPOINTS[when]}')
        if when == 'never':
            if number == total:
                raise ValueError(f'No simulation of this study can be made: {message}')
            message += f' {_WHAT_FAILS}'
        warnings.warn(message, UserWarning, stacklevel=find_stack_level())


def _combination_error(inputs: dict, valid: dict) -> str:
    """What the category and the comfort mode of a zone have that is not of its comfort standard, such as 'comfort
    standard 2 (INT ASHRAE55) has no category 1 (it has [80, 90])', or '' if they go together, or if the program of the
    zone has an expression instead of a number.

    :param inputs: The inputs of the zone, ``{EMS variable: value}``.
    :param valid: The table of :func:`get_valid_param_combinations`.
    """
    from accim.sim.standards import COMFORT_STANDARDS

    values = {name: inputs.get(variable) for name, variable in COMBINATION.items()}
    standard = _option_of(values['comfort_standard'], valid)
    if standard is None or not all(isinstance(value, numbers.Real) for value in values.values()):
        return ''
    unused = _change_nothing(values.__getitem__)
    missing = [f"no {name.replace('_', ' ')} {_value_text(values[name])} (it has {options})"
               for name, options in zip(('category', 'comfort_mode'), valid[standard])
               if name not in unused and _option_of(values[name], options) is None]
    if not missing:
        return ''
    return f"comfort standard {standard} ({COMFORT_STANDARDS[standard].label}) has {' and '.join(missing)}"


def _combination_without_setpoints(idf, inputs: dict, valid: dict) -> tuple:
    """What the category and the comfort mode of a zone have that is not of its comfort standard
    (:func:`_combination_error`), and when the EMS has setpoints with them (:func:`_when_it_has_setpoints`): ``(text,
    when)``, or ``('', 'always')`` if they go together. Since 2027-01-01, also the combinations of the table that the
    EMS code of a model of accim 0.x does not have: comfort standard 11 in comfort mode 0.

    :param inputs: The inputs of the zone, ``{EMS variable: value}``.
    :param valid: The table of :func:`get_valid_param_combinations`.
    """
    from accim.sim.standards import COMFORT_STANDARDS

    error = _combination_error(inputs, valid)
    if error:
        return error, _when_it_has_setpoints(idf, inputs)
    values = [inputs.get(variable) for variable in COMBINATION.values()]
    standard = _option_of(values[0], valid)
    if standard is None or input_programs(idf) or not all(isinstance(value, numbers.Real) for value in values):
        return '', 'always'
    when = _when_it_has_setpoints(idf, inputs)
    if when != 'never':
        return '', 'always'
    return (f'comfort standard {standard} ({COMFORT_STANDARDS[standard].label}) has no comfort mode '
            f'{_value_text(values[2])} in the EMS code of accim 0.x, that of the model (add the ACCIS with this '
            f'version of accim to the model without it, to have it)'), when


def _when_it_has_setpoints(idf, inputs: dict) -> str:
    """When the EMS programs of a model set the setpoints of a zone with its comfort standard, category and comfort
    mode: 'always', 'never', or 'sometimes', such as only out of the applicability limits. The programs are those of the
    model or, if it has none for that comfort standard, those that the parameter ``comfort_standard`` gives it. What the
    interpreter of accim cannot read, such as the code of a user, counts as 'always'.

    :param inputs: The inputs of the zone, ``{EMS variable: value}``.
    """
    from accim.sim.ems import program_lines as pl
    from accim.sim.ems.setast import subprogram_comfort_standard, subprograms

    number = int(inputs['ComfStand'])
    programs = {str(program.Name).strip().upper(): program
                for program in idf.idfobjects['EnergyManagementSystem:Program']}
    last = [name for name in programs if subprogram_comfort_standard(name) == number]
    if not input_programs(idf):  # accim 0.x
        last = ['SETAST']
    if last:
        code = {name: get_program_lines(programs[name]) for name in ('SETAPPLIMITS', 'APPLYCAT', 'SETCOMFTEMP', *last)
                if name in programs}
    else:
        code = {**{name: pl.for_comfort_standards(lines, [number]) for name, lines in (
            ('SETAPPLIMITS', pl.set_app_limits_lines()), ('APPLYCAT', pl.apply_cat_lines()),
            ('SETCOMFTEMP', pl.set_comf_temp_lines()))}, **subprograms([number])}
    given = {item.variable: item.default for item in INPUT_VARIABLES}
    given.update(inputs)
    return _when_they_set_setpoints(tuple((name, tuple(lines)) for name, lines in code.items()),
                                    tuple((name, float(value)) for name, value in given.items()
                                          if isinstance(value, numbers.Real)))


@functools.lru_cache(maxsize=None)
def _when_they_set_setpoints(code: tuple, inputs: tuple) -> str:
    """When some EMS programs, one after the other, set both setpoints of a zone with its inputs
    (:func:`_when_it_has_setpoints`): with a mean outdoor temperature below, within and above the applicability limits,
    in and out of the cooling season, and with the variables that nothing has set uninitialised, as EnergyPlus has
    them.

    :param code: The programs, ``((name, lines), ...)``.
    :param inputs: The inputs of the zone, ``((EMS variable, value), ...)``.
    """
    from accim.sim.ems import program_lines as pl
    from accim.sim.ems.erl import ErlError

    erl, at_the_start = _erl_programs(code)
    if erl is None:
        return 'always'
    found = set()
    for outdoor, (cooling_season, day) in itertools.product((-100, None, 100), ((0, 15), (1, 196))):
        erl.variables = dict(at_the_start)
        erl.local_variables = {name: {} for name in erl.local_variables}
        for name, value in (*inputs, ('CoolingSeason', cooling_season), ('DayOfYear', day), ('CurrentTime', 12)):
            erl.set(name, value)
        try:
            for name, _ in code:
                erl.run(name)
                if name == 'SETAPPLIMITS':
                    if outdoor is None:
                        limits = [erl.get(limit) for limit in ('ACSTall', 'ACSTaul')]
                        outdoor = 15 if None in limits else sum(limits) / 2
                    for metric in ('RMOT', 'PMOT', pl.OUTDOOR_METRIC_VARIABLE):
                        erl.set(metric, outdoor)
            found.add(None not in (erl.get('ACST'), erl.get('AHST')))
        except ErlError:
            found.add(False)
    return 'always' if found == {True} else 'never' if found == {False} else 'sometimes'


@functools.lru_cache(maxsize=32)
def _erl_programs(code: tuple) -> tuple:
    """The interpreter of accim with some EMS programs (``((name, lines), ...)``), and its variables before they run, or
    None if it cannot read them."""
    from accim.sim.ems.erl import ErlProgramSet, ErlSyntaxError, variables_in_programs

    programs = {name: list(lines) for name, lines in code}
    try:
        erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    except ErlSyntaxError:
        return None, None
    return erl, dict(erl.variables)


def _of_accim_1_0_or_earlier(idf) -> bool:
    """Whether a model has the ACCIS of accim 0.x, which has one program with the inputs of all its zones, or that of
    accim 1.0 in mixed mode, whose programs cannot have what the later versions added to it."""
    from accim.sim.ems.auto_opening import check_auto_opening_code

    zone_programs = input_programs(idf)
    if not zone_programs:
        return bool(_inputs_of_zones(idf))
    if idf.getobject('EnergyManagementSystem:Program', 'SetVST') is None:
        return False
    try:
        check_auto_opening_code(idf, zone_programs)
    except ValueError:
        return True
    return False


def warn_of_ventilation_controls(buildings, parameters) -> None:
    """Warn, when the parameters of a study are set, of the ventilation control of its simulations in mixed mode
    (``hvac_mode`` 2) if the study does not give it, and the models have 0:

    - the zones of another HVAC mode get the default of mixed mode, the automatic opening of the windows (4), as with
      :func:`accim.sim.accis.modify_accis` (:func:`modify_HVACmode`, since 2027-01-01; before, they kept the 0);
    - those of the models of :func:`accim.sim.accis.add_accis_to_idf`, which are in mixed mode already, keep the 0, with
      which their windows open in full.

    :param buildings: The models of the study (what is not a model is left out).
    :param parameters: Its parameters, ``{name: options or range}``.
    """
    from accim.sim.accis import _default_ventilation_control

    modes = parameters.get('hvac_mode')
    if 'ventilation_control' in parameters or not isinstance(modes, list) or 2 not in modes:
        return
    changed, kept = {}, {}
    for idf in buildings:
        if hasattr(idf, 'idfobjects') and idf.getobject('EnergyManagementSystem:Program', 'SetVST') is not None:
            for zone, program in input_programs(idf).items():
                inputs = read_inputs(program)
                if _default_ventilation_control(idf, zone, inputs, {'hvac_mode': 2}) is not None:
                    (kept if inputs.get('HVACmode') == 2 else changed)[zone] = None
    if changed:
        warnings.warn(f'The zones {list(changed)} have ventilation control 0 in their models, the default of their '
                      f'HVAC mode, and get that of mixed mode, 4 (the automatic opening of the windows), in the '
                      f'simulations of this study with hvac_mode 2, as with accim.sim.accis.modify_accis(building, '
                      f'hvac_mode=2). To keep 0, with which the windows open in full, give ventilation_control=[0] as '
                      f'a parameter too ([4], to have 4 without this warning).',
                      UserWarning, stacklevel=find_stack_level())
    if kept:
        warnings.warn(f'The zones {list(kept)} have ventilation control 0 in their models, and the simulations of this '
                      f'study with hvac_mode 2 keep it: their windows open in full, and not only as much as each zone '
                      f'needs, which is the default of mixed mode (ventilation_control 4). To have the default, call '
                      f'accim.sim.accis.modify_accis(building, hvac_mode=2) with each model before this. To keep the 0 '
                      f'without this warning, give ventilation_control=[0] as a parameter too.',
                      UserWarning, stacklevel=find_stack_level())


def warn_of_openings(buildings, parameters=None) -> None:
    """Warn of the windows that the automatic opening (``ventilation_control`` 4) opens too much and too little by
    turns, since their area is not in proportion to their opening factor
    (:func:`accim.sim.ems.auto_opening.openings_out_of_proportion`), in the zones that get it from a study, as
    :class:`accim.sim.accis.AddAccis` and :func:`accim.sim.accis.modify_accis` do with those that get it from them
    (since 2027-01-01).

    :param buildings: The models (what is not a model is left out).
    :param parameters: The parameters of the study, ``{name: options or range}``, when they are set: the zones that get
        it from them in some simulation, and not those that have it in their models. None when the study adds the ACCIS
        to the models: the zones that have it.
    """
    from accim.sim.accis import _openings_out_of_proportion, _ventilation_of_another_mode
    from accim.sim.ems.auto_opening import AUTOMATIC_OPENING, warn_openings_out_of_proportion

    def gets_it(idf, zone, inputs) -> bool:
        mode, control = inputs.get('HVACmode'), inputs.get('VentCtrl')
        has_it = mode == 2 and control == AUTOMATIC_OPENING
        if parameters is None or has_it:
            return has_it and parameters is None
        of_mode_2 = _ventilation_of_another_mode(idf, zone, inputs, 2).get('ventilation_control', control)
        return (2 in (parameters.get('hvac_mode') or [mode])
                and AUTOMATIC_OPENING in (parameters.get('ventilation_control') or [of_mode_2]))

    openings = []
    for idf in buildings:
        # (the models of accim 1.0 cannot have it: warn_of_refused_values)
        if (hasattr(idf, 'idfobjects') and idf.getobject('EnergyManagementSystem:Program', 'SetVST') is not None
                and not _of_accim_1_0_or_earlier(idf)):
            zones = [zone for zone, program in input_programs(idf).items() if gets_it(idf, zone, read_inputs(program))]
            openings += itertools.chain.from_iterable(_openings_out_of_proportion(idf, zones).values())
    warn_openings_out_of_proportion(openings)


def modify_ComfStand(idf: besos.IDF_class, value: int):
    """Modifies the ComfStand argument to match the entered value.

    The model gets the EMS code of this comfort standard if it does not have it (the output IDFs of ``AddAccis`` only
    have that of the comfort standards of their zones). With a comfort standard of the registry
    (:mod:`accim.sim.standards`), the zones also get its outdoor metric (and its EMS code, if the EMS calculates it),
    and its regimes if it has several (:func:`accim.sim.ems.custom_regimes.set_standard_regimes`, which removes them
    from the zones when they get another comfort standard).
    With the built-in ones whose outdoor metric EnergyPlus does not calculate (4, 5, 6, 9, 13 to 16 and 21,
    :data:`accim.sim.ems.standard_lines.BUILT_IN_METRICS`), the zones get their outdoor metric (the arithmetic mean of
    the 7 previous days with IND IMAC R 7DRM, 9, for instance), and the EMS code that calculates it (it begins with the
    running mean of ASHRAE 55 of EnergyPlus, with a warning, unless the programs of the outdoor metric of the model
    begin with the values of a weather file).
    With JPN Rijal and JPN Aqilah 2025 (3 and 23), the zones get the running mean of EN 16798-1 with α = 0.8 if the
    programs of the outdoor metric of the model begin with the values of a weather file (AddAccis or ``modify_accis``
    with ``epw``), or the RMOT of EnergyPlus otherwise; and with the latter, its static setpoints (20 and 28 °C, unless
    a parameter ``static_heating_setpoint`` or ``static_cooling_setpoint`` gave them before).
    The models of earlier versions of accim do not have the comfort standards defined by their data (JPN Aqilah 2025,
    23, and those of the registry): a ``ValueError`` says so.
    INT Sun2026 SET (24) cannot be given to a model whose zones do not have it (a ``ValueError``): its setpoints are
    those of a hook and of the feedback of the EMS that follows them, whose objects the model needs (those of the
    output IDFs of AddAccis with that comfort standard, and those of the models of the parameters type ``'sun2026
    setpoints'``).
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_ComfStand` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_ComfStand(idf=..., value=...)
    """
    from accim.sim.standards import definition_of

    _check_hook_standard(idf, value)
    if not _zone_programs(idf) and definition_of(value) is not None:
        raise ValueError(f'The model has the ACCIS of an earlier version of accim, which does not have the EMS code of '
                         f'the comfort standard {value}. Add the ACCIS with this version of accim to the model without '
                         f'it.')
    from accim.sim.ems.custom_regimes import set_standard_regimes

    previous = {zone: read_inputs(program).get('ComfStand') for zone, program in input_programs(idf).items()}
    _set_inputs(idf, {'ComfStand': value})
    if input_programs(idf):
        from accim.sim.ems.outdoor_metric import initial_running_means, set_initial_running_means

        began = initial_running_means(idf)
        # The regimes of the comfort standards of the registry with regimes, before their outdoor metric
        regimes_changed = set_standard_regimes(idf, previous)
        _write_code_of_earlier_versions_again(idf, value)
        add_comfort_standard_code(idf, [value])
        # The outdoor metric of the comfort standards with their own: those of the registry, and the built-in ones whose
        # outdoor metric the EMS calculates (accim.sim.ems.standard_lines.BUILT_IN_METRICS)
        from accim.sim.ems.outdoor_metric import standards_of_earlier_versions
        from accim.sim.ems.standard_lines import left_metric_inputs, own_metric_inputs, weather_file_metric

        # (not in the models of accim 1.0 and 1.1 with their code, which stays and reads PMOT)
        own_metric = None if int(value) in standards_of_earlier_versions(idf) else own_metric_inputs(value)
        if own_metric is not None:
            _set_outdoor_metric_inputs(idf, own_metric)
        else:
            # The zones that leave one of the latter with its outdoor metric do not keep it (the custom model would
            # inherit it): 'pmot', unless a parameter of the outdoor metric gave them another one before
            left = False
            for zone, program in input_programs(idf).items():
                inputs = left_metric_inputs(previous.get(zone), value, read_inputs(program))
                if inputs is not None:
                    set_inputs(program, inputs)
                    left = True
            if left or regimes_changed:
                _refresh_outdoor_metric_code(idf)
        if has_static_setpoints(value):
            # The static setpoints of JPN Aqilah 2025 that the zones do not have yet (a parameter of the static
            # setpoints applied before keeps its value)
            for program in input_programs(idf).values():
                current = read_inputs(program)
                missing = [f'set {name} = {default}' for name, default in zip(STATIC_INPUTS, STATIC_DEFAULTS)
                           if name not in current]
                if missing:
                    set_program_lines(program, [str(line).strip() for line in program.fieldvalues[2:]] + missing)
        if weather_file_metric(value) is not None:
            # JPN Rijal and JPN Aqilah 2025: the outdoor metric of the weather file of the model
            _refresh_outdoor_metric_code(idf)
        set_initial_running_means(idf, began)


def _write_code_of_earlier_versions_again(idf, value: int) -> None:
    """Write the EMS code of the comfort standards of a model of accim 1.0 or 1.1 again with this version, with a
    warning, if it is another one: a study with the parameter ``comfort_standard`` would have the runs of the comfort
    standards of the model with the code of that version, and those of the others with this one. And so with the size of
    the HVAC systems (:func:`_size_with_the_design_days`).

    :param value: The comfort standard that the zones have just got.
    """
    from accim.sim.ems.programs import changes_of_the_code, set_comfort_standard_code
    from accim.sim.ems.setast import MODULAR_COMFORT_MODES, subprogram_comfort_standards

    numbers = subprogram_comfort_standards(idf)
    modes = {number: MODULAR_COMFORT_MODES[number] for number in numbers if number in MODULAR_COMFORT_MODES}
    changes = changes_of_the_code(idf, modes, modes)
    size = _size_with_the_design_days(idf)
    if changes:
        set_comfort_standard_code(idf, numbers | {int(value)})
        warnings.warn(f'The model has the ACCIS of an earlier version of accim: in the runs of the parameter '
                      f'comfort_standard, the EMS code of its comfort standards is written again with this version, so '
                      f'that all of them have the same.{changes}{size}', stacklevel=find_stack_level())
    elif size:
        warnings.warn(f'The model has the ACCIS of an earlier version of accim.{size}', stacklevel=find_stack_level())


def _size_with_the_design_days(idf) -> str:
    """Add to a model of accim 1.0 or 1.1 the EMS program with which EnergyPlus sizes the HVAC systems with the mean
    outdoor temperature of the design days (:mod:`accim.sim.ems.design_day_mean`), and return what a warning says of it
    ('' if the model has it already, or if its systems are not sized with that mean:
    :func:`accim.sim.ems.design_day_mean.sized_with_the_design_days`). In a study with the parameter of the comfort
    standard, or with those of the outdoor metric of the custom model, the runs whose outdoor mean the EMS calculates
    get it with the code of their mean: those of the means of EnergyPlus have it too, so that the systems of all of them
    are sized alike."""
    from accim.sim.ems.design_day_mean import PROGRAM, add_design_day_mean, sized_with_the_design_days

    names = {str(program.Name).strip().upper() for program in idf.idfobjects['EnergyManagementSystem:Program']}
    if PROGRAM.upper() in names or 'INITASTVARIABLES' not in names:
        return ''
    add_design_day_mean(idf)
    if not sized_with_the_design_days(idf):
        return ''
    return (' EnergyPlus sizes the HVAC systems of the runs of this parameter with the mean outdoor temperature of the '
            'design days, as in the models of this version, and not with 0 °C.')


def _refresh_outdoor_metric_code(idf) -> None:
    """Write the EMS code of the outdoor metric where the model needs it, keeping its programs if they can be kept
    (:func:`accim.sim.ems.outdoor_metric.outdoor_metric_needed`): JPN Rijal and JPN Aqilah 2025 use the outdoor metric
    of the weather file if the programs of the model begin with its values (:func:`accim.sim.accis.modify_accis` or
    AddAccis with ``epw``)."""
    from accim.sim.ems.outdoor_metric import has_outdoor_metric_code, outdoor_metric_needed, set_outdoor_metric_code
    from accim.sim.ems.programs import code_comfort_standards

    enabled = outdoor_metric_needed(idf, code_comfort_standards(idf))
    if enabled or has_outdoor_metric_code(idf):
        set_outdoor_metric_code(idf, enabled)


def check_setpoint_pairs(idf) -> None:
    """Check the values of the zones of a model that have to agree with each other, in the zones where they are used:

    - the minimum heating setpoint (AHSTmin) and the maximum cooling setpoint (ACSTmax), and the static heating and
      cooling setpoints (StaticAHST and StaticACST), which must not cross, with the tolerance of the setpoints (the
      static ones, since 2027-01-01, if the thermostats get them:
      :func:`accim.sim.ems.static_setpoints.check_thermostat_setpoints`);
    - since 2026-12-31, the HVAC mode and the ventilation control: natural ventilation (1) has only 0 and 1. EnergyPlus
      stops with the others;
    - the largest and the smallest difference between the temperatures of the opening factor of the windows. EnergyPlus
      stops if they are equal, since the EMS divides by their difference; if they are the other way round, the factor
      goes from 1 to the smallest one at once, and not little by little from one difference to the other;
    - the window of the limiter of the drift of the setpoints (``drift_mode`` 2) and the tolerance of the setpoints,
      with which the thermostats have crossed setpoints and EnergyPlus stops;
    - the limits of the outdoor temperature of the custom model (comfort standard 99) and of its regimes: a setpoint
      whose lower limit is above its upper one does not follow the outdoor temperature. It only has the values of the
      two limits;
    - since 2027-01-01, the comfort standard, the category and the comfort mode, if the EMS never has setpoints with
      them (:func:`get_valid_param_combinations`): EnergyPlus stops.

    The parameters of a study are written one after the other, so the first value of a new pair can cross the old value
    of the second one: the simulations of the parametric module write them without looking at the other one (the
    modifiers with ``check_pair=False``, :func:`accim.parametric_and_optimisation.params_dicts.study_modifier`), and
    call this function with the model of each simulation, when it has all of them, before EnergyPlus runs it. The values
    can be those of the parameters or those that the model has. In a parametric study, the simulation is one that has
    failed, with this message; in an optimisation, a candidate without objectives.

    :param idf: The model (what is not a model with the ACCIS has no pairs; those of accim 0.x have the ones of the HVAC
        mode, of the opening factor and of the custom model).
    :raises ValueError: If the values of a pair do not agree in a zone, with both of them.
    """
    if not hasattr(idf, 'idfobjects'):
        return
    regimes_of_zones, valid = _regimes_of_zones(idf), get_valid_param_combinations()
    for zone, inputs in _inputs_of_zones(idf).items():
        error, when = _combination_without_setpoints(idf, inputs, valid)
        if error and when == 'never':
            raise ValueError(f'{error[0].upper()}{error[1:]}, so the EMS has no setpoints{_of_zone(zone)}. '
                             f'{_VALID_COMBINATIONS}.')
        _check_zone_pairs(idf, inputs, regimes_of_zones.get(zone.upper(), ()), zone)


def _check_zone_pairs(idf, inputs: dict, regimes, zone: str) -> None:
    """Check the pairs of a zone (:func:`check_setpoint_pairs`).

    :param idf: The model.
    :param inputs: The inputs of the zone, ``{EMS variable: value}`` (:func:`_inputs_of_zones`).
    :param regimes: The regimes of its custom model, or None if they cannot be read (:func:`_regimes_of_zones`).
    :param zone: Its name, for the messages.
    :raises ValueError: If the values of a pair do not agree.
    """
    _check_zone_ventilation(idf, inputs, zone)
    _check_zone_drift_window(inputs, zone)
    if inputs.get('ComfStand') == 99 and regimes is not None:
        check_regime_limits(regimes, zone)
        if not has_regime_always(regimes):
            check_custom_limits({name: inputs.get(variable)
                                 for name, (variable, _) in CUSTOM_MODEL_VARIABLES.items()}, zone)
    # An expression that the user wrote in the program, whose value only EnergyPlus knows
    expressions = {name for name, value in inputs.items() if isinstance(value, str)}
    if not expressions & {'AHSTmin', 'ACSTmax'}:
        _check_zone_setpoint_limits(inputs, zone)
    if any(name in inputs for name in STATIC_INPUTS) and not expressions & set(STATIC_INPUTS):
        check_static_setpoints(*(inputs.get(name, default)
                                 for name, default in zip(STATIC_INPUTS, STATIC_DEFAULTS)), where=zone)
    check_thermostat_setpoints(inputs, zone)


def _inputs_of_zones(idf) -> dict:
    """The inputs of the ACCIS of a model, ``{zone: {EMS variable: value}}``: those of its programs SetInputData_<zone>
    or, in the models of accim 0.x, those of all the zones, with '' as their name, from the lines where they are. A
    value is a number, or the text of an expression that somebody has written there."""
    zone_programs = input_programs(idf)
    if zone_programs:
        return {zone: read_inputs(program) for zone, program in zone_programs.items()}
    programs = {program.Name: program for program in idf.idfobjects['EnergyManagementSystem:Program']}
    inputs = {}
    for variable, (name, number, written) in _EARLIER_VERSION_LINES.items():
        if name in programs:
            line = SimpleNamespace(fieldvalues=['', '', getattr(programs[name], f'Program_Line_{number}', '')])
            inputs.update({variable: value for found, value in read_inputs(line).items() if found == written})
    return {'': inputs} if inputs else {}


def _regimes_of_zones(idf) -> dict:
    """The regimes of the custom model of the zones of a model that have them, by the names of the zones in capitals
    (:func:`accim.sim.ems.custom_regimes.custom_regimes_of`), or None for all of them if the program of one has been
    edited and cannot be read."""
    from accim.sim.ems.custom_regimes import custom_regimes_of, has_custom_regimes

    if not has_custom_regimes(idf):
        return {}
    try:
        return {zone.upper(): regimes for zone, regimes in custom_regimes_of(idf).items()}
    except ValueError:
        return {zone.upper(): None for zone in input_programs(idf)}


def _check_zone_ventilation(idf, inputs: dict, zone: str) -> None:
    """Check the ventilation control and the opening factor of the windows of a zone, if the model is in mixed mode (the
    others have the inputs too, or some of them, which mean nothing there).

    The two differences of the opening factor are looked at where they change something: in the zones with windows. If
    they are equal, always, since their EMS programs divide by zero whatever the HVAC mode and the ventilation control
    are. If they are the other way round, only with those that use the opening factor: natural ventilation, and the
    controls 2 and 3 of mixed mode (with the others, the results are the same)."""
    mode, control = inputs.get('HVACmode'), inputs.get('VentCtrl')
    wrong_control = mode == 1 and control in (2, 3, 4)
    largest, smallest = inputs.get('MaxTempDiffVOF'), inputs.get('MinTempDiffVOF')
    wrong_factor = isinstance(largest, (int, float)) and isinstance(smallest, (int, float)) and (
        largest == smallest or (largest < smallest and (mode == 1 or (mode == 2 and control in (2, 3)))))
    # (the model is looked at last: a large one has thousands of objects, and the values are most often right)
    if not (wrong_control or wrong_factor) or idf.getobject('EnergyManagementSystem:Program', 'SetVST') is None:
        return
    if wrong_control:
        raise ValueError(f'Natural ventilation (hvac_mode 1) has the ventilation controls 0 and 1 only, so no '
                         f'simulation can have ventilation_control {control:g} with it{_of_zone(zone)}: 2, 3 and 4 '
                         f'are those of mixed mode (hvac_mode 2).')
    if _opens_windows(idf, zone):
        check_opening_factor(dict(zip(_OPENING_FACTOR, (largest, smallest, 1))), zone)


def _opens_windows(idf, zone: str) -> bool:
    """Whether the ACCIS of a model opens the windows of a zone ('': of some zone, in the models of accim 0.x)."""
    from accim.sim.ems.programs import zone_windows

    if zone:
        return bool(zone_windows(idf, zone))
    return any(str(program.Name).upper().startswith('SETMYVOF_')
               for program in idf.idfobjects['EnergyManagementSystem:Program'])


def _check_zone_drift_window(inputs: dict, zone: str) -> None:
    """Check the window of the limiter of the drift of the setpoints of a zone against the tolerance of the setpoints
    (:func:`accim.sim.ems.drift_limiter.check_window_width`), if its thermostats have the setpoints: not with natural
    ventilation (HVAC mode 1), with which EnergyPlus runs whatever they are."""
    if inputs.get('DriftMode') != DRIFT_MODES['window'] or inputs.get('HVACmode') == 1:
        return
    values = [inputs.get(variable) for variable in ('DeltaHeat', 'DeltaCool', 'AHSTtol')]
    if all(isinstance(value, (int, float)) for value in values):
        check_window_width(*values, where=zone)


def _check_zone_setpoint_limits(inputs: dict, zone: str) -> None:
    """Check the minimum and the maximum of the setpoints of a zone, with the tolerance of its setpoints: its thermostat
    gets the minimum plus the tolerance and the maximum minus it (finding A19 of the self-audit of 2026-11-11)."""
    tolerance = inputs.get('AHSTtol')
    check_setpoint_limits(inputs.get('AHSTmin'), inputs.get('ACSTmax'), where=zone,
                          setpoint_tolerance=tolerance if isinstance(tolerance, (int, float)) else None)


def _set_static_setpoint(idf, variable: str, value: float, check_pair: bool = True) -> None:
    """Set the static heating (StaticAHST) or cooling (StaticACST) setpoint of JPN Aqilah 2025 (and of INT Sun2026
    SET, in the timesteps without the setpoints of its hook) in all the zones of a model of accim 1.0.0 or later,
    adding the line to the programs SetInputData_<zone> that do not have it (:mod:`accim.sim.ems.static_setpoints`).
    The zones of the other comfort standards ignore it, and keep it if a parameter ``comfort_standard`` applied after
    it gives them JPN Aqilah 2025.

    :param check_pair: False to write the value without looking at the other setpoint, which another parameter of the
        study may change (:func:`check_setpoint_pairs` looks at both before the simulation).
    :raises ValueError: If the model has the ACCIS of an earlier version (or the changeover of a development one), the
        value is not a number, or the static heating setpoint of a zone would not be lower than its static cooling
        setpoint, also with the tolerance of its setpoints if its thermostat gets them
        (:func:`accim.sim.ems.static_setpoints.check_thermostat_setpoints`).
    """
    zone_programs = _zone_programs(idf)
    if not zone_programs:
        raise ValueError('The model has the ACCIS of an earlier version of accim, which does not have JPN Aqilah 2025, '
                         'whose static setpoints these are. Add the ACCIS with this version of accim to the model '
                         'without it.')
    for zone, program in zone_programs.items() if check_pair else ():
        current = read_inputs(program)
        values = {name: current.get(name, default) for name, default in zip(STATIC_INPUTS, STATIC_DEFAULTS)}
        values[variable] = value
        check_static_setpoints(*(values[name] for name in STATIC_INPUTS), where=zone)
        check_thermostat_setpoints({**current, **values}, zone)
    for program in zone_programs.values():
        if set_inputs(program, {variable: value}):
            set_program_lines(program, [str(line).strip() for line in program.fieldvalues[2:]]
                              + [f'set {variable} = {value}'])


def modify_StaticAHST(idf: besos.IDF_class, value: float, check_pair: bool = True):
    """Modifies the static heating setpoint of JPN Aqilah 2025 (``static_heating_setpoint``, the input StaticAHST) of
    all the zones (°C): its setpoint in comfort mode 0, and out of the applicability limits in comfort mode 1 (decision
    D2 of accim 1.2.0, :mod:`accim.sim.ems.static_setpoints`). It is also that of the zones of INT Sun2026 SET (24) in
    the timesteps without the setpoints of its hook or of the feedback of the EMS. The other comfort standards ignore
    it.

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The static heating setpoint (°C).
    :param check_pair: True (the default) to raise a ValueError if it is not lower than the static cooling setpoint
        that a zone has, or if the two cross with the tolerance of its setpoints. False to write it without looking, as
        the studies do: another parameter may change the other one, and :func:`check_setpoint_pairs` looks at both
        before each simulation.

    Usage
    -----
    Use `modify_StaticAHST` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_StaticAHST(idf=..., value=19)
    """
    _set_static_setpoint(idf, 'StaticAHST', value, check_pair)


def modify_StaticACST(idf: besos.IDF_class, value: float, check_pair: bool = True):
    """Modifies the static cooling setpoint of JPN Aqilah 2025 (``static_cooling_setpoint``, the input StaticACST) of
    all the zones (°C), as :func:`modify_StaticAHST`.

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The static cooling setpoint (°C).
    :param check_pair: As in :func:`modify_StaticAHST`.

    Usage
    -----
    Use `modify_StaticACST` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_StaticACST(idf=..., value=27)
    """
    _set_static_setpoint(idf, 'StaticACST', value, check_pair)


def _set_setpoint_limit(idf, variable: str, value: float, check_pair: bool = True) -> None:
    """Set the minimum heating setpoint (AHSTmin) or the maximum cooling setpoint (ACSTmax) of all the
    zones of a model of accim 1.0.0 or later, adding the lines that their programs SetInputData_<zone> do not have,
    and the programs ApplySetpointLimits_<zone> (:mod:`accim.sim.ems.setpoint_limits`).

    :param check_pair: False to write the value without looking at the other limit, which another parameter of the
        study may change (:func:`check_setpoint_pairs` looks at both before the simulation).
    :raises ValueError: If the model has the ACCIS of an earlier version (or the changeover of a development one), the
        value is not a number, or the minimum of a zone would not be lower than its maximum (or its maximum less than
        twice the tolerance of its setpoints above its minimum).
    """
    zone_programs = _zone_programs(idf)
    if not zone_programs:
        raise ValueError('The model has the ACCIS of an earlier version of accim, whose setpoints have neither minimum '
                         'nor maximum. Add the ACCIS with this version of accim to the model without it.')
    for zone, program in zone_programs.items() if check_pair else ():
        _check_zone_setpoint_limits({**read_inputs(program), variable: value}, zone)
    for program in zone_programs.values():
        if set_inputs(program, {variable: value}):
            set_program_lines(program, [str(line).strip() for line in program.fieldvalues[2:]]
                              + [f'set {variable} = {value}'])
    set_setpoint_limits_code(idf)


def modify_AHSTmin(idf: besos.IDF_class, value: float, check_pair: bool = True):
    """Modifies the minimum heating setpoint (``heating_setpoint_minimum``, the input AHSTmin) of all the zones:
    their heating setpoint is not lower than the value (°C), whatever the comfort standard and the comfort mode are
    (EN 16798-1:2019 applies in winter the minimums of its Table B.2, ``accim.constants.EN16798_TABLE_B2``).

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The minimum (°C).
    :param check_pair: True (the default) to raise a ValueError if it is not lower than the maximum cooling setpoint
        that a zone has (or less than twice the tolerance of its setpoints below it). False to write it without
        looking, as the studies do: another parameter may change the maximum, and :func:`check_setpoint_pairs` looks
        at both before each simulation.

    Usage
    -----
    Use `modify_AHSTmin` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_AHSTmin(idf=..., value=20)
    """
    _set_setpoint_limit(idf, 'AHSTmin', value, check_pair)


def modify_ACSTmax(idf: besos.IDF_class, value: float, check_pair: bool = True):
    """Modifies the maximum cooling setpoint (``cooling_setpoint_maximum``, the input ACSTmax) of all the zones:
    their cooling setpoint is not higher than the value (°C), whatever the comfort standard and the comfort mode are
    (the maximums of Table B.2 of EN 16798-1:2019).

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The maximum (°C).
    :param check_pair: As in :func:`modify_AHSTmin`.

    Usage
    -----
    Use `modify_ACSTmax` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_ACSTmax(idf=..., value=26)
    """
    _set_setpoint_limit(idf, 'ACSTmax', value, check_pair)


# The names of the development of accim 1.2.0, renamed before its release (decision 8 of block F)
modify_AHSTfloor = deprecated_alias(modify_AHSTmin, 'param_accis.modify_AHSTfloor', 'param_accis.modify_AHSTmin',
                                    version='1.2.0')
modify_ACSTceil = deprecated_alias(modify_ACSTmax, 'param_accis.modify_ACSTceil', 'param_accis.modify_ACSTmax',
                                   version='1.2.0')


def _set_outdoor_metric_input(idf, variable: str, value) -> None:
    """Set an input of the outdoor metric of the custom model (``CustAST_metric``, ``CustAST_alpha`` or
    ``CustAST_days``) in all the zones of a model of accim 1.0.0 or later, adding the line to the programs
    SetInputData_<zone> that do not have it, and write the EMS code of the outdoor metric where the model needs it, as
    :func:`accim.sim.accis.modify_accis` does (:func:`accim.sim.ems.outdoor_metric.set_outdoor_metric_code`): the
    programs of the model are kept if they can be (with the values of the weather file with which they begin, if
    ``modify_accis`` gave them ``epw``); otherwise they begin with the running mean of ASHRAE 55 of EnergyPlus, with a
    warning, and 'monthly_mean' raises a ValueError.

    The parametric module applies the parameters of a sample one after the other: while the metric of the zones is
    'pmot' and the model has no EMS code of the outdoor metric, the inputs stay in SetInputData_<zone> (as local
    variables of the program, which Erl does not need to declare), so that a ``custom_alpha`` or ``custom_days`` given
    before ``custom_outdoor_metric`` is kept when the metric gets the code.

    :raises ValueError: If the model has the ACCIS of an earlier version (or the changeover of a development one), or a
        value is not valid.
    """
    _set_outdoor_metric_inputs(idf, {variable: value})


def _set_outdoor_metric_inputs(idf, inputs: dict) -> None:
    """Set some inputs of the outdoor metric (``{EMS variable: value}``) in all the zones of a model, and write the EMS
    code of the outdoor metric where the model needs it (see :func:`_set_outdoor_metric_input`)."""
    from accim.sim.ems.outdoor_metric import (check_outdoor_metric_arguments, initial_running_means,
                                              set_initial_running_means)

    zone_programs = _zone_programs(idf)
    if not zone_programs:
        raise ValueError('The model has the ACCIS of an earlier version of accim, whose custom model only has the '
                         "outdoor metric 'pmot'. Add the ACCIS with this version of accim to the model without it.")
    defaults = {'CustAST_metric': 'pmot', 'CustAST_alpha': 0.8, 'CustAST_days': 30}
    for zone, program in zone_programs.items():
        values = {name: read_inputs(program).get(name, default) for name, default in defaults.items()}
        values.update(inputs)
        check_outdoor_metric_arguments(values['CustAST_metric'], values['CustAST_alpha'], values['CustAST_days'],
                                       where=zone)
    size = _size_with_the_design_days(idf)
    if size:
        warnings.warn(f'The model has the ACCIS of an earlier version of accim.{size}', stacklevel=find_stack_level())
    began = initial_running_means(idf)
    for program in zone_programs.values():
        missing = set_inputs(program, inputs)
        if missing:
            set_program_lines(program, [str(line).strip() for line in program.fieldvalues[2:]]
                              + [f'set {variable} = {inputs[variable]}' for variable in inputs if variable in missing])
    _refresh_outdoor_metric_code(idf)
    # The running mean of the zones with another alpha begins with the value of the weather file for it
    set_initial_running_means(idf, began)


def modify_CustAST_metric(idf: besos.IDF_class, value):
    """Modifies the outdoor metric of the custom model (``custom_outdoor_metric``, the input CustAST_metric) of all the
    zones: its name or its code (:data:`accim.sim.ems.outdoor_metric.OUTDOOR_METRICS`: 'pmot' 0, 'rmot' 1,
    'rmot_alpha' 2, 'rmot_7day' 3, 'daily_mean' 4, 'ndrm' 5, 'monthly_mean' 6, 'te_ref_nl' 7), such as the options of
    the parametric module (numbers). The model gets the EMS code of the outdoor metric if a zone needs it (proposal
    B1); the metrics that the EMS calculates begin with the running mean of ASHRAE 55 of EnergyPlus (with a warning),
    unless the model has the programs of the outdoor metric with the values of a weather file
    (:func:`accim.sim.accis.modify_accis` with ``epw``), and 'monthly_mean' needs them. T0 of 'te_ref_nl' is that of the
    day itself only in the models whose programs read the Schedule:File object of the weather file (those made with
    'te_ref_nl' and ``epw``); otherwise it is that of the previous day, and programs that begin with the values of a
    weather file without that object are written again, beginning with PMOT (task H2 of the review of accim 1.2.0).

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The name or the code of the metric.

    Usage
    -----
    Use `modify_CustAST_metric` within ACCIM parametric and optimisation workflows (parameters type 'accim custom
    model').

    Examples
    --------
    result = modify_CustAST_metric(idf=..., value=2)
    """
    from accim.sim.ems.outdoor_metric import metric_code

    _set_outdoor_metric_input(idf, 'CustAST_metric', metric_code(value))


def modify_CustAST_alpha(idf: besos.IDF_class, value: float):
    """Modifies the alpha of the running mean of the outdoor metric 'rmot_alpha' of the custom model (``custom_alpha``,
    the input CustAST_alpha) of all the zones: between 0 and 1 (not included); it warns outside 0.6 to 0.9 with
    'rmot_alpha' (ASHRAE 55-2020, 5.4.2.1; EN 16798-1 recommends 0.8).

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The alpha.

    Usage
    -----
    Use `modify_CustAST_alpha` within ACCIM parametric and optimisation workflows (parameters type 'accim custom
    model').

    Examples
    --------
    result = modify_CustAST_alpha(idf=..., value=0.7)
    """
    _set_outdoor_metric_input(idf, 'CustAST_alpha', value)


def modify_CustAST_days(idf: besos.IDF_class, value: float):
    """Modifies the number of previous days of the outdoor metric 'ndrm' of the custom model (``custom_days``, the
    input CustAST_days) of all the zones, rounded to the nearest integer (the samples of a range of the parametric
    module are not integers); it warns outside 7 to 30 days with 'ndrm' (ASHRAE 55-2020, 5.4.2.1).

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The number of days.

    Usage
    -----
    Use `modify_CustAST_days` within ACCIM parametric and optimisation workflows (parameters type 'accim custom
    model').

    Examples
    --------
    result = modify_CustAST_days(idf=..., value=7)
    """
    import numbers

    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f'custom_days must be a number of days, not {value!r}.')
    _set_outdoor_metric_input(idf, 'CustAST_days', int(round(value)))


def modify_custom_regime(idf: besos.IDF_class, value: float, regime: int, field: str):
    """Modifies a coefficient of a regime of the custom model (``custom_regimes``, proposal B2 of accim 1.2.0) in all
    the zones that have the regimes (their programs SelectCustomRegime_<zone>, see
    :mod:`accim.sim.ems.custom_regimes`), as the parameters ``custom_regime_<regime>_<field>`` and the classes of
    ``custom_regime_parameters`` (:mod:`accim.parametric_and_optimisation.parameters`) do: the model must have the
    regimes already (``custom_regimes`` of :func:`accim.sim.accis.modify_accis`), and each regime keeps its condition.

    :param idf: The eppy or besos IDF class instance, with the regimes of the custom model.
    :param value: The value of the coefficient.
    :param regime: The number of the regime, from 1 (in the order of priority of the regimes).
    :param field: The coefficient: a field of :class:`accim.sim.arguments.CustomRegime` ('slope', 'intercept',
        'cooling_offset', 'heating_offset', 'cooling_lower_limit', 'cooling_upper_limit', 'heating_lower_limit' or
        'heating_upper_limit').
    :raises ValueError: If the field is not a coefficient, the model has no regimes, a zone has fewer regimes, or the
        model has the changeover of a development version of accim.

    Usage
    -----
    Use `modify_custom_regime` within ACCIM parametric and optimisation workflows (parameters type 'accim custom
    model'), through the parameters ``custom_regime_<regime>_<field>``.

    Examples
    --------
    result = modify_custom_regime(idf=..., value=0.33, regime=1, field='slope')
    """
    import dataclasses

    from accim.sim.ems.custom_regimes import (REGIME_INPUTS, custom_regimes_of, set_zone_custom_regimes,
                                              standard_regimes)

    if field not in REGIME_INPUTS:
        raise ValueError(f'{field!r} is not a coefficient of a regime of the custom model: {list(REGIME_INPUTS)}.')
    # The regimes of the comfort standards of the registry with regimes are those of their definitions
    standards = {zone: read_inputs(program).get('ComfStand') for zone, program in _zone_programs(idf).items()}
    regimes_by_zone = {zone: regimes for zone, regimes in custom_regimes_of(idf).items()
                       if standard_regimes(standards.get(zone)) is None}
    if not regimes_by_zone:
        raise ValueError('The model has no regimes of the custom model: give them first with custom_regimes '
                         '(accim.sim.accis.modify_accis).')
    for zone, regimes in regimes_by_zone.items():
        if isinstance(regime, bool) or not isinstance(regime, int) or not 1 <= regime <= len(regimes):
            raise ValueError(f'The zone {zone!r} has {len(regimes)} regimes of the custom model, so it has no regime '
                             f'{regime!r}.')
    for zone, regimes in regimes_by_zone.items():
        changed = list(regimes)
        changed[regime - 1] = dataclasses.replace(changed[regime - 1], **{field: value})
        set_zone_custom_regimes(idf, zone, changed)


def modify_CustAST_ACSTaul(idf: besos.IDF_class, value: float):
    """Modifies the CustAST_ACSTaul argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_ACSTaul` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_ACSTaul(idf=..., value=...)
    """
    _set_inputs(idf, {'CustAST_ACSTaul': value})


def modify_CustAST_ACSTall(idf: besos.IDF_class, value: float):
    """Modifies the CustAST_ACSTall argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_ACSTall` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_ACSTall(idf=..., value=...)
    """
    _set_inputs(idf, {'CustAST_ACSTall': value})


def modify_CustAST_AHSTaul(idf: besos.IDF_class, value: float):
    """Modifies the CustAST_AHSTaul argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_AHSTaul` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_AHSTaul(idf=..., value=...)
    """
    _set_inputs(idf, {'CustAST_AHSTaul': value})


def modify_CustAST_AHSTall(idf: besos.IDF_class, value: float):
    """Modifies the CustAST_AHSTall argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_AHSTall` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_AHSTall(idf=..., value=...)
    """
    _set_inputs(idf, {'CustAST_AHSTall': value})


def modify_CustAST_ASTall(idf: besos.IDF_class, value: float):
    """Modifies the CustAST_ACSTall and CustAST_AHSTall arguments to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_ASTall` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_ASTall(idf=..., value=...)
    """
    _set_inputs(idf, {'CustAST_ACSTall': value, 'CustAST_AHSTall': value})


def modify_CustAST_ASTaul(idf: besos.IDF_class, value: float):
    """Modifies the CustAST_ACSTaul and CustAST_AHSTaul arguments to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_ASTaul` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_ASTaul(idf=..., value=...)
    """
    _set_inputs(idf, {'CustAST_ACSTaul': value, 'CustAST_AHSTaul': value})


def modify_CustAST_m(idf: besos.IDF_class, value: float):
    """Modifies the CustAST_m argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_m` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_m(idf=..., value=...)
    """
    _set_inputs(idf, {'m': value})


def modify_CustAST_n(idf: besos.IDF_class, value: float):
    """Modifies the CustAST_n argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_n` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_n(idf=..., value=...)
    """
    _set_inputs(idf, {'n': value})


def modify_CustAST_ACSToffset(idf: besos.IDF_class, value: float):
    """Modifies the ACSToffset argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_ACSToffset` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_ACSToffset(idf=..., value=...)
    """
    _set_inputs(idf, {'CustAST_ACSToffset': value})


def modify_CustAST_AHSToffset(idf: besos.IDF_class, value: float):
    """Modifies the AHSToffset argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_AHSToffset` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_AHSToffset(idf=..., value=...)
    """
    _set_inputs(idf, {'CustAST_AHSToffset': value})


def modify_CustAST_ASToffset(idf: besos.IDF_class, value: float):
    """Modifies the ACSToffset and AHSToffset arguments symmetrically to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CustAST_ASToffset` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CustAST_ASToffset(idf=..., value=...)
    """
    _set_inputs(idf, {'CustAST_ACSToffset': value, 'CustAST_AHSToffset': -value})


def modify_CAT(idf: besos.IDF_class, value: int):
    """Modifies the CAT argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CAT` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CAT(idf=..., value=...)
    """
    # That of the zones of comfort standard 24 (INT Sun2026 SET) is that of its hook
    _check_hook_standard_input(idf, 'category', 'CAT', value)
    _set_inputs(idf, {'CAT': value})
    _add_missing_setpoints(idf)


def modify_CATcoolOffset(idf: besos.IDF_class, value: float):
    """Modifies the CATcoolOffset argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CATcoolOffset` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CATcoolOffset(idf=..., value=...)
    """
    _set_inputs(idf, {'CATcoolOffset': value})


def modify_CATheatOffset(idf: besos.IDF_class, value: float):
    """Modifies the CATheatOffset argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_CATheatOffset` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CATheatOffset(idf=..., value=...)
    """
    _set_inputs(idf, {'CATheatOffset': value})


def modify_ComfMod(idf: besos.IDF_class, value: float):
    """Modifies the ComfMod argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_ComfMod` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_ComfMod(idf=..., value=...)
    """
    # That of the zones of comfort standard 24 (INT Sun2026 SET) is that of its hook
    _check_hook_standard_input(idf, 'comfort_mode', 'ComfMod', value)
    # Without the noise of the floats: the EMS compares it with 1.2, and 1.2000000000000002 would have no setpoints
    without_noise = float(f'{value:.12g}') if isinstance(value, float) else value
    _set_inputs(idf, {'ComfMod': value if without_noise == value else without_noise})
    _add_missing_setpoints(idf)


def _add_missing_setpoints(idf) -> None:
    """Write the EMS code of the comfort standards of the zones again if it does not set the setpoints of their category
    and comfort mode: those of the models of accim 1.0 and 1.1 do not have the ones that accim 1.2.0 added
    (:func:`accim.sim.ems.programs.standards_without_setpoints`)."""
    standards = zone_comfort_standards(idf)
    if standards and None not in standards:
        add_comfort_standard_code(idf, standards)


def modify_HVACmode(idf: besos.IDF_class, value: int):
    """Modifies the HVACmode argument to match the entered value.

    The zones that change to natural ventilation (1) or to mixed mode (2) also get the arguments of the ventilation that
    nobody has given them, those of :func:`accim.sim.accis.modify_accis` (since 2027-01-01, but for the first one with
    natural ventilation, since 2026-12-31):

    - the ventilation control of their new mode, if they have the default of the one that they had: 0 in natural
      ventilation, which does not have the automatic opening of the windows, and 4, the automatic opening, in mixed
      mode;
    - an offset of the ventilation setpoint of 0 K, a minimum outdoor temperature offset of 50 K and a maximum wind
      speed of 50 m/s, if they have the arguments of the output IDFs of :class:`accim.sim.accis.AddAccis` in full
      air conditioning: 0 K, 7 K, 6 m/s and ventilation control 0, which mean nothing there.

    In the simulations of a study, those that its parameters give stay, whatever the order of the parameters is. The
    ventilation control 4 with natural ventilation too: with the 0, they would have the results of another combination,
    so :func:`check_setpoint_pairs` stops them.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_HVACmode` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_HVACmode(idf=..., value=...)
    """
    from accim.sim.accis import _ems_output_frequencies, _ventilation_of_another_mode
    from accim.sim.ems.auto_opening import remove_automatic_opening
    from accim.sim.ems.mixed_mode_control import set_mixed_mode_control_code

    of_study = getattr(idf, _GIVEN_BY_THE_STUDY, {})
    not_given = {}
    if idf.getobject('EnergyManagementSystem:Program', 'SetVST') is not None:
        for zone, program in input_programs(idf).items():
            before = {**read_inputs(program), **{variable: zones[zone] for variable, zones in of_study.items()}}
            values = input_values(_ventilation_of_another_mode(idf, zone, before, value))
            not_given[zone] = {variable: number for variable, number in values.items() if variable not in of_study}
    _set_inputs(idf, {'HVACmode': value})
    zone_programs = input_programs(idf)
    for zone, values in not_given.items():
        set_inputs(zone_programs[zone], values)
    if value == 1 and 'VentCtrl' not in of_study:
        remove_automatic_opening(idf)
    elif any('VentCtrl' in values for values in not_given.values()):
        set_mixed_mode_control_code(idf, _ems_output_frequencies(idf))


def modify_VentCtrl(idf: besos.IDF_class, value: int, of_study: bool = False):
    """Modifies the VentCtrl argument to match the entered value. The zones get the programs of 4, the automatic opening
    of the windows (:mod:`accim.sim.ems.auto_opening`), and lose them with another value. In the models with full
    air-conditioning the argument means nothing, whatever its value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :param of_study: True to say in the model that the value is that of a parameter of a study, which another HVAC mode
        does not replace then (:func:`modify_HVACmode`): that of the modifier with which the studies apply it
        (:func:`accim.parametric_and_optimisation.params_dicts.study_modifier`).
    :raises ValueError: With 4, if the model has the ACCIS of an earlier version of accim. Nothing changes then.
    :return:
    
    Usage
    -----
    Use `modify_VentCtrl` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_VentCtrl(idf=..., value=...)
    """
    from accim.sim.accis import _ems_output_frequencies
    from accim.sim.ems.auto_opening import AUTOMATIC_OPENING, has_automatic_opening
    from accim.sim.ems.mixed_mode_control import check_control_code, resulting_control, set_mixed_mode_control_code

    if value == AUTOMATIC_OPENING and idf.getobject('EnergyManagementSystem:Program', 'SetVST') is not None:
        zone_programs = _mixed_mode_programs(idf, f'ventilation_control {AUTOMATIC_OPENING}')
        check_control_code(idf, {zone: resulting_control({}, read_inputs(program))
                                 for zone, program in zone_programs.items()}, zone_programs)
    _set_inputs(idf, {'VentCtrl': value}, of_study)
    if has_automatic_opening(idf):
        set_mixed_mode_control_code(idf, _ems_output_frequencies(idf))


def modify_VSToffset(idf: besos.IDF_class, value: float, of_study: bool = False):
    """Modifies the VSToffset argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :param of_study: As in :func:`modify_VentCtrl`.
    :return:
    
    Usage
    -----
    Use `modify_VSToffset` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_VSToffset(idf=..., value=...)
    """
    _set_inputs(idf, {'VSToffset': value}, of_study)


def modify_MinOToffset(idf: besos.IDF_class, value: float, of_study: bool = False):
    """Modifies the MinOToffset argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :param of_study: As in :func:`modify_VentCtrl`.
    :return:
    :raises ValueError: If the value is negative, as in the other functions of accim that set it (since 2026-12-31,
        :func:`accim.sim.arguments.check_outdoor_limits`). A model that has one already keeps it.
    
    Usage
    -----
    Use `modify_MinOToffset` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_MinOToffset(idf=..., value=...)
    """
    check_outdoor_limits({'min_outdoor_temp_offset': value})
    _set_inputs(idf, {'MinOToffset': value}, of_study)


def modify_MaxWindSpeed(idf: besos.IDF_class, value: float, of_study: bool = False):
    """Modifies the MaxWindSpeed argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :param of_study: As in :func:`modify_VentCtrl`.
    :return:
    :raises ValueError: If the value is negative, with which no window would open (since 2026-12-31), as in
        :func:`modify_MinOToffset`.
    
    Usage
    -----
    Use `modify_MaxWindSpeed` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_MaxWindSpeed(idf=..., value=...)
    """
    check_outdoor_limits({'max_wind_speed': value})
    _set_inputs(idf, {'MaxWindSpeed': value}, of_study)


def modify_ASTtol(idf: besos.IDF_class, value: float):
    """Modifies the ACSTtol and AHSTtol arguments symmetrically to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_ASTtol` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_ASTtol(idf=..., value=...)
    """
    _set_inputs(idf, {'ACSTtol': -value, 'AHSTtol': value})


def _day_of_the_season(name: str, value):
    """The value of a parameter of the cooling season: the day of the year of a date ('dd/mm'), or the number given."""
    from accim.sim.arguments import to_day_of_year

    return to_day_of_year(str(value), name) if isinstance(value, str) else value


def modify_CoolSeasonStart(idf: besos.IDF_class, value: any):
    """Modifies the CoolSeasonStart argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument. Can be an integer representing the day of the year, or the
        date in format dd/mm.
    :return:
    
    Usage
    -----
    Use `modify_CoolSeasonStart` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CoolSeasonStart(idf=..., value=...)
    """
    _set_inputs(idf, {'CoolSeasonStart': _day_of_the_season('cooling_season_start', value)})


def modify_CoolSeasonEnd(idf: besos.IDF_class, value: any):
    """Modifies the CoolSeasonEnd argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument. Can be an integer representing the day of the year, or the
        date in format dd/mm.
    :return:
    
    Usage
    -----
    Use `modify_CoolSeasonEnd` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_CoolSeasonEnd(idf=..., value=...)
    """
    _set_inputs(idf, {'CoolSeasonEnd': _day_of_the_season('cooling_season_end', value)})


def modify_SetpointAcc(idf: besos.IDF_class, value: float):
    """Modifies the SetpointAcc argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    :raises ValueError: If the value is not a number greater than 0 (the EMS divides by it).
    
    Usage
    -----
    Use `modify_SetpointAcc` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_SetpointAcc(idf=..., value=...)
    """
    from accim.sim.arguments import as_numbers, check_setpoint_accuracy

    [number] = as_numbers({'setpoint_accuracy': value}).values()
    check_setpoint_accuracy(number)
    _set_inputs(idf, {'SetpointAcc': number})


def modify_MaxTempDiffVOF(idf: besos.IDF_class, value: float):
    """Modifies the MaxTempDiffVOF argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_MaxTempDiffVOF` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_MaxTempDiffVOF(idf=..., value=...)
    """
    _set_inputs(idf, {'MaxTempDiffVOF': value})


def modify_MinTempDiffVOF(idf: besos.IDF_class, value: float):
    """Modifies the MinTempDiffVOF argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    
    Usage
    -----
    Use `modify_MinTempDiffVOF` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_MinTempDiffVOF(idf=..., value=...)
    """
    _set_inputs(idf, {'MinTempDiffVOF': value})


def modify_MultiplierVOF(idf: besos.IDF_class, value: float):
    """Modifies the MultiplierVOF argument to match the entered value.
    
    :param idf: The eppy or besos IDF class instance.
    :param value: The value to be applied in the argument.
    :return:
    :raises ValueError: If the value is not a number between 0 and 1, as in the other functions of accim that set it
        (:func:`accim.sim.arguments.check_opening_factor`).
    
    Usage
    -----
    Use `modify_MultiplierVOF` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = modify_MultiplierVOF(idf=..., value=...)
    """
    from accim.sim.arguments import as_numbers

    [number] = as_numbers({'min_opening_factor': value}).values()
    if not 0 <= number <= 1:
        raise ValueError(f'min_opening_factor must be between 0 and 1, not {value!r}.')
    _set_inputs(idf, {'MultiplierVOF': number})


# The limiter of the drift of the setpoints (task F2 of block F, accim.sim.ems.drift_limiter) ----------------------

def _drift_mode_code(value) -> int:
    """The code of a mode of the limiter of the drift (the input DriftMode): 1 or 'rate', 2 or 'window', and 0 for
    none (0, None, NaN or 'none')."""
    import math

    from accim.sim.ems.drift_limiter import DRIFT_MODES

    if value is None or (isinstance(value, float) and math.isnan(value)):
        return 0
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ('', 'none'):
            return 0
        if text in DRIFT_MODES:
            return DRIFT_MODES[text]
    elif not isinstance(value, bool) and value in (0, 1, 2):
        return int(value)
    raise ValueError(f"drift_mode must be 0 or 'none', 1 or 'rate', or 2 or 'window', not {value!r}.")


def _set_drift_input(idf, variable: str, value) -> None:
    """Set an input of the limiter of the drift of the setpoints (:mod:`accim.sim.ems.drift_limiter`) in all the zones
    of a model of accim 1.0.0 or later, adding the line to the programs SetInputData_<zone> that do not have it, and
    write the EMS code of the limiter of the zones with DriftMode (the other inputs wait in the zones without it for a
    parameter ``drift_mode``, which can come later in the plan).

    :raises ValueError: If the model has the ACCIS of an earlier version (or the changeover of a development one).
    """
    from accim.sim.ems.drift_limiter import set_drift_limiter_code
    from accim.sim.accis import _ems_output_frequencies

    zone_programs = _zone_programs(idf)
    if not zone_programs:
        raise ValueError('The model has the ACCIS of an earlier version of accim, which has no limiter of the drift of '
                         'the setpoints. Add the ACCIS with this version of accim to the model without it.')
    for program in zone_programs.values():
        if set_inputs(program, {variable: value}):
            set_program_lines(program, [str(line).strip() for line in program.fieldvalues[2:]]
                              + [f'set {variable} = {value}'])
    set_drift_limiter_code(idf, _ems_output_frequencies(idf))


def modify_DriftMode(idf: besos.IDF_class, value):
    """Modifies the limiter of the drift of the setpoints (``drift_mode``, the input DriftMode) of all the zones (task
    F2 of block F, :mod:`accim.sim.ems.drift_limiter`): its code or its name, 1 or 'rate', 2 or 'window', and 0 or
    'none' for none (the zones keep the program of the limiter, inactive), such as the options of the parametric module
    (numbers). The zones that get it have the other arguments of the limiter given before by other parameters, or their
    defaults (0.5 K/day, 0.8, 1.0 K and 1.0 K).

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The code or the name of the mode.

    Usage
    -----
    Use `modify_DriftMode` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_DriftMode(idf=..., value=1)
    """
    from accim.sim.ems.drift_limiter import ARGUMENTS, DEFAULTS, INPUTS

    code = _drift_mode_code(value)
    zone_programs = _zone_programs(idf)
    if code == 0 and not any('DriftMode' in read_inputs(program) for program in zone_programs.values()):
        return
    _set_drift_input(idf, 'DriftMode', code)
    # The other inputs of the zones that get the limiter now, with their defaults
    for program in zone_programs.values():
        current = read_inputs(program)
        missing = [f'set {variable} = {DEFAULTS[argument]}' for argument, variable in zip(ARGUMENTS[1:5], INPUTS[1:5])
                   if variable not in current]
        if missing:
            set_program_lines(program, [str(line).strip() for line in program.fieldvalues[2:]] + missing)


def modify_MaxDriftRate(idf: besos.IDF_class, value: float):
    """Modifies the largest change of the setpoints from one day to the next of the limiter of the drift in the mode
    'rate' (``max_drift_rate``, the input MaxDriftRate, K/day, greater than 0) of all the zones.

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The rate (K/day).

    Usage
    -----
    Use `modify_MaxDriftRate` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_MaxDriftRate(idf=..., value=0.25)
    """
    from accim.sim.ems.drift_limiter import check_drift_arguments

    check_drift_arguments(max_drift_rate=value)
    _set_drift_input(idf, 'MaxDriftRate', value)


def modify_AlphaIndoor(idf: besos.IDF_class, value: float):
    """Modifies the weight of the running mean of the day before of the limiter of the drift in the mode 'window'
    (``alpha_indoor``, the input AlphaIndoor, from 0 to 1, 1 excluded) of all the zones.

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The alpha.

    Usage
    -----
    Use `modify_AlphaIndoor` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_AlphaIndoor(idf=..., value=0.9)
    """
    from accim.sim.ems.drift_limiter import check_drift_arguments

    check_drift_arguments(alpha_indoor=value)
    _set_drift_input(idf, 'AlphaIndoor', value)


def modify_DeltaCool(idf: besos.IDF_class, value: float):
    """Modifies the largest distance of the setpoints above the running mean of the limiter of the drift in the mode
    'window' (``delta_cool``, the input DeltaCool, K, 0 or more) of all the zones.

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The distance (K).

    Usage
    -----
    Use `modify_DeltaCool` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_DeltaCool(idf=..., value=1.5)
    """
    from accim.sim.ems.drift_limiter import check_drift_arguments

    check_drift_arguments(delta_cool=value)
    _set_drift_input(idf, 'DeltaCool', value)


def modify_DeltaHeat(idf: besos.IDF_class, value: float):
    """Modifies the largest distance of the setpoints below the running mean of the limiter of the drift in the mode
    'window' (``delta_heat``, the input DeltaHeat, K, 0 or more) of all the zones.

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The distance (K).

    Usage
    -----
    Use `modify_DeltaHeat` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_DeltaHeat(idf=..., value=1.5)
    """
    from accim.sim.ems.drift_limiter import check_drift_arguments

    check_drift_arguments(delta_heat=value)
    _set_drift_input(idf, 'DeltaHeat', value)


def modify_InitTrmIn(idf: besos.IDF_class, value: float):
    """Modifies the first running mean of the limiter of the drift in the mode 'window' (``initial_T_rm_in``, the input
    InitTrmIn, °C) of all the zones, with which the limiter is active from the first day.

    :param idf: The eppy or besos IDF class instance, with the ACCIS of accim 1.0.0 or later.
    :param value: The running mean (°C).

    Usage
    -----
    Use `modify_InitTrmIn` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_InitTrmIn(idf=..., value=24)
    """
    from accim.sim.ems.drift_limiter import check_drift_arguments

    check_drift_arguments(initial_T_rm_in=value)
    _set_drift_input(idf, 'InitTrmIn', value)


def _mixed_mode_programs(idf, argument: str) -> dict:
    """The programs SetInputData_<zone> of a model of this version of accim in mixed mode, for the parameters of
    ``mixed_mode_control`` and of ``hvac_off_with_windows_open``, and for ventilation control 4.

    :raises ValueError: If the model has the ACCIS of an earlier version (or the changeover of a development one), or is
        not in mixed mode.
    """
    zone_programs = _zone_programs(idf)
    if not zone_programs:
        raise ValueError(f'The model has the ACCIS of an earlier version of accim, which has no {argument}. Add the '
                         f'ACCIS with this version of accim to the model without it.')
    if idf.getobject('EnergyManagementSystem:Program', 'SetVST') is None:
        raise ValueError(f"{argument} needs a model in mixed mode (the script types 'vrf_mm' and 'ex_mm').")
    return zone_programs


def modify_MixedModeCtrl(idf: besos.IDF_class, value):
    """Modifies what decides when the windows take over from the HVAC system in mixed mode (``mixed_mode_control``, the
    input MixedModeCtrl, :mod:`accim.sim.ems.mixed_mode_control`) of all the zones: its code or its name, 0 or
    'default' and 1 or 'rule', such as the options of the parametric module (numbers).

    :param idf: The eppy or besos IDF class instance, with the ACCIS of this version of accim, in mixed mode.
    :param value: The code or the name of the mode.
    :raises ValueError: If the value is not one of them, or the model has the ACCIS of an earlier version or is not in
        mixed mode; or, with 'rule', if a zone has a thermal comfort (Fanger) thermostat, which does not follow the
        setpoint temperatures through which it acts (:mod:`accim.sim.ems.thermal_comfort_zones`). Nothing changes then.

    Usage
    -----
    Use `modify_MixedModeCtrl` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_MixedModeCtrl(idf=..., value=1)
    """
    from accim.sim.accis import _ems_output_frequencies
    from accim.sim.ems.auto_opening import zones_with_automatic_opening
    from accim.sim.ems.mixed_mode_control import (
        ARGUMENT, CONTROLS, DEFAULT, INPUT, check_control, check_control_code, set_mixed_mode_control_code,
    )
    from accim.sim.ems.thermal_comfort_zones import PARAMETRIC_ADVICE, check_options, model_label

    control = check_control(value)
    zone_programs = _mixed_mode_programs(idf, ARGUMENT)
    if control != DEFAULT:
        check_options(idf, {ARGUMENT: list(zone_programs)}, where=model_label(idf), advice=PARAMETRIC_ADVICE)
    check_control_code(idf, dict.fromkeys(zone_programs, control), zones_with_automatic_opening(idf))
    for program in zone_programs.values():
        # (a zone with 'default' does not have the input)
        if control == DEFAULT:
            remove_inputs(program, [INPUT])
        elif set_inputs(program, {INPUT: CONTROLS[control]}):
            set_program_lines(program, [str(line).strip() for line in program.fieldvalues[2:]]
                              + [f'set {INPUT} = {CONTROLS[control]}'])
    set_mixed_mode_control_code(idf, _ems_output_frequencies(idf))


def modify_HVACoffVent(idf: besos.IDF_class, value: int):
    """Modifies whether the HVAC system of a zone is off, with neither heating nor cooling, while its windows are open
    in mixed mode (``hvac_off_with_windows_open``, the input HVACoffVent, :mod:`accim.sim.ems.hvac_off`) of all the
    zones: 1 gives the option to the zones, and 0 takes it away, so that their programs are those without it.

    :param idf: The eppy or besos IDF class instance, with the ACCIS of this version of accim, in mixed mode.
    :param value: 1 (or True) or 0 (or False).
    :raises ValueError: If the value is another one, or the model has the ACCIS of an earlier version or is not in
        mixed mode; or, with 1, if a zone has a thermal comfort (Fanger) thermostat, which does not follow the
        setpoint temperatures through which the option acts (:mod:`accim.sim.ems.thermal_comfort_zones`). Nothing
        changes then.

    Usage
    -----
    Use `modify_HVACoffVent` within ACCIM parametric and optimisation workflows.

    Examples
    --------
    result = modify_HVACoffVent(idf=..., value=1)
    """
    from accim.sim.accis import _ems_output_frequencies
    from accim.sim.ems.hvac_off import ARGUMENT, check_hvac_off, set_hvac_off_input
    from accim.sim.ems.mixed_mode_control import set_mixed_mode_control_code
    from accim.sim.ems.thermal_comfort_zones import PARAMETRIC_ADVICE, check_options, model_label

    hvac_off = check_hvac_off(value)
    zone_programs = _mixed_mode_programs(idf, ARGUMENT)
    if hvac_off:
        # Decided by the author on 2026-12-26: until then this modifier wrote it in the zones with thermal comfort
        # thermostats, where it does nothing
        check_options(idf, {ARGUMENT: list(zone_programs)}, where=model_label(idf), advice=PARAMETRIC_ADVICE)
    for program in zone_programs.values():
        set_hvac_off_input(program, hvac_off)
    set_mixed_mode_control_code(idf, _ems_output_frequencies(idf))
