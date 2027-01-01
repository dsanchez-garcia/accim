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

"""Mappings between public parameter names and IDF modifier callables.

Exports dictionaries for predefined ACCIM models, custom ACCIM models,
APMV and ePMV setpoints, the setpoints of the SET and of comfort standard 24,
those of the hooks of the ATHB and of the PMV, and a merged `all_params` dictionary.

The names of the parameters are those of the arguments of :mod:`accim.sim` (``comfort_standard``, ``category``,
``comfort_mode``...). The names of accim 0.x (``ComfStand``, ``CAT``, ``ComfMod``...), and those of the development
of accim 1.2.0 (``heating_setpoint_floor`` and ``cooling_setpoint_ceiling``, now ``heating_setpoint_minimum`` and
``cooling_setpoint_maximum``), in :data:`LEGACY_PARAMETER_NAMES`, keep working with a DeprecationWarning (see
:func:`resolve_parameter_name`). The
modifier functions keep the names of the EMS variables that they set (``modify_ComfStand``...). The parameters of the
occupants of the setpoints of the SET are ``set_met``, ``set_clo``, ``set_air_speed`` and ``set_air_speed_heating``
(the arguments ``met``, ``clo``, ``air_speed`` and ``air_speed_heating`` of
:func:`accim.sim.comfort_hooks.apply_set_setpoints`): the simulations find the modifier of each parameter in
:data:`all_params` by its name, whatever the parameters type is, so the names of the parameters of accim must not be
those that the additional parameters of a study can have. For the same reason, those of the setpoints of the hooks of
the ATHB and of the PMV have the prefixes ``athb_`` and ``pmv_hook_`` (``athb_met``, ``pmv_hook_clo``...;
``pmv_cooling_setpoint`` and ``pmv_heating_setpoint`` are the parameters of the Fanger thermostats of ``'apmv
setpoints'`` and ``'epmv setpoints'``, and ``pmv_hook_cooling_setpoint`` and ``pmv_hook_heating_setpoint`` those of
:func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`). And those of the mixed mode of the setpoints based on the
PMV (:data:`pmv_mixed_mode_params`, of ``'apmv setpoints'`` and ``'epmv setpoints'``) have the prefix ``pmv_``
(``pmv_mixed_mode``, ``pmv_mixed_mode_control``, ``pmv_max_wind_speed``...): ``mixed_mode_control``,
``max_wind_speed``... are the parameters of the ACCIS, with other modifiers.

Usage
-----
Import this module when building parameter descriptors that need a stable
lookup from public parameter names to callable modifier functions.

Examples
--------
modifier = all_params['comfort_standard']
"""

import functools
import re
import warnings

from accim._stack_level import find_stack_level
from accim.parametric_and_optimisation.funcs_for_besos import param_accis, param_apmv, param_hooks, param_set
from accim.sim.arguments import DEPRECATED_ARGUMENT_NAMES
from accim.sim.ems.custom_regimes import REGIME_INPUTS

accim_predef_model_params = {
    # accim predefined models parameters
    'comfort_standard': param_accis.modify_ComfStand,
    'category': param_accis.modify_CAT,
    'category_cooling_offset': param_accis.modify_CATcoolOffset,
    'category_heating_offset': param_accis.modify_CATheatOffset,
    'comfort_mode': param_accis.modify_ComfMod,
    'setpoint_accuracy': param_accis.modify_SetpointAcc,
    'cooling_season_start': param_accis.modify_CoolSeasonStart,
    'cooling_season_end': param_accis.modify_CoolSeasonEnd,
    'hvac_mode': param_accis.modify_HVACmode,
    'ventilation_control': param_accis.modify_VentCtrl,
    'opening_factor_max_temp_diff': param_accis.modify_MaxTempDiffVOF,
    'opening_factor_min_temp_diff': param_accis.modify_MinTempDiffVOF,
    'min_opening_factor': param_accis.modify_MultiplierVOF,
    'ventilation_setpoint_offset': param_accis.modify_VSToffset,
    'min_outdoor_temp_offset': param_accis.modify_MinOToffset,
    'max_wind_speed': param_accis.modify_MaxWindSpeed,
    'setpoint_tolerance': param_accis.modify_ASTtol,
    # The minimum heating setpoint and the maximum cooling setpoint (accim 1.2.0)
    'heating_setpoint_minimum': param_accis.modify_AHSTmin,
    'cooling_setpoint_maximum': param_accis.modify_ACSTmax,
    # The static setpoints of JPN Aqilah 2025, and of the zones of INT Sun2026 SET without the setpoints of its hook
    # (accim 1.2.0; the other comfort standards ignore them)
    'static_heating_setpoint': param_accis.modify_StaticAHST,
    'static_cooling_setpoint': param_accis.modify_StaticACST,
    # The limiter of the drift of the setpoints (task F2 of block F, accim 1.2.0; drift_mode takes the codes 0, 1, 2)
    'drift_mode': param_accis.modify_DriftMode,
    'max_drift_rate': param_accis.modify_MaxDriftRate,
    'alpha_indoor': param_accis.modify_AlphaIndoor,
    'delta_cool': param_accis.modify_DeltaCool,
    'delta_heat': param_accis.modify_DeltaHeat,
    'initial_T_rm_in': param_accis.modify_InitTrmIn,
    # What decides when the windows take over from the HVAC system in mixed mode (accim.sim.ems.mixed_mode_control,
    # 2026-12-27; it takes 0 and 1)
    'mixed_mode_control': param_accis.modify_MixedModeCtrl,
    # Neither heating nor cooling while the windows are open in mixed mode (accim.sim.ems.hvac_off, 2026-12-24; it
    # takes 1 and 0)
    'hvac_off_with_windows_open': param_accis.modify_HVACoffVent,
}
accim_custom_model_params = {
    # accim custom models parameters
    'custom_cooling_upper_limit': param_accis.modify_CustAST_ACSTaul,
    'custom_cooling_lower_limit': param_accis.modify_CustAST_ACSTall,
    'custom_heating_upper_limit': param_accis.modify_CustAST_AHSTaul,
    'custom_heating_lower_limit': param_accis.modify_CustAST_AHSTall,
    'custom_upper_limit': param_accis.modify_CustAST_ASTaul,
    'custom_lower_limit': param_accis.modify_CustAST_ASTall,
    'custom_slope': param_accis.modify_CustAST_m,
    'custom_intercept': param_accis.modify_CustAST_n,
    'custom_cooling_offset': param_accis.modify_CustAST_ACSToffset,
    'custom_heating_offset': param_accis.modify_CustAST_AHSToffset,
    'custom_offset': param_accis.modify_CustAST_ASToffset,
    # The minimum heating setpoint and the maximum cooling setpoint (accim 1.2.0)
    'heating_setpoint_minimum': param_accis.modify_AHSTmin,
    'cooling_setpoint_maximum': param_accis.modify_ACSTmax,
    # The outdoor metric of the custom model (accim 1.2.0; custom_outdoor_metric takes the codes of the metrics)
    'custom_outdoor_metric': param_accis.modify_CustAST_metric,
    'custom_alpha': param_accis.modify_CustAST_alpha,
    'custom_days': param_accis.modify_CustAST_days,
    # The limiter of the drift of the setpoints (task F2 of block F, accim 1.2.0; drift_mode takes the codes 0, 1, 2)
    'drift_mode': param_accis.modify_DriftMode,
    'max_drift_rate': param_accis.modify_MaxDriftRate,
    'alpha_indoor': param_accis.modify_AlphaIndoor,
    'delta_cool': param_accis.modify_DeltaCool,
    'delta_heat': param_accis.modify_DeltaHeat,
    'initial_T_rm_in': param_accis.modify_InitTrmIn,
    # What decides when the windows take over from the HVAC system in mixed mode (accim.sim.ems.mixed_mode_control,
    # 2026-12-27; it takes 0 and 1)
    'mixed_mode_control': param_accis.modify_MixedModeCtrl,
    # Neither heating nor cooling while the windows are open in mixed mode (accim.sim.ems.hvac_off, 2026-12-24; it
    # takes 1 and 0)
    'hvac_off_with_windows_open': param_accis.modify_HVACoffVent,
}
#: The mixed mode of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`, 2026-12-24): its arguments, with
#: the prefix ``pmv_``, since ``mixed_mode_control``, ``max_wind_speed``... are the parameters of the ACCIS above, with
#: other modifiers (and ``ventilation_setpoint_offset`` is K there, and on the scale of the index here).
#: ``pmv_mixed_mode`` takes 1 and 0, which keeps the windows closed, ``pmv_mixed_mode_control`` 0 ('default') and 1
#: ('rule'), and ``pmv_ventilation_control`` 4 (the automatic opening, the default) and 2 (the opening factor by the
#: difference between the temperatures, with the last three, which 4 does not use:
#: :func:`accim.sim.pmv_mixed_mode.check_parameters`); a model without the mixed mode gets it from the modifier of any
#: of them, with the defaults of its arguments
pmv_mixed_mode_params = {
    'pmv_mixed_mode': param_apmv.change_pmv_mixed_mode_all_zones,
    'pmv_mixed_mode_control': param_apmv.change_pmv_mixed_mode_control_all_zones,
    'pmv_ventilation_control': param_apmv.change_pmv_ventilation_control_all_zones,
    'pmv_ventilation_setpoint_offset': param_apmv.change_pmv_ventilation_setpoint_offset_all_zones,
    'pmv_min_outdoor_temp': param_apmv.change_pmv_min_outdoor_temp_all_zones,
    'pmv_max_wind_speed': param_apmv.change_pmv_max_wind_speed_all_zones,
    'pmv_opening_factor_max_temp_diff': param_apmv.change_pmv_opening_factor_max_temp_diff_all_zones,
    'pmv_opening_factor_min_temp_diff': param_apmv.change_pmv_opening_factor_min_temp_diff_all_zones,
    'pmv_min_opening_factor': param_apmv.change_pmv_min_opening_factor_all_zones,
}
apmv_setpoints_params = {
    # apmv setpoints parameters
    'adaptive_coefficient': param_apmv.change_adaptive_coeff_all_zones,
    'adaptive_coefficient_cooling': param_apmv.change_adaptive_coeff_cooling_all_zones,
    'adaptive_coefficient_heating': param_apmv.change_adaptive_coeff_heating_all_zones,
    'pmv_setpoint': param_apmv.change_pmv_setpoint_all_zones,
    'pmv_cooling_setpoint': param_apmv.change_pmv_cooling_setpoint_all_zones,
    'pmv_heating_setpoint': param_apmv.change_pmv_heating_setpoint_all_zones,
    # The inputs of the PMV of the occupants (accim 1.2.0)
    'clothing_insulation': param_apmv.change_clothing_insulation_all_zones,
    'activity_level': param_apmv.change_activity_level_all_zones,
    'air_velocity': param_apmv.change_air_velocity_all_zones,
    # The mixed mode of the setpoints based on the PMV (accim.sim.pmv_mixed_mode, 2026-12-24; pmv_mixed_mode takes 1
    # and 0)
    **pmv_mixed_mode_params,
}
epmv_setpoints_params = {
    # epmv setpoints parameters (the setpoints are on the ePMV scale)
    'expectancy_factor': param_apmv.change_expectancy_factor_all_zones,
    'pmv_setpoint': param_apmv.change_pmv_setpoint_all_zones,
    'pmv_cooling_setpoint': param_apmv.change_pmv_cooling_setpoint_all_zones,
    'pmv_heating_setpoint': param_apmv.change_pmv_heating_setpoint_all_zones,
    # The inputs of the PMV of the occupants (accim 1.2.0)
    'clothing_insulation': param_apmv.change_clothing_insulation_all_zones,
    'activity_level': param_apmv.change_activity_level_all_zones,
    'air_velocity': param_apmv.change_air_velocity_all_zones,
    # The mixed mode of the setpoints based on the PMV (accim.sim.pmv_mixed_mode, 2026-12-24; pmv_mixed_mode takes 1
    # and 0; its ventilation setpoint offset is on the ePMV scale)
    **pmv_mixed_mode_params,
}
#: The parameters of the ACCIS that act on the setpoints that a hook gives to it (:mod:`accim.sim.ems.hook_setpoints`:
#: the rounding and the tolerance of the setpoints, their minimum and maximum, the mode of the HVAC system and the
#: windows of mixed mode, which follow them, and the limiter of their drift), with their modifiers of the accim
#: predefined models; those of the comfort standard, its category and its comfort mode are not parameters of these
#: setpoints, which replace those of the comfort standard
hook_accis_params = {name: accim_predef_model_params[name] for name in (
    'setpoint_accuracy',
    'setpoint_tolerance',
    'heating_setpoint_minimum',
    'cooling_setpoint_maximum',
    'hvac_mode',
    'ventilation_control',
    'opening_factor_max_temp_diff',
    'opening_factor_min_temp_diff',
    'min_opening_factor',
    'ventilation_setpoint_offset',
    'min_outdoor_temp_offset',
    'max_wind_speed',
    'drift_mode',
    'max_drift_rate',
    'alpha_indoor',
    'delta_cool',
    'delta_heat',
    'initial_T_rm_in',
    'mixed_mode_control',
    'hvac_off_with_windows_open',
)}
#: The inputs of the occupants in the schedules of the People objects (accim 1.2.0): the clothing insulation (clo), the
#: activity level (W/person) and the air velocity (m/s) of 'apmv setpoints', with their modifiers, and the value of
#: each of them in the heating season and in the cooling season (that of the ACCIS of each zone), which keeps that of
#: the other season. In the parameters types of the setpoints of a hook, they are the parameters of the occupants of
#: the models whose hook reads them from the People objects (``met``, ``clo`` or ``air_speed`` None:
#: :func:`accim.sim.comfort_hooks.kept_people_inputs`); in a model that keeps a number of one of them, the parameter
#: is that of the number (``set_met``, ``pmv_hook_clo``...), and these raise a ValueError
people_inputs_params = {
    'clothing_insulation': param_apmv.change_clothing_insulation_all_zones,
    'clothing_insulation_heating_season': param_apmv.change_clothing_insulation_heating_season_all_zones,
    'clothing_insulation_cooling_season': param_apmv.change_clothing_insulation_cooling_season_all_zones,
    'activity_level': param_apmv.change_activity_level_all_zones,
    'activity_level_heating_season': param_apmv.change_activity_level_heating_season_all_zones,
    'activity_level_cooling_season': param_apmv.change_activity_level_cooling_season_all_zones,
    'air_velocity': param_apmv.change_air_velocity_all_zones,
    'air_velocity_heating_season': param_apmv.change_air_velocity_heating_season_all_zones,
    'air_velocity_cooling_season': param_apmv.change_air_velocity_cooling_season_all_zones,
}
set_setpoints_params = {
    # The setpoints of the SET (accim 1.2.0; accim.sim.comfort_hooks.apply_set_setpoints)
    'set_cooling_setpoint': param_set.modify_set_cooling_setpoint,
    'set_heating_setpoint': param_set.modify_set_heating_setpoint,
    # The same setpoints by their midpoint and the width of their band, which cannot cross each other
    'set_midpoint': param_set.modify_set_midpoint,
    'set_band': param_set.modify_set_band,
    # The occupants of the SET, in the models prepared with numbers of them (not with those of the People objects)
    'set_met': param_set.modify_set_met,
    'set_clo': param_set.modify_set_clo,
    'set_air_speed': param_set.modify_set_air_speed,
    'set_air_speed_heating': param_set.modify_set_air_speed_heating,
    # The fallback of the EMS (ems_fallback=True, with the hook that reads the occupants from the People objects)
    'ems_relaxation': param_set.modify_ems_relaxation,
    'ems_slope': param_set.modify_ems_slope,
    # The occupants of the SET in the schedules of the People objects, in the models whose hook reads them from there
    **people_inputs_params,
    **hook_accis_params,
}
sun2026_setpoints_params = {
    # Comfort standard 24, INT Sun2026 SET (accim 1.2.0; accim.sim.comfort_hooks.apply_sun2026_setpoints)
    'tsv_limit': param_set.modify_tsv_limit,
    'set_offset': param_set.modify_set_offset,
    'set_air_speed_heating': param_set.modify_set_air_speed_heating,
    # The fallback of the EMS (ems_fallback=True)
    'ems_relaxation': param_set.modify_ems_relaxation,
    'ems_slope': param_set.modify_ems_slope,
    # Its occupants are always those of the schedules of the People objects
    **people_inputs_params,
    **hook_accis_params,
}
athb_setpoints_params = {
    # The setpoints of the ATHB (accim 1.2.0; accim.sim.comfort_hooks.apply_athb_setpoints)
    'athb_cooling_setpoint': param_hooks.modify_athb_cooling_setpoint,
    'athb_heating_setpoint': param_hooks.modify_athb_heating_setpoint,
    # The occupants of the ATHB: the metabolic rate and the air speed, in the models prepared with numbers of them (not
    # with those of the People objects), and the clothing insulation (a number in a study, instead of that of the
    # behavioural adaptation, 'adaptive', which the models have by default)
    'athb_met': param_hooks.modify_athb_met,
    'athb_air_speed': param_hooks.modify_athb_air_speed,
    'athb_clo': param_hooks.modify_athb_clo,
    # The metabolic rate and the air speed in the schedules of the People objects, in the models whose hook reads them
    # from there (the hook of the ATHB never reads the clothing insulation of the People objects)
    **{name: modifier for name, modifier in people_inputs_params.items()
       if not name.startswith('clothing_insulation')},
    **hook_accis_params,
}
pmv_hook_setpoints_params = {
    # The PMV of Fanger as temperature setpoints (accim 1.2.0; accim.sim.comfort_hooks.apply_pmv_hook_setpoints).
    # pmv_cooling_setpoint and pmv_heating_setpoint are the parameters of the Fanger thermostats ('apmv setpoints')
    'pmv_hook_cooling_setpoint': param_hooks.modify_pmv_hook_cooling_setpoint,
    'pmv_hook_heating_setpoint': param_hooks.modify_pmv_hook_heating_setpoint,
    # The occupants of the PMV, in the models prepared with numbers of them (not with those of the People objects)
    'pmv_hook_met': param_hooks.modify_pmv_hook_met,
    'pmv_hook_clo': param_hooks.modify_pmv_hook_clo,
    'pmv_hook_air_speed': param_hooks.modify_pmv_hook_air_speed,
    # The occupants of the PMV in the schedules of the People objects, which the hook reads by default
    **people_inputs_params,
    **hook_accis_params,
}

#: The parameters that set the values of other two ones: ``{parameter: (the others)}``. Not those of the People objects
#: for the whole year and for a season (``activity_level`` and ``activity_level_heating_season``...), which a study
#: cannot have together, in any order (:func:`accim.parametric_and_optimisation.set_setpoints.check_parameters`)
COMBINED_PARAMETERS = {
    'custom_offset': ('custom_cooling_offset', 'custom_heating_offset'),
    'custom_upper_limit': ('custom_cooling_upper_limit', 'custom_heating_upper_limit'),
    'custom_lower_limit': ('custom_cooling_lower_limit', 'custom_heating_lower_limit'),
    'adaptive_coefficient': ('adaptive_coefficient_cooling', 'adaptive_coefficient_heating'),
    'pmv_setpoint': ('pmv_cooling_setpoint', 'pmv_heating_setpoint'),
}


def check_order(names) -> None:
    """Look at the order of the parameters of a study, which the simulations apply one after the other: a parameter
    that sets the values of other two ones (:data:`COMBINED_PARAMETERS`) after one of them would replace its options,
    and the rows of the plan that only differ in them would be the same simulation. So it would be with
    ``comfort_standard`` after the parameters of the outdoor metric of the custom model, in a model whose zones have a
    comfort standard with its own mean outdoor temperature (4, 5, 6, 9, 13 to 16 and 21), which they do not change.

    :param names: The names of the parameters, in the order of the study.
    :raises ValueError: In that case.
    """
    names = list(names)
    for combined, others in COMBINED_PARAMETERS.items():
        replaced = [name for name in others if name in names and combined in names
                    and names.index(name) < names.index(combined)]
        if replaced:
            raise ValueError(f'The parameter {combined!r} sets the values of {replaced[0]!r} too, and it comes after '
                             f'it in the study, so the options of {replaced[0]!r} would have no effect: give '
                             f'{combined!r} before it, or only one of them.')
    if 'comfort_standard' in names:
        lost = [name for name in ('custom_outdoor_metric', 'custom_alpha', 'custom_days')
                if name in names[:names.index('comfort_standard')]]
        if lost:
            raise ValueError(f'The parameter {lost[0]!r} is that of the custom model, and it comes before '
                             f"'comfort_standard' in the study: a model with a comfort standard whose mean outdoor "
                             f"temperature is its own would lose its options. Give 'comfort_standard' before it.")


all_params = {}
all_params.update(accim_predef_model_params)
all_params.update(accim_custom_model_params)
all_params.update(apmv_setpoints_params)
all_params.update(epmv_setpoints_params)
all_params.update(set_setpoints_params)
all_params.update(sun2026_setpoints_params)
all_params.update(athb_setpoints_params)
all_params.update(pmv_hook_setpoints_params)

#: The coefficients of each regime of the custom model (``custom_regimes``, accim 1.2.0) that are parameters of the
#: accim custom models: ``custom_regime_<regime>_<field>``, such as ``custom_regime_1_slope``, with these fields of
#: :class:`accim.sim.arguments.CustomRegime` (see :func:`custom_regime_parameter`)
CUSTOM_REGIME_FIELDS = tuple(REGIME_INPUTS)
_CUSTOM_REGIME_PARAMETER = re.compile(rf"^custom_regime_([1-9]\d*)_({'|'.join(CUSTOM_REGIME_FIELDS)})$",
                                      re.IGNORECASE)


def custom_regime_parameter(name):
    """The regime (from 1) and the field of a parameter of the coefficients of the regimes of the custom model
    (``custom_regime_<regime>_<field>``, such as ``custom_regime_1_slope``), or None if the name is not one of them.

    The number of regimes depends on the model, so these parameters are not in :data:`all_params`: their modifier is
    :func:`custom_regime_modifier`.
    """
    match = _CUSTOM_REGIME_PARAMETER.match(name) if isinstance(name, str) else None
    return (int(match.group(1)), match.group(2).lower()) if match else None


def study_parameter_names(session, df=None):
    """The names of the parameters of a study: those of accim, those of its problem and those that its results say.
    They are never energy, although some have 'heating' or 'cooling' in their name.

    :param session: the session (a ``SimulationBase``), whose ``problem`` and ``parameters_names`` are read, if any.
    :param df: a table of results, whose ``attrs`` may say the names of its parameters.
    :return: a set of names, without those of the outputs of the problem.
    """
    names = set(all_params)
    outputs = []
    problem = getattr(session, 'problem', None)
    if hasattr(problem, 'names'):
        names.update(problem.names('inputs') or [])
        outputs = problem.names('outputs') or []
    names.update(getattr(session, 'parameters_names', None) or [])
    if df is not None:
        names.update(df.attrs.get('parameters_names') or [])
        names.update(column for column in df.columns if custom_regime_parameter(column) is not None)
    return names - set(outputs)


def custom_regime_modifier(name):
    """The modifier of a parameter of the coefficients of the regimes of the custom model
    (:func:`custom_regime_parameter`): ``modify_custom_regime`` of
    :mod:`accim.parametric_and_optimisation.funcs_for_besos.param_accis` with its regime and field (a
    ``functools.partial``, which can be sent to other processes).

    :raises KeyError: If the name is not one of these parameters.
    """
    found = custom_regime_parameter(name)
    if found is None:
        raise KeyError(f'{name!r} is not a parameter of the regimes of the custom model '
                       f'(custom_regime_<regime>_<field>, with the fields {list(CUSTOM_REGIME_FIELDS)}).')
    return functools.partial(param_accis.modify_custom_regime, regime=found[0], field=found[1])


#: The parameters whose values go in pairs, the first one lower than the second one: the minimum of the heating setpoint
#: and the maximum of the cooling one, and the static setpoints
SETPOINT_PAIRS = (('heating_setpoint_minimum', 'cooling_setpoint_maximum'),
                  ('static_heating_setpoint', 'static_cooling_setpoint'))
#: The parameters of the ventilation whose value ``hvac_mode`` gives too, if the study does not
OF_THE_VENTILATION = ('ventilation_control', 'ventilation_setpoint_offset', 'min_outdoor_temp_offset', 'max_wind_speed')


def check_additional_parameters(parameters) -> None:
    """Refuse the parameters of the user that have the name of one of accim, for which the parametric simulations write
    that one: the modifier of accim would run, and never the selector of the user.

    :param parameters: Parameters of besos (``additional_params`` of ``set_parameters``, or those of a problem).
    :raises ValueError: If the selector of one of them is not that of accim
        (:func:`accim.parametric_and_optimisation.parameters.accis_parameter`).
    """
    names = {str(name).lower() for name in all_params}
    for parameter in parameters:
        selector = getattr(parameter, 'selector', None)
        setter = getattr(selector, '_set', None)
        while isinstance(setter, functools.partial):
            setter = setter.func
        if selector is None or type(selector).__name__ == 'DummySelector' \
                or str(getattr(setter, '__module__', '')).split('.')[0] == 'accim':
            continue
        for descriptor in getattr(parameter, 'value_descriptors', None) or []:
            if str(getattr(descriptor, 'name', '')).lower() in names:
                raise ValueError(f'The parameter {descriptor.name!r} of additional_params has the name of one of accim, '
                                 f'which the simulations would write in its place: give it another name, or give the '
                                 f'values of that of accim in accis_params_dict.')


def study_modifier(name):
    """The modifier with which a study applies a parameter of :data:`all_params`: that of :data:`all_params`, but for
    two kinds of them (a ``functools.partial``, which can be sent to other processes):

    - the parameters of :data:`SETPOINT_PAIRS`, which it writes without looking at the other value of the pair
      (``check_pair=False``). The parameters are applied one after the other, so the first value of a valid pair can
      cross the value that the model has for the second one (until 2026-12-29, a ValueError that depended on the order
      of the parameters);
    - the arguments of the ventilation that another HVAC mode gives to the zones if nobody gives them
      (:data:`OF_THE_VENTILATION`): the model keeps the values that its zones had (``of_study=True``), so that
      ``hvac_mode`` gives the same model before and after these parameters
      (:func:`accim.parametric_and_optimisation.funcs_for_besos.param_accis.modify_HVACmode`). Also a combination that
      does not exist, natural ventilation with ``ventilation_control`` 4 (until 2026-12-31, its simulation had 0 in one
      of the two orders, without a message, and EnergyPlus stopped in the other one).

    :func:`accim.parametric_and_optimisation.funcs_for_besos.param_accis.check_setpoint_pairs` looks at the pairs of
    the model of each simulation, when it has all the parameters.

    :param name: The name of the parameter.
    :raises KeyError: If the name is not one of :data:`all_params`.
    """
    modifier = all_params[name]
    if any(name in pair for pair in SETPOINT_PAIRS):
        return functools.partial(modifier, check_pair=False)
    if name in OF_THE_VENTILATION:
        return functools.partial(modifier, of_study=True)
    return modifier


#: The names of the parameters in accim 0.x -> their names since accim 1.0.0
LEGACY_PARAMETER_NAMES = {
    'ComfStand': 'comfort_standard',
    'CAT': 'category',
    'CATcoolOffset': 'category_cooling_offset',
    'CATheatOffset': 'category_heating_offset',
    'ComfMod': 'comfort_mode',
    'SetpointAcc': 'setpoint_accuracy',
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
    'ASTtol': 'setpoint_tolerance',
    'CustAST_ACSTaul': 'custom_cooling_upper_limit',
    'CustAST_ACSTall': 'custom_cooling_lower_limit',
    'CustAST_AHSTaul': 'custom_heating_upper_limit',
    'CustAST_AHSTall': 'custom_heating_lower_limit',
    'CustAST_ASTaul': 'custom_upper_limit',
    'CustAST_ASTall': 'custom_lower_limit',
    'CustAST_m': 'custom_slope',
    'CustAST_n': 'custom_intercept',
    'CustAST_ACSToffset': 'custom_cooling_offset',
    'CustAST_AHSToffset': 'custom_heating_offset',
    'CustAST_ASToffset': 'custom_offset',
    'Adaptive coefficient': 'adaptive_coefficient',
    'Adaptive cooling coefficient': 'adaptive_coefficient_cooling',
    'Adaptive heating coefficient': 'adaptive_coefficient_heating',
    'PMV setpoint': 'pmv_setpoint',
    'PMV cooling setpoint': 'pmv_cooling_setpoint',
    'PMV heating setpoint': 'pmv_heating_setpoint',
    # The names of the development of accim 1.2.0, renamed before its release (deprecated since accim 1.2.0)
    **DEPRECATED_ARGUMENT_NAMES,
}
_LEGACY_BY_LOWER = {old.lower(): new for old, new in LEGACY_PARAMETER_NAMES.items()}
#: The version of accim since which each old name is deprecated (1.0.0 for the names of accim 0.x)
_LEGACY_VERSIONS = {old.lower(): '1.2.0' for old in DEPRECATED_ARGUMENT_NAMES}
_NEW_BY_LOWER = {new.lower(): new for new in all_params}


def legacy_parameter_name(name):
    """The current name of an old parameter name (of accim 0.x, or of the development of accim 1.2.0;
    case-insensitive), or None if it is not one."""
    if not isinstance(name, str) or name.lower() in _NEW_BY_LOWER:
        return None
    return _LEGACY_BY_LOWER.get(name.lower())


def resolve_parameter_name(name):
    """The name of a parameter: its name in :data:`all_params` (case-insensitive), or the new name of a name of
    accim 0.x, with a DeprecationWarning. Other names (those of the additional parameters, for instance) are
    returned unchanged.

    :param name: The name of the parameter.
    """
    if not isinstance(name, str):
        return name
    if name.lower() in _NEW_BY_LOWER:
        return _NEW_BY_LOWER[name.lower()]
    new = legacy_parameter_name(name)
    if new is None:
        return name
    version = _LEGACY_VERSIONS.get(name.lower(), '1.0.0')
    warnings.warn(f'The parameter name {name!r} is deprecated since accim {version} and will be removed in a future '
                  f'version; use {new!r} instead.', DeprecationWarning, stacklevel=find_stack_level())
    return new


def rename_legacy_parameter_columns(df, context: str = 'The DataFrame', category=DeprecationWarning):
    """The DataFrame with the columns named as the parameters of accim 0.x renamed to their names since accim
    1.0.0 (the same DataFrame if it has none), with a warning.

    :param df: The DataFrame (a plan of simulations or their results).
    :param context: The description of the DataFrame in the warning.
    :param category: The category of the warning (DeprecationWarning for the plans given in the code, UserWarning
        for the results of earlier versions read from files).
    """
    columns = getattr(df, 'columns', None)
    if columns is None:
        return df
    renamed = {}
    for column in columns:
        new = legacy_parameter_name(column) if isinstance(column, str) else None
        # A column with the new name already present wins: the old one is kept as it is
        if new is not None and new not in columns and new not in renamed.values():
            renamed[column] = new
    attrs = dict(getattr(df, 'attrs', {}) or {})
    names = attrs.get('parameters_names')
    if isinstance(names, (list, tuple)):
        attrs['parameters_names'] = [legacy_parameter_name(n) or n for n in names]
    if not renamed and attrs.get('parameters_names') == names:
        return df
    if renamed:
        if any(column.lower() in _LEGACY_VERSIONS for column in renamed):
            message = (f'{context}: the columns {list(renamed)} have old names of the parameters (of accim 0.x, or of '
                       f'the development of accim 1.2.0), so they are renamed to {list(renamed.values())} (their '
                       f'current names).')
        else:
            message = (f'{context}: the columns {list(renamed)} have the names of the parameters in accim 0.x, so they '
                       f'are renamed to {list(renamed.values())} (their names since accim 1.0.0).')
        warnings.warn(message, category, stacklevel=find_stack_level())
    out = df.rename(columns=renamed)
    # The attributes of the DataFrame (the names of the parameters and outputs of the results...)
    out.attrs = attrs
    return out
